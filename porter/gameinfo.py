# A library game's description, facts and pictures from the web, for the sources the player has credentials for: ScreenScraper (porter/scraper.py: it may know a text in the player's
# language) and IGDB (porter/igdb.py). A source is asked for a game by its name; what one lacks the next fills in. Kept in <user dir>/covers/<title ID>/, so a game is asked for once,
# and again when the player adds a source. Here is what the sources share: comparing names, one HTTP request with its refusals in words, and the kept answer.
import difflib, json, re, time, unicodedata, urllib.error, urllib.request

from porter.paths import user_dir
from porter.upstream import BuildError

EDITION = set('remastered remaster definitive complete deluxe ultimate edition hd the a for nintendo switch'.split())   # words a store name may add to a game's own
ROMAN = {'ii': '2', 'iii': '3', 'iv': '4', 'v': '5', 'vi': '6', 'vii': '7', 'viii': '8', 'ix': '9'}
FIELDS = ('text', 'genres', 'developer', 'publisher', 'players', 'rating', 'released')   # text and genres by language; rating of 100; released YYYY-MM-DD


def words(name):   # a name as it compares: no accents, marks or punctuation, Roman numerals as digits
    plain = ''.join(c for c in unicodedata.normalize('NFKD', re.sub("[™®©'’]", '', name)) if not unicodedata.combining(c))
    return [ROMAN.get(w, w) for w in re.findall(r'\w+', plain.casefold())]


def short(name): return ' '.join(w for w in words(name) if w not in EDITION)


def score(name, other):
    """How surely two names mean one game: 3 the same words, 2 the same but for an edition's, below 1 nearly the same with the same numbers, 0 another game"""
    a, b = ' '.join(words(name)), ' '.join(words(other))
    if a == b: return 3
    if short(name) and short(name) == short(other): return 2
    s = difflib.SequenceMatcher(None, a, b).ratio(); return s if s >= 0.88 and re.findall(r'\d+', a) == re.findall(r'\d+', b) else 0


def match(name, games, least=0.1):
    """[(score, game)] of the games [(names, game)] that name can mean, the surest first"""
    out = [(max((score(name, n) for n in names if n), default=0), g) for names, g in games]
    return sorted((x for x in out if x[0] >= least), key=lambda x: -x[0])


def terms(name):   # what to search for: the name, then the name without an edition's words
    return [name] + ([short(name)] if short(name) and short(name) != ' '.join(words(name)) else [])


def http(source, url, why, data=None, headers={}):
    """The answer's bytes, b'' for a 404; BuildError says why it refused (why: {status: words}), never the address: it may carry credentials"""
    for last in (False, True):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers={'User-Agent': 'nx2android', **headers}), timeout=60) as r: return r.read(30 << 20)
        except urllib.error.HTTPError as e:
            if e.code == 429 and not last: time.sleep(5); continue
            if e.code == 404: return b''
            raise Refused(f'{source}: {({429: "too many requests, try later"} | why).get(e.code, f"HTTP {e.code}")}', e.code) from None
        except (OSError, ValueError) as e: raise BuildError(f'{source}: no answer ({type(e).__name__})') from None


class Refused(BuildError):
    def __init__(self, message, code): super().__init__(message); self.code = code


def sources():   # the modules the player has credentials for, by name, the preferred first
    from porter import igdb, scraper
    return {n: m for n, m in (('ScreenScraper', scraper), ('IGDB', igdb)) if m.ready()}


def _folder(tid): return user_dir() / 'covers' / tid


def _kept(tid):
    try: return json.loads((_folder(tid) / 'info.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return None


def look(tid):
    """What is kept of a game: dict(info ({} = none), back, box (pictures or ''), ask (a source with credentials was never asked for it))"""
    k = _kept(tid); d = _folder(tid); pic = lambda n: str(d / n) if (d / n).is_file() else ''
    return dict(info={x: k[x] for x in (*FIELDS, 'sources') if x in k} if k and k.get('sources') else {}, back=pic('back.jpg'), box=pic('box.jpg'), ask=bool(set(sources()) - set((k or {}).get('asked', []))))


def fetch(tid, name, box=False):
    """Ask the sources for a game and keep what they know; box: a box picture too. Gives what went wrong at one source when another answered, '' when nothing did"""
    have = sources()
    if not have: raise BuildError('no source of game information: porter config igdb_id and igdb_secret, or ss_dev and ss_dev_password')
    info, pics, used, asked, wrong = {}, {}, [], [], []
    for n, m in have.items():
        try:
            if info.get('text') and 'back.jpg' in pics and (not box or 'box.jpg' in pics): asked.append(n); continue
            got = m.find(name); asked.append(n)
            if not got: continue
            facts, back, front = got; used.append(n); info = {k: info.get(k) or facts.get(k) for k in FIELDS}
            for file, url in (('back.jpg', back), ('box.jpg', front if box else '')):
                if url and file not in pics and (data := m.picture(url)).startswith((b'\xff\xd8', b'\x89PNG')): pics[file] = data
        except BuildError as e: wrong.append(str(e))
    if wrong and not used: raise BuildError('; '.join(wrong))
    d = _folder(tid); d.mkdir(parents=True, exist_ok=True)
    for file, data in pics.items(): (d / file).write_bytes(data)
    (d / 'info.json').write_text(json.dumps({**info, 'sources': used, 'asked': asked}, ensure_ascii=False), encoding='utf-8'); return '; '.join(wrong)
