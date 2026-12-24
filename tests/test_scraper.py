"""ScreenScraper's answers (porter/scraper.py), made up in the shape its API v2 documents: no network"""
import contextlib, io, json, os, sys, tempfile, unittest, urllib.error, urllib.parse
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from porter import cli, config, scraper
from porter.upstream import BuildError

TID = '0100AAAAAAAA0000'
JPG = b'\xff\xd8picture'


def game(name, i='7', **kw): return {'id': i, 'noms': [{'region': 'us', 'text': name}], **kw}


WOLF = game('The Wolf Among Us', synopsis=[{'langue': 'en', 'text': 'Fables.'}, {'langue': 'fr', 'text': 'Des fables.'}], editeur={'id': '1', 'text': 'Telltale'}, developpeur={'id': '1', 'text': 'Telltale Games'},
            joueurs={'text': '1'}, note={'text': '16'}, dates=[{'region': 'eu', 'text': '2015-01-02'}, {'region': 'us', 'text': '2014-07-08'}], genres=[{'id': '1', 'noms': [{'langue': 'en', 'text': 'Adventure'}]}],
            medias=[{'type': 'fanart', 'url': 'https://neoclone.screenscraper.fr/api2/mediaJeu.php?devid=DEV&devpassword=SECRET&media=fanart'}, {'type': 'fanart', 'url': 'http://elsewhere.example/x'},
                    {'type': 'box-2D', 'region': 'us', 'url': 'https://neoclone.screenscraper.fr/api2/mediaJeu.php?devid=DEV&devpassword=SECRET&media=box-2D(us)'}])


class Scraper(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='nx2a_ss_'); self.addCleanup(t.cleanup); self.home, self.asked, self.answer = Path(t.name), [], lambda q: [WOLF]
        for p in (patch.dict(os.environ, NX2A_HOME=t.name), patch('urllib.request.urlopen', self.open), patch('time.sleep')): p.start(); self.addCleanup(p.stop)
        config.set_value('ss_dev', 'DEV'); config.set_value('ss_dev_password', 'SECRET')

    def open(self, req, timeout=0):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(req.full_url).query)); self.asked.append(q)
        if 'media' in q: return io.BytesIO(JPG)
        a = self.answer(q['recherche']); return io.BytesIO(a if isinstance(a, bytes) else json.dumps({'response': {'jeux': a}}).encode())

    def test_a_game_is_found_and_kept(self):
        self.assertTrue(scraper.fetch(TID, 'The Wolf Among Us Remastered', box=True)); info, back, box = scraper.look(TID)
        self.assertEqual((info['text']['en'], info['genres'], info['developer'], info['released'], info['rating']), ('Fables.', {'en': ['Adventure']}, 'Telltale Games', '2014-07-08', '16'))
        self.assertEqual((Path(back).read_bytes(), Path(box).read_bytes()), (JPG, JPG)); self.assertEqual((self.asked[0]['systemeid'], self.asked[0]['devid']), ('225', 'DEV')); self.assertNotIn('ssid', self.asked[0])
        for p in (self.home / 'covers').rglob('*'): self.assertFalse(p.is_file() and b'SECRET' in p.read_bytes(), p)

    def test_an_edition_is_asked_for_by_its_plain_name_too(self):
        self.answer = lambda q: [{}] if 'Remastered' in q else [WOLF]; self.assertTrue(scraper.fetch(TID, 'The Wolf Among Us Remastered')); self.assertEqual(self.asked[1]['recherche'], 'wolf among us')

    def test_only_the_same_game_matches(self):
        for name, there, ok in (('Pokémon™ Violet', 'Pokemon Violet', True), ('Final Fantasy VII', 'Final Fantasy 7', True), ('Final Fantasy VII', 'Final Fantasy VIII', False), ('Dispatch', 'Dispatcher Deluxe', False),
                                ('Dark Souls Remastered', 'Dark Souls II', False), ("Luigi's Mansion 3", 'Luigis Mansion 3', True)): self.assertEqual(bool(scraper.match(name, [game(there)])), ok, name)
        self.assertEqual(scraper.match('Doom', [game('Doom 64', '1'), game('DOOM', '2')])['id'], '2')

    def test_an_unknown_game_is_remembered(self):
        self.answer = lambda q: [{}]; self.assertFalse(scraper.fetch(TID, 'Dispatch')); self.assertEqual(scraper.look(TID), ({}, '', '')); self.assertEqual(scraper.look('0100BBBBBBBB0000')[0], None)

    def test_a_bare_backslash_in_a_text(self):
        self.answer = lambda q: json.dumps({'response': {'jeux': [WOLF]}}).replace('Fables.', r'A\B').encode(); scraper.fetch(TID, 'The Wolf Among Us'); self.assertEqual(scraper.look(TID)[0]['text']['en'], 'A\\B')

    def test_refusals_say_why_without_the_credentials(self):
        def refuse(code): return lambda q: (_ for _ in ()).throw(urllib.error.HTTPError('https://x/?devpassword=SECRET', code, 'SECRET', {}, None))
        for answer, want in ((refuse(403), 'developer id'), (refuse(430), 'used up'), (refuse(429), 'too many'), (lambda q: b'Erreur de login : SECRET', 'developer id'), (lambda q: b'<html>', 'cannot be read')):
            self.answer = answer
            with self.assertRaises(BuildError) as c: scraper.fetch(TID, 'Dispatch')
            self.assertIn(want, str(c.exception)); self.assertNotIn('SECRET', str(c.exception))
        self.assertIsNone(scraper.look(TID)[0]); config.set_value('ss_dev', '')
        with self.assertRaises(BuildError): scraper.fetch(TID, 'Dispatch')

    def test_the_settings_list_hides_passwords(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out): cli.main(['config']); cli.main(['config', 'ss_dev_password'])
        self.assertIn('ss_dev_password', out.getvalue()); self.assertNotIn('SECRET', out.getvalue())


if __name__ == '__main__': unittest.main()
