"""
Main Application Window for AgriStore (المخزن)
Modern Redesign matching Screenshot 2:
1. Vibrant Blue Title Bar (#1685E5) with 3x3 launcher dots, 3D app cube, Arabic title,
   and Windows control buttons (Minimize, Maximize/Restore, Close).
2. Top Toolbar: the full coloured action cards (create invoice, products, stock, ...)
   (navigation lives in the sidebar, not here).
3. Pale Blue-Gray Application Canvas (#F2F6FC).
4. Central Workspace holding responsive view cards.
5. Right Sidebar: one continuous navigation column (القائمة الرئيسية).
6. Bottom Status Bar with live datetime, system branding, user, and database status.
"""
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QStackedWidget,
    QLabel, QFrame, QMessageBox, QPushButton
)
from PySide6.QtCore import Qt, QPoint
from ui.theme import APP_STYLESHEET
from ui.ribbon_toolbar import RibbonToolbar
from ui.sidebar import RightSidebar
from ui.status_bar import AppStatusBar
from ui.views.products_view import ProductsView
from ui.views.dashboard_view import DashboardView
from ui.views.pos_view import SalesPOSView
from ui.views.purchases_view import PurchasesView
from ui.views.inventory_view import InventoryBatchesView, LowStockView, MovementsView
from ui.views.returns_view import ReturnsView
from ui.views.stocktake_view import StocktakeView
from ui.views.finance_views import CustomersView, SuppliersView, ExpensesView, ReportsView
from ui.views.settings_view import SettingsView
from database.db_manager import DatabaseManager
from database.repositories.product_repo import ProductRepository
from utils.icon_loader import get_pixmap, get_app_icon


class CustomTitleBar(QFrame):
    """
    Modern Title Bar matching Screenshot 2:
    - Left: 3x3 launcher dots + 3D isometric app cube + Arabic title text
    - Right: Minimize, Maximize/Restore, and Close buttons with smooth hover states
    - Dragging window & double click to toggle maximize
    """
    def __init__(self, parent_window: QMainWindow):
        super().__init__(parent_window)
        self.parent_window = parent_window
        self.setFixedHeight(34)
        self.setLayoutDirection(Qt.LeftToRight)
        self._drag_pos = None

        self.setStyleSheet("""
            CustomTitleBar {
                background-color: #1685E5;
                border: none;
            }
            QLabel {
                color: #FFFFFF;
                font-weight: bold;
                font-size: 8.5pt;
                background: transparent;
                border: none;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 0, 0)
        layout.setSpacing(8)

        # 1. 3x3 Grid Dots Launcher
        lbl_grid = QLabel(self)
        lbl_grid.setFixedSize(16, 16)
        lbl_grid.setPixmap(get_pixmap("grid_dots", 16))
        layout.addWidget(lbl_grid, 0, Qt.AlignVCenter)

        # 2. 3D Isometric App Cube Icon
        lbl_icon = QLabel(self)
        lbl_icon.setFixedSize(20, 20)
        lbl_icon.setPixmap(get_pixmap("app_cube", 20))
        layout.addWidget(lbl_icon, 0, Qt.AlignVCenter)

        # 3. Application Title Text
        self.lbl_title = QLabel("المخزن — لإدارة المبيعات والمخزون", self)
        layout.addWidget(self.lbl_title, 0, Qt.AlignVCenter)

        layout.addStretch(1)

        # 4. Window Control Buttons: Min, Max/Restore, Close
        btn_style_common = """
            QPushButton {
                background-color: transparent;
                border: none;
                color: #FFFFFF;
                font-family: 'Segoe UI', sans-serif;
                font-size: 10pt;
                font-weight: normal;
                min-width: 44px;
                max-width: 44px;
                min-height: 34px;
                max-height: 34px;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 0.18);
            }
            QPushButton:pressed {
                background-color: rgba(255, 255, 255, 0.28);
            }
        """

        self.btn_min = QPushButton("─", self)
        self.btn_min.setStyleSheet(btn_style_common)
        self.btn_min.setCursor(Qt.PointingHandCursor)
        self.btn_min.clicked.connect(self.parent_window.showMinimized)
        layout.addWidget(self.btn_min, 0, Qt.AlignVCenter)

        self.btn_max = QPushButton("🗖", self)
        self.btn_max.setStyleSheet(btn_style_common)
        self.btn_max.setCursor(Qt.PointingHandCursor)
        self.btn_max.clicked.connect(self._toggle_maximize)
        layout.addWidget(self.btn_max, 0, Qt.AlignVCenter)

        self.btn_close = QPushButton("✕", self)
        self.btn_close.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                color: #FFFFFF;
                font-family: 'Segoe UI', sans-serif;
                font-size: 9.5pt;
                min-width: 44px;
                max-width: 44px;
                min-height: 34px;
                max-height: 34px;
            }
            QPushButton:hover {
                background-color: #E81123;
            }
            QPushButton:pressed {
                background-color: #C40E1E;
            }
        """)
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.clicked.connect(self.parent_window.close)
        layout.addWidget(self.btn_close, 0, Qt.AlignVCenter)

    def _toggle_maximize(self):
        if self.parent_window.isMaximized():
            self.parent_window.showNormal()
            self.btn_max.setText("🗖")
        else:
            self.parent_window.showMaximized()
            self.btn_max.setText("❐")

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.parent_window.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and self._drag_pos and not self.parent_window.isMaximized():
            self.parent_window.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._toggle_maximize()
            event.accept()


class MainWindow(QMainWindow):
    BASE_TITLE_PREFIX = "المخزن — لإدارة المبيعات والمخزون"
    DEFAULT_SHOP_SUBTITLE = "إدارة المخازن والمبيعات"

    def __init__(self, license_info: dict = None):
        super().__init__()
        self.license_info = license_info or {}
        self.db = DatabaseManager.get_instance()
        self.product_repo = ProductRepository()
        self._shown_once = False

        self.setWindowTitle(f"{self.BASE_TITLE_PREFIX} - {self.DEFAULT_SHOP_SUBTITLE}")
        self.setWindowIcon(get_app_icon())
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        # Responsive minimum size for 14-inch laptops (1366x768) and 150% DPI scaling
        self.setMinimumSize(960, 540)
        self.setWindowState(Qt.WindowMaximized)
        self.setStyleSheet(APP_STYLESHEET)

        self._build_ui()
        self.update_window_title_from_settings()
        self.refresh_sidebar_stats()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._shown_once:
            self._shown_once = True
            self.setWindowState(self.windowState() | Qt.WindowMaximized)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == event.Type.WindowStateChange:
            if hasattr(self, "title_bar") and hasattr(self.title_bar, "btn_max"):
                if self.isMaximized():
                    self.title_bar.btn_max.setText("❐")
                else:
                    self.title_bar.btn_max.setText("🗖")

    def get_effective_shop_name(self) -> str:
        saved_name = (self.db.get_setting("shop_name", "") or "").strip()
        if saved_name:
            return saved_name
        lic_name = (self.license_info.get("shop_name", "") or "").strip()
        if lic_name:
            return lic_name
        return self.DEFAULT_SHOP_SUBTITLE

    def update_window_title_from_settings(self):
        shop_name = self.get_effective_shop_name()
        if shop_name.startswith(self.BASE_TITLE_PREFIX):
            full_title = shop_name
        else:
            full_title = f"{self.BASE_TITLE_PREFIX} - {shop_name}"

        self.setWindowTitle(full_title)
        if hasattr(self, "title_bar") and hasattr(self.title_bar, "lbl_title"):
            self.title_bar.lbl_title.setText(full_title)

        if hasattr(self, "status_bar"):
            if self.license_info.get("is_dev_mode"):
                self.status_bar.set_license_status(f"وضع التطوير والاختبار | {shop_name}", True)
            else:
                self.status_bar.set_license_status(f"الترخيص: مفعل باسم ({shop_name})", True)

    def _build_ui(self):
        central = QWidget(self)
        central.setStyleSheet("background-color: #F2F6FC;")
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Top Blue Title Banner
        self.title_bar = CustomTitleBar(self)
        root_layout.addWidget(self.title_bar)

        # 2. Top Toolbar (search + printing + quick daily actions)
        self.ribbon = RibbonToolbar(self)
        self.ribbon.action_triggered.connect(self.navigate_to)
        # The restored toolbar has no search box; wire it only when it exists.
        if hasattr(self.ribbon, "search_requested"):
            self.ribbon.search_requested.connect(self.on_global_search)
        root_layout.addWidget(self.ribbon)
        self.tab_bar = None

        # 3. Middle Body: Left/Center Workspace + Right Sidebar
        body_widget = QWidget(self)
        body_widget.setStyleSheet("background-color: #F2F6FC;")
        body_widget.setLayoutDirection(Qt.LeftToRight)
        body_layout = QHBoxLayout(body_widget)
        body_layout.setContentsMargins(6, 6, 6, 6)
        body_layout.setSpacing(6)

        # Left/Center Workspace (directly holds QStackedWidget)
        workspace_widget = QWidget(self)
        workspace_widget.setStyleSheet("background-color: #F2F6FC;")
        workspace_layout = QVBoxLayout(workspace_widget)
        workspace_layout.setContentsMargins(0, 0, 0, 0)
        workspace_layout.setSpacing(0)

        self.stack = QStackedWidget(self)
        self.stack.setStyleSheet("background-color: #F2F6FC;")
        workspace_layout.addWidget(self.stack, 1)

        # Right Sidebar
        self.sidebar = RightSidebar(self)
        self.sidebar.navigation_requested.connect(self.navigate_to)

        body_layout.addWidget(workspace_widget, 1)
        body_layout.addWidget(self.sidebar, 0)
        root_layout.addWidget(body_widget, 1)

        # 4. Bottom Status Bar
        self.status_bar = AppStatusBar(self)
        root_layout.addWidget(self.status_bar)

        # Register Views
        self.views = {}
        self._init_views()

    def _init_views(self):
        # 1. Dashboard
        self.dashboard_view = DashboardView(self)
        self.dashboard_view.navigate_requested.connect(self.navigate_to)
        self.register_view("dashboard", self.dashboard_view)

        # 2. Products (Primary Reference Screen)
        self.products_view = ProductsView(self)
        self.products_view.data_changed.connect(self.refresh_sidebar_stats)
        self.products_view.close_requested.connect(lambda: self.navigate_to("dashboard"))
        self.products_view.create_invoice_requested.connect(self.open_invoice_workflow)
        self.register_view("products", self.products_view)

        # 3. Sales & POS
        self.sales_view = SalesPOSView(self)
        self.sales_view.sale_completed.connect(self._on_sale_or_purchase_completed)
        self.register_view("sales", self.sales_view)

        # 4. Purchases (Add Product to Inventory / Purchase Entry)
        self.purchases_view = PurchasesView(self)
        self.purchases_view.purchase_completed.connect(self._on_sale_or_purchase_completed)
        self.register_view("purchases", self.purchases_view)

        # 5. Inventory Batches & Expiry
        self.inventory_view = InventoryBatchesView(self)
        self.inventory_view.data_changed.connect(self.refresh_sidebar_stats)
        self.register_view("inventory", self.inventory_view)

        # 6. Stock Movements
        self.movements_view = MovementsView(self)
        self.movements_view.data_changed.connect(self.refresh_sidebar_stats)
        self.register_view("movements", self.movements_view)

        # 6a. Stocktaking (جرد المخزون)
        self.stocktake_view = StocktakeView(self)
        self.stocktake_view.data_changed.connect(self.refresh_sidebar_stats)
        self.register_view("stocktake", self.stocktake_view)

        # 6b. Sales Returns log (its own screen, next to حركة المخزون in the sidebar)
        self.returns_view = ReturnsView(self)
        self.returns_view.data_changed.connect(self.refresh_sidebar_stats)
        self.register_view("returns", self.returns_view)

        # 7. Low Stock Alerts
        self.low_stock_view = LowStockView(self)
        self.register_view("low_stock", self.low_stock_view)

        # 8. Customers
        self.customers_view = CustomersView(self)
        self.customers_view.data_changed.connect(self._on_contacts_changed)
        self.register_view("customers", self.customers_view)

        # 9. Suppliers
        self.suppliers_view = SuppliersView(self)
        self.suppliers_view.data_changed.connect(self._on_contacts_changed)
        self.register_view("suppliers", self.suppliers_view)

        # 10. Expenses
        self.expenses_view = ExpensesView(self)
        self.expenses_view.data_changed.connect(self._on_expenses_changed)
        self.register_view("expenses", self.expenses_view)

        # 11. Financial Reports
        self.reports_view = ReportsView(self)
        self.register_view("reports", self.reports_view)

        # 12. Settings & Backup/Restore
        self.settings_view = SettingsView(self.license_info, self)
        self.settings_view.settings_updated.connect(self._on_settings_updated)
        self.register_view("settings", self.settings_view)

        # Default start on ProductsView
        self.navigate_to("products")

    def register_view(self, key: str, widget: QWidget):
        self.views[key] = widget
        self.stack.addWidget(widget)

    def _on_settings_updated(self):
        self.update_window_title_from_settings()
        self.refresh_sidebar_stats()
        for v in self.views.values():
            if hasattr(v, "refresh_data"):
                try:
                    v.refresh_data()
                except Exception:
                    pass
            elif hasattr(v, "load_data"):
                try:
                    v.load_data()
                except Exception:
                    pass

    def open_invoice_workflow(self, preselect_product_id=None):
        self.navigate_to("sales")
        self.sales_view.start_new_invoice(preselect_product_id=preselect_product_id)

    def _on_contacts_changed(self):
        self.refresh_sidebar_stats()
        if hasattr(self, "sales_view"):
            self.sales_view.refresh_data()
        if hasattr(self, "purchases_view"):
            self.purchases_view.refresh_data()
        if hasattr(self, "dashboard_view"):
            self.dashboard_view.refresh_data()

    def _on_expenses_changed(self):
        if hasattr(self, "reports_view"):
            self.reports_view.refresh_data()
        if hasattr(self, "dashboard_view"):
            self.dashboard_view.refresh_data()

    def _on_sale_or_purchase_completed(self):
        self.refresh_sidebar_stats()
        if hasattr(self, "products_view"):
            self.products_view.refresh_data()
        if hasattr(self, "customers_view"):
            self.customers_view.refresh_data()
        if hasattr(self, "suppliers_view"):
            self.suppliers_view.refresh_data()
        if hasattr(self, "inventory_view"):
            self.inventory_view.refresh_data()
        if hasattr(self, "movements_view"):
            self.movements_view.refresh_data()
        if hasattr(self, "stocktake_view"):
            self.stocktake_view.refresh_data()
        if hasattr(self, "returns_view"):
            self.returns_view.refresh_data()

    def navigate_to(self, key: str):
        if key in ("new_invoice", "pos"):
            self.open_invoice_workflow()
            return

        if key == "logout":
            ans = QMessageBox.question(
                self, "تسجيل خروج", "هل تريد إغلاق البرنامج؟",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            if ans == QMessageBox.Yes:
                self.close()
            return

        if key == "print_receipt":
            self.print_last_receipt()
            return

        if key == "sales_return":
            self.open_sales_return_workflow()
            return

        if key == "backup":
            self.settings_view.create_backup()
            return

        if key == "restore":
            self.settings_view.restore_backup()
            return

        if key == "units":
            from ui.dialogs.product_dialog import UnitDialog
            dlg = UnitDialog(self)
            dlg.exec()
            if hasattr(self, "products_view"):
                self.products_view.refresh_data()
            return

        if key == "categories":
            from ui.dialogs.master_data_dialogs import CategoryManagementDialog
            dlg = CategoryManagementDialog(self)
            dlg.exec()
            if getattr(dlg, "data_modified", False) and hasattr(self, "products_view"):
                self.products_view.refresh_data()
            return

        if key == "brands":
            from ui.dialogs.master_data_dialogs import BrandManagementDialog
            dlg = BrandManagementDialog(self)
            dlg.exec()
            if getattr(dlg, "data_modified", False) and hasattr(self, "products_view"):
                self.products_view.refresh_data()
            return

        if key == "tools":
            from ui.dialogs.master_data_dialogs import ToolsDialog
            dlg = ToolsDialog(self, settings_view=self.settings_view)
            dlg.exec()
            return

        if key == "batches":
            key = "inventory"
        elif key in ("lock_screen", "permissions"):
            QMessageBox.information(self, "النظام", "المستخدم الحالي: مدير النظام (صلاحيات كاملة).")
            return

        if key in self.views:
            self.update_window_title_from_settings()
            widget = self.views[key]
            self.stack.setCurrentWidget(widget)
            if hasattr(widget, "refresh_data"):
                widget.refresh_data()
            self.sidebar.set_active_key(key)
            self.ribbon.set_active_key(key)
            self.refresh_sidebar_stats()

    def on_global_search(self, text: str):
        """Toolbar search box: open the products screen and filter it by the typed term."""
        term = (text or "").strip()
        self.navigate_to("products")
        if hasattr(self, "products_view"):
            self.products_view.inp_search.setText(term)

    def open_sales_return_workflow(self):
        """Quick daily action: record a sales return straight from the toolbar."""
        if not hasattr(self, "sales_view"):
            return
        self.navigate_to("sales")
        self.sales_view.open_sales_return_dialog()

    def print_last_receipt(self):
        """Quick daily action: preview and print the thermal receipt of the last saved invoice."""
        try:
            rows = self.sales_view.sales_repo.get_sales(limit=1)
        except Exception:
            rows = []
        if not rows:
            QMessageBox.information(self, "تنبيه", "لا توجد فواتير مبيعات محفوظة لطباعة إيصال لها بعد.")
            return
        self.sales_view.print_receipt_by_id(int(rows[0]["id"]))

    def refresh_sidebar_stats(self):
        """
        Refreshes the dashboard summary numbers (they used to be drawn in the sidebar).
        Kept under the same name because the views already emit signals into it.
        """
        try:
            if hasattr(self, "dashboard_view"):
                self.dashboard_view.refresh_data()
        except Exception:
            pass


