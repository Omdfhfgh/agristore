"""
Stock Movement Repository
Provides full audit trail of all inventory additions, deductions,
sales, returns, disposals of expired items, and manual corrections.
"""
from __future__ import annotations
from database.db_manager import DatabaseManager

MOVEMENT_TYPE_LABELS = {
    "PURCHASE": "توريد مشتريات (+)",
    "SALE": "صرف مبيعات (-)",
    "SALE_RETURN": "مرتجع مبيعات سليم (+)",
    "SALE_RETURN_DAMAGED": "مرتجع مبيعات تالف (غير قابل للبيع)",
    "PURCHASE_RETURN": "مرتجع مشتريات للمورد (-)",
    "DAMAGE": "إعدام تالف (-)",
    "EXPIRED": "إعدام منتهي الصلاحية (-)",
    "ADJUSTMENT": "تسوية جرد (+/-)",
    "OPENING": "رصيد افتتاحي (+)",
}


class MovementRepository:
    def __init__(self):
        self.db = DatabaseManager.get_instance()

    @staticmethod
    def get_movement_label(movement_type: str) -> str:
        return MOVEMENT_TYPE_LABELS.get(movement_type, movement_type or "")

    def get_movements(self, product_id=None, movement_type=None, limit=100, offset=0):
        query = """
            SELECT 
                m.*,
                p.name AS product_name,
                p.code AS product_code,
                c.name AS category_name,
                b.batch_number,
                b.expiry_date
            FROM stock_movements m
            JOIN products p ON m.product_id = p.id
            LEFT JOIN categories c ON p.category_id = c.id
            LEFT JOIN batches b ON m.batch_id = b.id
            WHERE 1=1
        """
        params = []
        if product_id:
            query += " AND m.product_id = ?"
            params.append(product_id)
        if movement_type:
            query += " AND m.movement_type = ?"
            params.append(movement_type)

        query += " ORDER BY m.id DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            rows = []
            for r in cursor.fetchall():
                d = dict(r)
                d["movement_label"] = self.get_movement_label(d.get("movement_type"))
                rows.append(d)
            return rows

    def record_manual_movement(self, product_id, batch_id, movement_type, quantity, reason, operator="مدير النظام", update_batch_qty=True):
        """
        Records manual inventory changes like damaged item disposal,
        expired stock removal, supplier return, or physical inventory count adjustment.
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            unit_cost = 0.0
            if not batch_id and update_batch_qty:
                # Pick first available batch (or latest batch if adding stock)
                if quantity < 0:
                    cursor.execute("""
                        SELECT id FROM batches
                        WHERE product_id = ? AND quantity_remaining > 0
                        ORDER BY
                            CASE WHEN expiry_date IS NULL OR TRIM(expiry_date) = '' THEN 1 ELSE 0 END ASC,
                            date(expiry_date) ASC, id ASC
                        LIMIT 1
                    """, (product_id,))
                else:
                    cursor.execute("""
                        SELECT id FROM batches
                        WHERE product_id = ?
                        ORDER BY id DESC LIMIT 1
                    """, (product_id,))
                brow_auto = cursor.fetchone()
                if brow_auto:
                    batch_id = brow_auto["id"]

            if batch_id:
                cursor.execute("SELECT purchase_cost, quantity_remaining FROM batches WHERE id = ?", (batch_id,))
                brow = cursor.fetchone()
                if brow:
                    unit_cost = brow["purchase_cost"]
                    if update_batch_qty:
                        new_qty = float(brow["quantity_remaining"]) + float(quantity)
                        if new_qty < -1e-6:
                            raise ValueError(f"لا يمكن خصم كمية أكبر من الرصيد المتاح في التشغيلة ({brow['quantity_remaining']}).")
                        cursor.execute("UPDATE batches SET quantity_remaining = MAX(0, quantity_remaining + ?) WHERE id = ?",
                                       (quantity, batch_id))
            else:
                cursor.execute("SELECT purchase_price FROM products WHERE id = ?", (product_id,))
                prow = cursor.fetchone()
                if prow:
                    unit_cost = prow["purchase_price"]

            cursor.execute("""
                INSERT INTO stock_movements (
                    product_id, batch_id, movement_type, quantity, unit_cost,
                    reference_type, notes, operator
                ) VALUES (?, ?, ?, ?, ?, 'MANUAL', ?, ?)
            """, (product_id, batch_id, movement_type, quantity, unit_cost, reason, operator))
            return cursor.lastrowid

