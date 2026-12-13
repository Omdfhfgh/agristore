"""
Automated Comprehensive Verification Tests for:
1. Application Identity & Branding ("المخزن")
2. WhatsApp Contact Integration in License Activation Screen
3. Below-Cost Selling Price Warning (All 5 Cases for Add and Edit Product)
4. Create Invoice Screen (Formatting, dynamic widths, row deletion, header layout)
5. Master Data Dialogs & Ribbon Toolbar Routing
"""
from __future__ import annotations
import os
import sys
import unittest
from unittest.mock import patch, MagicMock
from urllib.parse import unquote

from PySide2.QtWidgets import QApplication, QDialog, QMessageBox
from PySide2.QtCore import Qt

# Ensure root dir is in sys.path
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

app = QApplication.instance() or QApplication(sys.argv)

from database.db_manager import DatabaseManager
from database.repositories.product_repo import ProductRepository
from database.repositories.sales_repo import SalesRepository
from licensing.fingerprint import get_device_fingerprint
from ui.dialogs.activation_dialog import ActivationDialog
from ui.dialogs.product_dialog import ProductDialog, UnitDialog
from ui.dialogs.master_data_dialogs import CategoryManagementDialog, BrandManagementDialog, ToolsDialog
from ui.views.pos_view import SalesPOSView
from ui.main_window import MainWindow
from utils.icon_loader import get_app_icon


class TestEnhancements(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = DatabaseManager.get_instance()
        cls.prod_repo = ProductRepository()
        cls.sales_repo = SalesRepository()

    def test_01_app_icon_and_branding(self):
        """Verifies new application icon assets and branding."""
        icon = get_app_icon()
        self.assertFalse(icon.isNull(), "Application icon must load properly")
        
        win = MainWindow(license_info={"shop_name": "المتجر النموذجي", "is_dev_mode": True})
        self.assertIn("المخزن", win.BASE_TITLE_PREFIX)
        self.assertIn("المخزن", win.windowTitle())
        self.assertFalse(win.windowIcon().isNull())
        win.close()

    def test_02_whatsapp_contact_button_and_hwid(self):
        """Verifies WhatsApp contact button, URL encoding, and actual Device ID."""
        dlg = ActivationDialog(allow_dev_mode=True)
        dlg.show()
        app.processEvents()

        # 1. Button exists and has correct label
        self.assertTrue(hasattr(dlg, "btn_whatsapp"))
        self.assertIn("تواصل عبر واتساب", dlg.btn_whatsapp.text())

        # 2. Real Hardware ID is present
        hwid = get_device_fingerprint()
        self.assertEqual(dlg.hwid, hwid)
        self.assertIn(hwid, dlg.inp_hwid.text())

        # 3. WhatsApp link generation
        wa_url = dlg.get_whatsapp_url()
        self.assertTrue(wa_url.startswith("https://wa.me/201155284244?text="))
        
        # Decode and check content
        decoded_url = unquote(wa_url)
        self.assertIn("201155284244", decoded_url)
        self.assertIn(hwid, decoded_url)
        self.assertIn("المخزن", decoded_url)
        self.assertIn("السلام عليكم", decoded_url)

        dlg.close()

    def test_03_price_warning_all_five_cases_add_product(self):
        """
        Tests below-cost price warning in Add Product dialog across all 5 required cases:
        1. Selling > purchase -> no warning
        2. Selling == purchase -> no warning
        3. Selling < purchase -> warning appears with exact Arabic message
        4. Save succeeded after warning -> non-blocking save
        5. Edit prices -> warning updates dynamically
        """
        dlg = ProductDialog(None)
        dlg.show()
        app.processEvents()

        # Case 1: Selling price > purchase cost -> No warning
        dlg.spn_buy_price.setValue(100.0)
        dlg.spn_sell_price.setValue(150.0)
        app.processEvents()
        self.assertTrue(dlg.lbl_price_warning.isHidden())

        # Case 2: Selling price == purchase cost -> No warning
        dlg.spn_sell_price.setValue(100.0)
        app.processEvents()
        self.assertTrue(dlg.lbl_price_warning.isHidden())

        # Case 3: Selling price < purchase cost -> Warning appears
        dlg.spn_sell_price.setValue(80.0)
        app.processEvents()
        self.assertFalse(dlg.lbl_price_warning.isHidden())
        self.assertEqual(dlg.lbl_price_warning.text(), dlg.PRICE_WARNING_TEXT)

        # Case 5: Edit prices -> updates dynamically
        dlg.spn_sell_price.setValue(110.0)
        app.processEvents()
        self.assertTrue(dlg.lbl_price_warning.isHidden())

        # Change buy price higher -> warning returns
        dlg.spn_buy_price.setValue(130.0)
        app.processEvents()
        self.assertFalse(dlg.lbl_price_warning.isHidden())

        # Case 4: Non-blocking save succeeding while warning is visible
        unique_code = f"TEST-WARN-{os.urandom(3).hex().upper()}"
        dlg.inp_code.setText(unique_code)
        dlg.inp_name.setText("منتج اختبار تحذير السعر")
        dlg.spn_buy_price.setValue(200.0)
        dlg.spn_sell_price.setValue(150.0)  # Warning is active!
        dlg.spn_initial_qty.setValue(0.0)
        app.processEvents()
        self.assertFalse(dlg.lbl_price_warning.isHidden(), "Warning must be visible before save")

        dlg._on_save()
        self.assertIsNotNone(dlg.saved_product_id, "Save must succeed even when selling price < buy cost")

        # Cleanup saved product
        if dlg.saved_product_id:
            try:
                self.prod_repo.delete_product(dlg.saved_product_id)
            except Exception:
                pass
        dlg.close()

    def test_04_price_warning_edit_product(self):
        """Verifies below-cost price warning works in Edit Product dialog."""
        # Create a product to edit
        unique_code = f"TEST-EDIT-{os.urandom(3).hex().upper()}"
        prod_id = self.prod_repo.add_product({
            "code": unique_code,
            "name": "منتج تعديل للتجربة",
            "purchase_price": 50.0,
            "selling_price": 70.0,
            "min_stock": 5.0,
        })
        prod_data = self.prod_repo.get_product_by_id(prod_id)

        edit_dlg = ProductDialog(prod_data)
        edit_dlg.show()
        app.processEvents()

        # Initially 70 > 50 -> no warning
        self.assertTrue(edit_dlg.lbl_price_warning.isHidden())

        # Change sell price to 40 < 50 -> warning appears
        edit_dlg.spn_sell_price.setValue(40.0)
        app.processEvents()
        self.assertFalse(edit_dlg.lbl_price_warning.isHidden())

        # Save while warning is active -> succeeds
        edit_dlg._on_save()
        self.assertEqual(edit_dlg.saved_product_id, prod_id)

        # Check DB updated
        refreshed = self.prod_repo.get_product_by_id(prod_id)
        self.assertEqual(float(refreshed["selling_price"]), 40.0)

        # Cleanup
        try:
            self.prod_repo.delete_product(prod_id)
        except Exception:
            pass
        edit_dlg.close()

    def test_05_create_invoice_layout_and_totals(self):
        """Verifies Create Invoice screen: footer formatting, dynamic width, row deletion, and header."""
        pos = SalesPOSView()
        pos.show()
        app.processEvents()

        # 1. Header does not have dt_inv_date / inp_inv_time widgets in the visible layout,
        # but the attributes exist and are functional
        self.assertTrue(hasattr(pos, "dt_inv_date"))
        self.assertTrue(hasattr(pos, "inp_inv_time"))
        self.assertRegex(pos.inp_inv_time.text(), r"^\d{2}:\d{2}:\d{2}$")

        # 2. Add two cart lines
        pos.cart_items = [
            {"product_id": 1, "product_code": "P1", "product_name": "صنف أ", "unit_name": "عبوة", "quantity": 2.0, "unit_price": 100.0, "total_price": 200.0},
            {"product_id": 2, "product_code": "P2", "product_name": "صنف ب", "unit_name": "كجم", "quantity": 3.0, "unit_price": 50.0, "total_price": 150.0},
        ]
        pos._refresh_cart_table()
        app.processEvents()

        # Verify initial totals: Subtotal = 350.00, Net = 350.00
        self.assertIn("350.00", pos.lbl_subtotal.text())
        self.assertIn("350.00", pos.lbl_total.text())
        self.assertEqual(pos.lbl_items_count.text(), "عدد البنود: 2")

        # 3. Dynamic minimum width applied to prevent text clipping
        fm_net = pos.lbl_total.fontMetrics()
        expected_min = fm_net.horizontalAdvance(pos.lbl_total.text()) + 30
        self.assertGreaterEqual(pos.lbl_total.minimumWidth(), expected_min - 5)

        # 4. Set discount percentage (10%)
        pos.spn_discount.setValue(10.0)
        app.processEvents()
        self.assertIn("35.00", pos.lbl_discount_amount.text())
        self.assertIn("315.00", pos.lbl_total.text())

        # 5. Row-level delete: delete row 0 ("صنف أ")
        pos.remove_cart_item_at(0)
        app.processEvents()

        # Cart now has only "صنف ب": Subtotal = 150.00, 10% disc = 15.00, Net = 135.00
        self.assertEqual(len(pos.cart_items), 1)
        self.assertEqual(pos.cart_items[0]["product_name"], "صنف ب")
        self.assertEqual(pos.lbl_items_count.text(), "عدد البنود: 1")
        self.assertIn("150.00", pos.lbl_subtotal.text())
        self.assertIn("15.00", pos.lbl_discount_amount.text())
        self.assertIn("135.00", pos.lbl_total.text())

        pos.close()

    def test_06_ribbon_and_master_data_routing(self):
        """Verifies ribbon routing to Categories, Brands, Tools, Units, and Dashboard POS."""
        win = MainWindow(license_info={"shop_name": "المتجر التجريبي", "is_dev_mode": True})
        win.show()
        app.processEvents()

        # Test categories routing
        with patch.object(CategoryManagementDialog, "exec_", return_value=QDialog.Accepted) as mock_cat:
            win.navigate_to("categories")
            self.assertTrue(mock_cat.called)

        # Test brands routing
        with patch.object(BrandManagementDialog, "exec_", return_value=QDialog.Accepted) as mock_brand:
            win.navigate_to("brands")
            self.assertTrue(mock_brand.called)

        # Test tools routing
        with patch.object(ToolsDialog, "exec_", return_value=QDialog.Accepted) as mock_tools:
            win.navigate_to("tools")
            self.assertTrue(mock_tools.called)

        # Test pos routing from dashboard
        with patch.object(win, "open_invoice_workflow") as mock_inv:
            win.navigate_to("pos")
            self.assertTrue(mock_inv.called)

        win.close()

    def test_07_category_and_brand_management_logic(self):
        """Verifies Category & Brand deletion protection when products are linked."""
        # Add a temporary category and brand
        cat_name = f"تصنيف_تجريبي_{os.urandom(3).hex()}"
        brand_name = f"شركة_تجريبية_{os.urandom(3).hex()}"
        cat_id = self.prod_repo.add_category(cat_name)
        brand_id = self.prod_repo.add_brand(brand_name)

        # Check deletion status before linking products -> can delete
        st_cat = self.prod_repo.get_category_deletion_status(cat_id)
        st_brand = self.prod_repo.get_brand_deletion_status(brand_id)
        self.assertTrue(st_cat["can_delete"])
        self.assertTrue(st_brand["can_delete"])

        # Link a product to this category and brand
        p_code = f"LINK-{os.urandom(3).hex().upper()}"
        p_id = self.prod_repo.add_product({
            "code": p_code,
            "name": "منتج مرتبط بالاختبار",
            "category_id": cat_id,
            "brand_id": brand_id,
            "purchase_price": 10.0,
            "selling_price": 20.0,
        })

        # Check deletion status after linking -> cannot delete
        st_cat2 = self.prod_repo.get_category_deletion_status(cat_id)
        st_brand2 = self.prod_repo.get_brand_deletion_status(brand_id)
        self.assertFalse(st_cat2["can_delete"])
        self.assertFalse(st_brand2["can_delete"])
        self.assertEqual(st_cat2["product_count"], 1)
        self.assertEqual(st_brand2["product_count"], 1)

        # Attempting delete raises ValueError
        with self.assertRaises(ValueError):
            self.prod_repo.delete_category(cat_id)
        with self.assertRaises(ValueError):
            self.prod_repo.delete_brand(brand_id)

        # Remove the linked product
        self.prod_repo.delete_product(p_id)

        # Now deletion succeeds
        self.assertTrue(self.prod_repo.delete_category(cat_id))
        self.assertTrue(self.prod_repo.delete_brand(brand_id))


if __name__ == "__main__":
    unittest.main()
