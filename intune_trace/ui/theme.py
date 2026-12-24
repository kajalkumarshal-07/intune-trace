"""Dark theme / QSS for IntuneTrace."""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication

# palette
BG = "#0E1116"
PANEL = "#151A22"
PANEL_ALT = "#1A212B"
BORDER = "#262D3A"
TEXT = "#E7ECF3"
DIM = "#98A2B3"
ACCENT = "#4EA1FF"
OK = "#35C48D"
WARN = "#F5A623"
ERR = "#FF5C6C"
CRIT = "#FF3B5C"

LEVEL_COLORS = {
    "DEBUG": DIM,
    "INFO": ACCENT,
    "NOTICE": ACCENT,
    "WARNING": WARN,
    "ERROR": ERR,
    "CRITICAL": CRIT,
}

QSS = f"""
* {{
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
    color: {TEXT};
}}
QMainWindow, QDialog {{ background: {BG}; }}
QWidget#page {{ background: {BG}; }}
QLabel#h1 {{ font-size: 21px; font-weight: 700; }}
QLabel#h2 {{ font-size: 15px; font-weight: 600; }}
QLabel#dim {{ color: {DIM}; }}
QLabel#score {{ font-size: 40px; font-weight: 700; }}

QFrame#card, QFrame#statCard {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QFrame#cardAlt {{ background: {PANEL_ALT}; border: 1px solid {BORDER}; border-radius: 10px; }}
QFrame#statCard:hover {{ border-color: #34465D; }}
QGroupBox {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: 10px;
    margin-top: 14px; padding: 12px 10px 10px 10px; font-weight: 600;
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 6px; color: {DIM}; }}

QPushButton {{
    background: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 6px 14px;
    min-height: 24px;
}}
QPushButton:hover {{ border-color: {ACCENT}; background: #1F2734; }}
QPushButton:pressed {{ background: #131922; }}
QPushButton:disabled {{ color: {DIM}; border-color: #1D232E; }}
QPushButton#primary {{
    background: {ACCENT}; color: #071018; border: none; font-weight: 700;
}}
QPushButton#primary:hover {{ background: #6BB0FF; }}
QPushButton#primary:disabled {{ background: #26384E; color: #7D8AA0; }}
QPushButton#nav {{
    background: transparent; border: none; border-radius: 9px;
    text-align: left; padding: 10px 13px; color: {DIM}; font-size: 13.5px;
}}
QPushButton#nav:hover {{ background: #1A212B; color: {TEXT}; }}
QPushButton#nav:checked {{ background: #1C2A3E; color: {ACCENT}; font-weight: 600; }}
QPushButton#navSub {{
    background: transparent; border: none; border-radius: 8px;
    text-align: left; padding: 7px 13px; color: {DIM}; font-size: 11.5px;
}}
QPushButton#navSub:hover {{ color: {TEXT}; background: #1A212B; }}
QPushButton#chip {{
    border-radius: 12px; padding: 3px 10px; font-size: 12px; min-height: 18px;
}}
QPushButton#chip:checked {{ background: #24324A; border-color: {ACCENT}; color: {ACCENT}; }}

QLineEdit, QComboBox, QSpinBox {{
    background: {PANEL_ALT}; border: 1px solid {BORDER}; border-radius: 8px;
    padding: 5px 9px; min-height: 24px; selection-background-color: {ACCENT};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{
    background: {PANEL_ALT}; border: 1px solid {BORDER}; border-radius: 6px;
    selection-background-color: #1E2A3D; selection-color: {TEXT};
    padding: 4px;
}}

QTableView, QTreeView, QListView {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: 10px;
    gridline-color: #1E2531; alternate-background-color: #171D26;
    selection-background-color: #1E2A3D; selection-color: {TEXT};
    padding: 3px;
}}
QTableView::item, QTreeView::item {{ border-radius: 5px; }}
QTableView::item {{ padding: 3px 6px; }}
QHeaderView::section {{
    background: {PANEL_ALT}; color: {DIM}; border: none;
    border-right: 1px solid {BORDER}; border-bottom: 1px solid {BORDER};
    padding: 7px 9px; font-weight: 700; font-size: 11.5px;
}}
QScrollBar:vertical {{ background: transparent; width: 11px; margin: 2px; border: none; }}
QScrollBar::handle:vertical {{ background: #2C3543; border-radius: 5px; min-height: 24px; }}
QScrollBar::handle:vertical:hover {{ background: #3A4658; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 2px; border: none; }}
QScrollBar::handle:horizontal {{ background: #2C3543; border-radius: 5px; min-width: 24px; }}

QSplitter::handle {{ background: transparent; width: 10px; height: 10px; }}
QSplitter::handle:hover {{ background: #1D2735; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; border-radius: 8px; top: -1px; }}
QTabBar::tab {{
    background: {PANEL}; padding: 7px 16px; border: 1px solid {BORDER};
    border-bottom: none; border-top-left-radius: 7px; border-top-right-radius: 7px;
    color: {DIM};
}}
QTabBar::tab:selected {{ color: {ACCENT}; background: {PANEL_ALT}; }}
QProgressBar {{
    background: #10151C; border: 1px solid {BORDER}; border-radius: 6px;
    height: 8px; text-align: center; color: transparent;
}}
QProgressBar::chunk {{ border-radius: 5px; }}
QTextBrowser {{
    background: #0B0E13; border: 1px solid {BORDER}; border-radius: 10px;
    font-family: "Cascadia Mono", "Consolas", monospace; font-size: 12.5px;
    padding: 8px;
}}
QStatusBar {{ background: {PANEL}; border-top: 1px solid {BORDER}; color: {DIM}; }}
QToolTip {{ background: {PANEL_ALT}; color: {TEXT}; border: 1px solid {ACCENT}; padding: 4px; }}
QCheckBox {{ spacing: 6px; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border-radius: 4px; border: 1px solid {BORDER}; background: {PANEL_ALT}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QMessageBox {{ background: {PANEL}; }}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    font = QFont("Segoe UI", 10)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(font)


def level_color(level: str) -> str:
    return LEVEL_COLORS.get(level.upper(), TEXT)
