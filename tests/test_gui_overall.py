# The bar of a whole build (gui/overall.py): porter's events say only which stage runs and how far it is; the typical length of each stage makes one number and a rough time left of them
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gui.overall import Overall   # noqa: E402

STAGES = ['build nx_extract', 'extract v0', 'extract v65536', 'rewrite', 'shader split', 'Vulkan shaders', 'host', 'APK', 'data pack', 'install']


class T(unittest.TestCase):
    def setUp(self): self.now = 0.0

    def make(self, *args): return Overall(['build', 'X', *args], clock=lambda: self.now)

    def stage(self, o, name, took=10):
        o.on_event(dict(ev='stage', k=1, n=9, name=name, step='')); self.now += took; o.on_event(dict(ev='stage_end', k=1, name=name, ok=True, elapsed=took))

    def test_it_only_grows_and_ends_near_the_whole(self):
        o = self.make('--install'); seen = [o.share()]
        for name in STAGES:
            o.on_event(dict(ev='stage', k=1, n=9, name=name, step='')); seen.append(o.share())
            for f in (.2, .9, .1, .99): self.now += 5; o.on_event(dict(ev='progress', name=name, frac=f, eta=5)); seen.append(o.share())   # a stage's own count starts again with each step
            o.on_event(dict(ev='stage_end', name=name, elapsed=20)); seen.append(o.share())
        self.assertEqual(seen, sorted(seen)); self.assertEqual(seen[0], 0); self.assertGreater(seen[-1], .99); self.assertLessEqual(seen[-1], 1)

    def test_a_stage_without_a_count_moves_with_the_clock_but_never_ends_by_itself(self):
        o = self.make(); o.on_event(dict(ev='stage', name='rewrite', step='')); a = o.share(); self.now += 30; b = o.share(); self.now += 10000; c = o.share()
        self.assertLess(a, b); self.assertLess(b, c); self.stage(o, 'shader split', 0); self.assertLess(c, o.share())

    def test_only_what_was_asked_for_is_waited_for(self):
        a, b = self.make(), self.make('--install', '--mod', '/m')
        for o in (a, b): self.stage(o, 'rewrite')
        self.assertGreater(a.share(), b.share())

    def test_a_stage_nobody_planned_is_added(self):
        o = self.make(); self.stage(o, 'build nx_extract'); x = o.share(); self.stage(o, 'GLSLC capture'); self.assertGreater(o.share(), x); self.stage(o, 'something new'); self.assertLess(o.share(), 1)

    def test_the_time_left_waits_for_a_basis_and_follows_this_computer(self):
        fast, slow = self.make(), self.make(); self.assertIsNone(fast.left())
        self.stage(fast, 'rewrite', 40); self.stage(slow, 'rewrite', 300)
        for o in (fast, slow): o.on_event(dict(ev='stage', name='Vulkan shaders', step=''))
        self.assertLess(fast.left(), slow.left())

    def test_a_reused_stage_does_not_promise_that_the_rest_is_as_fast(self):
        o = self.make(); self.now += 30
        for name in STAGES[:5]: self.stage(o, name, .1)
        self.assertAlmostEqual(o.speed(), 1)

    def test_the_count_of_the_running_stage_goes_into_the_time_left(self):
        o = self.make(); self.now += 30; o.on_event(dict(ev='stage', name='Vulkan shaders', step='')); o.on_event(dict(ev='progress', name='Vulkan shaders', frac=.1, eta=900)); self.assertGreater(o.left(), 900)

    def test_the_passes_over_the_shaders_share_their_stage(self):
        o = self.make(); o.on_event(dict(ev='stage', name='Vulkan shaders', step='')); seen = []
        for s in ('translating 73,496 shaders', 'checking 9,253 shaders', 'optimizing 9,253 vertex shaders', 'checking 61,305 shaders', 'finishing 73,512 shaders', 'compressing 73,512 shaders'):
            o.on_event(dict(ev='progress', name='Vulkan shaders', step=s, frac=.99)); seen.append(o.own)
        self.assertEqual(seen, sorted(seen)); self.assertLess(seen[0], .6); self.assertLess(seen[3], .76); self.assertGreater(seen[-1], .99)

    def test_an_install_alone_is_one_stage(self):
        o = Overall(['install', '/d'], clock=lambda: self.now); o.on_event(dict(ev='stage', name='install', step='')); o.on_event(dict(ev='progress', name='install', frac=.5)); self.assertAlmostEqual(o.share(), .5)


if __name__ == '__main__': unittest.main()
