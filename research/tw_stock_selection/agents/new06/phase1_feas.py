#!/usr/bin/env python3
"""NEW-06 第一階段可行性：只做資料檢查與訊號統計（切換次數、看空月份比例），不計算任何 0050／策略報酬。
用法：python3 -I -B phase1_feas.py  → 印出並寫 phase1_feas.json"""
import sys, json
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import mlib as M

out = {}
mon = M.read_money()
eop = M.read_money(M.MONEY_FILE_EOP)
out['money_range'] = [str(mon.index[0]), str(mon.index[-1]), int(len(mon))]
sub = mon.loc[pd.Period('2004-01', 'M'):]
out['money_missing_yoy_since_2004'] = int(sub[['m1b_yoy', 'm2_yoy']].isna().any(axis=1).sum())
# 官方年增率 vs 由原始值自算
calc1 = (mon['m1b'] / mon['m1b'].shift(12) - 1) * 100
calc2 = (mon['m2'] / mon['m2'].shift(12) - 1) * 100
d1 = (calc1 - mon['m1b_yoy']).loc[pd.Period('2005-01', 'M'):].abs()
d2 = (calc2 - mon['m2_yoy']).loc[pd.Period('2005-01', 'M'):].abs()
out['yoy_official_vs_calc_maxabs'] = [float(d1.max()), float(d2.max())]
out['yoy_official_vs_calc_n_gt_0p01'] = [int((d1 > 0.01).sum()), int((d2 > 0.01).sum())]
# 日平均 vs 期底：缺口符號一致比例
ga = (mon['m1b_yoy'] - mon['m2_yoy']).loc[pd.Period('2005-01', 'M'):]
ge = (eop['m1b_yoy'] - eop['m2_yoy']).loc[pd.Period('2005-01', 'M'):]
out['gap_sign_agree_avg_vs_eop'] = float((np.sign(ga) == np.sign(ge)).mean())
# 政策利率兩來源
p1 = M.read_policy()
try:
    a = pd.read_csv(M.RATE_POLICY_FILE2, encoding='big5')
except Exception:
    a = pd.read_csv(M.RATE_POLICY_FILE2, encoding='cp950')
p2 = pd.DataFrame({'date': pd.to_datetime(a.iloc[:, 0], format='%Y/%m/%d'), 'rate': pd.to_numeric(a.iloc[:, 1])}).sort_values('date')
mm = p1.merge(p2, on='date', how='inner', suffixes=('_a', '_b'))
p1s = p1[p1['date'] >= p2['date'].min()]
out['policy_src1_range'] = [str(p1['date'].min().date()), str(p1['date'].max().date()), int(len(p1))]
out['policy_src2_range'] = [str(p2['date'].min().date()), str(p2['date'].max().date()), int(len(p2))]
out['policy_overlap_dates_in_src1_since_src2_start'] = [int(len(p1s)), int(len(mm)), int((mm['rate_a'] - mm['rate_b']).abs().gt(1e-9).sum())]
hk = M.hike_dates(p1)
out['hikes_2004_2026'] = [str(d.date()) for d in hk if d >= pd.Timestamp('2004-01-01')]
# 0050 日曆（只看日期，不算報酬）
e = M.load_e50()
e = e[e.index <= M.END]
IDX = e.index
out['e50_range'] = [str(IDX[0].date()), str(IDX[-1].date()), int(len(IDX))]
g = IDX[(IDX >= '2025-06-01') & (IDX <= '2025-06-30')]
out['e50_dates_2025_06'] = [str(x.date()) for x in g]
out['e50_nan'] = int(e.isna().sum())
t0 = M.t0_index(IDX)
out['t0'] = str(IDX[t0].date())
ex = M.exec_days(IDX, t0)
out['n_exec_days'] = int(len(ex))
# 定存利率
rd, rm = M.load_deposit(IDX)
out['deposit_range'] = [str(rm.index[0]), str(rm.index[-1]), int(len(rm))]
out['deposit_min_max_since_2007'] = [float(rm.loc[pd.Period('2007-12', 'M'):].min()), float(rm.loc[pd.Period('2007-12', 'M'):].max())]
# SURGE 日期覆蓋
sg = M.load_surge(IDX)
out['surge_nonnull'] = [int(sg.notna().sum()), str(sg.dropna().index[0].date()), str(sg.dropna().index[-1].date())]
# 訊號統計（不算報酬）
D = dict(IDX=IDX, E50=e.to_numpy(float), RATE=rd, MONEY=mon, POL=p1)
stats = {}
for nm, (kind, offw) in M.CELLS.items():
    if offw != 0.0:
        continue
    tg = M.targets(D, kind, offw, t0)
    ser = pd.Series({IDX[t]: v[0] for t, v in tg.items()})
    sig = pd.Series({IDX[t]: v[1] for t, v in tg.items()})
    r = {}
    for lab, (a_, b_) in {'train': M.TRAIN, 'valid': M.VALID, 'full': M.FULL}.items():
        s = ser[(ser.index >= pd.Period(a_, 'M').to_timestamp()) & (ser.index <= pd.Period(b_, 'M').to_timestamp(how='end'))]
        sw = int((s.diff().abs() > 1e-12).sum())
        r[lab] = dict(n_months=int(len(s)), frac_out=float((s < 1).mean()), n_switch=sw)
    r['n_none_signal'] = int(sig.isna().sum())
    stats[nm] = r
out['signal_stats'] = stats
print(json.dumps(out, ensure_ascii=False, indent=1))
(HERE / 'phase1_feas.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
