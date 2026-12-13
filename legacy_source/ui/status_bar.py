"""
Modern Status Bar Widget for AgriStore (المخزن)
Reproduces the exact bottom status bar from Screenshot 2:
- Right: Application 3D Cube Icon + 'المخزن - نظام إدارة المبيعات والمخزون' in primary blue (#1685E5)
- Center/Left: Live Time (الوقت), Date (التاريخ), Active User (المستخدم), and Database Connected status (قاعدة البيانات: متصلة)
- Clean, subtle vertical separators and modern typography
"""
from __future__ import annotations
from datetime import datetime
from PySide2.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget
from PySide2.QtCore import Qt, QTimer
from utils.icon_loader import get_pixmap


class AppStatusBar(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(41)
        self.setLayoutDirection(Qt.RightToLeft)
        self.setStyleSheet("""
            AppStatusBar {
                background-color: #F8FAFC;
                border-top: 1px solid #D9E3EF;
            }
            QLabel {
                color: #475569;
                font-size: 10pt;
                font-weight: 600;
                border: none;
                background: transparent;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(10)

        # 1. Right Side (in RTL): 3D App Cube Icon + System Title
        title_box = QWidget(self)
        tb_layout = QHBoxLayout(title_box)
        tb_layout.setContentsMargins(0, 0, 0, 0)
        tb_layout.setSpacing(6)

        lbl_app_icon = QLabel(title_box)
        lbl_app_icon.setFixedSize(20, 20)
        lbl_app_icon.setPixmap(get_pixmap("app_cube", 20))
        tb_layout.addWidget(lbl_app_icon)

        self.lbl_app_title = QLabel("المخزن — لإدارة المبيعات والمخزون", title_box)
        self.lbl_app_title.setStyleSheet("color: #1685E5; font-weight: bold; font-size: 10.5pt;")
        tb_layout.addWidget(self.lbl_app_title)

        layout.addWidget(title_box)
        layout.addStretch(1)

        # 2. Time: الوقت
        self.lbl_time = QLabel()
        layout.addWidget(self.lbl_time)
        layout.addWidget(self._sep())

        # 3. Date: التاريخ
        self.lbl_date = QLabel()
        layout.addWidget(self.lbl_date)
        layout.addWidget(self._sep())

        # 4. User: المستخدم: مدير النظام
        self.lbl_user = QLabel("👤 المستخدم: مدير النظام")
        layout.addWidget(self.lbl_user)
        layout.addWidget(self._sep())

        # 5. Database Connected: قاعدة البيانات: متصلة 🟢
        db_box = QWidget(self)
        db_lay = QHBoxLayout(db_box)
        db_lay.setContentsMargins(0, 0, 0, 0)
        db_lay.setSpacing(5)

        lbl_dot = QLabel("●", db_box)
        lbl_dot.setStyleSheet("color: #20B96B; font-size: 9pt;")
        self.lbl_db = QLabel("قاعدة البيانات: متصلة", db_box)
        self.lbl_db.setStyleSheet("color: #166534; font-weight: bold; font-size: 10pt;")

        db_lay.addWidget(lbl_dot)
        db_lay.addWidget(self.lbl_db)
        layout.addWidget(db_box)

        self._update_datetime()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_datetime)
        self.timer.start(10000)

    def _sep(self):
        s = QLabel("|")
        s.setStyleSheet("color: #D9E3EF; font-weight: normal;")
        return s

    def _update_datetime(self):
        now = datetime.now()
        self.lbl_date.setText(f"📅 التاريخ: {now.strftime('%Y/%m/%d')}")
        hour_12 = now.strftime("%I:%M")
        self.lbl_time.setText(f"🕒 الوقت: {hour_12}")

    def set_license_status(self, text: str, is_valid: bool = True):
        # Can update user/institution text or title
        pass
