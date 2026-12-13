"""
Master Data & System Tools Management Dialogs
Includes:
- CategoryManagementDialog: View, create, and delete categories safely.
- BrandManagementDialog: View, create, and delete brands/companies safely.
- ToolsDialog: Database vacuum/optimization, integrity check, backup folder, and maintenance tools.
"""
from __future__ import annotations
import os
import subprocess
from PySide2.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem, QMessageBox, QGroupBox,
    QFrame, QAbstractItemView, QTextEdit
)
from PySide2.QtCore import Qt
from PySide2.QtGui import QFont, QColor
from database.repositories.product_repo import ProductRepository
from database.db_manager import DatabaseManager
from utils.table_utils import configure_table_columns
from utils.icon_loader import get_icon


class CategoryManagementDialog(QDialog):
    """Dialog for listing, adding, and safely deleting product categories."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.repo = ProductRepository()
        self.data_modified = False

        self.setWindowTitle("إدارة وتصنيفات المنتجات")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setModal(True)
        self.setMinimumSize(600, 460)
        self.resize(650, 480)

        self._build_ui()
        self.refresh_table()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        hdr = QLabel("🏷️ إدارة تصنيفات الأصناف والمنتجات")
        hdr.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-size: 10.5pt; font-weight: bold; padding: 7px 12px; border-radius: 4px;"
        )
        layout.addWidget(hdr)

        # Quick Add Group
        grp_add = QGroupBox("إضافة تصنيف جديد")
        g_lay = QGridLayout(grp_add)
        g_lay.setHorizontalSpacing(8)
        g_lay.setVerticalSpacing(6)

        self.inp_name = QLineEdit()
        self.inp_name.setPlaceholderText("اسم التصنيف الجديد *")

        self.inp_code = QLineEdit()
        self.inp_code.setPlaceholderText("كود التصنيف (اختياري)...")
        self.inp_code.setMaximumWidth(150)

        self.inp_desc = QLineEdit()
        self.inp_desc.setPlaceholderText("وصف التصنيف (اختياري)...")

        self.btn_save = QPushButton("➕ إضافة التصنيف")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setFixedHeight(30)
        self.btn_save.setStyleSheet(
            "background-color: #20B96B; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 0 14px;"
        )
        self.btn_save.clicked.connect(self._on_add_category)

        g_lay.addWidget(QLabel("اسم التصنيف *:"), 0, 0)
        g_lay.addWidget(self.inp_name, 0, 1)
        g_lay.addWidget(QLabel("الكود:"), 0, 2)
        g_lay.addWidget(self.inp_code, 0, 3)
        g_lay.addWidget(QLabel("الوصف:"), 1, 0)
        g_lay.addWidget(self.inp_desc, 1, 1, 1, 2)
        g_lay.addWidget(self.btn_save, 1, 3)
        layout.addWidget(grp_add)

        # Table Group
        grp_list = QGroupBox("التصنيفات المسجلة في النظام")
        t_lay = QVBoxLayout(grp_list)
        t_lay.setContentsMargins(6, 6, 6, 6)

        self.tbl_categories = QTableWidget(0, 5, self)
        configure_table_columns(self.tbl_categories, [
            ("م", "interactive", 40, 45),
            ("كود التصنيف", "interactive", 90, 100),
            ("اسم التصنيف", "stretch", 160, 180),
            ("الوصف", "interactive", 140, 160),
            ("عدد المنتجات", "interactive", 90, 100),
        ], default_row_height=24)
        self.tbl_categories.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_categories.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_categories.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t_lay.addWidget(self.tbl_categories)
        layout.addWidget(grp_list, 1)

        # Footer Actions
        footer = QFrame(self)
        footer.setStyleSheet("QFrame { background-color: #f1f5f9; border-top: 1px solid #D9E3EF; border-radius: 4px; }")
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(8, 6, 8, 6)

        self.btn_delete = QPushButton("🗑️ حذف التصنيف المحدد")
        self.btn_delete.setCursor(Qt.PointingHandCursor)
        self.btn_delete.setFixedHeight(32)
        self.btn_delete.setStyleSheet(
            "background-color: #E94B5A; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 0 12px;"
        )
        self.btn_delete.clicked.connect(self._on_delete_selected)

        self.btn_close = QPushButton("إغلاق")
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setFixedHeight(32)
        self.btn_close.setStyleSheet(
            "background-color: #475569; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 0 16px;"
        )
        self.btn_close.clicked.connect(self.accept)

        f_lay.addWidget(self.btn_delete)
        f_lay.addStretch(1)
        f_lay.addWidget(self.btn_close)
        layout.addWidget(footer)

    def refresh_table(self):
        cats = self.repo.get_categories()
        self.tbl_categories.setRowCount(len(cats))
        for idx, c in enumerate(cats):
            self.tbl_categories.setItem(idx, 0, QTableWidgetItem(str(idx + 1)))
            self.tbl_categories.setItem(idx, 1, QTableWidgetItem(str(c.get("code") or "-")))

            it_name = QTableWidgetItem(str(c.get("name") or ""))
            it_name.setData(Qt.UserRole, c["id"])
            self.tbl_categories.setItem(idx, 2, it_name)

            self.tbl_categories.setItem(idx, 3, QTableWidgetItem(str(c.get("description") or "-")))

            status = self.repo.get_category_deletion_status(c["id"])
            cnt_item = QTableWidgetItem(str(status.get("product_count", 0)))
            cnt_item.setTextAlignment(Qt.AlignCenter)
            self.tbl_categories.setItem(idx, 4, cnt_item)

    def _on_add_category(self):
        name = self.inp_name.text().strip()
        code = self.inp_code.text().strip()
        desc = self.inp_desc.text().strip()
        if not name:
            QMessageBox.warning(self, "تنبيه", "يرجى كتابة اسم التصنيف أولاً.")
            self.inp_name.setFocus()
            return
        try:
            self.repo.add_category(name=name, code=code, description=desc)
            self.data_modified = True
            self.inp_name.clear()
            self.inp_code.clear()
            self.inp_desc.clear()
            self.refresh_table()
            QMessageBox.information(self, "تمت الإضافة", f"تمت إضافة التصنيف «{name}» بنجاح.")
        except ValueError as ve:
            QMessageBox.warning(self, "تنبيه", str(ve))
        except Exception as e:
            QMessageBox.critical(self, "خطأ", str(e))

    def _on_delete_selected(self):
        row = self.tbl_categories.currentRow()
        if row < 0:
            QMessageBox.information(self, "تنبيه", "يرجى تحديد تصنيف من الجدول لحذفه.")
            return
        it_name = self.tbl_categories.item(row, 2)
        if not it_name:
            return
        cat_id = it_name.data(Qt.UserRole)
        cat_name = it_name.text()

        status = self.repo.get_category_deletion_status(cat_id)
        if not status["can_delete"]:
            QMessageBox.warning(
                self, "لا يمكن الحذف",
                f"لا يمكن حذف التصنيف «{cat_name}» لأن هناك منتجات مرتبطة به:\n{status['reason']}"
            )
            return

        ans = QMessageBox.question(
            self, "تأكيد الحذف",
            f"هل أنت متأكد من حذف التصنيف «{cat_name}» نهائياً؟",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if ans == QMessageBox.Yes:
            try:
                self.repo.delete_category(cat_id)
                self.data_modified = True
                self.refresh_table()
                QMessageBox.information(self, "تم الحذف", f"تم حذف التصنيف «{cat_name}» بنجاح.")
            except Exception as e:
                QMessageBox.critical(self, "خطأ", str(e))


class BrandManagementDialog(QDialog):
    """Dialog for listing, adding, and safely deleting brands / manufacturing companies."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.repo = ProductRepository()
        self.data_modified = False

        self.setWindowTitle("إدارة العلامات التجارية والشركات المصنعة")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setModal(True)
        self.setMinimumSize(580, 440)
        self.resize(620, 460)

        self._build_ui()
        self.refresh_table()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        hdr = QLabel("🏢 إدارة الشركات والعلامات التجارية")
        hdr.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-size: 10.5pt; font-weight: bold; padding: 7px 12px; border-radius: 4px;"
        )
        layout.addWidget(hdr)

        # Quick Add Group
        grp_add = QGroupBox("إضافة شركة / علامة تجارية جديدة")
        g_lay = QHBoxLayout(grp_add)
        g_lay.setSpacing(8)

        self.inp_name = QLineEdit()
        self.inp_name.setPlaceholderText("اسم الشركة أو العلامة التجارية *")

        self.inp_origin = QLineEdit()
        self.inp_origin.setPlaceholderText("بلد المنشأ (اختياري)...")
        self.inp_origin.setMaximumWidth(140)

        self.btn_save = QPushButton("➕ إضافة الشركة")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setFixedHeight(30)
        self.btn_save.setStyleSheet(
            "background-color: #20B96B; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 0 14px;"
        )
        self.btn_save.clicked.connect(self._on_add_brand)

        g_lay.addWidget(QLabel("اسم الشركة *:"), 0)
        g_lay.addWidget(self.inp_name, 1)
        g_lay.addWidget(QLabel("بلد المنشأ:"), 0)
        g_lay.addWidget(self.inp_origin, 0)
        g_lay.addWidget(self.btn_save, 0)
        layout.addWidget(grp_add)

        # Table Group
        grp_list = QGroupBox("الشركات والعلامات التجارية المسجلة")
        t_lay = QVBoxLayout(grp_list)
        t_lay.setContentsMargins(6, 6, 6, 6)

        self.tbl_brands = QTableWidget(0, 4, self)
        configure_table_columns(self.tbl_brands, [
            ("م", "interactive", 40, 45),
            ("اسم الشركة / العلامة التجارية", "stretch", 180, 200),
            ("بلد المنشأ", "interactive", 110, 120),
            ("عدد المنتجات", "interactive", 90, 100),
        ], default_row_height=24)
        self.tbl_brands.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_brands.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_brands.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t_lay.addWidget(self.tbl_brands)
        layout.addWidget(grp_list, 1)

        # Footer Actions
        footer = QFrame(self)
        footer.setStyleSheet("QFrame { background-color: #f1f5f9; border-top: 1px solid #D9E3EF; border-radius: 4px; }")
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(8, 6, 8, 6)

        self.btn_delete = QPushButton("🗑️ حذف الشركة المحددة")
        self.btn_delete.setCursor(Qt.PointingHandCursor)
        self.btn_delete.setFixedHeight(32)
        self.btn_delete.setStyleSheet(
            "background-color: #E94B5A; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 0 12px;"
        )
        self.btn_delete.clicked.connect(self._on_delete_selected)

        self.btn_close = QPushButton("إغلاق")
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setFixedHeight(32)
        self.btn_close.setStyleSheet(
            "background-color: #475569; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 0 16px;"
        )
        self.btn_close.clicked.connect(self.accept)

        f_lay.addWidget(self.btn_delete)
        f_lay.addStretch(1)
        f_lay.addWidget(self.btn_close)
        layout.addWidget(footer)

    def refresh_table(self):
        brands = self.repo.get_brands()
        self.tbl_brands.setRowCount(len(brands))
        for idx, b in enumerate(brands):
            self.tbl_brands.setItem(idx, 0, QTableWidgetItem(str(idx + 1)))

            it_name = QTableWidgetItem(str(b.get("name") or ""))
            it_name.setData(Qt.UserRole, b["id"])
            self.tbl_brands.setItem(idx, 1, it_name)

            self.tbl_brands.setItem(idx, 2, QTableWidgetItem(str(b.get("origin") or "-")))

            status = self.repo.get_brand_deletion_status(b["id"])
            cnt_item = QTableWidgetItem(str(status.get("product_count", 0)))
            cnt_item.setTextAlignment(Qt.AlignCenter)
            self.tbl_brands.setItem(idx, 3, cnt_item)

    def _on_add_brand(self):
        name = self.inp_name.text().strip()
        origin = self.inp_origin.text().strip()
        if not name:
            QMessageBox.warning(self, "تنبيه", "يرجى كتابة اسم الشركة أولاً.")
            self.inp_name.setFocus()
            return
        try:
            self.repo.add_brand(name=name, origin=origin)
            self.data_modified = True
            self.inp_name.clear()
            self.inp_origin.clear()
            self.refresh_table()
            QMessageBox.information(self, "تمت الإضافة", f"تمت إضافة الشركة «{name}» بنجاح.")
        except ValueError as ve:
            QMessageBox.warning(self, "تنبيه", str(ve))
        except Exception as e:
            QMessageBox.critical(self, "خطأ", str(e))

    def _on_delete_selected(self):
        row = self.tbl_brands.currentRow()
        if row < 0:
            QMessageBox.information(self, "تنبيه", "يرجى تحديد شركة من الجدول لحذفها.")
            return
        it_name = self.tbl_brands.item(row, 1)
        if not it_name:
            return
        brand_id = it_name.data(Qt.UserRole)
        brand_name = it_name.text()

        status = self.repo.get_brand_deletion_status(brand_id)
        if not status["can_delete"]:
            QMessageBox.warning(
                self, "لا يمكن الحذف",
                f"لا يمكن حذف الشركة «{brand_name}» لأن هناك منتجات مرتبطة بها:\n{status['reason']}"
            )
            return

        ans = QMessageBox.question(
            self, "تأكيد الحذف",
            f"هل أنت متأكد من حذف الشركة «{brand_name}» نهائياً؟",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if ans == QMessageBox.Yes:
            try:
                self.repo.delete_brand(brand_id)
                self.data_modified = True
                self.refresh_table()
                QMessageBox.information(self, "تم الحذف", f"تم حذف الشركة «{brand_name}» بنجاح.")
            except Exception as e:
                QMessageBox.critical(self, "خطأ", str(e))


class ToolsDialog(QDialog):
    """
    Dedicated Tools and Maintenance Dialog for:
    - Database Vacuum and Page Optimization.
    - Database Integrity Check.
    - Backup and Restore actions.
    - Open Backups Directory.
    """

    def __init__(self, parent=None, settings_view=None):
        super().__init__(parent)
        self.db = DatabaseManager.get_instance()
        self.settings_view = settings_view

        self.setWindowTitle("أدوات النظام وصيانة قاعدة البيانات")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setModal(True)
        self.setMinimumSize(540, 420)
        self.resize(580, 440)

        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)

        hdr = QLabel("🛠️ أدوات النظام وصيانة قاعدة البيانات")
        hdr.setStyleSheet(
            "background-color: #1685E5; color: #ffffff; font-size: 10.5pt; font-weight: bold; padding: 7px 12px; border-radius: 4px;"
        )
        layout.addWidget(hdr)

        grp_db = QGroupBox("صيانة وفحص قاعدة البيانات")
        g_lay = QVBoxLayout(grp_db)
        g_lay.setSpacing(8)

        lbl_desc = QLabel("تتيح هذه الأدوات فحص سلامة البيانات، وضغط الملف لتحرير المساحة غير المستخدمة، وتسريع الاستعلامات.")
        lbl_desc.setWordWrap(True)
        lbl_desc.setStyleSheet("color: #475569; font-size: 8.5pt;")
        g_lay.addWidget(lbl_desc)

        btn_row1 = QHBoxLayout()
        btn_row1.setSpacing(8)

        btn_integrity = QPushButton("🔍 فحص سلامة قاعدة البيانات (Integrity Check)")
        btn_integrity.setCursor(Qt.PointingHandCursor)
        btn_integrity.setFixedHeight(34)
        btn_integrity.setStyleSheet("background-color: #1685E5; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 0 12px;")
        btn_integrity.clicked.connect(self._run_integrity_check)

        btn_vacuum = QPushButton("🧹 ضغط وتحسين قاعدة البيانات (Vacuum & Optimize)")
        btn_vacuum.setCursor(Qt.PointingHandCursor)
        btn_vacuum.setFixedHeight(34)
        btn_vacuum.setStyleSheet("background-color: #0d9488; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 0 12px;")
        btn_vacuum.clicked.connect(self._run_vacuum)

        btn_row1.addWidget(btn_integrity)
        btn_row1.addWidget(btn_vacuum)
        g_lay.addLayout(btn_row1)
        layout.addWidget(grp_db)

        # Backups Group
        grp_bak = QGroupBox("النسخ الاحتياطي ومجلد الحفظ")
        b_lay = QVBoxLayout(grp_bak)
        b_lay.setSpacing(8)

        btn_row2 = QHBoxLayout()
        btn_row2.setSpacing(8)

        btn_create_backup = QPushButton("💾 إنشاء نسخة احتياطية الآن")
        btn_create_backup.setCursor(Qt.PointingHandCursor)
        btn_create_backup.setFixedHeight(34)
        btn_create_backup.setStyleSheet("background-color: #1565c0; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 0 12px;")
        btn_create_backup.clicked.connect(self._create_backup)

        btn_open_folder = QPushButton("📂 فتح مجلد النسخ الاحتياطية")
        btn_open_folder.setCursor(Qt.PointingHandCursor)
        btn_open_folder.setFixedHeight(34)
        btn_open_folder.setStyleSheet("background-color: #d97706; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 0 12px;")
        btn_open_folder.clicked.connect(self._open_backups_folder)

        btn_row2.addWidget(btn_create_backup)
        btn_row2.addWidget(btn_open_folder)
        b_lay.addLayout(btn_row2)
        layout.addWidget(grp_bak)

        # Results log area
        self.txt_log = QTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setPlaceholderText("سجل نتائج العمليات...")
        self.txt_log.setStyleSheet("background-color: #f8fafc; font-family: monospace; font-size: 8.5pt;")
        layout.addWidget(self.txt_log, 1)

        # Footer
        footer = QFrame(self)
        footer.setStyleSheet("QFrame { background-color: #f1f5f9; border-top: 1px solid #D9E3EF; border-radius: 4px; }")
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(8, 6, 8, 6)
        f_lay.addStretch(1)

        btn_close = QPushButton("إغلاق")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFixedHeight(32)
        btn_close.setStyleSheet("background-color: #475569; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 0 16px;")
        btn_close.clicked.connect(self.accept)
        f_lay.addWidget(btn_close)
        layout.addWidget(footer)

    def _run_integrity_check(self):
        try:
            with self.db.connection() as conn:
                cursor = conn.cursor()
                cursor.execute("PRAGMA integrity_check;")
                rows = [r[0] for r in cursor.fetchall()]
            if len(rows) == 1 and rows[0] == "ok":
                msg = "✅ فحص التكامل سليم: قاعدة البيانات خالية من أي أخطاء أو تلف (Integrity Check: OK)."
                self.txt_log.append(msg)
                QMessageBox.information(self, "فحص التكامل", msg)
            else:
                msg = f"⚠️ تقرير فحص التكامل:\n" + "\n".join(rows)
                self.txt_log.append(msg)
                QMessageBox.warning(self, "تنبيه فحص التكامل", msg)
        except Exception as e:
            err = f"❌ خطأ أثناء فحص التكامل: {str(e)}"
            self.txt_log.append(err)
            QMessageBox.critical(self, "خطأ", err)

    def _run_vacuum(self):
        try:
            db_path = self.db.db_path
            old_size = os.path.getsize(db_path) if os.path.exists(db_path) else 0

            with self.db.connection() as conn:
                conn.execute("VACUUM;")
                conn.execute("ANALYZE;")

            new_size = os.path.getsize(db_path) if os.path.exists(db_path) else 0
            saved = max(0, old_size - new_size)
            msg = f"✅ تم ضغط وتحسين قاعدة البيانات وإعادة فهرسة الجداول بنجاح!\nالحجم السابق: {old_size / 1024:.1f} KB | الحجم الحالي: {new_size / 1024:.1f} KB (تم تحرير {saved / 1024:.1f} KB)"
            self.txt_log.append(msg)
            QMessageBox.information(self, "تم التحسين والضغط", msg)
        except Exception as e:
            err = f"❌ خطأ أثناء ضغط قاعدة البيانات: {str(e)}"
            self.txt_log.append(err)
            QMessageBox.critical(self, "خطأ", err)

    def _create_backup(self):
        if self.settings_view and hasattr(self.settings_view, "create_backup"):
            self.settings_view.create_backup()
        else:
            try:
                backup_dir = os.path.join(os.path.dirname(self.db.db_path), "backups")
                os.makedirs(backup_dir, exist_ok=True)
                path = self.db.backup(backup_dir)
                self.txt_log.append(f"✅ تم إنشاء نسخة احتياطية في: {path}")
                QMessageBox.information(self, "تم النسخ الاحتياطي", f"تم إنشاء نسخة احتياطية بنجاح في:\n{path}")
            except Exception as e:
                QMessageBox.critical(self, "خطأ", str(e))

    def _open_backups_folder(self):
        backup_dir = os.path.join(os.path.dirname(self.db.db_path), "backups")
        os.makedirs(backup_dir, exist_ok=True)
        try:
            os.startfile(backup_dir)
            self.txt_log.append(f"📂 تم فتح مجلد النسخ الاحتياطية: {backup_dir}")
        except Exception as e:
            QMessageBox.warning(self, "تنبيه", f"تعذر فتح المجلد تلقائياً:\n{str(e)}")
