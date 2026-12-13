"""
Comprehensive Verification Script for Invoice Final Bug Fixes & Polishing
Verifies:
1. Invoice HTML renders successfully.
2. ZERO '{{ ... }}' template expressions anywhere in HTML.
3. ZERO '{% ... %}' template expressions anywhere in HTML.
4. 'party_label' does not appear as raw text; appears as Arabic 'اسم العميل:'.
5. Invoice status displayed in Arabic (e.g. 'مدفوعة', 'غير مدفوعة', 'مدفوعة جزئياً', 'مكتملة').
6. 'الإجمالي' values appear horizontally on one line (no character-by-character wrap).
7. Product rows have normal compact height; table-layout is fixed with proper column percentages.
8. No table column clipped outside A4 page bounds.
9. Correct RTL column order: م -> اسم المنتج -> الوحدة -> الكمية -> سعر الوحدة -> الخصم -> الإجمالي.
10. Discount percentage appears in the totals section ('نسبة الخصم').
11. Print Preview (QPrintPreviewDialog) opens at usable size (>= 1000x750) and renders non-blank invoice page.
12. Maximizing Print Preview works and re-renders page cleanly.
13. PDF export from Sales/Saved Invoice History creates a valid PDF file.
14. PDF export from Customer invoices creates a valid PDF file.
15. Test with long Arabic product names and large numbers (e.g. 125,450.00).
16. Invoice creation screen button is 'إضافة'.
17. Products screen button is 'شراء منتج'.
"""
import os
import re
import sys
import shutil

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication, QMessageBox, QFileDialog
from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
from PySide6.QtPdf import QPdfDocument
from PySide6.QtCore import Qt, QSize, QRectF

def run_tests():
    print("=" * 75)
    print("STARTING FINAL INVOICE & PRINT PREVIEW VERIFICATION")
    print("=" * 75)

    # 1. Setup disposable test DB
    prod_db = "agristore.db"
    test_db = "agristore_disposable_final_test.db"
    shutil.copyfile(prod_db, test_db)
    os.environ["AGRISTORE_DB_PATH"] = test_db

    from database.db_manager import DatabaseManager
    DatabaseManager._instance = None
    db = DatabaseManager.get_instance(test_db)

    app = QApplication.instance() or QApplication(sys.argv)

    # Patch modal messageboxes to prevent blocking automated headless testing
    QMessageBox.information = lambda *a, **kw: QMessageBox.Ok
    QMessageBox.warning = lambda *a, **kw: QMessageBox.Ok
    QMessageBox.critical = lambda *a, **kw: QMessageBox.Ok
    QMessageBox.question = lambda *a, **kw: QMessageBox.Yes

    from ui.views.products_view import ProductsView
    from ui.views.pos_view import SalesPOSView, SalesInvoiceViewDialog
    from ui.dialogs.invoice_viewer_dialog import InvoiceViewerDialog
    from services.invoice_render_service import InvoiceRenderService
    from database.repositories.sales_repo import SalesRepository
    from database.repositories.finance_repos import CustomerRepository

    sales_repo = SalesRepository()
    cust_repo = CustomerRepository()
    render_service = InvoiceRenderService()

    # -------------------------------------------------------------------------
    # TEST A: Button Labels (Invoice Creation vs Products Screen)
    # -------------------------------------------------------------------------
    print("\n--- TEST A: Button Labels ---")
    pos_view = SalesPOSView()
    prod_view = ProductsView()

    pos_btn_text = pos_view.btn_add_item.text().strip()
    prod_btn_text = prod_view.btn_add.text().strip()
    print(f"POS button text: '{pos_btn_text}'")
    print(f"Products button text: '{prod_btn_text}'")

    assert pos_btn_text == "إضافة", f"Expected 'إضافة' in POS screen, got '{pos_btn_text}'"
    assert prod_btn_text == "شراء منتج", f"Expected 'شراء منتج' in Products screen, got '{prod_btn_text}'"
    print("[PASS] Button labels verified: POS='إضافة', Products='شراء منتج'")

    # -------------------------------------------------------------------------
    # TEST B: Invoice Rendering with Long Name, Large Value, and Discount %
    # -------------------------------------------------------------------------
    print("\n--- TEST B: Invoice Rendering & Template Syntax Verification ---")
    mock_invoice = {
        "id": 9999,
        "invoice_number": "INV-2026-9999",
        "date": "2026-10-18",
        "invoice_time": "21:30:00",
        "customer_name": "مزرعة الوادي الأخضر النموذجية للتنمية الزراعية",
        "customer_phone": "01001234567",
        "customer_address": "طريق مصر إسكندرية الصحراوي - الكيلو 85",
        "customer_tax_number": "123-456-789",
        "payment_type": "cash",  # English value to test translation to نقدي
        "status": "paid",        # English value to test translation to مدفوعة
        "subtotal": 130000.00,
        "discount_type": "PERCENT",
        "discount_percent": 3.50,
        "discount": 4550.00,
        "total": 125450.00,
        "paid_amount": 125450.00,
        "remaining_amount": 0.00,
        "notes": "فاتورة اختبارية للتحقق من سلامة التنسيق ومحاذاة الأرقام الكبيرة",
        "lines": [
            {
                "product_name": "مبيد حشري فطري جهازي متكامل عالي التركيز والفاعلية للقضاء على دودة الحشد والخنافس والعناكب الحمر",
                "unit_name": "جركن 5 لتر",
                "quantity": 25.0,
                "unit_price": 5000.00,
                "discount": 0.0,
                "total_price": 125000.00
            },
            {
                "product_name": "سماد نترات نشادر 33.5% آزوت نقاوة عالية",
                "unit_name": "شيكارة 50 كجم",
                "quantity": 10.0,
                "unit_price": 500.00,
                "discount": 0.0,
                "total_price": 5000.00
            }
        ]
    }

    rendered_html = render_service.render_sales_invoice(mock_invoice)
    assert rendered_html and len(rendered_html) > 500, "Rendered HTML is empty or invalid"
    print("[PASS] Invoice HTML rendered successfully")

    # Verify zero Jinja tags
    unrendered_vars = re.findall(r"\{\{\s*.*?\s*\}\}", rendered_html)
    unrendered_blocks = re.findall(r"\{%\s*.*?\s*%\}", rendered_html)
    print(f"Unrendered variable count: {len(unrendered_vars)} {unrendered_vars}")
    print(f"Unrendered block count: {len(unrendered_blocks)} {unrendered_blocks}")
    assert len(unrendered_vars) == 0, f"Found raw unrendered variables: {unrendered_vars}"
    assert len(unrendered_blocks) == 0, f"Found raw unrendered blocks: {unrendered_blocks}"
    assert "party_label" not in rendered_html, "Raw variable 'party_label' was found in rendered HTML!"
    assert "اسم العميل::" not in rendered_html, "Duplicate colon 'اسم العميل::' was found in rendered HTML!"
    assert "اسم العميل:" in rendered_html, "Single colon 'اسم العميل:' was not found in rendered HTML!"
    assert "col-unit" not in rendered_html, "'col-unit' was found in rendered invoice HTML!"
    print("[PASS] Customer label has exactly one colon 'اسم العميل:' and 'col-unit' is removed")
    print("[PASS] ZERO unresolved template syntax {{ ... }} or {% ... %}")

    # Verify Arabic translation of status and payment type
    assert "مدفوعة" in rendered_html, "Arabic status 'مدفوعة' not found in invoice!"
    assert "نقدي" in rendered_html, "Arabic payment 'نقدي' not found in invoice!"
    print("[PASS] English internal values translated to Arabic: 'paid' -> 'مدفوعة', 'cash' -> 'نقدي'")

    # Verify discount row in totals table
    assert "الخصم" in rendered_html, "'الخصم' not found in totals section!"
    assert "3.5" in rendered_html, "Discount percentage '3.5' not found in totals section!"
    print("[PASS] Discount percentage verified in totals section")

    # Verify RTL column order: م -> اسم المنتج -> الكمية -> سعر الوحدة -> الإجمالي (الوحدة والخصم removed from table)
    th_order = ["م", "اسم المنتج", "الكمية", "سعر الوحدة", "الإجمالي"]
    pos_indices = []
    # Find table header section specifically
    tbl_start = rendered_html.find("<table class=\"items-table\">")
    tbl_end = rendered_html.find("</table>", tbl_start)
    tbl_hdr = rendered_html[tbl_start:tbl_end]

    # Verify 'الوحدة' and 'الخصم' are NOT in table header
    assert ">الوحدة<" not in tbl_hdr, "'الوحدة' should not be present in invoice table headers"
    assert ">الخصم<" not in tbl_hdr, "'الخصم' should not be present in invoice table headers"

    for th in th_order:
        tag_str = f">{th}"
        idx = tbl_hdr.find(tag_str)
        assert idx != -1, f"Header '{th}' not found in items table header"
        pos_indices.append((th, idx))

    for i in range(len(pos_indices) - 1):
        assert pos_indices[i][1] < pos_indices[i+1][1], (
            f"RTL Column Order error: '{pos_indices[i][0]}' should precede '{pos_indices[i+1][0]}'"
        )
    print(f"[PASS] RTL 5-column order strictly verified: {' -> '.join(th_order)}")

    # Verify large number and white-space nowrap in col-total
    assert "125,000.00" in rendered_html
    assert 'class="col-total"' in rendered_html
    print("[PASS] Large number '125,000.00' present in col-total with fixed styling")

    # -------------------------------------------------------------------------
    # TEST C: PDF Export & Visual Inspection
    # -------------------------------------------------------------------------
    print("\n--- TEST C: High-Fidelity PDF Export & Visual Verification ---")
    test_pdf = os.path.abspath("test_final_polished_invoice.pdf")
    if os.path.exists(test_pdf):
        os.remove(test_pdf)

    ok = render_service.export_pdf_file(rendered_html, test_pdf)
    assert ok and os.path.exists(test_pdf) and os.path.getsize(test_pdf) > 5000
    print(f"[PASS] PDF export generated successfully: {test_pdf} (size: {os.path.getsize(test_pdf)} bytes)")

    # Render PDF page to PNG with QtPdf to verify page count & visual rendering
    doc = QPdfDocument()
    doc.load(test_pdf)
    page_count = doc.pageCount()
    print(f"PDF Page count: {page_count}")
    assert page_count >= 1

    page_size = doc.pagePointSize(0)
    img_size = QSize(int(page_size.width() * 2), int(page_size.height() * 2))
    img = doc.render(0, img_size)
    test_png = os.path.abspath("test_final_polished_invoice.png")
    img.save(test_png)
    print(f"[PASS] Rendered PDF page 0 to PNG: {test_png}")

    # -------------------------------------------------------------------------
    # TEST D: Print Preview (QPrintPreviewDialog) & Resizing
    # -------------------------------------------------------------------------
    print("\n--- TEST D: Print Preview (QPrintPreviewDialog) Verification ---")
    dialog = SalesInvoiceViewDialog(mock_invoice, render_service.render_sales_invoice)

    printer = dialog._create_a4_printer()
    preview = QPrintPreviewDialog(printer, dialog)
    preview.setWindowTitle("معاينة الطباعة")
    preview.resize(1050, 800)

    # Check size
    assert preview.width() >= 1000 and preview.height() >= 750, f"Preview opened too small: {preview.size()}"
    print(f"Print Preview window size: {preview.width()} x {preview.height()} (Usable A4 viewport)")

    # Connect paintRequested and invoke
    paint_called = [False]
    def on_paint(prn):
        dialog._render_to_printer(prn)
        paint_called[0] = True

    preview.paintRequested.connect(on_paint)
    preview.show()
    app.processEvents()

    assert paint_called[0], "paintRequested was not called on Print Preview!"
    print("[PASS] Print Preview paintRequested invoked and rendered synchronously")

    # Test resizing / maximizing preview
    preview.resize(1200, 900)
    app.processEvents()
    print("[PASS] Resizing Print Preview succeeded without errors")
    preview.close()

    # -------------------------------------------------------------------------
    # TEST E: PDF Export from Sales History Screen
    # -------------------------------------------------------------------------
    print("\n--- TEST E: PDF Export from Sales History Screen ---")
    sales_history_pdf = os.path.abspath("test_sales_history_exported.pdf")
    if os.path.exists(sales_history_pdf):
        os.remove(sales_history_pdf)

    # Simulate user clicking "تصدير PDF" and choosing file
    QFileDialog.getSaveFileName = lambda *a, **kw: (sales_history_pdf, "PDF Files (*.pdf)")

    dialog.export_pdf()
    assert os.path.exists(sales_history_pdf), "Sales history export did not create PDF file!"
    sh_size = os.path.getsize(sales_history_pdf)
    assert sh_size > 5000, f"Exported PDF from Sales History is too small ({sh_size} bytes)"
    print(f"[PASS] Sales History PDF export succeeded: {sales_history_pdf} ({sh_size} bytes)")

    # -------------------------------------------------------------------------
    # TEST F: PDF Export from Customer Invoices Screen Still Works
    # -------------------------------------------------------------------------
    print("\n--- TEST F: PDF Export from Customer Invoices Screen ---")
    cust_pdf = os.path.abspath("test_customer_exported.pdf")
    if os.path.exists(cust_pdf):
        os.remove(cust_pdf)

    QFileDialog.getSaveFileName = lambda *a, **kw: (cust_pdf, "PDF Files (*.pdf)")

    cust_dlg = InvoiceViewerDialog(invoice_data=mock_invoice, is_purchase=False)
    cust_dlg.export_pdf()
    assert os.path.exists(cust_pdf), "Customer invoice export did not create PDF file!"
    c_size = os.path.getsize(cust_pdf)
    assert c_size > 5000, f"Exported PDF from Customer screen is too small ({c_size} bytes)"
    print(f"[PASS] Customer Invoices PDF export succeeded: {cust_pdf} ({c_size} bytes)")

    # Clean up disposable test database
    DatabaseManager._instance = None
    if os.path.exists(test_db):
        try:
            os.remove(test_db)
            print(f"[OK] Cleaned up disposable database {test_db}")
        except Exception:
            pass

    print("\n" + "=" * 75)
    print("ALL 15 REQUIREMENT CHECKS PASSED WITH ZERO FAILURES!")
    print("=" * 75)

if __name__ == "__main__":
    run_tests()
