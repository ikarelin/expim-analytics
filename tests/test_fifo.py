import unittest
from app import calculate_fifo


class FifoTests(unittest.TestCase):
    def test_consumes_oldest_lot_first_across_sales(self):
        receipts = [
            {"id": 1, "product_id": 1, "date": "2026-12-01", "quantity": 1, "unit_cost": 800},
            {"id": 2, "product_id": 1, "date": "2026-12-03", "quantity": 3, "unit_cost": 1000},
        ]
        sales = [
            {"id": 10, "product_id": 1, "date": "2026-12-05", "quantity": 2},
            {"id": 11, "product_id": 1, "date": "2026-12-06", "quantity": 1},
        ]
        allocations, remaining = calculate_fifo(receipts, sales)
        self.assertEqual([(x["receipt_id"], x["quantity"], x["unit_cost"]) for x in allocations], [(1, 1, 800), (2, 1, 1000), (2, 1, 1000)])
        self.assertEqual(remaining[1], [{"receipt_id": 2, "quantity": 1, "unit_cost": 1000}])

    def test_rejects_sale_without_available_stock(self):
        receipts = [{"id": 1, "product_id": 1, "date": "2026-12-01", "quantity": 1, "unit_cost": 800}]
        sales = [{"id": 2, "product_id": 1, "date": "2026-12-02", "quantity": 2}]
        with self.assertRaisesRegex(ValueError, "Недостаточно остатка"):
            calculate_fifo(receipts, sales)

    def test_backdated_receipt_changes_fifo_cost_not_sale_revenue(self):
        receipts = [
            {"id": 1, "product_id": 1, "date": "2026-12-01", "quantity": 2, "unit_cost": 1000},
            {"id": 2, "product_id": 1, "date": "2026-12-02", "quantity": 2, "unit_cost": 700},
        ]
        sales = [{"id": 3, "product_id": 1, "date": "2026-12-03", "quantity": 3}]
        allocations, _ = calculate_fifo(receipts, sales)
        self.assertEqual(sum(x["quantity"] * x["unit_cost"] for x in allocations), 2700)


if __name__ == "__main__":
    unittest.main()
