#!/usr/bin/env python3
# Telltale Tool archives (.ttarch2) and the shader pack in one of them (.t3fxpack), as The Wolf Among Us Remastered (SDK 22.2.5) has them; read by shader_split.py. Worked out from that game's files.
# Archive: a wrapper, then the archive proper.
#   · wrapper 'NCTT' + u64 length: stored; 'ZCTT' + u32 chunk size, u32 chunk count, u64 ×(count + 1) chunk offsets (from the wrapper's start): raw deflate chunks, each a full chunk long once inflated.
#     The engine's encrypted ('ECTT') and Oodle ('zCTT') wrappers are not read
#   · '4ATT', u32 length of the names, u32 count; entries of 28 bytes {u64 hash of the name, u64 offset, u32 length, u32 0, u16 names block (64 KB each), u16 offset in that block}; the names, NUL-ended; the data.
#     Entry offsets count from the end of the names. A member can be wrapped once more (the shader pack is, in a stored archive)
# Shader pack: u32 version hash, u32 highest effect number, u32 variations, u32 stages, u32 end of the tables; three tables with nothing between them, then the stages' data
#   · stages, 32 bytes each: {u32 kind (0 vertex, 1 pixel, 3 compute), 5 u32 of flags, u32 offset from the pack's start, u32 length}; one stage's data follows the other's. Data = reflection records, the code area,
#     u32 length of the control section, the control section (to the end). Nothing in it is aligned
#   · variations, of variable length: {u32 effect, 6 u32 (feature bits, a hash), u32 passes, u32 n, n × 12 bytes}, then each pass: a compute one
#     {u32 ×3 thread group, u32 stage}, a graphics one {u32 ×6, u32 vertex stage, u32 pixel stage or -1, u32 -1}
import struct, zlib
WRAPPED, STORED, ARCHIVE, NONE = b'ZCTT', b'NCTT', b'4ATT', 0xffffffff
CTL, GFX, CS = bytes.fromhex('34127698'), bytes.fromhex('78563412'), bytes.fromhex('79563412')
KINDS = {0: 'vs', 1: 'ps', 3: 'cs'}

class Unwrapped:
    """The bytes inside a wrapper, read by range: an archive of 1 GB is inflated only where its index and the wanted member are"""
    def __init__(self, f, at=0):
        self.f, self.at, self.last = f, at, (None, b''); f.seek(at); magic = f.read(4)
        if magic == STORED: self.off = None; self.base = 12
        elif magic == WRAPPED:
            self.chunk, n = struct.unpack('<II', self._take(8))
            if not self.chunk or n > 1 << 24: raise ValueError(f'a wrapper of {n} chunks of {self.chunk} bytes')
            self.off = struct.unpack(f'<{n + 1}Q', self._take(8 * (n + 1)))
        else: raise ValueError(f'wrapper {magic!r} is not read')

    def _take(self, n):
        d = self.f.read(n)
        if len(d) != n: raise ValueError(f'the file ends {n - len(d)} bytes early')
        return d

    def _chunk(self, k):
        if self.last[0] != k:
            if not k < len(self.off) - 1: raise ValueError(f'chunk {k} of {len(self.off) - 1}')
            self.f.seek(self.at + self.off[k]); self.last = k, zlib.decompress(self._take(self.off[k + 1] - self.off[k]), -15)
            if len(self.last[1]) != self.chunk: raise ValueError(f'chunk {k} is {len(self.last[1])} bytes, not {self.chunk}')
        return self.last[1]

    def read(self, at, n):
        if self.off is None: self.f.seek(self.at + self.base + at); return self._take(n)
        out = b''.join(self._chunk(k) for k in range(at // self.chunk, (at + n + self.chunk - 1) // self.chunk))
        return out[at % self.chunk:at % self.chunk + n]

    def all(self):
        if self.off is None: self.f.seek(self.at + 4); return self.read(0, struct.unpack('<Q', self._take(8))[0])
        return b''.join(self._chunk(k) for k in range(len(self.off) - 1))

def members(u):
    """An archive's members → [(name, offset in the unwrapped bytes, length)]"""
    if u.read(0, 4) != ARCHIVE: raise ValueError(f'archive version {u.read(0, 4)!r} is not read')
    names, n = struct.unpack('<II', u.read(4, 8)); d = u.read(12, 28 * n + names); base = 12 + len(d); out = []
    for i in range(n):
        _, off, size, _, block, at = struct.unpack_from('<QQIIHH', d, 28 * i); s = 28 * n + block * 0x10000 + at; e = d.find(b'\0', s)
        if e < 0: raise ValueError(f'the name of member {i} is outside the names')
        out.append((d[s:e].decode('utf-8', 'replace'), base + off, size))
    return out

def packs(path):
    """The shader packs of an archive file → (name, the pack's bytes), any wrapper of its own taken off"""
    with open(path, 'rb') as f:
        u = Unwrapped(f)
        for name, at, size in members(u):
            if not name.lower().endswith('.t3fxpack'): continue
            d = u.read(at, size)
            if d[:4] in (WRAPPED, STORED):
                import io
                d = Unwrapped(io.BytesIO(d)).all()
            yield name, d

def stage(d, i, kind, at, size):
    """One stage's data → (stage, control section, code area)"""
    x = d[at:at + size]; st = KINDS.get(kind)
    if st is None or len(x) != size: raise ValueError(f'stage {i}: kind {kind}, {size} bytes at {at:#x}')
    g = x.find(CS if st == 'cs' else GFX)
    # the control section's length stands right before it, and the section ends the data
    c = x.find(CTL, g + 1)
    while c >= 0 and struct.unpack_from('<I', x, c - 4)[0] != size - c: c = x.find(CTL, c + 1)
    if g < 0 or c < 0: raise ValueError(f'stage {i}: no code area or control section')
    return st, x[c:], x[g:c - 4]

def variations(d, at, end, count, kinds):
    """The variation table → [(effect, {stage: index})], one entry per pass; it must end exactly at the tables' end"""
    out = []; u32 = lambda p, n: struct.unpack_from(f'<{n}I', d, p) if p + 4 * n <= end else (NONE,) * n
    for i in range(count):
        effect, passes, n = *u32(at, 1), *u32(at + 28, 2)
        if not 0 < passes <= 16 or n > 64: raise ValueError(f'variation {i} at {at:#x}: {passes} passes, {n} items')
        at += 36 + 12 * n
        for _ in range(passes):
            g = u32(at, 9); c = u32(at, 4)
            if all(0 < x <= 1024 for x in c[:3]) and kinds.get(c[3]) == 'cs': out.append((effect, {'cs': c[3]})); at += 16
            elif kinds.get(g[6]) == 'vs' and (g[7] == NONE or kinds.get(g[7]) == 'ps') and g[8] == NONE: out.append((effect, {'vs': g[6], **({'ps': g[7]} if g[7] != NONE else {})})); at += 36
            else: raise ValueError(f'variation {i}, the pass at {at:#x}: stages {g}')
    if at != end: raise ValueError(f'the variations end at {at:#x}, the tables at {end:#x}')
    return out

def shaders(d, label):
    """A shader pack → [(where, stage, control section, code area)]: each vertex / pixel pair of the variations once ('…#var<n>', which var_pairs reads), then the stages no pair holds"""
    _, last, nvar, nst, end = struct.unpack_from('<5I', d); at = 20 + 32 * nst
    if not at <= end <= len(d): raise ValueError(f'the tables end at {end:#x} of {len(d):#x}')
    rows = [struct.unpack_from('<8I', d, 20 + 32 * i) for i in range(nst)]
    st = [stage(d, i, r[0], r[6], r[7]) for i, r in enumerate(rows)]; out, seen, used = [], set(), set()
    for i, (effect, v) in enumerate(variations(d, at, end, nvar, {i: s[0] for i, s in enumerate(st)})):
        if effect > last: raise ValueError(f'pass {i}: effect {effect}, the highest is {last}')
        if 'vs' in v and 'ps' in v and (v['vs'], v['ps']) not in seen:
            seen.add((v['vs'], v['ps'])); used |= {v['vs'], v['ps']}
            out += [(f'{label}#T3FX@{effect}#var{i}', *st[k]) for k in (v['vs'], v['ps'])]
    return out + [(f'{label}#T3FX@stage{i}', *s) for i, s in enumerate(st) if i not in used]
