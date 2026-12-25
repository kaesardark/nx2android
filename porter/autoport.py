# One build from the library (porter plan / build, the Library tab): the driver and the settings for the chosen device, the player's mods, the staged folder and the kept profile,
# then the port as `porter port` runs it. The pipeline knows nothing of the library: everything goes in as its ordinary options.
import re, time
from pathlib import Path

from porter import config, covers, datapack, devices, drivers, gameinfo, library, mygames, pipeline, profiles, toolchain
from porter.adb import Adb, AdbError
from porter.upstream import BuildError, say


def _adb(serial=''):   # the named, the configured or the only connected device; AdbError when there is none
    cfg = config.load()
    adb = Adb(toolchain.find_adb(cfg), serial or cfg.get('device'), log=say); adb.pick(); return adb


def connected(serial=''):
    """The Device of the connected (or the named) one; AdbError when there is none to ask"""
    adb = _adb(serial)
    return devices.detect(adb.prop('ro.product.model'), adb.gpu())


def target(name, serial=''):
    """The Device a build is for: a devices.DEVICES id, "connected", or a GPU's name ("Adreno 730") for one the catalogue lacks"""
    if name == 'connected':
        try: return connected(serial)
        except AdbError as e: raise BuildError(str(e)) from e
    if d := devices.by_id(name): return d
    if gpu := devices.gpu_name(name): return devices.Device('', gpu, gpu)
    raise BuildError(f'no such device: {name or "(none chosen)"}: one of {", ".join(d.id for d in devices.DEVICES)}, connected, or a GPU such as "Adreno 730"')


def device_log(package, serial=''):   # the app's own log on the device, '' when it cannot be read
    if not package: return ''
    try: return _adb(serial).read_text(f'{datapack.files_folder(package)}/log.txt')
    except AdbError: return ''


def settings(device, g, ap):
    """The device's preset for what the game's profile leaves open (settings.txt values)"""
    out = {k: v for k, v in device.preset.items() if not ap or k not in ap.settings}
    if 'docked' in out and (g and g.get('op_mode', '') or ap and any(e.startswith('DM_OPMODE') for e in ap.env)): del out['docked']   # the game's mode is the profile's to say
    return out


def tested_mode(g, ap):   # 'handheld' for a listed game its profile runs in that mode, else ''
    return 'handheld' if g and g.get('op_mode', '') == 'handheld' or ap and ap.settings.get('docked') == '0' else ''


def driver_for(device, g, ap):
    page = g.dir / 'README.md' if g else None
    return drivers.choose(device.gpu, ap.get('vulkan_driver') if ap else '', page.read_text(encoding='utf-8') if page and page.is_file() else '')


def plan(game, device, keys=None):
    """What a build of this game for this device would use, before it runs"""
    g, ap = profiles.by_title(int(game.tid, 16))
    return dict(title_id=game.tid, listed=bool(ap), device=device.as_dict(), driver=driver_for(device, g, ap).as_dict(), drivers=[dict(id=drivers.SYSTEM, name='')] + [dict(id=b.id, name=drivers.title(b.id)) for b in drivers.fits(device.gpu)],
                settings=settings(device, g, ap), mods=library.find_mods(game.home, game.tid), languages=covers.languages(game.tid), tested_mode=tested_mode(g, ap),
                missing_key=covers.missing_key(game.files, keys or config.load()['keys']))   # (needed, newest there) or None


def art(g):   # a wide picture of a listed game: the one its page (README.md) shows, '' without one
    page = g.dir / 'README.md' if g else None
    m = re.search(r'!\[[^\]]*\]\(([^)\s]+)\)', page.read_text(encoding='utf-8')) if page and page.is_file() else None
    p = (g.dir / m[1]).resolve() if m else None
    return str(p) if p and p.is_file() else ''


def row(game, keys=None):
    """A game as the library lists it (porter library --json)"""
    g, ap = profiles.by_title(int(game.tid, 16)); st = mygames.state(game.tid); android = profiles.entry(g, ap).status if g else ''
    title, cover = covers.look(game, keys); web = gameinfo.look(game.tid)
    status = 'blocked' if game.problem else mygames.status(android, st)
    return dict(title_id=game.tid, name=(g.get('name', '') if g else '') or title or st.get('name') or game.name, status=status, android=android, tested=ap.tested if ap else '',
                cover=cover or web['box'], art=web['back'] or art(g), info=web['info'], ask=web['ask'],
                reason=game.problem or (st.get('error', '') if status in ('blocked', 'failed') else ''), base=str(game.base or ''), updates=[p.name for p in game.updates],
                dlc=[p.name for p in game.dlc], bytes=game.bytes, home=str(game.home or ''), notes=game.notes, state=st)


def build(game, device, *, driver='', mods=(), language='', mode='', install=False, serial='', debug=False, replace_signer=False, jobs=None, keys=None, launch=False):
    """The port of a library game → the pipeline's result. driver: a drivers.BUILDS id or 'system' instead of the plan's; mode: docked | handheld instead of the preset"""
    if not device.supported: raise BuildError(f'{device.name}: the games need a GPU that reads BC-compressed textures (Adreno, Xclipse), and {device.gpu or "its GPU"} is not known to')
    if install:   # another device, or none, fails now and not after the shaders
        try: c = connected(serial)
        except AdbError as e: raise BuildError(f'{e}: connect the device, or build without installing') from e
        if c.gpu and c.gpu != device.gpu:
            raise BuildError(f'the connected device is {c.name} ({c.gpu}), and the build is for {device.name} ({device.gpu}): choose the connected device, or build without installing')
    if lack := covers.missing_key(game.files, keys or config.load()['keys']):   # now, not in the middle of the build
        raise BuildError(f'{game.name} needs {lack[0]}, and the newest key in your prod.keys is {lack[1]}: the game was made for a newer firmware. Update your Switch, dump prod.keys from it again and set the new file')
    g, ap = profiles.by_title(int(game.tid, 16))
    choice = drivers.Choice(driver, 'player') if driver else driver_for(device, g, ap)
    if choice.build != drivers.SYSTEM and choice.build not in drivers.BUILDS: raise BuildError(f'no such driver: {choice.build} ({", ".join(["system", *drivers.BUILDS])})')
    if choice.build != drivers.SYSTEM and not device.gpu.startswith('Adreno'): raise BuildError(f'{choice.build} is a Turnip driver, which runs on Adreno only; {device.name} has {device.gpu}')
    sets = {'docked': str(int(mode == 'docked'))} if mode else settings(device, g, ap)
    mygames.record(game.tid, target=device.id, gpu=device.gpu, driver=choice.build, mods=list(mods), settings=sets, built_at=time.strftime('%Y-%m-%d %H:%M'))
    try:
        folder = library.stage(game)
        if not g: mygames.seed_profile(game, folder / f'{game.tid}_build')
        lib = drivers.SYSTEM if choice.build == drivers.SYSTEM else drivers.ensure(choice.build)
        say(f'{game.name} for {device.name} ({device.gpu}): driver {drivers.title(choice.build) or "of the device"}' + (f'. {choice.note}' if choice.note else ''))
        o = pipeline.Options(folder=folder, vulkan_driver=lib, mods=list(mods), language=language or config.load().get('language', ''), any_language=True, experimental=not ap, install=install, device=serial,
                             debug=debug, keys=Path(keys) if keys else None, replace_signer=replace_signer, settings=[f'{k}={v}' for k, v in sets.items()], **({'jobs': jobs} if jobs else {}))
        r = pipeline.Port(o).run()
    except Exception as e:
        mygames.record(game.tid, error=str(e) if isinstance(e, (BuildError, AdbError)) else f'{type(e).__name__}: {e}'); raise
    finally:
        if freed := library.tidy(game): say(f'deleted the temporary copy of {game.name} and the unpacked files: {freed / 2**30:.1f} GB')
    mygames.record(game.tid, error='', verdict='', name=r['name'], package=r['package'], version=r['version'], apk=str(r['apk']), data=str(r['data']))
    if install and launch:
        try: _adb(serial).start_app(r['package']); say(f'started {r["name"]} on the device')
        except AdbError as e: say(f'[RED] {r["name"]} is installed but could not be started ({e}): open it on the device')
    return r
