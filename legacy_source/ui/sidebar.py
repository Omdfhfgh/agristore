"""
Modern Right Sidebar for AgriStore (المخزن)
Reproduces the exact right sidebar from Screenshot 2:
1. Navigation Card (القائمة الرئيسية) with rounded white container, colorful icons on the RIGHT,
   Arabic labels in the middle, and chevrons on the LEFT, with blue active state (#1685E5).
2. Quick Information Card (معلومات سريعة) with blue header (#1685E5), 5 compact semantic
   cards (إجمالي المنتجات, منتجات منخفضة, قيمة المخزون, العملاء, الموردون), icons on the RIGHT,
   live numeric values and chevrons on the LEFT.
"""
from __future__ import annotations
from PySide2.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QWidget, QBoxLayout, QScrollArea
)
from PySide2.QtCore import Qt, Signal
from utils.icon_loader import get_pixmap, format_number


class SidebarNavItem(QFrame):
    clicked = Signal()
    ROW_HEIGHT = 38
    ICON_BOX_SIZE = 24
    ICON_TEXT_SPACING = 6

    def __init__(self, text: str, icon_name: str, key: str, parent=None):
        super().__init__(parent)
        self.key = key
        self.icon_name = icon_name
        self._text = text
        self._is_active = False
        self._is_hovered = False

        self.setFixedHeight(self.ROW_HEIGHT)
        self.setCursor(Qt.PointingHandCursor)
        self.setLayoutDirection(Qt.LeftToRight)
        self.setAttribute(Qt.WA_Hover, True)

        # Explicit LeftToRight order: [Chevron (Left)] <--- [Text (Middle)] <--- [Icon (Right)]
        layout = QHBoxLayout(self)
        layout.setDirection(QBoxLayout.LeftToRight)
        layout.setContentsMargins(8, 0, 8, 0)
        layout.setSpacing(self.ICON_TEXT_SPACING)

        # 1. Chevron arrow on the left
        self.lbl_chevron = QLabel("›", self)
        self.lbl_chevron.setAlignment(Qt.AlignCenter)
        self.lbl_chevron.setFixedWidth(10)
        layout.addWidget(self.lbl_chevron, 0, Qt.AlignVCenter)

        # 2. Text Label in the middle (aligned right towards the icon)
        self.lbl_text = QLabel(text, self)
        self.lbl_text.setLayoutDirection(Qt.RightToLeft)
        self.lbl_text.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(self.lbl_text, 1, Qt.AlignVCenter)

        # 3. Icon (18x18) on the right
        self.lbl_icon = QLabel(self)
        self.lbl_icon.setFixedSize(self.ICON_BOX_SIZE, self.ICON_BOX_SIZE)
        self.lbl_icon.setAlignment(Qt.AlignCenter)
        self.lbl_icon.setPixmap(get_pixmap(icon_name, self.ICON_BOX_SIZE))
        self.lbl_icon.setStyleSheet("background: transparent; border: none;")
        layout.addWidget(self.lbl_icon, 0, Qt.AlignVCenter)

        self.icon_label = self.lbl_icon
        self.text_label = self.lbl_text

        self._update_style()

    def text(self) -> str:
        return self._text

    def set_active(self, active: bool):
        if self._is_active != active:
            self._is_active = active
            self._update_style()

    def _update_style(self):
        if self._is_active:
            self.setStyleSheet("""
                SidebarNavItem {
                    background-color: #1685E5;
                    border: none;
                    border-radius: 6px;
                }
            """)
            self.lbl_text.setStyleSheet("background: transparent; border: none; color: #FFFFFF; font-weight: bold; font-size: 10.5pt;")
            self.lbl_chevron.setStyleSheet("background: transparent; border: none; color: #FFFFFF; font-size: 11pt; font-weight: bold;")
        elif self._is_hovered:
            self.setStyleSheet("""
                SidebarNavItem {
                    background-color: #F0F7FF;
                    border: none;
                    border-radius: 6px;
                }
            """)
            self.lbl_text.setStyleSheet("background: transparent; border: none; color: #1685E5; font-weight: 600; font-size: 10.5pt;")
            self.lbl_chevron.setStyleSheet("background: transparent; border: none; color: #1685E5; font-size: 11pt; font-weight: bold;")
        else:
            self.setStyleSheet("""
                SidebarNavItem {
                    background-color: transparent;
                    border: none;
                    border-radius: 6px;
                }
            """)
            self.lbl_text.setStyleSheet("background: transparent; border: none; color: #172B4D; font-weight: 600; font-size: 10.5pt;")
            self.lbl_chevron.setStyleSheet("background: transparent; border: none; color: #94A3B8; font-size: 11pt; font-weight: normal;")

    def enterEvent(self, event):
        self._is_hovered = True
        self._update_style()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._is_hovered = False
        self._update_style()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class QuickInfoRow(QFrame):
    clicked = Signal()

    def __init__(self, title: str, icon_name: str, bg_color: str, border_color: str, val_color: str, key: str, parent=None):
        super().__init__(parent)
        self.key = key
        self.setFixedHeight(40)
        self.setCursor(Qt.PointingHandCursor)
        self.setLayoutDirection(Qt.LeftToRight)
        self.val_color = val_color

        self.setStyleSheet(f"""
            QuickInfoRow {{
                background-color: {bg_color};
                border: 1px solid {border_color};
                border-radius: 6px;
            }}
            QuickInfoRow:hover {{
                border: 1px solid #1685E5;
            }}
        """)

        # Order: [Chevron (Left)] [Value] <--- [Title] <--- [Icon (Right)]
        layout = QHBoxLayout(self)
        layout.setDirection(QBoxLayout.LeftToRight)
        layout.setContentsMargins(6, 0, 6, 0)
        layout.setSpacing(4)

        # 1. Chevron arrow on the left
        lbl_ch = QLabel("›", self)
        lbl_ch.setStyleSheet("background: transparent; border: none; color: #94A3B8; font-size: 10pt; font-weight: bold;")
        layout.addWidget(lbl_ch, 0, Qt.AlignVCenter)

        # 2. Numeric Value
        self.lbl_val = QLabel("0", self)
        self.lbl_val.setStyleSheet(f"background: transparent; border: none; color: {val_color}; font-size: 10.5pt; font-weight: bold;")
        layout.addWidget(self.lbl_val, 0, Qt.AlignVCenter)

        # 3. Label in middle (aligned right towards icon)
        self.lbl_title = QLabel(title, self)
        self.lbl_title.setLayoutDirection(Qt.RightToLeft)
        self.lbl_title.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_title.setStyleSheet("background: transparent; border: none; color: #475569; font-size: 9.5pt; font-weight: 600;")
        layout.addWidget(self.lbl_title, 1, Qt.AlignVCenter)

        # 4. Icon (16x16) on the right
        self.lbl_icon = QLabel(self)
        self.lbl_icon.setFixedSize(22, 22)
        self.lbl_icon.setPixmap(get_pixmap(icon_name, 22))
        self.lbl_icon.setStyleSheet("background: transparent; border: none;")
        layout.addWidget(self.lbl_icon, 0, Qt.AlignVCenter)

    def set_value(self, val_str: str):
        self.lbl_val.setText(str(val_str))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class RightSidebar(QWidget):
    navigation_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(310)
        self.setLayoutDirection(Qt.LeftToRight)
        self.setStyleSheet("background-color: #F2F6FC;")

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(4, 4, 4, 4)
        root_layout.setSpacing(6)

        # =====================================================================
        # 1. TOP CARD: القائمة الرئيسية
        # =====================================================================
        self.nav_card = QFrame(self)
        self.nav_card.setStyleSheet("""
            QFrame#navCard {
                background-color: #FFFFFF;
                border: 1px solid #D9E3EF;
                border-radius: 10px;
            }
        """)
        self.nav_card.setObjectName("navCard")
        nav_card_layout = QVBoxLayout(self.nav_card)
        nav_card_layout.setContentsMargins(6, 6, 6, 6)
        nav_card_layout.setSpacing(2)

        # Header: [ « (Left) ] <---------- [ القائمة الرئيسية ] [ 🏠 (Right) ]
        header_widget = QWidget(self.nav_card)
        header_widget.setFixedHeight(38)
        header_widget.setLayoutDirection(Qt.LeftToRight)
        header_layout = QHBoxLayout(header_widget)
        header_layout.setDirection(QBoxLayout.LeftToRight)
        header_layout.setContentsMargins(4, 2, 4, 4)
        header_layout.setSpacing(6)

        # Left: Collapse indicator button
        lbl_chevron = QLabel("«", header_widget)
        lbl_chevron.setAlignment(Qt.AlignCenter)
        lbl_chevron.setFixedSize(22, 22)
        lbl_chevron.setStyleSheet("""
            background-color: #F1F5F9;
            color: #64748B;
            font-weight: bold;
            font-size: 10.5pt;
            border-radius: 4px;
        """)
        header_layout.addWidget(lbl_chevron, 0, Qt.AlignVCenter)
        header_layout.addStretch(1)

        # Right: Title + Home icon
        lbl_title = QLabel("القائمة الرئيسية", header_widget)
        lbl_title.setStyleSheet("background: transparent; border: none; color: #172B4D; font-weight: bold; font-size: 9pt;")
        header_layout.addWidget(lbl_title, 0, Qt.AlignVCenter)

        lbl_home = QLabel(header_widget)
        lbl_home.setFixedSize(24, 24)
        lbl_home.setPixmap(get_pixmap("home", 24))
        lbl_home.setStyleSheet("background: transparent; border: none;")
        header_layout.addWidget(lbl_home, 0, Qt.AlignVCenter)

        nav_card_layout.addWidget(header_widget)

        # Navigation Items
        # 1. لوحة التحكم
        # 2. المنتجات (Active)
        # 3. إضافة منتج
        # 4. المخزون
        # 5. حركة المخزون
        # 6. نواقص المخزون
        # 7. العملاء
        # 8. الموردون
        # 9. المصروفات
        # 10. التقارير
        # 11. الإعدادات
        nav_items = [
            ("لوحة التحكم", "dashboard", "dashboard"),
            ("المنتجات", "products", "products"),
            ("إضافة منتج", "products", "purchases"),
            ("المخزون", "inventory", "inventory"),
            ("حركة المخزون", "movements", "movements"),
            ("نواقص المخزون", "low_stock", "low_stock"),
            ("العملاء", "customers", "customers"),
            ("الموردون", "suppliers", "suppliers"),
            ("المصروفات", "expenses", "expenses"),
            ("التقارير", "reports", "reports"),
            ("الإعدادات", "settings", "settings"),
        ]

        self.buttons = {}
        nav_items_container = QWidget()
        nav_items_container.setStyleSheet("background: transparent;")
        nav_items_layout = QVBoxLayout(nav_items_container)
        nav_items_layout.setContentsMargins(0, 0, 0, 0)
        nav_items_layout.setSpacing(2)

        for text, icon_name, key in nav_items:
            item = SidebarNavItem(text, icon_name, key, nav_items_container)
            item.clicked.connect(lambda k=key: self._on_nav_clicked(k))
            nav_items_layout.addWidget(item)
            self.buttons[key] = item
        nav_items_layout.addStretch(1)

        self.nav_scroll = QScrollArea(self.nav_card)
        self.nav_scroll.setWidgetResizable(True)
        self.nav_scroll.setFrameShape(QFrame.NoFrame)
        self.nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.nav_scroll.setStyleSheet("background: transparent; border: none;")
        self.nav_scroll.setWidget(nav_items_container)
        nav_card_layout.addWidget(self.nav_scroll, 1)

        root_layout.addWidget(self.nav_card, 1)

        # =====================================================================
        # 2. BOTTOM CARD: معلومات سريعة
        # =====================================================================
        self.info_card = QFrame(self)
        self.info_card.setObjectName("infoCard")
        self.info_card.setStyleSheet("""
            QFrame#infoCard {
                background-color: #FFFFFF;
                border: 1px solid #D9E3EF;
                border-radius: 10px;
            }
        """)
        info_card_layout = QVBoxLayout(self.info_card)
        info_card_layout.setContentsMargins(0, 0, 0, 4)
        info_card_layout.setSpacing(3)

        # Blue Header Banner: [ ✕ (Left) ] <---------- [ معلومات سريعة ] [ 📊 (Right) ]
        info_header = QFrame(self.info_card)
        info_header.setFixedHeight(44)
        info_header.setLayoutDirection(Qt.LeftToRight)
        info_header.setStyleSheet("""
            QFrame {
                background-color: #1685E5;
                border-top-left-radius: 9px;
                border-top-right-radius: 9px;
                border: none;
            }
        """)
        ih_layout = QHBoxLayout(info_header)
        ih_layout.setDirection(QBoxLayout.LeftToRight)
        ih_layout.setContentsMargins(8, 0, 8, 0)
        ih_layout.setSpacing(6)

        # Left: Close / Minimize icon
        lbl_ih_close = QLabel("✕", info_header)
        lbl_ih_close.setStyleSheet("background: transparent; border: none; color: #FFFFFF; font-size: 8pt; font-weight: bold;")
        ih_layout.addWidget(lbl_ih_close, 0, Qt.AlignVCenter)
        ih_layout.addStretch(1)

        # Right: Title + Analytics icon
        lbl_ih_title = QLabel("معلومات سريعة", info_header)
        lbl_ih_title.setStyleSheet("background: transparent; border: none; color: #FFFFFF; font-weight: bold; font-size: 10.5pt;")
        ih_layout.addWidget(lbl_ih_title, 0, Qt.AlignVCenter)

        lbl_ih_icon = QLabel(info_header)
        lbl_ih_icon.setFixedSize(22, 22)
        lbl_ih_icon.setPixmap(get_pixmap("reports", 22))
        lbl_ih_icon.setStyleSheet("background: transparent; border: none;")
        ih_layout.addWidget(lbl_ih_icon, 0, Qt.AlignVCenter)

        info_card_layout.addWidget(info_header)

        # 5 Compact Information Cards
        stats_box = QWidget(self.info_card)
        stats_box_layout = QVBoxLayout(stats_box)
        stats_box_layout.setContentsMargins(5, 3, 5, 2)
        stats_box_layout.setSpacing(3)

        # Stat 1: إجمالي المنتجات
        self.row_products = QuickInfoRow("إجمالي المنتجات", "products", "#F0F7FF", "#D0E1FD", "#0F172A", "products", stats_box)
        self.row_products.clicked.connect(lambda: self._on_nav_clicked("products"))
        stats_box_layout.addWidget(self.row_products)

        # Stat 2: منتجات منخفضة
        self.row_low = QuickInfoRow("منتجات منخفضة", "low_stock", "#FFFDF5", "#FEF08A", "#DC2626", "low_stock", stats_box)
        self.row_low.clicked.connect(lambda: self._on_nav_clicked("low_stock"))
        stats_box_layout.addWidget(self.row_low)

        # Stat 3: قيمة المخزون
        self.row_val = QuickInfoRow("قيمة المخزون", "inventory_val", "#F0FDF4", "#BBF7D0", "#0F172A", "inventory", stats_box)
        self.row_val.clicked.connect(lambda: self._on_nav_clicked("inventory"))
        stats_box_layout.addWidget(self.row_val)

        # Stat 4: العملاء
        self.row_customers = QuickInfoRow("العملاء", "customers", "#F0F9FF", "#BAE6FD", "#0369A1", "customers", stats_box)
        self.row_customers.clicked.connect(lambda: self._on_nav_clicked("customers"))
        stats_box_layout.addWidget(self.row_customers)

        # Stat 5: الموردون
        self.row_suppliers = QuickInfoRow("الموردون", "suppliers", "#FFF7ED", "#FED7AA", "#C2410C", "suppliers", stats_box)
        self.row_suppliers.clicked.connect(lambda: self._on_nav_clicked("suppliers"))
        stats_box_layout.addWidget(self.row_suppliers)

        info_card_layout.addWidget(stats_box)
        root_layout.addWidget(self.info_card, 0)
        # Legacy/Test compatibility aliases
        self.stats_card = self.info_card
        self.lbl_total_products = self.row_products.lbl_val
        self.lbl_low_stock = self.row_low.lbl_val
        self.lbl_inventory_val = self.row_val.lbl_val

        # Set default active navigation
        self.set_active_key("products")

    @property
    def btn_new_invoice(self):
        parent = self.parent()
        while parent:
            if hasattr(parent, "products_view") and hasattr(parent.products_view, "btn_create_invoice"):
                return parent.products_view.btn_create_invoice
            parent = parent.parent()
        return None

    def _on_nav_clicked(self, key: str):
        self.set_active_key(key)
        self.navigation_requested.emit(key)

    def set_active_key(self, active_key: str):
        for key, btn in self.buttons.items():
            btn.set_active(key == active_key)

    def update_stats(self, stats: dict):
        total_p = stats.get("total_products", 0)
        low_p = stats.get("low_stock_count", 0)
        inv_val = stats.get("total_inventory_value", 0.0)
        cust_cnt = stats.get("customers_count", 0)
        supp_cnt = stats.get("suppliers_count", 0)

        self.row_products.set_value(format_number(total_p))
        self.row_low.set_value(format_number(low_p))
        val_str = f"{int(inv_val):,}" if inv_val > 0 else "0"
        self.row_val.set_value(val_str)
        self.row_customers.set_value(format_number(cust_cnt))
        self.row_suppliers.set_value(format_number(supp_cnt))
