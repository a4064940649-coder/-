#!/usr/bin/env python3
"""事後對帳（描述用，判定之後才寫，不影響任何判定）：初篩 t 3.12 與本研究差在哪裡。
用「已知實際 D0」、初篩濾網（D0−10 的券資比 ≥20%、融券 ≥300、ADV ≥1,000 萬），2016～2021 與 2022～2026，逐步換口徑：
 a 初篩口徑：D0−10 收盤 → D0 收盤，毛報酬 − 流動股等權
 b 同 a 但對 0050
 c 同 b 但出場改 D0+1 收盤
 d 同 c 但進場改 D0−10 開盤（本研究的 oracle 版毛報酬）
各扣初篩成本 0.785% 與本研究嚴成本約 1.05% 兩種。→ reconcile.json。python3 -I -B reconcile.py"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import s116lib as L

D = L.load_all(); dates = D['dates']
C, O, REF, ADV = D['C'], D['O'], D['REF'], D['ADV']
R = C / REF - 1
R[~np.isfinite(R) | (np.abs(R) > 0.105)] = 0.0
liq = ADV >= 1e7
ew = np.nanmean(np.where(liq, R, np.nan), axis=1)
e5 = pd.Series(D['E5']).pct_change().to_numpy()
rows = []
for c, s in D['run4'].items():
    j = int(D['col'][c])
    for i in s:
        k = i - 10
        if k < 21 or i + 1 >= len(dates):
            continue
        sb, mb, adv = D['SB'][k, j], D['MB'][k, j], ADV[k, j]
        if not (np.isfinite(sb) and np.isfinite(mb) and mb > 0 and sb >= 300 and sb / mb >= 0.2 and adv >= 1e7):
            continue
        if not (np.isfinite(O[k, j]) and np.isfinite(C[k, j])):
            continue
        rr = R[k + 1:i + 2, j]
        g0 = np.prod(1 + rr[:-1]) - 1; g1 = np.prod(1 + rr) - 1
        gopen = (C[k, j] / O[k, j]) * (1 + g1) - 1
        rows.append(dict(date=dates[k], yr=dates[k].year,
                         a=g0 - np.nansum(ew[k + 1:i + 1]), b=g0 - (np.prod(1 + e5[k + 1:i + 1]) - 1),
                         c=g1 - (np.prod(1 + e5[k + 1:i + 2]) - 1), d=gopen - (np.prod(1 + e5[k + 1:i + 2]) - 1)))
T = pd.DataFrame(rows); T['ym'] = T.date.dt.to_period('M')
out = {}
for lab, lo, hi in (('2016_2021', '2016-01-01', '2021-12-31'), ('2022_2026', '2022-01-01', '2026-10-31')):
    S = T[(T.date >= lo) & (T.date <= hi)]; o = dict(n=int(len(S)))
    for col in 'abcd':
        for cl, cost in (('prescreen_cost', 0.00785), ('strict_cost', 0.0105)):
            x = S[col] - cost; mm = x.groupby(S.ym).mean()
            o[f'{col}_{cl}'] = dict(mean=float(x.mean()), median=float(x.median()), t_month=L.tstat(mm))
    o['by_year_a_prescreen_cost'] = {int(y): float(g.a.mean() - 0.00785) for y, g in S.groupby('yr')}
    out[lab] = o
out['legend'] = __doc__
(H / 'reconcile.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
for k in ('2016_2021', '2022_2026'):
    print(k, out[k]['n'], {kk: (round(v['mean'], 4), v['t_month'] and round(v['t_month'], 2)) for kk, v in out[k].items() if isinstance(v, dict) and 'mean' in v})
    print(out[k]['by_year_a_prescreen_cost'])

# ---- 事後補充（描述用）：已知實際 D0 的參考版，6 格在驗證期的數字（嚴成本、逐筆模擬，同 s116lib.simulate oracle 模式）----
R4 = pd.DataFrame([(c, int(i)) for c, s in D['run4'].items() for i in s], columns=['code', 'i'])
Pz = L.predicted_events(D)
post = {}
for k, cc in L.CELLS.items():
    for lab, per in (('train', L.TRAIN), ('valid', L.VALID)):
        To, _ = L.gen_trades(D, Pz, cc['L'], cc['thr'], per, mode='oracle', R4=R4)
        so = L.summarize(To)
        post[f'{k}_{lab}'] = {kk: so[kk] for kk in ('n', 'mean_net', 'mean_gross', 'mean_excess_net', 'median_excess_net', 't_month', 't_year', 'drop_top5_mean_excess_net')}
        print(k, lab, post[f'{k}_{lab}'], flush=True)
out['oracle_all_cells_posthoc'] = dict(note='事後描述，不是事前登記的判定；已知實際 D0 在本機無法證明事前可得。', cells=post)
(H / 'reconcile.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
