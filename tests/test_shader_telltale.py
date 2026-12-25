import json, os, struct, subprocess, sys, tempfile, unittest, zlib
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / 'nxnative/dm/gfx/tools'
sys.path.insert(0, str(TOOLS))
import telltale as tt

NONE = 0xffffffff
def ctl(code, seed, group=(0, 0, 0)):
    c = bytearray(0x880); struct.pack_into('<I', c, 0, 0x98761234); struct.pack_into('<I', c, 0x20, 0x880); c[0x100] = seed
    struct.pack_into('<II', c, 0x700, len(code), len(code)); struct.pack_into('<3I', c, 0x748, *group); return bytes(c)
def code(kind, seed, more=b''):
    word = {0: 0x2060461, 1: 0x65462, 3: 0}[kind]; b = bytearray(0x100); struct.pack_into('<I', b, 0, 0x12345679 if kind == 3 else 0x12345678); struct.pack_into('<I', b, 0x30, word); b[0x90] = seed
    b[0xa0:0xa0 + len(more)] = more; return bytes(b)
def data(kind, seed, more=b''):   # 5 bytes of reflection: nothing is aligned
    k = code(kind, seed, more); c = ctl(k, seed, (8, 4, 1) if kind == 3 else (0, 0, 0)); return b'\1\0\2\0\3' + k + struct.pack('<I', len(c)) + c

def pack(kinds, variations, more=b'', tail=b''):
    blobs = [data(k, i, more) for i, k in enumerate(kinds)]; var = b''
    for effect, extra, *passes in variations:
        var += struct.pack('<9I', effect, 0x100, 0, 0, 0xabcd, 0x1234, 0, len(passes), len(extra)) + b''.join(struct.pack('<3I', *e) for e in extra)
        for st in passes: var += struct.pack('<4I', 8, 4, 1, st[0]) if len(st) == 1 else struct.pack('<9I', 0, 0, 0, 0x4c0, 0, 0, *st, NONE)
    var += tail; at = end = 20 + 32 * len(kinds) + len(var); rows = b''
    for k, b in zip(kinds, blobs): rows += struct.pack('<8I', k, 0x2000003b, 0, 0, 0, 0, at, len(b)); at += len(b)
    return struct.pack('<5I', 0x844ff3c8, 3, len(variations), len(kinds), end) + rows + var + b''.join(blobs)

def stored(d): return b'NCTT' + struct.pack('<Q', len(d)) + d
def zipped(d, chunk=0x1000):
    z = []
    for k in range(0, len(d), chunk): c = zlib.compressobj(9, zlib.DEFLATED, -15); z.append(c.compress(d[k:k + chunk].ljust(chunk, b'\0')) + c.flush())
    off = [12 + 8 * (len(z) + 1)]
    for x in z: off.append(off[-1] + len(x))
    return b'ZCTT' + struct.pack('<II', chunk, len(z)) + struct.pack(f'<{len(off)}Q', *off) + b''.join(z)
def archive(files):
    names = b''; ents = b''; body = b''
    for n, d in files: ents += struct.pack('<QQIIHH', 7, len(body), len(d), 0, 0, len(names)); names += n.encode() + b'\0'; body += d
    names = names.ljust(0x10000, b'\0'); return b'4ATT' + struct.pack('<II', len(names), len(files)) + ents + names + body

KINDS = [0, 1, 1, 3, 0]
VARS = [(0, [], (0, 1)), (0, [(0x23, 0x100, 0x100)] * 2, (0, 2)), (1, [], (0, 1)), (2, [], (3,)), (3, [], (4, NONE))]   # effect 3 is the highest number pack() writes

class Pack(unittest.TestCase):
    def test_stages_and_pairs(self):
        f = tt.shaders(pack(KINDS, VARS), '/a')
        self.assertEqual([(w, s) for w, s, _, _ in f], [('/a#T3FX@0#var0', 'vs'), ('/a#T3FX@0#var0', 'ps'), ('/a#T3FX@0#var1', 'vs'), ('/a#T3FX@0#var1', 'ps'), ('/a#T3FX@stage3', 'cs'), ('/a#T3FX@stage4', 'vs')])
        for (_, _, c, k), i in zip(f, (0, 1, 0, 2, 3, 4)): self.assertEqual((k, c), (code(KINDS[i], i), ctl(code(KINDS[i], i), i, (8, 4, 1) if KINDS[i] == 3 else (0, 0, 0))))

    def test_a_variation_of_two_passes(self):
        f = tt.shaders(pack([0, 1, 0, 1], [(0, [(0x11, 0, 0x100)], (0, 1), (2, 3)), (1, [], (0, 3))]), '/a')
        self.assertEqual([w for w, *_ in f], [f'/a#T3FX@{e}#var{i}' for e, i in ((0, 0), (0, 0), (0, 1), (0, 1), (1, 2), (1, 2))]); self.assertEqual([k for *_, k in f], [code(s % 2, s) for s in (0, 1, 2, 3, 0, 3)])

    def test_control_magic_inside_the_code(self):
        self.assertEqual([k for *_, k in tt.shaders(pack([0, 1], [(0, [], (0, 1))], tt.CTL), '/a')], [code(0, 0, tt.CTL), code(1, 1, tt.CTL)])

    def test_tables_that_do_not_fit_are_refused(self):
        for d in (pack(KINDS, VARS, tail=b'\0' * 4), pack(KINDS, VARS + [(0, [], (1, 0))]), pack(KINDS, VARS + [(4, [], (0, 1))]), pack(KINDS, VARS)[:-8]):
            with self.assertRaises(ValueError): tt.shaders(d, '/a')

class Archive(unittest.TestCase):
    def packs(self, d):
        with tempfile.TemporaryDirectory(prefix='nx2a_tt_') as tmp: p = Path(tmp) / 'x.ttarch2'; p.write_bytes(d); return list(tt.packs(p))

    def test_wrappers(self):
        d = pack(KINDS, VARS); files = [('a.lua', b'x' * 5000), ('b.t3fxpack', d), ('c.txt', b'y')]
        self.assertEqual(self.packs(stored(archive(files))), [('b.t3fxpack', d)])
        self.assertEqual(self.packs(zipped(archive(files))), [('b.t3fxpack', d)])
        (n, got), = self.packs(stored(archive([('b.t3fxpack', zipped(d))]))); self.assertEqual(got.rstrip(b'\0'), d.rstrip(b'\0'))   # the last chunk is padded
        self.assertEqual(self.packs(zipped(archive([('a.lua', b'x')]))), [])

    def test_damaged(self):
        d = zipped(archive([('b.t3fxpack', b'q' * 9000)]))
        for bad in (d[:-20], d[:40], b'NCTT' + bytes(8) + b'3ATT' + bytes(64)):
            with self.assertRaises(ValueError): self.packs(bad)

class Split(unittest.TestCase):
    def test_whole_split(self):
        """shader_split.py itself on a RomFS with such an archive: the package, the facts and the pairs"""
        with tempfile.TemporaryDirectory(prefix='nx2a_tt_') as tmp:
            t = Path(tmp); (t / 'v0/RomFS/Media').mkdir(parents=True); (t / 'v0/ExeFS').mkdir()
            (t / 'v0/RomFS/Media/base_Shaders.ttarch2').write_bytes(stored(archive([('b.t3fxpack', zipped(pack(KINDS, VARS)))]))); (t / 'v0/RomFS/Media/data.ttarch2').write_bytes(zipped(archive([('a.lua', b'x')])))
            nso = bytearray(0x100 + 0x3000); nso[:4] = b'NSO0'
            for i in range(3): struct.pack_into('<III', nso, 0x10 + 16 * i, 0x100 + 0x1000 * i, 0x1000 * i, 0x1000); struct.pack_into('<I', nso, 0x60 + 4 * i, 0x1000)
            (t / 'v0/ExeFS/main').write_bytes(nso)
            r = subprocess.run([sys.executable, str(TOOLS / 'shader_split.py'), str(t / 'v0/RomFS'), str(t / 'v0/ExeFS/main'), str(t / 'pkg'), str(t / 'map.tsv'), str(t / 'facts.tsv'), str(t / 'pairs.tsv')],
                               capture_output=True, text=True, encoding='utf-8', env={**os.environ, 'DM_GAME': '0100000000010000', 'J': '2', 'PYTHONUTF8': '1'})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertIn('shaders: 5 (compute 1, pixel 2, vertex 2)', r.stdout); self.assertIn('variation pairs 2', r.stdout)
            head, *rows = (t / 'map.tsv').read_text(encoding='utf-8').splitlines(); self.assertIn('(Telltale shader pack in RomFS + main)', head)
            self.assertEqual([json.loads(l.split('\t')[1]) for l in (t / 'facts.tsv').read_text(encoding='utf-8').splitlines() if not l.startswith('#')], [{'local': [8, 4, 1], 'shared': 0}])

if __name__ == '__main__': unittest.main()
