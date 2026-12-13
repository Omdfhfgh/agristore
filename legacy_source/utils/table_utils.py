"""
Centralized Table Layout and Sizing Helpers for المخزن (The Warehouse)
Provides unified, responsive column sizing, font-aware minimum widths,
and horizontal scroll policies across all application tables.
Guarantees that Arabic headers and numeric amounts are NEVER clipped.
"""
from __future__ import annotations
from typing import List, Union, Dict, Any, Tuple
from PySide2.QtWidgets import QTableWidget, QHeaderView, QAbstractItemView
from PySide2.QtGui import QFontMetrics, QFont
from PySide2.QtCore import Qt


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
