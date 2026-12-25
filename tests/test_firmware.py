"""The player's firmware as a folder or a .zip (porter/firmware.py, porter firmware), with made-up files"""
import contextlib, io, json, os, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from porter import cli, firmware
from porter.upstream import BuildError


class Firmware(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='nx2a_fw_'); self.addCleanup(t.cleanup); self.t = Path(t.name).resolve(); self.zip = self.t / 'Firmware 1.zip'
        p = patch.dict(os.environ, NX2A_HOME=str(self.t / 'home')); p.start(); self.addCleanup(p.stop)

    def pack(self, *names, path=None):
        with zipfile.ZipFile(path or self.zip, 'w') as z: [z.writestr(n, n) for n in names]

    def lay(self, *names):
        for n in names: p = self.t / 'dump' / n; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(n)
        return self.t / 'dump'

    def test_a_zip_is_unpacked_flat_with_its_parts_and_nothing_else(self):
        self.pack('Firmware 1/a1.nca', 'Firmware 1/a2.cnmt.nca', 'Firmware 1/big.nca/00', 'Firmware 1/big.nca/01', 'Firmware 1/readme.txt', '../out.nca/../../x', '../up.nca'); self.assertEqual(firmware.count(self.zip), 4)
        d = firmware.folder(self.zip); self.assertEqual(sorted(p.relative_to(d).as_posix() for p in d.rglob('*') if p.is_file()), ['a1.nca', 'a2.cnmt.nca', 'big.nca/00', 'big.nca/01', 'source.json', 'up.nca'])
        self.assertEqual((d / 'big.nca/01').read_text(), 'Firmware 1/big.nca/01'); self.assertEqual(d.parent, self.t / 'home'); self.assertFalse((self.t / 'up.nca').exists())

    def test_it_is_unpacked_once_and_again_when_the_zip_changes(self):
        self.pack('a.nca'); d = firmware.folder(self.zip); (d / 'a.nca').write_text('kept'); self.assertEqual((firmware.folder(self.zip) / 'a.nca').read_text(), 'kept')
        self.pack('b.nca', 'c.nca'); self.assertEqual(sorted(p.name for p in firmware.folder(self.zip).glob('*.nca')), ['b.nca', 'c.nca'])
        self.zip.unlink(); firmware.check(self.zip); self.assertEqual(firmware.folder(self.zip), d)   # unpacked before: the zip is not needed any more
        other = self.t / 'other.zip'; self.pack('d.nca', path=other); firmware.folder(other)
        with self.assertRaises(BuildError): firmware.check(self.zip)

    def test_a_folder_at_any_depth(self):
        d = self.lay('Firmware/registered/a.nca', 'Firmware/registered/b.nca/00', 'Firmware/registered/b.nca/01', 'old/c.nca'); self.assertEqual((firmware.count(d), firmware.folder(d)), (3, d / 'Firmware/registered'))
        self.lay('e.nca'); self.assertEqual(firmware.folder(d), d)   # files right there: as before
        e = self.t / 'empty'; e.mkdir(); firmware.check(e); self.assertEqual((firmware.count(e), firmware.folder(e)), (0, e))

    def test_what_is_no_firmware(self):
        self.pack('game.nsp'); self.assertEqual(firmware.count(self.zip), 0)
        with self.assertRaisesRegex(BuildError, 'no .nca'): firmware.folder(self.zip)
        self.zip.write_bytes(b'Rar!')
        for f in (firmware.check, firmware.count, firmware.folder):
            with self.assertRaisesRegex(BuildError, 'not a zip'): f(self.zip)
        with self.assertRaisesRegex(BuildError, 'no such'): firmware.check(self.t / 'gone.zip')

    def test_a_damaged_zip_leaves_the_last_one_in_place(self):
        self.pack('a.nca'); d = firmware.folder(self.zip); bad = self.t / 'bad.zip'; self.pack('b.nca', path=bad); bad.write_bytes(bad.read_bytes().replace(b'b.ncab.nca', b'b.ncaXXXXX', 1))
        with self.assertRaisesRegex(BuildError, 'cannot be unpacked'): firmware.folder(bad)
        self.assertEqual([p.name for p in d.glob('*.nca')], ['a.nca']); self.assertFalse((self.t / 'home/firmware.partial').exists())

    def test_the_command(self):
        self.pack('x/a.nca'); out = io.StringIO()
        with contextlib.redirect_stdout(out): code = cli.main(['firmware', str(self.zip), '--json'])
        self.assertEqual((code, json.loads(out.getvalue())['files']), (0, 1)); out = io.StringIO()
        with contextlib.redirect_stdout(out): code = cli.main(['firmware', '--json'])
        self.assertEqual(code, 1); self.assertIn('no firmware set', json.loads(out.getvalue())['error'])


if __name__ == '__main__': unittest.main()
