"""
Dashboard View (لوحة التحكم)
Displays key agricultural store metrics, expiring batches alerts,
low stock summary, and recent sales invoices using the same classic visual design.
"""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QGridLayout
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont
from services.report_service import ReportService
from database.db_manager import DatabaseManager
from database.repositories.batch_repo import BatchRepository
from database.repositories.product_repo import ProductRepository
from database.repositories.sales_repo import SalesRepository
from utils.icon_loader import get_pixmap, format_currency, format_number
from utils.table_utils import configure_table_columns
from utils.date_format import fmt_date


class StatMetricCard(QFrame):
    def __init__(self, title: str, value: str, icon_name: str, accent_color: str, bg_tint: str, parent=None):
        super().__init__(parent)
        self.setLayoutDirection(Qt.RightToLeft)
        self.setStyleSheet(f"""
            StatMetricCard {{
                background-color: {bg_tint};
                border: 1px solid #D9E3EF;
                border-right: 4px solid {accent_color};
                border-radius: 5px;
            }}
            QLabel {{ border: none; background: transparent; }}
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        self.lbl_title = QLabel(title)
        self.lbl_title.setStyleSheet("color: #475569; font-size: 8pt; font-weight: bold;")
        self.lbl_title.setWordWrap(True)
        self.lbl_value = QLabel(value)
        self.lbl_value.setStyleSheet(f"color: {accent_color}; font-size: 11pt; font-weight: bold;")
        # One line per value: a wrapped amount reads as two numbers.
        self.lbl_value.setWordWrap(False)
        self.lbl_value.setMinimumWidth(110)
        text_col.addWidget(self.lbl_title)
        text_col.addWidget(self.lbl_value)

        lbl_icon = QLabel()
        lbl_icon.setPixmap(get_pixmap(icon_name, 30))

        layout.addLayout(text_col, 1)
        layout.addWidget(lbl_icon, 0, Qt.AlignLeft | Qt.AlignVCenter)

    def set_value(self, val: str):
        # Keep a minus in front of the number instead of letting bidi push it to the end.
        self.lbl_value.setText(f"\u200e{val}\u200e")


class DashboardView(QWidget):
    navigate_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.report_srv = ReportService()
        self.db = DatabaseManager.get_instance()
        self.batch_repo = BatchRepository()
        self.prod_repo = ProductRepository()
        self.sales_repo = SalesRepository()

        self.setLayoutDirection(Qt.RightToLeft)
        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(8, 10, 8, 6)
        main_layout.setSpacing(10)

        # Ten summary cards in two even rows: every number the app already knows, none twice
        grid = QGridLayout()
        grid.setSpacing(8)

        self.card_sales = StatMetricCard("إجمالي المبيعات", "0.00 جنيه", "sales", "#20B96B", "#f0fdf4")
        self.card_profit = StatMetricCard("إجمالي الربح التجاري", "0.00 جنيه", "reports", "#1685E5", "#f0f9ff")
        self.card_cust_debt = StatMetricCard("مديونيات العملاء (الآجل)", "0.00 جنيه", "invoices", "#E94B5A", "#fff1f2")
        self.card_inv_cost = StatMetricCard("قيمة المخزون (بسعر الشراء)", "0.00 جنيه", "inventory_val", "#d97706", "#fffbeb")
        self.card_products_count = StatMetricCard("إجمالي المنتجات", "0 صنف", "products", "#4F46E5", "#eef2ff")

        self.card_low_stock = StatMetricCard("أصناف ناقصة (تحت الحد الأدنى)", "0 صنف", "low_stock", "#ea580c", "#fff7ed")
        self.card_out_of_stock = StatMetricCard("أصناف نافذة (صفر مخزون)", "0 صنف", "inventory", "#DC2626", "#fef2f2")
        self.card_expiring = StatMetricCard(
            f"تشغيلات قريبة الانتهاء ({self.db.get_default_expiry_days()} يوم)",
            "0 تشغيلة", "barcode", "#7c3aed", "#f5f3ff"
        )
        self.card_customers_count = StatMetricCard("عدد العملاء", "0", "customers", "#0284C7", "#f0f9ff")
        self.card_suppliers_count = StatMetricCard("عدد الموردين", "0", "suppliers", "#0F766E", "#f0fdfa")

        for index, card in enumerate((
            self.card_sales,
            self.card_profit,
            self.card_cust_debt,
            self.card_inv_cost,
            self.card_products_count,
            self.card_low_stock,
            self.card_out_of_stock,
            self.card_expiring,
            self.card_customers_count,
            self.card_suppliers_count,
        )):
            grid.addWidget(card, index // 5, index % 5)
        for column in range(5):
            grid.setColumnStretch(column, 1)

        main_layout.addLayout(grid)

        # Recent sales invoices: takes the whole freed area (full width, taller, more rows)
        sales_frame = QFrame(self)
        sales_frame.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }")
        sales_lay = QVBoxLayout(sales_frame)
        sales_lay.setContentsMargins(6, 6, 6, 6)
        lbl_t2 = QLabel("🧾 أحدث فواتير المبيعات (انقر مرتين على أي فاتورة لفتحها)")
        lbl_t2.setStyleSheet("color: #1685E5; font-weight: bold; font-size: 9pt; border: none;")
        sales_lay.addWidget(lbl_t2)

        self.tbl_recent_sales = QTableWidget(self)
        configure_table_columns(self.tbl_recent_sales, [
            ("رقم الفاتورة", "interactive", 105, 110),
            ("التاريخ", "interactive", 85, 90),
            ("العميل", "stretch", 130, 150),
            ("عدد الأصناف", "interactive", 80, 85),
            ("الحالة", "interactive", 105, 115),
            ("الإجمالي", "interactive", 90, 95),
            ("المدفوع", "interactive", 90, 95),
            ("المتبقي", "interactive", 90, 95),
            ("طريقة الدفع", "interactive", 85, 90),
            ("الكاشير", "interactive", 95, 100),
        ], default_row_height=24)
        self.tbl_recent_sales.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_recent_sales.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_recent_sales.doubleClicked.connect(self._on_recent_sale_double_clicked)
        sales_lay.addWidget(self.tbl_recent_sales, 1)
        main_layout.addWidget(sales_frame, 1)

    def _on_recent_sale_double_clicked(self, index):
        row = index.row()
        if row < 0:
            return
        it0 = self.tbl_recent_sales.item(row, 0)
        if not it0:
            return
        sale_id = it0.data(Qt.UserRole)
        if not sale_id:
            return
        from ui.views.pos_view import SalesInvoiceViewDialog
        dlg = SalesInvoiceViewDialog(int(sale_id), parent=self.window())
        dlg.exec()

    def refresh_data(self):
        fin = self.report_srv.get_financial_summary()
        stats = self.prod_repo.get_summary_stats()
        expiry_window = self.db.get_default_expiry_days()
        self.card_expiring.lbl_title.setText(f"تشغيلات قريبة الانتهاء ({expiry_window} يوم)")
        expiring = self.batch_repo.get_expiring_batches(expiry_window)
        expired = self.batch_repo.get_expired_batches()

        # Ten cards, each fed from the same source the app already uses
        self.card_sales.set_value(format_currency(fin["total_sales"], True))
        self.card_profit.set_value(format_currency(fin["gross_profit"], True))
        self.card_cust_debt.set_value(format_currency(fin["total_customer_debt"], True))
        self.card_inv_cost.set_value(format_currency(fin["inventory_valuation_cost"], True))
        self.card_products_count.set_value(f"{format_number(stats['total_products'])} صنف")
        self.card_low_stock.set_value(f"{format_number(stats['low_stock_count'])} صنف")
        self.card_out_of_stock.set_value(f"{format_number(stats['out_of_stock_count'])} صنف")
        self.card_expiring.set_value(f"{len(expiring)} قريب ({len(expired)} منتهي)")
        self.card_customers_count.set_value(format_number(stats["customers_count"]))
        self.card_suppliers_count.set_value(format_number(stats["suppliers_count"]))

        # Populate recent sales (more rows now that the table owns the whole area)
        recent_sales = self.sales_repo.get_sales(limit=50)
        self.tbl_recent_sales.setRowCount(len(recent_sales))
        for idx, s in enumerate(recent_sales):
            it0 = QTableWidgetItem(s["invoice_number"])
            it0.setData(Qt.UserRole, s["id"])
            self.tbl_recent_sales.setItem(idx, 0, it0)
            self.tbl_recent_sales.setItem(idx, 1, QTableWidgetItem(fmt_date(s.get("date"), "")))
            self.tbl_recent_sales.setItem(
                idx, 2, QTableWidgetItem(s.get("display_customer_name") or "عميل نقدي")
            )
            self.tbl_recent_sales.setItem(
                idx, 3, QTableWidgetItem(format_number(s.get("item_count") or 0))
            )

            status_item = QTableWidgetItem(self._invoice_status_text(s))
            status_item.setForeground(QBrush(QColor(self._invoice_status_color(s))))
            status_item.setFont(QFont("Segoe UI", 8.5, QFont.Bold))
            self.tbl_recent_sales.setItem(idx, 4, status_item)

            self.tbl_recent_sales.setItem(idx, 5, QTableWidgetItem(f"{float(s['total']):,.2f}"))
            self.tbl_recent_sales.setItem(idx, 6, QTableWidgetItem(f"{float(s['paid_amount']):,.2f}"))

            remaining = float(s.get("display_remaining_amount", 0.0) or 0.0)
            if remaining < -0.005:
                remaining_item = QTableWidgetItem(f"رصيد {abs(remaining):,.2f}")
            else:
                remaining_item = QTableWidgetItem(f"{max(0.0, remaining):,.2f}")
            self.tbl_recent_sales.setItem(idx, 7, remaining_item)

            self.tbl_recent_sales.setItem(idx, 8, QTableWidgetItem(str(s.get("payment_type") or "نقدي")))
            self.tbl_recent_sales.setItem(
                idx, 9, QTableWidgetItem(str(s.get("sales_rep") or "مدير النظام"))
            )

    @staticmethod
    def _invoice_status_text(sale: dict) -> str:
        """مدفوعة / مدفوعة جزئياً / آجلة / مرتجعة, derived from the saved amounts."""
        returned = float(sale.get("returned_total") or 0.0)
        total = float(sale.get("display_total", sale.get("total") or 0.0) or 0.0)
        paid = float(sale.get("paid_amount") or 0.0)
        remaining = float(sale.get("display_remaining_amount", total - paid) or 0.0)
        if returned > 0.001 and total <= 0.001:
            return "مرتجعة"
        if returned > 0.001:
            return "مرتجعة جزئياً"
        if remaining <= 0.005:
            return "مدفوعة"
        if paid <= 0.005:
            return "آجلة"
        return "مدفوعة جزئياً"

    @classmethod
    def _invoice_status_color(cls, sale: dict) -> str:
        text = cls._invoice_status_text(sale)
        if text.startswith("مرتجعة"):
            return "#B45309"
        if text == "مدفوعة":
            return "#15803D"
        if text == "آجلة":
            return "#DC2626"
        return "#0284C7"

