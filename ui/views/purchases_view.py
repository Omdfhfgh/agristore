"""
Add Product / Purchases & Supplier Stock Receiving View (إضافة منتج وتوريد المخزون)
Implements:
- Requirement 3: Delete Selected Item in Purchases ('حذف البند المحدد') with Arabic warning if none selected
- Requirement 5: Alphabetical Product Sorting (Arabic first, then English)
- Requirement 7B & 10: 'إضافة منتج' presentation, searchable product selector dialog, and
  'إضافة منتج جديد' workflow that opens ProductDialog and returns to the intact purchase draft
- Requirement 14: Separate batch & expiry date entry for each received lot without overwriting existing batch expiry dates
"""
from datetime import date
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QPushButton,
    QLineEdit, QComboBox, QDoubleSpinBox, QDateEdit, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QMessageBox, QSplitter,
    QDialog
)
from PySide6.QtCore import Qt, QDate, Signal
from database.db_manager import DatabaseManager
from database.repositories.product_repo import ProductRepository
from database.repositories.purchase_repo import PurchaseRepository
from database.repositories.finance_repos import SupplierRepository
from ui.dialogs.contact_dialogs import SupplierDialog
from ui.dialogs.product_dialog import ProductDialog
from utils.arabic_search import matches_arabic_query, sort_products_alphabetically
from utils.icon_loader import format_number
from utils.table_utils import configure_table_columns
from utils.date_format import fmt_date


class PurchaseProductSelectorDialog(QDialog):
    """
    Searchable product selection dialog for the Purchasing / Add-Product workflow (Requirements 7B & 10).
    Allows searching and selecting an existing product OR clicking 'إضافة منتج جديد' to create a new product
    in ProductDialog and return directly to the current purchase draft.
    """

    def __init__(self, parent=None, initial_query: str = ""):
        super().__init__(parent)
        self.prod_repo = ProductRepository()
        self.db = DatabaseManager.get_instance()
        self.all_products = []
        self.filtered_products = []
        self.selected_product = None
        self.newly_created_product_id = None

        self.setWindowTitle("إضافة منتج للمشتريات - اختيار أو تعريف صنف")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setModal(True)
        self.setMinimumSize(680, 460)
        self.resize(740, 500)

        self._build_ui(initial_query)
        self.reload_products()

    def _build_ui(self, initial_query: str):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        hdr = QLabel("📦 اختيار منتج لإضافته للتوريد الحالي أو تعريف منتج جديد")
        hdr.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-size: 10pt; font-weight: bold; padding: 7px 12px; border-radius: 4px;"
        )
        layout.addWidget(hdr)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("🔍 ابحث باسم المنتج أو الكود أو الباركود...")
        self.inp_search.setClearButtonEnabled(True)
        if initial_query:
            self.inp_search.setText(initial_query)
        self.inp_search.textChanged.connect(self._apply_filter)

        self.btn_new_product = QPushButton("➕ إضافة منتج جديد")
        self.btn_new_product.setCursor(Qt.PointingHandCursor)
        self.btn_new_product.setMinimumHeight(32)
        self.btn_new_product.setStyleSheet(
            "background-color: #20B96B; color: #ffffff; font-weight: bold; font-size: 9pt; padding: 4px 14px; border-radius: 4px; border: none;"
        )
        self.btn_new_product.clicked.connect(self.open_create_new_product)

        top_row.addWidget(QLabel("بحث:"))
        top_row.addWidget(self.inp_search, 1)
        top_row.addWidget(self.btn_new_product, 0)
        layout.addLayout(top_row)

        self.tbl_products = QTableWidget(0, 6, self)
        configure_table_columns(self.tbl_products, [
            ("كود المنتج", "interactive", 95, 100),
            ("اسم المنتج", "stretch", 180, 200),
            ("التصنيف", "interactive", 110, 120),
            ("الوحدة", "interactive", 80, 90),
            ("الكمية المتاحة", "interactive", 100, 105),
            ("سعر الشراء", "interactive", 100, 105),
        ], default_row_height=25)
        self.tbl_products.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_products.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_products.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_products.setAlternatingRowColors(True)
        self.tbl_products.doubleClicked.connect(self.confirm_selection)
        layout.addWidget(self.tbl_products, 1)

        footer = QFrame(self)
        footer.setStyleSheet("QFrame { background-color: #e6ecf5; border-top: 1px solid #b8c4d4; border-radius: 4px; }")
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(8, 6, 8, 6)
        f_lay.setSpacing(8)

        lbl_hint = QLabel("انقر مرتين على المنتج لاختياره، أو اضغط «إضافة منتج جديد» إذا لم يكن مسجلاً.")
        lbl_hint.setStyleSheet("color: #334155; font-size: 8.5pt; border: none;")
        f_lay.addWidget(lbl_hint)
        f_lay.addStretch(1)

        self.btn_select = QPushButton("✔ اختيار المنتج وإضافته")
        self.btn_select.setCursor(Qt.PointingHandCursor)
        self.btn_select.setMinimumSize(150, 32)
        self.btn_select.setDefault(True)
        self.btn_select.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 4px 12px;"
        )
        self.btn_select.clicked.connect(self.confirm_selection)

        self.btn_cancel = QPushButton("إلغاء")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setMinimumSize(90, 32)
        self.btn_cancel.setStyleSheet(
            "background-color: #E94B5A; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 4px 12px;"
        )
        self.btn_cancel.clicked.connect(self.reject)

        f_lay.addWidget(self.btn_select)
        f_lay.addWidget(self.btn_cancel)
        layout.addWidget(footer)

    def reload_products(self, select_product_id: int = None):
        self.all_products = sort_products_alphabetically(self.prod_repo.get_products(limit=1000))
        self._apply_filter(select_product_id=select_product_id)

    def _apply_filter(self, _text: str = "", select_product_id: int = None):
        query = self.inp_search.text().strip()
        self.filtered_products = [
            p for p in self.all_products
            if not query or matches_arabic_query(
                query, p.get("name"), p.get("code"), p.get("barcode"), p.get("active_ingredient")
            )
        ]
        self.tbl_products.setRowCount(len(self.filtered_products))
        row_to_select = 0 if self.filtered_products else -1

        for idx, p in enumerate(self.filtered_products):
            c_item = QTableWidgetItem(str(p.get("code") or ""))
            c_item.setData(Qt.UserRole, p)
            c_item.setTextAlignment(Qt.AlignCenter)
            self.tbl_products.setItem(idx, 0, c_item)
            self.tbl_products.setItem(idx, 1, QTableWidgetItem(str(p.get("name") or "")))
            self.tbl_products.setItem(idx, 2, QTableWidgetItem(str(p.get("category_name") or "-")))
            self.tbl_products.setItem(idx, 3, QTableWidgetItem(str(p.get("unit_name") or "عبوة")))
            self.tbl_products.setItem(idx, 4, QTableWidgetItem(format_number(float(p.get("available_quantity") or 0.0))))
            self.tbl_products.setItem(idx, 5, QTableWidgetItem(f"{float(p.get('purchase_price') or 0.0):.2f}"))
            if select_product_id is not None and p.get("id") == select_product_id:
                row_to_select = idx

        if row_to_select >= 0:
            self.tbl_products.selectRow(row_to_select)

    def open_create_new_product(self):
        dlg = ProductDialog(None, self, from_purchase_workflow=True)
        if dlg.exec() == QDialog.Accepted and dlg.saved_product_id is not None:
            self.newly_created_product_id = dlg.saved_product_id
            self.inp_search.blockSignals(True)
            self.inp_search.clear()
            self.inp_search.blockSignals(False)
            self.reload_products(select_product_id=dlg.saved_product_id)
            new_prod = self.prod_repo.get_product_by_id(dlg.saved_product_id)
            if new_prod:
                self.selected_product = new_prod
                self.accept()

    def confirm_selection(self):
        row = self.tbl_products.currentRow()
        if row < 0 or row >= len(self.filtered_products):
            QMessageBox.information(self, "تنبيه", "يرجى اختيار منتج من القائمة أو الضغط على «إضافة منتج جديد».")
            return
        self.selected_product = self.filtered_products[row]
        self.accept()


class PurchasesView(QWidget):
    purchase_completed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.prod_repo = ProductRepository()
        self.db = DatabaseManager.get_instance()
        self.pur_repo = PurchaseRepository()
        self.sup_repo = SupplierRepository()
        self.all_products = []
        self.cart_lines = []

        self.setLayoutDirection(Qt.RightToLeft)
        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(6)

        splitter = QSplitter(Qt.Vertical, self)

        # Top Section: Add Product / Stock Receiving & Purchase Entry
        top_frame = QFrame(self)
        top_frame.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }")
        top_lay = QVBoxLayout(top_frame)
        top_lay.setContentsMargins(8, 6, 8, 6)
        top_lay.setSpacing(6)

        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(8)
        self.lbl_heading = QLabel("📦 إضافة منتج وتوريد دفعات جديدة للمخزن")
        self.lbl_heading.setStyleSheet("color: #1685E5; font-weight: bold; font-size: 10pt; border: none;")
        hdr_row.addWidget(self.lbl_heading)
        hdr_row.addStretch(1)
        top_lay.addLayout(hdr_row)

        # Row 1: Product Search + Product Combo + Expiry + Qty + Cost + Two Buttons ("إدراج" & "إضافة منتج جديد")
        entry_row = QHBoxLayout()
        entry_row.setSpacing(6)

        self.inp_prod_search = QLineEdit()
        self.inp_prod_search.setPlaceholderText("🔍 بحث عن صنف...")
        self.inp_prod_search.setClearButtonEnabled(True)
        self.inp_prod_search.setMaximumWidth(150)
        self.inp_prod_search.textChanged.connect(self._filter_product_combo)

        self.cmb_product = QComboBox()
        self.cmb_product.setMinimumWidth(210)
        self.cmb_product.currentIndexChanged.connect(self._on_product_changed)

        # Batch input kept hidden for backward compatibility with programmatic access/tests
        self.inp_batch = QLineEdit()
        self.inp_batch.setVisible(False)

        self.dt_expiry = QDateEdit()
        self.dt_expiry.setCalendarPopup(True)
        self.dt_expiry.setDisplayFormat("dd/MM/yyyy")
        self.dt_expiry.setDate(QDate.currentDate().addDays(self.db.get_default_expiry_days()))

        self.spn_qty = QDoubleSpinBox()
        self.spn_qty.setRange(1.0, 100000.0)
        self.spn_qty.setDecimals(0)
        self.spn_qty.setValue(20.0)
        self.spn_qty.setMaximumWidth(85)

        self.spn_cost = QDoubleSpinBox()
        self.spn_cost.setRange(0.0, 1000000.0)
        self.spn_cost.setDecimals(2)
        self.spn_cost.setMaximumWidth(95)
        self.spn_cost.setStyleSheet("background-color: #fbf1b1; font-weight: bold;")

        # Requirement 4A: Exactly TWO visible buttons: "إدراج" and "إضافة منتج جديد"
        self.btn_add = QPushButton("➕ إدراج")
        self.btn_add.setCursor(Qt.PointingHandCursor)
        self.btn_add.setFixedHeight(28)
        self.btn_add.setToolTip("إدراج الصنف المحدد في جدول بنود التوريد الحالي")
        self.btn_add.setStyleSheet(
            "background-color: #20B96B; color: #ffffff; font-weight: bold; padding: 0 14px; border-radius: 4px; border: none;"
        )
        self.btn_add.clicked.connect(self.add_line)

        self.btn_new_catalog_product = QPushButton("➕ إضافة منتج جديد")
        self.btn_new_catalog_product.setCursor(Qt.PointingHandCursor)
        self.btn_new_catalog_product.setFixedHeight(28)
        self.btn_new_catalog_product.setToolTip("تعريف منتج جديد غير موجود في الدليل وإضافته للتوريد الحالي مباشرة")
        self.btn_new_catalog_product.setStyleSheet(
            "background-color: #0d9488; color: #ffffff; font-weight: bold; padding: 0 12px; border-radius: 4px; border: none;"
        )
        self.btn_new_catalog_product.clicked.connect(self.open_new_product_dialog_directly)

        # Kept as hidden objects for backwards compatibility with tests and callers
        self.btn_open_product_selector = QPushButton("➕ إضافة منتج")
        self.btn_open_product_selector.setVisible(False)
        self.btn_open_product_selector.clicked.connect(self.open_product_selector_dialog)

        self.btn_remove_line = QPushButton("🗑 حذف البند المحدد")
        self.btn_remove_line.setVisible(False)
        self.btn_remove_line.clicked.connect(self.remove_selected_line)

        entry_row.addWidget(self.inp_prod_search)
        entry_row.addWidget(QLabel("الصنف:"))
        entry_row.addWidget(self.cmb_product, 2)
        entry_row.addWidget(QLabel("الصلاحية:"))
        entry_row.addWidget(self.dt_expiry)
        entry_row.addWidget(QLabel("الكمية:"))
        entry_row.addWidget(self.spn_qty)
        entry_row.addWidget(QLabel("تكلفة الوحدة:"))
        entry_row.addWidget(self.spn_cost)
        entry_row.addWidget(self.btn_add)
        entry_row.addWidget(self.btn_new_catalog_product)
        top_lay.addLayout(entry_row)

        # Lines Table with dedicated 8th Action Column ('إجراء')
        self.tbl_lines = QTableWidget(self)
        configure_table_columns(self.tbl_lines, [
            ("م", "interactive", 40, 45),
            ("اسم الصنف", "stretch", 180, 200),
            ("رقم التشغيلة (Lot)", "interactive", 140, 150),
            ("تاريخ الصلاحية", "interactive", 110, 115),
            ("الكمية", "interactive", 75, 80),
            ("تكلفة الوحدة", "interactive", 90, 95),
            ("الإجمالي", "interactive", 100, 105),
            ("إجراء", "interactive", 75, 80),
        ], default_row_height=26)
        self.tbl_lines.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_lines.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_lines.setEditTriggers(QAbstractItemView.NoEditTriggers)
        top_lay.addWidget(self.tbl_lines, 1)
        self.tbl_lines.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_lines.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_lines.setEditTriggers(QAbstractItemView.NoEditTriggers)
        top_lay.addWidget(self.tbl_lines, 1)

        # Supplier & Save Row
        sup_row = QHBoxLayout()
        sup_row.setSpacing(8)

        self.cmb_supplier = QComboBox()
        self.cmb_supplier.setMinimumWidth(220)

        self.btn_quick_supplier = QPushButton("➕ مورد جديد")
        self.btn_quick_supplier.setCursor(Qt.PointingHandCursor)
        self.btn_quick_supplier.setFixedHeight(28)
        self.btn_quick_supplier.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-weight: bold; padding: 0 10px; border-radius: 4px; border: none;"
        )
        self.btn_quick_supplier.clicked.connect(self._open_quick_supplier_dialog)

        self.lbl_total = QLabel("إجمالي الفاتورة: 0.00 جنيه")
        self.lbl_total.setMinimumWidth(160)
        self.lbl_total.setStyleSheet(
            "background-color: #e0f2fe; color: #0369a1; font-weight: bold; padding: 4px 10px; border-radius: 4px; border: 1px solid #7dd3fc;"
        )

        self.spn_paid = QDoubleSpinBox()
        self.spn_paid.setRange(0.0, 10000000.0)
        self.spn_paid.setDecimals(2)

        self.btn_save = QPushButton("💾 حفظ التوريد وإضافة المنتجات للمخزن")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setFixedHeight(32)
        self.btn_save.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-weight: bold; padding: 0 14px; border-radius: 4px; border: none;"
        )
        self.btn_save.clicked.connect(self.save_purchase)

        sup_row.addWidget(QLabel("المورد / الشركة:"))
        sup_row.addWidget(self.cmb_supplier)
        sup_row.addWidget(self.btn_quick_supplier)
        sup_row.addWidget(self.lbl_total)
        sup_row.addWidget(QLabel("المدفوع للمورد:"))
        sup_row.addWidget(self.spn_paid)
        sup_row.addStretch(1)
        sup_row.addWidget(self.btn_save)
        top_lay.addLayout(sup_row)

        splitter.addWidget(top_frame)

        # Bottom Section: Purchase Invoices History
        bot_frame = QFrame(self)
        bot_frame.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }")
        bot_lay = QVBoxLayout(bot_frame)
        bot_lay.setContentsMargins(8, 6, 8, 6)

        lbl_hist = QLabel("📦 سجل فواتير التوريد وإضافة المنتجات السابقة")
        lbl_hist.setStyleSheet("color: #0f172a; font-weight: bold; font-size: 9pt; border: none;")
        bot_lay.addWidget(lbl_hist)

        self.tbl_history = QTableWidget(self)
        configure_table_columns(self.tbl_history, [
            ("رقم فاتورة الشراء", "interactive", 120, 130),
            ("التاريخ", "interactive", 95, 100),
            ("اسم المورد", "stretch", 160, 180),
            ("عدد الأصناف", "interactive", 85, 90),
            ("الإجمالي", "interactive", 100, 105),
            ("المدفوع", "interactive", 100, 105),
            ("المتبقي للمورد", "interactive", 110, 115),
        ], default_row_height=24)
        self.tbl_history.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_history.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_history.setEditTriggers(QAbstractItemView.NoEditTriggers)
        bot_lay.addWidget(self.tbl_history, 1)

        splitter.addWidget(bot_frame)
        splitter.setSizes([330, 210])
        main_layout.addWidget(splitter, 1)

    def refresh_data(self, select_product_id: int = None):
        current_prod = self.cmb_product.currentData()
        target_prod_id = select_product_id if select_product_id is not None else (current_prod["id"] if current_prod else None)

        self.all_products = sort_products_alphabetically(self.prod_repo.get_products(limit=1000))
        self._filter_product_combo(select_product_id=target_prod_id)

        selected_sup = self.cmb_supplier.currentData()
        self.cmb_supplier.clear()
        for s in self.sup_repo.get_suppliers():
            bal = float(s.get("balance", 0.0))
            if bal > 0.001:
                b_desc = f"مستحق له: {bal:,.2f}"
            elif bal < -0.001:
                b_desc = f"رصيد لنا/مقدم: {abs(bal):,.2f}"
            else:
                b_desc = "خالص"
            self.cmb_supplier.addItem(f"{s['name']} ({b_desc})", s["id"])
        if selected_sup is not None:
            idx = self.cmb_supplier.findData(selected_sup)
            if idx >= 0:
                self.cmb_supplier.setCurrentIndex(idx)

        purchases = self.pur_repo.get_purchases(limit=100)
        self.tbl_history.setRowCount(len(purchases))
        for idx, pur in enumerate(purchases):
            self.tbl_history.setItem(idx, 0, QTableWidgetItem(pur["invoice_number"]))
            self.tbl_history.setItem(idx, 1, QTableWidgetItem(fmt_date(pur["date"])))
            self.tbl_history.setItem(idx, 2, QTableWidgetItem(pur.get("supplier_name") or "-"))
            self.tbl_history.setItem(idx, 3, QTableWidgetItem(str(pur.get("item_count", 0))))
            self.tbl_history.setItem(idx, 4, QTableWidgetItem(f"{float(pur['total']):.2f}"))
            self.tbl_history.setItem(idx, 5, QTableWidgetItem(f"{float(pur['paid_amount']):.2f}"))
            rem = float(pur.get("remaining_amount", 0.0))
            if rem > 0.001:
                rem_str = f"{rem:.2f}"
            elif rem < -0.001:
                rem_str = f"مقدم: {abs(rem):.2f}"
            else:
                rem_str = "0.00 (خالص)"
            self.tbl_history.setItem(idx, 6, QTableWidgetItem(rem_str))

    def _filter_product_combo(self, _text: str = "", select_product_id: int = None):
        query = self.inp_prod_search.text().strip() if hasattr(self, "inp_prod_search") else ""
        self.cmb_product.blockSignals(True)
        self.cmb_product.clear()
        selected_idx = -1
        for p in self.all_products:
            if not query or matches_arabic_query(
                query, p.get("name"), p.get("code"), p.get("barcode"), p.get("active_ingredient")
            ):
                self.cmb_product.addItem(f"{p['name']} [{p['code']}]", p)
                if select_product_id is not None and p.get("id") == select_product_id:
                    selected_idx = self.cmb_product.count() - 1
        if selected_idx >= 0:
            self.cmb_product.setCurrentIndex(selected_idx)
        self.cmb_product.blockSignals(False)
        self._on_product_changed()

    def select_product_by_id(self, product_id: int) -> bool:
        """Selects a product by ID in cmb_product (clearing search filter if needed)."""
        if self.inp_prod_search.text().strip():
            self.inp_prod_search.blockSignals(True)
            self.inp_prod_search.clear()
            self.inp_prod_search.blockSignals(False)
        self.refresh_data(select_product_id=product_id)
        cur = self.cmb_product.currentData()
        return bool(cur and cur.get("id") == product_id)

    def open_product_selector_dialog(self, auto_add_to_draft: bool = True):
        """
        Requirement 7B & 10:
        Opens a searchable list of existing products with an 'إضافة منتج جديد' button.
        Preserves the current purchase draft intact and selects/adds the chosen or newly created product.
        """
        dlg = PurchaseProductSelectorDialog(
            parent=self.window(),
            initial_query=self.inp_prod_search.text().strip(),
        )
        if dlg.exec() == QDialog.Accepted and dlg.selected_product:
            prod = dlg.selected_product
            self.select_product_by_id(prod["id"])
            if auto_add_to_draft:
                self.add_line()
            return prod
        return None

    def open_new_product_dialog_directly(self, auto_add_to_draft: bool = True):
        """
        Opens ProductDialog directly from the purchasing screen without losing the current purchase draft,
        then selects the newly created product and adds it to the purchase draft if requested.
        """
        dlg = ProductDialog(None, self.window(), from_purchase_workflow=True)
        if dlg.exec() == QDialog.Accepted and dlg.saved_product_id is not None:
            self.select_product_by_id(dlg.saved_product_id)
            if auto_add_to_draft:
                self.add_line()
            return self.prod_repo.get_product_by_id(dlg.saved_product_id)
        return None

    def _open_quick_supplier_dialog(self):
        dlg = SupplierDialog(parent=self.window())
        if dlg.exec() == QDialog.Accepted:
            self.refresh_data()
            if dlg.saved_supplier_id:
                idx = self.cmb_supplier.findData(dlg.saved_supplier_id)
                if idx >= 0:
                    self.cmb_supplier.setCurrentIndex(idx)

    def _on_product_changed(self):
        p = self.cmb_product.currentData()
        if p:
            self.spn_cost.setValue(float(p.get("purchase_price", 0.0)))

    def generate_batch_number(self, product_id: int, expiry_date: str = None) -> str:
        """
        Requirement 4D:
        Automatically generates a unique batch/lot identifier following numbering conventions:
        Distinguishes product and expiry date without manual entry.
        """
        today_str = date.today().strftime("%Y%m%d")
        seq = len(self.cart_lines) + 1
        if expiry_date:
            exp_clean = expiry_date.replace("-", "")[2:]
            return f"LOT-{today_str}-P{product_id}-E{exp_clean}"
        return f"LOT-{today_str}-P{product_id}-{seq:02d}"

    def add_line(self):
        p = self.cmb_product.currentData()
        if not p:
            return
        qty = float(self.spn_qty.value())
        cost = float(self.spn_cost.value())
        exp_date = self.dt_expiry.date().toString("yyyy-MM-dd") if int(p.get("has_expiry", 1) or 1) == 1 else None
        
        # If test or programmatic code set inp_batch explicitly, consume it; otherwise auto-generate unique batch
        explicit_batch = self.inp_batch.text().strip() if hasattr(self, "inp_batch") else ""

        # Same product AND same expiry date = the same lot: merge into the existing row
        # (mirrors the sales cart). A different expiry date stays a separate lot row.
        merged_row = None
        for idx, line in enumerate(self.cart_lines):
            if line.get("product_id") == p["id"] and (line.get("expiry_date") or None) == (exp_date or None):
                merged_row = idx
                old_qty = float(line.get("quantity") or 0.0)
                old_cost = float(line.get("unit_cost") or 0.0)
                new_qty = old_qty + qty
                # The row total stays exactly what was entered for both entries;
                # the unit cost becomes the weighted average of the merged lot.
                new_total = round(old_qty * old_cost + qty * cost, 2)
                line["quantity"] = new_qty
                line["unit_cost"] = round(new_total / new_qty, 4) if new_qty > 0 else cost
                line["total_cost"] = new_total
                break

        if merged_row is None:
            if explicit_batch:
                batch_no = explicit_batch
                self.inp_batch.clear()
            else:
                batch_no = self.generate_batch_number(p["id"], exp_date)
            self.cart_lines.append({
                "product_id": p["id"],
                "product_name": p["name"],
                "unit_name": p.get("unit_name") or "عبوة",
                "batch_number": batch_no,
                "expiry_date": exp_date,
                "quantity": qty,
                "unit_cost": cost,
                "total_cost": round(qty * cost, 2),
            })
        elif explicit_batch:
            self.inp_batch.clear()

        self._refresh_lines()
        if self.tbl_lines.rowCount() > 0:
            self.tbl_lines.selectRow(merged_row if merged_row is not None else self.tbl_lines.rowCount() - 1)

    def remove_line_at(self, row_index: int) -> bool:
        """Removes a single line from the current purchase draft by index and updates totals."""
        if 0 <= row_index < len(self.cart_lines):
            self.cart_lines.pop(row_index)
            self._refresh_lines()
            if self.tbl_lines.rowCount() > 0:
                next_row = min(row_index, self.tbl_lines.rowCount() - 1)
                self.tbl_lines.selectRow(next_row)
            return True
        return False

    def remove_selected_line(self) -> bool:
        """
        Requirement 3:
        Deletes the currently selected item from the purchase-entry table.
        Shows a clear Arabic message if no row is selected and updates totals immediately.
        """
        row = self.tbl_lines.currentRow()
        if row < 0 or row >= len(self.cart_lines):
            QMessageBox.information(self, "تنبيه", "يرجى تحديد بند من جدول المشتريات أولاً لحذفه.")
            return False
        return self.remove_line_at(row)

    def _refresh_lines(self):
        self.tbl_lines.setRowCount(len(self.cart_lines))
        for idx, l in enumerate(self.cart_lines):
            self.tbl_lines.setItem(idx, 0, QTableWidgetItem(str(idx + 1)))
            self.tbl_lines.setItem(idx, 1, QTableWidgetItem(l["product_name"]))
            self.tbl_lines.setItem(idx, 2, QTableWidgetItem(l["batch_number"]))
            self.tbl_lines.setItem(idx, 3, QTableWidgetItem(fmt_date(l.get("expiry_date"), "بدون صلاحية")))
            self.tbl_lines.setItem(idx, 4, QTableWidgetItem(format_number(l["quantity"])))
            self.tbl_lines.setItem(idx, 5, QTableWidgetItem(f"{l['unit_cost']:.2f}"))
            self.tbl_lines.setItem(idx, 6, QTableWidgetItem(f"{l['total_cost']:.2f}"))

            # Column 7: Dedicated row delete button ("حذف" with trash icon)
            btn_del = QPushButton("🗑 حذف")
            btn_del.setCursor(Qt.PointingHandCursor)
            btn_del.setStyleSheet(
                "QPushButton { background-color: #fee2e2; color: #dc2626; border: 1px solid #fca5a5; "
                "border-radius: 3px; font-size: 8.5pt; font-weight: bold; padding: 2px 6px; } "
                "QPushButton:hover { background-color: #dc2626; color: #ffffff; }"
            )
            btn_del.setToolTip("حذف هذا البند من مسودة التوريد الحالية")
            btn_del.clicked.connect(lambda checked=False, row=idx: self.remove_line_at(row))
            self.tbl_lines.setCellWidget(idx, 7, btn_del)

        total = sum(x["total_cost"] for x in self.cart_lines)
        total_text = f"إجمالي الفاتورة: {total:,.2f} جنيه"
        self.lbl_total.setText(total_text)
        req_w = self.lbl_total.fontMetrics().horizontalAdvance(total_text) + 26
        self.lbl_total.setMinimumWidth(max(160, req_w))
        self.spn_paid.setValue(total)

    def save_purchase(self):
        if not self.cart_lines:
            QMessageBox.warning(self, "تنبيه", "يرجى إضافة صنف واحد على الأقل لفاتورة المشتريات.")
            return
        sup_id = self.cmb_supplier.currentData()
        total = sum(x["total_cost"] for x in self.cart_lines)
        paid = self.spn_paid.value()

        try:
            pur_id, pur_no = self.pur_repo.create_purchase({
                "supplier_id": sup_id,
                "date": date.today().strftime("%Y-%m-%d"),
                "subtotal": total,
                "discount": 0.0,
                "total": total,
                "paid_amount": paid,
            }, self.cart_lines)
            self.cart_lines.clear()
            self._refresh_lines()
            self.refresh_data()
            self.purchase_completed.emit()
            QMessageBox.information(self, "تم التوريد", f"تم حفظ فاتورة التوريد رقم {pur_no} وإضافة التشغيلات للمخزن بنجاح!")
        except Exception as e:
            QMessageBox.critical(self, "خطأ", str(e))


