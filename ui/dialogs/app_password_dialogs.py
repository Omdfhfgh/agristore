"""
Application Startup Password Dialogs for AlMakhzan (المخزن).
Implements the 4 modal workflows shown in the design specification:
1. StartupLoginDialog (شاشة الدخول عند تشغيل البرنامج)
2. SetAppPasswordDialog (إضافة كلمة سر جديدة)
3. ChangeAppPasswordDialog (تغيير كلمة السر)
4. RemoveAppPasswordDialog (إلغاء كلمة السر)
"""
import sys
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFrame, QMessageBox, QApplication, QWidget
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon, QAction
from utils.icon_loader import get_app_icon, get_pixmap
from services.app_auth_service import AppAuthService


def _apply_responsive_dialog_size(dialog, width, height=0, min_width=320, min_height=0):
    """Keep a dialog usable on small screens.

    Width is always clamped to the available screen area. A height of 0 keeps
    these compact dialogs on their natural height, so only the width is fixed.
    """
    screen = dialog.screen() or QApplication.primaryScreen()
    if screen is None:
        dialog.setFixedWidth(width)
        return
    available = screen.availableGeometry()
    target_width = max(320, min(width, available.width() - 32))
    if height <= 0:
        dialog.setFixedWidth(target_width)
        return
    target_height = max(260, min(height, available.height() - 48))
    dialog.setMinimumSize(min(min_width, target_width), min(min_height, target_height))
    dialog.resize(target_width, target_height)


class PasswordField(QLineEdit):
    """QLineEdit with built-in show/hide eye toggle button."""
    def __init__(self, placeholder="أدخل كلمة السر...", parent=None):
        super().__init__(parent)
        self.setPlaceholderText(placeholder)
        self.setEchoMode(QLineEdit.Password)
        self.setFixedHeight(36)
        self.setStyleSheet("""
            QLineEdit {
                background-color: #ffffff;
                border: 1.5px solid #cbd5e1;
                border-radius: 6px;
                padding: 0 10px;
                font-size: 10.5pt;
                color: #1e293b;
            }
            QLineEdit:focus {
                border-color: #1685E5;
            }
        """)

        # Add toggle visibility action
        self.toggle_action = QAction("👁", self)
        self.toggle_action.setToolTip("إظهار / إخفاء كلمة السر")
        self.toggle_action.triggered.connect(self._toggle_visibility)
        self.addAction(self.toggle_action, QLineEdit.TrailingPosition)
        self._is_visible = False

    def _toggle_visibility(self):
        self._is_visible = not self._is_visible
        if self._is_visible:
            self.setEchoMode(QLineEdit.Normal)
            self.toggle_action.setText("🔒")
        else:
            self.setEchoMode(QLineEdit.Password)
            self.toggle_action.setText("👁")


class StartupLoginDialog(QDialog):
    """
    Design 1: شاشة الدخول عند تشغيل البرنامج
    Centered modal with circular lock badge, prompt, password field,
    primary 'دخول' button, and 'إغلاق البرنامج' button.
    """
    def __init__(self, auth_service: AppAuthService = None, parent=None):
        super().__init__(parent)
        self.auth_service = auth_service or AppAuthService()
        self.authenticated = False

        self.setWindowTitle("كلمة سر البرنامج — المخزن")
        self.setWindowIcon(get_app_icon(32))
        self.setLayoutDirection(Qt.RightToLeft)
        _apply_responsive_dialog_size(self, 440)
        self.setWindowFlags(Qt.Dialog | Qt.WindowTitleHint | Qt.CustomizeWindowHint | Qt.WindowCloseButtonHint)
        self.setStyleSheet("background-color: #f8fafc;")

        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 28, 28, 24)
        layout.setSpacing(16)

        # Circular blue badge with lock icon
        badge_container = QWidget()
        b_lay = QHBoxLayout(badge_container)
        b_lay.setContentsMargins(0, 0, 0, 0)
        b_lay.setAlignment(Qt.AlignCenter)

        badge = QLabel()
        badge.setFixedSize(72, 72)
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet("""
            background-color: #e0f2fe;
            border-radius: 36px;
            border: 2px solid #bae6fd;
        """)
        lock_px = get_pixmap("lock", 38)
        if lock_px.isNull():
            badge.setText("🔒")
            badge.setStyleSheet(badge.styleSheet() + "font-size: 26pt;")
        else:
            badge.setPixmap(lock_px)
        b_lay.addWidget(badge)
        layout.addWidget(badge_container)

        # Title and Subtitle
        lbl_title = QLabel("كلمة سر البرنامج")
        lbl_title.setAlignment(Qt.AlignCenter)
        lbl_title.setStyleSheet("font-size: 15pt; font-weight: bold; color: #0f172a;")
        layout.addWidget(lbl_title)

        lbl_sub = QLabel("من فضلك أدخل كلمة سر البرنامج للمتابعة")
        lbl_sub.setAlignment(Qt.AlignCenter)
        lbl_sub.setStyleSheet("font-size: 9.5pt; color: #64748b;")
        layout.addWidget(lbl_sub)

        # Password input field
        self.inp_pwd = PasswordField(placeholder="أدخل كلمة السر هنا...")
        self.inp_pwd.returnPressed.connect(self._on_login)
        layout.addWidget(self.inp_pwd)

        # Error label (hidden by default)
        self.lbl_error = QLabel("")
        self.lbl_error.setAlignment(Qt.AlignCenter)
        self.lbl_error.setStyleSheet("color: #dc2626; font-weight: bold; font-size: 8.5pt;")
        self.lbl_error.setVisible(False)
        layout.addWidget(self.lbl_error)

        # Buttons
        btn_layout = QVBoxLayout()
        btn_layout.setSpacing(8)

        self.btn_login = QPushButton("🔓  دخول")
        self.btn_login.setCursor(Qt.PointingHandCursor)
        self.btn_login.setFixedHeight(40)
        self.btn_login.setStyleSheet("""
            QPushButton {
                background-color: #1685E5;
                color: #ffffff;
                font-size: 10.5pt;
                font-weight: bold;
                border-radius: 6px;
                border: none;
            }
            QPushButton:hover { background-color: #1272C4; }
            QPushButton:pressed { background-color: #0F5FA5; }
        """)
        self.btn_login.clicked.connect(self._on_login)
        btn_layout.addWidget(self.btn_login)

        self.btn_exit = QPushButton("⏻  إغلاق البرنامج")
        self.btn_exit.setCursor(Qt.PointingHandCursor)
        self.btn_exit.setFixedHeight(36)
        self.btn_exit.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #475569;
                font-size: 9.5pt;
                font-weight: bold;
                border-radius: 6px;
                border: 1px solid #cbd5e1;
            }
            QPushButton:hover { background-color: #f1f5f9; color: #0f172a; }
        """)
        self.btn_exit.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_exit)

        layout.addLayout(btn_layout)

    def _on_login(self):
        pwd = self.inp_pwd.text().strip()
        if not pwd:
            self.lbl_error.setText("يرجى إدخال كلمة سر البرنامج.")
            self.lbl_error.setVisible(True)
            self.inp_pwd.setFocus()
            return

        if self.auth_service.verify_password(pwd):
            self.authenticated = True
            self.accept()
        else:
            self.lbl_error.setText("كلمة السر غير صحيحة، يرجى المحاولة مرة أخرى.")
            self.lbl_error.setVisible(True)
            self.inp_pwd.selectAll()
            self.inp_pwd.setFocus()


class SetAppPasswordDialog(QDialog):
    """
    Design 3: إضافة كلمة سر جديدة
    """
    def __init__(self, auth_service: AppAuthService, parent=None):
        super().__init__(parent)
        self.auth_service = auth_service

        self.setWindowTitle("إضافة كلمة سر جديدة")
        self.setWindowIcon(get_app_icon(32))
        self.setLayoutDirection(Qt.RightToLeft)
        _apply_responsive_dialog_size(self, 420)
        self.setStyleSheet("background-color: #f8fafc;")

        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(14)

        # Info Box (Blue callout)
        info_box = QFrame()
        info_box.setStyleSheet("background-color: #e0f2fe; border: 1px solid #7dd3fc; border-radius: 6px; padding: 10px;")
        i_lay = QHBoxLayout(info_box)
        i_lay.setContentsMargins(4, 4, 4, 4)
        lbl_info = QLabel("ℹ️  ستتم مطالبتك بكلمة السر هذه عند كل مرة تشغيل للبرنامج.")
        lbl_info.setStyleSheet("color: #0369a1; font-weight: bold; font-size: 8.5pt;")
        lbl_info.setWordWrap(True)
        i_lay.addWidget(lbl_info)
        layout.addWidget(info_box)

        # Fields
        lbl_new = QLabel("كلمة السر الجديدة:")
        lbl_new.setStyleSheet("font-weight: bold; color: #1e293b; font-size: 9pt;")
        layout.addWidget(lbl_new)
        self.inp_new = PasswordField(placeholder="أدخل 4 خانات على الأقل...")
        layout.addWidget(self.inp_new)

        lbl_conf = QLabel("تأكيد كلمة السر:")
        lbl_conf.setStyleSheet("font-weight: bold; color: #1e293b; font-size: 9pt;")
        layout.addWidget(lbl_conf)
        self.inp_conf = PasswordField(placeholder="أعد إدخال كلمة السر للتأكيد...")
        layout.addWidget(self.inp_conf)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.btn_save = QPushButton("💾  حفظ كلمة السر")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setFixedHeight(36)
        self.btn_save.setStyleSheet("""
            QPushButton { background-color: #1685E5; color: #ffffff; font-weight: bold; border-radius: 6px; border: none; padding: 0 16px; }
            QPushButton:hover { background-color: #1272C4; }
        """)
        self.btn_save.clicked.connect(self._on_save)
        btn_row.addWidget(self.btn_save, 1)

        self.btn_cancel = QPushButton("✕  إلغاء")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setFixedHeight(36)
        self.btn_cancel.setStyleSheet("""
            QPushButton { background-color: #e2e8f0; color: #475569; font-weight: bold; border-radius: 6px; border: none; padding: 0 16px; }
            QPushButton:hover { background-color: #cbd5e1; }
        """)
        self.btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(self.btn_cancel, 0)

        layout.addLayout(btn_row)

    def _on_save(self):
        new_pwd = self.inp_new.text().strip()
        conf_pwd = self.inp_conf.text().strip()

        if not new_pwd:
            QMessageBox.warning(self, "بيانات ناقصة", "يرجى إدخال كلمة السر الجديدة.")
            self.inp_new.setFocus()
            return

        if len(new_pwd) < 4:
            QMessageBox.warning(self, "كلمة سر قصيرة", "كلمة السر يجب أن لا تقل عن 4 أحرف أو أرقام.")
            self.inp_new.setFocus()
            return

        if new_pwd != conf_pwd:
            QMessageBox.warning(self, "عدم تطابق", "كلمة السر وتأكيد كلمة السر غير متطابقين.")
            self.inp_conf.setFocus()
            return

        ok, msg = self.auth_service.set_password(new_pwd)
        if ok:
            QMessageBox.information(self, "تم الحفظ", msg)
            self.accept()
        else:
            QMessageBox.critical(self, "خطأ", msg)


class ChangeAppPasswordDialog(QDialog):
    """
    Design 4: تغيير كلمة السر
    """
    def __init__(self, auth_service: AppAuthService, parent=None):
        super().__init__(parent)
        self.auth_service = auth_service

        self.setWindowTitle("تغيير كلمة سر البرنامج")
        self.setWindowIcon(get_app_icon(32))
        self.setLayoutDirection(Qt.RightToLeft)
        _apply_responsive_dialog_size(self, 420)
        self.setStyleSheet("background-color: #f8fafc;")

        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)

        lbl_old = QLabel("كلمة السر الحالية:")
        lbl_old.setStyleSheet("font-weight: bold; color: #1e293b; font-size: 9pt;")
        layout.addWidget(lbl_old)
        self.inp_old = PasswordField(placeholder="أدخل كلمة السر الحالية...")
        layout.addWidget(self.inp_old)

        lbl_new = QLabel("كلمة السر الجديدة:")
        lbl_new.setStyleSheet("font-weight: bold; color: #1e293b; font-size: 9pt;")
        layout.addWidget(lbl_new)
        self.inp_new = PasswordField(placeholder="أدخل كلمة السر الجديدة...")
        layout.addWidget(self.inp_new)

        lbl_conf = QLabel("تأكيد كلمة السر الجديدة:")
        lbl_conf.setStyleSheet("font-weight: bold; color: #1e293b; font-size: 9pt;")
        layout.addWidget(lbl_conf)
        self.inp_conf = PasswordField(placeholder="أعد إدخال كلمة السر للتأكيد...")
        layout.addWidget(self.inp_conf)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.btn_save = QPushButton("💾  حفظ التغييرات")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setFixedHeight(36)
        self.btn_save.setStyleSheet("""
            QPushButton { background-color: #1685E5; color: #ffffff; font-weight: bold; border-radius: 6px; border: none; padding: 0 16px; }
            QPushButton:hover { background-color: #1272C4; }
        """)
        self.btn_save.clicked.connect(self._on_save)
        btn_row.addWidget(self.btn_save, 1)

        self.btn_cancel = QPushButton("✕  إلغاء")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setFixedHeight(36)
        self.btn_cancel.setStyleSheet("""
            QPushButton { background-color: #e2e8f0; color: #475569; font-weight: bold; border-radius: 6px; border: none; padding: 0 16px; }
            QPushButton:hover { background-color: #cbd5e1; }
        """)
        self.btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(self.btn_cancel, 0)

        layout.addLayout(btn_row)

    def _on_save(self):
        old_pwd = self.inp_old.text().strip()
        new_pwd = self.inp_new.text().strip()
        conf_pwd = self.inp_conf.text().strip()

        if not old_pwd:
            QMessageBox.warning(self, "بيانات ناقصة", "يرجى إدخال كلمة السر الحالية.")
            self.inp_old.setFocus()
            return

        if not new_pwd:
            QMessageBox.warning(self, "بيانات ناقصة", "يرجى إدخال كلمة السر الجديدة.")
            self.inp_new.setFocus()
            return

        if len(new_pwd) < 4:
            QMessageBox.warning(self, "كلمة سر قصيرة", "كلمة السر الجديدة يجب أن لا تقل عن 4 خانات.")
            self.inp_new.setFocus()
            return

        if new_pwd != conf_pwd:
            QMessageBox.warning(self, "عدم تطابق", "كلمة السر الجديدة وتأكيدها غير متطابقين.")
            self.inp_conf.setFocus()
            return

        ok, msg = self.auth_service.change_password(old_pwd, new_pwd)
        if ok:
            QMessageBox.information(self, "تم التعديل", msg)
            self.accept()
        else:
            QMessageBox.critical(self, "خطأ", msg)
            self.inp_old.selectAll()
            self.inp_old.setFocus()


class RemoveAppPasswordDialog(QDialog):
    """
    Design 5: إلغاء كلمة السر
    """
    def __init__(self, auth_service: AppAuthService, parent=None):
        super().__init__(parent)
        self.auth_service = auth_service

        self.setWindowTitle("حذف كلمة سر البرنامج")
        self.setWindowIcon(get_app_icon(32))
        self.setLayoutDirection(Qt.RightToLeft)
        _apply_responsive_dialog_size(self, 420)
        self.setStyleSheet("background-color: #f8fafc;")

        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(14)

        # Warning callout
        warn_box = QFrame()
        warn_box.setStyleSheet("background-color: #fef3c7; border: 1px solid #fde68a; border-radius: 6px; padding: 10px;")
        w_lay = QHBoxLayout(warn_box)
        w_lay.setContentsMargins(4, 4, 4, 4)
        lbl_warn = QLabel("⚠️  سيتم حذف كلمة سر البرنامج وتعطيلها.\nبعد ذلك، سيتم فتح البرنامج مباشرة بدون طلب كلمة سر.")
        lbl_warn.setStyleSheet("color: #92400e; font-weight: bold; font-size: 8.5pt;")
        lbl_warn.setWordWrap(True)
        w_lay.addWidget(lbl_warn)
        layout.addWidget(warn_box)

        lbl_curr = QLabel("كلمة السر الحالية:")
        lbl_curr.setStyleSheet("font-weight: bold; color: #1e293b; font-size: 9pt;")
        layout.addWidget(lbl_curr)
        self.inp_curr = PasswordField(placeholder="أدخل كلمة السر الحالية لتأكيد الإلغاء...")
        layout.addWidget(self.inp_curr)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.btn_delete = QPushButton("🗑  حذف كلمة السر")
        self.btn_delete.setCursor(Qt.PointingHandCursor)
        self.btn_delete.setFixedHeight(36)
        self.btn_delete.setStyleSheet("""
            QPushButton { background-color: #DC2626; color: #ffffff; font-weight: bold; border-radius: 6px; border: none; padding: 0 16px; }
            QPushButton:hover { background-color: #B91C1C; }
        """)
        self.btn_delete.clicked.connect(self._on_delete)
        btn_row.addWidget(self.btn_delete, 1)

        self.btn_cancel = QPushButton("✕  إلغاء")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setFixedHeight(36)
        self.btn_cancel.setStyleSheet("""
            QPushButton { background-color: #e2e8f0; color: #475569; font-weight: bold; border-radius: 6px; border: none; padding: 0 16px; }
            QPushButton:hover { background-color: #cbd5e1; }
        """)
        self.btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(self.btn_cancel, 0)

        layout.addLayout(btn_row)

    def _on_delete(self):
        pwd = self.inp_curr.text().strip()
        if not pwd:
            QMessageBox.warning(self, "بيانات ناقصة", "يرجى إدخال كلمة السر الحالية لتأكيد الحذف.")
            self.inp_curr.setFocus()
            return

        ans = QMessageBox.question(
            self,
            "تأكيد حذف كلمة السر",
            "هل أنت متأكد من رغبتك في حذف كلمة سر البرنامج وتعطيل الحماية عند بدء التشغيل؟",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if ans != QMessageBox.Yes:
            return

        ok, msg = self.auth_service.remove_password(pwd)
        if ok:
            QMessageBox.information(self, "تم الحذف", "تم حذف كلمة سر البرنامج بنجاح. سيتم فتح البرنامج مباشرة بدون كلمة سر.")
            self.accept()
        else:
            QMessageBox.critical(self, "خطأ", msg)
            self.inp_curr.selectAll()
            self.inp_curr.setFocus()

