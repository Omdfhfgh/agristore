"""
Report Service
Calculates rigorous, accurate business intelligence & financial metrics:
- Sales revenue & cash collections vs credit
- Sales returns (quantity, refund value, restored COGS)
- Historical Cost of Goods Sold (COGS)
- Gross Profit and Net Profit after operating expenses
- Inventory Valuation at cost and retail
"""
from datetime import date
from database.db_manager import DatabaseManager


class ReportService:
    def __init__(self):
        self.db = DatabaseManager.get_instance()

    def get_financial_summary(self, start_date=None, end_date=None):
        """
        Calculates all financial aggregates for a given date range.
        Uses exact historical cost from sales_invoice_lines and deducts sales_returns accurately.
        """
        params = []
        date_filter = ""
        if start_date:
            date_filter += " AND s.date >= ?"
            params.append(start_date)
        if end_date:
            date_filter += " AND s.date <= ?"
            params.append(end_date)

        with self.db.connection() as conn:
            cursor = conn.cursor()

            # 1. Sales, Cash received, Remaining debt, and Gross Cost of Goods Sold
            sales_query = f"""
                SELECT 
                    COUNT(s.id) AS invoice_count,
                    COALESCE(SUM(s.total), 0.0) AS gross_sales,
                    COALESCE(SUM(s.paid_amount), 0.0) AS paid_after_returns,
                    COALESCE(SUM(COALESCE(s.credit_applied, 0.0)), 0.0) AS credit_applied_total,
                    COALESCE(SUM(s.remaining_amount), 0.0) AS credit_sales,
                    COALESCE(SUM(lines.total_cost), 0.0) AS gross_cogs
                FROM sales_invoices s
                LEFT JOIN (
                    SELECT invoice_id, SUM(total_cost) AS total_cost
                    FROM sales_invoice_lines
                    GROUP BY invoice_id
                ) lines ON s.id = lines.invoice_id
                WHERE 1=1 {date_filter}
            """
            cursor.execute(sales_query, params)
            sales_row = cursor.fetchone()

            gross_sales = float(sales_row["gross_sales"] or 0.0)
            paid_after_returns = float(sales_row["paid_after_returns"] or 0.0)
            credit_applied_total = float(sales_row["credit_applied_total"] or 0.0)
            # Cash actually taken in: the paid amount minus whatever was settled from the
            # customer's existing credit balance (that part was never cash in the drawer).
            cash_received = round(paid_after_returns - credit_applied_total, 2)
            credit_sales = float(sales_row["credit_sales"] or 0.0)
            gross_cogs = float(sales_row["gross_cogs"] or 0.0)

            # 1b. Sales Returns within the date range
            ret_params = []
            ret_filter = ""
            if start_date:
                ret_filter += " AND return_date >= ?"
                ret_params.append(start_date)
            if end_date:
                ret_filter += " AND return_date <= ?"
                ret_params.append(end_date)

            cursor.execute(f"""
                SELECT
                    COUNT(id) AS returns_count,
                    COALESCE(SUM(quantity), 0.0) AS returned_quantity,
                    COALESCE(SUM(total_refund), 0.0) AS total_returns,
                    COALESCE(SUM(CASE WHEN condition = 'SELLABLE' THEN total_cost ELSE 0.0 END), 0.0) AS returned_cogs
                FROM sales_returns
                WHERE 1=1 {ret_filter}
            """, ret_params)
            ret_row = cursor.fetchone()
            returns_count = int(ret_row["returns_count"] or 0)
            returned_quantity = float(ret_row["returned_quantity"] or 0.0)
            total_returns = float(ret_row["total_returns"] or 0.0)
            returned_cogs = float(ret_row["returned_cogs"] or 0.0)

            total_sales = round(max(0.0, gross_sales - total_returns), 2)
            cogs = round(max(0.0, gross_cogs - returned_cogs), 2)
            gross_profit = round(total_sales - cogs, 2)

            # 2. Operating Expenses
            exp_params = []
            exp_filter = ""
            if start_date:
                exp_filter += " AND date >= ?"
                exp_params.append(start_date)
            if end_date:
                exp_filter += " AND date <= ?"
                exp_params.append(end_date)

            cursor.execute(f"SELECT COALESCE(SUM(amount), 0.0) FROM expenses WHERE 1=1 {exp_filter}", exp_params)
            total_expenses = float(cursor.fetchone()[0] or 0.0)

            net_profit = round(gross_profit - total_expenses, 2)

            # 3. Current Inventory Valuation (at cost and at selling price)
            cursor.execute("""
                SELECT 
                    COALESCE(SUM(b.quantity_remaining * b.purchase_cost), 0.0) AS valuation_cost,
                    COALESCE(SUM(b.quantity_remaining * p.selling_price), 0.0) AS valuation_retail,
                    COALESCE(SUM(b.quantity_remaining), 0.0) AS total_items_count
                FROM batches b
                JOIN products p ON b.product_id = p.id
                WHERE b.quantity_remaining > 0
            """)
            inv_row = cursor.fetchone()

            # 4. Total customer debt and supplier payables
            cursor.execute("SELECT COALESCE(SUM(balance), 0.0) FROM customers WHERE balance > 0")
            total_customer_debt = float(cursor.fetchone()[0] or 0.0)

            cursor.execute("SELECT COALESCE(SUM(balance), 0.0) FROM suppliers WHERE balance > 0")
            total_supplier_payable = float(cursor.fetchone()[0] or 0.0)

            return {
                "invoice_count": sales_row["invoice_count"] or 0,
                "gross_sales": gross_sales,
                "total_sales": total_sales,
                "net_sales": total_sales,
                "returns_count": returns_count,
                "returned_quantity": returned_quantity,
                "total_returns": total_returns,
                "returned_cogs": returned_cogs,
                "cash_received": cash_received,
                "paid_after_returns": paid_after_returns,
                "credit_applied_total": credit_applied_total,
                "credit_sales": credit_sales,
                "remaining_total": credit_sales,
                "gross_cogs": gross_cogs,
                "cogs": cogs,
                "gross_profit": gross_profit,
                "total_expenses": total_expenses,
                "net_profit": net_profit,
                "inventory_valuation_cost": inv_row["valuation_cost"] or 0.0,
                "inventory_valuation_retail": inv_row["valuation_retail"] or 0.0,
                "total_items_in_stock": inv_row["total_items_count"] or 0.0,
                "total_customer_debt": total_customer_debt,
                "total_supplier_payable": total_supplier_payable,
            }

    def get_sales_by_category(self, start_date=None, end_date=None):
        query = """
            SELECT 
                c.id AS category_id,
                c.name AS category_name,
                COUNT(l.id) AS items_sold_count,
                COALESCE(SUM(l.quantity), 0.0) AS gross_quantity,
                COALESCE(SUM(l.total_price), 0.0) AS gross_revenue,
                COALESCE(SUM(l.total_cost), 0.0) AS gross_cost
            FROM sales_invoice_lines l
            JOIN products p ON l.product_id = p.id
            JOIN categories c ON p.category_id = c.id
            JOIN sales_invoices s ON l.invoice_id = s.id
            WHERE 1=1
        """
        params = []
        if start_date:
            query += " AND s.date >= ?"
            params.append(start_date)
        if end_date:
            query += " AND s.date <= ?"
            params.append(end_date)
        query += " GROUP BY c.id"

        ret_query = """
            SELECT
                c.id AS category_id,
                COALESCE(SUM(sr.quantity), 0.0) AS ret_qty,
                COALESCE(SUM(sr.total_refund), 0.0) AS ret_refund,
                COALESCE(SUM(CASE WHEN sr.condition = 'SELLABLE' THEN sr.total_cost ELSE 0.0 END), 0.0) AS ret_cost
            FROM sales_returns sr
            JOIN products p ON sr.product_id = p.id
            JOIN categories c ON p.category_id = c.id
            WHERE 1=1
        """
        ret_params = []
        if start_date:
            ret_query += " AND sr.return_date >= ?"
            ret_params.append(start_date)
        if end_date:
            ret_query += " AND sr.return_date <= ?"
            ret_params.append(end_date)
        ret_query += " GROUP BY c.id"

        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(ret_query, ret_params)
            ret_by_cat = {r["category_id"]: dict(r) for r in cursor.fetchall()}

            cursor.execute(query, params)
            results = []
            for r in cursor.fetchall():
                d = dict(r)
                cid = d["category_id"]
                ret_info = ret_by_cat.get(cid, {})
                r_qty = float(ret_info.get("ret_qty") or 0.0)
                r_ref = float(ret_info.get("ret_refund") or 0.0)
                r_cost = float(ret_info.get("ret_cost") or 0.0)
                net_qty = max(0.0, float(d["gross_quantity"] or 0.0) - r_qty)
                net_rev = max(0.0, float(d["gross_revenue"] or 0.0) - r_ref)
                net_cost = max(0.0, float(d["gross_cost"] or 0.0) - r_cost)
                d["returned_quantity"] = r_qty
                d["returned_revenue"] = r_ref
                d["total_quantity"] = net_qty
                d["total_revenue"] = net_rev
                d["category_profit"] = round(net_rev - net_cost, 2)
                results.append(d)
            results.sort(key=lambda x: x["total_revenue"], reverse=True)
            return results

    def get_top_products(self, start_date=None, end_date=None, limit=10):
        """
        Best-selling products for the period, net of sales returns.
        Ordered by net revenue so the ranking matches the revenue the summary reports.
        """
        params = []
        date_filter = ""
        if start_date:
            date_filter += " AND s.date >= ?"
            params.append(start_date)
        if end_date:
            date_filter += " AND s.date <= ?"
            params.append(end_date)

        sales_query = f"""
            SELECT
                p.id AS product_id,
                p.name AS product_name,
                COALESCE(SUM(l.quantity), 0.0) AS gross_quantity,
                COALESCE(SUM(l.total_price), 0.0) AS gross_revenue,
                COALESCE(SUM(l.total_cost), 0.0) AS gross_cost
            FROM sales_invoice_lines l
            JOIN products p ON l.product_id = p.id
            JOIN sales_invoices s ON l.invoice_id = s.id
            WHERE 1=1 {date_filter}
            GROUP BY p.id
        """

        ret_params = []
        ret_filter = ""
        if start_date:
            ret_filter += " AND return_date >= ?"
            ret_params.append(start_date)
        if end_date:
            ret_filter += " AND return_date <= ?"
            ret_params.append(end_date)

        ret_query = f"""
            SELECT
                product_id,
                COALESCE(SUM(quantity), 0.0) AS ret_qty,
                COALESCE(SUM(total_refund), 0.0) AS ret_refund,
                COALESCE(SUM(CASE WHEN condition = 'SELLABLE' THEN total_cost ELSE 0.0 END), 0.0) AS ret_cost
            FROM sales_returns
            WHERE 1=1 {ret_filter}
            GROUP BY product_id
        """

        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(ret_query, ret_params)
            ret_by_product = {r["product_id"]: dict(r) for r in cursor.fetchall()}

            cursor.execute(sales_query, params)
            results = []
            for r in cursor.fetchall():
                d = dict(r)
                ret_info = ret_by_product.get(d["product_id"], {})
                ret_qty = float(ret_info.get("ret_qty") or 0.0)
                ret_refund = float(ret_info.get("ret_refund") or 0.0)
                ret_cost = float(ret_info.get("ret_cost") or 0.0)
                net_qty = max(0.0, float(d["gross_quantity"] or 0.0) - ret_qty)
                net_rev = max(0.0, float(d["gross_revenue"] or 0.0) - ret_refund)
                net_cost = max(0.0, float(d["gross_cost"] or 0.0) - ret_cost)
                d["total_quantity"] = net_qty
                d["total_revenue"] = net_rev
                d["product_profit"] = round(net_rev - net_cost, 2)
                results.append(d)

        results.sort(key=lambda x: (x["total_revenue"], x["product_profit"]), reverse=True)
        return results[: max(0, int(limit or 0))]

    def get_daily_breakdown(self, start_date=None, end_date=None):
        """
        Per-day figures for the period: invoice count, gross sales, returns, net sales,
        operating expenses and gross profit (sales profit, before expenses).
        Days with no activity are left out.
        """
        params = []
        date_filter = ""
        if start_date:
            date_filter += " AND s.date >= ?"
            params.append(start_date)
        if end_date:
            date_filter += " AND s.date <= ?"
            params.append(end_date)

        sales_query = f"""
            SELECT
                s.date AS day,
                COUNT(s.id) AS invoice_count,
                COALESCE(SUM(s.total), 0.0) AS gross_sales,
                COALESCE(SUM(lines.total_cost), 0.0) AS gross_cogs
            FROM sales_invoices s
            LEFT JOIN (
                SELECT invoice_id, SUM(total_cost) AS total_cost
                FROM sales_invoice_lines
                GROUP BY invoice_id
            ) lines ON s.id = lines.invoice_id
            WHERE 1=1 {date_filter}
            GROUP BY s.date
        """

        ret_params = []
        ret_filter = ""
        if start_date:
            ret_filter += " AND return_date >= ?"
            ret_params.append(start_date)
        if end_date:
            ret_filter += " AND return_date <= ?"
            ret_params.append(end_date)

        ret_query = f"""
            SELECT
                return_date AS day,
                COALESCE(SUM(total_refund), 0.0) AS returns_total,
                COALESCE(SUM(CASE WHEN condition = 'SELLABLE' THEN total_cost ELSE 0.0 END), 0.0) AS returned_cogs
            FROM sales_returns
            WHERE 1=1 {ret_filter}
            GROUP BY return_date
        """

        exp_params = []
        exp_filter = ""
        if start_date:
            exp_filter += " AND date >= ?"
            exp_params.append(start_date)
        if end_date:
            exp_filter += " AND date <= ?"
            exp_params.append(end_date)

        exp_query = f"""
            SELECT date AS day, COALESCE(SUM(amount), 0.0) AS expenses_total
            FROM expenses
            WHERE 1=1 {exp_filter}
            GROUP BY date
        """

        days = {}

        def bucket(day):
            if day not in days:
                days[day] = {
                    "date": day,
                    "invoice_count": 0,
                    "gross_sales": 0.0,
                    "returns": 0.0,
                    "net_sales": 0.0,
                    "expenses": 0.0,
                    "profit": 0.0,
                }
            return days[day]

        with self.db.connection() as conn:
            cursor = conn.cursor()

            cursor.execute(sales_query, params)
            for r in cursor.fetchall():
                d = bucket(r["day"])
                d["invoice_count"] = int(r["invoice_count"] or 0)
                d["gross_sales"] = float(r["gross_sales"] or 0.0)
                d["_gross_cogs"] = float(r["gross_cogs"] or 0.0)

            cursor.execute(ret_query, ret_params)
            for r in cursor.fetchall():
                d = bucket(r["day"])
                d["returns"] = float(r["returns_total"] or 0.0)
                d["_returned_cogs"] = float(r["returned_cogs"] or 0.0)

            cursor.execute(exp_query, exp_params)
            for r in cursor.fetchall():
                d = bucket(r["day"])
                d["expenses"] = float(r["expenses_total"] or 0.0)

        rows = []
        for day in sorted(days.keys()):
            d = days[day]
            gross_cogs = d.pop("_gross_cogs", 0.0)
            returned_cogs = d.pop("_returned_cogs", 0.0)
            d["net_sales"] = round(d["gross_sales"] - d["returns"], 2)
            d["profit"] = round(d["net_sales"] - (gross_cogs - returned_cogs), 2)
            d["gross_sales"] = round(d["gross_sales"], 2)
            d["returns"] = round(d["returns"], 2)
            d["expenses"] = round(d["expenses"], 2)
            rows.append(d)
        return rows
