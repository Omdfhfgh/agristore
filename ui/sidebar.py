"""
Right sidebar for AgriStore (المخزن)
====================================
One clean, continuous navigation column:

    ┌─────────────────────────────┐
    │  القائمة الرئيسية      [🏠] │   header
    ├─────────────────────────────┤
    │  لوحة التحكم           [▦]  │   32 px rows, one icon each
    │  المنتجات              [▦]  │
    │  ...                        │
    │  الإعدادات             [▦]  │
    └─────────────────────────────┘

The old "معلومات سريعة" panel that sat at the bottom of this column is gone; its
numbers (total products, low stock, stock value, customers, suppliers) are now
summary cards on the dashboard itself.
"""
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QWidget, QBoxLayout, QScrollArea
)
from PySide6.QtCore import Qt, Signal
from utils.icon_loader import get_pixmap


NAV_ITEMS = [
    ("لوحة التحكم", "dashboard", "dashboard"),
    ("المنتجات", "products", "products"),
    ("إضافة منتج", "purchases", "purchases"),
    ("المخزون", "inventory", "inventory"),
    ("حركة المخزون", "movements", "movements"),
    ("جرد المخزون", "stocktake", "stocktake"),
    ("المرتجعات", "returns", "returns"),
    ("نواقص المخزون", "low_stock", "low_stock"),
    ("العملاء", "customers", "customers"),
    ("الموردون", "suppliers", "suppliers"),
    ("المصروفات", "expenses", "expenses"),
    ("التقارير", "reports", "reports"),
    ("الإعدادات", "settings", "settings"),
]


class SidebarNavItem(QFrame):
    """One navigation row: icon on the right, label next to it, same height for all."""

    clicked = Signal()
    ROW_HEIGHT = 32
    ICON_BOX_SIZE = 18
    ICON_TEXT_SPACING = 8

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

        # LeftToRight order: [ Text (stretch, right aligned) ] [ Icon (right edge) ]
        layout = QHBoxLayout(self)
        layout.setDirection(QBoxLayout.LeftToRight)
        layout.setContentsMargins(10, 0, 8, 0)
        layout.setSpacing(self.ICON_TEXT_SPACING)

        self.lbl_text = QLabel(text, self)
        self.lbl_text.setLayoutDirection(Qt.RightToLeft)
        self.lbl_text.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(self.lbl_text, 1, Qt.AlignVCenter)

        self.lbl_icon = QLabel(self)
        self.lbl_icon.setFixedSize(self.ICON_BOX_SIZE, self.ICON_BOX_SIZE)
        self.lbl_icon.setAlignment(Qt.AlignCenter)
        self.lbl_icon.setPixmap(get_pixmap(icon_name, self.ICON_BOX_SIZE))
        self.lbl_icon.setStyleSheet("background: transparent; border: none;")
        layout.addWidget(self.lbl_icon, 0, Qt.AlignVCenter)

        # Aliases kept for callers that used the old names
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
                    background-color: #E8F2FE;
                    border: none;
                    border-radius: 6px;
                }
            """)
            self.lbl_text.setStyleSheet(
                "background: transparent; border: none; color: #1685E5;"
                " font-weight: bold; font-size: 9pt;"
            )
        elif self._is_hovered:
            self.setStyleSheet("""
                SidebarNavItem {
                    background-color: #F5F8FF;
                    border: none;
                    border-radius: 6px;
                }
            """)
            self.lbl_text.setStyleSheet(
                "background: transparent; border: none; color: #1685E5;"
                " font-weight: 600; font-size: 9pt;"
            )
        else:
            self.setStyleSheet("""
                SidebarNavItem {
                    background-color: transparent;
                    border: none;
                    border-radius: 6px;
                }
            """)
            self.lbl_text.setStyleSheet(
                "background: transparent; border: none; color: #172B4D;"
                " font-weight: 600; font-size: 9pt;"
            )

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


class RightSidebar(QWidget):
    navigation_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(205)
        self.setLayoutDirection(Qt.LeftToRight)
        self.setStyleSheet("background-color: #F2F6FC;")

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(4, 4, 4, 4)
        root_layout.setSpacing(0)

        # Single navigation card: header + one continuous list
        self.nav_card = QFrame(self)
        self.nav_card.setObjectName("navCard")
        self.nav_card.setStyleSheet("""
            QFrame#navCard {
                background-color: #FFFFFF;
                border: 1px solid #D9E3EF;
                border-radius: 10px;
            }
        """)
        nav_card_layout = QVBoxLayout(self.nav_card)
        nav_card_layout.setContentsMargins(6, 8, 6, 8)
        nav_card_layout.setSpacing(4)

        # Header: [ القائمة الرئيسية ]  [ 🏠 ]
        header_widget = QWidget(self.nav_card)
        header_widget.setLayoutDirection(Qt.LeftToRight)
        header_layout = QHBoxLayout(header_widget)
        header_layout.setDirection(QBoxLayout.LeftToRight)
        header_layout.setContentsMargins(6, 0, 4, 4)
        header_layout.setSpacing(6)

        lbl_title = QLabel("القائمة الرئيسية", header_widget)
        lbl_title.setLayoutDirection(Qt.RightToLeft)
        lbl_title.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lbl_title.setStyleSheet(
            "background: transparent; border: none; color: #172B4D;"
            " font-weight: bold; font-size: 9.5pt;"
        )
        header_layout.addWidget(lbl_title, 1, Qt.AlignVCenter)

        lbl_home = QLabel(header_widget)
        lbl_home.setFixedSize(18, 18)
        lbl_home.setPixmap(get_pixmap("home", 18))
        lbl_home.setStyleSheet("background: transparent; border: none;")
        header_layout.addWidget(lbl_home, 0, Qt.AlignVCenter)

        nav_card_layout.addWidget(header_widget)

        separator = QFrame(self.nav_card)
        separator.setFixedHeight(1)
        separator.setStyleSheet("background-color: #E2E8F0; border: none;")
        nav_card_layout.addWidget(separator)

        # Navigation rows
        self.buttons = {}
        nav_items_container = QWidget()
        nav_items_container.setStyleSheet("background: transparent;")
        nav_items_layout = QVBoxLayout(nav_items_container)
        nav_items_layout.setContentsMargins(0, 2, 0, 0)
        nav_items_layout.setSpacing(2)

        for text, icon_name, key in NAV_ITEMS:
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
        """
        Kept as a no-op for compatibility. The quick numbers moved to the dashboard
        (see ui/views/dashboard_view.py), so nothing is drawn here any more.
        """
        return None
