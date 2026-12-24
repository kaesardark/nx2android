# The Vulkan driver of a library build (porter plan / build, the Library tab): which one, why, and the file. The order: what this game was tested with on this GPU (its page's
# Tested devices table), the profile's vulkan_driver row, the GPU's default, the device's own driver. Builds are downloaded once into the player's tools folder, from the makers'
# GitHub releases, pinned by URL and SHA-256; the tool ships none.
import hashlib, io, json, re, shutil, urllib.request, zipfile
from dataclasses import dataclass

from porter.paths import player_tools
from porter.upstream import BuildError, say

SYSTEM = 'system'


@dataclass(frozen=True)
class Build:
    id: str
    name: str
    url: str
    sha256: str


BUILDS = {b.id: b for b in (
    Build('kimchi-26.0.0-r8', 'Turnip 26.0.0 R8 (K11MCH1)', 'https://github.com/K11MCH1/AdrenoToolsDrivers/releases/download/v26.0.0-rc08/Turnip_v26.0.0_R8.zip',
          'e634db0f929e2205e95511c769071817d0390180ec72c8e690bc76375e813715'),
    Build('stable-turnip-v2', 'Turnip 26.2.3 (whitebelyash, Stable V2)', 'https://github.com/whitebelyash/AdrenoToolsDrivers/releases/download/stu_v2/stable-turnip-V2.zip',
          '426846964f9b9c3f182b9298a805e85c1f062a590f622cf4ddc9b0b5934a581e'))}

# The GPU's default for a game nobody tested on it, from the game pages' tables on 2026-12-24 (rows with Turnip / with the device's driver): Adreno 740 45 / 7, 750 6 / 0, 830 11 / 77,
# 840 4 / 2. The 840's Turnip rows are patched builds that no release has, so it starts with the device's driver
DEFAULT = {'Adreno 740': 'kimchi-26.0.0-r8', 'Adreno 750': 'stable-turnip-v2'}
# The Turnip for a GPU when a game asks for one: the 740 was tested with K11MCH1's R8, the 750 with Mesa 26.2.3; R8 has no Adreno 8xx
TURNIP = {'Adreno 740': 'kimchi-26.0.0-r8'}
TURNIP_OTHER = 'stable-turnip-v2'


@dataclass(frozen=True)
class Choice:
    build: str       # a BUILDS id, or SYSTEM
    why: str         # game | profile | gpu | system
    note: str = ''   # what the player should know about it

    def as_dict(self): return dict(build=self.build, name=BUILDS[self.build].name if self.build in BUILDS else '', why=self.why, note=self.note)


def turnip_for(gpu): return TURNIP.get(gpu, TURNIP_OTHER)


def evidence(page, gpu):
    """The driver a game's page (README.md) says it ran with on this GPU: a BUILDS id, SYSTEM, or None. The table's last such row counts: pages add new checks below old ones"""
    m = re.search(r'^## Tested devices\n(.*?)(?=^## |\Z)', page or '', re.M | re.S)
    got = None
    for line in m[1].splitlines() if m else ():
        c = [x.strip() for x in line.strip().strip('|').split('|')]
        if len(c) < 6 or c[1].replace('(TM) ', '') != gpu: continue
        d = c[2].lower()
        if re.search(r'kimchi|v26\.0\.0[ _-]?r8', d): got = 'kimchi-26.0.0-r8'
        elif re.search(r'turnip|mesa|purple|freedreno', d): got = turnip_for(gpu)
        elif re.match(r'(the )?(device\'s |system|qualcomm)', d): got = SYSTEM
    return got


def choose(gpu, profile_driver='', page=''):
    adreno, note = gpu.startswith('Adreno'), ''
    if hit := evidence(page, gpu): return Choice(hit, 'game')
    if profile_driver == 'turnip':
        if adreno: return Choice(turnip_for(gpu), 'profile')
        note = f'The game was tested with Turnip, which runs on Adreno only: on {gpu or "this GPU"} it may draw wrongly or stop.'
    elif profile_driver == SYSTEM: return Choice(SYSTEM, 'profile')
    if gpu in DEFAULT: return Choice(DEFAULT[gpu], 'gpu')
    return Choice(SYSTEM, 'system', note)


def folder(): return player_tools() / 'drivers'


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'nx2android'}), timeout=60) as r: return r.read()


def ensure(build_id):
    """The driver library of a build, downloaded when it is not there yet → its path"""
    b = BUILDS[build_id]; d = folder() / b.id
    if have := sorted(d.glob('*.so')): return have[0]
    say(f'driver: downloading {b.name} from {b.url}')
    try: data = _get(b.url)
    except OSError as e: raise BuildError(f'the driver {b.name} could not be downloaded ({e}): check the internet connection, or choose the device\'s own driver') from e
    if (got := hashlib.sha256(data).hexdigest()) != b.sha256: raise BuildError(f'{b.url}: SHA-256 {got} is not the pinned {b.sha256}: the file was not used')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        libs = [n for n in z.namelist() if n.endswith('.so')]
        try: want = json.loads(z.read(next(n for n in z.namelist() if n.rsplit('/', 1)[-1] == 'meta.json')))['libraryName']
        except (StopIteration, KeyError, ValueError): want = ''
        pick = next((n for n in libs if n.rsplit('/', 1)[-1] == want), libs[0] if len(libs) == 1 else None)
        if not pick: raise BuildError(f'{b.url}: no driver library in it')
        tmp = d.with_name(d.name + '.partial'); shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
        (tmp / pick.rsplit('/', 1)[-1]).write_bytes(z.read(pick))
    shutil.rmtree(d, ignore_errors=True); tmp.rename(d)
    return next(d.glob('*.so'))
