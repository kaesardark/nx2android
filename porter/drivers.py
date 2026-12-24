# The Vulkan driver of a library build (porter plan / build, the Library tab): which one, why, and the file. The owner's rule comes first: the newest MrPurple Turnip for Snapdragon 8
# Gen 2 and Gen 3, the newest StevenMXZ one for the 8 Elite chips. A driver the game's page names for the same GPU is told beside it, and any other can be chosen. The newest release is
# looked up at each build (GitHub's release list, whose SHA-256 the download must match); without an answer the last one used serves, else the one pinned here. The tool ships none.
import hashlib, io, json, re, shutil, urllib.request, zipfile
from dataclasses import dataclass

from porter.paths import player_tools
from porter.upstream import BuildError, say

SYSTEM = 'system'


@dataclass(frozen=True)
class Build:
    id: str
    name: str
    url: str          # the release pinned here, with its SHA-256
    sha256: str
    repo: str = ''    # where newer ones come from ('' for a build that stays as it is)
    asset: str = ''   # a regular expression of the file's whole name in a release: the makers' releases also hold other GPUs' builds and Qualcomm's drivers

    @property
    def file(self): return self.url.rsplit('/', 1)[-1]


_STEVEN = 'https://github.com/StevenMXZ/Adreno-Tools-Drivers/releases/download/v27-r4/'
BUILDS = {b.id: b for b in (
    Build('mrpurple', 'Turnip MrPurple', 'https://github.com/MrPurple666/purple-turnip/releases/download/vturnip_mrpurple_T31v2-toasted.adpkg/turnip_mrpurple_T31v2-toasted.adpkg.zip',
          'f49f0b19e69220e7bd799094cc44c60cdea7451330c9c0ed43fb802095bfd610', 'MrPurple666/purple-turnip', r'turnip_mrpurple_T\w+-toasted\.adpkg\.zip'),
    Build('stevenmxz', 'Turnip Gen8 StevenMXZ', _STEVEN + 'Turnip_Gen8_V41.zip', '7de273e2f306beaa3134d64e922f15ddd0a4a841a062e81b1d8a4877b4ae6906',
          'StevenMXZ/Adreno-Tools-Drivers', r'Turnip_Gen8_V\d+\.zip'),
    Build('stevenmxz-patched', 'Turnip Gen8 StevenMXZ patched', _STEVEN + 'Turnip_Gen8_V41_patched.zip', 'aa9a0bef9138a30a81b0036ee661e8878e463e14cf5aa8db72bc066ea35e55e2',
          'StevenMXZ/Adreno-Tools-Drivers', r'(?i:Turnip_Gen8_V\d+_patched\.zip)'),
    Build('kimchi-26.0.0-r8', 'Turnip 26.0.0 R8 K11MCH1', 'https://github.com/K11MCH1/AdrenoToolsDrivers/releases/download/v26.0.0-rc08/Turnip_v26.0.0_R8.zip',
          'e634db0f929e2205e95511c769071817d0390180ec72c8e690bc76375e813715'))}

GEN8 = ('Adreno 830', 'Adreno 840')   # Snapdragon 8 Elite and 8 Elite Gen 5
MAKER = {'Adreno 740': 'mrpurple', 'Adreno 750': 'mrpurple', **{g: 'stevenmxz' for g in GEN8}}   # the owner's choice, 2026-12-24
OTHER = 'mrpurple'                    # another Adreno, when the game's profile asks for Turnip: a build for the 6xx, 7xx and 8xx


@dataclass(frozen=True)
class Choice:
    build: str         # a BUILDS id, or SYSTEM
    why: str           # maker (the owner's rule for the GPU) | profile | system | player
    tested: str = ''   # the driver this game was tested with on this GPU, as its page writes it
    note: str = ''     # what the player should know about it

    def as_dict(self): return dict(build=self.build, name=title(self.build), why=self.why, tested=self.tested, note=self.note)


def fits(gpu):   # the builds that can run on a GPU
    return [b for b in BUILDS.values() if gpu.startswith('Adreno') and (gpu in GEN8 or not b.id.startswith('stevenmxz')) and (gpu not in GEN8 or b.id != 'kimchi-26.0.0-r8')]


def evidence(page, gpu):
    """The driver a game's page (README.md, Tested devices) says it ran with on this GPU, '' when it names none. The table's last such row counts: pages add new checks below old ones"""
    m = re.search(r'^## Tested devices\n(.*?)(?=^## |\Z)', page or '', re.M | re.S)
    got = ''
    for line in m[1].splitlines() if m else ():
        c = [x.strip() for x in line.strip().strip('|').split('|')]
        if len(c) >= 6 and c[1].replace('(TM) ', '') == gpu and c[2] and 'not recorded' not in c[2].lower(): got = re.sub(r'\[([^\]]*)\]\([^)]*\)|[`*]', lambda x: x[1] or '', c[2])
    return got


def choose(gpu, profile_driver='', page=''):
    tested = evidence(page, gpu)
    if gpu in MAKER: return Choice(MAKER[gpu], 'maker', tested)
    if profile_driver == 'turnip':
        if gpu.startswith('Adreno'): return Choice(OTHER, 'profile', tested)
        return Choice(SYSTEM, 'system', tested, f'The game was tested with Turnip, which runs on Adreno only: on {gpu or "this GPU"} it may draw wrongly or stop.')
    return Choice(SYSTEM, 'profile' if profile_driver == SYSTEM else 'system', tested)


def folder(): return player_tools() / 'drivers'


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'nx2android'}), timeout=60) as r: return r.read()


def _known(b):   # the build as last downloaded, else as pinned here
    try: j = json.loads((folder() / f'{b.id}.json').read_text(encoding='utf-8')); return Build(b.id, b.name, str(j['url']), str(j['sha256']), b.repo, b.asset)
    except (OSError, ValueError, KeyError, TypeError): return b


def title(build_id):   # 'Turnip MrPurple T31v2': the version is in the file's name
    if build_id not in BUILDS: return ''
    b = _known(BUILDS[build_id]); v = re.search(r'_([TV]\d+\w*?)(?=[-_.])', b.file)
    return f'{b.name} {v[1]}' if b.repo and v else b.name


def newest(b):
    """The build in its maker's newest release that has one (not a pre-release), None when it cannot be told: no answer, no such file, or a file without a SHA-256"""
    if not b.repo: return None
    try:
        for r in sorted((r for r in json.loads(_get(f'https://api.github.com/repos/{b.repo}/releases?per_page=30')) if not r.get('draft') and not r.get('prerelease')),
                        key=lambda r: r.get('published_at') or '', reverse=True):
            for a in sorted(r.get('assets', ()), key=lambda a: a.get('created_at') or '', reverse=True):
                if not re.fullmatch(b.asset, a['name']): continue
                m = re.fullmatch(r'sha256:([0-9a-f]{64})', a.get('digest') or '')
                ours = a['browser_download_url'].startswith(f'https://github.com/{b.repo}/releases/download/')
                return Build(b.id, b.name, a['browser_download_url'], m[1], b.repo, b.asset) if m and ours else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e: say(f'driver: the newest {b.name} could not be looked up ({e})')
    return None


def _fetch(b):   # the driver library of this very build, downloaded when it is not there yet
    d = folder() / f'{b.id}-{b.sha256[:12]}'
    if have := sorted(d.glob('*.so')): return have[0]
    say(f'driver: downloading {b.name} from {b.url}')
    try: data = _get(b.url)
    except OSError as e: raise BuildError(f'the driver {b.name} could not be downloaded ({e}): check the internet connection, or choose the device\'s own driver') from e
    if (got := hashlib.sha256(data).hexdigest()) != b.sha256: raise BuildError(f'{b.url}: SHA-256 {got} is not the expected {b.sha256}: the file was not used')
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            libs = [n for n in z.namelist() if n.endswith('.so')]
            try: want = json.loads(z.read(next(n for n in z.namelist() if n.rsplit('/', 1)[-1] == 'meta.json')))['libraryName']
            except (StopIteration, KeyError, ValueError): want = ''
            pick = next((n for n in libs if n.rsplit('/', 1)[-1] == want), libs[0] if len(libs) == 1 else None)
            if not pick: raise BuildError(f'{b.url}: no driver library in it')
            lib = z.read(pick)
    except zipfile.BadZipFile as e: raise BuildError(f'{b.url}: not a .zip ({e})') from e
    tmp = d.with_name(d.name + '.partial'); shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True); (tmp / pick.rsplit('/', 1)[-1]).write_bytes(lib)
    shutil.rmtree(d, ignore_errors=True); tmp.rename(d)
    return next(d.glob('*.so'))


def ensure(build_id):
    """The driver library of a build in its newest release → its path"""
    b = BUILDS[build_id]; new, known = newest(b), _known(b)
    if new and new.sha256 != known.sha256:
        try: _fetch(new)
        except BuildError as e: say(f'driver: {e}')   # the one in use still serves
        else: known = new
    lib = _fetch(known)
    if b.repo:
        for old in folder().glob(f'{b.id}-*'):   # the builds it replaces
            if old.is_dir() and re.fullmatch(re.escape(b.id) + r'-[0-9a-f]{12}', old.name) and old != lib.parent: shutil.rmtree(old, ignore_errors=True)
        (folder() / f'{b.id}.json').write_text(json.dumps(dict(url=known.url, sha256=known.sha256)), encoding='utf-8')
    return lib
