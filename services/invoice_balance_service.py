"""
The previous balance line on a sales invoice.
==============================================
Omar asked for one thing on the printed invoice: when the customer still owes money
from before, print it as its own line and fold it into the final total, so the paper
tells him what the customer owes in total, not only what this one invoice came to.

This module is the single place that works the figures out. Both printed documents
call it, so the A4 invoice and the 58 mm / 80 mm thermal receipt can never disagree:

    services/invoice_render_service.py   -> A4 invoice, and the invoice shown on screen
    services/receipt_print_service.py    -> thermal receipt (58 and 80)

How the previous balance is defined
-----------------------------------
What the customer owed the shop just before this invoice was written. It is the same
figure as the running balance on the customer's statement (كشف الحساب) at the row
above this invoice, and it does not move when the customer pays later, so reprinting
an old invoice always shows the same number it showed on the day it was issued.

The opening balance is folded in by deriving it from `customers.balance`: that column
is the balance the statement prints as "الرصيد الحالي", and it is the only place an
opening balance (رصيد افتتاحي) is recorded. Deriving it instead of reading the column
directly keeps the figure stable for old invoices.

When the line is printed
------------------------
Only when the customer owed something from before (previous balance > 0). Zero prints
nothing at all. A customer who has credit (a negative balance) prints nothing either:
that credit is already spent on the invoice itself, and the invoice already carries
its own "خصم من رصيد العميل" row.

Purchases are out of scope: a purchase invoice has a supplier, not a customer, and
this line is about what a customer owes the shop.
"""
from __future__ import annotations

# The three lines this module adds, worded the same on every printed document.
PREVIOUS_BALANCE_LABEL = "رصيد سابق"
GRAND_TOTAL_LABEL = "إجمالي المستحق"
REMAINING_ON_CUSTOMER_LABEL = "المتبقي على العميل"

_CENT = 0.001


def _money(value) -> float:
    try:
        return round(float(value or 0.0), 2)
    except (TypeError, ValueError):
        return 0.0


def previous_balance(inv: dict) -> float:
    """What the customer owed before this invoice. 0.0 when there is nothing to show."""
    if not inv:
        return 0.0
    customer_id = inv.get("customer_id")
    invoice_id = inv.get("id")
    if not customer_id or not invoice_id:
        return 0.0

    # A purchase invoice is between the shop and a supplier; the customer balance
    # says nothing about it.
    if inv.get("supplier_id") or inv.get("supplier_name"):
        return 0.0

    # Tests and previews hand in dictionaries that never touched the database.
    if inv.get("previous_balance") is not None:
        return max(0.0, _money(inv.get("previous_balance")))

    try:
        from database.repositories.finance_repos import CustomerRepository

        return max(0.0, CustomerRepository().get_balance_before_invoice(int(customer_id), int(invoice_id)))
    except Exception:
        # A printed invoice must never fail because a balance could not be read.
        return 0.0


def totals_with_previous(inv: dict) -> dict:
    """
    The figures the invoice totals block needs.

    `invoice_total` and `remaining` are the invoice's own numbers, untouched; the
    returned `grand_total` and `remaining_on_customer` are the ones that include the
    old money. When there is no old money, `show` is False and both equal the
    invoice's own figures, so the document prints exactly as it did before.
    """
    invoice_total = _money(inv.get("display_total", inv.get("total") or 0.0))
    paid = _money(inv.get("display_paid_amount", inv.get("paid_amount") or 0.0))
    remaining = _money(
        inv.get("display_remaining_amount", inv.get("remaining_amount", invoice_total - paid))
    )

    previous = previous_balance(inv)
    show = previous > _CENT

    grand_total = _money(invoice_total + previous) if show else invoice_total
    remaining_on_customer = _money(previous + remaining) if show else remaining

    return {
        "show": show,
        "previous": previous,
        "invoice_total": invoice_total,
        "paid": paid,
        "remaining": remaining,
        "grand_total": grand_total,
        "remaining_on_customer": remaining_on_customer,
    }
