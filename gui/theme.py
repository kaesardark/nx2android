# The app's look: one dark slate palette for every tab, and the colour a game lends to its own page, taken from its cover.
import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette

HERE = Path(__file__).parent
BACK, PANEL, RAISED, LINE = '#1a2130', '#222b3c', '#2d384d', '#3a4760'   # the window, a panel on it, a control on that, an edge
RAIL = '#141a27'
TEXT, MUTED = '#e8ecf4', '#9dabc3'
ACCENT, INK = '#62a8ea', '#0f1724'                                       # a button and the text on it; a game with a cover brings its own
GREEN, AMBER, BLUE, RED, GREY = '#6fcf97', '#f0b35f', '#74b3f0', '#ff8f87', '#97a3b8'   # statuses, readable on PANEL


def contrast(a, b):   # WCAG's contrast ratio of two colours
    def lum(c):
        r, g, b = ((v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in QColor(c).getRgbF()[:3]); return 0.2126 * r + 0.7152 * g + 0.0722 * b
    x, y = sorted((lum(a), lum(b)), reverse=True); return (x + 0.05) / (y + 0.05)


def accent_of(image):
    """The strongest hue of a picture (QImage) as a button colour that INK reads on; ACCENT for one without a colour of its own"""
    if image.isNull(): return ACCENT
    small, hues = image.scaled(32, 32), {}
    for y in range(small.height()):
        for x in range(small.width()):
            h, s, v, _ = small.pixelColor(x, y).getHsvF()
            if h >= 0 and s > 0.25 and v > 0.2: n = hues.setdefault(int(h * 24) % 24, [0, 0]); n[0] += s * v; n[1] += h * s * v
    if not hues or max(n[0] for n in hues.values()) < 12: return ACCENT   # of 1024 pixels
    w, h = max(hues.values()); c = QColor.fromHslF(min(h / w, 0.999), 0.62, 0.66)
    while contrast(c, INK) < 5.5 and c.lightnessF() < 0.9: c = QColor.fromHslF(c.hslHueF(), 0.62, c.lightnessF() + 0.03)
    return c.name()


def button(colour):   # the style of the one button that matters on a page
    hover = QColor(colour).lighter(112).name()
    return (f'QPushButton {{ background: {colour}; color: {INK}; border: none; border-radius: 6px; padding: 10px 18px; font-weight: 600; font-size: 15px }}'
            f'QPushButton:hover {{ background: {hover} }} QPushButton:focus {{ border: 2px solid {TEXT}; padding: 8px 16px }} QPushButton:disabled {{ background: {RAISED}; color: {MUTED} }}')



def title_bar(window):   # Windows 11 draws the title bar in the rail's colour; earlier ones refuse the attribute and keep their dark one
    if os.name != 'nt': return
    import ctypes
    c = QColor(RAIL); colour = ctypes.c_int(c.blue() << 16 | c.green() << 8 | c.red())
    try: ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(int(window.winId())), 35, ctypes.byref(colour), 4)   # DWMWA_CAPTION_COLOR
    except (AttributeError, OSError): pass


def apply(app):
    app.setStyle('Fusion'); p = QPalette()
    if hasattr(app.styleHints(), 'setColorScheme'): app.styleHints().setColorScheme(Qt.ColorScheme.Dark)   # Qt 6.8: a dark title bar on Windows
    for role, c in ((QPalette.Window, BACK), (QPalette.Base, PANEL), (QPalette.AlternateBase, BACK), (QPalette.Button, RAISED), (QPalette.WindowText, TEXT), (QPalette.Text, TEXT),
                    (QPalette.ButtonText, TEXT), (QPalette.ToolTipBase, RAISED), (QPalette.ToolTipText, TEXT), (QPalette.Highlight, '#3d5f8a'), (QPalette.HighlightedText, '#ffffff'),
                    (QPalette.PlaceholderText, MUTED), (QPalette.Link, BLUE), (QPalette.Light, LINE), (QPalette.Midlight, LINE), (QPalette.Mid, LINE), (QPalette.Dark, BACK), (QPalette.Shadow, BACK)):
        p.setColor(role, QColor(c))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText): p.setColor(QPalette.Disabled, role, QColor('#77849b'))
    app.setPalette(p)
    have = set(QFontDatabase.families()); f = QFont(app.font())
    if name := next((n for n in ('Segoe UI Variable Text', 'Segoe UI', 'Inter') if n in have), ''): f.setFamily(name)
    f.setPointSizeF(10); app.setFont(f); app.setStyleSheet(QSS)


_img = lambda n: (HERE / f'{n}.png').as_posix()
QSS = f'''
QToolTip {{ background: {RAISED}; color: {TEXT}; border: 1px solid {LINE}; padding: 4px }}
QPushButton {{ background: {RAISED}; border: 1px solid {LINE}; border-radius: 5px; padding: 6px 14px }}
QPushButton:hover {{ background: #37445d }}
QPushButton:pressed, QPushButton:checked {{ background: #41557a; border-color: {ACCENT} }}
QPushButton:focus {{ border-color: {ACCENT} }}
QPushButton:disabled {{ color: #77849b; background: {PANEL} }}
QLineEdit, QComboBox, QSpinBox, QListWidget, QPlainTextEdit {{ background: {BACK}; border: 1px solid {LINE}; border-radius: 5px; padding: 5px 8px; selection-background-color: #3d5f8a }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {ACCENT} }}
QLineEdit:disabled, QComboBox:disabled {{ color: #77849b }}
QComboBox::drop-down {{ border: none; width: 26px }}
QComboBox::down-arrow {{ image: url("{_img('down')}"); width: 12px; height: 12px }}
QComboBox QAbstractItemView {{ background: {RAISED}; border: 1px solid {LINE}; padding: 4px; outline: none }}
QSpinBox::up-button, QSpinBox::down-button {{ border: none; width: 20px }}
QSpinBox::up-arrow {{ image: url("{_img('up')}"); width: 10px; height: 10px }}
QSpinBox::down-arrow {{ image: url("{_img('down')}"); width: 10px; height: 10px }}
QCheckBox {{ spacing: 9px }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid #62718d; border-radius: 4px; background: {BACK} }}
QCheckBox::indicator:hover, QCheckBox::indicator:focus {{ border-color: {ACCENT} }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: url("{_img('check')}") }}
QCheckBox::indicator:disabled {{ border-color: {LINE}; background: {PANEL} }}
QGroupBox {{ background: {PANEL}; border: none; border-radius: 8px; margin-top: 28px; padding: 10px }}
QGroupBox::title {{ subcontrol-origin: margin; left: 2px; top: 4px; color: {TEXT}; font-weight: 600 }}
QHeaderView::section {{ background: {PANEL}; color: {MUTED}; border: none; padding: 7px 8px }}
QTableWidget, QTreeWidget {{ background: {PANEL}; border: none; border-radius: 8px; gridline-color: {RAISED} }}
QProgressBar {{ background: {RAISED}; border: none; border-radius: 4px; min-height: 8px; text-align: center }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px }}
QScrollArea, QScrollArea > QWidget > QWidget {{ border: none; background: transparent }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 0 }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 0 }}
QScrollBar::handle {{ background: #465572; border-radius: 4px; margin: 2px; min-height: 30px; min-width: 30px }}
QScrollBar::handle:hover {{ background: #5a6c8f }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; border: none; width: 0; height: 0 }}
QSlider::groove:horizontal {{ background: {RAISED}; height: 4px; border-radius: 2px }}
QSlider::handle:horizontal {{ background: {MUTED}; width: 14px; margin: -5px 0; border-radius: 7px }}
QSlider::handle:horizontal:hover, QSlider::handle:horizontal:focus {{ background: {ACCENT} }}
QSplitter::handle {{ background: transparent }}
#rail {{ background: {RAIL} }}
#rail QToolButton {{ background: transparent; border: none; border-left: 3px solid transparent; border-radius: 0; color: {MUTED}; padding: 10px 4px; font-size: 11px }}
#rail QToolButton:hover {{ color: {TEXT}; background: {BACK} }}
#rail QToolButton:focus {{ color: {TEXT} }}
#rail QToolButton:checked {{ color: {TEXT}; background: {BACK}; border-left-color: {ACCENT} }}
#games {{ background: transparent; border: none; padding: 0; outline: none }}
#page {{ background: {PANEL}; border-radius: 10px }}
#page QScrollArea, #pageBody {{ background: transparent }}
#page QGroupBox {{ background: transparent; padding: 0; margin-top: 26px }}
#page QGroupBox::title {{ left: 0; top: 0 }}
#muted {{ color: {MUTED} }}
#strip {{ background: {PANEL}; border-radius: 8px }}
#start {{ background: {PANEL}; border-radius: 12px }}
'''
