"""
Horizontal Tab Bar Widget for AgriStore
Matches the reference screenshot's tab strip with close '✕' buttons
and bright blue (#1685E5) active tab state.
"""
from __future__ import annotations
from PySide2.QtWidgets import QFrame, QHBoxLayout, QPushButton, QLabel, QWidget
from PySide2.QtCore import Qt, Signal

class TabItemWidget(QFrame):
    clicked = Signal(str)
    close_clicked = Signal(str)

    def __init__(self, key: str, title: str, active: bool = False, parent=None):
        super().__init__(parent)
        self.key = key
        self.title = title
        self.is_active = active
        self.setFixedHeight(28)
        self.setCursor(Qt.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 10, 2)
        layout.setSpacing(6)

        self.btn_close = QPushButton("✕")
        self.btn_close.setFixedSize(16, 16)
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.clicked.connect(lambda: self.close_clicked.emit(self.key))

        self.lbl_title = QLabel(title)
        self.lbl_title.setAlignment(Qt.AlignCenter)

        layout.addWidget(self.btn_close)
        layout.addWidget(self.lbl_title)

        self.set_active(active)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.key)
        super().mousePressEvent(event)

    def set_active(self, active: bool):
        self.is_active = active
        if active:
            self.setStyleSheet("""
                TabItemWidget {
                    background-color: #1685E5;
                    border: 1px solid #1565c0;
                    border-bottom: none;
                    border-top-left-radius: 4px;
                    border-top-right-radius: 4px;
                }
            """)
            self.lbl_title.setStyleSheet("color: #ffffff; font-weight: bold; font-size: 8.5pt; border: none; background: transparent;")
            self.btn_close.setStyleSheet("""
                QPushButton {
                    background: transparent;
                    color: #ffffff;
                    border: none;
                    font-size: 7.5pt;
                    font-weight: bold;
                }
                QPushButton:hover { color: #fca5a5; }
            """)
        else:
            self.setStyleSheet("""
                TabItemWidget {
                    background-color: #f3f5f8;
                    border: 1px solid #d0d9e2;
                    border-bottom: none;
                    border-top-left-radius: 4px;
                    border-top-right-radius: 4px;
                }
                TabItemWidget:hover {
                    background-color: #e2e8f0;
                }
            """)
            self.lbl_title.setStyleSheet("color: #1e293b; font-weight: bold; font-size: 8pt; border: none; background: transparent;")
            self.btn_close.setStyleSheet("""
                QPushButton {
                    background: transparent;
                    color: #64748b;
                    border: none;
                    font-size: 7.5pt;
                }
                QPushButton:hover { color: #dc2626; }
            """)


class WorkspaceTabBar(QFrame):
    tab_selected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(32)
        self.setLayoutDirection(Qt.LeftToRight)
        self.setStyleSheet("""
            WorkspaceTabBar {
                background-color: #eef4f7;
                border-bottom: 1px solid #D9E3EF;
            }
        """)

        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(4, 4, 4, 0)
        self.layout.setSpacing(3)

        # Tabs ordered left-to-right matching the reference screenshot
        self.tabs_spec = [
            ("settings", "الإعدادات"),
            ("reports", "التقارير"),
            ("expenses", "المصروفات"),
            ("suppliers", "الموردون"),
            ("customers", "العملاء"),
            ("movements", "حركة المخزون"),
            ("purchases", "المشتريات"),
            ("sales", "المبيعات"),
            ("inventory", "المخزون"),
            ("products", "المنتجات"),
        ]

        self.tab_widgets = {}
        for key, title in self.tabs_spec:
            w = TabItemWidget(key, title, active=(key == "products"), parent=self)
            w.clicked.connect(self._on_tab_clicked)
            w.close_clicked.connect(self._on_tab_close)
            self.layout.addWidget(w)
            self.tab_widgets[key] = w

        self.layout.addStretch(1)

    def _on_tab_clicked(self, key: str):
        self.set_active_tab(key)
        self.tab_selected.emit(key)

    def _on_tab_close(self, key: str):
        # Always keep products tab available; switching back to products when closing another tab
        if key != "products":
            self.set_active_tab("products")
            self.tab_selected.emit("products")

    def set_active_tab(self, active_key: str):
        # If key is not in visible tabs (e.g., dashboard or low_stock), ensure we highlight appropriately or add dynamically
        for k, w in self.tab_widgets.items():
            w.set_active(k == active_key)
