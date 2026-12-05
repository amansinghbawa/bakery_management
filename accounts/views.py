from django.core import signing
from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.generics import RetrieveUpdateAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from accounts.email import (
    read_verification_token,
    send_existing_account_notice,
    send_verification_email,
)
from accounts.models import User
from accounts.permissions import Code, HasCodes
from accounts.serializers import LoginSerializer, RegisterSerializer, UserSerializer
from common.exceptions import error_body
from common.throttles import EmailResendThrottle, LoginThrottle, RegisterThrottle

REGISTER_MESSAGE = {"detail": "Check your email to verify your account."}


class RegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [RegisterThrottle]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        existing = User.objects.filter(email=email).first()
        if existing is not None:
            send_existing_account_notice(existing)
        else:
            try:
                with transaction.atomic():
                    user = serializer.save()
            except IntegrityError:
                # Another request registered this address first; respond the same way.
                existing = User.objects.filter(email=email).first()
                if existing is None:
                    raise
                send_existing_account_notice(existing)
            else:
                send_verification_email(user)
        # Same status and body for new and existing addresses.
        return Response(REGISTER_MESSAGE, status=status.HTTP_201_CREATED)


class VerifyEmailView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            user_id = read_verification_token(request.query_params.get("token", ""))
        except signing.BadSignature:  # includes SignatureExpired
            return Response(
                error_body("invalid_token", "The verification link is invalid or has expired."),
                status=status.HTTP_400_BAD_REQUEST,
            )
        User.objects.filter(pk=user_id).update(email_verified=True)
        return Response({"detail": "Email verified."})


class ResendVerificationView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [EmailResendThrottle]

    def post(self, request):
        if not request.user.email_verified:
            send_verification_email(request.user)
        return Response(
            {"detail": "If verification is needed, a new email is on its way."},
            status=status.HTTP_202_ACCEPTED,
        )


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    authentication_classes = []
    throttle_classes = [LoginThrottle]


class MeView(RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [HasCodes]
    http_method_names = ["get", "patch", "head", "options"]
    required_codes = {
        "get": [Code.USERS_VIEW_SELF],
        "patch": [Code.USERS_VIEW_SELF],
    }

    def get_object(self):
        return self.request.user
