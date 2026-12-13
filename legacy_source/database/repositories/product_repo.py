"""
Product Repository
Handles querying, searching, filtering, sorting, unit management, and CRUD operations for products.
"""
from __future__ import annotations
from database.db_manager import DatabaseManager
from utils.arabic_search import normalize_arabic


class ProductRepository:
    def __init__(self):
        self.db = DatabaseManager.get_instance()

    def get_products(self, search="", category_id=None, brand_id=None, stock_filter=None, limit=50, offset=0, status_filter="active"):
        """
        Retrieves products with joined category, brand, unit names,
        and current eligible (non-expired) available stock summed from active batches.
        Sorted alphabetically with Arabic product names first, then English product names.
        """
        query = """
            SELECT 
                p.id,
                p.code,
                p.name,
                p.barcode,
                p.category_id,
                c.name AS category_name,
                p.brand_id,
                b.name AS brand_name,
                p.active_ingredient,
                p.formulation,
                p.package_size,
                p.base_unit_id,
                u.name AS unit_name,
                p.purchase_price,
                p.selling_price,
                p.min_stock,
                p.has_expiry,
                p.safety_notes,
                COALESCE(p.is_active, 1) AS is_active,
                COALESCE(SUM(
                    CASE
                        WHEN bt.quantity_remaining > 0
                         AND (bt.expiry_date IS NULL OR TRIM(bt.expiry_date) = '' OR date(bt.expiry_date) >= date('now', 'localtime'))
                        THEN bt.quantity_remaining
                        ELSE 0.0
                    END
                ), 0.0) AS available_quantity,
                COALESCE(SUM(CASE WHEN bt.quantity_remaining > 0 THEN bt.quantity_remaining ELSE 0.0 END), 0.0) AS total_stock_quantity,
                COALESCE(SUM(
                    CASE
                        WHEN bt.quantity_remaining > 0
                         AND bt.expiry_date IS NOT NULL AND TRIM(bt.expiry_date) != ''
                         AND date(bt.expiry_date) < date('now', 'localtime')
                        THEN bt.quantity_remaining
                        ELSE 0.0
                    END
                ), 0.0) AS expired_quantity,
                COALESCE(SUM(CASE WHEN bt.quantity_remaining > 0 THEN 1 ELSE 0 END), 0) AS active_batches_count
            FROM products p
            LEFT JOIN categories c ON p.category_id = c.id
            LEFT JOIN brands b ON p.brand_id = b.id
            LEFT JOIN units u ON p.base_unit_id = u.id
            LEFT JOIN batches bt ON p.id = bt.product_id
            WHERE 1=1
        """
        params = []

        if status_filter == "active":
            query += " AND COALESCE(p.is_active, 1) = 1"
        elif status_filter == "inactive":
            query += " AND COALESCE(p.is_active, 1) = 0"

        norm_q = normalize_arabic(search)
        if norm_q:
            search_pattern = f"%{norm_q}%"
            query += """ AND (
                NORM_AR(p.name) LIKE ?
                OR NORM_AR(p.code) LIKE ?
                OR NORM_AR(COALESCE(p.barcode, '')) LIKE ?
                OR NORM_AR(COALESCE(p.active_ingredient, '')) LIKE ?
            )"""
            params.extend([search_pattern, search_pattern, search_pattern, search_pattern])

        if category_id:
            query += " AND p.category_id = ?"
            params.append(category_id)

        if brand_id:
            query += " AND p.brand_id = ?"
            params.append(brand_id)

        query += " GROUP BY p.id"

        # Apply stock filter in HAVING clause
        if stock_filter == "available":
            query += " HAVING available_quantity > p.min_stock"
        elif stock_filter == "low_stock":
            query += " HAVING available_quantity > 0 AND available_quantity <= p.min_stock"
        elif stock_filter == "out_of_stock":
            query += " HAVING available_quantity <= 0"

        query += " ORDER BY AR_SORT_KEY(p.name) ASC, p.id ASC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            rows = cursor.fetchall()
            return [dict(row) for row in rows]

    def get_product_count(self, search="", category_id=None, brand_id=None, stock_filter=None, status_filter="active"):
        """Returns total matching rows count for pagination."""
        base_query = """
            SELECT 
                p.id,
                p.min_stock,
                COALESCE(SUM(
                    CASE
                        WHEN bt.quantity_remaining > 0
                         AND (bt.expiry_date IS NULL OR TRIM(bt.expiry_date) = '' OR date(bt.expiry_date) >= date('now', 'localtime'))
                        THEN bt.quantity_remaining
                        ELSE 0.0
                    END
                ), 0.0) AS available_quantity
            FROM products p
            LEFT JOIN batches bt ON p.id = bt.product_id
            WHERE 1=1
        """
        params = []

        if status_filter == "active":
            base_query += " AND COALESCE(p.is_active, 1) = 1"
        elif status_filter == "inactive":
            base_query += " AND COALESCE(p.is_active, 1) = 0"

        norm_q = normalize_arabic(search)
        if norm_q:
            search_pattern = f"%{norm_q}%"
            base_query += """ AND (
                NORM_AR(p.name) LIKE ?
                OR NORM_AR(p.code) LIKE ?
                OR NORM_AR(COALESCE(p.barcode, '')) LIKE ?
                OR NORM_AR(COALESCE(p.active_ingredient, '')) LIKE ?
            )"""
            params.extend([search_pattern, search_pattern, search_pattern, search_pattern])

        if category_id:
            base_query += " AND p.category_id = ?"
            params.append(category_id)

        if brand_id:
            base_query += " AND p.brand_id = ?"
            params.append(brand_id)

        base_query += " GROUP BY p.id"

        if stock_filter == "available":
            base_query += " HAVING available_quantity > p.min_stock"
        elif stock_filter == "low_stock":
            base_query += " HAVING available_quantity > 0 AND available_quantity <= p.min_stock"
        elif stock_filter == "out_of_stock":
            base_query += " HAVING available_quantity <= 0"

        count_query = f"SELECT COUNT(*) FROM ({base_query})"

        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(count_query, params)
            return cursor.fetchone()[0]

    def get_product_by_id(self, product_id):
        query = """
            SELECT 
                p.*,
                c.name AS category_name,
                b.name AS brand_name,
                u.name AS unit_name,
                COALESCE(SUM(
                    CASE
                        WHEN bt.quantity_remaining > 0
                         AND (bt.expiry_date IS NULL OR TRIM(bt.expiry_date) = '' OR date(bt.expiry_date) >= date('now', 'localtime'))
                        THEN bt.quantity_remaining
                        ELSE 0.0
                    END
                ), 0.0) AS available_quantity,
                COALESCE(SUM(CASE WHEN bt.quantity_remaining > 0 THEN bt.quantity_remaining ELSE 0.0 END), 0.0) AS total_stock_quantity,
                COALESCE(SUM(
                    CASE
                        WHEN bt.quantity_remaining > 0
                         AND bt.expiry_date IS NOT NULL AND TRIM(bt.expiry_date) != ''
                         AND date(bt.expiry_date) < date('now', 'localtime')
                        THEN bt.quantity_remaining
                        ELSE 0.0
                    END
                ), 0.0) AS expired_quantity,
                COALESCE(SUM(CASE WHEN bt.quantity_remaining > 0 THEN 1 ELSE 0 END), 0) AS active_batches_count
            FROM products p
            LEFT JOIN categories c ON p.category_id = c.id
            LEFT JOIN brands b ON p.brand_id = b.id
            LEFT JOIN units u ON p.base_unit_id = u.id
            LEFT JOIN batches bt ON p.id = bt.product_id
            WHERE p.id = ?
            GROUP BY p.id
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (product_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def add_product(self, data):
        query = """
            INSERT INTO products (
                code, name, barcode, category_id, brand_id, active_ingredient,
                formulation, package_size, base_unit_id, purchase_price,
                selling_price, min_stock, has_expiry, safety_notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (
                data["code"],
                data["name"],
                data.get("barcode"),
                data.get("category_id"),
                data.get("brand_id"),
                data.get("active_ingredient", ""),
                data.get("formulation", ""),
                data.get("package_size", ""),
                data.get("base_unit_id"),
                float(data.get("purchase_price", 0.0)),
                float(data.get("selling_price", 0.0)),
                float(data.get("min_stock", 10.0)),
                int(data.get("has_expiry", 1)),
                data.get("safety_notes", "")
            ))
            return cursor.lastrowid

    def update_product(self, product_id, data):
        query = """
            UPDATE products SET
                code = ?,
                name = ?,
                barcode = ?,
                category_id = ?,
                brand_id = ?,
                active_ingredient = ?,
                formulation = ?,
                package_size = ?,
                base_unit_id = ?,
                purchase_price = ?,
                selling_price = ?,
                min_stock = ?,
                has_expiry = ?,
                safety_notes = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (
                data["code"],
                data["name"],
                data.get("barcode"),
                data.get("category_id"),
                data.get("brand_id"),
                data.get("active_ingredient", ""),
                data.get("formulation", ""),
                data.get("package_size", ""),
                data.get("base_unit_id"),
                float(data.get("purchase_price", 0.0)),
                float(data.get("selling_price", 0.0)),
                float(data.get("min_stock", 10.0)),
                int(data.get("has_expiry", 1)),
                data.get("safety_notes", ""),
                product_id
            ))
            return cursor.rowcount > 0

    def get_product_deletion_status(self, product_id: int) -> dict:
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, name FROM products WHERE id = ?", (product_id,))
            prod = cursor.fetchone()
            if not prod:
                return {"exists": False, "can_delete": False, "reason": "المنتج غير موجود."}

            cursor.execute(
                "SELECT COALESCE(SUM(quantity_remaining), 0.0) FROM batches WHERE product_id = ?",
                (product_id,)
            )
            total_stock = float(cursor.fetchone()[0] or 0.0)

            cursor.execute("SELECT COUNT(*) FROM sales_invoice_lines WHERE product_id = ?", (product_id,))
            sales_cnt = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM purchase_invoice_lines WHERE product_id = ?", (product_id,))
            pur_cnt = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM sales_returns WHERE product_id = ?", (product_id,))
            ret_cnt = cursor.fetchone()[0]

            has_history = (sales_cnt > 0) or (pur_cnt > 0) or (ret_cnt > 0)

            if total_stock > 0.0001:
                stock_formatted = f"{total_stock:g}"
                return {
                    "exists": True,
                    "name": prod["name"],
                    "can_delete": False,
                    "total_stock": total_stock,
                    "has_history": has_history,
                    "sales_count": sales_cnt,
                    "purchase_count": pur_cnt,
                    "return_count": ret_cnt,
                    "reason": "لا يمكن حذف المنتج نهائيًا لأن الكمية المتاحة في المخزن أكبر من صفر. يجب تصريف الكمية بالكامل أولًا.",
                }

            return {
                "exists": True,
                "name": prod["name"],
                "can_delete": True,
                "total_stock": total_stock,
                "has_history": has_history,
                "sales_count": sales_cnt,
                "purchase_count": pur_cnt,
                "return_count": ret_cnt,
                "reason": "",
            }

    def delete_product(self, product_id: int) -> bool:
        """
        Safely deletes or permanently removes a product from active management.
        - Blocked if remaining stock > 0.
        - If stock == 0 and has historical invoices: sets is_active = 0 (removes from active management while preserving historical records).
        - If stock == 0 and no historical invoices: physically deletes the product and dependent records.
        """
        status = self.get_product_deletion_status(product_id)
        if not status["exists"]:
            raise ValueError(status.get("reason", "المنتج غير موجود."))
        if not status["can_delete"]:
            raise ValueError(status["reason"])

        with self.db.connection() as conn:
            cursor = conn.cursor()
            if status.get("has_history"):
                cursor.execute("UPDATE products SET is_active = 0 WHERE id = ?", (product_id,))
                return cursor.rowcount > 0
            else:
                cursor.execute("DELETE FROM stock_movements WHERE product_id = ?", (product_id,))
                cursor.execute("DELETE FROM batches WHERE product_id = ?", (product_id,))
                cursor.execute("DELETE FROM product_units WHERE product_id = ?", (product_id,))
                cursor.execute("DELETE FROM products WHERE id = ?", (product_id,))
                return cursor.rowcount > 0

    def archive_product(self, product_id: int) -> bool:
        """
        Phase 2: Safely archives (deactivates) a product with historical records
        so it no longer appears in new sales or purchases while preserving all historical integrity.
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE products SET is_active = 0 WHERE id = ?", (product_id,))
            return cursor.rowcount > 0

    def unarchive_product(self, product_id: int) -> bool:
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE products SET is_active = 1 WHERE id = ?", (product_id,))
            return cursor.rowcount > 0

    def get_summary_stats(self):
        """
        Calculates Quick Stats for the Sidebar:
        - Total Products
        - Low stock products
        - Total inventory valuation in EGP
        """
        query = """
            SELECT 
                SUM(CASE WHEN COALESCE(p.is_active, 1) = 1 THEN 1 ELSE 0 END) AS total_products,
                SUM(CASE WHEN COALESCE(p.is_active, 1) = 1 AND COALESCE(stock.qty, 0) <= p.min_stock AND COALESCE(stock.qty, 0) > 0 THEN 1 ELSE 0 END) AS low_stock_count,
                SUM(CASE WHEN COALESCE(p.is_active, 1) = 1 AND COALESCE(stock.qty, 0) <= 0 THEN 1 ELSE 0 END) AS out_of_stock_count,
                COALESCE(SUM(CASE WHEN COALESCE(p.is_active, 1) = 1 THEN COALESCE(stock.val, 0) ELSE 0 END), 0) AS total_inventory_value
            FROM products p
            LEFT JOIN (
                SELECT product_id,
                       SUM(CASE WHEN quantity_remaining > 0 AND (expiry_date IS NULL OR TRIM(expiry_date) = '' OR date(expiry_date) >= date('now', 'localtime')) THEN quantity_remaining ELSE 0.0 END) AS qty,
                       SUM(CASE WHEN quantity_remaining > 0 THEN quantity_remaining * purchase_cost ELSE 0.0 END) AS val
                FROM batches
                GROUP BY product_id
            ) stock ON p.id = stock.product_id
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query)
            row = cursor.fetchone()

            cursor.execute("SELECT COUNT(*) FROM customers WHERE COALESCE(is_active, 1) = 1")
            cust_cnt = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM suppliers WHERE COALESCE(is_active, 1) = 1")
            supp_cnt = cursor.fetchone()[0]

            return {
                "total_products": row["total_products"] or 0,
                "low_stock_count": row["low_stock_count"] or 0,
                "out_of_stock_count": row["out_of_stock_count"] or 0,
                "total_inventory_value": row["total_inventory_value"] or 0.0,
                "customers_count": cust_cnt or 0,
                "suppliers_count": supp_cnt or 0,
            }

    def get_categories(self):
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, name, code, description FROM categories ORDER BY AR_SORT_KEY(name) ASC, id ASC")
            return [dict(r) for r in cursor.fetchall()]

    def add_category(self, name: str, code: str = None, description: str = None) -> int:
        """
        Creates a new product category after validating that the name
        is non-empty and does not duplicate an existing category.
        """
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("يرجى إدخال اسم التصنيف.")

        norm_target = normalize_arabic(clean_name)
        clean_code = (code or "").strip() or None
        clean_desc = (description or "").strip() or None

        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, name, code FROM categories")
            for row in cursor.fetchall():
                if normalize_arabic(row["name"]) == norm_target or row["name"].strip() == clean_name:
                    raise ValueError(f"التصنيف «{row['name']}» موجود بالفعل.")
                if clean_code and row["code"] and row["code"].strip().upper() == clean_code.upper():
                    raise ValueError(f"كود التصنيف «{clean_code}» مستخدم بالفعل لتصنيف آخر.")

            cursor.execute(
                "INSERT INTO categories (name, code, description) VALUES (?, ?, ?)",
                (clean_name, clean_code, clean_desc),
            )
            return cursor.lastrowid

    def get_category_deletion_status(self, category_id: int) -> dict:
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) AS c FROM products WHERE category_id = ?", (category_id,))
            cnt = cursor.fetchone()["c"]
            if cnt > 0:
                return {
                    "can_delete": False,
                    "product_count": cnt,
                    "reason": f"مرتبط بهذا التصنيف عدد ({cnt}) منتج في دليل الأصناف.",
                }
            return {"can_delete": True, "product_count": 0, "reason": ""}

    def delete_category(self, category_id: int) -> bool:
        status = self.get_category_deletion_status(category_id)
        if not status["can_delete"]:
            raise ValueError(status["reason"])
        with self.db.connection() as conn:
            conn.execute("DELETE FROM categories WHERE id = ?", (category_id,))
        return True

    def get_brands(self):
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, name, origin FROM brands ORDER BY AR_SORT_KEY(name) ASC, id ASC")
            return [dict(r) for r in cursor.fetchall()]

    def add_brand(self, name: str, origin: str = None) -> int:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("يرجى إدخال اسم الشركة / العلامة التجارية.")
        norm_target = normalize_arabic(clean_name)
        clean_origin = (origin or "").strip() or None
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, name FROM brands")
            for row in cursor.fetchall():
                if normalize_arabic(row["name"]) == norm_target or row["name"].strip() == clean_name:
                    raise ValueError(f"العلامة التجارية «{row['name']}» موجودة بالفعل.")
            cursor.execute("INSERT INTO brands (name, origin) VALUES (?, ?)", (clean_name, clean_origin))
            return cursor.lastrowid

    def get_brand_deletion_status(self, brand_id: int) -> dict:
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) AS c FROM products WHERE brand_id = ?", (brand_id,))
            cnt = cursor.fetchone()["c"]
            if cnt > 0:
                return {
                    "can_delete": False,
                    "product_count": cnt,
                    "reason": f"مرتبطة بهذه العلامة التجارية عدد ({cnt}) منتج في دليل الأصناف.",
                }
            return {"can_delete": True, "product_count": 0, "reason": ""}

    def delete_brand(self, brand_id: int) -> bool:
        status = self.get_brand_deletion_status(brand_id)
        if not status["can_delete"]:
            raise ValueError(status["reason"])
        with self.db.connection() as conn:
            conn.execute("DELETE FROM brands WHERE id = ?", (brand_id,))
        return True

    def get_units(self, include_inactive: bool = False):
        query = "SELECT id, name, symbol, COALESCE(is_active, 1) AS is_active FROM units"
        if not include_inactive:
            query += " WHERE COALESCE(is_active, 1) = 1"
        query += " ORDER BY AR_SORT_KEY(name) ASC, id ASC"
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query)
            return [dict(r) for r in cursor.fetchall()]

    def add_unit(self, name: str, symbol: str = None) -> int:
        """
        Adds a new base unit to the database after validating that the name is non-empty
        and does not duplicate an existing active unit.
        """
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("يرجى إدخال اسم الوحدة الأساسية.")

        clean_symbol = (symbol or clean_name).strip() or clean_name
        norm_target = normalize_arabic(clean_name)

        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, name, COALESCE(is_active, 1) AS is_active FROM units")
            for row in cursor.fetchall():
                if normalize_arabic(row["name"]) == norm_target or row["name"].strip().lower() == clean_name.lower():
                    if int(row["is_active"]) == 0:
                        cursor.execute(
                            "UPDATE units SET is_active = 1, name = ?, symbol = ? WHERE id = ?",
                            (clean_name, clean_symbol, row["id"])
                        )
                        return int(row["id"])
                    raise ValueError(f"الوحدة الأساسية «{row['name']}» موجودة بالفعل.")

            cursor.execute(
                "INSERT INTO units (name, symbol, is_active) VALUES (?, ?, 1)",
                (clean_name, clean_symbol)
            )
            return cursor.lastrowid

    def get_unit_deletion_status(self, unit_id: int) -> dict:
        """
        Checks if a unit is referenced by any products, product_units, purchases, or sales invoices.
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, name, COALESCE(is_active, 1) AS is_active FROM units WHERE id = ?", (unit_id,))
            unit = cursor.fetchone()
            if not unit:
                return {
                    "exists": False,
                    "can_delete": False,
                    "has_history": False,
                    "reason": "الوحدة الأساسية غير موجودة.",
                }

            unit_name = unit["name"]
            cursor.execute("SELECT COUNT(*) FROM products WHERE base_unit_id = ?", (unit_id,))
            prod_count = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM product_units WHERE unit_id = ?", (unit_id,))
            pu_count = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM sales_invoice_lines WHERE unit_name = ?", (unit_name,))
            sales_count = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM purchase_invoice_lines WHERE unit_name = ?", (unit_name,))
            purchase_count = cursor.fetchone()[0]

            has_history = (prod_count > 0) or (pu_count > 0) or (sales_count > 0) or (purchase_count > 0)
            reasons = []
            if prod_count > 0 or pu_count > 0:
                reasons.append(f"• مستخدمة في عدد ({prod_count + pu_count}) منتج مسجل")
            if sales_count > 0:
                reasons.append(f"• مرتبطة بعدد ({sales_count}) بند في فواتير المبيعات")
            if purchase_count > 0:
                reasons.append(f"• مرتبطة بعدد ({purchase_count}) بند في فواتير المشتريات")

            reason_text = ""
            if has_history:
                reason_text = (
                    f"لا يمكن حذف الوحدة الأساسية «{unit_name}» لارتباطها بمنتجات أو فواتير سابقة:\n"
                    + "\n".join(reasons)
                    + "\n\nحفاظاً على سلامة المنتجات والفواتير التاريخية، يُمنع حذف الوحدة المستخدمة."
                )

            return {
                "exists": True,
                "id": int(unit["id"]),
                "name": unit_name,
                "is_active": int(unit["is_active"]),
                "can_delete": not has_history,
                "has_history": has_history,
                "product_count": prod_count + pu_count,
                "sales_count": sales_count,
                "purchase_count": purchase_count,
                "reasons": reasons,
                "reason": reason_text,
            }

    def delete_unit(self, unit_id: int) -> bool:
        """
        Deletes a base unit ONLY if it is not referenced by any product, purchase, or sale.
        """
        status = self.get_unit_deletion_status(unit_id)
        if not status["exists"]:
            raise ValueError(status["reason"])
        if not status["can_delete"]:
            raise ValueError(status["reason"])

        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM units WHERE id = ?", (unit_id,))
            return cursor.rowcount > 0

    def deactivate_unit(self, unit_id: int) -> bool:
        """Safely deactivates a referenced unit so existing products/invoices keep their valid unit reference."""
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE units SET is_active = 0 WHERE id = ?", (unit_id,))
            return cursor.rowcount > 0


