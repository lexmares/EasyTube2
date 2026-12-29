"""Tema oscuro de EasyTube: paleta de Qt + hoja de estilos (QSS)."""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

BG = "#0f1117"
SURFACE = "#171a22"
SURFACE_2 = "#1f2330"
BORDER = "#2a2f3c"
TEXT = "#e7e9f0"
MUTED = "#8c93a8"
ACCENT = "#7c6cff"
ACCENT_HOVER = "#8f82ff"
OK = "#3ecf8e"
WARNING = "#f5c451"
ERROR = "#ff6b6b"

STATUS_COLORS = {"ok": OK, "warning": WARNING, "error": ERROR, "info": MUTED}

QSS = f"""
QWidget {{
    color: {TEXT};
    font-size: 10pt;
}}
QMainWindow, QDialog, QWidget#root {{
    background: {BG};
}}
QLabel {{ background: transparent; }}

QLabel#appTitle {{ font-size: 20pt; font-weight: 700; }}
QLabel#appSubtitle, QLabel#muted {{ color: {MUTED}; }}
QLabel#sectionTitle {{ font-size: 11pt; font-weight: 600; }}
QLabel#previewTitle {{ font-size: 12pt; font-weight: 600; }}
QLabel#itemTitle {{ font-weight: 600; }}
QLabel#emptyState {{ color: {MUTED}; padding: 24px; }}

QLabel#badge {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 1px 8px;
    color: {MUTED};
    font-size: 8pt;
}}

QLabel#banner {{
    background: #3a2f12;
    color: #f5d68a;
    border: 1px solid #5c4a17;
    border-radius: 8px;
    padding: 8px 10px;
}}

QFrame#card {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 14px;
}}
QFrame#card[drop="true"] {{
    border: 2px dashed {ACCENT};
    background: #1b1d2b;
}}
QFrame#infoBar {{
    background: #1d1b33;
    border: 1px solid #3b3670;
    border-radius: 10px;
}}
QFrame#infoBar[kind="ok"] {{ background: #12261e; border-color: #1f5c43; }}
QFrame#infoBar[kind="error"] {{ background: #2c1618; border-color: #6b2a2f; }}
QFrame#infoBar QPushButton#primary {{ padding: 5px 12px; }}
QFrame#queueItem {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QFrame#queueItem[active="true"] {{
    border: 1px solid {ACCENT};
}}

QLineEdit, QComboBox {{
    background: {BG};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 8px 10px;
    selection-background-color: {ACCENT};
}}
QLineEdit:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QComboBox QAbstractItemView {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    selection-background-color: {ACCENT};
}}

QPushButton {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 8px 14px;
}}
QPushButton:hover {{ background: #283044; }}
QPushButton:pressed {{ background: #1a1e2a; }}
QPushButton:disabled {{ color: #5b6275; background: {SURFACE}; }}

QPushButton#primary {{
    background: {ACCENT};
    border: 1px solid {ACCENT};
    color: white;
    font-weight: 600;
}}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#primary:disabled {{ background: #3b3670; border-color: #3b3670; color: #a8a3d8; }}

QPushButton#ghost {{
    background: transparent;
    border: 1px solid transparent;
    color: {MUTED};
    padding: 4px 10px;
}}
QPushButton#ghost:hover {{ color: {TEXT}; background: {SURFACE_2}; border-color: {BORDER}; }}
QPushButton#ghost:disabled {{ color: #464c5c; background: transparent; border-color: transparent; }}

QPushButton[segment] {{
    background: {BG};
    border: 1px solid {BORDER};
    color: {MUTED};
    padding: 7px 16px;
    border-radius: 0px;
}}
QPushButton[segment="left"] {{
    border-top-left-radius: 8px; border-bottom-left-radius: 8px;
}}
QPushButton[segment="right"] {{
    border-top-right-radius: 8px; border-bottom-right-radius: 8px;
}}
QPushButton[segment]:hover {{ color: {TEXT}; }}
QPushButton[segment]:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
    color: white;
    font-weight: 600;
}}
QPushButton[segment]:disabled {{ color: #464c5c; }}
QPushButton[segment]:checked:disabled {{ background: #3b3670; border-color: #3b3670; color: #a8a3d8; }}

QProgressBar {{
    background: {SURFACE_2};
    border: none;
    border-radius: 3px;
    max-height: 6px;
    min-height: 6px;
}}
QProgressBar::chunk {{
    background: {ACCENT};
    border-radius: 3px;
}}

QScrollArea {{ background: transparent; border: none; }}
QWidget#queueContainer, QWidget#settingsContent {{ background: transparent; }}
QScrollArea#settingsScroll > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{
    background: transparent; width: 10px; margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {BORDER}; border-radius: 4px; min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{ background: #3a4152; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}

QPlainTextEdit {{
    background: #0b0d12;
    border: 1px solid {BORDER};
    border-radius: 8px;
    color: #aab1c4;
    font-family: "Cascadia Mono", "JetBrains Mono", "DejaVu Sans Mono", monospace;
    font-size: 9pt;
}}

QGroupBox {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 10px;
    margin-top: 18px;
    padding: 12px 10px 10px 10px;
    font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 4px;
    color: {MUTED};
}}

QMenuBar {{ background: {BG}; }}
QMenuBar::item {{ padding: 4px 10px; background: transparent; border-radius: 6px; }}
QMenuBar::item:selected {{ background: {SURFACE_2}; }}
QMenu {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    padding: 4px;
}}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {ACCENT}; color: white; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 8px; }}

QToolTip {{
    background: {SURFACE_2};
    color: {TEXT};
    border: 1px solid {BORDER};
    padding: 4px 8px;
}}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")

    # La paleta cubre lo que el QSS no toca (casillas, deslizadores, diálogos nativos)
    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: BG,
        QPalette.ColorRole.WindowText: TEXT,
        QPalette.ColorRole.Base: BG,
        QPalette.ColorRole.AlternateBase: SURFACE,
        QPalette.ColorRole.ToolTipBase: SURFACE_2,
        QPalette.ColorRole.ToolTipText: TEXT,
        QPalette.ColorRole.Text: TEXT,
        QPalette.ColorRole.Button: SURFACE_2,
        QPalette.ColorRole.ButtonText: TEXT,
        QPalette.ColorRole.BrightText: "#ffffff",
        QPalette.ColorRole.Highlight: ACCENT,
        QPalette.ColorRole.HighlightedText: "#ffffff",
        QPalette.ColorRole.Link: ACCENT_HOVER,
        QPalette.ColorRole.PlaceholderText: "#5f667a",
        QPalette.ColorRole.Mid: BORDER,
        QPalette.ColorRole.Dark: "#0a0c10",
        QPalette.ColorRole.Light: "#323848",
    }
    for role, color in roles.items():
        pal.setColor(role, QColor(color))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText,
                 QPalette.ColorRole.WindowText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor("#5b6275"))
    app.setPalette(pal)
    app.setStyleSheet(QSS)
