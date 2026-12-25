# PyInstaller spec of the bundle: python packaging/build_bundle.py runs it (docs/ARCHITECTURE.md "Distribution").
# One folder, one executable (packaging/nx2android.py) that is both the app and the Python the pipeline runs the engine's tools with. On Windows it is there twice: nx2kami.exe,
# the app, has no console, or a terminal window would stand behind it; nx2kami-cli.exe has one, for porter and the tools (the app starts it without a window). The tools are not
# frozen (they run from nxnative/ beside the executable), so the bundle carries the whole standard library and the modules they import.
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).parent
NOT_STDLIB = {'tkinter', 'turtle', 'turtledemo', 'idlelib', 'test', 'lib2to3', 'ensurepip', 'venv', 'pydoc_data', 'antigravity', 'this', '__phello__'}
hidden = collect_submodules('porter') + collect_submodules('gui')
for m in sorted(sys.stdlib_module_names - NOT_STDLIB):
    if m.startswith('_') and m not in ('__future__',): hidden.append(m); continue
    hidden += collect_submodules(m, filter=lambda n: not any(p in NOT_STDLIB or p in ('tests', 'test') for p in n.split('.'))) or [m]
datas, binaries = [], []
for pkg in ('capstone', 'lz4', 'PIL', 'yaml', 'fontTools', 'Crypto') + (('backports.zstd',) if sys.version_info < (3, 14) else ()):
    d, b, h = collect_all(pkg); datas += d; binaries += b; hidden += h
datas += [(str(p), 'gui') for p in sorted((ROOT / 'gui').glob('*.png'))]   # the window icon and the controls' marks

a = Analysis([str(ROOT / 'packaging/nx2android.py')], pathex=[str(ROOT)], binaries=binaries, datas=datas, hiddenimports=hidden,
             excludes=sorted(NOT_STDLIB - {'test'}), noarchive=False)
pyz = PYZ(a.pure)
# u: unbuffered, so the GUI gets each progress line as it is printed; X utf8: the engine's tools write their tables with open() and no encoding
WIN = sys.platform == 'win32'
exes = [EXE(pyz, a.scripts, [('u', None, 'OPTION'), ('X utf8', None, 'OPTION')], exclude_binaries=True, name=name, console=console, upx=False,
            icon=str(ROOT / 'packaging/nx2android.ico') if WIN else None)   # the Mac bundle is a folder, not an .app: no icon there
        for name, console in ((('nx2kami', False), ('nx2kami-cli', True)) if WIN else (('nx2kami', True),))]
coll = COLLECT(*exes, a.binaries, a.datas, name='nx2kami', upx=False)
