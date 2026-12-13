"""
Sales Repository
Handles sales transactions, strict non-expired FEFO batch stock deductions,
multi-batch allocations, percentage/amount discounts, sales returns,
customer debt balance updates, and stock movement logging.
"""
from datetime import datetime, date
from database.db_manager import DatabaseManager
from utils.arabic_search import normalize_arabic


class SalesRepository:
    def __init__(self):
        self.db = DatabaseManager.get_instance()
        # Last money settlement applied by create_sales_return (cash refund / customer credit),
        # exposed so the UI can confirm exactly what happened.
        self.last_return_settlement = []

    def generate_invoice_number(self):
        year = date.today().year
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM sales_invoices WHERE invoice_number LIKE ?", (f"INV-{year}-%",))
            count = cursor.fetchone()[0] + 1
            candidate = f"INV-{year}-{count:04d}"
            while True:
                cursor.execute("SELECT 1 FROM sales_invoices WHERE invoice_number = ?", (candidate,))
                if not cursor.fetchone():
                    return candidate
                count += 1
                candidate = f"INV-{year}-{count:04d}"

    def generate_return_number(self, cursor=None):
        year = date.today().year
        if cursor is not None:
            cursor.execute("SELECT COUNT(*) FROM sales_returns WHERE return_number LIKE ?", (f"RET-{year}-%",))
            count = cursor.fetchone()[0] + 1
            candidate = f"RET-{year}-{count:04d}"
            while True:
                cursor.execute("SELECT 1 FROM sales_returns WHERE return_number = ?", (candidate,))
                if not cursor.fetchone():
                    return candidate
                count += 1
                candidate = f"RET-{year}-{count:04d}"

        with self.db.connection() as conn:
            cur = conn.cursor()
            return self.generate_return_number(cur)

    @staticmethod
    def calculate_percentage_discount(subtotal: float, discount_percent: float) -> tuple[float, float]:
        """
        Calculates (monetary_discount, net_total) from subtotal and discount percentage (0-100).
        """
        sub = max(0.0, float(subtotal or 0.0))
        pct = float(discount_percent or 0.0)
        if pct < -1e-9 or pct > 100.0 + 1e-9:
            raise ValueError("نسبة الخصم يجب أن تكون بين 0% و 100%.")
        pct = max(0.0, min(100.0, pct))
        disc_amount = round(sub * (pct / 100.0), 2)
        net_total = round(max(0.0, sub - disc_amount), 2)
        return disc_amount, net_total

    @staticmethod
    def format_discount_display(inv: dict) -> str:
        """
        Formats invoice discount for display while preserving historical fixed-amount discounts.
        """
        disc_val = float(inv.get("discount") or 0.0)
        disc_type = str(inv.get("discount_type") or "AMOUNT").upper()
        disc_pct = float(inv.get("discount_percent") or 0.0)
        if disc_val <= 0 and disc_pct <= 0:
            return "0.00 ج.م (0%)"
        if disc_type == "PERCENT":
            return f"{disc_val:,.2f} ج.م ({disc_pct:g}%)"
        return f"{disc_val:,.2f} ج.م"

    def create_sale(self, invoice_data, lines, operator="مدير النظام"):
        """
        Executes an atomic transaction for a sale:
        1. Inserts sales_invoices (supporting percentage discount and historical amount discount)
        2. Deducts quantity from non-expired batches using strict FEFO (earliest expiry first)
        3. Inserts sales_invoice_lines with historical unit_cost
        4. Records per-batch deductions in sales_batch_allocations
        5. Logs stock movements
        6. Updates customer balance if credit / debt remains
        """
        if not lines:
            raise ValueError("لا يمكن حفظ فاتورة فارغة بدون أصناف.")

        inv_number = (invoice_data.get("invoice_number") or "").strip()
        if not inv_number:
            inv_number = self.generate_invoice_number()
        else:
            with self.db.connection() as check_conn:
                c_cur = check_conn.cursor()
                c_cur.execute("SELECT 1 FROM sales_invoices WHERE invoice_number = ?", (inv_number,))
                if c_cur.fetchone():
                    inv_number = self.generate_invoice_number()

        now_local = datetime.now()
        inv_date = invoice_data.get("date") or now_local.strftime("%Y-%m-%d")
        inv_time = (invoice_data.get("invoice_time") or now_local.strftime("%H:%M:%S")).strip()
        created_at_local = f"{inv_date} {inv_time}"

        calc_subtotal = sum(float(item["quantity"]) * float(item["unit_price"]) for item in lines)
        subtotal = float(invoice_data.get("subtotal", calc_subtotal))

        has_pct = "discount_percent" in invoice_data and invoice_data.get("discount_percent") is not None
        explicit_type = str(invoice_data.get("discount_type") or "").strip().upper()

        if has_pct or explicit_type == "PERCENT":
            discount_type = "PERCENT"
            discount_percent = float(invoice_data.get("discount_percent", 0.0) or 0.0)
            calc_disc, calc_total = self.calculate_percentage_discount(subtotal, discount_percent)
            discount = float(invoice_data.get("discount", calc_disc))
            total = float(invoice_data.get("total", max(0.0, subtotal - discount)))
        else:
            discount = float(invoice_data.get("discount", 0.0) or 0.0)
            if discount < 0 or discount > subtotal + 1e-6:
                raise ValueError("قيمة الخصم غير صالحة.")
            if discount == 0.0:
                discount_type = "PERCENT"
                discount_percent = 0.0
            else:
                discount_type = explicit_type or "AMOUNT"
                discount_percent = round((discount / subtotal) * 100.0, 2) if subtotal > 0 else 0.0
            total = float(invoice_data.get("total", max(0.0, subtotal - discount)))
        paid = float(invoice_data.get("paid_amount", total))
        customer_id = invoice_data.get("customer_id")
        customer_name = invoice_data.get("customer_name", "عميل نقدي")
        notes = invoice_data.get("notes", "")

        with self.db.connection() as conn:
            cursor = conn.cursor()

            # Automatic Customer Credit Application:
            # Check if customer has an existing credit balance (balance < 0)
            credit_applied = 0.0
            if customer_id:
                cursor.execute("SELECT balance FROM customers WHERE id = ?", (customer_id,))
                cust_row = cursor.fetchone()
                if cust_row and cust_row["balance"] is not None:
                    cust_bal = float(cust_row["balance"])
                    if cust_bal < -1e-6:
                        avail_credit = round(abs(cust_bal), 2)
                        unpaid_before_credit = max(0.0, round(total - paid, 2))
                        credit_applied = min(avail_credit, unpaid_before_credit)

            effective_paid = round(paid + credit_applied, 2)
            remaining = max(0.0, round(total - effective_paid, 2))

            if remaining <= 0.001:
                payment_type = "نقدي"
            elif effective_paid <= 0.001:
                payment_type = "آجل"
            else:
                payment_type = "جزئي"

            orig_pay_type = invoice_data.get("payment_type")
            if orig_pay_type and orig_pay_type not in ("نقدي", "آجل", "جزئي", "دفع جزئي"):
                payment_type = orig_pay_type

            invoice_notes = notes
            if credit_applied > 0:
                credit_tag = f"تم خصم {credit_applied:,.2f} ج.م من رصيد العميل الدائن/المقدم"
                invoice_notes = f"{invoice_notes} ({credit_tag})".strip() if invoice_notes else credit_tag

            # Insert invoice with exact local creation date, time, and discount metadata
            cursor.execute("""
                INSERT INTO sales_invoices (
                    invoice_number, date, invoice_time, customer_id, customer_name, subtotal,
                    discount, discount_type, discount_percent, total, paid_amount, remaining_amount,
                    credit_applied, payment_type, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (inv_number, inv_date, inv_time, customer_id, customer_name, subtotal, discount,
                  discount_type, discount_percent, total, effective_paid, remaining,
                  round(credit_applied, 2), payment_type, invoice_notes, created_at_local))

            invoice_id = cursor.lastrowid

            # Process lines using strict non-expired FEFO
            for item in lines:
                product_id = item["product_id"]
                req_qty = float(item["quantity"])
                if req_qty <= 0:
                    raise ValueError("يجب أن تكون الكمية المباعة أكبر من صفر.")
                unit_name = item.get("unit_name", "عبوة")
                unit_price = float(item["unit_price"])
                total_line_price = req_qty * unit_price

                # Check available stock across NON-EXPIRED batches only (FEFO: earliest valid expiry first)
                cursor.execute("""
                    SELECT id, batch_number, expiry_date, quantity_remaining, purchase_cost
                    FROM batches
                    WHERE product_id = ?
                      AND quantity_remaining > 0
                      AND (
                          expiry_date IS NULL
                          OR TRIM(expiry_date) = ''
                          OR date(expiry_date) >= date('now', 'localtime')
                      )
                    ORDER BY
                        CASE WHEN expiry_date IS NULL OR TRIM(expiry_date) = '' THEN 1 ELSE 0 END ASC,
                        date(expiry_date) ASC,
                        id ASC
                """, (product_id,))
                available_batches = cursor.fetchall()

                total_avail = sum(float(b["quantity_remaining"]) for b in available_batches)
                if total_avail + 1e-9 < req_qty:
                    # Check if there is expired stock to provide an informative message
                    cursor.execute("""
                        SELECT COALESCE(SUM(quantity_remaining), 0)
                        FROM batches
                        WHERE product_id = ?
                          AND quantity_remaining > 0
                          AND expiry_date IS NOT NULL
                          AND TRIM(expiry_date) != ''
                          AND date(expiry_date) < date('now', 'localtime')
                    """, (product_id,))
                    expired_qty = float(cursor.fetchone()[0] or 0.0)
                    prod_label = item.get("product_name")
                    if not prod_label:
                        cursor.execute("SELECT name FROM products WHERE id = ?", (product_id,))
                        prow = cursor.fetchone()
                        prod_label = prow["name"] if prow else str(product_id)
                    if expired_qty > 0:
                        raise ValueError(
                            f"الكمية الصالحة للبيع من الصنف ({prod_label}) غير كافية! "
                            f"المتاح الصالح: {total_avail:g} (ويوجد {expired_qty:g} منتهي الصلاحية مستبعد تلقائياً)."
                        )
                    raise ValueError(
                        f"الكمية المطلوبة من الصنف ({prod_label}) غير متوفرة! المتاح: {total_avail:g}"
                    )

                # FEFO deduction across non-expired batches
                remaining_to_deduct = req_qty
                line_total_cost = 0.0
                primary_batch_id = None
                consumed_allocations = []

                for b in available_batches:
                    if remaining_to_deduct <= 1e-9:
                        break

                    b_id = b["id"]
                    b_avail = float(b["quantity_remaining"])
                    b_cost = float(b["purchase_cost"] or 0.0)
                    take_qty = min(remaining_to_deduct, b_avail)

                    # Update batch remaining
                    cursor.execute(
                        "UPDATE batches SET quantity_remaining = quantity_remaining - ? WHERE id = ?",
                        (take_qty, b_id)
                    )

                    # Record stock movement
                    cursor.execute("""
                        INSERT INTO stock_movements (
                            product_id, batch_id, movement_type, quantity, unit_cost,
                            reference_type, reference_id, notes, operator
                        ) VALUES (?, ?, 'SALE', ?, ?, 'SALES_INVOICE', ?, ?, ?)
                    """, (product_id, b_id, -take_qty, b_cost, invoice_id,
                          f"فاتورة مبيعات {inv_number} (تشغيلة: {b['batch_number']})", operator))

                    line_total_cost += take_qty * b_cost
                    remaining_to_deduct -= take_qty
                    if primary_batch_id is None:
                        primary_batch_id = b_id
                    consumed_allocations.append((b_id, take_qty, b_cost))

                avg_unit_cost = (line_total_cost / req_qty) if req_qty > 0 else 0.0

                # Insert sales_invoice_line
                cursor.execute("""
                    INSERT INTO sales_invoice_lines (
                        invoice_id, product_id, batch_id, unit_name, quantity,
                        unit_price, unit_cost, total_price, total_cost
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (invoice_id, product_id, primary_batch_id, unit_name, req_qty,
                      unit_price, avg_unit_cost, total_line_price, line_total_cost))
                invoice_line_id = cursor.lastrowid

                # Record exact batch allocations for multi-batch traceability and returns
                for b_id, alloc_qty, alloc_cost in consumed_allocations:
                    cursor.execute("""
                        INSERT INTO sales_batch_allocations (
                            invoice_id, invoice_line_id, product_id, batch_id,
                            quantity, returned_quantity, unit_cost
                        ) VALUES (?, ?, ?, ?, ?, 0, ?)
                    """, (invoice_id, invoice_line_id, product_id, b_id, alloc_qty, alloc_cost))

            # Update customer balance accurately, consistent with supplier credit/advance logic:
            # Net change in what customer owes the store = total - paid
            # Positive: customer debt increases
            # Negative: customer overpaid or credit applied, debt decreases / credit increases
            if customer_id:
                balance_delta = round(total - paid, 2)
                if abs(balance_delta) > 1e-6:
                    cursor.execute("UPDATE customers SET balance = balance + ? WHERE id = ?", (balance_delta, customer_id))

            # Record customer payment ONLY for actual payment received (paid > 0)
            # Never record credit_applied as a new payment, preventing credit duplication
            if customer_id and paid > 0:
                pay_method = invoice_data.get("payment_method") or invoice_data.get("payment_type") or "نقدي"
                cursor.execute("""
                    INSERT INTO customer_payments (customer_id, invoice_id, amount, date, payment_method, notes)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (customer_id, invoice_id, paid, inv_date, pay_method, f"سداد فوري لفاتورة {inv_number}"))

            return invoice_id, inv_number

    @staticmethod
    def extract_invoice_time(inv: dict) -> str:
        """
        Returns the permanently saved creation time (HH:MM:SS) for an invoice.
        Reuses invoice_time or created_at if present; never invents a time for old records without one.
        """
        raw_time = (inv.get("invoice_time") or "").strip()
        if raw_time:
            return raw_time
        created_at = str(inv.get("created_at") or "").strip()
        if " " in created_at:
            time_part = created_at.split(" ", 1)[1].strip()
            if time_part:
                return time_part[:8]
        elif "T" in created_at:
            time_part = created_at.split("T", 1)[1].strip()
            if time_part:
                return time_part[:8]
        return "غير مسجل"

    def get_sales(self, search="", start_date=None, end_date=None, limit=50, offset=0):
        query = """
            SELECT 
                s.*,
                COALESCE(c.name, s.customer_name) AS display_customer_name,
                (SELECT COUNT(*) FROM sales_invoice_lines WHERE invoice_id = s.id) AS item_count,
                (SELECT COALESCE(SUM(total_cost), 0) FROM sales_invoice_lines WHERE invoice_id = s.id) AS total_cost,
                (SELECT COALESCE(SUM(total_refund), 0) FROM sales_returns WHERE invoice_id = s.id) AS returned_total,
                (SELECT COALESCE(SUM(quantity), 0) FROM sales_returns WHERE invoice_id = s.id) AS returned_qty,
                (SELECT COALESCE(SUM(sr.quantity * COALESCE(l.unit_price, sr.unit_price)), 0)
                 FROM sales_returns sr
                 LEFT JOIN sales_invoice_lines l ON l.id = sr.invoice_line_id
                 WHERE sr.invoice_id = s.id) AS returned_subtotal
            FROM sales_invoices s
            LEFT JOIN customers c ON s.customer_id = c.id
            WHERE 1=1
        """
        params = []
        if search:
            query += " AND (s.invoice_number LIKE ? OR s.customer_name LIKE ? OR c.name LIKE ?)"
            params.extend([f"%{search}%", f"%{search}%", f"%{search}%"])
        if start_date:
            query += " AND s.date >= ?"
            params.append(start_date)
        if end_date:
            query += " AND s.date <= ?"
            params.append(end_date)

        query += " ORDER BY s.id DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            rows = []
            for r in cursor.fetchall():
                d = dict(r)
                d["display_time"] = self.extract_invoice_time(d)
                d["discount_display"] = self.format_discount_display(d)
                original_subtotal = float(d.get("subtotal") or 0.0)
                original_discount = float(d.get("discount") or 0.0)
                d["display_subtotal"] = round(max(0.0, original_subtotal - float(d.get("returned_subtotal") or 0.0)), 2)
                d["display_discount"] = round(
                    original_discount * d["display_subtotal"] / original_subtotal, 2
                ) if original_subtotal > 0 else 0.0
                d["display_total"] = round(max(0.0, float(d.get("total") or 0.0) - float(d.get("returned_total") or 0.0)), 2)
                d["display_remaining_amount"] = round(
                    d["display_total"] - float(d.get("paid_amount") or 0.0), 2
                )
                rows.append(d)
            return rows

    def get_sale_by_id(self, invoice_id):
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    s.*,
                    COALESCE(c.name, s.customer_name) AS display_customer_name,
                    c.phone AS customer_phone,
                    c.address AS customer_address,
                    c.notes AS customer_notes
                FROM sales_invoices s
                LEFT JOIN customers c ON s.customer_id = c.id
                WHERE s.id = ?
            """, (invoice_id,))
            inv = cursor.fetchone()
            if not inv:
                return None
            result = dict(inv)
            result["display_time"] = self.extract_invoice_time(result)
            result["discount_display"] = self.format_discount_display(result)
            # Part of paid_amount that came from the customer's credit balance (never cash)
            result["credit_applied"] = round(float(result.get("credit_applied") or 0.0), 2)
            result["cash_paid_amount"] = round(
                max(0.0, float(result.get("paid_amount") or 0.0) - result["credit_applied"]), 2
            )

            # Get lines with returned quantities
            cursor.execute("""
                SELECT 
                    l.*,
                    p.name AS product_name,
                    p.code AS product_code,
                    b.batch_number,
                    b.expiry_date,
                    COALESCE((
                        SELECT SUM(sr.quantity)
                        FROM sales_returns sr
                        WHERE sr.invoice_line_id = l.id
                    ), 0) AS returned_quantity
                FROM sales_invoice_lines l
                JOIN products p ON l.product_id = p.id
                LEFT JOIN batches b ON l.batch_id = b.id
                WHERE l.invoice_id = ?
                ORDER BY l.id ASC
            """, (invoice_id,))
            lines = []
            for r in cursor.fetchall():
                ld = dict(r)
                sold_q = float(ld.get("quantity") or 0.0)
                ret_q = float(ld.get("returned_quantity") or 0.0)
                ld["remaining_returnable_quantity"] = max(0.0, round(sold_q - ret_q, 4))

                cursor.execute("""
                    SELECT sba.*, bt.batch_number, bt.expiry_date
                    FROM sales_batch_allocations sba
                    LEFT JOIN batches bt ON sba.batch_id = bt.id
                    WHERE sba.invoice_line_id = ?
                    ORDER BY sba.id ASC
                """, (ld["id"],))
                allocs = [dict(a) for a in cursor.fetchall()]
                ld["batch_allocations"] = allocs
                if len(allocs) > 1:
                    ld["batches_summary"] = " + ".join(
                        f"{a.get('batch_number') or a.get('batch_id')} ({a.get('quantity'):g})"
                        for a in allocs
                    )
                else:
                    ld["batches_summary"] = ld.get("batch_number") or "-"
                lines.append(ld)
            result["lines"] = lines

            # Get return records associated with this invoice
            cursor.execute("""
                SELECT sr.*, p.name AS product_name, p.code AS product_code, b.batch_number
                FROM sales_returns sr
                JOIN products p ON sr.product_id = p.id
                LEFT JOIN batches b ON sr.batch_id = b.id
                WHERE sr.invoice_id = ?
                ORDER BY sr.id DESC
            """, (invoice_id,))
            returns = [dict(r) for r in cursor.fetchall()]
            result["returns"] = returns
            result["returned_total"] = sum(float(r.get("total_refund") or 0.0) for r in returns)

            # Keep the stored invoice values immutable for accounting history.  Expose
            # return-adjusted values separately for invoice views and reprints.
            returned_subtotal = 0.0
            for line in lines:
                sold_q = float(line.get("quantity") or 0.0)
                returned_q = min(sold_q, max(0.0, float(line.get("returned_quantity") or 0.0)))
                unit_price = float(line.get("unit_price") or 0.0)
                line["display_quantity"] = max(0.0, sold_q - returned_q)
                line["display_total_price"] = round(line["display_quantity"] * unit_price, 2)
                returned_subtotal += returned_q * unit_price

            original_subtotal = float(result.get("subtotal") or 0.0)
            original_discount = float(result.get("discount") or 0.0)
            original_total = float(result.get("total") or 0.0)
            result["display_subtotal"] = round(max(0.0, original_subtotal - returned_subtotal), 2)
            if original_subtotal > 0:
                result["display_discount"] = round(
                    original_discount * result["display_subtotal"] / original_subtotal, 2
                )
            else:
                result["display_discount"] = 0.0
            result["display_total"] = round(max(0.0, original_total - result["returned_total"]), 2)
            result["display_paid_amount"] = float(result.get("paid_amount") or 0.0)
            result["display_remaining_amount"] = round(
                result["display_total"] - result["display_paid_amount"], 2
            )
            return result

    def get_invoice_returnable_lines(self, invoice_id):
        """
        Returns invoice lines along with sold quantity, already returned quantity,
        remaining returnable quantity, and net effective unit price (accounting for invoice discount).
        """
        sale = self.get_sale_by_id(invoice_id)
        if not sale:
            return []
        subtotal = float(sale.get("subtotal") or 0.0)
        total = float(sale.get("total") or subtotal)
        discount_ratio = (total / subtotal) if subtotal > 0 else 1.0

        returnable_lines = []
        for line in sale.get("lines", []):
            unit_price = float(line.get("unit_price") or 0.0)
            effective_unit_price = round(unit_price * discount_ratio, 4)
            line_copy = dict(line)
            line_copy["invoice_number"] = sale.get("invoice_number")
            line_copy["invoice_date"] = sale.get("date")
            line_copy["customer_id"] = sale.get("customer_id")
            line_copy["customer_name"] = sale.get("display_customer_name") or sale.get("customer_name")
            line_copy["effective_unit_price"] = effective_unit_price
            returnable_lines.append(line_copy)
        return returnable_lines

    def get_product_returnable_sales_lines(self, product_id):
        """
        Finds all sales_invoice_lines for a given product that still have remaining eligible returnable quantity.
        Ordered most recent sale first.
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    l.*,
                    s.invoice_number,
                    s.date AS invoice_date,
                    s.subtotal AS invoice_subtotal,
                    s.total AS invoice_total,
                    s.customer_id,
                    COALESCE(c.name, s.customer_name) AS customer_name,
                    p.name AS product_name,
                    b.batch_number,
                    b.expiry_date,
                    COALESCE((
                        SELECT SUM(sr.quantity)
                        FROM sales_returns sr
                        WHERE sr.invoice_line_id = l.id
                    ), 0) AS returned_quantity
                FROM sales_invoice_lines l
                JOIN sales_invoices s ON l.invoice_id = s.id
                JOIN products p ON l.product_id = p.id
                LEFT JOIN customers c ON s.customer_id = c.id
                LEFT JOIN batches b ON l.batch_id = b.id
                WHERE l.product_id = ?
                ORDER BY l.id DESC
            """, (product_id,))
            rows = []
            for r in cursor.fetchall():
                d = dict(r)
                sold_q = float(d.get("quantity") or 0.0)
                ret_q = float(d.get("returned_quantity") or 0.0)
                rem_q = round(sold_q - ret_q, 4)
                if rem_q > 1e-9:
                    sub = float(d.get("invoice_subtotal") or 0.0)
                    tot = float(d.get("invoice_total") or sub)
                    ratio = (tot / sub) if sub > 0 else 1.0
                    d["remaining_returnable_quantity"] = rem_q
                    d["effective_unit_price"] = round(float(d.get("unit_price") or 0.0) * ratio, 4)
                    rows.append(d)
            return rows

    def create_sales_return(
        self,
        product_id,
        quantity: float = None,
        invoice_id: int = None,
        invoice_line_id: int = None,
        batch_id: int = None,
        unit_price: float = None,
        reason: str = "",
        notes: str = "",
        condition: str = "SELLABLE",
        return_date: str = None,
        return_time: str = None,
        operator: str = "مدير النظام",
        adjust_customer_balance: bool = True,
        allow_exceptional: bool = False,
        refund_method: str = "نقدي",
    ):
        """
        Records a sales return atomically:
        - Accepts either a dictionary of return parameters or explicit positional/keyword arguments.
        - Validates that the returned quantity is > 0 and does not exceed sold & unreturned units
          (unless allow_exceptional=True is explicitly requested).
        - Restores sellable stock to the original batch(es) when condition == 'SELLABLE'.
        - Records damaged returns separately without inflating sellable stock when condition == 'DAMAGED'.
        - Creates stock_movements ledger entry ('SALE_RETURN' or 'SALE_RETURN_DAMAGED').
        - Preserves the original sales invoice and its historical values.
        """
        if isinstance(product_id, dict):
            data = product_id
            product_id = data.get("product_id")
            quantity = data.get("quantity", quantity)
            invoice_id = data.get("invoice_id", invoice_id)
            invoice_line_id = data.get("invoice_line_id", invoice_line_id)
            batch_id = data.get("batch_id", batch_id)
            unit_price = data.get("unit_price", unit_price)
            reason = data.get("reason", reason)
            notes = data.get("notes", notes)
            if "condition" in data and data["condition"]:
                condition = data["condition"]
            elif data.get("is_damaged"):
                condition = "DAMAGED"
            return_date = data.get("return_date", return_date)
            return_time = data.get("return_time", return_time)
            operator = data.get("operator", operator)
            adjust_customer_balance = data.get("adjust_customer_balance", adjust_customer_balance)
            allow_exceptional = data.get("allow_exceptional", allow_exceptional)
            refund_method = data.get("refund_method", refund_method)

        ret_qty = round(float(quantity or 0.0), 4)
        if ret_qty <= 1e-9:
            raise ValueError("يجب أن تكون الكمية المرتجعة أكبر من صفر.")

        cond = str(condition or "SELLABLE").strip().upper()
        if cond not in ("SELLABLE", "DAMAGED"):
            cond = "SELLABLE"
        # 'نقدي' = the excess is handed back in cash, 'رصيد' = it stays as customer credit
        settlement_method = self.normalize_refund_method(refund_method)

        now_local = datetime.now()
        r_date = (return_date or now_local.strftime("%Y-%m-%d")).strip()
        r_time = (return_time or now_local.strftime("%H:%M:%S")).strip()
        reason_clean = (reason or "مرتجع مبيعات").strip()
        notes_clean = (notes or "").strip()

        with self.db.connection() as conn:
            cursor = conn.cursor()

            # Verify product exists
            cursor.execute("""
                SELECT p.*, u.name AS unit_name
                FROM products p
                LEFT JOIN units u ON p.base_unit_id = u.id
                WHERE p.id = ?
            """, (product_id,))
            prod = cursor.fetchone()
            if not prod:
                raise ValueError("الصنف المحدد غير موجود.")
            unit_name = prod["unit_name"] or "عبوة"

            # Resolve eligible invoice line(s)
            candidate_lines = []
            if invoice_line_id is not None:
                cursor.execute("""
                    SELECT
                        l.*,
                        s.invoice_number,
                        s.subtotal AS invoice_subtotal,
                        s.total AS invoice_total,
                        s.remaining_amount AS invoice_remaining,
                        s.customer_id,
                        COALESCE((
                            SELECT SUM(sr.quantity)
                            FROM sales_returns sr
                            WHERE sr.invoice_line_id = l.id
                        ), 0) AS already_returned
                    FROM sales_invoice_lines l
                    JOIN sales_invoices s ON l.invoice_id = s.id
                    WHERE l.id = ?
                """, (invoice_line_id,))
                lrow = cursor.fetchone()
                if not lrow:
                    raise ValueError("بند الفاتورة المحدد غير موجود.")
                if int(lrow["product_id"]) != int(product_id):
                    raise ValueError("الصنف لا يطابق بند الفاتورة المحدد.")
                candidate_lines.append(dict(lrow))
            elif invoice_id is not None:
                cursor.execute("""
                    SELECT
                        l.*,
                        s.invoice_number,
                        s.subtotal AS invoice_subtotal,
                        s.total AS invoice_total,
                        s.remaining_amount AS invoice_remaining,
                        s.customer_id,
                        COALESCE((
                            SELECT SUM(sr.quantity)
                            FROM sales_returns sr
                            WHERE sr.invoice_line_id = l.id
                        ), 0) AS already_returned
                    FROM sales_invoice_lines l
                    JOIN sales_invoices s ON l.invoice_id = s.id
                    WHERE l.invoice_id = ? AND l.product_id = ?
                    ORDER BY l.id ASC
                """, (invoice_id, product_id))
                candidate_lines = [dict(r) for r in cursor.fetchall()]
                if not candidate_lines and not allow_exceptional:
                    raise ValueError("هذا الصنف غير مدرج في الفاتورة المحددة.")
            else:
                # Match against all historical sales of this product that have remaining returnable units
                cursor.execute("""
                    SELECT
                        l.*,
                        s.invoice_number,
                        s.subtotal AS invoice_subtotal,
                        s.total AS invoice_total,
                        s.remaining_amount AS invoice_remaining,
                        s.customer_id,
                        COALESCE((
                            SELECT SUM(sr.quantity)
                            FROM sales_returns sr
                            WHERE sr.invoice_line_id = l.id
                        ), 0) AS already_returned
                    FROM sales_invoice_lines l
                    JOIN sales_invoices s ON l.invoice_id = s.id
                    WHERE l.product_id = ?
                    ORDER BY l.id DESC
                """, (product_id,))
                candidate_lines = [dict(r) for r in cursor.fetchall()]

            # Calculate total eligible quantity across candidate lines
            eligible_lines = []
            total_eligible = 0.0
            for cl in candidate_lines:
                sold_q = float(cl.get("quantity") or 0.0)
                already_q = float(cl.get("already_returned") or 0.0)
                rem_q = max(0.0, round(sold_q - already_q, 4))
                cl["remaining_returnable"] = rem_q
                if rem_q > 1e-9:
                    eligible_lines.append(cl)
                    total_eligible = round(total_eligible + rem_q, 4)

            if not allow_exceptional:
                if total_eligible <= 1e-9:
                    raise ValueError(
                        f"لا توجد كمية مباعة قابلة للاسترجاع للصنف ({prod['name']}) أو تم استرجاع كامل الكمية مسبقاً."
                    )
                if ret_qty > total_eligible + 1e-9:
                    raise ValueError(
                        f"لا يمكن استرجاع كمية ({ret_qty:g}) أكبر من الكمية المباعة القابلة للاسترجاع ({total_eligible:g}) للصنف ({prod['name']})."
                    )

            return_number = self.generate_return_number(cursor)
            created_return_ids = []
            remaining_to_return = ret_qty
            # Money settlement is applied once per invoice after all returned lines are written
            affected_refunds = {}
            created_ids_by_invoice = {}

            # Process return against eligible invoice lines (or exceptional standalone if allow_exceptional)
            if eligible_lines:
                for idx, cl in enumerate(eligible_lines):
                    if remaining_to_return <= 1e-9:
                        break
                    line_id = cl["id"]
                    inv_id = cl["invoice_id"]
                    inv_num = cl["invoice_number"]
                    cust_id = cl["customer_id"]
                    line_unit_name = cl.get("unit_name") or unit_name
                    take_ret = min(remaining_to_return, cl["remaining_returnable"])
                    if allow_exceptional and idx == len(eligible_lines) - 1 and remaining_to_return > take_ret:
                        take_ret = remaining_to_return

                    # Calculate effective unit refund price (respecting invoice-level discount)
                    inv_sub = float(cl.get("invoice_subtotal") or 0.0)
                    inv_tot = float(cl.get("invoice_total") or inv_sub)
                    disc_ratio = (inv_tot / inv_sub) if inv_sub > 0 else 1.0
                    effective_price = (
                        float(unit_price)
                        if unit_price is not None
                        else round(float(cl.get("unit_price") or 0.0) * disc_ratio, 4)
                    )

                    # Find batch allocations for this invoice line to restore exact batches
                    cursor.execute("""
                        SELECT id, batch_id, quantity, returned_quantity, unit_cost
                        FROM sales_batch_allocations
                        WHERE invoice_line_id = ?
                          AND (quantity - returned_quantity) > 1e-9
                        ORDER BY id DESC
                    """, (line_id,))
                    allocs = [dict(a) for a in cursor.fetchall()]

                    rem_alloc_qty = take_ret
                    line_return_cost = 0.0
                    primary_restored_batch_id = batch_id or cl.get("batch_id")

                    if allocs:
                        for alloc in allocs:
                            if rem_alloc_qty <= 1e-9:
                                break
                            avail_in_alloc = max(0.0, float(alloc["quantity"]) - float(alloc["returned_quantity"]))
                            restore_q = min(rem_alloc_qty, avail_in_alloc)
                            if restore_q <= 1e-9:
                                continue
                            b_id = alloc["batch_id"] or primary_restored_batch_id
                            a_cost = float(alloc["unit_cost"] or cl.get("unit_cost") or prod["purchase_price"] or 0.0)

                            # Mark returned in sales_batch_allocations
                            cursor.execute("""
                                UPDATE sales_batch_allocations
                                SET returned_quantity = returned_quantity + ?
                                WHERE id = ?
                            """, (restore_q, alloc["id"]))

                            # Restore stock to batch only if SELLABLE
                            if cond == "SELLABLE" and b_id:
                                cursor.execute("""
                                    UPDATE batches
                                    SET quantity_remaining = quantity_remaining + ?
                                    WHERE id = ?
                                """, (restore_q, b_id))

                            line_return_cost += restore_q * a_cost
                            rem_alloc_qty = round(rem_alloc_qty - restore_q, 4)
                            if primary_restored_batch_id is None:
                                primary_restored_batch_id = b_id

                    # Fallback if part of take_ret wasn't covered by sales_batch_allocations
                    if rem_alloc_qty > 1e-9:
                        b_id = primary_restored_batch_id
                        if not b_id:
                            cursor.execute(
                                "SELECT id FROM batches WHERE product_id = ? ORDER BY id DESC LIMIT 1",
                                (product_id,)
                            )
                            fb = cursor.fetchone()
                            if fb:
                                b_id = fb["id"]
                                primary_restored_batch_id = b_id
                        fallback_cost = float(cl.get("unit_cost") or prod["purchase_price"] or 0.0)
                        if cond == "SELLABLE" and b_id:
                            cursor.execute("""
                                UPDATE batches
                                SET quantity_remaining = quantity_remaining + ?
                                WHERE id = ?
                            """, (rem_alloc_qty, b_id))
                        line_return_cost += rem_alloc_qty * fallback_cost

                    avg_ret_cost = (line_return_cost / take_ret) if take_ret > 0 else 0.0
                    total_refund = round(take_ret * effective_price, 2)
                    total_ret_cost = round(line_return_cost, 2)

                    sub_ret_num = (
                        return_number
                        if len(created_return_ids) == 0
                        else f"{return_number}-{len(created_return_ids) + 1}"
                    )

                    cursor.execute("""
                        INSERT INTO sales_returns (
                            return_number, invoice_id, invoice_line_id, product_id, batch_id,
                            unit_name, quantity, unit_price, unit_cost, total_refund, total_cost,
                            return_date, return_time, reason, condition, refund_method, notes, operator
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        sub_ret_num, inv_id, line_id, product_id, primary_restored_batch_id,
                        line_unit_name, take_ret, effective_price, avg_ret_cost, total_refund, total_ret_cost,
                        r_date, r_time, reason_clean, cond, settlement_method, notes_clean, operator
                    ))
                    ret_id = cursor.lastrowid
                    created_return_ids.append(ret_id)

                    mov_type = "SALE_RETURN" if cond == "SELLABLE" else "SALE_RETURN_DAMAGED"
                    mov_note = (
                        f"مرتجع مبيعات {sub_ret_num} للفاتورة {inv_num} - السبب: {reason_clean}"
                        + (" (تالف غير مضاف للمخزون الصالح)" if cond == "DAMAGED" else "")
                    )
                    cursor.execute("""
                        INSERT INTO stock_movements (
                            product_id, batch_id, movement_type, quantity, unit_cost,
                            reference_type, reference_id, notes, operator
                        ) VALUES (?, ?, ?, ?, ?, 'SALES_RETURN', ?, ?, ?)
                    """, (
                        product_id, primary_restored_batch_id, mov_type,
                        take_ret, avg_ret_cost, ret_id, mov_note, operator
                    ))

                    # The invoice-level money settlement (paid / remaining / refund or credit) is
                    # applied once per invoice after every returned line is recorded.
                    affected_refunds[inv_id] = round(affected_refunds.get(inv_id, 0.0) + total_refund, 2)
                    created_ids_by_invoice.setdefault(inv_id, []).append(ret_id)

                    remaining_to_return = round(remaining_to_return - take_ret, 4)
            else:
                # Exceptional standalone return (only reached when allow_exceptional=True)
                target_batch_id = batch_id
                if not target_batch_id:
                    cursor.execute(
                        "SELECT id FROM batches WHERE product_id = ? ORDER BY id DESC LIMIT 1",
                        (product_id,)
                    )
                    fb = cursor.fetchone()
                    if fb:
                        target_batch_id = fb["id"]
                u_cost = float(prod["purchase_price"] or 0.0)
                u_price = float(unit_price if unit_price is not None else (prod["selling_price"] or 0.0))
                if cond == "SELLABLE" and target_batch_id:
                    cursor.execute(
                        "UPDATE batches SET quantity_remaining = quantity_remaining + ? WHERE id = ?",
                        (ret_qty, target_batch_id)
                    )
                total_refund = round(ret_qty * u_price, 2)
                total_ret_cost = round(ret_qty * u_cost, 2)
                cursor.execute("""
                    INSERT INTO sales_returns (
                        return_number, invoice_id, invoice_line_id, product_id, batch_id,
                        unit_name, quantity, unit_price, unit_cost, total_refund, total_cost,
                        return_date, return_time, reason, condition, refund_method, notes, operator
                    ) VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    return_number, invoice_id, product_id, target_batch_id,
                    unit_name, ret_qty, u_price, u_cost, total_refund, total_ret_cost,
                    r_date, r_time, reason_clean, cond, settlement_method, notes_clean, operator
                ))
                ret_id = cursor.lastrowid
                created_return_ids.append(ret_id)
                if invoice_id is not None:
                    affected_refunds[invoice_id] = round(affected_refunds.get(invoice_id, 0.0) + total_refund, 2)
                    created_ids_by_invoice.setdefault(invoice_id, []).append(ret_id)
                mov_type = "SALE_RETURN" if cond == "SELLABLE" else "SALE_RETURN_DAMAGED"
                cursor.execute("""
                    INSERT INTO stock_movements (
                        product_id, batch_id, movement_type, quantity, unit_cost,
                        reference_type, reference_id, notes, operator
                    ) VALUES (?, ?, ?, ?, ?, 'SALES_RETURN', ?, ?, ?)
                """, (
                    product_id, target_batch_id, mov_type, ret_qty, u_cost,
                    ret_id, f"مرتجع مبيعات استثنائي {return_number} - {reason_clean}", operator
                ))

            # Apply the invoice-level money settlement: paid after return, remaining after return,
            # and what happens to any amount the customer had paid above the new invoice value.
            settlements = []
            for inv_id, refund_sum in affected_refunds.items():
                settlement = self._settle_invoice_after_returns(
                    cursor, inv_id, refund_sum, settlement_method, adjust_customer_balance
                )
                if settlement:
                    settlements.append(settlement)
                    self._annotate_settlement(cursor, created_ids_by_invoice.get(inv_id, []), settlement)
            self.last_return_settlement = settlements

            return created_return_ids[0], return_number

    @staticmethod
    def normalize_refund_method(refund_method) -> str:
        """
        Maps the return dialog choice to the stored settlement:
        'نقدي' = the excess is refunded in cash (money out of the drawer),
        'رصيد' = the excess stays with the shop as customer credit.
        """
        raw = str(refund_method or "").strip()
        if raw in ("رصيد", "رصيد العميل", "credit", "CREDIT", "CUSTOMER_CREDIT"):
            return "رصيد"
        return "نقدي"

    def _settle_invoice_after_returns(self, cursor, invoice_id, new_refund_total, refund_method,
                                      adjust_customer_balance=True):
        """
        Re-aligns one invoice with the money the shop actually keeps after a return:
        - the invoice keeps its original total; returns are credited on top of it
        - the paid amount drops by the part that exceeds the post-return value of the invoice
        - that excess is refunded in cash or kept as customer credit, per the return choice
        Returns a dict describing the settlement.
        """
        cursor.execute("""
            SELECT id, invoice_number, total, paid_amount, remaining_amount, customer_id,
                   COALESCE(credit_applied, 0) AS credit_applied
            FROM sales_invoices WHERE id = ?
        """, (invoice_id,))
        inv = cursor.fetchone()
        if not inv:
            return {}

        total = float(inv["total"] or 0.0)
        paid = float(inv["paid_amount"] or 0.0)
        credit_used = float(inv["credit_applied"] or 0.0)
        customer_id = inv["customer_id"]

        cursor.execute(
            "SELECT COALESCE(SUM(total_refund), 0) FROM sales_returns WHERE invoice_id = ?",
            (invoice_id,)
        )
        returned_all = round(float(cursor.fetchone()[0] or 0.0), 2)
        returned_before = round(max(0.0, returned_all - float(new_refund_total or 0.0)), 2)

        new_total = round(max(0.0, total - returned_all), 2)
        debt_before = round(max(0.0, total - returned_before - paid), 2)
        excess = round(max(0.0, paid - new_total), 2)

        # Only money the customer actually handed over on this invoice can go back as cash.
        cash_paid = round(max(0.0, paid - credit_used), 2)
        if excess <= 0.0 or refund_method == "رصيد":
            cash_refund = 0.0
        else:
            cash_refund = round(min(excess, cash_paid), 2)
        credit_added = round(excess - cash_refund, 2)

        new_paid = round(max(0.0, paid - excess), 2)
        new_remaining = round(max(0.0, new_total - new_paid), 2)
        new_credit_used = round(min(credit_used, new_paid), 2)
        debt_reduction = round(max(0.0, debt_before - new_remaining), 2)

        cursor.execute(
            "UPDATE sales_invoices SET paid_amount = ?, remaining_amount = ?, credit_applied = ? WHERE id = ?",
            (new_paid, new_remaining, new_credit_used, invoice_id)
        )

        balance_reduction = round(debt_reduction + credit_added, 2)
        if adjust_customer_balance and customer_id and balance_reduction > 0.001:
            cursor.execute(
                "UPDATE customers SET balance = balance - ? WHERE id = ?",
                (balance_reduction, customer_id)
            )

        return {
            "invoice_id": invoice_id,
            "invoice_number": inv["invoice_number"],
            "returned_total": returned_all,
            "new_total": new_total,
            "new_paid": new_paid,
            "new_remaining": new_remaining,
            "excess": excess,
            "cash_refund": cash_refund,
            "credit_added": credit_added,
            "customer_id": customer_id,
        }

    @staticmethod
    def _annotate_settlement(cursor, return_ids, settlement):
        """Writes the money settlement of a return onto the return record itself."""
        parts = []
        if float(settlement.get("cash_refund") or 0.0) > 0.001:
            parts.append(f"رد نقدي {float(settlement['cash_refund']):,.2f} ج.م")
        if float(settlement.get("credit_added") or 0.0) > 0.001:
            parts.append(f"رصيد للعميل {float(settlement['credit_added']):,.2f} ج.م")
        if not parts or not return_ids:
            return
        note = "تسوية المبلغ الزائد: " + " + ".join(parts)
        for rid in return_ids:
            cursor.execute(
                "UPDATE sales_returns "
                "SET notes = CASE WHEN notes IS NULL OR TRIM(notes) = '' THEN ? ELSE notes || ' | ' || ? END "
                "WHERE id = ?",
                (note, note, rid)
            )

    def get_sales_returns(self, search="", invoice_id=None, product_id=None, start_date=None, end_date=None, limit=100, offset=0):
        query = """
            SELECT
                sr.*,
                p.name AS product_name,
                p.code AS product_code,
                s.invoice_number,
                COALESCE(c.name, s.customer_name, 'عميل نقدي') AS customer_name,
                b.batch_number,
                b.expiry_date
            FROM sales_returns sr
            JOIN products p ON sr.product_id = p.id
            LEFT JOIN sales_invoices s ON sr.invoice_id = s.id
            LEFT JOIN customers c ON s.customer_id = c.id
            LEFT JOIN batches b ON sr.batch_id = b.id
            WHERE 1=1
        """
        params = []
        if search:
            query += " AND (sr.return_number LIKE ? OR s.invoice_number LIKE ? OR p.name LIKE ? OR sr.reason LIKE ?)"
            params.extend([f"%{search}%", f"%{search}%", f"%{search}%", f"%{search}%"])
        if invoice_id is not None:
            query += " AND sr.invoice_id = ?"
            params.append(invoice_id)
        if product_id is not None:
            query += " AND sr.product_id = ?"
            params.append(product_id)
        if start_date:
            query += " AND sr.return_date >= ?"
            params.append(start_date)
        if end_date:
            query += " AND sr.return_date <= ?"
            params.append(end_date)

        query += " ORDER BY sr.id DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return [dict(r) for r in cursor.fetchall()]





