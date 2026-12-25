# A game's own icon and name for the library, read from its base game dump: the control NCA of an NSP / XCI (NSZ / XCZ keep it uncompressed) holds a RomFS with control.nacp and an
# icon per language (a 256 px JPEG). A port gets both through nx_extract, but only when it runs; this reads the few hundred KB of that one NCA with the player's prod.keys. What it
# found stays in <user dir>/covers/<title ID>/. Anything it cannot read gives no cover, never an error: the library shows the game all the same.
import re, struct
from pathlib import Path

from porter import dumps
from porter.paths import user_dir
from porter.upstream import BuildError, nacp

SECTOR = 0x200
LIMIT = 32 << 20   # bytes of a control RomFS worth reading (16 icons of up to 128 KB and the control data)


def key_file(path):
    """{name: bytes} of prod.keys"""
    return {m[1].lower(): bytes.fromhex(m[2]) for m in re.finditer(r'^\s*(\w+)\s*=\s*((?:[0-9A-Fa-f]{2})+)\s*$', Path(path).read_text(errors='replace'), re.M)}


def _xts(key, data, first):   # AES-XTS as Nintendo's NCA headers use it: the tweak is the sector number, big-endian
    AES = dumps.aes_mod(); block, tweak, out = AES.new(key[:16], AES.MODE_ECB), AES.new(key[16:], AES.MODE_ECB), bytearray()
    for s in range(0, len(data), SECTOR):
        t = int.from_bytes(tweak.encrypt((first + s // SECTOR).to_bytes(16, 'big')), 'little')
        for i in range(s, s + SECTOR, 16):
            tb = t.to_bytes(16, 'little'); x = block.decrypt(bytes(a ^ b for a, b in zip(data[i:i + 16], tb))); out += bytes(a ^ b for a, b in zip(x, tb))
            t = (t << 1 & (1 << 128) - 1) ^ (0x87 if t >> 127 else 0)
    return bytes(out)


def _section_key(head, files, f, keys):   # the AES-CTR key of the NCA's sections: its ticket's title key, else the third key of its key area
    AES = dumps.aes_mod(); gen = max(max(head[0x206], head[0x220]) - 1, 0); rights = head[0x230:0x240]
    if any(rights):
        at = next(o for n, o, _ in files if n.lower() == rights.hex() + '.tik'); f.seek(at + 0x180)
        return AES.new(keys[f'titlekek_{gen:02x}'], AES.MODE_ECB).decrypt(f.read(16))
    kind = ('application', 'ocean', 'system')[head[0x207]]
    return AES.new(keys[f'key_area_key_{kind}_{gen:02x}'], AES.MODE_ECB).decrypt(head[0x300:0x340])[0x20:0x30]


def missing_key(paths, keys):
    """(needed, newest) when a dump of paths is encrypted for a newer firmware than prod.keys comes from: the names of the master key it needs and of the newest one there. Else None, also
    for what cannot be read. Only names leave here"""
    try: have = key_file(keys); header = have['header_key']
    except (OSError, TypeError, KeyError): return None
    got = {int(m[1], 16) for k in have if (m := re.fullmatch(r'(?:master_key|titlekek|key_area_key_application)_([0-9a-f]{2})', k))}; need = set()
    for p in paths:
        try:
            files = dumps.entries(p)
            with open(p, 'rb') as f:
                for name, at, _ in files:
                    if not name.lower().endswith(('.nca', '.ncz')): continue
                    f.seek(at + SECTOR); h = _xts(header, f.read(SECTOR), 1)
                    if h[:4] == b'NCA3': need.add(max(max(h[0x06], h[0x20]) - 1, 0))
        except (OSError, BuildError, struct.error, ValueError): continue
    return (f'master_key_{max(need):02x}', f'master_key_{max(got):02x}') if got and need and max(need) > max(got) else None


def _romfs(b):   # {name: bytes} of the files in a RomFS image
    _, _, _, _, _, _, _, table, size, data = struct.unpack_from('<10Q', b); out, at = {}, table
    while at < table + size:
        off, n, _, name = struct.unpack_from('<QQII', b, at + 8)
        out[b[at + 0x20:at + 0x20 + name].decode('utf-8', 'replace')] = b[data + off:data + off + n]; at += 0x20 + (name + 3 & ~3)
    return out


def control(path, tid, keys):
    """The files of the control NCA of title tid in a dump ({name: bytes}), {} when it has none"""
    files = dumps.entries(path)
    with open(path, 'rb') as f:
        for name, at, _ in files:
            if not name.endswith('.nca'): continue
            f.seek(at); head = _xts(keys['header_key'], f.read(0xC00), 0)
            if head[0x200:0x204] != b'NCA3' or head[0x205] != 2 or struct.unpack_from('<Q', head, 0x210)[0] != tid: continue
            start, fs = struct.unpack_from('<I', head, 0x240)[0] * SECTOR, head[0x400:0x600]
            if fs[4] not in (1, 3): return {}   # not plain, not AES-CTR
            off, size = struct.unpack_from('<QQ', fs, 0x18 + 5 * 0x18)   # the RomFS is the last level of the hash tree (IVFC)
            if fs[8:12] != b'IVFC' or not 0 < size <= LIMIT: return {}
            lead = (start + off) % 16; f.seek(at + start + off - lead); data = f.read(lead + size)
            if fs[4] == 3:
                AES = dumps.aes_mod(); n = int.from_bytes(fs[0x140:0x148][::-1] + ((start + off) // 16).to_bytes(8, 'big'), 'big')
                data = AES.new(_section_key(head, files, f, keys), AES.MODE_CTR, nonce=b'', initial_value=n).decrypt(data)
            return _romfs(data[lead:])
    return {}


def languages(tid):   # the base game's languages by its control data, [] when that was never read; an update may add some
    return nacp.languages(user_dir() / 'covers' / tid / 'control.nacp')


def look(game, keys):
    """(name, path of the icon) of a library game, ('', '') when they cannot be read"""
    d = user_dir() / 'covers' / game.tid; icon, stamp = d / 'icon.jpg', d / 'dump.txt'
    if not game.base: return '', ''
    st = game.base.stat(); now = f'{game.base.name}\n{st.st_size} {st.st_mtime_ns}\n'
    try:
        if not (stamp.is_file() and stamp.read_text(encoding='utf-8') == now):
            if not keys: return '', ''
            got = control(game.base, int(game.tid, 16), key_file(keys))
            pick = got.get('icon_AmericanEnglish.dat') or next((v for k, v in sorted(got.items()) if k.startswith('icon_')), b'')
            if 'control.nacp' not in got or pick[:2] != b'\xff\xd8': return '', ''
            d.mkdir(parents=True, exist_ok=True); icon.write_bytes(pick); (d / 'control.nacp').write_bytes(got['control.nacp']); stamp.write_text(now, encoding='utf-8', newline='\n')
        return nacp.name(d / 'control.nacp'), str(icon) if icon.is_file() else ''
    except (OSError, ValueError, KeyError, IndexError, StopIteration, struct.error, BuildError): return '', ''
