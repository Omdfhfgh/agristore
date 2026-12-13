"""
Purchase Repository
Handles purchase invoices from agricultural chemical manufacturers/distributors,
creates batches with expiry dates, updates supplier debt, and logs stock movements.
"""
from __future__ import annotations
from datetime import datetime, date
from database.db_manager import DatabaseManager

class PurchaseRepository:
    def __init__(self):
        self.db = DatabaseManager.get_instance()

    def generate_purchase_number(self):
        year = date.today().year
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM purchase_invoices WHERE invoice_number LIKE ?", (f"PUR-{year}-%",))
            count = cursor.fetchone()[0] + 1
            return f"PUR-{year}-{count:04d}"

    def create_purchase(self, purchase_data, lines, operator="مدير النظام"):
        """
        Atomic purchase transaction:
        1. Inserts purchase_invoices
        2. Inserts purchase_invoice_lines
        3. Creates batches with received quantity and expiry date
        4. Logs stock movements
        5. Updates supplier balance if payable remains
        """
        pur_number = purchase_data.get("invoice_number") or self.generate_purchase_number()
        pur_date = purchase_data.get("date") or date.today().strftime("%Y-%m-%d")
        supplier_id = purchase_data.get("supplier_id")
        subtotal = float(purchase_data.get("subtotal", 0.0))
        discount = float(purchase_data.get("discount", 0.0))
        total = float(purchase_data.get("total", subtotal - discount))
        paid = float(purchase_data.get("paid_amount", total))
        remaining = round(total - paid, 2)
        notes = purchase_data.get("notes", "")

        with self.db.connection() as conn:
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO purchase_invoices (
                    invoice_number, supplier_id, date, subtotal, discount,
                    total, paid_amount, remaining_amount, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (pur_number, supplier_id, pur_date, subtotal, discount, total, paid, remaining, notes))
            
            purchase_id = cursor.lastrowid

            for item in lines:
                product_id = item["product_id"]
                raw_batch = (item.get("batch_number") or "").strip()
                batch_number = raw_batch or f"LOT-{pur_number}-{product_id}"
                raw_exp = item.get("expiry_date")
                expiry_date = str(raw_exp).strip() if raw_exp is not None and str(raw_exp).strip() != "" else None
                quantity = float(item["quantity"])
                unit_name = item.get("unit_name", "عبوة")
                unit_cost = float(item["unit_cost"])
                total_cost = quantity * unit_cost
                merge_same = bool(item.get("merge_if_same_batch", False))

                # 1. Insert line
                cursor.execute("""
                    INSERT INTO purchase_invoice_lines (
                        purchase_id, product_id, batch_number, expiry_date,
                        quantity, unit_name, unit_cost, total_cost
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (purchase_id, product_id, batch_number, expiry_date, quantity, unit_name, unit_cost, total_cost))
                line_id = cursor.lastrowid

                # 2. Create batch (or increment only if explicitly merging identical batch_number + expiry_date + unit_cost)
                batch_id = None
                if merge_same:
                    cursor.execute("""
                        SELECT id FROM batches
                        WHERE product_id = ?
                          AND batch_number = ?
                          AND COALESCE(expiry_date, '') = COALESCE(?, '')
                          AND ABS(purchase_cost - ?) < 1e-6
                        ORDER BY id DESC LIMIT 1
                    """, (product_id, batch_number, expiry_date, unit_cost))
                    existing_batch = cursor.fetchone()
                    if existing_batch:
                        batch_id = existing_batch["id"]
                        cursor.execute("""
                            UPDATE batches
                            SET quantity_received = quantity_received + ?,
                                quantity_remaining = quantity_remaining + ?
                            WHERE id = ?
                        """, (quantity, quantity, batch_id))

                if batch_id is None:
                    cursor.execute("""
                        INSERT INTO batches (
                            product_id, batch_number, expiry_date, quantity_received,
                            quantity_remaining, purchase_cost, supplier_id, purchase_line_id
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (product_id, batch_number, expiry_date, quantity, quantity, unit_cost, supplier_id, line_id))
                    batch_id = cursor.lastrowid

                # 3. Update product last purchase price
                cursor.execute("UPDATE products SET purchase_price = ? WHERE id = ?", (unit_cost, product_id))

                # 4. Log stock movement
                cursor.execute("""
                    INSERT INTO stock_movements (
                        product_id, batch_id, movement_type, quantity, unit_cost,
                        reference_type, reference_id, notes, operator
                    ) VALUES (?, ?, 'PURCHASE', ?, ?, 'PURCHASE_INVOICE', ?, ?, ?)
                """, (product_id, batch_id, quantity, unit_cost, purchase_id,
                      f"فاتورة مشتريات {pur_number} من المورد", operator))

            # Requirement 5: Update supplier balance accurately
            # Net change in what we owe supplier = total - paid
            # Positive: debt to supplier increases
            # Negative: advance/prepayment by us, debt to supplier decreases
            if supplier_id:
                balance_delta = round(total - paid, 2)
                if abs(balance_delta) > 1e-6:
                    cursor.execute("UPDATE suppliers SET balance = balance + ? WHERE id = ?", (balance_delta, supplier_id))

            # Record supplier payment if paid > 0
            if supplier_id and paid > 0:
                cursor.execute("""
                    INSERT INTO supplier_payments (supplier_id, purchase_id, amount, date, payment_method, notes)
                    VALUES (?, ?, ?, ?, 'نقدي', ?)
                """, (supplier_id, purchase_id, paid, pur_date, f"دفعة نقدية لفاتورة مشتريات {pur_number}"))

            return purchase_id, pur_number

    def cancel_purchase(self, purchase_id: int, operator="مدير النظام") -> bool:
        """
        Requirement 5: Safely cancels a purchase invoice without duplicate ledger records.
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM purchase_invoices WHERE id = ?", (purchase_id,))
            pur = cursor.fetchone()
            if not pur:
                raise ValueError(f"فاتورة الشراء رقم {purchase_id} غير موجودة.")

            supplier_id = pur["supplier_id"]
            total = float(pur["total"])
            paid = float(pur["paid_amount"])
            pur_number = pur["invoice_number"]

            # Check batches for any sales
            cursor.execute("""
                SELECT b.id, b.product_id, b.quantity_received, b.quantity_remaining
                FROM batches b
                JOIN purchase_invoice_lines l ON b.purchase_line_id = l.id
                WHERE l.purchase_id = ?
            """, (purchase_id,))
            batches = [dict(r) for r in cursor.fetchall()]

            for b in batches:
                if b["quantity_remaining"] < b["quantity_received"] - 1e-6:
                    raise ValueError(
                        f"تعذر إلغاء فاتورة المشتريات {pur_number}: تم بيع جزء من كميات التشغيلة رقم {b['id']} بالفعل."
                    )

            # Revert stock movements & batches
            for b in batches:
                cursor.execute("""
                    INSERT INTO stock_movements (
                        product_id, batch_id, movement_type, quantity, unit_cost,
                        reference_type, reference_id, notes, operator
                    ) VALUES (?, ?, 'PURCHASE_CANCEL', ?, 0.0, 'PURCHASE_INVOICE', ?, ?, ?)
                """, (b["product_id"], b["id"], -float(b["quantity_received"]), purchase_id,
                      f"إلغاء فاتورة توريد {pur_number}", operator))
                cursor.execute("DELETE FROM batches WHERE id = ?", (b["id"],))

            # Reverse supplier balance cleanly
            if supplier_id:
                balance_delta = round(total - paid, 2)
                if abs(balance_delta) > 1e-6:
                    cursor.execute("UPDATE suppliers SET balance = balance - ? WHERE id = ?", (balance_delta, supplier_id))
                cursor.execute("DELETE FROM supplier_payments WHERE purchase_id = ?", (purchase_id,))

            cursor.execute("DELETE FROM purchase_invoice_lines WHERE purchase_id = ?", (purchase_id,))
            cursor.execute("DELETE FROM purchase_invoices WHERE id = ?", (purchase_id,))
            return True

    def get_purchases(self, limit=50, offset=0):
        query = """
            SELECT 
                p.*,
                s.name AS supplier_name,
                (SELECT COUNT(*) FROM purchase_invoice_lines WHERE purchase_id = p.id) AS item_count
            FROM purchase_invoices p
            LEFT JOIN suppliers s ON p.supplier_id = s.id
            ORDER BY p.id DESC LIMIT ? OFFSET ?
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (limit, offset))
            return [dict(r) for r in cursor.fetchall()]

    def get_purchase_by_id(self, purchase_id):
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT p.*, s.name AS supplier_name, s.phone AS supplier_phone
                FROM purchase_invoices p
                LEFT JOIN suppliers s ON p.supplier_id = s.id
                WHERE p.id = ?
            """, (purchase_id,))
            pur = cursor.fetchone()
            if not pur:
                return None
            res = dict(pur)
            cursor.execute("""
                SELECT l.*, pr.name AS product_name, pr.code AS product_code
                FROM purchase_invoice_lines l
                JOIN products pr ON l.product_id = pr.id
                WHERE l.purchase_id = ?
            """, (purchase_id,))
            res["lines"] = [dict(r) for r in cursor.fetchall()]
            return res

