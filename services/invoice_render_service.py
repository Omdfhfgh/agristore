"""
Invoice Rendering Service for AgriStore (المخزن)
Separates business data from HTML/CSS presentation layer.
Generates pixel-perfect, self-contained Arabic RTL A4 documents
for sales invoices, purchase invoices, and account statements.
"""
import os
import sys
import re
import html
from datetime import datetime
from utils.date_format import fmt_date
from database.db_manager import DatabaseManager
from utils.icon_loader import format_number
from services.invoice_balance_service import (
    GRAND_TOTAL_LABEL,
    PREVIOUS_BALANCE_LABEL,
    REMAINING_ON_CUSTOMER_LABEL,
    totals_with_previous,
)

try:
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        WEBENGINE_AVAILABLE = False
    else:
        from PySide6.QtWebEngineWidgets import QWebEngineView
        from PySide6.QtWebEngineCore import QWebEnginePage
        WEBENGINE_AVAILABLE = True
except Exception:
    WEBENGINE_AVAILABLE = False


def fmt_currency(val) -> str:
    """
    Formats monetary amounts cleanly:
    - If fractional value is zero (e.g. 6000.00 or 0.00), strips decimals -> '6,000' or '0'.
    - If non-zero fractional digits exist (e.g. 6000.50), formats with 2 decimals -> '6,000.50'.
    """
    try:
        if val is None or val == "":
            return "0"
        v = float(val)
        v_round = round(v, 2)
        if abs(v_round - round(v_round)) < 1e-4:
            return f"{int(round(v_round)):,}"
        return f"{v_round:,.2f}"
    except (ValueError, TypeError):
        return str(val)


class InvoiceRenderService:
    DEFAULT_QR_DATA_URI = (
        "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAGQAAABkAQMAAABKLAcXAAAABlBMVEX///8AAABVwtN+"
        "AAAAg0lEQVQ4y2P4jwQY4vBwYHhY/wDEn2A00yEGBoYDB0D8//8/A8P//0A2yPABkGIEsYE8xLGBjH+A/EFgY2A4"
        "8B/I/gdmg8TBtB1IowtAaTAbpDaYTS8BsoH+A/mFwIbD/ANkg+w/8Aco+Q/IfmD/B6YByH9ANsg1DAP/gdlgw8Fs"
        "EABn3009Kq2eYAAAAABJRU5ErkJggg=="
    )

    def __init__(self):
        self.db = DatabaseManager.get_instance()
        if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
            self.base_dir = sys._MEIPASS
        else:
            self.base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.template_dir = os.path.join(self.base_dir, "templates", "invoices")
        self.css_path = os.path.join(self.template_dir, "invoice_style.css")
        self.html_path = os.path.join(self.template_dir, "invoice_template.html")
        self._cached_css = None
        self._cached_template = None

    def _get_css(self) -> str:
        if self._cached_css is None:
            if os.path.exists(self.css_path):
                with open(self.css_path, "r", encoding="utf-8") as f:
                    self._cached_css = f.read()
            else:
                self._cached_css = self._fallback_css()
        return self._cached_css

    def _get_template(self) -> str:
        if self._cached_template is None:
            if os.path.exists(self.html_path):
                with open(self.html_path, "r", encoding="utf-8") as f:
                    self._cached_template = f.read()
            else:
                self._cached_template = self._fallback_template()
        return self._cached_template

    def _extract_time_str(self, inv: dict) -> str:
        raw_time = inv.get("display_time") or inv.get("invoice_time") or inv.get("time") or ""
        if raw_time and str(raw_time).strip():
            return str(raw_time).strip()

        created_at = inv.get("created_at") or ""
        if created_at and str(created_at).strip():
            s = str(created_at).strip()
            # Match YYYY-MM-DD HH:MM:SS
            match = re.search(r"(\d{2}:\d{2}(?::\d{2})?)", s)
            if match:
                return match.group(1)

        return "-"

    def render_sales_invoice(self, inv: dict) -> str:
        """
        Renders a sales invoice using historical recorded data and the user's
        official HTML/CSS template design.
        """
        shop_name = (self.db.get_setting("shop_name", "") or "").strip() or "مؤسسة الشفاء"
        shop_desc = (self.db.get_setting("shop_desc", "") or "").strip()
        if shop_desc == "للمبيدات والأسمدة والمستلزمات الزراعية":
            shop_desc = ""
        shop_phone = (self.db.get_setting("phone", "") or self.db.get_setting("shop_phone", "") or "").strip() or "01098765432"
        shop_address = (self.db.get_setting("address", "") or self.db.get_setting("shop_address", "") or "").strip() or "كفر الشيخ - طريق المحلة الكبرى"
        shop_email = (self.db.get_setting("email", "") or "").strip()
        shop_website = (self.db.get_setting("website", "") or "").strip()
        footer_tagline = (self.db.get_setting("footer_tagline", "") or "").strip() or "جودة في الخدمة .. وشريك دائم في نجاحك"
        print_attribution = (self.db.get_setting("print_attribution", "") or "").strip() or "تم الطباعة بواسطة نظام المخازن"
        footer_note = (self.db.get_setting("invoice_footer", "") or "").strip() or "شكراً لتعاملكم معنا"

        inv_num = inv.get("invoice_number", "-")
        inv_date = inv.get("date", "-")
        inv_time = self._extract_time_str(inv)
        cust_name = inv.get("display_customer_name") or inv.get("customer_name") or "عميل نقدي"
        cust_phone = inv.get("customer_phone") or "-"
        cust_address = inv.get("customer_address") or "-"
        cust_tax = inv.get("customer_tax_number") or inv.get("tax_number") or "-"
        subtotal = float(inv.get("display_subtotal", inv.get("subtotal") or 0.0) or 0.0)
        discount = float(inv.get("display_discount", inv.get("discount") or 0.0) or 0.0)
        total = float(inv.get("display_total", inv.get("total") or (subtotal - discount)) or 0.0)
        paid = float(inv.get("display_paid_amount", inv.get("paid_amount") or 0.0) or 0.0)
        remaining = float(inv.get("display_remaining_amount", inv.get("remaining_amount", total - paid)) or 0.0)

        pay_type = inv.get("payment_type") or "نقدي"

        # Status and Payment Arabic mapping
        status_map = {
            "paid": "مدفوعة",
            "completed": "مكتملة",
            "unpaid": "غير مدفوعة",
            "pending": "معلقة",
            "partial": "مدفوعة جزئياً",
            "partially_paid": "مدفوعة جزئياً",
            "returned": "مرتجعة",
            "partially_returned": "مرتجعة جزئياً",
            "cancelled": "ملغاة",
            "draft": "مسودة",
        }
        raw_status = str(inv.get("status") or "").strip().lower()
        ret_tot = float(inv.get("returned_total") or 0.0)
        has_returns = bool(ret_tot > 0.001)
        if raw_status in status_map:
            status_badge = status_map[raw_status]
        elif raw_status:
            status_badge = inv.get("status")
        else:
            if has_returns and total <= 0.001:
                status_badge = "مرتجعة"
            elif has_returns and remaining <= 0.001:
                status_badge = "مرتجعة جزئياً"
            elif remaining <= 0.001:
                status_badge = "مدفوعة"
            elif paid <= 0.001:
                status_badge = "غير مدفوعة"
            else:
                status_badge = "مدفوعة جزئياً"

        payment_map = {
            "cash": "نقدي",
            "credit": "آجل",
            "partial": "دفع جزئي",
            "bank": "تحويل بنكي",
            "card": "بطاقة بنكية",
            "cheque": "شيك",
        }
        raw_pay = str(pay_type).strip().lower()
        pay_type_display = payment_map.get(raw_pay, pay_type)
        if pay_type_display == "نقدي":
            inv_type_display = "بيع نقدي"
        elif pay_type_display == "آجل":
            inv_type_display = "بيع آجل"
        else:
            inv_type_display = f"بيع {pay_type_display}"

        rows_html = ""
        lines = inv.get("lines") or []
        for idx, item in enumerate(lines, start=1):
            name = item.get("product_name") or item.get("name") or "-"
            unit = item.get("unit_name") or "عبوة"
            sold_qty = float(item.get("quantity") or 0.0)
            price = float(item.get("unit_price") or 0.0)
            qty = float(item.get("display_quantity", sold_qty) or 0.0)
            line_tot = float(item.get("display_total_price", item.get("total_price") or (qty * price)) or 0.0)
            line_disc = float(item.get("discount") or 0.0)

            ret_q = float(item.get("returned_quantity") or 0.0)
            if ret_q > 0:
                qty_str = (
                    f"{format_number(qty)} <span style='color:#d97706; font-size:8pt;'>"
                    f"(من {format_number(sold_qty)}، مرتجع {format_number(ret_q)})</span>"
                )
            else:
                qty_str = format_number(qty)

            rows_html += f"""
                <tr>
                    <td class="col-num" style="white-space: nowrap !important; text-align: center;">{idx}</td>
                    <td class="col-name" style="text-align: right; word-break: break-word; overflow-wrap: break-word;">{html.escape(name)}</td>
                    <td class="col-qty" style="white-space: nowrap !important; text-align: center;">{qty_str}</td>
                    <td class="col-price" style="white-space: nowrap !important; text-align: center;">{fmt_currency(price)}</td>
                    <td class="col-total" style="white-space: nowrap !important; text-align: center; font-weight: bold;">{fmt_currency(line_tot)}</td>
                </tr>
            """

        user_notes = (inv.get("notes") or "").strip() or "-"
        qr_image = inv.get("qr_image") or self.DEFAULT_QR_DATA_URI

        disc_pct = float(inv.get("discount_percent") or 0.0)
        if disc_pct <= 0.0 and subtotal > 0 and discount > 0:
            disc_pct = (discount / subtotal) * 100.0
        discount_percent_formatted = f"{disc_pct:.2f}%"

        has_discount = bool(discount > 0.001)
        if has_discount:
            if disc_pct > 0:
                pct_str = f"{disc_pct:.1f}%" if (disc_pct.is_integer() or round(disc_pct * 10, 1) == round(disc_pct * 10, 2)) else f"{disc_pct:.2f}%"
                discount_display = f"{pct_str} ({fmt_currency(discount)} ج.م)"
                discount_combined_display = f"نسبة الخصم: {pct_str} — قيمة الخصم: {fmt_currency(discount)} ج.م"
            else:
                discount_display = f"{fmt_currency(discount)} ج.م"
                discount_combined_display = f"قيمة الخصم: {fmt_currency(discount)} ج.م"
        else:
            discount_display = "0 ج.م"
            discount_combined_display = "0% (0 ج.م)"

        if discount > 0.001 and disc_pct > 0:
            discount_formatted = f"{fmt_currency(discount)} ({disc_pct:.1f}%)"
        else:
            discount_formatted = f"{fmt_currency(discount)}"

        # The old money the customer still owes from before this invoice. Same figures
        # as the thermal receipt, from services/invoice_balance_service.py.
        balance = totals_with_previous(inv)
        has_previous_balance = balance["show"]
        previous_balance_formatted = fmt_currency(balance["previous"])
        grand_total_formatted = fmt_currency(balance["grand_total"])

        rem_raw = float(remaining)
        has_remaining = bool(abs(rem_raw) > 0.001)
        if has_previous_balance:
            # With an old balance the last row is the customer's whole debt after this
            # invoice, not just this invoice's own share of it.
            owed = balance["remaining_on_customer"]
            has_remaining = bool(abs(owed) > 0.001)
            remaining_label = (
                REMAINING_ON_CUSTOMER_LABEL if owed > 0.001 else "رصيد دائن للعميل"
            )
            remaining_formatted = fmt_currency(abs(owed))
        elif rem_raw > 0.001:
            remaining_label = "المتبقي (آجل)"
            remaining_formatted = fmt_currency(abs(rem_raw))
        elif rem_raw < -0.001:
            remaining_label = "المتبقي (رصيد للعميل)"
            remaining_formatted = fmt_currency(abs(rem_raw))
        else:
            remaining_label = "المتبقي"
            remaining_formatted = fmt_currency(abs(rem_raw))

        ret_tot = float(inv.get("returned_total") or 0.0)
        has_returns = bool(ret_tot > 0.001)
        total_label = "صافي الفاتورة بعد المرتجعات" if has_returns else "صافي الفاتورة"

        context = {
            "css_content": self._get_css(),
            "invoice_title": "فاتورة بيع",
            "shop_name": html.escape(shop_name),
            "company_desc": html.escape(shop_desc),
            "shop_address": html.escape(shop_address),
            "shop_phone": html.escape(shop_phone),
            "shop_email": html.escape(shop_email),
            "shop_website": html.escape(shop_website),
            "invoice_number": html.escape(str(inv_num)),
            "invoice_date": html.escape(fmt_date(inv_date)),
            "invoice_time": html.escape(str(inv_time)),
            "party_section_title": "بيانات العميل",
            "party_label": "اسم العميل",
            "party_name_label": "اسم العميل",
            "party_name": html.escape(str(cust_name)),
            "party_phone": html.escape(str(cust_phone)),
            "party_address": html.escape(str(cust_address)),
            "party_tax_number": html.escape(str(cust_tax)),
            "invoice_type": html.escape(inv_type_display),
            "status_badge": html.escape(status_badge),
            "status_label": html.escape(status_badge),
            "payment_type": html.escape(str(pay_type_display)),
            "sales_rep": html.escape(str(inv.get("sales_rep") or "مدير النظام")),
            "invoice_notes": html.escape(user_notes),
            "rows_html": rows_html,
            "footer_note": html.escape(footer_note),
            "user_notes": html.escape(user_notes),
            "notes": html.escape(user_notes) if user_notes != "-" else "",
            "footer": html.escape(footer_note),
            "subtotal_formatted": fmt_currency(subtotal),
            "has_discount": has_discount,
            "discount_display": discount_display,
            "discount_combined_display": discount_combined_display,
            "discount_percent_formatted": discount_percent_formatted,
            "discount_formatted": discount_formatted,
            "total_formatted": fmt_currency(total),
            "paid_formatted": fmt_currency(paid),
            "has_remaining": has_remaining,
            "remaining_raw": rem_raw,
            "remaining_label": remaining_label,
            "remaining_formatted": remaining_formatted,
            "has_previous_balance": has_previous_balance,
            "previous_balance_label": PREVIOUS_BALANCE_LABEL,
            "previous_balance_formatted": previous_balance_formatted,
            "grand_total_label": GRAND_TOTAL_LABEL,
            "grand_total_formatted": grand_total_formatted,
            "has_returns": has_returns,
            "returned_total_raw": ret_tot,
            "returned_total_formatted": fmt_currency(ret_tot),
            "total_label": html.escape(total_label),
            "qr_image": qr_image,
            "footer_tagline": html.escape(footer_tagline),
            "print_attribution": html.escape(print_attribution),
        }

        return self._render_template(self._get_template(), context)

    def render_purchase_invoice(self, pur: dict) -> str:
        """
        Renders a supplier purchase invoice using historical recorded data.
        """
        shop_name = (self.db.get_setting("shop_name", "") or "").strip() or "مؤسسة الشفاء"
        shop_desc = (self.db.get_setting("shop_desc", "") or "").strip()
        if shop_desc == "للمبيدات والأسمدة والمستلزمات الزراعية":
            shop_desc = ""
        shop_phone = (self.db.get_setting("phone", "") or self.db.get_setting("shop_phone", "") or "").strip() or "01098765432"
        shop_address = (self.db.get_setting("address", "") or self.db.get_setting("shop_address", "") or "").strip() or "كفر الشيخ - طريق المحلة الكبرى"
        shop_email = (self.db.get_setting("email", "") or "").strip()
        shop_website = (self.db.get_setting("website", "") or "").strip()
        footer_tagline = (self.db.get_setting("footer_tagline", "") or "").strip() or "جودة في الخدمة .. وشريك دائم في نجاحك"
        print_attribution = (self.db.get_setting("print_attribution", "") or "").strip() or "تم الطباعة بواسطة نظام المخازن"
        footer_note = "سجل توريد بضاعة معتمد بالمخازن"

        pur_num = pur.get("invoice_number", "-")
        pur_date = pur.get("date", "-")
        pur_time = self._extract_time_str(pur)
        sup_name = pur.get("supplier_name") or "مورد عام"
        sup_phone = pur.get("supplier_phone") or "-"
        sup_address = pur.get("supplier_address") or "-"
        sup_tax = pur.get("supplier_tax_number") or "-"

        subtotal = float(pur.get("subtotal") or 0.0)
        discount = float(pur.get("discount") or 0.0)
        total = float(pur.get("total") or (subtotal - discount))
        paid = float(pur.get("paid_amount") or 0.0)
        remaining = float(pur.get("remaining_amount") or (total - paid))

        rows_html = ""
        lines = pur.get("lines") or []
        for idx, item in enumerate(lines, start=1):
            name = item.get("product_name") or item.get("name") or "-"
            unit = item.get("unit_name") or "عبوة"
            batch = item.get("batch_number") or ""
            exp = fmt_date(item.get("expiry_date"), "")
            qty = float(item.get("quantity") or 0.0)
            cost = float(item.get("unit_cost") or 0.0)
            line_tot = float(item.get("total_cost") or (qty * cost))

            if batch or exp:
                name_disp = f"{html.escape(name)} <span style='font-size:8pt; color:#64748b;'>({html.escape(str(batch))} | {html.escape(str(exp))})</span>"
            else:
                name_disp = html.escape(name)

            rows_html += f"""
                <tr>
                    <td class="col-num" style="white-space: nowrap !important; text-align: center;">{idx}</td>
                    <td class="col-name" style="text-align: right; word-break: break-word; overflow-wrap: break-word;">{name_disp}</td>
                    <td class="col-qty" style="white-space: nowrap !important; text-align: center;">{format_number(qty)}</td>
                    <td class="col-price" style="white-space: nowrap !important; text-align: center;">{fmt_currency(cost)}</td>
                    <td class="col-total" style="white-space: nowrap !important; text-align: center; font-weight: bold;">{fmt_currency(line_tot)}</td>
                </tr>
            """

        user_notes = (pur.get("notes") or "").strip() or "-"
        qr_image = pur.get("qr_image") or self.DEFAULT_QR_DATA_URI

        has_discount = bool(discount > 0.001)
        discount_display = f"{fmt_currency(discount)} ج.م" if has_discount else "0 ج.م"
        discount_combined_display = f"قيمة الخصم: {fmt_currency(discount)} ج.م" if has_discount else "0% (0 ج.م)"

        rem_raw = float(remaining)
        has_remaining = bool(abs(rem_raw) > 0.001)
        if rem_raw > 0.001:
            remaining_label = "المستحق للمورد"
        elif rem_raw < -0.001:
            remaining_label = "رصيد مقدم للمحل"
        else:
            remaining_label = "المتبقي"

        context = {
            "css_content": self._get_css(),
            "invoice_title": "فاتورة توريد ومشتريات",
            "shop_name": html.escape(shop_name),
            "company_desc": html.escape(shop_desc),
            "shop_address": html.escape(shop_address),
            "shop_phone": html.escape(shop_phone),
            "shop_email": html.escape(shop_email),
            "shop_website": html.escape(shop_website),
            "invoice_number": html.escape(str(pur_num)),
            "invoice_date": html.escape(fmt_date(pur_date)),
            "invoice_time": html.escape(str(pur_time)),
            "party_section_title": "بيانات المورد",
            "party_label": "اسم المورد",
            "party_name_label": "اسم المورد / الشركة",
            "party_name": html.escape(str(sup_name)),
            "party_phone": html.escape(str(sup_phone)),
            "party_address": html.escape(str(sup_address)),
            "party_tax_number": html.escape(str(sup_tax)),
            "invoice_type": "توريد ومشتريات",
            "status_badge": "معتمدة بالمخزن",
            "status_label": "معتمدة بالمخزن",
            "payment_type": html.escape(str(pur.get("payment_type") or "نقدي")),
            "sales_rep": "أمين المخزن",
            "invoice_notes": html.escape(user_notes),
            "rows_html": rows_html,
            "footer_note": html.escape(footer_note),
            "user_notes": html.escape(user_notes),
            "notes": html.escape(user_notes) if user_notes != "-" else "",
            "footer": html.escape(footer_note),
            "subtotal_formatted": fmt_currency(subtotal),
            "has_discount": has_discount,
            "discount_display": discount_display,
            "discount_combined_display": discount_combined_display,
            "discount_percent_formatted": "0.00%",
            "discount_formatted": fmt_currency(discount),
            "total_formatted": fmt_currency(total),
            "paid_formatted": fmt_currency(paid),
            "has_remaining": has_remaining,
            "remaining_raw": rem_raw,
            "remaining_label": remaining_label,
            "remaining_formatted": fmt_currency(abs(rem_raw)),
            "has_returns": False,
            "returned_total_raw": 0.0,
            "returned_total_formatted": "0",
            "qr_image": qr_image,
            "footer_tagline": html.escape(footer_tagline),
            "print_attribution": html.escape(print_attribution),
        }

        return self._render_template(self._get_template(), context)

    def render_account_statement(self, title: str, party_name: str, party_code: str, party_phone: str,
                                 date_range: str, ledger_entries: list, current_balance: float,
                                 is_customer: bool = True) -> str:
        """
        Renders a printable account statement (كشف حساب عميل أو مورد).
        """
        shop_name = (self.db.get_setting("shop_name", "") or "").strip() or "مؤسسة الشفاء"
        now_str = datetime.now().strftime("%d/%m/%Y %I:%M %p")

        rows_html = ""
        for idx, e in enumerate(ledger_entries, start=1):
            e_date = fmt_date(e.get("date"))
            e_ref = e.get("reference") or "-"
            e_type = e.get("type_display") or e.get("type") or "-"
            e_notes = e.get("notes") or "-"
            debit = float(e.get("debit") or 0.0)
            credit = float(e.get("credit") or 0.0)
            bal = float(e.get("balance") or 0.0)

            deb_str = fmt_currency(debit) if debit > 0 else "-"
            crd_str = fmt_currency(credit) if credit > 0 else "-"
            bal_str = fmt_currency(bal)

            rows_html += f"""
            <tr>
                <td style="text-align:center;">{idx}</td>
                <td style="text-align:center;">{e_date}</td>
                <td style="text-align:center; font-family:monospace;">{e_ref}</td>
                <td style="text-align:right;">{html.escape(e_type)}</td>
                <td style="text-align:right; font-size:8.5pt;">{html.escape(e_notes)}</td>
                <td style="text-align:center; color:#dc2626; font-weight:bold; white-space:nowrap;">{deb_str}</td>
                <td style="text-align:center; color:#16a34a; font-weight:bold; white-space:nowrap;">{crd_str}</td>
                <td style="text-align:center; font-weight:bold; white-space:nowrap;">{bal_str}</td>
            </tr>
            """

        bal_status = ""
        if is_customer:
            if current_balance > 0.001:
                bal_status = f"{fmt_currency(current_balance)} ج.م (مدين - عليه دين للمحل)"
            elif current_balance < -0.001:
                bal_status = f"{fmt_currency(abs(current_balance))} ج.م (دائن - له رصيد مسدد زيادة)"
            else:
                bal_status = "0 ج.م (خالص - الحساب مصفر)"
        else:
            if current_balance > 0.001:
                bal_status = f"{fmt_currency(current_balance)} ج.م (دائن - مستحق للمورد)"
            elif current_balance < -0.001:
                bal_status = f"{fmt_currency(abs(current_balance))} ج.م (مدين - رصيد مقدم للمحل)"
            else:
                bal_status = "0 ج.م (خالص - الحساب مصفر)"

        html_out = f"""<!DOCTYPE html>
<html dir="rtl" lang="ar">
<head>
    <meta charset="utf-8">
    <title>{html.escape(title)} - {html.escape(party_name)}</title>
    <style>
        {self._get_css()}
    </style>
</head>
<body>
    <div class="invoice-container">
        <header class="invoice-header">
            <div class="header-right">
                <h1 class="company-name">{html.escape(shop_name)}</h1>
                <p class="company-desc">كشف حساب رسمي تفصيلي ومعتمد</p>
            </div>
            <div class="header-left">
                <div class="invoice-title-box">
                    <h2>{html.escape(title)}</h2>
                </div>
            </div>
        </header>

        <div class="info-sections">
            <div class="info-box">
                <div class="box-title"><span>👤</span> بيانات الحساب</div>
                <table class="info-table">
                    <tr><th>الاسم:</th><td>{html.escape(party_name)}</td></tr>
                    <tr><th>الكود:</th><td>{html.escape(party_code)}</td></tr>
                    <tr><th>الهاتف:</th><td>{html.escape(party_phone or "-")}</td></tr>
                </table>
            </div>
            <div class="info-box">
                <div class="box-title"><span>📅</span> تفاصيل الفترة والرصيد</div>
                <table class="info-table">
                    <tr><th>الفترة:</th><td>{html.escape(date_range)}</td></tr>
                    <tr><th>تاريخ الاستخراج:</th><td>{now_str}</td></tr>
                    <tr><th>الرصيد النهائي:</th><td><strong>{bal_status}</strong></td></tr>
                </table>
            </div>
        </div>

        <table class="items-table">
            <thead>
                <tr>
                    <th style="width:4%;">م</th>
                    <th style="width:12%;">التاريخ</th>
                    <th style="width:13%;">رقم المرجع</th>
                    <th style="width:13%;">نوع المعاملة</th>
                    <th style="width:22%;">البيان / ملاحظات</th>
                    <th style="width:12%;">مدين (+)</th>
                    <th style="width:12%;">دائن (-)</th>
                    <th style="width:14%;">الرصيد</th>
                </tr>
            </thead>
            <tbody>
                {rows_html}
            </tbody>
        </table>

        <footer class="invoice-footer">
            <div class="footer-center">تم استخراج كشف الحساب آلياً من نظام المخازن بتاريخ {now_str}</div>
        </footer>
    </div>
</body>
</html>"""
        return html_out

    def export_pdf_file(self, html_content: str, output_path: str) -> bool:
        """
        Exports HTML to a pixel-perfect A4 PDF file using QWebEngineView (Chromium)
        with fallback to QTextDocument if WebEngine is unavailable.
        """
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import QEventLoop, QMarginsF, QUrl
        from PySide6.QtGui import QPageLayout, QPageSize, QTextDocument
        from PySide6.QtPrintSupport import QPrinter

        app = QApplication.instance()
        if app is None:
            return False

        if WEBENGINE_AVAILABLE:
            try:
                from PySide6.QtCore import QTimer
                view = QWebEngineView()
                loop = QEventLoop()
                timer_load = QTimer()
                timer_load.setSingleShot(True)
                timer_load.timeout.connect(loop.quit)
                view.loadFinished.connect(lambda ok: (timer_load.stop(), loop.quit()))
                view.setHtml(html_content, QUrl.fromLocalFile(os.path.abspath(self.template_dir) + "/"))
                timer_load.start(3000)
                loop.exec()

                loop_pdf = QEventLoop()
                result_success = [False]
                timer_pdf = QTimer()
                timer_pdf.setSingleShot(True)
                timer_pdf.timeout.connect(loop_pdf.quit)

                def on_pdf_done(filepath, success):
                    timer_pdf.stop()
                    result_success[0] = bool(success)
                    loop_pdf.quit()

                view.page().pdfPrintingFinished.connect(on_pdf_done)
                layout = QPageLayout(
                    QPageSize(QPageSize.A4),
                    QPageLayout.Portrait,
                    QMarginsF(12, 12, 12, 12),
                    QPageLayout.Millimeter
                )
                timer_pdf.start(3000)
                view.page().printToPdf(output_path, layout)
                loop_pdf.exec()

                if os.path.exists(output_path) and os.path.getsize(output_path) > 0 and result_success[0]:
                    return True
            except Exception as e:
                print("WebEngine PDF export exception, falling back:", e)

        # Fallback via QPrinter + QTextDocument
        try:
            printer = QPrinter(QPrinter.HighResolution)
            printer.setOutputFormat(QPrinter.PdfFormat)
            printer.setOutputFileName(output_path)
            page_layout = QPageLayout(
                QPageSize(QPageSize.A4),
                QPageLayout.Portrait,
                QMarginsF(10, 10, 10, 10),
                QPageLayout.Millimeter
            )
            printer.setPageLayout(page_layout)

            doc = QTextDocument()
            doc.setHtml(self._strip_hidden_html(html_content))
            doc.setPageSize(printer.pageRect(QPrinter.Point).size())
            doc.print_(printer)
            return os.path.exists(output_path) and os.path.getsize(output_path) > 0
        except Exception as e:
            print("Fallback PDF export exception:", e)
            return False

    @staticmethod
    def _strip_hidden_html(html_content: str) -> str:
        """
        QTextDocument has no CSS layout, so an element marked display:none is still drawn.
        The fallback renderer therefore removes such elements before setting the HTML.
        """
        import re as _re

        pattern = _re.compile(
            r"<(span|div|p|td|th)\b[^>]*style\s*=\s*\"[^\"]*display\s*:\s*none[^\"]*\"[^>]*>.*?</\1\s*>",
            _re.IGNORECASE | _re.DOTALL,
        )
        previous = None
        cleaned = html_content
        while previous != cleaned:
            previous = cleaned
            cleaned = pattern.sub("", cleaned)
        return cleaned

    def render_to_printer(self, html_content: str, printer) -> bool:
        """
        Renders HTML invoice to a QPrinter synchronously (e.g. for QPrintPreviewDialog or direct printing).
        Renders via exported PDF and QPdfDocument to guarantee 100% fidelity with modern CSS and print preview.
        """
        import tempfile
        from PySide6.QtPdf import QPdfDocument
        from PySide6.QtGui import QPainter, QTextDocument
        from PySide6.QtPrintSupport import QPrinter

        temp_pdf = os.path.join(tempfile.gettempdir(), f"agri_print_{os.getpid()}_{id(printer)}.pdf")
        try:
            ok = self.export_pdf_file(html_content, temp_pdf)
            if ok and os.path.exists(temp_pdf) and os.path.getsize(temp_pdf) > 0:
                doc = QPdfDocument()
                doc.load(temp_pdf)
                painter = QPainter(printer)
                for page_idx in range(doc.pageCount()):
                    if page_idx > 0:
                        printer.newPage()
                    paper_rect = printer.paperRect(QPrinter.DevicePixel)
                    img = doc.render(page_idx, paper_rect.size().toSize())
                    painter.drawImage(paper_rect.toRect(), img)
                painter.end()
                return True
        except Exception as e:
            print("render_to_printer PDF path exception:", e)
        finally:
            if os.path.exists(temp_pdf):
                try:
                    os.remove(temp_pdf)
                except Exception:
                    pass

        # Fallback to QTextDocument if PDF path fails
        try:
            doc = QTextDocument()
            doc.setHtml(self._strip_hidden_html(html_content))
            doc.print_(printer)
            return True
        except Exception as e:
            print("render_to_printer fallback exception:", e)
            return False

    def _render_template(self, template_str: str, ctx: dict) -> str:
        try:
            from jinja2 import Environment, BaseLoader
            env = Environment(loader=BaseLoader(), autoescape=False)
            t = env.from_string(template_str)
            rendered = t.render(**ctx)
        except Exception as e:
            rendered = template_str
            for k, v in ctx.items():
                is_truthy = bool(v) if not isinstance(v, (int, float)) else (v != 0)
                if is_truthy:
                    rendered = re.sub(rf"\{{%\s*if\s+{k}\s*%\}}(.*?)\{{%\s*endif\s*%\}}", r"\1", rendered, flags=re.DOTALL)
                else:
                    rendered = re.sub(rf"\{{%\s*if\s+{k}\s*%\}}(.*?)\{{%\s*endif\s*%\}}", "", rendered, flags=re.DOTALL)
                rendered = rendered.replace(f"{{{{ {k} }}}}", str(v))
                rendered = rendered.replace(f"{{{{{k}}}}}", str(v))

        # Absolute guarantee: strip any leftover unrendered template tags
        rendered = re.sub(r"\{%\s*.*?\s*%\}", "", rendered, flags=re.DOTALL)
        rendered = re.sub(r"\{\{\s*.*?\s*\}\}", "", rendered, flags=re.DOTALL)
        return rendered

    def _fallback_css(self) -> str:
        return """
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: Tahoma, Arial, sans-serif; background-color: #fff; color: #333; direction: rtl; }
        .invoice-container { width: 210mm; min-height: 297mm; padding: 15mm; margin: 0 auto; }
        """

    def _fallback_template(self) -> str:
        return """<!DOCTYPE html><html dir="rtl" lang="ar"><head><meta charset="utf-8"><style>{{ css_content }}</style></head>
        <body><div class="invoice-container"><h1>{{ invoice_title }}</h1><p>{{ invoice_number }}</p><div>{{ rows_html }}</div></div></body></html>"""


