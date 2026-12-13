"""
Batch Repository
Handles product batches, expiration tracking,
FEFO (First-Expiring-First-Out) ordering, and lot management.
"""
from __future__ import annotations
from datetime import date, timedelta
from database.db_manager import DatabaseManager


class BatchRepository:
    def __init__(self):
        self.db = DatabaseManager.get_instance()

    def get_batches_for_product(self, product_id, only_available=True, include_expired=True):
        """
        Returns batches for a product, sorted FEFO (earliest expiry first, non-expiring last).
        Never merges batches with different expiration dates.
        """
        query = """
            SELECT 
                b.id,
                b.product_id,
                b.batch_number,
                b.expiry_date,
                b.quantity_received,
                b.quantity_remaining,
                b.purchase_cost,
                b.supplier_id,
                b.purchase_line_id,
                b.created_at,
                s.name AS supplier_name,
                CAST(julianday(b.expiry_date) - julianday(date('now', 'localtime')) AS INTEGER) AS days_until_expiry,
                CASE
                    WHEN b.expiry_date IS NOT NULL AND TRIM(b.expiry_date) != ''
                     AND date(b.expiry_date) < date('now', 'localtime')
                    THEN 1
                    ELSE 0
                END AS is_expired
            FROM batches b
            LEFT JOIN suppliers s ON b.supplier_id = s.id
            WHERE b.product_id = ?
        """
        if only_available:
            query += " AND b.quantity_remaining > 0"
        if not include_expired:
            query += " AND (b.expiry_date IS NULL OR TRIM(b.expiry_date) = '' OR date(b.expiry_date) >= date('now', 'localtime'))"
        query += """
            ORDER BY
                CASE WHEN b.expiry_date IS NULL OR TRIM(b.expiry_date) = '' THEN 1 ELSE 0 END ASC,
                date(b.expiry_date) ASC,
                b.id ASC
        """

        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (product_id,))
            return [dict(r) for r in cursor.fetchall()]

    def get_expiring_batches(self, days_threshold=60):
        """Returns batches nearing expiration within threshold days (excluding already expired)."""
        query = """
            SELECT 
                b.id,
                b.batch_number,
                b.expiry_date,
                b.quantity_received,
                b.quantity_remaining,
                b.purchase_cost,
                b.supplier_id,
                s.name AS supplier_name,
                p.id AS product_id,
                p.name AS product_name,
                p.code AS product_code,
                c.name AS category_name,
                CAST(julianday(b.expiry_date) - julianday(date('now', 'localtime')) AS INTEGER) AS days_left
            FROM batches b
            JOIN products p ON b.product_id = p.id
            LEFT JOIN categories c ON p.category_id = c.id
            LEFT JOIN suppliers s ON b.supplier_id = s.id
            WHERE b.quantity_remaining > 0 
              AND b.expiry_date IS NOT NULL
              AND TRIM(b.expiry_date) != ''
              AND julianday(b.expiry_date) - julianday(date('now', 'localtime')) BETWEEN 0 AND ?
            ORDER BY date(b.expiry_date) ASC, b.id ASC
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (days_threshold,))
            return [dict(r) for r in cursor.fetchall()]

    def get_expired_batches(self):
        """Returns batches that have already expired."""
        query = """
            SELECT 
                b.id,
                b.batch_number,
                b.expiry_date,
                b.quantity_received,
                b.quantity_remaining,
                b.purchase_cost,
                b.supplier_id,
                s.name AS supplier_name,
                p.id AS product_id,
                p.name AS product_name,
                p.code AS product_code,
                c.name AS category_name,
                CAST(julianday(date('now', 'localtime')) - julianday(b.expiry_date) AS INTEGER) AS days_expired
            FROM batches b
            JOIN products p ON b.product_id = p.id
            LEFT JOIN categories c ON p.category_id = c.id
            LEFT JOIN suppliers s ON b.supplier_id = s.id
            WHERE b.quantity_remaining > 0 
              AND b.expiry_date IS NOT NULL
              AND TRIM(b.expiry_date) != ''
              AND date(b.expiry_date) < date('now', 'localtime')
            ORDER BY date(b.expiry_date) ASC, b.id ASC
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query)
            return [dict(r) for r in cursor.fetchall()]

    def add_batch(self, data):
        """
        Creates a new batch record or increments an existing identical batch only if
        merge_if_same_batch=True AND (product_id, batch_number, expiry_date, purchase_cost) all match.
        Never overwrites an existing batch's expiry_date when receiving a new expiration date.
        """
        product_id = int(data["product_id"])
        batch_number = str(data.get("batch_number") or f"LOT-{product_id}").strip()
        expiry_date = (data.get("expiry_date") or "").strip() or None
        qty_rec = float(data.get("quantity_received", data.get("quantity", 0.0)))
        qty_rem = float(data.get("quantity_remaining", qty_rec))
        cost = float(data.get("purchase_cost", 0.0))
        supplier_id = data.get("supplier_id")
        purchase_line_id = data.get("purchase_line_id")
        merge_same = bool(data.get("merge_if_same_batch", False))

        with self.db.connection() as conn:
            cursor = conn.cursor()
            if merge_same:
                cursor.execute("""
                    SELECT id FROM batches
                    WHERE product_id = ?
                      AND batch_number = ?
                      AND COALESCE(expiry_date, '') = COALESCE(?, '')
                      AND ABS(purchase_cost - ?) < 0.0001
                    ORDER BY id DESC LIMIT 1
                """, (product_id, batch_number, expiry_date, cost))
                existing = cursor.fetchone()
                if existing:
                    cursor.execute("""
                        UPDATE batches
                        SET quantity_received = quantity_received + ?,
                            quantity_remaining = quantity_remaining + ?
                        WHERE id = ?
                    """, (qty_rec, qty_rem, existing["id"]))
                    return existing["id"]

            cursor.execute("""
                INSERT INTO batches (
                    product_id, batch_number, expiry_date, quantity_received,
                    quantity_remaining, purchase_cost, supplier_id, purchase_line_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                product_id,
                batch_number,
                expiry_date,
                qty_rec,
                qty_rem,
                cost,
                supplier_id,
                purchase_line_id
            ))
            return cursor.lastrowid

    def update_batch(self, batch_id, batch_number, expiry_date):
        query = "UPDATE batches SET batch_number = ?, expiry_date = ? WHERE id = ?"
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (batch_number, expiry_date, batch_id))
            return cursor.rowcount > 0

