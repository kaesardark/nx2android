# What a running build shows whatever tab started it: the bar of the whole build (gui/overall.py) with the time gone and roughly left, and the log's own lines about its stages. porter says
# little during a long stage, so each stage's start, steps and end go into the log, and every BEAT seconds how far it is
import re
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLabel, QProgressBar, QVBoxLayout, QWidget

from gui.common import hms, size
from gui.i18n import number, stage, step, tr
from gui.overall import Overall

BEAT = 30


def counted(ev):   # an event's count as text, '' without one
    done, total, of = ev.get('done'), ev.get('total'), size if ev.get('unit') == 'B' else number
    return tr('{done} of {total}', done=of(done), total=of(total)) if total and done is not None else ''


class BuildView(QWidget):
    def __init__(self, write, clock=time.time):   # write: puts a line into the tab's log
        super().__init__(); self.write, self.clock, self.name, self.all, self.cur = write, clock, '', None, None
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(5); self.text = QLabel(''); self.text.setWordWrap(True); self.bar = QProgressBar(); self.bar.setRange(0, 1000); self.bar.setTextVisible(False); self.bar.setFixedHeight(12)
        self.bar.setAccessibleName(tr('The whole build')); v.addWidget(self.text); v.addWidget(self.bar); self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.setVisible(False)

    def start(self, args, name=''):
        self.name, self.all, self.cur, self.t0 = name, Overall(args, self.clock), None, self.clock(); self.setVisible(True); self.timer.start(1000); self.draw()

    def stop(self): self.timer.stop(); self.cur = None; self.setVisible(False)

    def note(self, text): self.beat = self.clock(); self.write(f'[{time.strftime("%H:%M:%S", time.localtime(self.clock()))}] {text}')

    def on_event(self, ev):
        if not self.all: return
        self.all.on_event(ev); e = ev.get('ev')
        if e == 'stage':
            self.cur, self.since, self.seen, self.last = stage(ev.get('name', '')), self.clock(), '', {}
            n = f'[{ev["k"]}/{ev["n"]}] ' if ev.get('n', 0) > 1 else ''; self.note(f'{n}{self.cur}…'); self.stepped(ev.get('step'))
        elif e == 'step': self.last = {}; self.stepped(ev.get('step'))
        elif e == 'progress': self.last = ev
        elif e == 'stage_end' and self.cur:
            took = hms(ev.get('elapsed')); s = ev.get('summary')
            self.note((tr('{stage}: done in {time}', stage=self.cur, time=took) if ev.get('ok', True) else tr('{stage}: failed after {time}', stage=self.cur, time=took)) + (f' ({s})' if s else '')); self.cur = None
        elif e == 'say': self.beat = self.clock()
        self.draw()

    def stepped(self, s):   # a step that differs from the last one only in its numbers is not a new line
        shape = re.sub(r'\d[\d,.]*', '#', s or '')
        if s and shape != self.seen: self.seen = shape; self.note(f'    {step(s) or s}')

    def tick(self):
        if self.cur and self.clock() - self.beat >= BEAT:
            self.note(f'    {self.cur}: ' + ', '.join(filter(None, (counted(self.last), tr('{time} so far', time=hms(self.clock() - self.since))))))
        self.draw()

    def draw(self):
        share, left = self.all.share(), self.all.left(); self.bar.setValue(int(share * 1000))
        parts = [f'{int(share * 100)} %', tr('{time} so far', time=hms(self.clock() - self.t0))]
        if left is not None: parts.append(tr('about {n} min left', n=round(left / 60)) if left >= 90 else tr('about a minute left'))
        self.text.setText((f'{self.name}: ' if self.name else '') + ', '.join(parts))
