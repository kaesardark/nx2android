"""The Library tab through real Qt widgets, with porter's answers made up: no processes, game files or devices"""
import os, re, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
try:
    from PySide6.QtWidgets import QApplication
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
        else: done(dict(game(args[1], 'Wolf', 'mine'), file='/r.zip'), 0)

    def tab(self, tid=A):
        t = library.LibraryTab(None); t.grid.setCurrentRow(next(i for i, g in enumerate(t.rows) if g['title_id'] == tid)); return t

    def started(self, t):
        with patch.object(t.porter, 'start') as s: t.build()
        return s.call_args[0][0]

    def test_a_translation_goes_into_the_build_only_when_ticked(self):
        t = self.tab(); self.assertEqual([b.isEnabled() for _, b in t.mods], [True, False, False]); self.assertFalse(t.mods[0][1].isChecked())
        self.assertNotIn('--mod', self.started(t)); t.mods[0][1].setChecked(True); a = self.started(t)
        self.assertEqual(a[:4], ['build', A, '--for', 'rp6']); self.assertEqual(a[a.index('--mod') + 1], '/g/Русификатор'); self.assertEqual(a.count('--mod'), 1); self.assertIn('--launch', a)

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

    def test_screenscraper_is_asked_once_per_unknown_game_and_only_with_a_developer_id(self):
        self.tab(); self.assertFalse([c for c in self.calls if c[0] == 'info']); config.set_value('ss_dev', 'd'); config.set_value('ss_dev_password', 'p'); self.games[1]['info'] = {}
        self.info = lambda tid: {**next(g for g in self.games if g['title_id'] == tid), 'info': dict(text={'en': 'A <b>wolf</b>. ' * 60}, genres={'en': ['Adventure']}, released='2014-07-08')}
        t = self.tab(); self.assertEqual([c[1] for c in self.calls if c[0] == 'info'], [A, C]); self.assertIn('&lt;b&gt;', t.story.text()); self.assertIn('Adventure', t.facts.text()); self.assertIn('2014', t.facts.text())
        n = len(t.story.text()); t.show_whole(); self.assertGreater(len(t.story.text()), n)

    def test_a_refusal_ends_the_asking_and_is_shown(self):
        config.set_value('ss_dev', 'd'); config.set_value('ss_dev_password', 'p'); self.info = lambda tid: {'error': 'ScreenScraper: refused'}
        t = self.tab(); self.assertEqual(len([c for c in self.calls if c[0] == 'info']), 1); self.assertIn('refused', t.step.text()); self.assertFalse(t.strip.isHidden())

    def test_search_and_filter_hide_covers(self):
        t = self.tab(); hidden = lambda: [t.grid.item(i).isHidden() for i in range(3)]; names = [g['name'] for g in t.rows]; t.search.setText('wol'); self.assertEqual(hidden(), [n != 'Wolf' for n in names])
        t.search.clear(); t.shown.setCurrentIndex(3); self.assertEqual(hidden(), [n != 'Old' for n in names])

    def test_the_page_and_covers_draw_with_and_without_pictures(self):
        self.games[0].update(cover=str(REPO / 'gui/icon.png'), art='/gone.jpg'); self.games[2]['name'] = 'Оченьдлинноеназваниебезпробелов' * 3; t = self.tab(); t.resize(1200, 800)
        for i in range(3): t.grid.setCurrentRow(i); self.assertFalse(t.grab().isNull()); self.assertGreaterEqual(theme.contrast(t.hero.accent, theme.INK), 5.5)

    def test_every_text_has_a_russian_one(self):
        src = (REPO / 'gui/library.py').read_text(encoding='utf-8') + (REPO / 'gui/app.py').read_text(encoding='utf-8')
        used = {a or b for a, b in re.findall(r"""\btr\((?:'((?:[^'\\]|\\.)*)'|"([^"]*)")""", src)} | {t for t, _ in (*library.STATUS.values(), *library.SHOWN)} | {t for _, t in library.SCRAPER} | {'Port', 'Games', 'Saves', 'Setup', 'Library', 'Your console and games', 'Descriptions and pictures from ScreenScraper'}
        self.assertEqual({u.replace("\\'", "'") for u in used} - set(i18n.RU), set()); fields = lambda s: set(re.findall(r'\{(\w+)\}', s))
        for en, ru in i18n.RU.items(): self.assertEqual(fields(en), fields(ru), en)


if __name__ == '__main__': unittest.main()
