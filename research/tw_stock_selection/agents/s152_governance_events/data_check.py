#!/usr/bin/env python3
"""S152 第 0 步（PREREG 之前）：引擎驗收（正式 E0 2019 起 48.86%、381／389 筆）、事件數與時點、各格觸發數。不算任何事件策略或事件分組的報酬。
輸出 data_check.json。python3 -I -B data_check.py"""
import sys, json, time, resource
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s152lib as L
from s152lib import B, s10lib, stlib

H = Path(__file__).resolve().parent
t0 = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, UA, UT, RT = B.load()
UL = L.loose_pool(P, UA)
S0 = s10lib.make_signal_s10(P, UT, RT, shift=0)
nav, lg, _ = L.sim(P, S0, UT)
D0, DE = P.IDX[P.t0], P.IDX[-1]; D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
acc = dict(since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE), n_closed=int((lg['why'] != 'open_end').sum()), n_all=int(len(lg)))
acc['ok'] = bool(abs(acc['since2019'] - L.TARGET['since2019']) < 1e-9 and acc['n_closed'] == L.TARGET['n_closed'] and acc['n_all'] == L.TARGET['n_all'])
assert acc['ok'], acc
EV = L.Events(P)
idx = pd.DatetimeIndex(P.IDX)
lastb = lambda d: int(np.flatnonzero(idx < pd.Timestamp(d))[-1])
TAi, TBi = lastb('2016-02-01'), lastb('2022-01-01')
per = lambda k: np.where(k <= TAi, 'pre', np.where(k <= TBi, 'train', 'valid'))
out = dict(acceptance=acc, pool_sizes=dict(UA_mean=float(UA[TAi:].sum(1).mean()), UL_mean=float(UL[TAi:].sum(1).mean())))
# ---- 解除事件
fd = EV.fd.copy()
d, j = fd['d'].to_numpy(), fd['j'].to_numpy()
fd['year'] = idx[d].year; fd['per'] = per(d)
fd['U'] = UA[d, j]; fd['L'] = UL[d, j]
fd['v60_wan'] = P.V60s[d, j].astype(float) / 1e4; fd['close'] = P.C[d, j]
nxt = np.minimum(d + 5, P.T - 1)
fd['relist5'] = [bool(EV.ON[a + 1:b + 1, jj].any()) for a, b, jj in zip(d, nxt, j)]      # 只作資料品質診斷（名單缺日造成的假解除），不進訊號
o = dict(list_days={k: len(v) for k, v in EV.list_days.items()}, panel_days=int(P.T), total=int(len(fd)), by_market=fd['mkt'].value_counts().to_dict(),
         days_on_quantiles={q: float(fd['days_on'].quantile(q)) for q in (0.1, 0.25, 0.5, 0.75, 0.9)}, days_on_le5=int((fd['days_on'] <= 5).sum()),
         relist_within5=int(fd['relist5'].sum()), v60_wan_quantiles={q: float(fd['v60_wan'].quantile(q)) for q in (0.1, 0.25, 0.5, 0.75, 0.9)},
         close_quantiles={q: float(fd['close'].quantile(q)) for q in (0.1, 0.25, 0.5, 0.75, 0.9)})
for pool in ('all', 'U', 'L'):
    z = fd if pool == 'all' else fd[fd[pool]]
    o[f'pool_{pool}'] = dict(n=int(len(z)), by_period=z['per'].value_counts().to_dict(), by_year={int(k): int(v) for k, v in z.groupby('year').size().items()},
                             n_stocks=int(z['j'].nunique()), tpex_frac=float((z['mkt'] == 'tpex').mean()) if len(z) else None)
out['fd_release'] = o
out['fd_examples'] = fd.sample(min(12, len(fd)), random_state=1)[['stock_id', 'date', 'mkt', 'days_on', 'U', 'L', 'v60_wan', 'close']].astype(str).values.tolist()
# ---- 董事長變更
ch = EV.chair.copy()
a, j = ch['a'].to_numpy(), ch['j'].to_numpy()
ch['year'] = idx[a].year; ch['per'] = per(a - 1); ch['U'] = UA[a - 1, j]; ch['twse'] = P.MK[a - 1, j] == 1; ch['month'] = idx[a].month
o = dict(n_off_calendar=EV.n_off_calendar)
for nm, z in (('CHALL', ch), ('CHX', ch[ch['chx']])):
    zu = z[z['U']]
    o[nm] = dict(total=int(len(z)), in_pool=int(len(zu)), in_pool_by_period=zu['per'].value_counts().to_dict(), in_pool_by_year={int(k): int(v) for k, v in zu.groupby('year').size().items()},
                 in_pool_by_month={int(k): int(v) for k, v in zu.groupby('month').size().items()}, twse_frac_in_pool=float(zu['twse'].mean()), after_election=int(z['after_election'].sum()))
out['chairman'] = o
out['chx_examples'] = ch[ch['chx']].sample(15, random_state=1)[['stock_id', 'date', 'time', 'subject']].astype(str).values.tolist()
out['chall_not_chx_examples'] = ch[~ch['chx']].sample(10, random_state=1)[['stock_id', 'date', 'time', 'subject', 'after_election']].astype(str).values.tolist()
# ---- 避開格對 SURGE 名單的影響（只數筆數）
av = {}
for c in L.AVOID:
    S2 = L.avoid_signal(P, UT, RT, EV, c, 0, S0=S0)
    if L.AVOID[c][1] == 'skip':
        rr = S2['rec']
        tr = [r for r in rr if r['month'] <= '2021-11']; va = [r for r in rr if r['month'] >= '2021-12']
        av[c] = dict(train_list_removed=sum(len(r['removed']) for r in tr), train_list_orig=sum(r['n'] for r in tr), valid_list_removed=sum(len(r['removed']) for r in va),
                     valid_list_orig=sum(r['n'] for r in va), months_changed_train=sum(1 for r in tr if r['removed']))
    else:
        av[c] = dict(n_flag_cells_added=int((S2['X'] & ~S0['X']).sum()))
        held = 0; heldv = 0
        x = EV.chair_sel(L.AVOID[c][0])
        E = set(zip(x['a'].tolist(), x['j'].tolist()))
        ci = {str(cc): jj for jj, cc in enumerate(P.COLS)}
        for r in lg.itertuples():
            jj = ci[str(r.code)]; ea = int(np.searchsorted(idx.values, np.datetime64(r.ent_date))); xa = int(np.searchsorted(idx.values, np.datetime64(r.exit_date)))
            hit = any((t, jj) in E for t in range(ea + 1, xa))
            if hit and r.ent_date > idx[TAi] and r.ent_date <= idx[TBi]:
                held += 1
            elif hit and r.ent_date > idx[TBi]:
                heldv += 1
        av[c].update(train_surge_trades_with_event_while_held=held, valid_surge_trades_with_event_while_held=heldv)
    del S2
out['avoid_effect'] = av
out['surge_trades'] = dict(train=int(((lg['ent_date'] > idx[TAi]) & (lg['ent_date'] <= idx[TBi])).sum()), valid=int((lg['ent_date'] > idx[TBi]).sum()))
out['meta'] = dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=rss())
(H / 'data_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
