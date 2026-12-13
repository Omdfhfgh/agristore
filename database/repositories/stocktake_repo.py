"""
Stocktaking Repository (جرد المخزون)
====================================
Snapshots the system quantity of every active product, saves a counted session with
its lines, and posts one stock adjustment per item whose counted quantity differs from
the system quantity so the batches match what is physically on the shelf.

Everything a save does (session row, lines, batch quantities, stock movements) runs in a
single transaction, so a failure leaves the inventory untouched.
"""
from datetime import datetime

from database.db_manager import DatabaseManager


class StocktakeRepository:
    def __init__(self):
        self.db = DatabaseManager.get_instance()

    # ------------------------------------------------------------------ #
    # Snapshot
    # ------------------------------------------------------------------ #
    def build_snapshot(self):
        """
        Returns one row per active product with the quantity the system holds right now:
        the sum of remaining quantities across its batches (expired batches included,
        because a physical count sees what is on the shelf).
        """
        query = """
            SELECT
                p.id AS product_id,
                COALESCE(p.code, '') AS code,
                p.name AS name,
                COALESCE(u.name, '') AS unit_name,
                COALESCE(p.purchase_price, 0.0) AS unit_cost,
                COALESCE(SUM(CASE WHEN b.quantity_remaining > 0 THEN b.quantity_remaining ELSE 0.0 END), 0.0) AS system_quantity
            FROM products p
            LEFT JOIN units u ON p.base_unit_id = u.id
            LEFT JOIN batches b ON b.product_id = p.id
            WHERE COALESCE(p.is_active, 1) = 1
            GROUP BY p.id
            ORDER BY p.name COLLATE NOCASE
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query)
            return [dict(row) for row in cursor.fetchall()]

    # ------------------------------------------------------------------ #
    # Save
    # ------------------------------------------------------------------ #
    def save_session(self, lines, operator="مدير النظام", notes=""):
        """
        Saves the count. `lines` is a list of dicts with product_id, product_code,
        product_name, unit_name, system_quantity, counted_quantity, unit_cost, notes.

        For every line whose counted quantity differs from the system quantity it adjusts
        the batches and writes one 'ADJUSTMENT' stock movement referencing this session.
        Returns a summary dict.
        """
        stamp = datetime.now()
        applied = []

        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COALESCE(MAX(id), 0) + 1 AS next_id FROM stocktake_sessions")
            next_id = int(cursor.fetchone()["next_id"])
            session_number = f"JRD-{1000 + next_id}"

            prepared = []
            for line in lines:
                system_qty = float(line.get("system_quantity") or 0.0)
                counted_qty = float(line.get("counted_quantity") or 0.0)
                unit_cost = float(line.get("unit_cost") or 0.0)
                difference = round(counted_qty - system_qty, 4)
                prepared.append({
                    "product_id": line.get("product_id"),
                    "product_code": line.get("product_code") or "",
                    "product_name": line.get("product_name") or "",
                    "unit_name": line.get("unit_name") or "",
                    "system_quantity": system_qty,
                    "counted_quantity": counted_qty,
                    "difference": difference,
                    "unit_cost": unit_cost,
                    "value": round(difference * unit_cost, 2),
                    "notes": (line.get("notes") or "").strip(),
                })

            diff_lines = [p for p in prepared if abs(p["difference"]) > 1e-9]
            total_surplus = round(sum(p["value"] for p in diff_lines if p["difference"] > 0), 2)
            total_shortage = round(sum(p["value"] for p in diff_lines if p["difference"] < 0), 2)

            cursor.execute("""
                INSERT INTO stocktake_sessions (
                    session_number, session_date, session_time, items_count, diff_items_count,
                    total_surplus_value, total_shortage_value, net_value, notes, operator
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                session_number,
                stamp.strftime("%Y-%m-%d"),
                stamp.strftime("%H:%M:%S"),
                len(prepared),
                len(diff_lines),
                total_surplus,
                total_shortage,
                round(total_surplus + total_shortage, 2),
                (notes or "").strip(),
                operator or "مدير النظام",
            ))
            session_id = cursor.lastrowid

            for item in prepared:
                cursor.execute("""
                    INSERT INTO stocktake_lines (
                        session_id, product_id, product_code, product_name, unit_name,
                        system_quantity, counted_quantity, difference, unit_cost, value, notes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    session_id, item["product_id"], item["product_code"], item["product_name"],
                    item["unit_name"], item["system_quantity"], item["counted_quantity"],
                    item["difference"], item["unit_cost"], item["value"], item["notes"],
                ))

                if abs(item["difference"]) > 1e-9:
                    self._apply_adjustment(cursor, session_id, session_number, item, operator)
                    applied.append({
                        "product_name": item["product_name"],
                        "difference": item["difference"],
                        "unit_name": item["unit_name"],
                    })

            return {
                "session_id": session_id,
                "session_number": session_number,
                "session_date": stamp.strftime("%Y-%m-%d"),
                "session_time": stamp.strftime("%H:%M:%S"),
                "items_count": len(prepared),
                "diff_items_count": len(diff_lines),
                "applied_count": len(applied),
                "total_surplus_value": total_surplus,
                "total_shortage_value": total_shortage,
                "net_value": round(total_surplus + total_shortage, 2),
                "applied": applied,
            }

    def _apply_adjustment(self, cursor, session_id, session_number, item, operator):
        """Moves the batches to the counted quantity and records the stock movement."""
        product_id = item["product_id"]
        difference = item["difference"]
        remaining = abs(difference)
        movement_qty = 0.0
        last_batch_id = None
        unit = (item.get("unit_name") or "").strip()
        reason = (
            f"تسوية جرد {session_number}: "
            f"{'زيادة' if difference > 0 else 'عجز'} {abs(difference):g}"
            + (f" {unit}" if unit else "")
        )

        cursor.execute("""
            SELECT id, quantity_remaining, purchase_cost
            FROM batches
            WHERE product_id = ?
            ORDER BY
                CASE WHEN expiry_date IS NULL OR TRIM(expiry_date) = '' THEN 1 ELSE 0 END ASC,
                date(expiry_date) ASC, id ASC
        """, (product_id,))
        batches = [dict(r) for r in cursor.fetchall()]

        if difference < 0:
            for batch in batches:
                if remaining <= 1e-9:
                    break
                available = float(batch["quantity_remaining"] or 0.0)
                if available <= 0:
                    continue
                take = min(available, remaining)
                cursor.execute(
                    "UPDATE batches SET quantity_remaining = MAX(0, quantity_remaining - ?) WHERE id = ?",
                    (take, batch["id"]),
                )
                remaining -= take
                movement_qty -= take
                last_batch_id = batch["id"]
        else:
            if batches:
                target = batches[-1]["id"]
                cursor.execute(
                    "UPDATE batches SET quantity_remaining = quantity_remaining + ? WHERE id = ?",
                    (remaining, target),
                )
                last_batch_id = target
            else:
                cursor.execute("""
                    INSERT INTO batches (
                        product_id, batch_number, expiry_date, quantity_received,
                        quantity_remaining, purchase_cost
                    ) VALUES (?, ?, NULL, ?, ?, ?)
                """, (
                    product_id,
                    f"جرد-{session_number}",
                    remaining,
                    remaining,
                    item["unit_cost"],
                ))
                last_batch_id = cursor.lastrowid
            movement_qty += remaining

        cursor.execute("""
            INSERT INTO stock_movements (
                product_id, batch_id, movement_type, quantity, unit_cost,
                reference_type, reference_id, notes, operator
            ) VALUES (?, ?, 'ADJUSTMENT', ?, ?, 'STOCKTAKE', ?, ?, ?)
        """, (
            product_id, last_batch_id, movement_qty, item["unit_cost"],
            session_id, reason, operator or "مدير النظام",
        ))

    # ------------------------------------------------------------------ #
    # History
    # ------------------------------------------------------------------ #
    def get_sessions(self, limit=200):
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, session_number, session_date, session_time, items_count,
                       diff_items_count, total_surplus_value, total_shortage_value,
                       net_value, notes, operator
                FROM stocktake_sessions
                ORDER BY id DESC
                LIMIT ?
            """, (limit,))
            return [dict(row) for row in cursor.fetchall()]

    def get_session(self, session_id):
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM stocktake_sessions WHERE id = ?", (session_id,))
            row = cursor.fetchone()
            if not row:
                return None, []
            session = dict(row)
            cursor.execute("""
                SELECT product_code, product_name, unit_name, system_quantity,
                       counted_quantity, difference, unit_cost, value, notes
                FROM stocktake_lines
                WHERE session_id = ?
                ORDER BY id
            """, (session_id,))
            return session, [dict(r) for r in cursor.fetchall()]
