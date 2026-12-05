"""Review rule for task 04: only inventory/services.py writes stock_quantity."""

import re
from pathlib import Path

from django.test import SimpleTestCase

ROOT = Path(__file__).resolve().parents[2]
ALLOWED = {ROOT / "inventory" / "services.py"}
WRITE = re.compile(r"stock_quantity\s*=(?!=)|update\([^)]*stock_quantity|F\(\"stock_quantity\"\)")


class StockWriteRuleTests(SimpleTestCase):
    def test_no_stock_writes_outside_the_service(self):
        offenders = []
        for path in ROOT.rglob("*.py"):
            parts = set(path.relative_to(ROOT).parts)
            if parts & {"tests", "migrations", ".venv", "venv"} or path in ALLOWED:
                continue
            for number, line in enumerate(path.read_text().splitlines(), 1):
                if WRITE.search(line) and "models." not in line:
                    offenders.append(f"{path.relative_to(ROOT)}:{number}: {line.strip()}")
        self.assertEqual(offenders, [])
