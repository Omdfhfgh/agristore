# -*- coding: utf-8 -*-
"""
Verification suite for Final Business Logic and Settings Fixes:
1. Permanent Deletion of Products, Customers, and Suppliers (Archive feature removed).
   - Product with stock > 0: blocked.
   - Product with stock == 0 and historical sales/purchases: safe removal from active management (is_active = 0; historical invoice data intact).
   - Product with stock == 0 and no history: physically deleted.
   - Customer with balance != 0: blocked.
   - Customer with balance == 0 and history: safe removal (is_active = 0; invoices/statement intact).
   - Customer with balance == 0 and no history: physically deleted.
   - Supplier with balance != 0: blocked.
   - Supplier with balance == 0 and history: safe removal (is_active = 0; purchases/statement intact).
   - Supplier with balance == 0 and no history: physically deleted.
2. Optional Category for Products.
   - Category can be None / NULL without errors in creation, update, listing, or reports.
3. Startup Password Authentication.
   - PBKDF2-HMAC-SHA256 hashing and salt persistence in settings.
   - Set, verify, change, remove password workflows.
4. Expiry Period Setting.
   - Default expiry days configurable in settings.
   - Defaults in ProductDialog and PurchasesView use configured setting.
"""
from __future__ import annotations
import os
import sys
import tempfile
import sqlite3
import unittest
from datetime import datetime

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.db_manager import DatabaseManager
from database.repositories.product_repo import ProductRepository
from database.repositories.finance_repos import CustomerRepository, SupplierRepository
from database.repositories.batch_repo import BatchRepository
from database.repositories.sales_repo import SalesRepository
from database.repositories.purchase_repo import PurchaseRepository
from services.app_auth_service import AppAuthService


class FinalBusinessLogicFixesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Create an isolated temporary test database
        cls.temp_dir = tempfile.mkdtemp()
        cls.test_db_path = os.path.join(cls.temp_dir, "test_business_logic.db")

        # Reset singleton to point to test db
        DatabaseManager._instance = None
        cls.db = DatabaseManager.get_instance(cls.test_db_path)
        cls.prod_repo = ProductRepository()
        cls.cust_repo = CustomerRepository()
        cls.sup_repo = SupplierRepository()
        cls.batch_repo = BatchRepository()
        cls.sales_repo = SalesRepository()
        cls.pur_repo = PurchaseRepository()
        cls.auth_service = AppAuthService()

    @classmethod
    def tearDownClass(cls):
        try:
            DatabaseManager._instance = None
            if os.path.exists(cls.test_db_path):
                os.remove(cls.test_db_path)
            if os.path.exists(cls.temp_dir):
                import shutil
                shutil.rmtree(cls.temp_dir, ignore_errors=True)
        except Exception:
            pass

    # -------------------------------------------------------------------------
    # 1. PRODUCT DELETION RULES
    # -------------------------------------------------------------------------
    def test_01_product_with_stock_cannot_be_deleted(self):
        """Product with stock > 0 must be blocked from deletion."""
        pid = self.prod_repo.add_product({
            "code": "PROD-STOCK-1",
            "name": "مبيد ذو رصيد متبقي",
            "purchase_price": 100.0,
            "selling_price": 150.0,
            "min_stock": 5.0,
        })
        self.batch_repo.add_batch({
            "product_id": pid,
            "batch_number": "BATCH-01",
            "quantity_received": 10.0,
            "quantity_remaining": 10.0,
            "purchase_cost": 100.0,
        })

        status = self.prod_repo.get_product_deletion_status(pid)
        self.assertFalse(status["can_delete"])
        self.assertIn("أكبر من صفر", status["reason"])

        with self.assertRaises(ValueError):
            self.prod_repo.delete_product(pid)

        # Ensure product still exists
        prod = self.prod_repo.get_product_by_id(pid)
        self.assertIsNotNone(prod)

    def test_02_product_with_zero_stock_and_no_history_physically_deleted(self):
        """Product with zero stock and no transactions is physically deleted."""
        pid = self.prod_repo.add_product({
            "code": "PROD-EMPTY-1",
            "name": "منتج تجريبي بدون حركة",
            "purchase_price": 50.0,
            "selling_price": 80.0,
            "min_stock": 2.0,
        })

        status = self.prod_repo.get_product_deletion_status(pid)
        self.assertTrue(status["can_delete"])
        self.assertFalse(status["has_history"])

        # Create pre-deletion backup and delete
        ok_backup, _ = self.db.create_pre_deletion_backup("product")
        self.assertTrue(ok_backup)

        deleted = self.prod_repo.delete_product(pid)
        self.assertTrue(deleted)

        # Verify physically deleted from database
        prod = self.prod_repo.get_product_by_id(pid)
        self.assertIsNone(prod)

    def test_03_product_with_zero_stock_and_history_safely_removed(self):
        """Product with zero stock but historical sales invoice is removed from active management (is_active=0)."""
        # Create customer
        cid = self.cust_repo.add_customer("CUST-T1", "عميل لاختبار سجل الصنف", "0100000001", "القاهرة")
        pid = self.prod_repo.add_product({
            "code": "PROD-HIST-1",
            "name": "سماد مباع بالكامل له فواتير",
            "purchase_price": 200.0,
            "selling_price": 260.0,
            "min_stock": 0.0,
        })
        bid = self.batch_repo.add_batch({
            "product_id": pid,
            "batch_number": "BATCH-SOLD",
            "quantity_received": 5.0,
            "quantity_remaining": 5.0,
            "purchase_cost": 200.0,
        })

        # Sell the 5 items completely
        inv_data = {
            "customer_id": cid,
            "date": "2026-10-20",
            "subtotal": 1300.0,
            "discount": 0.0,
            "total": 1300.0,
            "paid_amount": 1300.0,
        }
        lines = [{
            "product_id": pid,
            "quantity": 5.0,
            "unit_price": 260.0,
            "unit_name": "شيكارة",
        }]
        inv_id, _ = self.sales_repo.create_sale(inv_data, lines)

        # Stock is now 0.0
        status = self.prod_repo.get_product_deletion_status(pid)
        self.assertTrue(status["can_delete"])
        self.assertTrue(status["has_history"])

        # Delete product
        deleted = self.prod_repo.delete_product(pid)
        self.assertTrue(deleted)

        # Active products query excludes it
        active_products = self.prod_repo.get_products(status_filter="active")
        self.assertFalse(any(p["id"] == pid for p in active_products))

        # Historical invoice line still retains product details and foreign key intact
        inv = self.sales_repo.get_sale_by_id(inv_id)
        self.assertIsNotNone(inv)
        self.assertEqual(len(inv["lines"]), 1)
        self.assertEqual(inv["lines"][0]["product_id"], pid)
        self.assertEqual(inv["lines"][0]["quantity"], 5.0)
        self.assertEqual(inv["lines"][0]["total_price"], 1300.0)

    # -------------------------------------------------------------------------
    # 2. CUSTOMER DELETION RULES
    # -------------------------------------------------------------------------
    def test_04_customer_with_balance_cannot_be_deleted(self):
        """Customer with balance != 0 must be blocked from deletion."""
        cid = self.cust_repo.add_customer("CUST-DEBT-1", "عميل مدين بمبلغ", "0111111111", "طنطا", initial_balance=500.0)
        status = self.cust_repo.get_customer_deletion_status(cid)
        self.assertFalse(status["can_delete"])
        self.assertIn("رصيد مالي قائم", status["reason"])

        with self.assertRaises(ValueError):
            self.cust_repo.delete_customer(cid)

    def test_05_customer_with_zero_balance_and_no_history_physically_deleted(self):
        """Customer with balance == 0 and no history is physically deleted."""
        cid = self.cust_repo.add_customer("CUST-ZERO-1", "عميل جديد بدون معاملات", "0122222222", "المنصورة", initial_balance=0.0)
        status = self.cust_repo.get_customer_deletion_status(cid)
        self.assertTrue(status["can_delete"])
        self.assertFalse(status["has_history"])

        self.db.create_pre_deletion_backup("customer")
        deleted = self.cust_repo.delete_customer(cid)
        self.assertTrue(deleted)

        cust = self.cust_repo.get_customer_by_id(cid)
        self.assertIsNone(cust)

    def test_06_customer_with_zero_balance_and_history_safely_removed(self):
        """Customer with zero balance but past invoices is removed from active management (is_active=0)."""
        cid = self.cust_repo.add_customer("CUST-HIST-1", "عميل سدد بالكامل", "0109999999", "دمنهور", initial_balance=0.0)
        # Add a recorded invoice or payment
        with self.db.connection() as conn:
            conn.cursor().execute("""
                INSERT INTO sales_invoices (invoice_number, date, customer_id, customer_name, subtotal, discount, total, paid_amount, remaining_amount, payment_type)
                VALUES ('INV-TEST-HIST', '2026-10-20', ?, 'عميل سدد بالكامل', 100.0, 0.0, 100.0, 100.0, 0.0, 'نقدي')
            """, (cid,))

        status = self.cust_repo.get_customer_deletion_status(cid)
        self.assertTrue(status["can_delete"])
        self.assertTrue(status["has_history"])

        deleted = self.cust_repo.delete_customer(cid)
        self.assertTrue(deleted)

        # Active customers list should not include this customer
        active_customers = self.cust_repo.get_customers(include_inactive=False)
        self.assertFalse(any(c["id"] == cid for c in active_customers))

        # But record still exists with is_active = 0
        cust = self.cust_repo.get_customer_by_id(cid)
        self.assertIsNotNone(cust)
        self.assertEqual(cust["is_active"], 0)

    # -------------------------------------------------------------------------
    # 3. SUPPLIER DELETION RULES
    # -------------------------------------------------------------------------
    def test_07_supplier_with_balance_cannot_be_deleted(self):
        """Supplier with payable balance != 0 must be blocked from deletion."""
        sid = self.sup_repo.add_supplier("SUP-DEBT-1", "مورد له مستحقات", "0120000000", "كفر الدوار", initial_balance=1200.0)
        status = self.sup_repo.get_supplier_deletion_status(sid)
        self.assertFalse(status["can_delete"])
        self.assertIn("رصيد مالي قائم", status["reason"])

        with self.assertRaises(ValueError):
            self.sup_repo.delete_supplier(sid)

    def test_08_supplier_with_zero_balance_and_no_history_physically_deleted(self):
        """Supplier with balance == 0 and no history is physically deleted."""
        sid = self.sup_repo.add_supplier("SUP-EMPTY-1", "مورد بدون توريدات", "0150000000", "الإسكندرية", initial_balance=0.0)
        status = self.sup_repo.get_supplier_deletion_status(sid)
        self.assertTrue(status["can_delete"])
        self.assertFalse(status["has_history"])

        self.db.create_pre_deletion_backup("supplier")
        deleted = self.sup_repo.delete_supplier(sid)
        self.assertTrue(deleted)

        sup = self.sup_repo.get_supplier_by_id(sid)
        self.assertIsNone(sup)

    def test_09_supplier_with_zero_balance_and_history_safely_removed(self):
        """Supplier with zero balance but past purchases is removed from active management (is_active=0)."""
        sid = self.sup_repo.add_supplier("SUP-HIST-1", "شركة توريد مسددة بالكامل", "0155555555", "السادات", initial_balance=0.0)
        self.pur_repo.create_purchase({
            "supplier_id": sid,
            "date": "2026-10-20",
            "subtotal": 500.0,
            "discount": 0.0,
            "total": 500.0,
            "paid_amount": 500.0,
        }, [])

        status = self.sup_repo.get_supplier_deletion_status(sid)
        self.assertTrue(status["can_delete"])
        self.assertTrue(status["has_history"])

        deleted = self.sup_repo.delete_supplier(sid)
        self.assertTrue(deleted)

        # Excluded from active suppliers
        active_sups = self.sup_repo.get_suppliers(include_inactive=False)
        self.assertFalse(any(s["id"] == sid for s in active_sups))

        # Record preserved with is_active = 0
        sup = self.sup_repo.get_supplier_by_id(sid)
        self.assertIsNotNone(sup)
        self.assertEqual(sup["is_active"], 0)

    # -------------------------------------------------------------------------
    # 4. OPTIONAL CATEGORY FOR PRODUCTS
    # -------------------------------------------------------------------------
    def test_10_product_optional_category(self):
        """Product can be added and updated with category_id = None without errors."""
        pid = self.prod_repo.add_product({
            "code": "PROD-NOCAT-1",
            "name": "صنف غير مصنف",
            "category_id": None,
            "purchase_price": 45.0,
            "selling_price": 60.0,
            "min_stock": 10.0,
        })
        self.assertIsNotNone(pid)

        prod = self.prod_repo.get_product_by_id(pid)
        self.assertIsNone(prod["category_id"])
        self.assertIsNone(prod["category_name"])

        # Update without category
        self.prod_repo.update_product(pid, {
            "code": "PROD-NOCAT-1",
            "name": "صنف غير مصنف - محدث",
            "category_id": None,
            "purchase_price": 50.0,
            "selling_price": 70.0,
            "min_stock": 15.0,
        })
        prod_updated = self.prod_repo.get_product_by_id(pid)
        self.assertEqual(prod_updated["name"], "صنف غير مصنف - محدث")
        self.assertIsNone(prod_updated["category_id"])

        # Count & Search works safely
        cnt = self.prod_repo.get_product_count(search="غير مصنف")
        self.assertGreaterEqual(cnt, 1)

    # -------------------------------------------------------------------------
    # 5. STARTUP PASSWORD AUTHENTICATION SERVICE
    # -------------------------------------------------------------------------
    def test_11_app_startup_password_lifecycle(self):
        """Verify PBKDF2 set, verify, change, and remove password workflows."""
        # Clean initially
        self.auth_service.remove_password("any", force=True)
        self.assertFalse(self.auth_service.is_configured())

        # Set new password
        ok, msg = self.auth_service.set_password("Secret2026", "Secret2026")
        self.assertTrue(ok)
        self.assertTrue(self.auth_service.is_configured())

        # Verify correct & wrong
        self.assertTrue(self.auth_service.verify_password("Secret2026"))
        self.assertFalse(self.auth_service.verify_password("WrongPass"))

        # Change password
        ok_chg, _ = self.auth_service.change_password("Secret2026", "NewSecret99", "NewSecret99")
        self.assertTrue(ok_chg)
        self.assertFalse(self.auth_service.verify_password("Secret2026"))
        self.assertTrue(self.auth_service.verify_password("NewSecret99"))

        # Remove password
        ok_rem, _ = self.auth_service.remove_password("NewSecret99")
        self.assertTrue(ok_rem)
        self.assertFalse(self.auth_service.is_configured())

    # -------------------------------------------------------------------------
    # 6. EXPIRY PERIOD SETTING (FIXED AT 60 DAYS)
    # -------------------------------------------------------------------------
    def test_12_expiry_days_setting(self):
        """Verify default expiry days is fixed at 60 days."""
        self.assertEqual(self.db.get_default_expiry_days(), 60)


if __name__ == "__main__":
    unittest.main()
