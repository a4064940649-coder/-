#!/usr/bin/env python3
"""S109 描述（不計入試驗、不選格）：訓練窗（訊號日 2016-02～2021-12）內，現行策略的交易依進場訊號「首次／連續」分組：
進場到出場報酬、對 0050 超額（同期間 0050 含息）、勝率、大贏家（訓練窗全部交易報酬前 5%）比例、損益合計；標準路徑＋20 條路徑。
另做名單層級（不論是否買到）：名單內每檔從訊號次日收盤到下一個訊號列次日收盤的一個月報酬、對 0050 超額。
只看訓練窗，驗證窗一個數字都不算。用法：python3 -I -B describe.py → describe.json"""
import sys, json, time, resource, math
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s109lib as L
t0 = time.time(); rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, U, RT = L.load()
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
TA, TB = lastb('2016-02-01'), lastb('2022-01-01')
bench = pd.Series(P.E50, index=P.IDX)


def grp(x, thr):
    if not len(x):
        return dict(n=0)
    return dict(n=int(len(x)), mean_ret=float(x['ret'].mean()), median_ret=float(x['ret'].median()), win=float((x['ret'] > 0).mean()),
                mean_ex=float(x['ex'].mean()), median_ex=float(x['ex'].median()), win_ex=float((x['ex'] > 0).mean()),
                big_share=float((x['ret'] >= thr).mean()), pnl_sum=float(x['pnl'].sum()), mean_hold_days=float(x['hold'].mean()))


def trades(S, cap):
    nav, lg, st = L.sim(P, S, U, cap=cap)
    x = lg[(lg['sig_date'] > TA) & (lg['sig_date'] <= TB)].copy()
    x['fresh'] = L.fresh_flag(x, S)
    b0 = bench.reindex(pd.DatetimeIndex(x['ent_date'])).to_numpy(); b1 = bench.reindex(pd.DatetimeIndex(x['exit_date'])).to_numpy()
    x['ex'] = x['ret'].to_numpy() - (b1 / b0 - 1)
    x['hold'] = (pd.DatetimeIndex(x['exit_date']) - pd.DatetimeIndex(x['ent_date'])).days
    return x


out = dict(window=[str(TA.date()), str(TB.date())])
PATHS = {}
for s in L.SHIFTS:
    S = L.signal(P, U, RT, s)
    for cap in L.CAPS:
        key = f'{int(cap/1e4)}萬|+{s}'
        x = trades(S, cap)
        thr = float(np.quantile(x['ret'], 0.95))
        PATHS[key] = dict(fresh=grp(x[x['fresh']], thr), cont=grp(x[~x['fresh']], thr), all=grp(x, thr), big_thr=thr)
        if key == '100萬|+0':
            out['std_path'] = PATHS[key]
            top = x.sort_values('ret', ascending=False).head(int(math.ceil(0.05 * len(x))))
            out['std_path_top5pct_trades'] = [dict(code=str(r.code), ent=str(r.ent_date.date()), ret=float(r.ret), fresh=bool(r.fresh)) for r in top.itertuples()]
            out['std_path_cont_trades'] = [dict(code=str(r.code), ent=str(r.ent_date.date()), ret=float(r.ret), ex=float(r.ex)) for r in x[~x['fresh']].itertuples()]
        if s == 0 and cap == 1e6:
            # 名單層級：一個月持有（訊號次日收盤 → 下一個訊號列次日收盤）
            rows = []
            info = S['info']
            for a, b in zip(info[:-1], info[1:]):
                k, k2 = a['k'], b['k']
                if not (TA < P.IDX[k] <= TB) or k2 + 1 >= P.T:
                    continue
                for j, fr in S['FR'][k].items():
                    g0, g1 = P.G[k + 1, j], P.G[k2 + 1, j]
                    if np.isfinite(g0) and np.isfinite(g1) and g0 > 0:
                        r = g1 / g0 - 1; rb = P.E50[k2 + 1] / P.E50[k + 1] - 1
                        rows.append(dict(fresh=fr, r=r, ex=r - rb))
            d = pd.DataFrame(rows)
            out['list_level_1m'] = {nm: dict(n=int(len(g)), mean=float(g['r'].mean()), median=float(g['r'].median()), mean_ex=float(g['ex'].mean()), median_ex=float(g['ex'].median()),
                                             win_ex=float((g['ex'] > 0).mean()), t_ex=float(g['ex'].mean() / g['ex'].std() * math.sqrt(len(g))))
                                    for nm, g in (('fresh', d[d['fresh']]), ('cont', d[~d['fresh']]))}
            dd = d['ex'][d['fresh']].mean() - d['ex'][~d['fresh']].mean()
            se = math.sqrt(d['ex'][d['fresh']].var() / d['fresh'].sum() + d['ex'][~d['fresh']].var() / (~d['fresh']).sum())
            out['list_level_1m']['fresh_minus_cont_mean_ex'] = dict(diff=float(dd), welch_t=float(dd / se))
keys = list(PATHS)
med = lambda g, f: float(np.median([PATHS[k][g][f] for k in keys]))
out['paths_median'] = {g: {f: med(g, f) for f in ('n', 'mean_ret', 'median_ret', 'win', 'mean_ex', 'median_ex', 'big_share', 'pnl_sum')} for g in ('fresh', 'cont', 'all')}
out['paths_fresh_minus_cont'] = {f: dict(median=float(np.median([PATHS[k]['fresh'][f] - PATHS[k]['cont'][f] for k in keys])),
                                         npos=int(sum(PATHS[k]['fresh'][f] > PATHS[k]['cont'][f] for k in keys))) for f in ('mean_ret', 'median_ret', 'win', 'mean_ex', 'median_ex', 'big_share')}
out['paths'] = PATHS
out['meta'] = dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=rss())
(HERE / 'describe.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps({k: out[k] for k in ('std_path', 'list_level_1m', 'paths_median', 'paths_fresh_minus_cont', 'meta')}, ensure_ascii=False, indent=0))
