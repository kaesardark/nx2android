#!/usr/bin/env python3
# ZBIC, the NSO compression of Switch firmware 22 (NSO flags bit 7; first met in The Wolf Among Us Remastered, SDK 22.2.5): zstd 1.5.7 whose frames start with 'ZBIC' and whose FSE table
# descriptions (the sequences' three tables and the Huffman weights') are one number each, coded by binary interpolative coding, instead of zstd's own form (RFC 8878 4.1.1).
# to_zstd() writes those descriptions again in zstd's form, so the zstd module decodes the rest. plain() turns the modules of an extracted ExeFS that use it into uncompressed NSOs of
# the same content and build ID, checked against the SHA-256 of each segment in the NSO header: every reader after the extraction (patch_nso.py, profile_guess.py, ...) stays as it is.
# The format: https://switchbrew.org/wiki/22.0.0 and NSO0, and Switch2RECOMP-turbo's zbic.py (Copyright 2026 ChrisColeTech, MIT), whose way of going through standard zstd this follows.
# Usage: zbic.py <ExeFS dir>
import hashlib, os, struct, sys
from pathlib import Path

ZBIC, ZSTD = b'ZBIC', bytes.fromhex('28b52ffd')
FLAG = 0x80   # NSO flags: bits 0-2 a segment is compressed, 3-5 its hash is checked, 6 execute-only text, 7 ZBIC instead of LZ4


def _zstd():
    try: from compression import zstd
    except ImportError: from backports import zstd   # (requirements.txt, before Python 3.14)
    return zstd


def _halves(lo, hi):   # the order the coder visits a range in: its middle, the upper half, the lower half
    if hi - lo < 2: return
    mid = (lo + hi) // 2; yield mid, lo, hi
    yield from _halves(mid, hi); yield from _halves(lo, mid)


def read_table(b, max_symbol):
    """A ZBIC table description at the start of b → (the symbols' normalized counts, table log, its length). Byte 0: bits 0-6 the number's length, bit 7 some symbol has the count -1.
    The number is read from its last byte; its digits (mixed radix): last symbol - 1 (base 52), log - 5 (8), the counts' sum - 1, then the sums before each symbol in _halves order"""
    if not b or (b[0] & 0x7F) + 1 > len(b): raise ValueError('ZBIC: a table description is cut off')
    n = size = b[0] & 0x7F; low = b[0] >> 7; v = 0
    def more():
        nonlocal v, n
        while n and v < 1 << 40: v = v << 8 | b[n]; n -= 1
    def digit(base):
        nonlocal v
        more(); v, d = divmod(v, base); return d
    last = digit(52) + 1; log = digit(8) + 5; total = digit(1 << log) + 1 + (last + 1 if low else 0)
    span = 1 << last.bit_length()   # the power of two above the last symbol
    if last > max_symbol: raise ValueError('ZBIC: a table description has too many symbols')
    sums = [0] * (span + 1); sums[span] = total
    for mid, lo, hi in _halves(0, span):
        if sums[hi] < sums[lo]: raise ValueError('ZBIC: a damaged table description')
        sums[mid] = sums[lo] + (digit(sums[hi] - sums[lo] + 1) if sums[hi] > sums[lo] else 0)
    if sums[1]: digit(sums[1] + 1)   # one more digit that says nothing (the coder's table ends with the range 0 .. 1)
    more()
    counts = [sums[k + 1] - sums[k] - low for k in range(last + 1)]
    if n or sum(abs(c) for c in counts) != 1 << log: raise ValueError('ZBIC: a damaged table description')
    return counts, log, size + 1


def write_table(counts, log):
    """The same table in zstd's form (RFC 8878 4.1.1)"""
    out, n, left, k = log - 5, 4, (1 << log) + 1, 0
    def put(v, bits): nonlocal out, n; out |= v << n; n += bits
    while left > 1:
        if k >= len(counts): raise ValueError('ZBIC: a table description does not add up')
        c = counts[k]; k += 1; bits = left.bit_length(); half = 1 << bits - 1; short = 2 * half - 1 - left   # values 0 .. left: the first `short` take a bit less
        v = c + 1; left -= abs(c)
        if v < short: put(v, bits - 1)
        else: put(v + short if v >= half else v, bits)
        if not c:   # then how many more zeros, two bits at a time
            z = 0
            while k + z < len(counts) and not counts[k + z]: z += 1
            k += z
            while z >= 3: put(3, 2); z -= 3
            put(z, 2)
    if left != 1: raise ValueError('ZBIC: a table description does not add up')
    return out.to_bytes((n + 7) // 8, 'little')


def _literals(b):   # a compressed block's literals section → (it in zstd's form, its length in b)
    kind, form = b[0] & 3, b[0] >> 2 & 3
    if kind < 2:   # stored, or one byte repeated
        head = (1, 2, 1, 3)[form]; size = int.from_bytes(b[:head], 'little') >> (3 if head == 1 else 4); n = head + (1 if kind else size); return b[:n], n
    head, bits = ((3, 10), (3, 10), (4, 14), (5, 18))[form]; v = int.from_bytes(b[:head], 'little') >> 4; size, packed = v & (1 << bits) - 1, v >> bits
    body = b[head:head + packed]; end = head + packed
    if len(body) != packed: raise ValueError('ZBIC: a block is cut off')
    if kind == 2 and body and body[0] < 128:   # Huffman weights in FSE
        w = body[1:1 + body[0]]; counts, log, n = read_table(w, 255); w2 = write_table(counts, log) + w[n:]
        if len(w2) > 127: raise ValueError('ZBIC: a Huffman table that zstd has no form for')
        body = bytes([len(w2)]) + w2 + body[1 + body[0]:]
    while form and max(size, len(body)) >> bits and form < 3: form += 1; bits = (10, 10, 14, 18)[form]
    if max(size, len(body)) >> bits: raise ValueError('ZBIC: literals that zstd has no form for')
    return (kind | form << 2 | size << 4 | len(body) << 4 + bits).to_bytes((3, 3, 4, 5)[form], 'little') + body, end


def _block(b):   # a compressed block: the literals, then the sequences' count, their tables' modes and tables, and the bit stream
    out, p = _literals(b); out = bytearray(out)
    n = 1 if b[p] < 128 else 2 if b[p] < 255 else 3; out += b[p:p + n]
    if not b[p]: return bytes(out + b[p + n:])
    p += n; modes = b[p]; out.append(modes); p += 1
    for shift, top in ((6, 35), (4, 31), (2, 52)):   # literal lengths, offsets, match lengths
        mode = modes >> shift & 3
        if mode == 1: out += b[p:p + 1]; p += 1
        elif mode == 2: counts, log, n = read_table(b[p:], top); out += write_table(counts, log); p += n
    return bytes(out + b[p:])


def to_zstd(b):
    """One ZBIC frame → the same frame as standard zstd"""
    if b[:4] != ZBIC: raise ValueError('not a ZBIC frame')
    d = b[4]; p = 5 + (0 if d & 32 else 1) + (0, 1, 2, 4)[d & 3] + (1 if d & 32 else 0, 2, 4, 8)[d >> 6]; out = bytearray(ZSTD + b[4:p]); last = 0
    while not last:
        h = int.from_bytes(b[p:p + 3], 'little'); last, kind, size = h & 1, h >> 1 & 3, h >> 3; p += 3; n = 1 if kind == 1 else size
        if kind == 3 or p + n > len(b) or len(b) < 8: raise ValueError('ZBIC: a damaged or cut off frame')
        c = b[p:p + n]; p += n
        if kind == 2: c = _block(c); size = len(c)
        if kind == 2 and size > 1 << 17: raise ValueError('ZBIC: a block that zstd has no form for')
        out += (last | kind << 1 | size << 3).to_bytes(3, 'little') + c
    return bytes(out + b[p:p + (4 if d & 4 else 0)])


def decompress(b, size):
    z = _zstd()
    try: out = z.ZstdDecompressor().decompress(to_zstd(bytes(b)), max_length=size + 1)
    except (z.ZstdError, IndexError) as e: raise ValueError(f'ZBIC: {e}') from None
    if len(out) != size: raise ValueError(f'ZBIC: {len(out)} bytes instead of {size}')
    return out


def plain_nso(d):
    """An NSO's bytes with its ZBIC segments stored, or None when it has none"""
    if d[:4] != b'NSO0' or len(d) < 0x100: return None
    flags, = struct.unpack_from('<I', d, 0xC)
    if not flags & FLAG: return None
    stored = struct.unpack_from('<III', d, 0x60); segs = [struct.unpack_from('<III', d, 0x10 + i * 0x10) for i in range(3)]; out = bytearray(d[:segs[0][0]])
    for i, (at, _, size) in enumerate(segs):
        raw = d[at:at + stored[i]]; raw = decompress(raw, size) if flags >> i & 1 else raw
        if flags >> i + 3 & 1 and hashlib.sha256(raw).digest() != d[0xA0 + i * 0x20:0xC0 + i * 0x20]: raise ValueError(f'ZBIC: segment {i} does not match its hash in the NSO header')
        struct.pack_into('<I', out, 0x10 + i * 0x10, len(out)); struct.pack_into('<I', out, 0x60 + i * 4, len(raw)); out += raw
    struct.pack_into('<I', out, 0xC, flags & ~(FLAG | 7)); return bytes(out)


def plain(exefs):
    """Each ZBIC module of an ExeFS folder in place as an uncompressed NSO → their names"""
    done = []
    for p in sorted(Path(exefs).iterdir()):
        if not p.is_file(): continue
        try: d = plain_nso(p.read_bytes())
        except (ValueError, IndexError, struct.error) as e: raise ValueError(f'{p.name}: {e}') from None
        if d is None: continue
        t = p.with_name(p.name + '.part'); t.write_bytes(d); os.replace(t, p); done.append(p.name)   # (a new file: the old one can be a hard link)
    return done


if __name__ == '__main__': print('\n'.join(plain(sys.argv[1])))
