"""
Report Service
Calculates rigorous, accurate business intelligence & financial metrics:
- Sales revenue & cash collections vs credit
- Sales returns (quantity, refund value, restored COGS)
- Historical Cost of Goods Sold (COGS)
- Gross Profit and Net Profit after operating expenses
- Inventory Valuation at cost and retail
"""
from __future__ import annotations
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
                    COALESCE(SUM(s.paid_amount), 0.0) AS cash_received,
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
            cash_received = float(sales_row["cash_received"] or 0.0)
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
                "credit_sales": credit_sales,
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

