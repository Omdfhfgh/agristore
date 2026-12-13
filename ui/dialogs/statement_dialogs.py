"""
Customer and Supplier Statement Dialogs for AgriStore (المخزن)
Provides invoice/purchase history tables with double-click HTML viewing,
and chronological statements of account (كشوف حساب) with date range filtering,
printable layouts, and vector PDF exports.
"""
from datetime import datetime, date
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTabWidget, QWidget, QLabel,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView, QDateEdit,
    QFrame, QMessageBox, QAbstractItemView
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QFont, QColor, QBrush

from database.repositories.finance_repos import CustomerRepository, SupplierRepository
from database.repositories.sales_repo import SalesRepository
from database.repositories.purchase_repo import PurchaseRepository
from services.invoice_render_service import InvoiceRenderService
from ui.dialogs.invoice_viewer_dialog import InvoiceViewerDialog
from utils.icon_loader import format_number
from utils.date_format import fmt_date
from utils.icon_loader import format_cell_money


class CustomerStatementDialog(QDialog):
    def __init__(self, customer_id: int, parent=None):
        super().__init__(parent)
        self.customer_id = customer_id
        self.cust_repo = CustomerRepository()
        self.sales_repo = SalesRepository()
        self.render_service = InvoiceRenderService()

        self.customer = self.cust_repo.get_customer_by_id(customer_id)
        if not self.customer:
            QMessageBox.critical(self, "خطأ", "بيانات العميل غير موجودة.")
            self.reject()
            return

        self.setWindowTitle(f"كشف حساب وفواتير العميل — {self.customer['name']}")
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(1000, 680)

        self._build_ui()
        self.load_invoices()
        self.load_ledger()

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(14, 14, 14, 14)
        main_layout.setSpacing(10)

        # 1. Header Card with Customer Info
        header_frame = QFrame()
        header_frame.setStyleSheet("""
            QFrame {
                background-color: #F8FAFC;
                border: 1px solid #CBD5E1;
                border-radius: 8px;
            }
        """)
        h_layout = QHBoxLayout(header_frame)
        h_layout.setContentsMargins(14, 10, 14, 10)
        h_layout.setSpacing(16)

        c_name = self.customer.get("name", "")
        c_code = self.customer.get("code") or f"CUST-{self.customer['id']:03d}"
        c_phone = self.customer.get("phone") or "لا يوجد"
        c_balance = float(self.customer.get("balance") or 0.0)

        lbl_info = QLabel(f"<b>العميل:</b> {c_name} &nbsp;|&nbsp; <b>الكود:</b> {c_code} &nbsp;|&nbsp; <b>الهاتف:</b> {c_phone}")
        lbl_info.setStyleSheet("font-size: 10pt; color: #1E293B;")
        h_layout.addWidget(lbl_info, 1)

        bal_color = "#DC2626" if c_balance > 0 else ("#16A34A" if c_balance < 0 else "#475569")
        bal_text = f"الرصيد الحالي: {format_number(c_balance)} ج.م"
        if c_balance > 0:
            bal_text += " (مدين / عليه دين)"
        elif c_balance < 0:
            bal_text += " (دائن / له رصيد مسدد زيادة)"
        else:
            bal_text += " (خالص / الحساب مصفر)"

        lbl_bal = QLabel(bal_text)
        lbl_bal.setStyleSheet(f"font-size: 10pt; font-weight: bold; color: {bal_color}; padding: 4px 10px; background-color: #FFFFFF; border-radius: 6px; border: 1px solid #CBD5E1;")
        h_layout.addWidget(lbl_bal)

        main_layout.addWidget(header_frame)

        # 2. Tab Widget
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #CBD5E1; background: #FFFFFF; border-radius: 6px; }
            QTabBar::tab { font-weight: bold; padding: 8px 18px; min-width: 130px; font-size: 9pt; }
            QTabBar::tab:selected { background: #FFFFFF; border-bottom: 2px solid #1685E5; color: #1685E5; }
        """)

        # Tab 1: Invoices History
        tab_inv = QWidget()
        tab_inv_layout = QVBoxLayout(tab_inv)
        tab_inv_layout.setContentsMargins(10, 10, 10, 10)
        tab_inv_layout.setSpacing(8)

        inv_bar = QHBoxLayout()
        lbl_inv_hint = QLabel("💡 انقر نقراً مزدوجاً على أي فاتورة لعرض التفاصيل الأصلية وطباعتها أو تصديرها إلى PDF")
        lbl_inv_hint.setStyleSheet("color: #64748B; font-size: 8.5pt;")
        inv_bar.addWidget(lbl_inv_hint, 1)

        btn_view_inv = QPushButton("📄 عرض الفاتورة المحددة")
        btn_view_inv.setCursor(Qt.PointingHandCursor)
        btn_view_inv.setFixedHeight(30)
        btn_view_inv.setStyleSheet("background-color: #1685E5; color: #FFFFFF; font-weight: bold; border-radius: 4px; padding: 0 12px; border: none;")
        btn_view_inv.clicked.connect(self.on_view_selected_invoice)
        inv_bar.addWidget(btn_view_inv)

        tab_inv_layout.addLayout(inv_bar)

        self.tbl_invoices = QTableWidget()
        self.tbl_invoices.setColumnCount(9)
        self.tbl_invoices.setHorizontalHeaderLabels([
            "رقم الفاتورة", "التاريخ", "وقت المعاملة", "إجمالي الفاتورة",
            "الخصم", "المدفوع", "المتبقي", "طريقة الدفع", "الحالة"
        ])
        self.tbl_invoices.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_invoices.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_invoices.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_invoices.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_invoices.doubleClicked.connect(self.on_view_selected_invoice)
        tab_inv_layout.addWidget(self.tbl_invoices, 1)

        self.tabs.addTab(tab_inv, "📋 سجل فواتير المبيعات")

        # Tab 2: Chronological Account Statement
        tab_ledger = QWidget()
        tab_ledger_layout = QVBoxLayout(tab_ledger)
        tab_ledger_layout.setContentsMargins(10, 10, 10, 10)
        tab_ledger_layout.setSpacing(8)

        # Filter bar
        filter_bar = QHBoxLayout()
        filter_bar.setSpacing(8)

        filter_bar.addWidget(QLabel("من تاريخ:"))
        self.dt_from = QDateEdit()
        self.dt_from.setCalendarPopup(True)
        self.dt_from.setDate(QDate(date.today().year, 1, 1))
        filter_bar.addWidget(self.dt_from)

        filter_bar.addWidget(QLabel("إلى تاريخ:"))
        self.dt_to = QDateEdit()
        self.dt_to.setCalendarPopup(True)
        self.dt_to.setDate(QDate.currentDate())
        filter_bar.addWidget(self.dt_to)

        btn_filter = QPushButton("🔍 تصفية")
        btn_filter.setCursor(Qt.PointingHandCursor)
        btn_filter.setStyleSheet("background-color: #0284C7; color: #FFFFFF; font-weight: bold; border-radius: 4px; padding: 4px 12px; border: none;")
        btn_filter.clicked.connect(self.load_ledger)
        filter_bar.addWidget(btn_filter)

        btn_all = QPushButton("عرض كل الحركات")
        btn_all.setCursor(Qt.PointingHandCursor)
        btn_all.setStyleSheet("background-color: #F1F5F9; color: #334155; font-weight: bold; border-radius: 4px; padding: 4px 12px; border: 1px solid #CBD5E1;")
        btn_all.clicked.connect(self.on_show_all_ledger)
        filter_bar.addWidget(btn_all)

        filter_bar.addStretch(1)

        btn_print = QPushButton("🖨️ طباعة كشف الحساب")
        btn_print.setCursor(Qt.PointingHandCursor)
        btn_print.setStyleSheet("background-color: #10B981; color: #FFFFFF; font-weight: bold; border-radius: 4px; padding: 5px 14px; border: none;")
        btn_print.clicked.connect(self.on_print_statement)
        filter_bar.addWidget(btn_print)

        tab_ledger_layout.addLayout(filter_bar)

        self.tbl_ledger = QTableWidget()
        self.tbl_ledger.setColumnCount(8)
        self.tbl_ledger.setHorizontalHeaderLabels([
            "م", "التاريخ والوقت", "نوع الحركة", "رقم المرجع",
            "البيان / ملاحظات", "مدين (مبيعات)", "دائن (مسدد / مرتجع)", "الرصيد المستحق"
        ])
        self.tbl_ledger.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_ledger.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_ledger.setSelectionBehavior(QAbstractItemView.SelectRows)
        tab_ledger_layout.addWidget(self.tbl_ledger, 1)

        # Summary Row
        summary_frame = QFrame()
        summary_frame.setStyleSheet("background-color: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 6px;")
        s_layout = QHBoxLayout(summary_frame)
        s_layout.setContentsMargins(12, 6, 12, 6)

        self.lbl_sum_debit = QLabel("إجمالي المبيعات: 0.00 ج.م")
        self.lbl_sum_debit.setStyleSheet("font-weight: bold; color: #DC2626;")
        self.lbl_sum_credit = QLabel("إجمالي المسدد: 0.00 ج.م")
        self.lbl_sum_credit.setStyleSheet("font-weight: bold; color: #16A34A;")
        self.lbl_sum_final = QLabel("صافي الرصيد: 0.00 ج.م")
        self.lbl_sum_final.setStyleSheet("font-weight: bold; color: #1E293B;")

        s_layout.addWidget(self.lbl_sum_debit)
        s_layout.addWidget(self.lbl_sum_credit)
        s_layout.addStretch(1)
        s_layout.addWidget(self.lbl_sum_final)

        tab_ledger_layout.addWidget(summary_frame)
        self.tabs.addTab(tab_ledger, "📊 كشف الحساب التفصيلي")

        main_layout.addWidget(self.tabs, 1)

        # Bottom Close Button
        b_bar = QHBoxLayout()
        b_bar.addStretch(1)
        btn_close = QPushButton("إغلاق")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFixedWidth(100)
        btn_close.setFixedHeight(32)
        btn_close.setStyleSheet("background-color: #64748B; color: #FFFFFF; font-weight: bold; border-radius: 4px; border: none;")
        btn_close.clicked.connect(self.accept)
        b_bar.addWidget(btn_close)
        main_layout.addLayout(b_bar)

    def load_invoices(self):
        invoices = self.cust_repo.get_customer_invoices(self.customer_id)
        self.tbl_invoices.setRowCount(len(invoices))

        font_bold = QFont("Segoe UI", 8.5, QFont.Bold)
        font_reg = QFont("Segoe UI", 8.5, QFont.Normal)

        for row, inv in enumerate(invoices):
            # 0. Invoice Number
            it_num = QTableWidgetItem(str(inv.get("invoice_number", "-")))
            it_num.setData(Qt.UserRole, inv["id"])
            it_num.setTextAlignment(Qt.AlignCenter)
            it_num.setFont(font_bold)
            self.tbl_invoices.setItem(row, 0, it_num)

            # 1. Date
            it_date = QTableWidgetItem(fmt_date(inv.get("date")))
            it_date.setTextAlignment(Qt.AlignCenter)
            it_date.setFont(font_reg)
            self.tbl_invoices.setItem(row, 1, it_date)

            # 2. Time
            it_time = QTableWidgetItem(str(inv.get("display_time") or "-"))
            it_time.setTextAlignment(Qt.AlignCenter)
            it_time.setFont(font_reg)
            self.tbl_invoices.setItem(row, 2, it_time)

            # 3. Total
            tot = float(inv.get("total") or 0.0)
            it_tot = QTableWidgetItem(format_number(tot))
            it_tot.setTextAlignment(Qt.AlignCenter)
            it_tot.setFont(font_bold)
            self.tbl_invoices.setItem(row, 3, it_tot)

            # 4. Discount
            disc = float(inv.get("discount") or 0.0)
            disc_str = format_number(disc) if disc > 0 else "-"
            it_disc = QTableWidgetItem(disc_str)
            it_disc.setTextAlignment(Qt.AlignCenter)
            it_disc.setFont(font_reg)
            self.tbl_invoices.setItem(row, 4, it_disc)

            # 5. Paid
            paid = float(inv.get("paid_amount") or 0.0)
            it_paid = QTableWidgetItem(format_cell_money(paid))
            it_paid.setTextAlignment(Qt.AlignCenter)
            it_paid.setFont(font_reg)
            self.tbl_invoices.setItem(row, 5, it_paid)

            # 6. Remaining
            rem = float(inv.get("remaining_amount") or 0.0)
            it_rem = QTableWidgetItem(format_cell_money(rem))
            it_rem.setTextAlignment(Qt.AlignCenter)
            it_rem.setFont(font_bold)
            if rem > 0:
                it_rem.setForeground(QBrush(QColor("#DC2626")))
            self.tbl_invoices.setItem(row, 6, it_rem)

            # 7. Payment Type
            it_ptype = QTableWidgetItem(str(inv.get("payment_type") or "نقدي"))
            it_ptype.setTextAlignment(Qt.AlignCenter)
            it_ptype.setFont(font_reg)
            self.tbl_invoices.setItem(row, 7, it_ptype)

            # 8. Status
            status_text = "مدفوعة بالكامل" if rem <= 0.001 else "متبقي دين"
            status_color = "#16A34A" if rem <= 0.001 else "#DC2626"
            it_status = QTableWidgetItem(status_text)
            it_status.setTextAlignment(Qt.AlignCenter)
            it_status.setFont(font_bold)
            it_status.setForeground(QBrush(QColor(status_color)))
            self.tbl_invoices.setItem(row, 8, it_status)

    def load_ledger(self, start_date=None, end_date=None, show_all=False):
        if show_all:
            start_date = None
            end_date = None
        else:
            if start_date is None and hasattr(self, "dt_from"):
                start_date = self.dt_from.date().toString("yyyy-MM-dd")
            if end_date is None and hasattr(self, "dt_to"):
                end_date = self.dt_to.date().toString("yyyy-MM-dd")

        self.last_start_date = start_date
        self.last_end_date = end_date

        entries = self.cust_repo.get_customer_ledger(self.customer_id, start_date=start_date, end_date=end_date)
        self.current_ledger_entries = entries
        self.tbl_ledger.setRowCount(len(entries))

        font_bold = QFont("Segoe UI", 8.5, QFont.Bold)
        font_reg = QFont("Segoe UI", 8.5, QFont.Normal)

        tot_debit = 0.0
        tot_credit = 0.0
        final_bal = 0.0

        for row, e in enumerate(entries):
            # 0. Index
            it_idx = QTableWidgetItem(str(row + 1))
            it_idx.setTextAlignment(Qt.AlignCenter)
            it_idx.setFont(font_reg)
            self.tbl_ledger.setItem(row, 0, it_idx)

            # 1. Date & Time
            it_dt = QTableWidgetItem(fmt_date(e.get("date")))
            it_dt.setTextAlignment(Qt.AlignCenter)
            it_dt.setFont(font_reg)
            self.tbl_ledger.setItem(row, 1, it_dt)

            # 2. Type Display
            it_type = QTableWidgetItem(str(e.get("type_display", "-")))
            it_type.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_type.setFont(font_bold)
            self.tbl_ledger.setItem(row, 2, it_type)

            # 3. Reference
            it_ref = QTableWidgetItem(str(e.get("reference", "-")))
            it_ref.setTextAlignment(Qt.AlignCenter)
            it_ref.setFont(font_reg)
            self.tbl_ledger.setItem(row, 3, it_ref)

            # 4. Notes
            it_notes = QTableWidgetItem(str(e.get("notes") or "-"))
            it_notes.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_notes.setFont(font_reg)
            self.tbl_ledger.setItem(row, 4, it_notes)

            # 5. Debit
            deb = float(e.get("debit") or 0.0)
            tot_debit += deb
            it_deb = QTableWidgetItem(format_number(deb) if deb > 0 else "-")
            it_deb.setTextAlignment(Qt.AlignCenter)
            it_deb.setFont(font_bold)
            if deb > 0:
                it_deb.setForeground(QBrush(QColor("#DC2626")))
            self.tbl_ledger.setItem(row, 5, it_deb)

            # 6. Credit
            crd = float(e.get("credit") or 0.0)
            tot_credit += crd
            it_crd = QTableWidgetItem(format_number(crd) if crd > 0 else "-")
            it_crd.setTextAlignment(Qt.AlignCenter)
            it_crd.setFont(font_bold)
            if crd > 0:
                it_crd.setForeground(QBrush(QColor("#16A34A")))
            self.tbl_ledger.setItem(row, 6, it_crd)

            # 7. Balance
            bal = float(e.get("balance") or 0.0)
            final_bal = bal
            it_bal = QTableWidgetItem(format_number(bal))
            it_bal.setTextAlignment(Qt.AlignCenter)
            it_bal.setFont(font_bold)
            self.tbl_ledger.setItem(row, 7, it_bal)

        self.lbl_sum_debit.setText(f"إجمالي المبيعات: {format_number(tot_debit)} ج.م")
        self.lbl_sum_credit.setText(f"إجمالي المسدد: {format_number(tot_credit)} ج.م")
        self.lbl_sum_final.setText(f"صافي الرصيد: {format_number(final_bal)} ج.م")

    def on_show_all_ledger(self):
        self.load_ledger(show_all=True)

    def on_view_selected_invoice(self, *args):
        row = self.tbl_invoices.currentRow()
        if args and hasattr(args[0], "row"):
            row = args[0].row()

        if row < 0:
            QMessageBox.warning(self, "تنبيه", "يرجى تحديد فاتورة من القائمة أولاً.")
            return

        item = self.tbl_invoices.item(row, 0)
        if not item:
            QMessageBox.warning(self, "تنبيه", "يرجى تحديد فاتورة صالحة من القائمة.")
            return

        inv_id = item.data(Qt.UserRole)
        if not inv_id:
            QMessageBox.warning(self, "تنبيه", "تعذر تحديد معرف الفاتورة المحددة.")
            return

        try:
            sale = self.sales_repo.get_sale_by_id(inv_id)
            if not sale:
                QMessageBox.critical(self, "خطأ", f"تعذر استرجاع بيانات الفاتورة المحددة (رقم المعرف: {inv_id}).")
                return

            dlg = InvoiceViewerDialog(
                invoice_data=sale,
                is_purchase=False,
                parent=self,
                title=f"فاتورة مبيعات — {sale.get('invoice_number', '-')}"
            )
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"حدث خطأ أثناء فتح الفاتورة:\n{str(e)}")

    def on_print_statement(self):
        try:
            entries = getattr(self, "current_ledger_entries", None)
            if not entries:
                QMessageBox.warning(self, "تنبيه", "لا توجد حركات لعرضها في كشف الحساب.")
                return

            c_name = self.customer.get("name", "")
            c_code = self.customer.get("code") or f"CUST-{self.customer['id']:03d}"
            c_phone = self.customer.get("phone") or "لا يوجد"
            c_bal = float(self.customer.get("balance") or 0.0)

            date_range_str = f"من {fmt_date(self.last_start_date)} إلى {fmt_date(self.last_end_date)}" if self.last_start_date else "كافة الحركات التاريخية المسجلة"

            html_content = self.render_service.render_account_statement(
                title="كشف حساب عميل",
                party_name=c_name,
                party_code=c_code,
                party_phone=c_phone,
                date_range=date_range_str,
                ledger_entries=entries,
                current_balance=c_bal,
                is_customer=True
            )

            dlg = InvoiceViewerDialog(
                parent=self,
                html_content=html_content,
                title=f"كشف حساب العميل — {c_name}",
                default_filename=f"كشف_حساب_عميل_{c_name}.pdf"
            )
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"حدث خطأ أثناء إعداد كشف الحساب:\n{str(e)}")


class SupplierStatementDialog(QDialog):
    def __init__(self, supplier_id: int, parent=None):
        super().__init__(parent)
        self.supplier_id = supplier_id
        self.sup_repo = SupplierRepository()
        self.purchase_repo = PurchaseRepository()
        self.render_service = InvoiceRenderService()

        self.supplier = self.sup_repo.get_supplier_by_id(supplier_id)
        if not self.supplier:
            QMessageBox.critical(self, "خطأ", "بيانات المورد غير موجودة.")
            self.reject()
            return

        self.setWindowTitle(f"كشف حساب ومشتريات المورد — {self.supplier['name']}")
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(1000, 680)

        self._build_ui()
        self.load_purchases()
        self.load_ledger()

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(14, 14, 14, 14)
        main_layout.setSpacing(10)

        # 1. Header Card with Supplier Info
        header_frame = QFrame()
        header_frame.setStyleSheet("""
            QFrame {
                background-color: #F8FAFC;
                border: 1px solid #CBD5E1;
                border-radius: 8px;
            }
        """)
        h_layout = QHBoxLayout(header_frame)
        h_layout.setContentsMargins(14, 10, 14, 10)
        h_layout.setSpacing(16)

        s_name = self.supplier.get("name", "")
        s_code = self.supplier.get("code") or f"SUP-{self.supplier['id']:03d}"
        s_company = self.supplier.get("company") or ""
        s_phone = self.supplier.get("phone") or "لا يوجد"
        s_balance = float(self.supplier.get("balance") or 0.0)

        lbl_info = QLabel(f"<b>المورد:</b> {s_name} ({s_company}) &nbsp;|&nbsp; <b>الكود:</b> {s_code} &nbsp;|&nbsp; <b>الهاتف:</b> {s_phone}")
        lbl_info.setStyleSheet("font-size: 10pt; color: #1E293B;")
        h_layout.addWidget(lbl_info, 1)

        bal_color = "#DC2626" if s_balance > 0 else ("#16A34A" if s_balance < 0 else "#475569")
        bal_text = f"رصيد المورد: {format_number(s_balance)} ج.م"
        if s_balance > 0:
            bal_text += " (مستحق للمورد بذمتنا)"
        elif s_balance < 0:
            bal_text += " (رصيد مقدم للمحل)"
        else:
            bal_text += " (خالص / الحساب مصفر)"

        lbl_bal = QLabel(bal_text)
        lbl_bal.setStyleSheet(f"font-size: 10pt; font-weight: bold; color: {bal_color}; padding: 4px 10px; background-color: #FFFFFF; border-radius: 6px; border: 1px solid #CBD5E1;")
        h_layout.addWidget(lbl_bal)

        main_layout.addWidget(header_frame)

        # 2. Tab Widget
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #CBD5E1; background: #FFFFFF; border-radius: 6px; }
            QTabBar::tab { font-weight: bold; padding: 8px 18px; min-width: 130px; font-size: 9pt; }
            QTabBar::tab:selected { background: #FFFFFF; border-bottom: 2px solid #1685E5; color: #1685E5; }
        """)

        # Tab 1: Purchase History
        tab_pur = QWidget()
        tab_pur_layout = QVBoxLayout(tab_pur)
        tab_pur_layout.setContentsMargins(10, 10, 10, 10)
        tab_pur_layout.setSpacing(8)

        pur_bar = QHBoxLayout()
        lbl_pur_hint = QLabel("💡 انقر نقراً مزدوجاً على أي فاتورة لعرض تفاصيل الأصناف والتكاليف وطباعتها")
        lbl_pur_hint.setStyleSheet("color: #64748B; font-size: 8.5pt;")
        pur_bar.addWidget(lbl_pur_hint, 1)

        btn_view_pur = QPushButton("📄 عرض الفاتورة المحددة")
        btn_view_pur.setCursor(Qt.PointingHandCursor)
        btn_view_pur.setFixedHeight(30)
        btn_view_pur.setStyleSheet("background-color: #1685E5; color: #FFFFFF; font-weight: bold; border-radius: 4px; padding: 0 12px; border: none;")
        btn_view_pur.clicked.connect(self.on_view_selected_purchase)
        pur_bar.addWidget(btn_view_pur)

        tab_pur_layout.addLayout(pur_bar)

        self.tbl_purchases = QTableWidget()
        self.tbl_purchases.setColumnCount(8)
        self.tbl_purchases.setHorizontalHeaderLabels([
            "رقم الفاتورة", "تاريخ الشراء", "وقت المعاملة", "إجمالي الفاتورة",
            "الخصم", "المدفوع", "المتبقي للمورد", "ملاحظات"
        ])
        self.tbl_purchases.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_purchases.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_purchases.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_purchases.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_purchases.doubleClicked.connect(self.on_view_selected_purchase)
        tab_pur_layout.addWidget(self.tbl_purchases, 1)

        self.tabs.addTab(tab_pur, "📋 سجل فواتير المشتريات والتوريد")

        # Tab 2: Chronological Account Statement
        tab_ledger = QWidget()
        tab_ledger_layout = QVBoxLayout(tab_ledger)
        tab_ledger_layout.setContentsMargins(10, 10, 10, 10)
        tab_ledger_layout.setSpacing(8)

        filter_bar = QHBoxLayout()
        filter_bar.setSpacing(8)

        filter_bar.addWidget(QLabel("من تاريخ:"))
        self.dt_from = QDateEdit()
        self.dt_from.setCalendarPopup(True)
        self.dt_from.setDate(QDate(date.today().year, 1, 1))
        filter_bar.addWidget(self.dt_from)

        filter_bar.addWidget(QLabel("إلى تاريخ:"))
        self.dt_to = QDateEdit()
        self.dt_to.setCalendarPopup(True)
        self.dt_to.setDate(QDate.currentDate())
        filter_bar.addWidget(self.dt_to)

        btn_filter = QPushButton("🔍 تصفية")
        btn_filter.setCursor(Qt.PointingHandCursor)
        btn_filter.setStyleSheet("background-color: #0284C7; color: #FFFFFF; font-weight: bold; border-radius: 4px; padding: 4px 12px; border: none;")
        btn_filter.clicked.connect(self.load_ledger)
        filter_bar.addWidget(btn_filter)

        btn_all = QPushButton("عرض كل الحركات")
        btn_all.setCursor(Qt.PointingHandCursor)
        btn_all.setStyleSheet("background-color: #F1F5F9; color: #334155; font-weight: bold; border-radius: 4px; padding: 4px 12px; border: 1px solid #CBD5E1;")
        btn_all.clicked.connect(self.on_show_all_ledger)
        filter_bar.addWidget(btn_all)

        filter_bar.addStretch(1)

        btn_print = QPushButton("🖨️ طباعة كشف الحساب")
        btn_print.setCursor(Qt.PointingHandCursor)
        btn_print.setStyleSheet("background-color: #10B981; color: #FFFFFF; font-weight: bold; border-radius: 4px; padding: 5px 14px; border: none;")
        btn_print.clicked.connect(self.on_print_statement)
        filter_bar.addWidget(btn_print)

        tab_ledger_layout.addLayout(filter_bar)

        self.tbl_ledger = QTableWidget()
        self.tbl_ledger.setColumnCount(8)
        self.tbl_ledger.setHorizontalHeaderLabels([
            "م", "التاريخ والوقت", "نوع الحركة", "رقم المرجع",
            "البيان / ملاحظات", "مستحق للمورد (+)", "مسدد للمورد (-)", "رصيد حساب المورد"
        ])
        self.tbl_ledger.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_ledger.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_ledger.setSelectionBehavior(QAbstractItemView.SelectRows)
        tab_ledger_layout.addWidget(self.tbl_ledger, 1)

        summary_frame = QFrame()
        summary_frame.setStyleSheet("background-color: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 6px;")
        s_layout = QHBoxLayout(summary_frame)
        s_layout.setContentsMargins(12, 6, 12, 6)

        self.lbl_sum_debit = QLabel("إجمالي التوريدات: 0.00 ج.م")
        self.lbl_sum_debit.setStyleSheet("font-weight: bold; color: #DC2626;")
        self.lbl_sum_credit = QLabel("إجمالي المسدد: 0.00 ج.م")
        self.lbl_sum_credit.setStyleSheet("font-weight: bold; color: #16A34A;")
        self.lbl_sum_final = QLabel("صافي رصيد المورد: 0.00 ج.م")
        self.lbl_sum_final.setStyleSheet("font-weight: bold; color: #1E293B;")

        s_layout.addWidget(self.lbl_sum_debit)
        s_layout.addWidget(self.lbl_sum_credit)
        s_layout.addStretch(1)
        s_layout.addWidget(self.lbl_sum_final)

        tab_ledger_layout.addWidget(summary_frame)
        self.tabs.addTab(tab_ledger, "📊 كشف الحساب التفصيلي")

        main_layout.addWidget(self.tabs, 1)

        # Bottom Close Button
        b_bar = QHBoxLayout()
        b_bar.addStretch(1)
        btn_close = QPushButton("إغلاق")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFixedWidth(100)
        btn_close.setFixedHeight(32)
        btn_close.setStyleSheet("background-color: #64748B; color: #FFFFFF; font-weight: bold; border-radius: 4px; border: none;")
        btn_close.clicked.connect(self.accept)
        b_bar.addWidget(btn_close)
        main_layout.addLayout(b_bar)

    def load_purchases(self):
        purchases = self.sup_repo.get_supplier_purchases(self.supplier_id)
        self.tbl_purchases.setRowCount(len(purchases))

        font_bold = QFont("Segoe UI", 8.5, QFont.Bold)
        font_reg = QFont("Segoe UI", 8.5, QFont.Normal)

        for row, pur in enumerate(purchases):
            # 0. Invoice Number
            it_num = QTableWidgetItem(str(pur.get("invoice_number", "-")))
            it_num.setData(Qt.UserRole, pur["id"])
            it_num.setTextAlignment(Qt.AlignCenter)
            it_num.setFont(font_bold)
            self.tbl_purchases.setItem(row, 0, it_num)

            # 1. Date
            it_date = QTableWidgetItem(fmt_date(pur.get("date")))
            it_date.setTextAlignment(Qt.AlignCenter)
            it_date.setFont(font_reg)
            self.tbl_purchases.setItem(row, 1, it_date)

            # 2. Time
            it_time = QTableWidgetItem(str(pur.get("display_time") or "-"))
            it_time.setTextAlignment(Qt.AlignCenter)
            it_time.setFont(font_reg)
            self.tbl_purchases.setItem(row, 2, it_time)

            # 3. Total
            tot = float(pur.get("total") or 0.0)
            it_tot = QTableWidgetItem(format_number(tot))
            it_tot.setTextAlignment(Qt.AlignCenter)
            it_tot.setFont(font_bold)
            self.tbl_purchases.setItem(row, 3, it_tot)

            # 4. Discount
            disc = float(pur.get("discount") or 0.0)
            disc_str = format_number(disc) if disc > 0 else "-"
            it_disc = QTableWidgetItem(disc_str)
            it_disc.setTextAlignment(Qt.AlignCenter)
            it_disc.setFont(font_reg)
            self.tbl_purchases.setItem(row, 4, it_disc)

            # 5. Paid
            paid = float(pur.get("paid_amount") or 0.0)
            it_paid = QTableWidgetItem(format_number(paid))
            it_paid.setTextAlignment(Qt.AlignCenter)
            it_paid.setFont(font_reg)
            self.tbl_purchases.setItem(row, 5, it_paid)

            # 6. Remaining
            rem = float(pur.get("remaining_amount") or 0.0)
            it_rem = QTableWidgetItem(format_number(rem))
            it_rem.setTextAlignment(Qt.AlignCenter)
            it_rem.setFont(font_bold)
            if rem > 0:
                it_rem.setForeground(QBrush(QColor("#DC2626")))
            self.tbl_purchases.setItem(row, 6, it_rem)

            # 7. Notes
            it_notes = QTableWidgetItem(str(pur.get("notes") or "-"))
            it_notes.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_notes.setFont(font_reg)
            self.tbl_purchases.setItem(row, 7, it_notes)

    def load_ledger(self, start_date=None, end_date=None, show_all=False):
        if show_all:
            start_date = None
            end_date = None
        else:
            if start_date is None and hasattr(self, "dt_from"):
                start_date = self.dt_from.date().toString("yyyy-MM-dd")
            if end_date is None and hasattr(self, "dt_to"):
                end_date = self.dt_to.date().toString("yyyy-MM-dd")

        self.last_start_date = start_date
        self.last_end_date = end_date

        entries = self.sup_repo.get_supplier_ledger(self.supplier_id, start_date=start_date, end_date=end_date)
        self.current_ledger_entries = entries
        self.tbl_ledger.setRowCount(len(entries))

        font_bold = QFont("Segoe UI", 8.5, QFont.Bold)
        font_reg = QFont("Segoe UI", 8.5, QFont.Normal)

        tot_purchases = 0.0
        tot_paid = 0.0
        final_bal = 0.0

        for row, e in enumerate(entries):
            # 0. Index
            it_idx = QTableWidgetItem(str(row + 1))
            it_idx.setTextAlignment(Qt.AlignCenter)
            it_idx.setFont(font_reg)
            self.tbl_ledger.setItem(row, 0, it_idx)

            # 1. Date & Time
            it_dt = QTableWidgetItem(fmt_date(e.get("date")))
            it_dt.setTextAlignment(Qt.AlignCenter)
            it_dt.setFont(font_reg)
            self.tbl_ledger.setItem(row, 1, it_dt)

            # 2. Type Display
            it_type = QTableWidgetItem(str(e.get("type_display", "-")))
            it_type.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_type.setFont(font_bold)
            self.tbl_ledger.setItem(row, 2, it_type)

            # 3. Reference
            it_ref = QTableWidgetItem(str(e.get("reference", "-")))
            it_ref.setTextAlignment(Qt.AlignCenter)
            it_ref.setFont(font_reg)
            self.tbl_ledger.setItem(row, 3, it_ref)

            # 4. Notes
            it_notes = QTableWidgetItem(str(e.get("notes") or "-"))
            it_notes.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_notes.setFont(font_reg)
            self.tbl_ledger.setItem(row, 4, it_notes)

            # 5. Purchases (Debit to store / Credit to supplier)
            deb = float(e.get("debit") or 0.0)
            tot_purchases += deb
            it_deb = QTableWidgetItem(format_number(deb) if deb > 0 else "-")
            it_deb.setTextAlignment(Qt.AlignCenter)
            it_deb.setFont(font_bold)
            if deb > 0:
                it_deb.setForeground(QBrush(QColor("#DC2626")))
            self.tbl_ledger.setItem(row, 5, it_deb)

            # 6. Paid to Supplier (Credit to store / Debit to supplier)
            crd = float(e.get("credit") or 0.0)
            tot_paid += crd
            it_crd = QTableWidgetItem(format_number(crd) if crd > 0 else "-")
            it_crd.setTextAlignment(Qt.AlignCenter)
            it_crd.setFont(font_bold)
            if crd > 0:
                it_crd.setForeground(QBrush(QColor("#16A34A")))
            self.tbl_ledger.setItem(row, 6, it_crd)

            # 7. Balance
            bal = float(e.get("balance") or 0.0)
            final_bal = bal
            it_bal = QTableWidgetItem(format_number(bal))
            it_bal.setTextAlignment(Qt.AlignCenter)
            it_bal.setFont(font_bold)
            self.tbl_ledger.setItem(row, 7, it_bal)

        self.lbl_sum_debit.setText(f"إجمالي التوريدات: {format_number(tot_purchases)} ج.م")
        self.lbl_sum_credit.setText(f"إجمالي المسدد: {format_number(tot_paid)} ج.م")
        self.lbl_sum_final.setText(f"صافي رصيد المورد: {format_number(final_bal)} ج.م")

    def on_show_all_ledger(self):
        self.load_ledger(show_all=True)

    def on_view_selected_purchase(self, *args):
        row = self.tbl_purchases.currentRow()
        if args and hasattr(args[0], "row"):
            row = args[0].row()

        if row < 0:
            QMessageBox.warning(self, "تنبيه", "يرجى تحديد فاتورة من القائمة أولاً.")
            return

        item = self.tbl_purchases.item(row, 0)
        if not item:
            QMessageBox.warning(self, "تنبيه", "يرجى تحديد فاتورة صالحة من القائمة.")
            return

        pur_id = item.data(Qt.UserRole)
        if not pur_id:
            QMessageBox.warning(self, "تنبيه", "تعذر تحديد معرف فاتورة المشتريات المحددة.")
            return

        try:
            pur = self.purchase_repo.get_purchase_by_id(pur_id)
            if not pur:
                QMessageBox.critical(self, "خطأ", f"تعذر استرجاع بيانات فاتورة المشتريات المحددة (رقم المعرف: {pur_id}).")
                return

            dlg = InvoiceViewerDialog(
                invoice_data=pur,
                is_purchase=True,
                parent=self,
                title=f"فاتورة مشتريات — {pur.get('invoice_number', '-')}"
            )
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"حدث خطأ أثناء فتح فاتورة المشتريات:\n{str(e)}")

    def on_print_statement(self):
        try:
            entries = getattr(self, "current_ledger_entries", None)
            if not entries:
                QMessageBox.warning(self, "تنبيه", "لا توجد حركات لعرضها في كشف الحساب.")
                return

            s_name = self.supplier.get("name", "")
            s_code = self.supplier.get("code") or f"SUP-{self.supplier['id']:03d}"
            s_phone = self.supplier.get("phone") or "لا يوجد"
            s_bal = float(self.supplier.get("balance") or 0.0)

            date_range_str = f"من {self.last_start_date} إلى {self.last_end_date}" if self.last_start_date else "كافة الحركات التاريخية المسجلة"

            html_content = self.render_service.render_account_statement(
                title="كشف حساب مورد",
                party_name=s_name,
                party_code=s_code,
                party_phone=s_phone,
                date_range=date_range_str,
                ledger_entries=entries,
                current_balance=s_bal,
                is_customer=False
            )

            dlg = InvoiceViewerDialog(
                parent=self,
                html_content=html_content,
                title=f"كشف حساب المورد — {s_name}",
                default_filename=f"كشف_حساب_مورد_{s_name}.pdf"
            )
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"حدث خطأ أثناء إعداد كشف الحساب:\n{str(e)}")

