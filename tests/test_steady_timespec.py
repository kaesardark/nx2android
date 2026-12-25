"""SDK 22's clock_gettime(CLOCK_MONOTONIC) takes the steady clock's timespec from the time service: the host answers it from the guest clock (hle_time.c)."""
import re, subprocess, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host_cc   # noqa: E402

SRC = Path(__file__).resolve().parents[1] / 'nxnative/dm/host/hle_time.c'
HEAD = r'''
#include <stdint.h>
#include <stdio.h>
#define HLE_FORCE(mangled, why, ret, cname, ...) ret cname(__VA_ARGS__)
static uint64_t g_ns; uint64_t guest_ns(void) { return g_ns; }
'''
MAIN = r'''
int main(void) {
    static const uint64_t at[] = {0, 999999999ull, 1000000000ull, 119058000001ull, 7300000000000000005ull};
    for (int i = 0; i < 5; i++) { int64_t t[2] = {-1, -1}; g_ns = at[i]; int r = h_time_SteadyTimespec(t); printf("%d %lld %lld\n", r, (long long)t[0], (long long)t[1]); }
    return 0;
}
'''

class SteadyTimespec(unittest.TestCase):
    @unittest.skipUnless(host_cc.posix(), 'needs a POSIX host C compiler')
    def test_it_succeeds_with_the_guest_clock(self):
        hook = re.search(r'HLE_FORCE\("_ZN2nn4time37GetStandardSteadyClockCurrentTimespecEP8timespec".*?\n\}\n', SRC.read_text(encoding='utf-8'), re.S)[0]
        with tempfile.TemporaryDirectory(prefix='nx2a_steady_') as tmp:
            t = Path(tmp); (t / 'main.c').write_text(HEAD + hook + MAIN)
            subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', 'main.c', '-o', 'steady'], cwd=t, check=True, capture_output=True)
            out = subprocess.run([str(t / 'steady')], check=True, capture_output=True, text=True).stdout
        self.assertEqual(out.split('\n')[:-1], ['0 0 0', '0 0 999999999', '0 1 0', '0 119 58000001', '0 7300000000 5'])

if __name__ == '__main__': unittest.main()
