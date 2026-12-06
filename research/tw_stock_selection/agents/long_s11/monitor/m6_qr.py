# MON-28 m6：QR「三項沒同時成立」的來源（PX 全期主路徑 −0.07pp）——延長段 vs 2015-11 起（PX 與 XB 的 2015Q3、Q4 名單不同）
import pickle, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent.parent
sys.path.insert(0, str(AG / 'long_tool')); import longtool as T
P, U = T.panel(); bench = T.bench_nav(); BI = bench.index
NAV = pickle.load(open('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon28/navs.pkl', 'rb'))
def bounds(a, b):
    pa, pb = pd.Period(a, 'M'), pd.Period(b, 'M'); w = BI[(BI >= pa.to_timestamp()) & (BI <= pb.to_timestamp(how='end'))]; return BI[BI < w[0]][-1], w[-1]
def cagr(n, a, b):
    d0, d1 = bounds(a, b); s = n.loc[d0:d1]; return (s.iloc[-1] / s.iloc[0]) ** (245 / (len(s) - 1)) - 1
for ds in ('PX', 'XB'):
    n = NAV[(ds, 'QR', '100萬|+0')]
    for a, b in (('2014-05', '2015-10'), ('2015-11', '2026-10'), ('2014-05', '2026-10'), ('2015-11', '2016-12'), ('2017-01', '2026-10')):
        print(ds, 'QR main', a, b, round(cagr(n, a, b) * 100, 3), '0050', round(cagr(bench, a, b) * 100, 3), 'diff', round((cagr(n, a, b) - cagr(bench, a, b)) * 100, 3))
    ks = [k for (d, c, k) in NAV if d == ds and c == 'QR']
    v = np.array([cagr(NAV[(ds, 'QR', k)], '2019-01', '2026-10') for k in ks]); print(ds, 'QR VA 20-path median', round(np.median(v) * 100, 3), 'n>0050', int((v > cagr(bench, '2019-01', '2026-10')).sum()))
