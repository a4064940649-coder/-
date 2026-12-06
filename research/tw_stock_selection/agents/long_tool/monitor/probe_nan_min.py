# MON-07b：README 第 117 行說「2015-01-05 前 c.eq 是 NaN，min 會出 NaN 而報錯」——實測 Python 內建 min 的行為
import sys, json; from pathlib import Path
OUTD = Path(__file__).resolve().parent; sys.path.insert(0, str(OUTD.parent))
import numpy as np, longtool as T
print('python min(5.0, nan) =', min(5.0, float('nan')), '; min(nan, 5.0) =', min(float('nan'), 5.0))
P, U = T.panel(); cut2 = int(np.searchsorted(P.IDX.values, np.datetime64('2015-01-05')))
CAP = []
def sz(c):
    v = min(c.u, 0.12 * c.eq)
    CAP.append((c.t, c.u, v)); return v
out = {}
try:
    r = T.run(size=sz)
    pre = [(t, u, v) for t, u, v in CAP if t < cut2]
    out = dict(error=None, n_calls_pre=len(pre), pre_capped_never=all(v == u for t, u, v in pre), final=float(r.nav.iloc[-1]))
except Exception as e:
    out = dict(error=f'{type(e).__name__}: {e}')
b = T.run(size=lambda c: min(c.u, 0.12 * c.nav_hist[-1]))
out['nav_hist_version_final'] = float(b.nav.iloc[-1])
print(out); (OUTD / 'probe_nan_min.json').write_text(json.dumps(out, ensure_ascii=False))
