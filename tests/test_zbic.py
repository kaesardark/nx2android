"""dm/tools/zbic.py: firmware 22's NSO compression. Its frames are made here from standard zstd ones by writing their table descriptions the way zbic.py reads them, from made-up data."""
import hashlib, os, random, struct, sys, tempfile, unittest
from pathlib import Path
REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / 'nxnative/dm/tools'), str(REPO / 'nxnative/scripts'), str(REPO / 'nxnative/dm/games')]
import zbic


def read_std(b):   # RFC 8878 4.1.1 → (counts, log, length)
    v = int.from_bytes(b, 'little'); n = 4; log = (v & 15) + 5; left = (1 << log) + 1; counts = []
    while left > 1:
        bits = left.bit_length(); short = (2 << bits - 1) - 1 - left; x = v >> n & (1 << bits) - 1; half = 1 << bits - 1
        if x & half - 1 < short: x &= half - 1; n += bits - 1
        else: x -= short if x >= half else 0; n += bits
        counts.append(x - 1); left -= abs(x - 1)
        while x == 1:
            r = v >> n & 3; n += 2; counts += [0] * r
            if r < 3: break
    return counts, log, (n + 7) // 8


def write_bic(counts, log):
    while not counts[-1]: counts = counts[:-1]
    last = len(counts) - 1; low = int(-1 in counts); span = 1 << last.bit_length(); sums = [0]
    for c in counts: sums.append(sums[-1] + c + low)
    sums += [sums[-1]] * (span + 1 - len(sums)); digits = [(last - 1, 52), (log - 5, 8), (sums[span] - 1 - (last + 1 if low else 0), 1 << log)]
    digits += [(sums[m] - sums[lo], sums[hi] - sums[lo] + 1) for m, lo, hi in zbic._halves(0, span) if sums[hi] > sums[lo]] + ([(0, sums[1] + 1)] if sums[1] else [])
    x, tail = 0, []
    for d, base in reversed(digits):
        while x * base + d >= 1 << 48: tail.append(x & 255); x >>= 8
        x = x * base + d
    while x: tail.append(x & 255); x >>= 8
    return bytes([len(tail) | low << 7]) + bytes(tail)


def to_zbic(b):   # a standard zstd frame → ZBIC
    d = b[4]; p = 5 + (0 if d & 32 else 1) + (0, 1, 2, 4)[d & 3] + (1 if d & 32 else 0, 2, 4, 8)[d >> 6]; out = bytearray(b'ZBIC' + b[4:p]); last = 0; tables = 0
    while not last:
        h = int.from_bytes(b[p:p + 3], 'little'); last, kind, size = h & 1, h >> 1 & 3, h >> 3; p += 3; c = b[p:p + (1 if kind == 1 else size)]; p += len(c)
        if kind == 2:
            form = c[0] >> 2 & 3; o = b''
            if c[0] & 3 < 2: q = (1, 2, 1, 3)[form]; q += 1 if c[0] & 3 else int.from_bytes(c[:q], 'little') >> (3 if q == 1 else 4); o = c[:q]
            else:
                head, bits = ((3, 10), (3, 10), (4, 14), (5, 18))[form]; v = int.from_bytes(c[:head], 'little') >> 4; n, packed = v & (1 << bits) - 1, v >> bits; body = c[head:head + packed]; q = head + packed
                if c[0] & 3 == 2 and body[0] < 128:
                    w = body[1:1 + body[0]]; counts, log, k = read_std(w); w = write_bic(counts, log) + w[k:]; body = bytes([len(w)]) + w + body[1 + body[0]:]; tables += 1
                if max(n, len(body)) >> bits: form += 1; bits = (10, 10, 14, 18)[form]
                o = (c[0] & 3 | form << 2 | n << 4 | len(body) << 4 + bits).to_bytes((3, 3, 4, 5)[form], 'little') + body
            k = 1 if c[q] < 128 else 2 if c[q] < 255 else 3; o += c[q:q + k]
            if c[q]:
                q += k; m = c[q]; o += c[q:q + 1]; q += 1
                for s in (6, 4, 2):
                    if m >> s & 3 == 1: o += c[q:q + 1]; q += 1
                    elif m >> s & 3 == 2: counts, log, k = read_std(c[q:]); o += write_bic(counts, log); q += k; tables += 1
            else: q += k
            c = o + c[q:]; size = len(c)
        out += (last | kind << 1 | size << 3).to_bytes(3, 'little') + c
    return bytes(out + b[p:]), tables


def sample(seed, n):   # words with a skewed choice, numbers and noise: every kind of table comes up
    r = random.Random(seed); words = [bytes(r.choice(b'abcdefghijklmnop \0\1\2\xff') for _ in range(r.randint(1, 14))) for _ in range(300)]; out = bytearray()
    while len(out) < n: out += words[min(int(r.expovariate(1 / 40)), 299)] if r.random() < .8 else r.randbytes(r.randint(1, 9))
    return bytes(out[:n])


def nso(segments, flags):   # segments: (stored bytes, content); laid out at 0x4000 steps
    h = bytearray(0x101); h[:4] = b'NSO0'; struct.pack_into('<I', h, 0xC, flags); h[0x40:0x50] = bytes(range(16)); body = b''; mem = 0
    for i, (raw, data) in enumerate(segments):
        struct.pack_into('<III', h, 0x10 + i * 16, 0x101 + len(body), mem, len(data)); struct.pack_into('<I', h, 0x60 + i * 4, len(raw)); h[0xA0 + i * 32:0xC0 + i * 32] = hashlib.sha256(data).digest()
        body += raw; mem = (mem + len(data) + 0x3FFF) & ~0x3FFF
    return bytes(h) + body


class Zbic(unittest.TestCase):
    def test_frames_of_every_kind_come_back(self):
        z = zbic._zstd(); tables = 0
        for seed, (n, level) in enumerate([(1, 3), (40, 3), (700, 1), (5000, 19), (60000, 3), (300000, 1), (300000, 9), (400000, 19)]):
            data = sample(seed, n); b, t = to_zbic(z.compress(data, level)); tables += t; self.assertEqual(zbic.decompress(b, n), data, (n, level))
        self.assertGreater(tables, 20); b, _ = to_zbic(z.compress(bytes(200000), 3)); self.assertEqual(zbic.decompress(b, 200000), bytes(200000))

    def test_damaged_frames_are_refused(self):
        z = zbic._zstd(); data = sample(1, 30000); good, _ = to_zbic(z.compress(data, 3))
        for b, n in ((good[:5000], 30000), (good[:6], 30000), (b'ZBIC', 1), (b'', 1), (good, 29999), (good, 30001), (z.compress(data, 3), 30000)):
            with self.assertRaises(ValueError): zbic.decompress(b, n)

    def test_the_modules_of_an_exefs_become_uncompressed_ones(self):
        import lz4.block
        import build_ipa_from_nsp as nsp, profile_guess as pg
        z = zbic._zstd(); parts = [sample(i, n) for i, n in enumerate((90000, 20000, 9000))]; new = nso([(to_zbic(z.compress(p, 9))[0], p) for p in parts], 0xBF)
        old = nso([(lz4.block.compress(p, store_size=False), p) for p in parts], 0x3F); bad = bytearray(new); bad[0xA0] ^= 1
        with tempfile.TemporaryDirectory(prefix='nx2a_zbic_') as t:
            d = Path(t); (d / 'main').write_bytes(new); (d / 'sdk').write_bytes(old); (d / 'main.npdm').write_bytes(b'META'); os.link(d / 'main', d.parent / (d.name + '.kept')); self.addCleanup(os.unlink, d.parent / (d.name + '.kept'))
            self.assertEqual(zbic.plain(d), ['main']); self.assertEqual(zbic.plain(d), []); self.assertEqual((d / 'sdk').read_bytes(), old); self.assertEqual((d.parent / (d.name + '.kept')).read_bytes(), new)
            img, bid, sizes, _ = pg.nso(d / 'main'); self.assertEqual((img, bid, sizes), pg.nso(d / 'sdk')[:3]); self.assertEqual(sorted(p.name for p in d.iterdir()), ['main', 'main.npdm', 'sdk'])
            (d / 'main').write_bytes(bad)
            with self.assertRaisesRegex(nsp.BuildError, 'main: ZBIC: segment 0 does not match'): nsp.plain_modules(d)
            self.assertEqual((d / 'main').read_bytes(), bytes(bad)); nsp.plain_modules(d / 'none')


if __name__ == '__main__': unittest.main()
