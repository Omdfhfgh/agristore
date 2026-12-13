"""
On-screen preview for thermal receipts (AgriStore / المخزن).

The preview comes from the same QPrinter + QTextDocument path that prints, and it is
re-rendered from the PDF at the current zoom level, so what is shown is what comes out of
the printer and the paper stays crisp at every zoom instead of being stretched.

Zoom: buttons in the header (- 100% +), or Ctrl + mouse wheel over the paper.
Used from the sales invoice view, the POS invoice history and the settings screen.
"""
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from services.receipt_print_service import ReceiptPrintService

try:
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    PRINTER_AVAILABLE = True
except Exception:  # pragma: no cover
    QPrintDialog = None
    QPrinter = None
    PRINTER_AVAILABLE = False


class ReceiptPreviewDialog(QDialog):
    """Shows exactly what the thermal receipt will look like, then prints it."""

    MIN_ZOOM = 0.5
    MAX_ZOOM = 3.0
    ZOOM_STEP = 0.25

    def __init__(self, invoice_data: dict, parent=None):
        super().__init__(parent)
        self.service = ReceiptPrintService()
        self.invoice = invoice_data or {}
        self.paper = self.service.paper_width()
        self.zoom = 1.0
        self._page_pixmap = QPixmap()

        inv_no = self.invoice.get("invoice_number") or ""
        self.setWindowTitle(f"معاينة الإيصال الحراري - {inv_no}" if inv_no else "معاينة الإيصال الحراري")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setModal(True)

        # Never taller than ~70% of the screen: the paper scrolls inside the dialog.
        screen = self.screen()
        available = screen.availableGeometry() if screen else None
        if available is not None:
            height = max(420, int(available.height() * 0.70))
            width = max(380, min(560, int(available.width() * 0.40)))
        else:
            height, width = 560, 460
        self.resize(width, height)
        self.setMinimumSize(340, 380)

        self._rebuild_timer = QTimer(self)
        self._rebuild_timer.setSingleShot(True)
        self._rebuild_timer.setInterval(140)
        self._rebuild_timer.timeout.connect(self._render_pages)

        self._build_ui()
        self._render_pages()

    # ------------------------------------------------------------------ #
    # UI
    # ------------------------------------------------------------------ #
    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # Header: title + zoom controls
        header = QFrame(self)
        header.setStyleSheet("QFrame { background-color: #1685E5; border-radius: 4px; }")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(8, 4, 8, 4)
        header_layout.setSpacing(6)

        lbl_title = QLabel("🧾 معاينة الإيصال الحراري")
        lbl_title.setStyleSheet("background: transparent; border: none; color: #ffffff; font-size: 10pt; font-weight: bold;")
        header_layout.addWidget(lbl_title, 1)

        self.btn_zoom_out = self._zoom_button("−", self.zoom_out)
        self.lbl_zoom = QLabel("التكبير 100%")
        self.lbl_zoom.setFixedWidth(104)
        self.lbl_zoom.setAlignment(Qt.AlignCenter)
        self.lbl_zoom.setStyleSheet(
            "background: transparent; border: none; color: #ffffff; font-size: 9pt; font-weight: bold;"
        )
        self.btn_zoom_in = self._zoom_button("+", self.zoom_in)
        self.btn_zoom_reset = self._zoom_button("100%", self.zoom_reset)

        header_layout.addWidget(self.btn_zoom_out)
        header_layout.addWidget(self.lbl_zoom)
        header_layout.addWidget(self.btn_zoom_in)
        header_layout.addWidget(self.btn_zoom_reset)
        layout.addWidget(header)

        # Paper controls
        controls = QHBoxLayout()
        controls.setSpacing(8)

        lbl_paper = QLabel("مقاس الورق:")
        lbl_paper.setStyleSheet("font-weight: bold; color: #0f172a;")
        controls.addWidget(lbl_paper)

        self.cmb_paper = QComboBox()
        self.cmb_paper.addItem("58 مم", "58")
        self.cmb_paper.addItem("80 مم", "80")
        index = self.cmb_paper.findData(self.paper)
        self.cmb_paper.setCurrentIndex(index if index >= 0 else 1)
        self.cmb_paper.setFixedHeight(26)
        self.cmb_paper.currentIndexChanged.connect(self._on_paper_changed)
        controls.addWidget(self.cmb_paper)

        self.lbl_printer = QLabel()
        self.lbl_printer.setStyleSheet("color: #475569; font-size: 8.5pt;")
        self.lbl_printer.setWordWrap(True)
        controls.addWidget(self.lbl_printer, 1)
        layout.addLayout(controls)

        # Scrollable paper
        paper_frame = QFrame(self)
        paper_frame.setStyleSheet(
            "QFrame { background-color: #E2E8F0; border: 1px solid #CBD5E1; border-radius: 6px; }"
        )
        paper_layout = QVBoxLayout(paper_frame)
        paper_layout.setContentsMargins(6, 6, 6, 6)
        paper_layout.setSpacing(0)

        self.scroll = QScrollArea(paper_frame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setStyleSheet("background: transparent; border: none;")
        self.scroll.viewport().installEventFilter(self)

        self.paper_holder = QWidget()
        holder_layout = QVBoxLayout(self.paper_holder)
        holder_layout.setContentsMargins(0, 0, 0, 0)
        holder_layout.setAlignment(Qt.AlignHCenter | Qt.AlignTop)

        self.lbl_page = QLabel()
        self.lbl_page.setAlignment(Qt.AlignCenter)
        self.lbl_page.setStyleSheet("background-color: #FFFFFF; border: 1px solid #94A3B8;")
        holder_layout.addWidget(self.lbl_page, 0, Qt.AlignHCenter)

        self.scroll.setWidget(self.paper_holder)
        paper_layout.addWidget(self.scroll)
        layout.addWidget(paper_frame, 1)

        # Footer buttons
        footer = QHBoxLayout()
        footer.setSpacing(8)

        self.btn_print = QPushButton("🖨️ طباعة الإيصال")
        self.btn_print.setCursor(Qt.PointingHandCursor)
        self.btn_print.setMinimumHeight(32)
        self.btn_print.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-weight: bold; font-size: 9.5pt;"
            "padding: 4px 18px; border-radius: 4px; border: none;"
        )
        self.btn_print.clicked.connect(self.print_receipt)
        footer.addWidget(self.btn_print)

        self.btn_close = QPushButton("إغلاق")
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setMinimumHeight(32)
        self.btn_close.setStyleSheet(
            "background-color: #E2E8F0; color: #334155; font-weight: bold;"
            "padding: 4px 16px; border-radius: 4px; border: none;"
        )
        self.btn_close.clicked.connect(self.accept)
        footer.addWidget(self.btn_close)

        layout.addLayout(footer)

    def _zoom_button(self, text: str, handler) -> QPushButton:
        button = QPushButton(text)
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedSize(34, 24)
        button.setStyleSheet(
            "QPushButton { background-color: rgba(255,255,255,0.18); color: #ffffff;"
            " border: 1px solid rgba(255,255,255,0.45); border-radius: 4px;"
            " font-size: 9pt; font-weight: bold; }"
            "QPushButton:hover { background-color: rgba(255,255,255,0.32); }"
        )
        button.clicked.connect(handler)
        return button

    # ------------------------------------------------------------------ #
    # Zoom
    # ------------------------------------------------------------------ #
    def _apply_zoom(self, value: float):
        value = max(self.MIN_ZOOM, min(self.MAX_ZOOM, round(value, 2)))
        if abs(value - self.zoom) < 1e-6:
            return
        self.zoom = value
        self.lbl_zoom.setText(f"التكبير \u200e{int(round(self.zoom * 100))}%\u200e")
        # Re-render from the PDF at the new zoom so the paper stays sharp.
        self._rebuild_timer.start()

    def zoom_in(self):
        self._apply_zoom(self.zoom + self.ZOOM_STEP)

    def zoom_out(self):
        self._apply_zoom(self.zoom - self.ZOOM_STEP)

    def zoom_reset(self):
        self._apply_zoom(1.0)

    def eventFilter(self, obj, event):
        if obj is self.scroll.viewport() and event.type() == QEvent.Wheel:
            if event.modifiers() & Qt.ControlModifier:
                delta = event.angleDelta().y()
                if delta:
                    self._apply_zoom(self.zoom + (self.ZOOM_STEP if delta > 0 else -self.ZOOM_STEP))
                return True
        return super().eventFilter(obj, event)

    # ------------------------------------------------------------------ #
    # Rendering
    # ------------------------------------------------------------------ #
    def _printer_caption(self) -> str:
        name = self.service.printer_name()
        if name:
            return f"الطابعة: {name}"
        return "الطابعة: الافتراضية في ويندوز"

    def _on_paper_changed(self, _index: int):
        paper = self.cmb_paper.currentData()
        if not paper or paper == self.paper:
            return
        self.paper = paper
        self.service.set_paper_width(paper)  # same setting the settings screen writes
        self._render_pages()

    def _render_pages(self):
        self.lbl_printer.setText(self._printer_caption())
        self.lbl_zoom.setText(f"التكبير \u200e{int(round(self.zoom * 100))}%\u200e")
        try:
            pages = self.service.render_preview_pages(self.invoice, self.paper, zoom=self.zoom)
        except Exception as exc:  # pragma: no cover - depends on the machine
            self.lbl_page.setText(f"تعذر رسم المعاينة:\n{exc}")
            self.lbl_page.setPixmap(QPixmap())
            self.btn_print.setEnabled(False)
            return

        if not pages:
            self.lbl_page.setText("لا توجد معاينة متاحة.")
            return

        pixmaps = [QPixmap.fromImage(image) for image in pages]
        if len(pixmaps) == 1:
            combined = pixmaps[0]
        else:
            gap = 10
            width = max(p.width() for p in pixmaps)
            height = sum(p.height() for p in pixmaps) + gap * (len(pixmaps) - 1)
            combined = QPixmap(width, height)
            combined.fill(QColor(255, 255, 255))
            from PySide6.QtGui import QPainter

            painter = QPainter(combined)
            y = 0
            for p in pixmaps:
                painter.drawPixmap(0, y, p)
                y += p.height() + gap
            painter.end()

        self._page_pixmap = combined
        self._fit_to_width()

    def _fit_to_width(self):
        """Shows the rendered page at its real size, or shrinks it to fit the window."""
        if self._page_pixmap.isNull():
            return
        viewport_width = self.scroll.viewport().width()
        available = viewport_width - 6 if viewport_width > 150 else self.width() - 70
        available = max(150, available)
        # Above 100% the paper must grow and scroll; only shrink to fit at or below 100%.
        if self.zoom > 1.0:
            shown = self._page_pixmap
        elif self._page_pixmap.width() > available:
            shown = self._page_pixmap.scaledToWidth(available, Qt.SmoothTransformation)
        else:
            shown = self._page_pixmap
        self.lbl_page.setPixmap(shown)
        self.lbl_page.setFixedSize(shown.size())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_to_width()

    # ------------------------------------------------------------------ #
    def print_receipt(self):
        if not PRINTER_AVAILABLE:
            QMessageBox.critical(self, "خطأ في الطباعة", "دعم الطباعة غير متاح في هذه النسخة من PySide6.")
            return
        try:
            printer = self.service.create_printer(self.paper)
            dialog = QPrintDialog(printer, self)
            dialog.setWindowTitle("طباعة الإيصال الحراري")
            if dialog.exec() != QPrintDialog.Accepted:
                return
            self.service.print_receipt(self.invoice, printer=printer, paper=self.paper)
        except Exception as exc:
            QMessageBox.critical(self, "خطأ في الطباعة", f"تعذر إتمام عملية الطباعة:\n{exc}")
