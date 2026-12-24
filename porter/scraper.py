# ScreenScraper (screenscraper.fr, API v2) as a source of porter/gameinfo.py. The API answers an application's own developer id and password (issued on ScreenScraper's forum) and, for a
# higher allowance, a member's login: all four are the player's settings (porter config). Only they and the game's name leave the computer. The site's addresses carry the credentials:
# they never reach a message or a file.
import json, re, urllib.parse

from porter import config
from porter.gameinfo import http, match, terms
from porter.upstream import BuildError

API = 'https://api.screenscraper.fr/api2/jeuRecherche.php'
SWITCH = 225
REGIONS = ('wor', 'us', 'eu', 'ss', 'uk', 'jp')
WHY = {401: 'it is closed to non-members right now, try later', 403: 'it refused the developer id or password', 423: 'it is closed right now, try later', 426: 'it blocked this application',
       430: "today's requests are used up", 431: "today's requests for unknown games are used up"}


def ready(): c = config.load(); return bool(c['ss_dev'] and c['ss_dev_password'])


def _search(name):
    c = config.load(); login = dict(ssid=c['ss_user'], sspassword=c['ss_password']) if c['ss_user'] and c['ss_password'] else {}
    q = dict(devid=c['ss_dev'], devpassword=c['ss_dev_password'], softname='nx2android', output='json', systemeid=SWITCH, recherche=name, **login)
    raw = http('ScreenScraper', API + '?' + urllib.parse.urlencode(q), WHY).decode('utf-8', 'replace')
    if 'Erreur de login' in raw[:500]: raise BuildError('ScreenScraper: ' + WHY[403])
    if not raw.strip(): return []
    for text in (raw, re.sub(r'\\(?!["\\/bfnrt]|u[0-9a-fA-F]{4})', r'\\\\', raw)):   # its texts may hold a bare backslash
        try: return [g for g in json.loads(text)['response'].get('jeux') or [] if g and g.get('notgame') != 'true']   # nothing found: a list of one empty object
        except (ValueError, KeyError, TypeError, AttributeError): pass
    raise BuildError('ScreenScraper: its answer cannot be read')


def _media(g, *kinds):   # the address of the first picture of these kinds, the widest-known region first
    rank = lambda m: REGIONS.index(m['region']) if m.get('region') in REGIONS else len(REGIONS)
    for k in kinds:
        for m in sorted((m for m in g.get('medias') or [] if m.get('type') == k), key=rank):
            u = urllib.parse.urlsplit(m.get('url', ''))
            if u.scheme == 'https' and (u.hostname or '').endswith('.screenscraper.fr'): return m['url']
    return ''


def _by_language(rows): return {r['langue']: r['text'] for r in rows or [] if r.get('langue') and r.get('text')}


def _info(g):
    text = lambda k: ((g.get(k) or {}).get('text') or '').strip(); genres, note = {}, text('note')
    for x in g.get('genres') or []:
        for lang, t in _by_language(x.get('noms')).items(): genres.setdefault(lang, []).append(t)
    return dict(text=_by_language(g.get('synopsis')), genres=genres, developer=text('developpeur'), publisher=text('editeur'), players=text('joueurs'),
                rating=str(round(float(note) * 5)) if re.fullmatch(r'\d+(\.\d+)?', note) else '', released=min((d['text'] for d in g.get('dates') or [] if re.match(r'\d{4}', d.get('text') or '')), default=''))


def find(name):
    """(facts, wide picture's address, box picture's) of the Switch game called name, None when it is not known"""
    for term in terms(name):
        if hits := match(name, [([t.get('text') for t in g.get('noms') or []], g) for g in _search(term)]):
            g = hits[0][1]; return _info(g), _media(g, 'fanart', 'ss', 'sstitle'), _media(g, 'box-2D')
    return None


def picture(url): return http('ScreenScraper', url + '&maxwidth=1280&outputformat=jpg', WHY)
