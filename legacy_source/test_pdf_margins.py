from __future__ import annotations
import os, tempfile
from services.invoice_render_service import InvoiceRenderService
from PySide2.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

renderer = InvoiceRenderService()
sample_inv = {
    'invoice_number': 'PUR-2026-0012',
    'date': '2026-10-10',
    'customer_name': 'الشركة الدولية للكيماويات الزراعية',
    'lines': [
        {'product_name': 'مبيد قاتل', 'quantity': 20, 'unit_name': 'عبوة', 'unit_price': 200.0, 'total_price': 4000.0}
    ],
    'subtotal': 4000.0,
    'total': 4000.0,
    'paid_amount': 4000.0,
    'remaining_amount': 0.0,
}

html = renderer.render_purchase_invoice(sample_inv)
pdf_path = os.path.abspath('test_margin_check.pdf')
renderer.export_pdf_file(html, pdf_path)
print('Current PDF exported to:', pdf_path, 'Size:', os.path.getsize(pdf_path))
