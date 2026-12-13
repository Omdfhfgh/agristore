"""
Application Settings, Master Data (Categories/Brands/Units),
Safe SQLite Backup & Restore, and License Info View.
"""
from datetime import datetime
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox, QFormLayout,
    QLineEdit, QSpinBox, QPushButton, QLabel, QFileDialog,
    QMessageBox, QComboBox, QFrame, QDialog, QScrollArea
)
from PySide6.QtCore import Qt, Signal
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

    # ------------------------------------------------------------------ #
    # Layout helpers
    # ------------------------------------------------------------------ #
    def _card(self, title: str) -> tuple:
        """One clean white card with a title row; returns (card, body_layout)."""
        card = QFrame(self.scroll_content)
        card.setObjectName("settingsCard")
        card.setStyleSheet(
            "QFrame#settingsCard {"
            " background-color: #FFFFFF;"
            " border: 1px solid #D9E3EF;"
            " border-radius: 8px;"
            "}"
        )
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(14, 10, 14, 12)
        card_layout.setSpacing(8)

        lbl_title = QLabel(title)
        lbl_title.setStyleSheet(
            "background: transparent; border: none; color: #0f172a;"
            " font-weight: bold; font-size: 10pt;"
        )
        card_layout.addWidget(lbl_title)

        separator = QFrame(card)
        separator.setFixedHeight(1)
        separator.setStyleSheet("background-color: #E2E8F0; border: none;")
        card_layout.addWidget(separator)

        body = QVBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(8)
        card_layout.addLayout(body)
        return card, body

    def _action_button(self, text: str, color: str, hover: str, handler=None, height: int = 32) -> QPushButton:
        button = QPushButton(text)
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedHeight(height)
        button.setStyleSheet(
            f"QPushButton {{ background-color: {color}; color: #FFFFFF; font-weight: bold;"
            f" font-size: 9pt; border-radius: 4px; border: none; padding: 0 14px; }}"
            f"QPushButton:hover {{ background-color: {hover}; }}"
        )
        if handler is not None:
            button.clicked.connect(handler)
        return button

    def _build_ui(self):
        # The whole page scrolls: at 1280x720 nothing is compressed, the page just scrolls.
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.scroll_area = QScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        self.scroll_content = QWidget()
        self.scroll_content.setStyleSheet("background-color: #F2F6FC;")
        content_layout = QVBoxLayout(self.scroll_content)
        content_layout.setContentsMargins(10, 10, 10, 10)
        content_layout.setSpacing(10)

        # 1. Shop settings
        card_shop, shop_body = self._card("⚙️ إعدادات المتجر")

        self.inp_shop_name = QLineEdit()
        self.inp_phone = QLineEdit()
        self.inp_address = QLineEdit()
        self.inp_tax = QLineEdit()
        self.inp_currency = QLineEdit()
        self.spn_low_stock = QSpinBox()
        self.spn_low_stock.setRange(1, 5000)
        self.spn_expiry_days = QSpinBox()
        self.spn_expiry_days.setRange(1, 365)
        self.spn_expiry_days.setSuffix(" يوم")
        self.spn_expiry_days.setToolTip(
            "عدد الأيام التي يعتبر خلالها الصنف قريباً من انتهاء الصلاحية. "
            "يستخدمه تنبيه لوحة التحكم وكشف نواقص المخزون وفلتر الصلاحية."
        )
        self.inp_footer = QLineEdit()

        form_shop = QFormLayout()
        form_shop.setSpacing(8)
        form_shop.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form_shop.addRow("اسم المتجر / المؤسسة:", self.inp_shop_name)
        form_shop.addRow("رقم الهاتف:", self.inp_phone)
        form_shop.addRow("العنوان:", self.inp_address)
        form_shop.addRow("تنبيه انتهاء الصلاحية قبل (أيام):", self.spn_expiry_days)
        form_shop.addRow("تذييل فاتورة المبيعات:", self.inp_footer)
        shop_body.addLayout(form_shop)

        btn_save_settings = self._action_button("💾 حفظ إعدادات المتجر", "#20B96B", "#1AA05C", self.save_settings)
        shop_row = QHBoxLayout()
        shop_row.addWidget(btn_save_settings)
        shop_row.addStretch(1)
        shop_body.addLayout(shop_row)
        content_layout.addWidget(card_shop)

        # 2. Backup & restore
        card_backup, backup_body = self._card("☁️ النسخ الاحتياطي الآمن واستعادة قاعدة البيانات")
        lbl_b_note = QLabel(
            "يتم النسخ الاحتياطي باستخدام تقنية SQLite Online Backup الآمنة دون إيقاف العمل، "
            "ويتم فحص سلامة أي نسخة قبل استعادتها."
        )
        lbl_b_note.setWordWrap(True)
        lbl_b_note.setStyleSheet("background: transparent; border: none; color: #475569; font-size: 8.5pt;")
        backup_body.addWidget(lbl_b_note)

        b_btns = QHBoxLayout()
        b_btns.setSpacing(8)
        btn_backup = self._action_button("📥 إنشاء نسخة احتياطية الآن", "#1565c0", "#0d47a1", self.create_backup)
        btn_restore = self._action_button("📤 استعادة نسخة احتياطية", "#d97706", "#b45309", self.restore_backup)
        b_btns.addWidget(btn_backup)
        b_btns.addWidget(btn_restore)
        b_btns.addStretch(1)
        backup_body.addLayout(b_btns)
        content_layout.addWidget(card_backup)

        # 3. License info
        card_license, license_body = self._card("معلومات الترخيص")
        status_panel = QFrame()
        status_panel.setStyleSheet(
            "QFrame { background-color: #EBF8F2; border: 1px solid #20B96B; border-radius: 6px; }"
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
        license_body.addWidget(status_panel)

        # Retained for programmatic access, not rendered
        self.lbl_lic_shop = QLabel(self.license_info.get("shop_name", "المتجر الرئيسي"))
        self.lbl_lic_type = QLabel("ترخيص دائم مدى الحياة")
        self.lbl_lic_hwid = QLabel(self.license_info.get("device_fingerprint") or "مرتبط بهذا الجهاز")
        self.lbl_lic_id = QLabel(self.license_info.get("license_id", "LIC-ACTIVE"))
        content_layout.addWidget(card_license)

        # 4. Thermal receipt printing
        card_receipt, receipt_body = self._card("🖨️ إعدادات طباعة الإيصال الحراري")
        lbl_r_note = QLabel(
            "يُطبع الإيصال بعرض الورق المختار (58 مم أو 80 مم) على أي طابعة مثبتة في ويندوز، "
            "ويظهر قبل الطباعة معاينة مطابقة تماماً لما سيخرج من الطابعة."
        )
        lbl_r_note.setWordWrap(True)
        lbl_r_note.setStyleSheet("background: transparent; border: none; color: #475569; font-size: 8.5pt;")
        receipt_body.addWidget(lbl_r_note)

        self.cmb_receipt_paper = QComboBox()
        self.cmb_receipt_paper.addItem("58 مم (إيصال صغير)", "58")
        self.cmb_receipt_paper.addItem("80 مم (الافتراضي)", "80")
        self.cmb_receipt_paper.setFixedHeight(28)

        self.cmb_receipt_printer = QComboBox()
        self.cmb_receipt_printer.setFixedHeight(28)

        self.inp_receipt_footer = QLineEdit()
        self.inp_receipt_footer.setPlaceholderText("مثال: شكراً لتعاملكم معنا")
        self.inp_receipt_footer.setFixedHeight(28)

        form_receipt = QFormLayout()
        form_receipt.setSpacing(6)
        form_receipt.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form_receipt.addRow("مقاس ورق الإيصال:", self.cmb_receipt_paper)
        form_receipt.addRow("طابعة الإيصال:", self.cmb_receipt_printer)
        form_receipt.addRow("تذييل الإيصال:", self.inp_receipt_footer)
        receipt_body.addLayout(form_receipt)

        r_btns = QHBoxLayout()
        r_btns.setSpacing(8)
        self.btn_save_receipt = self._action_button("💾 حفظ إعدادات الإيصال", "#20B96B", "#1AA05C", self.save_receipt_settings)
        self.btn_preview_receipt = self._action_button("👁️ معاينة إيصال تجريبي", "#1685E5", "#0D7AD8", self.preview_sample_receipt)
        r_btns.addWidget(self.btn_save_receipt)
        r_btns.addWidget(self.btn_preview_receipt)
        r_btns.addStretch(1)
        receipt_body.addLayout(r_btns)
        content_layout.addWidget(card_receipt)

        # 5. Startup app password
        card_app_pw, app_pw_body = self._card("🔐 كلمة سر البرنامج")
        lbl_app_pw_desc = QLabel(
            "تعيين كلمة سر تشغيل اختيارية للبرنامج؛ حيث يُطالب بها المستخدم فور فتح البرنامج للمتابعة."
        )
        lbl_app_pw_desc.setWordWrap(True)
        lbl_app_pw_desc.setStyleSheet("background: transparent; border: none; color: #475569; font-size: 8.5pt;")
        app_pw_body.addWidget(lbl_app_pw_desc)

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
        app_pw_body.addWidget(self.pnl_app_pw_status)

        self.app_pw_btn_layout = QHBoxLayout()
        self.app_pw_btn_layout.setSpacing(8)
        self.btn_set_app_pw = self._action_button("➕ كلمة سر جديدة", "#1685E5", "#1272C4", self.on_set_app_password, 34)
        self.btn_change_app_pw = self._action_button("✏️ تغيير كلمة السر", "#0284C7", "#0369A1", self.on_change_app_password, 34)
        self.btn_remove_app_pw = self._action_button("🗑 حذف كلمة السر", "#DC2626", "#B91C1C", self.on_remove_app_password, 34)
        self.app_pw_btn_layout.addWidget(self.btn_set_app_pw)
        self.app_pw_btn_layout.addWidget(self.btn_change_app_pw)
        self.app_pw_btn_layout.addWidget(self.btn_remove_app_pw)
        self.app_pw_btn_layout.addStretch(1)
        app_pw_body.addLayout(self.app_pw_btn_layout)
        content_layout.addWidget(card_app_pw)

        # 6. Reset password
        card_reset_pw, reset_pw_body = self._card("🔐 تغيير كلمة سر تصفير البرنامج")
        self.lbl_pw_status = QLabel("حالة كلمة السر: مفعّلة ومحمية")
        self.lbl_pw_status.setStyleSheet("background: transparent; border: none; color: #0284C7; font-weight: bold; font-size: 8.5pt;")
        reset_pw_body.addWidget(self.lbl_pw_status)

        self.inp_old_reset_pass = QLineEdit()
        self.inp_old_reset_pass.setEchoMode(QLineEdit.Password)
        self.inp_old_reset_pass.setFixedHeight(28)
        self.inp_new_reset_pass = QLineEdit()
        self.inp_new_reset_pass.setEchoMode(QLineEdit.Password)
        self.inp_new_reset_pass.setFixedHeight(28)
        self.inp_confirm_reset_pass = QLineEdit()
        self.inp_confirm_reset_pass.setEchoMode(QLineEdit.Password)
        self.inp_confirm_reset_pass.setFixedHeight(28)

        form_pw = QFormLayout()
        form_pw.setSpacing(6)
        form_pw.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form_pw.addRow("كلمة السر القديمة:", self.inp_old_reset_pass)
        form_pw.addRow("كلمة السر الجديدة:", self.inp_new_reset_pass)
        form_pw.addRow("تأكيد كلمة السر الجديدة:", self.inp_confirm_reset_pass)
        reset_pw_body.addLayout(form_pw)

        self.btn_save_reset_pass = self._action_button("💾 حفظ كلمة سر التصفير", "#0284C7", "#0369A1", self.on_save_reset_password, 30)
        pw_row = QHBoxLayout()
        pw_row.addWidget(self.btn_save_reset_pass)
        pw_row.addStretch(1)
        reset_pw_body.addLayout(pw_row)
        content_layout.addWidget(card_reset_pw)

        # 7. Reset business data
        card_reset, reset_body = self._card("⚠️ تصفير بيانات البرنامج")
        lbl_reset_desc = QLabel(
            "يُستخدم تصفير البيانات لحذف سجلات المبيعات والمشتريات وحركات المخزن وحسابات العملاء والموردين "
            "لبدء دورة نشاط تجاري جديدة مع الحفاظ التام والمطلق على الترخيص وسريان التفعيل وهيكل النظام."
        )
        lbl_reset_desc.setWordWrap(True)
        lbl_reset_desc.setStyleSheet("background: transparent; border: none; color: #7F1D1D; font-size: 8.5pt;")
        reset_body.addWidget(lbl_reset_desc)

        lbl_backup_guarantee = QLabel(
            "🔒 حماية تلقائية: يقوم النظام بإنشاء نسخة احتياطية مفحوصة تلقائياً في مجلد backups قبل مسح أي بيانات."
        )
        lbl_backup_guarantee.setWordWrap(True)
        lbl_backup_guarantee.setStyleSheet("background: transparent; border: none; color: #065F46; font-size: 8pt; font-weight: bold;")
        reset_body.addWidget(lbl_backup_guarantee)

        self.btn_reset_data = self._action_button("⚠️ تصفير بيانات البرنامج", "#DC2626", "#B91C1C", self.on_reset_business_data, 34)
        reset_row = QHBoxLayout()
        reset_row.addWidget(self.btn_reset_data)
        reset_row.addStretch(1)
        reset_body.addLayout(reset_row)
        content_layout.addWidget(card_reset)

        content_layout.addStretch(1)
        self.scroll_area.setWidget(self.scroll_content)
        outer.addWidget(self.scroll_area)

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
            self.spn_expiry_days.setValue(self.db.get_default_expiry_days())
        except ValueError:
            self.spn_low_stock.setValue(20)

        self.refresh_app_password_ui()
        self.inp_footer.setText(self.db.get_setting("invoice_footer", ""))
        self.refresh_receipt_settings()

        if hasattr(self, "reset_service") and hasattr(self, "lbl_pw_status"):
            is_conf = self.reset_service.is_configured()
            if is_conf:
                self.lbl_pw_status.setText("حالة كلمة السر: ✔ مفعّلة ومحمية بتشفير آمن")
                self.lbl_pw_status.setStyleSheet("color: #065F46; font-weight: bold; font-size: 8pt;")
                self.inp_old_reset_pass.setEnabled(True)
                self.inp_old_reset_pass.setPlaceholderText("أدخل كلمة السر الحالية...")
            else:
                self.lbl_pw_status.setText("حالة كلمة السر: ⚠️ غير معينة (يرجى تعيين كلمة سر لحماية التصفير)")
                self.lbl_pw_status.setStyleSheet("color: #B45309; font-weight: bold; font-size: 8pt;")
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
        self.db.set_expiry_warning_days(self.spn_expiry_days.value())
        self.db.set_setting("invoice_footer", self.inp_footer.text().strip())
        self.settings_updated.emit()
        QMessageBox.information(self, "تم الحفظ", "تم حفظ إعدادات المتجر وتحديث اسم المؤسسة بنجاح!")

    # ------------------------------------------------------------------ #
    # Thermal receipt settings
    # ------------------------------------------------------------------ #
    def _receipt_service(self):
        from services.receipt_print_service import ReceiptPrintService
        return ReceiptPrintService()

    def refresh_receipt_settings(self):
        """Fills the receipt paper / printer / footer controls from the saved settings."""
        if not hasattr(self, "cmb_receipt_paper"):
            return
        try:
            service = self._receipt_service()
        except Exception:
            return

        paper_index = self.cmb_receipt_paper.findData(service.paper_width())
        if paper_index >= 0:
            self.cmb_receipt_paper.setCurrentIndex(paper_index)

        saved_printer = service.printer_name()
        self.cmb_receipt_printer.clear()
        self.cmb_receipt_printer.addItem("الطابعة الافتراضية في ويندوز", "")
        try:
            from PySide6.QtPrintSupport import QPrinterInfo
            for name in QPrinterInfo.availablePrinterNames():
                self.cmb_receipt_printer.addItem(name, name)
        except Exception:
            pass
        if saved_printer and self.cmb_receipt_printer.findData(saved_printer) < 0:
            self.cmb_receipt_printer.addItem(f"{saved_printer} (غير متصلة حالياً)", saved_printer)
        printer_index = self.cmb_receipt_printer.findData(saved_printer)
        self.cmb_receipt_printer.setCurrentIndex(printer_index if printer_index >= 0 else 0)

        self.inp_receipt_footer.setText((self.db.get_setting("receipt_footer", "") or "").strip())

    def save_receipt_settings(self):
        try:
            service = self._receipt_service()
            service.set_paper_width(self.cmb_receipt_paper.currentData() or "80")
            service.set_printer_name(self.cmb_receipt_printer.currentData() or "")
            service.set_footer_text(self.inp_receipt_footer.text().strip())
        except Exception as exc:
            QMessageBox.critical(self, "خطأ", f"تعذر حفظ إعدادات الإيصال: {exc}")
            return
        self.settings_updated.emit()
        QMessageBox.information(self, "تم الحفظ", "تم حفظ إعدادات طباعة الإيصال الحراري بنجاح!")

    def preview_sample_receipt(self):
        try:
            from ui.dialogs.receipt_preview_dialog import ReceiptPreviewDialog
            service = self._receipt_service()
            dlg = ReceiptPreviewDialog(service.sample_invoice(), parent=self.window() or self)
            dlg.exec()
        except Exception as exc:
            QMessageBox.critical(self, "خطأ", f"تعذر فتح معاينة الإيصال: {exc}")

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
        if dlg.exec() != QDialog.Accepted:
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
                if dlg.exec() == QDialog.Accepted:
                    self.refresh_app_password_ui()
            else:
                dlg = SetAppPasswordDialog(self.app_auth_service, parent=parent_win)
                if dlg.exec() == QDialog.Accepted:
                    self.refresh_app_password_ui()
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذر فتح نافذة كلمة السر: {e}")

    def on_change_app_password(self):
        try:
            parent_win = self.window() or self
            if not self.app_auth_service.is_configured():
                dlg = SetAppPasswordDialog(self.app_auth_service, parent=parent_win)
                if dlg.exec() == QDialog.Accepted:
                    self.refresh_app_password_ui()
            else:
                dlg = ChangeAppPasswordDialog(self.app_auth_service, parent=parent_win)
                if dlg.exec() == QDialog.Accepted:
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
            if dlg.exec() == QDialog.Accepted:
                self.refresh_app_password_ui()
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذر فتح نافذة حذف كلمة السر: {e}")

