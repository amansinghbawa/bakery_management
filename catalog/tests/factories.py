"""Small helpers for catalog, inventory, and order tests."""

from decimal import Decimal

from accounts.models import User
from catalog.models import BakeryItem, Category, Ingredient, RecipeLine

PASSWORD = "correct-horse-battery-42"


def make_user(username, role="CUSTOMER", **extra):
    return User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password=PASSWORD,
        role=role,
        **extra,
    )


def make_admin(username="boss"):
    return make_user(username, role="ADMIN", is_staff=True)


def make_ingredient(name="Flour", cost="0.0400", unit="g", weight_in_gm="1"):
    return Ingredient.objects.create(
        name=name, cost_per_unit=Decimal(cost), unit=unit, weight_in_gm=Decimal(weight_in_gm)
    )


def make_category(name="cakes"):
    category = Category.objects.filter(name__iexact=name).first()
    return category or Category.objects.create(name=name)


def make_item(
    name="Cupcake",
    price="30.00",
    stock=0,
    category="cakes",
    lines=None,
    active=True,
    batch_size="500",
    units=50,
):
    item = BakeryItem.objects.create(
        name=name,
        category=make_category(category) if isinstance(category, str) else category,
        batch_size=Decimal(batch_size),
        units_per_batch=units,
        selling_price=Decimal(price),
        stock_quantity=stock,
        is_active=active,
    )
    if lines is None:
        lines = [(make_ingredient(f"{name} base", cost="2.0000"), "100.00")]
    for ingredient, pct in lines:
        RecipeLine.objects.create(bakery_item=item, ingredient=ingredient, percentage=Decimal(pct))
    return item
