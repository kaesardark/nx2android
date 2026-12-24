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
    from gui import i18n, library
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
        if kind == 'targets': done([dict(id='rp6', name='Retroid Pocket 6', gpu='Adreno 740'), dict(id='s26-exynos', name='S26', gpu='Xclipse 960')], 0)
        elif kind == 'library': done(dict(roots=[dict(path='/g', found=True)], games=self.games, unknown=[]), 0)
        elif kind == 'plan':
            if args[3] == 'connected': done({'error': 'no device connected'}, 1)
            else: done(dict(title_id=args[1], listed=False, device=dict(id=args[3], name='D', gpu='Adreno 740'), driver=dict(build='k', name='Turnip R8', why='maker', tested='KIMCHI', note=''),
                            drivers=[dict(id='system', name=''), dict(id='k', name='Turnip R8')], settings={}, mods=self.mods), 0)
        else: done(dict(game(args[1], 'Wolf', 'mine'), file='/r.zip'), 0)

    def tab(self, tid=A):
        t = library.LibraryTab(None); t.table.selectRow(next(i for i, g in enumerate(t.rows) if g['title_id'] == tid)); return t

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
        t = self.tab(); self.assertTrue(t.box.isHidden()); t.set_missing(['Android NDK']); self.assertFalse(t.box.isHidden()); self.assertIn('Android NDK', t.need.text()); self.assertFalse(t.go.isEnabled())
        config.set_value('keys', ''); t = library.LibraryTab(None); self.assertFalse(t.box.isHidden()); self.assertIn('prod.keys', t.need.text())

    def test_a_failed_build_shows_the_last_reason(self):
        t = self.tab(); self.started(t); t.on_event({'ev': 'say', 'msg': '[RED] <no> shaders'}); t.on_finished(1); self.assertIn('<no> shaders', t.step.text())

    def test_every_text_has_a_russian_one(self):
        src = (REPO / 'gui/library.py').read_text(encoding='utf-8') + (REPO / 'gui/app.py').read_text(encoding='utf-8')
        used = {a or b for a, b in re.findall(r"""\btr\((?:'((?:[^'\\]|\\.)*)'|"([^"]*)")""", src)} | {t for t, _ in library.STATUS.values()}
        self.assertEqual({u.replace("\\'", "'") for u in used} - set(i18n.RU), set()); fields = lambda s: set(re.findall(r'\{(\w+)\}', s))
        for en, ru in i18n.RU.items(): self.assertEqual(fields(en), fields(ru), en)


if __name__ == '__main__': unittest.main()
