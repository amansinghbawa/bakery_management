"""Migration of free-text categories (items and discount rules) to the Category table."""

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

BEFORE = [("catalog", "0001_initial"), ("discounts", "0001_initial")]
AFTER = [("catalog", "0002_category"), ("discounts", "0002_rule_category_fk")]


class CategoryMigrationTests(TransactionTestCase):
    def migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def tearDown(self):
        self.migrate(executor_leaf_nodes())

    def test_text_values_become_shared_categories(self):
        apps = self.migrate(BEFORE)
        Item = apps.get_model("catalog", "BakeryItem")
        Rule = apps.get_model("discounts", "DiscountRule")
        common = {"batch_size": 100, "units_per_batch": 1, "selling_price": 1}
        Item.objects.create(name="A", category="Cakes", **common)
        Item.objects.create(name="B", category=" cakes", **common)
        Item.objects.create(name="C", category="bread", **common)
        Rule.objects.create(
            name="r1", discount_type="PERCENT", value=5, applies_to="CATEGORY", category="CAKES"
        )
        Rule.objects.create(
            name="r2", discount_type="PERCENT", value=5, applies_to="CATEGORY", category="pastry"
        )
        Rule.objects.create(name="r3", discount_type="PERCENT", value=5, applies_to="ALL")

        apps = self.migrate(AFTER)
        Category = apps.get_model("catalog", "Category")
        Item = apps.get_model("catalog", "BakeryItem")
        Rule = apps.get_model("discounts", "DiscountRule")
        self.assertEqual(
            sorted(Category.objects.values_list("name", flat=True)), ["Cakes", "bread", "pastry"]
        )
        items = dict(Item.objects.values_list("name", "category__name"))
        self.assertEqual(items, {"A": "Cakes", "B": "Cakes", "C": "bread"})
        rules = dict(Rule.objects.values_list("name", "category__name"))
        self.assertEqual(rules, {"r1": "Cakes", "r2": "pastry", "r3": None})


def executor_leaf_nodes():
    executor = MigrationExecutor(connection)
    return executor.loader.graph.leaf_nodes()
