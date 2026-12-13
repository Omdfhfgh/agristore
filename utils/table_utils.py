"""
Centralized Table Layout and Sizing Helpers for المخزن (The Warehouse)
Provides unified, responsive column sizing, font-aware minimum widths,
and horizontal scroll policies across all application tables.
Guarantees that Arabic headers and numeric amounts are NEVER clipped.
"""
from typing import List, Union, Dict, Any, Tuple
from PySide6.QtWidgets import QTableWidget, QHeaderView, QAbstractItemView
from PySide6.QtGui import QFontMetrics, QFont
from PySide6.QtCore import Qt


def configure_table_columns(
    table: QTableWidget,
    columns_config: List[Union[Dict[str, Any], Tuple]],
    default_row_height: int = 24,
    enable_horizontal_scroll: bool = True
):
    """
    Applies responsive, content-aware column sizing across all data tables in the application.

    Columns config can be a list of dicts or tuples:
    Dict format:
        {
            "header": "اسم العمود",
            "mode": "stretch" | "interactive" | "contents" | "fixed",
            "min_width": 120,          # Minimum width (in px)
            "default_width": 140,      # Initial width (in px)
            "align": Qt.AlignCenter    # Optional cell text alignment
        }
    Tuple format:
        (header_text, mode_str, min_width, default_width)
    """
    col_count = len(columns_config)
    table.setColumnCount(col_count)

    header = table.horizontalHeader()
    header.setHighlightSections(False)
    header.setStretchLastSection(False)
    header.setMinimumSectionSize(35)

    if enable_horizontal_scroll:
        table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)

    header_font = header.font() or QFont("Segoe UI", 9, QFont.Bold)
    fm = QFontMetrics(header_font)

    labels = []
    normalized_specs = []

    for idx, item in enumerate(columns_config):
        if isinstance(item, dict):
            h_text = item.get("header", "")
            mode_str = str(item.get("mode", "interactive")).lower()
            min_w = int(item.get("min_width", 0))
            def_w = int(item.get("default_width", min_w))
            align = item.get("align", None)
        elif isinstance(item, (list, tuple)):
            h_text = str(item[0]) if len(item) > 0 else ""
            mode_str = str(item[1]).lower() if len(item) > 1 else "interactive"
            min_w = int(item[2]) if len(item) > 2 else 0
            def_w = int(item[3]) if len(item) > 3 else min_w
            align = item[4] if len(item) > 4 else None
        else:
            h_text = str(item)
            mode_str = "interactive"
            min_w = 80
            def_w = 100
            align = None

        labels.append(h_text)

        # Enforce header label text fit: column must be at least header text width + 28px padding
        header_text_w = fm.horizontalAdvance(h_text) + 28
        effective_min_w = max(min_w, header_text_w)
        effective_def_w = max(def_w, effective_min_w)

        normalized_specs.append({
            "header": h_text,
            "mode": mode_str,
            "min_width": effective_min_w,
            "default_width": effective_def_w,
            "align": align
        })

    table.setHorizontalHeaderLabels(labels)

    for idx, spec in enumerate(normalized_specs):
        mode = spec["mode"]
        min_w = spec["min_width"]
        def_w = spec["default_width"]

        if mode == "stretch":
            header.setSectionResizeMode(idx, QHeaderView.Stretch)
        elif mode == "contents":
            header.setSectionResizeMode(idx, QHeaderView.ResizeToContents)
        elif mode == "fixed":
            header.setSectionResizeMode(idx, QHeaderView.Fixed)
            table.setColumnWidth(idx, def_w)
        else:  # interactive
            header.setSectionResizeMode(idx, QHeaderView.Interactive)
            table.setColumnWidth(idx, def_w)

    table._column_specs = normalized_specs

    # Vertical header defaults
    if default_row_height > 0:
        table.verticalHeader().setDefaultSectionSize(default_row_height)
        table.verticalHeader().setVisible(False)


def adjust_table_column_widths(table: QTableWidget):
    """
    Ensures that interactive and stretch columns retain their required minimum widths
    even after data reloads or window resizes.
    """
    specs = getattr(table, "_column_specs", None)
    if not specs:
        return

    for idx, spec in enumerate(specs):
        min_w = spec.get("min_width", 0)
        cur_w = table.columnWidth(idx)
        if spec.get("mode") in ("interactive", "fixed") and cur_w < min_w:
            table.setColumnWidth(idx, min_w)


def apply_readable_table_style(table, font_pt: float = 10.5, row_height: int = 32, padding: int = 5):
    """
    Makes a list screen's data rows easier to read: a larger, slightly heavier and darker
    data font, taller rows, a little more cell padding, and a header row that stays bold
    and visually separate. Column minimums are re-checked against the bigger header font so
    nothing clips, and the widths are only ever grown.
    """
    data_font = QFont("Segoe UI", 0)
    data_font.setPointSizeF(font_pt)
    data_font.setWeight(QFont.Medium)
    table.setFont(data_font)

    header = table.horizontalHeader()
    header_font = QFont(header.font())
    header_font.setPointSizeF(font_pt + 0.5)
    header_font.setWeight(QFont.Bold)
    header.setFont(header_font)
    header.setMinimumHeight(34)

    table.verticalHeader().setDefaultSectionSize(row_height)
    table.setWordWrap(False)

    # The size goes through the stylesheet as well: the app sets a global font-size on
    # widgets, and a stylesheet value beats QWidget.setFont().
    table.setStyleSheet(
        table.styleSheet()
        + f"""
        QTableWidget {{
            gridline-color: #E2E8F0;
            font-family: "Segoe UI";
            font-size: {font_pt}pt;
            color: #1E293B;
        }}
        QTableWidget::item {{ color: #1E293B; padding: {padding}px 6px; }}
        QHeaderView::section {{
            background-color: #E8F1FB;
            color: #12395C;
            font-size: {font_pt}pt;
            font-weight: bold;
            padding: 6px 4px;
            border: none;
            border-bottom: 1px solid #C7D9EC;
        }}
        """
    )

    fm = QFontMetrics(header_font)
    for idx, spec in enumerate(getattr(table, "_column_specs", []) or []):
        need = fm.horizontalAdvance(spec.get("header", "")) + 30
        if spec.get("mode") in ("interactive", "fixed"):
            current = table.columnWidth(idx)
            target = max(current, need, spec.get("min_width", 0))
            if target != current:
                table.setColumnWidth(idx, target)
        spec["min_width"] = max(spec.get("min_width", 0), need)
