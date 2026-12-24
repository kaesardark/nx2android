# The player's firmware dump as they have it: a folder of the console's .nca files, at any depth, or a .zip of one. The system data tool (nx_extract --sysdata) reads one flat folder, so
# a zip's .nca files are unpacked into <user dir>/firmware, once, when a port first needs them (porter/pipeline.py extract_sysdata); the zip may be deleted after that.
import json, os, re, shutil, zipfile, zlib
from collections import Counter
from pathlib import Path

from porter.paths import user_dir
from porter.upstream import BuildError

NCA = re.compile(r'(?:(.*)/)?([\w.-]+\.nca)(/\d\d)?', re.I | re.A)   # a file, or a folder of 00, 01… parts as the NAND keeps large ones
DEPTH = 4   # folders below the chosen one that are looked into


def _under(folder):   # the files' paths below a folder, with /
    for d, dirs, files in os.walk(folder):
        rel = Path(d).relative_to(folder)
        if len(rel.parts) >= DEPTH: dirs.clear()
        yield from ((rel / f).as_posix() for f in files)


def _ncas(names): return [(n, m) for n in names if (m := NCA.fullmatch(n))]


def _zip(path):
    try: return zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e: raise BuildError(f'firmware: not a zip archive that can be opened: {path} ({type(e).__name__})') from None


def count(path):
    """How many .nca files a firmware folder or zip holds; BuildError when it is neither"""
    path = Path(path)
    if path.is_dir(): names = _under(path)
    elif path.is_file():
        with _zip(path) as z: names = z.namelist()
    else: raise BuildError(f'firmware: no such folder or zip archive: {path}')
    return len({(m[1], m[2].lower()) for _, m in _ncas(names)})


def _stamp(path): s = path.stat(); return dict(path=str(path), bytes=s.st_size, mtime=s.st_mtime_ns)


def unpacked(path):
    """The folder a zip was unpacked into, None when it was not, or the zip there is another one now"""
    d = user_dir() / 'firmware'
    try: k = json.loads((d / 'source.json').read_text(encoding='utf-8')); return d if k['path'] == str(path) and (not Path(path).exists() or k == _stamp(Path(path))) else None
    except (OSError, ValueError, KeyError, TypeError): return None


def check(path):   # before a port starts; its files are read later, and only for a game that needs them
    if not unpacked(path) and not Path(path).is_dir(): count(path)


def folder(path):
    """The flat folder with the .nca files of a firmware folder or zip"""
    path = Path(path)
    if path.is_dir():
        at = Counter(m[1] or '' for _, m in _ncas(_under(path))); return path / at.most_common(1)[0][0] if at and '' not in at else path
    if d := unpacked(path): return d
    d = user_dir() / 'firmware'; tmp = d.with_name('firmware.partial'); shutil.rmtree(tmp, ignore_errors=True)
    try:
        with _zip(path) as z:
            found = _ncas(z.namelist())
            if not found: raise BuildError(f'firmware: no .nca files in {path}')
            for name, m in found:
                to = tmp / (m[2] + (m[3] or '')); to.parent.mkdir(parents=True, exist_ok=True)
                with z.open(name) as r, open(to, 'wb') as w: shutil.copyfileobj(r, w, 1 << 20)
        (tmp / 'source.json').write_text(json.dumps(_stamp(path)), encoding='utf-8'); shutil.rmtree(d, ignore_errors=True); tmp.replace(d)
    except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, NotImplementedError, OSError) as e:   # damaged, with a password, an unknown compression, a full disk
        if isinstance(e, BuildError): raise
        raise BuildError(f'firmware: {path} cannot be unpacked: {e}') from None
    finally: shutil.rmtree(tmp, ignore_errors=True)
    return d
