# How far a whole build has come: one share and a rough time left, made of porter's events (gui/runner.py). An event tells the stage and the count within it; how long the stages take beside each
# other is TYPICAL. The time left also follows how fast this computer did the stages so far. No Qt here: the tabs draw it
import re
import time

# seconds each took in a build of a 7 GB game with 19,000 shaders on a laptop (2025), rounded; the stages a game may need besides are guesses. In the order they run
TYPICAL = {'copy the game to this computer': 120, 'build nx_extract': 10, 'extract DLC': 5, 'decompress NSZ / XCZ': 60, 'extract': 15, 'extract system data': 5, '60 fps': 3, 'mods': 5, 'rewrite': 75,
           'GLSLC capture': 120, 'UE legacy decode': 90, 'UE shader decode': 60, 'TT archive shaders': 30, 'shader split': 15, 'Vulkan shaders': 200, 'host': 35, 'APK': 3, 'data pack': 10, 'install': 45}
ALWAYS = ('build nx_extract', 'extract', 'rewrite', 'shader split', 'Vulkan shaders', 'host', 'APK', 'data pack')
ASKED = {'--mod': 'mods', '--fps60': '60 fps', '--install': 'install'}
SHADERS = {'translating': (0, .6), 'checking': (.6, .15), 'optimizing': (.65, .1), 'finishing': (.75, .2), 'compressing': (.95, .05)}   # 'Vulkan shaders' goes over the shaders several times: where each pass starts and its share
OTHER, BASIS = 30, 20   # a stage not listed; seconds before a time left is worth showing


def kind(name): return name if name in TYPICAL else 'extract' if re.fullmatch(r'extract .*', name) else name


class Overall:
    def __init__(self, args, clock=time.time):
        want = {'install'} if args[0] == 'install' else {*ALWAYS, *(s for a, s in ASKED.items() if a in args)}
        self.clock, self.t0, self.ahead = clock, clock(), [s for s in TYPICAL if s in want]
        self.past = self.did = self.took = self.top = 0   # typical seconds of the finished stages; of those that really ran, and the time they took; the share shown last
        self.cur, self.since, self.own, self.eta = None, 0, 0, None

    def on_event(self, ev):
        e = ev.get('ev')
        if e == 'stage':
            self._end(None); self.cur, self.since, self.own, self.eta = kind(ev.get('name', '')), self.clock(), 0, None
            if self.cur in self.ahead: self.ahead = self.ahead[self.ahead.index(self.cur) + 1:]   # those before it are not coming
        elif e == 'step': self.eta = None
        elif e == 'progress' and ev.get('frac') is not None:
            at, width = SHADERS.get((ev.get('step') or '').split(' ')[0], (0, .6)) if self.cur == 'Vulkan shaders' else (0, 1)
            self.own = max(self.own, at + width * ev['frac']); self.eta = ev.get('eta')
        elif e == 'stage_end': self._end(ev.get('elapsed') or 0)

    def _end(self, took):
        if self.cur is None: return
        w = TYPICAL.get(self.cur, OTHER); self.past += w
        if took and took >= 2: self.did += w; self.took += min(took, 2 * w)   # a stage reused from the last build says nothing about the speed, and one long for this game (a big main) little about the others
        self.cur = None

    def speed(self): return min(max((self.took + 60) / (self.did + 60), .5), 6)   # this computer and game beside TYPICAL; one short stage does not decide it

    def _now(self):   # (typical seconds of the running stage, the share of it that is done)
        if self.cur is None: return 0, 0
        w = TYPICAL.get(self.cur, OTHER); return w, self.own or min(.9, (self.clock() - self.since) / (w * self.speed()))

    def share(self):
        w, own = self._now(); self.own = own if self.own else 0; whole = self.past + w + sum(TYPICAL[s] for s in self.ahead)
        self.top = max(self.top, (self.past + w * own) / whole if whole else 0); return self.top

    def left(self):   # seconds, or None while there is nothing to go by
        if self.clock() - self.t0 < BASIS: return None
        w, own = self._now(); rest = w * (1 - own) * self.speed()
        return max(rest, self.eta or 0) + self.speed() * sum(TYPICAL[s] for s in self.ahead)
