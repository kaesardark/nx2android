"""The library's scan, staging and mod search (porter/library.py) on made-up files: title IDs come from the [..] tags in the names, no keys"""
import os, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from porter import library, mods, mygames
from porter.upstream import BuildError

A, B = '0100AAAAAAAA0000', '0100BBBBBBBB0000'
A_UPD, A_DLC = '0100AAAAAAAA0800', '0100AAAAAAAA1001'
BID = 'AB' * 20


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='nx2a_lib_'); self.addCleanup(t.cleanup); self.root = Path(t.name).resolve() / 'games'; self.root.mkdir()
        p = patch.dict(os.environ, NX2A_HOME=str(self.root.parent / 'home')); p.start(); self.addCleanup(p.stop)

    def put(self, rel, data=b'x'):
        p = self.root / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data); return p

    def scan(self): return {g.tid: g for g in library.scan([self.root])}


class Scan(Base):
    def test_update_and_dlc_in_subfolders_belong_to_the_game(self):
        self.put(f'Wolf/Wolf [{A}][v0].nsp'); self.put(f'Wolf/update/Wolf [{A_UPD}][v65536].nsp'); self.put(f'Wolf/DLC/x [{A_DLC}][v0].nsz')
        g = self.scan()[A]
        self.assertEqual((g.base.name, [p.name for p in g.updates], [p.name for p in g.dlc]), (f'Wolf [{A}][v0].nsp', [f'Wolf [{A_UPD}][v65536].nsp'], [f'x [{A_DLC}][v0].nsz']))
        self.assertEqual((g.home, g.name), (self.root / 'Wolf', 'Wolf'))

    def test_the_games_folder_above_a_part_folder(self):
        self.put(f'Action/Wolf/NSP/w [{A}][v0].nsp'); self.put('Action/Wolf/Rus/romfs/a'); g = self.scan()[A]
        self.assertEqual((g.home, g.name), (self.root / 'Action/Wolf', 'Wolf')); self.assertEqual(len(library.find_mods(g.home, A)), 1)

    def test_the_players_folder_is_the_game_itself(self):
        self.put(f'Wolf [{A}][v0].nsp'); self.put('Rus/romfs/a'); g = self.scan()[A]; self.assertEqual((g.home, g.name), (self.root, 'Wolf'))

    def test_several_games_loose_in_one_folder(self):
        self.put(f'One [{A}][v0].nsp'); self.put(f'One [{A_UPD}][v65536].nsp'); self.put(f'Two [{B}][v0].xci')
        g = self.scan(); self.assertEqual(set(g), {A, B})
        self.assertIsNone(g[A].home); self.assertEqual((g[A].name, g[B].name), ('One', 'Two')); self.assertEqual(len(g[A].updates), 1)

    def test_an_update_alone_is_listed_without_a_base(self):
        self.put(f'x/One [{A_UPD}][v65536].nsp'); g = self.scan()[A]
        self.assertIsNone(g.base); self.assertIn('base', g.problem)

    def test_a_dump_without_a_title_id_is_reported(self):
        self.put('x/unknown.nsp'); found, unknown = library.scan_all([self.root])
        self.assertEqual((found, [p.name for p in unknown]), ([], ['unknown.nsp']))

    def test_the_apps_own_folders_are_not_scanned(self):
        self.put(f'One/One [{A}][v0].nsp'); self.put(f'_nx2kami/{A}/One [{A}][v0].nsp'); self.put(f'One/{A}_build/tmp/dumps/One [{B}].nsp')
        g = self.scan(); self.assertEqual(set(g), {A}); self.assertEqual(g[A].base.parent.name, 'One')

    def test_two_bases_keep_one_and_say_so(self):
        self.put(f'One/a [{A}][v0].nsp'); self.put(f'One/b [{A}][v0].xci'); g = self.scan()[A]
        self.assertEqual(g.base.name, f'a [{A}][v0].nsp'); self.assertTrue(any('b [' in n for n in g.notes))

    def test_an_update_without_a_version_tag_is_noted(self):
        self.put(f'One/a [{A}][v0].nsp'); self.put(f'One/u [{A_UPD}].nsp')
        self.assertTrue(any('[v' in n for n in self.scan()[A].notes))

    def test_a_missing_root_is_an_empty_one(self): self.assertEqual(library.scan([self.root / 'gone']), [])


class Stage(Base):
    def test_only_the_games_files_as_hard_links(self):
        a = self.put(f'One [{A}][v0].nsp'); self.put(f'sub/One [{A_UPD}][v65536].nsp'); self.put(f'Two [{B}][v0].xci')
        d = library.stage(self.scan()[A])
        self.assertEqual(d, self.root / '_nx2kami' / A); self.assertEqual(sorted(p.name for p in d.iterdir()), [f'One [{A}][v0].nsp', f'One [{A_UPD}][v65536].nsp'])
        self.assertTrue(os.path.samefile(a, d / a.name))

    def test_a_file_that_left_the_game_leaves_the_stage_and_builds_stay(self):
        self.put(f'One/One [{A}][v0].nsp'); u = self.put(f'One/One [{A_UPD}][v65536].nsp')
        d = library.stage(self.scan()[A]); (d / f'{A}_build').mkdir(); (d / f'{A}_build/k').write_text('k'); u.unlink()
        d = library.stage(self.scan()[A]); self.assertEqual(sorted(p.name for p in d.iterdir()), [f'{A}_build', f'One [{A}][v0].nsp'])

    def test_a_drive_without_hard_links_uses_the_games_own_folder(self):
        self.put(f'One/One [{A}][v0].nsp')
        with patch.object(os, 'link', side_effect=OSError('not supported')): self.assertEqual(library.stage(self.scan()[A]), self.root / 'One')

    def test_a_drive_without_hard_links_and_a_shared_folder_stops(self):
        self.put(f'One [{A}][v0].nsp'); self.put(f'Two [{B}][v0].nsp')
        with patch.object(os, 'link', side_effect=OSError('not supported')):
            with self.assertRaisesRegex(BuildError, 'folder of its own'): library.stage(self.scan()[A])

    def test_a_link_the_drive_only_says_it_made(self):   # a router's Samba share: os.link returns, no file appears
        self.put(f'One/One [{A}][v0].nsp')
        with patch.object(os, 'link'): self.assertEqual(library.stage(self.scan()[A]), self.root / 'One')

    def test_a_network_drives_game_is_copied_once_and_built_here(self):
        a = self.put(f'One/One [{A}][v0].nsp', b'base'); u = self.put(f'One/One [{A_UPD}][v65536].nsp', b'update')
        self.addCleanup(library.tidy)
        with patch.object(library, 'on_network', return_value=True):
            g = self.scan()[A]; d = library.stage(g); self.assertEqual(d, self.root.parent / 'home/builds' / A); self.assertEqual({p.name: p.read_bytes() for p in d.glob('*.nsp')}, {a.name: b'base', u.name: b'update'})
            self.assertFalse((self.root / '_nx2kami').exists()); (d / f'{A}_build').mkdir(); self.assertEqual(mygames.work_folder(g), d / f'{A}_build')
            with patch.object(library, 'say') as s: library.stage(g); self.assertFalse(s.called)
            u.unlink(); a.write_bytes(b'another'); library.stage(self.scan()[A]); self.assertEqual({p.name: p.read_bytes() for p in d.glob('*.nsp')}, {a.name: b'another'})
            a.write_bytes(b'x' * 9)
            with patch.object(library.shutil, 'disk_usage', return_value=type('U', (), dict(free=5))), self.assertRaisesRegex(BuildError, 'is free'): library.stage(self.scan()[A])

    def test_the_same_name_in_two_folders_stops(self):
        self.put(f'One/a [{A}][v0].nsp'); self.put('One/1/dlc.nsp'); self.put('One/2/dlc.nsp')
        ids = {'dlc.nsp': [int(A_DLC, 16)]}
        with patch.object(library.nsp, 'titles_of', side_effect=lambda p, hk=None: ids.get(p.name, [])):
            with self.assertRaisesRegex(BuildError, 'dlc.nsp'): library.stage(self.scan()[A])


class Mods(Base):
    def find(self): return library.find_mods(self.root / 'One', A)

    def test_the_layouts_and_that_porter_reads_every_one_offered(self):
        self.put('One/Rus/romfs/text/a.bin'); self.put(f'One/Font/atmosphere/contents/{A}/romfs/f.bin'); self.put(f'One/Fix/exefs/{BID}.ips', b'PATCH')
        got = {m['name']: m for m in self.find()}
        self.assertEqual(set(got), {'Rus', 'Font', 'Fix'}); self.assertEqual([m['problem'] for m in got.values()], [''] * 3)
        for m in got.values(): mods.load(m['spec'], A)

    def test_romfs_or_atmosphere_right_in_the_games_folder(self):
        self.put('One/romfs/a.bin'); self.put(f'One/{A}_build/extract/v0/RomFS/romfs/a.bin'); self.put('One/App-data/romfs/a.bin'); self.put(f'One/One [{A}].nsp')
        got = self.find(); self.assertEqual([Path(m['spec']).name for m in got], ['romfs']); m = mods.load(got[0]['spec'], A); self.assertEqual(m.romfs, self.root / 'One/romfs')
        self.put(f'One2/atmosphere/contents/{A}/romfs/a.bin'); got = library.find_mods(self.root / 'One2', A)
        self.assertEqual([Path(m['spec']).name for m in got], ['atmosphere']); mods.load(got[0]['spec'], A)

    def test_a_title_id_folder(self):
        self.put(f'One/{A}/romfs/a.bin'); got = self.find(); self.assertEqual(len(got), 1); mods.load(got[0]['spec'], A)

    def test_a_pack_gives_one_row_a_mod(self):
        self.put('One/Pack/60 FPS/romfs/a'); self.put('One/Pack/Rus/romfs/a')
        got = self.find(); self.assertEqual(sorted(m['name'] for m in got), ['Pack/60 FPS', 'Pack/Rus'])
        for m in got: mods.load(m['spec'], A)

    def test_a_zip_and_a_zip_pack(self):
        def z(name, *members):
            p = self.root / 'One' / name; p.parent.mkdir(exist_ok=True)
            with zipfile.ZipFile(p, 'w') as f: [f.writestr(m, 'x') for m in members]
        z('rus.zip', 'romfs/a'); z('two.zip', 'A/romfs/a', 'B/romfs/a'); z('photos.zip', 'cat.jpg')
        got = self.find(); self.assertEqual(sorted(m['name'] for m in got), ['rus.zip', 'two.zip/A', 'two.zip/B'])
        for m in got: mods.load(m['spec'], A)

    def test_a_replaced_executable_says_why(self):
        self.put('One/Rus/exefs/main'); self.put('One/Rus/romfs/a'); got = self.find()
        self.assertEqual(len(got), 1); self.assertIn('exefs/main', got[0]['problem']); self.assertEqual(got[0]['code'], 'executable')

    def test_an_archive_that_is_not_read_is_named(self):
        self.put('One/Rus.rar'); self.put('One/other.7z'); self.assertEqual({(m['name'], m['code']) for m in self.find()}, {('Rus.rar', 'archive'), ('other.7z', 'archive')})

    def test_another_titles_mod_and_a_broken_zip(self):
        self.put(f'One/atmosphere/contents/{B}/romfs/a'); self.put('One/broken.zip', b'PK\3\4nope'); self.assertEqual([m['code'] for m in self.find()], ['unreadable'])

    def test_translations_are_marked(self):
        for n in ('Русификатор', 'RUS text', 'My Translation', '60 FPS', 'virus'): self.put(f'One/{n}/romfs/a')
        self.assertEqual({m['name'] for m in self.find() if m['translation']}, {'Русификатор', 'RUS text', 'My Translation'})

    def test_no_home_no_mods(self): self.assertEqual(library.find_mods(None, A), [])


if __name__ == '__main__': unittest.main()
