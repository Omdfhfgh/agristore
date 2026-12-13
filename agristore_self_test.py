"""Build self-test for AgriStore (المخزن).

Run from the repository root, with the pinned dependencies installed:

    python agristore_self_test.py --source-only --out <directory>

or inside a frozen build (this is what the Windows CI runs after PyInstaller):

    AgriStore.exe --self-test

It proves the three things a build can silently get wrong:

1. QtWebEngine is really available, so the A4 invoice renders through the HTML
   template instead of the plain QTextDocument fallback that runs to two pages.
2. A real sales invoice renders to a single A4 page.
3. The program starts from a directory whose name has spaces and Arabic letters
   (the CI copies the built folder into such a path before running this).

Nothing here opens a business screen, reads a license or touches the user's
data: the database path is taken from AGRISTORE_DB_PATH, and the CI points it
at a throw-away directory.
"""
from __future__ import annotations

import json
import os
import sys
import traceback

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))


def _output_dir() -> str:
    out = os.environ.get("AGRISTORE_SELF_TEST_OUT", "").strip()
    if not out:
        out = os.path.join(os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else ROOT_DIR,
                           "self-test-output")
    os.makedirs(out, exist_ok=True)
    return out


def _sample_invoice() -> dict:
    return {
        "invoice_number": "TEST-0001",
        "date": "13/12/2026",
        "display_time": "10:30:00",
        "customer_name": "عميل تجربة البناء",
        "customer_phone": "01000000000",
        "customer_address": "كفر الشيخ",
        "payment_type": "cash",
        "status": "paid",
        "subtotal": 300.0,
        "discount": 0.0,
        "total": 300.0,
        "paid_amount": 300.0,
        "remaining_amount": 0.0,
        "notes": "فاتورة اختبار تلقائي للبناء",
        "lines": [
            {
                "product_name": "مبيد حشري تجريبي 250 مل",
                "name": "مبيد حشري تجريبي 250 مل",
                "unit_name": "عبوة",
                "quantity": 2,
                "unit_price": 150.0,
                "total_price": 300.0,
                "discount": 0.0,
            }
        ],
    }


def run_self_test(source_only: bool = False) -> int:
    out_dir = _output_dir()
    result: dict = {
        "ok": False,
        "mode": "source" if source_only else "frozen",
        "frozen": bool(getattr(sys, "frozen", False)),
        "python": sys.version.split()[0],
        "exe_dir": os.path.dirname(os.path.abspath(sys.executable)),
        "cwd": os.getcwd(),
        "webengine_available": False,
        "pages": 0,
        "checks": [],
    }

    def check(name: str, passed: bool, detail: str = "") -> None:
        result["checks"].append({"check": name, "passed": bool(passed), "detail": detail})

    try:
        if ROOT_DIR not in sys.path:
            sys.path.insert(0, ROOT_DIR)

        os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")

        from PySide6.QtWidgets import QApplication, QDialog
        from PySide6.QtPdf import QPdfDocument
        from PySide6.QtGui import QIcon

        app = QApplication.instance() or QApplication([sys.executable, "AgriStore"])

        # Same two lines app/main.py runs before any window exists.
        from utils.icon_loader import get_app_icon

        app_icon = get_app_icon()
        app.setWindowIcon(app_icon)

        ico_path = os.path.join(ROOT_DIR, "assets", "app_icon.ico")
        if not os.path.exists(ico_path) and getattr(sys, "frozen", False):
            ico_path = os.path.join(getattr(sys, "_MEIPASS", ""), "assets", "app_icon.ico")
        result["app_icon_ico"] = ico_path

        window_icon = QApplication.windowIcon()
        check("the application has a window icon", not window_icon.isNull(),
              "size: %s" % window_icon.availableSizes())
        if os.path.exists(ico_path):
            from_ico = QIcon(ico_path).pixmap(32, 32).toImage()
            from_app = window_icon.pixmap(32, 32).toImage()
            same = (not from_ico.isNull()) and from_ico == from_app
            check("the window icon is the .ico, pixel for pixel at 32px", same,
                  "ico: %dx%d, app: %dx%d" % (from_ico.width(), from_ico.height(),
                                              from_app.width(), from_app.height()))
            sizes = sorted({(s.width(), s.height()) for s in QIcon(ico_path).availableSizes()})
            result["ico_sizes"] = sizes
            check("the .ico carries every Windows size", len(sizes) >= 5, str(sizes))
        else:
            check("the .ico is in the build", False, "not found at " + ico_path)

        probe_dialog = QDialog()
        inherited = probe_dialog.windowIcon()
        check("dialogs inherit the icon instead of the default Qt one",
              (not inherited.isNull()) and inherited.pixmap(32, 32).toImage() == QApplication.windowIcon().pixmap(32, 32).toImage(),
              "dialog icon: %s" % inherited.availableSizes())
        probe_dialog.deleteLater()

        from services import invoice_render_service

        result["webengine_available"] = bool(invoice_render_service.WEBENGINE_AVAILABLE)
        check("QtWebEngine importable", invoice_render_service.WEBENGINE_AVAILABLE,
              "invoice_render_service.WEBENGINE_AVAILABLE is %s" % invoice_render_service.WEBENGINE_AVAILABLE)

        service = invoice_render_service.InvoiceRenderService()
        html = service.render_sales_invoice(_sample_invoice())
        check("invoice HTML rendered", bool(html) and "TEST-0001" in html, "%d characters" % len(html or ""))
        check("date formatted dd/mm/yyyy", "13/12/2026" in (html or ""), "")

        pdf_path = os.path.join(out_dir, "invoice-a4.pdf")
        if os.path.exists(pdf_path):
            os.remove(pdf_path)
        exported = service.export_pdf_file(html, pdf_path)
        pdf_size = os.path.getsize(pdf_path) if os.path.exists(pdf_path) else 0
        check("A4 PDF exported", exported and pdf_size > 1000, "%s (%d bytes)" % (pdf_path, pdf_size))
        result["pdf"] = pdf_path
        result["pdf_bytes"] = pdf_size

        pages = 0
        if pdf_size:
            import time

            doc = QPdfDocument()
            doc.load(pdf_path)
            deadline = time.time() + 15
            while doc.status() != QPdfDocument.Status.Ready and time.time() < deadline:
                app.processEvents()
                time.sleep(0.05)
            pages = doc.pageCount() if doc.status() == QPdfDocument.Status.Ready else 0
            try:
                producer = doc.metaData(QPdfDocument.MetaDataField.Producer) or ""
            except Exception:
                producer = ""
            result["pdf_producer"] = producer
            if producer:
                check("A4 PDF came from Chromium, not the plain fallback", "Skia" in producer, producer)
            if pages:
                image = doc.render(0, doc.pagePointSize(0).toSize() * 2)
                png_path = os.path.join(out_dir, "invoice-a4.png")
                image.save(png_path, "PNG")
                result["png"] = png_path
        result["pages"] = pages
        check("A4 PDF is exactly one page", pages == 1, "%d page(s)" % pages)

        result["ok"] = all(item["passed"] for item in result["checks"])
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"], file=sys.stderr)

    with open(os.path.join(out_dir, "self-test.json"), "w", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(run_self_test(source_only="--source-only" in sys.argv))
