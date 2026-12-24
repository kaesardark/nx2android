# The player's library (porter library / build, the Library tab): the games in the folders the player names, with their updates, DLC and mods, wherever they lie in there.
# The port itself takes one game in one folder (nsp.scan_nsps), so a build runs in <the games' folder>/_nx2android/<title ID>/, on hard links to the game's files: nothing is copied,
# nothing is written beside them, and the pipeline's own caches (<title ID>_build) stay there for the next build.
import os, re, zipfile
from dataclasses import dataclass, field
from pathlib import Path

from porter import dumps, mods
from porter.upstream import BuildError, nsp

STAGE = '_nx2android'
OWN = re.compile(rf'{STAGE}$|\..*|[0-9A-F]{{16}}_(build|survey)$|.*-data(\.partial)?$', re.I)   # this app's folders, and hidden ones: never scanned
PART = re.compile(r'(base|base ?game|games?|nsp|nsz|xci|xcz|updates?|upd|patch|dlc|игра|база|обновлени[ея])', re.I)   # a folder of one part of a game, not the game's
ARCHIVES = ('.rar', '.7z')
TRANSLATION = re.compile(r'(?<![a-zа-я])(rus?|russian|ukr|ukrainian)(?![a-zа-я])|русс|русиф|перевод|озвуч|локализ|translat|locali[sz]|language', re.I)


@dataclass
class Game:
    tid: str                      # the base game's title ID, 16 upper-case hex digits
    root: Path                    # the player's folder it was found in
    base: Path = None
    updates: list = field(default_factory=list)
    dlc: list = field(default_factory=list)
    home: Path = None             # the folder that holds this game only: where its mods are looked for (None: loose files among other games)
    name: str = ''
    notes: list = field(default_factory=list)
    problem: str = ''             # why it cannot be built, as far as the files say

    @property
    def files(self): return list(dict.fromkeys(p for p in [self.base, *self.updates, *self.dlc] if p))   # a merged dump is its own update and DLC

    @property
    def bytes(self): return sum(p.stat().st_size for p in self.files)


def _walk(top):   # every file under top, without this app's own folders
    for d, subs, names in os.walk(top):
        subs[:] = sorted(s for s in subs if not OWN.fullmatch(s))
        for n in sorted(names): yield Path(d) / n


def _titles(p, hk):
    try: got = nsp.titles_of(p, hk)
    except (OSError, ValueError, IndexError, KeyError): got = []   # a damaged dump: its name may still tell
    if got: return got
    m = re.search(r'\[([0-9A-Fa-f]{16})\]', p.name)
    return [int(m[1], 16)] if m else []


def _kind(tid):   # (the base game's title ID, base | update | dlc), as nsp.scan_nsps files them
    low = tid & 0xFFF
    return (tid, 'base') if low == 0 else (tid & ~0xFFF, 'update') if low == 0x800 else ((tid & ~0xFFF) - 0x1000, 'dlc')


def _file_name(p): return re.sub(r'\s+', ' ', re.sub(r'\[[^\]]*\]', ' ', p.stem).replace('_', ' ')).strip() or p.stem


def scan_all(roots, keys=None):
    """([Game], [dumps with no title ID to read]) of the folders in roots, by name"""
    hk = nsp.header_key(keys) if keys else None
    games, unknown, owner = {}, [], {}
    for root in dict.fromkeys(Path(r).expanduser().resolve() for r in roots):
        for p in _walk(root):
            if p.suffix.lower()[1:] not in dumps.EXTS or p in owner: continue
            tids = _titles(p, hk) if p.stat().st_size else []
            if not tids: unknown.append(p); owner[p] = None; continue
            app = _kind(tids[0])[0]; owner[p] = app
            g = games.setdefault(app, Game(f'{app:016X}', root))
            for kind in dict.fromkeys(k for a, k in map(_kind, tids) if a == app):
                if kind == 'update': g.updates.append(p)
                elif kind == 'dlc': g.dlc.append(p)
                elif g.base: g.notes.append(f'more than one base game: {p.name} is left out')
                else: g.base, g.root = p, root
    under = {}   # {folder: the games with a file somewhere in it}
    for q, a in owner.items():
        if a is not None:
            for d in q.parents: under.setdefault(d, set()).add(a)
    for app, g in games.items():
        first = g.base or g.files[0]
        d = Path(os.path.commonpath([p.parent for p in g.files]))
        while PART.fullmatch(d.name) and g.root in d.parent.parents: d = d.parent   # <game>/NSP/x.nsp: the mods lie beside NSP
        if (d == g.root or g.root in d.parents) and under[d] == {app}: g.home = d
        g.name = g.home.name if g.home and g.home != g.root else _file_name(first)
        if not g.base: g.problem = 'no base game file, only updates or DLC'
        g.notes += [f'{p.name}: no [v<number>] in its name, so the update may be left out' for p in g.updates if p != g.base and nsp.version_of(p) is None]
    return sorted(games.values(), key=lambda g: g.name.casefold()), unknown


def scan(roots, keys=None): return scan_all(roots, keys)[0]


def stage(g):
    """The folder a build of g runs in, holding hard links to its files → its path. The game's own folder on a drive without hard links (exFAT), when it holds nothing else"""
    if not g.base: raise BuildError(f'{g.name}: {g.problem}')
    names = {}
    for p in g.files:
        if names.setdefault(p.name.casefold(), p) != p: raise BuildError(f'{g.name}: two files are named {p.name} ({p.parent} and {names[p.name.casefold()].parent}): rename one')
    d = g.root / STAGE / g.tid; d.mkdir(parents=True, exist_ok=True)
    for q in d.iterdir():   # links to files that are not the game's any more
        if q.is_file() and q.suffix.lower()[1:] in dumps.EXTS and not ((p := names.get(q.name.casefold())) and os.path.samefile(p, q)): q.unlink()
    try:
        for p in g.files:
            if not (d / p.name).exists(): os.link(p, d / p.name)
    except OSError as e:
        for q in d.iterdir():
            if q.is_file() and q.name.casefold() in names: q.unlink()
        own = g.base.parent
        others = [q for q in own.iterdir() if q.is_file() and q.suffix.lower()[1:] in dumps.EXTS and q not in g.files]
        if all(p.parent == own for p in g.files) and not others: return own
        raise BuildError(f'{g.name}: this drive cannot link its files into {d} ({e}). Put the base game, updates and DLC of this game, and nothing else, in a folder of its own, '
                         'or move the games to an NTFS drive') from e
    return d


# ---- mods ----
def _rows(files, tid):
    """The mods among file paths (tuples of parts): {(root, how to name it from the top): the first file that replaces an executable, or None}"""
    out = {}
    for parts in files:
        root, kind = mods._root_of(parts, tid)
        if root is None or kind is None: continue
        pick = root
        if not root:   # right at the top: the folder (romfs, exefs, atmosphere …) or the patch file itself
            pick = parts[:2] if parts[0].casefold() == 'exefs_patches' and len(parts) > 2 else parts[:1]
        bad = '/'.join(parts) if kind == 'code' and not parts[-1].casefold().startswith('readme') else None
        out[pick] = out.get(pick) or bad
    return out


def find_mods(home, tid):
    """[{name, spec (porter port --mod), translation, code, problem}] of the mods in a game's folder. problem: why one cannot be built in ('' when it can); code: executable (it replaces
    a module of the game), archive (RAR, 7z) or unreadable"""
    if not home: return []
    home = Path(home); out, loose = [], []

    def row(name, spec, bad=None, code='', problem=''):
        if bad: code, problem = 'executable', f'{bad} replaces the game\'s executable: only .ips and .pchtxt code patches can be built in'
        if not code:
            try: mods.load(spec, tid)
            except (BuildError, OSError) as e: code, problem = 'unreadable', str(e)
        out.append(dict(name=name, spec=spec, translation=bool(TRANSLATION.search(name)), code=code, problem=problem))

    for p in _walk(home):
        parts = p.relative_to(home).parts
        if mods._root_of(parts, tid) != (None, None): loose.append(parts); continue   # a file of a mod, a RomFS .zip too
        ext = p.suffix.casefold(); name = '/'.join(parts)
        if ext in ARCHIVES: row(name, str(p), code='archive', problem=f'{ext[1:].upper()} archives are not read: unpack it into the game\'s folder')
        elif ext == '.zip':
            try:
                with zipfile.ZipFile(p) as z: found = _zip_rows(mods._members(z), tid)
            except (BuildError, OSError, zipfile.BadZipFile) as e: row(name, str(p), code='unreadable', problem=str(e)); continue
            for sub, bad in found.items(): row(name + (f'/{sub}' if sub else ''), str(p) + (f'{mods.SPLIT}{sub}' if sub else ''), bad)
    for pick, bad in _rows(loose, tid).items(): row('/'.join(pick), str(home.joinpath(*pick)), bad)
    return sorted(out, key=lambda m: m['name'].casefold())


def _zip_rows(members, tid):   # {folder in the ZIP ('' for a ZIP that is one mod): the executable it replaces or None}
    roots = {}
    for n in members:
        parts = tuple(n.split('/')); root, kind = mods._root_of(parts, tid)
        if root is None or kind is None: continue
        bad = n if kind == 'code' and not parts[-1].casefold().startswith('readme') else None
        roots['/'.join(root)] = roots.get('/'.join(root)) or bad
    return {'': next(iter(roots.values()))} if len(roots) == 1 else roots


def by_id(roots, tid, keys=None):
    """The Game with this title ID in the folders (BuildError when it is not there)"""
    g = next((g for g in scan(roots, keys) if g.tid == tid.upper()), None)
    if not g: raise BuildError(f'{tid} is not in the game folders ({", ".join(map(str, roots)) or "none set: porter config games <folder>"})')
    return g
