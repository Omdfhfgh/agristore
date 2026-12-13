"""
Offline Excel, PDF, and Print Exporter for AgriStore
Uses openpyxl for Excel (.xlsx) and Qt's native QTextDocument/QPrinter for
perfectly shaped Arabic RTL PDF documents and direct printing.
"""
from __future__ import annotations
import os
from datetime import datetime
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from PySide2.QtGui import QTextDocument, QPageSize, QPageLayout
from PySide2.QtPrintSupport import QPrinter, QPrintDialog
from PySide2.QtWidgets import QFileDialog, QMessageBox
from PySide2.QtCore import QMarginsF

def export_products_to_excel(products: list, parent_widget=None):
    default_name = f"قائمة_المنتجات_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    filepath, _ = QFileDialog.getSaveFileName(
        parent_widget, "تصدير المنتجات إلى إكسل", default_name, "Excel Files (*.xlsx)"
    )
    if not filepath:
        return

    try:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "المنتجات والمخزون"
        ws.views.sheetView[0].rightToLeft = True

        headers = [
            "م", "اسم المنتج", "كود المنتج", "التصنيف", "العلامة التجارية",
            "سعر الشراء (جنيه)", "سعر البيع (جنيه)", "الكمية المتاحة", "الحد الأدنى", "حالة المخزون"
        ]
        ws.append(headers)

        header_fill = PatternFill(start_color="0B69C7", end_color="0B69C7", fill_type="solid")
        header_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
        thin_border = Border(
            left=Side(style="thin", color="CBD5E1"),
            right=Side(style="thin", color="CBD5E1"),
            top=Side(style="thin", color="CBD5E1"),
            bottom=Side(style="thin", color="CBD5E1"),
        )

        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = thin_border

        for idx, p in enumerate(products, start=1):
            qty = float(p.get("available_quantity", 0))
            min_s = float(p.get("min_stock", 0))
            if qty <= 0:
                status = "نفذ المخزون"
            elif qty <= min_s:
                status = "قريب من النفاذ"
            else:
                status = "متوفر"

            row_vals = [
                idx,
                p.get("name", ""),
                p.get("code", ""),
                p.get("category_name", ""),
                p.get("brand_name", ""),
                float(p.get("purchase_price", 0.0)),
                float(p.get("selling_price", 0.0)),
                qty,
                min_s,
                status
            ]
            ws.append(row_vals)
            for col_idx in range(1, len(row_vals) + 1):
                c = ws.cell(row=idx + 1, column=col_idx)
                c.border = thin_border
                c.alignment = Alignment(horizontal="right" if col_idx == 2 else "center", vertical="center")

        # Adjust column widths
        col_widths = [6, 36, 14, 20, 22, 16, 16, 15, 14, 16]
        for i, w in enumerate(col_widths, start=1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w

        wb.save(filepath)
        if parent_widget:
            QMessageBox.information(parent_widget, "تم التصدير", f"تم تصدير البيانات إلى ملف إكسل بنجاح:\n{filepath}")
    except Exception as e:
        if parent_widget:
            QMessageBox.critical(parent_widget, "خطأ في التصدير", f"تعذر تصدير ملف الإكسل:\n{str(e)}")


def _build_products_html(products: list, shop_name: str = "نظام إدارة مبيعات ومخزون المبيدات والأسمدة الزراعية") -> str:
    now_str = datetime.now().strftime("%Y/%m/%d %I:%M %p")
    rows_html = ""
    for idx, p in enumerate(products, start=1):
        qty = float(p.get("available_quantity", 0))
        min_s = float(p.get("min_stock", 0))
        if qty <= 0:
            status = "نفذ المخزون"
            badge_bg, badge_fg = "#fe898b", "#7a0c14"
        elif qty <= min_s:
            status = "قريب من النفاذ"
            badge_bg, badge_fg = "#f8e08e", "#785400"
        else:
            status = "متوفر"
            badge_bg, badge_fg = "#c6f6d5", "#146c32"

        rows_html += f"""
        <tr>
            <td style="text-align:center;">{idx}</td>
            <td style="text-align:right; font-weight:bold;">{p.get('name', '')}</td>
            <td style="text-align:center;">{p.get('code', '')}</td>
            <td style="text-align:center;">{p.get('category_name', '')}</td>
            <td style="text-align:center;">{p.get('brand_name', '')}</td>
            <td style="text-align:center; background-color:#fbf1b1;">{float(p.get('purchase_price', 0)):.2f}</td>
            <td style="text-align:center; background-color:#d4f9d8;">{float(p.get('selling_price', 0)):.2f}</td>
            <td style="text-align:center; font-weight:bold;">{int(qty) if qty.is_integer() else qty}</td>
            <td style="text-align:center;">{int(min_s) if min_s.is_integer() else min_s}</td>
            <td style="text-align:center; background-color:{badge_bg}; color:{badge_fg}; font-weight:bold;">{status}</td>
        </tr>
        """

    return f"""
    <!DOCTYPE html>
    <html dir="rtl" lang="ar">
    <head>
        <meta charset="utf-8">
        <style>
            body {{ font-family: 'Segoe UI', 'Tahoma', Arial, sans-serif; direction: rtl; font-size: 9pt; color: #1e293b; }}
            h2 {{ color: #0b69c7; text-align: center; margin-bottom: 4px; }}
            p.meta {{ text-align: center; color: #475569; margin-top: 0px; margin-bottom: 12px; font-size: 8.5pt; }}
            table {{ width: 100%; border-collapse: collapse; }}
            th {{ background-color: #0b69c7; color: #ffffff; padding: 6px; border: 1px solid #cbd5e1; font-size: 8.5pt; }}
            td {{ padding: 5px; border: 1px solid #cbd5e1; font-size: 8.5pt; }}
        </style>
    </head>
    <body>
        <h2>{shop_name} - تقرير قائمة المنتجات والمخزون</h2>
        <p class="meta">تاريخ الاستخراج: {now_str} | إجمالي الأصناف بالتقرير: {len(products)}</p>
        <table>
            <thead>
                <tr>
                    <th>م</th>
                    <th>اسم المنتج</th>
                    <th>كود المنتج</th>
                    <th>التصنيف</th>
                    <th>العلامة التجارية</th>
                    <th>سعر الشراء</th>
                    <th>سعر البيع</th>
                    <th>الكمية المتاحة</th>
                    <th>الحد الأدنى</th>
                    <th>حالة المخزون</th>
                </tr>
            </thead>
            <tbody>
                {rows_html}
            </tbody>
        </table>
    </body>
    </html>
    """


def export_products_to_pdf(products: list, parent_widget=None):
    default_name = f"قائمة_المنتجات_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
    filepath, _ = QFileDialog.getSaveFileName(
        parent_widget, "تصدير المنتجات إلى PDF", default_name, "PDF Files (*.pdf)"
    )
    if not filepath:
        return

    try:
        printer = QPrinter(QPrinter.HighResolution)
        printer.setOutputFormat(QPrinter.PdfFormat)
        printer.setOutputFileName(filepath)
        printer.setPageOrientation(QPageLayout.Landscape)
        printer.setPageSize(QPageSize(QPageSize.A4))

        doc = QTextDocument()
        doc.setHtml(_build_products_html(products))
        doc.print_(printer)

        if parent_widget:
            QMessageBox.information(parent_widget, "تم التصدير", f"تم تصدير ملف PDF بنجاح:\n{filepath}")
    except Exception as e:
        if parent_widget:
            QMessageBox.critical(parent_widget, "خطأ في التصدير", f"تعذر إنشاء ملف PDF:\n{str(e)}")


def print_products_list(products: list, parent_widget=None):
    try:
        printer = QPrinter(QPrinter.HighResolution)
        printer.setPageOrientation(QPageLayout.Landscape)
        dlg = QPrintDialog(printer, parent_widget)
        dlg.setWindowTitle("طباعة قائمة المنتجات")
        if dlg.exec_() == QPrintDialog.Accepted:
            doc = QTextDocument()
            doc.setHtml(_build_products_html(products))
            doc.print_(printer)
    except Exception as e:
        if parent_widget:
            QMessageBox.critical(parent_widget, "خطأ في الطباعة", f"تعذر إتمام الطباعة:\n{str(e)}")
