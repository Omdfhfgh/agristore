"""
AgriStore License Generator — Standalone Developer Licensing Application
(أداة المطور المستقلة لإصدار التراخيص الرقمية المشفرة Ed25519)

Strictly for developer use. Never bundled into the customer application.
Accepts ONLY the customer's Device ID (no shop name, email, account, or internet required),
generates a unique License ID, signs the canonical payload with the developer's Ed25519
private key, and saves the resulting license.lic file with overwrite confirmation.
"""
import os
import sys
import json
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QFormLayout, QGroupBox, QLineEdit, QComboBox, QTextEdit,
    QPushButton, QLabel, QFileDialog, QMessageBox, QFrame
)
from PySide6.QtCore import Qt

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from developer_license_tool.license_generator import (
    create_signed_license,
    generate_license_id,
    DEFAULT_PRODUCT_ID,
)
from licensing.fingerprint import (
    get_device_fingerprint,
    normalize_device_id,
    validate_device_id_format,
)
from developer_license_tool import key_store
from developer_license_tool.key_setup_dialog import KeySetupDialog, ltr


class DeveloperLicenseWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.generated_license_doc = None
        self.last_saved_path = ""

        self.setWindowTitle("AgriStore License Generator - أداة إصدار تراخيص AgriStore")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumSize(650, 540)
        self.resize(700, 580)
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background-color: #f8fafc;
                font-family: 'Segoe UI', 'Tahoma', Arial, sans-serif;
                font-size: 9.5pt;
                color: #1e293b;
            }
            QGroupBox {
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 5px;
                margin-top: 8px;
                padding-top: 12px;
                font-weight: bold;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top right;
                padding: 0 6px;
                right: 10px;
                color: #0b69c7;
            }
            QLineEdit, QComboBox, QTextEdit {
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 4px;
                padding: 5px 8px;
            }
        """)
        self._build_ui()
        self._ensure_signing_key()

    def _ensure_signing_key(self) -> bool:
        """Shows the key panel when no signing key exists, and reports the key in use."""
        key_path = key_store.resolve_private_key_path()
        if key_path:
            self.lbl_status.setText(
                f"مفتاح التوقيع المستخدم: {ltr(key_path)}\nأدخل معرف جهاز العميل (Device ID) ثم اضغط على «إنشاء ترخيص»."
            )
            return True

        KeySetupDialog(self).exec()
        key_path = key_store.resolve_private_key_path()
        if key_path:
            self.lbl_status.setText(
                f"تم إنشاء مفتاح توقيع جديد: {ltr(key_path)}\n"
                "أدخل معرف جهاز العميل (Device ID) ثم اضغط على «إنشاء ترخيص»."
            )
            return True

        self.lbl_status.setText(
            "لا يوجد مفتاح توقيع على هذا الجهاز، ولن يتم إصدار أي ترخيص قبل إنشائه أو وضع مفتاح موجود في مجلد keys."
        )
        self.lbl_status.setStyleSheet(
            "background-color: #fee2e2; color: #991b1b; border: 1px solid #f87171; border-radius: 4px;"
            " font-weight: bold; padding: 7px 10px;"
        )
        return False

    def _build_ui(self):
        central = QWidget(self)
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Header Bar
        hdr = QFrame(self)
        hdr.setStyleSheet("background-color: #0b69c7;")
        h_lay = QHBoxLayout(hdr)
        h_lay.setContentsMargins(16, 12, 16, 12)
        lbl = QLabel("🔐 AgriStore License Generator — أداة المطور لإصدار التراخيص الدائمة (Ed25519)")
        lbl.setStyleSheet("color: #ffffff; font-size: 10.5pt; font-weight: bold;")
        h_lay.addWidget(lbl)
        main_layout.addWidget(hdr)

        body = QWidget(self)
        b_lay = QVBoxLayout(body)
        b_lay.setContentsMargins(14, 12, 14, 12)
        b_lay.setSpacing(10)

        # License Parameters Group
        grp_form = QGroupBox("بيانات إصدار الترخيص للجهاز (Device Binding & License Parameters)")
        form = QFormLayout(grp_form)
        form.setSpacing(9)

        # 1. Customer Device ID (Required)
        hwid_row = QHBoxLayout()
        self.inp_hwid = QLineEdit()
        self.inp_hwid.setPlaceholderText("أدخل معرف جهاز العميل هنا (مثال: AGRI-7F2A-91BC-4D80-AB31)")
        self.inp_hwid.setStyleSheet("font-family: Consolas, monospace; font-size: 10.5pt; font-weight: bold; background-color: #fbf1b1;")
        self.inp_hwid.textChanged.connect(self._on_inputs_changed)

        self.btn_copy_hwid = QPushButton("نسخ معرف الجهاز")
        self.btn_copy_hwid.setCursor(Qt.PointingHandCursor)
        self.btn_copy_hwid.setStyleSheet(
            "background-color: #0380f3; color: #ffffff; font-weight: bold; padding: 5px 12px; border-radius: 4px; border: none;"
        )
        self.btn_copy_hwid.clicked.connect(self._copy_hwid)

        self.btn_paste_hwid = QPushButton("لصق")
        self.btn_paste_hwid.setCursor(Qt.PointingHandCursor)
        self.btn_paste_hwid.setStyleSheet(
            "background-color: #0284c7; color: #ffffff; font-weight: bold; padding: 5px 12px; border-radius: 4px; border: none;"
        )
        self.btn_paste_hwid.clicked.connect(self._paste_hwid)

        self.btn_local_pc = QPushButton("معرف هذا الجهاز")
        self.btn_local_pc.setCursor(Qt.PointingHandCursor)
        self.btn_local_pc.setStyleSheet(
            "background-color: #475569; color: #ffffff; font-weight: bold; padding: 5px 10px; border-radius: 4px; border: none;"
        )
        self.btn_local_pc.clicked.connect(self._fill_local_hwid)

        hwid_row.addWidget(self.inp_hwid, 1)
        hwid_row.addWidget(self.btn_copy_hwid)
        hwid_row.addWidget(self.btn_paste_hwid)
        hwid_row.addWidget(self.btn_local_pc)

        # 2. License Type (Default: Lifetime Single PC)
        self.cmb_type = QComboBox()
        self.cmb_type.addItem("ترخيص دائم مدى الحياة لجهاز واحد (lifetime_single_pc)", "lifetime_single_pc")

        # 3. Product Identifier (Fixed to AgriStore)
        self.inp_product_id = QLineEdit(DEFAULT_PRODUCT_ID)
        self.inp_product_id.setReadOnly(True)
        self.inp_product_id.setStyleSheet("background-color: #f1f5f9; font-weight: bold; color: #0f172a;")

        # 4. Unique License ID
        lic_row = QHBoxLayout()
        self.inp_lic_id = QLineEdit(generate_license_id())
        self.inp_lic_id.setReadOnly(True)
        self.inp_lic_id.setStyleSheet("font-family: Consolas, monospace; font-weight: bold; background-color: #f8fafc;")
        self.btn_new_id = QPushButton("توليد معرف جديد")
        self.btn_new_id.setCursor(Qt.PointingHandCursor)
        self.btn_new_id.setStyleSheet(
            "background-color: #64748b; color: #ffffff; font-weight: bold; padding: 5px 10px; border-radius: 4px; border: none;"
        )
        self.btn_new_id.clicked.connect(self._regenerate_license_id)
        lic_row.addWidget(self.inp_lic_id, 1)
        lic_row.addWidget(self.btn_new_id)

        form.addRow("معرف جهاز العميل (Device ID) *:", hwid_row)
        form.addRow("نوع الترخيص:", self.cmb_type)
        form.addRow("معرف البرنامج (Product ID):", self.inp_product_id)
        form.addRow("رقم الترخيص الفريد (License ID):", lic_row)
        b_lay.addWidget(grp_form)

        # Status & Output Path Label
        self.lbl_status = QLabel("أدخل معرف جهاز العميل (Device ID) ثم اضغط على «إنشاء ترخيص».")
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setStyleSheet("""
            background-color: #eff6ff;
            color: #1e40af;
            border: 1px solid #bfdbfe;
            border-radius: 4px;
            font-weight: bold;
            padding: 7px 10px;
        """)
        b_lay.addWidget(self.lbl_status)

        # Preview Box
        grp_preview = QGroupBox("معاينة محتوى ملف الترخيص الموقع رقمياً (license.lic)")
        p_lay = QVBoxLayout(grp_preview)
        self.txt_preview = QTextEdit()
        self.txt_preview.setReadOnly(True)
        self.txt_preview.setMinimumHeight(130)
        self.txt_preview.setStyleSheet("font-family: Consolas, monospace; font-size: 9pt; background-color: #f1f5f9;")
        p_lay.addWidget(self.txt_preview)
        b_lay.addWidget(grp_preview, 1)

        # Required Action Buttons Row
        action_row = QHBoxLayout()
        action_row.setSpacing(8)

        self.btn_generate = QPushButton("إنشاء ترخيص")
        self.btn_generate.setCursor(Qt.PointingHandCursor)
        self.btn_generate.setFixedHeight(38)
        self.btn_generate.setStyleSheet("""
            QPushButton {
                background-color: #06a953;
                color: #ffffff;
                font-size: 10pt;
                font-weight: bold;
                border-radius: 5px;
                padding: 0 18px;
                border: none;
            }
            QPushButton:hover { background-color: #059147; }
        """)
        self.btn_generate.clicked.connect(self.on_generate_license)

        self.btn_save = QPushButton("حفظ ملف الترخيص")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setFixedHeight(38)
        self.btn_save.setStyleSheet("""
            QPushButton {
                background-color: #0b69c7;
                color: #ffffff;
                font-size: 10pt;
                font-weight: bold;
                border-radius: 5px;
                padding: 0 18px;
                border: none;
            }
            QPushButton:hover { background-color: #0955a3; }
        """)
        self.btn_save.clicked.connect(self.on_save_license_file)

        self.btn_clear = QPushButton("مسح الحقول")
        self.btn_clear.setCursor(Qt.PointingHandCursor)
        self.btn_clear.setFixedHeight(38)
        self.btn_clear.setStyleSheet("""
            QPushButton {
                background-color: #64748b;
                color: #ffffff;
                font-size: 9.5pt;
                font-weight: bold;
                border-radius: 5px;
                padding: 0 14px;
                border: none;
            }
            QPushButton:hover { background-color: #475569; }
        """)
        self.btn_clear.clicked.connect(self.on_clear_fields)

        action_row.addWidget(self.btn_generate)
        action_row.addWidget(self.btn_save)
        action_row.addWidget(self.btn_clear)
        action_row.addStretch(1)

        self.btn_exit = QPushButton("خروج")
        self.btn_exit.setCursor(Qt.PointingHandCursor)
        self.btn_exit.setFixedHeight(38)
        self.btn_exit.setStyleSheet("""
            QPushButton {
                background-color: #e5174a;
                color: #ffffff;
                font-size: 9.5pt;
                font-weight: bold;
                border-radius: 5px;
                padding: 0 16px;
                border: none;
            }
            QPushButton:hover { background-color: #c9123f; }
        """)
        self.btn_exit.clicked.connect(self.close)
        action_row.addWidget(self.btn_exit)

        b_lay.addLayout(action_row)
        main_layout.addWidget(body, 1)

        self._update_draft_preview()

    def _fill_local_hwid(self):
        try:
            self.inp_hwid.setText(get_device_fingerprint())
        except Exception as e:
            QMessageBox.warning(self, "تنبيه", str(e))

    def _copy_hwid(self):
        hwid = normalize_device_id(self.inp_hwid.text())
        if not hwid:
            QMessageBox.information(self, "تنبيه", "حقل معرف الجهاز فارغ حالياً.")
            return
        QApplication.clipboard().setText(hwid)
        QMessageBox.information(self, "تم النسخ", f"تم نسخ معرف الجهاز إلى الحافظة:\n{hwid}")

    def _paste_hwid(self):
        clip = QApplication.clipboard().text().strip()
        if clip:
            self.inp_hwid.setText(normalize_device_id(clip))

    def _regenerate_license_id(self):
        self.inp_lic_id.setText(generate_license_id())
        self.generated_license_doc = None
        self._update_draft_preview()

    def _on_inputs_changed(self):
        self.generated_license_doc = None
        self._update_draft_preview()

    def _update_draft_preview(self):
        preview = {
            "schema_version": 1,
            "product_id": self.inp_product_id.text().strip(),
            "license_id": self.inp_lic_id.text().strip(),
            "device_fingerprint": normalize_device_id(self.inp_hwid.text()),
            "license_type": self.cmb_type.currentData(),
            "lifetime_validity": True,
        }
        self.txt_preview.setPlainText(json.dumps(preview, ensure_ascii=False, indent=2))

    def on_generate_license(self) -> bool:
        """Validates Device ID, generates a unique License ID, and signs the payload in memory."""
        raw_hwid = normalize_device_id(self.inp_hwid.text())
        if not raw_hwid:
            QMessageBox.warning(self, "بيانات ناقصة", "يرجى إدخال معرف جهاز العميل (Device ID) أولاً.")
            self.inp_hwid.setFocus()
            return False

        if not validate_device_id_format(raw_hwid):
            QMessageBox.warning(
                self,
                "معرف جهاز غير صالح",
                "صيغة معرف الجهاز (Device ID) غير صحيحة.\n"
                "يجب أن تكون بالصيغة: AGRI-XXXX-XXXX-XXXX-XXXX\n"
                "مثال: AGRI-7F2A-91BC-4D80-AB31"
            )
            self.inp_hwid.setFocus()
            return False

        # Ensure a fresh unique License ID on each new generation
        lic_id = generate_license_id()
        self.inp_lic_id.setText(lic_id)

        key_path = key_store.resolve_private_key_path()
        if not key_path:
            self._ensure_signing_key()
            key_path = key_store.resolve_private_key_path()
            if not key_path:
                QMessageBox.warning(
                    self,
                    "لا يوجد مفتاح توقيع",
                    "لن يتم إصدار ترخيص بدون مفتاح توقيع. أنشئ مفتاحاً جديداً من لوحة المفتاح أو ضع مفتاحاً موجوداً في مجلد keys.",
                )
                return False

        ok, msg, doc = create_signed_license(
            device_fingerprint=raw_hwid,
            license_id=lic_id,
            license_type=self.cmb_type.currentData(),
            product_id=self.inp_product_id.text().strip(),
            private_key_path=key_path,
        )
        if not ok:
            self.lbl_status.setText(f"❌ فشل إنشاء الترخيص: {msg}")
            self.lbl_status.setStyleSheet(
                "background-color: #fee2e2; color: #991b1b; border: 1px solid #f87171; border-radius: 4px; font-weight: bold; padding: 7px 10px;"
            )
            QMessageBox.critical(self, "خطأ في إنشاء الترخيص", msg)
            return False

        self.generated_license_doc = doc
        self.txt_preview.setPlainText(json.dumps(doc, ensure_ascii=False, indent=2))
        self.lbl_status.setText(
            f"✅ تم إنشاء وتوقيع الترخيص بنجاح (رقم الترخيص: {lic_id}). اضغط على «حفظ ملف الترخيص» لحفظه باسم license.lic."
        )
        self.lbl_status.setStyleSheet(
            "background-color: #dcfce7; color: #166534; border: 1px solid #86efac; border-radius: 4px; font-weight: bold; padding: 7px 10px;"
        )
        return True

    def on_save_license_file(self, target_path: str = None) -> bool:
        """Saves the signed license to disk as license.lic with explicit overwrite confirmation."""
        if self.generated_license_doc is None:
            if not self.on_generate_license():
                return False

        if not target_path:
            default_file = os.path.join(os.path.expanduser("~"), "Desktop", "license.lic")
            if not os.path.exists(os.path.dirname(default_file)):
                default_file = os.path.join(ROOT_DIR, "license.lic")
            # Note: Do not use QFileDialog's built-in overwrite prompt so we can show our explicit Arabic confirmation
            filepath, _ = QFileDialog.getSaveFileName(
                self,
                "حفظ ملف الترخيص للعميل",
                default_file,
                "License Files (*.lic);;All Files (*.*)",
                options=QFileDialog.DontConfirmOverwrite,
            )
            if not filepath:
                return False
            target_path = filepath

        abs_path = os.path.abspath(target_path)
        if os.path.exists(abs_path):
            ans = QMessageBox.question(
                self,
                "تأكيد استبدال ملف الترخيص",
                f"ملف الترخيص موجود بالفعل في المسار التالي:\n{abs_path}\n\n"
                "هل أنت متأكد من رغبتك في استبدال الملف الحالي بالترخيص الجديد؟",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if ans != QMessageBox.Yes:
                return False

        try:
            os.makedirs(os.path.dirname(abs_path), exist_ok=True)
            with open(abs_path, "w", encoding="utf-8") as f:
                json.dump(self.generated_license_doc, f, ensure_ascii=False, indent=2)
            self.last_saved_path = abs_path
            lic_id = self.generated_license_doc["payload"]["license_id"]
            self.lbl_status.setText(f"✅ تم حفظ ملف الترخيص ({lic_id}) بنجاح في: {abs_path}")
            QMessageBox.information(
                self,
                "تم حفظ ملف الترخيص بنجاح",
                f"تم إنشاء وحفظ ملف الترخيص بنجاح!\n\n"
                f"رقم الترخيص: {lic_id}\n"
                f"معرف الجهاز: {self.generated_license_doc['payload']['device_fingerprint']}\n"
                f"مسار الملف:\n{abs_path}"
            )
            return True
        except Exception as e:
            QMessageBox.critical(
                self,
                "خطأ في حفظ الملف",
                f"تعذر حفظ ملف الترخيص في المسار المحدد:\n{str(e)}"
            )
            return False

    def on_clear_fields(self):
        self.inp_hwid.clear()
        self.inp_lic_id.setText(generate_license_id())
        self.generated_license_doc = None
        self.last_saved_path = ""
        self.lbl_status.setText("تم مسح الحقول. أدخل معرف جهاز العميل (Device ID) لإصدار ترخيص جديد.")
        self.lbl_status.setStyleSheet(
            "background-color: #eff6ff; color: #1e40af; border: 1px solid #bfdbfe; border-radius: 4px; font-weight: bold; padding: 7px 10px;"
        )
        self._update_draft_preview()
        self.inp_hwid.setFocus()


def main():
    if "--self-check" in sys.argv:
        from developer_license_tool.self_check import run_self_check

        sys.exit(run_self_check())

    app = QApplication(sys.argv)
    win = DeveloperLicenseWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
