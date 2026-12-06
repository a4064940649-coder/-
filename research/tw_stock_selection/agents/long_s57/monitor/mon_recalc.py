#!/usr/bin/env python3
"""MON-11 獨立重算（不 import 研究員程式）。python3 -I -B mon_recalc.py
從 nav_main.csv.gz / nav_paths_v3.csv.gz 重算分段年化(245日)、MDD(含段前一天)、Calmar、七段空頭、20 條配對判定；
與 results.json 比對；並與 long_base_v3 基底逐日比對。輸出 mon_recalc.json。"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent; D = H.parent; AG = D.parent
SEG = {'train': ('2008-01-01', '2018-12-31'), 'valid': ('2019-01-01', '2026-10-31'), 'p0815': ('2008-01-01', '2015-06-30'),
       'p1518': ('2015-07-01', '2018-12-31'), 'full': ('2008-01-01', '2026-10-31')}
RK = {'train': '訓練_2008-01～2018-12', 'valid': '驗證_2019-01～2026-10', 'p0815': '2008-01～2015-06', 'p1518': '2015-07～2018-12', 'full': '全期'}
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}


def seg(n, a, b):
    n = n.dropna(); a = pd.Timestamp(a); b = pd.Timestamp(b)
    inn = n[(n.index >= a) & (n.index <= b)]
    prev = n[n.index < a]
    s = pd.concat([prev.iloc[-1:], inn]) if len(prev) else inn
    k = len(s) - 1
    cagr = (s.iloc[-1] / s.iloc[0]) ** (245 / k) - 1
    mdd = float((s / s.cummax() - 1).min())
    return dict(CAGR=float(cagr), maxDD=mdd, calmar=float(cagr / abs(mdd)))


def bear(n):
    n = n.dropna()
    return {k: float((n.loc[a:b] / n.loc[a:b].cummax() - 1).min()) for k, (a, b) in BEARS.items()}


R = json.loads((D / 'results.json').read_text())
out = dict(main={}, paths={}, base={}, maxabs={})
nm = pd.read_csv(D / 'nav_main.csv.gz', index_col=0, parse_dates=True)
# 主跑：各口徑各格
worst_pp = 0.0; worst_c = 0.0
for col in nm.columns:
    if col == 'e0050':
        continue
    cf, c = col.split('|')
    rep = R['cells'][cf][c]['main']['report']
    o = {}
    for k, (a, b) in SEG.items():
        m = seg(nm[col], a, b)
        rr = rep['train_valid'][RK[k]] if k in ('train', 'valid') else rep['seg'][RK[k] if k != 'full' else '全期']
        dcagr = (m['CAGR'] - rr['CAGR']) * 100; dmdd = (m['maxDD'] - rr['maxDD']) * 100; dcal = m['calmar'] - rr['calmar']
        worst_pp = max(worst_pp, abs(dcagr), abs(dmdd)); worst_c = max(worst_c, abs(dcal))
        o[k] = dict(mine=m, diff_cagr_pp=dcagr, diff_mdd_pp=dmdd, diff_calmar=dcal)
    bm = bear(nm[col])
    o['bears'] = {k: dict(mine=v, diff_pp=(v - rep['bears'][k]['mdd']) * 100) for k, v in bm.items()}
    worst_pp = max(worst_pp, max(abs(x['diff_pp']) for x in o['bears'].values()))
    yr = nm[col].dropna().groupby(nm.index.year).last(); prev = nm[col].dropna().iloc[0]; yy = {}
    for y, v in yr.items():
        yy[int(y)] = float(v / prev - 1); prev = v
    o['yearly'] = yy
    out['main'][col] = o
out['maxabs']['main_pp'] = worst_pp; out['maxabs']['main_calmar'] = worst_c
# 主跑 D_MA2-CUR 逐年差
out['yearly_diff_DMA2_pp'] = {y: round((out['main']['v3_strict|D_MA2']['yearly'][y] - out['main']['v3_strict|CUR']['yearly'][y]) * 100, 2)
                              for y in out['main']['v3_strict|CUR']['yearly']}
# 基底逐日比對
for cf, fn in (('v3_strict', 'base_daily_v3.csv.gz'), ('v3_x2', 'base_daily_v3_x2.csv.gz'), ('v2_strict', 'base_daily_v2.csv.gz')):
    b = pd.read_csv(AG / 'long_base_v3' / fn, index_col=0, parse_dates=True)['navC']
    x = nm[f'{cf}|CUR']
    j = x.index.intersection(b.index)
    out['base'][cf] = dict(n=len(j), n_main=len(x.dropna()), n_base=len(b.dropna()), max_abs_diff=float((x.loc[j] - b.loc[j]).abs().max()),
                           max_rel=float(((x.loc[j] / b.loc[j]) - 1).abs().max()))
del nm
# 20 條路徑
npth = pd.read_csv(D / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
cells = sorted({c.split('|')[0] for c in npth.columns}); keys = [c.split('|', 1)[1] for c in npth.columns if c.startswith('CUR|')]
P = {c: {k: dict({s: seg(npth[f'{c}|{k}'], a, b) for s, (a, b) in SEG.items()}, bears=bear(npth[f'{c}|{k}'])) for k in keys} for c in cells}
del npth
wp = 0.0
for c in cells:
    for k in keys:
        rp = R['cells']['v3_strict'][c]['paths'][k]
        for s in SEG:
            wp = max(wp, abs(P[c][k][s]['CAGR'] - rp[RK[s]]['CAGR']) * 100, abs(P[c][k][s]['maxDD'] - rp[RK[s]]['maxDD']) * 100)
        for bb in BEARS:
            wp = max(wp, abs(P[c][k]['bears'][bb] - rp['bears'][bb]) * 100)
out['maxabs']['paths_pp'] = wp
J = {}
for c in cells:
    if c == 'CUR':
        continue
    J[c] = {}
    for s in ('train', 'valid', 'p0815', 'p1518'):
        dC = np.array([P[c][k][s]['calmar'] - P['CUR'][k][s]['calmar'] for k in keys])
        dR = np.array([(P[c][k][s]['CAGR'] - P['CUR'][k][s]['CAGR']) * 100 for k in keys])
        dD = np.array([(P[c][k][s]['maxDD'] - P['CUR'][k][s]['maxDD']) * 100 for k in keys])
        mC, nC, mR = float(np.median(dC)), int((dC > 1e-12).sum()), float(np.median(dR))
        lab = '較好' if (mC >= 0.10 and nC >= 15) else ('較差' if (mC <= -0.10 and nC <= 5) else '差不多')
        J[c][s] = dict(dC_med=round(mC, 4), n_pos=nC, dR_med_pp=round(mR, 3), dD_med_pp=round(float(np.median(dD)), 3), n_shallow=int((dD > 1e-9).sum()),
                       label=lab, clear=bool(lab == '較好' and mR >= -3))
    J[c]['bears'] = {}
    for bb in BEARS:
        d = np.array([(P[c][k]['bears'][bb] - P['CUR'][k]['bears'][bb]) * 100 for k in keys])
        J[c]['bears'][bb] = (round(float(np.median(d)), 2), int((d > 1e-9).sum()))
out['judge'] = J
out['median20'] = {c: {s: {m: round(float(np.median([P[c][k][s][m] for k in keys])), 5) for m in ('CAGR', 'maxDD', 'calmar')} for s in SEG} for c in cells}
out['median20_bears'] = {c: {bb: round(float(np.median([P[c][k]['bears'][bb] for k in keys])) * 100, 2) for bb in BEARS} for c in cells}
tr, va = J['D_MA2']['train'], J['D_MA2']['valid']
out['verdict'] = ('長期確認' if tr['clear'] and va['clear'] else ('長期不確認' if va['clear'] else '長期不支持：撤銷候選'))
(H / 'mon_recalc.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(dict(maxabs=out['maxabs'], base=out['base'], verdict=out['verdict'], DMA2=J['D_MA2'], WMA2=J['W_MA2']['valid'],
                      yd=out['yearly_diff_DMA2_pp']), ensure_ascii=False, indent=0))
for c in cells:
    print(c, {s: (round(out['median20'][c][s]['CAGR'] * 100, 2), round(out['median20'][c][s]['maxDD'] * 100, 2), round(out['median20'][c][s]['calmar'], 3)) for s in SEG}, out['median20_bears'][c])
m = out['main']
for c in cells:
    print('main', c, {s: (round(m['v3_strict|' + c][s]['mine']['CAGR'] * 100, 2), round(m['v3_strict|' + c][s]['mine']['maxDD'] * 100, 2), round(m['v3_strict|' + c][s]['mine']['calmar'], 3)) for s in SEG},
          {k: round(v['mine'] * 100, 2) for k, v in m['v3_strict|' + c]['bears'].items()})
