"""First-run panel shown when the licence tool cannot find a signing key.

It explains the situation in Arabic, offers to create a keypair on this machine,
and shows the matching public key with a copy button so the developer can put it
into licensing/public_key.py and ship a build that trusts the new key.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from developer_license_tool import key_store

NO_KEY_TITLE = "لا يوجد مفتاح توقيع على هذا الجهاز"

LRI = "\u2066"   # left-to-right isolate
PDI = "\u2069"   # pop directional isolate


def ltr(text: str) -> str:
    """Keeps a Windows path readable inside the right-to-left panel."""
    return f"{LRI}{text}{PDI}"


class KeySetupDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.generated_path = ""
        self.public_pem = ""

        self.setWindowTitle("مفتاح التوقيع — AgriStore License Generator")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(680)
        self.resize(720, 560)
        self.setStyleSheet(
            """
            QDialog { background-color: #f8fafc; font-family: 'Segoe UI', Tahoma, Arial; font-size: 9.5pt; color: #1e293b; }
            QGroupBox { background-color: #ffffff; border: 1px solid #cbd5e1; border-radius: 5px; margin-top: 10px; padding-top: 14px; font-weight: bold; }
            QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top right; padding: 0 6px; right: 10px; color: #b45309; }
            QPlainTextEdit { font-family: Consolas, monospace; font-size: 8.5pt; background-color: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 4px; }
            """
        )
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        header = QFrame()
        header.setStyleSheet("background-color: #b45309; border-radius: 5px;")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(14, 10, 14, 10)
        title = QLabel("⚠️ " + NO_KEY_TITLE)
        title.setStyleSheet("color: #ffffff; font-size: 11pt; font-weight: bold;")
        header_layout.addWidget(title)
        root.addWidget(header)

        intro = QLabel(
            "لإصدار تراخيص للعملاء يحتاج البرنامج إلى مفتاح توقيع خاص (Ed25519). "
            "بحثنا عنه في هذه المسارات ولم نجده:\n"
            + "\n".join("• " + ltr(path) for path in key_store.candidate_paths() if path)
            + "\n\nلو عندك مفتاح قديم (developer_private.pem)، حطّه في مجلد keys بجانب البرنامج "
            "أو في %APPDATA%\\AgriStore_Developer\\keys ثم أعد فتح الأداة."
        )
        intro.setWordWrap(True)
        intro.setStyleSheet("color: #334155;")
        root.addWidget(intro)

        actions = QHBoxLayout()
        self.btn_generate = QPushButton("إنشاء مفتاح جديد")
        self.btn_generate.setCursor(Qt.PointingHandCursor)
        self.btn_generate.setFixedHeight(38)
        self.btn_generate.setStyleSheet(
            """
            QPushButton { background-color: #06a953; color: #ffffff; font-size: 10pt; font-weight: bold;
                          border-radius: 5px; padding: 0 18px; border: none; }
            QPushButton:hover { background-color: #059147; }
            """
        )
        self.btn_generate.clicked.connect(self._generate)
        actions.addWidget(self.btn_generate)
        actions.addStretch(1)

        self.btn_close = QPushButton("إغلاق")
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setFixedHeight(38)
        self.btn_close.setStyleSheet(
            """
            QPushButton { background-color: #64748b; color: #ffffff; font-weight: bold;
                          border-radius: 5px; padding: 0 16px; border: none; }
            QPushButton:hover { background-color: #475569; }
            """
        )
        self.btn_close.clicked.connect(self.reject)
        actions.addWidget(self.btn_close)
        root.addLayout(actions)

        self.lbl_result = QLabel("")
        self.lbl_result.setWordWrap(True)
        self.lbl_result.setVisible(False)
        root.addWidget(self.lbl_result)

        self.grp_public = QGroupBox("المفتاح العام (Public Key) — هذا هو ما يجب أن تحتويه نسخة البرنامج")
        grp_layout = QVBoxLayout(self.grp_public)
        self.txt_public = QPlainTextEdit()
        self.txt_public.setReadOnly(True)
        self.txt_public.setMinimumHeight(120)
        grp_layout.addWidget(self.txt_public)

        copy_row = QHBoxLayout()
        self.btn_copy = QPushButton("نسخ المفتاح العام")
        self.btn_copy.setCursor(Qt.PointingHandCursor)
        self.btn_copy.setFixedHeight(34)
        self.btn_copy.setEnabled(False)
        self.btn_copy.setStyleSheet(
            """
            QPushButton { background-color: #1685E5; color: #ffffff; font-weight: bold;
                          border-radius: 4px; padding: 0 14px; border: none; }
            QPushButton:hover { background-color: #0D7AD8; }
            QPushButton:disabled { background-color: #94a3b8; }
            """
        )
        self.btn_copy.clicked.connect(self._copy_public)
        copy_row.addWidget(self.btn_copy)
        copy_row.addStretch(1)
        grp_layout.addLayout(copy_row)
        self.grp_public.setVisible(False)
        root.addWidget(self.grp_public, 1)

        warning = QLabel(
            "مهم: أي ترخيص تُصدره بهذا المفتاح الجديد لن يعمل إلا في نسخة من البرنامج تحتوي على هذا المفتاح العام. "
            "المفتاح القديم الموجود في licensing/public_key.py هو الذي تطابقه نسخ v1.0.x الحالية، "
            "فإن أردت أن تعمل التراخيص الجديدة على النسخ التي عند العملاء، يجب إصدار نسخة جديدة من البرنامج "
            "بالمفتاح العام الجديد وتسليمها لهم."
        )
        warning.setWordWrap(True)
        warning.setStyleSheet(
            "background-color: #fff3cd; color: #856404; border: 1px solid #ffeeba; border-radius: 4px;"
            " font-weight: bold; padding: 8px 10px;"
        )
        root.addWidget(warning)

    def _generate(self):
        try:
            path, public_pem = key_store.generate_keypair()
        except FileExistsError:
            QMessageBox.information(
                self,
                "مفتاح موجود بالفعل",
                "يوجد مفتاح توقيع محفوظ بالفعل على هذا الجهاز، ولن يتم استبداله تلقائياً.",
            )
            return
        except Exception as exc:
            QMessageBox.critical(self, "خطأ", f"تعذر إنشاء المفتاح:\n{exc}")
            return

        self.generated_path = path
        self.public_pem = public_pem
        self.txt_public.setPlainText(public_pem)
        self.grp_public.setVisible(True)
        self.btn_copy.setEnabled(True)
        self.btn_generate.setEnabled(False)

        matches = key_store.matches_app_build(public_pem)
        state = (
            "وهذا المفتاح مطابق للمفتاح المدمج في نسخة البرنامج الحالية."
            if matches
            else "وهذا المفتاح لا يطابق المفتاح المدمج في نسخ v1.0.x الحالية، فالتراخيص الصادرة به تحتاج نسخة برنامج جديدة."
        )
        self.lbl_result.setText(f"✅ تم إنشاء مفتاح جديد وحفظه في:\n{ltr(path)}\n{state}")
        self.lbl_result.setStyleSheet(
            "background-color: #dcfce7; color: #166534; border: 1px solid #86efac; border-radius: 4px;"
            " font-weight: bold; padding: 8px 10px;"
        )
        self.lbl_result.setVisible(True)
        self.setWindowTitle("تم إنشاء مفتاح التوقيع")

    def _copy_public(self):
        if not self.public_pem:
            return
        QApplication.clipboard().setText(self.public_pem)
        QMessageBox.information(self, "تم النسخ", "تم نسخ المفتاح العام. الصقه في licensing/public_key.py في نسخة البرنامج.")
