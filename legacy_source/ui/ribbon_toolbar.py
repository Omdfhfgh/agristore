"""
Modern Toolbar Widget for AgriStore (المخزن)
- Promotes 'إنشاء فاتورة' with distinctive green styling at the far-right end
- Correctly links 'حركة المخزون' to the inventory movement ledger
- Dynamic label widths preventing text clipping (e.g. 'استعادة احتياطي')
- Consistent 70px height, aligned cards, equal spacing, and active downward indicator
"""
from __future__ import annotations
from PySide2.QtWidgets import (
    QFrame, QWidget, QHBoxLayout, QVBoxLayout, QLabel,
    QScrollArea
)
from PySide2.QtCore import Qt, Signal, QPoint
from PySide2.QtGui import QPainter, QColor, QPolygon, QFontMetrics
from utils.icon_loader import get_pixmap


class ToolbarCardButton(QFrame):
    clicked = Signal()

    def __init__(self, text: str, icon_name: str, action_key: str, is_promoted: bool = False, parent=None):
        super().__init__(parent)
        self.action_key = action_key
        self.icon_name = icon_name
        self.is_promoted = is_promoted
        self._is_active = False
        self._is_hovered = False

        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 5, 4, 5)
        layout.setSpacing(3)
        layout.setAlignment(Qt.AlignCenter)

        # 1. Enlarged navigation icon
        self.lbl_icon = QLabel(self)
        self.lbl_icon.setAlignment(Qt.AlignCenter)
        self.lbl_icon.setFixedSize(40, 40)
        self.lbl_icon.setStyleSheet("background: transparent; border: none;")
        layout.addWidget(self.lbl_icon, 0, Qt.AlignCenter)

        # 2. Text Label
        self.lbl_text = QLabel(text, self)
        self.lbl_text.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.lbl_text, 0, Qt.AlignCenter)

        # Dynamic responsive width so text like 'استعادة احتياطي' never clips
        label_font = self.lbl_text.font()
        label_font.setPointSizeF(11)
        fm = QFontMetrics(label_font)
        req_w = fm.horizontalAdvance(text) + 44
        card_w = max(112, req_w)
        self.setFixedSize(card_w, 104)

        self._update_icon()
        self._update_style()

    def _update_icon(self):
        icon_to_use = self.icon_name
        if self.is_promoted and self._is_active:
            icon_to_use = "cart_white"
        self.lbl_icon.setPixmap(get_pixmap(icon_to_use, 40))

    def set_active(self, active: bool):
        if self._is_active != active:
            self._is_active = active
            self._update_icon()
            self._update_style()
            self.update()

    def _update_style(self):
        if self.is_promoted:
            # Special prominent green styling for 'إنشاء فاتورة'
            if self._is_active:
                self.setStyleSheet("""
                    ToolbarCardButton {
                        background-color: #20B96B;
                        border: 2px solid #1685E5;
                        border-radius: 10px;
                    }
                """)
                self.lbl_text.setStyleSheet("background: transparent; border: none; color: #FFFFFF; font-size: 11pt; font-weight: bold;")
            elif self._is_hovered:
                self.setStyleSheet("""
                    ToolbarCardButton {
                        background-color: #DCFCE7;
                        border: 1.5px solid #16A34A;
                        border-radius: 10px;
                    }
                """)
                self.lbl_text.setStyleSheet("background: transparent; border: none; color: #15803D; font-size: 11pt; font-weight: bold;")
            else:
                self.setStyleSheet("""
                    ToolbarCardButton {
                        background-color: #EBF8F2;
                        border: 1.5px solid #20B96B;
                        border-radius: 10px;
                    }
                """)
                self.lbl_text.setStyleSheet("background: transparent; border: none; color: #166534; font-size: 11pt; font-weight: bold;")
            return

        # Standard card styling
        if self._is_active:
            self.setStyleSheet("""
                ToolbarCardButton {
                    background-color: #E8F2FE;
                    border: 1.5px solid #1685E5;
                    border-radius: 10px;
                }
            """)
            self.lbl_text.setStyleSheet("background: transparent; border: none; color: #1685E5; font-size: 11pt; font-weight: bold;")
        elif self._is_hovered:
            self.setStyleSheet("""
                ToolbarCardButton {
                    background-color: #F5F9FF;
                    border: 1px solid #90CAF9;
                    border-radius: 10px;
                }
            """)
            self.lbl_text.setStyleSheet("background: transparent; border: none; color: #1685E5; font-size: 11pt; font-weight: bold;")
        else:
            self.setStyleSheet("""
                ToolbarCardButton {
                    background-color: #FFFFFF;
                    border: 1px solid #D9E3EF;
                    border-radius: 10px;
                }
            """)
            self.lbl_text.setStyleSheet("background: transparent; border: none; color: #172B4D; font-size: 11pt; font-weight: bold;")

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

    def paintEvent(self, event):
        super().paintEvent(event)
        # Draw active downward indicator caret at bottom center if active
        if self._is_active:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.Antialiasing)
            caret_color = QColor("#1685E5")
            painter.setBrush(caret_color)
            painter.setPen(Qt.NoPen)
            cx = self.width() // 2
            cy = self.height() - 2
            points = [QPoint(cx - 5, cy - 4), QPoint(cx + 5, cy - 4), QPoint(cx, cy)]
            painter.drawPolygon(QPolygon(points))
            painter.end()


class RibbonToolbar(QFrame):
    action_triggered = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(126)
        self.setLayoutDirection(Qt.RightToLeft)
        self.setStyleSheet("""
            RibbonToolbar {
                background-color: #F2F6FC;
                border-bottom: 1px solid #D9E3EF;
            }
        """)

        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(8, 10, 8, 10)
        main_layout.setSpacing(0)

        # Scroll area so buttons never compress or clip on narrow screens
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setStyleSheet("background: transparent; border: none;")

        container = QWidget()
        container.setStyleSheet("background: transparent;")
        container_layout = QHBoxLayout(container)
        container_layout.setContentsMargins(0, 0, 0, 0)
        container_layout.setSpacing(10)
        container_layout.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        # RTL order - 'إنشاء فاتورة' is prominently at far right (first item)
        cards_spec = [
            ("إنشاء فاتورة", "cart_green", "new_invoice", True),
            ("المنتجات", "products", "products", False),
            ("المخزون", "inventory", "inventory", False),
            ("حركة المخزون", "movements", "movements", False),
            ("العملاء", "customers", "customers", False),
            ("الموردون", "suppliers", "suppliers", False),
            ("المصروفات", "expenses", "expenses", False),
            ("التقارير", "reports", "reports", False),
            ("أدوات", "tools", "tools", False),
            ("إعدادات", "settings", "settings", False),
            ("احتياطي", "backup", "backup", False),
            ("استعادة احتياطي", "restore", "restore", False),
            ("تسجيل خروج", "logout", "logout", False),
        ]

        self.buttons = {}
        for text, icon_name, key, is_promoted in cards_spec:
            btn = ToolbarCardButton(text, icon_name, key, is_promoted=is_promoted, parent=container)
            btn.clicked.connect(lambda k=key: self._on_button_clicked(k))
            container_layout.addWidget(btn)
            self.buttons[key] = btn

        container_layout.addStretch(1)
        scroll.setWidget(container)
        main_layout.addWidget(scroll)

        # Set default active card to products
        self.set_active_key("products")

    def _on_button_clicked(self, key: str):
        self.set_active_key(key)
        self.action_triggered.emit(key)

    def set_active_key(self, active_key: str):
        # Handle key aliases
        target_key = active_key
        if active_key in ("sales", "pos"):
            target_key = "new_invoice"

        for key, btn in self.buttons.items():
            btn.set_active(key == target_key)
