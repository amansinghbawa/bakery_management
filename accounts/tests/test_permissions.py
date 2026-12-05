"""T2-21: the code bundles. Admin-only codes must not leak into the customer role."""

from django.test import SimpleTestCase

from accounts.permissions import ALL_CODES, CUSTOMER_CODES, ROLE_BUNDLES, Code

ADMIN_ONLY = {
    Code.CATALOG_MANAGE,
    Code.INVENTORY_VIEW,
    Code.INVENTORY_ADJUST,
    Code.INVENTORY_VIEW_LEDGER,
    Code.DISCOUNTS_MANAGE,
    Code.ORDERS_VIEW_ALL,
    Code.USERS_MANAGE,
    Code.ADMIN_SITE_ACCESS,
}


class CodeBundleTests(SimpleTestCase):
    def test_every_code_is_classified(self):
        self.assertEqual(ALL_CODES - CUSTOMER_CODES, ADMIN_ONLY)

    def test_admin_only_codes_absent_from_customer(self):
        for code in ADMIN_ONLY:
            with self.subTest(code=code.value):
                self.assertNotIn(code, CUSTOMER_CODES)
                self.assertIn(code, ROLE_BUNDLES["ADMIN"])
