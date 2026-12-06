#!/usr/bin/env python3
"""MON-09：LONG-S54 獨立重算（不 import 研究員程式、不 import longlib/longtool；不載入面板）。
用法：python3 -I -B mon09_check.py  → 印出結果並寫 monitor/mon09_check.json（只寫這一個檔）。
讀：long_s54/nav_main.csv.gz、nav_paths_v3.csv.gz、results.json；long_base_v3/base_daily_*.csv.gz（基底、0050 含息收盤、訊號日旗標）；
    s75 v2 e50_spliced.csv（2007 暖機）；raw/e50_tr_official/etf_0050_tr.csv（2015 起第二來源）；s54 原 results.json；s75 results_v3.json。
"""
import json, math
from pathlib import Path
from statistics import NormalDist
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
D = HERE.parent
AG = D.parent
ROOT = AG.parent
OUT = {}

R = json.loads((D / 'results.json').read_text())
NM = pd.read_csv(D / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
NP = pd.read_csv(D / 'nav_paths_v3.csv.gz', parse_dates=['date']).set_index('date')

# ---------------------------------------------------------------- 我自己的口徑（照 PREREG／longlib 文件文字，自己寫）
ANN = 245


def seg(nav, a, b):
    nav = nav.dropna()
    a0 = pd.Period(a, 'M').to_timestamp(); b1 = pd.Period(b, 'M').to_timestamp(how='end')
    inwin = nav.index[(nav.index >= a0) & (nav.index <= b1)]
    pre = nav.index[nav.index < inwin[0]]
    base = pre[-1] if len(pre) else inwin[0]
    s = nav.loc[base:inwin[-1]]
    n = len(s) - 1
    cagr = (s.iloc[-1] / s.iloc[0]) ** (ANN / n) - 1
    yrs = (s.index[-1] - s.index[0]).days / 365.25
    cal = (s.iloc[-1] / s.iloc[0]) ** (1 / yrs) - 1
    mdd = float((s / s.cummax() - 1).min())
    r = s.pct_change().iloc[1:]
    sh = r.mean() / r.std(ddof=1) * math.sqrt(ANN)
    return dict(CAGR=float(cagr), CAGR_cal=float(cal), maxDD=mdd, calmar=float(cagr / abs(mdd)), sharpe=float(sh), n=int(n),
                skew=float(r.skew()), kurt=float(r.kurt() + 3))


BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020H1': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07~2025-04': ('2024-07-01', '2025-04-30')}


def bears(nav):
    o = {}
    for k, (a, b) in BEARS.items():
        s = nav.loc[a:b].dropna()
        o[k] = float((s / s.cummax() - 1).min())
    return o


SEGS = dict(p1=('2008-01', '2015-06'), p2=('2015-07', '2018-12'), valid=('2019-01', '2026-10'), full=('2008-01', '2026-10'), train=('2008-01', '2018-12'))
CFGS = ['NONE', 'MA60_E50', 'MA120_E50', 'R60_E50', 'MA60_CASH', 'MA120_CASH', 'MA200_CASH', 'R60_CASH']
pct = lambda x: round(100 * x, 2)

# ---------------------------------------------------------------- C1 基底重現
c1 = {}
for col, fn in (('NONE|v3_strict_B2', 'base_daily_v3.csv.gz'), ('NONE|v3_x2_B2', 'base_daily_v3_x2.csv.gz'), ('NONE|v2_strict_B2', 'base_daily_v2.csv.gz')):
    b = pd.read_csv(AG / 'long_base_v3' / fn, parse_dates=['date'], usecols=['date', 'navC']).set_index('date')['navC']
    a = NM[col]
    same_idx = bool(a.index.equals(b.index))
    c1[col] = dict(same_index=same_idx, n=len(a), max_abs_diff_vs_base_rounded=float((a - b.round(2)).abs().max()),
                   max_abs_diff=float((a - b).abs().max()), final=float(a.iloc[-1]))
c1['NONE_100萬+0_paths_equals_main'] = float((NP['NONE|100萬|+0'] - NM['NONE|v3_strict_B2']).abs().max())
rv3 = json.loads((AG / 's75_continuous_2008_2026/v3_2026-11-25_limit7/results_v3.json').read_text())['versions']['V_BRIDGE']
pdiff = {}
for k, v in rv3['paths'].items():
    pdiff[k] = abs(float(NP[f'NONE|{k}'].iloc[-1]) - round(v['final_nav'], 2))
c1['NONE_20paths_final_vs_results_v3_maxabs'] = max(pdiff.values())
c1['results_v3_final_nav'] = rv3['final_nav']
OUT['C1'] = c1

# ---------------------------------------------------------------- C2 主跑：分段、七段空頭、逐年
main = {}
for c in CFGS:
    nav = NM[f'{c}|v3_strict_B2']
    main[c] = {k: seg(nav, a, b) for k, (a, b) in SEGS.items()}
    main[c]['bears'] = bears(nav)
    ye = nav.groupby(nav.index.year).last(); prev = nav.iloc[0]; yr = {}
    for y, v in ye.items():
        yr[int(y)] = v / prev - 1; prev = v
    main[c]['yearly'] = yr
OUT['main_table'] = {c: {k: (pct(main[c][k]['CAGR']), pct(main[c][k]['maxDD']), round(main[c][k]['calmar'], 3)) for k in SEGS} for c in CFGS}
OUT['main_bears'] = {c: {k: pct(v) for k, v in main[c]['bears'].items()} for c in CFGS}
OUT['main_full_cal'] = {c: pct(main[c]['full']['CAGR_cal']) for c in CFGS}
OUT['main_yearly_sel'] = {c: {y: pct(main[c]['yearly'][y]) for y in (2008, 2009, 2011, 2012, 2016, 2020)} for c in ('NONE', 'MA120_CASH')}

# 對照研究員 results.json reports（主跑）
TVK = {'train': '訓練_2008-01～2018-12', 'valid': '驗證_2019-01～2026-10'}
SK = {'p1': '2008-01～2015-06', 'p2': '2015-07～2018-12', 'valid': '2019-01～2026-10', 'full': '全期'}
BK = {'2008': '2008', '2011': '2011', '2015': '2015', '2018': '2018', '2020H1': '2020上半', '2022': '2022', '2024-07~2025-04': '2024-07～2025-04'}
mx = 0.0; worst = None
for c in CFGS:
    rep = R['reports'][f'{c}|v3_strict_B2']
    for k in SEGS:
        rr = rep['train_valid'][TVK[k]] if k in TVK else rep['seg'][SK[k]]
        for f in ('CAGR', 'maxDD', 'CAGR_cal'):
            d = abs(rr[f] - main[c][k][f]) * 100
            if d > mx:
                mx, worst = d, (c, k, f)
    for k, kk in BK.items():
        d = abs(rep['bears'][kk]['mdd'] - main[c]['bears'][k]) * 100
        if d > mx:
            mx, worst = d, (c, 'bear', k)
OUT['main_vs_results_maxdiff_pp'] = (mx, worst)

# ---------------------------------------------------------------- C2 20 條路徑中位數＋判定（自己重做）
KEYS = [f'{cap}萬|+{s}' for s in range(4) for cap in (60, 80, 100, 150, 200)]
PM = {}
for c in CFGS:
    PM[c] = {}
    for p in KEYS:
        nav = NP[f'{c}|{p}']
        PM[c][p] = {k: seg(nav, a, b) for k, (a, b) in SEGS.items()}
        PM[c][p]['bears'] = bears(nav)
med = lambda c, k, f: float(np.median([PM[c][p][k][f] for p in KEYS]))
OUT['path_medians'] = {c: {k: (pct(med(c, k, 'CAGR')), pct(med(c, k, 'maxDD')), round(med(c, k, 'calmar'), 3)) for k in SEGS} for c in CFGS}
OUT['path_medians_bears'] = {c: {b: pct(float(np.median([PM[c][p]['bears'][b] for p in KEYS]))) for b in BEARS} for c in ('NONE', 'MA120_CASH')}
REP = dict(train='2008', valid='2024-07~2025-04', p1='2008')
JUD = {}
for c in CFGS[1:]:
    JUD[c] = {}
    for k in ('train', 'valid', 'p1', 'p2'):
        dC = np.array([PM[c][p][k]['calmar'] - PM['NONE'][p][k]['calmar'] for p in KEYS])
        dR = np.array([(PM[c][p][k]['CAGR'] - PM['NONE'][p][k]['CAGR']) * 100 for p in KEYS])
        dD = np.array([(PM[c][p][k]['maxDD'] - PM['NONE'][p][k]['maxDD']) * 100 for p in KEYS])
        mC, nC = float(np.median(dC)), int((dC > 0).sum())
        lab = '較好' if (mC >= 0.10 and nC >= 15) else ('較差' if (mC <= -0.10 and nC <= 5) else '差不多')
        o = dict(dC_med=round(mC, 3), dC_npos=nC, dR_med=round(float(np.median(dR)), 2), dR_npos=int((dR > 0).sum()),
                 dD_med=round(float(np.median(dD)), 2), dD_n=int((dD > 0).sum()), label=lab)
        if k in REP:
            dB = np.array([(PM[c][p]['bears'][REP[k]] - PM['NONE'][p]['bears'][REP[k]]) * 100 for p in KEYS])
            o.update(dB_med=round(float(np.median(dB)), 2), dB_n=int((dB > 0).sum()))
            o['clear'] = bool(lab == '較好' and o['dR_med'] >= -3 and o['dB_n'] >= 15)
        JUD[c][k] = o
OUT['judge_mine'] = JUD
# 與研究員 judge 比對標籤
lab_mismatch = []
for c in JUD:
    for k in JUD[c]:
        rj = R['judge'][c][k]
        if rj['label'] != JUD[c][k]['label'] or ('clear' in JUD[c][k] and rj.get('clear_better') != JUD[c][k]['clear']):
            lab_mismatch.append((c, k, rj['label'], JUD[c][k]['label']))
        for a, b in (('dC_median', 'dC_med'), ('cagr_diff_median_pp', 'dR_med'), ('maxdd_diff_median_pp', 'dD_med')):
            if abs(rj[a] - JUD[c][k][b]) > 0.006:
                lab_mismatch.append((c, k, a, rj[a], JUD[c][k][b]))
OUT['judge_mismatch'] = lab_mismatch

# 原定義（Calmar＝2019 起年化 ÷ |2015-07 起 MDD|）
od = {}
for c in CFGS:
    cal = []; s19 = []; m157 = []
    for p in KEYS:
        nav = NP[f'{c}|{p}']
        a = seg(nav, '2019-01', '2026-10')['CAGR']; m = seg(nav, '2015-07', '2026-10')['maxDD']
        cal.append(a / abs(m)); s19.append(a); m157.append(m)
    od[c] = dict(cal=np.array(cal), s19=np.array(s19), m=np.array(m157))
OUT['orig_def'] = {c: dict(s19_med=pct(float(np.median(od[c]['s19']))), mdd_med=pct(float(np.median(od[c]['m']))), cal_med=round(float(np.median(od[c]['cal'])), 3),
                           dC_med=round(float(np.median(od[c]['cal'] - od['NONE']['cal'])), 3), dC_n=int(((od[c]['cal'] - od['NONE']['cal']) > 0).sum()),
                           dR_med=round(float(np.median((od[c]['s19'] - od['NONE']['s19']) * 100)), 2)) for c in CFGS}

# ---------------------------------------------------------------- 0050：第二來源比對＋MA120 弱訊號日獨立重算
bd = pd.read_csv(AG / 'long_base_v3' / 'base_daily_v3.csv.gz', parse_dates=['date'], usecols=['date', 'e50C', 'sig_day', 'exec_day']).set_index('date')
sp = pd.read_csv(AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', parse_dates=['date']).set_index('date')['adj']
of = pd.read_csv(ROOT / 'raw/e50_tr_official/etf_0050_tr.csv', parse_dates=['date']).set_index('date')['adj']
common = bd.index.intersection(sp.index)
rat = bd.loc[common, 'e50C'] / sp.loc[common]
c2 = bd.index.intersection(of.index)
rat2 = bd.loc[c2, 'e50C'] / of.loc[c2]
OUT['e50_vs_spliced'] = dict(n=len(common), missing_in_spliced=[str(d.date()) for d in bd.index.difference(sp.index)],
                             ratio_rel_range=float(rat.max() / rat.min() - 1))
OUT['e50_vs_official'] = dict(n=len(c2), ratio_rel_range=float(rat2.max() / rat2.min() - 1), ratio_median=float(rat2.median()))
rng = np.random.default_rng(909)
sample = sorted(rng.choice(len(c2), 12, replace=False))
OUT['e50_spot'] = [(str(c2[i].date()), round(float(bd.loc[c2[i], 'e50C']), 4), round(float(of.loc[c2[i]]), 4),
                    round(float(sp.loc[c2[i]]) if c2[i] in sp.index else float('nan'), 4)) for i in sample]
# 自建 0050 序列：2007 用 e50_spliced（面板 2007-01-02 起；只取 2007 年交易日＝spliced 的 2007 日期），2008 起用基底 e50C
e07 = sp.loc['2007-01-01':'2007-12-31']
E = pd.concat([e07, bd['e50C']])
OUT['n_2007_rows'] = int(len(e07))
Ev = E.to_numpy(); idx = E.index
sigd = bd.index[bd['sig_day']]
OUT['n_sig_days_shift0'] = int(len(sigd))


def weak_at(ind, d):
    k = idx.get_loc(d)
    if ind == 'R60':
        return bool(Ev[k] / Ev[k - 60] - 1 <= 0)
    n = int(ind[2:])
    w = Ev[k - n + 1:k + 1]
    assert len(w) == n and np.isfinite(w).all()
    return bool(not (Ev[k] > w.mean()))


trig = {}
for ind in ('MA60', 'MA120', 'MA200', 'R60'):
    wd = [str(d.date()) for d in sigd if weak_at(ind, d)]
    trig[ind] = wd
orig = json.loads((AG / 's54_market_filter_family/results.json').read_text())
tcmp = {}
for c in CFGS[1:]:
    ind = c.split('_')[0]
    mine = trig[ind]; theirs = R['triggers_shift0'][c]['weak_dates']
    om = orig['cells'][c]['trigger_shift0']['months']
    tcmp[c] = dict(mine_n=len(mine), theirs_n=len(theirs), identical=mine == theirs, theirs_rows=R['triggers_shift0'][c]['n_rows'],
                   orig_n=len(om), orig_in_mine=sum(1 for x in om if x in mine),
                   mine_since_2015H2=sum(1 for x in mine if x >= '2015-07-01'),
                   mine_since_2015H2_not_orig=[x for x in mine if x >= '2015-07-01' and x not in om],
                   by_period=(sum(1 for x in mine if x <= '2015-06-30'), sum(1 for x in mine if '2015-07-01' <= x <= '2018-12-31'), sum(1 for x in mine if x >= '2019-01-01')))
OUT['triggers'] = tcmp
OUT['sig_rows_by_period'] = (int(sum(1 for d in sigd if d <= pd.Timestamp('2015-06-30'))), int(sum(1 for d in sigd if pd.Timestamp('2015-07-01') <= d <= pd.Timestamp('2018-12-31'))),
                             int(sum(1 for d in sigd if d >= pd.Timestamp('2019-01-01'))))
OUT['MA120_weak_months_2008'] = [x for x in trig['MA120'] if x[:4] in ('2008', '2009')]

# CASH 格：弱訊號列的執行日起到下一個執行日前一天，nav 不應含大量 0050（間接檢查：MA120_CASH 與 0050 日報酬相關性在弱期 vs 非弱期）
navc = NM['MA120_CASH|v3_strict_B2']; navn = NM['NONE|v3_strict_B2']
ex = bd.index[bd['exec_day']]
weakset = set(trig['MA120'])
cm = pd.Series(False, index=bd.index)
sl = list(sigd)
for i, d in enumerate(sl):
    a = bd.index.get_loc(d) + 1
    b = bd.index.get_loc(sl[i + 1]) + 1 if i + 1 < len(sl) else len(bd)
    if str(d.date()) in weakset:
        cm.iloc[a:b] = True
r50 = bd['e50C'].pct_change(); rc = navc.pct_change()
beta = lambda m: float(np.cov(rc[m].dropna(), r50[m].reindex(rc[m].dropna().index))[0, 1] / r50[m].var())
OUT['cash_cell_beta_to_0050'] = dict(weak_days=int(cm.sum()), beta_weak=round(beta(cm), 3), beta_notweak=round(beta(~cm), 3))

# ---------------------------------------------------------------- DSR：N＝4,268 對 4,258（自己寫公式，Bailey & López de Prado）
nd = NormalDist()


def dsr(sh, n, N, sk, ku, v_ann=0.25):
    sr = sh / math.sqrt(ANN); v = v_ann / ANN; g = 0.5772156649
    em = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * math.e)))
    den = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr))
    return nd.cdf((sr - em) * math.sqrt(n - 1) / den)


OUT['dsr'] = {c: {k: dict(N4268=round(dsr(main[c][k]['sharpe'], main[c][k]['n'], 4268, main[c][k]['skew'], main[c][k]['kurt']), 4),
                          N4258=round(dsr(main[c][k]['sharpe'], main[c][k]['n'], 4258, main[c][k]['skew'], main[c][k]['kurt']), 4))
                  for k in ('train', 'valid', 'full')} for c in ('NONE', 'MA120_CASH')}

# ---------------------------------------------------------------- B4：0050 分割停牌與 0050 除息日附近淨值是否跳動
ev = {}
for d in ('2025-06-10', '2025-06-11', '2025-06-17', '2025-06-18', '2025-06-19'):
    t = pd.Timestamp(d)
    if t in bd.index:
        ev[d] = dict(e50_ret=round(float(r50.loc[t]) * 100, 3), cash_ret=round(float(rc.loc[t]) * 100, 3), none_ret=round(float(navn.pct_change().loc[t]) * 100, 3))
    else:
        ev[d] = 'not trading day in panel'
OUT['split_2025_06'] = ev
OUT['abs_daily_ret_gt_15pct'] = {c: [(str(d.date()), round(float(x) * 100, 2)) for d, x in NM[f'{c}|v3_strict_B2'].pct_change().items() if abs(x) > 0.15] for c in CFGS}

(HERE / 'mon09_check.json').write_text(json.dumps(OUT, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o)))
for k, v in OUT.items():
    print(k, json.dumps(v, ensure_ascii=False, default=lambda o: o.item() if hasattr(o, 'item') else str(o))[:3000])
