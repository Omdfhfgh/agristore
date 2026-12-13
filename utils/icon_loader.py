"""
Icon Loader & Formatter Utilities for AgriStore
Loads offline SVG icons cleanly and provides formatting helpers.
"""
import os
import sys
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtCore import Qt, QSize


def _resolve_icons_dir() -> str:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = os.path.join(sys._MEIPASS, "assets", "icons")
        if os.path.exists(bundled):
            return bundled
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "icons")


ICONS_DIR = _resolve_icons_dir()

_icon_cache = {}

def get_icon(name: str, size: int = 24) -> QIcon:
    """Loads an SVG icon from assets/icons/{name}.svg and renders it sharply."""
    cache_key = f"{name}_{size}"
    if cache_key in _icon_cache:
        return _icon_cache[cache_key]

    svg_path = os.path.join(ICONS_DIR, f"{name}.svg")
    if os.path.exists(svg_path):
        renderer = QSvgRenderer(svg_path)
        if renderer.isValid():
            pixmap = QPixmap(QSize(size, size))
            pixmap.fill(Qt.transparent)
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            renderer.render(painter)
            painter.end()
            icon = QIcon(pixmap)
            _icon_cache[cache_key] = icon
            return icon

    # Fallback colored circle if icon file not found
    pixmap = QPixmap(QSize(size, size))
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor("#0078D7"))
    painter.setPen(Qt.NoPen)
    painter.drawEllipse(2, 2, size - 4, size - 4)
    painter.end()
    icon = QIcon(pixmap)
    _icon_cache[cache_key] = icon
    return icon

def get_pixmap(name: str, size: int = 24) -> QPixmap:
    return get_icon(name, size).pixmap(QSize(size, size))


def get_app_icon(size: int = 32) -> QIcon:
    """Returns the official Windows application icon for المخزن."""
    assets_dir = os.path.dirname(ICONS_DIR)
    ico_path = os.path.join(assets_dir, "app_icon.ico")
    if os.path.exists(ico_path):
        return QIcon(ico_path)
    return get_icon("app_icon", size)

def format_currency(value: float, include_symbol: bool = False) -> str:
    try:
        val = float(value)
    except (ValueError, TypeError):
        val = 0.0
    formatted = f"{val:,.2f}"
    return f"{formatted} جنيه" if include_symbol else formatted

def format_number(value: float) -> str:
    """
    Formats a numeric value:
    - If fractional part is zero (e.g. 6000.00), strips decimals -> '6,000' or '0'.
    - If non-zero fractional digits exist (e.g. 6000.50), formats with 2 decimals -> '6,000.50'.
    """
    try:
        val = float(value or 0.0)
        v_round = round(val, 2)
        if abs(v_round - round(v_round)) < 1e-4:
            return f"{int(round(v_round)):,}"
        return f"{v_round:,.2f}"
    except (ValueError, TypeError):
        return "0"


def format_cell_money(value, dash="-"):
    """Money for a data-table cell: zero shows as a dash so real numbers stand out."""
    try:
        amount = float(value or 0.0)
    except (TypeError, ValueError):
        return str(value)
    if abs(amount) < 0.005:
        return dash
    return f"{amount:,.2f}"


def format_cell_qty(value, dash="-"):
    """Quantity for a data-table cell: zero shows as a dash."""
    try:
        qty = float(value or 0.0)
    except (TypeError, ValueError):
        return str(value)
    if abs(qty) < 1e-9:
        return dash
    return format_number(qty)
