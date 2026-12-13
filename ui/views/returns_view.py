"""
Sales Returns View (المرتجعات)
==============================
A dedicated screen for every recorded sales return: date range, text search, a summary
line, the full detail table, printing and Excel export. Double-clicking a row opens the
original invoice.

Data comes from SalesRepository.get_sales_returns(), which already joins the product,
the invoice and the customer, so no query or schema change was needed. The table shows ten
columns: the return number and the operator are deliberately not shown (the operator is the
same value on every row in a single-operator shop).
"""
from datetime import date

from PySide6.QtCore import QDate, QMarginsF, QSizeF, Qt, Signal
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
    QDateEdit,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from database.repositories.sales_repo import SalesRepository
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


class ReturnsView(QWidget):
    data_changed = Signal()

    # Ten columns, sized so they fill the table at 1280 without horizontal scrolling;
    # the product name and the notes share the slack.
    COLUMNS = [
        ("التاريخ", "interactive", 84, 84),
        ("رقم الفاتورة", "interactive", 92, 92),
        ("العميل", "interactive", 116, 116),
        ("الصنف", "interactive", 190, 230),
        ("الكمية", "interactive", 54, 54),
        ("سعر الوحدة", "interactive", 74, 74),
        ("قيمة المرتجع", "interactive", 92, 92),
        ("طريقة التسوية", "interactive", 96, 96),
        ("حالة الصنف", "interactive", 66, 66),
        ("ملاحظات", "stretch", 120, 150),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.sales_repo = SalesRepository()
        self._rows = []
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

        # Filter bar
        filter_bar = QFrame(self)
        filter_bar.setStyleSheet(
            "QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }"
        )
        f_lay = QHBoxLayout(filter_bar)
        f_lay.setContentsMargins(10, 6, 10, 6)
        f_lay.setSpacing(8)

        lbl_title = QLabel("↩️ سجل مرتجعات المبيعات")
        lbl_title.setStyleSheet("color: #1685E5; font-weight: bold; font-size: 9.5pt; border: none;")
        f_lay.addWidget(lbl_title)
        f_lay.addStretch(1)

        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("🔍 بحث برقم الفاتورة أو العميل أو الصنف...")
        self.inp_search.setClearButtonEnabled(True)
        self.inp_search.setMinimumWidth(230)
        self.inp_search.setStyleSheet(
            "QLineEdit { border: 1px solid #CBD5E1; border-radius: 4px; padding: 3px 8px; font-size: 9pt; }"
        )
        self.inp_search.textChanged.connect(self.refresh_data)
        f_lay.addWidget(self.inp_search)

        today = QDate.currentDate()
        self.dt_from = QDateEdit()
        self.dt_from.setCalendarPopup(True)
        self.dt_from.setDisplayFormat("dd/MM/yyyy")
        self.dt_from.setDate(QDate(today.year(), today.month(), 1))  # first day of this month
        self.dt_from.dateChanged.connect(self.refresh_data)

        self.dt_to = QDateEdit()
        self.dt_to.setCalendarPopup(True)
        self.dt_to.setDisplayFormat("dd/MM/yyyy")
        self.dt_to.setDate(today)
        self.dt_to.dateChanged.connect(self.refresh_data)

        f_lay.addWidget(QLabel("من تاريخ:"))
        f_lay.addWidget(self.dt_from)
        f_lay.addWidget(QLabel("إلى تاريخ:"))
        f_lay.addWidget(self.dt_to)

        btn_refresh = QPushButton("🔄 تحديث")
        btn_refresh.setCursor(Qt.PointingHandCursor)
        btn_refresh.setFixedHeight(28)
        btn_refresh.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-weight: bold; padding: 0 12px;"
            " border-radius: 4px; border: none;"
        )
        btn_refresh.clicked.connect(self.refresh_data)
        f_lay.addWidget(btn_refresh)

        self.btn_print = QPushButton("🖨️ طباعة")
        self.btn_print.setCursor(Qt.PointingHandCursor)
        self.btn_print.setFixedHeight(28)
        self.btn_print.setStyleSheet(
            "background-color: #8B5CF6; color: #ffffff; font-weight: bold; padding: 0 12px;"
            " border-radius: 4px; border: none;"
        )
        self.btn_print.clicked.connect(self.print_returns)
        f_lay.addWidget(self.btn_print)

        self.btn_export = QPushButton("📤 تصدير")
        self.btn_export.setCursor(Qt.PointingHandCursor)
        self.btn_export.setFixedHeight(28)
        self.btn_export.setStyleSheet(
            "background-color: #20B96B; color: #ffffff; font-weight: bold; padding: 0 12px;"
            " border-radius: 4px; border: none;"
        )
        self.btn_export.clicked.connect(self.export_returns)
        f_lay.addWidget(self.btn_export)

        layout.addWidget(filter_bar)

        # Summary cards
        summary_bar = QFrame(self)
        summary_bar.setStyleSheet(
            "QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }"
        )
        s_lay = QGridLayout(summary_bar)
        s_lay.setContentsMargins(10, 6, 10, 6)
        s_lay.setSpacing(8)

        self.lbl_count = self._summary_card(s_lay, 0, "عدد المرتجعات", "#1685E5", "#eff6ff")
        self.lbl_total = self._summary_card(s_lay, 1, "إجمالي قيمة المرتجعات", "#b45309", "#fffbeb")
        self.lbl_cash = self._summary_card(s_lay, 2, "منها نقدي", "#0f766e", "#f0fdfa")
        self.lbl_credit = self._summary_card(s_lay, 3, "منها رصيد للعميل", "#7c3aed", "#f5f3ff")

        layout.addWidget(summary_bar)

        # Detail table
        table_frame = QFrame(self)
        table_frame.setStyleSheet(
            "QFrame { background-color: #ffffff; border: 1px solid #D9E3EF; border-radius: 4px; }"
        )
        t_lay = QVBoxLayout(table_frame)
        t_lay.setContentsMargins(6, 6, 6, 6)
        t_lay.setSpacing(4)

        lbl_hint = QLabel("انقر مرتين على أي مرتجع لفتح الفاتورة الأصلية")
        lbl_hint.setStyleSheet("color: #64748B; font-size: 8.5pt; border: none;")
        t_lay.addWidget(lbl_hint)

        self.table = QTableWidget(self)
        configure_table_columns(self.table, self.COLUMNS, default_row_height=25)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.doubleClicked.connect(self.open_selected_invoice)
        t_lay.addWidget(self.table, 1)

        layout.addWidget(table_frame, 1)

    def _summary_card(self, grid, column, title, color, tint):
        box = QFrame(self)
        box.setStyleSheet(
            f"QFrame {{ background-color: {tint}; border: 1px solid #D9E3EF;"
            f" border-right: 4px solid {color}; border-radius: 4px; }}"
        )
        box_lay = QVBoxLayout(box)
        box_lay.setContentsMargins(8, 5, 8, 5)
        box_lay.setSpacing(1)

        lbl_title = QLabel(title)
        lbl_title.setStyleSheet("color: #334155; font-size: 8pt; font-weight: bold; border: none;")
        lbl_value = QLabel("0")
        lbl_value.setStyleSheet(f"color: {color}; font-size: 10.5pt; font-weight: bold; border: none;")

        box_lay.addWidget(lbl_title)
        box_lay.addWidget(lbl_value)
        grid.addWidget(box, 0, column)
        grid.setColumnStretch(column, 1)
        return lbl_value

    # ------------------------------------------------------------------ #
    # Data
    # ------------------------------------------------------------------ #
    @staticmethod
    def _settlement_text(value) -> str:
        """refund_method is stored as "نقدي" or "رصيد" by the return dialog."""
        return "رصيد للعميل" if str(value or "").strip() == "رصيد" else "نقدي"

    @staticmethod
    def _condition_text(value) -> str:
        """condition is stored as SELLABLE or DAMAGED."""
        return "تالف" if str(value or "").strip().upper() == "DAMAGED" else "سليم"

    def _load_rows(self):
        start = self.dt_from.date().toString("yyyy-MM-dd")
        end = self.dt_to.date().toString("yyyy-MM-dd")
        try:
            rows = self.sales_repo.get_sales_returns(start_date=start, end_date=end, limit=5000)
        except Exception:
            rows = []

        term = (self.inp_search.text() or "").strip().lower()
        if term:
            # get_sales_returns searches invoice/product/reason server-side, not the customer,
            # so the customer filter is applied here on the rows it already returns.
            rows = [
                row for row in rows
                if term in str(row.get("invoice_number") or "").lower()
                or term in str(row.get("customer_name") or "").lower()
                or term in str(row.get("product_name") or "").lower()
                or term in str(row.get("return_number") or "").lower()
            ]
        return rows

    def refresh_data(self):
        self._rows = self._load_rows()
        self.table.setRowCount(len(self._rows))

        total_refund = 0.0
        cash_total = 0.0
        credit_total = 0.0

        for index, row in enumerate(self._rows):
            refund = float(row.get("total_refund") or 0.0)
            settlement = self._settlement_text(row.get("refund_method"))
            total_refund += refund
            if settlement == "رصيد للعميل":
                credit_total += refund
            else:
                cash_total += refund

            quantity = float(row.get("quantity") or 0.0)
            unit_price = float(row.get("unit_price") or 0.0)
            notes = (row.get("notes") or "").strip() or (row.get("reason") or "").strip()

            values = [
                fmt_date(row.get("return_date"), ""),
                row.get("invoice_number") or "-",
                row.get("customer_name") or "عميل نقدي",
                row.get("product_name") or "-",
                format_cell_qty(quantity),
                format_cell_money(unit_price),
                format_cell_money(refund),
                settlement,
                self._condition_text(row.get("condition")),
                notes,
            ]

            for column, text in enumerate(values):
                item = QTableWidgetItem(str(text))
                if column == 6:  # قيمة المرتجع
                    item.setFont(QFont("Segoe UI", 8.5, QFont.Bold))
                    item.setForeground(QBrush(QColor("#b45309")))
                elif column == 7:  # طريقة التسوية
                    color = "#7c3aed" if settlement == "رصيد للعميل" else "#0f766e"
                    item.setForeground(QBrush(QColor(color)))
                    item.setFont(QFont("Segoe UI", 8.5, QFont.Bold))
                elif column == 8:  # حالة الصنف
                    color = "#DC2626" if self._condition_text(row.get("condition")) == "تالف" else "#15803D"
                    item.setForeground(QBrush(QColor(color)))
                if column == 0:
                    item.setData(Qt.UserRole, row.get("invoice_id"))
                self.table.setItem(index, column, item)

        self.lbl_count.setText(format_number(len(self._rows)))
        self.lbl_total.setText(format_currency(total_refund, True))
        self.lbl_cash.setText(format_currency(cash_total, True))
        self.lbl_credit.setText(format_currency(credit_total, True))

    # ------------------------------------------------------------------ #
    # Actions
    # ------------------------------------------------------------------ #
    def open_selected_invoice(self, index=None):
        row = index.row() if index is not None and hasattr(index, "row") else self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "تنبيه", "يرجى اختيار مرتجع من الجدول أولاً.")
            return
        item = self.table.item(row, 0)
        invoice_id = item.data(Qt.UserRole) if item else None
        if not invoice_id:
            QMessageBox.information(
                self, "تنبيه", "هذا المرتجع غير مرتبط بفاتورة مبيعات محفوظة (الفاتورة الأصلية غير موجودة)."
            )
            return
        try:
            from ui.views.pos_view import SalesInvoiceViewDialog
            dialog = SalesInvoiceViewDialog(int(invoice_id), parent=self.window())
            dialog.exec()
        except Exception as exc:
            QMessageBox.critical(self, "خطأ", f"تعذر فتح الفاتورة الأصلية:\n{exc}")
            return
        self.refresh_data()
        self.data_changed.emit()

    # -- printing ------------------------------------------------------- #
    def _build_print_document(self) -> QTextDocument:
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
        cursor.insertText("سجل مرتجعات المبيعات", char_format(True, 13.0))

        start = self.dt_from.date().toString("yyyy-MM-dd")
        end = self.dt_to.date().toString("yyyy-MM-dd")
        cursor.insertBlock(block_format(Qt.AlignHCenter, 0, 2))
        cursor.insertText(f"من {fmt_date(start)} إلى {fmt_date(end)}", char_format(False, 8.5))

        cursor.insertBlock(block_format(Qt.AlignRight, 0, 3))
        cursor.insertText(
            f"عدد المرتجعات: {format_number(len(self._rows))}   |   "
            f"إجمالي قيمة المرتجعات: {self.lbl_total.text()}   |   "
            f"منها نقدي: {self.lbl_cash.text()}   |   منها رصيد للعميل: {self.lbl_credit.text()}",
            char_format(True, 8.5),
        )

        headers = [c[0] for c in self.COLUMNS]
        widths = [8, 9, 13, 18, 6, 8, 10, 10, 7, 11]
        aligns = [
            Qt.AlignCenter, Qt.AlignCenter, Qt.AlignRight, Qt.AlignRight, Qt.AlignCenter,
            Qt.AlignCenter, Qt.AlignCenter, Qt.AlignCenter, Qt.AlignCenter, Qt.AlignRight,
        ]

        table_format = QTextTableFormat()
        table_format.setLayoutDirection(Qt.RightToLeft)
        table_format.setWidth(QTextLength(QTextLength.PercentageLength, 100))
        table_format.setBorder(0.5)
        table_format.setBorderBrush(QColor("#94A3B8"))
        table_format.setBorderStyle(QTextFrameFormat.BorderStyle_Solid)
        table_format.setCellPadding(1.2)
        table_format.setCellSpacing(0)
        table_format.setColumnWidthConstraints(
            [QTextLength(QTextLength.PercentageLength, float(w)) for w in widths]
        )

        table = cursor.insertTable(len(self._rows) + 1, len(headers), table_format)

        def fill(row, column, text, align, bold=False):
            cell = table.cellAt(row, column)
            cell_cursor = cell.firstCursorPosition()
            cell_cursor.setBlockFormat(block_format(align))
            cell_cursor.insertText(str(text), char_format(bold, 7.4))

        for column, header in enumerate(headers):
            fill(0, column, header, aligns[column], bold=True)

        for row_index, row in enumerate(self._rows, start=1):
            for column in range(len(headers)):
                item = self.table.item(row_index - 1, column)
                fill(row_index, column, item.text() if item else "", aligns[column])

        return doc

    def print_returns(self):
        if not self._rows:
            QMessageBox.information(self, "تنبيه", "لا توجد مرتجعات في الفترة المحددة لطباعتها.")
            return
        if not PRINTER_AVAILABLE:
            QMessageBox.critical(self, "خطأ في الطباعة", "دعم الطباعة غير متاح في هذه النسخة من PySide6.")
            return
        try:
            printer = QPrinter(QPrinter.HighResolution)
            layout = QPageLayout(
                QPageSize(QPageSize.A4),
                QPageLayout.Landscape,
                QMarginsF(10, 10, 10, 10),
                QPageLayout.Millimeter,
            )
            printer.setPageLayout(layout)
            dialog = QPrintDialog(printer, self)
            dialog.setWindowTitle("طباعة سجل المرتجعات")
            if dialog.exec() != QPrintDialog.Accepted:
                return
            doc = self._build_print_document()
            doc.setPageSize(printer.pageRect(QPrinter.Point).size())
            doc.print_(printer)
        except Exception as exc:
            QMessageBox.critical(self, "خطأ في الطباعة", f"تعذر إتمام عملية الطباعة:\n{exc}")

    def export_returns(self):
        if not self._rows:
            QMessageBox.information(self, "تنبيه", "لا توجد مرتجعات في الفترة المحددة لتصديرها.")
            return
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Alignment, Font, PatternFill
        except Exception:
            QMessageBox.critical(
                self, "خطأ في التصدير", "مكتبة openpyxl غير مثبتة، لا يمكن تصدير ملف إكسل."
            )
            return

        from PySide6.QtWidgets import QFileDialog

        default_name = f"مرتجعات_المبيعات_{date.today().strftime('%Y%m%d')}.xlsx"
        filepath, _ = QFileDialog.getSaveFileName(
            self, "تصدير سجل المرتجعات إلى إكسل", default_name, "Excel Files (*.xlsx)"
        )
        if not filepath:
            return

        try:
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "مرتجعات المبيعات"
            sheet.views.sheetView[0].rightToLeft = True

            sheet.append([column[0] for column in self.COLUMNS])
            header_fill = PatternFill(start_color="1685E5", end_color="1685E5", fill_type="solid")
            header_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
            for cell in sheet[1]:
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center", vertical="center")

            for row_index in range(self.table.rowCount()):
                sheet.append([
                    self.table.item(row_index, column).text() if self.table.item(row_index, column) else ""
                    for column in range(len(self.COLUMNS))
                ])

            widths = [12, 14, 22, 36, 8, 12, 14, 14, 10, 30]
            for index, width in enumerate(widths, start=1):
                sheet.column_dimensions[sheet.cell(row=1, column=index).column_letter].width = width

            summary_row = sheet.max_row + 2
            sheet.cell(row=summary_row, column=1, value="عدد المرتجعات").font = Font(bold=True)
            sheet.cell(row=summary_row, column=2, value=len(self._rows))
            sheet.cell(row=summary_row + 1, column=1, value="إجمالي قيمة المرتجعات").font = Font(bold=True)
            sheet.cell(row=summary_row + 1, column=2, value=self.lbl_total.text())
            sheet.cell(row=summary_row + 2, column=1, value="منها نقدي").font = Font(bold=True)
            sheet.cell(row=summary_row + 2, column=2, value=self.lbl_cash.text())
            sheet.cell(row=summary_row + 3, column=1, value="منها رصيد للعميل").font = Font(bold=True)
            sheet.cell(row=summary_row + 3, column=2, value=self.lbl_credit.text())

            workbook.save(filepath)
            QMessageBox.information(self, "تم التصدير", f"تم تصدير سجل المرتجعات بنجاح:\n{filepath}")
        except Exception as exc:
            QMessageBox.critical(self, "خطأ في التصدير", f"تعذر تصدير الملف:\n{exc}")
