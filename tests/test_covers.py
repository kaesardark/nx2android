"""The library's covers (porter/covers.py) from made-up dumps: an NSP with a ticket and one with a key area, each with a control NCA built here, encrypted with made-up keys"""
import hashlib, os, struct, sys, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from porter import covers
from Crypto.Cipher import AES

TID = 0x0100AAAAAAAA0000
KEYS = {'header_key': bytes(range(1, 33)), 'titlekek_04': b'k' * 16, 'key_area_key_application_04': b'a' * 16}
ICON = b'\xff\xd8\xff\xe0' + b'picture' * 9000
ecb = lambda k: AES.new(k, AES.MODE_ECB)
pad = lambda b, n: b + b'\0' * (-len(b) % n)


def nacp(name):
    b = bytearray(0x4000); b[:len(name.encode())] = name.encode(); b[0x3060:0x3065] = b'1.0.0'; return bytes(b)


def romfs(files):   # one directory, no hash buckets in use: what a reader that walks the tables needs
    table, data = b'', b''
    names = sorted(files)
    for i, n in enumerate(names):
        data = pad(data, 16); nxt = len(table) + 0x20 + len(pad(n.encode(), 4)) if i + 1 < len(names) else 0xFFFFFFFF
        table += struct.pack('<IIQQII', 0, nxt, len(data), len(files[n]), 0xFFFFFFFF, len(n.encode())) + pad(n.encode(), 4); data += files[n]
    dirs = struct.pack('<IIIIII', 0, 0xFFFFFFFF, 0xFFFFFFFF, 0, 0xFFFFFFFF, 0); dhash, fhash = struct.pack('<I', 0), struct.pack('<I', 0)
    at, parts, head = 0x200 + len(data), [], [0x50]
    for p in (dhash, dirs, fhash, table): head += [at, len(p)]; parts.append(p); at += len(p)
    return pad(struct.pack('<10Q', *head, 0x200), 0x200) + data + b''.join(parts)


def xts(key, data):
    out = bytearray()
    for s in range(0, len(data), 0x200):
        t = int.from_bytes(ecb(key[16:]).encrypt((s // 0x200).to_bytes(16, 'big')), 'little')
        for i in range(s, s + 0x200, 16):
            tb = t.to_bytes(16, 'little'); x = ecb(key[:16]).encrypt(bytes(a ^ b for a, b in zip(data[i:i + 16], tb))); out += bytes(a ^ b for a, b in zip(x, tb)); t = (t << 1 & (1 << 128) - 1) ^ (0x87 if t >> 127 else 0)
    return bytes(out)


def control_nca(files, ticket, keys=KEYS, tid=TID):
    """A control NCA whose hash tree is only sized, not filled: its data is the sixth level"""
    img = pad(romfs(files), 0x4000); lead = 0x4000; body = b'\0' * lead + img; h = bytearray(0xC00)
    h[0x200:0x204] = b'NCA3'; h[0x205], h[0x206] = 2, 2; h[0x220] = 5; struct.pack_into('<QQ', h, 0x208, 0xC00 + len(body), tid)
    struct.pack_into('<II', h, 0x240, 0xC00 // 0x200, (0xC00 + len(body)) // 0x200)
    fs = bytearray(0x200); struct.pack_into('<HBBB', fs, 0, 2, 0, 3, 3); fs[8:12] = b'IVFC'; struct.pack_into('<III', fs, 12, 0x20000, 0x20, 7)
    for i in range(6): struct.pack_into('<QQI', fs, 0x18 + i * 0x18, i * 0x800 if i < 5 else lead, 0x400 if i < 5 else len(img), 14)
    fs[0x140:0x148] = bytes([1, 0, 0, 0, 2, 0, 0, 0]); h[0x400:0x600] = fs; h[0x280:0x2A0] = hashlib.sha256(fs).digest(); key = b'0123456789abcdef'
    if ticket: h[0x230:0x240] = ticket
    else: h[0x300:0x340] = ecb(keys['key_area_key_application_04']).encrypt(b'\0' * 32 + key + b'\0' * 16)
    n = int.from_bytes(bytes(fs[0x140:0x148][::-1]) + (0xC00 // 16).to_bytes(8, 'big'), 'big')
    return xts(keys['header_key'], bytes(h)) + AES.new(key, AES.MODE_CTR, nonce=b'', initial_value=n).encrypt(body)


def nsp(entries):
    strs = b''.join(n.encode() + b'\0' for n in entries); ent, off, name = b'', 0, 0
    for n, d in entries.items(): ent += struct.pack('<QQII', off, len(d), name, 0); off += len(d); name += len(n.encode()) + 1
    return struct.pack('<4sIII', b'PFS0', len(entries), len(strs), 0) + ent + strs + b''.join(entries.values())


def ticketed(name='The Wolf Among Us Remastered', keys=KEYS):
    rights = TID.to_bytes(8, 'big') + bytes(7) + b'\5'; tik = bytearray(0x2C0); struct.pack_into('<I', tik, 0, 0x10004)
    tik[0x180:0x190] = ecb(keys['titlekek_04']).encrypt(b'0123456789abcdef'); tik[0x285] = 5; tik[0x2A0:0x2B0] = rights
    return nsp({'0' * 32 + '.nca': b'\1' * 0xC00, 'c' * 32 + '.nca': control_nca({'control.nacp': nacp(name), 'icon_AmericanEnglish.dat': ICON, 'icon_Japanese.dat': b'\xff\xd8no'}, rights, keys), rights.hex() + '.tik': bytes(tik)})


class Covers(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='nx2a_cov_'); self.addCleanup(t.cleanup); self.top = Path(t.name); self.dump, self.keys = self.top / 'a.nsp', self.top / 'prod.keys'
        p = patch.dict(os.environ, NX2A_HOME=str(self.top / 'home')); p.start(); self.addCleanup(p.stop)
        self.keys.write_text(''.join(f'{k} = {v.hex()}\n' for k, v in KEYS.items())); self.game = SimpleNamespace(tid=f'{TID:016X}', base=self.dump)

    def test_the_name_and_icon_of_a_ticketed_dump(self):
        self.dump.write_bytes(ticketed()); n, i = covers.look(self.game, self.keys); self.assertEqual((n, Path(i).read_bytes()), ('The Wolf Among Us Remastered', ICON))

    def test_a_dump_with_a_key_area_and_no_english_icon(self):
        self.dump.write_bytes(nsp({'c.nca': control_nca({'control.nacp': nacp('Dispatch'), 'icon_Japanese.dat': ICON}, None)})); n, i = covers.look(self.game, self.keys)
        self.assertEqual((n, Path(i).read_bytes()), ('Dispatch', ICON))

    def test_what_was_read_stays_until_the_dump_changes(self):
        self.dump.write_bytes(ticketed()); covers.look(self.game, self.keys)
        with patch.object(covers, 'control', side_effect=AssertionError): self.assertEqual(covers.look(self.game, None)[0], 'The Wolf Among Us Remastered')
        self.dump.write_bytes(ticketed('Another')); self.assertEqual(covers.look(self.game, self.keys)[0], 'Another')

    def test_a_dump_for_a_newer_firmware_than_the_keys_is_told_by_the_keys_names(self):
        self.dump.write_bytes(ticketed()); old = self.top / 'old.keys'; old.write_text(f"header_key = {KEYS['header_key'].hex()}\nmaster_key_03 = {'11' * 16}\nmaster_key_source = {'22' * 16}\n")
        self.assertEqual(covers.missing_key([self.dump], old), ('master_key_04', 'master_key_03')); self.assertIsNone(covers.missing_key([self.dump], self.keys)); junk = self.top / 'junk.nsp'; junk.write_bytes(b'junk' * 99)
        self.assertEqual(covers.missing_key([junk, self.top / 'gone.nsp', self.dump], old), ('master_key_04', 'master_key_03'))
        for paths, keys in (([junk], old), ([], old), ([self.dump], None), ([self.dump], self.top / 'gone')): self.assertIsNone(covers.missing_key(paths, keys))

    def test_anything_unreadable_gives_no_cover(self):
        good = ticketed(); wrong = self.top / 'wrong.keys'; wrong.write_text(f"header_key = {'11' * 32}\n"); short = self.top / 'short.keys'; short.write_text(f"header_key = {KEYS['header_key'].hex()}\n")
        for data, keys in ((b'', self.keys), (b'junk' * 999, self.keys), (good[:9000], self.keys), (good, wrong), (good, short), (good, self.top / 'gone'), (good, None)):
            self.dump.write_bytes(data); self.assertEqual(covers.look(self.game, keys), ('', ''))
        self.game.base = None; self.assertEqual(covers.look(self.game, self.keys), ('', ''))


if __name__ == '__main__': unittest.main()
