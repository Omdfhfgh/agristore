"""
Dashboard View (لوحة التحكم)
Displays key agricultural store metrics, expiring batches alerts,
low stock summary, and recent sales invoices using the same classic visual design.
"""
from __future__ import annotations
from PySide2.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QGridLayout
)
from PySide2.QtCore import Qt, Signal
from PySide2.QtGui import QFont, QColor, QBrush
from services.report_service import ReportService
from database.repositories.batch_repo import BatchRepository
from database.repositories.product_repo import ProductRepository
from database.repositories.sales_repo import SalesRepository
from utils.icon_loader import get_pixmap, format_currency, format_number
from utils.table_utils import configure_table_columns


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
        self.lbl_title.setStyleSheet("color: #475569; font-size: 8.5pt; font-weight: bold;")
        self.lbl_value = QLabel(value)
        self.lbl_value.setStyleSheet(f"color: {accent_color}; font-size: 12pt; font-weight: bold;")
        text_col.addWidget(self.lbl_title)
        text_col.addWidget(self.lbl_value)

        lbl_icon = QLabel()
        lbl_icon.setPixmap(get_pixmap(icon_name, 30))

        layout.addLayout(text_col, 1)
        layout.addWidget(lbl_icon, 0, Qt.AlignLeft | Qt.AlignVCenter)

    def set_value(self, val: str):
        self.lbl_value.setText(val)


class DashboardView(QWidget):
    navigate_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.report_srv = ReportService()
        self.batch_repo = BatchRepository()
        self.prod_repo = ProductRepository()
        self.sales_repo = SalesRepository()

        self.setLayoutDirection(Qt.RightToLeft)
        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(8, 8, 8, 6)
        main_layout.setSpacing(8)

        # Top Quick Action Banner
        top_banner = QFrame(self)
        top_banner.setStyleSheet("""
            QFrame {
                background-color: #ffffff;
                border: 1px solid #D9E3EF;
                border-radius: 5px;
            }
        """)
        b_layout = QHBoxLayout(top_banner)
        b_layout.setContentsMargins(10, 6, 10, 6)

        lbl_welcome = QLabel("لوحة التحكم الرئيسية - متابعة المخزون والصلاحيات والمبيعات")
        lbl_welcome.setStyleSheet("font-size: 10pt; font-weight: bold; color: #1685E5; border: none;")
        b_layout.addWidget(lbl_welcome)
        b_layout.addStretch(1)

        for label, target, color in [
            ("إنشاء فاتورة مبيعات (POS)", "sales", "#20B96B"),
            ("إدارة المنتجات", "products", "#1685E5"),
            ("إضافة منتج للمخزن", "purchases", "#1565c0"),
            ("التقارير المالية", "reports", "#8B5CF6"),
        ]:
            btn = QPushButton(label)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(28)
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {color};
                    color: #ffffff;
                    font-weight: bold;
                    font-size: 8.5pt;
                    border: none;
                    border-radius: 4px;
                    padding: 0 10px;
                }}
            """)
            btn.clicked.connect(lambda checked=False, t=target: self.navigate_requested.emit(t))
            b_layout.addWidget(btn)

        main_layout.addWidget(top_banner)

        # Row of 6 Financial & Inventory Metric Cards
        grid = QGridLayout()
        grid.setSpacing(8)

        self.card_sales = StatMetricCard("إجمالي المبيعات", "0.00 جنيه", "sales", "#20B96B", "#f0fdf4")
        self.card_profit = StatMetricCard("إجمالي الربح التجاري", "0.00 جنيه", "reports", "#1685E5", "#f0f9ff")
        self.card_inv_cost = StatMetricCard("قيمة المخزون (بسعر الشراء)", "0.00 جنيه", "inventory", "#d97706", "#fffbeb")
        self.card_cust_debt = StatMetricCard("مديونيات العملاء (الآجل)", "0.00 جنيه", "customers", "#E94B5A", "#fff1f2")
        self.card_low_stock = StatMetricCard("أصناف قريبة من النفاذ / نافذة", "0 صنف", "low_stock", "#ea580c", "#fff7ed")
        self.card_expiring = StatMetricCard("تشغيلات قريبة الانتهاء (60 يوم)", "0 تشغيلة", "inventory", "#7c3aed", "#f5f3ff")

        grid.addWidget(self.card_sales, 0, 0)
        grid.addWidget(self.card_profit, 0, 1)
        grid.addWidget(self.card_inv_cost, 0, 2)
        grid.addWidget(self.card_cust_debt, 1, 0)
        grid.addWidget(self.card_low_stock, 1, 1)
        grid.addWidget(self.card_expiring, 1, 2)
        main_layout.addLayout(grid)

        # Two Side-by-Side Tables: Left = Low Stock & Expiry Alerts, Right = Recent Sales
        tables_row = QHBoxLayout()
        tables_row.setSpacing(8)

        # Table 1: Low stock products
        low_frame = QFrame(self)
        low_frame.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }")
        low_lay = QVBoxLayout(low_frame)
        low_lay.setContentsMargins(6, 6, 6, 6)
        lbl_t1 = QLabel("⚠️ تنبيهات نواقص المخزون (الأصناف الحرجة)")
        lbl_t1.setStyleSheet("color: #b45309; font-weight: bold; font-size: 9pt; border: none;")
        low_lay.addWidget(lbl_t1)

        self.tbl_low_stock = QTableWidget(self)
        configure_table_columns(self.tbl_low_stock, [
            ("الكود", "interactive", 75, 80),
            ("اسم الصنف", "stretch", 150, 170),
            ("التصنيف", "interactive", 100, 105),
            ("المتاح", "interactive", 75, 80),
            ("الحد الأدنى", "interactive", 80, 85),
        ], default_row_height=24)
        self.tbl_low_stock.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_low_stock.setSelectionBehavior(QAbstractItemView.SelectRows)
        low_lay.addWidget(self.tbl_low_stock)

        # Table 2: Recent Sales Invoices
        sales_frame = QFrame(self)
        sales_frame.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }")
        sales_lay = QVBoxLayout(sales_frame)
        sales_lay.setContentsMargins(6, 6, 6, 6)
        lbl_t2 = QLabel("🧾 أحدث فواتير المبيعات")
        lbl_t2.setStyleSheet("color: #1685E5; font-weight: bold; font-size: 9pt; border: none;")
        sales_lay.addWidget(lbl_t2)

        self.tbl_recent_sales = QTableWidget(self)
        configure_table_columns(self.tbl_recent_sales, [
            ("رقم الفاتورة", "interactive", 105, 110),
            ("التاريخ", "interactive", 90, 95),
            ("العميل", "stretch", 140, 160),
            ("الإجمالي", "interactive", 90, 95),
            ("المدفوع", "interactive", 90, 95),
        ], default_row_height=24)
        self.tbl_recent_sales.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_recent_sales.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_recent_sales.doubleClicked.connect(self._on_recent_sale_double_clicked)
        sales_lay.addWidget(self.tbl_recent_sales)

        tables_row.addWidget(low_frame, 1)
        tables_row.addWidget(sales_frame, 1)
        main_layout.addLayout(tables_row, 1)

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
        dlg.exec_()

    def refresh_data(self):
        fin = self.report_srv.get_financial_summary()
        stats = self.prod_repo.get_summary_stats()
        expiring = self.batch_repo.get_expiring_batches(60)
        expired = self.batch_repo.get_expired_batches()

        self.card_sales.set_value(format_currency(fin["total_sales"], True))
        self.card_profit.set_value(format_currency(fin["gross_profit"], True))
        self.card_inv_cost.set_value(format_currency(fin["inventory_valuation_cost"], True))
        self.card_cust_debt.set_value(format_currency(fin["total_customer_debt"], True))

        low_total = stats["low_stock_count"] + stats["out_of_stock_count"]
        self.card_low_stock.set_value(f"{low_total} صنف ({stats['out_of_stock_count']} نافذ)")
        self.card_expiring.set_value(f"{len(expiring)} قريب ({len(expired)} منتهي)")

        # Populate low stock table
        all_prods = self.prod_repo.get_products(limit=200)
        low_prods = [p for p in all_prods if float(p.get("available_quantity", 0)) <= float(p.get("min_stock", 0))]
        self.tbl_low_stock.setRowCount(len(low_prods))
        for idx, p in enumerate(low_prods):
            self.tbl_low_stock.setItem(idx, 0, QTableWidgetItem(p["code"]))
            self.tbl_low_stock.setItem(idx, 1, QTableWidgetItem(p["name"]))
            self.tbl_low_stock.setItem(idx, 2, QTableWidgetItem(p.get("category_name") or ""))
            qty_item = QTableWidgetItem(format_number(p["available_quantity"]))
            qty_item.setForeground(QBrush(QColor("#dc2626")))
            qty_item.setFont(QFont("Segoe UI", 8.5, QFont.Bold))
            self.tbl_low_stock.setItem(idx, 3, qty_item)
            self.tbl_low_stock.setItem(idx, 4, QTableWidgetItem(format_number(p["min_stock"])))

        # Populate recent sales
        recent_sales = self.sales_repo.get_sales(limit=20)
        self.tbl_recent_sales.setRowCount(len(recent_sales))
        for idx, s in enumerate(recent_sales):
            it0 = QTableWidgetItem(s["invoice_number"])
            it0.setData(Qt.UserRole, s["id"])
            self.tbl_recent_sales.setItem(idx, 0, it0)
            self.tbl_recent_sales.setItem(idx, 1, QTableWidgetItem(s["date"]))
            self.tbl_recent_sales.setItem(idx, 2, QTableWidgetItem(s.get("display_customer_name") or "عميل نقدي"))
            self.tbl_recent_sales.setItem(idx, 3, QTableWidgetItem(f"{float(s['total']):.2f}"))
            self.tbl_recent_sales.setItem(idx, 4, QTableWidgetItem(f"{float(s['paid_amount']):.2f}"))
