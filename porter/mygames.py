# What this player's library knows about each game (porter verdict / report, the Library tab): the last build and its outcome, the player's verdict, and the profile of a game that is
# not in dm/games but works for them. It lies in <user dir>/mygames/<title ID>/, which app updates and a deleted build folder do not touch.
import json, os, re, shutil, time, zipfile
from pathlib import Path

from porter import __version__, library
from porter.paths import user_dir
from porter.upstream import BuildError, nsp, say

VERDICTS = ('works', 'issues', 'fails')
BLOCKED = re.compile(r'is a 32-bit|renders with ')   # nsp.require_64bit, Port.check_graphics: no other setting or profile gets past these
TAIL = 4 << 20                                       # bytes of one log in a report


def folder(tid): return user_dir() / 'mygames' / tid


def state(tid):
    try: return json.loads((folder(tid) / 'state.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return {}


def record(tid, **kw):
    d = folder(tid); d.mkdir(parents=True, exist_ok=True); tmp = d / 'state.tmp'
    tmp.write_text(json.dumps({**state(tid), **kw}, indent=2, ensure_ascii=False), encoding='utf-8'); tmp.replace(d / 'state.json')


def status(android, st):
    """The library's status of a game from its Android profile's status ('' or 'ios only' without one) and what is recorded: ready, partial, mine, try, failed or blocked"""
    v, err = st.get('verdict'), st.get('error')
    if v == 'fails': return 'failed'
    if android == 'playable': return 'partial' if v == 'issues' else 'ready'
    if v == 'works': return 'mine'
    if v == 'issues' or android in ('wip', 'boots'): return 'partial'
    if err: return 'blocked' if BLOCKED.search(err) else 'failed'
    return 'try'


def dumps_of(g): return sorted([p.name, p.stat().st_size] for p in g.files)   # a provisional profile names the builds of these files


def work_folder(g):   # the build folder of g's last build (library.stage: links, copies of a network drive's files, or the game's own folder)
    return next((d for d in (library.copies(g) / f'{g.tid}_build', g.root / library.STAGE / g.tid / f'{g.tid}_build', g.base.parent / f'{g.tid}_build') if d.is_dir()), None) if g.base else None


def seed_profile(g, work):
    """Before a build of a game without a profile in dm/games: the provisional profile the pipeline will reuse (work/profile/<id>) is this player's kept one, or none when it is made
    again: the game's files changed (a new update has other builds, and the old profile would pack the old version), or another nx2kami guessed it and it never worked"""
    d, st, now = work / 'profile' / g.tid, state(g.tid), dumps_of(g)
    why = 'the game\'s files changed' if st.get('profile_dumps') not in (None, now) else \
          'another version of nx2kami guessed it' if st.get('profile_by') not in (None, __version__) and st.get('verdict') not in ('works', 'issues') else ''
    if d.is_dir() and why:
        old = work / 'profile.previous'; nsp.rmtree(old); d.parent.rename(old)
        say(f'the provisional profile of {g.name} is made again: {why} (the old one is in {old})')
    kept, by = folder(g.tid) / 'profile', __version__
    if d.is_dir(): by = st.get('profile_by') or by
    elif kept.is_dir() and st.get('kept_dumps') == now: shutil.copytree(kept, d); say(f'using your kept profile of {g.name}')
    record(g.tid, profile_dumps=now, profile_by=by)


def verdict(g, v):
    """The player's verdict on the last build. A game that runs keeps its provisional profile"""
    if v not in VERDICTS: raise BuildError(f'{v}: one of {", ".join(VERDICTS)}')
    work = work_folder(g); src = work / 'profile' / g.tid if work else None
    if v != 'fails' and src and (src / 'game.tsv').is_file():
        kept = folder(g.tid) / 'profile'; tmp = kept.with_name('profile.partial'); nsp.rmtree(tmp); tmp.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src, tmp); nsp.rmtree(kept); tmp.rename(kept); record(g.tid, kept_dumps=state(g.tid).get('profile_dumps') or dumps_of(g))
    record(g.tid, verdict=v, verdict_at=time.strftime('%Y-%m-%d %H:%M'))


def _secrets(keys):   # the values of prod.keys, so that none can leave in a report whatever wrote it
    try: return sorted({m[1].lower() for m in re.finditer(r'=\s*([0-9A-Fa-f]{16,})', Path(keys).read_text(errors='replace'))}, key=len, reverse=True) if keys else []
    except OSError: return []


def report(g, dest, keys=None, device_log=''):
    """A .zip for whoever helps with a game: the build's logs, the survey, the provisional profile, the app's log from the device. No game files, no keys, no home folder path → its path"""
    hide = [(re.compile(re.escape(s), re.I), '<key>') for s in _secrets(keys)]
    home = str(Path.home()); hide += [(re.compile(re.escape(h), re.I if os.name == 'nt' else 0), '~') for h in {home, home.replace('\\', '/'), home.replace('\\', '\\\\')} if len(h) > 3]
    def clean(text):
        for rx, to in hide: text = rx.sub(lambda _: to, text)
        return text
    def tail(p):
        with open(p, 'rb') as f: f.seek(max(0, p.stat().st_size - TAIL)); return f.read().decode('utf-8', 'replace')
    texts = {'state.json': json.dumps(state(g.tid), indent=2, ensure_ascii=False)}
    work = work_folder(g)
    if work:
        survey = work.with_name(f'{g.tid}_survey')
        for d, into in ((work / 'logs', 'logs'), (survey / 'logs', 'survey-logs')): texts.update({f'{into}/{p.name}': tail(p) for p in sorted(d.glob('*.log'))})
        if (survey / 'survey.md').is_file(): texts['survey.md'] = tail(survey / 'survey.md')
        texts.update({f'profile/{p.name}': p.read_text(encoding='utf-8', errors='replace') for p in sorted((work / 'profile' / g.tid).glob('*.tsv'))})
    if device_log: texts['device-log.txt'] = device_log[-TAIL:]
    dest = Path(dest); dest.mkdir(parents=True, exist_ok=True); out = dest / f'nx2kami-report-{g.tid}-{time.strftime("%Y%m%d-%H%M%S")}.zip'
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, t in texts.items(): z.writestr(n, clean(t))
    return out
