"""
Agricultural Products Management View (Primary Visual Reference Screen)
Reproduces the modern target design from Screenshot 2:
- Action bar with rounded colorful buttons (#20B96B, #1685E5, #E94B5A, #10B981, #8B5CF6, #EF4444) + pagination
- Search, refresh, items-per-page, category filter, and styled export buttons
- Clean table with pastel yellow purchase price (#FFF5D0), pastel green selling price (#E8F5E9),
  high-contrast quantities, and modern rounded pill badges ('متوفر', 'قريب من النفاد', 'نفاد المخزون').
"""
from __future__ import annotations
import math
from PySide2.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLineEdit,
    QComboBox, QLabel, QTableWidget, QTableWidgetItem, QHeaderView,
    QFrame, QMessageBox, QAbstractItemView, QStyledItemDelegate, QStyle, QMenu
)
from PySide2.QtCore import Qt, QSize, Signal
from PySide2.QtGui import QColor, QBrush, QFont, QPainter
from database.db_manager import DatabaseManager
from database.repositories.product_repo import ProductRepository
from ui.dialogs.product_dialog import ProductDialog
from utils.icon_loader import get_icon, get_pixmap, format_number
from utils.exporter import export_products_to_excel, export_products_to_pdf, print_products_list
from utils.table_utils import configure_table_columns


class PriceColumnDelegate(QStyledItemDelegate):
    """Paints the pastel yellow (#FFF5D0) and pastel green (#E8F5E9) price columns cleanly."""
    def __init__(self, bg_hex: str, parent=None):
        super().__init__(parent)
        self.bg_color = QColor(bg_hex)

    def paint(self, painter: QPainter, option, index):
        painter.save()
        if option.state & QStyle.State_Selected:
            painter.fillRect(option.rect, QColor("#E0F2FE"))
        else:
            painter.fillRect(option.rect, self.bg_color)
        painter.restore()
        super().paint(painter, option, index)


class ProductsView(QWidget):
    data_changed = Signal()
    close_requested = Signal()
    create_invoice_requested = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.db = DatabaseManager.get_instance()
        self.repo = ProductRepository()
        self.current_page = 1
        self.page_size = 50
        self.total_items = 0
        self.current_products = []

        self.setStyleSheet("background-color: #F2F6FC;")
        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(8)

        # =====================================================================
        # ROW 1: COLORFUL ACTION BUTTONS + PAGINATION CONTROLS
        # =====================================================================
        top_bar = QFrame(self)
        top_bar.setLayoutDirection(Qt.LeftToRight)
        top_bar.setStyleSheet("""
            QFrame {
                background-color: #FFFFFF;
                border: 1px solid #D9E3EF;
                border-radius: 8px;
            }
        """)
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(8, 6, 8, 6)
        top_layout.setSpacing(6)

        # 1. Green Add Button (+ شراء منتج)
        self.btn_add = self._create_action_btn("شراء منتج", "add_white", "#20B96B", "#1AA05C", 162)
        self.btn_add.clicked.connect(self.on_add_product)
        top_layout.addWidget(self.btn_add)

        # 2. Blue Edit Button (تعديل المنتج)
        self.btn_edit = self._create_action_btn("تعديل المنتج", "edit_white", "#1685E5", "#0D7AD8", 168)
        self.btn_edit.clicked.connect(self.on_edit_selected)
        top_layout.addWidget(self.btn_edit)

        # 3. Crimson Delete Button (حذف المنتج)
        self.btn_delete = self._create_action_btn("حذف المنتج", "delete_white", "#E94B5A", "#D43C4B", 168)
        self.btn_delete.clicked.connect(self.on_delete_selected)
        top_layout.addWidget(self.btn_delete)

        # 4. Prominent Create Invoice Button (إنشاء فاتورة)
        self.btn_create_invoice = self._create_action_btn("إنشاء فاتورة", "cart_white", "#10B981", "#059669", 178)
        self.btn_create_invoice.clicked.connect(
            lambda: self.create_invoice_requested.emit(self._get_selected_product_id())
        )
        top_layout.addWidget(self.btn_create_invoice)

        # 5. Purple Print Button (طباعة)
        self.btn_print = self._create_action_btn("طباعة", "print_white", "#8B5CF6", "#7C3AED", 140)
        self.btn_print.clicked.connect(lambda: print_products_list(self.current_products, self.window()))
        top_layout.addWidget(self.btn_print)

        # 6. Bright Red Close Button (إغلاق X)
        self.btn_close = self._create_action_btn("إغلاق", "close_white", "#EF4444", "#DC2626", 136)
        self.btn_close.clicked.connect(self.close_requested.emit)
        top_layout.addWidget(self.btn_close)

        top_layout.addStretch(1)

        # Pagination Box (right-aligned in LTR, or next to sidebar)
        pag_frame = QFrame(self)
        pag_frame.setStyleSheet("""
            QFrame {
                background-color: #F8FAFC;
                border: 1px solid #D9E3EF;
                border-radius: 6px;
            }
        """)
        pag_layout = QHBoxLayout(pag_frame)
        pag_layout.setContentsMargins(6, 4, 6, 4)
        pag_layout.setSpacing(6)

        self.btn_first = self._create_page_btn("|<", "الصفحة الأولى")
        self.btn_prev = self._create_page_btn("<", "الصفحة السابقة")
        self.lbl_page_info = QLabel("1 من 1 (0 صنف)")
        self.lbl_page_info.setAlignment(Qt.AlignCenter)
        self.lbl_page_info.setMinimumWidth(188)
        self.lbl_page_info.setStyleSheet("""
            background-color: #FFFFFF;
            border: 1px solid #D9E3EF;
            border-radius: 4px;
            font-weight: bold;
            font-size: 11pt;
            color: #172B4D;
            padding: 2px 8px;
        """)
        self.btn_next = self._create_page_btn(">", "الصفحة التالية")
        self.btn_last = self._create_page_btn(">|", "الصفحة الأخيرة")

        self.btn_first.clicked.connect(self._go_first_page)
        self.btn_prev.clicked.connect(self._go_prev_page)
        self.btn_next.clicked.connect(self._go_next_page)
        self.btn_last.clicked.connect(self._go_last_page)

        pag_layout.addWidget(self.btn_first)
        pag_layout.addWidget(self.btn_prev)
        pag_layout.addWidget(self.lbl_page_info)
        pag_layout.addWidget(self.btn_next)
        pag_layout.addWidget(self.btn_last)

        top_layout.addWidget(pag_frame)
        main_layout.addWidget(top_bar)

        # =====================================================================
        # ROW 2: SEARCH, REFRESH, PAGE SIZE & EXPORT BUTTONS
        # =====================================================================
        filter_bar = QFrame(self)
        filter_bar.setLayoutDirection(Qt.LeftToRight)
        filter_bar.setStyleSheet("""
            QFrame {
                background-color: #FFFFFF;
                border: 1px solid #D9E3EF;
                border-radius: 8px;
            }
        """)
        filter_layout = QHBoxLayout(filter_bar)
        filter_layout.setContentsMargins(6, 4, 6, 4)
        filter_layout.setSpacing(8)

        # Search input with icon
        search_container = QFrame(self)
        search_container.setFixedWidth(390)
        search_container.setFixedHeight(42)
        search_container.setStyleSheet("""
            QFrame {
                background-color: #FFFFFF;
                border: 1px solid #D9E3EF;
                border-radius: 6px;
            }
        """)
        s_lay = QHBoxLayout(search_container)
        s_lay.setContentsMargins(8, 0, 8, 0)
        s_lay.setSpacing(6)

        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("...بحث عن منتج")
        self.inp_search.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.inp_search.setStyleSheet("border: none; background: transparent; font-size: 11pt; color: #172B4D;")
        self.inp_search.textChanged.connect(self._on_search_changed)

        lbl_s_icon = QLabel(search_container)
        lbl_s_icon.setFixedSize(22, 22)
        lbl_s_icon.setPixmap(get_pixmap("search", 22))
        lbl_s_icon.setStyleSheet("border: none; background: transparent;")
        s_lay.addWidget(self.inp_search, 1)
        s_lay.addWidget(lbl_s_icon, 0)
        filter_layout.addWidget(search_container)

        # Blue Refresh Button (تحديث)
        self.btn_refresh = QPushButton("  تحديث")
        self.btn_refresh.setIcon(get_icon("refresh_blue", 20))
        self.btn_refresh.setIconSize(QSize(20, 20))
        self.btn_refresh.setFixedHeight(42)
        self.btn_refresh.setCursor(Qt.PointingHandCursor)
        self.btn_refresh.setStyleSheet("""
            QPushButton {
                background-color: #1685E5;
                color: #FFFFFF;
                font-weight: bold;
                font-size: 10.5pt;
                border: none;
                border-radius: 6px;
                padding: 0 12px;
            }
            QPushButton:hover { background-color: #0D7AD8; }
        """)
        self.btn_refresh.clicked.connect(self.refresh_data)
        filter_layout.addWidget(self.btn_refresh)

        filter_layout.addSpacing(4)

        # Items per page dropdown
        self.cmb_page_size = QComboBox()
        self.cmb_page_size.addItems(["50", "10", "25", "100", "250"])
        self.cmb_page_size.setFixedWidth(82)
        self.cmb_page_size.setFixedHeight(42)
        self.cmb_page_size.currentTextChanged.connect(self._on_page_size_changed)
        filter_layout.addWidget(self.cmb_page_size)

        lbl_page_size = QLabel("عدد العناصر في الصفحة:")
        lbl_page_size.setStyleSheet("color: #172B4D; font-weight: bold; font-size: 10pt; border: none; background: transparent;")
        filter_layout.addWidget(lbl_page_size)

        # Category Filter
        self.cmb_category_filter = QComboBox()
        self.cmb_category_filter.setFixedHeight(42)
        self.cmb_category_filter.setMinimumWidth(170)
        self.cmb_category_filter.addItem("كل التصنيفات", None)
        for cat in self.repo.get_categories():
            self.cmb_category_filter.addItem(cat["name"], cat["id"])
        self.cmb_category_filter.currentIndexChanged.connect(self._on_filter_changed)
        filter_layout.addWidget(self.cmb_category_filter)


        filter_layout.addStretch(1)

        # Export Buttons on right side: Excel, PDF, Print List
        self.btn_excel = self._create_export_btn("تصدير إلى إكسل", "excel", "#20B96B")
        self.btn_excel.clicked.connect(lambda: export_products_to_excel(self.current_products, self))
        filter_layout.addWidget(self.btn_excel)

        self.btn_pdf = self._create_export_btn("تصدير إلى PDF", "pdf", "#E94B5A")
        self.btn_pdf.clicked.connect(lambda: export_products_to_pdf(self.current_products, self))
        filter_layout.addWidget(self.btn_pdf)

        self.btn_print_list = self._create_export_btn("طباعة القائمة", "printer_blue", "#1685E5")
        self.btn_print_list.clicked.connect(lambda: print_products_list(self.current_products, self))
        filter_layout.addWidget(self.btn_print_list)

        main_layout.addWidget(filter_bar)

        # =====================================================================
        # ROW 3: CLEAN PRODUCTS TABLE
        # =====================================================================
        table_container = QFrame(self)
        table_container.setStyleSheet("""
            QFrame#tableContainer {
                background-color: #FFFFFF;
                border: 1px solid #D9E3EF;
                border-radius: 8px;
            }
        """)
        table_container.setObjectName("tableContainer")
        tc_layout = QVBoxLayout(table_container)
        tc_layout.setContentsMargins(1, 1, 1, 1)

        self.table = QTableWidget(table_container)
        self.table.setLayoutDirection(Qt.RightToLeft)
        configure_table_columns(self.table, [
            ("م", "fixed", 30, 30),
            ("اسم المنتج", "stretch", 200, 260),
            ("كود المنتج", "interactive", 95, 110),
            ("التصنيف ⇅", "interactive", 110, 130),
            ("سعر الشراء (جنيه) ⇅", "interactive", 105, 120),
            ("سعر البيع (جنيه) ⇅", "interactive", 105, 120),
            ("الكمية المتاحة", "interactive", 95, 110),
            ("الحد الأدنى", "interactive", 85, 95),
            ("حالة المخزون", "interactive", 100, 115),
        ], default_row_height=39)

        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(True)
        self.table.doubleClicked.connect(self.on_edit_selected)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)

        # Set Price Column Delegates: pastel yellow (#FFF5D0) and pastel mint (#E8F5E9)
        self.yellow_delegate = PriceColumnDelegate("#FFF5D0", self.table)
        self.green_delegate = PriceColumnDelegate("#E8F5E9", self.table)
        self.table.setItemDelegateForColumn(4, self.yellow_delegate)
        self.table.setItemDelegateForColumn(5, self.green_delegate)

        header = self.table.horizontalHeader()
        header.setFixedHeight(42)

        tc_layout.addWidget(self.table)
        main_layout.addWidget(table_container, 1)

    def _show_context_menu(self, pos):
        index = self.table.indexAt(pos)
        if index.isValid():
            self.table.selectRow(index.row())
        pid = self._get_selected_product_id()
        if not pid:
            return

        prod = self.repo.get_product_by_id(pid)
        is_active = prod.get("is_active", 1) if prod else 1

        menu = QMenu(self)
        menu.setLayoutDirection(Qt.RightToLeft)
        act_edit = menu.addAction("✏️ تعديل المنتج المحدد")
        act_del = menu.addAction("🗑 حذف المنتج المحدد")

        menu.addSeparator()
        act_inv = menu.addAction("🧾 إنشاء فاتورة لهذا المنتج")

        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen == act_edit:
            self.on_edit_selected()
        elif chosen == act_del:
            self.on_delete_selected()
        elif chosen == act_inv:
            self.create_invoice_requested.emit(pid)


    def _create_action_btn(self, text: str, icon_name: str, bg: str, hover_bg: str, width: int) -> QPushButton:
        btn = QPushButton(text)
        btn.setIcon(get_icon(icon_name, 24))
        btn.setIconSize(QSize(24, 24))
        btn.setMinimumSize(width, 48)
        btn.setFixedHeight(48)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {bg};
                color: #FFFFFF;
                font-weight: bold;
                font-size: 11pt;
                border: none;
                border-radius: 6px;
                padding: 0 10px;
            }}
            QPushButton:hover {{
                background-color: {hover_bg};
            }}
        """)
        return btn

    def _create_page_btn(self, label: str, tooltip: str = "") -> QPushButton:
        btn = QPushButton(label)
        btn.setFixedSize(40, 38)
        if tooltip:
            btn.setToolTip(tooltip)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet("""
            QPushButton {
                background-color: #F8FAFC;
                border: 1px solid #D9E3EF;
                border-radius: 4px;
                color: #172B4D;
                font-size: 7.5pt;
                font-weight: bold;
            }
            QPushButton:hover:enabled {
                background-color: #E2E8F0;
                border-color: #94A3B8;
            }
            QPushButton:disabled {
                background-color: #F8FAFC;
                border: 1px solid #E2E8F0;
                color: #D9E3EF;
            }
        """)
        return btn

    def _create_export_btn(self, text: str, icon_name: str, color: str = "#172B4D") -> QPushButton:
        btn = QPushButton(f" {text}")
        btn.setIcon(get_icon(icon_name, 20))
        btn.setIconSize(QSize(20, 20))
        btn.setFixedHeight(42)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet(f"""
            QPushButton {{
                background-color: #FFFFFF;
                border: 1px solid #D9E3EF;
                border-radius: 6px;
                color: {color};
                font-weight: bold;
                font-size: 10pt;
                padding: 0 10px;
            }}
            QPushButton:hover {{
                background-color: #F8FAFC;
                border-color: #90CAF9;
            }}
        """)
        return btn

    def _reload_category_filter(self):
        current_cat_id = self.cmb_category_filter.currentData()
        self.cmb_category_filter.blockSignals(True)
        self.cmb_category_filter.clear()
        self.cmb_category_filter.addItem("كل التصنيفات", None)
        for cat in self.repo.get_categories():
            self.cmb_category_filter.addItem(cat["name"], cat["id"])
        idx = self.cmb_category_filter.findData(current_cat_id)
        if idx >= 0:
            self.cmb_category_filter.setCurrentIndex(idx)
        self.cmb_category_filter.blockSignals(False)

    def refresh_data(self):
        self._reload_category_filter()
        search_txt = self.inp_search.text().strip()
        cat_id = self.cmb_category_filter.currentData()
        status_filter = "active"

        self.total_items = self.repo.get_product_count(
            search=search_txt,
            category_id=cat_id,
            status_filter=status_filter
        )
        total_pages = max(1, math.ceil(self.total_items / self.page_size))
        if self.current_page > total_pages:
            self.current_page = total_pages
        if self.current_page < 1:
            self.current_page = 1

        offset = (self.current_page - 1) * self.page_size
        self.current_products = self.repo.get_products(
            search=search_txt,
            category_id=cat_id,
            limit=self.page_size,
            offset=offset,
            status_filter=status_filter
        )

        has_prev = self.current_page > 1
        has_next = self.current_page < total_pages
        self.btn_first.setEnabled(has_prev)
        self.btn_prev.setEnabled(has_prev)
        self.btn_next.setEnabled(has_next)
        self.btn_last.setEnabled(has_next)

        self.lbl_page_info.setText(f"{self.current_page} من {total_pages} ({self.total_items} صنف)")
        self._populate_table()
        self.data_changed.emit()

    def _populate_table(self):
        self.table.setRowCount(len(self.current_products))

        font_bold = QFont("Segoe UI", 8.5, QFont.Bold)
        font_reg = QFont("Segoe UI", 8, QFont.Normal)
        bg_row_even = QBrush(QColor("#FFFFFF"))
        bg_row_odd = QBrush(QColor("#F8FAFC"))

        start_idx = (self.current_page - 1) * self.page_size

        for row_idx, prod in enumerate(self.current_products):
            is_active = prod.get("is_active", 1)
            row_bg = bg_row_even if row_idx % 2 == 0 else bg_row_odd
            if not is_active:
                row_bg = QBrush(QColor("#F1F5F9"))
            p_id = prod["id"]
            qty = float(prod.get("available_quantity", 0.0))
            min_s = float(prod.get("min_stock", 0.0))

            # 0. م (Index)
            item_no = QTableWidgetItem(str(start_idx + row_idx + 1))
            item_no.setData(Qt.UserRole, p_id)
            item_no.setTextAlignment(Qt.AlignCenter)
            item_no.setFont(font_reg)
            item_no.setBackground(row_bg)
            self.table.setItem(row_idx, 0, item_no)

            # 1. اسم المنتج
            p_name = prod.get("name", "")
            item_name = QTableWidgetItem(p_name)
            item_name.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            item_name.setFont(font_bold)
            item_name.setBackground(row_bg)
            self.table.setItem(row_idx, 1, item_name)

            # 2. كود المنتج
            item_code = QTableWidgetItem(prod.get("code", ""))
            item_code.setTextAlignment(Qt.AlignCenter)
            item_code.setFont(font_reg)
            item_code.setBackground(row_bg)
            self.table.setItem(row_idx, 2, item_code)

            # 3. التصنيف
            item_cat = QTableWidgetItem(prod.get("category_name") or "-")
            item_cat.setTextAlignment(Qt.AlignCenter)
            item_cat.setFont(font_reg)
            item_cat.setBackground(row_bg)
            self.table.setItem(row_idx, 3, item_cat)

            # 4. سعر الشراء (جنيه) - Pastel Yellow Column (#FFF5D0)
            buy_p = float(prod.get("purchase_price", 0.0))
            item_buy = QTableWidgetItem(f"{buy_p:.2f}")
            item_buy.setTextAlignment(Qt.AlignCenter)
            item_buy.setFont(font_bold)
            item_buy.setBackground(QBrush(QColor("#FFF5D0")))
            self.table.setItem(row_idx, 4, item_buy)

            # 5. سعر البيع (جنيه) - Pastel Mint Column (#E8F5E9)
            sell_p = float(prod.get("selling_price", 0.0))
            item_sell = QTableWidgetItem(f"{sell_p:.2f}")
            item_sell.setTextAlignment(Qt.AlignCenter)
            item_sell.setFont(font_bold)
            item_sell.setBackground(QBrush(QColor("#E8F5E9")))
            self.table.setItem(row_idx, 5, item_sell)

            # 6. الكمية المتاحة
            item_qty = QTableWidgetItem(format_number(qty))
            item_qty.setTextAlignment(Qt.AlignCenter)
            item_qty.setFont(font_bold)
            item_qty.setBackground(row_bg)
            if qty <= 0:
                item_qty.setForeground(QBrush(QColor("#DC2626")))
            elif qty <= min_s:
                item_qty.setForeground(QBrush(QColor("#DC2626")))
            else:
                item_qty.setForeground(QBrush(QColor("#166534")))
            self.table.setItem(row_idx, 6, item_qty)

            # 7. الحد الأدنى
            item_min = QTableWidgetItem(format_number(min_s))
            item_min.setTextAlignment(Qt.AlignCenter)
            item_min.setFont(font_reg)
            item_min.setBackground(row_bg)
            self.table.setItem(row_idx, 7, item_min)

            # 8. حالة المخزون (Pill Badge Widget)
            badge_container = QWidget()
            badge_container.setStyleSheet("background: transparent;")
            badge_layout = QHBoxLayout(badge_container)
            badge_layout.setContentsMargins(4, 2, 4, 2)
            lbl_badge = QLabel()
            lbl_badge.setAlignment(Qt.AlignCenter)
            if qty <= 0:
                lbl_badge.setText("نفاد المخزون")
                lbl_badge.setStyleSheet("""
                    background-color: #FEE2E2;
                    color: #991B1B;
                    border-radius: 4px;
                    font-size: 7.5pt;
                    font-weight: bold;
                    padding: 2px 6px;
                """)
            elif qty <= min_s:
                lbl_badge.setText("قريب من النفاد")
                lbl_badge.setStyleSheet("""
                    background-color: #FEF3C7;
                    color: #92400E;
                    border-radius: 4px;
                    font-size: 7.5pt;
                    font-weight: bold;
                    padding: 2px 6px;
                """)
            else:
                lbl_badge.setText("متوفر")
                lbl_badge.setStyleSheet("""
                    background-color: #D1FAE5;
                    color: #065F46;
                    border-radius: 4px;
                    font-size: 7.5pt;
                    font-weight: bold;
                    padding: 2px 6px;
                """)
            badge_layout.addWidget(lbl_badge)
            self.table.setCellWidget(row_idx, 8, badge_container)

    def _get_selected_product_id(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return item.data(Qt.UserRole) if item else None

    def on_add_product(self):
        dlg = ProductDialog(None, self.window())
        if dlg.exec_() == ProductDialog.Accepted:
            self.refresh_data()

    def on_edit_selected(self):
        pid = self._get_selected_product_id()
        if not pid:
            QMessageBox.information(self, "تنبيه", "يرجى تحديد منتج من الجدول أولاً لتعديله.")
            return
        self._edit_product_by_id(pid)

    def _edit_product_by_id(self, product_id: int):
        prod = self.repo.get_product_by_id(product_id)
        if not prod:
            return
        dlg = ProductDialog(prod, self.window())
        if dlg.exec_() == ProductDialog.Accepted:
            self.refresh_data()

    def on_delete_selected(self):
        pid = self._get_selected_product_id()
        if not pid:
            QMessageBox.information(self, "تنبيه", "يرجى تحديد منتج من الجدول أولاً لحذفه.")
            return
        self._delete_product_by_id(pid)

    def _delete_product_by_id(self, product_id: int):
        prod = self.repo.get_product_by_id(product_id)
        if not prod:
            return

        del_status = self.repo.get_product_deletion_status(product_id)
        if not del_status.get("can_delete"):
            msg = del_status.get("reason") or "لا يمكن حذف المنتج نهائيًا لأن الكمية المتاحة في المخزن أكبر من صفر. يجب تصريف الكمية بالكامل أولًا."
            QMessageBox.warning(self, "تعذر حذف المنتج", msg)
            return

        ans = QMessageBox.question(
            self,
            "تأكيد حذف المنتج",
            f"هل أنت متأكد من حذف المنتج:\n«{prod['name']}»؟\n\nسيتم حذف المنتج نهائياً من قائمة المنتجات النشطة.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if ans == QMessageBox.Yes:
            try:
                if hasattr(self, "db") and self.db:
                    self.db.create_pre_deletion_backup("product")
                self.repo.delete_product(product_id)
                QMessageBox.information(self, "تم الحذف", f"تم حذف المنتج «{prod['name']}» بنجاح.")
                self.refresh_data()
                self.data_changed.emit()
            except Exception as e:
                QMessageBox.critical(self, "خطأ", f"تعذر حذف المنتج:\n{str(e)}")

    def _on_search_changed(self):
        self.current_page = 1
        self.refresh_data()

    def _on_filter_changed(self):
        self.current_page = 1
        self.refresh_data()

    def _on_page_size_changed(self, text):
        try:
            self.page_size = int(text)
            self.current_page = 1
            self.refresh_data()
        except ValueError:
            pass

    def _go_first_page(self):
        self.current_page = 1
        self.refresh_data()

    def _go_prev_page(self):
        if self.current_page > 1:
            self.current_page -= 1
            self.refresh_data()

    def _go_next_page(self):
        self.current_page += 1
        self.refresh_data()

    def _go_last_page(self):
        total_pages = max(1, math.ceil(self.total_items / self.page_size))
        self.current_page = total_pages
        self.refresh_data()
