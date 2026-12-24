# The devices the library offers (porter targets, the Library tab): what each one's GPU is, how adb names it, and a starting guess for settings a game's profile leaves open.
# A connected device is known by its GPU first: one model name can carry either of two GPUs (a Galaxy S26 is Exynos or Snapdragon by region), and the driver follows the GPU.
import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Device:
    id: str
    name: str
    gpu: str                                     # as the game pages' Tested devices tables write it
    models: str = ''                             # a regular expression of ro.product.model (whole, case ignored)
    preset: dict = field(default_factory=dict)   # settings.txt values for what the profile does not set: a guess, not a tested value

    @property
    def supported(self): return self.gpu.startswith(('Adreno', 'Xclipse'))   # they read BC-compressed textures (Adb.bc_textures)

    def as_dict(self): return dict(id=self.id, name=self.name, gpu=self.gpu, preset=self.preset, supported=self.supported)


# A game starts docked (1080p) unless its profile says otherwise (hle_oe.c op_mode). The Nova's screen is 1280x960: handheld mode's 1280x720 fills its width pixel for pixel
HANDHELD = {'docked': '0'}
DEVICES = [
    Device('odin2portal', 'AYN Odin 2 Portal', 'Adreno 740', r'(AYN )?Odin ?2 ?Portal'),
    Device('rp6', 'Retroid Pocket 6', 'Adreno 740', r'(Retroid )?Pocket ?6'),
    Device('rpnova', 'Retroid Pocket Nova', 'Adreno 740', r'(Retroid )?Pocket ?Nova', HANDHELD),
    Device('y700g3', 'Lenovo Legion Y700 gen 3', 'Adreno 750', r'TB321FU'),
    Device('y700g5', 'Lenovo Legion Y700 gen 5', 'Adreno 840', r'TB323FU'),
    Device('oneplus15', 'OnePlus 15', 'Adreno 840', r'OnePlus ?15'),
    Device('oneplus15t', 'OnePlus 15T', 'Adreno 840', r'OnePlus ?15T|PLZ110'),
    Device('s26-snapdragon', 'Samsung Galaxy S26 (Snapdragon)', 'Adreno 840', r'SM-S942\w*'),
    Device('s26-exynos', 'Samsung Galaxy S26 (Exynos)', 'Xclipse 960', r'SM-S942\w*'),
    Device('zfold8', 'Samsung Galaxy Z Fold8', 'Adreno 840', r'(Samsung )?Galaxy Z Fold ?8'),
]


def by_id(did): return next((d for d in DEVICES if d.id == did), None)


def gpu_name(gles):
    """'Adreno 740' from SurfaceFlinger's "Qualcomm, Adreno (TM) 740, OpenGL ES 3.2 ..." (Adb.gpu); '' when it names no GPU known here"""
    m = re.search(r'(Adreno|Xclipse)\s*(?:\(TM\)\s*)?(\d+)', gles or '', re.I)
    if m: return f'{m[1].capitalize()} {m[2]}'
    m = re.search(r'(?:Mali|Immortalis)-\w+|PowerVR [\w-]+', gles or '', re.I)
    return m[0] if m else ''


def detect(model, gles):
    """The Device of a connected one: the catalogue's with this model name and this GPU, else a Device made of the two names"""
    gpu = gpu_name(gles)
    hit = next((d for d in DEVICES if d.models and re.fullmatch(d.models, model or '', re.I) and (not gpu or d.gpu == gpu)), None)
    return hit or Device('', model or 'Android', gpu)
