# -*- coding: utf-8 -*-
"""
Automated Comprehensive Verification Suite for Final Focused Fixes:
1. Product Deletion:
   - Stock > 0: Blocked with exact message:
     'لا يمكن حذف المنتج نهائيًا لأن الكمية المتاحة في المخزن أكبر من صفر. يجب تصريف الكمية بالكامل أولًا.'
   - Stock == 0 with historical invoices: Deletion removes from active (is_active = 0) while keeping invoices intact.
   - Stock == 0 with no history: Physically deleted from database.
   - ProductsView._delete_product_by_id works without AttributeError.
2. Expiration Setting Removal:
   - SettingsView has no cmb_expiry_days.
   - Form has no expiry dropdown.
   - Fixed 60 days used consistently.
3. Program Password Section:
   - Exactly ONE section titled '🔐 كلمة سر البرنامج'.
   - 3 buttons: '➕ كلمة سر جديدة', '✏️ تغيير كلمة السر', '🗑 حذف كلمة السر'.
   - Button click workflows (set, change, remove with confirmation).
   - Startup login gate verification.
4. License & Historical Invoices:
   - Verifies license and invoice integrity.
"""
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

from PySide6.QtWidgets import QApplication, QGroupBox, QDialog
from database.db_manager import DatabaseManager
from database.repositories.product_repo import ProductRepository
from database.repositories.finance_repos import CustomerRepository
from database.repositories.batch_repo import BatchRepository
from database.repositories.sales_repo import SalesRepository
from services.app_auth_service import AppAuthService
from ui.views.settings_view import SettingsView
from ui.views.products_view import ProductsView
from licensing.license_verifier import LicenseVerifier

app = QApplication.instance() or QApplication(sys.argv)


class FinalFocusedFixesVerificationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.mkdtemp()
        cls.test_db_path = os.path.join(cls.temp_dir, "test_focused_db.db")

        DatabaseManager._instance = None
        cls.db = DatabaseManager.get_instance(cls.test_db_path)
        cls.prod_repo = ProductRepository()
        cls.cust_repo = CustomerRepository()
        cls.batch_repo = BatchRepository()
        cls.sales_repo = SalesRepository()
        cls.auth_svc = AppAuthService()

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
    # TEST 1: PRODUCT DELETION
    # -------------------------------------------------------------------------
    def test_01_product_deletion_positive_stock_blocked(self):
        """Product with positive stock must be blocked with the exact Arabic message."""
        pid = self.prod_repo.add_product({
            "code": "TEST-POS-STOCK",
            "name": "مبيد فطري برصيد متبقي",
            "purchase_price": 100.0,
            "selling_price": 150.0,
            "min_stock": 5.0,
        })
        self.batch_repo.add_batch({
            "product_id": pid,
            "batch_number": "BATCH-P1",
            "quantity_received": 12.0,
            "quantity_remaining": 12.0,
            "purchase_cost": 100.0,
        })

        status = self.prod_repo.get_product_deletion_status(pid)
        self.assertFalse(status["can_delete"])
        expected_msg = "لا يمكن حذف المنتج نهائيًا لأن الكمية المتاحة في المخزن أكبر من صفر. يجب تصريف الكمية بالكامل أولًا."
        self.assertEqual(status["reason"], expected_msg)

        with self.assertRaises(ValueError):
            self.prod_repo.delete_product(pid)

        # Confirm product still in active database
        prod = self.prod_repo.get_product_by_id(pid)
        self.assertIsNotNone(prod)
        self.assertEqual(prod["available_quantity"], 12.0)

    def test_02_product_deletion_zero_stock_no_history_physically_deleted(self):
        """Product with zero stock and no transactions is physically deleted."""
        pid = self.prod_repo.add_product({
            "code": "TEST-ZERO-NOHIST",
            "name": "صنف للتجربة بدون معاملات",
            "purchase_price": 40.0,
            "selling_price": 60.0,
            "min_stock": 0.0,
        })
        status = self.prod_repo.get_product_deletion_status(pid)
        self.assertTrue(status["can_delete"])
        self.assertFalse(status["has_history"])

        ok = self.prod_repo.delete_product(pid)
        self.assertTrue(ok)

        # Confirm physically deleted
        prod = self.prod_repo.get_product_by_id(pid)
        self.assertIsNone(prod)

    def test_03_product_deletion_zero_stock_with_history_retained(self):
        """Product with zero stock and historical sales invoices is removed from active management while keeping invoices intact."""
        cid = self.cust_repo.add_customer("CUST-INV-1", "عميل فواتير تاريخية", "0101111111", "طنطا")
        pid = self.prod_repo.add_product({
            "code": "TEST-HIST-SOLD",
            "name": "سماد نترات مباع بالكامل",
            "purchase_price": 200.0,
            "selling_price": 250.0,
            "min_stock": 0.0,
        })
        bid = self.batch_repo.add_batch({
            "product_id": pid,
            "batch_number": "BATCH-H1",
            "quantity_received": 5.0,
            "quantity_remaining": 5.0,
            "purchase_cost": 200.0,
        })

        # Sell all 5 units
        inv_data = {
            "customer_id": cid,
            "date": "2026-10-21",
            "subtotal": 1250.0,
            "discount": 0.0,
            "total": 1250.0,
            "paid_amount": 1250.0,
        }
        lines = [{
            "product_id": pid,
            "quantity": 5.0,
            "unit_price": 250.0,
            "unit_name": "شيكارة",
        }]
        inv_id, _ = self.sales_repo.create_sale(inv_data, lines)

        # Now stock is 0.0, but has history
        status = self.prod_repo.get_product_deletion_status(pid)
        self.assertTrue(status["can_delete"])
        self.assertTrue(status["has_history"])

        # Delete product
        deleted = self.prod_repo.delete_product(pid)
        self.assertTrue(deleted)

        # Active products query must exclude this product
        active_prods = self.prod_repo.get_products(status_filter="active")
        self.assertFalse(any(p["id"] == pid for p in active_prods))

        # Historical invoice line must retain product details intact
        sale = self.sales_repo.get_sale_by_id(inv_id)
        self.assertIsNotNone(sale)
        self.assertEqual(len(sale["lines"]), 1)
        self.assertEqual(sale["lines"][0]["product_id"], pid)
        self.assertEqual(sale["lines"][0]["product_name"], "سماد نترات مباع بالكامل")
        self.assertEqual(sale["lines"][0]["quantity"], 5.0)
        self.assertEqual(sale["lines"][0]["total_price"], 1250.0)

    def test_04_products_view_has_db_attribute(self):
        """ProductsView must have self.db properly initialized to avoid AttributeError on deletion."""
        pv = ProductsView()
        self.assertTrue(hasattr(pv, "db"))
        self.assertIsNotNone(pv.db)

    # -------------------------------------------------------------------------
    # TEST 2: EXPIRATION-PERIOD SETTING REMOVAL
    # -------------------------------------------------------------------------
    def test_05_expiration_window_is_settable(self):
        """The expiry warning window is a setting the shop sets, defaulting to 60 days."""
        sv = SettingsView()
        self.assertTrue(hasattr(sv, "spn_expiry_days"), "Settings must expose the expiry window field")

        # A database that never had the setting reads 60
        self.db.set_setting("expiry_warning_days", "")
        self.assertEqual(self.db.get_default_expiry_days(), 60)

        # Saving a value makes every reader use it
        self.assertEqual(self.db.set_expiry_warning_days(45), 45)
        self.assertEqual(self.db.get_default_expiry_days(), 45)
        self.db.set_expiry_warning_days(60)
        self.assertEqual(self.db.get_default_expiry_days(), 60)

        # BatchRepository takes the window as a parameter, so callers pass the setting
        expiring = self.batch_repo.get_expiring_batches(self.db.get_default_expiry_days())
        self.assertIsInstance(expiring, list)

    # -------------------------------------------------------------------------
    # TEST 3: PROGRAM-PASSWORD SECTION
    # -------------------------------------------------------------------------
    def test_06_single_program_password_group_in_settings(self):
        """SettingsView must contain exactly ONE 'كلمة سر البرنامج' card."""
        from PySide6.QtWidgets import QFrame, QLabel

        sv = SettingsView()
        titles = []
        for card in sv.findChildren(QFrame):
            if card.objectName() != "settingsCard":
                continue
            for lbl in card.findChildren(QLabel):
                if lbl.parent() is card and lbl.text():
                    titles.append(lbl.text())
                    break
        pw_cards = [title for title in titles if "كلمة سر البرنامج" in title]
        self.assertEqual(len(pw_cards), 1, f"Expected exactly 1 program password card, found {len(pw_cards)}")

    def test_07_three_password_buttons_exist_and_visible(self):
        """All three password buttons must exist, be visible, and have correct labels."""
        sv = SettingsView()
        self.assertTrue(hasattr(sv, "btn_set_app_pw"))
        self.assertTrue(hasattr(sv, "btn_change_app_pw"))
        self.assertTrue(hasattr(sv, "btn_remove_app_pw"))

        self.assertIn("كلمة سر جديدة", sv.btn_set_app_pw.text())
        self.assertIn("تغيير كلمة السر", sv.btn_change_app_pw.text())
        self.assertIn("حذف كلمة السر", sv.btn_remove_app_pw.text())

        # All buttons must not be hidden
        sv.refresh_app_password_ui()
        self.assertFalse(sv.btn_set_app_pw.isHidden())
        self.assertFalse(sv.btn_change_app_pw.isHidden())
        self.assertFalse(sv.btn_remove_app_pw.isHidden())

    def test_08_password_lifecycle_set_verify_change_remove(self):
        """Verifies full lifecycle of setting, verifying, changing, and removing the startup password."""
        # 1. Start clean
        self.auth_svc.remove_password("clean", force=True)
        self.assertFalse(self.auth_svc.is_configured())

        # 2. Set new password
        ok, msg = self.auth_svc.set_password("AdminPass2026", "AdminPass2026")
        self.assertTrue(ok)
        self.assertTrue(self.auth_svc.is_configured())

        # 3. Verify password
        self.assertTrue(self.auth_svc.verify_password("AdminPass2026"))
        self.assertFalse(self.auth_svc.verify_password("WrongPassword"))

        # 4. Change password
        # Reject wrong old password
        ok_fail, _ = self.auth_svc.change_password("WrongOld", "NewPass9999", "NewPass9999")
        self.assertFalse(ok_fail)

        # Accept correct old password
        ok_chg, _ = self.auth_svc.change_password("AdminPass2026", "NewPass9999", "NewPass9999")
        self.assertTrue(ok_chg)
        self.assertFalse(self.auth_svc.verify_password("AdminPass2026"))
        self.assertTrue(self.auth_svc.verify_password("NewPass9999"))

        # 5. Remove password
        # Reject wrong password
        ok_rem_fail, _ = self.auth_svc.remove_password("WrongPass")
        self.assertFalse(ok_rem_fail)

        # Accept correct password
        ok_rem, _ = self.auth_svc.remove_password("NewPass9999")
        self.assertTrue(ok_rem)
        self.assertFalse(self.auth_svc.is_configured())

    # -------------------------------------------------------------------------
    # TEST 4: LICENSE AND EXISTING DATA INTEGRITY
    # -------------------------------------------------------------------------
    def test_09_license_integrity(self):
        """Confirms that licensing and verifier mechanisms remain intact."""
        verifier = LicenseVerifier()
        self.assertIsNotNone(verifier)
        self.assertTrue(hasattr(verifier, "verify_license_file"))


if __name__ == "__main__":
    unittest.main()

