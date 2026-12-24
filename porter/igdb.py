# IGDB (igdb.com, API v4) as a source of porter/gameinfo.py. It belongs to Twitch: the player registers an application of their own at dev.twitch.tv, free for non-commercial use, and sets its
# client id and secret (porter config igdb_id, igdb_secret). These two and the game's name are all that leaves the computer. The access token they buy lasts weeks and is kept in
# <user dir>/igdb-token.json. Its texts are English.
import datetime, json, re, time, urllib.parse

from porter import config
from porter.gameinfo import Refused, http, match, terms
from porter.paths import user_dir
from porter.upstream import BuildError

TOKEN = 'https://id.twitch.tv/oauth2/token'
GAMES = 'https://api.igdb.com/v4/games'
IMAGE = 'https://images.igdb.com/igdb/image/upload/t_{}/{}.jpg'
SWITCH = 130
FIELDS = ('name,alternative_names.name,summary,genres.name,first_release_date,total_rating,involved_companies.company.name,involved_companies.developer,involved_companies.publisher,'
          'artworks.image_id,artworks.width,artworks.height,artworks.alpha_channel,screenshots.image_id,cover.image_id')


def ready(): c = config.load(); return bool(c['igdb_id'] and c['igdb_secret'])


def _json(raw):
    try: return json.loads(raw)
    except ValueError: raise BuildError('IGDB: its answer cannot be read') from None


def _token(fresh=False):
    c, p = config.load(), user_dir() / 'igdb-token.json'
    try: k = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError): k = {}
    if not fresh and k.get('id') == c['igdb_id'] and k.get('until', 0) > time.time() + 60: return k['token']
    bad = 'Twitch refused the client id or secret'
    a = _json(http('IGDB', TOKEN, {400: bad, 401: bad, 403: bad}, data=urllib.parse.urlencode(dict(client_id=c['igdb_id'], client_secret=c['igdb_secret'], grant_type='client_credentials')).encode()))
    if not isinstance(a, dict) or not a.get('access_token'): raise BuildError('IGDB: its answer cannot be read')
    p.touch(mode=0o600); p.write_text(json.dumps(dict(id=c['igdb_id'], token=a['access_token'], until=time.time() + int(a.get('expires_in') or 0))), encoding='utf-8'); return a['access_token']


def _search(name, where=''):
    body = f'search "{re.sub("[™®©]", "", name).translate({34: None, 92: None})}"; fields {FIELDS}; {where}limit 30;'.encode()
    for fresh in (False, True):
        try: a = _json(http('IGDB', GAMES, {401: 'it refused the access token', 403: 'it refused the access token'}, data=body, headers={'Client-ID': config.load()['igdb_id'], 'Authorization': f'Bearer {_token(fresh)}', 'Accept': 'application/json', 'Content-Type': 'text/plain; charset=utf-8'}) or b'[]')
        except Refused as e:
            if e.code != 401 or fresh or 'token' not in str(e): raise
            continue   # revoked, or its secret was changed
        return [g for g in a if isinstance(g, dict)] if isinstance(a, list) else []


def _info(g):
    who = lambda role: ', '.join(c['company']['name'] for c in g.get('involved_companies') or [] if c.get(role) and (c.get('company') or {}).get('name')); day, note = g.get('first_release_date'), g.get('total_rating')
    return dict(text={'en': g['summary']} if g.get('summary') else {}, genres={'en': n} if (n := [x['name'] for x in g.get('genres') or [] if x.get('name')]) else {}, developer=who('developer'), publisher=who('publisher'), players='',
                rating=str(round(note)) if note else '', released=(datetime.date(1970, 1, 1) + datetime.timedelta(seconds=day)).isoformat() if day else '')


def _address(size, *pictures): return next((IMAGE.format(size, p['image_id']) for p in pictures if re.fullmatch(r'\w+', (p or {}).get('image_id') or '')), '')


def find(name):
    """(facts, wide picture's address, box picture's) of the game called name, None when it is not known: a Switch game, else the only one of that name on any platform"""
    names = lambda games: [([g.get('name')] + [a.get('name') for a in g.get('alternative_names') or []], g) for g in games]; hits = []
    for term in terms(name):
        if hits := match(name, names(_search(term, f'where platforms = ({SWITCH}); '))): break
    else: hits = same if len(same := match(name, names(_search(name)), least=2)) == 1 else []
    if not hits: return None
    g = hits[0][1]; wide = [a for a in g.get('artworks') or [] if a.get('width', 0) >= 1.3 * a.get('height', 1) and not a.get('alpha_channel')]
    return _info(g), _address('screenshot_huge', *wide, *(g.get('screenshots') or [])), _address('cover_big_2x', g.get('cover'))


def picture(url): return http('IGDB', url, {})
