#!/usr/bin/env python3
"""S154 事後補充（不在事前規格內，FINDINGS 內標明）：(1) 延伸淨值的夏普改用 benchlib 的日利率（2006～2007 bench_daily.csv 沒有 rf 欄）；
(2) 延伸淨值（整體 20 年窗）的有放回區塊抽樣，方法同 b_mc.py，種子 154200＋b；(3) 20 年窗逐年表與滾動 3／5 年。→ results_ext_posthoc.json"""
import sys, json, math
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; RS = HERE.parent.parent
sys.path.insert(0, str(RS / 'benchmark')); import benchlib as B
nv = pd.read_csv(HERE / 'nav_ext_2006_2026.csv.gz', parse_dates=['date']).set_index('date')
D = B.Data(start=nv.index[0]); rf = pd.Series(D.rf, index=D.IDX).reindex(nv.index); assert rf.notna().all()
cal_same = bool(D.IDX[D.t0:][D.IDX[D.t0:] <= nv.index[-1]].equals(nv.index))
d20 = nv.index[nv.index < pd.Timestamp('2006-10-23')][-1]
def blk(s):
    r = s.pct_change().dropna(); ex = r - rf.reindex(r.index); dd = s / s.cummax() - 1
    return dict(start=str(s.index[0].date()), cagr=float((s.iloc[-1] / s.iloc[0]) ** (365.25 / (s.index[-1] - s.index[0]).days) - 1), sharpe=float(ex.mean() / ex.std(ddof=1) * math.sqrt(252)), vol=float(r.std(ddof=1) * math.sqrt(252)), mdd=float(dd.min()))
OUT = dict(calendar_same_as_benchlib=cal_same, rate_last=D.rate_last, sharpe={})
for nm, a in (('full_2006-01-02', nv.index[0]), ('twenty_2006-10-20', d20)):
    OUT['sharpe'][nm] = {c: blk(nv[c].loc[a:]) for c in nv.columns}
S, E = nv['V_BRIDGE'].loc[d20:], nv['0050'].loc[d20:]
def boot(b, seed, NS=10000):
    rs = S.to_numpy()[1:] / S.to_numpy()[:-1] - 1; re = E.to_numpy()[1:] / E.to_numpy()[:-1] - 1; T = len(rs); yrs = (S.index[-1] - S.index[0]).days / 365.25
    nb = math.ceil(T / b); rng = np.random.default_rng(seed); off = np.arange(b)[None, None, :]; o = [[], [], [], []]
    for c0 in range(0, NS, 1000):
        ix = ((rng.integers(0, T, size=(1000, nb))[:, :, None] + off) % T).reshape(1000, -1)[:, :T]
        for k, r in ((0, rs), (2, re)):
            nav = np.cumprod(1 + r[ix], axis=1); o[k].append(nav[:, -1] ** (1 / yrs) - 1); o[k + 1].append((nav / np.maximum(np.maximum.accumulate(nav, axis=1), 1.0) - 1).min(axis=1))
    cs, ms, ce, me = map(np.concatenate, o); hist = float((S / S.cummax() - 1).min())
    return dict(block=b, seed=seed, T=T, hist_mdd=hist, mdd_p5_shallow=float(np.percentile(ms, 95)), mdd_median=float(np.median(ms)), mdd_p95_deep=float(np.percentile(ms, 5)),
                share_deeper_than_hist=float((ms < hist).mean()), share_deeper_40=float((ms < -0.4).mean()), share_deeper_50=float((ms < -0.5).mean()), share_deeper_60=float((ms < -0.6).mean()),
                cagr_p5_50_95=[float(x) for x in np.percentile(cs, (5, 50, 95))], share_cagr_below_0050=float((cs < ce).mean()), e0050_mdd_median=float(np.median(me)), e0050_mdd_p95_deep=float(np.percentile(me, 5)))
OUT['mc_twenty'] = {str(b): boot(b, 154200 + b) for b in (21, 63, 126)}
yl = []; ps, pe = S.iloc[0], E.iloc[0]
for y in sorted(set(S.index.year)):
    d = S.index[S.index.year == y][-1]; a, b = float(S[d] / ps - 1), float(E[d] / pe - 1); yl.append(dict(year=int(y), strat=a, e0050=b, win=bool(a > b))); ps, pe = S[d], E[d]
OUT['yearly_twenty'] = yl; OUT['wins_twenty'] = [int(sum(r['win'] for r in yl)), len(yl)]
def rolling(n):
    idx = S.index; days = np.array([(idx[i] - idx[i - n]).days for i in range(n, len(idx))])
    a = (S.to_numpy()[n:] / S.to_numpy()[:-n]) ** (365.25 / days) - 1; b = (E.to_numpy()[n:] / E.to_numpy()[:-n]) ** (365.25 / days) - 1; i = int(a.argmin())
    return dict(n_windows=int(len(a)), strat_min=float(a.min()), window=[str(idx[i].date()), str(idx[i + n].date())], e0050_same=float(b[i]), share_lag_0050=float((a < b).mean()), share_negative=float((a < 0).mean()))
OUT['rolling_twenty'] = {'3y_756d': rolling(756), '5y_1260d': rolling(1260)}
json.dump(OUT, open(HERE / 'results_ext_posthoc.json', 'w'), ensure_ascii=False, indent=1); print(json.dumps(OUT, ensure_ascii=False, indent=1)[:6000])
