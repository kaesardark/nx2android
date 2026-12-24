# The Library tab: the games in the player's folders (porter library), what a build for the chosen device would use (porter plan), the build itself (porter build), and how it went
# (porter verdict, porter report). All of it runs in porter; this file asks and shows.
import html, os, time
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
                               QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from porter import config
from gui.common import LANGUAGES, hms, path_row, size
from gui.i18n import tr
from gui.runner import Porter, call_json

STATUS = {'ready': ('playable', '#2e7d32'), 'mine': ('works for you', '#2e7d32'), 'partial': ('partly works', '#b85c00'), 'try': ('can be tried', '#1565c0'),
          'failed': ('last try failed', '#c62828'), 'blocked': ('will not run', '#757575')}
ORDER = list(STATUS)
RED = '#c62828'


class LibraryTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win, self.rows, self.game, self.plan, self.result, self.asked, self.scans, self.missing, self.error, self.building = win, [], None, None, None, 0, 0, [], '', ''
        self.t0, self.cancelled, self.last_red = 0, False, ''
        self.porter = Porter(self); self.porter.event.connect(self.on_event); self.porter.finished.connect(self.on_finished)
        v = QVBoxLayout(self); v.addWidget(self._settings()); v.addLayout(self._bar())
        self.note = QLabel(''); self.note.setWordWrap(True); self.note.setTextFormat(Qt.PlainText); v.addWidget(self.note)
        split = QSplitter(Qt.Horizontal); split.addWidget(self._table()); split.addWidget(self._details()); split.setStretchFactor(0, 3); split.setStretchFactor(1, 2); split.setSizes([620, 460])
        v.addWidget(split, 1)
        self.step = QLabel(''); self.step.setWordWrap(True); self.prog = QProgressBar(); self.prog.setRange(0, 1000); self.prog.setVisible(False)
        self.log_btn = QPushButton(tr('Log')); self.log_btn.setCheckable(True)
        row = QHBoxLayout(); row.addWidget(self.step, 1); row.addWidget(self.prog, 1); row.addWidget(self.log_btn); v.addLayout(row)
        self.log = QPlainTextEdit(); self.log.setReadOnly(True); self.log.setFont(QFont('Consolas' if os.name == 'nt' else 'monospace', 9)); self.log.setMaximumBlockCount(20000)
        self.log.setMaximumHeight(170); self.log.setVisible(False); self.log_btn.toggled.connect(self.log.setVisible); v.addWidget(self.log)
        self.load_settings(); self.show_game(None); self.load_targets(); self.scan()

    # ---- the parts of the tab ----
    def _settings(self):
        self.box = QGroupBox(tr('Settings (once)')); f = QFormLayout(self.box); self.edits = {}
        for key, label, hint in (('keys', 'prod.keys of your console', ''), ('firmware', 'Firmware folder (.nca)', 'optional: only some games read it')):
            e = self.edits[key] = QLineEdit(); e.setPlaceholderText(tr(hint) if hint else ''); e.editingFinished.connect(lambda k=key: self.save_path(k))
            w = path_row(e, lambda _=False, k=key: self.pick(k)); w.findChild(QPushButton).setText(tr('Browse…')); f.addRow(tr(label), w)
        self.roots = QListWidget(); self.roots.setMaximumHeight(64); add, rem = QPushButton(tr('Add…')), QPushButton(tr('Remove'))
        add.clicked.connect(self.add_root); rem.clicked.connect(self.remove_root)
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); b = QVBoxLayout(); b.addWidget(add); b.addWidget(rem); b.addStretch(1); h.addWidget(self.roots, 1); h.addLayout(b)
        f.addRow(tr('Game folders'), w)
        self.need = QLabel(''); self.need.setWordWrap(True); self.tools_btn = QPushButton(tr('Download tools')); self.tools_btn.clicked.connect(self.get_tools)
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.addWidget(self.need, 1); h.addWidget(self.tools_btn); f.addRow('', w)
        return self.box

    def _bar(self):
        self.target = QComboBox(); self.target.setMinimumWidth(300); self.target.activated.connect(self.target_chosen)
        self.search = QLineEdit(); self.search.setPlaceholderText(tr('Search')); self.search.setClearButtonEnabled(True); self.search.textChanged.connect(self.filter)
        self.refresh_btn = QPushButton(tr('Refresh')); self.refresh_btn.clicked.connect(self.refresh)
        self.set_btn = QPushButton(tr('Settings…')); self.set_btn.setCheckable(True); self.set_btn.toggled.connect(self.box.setVisible)
        h = QHBoxLayout(); h.addWidget(QLabel(tr('Build for:'))); h.addWidget(self.target); h.addWidget(self.search, 1); h.addWidget(self.refresh_btn); h.addWidget(self.set_btn)
        return h

    def _table(self):
        t = self.table = QTableWidget(0, 4); t.setHorizontalHeaderLabels([tr('Status'), tr('Game'), tr('Contents'), tr('Size')]); t.verticalHeader().setVisible(False)
        t.setEditTriggers(QTableWidget.NoEditTriggers); t.setSelectionBehavior(QTableWidget.SelectRows); t.setSelectionMode(QTableWidget.SingleSelection); t.setShowGrid(False)
        t.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel); hh = t.horizontalHeader(); hh.setHighlightSections(False)
        for i in range(4): hh.setSectionResizeMode(i, QHeaderView.Stretch if i == 1 else QHeaderView.ResizeToContents)
        t.itemSelectionChanged.connect(self.selected)
        return t

    def _details(self):
        inner = QWidget(); v = QVBoxLayout(inner)
        self.title = QLabel(''); self.title.setWordWrap(True); f = self.title.font(); f.setPointSize(f.pointSize() + 3); f.setBold(True); self.title.setFont(f); v.addWidget(self.title)
        self.about = QLabel(''); self.about.setWordWrap(True); self.about.setTextFormat(Qt.RichText); self.about.setTextInteractionFlags(Qt.TextSelectableByMouse); v.addWidget(self.about)
        self.opts = QWidget(); o = QVBoxLayout(self.opts); o.setContentsMargins(0, 0, 0, 0)
        form = QFormLayout(); self.driver, self.language, self.mode = QComboBox(), QComboBox(), QComboBox()
        for c in (self.driver, self.language, self.mode): c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); c.setMinimumContentsLength(12)
        self.driver.currentIndexChanged.connect(lambda _: self.why_driver())
        for code, name in LANGUAGES: self.language.addItem(name, code)
        for text, val in (('As recommended', ''), ('Docked (1080p)', 'docked'), ('Handheld (720p, faster)', 'handheld')): self.mode.addItem(tr(text), val)
        self.why = QLabel(''); self.why.setWordWrap(True); self.why.setStyleSheet('color: palette(placeholder-text)')
        form.addRow(tr('Driver'), self.driver); form.addRow('', self.why); form.addRow(tr('Game language'), self.language); form.addRow(tr('Mode'), self.mode); o.addLayout(form)
        self.mods_box = QGroupBox(tr('Translations and mods')); self.mods_lay = QVBoxLayout(self.mods_box); o.addWidget(self.mods_box); self.mods = []
        self.install = QCheckBox(tr('Install and start on the device')); self.install.setChecked(True); self.install.toggled.connect(lambda _: self.buttons()); o.addWidget(self.install)
        self.replace = QCheckBox(tr('Replace an app signed with another key (deletes its saves)')); o.addWidget(self.replace); v.addWidget(self.opts)
        h = QHBoxLayout(); self.go = QPushButton(tr('Build')); self.go.setMinimumHeight(36); f = self.go.font(); f.setBold(True); self.go.setFont(f); self.go.clicked.connect(self.build)
        self.stop = QPushButton(tr('Cancel')); self.stop.clicked.connect(self.cancel); self.open = QPushButton(tr('Open folder')); self.open.clicked.connect(self.open_out)
        h.addWidget(self.go, 1); h.addWidget(self.stop); h.addWidget(self.open); v.addLayout(h)
        self.ask = QGroupBox(tr('How does it run?')); h = QHBoxLayout(self.ask); self.verdicts = {}
        for text, val in (('Works', 'works'), ('Has problems', 'issues'), ('Does not start', 'fails')):
            b = self.verdicts[val] = QPushButton(tr(text)); b.setCheckable(True); b.clicked.connect(lambda _=False, x=val: self.verdict(x)); h.addWidget(b)
        v.addWidget(self.ask)
        self.rep = QPushButton(tr('Save report…')); self.rep.clicked.connect(self.report); v.addWidget(self.rep, 0, Qt.AlignLeft); v.addStretch(1)
        s = QScrollArea(); s.setWidgetResizable(True); s.setWidget(inner); s.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); s.setMinimumWidth(380)
        return s

    # ---- settings ----
    def load_settings(self):
        c = config.load()
        for k, e in self.edits.items(): e.setText(c[k])
        self.roots.clear(); self.roots.addItems(config.game_roots(c))
        i = self.language.findData(c['language']); self.language.setCurrentIndex(max(i, 0)); self.show_need(first=True)

    def save_path(self, key):
        v = self.edits[key].text().strip()
        if v == config.load()[key]: return
        config.set_value(key, v); self.show_need(); self.scan()
        if self.win: self.win.setup.load()

    def pick(self, key):
        e = self.edits[key]; at = e.text() or str(Path.home())
        p = QFileDialog.getOpenFileName(self, 'prod.keys', at, 'prod.keys (*.keys);;* (*)')[0] if key == 'keys' else QFileDialog.getExistingDirectory(self, tr('Firmware folder (.nca)'), at)
        if p: e.setText(p); self.save_path(key)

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
        self.need.setStyleSheet(f'color: {RED}' if need else ''); self.tools_btn.setVisible(bool(self.missing))
        if need or first: self.set_btn.setChecked(bool(need)); self.box.setVisible(bool(need))

    def get_tools(self, _=False): self.win.tabs.setCurrentWidget(self.win.setup); self.win.setup.download()   # it asks first, with the licenses

    # ---- the device ----
    def load_targets(self):
        def got(rows, code):
            self.target.clear(); self.target.addItem(tr('The connected device'), 'connected')
            for d in rows if isinstance(rows, list) else []: self.target.addItem(f'{d["name"]} · {d["gpu"]}', d['id'])
            want = config.load()['target'] or 'connected'
            if self.target.findData(want) < 0: self.target.addItem(want, want)   # a GPU set with porter config target
            self.target.setCurrentIndex(self.target.findData(want)); self.ask_plan()
        call_json(self, ['targets', '--json'], got)

    def target_chosen(self, _): config.set_value('target', self.target.currentData()); self.ask_plan()

    def refresh(self, _=False): self.scan(); self.ask_plan()

    # ---- the games ----
    def scan(self):
        self.scans += 1; n = self.scans
        if not config.game_roots(): self.rows = []; self.fill(); self.note.setText(tr('Add a folder with your games in the settings above.')); return
        self.note.setText(tr('reading the game folders…'))
        def got(o, code):
            if n != self.scans: return   # the folders changed meanwhile
            if not o or 'error' in o: self.note.setText((o or {}).get('error', 'porter library failed')); return
            self.rows = sorted(o['games'], key=lambda g: (ORDER.index(g['status']), g['name'].casefold())); self.fill()
            lines = [tr('{n} games', n=len(self.rows)) if self.rows else tr('No games found in these folders.')] + [tr('not a folder: {path}', path=r['path']) for r in o['roots'] if not r['found']]
            if u := o['unknown']: lines.append(tr('no title ID in {n} files (are the keys set?): {names}', n=len(u), names=', '.join(Path(p).name for p in u[:3]) + (' …' if len(u) > 3 else '')))
            self.note.setText('\n'.join(lines))
        call_json(self, ['library', '--json'], got)

    def fill(self):
        keep = self.game['title_id'] if self.game else ''
        self.table.blockSignals(True); self.table.clearSelection(); self.table.setRowCount(len(self.rows)); at = -1
        for i, g in enumerate(self.rows):
            text, colour = STATUS[g['status']]; ups, dlc = len(g['updates']), len(g['dlc'])
            parts = [tr('base game')] * bool(g['base']) + ([tr('update') if ups == 1 else tr('{n} updates', n=ups)] if ups else []) + ([tr('{n} DLC', n=dlc)] if dlc else [])
            for j, s in enumerate((tr(text), g['name'], ' + '.join(parts), size(g['bytes']))):
                it = QTableWidgetItem(s); it.setToolTip(g['title_id'] if j == 1 else s)
                if j == 0: it.setForeground(QColor(colour))
                if j == 3: it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(i, j, it)
            if g['title_id'] == keep: at = i
        if at >= 0: self.table.selectRow(at)
        self.table.blockSignals(False); self.filter(); self.show_game(self.rows[at] if at >= 0 else None)

    def filter(self, _=''):
        q = self.search.text().strip().casefold()
        for i, g in enumerate(self.rows): self.table.setRowHidden(i, bool(q) and q not in g['name'].casefold() and q not in g['title_id'].casefold())

    def selected(self):
        i = self.table.currentRow(); self.show_game(self.rows[i] if self.table.selectedItems() and 0 <= i < len(self.rows) else None)

    def show_game(self, g):
        same = bool(g and self.game and g['title_id'] == self.game['title_id']); self.game = g; self.title.setText(g['name'] if g else tr('Choose a game.'))
        self.about.setText('<br>'.join(self.describe(g)) if g else ''); self.opts.setVisible(bool(g) and bool(g['base']))
        st = (g or {}).get('state', {}); self.ask.setVisible(bool(st.get('package')) and not st.get('error')); self.rep.setVisible(bool(st.get('built_at')))
        for v, b in self.verdicts.items(): b.setChecked(st.get('verdict') == v)
        if not same: self.plan = None; self.show_mods([]); self.driver.clear(); self.why.setText(''); self.mode.setCurrentIndex(0); self.ask_plan()
        self.buttons()

    def describe(self, g):
        s, why = g['status'], g['reason']; e = html.escape
        out = [f'<span style="color:{STATUS[s][1]}"><b>{tr(STATUS[s][0])}</b></span> · {g["title_id"]}']
        if s == 'ready' and g['tested']: out.append(e(tr('Tested by nx2android: {what}', what=g['tested'])))
        elif s == 'partial': out.append(tr('Plays, with parts missing.'))
        elif s == 'mine': out.append(tr('You marked it as working. Its profile is kept.'))
        elif s == 'try': out.append(tr('Not in the nx2android list yet. A try guesses its settings from the game files; it may not start.'))
        elif s == 'failed': out.append(tr('The last try failed. You can try again or save a report.'))
        if s == 'blocked':
            known = 'There is no base game here, only updates or DLC.' if not g['base'] else 'This is a 32-bit game, and nx2android runs 64-bit ones only.' if '32-bit' in why else \
                    'The game draws with Vulkan, which nx2android does not support.' if 'vulkan' in why.lower() else ''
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
        self.driver.clear()
        if not self.plan: self.why.setText(self.error); return
        d = self.plan['driver']; own = tr("the device's own driver")
        self.driver.addItem(tr('Automatic: {name}', name=d['name'] or own), '')
        for b in self.plan['drivers']: self.driver.addItem(b['name'] or own, b['id'])
        self.mode.setItemText(0, tr('As recommended') + (f' ({tr("recommended here: handheld")})' if self.plan['settings'].get('docked') == '0' else ''))
        if [m['spec'] for m in self.plan['mods']] != [m['spec'] for m, _ in self.mods] or not self.mods: self.show_mods(self.plan['mods'])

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
        self.go.setEnabled(bool(g and g['base'] and self.plan) and not run and not self.missing); self.go.setVisible(bool(g and g['base']))
        self.stop.setVisible(run); self.open.setVisible(bool(g and g['state'].get('apk'))); self.replace.setVisible(self.install.isChecked())
        for w in (self.ask, self.rep): w.setEnabled(not run)

    def build(self, _=False):
        if not config.load()['keys']: self.step.setText(tr('Set prod.keys first.')); self.set_btn.setChecked(True); return
        g = self.game; args = ['build', g['title_id'], '--for', self.target.currentData(), '--progress', 'json']
        if self.driver.currentData(): args += ['--driver', self.driver.currentData()]
        if self.language.currentData(): args += ['--language', self.language.currentData()]
        if self.mode.currentData(): args += ['--mode', self.mode.currentData()]
        for m, b in self.mods:
            if b.isEnabled() and b.isChecked(): args += ['--mod', m['spec']]
        if self.install.isChecked(): args += ['--install', '--launch'] + (['--replace-signer'] if self.replace.isChecked() else [])
        self.building, self.last_red, self.cancelled, self.t0 = g['name'], '', False, time.time()
        self.log.clear(); self.step.setText(f'{g["name"]}: {tr("starting…")}'); self.prog.setVisible(True); self.prog.setRange(0, 0)
        self.porter.start(args); self.buttons()

    def cancel(self, _=False): self.cancelled = True; self.porter.cancel()

    def on_event(self, ev):
        e = ev.get('ev')
        if e in ('stage', 'step', 'progress'):
            count = f'[{ev["k"]}/{ev["n"]}] ' if ev.get('k') and ev.get('n') else ''
            self.step.setText(f'{self.building}: {count}{ev.get("name", "")}' + (f' · {ev["step"]}' if ev.get('step') else '') + (f' · {hms(ev["eta"])}' if ev.get('eta') else ''))
            if ev.get('frac') is not None: self.prog.setRange(0, 1000); self.prog.setValue(int(ev['frac'] * 1000))
            else: self.prog.setRange(0, 0)
        elif e == 'say':
            msg = ev.get('msg', ''); red = msg.startswith('[RED] ')
            if red: self.last_red = msg.removeprefix('[RED] ')
            self.log.appendHtml(f'<span style="color:{RED if red else "inherit"}">{html.escape(msg.removeprefix("[RED] ")).replace(chr(10), "<br>")}</span>')

    def on_finished(self, code):
        took = hms(time.time() - self.t0); self.prog.setVisible(False)
        self.step.setText(f'{self.building}: ' + (tr('done in {time}', time=took) if code == 0 else tr('cancelled') if self.cancelled or code == 130 else
                                                tr('failed after {time}: {why}', time=took, why=self.last_red or tr('the log says why'))))
        self.buttons(); self.scan()   # its status, and whether to ask how it runs

    def open_out(self, _=False): QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self.game['state']['apk']).parent)))

    # ---- after a build ----
    def verdict(self, v):
        def got(o, code):
            if not o or 'error' in o: self.step.setText((o or {}).get('error', 'porter verdict failed'))
            self.scan()
        call_json(self, ['verdict', self.game['title_id'], v, '--json'], got)

    def report(self, _=False):
        d = QFileDialog.getExistingDirectory(self, tr('Folder for the report'), str(Path.home()))
        if not d: return
        def got(o, code):
            if not o or 'error' in o: self.step.setText((o or {}).get('error', 'porter report failed'))
            else: self.step.setText(tr('Report saved: {file}. It holds logs and the profile, no keys or game files.', file=o['file']))
        call_json(self, ['report', self.game['title_id'], '--out', d, '--json'], got)
