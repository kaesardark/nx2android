# What the library draws itself: the covers' grid, the picture at the top of a game's page, the side rail's icons.
import html

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QListWidget, QStyle, QStyledItemDelegate, QWidget

from gui import theme

GAME = Qt.UserRole   # a grid item's game: a row of porter library
TEXT_H = 62          # under a cover: two lines of name, one of status


def _round(p, rect, r):
    path = QPainterPath(); path.addRoundedRect(QRectF(rect), r, r); p.setClipPath(path)


def fill(p, rect, image):   # the picture over the whole of rect, its middle kept
    s = image.size().scaled(rect.size(), Qt.KeepAspectRatioByExpanding)
    p.drawImage(QRect(rect.x() + (rect.width() - s.width()) // 2, rect.y() + (rect.height() - s.height()) // 2, s.width(), s.height()), image)


def plain(game, side):   # the ground of a game without a picture: a colour of its own, from its title ID
    hue = int(game['title_id'][4:13] or '0', 16) * 47 % 360; image = QImage(side, side, QImage.Format_RGB32); g = QLinearGradient(0, 0, side, side)
    g.setColorAt(0, QColor.fromHsl(hue, 90, 92)); g.setColorAt(1, QColor.fromHsl((hue + 25) % 360, 80, 58)); p = QPainter(image); p.fillRect(image.rect(), g); p.end(); return image


def cover(game, side, ratio=1.0):
    """The cover at side px: the game's own icon, else its name set on its own colour"""
    px = QPixmap(int(side * ratio), int(side * ratio)); px.setDevicePixelRatio(ratio); px.fill(Qt.transparent); r = QRect(0, 0, side, side)
    p = QPainter(px); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing); _round(p, r, max(4, side // 24))
    image = QImage(game['cover']) if game.get('cover') else QImage()
    if not image.isNull(): fill(p, r, image.scaled(QSize(int(side * ratio), int(side * ratio)), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
    else:
        p.drawImage(r, plain(game, side))
        f = QFont(p.font()); f.setWeight(QFont.DemiBold); size = max(8, side // 8); m = side // 11; box = r.adjusted(m, m, -m, -m)
        while size > 8:   # the biggest size at which no word is cut
            f.setPixelSize(size); p.setFont(f); fm = p.fontMetrics()
            if all(fm.horizontalAdvance(w) <= box.width() for w in game['name'].split()) and fm.boundingRect(box, Qt.TextWordWrap, game['name']).height() <= box.height(): break
            size -= 1
        p.setPen(QColor('#f3f6fb')); p.drawText(box, Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignBottom, game['name'])
    p.end(); return px


class Covers(QStyledItemDelegate):
    """A game in the grid: cover, name, status. status: {name: (text, colour)}"""
    def __init__(self, parent, status):
        super().__init__(parent); self.side, self.status, self.cache = 160, status, {}

    def set_side(self, side): self.side = side; self.cache.clear()

    def sizeHint(self, o, i): return QSize(self.side + 20, self.side + TEXT_H + 20)

    def paint(self, p, o, i):
        g = i.data(GAME); ratio = p.device().devicePixelRatioF(); key = (g['title_id'], g.get('cover'), g['name'], ratio)
        if key not in self.cache: self.cache[key] = cover(g, self.side, ratio)
        p.save(); p.setRenderHint(QPainter.Antialiasing); on, over = bool(o.state & QStyle.State_Selected), bool(o.state & QStyle.State_MouseOver)
        if on or over: p.setPen(Qt.NoPen); p.setBrush(QColor(theme.RAISED if on else theme.PANEL)); p.drawRoundedRect(QRectF(o.rect).adjusted(2, 2, -2, -2), 9, 9)
        r = QRect(o.rect.x() + 10, o.rect.y() + 10, self.side, self.side); p.setOpacity(0.45 if g['status'] == 'blocked' and not on else 1); p.drawPixmap(r.topLeft(), self.cache[key]); p.setOpacity(1)
        if on: p.setPen(QPen(QColor(theme.ACCENT), 3)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(QRectF(r).adjusted(-1, -1, 1, 1), 8, 8)
        f = QFont(o.font); f.setWeight(QFont.DemiBold); p.setFont(f); fm = p.fontMetrics(); p.setPen(QColor(theme.TEXT)); y = r.bottom() + 8
        for line in two_lines(fm, g['name'], self.side): p.drawText(QRect(r.x(), y, self.side, fm.height()), Qt.AlignLeft | Qt.AlignVCenter, line); y += fm.height()
        text, colour = self.status[g['status']]; p.setFont(o.font); fm = p.fontMetrics(); p.setPen(Qt.NoPen); p.setBrush(QColor(colour)); p.drawEllipse(QPointF(r.x() + 4, y + 2 + fm.height() / 2), 3.5, 3.5)
        p.setPen(QColor(theme.MUTED)); p.drawText(QRect(r.x() + 14, y + 2, self.side - 14, fm.height()), Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(text, Qt.ElideRight, self.side - 14))
        p.restore()


class Grid(QListWidget):
    """The wall of covers: they grow from the wanted side (want, the slider's) until their columns fill the width"""
    def __init__(self): super().__init__(); self.want = 160

    def fit(self):
        room = self.width() - 2 * self.frameWidth() - self.verticalScrollBar().sizeHint().width() - 2   # the bar's place is kept: covers that grow with its absence would bring it back
        side = max(self.want, room // max(1, room // (self.want + 20)) - 20) if room > self.want + 20 else self.want
        if side != self.itemDelegate().side: self.itemDelegate().set_side(side); self.doItemsLayout()

    def resizeEvent(self, e):
        if isinstance(self.itemDelegate(), Covers): self.fit()
        super().resizeEvent(e)


def two_lines(fm, text, width):   # a name on one or two lines, the second cut with an ellipsis
    words, first = text.split(), ''
    while words and fm.horizontalAdvance(f'{first} {words[0]}'.strip()) <= width: first = f'{first} {words.pop(0)}'.strip()
    if not first: return [fm.elidedText(text, Qt.ElideRight, width)]
    return [first] + ([fm.elidedText(' '.join(words), Qt.ElideRight, width)] if words else [])


class Hero(QWidget):
    """The top of a game's page: its picture (its cover, out of focus, when there is none) sinking into the panel, the cover and the name over it"""
    H, SIDE = 250, 112

    def __init__(self):
        super().__init__(); self.setFixedHeight(self.H); self.game, self.back, self.accent = None, QImage(), theme.ACCENT

    def show_game(self, g):
        self.game, own = g, QImage(g['cover']) if g and g.get('cover') else QImage(); art = QImage(g['art']) if g and g.get('art') else QImage()
        if g and own.isNull(): own = plain(g, 256)
        self.accent = theme.accent_of(own if not own.isNull() else art)
        self.back = art if not art.isNull() else own.scaled(12, 12, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).scaled(480, 480, Qt.IgnoreAspectRatio, Qt.SmoothTransformation) if not own.isNull() else QImage()
        self.setAccessibleName(g['name'] if g else ''); self.setToolTip(html.escape(g['name']) if g else ''); self.update()

    def paintEvent(self, _):
        if not self.game: return
        p = QPainter(self); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing); r = self.rect(); p.save()
        path = QPainterPath(); path.addRoundedRect(QRectF(r).adjusted(0, 0, 0, 20), 10, 10); p.setClipPath(path)
        if self.back.isNull(): p.fillRect(r, QColor(theme.RAISED))
        else: fill(p, r, self.back)
        tint = QColor(self.accent); tint.setAlpha(38); p.fillRect(r, tint); g = QLinearGradient(0, 0, 0, self.H)
        for at, a in ((0, 40), (0.35, 90), (0.72, 225), (1, 255)): c = QColor(theme.PANEL); c.setAlpha(a); g.setColorAt(at, c)
        p.fillRect(r, g); p.restore(); at = QRect(20, self.H - self.SIDE - 12, self.SIDE, self.SIDE); p.drawPixmap(at.topLeft(), cover(self.game, self.SIDE, self.devicePixelRatioF()))
        f = QFont(p.font()); f.setWeight(QFont.DemiBold); box = QRect(at.right() + 17, at.y() - 40, r.width() - at.right() - 37, self.SIDE + 40); size = 24
        while size > 13:
            f.setPixelSize(size); p.setFont(f)
            if p.fontMetrics().boundingRect(box, Qt.TextWordWrap, self.game['name']).height() <= box.height() and all(p.fontMetrics().horizontalAdvance(w) <= box.width() for w in self.game['name'].split()): break
            size -= 1
        p.setPen(QColor(theme.TEXT)); p.drawText(box, Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignBottom, self.game['name'])


def rail_icon(kind):
    """The side rail's icons, drawn on a 24 px square: muted, and in TEXT for the open tab"""
    icon = QIcon()
    for colour, state in ((theme.MUTED, QIcon.Off), (theme.TEXT, QIcon.On)):
        px = QPixmap(72, 72); px.fill(Qt.transparent); p = QPainter(px); p.setRenderHint(QPainter.Antialiasing); p.scale(3, 3); p.setPen(QPen(QColor(colour), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        box = lambda x, y, w, h, r=1.5: p.drawRoundedRect(QRectF(x, y, w, h), r, r); line = lambda *a: p.drawPolyline([QPointF(*q) for q in a])
        if kind == 'library': [box(x, y, 7, 7) for x in (4, 13) for y in (4, 13)]
        elif kind == 'games': line((4, 6), (5.5, 7.5), (8, 4.5)); line((4, 13), (5.5, 14.5), (8, 11.5)); line((4, 20), (5.5, 21.5), (8, 18.5)); [line((11.5, y), (20, y)) for y in (6, 13, 20)]
        elif kind == 'saves': line((5, 4), (16, 4), (20, 8), (20, 20), (4, 20), (4, 4), (5, 4)); box(8, 13, 8, 7, 0.5); line((8, 4), (8, 8.5), (14, 8.5), (14, 4))
        elif kind == 'port': line((12, 3), (20, 7.5), (20, 16.5), (12, 21), (4, 16.5), (4, 7.5), (12, 3)); line((4, 7.5), (12, 12), (20, 7.5)); line((12, 12), (12, 21))
        else:
            for y, x in ((6, 15), (12, 8), (18, 13)): line((4, y), (x - 2.2, y)); line((x + 2.2, y), (20, y)); p.drawEllipse(QPointF(x, y), 2.2, 2.2)
        p.end(); icon.addPixmap(px, QIcon.Normal, state)
    return icon
