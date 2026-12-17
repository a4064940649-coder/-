#!/usr/bin/env python3
"""S142 第 0 步（PREREG 之前）：引擎驗收（正式 E0 2019 起 48.86%）、公告名單快照覆蓋、事件數與時點、各格觸發數（訓練／驗證分開）。
不算任何事件策略的報酬。輸出 data_check.json。python3 -I -B data_check.py"""
import sys, json, time, resource
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s142lib as L
from s142lib import B, s10lib, stlib

H = Path(__file__).resolve().parent
t0 = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, UA, UT, RT = B.load()
S0 = s10lib.make_signal_s10(P, UT, RT, shift=0)
nav, lg, _ = L.sim(P, S0, UT)
D0, DE = P.IDX[P.t0], P.IDX[-1]; D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
acc = dict(since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE), n_closed=int((lg['why'] != 'open_end').sum()), n_all=int(len(lg)))
acc['ok'] = bool(abs(acc['since2019'] - L.TARGET['since2019']) < 1e-9 and acc['n_closed'] == L.TARGET['n_closed'] and acc['n_all'] == L.TARGET['n_all'])
assert acc['ok'], acc
del nav
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
TB = lastb('2022-01-01'); TBi = int(np.searchsorted(P.IDX.values, np.datetime64(TB)))
TA = lastb('2016-02-01'); TAi = int(np.searchsorted(P.IDX.values, np.datetime64(TA)))
EV = L.Events(P)
df = EV.df.copy()
df['year'] = pd.DatetimeIndex(P.IDX)[df['a'].to_numpy()].year
df['inpool'] = UT[df['a'].to_numpy() - 1, df['j'].to_numpy()]
out = dict(acceptance=acc, snapshots=dict(n=EV.n_snap, first_row=EV.t_first, first_date=str(P.IDX[EV.t_first].date()), off_calendar=EV.snap_off_cal[:20],
                                         n_off_calendar=len(EV.snap_off_cal), missing_trading_rows=[str(P.IDX[t].date()) for t in EV.missing_rows]),
           on_per_day_median=float(EV.ON[EV.t_first:].sum(1).mean()), on_in_pool_per_day_mean=float((EV.ON & UT)[EV.t_first:].sum(1).mean()),
           ent_raw=EV.n_ent_raw, events={})
for nm, (ev, cond) in (('ENT', ('ENT', 'all')), ('ENTSEC', ('ENT', 'all')), ('DN', ('ENT', 'drop')), ('RST', ('RST', 'all'))):
    z = df.loc[EV.select(ev, cond).index]
    if nm == 'ENTSEC':
        z = z[z['sec']]
    zp = z[z['inpool']]
    out['events'][nm] = dict(total=int(len(z)), in_pool=int(len(zp)), by_year_in_pool={int(k): int(v) for k, v in zp.groupby('year').size().items()},
                             train_in_pool=int(((zp['a'] > TAi) & (zp['a'] <= TBi)).sum()), valid_in_pool=int((zp['a'] > TBi).sum()),
                             n_stocks_in_pool=int(zp['j'].nunique()), per_day_in_pool_p90=float(zp.groupby('a').size().quantile(0.9)) if len(zp) else 0.0)
# 各買進格「可成交事件」數（池內、訊號列在範圍內），訓練／驗證
cnt = {}
for c in L.BUY:
    k, j, x = L.buy_rows(EV, c)
    ok = (k >= 1) & (k < P.T - 1)
    k, j = k[ok], j[ok]
    inp = UT[k, j]
    cnt[c] = dict(train=int((inp & (k + 1 > TAi) & (k + 1 <= TBi)).sum()), valid=int((inp & (k + 1 > TBi)).sum()))
out['buy_events_in_pool'] = cnt
av = {}
for c in L.AVOID:
    S2 = L.avoid_signal(P, UT, RT, EV, c, 0, S0=S0)
    if L.AVOID[c][1] == 'skip':
        rr = S2['rec']
        tr = [r for r in rr if r['month'] <= '2021-11']; va = [r for r in rr if r['month'] >= '2021-12']
        av[c] = dict(train_removed=sum(len(r['removed']) for r in tr), train_orig=sum(r['n'] for r in tr), valid_removed=sum(len(r['removed']) for r in va),
                     valid_orig=sum(r['n'] for r in va))
    else:                                                    # SURGE 正式主跑交易中，持有期間遇到 ENT 生效日的筆數（只數筆數）
        x = EV.select('ENT')
        E = np.zeros((P.T, P.N), bool); E[x['d'].to_numpy(), x['j'].to_numpy()] = True
        cmap = {str(cc): jj for jj, cc in enumerate(P.COLS)}
        n_tr = n_va = 0
        for r in lg.itertuples():
            jj = cmap[str(r.code)]; e = int(np.searchsorted(P.IDX.values, np.datetime64(r.ent_date))); xx = int(np.searchsorted(P.IDX.values, np.datetime64(r.exit_date)))
            if E[e:max(e, xx - 1), jj].any():
                if e <= TBi:
                    n_tr += 1
                else:
                    n_va += 1
        av[c] = dict(surge_trades_hit_train=n_tr, surge_trades_hit_valid=n_va, surge_trades_train=int((lg['ent_date'] <= TB).sum()), surge_trades_valid=int((lg['ent_date'] > TB).sum()))
    del S2
out['avoid_effect'] = av
out['examples'] = df.sample(10, random_state=1)[['ev', 'code', 'date', 'sec']].astype(str).values.tolist()
out['meta'] = dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=rss())
(H / 'data_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps({k: v for k, v in out.items() if k != 'examples'}, ensure_ascii=False, indent=1, default=str))
