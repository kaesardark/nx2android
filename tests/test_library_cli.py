"""The library's commands as the GUI runs them: a process per command, --json on stdout"""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from porter import cli, pipeline
from porter.upstream import BuildError

NEW, LISTED = '0100AAAAAAAA0000', '01007300020FA000'


class Cli(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='nx2a_libcli_'); self.addCleanup(t.cleanup); self.top = Path(t.name).resolve(); self.root = self.top / 'Игры'
        for rel in (f'Wolf/Wolf [{NEW}][v0].nsp', 'Wolf/Русификатор/romfs/a', f'Other/Other [{LISTED}][v0].nsp'):
            p = self.root / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b'x')

    def run_(self, *a):
        r = subprocess.run([sys.executable, '-m', 'porter', *a], cwd=REPO, capture_output=True, text=True, encoding='utf-8',
                           env=dict(os.environ, NX2A_HOME=str(self.top / 'home'), PYTHONIOENCODING='utf-8'))
        return r.returncode, r.stdout, r.stderr

    def json(self, *a):
        code, out, err = self.run_(*a, '--json'); return code, json.loads(out)

    def test_library_plan_verdict_and_report(self):
        self.assertEqual(self.run_('config', 'games', str(self.root))[0], 0); self.assertEqual(self.run_('config', 'target', 'rp6')[0], 0)
        code, o = self.json('library'); self.assertEqual(code, 0)
        self.assertEqual({g['title_id']: g['status'] for g in o['games']}, {NEW: 'try', LISTED: 'ready'}); self.assertTrue(o['roots'][0]['found'])
        code, o = self.json('plan', NEW); self.assertEqual((o['device']['id'], o['driver']['why'], o['listed']), ('rp6', 'maker', False))
        self.assertEqual([(m['name'], m['translation']) for m in o['mods']], [('Русификатор', True)])
        code, o = self.json('plan', LISTED, '--for', 'Adreno 740'); self.assertTrue(o['driver']['tested'])
        code, o = self.json('verdict', NEW, 'works'); self.assertEqual(o['status'], 'mine')
        code, o = self.json('report', NEW, '--out', str(self.top / 'r')); self.assertTrue(Path(o['file']).is_file())
        code, o = self.json('plan', '0100CCCCCCCC0000'); self.assertEqual(code, 1); self.assertIn('0100CCCCCCCC0000', o['error'])

    def test_a_build_that_cannot_start_says_so_as_an_event(self):
        code, out, _ = self.run_('build', NEW, '--games', str(self.root), '--for', 'nope', '--progress', 'json')
        self.assertEqual(code, 1); self.assertIn('no such device', out); [json.loads(ln) for ln in out.splitlines()]

    def test_a_build_without_keys_is_recorded(self):
        code, out, _ = self.run_('build', NEW, '--games', str(self.root), '--for', 'oneplus15', '--driver', 'system', '--progress', 'json')
        self.assertEqual(code, 1); self.assertIn('prod.keys', out)
        _, o = self.json('library', '--games', str(self.root)); g = next(g for g in o['games'] if g['title_id'] == NEW)
        self.assertEqual(g['status'], 'failed'); self.assertIn('prod.keys', g['reason'])

    def test_targets(self): code, o = self.json('targets'); self.assertEqual((code, len(o)), (0, 9))

    def test_port_settings(self):
        a = cli._parser().parse_args(['port', 'x', '--setting', 'docked=0', '--setting', 'display=1'])
        self.assertEqual(pipeline.setting_values(pipeline.Options.from_args(a).settings), {'docked': '0', 'display': '1'}); self.assertEqual(pipeline.setting_values(None), {})
        for bad in ('docked=5', 'nope=1', 'docked'):
            with self.assertRaisesRegex(BuildError, 'docked=0'): pipeline.setting_values([bad])


if __name__ == '__main__': unittest.main()
