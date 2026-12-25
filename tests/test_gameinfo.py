"""Game information from ScreenScraper and IGDB (porter/gameinfo.py, scraper.py, igdb.py): their answers are made up in the shapes their documentation gives; no network"""
import contextlib, io, json, os, sys, tempfile, unittest, urllib.error, urllib.parse
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from porter import cli, config, gameinfo, igdb
from porter.upstream import BuildError

TID = '0100AAAAAAAA0000'
JPG = b'\xff\xd8picture'
SITE = 'https://neoclone.screenscraper.fr/api2/mediaJeu.php?devid=DEV&devpassword=SECRET&media='


def ss(name, **kw): return {'id': '7', 'noms': [{'region': 'us', 'text': name}], **kw}


def refuse(code): return lambda q: (_ for _ in ()).throw(urllib.error.HTTPError('https://x/?p=SECRET', code, 'SECRET', {}, None))


WOLF = ss('The Wolf Among Us', synopsis=[{'langue': 'en', 'text': 'Fables.'}, {'langue': 'fr', 'text': 'Des fables.'}], editeur={'id': '1', 'text': 'Telltale'}, developpeur={'id': '1', 'text': 'Telltale Games'},
          joueurs={'text': '1'}, note={'text': '16'}, dates=[{'region': 'eu', 'text': '2015-01-02'}, {'region': 'us', 'text': '2014-07-08'}], genres=[{'id': '1', 'noms': [{'langue': 'en', 'text': 'Adventure'}]}],
          medias=[{'type': 'fanart', 'url': 'http://elsewhere.example/x'}, {'type': 'fanart', 'url': SITE + 'fanart'}, {'type': 'box-2D', 'region': 'us', 'url': SITE + 'box-2D(us)'}])
WOLF_I = dict(id=5, name='The Wolf Among Us', summary='A detective story.', genres=[dict(id=1, name='Adventure')], first_release_date=1381449600, total_rating=84.6,
              involved_companies=[dict(id=1, developer=True, publisher=False, company=dict(id=1, name='Telltale Games')), dict(id=2, developer=False, publisher=True, company=dict(id=2, name='LCG'))],
              artworks=[dict(id=1, image_id='logo', width=900, height=300, alpha_channel=True), dict(id=2, image_id='tall', width=300, height=900), dict(id=3, image_id='wide1', width=1920, height=1080)],
              screenshots=[dict(id=1, image_id='shot')], cover=dict(id=1, image_id='co1'))


class Info(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='nx2a_info_'); self.addCleanup(t.cleanup); self.home, self.asked, self.ss, self.igdb = Path(t.name), [], lambda q: [WOLF], lambda q: [WOLF_I]
        self.token = lambda q: dict(access_token='TOKEN', expires_in=5000000, token_type='bearer')
        for p in (patch.dict(os.environ, NX2A_HOME=t.name), patch('urllib.request.urlopen', self.open), patch('time.sleep')): p.start(); self.addCleanup(p.stop)

    def use(self, *which):
        for n in ('ss_dev', 'ss_dev_password', 'igdb_id', 'igdb_secret'): config.set_value(n, ('DEV' if n in ('ss_dev', 'igdb_id') else 'SECRET') if n.split('_')[0] in which else '')

    def open(self, req, timeout=0):
        u = urllib.parse.urlsplit(req.full_url); q = dict(urllib.parse.parse_qsl(u.query)); body = (req.data or b'').decode(); self.asked.append((u.hostname, q or body, req))
        if u.hostname == 'id.twitch.tv': a = self.token(body)
        elif u.hostname == 'api.igdb.com': a = self.igdb(body)
        elif 'recherche' in q: a = self.ss(q['recherche']); a = a if isinstance(a, bytes) else {'response': {'jeux': a}}
        else: a = JPG
        return io.BytesIO(a if isinstance(a, bytes) else json.dumps(a).encode())

    def hosts(self): return [h for h, *_ in self.asked]

    # ---- what the sources share ----
    def test_only_the_same_game_matches(self):
        for name, there, ok in (('Pokémon™ Violet', 'Pokemon Violet', True), ('Final Fantasy VII', 'Final Fantasy 7', True), ('Final Fantasy VII', 'Final Fantasy VIII', False), ('Dispatch', 'Dispatcher Deluxe', False),
                                ('Dark Souls Remastered', 'Dark Souls II', False), ("Luigi's Mansion 3", 'Luigis Mansion 3', True)): self.assertEqual(bool(gameinfo.match(name, [([there], 1)])), ok, name)
        self.assertEqual(gameinfo.match('Doom', [(['Doom 64'], 1), (['DOOM Remastered'], 2), ([None, 'DOOM'], 3)])[0][1], 3)

    def test_the_second_source_fills_the_gaps(self):
        self.use('ss', 'igdb'); self.ss = lambda q: [ss('The Wolf Among Us', joueurs={'text': '1'})]; self.assertEqual(gameinfo.fetch(TID, 'The Wolf Among Us'), ''); k = gameinfo.look(TID)
        self.assertEqual((k['info']['players'], k['info']['text'], k['info']['sources'], k['ask']), ('1', {'en': 'A detective story.'}, ['ScreenScraper', 'IGDB'], False)); self.assertTrue(k['back'])
        self.asked.clear(); self.ss = lambda q: [WOLF]; gameinfo.fetch(TID, 'The Wolf Among Us'); self.assertNotIn('api.igdb.com', self.hosts()); self.assertFalse(gameinfo.look(TID)['ask'])   # nothing left to fill

    def test_one_source_failing_leaves_the_other(self):
        self.use('ss', 'igdb'); self.ss = refuse(403); self.assertIn('developer id', gameinfo.fetch(TID, 'The Wolf Among Us')); k = gameinfo.look(TID); self.assertEqual((k['info']['sources'], k['ask']), (['IGDB'], True))
        self.igdb = lambda q: []
        with self.assertRaises(BuildError): gameinfo.fetch(TID, 'Dispatch')

    def test_an_unknown_game_is_remembered_until_a_source_is_added(self):
        self.assertFalse(gameinfo.look(TID)['ask']); self.use('ss'); self.assertTrue(gameinfo.look(TID)['ask']); self.ss = lambda q: [{}]; gameinfo.fetch(TID, 'Dispatch')
        self.assertEqual(gameinfo.look(TID), dict(info={}, back='', box='', ask=False)); self.use('ss', 'igdb'); self.assertTrue(gameinfo.look(TID)['ask'])

    def test_no_credentials(self):
        with self.assertRaises(BuildError): gameinfo.fetch(TID, 'Dispatch')
        self.assertEqual(self.asked, [])

    def test_refusals_say_why_without_the_credentials(self):
        self.use('ss')
        for answer, want in ((refuse(403), 'developer id'), (refuse(430), 'used up'), (refuse(429), 'too many'), (lambda q: b'Erreur de login : SECRET', 'developer id'), (lambda q: b'<html>', 'cannot be read')): self.ss = answer; self.refused(want)
        self.use('igdb'); self.token = refuse(403); self.refused('client id or secret'); self.token = lambda q: b'[]'; self.refused('cannot be read')
        self.token = lambda q: dict(access_token='TOKEN', expires_in=9999); self.igdb = refuse(429); self.refused('too many'); self.igdb = refuse(500); self.refused('HTTP 500'); self.assertFalse((self.home / 'covers').exists())

    def refused(self, want):
        with self.assertRaises(BuildError) as c: gameinfo.fetch(TID, 'Dispatch')
        self.assertIn(want, str(c.exception)); self.assertNotIn('SECRET', str(c.exception)); self.assertNotIn('TOKEN', str(c.exception))

    def test_the_settings_list_hides_secrets(self):
        self.use('ss', 'igdb'); out = io.StringIO()
        with contextlib.redirect_stdout(out): cli.main(['config']); [cli.main(['config', k]) for k in config.SECRET]
        self.assertIn('igdb_secret', out.getvalue()); self.assertNotIn('SECRET', out.getvalue())

    # ---- ScreenScraper ----
    def test_screenscraper(self):
        self.use('ss'); gameinfo.fetch(TID, 'The Wolf Among Us Remastered', box=True); k = gameinfo.look(TID); i = k['info']; q = self.asked[0][1]
        self.assertEqual((i['text']['fr'], i['genres'], i['developer'], i['released'], i['rating']), ('Des fables.', {'en': ['Adventure']}, 'Telltale Games', '2014-07-08', '80'))
        self.assertEqual((Path(k['back']).read_bytes(), Path(k['box']).read_bytes()), (JPG, JPG)); self.assertEqual((q['systemeid'], q['devid']), ('225', 'DEV')); self.assertNotIn('ssid', q); self.assertNotIn('elsewhere.example', self.hosts())
        for p in (self.home / 'covers').rglob('*'): self.assertFalse(p.is_file() and b'SECRET' in p.read_bytes(), p)

    def test_an_edition_is_asked_for_by_its_plain_name_too(self):
        self.use('ss'); self.ss = lambda q: [{}] if 'Remastered' in q else [WOLF]; gameinfo.fetch(TID, 'The Wolf Among Us Remastered'); self.assertEqual(self.asked[1][1]['recherche'], 'wolf among us'); self.assertTrue(gameinfo.look(TID)['info'])

    def test_a_bare_backslash_in_a_text(self):
        self.use('ss'); self.ss = lambda q: json.dumps({'response': {'jeux': [WOLF]}}).replace('Fables.', r'A\B').encode(); gameinfo.fetch(TID, 'The Wolf Among Us'); self.assertEqual(gameinfo.look(TID)['info']['text']['en'], 'A\\B')

    # ---- IGDB ----
    def test_igdb(self):
        self.use('igdb'); gameinfo.fetch(TID, 'The Wolf "Among" Us™', box=True); i = gameinfo.look(TID)['info']
        self.assertEqual((i['text'], i['genres'], i['developer'], i['publisher'], i['released'], i['rating']), ({'en': 'A detective story.'}, {'en': ['Adventure']}, 'Telltale Games', 'LCG', '2013-10-11', '85'))
        (_, login, r0), (_, query, r1), *pics = self.asked; self.assertEqual((login, r0.get_method()), ('client_id=DEV&client_secret=SECRET&grant_type=client_credentials', 'POST')); self.assertNotIn('?', r0.full_url)
        self.assertTrue(query.startswith('search "The Wolf Among Us"; fields name,')); self.assertIn('where platforms = (130);', query); self.assertEqual((r1.get_header('Client-id'), r1.get_header('Authorization')), ('DEV', 'Bearer TOKEN'))
        self.assertEqual([p[2].full_url for p in pics], ['https://images.igdb.com/igdb/image/upload/t_screenshot_huge/wide1.jpg', 'https://images.igdb.com/igdb/image/upload/t_cover_big_2x/co1.jpg'])

    def test_the_token_is_kept_and_renewed_when_refused(self):
        self.use('igdb'); [gameinfo.fetch(TID, 'The Wolf Among Us') for _ in range(2)]; self.assertEqual(self.hosts().count('id.twitch.tv'), 1); self.asked.clear(); self.token = lambda q: dict(access_token='NEW', expires_in=9999)
        self.igdb = lambda q: [WOLF_I] if self.asked[-1][2].get_header('Authorization') == 'Bearer NEW' else refuse(401)(q); gameinfo.fetch(TID, 'The Wolf Among Us'); self.assertEqual(self.hosts()[:3], ['api.igdb.com', 'id.twitch.tv', 'api.igdb.com'])
        self.asked.clear(); self.igdb = refuse(401); self.refused('access token'); self.assertEqual(len(self.asked), 3)
        config.set_value('igdb_id', 'OTHER'); self.asked.clear(); self.igdb = lambda q: [WOLF_I]; gameinfo.fetch(TID, 'The Wolf Among Us'); self.assertEqual(self.hosts()[0], 'id.twitch.tv')

    def test_a_game_igdb_does_not_list_on_switch(self):
        self.use('igdb'); same = [WOLF_I]; self.igdb = lambda q: [] if 'platforms' in q.split(';', 2)[2] else same; self.assertEqual(igdb.find('The Wolf Among Us Remastered')[0]['developer'], 'Telltale Games')
        same.append(dict(WOLF_I, id=6)); self.assertIsNone(igdb.find('The Wolf Among Us Remastered'))   # two of that name: which one is a guess


if __name__ == '__main__': unittest.main()
