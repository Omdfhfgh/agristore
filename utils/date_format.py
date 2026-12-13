"""
Date display helpers
====================
Every date the user sees reads dd/mm/yyyy (13/12/2026). Stored values keep their ISO
form (yyyy-MM-dd) - this module only formats what is shown, printed or exported.
"""
from datetime import date, datetime

DATE_DISPLAY = "dd/MM/yyyy"
DATE_DISPLAY_QT = "dd/MM/yyyy"


def fmt_date(value, fallback="-"):
    """Formats a stored date (ISO string, datetime or date) as dd/mm/yyyy."""
    if value is None:
        return fallback
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")

    text = str(value).strip()
    if not text or text in ("-", "None"):
        return fallback

    # Already displayed form: 13/12/2026
    if len(text) >= 10 and text[2] == "/" and text[5] == "/":
        return text[:10]

    head = text[:10]
    if len(head) == 10 and head[4] == "-" and head[7] == "-":
        year, month, day = head.split("-")
        if year.isdigit() and month.isdigit() and day.isdigit():
            return f"{day}/{month}/{year}"

    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).strftime("%d/%m/%Y")
    except ValueError:
        return text


def fmt_datetime(value, fallback="-"):
    """Formats a stored timestamp as dd/mm/yyyy HH:MM (24h)."""
    if value is None:
        return fallback
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y %H:%M")
    text = str(value).strip()
    if not text or text in ("-", "None"):
        return fallback
    try:
        stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return stamp.strftime("%d/%m/%Y %H:%M")
    except ValueError:
        day = fmt_date(text, fallback)
        rest = text[10:].strip() if len(text) > 10 else ""
        return f"{day} {rest[:5]}".strip() if rest else day
