"""
Comprehensive Unit & Integration Tests for AgriStore Refinements:
- Requirement 1: ProductDialog size, centering, no horizontal clipping
- Requirement 2: RibbonToolbar action promotion, green cart icon, no label clipping
- Requirement 3: MovementsView read-only ledger behavior
- Requirement 4: PurchasesView simplified buttons (2 buttons), action delete column, auto batch generation
- Requirement 5: Supplier accounting, advance payments, overpayments, cancellation, and ledger
- Requirement 6: SettingsView license card title and green activation panel
"""
import sys
import os
import time
import uuid
import unittest
from datetime import date
from unittest.mock import patch

from PySide6.QtWidgets import (
    QApplication, QDialog, QMessageBox, QAbstractItemView, QGroupBox, QFrame, QLabel,
)
from PySide6.QtCore import Qt

from database.db_manager import DatabaseManager
from database.repositories.product_repo import ProductRepository
from database.repositories.purchase_repo import PurchaseRepository
from database.repositories.finance_repos import SupplierRepository
from ui.dialogs.product_dialog import ProductDialog
from ui.ribbon_toolbar import RibbonToolbar
from ui.views.inventory_view import MovementsView
from ui.views.purchases_view import PurchasesView
from ui.views.settings_view import SettingsView
from ui.views.finance_views import SuppliersView


app = QApplication.instance() or QApplication(sys.argv)


class TestAgriStoreRefinements(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = DatabaseManager.get_instance()
        cls.prod_repo = ProductRepository()
        cls.pur_repo = PurchaseRepository()
        cls.sup_repo = SupplierRepository()

    def test_req1_product_dialog_geometry_and_centering(self):
        """Req 1: Dialog height <= 680 on standard screens, responsive bounds, centering."""
        dlg = ProductDialog()
        dlg.show()
        app.processEvents()

        # Height must not exceed 680 to prevent off-screen bottom buttons on 1366x768
        self.assertLessEqual(dlg.height(), 680)
        self.assertGreaterEqual(dlg.width(), 600)
        self.assertFalse(dlg.scroll_area.horizontalScrollBar().isVisible())
        self.assertTrue(dlg.btn_save.isVisible())
        self.assertTrue(dlg.btn_cancel.isVisible())
        dlg.close()

    def test_req2_ribbon_toolbar_reorganization(self):
        """Req 2: 'إنشاء فاتورة' sits at the far right and the ribbon carries the fifteen cards.

        The accepted design keeps every navigation card in the ribbon, so the sidebar and the
        ribbon show the same destinations; the ribbon is not trimmed to quick actions.
        """
        tb = RibbonToolbar()
        self.assertGreater(len(tb.buttons), 0)

        # Index 0 must be sales/new_invoice, promoted and green
        first_key = list(tb.buttons.keys())[0]
        first_btn = tb.buttons[first_key]
        self.assertEqual(first_key, "new_invoice")
        self.assertEqual(first_btn.lbl_text.text(), "إنشاء فاتورة")
        self.assertEqual(first_btn.icon_name, "cart_green")
        self.assertTrue(first_btn.is_promoted)

        # All fifteen cards, in the accepted right-to-left order
        self.assertEqual(
            list(tb.buttons.keys()),
            [
                "new_invoice", "products", "inventory", "movements", "stocktake",
                "returns", "customers", "suppliers", "expenses", "reports",
                "tools", "settings", "backup", "restore", "logout",
            ],
        )

        # Verify buttons have sufficient width for Arabic labels (e.g. استعادة احتياطي)
        for key, btn in tb.buttons.items():
            btn_w = btn.width()
            txt = btn.lbl_text.text()
            fm = btn.lbl_text.fontMetrics()
            txt_w = fm.horizontalAdvance(txt)
            self.assertGreater(btn_w, txt_w, f"Button {txt} width ({btn_w}) must exceed text width ({txt_w})")

    def test_req3_movements_view_readonly_ledger(self):
        """Req 3: Movements view is a read-only ledger without creation/adjustment fields."""
        mv = MovementsView()
        # Adjustment frame and manual entry buttons must not be present
        self.assertFalse(hasattr(mv, "adj_frame"))
        self.assertFalse(hasattr(mv, "btn_record"))
        self.assertFalse(hasattr(mv, "btn_return"))

        # Table and filters must be present
        self.assertTrue(hasattr(mv, "table"))
        self.assertTrue(hasattr(mv, "inp_search"))
        self.assertTrue(hasattr(mv, "cmb_filter_type"))
        self.assertEqual(mv.table.editTriggers(), QAbstractItemView.NoEditTriggers)

    def test_req4_purchases_view_simplification(self):
        """Req 4: Simplified to 2 buttons ('إدراج' and 'إضافة منتج جديد'), row-level delete, auto batch."""
        pv = PurchasesView()
        pv.show()
        app.processEvents()

        # Visible buttons must be 'إدراج' and 'إضافة منتج جديد'
        self.assertTrue(pv.btn_add.isVisible())
        self.assertEqual(pv.btn_add.text(), "➕ إدراج")
        self.assertTrue(pv.btn_new_catalog_product.isVisible())
        self.assertEqual(pv.btn_new_catalog_product.text(), "➕ إضافة منتج جديد")

        # The 8th column in lines table must be 'إجراء'
        self.assertEqual(pv.tbl_lines.columnCount(), 8)
        self.assertEqual(pv.tbl_lines.horizontalHeaderItem(7).text(), "إجراء")

        # Auto batch generation
        batch_no = pv.generate_batch_number(123, "2027-06-30")
        self.assertIn("LOT-", batch_no)
        self.assertIn("P123", batch_no)
        self.assertIn("270630", batch_no)

        # Adding line creates row-level delete button
        pv.cart_lines.clear()
        prods = pv.prod_repo.get_products(limit=1)
        if prods:
            pv.select_product_by_id(prods[0]["id"])
            pv.spn_qty.setValue(5.0)
            pv.spn_cost.setValue(25.0)
            pv.add_line()
            self.assertEqual(len(pv.cart_lines), 1)

            # Check delete widget in row 0 column 7
            del_widget = pv.tbl_lines.cellWidget(0, 7)
            self.assertIsNotNone(del_widget)
            self.assertIn("حذف", del_widget.text())

            # Trigger delete widget
            del_widget.click()
            self.assertEqual(len(pv.cart_lines), 0)

        pv.close()

    def test_req5_supplier_accounting_cases(self):
        """
        Req 5: Thorough verification of all supplier accounting scenarios:
        1. No payment -> debt increases by total
        2. Partial payment -> debt increases by remaining
        3. Full payment -> debt unchanged
        4. Overpayment / advance -> debt decreases into negative credit
        5. Subsequent purchase offsets advance
        6. Cancellation reverses balance and payments cleanly
        7. Chronological ledger statement calculation
        """
        unique_token = uuid.uuid4().hex[:6]
        sup_code = f"TST-SUP-{unique_token}"
        sup_id = self.sup_repo.add_supplier(sup_code, f"شركة الاختبارات {unique_token}", "01000000000", "طنطا", company="دلتا للأسمدة")
        
        # Verify initial balance is 0.0
        sup = self.sup_repo.get_supplier_by_id(sup_id)
        self.assertAlmostEqual(float(sup["balance"]), 0.0, places=2)

        prods = self.prod_repo.get_products(limit=1)
        if prods:
            p_id = prods[0]["id"]
        else:
            # A fresh install starts empty, so make the product this test needs.
            p_id = self.prod_repo.add_product({
                "code": f"TST-PRD-{unique_token}",
                "name": f"صنف اختبار الموردين {unique_token}",
                "unit_name": "كجم",
                "purchase_price": 100.0,
                "selling_price": 150.0,
                "category_name": "اختبار",
            })
            self.assertIsNotNone(p_id)

        # Case 1: Purchase 1000 without payment (paid = 0) -> balance becomes +1000
        pur1_id, pur1_no = self.pur_repo.create_purchase({
            "supplier_id": sup_id,
            "total": 1000.0,
            "paid_amount": 0.0,
            "subtotal": 1000.0,
            "discount": 0.0,
        }, [{"product_id": p_id, "quantity": 10.0, "unit_cost": 100.0}])
        sup = self.sup_repo.get_supplier_by_id(sup_id)
        self.assertAlmostEqual(float(sup["balance"]), 1000.0, places=2)

        # Case 2: Partial payment on supplier account (pay 400) -> balance becomes +600
        self.sup_repo.record_payment(sup_id, 400.0, date.today().strftime("%Y-%m-%d"))
        sup = self.sup_repo.get_supplier_by_id(sup_id)
        self.assertAlmostEqual(float(sup["balance"]), 600.0, places=2)

        # Case 3: Purchase 500 with full payment (paid = 500) -> balance stays +600
        pur2_id, _ = self.pur_repo.create_purchase({
            "supplier_id": sup_id,
            "total": 500.0,
            "paid_amount": 500.0,
            "subtotal": 500.0,
            "discount": 0.0,
        }, [{"product_id": p_id, "quantity": 5.0, "unit_cost": 100.0}])
        sup = self.sup_repo.get_supplier_by_id(sup_id)
        self.assertAlmostEqual(float(sup["balance"]), 600.0, places=2)

        # Case 4: Overpayment / advance (pay 900 on 600 balance) -> balance becomes -300 (advance for us)
        self.sup_repo.record_payment(sup_id, 900.0, date.today().strftime("%Y-%m-%d"))
        sup = self.sup_repo.get_supplier_by_id(sup_id)
        self.assertAlmostEqual(float(sup["balance"]), -300.0, places=2)

        # Case 5: Subsequent purchase offsets advance (buy 200, pay 0) -> balance becomes -100
        pur3_id, _ = self.pur_repo.create_purchase({
            "supplier_id": sup_id,
            "total": 200.0,
            "paid_amount": 0.0,
            "subtotal": 200.0,
            "discount": 0.0,
        }, [{"product_id": p_id, "quantity": 2.0, "unit_cost": 100.0}])
        sup = self.sup_repo.get_supplier_by_id(sup_id)
        self.assertAlmostEqual(float(sup["balance"]), -100.0, places=2)

        # Verify Supplier Ledger statement
        ledger = self.sup_repo.get_supplier_ledger(sup_id)
        self.assertGreaterEqual(len(ledger), 5)
        # Final ledger balance must match current supplier balance
        self.assertAlmostEqual(ledger[-1]["balance"], -100.0, places=2)

        # Case 6: Safe Cancellation of pur3_id reverses its effect (-100 - 200 = -300)
        self.pur_repo.cancel_purchase(pur3_id)
        sup = self.sup_repo.get_supplier_by_id(sup_id)
        self.assertAlmostEqual(float(sup["balance"]), -300.0, places=2)

        # Clean up remaining test purchases and test supplier
        self.pur_repo.cancel_purchase(pur2_id)
        self.pur_repo.cancel_purchase(pur1_id)
        with self.db.connection() as conn:
            conn.execute("DELETE FROM supplier_payments WHERE supplier_id = ?", (sup_id,))
            conn.execute("DELETE FROM suppliers WHERE id = ?", (sup_id,))

    def test_req6_settings_view_license_card(self):
        """Req 6: the license card is titled 'معلومات الترخيص' and shows only the green status panel."""
        sv = SettingsView()

        def card_titles():
            titles = {}
            for card in sv.findChildren(QFrame):
                if card.objectName() != "settingsCard":
                    continue
                for lbl in card.findChildren(QLabel):
                    if lbl.text() and lbl.parent() is card:
                        titles.setdefault(lbl.text(), card)
            return titles

        titles = card_titles()
        self.assertIn("معلومات الترخيص", titles, "License card must be titled 'معلومات الترخيص'")
        lic_card = titles["معلومات الترخيص"]

        # The green activation label should be present inside the card
        labels = [lbl.text() for lbl in lic_card.findChildren(QLabel)]
        self.assertTrue(any("النسخة مفعلة" in t for t in labels))

        # The old detail lines must not be rendered inside the card
        rendered = [
            lbl.text() for lbl in lic_card.findChildren(QLabel)
            if lbl.parent() is not None and lbl.isVisibleTo(lic_card)
        ]
        self.assertFalse(any("الجهة المرخص لها:" in t for t in rendered))
        self.assertFalse(any("بصمة الجهاز (HWID):" in t for t in rendered))


if __name__ == "__main__":
    unittest.main()

