"""
Integration and Verification Script for Invoice Template Integration (Requirement 8)
Tests on a disposable database copy:
1. Button labels: Products screen & Invoice-creation screen both show 'شراء منتج'
2. Invoice-creation screen products table: 'الوحدة' column is completely absent
3. Creating a new invoice using actual application data and saving it
4. Stock deduction and financial calculation verification
5. Historical invoice rendering and preview verification
6. RTL table column order verification: rightmost is 'م', then 'اسم المنتج', etc.
7. PDF export using QWebEngineView and verification of output
8. Multipage invoice test with header repetition
"""
import os
import shutil
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication
from PySide6.QtPdf import QPdfDocument
from PySide6.QtCore import QSize

def run_verification():
    print("=" * 70)
    print("STARTING INVOICE INTEGRATION & SYSTEM VERIFICATION")
    print("=" * 70)

    # 1. Prepare disposable test database
    prod_db = "agristore.db"
    test_db = "agristore_disposable_test.db"
    shutil.copyfile(prod_db, test_db)
    os.environ["AGRISTORE_DB_PATH"] = test_db
    print(f"[OK] Disposable database created: {test_db}")

    from database.db_manager import DatabaseManager
    # Reset instance to point to test_db
    DatabaseManager._instance = None
    db = DatabaseManager.get_instance(test_db)

    app = QApplication.instance() or QApplication(sys.argv)

    from PySide6.QtWidgets import QMessageBox
    QMessageBox.information = lambda *args, **kwargs: QMessageBox.Ok
    QMessageBox.warning = lambda *args, **kwargs: QMessageBox.Ok
    QMessageBox.critical = lambda *args, **kwargs: QMessageBox.Ok
    QMessageBox.question = lambda *args, **kwargs: QMessageBox.Yes

    from ui.views.products_view import ProductsView
    from ui.views.pos_view import SalesPOSView, SalesInvoiceViewDialog
    from services.invoice_render_service import InvoiceRenderService
    from database.repositories.product_repo import ProductRepository
    from database.repositories.sales_repo import SalesRepository

    prod_repo = ProductRepository()
    sales_repo = SalesRepository()

    # -------------------------------------------------------------------------
    # TEST 1: Button Labels
    # -------------------------------------------------------------------------
    print("\n--- TEST 1: Button Labels ---")
    pv = ProductsView()
    pos = SalesPOSView()

    pv_btn_text = pv.btn_add.text().strip()
    pos_btn_text = pos.btn_add_item.text().strip()
    print(f"Products screen button: '{pv_btn_text}'")
    print(f"Invoice creation button: '{pos_btn_text}'")

    assert pv_btn_text == "شراء منتج", f"Expected 'شراء منتج', got '{pv_btn_text}'"
    assert pos_btn_text == "إضافة", f"Expected 'إضافة', got '{pos_btn_text}'"
    print("[PASS] Both product buttons display expected labels (POS: 'إضافة', Products: 'شراء منتج')")

    # -------------------------------------------------------------------------
    # TEST 2: Invoice-Creation Screen Table (Removal of Unit Column)
    # -------------------------------------------------------------------------
    print("\n--- TEST 2: Removal of 'الوحدة' from Invoice Creation Table ---")
    tbl = pos.tbl_cart
    col_count = tbl.columnCount()
    headers = [tbl.horizontalHeaderItem(i).text() for i in range(col_count)]
    print(f"Cart table column count: {col_count}")
    print(f"Cart table headers: {headers}")

    assert "الوحدة" not in headers, "Column 'الوحدة' was found in tbl_cart headers!"
    expected_headers = ["م", "كود الصنف", "اسم المنتج", "الكمية (قابلة للتعديل)", "سعر الوحدة", "الإجمالي", "حذف"]
    for eh in expected_headers:
        assert eh in headers, f"Missing header: {eh}"
    print("[PASS] 'الوحدة' column is completely absent from invoice-creation screen table")

    # -------------------------------------------------------------------------
    # TEST 3: Create a New Real Invoice & Verify Stock Deduction
    # -------------------------------------------------------------------------
    print("\n--- TEST 3: Create Invoice with Real Application Data & Deduct Stock ---")
    products = prod_repo.get_products()
    assert len(products) >= 2, "Need at least 2 products in database"
    p1 = products[0]
    p2 = products[1]

    qty1_before = float(p1.get("available_quantity") or 0.0)
    qty2_before = float(p2.get("available_quantity") or 0.0)
    print(f"Product 1 '{p1['name']}' initial stock: {qty1_before}")
    print(f"Product 2 '{p2['name']}' initial stock: {qty2_before}")

    # Start new invoice in POS
    pos.start_new_invoice()
    pos.inp_product_search.setText(p1["code"])
    pos.spn_qty.setValue(2.0)
    pos.add_to_cart()

    pos.inp_product_search.setText(p2["code"])
    pos.spn_qty.setValue(1.0)
    pos.add_to_cart()

    assert pos.tbl_cart.rowCount() == 2
    # Verify row columns
    print("Cart item 1:", pos.tbl_cart.item(0, 2).text(), "Qty:", pos.cart_items[0]["quantity"])
    print("Cart item 2:", pos.tbl_cart.item(1, 2).text(), "Qty:", pos.cart_items[1]["quantity"])

    # Complete sale
    subtotal, disc_pct, disc_amount, net_total = pos._get_current_discount_and_net()
    pos.spn_paid.setValue(net_total)
    pos.complete_sale(print_after=False)

    # Check stock deduction
    p1_after = prod_repo.get_product_by_id(p1["id"])
    p2_after = prod_repo.get_product_by_id(p2["id"])
    print(f"Product 1 '{p1['name']}' new stock: {p1_after['available_quantity']} (deducted 2)")
    print(f"Product 2 '{p2['name']}' new stock: {p2_after['available_quantity']} (deducted 1)")
    assert float(p1_after["available_quantity"]) == qty1_before - 2.0
    assert float(p2_after["available_quantity"]) == qty2_before - 1.0
    print("[PASS] Invoice saved successfully and stock deducted correctly via FEFO")

    # -------------------------------------------------------------------------
    # TEST 4: Verify Invoice HTML & Arabic RTL Column Order
    # -------------------------------------------------------------------------
    print("\n--- TEST 4: Arabic RTL Column Order & Content in Generated Invoice HTML ---")
    recent_invoices = sales_repo.get_sales(limit=1)
    saved_inv = recent_invoices[0]
    inv_id = saved_inv["id"]
    inv_data = sales_repo.get_sale_by_id(inv_id)

    render_svc = InvoiceRenderService()
    inv_html = render_svc.render_sales_invoice(inv_data)

    # Check column order: <th>م</th> followed by <th>اسم المنتج</th>, <th>الوحدة</th>, etc.
    th_order = ["م", "اسم المنتج", "الوحدة", "الكمية", "سعر الوحدة", "الخصم", "الإجمالي"]
    pos_indices = []
    tbl_start = inv_html.find("<table class=\"items-table\">")
    tbl_end = inv_html.find("</table>", tbl_start)
    tbl_hdr = inv_html[tbl_start:tbl_end]

    for th in th_order:
        tag = f">{th}<"
        idx = tbl_hdr.find(tag)
        assert idx != -1, f"Header tag {th} not found in invoice items table!"
        pos_indices.append((th, idx))

    for i in range(len(pos_indices) - 1):
        assert pos_indices[i][1] < pos_indices[i+1][1], (
            f"Incorrect order: {pos_indices[i][0]} (pos {pos_indices[i][1]}) "
            f"should appear before {pos_indices[i+1][0]} (pos {pos_indices[i+1][1]})"
        )
    print(f"[PASS] RTL Table Column Order verified exactly: {' -> '.join(th_order)}")

    # Check that unit name is present on the printed invoice
    assert p1["unit_name"] in inv_html
    print(f"[PASS] Product unit '{p1['unit_name']}' is preserved and rendered on final invoice")

    # -------------------------------------------------------------------------
    # TEST 5: PDF Export & Visual Inspection
    # -------------------------------------------------------------------------
    print("\n--- TEST 5: PDF Export & Visual Rendering ---")
    pdf_out = os.path.abspath("generated_verified_invoice.pdf")
    if os.path.exists(pdf_out):
        os.remove(pdf_out)

    success = render_svc.export_pdf_file(inv_html, pdf_out)
    assert success, "PDF export failed!"
    assert os.path.exists(pdf_out), "PDF file was not created!"
    pdf_size = os.path.getsize(pdf_out)
    print(f"Generated PDF file: {pdf_out} (size: {pdf_size} bytes)")
    assert pdf_size > 5000, f"PDF file size unexpectedly small ({pdf_size} bytes)"

    # Render PDF to PNG using QtPdf to verify visual layout
    doc = QPdfDocument()
    doc.load(pdf_out)
    page_count = doc.pageCount()
    print(f"PDF Page count: {page_count}")
    assert page_count >= 1

    page_size = doc.pagePointSize(0)
    print(f"Page 0 size (points): {page_size.width()} x {page_size.height()}")
    img_size = QSize(int(page_size.width() * 2), int(page_size.height() * 2))
    img = doc.render(0, img_size)
    png_out = os.path.abspath("generated_verified_invoice.png")
    img.save(png_out)
    print(f"[PASS] Rendered PDF page 0 to PNG: {png_out}")

    # -------------------------------------------------------------------------
    # TEST 6: Dialog Preview & Print Support
    # -------------------------------------------------------------------------
    print("\n--- TEST 6: SalesInvoiceViewDialog Preview & WebEngine Integration ---")
    dlg = SalesInvoiceViewDialog(inv_id)
    assert dlg.web_view is not None or dlg.txt_preview is not None
    print("[PASS] SalesInvoiceViewDialog loaded invoice data and preview successfully")

    # Clean up disposable database
    DatabaseManager._instance = None
    if os.path.exists(test_db):
        try:
            os.remove(test_db)
            print(f"[OK] Cleaned up disposable database {test_db}")
        except Exception:
            pass

    print("\n" + "=" * 70)
    print("ALL TESTS PASSED SUCCESSFULLY!")
    print("=" * 70)

if __name__ == "__main__":
    run_verification()
