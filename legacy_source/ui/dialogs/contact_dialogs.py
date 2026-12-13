"""
Customer and Supplier Add / Edit Dialogs
Provides dedicated Arabic RTL form dialogs matching ProductDialog with responsive scroll areas
and pinned bottom action bars (إضافة / حفظ and إلغاء).
"""
from __future__ import annotations
from PySide2.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLineEdit,
    QDoubleSpinBox, QTextEdit, QPushButton, QLabel, QGroupBox,
    QMessageBox, QWidget, QScrollArea, QFrame, QApplication,
    QComboBox, QDateEdit
)
from PySide2.QtCore import Qt, QDate
from database.repositories.finance_repos import CustomerRepository, SupplierRepository, ExpenseRepository


class CustomerDialog(QDialog):
    def __init__(self, customer_data: dict = None, parent=None):
        super().__init__(parent)
        self.customer_data = customer_data
        self.is_edit = customer_data is not None
        self.saved_customer_id = None
        self._is_saving = False
        self.repo = CustomerRepository()

        self.setWindowTitle("تعديل بيانات العميل" if self.is_edit else "إضافة عميل جديد")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setModal(True)

        self._build_ui()
        self._apply_responsive_size()

        if self.is_edit:
            self._populate_data()
        else:
            self._generate_default_code()

    def _apply_responsive_size(self):
        self.setMinimumSize(520, 390)
        screen = self.screen() or QApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            target_w = min(640, max(520, int(avail.width() * 0.60)))
            target_h = min(500, max(390, int(avail.height() * 0.76)))
            self.resize(target_w, target_h)
        else:
            self.resize(620, 480)

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(8)

        # 1. Header Banner
        header_text = (
            "إضافة عميل جديد"
            if not self.is_edit
            else f"تعديل بيانات العميل: {self.customer_data.get('name', '')}"
        )
        header = QLabel(header_text)
        header.setStyleSheet("""
            background-color: #1685E5;
            color: #ffffff;
            font-size: 10.5pt;
            font-weight: bold;
            padding: 7px 12px;
            border-radius: 4px;
        """)
        main_layout.addWidget(header)

        # 2. Scrollable Form Area
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.NoFrame)

        scroll_content = QWidget()
        form_container = QVBoxLayout(scroll_content)
        form_container.setContentsMargins(4, 4, 4, 4)
        form_container.setSpacing(8)

        grp_info = QGroupBox("البيانات الأساسية للعميل")
        grid = QGridLayout(grp_info)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        self.inp_code = QLineEdit()
        self.inp_code.setPlaceholderText("مثال: CUST-006 (تلقائي)")

        self.inp_name = QLineEdit()
        self.inp_name.setPlaceholderText("اسم العميل أو المؤسسة *")

        self.inp_phone = QLineEdit()
        self.inp_phone.setPlaceholderText("رقم الهاتف المحمول أو الأرضي")

        self.inp_address = QLineEdit()
        self.inp_address.setPlaceholderText("العنوان / المدينة / المنطقة")

        self.spn_balance = QDoubleSpinBox()
        self.spn_balance.setRange(-1000000.0, 10000000.0)
        self.spn_balance.setDecimals(2)
        self.spn_balance.setSuffix(" ج.م")
        self.spn_balance.setStyleSheet("background-color: #fbf1b1; font-weight: bold;")

        self.lbl_customer_name = QLabel("اسم العميل *:")
        grid.addWidget(self.lbl_customer_name, 0, 0)
        grid.addWidget(self.inp_name, 0, 1, 1, 3)

        grid.addWidget(QLabel("كود العميل:"), 1, 0)
        grid.addWidget(self.inp_code, 1, 1)
        grid.addWidget(QLabel("رقم الهاتف:"), 1, 2)
        grid.addWidget(self.inp_phone, 1, 3)

        grid.addWidget(QLabel("العنوان:"), 2, 0)
        grid.addWidget(self.inp_address, 2, 1, 1, 3)

        bal_lbl = "الرصيد الحالي (مدين):" if self.is_edit else "الرصيد الافتتاحي (مدين):"
        grid.addWidget(QLabel(bal_lbl), 3, 0)
        grid.addWidget(self.spn_balance, 3, 1, 1, 3)

        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        form_container.addWidget(grp_info)

        grp_notes = QGroupBox("ملاحظات إضافية (شروط التعامل / الائتمان / تفاصيل إضافية)")
        v_notes = QVBoxLayout(grp_notes)
        v_notes.setContentsMargins(8, 6, 8, 6)
        self.txt_notes = QTextEdit()
        self.txt_notes.setMaximumHeight(65)
        self.txt_notes.setPlaceholderText("اختياري - ملاحظات عن العميل أو شروط الدفع أو الحد الائتماني...")
        v_notes.addWidget(self.txt_notes)
        form_container.addWidget(grp_notes)

        form_container.addStretch(1)
        self.scroll_area.setWidget(scroll_content)
        main_layout.addWidget(self.scroll_area, 1)

        # 3. Pinned Bottom Action Bar
        self.footer_frame = QFrame()
        self.footer_frame.setStyleSheet("""
            QFrame {
                background-color: #e6ecf5;
                border-top: 1px solid #b8c4d4;
                border-radius: 4px;
            }
        """)
        btn_layout = QHBoxLayout(self.footer_frame)
        btn_layout.setContentsMargins(10, 6, 10, 6)
        btn_layout.setSpacing(10)

        lbl_req = QLabel("* اسم العميل حقل مطلوب")
        lbl_req.setStyleSheet("color: #445566; font-size: 8.5pt; border: none;")
        btn_layout.addWidget(lbl_req)
        btn_layout.addStretch(1)

        save_label = "حفظ التعديلات" if self.is_edit else "إضافة العميل وحفظ"
        self.btn_save = QPushButton(save_label)
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setMinimumSize(140, 34)
        self.btn_save.setDefault(True)
        self.btn_save.setStyleSheet("""
            QPushButton {
                background-color: #20B96B;
                color: #ffffff;
                font-weight: bold;
                font-size: 9.5pt;
                border-radius: 4px;
                padding: 4px 14px;
            }
            QPushButton:hover { background-color: #1AA05C; }
        """)
        self.btn_save.clicked.connect(self._on_save)

        self.btn_cancel = QPushButton("إلغاء")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setMinimumSize(100, 34)
        self.btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #E94B5A;
                color: #ffffff;
                font-weight: bold;
                font-size: 9.5pt;
                border-radius: 4px;
                padding: 4px 12px;
            }
            QPushButton:hover { background-color: #D43C4B; }
        """)
        self.btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(self.btn_save)
        btn_layout.addWidget(self.btn_cancel)
        main_layout.addWidget(self.footer_frame, 0)

    def _generate_default_code(self):
        code = self.repo.generate_next_code()
        existing = {c.get("code") for c in self.repo.get_customers()}
        idx = len(existing) + 1
        while code in existing:
            idx += 1
            code = f"CUST-{idx:03d}"
        self.inp_code.setText(code)

    def _populate_data(self):
        d = self.customer_data
        self.inp_code.setText(d.get("code") or "")
        self.inp_name.setText(d.get("name") or "")
        self.inp_phone.setText(d.get("phone") or "")
        self.inp_address.setText(d.get("address") or "")
        self.spn_balance.setValue(float(d.get("balance", 0.0)))
        self.txt_notes.setPlainText(d.get("notes") or "")

    def _on_save(self):
        if self._is_saving:
            return
        name = self.inp_name.text().strip()
        if not name:
            QMessageBox.warning(self, "بيانات ناقصة", "يرجى إدخال اسم العميل.")
            self.inp_name.setFocus()
            return

        code = self.inp_code.text().strip() or self.repo.generate_next_code()
        phone = self.inp_phone.text().strip()
        address = self.inp_address.text().strip()
        balance = self.spn_balance.value()
        notes = self.txt_notes.toPlainText().strip()

        self._is_saving = True
        self.btn_save.setEnabled(False)
        try:
            if self.is_edit:
                self.repo.update_customer(
                    self.customer_data["id"],
                    name=name,
                    phone=phone,
                    address=address,
                    notes=notes,
                    code=code,
                    balance=balance,
                )
                self.saved_customer_id = self.customer_data["id"]
            else:
                new_id = self.repo.add_customer(
                    code=code,
                    name=name,
                    phone=phone,
                    address=address,
                    initial_balance=balance,
                    notes=notes,
                )
                self.saved_customer_id = new_id
            self.accept()
        except Exception as e:
            err = str(e)
            if "UNIQUE constraint failed" in err:
                QMessageBox.warning(self, "تكرار كود العميل", "كود العميل المدخل مستخدم بالفعل لعميل آخر. يرجى تغييره.")
            else:
                QMessageBox.critical(self, "خطأ في الحفظ", f"تعذر حفظ بيانات العميل:\n{err}")
        finally:
            self._is_saving = False
            self.btn_save.setEnabled(True)


class SupplierDialog(QDialog):
    def __init__(self, supplier_data: dict = None, parent=None):
        super().__init__(parent)
        self.supplier_data = supplier_data
        self.is_edit = supplier_data is not None
        self.saved_supplier_id = None
        self._is_saving = False
        self.repo = SupplierRepository()

        self.setWindowTitle("تعديل بيانات المورد / الشركة" if self.is_edit else "إضافة مورد / شركة توزيع جديدة")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setModal(True)

        self._build_ui()
        self._apply_responsive_size()

        if self.is_edit:
            self._populate_data()
        else:
            self._generate_default_code()

    def _apply_responsive_size(self):
        self.setMinimumSize(520, 400)
        screen = self.screen() or QApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            target_w = min(640, max(520, int(avail.width() * 0.60)))
            target_h = min(520, max(400, int(avail.height() * 0.78)))
            self.resize(target_w, target_h)
        else:
            self.resize(620, 500)

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(8)

        # 1. Header Banner
        header_text = (
            "إضافة مورد / شركة توزيع جديدة"
            if not self.is_edit
            else f"تعديل بيانات المورد: {self.supplier_data.get('name', '')}"
        )
        header = QLabel(header_text)
        header.setStyleSheet("""
            background-color: #1685E5;
            color: #ffffff;
            font-size: 10.5pt;
            font-weight: bold;
            padding: 7px 12px;
            border-radius: 4px;
        """)
        main_layout.addWidget(header)

        # 2. Scrollable Form Area
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.NoFrame)

        scroll_content = QWidget()
        form_container = QVBoxLayout(scroll_content)
        form_container.setContentsMargins(4, 4, 4, 4)
        form_container.setSpacing(8)

        grp_info = QGroupBox("البيانات الأساسية للمورد / شركة التوزيع")
        grid = QGridLayout(grp_info)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        self.inp_code = QLineEdit()
        self.inp_code.setPlaceholderText("مثال: SUP-005 (تلقائي)")

        self.inp_name = QLineEdit()
        self.inp_name.setPlaceholderText("اسم شركة التوزيع أو المورد أو المندوب *")

        self.inp_company = QLineEdit()
        self.inp_company.setPlaceholderText("الشركة الأم أو التوكيلات (مثال: سينجنتا، شورى، كفر الزيات)")

        self.inp_phone = QLineEdit()
        self.inp_phone.setPlaceholderText("رقم الهاتف أو مسؤول المبيعات")

        self.inp_address = QLineEdit()
        self.inp_address.setPlaceholderText("عنوان المقر أو المخزن الرئيسي")

        self.spn_balance = QDoubleSpinBox()
        self.spn_balance.setRange(-1000000.0, 10000000.0)
        self.spn_balance.setDecimals(2)
        self.spn_balance.setSuffix(" ج.م")
        self.spn_balance.setStyleSheet("background-color: #fbf1b1; font-weight: bold;")

        grid.addWidget(QLabel("اسم المورد / الشركة *:"), 0, 0)
        grid.addWidget(self.inp_name, 0, 1, 1, 3)

        grid.addWidget(QLabel("كود المورد:"), 1, 0)
        grid.addWidget(self.inp_code, 1, 1)
        grid.addWidget(QLabel("رقم الهاتف:"), 1, 2)
        grid.addWidget(self.inp_phone, 1, 3)

        grid.addWidget(QLabel("التوكيلات / الشركة:"), 2, 0)
        grid.addWidget(self.inp_company, 2, 1, 1, 3)

        grid.addWidget(QLabel("العنوان / المقر:"), 3, 0)
        grid.addWidget(self.inp_address, 3, 1, 1, 3)

        bal_lbl = "الرصيد المستحق للمورد:" if self.is_edit else "الرصيد الافتتاحي للمورد:"
        grid.addWidget(QLabel(bal_lbl), 4, 0)
        grid.addWidget(self.spn_balance, 4, 1, 1, 3)

        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        form_container.addWidget(grp_info)

        grp_notes = QGroupBox("ملاحظات إضافية (مواعيد التوريد / شروط الدفع / أرقام الحسابات)")
        v_notes = QVBoxLayout(grp_notes)
        v_notes.setContentsMargins(8, 6, 8, 6)
        self.txt_notes = QTextEdit()
        self.txt_notes.setMaximumHeight(65)
        self.txt_notes.setPlaceholderText("اختياري - ملاحظات التوريد والخصومات المتفق عليها...")
        v_notes.addWidget(self.txt_notes)
        form_container.addWidget(grp_notes)

        form_container.addStretch(1)
        self.scroll_area.setWidget(scroll_content)
        main_layout.addWidget(self.scroll_area, 1)

        # 3. Pinned Bottom Action Bar
        self.footer_frame = QFrame()
        self.footer_frame.setStyleSheet("""
            QFrame {
                background-color: #e6ecf5;
                border-top: 1px solid #b8c4d4;
                border-radius: 4px;
            }
        """)
        btn_layout = QHBoxLayout(self.footer_frame)
        btn_layout.setContentsMargins(10, 6, 10, 6)
        btn_layout.setSpacing(10)

        lbl_req = QLabel("* اسم المورد حقل مطلوب")
        lbl_req.setStyleSheet("color: #445566; font-size: 8.5pt; border: none;")
        btn_layout.addWidget(lbl_req)
        btn_layout.addStretch(1)

        save_label = "حفظ التعديلات" if self.is_edit else "إضافة المورد وحفظ"
        self.btn_save = QPushButton(save_label)
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setMinimumSize(140, 34)
        self.btn_save.setDefault(True)
        self.btn_save.setStyleSheet("""
            QPushButton {
                background-color: #20B96B;
                color: #ffffff;
                font-weight: bold;
                font-size: 9.5pt;
                border-radius: 4px;
                padding: 4px 14px;
            }
            QPushButton:hover { background-color: #1AA05C; }
        """)
        self.btn_save.clicked.connect(self._on_save)

        self.btn_cancel = QPushButton("إلغاء")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setMinimumSize(100, 34)
        self.btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #E94B5A;
                color: #ffffff;
                font-weight: bold;
                font-size: 9.5pt;
                border-radius: 4px;
                padding: 4px 12px;
            }
            QPushButton:hover { background-color: #D43C4B; }
        """)
        self.btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(self.btn_save)
        btn_layout.addWidget(self.btn_cancel)
        main_layout.addWidget(self.footer_frame, 0)

    def _generate_default_code(self):
        code = self.repo.generate_next_code()
        existing = {s.get("code") for s in self.repo.get_suppliers()}
        idx = len(existing) + 1
        while code in existing:
            idx += 1
            code = f"SUP-{idx:03d}"
        self.inp_code.setText(code)

    def _populate_data(self):
        d = self.supplier_data
        self.inp_code.setText(d.get("code") or "")
        self.inp_name.setText(d.get("name") or "")
        self.inp_company.setText(d.get("company") or "")
        self.inp_phone.setText(d.get("phone") or "")
        self.inp_address.setText(d.get("address") or "")
        self.spn_balance.setValue(float(d.get("balance", 0.0)))
        self.txt_notes.setPlainText(d.get("notes") or "")

    def _on_save(self):
        if self._is_saving:
            return
        name = self.inp_name.text().strip()
        if not name:
            QMessageBox.warning(self, "بيانات ناقصة", "يرجى إدخال اسم المورد أو شركة التوزيع.")
            self.inp_name.setFocus()
            return

        code = self.inp_code.text().strip() or self.repo.generate_next_code()
        company = self.inp_company.text().strip()
        phone = self.inp_phone.text().strip()
        address = self.inp_address.text().strip()
        balance = self.spn_balance.value()
        notes = self.txt_notes.toPlainText().strip()

        self._is_saving = True
        self.btn_save.setEnabled(False)
        try:
            if self.is_edit:
                self.repo.update_supplier(
                    self.supplier_data["id"],
                    name=name,
                    phone=phone,
                    address=address,
                    company=company,
                    notes=notes,
                    code=code,
                    balance=balance,
                )
                self.saved_supplier_id = self.supplier_data["id"]
            else:
                new_id = self.repo.add_supplier(
                    code=code,
                    name=name,
                    phone=phone,
                    address=address,
                    company=company,
                    initial_balance=balance,
                    notes=notes,
                )
                self.saved_supplier_id = new_id
            self.accept()
        except Exception as e:
            err = str(e)
            if "UNIQUE constraint failed" in err:
                QMessageBox.warning(self, "تكرار كود المورد", "كود المورد المدخل مستخدم بالفعل لمورد آخر. يرجى تغييره.")
            else:
                QMessageBox.critical(self, "خطأ في الحفظ", f"تعذر حفظ بيانات المورد:\n{err}")
        finally:
            self._is_saving = False
            self.btn_save.setEnabled(True)


class ExpenseDialog(QDialog):
    """
    Dedicated Arabic RTL dialog for recording a new business expense.
    Allows selecting an existing expense category or creating a new expense category on the fly
    (kept separate from agricultural product categories), entering date, details, amount,
    payment method, and optional notes.
    """
    NEW_CATEGORY_TOKEN = "__NEW_EXPENSE_CATEGORY__"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.repo = ExpenseRepository()
        self.saved_expense_id = None
        self._is_saving = False

        self.setWindowTitle("تسجيل مصروف تشغيلي جديد")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setModal(True)

        self._build_ui()
        self._apply_responsive_size()
        self._reload_categories()

    def _apply_responsive_size(self):
        self.setMinimumSize(540, 430)
        screen = self.screen() or QApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            target_w = min(680, max(540, int(avail.width() * 0.62)))
            target_h = min(540, max(430, int(avail.height() * 0.80)))
            self.resize(target_w, target_h)
        else:
            self.resize(660, 520)

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(8)

        # 1. Header Banner
        header = QLabel("تسجيل مصروف جديد (المصروفات التشغيلية والإدارية)")
        header.setStyleSheet("""
            background-color: #1685E5;
            color: #ffffff;
            font-size: 10.5pt;
            font-weight: bold;
            padding: 7px 12px;
            border-radius: 4px;
        """)
        main_layout.addWidget(header)

        # 2. Scrollable Form Area
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.NoFrame)

        scroll_content = QWidget()
        form_container = QVBoxLayout(scroll_content)
        form_container.setContentsMargins(4, 4, 4, 4)
        form_container.setSpacing(8)

        grp_info = QGroupBox("بيانات المصروف")
        grid = QGridLayout(grp_info)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        self.dt_date = QDateEdit()
        self.dt_date.setCalendarPopup(True)
        self.dt_date.setDisplayFormat("yyyy-MM-dd")
        self.dt_date.setDate(QDate.currentDate())

        self.cmb_payment_method = QComboBox()
        self.cmb_payment_method.addItems([
            "نقدي - الخزينة",
            "تحويل بنكي",
            "محفظة إلكترونية",
            "شيك"
        ])

        self.cmb_category = QComboBox()
        self.cmb_category.currentIndexChanged.connect(self._on_category_selection_changed)

        self.inp_custom_category = QLineEdit()
        self.inp_custom_category.setPlaceholderText("اكتب اسم تصنيف مصروف جديد هنا (مثال: صيانة، ضرائب، مستلزمات تغليف)...")

        self.btn_add_category = QPushButton("➕ إضافة التصنيف")
        self.btn_add_category.setCursor(Qt.PointingHandCursor)
        self.btn_add_category.setStyleSheet("""
            QPushButton {
                background-color: #1685E5;
                color: #ffffff;
                font-weight: bold;
                font-size: 8.5pt;
                border-radius: 4px;
                padding: 4px 10px;
                border: none;
            }
            QPushButton:hover { background-color: #0955a3; }
        """)
        self.btn_add_category.clicked.connect(self.add_new_category_inline)

        new_cat_row = QWidget()
        new_cat_lay = QHBoxLayout(new_cat_row)
        new_cat_lay.setContentsMargins(0, 0, 0, 0)
        new_cat_lay.setSpacing(6)
        new_cat_lay.addWidget(self.inp_custom_category, 1)
        new_cat_lay.addWidget(self.btn_add_category, 0)
        self.new_cat_row = new_cat_row

        self.inp_title = QLineEdit()
        self.inp_title.setPlaceholderText("بيان المصروف بالتفصيل (مثال: فاتورة كهرباء شهر أكتوبر / نقل بضاعة) *")

        self.spn_amount = QDoubleSpinBox()
        self.spn_amount.setRange(0.0, 10000000.0)
        self.spn_amount.setDecimals(2)
        self.spn_amount.setValue(0.0)
        self.spn_amount.setSuffix(" ج.م")
        self.spn_amount.setStyleSheet("background-color: #fbf1b1; font-weight: bold;")

        grid.addWidget(QLabel("تاريخ المصروف *:"), 0, 0)
        grid.addWidget(self.dt_date, 0, 1)
        grid.addWidget(QLabel("طريقة الدفع *:"), 0, 2)
        grid.addWidget(self.cmb_payment_method, 0, 3)

        grid.addWidget(QLabel("تصنيف المصروف *:"), 1, 0)
        grid.addWidget(self.cmb_category, 1, 1, 1, 3)

        grid.addWidget(QLabel("تصنيف جديد (اختياري):"), 2, 0)
        grid.addWidget(self.new_cat_row, 2, 1, 1, 3)

        grid.addWidget(QLabel("بيان / تفاصيل المصروف *:"), 3, 0)
        grid.addWidget(self.inp_title, 3, 1, 1, 3)

        grid.addWidget(QLabel("مبلغ المصروف (جنيه) *:"), 4, 0)
        grid.addWidget(self.spn_amount, 4, 1, 1, 3)

        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        form_container.addWidget(grp_info)

        grp_notes = QGroupBox("ملاحظات إضافية (اختياري)")
        v_notes = QVBoxLayout(grp_notes)
        v_notes.setContentsMargins(8, 6, 8, 6)
        self.txt_notes = QTextEdit()
        self.txt_notes.setMaximumHeight(65)
        self.txt_notes.setPlaceholderText("أي ملاحظات إضافية أو رقم إيصال أو اسم المستلم...")
        v_notes.addWidget(self.txt_notes)
        form_container.addWidget(grp_notes)

        form_container.addStretch(1)
        self.scroll_area.setWidget(scroll_content)
        main_layout.addWidget(self.scroll_area, 1)

        # 3. Pinned Bottom Action Bar
        self.footer_frame = QFrame()
        self.footer_frame.setStyleSheet("""
            QFrame {
                background-color: #e6ecf5;
                border-top: 1px solid #b8c4d4;
                border-radius: 4px;
            }
        """)
        btn_layout = QHBoxLayout(self.footer_frame)
        btn_layout.setContentsMargins(10, 6, 10, 6)
        btn_layout.setSpacing(10)

        lbl_req = QLabel("* الحقول المميزة بنجمة مطلوبة")
        lbl_req.setStyleSheet("color: #445566; font-size: 8.5pt; border: none;")
        btn_layout.addWidget(lbl_req)
        btn_layout.addStretch(1)

        self.btn_save = QPushButton("حفظ المصروف")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setMinimumSize(140, 34)
        self.btn_save.setDefault(True)
        self.btn_save.setStyleSheet("""
            QPushButton {
                background-color: #20B96B;
                color: #ffffff;
                font-weight: bold;
                font-size: 9.5pt;
                border-radius: 4px;
                padding: 4px 14px;
            }
            QPushButton:hover { background-color: #1AA05C; }
        """)
        self.btn_save.clicked.connect(self._on_save)

        self.btn_cancel = QPushButton("إلغاء")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setMinimumSize(100, 34)
        self.btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #E94B5A;
                color: #ffffff;
                font-weight: bold;
                font-size: 9.5pt;
                border-radius: 4px;
                padding: 4px 12px;
            }
            QPushButton:hover { background-color: #D43C4B; }
        """)
        self.btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(self.btn_save)
        btn_layout.addWidget(self.btn_cancel)
        main_layout.addWidget(self.footer_frame, 0)

    def _reload_categories(self, select_name: str = None):
        self.cmb_category.blockSignals(True)
        self.cmb_category.clear()
        cats = self.repo.get_expense_categories()
        for c in cats:
            self.cmb_category.addItem(c, c)
        self.cmb_category.addItem("➕ تصنيف مصروف جديد...", self.NEW_CATEGORY_TOKEN)

        if select_name:
            idx = self.cmb_category.findData(select_name)
            if idx >= 0:
                self.cmb_category.setCurrentIndex(idx)
        elif self.cmb_category.count() > 1:
            self.cmb_category.setCurrentIndex(0)
        self.cmb_category.blockSignals(False)

    def _on_category_selection_changed(self):
        if self.cmb_category.currentData() == self.NEW_CATEGORY_TOKEN:
            self.inp_custom_category.setFocus()

    def add_new_category_inline(self):
        new_cat = self.inp_custom_category.text().strip()
        if not new_cat:
            QMessageBox.warning(self, "تنبيه", "يرجى كتابة اسم تصنيف المصروف الجديد أولاً.")
            self.inp_custom_category.setFocus()
            return
        try:
            self.repo.add_expense_category(new_cat, strict=True)
        except ValueError as e:
            err = str(e)
            if "موجود بالفعل" in err:
                # Select the existing one smoothly
                self._reload_categories(select_name=new_cat)
                self.inp_custom_category.clear()
                return
            QMessageBox.warning(self, "تنبيه", err)
            return
        self._reload_categories(select_name=new_cat)
        self.inp_custom_category.clear()

    def _on_save(self):
        if self._is_saving:
            return

        custom_cat = self.inp_custom_category.text().strip()
        selected_data = self.cmb_category.currentData()
        if custom_cat:
            category = custom_cat
        elif selected_data and selected_data != self.NEW_CATEGORY_TOKEN:
            category = str(selected_data).strip()
        else:
            category = ""

        if not category:
            QMessageBox.warning(self, "بيانات ناقصة", "يرجى اختيار تصنيف المصروف أو كتابة تصنيف جديد.")
            self.inp_custom_category.setFocus()
            return

        title = self.inp_title.text().strip()
        if not title:
            QMessageBox.warning(self, "بيانات ناقصة", "يرجى إدخال بيان / تفاصيل المصروف.")
            self.inp_title.setFocus()
            return

        amount = float(self.spn_amount.value())
        if amount <= 0:
            QMessageBox.warning(self, "قيمة غير صالحة", "يرجى إدخال مبلغ مصروف أكبر من الصفر.")
            self.spn_amount.setFocus()
            return

        exp_date = self.dt_date.date().toString("yyyy-MM-dd")
        payment_method = self.cmb_payment_method.currentText().strip()
        notes = self.txt_notes.toPlainText().strip()

        self._is_saving = True
        self.btn_save.setEnabled(False)
        try:
            self.saved_expense_id = self.repo.add_expense(
                category=category,
                title=title,
                amount=amount,
                date=exp_date,
                notes=notes,
                payment_method=payment_method,
            )
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "خطأ في الحفظ", f"تعذر حفظ المصروف:\n{str(e)}")
        finally:
            self._is_saving = False
            self.btn_save.setEnabled(True)

