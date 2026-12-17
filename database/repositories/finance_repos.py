"""
Customer, Supplier, and Expense Repositories
"""
from database.db_manager import DatabaseManager
from utils.arabic_search import normalize_arabic, digits_only

_PHONE_DIGITS_SQL = (
    "REPLACE(REPLACE(REPLACE(REPLACE(COALESCE(phone, ''), ' ', ''), '-', ''), '+', ''), '.', '')"
)


def _phone_clause(search):
    """Matches a phone however it was typed: 0100 123 4567 == 0100-123-4567."""
    digits = digits_only(search)
    if len(digits) < 3:
        return "", []
    return " OR %s LIKE ?" % _PHONE_DIGITS_SQL, ["%%%s%%" % digits]


class CustomerRepository:
    def __init__(self):
        self.db = DatabaseManager.get_instance()

    def get_customers(self, search="", include_inactive=False):
        query = "SELECT * FROM customers WHERE 1=1"
        params = []
        if not include_inactive:
            query += " AND COALESCE(is_active, 1) = 1"
        if search and search.strip():
            norm_s = normalize_arabic(search)
            p = f"%{norm_s}%"
            raw_p = f"%{search.strip()}%"
            phone_clause, phone_params = _phone_clause(search)
            query += f""" AND (
                NORM_AR(name) LIKE ?
                OR NORM_AR(phone) LIKE ?
                OR NORM_AR(code) LIKE ?
                OR NORM_AR(address) LIKE ?
                OR name LIKE ?
                OR phone LIKE ?
                OR code LIKE ?{phone_clause}
            )"""
            params.extend([p, p, p, p, raw_p, raw_p, raw_p] + phone_params)
        query += " ORDER BY id DESC"
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return [dict(r) for r in cursor.fetchall()]

    def get_customer_by_id(self, cust_id):
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM customers WHERE id = ?", (cust_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def generate_next_code(self):
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) as cnt FROM customers")
            cnt = cursor.fetchone()["cnt"]
            return f"CUST-{cnt + 1:03d}"

    def add_customer(self, code, name, phone, address, initial_balance=0.0, notes=""):
        if not code or not code.strip():
            code = self.generate_next_code()
        query = "INSERT INTO customers (code, name, phone, address, balance, notes, is_active) VALUES (?, ?, ?, ?, ?, ?, 1)"
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (code.strip(), name.strip(), phone.strip(), address.strip(), float(initial_balance or 0.0), notes.strip()))
            return cursor.lastrowid

    def update_customer(self, cust_id, name, phone, address, notes="", code=None, balance=None):
        with self.db.connection() as conn:
            cursor = conn.cursor()
            if code is not None and balance is not None:
                cursor.execute(
                    "UPDATE customers SET code = ?, name = ?, phone = ?, address = ?, balance = ?, notes = ? WHERE id = ?",
                    (code.strip(), name.strip(), phone.strip(), address.strip(), float(balance), notes.strip(), cust_id)
                )
            elif code is not None:
                cursor.execute(
                    "UPDATE customers SET code = ?, name = ?, phone = ?, address = ?, notes = ? WHERE id = ?",
                    (code.strip(), name.strip(), phone.strip(), address.strip(), notes.strip(), cust_id)
                )
            else:
                cursor.execute(
                    "UPDATE customers SET name = ?, phone = ?, address = ?, notes = ? WHERE id = ?",
                    (name.strip(), phone.strip(), address.strip(), notes.strip(), cust_id)
                )
            return cursor.rowcount > 0

    def get_customer_deletion_status(self, cust_id: int) -> dict:
        """
        Inspects all foreign-key relationships and balances before allowing customer deletion.
        Allow deletion only if balance is zero (abs(balance) <= 0.001).
        If balance != 0, block deletion with a clear message.
        If balance == 0, can_delete is True. has_history indicates if historical transactions exist.
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM customers WHERE id = ?", (cust_id,))
            cust = cursor.fetchone()
            if not cust:
                return {
                    "exists": False,
                    "can_delete": False,
                    "has_history": False,
                    "invoice_count": 0,
                    "payment_count": 0,
                    "balance": 0.0,
                    "reason": "سجل العميل غير موجود.",
                }

            cursor.execute("SELECT COUNT(*) FROM sales_invoices WHERE customer_id = ?", (cust_id,))
            invoice_count = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM customer_payments WHERE customer_id = ?", (cust_id,))
            payment_count = cursor.fetchone()[0]

            balance = float(cust["balance"] or 0.0)
            has_history = (invoice_count > 0) or (payment_count > 0)

            if abs(balance) > 0.001:
                return {
                    "exists": True,
                    "name": cust["name"],
                    "can_delete": False,
                    "has_history": has_history,
                    "invoice_count": invoice_count,
                    "payment_count": payment_count,
                    "balance": balance,
                    "reason": (
                        f"لا يمكن حذف العميل «{cust['name']}» لوجود رصيد مالي قائم بقيمة ({balance:,.2f} جنيه).\n\n"
                        f"يجب أولاً تصفية وسداد الرصيد بالكامل ليصبح صفراً قبل إتمام الحذف."
                    ),
                }

            return {
                "exists": True,
                "name": cust["name"],
                "can_delete": True,
                "has_history": has_history,
                "sales_count": invoice_count,
                "invoice_count": invoice_count,
                "payment_count": payment_count,
                "balance": balance,
                "reasons": [],
                "reason": "",
            }

    def delete_customer(self, cust_id: int) -> bool:
        """
        Safely deletes or removes a customer from active management.
        - Blocked if balance != 0.
        - If balance == 0 and has historical invoices/payments: sets is_active = 0 (preserves historical invoices & statements).
        - If balance == 0 and no history: physically deletes the customer record.
        """
        status = self.get_customer_deletion_status(cust_id)
        if not status["exists"]:
            raise ValueError(status["reason"])
        if not status["can_delete"]:
            raise ValueError(status["reason"])

        with self.db.connection() as conn:
            cursor = conn.cursor()
            if status.get("has_history"):
                cursor.execute("UPDATE customers SET is_active = 0 WHERE id = ?", (cust_id,))
                return cursor.rowcount > 0
            else:
                cursor.execute("DELETE FROM customers WHERE id = ?", (cust_id,))
                return cursor.rowcount > 0

    def archive_customer(self, cust_id: int) -> bool:
        """Deactivates/archives a customer so they no longer appear in new transaction selectors while preserving history."""
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE customers SET is_active = 0 WHERE id = ?", (cust_id,))
            return cursor.rowcount > 0

    def record_payment(self, customer_id, amount, date, notes="سداد حساب"):
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO customer_payments (customer_id, amount, date, notes)
                VALUES (?, ?, ?, ?)
            """, (customer_id, amount, date, notes))
            cursor.execute("UPDATE customers SET balance = balance - ? WHERE id = ?", (amount, customer_id))
            return cursor.lastrowid

    def get_customer_invoices(self, customer_id: int) -> list[dict]:
        """
        Requirement Phase 4:
        Retrieves all saved sales invoices for a specific customer with:
        - invoice_number
        - date
        - exact transaction time (from invoice_time or created_at)
        - total
        - discount amount and percentage
        - paid_amount
        - remaining_amount
        - payment_type
        - notes
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT 
                    id,
                    invoice_number,
                    date,
                    COALESCE(invoice_time, '') as invoice_time,
                    COALESCE(created_at, '') as created_at,
                    subtotal,
                    discount,
                    discount_type,
                    discount_percent,
                    total,
                    paid_amount,
                    remaining_amount,
                    payment_type,
                    notes
                FROM sales_invoices
                WHERE customer_id = ?
                ORDER BY date DESC, id DESC
            """, (customer_id,))
            rows = cursor.fetchall()
            results = []
            for r in rows:
                d = dict(r)
                inv_time = d.get("invoice_time") or ""
                if not inv_time and d.get("created_at"):
                    parts = str(d["created_at"]).strip().split()
                    if len(parts) > 1:
                        inv_time = parts[1]
                d["display_time"] = inv_time
                results.append(d)
            return results

    @staticmethod
    def _customer_event_time(ev) -> str:
        """
        The clock time of a movement. Payments carry no time column of their own, so
        their creation time is used; without it a payment would sort above the invoice
        it settles on the same day and the running balance would be read in the wrong
        order.
        """
        t = str(ev.get("time") or "").strip()
        if t:
            return t
        created = str(ev.get("created_at") or "").strip()
        parts = created.split()
        return parts[1] if len(parts) > 1 else ""

    @classmethod
    def _customer_event_sort_key(cls, ev):
        """Chronological order of a customer's account movements (one definition)."""
        d = ev.get("date") or ""
        t = cls._customer_event_time(ev)
        c = ev.get("created_at") or ""
        # The invoice comes before the payment made for it at the same moment.
        type_prio = 0 if ev["type"] == "SALE" else (1 if ev["type"] == "PAYMENT" else 2)
        return (d, t, type_prio, c, ev.get("id") or 0)

    def _customer_events(self, cursor, customer_id: int) -> list[dict]:
        """
        Every movement on a customer's account: sales invoices (debit), payments and
        sales returns (credit). The statement and the previous-balance line both read
        the account through this method, so they can never count different events.
        """
        # 1. Sales Invoices
        cursor.execute("""
            SELECT 'SALE' as type, id, invoice_number as ref, date,
                   COALESCE(invoice_time, '') as time,
                   COALESCE(created_at, '') as created_at,
                   total as debit, 0.0 as credit,
                   notes
            FROM sales_invoices
            WHERE customer_id = ?
        """, (customer_id,))
        sales = [dict(r) for r in cursor.fetchall()]

        # 2. Customer Payments
        # A payment made at the till for an invoice carries the invoice's own business
        # time, so it always sorts right after that invoice. Its created_at is the
        # machine's clock (UTC in SQLite), which would otherwise place it above the
        # invoice it settles and read the balance in the wrong order.
        cursor.execute("""
            SELECT 'PAYMENT' as type, p.id,
                   COALESCE(p.invoice_id, '') as ref, p.date,
                   COALESCE(s.invoice_time, '') as time,
                   COALESCE(p.created_at, '') as created_at,
                   0.0 as debit, p.amount as credit,
                   p.notes
            FROM customer_payments p
            LEFT JOIN sales_invoices s ON s.id = p.invoice_id
            WHERE p.customer_id = ?
        """, (customer_id,))
        payments = [dict(r) for r in cursor.fetchall()]

        # 3. Sales Returns
        cursor.execute("""
            SELECT 'RETURN' as type, id,
                   return_number as ref, return_date as date,
                   COALESCE(return_time, '') as time,
                   COALESCE(created_at, '') as created_at,
                   0.0 as debit, total_refund as credit,
                   COALESCE(notes, reason, '') as notes
            FROM sales_returns
            WHERE customer_id = ?
        """, (customer_id,))
        returns = [dict(r) for r in cursor.fetchall()]

        events = sales + payments + returns
        events.sort(key=self._customer_event_sort_key)
        return events

    def get_balance_before_invoice(self, customer_id: int, invoice_id: int) -> float:
        """
        What the customer owed the shop immediately before this sales invoice was
        written: the running balance on the statement at the row just above it.

        Stable over time. Paying the invoice afterwards does not change it, so a
        reprint of an old invoice shows the same previous balance it showed on the
        day it was issued.
        """
        if not customer_id or not invoice_id:
            return 0.0
        with self.db.connection() as conn:
            cursor = conn.cursor()
            events = self._customer_events(cursor, customer_id)
            if not events:
                return 0.0

            # The opening balance (رصيد افتتاحي) is not a ledger row; it exists only
            # inside customers.balance. Deriving it here keeps it counted.
            cursor.execute("SELECT balance FROM customers WHERE id = ?", (customer_id,))
            row = cursor.fetchone()
            if row is None:
                return 0.0
            current_balance = float(row["balance"] or 0.0)

            def effect(ev) -> float:
                return float(ev["debit"] or 0.0) - float(ev["credit"] or 0.0)

            opening = current_balance - sum(effect(ev) for ev in events)

            target_key = None
            for ev in events:
                if ev["type"] == "SALE" and ev.get("id") == invoice_id:
                    target_key = self._customer_event_sort_key(ev)
                    break
            if target_key is None:
                return 0.0

            before = opening
            for ev in events:
                if self._customer_event_sort_key(ev) < target_key:
                    before += effect(ev)
            return round(before, 2)

    def get_customer_ledger(self, customer_id: int, start_date: str = None, end_date: str = None) -> list[dict]:
        """
        Requirement Phase 4:
        Returns chronological statement of account (كشف حساب عميل)
        including sales invoices, payments, and returns with running balance.
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            events = self._customer_events(cursor, customer_id)

            running_balance = 0.0
            ledger = []

            for ev in events:
                deb = float(ev["debit"] or 0.0)
                crd = float(ev["credit"] or 0.0)
                running_balance += (deb - crd)

                ev_date = ev.get("date") or ""
                if start_date and ev_date < start_date:
                    continue
                if end_date and ev_date > end_date:
                    continue

                ev_type = ev["type"]
                if ev_type == "SALE":
                    type_display = "فاتورة مبيعات"
                elif ev_type == "RETURN":
                    type_display = "مرتجع مبيعات"
                else:
                    type_display = "سداد دفعة نقدية"

                time_str = ev.get("time") or ""
                if not time_str and ev.get("created_at"):
                    parts = str(ev["created_at"]).strip().split()
                    if len(parts) > 1:
                        time_str = parts[1]

                display_date = f"{ev_date} {time_str}".strip() if time_str else ev_date

                ledger.append({
                    "date": display_date,
                    "raw_date": ev_date,
                    "time": time_str,
                    "type": ev_type,
                    "type_display": type_display,
                    "reference": ev["ref"] or "-",
                    "notes": ev.get("notes") or "",
                    "debit": deb,
                    "credit": crd,
                    "balance": round(running_balance, 2),
                })

            return ledger


class SupplierRepository:
    def __init__(self):
        self.db = DatabaseManager.get_instance()

    def get_suppliers(self, search="", include_inactive=False):
        query = "SELECT * FROM suppliers WHERE 1=1"
        params = []
        if not include_inactive:
            query += " AND COALESCE(is_active, 1) = 1"
        if search and search.strip():
            norm_s = normalize_arabic(search)
            p = f"%{norm_s}%"
            raw_p = f"%{search.strip()}%"
            phone_clause, phone_params = _phone_clause(search)
            query += f""" AND (
                NORM_AR(name) LIKE ?
                OR NORM_AR(phone) LIKE ?
                OR NORM_AR(company) LIKE ?
                OR NORM_AR(code) LIKE ?
                OR NORM_AR(address) LIKE ?
                OR name LIKE ?
                OR phone LIKE ?
                OR company LIKE ?
                OR code LIKE ?{phone_clause}
            )"""
            params.extend([p, p, p, p, p, raw_p, raw_p, raw_p, raw_p] + phone_params)
        query += " ORDER BY id DESC"
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return [dict(r) for r in cursor.fetchall()]

    def get_supplier_by_id(self, sup_id):
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM suppliers WHERE id = ?", (sup_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def generate_next_code(self):
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) as cnt FROM suppliers")
            cnt = cursor.fetchone()["cnt"]
            return f"SUP-{cnt + 1:03d}"

    def add_supplier(self, code, name, phone, address, company="", initial_balance=0.0, notes=""):
        if not code or not code.strip():
            code = self.generate_next_code()
        query = "INSERT INTO suppliers (code, name, phone, address, company, balance, notes, is_active) VALUES (?, ?, ?, ?, ?, ?, ?, 1)"
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (code.strip(), name.strip(), phone.strip(), address.strip(), company.strip(), float(initial_balance or 0.0), notes.strip()))
            return cursor.lastrowid

    def update_supplier(self, sup_id, name, phone, address, company="", notes="", code=None, balance=None):
        with self.db.connection() as conn:
            cursor = conn.cursor()
            if code is not None and balance is not None:
                cursor.execute(
                    "UPDATE suppliers SET code = ?, name = ?, phone = ?, address = ?, company = ?, balance = ?, notes = ? WHERE id = ?",
                    (code.strip(), name.strip(), phone.strip(), address.strip(), company.strip(), float(balance), notes.strip(), sup_id)
                )
            elif code is not None:
                cursor.execute(
                    "UPDATE suppliers SET code = ?, name = ?, phone = ?, address = ?, company = ?, notes = ? WHERE id = ?",
                    (code.strip(), name.strip(), phone.strip(), address.strip(), company.strip(), notes.strip(), sup_id)
                )
            else:
                cursor.execute(
                    "UPDATE suppliers SET name = ?, phone = ?, address = ?, company = ?, notes = ? WHERE id = ?",
                    (name.strip(), phone.strip(), address.strip(), company.strip(), notes.strip(), sup_id)
                )
            return cursor.rowcount > 0

    def get_supplier_deletion_status(self, sup_id: int) -> dict:
        """
        Inspects all foreign-key relationships and balances before allowing supplier deletion.
        Protects historical purchase_invoices, supplier_payments, batches, and non-zero balances.
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM suppliers WHERE id = ?", (sup_id,))
            sup = cursor.fetchone()
            if not sup:
                return {
                    "exists": False,
                    "can_delete": False,
                    "has_history": False,
                    "purchase_count": 0,
                    "payment_count": 0,
                    "batch_count": 0,
                    "balance": 0.0,
                    "reason": "سجل المورد غير موجود.",
                }

            cursor.execute("SELECT COUNT(*) FROM purchase_invoices WHERE supplier_id = ?", (sup_id,))
            purchase_count = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM supplier_payments WHERE supplier_id = ?", (sup_id,))
            payment_count = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM batches WHERE supplier_id = ?", (sup_id,))
            batch_count = cursor.fetchone()[0]

            balance = float(sup["balance"] or 0.0)
            has_history = (purchase_count > 0) or (payment_count > 0) or (batch_count > 0)

            if abs(balance) > 0.001:
                return {
                    "exists": True,
                    "name": sup["name"],
                    "can_delete": False,
                    "has_history": has_history,
                    "purchase_count": purchase_count,
                    "payment_count": payment_count,
                    "batch_count": batch_count,
                    "balance": balance,
                    "reason": (
                        f"لا يمكن حذف المورد «{sup['name']}» لوجود رصيد مالي قائم بقيمة ({balance:,.2f} جنيه).\n\n"
                        f"يجب أولاً تصفية وسداد المستحقات بالكامل ليصبح الرصيد صفراً قبل إتمام الحذف."
                    ),
                }

            return {
                "exists": True,
                "name": sup["name"],
                "can_delete": True,
                "has_history": has_history,
                "purchase_count": purchase_count,
                "payment_count": payment_count,
                "batch_count": batch_count,
                "balance": balance,
                "reasons": [],
                "reason": "",
            }

    def delete_supplier(self, sup_id: int) -> bool:
        """
        Safely deletes or removes a supplier from active management.
        - Blocked if balance != 0.
        - If balance == 0 and has historical records: sets is_active = 0 (preserves historical purchase invoices & records).
        - If balance == 0 and no history: physically deletes the supplier record.
        """
        status = self.get_supplier_deletion_status(sup_id)
        if not status["exists"]:
            raise ValueError(status["reason"])
        if not status["can_delete"]:
            raise ValueError(status["reason"])

        with self.db.connection() as conn:
            cursor = conn.cursor()
            if status.get("has_history"):
                cursor.execute("UPDATE suppliers SET is_active = 0 WHERE id = ?", (sup_id,))
                return cursor.rowcount > 0
            else:
                cursor.execute("DELETE FROM suppliers WHERE id = ?", (sup_id,))
                return cursor.rowcount > 0

    def archive_supplier(self, sup_id: int) -> bool:
        """Deactivates/archives a supplier so they no longer appear in new purchase selectors while preserving history."""
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE suppliers SET is_active = 0 WHERE id = ?", (sup_id,))
            return cursor.rowcount > 0

    def record_payment(self, supplier_id, amount, date, notes="سداد مستحقات مورد"):
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO supplier_payments (supplier_id, amount, date, notes)
                VALUES (?, ?, ?, ?)
            """, (supplier_id, amount, date, notes))
            cursor.execute("UPDATE suppliers SET balance = balance - ? WHERE id = ?", (amount, supplier_id))
            return cursor.lastrowid

    def get_supplier_purchases(self, supplier_id: int) -> list[dict]:
        """
        Requirement Phase 5:
        Retrieves all saved purchase invoices for a specific supplier with:
        - invoice_number
        - date
        - exact transaction time (from created_at)
        - total
        - paid_amount
        - remaining_amount
        - notes
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT 
                    id,
                    invoice_number,
                    supplier_id,
                    date,
                    COALESCE(created_at, '') as created_at,
                    subtotal,
                    discount,
                    total,
                    paid_amount,
                    remaining_amount,
                    notes
                FROM purchase_invoices
                WHERE supplier_id = ?
                ORDER BY date DESC, id DESC
            """, (supplier_id,))
            rows = cursor.fetchall()
            results = []
            for r in rows:
                d = dict(r)
                pur_time = ""
                if d.get("created_at"):
                    parts = str(d["created_at"]).strip().split()
                    if len(parts) > 1:
                        pur_time = parts[1]
                d["display_time"] = pur_time
                results.append(d)
            return results

    def get_supplier_ledger(self, supplier_id: int, start_date: str = None, end_date: str = None) -> list[dict]:
        """
        Requirement Phase 5:
        Returns chronological statement of account (كشف حساب مورد)
        including invoices (debit to store / credit to supplier), payments (paid to supplier),
        and running balance.
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM suppliers WHERE id = ?", (supplier_id,))
            sup = cursor.fetchone()
            if not sup:
                return []

            cursor.execute("""
                SELECT 'PURCHASE' as type, id, invoice_number as ref, date,
                       total as amount, notes, COALESCE(created_at, '') as created_at
                FROM purchase_invoices
                WHERE supplier_id = ?
            """, (supplier_id,))
            purchases = [dict(r) for r in cursor.fetchall()]

            cursor.execute("""
                SELECT 'PAYMENT' as type, id, COALESCE(purchase_id, '') as ref, date,
                       amount, notes, COALESCE(created_at, '') as created_at
                FROM supplier_payments
                WHERE supplier_id = ?
            """, (supplier_id,))
            payments = [dict(r) for r in cursor.fetchall()]

            events = purchases + payments

            def sort_key(ev):
                d = ev.get("date") or ""
                c = ev.get("created_at") or ""
                return (d, c, ev.get("id") or 0)

            events.sort(key=sort_key)

            running_balance = 0.0
            ledger = []
            for ev in events:
                if ev["type"] == "PURCHASE":
                    debit = float(ev["amount"]) # Added to what store owes supplier
                    credit = 0.0
                    running_balance += debit
                    type_display = "فاتورة توريد / مشتريات"
                else:
                    debit = 0.0
                    credit = float(ev["amount"]) # Paid to supplier
                    running_balance -= credit
                    type_display = "سداد دفعة للمورد"

                ev_date = ev.get("date") or ""
                if start_date and ev_date < start_date:
                    continue
                if end_date and ev_date > end_date:
                    continue

                time_str = ""
                if ev.get("created_at"):
                    parts = str(ev["created_at"]).strip().split()
                    if len(parts) > 1:
                        time_str = parts[1]

                display_date = f"{ev_date} {time_str}".strip() if time_str else ev_date

                ledger.append({
                    "date": display_date,
                    "raw_date": ev_date,
                    "time": time_str,
                    "type": ev["type"],
                    "type_display": type_display,
                    "reference": ev["ref"] or "-",
                    "notes": ev.get("notes") or "",
                    "debit": debit,
                    "credit": credit,
                    "balance": round(running_balance, 2),
                })
            return ledger


class ExpenseRepository:
    def __init__(self):
        self.db = DatabaseManager.get_instance()

    def get_expense_categories(self) -> list[str]:
        """
        Returns all expense categories (independent of agricultural product categories),
        including default categories and any custom categories previously saved.
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM expense_categories ORDER BY id ASC")
            cats = [r["name"] for r in cursor.fetchall() if r["name"]]

            cursor.execute("SELECT DISTINCT category FROM expenses WHERE category IS NOT NULL AND TRIM(category) != ''")
            for r in cursor.fetchall():
                c_name = r["category"].strip()
                if c_name and c_name not in cats:
                    cats.append(c_name)
            return cats

    def add_expense_category(self, name: str, strict: bool = False) -> str:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("يرجى إدخال اسم تصنيف المصروف.")

        norm_target = normalize_arabic(clean_name)
        existing = self.get_expense_categories()
        for ex in existing:
            if normalize_arabic(ex) == norm_target:
                if strict:
                    raise ValueError(f"تصنيف المصروف «{ex}» موجود بالفعل.")
                return ex

        with self.db.connection() as conn:
            conn.execute("INSERT OR IGNORE INTO expense_categories (name) VALUES (?)", (clean_name,))
        return clean_name

    def get_expenses(self, start_date=None, end_date=None, category=None, search=""):
        query = "SELECT * FROM expenses WHERE 1=1"
        params = []
        if start_date:
            query += " AND date >= ?"
            params.append(start_date)
        if end_date:
            query += " AND date <= ?"
            params.append(end_date)
        if category:
            query += " AND category = ?"
            params.append(category)
        if search and search.strip():
            norm_s = normalize_arabic(search)
            p = f"%{norm_s}%"
            raw_p = f"%{search.strip()}%"
            query += """ AND (
                NORM_AR(category) LIKE ?
                OR NORM_AR(title) LIKE ?
                OR NORM_AR(COALESCE(notes, '')) LIKE ?
                OR category LIKE ?
                OR title LIKE ?
            )"""
            params.extend([p, p, p, raw_p, raw_p])
        query += " ORDER BY date DESC, id DESC"
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return [dict(r) for r in cursor.fetchall()]

    def add_expense(self, category, title, amount, date, notes="", payment_method="نقدي", created_by="مدير النظام"):
        clean_cat = (category or "").strip()
        clean_title = (title or "").strip()
        val_amount = float(amount or 0.0)

        if not clean_cat:
            raise ValueError("يرجى اختيار أو إدخال تصنيف المصروف.")
        if not clean_title:
            raise ValueError("يرجى إدخال بيان / تفاصيل المصروف.")
        if val_amount <= 0:
            raise ValueError("يجب أن يكون مبلغ المصروف أكبر من صفر.")

        saved_cat = self.add_expense_category(clean_cat, strict=False)
        clean_notes = (notes or "").strip()
        clean_method = (payment_method or "نقدي").strip() or "نقدي"

        query = """
            INSERT INTO expenses (category, title, amount, date, payment_method, notes, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (saved_cat, clean_title, val_amount, date, clean_method, clean_notes, created_by))
            return cursor.lastrowid

