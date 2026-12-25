"""Every guest thread finds its own handle in its thread-local region (thread.c guest_thread_handle): SDK 22's locks take the owner's tag from there."""
import re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host_cc   # noqa: E402

HOST = Path(__file__).resolve().parents[1] / 'nxnative/dm/host'
DM_H = r'''
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#define die(...) abort()
extern pthread_key_t g_key18, g_keytls, g_keytlr, g_keygate;
#define dm_tsd_set(k, v) pthread_setspecific((k), (v))
#define dm_tsd_get(k) pthread_getspecific(k)
'''
MAIN = r'''
#include "dm.h"
#include <stdio.h>
pthread_key_t g_key18, g_keytls, g_keytlr, g_keygate;
void dm_gate(void) {}
void guest_thread_init(void); void guest_thread_handle(uint32_t);
static int held(const uint32_t *lock) { return (*lock & 0xbfffffffu) == *(uint32_t *)((uint8_t *)pthread_getspecific(g_keytlr) + 0x110); }   // SDK 22's IsLockedByCurrentThread
static uint32_t g_lock;
static void *run(void *a) {
    uint32_t h = (uint32_t)(uintptr_t)a; guest_thread_init(); int before = held(&g_lock); guest_thread_handle(h); uint32_t mine = h | 0x40000000u;
    uint8_t *r = pthread_getspecific(g_keytlr); int other = 0; for (int i = 0; i < 0x1f8; i++) other |= (i < 0x110 || i >= 0x114) && r[i];
    printf("%d %d %d %d\n", before, held(&g_lock), held(&mine), other); return NULL;
}
int main(void) {
    pthread_key_create(&g_key18, NULL); pthread_key_create(&g_keytls, NULL); pthread_key_create(&g_keytlr, NULL); pthread_key_create(&g_keygate, NULL);
    for (uintptr_t h = 0x1001; h < 0x1003; h++) { pthread_t t; pthread_create(&t, NULL, run, (void *)h); pthread_join(t, NULL); }
    return 0;
}
'''

class ThreadRegion(unittest.TestCase):
    @unittest.skipUnless(host_cc.posix(), 'needs a POSIX host C compiler')
    def test_a_free_lock_is_not_the_threads_own(self):
        with tempfile.TemporaryDirectory(prefix='nx2a_tlr_') as tmp:
            t = Path(tmp); (t / 'dm.h').write_text(DM_H); (t / 'main.c').write_text(MAIN); shutil.copy(HOST / 'thread.c', t)
            subprocess.run(['cc', '-std=gnu11', '-pthread', 'main.c', 'thread.c', '-o', 'tlr'], cwd=t, check=True, capture_output=True)
            out = subprocess.run([str(t / 'tlr')], check=True, capture_output=True, text=True).stdout
        self.assertEqual(out, '1 0 1 0\n' * 2)   # without the handle a free lock reads as held; with it only the thread's own lock does, and nothing else in the region changes

    def test_the_main_thread_and_every_other_get_it(self):
        self.assertRegex((HOST / 'main.c').read_text(encoding='utf-8'), r'svc_thread_main_init\(\);[^\n]*\n\s*guest_thread_handle\(hmain\);')
        body = re.search(r'static void \*thread_main\(void \*p\) \{.*?\n\}', (HOST / 'hle_thread.c').read_text(encoding='utf-8'), re.S)[0]
        self.assertRegex(body, r'(?s)guest_thread_init\(\); guest_thread_handle\(t->handle\);.*dm_thread_enter')

if __name__ == '__main__': unittest.main()
