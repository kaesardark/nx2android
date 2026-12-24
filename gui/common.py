# What the tabs share: the game languages, sizes and times as text, a path field.
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

LANGUAGES = [('', 'English (default)'), ('ja', 'Japanese'), ('fr', 'French'), ('de', 'German'), ('it', 'Italian'), ('es', 'Spanish'), ('nl', 'Dutch'), ('pt', 'Portuguese'),
             ('ru', 'Russian'), ('ko', 'Korean'), ('zh-Hans', 'Chinese (Simplified)'), ('zh-Hant', 'Chinese (Traditional)')]


def hms(s):
    s = int(s or 0); return f'{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}' if s >= 3600 else f'{s // 60}:{s % 60:02d}'


def size(b):
    for u, d in (('GB', 2**30), ('MB', 2**20), ('KB', 2**10)):
        if b >= d: return f'{b / d:.1f} {u}'
    return f'{b} B'


def path_row(edit, pick, pick2=None, label2=None):   # a line edit with a Browse button (a second, pick2: the game folder takes a folder or one dump file)
    w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setAlignment(Qt.AlignTop)
    b = QPushButton('Browse…'); b.clicked.connect(pick)
    h.addWidget(edit, 1); h.addWidget(b)
    if pick2: b2 = QPushButton(label2); b2.clicked.connect(pick2); h.addWidget(b2)
    return w
