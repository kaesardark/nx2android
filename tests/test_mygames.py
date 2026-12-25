"""The player's own list (porter/mygames.py) and a library build (porter/autoport.py) with the port itself replaced: no keys, no device, no network"""
import os, sys, tempfile, unittest, zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from porter import autoport, devices, library, mygames, pipeline
from porter.upstream import BuildError

A = '0100AAAAAAAA0000'
UPD = '0100AAAAAAAA0800'
KEY = 'c0ffee' * 10 + 'abcd'


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='nx2a_my_'); self.addCleanup(t.cleanup); self.top = Path(t.name).resolve(); self.root = self.top / 'games'
        p = patch.dict(os.environ, NX2A_HOME=str(self.top / 'home')); p.start(); self.addCleanup(p.stop)
        p = patch.object(autoport.drivers, 'ensure', return_value=Path('/x/libt.so')); self.ensure = p.start(); self.addCleanup(p.stop)
        self.put(f'Wolf/Wolf [{A}][v0].nsp')

    def put(self, rel, text='x'):
        p = self.root / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding='utf-8'); return p

    def game(self): return library.scan([self.root])[0]

    def port(self, fail='', profile='title_id\tx\n', seen=None):
        """A stand-in for pipeline.Port: writes a provisional profile and a log as the port does, then ends or fails"""
        class Port:
            def __init__(self, o): self.o = o
            def run(self):
                d = Path(self.o.folder) / f'{A}_build'; pd = d / 'profile' / A; (d / 'logs').mkdir(parents=True, exist_ok=True)
                if seen is not None: seen.append((self.o, (pd / 'game.tsv').read_text() if (pd / 'game.tsv').is_file() else None))
                (d / 'logs/rewrite.log').write_text(f'{Path.home()}/x header_key = {KEY.upper()}\n')
                if not (pd / 'game.tsv').is_file(): pd.mkdir(parents=True, exist_ok=True); (pd / 'game.tsv').write_text(profile)
                if fail: raise BuildError(fail)
                return dict(name='The Wolf', package='org.nx2a.t1', version='v0', apk='a.apk', data='a-data')
        return patch.object(pipeline, 'Port', Port)

    def build(self, **kw):
        return autoport.build(self.game(), devices.by_id('oneplus15'), **kw)


class Network(Base):   # a game on a network drive is built from a copy here
    def test_after_a_build_only_its_results_stay(self):
        for fail in ('', 'no'):
            d = self.top / 'home/builds' / A; seen = []
            for n in (f'{A}_build/extract/v0/RomFS/a', f'{A}_build/tmp/b', f'{A}_survey/extract/c', f'{A}_survey/survey.md', 'Wolf.apk', 'Wolf-data/x', 'Wolf-data.partial/y'): (d / n).parent.mkdir(parents=True, exist_ok=True); (d / n).write_text(n)
            with patch.object(library, 'on_network', return_value=True), self.port(fail=fail, seen=seen):
                try: self.build()
                except BuildError: pass
            self.assertEqual(Path(seen[0][0].folder), d); self.assertEqual({p.relative_to(d).as_posix() for p in d.rglob('*') if p.is_file()},
                             {f'{A}_build/logs/rewrite.log', f'{A}_build/profile/{A}/game.tsv', f'{A}_survey/survey.md', 'Wolf.apk', 'Wolf-data/x'}, fail)
            self.assertTrue((self.root / f'Wolf/Wolf [{A}][v0].nsp').is_file()); mygames.verdict(self.game(), 'works'); self.assertTrue((mygames.folder(A) / 'profile').is_dir())

    def test_what_a_stopped_build_left(self):
        with patch.object(library, 'on_network', return_value=True): d = library.stage(self.game())
        library._held.pop(d).close(); self.assertGreater(library.tidy(), 0); self.assertEqual(list(d.iterdir()), []); self.assertEqual(library.tidy(), 0)

    def test_a_build_that_runs_keeps_its_files(self):
        with patch.object(library, 'on_network', return_value=True): d = library.stage(self.game())
        f = library._held.pop(d); self.addCleanup(f.close)   # as another process sees it
        with patch.object(Path, 'unlink', side_effect=PermissionError): library.tidy()
        self.assertTrue((d / f'Wolf [{A}][v0].nsp').is_file())


class Status(unittest.TestCase):
    def test_status(self):
        s = mygames.status
        self.assertEqual([s(a, {}) for a in ('playable', 'wip', 'boots', 'experimental', 'ios only', '')], ['ready', 'partial', 'partial', 'try', 'try', 'try'])
        self.assertEqual(s('', {'verdict': 'works'}), 'mine'); self.assertEqual(s('', {'verdict': 'issues'}), 'partial'); self.assertEqual(s('playable', {'verdict': 'fails'}), 'failed')
        self.assertEqual(s('', {'error': 'X is a 32-bit (AArch32) Switch game: …'}), 'blocked')
        self.assertEqual(s('', {'error': 'X renders with vulkan (…): the Android host replays NVN or OpenGL ES only so far'}), 'blocked')
        self.assertEqual(s('', {'error': 'no space'}), 'failed'); self.assertEqual(s('playable', {'error': 'no space'}), 'ready')
        self.assertEqual(s('', {'verdict': 'works', 'error': 'no space'}), 'mine')


class Build(Base):
    def test_an_unlisted_game_is_tried_and_its_name_kept(self):
        seen = []
        with self.port(seen=seen): r = self.build(mods=['m'], language='ru')
        o = seen[0][0]; self.assertTrue(o.experimental); self.assertEqual((o.mods, o.language, str(o.vulkan_driver)), (['m'], 'ru', str(Path('/x/libt.so'))))
        self.assertEqual(r['name'], 'The Wolf'); st = mygames.state(A); self.assertEqual((st['name'], st['error'], st['target']), ('The Wolf', '', 'oneplus15'))

    def test_a_failure_is_kept_with_its_reason_and_a_later_success_clears_it(self):
        with self.port(fail='no shaders'), self.assertRaisesRegex(BuildError, 'no shaders'): self.build()
        self.assertEqual(mygames.state(A)['error'], 'no shaders')
        with self.port(): self.build()
        self.assertEqual(mygames.state(A)['error'], '')

    def test_a_crash_of_the_port_is_kept_too(self):
        with patch.object(pipeline, 'Port', side_effect=KeyError('x')), self.assertRaises(KeyError): self.build()
        self.assertIn('KeyError', mygames.state(A)['error'])

    def test_a_working_profile_outlives_the_build_folder(self):
        with self.port(profile='mine\t1\n'): self.build()
        mygames.verdict(self.game(), 'works'); work = library.stage(self.game()) / f'{A}_build'
        import shutil; shutil.rmtree(work); seen = []
        with self.port(seen=seen): self.build()
        self.assertEqual(seen[0][1], 'mine\t1\n')

    def test_a_new_update_starts_from_a_new_profile(self):
        with self.port(profile='old\t1\n'): self.build()
        mygames.verdict(self.game(), 'works'); self.put(f'Wolf/Wolf [{UPD}][v65536].nsp'); seen = []
        with self.port(seen=seen, profile='new\t1\n'): self.build()
        self.assertIsNone(seen[0][1]); self.assertEqual((mygames.folder(A) / 'profile/game.tsv').read_text(), 'old\t1\n')

    def test_a_guess_of_an_older_app_that_never_worked_is_made_again(self):
        for v, kept in ((None, False), ('works', True)):
            with self.port(profile='old\t1\n'): self.build()
            if v: mygames.verdict(self.game(), v)
            seen = []
            with patch.object(mygames, '__version__', '99'), self.port(seen=seen, profile='old\t1\n'): self.build()
            self.assertEqual(seen[0][1] is not None, kept)

    def test_no_device_to_install_on_stops_before_the_port(self):
        with patch.object(autoport, 'connected', side_effect=autoport.AdbError('no device connected')), self.port(seen=(seen := [])):
            with self.assertRaisesRegex(BuildError, 'no device connected'): self.build(install=True)
        self.assertEqual(seen, [])

    def test_a_game_that_does_not_start_keeps_no_profile(self):
        with self.port(): self.build()
        mygames.verdict(self.game(), 'fails'); self.assertFalse((mygames.folder(A) / 'profile').exists()); self.assertEqual(mygames.status('', mygames.state(A)), 'failed')

    def test_another_gpu_connected_stops_before_the_port(self):
        with patch.object(autoport, 'connected', return_value=devices.detect('Odin2 Portal', 'Qualcomm, Adreno (TM) 740')), self.port() as p:
            with self.assertRaisesRegex(BuildError, 'Adreno 740.*OnePlus 15.*Adreno 840'): self.build(install=True)

    def test_a_gpu_without_bc_textures_stops(self):
        with self.assertRaisesRegex(BuildError, 'Mali'): autoport.build(self.game(), devices.detect('Pixel', 'ARM, Mali-G720, x'))

    def test_the_drivers_download_only_when_chosen(self):
        with self.port(seen=(seen := [])):
            autoport.build(self.game(), devices.by_id('rp6')); self.assertEqual(seen[-1][0].vulkan_driver, Path('/x/libt.so')); self.ensure.assert_called_once_with('mrpurple')
            autoport.build(self.game(), devices.by_id('rp6'), driver='system'); self.assertEqual((str(seen[-1][0].vulkan_driver), self.ensure.call_count), ('system', 1))


class Plan(Base):
    def test_the_target(self):
        self.assertEqual(autoport.target('rp6').name, 'Retroid Pocket 6'); self.assertEqual(autoport.target('Adreno 730').gpu, 'Adreno 730')
        with self.assertRaisesRegex(BuildError, 'nope'): autoport.target('nope')

    def test_the_preset_fills_only_what_the_profile_leaves_open(self):
        dev = devices.Device('n', 'N', 'Adreno 740', preset={'docked': '0'}); prof = lambda **s: SimpleNamespace(settings=s, env=[]); g = lambda **k: SimpleNamespace(get=lambda n, d='': k.get(n, d))
        self.assertEqual(autoport.settings(dev, None, None), {'docked': '0'}); self.assertEqual(autoport.settings(dev, g(), prof(docked='1')), {})
        self.assertEqual(autoport.settings(dev, g(op_mode='1'), prof()), {}); self.assertEqual(autoport.settings(devices.by_id('rp6'), g(), prof()), {})
        for x, p, m in ((None, None, ''), (g(), prof(docked='1'), ''), (g(), prof(docked='0'), 'handheld'), (g(op_mode='handheld'), prof(), 'handheld')): self.assertEqual(autoport.tested_mode(x, p), m)

    def test_a_shipped_game_uses_its_page(self):
        p = autoport.plan(SimpleNamespace(tid='01007300020FA000', home=None, files=[]), devices.by_id('rp6'))
        self.assertEqual((p['driver']['build'], p['driver']['why'], p['listed']), ('mrpurple', 'maker', True)); self.assertIn('v26.0.0', p['driver']['tested'].lower())


class Report(Base):
    def test_logs_and_profile_but_no_keys_games_or_home_path(self):
        keys = self.top / 'prod.keys'; keys.write_text(f'header_key = {KEY}\n')
        with self.port(fail='no shaders'), self.assertRaises(BuildError): self.build()
        z = mygames.report(self.game(), self.top / 'out', keys=keys, device_log=f'log {KEY}')
        with zipfile.ZipFile(z) as f:
            names = f.namelist(); text = '\n'.join(f.read(n).decode() for n in names)
        self.assertEqual({'state.json', 'logs/rewrite.log', 'profile/game.tsv', 'device-log.txt'}, set(names))
        self.assertNotIn(KEY, text.lower()); self.assertNotIn(str(Path.home()) + '/', text); self.assertIn('no shaders', text)


if __name__ == '__main__': unittest.main()
