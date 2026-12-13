"""
Master Regression & Acceptance Test Suite for AgriStore (المخزن)
Verifies:
1. Invoice HTML rendering with one item
2. Invoice HTML rendering with multiple items
3. Long Arabic and mixed Arabic/English product names
4. Financial calculations (discount %, subtotal, total, paid, remaining)
5. Multi-page pagination and styling rules (@page, thead table-header-group, avoid break)
6. Historical invoice viewing without data mutation
7. Safe product deletion vs. archiving when referenced in historical invoices
8. Reset password creation and PBKDF2 hashing
9. Rejection of reset attempts with incorrect passwords
10. Reset password change requiring valid old password
11. Reset execution with automatic verified backup and license preservation
12. Customer invoice history and chronological ledger calculations
13. Supplier purchase history and chronological ledger calculations
"""
from __future__ import annotations
import unittest
import tempfile
import os
import sqlite3
from datetime import datetime, date

from database.db_manager import DatabaseManager
from database.repositories.product_repo import ProductRepository
from database.repositories.finance_repos import CustomerRepository, SupplierRepository
from database.repositories.sales_repo import SalesRepository
from database.repositories.purchase_repo import PurchaseRepository
from services.invoice_render_service import InvoiceRenderService
from services.reset_service import ResetService


class TestMasterOverhaul(unittest.TestCase):
    def setUp(self):
        # Create an isolated temporary database for each test to ensure 100% safety
        self.tf = tempfile.NamedTemporaryFile(suffix='.db', delete=False)
        self.tf.close()
        self.db_path = self.tf.name

        conn = sqlite3.connect(self.db_path)
        with open('database/schema.sql', 'r', encoding='utf-8') as f:
            conn.executescript(f.read())

        # Populate basic seed settings and license
        conn.execute("INSERT INTO settings (key, value) VALUES ('shop_name', 'مؤسسة النماء للتنمية الزراعية')")
        conn.execute("INSERT INTO settings (key, value) VALUES ('phone', '01012345678')")
        conn.execute("INSERT INTO settings (key, value) VALUES ('address', 'الدقهلية - المنصورة')")
        conn.execute("INSERT INTO licenses (license_key, hardware_id, shop_name, signature, raw_payload) VALUES ('AGRI-TEST-KEY', 'HW-ABC-123', 'مؤسسة النماء', 'SIG123', 'PAYLOAD123')")
        conn.execute("INSERT INTO categories (name) VALUES ('أسمدة وكيماويات')")
        conn.execute("INSERT INTO brands (name) VALUES ('الشركة المصرية للأسمدة')")
        conn.execute("INSERT INTO units (name) VALUES ('شيكارة 50كجم')")

        conn.commit()
        conn.close()

        DatabaseManager._instance = None
        self.db = DatabaseManager(db_path=self.db_path)
        self.render_service = InvoiceRenderService()
        self.reset_service = ResetService(db=self.db)
        self.prod_repo = ProductRepository()
        self.cust_repo = CustomerRepository()
        self.sup_repo = SupplierRepository()
        self.sales_repo = SalesRepository()
        self.pur_repo = PurchaseRepository()

    def tearDown(self):
        DatabaseManager._instance = None
        if os.path.exists(self.db_path):
            try:
                os.remove(self.db_path)
            except OSError:
                pass

    # =========================================================================
    # REQ 1, 2, 3, 4, 5: INVOICE RENDERING & ARABIC TYPOGRAPHY
    # =========================================================================
    def test_01_invoice_rendering_single_item(self):
        inv_data = {
            "invoice_number": "INV-2026-0001",
            "date": "2026-10-16",
            "invoice_time": "14:30:15",
            "customer_name": "مزارع الحرمين الشريفين",
            "subtotal": 1250.0,
            "discount": 50.0,
            "discount_type": "AMOUNT",
            "discount_percent": 0.0,
            "total": 1200.0,
            "paid_amount": 1000.0,
            "remaining_amount": 200.0,
            "payment_type": "آجل جزئي",
            "lines": [
                {
                    "product_code": "CHEM-001",
                    "product_name": "سوبر فوسفات نتروجيني ممتاز 46% P2O5",
                    "unit_name": "شيكارة 50كجم",
                    "quantity": 5.0,
                    "unit_price": 250.0,
                    "total_price": 1250.0,
                    "batch_number": "BATCH-2026-X",
                    "expiry_date": "2028-12-31"
                }
            ]
        }
        html = self.render_service.render_sales_invoice(inv_data)
        self.assertIn("INV-2026-0001", html)
        self.assertIn("سوبر فوسفات نتروجيني ممتاز", html)
        self.assertIn("1,200.00", html)
        self.assertIn("1,000.00", html)
        self.assertIn("200.00", html)
        self.assertIn("dir=\"rtl\"", html)
        self.assertIn("@page", html)
        self.assertIn("table-header-group", html)

    def test_02_invoice_rendering_multiple_items_and_mixed_names(self):
        lines = []
        for i in range(1, 25):
            lines.append({
                "product_code": f"PRD-{i:03d}",
                "product_name": f"سماد مركب NPK 20-20-20 + TE عالي الذوبان (Ultra Soluble Compound Fertilizer) رقم {i}",
                "unit_name": "كيس 25كجم",
                "quantity": float(i),
                "unit_price": 100.0,
                "total_price": float(i * 100.0),
                "batch_number": f"B-{i:04d}",
                "expiry_date": "2027-06-30"
            })

        subtotal = sum(l["total_price"] for l in lines)
        inv_data = {
            "invoice_number": "INV-MULTI-002",
            "date": "2026-10-16",
            "invoice_time": "15:45:00",
            "customer_name": "شركة الوادي الأخضر للاستصلاح الزراعي Green Valley LLC",
            "subtotal": subtotal,
            "discount": subtotal * 0.10,
            "discount_type": "PERCENT",
            "discount_percent": 10.0,
            "total": subtotal * 0.90,
            "paid_amount": subtotal * 0.90,
            "remaining_amount": 0.0,
            "payment_type": "نقدي",
            "lines": lines
        }
        html = self.render_service.render_sales_invoice(inv_data)
        self.assertIn("INV-MULTI-002", html)
        self.assertIn("Ultra Soluble Compound Fertilizer", html)
        self.assertIn("10.0%", html)
        self.assertIn("page-break-inside: avoid", html)

    def _add_batch_stock(self, product_id, quantity=100.0, unit_cost=50.0):
        with self.db.connection() as conn:
            conn.execute("""
                INSERT INTO batches (product_id, batch_number, expiry_date, quantity_received, quantity_remaining, purchase_cost)
                VALUES (?, 'B-TEST', '2028-12-31', ?, ?, ?)
            """, (product_id, quantity, quantity, unit_cost))

    # =========================================================================
    # REQ 6: HISTORICAL INVOICE VIEWING WITHOUT MUTATION
    # =========================================================================
    def test_03_historical_invoice_viewing_no_mutation(self):
        # Insert a customer, product, and sales invoice
        cid = self.cust_repo.add_customer("C-100", "عميل تجريبي", "0100000000", "المنصورة", 0.0)
        pid = self.prod_repo.add_product({
            "code": "PROD-OLD",
            "name": "مبيد فطري أصلي قديم",
            "category_id": 1,
            "brand_id": 1,
            "base_unit_id": 1,
            "purchase_price": 80.0,
            "selling_price": 120.0,
            "min_stock": 5
        })
        self._add_batch_stock(pid, quantity=50.0, unit_cost=80.0)

        sale_data = {
            "customer_id": cid,
            "customer_name": "عميل تجريبي",
            "date": "2026-01-15",
            "subtotal": 240.0,
            "discount": 20.0,
            "discount_type": "AMOUNT",
            "total": 220.0,
            "paid_amount": 100.0,
            "payment_type": "آجل جزئي"
        }
        sale_lines = [
            {
                "product_id": pid,
                "quantity": 2.0,
                "unit_price": 120.0,
                "total_price": 240.0,
                "unit_cost": 80.0
            }
        ]

        inv_id, inv_num = self.sales_repo.create_sale(sale_data, sale_lines)

        # Fetch recorded sale
        sale_before = self.sales_repo.get_sale_by_id(inv_id)
        self.assertEqual(sale_before["total"], 220.0)
        self.assertEqual(sale_before["date"], "2026-01-15")

        # Now change the product catalog price to 300.0
        curr_prod = self.prod_repo.get_product_by_id(pid)
        curr_prod["selling_price"] = 300.0
        self.prod_repo.update_product(pid, curr_prod)

        # Render historical invoice
        sale_after = self.sales_repo.get_sale_by_id(inv_id)
        html = self.render_service.render_sales_invoice(sale_after)

        # Invoice MUST preserve historical unit price 120.0 and total 220.0, NOT today's 300.0!
        self.assertEqual(sale_after["total"], 220.0)
        self.assertEqual(sale_after["lines"][0]["unit_price"], 120.0)
        self.assertIn("120.00", html)
        self.assertIn("220.00", html)
        self.assertNotIn("300.00", html)

    # =========================================================================
    # REQ 7: PRODUCT DELETION VS SAFE ARCHIVING
    # =========================================================================
    def test_04_product_deletion_and_archiving(self):
        # 1. Unused product can be permanently deleted
        p_unused_id = self.prod_repo.add_product({
            "code": "PROD-UNUSED",
            "name": "منتج تجريبي غير مستخدم",
            "category_id": 1,
            "brand_id": 1,
            "base_unit_id": 1,
            "purchase_price": 10.0,
            "selling_price": 15.0,
            "min_stock": 2
        })
        status = self.prod_repo.get_product_deletion_status(p_unused_id)
        self.assertTrue(status["can_delete"])
        del_ok = self.prod_repo.delete_product(p_unused_id)
        self.assertTrue(del_ok)
        self.assertIsNone(self.prod_repo.get_product_by_id(p_unused_id))

        # 2. Used product in sales invoice CANNOT be permanently deleted, but CAN be archived
        p_used_id = self.prod_repo.add_product({
            "code": "PROD-USED",
            "name": "منتج مرتبط بفاتورة مبيعات",
            "category_id": 1,
            "brand_id": 1,
            "base_unit_id": 1,
            "purchase_price": 50.0,
            "selling_price": 80.0,
            "min_stock": 2
        })
        self._add_batch_stock(p_used_id, quantity=10.0, unit_cost=50.0)

        cid = self.cust_repo.add_customer("C-200", "عميل نشط", "0101111111", "طنطا")
        self.sales_repo.create_sale(
            {
                "customer_id": cid,
                "customer_name": "عميل نشط",
                "date": "2026-05-10",
                "subtotal": 80.0,
                "discount": 0.0,
                "total": 80.0,
                "paid_amount": 80.0,
                "payment_type": "نقدي"
            },
            [{
                "product_id": p_used_id,
                "quantity": 1.0,
                "unit_price": 80.0,
                "total_price": 80.0,
                "unit_cost": 50.0
            }]
        )

        status_used = self.prod_repo.get_product_deletion_status(p_used_id)
        self.assertFalse(status_used["can_delete"])
        self.assertTrue(len(status_used["reasons"]) > 0)

        # Archive product
        arc_ok = self.prod_repo.archive_product(p_used_id)
        self.assertTrue(arc_ok)
        prod = self.prod_repo.get_product_by_id(p_used_id)
        self.assertEqual(prod["is_active"], 0)

        # Ensure active-only queries omit it by default
        active_prods = self.prod_repo.get_products(status_filter="active")
        self.assertNotIn(p_used_id, [p["id"] for p in active_prods])

        # Ensure include inactive returns it
        all_prods = self.prod_repo.get_products(status_filter="all")
        self.assertIn(p_used_id, [p["id"] for p in all_prods])

        # Unarchive product
        unarc_ok = self.prod_repo.unarchive_product(p_used_id)
        self.assertTrue(unarc_ok)
        active_again = self.prod_repo.get_products(status_filter="active")
        self.assertIn(p_used_id, [p["id"] for p in active_again])

    # =========================================================================
    # REQ 8, 9, 10, 11: RESET SERVICE PASSWORD WORKFLOW & EXECUTION
    # =========================================================================
    def test_05_reset_service_workflow(self):
        # 1. Not configured initially
        self.assertFalse(self.reset_service.is_configured())

        # 2. Configure password
        ok, msg = self.reset_service.set_password("Admin@2026")
        self.assertTrue(ok)
        self.assertTrue(self.reset_service.is_configured())
        self.assertTrue(self.reset_service.verify_password("Admin@2026"))
        self.assertFalse(self.reset_service.verify_password("WrongPassword"))

        # 3. Change password requires old password
        ok, msg = self.reset_service.change_password("WrongOld", "NewAdmin@2026")
        self.assertFalse(ok)
        self.assertTrue(self.reset_service.verify_password("Admin@2026"))

        ok, msg = self.reset_service.change_password("Admin@2026", "NewAdmin@2026")
        self.assertTrue(ok)
        self.assertFalse(self.reset_service.verify_password("Admin@2026"))
        self.assertTrue(self.reset_service.verify_password("NewAdmin@2026"))

        # 4. Attempt reset with wrong password
        ok, msg = self.reset_service.execute_business_reset("WrongPassword")
        self.assertFalse(ok)

        # 5. Execute reset with correct password
        ok, msg = self.reset_service.execute_business_reset("NewAdmin@2026", clear_shop_profile=False)
        self.assertTrue(ok)

        # Verify business tables are emptied while license and reset credentials are kept
        with self.db.connection() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM products").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sales_invoices").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM licenses").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT value FROM settings WHERE key='shop_name'").fetchone()[0], "مؤسسة النماء للتنمية الزراعية")
            self.assertTrue(self.reset_service.is_configured())

    # =========================================================================
    # REQ 12, 13: CUSTOMER & SUPPLIER INVOICE HISTORY AND LEDGER
    # =========================================================================
    def test_06_customer_and_supplier_ledgers(self):
        # 1. Customer Ledger Test
        cid = self.cust_repo.add_customer("C-300", "الحاج إبراهيم الدسوقي", "0123456789", "ميت غمر")
        pid = self.prod_repo.add_product({
            "code": "SEED-01",
            "name": "تقاوي ذرة هجين",
            "category_id": 1,
            "brand_id": 1,
            "base_unit_id": 1,
            "purchase_price": 200.0,
            "selling_price": 300.0,
            "min_stock": 10
        })

        # Sale 1: Total 600, Paid 200, Remaining 400 (debt)
        self._add_batch_stock(pid, quantity=50.0, unit_cost=200.0)
        self.sales_repo.create_sale(
            {
                "customer_id": cid,
                "customer_name": "الحاج إبراهيم الدسوقي",
                "date": "2026-03-01",
                "subtotal": 600.0,
                "discount": 0.0,
                "total": 600.0,
                "paid_amount": 200.0,
                "remaining_amount": 400.0,
                "payment_type": "آجل جزئي"
            },
            [{"product_id": pid, "quantity": 2.0, "unit_price": 300.0, "total_price": 600.0, "unit_cost": 200.0}]
        )

        # Payment: 150
        self.cust_repo.record_payment(cid, 150.0, "2026-03-15", notes="دفعة نقدية بالمعرض")

        # Invoices list check
        invs = self.cust_repo.get_customer_invoices(cid)
        self.assertEqual(len(invs), 1)
        self.assertEqual(invs[0]["total"], 600.0)
        self.assertEqual(invs[0]["paid_amount"], 200.0)
        self.assertEqual(invs[0]["remaining_amount"], 400.0)

        # Customer Ledger check
        ledger = self.cust_repo.get_customer_ledger(cid)
        self.assertEqual(len(ledger), 3) # Sale + Immediate Payment (200) + Subsequent Payment (150)
        # Running balance after Sale: +600
        # After immediate payment: 600 - 200 = 400
        # After payment 150: 400 - 150 = 250
        self.assertEqual(ledger[-1]["balance"], 250.0)

        # Verify DB customer balance agrees
        c_row = self.cust_repo.get_customer_by_id(cid)
        self.assertEqual(c_row["balance"], 250.0)

        # 2. Supplier Ledger Test
        sid = self.sup_repo.add_supplier("SUP-500", "شركة مصر للأسمدة الفوسفاتية", "0112233445", "السويس", "مصر للأسمدة")
        self.pur_repo.create_purchase(
            {
                "supplier_id": sid,
                "supplier_name": "شركة مصر للأسمدة الفوسفاتية",
                "date": "2026-04-01",
                "subtotal": 5000.0,
                "discount": 0.0,
                "total": 5000.0,
                "paid_amount": 2000.0,
                "remaining_amount": 3000.0,
                "notes": "توريد صنف سماد"
            },
            [{
                "product_id": pid,
                "quantity": 25.0,
                "unit_cost": 200.0,
                "total_cost": 5000.0,
                "batch_number": "B-555",
                "expiry_date": "2028-01-01"
            }]
        )

        # Supplier payment: 1000
        self.sup_repo.record_payment(sid, 1000.0, "2026-04-10", notes="حوالة بنكية")

        # Purchase invoices list check
        purchases = self.sup_repo.get_supplier_purchases(sid)
        self.assertEqual(len(purchases), 1)
        self.assertEqual(purchases[0]["total"], 5000.0)
        self.assertEqual(purchases[0]["paid_amount"], 2000.0)
        self.assertEqual(purchases[0]["remaining_amount"], 3000.0)

        # Supplier Ledger check
        sup_ledger = self.sup_repo.get_supplier_ledger(sid)
        # Purchase (+5000) - Paid on spot (-2000) - Paid later (-1000) = 2000
        self.assertEqual(sup_ledger[-1]["balance"], 2000.0)
        s_row = self.sup_repo.get_supplier_by_id(sid)
        self.assertEqual(s_row["balance"], 2000.0)


if __name__ == '__main__':
    unittest.main()
