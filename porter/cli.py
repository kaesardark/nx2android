# The command line (python -m porter …). Every command the GUI uses is here, so a port runs the same headless. Exit codes: 0 done, 1 error, 130 interrupted.
import argparse, json, os, sys
from pathlib import Path


def _parser():
    ap = argparse.ArgumentParser(prog='porter', description='Port your own Switch game files to an Android app (docs/ARCHITECTURE.md).')
    sub = ap.add_subparsers(dest='cmd', required=True)
    d = sub.add_parser('doctor', help='check the tools a port needs'); d.add_argument('--json', action='store_true'); d.add_argument('-k', '--keys')
    p = sub.add_parser('profiles', help='list the games the tool can port'); p.add_argument('--all', action='store_true', help='also the iOS profiles not ported to Android'); p.add_argument('--json', action='store_true')
    i = sub.add_parser('inspect', help='what a game folder holds and whether it can be ported'); i.add_argument('folder', help="the game's folder, or one dump file (a merged NSP / XCI carries the base game, update and DLC)"); i.add_argument('--json', action='store_true')
    i.add_argument('-k', '--keys', help='prod.keys (default: the configured one): reads the title ID of a dump with no [title ID] in its name')
    po = sub.add_parser('port', help='make the APK and the data pack (and install them)')
    po.add_argument('folder', help='the game\'s folder, or one dump file: its base game NSP / XCI / NSZ / XCZ, updates and DLC (a merged NSP / XCI carries them all)')
    po.add_argument('-k', '--keys', help='prod.keys (default: the configured one)')
    po.add_argument('-o', '--out', help='folder for the APK and the data pack (default: the game folder)')
    po.add_argument('-p', '--version', default='', help='version to pack, v<N> (default: the newest in the folder)')
    po.add_argument('-l', '--language', default='', help='game language, a code, a name or system (default: English)')
    po.add_argument('--any-language', action='store_true', help='a --language the game does not have: go on with English, or the game\'s first language, instead of stopping')
    po.add_argument('--app-name', default='', help='the app\'s name on the device (default: the game\'s name)')
    po.add_argument('--icon', default=None, metavar='FILE', help='a picture (PNG, JPEG) as the app\'s icon instead of the game\'s own, e.g. for one game of a collection whose games '
                    'all carry the collection\'s icon; one that is not square is cut to its middle, and the launcher shows it to the edge of its shape (default: the game\'s icon)')
    po.add_argument('--install', action='store_true', help='install on the connected device afterwards')
    po.add_argument('--device', default='', help='adb serial of the device to install on')
    po.add_argument('--replace-signer', action='store_true', help='uninstall an app of the same package signed with another key first (deletes its saves)')
    po.add_argument('--debug', action='store_true', help='a development build: debug information, debuggable, DM_CTL key presses')
    po.add_argument('--program', type=int, default=0, metavar='N', help='port program N of a multi-program application (a bundle whose launcher, program 0, starts its games): '
                    'its own app, title ID + N, which starts without the launcher')
    po.add_argument('--experimental', action='store_true', help='try a game not ported to Android yet (a profile guessed from a survey of its files; it may not start)')
    po.add_argument('--package', default='', help="the app's package instead of the profile's (a test install beside another build of the game)")
    po.add_argument('--native-keyboard', action='store_true', help='use the Android Unicode keyboard (requires JDK and Android SDK platform/build-tools)')
    po.add_argument('--external-display', action='store_true', help='build the external-screen gamepad activity (requires Android SDK platform and build-tools)')
    po.add_argument('--fps60', action='store_true', help='60 fps: the profile\'s own frame-rate cap, else the community\'s FPSLocker-Warehouse config of the game\'s build, fetched from GitHub')
    po.add_argument('--mod', dest='mods', action='append', default=[], metavar='PATH',
                    help='a mod of yours to build in, once per mod: a folder or .zip as emulators read them (exefs/<build ID>.ips or .pchtxt code patches, a romfs '
                         'folder; Atmosphère\'s atmosphere/ layout too) or one .ips / .pchtxt file. Code patches are applied to the module of their build ID before it is '
                         'rewritten, so they need a port again to change; RomFS files are read before the game\'s. PATH::FOLDER picks one mod of a pack that holds several')
    po.add_argument('--aspect', default='', metavar='W:H',
                    help='the picture\'s aspect (DM_PRESENT_ASPECT in env.txt) for a mod that makes the game draw a wider scene into its 16:9 frame, such as an '
                         'ultrawide mod: 21:9; the pause menu\'s Display Fit and Fill keep this aspect, Stretch fills the screen')
    po.add_argument('--touch', action='store_true',
                    help='a game played by touch: the on-screen gamepad starts hidden, so every touch but the menu button\'s goes to the game (the pause menu shows it again; '
                         'the first launch\'s default: the app keeps the player\'s own settings)')
    po.add_argument('--no-menu-button', action='store_true',
                    help='no on-screen menu button (DM_MENU_BUTTON=0 in env.txt): the Back gesture or key, or a controller\'s Home/Menu key, opens the pause menu; '
                         'it needs a port again (or env.txt edited) to show the button again')
    po.add_argument('--mt-replay', action='store_true',
                    help='multithread replay: the game\'s Vulkan commands are recorded on a thread of their own (DM_VK_MT_REPLAY=1 in env.txt), for a game whose replay '
                         'thread holds its frame rate back; it needs a port again (or env.txt edited) to turn off')
    po.add_argument('--vulkan-driver', default=None, metavar='FILE',
                    help='an arm64 Vulkan driver library (.so, such as Mesa\'s Turnip for Adreno) to pack in the APK and use instead of the device\'s own driver '
                         '(DM_VK_DRIVER in env.txt); the app falls back to the device\'s driver when the library does not load. A library not named lib*.so '
                         '(vulkan.purple.so) is packed as lib<name>, the only names Android extracts. A profile with vulkan_driver turnip gets Turnip without it (porter config turnip); '
                         '"system" keeps the device\'s driver')
    po.add_argument('--shared-font', default=None, metavar='FILE',
                    help='a TrueType font (.ttf, one font, not a collection) to pack as the system font the game asks for, instead of the device\'s Roboto: one with CJK '
                         'characters shows the Chinese and Korean text of a game that draws it with the system font (DM_SHARED_FONT in env.txt); never shipped with the tool')
    po.add_argument('--pipelines', default=None, metavar='FILE',
                    help='a starter list of pipelines to build before they are met (vk_pipelines.seed.bin in the data pack): the distinct records of other runs, '
                         'made by devtools/pipeline_seed.py from devices\' vk_pipelines.bin; the app\'s own record still grows as it plays')
    po.add_argument('--firmware', default=None, metavar='DIR|ZIP',
                    help="a folder, or a .zip, of your console's system content files (.nca: its firmware dump, NAND SYSTEM Contents/registered) for a game that reads system data "
                         "(android.tsv sysdata: Mario Kart 8 Deluxe's Mii heads come from MiiModel); never shipped with the tool (default: the configured one)")
    po.add_argument('--vercode-offset', type=int, default=None, metavar='N',
                    help='add N (0-65535) to the APK\'s versionCode, so a rebuild of the same game version installs over a build with a higher one and keeps its saves '
                         '(default: $NX2A_VERCODE_OFFSET, else 0)')
    po.add_argument('--stack-headroom', type=int, default=None, metavar='GB',
                    help='GB (0-8) added to the profile\'s thread stack region (256 MB in most profiles) for a game that aborts a second or so in, in the SDK, after making a few dozen threads: '
                         'the SDK maps each thread stack at a free address of the stack region and aborts when none is left (Dungeon Village 2 needs 1); it uses no memory')
    po.add_argument('--alias-headroom', type=int, default=None, metavar='GB',
                    help='GB (0-48) of extra guest address space (the alias region) for a game with virtual address memory, for a game whose log shows '
                         '"AllocateAddressRegion refused (0x1803)" before it crashes; it uses no memory (default: 8 for a game version the profile was not '
                         'brought up on, none for one it was)')
    po.add_argument('--setting', dest='settings', action='append', default=[], metavar='NAME=VALUE',
                    help="a pause-menu setting's value at the first launch, once per setting, over the profile's: docked=0, display=1 (settings.txt; the app keeps the player's own changes)")
    _romfs_at(po, 'with --install: ')
    po.add_argument('--jobs', type=int, default=os.cpu_count() or 8)
    po.add_argument('--progress', default='auto', choices=('auto', 'bar', 'lines', 'json', 'off'), help='json: one JSON event per line, for the GUI')
    ins = sub.add_parser('install', help='install a port made earlier'); ins.add_argument('data', help='the data pack folder (<App>-data)'); ins.add_argument('--apk', help='the APK (default: <App>.apk beside the pack)')
    ins.add_argument('--device', default=''); ins.add_argument('--replace-signer', action='store_true'); ins.add_argument('--progress', default='auto', choices=('auto', 'bar', 'lines', 'json', 'off'))
    _romfs_at(ins)
    dv = sub.add_parser('devices', help='the devices adb sees'); dv.add_argument('--json', action='store_true')
    t = sub.add_parser('tools', help='list, or download, the missing tools (Android NDK, .NET SDK, platform-tools) from Google and Microsoft')
    t.add_argument('--download', action='store_true', help='download and unpack them into the nx2kami folder (you accept their licenses)')
    t.add_argument('--only', default='', help='these instead of the missing ones: ndk, dotnet, adb (comma-separated)'); t.add_argument('--json', action='store_true')
    t.add_argument('--progress', default='auto', choices=('auto', 'bar', 'lines', 'json', 'off'))
    c = sub.add_parser('config', help='show or change the saved settings'); c.add_argument('key', nargs='?'); c.add_argument('value', nargs='?')
    sv = sub.add_parser('saves', help="a game's save between the device and this PC: list, export, import (a console's save too)")
    svs = sv.add_subparsers(dest='saves_cmd', required=True)
    sa = svs.add_parser('apps', help='the ported games installed on the device')
    sl = svs.add_parser('list', help="the save folders in the app's files folder (saves/), newest first")
    se = svs.add_parser('export', help="the game's save to a folder here: a fresh export (the app is stopped, started to export, and ends), or --name one already there")
    se.add_argument('dest', nargs='?', default='.', help='the folder to put it in (default: here)'); se.add_argument('--name', default='', help='a save folder on the device instead of a fresh export')
    si = svs.add_parser('import', help="a save folder or .zip as the game's save (a console's, as its save tools copy it, or an export); the save it replaces is exported first on the device")
    si.add_argument('src', help='the save folder (its files at the top, as the game keeps them) or a .zip of it; <folder>.device beside it is the device save')
    si.add_argument('--name', default='', help="its folder name on the device (default: the folder's or the .zip's)")
    for x in (sa, sl, se, si):
        x.add_argument('--device', default='', help='adb serial (default: the configured device, else the only one)'); x.add_argument('--json', action='store_true')
        if x is not sa: x.add_argument('--package', default='', help='the app (default: the only ported game installed)')
    dr = sub.add_parser('driver', help='another Vulkan driver for a port on the device, without the game files: its APK is rebuilt with the library and signed again (the saves stay)')
    drg = dr.add_mutually_exclusive_group(required=True)
    drg.add_argument('library', nargs='?', help='the driver library (.so, such as Mesa\'s Turnip); the app must have been ported with --vulkan-driver once')
    drg.add_argument('--system', action='store_true', help='no driver library: the device\'s own driver')
    dr.add_argument('--package', default='', help='the app (default: the only ported game installed)')
    dr.add_argument('--device', default='', help='adb serial (default: the configured device, else the only one)'); dr.add_argument('--json', action='store_true')
    hs = sub.add_parser('host', help="a port on the device brought to this version's host, without the game files: its libdmhost.so is built again from the profile (the saves and the game's data stay)")
    hs.add_argument('--package', default='', help='the app (default: the only ported game installed)')
    hs.add_argument('--device', default='', help='adb serial (default: the configured device, else the only one)')
    hs.add_argument('--debug', action='store_true', help='a development host in a release app too, for looking into a drawing error: it takes DM_CTL (env.txt); without this option the next update brings the app\'s own kind back')
    hs.add_argument('--jobs', type=int, default=os.cpu_count() or 8); hs.add_argument('--json', action='store_true')
    lb = sub.add_parser('library', help='the games in your game folders (porter config games), with their updates and DLC, and whether each can be built')
    tg = sub.add_parser('targets', help='the devices the library builds for'); tg.add_argument('--connected', action='store_true', help='the connected device instead')
    fw = sub.add_parser('firmware', help='how many system content files (.nca) a firmware folder or .zip holds'); fw.add_argument('path', nargs='?', help='default: the configured one'); fw.add_argument('--json', action='store_true', help='one JSON object')
    td = sub.add_parser('tidy', help='delete the temporary files that a stopped build of a game on a network drive left on this computer'); td.add_argument('--json', action='store_true', help='one JSON object')
    pl = sub.add_parser('plan', help="what a library build of a game would use: the driver and why, the device's settings, the mods in the game's folder")
    bd = sub.add_parser('build', help="build a game of the library for a device: porter port with the plan's driver and settings, updates and DLC from any subfolder; a game without a profile is tried")
    vd = sub.add_parser('verdict', help='say how the last build of a game runs; a game without a profile keeps the one it was built with'); rp = sub.add_parser('report', help="a .zip of a game's build logs and profile, without keys or game files")
    nf = sub.add_parser('info', help="a library game's description, makers and pictures from IGDB (porter config igdb_id, igdb_secret) and ScreenScraper (ss_dev, ss_dev_password); only its name is sent")
    for x in (pl, bd, vd, rp, nf): x.add_argument('title_id', help="the game's title ID (porter library)")
    for x in (lb, pl, bd, vd, rp, nf):
        x.add_argument('--games', action='append', default=[], metavar='FOLDER', help='look here instead of the configured game folders, once per folder'); x.add_argument('-k', '--keys', help='prod.keys (default: the configured one)')
    for x in (tg, pl, bd, rp): x.add_argument('--device', default='', help='adb serial (default: the configured device, else the only one)')
    for x in (lb, tg, pl, vd, rp, nf): x.add_argument('--json', action='store_true')
    for x in (pl, bd): x.add_argument('--for', dest='target', default='', metavar='DEVICE', help='an id of porter targets, connected, or a GPU such as "Adreno 730" (default: porter config target)')
    vd.add_argument('verdict', choices=('works', 'issues', 'fails'))
    rp.add_argument('--out', default='.', help='the folder to put it in (default: here)')
    bd.add_argument('--driver', default='', help="a driver instead of the plan's: system, or a build's id"); bd.add_argument('--mod', dest='mods', action='append', default=[], metavar='PATH', help='a mod to build in, once per mod (porter plan lists them)')
    bd.add_argument('-l', '--language', default='', help='game language (default: the configured one, else English)'); bd.add_argument('--mode', default='', choices=('', 'docked', 'handheld'), help="the operation mode at the first launch instead of the plan's")
    bd.add_argument('--install', action='store_true', help='install on the connected device afterwards'); bd.add_argument('--launch', action='store_true', help='with --install: start the game there'); bd.add_argument('--replace-signer', action='store_true', help='uninstall an app of the same package signed with another key first (deletes its saves)')
    bd.add_argument('--jobs', type=int, default=os.cpu_count() or 8); bd.add_argument('--progress', default='auto', choices=('auto', 'bar', 'lines', 'json', 'off'))
    return ap


def _romfs_at(p, when=''):   # install's --romfs-at / --romfs-push (porter/install.py)
    p.add_argument('--romfs-at', default=None, metavar='FOLDER',
                   help=when + 'read the game\'s RomFS from this folder on the device (e.g. /sdcard/Games/<game>/romfs, a dump another app also reads, or a folder on the SD card) '
                        'instead of a copy in the app\'s files folder: the folder must hold exactly the pack\'s RomFS (names and sizes, and the content of a sample), the app is given All files access, '
                        'and a copy an earlier install left in the files folder is deleted. Later installs keep the folder; "app" moves the RomFS back into the files folder; "sd" pushes it into <the SD card>/Android/data/<package>/files/RomFS, the app\'s own folder there (Android removes it when the app is uninstalled; the APK stays in internal storage; later installs push what changed into it and remove files that are not the pack\'s; a USB drive only when no SD card is mounted); "no-sd" moves data an earlier "sd" install put on the card back into the app files folder, else changes nothing')
    p.add_argument('--romfs-push', action='store_true', help='with --romfs-at: push the pack\'s RomFS into that folder first (an empty folder, or one of this game; nothing there is deleted)')


def _print_json(obj): print(json.dumps(obj, ensure_ascii=False, indent=2))


def cmd_doctor(a):
    from porter import toolchain
    rows = toolchain.checks(keys=a.keys)
    if a.json: _print_json([r.as_dict() for r in rows])
    else:
        for r in rows: print(f'{"ok " if r.ok else ("!! " if r.required else "-- ")} {r.name:15} {r.detail}' + (f'\n{"":19}→ {r.fix}' if r.fix and not r.ok else ''))
    return 0 if all(r.ok or not r.required for r in rows) else 1


def cmd_profiles(a):
    from porter import profiles
    rows = profiles.all_entries(android_only=not a.all)
    if a.json: _print_json([r.as_dict() for r in rows]); return 0
    for r in rows: print(f'{r.id}  {r.status:12} {r.name}' + (f'  ({r.tested})' if r.tested else ''))
    return 0


def cmd_inspect(a):
    import contextlib
    from porter import pipeline
    from porter.upstream import BuildError
    try:
        with contextlib.redirect_stdout(sys.stderr if a.json else sys.stdout):
            info = pipeline.inspect(a.folder, a.keys)   # keep JSON stdout one document for the GUI
    except BuildError as e:
        if a.json: _print_json({'error': str(e)})
        else: print(e, file=sys.stderr)
        return 2
    if a.json: _print_json(info); return 0 if info['supported'] else 2
    print(f'{info["title_id"]}  {info.get("name", "")}\n  base: {info["base"]}')
    for u in info['updates']: print(f'  update {u["version"]}: {u["file"]}')
    for d in info['dlc']: print(f'  DLC {d["title_id"]}: {d["file"]}')
    if info.get('pack'): print(f'  packs {info["pack"]} (versions in the folder: {", ".join(info["versions"])})')
    if info['android']: print(f'  Android: {info["android"]["status"]}' + (f', tested on {info["android"]["tested"]}' if info['android']['tested'] else ''))
    if info['reason']: print(f'  {info["reason"]}')
    if info.get('experimental'): print('  porter port --experimental tries it')
    return 0 if info['supported'] else 2


def _with_progress(mode, fn):
    from porter.upstream import BuildError, PROG, nsp
    PROG.mode = nsp.progress_mode(mode)
    environ = dict(os.environ)
    try:
        fn(); return 0
    except BuildError as e:
        PROG.close(ok=False); PROG.say(f'[RED] {e}'); return 1
    except KeyboardInterrupt:
        PROG.close(ok=False); PROG.say('[RED] interrupted'); return 130
    except Exception as e:
        PROG.close(ok=False)
        if PROG.mode == 'json': PROG.say(f'[RED] {type(e).__name__}: {e}')
        raise
    finally:
        PROG.close(ok=False)
        for k in os.environ.keys() - environ.keys(): del os.environ[k]
        os.environ.update(environ)


def cmd_port(a):
    from porter import pipeline
    offset = a.vercode_offset
    if offset is None:
        env = os.environ.get('NX2A_VERCODE_OFFSET', '').strip() or '0'
        try: offset = int(env)
        except ValueError: print(f'NX2A_VERCODE_OFFSET is not a number: {env}', file=sys.stderr); return 2
    if (a.romfs_at is not None or a.romfs_push) and not a.install: print('--romfs-at and --romfs-push are install options: add --install, or run porter install after the port', file=sys.stderr); return 2
    from porter import install
    from porter.upstream import BuildError
    try: install.romfs_target(a.romfs_at)   # a folder the app cannot read fails now, not after the shaders
    except BuildError as e: print(e, file=sys.stderr); return 2
    opts = pipeline.Options.from_args(a, vercode_offset=offset)   # every other field from the argument of its name
    return _with_progress(a.progress, lambda: pipeline.emit_result(pipeline.Port(opts).run()))


def cmd_install(a):
    from porter import config, datapack, install, toolchain
    from porter.upstream import BuildError, PROG
    def go():
        data = Path(a.data).resolve()
        apk = Path(a.apk) if a.apk else data.with_name(data.name.removesuffix('-data') + '.apk')
        PROG.plan(1)
        cfg = config.load()
        install.install(apk, data, toolchain.find_adb(cfg), a.device or cfg.get('device'), replace_signer=a.replace_signer, romfs_at=a.romfs_at, romfs_push=a.romfs_push)
    return _with_progress(a.progress, go)


def cmd_devices(a):
    from porter import config, toolchain
    from porter.adb import Adb, AdbError
    exe = toolchain.find_adb()
    if not exe: print('adb not found', file=sys.stderr); return 1
    try: rows = Adb(exe).devices()
    except AdbError as e: print(e, file=sys.stderr); return 1
    if a.json: _print_json([{'serial': s, 'state': st, 'info': d} for s, st, d in rows]); return 0
    for s, st, d in rows: print(f'{s}\t{st}\t{d}')
    if not rows: print('no device')
    return 0


def cmd_tools(a):
    from porter import fetch
    from porter.upstream import BuildError
    names = [{'ndk': 'Android NDK', 'dotnet': '.NET SDK', 'adb': 'adb'}[n.strip()] for n in a.only.split(',') if n.strip()] or None
    if a.download:
        def go():
            items = fetch.plan(names)
            if not items: fetch.PROG.say('nothing to download: every tool is there'); return
            for it in items: fetch.PROG.say(f'{it.name} {it.version} ({it.size / 2**20:,.0f} MB) from {it.url}, license: {it.license}')
            fetch.download(items)
        return _with_progress(a.progress, go)
    try: items = fetch.plan(names)
    except (BuildError, OSError) as e: print(f'cannot read the download lists: {e}', file=sys.stderr); return 1
    if a.json: _print_json([it.as_dict() for it in items]); return 0
    for it in items: print(f'{it.name:12} {it.version:16} {it.size / 2**20:8,.0f} MB  {it.url}\n{"":12} license: {it.license}')
    print('porter tools --download fetches them' if items else 'nothing to download: every tool is there')
    return 0


def cmd_config(a):
    from porter import config
    if a.key is None:
        for k, v in config.load().items(): print(f'{k:15} {("(set)" if v and k in config.SECRET else v) or "-":40}  {config.KEYS[k]}')
        print(f'({config.path()})'); return 0
    if a.value is None: v = config.load().get(a.key, ''); print('(set)' if v and a.key in config.SECRET else v); return 0
    try: config.set_value(a.key, a.value)
    except KeyError as e: print(e.args[0], file=sys.stderr); return 1
    return 0


def cmd_saves(a):
    import contextlib
    from porter import config, saves, toolchain
    from porter.adb import AdbError
    from porter.upstream import BuildError
    try:
        with contextlib.redirect_stdout(sys.stderr if a.json else sys.stdout):   # with --json, stdout is the one JSON document (the GUI parses it whole)
            cfg = config.load(); adb = saves.connect(toolchain.find_adb(cfg), a.device or cfg.get('device'))
            if a.saves_cmd == 'apps': out = saves.apps(adb)
            else:
                pkg = saves.pick_app(adb, a.package)
                if a.saves_cmd == 'list': out = saves.listing(adb, pkg)
                elif a.saves_cmd == 'export': out = {'package': pkg, 'folder': str(saves.export(adb, pkg, Path(a.dest), a.name))}
                else: out = dict(saves.import_(adb, pkg, Path(a.src), a.name), package=pkg)
    except (BuildError, AdbError) as e:   # AdbError: the device went away on the way (a pulled cable, adb killed)
        if a.json: _print_json({'error': str(e)})
        else: print(e, file=sys.stderr)
        return 1
    if a.json: _print_json(out)
    elif a.saves_cmd == 'apps': print('\n'.join(out) or 'no ported game is installed')
    elif a.saves_cmd == 'list':
        import time
        for r in out: print(f'{time.strftime("%Y-%m-%d %H:%M", time.localtime(r["time"]))}  {r["name"]:32} {r["files"]:5} files {r["bytes"] / 2**20:9.2f} MB' + ('  (+ device save)' if r['device'] else ''))
        if not out: print(f'no save folders on the device ({saves.saves_folder(pkg)})')
    return 0


def cmd_driver(a):   # porter driver and porter host: the installed APK rebuilt without the game files
    import contextlib
    from porter import config, driver, host, paths, saves, toolchain
    from porter.adb import AdbError
    from porter.upstream import BuildError
    try:
        with contextlib.redirect_stdout(sys.stderr if a.json else sys.stdout):   # with --json, stdout is the one JSON document
            cfg = config.load(); adb = saves.connect(toolchain.find_adb(cfg), a.device or cfg.get('device'))
            lock = adb.hold(paths.user_dir())   # they reinstall the APK: not while porter install runs on the device
            try:
                out = driver.swap(adb, saves.pick_app(adb, a.package), None if a.system else a.library) if a.cmd == 'driver' else \
                      host.update(adb, saves.pick_app(adb, a.package), a.jobs, True if a.debug else None)
            finally:
                if lock: lock.close()
    except (BuildError, AdbError) as e:   # AdbError: the device went away on the way (a pulled cable, adb killed)
        if a.json: _print_json({'error': str(e)})
        else: print(e, file=sys.stderr)
        return 1
    if a.json: _print_json(out)
    return 0


def _library(a):   # (the game folders, prod.keys) of a library command
    from porter import config
    c = config.load(); return a.games or config.game_roots(c), a.keys or c.get('keys') or None


def _quiet(a, fn, show):   # a library command's work with its log on stderr when --json is given, then its result; an error as {"error": …}
    import contextlib
    from porter.adb import AdbError
    from porter.upstream import BuildError
    try:
        with contextlib.redirect_stdout(sys.stderr if a.json else sys.stdout): out = fn()
    except (BuildError, AdbError, OSError) as e:
        if a.json: _print_json({'error': str(e)})
        else: print(e, file=sys.stderr)
        return 1
    if a.json: _print_json(out)
    else: show(out)
    return 0


def cmd_library(a):
    from porter import autoport, library
    roots, keys = _library(a)
    def go():
        games, unknown = library.scan_all(roots, keys)
        return dict(roots=[dict(path=str(r), found=Path(r).expanduser().is_dir()) for r in roots], games=[autoport.row(g, keys) for g in games], unknown=[str(p) for p in unknown])
    def show(o):
        for r in o['games']:
            print(f'{r["title_id"]}  {r["status"]:8} {r["name"]}  ({len(r["updates"])} updates, {len(r["dlc"])} DLC)' + (f'\n{"":18}{r["reason"]}' if r['reason'] else ''))
            for n in r['notes']: print(f'{"":18}{n}')
        for r in o['roots']:
            if not r['found']: print(f'not a folder: {r["path"]}')
        for p in o['unknown']: print(f'no title ID to read: {p}')
        if not roots: print('no game folders: porter config games <folder>')
    return _quiet(a, go, show)


def cmd_info(a):
    from porter import autoport, gameinfo, library
    roots, keys = _library(a)
    def go():
        g = library.by_id(roots, a.title_id, keys); r = autoport.row(g, keys); wrong = gameinfo.fetch(g.tid, r['name'], box=not r['cover']); return dict(autoport.row(g, keys), warning=wrong)
    return _quiet(a, go, lambda r: print(f'{r["name"]}: ' + (f'from {", ".join(r["info"]["sources"])}' if r['info'] else 'not known') + (f' ({r["warning"]})' if r['warning'] else '')))


def cmd_tidy(a):
    from porter import library
    return _quiet(a, lambda: dict(freed=library.tidy()), lambda o: print(f'{o["freed"] / 2**30:.1f} GB freed'))


def cmd_firmware(a):
    from porter import config, firmware
    from porter.upstream import BuildError
    def go():
        if not (p := a.path or config.load()['firmware']): raise BuildError('no firmware set: porter config firmware <folder or .zip>')
        return dict(path=str(p), files=firmware.count(Path(p).expanduser()))
    return _quiet(a, go, lambda o: print(f'{o["files"]} .nca files in {o["path"]}'))


def cmd_targets(a):
    from porter import autoport, devices
    return _quiet(a, lambda: [d.as_dict() for d in ([autoport.connected(a.device)] if a.connected else devices.DEVICES)],
                  lambda o: [print(f'{d["id"] or "-":15} {d["name"]:34} {d["gpu"]}') for d in o])


def cmd_plan(a):
    from porter import autoport, config, library
    def show(o):
        print(f'{o["title_id"]} for {o["device"]["name"]} ({o["device"]["gpu"]})\n  driver: {o["driver"]["name"] or "the device\'s own"} ({o["driver"]["why"]})' + (f'\n  tested here with: {o["driver"]["tested"]}' if o['driver']['tested'] else '') + (f'\n  {o["driver"]["note"]}' if o['driver']['note'] else ''))
        for k, v in o['settings'].items(): print(f'  setting {k}={v}')
        for m in o['mods']: print(f'  mod {m["spec"]}' + (f'\n    {m["problem"]}' if m['problem'] else ''))
    return _quiet(a, lambda: autoport.plan(library.by_id(_library(a)[0], a.title_id, _library(a)[1]), autoport.target(a.target or config.load().get('target', ''), a.device), _library(a)[1]), show)


def cmd_build(a):
    from porter import autoport, config, library, pipeline
    def go():
        roots, keys = _library(a)
        pipeline.emit_result(autoport.build(library.by_id(roots, a.title_id, keys), autoport.target(a.target or config.load().get('target', ''), a.device), driver=a.driver, mods=a.mods,
                                            language=a.language, mode=a.mode, install=a.install, serial=a.device, replace_signer=a.replace_signer, jobs=a.jobs, keys=a.keys, launch=a.launch))
    return _with_progress(a.progress, go)


def cmd_verdict(a):
    from porter import autoport, library, mygames
    def go(): g = library.by_id(_library(a)[0], a.title_id, _library(a)[1]); mygames.verdict(g, a.verdict); return autoport.row(g)
    return _quiet(a, go, lambda r: print(f'{r["name"]}: {r["status"]}'))


def cmd_report(a):
    from porter import autoport, library, mygames
    def go():
        roots, keys = _library(a); g = library.by_id(roots, a.title_id, keys)
        return {'file': str(mygames.report(g, a.out, keys=keys, device_log=autoport.device_log(mygames.state(g.tid).get('package', ''), a.device)))}
    return _quiet(a, go, lambda r: print(r['file']))


def main(argv):
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8', errors='replace')   # game names and progress bars on a Windows console
    a = _parser().parse_args(argv)
    return {'doctor': cmd_doctor, 'profiles': cmd_profiles, 'inspect': cmd_inspect, 'port': cmd_port, 'install': cmd_install, 'devices': cmd_devices, 'tools': cmd_tools, 'config': cmd_config, 'saves': cmd_saves, 'driver': cmd_driver, 'host': cmd_driver,
            'library': cmd_library, 'targets': cmd_targets, 'firmware': cmd_firmware, 'tidy': cmd_tidy, 'plan': cmd_plan, 'build': cmd_build, 'verdict': cmd_verdict, 'report': cmd_report, 'info': cmd_info}[a.cmd](a)
