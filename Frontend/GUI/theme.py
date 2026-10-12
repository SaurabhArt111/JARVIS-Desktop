# -*- coding: utf-8 -*-
"""Design tokens + global stylesheet for the HUD look."""
from PyQt5.QtGui import QColor, QFont, QFontDatabase

PALETTES = {
    "Cyan HUD":    dict(accent="#00E5FF", accent2="#3D7BFF", glow="#00B8D4"),
    "Violet Neon": dict(accent="#B388FF", accent2="#FF4DD2", glow="#7C4DFF"),
    "Emerald":     dict(accent="#2BFFA6", accent2="#00B8D4", glow="#00C853"),
    "Amber Core":  dict(accent="#FFC247", accent2="#FF7A45", glow="#FFAB00"),
    "Crimson":     dict(accent="#FF5C7A", accent2="#FF9E5C", glow="#FF1744"),
}
BASE = dict(bg="#04080F", bg2="#070E1A", panel="#0A1424", panel2="#0F1D33", border="#16304D", text="#E8F3FF",
            muted="#7F95B2", ok="#2BFF9A", warn="#FFB938", err="#FF5470", user="#1B2F52")
C = dict(BASE)
C.update(PALETTES["Cyan HUD"])
_FAMILIES = ["Bahnschrift", "Segoe UI Variable", "Segoe UI", "Inter", "SF Pro Display", "Helvetica Neue", "Arial"]
_MONO = ["Cascadia Mono", "Consolas", "JetBrains Mono", "Menlo", "Courier New"]
SIZES = {"Small": 10, "Medium": 11, "Large": 13}
base_pt = 11


def apply(name: str, font_size: str = "Medium"):
    global base_pt
    C.update(PALETTES.get(name, PALETTES["Cyan HUD"]))
    base_pt = SIZES.get(font_size, 11)


def col(key, alpha=None) -> QColor:
    q = QColor(C[key])
    if alpha is not None:
        q.setAlpha(alpha)
    return q


def font(pt=None, bold=False, mono=False, spacing=0) -> QFont:
    f = QFont()
    f.setFamilies(_MONO if mono else _FAMILIES)
    f.setPointSizeF(pt or base_pt)
    f.setBold(bold)
    if spacing:
        f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    return f


def mix(a: QColor, b: QColor, t: float) -> QColor:
    return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t), int(a.alpha() + (b.alpha() - a.alpha()) * t))


def stylesheet() -> str:
    c = C
    fam = ", ".join(f'"{f}"' for f in _FAMILIES)
    return f"""
* {{ font-family: {fam}; color: {c['text']}; outline: none; }}
QToolTip {{ background: {c['panel2']}; color: {c['text']}; border: 1px solid {c['accent']}; padding: 5px 8px; border-radius: 4px; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {c['accent']}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {c['border']}; border-radius: 4px; min-width: 30px; }}
QLineEdit, QComboBox, QTextEdit, QSpinBox {{ background: {c['bg2']}; border: 1px solid {c['border']}; border-radius: 8px;
    padding: 8px 10px; selection-background-color: {c['accent']}; selection-color: #001018; }}
QLineEdit:focus, QComboBox:focus, QTextEdit:focus {{ border: 1px solid {c['accent']}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{ background: {c['panel']}; border: 1px solid {c['accent']}; selection-background-color: {c['panel2']};
    selection-color: {c['accent']}; outline: none; padding: 4px; }}
QPushButton[kind="primary"] {{ background: {c['accent']}; color: #001018; border: none; border-radius: 8px; padding: 9px 18px; font-weight: 700; }}
QPushButton[kind="primary"]:hover {{ background: {c['accent2']}; color: white; }}
QPushButton[kind="ghost"] {{ background: transparent; border: 1px solid {c['border']}; border-radius: 8px; padding: 8px 14px; color: {c['text']}; }}
QPushButton[kind="ghost"]:hover {{ border-color: {c['accent']}; color: {c['accent']}; background: {c['panel2']}; }}
QPushButton[kind="chip"] {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 15px; padding: 6px 14px; color: {c['muted']}; }}
QPushButton[kind="chip"]:hover {{ border-color: {c['accent']}; color: {c['accent']}; }}
QCheckBox {{ spacing: 10px; }}
QCheckBox::indicator {{ width: 38px; height: 20px; border-radius: 10px; background: {c['border']}; }}
QCheckBox::indicator:checked {{ background: {c['accent']}; }}
QLabel[role="muted"] {{ color: {c['muted']}; }}
QLabel[role="h1"] {{ font-size: 20px; font-weight: 700; letter-spacing: 1px; }}
QLabel[role="caps"] {{ color: {c['muted']}; font-size: 10px; font-weight: 700; letter-spacing: 2px; }}
QMenu {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 6px; }}
QMenu::item {{ padding: 8px 18px; border-radius: 5px; }}
QMenu::item:selected {{ background: {c['panel2']}; color: {c['accent']}; }}
"""
