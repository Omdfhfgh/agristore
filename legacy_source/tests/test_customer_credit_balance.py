"""
Comprehensive Verification Tests for Customer Overpayment and Credit Balance
Tests scenarios A, B, C, D, E, F, G using a disposable test database.
"""
from __future__ import annotations
import os
import sys
import tempfile
import unittest
import shutil

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from database.db_manager import DatabaseManager
from database.repositories.sales_repo import SalesRepository
from database.repositories.purchase_repo import PurchaseRepository
from database.repositories.finance_repos import CustomerRepository, SupplierRepository
from database.repositories.product_repo import ProductRepository


class TestCustomerCreditAndOverpayment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.stdout.reconfigure(encoding="utf-8")
        cls.temp_dir = tempfile.mkdtemp(prefix="agristore_test_credit_")
        cls.test_db_path = os.path.join(cls.temp_dir, "test_agristore.db")

        # Initialize fresh database schema on disposable test db
        DatabaseManager._instance = None
        cls.db = DatabaseManager(db_path=cls.test_db_path)

        cls.sales_repo = SalesRepository()
        cls.sales_repo.db = cls.db
        cls.purchase_repo = PurchaseRepository()
        cls.purchase_repo.db = cls.db
        cls.cust_repo = CustomerRepository()
        cls.cust_repo.db = cls.db
        cls.sup_repo = SupplierRepository()
        cls.sup_repo.db = cls.db
        cls.prod_repo = ProductRepository()
        cls.prod_repo.db = cls.db

        # Seed products and batch stock for sales testing
        with cls.db.connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO products (code, name, barcode, purchase_price, selling_price, min_stock, is_active)
                VALUES ('PROD-001', 'سماد يوريا ممتاز', '111111', 50.0, 100.0, 5, 1)
            """)
            cls.prod_id = cur.lastrowid

            cur.execute("""
                INSERT INTO batches (product_id, batch_number, expiry_date, quantity_received, quantity_remaining, purchase_cost)
                VALUES (?, 'BATCH-TEST-01', '2028-12-31', 500, 500, 50.0)
            """, (cls.prod_id,))
            cls.batch_id = cur.lastrowid

    @classmethod
    def tearDownClass(cls):
        DatabaseManager._instance = None
        DatabaseManager.get_instance()
        shutil.rmtree(cls.temp_dir, ignore_errors=True)

    def _create_customer(self, name="عميل تجربة", initial_balance=0.0):
        with self.db.connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO customers (name, phone, balance, is_active)
                VALUES (?, '0100000000', ?, 1)
            """, (name, initial_balance))
            return cur.lastrowid

    def _create_supplier(self, name="مورد تجربة", initial_balance=0.0):
        with self.db.connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO suppliers (name, phone, balance, is_active)
                VALUES (?, '0110000000', ?, 1)
            """, (name, initial_balance))
            return cur.lastrowid

    def test_scenario_a_underpayment_creates_debt(self):
        """
        Scenario A:
        Invoice total 100, customer pays 70: outstanding customer debt = 30.
        """
        cid = self._create_customer("عميل السيناريو A", 0.0)
        lines = [{"product_id": self.prod_id, "quantity": 1, "unit_price": 100.0}]

        inv_id, inv_no = self.sales_repo.create_sale({
            "customer_id": cid,
            "total": 100.0,
            "paid_amount": 70.0,
            "date": "2026-10-16",
        }, lines)

        sale = self.sales_repo.get_sale_by_id(inv_id)
        self.assertEqual(float(sale["total"]), 100.0)
        self.assertEqual(float(sale["paid_amount"]), 70.0)
        self.assertEqual(float(sale["remaining_amount"]), 30.0)

        cust = self.cust_repo.get_customer_by_id(cid)
        self.assertEqual(float(cust["balance"]), 30.0, "Customer debt must be 30")

        ledger = self.cust_repo.get_customer_ledger(cid)
        self.assertEqual(ledger[-1]["balance"], 30.0, "Ledger balance must be 30")

    def test_scenario_b_exact_payment_settles_invoice(self):
        """
        Scenario B:
        Invoice total 100, customer pays 100: outstanding debt = 0.
        """
        cid = self._create_customer("عميل السيناريو B", 0.0)
        lines = [{"product_id": self.prod_id, "quantity": 1, "unit_price": 100.0}]

        inv_id, inv_no = self.sales_repo.create_sale({
            "customer_id": cid,
            "total": 100.0,
            "paid_amount": 100.0,
            "date": "2026-10-16",
        }, lines)

        sale = self.sales_repo.get_sale_by_id(inv_id)
        self.assertEqual(float(sale["total"]), 100.0)
        self.assertEqual(float(sale["paid_amount"]), 100.0)
        self.assertEqual(float(sale["remaining_amount"]), 0.0)

        cust = self.cust_repo.get_customer_by_id(cid)
        self.assertEqual(float(cust["balance"]), 0.0, "Customer balance must be 0")

        ledger = self.cust_repo.get_customer_ledger(cid)
        self.assertEqual(ledger[-1]["balance"], 0.0, "Ledger balance must be 0")

    def test_scenario_c_overpayment_creates_credit(self):
        """
        Scenario C:
        Invoice total 100, customer pays 130: outstanding debt = 0 and customer credit = 30.
        """
        cid = self._create_customer("عميل السيناريو C", 0.0)
        lines = [{"product_id": self.prod_id, "quantity": 1, "unit_price": 100.0}]

        inv_id, inv_no = self.sales_repo.create_sale({
            "customer_id": cid,
            "total": 100.0,
            "paid_amount": 130.0,
            "date": "2026-10-16",
        }, lines)

        sale = self.sales_repo.get_sale_by_id(inv_id)
        self.assertEqual(float(sale["total"]), 100.0)
        self.assertEqual(float(sale["remaining_amount"]), 0.0, "Outstanding debt on invoice must be 0")

        cust = self.cust_repo.get_customer_by_id(cid)
        self.assertEqual(float(cust["balance"]), -30.0, "Customer balance must be -30 (credit of 30 in customer favor)")

        ledger = self.cust_repo.get_customer_ledger(cid)
        self.assertEqual(ledger[-1]["balance"], -30.0, "Ledger running balance must be -30 (customer credit of 30)")

    def test_scenario_d_credit_offsets_subsequent_invoice(self):
        """
        Scenario D:
        Following C (customer has 30 credit):
        The customer later receives a new invoice for 50: apply 30 credit automatically, leaving 20 outstanding.
        """
        cid = self._create_customer("عميل السيناريو D", 0.0)
        lines1 = [{"product_id": self.prod_id, "quantity": 1, "unit_price": 100.0}]

        # 1. Invoice 1: Total 100, pays 130 -> credit 30
        self.sales_repo.create_sale({
            "customer_id": cid,
            "total": 100.0,
            "paid_amount": 130.0,
            "date": "2026-10-16",
        }, lines1)

        cust_after_c = self.cust_repo.get_customer_by_id(cid)
        self.assertEqual(float(cust_after_c["balance"]), -30.0)

        # 2. Invoice 2: Total 50, cash paid 0 -> apply 30 credit automatically, leaving 20 outstanding
        lines2 = [{"product_id": self.prod_id, "quantity": 0.5, "unit_price": 100.0}]
        inv_id2, inv_no2 = self.sales_repo.create_sale({
            "customer_id": cid,
            "total": 50.0,
            "paid_amount": 0.0,
            "date": "2026-10-17",
        }, lines2)

        sale2 = self.sales_repo.get_sale_by_id(inv_id2)
        self.assertEqual(float(sale2["total"]), 50.0)
        self.assertEqual(float(sale2["paid_amount"]), 30.0, "Paid amount should reflect 30 credit applied")
        self.assertEqual(float(sale2["remaining_amount"]), 20.0, "Outstanding debt on invoice 2 must be 20")

        cust_after_d = self.cust_repo.get_customer_by_id(cid)
        self.assertEqual(float(cust_after_d["balance"]), 20.0, "Outstanding customer debt must be 20")

        ledger = self.cust_repo.get_customer_ledger(cid)
        self.assertEqual(ledger[-1]["balance"], 20.0, "Final ledger balance must be 20")

    def test_scenario_e_partial_credit_offset_leaving_no_unused_credit(self):
        """
        Scenario E:
        The customer has 20 credit, later receives a new invoice for 40:
        apply the remaining 20 credit automatically, leaving 20 outstanding and no unused credit.
        """
        # Customer with 20 credit (-20.0)
        cid = self._create_customer("عميل السيناريو E", -20.0)

        lines = [{"product_id": self.prod_id, "quantity": 0.4, "unit_price": 100.0}]
        inv_id, inv_no = self.sales_repo.create_sale({
            "customer_id": cid,
            "total": 40.0,
            "paid_amount": 0.0,
            "date": "2026-10-16",
        }, lines)

        sale = self.sales_repo.get_sale_by_id(inv_id)
        self.assertEqual(float(sale["total"]), 40.0)
        self.assertEqual(float(sale["paid_amount"]), 20.0, "Applied credit of 20")
        self.assertEqual(float(sale["remaining_amount"]), 20.0, "Remaining debt is 20")

        cust = self.cust_repo.get_customer_by_id(cid)
        self.assertEqual(float(cust["balance"]), 20.0, "Outstanding customer debt is 20, no unused credit")

    def test_scenario_f_ledger_and_statement_agreement(self):
        """
        Scenario F:
        The customer's account statement, displayed balance, and invoice history
        agree with the ledger after each transaction.
        """
        cid = self._create_customer("عميل السيناريو F", 0.0)

        # Step 1: Invoice 100, pays 70
        self.sales_repo.create_sale({
            "customer_id": cid,
            "total": 100.0,
            "paid_amount": 70.0,
            "date": "2026-10-01",
        }, [{"product_id": self.prod_id, "quantity": 1, "unit_price": 100.0}])

        c1 = self.cust_repo.get_customer_by_id(cid)
        l1 = self.cust_repo.get_customer_ledger(cid)
        invs1 = self.cust_repo.get_customer_invoices(cid)
        self.assertEqual(float(c1["balance"]), 30.0)
        self.assertEqual(l1[-1]["balance"], 30.0)
        self.assertEqual(float(invs1[0]["remaining_amount"]), 30.0)

        # Step 2: Payment of 50 via record_payment (overpaying debt by 20 -> credit 20)
        self.cust_repo.record_payment(cid, 50.0, "2026-10-05", "دفعة نقدية")

        c2 = self.cust_repo.get_customer_by_id(cid)
        l2 = self.cust_repo.get_customer_ledger(cid)
        self.assertEqual(float(c2["balance"]), -20.0)
        self.assertEqual(l2[-1]["balance"], -20.0)

        # Step 3: New invoice of 30, pays 0 -> 20 credit applied, 10 debt remaining
        self.sales_repo.create_sale({
            "customer_id": cid,
            "total": 30.0,
            "paid_amount": 0.0,
            "date": "2026-10-10",
        }, [{"product_id": self.prod_id, "quantity": 0.3, "unit_price": 100.0}])

        c3 = self.cust_repo.get_customer_by_id(cid)
        l3 = self.cust_repo.get_customer_ledger(cid)
        invs3 = self.cust_repo.get_customer_invoices(cid)
        self.assertEqual(float(c3["balance"]), 10.0)
        self.assertEqual(l3[-1]["balance"], 10.0)
        # Most recent invoice remaining debt = 10
        self.assertEqual(float(invs3[0]["remaining_amount"]), 10.0)

    def test_scenario_g_supplier_advance_and_no_duplicate_credits(self):
        """
        Scenario G:
        Verify that supplier advance-payment behavior still works and that customer
        payments and credits are never duplicated.
        """
        # 1. Supplier advance payment behavior
        sid = self._create_supplier("مورد السيناريو G", 0.0)
        pur_id, pur_no = self.purchase_repo.create_purchase({
            "supplier_id": sid,
            "total": 100.0,
            "paid_amount": 130.0,
            "date": "2026-10-16",
        }, [{
            "product_id": self.prod_id,
            "quantity": 2,
            "unit_cost": 50.0,
        }])

        sup = self.sup_repo.get_supplier_by_id(sid)
        self.assertEqual(float(sup["balance"]), -30.0, "Supplier balance must be -30 (prepayment by store)")

        sup_ledger = self.sup_repo.get_supplier_ledger(sid)
        self.assertEqual(sup_ledger[-1]["balance"], -30.0, "Supplier ledger balance must be -30")

        # 2. No duplicate customer payments check
        cid = self._create_customer("عميل منع التكرار", 0.0)
        # Sale 1: 100, pays 130
        self.sales_repo.create_sale({
            "customer_id": cid,
            "total": 100.0,
            "paid_amount": 130.0,
            "date": "2026-10-16",
        }, [{"product_id": self.prod_id, "quantity": 1, "unit_price": 100.0}])

        # Sale 2: 50, pays 0 (30 credit applied)
        self.sales_repo.create_sale({
            "customer_id": cid,
            "total": 50.0,
            "paid_amount": 0.0,
            "date": "2026-10-17",
        }, [{"product_id": self.prod_id, "quantity": 0.5, "unit_price": 100.0}])

        with self.db.connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*), SUM(amount) FROM customer_payments WHERE customer_id = ?", (cid,))
            count, total_payments = cur.fetchone()

        # Customer only paid 130 once in cash. Total payments must be exactly 130 and count must be 1
        self.assertEqual(count, 1, "There must be exactly 1 payment record, credit application must NOT insert fake payments")
        self.assertEqual(float(total_payments), 130.0, "Total recorded payments must equal actual paid amount (130)")


if __name__ == "__main__":
    unittest.main()
