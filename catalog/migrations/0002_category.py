"""Category becomes master data: a table, with items pointing at it.

Existing free-text categories are carried over. Names that differ only in case or surrounding
spaces ("Cakes", " cakes") become one category, named as first seen.
"""

import django.db.models.deletion
import django.db.models.functions.text
from django.db import migrations, models

FALLBACK = "Uncategorised"


def category_for(Category, cache, raw):
    name = (raw or "").strip() or FALLBACK
    key = name.lower()
    if key not in cache:
        cache[key] = (
            Category.objects.filter(name__iexact=name).first()
            or Category.objects.create(name=name)
        )
    return cache[key]


def forwards(apps, schema_editor):
    Category = apps.get_model("catalog", "Category")
    BakeryItem = apps.get_model("catalog", "BakeryItem")
    cache = {}
    for item in BakeryItem.objects.only("pk", "category_name"):
        category = category_for(Category, cache, item.category_name)
        BakeryItem.objects.filter(pk=item.pk).update(category=category)


def backwards(apps, schema_editor):
    BakeryItem = apps.get_model("catalog", "BakeryItem")
    for item in BakeryItem.objects.select_related("category"):
        BakeryItem.objects.filter(pk=item.pk).update(category_name=item.category.name)


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="Category",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=50)),
            ],
            options={
                "verbose_name_plural": "categories",
                "ordering": ["name"],
                "constraints": [
                    models.UniqueConstraint(
                        django.db.models.functions.text.Lower("name"),
                        name="category_name_unique_ci",
                    )
                ],
            },
        ),
        migrations.RenameField(
            model_name="bakeryitem", old_name="category", new_name="category_name"
        ),
        migrations.AddField(
            model_name="bakeryitem",
            name="category",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="items",
                to="catalog.category",
            ),
        ),
        migrations.RunPython(forwards, backwards),
        migrations.RemoveField(model_name="bakeryitem", name="category_name"),
        migrations.AlterField(
            model_name="bakeryitem",
            name="category",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="items",
                to="catalog.category",
            ),
        ),
    ]
