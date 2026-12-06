from datetime import datetime, time, timedelta

from django.conf import settings
from django.db.models import Count
from django.utils import timezone
from kombu.exceptions import OperationalError as BrokerError
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from accounts.permissions import Code, HasCodes
from common.exceptions import DomainError
from discounts.dates import business_tz
from orders.bills import build_bill
from orders.models import Order
from orders.pdf import render_bill_pdf
from orders.renderers import PDFRenderer
from orders.serializers import AdminOrderSerializer, OrderSummarySerializer, PlaceOrderSerializer
from orders.services import place_order
from orders.tasks import send_bill_email

MAX_KEY_LENGTH = 64


class ResendTooSoon(DomainError):
    code = "resend_too_soon"
    status_code = status.HTTP_429_TOO_MANY_REQUESTS


class EmailUnavailable(DomainError):
    code = "email_unavailable"
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE


class OrderViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Customer orders. Each customer sees only their own; others' ids return 404."""

    permission_classes = [HasCodes]
    serializer_class = OrderSummarySerializer
    required_codes = {
        "create": [Code.ORDERS_PLACE],
        "list": [Code.ORDERS_VIEW_OWN],
        "retrieve": [Code.ORDERS_VIEW_OWN],
        "bill": [Code.ORDERS_VIEW_OWN],
        "bill_pdf": [Code.ORDERS_VIEW_OWN],
        "email_bill": [Code.ORDERS_VIEW_OWN],
    }

    def get_queryset(self):
        queryset = Order.objects.filter(customer=self.request.user).select_related("customer")
        if self.action == "list":
            # Meta.ordering is ignored on GROUP BY queries, so order explicitly.
            return queryset.annotate(item_count=Count("lines")).order_by("-created_at", "-id")
        return queryset.prefetch_related("lines")

    def create(self, request, *args, **kwargs):
        key = request.headers.get("Idempotency-Key", "").strip() or None
        if key and len(key) > MAX_KEY_LENGTH:
            raise ValidationError({"Idempotency-Key": f"At most {MAX_KEY_LENGTH} characters."})
        serializer = PlaceOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order, created = place_order(request.user, serializer.validated_data["items"], key)
        order = self.get_queryset().get(pk=order.pk)
        code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        return Response(build_bill(order), status=code)

    def retrieve(self, request, *args, **kwargs):
        return Response(build_bill(self.get_object()))

    @action(detail=True, methods=["get"])
    def bill(self, request, pk=None):
        return Response(build_bill(self.get_object()))

    @action(
        detail=True,
        methods=["get"],
        url_path="bill/pdf",
        renderer_classes=[PDFRenderer, JSONRenderer],
    )
    def bill_pdf(self, request, pk=None):
        """The bill as a PDF download. Own orders only: get_object() uses the customer queryset."""
        order = self.get_object()
        return Response(
            render_bill_pdf(build_bill(order)),
            content_type=PDFRenderer.media_type,
            headers={"Content-Disposition": f'attachment; filename="bill-{order.pk}.pdf"'},
        )

    @action(detail=True, methods=["post"], url_path="bill/email")
    def email_bill(self, request, pk=None):
        """Email the bill PDF again. Own orders only; at most once per cooldown period."""
        order = self.get_object()
        now = timezone.now()
        cooldown = timedelta(seconds=settings.BILL_EMAIL_RESEND_COOLDOWN_SECONDS)
        if order.bill_emailed_at and now - order.bill_emailed_at < cooldown:
            wait = cooldown - (now - order.bill_emailed_at)
            raise ResendTooSoon(
                "The bill was emailed moments ago. Try again shortly.",
                details={"retry_after_seconds": int(wait.total_seconds()) + 1},
            )
        try:
            send_bill_email.delay(order.pk, requested_at=now.isoformat())
        except BrokerError as exc:
            raise EmailUnavailable("Email is unavailable right now. Try again later.") from exc
        return Response({"status": "queued"}, status=status.HTTP_202_ACCEPTED)


class AdminOrderViewSet(viewsets.ReadOnlyModelViewSet):
    """All orders with cost and margin. Filters: customer, date_from, date_to (business dates)."""

    serializer_class = AdminOrderSerializer
    permission_classes = [HasCodes]
    required_codes = {"list": [Code.ORDERS_VIEW_ALL], "retrieve": [Code.ORDERS_VIEW_ALL]}

    def get_queryset(self):
        params = self.request.query_params
        queryset = Order.objects.select_related("customer").prefetch_related("lines")
        if params.get("customer"):
            queryset = queryset.filter(customer_id=params["customer"])
        for name, op, shift in (("date_from", "gte", 0), ("date_to", "lt", 1)):
            if params.get(name):
                try:
                    day = datetime.strptime(params[name], "%Y-%m-%d").date()
                except ValueError as exc:
                    raise ValidationError({name: "Use YYYY-MM-DD."}) from exc
                bound = datetime.combine(day + timedelta(days=shift), time.min, business_tz())
                queryset = queryset.filter(**{f"created_at__{op}": bound})
        return queryset
