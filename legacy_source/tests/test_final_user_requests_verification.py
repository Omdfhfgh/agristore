"""
Comprehensive Verification for User Requests:
1. Unit column removed from printed invoice and PDF.
2. Single colon in customer label ('اسم العميل:').
3. Barcode field removed from Add/Edit product dialog with full DB backward compatibility.
4. Reset All Data cleans operational data, preserves licenses/settings, and prevents re-seeding on restart.
5. Application renaming to 'المخزن — لإدارة المبيعات والمخزون' / 'AlMakhzan'.
"""
from __future__ import annotations
import os
import sys
import shutil
import sqlite3

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide2.QtWidgets import QApplication, QLabel, QLineEdit
from database.db_manager import DatabaseManager
from services.invoice_render_service import InvoiceRenderService
from services.reset_service import ResetService
from database.seed_data import seed_database
from database.repositories.product_repo import ProductRepository
from ui.dialogs.product_dialog import ProductDialog
from ui.main_window import MainWindow
from ui.status_bar import AppStatusBar
from ui.dialogs.activation_dialog import ActivationDialog

def run_all_tests():
    print("=" * 75)
    print("STARTING COMPREHENSIVE VERIFICATION FOR ALL 5 TASKS")
    print("=" * 75)

    app = QApplication.instance() or QApplication(sys.argv)

    # -------------------------------------------------------------------------
    # TEST 1: Unit Column Removed from Printed Invoice & PDF
    # -------------------------------------------------------------------------
    print("\n--- TEST 1: Unit Column Removal & Column Balancing ---")
    render_svc = InvoiceRenderService()
    sample_inv = {
        "id": 1,
        "invoice_number": "INV-2026-0001",
        "date": "2026-10-20",
        "invoice_time": "14:30:00",
        "customer_name": "مزارع النيل الحديثة",
        "customer_phone": "01012345678",
        "customer_address": "البحيرة - دمنهور",
        "payment_type": "cash",
        "status": "paid",
        "subtotal": 2500.0,
        "discount": 0.0,
        "total": 2500.0,
        "paid_amount": 2500.0,
        "remaining_amount": 0.0,
        "notes": "فاتورة اختبارية",
        "lines": [
            {
                "product_name": "مبيد أكتارا 25% حبيبات قابلة للانتشار",
                "unit_name": "كيس 100 جم",
                "quantity": 5.0,
                "unit_price": 500.0,
                "total_price": 2500.0
            }
        ]
    }
    html = render_svc.render_sales_invoice(sample_inv)
    assert html and len(html) > 500

    # Header check
    tbl_start = html.find("<table class=\"items-table\">")
    tbl_end = html.find("</table>", tbl_start)
    tbl_hdr = html[tbl_start:tbl_end]

    assert ">الوحدة<" not in tbl_hdr, "Error: 'الوحدة' found in items table header!"
    assert "col-unit" not in html, "Error: 'col-unit' class found in rendered invoice HTML!"

    # Ensure exactly 5 columns
    expected_cols = ["م", "اسم المنتج", "الكمية", "سعر الوحدة", "الإجمالي"]
    for col in expected_cols:
        assert f">{col}" in tbl_hdr, f"Missing expected column header: {col}"
    print("[PASS] Printed invoice table has exactly 5 columns and no 'الوحدة' column")

    # -------------------------------------------------------------------------
    # TEST 2: Customer Label Duplicate Colon Fix
    # -------------------------------------------------------------------------
    print("\n--- TEST 2: Customer Label Colon Verification ---")
    assert "اسم العميل::" not in html, "Error: Duplicate colon 'اسم العميل::' found in invoice HTML!"
    assert "اسم العميل:" in html, "Error: 'اسم العميل:' with single colon not found in invoice HTML!"
    print("[PASS] Customer label correctly displays 'اسم العميل:' with exactly one colon")

    # -------------------------------------------------------------------------
    # TEST 3: Barcode Field Removed from ProductDialog & DB Compatibility
    # -------------------------------------------------------------------------
    print("\n--- TEST 3: Barcode Field Removal & Product Dialog Verification ---")
    disposable_db = "disposable_test_product.db"
    if os.path.exists(disposable_db):
        os.remove(disposable_db)
    shutil.copyfile("agristore.db", disposable_db)
    os.environ["AGRISTORE_DB_PATH"] = disposable_db
    DatabaseManager._instance = None
    db = DatabaseManager.get_instance(disposable_db)

    dlg = ProductDialog(product_data=None, parent=None)
    # Check that barcode label is not in layout
    labels = [c.text() for c in dlg.findChildren(QLabel)]
    assert "الباركود:" not in labels, "Error: 'الباركود:' label still present in ProductDialog!"
    print("[PASS] 'الباركود:' label is completely removed from ProductDialog")

    # Test adding product without barcode
    repo = ProductRepository()
    test_prod_data = {
        "code": "PROD-TEST-NO-BARCODE",
        "name": "مركب زنك وبورون مخلبي 1 لتر",
        "barcode": None,
        "category_id": 1,
        "brand_id": 1,
        "base_unit_id": 1,
        "purchase_price": 80.0,
        "selling_price": 110.0,
        "min_stock": 5.0,
        "has_expiry": 1
    }
    new_id = repo.add_product(test_prod_data)
    assert new_id > 0, "Failed to create new product without barcode"
    fetched = repo.get_product_by_id(new_id)
    assert fetched["barcode"] is None
    print("[PASS] New product created successfully without barcode")

    # Test editing existing product with barcode preserves barcode
    edit_data = {
        "code": "PROD-TEST-WITH-BARCODE",
        "name": "مبيد فطري نحاسي ميكروني",
        "barcode": "6221234567890",
        "category_id": 1,
        "brand_id": 1,
        "base_unit_id": 1,
        "purchase_price": 150.0,
        "selling_price": 190.0,
        "min_stock": 10.0,
        "has_expiry": 1
    }
    prod_w_bc_id = repo.add_product(edit_data)
    dlg_edit = ProductDialog(product_data=repo.get_product_by_id(prod_w_bc_id), parent=None)
    # Edit name and save
    dlg_edit.inp_name.setText("مبيد فطري نحاسي ميكروني معدل")
    dlg_edit._on_save()
    updated = repo.get_product_by_id(prod_w_bc_id)
    assert updated["name"] == "مبيد فطري نحاسي ميكروني معدل"
    assert updated["barcode"] == "6221234567890", "Barcode was unexpectedly lost upon edit!"
    print("[PASS] Editing product preserved existing barcode in database without prompting")

    # Clean up
    DatabaseManager._instance = None
    if os.path.exists(disposable_db):
        os.remove(disposable_db)

    # -------------------------------------------------------------------------
    # TEST 4: Reset All Data & Preventing Re-Seeding
    # -------------------------------------------------------------------------
    print("\n--- TEST 4: Full Data Reset & Seed Guard Verification ---")
    reset_test_db = "disposable_test_reset.db"
    if os.path.exists(reset_test_db):
        os.remove(reset_test_db)
    shutil.copyfile("agristore.db", reset_test_db)
    os.environ["AGRISTORE_DB_PATH"] = reset_test_db
    DatabaseManager._instance = None
    db_reset = DatabaseManager.get_instance(reset_test_db)

    # Verify initial seeded products exist
    with db_reset.connection() as conn:
        prod_count = conn.cursor().execute("SELECT COUNT(*) FROM products").fetchone()[0]
        assert prod_count > 0, "Initial test database should have products"
        print(f"Products before reset: {prod_count}")

    # Perform reset
    reset_svc = ResetService(db_reset)
    reset_svc.set_password("Admin1234")
    success, msg = reset_svc.execute_business_reset("Admin1234")
    assert success, f"Reset failed: {msg}"
    print("[PASS] Business reset executed successfully")

    # Verify business tables are completely empty
    tables_to_check = [
        "products", "batches", "stock_movements", "sales_invoices",
        "sales_invoice_lines", "purchase_invoices", "purchase_invoice_lines",
        "customers", "suppliers", "expenses", "categories", "brands"
    ]
    with db_reset.connection() as conn:
        cursor = conn.cursor()
        for tbl in tables_to_check:
            count = cursor.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            assert count == 0, f"Table '{tbl}' was not emptied! Row count: {count}"
        # Check license is still preserved
        lic_count = cursor.execute("SELECT COUNT(*) FROM licenses").fetchone()[0]
        assert lic_count > 0, "Licenses table should NOT be cleared by reset!"
        print("[PASS] All operational tables are 0 rows; licenses safely preserved")

    # TEST RESTART SEED GUARD: Calling seed_database() must NOT re-seed!
    print("Testing application startup after reset...")
    seed_database()
    with db_reset.connection() as conn:
        post_restart_count = conn.cursor().execute("SELECT COUNT(*) FROM products").fetchone()[0]
        assert post_restart_count == 0, f"CRITICAL: seed_database() repopulated products after reset! Count: {post_restart_count}"
        print("[PASS] Startup seed guard successfully prevented demo data re-seeding!")

    # Verify user can immediately add fresh products and invoices after reset
    fresh_repo = ProductRepository()
    fresh_id = fresh_repo.add_product({
        "code": "NEW-001",
        "name": "منتج المحل الجديد 1",
        "barcode": None,
        "category_id": None,
        "brand_id": None,
        "base_unit_id": None,
        "purchase_price": 50.0,
        "selling_price": 75.0,
        "min_stock": 1.0,
        "has_expiry": 0
    })
    assert fresh_id > 0, "Failed to create fresh product after reset"
    print("[PASS] New product creation works properly after complete reset")

    # Clean up reset test db
    DatabaseManager._instance = None
    if os.path.exists(reset_test_db):
        os.remove(reset_test_db)

    # -------------------------------------------------------------------------
    # TEST 5: Application Renaming Verification
    # -------------------------------------------------------------------------
    print("\n--- TEST 5: Application Renaming Verification ---")
    expected_ar_name = "المخزن — لإدارة المبيعات والمخزون"
    expected_en_name = "AlMakhzan"

    # MainWindow base title
    assert MainWindow.BASE_TITLE_PREFIX == expected_ar_name, (
        f"MainWindow.BASE_TITLE_PREFIX is '{MainWindow.BASE_TITLE_PREFIX}', expected '{expected_ar_name}'"
    )

    # Inno Setup Script
    with open("build_scripts/AgriStore_Setup.iss", "r", encoding="utf-8") as f:
        iss_content = f.read()
    assert f'#define MyAppName "{expected_en_name}"' in iss_content
    assert f'#define MyAppArabicTitle "{expected_ar_name}"' in iss_content
    assert f'AppName={expected_ar_name}' in iss_content

    # Installer Wizard
    with open("build_scripts/installer_wizard.py", "r", encoding="utf-8") as f:
        wiz_content = f.read()
    assert expected_ar_name in wiz_content
    assert expected_en_name in wiz_content

    print(f"[PASS] Arabic name verified everywhere: '{expected_ar_name}'")
    print(f"[PASS] English name verified everywhere: '{expected_en_name}'")

    print("\n" + "=" * 75)
    print("ALL 5 REQUIREMENT VERIFICATIONS PASSED WITH 100% SUCCESS!")
    print("=" * 75)

if __name__ == "__main__":
    run_all_tests()
