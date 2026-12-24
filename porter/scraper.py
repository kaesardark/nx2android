# What ScreenScraper (screenscraper.fr, API v2) knows of a library game: description, genre, makers, date, players, rating, a wide picture, and a box picture when the dump gave no icon.
# The game is found by its name among the Switch games; only that name and the credentials leave the computer. The API answers an application's own developer id and password (issued
# on ScreenScraper's forum) and, for a higher allowance, a member's login: all four are the player's settings (porter config). Kept in <user dir>/covers/<title ID>/, so a game is asked
# for once. The site's addresses carry the credentials: they never reach a message or a file.
import difflib, json, re, time, unicodedata, urllib.error, urllib.parse, urllib.request

from porter import config
from porter.paths import user_dir
from porter.upstream import BuildError

API = 'https://api.screenscraper.fr/api2/jeuRecherche.php'
SWITCH = 225
REGIONS = ('wor', 'us', 'eu', 'ss', 'uk', 'jp')
EDITION = set('remastered remaster definitive complete deluxe ultimate edition hd the a for nintendo switch'.split())   # words a store name may add to a game's own
ROMAN = {'ii': '2', 'iii': '3', 'iv': '4', 'v': '5', 'vi': '6', 'vii': '7', 'viii': '8', 'ix': '9'}


def account(c=None):
    """The credentials as request fields, None without a developer id and password"""
    c = c or config.load()
    if not (c['ss_dev'] and c['ss_dev_password']): return None
    return dict(devid=c['ss_dev'], devpassword=c['ss_dev_password'], softname='nx2android') | (dict(ssid=c['ss_user'], sspassword=c['ss_password']) if c['ss_user'] and c['ss_password'] else {})


def _get(url):
    for last in (False, True):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'nx2android'}), timeout=60) as r: return r.read(30 << 20)
        except urllib.error.HTTPError as e:
            if e.code == 429 and not last: time.sleep(5); continue
            why = {401: 'it is closed to non-members right now, try later', 403: 'it refused the developer id or password', 423: 'it is closed right now, try later', 426: 'it blocked this application',
                   429: 'too many requests, try later', 430: "today's requests are used up", 431: "today's requests for unknown games are used up"}.get(e.code, f'HTTP {e.code}')
            if e.code == 404: return b''
            raise BuildError(f'ScreenScraper: {why}') from None
        except (OSError, ValueError) as e: raise BuildError(f'ScreenScraper: no answer ({type(e).__name__})') from None


def words(name):   # a name as it compares: no accents, marks or punctuation, Roman numerals as digits
    plain = ''.join(c for c in unicodedata.normalize('NFKD', re.sub("[™®©'’]", '', name)) if not unicodedata.combining(c))
    return [ROMAN.get(w, w) for w in re.findall(r'\w+', plain.casefold())]


def _short(name): return ' '.join(w for w in words(name) if w not in EDITION)


def match(name, games):
    """The game of a search's answer that name means, None when none does: the same words, the same but for an edition's, or nearly the same with the same numbers"""
    best, top = None, 0
    for g in games:
        for n in {t['text'] for t in g.get('noms') or [] if t.get('text')}:
            a, b = ' '.join(words(name)), ' '.join(words(n))
            if a == b: s = 3
            elif _short(name) and _short(name) == _short(n): s = 2
            else:
                s = difflib.SequenceMatcher(None, a, b).ratio()
                if s < 0.88 or re.findall(r'\d+', a) != re.findall(r'\d+', b): continue
            if s > top and g.get('notgame') != 'true': best, top = g, s
    return best


def _search(name, acc):
    raw = _get(API + '?' + urllib.parse.urlencode({**acc, 'output': 'json', 'systemeid': SWITCH, 'recherche': name})).decode('utf-8', 'replace')
    if 'Erreur de login' in raw[:500]: raise BuildError('ScreenScraper: it refused the developer id or password')
    if not raw.strip(): return []
    for text in (raw, re.sub(r'\\(?!["\\/bfnrt]|u[0-9a-fA-F]{4})', r'\\\\', raw)):   # its texts may hold a bare backslash
        try: return [g for g in json.loads(text)['response'].get('jeux') or [] if g]
        except (ValueError, KeyError, TypeError, AttributeError): pass
    raise BuildError('ScreenScraper: its answer cannot be read')


def _media(g, kinds):   # the address of the first picture of these kinds, the widest-known region first
    rank = lambda m: REGIONS.index(m['region']) if m.get('region') in REGIONS else len(REGIONS)
    for k in kinds:
        for m in sorted((m for m in g.get('medias') or [] if m.get('type') == k), key=rank):
            u = urllib.parse.urlsplit(m.get('url', ''))
            if u.scheme == 'https' and (u.hostname or '').endswith('.screenscraper.fr'): return m['url']
    return ''


def _by_language(rows): return {r['langue']: r['text'] for r in rows or [] if r.get('langue') and r.get('text')}


def _info(g):
    text = lambda k: ((g.get(k) or {}).get('text') or '').strip(); genres = {}
    for x in g.get('genres') or []:
        for lang, t in _by_language(x.get('noms')).items(): genres.setdefault(lang, []).append(t)
    return dict(id=str(g.get('id', '')), text=_by_language(g.get('synopsis')), genres=genres, developer=text('developpeur'), publisher=text('editeur'), players=text('joueurs'), rating=text('note'),
                released=min((d['text'] for d in g.get('dates') or [] if re.match(r'\d{4}', d.get('text') or '')), default=''))


def _folder(tid): return user_dir() / 'covers' / tid


def look(tid):
    """(info, wide picture, box picture) kept for a game: info None = never asked, {} = ScreenScraper does not know it"""
    d = _folder(tid); pic = lambda n: str(d / n) if (d / n).is_file() else ''
    try: info = json.loads((d / 'info.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): info = None
    return info, pic('back.jpg'), pic('box.jpg')


def fetch(tid, name, box=False):
    """Ask ScreenScraper for a game and keep the answer; box: its box picture too"""
    acc = account()
    if not acc: raise BuildError('ScreenScraper needs a developer id and password: porter config ss_dev, ss_dev_password')
    g = match(name, _search(name, acc))
    if not g and _short(name) and _short(name) != ' '.join(words(name)): g = match(name, _search(_short(name), acc))
    d = _folder(tid); d.mkdir(parents=True, exist_ok=True)
    for want, file, kinds in ((True, 'back.jpg', ('fanart', 'ss', 'sstitle')), (box, 'box.jpg', ('box-2D',))):
        if g and want and (u := _media(g, kinds)):
            data = _get(u + '&maxwidth=1280&outputformat=jpg')
            if data[:2] == b'\xff\xd8' or data[:4] == b'\x89PNG': (d / file).write_bytes(data)
    (d / 'info.json').write_text(json.dumps(_info(g) if g else {}, ensure_ascii=False), encoding='utf-8'); return bool(g)
