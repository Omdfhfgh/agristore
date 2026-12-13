"""
Customer Offline Activation Dialog (شاشة تفعيل الترخيص التجاري - AgriStore)
Arabic RTL activation screen shown when AgriStore starts without a valid license
for the current Windows PC.
Allows copying the exact Device ID (AGRI-XXXX-XXXX-XXXX-XXXX) and importing license.lic.
"""
from __future__ import annotations
import os
import urllib.parse
from PySide2.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFrame, QLabel,
    QLineEdit, QPushButton, QFileDialog, QMessageBox, QApplication, QGroupBox
)
from PySide2.QtCore import Qt, QUrl
from PySide2.QtGui import QDesktopServices
from licensing.fingerprint import get_device_fingerprint, FingerprintError
from licensing.license_verifier import LicenseVerifier
from utils.icon_loader import get_icon, get_pixmap, get_app_icon


class ActivationDialog(QDialog):
    def __init__(self, allow_dev_mode: bool = False, verifier: LicenseVerifier = None, parent=None):
        super().__init__(parent)
        self.allow_dev_mode = allow_dev_mode
        self.verifier = verifier or LicenseVerifier()
        self.activated_payload = None
        self.fingerprint_error = None

        try:
            self.hwid = get_device_fingerprint()
        except FingerprintError as e:
            self.hwid = ""
            self.fingerprint_error = str(e)
        except Exception as e:
            self.hwid = ""
            self.fingerprint_error = f"تعذر قراءة معرف الجهاز من نظام ويندوز: {str(e)}"

        self.setWindowTitle("المخزن — تفعيل النسخة التجارية الدائمة")
        self.setWindowIcon(get_app_icon(32))
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(620)
        self.resize(650, 460)
        self._build_ui()

    def _build_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Top Blue Header matching MainWindow
        header_bar = QFrame(self)
        header_bar.setStyleSheet("background-color: #1685E5; border: none;")
        h_lay = QHBoxLayout(header_bar)
        h_lay.setContentsMargins(14, 10, 14, 10)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(get_pixmap("license_key", 28))
        title_lbl = QLabel("المخزن — تفعيل النسخة التجارية الدائمة (نظام إدارة المبيعات والمخزون والمتاجر)")
        title_lbl.setStyleSheet("color: #ffffff; font-size: 10.5pt; font-weight: bold;")
        h_lay.addWidget(icon_lbl)
        h_lay.addWidget(title_lbl, 1)
        root_layout.addWidget(header_bar)

        # Body Content
        body = QFrame(self)
        body.setStyleSheet("background-color: #f8fafc;")
        b_lay = QVBoxLayout(body)
        b_lay.setContentsMargins(16, 14, 16, 14)
        b_lay.setSpacing(12)

        # Status Banner
        if self.fingerprint_error:
            self.lbl_status = QLabel(f"❌ خطأ في قراءة بصمة الجهاز: {self.fingerprint_error}")
            self.lbl_status.setStyleSheet("""
                background-color: #fee2e2;
                color: #991b1b;
                border: 1px solid #f87171;
                border-radius: 4px;
                font-weight: bold;
                padding: 8px 10px;
            """)
        else:
            self.lbl_status = QLabel(
                "⚠️ التفعيل مطلوب: يرجى إرسال معرف الجهاز إلى المطور عبر واتساب ثم استيراد ملف الترخيص (license.lic) لتشغيل برنامج المخزن."
            )
            self.lbl_status.setStyleSheet("""
                background-color: #fff3cd;
                color: #856404;
                border: 1px solid #ffeeba;
                border-radius: 4px;
                font-weight: bold;
                padding: 8px 10px;
            """)
        self.lbl_status.setWordWrap(True)
        b_lay.addWidget(self.lbl_status)

        # Step 1: Device Fingerprint & Developer WhatsApp Contact
        grp_step1 = QGroupBox("الخطوة 1: معرف الجهاز (Device ID) والتواصل مع المطور")
        s1_lay = QVBoxLayout(grp_step1)
        s1_lay.setSpacing(8)
        lbl_inst = QLabel(
            "انسخ معرف الجهاز التالي أو اضغط على زر واتساب للتواصل المباشر مع مطور برنامج المخزن (+201155284244) لإصدار ملف الترخيص الدائم المخصص لهذا الكمبيوتر:"
        )
        lbl_inst.setWordWrap(True)
        lbl_inst.setStyleSheet("color: #334155; font-size: 8.5pt;")
        s1_lay.addWidget(lbl_inst)

        hwid_row = QHBoxLayout()
        hwid_row.setSpacing(8)
        self.inp_hwid = QLineEdit(self.hwid or "تعذر استخراج معرف الجهاز")
        self.inp_hwid.setReadOnly(True)
        self.inp_hwid.setAlignment(Qt.AlignCenter)
        self.inp_hwid.setStyleSheet("""
            background-color: #fbf1b1;
            color: #0f172a;
            font-family: Consolas, monospace;
            font-size: 11.5pt;
            font-weight: bold;
            padding: 6px;
            border: 1px solid #d97706;
            border-radius: 4px;
        """)

        self.btn_copy = QPushButton("📋 نسخ معرف الجهاز")
        self.btn_copy.setCursor(Qt.PointingHandCursor)
        self.btn_copy.setFixedHeight(34)
        self.btn_copy.setEnabled(bool(self.hwid))
        self.btn_copy.setStyleSheet("""
            QPushButton {
                background-color: #1685E5;
                color: #ffffff;
                font-weight: bold;
                border-radius: 4px;
                padding: 0 14px;
                border: none;
            }
            QPushButton:hover { background-color: #0D7AD8; }
        """)
        self.btn_copy.clicked.connect(self._copy_hwid)

        hwid_row.addWidget(self.inp_hwid, 1)
        hwid_row.addWidget(self.btn_copy)
        s1_lay.addLayout(hwid_row)

        # WhatsApp Direct Contact Button
        self.btn_whatsapp = QPushButton("تواصل عبر واتساب لطلب التفعيل")
        self.btn_whatsapp.setIcon(get_icon("whatsapp", 20))
        self.btn_whatsapp.setCursor(Qt.PointingHandCursor)
        self.btn_whatsapp.setFixedHeight(36)
        self.btn_whatsapp.setEnabled(bool(self.hwid))
        self.btn_whatsapp.setStyleSheet("""
            QPushButton {
                background-color: #25D366;
                color: #ffffff;
                font-weight: bold;
                font-size: 9.5pt;
                border-radius: 4px;
                padding: 0 16px;
                border: none;
            }
            QPushButton:hover { background-color: #1da851; }
            QPushButton:disabled { background-color: #94a3b8; }
        """)
        self.btn_whatsapp.clicked.connect(self._open_whatsapp)
        s1_lay.addWidget(self.btn_whatsapp)

        b_lay.addWidget(grp_step1)

        # Step 2: Import License File
        grp_step2 = QGroupBox("الخطوة 2: استيراد ملف الترخيص (license.lic) وتفعيل البرنامج")
        s2_lay = QVBoxLayout(grp_step2)

        file_row = QHBoxLayout()
        self.inp_file_path = QLineEdit()
        self.inp_file_path.setReadOnly(True)
        self.inp_file_path.setPlaceholderText("اضغط على «استيراد ملف الترخيص» لاختيار ملف license.lic المستلم من المطور...")

        self.btn_import = QPushButton("استيراد ملف الترخيص")
        self.btn_import.setCursor(Qt.PointingHandCursor)
        self.btn_import.setFixedHeight(34)
        self.btn_import.setEnabled(bool(self.hwid))
        self.btn_import.setStyleSheet("""
            QPushButton {
                background-color: #1685E5;
                color: #ffffff;
                font-weight: bold;
                border-radius: 4px;
                padding: 0 14px;
                border: none;
            }
            QPushButton:hover { background-color: #0955a3; }
        """)
        self.btn_import.clicked.connect(self._browse_and_import_license)

        file_row.addWidget(self.inp_file_path, 1)
        file_row.addWidget(self.btn_import)
        s2_lay.addLayout(file_row)
        b_lay.addWidget(grp_step2)

        # Bottom Action Buttons
        btn_row = QHBoxLayout()

        self.btn_activate = QPushButton("✅ تفعيل البرنامج الآن")
        self.btn_activate.setCursor(Qt.PointingHandCursor)
        self.btn_activate.setFixedHeight(36)
        self.btn_activate.setEnabled(bool(self.hwid))
        self.btn_activate.setStyleSheet("""
            QPushButton {
                background-color: #20B96B;
                color: #ffffff;
                font-weight: bold;
                font-size: 9.5pt;
                border-radius: 4px;
                padding: 0 20px;
                border: none;
            }
            QPushButton:hover { background-color: #1AA05C; }
        """)
        self.btn_activate.clicked.connect(self._activate_license)
        btn_row.addWidget(self.btn_activate)

        if self.allow_dev_mode:
            self.btn_dev = QPushButton("🛠️ الدخول بوضع المطور والاختبار")
            self.btn_dev.setCursor(Qt.PointingHandCursor)
            self.btn_dev.setFixedHeight(36)
            self.btn_dev.setStyleSheet("""
                QPushButton {
                    background-color: #7c3aed;
                    color: #ffffff;
                    font-weight: bold;
                    border-radius: 4px;
                    padding: 0 12px;
                    border: none;
                }
            """)
            self.btn_dev.clicked.connect(self._enter_dev_mode)
            btn_row.addWidget(self.btn_dev)

        btn_row.addStretch(1)

        self.btn_exit = QPushButton("خروج")
        self.btn_exit.setCursor(Qt.PointingHandCursor)
        self.btn_exit.setFixedHeight(36)
        self.btn_exit.setStyleSheet("""
            QPushButton {
                background-color: #E94B5A;
                color: #ffffff;
                font-weight: bold;
                border-radius: 4px;
                padding: 0 18px;
                border: none;
            }
            QPushButton:hover { background-color: #D43C4B; }
        """)
        self.btn_exit.clicked.connect(self.reject)
        btn_row.addWidget(self.btn_exit)

        b_lay.addLayout(btn_row)
        root_layout.addWidget(body)

    def _copy_hwid(self):
        if not self.hwid:
            return
        clipboard = QApplication.clipboard()
        clipboard.setText(self.hwid)
        QMessageBox.information(
            self,
            "تم النسخ",
            f"تم نسخ معرف الجهاز بنجاح:\n{self.hwid}\n\nيمكنك الآن لصقه وإرساله إلى المطور عبر واتساب."
        )

    def get_whatsapp_url(self) -> str:
        """Constructs the official WhatsApp click-to-chat URL with pre-populated message and Device ID."""
        device_id = (self.hwid or self.inp_hwid.text() or "").strip()
        msg_template = (
            "السلام عليكم، أريد تفعيل برنامج المخزن.\n\n"
            f"معرّف الجهاز الخاص بي:\n{device_id}\n\n"
            "برجاء إرسال ملف الترخيص الخاص بالتفعيل. شكرًا لكم."
        )
        encoded_msg = urllib.parse.quote(msg_template)
        return f"https://wa.me/201155284244?text={encoded_msg}"

    def _open_whatsapp(self):
        """Opens WhatsApp click-to-chat in the default browser without blocking or dependencies."""
        url_str = self.get_whatsapp_url()
        device_id = (self.hwid or self.inp_hwid.text() or "").strip()
        opened = False
        try:
            opened = QDesktopServices.openUrl(QUrl(url_str))
        except Exception:
            opened = False

        if not opened:
            try:
                import webbrowser
                opened = webbrowser.open(url_str)
            except Exception:
                opened = False

        if not opened:
            QMessageBox.information(
                self,
                "التواصل عبر واتساب",
                f"تعذر فتح المتصفح تلقائياً.\nيمكنك التواصل مع المطور عبر واتساب على الرقم:\n+201155284244\n\nمعرّف جهازك:\n{device_id}"
            )

    def _browse_and_import_license(self):
        filepath, _ = QFileDialog.getOpenFileName(
            self, "استيراد ملف الترخيص", "", "License Files (*.lic *.json);;All Files (*.*)"
        )
        if filepath:
            self.inp_file_path.setText(filepath)
            self._activate_license()

    def _activate_license(self):
        if self.fingerprint_error or not self.hwid:
            QMessageBox.critical(self, "خطأ في معرف الجهاز", self.fingerprint_error or "تعذر قراءة معرف الجهاز.")
            return

        filepath = self.inp_file_path.text().strip()
        if not filepath:
            QMessageBox.warning(self, "تنبيه", "يرجى اختيار ملف الترخيص (license.lic) أولاً.")
            return

        ok, msg, payload = self.verifier.install_and_activate(filepath)
        if ok:
            self.activated_payload = payload
            self.lbl_status.setText(f"✅ {msg}")
            self.lbl_status.setStyleSheet("""
                background-color: #dcfce7;
                color: #166534;
                border: 1px solid #86efac;
                border-radius: 4px;
                font-weight: bold;
                padding: 8px 10px;
            """)
            QMessageBox.information(self, "نجاح التفعيل", msg)
            self.accept()
        else:
            self.lbl_status.setText(f"❌ فشل التفعيل: {msg}")
            self.lbl_status.setStyleSheet("""
                background-color: #fee2e2;
                color: #991b1b;
                border: 1px solid #f87171;
                border-radius: 4px;
                font-weight: bold;
                padding: 8px 10px;
            """)
            QMessageBox.critical(self, "خطأ في التفعيل", msg)

    def _enter_dev_mode(self):
        self.activated_payload = {
            "shop_name": "نسخة المطور والاختبار (Development Mode)",
            "device_fingerprint": self.hwid,
            "license_id": "DEV-TEST-MODE",
            "is_dev_mode": True
        }
        self.accept()
