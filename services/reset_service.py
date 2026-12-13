"""
Reset Service for AgriStore (المخزن).
Provides password-protected business data reset with dedicated salted PBKDF2 hash,
verified automatic pre-reset backup, confirmation workflows, password-changing workflow,
and complete preservation of licenses, schema, device bindings, and system credentials.
"""
import os
import sqlite3
import hashlib
try:
    import secrets
except ImportError:
    secrets = None
import hmac
from datetime import datetime
from database.db_manager import DatabaseManager


class ResetService:
    PBKDF2_ITERATIONS = 100_000
    SALT_BYTES = 16

    def __init__(self, db: DatabaseManager = None):
        self.db = db or DatabaseManager.get_instance()

    def is_configured(self) -> bool:
        """Checks if a dedicated reset password has been configured."""
        salt = self.db.get_setting("reset_password_salt", "")
        pw_hash = self.db.get_setting("reset_password_hash", "")
        return bool(salt and pw_hash)

    def set_password(self, password: str) -> tuple[bool, str]:
        """Sets the dedicated reset password."""
        if not password or len(password.strip()) < 4:
            return False, "كلمة السر يجب أن لا تقل عن 4 أحرف أو أرقام."

        if secrets is not None and hasattr(secrets, "token_hex"):
            salt = secrets.token_hex(self.SALT_BYTES)
        else:
            salt = os.urandom(self.SALT_BYTES).hex()
        derived = hashlib.pbkdf2_hmac(
            'sha256',
            password.encode('utf-8'),
            bytes.fromhex(salt),
            self.PBKDF2_ITERATIONS
        ).hex()

        self.db.set_setting("reset_password_salt", salt)
        self.db.set_setting("reset_password_hash", derived)
        return True, "تم حفظ كلمة سر تصفير البرنامج بنجاح."

    def verify_password(self, password: str) -> bool:
        """Verifies the reset password against the stored PBKDF2 hash."""
        if not password:
            return False
        salt = self.db.get_setting("reset_password_salt", "")
        expected_hash = self.db.get_setting("reset_password_hash", "")
        if not salt or not expected_hash:
            return False

        try:
            computed_hash = hashlib.pbkdf2_hmac(
                'sha256',
                password.encode('utf-8'),
                bytes.fromhex(salt),
                self.PBKDF2_ITERATIONS
            ).hex()
            return hmac.compare_digest(computed_hash, expected_hash)
        except Exception:
            return False

    def change_password(self, old_password: str, new_password: str) -> tuple[bool, str]:
        """Changes the reset password, requiring the old password if already configured."""
        if self.is_configured():
            if not self.verify_password(old_password):
                return False, "كلمة السر الحالية غير صحيحة."

        if not new_password or len(new_password.strip()) < 4:
            return False, "كلمة السر الجديدة يجب أن لا تقل عن 4 أحرف أو أرقام."

        return self.set_password(new_password)

    def create_verified_backup(self) -> tuple[bool, str, str]:
        """
        Creates an automatic pre-reset backup and verifies its integrity.
        Returns: (success, backup_path, message)
        """
        base_dir = os.path.dirname(os.path.abspath(self.db.db_path))
        backups_dir = os.path.join(base_dir, "backups")
        os.makedirs(backups_dir, exist_ok=True)

        timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = os.path.join(backups_dir, f"backup_before_reset_{timestamp_str}.db")

        # 1. Run backup
        success, msg = self.db.backup_database(backup_path)
        if not success:
            return False, "", f"فشل إنشاء النسخة الاحتياطية التلقائية: {msg}"

        # 2. Verify backup
        if not os.path.exists(backup_path) or os.path.getsize(backup_path) == 0:
            return False, "", "ملف النسخة الاحتياطية فارغ أو غير موجود."

        test_conn = None
        try:
            test_conn = sqlite3.connect(backup_path)
            test_cur = test_conn.cursor()
            test_cur.execute("PRAGMA integrity_check")
            check_result = test_cur.fetchone()
            if not check_result or check_result[0] != "ok":
                return False, "", f"فشل فحص سلامة النسخة الاحتياطية: {check_result}"

            test_cur.execute("SELECT COUNT(*) FROM licenses")
        except Exception as e:
            return False, "", f"تعذر التحقق من سلامة النسخة الاحتياطية: {str(e)}"
        finally:
            if test_conn:
                test_conn.close()

        return True, backup_path, "تم إنشاء وفحص النسخة الاحتياطية بنجاح."

    def execute_business_reset(self, password: str, clear_shop_profile: bool = False) -> tuple[bool, str]:
        """
        Executes a safe reset of business transactional and catalog data.
        Strictly preserves licenses, hardware fingerprint, security hashes,
        and database structure.
        """
        if not self.is_configured():
            return False, "لم يتم ضبط كلمة سر تصفير البرنامج بعد."

        if not self.verify_password(password):
            return False, "كلمة سر تصفير البرنامج غير صحيحة."

        # Step 1: Create and verify automatic backup before touching any data
        ok, backup_path, backup_msg = self.create_verified_backup()
        if not ok:
            return False, f"تم إلغاء عملية التصفير لعدم تمكن النظام من إنشاء نسخة احتياطية آمنة:\n{backup_msg}"

        # Step 2: Atomic deletion of business data
        business_tables = [
            "sales_batch_allocations",
            "sales_invoice_lines",
            "sales_returns",
            "sales_invoices",
            "purchase_invoice_lines",
            "purchase_invoices",
            "stock_movements",
            "stocktake_lines",
            "stocktake_sessions",
            "batches",
            "product_units",
            "products",
            "customer_payments",
            "customers",
            "supplier_payments",
            "suppliers",
            "expenses",
            "expense_categories",
            "categories",
            "brands"
        ]

        try:
            with self.db.connection() as conn:
                conn.execute("PRAGMA foreign_keys = OFF;")
                cursor = conn.cursor()

                for tbl in business_tables:
                    cursor.execute(f"DELETE FROM {tbl};")

                # Reset autoincrement sequences
                placeholders = ",".join("?" for _ in business_tables)
                cursor.execute(f"DELETE FROM sqlite_sequence WHERE name IN ({placeholders});", business_tables)

                # Explicitly record seed guard so application restart NEVER re-populates demo products
                cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('initial_seed_completed', '1');")

                # Optional: clear shop identity info if user explicitly requested
                if clear_shop_profile:
                    cursor.execute("""
                        DELETE FROM settings 
                        WHERE key IN ('shop_name', 'phone', 'address', 'tax_number', 'invoice_footer')
                    """)

                conn.execute("PRAGMA foreign_keys = ON;")
                cursor.execute("PRAGMA foreign_key_check;")
                fk_violations = cursor.fetchall()
                if fk_violations:
                    raise RuntimeError(f"انتهاك قيود الربط بعد التصفير: {fk_violations}")

                cursor.execute("PRAGMA integrity_check;")
                check = cursor.fetchone()
                if not check or check[0] != "ok":
                    raise RuntimeError("فشل فحص سلامة قاعدة البيانات بعد التصفير.")

            return True, f"تم تصفير بيانات البرنامج بنجاح.\n\nتم حفظ نسخة احتياطية آمنة ومفحوصة تلقائياً في:\n{backup_path}"
        except Exception as e:
            return False, f"فشل تنفيذ عملية التصفير وتم التراجع عن التغييرات:\n{str(e)}"

