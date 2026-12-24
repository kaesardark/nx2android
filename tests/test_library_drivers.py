"""Devices and driver choice of the library (porter/devices.py, porter/drivers.py): no device, no network"""
import hashlib, io, json, os, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from porter import devices, drivers
from porter.upstream import BuildError

PAGE = '''# A game

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Odin 2 (Android 13) | Adreno 740 | Turnip (KIMCHI turnip v26.0.0_R8) | 1.0.1 | `v0.5.0` | plays |
| OnePlus 15 | Adreno 840 | System | 1.0.5 | `v0.5.0` | three hours |
| Y700 | Adreno 750 | not recorded | 1.0 | `v0.4.0` | playable |

## Options
| x | Adreno 750 | Turnip | not in the table |
'''


class Devices(unittest.TestCase):
    def test_every_device_of_the_owner_is_there_once(self):
        ids = [d.id for d in devices.DEVICES]
        self.assertEqual(len(ids), len(set(ids)))
        want = {'odin2portal': 'Adreno 740', 'rp6': 'Adreno 740', 'y700g3': 'Adreno 750', 'y700g5': 'Adreno 840', 'oneplus15': 'Adreno 840',
                'oneplus15t': 'Adreno 840', 's26-snapdragon': 'Adreno 840', 's26-exynos': 'Xclipse 960', 'zfold8': 'Adreno 840'}
        self.assertEqual({d.id: d.gpu for d in devices.DEVICES}, want)

    def test_gpu_name_of_surfaceflinger_text(self):
        self.assertEqual(devices.gpu_name('Qualcomm, Adreno (TM) 740, OpenGL ES 3.2 V@0676'), 'Adreno 740')
        self.assertEqual(devices.gpu_name('Samsung Electronics Co., Ltd., ANGLE (Samsung Xclipse 960) on Vulkan 1.3'), 'Xclipse 960')
        self.assertEqual(devices.gpu_name('ARM, Mali-G720, OpenGL ES 3.2'), 'Mali-G720')
        self.assertEqual(devices.gpu_name(''), '')

    def test_the_connected_gpu_wins_over_the_model(self):
        d = devices.detect('SM-S942B', 'Samsung, Xclipse 960, OpenGL ES 3.2'); self.assertEqual((d.id, d.gpu), ('s26-exynos', 'Xclipse 960'))
        d = devices.detect('SM-S942U1', 'Qualcomm, Adreno (TM) 840, x'); self.assertEqual(d.id, 's26-snapdragon')
        d = devices.detect('SM-S942B', 'Qualcomm, Adreno (TM) 840, x'); self.assertEqual((d.id, d.gpu), ('s26-snapdragon', 'Adreno 840'))

    def test_a_device_outside_the_catalogue_keeps_its_model_and_gpu(self):
        d = devices.detect('Pixel 99', 'ARM, Mali-G720, x')
        self.assertEqual((d.name, d.gpu, d.preset), ('Pixel 99', 'Mali-G720', {}))
        self.assertFalse(d.supported)

    def test_oneplus_15t_is_not_taken_for_the_15(self):
        self.assertEqual(devices.detect('PLZ110', 'Qualcomm, Adreno (TM) 840, x').id, 'oneplus15t')
        self.assertEqual(devices.detect('OnePlus 15T', 'Qualcomm, Adreno (TM) 840, x').id, 'oneplus15t')
        self.assertEqual(devices.detect('OnePlus 15', 'Qualcomm, Adreno (TM) 840, x').id, 'oneplus15')


class Choice(unittest.TestCase):
    def test_the_owners_rule_for_each_gpu_comes_first(self):
        want = {'Adreno 740': 'mrpurple', 'Adreno 750': 'mrpurple', 'Adreno 830': 'stevenmxz', 'Adreno 840': 'stevenmxz', 'Xclipse 960': 'system', 'Adreno 999': 'system'}
        for prof in ('', 'system'): self.assertEqual({g: drivers.choose(g, prof, PAGE).build for g in want}, want)

    def test_the_driver_a_game_was_tested_with_is_told_beside_it(self):
        self.assertEqual({g: drivers.choose(g, '', PAGE).tested for g in ('Adreno 740', 'Adreno 750', 'Adreno 840', 'Adreno 830')},
                         {'Adreno 740': 'Turnip (KIMCHI turnip v26.0.0_R8)', 'Adreno 750': '', 'Adreno 840': 'System', 'Adreno 830': ''})   # "not recorded", and a row outside the table

    def test_another_gpu_follows_the_profile(self):
        self.assertEqual(drivers.choose('Adreno 730', 'turnip').build, 'mrpurple'); c = drivers.choose('Xclipse 960', 'turnip'); self.assertEqual(c.build, 'system'); self.assertIn('Turnip', c.note)

    def test_only_builds_for_the_gpu_are_offered(self):
        got = {g: [b.id for b in drivers.fits(g)] for g in ('Adreno 740', 'Adreno 840', 'Xclipse 960')}
        self.assertEqual(got, {'Adreno 740': ['mrpurple', 'kimchi-26.0.0-r8'], 'Adreno 840': ['mrpurple', 'stevenmxz', 'stevenmxz-patched'], 'Xclipse 960': []})

    def test_the_version_is_in_the_title(self):
        with tempfile.TemporaryDirectory() as t, patch.dict(os.environ, NX2A_HOME=t):
            self.assertEqual([drivers.title(b) for b in ('mrpurple', 'stevenmxz', 'stevenmxz-patched', 'system')], ['Turnip MrPurple T31v2', 'Turnip Gen8 StevenMXZ V41', 'Turnip Gen8 StevenMXZ patched V41', ''])

    def test_the_file_patterns_fit_the_pinned_files_and_no_others(self):
        for b in drivers.BUILDS.values():
            self.assertRegex(b.sha256, r'^[0-9a-f]{64}$')
            if b.repo: self.assertRegex(b.file, f'^{b.asset}$'); self.assertTrue(b.url.startswith(f'https://github.com/{b.repo}/releases/download/'))
        for n in ('Turnip_Gen8_V41_patched.zip', 'Turnip_v27.0.0-R4-patch.zip', 'Turnip_v27.0.0-R4.zip', 'v891.17.zip'): self.assertNotRegex(n, f"^{drivers.BUILDS['stevenmxz'].asset}$")


def archive(lib=b'\x7fELFdriver'):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z: z.writestr('meta.json', '{"libraryName": "vulkan.x.so"}'); z.writestr('vulkan.x.so', lib); z.writestr('other.so', b'no')
    return b.getvalue()


class Download(unittest.TestCase):
    """A maker whose releases are self.releases and whose files are self.files; a URL that is in neither has no answer"""
    BASE = 'https://github.com/m/r/releases/download/'

    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='nx2a_drv_'); self.addCleanup(t.cleanup); self.files, self.releases, self.asked = {}, None, []
        old = self.put('v1/x_1.zip', archive(b'one')); b = drivers.Build('x', 'X', self.BASE + 'v1/x_1.zip', old, 'm/r', r'x_\d+\.zip')
        for p in (patch.dict(os.environ, NX2A_HOME=t.name), patch.dict(drivers.BUILDS, x=b), patch.object(drivers, '_get', self.get)): p.start(); self.addCleanup(p.stop)

    def put(self, rel, data): self.files[self.BASE + rel] = data; return hashlib.sha256(data).hexdigest()

    def get(self, url):
        self.asked.append(url)
        if url.startswith('https://api.github.com/repos/m/r/releases') and self.releases is not None: return json.dumps(self.releases).encode()
        if url in self.files: return self.files[url]
        raise OSError('no route')

    def release(self, day, *assets, **kw):
        return dict(published_at=f'2026-12-{day:02d}', assets=[dict(name=r.rsplit('/', 1)[-1], browser_download_url=r if r.startswith('http') else self.BASE + r, digest=d and f'sha256:{d}') for r, d in assets], **kw)

    def test_the_newest_release_with_a_fitting_file_is_used_and_replaces_the_old(self):
        self.assertEqual(drivers.ensure('x').read_bytes(), b'one'); s2, s3 = self.put('v2/x_2.zip', archive(b'two')), self.put('v3/x_3.zip', archive(b'three'))
        self.releases = [self.release(1, ('v1/x_1.zip', '')), self.release(9, ('v9/qualcomm.zip', s3)), self.release(5, ('v2/x_2.zip', s2)), self.release(8, ('v3/x_3.zip', s3), prerelease=True)]
        self.assertEqual(drivers.ensure('x').read_bytes(), b'two'); self.assertEqual(len(list(drivers.folder().rglob('*.so'))), 1); self.assertIn('x_2', (drivers.folder() / 'x.json').read_text())
        self.releases = None; self.files.clear(); self.assertEqual(drivers.ensure('x').read_bytes(), b'two')   # offline: the last one used

    def test_a_downloaded_build_is_not_downloaded_again(self):
        p = drivers.ensure('x'); n = [u for u in self.asked if u.endswith('.zip')]; self.assertEqual((drivers.ensure('x'), [u for u in self.asked if u.endswith('.zip')]), (p, n)); self.assertEqual(p.name, 'vulkan.x.so')

    def test_a_release_that_cannot_be_checked_is_not_used(self):
        s = self.put('v2/x_2.zip', archive(b'two')); self.files['https://evil.invalid/x_2.zip'] = archive(b'two')
        for a in (('v2/x_2.zip', None), ('v2/x_2.zip', '0' * 64), ('https://evil.invalid/x_2.zip', s)):
            self.releases = [self.release(5, a)]; self.assertEqual(drivers.ensure('x').read_bytes(), b'one', a)

    def test_the_pinned_file_with_another_checksum_is_refused(self):
        self.files[self.BASE + 'v1/x_1.zip'] = archive(b'other')
        with self.assertRaisesRegex(BuildError, 'SHA-256'): drivers.ensure('x')
        self.assertFalse(list(drivers.folder().rglob('*.so')))

    def test_no_network_says_what_to_do(self):
        self.files.clear()
        with self.assertRaisesRegex(BuildError, 'no route'): drivers.ensure('x')


if __name__ == '__main__': unittest.main()
