"""
The previous balance (رصيد سابق) line on a sales invoice.
=========================================================
Proves the four things that can go wrong with it:

1. The figure is what the customer owed before this invoice, not the invoice total
   and not the running balance after it.
2. It stays put. Paying the invoice afterwards, or writing another invoice later,
   does not change the previous balance of an old invoice, so a reprint is honest.
3. Zero prints nothing: a walk-in customer, a first invoice and a fully paid
   customer must produce exactly the document they produced before this change.
4. The A4 invoice and the thermal receipt print the same figures, in both paper
   widths, because both read them from services/invoice_balance_service.py.

Run from the repository root:

    python -m unittest tests.test_previous_balance -v
"""
import os
import sys
import shutil
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from database.db_manager import DatabaseManager
from database.repositories.sales_repo import SalesRepository
from database.repositories.finance_repos import CustomerRepository
from services.invoice_balance_service import (
    GRAND_TOTAL_LABEL,
    PREVIOUS_BALANCE_LABEL,
    REMAINING_ON_CUSTOMER_LABEL,
    totals_with_previous,
)


class TestPreviousBalance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        cls.temp_dir = tempfile.mkdtemp(prefix="agristore_test_prevbal_")
        cls.db_path = os.path.join(cls.temp_dir, "test_agristore.db")

        DatabaseManager._instance = None
        cls.db = DatabaseManager(db_path=cls.db_path)

        cls.sales_repo = SalesRepository()
        cls.sales_repo.db = cls.db
        cls.cust_repo = CustomerRepository()
        cls.cust_repo.db = cls.db

        with cls.db.connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO products (code, name, barcode, purchase_price, selling_price, min_stock, is_active)
                VALUES ('PROD-PB', 'سماد يوريا 50 كجم', '222222', 50.0, 100.0, 5, 1)
            """)
            cls.prod_id = cur.lastrowid
            cur.execute("""
                INSERT INTO batches (product_id, batch_number, expiry_date,
                                     quantity_received, quantity_remaining, purchase_cost)
                VALUES (?, 'BATCH-PB', '2028-12-31', 1000, 1000, 50.0)
            """, (cls.prod_id,))

    @classmethod
    def tearDownClass(cls):
        DatabaseManager._instance = None
        DatabaseManager.get_instance()
        shutil.rmtree(cls.temp_dir, ignore_errors=True)

    # -- helpers -------------------------------------------------------
    def _customer(self, name, initial_balance=0.0):
        with self.db.connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO customers (name, phone, balance, is_active) VALUES (?, '0100000000', ?, 1)",
                (name, initial_balance),
            )
            return cur.lastrowid

    def _sale(self, customer_id, qty, price, paid, date, time):
        total = round(qty * price, 2)
        inv_id, inv_no = self.sales_repo.create_sale(
            {
                "date": date,
                "invoice_time": time,
                "customer_id": customer_id,
                "customer_name": "عميل اختبار",
                "subtotal": total,
                "discount": 0.0,
                "total": total,
                "paid_amount": paid,
            },
            [{
                "product_id": self.prod_id,
                "product_name": "سماد يوريا 50 كجم",
                "quantity": qty,
                "unit_price": price,
                "unit_name": "شيكارة",
            }],
        )
        return inv_id, inv_no

    # -- 1. the figure itself ------------------------------------------
    def test_previous_balance_is_the_old_debt(self):
        cid = self._customer("عميل عليه قديم")
        old_id, _ = self._sale(cid, 3, 100.0, 100.0, "2026-12-01", "09:00:00")   # 300, 100 paid -> 200 old
        new_id, _ = self._sale(cid, 2, 100.0, 200.0, "2026-12-05", "10:00:00")   # 200, fully paid

        self.assertAlmostEqual(self.cust_repo.get_balance_before_invoice(cid, new_id), 200.0, places=2)
        self.assertAlmostEqual(self.cust_repo.get_balance_before_invoice(cid, old_id), 0.0, places=2)

        inv = self.sales_repo.get_sale_by_id(new_id)
        balance = totals_with_previous(inv)
        self.assertTrue(balance["show"])
        self.assertAlmostEqual(balance["previous"], 200.0, places=2)
        self.assertAlmostEqual(balance["invoice_total"], 200.0, places=2)
        self.assertAlmostEqual(balance["grand_total"], 400.0, places=2)
        # Fully paid invoice, but he still owes the old 200
        self.assertAlmostEqual(balance["remaining_on_customer"], 200.0, places=2)

    def test_opening_balance_counts(self):
        cid = self._customer("عميل برصيد افتتاحي", initial_balance=750.0)
        inv_id, _ = self._sale(cid, 1, 100.0, 100.0, "2026-12-06", "09:00:00")
        self.assertAlmostEqual(self.cust_repo.get_balance_before_invoice(cid, inv_id), 750.0, places=2)

    # -- 2. it stays put ------------------------------------------------
    def test_paying_later_does_not_move_an_old_invoice(self):
        cid = self._customer("عميل بيسدد بعدين")
        self._sale(cid, 5, 100.0, 0.0, "2026-12-01", "09:00:00")        # 500 unpaid
        inv_id, _ = self._sale(cid, 1, 100.0, 0.0, "2026-12-02", "09:00:00")

        before = self.cust_repo.get_balance_before_invoice(cid, inv_id)
        self.assertAlmostEqual(before, 500.0, places=2)

        self.cust_repo.record_payment(cid, 300.0, "2026-12-03", "سداد جزء من القديم")
        self._sale(cid, 1, 100.0, 100.0, "2026-12-04", "09:00:00")

        self.assertAlmostEqual(
            self.cust_repo.get_balance_before_invoice(cid, inv_id), before, places=2,
            msg="A reprint of an old invoice must show the same previous balance it showed that day",
        )

    def test_previous_balance_matches_the_statement_row_above(self):
        cid = self._customer("عميل كشف حساب")
        self._sale(cid, 4, 100.0, 100.0, "2026-12-01", "09:00:00")
        self.cust_repo.record_payment(cid, 50.0, "2026-12-02", "دفعة")
        inv_id, inv_no = self._sale(cid, 2, 100.0, 0.0, "2026-12-03", "09:00:00")

        ledger = self.cust_repo.get_customer_ledger(cid)
        position = next(
            i for i, row in enumerate(ledger)
            if row["type"] == "SALE" and row["reference"] == inv_no
        )
        statement_before = ledger[position - 1]["balance"] if position > 0 else 0.0
        self.assertAlmostEqual(
            self.cust_repo.get_balance_before_invoice(cid, inv_id), statement_before, places=2
        )

    # -- 3. zero prints nothing ----------------------------------------
    def test_zero_previous_balance_prints_nothing(self):
        cid = self._customer("عميل أول فاتورة")
        first_id, _ = self._sale(cid, 2, 100.0, 200.0, "2026-12-07", "09:00:00")
        inv = self.sales_repo.get_sale_by_id(first_id)
        balance = totals_with_previous(inv)
        self.assertFalse(balance["show"])
        self.assertAlmostEqual(balance["previous"], 0.0, places=2)
        # With no old money the document's own figures are untouched
        self.assertAlmostEqual(balance["grand_total"], balance["invoice_total"], places=2)
        self.assertAlmostEqual(balance["remaining_on_customer"], balance["remaining"], places=2)

        walk_in = self.sales_repo.get_sale_by_id(first_id)
        walk_in.pop("customer_id", None)
        self.assertFalse(totals_with_previous(walk_in)["show"])

    def test_customer_credit_is_not_an_old_debt(self):
        cid = self._customer("عميل له رصيد")
        # An overpayment leaves the customer in credit, not in debt
        self._sale(cid, 1, 100.0, 300.0, "2026-12-08", "09:00:00")
        inv_id, _ = self._sale(cid, 1, 100.0, 100.0, "2026-12-09", "09:00:00")
        self.assertLessEqual(self.cust_repo.get_balance_before_invoice(cid, inv_id), 0.0)
        self.assertFalse(totals_with_previous(self.sales_repo.get_sale_by_id(inv_id))["show"])

    # -- 4. both documents carry the same figures ----------------------
    def test_a4_and_both_receipt_widths_print_the_same_figures(self):
        from services.invoice_render_service import InvoiceRenderService
        from services.receipt_print_service import ReceiptPrintService

        cid = self._customer("عميل الطباعة")
        self._sale(cid, 3, 100.0, 100.0, "2026-12-10", "09:00:00")   # 200 old
        inv_id, _ = self._sale(cid, 2, 100.0, 50.0, "2026-12-11", "10:30:00")
        inv = self.sales_repo.get_sale_by_id(inv_id)
        balance = totals_with_previous(inv)

        def totals_block(page_html: str) -> str:
            """The invoice's totals table, without the stylesheet around it."""
            body = page_html.split("</style>", 1)[-1]
            start = body.find('class="totals-table"')
            end = body.find("</table>", start)
            return body[start:end] if start >= 0 and end >= 0 else ""

        html = InvoiceRenderService().render_sales_invoice(inv)
        self.assertIn(PREVIOUS_BALANCE_LABEL, html)
        self.assertIn(GRAND_TOTAL_LABEL, html)
        self.assertIn(REMAINING_ON_CUSTOMER_LABEL, html)
        self.assertIn("400", html)      # 200 old + 200 this invoice
        self.assertIn("350", html)      # 200 old + 150 still unpaid on this invoice

        receipts = ReceiptPrintService()
        for paper in (receipts.PAPER_58, receipts.PAPER_80):
            text = receipts.build_document(inv, paper).toPlainText()
            self.assertIn(PREVIOUS_BALANCE_LABEL, text, "paper %s" % paper)
            self.assertIn(GRAND_TOTAL_LABEL, text, "paper %s" % paper)
            self.assertIn(REMAINING_ON_CUSTOMER_LABEL, text, "paper %s" % paper)
            self.assertIn("200", text, "paper %s" % paper)
            self.assertIn("400", text, "paper %s" % paper)
            self.assertIn("350", text, "paper %s" % paper)

        # And with nothing owed from before, neither document mentions the line
        first_cid = self._customer("عميل بدون قديم")
        clean_id, _ = self._sale(first_cid, 1, 100.0, 100.0, "2026-12-12", "09:00:00")
        clean = self.sales_repo.get_sale_by_id(clean_id)
        clean_totals = totals_block(InvoiceRenderService().render_sales_invoice(clean))
        self.assertTrue(clean_totals, "the totals table is still there")
        self.assertNotIn(PREVIOUS_BALANCE_LABEL, clean_totals)
        self.assertNotIn(GRAND_TOTAL_LABEL, clean_totals)
        for paper in (receipts.PAPER_58, receipts.PAPER_80):
            self.assertNotIn(PREVIOUS_BALANCE_LABEL, receipts.build_document(clean, paper).toPlainText())


if __name__ == "__main__":
    unittest.main(verbosity=2)
