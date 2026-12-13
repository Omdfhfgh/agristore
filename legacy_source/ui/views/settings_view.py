"""
Application Settings, Master Data (Categories/Brands/Units),
Safe SQLite Backup & Restore, and License Info View.
"""
from __future__ import annotations
from datetime import datetime
from PySide2.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox, QFormLayout,
    QLineEdit, QSpinBox, QPushButton, QLabel, QFileDialog,
    QMessageBox, QComboBox, QFrame, QDialog
)
from PySide2.QtCore import Qt, Signal
from database.db_manager import DatabaseManager
from database.repositories.product_repo import ProductRepository
from services.reset_service import ResetService
from services.app_auth_service import AppAuthService
from ui.dialogs.app_password_dialogs import SetAppPasswordDialog, ChangeAppPasswordDialog, RemoveAppPasswordDialog


class ResetPasswordDialog(QDialog):
    def __init__(self, parent=None, title="كلمة سر تصفير البرنامج", prompt="يرجى إدخال كلمة سر تصفير البرنامج:"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setLayoutDirection(Qt.RightToLeft)
        self.setFixedWidth(400)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        lbl_msg = QLabel(prompt)
        lbl_msg.setWordWrap(True)
        lbl_msg.setStyleSheet("font-weight: bold; color: #1E293B; font-size: 9pt;")
        layout.addWidget(lbl_msg)

        self.inp_pwd = QLineEdit()
        self.inp_pwd.setEchoMode(QLineEdit.Password)
        self.inp_pwd.setFixedHeight(34)
        self.inp_pwd.setPlaceholderText("أدخل كلمة السر هنا...")
        self.inp_pwd.setStyleSheet("border: 1px solid #CBD5E1; border-radius: 6px; padding: 0 10px; font-size: 10pt;")
        layout.addWidget(self.inp_pwd)

        btn_box = QHBoxLayout()
        btn_box.setSpacing(10)
        self.btn_confirm = QPushButton("تأكيد المتابعة")
        self.btn_confirm.setCursor(Qt.PointingHandCursor)
        self.btn_confirm.setFixedHeight(34)
        self.btn_confirm.setStyleSheet("background-color: #DC2626; color: #FFFFFF; font-weight: bold; border-radius: 6px; border: none; padding: 0 16px;")
        self.btn_confirm.clicked.connect(self.accept)

        self.btn_cancel = QPushButton("إلغاء")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setFixedHeight(34)
        self.btn_cancel.setStyleSheet("background-color: #E2E8F0; color: #475569; font-weight: bold; border-radius: 6px; border: none; padding: 0 16px;")
        self.btn_cancel.clicked.connect(self.reject)

        btn_box.addWidget(self.btn_confirm)
        btn_box.addWidget(self.btn_cancel)
        layout.addLayout(btn_box)

    def get_password(self) -> str:
        return self.inp_pwd.text().strip()


class SettingsView(QWidget):
    settings_updated = Signal()

    def __init__(self, license_info: dict = None, parent=None):
        super().__init__(parent)
        self.db = DatabaseManager.get_instance()
        self.prod_repo = ProductRepository()
        self.reset_service = ResetService(db=self.db)
        self.app_auth_service = AppAuthService(db=self.db)
        self.license_info = license_info or {}

        self.setLayoutDirection(Qt.RightToLeft)
        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(12)

        top_row = QHBoxLayout()
        top_row.setSpacing(12)

        # 1. Shop & Invoice Settings Group
        grp_shop = QGroupBox("⚙️ إعدادات المتجر")
        form_shop = QFormLayout(grp_shop)
        form_shop.setSpacing(8)

        self.inp_shop_name = QLineEdit()
        self.inp_phone = QLineEdit()
        self.inp_address = QLineEdit()
        self.inp_tax = QLineEdit()
        self.inp_currency = QLineEdit()

        self.spn_low_stock = QSpinBox()
        self.spn_low_stock.setRange(1, 5000)


        self.inp_footer = QLineEdit()

        btn_save_settings = QPushButton("💾 حفظ إعدادات المتجر")
        btn_save_settings.setCursor(Qt.PointingHandCursor)
        btn_save_settings.setFixedHeight(46)
        btn_save_settings.setStyleSheet("background-color: #20B96B; color: #ffffff; font-weight: bold; border-radius: 4px; border: none; padding: 0 14px;")
        btn_save_settings.clicked.connect(self.save_settings)

        form_shop.addRow("اسم المتجر / المؤسسة:", self.inp_shop_name)
        form_shop.addRow("رقم الهاتف:", self.inp_phone)
        form_shop.addRow("العنوان:", self.inp_address)
        form_shop.addRow("تذييل فاتورة المبيعات:", self.inp_footer)
        form_shop.addRow("", btn_save_settings)

        top_row.addWidget(grp_shop, 1)

        # Right Column: Backup/Restore + License Info
        right_col = QVBoxLayout()
        right_col.setSpacing(10)

        # 2. Safe Backup & Restore Group
        grp_backup = QGroupBox("☁️ النسخ الاحتياطي الآمن واستعادة قاعدة البيانات")
        b_lay = QVBoxLayout(grp_backup)
        b_lay.setSpacing(6)
        lbl_b_note = QLabel("يتم النسخ الاحتياطي باستخدام تقنية SQLite Online Backup الآمنة دون إيقاف العمل، ويتم فحص سلامة أي نسخة قبل استعادتها.")
        lbl_b_note.setWordWrap(True)
        lbl_b_note.setStyleSheet("color: #475569; font-size: 9pt;")
        b_lay.addWidget(lbl_b_note)

        b_btns = QHBoxLayout()
        btn_backup = QPushButton("📥 إنشاء نسخة احتياطية الآن")
        btn_backup.setCursor(Qt.PointingHandCursor)
        btn_backup.setFixedHeight(46)
        btn_backup.setStyleSheet("background-color: #1565c0; color: #ffffff; font-weight: bold; border-radius: 4px; border: none; padding: 0 12px;")
        btn_backup.clicked.connect(self.create_backup)

        btn_restore = QPushButton("📤 استعادة نسخة احتياطية")
        btn_restore.setCursor(Qt.PointingHandCursor)
        btn_restore.setFixedHeight(46)
        btn_restore.setStyleSheet("background-color: #d97706; color: #ffffff; font-weight: bold; border-radius: 4px; border: none; padding: 0 12px;")
        btn_restore.clicked.connect(self.restore_backup)

        b_btns.addWidget(btn_backup)
        b_btns.addWidget(btn_restore)
        b_lay.addLayout(b_btns)
        right_col.addWidget(grp_backup)

        # 4. License Info Group (Requirement 6: Compact card titled "معلومات الترخيص" with green activation panel only)
        grp_lic = QGroupBox("معلومات الترخيص")
        grp_lic.setStyleSheet(
            "QGroupBox { font-weight: bold; color: #0f172a; border: 1px solid #D9E3EF; border-radius: 6px; margin-top: 6px; padding-top: 10px; background-color: #ffffff; }"
            "QGroupBox::title { subcontrol-origin: margin; right: 10px; padding: 0 4px; }"
        )
        l_lay = QVBoxLayout(grp_lic)
        l_lay.setContentsMargins(10, 8, 10, 8)
        l_lay.setSpacing(6)

        # Green activation-status panel
        status_panel = QFrame()
        status_panel.setStyleSheet(
            "QFrame { background-color: #EBF8F2; border: 1px solid #20B96B; border-radius: 6px; padding: 6px 12px; }"
        )
        status_lay = QHBoxLayout(status_panel)
        status_lay.setContentsMargins(8, 6, 8, 6)
        status_lay.setSpacing(8)

        lbl_check = QLabel("✔")
        lbl_check.setStyleSheet("color: #20B96B; font-size: 13pt; font-weight: bold; border: none;")
        lbl_status = QLabel("النسخة مفعلة وترخيص البرنامج سارٍ مدى الحياة")
        lbl_status.setStyleSheet("color: #065f46; font-size: 9.5pt; font-weight: bold; border: none;")

        status_lay.addWidget(lbl_check)
        status_lay.addWidget(lbl_status, 1)
        l_lay.addWidget(status_panel)

        # Retain references for backwards-compatible programmatic calls without visible rendering
        self.lbl_lic_shop = QLabel(self.license_info.get("shop_name", "المتجر الرئيسي"))
        self.lbl_lic_type = QLabel("ترخيص دائم مدى الحياة")
        self.lbl_lic_hwid = QLabel(self.license_info.get("device_fingerprint") or "مرتبط بهذا الجهاز")
        self.lbl_lic_id = QLabel(self.license_info.get("license_id", "LIC-ACTIVE"))

        right_col.addWidget(grp_lic)

        top_row.addLayout(right_col, 2)
        main_layout.addLayout(top_row)

        # Row 2: Business Data Reset and Reset Password Management
        reset_row = QHBoxLayout()
        reset_row.setSpacing(10)

        # 5. Business Data Reset Group (⚠️ تصفير بيانات البرنامج)
        grp_reset = QGroupBox("⚠️ تصفير بيانات البرنامج")
        grp_reset.setStyleSheet(
            "QGroupBox { font-weight: bold; color: #991B1B; border: 1px solid #FECACA; border-radius: 6px; margin-top: 6px; padding-top: 10px; background-color: #FEF2F2; }"
            "QGroupBox::title { subcontrol-origin: margin; right: 10px; padding: 0 4px; }"
        )
        reset_lay = QVBoxLayout(grp_reset)
        reset_lay.setContentsMargins(12, 10, 12, 10)
        reset_lay.setSpacing(8)

        lbl_reset_desc = QLabel(
            "يُستخدم تصفير البيانات لحذف سجلات المبيعات والمشتريات وحركات المخزن وحسابات العملاء والموردين "
            "لبدء دورة نشاط تجاري جديدة مع الحفاظ التام والمطلق على الترخيص وسريان التفعيل وهيكل النظام."
        )
        lbl_reset_desc.setWordWrap(True)
        lbl_reset_desc.setStyleSheet("color: #7F1D1D; font-size: 8.5pt;")
        reset_lay.addWidget(lbl_reset_desc)

        lbl_backup_guarantee = QLabel(
            "🔒 حماية تلقائية: يقوم النظام بإنشاء نسخة احتياطية مفحوصة تلقائياً في مجلد backups قبل مسح أي بيانات."
        )
        lbl_backup_guarantee.setWordWrap(True)
        lbl_backup_guarantee.setStyleSheet("color: #065F46; font-size: 9pt; font-weight: bold;")
        reset_lay.addWidget(lbl_backup_guarantee)

        self.btn_reset_data = QPushButton("⚠️ تصفير بيانات البرنامج")
        self.btn_reset_data.setCursor(Qt.PointingHandCursor)
        self.btn_reset_data.setFixedHeight(46)
        self.btn_reset_data.setStyleSheet(
            "QPushButton { background-color: #DC2626; color: #FFFFFF; font-weight: bold; font-size: 9pt; border-radius: 4px; border: none; padding: 0 16px; }"
            "QPushButton:hover { background-color: #B91C1C; }"
        )
        self.btn_reset_data.clicked.connect(self.on_reset_business_data)
        reset_lay.addWidget(self.btn_reset_data)

        reset_row.addWidget(grp_reset, 1)

        # Startup App Password Group (Design 2: 🔐 كلمة سر البرنامج)
        grp_app_pw = QGroupBox("🔐 كلمة سر البرنامج")
        grp_app_pw.setStyleSheet(
            "QGroupBox { font-weight: bold; color: #1E293B; border: 1px solid #D9E3EF; border-radius: 6px; margin-top: 6px; padding-top: 10px; background-color: #FFFFFF; }"
            "QGroupBox::title { subcontrol-origin: margin; right: 10px; padding: 0 4px; }"
        )
        app_pw_lay = QVBoxLayout(grp_app_pw)
        app_pw_lay.setContentsMargins(12, 10, 12, 10)
        app_pw_lay.setSpacing(8)

        lbl_app_pw_desc = QLabel("تعيين كلمة سر تشغيل اختيارية للبرنامج؛ حيث يُطالب بها المستخدم فور فتح البرنامج للمتابعة.")
        lbl_app_pw_desc.setWordWrap(True)
        lbl_app_pw_desc.setStyleSheet("color: #475569; font-size: 8.5pt;")
        app_pw_lay.addWidget(lbl_app_pw_desc)

        # Status panel
        self.pnl_app_pw_status = QFrame()
        pnl_lay = QHBoxLayout(self.pnl_app_pw_status)
        pnl_lay.setContentsMargins(8, 6, 8, 6)
        pnl_lay.setSpacing(8)

        self.lbl_app_pw_icon = QLabel("ℹ️")
        self.lbl_app_pw_icon.setStyleSheet("font-size: 13pt; border: none;")
        self.lbl_app_pw_text = QLabel("")
        self.lbl_app_pw_text.setStyleSheet("font-weight: bold; font-size: 9pt; border: none;")
        pnl_lay.addWidget(self.lbl_app_pw_icon)
        pnl_lay.addWidget(self.lbl_app_pw_text, 1)
        app_pw_lay.addWidget(self.pnl_app_pw_status)

        # Action Buttons
        self.app_pw_btn_layout = QHBoxLayout()
        self.app_pw_btn_layout.setSpacing(8)

        self.btn_set_app_pw = QPushButton("➕ كلمة سر جديدة")
        self.btn_set_app_pw.setCursor(Qt.PointingHandCursor)
        self.btn_set_app_pw.setFixedHeight(46)
        self.btn_set_app_pw.setStyleSheet(
            "QPushButton { background-color: #1685E5; color: #FFFFFF; font-weight: bold; font-size: 9pt; border-radius: 4px; border: none; padding: 0 16px; }"
            "QPushButton:hover { background-color: #1272C4; }"
        )
        self.btn_set_app_pw.clicked.connect(self.on_set_app_password)
        self.app_pw_btn_layout.addWidget(self.btn_set_app_pw)

        self.btn_change_app_pw = QPushButton("✏️ تغيير كلمة السر")
        self.btn_change_app_pw.setCursor(Qt.PointingHandCursor)
        self.btn_change_app_pw.setFixedHeight(46)
        self.btn_change_app_pw.setStyleSheet(
            "QPushButton { background-color: #0284C7; color: #FFFFFF; font-weight: bold; font-size: 9pt; border-radius: 4px; border: none; padding: 0 14px; }"
            "QPushButton:hover { background-color: #0369A1; }"
        )
        self.btn_change_app_pw.clicked.connect(self.on_change_app_password)
        self.app_pw_btn_layout.addWidget(self.btn_change_app_pw)

        self.btn_remove_app_pw = QPushButton("🗑 حذف كلمة السر")
        self.btn_remove_app_pw.setCursor(Qt.PointingHandCursor)
        self.btn_remove_app_pw.setFixedHeight(46)
        self.btn_remove_app_pw.setStyleSheet(
            "QPushButton { background-color: #DC2626; color: #FFFFFF; font-weight: bold; font-size: 9pt; border-radius: 4px; border: none; padding: 0 14px; }"
            "QPushButton:hover { background-color: #B91C1C; }"
        )
        self.btn_remove_app_pw.clicked.connect(self.on_remove_app_password)
        self.app_pw_btn_layout.addWidget(self.btn_remove_app_pw)

        app_pw_lay.addLayout(self.app_pw_btn_layout)
        reset_row.addWidget(grp_app_pw, 1)




        # 6. Change Reset Password Group (🔐 تغيير كلمة سر تصفير البرنامج)
        grp_pw = QGroupBox("🔐 تغيير كلمة سر تصفير البرنامج")
        grp_pw.setStyleSheet(
            "QGroupBox { font-weight: bold; color: #1E293B; border: 1px solid #D9E3EF; border-radius: 6px; margin-top: 6px; padding-top: 10px; background-color: #FFFFFF; }"
            "QGroupBox::title { subcontrol-origin: margin; right: 10px; padding: 0 4px; }"
        )
        pw_lay = QVBoxLayout(grp_pw)
        pw_lay.setContentsMargins(12, 8, 12, 8)
        pw_lay.setSpacing(6)

        self.lbl_pw_status = QLabel("حالة كلمة السر: مفعّلة ومحمية")
        self.lbl_pw_status.setStyleSheet("color: #0284C7; font-weight: bold; font-size: 9pt;")
        pw_lay.addWidget(self.lbl_pw_status)

        form_pw = QFormLayout()
        form_pw.setSpacing(6)

        self.inp_old_reset_pass = QLineEdit()
        self.inp_old_reset_pass.setEchoMode(QLineEdit.Password)
        self.inp_old_reset_pass.setFixedHeight(36)

        self.inp_new_reset_pass = QLineEdit()
        self.inp_new_reset_pass.setEchoMode(QLineEdit.Password)
        self.inp_new_reset_pass.setFixedHeight(36)

        self.inp_confirm_reset_pass = QLineEdit()
        self.inp_confirm_reset_pass.setEchoMode(QLineEdit.Password)
        self.inp_confirm_reset_pass.setFixedHeight(36)

        form_pw.addRow("كلمة السر القديمة:", self.inp_old_reset_pass)
        form_pw.addRow("كلمة السر الجديدة:", self.inp_new_reset_pass)
        form_pw.addRow("تأكيد كلمة السر الجديدة:", self.inp_confirm_reset_pass)
        pw_lay.addLayout(form_pw)

        self.btn_save_reset_pass = QPushButton("💾 حفظ كلمة سر التصفير")
        self.btn_save_reset_pass.setCursor(Qt.PointingHandCursor)
        self.btn_save_reset_pass.setFixedHeight(42)
        self.btn_save_reset_pass.setStyleSheet(
            "QPushButton { background-color: #0284C7; color: #FFFFFF; font-weight: bold; border-radius: 4px; border: none; padding: 0 14px; }"
            "QPushButton:hover { background-color: #0369A1; }"
        )
        self.btn_save_reset_pass.clicked.connect(self.on_save_reset_password)
        pw_lay.addWidget(self.btn_save_reset_pass)

        reset_row.addWidget(grp_pw, 1)

        main_layout.addLayout(reset_row)
        main_layout.addStretch(1)

    def refresh_data(self):
        default_shop = self.license_info.get("shop_name") or "المتجر الرئيسي"
        saved_shop = (self.db.get_setting("shop_name", "") or "").strip()
        effective_shop = saved_shop if saved_shop else default_shop

        self.inp_shop_name.setText(effective_shop)
        self.lbl_lic_shop.setText(effective_shop)
        self.inp_phone.setText(self.db.get_setting("phone", ""))
        self.inp_address.setText(self.db.get_setting("address", ""))
        self.inp_tax.setText(self.db.get_setting("tax_number", ""))
        self.inp_currency.setText(self.db.get_setting("currency", "جنيه"))
        try:
            self.spn_low_stock.setValue(int(self.db.get_setting("low_stock_default", "20")))
        except ValueError:
            self.spn_low_stock.setValue(20)

        self.refresh_app_password_ui()
        self.inp_footer.setText(self.db.get_setting("invoice_footer", ""))

        if hasattr(self, "reset_service") and hasattr(self, "lbl_pw_status"):
            is_conf = self.reset_service.is_configured()
            if is_conf:
                self.lbl_pw_status.setText("حالة كلمة السر: ✔ مفعّلة ومحمية بتشفير آمن")
                self.lbl_pw_status.setStyleSheet("color: #065F46; font-weight: bold; font-size: 9pt;")
                self.inp_old_reset_pass.setEnabled(True)
                self.inp_old_reset_pass.setPlaceholderText("أدخل كلمة السر الحالية...")
            else:
                self.lbl_pw_status.setText("حالة كلمة السر: ⚠️ غير معينة (يرجى تعيين كلمة سر لحماية التصفير)")
                self.lbl_pw_status.setStyleSheet("color: #B45309; font-weight: bold; font-size: 9pt;")
                self.inp_old_reset_pass.setEnabled(False)
                self.inp_old_reset_pass.setPlaceholderText("أول تعيين - لا يلزم كلمة سر قديمة")

    def save_settings(self):
        default_shop = self.license_info.get("shop_name") or "المتجر الرئيسي"
        shop_name = self.inp_shop_name.text().strip() or default_shop
        self.inp_shop_name.setText(shop_name)
        self.lbl_lic_shop.setText(shop_name)

        self.db.set_setting("shop_name", shop_name)
        self.db.set_setting("phone", self.inp_phone.text().strip())
        self.db.set_setting("address", self.inp_address.text().strip())
        self.db.set_setting("tax_number", self.inp_tax.text().strip())
        self.db.set_setting("currency", self.inp_currency.text().strip() or "جنيه")
        self.db.set_setting("low_stock_default", str(self.spn_low_stock.value()))
        self.db.set_setting("invoice_footer", self.inp_footer.text().strip())
        self.settings_updated.emit()
        QMessageBox.information(self, "تم الحفظ", "تم حفظ إعدادات المتجر وتحديث اسم المؤسسة بنجاح!")

    def create_backup(self):
        default_name = f"AlMakhzan_Backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        filepath, _ = QFileDialog.getSaveFileName(
            self, "حفظ النسخة الاحتياطية لقاعدة البيانات", default_name, "SQLite Database (*.db *.bak)"
        )
        if not filepath:
            return
        ok, msg = self.db.backup_database(filepath)
        if ok:
            QMessageBox.information(self, "نجاح النسخ الاحتياطي", msg)
        else:
            QMessageBox.critical(self, "خطأ في النسخ الاحتياطي", msg)

    def restore_backup(self):
        filepath, _ = QFileDialog.getOpenFileName(
            self, "اختيار ملف النسخة الاحتياطية للاستعادة", "", "SQLite Database (*.db *.bak)"
        )
        if not filepath:
            return
        ans = QMessageBox.warning(
            self, "تأكيد استعادة البيانات",
            "هل أنت متأكد من استبدال البيانات الحالية بالنسخة الاحتياطية المختارة؟\n(سيتم حفظ نسخة أمان تلقائية من البيانات الحالية قبل الاستبدال).",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if ans == QMessageBox.Yes:
            ok, msg = self.db.restore_database(filepath)
            if ok:
                self.refresh_data()
                self.settings_updated.emit()
                QMessageBox.information(self, "تمت الاستعادة", msg)
            else:
                QMessageBox.critical(self, "فشل الاستعادة", msg)

    def on_save_reset_password(self):
        old_pwd = self.inp_old_reset_pass.text().strip()
        new_pwd = self.inp_new_reset_pass.text().strip()
        conf_pwd = self.inp_confirm_reset_pass.text().strip()

        if not new_pwd:
            QMessageBox.warning(self, "تنبيه", "يرجى إدخال كلمة السر الجديدة.")
            return

        if len(new_pwd) < 4:
            QMessageBox.warning(self, "كلمة سر ضعيفة", "كلمة السر يجب أن لا تقل عن 4 خانات.")
            return

        if new_pwd != conf_pwd:
            QMessageBox.warning(self, "عدم تطابق", "كلمة السر الجديدة وتأكيد كلمة السر غير متطابقين.")
            return

        if self.reset_service.is_configured():
            if not old_pwd:
                QMessageBox.warning(self, "مطلوب", "يرجى إدخال كلمة السر القديمة لتأكيد الهوية.")
                return
            ok, msg = self.reset_service.change_password(old_pwd, new_pwd)
        else:
            ok, msg = self.reset_service.set_password(new_pwd)

        if ok:
            QMessageBox.information(self, "نجاح", msg)
            self.inp_old_reset_pass.clear()
            self.inp_new_reset_pass.clear()
            self.inp_confirm_reset_pass.clear()
            self.refresh_data()
        else:
            QMessageBox.critical(self, "خطأ", msg)

    def on_reset_business_data(self):
        if not self.reset_service.is_configured():
            QMessageBox.warning(
                self,
                "كلمة السر غير مضبوطة",
                "لم يتم تعيين كلمة سر تصفير البرنامج بعد.\n"
                "يرجى تعيين كلمة سر التصفير أولاً من قسم «تغيير كلمة سر تصفير البرنامج» المجاور لحماية النظام."
            )
            return

        msg = (
            "⚠️ تنبيه بالغ الأهمية قبل المتابعة:\n\n"
            "تصفير بيانات البرنامج سيقوم بمسح كافة السجلات التشغيلية والتجارية التالية نهائياً:\n"
            "• كافة المنتجات والكميات المخزنية وتواريخ الصلاحية والوحدات.\n"
            "• كافة فواتير المبيعات وفواتير المشتريات وحركات المرتجع.\n"
            "• كافة حسابات العملاء والموردين وسندات القبض والصرف.\n"
            "• كافة حركات المخزون والمصروفات المسجلة.\n\n"
            "البيانات المحمية والمحفوظة تماماً:\n"
            "✔ ترخيص البرنامج الدائم وسريان التفعيل على هذا الجهاز.\n"
            "✔ هيكل قاعدة البيانات والجداول والتهيئة الأمنية.\n"
            "✔ سيتم إنشاء نسخة احتياطية مفحوصة تلقائياً في مجلد backups قبل البدء.\n\n"
            "هل ترغب في المتابعة وإدخال كلمة سر التصفير؟"
        )
        ans = QMessageBox.question(
            self,
            "تأكيد تصفير بيانات البرنامج",
            msg,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if ans != QMessageBox.Yes:
            return

        dlg = ResetPasswordDialog(
            self,
            title="التحقق من هوية المسؤول",
            prompt="يرجى إدخال كلمة سر تصفير البرنامج المخصصة للمتابعة:"
        )
        if dlg.exec_() != QDialog.Accepted:
            return

        pwd = dlg.get_password()
        if not pwd:
            QMessageBox.warning(self, "تنبيه", "لم يتم إدخال كلمة السر. تم إلغاء العملية.")
            return

        if not self.reset_service.verify_password(pwd):
            QMessageBox.critical(self, "خطأ في التحقق", "كلمة سر تصفير البرنامج غير صحيحة.\nتم رفض تنفيذ العملية لدواعي الأمان.")
            return

        final_ans = QMessageBox.warning(
            self,
            "تحذير نهائي وحاسم",
            "هل أنت متأكد تماماً من رغبتك في مسح كافة البيانات التشغيلية؟\n\n"
            "هذا الإجراء حاسم ولا يمكن الرجوع عنه إلا باستعادة النسخة الاحتياطية التي ستنشأ تلقائياً.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if final_ans != QMessageBox.Yes:
            return

        ok, res_msg = self.reset_service.execute_business_reset(pwd, clear_shop_profile=False)
        if ok:
            QMessageBox.information(self, "تم التصفير بنجاح", res_msg)
            self.refresh_data()
            self.settings_updated.emit()
        else:
            QMessageBox.critical(self, "فشل التصفير", res_msg)

    def refresh_app_password_ui(self):
        if not hasattr(self, "app_auth_service"):
            return
        is_conf = self.app_auth_service.is_configured()
        if is_conf:
            self.pnl_app_pw_status.setStyleSheet("background-color: #EBF8F2; border: 1px solid #20B96B; border-radius: 6px;")
            self.lbl_app_pw_icon.setText("✔")
            self.lbl_app_pw_icon.setStyleSheet("color: #20B96B; font-size: 13pt; font-weight: bold; border: none;")
            self.lbl_app_pw_text.setText("حالة كلمة السر: مفعلة ومحمية (يلزم إدخالها عند تشغيل البرنامج)")
            self.lbl_app_pw_text.setStyleSheet("color: #065F46; font-weight: bold; font-size: 9pt; border: none;")
        else:
            self.pnl_app_pw_status.setStyleSheet("background-color: #FFFBEB; border: 1px solid #F59E0B; border-radius: 6px;")
            self.lbl_app_pw_icon.setText("⚠️")
            self.lbl_app_pw_icon.setStyleSheet("color: #D97706; font-size: 13pt; font-weight: bold; border: none;")
            self.lbl_app_pw_text.setText("حالة كلمة السر: غير مفعلة (البرنامج يفتح بدون كلمة سر حالياً)")
            self.lbl_app_pw_text.setStyleSheet("color: #92400E; font-weight: bold; font-size: 9pt; border: none;")

        self.btn_set_app_pw.setVisible(True)
        self.btn_change_app_pw.setVisible(True)
        self.btn_remove_app_pw.setVisible(True)

    def on_set_app_password(self):
        try:
            parent_win = self.window() or self
            if self.app_auth_service.is_configured():
                dlg = ChangeAppPasswordDialog(self.app_auth_service, parent=parent_win)
                if dlg.exec_() == QDialog.Accepted:
                    self.refresh_app_password_ui()
            else:
                dlg = SetAppPasswordDialog(self.app_auth_service, parent=parent_win)
                if dlg.exec_() == QDialog.Accepted:
                    self.refresh_app_password_ui()
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذر فتح نافذة كلمة السر: {e}")

    def on_change_app_password(self):
        try:
            parent_win = self.window() or self
            if not self.app_auth_service.is_configured():
                dlg = SetAppPasswordDialog(self.app_auth_service, parent=parent_win)
                if dlg.exec_() == QDialog.Accepted:
                    self.refresh_app_password_ui()
            else:
                dlg = ChangeAppPasswordDialog(self.app_auth_service, parent=parent_win)
                if dlg.exec_() == QDialog.Accepted:
                    self.refresh_app_password_ui()
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذر فتح نافذة تغيير كلمة السر: {e}")

    def on_remove_app_password(self):
        try:
            if not self.app_auth_service.is_configured():
                QMessageBox.information(self, "تنبيه", "لا توجد كلمة سر معينة حالياً لحذفها.")
                return
            parent_win = self.window() or self
            dlg = RemoveAppPasswordDialog(self.app_auth_service, parent=parent_win)
            if dlg.exec_() == QDialog.Accepted:
                self.refresh_app_password_ui()
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذر فتح نافذة حذف كلمة السر: {e}")
