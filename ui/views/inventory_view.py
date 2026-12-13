"""
Inventory Batches, Expiration Alerts, Low-Stock, and Movements Views
Supports batch-level tracking, configurable expiration warnings (30/60/90 days),
disposal of expired agricultural chemicals, and full movement history.
"""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QPushButton,
    QComboBox, QDoubleSpinBox, QLineEdit, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QMessageBox
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QColor, QBrush
from database.repositories.batch_repo import BatchRepository
from database.repositories.product_repo import ProductRepository
from database.repositories.movement_repo import MovementRepository, MOVEMENT_TYPE_LABELS
from database.db_manager import DatabaseManager
from utils.arabic_search import matches_arabic_query, sort_products_alphabetically
from utils.icon_loader import format_number
from utils.table_utils import configure_table_columns, apply_readable_table_style
from utils.date_format import fmt_date, fmt_datetime


class InventoryBatchesView(QWidget):
    """Tracks all active batches, expiration dates, near-expiry warnings, and expired stock."""
    data_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.batch_repo = BatchRepository()
        self.mov_repo = MovementRepository()
        self.db = DatabaseManager.get_instance()

        self.setLayoutDirection(Qt.RightToLeft)
        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # Filter & Alert Configuration Bar
        top_bar = QFrame(self)
        top_bar.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }")
        t_lay = QHBoxLayout(top_bar)
        t_lay.setContentsMargins(8, 6, 8, 6)

        lbl_title = QLabel("📦 إدارة التشغيلات (Batches) وتواريخ الصلاحية")
        lbl_title.setStyleSheet("color: #1685E5; font-weight: bold; font-size: 9.5pt; border: none;")
        t_lay.addWidget(lbl_title)
        t_lay.addStretch(1)

        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("🔍 بحث باسم الصنف أو التشغيلة...")
        self.inp_search.setClearButtonEnabled(True)
        self.inp_search.setMinimumWidth(180)
        self.inp_search.textChanged.connect(self.refresh_data)
        t_lay.addWidget(self.inp_search)

        t_lay.addWidget(QLabel("فلترة الصلاحية:"))
        self.cmb_filter = QComboBox()
        self.cmb_filter.addItems([
            "كل التشغيلات المتاحة بالمخزن",
            "تشغيلات قريبة الانتهاء (خلال 30 يوم)",
            "تشغيلات قريبة الانتهاء (خلال 60 يوم)",
            "تشغيلات قريبة الانتهاء (خلال 90 يوم)",
            "تشغيلات منتهية الصلاحية (محظور بيعها)"
        ])
        self.cmb_filter.currentIndexChanged.connect(self.refresh_data)
        t_lay.addWidget(self.cmb_filter)

        btn_dispose = QPushButton("⚠️ إعدام / استبعاد التشغيلة المنتهية المحددة")
        btn_dispose.setCursor(Qt.PointingHandCursor)
        btn_dispose.setStyleSheet("background-color: #E94B5A; color: #ffffff; font-weight: bold; padding: 5px 12px; border-radius: 4px; border: none;")
        btn_dispose.clicked.connect(self.dispose_selected_batch)
        t_lay.addWidget(btn_dispose)

        layout.addWidget(top_bar)

        # Batches Table
        self.table = QTableWidget(self)
        configure_table_columns(self.table, [
            ("م", "interactive", 40, 45),
            ("كود الصنف", "interactive", 90, 95),
            ("اسم المنتج", "stretch", 180, 200),
            ("التصنيف", "interactive", 110, 115),
            ("رقم التشغيلة (Lot)", "interactive", 130, 140),
            ("تاريخ الانتهاء", "interactive", 100, 105),
            ("الأيام المتبقية", "interactive", 95, 100),
            ("الكمية المتبقية", "interactive", 100, 105),
            ("حالة الصلاحية", "interactive", 110, 120),
        ], default_row_height=24)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        layout.addWidget(self.table, 1)

    def refresh_data(self):
        idx = self.cmb_filter.currentIndex()
        rows = []
        if idx == 0:
            # All available batches sorted FEFO
            with self.db.connection() as conn:
                c = conn.cursor()
                c.execute("""
                    SELECT b.id, b.batch_number, b.expiry_date, b.quantity_remaining, b.purchase_cost,
                           p.id AS product_id, p.name AS product_name, p.code AS product_code,
                           cat.name AS category_name,
                           CAST(julianday(b.expiry_date) - julianday(date('now')) AS INTEGER) AS days_left
                    FROM batches b
                    JOIN products p ON b.product_id = p.id
                    LEFT JOIN categories cat ON p.category_id = cat.id
                    WHERE b.quantity_remaining > 0
                    ORDER BY
                        CASE WHEN b.expiry_date IS NULL OR TRIM(b.expiry_date) = '' THEN 1 ELSE 0 END ASC,
                        date(b.expiry_date) ASC,
                        b.id ASC
                """)
                rows = [dict(r) for r in c.fetchall()]
        elif idx == 1:
            rows = self.batch_repo.get_expiring_batches(30)
        elif idx == 2:
            rows = self.batch_repo.get_expiring_batches(60)
        elif idx == 3:
            rows = self.batch_repo.get_expiring_batches(90)
        else:
            rows = self.batch_repo.get_expired_batches()

        search_q = self.inp_search.text().strip() if hasattr(self, "inp_search") else ""
        if search_q:
            rows = [
                r for r in rows
                if matches_arabic_query(
                    search_q, r.get("product_name"), r.get("product_code"), r.get("batch_number"), r.get("category_name")
                )
            ]

        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            it0 = QTableWidgetItem(str(i + 1))
            it0.setData(Qt.UserRole, r)
            self.table.setItem(i, 0, it0)
            self.table.setItem(i, 1, QTableWidgetItem(r.get("product_code", "")))
            self.table.setItem(i, 2, QTableWidgetItem(r.get("product_name", "")))
            self.table.setItem(i, 3, QTableWidgetItem(r.get("category_name") or "-"))
            self.table.setItem(i, 4, QTableWidgetItem(r.get("batch_number", "")))
            self.table.setItem(i, 5, QTableWidgetItem(fmt_date(r.get("expiry_date"))))

            days_left = r.get("days_left")
            if days_left is None and "days_expired" in r:
                days_left = -int(r["days_expired"])

            days_str = f"{days_left} يوم" if days_left is not None else "-"
            self.table.setItem(i, 6, QTableWidgetItem(days_str))
            self.table.setItem(i, 7, QTableWidgetItem(format_number(r.get("quantity_remaining", 0))))

            status_item = QTableWidgetItem()
            if days_left is not None and days_left < 0:
                status_item.setText("منتهي الصلاحية")
                status_item.setBackground(QBrush(QColor("#fe898b")))
                status_item.setForeground(QBrush(QColor("#7a0c14")))
            elif days_left is not None and days_left <= 60:
                status_item.setText("قريب الانتهاء")
                status_item.setBackground(QBrush(QColor("#f8e08e")))
                status_item.setForeground(QBrush(QColor("#785400")))
            else:
                status_item.setText("صالح للاستخدام")
                status_item.setBackground(QBrush(QColor("#c6f6d5")))
                status_item.setForeground(QBrush(QColor("#146c32")))
            status_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(i, 8, status_item)

    def dispose_selected_batch(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "تنبيه", "يرجى تحديد تشغيلة من الجدول أولاً.")
            return
        b_data = self.table.item(row, 0).data(Qt.UserRole)
        qty = float(b_data.get("quantity_remaining", 0))
        if qty <= 0:
            return
        ans = QMessageBox.question(
            self, "تأكيد استبعاد تشغيلة",
            f"هل تريد سحب واستبعاد الكمية المتبقية ({qty}) من التشغيلة {b_data['batch_number']} للصنف «{b_data['product_name']}» وتسجيلها كحركة إعدام/تالف؟",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if ans == QMessageBox.Yes:
            self.mov_repo.record_manual_movement(
                b_data["product_id"], b_data["id"], "EXPIRED_DISPOSAL", -qty,
                f"استبعاد وإعدام تشغيلة منتهية/تالفة رقم {b_data['batch_number']}"
            )
            self.refresh_data()
            self.data_changed.emit()


class LowStockView(QWidget):
    """Dedicated screen for Low-Stock and Out-of-Stock products."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.prod_repo = ProductRepository()
        self.setLayoutDirection(Qt.RightToLeft)
        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        hdr_frame = QFrame(self)
        hdr_frame.setStyleSheet("QFrame { background-color: #fff7ed; border: 1px solid #fdba74; border-radius: 4px; }")
        h_lay = QHBoxLayout(hdr_frame)
        h_lay.setContentsMargins(10, 6, 10, 6)
        lbl = QLabel("⚠️ كشف نواقص المخزون والأصناف التي وصلت للحد الأدنى للطلب")
        lbl.setStyleSheet("color: #c2410c; font-weight: bold; font-size: 9.5pt; border: none;")
        h_lay.addWidget(lbl)
        h_lay.addStretch(1)
        layout.addWidget(hdr_frame)

        self.table = QTableWidget(self)
        configure_table_columns(self.table, [
            ("م", "interactive", 40, 45),
            ("كود الصنف", "interactive", 90, 95),
            ("اسم المنتج", "stretch", 180, 200),
            ("التصنيف", "interactive", 110, 115),
            ("الشركة المنتجة", "interactive", 120, 130),
            ("الرصيد المتاح", "interactive", 100, 105),
            ("الحد الأدنى", "interactive", 95, 100),
            ("الحالة", "interactive", 100, 110),
        ], default_row_height=24)
        apply_readable_table_style(self.table)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        layout.addWidget(self.table, 1)

    def refresh_data(self):
        prods = self.prod_repo.get_products(limit=500)
        low_list = [p for p in prods if float(p.get("available_quantity", 0)) <= float(p.get("min_stock", 0))]
        self.table.setRowCount(len(low_list))
        for idx, p in enumerate(low_list):
            qty = float(p.get("available_quantity", 0))
            min_s = float(p.get("min_stock", 0))
            self.table.setItem(idx, 0, QTableWidgetItem(str(idx + 1)))
            self.table.setItem(idx, 1, QTableWidgetItem(p["code"]))
            self.table.setItem(idx, 2, QTableWidgetItem(p["name"]))
            self.table.setItem(idx, 3, QTableWidgetItem(p.get("category_name") or "-"))
            self.table.setItem(idx, 4, QTableWidgetItem(p.get("brand_name") or "-"))
            q_item = QTableWidgetItem(format_number(qty))
            q_item.setForeground(QBrush(QColor("#dc2626")))
            q_item.setFont(QFont("Segoe UI", 10.5, QFont.Bold))
            self.table.setItem(idx, 5, q_item)
            self.table.setItem(idx, 6, QTableWidgetItem(format_number(min_s)))
            st_item = QTableWidgetItem("نفذ المخزون" if qty <= 0 else "قريب من النفاذ")
            st_item.setBackground(QBrush(QColor("#fe898b" if qty <= 0 else "#f8e08e")))
            st_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(idx, 7, st_item)


class MovementsView(QWidget):
    """Full read-only audit log ledger of all stock movements."""
    data_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mov_repo = MovementRepository()
        self.prod_repo = ProductRepository()
        self.batch_repo = BatchRepository()
        self.setLayoutDirection(Qt.RightToLeft)
        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # Read-only Header and Filter Bar (editing strip removed)
        header_frame = QFrame(self)
        header_frame.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }")
        h_lay = QHBoxLayout(header_frame)
        h_lay.setContentsMargins(10, 6, 10, 6)
        h_lay.setSpacing(8)

        lbl_title = QLabel("📋 سجل حركات المخزون (دفتر الأستاذ المخزني - قراءة فقط)")
        lbl_title.setStyleSheet("color: #1685E5; font-weight: bold; font-size: 10pt; border: none;")
        h_lay.addWidget(lbl_title)
        h_lay.addStretch(1)

        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("🔍 بحث في الحركات بالمنتج أو التشغيلة أو البيان...")
        self.inp_search.setClearButtonEnabled(True)
        self.inp_search.setMinimumWidth(220)
        self.inp_search.textChanged.connect(self.refresh_data)
        h_lay.addWidget(self.inp_search)

        self.cmb_filter_type = QComboBox()
        self.cmb_filter_type.addItem("جميع الحركات", "")
        self.cmb_filter_type.addItem("توريد مشتريات (+)", "PURCHASE")
        self.cmb_filter_type.addItem("صرف مبيعات (-)", "SALE")
        self.cmb_filter_type.addItem("مرتجع مبيعات (+)", "SALE_RETURN")
        self.cmb_filter_type.addItem("مرتجع مشتريات (-)", "PURCHASE_RETURN")
        self.cmb_filter_type.addItem("تسويات وإعدامات", "ADJUSTMENT")
        self.cmb_filter_type.currentIndexChanged.connect(self.refresh_data)
        h_lay.addWidget(self.cmb_filter_type)

        btn_refresh = QPushButton("🔄 تحديث")
        btn_refresh.setCursor(Qt.PointingHandCursor)
        btn_refresh.setStyleSheet("background-color: #1685E5; color: #ffffff; font-weight: bold; padding: 5px 14px; border-radius: 4px; border: none;")
        btn_refresh.clicked.connect(self.refresh_data)
        h_lay.addWidget(btn_refresh)

        layout.addWidget(header_frame)

        # Movements Table (Read-Only)
        self.table = QTableWidget(self)
        configure_table_columns(self.table, [
            ("رقم الحركة", "interactive", 85, 90),
            ("التاريخ والوقت", "interactive", 130, 140),
            ("اسم المنتج", "stretch", 180, 220),
            ("رقم التشغيلة", "interactive", 115, 125),
            ("نوع الحركة", "interactive", 135, 145),
            ("الكمية", "interactive", 80, 90),
            ("تكلفة الوحدة", "interactive", 95, 105),
            ("البيان / المرجع", "stretch", 170, 220),
        ], default_row_height=25)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        layout.addWidget(self.table, 1)

    def refresh_data(self):
        filter_type = self.cmb_filter_type.currentData() if hasattr(self, "cmb_filter_type") else ""
        movements = self.mov_repo.get_movements(movement_type=filter_type if filter_type else None, limit=300)

        search_q = self.inp_search.text().strip() if hasattr(self, "inp_search") else ""
        if search_q:
            movements = [
                m for m in movements
                if matches_arabic_query(
                    search_q, m.get("product_name"), m.get("product_code"),
                    m.get("batch_number"), m.get("notes"), m.get("movement_type")
                )
            ]

        self.table.setRowCount(len(movements))
        for idx, m in enumerate(movements):
            it_id = QTableWidgetItem(str(m["id"]))
            it_id.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(idx, 0, it_id)

            it_date = QTableWidgetItem(fmt_datetime(m.get("created_at"), ""))
            it_date.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(idx, 1, it_date)

            prod_name = m.get("product_name", "")
            it_name = QTableWidgetItem(prod_name)
            it_name.setToolTip(prod_name)
            self.table.setItem(idx, 2, it_name)

            it_batch = QTableWidgetItem(m.get("batch_number") or "-")
            it_batch.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(idx, 3, it_batch)

            m_type = m.get("movement_type", "")
            type_item = QTableWidgetItem(MOVEMENT_TYPE_LABELS.get(m_type, m_type))
            type_item.setTextAlignment(Qt.AlignCenter)
            if m_type in ("SALE_RETURN", "PURCHASE"):
                type_item.setForeground(QBrush(QColor("#0284c7")))
                type_item.setFont(QFont("Segoe UI", 8.5, QFont.Bold))
            elif m_type == "SALE_RETURN_DAMAGED":
                type_item.setForeground(QBrush(QColor("#b45309")))
                type_item.setFont(QFont("Segoe UI", 8.5, QFont.Bold))
            elif m_type == "PURCHASE_RETURN":
                type_item.setForeground(QBrush(QColor("#7c3aed")))
                type_item.setFont(QFont("Segoe UI", 8.5, QFont.Bold))
            self.table.setItem(idx, 4, type_item)

            q_val = float(m.get("quantity", 0))
            q_item = QTableWidgetItem(f"{q_val:+g}")
            q_item.setTextAlignment(Qt.AlignCenter)
            if q_val > 0:
                q_item.setForeground(QBrush(QColor("#15803d")))
            elif q_val < 0:
                q_item.setForeground(QBrush(QColor("#dc2626")))
            else:
                q_item.setForeground(QBrush(QColor("#b45309")))
            q_item.setFont(QFont("Segoe UI", 8.5, QFont.Bold))
            self.table.setItem(idx, 5, q_item)

            it_cost = QTableWidgetItem(f"{float(m.get('unit_cost', 0)):.2f}")
            it_cost.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(idx, 6, it_cost)

            notes_str = m.get("notes") or ""
            it_notes = QTableWidgetItem(notes_str)
            it_notes.setToolTip(notes_str)
            self.table.setItem(idx, 7, it_notes)

    def record_adjustment(self, prod_id=None, batch_id=None, m_type="ADJUSTMENT", qty=0.0, reason=""):
        """Programmatic helper preserved for testing and automated workflows."""
        if not prod_id:
            return
        if not batch_id:
            batches = self.batch_repo.get_batches_for_product(prod_id, only_available=False)
            batch_id = batches[0]["id"] if batches else None
        try:
            self.mov_repo.record_manual_movement(prod_id, batch_id, m_type, qty, reason)
            self.refresh_data()
            self.data_changed.emit()
        except Exception:
            pass


