"""
Stocktaking View (جرد المخزون)
=============================
Two tabs:

    جرد جديد    snapshot every active product with its system quantity, type the counted
                quantity, see the difference and its value update live, then save. Saving
                stores the session and posts one stock adjustment per differing item.
    سجل الجرد   every saved session, with the ability to open one read-only, print it or
                export it.

Printing and Excel export both work from the same column list, in a blank version for
counting on paper and a filled version after saving.
"""
from datetime import date

from PySide6.QtCore import QDate, QMarginsF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPageLayout,
    QPageSize,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextFrameFormat,
    QTextLength,
    QTextOption,
    QTextTableFormat,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from database.repositories.stocktake_repo import StocktakeRepository
from utils.icon_loader import format_currency, format_number, format_cell_money, format_cell_qty
from utils.table_utils import configure_table_columns
from utils.date_format import fmt_date

try:
    from PySide6.QtPrintSupport import QPrinter, QPrintDialog
    PRINTER_AVAILABLE = True
except Exception:  # pragma: no cover
    QPrinter = None
    QPrintDialog = None
    PRINTER_AVAILABLE = False


def _ltr(text: str) -> str:
    """Wraps a number so Arabic bidi keeps a leading minus in front of it."""
    return f"\u200e{text}\u200e"


class StocktakeView(QWidget):
    data_changed = Signal()

    COLUMNS = [
        ("كود الصنف", "interactive", 92, 96),
        ("اسم الصنف", "stretch", 190, 240),
        ("الوحدة", "interactive", 66, 70),
        ("الكمية بالنظام", "interactive", 104, 110),
        ("الكمية الفعلية", "interactive", 104, 110),
        ("الفرق", "interactive", 84, 90),
        ("القيمة (جنيه)", "interactive", 104, 110),
        ("ملاحظات", "stretch", 120, 170),
    ]

    HISTORY_COLUMNS = [
        ("التاريخ", "interactive", 92, 96),
        ("رقم الجرد", "interactive", 96, 100),
        ("عدد الأصناف", "interactive", 90, 96),
        ("أصناف فيها فرق", "interactive", 104, 110),
        ("إجمالي الزيادة", "interactive", 110, 116),
        ("إجمالي العجز", "interactive", 110, 116),
        ("صافي القيمة", "interactive", 110, 116),
        ("الموظف", "stretch", 100, 140),
    ]

    COUNTED_COLUMN = 4
    NOTES_COLUMN = 7

    def __init__(self, parent=None):
        super().__init__(parent)
        self.repo = StocktakeRepository()
        self._snapshot = []
        self._updating = False
        self._session_meta = None
        self.setLayoutDirection(Qt.RightToLeft)
        self._build_ui()
        self.refresh_data()

    # ------------------------------------------------------------------ #
    # UI
    # ------------------------------------------------------------------ #
    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(8)

        self.tabs = QTabWidget(self)
        self.tabs.setLayoutDirection(Qt.RightToLeft)
        self.tabs.addTab(self._build_count_tab(), "جرد جديد")
        self.tabs.addTab(self._build_history_tab(), "سجل الجرد")
        layout.addWidget(self.tabs, 1)

    # -- tab 1: a count in progress ------------------------------------- #
    def _build_count_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 6, 4, 4)
        layout.setSpacing(8)

        bar = QFrame(page)
        bar.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }")
        b_lay = QHBoxLayout(bar)
        b_lay.setContentsMargins(10, 6, 10, 6)
        b_lay.setSpacing(8)

        self.lbl_title = QLabel("جرد المخزون")
        self.lbl_title.setStyleSheet("color: #1685E5; font-weight: bold; font-size: 9.5pt; border: none;")
        b_lay.addWidget(self.lbl_title)
        b_lay.addStretch(1)

        self.btn_start = QPushButton("بدء جرد جديد")
        self.btn_start.setCursor(Qt.PointingHandCursor)
        self.btn_start.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-weight: bold; padding: 5px 12px;"
            " border-radius: 4px; border: none;"
        )
        self.btn_start.clicked.connect(self.start_new_count)
        b_lay.addWidget(self.btn_start)

        self.btn_print_sheet = QPushButton("طباعة ورقة الجرد")
        self.btn_print_sheet.setCursor(Qt.PointingHandCursor)
        self.btn_print_sheet.setStyleSheet(
            "background-color: #7c3aed; color: #ffffff; font-weight: bold; padding: 5px 12px;"
            " border-radius: 4px; border: none;"
        )
        self.btn_print_sheet.clicked.connect(lambda: self.print_sheet(filled=False))
        b_lay.addWidget(self.btn_print_sheet)

        self.btn_export_sheet = QPushButton("تصدير إكسل")
        self.btn_export_sheet.setCursor(Qt.PointingHandCursor)
        self.btn_export_sheet.setStyleSheet(
            "background-color: #0f766e; color: #ffffff; font-weight: bold; padding: 5px 12px;"
            " border-radius: 4px; border: none;"
        )
        self.btn_export_sheet.clicked.connect(lambda: self.export_sheet(filled=False))
        b_lay.addWidget(self.btn_export_sheet)

        self.btn_save = QPushButton("حفظ الجرد")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setStyleSheet(
            "background-color: #16a34a; color: #ffffff; font-weight: bold; padding: 5px 14px;"
            " border-radius: 4px; border: none;"
        )
        self.btn_save.clicked.connect(self.save_count)
        b_lay.addWidget(self.btn_save)

        layout.addWidget(bar)

        # Summary strip
        summary = QFrame(page)
        summary.setStyleSheet("QFrame { background-color: #F8FAFC; border: 1px solid #D9E3EF; border-radius: 4px; }")
        s_lay = QHBoxLayout(summary)
        s_lay.setContentsMargins(10, 6, 10, 6)
        s_lay.setSpacing(14)
        self.lbl_items = self._summary_label(s_lay, "عدد الأصناف", "#0f172a")
        self.lbl_diff_items = self._summary_label(s_lay, "أصناف فيها فرق", "#b45309")
        self.lbl_surplus = self._summary_label(s_lay, "إجمالي فرق الزيادة", "#15803d")
        self.lbl_shortage = self._summary_label(s_lay, "إجمالي فرق العجز", "#DC2626")
        self.lbl_net = self._summary_label(s_lay, "صافي القيمة", "#1685E5")
        s_lay.addStretch(1)
        layout.addWidget(summary)

        self.table = QTableWidget(page)
        configure_table_columns(self.table, self.COLUMNS, default_row_height=26)
        self.table.setEditTriggers(
            QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked | QAbstractItemView.EditKeyPressed
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.table.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.table, 1)

        self.lbl_hint = QLabel(
            "اكتب الكمية الفعلية في عمود «الكمية الفعلية». الخلية الفارغة تعني أن الصنف لم يُعد، "
            "ويبقى على كمية النظام دون تعديل."
        )
        self.lbl_hint.setStyleSheet("color: #64748B; font-size: 8.5pt;")
        layout.addWidget(self.lbl_hint)
        return page

    def _summary_label(self, parent_layout, title, color):
        box = QVBoxLayout()
        box.setSpacing(0)
        t = QLabel(title)
        t.setStyleSheet("color: #475569; font-size: 8pt; font-weight: bold; border: none;")
        v = QLabel("0")
        v.setStyleSheet(f"color: {color}; font-size: 10.5pt; font-weight: bold; border: none;")
        box.addWidget(t)
        box.addWidget(v)
        parent_layout.addLayout(box)
        return v

    # -- tab 2: saved sessions ------------------------------------------ #
    def _build_history_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 6, 4, 4)
        layout.setSpacing(8)

        bar = QFrame(page)
        bar.setStyleSheet("QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }")
        b_lay = QHBoxLayout(bar)
        b_lay.setContentsMargins(10, 6, 10, 6)
        b_lay.setSpacing(8)
        lbl = QLabel("سجل عمليات الجرد المحفوظة")
        lbl.setStyleSheet("color: #1685E5; font-weight: bold; font-size: 9.5pt; border: none;")
        b_lay.addWidget(lbl)
        b_lay.addStretch(1)

        btn_open = QPushButton("فتح للعرض")
        btn_open.setCursor(Qt.PointingHandCursor)
        btn_open.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-weight: bold; padding: 5px 12px;"
            " border-radius: 4px; border: none;"
        )
        btn_open.clicked.connect(self.open_selected_session)
        b_lay.addWidget(btn_open)

        btn_print = QPushButton("طباعة")
        btn_print.setCursor(Qt.PointingHandCursor)
        btn_print.setStyleSheet(
            "background-color: #7c3aed; color: #ffffff; font-weight: bold; padding: 5px 12px;"
            " border-radius: 4px; border: none;"
        )
        btn_print.clicked.connect(self.print_selected_session)
        b_lay.addWidget(btn_print)

        btn_export = QPushButton("تصدير إكسل")
        btn_export.setCursor(Qt.PointingHandCursor)
        btn_export.setStyleSheet(
            "background-color: #0f766e; color: #ffffff; font-weight: bold; padding: 5px 12px;"
            " border-radius: 4px; border: none;"
        )
        btn_export.clicked.connect(self.export_selected_session)
        b_lay.addWidget(btn_export)

        layout.addWidget(bar)

        self.tbl_history = QTableWidget(page)
        configure_table_columns(self.tbl_history, self.HISTORY_COLUMNS, default_row_height=26)
        self.tbl_history.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_history.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_history.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_history.doubleClicked.connect(lambda _: self.open_selected_session())
        layout.addWidget(self.tbl_history, 1)
        return page

    # ------------------------------------------------------------------ #
    # Data
    # ------------------------------------------------------------------ #
    def refresh_data(self):
        self._load_history()
        if not self._snapshot:
            self.start_new_count(silent=True)

    def _load_history(self):
        rows = self.repo.get_sessions()
        self.tbl_history.setRowCount(len(rows))
        for i, r in enumerate(rows):
            values = [
                fmt_date(r.get("session_date"), ""),
                r.get("session_number") or "",
                format_number(r.get("items_count") or 0),
                format_number(r.get("diff_items_count") or 0),
                _ltr(format_currency(float(r.get("total_surplus_value") or 0.0))),
                _ltr(format_currency(float(r.get("total_shortage_value") or 0.0))),
                _ltr(format_currency(float(r.get("net_value") or 0.0))),
                r.get("operator") or "مدير النظام",
            ]
            for column, text in enumerate(values):
                item = QTableWidgetItem(str(text))
                if column == 6:
                    value = float(r.get("net_value") or 0.0)
                    item.setForeground(QBrush(QColor("#15803d" if value >= 0 else "#DC2626")))
                    item.setFont(QFont("Segoe UI", 9, QFont.Bold))
                if column == 0:
                    item.setData(Qt.UserRole, r.get("id"))
                self.tbl_history.setItem(i, column, item)

    def start_new_count(self, silent=False):
        if self._snapshot and not silent:
            answer = QMessageBox.question(
                self, "بدء جرد جديد",
                "سيتم استبدال الجرد الحالي غير المحفوظ بجرد جديد من كميات النظام الحالية. هل تريد المتابعة؟",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        self._snapshot = self.repo.build_snapshot()
        self._session_meta = None
        self._fill_table()
        self.tabs.setCurrentIndex(0)
        self.lbl_title.setText(
            f"جرد المخزون — بدأ في {QDate.currentDate().toString('dd/MM/yyyy')}"
        )

    def _fill_table(self):
        self._updating = True
        try:
            self.table.setRowCount(len(self._snapshot))
            for i, row in enumerate(self._snapshot):
                system_qty = float(row.get("system_quantity") or 0.0)
                code_item = QTableWidgetItem(row.get("code") or "")
                code_item.setFlags(code_item.flags() & ~Qt.ItemIsEditable)
                code_item.setData(Qt.UserRole, row.get("product_id"))
                self.table.setItem(i, 0, code_item)

                name_item = QTableWidgetItem(row.get("name") or "")
                name_item.setFlags(name_item.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(i, 1, name_item)

                unit_item = QTableWidgetItem(row.get("unit_name") or "")
                unit_item.setFlags(unit_item.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(i, 2, unit_item)

                sys_item = QTableWidgetItem(format_number(system_qty))
                sys_item.setFlags(sys_item.flags() & ~Qt.ItemIsEditable)
                sys_item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(i, 3, sys_item)

                counted_item = QTableWidgetItem("")
                counted_item.setTextAlignment(Qt.AlignCenter)
                counted_item.setBackground(QBrush(QColor("#FFFBEB")))
                self.table.setItem(i, self.COUNTED_COLUMN, counted_item)

                diff_item = QTableWidgetItem("")
                diff_item.setFlags(diff_item.flags() & ~Qt.ItemIsEditable)
                diff_item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(i, 5, diff_item)

                value_item = QTableWidgetItem("")
                value_item.setFlags(value_item.flags() & ~Qt.ItemIsEditable)
                value_item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(i, 6, value_item)

                notes_item = QTableWidgetItem("")
                self.table.setItem(i, self.NOTES_COLUMN, notes_item)
        finally:
            self._updating = False
        self._update_summary()

    def _counted_value(self, row_index):
        """The counted quantity for a row, or None when the cell is blank."""
        item = self.table.item(row_index, self.COUNTED_COLUMN)
        if not item:
            return None
        text = (item.text() or "").strip()
        if not text:
            return None
        try:
            return float(text.replace(",", ""))
        except ValueError:
            return None

    def _on_item_changed(self, item):
        if self._updating:
            return
        if item.column() not in (self.COUNTED_COLUMN, self.NOTES_COLUMN):
            return
        if item.column() == self.COUNTED_COLUMN:
            row_index = item.row()
            system_qty = float(self._snapshot[row_index].get("system_quantity") or 0.0)
            unit_cost = float(self._snapshot[row_index].get("unit_cost") or 0.0)
            counted = self._counted_value(row_index)
            self._updating = True
            try:
                diff_item = self.table.item(row_index, 5)
                value_item = self.table.item(row_index, 6)
                if counted is None:
                    diff_item.setText("")
                    diff_item.setForeground(QBrush(QColor("#0f172a")))
                    value_item.setText("")
                else:
                    difference = round(counted - system_qty, 4)
                    diff_item.setText(_ltr(format_cell_qty(difference)))
                    if difference > 1e-9:
                        diff_item.setForeground(QBrush(QColor("#15803d")))
                    elif difference < -1e-9:
                        diff_item.setForeground(QBrush(QColor("#DC2626")))
                    else:
                        diff_item.setForeground(QBrush(QColor("#0f172a")))
                    diff_item.setFont(QFont("Segoe UI", 9, QFont.Bold))
                    value_item.setText(_ltr(format_cell_money(difference * unit_cost)))
            finally:
                self._updating = False
        self._update_summary()

    def _update_summary(self):
        diff_items = 0
        surplus = 0.0
        shortage = 0.0
        for row_index, row in enumerate(self._snapshot):
            counted = self._counted_value(row_index)
            if counted is None:
                continue
            difference = round(counted - float(row.get("system_quantity") or 0.0), 4)
            if abs(difference) <= 1e-9:
                continue
            diff_items += 1
            value = difference * float(row.get("unit_cost") or 0.0)
            if value > 0:
                surplus += value
            else:
                shortage += value

        self.lbl_items.setText(format_number(len(self._snapshot)))
        self.lbl_diff_items.setText(format_number(diff_items))
        self.lbl_surplus.setText(_ltr(format_currency(surplus)))
        self.lbl_shortage.setText(_ltr(format_currency(abs(shortage))))
        self.lbl_net.setText(_ltr(format_currency(surplus + shortage)))

    # ------------------------------------------------------------------ #
    # Save
    # ------------------------------------------------------------------ #
    def _lines_for_save(self):
        lines = []
        for row_index, row in enumerate(self._snapshot):
            counted = self._counted_value(row_index)
            notes_item = self.table.item(row_index, self.NOTES_COLUMN)
            lines.append({
                "product_id": row.get("product_id"),
                "product_code": row.get("code") or "",
                "product_name": row.get("name") or "",
                "unit_name": row.get("unit_name") or "",
                "system_quantity": float(row.get("system_quantity") or 0.0),
                "counted_quantity": float(row.get("system_quantity") or 0.0) if counted is None else counted,
                "unit_cost": float(row.get("unit_cost") or 0.0),
                "notes": notes_item.text() if notes_item else "",
            })
        return lines

    def save_count(self):
        if not self._snapshot:
            QMessageBox.information(self, "تنبيه", "ابدأ جرداً جديداً أولاً.")
            return

        lines = self._lines_for_save()
        differing = [
            line for line in lines
            if abs(line["counted_quantity"] - line["system_quantity"]) > 1e-9
        ]
        if not differing:
            QMessageBox.information(
                self, "لا يوجد فرق",
                "لم تُدخل أي كمية فعلية تختلف عن كمية النظام، فلا يوجد ما يُحفظ أو يُعدَّل.",
            )
            return

        surplus = sum(
            (l["counted_quantity"] - l["system_quantity"]) * l["unit_cost"]
            for l in differing if l["counted_quantity"] > l["system_quantity"]
        )
        shortage = sum(
            (l["counted_quantity"] - l["system_quantity"]) * l["unit_cost"]
            for l in differing if l["counted_quantity"] < l["system_quantity"]
        )
        answer = QMessageBox.question(
            self, "تأكيد حفظ الجرد",
            f"سيتم حفظ الجرد وتعديل كميات {len(differing)} صنف من {len(lines)} صنفاً.\n\n"
            f"زيادة: {format_currency(surplus)} جنيه\n"
            f"عجز: {format_currency(abs(shortage))} جنيه\n"
            f"صافي القيمة: {format_currency(surplus + shortage)} جنيه\n\n"
            "سيُسجَّل لكل صنف حركة مخزون من نوع «تسوية جرد». هل تريد المتابعة؟",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return

        try:
            result = self.repo.save_session(lines, operator="مدير النظام")
        except Exception as exc:
            QMessageBox.critical(self, "خطأ في الحفظ", f"تعذر حفظ الجرد:\n{exc}")
            return

        self._session_meta = result
        QMessageBox.information(
            self, "تم حفظ الجرد",
            f"تم حفظ الجرد رقم {result['session_number']}.\n"
            f"عدد الأصناف: {result['items_count']} — منها {result['diff_items_count']} صنفاً بفرق.\n"
            f"تم تسجيل {result['applied_count']} حركة تسوية جرد، وأصبحت كميات المخزون مطابقة للجرد.",
        )
        self._load_history()
        self.tabs.setCurrentIndex(1)
        self.data_changed.emit()

    # ------------------------------------------------------------------ #
    # History actions
    # ------------------------------------------------------------------ #
    def _selected_session_id(self):
        row = self.tbl_history.currentRow()
        if row < 0:
            QMessageBox.information(self, "تنبيه", "اختر عملية جرد من السجل أولاً.")
            return None
        item = self.tbl_history.item(row, 0)
        return item.data(Qt.UserRole) if item else None

    def open_selected_session(self):
        session_id = self._selected_session_id()
        if not session_id:
            return
        session, lines = self.repo.get_session(int(session_id))
        if not session:
            QMessageBox.information(self, "تنبيه", "لم يتم العثور على بيانات هذا الجرد.")
            return
        dialog = StocktakeSessionDialog(session, lines, self.window())
        dialog.exec()

    def print_selected_session(self):
        session_id = self._selected_session_id()
        if not session_id:
            return
        session, lines = self.repo.get_session(int(session_id))
        if not session:
            return
        self._print_document(
            self._build_print_document(
                [self._line_dict_from_saved(l) for l in lines], filled=True,
                title=f"جرد المخزون {session.get('session_number', '')}",
                subtitle=f"تاريخ الجرد: {fmt_date(session.get('session_date'), '')} — الموظف: {session.get('operator') or 'مدير النظام'}",
            ),
            f"طباعة جرد {session.get('session_number', '')}",
        )

    def export_selected_session(self):
        session_id = self._selected_session_id()
        if not session_id:
            return
        session, lines = self.repo.get_session(int(session_id))
        if not session:
            return
        self._export_rows(
            [self._line_dict_from_saved(l) for l in lines], filled=True,
            default_name=f"جرد_{session.get('session_number', '')}.xlsx",
        )

    @staticmethod
    def _line_dict_from_saved(line):
        return {
            "product_code": line.get("product_code") or "",
            "product_name": line.get("product_name") or "",
            "unit_name": line.get("unit_name") or "",
            "system_quantity": float(line.get("system_quantity") or 0.0),
            "counted_quantity": float(line.get("counted_quantity") or 0.0),
            "difference": float(line.get("difference") or 0.0),
            "unit_cost": float(line.get("unit_cost") or 0.0),
            "value": float(line.get("value") or 0.0),
            "notes": line.get("notes") or "",
        }

    # ------------------------------------------------------------------ #
    # Print / export
    # ------------------------------------------------------------------ #
    def _current_rows(self, filled):
        rows = []
        for row_index, row in enumerate(self._snapshot):
            counted = self._counted_value(row_index)
            system_qty = float(row.get("system_quantity") or 0.0)
            difference = 0.0 if counted is None else round(counted - system_qty, 4)
            notes_item = self.table.item(row_index, self.NOTES_COLUMN)
            rows.append({
                "product_code": row.get("code") or "",
                "product_name": row.get("name") or "",
                "unit_name": row.get("unit_name") or "",
                "system_quantity": system_qty,
                "counted_quantity": counted,
                "difference": difference,
                "unit_cost": float(row.get("unit_cost") or 0.0),
                "value": difference * float(row.get("unit_cost") or 0.0),
                "notes": notes_item.text() if notes_item else "",
                "filled": filled,
            })
        return rows

    def print_sheet(self, filled=False):
        if not self._snapshot:
            QMessageBox.information(self, "تنبيه", "لا يوجد جرد حالياً.")
            return
        doc = self._build_print_document(
            self._current_rows(filled), filled=filled,
            title="ورقة جرد المخزون",
            subtitle=(
                f"التاريخ: {QDate.currentDate().toString('dd/MM/yyyy')} — "
                f"عدد الأصناف: {format_number(len(self._snapshot))}"
            ),
        )
        self._print_document(doc, "طباعة ورقة الجرد")

    def _print_document(self, doc, title):
        if not PRINTER_AVAILABLE:
            QMessageBox.critical(self, "خطأ في الطباعة", "دعم الطباعة غير متاح في هذه النسخة من PySide6.")
            return
        try:
            printer = QPrinter(QPrinter.HighResolution)
            layout = QPageLayout(
                QPageSize(QPageSize.A4),
                QPageLayout.Portrait,
                QMarginsF(10, 10, 10, 10),
                QPageLayout.Millimeter,
            )
            printer.setPageLayout(layout)
            dialog = QPrintDialog(printer, self)
            dialog.setWindowTitle(title)
            if dialog.exec() != QPrintDialog.Accepted:
                return
            doc.setPageSize(printer.pageRect(QPrinter.Point).size())
            doc.print_(printer)
        except Exception as exc:
            QMessageBox.critical(self, "خطأ في الطباعة", f"تعذر إتمام عملية الطباعة:\n{exc}")

    def _build_print_document(self, rows, filled=True, title="جرد المخزون", subtitle=""):
        doc = QTextDocument()
        option = QTextOption()
        option.setTextDirection(Qt.RightToLeft)
        option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        doc.setDefaultTextOption(option)
        font = QFont("Segoe UI", 0)
        font.setPointSizeF(8.0)
        doc.setDefaultFont(font)
        doc.setDocumentMargin(0.0)

        cursor = QTextCursor(doc)

        def block_format(align, top=0.0, bottom=0.0):
            fmt = QTextBlockFormat()
            fmt.setAlignment(align)
            fmt.setLayoutDirection(Qt.RightToLeft)
            fmt.setTopMargin(top)
            fmt.setBottomMargin(bottom)
            return fmt

        def char_format(bold=False, size=8.0):
            fmt = QTextCharFormat()
            fmt.setFontWeight(QFont.Bold if bold else QFont.Normal)
            fmt.setFontPointSize(size)
            return fmt

        cursor.setBlockFormat(block_format(Qt.AlignHCenter, 0, 3))
        cursor.insertText(title, char_format(True, 13.0))
        if subtitle:
            cursor.insertBlock(block_format(Qt.AlignHCenter, 0, 4))
            cursor.insertText(subtitle, char_format(False, 8.5))

        headers = [c[0] for c in self.COLUMNS]
        widths = [10, 24, 8, 11, 11, 9, 11, 16]
        aligns = [
            Qt.AlignCenter, Qt.AlignRight, Qt.AlignCenter, Qt.AlignCenter,
            Qt.AlignCenter, Qt.AlignCenter, Qt.AlignCenter, Qt.AlignRight,
        ]

        table_format = QTextTableFormat()
        table_format.setLayoutDirection(Qt.RightToLeft)
        table_format.setWidth(QTextLength(QTextLength.PercentageLength, 100))
        table_format.setBorder(0.5)
        table_format.setBorderBrush(QColor("#94A3B8"))
        table_format.setBorderStyle(QTextFrameFormat.BorderStyle_Solid)
        table_format.setCellPadding(1.5)
        table_format.setCellSpacing(0)
        table_format.setColumnWidthConstraints(
            [QTextLength(QTextLength.PercentageLength, float(w)) for w in widths]
        )

        table = cursor.insertTable(len(rows) + 1, len(headers), table_format)

        def fill(row, column, text, align, bold=False):
            cell = table.cellAt(row, column)
            cell_cursor = cell.firstCursorPosition()
            cell_cursor.setBlockFormat(block_format(align))
            cell_cursor.insertText(str(text), char_format(bold, 7.6))

        for column, header in enumerate(headers):
            fill(0, column, header, aligns[column], bold=True)

        for row_index, row in enumerate(rows, start=1):
            counted = row.get("counted_quantity")
            show_counted = filled and counted is not None
            values = [
                row.get("product_code") or "",
                row.get("product_name") or "",
                row.get("unit_name") or "",
                format_number(row.get("system_quantity") or 0.0),
                format_number(counted) if show_counted else "",
                _ltr(format_number(row.get("difference") or 0.0)) if show_counted else "",
                _ltr(f"{float(row.get('value') or 0.0):,.2f}") if show_counted else "",
                row.get("notes") or "",
            ]
            for column, text in enumerate(values):
                fill(row_index, column, text, aligns[column])

        return doc

    def export_sheet(self, filled=False):
        if not self._snapshot:
            QMessageBox.information(self, "تنبيه", "لا يوجد جرد حالياً.")
            return
        self._export_rows(
            self._current_rows(filled), filled=filled,
            default_name=f"جرد_المخزون_{date.today().strftime('%Y%m%d')}.xlsx",
        )

    def _export_rows(self, rows, filled=True, default_name="جرد_المخزون.xlsx"):
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Alignment, Font, PatternFill
        except Exception:
            QMessageBox.critical(self, "خطأ في التصدير", "مكتبة openpyxl غير مثبتة، لا يمكن تصدير ملف إكسل.")
            return

        filepath, _ = QFileDialog.getSaveFileName(
            self, "تصدير ورقة الجرد إلى إكسل", default_name, "Excel Files (*.xlsx)"
        )
        if not filepath:
            return

        try:
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "جرد المخزون"
            sheet.views.sheetView[0].rightToLeft = True

            sheet.append([c[0] for c in self.COLUMNS])
            header_fill = PatternFill(start_color="1685E5", end_color="1685E5", fill_type="solid")
            header_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
            for cell in sheet[1]:
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center", vertical="center")

            for row in rows:
                counted = row.get("counted_quantity")
                show_counted = filled and counted is not None
                sheet.append([
                    row.get("product_code") or "",
                    row.get("product_name") or "",
                    row.get("unit_name") or "",
                    float(row.get("system_quantity") or 0.0),
                    float(counted) if show_counted else None,
                    float(row.get("difference") or 0.0) if show_counted else None,
                    float(row.get("value") or 0.0) if show_counted else None,
                    row.get("notes") or "",
                ])

            for index, width in enumerate([14, 34, 10, 14, 14, 10, 14, 26], start=1):
                sheet.column_dimensions[sheet.cell(row=1, column=index).column_letter].width = width

            workbook.save(filepath)
        except Exception as exc:
            QMessageBox.critical(self, "خطأ في التصدير", f"تعذر تصدير الملف:\n{exc}")
            return

        QMessageBox.information(self, "تم التصدير", f"تم تصدير ورقة الجرد إلى:\n{filepath}")


class StocktakeSessionDialog(QDialog):
    """Read-only view of one saved stocktaking session."""

    def __init__(self, session, lines, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"جرد رقم {session.get('session_number', '')}")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setModal(True)
        self.resize(1000, 620)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        header = QLabel(
            f"جرد رقم {session.get('session_number', '')} — "
            f"التاريخ: {fmt_date(session.get('session_date'), '')} {session.get('session_time') or ''} — "
            f"الموظف: {session.get('operator') or 'مدير النظام'}"
        )
        header.setStyleSheet("font-weight: bold; color: #0f172a; font-size: 10pt;")
        layout.addWidget(header)

        summary = QLabel(
            f"عدد الأصناف: {format_number(session.get('items_count') or 0)}   |   "
            f"أصناف فيها فرق: {format_number(session.get('diff_items_count') or 0)}   |   "
            f"إجمالي الزيادة: {format_currency(float(session.get('total_surplus_value') or 0.0))} جنيه   |   "
            f"إجمالي العجز: {format_currency(float(session.get('total_shortage_value') or 0.0))} جنيه   |   "
            f"صافي القيمة: {format_currency(float(session.get('net_value') or 0.0))} جنيه"
        )
        summary.setStyleSheet("color: #334155; font-size: 9pt;")
        layout.addWidget(summary)

        table = QTableWidget(self)
        columns = [
            ("كود الصنف", "interactive", 92, 96),
            ("اسم الصنف", "stretch", 190, 240),
            ("الوحدة", "interactive", 66, 70),
            ("الكمية بالنظام", "interactive", 104, 110),
            ("الكمية الفعلية", "interactive", 104, 110),
            ("الفرق", "interactive", 84, 90),
            ("القيمة (جنيه)", "interactive", 104, 110),
            ("ملاحظات", "stretch", 120, 170),
        ]
        configure_table_columns(table, columns, default_row_height=26)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setRowCount(len(lines))
        for i, line in enumerate(lines):
            values = [
                line.get("product_code") or "",
                line.get("product_name") or "",
                line.get("unit_name") or "",
                format_number(line.get("system_quantity") or 0.0),
                format_number(line.get("counted_quantity") or 0.0),
                _ltr(format_number(line.get("difference") or 0.0)),
                _ltr(f"{float(line.get('value') or 0.0):,.2f}"),
                line.get("notes") or "",
            ]
            for column, text in enumerate(values):
                item = QTableWidgetItem(str(text))
                if column == 5:
                    difference = float(line.get("difference") or 0.0)
                    if difference > 1e-9:
                        item.setForeground(QBrush(QColor("#15803d")))
                    elif difference < -1e-9:
                        item.setForeground(QBrush(QColor("#DC2626")))
                    item.setFont(QFont("Segoe UI", 9, QFont.Bold))
                table.setItem(i, column, item)
        layout.addWidget(table, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.Close, self)
        buttons.button(QDialogButtonBox.Close).setText("إغلاق")
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
