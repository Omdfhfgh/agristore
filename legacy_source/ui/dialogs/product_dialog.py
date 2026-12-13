"""
Product Add / Edit Dialog & Category / Base Unit Management Dialogs
Supports general store products as well as technical/agricultural fields,
base unit management (add/delete/deactivate with reference protection),
live non-blocking warning when selling price is below purchase cost,
and multi-batch expiry visibility.
"""
from __future__ import annotations
from datetime import date
from PySide2.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLineEdit,
    QComboBox, QDoubleSpinBox, QCheckBox, QTextEdit, QPushButton,
    QLabel, QGroupBox, QDateEdit, QMessageBox, QWidget, QScrollArea,
    QFrame, QApplication, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView
)
from PySide2.QtCore import Qt, QDate
from PySide2.QtGui import QColor
from database.db_manager import DatabaseManager
from database.repositories.product_repo import ProductRepository
from database.repositories.batch_repo import BatchRepository
from database.repositories.movement_repo import MovementRepository
from utils.table_utils import configure_table_columns


class CategoryDialog(QDialog):
    """Compact Arabic dialog for creating a new product category on the fly."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.repo = ProductRepository()
        self.db = DatabaseManager.get_instance()
        self.saved_category_id = None
        self.saved_category_name = None

        self.setWindowTitle("إضافة تصنيف جديد")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setModal(True)
        self.setMinimumSize(420, 250)
        self.resize(450, 270)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        hdr = QLabel("إضافة تصنيف منتجات جديد")
        hdr.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-size: 10pt; font-weight: bold; padding: 6px 10px; border-radius: 4px;"
        )
        layout.addWidget(hdr)

        grp = QGroupBox("بيانات التصنيف")
        grid = QGridLayout(grp)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)

        self.inp_name = QLineEdit()
        self.inp_name.setPlaceholderText("مثال: بضائع عامة / أدوات ومعدات / مستلزمات *")

        self.inp_code = QLineEdit()
        self.inp_code.setPlaceholderText("اختياري - مثال: GEN أو BIO")

        self.inp_description = QLineEdit()
        self.inp_description.setPlaceholderText("اختياري - وصف مختصر للتصنيف")

        grid.addWidget(QLabel("اسم التصنيف *:"), 0, 0)
        grid.addWidget(self.inp_name, 0, 1)
        grid.addWidget(QLabel("كود التصنيف:"), 1, 0)
        grid.addWidget(self.inp_code, 1, 1)
        grid.addWidget(QLabel("الوصف:"), 2, 0)
        grid.addWidget(self.inp_description, 2, 1)
        layout.addWidget(grp, 1)

        footer = QFrame(self)
        footer.setStyleSheet("QFrame { background-color: #e6ecf5; border-top: 1px solid #b8c4d4; border-radius: 4px; }")
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(8, 6, 8, 6)
        f_lay.setSpacing(8)
        f_lay.addStretch(1)

        self.btn_save = QPushButton("حفظ التصنيف")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setMinimumSize(120, 32)
        self.btn_save.setDefault(True)
        self.btn_save.setStyleSheet(
            "background-color: #20B96B; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 4px 12px;"
        )
        self.btn_save.clicked.connect(self._on_save)

        self.btn_cancel = QPushButton("إلغاء")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setMinimumSize(90, 32)
        self.btn_cancel.setStyleSheet(
            "background-color: #E94B5A; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 4px 12px;"
        )
        self.btn_cancel.clicked.connect(self.reject)

        f_lay.addWidget(self.btn_save)
        f_lay.addWidget(self.btn_cancel)
        layout.addWidget(footer)

    def _on_save(self):
        name = self.inp_name.text().strip()
        code = self.inp_code.text().strip()
        desc = self.inp_description.text().strip()
        if not name:
            QMessageBox.warning(self, "بيانات ناقصة", "يرجى إدخال اسم التصنيف.")
            self.inp_name.setFocus()
            return
        try:
            new_id = self.repo.add_category(name=name, code=code, description=desc)
            self.saved_category_id = new_id
            self.saved_category_name = name
            self.accept()
        except ValueError as ve:
            QMessageBox.warning(self, "تنبيه", str(ve))
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذر حفظ التصنيف:\n{str(e)}")


class UnitDialog(QDialog):
    """
    Dialog for adding a new base unit and managing/deleting existing base units safely.
    Requirement 12:
    - Add a new base unit (preventing empty or duplicate names).
    - Delete unused base units or safely deactivate referenced units without breaking historical records.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.repo = ProductRepository()
        self.db = DatabaseManager.get_instance()
        self.saved_unit_id = None
        self.saved_unit_name = None
        self.units_modified = False

        self.setWindowTitle("إدارة وإضافة الوحدات الأساسية")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setModal(True)
        self.setMinimumSize(520, 420)
        self.resize(560, 450)
        self._build_ui()
        self._refresh_units_table()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        hdr = QLabel("إضافة وإدارة الوحدات الأساسية للأصناف")
        hdr.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-size: 10pt; font-weight: bold; padding: 6px 10px; border-radius: 4px;"
        )
        layout.addWidget(hdr)

        # Group 1: Add New Unit
        grp_add = QGroupBox("إضافة وحدة أساسية جديدة")
        grid = QGridLayout(grp_add)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)

        self.inp_name = QLineEdit()
        self.inp_name.setPlaceholderText("اسم الوحدة (مثال: قطعة، كرتونة، جالون، شيكارة) *")

        self.inp_symbol = QLineEdit()
        self.inp_symbol.setPlaceholderText("اختياري - رمز مختصر للوحدة")

        self.btn_save = QPushButton("➕ حفظ الوحدة الجديدة")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setMinimumHeight(30)
        self.btn_save.setDefault(True)
        self.btn_save.setStyleSheet(
            "background-color: #20B96B; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 4px 12px;"
        )
        self.btn_save.clicked.connect(self._on_add_unit)

        grid.addWidget(QLabel("اسم الوحدة *:"), 0, 0)
        grid.addWidget(self.inp_name, 0, 1)
        grid.addWidget(QLabel("رمز الوحدة:"), 1, 0)
        grid.addWidget(self.inp_symbol, 1, 1)
        grid.addWidget(self.btn_save, 0, 2, 2, 1)
        layout.addWidget(grp_add)

        # Group 2: Existing Units Table & Delete / Deactivate Actions
        grp_list = QGroupBox("الوحدات الأساسية المسجلة")
        v_list = QVBoxLayout(grp_list)
        v_list.setSpacing(6)

        self.tbl_units = QTableWidget(0, 4)
        configure_table_columns(self.tbl_units, [
            ("م", "interactive", 45, 50),
            ("اسم الوحدة", "stretch", 150, 180),
            ("الرمز", "interactive", 85, 90),
            ("الحالة", "interactive", 90, 100),
        ], default_row_height=24)
        self.tbl_units.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_units.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_units.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_units.setAlternatingRowColors(True)
        v_list.addWidget(self.tbl_units, 1)

        act_row = QHBoxLayout()
        self.btn_delete_unit = QPushButton("🗑 حذف الوحدة المحددة")
        self.btn_delete_unit.setCursor(Qt.PointingHandCursor)
        self.btn_delete_unit.setStyleSheet(
            "background-color: #D43C4B; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 5px 12px;"
        )
        self.btn_delete_unit.clicked.connect(self._on_delete_selected_unit)

        self.btn_deactivate_unit = QPushButton("إيقاف تفعيل الوحدة المحددة")
        self.btn_deactivate_unit.setCursor(Qt.PointingHandCursor)
        self.btn_deactivate_unit.setStyleSheet(
            "background-color: #d17a00; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 5px 12px;"
        )
        self.btn_deactivate_unit.clicked.connect(self._on_deactivate_selected_unit)

        act_row.addWidget(self.btn_delete_unit)
        act_row.addWidget(self.btn_deactivate_unit)
        act_row.addStretch(1)
        v_list.addLayout(act_row)
        layout.addWidget(grp_list, 1)

        footer = QFrame(self)
        footer.setStyleSheet("QFrame { background-color: #e6ecf5; border-top: 1px solid #b8c4d4; border-radius: 4px; }")
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(8, 6, 8, 6)
        f_lay.addStretch(1)

        self.btn_close = QPushButton("إغلاق")
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setMinimumSize(100, 32)
        self.btn_close.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 4px 12px;"
        )
        self.btn_close.clicked.connect(self._on_close)
        f_lay.addWidget(self.btn_close)
        layout.addWidget(footer)

    def _refresh_units_table(self):
        units = self.repo.get_units(include_inactive=True)
        self.tbl_units.setRowCount(0)
        for row_idx, u in enumerate(units):
            self.tbl_units.insertRow(row_idx)
            id_item = QTableWidgetItem(str(u["id"]))
            id_item.setData(Qt.UserRole, u["id"])
            id_item.setTextAlignment(Qt.AlignCenter)
            self.tbl_units.setItem(row_idx, 0, id_item)

            name_item = QTableWidgetItem(u.get("name") or "")
            self.tbl_units.setItem(row_idx, 1, name_item)

            sym_item = QTableWidgetItem(u.get("symbol") or "")
            sym_item.setTextAlignment(Qt.AlignCenter)
            self.tbl_units.setItem(row_idx, 2, sym_item)

            is_active = int(u.get("is_active", 1) if u.get("is_active") is not None else 1) == 1
            st_item = QTableWidgetItem("نشطة" if is_active else "موقوفة")
            st_item.setTextAlignment(Qt.AlignCenter)
            st_item.setForeground(QColor("#0a6e31" if is_active else "#a12020"))
            self.tbl_units.setItem(row_idx, 3, st_item)

    def _on_add_unit(self):
        name = self.inp_name.text().strip()
        sym = self.inp_symbol.text().strip() or name
        if not name:
            QMessageBox.warning(self, "بيانات ناقصة", "يرجى إدخال اسم الوحدة الأساسية.")
            self.inp_name.setFocus()
            return
        try:
            new_id = self.repo.add_unit(name=name, symbol=sym)
            self.saved_unit_id = new_id
            self.saved_unit_name = name
            self.units_modified = True
            self.inp_name.clear()
            self.inp_symbol.clear()
            self._refresh_units_table()
            self.accept()
        except ValueError as ve:
            QMessageBox.warning(self, "تنبيه", str(ve))
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذر حفظ الوحدة:\n{str(e)}")

    def _get_selected_unit_id(self):
        row = self.tbl_units.currentRow()
        if row < 0:
            return None, None
        item = self.tbl_units.item(row, 0)
        name_item = self.tbl_units.item(row, 1)
        return (item.data(Qt.UserRole) if item else None), (name_item.text() if name_item else "")

    def _on_delete_selected_unit(self):
        unit_id, unit_name = self._get_selected_unit_id()
        if not unit_id:
            QMessageBox.warning(self, "تنبيه", "يرجى تحديد وحدة من الجدول أولاً لحذفها.")
            return
        status = self.repo.get_unit_deletion_status(unit_id)
        if not status["can_delete"]:
            ans = QMessageBox.question(
                self,
                "تعذر حذف الوحدة المرتبطة",
                f"{status['reason']}\n\nهل ترغب في إيقاف تفعيل الوحدة ({unit_name}) بدلاً من حذفها مع الحفاظ على السجلات السابقة؟",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if ans == QMessageBox.Yes:
                self.repo.deactivate_unit(unit_id)
                self.units_modified = True
                self._refresh_units_table()
            return

        ans = QMessageBox.question(
            self,
            "تأكيد حذف الوحدة",
            f"هل أنت متأكد من حذف الوحدة الأساسية ({unit_name}) نهائياً؟",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ans == QMessageBox.Yes:
            try:
                self.repo.delete_unit(unit_id)
                self.units_modified = True
                self._refresh_units_table()
            except ValueError as ve:
                QMessageBox.warning(self, "تنبيه", str(ve))

    def _on_deactivate_selected_unit(self):
        unit_id, unit_name = self._get_selected_unit_id()
        if not unit_id:
            QMessageBox.warning(self, "تنبيه", "يرجى تحديد وحدة من الجدول أولاً.")
            return
        self.repo.deactivate_unit(unit_id)
        self.units_modified = True
        self._refresh_units_table()
        QMessageBox.information(self, "تم الإيقاف", f"تم إيقاف تفعيل الوحدة ({unit_name}) مع الحفاظ على السجلات التاريخية.")

    def _on_close(self):
        if self.units_modified or self.saved_unit_id is not None:
            self.accept()
        else:
            self.reject()


class ProductDialog(QDialog):
    PRICE_WARNING_TEXT = "تنبيه: سعر البيع أقل من سعر الشراء، وقد يؤدي ذلك إلى البيع بخسارة."

    def __init__(self, product_data: dict = None, parent=None, from_purchase_workflow: bool = False):
        super().__init__(parent)
        self.product_data = product_data
        self.is_edit = product_data is not None
        self.from_purchase_workflow = bool(from_purchase_workflow)
        self.saved_product_id = None
        self._is_saving = False

        self.repo = ProductRepository()
        self.db = DatabaseManager.get_instance()
        self.batch_repo = BatchRepository()
        self.mov_repo = MovementRepository()

        self.setWindowTitle("تعديل بيانات المنتج" if self.is_edit else "إضافة منتج جديد")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setModal(True)

        self._build_ui()
        self._apply_responsive_size()

        if self.is_edit:
            self._populate_data()
        else:
            self._generate_default_code()
        self._check_price_warning()

    def _apply_responsive_size(self):
        screen = self.screen() or QApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            # Suitable responsive sizing for 1366x768 laptops and DPI scaling
            target_w = min(860, max(640, int(avail.width() * 0.72)))
            target_h = min(680, max(480, int(avail.height() * 0.86)))
            self.setMinimumSize(640, 460)
            self.resize(target_w, target_h)
        else:
            self.setMinimumSize(600, 440)
            self.resize(820, 640)

    def center_on_parent(self):
        parent = self.parent()
        p_win = parent.window() if parent and hasattr(parent, "window") else parent
        screen = self.screen() or QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else None

        if p_win and p_win.isVisible():
            geo = p_win.geometry()
            x = geo.x() + (geo.width() - self.width()) // 2
            y = geo.y() + (geo.height() - self.height()) // 2
        elif avail:
            x = avail.left() + (avail.width() - self.width()) // 2
            y = avail.top() + (avail.height() - self.height()) // 2
        else:
            return

        if avail:
            x = max(avail.left() + 8, min(x, avail.right() - self.width() - 8))
            y = max(avail.top() + 8, min(y, avail.bottom() - self.height() - 8))

        self.move(x, y)

    def showEvent(self, event):
        super().showEvent(event)
        self.center_on_parent()

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(8)

        # 1. Fixed Header Banner
        header_text = (
            "إضافة منتج جديد إلى دليل الأصناف"
            if not self.is_edit
            else f"تعديل بيانات الصنف: {self.product_data.get('name', '')}"
        )
        header = QLabel(header_text)
        header.setStyleSheet("""
            background-color: #1685E5;
            color: #ffffff;
            font-size: 10.5pt;
            font-weight: bold;
            padding: 7px 12px;
            border-radius: 4px;
        """)
        main_layout.addWidget(header)

        # 2. Scrollable Form Content Area
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        scroll_content = QWidget()
        form_container = QVBoxLayout(scroll_content)
        form_container.setContentsMargins(4, 4, 4, 4)
        form_container.setSpacing(8)

        # Group 1: Basic Info (2-column compact grid)
        grp_basic = QGroupBox("البيانات الأساسية للصنف")
        grid1 = QGridLayout(grp_basic)
        grid1.setHorizontalSpacing(10)
        grid1.setVerticalSpacing(7)

        self.inp_code = QLineEdit()
        self.inp_code.setPlaceholderText("مثال: AG-026")
        self.inp_barcode = QLineEdit()
        self.inp_barcode.setPlaceholderText("اختياري - رقم الباركود الدولي")
        self.inp_name = QLineEdit()
        self.inp_name.setPlaceholderText("اسم المنتج أو الصنف *")

        self.cmb_category = QComboBox()
        self._reload_categories()

        self.btn_add_category = QPushButton("➕ تصنيف جديد")
        self.btn_add_category.setCursor(Qt.PointingHandCursor)
        self.btn_add_category.setFixedHeight(26)
        self.btn_add_category.setToolTip("إضافة تصنيف منتجات جديد")
        self.btn_add_category.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-weight: bold; font-size: 8.5pt; padding: 0 8px; border-radius: 4px; border: none;"
        )
        self.btn_add_category.clicked.connect(self.open_add_category_dialog)

        cat_widget = QWidget()
        cat_row = QHBoxLayout(cat_widget)
        cat_row.setContentsMargins(0, 0, 0, 0)
        cat_row.setSpacing(4)
        cat_row.addWidget(self.cmb_category, 1)
        cat_row.addWidget(self.btn_add_category, 0)

        self.cmb_brand = QComboBox()
        for b in self.repo.get_brands():
            self.cmb_brand.addItem(b["name"], b["id"])

        # Retain cmb_unit internally for database backward-compatibility
        self.cmb_unit = QComboBox()
        self._reload_units()

        grid1.addWidget(QLabel("اسم المنتج *:"), 0, 0)
        grid1.addWidget(self.inp_name, 0, 1, 1, 3)

        grid1.addWidget(QLabel("كود المنتج *:"), 1, 0)
        grid1.addWidget(self.inp_code, 1, 1, 1, 3)

        grid1.addWidget(QLabel("التصنيف:"), 2, 0)
        grid1.addWidget(cat_widget, 2, 1, 1, 3)

        grid1.setColumnStretch(1, 1)
        grid1.setColumnStretch(3, 1)
        form_container.addWidget(grp_basic)

        # Group 2: Technical Specs & Pricing
        grp_tech = QGroupBox("المواصفات الفنية والأسعار والحد الأدنى")
        grid2 = QGridLayout(grp_tech)
        grid2.setHorizontalSpacing(10)
        grid2.setVerticalSpacing(7)

        self.inp_active_ing = QLineEdit()
        self.inp_active_ing.setPlaceholderText("اختياري - المادة الفعالة أو المكونات الأساسية")
        self.inp_formulation = QLineEdit()
        self.inp_formulation.setPlaceholderText("اختياري - النوع أو الشكل أو الموديل")
        self.inp_pkg_size = QLineEdit()
        self.inp_pkg_size.setPlaceholderText("اختياري - مثال: عبوة 1 لتر، كيس 500 جم، شيكارة 25 كجم")

        self.spn_buy_price = QDoubleSpinBox()
        self.spn_buy_price.setRange(0.0, 1000000.0)
        self.spn_buy_price.setDecimals(2)
        self.spn_buy_price.setSuffix(" ج.م")
        self.spn_buy_price.setStyleSheet("background-color: #fbf1b1; font-weight: bold;")
        self.spn_buy_price.valueChanged.connect(self._check_price_warning)

        self.spn_sell_price = QDoubleSpinBox()
        self.spn_sell_price.setRange(0.0, 1000000.0)
        self.spn_sell_price.setDecimals(2)
        self.spn_sell_price.setSuffix(" ج.م")
        self.spn_sell_price.setStyleSheet("background-color: #d4f9d8; font-weight: bold;")
        self.spn_sell_price.valueChanged.connect(self._check_price_warning)

        self.spn_min_stock = QDoubleSpinBox()
        self.spn_min_stock.setRange(0.0, 100000.0)
        self.spn_min_stock.setDecimals(0)
        self.spn_min_stock.setValue(20)

        # Requirement 11: Non-blocking live warning when selling price < purchase cost
        self.lbl_price_warning = QLabel(self.PRICE_WARNING_TEXT)
        self.lbl_price_warning.setWordWrap(True)
        self.lbl_price_warning.setStyleSheet("""
            background-color: #fff3cd;
            color: #856404;
            border: 1px solid #ffeeba;
            border-radius: 4px;
            padding: 6px 10px;
            font-weight: bold;
            font-size: 9pt;
        """)
        self.lbl_price_warning.setVisible(False)

        self.chk_has_expiry = QCheckBox("هذا الصنف له تاريخ صلاحية وتشغيلات")
        self.chk_has_expiry.setChecked(True)

        grid2.addWidget(QLabel("المادة الفعالة / المكون:"), 0, 0)
        grid2.addWidget(self.inp_active_ing, 0, 1, 1, 3)

        grid2.addWidget(QLabel("النوع / الشكل:"), 1, 0)
        grid2.addWidget(self.inp_formulation, 1, 1, 1, 3)

        price_row = QWidget()
        price_layout = QHBoxLayout(price_row)
        price_layout.setContentsMargins(0, 0, 0, 0)
        price_layout.setSpacing(6)
        price_layout.addWidget(QLabel("سعر الشراء:"))
        price_layout.addWidget(self.spn_buy_price, 1)
        price_layout.addWidget(QLabel("سعر البيع *:"))
        price_layout.addWidget(self.spn_sell_price, 1)
        price_layout.addWidget(QLabel("الحد الأدنى:"))
        price_layout.addWidget(self.spn_min_stock, 1)

        grid2.addWidget(price_row, 2, 0, 1, 4)
        grid2.addWidget(self.lbl_price_warning, 3, 0, 1, 4)
        grid2.addWidget(self.chk_has_expiry, 4, 0, 1, 4)
        grid2.setColumnStretch(1, 1)
        grid2.setColumnStretch(3, 1)
        form_container.addWidget(grp_tech)

        # Group 3: Opening Stock (for new product) OR Batches & Expiry Table (for existing product)
        if not self.is_edit:
            self.grp_initial = QGroupBox("الرصيد الافتتاحي والتشغيلة الأولية (اختياري)")
            b_layout = QHBoxLayout(self.grp_initial)
            b_layout.setSpacing(8)

            self.spn_initial_qty = QDoubleSpinBox()
            self.spn_initial_qty.setRange(0.0, 1000000.0)
            self.spn_initial_qty.setDecimals(0)
            # When opened from purchase workflow, default initial stock to 0 so purchase entry handles stock
            self.spn_initial_qty.setValue(0 if self.from_purchase_workflow else 50)

            self.inp_batch_no = QLineEdit(f"LOT-{date.today().year}-001")
            self.dt_expiry = QDateEdit()
            self.dt_expiry.setCalendarPopup(True)
            self.dt_expiry.setDisplayFormat("yyyy-MM-dd")
            self.dt_expiry.setDate(QDate.currentDate().addDays(self.db.get_default_expiry_days()))

            b_layout.addWidget(QLabel("الكمية المتاحة:"))
            b_layout.addWidget(self.spn_initial_qty, 1)
            b_layout.addWidget(QLabel("رقم التشغيلة:"))
            b_layout.addWidget(self.inp_batch_no, 1)
            b_layout.addWidget(QLabel("تاريخ الانتهاء:"))
            b_layout.addWidget(self.dt_expiry, 1)

            form_container.addWidget(self.grp_initial)
        else:
            self.grp_batches = QGroupBox("تشغيلات الصنف وتواريخ الصلاحية (مرتبة حسب الأقرب انتهاءً FEFO)")
            vb_lay = QVBoxLayout(self.grp_batches)
            vb_lay.setContentsMargins(6, 6, 6, 6)
            self.tbl_product_batches = QTableWidget(0, 5)
            configure_table_columns(self.tbl_product_batches, [
                ("رقم التشغيلة", "stretch", 140, 160),
                ("تاريخ الصلاحية", "interactive", 110, 115),
                ("الكمية المتبقية", "interactive", 100, 105),
                ("تكلفة الشراء", "interactive", 95, 100),
                ("حالة الصلاحية", "interactive", 100, 105),
            ], default_row_height=24)
            self.tbl_product_batches.setEditTriggers(QAbstractItemView.NoEditTriggers)
            self.tbl_product_batches.setSelectionBehavior(QAbstractItemView.SelectRows)
            self.tbl_product_batches.setMinimumHeight(110)
            vb_lay.addWidget(self.tbl_product_batches)
            form_container.addWidget(self.grp_batches)

        # Group 4: Safety & Storage Notes
        grp_safety = QGroupBox("بيانات التخزين والملاحظات الفنية (اختياري)")
        v_safe = QVBoxLayout(grp_safety)
        v_safe.setContentsMargins(8, 6, 8, 6)
        self.txt_safety = QTextEdit()
        self.txt_safety.setMaximumHeight(48)
        self.txt_safety.setPlaceholderText("تُسجل هنا تعليمات التخزين أو ملاحظات الصنف...")
        v_safe.addWidget(self.txt_safety)
        form_container.addWidget(grp_safety)

        form_container.addStretch(1)
        self.scroll_area.setWidget(scroll_content)
        main_layout.addWidget(self.scroll_area, 1)

        # 3. Pinned Bottom Action Bar (Always visible outside scroll area)
        self.footer_frame = QFrame()
        self.footer_frame.setStyleSheet("""
            QFrame {
                background-color: #e6ecf5;
                border-top: 1px solid #b8c4d4;
                border-radius: 4px;
            }
        """)
        btn_layout = QHBoxLayout(self.footer_frame)
        btn_layout.setContentsMargins(10, 6, 10, 6)
        btn_layout.setSpacing(10)

        lbl_req = QLabel("* الحقول المشار إليها بنجمة مطلوبة")
        lbl_req.setStyleSheet("color: #445566; font-size: 8.5pt; border: none;")
        btn_layout.addWidget(lbl_req)
        btn_layout.addStretch(1)

        save_label = "حفظ التعديلات" if self.is_edit else "إضافة المنتج وحفظ"
        self.btn_save = QPushButton(save_label)
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setMinimumSize(145, 34)
        self.btn_save.setDefault(True)
        self.btn_save.setStyleSheet("""
            QPushButton {
                background-color: #20B96B;
                color: #ffffff;
                font-weight: bold;
                font-size: 9.5pt;
                border-radius: 4px;
                padding: 4px 14px;
            }
            QPushButton:hover { background-color: #1AA05C; }
        """)
        self.btn_save.clicked.connect(self._on_save)

        self.btn_cancel = QPushButton("إلغاء")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setMinimumSize(100, 34)
        self.btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #E94B5A;
                color: #ffffff;
                font-weight: bold;
                font-size: 9.5pt;
                border-radius: 4px;
                padding: 4px 12px;
            }
            QPushButton:hover { background-color: #D43C4B; }
        """)
        self.btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(self.btn_save)
        btn_layout.addWidget(self.btn_cancel)
        main_layout.addWidget(self.footer_frame, 0)

    def _check_price_warning(self):
        """
        Requirement 11:
        Shows a non-blocking warning whenever selling price is below applicable purchase cost.
        """
        buy_cost = float(self.spn_buy_price.value() or 0.0)
        if buy_cost <= 0.0 and self.is_edit and self.product_data:
            buy_cost = float(self.product_data.get("purchase_price") or 0.0)
        sell_price = float(self.spn_sell_price.value() or 0.0)
        is_below = buy_cost > 0.0 and sell_price > 0.0 and sell_price < buy_cost - 1e-6
        self.lbl_price_warning.setVisible(is_below)
        return is_below

    def _reload_categories(self, select_id=None):
        prev_id = select_id if select_id is not None else self.cmb_category.currentData()
        self.cmb_category.blockSignals(True)
        self.cmb_category.clear()
        self.cmb_category.addItem("— بدون تصنيف —", None)
        for c in self.repo.get_categories():
            self.cmb_category.addItem(c["name"], c["id"])
        if prev_id is not None:
            idx = self.cmb_category.findData(prev_id)
            if idx >= 0:
                self.cmb_category.setCurrentIndex(idx)
            else:
                self.cmb_category.setCurrentIndex(0)
        else:
            self.cmb_category.setCurrentIndex(0)
        self.cmb_category.blockSignals(False)

    def _reload_units(self, select_id=None):
        prev_id = select_id if select_id is not None else self.cmb_unit.currentData()
        if prev_id is None and self.is_edit and self.product_data:
            prev_id = self.product_data.get("base_unit_id")
        self.cmb_unit.blockSignals(True)
        self.cmb_unit.clear()
        units = self.repo.get_units(include_inactive=False)
        # Ensure current product's unit is still shown even if deactivated
        if self.is_edit and self.product_data and self.product_data.get("base_unit_id"):
            cur_uid = self.product_data.get("base_unit_id")
            if not any(u["id"] == cur_uid for u in units):
                for u_all in self.repo.get_units(include_inactive=True):
                    if u_all["id"] == cur_uid:
                        units.append(u_all)
                        break
        for u in units:
            self.cmb_unit.addItem(u["name"], u["id"])
        if prev_id is not None:
            idx = self.cmb_unit.findData(prev_id)
            if idx >= 0:
                self.cmb_unit.setCurrentIndex(idx)
        self.cmb_unit.blockSignals(False)

    def open_add_category_dialog(self):
        """Opens CategoryDialog without losing any entered product data and selects the new category."""
        dlg = CategoryDialog(parent=self)
        if dlg.exec_() == QDialog.Accepted and dlg.saved_category_id is not None:
            self._reload_categories(select_id=dlg.saved_category_id)

    def open_add_unit_dialog(self):
        """Opens UnitDialog without losing any entered product data and selects the newly created unit."""
        dlg = UnitDialog(parent=self)
        res = dlg.exec_()
        if res == QDialog.Accepted or dlg.units_modified or dlg.saved_unit_id is not None:
            self._reload_units(select_id=dlg.saved_unit_id)

    def _generate_default_code(self):
        count = self.repo.get_product_count() + 1
        code = f"AG-{count:03d}"
        existing_codes = {p.get("code") for p in self.repo.get_products()}
        while code in existing_codes:
            count += 1
            code = f"AG-{count:03d}"
        self.inp_code.setText(code)

    def _populate_data(self):
        d = self.product_data
        self.inp_code.setText(d.get("code", ""))
        self.inp_name.setText(d.get("name", ""))
        self._barcode = d.get("barcode") or None
        self.inp_active_ing.setText(d.get("active_ingredient") or "")
        self.inp_formulation.setText(d.get("formulation") or "")
        self.inp_pkg_size.setText(d.get("package_size") or "")
        self.spn_buy_price.setValue(float(d.get("purchase_price", 0.0)))
        self.spn_sell_price.setValue(float(d.get("selling_price", 0.0)))
        self.spn_min_stock.setValue(float(d.get("min_stock", 10.0)))
        self.chk_has_expiry.setChecked(bool(d.get("has_expiry", 1)))
        self.txt_safety.setPlainText(d.get("safety_notes") or "")

        cat_idx = self.cmb_category.findData(d.get("category_id"))
        if cat_idx >= 0:
            self.cmb_category.setCurrentIndex(cat_idx)

        brand_idx = self.cmb_brand.findData(d.get("brand_id"))
        if brand_idx >= 0:
            self.cmb_brand.setCurrentIndex(brand_idx)

        unit_idx = self.cmb_unit.findData(d.get("base_unit_id"))
        if unit_idx >= 0:
            self.cmb_unit.setCurrentIndex(unit_idx)

        self._populate_product_batches(d.get("id"))
        self._check_price_warning()

    def _populate_product_batches(self, product_id):
        if not hasattr(self, "tbl_product_batches") or not product_id:
            return
        batches = self.batch_repo.get_batches_for_product(product_id, only_available=False, include_expired=True)
        self.tbl_product_batches.setRowCount(0)
        for row_idx, b in enumerate(batches):
            self.tbl_product_batches.insertRow(row_idx)
            self.tbl_product_batches.setItem(row_idx, 0, QTableWidgetItem(str(b.get("batch_number") or "")))
            exp_str = str(b.get("expiry_date") or "بدون صلاحية")
            self.tbl_product_batches.setItem(row_idx, 1, QTableWidgetItem(exp_str))
            qty_rem = float(b.get("quantity_remaining") or 0.0)
            self.tbl_product_batches.setItem(row_idx, 2, QTableWidgetItem(f"{qty_rem:g}"))
            cost = float(b.get("purchase_cost") or 0.0)
            self.tbl_product_batches.setItem(row_idx, 3, QTableWidgetItem(f"{cost:,.2f} ج.م"))
            is_exp = bool(b.get("is_expired"))
            if is_exp:
                st_text = "منتهي الصلاحية"
                color = QColor("#D43C4B")
            elif qty_rem <= 0:
                st_text = "نفد الرصيد"
                color = QColor("#666666")
            else:
                st_text = "صالح للبيع"
                color = QColor("#0a6e31")
            st_item = QTableWidgetItem(st_text)
            st_item.setForeground(color)
            self.tbl_product_batches.setItem(row_idx, 4, st_item)

    def _on_save(self):
        if self._is_saving:
            return

        code = self.inp_code.text().strip()
        name = self.inp_name.text().strip()
        if not name:
            QMessageBox.warning(self, "بيانات ناقصة", "يرجى إدخال اسم المنتج.")
            self.inp_name.setFocus()
            return
        if not code:
            QMessageBox.warning(self, "بيانات ناقصة", "يرجى إدخال كود المنتج.")
            self.inp_code.setFocus()
            return

        payload = {
            "code": code,
            "name": name,
            "barcode": getattr(self, "_barcode", None) if self.is_edit else None,
            "category_id": self.cmb_category.currentData(),
            "brand_id": self.cmb_brand.currentData() if self.is_edit else None,
            "base_unit_id": self.cmb_unit.currentData(),
            "active_ingredient": self.inp_active_ing.text().strip(),
            "formulation": self.inp_formulation.text().strip(),
            "package_size": self.inp_pkg_size.text().strip(),
            "purchase_price": self.spn_buy_price.value(),
            "selling_price": self.spn_sell_price.value(),
            "min_stock": self.spn_min_stock.value(),
            "has_expiry": 1 if self.chk_has_expiry.isChecked() else 0,
            "safety_notes": self.txt_safety.toPlainText().strip(),
        }

        self._is_saving = True
        self.btn_save.setEnabled(False)
        try:
            if self.is_edit:
                self.repo.update_product(self.product_data["id"], payload)
                self.saved_product_id = self.product_data["id"]
            else:
                new_id = self.repo.add_product(payload)
                self.saved_product_id = new_id
                init_qty = self.spn_initial_qty.value()
                if init_qty > 0:
                    exp_str = self.dt_expiry.date().toString("yyyy-MM-dd") if self.chk_has_expiry.isChecked() else None
                    batch_id = self.batch_repo.add_batch({
                        "product_id": new_id,
                        "batch_number": self.inp_batch_no.text().strip() or f"LOT-{new_id}",
                        "expiry_date": exp_str,
                        "quantity_received": init_qty,
                        "quantity_remaining": init_qty,
                        "purchase_cost": payload["purchase_price"],
                    })
                    self.mov_repo.record_manual_movement(
                        new_id, batch_id, "PURCHASE", init_qty,
                        "رصيد افتتاحي عند تعريف الصنف", update_batch_qty=False
                    )
            self.accept()
        except Exception as e:
            err_msg = str(e)
            if "UNIQUE constraint failed" in err_msg:
                QMessageBox.warning(
                    self,
                    "تنبيه تكرار كود أو باركود",
                    "كود المنتج أو رقم الباركود المدخل مستخدم بالفعل لصنف آخر.\nيرجى تغييره ثم المحاولة مرة أخرى."
                )
            else:
                QMessageBox.critical(self, "خطأ في الحفظ", f"تعذر حفظ بيانات الصنف:\n{err_msg}")
        finally:
            self._is_saving = False
            self.btn_save.setEnabled(True)

