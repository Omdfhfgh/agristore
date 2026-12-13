"""
Customers, Suppliers, Expenses, and Financial Reports Views
Provides complete accounting, debt/payable tracking, and historical profit reporting.
"""
from __future__ import annotations
from datetime import date
from PySide2.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QPushButton,
    QLineEdit, QComboBox, QDoubleSpinBox, QDateEdit, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QMessageBox, QGridLayout,
    QDialog, QMenu
)
from PySide2.QtCore import Qt, QDate, Signal
from PySide2.QtGui import QFont, QColor, QBrush
from database.db_manager import DatabaseManager
from database.repositories.finance_repos import CustomerRepository, SupplierRepository, ExpenseRepository
from services.report_service import ReportService
from ui.dialogs.contact_dialogs import CustomerDialog, SupplierDialog, ExpenseDialog
from ui.dialogs.statement_dialogs import CustomerStatementDialog, SupplierStatementDialog
from utils.icon_loader import format_currency
from utils.table_utils import configure_table_columns, adjust_table_column_widths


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
            b_item = QTableWidgetItem(f"{bal:,.2f}")
            b_item.setFont(QFont("Segoe UI", 9, QFont.Bold))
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
        if dlg.exec_() == QDialog.Accepted:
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
        if dlg.exec_() == QDialog.Accepted:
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
        dlg.exec_()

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
                b_text = f"{bal:,.2f} (مستحق للمورد)"
                b_item = QTableWidgetItem(b_text)
                b_item.setFont(QFont("Segoe UI", 9, QFont.Bold))
                b_item.setForeground(QBrush(QColor("#dc2626")))
            elif bal < -0.001:
                b_text = f"{abs(bal):,.2f} (رصيد لنا / مقدم)"
                b_item = QTableWidgetItem(b_text)
                b_item.setFont(QFont("Segoe UI", 9, QFont.Bold))
                b_item.setForeground(QBrush(QColor("#16a34a")))
            else:
                b_text = "0.00 (خالص)"
                b_item = QTableWidgetItem(b_text)
                b_item.setFont(QFont("Segoe UI", 9))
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
        if dlg.exec_() == QDialog.Accepted:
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
        if dlg.exec_() == QDialog.Accepted:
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
        dlg.exec_()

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
            self.table.setItem(i, 1, QTableWidgetItem(r.get("date") or "-"))
            self.table.setItem(i, 2, QTableWidgetItem(r.get("category") or "-"))
            self.table.setItem(i, 3, QTableWidgetItem(r.get("title") or "-"))
            self.table.setItem(i, 4, QTableWidgetItem(r.get("payment_method") or "نقدي"))
            self.table.setItem(i, 5, QTableWidgetItem(r.get("notes") or "-"))
            amt_item = QTableWidgetItem(f"{amt:,.2f}")
            amt_item.setForeground(QBrush(QColor("#dc2626")))
            amt_item.setFont(QFont("Segoe UI", 9, QFont.Bold))
            self.table.setItem(i, 6, amt_item)

        if hasattr(self, "lbl_total_expenses"):
            self.lbl_total_expenses.setText(f"إجمالي المصروفات المعروضة: {total_amt:,.2f} ج.م")

    def open_add_expense_dialog(self):
        dlg = ExpenseDialog(parent=self.window())
        if dlg.exec_() == QDialog.Accepted:
            self.refresh_data()
            self.data_changed.emit()

    def add_expense(self):
        self.open_add_expense_dialog()


class ReportsView(QWidget):
    """
    Comprehensive Financial & Inventory Reports View.
    Clearly distinguishes Sales Revenue, Sales Returns, Net Sales, Cash Received, Credit Sales,
    Historical COGS, Gross Profit, Operating Expenses, and Net Profit.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.report_srv = ReportService()
        from database.repositories.sales_repo import SalesRepository
        self.sales_repo = SalesRepository()
        self.setLayoutDirection(Qt.RightToLeft)
        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(8)

        # Date Filter Bar
        filter_bar = QFrame(self)
        filter_bar.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }")
        f_lay = QHBoxLayout(filter_bar)
        f_lay.setContentsMargins(10, 6, 10, 6)

        lbl = QLabel("📊 التقارير المالية والمحاسبية والمرتجعات وتقييم المخزون والأرباح الفعلية")
        lbl.setStyleSheet("color: #1685E5; font-weight: bold; font-size: 9.5pt; border: none;")
        f_lay.addWidget(lbl)
        f_lay.addStretch(1)

        self.dt_from = QDateEdit()
        self.dt_from.setCalendarPopup(True)
        self.dt_from.setDisplayFormat("yyyy-MM-dd")
        self.dt_from.setDate(QDate.currentDate().addMonths(-1))

        self.dt_to = QDateEdit()
        self.dt_to.setCalendarPopup(True)
        self.dt_to.setDisplayFormat("yyyy-MM-dd")
        self.dt_to.setDate(QDate.currentDate())

        btn_apply = QPushButton("تحديث التقارير للفترة")
        btn_apply.setCursor(Qt.PointingHandCursor)
        btn_apply.setStyleSheet("background-color: #1685E5; color: #ffffff; font-weight: bold; padding: 5px 12px; border-radius: 4px; border: none;")
        btn_apply.clicked.connect(self.refresh_data)

        f_lay.addWidget(QLabel("من تاريخ:"))
        f_lay.addWidget(self.dt_from)
        f_lay.addWidget(QLabel("إلى تاريخ:"))
        f_lay.addWidget(self.dt_to)
        f_lay.addWidget(btn_apply)
        layout.addWidget(filter_bar)

        # Financial Cards Grid (10 distinct accounting metrics including Returns & Net Sales)
        grid = QGridLayout()
        grid.setSpacing(6)
        self.metric_labels = {}
        metrics_spec = [
            ("total_sales", "1. إجمالي إيرادات المبيعات", "#1685E5", "#eff6ff"),
            ("total_returns", "2. إجمالي مرتجعات المبيعات", "#b45309", "#fffbeb"),
            ("net_sales", "3. صافي المبيعات بعد المرتجعات", "#0369a1", "#f0f9ff"),
            ("cash_received", "4. النقدية المحصلة فعلياً", "#20B96B", "#f0fdf4"),
            ("credit_sales", "5. المبيعات الآجلة (ذمم العملاء)", "#d97706", "#fffbeb"),
            ("cogs", "6. صافي تكلفة البضاعة المباعة (COGS)", "#475569", "#f8fafc"),
            ("gross_profit", "7. مجمل الربح التجاري", "#0284c7", "#f0f9ff"),
            ("total_expenses", "8. المصروفات التشغيلية", "#E94B5A", "#fff1f2"),
            ("net_profit", "9. صافي الربح التقديري", "#15803d", "#dcfce7"),
            ("inventory_valuation_cost", "10. تقييم المخزون الحالي (بالتكلفة)", "#7c3aed", "#f5f3ff"),
        ]
        for idx, (key, title, color, bg) in enumerate(metrics_spec):
            box = QFrame(self)
            box.setStyleSheet(f"QFrame {{ background-color: {bg}; border: 1px solid #D9E3EF; border-right: 4px solid {color}; border-radius: 4px; }}")
            v = QVBoxLayout(box)
            v.setContentsMargins(8, 6, 8, 6)
            t_lbl = QLabel(title)
            t_lbl.setStyleSheet("color: #334155; font-size: 8pt; font-weight: bold; border: none;")
            v_lbl = QLabel("0.00 جنيه")
            v_lbl.setStyleSheet(f"color: {color}; font-size: 10.5pt; font-weight: bold; border: none;")
            v.addWidget(t_lbl)
            v.addWidget(v_lbl)
            self.metric_labels[key] = v_lbl
            grid.addWidget(box, idx // 5, idx % 5)

        layout.addLayout(grid)

        tables_split = QHBoxLayout()
        tables_split.setSpacing(8)

        # Left Table: Sales & Profit by Category Table
        cat_col = QVBoxLayout()
        lbl_cat = QLabel("📈 تحليل المبيعات والأرباح حسب التصنيف:")
        lbl_cat.setStyleSheet("color: #0f172a; font-weight: bold; font-size: 9pt;")
        cat_col.addWidget(lbl_cat)

        self.tbl_cat = QTableWidget(self)
        configure_table_columns(self.tbl_cat, [
            ("التصنيف", "stretch", 140, 160),
            ("عدد مرات البيع", "interactive", 110, 115),
            ("صافي الكميات المباعة", "interactive", 140, 145),
            ("صافي الإيرادات (جنيه)", "interactive", 145, 150),
            ("مجمل الربح الفعلي (جنيه)", "interactive", 155, 160),
        ], default_row_height=25)
        self.tbl_cat.setEditTriggers(QAbstractItemView.NoEditTriggers)
        cat_col.addWidget(self.tbl_cat, 1)

        # Right Table: Sales Returns Report
        ret_col = QVBoxLayout()
        lbl_ret = QLabel("↩️ سجل وتفاصيل مرتجعات المبيعات:")
        lbl_ret.setStyleSheet("color: #b45309; font-weight: bold; font-size: 9pt;")
        ret_col.addWidget(lbl_ret)

        self.tbl_returns = QTableWidget(self)
        configure_table_columns(self.tbl_returns, [
            ("رقم المرتجع", "interactive", 110, 115),
            ("التاريخ", "interactive", 100, 105),
            ("الفاتورة", "interactive", 115, 120),
            ("المنتج", "stretch", 170, 190),
            ("الكمية المرتجعة", "interactive", 120, 125),
            ("قيمة المرتجع", "interactive", 120, 125),
            ("حالة المخزون / السبب", "interactive", 150, 165),
        ], default_row_height=25)
        self.tbl_returns.setEditTriggers(QAbstractItemView.NoEditTriggers)
        ret_col.addWidget(self.tbl_returns, 1)

        tables_split.addLayout(cat_col, 1)
        tables_split.addLayout(ret_col, 1)
        layout.addLayout(tables_split, 1)

    def refresh_data(self):
        start_d = self.dt_from.date().toString("yyyy-MM-dd")
        end_d = self.dt_to.date().toString("yyyy-MM-dd")
        summary = self.report_srv.get_financial_summary(start_d, end_d)

        for key, lbl in self.metric_labels.items():
            val = float(summary.get(key, 0.0))
            lbl.setText(format_currency(val, True))

        cat_rows = self.report_srv.get_sales_by_category(start_d, end_d)
        self.tbl_cat.setRowCount(len(cat_rows))
        for i, r in enumerate(cat_rows):
            self.tbl_cat.setItem(i, 0, QTableWidgetItem(r["category_name"]))
            self.tbl_cat.setItem(i, 1, QTableWidgetItem(str(r["items_sold_count"])))
            self.tbl_cat.setItem(i, 2, QTableWidgetItem(f"{float(r['total_quantity']):g}"))
            self.tbl_cat.setItem(i, 3, QTableWidgetItem(f"{float(r['total_revenue']):,.2f}"))
            prof_item = QTableWidgetItem(f"{float(r['category_profit']):,.2f}")
            prof_item.setForeground(QBrush(QColor("#15803d")))
            prof_item.setFont(QFont("Segoe UI", 9, QFont.Bold))
            self.tbl_cat.setItem(i, 4, prof_item)

        if hasattr(self, "tbl_returns"):
            returns = self.sales_repo.get_sales_returns(limit=200)
            filtered_returns = [
                r for r in returns
                if start_d <= str(r.get("return_date", ""))[:10] <= end_d
            ]
            self.tbl_returns.setRowCount(len(filtered_returns))
            for idx, r in enumerate(filtered_returns):
                self.tbl_returns.setItem(idx, 0, QTableWidgetItem(r.get("return_number") or str(r["id"])))
                self.tbl_returns.setItem(idx, 1, QTableWidgetItem(str(r.get("return_date") or "")))
                self.tbl_returns.setItem(idx, 2, QTableWidgetItem(r.get("invoice_number") or "-"))
                self.tbl_returns.setItem(idx, 3, QTableWidgetItem(r.get("product_name") or ""))
                self.tbl_returns.setItem(idx, 4, QTableWidgetItem(f"{float(r.get('quantity', 0)):g}"))
                self.tbl_returns.setItem(idx, 5, QTableWidgetItem(f"{float(r.get('return_amount', 0)):,.2f}"))
                cond = "تالف (خارج المخزون)" if int(r.get("is_damaged", 0)) else "أعيد للمخزون"
                reason = r.get("reason") or ""
                self.tbl_returns.setItem(idx, 6, QTableWidgetItem(f"{cond} - {reason}" if reason else cond))

