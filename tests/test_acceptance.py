"""
Comprehensive Acceptance Test Suite for AgriStore
Verifies:
1. Inventory, Batches/FEFO, Historical Profit Accounting
2. Ed25519 Offline Licensing Security
3. Safe Backup/Restore
4. Automatic Window Maximization & Stability Across All Dialogs
5. Responsive Layout for 14-inch Laptop Screens (1366x768) & High-DPI Scaling
6. ProductDialog, CustomerDialog, and SupplierDialog Add/Edit Workflows
7. Multi-Product Single Invoice Workflow (Add 3+ items, edit qty, remove item, totals, FEFO stock deduction, debt)
8. Arabic Product Search Normalization (أ, إ, آ, ا, ى, ي, ؤ, ئ, diacritics, tatweel, extra spaces)
"""
import os
import sys
import copy
import tempfile
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from database.db_manager import DatabaseManager
from database.repositories.product_repo import ProductRepository
from database.repositories.batch_repo import BatchRepository
from database.repositories.sales_repo import SalesRepository
from database.repositories.purchase_repo import PurchaseRepository
from database.repositories.movement_repo import MovementRepository
from database.repositories.finance_repos import CustomerRepository, SupplierRepository, ExpenseRepository
from services.report_service import ReportService
from licensing.fingerprint import get_device_fingerprint
from licensing.license_verifier import LicenseVerifier
from developer_license_tool.license_generator import create_signed_license
from utils.arabic_search import normalize_arabic, matches_arabic_query
from utils.date_format import fmt_date


class AgriStoreAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = DatabaseManager.get_instance()
        # A new install no longer seeds sample data, so the suite asks for it explicitly:
        # several tests reference the catalog rows a seeded database provides (unit and
        # category ids). seed_database() is a no-op once the database holds products.
        from database.seed_data import seed_database
        seed_database()
        cls.prod_repo = ProductRepository()
        cls.batch_repo = BatchRepository()
        cls.sales_repo = SalesRepository()
        cls.pur_repo = PurchaseRepository()
        cls.mov_repo = MovementRepository()
        cls.cust_repo = CustomerRepository()
        cls.sup_repo = SupplierRepository()
        cls.exp_repo = ExpenseRepository()
        cls.report_srv = ReportService()

    def test_01_inventory_batches_fefo_and_historical_cost(self):
        """
        Verifies:
        - Creating a product
        - Receiving 2 batches with different expiry dates and different purchase costs
        - FEFO deduction (earliest expiring batch deducted first)
        - Historical cost preservation even if product purchase_price changes later
        - Preventing sale when stock is insufficient
        """
        prod_id = self.prod_repo.add_product({
            "code": "TEST-FEFO-01",
            "name": "مبيد اختباري متعدد التشغيلات",
            "category_id": 1,
            "brand_id": 1,
            "base_unit_id": 1,
            "purchase_price": 100.0,
            "selling_price": 150.0,
            "min_stock": 5.0,
            "has_expiry": 1,
        })

        pur_id = None
        inv_id = None
        try:
            pur_id, _ = self.pur_repo.create_purchase(
                {"supplier_id": 1, "date": "2026-10-10", "subtotal": 2200.0, "total": 2200.0, "paid_amount": 2200.0},
                [
                    {"product_id": prod_id, "batch_number": "BATCH-LATER", "expiry_date": "2028-06-01", "quantity": 10, "unit_name": "عبوة", "unit_cost": 120.0},
                    {"product_id": prod_id, "batch_number": "BATCH-EARLIER", "expiry_date": "2027-01-01", "quantity": 10, "unit_name": "عبوة", "unit_cost": 100.0},
                ]
            )

            batches = self.batch_repo.get_batches_for_product(prod_id)
            self.assertEqual(len(batches), 2)
            self.assertEqual(batches[0]["batch_number"], "BATCH-EARLIER")

            inv_id, _ = self.sales_repo.create_sale(
                {"date": "2026-10-10", "subtotal": 1800.0, "total": 1800.0, "paid_amount": 1800.0},
                [{"product_id": prod_id, "quantity": 12, "unit_name": "عبوة", "unit_price": 150.0}]
            )

            p_data = self.prod_repo.get_product_by_id(prod_id)
            p_data["purchase_price"] = 999.0
            self.prod_repo.update_product(prod_id, p_data)

            sale_info = self.sales_repo.get_sale_by_id(inv_id)
            self.assertAlmostEqual(sale_info["lines"][0]["total_cost"], 1240.0, places=2)

            with self.assertRaises(ValueError):
                self.sales_repo.create_sale(
                    {"date": "2026-10-10", "subtotal": 3000.0, "total": 3000.0, "paid_amount": 3000.0},
                    [{"product_id": prod_id, "quantity": 20, "unit_name": "عبوة", "unit_price": 150.0}]
                )
        finally:
            with self.db.connection() as conn:
                conn.execute("DELETE FROM sales_batch_allocations WHERE product_id = ?", (prod_id,))
                conn.execute("DELETE FROM sales_invoice_lines WHERE product_id = ?", (prod_id,))
                if inv_id:
                    conn.execute("DELETE FROM sales_invoices WHERE id = ?", (inv_id,))
                conn.execute("DELETE FROM purchase_invoice_lines WHERE product_id = ?", (prod_id,))
                if pur_id:
                    conn.execute("DELETE FROM purchase_invoices WHERE id = ?", (pur_id,))
                conn.execute("DELETE FROM stock_movements WHERE product_id = ?", (prod_id,))
                conn.execute("DELETE FROM batches WHERE product_id = ?", (prod_id,))
                conn.execute("DELETE FROM products WHERE id = ?", (prod_id,))

    def test_02_offline_licensing_security(self):
        """Verifies Ed25519 offline licensing security and hardware binding."""
        local_hwid = get_device_fingerprint()
        verifier = LicenseVerifier()

        ok, msg, doc = create_signed_license("محل الخير الزراعي", local_hwid, "LIC-TEST-001")
        self.assertTrue(ok)
        v_ok, v_msg, payload = verifier.verify_license_data(doc)
        self.assertTrue(v_ok, v_msg)
        self.assertEqual(payload["shop_name"], "محل الخير الزراعي")

        tampered = copy.deepcopy(doc)
        tampered["payload"]["shop_name"] = "محل مخترق"
        t_ok, _, _ = verifier.verify_license_data(tampered)
        self.assertFalse(t_ok, "Tampered license must be rejected!")

        ok2, _, doc_other_pc = create_signed_license("محل آخر", "AGRI-1111-2222-3333-4444", "LIC-OTHER")
        self.assertTrue(ok2)
        pc_ok, _, _ = verifier.verify_license_data(doc_other_pc)
        self.assertFalse(pc_ok, "License for another PC must be rejected!")

        pub_key_file = os.path.join(ROOT_DIR, "licensing", "public_key.py")
        with open(pub_key_file, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertNotIn("PRIVATE KEY", content)

    def test_03_safe_backup_and_restore(self):
        """Verifies safe online SQLite backup and validation before restore."""
        with tempfile.TemporaryDirectory() as tmpdir:
            bkp_path = os.path.join(tmpdir, "test_backup.db")
            ok, msg = self.db.backup_database(bkp_path)
            self.assertTrue(ok, msg)
            self.assertTrue(os.path.exists(bkp_path))
            self.assertGreater(os.path.getsize(bkp_path), 10000)

            bad_path = os.path.join(tmpdir, "corrupt.db")
            with open(bad_path, "w") as f:
                f.write("NOT A SQLITE DATABASE")
            r_ok, _ = self.db.restore_database(bad_path)
            self.assertFalse(r_ok, "Corrupted backup must be rejected before replacing data!")

    def test_04_arabic_search_normalization(self):
        """
        Tests Arabic normalization across:
        - أ, إ, آ, ا
        - ى, ي
        - ؤ, و
        - ئ, ي
        - Diacritics (التشكيل) & Tatweel (ـ)
        - Extra spaces
        - Database product search without corrupting stored display text
        """
        # 1. Unit-level normalization checks
        self.assertEqual(normalize_arabic("أكتارا"), normalize_arabic("اكتارا"))
        self.assertEqual(normalize_arabic("إميداكلوبريد"), normalize_arabic("اميداكلوبريد"))
        self.assertEqual(normalize_arabic("آمن زراعي"), normalize_arabic("امن زراعى"))
        self.assertEqual(normalize_arabic("مؤسسة اللؤلؤة"), normalize_arabic("موسسة اللولوة"))
        self.assertEqual(normalize_arabic("سماد سائل"), normalize_arabic("سماد سايل"))
        self.assertEqual(normalize_arabic("مُبِيدٌ   حَشَرِيٌّ"), normalize_arabic("مبيد حشري"))
        self.assertEqual(normalize_arabic("سـلـفـات بـوتـاسـيـوم"), normalize_arabic("سلفات بوتاسيوم"))

        # 2. Database-level product search with all Arabic letter variants
        original_name = "مبيد أكتارا وإميداكلوبريد وآمن سائل للؤلؤة مزارع مصطفى"
        prod_id = self.prod_repo.add_product({
            "code": "TEST-AR-NORM-01",
            "name": original_name,
            "active_ingredient": "ثياميثوكسام + إميداكلوبريد",
            "category_id": 1,
            "brand_id": 1,
            "base_unit_id": 1,
            "purchase_price": 80.0,
            "selling_price": 110.0,
            "min_stock": 5.0,
            "has_expiry": 1,
        })
        try:
            search_variants = [
                "اكتارا",          # ا instead of أ
                "أكتارا",          # exact أ
                "إكتارا",          # إ instead of أ
                "آكتارا",          # آ instead of أ
                "اميداكلوبريد",    # ا instead of إ
                "امن",             # ا instead of آ
                "سايل",            # ي instead of ئ
                "سائل",            # exact ئ
                "للولوة",          # و instead of ؤ
                "للؤلؤة",          # exact ؤ
                "مصطفي",           # ي instead of ى
                "مصطفى",           # exact ى
                "مُبِيد أَكْتَارَا", # with diacritics
                "اكتارا   واميداكلوبريد", # extra spaces
            ]
            for q in search_variants:
                results = self.prod_repo.get_products(search=q)
                found_ids = [r["id"] for r in results]
                self.assertIn(prod_id, found_ids, f"Query '{q}' failed to match '{original_name}'")

            # Verify stored product name was NOT altered by normalization
            stored = self.prod_repo.get_product_by_id(prod_id)
            self.assertEqual(stored["name"], original_name)
        finally:
            self.prod_repo.delete_product(prod_id)

    def test_05_window_maximization_and_dialog_stability(self):
        """
        Verifies:
        - MainWindow opens maximized automatically on startup
        - Opening/closing ProductDialog, CustomerDialog, SupplierDialog, and navigating to Sales
          never shrinks or removes the maximized state of MainWindow
        """
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import Qt
        from ui.main_window import MainWindow
        from ui.dialogs.product_dialog import ProductDialog
        from ui.dialogs.contact_dialogs import CustomerDialog, SupplierDialog

        app = QApplication.instance() or QApplication([])

        local_hwid = get_device_fingerprint()
        lic_path = os.path.join(ROOT_DIR, "license.lic")
        create_signed_license("مؤسسة النماء للمبيدات والأسمدة الزراعية", local_hwid, "LIC-2026-PROD01", lic_path)
        _, _, payload = LicenseVerifier().install_and_activate(lic_path)

        win = MainWindow(license_info=payload)
        win.showMaximized()
        app.processEvents()

        self.assertTrue(bool(win.windowState() & Qt.WindowMaximized), "MainWindow must open maximized!")
        initial_size = win.size()

        # Open and close Add Product Dialog
        p_dlg = ProductDialog(None, win)
        p_dlg.show()
        app.processEvents()
        p_dlg.reject()
        app.processEvents()
        self.assertTrue(bool(win.windowState() & Qt.WindowMaximized), "MainWindow lost maximized state after ProductDialog!")
        self.assertEqual(win.size(), initial_size)

        # Open and close Edit Product Dialog
        existing_prod = self.prod_repo.get_products(limit=1)[0]
        p_edit_dlg = ProductDialog(existing_prod, win)
        p_edit_dlg.show()
        app.processEvents()
        p_edit_dlg.reject()
        app.processEvents()
        self.assertTrue(bool(win.windowState() & Qt.WindowMaximized))

        # Open and close CustomerDialog & SupplierDialog
        c_dlg = CustomerDialog(None, win)
        c_dlg.show()
        app.processEvents()
        c_dlg.reject()
        app.processEvents()
        self.assertTrue(bool(win.windowState() & Qt.WindowMaximized))

        s_dlg = SupplierDialog(None, win)
        s_dlg.show()
        app.processEvents()
        s_dlg.reject()
        app.processEvents()
        self.assertTrue(bool(win.windowState() & Qt.WindowMaximized))

        # Navigate across all views including Create Invoice workflow
        win.open_invoice_workflow()
        app.processEvents()
        self.assertTrue(bool(win.windowState() & Qt.WindowMaximized))
        self.assertEqual(win.size(), initial_size)

        for view_key in [
            "dashboard", "products", "sales", "purchases", "inventory",
            "movements", "low_stock", "customers", "suppliers",
            "expenses", "reports", "settings"
        ]:
            win.navigate_to(view_key)
            app.processEvents()
            self.assertEqual(win.stack.currentWidget(), win.views[view_key])
            self.assertTrue(bool(win.windowState() & Qt.WindowMaximized))

        win.close()

    def test_06_responsive_layout_14_inch_and_buttons_visibility(self):
        """
        Simulates a 14-inch laptop display (1366x768) and scaled logical viewport (1092x614)
        and confirms that primary action buttons in ProductDialog, CustomerDialog, SupplierDialog,
        ProductsView, and SalesPOSView are visible and within the window/dialog bounds.
        """
        from PySide6.QtWidgets import QApplication
        from ui.main_window import MainWindow
        from ui.dialogs.product_dialog import ProductDialog
        from ui.dialogs.contact_dialogs import CustomerDialog, SupplierDialog

        app = QApplication.instance() or QApplication([])
        win = MainWindow(license_info={"shop_name": "اختبار شاشة 14 بوصة", "is_dev_mode": True})
        win.show()
        win.resize(1366, 700)  # 1366x768 minus Windows taskbar
        app.processEvents()

        # 1. Check ProductDialog fits within 700px height and Save/Cancel buttons are visible inside bounds
        p_dlg = ProductDialog(None, win)
        p_dlg.show()
        app.processEvents()
        self.assertLessEqual(p_dlg.height(), 680)
        self.assertTrue(p_dlg.btn_save.isVisible())
        self.assertTrue(p_dlg.btn_cancel.isVisible())
        self.assertLessEqual(p_dlg.footer_frame.geometry().bottom(), p_dlg.height())
        p_dlg.close()

        # 2. Check CustomerDialog & SupplierDialog buttons visibility
        c_dlg = CustomerDialog(None, win)
        c_dlg.show()
        app.processEvents()
        self.assertLessEqual(c_dlg.height(), 680)
        self.assertTrue(c_dlg.btn_save.isVisible())
        self.assertTrue(c_dlg.btn_cancel.isVisible())
        self.assertLessEqual(c_dlg.footer_frame.geometry().bottom(), c_dlg.height())
        c_dlg.close()

        s_dlg = SupplierDialog(None, win)
        s_dlg.show()
        app.processEvents()
        self.assertLessEqual(s_dlg.height(), 680)
        self.assertTrue(s_dlg.btn_save.isVisible())
        self.assertTrue(s_dlg.btn_cancel.isVisible())
        self.assertLessEqual(s_dlg.footer_frame.geometry().bottom(), s_dlg.height())
        s_dlg.close()

        # 3. Check ProductsView prominent Create Invoice button and confirm duplicate title_bar button is removed
        win.navigate_to("products")
        app.processEvents()
        self.assertTrue(win.products_view.btn_add.isVisible())
        self.assertTrue(win.products_view.btn_create_invoice.isVisible())
        self.assertTrue(win.sidebar.btn_new_invoice.isVisible())
        self.assertFalse(hasattr(win.title_bar, "btn_quick_invoice"), "Duplicate Create Invoice button must not be in top title bar!")

        # The sidebar is now one continuous nav column: the Quick Information panel is gone,
        # and those numbers live on the dashboard as summary cards instead.
        self.assertFalse(hasattr(win.sidebar, "stats_card"), "Quick Info card must be removed from the sidebar")
        self.assertFalse(hasattr(win.sidebar, "lbl_total_products"))
        self.assertFalse(hasattr(win.sidebar, "lbl_low_stock"))
        self.assertFalse(hasattr(win.sidebar, "lbl_inventory_val"))
        self.assertFalse(hasattr(win.sidebar, "info_card"))

        win.navigate_to("dashboard")
        app.processEvents()
        summary_cards = [
            win.dashboard_view.card_sales,
            win.dashboard_view.card_profit,
            win.dashboard_view.card_cust_debt,
            win.dashboard_view.card_inv_cost,
            win.dashboard_view.card_products_count,
            win.dashboard_view.card_low_stock,
            win.dashboard_view.card_out_of_stock,
            win.dashboard_view.card_expiring,
            win.dashboard_view.card_customers_count,
            win.dashboard_view.card_suppliers_count,
        ]
        for card in summary_cards:
            self.assertTrue(card.isVisible())
            self.assertTrue(card.lbl_value.text(), "every summary card must show a value")
        self.assertLessEqual(
            summary_cards[-1].mapTo(win.dashboard_view, summary_cards[-1].rect().bottomLeft()).y(),
            win.dashboard_view.height(),
            "Dashboard summary cards must fit inside the view",
        )
        # The low-stock table left the dashboard (the sidebar has a dedicated screen for it)
        self.assertFalse(hasattr(win.dashboard_view, "tbl_low_stock"))
        # ... and the recent-invoices table grew the new columns instead
        self.assertEqual(win.dashboard_view.tbl_recent_sales.columnCount(), 10)

        # 4. Check SalesPOSView invoice controls visibility
        win.open_invoice_workflow()
        app.processEvents()
        sv = win.sales_view
        self.assertTrue(sv.btn_add_item.isVisible())
        self.assertTrue(sv.btn_save_invoice.isVisible())
        self.assertTrue(sv.btn_save_print.isVisible())
        self.assertTrue(sv.btn_cancel_invoice.isVisible())
        self.assertTrue(sv.inp_product_search.isVisible())

        win.close()

    def test_07_dialogs_crud_and_multi_product_single_invoice_workflow(self):
        """
        End-to-End Workflow Test:
        1. Add a new Product via ProductDialog, edit it via ProductDialog, verify in table & POS
        2. Add a new Customer via CustomerDialog, edit it via CustomerDialog, verify in table & POS
        3. Add a new Supplier via SupplierDialog, edit it via SupplierDialog, verify in table & Purchases
        4. Create ONE sales invoice with 3 different products, edit one item's quantity,
           remove one item, add another item, apply discount & partial payment, save invoice,
           and verify FEFO stock deduction, invoice lines, customer balance, and RTL HTML print output.
        """
        from PySide6.QtWidgets import QApplication, QMessageBox
        from unittest.mock import patch
        from ui.main_window import MainWindow
        from ui.dialogs.product_dialog import ProductDialog
        from ui.dialogs.contact_dialogs import CustomerDialog, SupplierDialog

        app = QApplication.instance() or QApplication([])
        win = MainWindow(license_info={"shop_name": "اختبار العمليات المتكاملة", "is_dev_mode": True})
        win.showMaximized()
        app.processEvents()

        created_prod_ids = []
        created_cust_id = None
        created_sup_id = None
        created_inv_id = None

        try:
            # --- A. Add & Edit Product via ProductDialog ---
            p_dlg = ProductDialog(None, win)
            p_dlg.inp_code.setText("TEST-DLG-P1")
            p_dlg.inp_name.setText("مبيد اختباري ألفا سايبرمثرين 10%")
            p_dlg.spn_buy_price.setValue(100.0)
            p_dlg.spn_sell_price.setValue(140.0)
            p_dlg.spn_initial_qty.setValue(50.0)
            p_dlg._on_save()
            self.assertIsNotNone(p_dlg.saved_product_id)
            p1_id = p_dlg.saved_product_id
            created_prod_ids.append(p1_id)

            # Edit the product via ProductDialog
            p1_data = self.prod_repo.get_product_by_id(p1_id)
            p_edit = ProductDialog(p1_data, win)
            p_edit.spn_sell_price.setValue(150.0)
            p_edit._on_save()
            self.assertEqual(float(self.prod_repo.get_product_by_id(p1_id)["selling_price"]), 150.0)

            # Add 3 more test products for multi-product invoice testing
            for idx, (code, name, buy_p, sell_p, qty) in enumerate([
                ("TEST-DLG-P2", "سماد يوريا مخصوص 46% أزوت اختباري", 200.0, 250.0, 40.0),
                ("TEST-DLG-P3", "مبيد فطري ريدوميل إكسترا اختباري", 300.0, 380.0, 30.0),
                ("TEST-DLG-P4", "بذور طماطم هجين سوبر اختباري", 400.0, 500.0, 25.0),
            ], start=2):
                d = ProductDialog(None, win)
                d.inp_code.setText(code)
                d.inp_name.setText(name)
                d.spn_buy_price.setValue(buy_p)
                d.spn_sell_price.setValue(sell_p)
                d.spn_initial_qty.setValue(qty)
                d._on_save()
                created_prod_ids.append(d.saved_product_id)

            p2_id, p3_id, p4_id = created_prod_ids[1], created_prod_ids[2], created_prod_ids[3]

            # --- B. Add & Edit Customer via CustomerDialog ---
            c_dlg = CustomerDialog(None, win)
            c_dlg.inp_code.setText("CUST-TEST-99")
            c_dlg.inp_name.setText("المزارع إبراهيم عبد الرحمن")
            c_dlg.inp_phone.setText("01099887766")
            c_dlg.inp_address.setText("قرية النور - مركز المنصورة")
            c_dlg.spn_balance.setValue(0.0)
            c_dlg._on_save()
            created_cust_id = c_dlg.saved_customer_id
            self.assertIsNotNone(created_cust_id)

            # Edit customer
            c_data = self.cust_repo.get_customer_by_id(created_cust_id)
            c_edit = CustomerDialog(c_data, win)
            c_edit.inp_address.setText("قرية النور الجديدة - المنصورة")
            c_edit._on_save()
            self.assertEqual(self.cust_repo.get_customer_by_id(created_cust_id)["address"], "قرية النور الجديدة - المنصورة")

            # --- C. Add & Edit Supplier via SupplierDialog ---
            s_dlg = SupplierDialog(None, win)
            s_dlg.inp_code.setText("SUP-TEST-99")
            s_dlg.inp_name.setText("شركة الوادي الأخضر للتوكيلات")
            s_dlg.inp_company.setText("توكيل سينجنتا وباسف")
            s_dlg.inp_phone.setText("01233445566")
            s_dlg._on_save()
            created_sup_id = s_dlg.saved_supplier_id
            self.assertIsNotNone(created_sup_id)

            s_data = self.sup_repo.get_supplier_by_id(created_sup_id)
            s_edit = SupplierDialog(s_data, win)
            s_edit.inp_company.setText("توكيل سينجنتا وباسف وشورى")
            s_edit._on_save()
            self.assertEqual(self.sup_repo.get_supplier_by_id(created_sup_id)["company"], "توكيل سينجنتا وباسف وشورى")

            # Refresh all views and verify customer & supplier appear in selectors
            win._on_contacts_changed()
            win.open_invoice_workflow()
            app.processEvents()

            sv = win.sales_view
            self.assertGreaterEqual(sv.cmb_customer.findData(created_cust_id), 0)
            self.assertGreaterEqual(win.purchases_view.cmb_supplier.findData(created_sup_id), 0)

            # --- D. Multi-Product Single Invoice Workflow ---
            # Select our new customer
            sv.cmb_customer.setCurrentIndex(sv.cmb_customer.findData(created_cust_id))

            # 1. Search for Product 1 using normalized Arabic ("الفا" without hamza for "ألفا") and add qty=2
            sv.inp_product_search.setText("الفا سايبرمثرين")
            app.processEvents()
            self.assertEqual(sv.cmb_product.count(), 1)
            sv.spn_qty.setValue(2.0)
            sv.add_to_cart()

            # 2. Search for Product 2 ("ازوت اختبارى" with ا and ى for أزوت اختباري) and add qty=3
            sv.inp_product_search.setText("ازوت اختبارى")
            app.processEvents()
            self.assertEqual(sv.cmb_product.count(), 1)
            sv.spn_qty.setValue(3.0)
            sv.add_to_cart()

            # 3. Search for Product 3 ("ريدوميل اكسترا" without hamza for "إكسترا") and add qty=1
            sv.inp_product_search.setText("ريدوميل اكسترا")
            app.processEvents()
            self.assertEqual(sv.cmb_product.count(), 1)
            sv.spn_qty.setValue(1.0)
            sv.add_to_cart()

            self.assertEqual(len(sv.cart_items), 3)
            self.assertEqual(sv.tbl_cart.rowCount(), 3)

            # Edit Product 1's quantity in the invoice from 2.0 to 4.0 (4 * 150 = 600)
            ok_qty = sv.update_cart_item_quantity(0, 4.0)
            self.assertTrue(ok_qty)
            self.assertEqual(sv.cart_items[0]["quantity"], 4.0)
            self.assertEqual(sv.cart_items[0]["total_price"], 600.0)

            # Remove Product 2 (index 1) from the invoice
            sv.remove_cart_item_at(1)
            self.assertEqual(len(sv.cart_items), 2)

            # Add Product 4 ("طماطم هجين سوبر اختباري") with qty=2 (2 * 500 = 1000)
            sv.inp_product_search.setText("طماطم هجين سوبر اختباري")
            app.processEvents()
            self.assertEqual(sv.cmb_product.count(), 1)
            sv.spn_qty.setValue(2.0)
            sv.add_to_cart()

            # Now cart has 3 distinct products:
            # - P1: qty 4 * 150 = 600
            # - P3: qty 1 * 380 = 380
            # - P4: qty 2 * 500 = 1000
            # Subtotal = 1980.0
            self.assertEqual(len(sv.cart_items), 3)
            subtotal = sum(i["total_price"] for i in sv.cart_items)
            self.assertAlmostEqual(subtotal, 1980.0, places=2)

            # Apply 10% percentage discount -> Discount = 198.0, Net Total = 1782.0, Paid = 1382.0 -> Remaining = 400.0
            sv.cmb_payment_type.setCurrentText("دفع جزئي")
            sv.spn_discount.setValue(10.0)
            sv.spn_paid.setValue(1382.0)
            app.processEvents()
            self.assertIn("1,980.00", sv.lbl_subtotal.text())
            self.assertIn("198.00", sv.lbl_discount_amount.text())
            self.assertIn("1,782.00", sv.lbl_total.text())
            self.assertIn("400.00", sv.lbl_remaining.text())

            # Save invoice (suppress modal QMessageBox.information during automated test)
            with patch.object(QMessageBox, "information", return_value=QMessageBox.Ok):
                sv.complete_sale(print_after=False)

            # Verify cart was cleared after save
            self.assertEqual(len(sv.cart_items), 0)

            # Verify invoice in database has all 3 products
            recent = self.sales_repo.get_sales(limit=5)
            saved_inv_summary = next((inv for inv in recent if inv["customer_id"] == created_cust_id), None)
            self.assertIsNotNone(saved_inv_summary)
            created_inv_id = saved_inv_summary["id"]

            full_inv = self.sales_repo.get_sale_by_id(created_inv_id)
            self.assertEqual(len(full_inv["lines"]), 3)
            self.assertAlmostEqual(float(full_inv["subtotal"]), 1980.0, places=2)
            self.assertEqual(full_inv.get("discount_type"), "PERCENT")
            self.assertAlmostEqual(float(full_inv.get("discount_percent", 0.0)), 10.0, places=2)
            self.assertAlmostEqual(float(full_inv["discount"]), 198.0, places=2)
            self.assertAlmostEqual(float(full_inv["total"]), 1782.0, places=2)
            self.assertAlmostEqual(float(full_inv["paid_amount"]), 1382.0, places=2)
            self.assertAlmostEqual(float(full_inv["remaining_amount"]), 400.0, places=2)

            # Verify stock quantities were deducted accurately:
            # P1: 50 - 4 = 46, P2 (removed from cart): still 40, P3: 30 - 1 = 29, P4: 25 - 2 = 23
            self.assertAlmostEqual(float(self.prod_repo.get_product_by_id(p1_id)["available_quantity"]), 46.0)
            self.assertAlmostEqual(float(self.prod_repo.get_product_by_id(p2_id)["available_quantity"]), 40.0)
            self.assertAlmostEqual(float(self.prod_repo.get_product_by_id(p3_id)["available_quantity"]), 29.0)
            self.assertAlmostEqual(float(self.prod_repo.get_product_by_id(p4_id)["available_quantity"]), 23.0)

            # Verify customer balance updated by +400.0
            updated_cust = self.cust_repo.get_customer_by_id(created_cust_id)
            self.assertAlmostEqual(float(updated_cust["balance"]), 400.0, places=2)

            # Verify RTL Invoice HTML generation includes all 3 products and totals
            html = sv.generate_invoice_html(full_inv)
            self.assertIn(full_inv["invoice_number"], html)
            self.assertIn("المزارع إبراهيم عبد الرحمن", html)
            self.assertIn("مبيد اختباري ألفا سايبرمثرين 10%", html)
            self.assertIn("مبيد فطري ريدوميل إكسترا اختباري", html)
            self.assertIn("بذور طماطم هجين سوبر اختباري", html)
            self.assertIn("1,782", html)

        finally:
            win.close()
            with self.db.connection() as conn:
                if created_inv_id:
                    conn.execute("DELETE FROM customer_payments WHERE invoice_id = ?", (created_inv_id,))
                    conn.execute("DELETE FROM sales_batch_allocations WHERE invoice_id = ?", (created_inv_id,))
                    conn.execute("DELETE FROM stock_movements WHERE reference_type = 'SALES_INVOICE' AND reference_id = ?", (created_inv_id,))
                    conn.execute("DELETE FROM sales_invoice_lines WHERE invoice_id = ?", (created_inv_id,))
                    conn.execute("DELETE FROM sales_invoices WHERE id = ?", (created_inv_id,))
                for pid in created_prod_ids:
                    if pid:
                        conn.execute("DELETE FROM sales_batch_allocations WHERE product_id = ?", (pid,))
                        conn.execute("DELETE FROM sales_invoice_lines WHERE product_id = ?", (pid,))
                        conn.execute("DELETE FROM stock_movements WHERE product_id = ?", (pid,))
                        conn.execute("DELETE FROM batches WHERE product_id = ?", (pid,))
                        conn.execute("DELETE FROM products WHERE id = ?", (pid,))
                if created_cust_id:
                    conn.execute("DELETE FROM customer_payments WHERE customer_id = ?", (created_cust_id,))
                    conn.execute("DELETE FROM customers WHERE id = ?", (created_cust_id,))
                if created_sup_id:
                    conn.execute("DELETE FROM supplier_payments WHERE supplier_id = ?", (created_sup_id,))
                    conn.execute("DELETE FROM suppliers WHERE id = ?", (created_sup_id,))

    def test_08_dynamic_shop_title_sidebar_and_pagination(self):
        """
        Verifies:
        1. Editing and saving shop_name in Settings updates MainWindow title and blue title bar immediately.
        2. Closing and reopening MainWindow preserves the saved shop_name as the single source of truth.
        3. RightSidebar Quick Information card is unclipped at both 1366x768 and 1920x1080.
        4. ProductsView pagination controls accurately paginate products, update page counts,
           enable/disable navigation buttons, and prevent duplicate or missing rows across pages.
        """
        from PySide6.QtWidgets import QApplication, QMessageBox
        from unittest.mock import patch
        from ui.main_window import MainWindow

        app = QApplication.instance() or QApplication([])
        original_shop_name = self.db.get_setting("shop_name", "مؤسسة النماء للمبيدات والأسمدة الزراعية")

        try:
            win = MainWindow(license_info={"shop_name": "اسم قديم بالترخيص", "is_dev_mode": True})
            win.showMaximized()
            app.processEvents()

            # 1. Navigate to Settings and change shop name to "مؤسسة الشفاء" then "مؤسسة جديدة"
            win.navigate_to("settings")
            app.processEvents()

            with patch.object(QMessageBox, "information", return_value=QMessageBox.Ok):
                win.settings_view.inp_shop_name.setText("مؤسسة الشفاء")
                win.settings_view.save_settings()
                app.processEvents()

            expected_shifa = f"{win.BASE_TITLE_PREFIX} - مؤسسة الشفاء"
            self.assertEqual(win.windowTitle(), expected_shifa)
            self.assertEqual(win.title_bar.lbl_title.text(), expected_shifa)

            with patch.object(QMessageBox, "information", return_value=QMessageBox.Ok):
                win.settings_view.inp_shop_name.setText("مؤسسة جديدة")
                win.settings_view.save_settings()
                app.processEvents()

            expected_jadida = f"{win.BASE_TITLE_PREFIX} - مؤسسة جديدة"
            self.assertEqual(win.windowTitle(), expected_jadida)
            self.assertEqual(win.title_bar.lbl_title.text(), expected_jadida)

            # Navigate across screens and verify title stays synchronized
            win.navigate_to("products")
            app.processEvents()
            self.assertEqual(win.title_bar.lbl_title.text(), expected_jadida)
            win.close()

            # 2. Reopen MainWindow and verify persisted shop_name overrides stale cached license_info
            win2 = MainWindow(license_info={"shop_name": "اسم قديم بالترخيص", "is_dev_mode": True})
            win2.showMaximized()
            app.processEvents()
            self.assertEqual(win2.windowTitle(), expected_jadida)
            self.assertEqual(win2.title_bar.lbl_title.text(), expected_jadida)

            # 3. Verify the sidebar nav column and the dashboard cards at 1366x768 and 1920x1080
            for w, h in [(1366, 720), (1920, 1020)]:
                win2.resize(w, h)
                app.processEvents()
                sb = win2.sidebar
                self.assertFalse(hasattr(sb, "stats_card"), "Quick Info card must be gone from the sidebar")
                self.assertEqual(len(sb.buttons), 13, "the sidebar keeps one continuous nav list")
                last_row = sb.buttons["settings"]
                self.assertLessEqual(
                    last_row.mapTo(sb, last_row.rect().bottomLeft()).y(),
                    sb.height(),
                    f"Sidebar nav list clipped at {w}x{h}!"
                )
                self.assertLessEqual(
                    win2.dashboard_view.card_suppliers_count.mapTo(
                        win2.dashboard_view, win2.dashboard_view.card_suppliers_count.rect().bottomLeft()
                    ).y(),
                    win2.dashboard_view.height(),
                    f"Dashboard summary cards clipped at {w}x{h}!"
                )

            # 4. Verify ProductsView pagination controls
            pv = win2.products_view
            pv.inp_search.clear()
            pv.cmb_category_filter.setCurrentIndex(0)
            pv.cmb_page_size.setCurrentText("50")
            app.processEvents()

            total_items = pv.total_items
            self.assertGreaterEqual(total_items, 25)
            # With 25 items and page_size=50 -> 1 page -> all 4 buttons disabled
            if total_items <= 50:
                self.assertFalse(pv.btn_first.isEnabled())
                self.assertFalse(pv.btn_prev.isEnabled())
                self.assertFalse(pv.btn_next.isEnabled())
                self.assertFalse(pv.btn_last.isEnabled())
                self.assertIn("1 من 1", pv.lbl_page_info.text())

            # Switch page_size to 10 -> 3 pages for 25 items
            pv.cmb_page_size.setCurrentText("10")
            app.processEvents()
            self.assertEqual(pv.current_page, 1)
            self.assertEqual(pv.table.rowCount(), 10)
            self.assertFalse(pv.btn_first.isEnabled())
            self.assertFalse(pv.btn_prev.isEnabled())
            self.assertTrue(pv.btn_next.isEnabled())
            self.assertTrue(pv.btn_last.isEnabled())
            self.assertIn("1 من 3", pv.lbl_page_info.text())

            page1_codes = {pv.table.item(r, 2).text() for r in range(pv.table.rowCount())}

            # Go to next page (Page 2)
            pv.btn_next.click()
            app.processEvents()
            self.assertEqual(pv.current_page, 2)
            self.assertEqual(pv.table.rowCount(), 10)
            self.assertTrue(pv.btn_first.isEnabled())
            self.assertTrue(pv.btn_prev.isEnabled())
            self.assertTrue(pv.btn_next.isEnabled())
            self.assertTrue(pv.btn_last.isEnabled())
            self.assertIn("2 من 3", pv.lbl_page_info.text())

            page2_codes = {pv.table.item(r, 2).text() for r in range(pv.table.rowCount())}
            self.assertTrue(page1_codes.isdisjoint(page2_codes), "Page 1 and Page 2 must not have duplicate products!")

            # Go to last page (Page 3)
            pv.btn_last.click()
            app.processEvents()
            self.assertEqual(pv.current_page, 3)
            self.assertEqual(pv.table.rowCount(), total_items - 20)
            self.assertTrue(pv.btn_first.isEnabled())
            self.assertTrue(pv.btn_prev.isEnabled())
            self.assertFalse(pv.btn_next.isEnabled())
            self.assertFalse(pv.btn_last.isEnabled())
            self.assertIn("3 من 3", pv.lbl_page_info.text())

            page3_codes = {pv.table.item(r, 2).text() for r in range(pv.table.rowCount())}
            self.assertTrue(page1_codes.isdisjoint(page3_codes))
            self.assertTrue(page2_codes.isdisjoint(page3_codes))

            # Go back to first page
            pv.btn_first.click()
            app.processEvents()
            self.assertEqual(pv.current_page, 1)

            win2.close()
        finally:
            self.db.set_setting("shop_name", original_shop_name)

    def test_09_invoice_time_expenses_categories_and_safe_deletion(self):
        """
        Verifies all 4 new enhancements end-to-end:
        1. Sales invoice exact creation time (recorded once at creation, displayed in POS & printed HTML,
           immutable when reopened later, and 'غير مسجل' fallback when legacy record has no time).
        2. Flexible ExpenseDialog (custom expense category creation on the fly, separate from product categories,
           validation of empty description & amount <= 0, table refresh, and net profit calculation).
        3. Creating a new Product Category from inside ProductDialog without losing entered product fields,
           auto-selecting the new category, and handling cancel/duplicate validation cleanly.
        4. Safe Delete actions for Customers and Suppliers (permanent deletion when unreferenced,
           protection + safe archiving when linked to invoices/purchases/balances).
        """
        import re
        from datetime import date
        from unittest.mock import patch
        from PySide6.QtWidgets import QApplication, QMessageBox, QDialog
        from PySide6.QtCore import Qt
        from ui.main_window import MainWindow
        from ui.dialogs.product_dialog import ProductDialog, CategoryDialog
        from ui.dialogs.contact_dialogs import CustomerDialog, SupplierDialog, ExpenseDialog

        app = QApplication.instance() or QApplication([])
        win = MainWindow(license_info={"shop_name": "اختبار التحديثات الأربعة", "is_dev_mode": True})
        win.showMaximized()
        app.processEvents()

        created_prod_id = None
        created_cat_id = None
        created_exp_id_1 = None
        created_exp_id_2 = None
        custom_exp_cat = "صيانة معدات التبريد الاختبارية"
        cust_unlinked_id = None
        cust_linked_id = None
        sup_unlinked_id = None
        sup_linked_id = None
        created_inv_id = None

        # Pre-clean any remnants from an interrupted run
        with self.db.connection() as conn:
            conn.execute("DELETE FROM sales_invoice_lines WHERE product_id IN (SELECT id FROM products WHERE code = 'TEST-CAT-PROD-09')")
            conn.execute("DELETE FROM stock_movements WHERE product_id IN (SELECT id FROM products WHERE code = 'TEST-CAT-PROD-09')")
            conn.execute("DELETE FROM batches WHERE product_id IN (SELECT id FROM products WHERE code = 'TEST-CAT-PROD-09')")
            conn.execute("DELETE FROM products WHERE code = 'TEST-CAT-PROD-09'")
            conn.execute("DELETE FROM categories WHERE name = 'مخصبات حيوية اختبارية 09'")
            conn.execute("DELETE FROM customer_payments WHERE customer_id IN (SELECT id FROM customers WHERE code IN ('CUST-TIME-09', 'CUST-DEL-OK-09'))")
            conn.execute("DELETE FROM sales_invoices WHERE customer_id IN (SELECT id FROM customers WHERE code IN ('CUST-TIME-09', 'CUST-DEL-OK-09'))")
            conn.execute("DELETE FROM customers WHERE code IN ('CUST-TIME-09', 'CUST-DEL-OK-09')")
            conn.execute("DELETE FROM suppliers WHERE code IN ('SUP-DEL-OK-09', 'SUP-BAL-09')")
            conn.execute("DELETE FROM expenses WHERE title IN ('فاتورة كهرباء المعرض الشهرية', 'صيانة دورية لمروحة التهوية')")
            conn.execute("DELETE FROM expense_categories WHERE name = ?", (custom_exp_cat,))

        try:
            # =========================================================================
            # PART 3: Create New Product Category Inside ProductDialog
            # =========================================================================
            p_dlg = ProductDialog(None, win)
            p_dlg.inp_code.setText("TEST-CAT-PROD-09")
            p_dlg.inp_name.setText("مخصب حيوي نيتروجيني فائق")
            p_dlg.inp_active_ing.setText("بكتيريا مثبتة للنيتروجين")
            p_dlg.spn_buy_price.setValue(95.0)
            p_dlg.spn_sell_price.setValue(135.0)
            p_dlg.spn_initial_qty.setValue(30.0)

            # Test CategoryDialog validation (empty and duplicate)
            cat_dlg = CategoryDialog(p_dlg)
            with patch.object(QMessageBox, "warning", return_value=QMessageBox.Ok) as mock_warn:
                cat_dlg.inp_name.setText("   ")
                cat_dlg._on_save()
                self.assertIsNone(cat_dlg.saved_category_id)
                self.assertTrue(mock_warn.called)

            # Valid new product category creation
            cat_dlg.inp_name.setText("مخصبات حيوية اختبارية 09")
            cat_dlg.inp_description.setText("تصنيف اختباري للمخصبات الحيوية")
            cat_dlg._on_save()
            created_cat_id = cat_dlg.saved_category_id
            self.assertIsNotNone(created_cat_id)

            # Duplicate product category must be rejected
            dup_cat_dlg = CategoryDialog(p_dlg)
            with patch.object(QMessageBox, "warning", return_value=QMessageBox.Ok) as mock_dup_warn:
                dup_cat_dlg.inp_name.setText("مخصبات حيوية اختبارية 09")
                dup_cat_dlg._on_save()
                self.assertIsNone(dup_cat_dlg.saved_category_id)
                self.assertTrue(mock_dup_warn.called)

            # Simulate ProductDialog refreshing & selecting the newly created category
            p_dlg._reload_categories(select_id=created_cat_id)
            self.assertEqual(p_dlg.cmb_category.currentData(), created_cat_id)
            self.assertEqual(p_dlg.cmb_category.currentText(), "مخصبات حيوية اختبارية 09")

            # Verify previously entered product fields were 100% preserved
            self.assertEqual(p_dlg.inp_code.text(), "TEST-CAT-PROD-09")
            self.assertEqual(p_dlg.inp_name.text(), "مخصب حيوي نيتروجيني فائق")
            self.assertEqual(p_dlg.inp_active_ing.text(), "بكتيريا مثبتة للنيتروجين")
            self.assertEqual(p_dlg.spn_buy_price.value(), 95.0)
            self.assertEqual(p_dlg.spn_sell_price.value(), 135.0)

            # Verify cancelling CategoryDialog preserves current selection and fields
            with patch.object(CategoryDialog, "exec", return_value=QDialog.Rejected):
                p_dlg.open_add_category_dialog()
            self.assertEqual(p_dlg.cmb_category.currentData(), created_cat_id)
            self.assertEqual(p_dlg.inp_name.text(), "مخصب حيوي نيتروجيني فائق")

            # Save the product with the new category
            p_dlg._on_save()
            created_prod_id = p_dlg.saved_product_id
            self.assertIsNotNone(created_prod_id)
            saved_prod = self.prod_repo.get_product_by_id(created_prod_id)
            self.assertEqual(saved_prod["category_id"], created_cat_id)
            self.assertEqual(saved_prod["category_name"], "مخصبات حيوية اختبارية 09")

            # Refresh ProductsView and verify category filter has the new category
            win.products_view.refresh_data()
            self.assertGreaterEqual(win.products_view.cmb_category_filter.findData(created_cat_id), 0)

            # =========================================================================
            # PART 1: Sales Invoice Exact Creation Time
            # =========================================================================
            cust_linked_id = self.cust_repo.add_customer(
                code="CUST-TIME-09",
                name="عميل اختبار توقيت الفاتورة",
                phone="01011223344",
                address="المنصورة",
                initial_balance=0.0,
            )
            win._on_contacts_changed()
            win.open_invoice_workflow(preselect_product_id=created_prod_id)
            app.processEvents()

            sv = win.sales_view
            self.assertTrue(re.match(r"^\d{2}:\d{2}:\d{2}$", sv.inp_inv_time.text()))
            sv.cmb_customer.setCurrentIndex(sv.cmb_customer.findData(cust_linked_id))
            sv.spn_qty.setValue(2.0)
            sv.add_to_cart()

            with patch.object(QMessageBox, "information", return_value=QMessageBox.Ok):
                sv.complete_sale(print_after=False)

            recent_sales = self.sales_repo.get_sales(limit=5)
            inv_row = next((r for r in recent_sales if r["customer_id"] == cust_linked_id), None)
            self.assertIsNotNone(inv_row)
            created_inv_id = inv_row["id"]

            # Verify invoice_time is HH:MM:SS and matches display_time
            recorded_time = inv_row["invoice_time"]
            self.assertIsNotNone(recorded_time)
            self.assertTrue(re.match(r"^\d{2}:\d{2}:\d{2}$", recorded_time))
            self.assertEqual(inv_row["display_time"], recorded_time)

            # Verify reopening the invoice later returns the exact same timestamp
            reopened_inv = self.sales_repo.get_sale_by_id(created_inv_id)
            self.assertEqual(reopened_inv["invoice_time"], recorded_time)
            self.assertEqual(reopened_inv["display_time"], recorded_time)

            # Verify POS history table displays creation time in column 2
            sv.refresh_data()
            app.processEvents()
            self.assertEqual(sv.tbl_history.item(0, 0).text(), reopened_inv["invoice_number"])
            self.assertEqual(sv.tbl_history.item(0, 1).text(), fmt_date(reopened_inv["date"]))
            self.assertEqual(sv.tbl_history.item(0, 2).text(), recorded_time)

            # Verify printed HTML includes both Date and Time
            html = sv.generate_invoice_html(reopened_inv)
            self.assertIn("التاريخ:", html)
            self.assertIn(fmt_date(reopened_inv["date"]), html)
            self.assertIn("الوقت:", html)
            self.assertIn(recorded_time, html)

            # Verify legacy invoice fallback when no time exists
            legacy_time = self.sales_repo.extract_invoice_time({"date": "2025-05-01", "invoice_time": None, "created_at": "2025-05-01"})
            self.assertEqual(legacy_time, "غير مسجل")

            # =========================================================================
            # PART 2: Flexible Expense Entry (ExpenseDialog) & Financial Reports
            # =========================================================================
            today_str = date.today().strftime("%Y-%m-%d")
            summary_before = self.report_srv.get_financial_summary("2000-01-01", "2099-12-31")

            exp_dlg = ExpenseDialog(win)
            # 1. Validate empty title is rejected
            with patch.object(QMessageBox, "warning", return_value=QMessageBox.Ok) as mock_exp_warn:
                exp_dlg.inp_title.setText("")
                exp_dlg.spn_amount.setValue(100.0)
                exp_dlg._on_save()
                self.assertIsNone(exp_dlg.saved_expense_id)
                self.assertTrue(mock_exp_warn.called)

            # 2. Validate amount <= 0 is rejected
            with patch.object(QMessageBox, "warning", return_value=QMessageBox.Ok) as mock_amt_warn:
                exp_dlg.inp_title.setText("مصروف تجريبي")
                exp_dlg.spn_amount.setValue(0.0)
                exp_dlg._on_save()
                self.assertIsNone(exp_dlg.saved_expense_id)
                self.assertTrue(mock_amt_warn.called)

            # 3. Save expense with an existing category
            exp_dlg.cmb_category.setCurrentIndex(0)
            exp_dlg.inp_title.setText("فاتورة كهرباء المعرض الشهرية")
            exp_dlg.spn_amount.setValue(350.0)
            exp_dlg.cmb_payment_method.setCurrentText("نقدي - الخزينة")
            exp_dlg.txt_notes.setPlainText("إيصال رقم 7788")
            exp_dlg._on_save()
            created_exp_id_1 = exp_dlg.saved_expense_id
            self.assertIsNotNone(created_exp_id_1)

            # 4. Save expense with a brand-new custom category created on the fly
            exp_dlg2 = ExpenseDialog(win)
            exp_dlg2.inp_custom_category.setText(custom_exp_cat)
            exp_dlg2.add_new_category_inline()
            self.assertEqual(exp_dlg2.cmb_category.currentData(), custom_exp_cat)
            exp_dlg2.inp_title.setText("صيانة دورية لمروحة التهوية")
            exp_dlg2.spn_amount.setValue(650.0)
            exp_dlg2.cmb_payment_method.setCurrentText("تحويل بنكي")
            exp_dlg2.txt_notes.setPlainText("شركة الصيانة الهندسية")
            exp_dlg2._on_save()
            created_exp_id_2 = exp_dlg2.saved_expense_id
            self.assertIsNotNone(created_exp_id_2)

            # Verify custom expense category is in expense_categories but NOT in product categories
            self.assertIn(custom_exp_cat, self.exp_repo.get_expense_categories())
            prod_cat_names = [c["name"] for c in self.prod_repo.get_categories()]
            self.assertNotIn(custom_exp_cat, prod_cat_names)

            # Refresh ExpensesView and verify both expenses appear
            win.expenses_view.refresh_data()
            app.processEvents()
            exp_titles = [win.expenses_view.table.item(r, 3).text() for r in range(win.expenses_view.table.rowCount())]
            self.assertIn("فاتورة كهرباء المعرض الشهرية", exp_titles)
            self.assertIn("صيانة دورية لمروحة التهوية", exp_titles)

            # Verify Financial Reports include the new expenses (+1000.00 total) and subtract from Net Profit
            summary_after = self.report_srv.get_financial_summary("2000-01-01", "2099-12-31")
            self.assertAlmostEqual(
                summary_after["total_expenses"] - summary_before["total_expenses"],
                1000.0,
                places=2
            )
            self.assertAlmostEqual(
                summary_after["net_profit"],
                summary_after["gross_profit"] - summary_after["total_expenses"],
                places=2
            )

            # =========================================================================
            # PART 4: Safe Customer and Supplier Deletion
            # =========================================================================
            # A. Unreferenced Customer -> Safe Permanent Deletion
            win.navigate_to("customers")
            cust_unlinked_id = self.cust_repo.add_customer(
                code="CUST-DEL-OK-09",
                name="عميل بدون معاملات للحذف",
                phone="01100001111",
                address="طنطا",
                initial_balance=0.0,
            )
            win.customers_view.refresh_data()
            app.processEvents()

            # Select cust_unlinked_id in CustomersView table
            target_row = -1
            for r in range(win.customers_view.table.rowCount()):
                if win.customers_view.table.item(r, 0).data(Qt.UserRole) == cust_unlinked_id:
                    target_row = r
                    break
            self.assertGreaterEqual(target_row, 0)
            win.customers_view.table.setCurrentCell(target_row, 0)

            # Cancel confirmation first -> customer must still exist
            with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
                win.customers_view.delete_selected_customer()
            self.assertIsNotNone(self.cust_repo.get_customer_by_id(cust_unlinked_id))

            # Confirm deletion -> customer must be permanently deleted
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes), \
                 patch.object(QMessageBox, "information", return_value=QMessageBox.Ok), \
                 patch.object(QMessageBox, "warning", return_value=QMessageBox.Ok), \
                 patch.object(QMessageBox, "critical", return_value=QMessageBox.Ok):
                win.customers_view.delete_selected_customer()
            self.assertIsNone(self.cust_repo.get_customer_by_id(cust_unlinked_id))
            cust_unlinked_id = None

            # B. Linked Customer (has sales invoice created_inv_id) -> delete archives, never erases
            status_linked = self.cust_repo.get_customer_deletion_status(cust_linked_id)
            self.assertTrue(status_linked["can_delete"], "a settled balance may be removed from the active list")
            self.assertTrue(status_linked["has_history"])
            self.assertGreaterEqual(status_linked["sales_count"], 1)

            # Select linked customer in CustomersView and confirm safe archiving
            win.customers_view.refresh_data()
            target_row = -1
            for r in range(win.customers_view.table.rowCount()):
                if win.customers_view.table.item(r, 0).data(Qt.UserRole) == cust_linked_id:
                    target_row = r
                    break
            self.assertGreaterEqual(target_row, 0)
            win.customers_view.table.setCurrentCell(target_row, 0)

            with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes), \
                 patch.object(QMessageBox, "information", return_value=QMessageBox.Ok):
                win.customers_view.delete_selected_customer()

            # Verify customer is archived (hidden from active get_customers, but still in DB and linked to invoice!)
            active_cust_ids = [c["id"] for c in self.cust_repo.get_customers()]
            self.assertNotIn(cust_linked_id, active_cust_ids)
            archived_cust = self.cust_repo.get_customer_by_id(cust_linked_id)
            self.assertIsNotNone(archived_cust)
            self.assertEqual(archived_cust["is_active"], 0)
            still_intact_inv = self.sales_repo.get_sale_by_id(created_inv_id)
            self.assertEqual(still_intact_inv["customer_name"], "عميل اختبار توقيت الفاتورة")

            # C. Unreferenced Supplier -> Safe Permanent Deletion
            win.navigate_to("suppliers")
            sup_unlinked_id = self.sup_repo.add_supplier(
                code="SUP-DEL-OK-09",
                name="مورد بدون معاملات للحذف",
                phone="01200002222",
                address="القاهرة",
                company="شركة تجريبية",
                initial_balance=0.0,
            )
            win.suppliers_view.refresh_data()
            app.processEvents()

            s_row = -1
            for r in range(win.suppliers_view.table.rowCount()):
                if win.suppliers_view.table.item(r, 0).data(Qt.UserRole) == sup_unlinked_id:
                    s_row = r
                    break
            self.assertGreaterEqual(s_row, 0)
            win.suppliers_view.table.setCurrentCell(s_row, 0)

            with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes), \
                 patch.object(QMessageBox, "information", return_value=QMessageBox.Ok), \
                 patch.object(QMessageBox, "warning", return_value=QMessageBox.Ok), \
                 patch.object(QMessageBox, "critical", return_value=QMessageBox.Ok):
                win.suppliers_view.delete_selected_supplier()
            self.assertIsNone(self.sup_repo.get_supplier_by_id(sup_unlinked_id))
            sup_unlinked_id = None

            # D. Supplier with non-zero balance -> Block Delete, Offer Archive
            sup_linked_id = self.sup_repo.add_supplier(
                code="SUP-BAL-09",
                name="مورد له مستحقات مالية",
                phone="01299998888",
                address="الجيزة",
                company="توكيل اختباري",
                initial_balance=2500.0,
            )
            sup_status = self.sup_repo.get_supplier_deletion_status(sup_linked_id)
            self.assertFalse(sup_status["can_delete"])
            with self.assertRaises(ValueError):
                self.sup_repo.delete_supplier(sup_linked_id)

            win.suppliers_view.refresh_data()
            s_row = -1
            for r in range(win.suppliers_view.table.rowCount()):
                if win.suppliers_view.table.item(r, 0).data(Qt.UserRole) == sup_linked_id:
                    s_row = r
                    break
            self.assertGreaterEqual(s_row, 0)
            win.suppliers_view.table.setCurrentCell(s_row, 0)

            with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes), \
                 patch.object(QMessageBox, "information", return_value=QMessageBox.Ok):
                win.suppliers_view.delete_selected_supplier()

            active_sup_ids = [s["id"] for s in self.sup_repo.get_suppliers()]
            self.assertNotIn(sup_linked_id, active_sup_ids)
            archived_sup = self.sup_repo.get_supplier_by_id(sup_linked_id)
            self.assertIsNotNone(archived_sup)
            self.assertEqual(archived_sup["is_active"], 0)

        finally:
            win.close()
            with self.db.connection() as conn:
                if created_inv_id:
                    conn.execute("DELETE FROM customer_payments WHERE invoice_id = ?", (created_inv_id,))
                    conn.execute("DELETE FROM stock_movements WHERE reference_type = 'SALES_INVOICE' AND reference_id = ?", (created_inv_id,))
                    conn.execute("DELETE FROM sales_invoice_lines WHERE invoice_id = ?", (created_inv_id,))
                    conn.execute("DELETE FROM sales_invoices WHERE id = ?", (created_inv_id,))
                if created_prod_id:
                    conn.execute("DELETE FROM sales_invoice_lines WHERE product_id = ?", (created_prod_id,))
                    conn.execute("DELETE FROM stock_movements WHERE product_id = ?", (created_prod_id,))
                    conn.execute("DELETE FROM batches WHERE product_id = ?", (created_prod_id,))
                    conn.execute("DELETE FROM products WHERE id = ?", (created_prod_id,))
                if created_cat_id:
                    conn.execute("DELETE FROM categories WHERE id = ?", (created_cat_id,))
                for eid in (created_exp_id_1, created_exp_id_2):
                    if eid:
                        conn.execute("DELETE FROM expenses WHERE id = ?", (eid,))
                conn.execute("DELETE FROM expense_categories WHERE name = ?", (custom_exp_cat,))
                for cid in (cust_unlinked_id, cust_linked_id):
                    if cid:
                        conn.execute("DELETE FROM customer_payments WHERE customer_id = ?", (cid,))
                        conn.execute("DELETE FROM customers WHERE id = ?", (cid,))
                for sid in (sup_unlinked_id, sup_linked_id):
                    if sid:
                        conn.execute("DELETE FROM supplier_payments WHERE supplier_id = ?", (sid,))
                        conn.execute("DELETE FROM suppliers WHERE id = ?", (sid,))

    def test_10_all_14_requirements_verification(self):
        """
        Comprehensive verification of all 14 requirements from the Improvement Plan:
        1. Customer Form Terminology (no 'المزارع', uses 'اسم العميل')
        2. General Store Settings ('إعدادات المتجر' instead of 'إعدادات المتجر الزراعي')
        3. Delete Selected Item in Purchases ('حذف البند المحدد', draft-only removal, Arabic message when none selected)
        4. Product Returns & Inventory Movements (sellable vs damaged return, batch stock restore, movement ledger, over-return block, report integration)
        5. Alphabetical Product Sorting (Arabic first alphabetically, then English alphabetically, deterministic)
        6. Open & Print Existing Sales Invoices (double-click in tbl_history opens SalesInvoiceViewDialog with historical values & print button)
        7. Simplify Product Management (10 columns without Edit/Delete columns, toolbar/context-menu/double-click actions, deletion protection)
           & Add New Product Directly from Purchasing (PurchaseProductSelectorDialog + ProductDialog keeping purchase draft intact)
        8. Remove Small Closable Tabs (WorkspaceTabBar removed, main RibbonToolbar intact)
        9. Simplify & Align Main Sidebar ('إنشاء فاتورة' kept, 'المبيعات' removed, fixed icon/text alignment)
        10. Replace Purchases Screen Presentation with Add-Product Workflow ('إضافة منتج' navigation & screen header, product selector dialog)
        11. Warn When Selling Price Is Below Cost (live non-blocking Arabic warning in ProductDialog)
        12. Manage Base Units (add unit, duplicate/empty validation, delete unused unit, block deleting unit in use)
        13. Percentage-Based Invoice Discount (0-100%, monetary calculation, legacy fixed-amount invoice backward compatibility)
        14. Multiple Expiry-Date Batches & FEFO (separate batches per expiry date, never overwrite old batch expiry, exclude expired batches from FEFO, multi-batch allocation & return)
        """
        from unittest.mock import patch
        from PySide6.QtWidgets import QApplication, QMessageBox, QDialog, QLabel, QGroupBox
        from PySide6.QtCore import Qt
        from ui.main_window import MainWindow
        from ui.dialogs.contact_dialogs import CustomerDialog
        from ui.dialogs.product_dialog import ProductDialog, UnitDialog
        from ui.views.purchases_view import PurchaseProductSelectorDialog
        from ui.views.pos_view import SalesInvoiceViewDialog, SalesReturnDialog
        from utils.arabic_search import sort_products_alphabetically

        app = QApplication.instance() or QApplication([])
        win = MainWindow(license_info={"shop_name": "متجر الاختبار الشامل", "is_dev_mode": True})
        win.showMaximized()
        app.processEvents()

        created_prod_ids = []
        created_unit_ids = []
        created_pur_ids = []
        created_inv_ids = []
        created_ret_ids = []

        # Pre-clean any remnants from interrupted runs
        with self.db.connection() as conn:
            for code in ("TEST-R14-MULTI", "TEST-R7B-PUR", "TEST-SORT-AR1", "TEST-SORT-AR2", "TEST-SORT-EN1", "TEST-SORT-EN2"):
                conn.execute("DELETE FROM sales_returns WHERE product_id IN (SELECT id FROM products WHERE code = ?)", (code,))
                conn.execute("DELETE FROM sales_batch_allocations WHERE product_id IN (SELECT id FROM products WHERE code = ?)", (code,))
                conn.execute("DELETE FROM sales_invoice_lines WHERE product_id IN (SELECT id FROM products WHERE code = ?)", (code,))
                conn.execute("DELETE FROM purchase_invoice_lines WHERE product_id IN (SELECT id FROM products WHERE code = ?)", (code,))
                conn.execute("DELETE FROM stock_movements WHERE product_id IN (SELECT id FROM products WHERE code = ?)", (code,))
                conn.execute("DELETE FROM batches WHERE product_id IN (SELECT id FROM products WHERE code = ?)", (code,))
                conn.execute("DELETE FROM products WHERE code = ?", (code,))
            conn.execute("DELETE FROM units WHERE name IN ('وحدة اختبار مؤقتة 12', 'وحدة مرتبطة بمنتج 12')")

        try:
            # =========================================================================
            # REQUIREMENT 1: Customer Form Terminology
            # =========================================================================
            c_add_dlg = CustomerDialog(None, win)
            self.assertEqual(c_add_dlg.windowTitle(), "إضافة عميل جديد")
            c_add_labels = [lbl.text() for lbl in c_add_dlg.findChildren(QLabel)]
            self.assertTrue(any("اسم العميل" in t for t in c_add_labels))
            for t in c_add_labels:
                self.assertNotIn("المزارع", t)
            self.assertNotIn("المزارع", c_add_dlg.inp_name.placeholderText())

            existing_customers = self.cust_repo.get_customers()
            if existing_customers:
                c_edit_dlg = CustomerDialog(existing_customers[0], win)
                self.assertEqual(c_edit_dlg.windowTitle(), "تعديل بيانات العميل")
                for lbl in c_edit_dlg.findChildren(QLabel):
                    self.assertNotIn("المزارع", lbl.text())

            # Check CustomersView table headers
            cust_headers = [
                win.customers_view.table.horizontalHeaderItem(c).text()
                for c in range(win.customers_view.table.columnCount())
            ]
            self.assertIn("اسم العميل", cust_headers)
            for h in cust_headers:
                self.assertNotIn("المزارع", h)

            # =========================================================================
            # REQUIREMENT 2: General Store Settings
            # =========================================================================
            from PySide6.QtWidgets import QFrame as _QFrame, QLabel as _QLabel
            settings_groups = []
            for card in win.settings_view.findChildren(_QFrame):
                if card.objectName() != "settingsCard":
                    continue
                for lbl in card.findChildren(_QLabel):
                    if lbl.parent() is card and lbl.text():
                        settings_groups.append(lbl.text())
            self.assertTrue(any("إعدادات المتجر" in title for title in settings_groups))
            for title in settings_groups:
                self.assertNotIn("الزراعي", title)

            # =========================================================================
            # REQUIREMENT 8: Remove the Small Closable Tabs
            # =========================================================================
            self.assertIsNone(win.tab_bar)
            self.assertTrue(win.ribbon.isVisible())
            for k in ("dashboard", "products", "pos", "purchases", "inventory", "movements", "settings"):
                win.navigate_to(k)
                app.processEvents()
                self.assertIsNone(win.tab_bar)

            # =========================================================================
            # REQUIREMENT 9: Simplify and Align the Main Sidebar
            # =========================================================================
            sb = win.sidebar
            self.assertNotIn("sales", sb.buttons, "Duplicate 'المبيعات' button must be removed from sidebar!")
            # In Screenshot 2 target design, create invoice is the prominent action button on ProductsView
            self.assertEqual(win.products_view.btn_create_invoice.text(), "إنشاء فاتورة")
            self.assertEqual(sb.buttons["purchases"].text(), "إضافة منتج")

            # Verify consistent dimensions, icons on the RIGHT in one vertical alignment, equal spacing, and text on the LEFT
            sample_btn = next(iter(sb.buttons.values()))
            btn_heights = {btn.height() for btn in sb.buttons.values()}
            icon_widths = {btn.icon_label.width() for btn in sb.buttons.values()}
            icon_x_coords = {btn.icon_label.geometry().x() for btn in sb.buttons.values()}
            text_right_coords = {btn.text_label.geometry().right() for btn in sb.buttons.values()}
            gaps = {btn.icon_label.geometry().left() - btn.text_label.geometry().right() - 1 for btn in sb.buttons.values()}
            self.assertEqual(btn_heights, {sample_btn.ROW_HEIGHT})
            self.assertEqual(icon_widths, {sample_btn.ICON_BOX_SIZE})
            self.assertEqual(len(icon_x_coords), 1, "All sidebar icons must be aligned along the exact same vertical line!")
            self.assertEqual(len(text_right_coords), 1, "All sidebar text labels must start at the exact same horizontal position!")
            self.assertEqual(gaps, {sample_btn.ICON_TEXT_SPACING}, "Spacing between icon and text must be equal across all sidebar rows!")
            for btn in sb.buttons.values():
                self.assertGreater(
                    btn.icon_label.geometry().left(),
                    btn.text_label.geometry().right(),
                    f"Icon must be on the RIGHT and text on the LEFT in button '{btn.key}'!"
                )

            # =========================================================================
            # REQUIREMENT 5: Alphabetical Product Sorting (Arabic first, then English)
            # =========================================================================
            sample_prods = [
                {"id": 1, "name": "Zebra Item", "code": "E2"},
                {"id": 2, "name": "  بذور طماطم", "code": "A2"},
                {"id": 3, "name": "Alpha Item", "code": "E1"},
                {"id": 4, "name": "أسمده ورقية", "code": "A1"},
                {"id": 5, "name": "مبيد فطري", "code": "A3"},
                {"id": 6, "name": "100 منتج رقمي", "code": "O1"},
            ]
            sorted_sample = sort_products_alphabetically(sample_prods)
            sorted_ids = [p["id"] for p in sorted_sample]
            # Expected: Arabic ('أسمده ورقية', 'بذور طماطم', 'مبيد فطري') -> English ('Alpha Item', 'Zebra Item') -> Other ('100 منتج رقمي')
            self.assertEqual(sorted_ids, [4, 2, 5, 3, 1, 6])

            # Verify DB get_products returns Arabic before English
            db_prods = self.prod_repo.get_products(limit=500)
            self.assertGreaterEqual(len(db_prods), 20)
            self.assertEqual([p["id"] for p in db_prods], [p["id"] for p in sort_products_alphabetically(db_prods)])

            # =========================================================================
            # REQUIREMENT 11: Warn When Selling Price Is Below Cost
            # =========================================================================
            p_warn_dlg = ProductDialog(None, win)
            p_warn_dlg.show()
            app.processEvents()
            p_warn_dlg.spn_buy_price.setValue(100.0)
            p_warn_dlg.spn_sell_price.setValue(120.0)
            app.processEvents()
            self.assertTrue(p_warn_dlg.lbl_price_warning.isHidden())

            # Selling price < purchase price -> non-blocking warning appears immediately
            p_warn_dlg.spn_sell_price.setValue(85.0)
            app.processEvents()
            self.assertFalse(p_warn_dlg.lbl_price_warning.isHidden())
            self.assertIn("سعر البيع أقل من سعر الشراء", p_warn_dlg.lbl_price_warning.text())

            # Selling price == purchase price -> warning disappears
            p_warn_dlg.spn_sell_price.setValue(100.0)
            app.processEvents()
            self.assertTrue(p_warn_dlg.lbl_price_warning.isHidden())

            # Purchase price raised above selling price -> warning reappears
            p_warn_dlg.spn_buy_price.setValue(110.0)
            app.processEvents()
            self.assertFalse(p_warn_dlg.lbl_price_warning.isHidden())
            p_warn_dlg.close()

            # =========================================================================
            # REQUIREMENT 12: Manage Base Units
            # =========================================================================
            u_dlg = UnitDialog(win)
            # 1. Empty unit name rejected
            with patch.object(QMessageBox, "warning", return_value=QMessageBox.Ok) as mock_u_warn:
                u_dlg.inp_name.setText("   ")
                u_dlg._on_add_unit()
                self.assertTrue(mock_u_warn.called)

            # 2. Add valid new unit
            with patch.object(QMessageBox, "information", return_value=QMessageBox.Ok):
                u_dlg.inp_name.setText("وحدة اختبار مؤقتة 12")
                u_dlg.inp_symbol.setText("و.م")
                u_dlg._on_add_unit()
            temp_unit_id = u_dlg.saved_unit_id
            self.assertIsNotNone(temp_unit_id)
            created_unit_ids.append(temp_unit_id)

            # 3. Duplicate unit name rejected
            with patch.object(QMessageBox, "warning", return_value=QMessageBox.Ok) as mock_dup_u:
                u_dlg.inp_name.setText("وحدة اختبار مؤقتة 12")
                u_dlg._on_add_unit()
                self.assertTrue(mock_dup_u.called)

            # 4. Delete unused unit -> succeeds
            del_status = self.prod_repo.get_unit_deletion_status(temp_unit_id)
            self.assertTrue(del_status["can_delete"])
            self.prod_repo.delete_unit(temp_unit_id)
            created_unit_ids.remove(temp_unit_id)

            # 5. Unit referenced by a product -> deletion blocked
            linked_unit_id = self.prod_repo.add_unit("وحدة مرتبطة بمنتج 12", "و.ر")
            created_unit_ids.append(linked_unit_id)

            # =========================================================================
            # REQUIREMENT 7A: Products Table (No Edit/Delete Columns) & Safe Delete
            # =========================================================================
            win.navigate_to("products")
            app.processEvents()
            pv = win.products_view
            pv.refresh_data()
            app.processEvents()
            self.assertEqual(pv.table.columnCount(), 9)
            prod_headers = [pv.table.horizontalHeaderItem(c).text() for c in range(pv.table.columnCount())]
            self.assertNotIn("العلامة التجارية", prod_headers)
            self.assertNotIn("تعديل", prod_headers)
            self.assertNotIn("حذف", prod_headers)
            self.assertTrue(pv.btn_edit.isVisible())
            self.assertTrue(pv.btn_delete.isVisible())

            # =========================================================================
            # REQUIREMENT 3, 7B, 10: Purchases ('إضافة منتج'), Add New Product from
            # Purchasing, and Delete Selected Item ('حذف البند المحدد')
            # =========================================================================
            win.navigate_to("purchases")
            app.processEvents()
            pur_v = win.purchases_view
            self.assertTrue(pur_v.btn_add.isVisible())
            self.assertTrue(pur_v.btn_new_catalog_product.isVisible())
            self.assertEqual(pur_v.btn_add.text(), "➕ إدراج")
            self.assertTrue(hasattr(pur_v, "btn_open_product_selector"))
            self.assertTrue(hasattr(pur_v, "btn_remove_line"))

            # Click delete selected item when no row is selected -> shows Arabic warning
            pur_v.cart_lines.clear()
            pur_v._refresh_lines()
            with patch.object(QMessageBox, "information", return_value=QMessageBox.Ok) as mock_no_sel:
                pur_v.remove_selected_line()
                self.assertTrue(mock_no_sel.called)

            # Add an existing product line to the purchase draft first
            existing_p = db_prods[0]
            pur_v.select_product_by_id(existing_p["id"])
            pur_v.inp_batch.setText("DRAFT-LOT-1")
            pur_v.spn_qty.setValue(4.0)
            pur_v.spn_cost.setValue(50.0)
            pur_v.add_line()
            self.assertEqual(len(pur_v.cart_lines), 1)
            self.assertIn("200.00", pur_v.lbl_total.text())

            # Now simulate adding a brand-new product from inside the purchasing workflow (Req 7B & 10)
            new_pur_dlg = ProductDialog(None, pur_v, from_purchase_workflow=True)
            new_pur_dlg.inp_code.setText("TEST-R7B-PUR")
            new_pur_dlg.inp_name.setText("منتج جديد من شاشة التوريد")
            new_pur_dlg._reload_units(select_id=linked_unit_id)
            new_pur_dlg.spn_buy_price.setValue(80.0)
            new_pur_dlg.spn_sell_price.setValue(110.0)
            new_pur_dlg._on_save()
            r7b_prod_id = new_pur_dlg.saved_product_id
            self.assertIsNotNone(r7b_prod_id)
            created_prod_ids.append(r7b_prod_id)

            # Verify linked_unit_id cannot be deleted now because TEST-R7B-PUR uses it (Req 12)
            u_linked_status = self.prod_repo.get_unit_deletion_status(linked_unit_id)
            self.assertFalse(u_linked_status["can_delete"])
            with self.assertRaises(ValueError):
                self.prod_repo.delete_unit(linked_unit_id)

            # Verify PurchaseProductSelectorDialog finds the newly created product
            sel_dlg = PurchaseProductSelectorDialog(parent=pur_v)
            sel_dlg.inp_search.setText("منتج جديد من شاشة التوريد")
            app.processEvents()
            self.assertEqual(sel_dlg.tbl_products.rowCount(), 1)
            sel_dlg.tbl_products.setCurrentCell(0, 0)
            sel_dlg.confirm_selection()
            self.assertIsNotNone(sel_dlg.selected_product)
            self.assertEqual(sel_dlg.selected_product["id"], r7b_prod_id)

            # Select the newly created product in PurchasesView while keeping the existing draft intact!
            pur_v.select_product_by_id(r7b_prod_id)
            self.assertEqual(pur_v.cmb_product.currentData()["id"], r7b_prod_id)
            self.assertEqual(len(pur_v.cart_lines), 1, "Existing purchase draft must remain intact!")

            # Add the newly created product as the 2nd line in the purchase draft
            pur_v.inp_batch.setText("DRAFT-LOT-2")
            pur_v.spn_qty.setValue(3.0)
            pur_v.spn_cost.setValue(80.0)
            pur_v.add_line()
            self.assertEqual(len(pur_v.cart_lines), 2)
            # Total = (4 * 50) + (3 * 80) = 200 + 240 = 440.00
            self.assertIn("440.00", pur_v.lbl_total.text())

            # Select row 0 and click 'حذف البند المحدد' (Req 3)
            pur_v.tbl_lines.setCurrentCell(0, 0)
            pur_v.remove_selected_line()
            self.assertEqual(len(pur_v.cart_lines), 1)
            self.assertEqual(pur_v.cart_lines[0]["product_id"], r7b_prod_id)
            self.assertIn("240.00", pur_v.lbl_total.text())
            # Verify existing_p was NOT deleted from database
            self.assertIsNotNone(self.prod_repo.get_product_by_id(existing_p["id"]))
            pur_v.cart_lines.clear()
            pur_v._refresh_lines()

            # =========================================================================
            # REQUIREMENT 14: Multiple Expiry-Date Batches & Strict FEFO
            # =========================================================================
            r14_prod_id = self.prod_repo.add_product({
                "code": "TEST-R14-MULTI",
                "name": "صنف اختبار تعدد الصلاحيات والمرتجعات",
                "category_id": 1,
                "brand_id": 1,
                "base_unit_id": 1,
                "purchase_price": 100.0,
                "selling_price": 160.0,
                "min_stock": 2.0,
                "has_expiry": 1,
            })
            created_prod_ids.append(r14_prod_id)

            # Receive Batch A (earlier expiry: 2027-03-01, qty=5, cost=100)
            # and Batch B (later expiry: 2027-09-01, qty=10, cost=110) with the SAME batch_number to prove
            # that different expiry dates NEVER overwrite an existing batch's expiry date!
            pur_1, _ = self.pur_repo.create_purchase(
                {"supplier_id": 1, "date": "2026-10-10", "subtotal": 500.0, "total": 500.0, "paid_amount": 500.0},
                [{"product_id": r14_prod_id, "batch_number": "SHARED-LOT", "expiry_date": "2027-03-01", "quantity": 5.0, "unit_name": "عبوة", "unit_cost": 100.0}]
            )
            created_pur_ids.append(pur_1)

            pur_2, _ = self.pur_repo.create_purchase(
                {"supplier_id": 1, "date": "2026-10-11", "subtotal": 1100.0, "total": 1100.0, "paid_amount": 1100.0},
                [{"product_id": r14_prod_id, "batch_number": "SHARED-LOT", "expiry_date": "2027-09-01", "quantity": 10.0, "unit_name": "عبوة", "unit_cost": 110.0}]
            )
            created_pur_ids.append(pur_2)

            # Also add an EXPIRED batch (expiry: 2024-01-01, qty=20, cost=90)
            expired_batch_id = self.batch_repo.add_batch({
                "product_id": r14_prod_id,
                "batch_number": "EXPIRED-LOT",
                "expiry_date": "2024-01-01",
                "quantity": 20.0,
                "purchase_cost": 90.0,
            })

            all_batches = self.batch_repo.get_batches_for_product(r14_prod_id, only_available=False, include_expired=True)
            self.assertEqual(len(all_batches), 3, "Must keep separate batch records for each expiry date!")
            non_expired_batches = self.batch_repo.get_batches_for_product(r14_prod_id, only_available=True, include_expired=False)
            self.assertEqual(len(non_expired_batches), 2)
            self.assertEqual(non_expired_batches[0]["expiry_date"], "2027-03-01")
            self.assertAlmostEqual(float(non_expired_batches[0]["quantity_remaining"]), 5.0)
            self.assertEqual(non_expired_batches[1]["expiry_date"], "2027-09-01")
            self.assertAlmostEqual(float(non_expired_batches[1]["quantity_remaining"]), 10.0)

            # Verify ProductRepository available_quantity excludes expired batch (5 + 10 = 15, not 35)
            r14_info = self.prod_repo.get_product_by_id(r14_prod_id)
            self.assertAlmostEqual(float(r14_info["available_quantity"]), 15.0)
            self.assertAlmostEqual(float(r14_info["expired_quantity"]), 20.0)

            # Verify ProductDialog in Edit mode displays all 3 batches in tbl_product_batches
            p_edit_r14 = ProductDialog(r14_info, win)
            self.assertEqual(p_edit_r14.tbl_product_batches.rowCount(), 3)

            # Sell 8 units -> FEFO must take 5 from 2027-03-01 and 3 from 2027-09-01, and 0 from 2024-01-01!
            # Also apply a 12.5% discount (Requirement 13):
            # Subtotal = 8 * 160 = 1280.0, Discount 12.5% = 160.0, Net Total = 1120.0
            inv_r14_id, inv_r14_num = self.sales_repo.create_sale(
                {
                    "date": "2026-10-12",
                    "subtotal": 1280.0,
                    "discount": 160.0,
                    "discount_type": "PERCENT",
                    "discount_percent": 12.5,
                    "total": 1120.0,
                    "paid_amount": 1120.0,
                    "remaining_amount": 0.0,
                    "payment_type": "CASH",
                },
                [{"product_id": r14_prod_id, "quantity": 8.0, "unit_name": "عبوة", "unit_price": 160.0}]
            )
            created_inv_ids.append(inv_r14_id)

            # Check remaining batch quantities after FEFO sale of 8 units
            batches_after_sale = {
                b["expiry_date"]: float(b["quantity_remaining"])
                for b in self.batch_repo.get_batches_for_product(r14_prod_id, only_available=False)
            }
            self.assertAlmostEqual(batches_after_sale["2027-03-01"], 0.0)
            self.assertAlmostEqual(batches_after_sale["2027-09-01"], 7.0)
            self.assertAlmostEqual(batches_after_sale["2024-01-01"], 20.0, "Expired batch must never be sold!")
            self.assertAlmostEqual(float(self.prod_repo.get_product_by_id(r14_prod_id)["available_quantity"]), 7.0)

            # Verify historical Product deletion is blocked now that r14_prod_id is referenced in purchases & sales (Req 7A)
            p_del_status = self.prod_repo.get_product_deletion_status(r14_prod_id)
            self.assertFalse(p_del_status["can_delete"])
            with self.assertRaises(ValueError):
                self.prod_repo.delete_product(r14_prod_id)

            # =========================================================================
            # REQUIREMENT 6: Open and Print Existing Sales Invoices
            # =========================================================================
            # Change current product selling price to 250.0 and verify SalesInvoiceViewDialog still shows historical 160.0!
            r14_updated = self.prod_repo.get_product_by_id(r14_prod_id)
            r14_updated["selling_price"] = 250.0
            self.prod_repo.update_product(r14_prod_id, r14_updated)

            win.sales_view.refresh_data()
            app.processEvents()
            inv_view_dlg = SalesInvoiceViewDialog(inv_r14_id, win)
            self.assertIsNotNone(inv_view_dlg.sale_data)
            self.assertEqual(inv_view_dlg.sale_data["invoice_number"], inv_r14_num)
            self.assertEqual(inv_view_dlg.tbl_lines.rowCount(), 1)
            self.assertIn("160.00", inv_view_dlg.tbl_lines.item(0, 5).text(), "Must display historical unit price 160.00, not current 250.00!")
            self.assertEqual(inv_view_dlg.btn_print.text(), "🖨️ طباعة الفاتورة")
            inv_html = inv_view_dlg.generate_invoice_html()
            self.assertIn(inv_r14_num, inv_html)
            self.assertIn("12.5%", inv_html)
            self.assertIn("1,120", inv_html)

            # =========================================================================
            # REQUIREMENT 13: Legacy Fixed-Amount Discount Backward Compatibility
            # =========================================================================
            legacy_sale = {
                "discount": 75.0,
                "discount_type": "AMOUNT",
                "discount_percent": 0.0,
                "subtotal": 500.0,
            }
            self.assertEqual(self.sales_repo.format_discount_display(legacy_sale), "75.00 ج.م")

            # =========================================================================
            # REQUIREMENT 4: Product Returns and Inventory Movements
            # =========================================================================
            fin_before_ret = self.report_srv.get_financial_summary("2000-01-01", "2099-12-31")
            sale_lines = self.sales_repo.get_invoice_returnable_lines(inv_r14_id)
            self.assertEqual(len(sale_lines), 1)
            line_id = sale_lines[0]["id"]
            self.assertAlmostEqual(float(sale_lines[0]["remaining_returnable_quantity"]), 8.0)

            # 1. Return 4 sellable units -> should restore 3 units to 2027-09-01 (becomes 10) and 1 unit to 2027-03-01 (becomes 1)
            ret1_id, ret1_num = self.sales_repo.create_sales_return({
                "invoice_id": inv_r14_id,
                "invoice_line_id": line_id,
                "product_id": r14_prod_id,
                "quantity": 4.0,
                "reason": "فائض عن حاجة العميل",
                "notes": "عبوات سليمة ومغلقة",
                "refund_method": "CASH",
                "is_damaged": False,
            })
            created_ret_ids.append(ret1_id)
            self.assertTrue(ret1_num.startswith("RET-"))

            # Verify available stock increased from 7.0 to 11.0 (7 + 4)
            self.assertAlmostEqual(float(self.prod_repo.get_product_by_id(r14_prod_id)["available_quantity"]), 11.0)
            batches_after_ret1 = {
                b["expiry_date"]: float(b["quantity_remaining"])
                for b in self.batch_repo.get_batches_for_product(r14_prod_id, only_available=False)
            }
            self.assertAlmostEqual(batches_after_ret1["2027-09-01"], 10.0)
            self.assertAlmostEqual(batches_after_ret1["2027-03-01"], 1.0)

            # Verify SALE_RETURN movement exists in stock_movements
            movs = self.mov_repo.get_movements(product_id=r14_prod_id, limit=20)
            sale_ret_movs = [m for m in movs if m["movement_type"] == "SALE_RETURN" and m["reference_id"] == ret1_id]
            self.assertGreaterEqual(len(sale_ret_movs), 1)
            self.assertAlmostEqual(sum(float(m["quantity"]) for m in sale_ret_movs), 4.0)

            # Verify financial report reflects the return (4 units out of 8 = 50% of 1120.0 net invoice = 560.0 return amount)
            fin_after_ret1 = self.report_srv.get_financial_summary("2000-01-01", "2099-12-31")
            self.assertAlmostEqual(fin_after_ret1["total_returns"] - fin_before_ret["total_returns"], 560.0, places=2)
            self.assertAlmostEqual(fin_before_ret["net_sales"] - fin_after_ret1["net_sales"], 560.0, places=2)

            # 2. Return 1 damaged unit -> recorded as SALE_RETURN_DAMAGED, does NOT increase sellable stock
            ret2_id, _ = self.sales_repo.create_sales_return({
                "invoice_id": inv_r14_id,
                "invoice_line_id": line_id,
                "product_id": r14_prod_id,
                "quantity": 1.0,
                "reason": "عبوة تالفة أثناء النقل",
                "refund_method": "CASH",
                "is_damaged": True,
            })
            created_ret_ids.append(ret2_id)
            self.assertAlmostEqual(float(self.prod_repo.get_product_by_id(r14_prod_id)["available_quantity"]), 11.0, "Damaged return must not inflate sellable stock!")

            # 3. Remaining returnable quantity is now 8 - 4 - 1 = 3.0. Attempting to return 4.0 must fail!
            with self.assertRaises(ValueError):
                self.sales_repo.create_sales_return({
                    "invoice_id": inv_r14_id,
                    "invoice_line_id": line_id,
                    "product_id": r14_prod_id,
                    "quantity": 4.0,
                    "reason": "تجاوز الكمية المباعة",
                })

            # Verify original invoice historical quantities and totals remain intact
            orig_inv = self.sales_repo.get_sale_by_id(inv_r14_id)
            self.assertAlmostEqual(float(orig_inv["total"]), 1120.0)
            self.assertAlmostEqual(float(orig_inv["lines"][0]["quantity"]), 8.0)
            self.assertAlmostEqual(float(orig_inv["lines"][0]["returned_quantity"]), 5.0)
            self.assertAlmostEqual(float(orig_inv["lines"][0]["remaining_returnable_quantity"]), 3.0)

        finally:
            win.close()
            with self.db.connection() as conn:
                for rid in created_ret_ids:
                    conn.execute("DELETE FROM stock_movements WHERE reference_type = 'SALES_RETURN' AND reference_id = ?", (rid,))
                    conn.execute("DELETE FROM sales_returns WHERE id = ?", (rid,))
                for iid in created_inv_ids:
                    conn.execute("DELETE FROM sales_batch_allocations WHERE invoice_id = ?", (iid,))
                    conn.execute("DELETE FROM stock_movements WHERE reference_type = 'SALES_INVOICE' AND reference_id = ?", (iid,))
                    conn.execute("DELETE FROM sales_invoice_lines WHERE invoice_id = ?", (iid,))
                    conn.execute("DELETE FROM sales_invoices WHERE id = ?", (iid,))
                for pur_id in created_pur_ids:
                    conn.execute("DELETE FROM purchase_invoice_lines WHERE purchase_id = ?", (pur_id,))
                    conn.execute("DELETE FROM purchase_invoices WHERE id = ?", (pur_id,))
                for pid in created_prod_ids:
                    conn.execute("DELETE FROM sales_returns WHERE product_id = ?", (pid,))
                    conn.execute("DELETE FROM sales_batch_allocations WHERE product_id = ?", (pid,))
                    conn.execute("DELETE FROM sales_invoice_lines WHERE product_id = ?", (pid,))
                    conn.execute("DELETE FROM purchase_invoice_lines WHERE product_id = ?", (pid,))
                    conn.execute("DELETE FROM stock_movements WHERE product_id = ?", (pid,))
                    conn.execute("DELETE FROM batches WHERE product_id = ?", (pid,))
                    conn.execute("DELETE FROM products WHERE id = ?", (pid,))
                for uid in created_unit_ids:
                    conn.execute("DELETE FROM units WHERE id = ?", (uid,))


if __name__ == "__main__":
    unittest.main(verbosity=2)



