#!/usr/bin/env python3
"""MON-13 LONG-S30 檢查 C1／C2：只讀 nav 檔、results.json、long_base_v3 基底、s75 v3 公布淨值；不 import 研究員程式。python3 -I -B c2_nav.py"""
import json, math
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent.parent
AG = H.parent
ANN = 245
nm = pd.read_csv(H / 'nav_main.csv.gz', index_col=0, parse_dates=True)
npth = pd.read_csv(H / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
R = json.load(open(H / 'results.json', encoding='utf-8'))
out = {}

# ---------------- C1 基底重現
def base(f):
    return pd.read_csv(AG / 'long_base_v3' / f, index_col=0, parse_dates=True)
c1 = {}
for col, f in (('v3_strict|CUR', 'base_daily_v3.csv.gz'), ('v3_x2|CUR', 'base_daily_v3_x2.csv.gz'), ('v2_strict|CUR', 'base_daily_v2.csv.gz')):
    b = base(f)['navC']
    d = (nm[col].round(2) - b.round(2)).abs()
    c1[col] = dict(file=f, n=int(len(d)), same_index=bool(nm.index.equals(b.index)), n_diff_cent=int((d > 0.0).sum()), max_abs=float((nm[col] - b).abs().max()))
pub = pd.read_csv(AG / 's75_continuous_2008_2026' / 'v3_2026-11-25_limit7' / 'nav_2008_2026_v3.csv.gz', index_col=0, parse_dates=True)
for col, pc in (('v3_MASK|CUR', 'V_MASK'), ('v3_strict|CUR', 'V_BRIDGE')):
    p = pub[pc].reindex(nm.index)
    d = (nm[col].round(2) - p.round(2)).abs()
    c1[col + ' vs s75 ' + pc] = dict(n=int(p.notna().sum()), n_diff_cent=int((d > 0).sum()), max_abs=float((nm[col] - p).abs().max()))
d = (npth['CUR|100萬|+0'] - nm['v3_strict|CUR']).abs().max()
c1['paths CUR|100萬|+0 vs main'] = float(d)
out['C1'] = c1

# ---------------- C2 自己算
def bounds(idx, a, b):
    pa = pd.Period(a, 'M').to_timestamp(); pb = pd.Period(b, 'M').to_timestamp(how='end')
    pre = idx[idx < pa]
    d0 = pre[-1] if len(pre) else idx[0]
    d1 = idx[idx <= pb][-1]
    return d0, d1


def seg(s, a, b):
    s = s.dropna()
    d0, d1 = bounds(s.index, a, b)
    x = s.loc[d0:d1]
    r = x.pct_change().iloc[1:]
    n = len(r)
    cagr = float((1 + r).prod() ** (ANN / n) - 1)
    yrs = (x.index[-1] - x.index[0]).days / 365.25
    cal = float((x.iloc[-1] / x.iloc[0]) ** (1 / yrs) - 1)
    mdd = float((x / x.cummax() - 1).min())
    sh = float(r.mean() / r.std(ddof=1) * math.sqrt(ANN))
    return dict(CAGR=cagr, CAGR_cal=cal, maxDD=mdd, sharpe=sh)


BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}


def bears(s):
    o = {}
    for k, (a, b) in BEARS.items():
        x = s.loc[a:b].dropna()
        o[k] = float((x / x.cummax() - 1).min())
    return o


SEG = {'2008-01～2015-06': ('2008-01', '2015-06'), '2015-07～2018-12': ('2015-07', '2018-12'), '2019-01～2026-10': ('2019-01', '2026-10'),
       '全期': ('2008-01', '2026-10'), '訓練': ('2008-01', '2018-12'), '驗證': ('2019-01', '2026-10')}
mine = {}
maxdiff = 0.0
cmp = []
for cf in ('v3_strict', 'v3_x2', 'v2_strict', 'v3_MASK', 'v3_strict_AMT'):
    for cell in ('CUR', 'LOWB'):
        col = f'{cf}|{cell}'
        if col not in nm:
            continue
        s = nm[col]
        m = {k: seg(s, a, b) for k, (a, b) in SEG.items()}
        m['bears'] = bears(s)
        mine[col] = m
        rep = R['reports'][cf][cell]
        for k in ('2008-01～2015-06', '2015-07～2018-12', '2019-01～2026-10', '全期'):
            for q in ('CAGR', 'CAGR_cal', 'maxDD'):
                dd = abs(m[k][q] - rep['seg'][k][q]) * 100; maxdiff = max(maxdiff, dd); cmp.append((col, k, q, round(m[k][q] * 100, 2), round(rep['seg'][k][q] * 100, 2)))
        for k, k2 in (('訓練', '訓練_2008-01～2018-12'), ('驗證', '驗證_2019-01～2026-10')):
            for q in ('CAGR', 'maxDD'):
                dd = abs(m[k][q] - rep['train_valid'][k2][q]) * 100; maxdiff = max(maxdiff, dd); cmp.append((col, k, q, round(m[k][q] * 100, 2), round(rep['train_valid'][k2][q] * 100, 2)))
        for k in BEARS:
            dd = abs(m['bears'][k] - rep['bears'][k]['mdd']) * 100; maxdiff = max(maxdiff, dd); cmp.append((col, k, 'bear', round(m['bears'][k] * 100, 2), round(rep['bears'][k]['mdd'] * 100, 2)))
out['C2_main_maxdiff_pp'] = maxdiff
out['C2_main_v3'] = {c: {k: (v if k == 'bears' else {q: round(x * 100, 2) for q, x in v.items() if q != 'sharpe'}) for k, v in mine[c].items()} for c in ('v3_strict|CUR', 'v3_strict|LOWB')}
out['C2_main_v3']['v3_strict|LOWB']['bears'] = {k: round(v * 100, 2) for k, v in mine['v3_strict|LOWB']['bears'].items()}
out['C2_main_v3']['v3_strict|CUR']['bears'] = {k: round(v * 100, 2) for k, v in mine['v3_strict|CUR']['bears'].items()}

# 20 條路徑判定（T1、T2、T4、V1、V2、V4；T3／V3 需禁買重跑，只核 results 內數字一致）
keys = sorted({c.split('|', 1)[1] for c in npth.columns})
med = lambda v: float(np.median(v))
P = {}
for k in keys:
    c, l = npth['CUR|' + k], npth['LOWB|' + k]
    P[k] = dict(c={s: seg(c, a, b) for s, (a, b) in SEG.items()}, l={s: seg(l, a, b) for s, (a, b) in SEG.items()}, cb=bears(c), lb=bears(l))
J = {}
for s in ('訓練', '驗證', '2008-01～2015-06', '2015-07～2018-12', '全期'):
    dd = [(P[k]['l'][s]['maxDD'] - P[k]['c'][s]['maxDD']) * 100 for k in keys]
    dc = [(P[k]['l'][s]['CAGR'] - P[k]['c'][s]['CAGR']) * 100 for k in keys]
    J[s] = dict(dd_med=round(med(dd), 2), dd_min=round(min(dd), 2), dd_max=round(max(dd), 2), n_dd05=int(sum(x >= 0.5 for x in dd)),
                dc_med=round(med(dc), 2), dc_min=round(min(dc), 2), dc_max=round(max(dc), 2), n_dc_pos=int(sum(x > 0 for x in dc)))
JB = {}
for b in BEARS:
    x = [(P[k]['lb'][b] - P[k]['cb'][b]) * 100 for k in keys]
    JB[b] = dict(med=round(med(x), 2), n_pos=int(sum(v > 0 for v in x)))
tests = dict(T1=J['訓練']['n_dd05'] >= 15, T2=J['訓練']['dc_med'] >= -1, T4=all(JB[b]['med'] >= 0.5 for b in ('2008', '2011', '2015', '2018')),
             V1=J['驗證']['n_dd05'] >= 15, V2=J['驗證']['dc_med'] >= -2, V4=all(JB[b]['med'] >= 0.5 for b in ('2020上半', '2022', '2024-07～2025-04')))
ban = R['judge']['v3_strict']['ban']
tests['T3'] = ban['訓練_2008-01～2018-12']['dc_median'] >= -2; tests['V3'] = ban['驗證_2019-01～2026-10']['dc_median'] >= -2
# T3/V3 由 results 內各路徑的 CAGR 重算中位數（核對內部一致）
bp = R['ban']['v3_strict']
T3chk = {s: round(med([(bp[s]['paths']['LOWB'][k]['CAGR'] - bp[s]['paths']['CUR'][k]['CAGR']) * 100 for k in keys]), 2) for s in bp}
tr_ok = tests['T1'] and tests['T2'] and tests['T3'] and tests['T4']; va_ok = tests['V1'] and tests['V2'] and tests['V3'] and tests['V4']
out['C2_paths'] = dict(n_paths=len(keys), seg=J, bears=JB, tests=tests, ban_median_from_results=T3chk,
                       verdict='長期通過' if tr_ok and va_ok else ('只在訓練段成立' if tr_ok else ('只在驗證段成立' if va_ok else '長期不通過')))
# 與 results judge 比對
rj = R['judge']['v3_strict']['seg']
out['C2_paths_vs_results'] = {s: dict(dd_med=round(rj[s2]['dd_median'], 2), dc_med=round(rj[s2]['dc_median'], 2), n_dd05=rj[s2]['n_dd_ge05'])
                              for s, s2 in (('訓練', '訓練_2008-01～2018-12'), ('驗證', '驗證_2019-01～2026-10'))}

# 組合單獨與原研究期間對帳、CAPM β
e50 = base('base_daily_v3.csv.gz')['e50C']
bk = nm['LOWB_basket_v3cost']
o16 = bk.loc['2016-01-29':]
yrs = (o16.index[-1] - o16.index[0]).days / 365.25
x22 = bk.loc['2022']
def beta(n, b, drop0=True):
    rx = n.pct_change(); ry = b.reindex(n.index).pct_change()
    ok = rx.notna() & ry.notna()
    if drop0:
        ok &= ry != 0
    X, Y = ry[ok].to_numpy(), rx[ok].to_numpy()
    return float(np.cov(X, Y)[0, 1] / np.var(X, ddof=1)), int(ok.sum())
out['basket'] = dict(orig_cagr_cal=round(float((o16.iloc[-1] / o16.iloc[0]) ** (1 / yrs) - 1) * 100, 2), orig_mdd=round(float((o16 / o16.cummax() - 1).min()) * 100, 2),
                     orig_beta=beta(o16, e50), seg2022=round(float((x22 / x22.cummax() - 1).min()) * 100, 2),
                     full=dict((q, round(v * 100, 2)) for q, v in seg(bk, '2008-01', '2026-10').items() if q != 'sharpe'),
                     train=round(seg(bk, '2008-01', '2018-12')['CAGR'] * 100, 2), valid=round(seg(bk, '2019-01', '2026-10')['CAGR'] * 100, 2),
                     bears={k: round(v * 100, 2) for k, v in bears(bk).items()},
                     full_x2=round(seg(nm['LOWB_basket_x2cost'], '2008-01', '2026-10')['CAGR'] * 100, 2))
o16e = e50.loc['2016-01-29':]
out['e50_orig'] = dict(cagr_cal=round(float((o16e.iloc[-1] / o16e.iloc[0]) ** (365.25 / (o16e.index[-1] - o16e.index[0]).days) - 1) * 100, 2),
                       mdd=round(float((o16e / o16e.cummax() - 1).min()) * 100, 2))
out['capm'] = {c: dict(full=beta(nm[c], e50), full_keep0=beta(nm[c], e50, False), train=beta(nm[c].loc[:'2018-12-31'], e50), valid=beta(nm[c].loc['2019-01-01':], e50))
               for c in ('v3_strict|CUR', 'v3_strict|LOWB')}
print(json.dumps(out, ensure_ascii=False, indent=1))
(H / 'monitor' / 'c2_nav_out.json').write_text(json.dumps(dict(out, compare_rows=cmp), ensure_ascii=False, indent=1), encoding='utf-8')
