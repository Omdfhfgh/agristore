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
            رصيد سابق، إجمالي المستحق (bold)، المدفوع، المتبقي / المتبقي على العميل /
            رصيد دائن للعميل   (رصيد سابق وإجمالي المستحق يظهران فقط لو على العميل فلوس قديمة)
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
from services.invoice_balance_service import (
    GRAND_TOTAL_LABEL,
    PREVIOUS_BALANCE_LABEL,
    REMAINING_ON_CUSTOMER_LABEL,
    totals_with_previous,
)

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
    """Appends RTL paragraphs, dashed rules and mirrored tables to a document."""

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

    # -- content -------------------------------------------------------
    def paragraph(self, text="", align=Qt.AlignRight, bold=False, size=None,
                  top=0.0, bottom=0.0):
        self._start_block(self._block_format(align, top, bottom))
        if text:
            self.cursor.insertText(text, self._char_format(bold, size))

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

    def table(self, rows, widths, aligns, header=None, bold_rows=(), size=None,
              top=0.5, bottom=0.5):
        """
        rows      : list of lists of str (a None cell is left empty)
        widths    : percentage widths, first entry = rightmost column
        aligns    : Qt alignment per column, first entry = rightmost column
        bold_rows : indexes of rows to render bold
        """
        column_count = len(widths)
        total_rows = len(rows) + (1 if header else 0)

        fmt = QTextTableFormat()
        fmt.setLayoutDirection(Qt.RightToLeft)
        fmt.setWidth(QTextLength(QTextLength.PercentageLength, 100))
        fmt.setBorder(0)
        fmt.setBorderStyle(QTextFrameFormat.BorderStyle_None)
        fmt.setCellPadding(0.8)
        fmt.setCellSpacing(0)
        fmt.setTopMargin(top)
        fmt.setBottomMargin(bottom)
        fmt.setColumnWidthConstraints(
            [QTextLength(QTextLength.PercentageLength, float(w)) for w in widths]
        )

        table = self.cursor.insertTable(total_rows, column_count, fmt)
        self._first = False

        offset = 0
        if header:
            for col, label in enumerate(header):
                self._fill_cell(table, 0, col, label, aligns[col], bold=True, size=size)
            offset = 1

        for r, row in enumerate(rows, start=offset):
            is_bold = (r - offset) in bold_rows
            for col, value in enumerate(row):
                if value is None:
                    continue
                self._fill_cell(table, r, col, value, aligns[col], bold=is_bold, size=size)

        self._after_table()
        return table

    def _fill_cell(self, table, row, col, text, align, bold=False, size=None):
        cell = table.cellAt(row, col)
        cursor = cell.firstCursorPosition()
        cursor.setBlockFormat(self._block_format(align))
        cursor.insertText(str(text), self._char_format(bold, size))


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
    def _twelve_hour(value) -> str:
        """19:49:59 -> 07:49:59 م ; 00:15 -> 12:15 ص ; anything else is left alone."""
        text = str(value or "").strip()
        match = re.match(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$", text)
        if not match:
            return text
        hour = int(match.group(1))
        suffix = "ص" if hour < 12 else "م"
        hour12 = hour % 12 or 12
        rest = match.group(2)
        if match.group(3):
            rest = f"{rest}:{match.group(3)}"
        return f"{hour12:02d}:{rest} {suffix}"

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
        }

    @staticmethod
    def _line_values(line: dict):
        """(name, qty_after_returns, unit_price, line_total) for one invoice line."""
        name = line.get("product_name") or line.get("name") or "-"
        qty = float(line.get("display_quantity", line.get("quantity") or 0.0) or 0.0)
        price = line.get("unit_price")
        if price is None:
            price = line.get("unit_cost")
        price = float(price or 0.0)
        line_total = line.get("display_total_price", line.get("total_price"))
        if line_total is None:
            line_total = line.get("total_cost")
        if line_total is None:
            line_total = qty * price
        return name, qty, price, float(line_total or 0.0)

    # ------------------------------------------------------------------ #
    # Document
    # ------------------------------------------------------------------ #
    def build_document(self, inv: dict, paper: str = None, printer=None) -> QTextDocument:
        paper = paper or self.paper_width()
        compact = paper == self.PAPER_58
        base_pt = self._base_point_size(paper)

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
        inv_time = self._twelve_hour(self._invoice_time(inv))
        cashier = str(inv.get("sales_rep") or "").strip()
        # A purchase invoice prints the same receipt with the supplier as the party.
        is_purchase = bool(inv.get("supplier_id") or inv.get("supplier_name")) and not (
            inv.get("customer_name") or inv.get("display_customer_name")
        )
        if is_purchase:
            party_label = "المورد"
            party_name = inv.get("supplier_name") or "مورد"
        else:
            party_label = "العميل"
            party_name = (
                inv.get("display_customer_name") or inv.get("customer_name") or "عميل نقدي"
            )
        totals = self._totals(inv)
        lines = inv.get("lines") or []

        writer = _ReceiptWriter(doc, base_pt)
        writer.cursor.beginEditBlock()

        # 1. Shop header
        writer.paragraph(rtl_safe(shop_name), align=Qt.AlignHCenter, bold=True,
                         size=base_pt + 3.0, bottom=0.5)
        if shop_address:
            writer.paragraph(rtl_safe(shop_address), align=Qt.AlignHCenter, size=base_pt - 1.0)
        if shop_phone:
            writer.paragraph(rtl_safe(shop_phone), align=Qt.AlignHCenter, size=base_pt - 1.0)
        writer.rule(top=2.0, bottom=2.0)

        # 2. Invoice block: label on the right, value on the left
        invoice_rows = [
            ["رقم الفاتورة", rtl_safe(inv_no)],
            ["التاريخ", rtl_safe(inv_date)],
        ]
        if inv_time:
            invoice_rows.append(["الوقت", rtl_safe(inv_time)])
        if cashier:
            invoice_rows.append(["الكاشير", rtl_safe(cashier)])
        invoice_rows.append([party_label, rtl_safe(party_name)])
        writer.table(
            invoice_rows,
            widths=[42, 58],
            aligns=[Qt.AlignRight, Qt.AlignLeft],
            size=base_pt,
        )
        writer.rule(top=2.0, bottom=2.0)

        # 3. Items, numbers under their own header columns
        if compact:
            item_rows = []
            bold_rows = []
            for line in lines:
                name, qty, price, line_total = self._line_values(line)
                item_rows.append([rtl_safe(name), fmt_money(line_total)])
                item_rows.append([f"{fmt_qty(qty)} × {fmt_money(price)}", None])
            writer.table(
                item_rows,
                widths=[60, 40],
                aligns=[Qt.AlignRight, Qt.AlignLeft],
                header=["الصنف", "إجمالي"],
                size=base_pt - 0.5,
            )
        else:
            item_rows = []
            for line in lines:
                name, qty, price, line_total = self._line_values(line)
                item_rows.append([
                    rtl_safe(name),
                    fmt_qty(qty),
                    fmt_money(price),
                    fmt_money(line_total),
                ])
            writer.table(
                item_rows,
                widths=[46, 14, 16, 24],
                aligns=[Qt.AlignRight, Qt.AlignCenter, Qt.AlignCenter, Qt.AlignLeft],
                header=["الصنف", "كمية", "سعر", "إجمالي"],
                size=base_pt - 0.6,
            )
        writer.rule(top=2.0, bottom=2.0)

        # 4. Totals
        has_returns = totals["returned_total"] > 0.001
        net_label = "صافي الفاتورة بعد المرتجعات" if has_returns else "صافي الفاتورة"
        total_rows = [["الإجمالي", f"{fmt_money(totals['subtotal'])} {self.CURRENCY}"]]
        if totals["discount"] > 0.001:
            total_rows.append(["الخصم", f"{fmt_money(totals['discount'])} {self.CURRENCY}"])
        total_rows.append([net_label, f"{fmt_money(totals['total'])} {self.CURRENCY}"])
        if has_returns:
            total_rows.append(
                ["إجمالي المرتجعات", f"{fmt_money(totals['returned_total'])} {self.CURRENCY}"]
            )
        if totals["credit_applied"] > 0.001:
            total_rows.append(
                ["خصم من رصيد العميل", f"{fmt_money(totals['credit_applied'])} {self.CURRENCY}"]
            )
        # The old money the customer still owes from before this invoice, folded into
        # one final total. Same figures as the A4 invoice, from
        # services/invoice_balance_service.py. Nothing prints when it is zero.
        balance = totals_with_previous(inv)
        bold_rows = [1 + (1 if totals["discount"] > 0.001 else 0)]
        if balance["show"]:
            total_rows.append(
                [PREVIOUS_BALANCE_LABEL, f"{fmt_money(balance['previous'])} {self.CURRENCY}"]
            )
            bold_rows.append(len(total_rows) - 1)
            total_rows.append(
                [GRAND_TOTAL_LABEL, f"{fmt_money(balance['grand_total'])} {self.CURRENCY}"]
            )
            bold_rows.append(len(total_rows) - 1)

        total_rows.append(["المدفوع", f"{fmt_money(totals['paid'])} {self.CURRENCY}"])
        if balance["show"]:
            owed = balance["remaining_on_customer"]
            if owed < -0.005:
                total_rows.append(
                    ["رصيد دائن للعميل", f"{fmt_money(abs(owed))} {self.CURRENCY}"]
                )
            else:
                total_rows.append(
                    [REMAINING_ON_CUSTOMER_LABEL, f"{fmt_money(max(0.0, owed))} {self.CURRENCY}"]
                )
        elif totals["remaining"] < -0.005:
            total_rows.append(
                ["رصيد دائن للعميل", f"{fmt_money(abs(totals['remaining']))} {self.CURRENCY}"]
            )
        else:
            total_rows.append(["المتبقي", f"{fmt_money(max(0.0, totals['remaining']))} {self.CURRENCY}"])

        writer.table(
            total_rows,
            widths=[54, 46],
            aligns=[Qt.AlignRight, Qt.AlignLeft],
            bold_rows=tuple(bold_rows),
            size=base_pt - 0.4,
        )
        writer.rule(top=2.0, bottom=2.0)

        # 5. Footer + the invoice number repeated in small type
        writer.paragraph(rtl_safe(footer), align=Qt.AlignHCenter, size=base_pt - 0.6, top=1.0)
        writer.paragraph(rtl_safe(str(inv_no)), align=Qt.AlignHCenter, size=base_pt - 1.8, top=0.5)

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
