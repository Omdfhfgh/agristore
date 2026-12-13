from __future__ import annotations
import os
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide2.QtWidgets import QApplication, QMessageBox
from PySide2.QtCore import Qt, QModelIndex
from PySide2.QtGui import QTextDocument
from PySide2.QtPrintSupport import QPrinter

app = QApplication.instance()
if app is None:
    app = QApplication(sys.argv)

from ui.dialogs.statement_dialogs import CustomerStatementDialog, SupplierStatementDialog
from ui.dialogs.invoice_viewer_dialog import InvoiceViewerDialog
from services.invoice_render_service import InvoiceRenderService


class TestCustomerAndSupplierActions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.stdout.reconfigure(encoding="utf-8")

    def test_customer_no_selection_warning(self):
        """Action 1 & 2 edge case: Warning shown when no invoice is selected"""
        dlg = CustomerStatementDialog(customer_id=1)
        dlg.tbl_invoices.setCurrentCell(-1, -1)

        with patch.object(QMessageBox, "warning") as mock_warn:
            dlg.on_view_selected_invoice()
            mock_warn.assert_called_once()
            args, _ = mock_warn.call_args
            self.assertIn("يرجى تحديد", args[2])

    def test_customer_view_selected_invoice(self):
        """Action 2: Selecting an invoice and clicking 'عرض الفاتورة المحددة' opens exact invoice"""
        dlg = CustomerStatementDialog(customer_id=1)
        self.assertGreater(dlg.tbl_invoices.rowCount(), 0, "Customer 1 should have invoices in db")

        dlg.tbl_invoices.setCurrentCell(0, 0)
        expected_id = dlg.tbl_invoices.item(0, 0).data(Qt.UserRole)
        self.assertIsNotNone(expected_id)

        with patch.object(InvoiceViewerDialog, "exec_") as mock_exec:
            dlg.on_view_selected_invoice()
            mock_exec.assert_called_once()

    def test_customer_double_click_invoice(self):
        """Action 1: Double-clicking an invoice row opens the original saved invoice"""
        dlg = CustomerStatementDialog(customer_id=1)
        self.assertGreater(dlg.tbl_invoices.rowCount(), 0)

        item = dlg.tbl_invoices.item(0, 0)
        idx = dlg.tbl_invoices.model().index(0, 0)

        with patch.object(InvoiceViewerDialog, "exec_") as mock_exec:
            # Simulate doubleClicked signal firing with QModelIndex
            dlg.on_view_selected_invoice(idx)
            mock_exec.assert_called_once()

    def test_customer_print_statement(self):
        """Action 3: Customer 'طباعة كشف الحساب' generates statement and opens preview"""
        dlg = CustomerStatementDialog(customer_id=1)
        # Load all transactions to ensure entries exist
        dlg.on_show_all_ledger()
        self.assertGreater(dlg.tbl_ledger.rowCount(), 0, "Customer 1 should have ledger entries")

        with patch.object(InvoiceViewerDialog, "exec_") as mock_exec:
            dlg.on_print_statement()
            mock_exec.assert_called_once()

    def test_supplier_no_selection_warning(self):
        """Action 4 & 5 edge case: Warning shown when no purchase invoice is selected"""
        dlg = SupplierStatementDialog(supplier_id=1)
        dlg.tbl_purchases.setCurrentCell(-1, -1)

        with patch.object(QMessageBox, "warning") as mock_warn:
            dlg.on_view_selected_purchase()
            mock_warn.assert_called_once()
            args, _ = mock_warn.call_args
            self.assertIn("يرجى تحديد", args[2])

    def test_supplier_view_selected_purchase(self):
        """Action 5: Selecting a purchase and clicking 'عرض الفاتورة المحددة' opens exact purchase"""
        dlg = SupplierStatementDialog(supplier_id=1)
        self.assertGreater(dlg.tbl_purchases.rowCount(), 0, "Supplier 1 should have purchases in db")

        dlg.tbl_purchases.setCurrentCell(0, 0)
        expected_id = dlg.tbl_purchases.item(0, 0).data(Qt.UserRole)
        self.assertIsNotNone(expected_id)

        with patch.object(InvoiceViewerDialog, "exec_") as mock_exec:
            dlg.on_view_selected_purchase()
            mock_exec.assert_called_once()

    def test_supplier_double_click_purchase(self):
        """Action 4: Double-clicking a purchase row opens the saved purchase invoice"""
        dlg = SupplierStatementDialog(supplier_id=1)
        self.assertGreater(dlg.tbl_purchases.rowCount(), 0)

        idx = dlg.tbl_purchases.model().index(0, 0)

        with patch.object(InvoiceViewerDialog, "exec_") as mock_exec:
            dlg.on_view_selected_purchase(idx)
            mock_exec.assert_called_once()

    def test_supplier_print_statement(self):
        """Action 6: Supplier 'طباعة كشف الحساب' generates statement and opens preview"""
        dlg = SupplierStatementDialog(supplier_id=1)
        dlg.on_show_all_ledger()
        self.assertGreater(dlg.tbl_ledger.rowCount(), 0, "Supplier 1 should have ledger entries")

        with patch.object(InvoiceViewerDialog, "exec_") as mock_exec:
            dlg.on_print_statement()
            mock_exec.assert_called_once()

    def test_pdf_export_functionality(self):
        """Verify that InvoiceViewerDialog PDF export creates actual readable PDF file on disk"""
        render_svc = InvoiceRenderService()
        sample_html = render_svc.render_account_statement(
            title="كشف حساب تجريبي",
            party_name="عميل تجريبي",
            party_code="CUST-001",
            party_phone="01000000000",
            date_range="من 2026-01-01 إلى 2026-10-16",
            ledger_entries=[
                {"date": "2026-01-10", "reference": "INV-001", "type_display": "فاتورة مبيعات", "notes": "تجربة", "debit": 500.0, "credit": 0.0, "balance": 500.0}
            ],
            current_balance=500.0,
            is_customer=True
        )

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            viewer = InvoiceViewerDialog(
                html_content=sample_html,
                title="كشف حساب تجريبي"
            )
            # Patch QFileDialog to return our temp file
            with patch("PySide2.QtWidgets.QFileDialog.getSaveFileName", return_value=(tmp_path, "PDF Files (*.pdf)")):
                with patch.object(QMessageBox, "information"):
                    viewer.export_pdf()

            self.assertTrue(os.path.exists(tmp_path))
            self.assertGreater(os.path.getsize(tmp_path), 500, "Generated PDF must contain data")
            with open(tmp_path, "rb") as f:
                header = f.read(5)
                self.assertEqual(header, b"%PDF-", "Generated file must be a valid PDF document")
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass


if __name__ == "__main__":
    unittest.main()
