"""
Dedicated Modern Invoice Viewer & Print Dialog for AgriStore (المخزن)
Provides:
- High-fidelity HTML5 Arabic RTL invoice preview
- Direct A4 printing via QPrintDialog
- Vector PDF export with selectable Arabic/English text
- Safe historical viewing without database mutations
"""
import os
import re
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QPushButton,
    QFileDialog, QMessageBox, QTextBrowser, QWidget
)
from PySide6.QtCore import Qt, QMarginsF, Signal
from PySide6.QtGui import QTextDocument, QPageSize, QPageLayout
from PySide6.QtPrintSupport import QPrinter, QPrintDialog

try:
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        WEBENGINE_AVAILABLE = False
    else:
        from PySide6.QtWebEngineWidgets import QWebEngineView
        WEBENGINE_AVAILABLE = True
except Exception:
    WEBENGINE_AVAILABLE = False

from services.invoice_render_service import InvoiceRenderService


class InvoiceViewerDialog(QDialog):
    return_requested = Signal(dict)

    def __init__(
        self,
        invoice_data: dict = None,
        is_purchase: bool = False,
        parent=None,
        html_content: str = None,
        title: str = None,
        default_filename: str = None,
        **kwargs
    ):
        if isinstance(invoice_data, QWidget) and parent is None:
            parent = invoice_data
            invoice_data = None

        super().__init__(parent)
        self.invoice_data = invoice_data or {}
        self.is_purchase = is_purchase
        self.custom_html = html_content
        self.custom_title = title
        self.default_filename = default_filename
        self.render_service = InvoiceRenderService()

        inv_num = self.invoice_data.get("invoice_number") or ""
        if self.custom_title:
            win_title = self.custom_title
        elif is_purchase:
            win_title = f"عرض فاتورة مشتريات رقم: {inv_num}"
        elif inv_num:
            win_title = f"عرض فاتورة مبيعات رقم: {inv_num}"
        else:
            win_title = "معاينة المستند"

        self.setWindowTitle(win_title)
        self.setLayoutDirection(Qt.RightToLeft)
        self.setModal(True)
        self.setMinimumSize(820, 620)
        self.resize(920, 720)

        self._build_ui()
        self.load_invoice()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # Top Bar
        top_bar = QFrame(self)
        top_bar.setStyleSheet("QFrame { background-color: #1685E5; border-radius: 4px; padding: 6px; }")
        t_lay = QHBoxLayout(top_bar)
        t_lay.setContentsMargins(8, 4, 8, 4)

        inv_num = self.invoice_data.get("invoice_number") or "-"
        inv_date = self.invoice_data.get("date") or "-"
        party_name = self.invoice_data.get("supplier_name") if self.is_purchase else (
            self.invoice_data.get("display_customer_name") or self.invoice_data.get("customer_name") or "عميل نقدي"
        )
        party_label = "المورد" if self.is_purchase else "العميل"

        if self.custom_title:
            banner_text = f"🧾 {self.custom_title}"
        elif self.invoice_data.get("invoice_number"):
            banner_text = f"🧾 معاينة الفاتورة: {inv_num} | {inv_date} | {party_label}: {party_name}"
        else:
            banner_text = "🧾 معاينة المستند"

        self.lbl_title = QLabel(banner_text)
        self.lbl_title.setStyleSheet("color: #ffffff; font-weight: bold; font-size: 10.5pt; border: none;")
        t_lay.addWidget(self.lbl_title)
        t_lay.addStretch(1)
        layout.addWidget(top_bar)

        # Center Preview Area (WebEngine if available, else QTextBrowser)
        self.web_view = None
        self.text_browser = None

        if WEBENGINE_AVAILABLE:
            try:
                self.web_view = QWebEngineView(self)
                layout.addWidget(self.web_view, 1)
            except Exception:
                self.web_view = None

        if self.web_view is None:
            self.text_browser = QTextBrowser(self)
            self.text_browser.setOpenExternalLinks(False)
            self.text_browser.setStyleSheet("background-color: #ffffff; border: 1px solid #cbd5e1; border-radius: 4px;")
            layout.addWidget(self.text_browser, 1)

        # Footer Actions
        footer = QFrame(self)
        footer.setStyleSheet("QFrame { background-color: #f1f5f9; border-top: 1px solid #cbd5e1; border-radius: 4px; }")
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(10, 6, 10, 6)
        f_lay.setSpacing(10)

        # Return button: only for actual sales invoices with an ID (not purchases, and not account statements)
        is_statement = ("كشف" in (self.custom_title or "")) or (not self.invoice_data.get("id"))
        if (not self.is_purchase) and (not is_statement) and bool(self.invoice_data.get("id")):
            self.btn_return = QPushButton("↩️ تسجيل مرتجع من الفاتورة")
            self.btn_return.setCursor(Qt.PointingHandCursor)
            self.btn_return.setFixedHeight(34)
            self.btn_return.setStyleSheet(
                "background-color: #d97706; color: #ffffff; font-weight: bold; padding: 0 14px; border-radius: 4px; border: none;"
            )
            self.btn_return.clicked.connect(self._on_return_clicked)
            f_lay.addWidget(self.btn_return)

        f_lay.addStretch(1)

        # The thermal receipt is offered on every sales invoice, whichever screen
        # opened it (the POS history or a customer's invoice list), and it prints
        # through the one ReceiptPrintService path the history screen already uses.
        self.btn_receipt = None
        if (not self.is_purchase) and (not is_statement) and bool(self.invoice_data.get("id")):
            self.btn_receipt = QPushButton("🧾 إيصال حراري")
            self.btn_receipt.setCursor(Qt.PointingHandCursor)
            self.btn_receipt.setFixedHeight(34)
            self.btn_receipt.setMinimumWidth(130)
            self.btn_receipt.setStyleSheet(
                "background-color: #0f766e; color: #ffffff; font-weight: bold; font-size: 9.5pt; padding: 0 14px; border-radius: 4px; border: none;"
            )
            self.btn_receipt.clicked.connect(self.open_receipt_preview)
            f_lay.addWidget(self.btn_receipt)

        print_label = "🖨️ طباعة كشف الحساب (A4)" if is_statement else "🖨️ طباعة الفاتورة (A4)"
        self.btn_print = QPushButton(print_label)
        self.btn_print.setCursor(Qt.PointingHandCursor)
        self.btn_print.setFixedHeight(34)
        self.btn_print.setMinimumWidth(160)
        self.btn_print.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-weight: bold; font-size: 9.5pt; padding: 0 16px; border-radius: 4px; border: none;"
        )
        self.btn_print.clicked.connect(self.print_invoice)
        f_lay.addWidget(self.btn_print)

        self.btn_pdf = QPushButton("📄 تصدير ملف PDF")
        self.btn_pdf.setCursor(Qt.PointingHandCursor)
        self.btn_pdf.setFixedHeight(34)
        self.btn_pdf.setMinimumWidth(130)
        self.btn_pdf.setStyleSheet(
            "background-color: #0f766e; color: #ffffff; font-weight: bold; font-size: 9.5pt; padding: 0 14px; border-radius: 4px; border: none;"
        )
        self.btn_pdf.clicked.connect(self.export_pdf)
        f_lay.addWidget(self.btn_pdf)

        self.btn_close = QPushButton("إغلاق")
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setFixedHeight(34)
        self.btn_close.setMinimumWidth(90)
        self.btn_close.setStyleSheet(
            "background-color: #E94B5A; color: #ffffff; font-weight: bold; padding: 0 14px; border-radius: 4px; border: none;"
        )
        self.btn_close.clicked.connect(self.accept)
        f_lay.addWidget(self.btn_close)

        layout.addWidget(footer)

    def load_invoice(self):
        if self.custom_html:
            self.rendered_html = self.custom_html
        elif self.is_purchase:
            self.rendered_html = self.render_service.render_purchase_invoice(self.invoice_data)
        else:
            self.rendered_html = self.render_service.render_sales_invoice(self.invoice_data)

        if self.web_view:
            self.web_view.setHtml(self.rendered_html)
        elif self.text_browser:
            self.text_browser.setHtml(self.rendered_html)

    def _create_printer(self) -> QPrinter:
        printer = QPrinter(QPrinter.HighResolution)
        layout = QPageLayout(
            QPageSize(QPageSize.A4),
            QPageLayout.Portrait,
            QMarginsF(12, 12, 12, 12),
            QPageLayout.Millimeter,
        )
        printer.setPageLayout(layout)
        return printer

    def open_receipt_preview(self):
        """Thermal receipt (58 mm / 80 mm) preview and print for this invoice."""
        try:
            from ui.dialogs.receipt_preview_dialog import ReceiptPreviewDialog
            dlg = ReceiptPreviewDialog(self.invoice_data, parent=self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذر فتح معاينة الإيصال الحراري:\n{str(e)}")

    def print_invoice(self):
        try:
            printer = self._create_printer()
            dlg = QPrintDialog(printer, self)
            title = "طباعة كشف الحساب" if ("كشف" in (self.custom_title or "")) else "طباعة الفاتورة"
            dlg.setWindowTitle(title)
            if dlg.exec() == QPrintDialog.Accepted:
                self.render_service.render_to_printer(self.rendered_html, printer)
                QMessageBox.information(self, "تمت الطباعة", "تم إرسال المستند إلى الطابعة بنجاح.")
        except Exception as e:
            QMessageBox.critical(self, "خطأ في الطباعة", f"تعذر إتمام عملية الطباعة:\n{str(e)}")

    def export_pdf(self):
        if self.default_filename:
            raw_name = self.default_filename
        else:
            inv_no = self.invoice_data.get("invoice_number")
            if not inv_no:
                inv_no = self.custom_title or "مستند"
            raw_name = f"{inv_no}.pdf"

        clean_name = re.sub(r'[\\/*?:"<>|]', "_", str(raw_name)).strip()
        if not clean_name.lower().endswith(".pdf"):
            clean_name += ".pdf"

        dialog_title = "حفظ كشف الحساب بصيغة PDF" if ("كشف" in (self.custom_title or "")) else "حفظ الفاتورة بصيغة PDF"
        filepath, _ = QFileDialog.getSaveFileName(
            self, dialog_title, clean_name, "PDF Files (*.pdf)"
        )
        if not filepath:
            return

        try:
            success = self.render_service.export_pdf_file(self.rendered_html, filepath)
            if success and os.path.exists(filepath) and os.path.getsize(filepath) > 0:
                QMessageBox.information(self, "تم التصدير", f"تم حفظ الملف بصيغة PDF بنجاح:\n{filepath}")
            else:
                QMessageBox.warning(self, "تنبيه", "تعذر التحقق من إنشاء ملف PDF بشكل صحيح.")
        except Exception as e:
            QMessageBox.critical(self, "خطأ في التصدير", f"تعذر إنشاء ملف PDF:\n{str(e)}")

    def _on_return_clicked(self):
        self.return_requested.emit(self.invoice_data)
        from ui.views.pos_view import SalesReturnDialog
        dlg = SalesReturnDialog(parent=self, preselect_invoice_id=self.invoice_data.get("id"))
        if dlg.exec() == QDialog.Accepted:
            from database.repositories.sales_repo import SalesRepository
            refreshed = SalesRepository().get_sale_by_id(self.invoice_data["id"])
            if refreshed:
                self.invoice_data = refreshed
                self.load_invoice()
