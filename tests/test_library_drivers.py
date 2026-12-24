"""Devices and driver choice of the library (porter/devices.py, porter/drivers.py): no device, no network"""
import hashlib, io, os, sys, tempfile, unittest, zipfile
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
        want = {'odin2portal': 'Adreno 740', 'rp6': 'Adreno 740', 'rpnova': 'Adreno 740', 'y700g3': 'Adreno 750', 'y700g5': 'Adreno 840', 'oneplus15': 'Adreno 840',
                'oneplus15t': 'Adreno 840', 's26-snapdragon': 'Adreno 840', 's26-exynos': 'Xclipse 960', 'zfold8': 'Adreno 840'}
        self.assertEqual({d.id: d.gpu for d in devices.DEVICES}, want)

    def test_only_the_720p_wide_screen_starts_handheld(self):
        self.assertEqual({d.id: d.preset for d in devices.DEVICES if d.preset}, {'rpnova': {'docked': '0'}})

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
    def test_tested_with_this_game_on_this_gpu_comes_first(self):
        c = drivers.choose('Adreno 740', 'system', PAGE); self.assertEqual((c.build, c.why), ('kimchi-26.0.0-r8', 'game'))
        c = drivers.choose('Adreno 840', 'turnip', PAGE); self.assertEqual((c.build, c.why), ('system', 'game'))

    def test_an_unrecorded_driver_or_a_row_outside_the_table_is_no_evidence(self):
        c = drivers.choose('Adreno 750', '', PAGE); self.assertEqual(c.why, 'gpu')

    def test_then_the_profile(self):
        c = drivers.choose('Adreno 840', 'turnip', ''); self.assertEqual((c.build, c.why), ('stable-turnip-v2', 'profile'))
        c = drivers.choose('Adreno 740', 'system', ''); self.assertEqual((c.build, c.why), ('system', 'profile'))

    def test_then_the_gpu(self):
        got = {g: drivers.choose(g, '', '').build for g in ('Adreno 740', 'Adreno 750', 'Adreno 830', 'Adreno 840', 'Xclipse 960', 'Adreno 999')}
        self.assertEqual(got, {'Adreno 740': 'kimchi-26.0.0-r8', 'Adreno 750': 'stable-turnip-v2', 'Adreno 830': 'system', 'Adreno 840': 'system',
                               'Xclipse 960': 'system', 'Adreno 999': 'system'})

    def test_turnip_never_goes_to_another_vendors_gpu(self):
        c = drivers.choose('Xclipse 960', 'turnip', PAGE)
        self.assertEqual(c.build, 'system'); self.assertIn('Turnip', c.note)

    def test_evidence_of_every_shipped_page_can_be_read(self):
        for p in (Path(__file__).resolve().parent.parent / 'nxnative/dm/games').glob('*/README.md'):
            for gpu in ('Adreno 740', 'Adreno 830', 'Adreno 840'):
                self.assertIn(drivers.evidence(p.read_text(encoding='utf-8'), gpu), (None, 'system', *drivers.BUILDS))


class Download(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='nx2a_drv_'); self.addCleanup(t.cleanup)
        p = patch.dict(os.environ, NX2A_HOME=t.name); p.start(); self.addCleanup(p.stop)

    def archive(self, names):
        b = io.BytesIO()
        with zipfile.ZipFile(b, 'w') as z:
            for n, d in names.items(): z.writestr(n, d)
        return b.getvalue()

    def build(self, data, sha=None):
        return {'x': drivers.Build('x', 'X', 'https://example.invalid/x.zip', sha or hashlib.sha256(data).hexdigest())}

    def test_the_library_meta_json_names_is_unpacked_and_kept(self):
        data = self.archive({'meta.json': '{"libraryName": "vulkan.x.so"}', 'vulkan.x.so': b'\x7fELFdriver', 'other.so': b'no'})
        with patch.dict(drivers.BUILDS, self.build(data)), patch.object(drivers, '_get', return_value=data) as get:
            p = drivers.ensure('x'); self.assertEqual((p.name, p.read_bytes()), ('vulkan.x.so', b'\x7fELFdriver'))
            self.assertEqual(drivers.ensure('x'), p); self.assertEqual(get.call_count, 1)

    def test_another_checksum_is_refused_and_nothing_is_kept(self):
        data = self.archive({'a.so': b'\x7fELF'})
        with patch.dict(drivers.BUILDS, self.build(data, '0' * 64)), patch.object(drivers, '_get', return_value=data):
            with self.assertRaisesRegex(BuildError, 'SHA-256'): drivers.ensure('x')
        self.assertFalse(list(drivers.folder().rglob('*.so')))

    def test_no_network_says_what_to_do(self):
        with patch.dict(drivers.BUILDS, self.build(b'')), patch.object(drivers, '_get', side_effect=OSError('no route')):
            with self.assertRaisesRegex(BuildError, 'no route'): drivers.ensure('x')

    def test_the_shipped_builds_are_pinned(self):
        for b in drivers.BUILDS.values():
            self.assertRegex(b.sha256, r'^[0-9a-f]{64}$'); self.assertTrue(b.url.startswith('https://github.com/'))


if __name__ == '__main__': unittest.main()
