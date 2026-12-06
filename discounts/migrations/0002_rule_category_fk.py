"""A category rule points at a Category row instead of holding free text.

Each rule's text is matched to a category ignoring case. A name with no matching category gets
one created, so no rule changes what it applies to.
"""

import django.db.models.deletion
from django.db import migrations, models


def forwards(apps, schema_editor):
    Category = apps.get_model("catalog", "Category")
    DiscountRule = apps.get_model("discounts", "DiscountRule")
    for rule in DiscountRule.objects.exclude(category_name=""):
        name = rule.category_name.strip()
        if not name:
            continue
        category = Category.objects.filter(name__iexact=name).first()
        if category is None:
            category = Category.objects.create(name=name)
        DiscountRule.objects.filter(pk=rule.pk).update(category=category)


def backwards(apps, schema_editor):
    DiscountRule = apps.get_model("discounts", "DiscountRule")
    for rule in DiscountRule.objects.select_related("category").filter(category__isnull=False):
        DiscountRule.objects.filter(pk=rule.pk).update(category_name=rule.category.name)


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0002_category"),
        ("discounts", "0001_initial"),
    ]

    operations = [
        migrations.RenameField(
            model_name="discountrule", old_name="category", new_name="category_name"
        ),
        migrations.AddField(
            model_name="discountrule",
            name="category",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="discount_rules",
                to="catalog.category",
            ),
        ),
        migrations.RunPython(forwards, backwards),
        migrations.RemoveField(model_name="discountrule", name="category_name"),
    ]
