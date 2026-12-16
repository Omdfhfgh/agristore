"""
Thermal Receipt Printing Service for AgriStore (المخزن)
=======================================================
Renders a calm, column-aligned Arabic (RTL) sales receipt for 58 mm or 80 mm roll paper
and prints it through QPrinter + QTextDocument, so any printer driver installed on
Windows works (thermal, A4, PDF, XPS...).

Layout, top to bottom:
    shop name (centred, bold) / address / phone
    - - - - -
    invoice block: رقم الفاتورة، التاريخ، الوقت، الكاشير، العميل   (label right, value left)
    - - - - -
    items table with a real header row, numbers under their own columns
    - - - - -
    totals: الإجمالي، الخصم، صافي الفاتورة (bold)، إجمالي المرتجعات، خصم من رصيد العميل،
            المدفوع، المتبقي / رصيد دائن للعميل
    - - - - -
    footer (centred) + the invoice number repeated in small type

Why it is built with QTextCursor instead of HTML: Qt's rich-text HTML tables do NOT
mirror their columns in a right-to-left document, so a header cell that should sit on the
right ends up on the left. QTextTable + QTextTableFormat.setLayoutDirection(RightToLeft)
mirrors correctly, and every paragraph gets an explicit direction and alignment.

Settings (existing `settings` table, key/value, no schema change):
    receipt_paper_width  : "58" or "80"     (default "80")
    receipt_printer_name : printer name, "" means the Windows default printer
    receipt_footer       : short line printed at the bottom of the receipt
"""
from __future__ import annotations

import os
import re
import tempfile

from PySide6.QtCore import QMarginsF, QRectF, QSize, QSizeF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QPageLayout,
    QPageSize,
    QPainter,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextFrameFormat,
    QTextLength,
    QTextOption,
    QTextTableCellFormat,
    QTextTableFormat,
)

from database.db_manager import DatabaseManager
from utils.date_format import fmt_date

try:
    from PySide6.QtPrintSupport import QPrinter
    PRINTER_AVAILABLE = True
except Exception:  # pragma: no cover - QtPrintSupport ships with PySide6
    QPrinter = None
    PRINTER_AVAILABLE = False


LRM = "\u200e"  # left-to-right mark: keeps "46%" from being reordered inside Arabic text
_PERCENT_RUN = re.compile(r"(\d+(?:[.,]\d+)?\s*%)")


def fmt_money(value) -> str:
    """1234.5 -> '1,234.50' ; 1200 -> '1,200' ; None -> '0'."""
    try:
        v = round(float(value or 0.0), 2)
    except (TypeError, ValueError):
        return "0"
    if abs(v - round(v)) < 1e-4:
        return f"{int(round(v)):,}"
    return f"{v:,.2f}"


def fmt_money_exact(value) -> str:
    """Always two decimals, so money columns line up under each other."""
    try:
        v = float(value or 0.0)
    except (TypeError, ValueError):
        return "0.00"
    return f"{v:,.2f}"


def fmt_qty(value) -> str:
    try:
        v = round(float(value or 0.0), 2)
    except (TypeError, ValueError):
        return "0"
    if abs(v - round(v)) < 1e-4:
        return f"{int(round(v)):,}"
    return f"{v:,.2f}"


def rtl_safe(text) -> str:
    """Protects digit+percent runs so they are not reordered inside Arabic text."""
    return _PERCENT_RUN.sub(lambda m: f"{LRM}{m.group(1)}{LRM}", str(text or ""))


class _ReceiptWriter:
    """Appends RTL paragraphs, bordered blocks and ruled tables to a document."""

    def __init__(self, doc: QTextDocument, base_point_size: float):
        self.doc = doc
        self.cursor = QTextCursor(doc)
        self.base_pt = base_point_size
        self._first = True

    # -- low level -----------------------------------------------------
    def _block_format(self, align, top=0.0, bottom=0.0) -> QTextBlockFormat:
        fmt = QTextBlockFormat()
        fmt.setAlignment(align)
        fmt.setLayoutDirection(Qt.RightToLeft)
        fmt.setTopMargin(top)
        fmt.setBottomMargin(bottom)
        return fmt

    def _char_format(self, bold=False, size=None) -> QTextCharFormat:
        fmt = QTextCharFormat()
        fmt.setFontWeight(QFont.Bold if bold else QFont.Normal)
        fmt.setFontPointSize(float(size if size else self.base_pt))
        return fmt

    def _start_block(self, fmt: QTextBlockFormat):
        if self._first:
            self.cursor.setBlockFormat(fmt)
            self._first = False
        else:
            self.cursor.insertBlock(fmt)

    def _after_table(self):
        self._first = False
        self.cursor = QTextCursor(self.doc)
        self.cursor.movePosition(QTextCursor.End)

    def paragraph(self, text="", align=Qt.AlignRight, bold=False, size=None,
                  top=0.0, bottom=0.0):
        self._start_block(self._block_format(align, top, bottom))
        if text:
            self.cursor.insertText(text, self._char_format(bold, size))

    # -- table plumbing ------------------------------------------------
    def _table_format(self, widths=None, border=1.0, padding=1.2,
                      top=1.5, bottom=1.5) -> QTextTableFormat:
        fmt = QTextTableFormat()
        fmt.setLayoutDirection(Qt.RightToLeft)
        fmt.setWidth(QTextLength(QTextLength.PercentageLength, 100))
        fmt.setBorder(float(border))
        fmt.setBorderBrush(QColor(0, 0, 0))
        fmt.setBorderStyle(
            QTextFrameFormat.BorderStyle_Solid if border > 0
            else QTextFrameFormat.BorderStyle_None
        )
        fmt.setCellPadding(float(padding))
        fmt.setCellSpacing(0.0)
        fmt.setTopMargin(float(top))
        fmt.setBottomMargin(float(bottom))
        if widths:
            fmt.setColumnWidthConstraints(
                [QTextLength(QTextLength.PercentageLength, float(w)) for w in widths]
            )
        return fmt

    @staticmethod
    def _apply_cell_borders(cell, top=0.5, bottom=0.5, left=0.5, right=0.5,
                            dashed=False):
        """Draws the cell's own rules so a table reads as a real ruled grid."""
        if max(top, bottom, left, right) <= 0:
            return
        fmt = QTextTableCellFormat()
        style = (
            QTextFrameFormat.BorderStyle_Dashed if dashed
            else QTextFrameFormat.BorderStyle_Solid
        )
        for side, width in (("Top", top), ("Bottom", bottom),
                            ("Left", left), ("Right", right)):
            if width and width > 0:
                getattr(fmt, "set%sBorder" % side)(float(width))
                getattr(fmt, "set%sBorderBrush" % side)(QColor(0, 0, 0))
                getattr(fmt, "set%sBorderStyle" % side)(style)
        cell.setFormat(fmt)

    def box(self, lines, border=1.0, padding=2.0, top=0.0, bottom=2.0):
        """
        A bordered block around one or more lines.

        lines: list of dicts {text, align, bold, size, top, bottom}
        """
        fmt = self._table_format(border=border, padding=padding,
                                 top=top, bottom=bottom)
        table = self.cursor.insertTable(1, 1, fmt)
        self._first = False
        cell = table.cellAt(0, 0)
        cursor = cell.firstCursorPosition()
        for index, line in enumerate(lines):
            block = self._block_format(
                line.get("align", Qt.AlignRight),
                line.get("top", 0.0),
                line.get("bottom", 0.0),
            )
            if index == 0:
                cursor.setBlockFormat(block)
            else:
                cursor.insertBlock(block)
            text = line.get("text")
            if text:
                cursor.insertText(
                    str(text),
                    self._char_format(line.get("bold", False), line.get("size")),
                )
        self._after_table()

    def grid_table(self, rows, widths, aligns, header=None, bold_rows=(),
                   thick_top_rows=(), size=None, top=0.0, bottom=2.5,
                   padding=1.2, header_size=None, block_bottom=0.0):
        """
        rows           : list of lists of str (a None cell is left empty)
        widths         : percentage widths, first entry = rightmost column
        aligns         : Qt alignment per column, first entry = rightmost column
        bold_rows      : indexes of data rows to render bold
        thick_top_rows : indexes of data rows that get a heavy rule above them
        """
        column_count = len(widths)
        total_rows = len(rows) + (1 if header else 0)

        fmt = self._table_format(widths=widths, border=1.0, padding=padding,
                                 top=top, bottom=bottom)
        table = self.cursor.insertTable(total_rows, column_count, fmt)
        self._first = False

        offset = 0
        if header:
            for col, label in enumerate(header):
                self._fill_cell(table, 0, col, label, aligns[col], bold=True,
                                size=header_size if header_size else size,
                                top=0.5, bottom=0.8)
            offset = 1

        for r, row in enumerate(rows, start=offset):
            is_bold = (r - offset) in bold_rows
            thick = 1.2 if (r - offset) in thick_top_rows else 0.5
            for col, value in enumerate(row):
                self._fill_cell(table, r, col, value, aligns[col], bold=is_bold,
                                size=size, top=thick, block_bottom=block_bottom)

        self._after_table()
        return table

    def _fill_cell(self, table, row, col, text, align, bold=False, size=None,
                   top=0.5, bottom=0.5, block_bottom=0.0):
        cell = table.cellAt(row, col)
        self._apply_cell_borders(cell, top=top, bottom=bottom, left=0.5, right=0.5)
        cursor = cell.firstCursorPosition()
        cursor.setBlockFormat(self._block_format(align, bottom=block_bottom))
        if text is not None:
            cursor.insertText(str(text), self._char_format(bold, size))

    def rule(self, dashed=True, top=2.0, bottom=2.0):
        """Separator line drawn as the top border of a one-cell table."""
        fmt = QTextTableFormat()
        fmt.setLayoutDirection(Qt.RightToLeft)
        fmt.setWidth(QTextLength(QTextLength.PercentageLength, 100))
        fmt.setBorder(0)
        fmt.setCellPadding(0)
        fmt.setCellSpacing(0)
        fmt.setTopMargin(top)
        fmt.setBottomMargin(bottom)

        table = self.cursor.insertTable(1, 1, fmt)
        cell = table.cellAt(0, 0)
        cell_format = QTextTableCellFormat()
        cell_format.setTopBorder(1.0)
        cell_format.setTopBorderBrush(QColor(0, 0, 0))
        cell_format.setTopBorderStyle(
            QTextFrameFormat.BorderStyle_Dashed if dashed
            else QTextFrameFormat.BorderStyle_Solid
        )
        cell.setFormat(cell_format)

        cursor = cell.firstCursorPosition()
        cursor.setBlockFormat(self._block_format(Qt.AlignRight))
        cursor.insertText(" ", self._char_format(size=max(1.0, self.base_pt - 6.0)))
        self._after_table()


class ReceiptPrintService:
    PAPER_58 = "58"
    PAPER_80 = "80"
    DEFAULT_PAPER = PAPER_80
    PAPER_WIDTHS_MM = {PAPER_58: 58.0, PAPER_80: 80.0}
    # Roll paper is continuous; a tall page lets the driver cut where the content ends.
    PAGE_HEIGHT_MM = 297.0
    FONT_FAMILY = "Segoe UI"
    CURRENCY = "ج.م"

    def __init__(self):
        self.db = DatabaseManager.get_instance()

    # ------------------------------------------------------------------ #
    # Settings
    # ------------------------------------------------------------------ #
    def paper_width(self) -> str:
        raw = str(self.db.get_setting("receipt_paper_width", self.DEFAULT_PAPER) or "").strip()
        raw = raw.replace("مم", "").replace("mm", "").strip()
        return raw if raw in self.PAPER_WIDTHS_MM else self.DEFAULT_PAPER

    def set_paper_width(self, paper: str):
        paper = str(paper or "").replace("مم", "").replace("mm", "").strip()
        if paper in self.PAPER_WIDTHS_MM:
            self.db.set_setting("receipt_paper_width", paper)

    def printer_name(self) -> str:
        return (self.db.get_setting("receipt_printer_name", "") or "").strip()

    def set_printer_name(self, name: str):
        self.db.set_setting("receipt_printer_name", (name or "").strip())

    def footer_text(self) -> str:
        saved = (self.db.get_setting("receipt_footer", "") or "").strip()
        if saved:
            return saved
        fallback = (self.db.get_setting("invoice_footer", "") or "").strip()
        return fallback or "شكراً لتعاملكم معنا"

    def set_footer_text(self, text: str):
        self.db.set_setting("receipt_footer", (text or "").strip())

    # ------------------------------------------------------------------ #
    # Geometry helpers
    # ------------------------------------------------------------------ #
    def margin_mm(self, paper: str) -> float:
        """Same physical margins on both widths so the receipt reads consistently."""
        return 2.5 if paper == self.PAPER_58 else 3.5

    def _base_point_size(self, paper: str) -> float:
        return 7.2 if paper == self.PAPER_58 else 8.4

    # ------------------------------------------------------------------ #
    # Invoice data helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _invoice_time(inv: dict) -> str:
        raw = (inv.get("display_time") or inv.get("invoice_time") or inv.get("time") or "").strip()
        if raw:
            return str(raw)
        created = str(inv.get("created_at") or "").strip()
        match = re.search(r"(\d{2}:\d{2}(?::\d{2})?)", created)
        return match.group(1) if match else ""

    @staticmethod
    def _credit_from_notes(notes) -> float:
        """
        Legacy fallback only. Older rows stored the credit part of the payment inside the
        invoice notes ("تم خصم X ج.م من رصيد العميل الدائن/المقدم") before the
        sales_invoices.credit_applied column existed.
        """
        text = str(notes or "")
        match = re.search(r"تم خصم\s*([\d.,]+)\s*ج\.م\s*من رصيد العميل", text)
        if not match:
            return 0.0
        try:
            return float(match.group(1).replace(",", ""))
        except ValueError:
            return 0.0

    def credit_applied(self, inv: dict) -> float:
        """The part of the payment that came from the customer's credit balance."""
        try:
            value = round(float(inv.get("credit_applied") or 0.0), 2)
        except (TypeError, ValueError):
            value = 0.0
        if value > 0.001:
            return value
        return self._credit_from_notes(inv.get("notes"))

    def _totals(self, inv: dict) -> dict:
        subtotal = float(inv.get("display_subtotal", inv.get("subtotal") or 0.0) or 0.0)
        discount = float(inv.get("display_discount", inv.get("discount") or 0.0) or 0.0)
        total = float(inv.get("display_total", inv.get("total") or 0.0) or 0.0)
        paid = float(inv.get("display_paid_amount", inv.get("paid_amount") or 0.0) or 0.0)
        remaining = float(
            inv.get("display_remaining_amount", inv.get("remaining_amount", total - paid)) or 0.0
        )
        return {
            "subtotal": subtotal,
            "discount": discount,
            "total": total,
            "paid": paid,
            "remaining": remaining,
            "returned_total": float(inv.get("returned_total") or 0.0),
            "credit_applied": self.credit_applied(inv),
            "tax": float(inv.get("tax_amount") or inv.get("tax") or 0.0),
        }

    @staticmethod
    def _line_values(line: dict):
        """(name, qty_after_returns, unit_price, line_total) for one invoice line."""
        name = line.get("product_name") or line.get("name") or "-"
        qty = float(line.get("display_quantity", line.get("quantity") or 0.0) or 0.0)
        price = float(line.get("unit_price") or 0.0)
        line_total = float(
            line.get("display_total_price", line.get("total_price") or (qty * price)) or 0.0
        )
        return name, qty, price, line_total

    # ------------------------------------------------------------------ #
    # Width measurement, in the document's own units
    # ------------------------------------------------------------------ #
    @staticmethod
    def _text_width_pt(text, size_pt, bold=False) -> float:
        """Width of a string at a given point size, measured by Qt's own layout."""
        doc = QTextDocument()
        doc.setDocumentMargin(0.0)
        font = QFont(ReceiptPrintService.FONT_FAMILY, 0)
        font.setPointSizeF(float(size_pt))
        doc.setDefaultFont(font)
        char_format = QTextCharFormat()
        char_format.setFontPointSize(float(size_pt))
        char_format.setFontWeight(QFont.Bold if bold else QFont.Normal)
        cursor = QTextCursor(doc)
        cursor.insertText(str(text or ""), char_format)
        return float(doc.idealWidth())

    def _fit_columns(self, available_pt, fixed_sets, header=None, start_size=7.0,
                     min_size=4.6, flexible_min_share=0.30, padding=1.4,
                     safety=1.0, bold_fixed_texts=None, header_drop=0.3):
        """
        Largest font size (from start_size down to min_size) at which the fixed
        columns still fit beside a first column that keeps at least
        flexible_min_share of the width.

        fixed_sets : one list of strings per fixed column, in reading order after
                     the flexible first column.
        header     : the column titles in the same order (the first one belongs to
                     the flexible column).
        Returns (size, [percentage widths]).
        """
        per_column_pad = 2.0 * (padding + 0.5)
        size = float(start_size)
        fixed_w = []
        flexible = 0.0
        while True:
            fixed_w = []
            for index, texts in enumerate(fixed_sets):
                widest = 0.0
                for text in texts:
                    widest = max(widest, self._text_width_pt(text, size))
                if header and (index + 1) < len(header):
                    widest = max(
                        widest,
                        self._text_width_pt(
                            header[index + 1], size - header_drop, bold=True
                        ),
                    )
                if index == 0 and bold_fixed_texts:
                    for text in bold_fixed_texts:
                        widest = max(widest, self._text_width_pt(text, size, bold=True))
                fixed_w.append(widest * safety + per_column_pad)
            if header:
                first_header = self._text_width_pt(header[0], size - header_drop, bold=True)
            else:
                first_header = 0.0
            flexible = max(available_pt - sum(fixed_w), first_header + per_column_pad)
            if flexible >= flexible_min_share * available_pt or size <= min_size:
                break
            size = round(size - 0.2, 2)
        total = flexible + sum(fixed_w)
        widths = [flexible / total * 100.0]
        widths.extend(w / total * 100.0 for w in fixed_w)
        return round(size, 2), widths

    # ------------------------------------------------------------------ #
    # Document
    # ------------------------------------------------------------------ #
    def build_document(self, inv: dict, paper: str = None, printer=None) -> QTextDocument:
        paper = paper or self.paper_width()
        compact = paper == self.PAPER_58
        base_pt = self._base_point_size(paper)
        available_pt = (
            self.PAPER_WIDTHS_MM.get(paper, 80.0) - 2.0 * self.margin_mm(paper)
        ) * 72.0 / 25.4

        doc = QTextDocument()
        option = QTextOption()
        option.setTextDirection(Qt.RightToLeft)
        option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        doc.setDefaultTextOption(option)
        font = QFont(self.FONT_FAMILY, 0)
        font.setPointSizeF(base_pt)
        doc.setDefaultFont(font)
        doc.setDocumentMargin(0.0)

        shop_name = (self.db.get_setting("shop_name", "") or "").strip() or "المخزن"
        shop_phone = (
            self.db.get_setting("phone", "") or self.db.get_setting("shop_phone", "") or ""
        ).strip()
        shop_address = (
            self.db.get_setting("address", "") or self.db.get_setting("shop_address", "") or ""
        ).strip()
        footer = self.footer_text()

        inv_no = inv.get("invoice_number") or "-"
        inv_date = fmt_date(inv.get("date"))
        inv_time = self._invoice_time(inv)
        cashier = (str(inv.get("sales_rep") or "").strip()) or "مدير النظام"
        customer = inv.get("display_customer_name") or inv.get("customer_name") or "عميل نقدي"
        payment_type = str(inv.get("payment_type") or "").strip() or "نقدي"
        totals = self._totals(inv)
        lines = inv.get("lines") or []

        currency = self.CURRENCY

        def money(value) -> str:
            """Amount and currency kept on one line (the space is non-breaking)."""
            return "%s\u00a0%s" % (fmt_money_exact(value), currency)

        writer = _ReceiptWriter(doc, base_pt)
        writer.cursor.beginEditBlock()

        # 1. Shop header, framed
        header_lines = [{
            "text": rtl_safe(shop_name),
            "align": Qt.AlignHCenter,
            "bold": True,
            "size": base_pt + (2.0 if compact else 2.5),
        }]
        if shop_address:
            header_lines.append({
                "text": rtl_safe(shop_address),
                "align": Qt.AlignHCenter,
                "size": base_pt - 1.0,
                "top": 1.0,
            })
        if shop_phone:
            header_lines.append({
                "text": rtl_safe(shop_phone),
                "align": Qt.AlignHCenter,
                "size": base_pt - 1.0,
            })
        writer.box(header_lines, padding=2.2, top=0.0, bottom=2.5)

        # 2. Invoice block: label on the right, value on the left
        invoice_rows = [
            ["رقم الفاتورة", rtl_safe(inv_no)],
            ["التاريخ", rtl_safe(inv_date)],
        ]
        if inv_time:
            invoice_rows.append(["الوقت", rtl_safe(inv_time)])
        invoice_rows.append(["الكاشير", rtl_safe(cashier)])
        invoice_rows.append(["العميل", rtl_safe(customer)])
        writer.grid_table(
            invoice_rows,
            widths=[40, 60],
            aligns=[Qt.AlignRight, Qt.AlignLeft],
            size=base_pt - 0.2,
        )

        # 3. Items: a ruled table, every number inside its own column
        item_cells = []
        for line in lines:
            name, qty, price, line_total = self._line_values(line)
            item_cells.append([
                rtl_safe(name),
                fmt_qty(qty),
                fmt_money_exact(price),
                fmt_money_exact(line_total),
            ])
        item_header = ["الصنف", "كمية", "سعر", "إجمالي"]
        item_size, item_widths = self._fit_columns(
            available_pt,
            [[row[1] for row in item_cells],
             [row[2] for row in item_cells],
             [row[3] for row in item_cells]],
            header=item_header,
            start_size=base_pt - (0.4 if compact else 0.6),
            min_size=4.4 if compact else 5.2,
            flexible_min_share=0.34 if compact else 0.38,
            safety=1.10,
            header_drop=1.2 if compact else 0.8,
        )
        writer.grid_table(
            item_cells,
            widths=item_widths,
            aligns=[Qt.AlignRight, Qt.AlignLeft, Qt.AlignLeft, Qt.AlignLeft],
            header=item_header,
            size=item_size,
            header_size=item_size - (1.2 if compact else 0.8),
            padding=1.4,
            block_bottom=round(item_size * 0.55, 2),
        )

        # 4. Totals, set apart in their own box
        has_returns = totals["returned_total"] > 0.001
        total_rows = [["الإجمالي", money(totals["subtotal"])]]
        if totals["discount"] > 0.001:
            total_rows.append(["الخصم", money(totals["discount"])])
        if totals.get("tax", 0.0) > 0.001:
            total_rows.append(["الضريبة", money(totals["tax"])])
        total_rows.append(["الصافي", money(totals["total"])])
        net_index = len(total_rows) - 1
        if has_returns:
            total_rows.append(["المرتجعات", money(totals["returned_total"])])
        if totals["credit_applied"] > 0.001:
            total_rows.append(["رصيد العميل", money(totals["credit_applied"])])

        # 5. Payment and change, its own box
        payment_rows = [
            ["الدفع", rtl_safe(payment_type)],
            ["المدفوع", money(totals["paid"])],
        ]
        # Change or balance due is worked out from what the receipt itself prints
        # (paid + credit against the net), so the row can never contradict the totals.
        balance = round(
            totals["total"] - (totals["paid"] + totals["credit_applied"]), 2
        )
        if balance < -0.005:
            payment_rows.append(["الباقي للعميل", money(abs(balance))])
        elif balance > 0.005:
            payment_rows.append(["المتبقي عليه", money(balance)])
        else:
            payment_rows.append(["الباقي للعميل", money(0.0)])

        # Both money boxes share one fit so their columns line up with each other.
        money_texts = [row[1] for row in total_rows + payment_rows]
        money_size, money_widths = self._fit_columns(
            available_pt,
            [money_texts],
            header=None,
            start_size=base_pt - 0.2,
            min_size=4.6 if compact else 5.6,
            flexible_min_share=0.38,
            safety=1.06,
            bold_fixed_texts=[money(totals["total"])],
        )
        writer.grid_table(
            total_rows,
            widths=money_widths,
            aligns=[Qt.AlignRight, Qt.AlignLeft],
            bold_rows=(net_index,),
            thick_top_rows=(net_index,),
            size=money_size,
        )
        writer.grid_table(
            payment_rows,
            widths=money_widths,
            aligns=[Qt.AlignRight, Qt.AlignLeft],
            size=money_size,
            bottom=1.5,
        )

        # 6. Footer: thank-you line, phone, invoice number
        writer.rule(dashed=True, top=1.5, bottom=1.0)
        writer.paragraph(rtl_safe(footer), align=Qt.AlignHCenter, bold=True,
                         size=base_pt - 0.4, top=0.5)
        if shop_phone:
            writer.paragraph(rtl_safe(shop_phone), align=Qt.AlignHCenter,
                             size=base_pt - 1.2)
        writer.paragraph(rtl_safe(str(inv_no)), align=Qt.AlignHCenter,
                         size=base_pt - 1.8, top=0.5)

        writer.cursor.endEditBlock()

        if printer is not None and QPrinter is not None:
            doc.setPageSize(printer.pageRect(QPrinter.Point).size())
        return doc

    # ------------------------------------------------------------------ #
    # Printer / printing
    # ------------------------------------------------------------------ #
    def create_printer(self, paper: str = None):
        """A QPrinter whose page is the chosen roll width, ready for printing."""
        if QPrinter is None:
            raise RuntimeError("QtPrintSupport is not available in this PySide6 build.")
        paper = paper or self.paper_width()
        width = self.PAPER_WIDTHS_MM.get(paper, 80.0)

        printer = QPrinter(QPrinter.HighResolution)
        name = self.printer_name()
        if name:
            try:
                printer.setPrinterName(name)
            except Exception:
                pass

        page_size = QPageSize(
            QSizeF(width, self.PAGE_HEIGHT_MM),
            QPageSize.Millimeter,
            f"Receipt {paper}mm",
            QPageSize.ExactMatch,
        )
        margin = self.margin_mm(paper)
        layout = QPageLayout(
            page_size,
            QPageLayout.Portrait,
            QMarginsF(margin, margin, margin, margin),
            QPageLayout.Millimeter,
        )
        printer.setPageLayout(layout)
        return printer

    def print_receipt(self, inv: dict, printer=None, paper: str = None) -> bool:
        paper = paper or self.paper_width()
        printer = printer or self.create_printer(paper)
        doc = self.build_document(inv, paper, printer=printer)
        doc.print_(printer)
        return True

    def export_pdf(self, inv: dict, pdf_path: str, paper: str = None) -> bool:
        paper = paper or self.paper_width()
        printer = self.create_printer(paper)
        printer.setOutputFormat(QPrinter.PdfFormat)
        printer.setOutputFileName(pdf_path)
        doc = self.build_document(inv, paper, printer=printer)
        doc.print_(printer)
        return os.path.exists(pdf_path) and os.path.getsize(pdf_path) > 0

    # ------------------------------------------------------------------ #
    # Preview
    # ------------------------------------------------------------------ #
    def render_preview_pages(self, inv: dict, paper: str = None, zoom: float = 1.0) -> list:
        """
        Renders the receipt exactly as it will be printed and returns one QImage per page.
        The page is re-rendered from the PDF at the requested zoom, so zooming stays crisp
        instead of stretching a bitmap.
        """
        paper = paper or self.paper_width()
        zoom = max(0.4, min(4.0, float(zoom or 1.0)))
        images = []
        tmp_path = os.path.join(
            tempfile.gettempdir(),
            f"agri_receipt_{os.getpid()}_"
            f"{abs(hash((str(inv.get('id')), paper, str(inv.get('invoice_number')))))}.pdf",
        )
        try:
            if self.export_pdf(inv, tmp_path, paper):
                try:
                    from PySide6.QtPdf import QPdfDocument

                    pdf = QPdfDocument()
                    pdf.load(tmp_path)
                    for page_index in range(pdf.pageCount()):
                        point_size = pdf.pagePointSize(page_index)
                        width_px = max(140, int(point_size.width() * 2.2 * zoom))
                        height_px = max(200, int(point_size.height() * 2.2 * zoom))
                        image = pdf.render(page_index, QSize(width_px, height_px))
                        if not image.isNull():
                            images.append(image)
                except Exception:
                    images = []
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

        if not images:
            images = [self._paint_document_preview(inv, paper, zoom)]
        return [self._trim_bottom(self._flatten_on_white(img)) for img in images]

    @staticmethod
    def _flatten_on_white(image: QImage) -> QImage:
        """Composites the rendered page on white paper so preview and trim are reliable."""
        if image.isNull():
            return image
        canvas = QImage(image.width(), image.height(), QImage.Format_RGB32)
        canvas.fill(QColor(255, 255, 255))
        painter = QPainter(canvas)
        try:
            painter.drawImage(0, 0, image)
        finally:
            painter.end()
        return canvas

    @staticmethod
    def _trim_bottom(image: QImage, pad: int = 10) -> QImage:
        """Cuts the unused white tail so the preview looks like the paper that comes out."""
        if image.isNull():
            return image
        width, height = image.width(), image.height()
        if width <= 0 or height <= 0:
            return image
        try:
            data = bytes(image.constBits())
            bytes_per_line = image.bytesPerLine()
            row_bytes = width * 4
            last_ink = 0
            for y in range(height - 1, -1, -1):
                start = y * bytes_per_line
                row = data[start:start + row_bytes]
                if row.count(0xFF) != len(row):
                    last_ink = y
                    break
            new_height = min(height, last_ink + pad)
            if new_height < 20:
                return image
            return image.copy(0, 0, width, new_height)
        except Exception:
            return image

    def _paint_document_preview(self, inv: dict, paper: str, zoom: float = 1.0) -> QImage:
        printer = self.create_printer(paper)
        page_rect = printer.pageRect(QPrinter.Point)
        doc = self.build_document(inv, paper)
        doc.setPageSize(QSizeF(page_rect.width(), page_rect.height()))
        pages = max(1, doc.pageCount())
        scale = 2.4 * zoom
        width_px = max(140, int(page_rect.width() * scale))
        height_px = max(200, int(page_rect.height() * scale))
        image = QImage(width_px, height_px * pages, QImage.Format_RGB32)
        image.fill(QColor(255, 255, 255))
        painter = QPainter(image)
        try:
            painter.scale(scale, scale)
            for page_index in range(pages):
                painter.save()
                painter.translate(0, page_index * page_rect.height())
                doc.drawContents(
                    painter,
                    QRectF(0, page_index * page_rect.height(), page_rect.width(), page_rect.height()),
                )
                painter.restore()
        finally:
            painter.end()
        return image

    # ------------------------------------------------------------------ #
    # Sample data (used by the settings screen test button)
    # ------------------------------------------------------------------ #
    def sample_invoice(self) -> dict:
        return {
            "id": 0,
            "invoice_number": "SAMPLE-1001",
            "date": "2026-01-01",
            "display_time": "12:30:00",
            "display_customer_name": "عميل نقدي",
            "sales_rep": "مدير النظام",
            "subtotal": 240.0,
            "discount": 10.0,
            "total": 230.0,
            "paid_amount": 200.0,
            "remaining_amount": 30.0,
            "returned_total": 0.0,
            "credit_applied": 0.0,
            "notes": "",
            "lines": [
                {"product_name": "سماد يوريا 46% - شيكارة 50 كجم", "quantity": 2,
                 "unit_price": 95.0, "total_price": 190.0},
                {"product_name": "مبيد حشري 250 مل", "quantity": 1,
                 "unit_price": 50.0, "total_price": 50.0},
            ],
        }
