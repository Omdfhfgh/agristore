"""
Sales & Point of Sale View (إنشاء فاتورة وسجل المبيعات والمرتجعات)
Implements:
- Multi-product single invoice creation with FEFO non-expired batch stock deduction
- Requirement 4: Product Returns workflow (SalesReturnDialog) with stock & movement ledger updates
- Requirement 5: Alphabetical product sorting (Arabic first, then English)
- Requirement 6: Double-clicking a saved invoice opens SalesInvoiceViewDialog with original historical values,
  print preview, and A4 RTL printing ('طباعة الفاتورة')
- Requirement 13: Percentage-based invoice discount ('الخصم (%)', 0-100%) with live monetary calculation
  and full backward compatibility for historical fixed-amount discounts
"""
from datetime import date, datetime
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame, QLabel, QPushButton,
    QLineEdit, QComboBox, QDoubleSpinBox, QDateEdit, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QMessageBox,
    QStackedWidget, QDialog, QGroupBox, QTextBrowser, QSplitter, QFileDialog,
    QApplication
)
from PySide6.QtCore import Qt, QDate, Signal, QTimer, QMarginsF, QEvent
from PySide6.QtGui import QFont, QColor, QBrush, QTextDocument, QPageSize, QPageLayout
from PySide6.QtPrintSupport import QPrinter, QPrintDialog, QPrintPreviewDialog
from database.repositories.product_repo import ProductRepository
from database.repositories.sales_repo import SalesRepository
from database.repositories.finance_repos import CustomerRepository
from database.db_manager import DatabaseManager
from ui.dialogs.contact_dialogs import CustomerDialog
from utils.arabic_search import matches_arabic_query, sort_products_alphabetically
from utils.icon_loader import format_currency, format_number
from utils.table_utils import configure_table_columns
from utils.date_format import fmt_date
from utils.icon_loader import format_cell_money

try:
    import os
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        WEBENGINE_AVAILABLE = False
    else:
        from PySide6.QtWebEngineWidgets import QWebEngineView
        WEBENGINE_AVAILABLE = True
except Exception:
    WEBENGINE_AVAILABLE = False


def describe_return_settlement(settlements) -> str:
    """Human-readable summary of the money side of a recorded return."""
    lines = []
    for s in settlements or []:
        parts = [
            f"قيمة الفاتورة بعد المرتجع: {float(s.get('new_total') or 0.0):,.2f} ج.م",
            f"المدفوع بعد المرتجع: {float(s.get('new_paid') or 0.0):,.2f} ج.م",
            f"المتبقي: {float(s.get('new_remaining') or 0.0):,.2f} ج.م",
        ]
        if float(s.get("cash_refund") or 0.0) > 0.001:
            parts.append(f"رد نقدي للعميل: {float(s['cash_refund']):,.2f} ج.م")
        if float(s.get("credit_added") or 0.0) > 0.001:
            parts.append(f"رصيد للعميل: {float(s['credit_added']):,.2f} ج.م")
        lines.append(" | ".join(parts))
    return "\n".join(lines)


class SalesReturnDialog(QDialog):
    """
    Dedicated Arabic RTL dialog for recording a sales return (Requirement 4 & Requirement 14).
    Supports returning items from a selected sales invoice or by selecting a previously sold product.
    Restores sellable stock to the original batch(es) and logs a SALE_RETURN / SALE_RETURN_DAMAGED movement.
    """

    def __init__(self, parent=None, preselect_invoice_id: int = None, preselect_product_id: int = None):
        super().__init__(parent)
        self.sales_repo = SalesRepository()
        self.prod_repo = ProductRepository()
        self.saved_return_id = None
        self.saved_return_number = None
        self._is_saving = False
        self.current_invoice = {}
        self.settlement = []

        self.setWindowTitle("تسجيل مرتجع مبيعات")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setModal(True)
        screen = self.screen() or QApplication.primaryScreen()
        if screen:
            available = screen.availableGeometry()
            width = min(860, max(640, available.width() - 48))
            height = min(660, max(460, available.height() - 64))
            self.setMinimumSize(min(760, width), min(560, height))
            self.resize(width, height)
        else:
            self.setMinimumSize(760, 560)
            self.resize(820, 620)

        self._build_ui()
        self._load_invoices(preselect_invoice_id)
        if preselect_product_id is not None and preselect_invoice_id is None:
            self._select_product_mode(preselect_product_id)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        hdr = QLabel("↩️ تسجيل مرتجع مبيعات وإعادة الفحص للمخزون")
        hdr.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-size: 10.5pt; font-weight: bold; padding: 7px 12px; border-radius: 4px;"
        )
        layout.addWidget(hdr)

        grp = QGroupBox("بيانات المرتجع والفاتورة الأصلية")
        grid = QGridLayout(grp)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        self.cmb_invoice = QComboBox()
        self.cmb_invoice.currentIndexChanged.connect(self._on_invoice_changed)

        self.cmb_line = QComboBox()
        self.cmb_line.currentIndexChanged.connect(self._on_line_changed)

        self.lbl_eligible_info = QLabel("الكمية المباعة القابلة للاسترجاع: 0")
        self.lbl_eligible_info.setStyleSheet(
            "background-color: #e0f2fe; color: #0369a1; font-weight: bold; padding: 4px 8px; border-radius: 4px;"
        )

        self.spn_qty = QDoubleSpinBox()
        self.spn_qty.setRange(0.1, 100000.0)
        self.spn_qty.setDecimals(2)
        self.spn_qty.setSingleStep(1.0)
        self.spn_qty.setValue(1.0)
        self.spn_qty.valueChanged.connect(self._update_refund_preview)

        self.spn_unit_price = QDoubleSpinBox()
        self.spn_unit_price.setRange(0.0, 1000000.0)
        self.spn_unit_price.setDecimals(2)
        self.spn_unit_price.setSuffix(" ج.م")
        self.spn_unit_price.setReadOnly(True)
        self.spn_unit_price.setStyleSheet("background-color: #f1f5f9; font-weight: bold;")

        self.lbl_refund_total = QLabel("إجمالي قيمة المرتجع: 0.00 ج.م")
        self.lbl_refund_total.setStyleSheet(
            "background-color: #fef3c7; color: #92400e; font-weight: bold; padding: 4px 10px; border-radius: 4px;"
        )

        self.cmb_condition = QComboBox()
        self.cmb_condition.addItem("سليم - يُعاد إلى المخزون الصالح للبيع (+)", "SELLABLE")
        self.cmb_condition.addItem("تالف / غير صالح لإعادة البيع (يسجل تالف دون زيادة المخزون الصالح)", "DAMAGED")

        self.dt_return_date = QDateEdit()
        self.dt_return_date.setCalendarPopup(True)
        self.dt_return_date.setDisplayFormat("dd/MM/yyyy")
        self.dt_return_date.setDate(QDate.currentDate())

        self.inp_reason = QLineEdit()
        self.inp_reason.setPlaceholderText("سبب الاسترجاع (مثال: فائض عن حاجة العميل / استبدال صنف) *")
        self.inp_reason.setText("مرتجع من العميل")

        self.inp_notes = QLineEdit()
        self.inp_notes.setPlaceholderText("ملاحظات إضافية (اختياري)...")

        # Money settlement of any amount the customer paid above the new invoice value
        self.cmb_refund_method = QComboBox()
        self.cmb_refund_method.addItem("رد المبلغ الزائد نقداً للعميل (خارج من الخزنة)", "نقدي")
        self.cmb_refund_method.addItem("ترك المبلغ الزائد رصيداً للعميل (يُخصم من فواتيره القادمة)", "رصيد")
        self.cmb_refund_method.currentIndexChanged.connect(self._update_refund_preview)

        self.lbl_settlement = QLabel("اختر الفاتورة والبند لعرض أثر المرتجع على المدفوع والمتبقي.")
        self.lbl_settlement.setWordWrap(True)
        self.lbl_settlement.setStyleSheet(
            "background-color: #f1f5f9; color: #334155; font-weight: bold; padding: 5px 8px; "
            "border-radius: 4px; border: 1px solid #cbd5e1;"
        )

        grid.addWidget(QLabel("الفاتورة المرجعية:"), 0, 0)
        grid.addWidget(self.cmb_invoice, 0, 1, 1, 3)

        grid.addWidget(QLabel("الصنف / بند الفاتورة *:"), 1, 0)
        grid.addWidget(self.cmb_line, 1, 1, 1, 3)

        grid.addWidget(QLabel("الرصيد القابل للإرجاع:"), 2, 0)
        grid.addWidget(self.lbl_eligible_info, 2, 1)
        grid.addWidget(QLabel("تاريخ المرتجع:"), 2, 2)
        grid.addWidget(self.dt_return_date, 2, 3)

        grid.addWidget(QLabel("الكمية المرتجعة *:"), 3, 0)
        grid.addWidget(self.spn_qty, 3, 1)
        grid.addWidget(QLabel("سعر الوحدة الصافي:"), 3, 2)
        grid.addWidget(self.spn_unit_price, 3, 3)

        grid.addWidget(QLabel("حالة البضاعة المرتجعة *:"), 4, 0)
        grid.addWidget(self.cmb_condition, 4, 1, 1, 2)
        grid.addWidget(self.lbl_refund_total, 4, 3)

        grid.addWidget(QLabel("تسوية المبلغ الزائد:"), 5, 0)
        grid.addWidget(self.cmb_refund_method, 5, 1, 1, 3)

        grid.addWidget(self.lbl_settlement, 6, 0, 1, 4)

        grid.addWidget(QLabel("سبب المرتجع *:"), 7, 0)
        grid.addWidget(self.inp_reason, 7, 1, 1, 3)

        grid.addWidget(QLabel("ملاحظات:"), 8, 0)
        grid.addWidget(self.inp_notes, 8, 1, 1, 3)

        layout.addWidget(grp, 1)

        footer = QFrame(self)
        footer.setStyleSheet("QFrame { background-color: #e6ecf5; border-top: 1px solid #b8c4d4; border-radius: 4px; }")
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(10, 6, 10, 6)
        f_lay.addStretch(1)

        self.btn_save = QPushButton("✔ اعتماد المرتجع وتحديث المخزون")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setMinimumSize(180, 34)
        self.btn_save.setDefault(True)
        self.btn_save.setStyleSheet(
            "background-color: #20B96B; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 4px 14px;"
        )
        self.btn_save.clicked.connect(self._on_save)

        self.btn_cancel = QPushButton("إلغاء")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setMinimumSize(100, 34)
        self.btn_cancel.setStyleSheet(
            "background-color: #E94B5A; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 4px 12px;"
        )
        self.btn_cancel.clicked.connect(self.reject)

        f_lay.addWidget(self.btn_save)
        f_lay.addWidget(self.btn_cancel)
        layout.addWidget(footer)

    def _load_invoices(self, preselect_invoice_id: int = None):
        self.cmb_invoice.blockSignals(True)
        self.cmb_invoice.clear()
        invoices = self.sales_repo.get_sales(limit=200)
        selected_idx = 0
        for idx, inv in enumerate(invoices):
            cust_name = inv.get("display_customer_name") or inv.get("customer_name") or "عميل نقدي"
            self.cmb_invoice.addItem(
                f"{inv['invoice_number']} | {fmt_date(inv['date'])} | {cust_name} (الصافي بعد المرتجعات: {float(inv.get('display_total', inv['total'])):,.2f})",
                inv["id"]
            )
            if preselect_invoice_id is not None and inv["id"] == preselect_invoice_id:
                selected_idx = idx
        if self.cmb_invoice.count() > 0:
            self.cmb_invoice.setCurrentIndex(selected_idx)
        self.cmb_invoice.blockSignals(False)
        self._on_invoice_changed()

    def _select_product_mode(self, product_id: int):
        for i in range(self.cmb_invoice.count()):
            inv_id = self.cmb_invoice.itemData(i)
            lines = self.sales_repo.get_invoice_returnable_lines(inv_id)
            if any(l["product_id"] == product_id and l["remaining_returnable_quantity"] > 0 for l in lines):
                self.cmb_invoice.setCurrentIndex(i)
                for j in range(self.cmb_line.count()):
                    ldata = self.cmb_line.itemData(j)
                    if ldata and ldata["product_id"] == product_id:
                        self.cmb_line.setCurrentIndex(j)
                        break
                break

    def _on_invoice_changed(self):
        inv_id = self.cmb_invoice.currentData()
        self.current_invoice = self.sales_repo.get_sale_by_id(inv_id) if inv_id is not None else {}
        self._refresh_refund_method_state()
        self.cmb_line.blockSignals(True)
        self.cmb_line.clear()
        if inv_id is not None:
            lines = self.sales_repo.get_invoice_returnable_lines(inv_id)
            for l in lines:
                rem = float(l.get("remaining_returnable_quantity") or 0.0)
                sold = float(l.get("quantity") or 0.0)
                ret = float(l.get("returned_quantity") or 0.0)
                self.cmb_line.addItem(
                    f"{l['product_name']} [{l.get('product_code', '')}] | المباع: {sold:g} | المرتجع سابقاً: {ret:g} | المتاح للإرجاع: {rem:g}",
                    l
                )
        self.cmb_line.blockSignals(False)
        self._on_line_changed()

    def _on_line_changed(self):
        line = self.cmb_line.currentData()
        if not line:
            self.lbl_eligible_info.setText("الكمية المباعة القابلة للاسترجاع: 0")
            self.spn_unit_price.setValue(0.0)
            self._update_refund_preview()
            return
        rem = float(line.get("remaining_returnable_quantity") or 0.0)
        eff_price = float(line.get("effective_unit_price") or line.get("unit_price") or 0.0)
        unit_name = line.get("unit_name") or "عبوة"
        self.lbl_eligible_info.setText(f"الكمية القابلة للاسترجاع: {rem:g}")
        self.spn_unit_price.setValue(eff_price)
        if rem > 0:
            self.spn_qty.setValue(min(float(self.spn_qty.value() or 1.0), rem))
        self._update_refund_preview()

    def _refresh_refund_method_state(self):
        """Credit can only be kept for a registered customer; a walk-in invoice refunds in cash."""
        has_customer = bool((self.current_invoice or {}).get("customer_id"))
        try:
            credit_item = self.cmb_refund_method.model().item(1)
            if credit_item is not None:
                credit_item.setEnabled(has_customer)
        except Exception:
            pass
        if not has_customer and self.cmb_refund_method.currentIndex() == 1:
            self.cmb_refund_method.setCurrentIndex(0)

    def _compute_settlement_preview(self) -> dict:
        """
        Money effect of the return being entered: the invoice value after the return, the paid amount
        after the return, the remaining amount, and what happens to any amount the customer already
        paid above the new invoice value (cash refund and/or customer credit).
        """
        inv = self.current_invoice or {}
        line = self.cmb_line.currentData()
        qty = float(self.spn_qty.value() or 0.0)
        price = float(self.spn_unit_price.value() or 0.0)
        refund = round(qty * price, 2)
        empty = {
            "refund": refund, "new_total": 0.0, "new_paid": 0.0, "new_remaining": 0.0,
            "excess": 0.0, "cash_refund": 0.0, "credit_added": 0.0,
        }
        if not inv or not line:
            return empty

        total = float(inv.get("total") or 0.0)
        paid = float(inv.get("paid_amount") or 0.0)
        credit_used = float(inv.get("credit_applied") or 0.0)
        returned_all = round(float(inv.get("returned_total") or 0.0) + refund, 2)
        new_total = round(max(0.0, total - returned_all), 2)
        excess = round(max(0.0, paid - new_total), 2)
        cash_paid = round(max(0.0, paid - credit_used), 2)
        method = self.cmb_refund_method.currentData()
        if excess <= 0.0 or method == "رصيد":
            cash_refund = 0.0
        else:
            cash_refund = round(min(excess, cash_paid), 2)
        credit_added = round(excess - cash_refund, 2)
        new_paid = round(max(0.0, paid - excess), 2)
        new_remaining = round(max(0.0, new_total - new_paid), 2)
        return {
            "refund": refund, "new_total": new_total, "new_paid": new_paid,
            "new_remaining": new_remaining, "excess": excess,
            "cash_refund": cash_refund, "credit_added": credit_added,
        }

    def _update_refund_preview(self):
        qty = float(self.spn_qty.value() or 0.0)
        price = float(self.spn_unit_price.value() or 0.0)
        self.lbl_refund_total.setText(f"إجمالي قيمة المرتجع: {qty * price:,.2f} ج.م")

        if not self.current_invoice or not self.cmb_line.currentData():
            self.lbl_settlement.setText("اختر الفاتورة والبند لعرض أثر المرتجع على المدفوع والمتبقي.")
            return

        p = self._compute_settlement_preview()
        parts = [
            f"قيمة الفاتورة بعد المرتجع: {p['new_total']:,.2f} ج.م",
            f"المدفوع بعد المرتجع: {p['new_paid']:,.2f} ج.م",
            f"المتبقي: {p['new_remaining']:,.2f} ج.م",
        ]
        if p["excess"] > 0.001:
            parts.append(f"المبلغ الزائد المستحق للعميل: {p['excess']:,.2f} ج.م")
            if p["cash_refund"] > 0.001:
                parts.append(f"يُرد نقداً: {p['cash_refund']:,.2f} ج.م")
            if p["credit_added"] > 0.001:
                parts.append(f"يُضاف رصيداً للعميل: {p['credit_added']:,.2f} ج.م")
        else:
            parts.append("لا يوجد مبلغ زائد: المرتجع يخصم من قيمة الفاتورة والمديونية فقط")
        self.lbl_settlement.setText(" | ".join(parts))

    def _on_save(self):
        if self._is_saving:
            return
        line = self.cmb_line.currentData()
        if not line:
            QMessageBox.warning(self, "تنبيه", "يرجى اختيار فاتورة وبند صنف أولاً لتسجيل المرتجع.")
            return
        qty = float(self.spn_qty.value() or 0.0)
        if qty <= 0:
            QMessageBox.warning(self, "تنبيه", "يرجى إدخال كمية مرتجعة أكبر من صفر.")
            return
        reason = self.inp_reason.text().strip()
        if not reason:
            QMessageBox.warning(self, "بيانات ناقصة", "يرجى إدخال سبب الاسترجاع.")
            self.inp_reason.setFocus()
            return

        self._is_saving = True
        self.btn_save.setEnabled(False)
        try:
            ret_id, ret_no = self.sales_repo.create_sales_return(
                product_id=line["product_id"],
                quantity=qty,
                invoice_id=line["invoice_id"],
                invoice_line_id=line["id"],
                batch_id=line.get("batch_id"),
                unit_price=float(self.spn_unit_price.value()),
                reason=reason,
                notes=self.inp_notes.text().strip(),
                condition=self.cmb_condition.currentData(),
                return_date=self.dt_return_date.date().toString("yyyy-MM-dd"),
                refund_method=self.cmb_refund_method.currentData(),
            )
            self.saved_return_id = ret_id
            self.saved_return_number = ret_no
            self.settlement = list(getattr(self.sales_repo, "last_return_settlement", []) or [])
            self.accept()
        except ValueError as ve:
            QMessageBox.warning(self, "لا يمكن إتمام المرتجع", str(ve))
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذر حفظ المرتجع:\n{str(e)}")
        finally:
            self._is_saving = False
            self.btn_save.setEnabled(True)


class SalesInvoiceViewDialog(QDialog):
    """
    Read-only Invoice View & Print Dialog for saved sales invoices (Requirement 6).
    Displays the exact historical values (invoice number, date, time, customer, items,
    quantities, historical unit prices, discounts, totals, payment info, and returns)
    and provides A4 RTL printing ('طباعة الفاتورة') and print preview without modifying the invoice.
    """
    return_recorded = Signal()

    def __init__(self, invoice_or_id, html_generator=None, parent=None):
        if isinstance(html_generator, QWidget) and parent is None:
            parent = html_generator
            html_generator = None
        super().__init__(parent)
        self.sales_repo = SalesRepository()
        if isinstance(invoice_or_id, int):
            self.invoice_data = self.sales_repo.get_sale_by_id(invoice_or_id) or {}
        else:
            self.invoice_data = invoice_or_id or {}
        self.sale_data = self.invoice_data
        self.html_generator = html_generator or self._default_generate_html

        inv_no = self.invoice_data.get("invoice_number", "")
        self.setWindowTitle(f"عرض فاتورة مبيعات رقم {inv_no}")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setModal(True)
        screen = self.screen() or QApplication.primaryScreen()
        if screen:
            available = screen.availableGeometry()
            width = max(320, min(1200, available.width() - 32))
            height = max(260, min(850, available.height() - 48))
            self.setMinimumSize(min(900, width), min(620, height))
            self.resize(width, height)
        else:
            self.setMinimumSize(900, 620)
            self.resize(1120, 780)

        self._build_ui()
        self.btn_print = self.btn_print_invoice
        self._populate_data()

    def _default_generate_html(self, sale_data: dict) -> str:
        from services.invoice_render_service import InvoiceRenderService
        return InvoiceRenderService().render_sales_invoice(sale_data)

    def generate_invoice_html(self) -> str:
        return self.html_generator(self.invoice_data)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # Header Banner
        self.lbl_header = QLabel()
        self.lbl_header.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-size: 10.5pt; font-weight: bold; padding: 7px 12px; border-radius: 4px;"
        )
        layout.addWidget(self.lbl_header)

        # Metadata Summary Box
        meta_frame = QFrame(self)
        meta_frame.setStyleSheet("QFrame { background-color: #f8fafc; border: 1px solid #D9E3EF; border-radius: 4px; }")
        meta_grid = QGridLayout(meta_frame)
        meta_grid.setContentsMargins(10, 6, 10, 6)
        meta_grid.setHorizontalSpacing(14)
        meta_grid.setVerticalSpacing(4)

        self.lbl_inv_number = QLabel()
        self.lbl_inv_date = QLabel()
        self.lbl_inv_time = QLabel()
        self.lbl_customer = QLabel()
        self.lbl_payment_type = QLabel()
        self.lbl_notes = QLabel()

        for lbl in (
            self.lbl_inv_number, self.lbl_inv_date, self.lbl_inv_time,
            self.lbl_customer, self.lbl_payment_type, self.lbl_notes
        ):
            lbl.setStyleSheet("font-weight: bold; color: #0f172a; border: none;")

        meta_grid.addWidget(self.lbl_inv_number, 0, 0)
        meta_grid.addWidget(self.lbl_inv_date, 0, 1)
        meta_grid.addWidget(self.lbl_inv_time, 0, 2)
        meta_grid.addWidget(self.lbl_customer, 1, 0)
        meta_grid.addWidget(self.lbl_payment_type, 1, 1)
        meta_grid.addWidget(self.lbl_notes, 1, 2)
        layout.addWidget(meta_frame)

        # Splitter between structured line items table and A4 print preview
        splitter = QSplitter(Qt.Vertical, self)

        # Historical Items Table
        items_group = QGroupBox("الأصناف المباعة في الفاتورة (بالأسعار التاريخية المحفوظة)")
        ig_lay = QVBoxLayout(items_group)
        ig_lay.setContentsMargins(6, 6, 6, 6)

        self.tbl_lines = QTableWidget(0, 7, self)
        configure_table_columns(self.tbl_lines, [
            ("م", "interactive", 40, 45),
            ("كود الصنف", "interactive", 90, 100),
            ("اسم الصنف", "stretch", 180, 200),
            ("التشغيلة (Lot)", "interactive", 120, 130),
            ("الكمية بعد المرتجع", "interactive", 130, 145),
            ("سعر الوحدة", "interactive", 95, 100),
            ("الإجمالي", "interactive", 100, 110),
        ], default_row_height=24)
        self.tbl_lines.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_lines.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_lines.setAlternatingRowColors(True)
        ig_lay.addWidget(self.tbl_lines)
        splitter.addWidget(items_group)

        # A4 Print-Ready Preview
        preview_group = QGroupBox("نموذج الطباعة الرسمي (A4 RTL)")
        pg_lay = QVBoxLayout(preview_group)
        pg_lay.setContentsMargins(6, 6, 6, 6)
        self.web_view = None
        if WEBENGINE_AVAILABLE:
            try:
                self.web_view = QWebEngineView(self)
                pg_lay.addWidget(self.web_view)
            except Exception:
                self.web_view = None
        self.txt_preview = QTextBrowser(self)
        self.txt_preview.setOpenExternalLinks(False)
        if self.web_view is not None:
            self.txt_preview.setVisible(False)
        pg_lay.addWidget(self.txt_preview)
        splitter.addWidget(preview_group)
        splitter.setSizes([220, 200])
        layout.addWidget(splitter, 1)

        # Financial Totals Bar
        totals_frame = QFrame(self)
        totals_frame.setStyleSheet("QFrame { background-color: #f1f5f9; border: 1px solid #D9E3EF; border-radius: 4px; }")
        t_lay = QGridLayout(totals_frame)
        t_lay.setContentsMargins(10, 6, 10, 6)
        t_lay.setSpacing(12)

        self.lbl_subtotal = QLabel()
        self.lbl_discount = QLabel()
        self.lbl_total = QLabel()
        self.lbl_paid = QLabel()
        self.lbl_remaining = QLabel()
        self.lbl_returns = QLabel()
        # The old money the customer still owes from before this invoice
        self.lbl_previous_balance = QLabel()
        self.lbl_grand_total = QLabel()
        self.lbl_previous_balance.setStyleSheet(
            "font-weight: bold; color: #8a5a00; border: none;"
        )
        self.lbl_grand_total.setStyleSheet(
            "font-weight: bold; color: #8a5a00; border: none;"
        )

        for w in (self.lbl_subtotal, self.lbl_discount, self.lbl_total, self.lbl_paid, self.lbl_remaining, self.lbl_returns):
            w.setStyleSheet("font-weight: bold; color: #0f172a; border: none;")
            w.setWordWrap(True)
            w.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        for w in (self.lbl_previous_balance, self.lbl_grand_total):
            w.setWordWrap(True)
            w.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        for idx, widget in enumerate((self.lbl_subtotal, self.lbl_discount, self.lbl_total,
                                      self.lbl_paid, self.lbl_remaining, self.lbl_returns,
                                      self.lbl_previous_balance, self.lbl_grand_total)):
            t_lay.addWidget(widget, idx // 3, idx % 3)
        for col in range(3):
            t_lay.setColumnStretch(col, 1)
        layout.addWidget(totals_frame)

        # Footer Buttons ('طباعة الفاتورة', 'معاينة الطباعة', 'تسجيل مرتجع', 'إغلاق')
        footer = QFrame(self)
        footer.setStyleSheet("QFrame { background-color: #e6ecf5; border-top: 1px solid #b8c4d4; border-radius: 4px; }")
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(10, 6, 10, 6)
        f_lay.setSpacing(10)

        self.btn_return = QPushButton("↩️ تسجيل مرتجع من الفاتورة")
        self.btn_return.setCursor(Qt.PointingHandCursor)
        self.btn_return.setMinimumHeight(34)
        self.btn_return.setStyleSheet(
            "background-color: #d97706; color: #ffffff; font-weight: bold; padding: 4px 14px; border-radius: 4px;"
        )
        self.btn_return.clicked.connect(self.open_return_dialog)

        self.btn_receipt = QPushButton("🧾 إيصال حراري")
        self.btn_receipt.setCursor(Qt.PointingHandCursor)
        self.btn_receipt.setMinimumSize(130, 34)
        self.btn_receipt.setStyleSheet(
            "background-color: #0f766e; color: #ffffff; font-weight: bold; padding: 4px 14px; border-radius: 4px;"
        )
        self.btn_receipt.clicked.connect(self.open_receipt_preview)

        self.btn_print_invoice = QPushButton("🖨️ طباعة الفاتورة")
        self.btn_print_invoice.setCursor(Qt.PointingHandCursor)
        self.btn_print_invoice.setMinimumSize(150, 34)
        self.btn_print_invoice.setDefault(True)
        self.btn_print_invoice.setStyleSheet(
            "background-color: #7c3aed; color: #ffffff; font-weight: bold; font-size: 9.5pt; padding: 4px 18px; border-radius: 4px;"
        )
        self.btn_print_invoice.clicked.connect(self.print_invoice)

        self.btn_export_pdf = QPushButton("📄 تصدير PDF")
        self.btn_export_pdf.setCursor(Qt.PointingHandCursor)
        self.btn_export_pdf.setMinimumSize(120, 34)
        self.btn_export_pdf.setStyleSheet(
            "background-color: #0f766e; color: #ffffff; font-weight: bold; padding: 4px 14px; border-radius: 4px;"
        )
        self.btn_export_pdf.clicked.connect(self.export_pdf)

        self.btn_close = QPushButton("إغلاق")
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setMinimumSize(100, 34)
        self.btn_close.setStyleSheet(
            "background-color: #E94B5A; color: #ffffff; font-weight: bold; padding: 4px 14px; border-radius: 4px;"
        )
        self.btn_close.clicked.connect(self.accept)

        f_lay.addWidget(self.btn_return)
        f_lay.addStretch(1)
        f_lay.addWidget(self.btn_receipt)
        f_lay.addWidget(self.btn_print_invoice)
        f_lay.addWidget(self.btn_export_pdf)
        f_lay.addWidget(self.btn_close)
        layout.addWidget(footer)

    def _populate_data(self):
        inv = self.invoice_data
        inv_no = inv.get("invoice_number", "")
        inv_date = inv.get("date", "")
        inv_time = inv.get("display_time") or self.sales_repo.extract_invoice_time(inv)
        cust_name = inv.get("display_customer_name") or inv.get("customer_name") or "عميل نقدي"
        pay_type = inv.get("payment_type") or "نقدي"
        notes = inv.get("notes") or "-"

        self.lbl_header.setText(f"🧾 تفاصيل فاتورة المبيعات المحفوظة رقم: {inv_no}")
        self.lbl_inv_number.setText(f"رقم الفاتورة: {inv_no}")
        self.lbl_inv_date.setText(f"التاريخ: {fmt_date(inv_date)}")
        self.lbl_inv_time.setText(f"وقت الإنشاء: {inv_time}")
        self.lbl_customer.setText(f"العميل: {cust_name}")
        self.lbl_payment_type.setText(f"طريقة الدفع: {pay_type}")
        self.lbl_notes.setText(f"ملاحظات: {notes}")

        lines = inv.get("lines", [])
        self.tbl_lines.setRowCount(len(lines))
        for idx, l in enumerate(lines):
            self.tbl_lines.setItem(idx, 0, QTableWidgetItem(str(idx + 1)))
            self.tbl_lines.setItem(idx, 1, QTableWidgetItem(str(l.get("product_code") or "-")))
            self.tbl_lines.setItem(idx, 2, QTableWidgetItem(str(l.get("product_name") or "")))
            self.tbl_lines.setItem(idx, 3, QTableWidgetItem(str(l.get("batches_summary") or l.get("batch_number") or "-")))
            sold_q = float(l.get("quantity") or 0.0)
            ret_q = float(l.get("returned_quantity") or 0.0)
            display_q = float(l.get("display_quantity", max(0.0, sold_q - ret_q)) or 0.0)
            q_txt = format_number(display_q) if ret_q <= 0 else (
                f"{format_number(display_q)} (من {format_number(sold_q)}، مرتجع {format_number(ret_q)})"
            )
            self.tbl_lines.setItem(idx, 4, QTableWidgetItem(q_txt))
            self.tbl_lines.setItem(idx, 5, QTableWidgetItem(f"{float(l.get('unit_price') or 0.0):,.2f}"))
            self.tbl_lines.setItem(idx, 6, QTableWidgetItem(
                f"{float(l.get('display_total_price', l.get('total_price') or 0.0) or 0.0):,.2f}"
            ))

        disc_disp = inv.get("discount_display") or self.sales_repo.format_discount_display(inv)
        subtotal = float(inv.get("display_subtotal", inv.get("subtotal") or 0.0) or 0.0)
        discount = float(inv.get("display_discount", inv.get("discount") or 0.0) or 0.0)
        total = float(inv.get("display_total", inv.get("total") or 0.0) or 0.0)
        paid = float(inv.get("display_paid_amount", inv.get("paid_amount") or 0.0) or 0.0)
        remaining = float(inv.get("display_remaining_amount", inv.get("remaining_amount") or 0.0) or 0.0)
        self.lbl_subtotal.setText(f"إجمالي الأصناف بعد المرتجعات: {subtotal:,.2f} ج.م")
        self.lbl_discount.setText(f"الخصم بعد المرتجعات: {discount:,.2f} ج.م" if float(inv.get("returned_total") or 0.0) > 0 else f"الخصم: {disc_disp}")
        self.lbl_total.setText(f"الصافي بعد المرتجعات: {total:,.2f} ج.م")
        self.lbl_paid.setText(
            f"المدفوع: {paid:,.2f} ج.م (منها {float(inv.get('credit_applied') or 0.0):,.2f} من رصيد العميل)"
            if float(inv.get("credit_applied") or 0.0) > 0.001 else f"المدفوع: {paid:,.2f} ج.م"
        )
        # Same figures as the printed A4 invoice and the thermal receipt
        from services.invoice_balance_service import totals_with_previous

        balance = totals_with_previous(inv)
        if balance["show"]:
            self.lbl_previous_balance.setText(f"رصيد سابق: {balance['previous']:,.2f} ج.م")
            self.lbl_grand_total.setText(f"إجمالي المستحق: {balance['grand_total']:,.2f} ج.م")
            owed = balance["remaining_on_customer"]
            if owed < -0.005:
                self.lbl_remaining.setText(f"رصيد للعميل: {abs(owed):,.2f} ج.م")
            else:
                self.lbl_remaining.setText(f"المتبقي على العميل: {max(0.0, owed):,.2f} ج.م")
        else:
            self.lbl_previous_balance.setText("")
            self.lbl_grand_total.setText("")
            if remaining < -0.005:
                self.lbl_remaining.setText(f"رصيد للعميل: {abs(remaining):,.2f} ج.م")
            else:
                self.lbl_remaining.setText(f"المتبقي: {max(0.0, remaining):,.2f} ج.م")
        ret_tot = float(inv.get("returned_total") or 0.0)
        self.lbl_returns.setText(f"إجمالي المرتجعات: {ret_tot:,.2f} ج.م" if ret_tot > 0 else "")

        html = self.html_generator(inv)
        if getattr(self, "web_view", None) is not None:
            self.web_view.setHtml(html)
        self.txt_preview.setHtml(html)

    def _create_a4_printer(self) -> QPrinter:
        printer = QPrinter(QPrinter.HighResolution)
        page_layout = QPageLayout(
            QPageSize(QPageSize.A4),
            QPageLayout.Portrait,
            QMarginsF(12, 12, 12, 12),
            QPageLayout.Millimeter,
        )
        printer.setPageLayout(page_layout)
        return printer

    def _render_to_printer(self, printer: QPrinter):
        if getattr(self, "_preview_pdf_doc", None) is not None and self._preview_pdf_doc.pageCount() > 0:
            from PySide6.QtGui import QPainter
            painter = QPainter(printer)
            for page_idx in range(self._preview_pdf_doc.pageCount()):
                if page_idx > 0:
                    printer.newPage()
                paper_rect = printer.paperRect(QPrinter.DevicePixel)
                img = self._preview_pdf_doc.render(page_idx, paper_rect.size().toSize())
                painter.drawImage(paper_rect.toRect(), img)
            painter.end()
            return

        from services.invoice_render_service import InvoiceRenderService
        html = self.html_generator(self.invoice_data)
        InvoiceRenderService().render_to_printer(html, printer)

    def open_print_preview(self):
        import tempfile
        import os
        from PySide6.QtPdf import QPdfDocument
        from PySide6.QtCore import QEventLoop, QTimer, QMarginsF
        from PySide6.QtGui import QPageLayout, QPageSize

        printer = self._create_a4_printer()
        preview = QPrintPreviewDialog(printer, self)
        inv_no = self.invoice_data.get("invoice_number", "")
        preview.setWindowTitle(f"معاينة طباعة الفاتورة {inv_no}")
        screen = self.screen() or QApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            preview.resize(
                min(1100, max(850, int(avail.width() * 0.90))),
                min(850, max(600, int(avail.height() * 0.90)))
            )
        else:
            preview.resize(1050, 800)

        self._preview_pdf_doc = None
        temp_pdf = os.path.join(tempfile.gettempdir(), f"agri_pv_{os.getpid()}_{id(printer)}.pdf")

        # Fast pre-render from the active WebEngine view if available
        if getattr(self, "web_view", None) is not None:
            try:
                loop_pdf = QEventLoop()
                result = [False]
                timer = QTimer(self)
                timer.setSingleShot(True)
                timer.timeout.connect(loop_pdf.quit)

                def _pdf_done(p, ok):
                    timer.stop()
                    result[0] = bool(ok)
                    loop_pdf.quit()

                self.web_view.page().pdfPrintingFinished.connect(_pdf_done)
                page_layout = QPageLayout(
                    QPageSize(QPageSize.A4),
                    QPageLayout.Portrait,
                    QMarginsF(12, 12, 12, 12),
                    QPageLayout.Millimeter,
                )
                self.web_view.page().printToPdf(temp_pdf, page_layout)
                timer.start(2500)
                loop_pdf.exec()

                if result[0] and os.path.exists(temp_pdf) and os.path.getsize(temp_pdf) > 0:
                    doc = QPdfDocument()
                    doc.load(temp_pdf)
                    if doc.pageCount() > 0:
                        self._preview_pdf_doc = doc
            except Exception as e:
                print("Pre-render preview exception:", e)

        preview.paintRequested.connect(self._render_to_printer)
        preview.exec()
        self._preview_pdf_doc = None
        if os.path.exists(temp_pdf):
            try:
                os.remove(temp_pdf)
            except Exception:
                pass

    def print_invoice(self):
        try:
            printer = self._create_a4_printer()
            dlg = QPrintDialog(printer, self)
            dlg.setWindowTitle("طباعة الفاتورة")
            if dlg.exec() == QPrintDialog.Accepted:
                self._render_to_printer(printer)
        except Exception as e:
            QMessageBox.critical(self, "خطأ في الطباعة", f"تعذر إتمام عملية الطباعة:\n{str(e)}")

    def export_pdf(self):
        import re
        import os
        from PySide6.QtCore import QEventLoop, QTimer, QMarginsF
        from PySide6.QtGui import QPageLayout, QPageSize

        inv_no = self.invoice_data.get("invoice_number") or "فاتورة"
        clean_inv_no = re.sub(r'[\\/*?:"<>|]', "_", str(inv_no)).strip()
        default_filename = f"{clean_inv_no}.pdf"

        filepath, _ = QFileDialog.getSaveFileName(
            self, "حفظ الفاتورة بصيغة PDF", default_filename, "PDF Files (*.pdf)"
        )
        if not filepath:
            return

        try:
            # 1. Use existing active web_view directly for instantaneous vector PDF export
            if getattr(self, "web_view", None) is not None:
                loop_pdf = QEventLoop()
                result_pdf = [False]
                timer = QTimer(self)
                timer.setSingleShot(True)
                timer.timeout.connect(loop_pdf.quit)

                def _done(p, ok):
                    timer.stop()
                    result_pdf[0] = bool(ok)
                    loop_pdf.quit()

                self.web_view.page().pdfPrintingFinished.connect(_done)
                page_layout = QPageLayout(
                    QPageSize(QPageSize.A4),
                    QPageLayout.Portrait,
                    QMarginsF(12, 12, 12, 12),
                    QPageLayout.Millimeter,
                )
                self.web_view.page().printToPdf(filepath, page_layout)
                timer.start(3000)
                loop_pdf.exec()

                if os.path.exists(filepath) and os.path.getsize(filepath) > 0 and result_pdf[0]:
                    QMessageBox.information(self, "تم التصدير", f"تم حفظ الفاتورة بصيغة PDF بنجاح:\n{filepath}")
                    return

            # 2. Fallback to render service
            from services.invoice_render_service import InvoiceRenderService
            html = self.html_generator(self.invoice_data)
            success = InvoiceRenderService().export_pdf_file(html, filepath)
            if success and os.path.exists(filepath) and os.path.getsize(filepath) > 0:
                QMessageBox.information(self, "تم التصدير", f"تم حفظ الفاتورة بصيغة PDF بنجاح:\n{filepath}")
            else:
                QMessageBox.warning(self, "تنبيه", "تعذر التحقق من إنشاء ملف PDF بشكل صحيح.")
        except Exception as e:
            QMessageBox.critical(self, "خطأ في التصدير", f"تعذر إنشاء ملف PDF:\n{str(e)}")

    def open_receipt_preview(self):
        """Thermal receipt (58 mm / 80 mm) preview and print for this invoice."""
        try:
            from ui.dialogs.receipt_preview_dialog import ReceiptPreviewDialog
            dlg = ReceiptPreviewDialog(self.invoice_data, parent=self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذر فتح معاينة الإيصال الحراري:\n{str(e)}")

    def open_return_dialog(self):
        dlg = SalesReturnDialog(parent=self, preselect_invoice_id=self.invoice_data.get("id"))
        if dlg.exec() == QDialog.Accepted:
            refreshed = self.sales_repo.get_sale_by_id(self.invoice_data["id"])
            if refreshed:
                self.invoice_data = refreshed
                self._populate_data()
            self.return_recorded.emit()


class SalesPOSView(QWidget):
    sale_completed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.prod_repo = ProductRepository()
        self.sales_repo = SalesRepository()
        self.cust_repo = CustomerRepository()
        self.db = DatabaseManager.get_instance()

        self.cart_items = []
        self.products_cache = []
        self.units_cache = []
        self._updating_totals = False
        self._is_saving = False
        self._paid_manually_edited = False
        self._last_manual_paid = None

        self.setLayoutDirection(Qt.RightToLeft)
        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(6)

        # =====================================================================
        # TOP MODE BAR: Switch cleanly between New Invoice and Invoices History
        # =====================================================================
        mode_bar = QFrame(self)
        mode_bar.setStyleSheet("""
            QFrame {
                background-color: #ffffff;
                border: 1px solid #D9E3EF;
                border-radius: 4px;
            }
        """)
        mode_lay = QHBoxLayout(mode_bar)
        mode_lay.setContentsMargins(8, 5, 8, 5)
        mode_lay.setSpacing(8)

        # The ribbon already carries إنشاء فاتورة and تسجيل مرتجع, so this row keeps only a
        # slim tab switch between the entry screen and the saved-invoices log.
        tab_style = """
            QPushButton {
                background: transparent;
                color: #475569;
                font-weight: bold;
                font-size: 9pt;
                border: none;
                border-bottom: 2px solid transparent;
                padding: 2px 12px;
            }
            QPushButton:hover { color: #1685E5; }
        """
        self.btn_mode_new = QPushButton("فاتورة جديدة")
        self.btn_mode_new.setCursor(Qt.PointingHandCursor)
        self.btn_mode_new.setFixedHeight(26)
        self.btn_mode_new.setStyleSheet(tab_style)
        self.btn_mode_new.clicked.connect(lambda: self.switch_mode(0))

        self.btn_mode_history = QPushButton("سجل الفواتير")
        self.btn_mode_history.setCursor(Qt.PointingHandCursor)
        self.btn_mode_history.setFixedHeight(26)
        self.btn_mode_history.setStyleSheet(tab_style)
        self.btn_mode_history.clicked.connect(lambda: self.switch_mode(1))

        mode_lay.addWidget(self.btn_mode_new)
        mode_lay.addWidget(self.btn_mode_history)
        mode_lay.addStretch(1)

        lbl_hint = QLabel("⚡ خصم تلقائي من أقدم صلاحية صالحة (FEFO) مع دعم تعدد الأصناف في الفاتورة الواحدة")
        lbl_hint.setStyleSheet("color: #475569; font-size: 8.5pt; font-weight: bold; border: none;")
        mode_lay.addWidget(lbl_hint)

        main_layout.addWidget(mode_bar)

        self.stack = QStackedWidget(self)
        main_layout.addWidget(self.stack, 1)

        # =====================================================================
        # PAGE 0: MULTI-PRODUCT INVOICE CREATION WORKFLOW
        # =====================================================================
        pos_frame = QFrame(self)
        pos_frame.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }")
        pos_layout = QVBoxLayout(pos_frame)
        pos_layout.setContentsMargins(8, 6, 8, 6)
        pos_layout.setSpacing(6)

        # 1. Invoice Header Bar (Invoice No, Date, Customer, Quick Add Customer, Payment Type)
        hdr_frame = QFrame(self)
        hdr_frame.setStyleSheet("QFrame { background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 4px; }")
        hdr_row = QGridLayout(hdr_frame)
        hdr_row.setContentsMargins(10, 7, 10, 7)
        hdr_row.setHorizontalSpacing(8)
        hdr_row.setVerticalSpacing(6)

        self.inp_inv_no = QLineEdit()
        self.inp_inv_no.setReadOnly(True)
        self.inp_inv_no.setMaximumWidth(135)
        self.inp_inv_no.setStyleSheet("background-color: #e0f2fe; color: #0369a1; font-weight: bold;")

        # Keep lbl_inv_no alias for backward compatibility
        self.lbl_inv_no = self.inp_inv_no

        self.dt_inv_date = QDateEdit()
        self.dt_inv_date.setCalendarPopup(True)
        self.dt_inv_date.setDisplayFormat("dd/MM/yyyy")
        self.dt_inv_date.setDate(QDate.currentDate())
        self.dt_inv_date.setMaximumWidth(115)

        self.inp_inv_time = QLineEdit(datetime.now().strftime("%H:%M:%S"))
        self.inp_inv_time.setReadOnly(True)
        self.inp_inv_time.setMaximumWidth(85)
        self.inp_inv_time.setAlignment(Qt.AlignCenter)
        self.inp_inv_time.setStyleSheet("background-color: #f1f5f9; color: #0f172a; font-weight: bold;")

        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._update_live_clock)
        self._clock_timer.start(1000)

        self.cmb_customer = QComboBox()
        self.cmb_customer.setMinimumWidth(190)
        self.cmb_customer.currentIndexChanged.connect(lambda: self._update_remaining_label())

        # Customer search: filters the customer list beside it while he types, so a
        # long customer list is never scrolled. Matches name, phone and code and
        # ignores hamzas, taa marbuta, tashkeel and the dashes in a phone number.
        self.customers_cache = []
        self.inp_customer_search = QLineEdit()
        self.inp_customer_search.setPlaceholderText("🔍 بحث عن عميل")
        self.inp_customer_search.setClearButtonEnabled(True)
        self.inp_customer_search.setMinimumWidth(170)
        self.inp_customer_search.setStyleSheet("background-color: #ffffff; font-weight: bold;")
        self.inp_customer_search.setToolTip("اكتب اسم العميل أو رقم هاتفه لتصفية القائمة (سهم لأسفل ثم Enter للاختيار)")
        self.inp_customer_search.textChanged.connect(self._filter_customers_by_search)
        self.inp_customer_search.installEventFilter(self)

        self.btn_quick_customer = QPushButton("➕ عميل جديد")
        self.btn_quick_customer.setCursor(Qt.PointingHandCursor)
        self.btn_quick_customer.setFixedHeight(28)
        self.btn_quick_customer.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-weight: bold; padding: 0 10px; border-radius: 4px; border: none;"
        )
        self.btn_quick_customer.clicked.connect(self._open_quick_customer_dialog)

        self.cmb_payment_type = QComboBox()
        self.cmb_payment_type.addItems(["نقدي", "آجل", "دفع جزئي"])
        self.cmb_payment_type.setMinimumWidth(120)
        self.cmb_payment_type.currentTextChanged.connect(self._on_payment_type_changed)

        self.inp_notes = QLineEdit()
        self.inp_notes.setPlaceholderText("ملاحظات الفاتورة (اختياري)...")

        for field in (self.inp_inv_no, self.dt_inv_date, self.inp_inv_time,
                      self.inp_customer_search, self.cmb_customer,
                      self.cmb_payment_type, self.inp_notes):
            field.setFixedHeight(28)

        # Row 1: invoice number, date, time, payment method
        hdr_row.addWidget(QLabel("رقم الفاتورة:"), 0, 0)
        hdr_row.addWidget(self.inp_inv_no, 0, 1)
        hdr_row.addWidget(QLabel("التاريخ:"), 0, 2)
        hdr_row.addWidget(self.dt_inv_date, 0, 3)
        hdr_row.addWidget(QLabel("الوقت:"), 0, 4)
        hdr_row.addWidget(self.inp_inv_time, 0, 5)
        hdr_row.addWidget(QLabel("طريقة الدفع:"), 0, 6)
        hdr_row.addWidget(self.cmb_payment_type, 0, 7)

        # Row 2: customer search (fixed), customer list, quick add, notes (stretches)
        hdr_row.addWidget(QLabel("العميل:"), 1, 0)
        hdr_row.addWidget(self.inp_customer_search, 1, 1)
        hdr_row.addWidget(self.cmb_customer, 1, 2, 1, 2)
        hdr_row.addWidget(self.btn_quick_customer, 1, 4)
        hdr_row.addWidget(QLabel("ملاحظات:"), 1, 5)
        hdr_row.addWidget(self.inp_notes, 1, 6, 1, 2)

        hdr_row.setColumnStretch(1, 1)
        hdr_row.setColumnStretch(2, 3)
        hdr_row.setColumnStretch(3, 2)
        hdr_row.setColumnStretch(7, 2)
        pos_layout.addWidget(hdr_frame)

        # 2. Item Entry Bar (Arabic Search + Product Combo + Unit + Available Badge + Qty + Price + Add Button)
        entry_frame = QFrame(self)
        entry_frame.setStyleSheet("QFrame { background-color: #f0f9ff; border: 1px solid #bae6fd; border-radius: 4px; }")
        entry_bar = QHBoxLayout(entry_frame)
        entry_bar.setContentsMargins(8, 6, 8, 6)
        entry_bar.setSpacing(6)

        self.inp_product_search = QLineEdit()
        self.inp_product_search.setPlaceholderText("🔍 ابحث باسم الصنف أو الكود أو المادة الفعالة...")
        self.inp_product_search.setClearButtonEnabled(True)
        self.inp_product_search.setMinimumWidth(190)
        self.inp_product_search.setStyleSheet("background-color: #ffffff; font-weight: bold;")
        self.inp_product_search.textChanged.connect(self._filter_products_by_search)
        self.inp_product_search.returnPressed.connect(self.add_to_cart)

        self.cmb_product = QComboBox()
        self.cmb_product.setMinimumWidth(220)
        self.cmb_product.currentIndexChanged.connect(self._on_product_selected)

        self.cmb_unit = QComboBox()
        self.cmb_unit.setVisible(False)

        self.lbl_avail_badge = QLabel("المتاح: 0")
        self.lbl_avail_badge.setStyleSheet(
            "background-color: #e0f2fe; color: #0369a1; font-weight: bold; padding: 4px 8px; border-radius: 3px; border: 1px solid #7dd3fc;"
        )

        self.spn_qty = QDoubleSpinBox()
        self.spn_qty.setRange(0.1, 100000.0)
        self.spn_qty.setDecimals(1)
        self.spn_qty.setSingleStep(1.0)
        self.spn_qty.setValue(1.0)
        self.spn_qty.setMinimumWidth(80)
        self.spn_qty.setStyleSheet("background-color: #ffffff; font-weight: bold;")

        self.spn_price = QDoubleSpinBox()
        self.spn_price.setRange(0.0, 1000000.0)
        self.spn_price.setDecimals(2)
        self.spn_price.setSuffix(" ج")
        self.spn_price.setMinimumWidth(100)
        self.spn_price.setStyleSheet("background-color: #d4f9d8; font-weight: bold;")

        self.btn_add_item = QPushButton("إضافة")
        self.btn_add_item.setCursor(Qt.PointingHandCursor)
        self.btn_add_item.setFixedHeight(30)
        self.btn_add_item.setStyleSheet("""
            QPushButton {
                background-color: #20B96B;
                color: #ffffff;
                font-weight: bold;
                font-size: 9.5pt;
                border: none;
                border-radius: 4px;
                padding: 0 14px;
            }
            QPushButton:hover { background-color: #1AA05C; }
        """)
        self.btn_add_item.clicked.connect(self.add_to_cart)

        entry_bar.addWidget(QLabel("بحث:"))
        entry_bar.addWidget(self.inp_product_search, 1)
        entry_bar.addWidget(QLabel("الصنف:"))
        entry_bar.addWidget(self.cmb_product, 2)
        entry_bar.addWidget(self.lbl_avail_badge)
        entry_bar.addWidget(QLabel("الكمية:"))
        entry_bar.addWidget(self.spn_qty)
        entry_bar.addWidget(QLabel("السعر:"))
        entry_bar.addWidget(self.spn_price)
        entry_bar.addWidget(self.btn_add_item)
        pos_layout.addWidget(entry_frame)

        # 3. Multi-Product Invoice Items Table (tbl_cart) - Without Unit column per Req 4
        self.tbl_cart = QTableWidget(self)
        configure_table_columns(self.tbl_cart, [
            ("م", "interactive", 40, 45),
            ("كود الصنف", "interactive", 90, 100),
            ("اسم المنتج", "stretch", 230, 250),
            ("الكمية (قابلة للتعديل)", "interactive", 140, 150),
            ("سعر الوحدة", "interactive", 100, 110),
            ("الإجمالي", "interactive", 110, 120),
            ("حذف", "interactive", 60, 65),
        ], default_row_height=28)
        self.tbl_cart.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_cart.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_cart.setSelectionMode(QAbstractItemView.SingleSelection)
        pos_layout.addWidget(self.tbl_cart, 1)

        # 4. Pinned Totals & Action Footer Bar
        footer_frame = QFrame(self)
        footer_frame.setStyleSheet("""
            QFrame {
                background-color: #f8fafc;
                border: 1px solid #D9E3EF;
                border-radius: 4px;
            }
        """)
        footer_v = QVBoxLayout(footer_frame)
        footer_v.setContentsMargins(8, 6, 8, 6)
        footer_v.setSpacing(6)

        # Row 1: Live Financial Totals (Items Count, Subtotal, Discount %, Discount Value, Net Total)
        totals_row = QHBoxLayout()
        totals_row.setSpacing(10)

        self.lbl_items_count = QLabel("عدد البنود: 0")
        self.lbl_items_count.setStyleSheet("color: #334155; font-weight: bold; border: none;")

        self.lbl_subtotal = QLabel("الإجمالي الفرعي: 0.00 ج.م")
        self.lbl_subtotal.setMinimumWidth(160)
        self.lbl_subtotal.setStyleSheet(
            "background-color: #f1f5f9; color: #0f172a; font-weight: bold; padding: 4px 10px; border-radius: 4px; border: 1px solid #D9E3EF;"
        )

        # Requirement 13: Percentage-Based Invoice Discount (0% - 100%)
        self.lbl_discount_field = QLabel("الخصم (%):")
        self.lbl_discount_field.setStyleSheet("font-weight: bold; color: #0f172a; border: none;")

        self.spn_discount = QDoubleSpinBox()
        self.spn_discount.setRange(0.0, 100.0)
        self.spn_discount.setDecimals(2)
        self.spn_discount.setSingleStep(1.0)
        self.spn_discount.setSuffix(" %")
        self.spn_discount.setMinimumWidth(85)
        self.spn_discount.setToolTip("نسبة الخصم المئوية على إجمالي الفاتورة (من 0% إلى 100%)")
        self.spn_discount.valueChanged.connect(self._recalculate_totals)

        self.lbl_discount_amount = QLabel("قيمة الخصم: 0.00 ج.م")
        self.lbl_discount_amount.setMinimumWidth(170)
        self.lbl_discount_amount.setStyleSheet(
            "background-color: #f0fdf4; color: #166534; font-weight: bold; padding: 4px 10px; border-radius: 4px; border: 1px solid #86efac;"
        )

        self.lbl_total = QLabel("الإجمالي الصافي: 0.00 جنيه")
        self.lbl_total.setMinimumWidth(185)
        self.lbl_total.setStyleSheet(
            "background-color: #fef3c7; color: #92400e; font-size: 10pt; font-weight: bold; padding: 4px 12px; border-radius: 4px; border: 1px solid #f59e0b;"
        )

        totals_row.addWidget(self.lbl_items_count)
        totals_row.addWidget(self.lbl_subtotal)
        totals_row.addWidget(self.lbl_discount_field)
        totals_row.addWidget(self.spn_discount)
        totals_row.addWidget(self.lbl_discount_amount)
        totals_row.addWidget(self.lbl_total)
        totals_row.addStretch(1)
        footer_v.addLayout(totals_row)

        # Row 2: Paid Amount, Remaining Balance, and Action Buttons
        actions_row = QHBoxLayout()
        actions_row.setSpacing(8)

        lbl_paid_title = QLabel("المدفوع:")
        lbl_paid_title.setStyleSheet("font-weight: bold; color: #0f172a; border: none;")

        self.spn_paid = QDoubleSpinBox()
        self.spn_paid.setRange(0.0, 10000000.0)
        self.spn_paid.setDecimals(2)
        self.spn_paid.setSuffix(" ج.م")
        self.spn_paid.setMinimumWidth(110)
        self.spn_paid.setStyleSheet("background-color: #d4f9d8; font-weight: bold;")
        self.spn_paid.valueChanged.connect(self._on_paid_amount_changed)

        self.lbl_remaining = QLabel("المتبقي (آجل): 0.00 ج.م")
        self.lbl_remaining.setMinimumWidth(160)
        self.lbl_remaining.setStyleSheet(
            "background-color: #fee2e2; color: #991b1b; font-weight: bold; padding: 4px 10px; border-radius: 4px; border: 1px solid #fca5a5;"
        )

        # Retain btn_remove_line as an attribute for compatibility without placing in UI layout
        self.btn_remove_line = QPushButton("🗑️ حذف البند المحدد")
        self.btn_remove_line.clicked.connect(self.remove_selected_cart_item)
        self.btn_remove_line.setVisible(False)

        self.btn_cancel_invoice = QPushButton("✕ إلغاء")
        self.btn_cancel_invoice.setCursor(Qt.PointingHandCursor)
        self.btn_cancel_invoice.setFixedHeight(34)
        self.btn_cancel_invoice.setStyleSheet(
            "background-color: #E94B5A; color: #ffffff; font-weight: bold; padding: 0 16px; border-radius: 4px; border: none;"
        )
        self.btn_cancel_invoice.clicked.connect(self.cancel_invoice)

        self.btn_save_print = QPushButton("🖨️ حفظ وطباعة")
        self.btn_save_print.setCursor(Qt.PointingHandCursor)
        self.btn_save_print.setFixedHeight(34)
        self.btn_save_print.setStyleSheet("""
            QPushButton {
                background-color: #7c3aed;
                color: #ffffff;
                font-weight: bold;
                font-size: 9.5pt;
                padding: 0 18px;
                border-radius: 4px;
                border: none;
            }
            QPushButton:hover { background-color: #6d28d9; }
        """)
        self.btn_save_print.clicked.connect(lambda: self.complete_sale(print_after=True))

        self.btn_save_invoice = QPushButton("💾 حفظ الفاتورة")
        self.btn_save_invoice.setCursor(Qt.PointingHandCursor)
        self.btn_save_invoice.setFixedHeight(34)
        self.btn_save_invoice.setStyleSheet("""
            QPushButton {
                background-color: #1685E5;
                color: #ffffff;
                font-weight: bold;
                font-size: 10pt;
                padding: 0 22px;
                border-radius: 4px;
                border: none;
            }
            QPushButton:hover { background-color: #0D7AD8; }
        """)
        self.btn_save_invoice.clicked.connect(lambda: self.complete_sale(print_after=False))
        # Alias for backward compatibility
        self.btn_checkout = self.btn_save_invoice

        actions_row.addWidget(lbl_paid_title)
        actions_row.addWidget(self.spn_paid)
        actions_row.addWidget(self.lbl_remaining)
        actions_row.addStretch(1)
        actions_row.addWidget(self.btn_save_invoice)
        actions_row.addWidget(self.btn_save_print)
        actions_row.addWidget(self.btn_cancel_invoice)
        footer_v.addLayout(actions_row)

        pos_layout.addWidget(footer_frame)
        self.stack.addWidget(pos_frame)

        # =====================================================================
        # PAGE 1: SALES INVOICES HISTORY (سجل فواتير المبيعات السابقة)
        # =====================================================================
        hist_frame = QFrame(self)
        hist_frame.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }")
        hist_layout = QVBoxLayout(hist_frame)
        hist_layout.setContentsMargins(8, 6, 8, 6)
        hist_layout.setSpacing(6)

        h_top = QHBoxLayout()
        lbl_h = QLabel("📋 سجل فواتير المبيعات السابقة (انقر مرتين على أي فاتورة لفتحها أو طباعتها)")
        lbl_h.setStyleSheet("color: #0f172a; font-weight: bold; font-size: 9.5pt; border: none;")
        h_top.addWidget(lbl_h)

        self.inp_history_search = QLineEdit()
        self.inp_history_search.setPlaceholderText("🔍 بحث برقم الفاتورة أو اسم العميل...")
        self.inp_history_search.setClearButtonEnabled(True)
        self.inp_history_search.setMaximumWidth(260)
        self.inp_history_search.textChanged.connect(self._refresh_history_table)
        h_top.addWidget(self.inp_history_search)
        h_top.addStretch(1)

        self.btn_view_invoice = QPushButton("👁️ فتح وعرض الفاتورة")
        self.btn_view_invoice.setCursor(Qt.PointingHandCursor)
        self.btn_view_invoice.setFixedHeight(30)
        self.btn_view_invoice.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-weight: bold; padding: 4px 14px; border-radius: 4px; border: none;"
        )
        self.btn_view_invoice.clicked.connect(self.open_selected_saved_invoice)
        h_top.addWidget(self.btn_view_invoice)

        self.btn_return_selected_inv = QPushButton("↩️ مرتجع من الفاتورة المحددة")
        self.btn_return_selected_inv.setCursor(Qt.PointingHandCursor)
        self.btn_return_selected_inv.setFixedHeight(30)
        self.btn_return_selected_inv.setStyleSheet(
            "background-color: #d97706; color: #ffffff; font-weight: bold; padding: 4px 12px; border-radius: 4px; border: none;"
        )
        self.btn_return_selected_inv.clicked.connect(self.open_return_for_selected_invoice)
        h_top.addWidget(self.btn_return_selected_inv)

        self.btn_print_inv = QPushButton("🖨️ طباعة الفاتورة")
        self.btn_print_inv.setCursor(Qt.PointingHandCursor)
        self.btn_print_inv.setFixedHeight(30)
        self.btn_print_inv.setStyleSheet(
            "background-color: #8B5CF6; color: #ffffff; font-weight: bold; padding: 4px 14px; border-radius: 4px; border: none;"
        )
        self.btn_print_inv.clicked.connect(self.print_selected_invoice)
        h_top.addWidget(self.btn_print_inv)

        self.btn_print_receipt = QPushButton("🧾 إيصال حراري")
        self.btn_print_receipt.setCursor(Qt.PointingHandCursor)
        self.btn_print_receipt.setFixedHeight(30)
        self.btn_print_receipt.setStyleSheet(
            "background-color: #0f766e; color: #ffffff; font-weight: bold; padding: 4px 14px; border-radius: 4px; border: none;"
        )
        self.btn_print_receipt.clicked.connect(self.print_receipt_selected)
        h_top.addWidget(self.btn_print_receipt)
        hist_layout.addLayout(h_top)

        self.tbl_history = QTableWidget(self)
        configure_table_columns(self.tbl_history, [
            ("رقم الفاتورة", "interactive", 115, 125),
            ("التاريخ", "interactive", 95, 100),
            ("وقت الإنشاء", "interactive", 85, 90),
            ("اسم العميل", "stretch", 160, 180),
            ("عدد الأصناف", "interactive", 80, 85),
            ("الإجمالي الفرعي", "interactive", 100, 105),
            ("الخصم", "interactive", 80, 85),
            ("الصافي", "interactive", 95, 100),
            ("المدفوع", "interactive", 95, 100),
            ("المتبقي (آجل)", "interactive", 100, 105),
        ], default_row_height=25)
        self.tbl_history.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_history.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_history.setSelectionMode(QAbstractItemView.SingleSelection)
        # Requirement 6: Double-click a saved invoice to open it in a dedicated view/print dialog
        self.tbl_history.doubleClicked.connect(self.open_selected_saved_invoice)
        hist_layout.addWidget(self.tbl_history, 1)

        self.stack.addWidget(hist_frame)
        self.switch_mode(0)

    def _update_live_clock(self):
        if hasattr(self, "inp_inv_time") and not self._is_saving:
            self.inp_inv_time.setText(datetime.now().strftime("%H:%M:%S"))

    def switch_mode(self, index: int):
        self.stack.setCurrentIndex(index)
        if hasattr(self, "btn_mode_new") and hasattr(self, "btn_mode_history"):
            active = (
                "background: transparent; color: #1685E5; font-weight: bold; font-size: 9pt;"
                " border: none; border-bottom: 2px solid #1685E5; padding: 2px 12px;"
            )
            idle = (
                "background: transparent; color: #475569; font-weight: bold; font-size: 9pt;"
                " border: none; border-bottom: 2px solid transparent; padding: 2px 12px;"
            )
            self.btn_mode_new.setStyleSheet(active if index == 0 else idle)
            self.btn_mode_history.setStyleSheet(active if index == 1 else idle)
        if index == 0:
            self.btn_mode_new.setStyleSheet(
                "background-color: #1685E5; color: #ffffff; font-weight: bold; padding: 0 14px; border-radius: 4px; border: none;"
            )
            self.btn_mode_history.setStyleSheet(
                "background-color: #e2e8f0; color: #1e293b; font-weight: bold; padding: 0 14px; border-radius: 4px; border: none;"
            )
        else:
            self.btn_mode_new.setStyleSheet(
                "background-color: #e2e8f0; color: #1e293b; font-weight: bold; padding: 0 14px; border-radius: 4px; border: none;"
            )
            self.btn_mode_history.setStyleSheet(
                "background-color: #1685E5; color: #ffffff; font-weight: bold; padding: 0 14px; border-radius: 4px; border: none;"
            )
            self._refresh_history_table()

    def start_new_invoice(self, preselect_product_id: int = None):
        """Switches to the New Invoice mode and optionally preselects a product."""
        self.switch_mode(0)
        self.refresh_data()
        if preselect_product_id is not None:
            for i in range(self.cmb_product.count()):
                p = self.cmb_product.itemData(i)
                if p and p.get("id") == preselect_product_id:
                    self.cmb_product.setCurrentIndex(i)
                    break
        self.inp_product_search.setFocus()

    def refresh_data(self):
        next_inv = self.sales_repo.generate_invoice_number()
        self.inp_inv_no.setText(next_inv)
        self._update_live_clock()

        # Load units
        self.units_cache = self.prod_repo.get_units()

        # Load products into cache sorted alphabetically (Arabic first, then English)
        self.products_cache = sort_products_alphabetically(self.prod_repo.get_products(limit=1000))
        self._filter_products_by_search()

        # Reload the customer list, keeping whatever is typed in the search box
        self.customers_cache = self.cust_repo.get_customers()
        self._populate_customers()

        self._refresh_history_table()

    def _populate_customers(self):
        """
        Fills the customer list beside the search box: the whole list when the box is
        empty, only the matching customers otherwise. The cash option always stays.
        """
        query = self.inp_customer_search.text().strip() if hasattr(self, "inp_customer_search") else ""
        prev_cust = self.cmb_customer.currentData()
        self.cmb_customer.blockSignals(True)
        self.cmb_customer.clear()
        self.cmb_customer.addItem("عميل نقدي مباشر", None)
        for c in self.customers_cache:
            if query and not matches_arabic_query(
                query,
                c.get("name"),
                c.get("phone"),
                c.get("code"),
            ):
                continue
            bal = float(c.get("balance", 0.0) or 0.0)
            if bal > 0.001:
                b_desc = f"مدين: {bal:,.2f}"
            elif bal < -0.001:
                b_desc = f"دائن/مقدم: {abs(bal):,.2f}"
            else:
                b_desc = "خالص"
            self.cmb_customer.addItem(f"{c['name']} ({b_desc})", c["id"])
        if prev_cust is not None:
            c_idx = self.cmb_customer.findData(prev_cust)
            if c_idx >= 0:
                self.cmb_customer.setCurrentIndex(c_idx)
        self.cmb_customer.blockSignals(False)
        self._update_remaining_label()

    def _filter_customers_by_search(self):
        self._populate_customers()

    def eventFilter(self, obj, event):
        """Type, arrow, enter: the customer search keeps the keyboard in charge."""
        if obj is getattr(self, "inp_customer_search", None) and event.type() == QEvent.KeyPress:
            key = event.key()
            if key in (Qt.Key_Down, Qt.Key_Up):
                if self.cmb_customer.count() > 1:
                    step = 1 if key == Qt.Key_Down else -1
                    index = self.cmb_customer.currentIndex() + step
                    index = max(1, min(self.cmb_customer.count() - 1, index))
                    self.cmb_customer.setCurrentIndex(index)
                return True
            if key in (Qt.Key_Return, Qt.Key_Enter):
                if self.cmb_customer.currentIndex() < 1 and self.cmb_customer.count() > 1:
                    self.cmb_customer.setCurrentIndex(1)
                self.inp_product_search.setFocus()
                return True
        return super().eventFilter(obj, event)

    def _refresh_history_table(self):
        search_q = self.inp_history_search.text().strip() if hasattr(self, "inp_history_search") else ""
        invoices = self.sales_repo.get_sales(search=search_q, limit=100)
        self.tbl_history.setRowCount(len(invoices))
        for idx, inv in enumerate(invoices):
            it0 = QTableWidgetItem(inv["invoice_number"])
            it0.setData(Qt.UserRole, inv["id"])
            self.tbl_history.setItem(idx, 0, it0)
            self.tbl_history.setItem(idx, 1, QTableWidgetItem(fmt_date(inv["date"])))
            inv_time = inv.get("display_time") or self.sales_repo.extract_invoice_time(inv)
            self.tbl_history.setItem(idx, 2, QTableWidgetItem(inv_time))
            self.tbl_history.setItem(idx, 3, QTableWidgetItem(inv.get("display_customer_name") or "عميل نقدي"))
            self.tbl_history.setItem(idx, 4, QTableWidgetItem(str(inv.get("item_count", 1))))
            self.tbl_history.setItem(idx, 5, QTableWidgetItem(f"{float(inv.get('display_subtotal', inv['subtotal'])):.2f}"))
            disc_txt = inv.get("discount_display") or self.sales_repo.format_discount_display(inv)
            if float(inv.get("returned_total") or 0.0) > 0:
                disc_txt = f"{float(inv.get('display_discount') or 0.0):.2f}"
            self.tbl_history.setItem(idx, 6, QTableWidgetItem(disc_txt))
            self.tbl_history.setItem(idx, 7, QTableWidgetItem(f"{float(inv.get('display_total', inv['total'])):.2f}"))
            self.tbl_history.setItem(idx, 8, QTableWidgetItem(format_cell_money(inv['paid_amount'])))
            rem = float(inv.get("display_remaining_amount", inv["remaining_amount"]))
            rem_item = QTableWidgetItem(
                format_cell_money(rem) if rem >= 0 else f"رصيد {format_cell_money(abs(rem))}"
            )
            if rem > 0:
                rem_item.setForeground(QBrush(QColor("#dc2626")))
                rem_item.setFont(QFont("Segoe UI", 9, QFont.Bold))
            elif rem < 0:
                rem_item.setForeground(QBrush(QColor("#15803d")))
                rem_item.setFont(QFont("Segoe UI", 9, QFont.Bold))
            self.tbl_history.setItem(idx, 9, rem_item)

    def _filter_products_by_search(self):
        query = self.inp_product_search.text().strip() if hasattr(self, "inp_product_search") else ""
        current_prod = self.cmb_product.currentData()
        current_id = current_prod.get("id") if current_prod else None

        self.cmb_product.blockSignals(True)
        self.cmb_product.clear()
        for p in self.products_cache:
            if not query or matches_arabic_query(
                query,
                p.get("name"),
                p.get("code"),
                p.get("barcode"),
                p.get("active_ingredient"),
                p.get("category_name"),
            ):
                avail = float(p.get("available_quantity", 0))
                self.cmb_product.addItem(f"{p['name']} [{p['code']}] (متاح: {format_number(avail)})", p)

        if current_id is not None and not query:
            for i in range(self.cmb_product.count()):
                item_p = self.cmb_product.itemData(i)
                if item_p and item_p.get("id") == current_id:
                    self.cmb_product.setCurrentIndex(i)
                    break

        self.cmb_product.blockSignals(False)
        self._on_product_selected()

    def _on_product_selected(self):
        prod = self.cmb_product.currentData()
        if not prod:
            self.lbl_avail_badge.setText("المتاح: 0")
            return
        avail = float(prod.get("available_quantity", 0.0))
        unit_name = prod.get("unit_name") or "عبوة"
        self.lbl_avail_badge.setText(f"المتاح: {format_number(avail)}")
        self.spn_price.setValue(float(prod.get("selling_price", 0.0)))

        # Populate unit selector with product's default unit first
        self.cmb_unit.blockSignals(True)
        self.cmb_unit.clear()
        self.cmb_unit.addItem(unit_name)
        for u in self.units_cache:
            if u["name"] != unit_name:
                self.cmb_unit.addItem(u["name"])
        self.cmb_unit.blockSignals(False)

    def _open_quick_customer_dialog(self):
        dlg = CustomerDialog(parent=self.window())
        if dlg.exec() == QDialog.Accepted:
            self.inp_customer_search.clear()  # a new customer must show up in the list
            self.refresh_data()
            if dlg.saved_customer_id:
                idx = self.cmb_customer.findData(dlg.saved_customer_id)
                if idx >= 0:
                    self.cmb_customer.setCurrentIndex(idx)

    def add_to_cart(self):
        prod = self.cmb_product.currentData()
        if not prod:
            QMessageBox.warning(self, "تنبيه", "يرجى اختيار صنف أولاً لإضافته إلى الفاتورة.")
            return

        qty = float(self.spn_qty.value())
        if qty <= 0:
            QMessageBox.warning(self, "تنبيه", "يرجى إدخال كمية صحيحة أكبر من صفر.")
            return

        avail = float(prod.get("available_quantity", 0.0))
        unit_name = self.cmb_unit.currentText().strip() or prod.get("unit_name") or "عبوة"
        price = float(self.spn_price.value())

        # Total quantity of this product across all rows in cart
        already_in_cart = sum(item["quantity"] for item in self.cart_items if item["product_id"] == prod["id"])
        if qty + already_in_cart > avail:
            QMessageBox.warning(
                self,
                "الكمية غير كافية في المخزن",
                f"الكمية المطلوبة ({format_number(qty + already_in_cart)}) أكبر من الرصيد المتاح الصالح للبيع ({format_number(avail)}) للصنف:\n{prod['name']}"
            )
            return

        # Merge if same product_id and unit_name already exist in cart
        merged = False
        for item in self.cart_items:
            if item["product_id"] == prod["id"] and item["unit_name"] == unit_name:
                item["quantity"] += qty
                item["unit_price"] = price
                item["total_price"] = item["quantity"] * item["unit_price"]
                merged = True
                break

        if not merged:
            self.cart_items.append({
                "product_id": prod["id"],
                "product_code": prod["code"],
                "product_name": prod["name"],
                "unit_name": unit_name,
                "quantity": qty,
                "unit_price": price,
                "total_price": qty * price,
                "max_available": avail,
            })

        self._refresh_cart_table()

        # Reset item entry controls for adding next item smoothly
        self.spn_qty.setValue(1.0)
        if self.inp_product_search.text():
            self.inp_product_search.clear()
        self.inp_product_search.setFocus()

    def update_cart_item_quantity(self, row_index: int, new_qty: float) -> bool:
        """Updates the quantity of a line item in the cart with stock validation."""
        if not (0 <= row_index < len(self.cart_items)):
            return False
        if new_qty <= 0:
            return False

        item = self.cart_items[row_index]
        prod_id = item["product_id"]

        # Find max available stock for this product
        max_avail = float(item.get("max_available", 0.0))
        for p in self.products_cache:
            if p["id"] == prod_id:
                max_avail = float(p.get("available_quantity", max_avail))
                break

        other_rows_qty = sum(
            x["quantity"] for i, x in enumerate(self.cart_items)
            if i != row_index and x["product_id"] == prod_id
        )
        if new_qty + other_rows_qty > max_avail:
            QMessageBox.warning(
                self,
                "الكمية غير متوفرة",
                f"الكمية المطلوبة ({format_number(new_qty + other_rows_qty)}) تتجاوز المتاح بالمخزن ({format_number(max_avail)}) للصنف:\n{item['product_name']}"
            )
            self._refresh_cart_table()
            return False

        item["quantity"] = float(new_qty)
        item["total_price"] = item["quantity"] * float(item["unit_price"])
        self._refresh_cart_table()
        return True

    def remove_cart_item_at(self, row_index: int):
        if 0 <= row_index < len(self.cart_items):
            self.cart_items.pop(row_index)
            self._refresh_cart_table()

    def remove_selected_cart_item(self):
        row = self.tbl_cart.currentRow()
        if 0 <= row < len(self.cart_items):
            self.remove_cart_item_at(row)
        else:
            QMessageBox.information(self, "تنبيه", "يرجى تحديد البند المراد حذفه من جدول الفاتورة.")

    def cancel_invoice(self):
        """Clears the current unsaved invoice cleanly."""
        self.cart_items.clear()
        self.spn_discount.setValue(0.0)
        self.inp_notes.clear()
        self._paid_manually_edited = False
        self._last_manual_paid = None
        self.cmb_customer.setCurrentIndex(0)
        self.cmb_payment_type.setCurrentIndex(0)
        self.spn_qty.setValue(1.0)
        self.inp_product_search.clear()
        self._refresh_cart_table()

    def _refresh_cart_table(self):
        self.tbl_cart.setRowCount(len(self.cart_items))
        for idx, item in enumerate(self.cart_items):
            self.tbl_cart.setItem(idx, 0, QTableWidgetItem(str(idx + 1)))
            self.tbl_cart.setItem(idx, 1, QTableWidgetItem(str(item["product_code"])))
            self.tbl_cart.setItem(idx, 2, QTableWidgetItem(str(item["product_name"])))

            # Backing item for text reading + inline QDoubleSpinBox for interactive quantity change
            qty_item = QTableWidgetItem(format_number(item["quantity"]))
            self.tbl_cart.setItem(idx, 3, qty_item)

            spn_row_qty = QDoubleSpinBox()
            spn_row_qty.setRange(0.1, 100000.0)
            spn_row_qty.setDecimals(1)
            spn_row_qty.setSingleStep(1.0)
            spn_row_qty.setValue(float(item["quantity"]))
            spn_row_qty.setStyleSheet("background-color: #fffbeb; font-weight: bold;")
            spn_row_qty.valueChanged.connect(lambda val, r=idx: self._on_inline_qty_changed(r, val))
            self.tbl_cart.setCellWidget(idx, 3, spn_row_qty)

            self.tbl_cart.setItem(idx, 4, QTableWidgetItem(f"{float(item['unit_price']):.2f}"))
            tot_item = QTableWidgetItem(f"{float(item['total_price']):.2f}")
            tot_item.setFont(QFont("Segoe UI", 9, QFont.Bold))
            self.tbl_cart.setItem(idx, 5, tot_item)

            btn_del = QPushButton("✕ حذف")
            btn_del.setCursor(Qt.PointingHandCursor)
            btn_del.setStyleSheet(
                "background-color: #fee2e2; color: #dc2626; font-weight: bold; border: 1px solid #fca5a5; border-radius: 3px; padding: 2px 6px;"
            )
            btn_del.clicked.connect(lambda _, r=idx: self.remove_cart_item_at(r))
            self.tbl_cart.setCellWidget(idx, 6, btn_del)

        self._recalculate_totals()

    def _on_inline_qty_changed(self, row_index: int, new_val: float):
        if not (0 <= row_index < len(self.cart_items)):
            return
        item = self.cart_items[row_index]
        prod_id = item["product_id"]
        max_avail = float(item.get("max_available", 100000.0))
        for p in self.products_cache:
            if p["id"] == prod_id:
                max_avail = float(p.get("available_quantity", max_avail))
                break

        other_qty = sum(
            x["quantity"] for i, x in enumerate(self.cart_items)
            if i != row_index and x["product_id"] == prod_id
        )
        if new_val + other_qty > max_avail:
            spn = self.tbl_cart.cellWidget(row_index, 3)
            if spn:
                spn.blockSignals(True)
                spn.setValue(float(item["quantity"]))
                spn.blockSignals(False)
            QMessageBox.warning(
                self,
                "الكمية غير متوفرة",
                f"الكمية المطلوبة تتجاوز الرصيد المتاح ({format_number(max_avail)}) للصنف:\n{item['product_name']}"
            )
            return

        item["quantity"] = float(new_val)
        item["total_price"] = item["quantity"] * float(item["unit_price"])
        if self.tbl_cart.item(row_index, 3):
            self.tbl_cart.item(row_index, 3).setText(format_number(item["quantity"]))
        if self.tbl_cart.item(row_index, 5):
            self.tbl_cart.item(row_index, 5).setText(f"{item['total_price']:.2f}")
        self._recalculate_totals()

    def _get_current_discount_and_net(self) -> tuple[float, float, float, float]:
        """Returns (subtotal, discount_percent, discount_amount, net_total)."""
        subtotal = round(sum(float(i["total_price"]) for i in self.cart_items), 2)
        disc_pct = max(0.0, min(100.0, float(self.spn_discount.value() or 0.0)))
        disc_amount, net = self.sales_repo.calculate_percentage_discount(subtotal, disc_pct)
        return subtotal, disc_pct, disc_amount, net

    def _on_payment_type_changed(self, pay_type: str):
        if self._updating_totals:
            return
        _, _, _, net = self._get_current_discount_and_net()
        self._updating_totals = True
        if pay_type == "نقدي":
            self._paid_manually_edited = False
            self.spn_paid.setValue(net)
        elif pay_type == "آجل":
            self._paid_manually_edited = False
            self.spn_paid.setValue(0.0)
        elif pay_type == "دفع جزئي":
            if self._last_manual_paid is not None and 0.0 < self._last_manual_paid < net:
                self.spn_paid.setValue(self._last_manual_paid)
            self._paid_manually_edited = True
        self._updating_totals = False
        self._update_remaining_label()

    def _on_paid_amount_changed(self, val: float):
        if self._updating_totals:
            return
        _, _, _, net = self._get_current_discount_and_net()
        pay_type = self.cmb_payment_type.currentText()
        if abs(val - net) > 1e-6:
            self._paid_manually_edited = True
            if val > 0.0:
                self._last_manual_paid = val
        else:
            if pay_type == "نقدي":
                self._paid_manually_edited = False
        self._update_remaining_label()

    def _recalculate_totals(self):
        self._updating_totals = True
        subtotal, disc_pct, disc_amount, net = self._get_current_discount_and_net()

        self.lbl_items_count.setText(f"عدد البنود: {len(self.cart_items)}")
        subtotal_txt = f"الإجمالي الفرعي: {subtotal:,.2f} ج.م"
        self.lbl_subtotal.setText(subtotal_txt)
        fm_sub = self.lbl_subtotal.fontMetrics()
        self.lbl_subtotal.setMinimumWidth(max(160, fm_sub.horizontalAdvance(subtotal_txt) + 26))

        disc_txt = f"قيمة الخصم: {disc_amount:,.2f} ج.م ({disc_pct:g}%)"
        self.lbl_discount_amount.setText(disc_txt)
        fm_disc = self.lbl_discount_amount.fontMetrics()
        self.lbl_discount_amount.setMinimumWidth(max(170, fm_disc.horizontalAdvance(disc_txt) + 26))

        net_txt = f"الإجمالي الصافي: {net:,.2f} جنيه"
        self.lbl_total.setText(net_txt)
        fm_net = self.lbl_total.fontMetrics()
        self.lbl_total.setMinimumWidth(max(185, fm_net.horizontalAdvance(net_txt) + 30))

        pay_type = self.cmb_payment_type.currentText()
        if pay_type == "نقدي":
            if not self._paid_manually_edited:
                self.spn_paid.setValue(net)
            else:
                if self.spn_paid.value() > net:
                    self.spn_paid.setValue(net)
        elif pay_type == "آجل":
            if not self._paid_manually_edited:
                self.spn_paid.setValue(0.0)
            else:
                if self.spn_paid.value() > net:
                    self.spn_paid.setValue(net)
        elif pay_type == "دفع جزئي":
            if self.spn_paid.value() > net:
                self.spn_paid.setValue(net)

        self._updating_totals = False
        self._update_remaining_label()

    def _update_remaining_label(self):
        _, _, _, net = self._get_current_discount_and_net()
        paid = float(self.spn_paid.value() or 0.0)
        cust_id = self.cmb_customer.currentData() if hasattr(self, "cmb_customer") else None

        cust_credit = 0.0
        if cust_id:
            cust = self.cust_repo.get_customer_by_id(cust_id)
            if cust and float(cust.get("balance") or 0.0) < -1e-6:
                cust_credit = abs(float(cust["balance"]))

        if paid > net + 1e-6:
            overpaid = round(paid - net, 2)
            rem_txt = f"فائض / رصيد للعميل: {overpaid:,.2f} ج.م"
            self.lbl_remaining.setStyleSheet(
                "background-color: #dcfce7; color: #166534; font-weight: bold; padding: 4px 10px; border-radius: 4px; border: 1px solid #86efac;"
            )
        else:
            credit_applied = min(cust_credit, max(0.0, round(net - paid, 2)))
            remaining = max(0.0, round(net - paid - credit_applied, 2))
            if credit_applied > 0:
                rem_txt = f"المتبقي بعد خصم الرصيد: {remaining:,.2f} ج.م (خصم {credit_applied:,.2f})"
                self.lbl_remaining.setStyleSheet(
                    "background-color: #fee2e2; color: #991b1b; font-weight: bold; padding: 4px 10px; border-radius: 4px; border: 1px solid #fca5a5;"
                )
            elif remaining > 1e-6:
                rem_txt = f"المتبقي (آجل): {remaining:,.2f} ج.م"
                self.lbl_remaining.setStyleSheet(
                    "background-color: #fee2e2; color: #991b1b; font-weight: bold; padding: 4px 10px; border-radius: 4px; border: 1px solid #fca5a5;"
                )
            else:
                rem_txt = "المتبقي (آجل): 0.00 ج.م"
                self.lbl_remaining.setStyleSheet(
                    "background-color: #f1f5f9; color: #334155; font-weight: bold; padding: 4px 10px; border-radius: 4px; border: 1px solid #D9E3EF;"
                )

        self.lbl_remaining.setText(rem_txt)
        fm_rem = self.lbl_remaining.fontMetrics()
        self.lbl_remaining.setMinimumWidth(max(160, fm_rem.horizontalAdvance(rem_txt) + 26))

    def complete_sale(self, print_after: bool = False):
        if self._is_saving:
            return
        if not self.cart_items:
            QMessageBox.warning(self, "تنبيه", "الفاتورة فارغة! يرجى إضافة صنف واحد على الأقل.")
            return

        subtotal, disc_pct, disc_amount, total = self._get_current_discount_and_net()
        paid = float(self.spn_paid.value() or 0.0)
        cust_id = self.cmb_customer.currentData()
        cust_name = self.cmb_customer.currentText().split("(")[0].strip()

        # Check existing customer credit balance
        cust_credit = 0.0
        if cust_id:
            cust = self.cust_repo.get_customer_by_id(cust_id)
            if cust and float(cust.get("balance") or 0.0) < -1e-6:
                cust_credit = abs(float(cust["balance"]))

        credit_applied = min(cust_credit, max(0.0, round(total - paid, 2)))
        effective_paid = round(paid + credit_applied, 2)
        remaining = max(0.0, round(total - effective_paid, 2))

        if remaining > 0.001 and cust_id is None:
            QMessageBox.warning(
                self,
                "تنبيه البيع الآجل",
                "في حالة البيع الآجل أو الدفع الجزئي يجب اختيار عميل مسجل لتسجيل المديونية عليه."
            )
            return

        if remaining <= 0.001:
            payment_type = "نقدي"
        elif effective_paid <= 0.001:
            payment_type = "آجل"
        else:
            payment_type = "جزئي"

        self._is_saving = True
        try:
            commit_time = datetime.now().strftime("%H:%M:%S")
            inv_id, inv_no = self.sales_repo.create_sale({
                "invoice_number": self.inp_inv_no.text().strip(),
                "date": self.dt_inv_date.date().toString("yyyy-MM-dd"),
                "invoice_time": commit_time,
                "customer_id": cust_id,
                "customer_name": cust_name,
                "subtotal": subtotal,
                "discount_type": "PERCENT",
                "discount_percent": disc_pct,
                "discount": disc_amount,
                "total": total,
                "paid_amount": paid,
                "payment_type": payment_type,
                "notes": self.inp_notes.text().strip(),
            }, self.cart_items)

            self.cancel_invoice()
            self.refresh_data()
            self.sale_completed.emit()

            if print_after:
                self.print_invoice_by_id(inv_id)
            else:
                # Offer the thermal receipt right where the invoice is created,
                # through the same ReceiptPrintService path as the history screen.
                saved_lines = len(self.sales_repo.get_sale_by_id(inv_id).get("lines", []))
                box = QMessageBox(self)
                box.setWindowTitle("تم حفظ الفاتورة")
                box.setText(
                    f"تم إصدار فاتورة المبيعات رقم {inv_no} ({saved_lines} أصناف) "
                    "وخصم الكميات من المخزون بنجاح!"
                )
                btn_receipt = box.addButton("🧾 إيصال حراري", QMessageBox.ActionRole)
                box.addButton("تم", QMessageBox.AcceptRole)
                box.exec()
                if box.clickedButton() is btn_receipt:
                    self.print_receipt_by_id(inv_id)
        except Exception as e:
            QMessageBox.critical(self, "خطأ في حفظ الفاتورة", str(e))
        finally:
            self._is_saving = False

    def generate_invoice_html(self, inv: dict) -> str:
        """
        Generates clean, professional A4-printable Arabic RTL HTML for a saved sales invoice
        using the centralized InvoiceRenderService template architecture.
        """
        from services.invoice_render_service import InvoiceRenderService
        return InvoiceRenderService().render_sales_invoice(inv)

    def open_saved_invoice_by_id(self, inv_id: int):
        """
        Requirement 6:
        Opens a saved sales invoice in SalesInvoiceViewDialog using its exact historical values.
        """
        inv = self.sales_repo.get_sale_by_id(inv_id)
        if not inv:
            QMessageBox.warning(self, "تنبيه", "تعذر العثور على بيانات الفاتورة المحددة.")
            return None
        dlg = SalesInvoiceViewDialog(inv, self.generate_invoice_html, parent=self.window())
        dlg.return_recorded.connect(self._on_return_recorded)
        dlg.exec()
        return dlg

    def open_selected_saved_invoice(self):
        row = self.tbl_history.currentRow()
        if row < 0:
            QMessageBox.information(self, "تنبيه", "يرجى اختيار فاتورة من سجل الفواتير لعرضها.")
            return None
        item = self.tbl_history.item(row, 0)
        if not item:
            return None
        inv_id = item.data(Qt.UserRole)
        return self.open_saved_invoice_by_id(inv_id)

    def open_sales_return_dialog(self, preselect_invoice_id: int = None):
        dlg = SalesReturnDialog(parent=self.window(), preselect_invoice_id=preselect_invoice_id)
        if dlg.exec() == QDialog.Accepted:
            self._on_return_recorded()
            settlement_text = describe_return_settlement(dlg.settlement)
            message = f"تم تسجيل مرتجع المبيعات رقم {dlg.saved_return_number} وتحديث المخزون وسجل الحركات بنجاح."
            if settlement_text:
                message += f"\n{settlement_text}"
            QMessageBox.information(self, "تم تسجيل المرتجع", message)
            return dlg.saved_return_id
        return None

    def open_return_for_selected_invoice(self):
        row = self.tbl_history.currentRow()
        inv_id = None
        if row >= 0 and self.tbl_history.item(row, 0):
            inv_id = self.tbl_history.item(row, 0).data(Qt.UserRole)
        return self.open_sales_return_dialog(preselect_invoice_id=inv_id)

    def _on_return_recorded(self):
        self.refresh_data()
        self.sale_completed.emit()

    def print_invoice_by_id(self, inv_id: int):
        inv = self.sales_repo.get_sale_by_id(inv_id)
        if not inv:
            return
        html = self.generate_invoice_html(inv)
        printer = QPrinter(QPrinter.HighResolution)
        page_layout = QPageLayout(
            QPageSize(QPageSize.A4),
            QPageLayout.Portrait,
            QMarginsF(12, 12, 12, 12),
            QPageLayout.Millimeter,
        )
        printer.setPageLayout(page_layout)
        dlg = QPrintDialog(printer, self)
        if dlg.exec() == QPrintDialog.Accepted:
            from services.invoice_render_service import InvoiceRenderService
            InvoiceRenderService().render_to_printer(html, printer)

    def print_selected_invoice(self):
        row = self.tbl_history.currentRow()
        if row < 0:
            QMessageBox.information(self, "تنبيه", "يرجى اختيار فاتورة من سجل الفواتير لطباعتها.")
            return
        inv_id = self.tbl_history.item(row, 0).data(Qt.UserRole)
        self.print_invoice_by_id(inv_id)

    def print_receipt_by_id(self, inv_id: int):
        """Opens the thermal receipt preview (58 mm / 80 mm) for a saved invoice."""
        inv = self.sales_repo.get_sale_by_id(inv_id)
        if not inv:
            QMessageBox.warning(self, "تنبيه", "تعذر العثور على بيانات الفاتورة المحددة.")
            return None
        try:
            from ui.dialogs.receipt_preview_dialog import ReceiptPreviewDialog
            dlg = ReceiptPreviewDialog(inv, parent=self.window())
            dlg.exec()
            return dlg
        except Exception as e:
            QMessageBox.critical(self, "خطأ في الطباعة", f"تعذر فتح معاينة الإيصال الحراري:\n{str(e)}")
            return None

    def print_receipt_selected(self):
        row = self.tbl_history.currentRow()
        if row < 0:
            QMessageBox.information(self, "تنبيه", "يرجى اختيار فاتورة من سجل الفواتير لطباعة إيصالها.")
            return
        item = self.tbl_history.item(row, 0)
        if not item:
            return
        inv_id = item.data(Qt.UserRole)
        if inv_id:
            self.print_receipt_by_id(int(inv_id))



