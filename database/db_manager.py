"""
Database Manager for AgriStore
Handles SQLite connections, schema migrations, transactions,
and safe online backups using SQLite backup API.
"""
import os
import re
import sys
import sqlite3
import shutil
from datetime import datetime
from contextlib import contextmanager
from utils.arabic_search import normalize_arabic, arabic_sort_key

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEGACY_WORKSPACE_DB_PATH = os.path.join(PROJECT_ROOT, "agristore.db")


def get_user_database_dir() -> str:
    """Returns the writable per-user application data directory for the SQLite business database."""
    local_appdata = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or os.path.expanduser("~")
    db_dir = os.path.join(local_appdata, "AgriStore", "data")
    os.makedirs(db_dir, exist_ok=True)
    return db_dir


def get_user_database_path() -> str:
    """Returns the canonical per-user SQLite database path (%LOCALAPPDATA%\\AgriStore\\data\\agristore.db)."""
    return os.path.join(get_user_database_dir(), "agristore.db")


def resolve_default_db_path() -> str:
    """
    Resolves the active SQLite database path:
    - If AGRISTORE_DB_PATH is explicitly set, uses it.
    - When running as a packaged Windows executable (frozen) or when AGRISTORE_USE_APPDATA_DB=1,
      uses %LOCALAPPDATA%\\AgriStore\\data\\agristore.db and safely migrates any existing agristore.db
      on first run so no business data is ever lost.
    - When running from source in the development workspace, preserves d:\\AgriStore\\agristore.db
      and also ensures an initial migrated copy exists in %LOCALAPPDATA%\\AgriStore\\data\\agristore.db.
    """
    env_db = os.environ.get("AGRISTORE_DB_PATH", "").strip()
    if env_db:
        return env_db

    user_db_path = get_user_database_path()

    # Safe first-run migration to user_db_path if an existing database exists
    if not os.path.exists(user_db_path):
        candidates = [LEGACY_WORKSPACE_DB_PATH]
        if getattr(sys, "frozen", False):
            candidates.insert(0, os.path.join(os.path.dirname(sys.executable), "agristore.db"))
        for candidate in candidates:
            if os.path.exists(candidate) and os.path.getsize(candidate) > 0:
                try:
                    os.makedirs(os.path.dirname(user_db_path), exist_ok=True)
                    shutil.copy2(candidate, user_db_path)
                    break
                except Exception:
                    pass

    if getattr(sys, "frozen", False) or os.environ.get("AGRISTORE_USE_APPDATA_DB") == "1":
        return user_db_path

    return LEGACY_WORKSPACE_DB_PATH


def resolve_schema_path() -> str:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = os.path.join(sys._MEIPASS, "database", "schema.sql")
        if os.path.exists(bundled):
            return bundled
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")


DEFAULT_DB_PATH = resolve_default_db_path()
SCHEMA_PATH = resolve_schema_path()


class DatabaseManager:
    _instance = None

    def __new__(cls, db_path=None):
        if cls._instance is None:
            cls._instance = super(DatabaseManager, cls).__new__(cls)
            cls._instance.db_path = db_path or resolve_default_db_path()
            cls._instance._init_db()
        return cls._instance

    @classmethod
    def get_instance(cls, db_path=None):
        if cls._instance is None:
            cls(db_path)
        return cls._instance

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.create_function("NORM_AR", 1, normalize_arabic, deterministic=True)
        conn.create_function("AR_SORT_KEY", 1, arabic_sort_key, deterministic=True)
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        return conn

    @contextmanager
    def connection(self):
        conn = self._get_connection()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self):
        """Execute schema.sql and safe migrations to ensure all tables, columns, and indexes exist."""
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        with self.connection() as conn:
            if os.path.exists(SCHEMA_PATH):
                with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
                    schema_sql = f.read()
                conn.executescript(schema_sql)
            self._run_migrations(conn)
            self._ensure_default_settings(conn)

    def _run_migrations(self, conn):
        """Safely migrates existing database tables while preserving all historical data."""
        cursor = conn.cursor()

        def _table_columns(table_name: str) -> set:
            cursor.execute(f"PRAGMA table_info({table_name})")
            return {row["name"] for row in cursor.fetchall()}

        # 1. sales_invoices: invoice_time, discount_type, discount_percent
        sales_cols = _table_columns("sales_invoices")
        if "invoice_time" not in sales_cols:
            conn.execute("ALTER TABLE sales_invoices ADD COLUMN invoice_time TEXT")
        if "discount_type" not in sales_cols:
            # Existing invoices were saved with fixed monetary discounts; preserve as 'AMOUNT'
            conn.execute("ALTER TABLE sales_invoices ADD COLUMN discount_type TEXT NOT NULL DEFAULT 'AMOUNT'")
        if "discount_percent" not in sales_cols:
            conn.execute("ALTER TABLE sales_invoices ADD COLUMN discount_percent REAL NOT NULL DEFAULT 0.0")
        if "credit_applied" not in sales_cols:
            # Portion of paid_amount that came from the customer's credit balance (not cash received)
            conn.execute("ALTER TABLE sales_invoices ADD COLUMN credit_applied REAL NOT NULL DEFAULT 0.0")
        self._backfill_credit_applied(conn)

        # 2. products.is_active, customers.is_active, suppliers.is_active, units.is_active for safe archiving
        prod_cols = _table_columns("products")
        if "is_active" not in prod_cols:
            conn.execute("ALTER TABLE products ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")

        cust_cols = _table_columns("customers")
        if "is_active" not in cust_cols:
            conn.execute("ALTER TABLE customers ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")

        sup_cols = _table_columns("suppliers")
        if "is_active" not in sup_cols:
            conn.execute("ALTER TABLE suppliers ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")

        unit_cols = _table_columns("units")
        if "is_active" not in unit_cols:
            conn.execute("ALTER TABLE units ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")

        # 3. expenses.payment_method & dedicated expense_categories table
        exp_cols = _table_columns("expenses")
        if "payment_method" not in exp_cols:
            conn.execute("ALTER TABLE expenses ADD COLUMN payment_method TEXT DEFAULT 'نقدي'")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS expense_categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        default_exp_cats = [
            "إيجار المحل",
            "كهرباء ومياه",
            "نقل وشحن",
            "أجور وعمالة",
            "صيانة وإصلاحات",
            "مصاريف إدارية",
            "أخرى",
        ]
        for cat_name in default_exp_cats:
            conn.execute("INSERT OR IGNORE INTO expense_categories (name) VALUES (?)", (cat_name,))

        # Preserve any custom categories already recorded in historical expenses
        conn.execute("""
            INSERT OR IGNORE INTO expense_categories (name)
            SELECT DISTINCT TRIM(category) FROM expenses
            WHERE category IS NOT NULL AND TRIM(category) != ''
        """)

        # 4. sales_batch_allocations & sales_returns tables for multi-batch FEFO tracking & product returns
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sales_batch_allocations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_id INTEGER NOT NULL,
                invoice_line_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                batch_id INTEGER,
                quantity REAL NOT NULL,
                returned_quantity REAL NOT NULL DEFAULT 0.0,
                unit_cost REAL NOT NULL DEFAULT 0.0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (invoice_id) REFERENCES sales_invoices(id) ON DELETE CASCADE,
                FOREIGN KEY (invoice_line_id) REFERENCES sales_invoice_lines(id) ON DELETE CASCADE,
                FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE RESTRICT,
                FOREIGN KEY (batch_id) REFERENCES batches(id) ON DELETE SET NULL
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sales_alloc_invoice ON sales_batch_allocations(invoice_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sales_alloc_line ON sales_batch_allocations(invoice_line_id)")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS sales_returns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                return_number TEXT NOT NULL UNIQUE,
                invoice_id INTEGER,
                invoice_line_id INTEGER,
                product_id INTEGER NOT NULL,
                batch_id INTEGER,
                customer_id INTEGER,
                unit_name TEXT DEFAULT 'عبوة',
                quantity REAL NOT NULL,
                unit_price REAL NOT NULL DEFAULT 0.0,
                unit_cost REAL NOT NULL DEFAULT 0.0,
                total_refund REAL NOT NULL DEFAULT 0.0,
                total_cost REAL NOT NULL DEFAULT 0.0,
                return_date DATE NOT NULL,
                return_time TEXT NOT NULL,
                reason TEXT,
                condition TEXT NOT NULL DEFAULT 'SELLABLE',
                refund_method TEXT NOT NULL DEFAULT 'نقدي',
                notes TEXT,
                idempotency_key TEXT UNIQUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                operator TEXT DEFAULT 'مدير النظام',
                FOREIGN KEY (invoice_id) REFERENCES sales_invoices(id) ON DELETE SET NULL,
                FOREIGN KEY (invoice_line_id) REFERENCES sales_invoice_lines(id) ON DELETE SET NULL,
                FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE RESTRICT,
                FOREIGN KEY (batch_id) REFERENCES batches(id) ON DELETE SET NULL,
                FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE SET NULL
            )
        """)
        sr_cols = _table_columns("sales_returns")
        if "unit_name" not in sr_cols:
            conn.execute("ALTER TABLE sales_returns ADD COLUMN unit_name TEXT DEFAULT 'عبوة'")
        if "refund_method" not in sr_cols:
            conn.execute("ALTER TABLE sales_returns ADD COLUMN refund_method TEXT NOT NULL DEFAULT 'نقدي'")
        # Keep invoices that were returned before the paid-after-return rule internally consistent
        self._realign_returned_invoices(conn)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sales_returns_invoice ON sales_returns(invoice_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sales_returns_product ON sales_returns(product_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sales_returns_date ON sales_returns(return_date)")

        # Idempotent backfill of sales_batch_allocations for historical sales_invoice_lines
        conn.execute("""
            INSERT INTO sales_batch_allocations (
                invoice_id, invoice_line_id, product_id, batch_id, quantity, returned_quantity, unit_cost
            )
            SELECT l.invoice_id, l.id, l.product_id, l.batch_id, l.quantity, 0.0, l.unit_cost
            FROM sales_invoice_lines l
            WHERE NOT EXISTS (
                SELECT 1 FROM sales_batch_allocations a WHERE a.invoice_line_id = l.id
            )
        """)

        # 5. Legacy single-expiry product migration safety check (if an older schema stored stock/expiry_date on products)
        prod_cols = _table_columns("products")
        if "stock_quantity" in prod_cols or "expiry_date" in prod_cols:
            qty_col = "stock_quantity" if "stock_quantity" in prod_cols else None
            exp_col = "expiry_date" if "expiry_date" in prod_cols else None
            if qty_col:
                cursor.execute(f"""
                    SELECT p.id, p.purchase_price, p.{qty_col} AS legacy_qty,
                           {f'p.{exp_col}' if exp_col else 'NULL'} AS legacy_exp
                    FROM products p
                    WHERE COALESCE(p.{qty_col}, 0) > 0
                      AND NOT EXISTS (SELECT 1 FROM batches b WHERE b.product_id = p.id)
                """)
                for r in cursor.fetchall():
                    conn.execute("""
                        INSERT INTO batches (
                            product_id, batch_number, expiry_date, quantity_received,
                            quantity_remaining, purchase_cost
                        ) VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        r["id"],
                        f"LEGACY-LOT-{r['id']}",
                        r["legacy_exp"],
                        float(r["legacy_qty"]),
                        float(r["legacy_qty"]),
                        float(r["purchase_price"] or 0.0),
                    ))

    def _backfill_credit_applied(self, conn):
        """
        Recovers the customer-credit part of paid_amount for invoices saved before the
        credit_applied column existed. That amount was written into the invoice notes as
        'تم خصم <amount> ج.م من رصيد العميل الدائن/المقدم'.
        """
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, notes FROM sales_invoices
            WHERE COALESCE(credit_applied, 0) = 0
              AND notes IS NOT NULL AND notes LIKE '%رصيد العميل%'
        """)
        updates = []
        for row in cursor.fetchall():
            match = re.search(r"تم خصم\s*([0-9,]+(?:\.[0-9]+)?)\s*ج", row["notes"] or "")
            if match:
                try:
                    amount = float(match.group(1).replace(",", ""))
                except ValueError:
                    continue
                if amount > 0:
                    updates.append((round(amount, 2), row["id"]))
        for amount, invoice_id in updates:
            conn.execute("UPDATE sales_invoices SET credit_applied = ? WHERE id = ?", (amount, invoice_id))

    def _realign_returned_invoices(self, conn):
        """
        Makes invoices that already carry returns consistent with the paid-after-return rule:
        the paid amount can never stay above the invoice value that remains after returns.
        Idempotent: invoices already in line are left untouched, and customer balances are not
        modified here (the settlement of old returns was recorded when they were made).
        """
        cursor = conn.cursor()
        cursor.execute("""
            SELECT s.id, s.total, s.paid_amount, s.remaining_amount,
                   COALESCE(s.credit_applied, 0) AS credit_applied,
                   COALESCE((SELECT SUM(sr.total_refund) FROM sales_returns sr WHERE sr.invoice_id = s.id), 0) AS returned_total
            FROM sales_invoices s
            WHERE EXISTS (SELECT 1 FROM sales_returns sr WHERE sr.invoice_id = s.id)
        """)
        for row in cursor.fetchall():
            total = float(row["total"] or 0.0)
            paid = float(row["paid_amount"] or 0.0)
            credit_used = float(row["credit_applied"] or 0.0)
            stored_remaining = float(row["remaining_amount"] or 0.0)
            new_total = round(max(0.0, total - float(row["returned_total"] or 0.0)), 2)
            new_paid = round(min(paid, new_total), 2)
            new_remaining = round(max(0.0, new_total - new_paid), 2)
            new_credit = round(min(credit_used, new_paid), 2)
            if (abs(new_paid - paid) > 1e-6 or abs(new_credit - credit_used) > 1e-6
                    or abs(new_remaining - stored_remaining) > 1e-6):
                conn.execute(
                    "UPDATE sales_invoices SET paid_amount = ?, remaining_amount = ?, credit_applied = ? WHERE id = ?",
                    (new_paid, new_remaining, new_credit, row["id"])
                )

    def _ensure_default_settings(self, conn):
        defaults = {
            "shop_name": "مؤسسة النماء للتجارة والتوريدات",
            "phone": "01098765432",
            "address": "طريق المحلة الكبرى - كفر الشيخ",
            "tax_number": "100-245-889",
            "commercial_reg": "45872",
            "currency": "جنيه",
            "low_stock_default": "20",
            "expiry_warning_days": "60",
            "invoice_footer": "شكراً لتعاملكم معنا",
            "auto_backup": "1",
            "theme": "classic_blue"
        }
        for k, v in defaults.items():
            conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

    def get_default_expiry_days(self) -> int:
        """
        Returns the expiry warning window in days, as the shop set it in Settings.
        Falls back to 60 when the setting is missing or not a positive number.
        """
        try:
            raw = self.get_setting("expiry_warning_days", "60")
            days = int(float(str(raw).strip()))
        except (TypeError, ValueError):
            return 60
        return days if days > 0 else 60

    def set_expiry_warning_days(self, days: int) -> int:
        """Stores the expiry warning window and returns the value actually saved."""
        try:
            value = int(days)
        except (TypeError, ValueError):
            value = 60
        if value <= 0:
            value = 60
        self.set_setting("expiry_warning_days", str(value))
        return value

    def create_pre_deletion_backup(self, entity_type: str = "entity") -> tuple[bool, str]:
        """
        Takes a quick automatic backup before any permanent deletion of product, customer, or supplier.
        """
        try:
            base_dir = os.path.dirname(os.path.abspath(self.db_path))
            backups_dir = os.path.join(base_dir, "backups")
            os.makedirs(backups_dir, exist_ok=True)
            from datetime import datetime
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = os.path.join(backups_dir, f"backup_before_delete_{entity_type}_{ts}.db")
            return self.backup_database(backup_path)
        except Exception as e:
            return False, str(e)

    def backup_database(self, backup_target_path):
        """
        Safely backups the SQLite database using SQLite's online backup API,
        preventing file corruption during active writes.
        """
        os.makedirs(os.path.dirname(os.path.abspath(backup_target_path)), exist_ok=True)
        src_conn = self._get_connection()
        try:
            dest_conn = sqlite3.connect(backup_target_path)
            try:
                src_conn.backup(dest_conn)
            finally:
                dest_conn.close()
            return True, f"تم إنشاء النسخة الاحتياطية بنجاح في: {backup_target_path}"
        except Exception as e:
            return False, f"فشل النسخ الاحتياطي: {str(e)}"
        finally:
            src_conn.close()

    def restore_database(self, backup_source_path):
        """
        Safely restores database from backup.
        Validates backup first before replacing.
        """
        if not os.path.exists(backup_source_path):
            return False, "ملف النسخة الاحتياطية غير موجود."

        # Validate that the backup file is a valid SQLite DB with our expected tables
        test_conn = None
        try:
            test_conn = sqlite3.connect(backup_source_path)
            cursor = test_conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='products'")
            if not cursor.fetchone():
                return False, "ملف النسخة الاحتياطية غير صالح أو لا يحتوي على بيانات المتجر."
        except Exception as e:
            return False, f"الملف المختار ليس قاعدة بيانات سليمة: {str(e)}"
        finally:
            if test_conn is not None:
                test_conn.close()

        # Create a pre-restore safety copy of current db
        safety_copy = self.db_path + f".before_restore_{int(datetime.now().timestamp())}.bak"
        try:
            if os.path.exists(self.db_path):
                shutil.copy2(self.db_path, safety_copy)
        except Exception as e:
            return False, f"فشل إنشاء نسخة أمان قبل الاستعادة: {str(e)}"

        # Restore using sqlite backup from source to current
        try:
            src_conn = sqlite3.connect(backup_source_path)
            dest_conn = self._get_connection()
            try:
                src_conn.backup(dest_conn)
            finally:
                src_conn.close()
                dest_conn.close()
            return True, "تمت استعادة البيانات بنجاح!"
        except Exception as e:
            # Revert to safety copy
            if os.path.exists(safety_copy):
                shutil.copy2(safety_copy, self.db_path)
            return False, f"حدث خطأ أثناء الاستعادة: {str(e)}"

    def get_setting(self, key, default=""):
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
            row = cursor.fetchone()
            return row["value"] if row else default

    def set_setting(self, key, value):
        with self.connection() as conn:
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value))
            )

