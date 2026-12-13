"""
Customers, Suppliers, Expenses, and Financial Reports Views
Provides complete accounting, debt/payable tracking, and historical profit reporting.
"""
from datetime import date
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QPushButton,
    QLineEdit, QComboBox, QDoubleSpinBox, QDateEdit, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QMessageBox, QGridLayout,
    QDialog, QFileDialog, QMenu, QStyledItemDelegate
)
from PySide6.QtCore import Qt, QDate, QPointF, QRectF, Signal
from PySide6.QtGui import QFont, QColor, QBrush, QPainter, QPen, QPixmap, QPainterPath
from database.db_manager import DatabaseManager
from database.repositories.finance_repos import CustomerRepository, SupplierRepository, ExpenseRepository
from services.report_service import ReportService
from ui.dialogs.contact_dialogs import CustomerDialog, SupplierDialog, ExpenseDialog
from ui.dialogs.statement_dialogs import CustomerStatementDialog, SupplierStatementDialog
from utils.date_format import fmt_date
from utils.icon_loader import format_currency, format_cell_money, format_cell_qty
from utils.table_utils import (
    configure_table_columns,
    adjust_table_column_widths,
    apply_readable_table_style,
)


class CustomersView(QWidget):
    data_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.repo = CustomerRepository()
        self.db = DatabaseManager.get_instance()
        self.setLayoutDirection(Qt.RightToLeft)
        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # Top Action & Search Bar
        form_frame = QFrame(self)
        form_frame.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }")
        f_lay = QHBoxLayout(form_frame)
        f_lay.setContentsMargins(8, 6, 8, 6)
        f_lay.setSpacing(8)

        self.btn_add = QPushButton("➕ إضافة عميل جديد")
        self.btn_add.setCursor(Qt.PointingHandCursor)
        self.btn_add.setStyleSheet(
            "background-color: #20B96B; color: #ffffff; font-weight: bold; padding: 6px 14px; border-radius: 4px; border: none;"
        )
        self.btn_add.clicked.connect(self.open_add_customer_dialog)

        self.btn_statement = QPushButton("📊 كشف الحساب والفواتير")
        self.btn_statement.setCursor(Qt.PointingHandCursor)
        self.btn_statement.setStyleSheet(
            "background-color: #8B5CF6; color: #ffffff; font-weight: bold; padding: 6px 14px; border-radius: 4px; border: none;"
        )
        self.btn_statement.clicked.connect(self.open_customer_statement_dialog)

        self.btn_edit = QPushButton("✏️ تعديل بيانات العميل")
        self.btn_edit.setCursor(Qt.PointingHandCursor)
        self.btn_edit.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-weight: bold; padding: 6px 14px; border-radius: 4px; border: none;"
        )
        self.btn_edit.clicked.connect(self.open_edit_customer_dialog)

        self.btn_delete = QPushButton("🗑️ حذف العميل")
        self.btn_delete.setCursor(Qt.PointingHandCursor)
        self.btn_delete.setStyleSheet(
            "background-color: #E94B5A; color: #ffffff; font-weight: bold; padding: 6px 14px; border-radius: 4px; border: none;"
        )
        self.btn_delete.clicked.connect(self.delete_selected_customer)

        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("🔍 بحث باسم العميل أو الكود أو رقم الهاتف أو العنوان...")
        self.inp_search.setClearButtonEnabled(True)
        self.inp_search.textChanged.connect(self.refresh_data)

        self.spn_pay = QDoubleSpinBox()
        self.spn_pay.setRange(1.0, 1000000.0)
        self.spn_pay.setDecimals(2)
        self.spn_pay.setSuffix(" ج.م")

        self.btn_pay = QPushButton("💵 تحصيل دفعة من العميل المحدد")
        self.btn_pay.setCursor(Qt.PointingHandCursor)
        self.btn_pay.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-weight: bold; padding: 6px 12px; border-radius: 4px; border: none;"
        )
        self.btn_pay.clicked.connect(self.collect_payment)

        f_lay.addWidget(self.btn_add)
        f_lay.addWidget(self.btn_statement)
        f_lay.addWidget(self.btn_edit)
        f_lay.addWidget(self.btn_delete)
        f_lay.addWidget(self.inp_search, 1)
        f_lay.addSpacing(8)
        f_lay.addWidget(QLabel("مبلغ التحصيل:"))
        f_lay.addWidget(self.spn_pay)
        f_lay.addWidget(self.btn_pay)
        layout.addWidget(form_frame)

        self.table = QTableWidget(self)
        configure_table_columns(self.table, [
            ("كود العميل", "interactive", 110, 115),
            ("اسم العميل", "stretch", 190, 210),
            ("رقم الهاتف", "interactive", 120, 125),
            ("العنوان", "interactive", 160, 180),
            ("ملاحظات", "interactive", 120, 130),
            ("الرصيد المدين (عليه بالجنيه)", "interactive", 190, 195),
        ], default_row_height=26)
        apply_readable_table_style(self.table)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.doubleClicked.connect(lambda _: self.open_customer_statement_dialog())
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_customer_context_menu)
        layout.addWidget(self.table, 1)

    def refresh_data(self):
        search_txt = self.inp_search.text().strip() if hasattr(self, "inp_search") else ""
        rows = self.repo.get_customers(search=search_txt)
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            it0 = QTableWidgetItem(r.get("code") or f"CUST-{r['id']:03d}")
            it0.setData(Qt.UserRole, r["id"])
            self.table.setItem(i, 0, it0)
            self.table.setItem(i, 1, QTableWidgetItem(r["name"]))
            self.table.setItem(i, 2, QTableWidgetItem(r.get("phone") or "-"))
            self.table.setItem(i, 3, QTableWidgetItem(r.get("address") or "-"))
            self.table.setItem(i, 4, QTableWidgetItem(r.get("notes") or "-"))
            bal = float(r.get("balance", 0.0))
            b_item = QTableWidgetItem(format_cell_money(bal))
            b_item.setFont(QFont("Segoe UI", 10.5, QFont.Bold))
            if bal > 0:
                b_item.setForeground(QBrush(QColor("#dc2626")))
            self.table.setItem(i, 5, b_item)

    def _get_selected_row(self) -> int:
        row = self.table.currentRow()
        if row >= 0:
            return row
        sel = self.table.selectedItems()
        if sel:
            return sel[0].row()
        if self.table.selectionModel():
            rows = self.table.selectionModel().selectedRows()
            if rows:
                return rows[0].row()
        return -1

    def open_add_customer_dialog(self):
        dlg = CustomerDialog(parent=self.window())
        if dlg.exec() == QDialog.Accepted:
            self.refresh_data()
            self.data_changed.emit()

    def open_edit_customer_dialog(self):
        row = self._get_selected_row()
        if row < 0:
            QMessageBox.information(self, "تنبيه", "يرجى اختيار عميل من الجدول أولاً لتعديل بياناته.")
            return
        cid = self.table.item(row, 0).data(Qt.UserRole)
        cust_data = self.repo.get_customer_by_id(cid)
        if not cust_data:
            return
        dlg = CustomerDialog(customer_data=cust_data, parent=self.window())
        if dlg.exec() == QDialog.Accepted:
            self.refresh_data()
            self.data_changed.emit()

    def delete_selected_customer(self):
        row = self._get_selected_row()
        if row < 0:
            QMessageBox.information(self, "تنبيه", "يرجى اختيار عميل من الجدول أولاً لحذفه.")
            return
        cid = self.table.item(row, 0).data(Qt.UserRole)
        status = self.repo.get_customer_deletion_status(cid)
        if not status.get("exists"):
            return

        cust_name = status["name"]
        if not status.get("can_delete"):
            QMessageBox.warning(self, "تعذر حذف العميل", status.get("reason", "لا يمكن حذف هذا العميل."))
            return

        ans = QMessageBox.question(
            self,
            "تأكيد حذف العميل",
            f"هل أنت متأكد من حذف العميل:\n«{cust_name}»؟\n\nسيتم حذف سجل العميل نهائياً من قائمة العملاء النشطين.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if ans == QMessageBox.Yes:
            self.db.create_pre_deletion_backup("customer")
            try:
                self.repo.delete_customer(cid)
                self.refresh_data()
                self.data_changed.emit()
                QMessageBox.information(self, "تم الحذف", f"تم حذف العميل «{cust_name}» بنجاح.")
            except Exception as e:
                QMessageBox.warning(self, "تعذر الحذف", str(e))

    def collect_payment(self):
        row = self._get_selected_row()
        if row < 0:
            QMessageBox.information(self, "تنبيه", "يرجى اختيار عميل من الجدول أولاً.")
            return
        cid = self.table.item(row, 0).data(Qt.UserRole)
        amt = self.spn_pay.value()
        self.repo.record_payment(cid, amt, date.today().strftime("%Y-%m-%d"))
        self.refresh_data()
        self.data_changed.emit()
        QMessageBox.information(self, "تم التحصيل", f"تم تسجيل تحصيل مبلغ {amt:,.2f} جنيه وخصمه من مديونية العميل.")

    def open_customer_statement_dialog(self):
        row = self._get_selected_row()
        if row < 0:
            QMessageBox.information(self, "تنبيه", "يرجى اختيار عميل من الجدول أولاً لعرض كشف حسابه وفواتيره.")
            return
        cid = self.table.item(row, 0).data(Qt.UserRole)
        dlg = CustomerStatementDialog(customer_id=cid, parent=self.window())
        dlg.exec()

    def _show_customer_context_menu(self, pos):
        row = self.table.rowAt(pos.y())
        if row >= 0:
            self.table.selectRow(row)
        if self._get_selected_row() < 0:
            return
        menu = QMenu(self)
        menu.setLayoutDirection(Qt.RightToLeft)
        act_stmt = menu.addAction("📊 عرض كشف الحساب وفواتير العميل")
        act_edit = menu.addAction("✏️ تعديل بيانات العميل")
        act_pay = menu.addAction("💵 تحصيل دفعة من الحساب")
        menu.addSeparator()
        act_del = menu.addAction("🗑️ حذف العميل")

        action = menu.exec(self.table.viewport().mapToGlobal(pos))
        if action == act_stmt:
            self.open_customer_statement_dialog()
        elif action == act_edit:
            self.open_edit_customer_dialog()
        elif action == act_pay:
            self.collect_payment()
        elif action == act_del:
            self.delete_selected_customer()


class SuppliersView(QWidget):
    data_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.repo = SupplierRepository()
        self.db = DatabaseManager.get_instance()
        self.setLayoutDirection(Qt.RightToLeft)
        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        form_frame = QFrame(self)
        form_frame.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }")
        f_lay = QHBoxLayout(form_frame)
        f_lay.setContentsMargins(8, 6, 8, 6)
        f_lay.setSpacing(8)

        self.btn_add = QPushButton("➕ إضافة مورد جديد")
        self.btn_add.setCursor(Qt.PointingHandCursor)
        self.btn_add.setStyleSheet(
            "background-color: #20B96B; color: #ffffff; font-weight: bold; padding: 6px 14px; border-radius: 4px; border: none;"
        )
        self.btn_add.clicked.connect(self.open_add_supplier_dialog)

        self.btn_statement = QPushButton("📊 كشف الحساب والمشتريات")
        self.btn_statement.setCursor(Qt.PointingHandCursor)
        self.btn_statement.setStyleSheet(
            "background-color: #8B5CF6; color: #ffffff; font-weight: bold; padding: 6px 14px; border-radius: 4px; border: none;"
        )
        self.btn_statement.clicked.connect(self.open_supplier_statement_dialog)

        self.btn_edit = QPushButton("✏️ تعديل بيانات المورد")
        self.btn_edit.setCursor(Qt.PointingHandCursor)
        self.btn_edit.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-weight: bold; padding: 6px 14px; border-radius: 4px; border: none;"
        )
        self.btn_edit.clicked.connect(self.open_edit_supplier_dialog)

        self.btn_delete = QPushButton("🗑️ حذف المورد")
        self.btn_delete.setCursor(Qt.PointingHandCursor)
        self.btn_delete.setStyleSheet(
            "background-color: #E94B5A; color: #ffffff; font-weight: bold; padding: 6px 14px; border-radius: 4px; border: none;"
        )
        self.btn_delete.clicked.connect(self.delete_selected_supplier)

        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("🔍 بحث باسم المورد أو الشركة أو التوكيل أو رقم الهاتف...")
        self.inp_search.setClearButtonEnabled(True)
        self.inp_search.textChanged.connect(self.refresh_data)

        self.spn_pay = QDoubleSpinBox()
        self.spn_pay.setRange(1.0, 1000000.0)
        self.spn_pay.setDecimals(2)
        self.spn_pay.setSuffix(" ج.م")

        self.btn_pay = QPushButton("💳 سداد دفعة للمورد المحدد")
        self.btn_pay.setCursor(Qt.PointingHandCursor)
        self.btn_pay.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-weight: bold; padding: 6px 12px; border-radius: 4px; border: none;"
        )
        self.btn_pay.clicked.connect(self.pay_supplier)

        f_lay.addWidget(self.btn_add)
        f_lay.addWidget(self.btn_statement)
        f_lay.addWidget(self.btn_edit)
        f_lay.addWidget(self.btn_delete)
        f_lay.addWidget(self.inp_search, 1)
        f_lay.addSpacing(8)
        f_lay.addWidget(QLabel("مبلغ السداد:"))
        f_lay.addWidget(self.spn_pay)
        f_lay.addWidget(self.btn_pay)
        layout.addWidget(form_frame)

        self.table = QTableWidget(self)
        configure_table_columns(self.table, [
            ("كود المورد", "interactive", 110, 115),
            ("اسم الشركة / المورد", "stretch", 190, 210),
            ("رقم الهاتف", "interactive", 120, 125),
            ("التوكيلات / الشركة الأم", "interactive", 140, 160),
            ("العنوان والملاحظات", "interactive", 160, 180),
            ("حالة ورصيد الحساب (جنيه)", "interactive", 195, 210),
        ], default_row_height=26)
        apply_readable_table_style(self.table)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.doubleClicked.connect(lambda _: self.open_supplier_statement_dialog())
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_supplier_context_menu)
        layout.addWidget(self.table, 1)

    def refresh_data(self):
        search_txt = self.inp_search.text().strip() if hasattr(self, "inp_search") else ""
        rows = self.repo.get_suppliers(search=search_txt)
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            it0 = QTableWidgetItem(r.get("code") or f"SUP-{r['id']:03d}")
            it0.setData(Qt.UserRole, r["id"])
            self.table.setItem(i, 0, it0)
            self.table.setItem(i, 1, QTableWidgetItem(r["name"]))
            self.table.setItem(i, 2, QTableWidgetItem(r.get("phone") or "-"))
            self.table.setItem(i, 3, QTableWidgetItem(r.get("company") or "-"))
            addr_notes = " | ".join(filter(None, [r.get("address"), r.get("notes")])) or "-"
            self.table.setItem(i, 4, QTableWidgetItem(addr_notes))
            bal = float(r.get("balance", 0.0))
            if bal > 0.001:
                b_text = f"{format_cell_money(bal)} (مستحق للمورد)"
                b_item = QTableWidgetItem(b_text)
                b_item.setFont(QFont("Segoe UI", 10.5, QFont.Bold))
                b_item.setForeground(QBrush(QColor("#dc2626")))
            elif bal < -0.001:
                b_text = f"{format_cell_money(abs(bal))} (رصيد لنا / مقدم)"
                b_item = QTableWidgetItem(b_text)
                b_item.setFont(QFont("Segoe UI", 10.5, QFont.Bold))
                b_item.setForeground(QBrush(QColor("#16a34a")))
            else:
                b_text = "0.00 (خالص)"
                b_item = QTableWidgetItem(b_text)
                b_item.setFont(QFont("Segoe UI", 10.5))
                b_item.setForeground(QBrush(QColor("#64748b")))
            self.table.setItem(i, 5, b_item)

    def _get_selected_row(self) -> int:
        row = self.table.currentRow()
        if row >= 0:
            return row
        sel = self.table.selectedItems()
        if sel:
            return sel[0].row()
        if self.table.selectionModel():
            rows = self.table.selectionModel().selectedRows()
            if rows:
                return rows[0].row()
        return -1

    def open_add_supplier_dialog(self):
        dlg = SupplierDialog(parent=self.window())
        if dlg.exec() == QDialog.Accepted:
            self.refresh_data()
            self.data_changed.emit()

    def open_edit_supplier_dialog(self):
        row = self._get_selected_row()
        if row < 0:
            QMessageBox.information(self, "تنبيه", "يرجى اختيار مورد من الجدول أولاً لتعديل بياناته.")
            return
        sid = self.table.item(row, 0).data(Qt.UserRole)
        sup_data = self.repo.get_supplier_by_id(sid)
        if not sup_data:
            return
        dlg = SupplierDialog(supplier_data=sup_data, parent=self.window())
        if dlg.exec() == QDialog.Accepted:
            self.refresh_data()
            self.data_changed.emit()

    def delete_selected_supplier(self):
        row = self._get_selected_row()
        if row < 0:
            QMessageBox.information(self, "تنبيه", "يرجى اختيار مورد من الجدول أولاً لحذفه.")
            return
        sid = self.table.item(row, 0).data(Qt.UserRole)
        status = self.repo.get_supplier_deletion_status(sid)
        if not status.get("exists"):
            return

        sup_name = status["name"]
        if not status.get("can_delete"):
            QMessageBox.warning(self, "تعذر حذف المورد", status.get("reason", "لا يمكن حذف هذا المورد."))
            return

        ans = QMessageBox.question(
            self,
            "تأكيد حذف المورد",
            f"هل أنت متأكد من حذف المورد / شركة التوزيع:\n«{sup_name}»؟\n\nسيتم حذف سجل المورد نهائياً من قائمة الموردين النشطين.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if ans == QMessageBox.Yes:
            self.db.create_pre_deletion_backup("supplier")
            try:
                self.repo.delete_supplier(sid)
                self.refresh_data()
                self.data_changed.emit()
                QMessageBox.information(self, "تم الحذف", f"تم حذف المورد «{sup_name}» بنجاح.")
            except Exception as e:
                QMessageBox.warning(self, "تعذر الحذف", str(e))

    def pay_supplier(self):
        row = self._get_selected_row()
        if row < 0:
            QMessageBox.information(self, "تنبيه", "يرجى اختيار مورد من الجدول أولاً.")
            return
        sid = self.table.item(row, 0).data(Qt.UserRole)
        amt = self.spn_pay.value()
        self.repo.record_payment(sid, amt, date.today().strftime("%Y-%m-%d"))
        self.refresh_data()
        self.data_changed.emit()
        QMessageBox.information(self, "تم السداد", f"تم تسجيل سداد مبلغ {amt:,.2f} جنيه للمورد.")

    def open_supplier_statement_dialog(self):
        row = self._get_selected_row()
        if row < 0:
            QMessageBox.information(self, "تنبيه", "يرجى اختيار مورد من الجدول أولاً لعرض كشف حسابه ومشترياته.")
            return
        sid = self.table.item(row, 0).data(Qt.UserRole)
        dlg = SupplierStatementDialog(supplier_id=sid, parent=self.window())
        dlg.exec()

    def _show_supplier_context_menu(self, pos):
        row = self.table.rowAt(pos.y())
        if row >= 0:
            self.table.selectRow(row)
        if self._get_selected_row() < 0:
            return
        menu = QMenu(self)
        menu.setLayoutDirection(Qt.RightToLeft)
        act_stmt = menu.addAction("📊 عرض كشف الحساب وتوريدات المورد")
        act_edit = menu.addAction("✏️ تعديل بيانات المورد")
        act_pay = menu.addAction("💳 سداد دفعة للمورد")
        menu.addSeparator()
        act_del = menu.addAction("🗑️ حذف المورد")

        action = menu.exec(self.table.viewport().mapToGlobal(pos))
        if action == act_stmt:
            self.open_supplier_statement_dialog()
        elif action == act_edit:
            self.open_edit_supplier_dialog()
        elif action == act_pay:
            self.pay_supplier()
        elif action == act_del:
            self.delete_selected_supplier()


class ExpensesView(QWidget):
    data_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.repo = ExpenseRepository()
        self.setLayoutDirection(Qt.RightToLeft)
        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        form_frame = QFrame(self)
        form_frame.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }")
        f_lay = QHBoxLayout(form_frame)
        f_lay.setContentsMargins(8, 6, 8, 6)
        f_lay.setSpacing(8)

        self.btn_add = QPushButton("➕ تسجيل مصروف")
        self.btn_add.setCursor(Qt.PointingHandCursor)
        self.btn_add.setStyleSheet(
            "background-color: #E94B5A; color: #ffffff; font-weight: bold; padding: 6px 16px; border-radius: 4px; border: none;"
        )
        self.btn_add.clicked.connect(self.open_add_expense_dialog)

        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("🔍 بحث في المصروفات بالبيان أو التصنيف أو الملاحظات...")
        self.inp_search.setClearButtonEnabled(True)
        self.inp_search.textChanged.connect(self.refresh_data)

        self.cmb_cat_filter = QComboBox()
        self.cmb_cat_filter.setMinimumWidth(160)
        self.cmb_cat_filter.currentIndexChanged.connect(self.refresh_data)

        self.lbl_total_expenses = QLabel("إجمالي المصروفات المعروضة: 0.00 ج.م")
        self.lbl_total_expenses.setStyleSheet(
            "color: #dc2626; font-weight: bold; font-size: 9pt; background: #fef2f2; border: 1px solid #fecaca; border-radius: 4px; padding: 4px 10px;"
        )

        f_lay.addWidget(self.btn_add)
        f_lay.addWidget(QLabel("تصفية بالتصنيف:"))
        f_lay.addWidget(self.cmb_cat_filter)
        f_lay.addWidget(self.inp_search, 1)
        f_lay.addWidget(self.lbl_total_expenses)
        layout.addWidget(form_frame)

        self.table = QTableWidget(self)
        configure_table_columns(self.table, [
            ("م", "interactive", 45, 50),
            ("التاريخ", "interactive", 100, 105),
            ("تصنيف المصروف", "interactive", 130, 140),
            ("البيان والتفاصيل", "stretch", 180, 200),
            ("طريقة الدفع", "interactive", 100, 110),
            ("ملاحظات", "interactive", 120, 130),
            ("المبلغ (جنيه)", "interactive", 125, 135),
        ], default_row_height=25)
        apply_readable_table_style(self.table)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        layout.addWidget(self.table, 1)

    def _reload_category_filter(self):
        current_cat = self.cmb_cat_filter.currentData()
        self.cmb_cat_filter.blockSignals(True)
        self.cmb_cat_filter.clear()
        self.cmb_cat_filter.addItem("كل تصنيفات المصروفات", None)
        for cat in self.repo.get_expense_categories():
            self.cmb_cat_filter.addItem(cat, cat)
        idx = self.cmb_cat_filter.findData(current_cat)
        if idx >= 0:
            self.cmb_cat_filter.setCurrentIndex(idx)
        self.cmb_cat_filter.blockSignals(False)

    def refresh_data(self):
        self._reload_category_filter()
        search_txt = self.inp_search.text().strip() if hasattr(self, "inp_search") else ""
        selected_cat = self.cmb_cat_filter.currentData() if hasattr(self, "cmb_cat_filter") else None

        rows = self.repo.get_expenses(search=search_txt)
        if selected_cat:
            rows = [r for r in rows if r.get("category") == selected_cat]

        self.table.setRowCount(len(rows))
        total_amt = 0.0
        for i, r in enumerate(rows):
            amt = float(r.get("amount", 0.0))
            total_amt += amt
            it0 = QTableWidgetItem(str(i + 1))
            it0.setData(Qt.UserRole, r["id"])
            self.table.setItem(i, 0, it0)
            self.table.setItem(i, 1, QTableWidgetItem(fmt_date(r.get("date"))))
            self.table.setItem(i, 2, QTableWidgetItem(r.get("category") or "-"))
            self.table.setItem(i, 3, QTableWidgetItem(r.get("title") or "-"))
            self.table.setItem(i, 4, QTableWidgetItem(r.get("payment_method") or "نقدي"))
            self.table.setItem(i, 5, QTableWidgetItem(r.get("notes") or "-"))
            amt_item = QTableWidgetItem(format_cell_money(amt))
            amt_item.setForeground(QBrush(QColor("#dc2626")))
            amt_item.setFont(QFont("Segoe UI", 10.5, QFont.Bold))
            self.table.setItem(i, 6, amt_item)

        if hasattr(self, "lbl_total_expenses"):
            self.lbl_total_expenses.setText(f"إجمالي المصروفات المعروضة: {total_amt:,.2f} ج.م")

    def open_add_expense_dialog(self):
        dlg = ExpenseDialog(parent=self.window())
        if dlg.exec() == QDialog.Accepted:
            self.refresh_data()
            self.data_changed.emit()

    def add_expense(self):
        self.open_add_expense_dialog()


# ---------------------------------------------------------------------------
# Reports screen: period chip, metric cards and the period tables
# ---------------------------------------------------------------------------

def _days_phrase(days: int) -> str:
    if days <= 1:
        return "يوم واحد"
    if days == 2:
        return "يومان"
    if days <= 10:
        return f"{days} أيام"
    return f"{days} يوماً"


def _products_phrase(count: int) -> str:
    if count <= 0:
        return "لا مبيعات في الفترة"
    if count == 1:
        return "أعلى صنف واحد"
    if count == 2:
        return "أعلى صنفين"
    if count <= 10:
        return f"أعلى {count} أصناف"
    return f"أعلى {count} صنفاً"


def _glyph_pixmap(kind: str, color: str, size: int = 18) -> QPixmap:
    """Small single-colour glyph for a metric card, drawn in code (no extra asset)."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(color))
    pen.setWidthF(max(1.3, size / 13.0))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    unit = float(size)

    def pt(x: float, y: float) -> QPointF:
        return QPointF(x * unit, y * unit)

    if kind == "cart":
        painter.drawPolyline([pt(0.10, 0.16), pt(0.24, 0.16), pt(0.34, 0.62),
                              pt(0.84, 0.62), pt(0.92, 0.30), pt(0.30, 0.30)])
        painter.setBrush(QColor(color))
        painter.drawEllipse(pt(0.42, 0.82), unit * 0.065, unit * 0.065)
        painter.drawEllipse(pt(0.78, 0.82), unit * 0.065, unit * 0.065)
    elif kind == "return":
        path = QPainterPath(pt(0.84, 0.74))
        path.lineTo(pt(0.84, 0.56))
        path.cubicTo(pt(0.84, 0.34), pt(0.58, 0.26), pt(0.34, 0.30))
        painter.drawPath(path)
        painter.drawPolyline([pt(0.46, 0.18), pt(0.32, 0.30), pt(0.46, 0.42)])
    elif kind == "net":
        for y in (0.26, 0.50, 0.74):
            painter.drawLine(pt(0.10, y), pt(0.72, y))
        painter.drawPolyline([pt(0.84, 0.40), pt(0.94, 0.50), pt(0.84, 0.60)])
    elif kind == "receipt":
        painter.drawPolyline([pt(0.24, 0.10), pt(0.76, 0.10), pt(0.76, 0.90), pt(0.63, 0.80),
                              pt(0.50, 0.90), pt(0.37, 0.80), pt(0.24, 0.90), pt(0.24, 0.10)])
        painter.drawLine(pt(0.36, 0.34), pt(0.64, 0.34))
        painter.drawLine(pt(0.36, 0.52), pt(0.64, 0.52))
    elif kind == "trend":
        painter.drawPolyline([pt(0.10, 0.74), pt(0.38, 0.44), pt(0.56, 0.62), pt(0.86, 0.24)])
        painter.drawPolyline([pt(0.66, 0.24), pt(0.86, 0.24), pt(0.86, 0.44)])
    elif kind == "cube":
        painter.drawPolyline([pt(0.50, 0.08), pt(0.90, 0.30), pt(0.90, 0.70), pt(0.50, 0.92),
                              pt(0.10, 0.70), pt(0.10, 0.30), pt(0.50, 0.08)])
        painter.drawPolyline([pt(0.10, 0.30), pt(0.50, 0.52), pt(0.90, 0.30)])
        painter.drawLine(pt(0.50, 0.52), pt(0.50, 0.92))
    elif kind == "cash":
        painter.drawRoundedRect(QRectF(unit * 0.08, unit * 0.26, unit * 0.84, unit * 0.48),
                                unit * 0.06, unit * 0.06)
        painter.drawEllipse(pt(0.50, 0.50), unit * 0.11, unit * 0.11)
    elif kind == "users":
        painter.drawEllipse(pt(0.36, 0.32), unit * 0.13, unit * 0.13)
        painter.drawArc(QRectF(unit * 0.12, unit * 0.52, unit * 0.48, unit * 0.44),
                        0, 180 * 16)
        painter.drawArc(QRectF(unit * 0.56, unit * 0.24, unit * 0.30, unit * 0.30),
                        60 * 16, 240 * 16)
        painter.drawArc(QRectF(unit * 0.54, unit * 0.56, unit * 0.36, unit * 0.38),
                        0, 150 * 16)
    elif kind == "box":
        painter.drawPolyline([pt(0.10, 0.34), pt(0.50, 0.14), pt(0.90, 0.34),
                              pt(0.90, 0.70), pt(0.50, 0.90), pt(0.10, 0.70),
                              pt(0.10, 0.34)])
        painter.drawLine(pt(0.10, 0.34), pt(0.50, 0.54))
        painter.drawLine(pt(0.90, 0.34), pt(0.50, 0.54))
        painter.drawLine(pt(0.50, 0.54), pt(0.50, 0.90))
    elif kind == "wallet":
        painter.drawRoundedRect(QRectF(unit * 0.08, unit * 0.28, unit * 0.84, unit * 0.46),
                                unit * 0.07, unit * 0.07)
        painter.drawLine(pt(0.08, 0.44), pt(0.92, 0.44))
        painter.setBrush(QColor(color))
        painter.drawEllipse(pt(0.74, 0.60), unit * 0.055, unit * 0.055)
    elif kind == "coins":
        painter.drawEllipse(pt(0.44, 0.34), unit * 0.30, unit * 0.14)
        painter.drawArc(QRectF(unit * 0.14, unit * 0.34, unit * 0.60, unit * 0.28),
                        180 * 16, 180 * 16)
        painter.drawArc(QRectF(unit * 0.14, unit * 0.52, unit * 0.60, unit * 0.28),
                        180 * 16, 180 * 16)
    elif kind == "sheet":
        painter.drawRoundedRect(QRectF(unit * 0.16, unit * 0.12, unit * 0.68, unit * 0.76),
                                unit * 0.05, unit * 0.05)
        painter.drawLine(pt(0.16, 0.38), pt(0.84, 0.38))
        painter.drawLine(pt(0.16, 0.60), pt(0.84, 0.60))
        painter.drawLine(pt(0.50, 0.38), pt(0.50, 0.88))
    painter.end()
    return pixmap


class _MetricCard(QFrame):
    """A white card with a coloured edge bar, a tinted icon and a scope sub-line."""

    def __init__(self, title: str, sub: str, color: str, tint: str, glyph: str, parent=None):
        super().__init__(parent)
        self.setObjectName("metricCard")
        self.setFixedHeight(66)
        self.setStyleSheet(
            "QFrame#metricCard {"
            " background-color: #FFFFFF;"
            " border: 1px solid #E2E8F0;"
            f" border-right: 4px solid {color};"
            " border-radius: 8px; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 4, 10, 4)
        layout.setSpacing(0)

        title_lbl = QLabel(title)
        title_lbl.setStyleSheet("color: #475569; font-size: 8.5pt; font-weight: bold; border: none; background: transparent;")
        title_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(title_lbl)

        value_row = QHBoxLayout()
        value_row.setContentsMargins(0, 0, 0, 0)
        value_row.setSpacing(5)
        self.value_lbl = QLabel("0.00")
        self.value_lbl.setStyleSheet(f"color: {color}; font-size: 12.5pt; font-weight: bold; border: none; background: transparent;")
        self.value_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        value_row.addWidget(self.value_lbl, 1)

        badge = QLabel()
        badge.setFixedSize(32, 32)
        badge.setAlignment(Qt.AlignCenter)
        badge.setPixmap(_glyph_pixmap(glyph, color, 18))
        badge.setStyleSheet(f"background-color: {tint}; border: none; border-radius: 8px;")
        value_row.addWidget(badge, 0)
        layout.addLayout(value_row)

        self.sub_lbl = QLabel(sub)
        self.sub_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        if sub.startswith("حتى الآن"):
            self.sub_lbl.setStyleSheet(
                f"color: {color}; font-size: 7.5pt; font-weight: bold; border: none; background: transparent;"
            )
        else:
            self.sub_lbl.setStyleSheet(
                "color: #94A3B8; font-size: 7.5pt; border: none; background: transparent;"
            )
        layout.addWidget(self.sub_lbl)

    def set_value(self, text: str):
        self.value_lbl.setText(text)


class _ActionCard(QFrame):
    """A card that runs an action, styled like the metric cards beside it."""

    clicked = Signal()

    def __init__(self, title: str, sub: str, color: str, tint: str, glyph: str, parent=None):
        super().__init__(parent)
        self.setObjectName("actionCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(66)
        self._base_style = (
            "QFrame#actionCard {"
            " background-color: #FFFFFF;"
            " border: 1px solid #E2E8F0;"
            f" border-right: 4px solid {color};"
            " border-radius: 8px; }"
        )
        self._hover_style = (
            "QFrame#actionCard {"
            " background-color: #F7FBFF;"
            " border: 1px solid #BFDBFE;"
            f" border-right: 4px solid {color};"
            " border-radius: 8px; }"
        )
        self.setStyleSheet(self._base_style)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 4, 10, 4)
        layout.setSpacing(0)

        title_lbl = QLabel(title)
        title_lbl.setStyleSheet(f"color: {color}; font-size: 8.5pt; font-weight: bold; border: none; background: transparent;")
        title_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(title_lbl)

        value_row = QHBoxLayout()
        value_row.setContentsMargins(0, 0, 0, 0)
        value_row.setSpacing(5)
        hint = QLabel("اضغط للتصدير")
        hint.setStyleSheet("color: #0F172A; font-size: 11pt; font-weight: bold; border: none; background: transparent;")
        hint.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        value_row.addWidget(hint, 1)

        badge = QLabel()
        badge.setFixedSize(32, 32)
        badge.setAlignment(Qt.AlignCenter)
        badge.setPixmap(_glyph_pixmap(glyph, color, 18))
        badge.setStyleSheet(f"background-color: {tint}; border: none; border-radius: 8px;")
        value_row.addWidget(badge, 0)
        layout.addLayout(value_row)

        sub_lbl = QLabel(sub)
        sub_lbl.setStyleSheet("color: #94A3B8; font-size: 7.5pt; border: none; background: transparent;")
        sub_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(sub_lbl)

    def enterEvent(self, event):
        self.setStyleSheet(self._hover_style)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setStyleSheet(self._base_style)
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class _TotalsRowDelegate(QStyledItemDelegate):
    """Draws the blue rule above a table's totals row."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.totals_row = -1

    def set_totals_row(self, row: int):
        self.totals_row = row

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        if index.row() == self.totals_row:
            painter.save()
            pen = QPen(QColor("#1685E5"))
            pen.setWidth(2)
            painter.setPen(pen)
            rect = option.rect
            painter.drawLine(rect.topLeft(), rect.topRight())
            painter.restore()


class ReportsView(QWidget):
    """
    Financial and inventory reports for a chosen period.

    The from/to filter drives every card and every table on the screen.
    تقييم المخزون الحالي is the one figure that sits outside the period: it is the
    stock on hand right now, and it says so on the card.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.report_srv = ReportService()
        self.setLayoutDirection(Qt.RightToLeft)
        self._build_ui()
        self.refresh_data()

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(4)

        # ---- filter bar -------------------------------------------------
        filter_bar = QFrame(self)
        filter_bar.setObjectName("reportsFilterBar")
        filter_bar.setStyleSheet(
            "QFrame#reportsFilterBar { background-color: #FFFFFF;"
            " border: 1px solid #D9E3EF; border-radius: 8px; }"
        )
        f_lay = QHBoxLayout(filter_bar)
        f_lay.setContentsMargins(10, 6, 10, 6)
        f_lay.setSpacing(8)

        title = QLabel("التقارير المالية والمخزون")
        title.setStyleSheet("color: #0F172A; font-weight: bold; font-size: 11pt; border: none; background: transparent;")
        f_lay.addWidget(title)

        self.lbl_period = QLabel("")
        self.lbl_period.setStyleSheet(
            "background-color: #E8F1FB; color: #1685E5; border: none; border-radius: 11px;"
            " padding: 3px 12px; font-weight: bold; font-size: 8.5pt;"
        )
        f_lay.addWidget(self.lbl_period)
        f_lay.addStretch(1)

        self.dt_from = QDateEdit()
        self.dt_from.setCalendarPopup(True)
        self.dt_from.setDisplayFormat("dd/MM/yyyy")
        self.dt_from.setDate(QDate.currentDate().addDays(-5))

        self.dt_to = QDateEdit()
        self.dt_to.setCalendarPopup(True)
        self.dt_to.setDisplayFormat("dd/MM/yyyy")
        self.dt_to.setDate(QDate.currentDate())

        for date_edit in (self.dt_from, self.dt_to):
            date_edit.setStyleSheet("QDateEdit { min-width: 92px; font-weight: bold; color: #0F172A; }")

        btn_apply = QPushButton("تحديث التقارير")
        btn_apply.setCursor(Qt.PointingHandCursor)
        btn_apply.setStyleSheet(
            "background-color: #1685E5; color: #FFFFFF; font-weight: bold;"
            " padding: 5px 14px; border-radius: 6px; border: none;"
        )
        btn_apply.clicked.connect(self.refresh_data)

        lbl_from = QLabel("من تاريخ")
        lbl_to = QLabel("إلى تاريخ")
        for lbl in (lbl_from, lbl_to):
            lbl.setStyleSheet("color: #475569; font-weight: bold; font-size: 8.5pt; border: none; background: transparent;")

        f_lay.addWidget(lbl_from)
        f_lay.addWidget(self.dt_from)
        f_lay.addWidget(lbl_to)
        f_lay.addWidget(self.dt_to)
        f_lay.addWidget(btn_apply)
        layout.addWidget(filter_bar)
        self._filter_bar = filter_bar

        # ---- metric cards: 4 across, three rows ------------------------
        cards_holder = QWidget(self)
        cards_holder.setLayoutDirection(Qt.RightToLeft)
        cards_grid = QGridLayout(cards_holder)
        cards_grid.setContentsMargins(0, 0, 0, 0)
        cards_grid.setSpacing(6)
        self.cards = {}
        cards_spec = [
            ("sales", "المبيعات", "خلال الفترة", "#1685E5", "#E8F1FB", "cart"),
            ("returns", "المرتجعات", "خلال الفترة", "#B45309", "#FDF2E6", "return"),
            ("net", "صافي المبيعات", "بعد المرتجعات", "#086BCB", "#E8F1FB", "net"),
            ("expenses", "المصروفات", "خلال الفترة", "#E94B5A", "#FDECEE", "receipt"),
            ("profit", "الربح", "خلال الفترة", "#15803D", "#E9F7EE", "trend"),
            ("stock_value", "تقييم المخزون الحالي", "حتى الآن — خارج الفترة", "#7C3AED", "#F3EDFD", "cube"),
            ("paid", "المدفوع بعد المرتجعات", "بعد المرتجعات", "#0E7490", "#E6F6F9", "wallet"),
            ("cash", "النقدية المحصلة", "خلال الفترة", "#16A34A", "#EAF7EE", "cash"),
            ("remaining", "المتبقي على العملاء", "خلال الفترة", "#C2410C", "#FDF0E8", "users"),
            ("cogs", "تكلفة البضاعة المباعة", "خلال الفترة", "#475569", "#F1F5F9", "box"),
            ("net_profit", "صافي الربح التقديري", "بعد المصروفات", "#1D4ED8", "#E8EFFC", "coins"),
        ]
        for idx, (key, card_title, sub, color, tint, glyph) in enumerate(cards_spec):
            card = _MetricCard(card_title, sub, color, tint, glyph, self)
            self.cards[key] = card
            cards_grid.addWidget(card, idx // 4, idx % 4)

        self.btn_export_card = _ActionCard(
            "تصدير التقرير", "إكسل · الفترة المحددة", "#0891B2", "#E6F7FA", "sheet", self
        )
        self.btn_export_card.clicked.connect(self.export_report)
        cards_grid.addWidget(self.btn_export_card, 2, 3)

        for column in range(4):
            cards_grid.setColumnStretch(column, 1)
        layout.addWidget(cards_holder)

        # ---- the two period tables --------------------------------------
        tables_row = QHBoxLayout()
        tables_row.setSpacing(6)

        top_panel, _, self.lbl_top_sub, self.tbl_top = self._build_table_panel(
            "أفضل الأصناف",
            "أعلى 10 أصناف",
            [
                ("الصنف", "stretch", 150, 200),
                ("الكمية", "interactive", 62, 70),
                ("صافي الإيراد", "interactive", 96, 105),
                ("الربح", "interactive", 84, 92),
            ],
        )
        cat_panel, _, self.lbl_cat_sub, self.tbl_cat = self._build_table_panel(
            "المبيعات حسب التصنيف",
            "كل التصنيفات",
            [
                ("التصنيف", "stretch", 108, 130),
                ("عدد البنود", "interactive", 86, 90),
                ("الكمية", "interactive", 60, 66),
                ("صافي الإيراد", "interactive", 100, 104),
                ("الربح", "interactive", 94, 98),
            ],
        )
        for panel in (top_panel, cat_panel):
            panel.setMinimumHeight(150)
        tables_row.addWidget(top_panel, 1)
        tables_row.addWidget(cat_panel, 1)
        layout.addLayout(tables_row, 1)

        self._totals_delegate_cat = _TotalsRowDelegate(self.tbl_cat)
        self.tbl_cat.setItemDelegate(self._totals_delegate_cat)

    def _build_table_panel(self, title: str, sub: str, columns):
        panel = QFrame(self)
        panel.setObjectName("reportPanel")
        panel.setStyleSheet(
            "QFrame#reportPanel { background-color: #FFFFFF;"
            " border: 1px solid #E2E8F0; border-radius: 8px; }"
        )
        box = QVBoxLayout(panel)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)

        head = QWidget(panel)
        head_lay = QHBoxLayout(head)
        head_lay.setContentsMargins(10, 6, 10, 5)
        head_lay.setSpacing(8)

        title_lbl = QLabel(title)
        title_lbl.setStyleSheet("color: #0F172A; font-weight: bold; font-size: 9.5pt; border: none; background: transparent;")
        head_lay.addWidget(title_lbl)
        head_lay.addStretch(1)

        sub_lbl = QLabel(sub)
        sub_lbl.setStyleSheet("color: #94A3B8; font-size: 8pt; border: none; background: transparent;")
        head_lay.addWidget(sub_lbl)
        box.addWidget(head)
        panel.head_height = head.sizeHint().height()

        table = QTableWidget(panel)
        configure_table_columns(table, columns, default_row_height=21)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.NoSelection)
        table.setFocusPolicy(Qt.NoFocus)
        table.verticalHeader().setVisible(False)
        table.setStyleSheet(
            table.styleSheet()
            + "QTableWidget { border: none; border-radius: 0px; background-color: #FFFFFF; }"
            + "QTableWidget::item { padding: 1px 6px; }"
        )
        # after the stylesheet: the item padding decides the row height
        table.verticalHeader().setDefaultSectionSize(21)
        box.addWidget(table, 1)
        return panel, title_lbl, sub_lbl, table

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _scope_text(d_from: QDate, d_to: QDate) -> str:
        if d_from == d_to:
            return fmt_date(d_from.toString("yyyy-MM-dd"))
        return f"{d_from.toString('dd/MM')} ← {d_to.toString('dd/MM')}"

    @staticmethod
    def _period_text(d_from: QDate, d_to: QDate) -> str:
        days = d_from.daysTo(d_to) + 1
        if days == 1:
            return f"الفترة: يوم واحد · {fmt_date(d_from.toString('yyyy-MM-dd'))}"
        return (
            f"الفترة: {fmt_date(d_from.toString('yyyy-MM-dd'))} ← "
            f"{fmt_date(d_to.toString('yyyy-MM-dd'))} · {_days_phrase(days)}"
        )

    @staticmethod
    def _cell(text, align=Qt.AlignCenter, color=None, bold=False):
        item = QTableWidgetItem(str(text))
        item.setTextAlignment(align | Qt.AlignVCenter)
        if color:
            item.setForeground(QBrush(QColor(color)))
        if bold:
            item.setFont(QFont("Segoe UI", 9, QFont.Bold))
        return item

    def _fill_totals_row(self, table, row: int, values, label: str):
        for col in range(table.columnCount()):
            text = label if col == 0 else values[col]
            item = QTableWidgetItem(str(text))
            item.setTextAlignment(
                (Qt.AlignRight if col == 0 else Qt.AlignCenter) | Qt.AlignVCenter
            )
            item.setBackground(QBrush(QColor("#EFF6FF")))
            item.setForeground(QBrush(QColor("#12395C")))
            item.setFont(QFont("Segoe UI", 9, QFont.Bold))
            table.setItem(row, col, item)

    # -------------------------------------------------------------- data
    def refresh_data(self):
        d_from = self.dt_from.date()
        d_to = self.dt_to.date()
        if d_from > d_to:
            d_from, d_to = d_to, d_from
        start_iso = d_from.toString("yyyy-MM-dd")
        end_iso = d_to.toString("yyyy-MM-dd")
        scope = self._scope_text(d_from, d_to)
        days = d_from.daysTo(d_to) + 1

        summary = self.report_srv.get_financial_summary(start_iso, end_iso)
        self.lbl_period.setText(self._period_text(d_from, d_to))

        self.cards["sales"].set_value(format_currency(summary.get("gross_sales", 0.0)))
        self.cards["returns"].set_value(format_currency(summary.get("total_returns", 0.0)))
        self.cards["net"].set_value(format_currency(summary.get("total_sales", 0.0)))
        self.cards["expenses"].set_value(format_currency(summary.get("total_expenses", 0.0)))
        self.cards["profit"].set_value(format_currency(summary.get("gross_profit", 0.0)))
        self.cards["stock_value"].set_value(format_currency(summary.get("inventory_valuation_cost", 0.0)))
        self.cards["paid"].set_value(format_currency(summary.get("paid_after_returns", 0.0)))
        self.cards["cash"].set_value(format_currency(summary.get("cash_received", 0.0)))
        self.cards["remaining"].set_value(format_currency(summary.get("credit_sales", 0.0)))
        self.cards["cogs"].set_value(format_currency(summary.get("cogs", 0.0)))
        self.cards["net_profit"].set_value(format_currency(summary.get("net_profit", 0.0)))

        # ---- best selling products --------------------------------------
        top_rows = self.report_srv.get_top_products(start_iso, end_iso, 10)
        self.lbl_top_sub.setText(f"{_products_phrase(len(top_rows))} · {scope}")
        self.tbl_top.setRowCount(len(top_rows))
        for i, r in enumerate(top_rows):
            self.tbl_top.setItem(i, 0, self._cell(r["product_name"], Qt.AlignRight))
            self.tbl_top.setItem(i, 1, self._cell(format_cell_qty(r["total_quantity"])))
            self.tbl_top.setItem(i, 2, self._cell(format_cell_money(r["total_revenue"])))
            self.tbl_top.setItem(i, 3, self._cell(format_cell_money(r["product_profit"]), color="#15803D", bold=True))

        # ---- sales by category ------------------------------------------
        cat_rows = self.report_srv.get_sales_by_category(start_iso, end_iso)
        self.lbl_cat_sub.setText(f"كل التصنيفات · {scope}")
        self.tbl_cat.setRowCount(len(cat_rows) + 1)
        cat_qty = cat_revenue = cat_profit = 0.0
        cat_lines = 0
        for i, r in enumerate(cat_rows):
            cat_lines += int(r.get("items_sold_count") or 0)
            cat_qty += float(r["total_quantity"])
            cat_revenue += float(r["total_revenue"])
            cat_profit += float(r["category_profit"])
            self.tbl_cat.setItem(i, 0, self._cell(r["category_name"], Qt.AlignRight))
            self.tbl_cat.setItem(i, 1, self._cell(int(r.get("items_sold_count") or 0)))
            self.tbl_cat.setItem(i, 2, self._cell(format_cell_qty(r["total_quantity"])))
            self.tbl_cat.setItem(i, 3, self._cell(format_cell_money(r["total_revenue"])))
            self.tbl_cat.setItem(i, 4, self._cell(format_cell_money(r["category_profit"]), color="#15803D", bold=True))

        totals_row = len(cat_rows)
        self._fill_totals_row(
            self.tbl_cat,
            totals_row,
            [
                "إجمالي التصنيفات",
                cat_lines,
                format_cell_qty(cat_qty),
                f"{cat_revenue:,.2f}",
                f"{cat_profit:,.2f}",
            ],
            "إجمالي التصنيفات",
        )
        self._totals_delegate_cat.set_totals_row(totals_row)

    # ------------------------------------------------------------ export
    def export_report(self):
        """Writes the report for the selected range to an Excel workbook."""
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Alignment, Font, PatternFill
        except Exception:
            QMessageBox.critical(self, "خطأ في التصدير", "مكتبة openpyxl غير مثبتة، لا يمكن تصدير ملف إكسل.")
            return

        d_from = self.dt_from.date()
        d_to = self.dt_to.date()
        if d_from > d_to:
            d_from, d_to = d_to, d_from
        start_iso = d_from.toString("yyyy-MM-dd")
        end_iso = d_to.toString("yyyy-MM-dd")

        summary = self.report_srv.get_financial_summary(start_iso, end_iso)
        cat_rows = self.report_srv.get_sales_by_category(start_iso, end_iso)
        top_rows = self.report_srv.get_top_products(start_iso, end_iso, 10)

        filepath, _ = QFileDialog.getSaveFileName(
            self, "تصدير التقرير إلى إكسل", f"تقرير_مالي_{end_iso}.xlsx", "Excel Files (*.xlsx)"
        )
        if not filepath:
            return

        try:
            workbook = Workbook()
            head_fill = PatternFill(start_color="1685E5", end_color="1685E5", fill_type="solid")
            head_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")

            def style_header(sheet):
                for cell in sheet[1]:
                    cell.fill = head_fill
                    cell.font = head_font
                    cell.alignment = Alignment(horizontal="center", vertical="center")

            period = (
                fmt_date(start_iso) if start_iso == end_iso
                else f"{fmt_date(start_iso)} ← {fmt_date(end_iso)}"
            )

            sheet = workbook.active
            sheet.title = "ملخص"
            sheet.views.sheetView[0].rightToLeft = True
            sheet.append(["البند", "القيمة"])
            style_header(sheet)
            summary_rows = [
                ("الفترة", period),
                ("المبيعات", summary.get("gross_sales", 0.0)),
                ("المرتجعات", summary.get("total_returns", 0.0)),
                ("صافي المبيعات", summary.get("total_sales", 0.0)),
                ("المصروفات", summary.get("total_expenses", 0.0)),
                ("الربح", summary.get("gross_profit", 0.0)),
                ("تقييم المخزون الحالي (خارج الفترة)", summary.get("inventory_valuation_cost", 0.0)),
                ("المدفوع بعد المرتجعات", summary.get("paid_after_returns", 0.0)),
                ("النقدية المحصلة", summary.get("cash_received", 0.0)),
                ("المتبقي على العملاء", summary.get("credit_sales", 0.0)),
                ("تكلفة البضاعة المباعة", summary.get("cogs", 0.0)),
                ("صافي الربح التقديري", summary.get("net_profit", 0.0)),
            ]
            for name, value in summary_rows:
                sheet.append([name, value])
            sheet.column_dimensions["A"].width = 34
            sheet.column_dimensions["B"].width = 18

            cat_sheet = workbook.create_sheet("المبيعات حسب التصنيف")
            cat_sheet.views.sheetView[0].rightToLeft = True
            cat_sheet.append(["التصنيف", "عدد البنود", "الكمية", "صافي الإيراد", "الربح"])
            style_header(cat_sheet)
            total_lines = 0
            total_qty = total_revenue = total_profit = 0.0
            for row in cat_rows:
                total_lines += int(row.get("items_sold_count") or 0)
                total_qty += float(row["total_quantity"])
                total_revenue += float(row["total_revenue"])
                total_profit += float(row["category_profit"])
                cat_sheet.append([
                    row["category_name"],
                    int(row.get("items_sold_count") or 0),
                    float(row["total_quantity"]),
                    float(row["total_revenue"]),
                    float(row["category_profit"]),
                ])
            cat_sheet.append(["إجمالي التصنيفات", total_lines, total_qty, total_revenue, total_profit])
            for index, width in enumerate([26, 12, 12, 16, 16], start=1):
                cat_sheet.column_dimensions[cat_sheet.cell(row=1, column=index).column_letter].width = width

            top_sheet = workbook.create_sheet("أفضل الأصناف")
            top_sheet.views.sheetView[0].rightToLeft = True
            top_sheet.append(["الصنف", "الكمية", "صافي الإيراد", "الربح"])
            style_header(top_sheet)
            for row in top_rows:
                top_sheet.append([
                    row["product_name"],
                    float(row["total_quantity"]),
                    float(row["total_revenue"]),
                    float(row["product_profit"]),
                ])
            for index, width in enumerate([34, 12, 16, 16], start=1):
                top_sheet.column_dimensions[top_sheet.cell(row=1, column=index).column_letter].width = width

            workbook.save(filepath)
        except Exception as exc:
            QMessageBox.critical(self, "خطأ في التصدير", f"تعذر تصدير الملف:\n{exc}")
            return

        QMessageBox.information(self, "تم التصدير", f"تم تصدير التقرير إلى:\n{filepath}")
