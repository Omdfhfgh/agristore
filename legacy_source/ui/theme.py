"""
UI Theme & Stylesheet Definition for AgriStore (المخزن)
Modern Windows Desktop Design System matching Screenshot 2:
- Bright blue title bar (#1685E5 / #086BCB)
- Pale blue-gray application canvas (#F2F6FC)
- Clean white cards (#FFFFFF) with rounded corners and subtle borders (#D9E3EF)
- High-contrast, readable typography (#172B4D / #65758B)
- Refined table, input, and scrollbar styling
"""
from __future__ import annotations
import os

_icons_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "icons").replace("\\", "/")
_arrow_path = f"{_icons_dir}/dropdown_arrow.svg"

COLORS = {
    # Brand Blues
    "primary_blue": "#1685E5",
    "darker_blue": "#086BCB",
    "light_blue_surface": "#F5F8FF",
    "blue_hover": "#0d7ad8",
    "blue_selection": "#E0F2FE",

    # Canvases & Cards
    "main_bg": "#F2F6FC",
    "card_bg": "#FFFFFF",
    "card_border": "#D9E3EF",
    "subtle_border": "#E2E8F0",

    # Typography
    "text_primary": "#172B4D",
    "text_secondary": "#65758B",
    "text_muted": "#94A3B8",
    "text_white": "#FFFFFF",

    # Semantic Colors
    "green": "#20B96B",
    "green_hover": "#1aa05c",
    "light_green": "#E8F5E9",
    "green_text": "#065F46",

    "orange": "#FFB020",
    "orange_hover": "#E59D18",
    "light_yellow": "#FFF5D0",
    "orange_text": "#92400E",

    "red": "#E94B5A",
    "red_hover": "#D43C4B",
    "light_red": "#FCEAEC",
    "red_text": "#991B1B",

    "purple": "#8B5CF6",
    "purple_hover": "#7C3AED",
    "teal": "#0EA5A8",

    # Table Specific
    "table_header_bg": "#F8FAFC",
    "table_header_text": "#172B4D",
    "table_grid": "#E2E8F0",
    "table_row_alt": "#F8FAFC",
    "cell_purchase_bg": "#FFF5D0",
    "cell_selling_bg": "#E8F5E9",

    # Stock Status Badges
    "badge_avail_bg": "#D1FAE5",
    "badge_avail_fg": "#065F46",
    "badge_low_bg": "#FEF3C7",
    "badge_low_fg": "#92400E",
    "badge_out_bg": "#FEE2E2",
    "badge_out_fg": "#991B1B",
}

APP_STYLESHEET = """
QMainWindow {
    background-color: #F2F6FC;
    font-family: 'Segoe UI', 'Cairo', 'Tahoma', 'Arial', sans-serif;
    font-size: 10pt;
    color: #172B4D;
}

QDialog {
    background-color: #F2F6FC;
    font-family: 'Segoe UI', 'Cairo', 'Tahoma', 'Arial', sans-serif;
    font-size: 10pt;
    color: #172B4D;
}

QWidget {
    font-family: 'Segoe UI', 'Cairo', 'Tahoma', 'Arial', sans-serif;
    font-size: 10pt;
    color: #172B4D;
}

/* Custom Inputs & Controls */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTextEdit {
    background-color: #FFFFFF;
    border: 1px solid #D9E3EF;
    border-radius: 6px;
    padding: 5px 10px;
    color: #172B4D;
    font-size: 10pt;
    selection-background-color: #1685E5;
    selection-color: #FFFFFF;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus, QTextEdit:focus {
    border: 1px solid #1685E5;
    background-color: #FFFFFF;
}

QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QDateEdit:hover {
    border: 1px solid #90CAF9;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top left;
    width: 20px;
    border: none;
}

QComboBox::down-arrow {
    image: url("__ARROW_PATH__");
    width: 10px;
    height: 6px;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    border: 1px solid #D9E3EF;
    border-radius: 6px;
    selection-background-color: #E0F2FE;
    selection-color: #172B4D;
    padding: 3px;
    outline: none;
}

/* Table Widget */
QTableWidget {
    background-color: #FFFFFF;
    alternate-background-color: #F8FAFC;
    gridline-color: #E2E8F0;
    border: 1px solid #D9E3EF;
    border-radius: 8px;
    selection-background-color: #E0F2FE;
    selection-color: #172B4D;
    font-size: 10pt;
    outline: none;
}

QHeaderView::section {
    background-color: #F8FAFC;
    color: #172B4D;
    font-weight: bold;
    font-size: 10pt;
    padding: 8px 6px;
    border: none;
    border-right: 1px solid #E2E8F0;
    border-bottom: 1px solid #D9E3EF;
}

QHeaderView::section:first {
    border-top-right-radius: 8px;
}

QHeaderView::section:last {
    border-top-left-radius: 8px;
    border-right: none;
}

/* Modern Rounded Scrollbars */
QScrollBar:vertical {
    border: none;
    background: transparent;
    width: 10px;
    margin: 2px 0px 2px 0px;
}

QScrollBar::handle:vertical {
    background: #D9E3EF;
    min-height: 24px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background: #94A3B8;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    border: none;
    background: none;
    height: 0px;
}

QScrollBar:horizontal {
    border: none;
    background: transparent;
    height: 10px;
    margin: 0px 2px 0px 2px;
}

QScrollBar::handle:horizontal {
    background: #D9E3EF;
    min-width: 24px;
    border-radius: 4px;
}

QScrollBar::handle:horizontal:hover {
    background: #94A3B8;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    border: none;
    background: none;
    width: 0px;
}

/* GroupBox Card */
QGroupBox {
    font-weight: bold;
    border: 1px solid #D9E3EF;
    border-radius: 8px;
    margin-top: 10px;
    padding-top: 12px;
    background-color: #FFFFFF;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top right;
    padding: 0 8px;
    right: 12px;
    color: #1685E5;
    font-size: 9pt;
}

/* Tab Widget (if used in dialogs) */
QTabWidget::pane {
    border: 1px solid #D9E3EF;
    border-radius: 8px;
    background-color: #FFFFFF;
    top: -1px;
}

QTabBar::tab {
    background: #F1F5F9;
    color: #65758B;
    border: 1px solid #D9E3EF;
    border-bottom: none;
    padding: 6px 14px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: 600;
}

QTabBar::tab:selected {
    background: #FFFFFF;
    color: #1685E5;
    border-color: #D9E3EF;
    border-bottom: 2px solid #1685E5;
}

/* Tooltips */
QToolTip {
    background-color: #172B4D;
    color: #FFFFFF;
    border: none;
    border-radius: 4px;
    padding: 4px 8px;
    font-size: 8pt;
}

/* Context Menus */
QMenu {
    background-color: #FFFFFF;
    border: 1px solid #D9E3EF;
    border-radius: 6px;
    padding: 4px;
    color: #172B4D;
}

QMenu::item {
    padding: 5px 20px 5px 20px;
    border-radius: 4px;
}

QMenu::item:selected {
    background-color: #E0F2FE;
    color: #1685E5;
}

QMenu::separator {
    height: 1px;
    background-color: #E2E8F0;
    margin: 4px 8px;
}
"""

APP_STYLESHEET = APP_STYLESHEET.replace("__ARROW_PATH__", _arrow_path)
