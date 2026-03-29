from __future__ import annotations

from PySide6.QtGui import QPalette, QColor


COLORS = {
    "bg_0": "#090f1d",
    "bg_1": "#0f1628",
    "bg_2": "#131f36",
    "bg_3": "#182746",
    "text_0": "#ebf2ff",
    "text_1": "#b6c7ea",
    "text_2": "#8da3ce",
    "accent": "#38bdf8",
    "accent_2": "#56d3ff",
    "ok": "#3fd2a3",
    "warn": "#f2c46d",
    "err": "#ef6f83",
    "pending": "#8aa2ce",
    "line": "#223557",
}


def build_palette() -> QPalette:
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(COLORS["bg_0"]))
    pal.setColor(QPalette.Base, QColor(COLORS["bg_1"]))
    pal.setColor(QPalette.AlternateBase, QColor(COLORS["bg_2"]))
    pal.setColor(QPalette.WindowText, QColor(COLORS["text_0"]))
    pal.setColor(QPalette.Text, QColor(COLORS["text_0"]))
    pal.setColor(QPalette.ButtonText, QColor(COLORS["text_0"]))
    pal.setColor(QPalette.Button, QColor(COLORS["bg_2"]))
    pal.setColor(QPalette.Highlight, QColor(COLORS["accent"]))
    pal.setColor(QPalette.HighlightedText, QColor("#08101e"))
    return pal


def build_stylesheet() -> str:
    c = COLORS
    return f"""
    * {{
        font-family: "Segoe UI Variable Display", "Segoe UI", "Inter", sans-serif;
        color: {c["text_0"]};
        outline: none;
    }}
    QMainWindow {{
        background: {c["bg_0"]};
    }}
    QWidget#Sidebar {{
        background: {c["bg_1"]};
        border-right: 1px solid {c["line"]};
    }}
    QWidget#TopBar {{
        background: {c["bg_1"]};
        border-bottom: 1px solid {c["line"]};
    }}
    QStatusBar {{
        background: {c["bg_1"]};
        color: {c["text_1"]};
        border-top: 1px solid {c["line"]};
    }}
    QWidget#Inspector {{
        background: {c["bg_1"]};
        border-left: 1px solid {c["line"]};
    }}
    QWidget#Panel {{
        background: {c["bg_1"]};
        border: 1px solid {c["line"]};
        border-radius: 10px;
    }}
    QWidget#Card {{
        background: {c["bg_2"]};
        border: 1px solid {c["line"]};
        border-radius: 10px;
    }}
    QLabel[role="heading"] {{
        font-size: 16px;
        font-weight: 700;
    }}
    QLabel[role="subtle"] {{
        color: {c["text_2"]};
        font-size: 12px;
    }}
    QLabel[role="metric_label"] {{
        color: {c["text_2"]};
        font-size: 11px;
        font-weight: 600;
        text-transform: uppercase;
    }}
    QLabel[role="metric_value"] {{
        font-size: 24px;
        font-weight: 700;
        color: {c["text_0"]};
    }}
    QPushButton {{
        background: {c["bg_2"]};
        border: 1px solid {c["line"]};
        border-radius: 8px;
        padding: 6px 12px;
        font-size: 12px;
    }}
    QPushButton:hover {{
        background: {c["bg_3"]};
        border-color: {c["accent"]};
    }}
    QPushButton:pressed {{
        background: {c["bg_3"]};
    }}
    QPushButton[variant="primary"] {{
        background: {c["accent"]};
        color: #03101e;
        border: 1px solid {c["accent_2"]};
        font-weight: 700;
    }}
    QPushButton[variant="danger"] {{
        background: {c["err"]};
        color: #25050b;
        border: 1px solid #ff95a5;
        font-weight: 700;
    }}
    QPushButton[variant="nav"] {{
        text-align: left;
        padding-left: 14px;
        background: transparent;
        border: 1px solid transparent;
        color: {c["text_1"]};
    }}
    QPushButton[variant="nav"][active="true"] {{
        background: {c["bg_3"]};
        border-color: {c["accent"]};
        color: {c["accent_2"]};
        font-weight: 700;
    }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        background: {c["bg_2"]};
        border: 1px solid {c["line"]};
        border-radius: 8px;
        padding: 6px;
        font-size: 12px;
    }}
    QGroupBox {{
        border: 1px solid {c["line"]};
        border-radius: 10px;
        margin-top: 8px;
        padding-top: 8px;
        background: {c["bg_1"]};
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 10px;
        padding: 0 5px;
        color: {c["text_1"]};
        font-size: 11px;
        font-weight: 700;
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border-color: {c["accent"]};
    }}
    QTextEdit, QPlainTextEdit, QListWidget {{
        background: {c["bg_2"]};
        border: 1px solid {c["line"]};
        border-radius: 10px;
        padding: 6px;
        font-family: "Consolas", "JetBrains Mono", monospace;
        font-size: 11px;
    }}
    QTableWidget {{
        background: {c["bg_2"]};
        alternate-background-color: {c["bg_1"]};
        border: 1px solid {c["line"]};
        border-radius: 10px;
        gridline-color: {c["line"]};
        selection-background-color: {c["bg_3"]};
        selection-color: {c["text_0"]};
    }}
    QHeaderView::section {{
        background: {c["bg_1"]};
        border: none;
        border-bottom: 1px solid {c["line"]};
        padding: 8px 6px;
        font-size: 11px;
        font-weight: 700;
        color: {c["text_1"]};
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {c["line"]};
        border-radius: 5px;
    }}
    QSplitter::handle {{
        background: {c["bg_1"]};
    }}
    QSplitter::handle:hover {{
        background: {c["line"]};
    }}
    """


def status_color(status: str) -> str:
    key = (status or "").lower()
    if key in {"completed", "pass", "ready"}:
        return COLORS["ok"]
    if key in {"warn", "skipped", "review", "review recommended"}:
        return COLORS["warn"]
    if key in {"failed", "fail", "error", "missing asset"}:
        return COLORS["err"]
    if key in {"processing", "running", "active"}:
        return COLORS["accent_2"]
    return COLORS["pending"]
