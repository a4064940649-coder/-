#!/usr/bin/env python3
"""MON-10 B3：自己從原始月營收重算 SURGE（24 個月 z）、訊號日、BRD／BRD3、觸發月份，對照 results.json 與原 S23 regime_features.csv。
不 import 研究員程式（longs23lib／run_long_s23）。只借 longtool.panel() 拿面板資料（交易日、股池 U、代號）——那是共用資料，不是本題程式。
python3 -I -B b3_brd.py"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent.parent
AG = H.parent
REPO = AG.parent.parent.parent
R = json.loads((H / 'results.json').read_text())
THR = 0.04310124711113451
REV = '/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv'

# ---- 1. SURGE（自己寫）
r = pd.read_csv(REV, dtype={'code': str}, parse_dates=['month'])
r['pri'] = (r['market'] != 'sii').astype(int)
r = r.sort_values(['month', 'code', 'pri']).drop_duplicates(['month', 'code'], keep='first')
Rv = r.pivot(index='month', columns='code', values='revenue_k_twd').sort_index()
Rv.index = pd.PeriodIndex(Rv.index, freq='M')
Rv = Rv.reindex(pd.period_range(Rv.index.min(), Rv.index.max(), freq='M'))
Rv = Rv.where(Rv > 0)
def zs(Dm):
    A = Dm.to_numpy(float)
    Z = np.full(A.shape, np.nan)
    for i in range(24, A.shape[0]):
        W = A[i - 24:i]
        full = np.isfinite(W).all(axis=0)
        mu = W.mean(axis=0); sd = W.std(axis=0, ddof=1)
        sc = np.abs(W).mean(axis=0)
        ok = full & np.isfinite(sd) & (sd > 1e-9 * (sc + 1e-12)) & np.isfinite(A[i])
        Z[i] = np.where(ok, (A[i] - mu) / np.where(ok, sd, 1), np.nan)
    return pd.DataFrame(Z, index=Dm.index, columns=Dm.columns)
D = Rv - Rv.shift(12)
D[D.index.year == 2013] = np.nan
Z = zs(D)                                   # MASK 口徑；營收月 ≤2012-12 的列 B2＝MASK
# B2（S71 事前登記的水準校正，自己照定義寫）：k_n＝max(1, exp(jump_n(2013) − median_{2008..2012} jump_n(y)))，至少 3 年
def jump(y, n):
    a = Rv.loc[pd.Period(f'{y}-01', 'M'):pd.Period(f'{y}-{n:02d}', 'M')].sum(min_count=n)
    b = Rv.loc[pd.Period(f'{y-1}-{13-n:02d}', 'M'):pd.Period(f'{y-1}-12', 'M')].sum(min_count=n)
    return np.log(a / b)
def kn(n):
    pri = pd.concat([jump(y, n) for y in range(2008, 2013)], axis=1)
    a = jump(2013, n) - pri.median(axis=1, skipna=True)
    a[pri.notna().sum(axis=1) < 3] = np.nan
    return np.exp(a.clip(lower=0))
def d_b2(k):
    pre = Rv.index < pd.Period('2013-01', 'M')
    kv = k.reindex(Rv.columns).to_numpy(float)
    X = Rv.to_numpy(float).copy(); X[pre] = X[pre] * np.where(np.isfinite(kv), kv, 1.0)[None, :]
    Ra = pd.DataFrame(X, index=Rv.index, columns=Rv.columns)
    Dv = np.array((Ra - Ra.shift(12)).to_numpy(float), copy=True)
    Dv[np.ix_(np.asarray(Rv.index.year == 2013), ~np.isfinite(kv))] = np.nan
    return pd.DataFrame(Dv, index=Rv.index, columns=Rv.columns)
for n in (1, 2, 3):
    Zn = zs(d_b2(kn(n)))
    rws = (Z.index == pd.Period(f'2013-{n:02d}', 'M')) if n < 3 else (Z.index >= pd.Period('2013-03', 'M'))
    Z.loc[rws] = Zn.loc[rws]

# ---- 2. 面板（交易日、股池）
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
P, U = T.panel()
IDX = P.IDX.values; COLS = list(map(str, P.COLS))
Zc = Z.reindex(columns=COLS)
ex = pd.read_csv(REPO / 'research/tw_stock_selection/raw/rev_deadline_exceptions/deadline_exceptions.csv')
ext = {pd.Period(x.rev_month, 'M'): pd.Timestamp(x.actual_deadline) for x in ex.itertuples() if int(x.apply) == 1}
ins = pd.read_csv(REPO / 'research/tw_stock_selection/raw/rev_deadline_exceptions/ins15_list.csv', dtype={'code': str})
ci = {c: j for j, c in enumerate(COLS)}
rows = []
for m in pd.period_range('2008-01', '2026-09', freq='M'):
    d10 = (m + 1).to_timestamp() + pd.Timedelta(days=9)
    if m in ext:
        d10 = max(d10, ext[m])
    k = int(np.searchsorted(IDX, np.datetime64(d10), side='left')) + 1
    if k >= len(IDX):
        continue
    s = Zc.loc[m].to_numpy(float).copy()
    raw = s.copy()
    for x in ins.itertuples():                     # 15 日期限遮罩（自己寫）
        m0 = pd.Period(x.start_month, 'M'); m1 = pd.Period(x.end_month, 'M') if isinstance(x.end_month, str) and x.end_month.strip() else None
        if m < m0 or (m1 is not None and m > m1):
            continue
        kd = int(np.searchsorted(IDX, np.datetime64((m + 1).to_timestamp() + pd.Timedelta(days=int(x.deadline_day) - 1)), side='left'))
        if kd > k and x.code in ci:
            s[ci[x.code]] = np.nan
    fin = U[k] & np.isfinite(s); hi = fin & (np.nan_to_num(s, nan=-np.inf) >= 2)
    finr = U[k] & np.isfinite(raw); hir = finr & (np.nan_to_num(raw, nan=-np.inf) >= 2)
    if int((U[k - 0] & np.isfinite(raw)).sum()) < 50:
        continue
    rows.append(dict(month=str(m), sig_date=str(pd.Timestamp(IDX[k]).date()), n_fin=int(fin.sum()), n_hi=int(hi.sum()), BRD=hi.sum() / max(fin.sum(), 1),
                     BRDraw=hir.sum() / max(finr.sum(), 1)))
F = pd.DataFrame(rows)
F['BRD3'] = F['BRD'].rolling(3, min_periods=1).mean(); F['BRD3raw'] = F['BRDraw'].rolling(3, min_periods=1).mean()
F['trig'] = F['BRD3'] < THR; F['trig_raw'] = F['BRD3raw'] < THR
ok_cols = F['month'] >= '2008-01'
theirs = set(R['triggers_v3_B2_shift0']['BRD_STOP_Q20']['months'])
F['theirs'] = F['month'].isin(theirs)
print('列數', len(F), '第一列', F.iloc[0].to_dict())
cmp_ = F[ok_cols]
print('全部月份（含 B2 校正 2013～2015）:', len(cmp_), ' 觸發不同的月份:', cmp_.loc[cmp_['trig'] != cmp_['theirs'], 'month'].tolist())
print('2013-01～2015-12（B2 校正影響，不判）研究員觸發:', F.loc[~ok_cols & F['theirs'], 'month'].tolist(), ' 我 MASK 口徑觸發:', F.loc[~ok_cols & F['trig'], 'month'].tolist())
print('遮罩 vs 未遮罩 BRD 最大差:', float((F['BRD'] - F['BRDraw']).abs().max()), ' 觸發不同:', F.loc[F['trig'] != F['trig_raw'], 'month'].tolist())
A_ = F[F['sig_date'] < '2015-07-01']
print('訊號日 < 2015-07-01 的列', len(A_), '研究員觸發數', int(A_['theirs'].sum()), f"= {A_['theirs'].mean():.1%}")
print('2008 年第一次觸發:', F.loc[F['theirs'] & (F['month'] >= '2008-01'), ['month', 'sig_date']].iloc[0].to_dict())
samp = ['2008-01', '2008-02', '2008-03', '2008-08', '2008-09', '2008-10', '2008-11', '2009-10', '2009-11', '2011-01', '2011-02', '2012-01', '2012-02', '2016-07', '2016-08', '2022-03', '2022-06', '2023-11', '2023-12']
print(F[F['month'].isin(samp)][['month', 'sig_date', 'n_fin', 'n_hi', 'BRD', 'BRD3', 'trig', 'theirs']].to_string(index=False))
# 原 S23 regime_features 對照（2016～）
o = pd.read_csv(AG / 's23_market_regime' / 'regime_features.csv')
mm = F.merge(o[['month', 'BRD', 'BRD3']], on='month', suffixes=('', '_s23'))
print('與原 S23 regime_features 重疊', len(mm), '列；BRD 最大差', float((mm['BRD'] - mm['BRD_s23']).abs().max()), ' BRD3 最大差', float((mm['BRD3'] - mm['BRD3_s23']).abs().max()))
# 前視檢查：每列只用 ≤ 營收月 m 的營收（z 用 m 與之前 24 個月）；訊號日一定晚於 m 次月 10 日
F['m_end'] = [(pd.Period(m, 'M') + 1).to_timestamp() + pd.Timedelta(days=9) for m in F['month']]
print('訊號日 ≤ 次月 10 日的列數（應為 0）:', int((pd.to_datetime(F['sig_date']) <= F['m_end']).sum()))
# 抽樣：tw_revenue.csv 與原始 early 營收檔（2008）逐筆比對
er = REPO / 'research/tw_stock_selection/raw/tsd_extra/revenue_raw/first/early/revenue'
chk = []
for m, code in [('2008-09', '2330'), ('2008-10', '2317'), ('2008-11', '1101'), ('2008-10', '2454'), ('2009-03', '2002'), ('2011-06', '2412'), ('2008-12', '2498'), ('2012-01', '2303'), ('2010-05', '1301'), ('2009-10', '2882')]:
    e = pd.read_csv(er / f'{m}_twse.csv.gz', dtype={'stock_id': str})
    v = e.loc[e['stock_id'] == code, '當月營收']
    chk.append((m, code, float(v.iloc[0]) if len(v) else None, float(Rv.loc[pd.Period(m, 'M'), code])))
print('營收抽樣（月、代號、原始 early 檔、tw_revenue.csv）:', chk)
F.to_csv(H / 'monitor' / 'brd_recalc.csv', index=False)
