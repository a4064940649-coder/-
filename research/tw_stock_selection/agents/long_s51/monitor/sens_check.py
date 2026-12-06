"""MON-15 敏感度（描述，不改判定）：v2 口徑 20 條全協定；成本 ×2 三格 20 條（訓練選擇）；V3 改用報酬率 ret 排名的禁買。
只用 longtool.py；不 import run_long_s51.py。"""
import sys, json, gc
from pathlib import Path
import numpy as np, pandas as pd
MON = Path(__file__).resolve().parent; D = MON.parent; AG = D.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T  # noqa: E402
P, U = T.panel()
PAR = {'S70_D10': {}, 'S70_D8': dict(sat_w=0.7, div=8), 'S80_D10': dict(sat_w=0.8, div=10), 'S100_D12': dict(sat_w=1.0, div=12)}
CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6); KEYS = [(c, s) for s in range(4) for c in CAPS]
def win(nav, a, b):
    lo = pd.Timestamp(a + '-01'); hi = pd.Timestamp(b + '-01') + pd.offsets.MonthEnd(0)
    w = nav[(nav.index >= lo) & (nav.index <= hi)]; pre = nav[nav.index < lo]
    s = pd.concat([pre.iloc[-1:], w]) if len(pre) else w
    return (s.iloc[-1] / s.iloc[0]) ** (245 / (len(s) - 1)) - 1, (s / s.cummax() - 1).min()
def bear(nav, a, b):
    s = nav[(nav.index >= a) & (nav.index <= b)]; return (s / s.cummax() - 1).min()
VB = {'2020H1': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2425': ('2024-07-01', '2025-04-30')}
def metrics(r):
    t, tdd = win(r.nav, '2008-01', '2018-12'); v, vdd = win(r.nav, '2019-01', '2026-10')
    return dict(train=t, tdd=tdd, valid=v, vdd=vdd, **{b: bear(r.nav, *ab) for b, ab in VB.items()})
def protocol(M, cells):
    o = {}
    cur = M['S70_D10']
    ct = np.median([cur[k]['train'] for k in KEYS]); ctdd = np.median([cur[k]['tdd'] for k in KEYS])
    for c in cells:
        x = M[c]
        pd_ = np.array([(x[k]['train'] - cur[k]['train']) * 100 for k in KEYS])
        pv = np.array([(x[k]['valid'] - cur[k]['valid']) * 100 for k in KEYS])
        o[c] = dict(train_med_minus=float(np.median([x[k]['train'] for k in KEYS]) - ct) * 100,
                    tdd_med_minus=float(np.median([x[k]['tdd'] for k in KEYS]) - ctdd) * 100,
                    T0_med=float(np.median(pd_)), T0_n025=int((pd_ >= 0.25).sum()),
                    V2=float(np.median(pv)), V1=int((pv > 0).sum()),
                    V4={b: float(np.median([(x[k][b] - cur[k][b]) * 100 for k in KEYS])) for b in VB})
    return o
out = {}
for tag, kw, cells in (('v2', dict(version='v2'), ['S70_D8', 'S80_D10', 'S100_D12']), ('x2', dict(cost='x2'), ['S70_D8', 'S80_D10', 'S100_D12'])):
    M = {}
    for c in ['S70_D10'] + cells:
        M[c] = {}
        for cap, s in KEYS:
            r = T.run(**PAR[c], shift=s, capital=cap, **kw); M[c][(cap, s)] = metrics(r); del r; gc.collect()
    out[tag] = protocol(M, cells)
    print(tag, json.dumps(out[tag], indent=1), flush=True)
# V3 變體：以 ret（報酬率）排名的最賺 5 筆
ban = {}; desc = {}
for c in ('S70_D10', 'S70_D8'):
    lg = T.run(**PAR[c]).trades_j
    x = lg[(lg['why'] != 'open_end') & (pd.to_datetime(lg['ent_date']) >= pd.Timestamp('2019-01-01'))].sort_values('ret', ascending=False).head(5)
    desc[c] = [[str(y.code), str(pd.Timestamp(y.ent_date).date()), str(pd.Timestamp(y.exit_date).date()), round(float(y.ret), 3)] for y in x.itertuples()]
    for y in x.itertuples():
        ban.setdefault(int(y.j), set()).add((int(y.ent_t), int(y.exit_t)))
def mk():
    return lambda c: [j for j in c.order if not any(a <= c.t <= b for a, b in ban.get(int(j), ()))]
vv = {}
for c in ('S70_D10', 'S70_D8'):
    vv[c] = {}
    for cap, s in KEYS:
        r = T.run(**PAR[c], shift=s, capital=cap, entry=mk()); vv[c][(cap, s)] = win(r.nav, '2019-01', '2026-10')[0]; del r; gc.collect()
d = np.array([(vv['S70_D8'][k] - vv['S70_D10'][k]) * 100 for k in KEYS])
out['V3_ret_ranked'] = dict(ban=desc, median=float(np.median(d)), n_pos=int((d > 0).sum()))
print(json.dumps(out['V3_ret_ranked'], ensure_ascii=False, indent=1))
(MON / 'sens_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float))
