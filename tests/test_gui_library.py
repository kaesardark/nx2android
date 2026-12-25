"""The Library tab through real Qt widgets, with porter's answers made up: no processes, game files or devices"""
import os, re, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
try:
    from PySide6.QtCore import QSize, Qt
    from PySide6.QtGui import QResizeEvent
    from PySide6.QtWidgets import QAbstractButton, QApplication, QGroupBox, QHeaderView, QLabel, QLineEdit, QWidget
except ImportError:
    QApplication = None
if QApplication is not None:
    from gui import i18n, library, theme
from porter import config

A, B, C = '0100AAAAAAAA0000', '0100BBBBBBBB0000', '0100CCCCCCCC0000'


def game(tid, name, status, **kw):
    return {**dict(title_id=tid, name=name, status=status, android='', tested='', reason='', base='b.nsp', updates=['u'], dlc=[], bytes=1 << 30, home='/g', notes=[], state={}), **kw}


def mod(name, code='', translation=False): return dict(name=name, spec=f'/g/{name}', translation=translation, code=code, problem='x' if code else '')


@unittest.skipIf(QApplication is None, 'PySide6 is needed for the GUI tests')
class Library(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='nx2a_gui_lib_'); self.addCleanup(t.cleanup)
        self.calls, self.games = [], [game(A, 'Wolf', 'try'), game(B, 'Ready', 'ready', android='playable', tested='1.0'), game(C, 'Old', 'blocked', reason='Old is a 32-bit (AArch32) Switch game')]
        self.mods = [mod('Русификатор', translation=True), mod('Bad', 'executable'), mod('x.rar', 'archive')]
        for p in (patch.dict(os.environ, NX2A_HOME=t.name, NX2A_LANG='ru'), patch.object(library, 'call_json', self.answer)): p.start(); self.addCleanup(p.stop)
        config.set_value('keys', '/k/prod.keys'); config.set_value('games', '/g'); config.set_value('target', 'rp6')

    def answer(self, parent, args, done, failed=None):
        self.calls.append(args); kind = args[0]
        if kind == 'targets': done([dict(id='rp6', name='Retroid Pocket 6', gpu='Adreno 740'), dict(id='s26', name='S26', gpu='Adreno 840')], 0)
        elif kind == 'library': done(dict(roots=[dict(path='/g', found=True)], games=self.games, unknown=[]), 0)
        elif kind == 'plan':
            if args[3] == 'connected': done({'error': 'no device connected'}, 1)
            else: done(dict(title_id=args[1], listed=False, device=dict(id=args[3], name='D', gpu='Adreno 740'), driver=dict(build='k', name='Turnip R8', why='maker', tested='KIMCHI', note=''),
                            drivers=[dict(id='system', name=''), dict(id='k', name='Turnip R8')], settings={}, mods=self.mods), 0)
        elif kind == 'info': done(self.info(args[1]), 0)
        elif kind == 'firmware': done(self.firmware, 0)
        else: done(dict(game(args[1], 'Wolf', 'mine'), file='/r.zip'), 0)

    def tab(self, tid=A):
        t = library.LibraryTab(None); t.grid.setCurrentRow(next(i for i, g in enumerate(t.rows) if g['title_id'] == tid)); return t

    def started(self, t):
        with patch.object(t.porter, 'start') as s: t.build()
        return s.call_args[0][0]

    def test_a_translation_goes_into_the_build_only_when_ticked(self):
        t = self.tab(); self.assertEqual([b.isEnabled() for _, b in t.mods], [True, False, False]); self.assertFalse(t.mods[0][1].isChecked())
        self.assertNotIn('--mod', self.started(t)); t.mods[0][1].setChecked(True); a = self.started(t)
        self.assertEqual(a[:4], ['build', A, '--for', 'rp6']); self.assertEqual(a[a.index('--mod') + 1], '/g/Русификатор'); self.assertEqual(a.count('--mod'), 1); self.assertIn('--install', a); self.assertNotIn('--launch', a)

    def test_a_game_the_keys_are_too_old_for_says_so_and_cannot_be_built(self):
        t = self.tab(); self.assertTrue(t.go.isEnabled() and t.no_key.isHidden()); t.plan['missing_key'] = ['master_key_16', 'master_key_15']; t.show_plan(); t.buttons()
        self.assertFalse(t.go.isEnabled() or t.no_key.isHidden()); self.assertIn('master_key_16', t.no_key.text()); t.grid.setCurrentRow((t.grid.currentRow() + 1) % 3); self.assertTrue(t.no_key.isHidden())

    def test_the_end_says_the_game_is_on_the_device_only_after_an_install(self):
        for on in (True, False):
            t = self.tab(); t.install.setChecked(on); self.started(t)
            with patch.object(t, 'tell') as say, patch.object(t, 'scan'): t.on_finished(0)
            self.assertEqual('on the device' in say.call_args[0][0] or 'на устройство' in say.call_args[0][0], on)

    def test_the_driver_is_automatic_with_its_reason_until_another_is_chosen(self):
        t = self.tab(); self.assertIn('Turnip R8', t.driver.currentText()); self.assertIn('Adreno 740', t.why.text()); self.assertIn('KIMCHI', t.why.text()); self.assertNotIn('--driver', self.started(t))
        t.driver.setCurrentIndex(1); a = self.started(t); self.assertEqual(a[a.index('--driver') + 1], 'system')

    def test_try_or_build(self):
        self.assertEqual(self.tab(A).go.text(), 'Попробовать'); self.assertEqual(self.tab(B).go.text(), 'Собрать')

    def test_a_blocked_game_says_why_in_the_players_language(self): self.assertIn('32-битная', self.tab(C).about.text())

    def test_no_connected_device_disables_the_build_and_says_so(self):
        config.set_value('target', 'connected'); t = self.tab(); self.assertFalse(t.go.isEnabled()); self.assertEqual(t.why.text(), 'no device connected')

    def test_the_question_comes_after_a_build_and_its_answer_goes_to_porter(self):
        t = self.tab(); self.assertTrue(t.ask.isHidden()); self.games[0]['state'] = dict(package='p', error='', built_at='x', apk='/a/x.apk'); t.scan(); self.assertFalse(t.ask.isHidden())
        t.verdicts['works'].click(); self.assertIn(['verdict', A, 'works', '--json'], self.calls)

    def test_settings_open_only_while_something_is_missing(self):
        t = self.tab(); self.assertFalse(t.set_btn.isChecked()); t.set_missing(['Android NDK']); self.assertEqual(t.body.currentIndex(), 1); self.assertIn('Android NDK', t.need.text()); self.assertFalse(t.go.isEnabled())
        config.set_value('keys', ''); t = library.LibraryTab(None); self.assertEqual(t.body.currentIndex(), 1); self.assertIn('prod.keys', t.need.text())

    def test_a_failed_build_shows_the_last_reason(self):
        t = self.tab(); self.started(t); t.on_event({'ev': 'say', 'msg': '[RED] <no> shaders'}); t.on_finished(1); self.assertIn('<no> shaders', t.step.text())

    def test_the_web_is_asked_once_for_each_game_that_wants_it(self):
        self.tab(); self.assertFalse([c for c in self.calls if c[0] == 'info']); self.games[0]['ask'] = self.games[2]['ask'] = True
        self.info = lambda tid: {**next(g for g in self.games if g['title_id'] == tid), 'ask': False, 'info': dict(text={'en': 'A <b>wolf</b>. ' * 60}, genres={'en': ['Adventure']}, rating='80', released='2014-07-08', sources=['IGDB'])}
        t = self.tab(); asked = lambda: [c[1] for c in self.calls if c[0] == 'info']; self.assertEqual(asked(), [A, C]); self.assertIn('&lt;b&gt;', t.story.text())
        for s in ('Приключение', '2014', '80 / 100', 'IGDB'): self.assertIn(s, t.facts.text())
        n = len(t.story.text()); t.show_whole(); self.assertGreater(len(t.story.text()), n); t.scan(); self.assertEqual(len(asked()), 2)
        t.edits['igdb_id'].setText('x'); t.save_login('igdb_id'); self.assertEqual((config.load()['igdb_id'], len(asked())), ('x', 4))   # new credentials: asked again

    def test_a_refusal_ends_the_asking_and_a_warning_does_not(self):
        for g in self.games: g['ask'] = True
        self.info = lambda tid: {'error': 'ScreenScraper: refused'}; t = self.tab(); self.assertEqual(len([c for c in self.calls if c[0] == 'info']), 1); self.assertIn('refused', t.step.text()); self.assertFalse(t.strip.isHidden())
        self.calls.clear(); self.info = lambda tid: dict(game(tid, 'Wolf', 'try'), warning='ScreenScraper: closed'); t = self.tab(); self.assertEqual(len([c for c in self.calls if c[0] == 'info']), 3); self.assertIn('closed', t.step.text())

    def test_a_chosen_firmware_zip_is_saved_and_checked_at_once(self):
        t = self.tab(); row = [b for b in t.edits['firmware'].parent().findChildren(library.QPushButton) if b.text() == 'ZIP…']; self.assertEqual(len(row), 1); self.assertTrue(t.fw.isHidden())
        for self.firmware, want in ((dict(files=238), '238'), (dict(files=0), 'здесь нет'), (dict(error='x'), 'не ZIP')):
            with patch.object(library.QFileDialog, 'getOpenFileName', return_value=(f'/f/{want}.zip', '')): row[0].click()
            self.assertEqual((config.load()['firmware'], self.calls[-1]), (f'/f/{want}.zip', ['firmware', f'/f/{want}.zip', '--json'])); self.assertIn(want, t.fw.text()); self.assertFalse(t.fw.isHidden())

    def test_a_build_can_be_stopped_from_the_strip_on_any_page(self):
        t = self.tab(); self.assertTrue(t.stop.isHidden()); self.assertIs(t.stop.parent(), t.strip)
        with patch.object(t.porter, 'start'), patch.object(t.porter, 'running', return_value=True), patch.object(t.porter, 'cancel') as c:
            t.build(); self.assertFalse(t.stop.isHidden() or t.strip.isHidden()); t.set_btn.setChecked(True); t.grid.setCurrentRow(1); self.assertFalse(t.stop.isHidden() or t.strip.isHidden()); t.stop.click(); c.assert_called_once()
        t.on_finished(1); self.assertTrue(t.stop.isHidden()); self.assertIn('отменено', t.step.text())

    def test_a_stopped_build_is_tidied_up(self):
        t = self.tab(); self.assertEqual(self.calls.count(['tidy', '--json']), 1); t.building, t.t0, t.cancelled = 'Wolf', 0, False; t.on_finished(1); self.assertEqual(self.calls.count(['tidy', '--json']), 1)
        t.cancelled = True; t.on_finished(1); self.assertEqual(self.calls.count(['tidy', '--json']), 2)

    def test_docked_is_the_default_and_a_game_tested_in_handheld_says_so(self):
        t = self.tab(); self.assertEqual(t.mode.currentData(), 'docked'); self.assertTrue(t.mode_note.isHidden())
        with patch.object(t.porter, 'start') as start: t.build(); a = start.call_args[0][0]; self.assertEqual(a[a.index('--mode') + 1], 'docked')
        t.plan['tested_mode'] = 'handheld'; t.show_plan(); self.assertFalse(t.mode_note.isHidden()); self.assertEqual(t.mode.currentData(), 'docked')
        t.mode.setCurrentIndex(1); self.assertTrue(t.mode_note.isHidden()); self.assertEqual(t.mode.currentData(), 'handheld')

    def test_a_language_the_game_lacks_is_said_before_the_build(self):
        t = self.tab(); t.plan['languages'] = ['en-US', 'ja', 'pt-BR']; pick = lambda c: (t.language.setCurrentIndex(t.language.findData(c)), t.no_lang.isHidden())[1]
        self.assertFalse(pick('ru')); self.assertTrue(t.go.isEnabled()); self.assertTrue(pick('ja')); self.assertTrue(pick('pt')); self.assertTrue(pick('')); t.plan['languages'] = []; self.assertTrue(pick('ru'))

    def test_search_and_filter_hide_covers(self):
        t = self.tab(); hidden = lambda: [t.grid.item(i).isHidden() for i in range(3)]; names = [g['name'] for g in t.rows]; t.search.setText('wol'); self.assertEqual(hidden(), [n != 'Wolf' for n in names])
        t.search.clear(); t.shown.setCurrentIndex(3); self.assertEqual(hidden(), [n != 'Old' for n in names])

    def test_the_page_and_covers_draw_with_and_without_pictures(self):
        self.games[0].update(cover=str(REPO / 'gui/icon.png'), art='/gone.jpg'); self.games[2]['name'] = 'Оченьдлинноеназваниебезпробелов' * 3; t = self.tab(); t.resize(1200, 800)
        for i in range(3): t.grid.setCurrentRow(i); self.assertFalse(t.grab().isNull()); self.assertGreaterEqual(theme.contrast(t.hero.accent, theme.INK), 5.5)

    def test_what_a_build_was_started_with_is_locked_until_it_ends(self):
        t = self.tab(); held = (t.driver, t.language, t.mode, t.install, t.replace, t.mods_box, t.target); self.assertTrue(all(w.isEnabled() for w in held))
        with patch.object(t.porter, 'start'), patch.object(t.porter, 'running', return_value=True):
            t.build(); self.assertFalse(any(w.isEnabled() for w in held)); t.grid.setCurrentRow(1); self.assertFalse(any(w.isEnabled() for w in held)); self.assertTrue(t.grid.isEnabled() and t.stop.isEnabled())
        t.on_finished(1); self.assertTrue(all(w.isEnabled() for w in held))

    def test_the_strip_counts_what_is_done(self):
        t = self.tab(); t.on_event(dict(ev='stage', k=5, n=9, name='Vulkan shaders', step=''))
        t.on_event(dict(ev='progress', k=5, name='Vulkan shaders', step='translating 19,166 shaders', done=1200, total=19166, unit='', frac=.06, eta=62))
        self.assertEqual(t.step.text(), '[5/9] Шейдеры, перевод, 1\u00a0200 из 19\u00a0166 (до конца этапа 1:02)'); self.assertEqual(t.prog.value(), 60)
        t.on_event(dict(ev='progress', k=2, name='copy the game to this computer', done=2**30, total=2**31, unit='B')); self.assertIn('1.0 GB из 2.0 GB', t.step.text())
        t.on_event(dict(ev='step', k=3, name='rewrite', step='main, subsdk0, sdk and 1 NROs')); self.assertEqual(t.step.text(), '[3/9] Переработка кода игры')
        t.on_event(dict(ev='stage', k=1, n=1, name='copy the game to this computer', step='')); self.assertEqual(t.step.text(), 'Копирование игры на компьютер')   # numbered apart from the build's stages

    def test_the_whole_build_has_its_own_bar_and_time(self):
        t = self.tab(); self.assertTrue(t.overall.isHidden()); self.started(t); self.assertFalse(t.overall.isHidden()); w = t.overall; now = w.t0; w.clock = w.all.clock = lambda: now
        self.assertEqual(w.text.text(), 'Wolf: 0 %, прошло 0:00'); t.on_event(dict(ev='stage', k=4, n=9, name='rewrite', step='')); now += 60; t.on_event(dict(ev='stage_end', k=4, name='rewrite', elapsed=60))
        self.assertGreater(w.bar.value(), 100); self.assertRegex(w.text.text(), r'^Wolf: \d+ %, прошло 1:00, осталось примерно \d+ мин$'); t.on_finished(0); self.assertTrue(t.overall.isHidden()); self.assertFalse(w.timer.isActive())

    def test_the_log_tells_each_stage_and_is_never_silent_for_long(self):
        t = self.tab(); self.started(t); w = t.overall; now = w.t0; w.clock = w.all.clock = lambda: now; got = []; w.write = lambda s: got.append(s.split('] ', 1)[1])
        t.on_event(dict(ev='stage', k=4, n=9, name='rewrite', step='checking the inputs')); t.on_event(dict(ev='progress', k=4, name='rewrite', done=2**20, total=2**21, unit='B', frac=.5)); self.assertEqual(got, ['[4/9] Переработка кода игры…', '    проверка файлов'])
        for _ in range(65): now += 1; w.tick()
        self.assertEqual(got[2:], ['    Переработка кода игры: 1.0 MB из 2.0 MB, прошло 0:30', '    Переработка кода игры: 1.0 MB из 2.0 MB, прошло 1:00']); del got[:]
        for i in (1, 2): t.on_event(dict(ev='step', k=4, name='rewrite', step=f'{i} of 9 files on the device'))
        t.on_event(dict(ev='stage_end', k=4, name='rewrite', ok=True, summary='main', elapsed=65)); self.assertEqual(got, ['    1 of 9 files on the device', 'Переработка кода игры: готово за 1:05 (main)'])
        for _ in range(65): now += 1; w.tick()
        self.assertEqual(len(got), 2)   # between stages there is nothing to repeat

    def test_the_log_is_readable(self):
        from PySide6.QtGui import QTextCursor
        t = self.tab()
        for msg, colour in (('copying <8.6 GB>', theme.TEXT), ('[RED] no keys', theme.RED)):
            t.on_event(dict(ev='say', msg=msg)); c = t.log.textCursor(); c.movePosition(QTextCursor.End); self.assertEqual(c.charFormat().foreground().color().name(), colour); self.assertGreater(theme.contrast(colour, theme.BACK), 6)
        self.assertEqual(t.log.toPlainText(), 'copying <8.6 GB>\nno keys')

    def test_covers_fill_the_width(self):
        t = self.tab(); g = t.grid
        for width in (420, 700, 1000, 1337):
            g.resize(width, 600); g.resizeEvent(QResizeEvent(QSize(width, 600), QSize(1, 1))); cell = g.itemDelegate().side + 20; room = width - 2 * g.frameWidth() - g.verticalScrollBar().sizeHint().width() - 2
            self.assertGreaterEqual(cell, g.want + 20); self.assertLessEqual(cell * (room // (g.want + 20)), room); self.assertLess(room - cell * (room // (g.want + 20)), room // (g.want + 20))

    def test_the_other_tabs_are_in_russian_and_fit_the_smallest_window(self):
        from gui import app
        with patch.object(app, 'call_json'): w = app.Window()
        self.addCleanup(w.deleteLater); w.resize(w.minimumSize()); w.show(); w.tabs.setCurrentWidget(w.port)
        for _ in range(4): self.app.processEvents()
        self.assertLessEqual(w.port.scroll.widget().width(), w.port.scroll.viewport().width()); self.assertEqual(w.port.port_btn.text(), 'Собрать'); left = set()
        for tab in (w.port, w.setup, w.games, w.saves):
            for x in tab.findChildren(QWidget):
                texts = [x.toolTip()] + ([x.text()] if isinstance(x, (QLabel, QAbstractButton)) else [x.title()] if isinstance(x, QGroupBox) else [x.placeholderText()] if isinstance(x, QLineEdit) else [])
                left |= {s for s in texts if re.search('[A-Za-z]{2}', s) and not re.search('[А-Яа-я]', s)}
        self.assertEqual(left - {'prod.keys', 'dotnet', 'adb', 'ZIP…'}, set())
        for b in (w.port.replace_signer, w.port.touch, w.port.romfs_sd):   # the text beside its box, and no gap under it
            row = b.parent(); text = row.findChild(QLabel); self.assertLess(abs(text.y() - b.y()), 6); self.assertLess(row.height(), QLabel.heightForWidth(text, text.width()) + 12)
        self.assertTrue(all(h.defaultAlignment() & Qt.AlignLeft for h in w.tabs.findChildren(QHeaderView)))
        w.close()

    def test_every_text_has_a_russian_one(self):
        src = (REPO / 'gui/library.py').read_text(encoding='utf-8') + (REPO / 'gui/app.py').read_text(encoding='utf-8')
        used = {a or b for a, b in re.findall(r"""\btr\((?:'((?:[^'\\]|\\.)*)'|"([^"]*)")""", src)} | {t for t, _ in (*library.STATUS.values(), *library.SHOWN)} | {t for _, t in library.SCRAPER + library.IGDB} | {n for _, n in library.LANGUAGES} | {'Port', 'Games', 'Saves', 'Setup', 'Library', 'Your console and games', 'Descriptions and pictures'}
        self.assertEqual({u.replace("\\'", "'") for u in used} - set(i18n.RU), set()); fields = lambda s: set(re.findall(r'\{(\w+)\}', s))
        for en, ru in i18n.RU.items(): self.assertEqual(fields(en), fields(ru), en)


if __name__ == '__main__': unittest.main()
