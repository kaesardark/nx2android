# The player's settings, kept in <user dir>/config.json: toolchain paths, prod.keys, the output folder, the device. The GUI's setup screen and `porter config` write them;
# command-line options win over them.
import json

from porter.paths import user_dir

KEYS = {
    'keys': 'path of prod.keys',
    'firmware': "folder, or a .zip, of the console's system content files (.nca; a firmware dump's NAND SYSTEM Contents/registered), for games that read system data",
    'ndk': 'Android NDK folder (r27c)',
    'dotnet': 'dotnet executable (.NET SDK 10)',
    'adb': 'adb executable (platform-tools)',
    'out': 'folder for the APK and data pack (empty = the game folder)',
    'device': 'adb serial of the device to install on (empty = the only one connected)',
    'language': 'game language code (empty = English)',
    'turnip': "Mesa's Turnip Vulkan driver (libvulkan_freedreno.so) for profiles with vulkan_driver turnip (empty = tools/turnip)",
    'games': 'folders with your games, for the library (porter library); several are separated by |',
    'target': 'the device library builds are for (porter targets): its id, "connected", or a GPU such as "Adreno 730"',
    'igdb_id': "IGDB (Twitch) client id, for the library's descriptions and pictures (porter info)",
    'igdb_secret': 'IGDB (Twitch) client secret',
    'ss_dev': 'ScreenScraper developer id, for the same',
    'ss_dev_password': 'ScreenScraper developer password',
    'ss_user': 'ScreenScraper member login (optional: a higher allowance)',
    'ss_password': 'ScreenScraper member password',
}
SECRET = ('igdb_secret', 'ss_dev_password', 'ss_password')   # never listed


def path():
    return user_dir() / 'config.json'


def load():
    try: c = json.loads(path().read_text(encoding='utf-8'))
    except (OSError, ValueError): c = {}
    return {k: c.get(k, '') for k in KEYS}


def save(c):
    p = path(); tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps({k: c.get(k, '') for k in KEYS}, indent=2), encoding='utf-8'); tmp.chmod(0o600); tmp.replace(p)


def set_value(key, value):
    if key not in KEYS: raise KeyError(f'unknown setting {key!r}: one of {", ".join(KEYS)}')
    c = load(); c[key] = value; save(c)


def game_roots(c=None): return [r.strip() for r in (c or load()).get('games', '').split('|') if r.strip()]
