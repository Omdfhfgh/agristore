"""
Application Startup Authentication Service for AlMakhzan (المخزن).
Provides PBKDF2-HMAC-SHA256 password protection for optional application launch security.
Completely independent of the database reset password and commercial offline licensing.
"""
from __future__ import annotations
import os
import hashlib
import hmac
try:
    import secrets
except ImportError:
    secrets = None
from database.db_manager import DatabaseManager


class AppAuthService:
    PBKDF2_ITERATIONS = 100_000
    SALT_BYTES = 16

    SETTING_HASH_KEY = "app_startup_password_hash"
    SETTING_SALT_KEY = "app_startup_password_salt"

    def __init__(self, db: DatabaseManager = None):
        self.db = db or DatabaseManager.get_instance()

    def is_configured(self) -> bool:
        """Returns True if a startup password has been set, False otherwise."""
        salt = self.db.get_setting(self.SETTING_SALT_KEY, "")
        pw_hash = self.db.get_setting(self.SETTING_HASH_KEY, "")
        return bool(salt and pw_hash)

    def set_password(self, password: str, confirm_password: str = None) -> tuple[bool, str]:
        """Sets a new application startup password with a cryptographically secure salt."""
        pwd_clean = (password or "").strip()
        if not pwd_clean or len(pwd_clean) < 4:
            return False, "كلمة سر البرنامج يجب أن لا تقل عن 4 خانات."

        if confirm_password is not None and confirm_password.strip() != pwd_clean:
            return False, "كلمتا السر غير متطابقتين. يرجى التأكد من كتابة نفس كلمة السر."

        if secrets is not None and hasattr(secrets, "token_hex"):
            salt = secrets.token_hex(self.SALT_BYTES)
        else:
            salt = os.urandom(self.SALT_BYTES).hex()

        derived = hashlib.pbkdf2_hmac(
            "sha256",
            pwd_clean.encode("utf-8"),
            bytes.fromhex(salt),
            self.PBKDF2_ITERATIONS,
        ).hex()

        self.db.set_setting(self.SETTING_SALT_KEY, salt)
        self.db.set_setting(self.SETTING_HASH_KEY, derived)
        return True, "تم حفظ وتفعيل كلمة سر تشغيل البرنامج بنجاح."

    def verify_password(self, password: str) -> bool:
        """Verifies the entered password against the stored PBKDF2 hash using constant-time comparison."""
        pwd_clean = (password or "").strip()
        if not pwd_clean:
            return False

        salt = self.db.get_setting(self.SETTING_SALT_KEY, "")
        expected_hash = self.db.get_setting(self.SETTING_HASH_KEY, "")
        if not salt or not expected_hash:
            return False

        try:
            computed_hash = hashlib.pbkdf2_hmac(
                "sha256",
                pwd_clean.encode("utf-8"),
                bytes.fromhex(salt),
                self.PBKDF2_ITERATIONS,
            ).hex()
            return hmac.compare_digest(computed_hash, expected_hash)
        except Exception:
            return False

    def change_password(self, old_password: str, new_password: str, confirm_password: str = None) -> tuple[bool, str]:
        """Changes the startup password, requiring the current password for verification."""
        if not self.is_configured():
            return self.set_password(new_password, confirm_password)

        if not self.verify_password(old_password):
            return False, "كلمة السر الحالية غير صحيحة. يرجى المحاولة مرة أخرى."

        if confirm_password is not None and confirm_password.strip() != (new_password or "").strip():
            return False, "كلمتا السر غير متطابقتين. يرجى التأكد من كتابة نفس كلمة السر."

        pwd_clean = (new_password or "").strip()
        if not pwd_clean or len(pwd_clean) < 4:
            return False, "كلمة السر الجديدة يجب أن لا تقل عن 4 خانات."

        return self.set_password(new_password, confirm_password)

    def remove_password(self, current_password: str = "", force: bool = False) -> tuple[bool, str]:
        """Removes the startup password after verifying the current password, or forcefully if force=True."""
        if not self.is_configured():
            return True, "لا توجد كلمة سر معينة حالياً."

        if not force and not self.verify_password(current_password):
            return False, "كلمة السر الحالية غير صحيحة. تعذر إلغاء كلمة السر."

        self.db.set_setting(self.SETTING_SALT_KEY, "")
        self.db.set_setting(self.SETTING_HASH_KEY, "")
        return True, "تم إلغاء كلمة سر البرنامج بنجاح. سيفتح البرنامج مباشرة بدون كلمة سر."
