"""
Icon Loader & Formatter Utilities for AgriStore
Loads offline SVG icons cleanly and provides formatting helpers.
"""
import os
import sys
from datetime import datetime
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtCore import Qt, QSize


def _candidate_asset_roots():
    """
    Every directory that may hold the bundled "assets" folder, most specific first.

    Frozen (PyInstaller one-folder build): sys._MEIPASS is <install>\\_internal, and
    that is where the spec's datas=[(assets, "assets")] entry lands. The install
    directory and <install>\\_internal are tried as well, so the icon still resolves
    if the bundle layout changes between PyInstaller versions. Running from source,
    the repository root is the root.
    """
    roots = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            roots.append(meipass)
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        roots.append(exe_dir)
        roots.append(os.path.join(exe_dir, "_internal"))
    roots.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return roots


def _resolve_icons_dir() -> str:
    for root in _candidate_asset_roots():
        bundled = os.path.join(root, "assets", "icons")
        if os.path.isdir(bundled):
            return bundled
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "icons")


ICONS_DIR = _resolve_icons_dir()


def get_app_icon_path() -> str:
    """
    Absolute path of assets/app_icon.ico, resolved on its own instead of being
    derived from ICONS_DIR, so a missing icons folder cannot drag the .ico path off
    to a directory that only exists on a developer machine.

    Returns the best candidate even when none of them exists, so callers and logs
    always name a real path.
    """
    candidates = [os.path.join(root, "assets", "app_icon.ico") for root in _candidate_asset_roots()]
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    return candidates[-1]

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
    """Returns the official Windows application icon for المتجر."""
    ico_path = get_app_icon_path()
    if os.path.exists(ico_path):
        icon = QIcon(ico_path)
        if not icon.isNull():
            return icon
    # Last resort only: the .ico is missing or unreadable. This draws a plain blue
    # circle, so log_app_icon_path_once() is what makes that visible afterwards.
    return get_icon("app_icon", size)


_ICON_LOG_WRITTEN = False


def _icon_log_path() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "AgriStore", "logs", "app-icon.log")


def log_app_icon_path_once() -> str:
    """
    Records once per run which icon file the app loaded and where it came from, so a
    customer reporting a generic window icon can be diagnosed from the log instead of
    guessed at. Never raises: a missing log folder must not stop startup.
    """
    global _ICON_LOG_WRITTEN
    ico_path = get_app_icon_path()
    if _ICON_LOG_WRITTEN:
        return ico_path
    _ICON_LOG_WRITTEN = True
    exists = os.path.exists(ico_path)
    try:
        size = os.path.getsize(ico_path) if exists else 0
    except OSError:
        size = 0
    line = "%s  app_icon.ico=%s exists=%s size=%d frozen=%s executable=%s icons_dir=%s\n" % (
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ico_path,
        exists,
        size,
        bool(getattr(sys, "frozen", False)),
        sys.executable,
        ICONS_DIR,
    )
    try:
        path = _icon_log_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(line)
    except Exception:
        pass
    try:
        sys.stderr.write(line)
    except Exception:
        pass
    return ico_path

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
