# The Library tab, where the app opens: the games in the player's folders as a wall of covers (porter library), the chosen one's page with what a build for the device would use
# (porter plan), the build itself (porter build), and how it went (porter verdict, porter report). What IGDB and ScreenScraper know of the games comes one by one (porter info).
# All of it runs in porter; this file asks and shows.
import html, os, time
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSlider, QSplitter, QStackedWidget, QVBoxLayout, QWidget)

from porter import config
from gui import theme
from gui.build_view import BuildView, counted
from gui.cards import GAME, Covers, Grid, Hero
from gui.common import LANGUAGES, hms, log_line, path_row, size
from gui.i18n import genre, language, stage, step, tr
from gui.runner import Porter, call_json

STATUS = {'ready': ('playable', theme.GREEN), 'mine': ('works for you', theme.GREEN), 'partial': ('partly works', theme.AMBER), 'try': ('can be tried', theme.BLUE),
          'failed': ('last try failed', theme.RED), 'blocked': ('will not run', theme.GREY)}
ORDER = list(STATUS)
SHOWN = (('All games', ORDER), ('Ready to build', ['ready', 'mine', 'partial']), ('Not tried or failed', ['try', 'failed']), ('Will not run', ['blocked']))
RED = theme.RED
IGDB = (('igdb_id', 'Client ID'), ('igdb_secret', 'Client Secret'))
SCRAPER = (('ss_dev', 'Developer ID'), ('ss_dev_password', 'Developer password'), ('ss_user', 'Your login'), ('ss_password', 'Your password'))
SHORT = 330   # characters of a description before "Show all"


def in_language(d): return next((d[k] for k in (language(), 'en') if d.get(k)), next(iter(d.values()), None)) if d else None


def muted(label): label.setObjectName('muted'); label.setWordWrap(True); return label


class LibraryTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win, self.rows, self.game, self.plan, self.result, self.asked, self.scans, self.missing, self.error, self.building = win, [], None, None, None, 0, 0, [], '', ''
        self.t0, self.cancelled, self.last_red, self.todo, self.fetching, self.whole, self.tried, self.stages = 0, False, '', [], False, False, set(), 0
        self.porter = Porter(self); self.porter.event.connect(self.on_event); self.porter.finished.connect(self.on_finished)
        v = QVBoxLayout(self); v.setContentsMargins(18, 14, 14, 12); v.setSpacing(10); v.addLayout(self._bar())
        split = QSplitter(Qt.Horizontal); split.setHandleWidth(14); split.setChildrenCollapsible(False); split.addWidget(self._grid()); split.addWidget(self._page()); split.setStretchFactor(0, 1); split.setStretchFactor(1, 0)
        split.setSizes([740, 400]); self.body = QStackedWidget(); self.body.addWidget(split); self.body.addWidget(self._settings()); v.addWidget(self.body, 1); v.addWidget(self._strip())
        self.log = QPlainTextEdit(); self.log.setReadOnly(True); self.log.setFont(QFont('Consolas' if os.name == 'nt' else 'monospace', 9)); self.log.setMaximumBlockCount(20000)
        self.log.setMaximumHeight(170); self.log.setVisible(False); self.log_btn.toggled.connect(self.log.setVisible); v.addWidget(self.log)
        self.load_settings(); self.show_game(None); self.load_targets(); self.scan(); self.tidy()

    # ---- the parts of the tab ----
    def _bar(self):
        self.search = QLineEdit(); self.search.setPlaceholderText(tr('Search')); self.search.setClearButtonEnabled(True); self.search.setMinimumWidth(150); self.search.setMaximumWidth(300); self.search.textChanged.connect(self.filter)
        self.shown = QComboBox(); [self.shown.addItem(tr(t), st) for t, st in SHOWN]; self.shown.currentIndexChanged.connect(self.filter)
        self.target = QComboBox(); self.target.setSizeAdjustPolicy(QComboBox.AdjustToContents); self.target.setMinimumWidth(150); self.target.activated.connect(self.target_chosen)
        self.refresh_btn = QPushButton(tr('Refresh')); self.refresh_btn.clicked.connect(self.refresh)
        self.set_btn = QPushButton(tr('Settings')); self.set_btn.setCheckable(True); self.set_btn.toggled.connect(lambda on: self.body.setCurrentIndex(int(on)))
        h = QHBoxLayout(); h.setSpacing(8); h.addWidget(self.search, 2); h.addWidget(self.shown); h.addStretch(1); h.addWidget(QLabel(tr('Build for:'))); h.addWidget(self.target); h.addWidget(self.refresh_btn); h.addWidget(self.set_btn)
        return h

    def _grid(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0)
        g = self.grid = Grid(); g.setObjectName('games'); g.setViewMode(QListWidget.IconMode); g.setResizeMode(QListWidget.Adjust); g.setMovement(QListWidget.Static); g.setUniformItemSizes(True)
        g.setSelectionMode(QAbstractItemView.SingleSelection); g.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel); g.setMouseTracking(True); g.setMinimumWidth(230); g.setAccessibleName(tr('Library'))
        self.covers = Covers(g, {k: (tr(t), c) for k, (t, c) in STATUS.items()}); g.setItemDelegate(self.covers); g.itemSelectionChanged.connect(self.selected); g.itemDoubleClicked.connect(lambda _: self.go.setFocus()); v.addWidget(g, 1)
        self.note = muted(QLabel('')); self.note.setTextFormat(Qt.PlainText); self.zoom = QSlider(Qt.Horizontal); self.zoom.setRange(112, 232); self.zoom.setValue(self.covers.side); self.zoom.setFixedWidth(120)
        self.zoom.setToolTip(tr('Cover size')); self.zoom.setAccessibleName(tr('Cover size')); self.zoom.valueChanged.connect(self.resize_covers)
        h = QHBoxLayout(); h.addWidget(self.note, 1); h.addWidget(self.zoom, 0, Qt.AlignTop); v.addLayout(h); return w

    def resize_covers(self, side): self.grid.want = side; self.grid.fit()

    def _page(self):
        self.page = QFrame(); self.page.setObjectName('page'); self.page.setMinimumWidth(390); self.page.setMaximumWidth(560); outer = QVBoxLayout(self.page); outer.setContentsMargins(0, 0, 0, 6); outer.setSpacing(0)
        inner = QWidget(); inner.setObjectName('pageBody'); body = QVBoxLayout(inner); body.setContentsMargins(0, 0, 0, 0); self.hero = Hero(); body.addWidget(self.hero); v = QVBoxLayout(); v.setContentsMargins(20, 6, 20, 14); v.setSpacing(12); body.addLayout(v)
        self.about = QLabel(''); self.about.setWordWrap(True); self.about.setTextFormat(Qt.RichText); self.about.setTextInteractionFlags(Qt.TextSelectableByMouse); v.addWidget(self.about)
        h = QHBoxLayout(); self.go = QPushButton(tr('Build')); self.go.clicked.connect(self.build)
        self.open = QPushButton(tr('Open folder')); self.open.clicked.connect(self.open_out)
        h.addWidget(self.go, 1); h.addWidget(self.open); v.addLayout(h)
        self.no_key = QLabel(''); self.no_key.setWordWrap(True); self.no_key.setStyleSheet(f'color: {theme.AMBER}'); self.no_key.hide(); v.addWidget(self.no_key)
        self.ask = QGroupBox(tr('How does it run?')); h = QHBoxLayout(self.ask); h.setContentsMargins(0, 6, 0, 0); self.verdicts = {}
        for text, val in (('Works', 'works'), ('Has problems', 'issues'), ('Does not start', 'fails')):
            b = self.verdicts[val] = QPushButton(tr(text)); b.setCheckable(True); b.clicked.connect(lambda _=False, x=val: self.verdict(x)); h.addWidget(b)
        v.addWidget(self.ask)
        def prose(): l = QLabel(''); l.setWordWrap(True); l.setTextFormat(Qt.RichText); l.setTextInteractionFlags(Qt.TextBrowserInteraction); v.addWidget(l); return l
        self.story = prose(); self.story.linkActivated.connect(self.show_whole)
        self.opts = QWidget(); o = QVBoxLayout(self.opts); o.setContentsMargins(0, 0, 0, 0); o.setSpacing(10)
        form = QFormLayout(); form.setSpacing(8); self.driver, self.language, self.mode = QComboBox(), QComboBox(), QComboBox()
        for c in (self.driver, self.language, self.mode): c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); c.setMinimumContentsLength(12)
        self.driver.currentIndexChanged.connect(lambda _: self.why_driver())
        for code, name in LANGUAGES: self.language.addItem(tr(name), code)
        for text, val in (('Docked (1080p)', 'docked'), ('Handheld (720p, faster)', 'handheld')): self.mode.addItem(tr(text), val)
        self.why, self.no_lang, self.mode_note = (muted(QLabel('')) for _ in range(3)); self.no_lang.hide(); self.mode_note.hide(); self.mode.currentIndexChanged.connect(lambda _: self.check_mode()); self.language.currentIndexChanged.connect(lambda _: self.check_language())
        form.addRow(tr('Driver'), self.driver); form.addRow(self.why); form.addRow(tr('Game language'), self.language); form.addRow(self.no_lang); form.addRow(tr('Mode'), self.mode); form.addRow(self.mode_note); o.addLayout(form)
        self.mods_box = QGroupBox(tr('Translations and mods')); self.mods_lay = QVBoxLayout(self.mods_box); self.mods_lay.setContentsMargins(0, 4, 0, 0); o.addWidget(self.mods_box); self.mods = []
        self.install = QCheckBox(tr('Install on the device')); self.install.setChecked(True); self.install.toggled.connect(lambda _: self.buttons()); o.addWidget(self.install)
        self.replace = QCheckBox(tr('Replace an app signed with another key')); self.replace.setToolTip(tr('Deletes its saves.')); o.addWidget(self.replace); v.addWidget(self.opts)
        self.facts = prose()
        self.rep = QPushButton(tr('Save report…')); self.rep.clicked.connect(self.report); v.addWidget(self.rep, 0, Qt.AlignLeft); v.addStretch(1)
        s = QScrollArea(); s.setWidgetResizable(True); s.setWidget(inner); s.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); outer.addWidget(s); return self.page

    def _strip(self):   # what runs, or how it ended; hidden until there is something to say
        self.strip = QFrame(); self.strip.setObjectName('strip'); h = QHBoxLayout(self.strip); h.setContentsMargins(14, 7, 8, 7); self.step = QLabel(''); self.step.setWordWrap(True); self.step.setTextFormat(Qt.PlainText)
        self.prog = QProgressBar(); self.prog.setRange(0, 1000); self.prog.setTextVisible(False); self.prog.setFixedHeight(8); self.prog.setVisible(False); self.log_btn = QPushButton(tr('Log')); self.log_btn.setCheckable(True)
        self.stop = QPushButton(tr('Stop the build')); self.stop.clicked.connect(self.cancel); self.stop.setVisible(False)   # here, not on the game's page: it stays in sight whatever game or page is open
        self.overall = BuildView(lambda s: self.log.appendHtml(log_line(s))); now = QHBoxLayout(); now.addWidget(self.step, 2); now.addWidget(self.prog, 1)   # above, the whole build; under it, the stage it is at
        v = QVBoxLayout(); v.setSpacing(7); v.addWidget(self.overall); v.addLayout(now); h.addLayout(v, 1); h.setSpacing(12); h.addWidget(self.stop); h.addWidget(self.log_btn); self.strip.setVisible(False); return self.strip

    def tell(self, text): self.step.setText(text); self.strip.setVisible(True)

    def _settings(self):
        self.box = QFrame(); self.box.setObjectName('start'); self.box.setMaximumWidth(780); v = QVBoxLayout(self.box); v.setContentsMargins(28, 22, 28, 22); v.setSpacing(12); self.edits = {}
        head = lambda t: (l := QLabel(tr(t)), f := l.font(), f.setPixelSize(19), f.setWeight(QFont.DemiBold), l.setFont(f), v.addWidget(l))
        def form(): f = QFormLayout(); f.setSpacing(9); f.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow); v.addLayout(f); return f
        head('Your console and games'); f = form()
        for key, label, hint in (('keys', 'prod.keys of your console', ''), ('firmware', 'Firmware (.nca)', 'optional: only some games read it')):
            e = self.edits[key] = QLineEdit(); e.setPlaceholderText(tr(hint) if hint else ''); e.editingFinished.connect(lambda k=key: self.save_path(k))
            w = path_row(e, lambda _=False, k=key: self.pick(k), *((self.pick_zip, 'ZIP…') if key == 'firmware' else ())); w.findChild(QPushButton).setText(tr('Browse…')); f.addRow(tr(label), w)
        self.fw = muted(QLabel('')); self.fw.hide(); f.addRow('', self.fw)
        self.roots = QListWidget(); self.roots.setFixedHeight(84); add, rem = QPushButton(tr('Add…')), QPushButton(tr('Remove')); add.clicked.connect(self.add_root); rem.clicked.connect(self.remove_root)
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); b = QVBoxLayout(); b.addWidget(add); b.addWidget(rem); b.addStretch(1); h.addWidget(self.roots, 1); h.addLayout(b); f.addRow(tr('Game folders'), w)
        self.need = muted(QLabel('')); self.tools_btn = QPushButton(tr('Download tools')); self.tools_btn.clicked.connect(self.get_tools); h = QHBoxLayout(); h.addWidget(self.need, 1); h.addWidget(self.tools_btn); v.addLayout(h)
        v.addSpacing(10); head('Descriptions and pictures'); link = lambda url, t: f'<a style="color:{theme.BLUE}" href="{url}">{t}</a>'
        def about(t): l = muted(QLabel(t)); l.setTextFormat(Qt.RichText); l.setOpenExternalLinks(True); v.addWidget(l)
        about(tr("Optional: one service is enough, and two fill each other's gaps. Only the games' names and these logins are sent."))
        about('<b>IGDB.</b> ' + tr('Free, texts in English. Log in at {link} with a Twitch account that has two-factor authentication on, register an application (redirect URL http://localhost, client type Confidential) and click New Secret.',
                                   link=link('https://dev.twitch.tv/console/apps/create', 'dev.twitch.tv')))
        self._logins(form(), IGDB)
        about('<b>ScreenScraper.</b> ' + tr('Texts in several languages. It answers an app only with a developer ID, which you ask for on its forum: {link}. Your own login only raises the daily limit.', link=link('https://www.screenscraper.fr/webapi2.php', 'screenscraper.fr')))
        self._logins(form(), SCRAPER)
        w = QWidget(); h = QHBoxLayout(w); h.addStretch(1); h.addWidget(self.box, 20); h.addStretch(1); w2 = QWidget(); o = QVBoxLayout(w2); o.setContentsMargins(0, 0, 0, 0); o.addWidget(w); o.addStretch(1)
        s = QScrollArea(); s.setWidgetResizable(True); s.setWidget(w2); w2.setAutoFillBackground(False); s.viewport().setAutoFillBackground(False); return s

    def _logins(self, form, fields):
        for key, label in fields:
            e = self.edits[key] = QLineEdit(); e.setEchoMode(QLineEdit.Password if key in config.SECRET else QLineEdit.Normal); e.editingFinished.connect(lambda k=key: self.save_login(k)); form.addRow(tr(label), e)

    # ---- settings ----
    def load_settings(self):
        c = config.load()
        for k, e in self.edits.items(): e.setText(c[k])
        self.roots.clear(); self.roots.addItems(config.game_roots(c))
        i = self.language.findData(c['language']); self.language.setCurrentIndex(max(i, 0)); self.show_need(first=True)

    def save_path(self, key):
        v = self.edits[key].text().strip()
        if v == config.load()[key]: return
        config.set_value(key, v); self.show_need()
        if key == 'firmware': self.check_firmware()
        else: self.scan()
        if self.win: self.win.setup.load()

    def save_login(self, key):
        v = self.edits[key].text().strip()
        if v != config.load()[key]: config.set_value(key, v); self.tried.clear(); self.scan()   # the scan says which games to ask for

    def pick(self, key):
        e = self.edits[key]; at = e.text() or str(Path.home())
        p = QFileDialog.getOpenFileName(self, 'prod.keys', at, 'prod.keys (*.keys);;* (*)')[0] if key == 'keys' else QFileDialog.getExistingDirectory(self, tr('Firmware (.nca)'), at if Path(at).is_dir() else str(Path(at).parent))
        if p: e.setText(p); self.save_path(key)

    def pick_zip(self, _=False):
        e = self.edits['firmware']; p = QFileDialog.getOpenFileName(self, tr('Firmware (.nca)'), e.text() or str(Path.home()), 'ZIP (*.zip)')[0]
        if p: e.setText(p); self.save_path('firmware')

    def check_firmware(self):   # says at once when a folder or zip holds no firmware, not at the first build that needs it
        v = config.load()['firmware']; self.fw.setVisible(False)
        def got(o, code):
            if v != config.load()['firmware']: return   # another was chosen meanwhile
            n = (o or {}).get('files', 0); self.fw.setText(tr('{n} firmware files found.', n=n) if n else tr('No firmware files (.nca) here.') if n == 0 and o and 'error' not in o else tr('This is not a folder or a ZIP archive that can be opened.'))
            self.fw.setStyleSheet('' if n else f'color: {theme.AMBER}'); self.fw.setVisible(True)
        if v: call_json(self, ['firmware', v, '--json'], got)

    def save_roots(self): config.set_value('games', ' | '.join(self.roots.item(i).text() for i in range(self.roots.count()))); self.show_need(); self.scan()

    def add_root(self, _=False):
        d = QFileDialog.getExistingDirectory(self, tr('Game folders'), str(Path.home()))
        if d and not self.roots.findItems(d, Qt.MatchExactly): self.roots.addItem(d); self.save_roots()

    def remove_root(self, _=False):
        if self.roots.currentRow() >= 0: self.roots.takeItem(self.roots.currentRow()); self.save_roots()

    def set_missing(self, names):   # Setup's check of the tools
        self.missing = [n for n in names if 'keys' not in n.lower()]; self.show_need(); self.buttons()

    def show_need(self, first=False):
        c = config.load(); need = ([] if c['keys'] else ['prod.keys']) + ([] if config.game_roots(c) else [tr('Game folders').lower()]) + self.missing
        self.need.setText(tr('Still missing: {what}.', what=', '.join(need)) if need else tr('Keys, firmware and games stay on this computer.'))
        self.need.setStyleSheet(f'color: {theme.AMBER}' if need else ''); self.tools_btn.setVisible(bool(self.missing)); self.go.setToolTip(self.need.text() if need else '')
        if need or first: self.set_btn.setChecked(bool(need))

    def get_tools(self, _=False): self.win.tabs.setCurrentWidget(self.win.setup); self.win.setup.download()   # it asks first, with the licenses

    # ---- the device ----
    def load_targets(self):
        def got(rows, code):
            self.target.clear(); self.target.addItem(tr('The connected device'), 'connected')
            for d in rows if isinstance(rows, list) else []: self.target.addItem(f'{d["name"]} ({d["gpu"]})', d['id'])
            want = config.load()['target'] or 'connected'
            if self.target.findData(want) < 0: self.target.addItem(want, want)   # a GPU set with porter config target
            self.target.setCurrentIndex(self.target.findData(want)); self.ask_plan()
        call_json(self, ['targets', '--json'], got)

    def target_chosen(self, _): config.set_value('target', self.target.currentData()); self.ask_plan()

    def refresh(self, _=False): self.scan(); self.ask_plan()

    # ---- the games ----
    def scan(self):
        self.scans += 1; n = self.scans
        if not config.game_roots(): self.rows = []; self.fill(); self.note.setText(tr('Add a folder with your games in Settings.')); return
        self.note.setText(tr('reading the game folders…'))
        def got(o, code):
            if n != self.scans: return   # the folders changed meanwhile
            if not o or 'error' in o: self.note.setText((o or {}).get('error', 'porter library failed')); return
            self.rows = sorted(o['games'], key=lambda g: (ORDER.index(g['status']), g['name'].casefold())); self.fill()
            lines = [tr('{n} games', n=len(self.rows)) if self.rows else tr('No games found in these folders.')] + [tr('not a folder: {path}', path=r['path']) for r in o['roots'] if not r['found']]
            if u := o['unknown']: lines.append(tr('no title ID in {n} files (are the keys set?): {names}', n=len(u), names=', '.join(Path(p).name for p in u[:3]) + (' …' if len(u) > 3 else '')))
            self.note.setText('\n'.join(lines)); self.ask_info()
        call_json(self, ['library', '--json'], got)

    def fill(self):
        keep = self.game['title_id'] if self.game else ''; self.grid.blockSignals(True); self.grid.clear(); at = 0
        for i, g in enumerate(self.rows):
            it = QListWidgetItem(g['name']); it.setData(GAME, g); it.setData(Qt.AccessibleTextRole, f'{g["name"]}, {tr(STATUS[g["status"]][0])}'); it.setToolTip(html.escape(g['name'])); self.grid.addItem(it)
            if g['title_id'] == keep: at = i
        if self.rows: self.grid.setCurrentRow(at)
        self.grid.blockSignals(False); self.filter(); self.show_game(self.rows[at] if self.rows else None)

    def filter(self, _=None):
        q, st = self.search.text().strip().casefold(), self.shown.currentData()
        for i, g in enumerate(self.rows): self.grid.item(i).setHidden(g['status'] not in st or bool(q) and q not in g['name'].casefold() and q not in g['title_id'].casefold())

    def selected(self):
        i = self.grid.currentRow()
        if self.grid.selectedItems() and 0 <= i < len(self.rows): self.show_game(self.rows[i])

    # ---- what the web knows ----
    def ask_info(self):   # the games never asked for, one request at a time
        self.todo = [g['title_id'] for g in self.rows if g.get('ask') and g['title_id'] not in self.tried]; self.next_info()

    def next_info(self):
        if self.fetching or not self.todo: return
        self.fetching, tid = True, self.todo.pop(0); self.tried.add(tid)   # once a session: a source that refused is asked again at the next start
        def got(o, code):
            self.fetching = False
            if not o or 'error' in o: self.todo = []; self.tell((o or {}).get('error', 'porter info failed')); return   # a refusal or a spent allowance: the next game would get the same
            if o.get('warning'): self.tell(o['warning'])
            i = next((i for i, g in enumerate(self.rows) if g['title_id'] == tid), -1)
            if i >= 0:
                self.rows[i] = o; self.grid.item(i).setData(GAME, o)
                if self.game and self.game['title_id'] == tid: self.show_game(o)
            self.next_info()
        call_json(self, ['info', tid, '--json'], got)

    def show_whole(self, _=''): self.whole = True; self.story.setText(self.story_of(self.game))

    def story_of(self, g):   # the description in the player's language, else in English
        text = in_language((g.get('info') or {}).get('text')) or ''; e = html.escape; cut = len(text) > SHORT + 80 and not self.whole
        return '<p style="line-height:135%; margin:0">' + e(text[:SHORT].rsplit(' ', 1)[0] + '… ' if cut else text).replace('\n', '<br>') + (f'<a style="color:{theme.BLUE}" href="#">{tr("Show all")}</a>' if cut else '') + '</p>' if text else ''

    def facts_of(self, g):
        info, e = g.get('info') or {}, html.escape; ups, dlc = len(g['updates']), len(g['dlc']); have = [tr('base game')] * bool(g['base']) + ([tr('update') if ups == 1 else tr('{n} updates', n=ups)] if ups else []) + ([tr('{n} DLC', n=dlc)] if dlc else [])
        rows = ((tr('Genre'), ', '.join(genre(x) for x in in_language(info.get('genres')) or [])), (tr('Developer'), info.get('developer')), (tr('Publisher'), info.get('publisher')), (tr('Released'), (info.get('released') or '')[:4]), (tr('Players'), info.get('players')),
                (tr('Rating'), f'{info["rating"]} / 100' if info.get('rating') else ''), (tr('Contents'), ', '.join(have)), (tr('Size'), size(g['bytes'])), ('Title ID', g['title_id']))
        return '<table cellspacing="0" cellpadding="3">' + ''.join(f'<tr><td style="color:{theme.MUTED}; padding-right:14px">{e(k)}</td><td>{e(v)}</td></tr>' for k, v in rows if v) + '</table>' + (f'<p style="color:{theme.MUTED}">{tr("Description and picture: {who}", who=e(", ".join(info["sources"])))}</p>' if info else '')

    # ---- the game's page ----
    def show_game(self, g):
        same = bool(g and self.game and g['title_id'] == self.game['title_id']); self.game = g; self.page.setVisible(bool(g)); self.hero.show_game(g); self.go.setStyleSheet(theme.button(self.hero.accent))
        if not same: self.whole = False
        self.about.setText('<br>'.join(self.describe(g)) if g else ''); self.facts.setText(self.facts_of(g) if g else ''); story = self.story_of(g) if g else ''; self.story.setText(story); self.story.setVisible(bool(story)); self.opts.setVisible(bool(g) and bool(g['base']))
        st = (g or {}).get('state', {}); self.ask.setVisible(bool(st.get('package')) and not st.get('error')); self.rep.setVisible(bool(st.get('built_at')))
        for v, b in self.verdicts.items(): b.setChecked(st.get('verdict') == v)
        if not same: self.plan = None; self.no_key.hide(); self.show_mods([]); self.driver.clear(); self.why.setText(''); self.mode.setCurrentIndex(0); self.ask_plan()
        self.buttons()

    def describe(self, g):
        s, why = g['status'], g['reason']; e = html.escape
        out = [f'<span style="color:{STATUS[s][1]}"><b>{tr(STATUS[s][0]).capitalize()}</b></span>']
        if s == 'ready' and g['tested']: out.append(e(tr('Tested by nx2android: {what}', what=g['tested'])))
        elif s == 'partial': out.append(tr('Plays, with parts missing.'))
        elif s == 'mine': out.append(tr('You marked it as working. Its profile is kept.'))
        elif s == 'try': out.append(tr('Not in the nx2android list yet. A try guesses its settings from the game files; it may not start.'))
        elif s == 'failed': out.append(tr('The last try failed. You can try again or save a report.'))
        if s == 'blocked':
            known = 'There is no base game here, only updates or DLC.' if not g['base'] else 'This is a 32-bit game, and nx2kami runs 64-bit ones only.' if '32-bit' in why else \
                    'The game draws with Vulkan, which nx2kami does not support.' if 'vulkan' in why.lower() else ''
            out.append(tr(known) if known else e(tr('Reason: {why}', why=why)))
            if g['base']: out.append(tr('No setting gets past this limit.'))
        elif why: out.append(e(tr('Reason: {why}', why=why)))
        return out + [e(tr('Note: {what}', what=n)) for n in g['notes']]

    # ---- the plan of a build ----
    def ask_plan(self):
        self.asked += 1; n = self.asked
        if not self.game or not self.game['base'] or self.target.currentData() is None: return
        def got(o, code):
            if n != self.asked: return   # another game or device was chosen meanwhile
            self.error = o.get('error', '') if o else 'porter plan failed'
            self.plan = None if self.error else o
            self.show_plan(); self.buttons()
        call_json(self, ['plan', self.game['title_id'], '--for', self.target.currentData(), '--json'], got)

    def show_plan(self):
        self.driver.clear(); self.check_language(); self.check_mode(); lack = (self.plan or {}).get('missing_key'); self.no_key.setVisible(bool(lack))
        if lack: self.no_key.setText(tr('Your prod.keys is too old for this game: it needs {need}, and the newest key there is {have}. Update your Switch, dump prod.keys from it again and choose the new file in Settings.', need=lack[0], have=lack[1]))
        if not self.plan: self.why.setText(self.error); return
        d = self.plan['driver']; own = tr("the device's own driver")
        self.driver.addItem(tr('Automatic: {name}', name=d['name'] or own), '')
        for b in self.plan['drivers']: self.driver.addItem(b['name'] or own, b['id'])
        if [m['spec'] for m in self.plan['mods']] != [m['spec'] for m, _ in self.mods] or not self.mods: self.show_mods(self.plan['mods'])

    def check_language(self):   # before the build, that the game does not have the chosen language
        have, want = (self.plan or {}).get('languages') or [], self.language.currentData() or ''; lacks = bool(have and want) and want.split('-')[0] not in [c.split('-')[0] for c in have]
        self.no_lang.setVisible(lacks)
        if lacks: self.no_lang.setText(tr('The base game does not have this language. Unless an update adds it, the game is built in English or its first language.')); self.no_lang.setStyleSheet(f'color: {theme.AMBER}')

    def check_mode(self):   # docked is every game's default; some of the list were tested in handheld
        other = (self.plan or {}).get('tested_mode') == 'handheld' and self.mode.currentData() == 'docked'; self.mode_note.setVisible(other)
        if other: self.mode_note.setText(tr('nx2android tested this game in handheld mode. Choose that one if it is slow or the picture is wrong.'))

    def why_driver(self):
        if not self.plan or self.driver.currentData(): self.why.setText(''); return
        d, gpu = self.plan['driver'], self.plan['device']['gpu']
        t = {'maker': 'Your choice for {gpu}: the newest release, looked up at each build.', 'profile': "The game's profile asks for it."}.get(d['why'], 'No better driver is known for {gpu}.')
        self.why.setText(' '.join([tr(t, gpu=gpu)] + ([tr('nx2android tested this game on {gpu} with: {what}. Try that one if the picture is wrong.', gpu=gpu, what=d['tested'])] if d['tested'] else [])
                                  + ([tr('The game was tested with Turnip, which runs on Adreno only: it may draw wrongly here.')] if d['note'] else [])))

    def show_mods(self, mods):
        while self.mods_lay.count(): self.mods_lay.takeAt(0).widget().deleteLater()
        self.mods, ticked = [], set((self.game or {}).get('state', {}).get('mods', []))   # what the last build had
        for m in mods:
            why = {'executable': tr("replaces the game's executable: not supported"), 'archive': tr("unpack this archive into the game's folder first")}.get(m['code'], tr('cannot be read: {why}', why=m['problem']) if m['problem'] else '')
            b = QCheckBox(m['name'].replace('&', '&&') + (f' ({tr("translation")})' if m['translation'] else '')); b.setEnabled(not why); b.setChecked(not why and m['spec'] in ticked); b.setToolTip(m['spec'])
            self.mods_lay.addWidget(b); self.mods.append((m, b))
            if why: w = QLabel(why); w.setWordWrap(True); w.setIndent(22); w.setStyleSheet(f'color: {RED}'); w.setTextFormat(Qt.PlainText); self.mods_lay.addWidget(w)
        if not mods: w = QLabel(tr("None found in the game's folder.") if self.game and self.game['home'] else tr('Put the game in a folder of its own to use mods.')); w.setWordWrap(True); self.mods_lay.addWidget(w)

    # ---- the build ----
    def buttons(self):
        g, run = self.game, self.porter.running()
        self.go.setText(tr('Build') if not g or g['status'] in ('ready', 'partial', 'mine') or g['android'] == 'playable' else tr('Try'))
        self.go.setEnabled(bool(g and g['base'] and self.plan and not self.plan.get('missing_key')) and not run and not self.missing); self.go.setVisible(bool(g and g['base']))
        self.stop.setVisible(run); self.open.setVisible(bool(g and g['state'].get('apk'))); self.replace.setVisible(self.install.isChecked())
        for w in (self.ask, self.rep, self.opts, self.target): w.setEnabled(not run)   # a build goes on with what it was started with

    def build(self, _=False):
        if not config.load()['keys']: self.tell(tr('Set prod.keys first.')); self.set_btn.setChecked(True); return
        g = self.game; args = ['build', g['title_id'], '--for', self.target.currentData(), '--progress', 'json']
        if self.driver.currentData(): args += ['--driver', self.driver.currentData()]
        if self.language.currentData(): args += ['--language', self.language.currentData()]
        if self.mode.currentData(): args += ['--mode', self.mode.currentData()]
        for m, b in self.mods:
            if b.isEnabled() and b.isChecked(): args += ['--mod', m['spec']]
        if self.install.isChecked(): args += ['--install'] + (['--replace-signer'] if self.replace.isChecked() else [])
        self.installs = '--install' in args   # the game is not started: the player opens it when ready
        self.building, self.last_red, self.cancelled, self.t0, self.stages = g['name'], '', False, time.time(), 0
        self.log.clear(); self.overall.start(args, g['name']); self.tell(tr('starting…')); self.prog.setVisible(True); self.prog.setRange(0, 0)
        self.porter.start(args); self.buttons()

    def cancel(self, _=False): self.cancelled = True; self.porter.cancel()

    def on_event(self, ev):
        e = ev.get('ev'); self.overall.on_event(ev)
        if e in ('stage', 'step', 'progress'):
            if ev.get('n'): self.stages = ev['n']   # only a stage's first event has it
            count = f'[{ev["k"]}/{self.stages}] ' if ev.get('k') and self.stages > 1 else ''
            parts = [stage(ev.get('name', '')), step(ev.get('step') or ''), counted(ev)]
            self.tell(count + ', '.join(filter(None, parts)) + (f' ({tr("{time} left in this step", time=hms(ev["eta"]))})' if ev.get('eta') else ''))
            if ev.get('frac') is not None: self.prog.setRange(0, 1000); self.prog.setValue(int(ev['frac'] * 1000))
            else: self.prog.setRange(0, 0)
        elif e == 'say':
            msg = ev.get('msg', ''); red = msg.startswith('[RED] ')
            if red: self.last_red = msg.removeprefix('[RED] ')
            self.log.appendHtml(log_line(msg))

    def on_finished(self, code):
        took = hms(time.time() - self.t0); self.prog.setVisible(False); self.overall.stop()
        self.tell(f'{self.building}: ' + ((tr('done in {time}, the game is on the device', time=took) if self.installs else tr('done in {time}', time=took)) if code == 0 else tr('cancelled') if self.cancelled or code == 130 else
                                                tr('failed after {time}: {why}', time=took, why=self.last_red or tr('the log says why'))))
        self.buttons(); self.scan()   # its status, and whether to ask how it runs
        if self.cancelled: self.tidy()   # a stopped process could not

    def tidy(self): call_json(self, ['tidy', '--json'], lambda o, code: None)

    def open_out(self, _=False): QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self.game['state']['apk']).parent)))

    # ---- after a build ----
    def verdict(self, v):
        def got(o, code):
            if not o or 'error' in o: self.tell((o or {}).get('error', 'porter verdict failed'))
            self.scan()
        call_json(self, ['verdict', self.game['title_id'], v, '--json'], got)

    def report(self, _=False):
        d = QFileDialog.getExistingDirectory(self, tr('Folder for the report'), str(Path.home()))
        if not d: return
        def got(o, code):
            if not o or 'error' in o: self.tell((o or {}).get('error', 'porter report failed'))
            else: self.tell(tr('Report saved: {file}. It holds logs and the profile, no keys or game files.', file=o['file']))
        call_json(self, ['report', self.game['title_id'], '--out', d, '--json'], got)
