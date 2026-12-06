"""Demo data for manual checks and Postman. Idempotent. Refuses to run with DEBUG off."""

from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import User
from catalog.models import BakeryItem, Category, Ingredient, RecipeLine
from discounts.models import DiscountRule
from inventory.services import adjust_stock

# name, unit, weight of one unit in grams, cost per unit
INGREDIENTS = [
    ("Flour", "g", "1", "0.0400"),
    ("Sugar", "g", "1", "0.0600"),
    ("Butter", "g", "1", "0.5000"),
    ("Cocoa", "g", "1", "0.8000"),
    ("Eggs", "piece", "50", "7.0000"),
    ("Milk", "ml", "1.03", "0.0600"),
]
# name, category, batch_size, units, price, stock, recipe
ITEMS = [
    (
        "Chocolate Cupcake",
        "cakes",
        "1000",
        20,
        "45.00",
        50,
        [("Flour", "40.00"), ("Sugar", "25.00"), ("Butter", "20.00"), ("Cocoa", "15.00")],
    ),
    (
        "Butter Croissant",
        "pastry",
        "1000",
        25,
        "60.00",
        30,
        [("Flour", "55.00"), ("Butter", "40.00"), ("Sugar", "5.00")],
    ),
    ("Plain Bread", "bread", "1000", 2, "80.00", 10, [("Flour", "95.00"), ("Sugar", "5.00")]),
    (
        "Vanilla Sponge",
        "cakes",
        "1000",
        10,
        "70.00",
        12,
        # Eggs 20% of 1000 g = 200 g = 4 eggs; milk 10% = 100 g = 97.087 ml.
        [("Flour", "45.00"), ("Sugar", "25.00"), ("Eggs", "20.00"), ("Milk", "10.00")],
    ),
]


class Command(BaseCommand):
    help = "Create demo users, ingredients, and bakery items (development only)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--password", default="demo-pass-12345", help="Password for demo users."
        )
        parser.add_argument("--force", action="store_true", help="Run even when DEBUG is off.")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG and not options["force"]:
            raise CommandError("seed_demo is for development. Use --force to run with DEBUG off.")
        password = options["password"]
        self._user("demo_admin", password, role="ADMIN", is_staff=True, is_superuser=True)
        self._user("demo_customer", password, role="CUSTOMER")

        ingredients = {}
        for name, unit, weight, cost in INGREDIENTS:
            ingredients[name], _ = Ingredient.objects.get_or_create(
                name=name,
                defaults={
                    "unit": unit,
                    "weight_in_gm": Decimal(weight),
                    "cost_per_unit": Decimal(cost),
                },
            )
        categories = {}
        for name in sorted({row[1] for row in ITEMS}):
            categories[name] = (
                Category.objects.filter(name__iexact=name).first()
                or Category.objects.create(name=name)
            )
        for name, category, batch, units, price, stock, recipe in ITEMS:
            item, created = BakeryItem.objects.get_or_create(
                name=name,
                defaults={
                    "category": categories[category],
                    "batch_size": Decimal(batch),
                    "units_per_batch": units,
                    "selling_price": Decimal(price),
                },
            )
            if created:
                RecipeLine.objects.bulk_create(
                    RecipeLine(bakery_item=item, ingredient=ingredients[i], percentage=Decimal(p))
                    for i, p in recipe
                )
                # Opening stock goes through the stock service like any other change.
                adjust_stock(target=item, delta=stock)
        DiscountRule.objects.get_or_create(
            name="Cupcake 10% off (6 or more)",
            defaults={
                "discount_type": "PERCENT",
                "value": Decimal("10"),
                "applies_to": "ITEM",
                "bakery_item": BakeryItem.objects.get(name="Chocolate Cupcake"),
                "min_quantity": 6,
            },
        )
        self.stdout.write(self.style.SUCCESS("Demo data ready: demo_admin, demo_customer."))

    def _user(self, username, password, **fields):
        user, created = User.objects.get_or_create(
            username=username,
            defaults={"email": f"{username}@example.com", **fields},
        )
        if created:
            user.set_password(password)
            user.save()
        return user
