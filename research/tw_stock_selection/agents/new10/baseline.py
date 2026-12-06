"""NEW-10 基準線：只用 <= 2026-12-04 的台股資料。
輸出：baseline_daily.csv.gz（逐日指標）、baseline_stats.json（描述統計、趨勢、冬夏令、AI vs 非電子）、
      placebo_t.csv.gz（假斷點 t 值）、placebo_frozen.json（檢定門檻＋MDE＋基準指紋，PREREG 引用）。
執行：python3 -I -B baseline.py 2>&1 | tee -a run_log.txt
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import u23lib as U  # noqa: E402

MAX = U.BASE_END
print('=== baseline.py 開始', pd.Timestamp.now(tz='Asia/Taipei'), 'max_date', MAX.date())

cal = U.calendar(MAX)
taiex = U.load_taiex(MAX)
assert taiex['date'].max() <= MAX
cal = cal[cal >= pd.Timestamp('2007-01-01')]
ev = U.load_events(MAX)

# ---- 個股（2330、0050 與全上市）
tsd = U.load_tsd(MAX, start='2014-11-01')
aso = U.load_asoul('2007-10-01', '2014-12-31')
aso = aso[aso['date'] < tsd['date'].min()]
px = pd.concat([aso, tsd.assign(xflag=0)], ignore_index=True)
assert px['date'].max() <= MAX
px = U.add_liq(px)
m = U.add_metrics(px, cal, ev)
print('add_metrics 列數', len(m), '漲跌幅限制外剔除', int(m['limit_drop'].sum()))

# 核對：除權息事件日的前收與官方 prev_close
ex = pd.concat([pd.read_csv(f, dtype=str) for f in sorted(__import__('glob').glob(str(U.TWT49U_DIR / '*' / '*.csv.gz')))])
ex['date'] = pd.to_datetime(ex['date'])
chk = m[m['event']].merge(ex[['date', 'code', 'prev_close']].rename(columns={'prev_close': 'off_pc'}), on=['date', 'code'], how='inner')
chk['pc'] = pd.to_numeric(chk['off_pc'], errors='coerce')
mis = (np.abs(chk['prev_close'] / chk['pc'] - 1) > 0.002)
if True:
    print('事件日前收對官方 TWT49U 前收不符(>0.2%)：', int(mis.sum()), '/', len(chk))

series = {}
series['TAIEX'] = U.index_metrics(taiex[taiex['date'] >= pd.Timestamp('2007-06-01')])
for c in ['2330', '0050']:
    s = m[(m['code'] == c) & (~m['limit_drop'])][['date', 'code', 'open', 'high', 'low', 'close', 'ref', 'g', 'i', 'r', 'rng', 'event']]
    series[c] = s
    print(c, '天數', len(s), '起', s['date'].min().date(), '訖', s['date'].max().date(), '事件日', int(s['event'].sum()))

ind = U.load_industry_pit()
grp = U.group_series(m[m['date'] >= pd.Timestamp('2015-02-01')], ind, cal)
series['AI'] = grp['AI']
series['NE'] = grp['NE']
for k in ['AI', 'NE']:
    print(k, '天數', len(grp[k]), '平均檔數', round(grp[k]['n'].mean(), 1), '2019+ 平均檔數',
          round(grp[k].loc[grp[k]['date'] >= '2019-01-01', 'n'].mean(), 1))

frame = U.build_frame(series)
for k, v in frame.items():
    assert v['date'].max() <= MAX, k

# 逐日檔
cols = ['date', 'g', 'i', 'r', 'rng', 'share', 'absg', 'ln_rng', 'ln_rv20', 'ln_rvc', 'summer', 'month']
outs = []
for k in ['TAIEX', '2330', '0050', 'AI', 'NE']:
    v = frame[k][cols].copy()
    v.insert(0, 'series', k)
    outs.append(v)
v = frame['AI_minus_NE'][['date', 'share_diff', 'ln_rv20', 'ln_rvc', 'summer', 'month']].copy()
v.insert(0, 'series', 'AI_minus_NE')
outs.append(v)
daily = pd.concat(outs, ignore_index=True)
daily.to_csv(U.OUT / 'baseline_daily.csv.gz', index=False, float_format='%.10g')

# ---- 描述統計
stats = dict(read_log=list(U.READ_LOG), periods={}, by_year={}, dst={}, trend={}, groups={}, tests_base={})
P = {'main_2019_2026': ('2019-01-01', '2026-12-04'), 'robust_2008_2018': ('2008-01-01', '2018-12-31'),
     'last3y_2023-12-07_2026-12-04': ('2023-12-07', '2026-12-04')}
for k in ['TAIEX', '0050', '2330', 'AI', 'NE']:
    f = frame[k]
    stats['periods'][k] = {}
    for pn, (a, b) in P.items():
        x = f[(f['date'] >= a) & (f['date'] <= b)]
        if len(x) > 50:
            stats['periods'][k][pn] = U.describe(x)
    stats['by_year'][k] = {int(y): U.describe(x) for y, x in f.groupby(f['date'].dt.year) if len(x) > 50}
    stats['dst'][k] = {}
    for pn, (a, b) in P.items():
        x = f[(f['date'] >= a) & (f['date'] <= b)]
        if len(x) > 50:
            stats['dst'][k][pn] = {('summer' if sm else 'winter'): U.describe(y) for sm, y in x.groupby('summer')}
    # 趨勢：2019～2026 逐日 |g|、share、ln_rng 對時間（年）回歸，HAC
    x = f[(f['date'] >= '2019-01-01') & (f['date'] <= '2026-12-04')].dropna(subset=['share', 'ln_rng', 'ln_rv20'])
    tt = ((x['date'] - pd.Timestamp('2019-01-01')).dt.days / 365.25).values
    tr = {}
    import statsmodels.api as sm
    for y in ['absg', 'share', 'ln_rng']:
        X = np.column_stack([np.ones(len(x)), tt])
        r = sm.OLS(x[y].values, X).fit(cov_type='HAC', cov_kwds={'maxlags': 10})
        X2 = np.column_stack([np.ones(len(x)), tt, x['ln_rv20'].values])
        r2 = sm.OLS(x[y].values, X2).fit(cov_type='HAC', cov_kwds={'maxlags': 10})
        tr[y] = dict(slope_per_year=float(r.params[1]), t=float(r.tvalues[1]),
                     slope_per_year_ctrl_rv=float(r2.params[1]), t_ctrl_rv=float(r2.tvalues[1]))
    stats['trend'][k] = tr

# 冬夏令差異（2019～2026，控制月份與 RV 的 summer 係數），HAC
import statsmodels.api as sm  # noqa: E402
for k in ['TAIEX', '2330', '0050', 'AI', 'NE']:
    f = frame[k]
    x = f[(f['date'] >= '2019-01-01') & (f['date'] <= '2026-12-04')].dropna(subset=['share', 'ln_rng', 'ln_rv20'])
    res = {}
    for y in ['share', 'ln_rng', 'absg']:
        X = np.column_stack([np.ones(len(x)), x['summer'].astype(float), x['ln_rv20']])
        r = sm.OLS(x[y].values, X).fit(cov_type='HAC', cov_kwds={'maxlags': 10})
        res[y] = dict(summer_coef=float(r.params[1]), t=float(r.tvalues[1]))
    stats['dst'][k]['summer_minus_winter_ctrl_rv_2019_2026'] = res

# AI vs NE 差異
x = frame['AI_minus_NE']
for pn, (a, b) in P.items():
    y = x[(x['date'] >= a) & (x['date'] <= b)]
    if len(y) > 50:
        stats['groups'][pn] = dict(n=int(len(y)), share_diff_mean=float(y['share_diff'].mean()),
                                   share_diff_sd=float(y['share_diff'].std()))
stats['groups']['def'] = dict(AI=sorted(U.AI_INDUSTRIES), ELEC=sorted(U.ELEC_INDUSTRIES),
                              NE='上市四碼普通股、PIT 產業別不屬電子類且非未分類', liq=f'前20日均成交值>={U.LIQ_AMT:.0f}、前收>={U.LIQ_PX}',
                              source=str(U.INDUSTRY_PIT))

# ---- 假斷點（placebo）：檢定在新制前資料上的實際誤報率與門檻
from scipy.stats import norm  # noqa: E402
z_adj = float(norm.ppf(1 - U.ALPHA_ADJ))
frozen = dict(alpha=U.ALPHA, n_cells=U.N_CELLS, alpha_adj=U.ALPHA_ADJ, z_adj=z_adj, cells={})
pl_rows = []
for h in U.HYPOTHESES:
    for w in h['windows']:
        p = U.placebo_t(frame, h, w, cal)
        p['hyp'] = h['id']; p['win'] = w
        pl_rows.append(p)
        ts = (h['sign'] * p['t']).dropna()
        q95 = float(np.quantile(ts, 0.95))
        thr = max(z_adj, q95)
        size_nominal = float(np.mean(ts >= z_adj))
        size_thr = float(np.mean(ts >= thr))
        med_se = float(p['se'].median())
        mde = float((thr + norm.ppf(0.8)) * med_se)
        frozen['cells'][f"{h['id']}_{w}"] = dict(n_placebo=int(len(ts)), q95_signed_t=q95, threshold_t=thr,
                                                 placebo_rate_at_z_adj=size_nominal, placebo_rate_at_threshold=size_thr,
                                                 median_se=med_se, mde_80pct_power=mde,
                                                 sd_signed_t=float(ts.std()))
        print(h['id'], w, 'placebo n', len(ts), 'q95', round(q95, 2), 'thr', round(thr, 2),
              '名目誤報率', round(size_nominal, 3), 'MDE', round(mde, 4))
pd.concat(pl_rows).to_csv(U.OUT / 'placebo_t.csv.gz', index=False, float_format='%.8g')

# 主檢定基準窗的指紋（日後 eval_post 重算須一致，確認資料未被改版）
fp = {}
for k in ['TAIEX', '2330', '0050', 'AI_minus_NE']:
    f = frame[k]
    x = f[(f['date'] >= U.MAIN_BASE_START) & (f['date'] <= U.BASE_END)]
    col = 'share_diff' if k == 'AI_minus_NE' else 'share'
    fp[k] = dict(n=int(len(x)), sum_y=float(x[col].sum()),
                 sum_ln_rv20=float(x['ln_rv20'].sum()), sum_ln_rvc=float(x['ln_rvc'].sum()),
                 sum_ln_rng=float(x['ln_rng'].sum()) if 'ln_rng' in x else None)
frozen['baseline_fingerprint'] = fp
frozen['calendar_n_2023-12-07_2026-12-04'] = int(((cal >= U.MAIN_BASE_START) & (cal <= U.BASE_END)).sum())

# 基準窗內各假說在「整個基準窗」的平均（供日後對照）
for h in U.HYPOTHESES:
    f = frame[h['series']]
    x = f[(f['date'] >= U.MAIN_BASE_START) & (f['date'] <= U.BASE_END)]
    stats['tests_base'][h['id']] = dict(mean_y=float(x[h['y']].mean()), sd_y=float(x[h['y']].std()), n=int(len(x)))

json.dump(stats, open(U.OUT / 'baseline_stats.json', 'w'), ensure_ascii=False, indent=1, default=str)
json.dump(frozen, open(U.OUT / 'placebo_frozen.json', 'w'), ensure_ascii=False, indent=1, default=str)
print('READ_LOG', U.READ_LOG)
print('=== baseline.py 結束', pd.Timestamp.now(tz='Asia/Taipei'))
