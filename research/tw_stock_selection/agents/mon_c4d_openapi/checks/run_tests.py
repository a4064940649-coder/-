import sys, os, socket, unittest
R = sys.argv[1]
T = os.path.join(R, 'agents/c4d/tools'); O = os.path.join(R, 'agents/oddlot_openapi')
sys.path[:0] = [T, O]
def _deny(*a, **k): raise OSError('MON: network denied in audit test run')
socket.socket.connect = _deny; socket.create_connection = _deny
import oddlot_snap
oddlot_snap.UPSTREAM_CLONE = '/nonexistent/mon_no_raw_clone'   # MON：不碰 raw/ 下的 git clone
mods = ['test_c4d_disp_openapi', 'test_c4d_disp_verify_openapi', 'test_oddlot_snap',
        'test_c4d_disp', 'test_c4d_archive', 'test_c4d_list', 'test_c4d_e50']
tot = {}
allres = unittest.TestResult()
for m in mods:
    suite = unittest.defaultTestLoader.loadTestsFromName(m)
    r = unittest.TextTestRunner(stream=open(os.devnull, 'w'), verbosity=0).run(suite)
    tot[m] = (r.testsRun, len(r.failures), len(r.errors), len(r.skipped))
    for t, tb in r.failures + r.errors: print('FAIL', t, tb[-800:])
    for t, why in r.skipped: print('SKIP', t, why)
for m, v in tot.items(): print(m, 'run %d fail %d err %d skip %d' % v)
print('TOTAL run', sum(v[0] for v in tot.values()), 'fail', sum(v[1] for v in tot.values()), 'err', sum(v[2] for v in tot.values()), 'skip', sum(v[3] for v in tot.values()))
