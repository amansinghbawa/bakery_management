"""T2-21: the code bundles. Admin-only codes must not leak into customer or service roles."""

from django.test import SimpleTestCase

from accounts.permissions import ALL_CODES, CUSTOMER_CODES, SERVICE_CODES, Code

ADMIN_ONLY = {
    Code.CATALOG_MANAGE,
    Code.INVENTORY_ADJUST,
    Code.INVENTORY_VIEW_LEDGER,
    Code.DISCOUNTS_MANAGE,
    Code.ORDERS_VIEW_ALL,
    Code.USERS_MANAGE,
    Code.ADMIN_SITE_ACCESS,
}


class CodeBundleTests(SimpleTestCase):
    def test_every_code_is_classified(self):
        self.assertEqual(ALL_CODES - CUSTOMER_CODES - SERVICE_CODES, ADMIN_ONLY)

    def test_admin_only_codes_absent_from_customer_and_service(self):
        for code in ADMIN_ONLY:
            with self.subTest(code=code.value):
                self.assertNotIn(code, CUSTOMER_CODES)
                self.assertNotIn(code, SERVICE_CODES)

    def test_service_holds_exactly_its_three_codes(self):
        self.assertEqual(
            SERVICE_CODES,
            {Code.PRODUCTS_VIEW_ACTIVE, Code.INVENTORY_VIEW, Code.REPORTS_VIEW_SALES},
        )
