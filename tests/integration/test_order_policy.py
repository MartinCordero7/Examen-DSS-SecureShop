import sys
from decimal import Decimal
from pathlib import Path
from unittest import TestCase
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "order-service-fast-api"))

from app.domain import canonical_items, line_total, read_owner


class OrderPolicyTests(TestCase):
    def test_idempotency_compares_quantities_but_does_not_depend_on_line_order(self):
        first = UUID(int=1)
        second = UUID(int=2)
        contents = canonical_items([(second, 2), (first, 3)])
        self.assertEqual(contents, canonical_items([(first, 3), (second, 2)]))
        self.assertNotEqual(contents, canonical_items([(first, 2), (second, 2)]))

    def test_money_uses_decimal(self):
        result = line_total(Decimal("0.29"), 3)
        self.assertIsInstance(result, Decimal)
        self.assertEqual(result, Decimal("0.87"))

    def test_customer_scope_and_staff_scope(self):
        own = UUID(int=1)
        other = UUID(int=2)
        self.assertEqual(read_owner(own, ["CLIENTE"]), own)
        self.assertEqual(read_owner(own, ["ADMIN"], other), other)
        self.assertIsNone(read_owner(own, ["OPERADOR"]))
        with self.assertRaises(PermissionError):
            read_owner(own, ["CLIENTE"], other)
        with self.assertRaises(PermissionError):
            read_owner(own, ["UNKNOWN"])
