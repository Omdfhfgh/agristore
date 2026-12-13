"""
Main Customer Application Entry Point for AgriStore
1. Verifies the offline Ed25519 PC license BEFORE opening any protected application screens.
2. Shows the standalone Arabic RTL ActivationDialog if no valid license exists for this PC.
3. Exits cleanly without exposing protected screens or altering business data if activation is canceled.
4. Initializes the local SQLite database and launches MainWindow maximized after activation succeeds.
"""
from __future__ import annotations
import os
import sys
from PySide6.QtWidgets import QApplication, QMessageBox

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from database.db_manager import DatabaseManager
from licensing.license_verifier import LicenseVerifier
from ui.dialogs.activation_dialog import ActivationDialog
from ui.main_window import MainWindow


def is_dev_mode_requested() -> bool:
    """
    Development test mechanism:
    Strictly disabled in frozen production executables (PyInstaller).
    Only active when running from source with explicit --dev-mode or AGRISTORE_DEV_MODE=1.
    """
    if getattr(sys, "frozen", False):
        return False
    if "--dev-mode" in sys.argv or os.environ.get("AGRISTORE_DEV_MODE") == "1":
        return True
    return False


def verify_or_activate_startup(verifier: LicenseVerifier = None, allow_dev_mode: bool = None) -> dict | None:
    """
    Performs the real startup license verification gate before any protected window is created.
    Returns the validated license payload dictionary on success, or None if activation was
    canceled or failed (blocking access to MainWindow).
    """
    if allow_dev_mode is None:
        allow_dev_mode = is_dev_mode_requested()

    if allow_dev_mode:
        return {
            "shop_name": "نسخة المطور والاختبار (Development Mode)",
            "license_id": "DEV-MODE",
            "is_dev_mode": True,
        }

    active_verifier = verifier or LicenseVerifier()
    ok, _msg, payload = active_verifier.verify_license_file()
    if ok and payload:
        return payload

    dlg = ActivationDialog(allow_dev_mode=False, verifier=active_verifier)
    if dlg.exec() == ActivationDialog.Accepted and dlg.activated_payload:
        return dlg.activated_payload

    return None


from utils.icon_loader import get_app_icon, log_app_icon_path_once


def main():
    # One line per run in %LOCALAPPDATA%\AgriStore\logs\app-icon.log naming the icon
    # file that was found, so a missing or misplaced icon is diagnosable on a
    # customer machine. Runs for the self-test too.
    log_app_icon_path_once()

    # Build verification hook used by the Windows CI (see docs/BUILD_WINDOWS.md).
    # It renders one sample invoice and exits; it never opens a business screen.
    if "--self-test" in sys.argv:
        from agristore_self_test import run_self_test
        sys.exit(run_self_test())

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("AlMakhzan")
    # No setApplicationDisplayName: on Windows Qt appends it to every window title,
    # which made the title bar read "…الدائمة - المتجر — لإدارة المبيعات والمخزون".
    # Each window carries its own Arabic title instead.
    app.setWindowIcon(get_app_icon())

    try:
        # 1. Verify License FIRST before opening any protected business screens
        license_payload = verify_or_activate_startup()
        if not license_payload:
            sys.exit(0)

        # 2. Initialize the SQLite business database: schema only, no sample data.
        # A new install starts empty on purpose. database/seed_data.py still holds
        # seed_database() for tests and for a developer who wants sample rows.
        DatabaseManager.get_instance()

        # 3. Verify Optional Application Startup Password
        from services.app_auth_service import AppAuthService
        from ui.dialogs.app_password_dialogs import StartupLoginDialog

        auth_svc = AppAuthService()
        if auth_svc.is_configured():
            login_dlg = StartupLoginDialog(auth_service=auth_svc)
            if login_dlg.exec() != StartupLoginDialog.Accepted or not login_dlg.authenticated:
                sys.exit(0)

        # 4. Launch single MainWindow in Maximized state
        win = MainWindow(license_info=license_payload)
        win.showMaximized()
        sys.exit(app.exec())
    except SystemExit:
        raise
    except Exception as e:
        QMessageBox.critical(
            None,
            "خطأ في بدء تشغيل البرنامج",
            f"حدث خطأ غير متوقع أثناء بدء تشغيل برنامج المتجر:\n{str(e)}"
        )
        sys.exit(1)


if __name__ == "__main__":
    main()


