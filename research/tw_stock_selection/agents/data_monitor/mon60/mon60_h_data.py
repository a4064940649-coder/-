#!/usr/bin/env python3
"""MON-60 第 3 項：e50_spliced.csv 在 2003-07-01～2007-12-31 的資料品質（只看 0050 本身資料；加權指數只作合理性參照）。
紀律：不計算任何 C3 格、不計算月底 12 個月報酬或均線狀態（避免把趨勢資訊寫進報告）；不輸出區間累積報酬或價格水準。
執行：python3 -I -B mon60_h_data.py <研究根目錄 research/tw_stock_selection> <輸出 json>"""
import sys, json, hashlib
from pathlib import Path
import numpy as np, pandas as pd

R = Path(sys.argv[1]); OUT = Path(sys.argv[2])
A, B = '2003-07-01', '2007-12-31'
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def load(p, col='adj'):
    d = pd.read_csv(p, dtype={'date': str})
    return d, pd.Series(d[col].values, index=pd.to_datetime(d['date'], format='%Y-%m-%d'), name=col)

f_sp = R / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
f_old = R / 'agents/integrate_o6/data/etf_0050.csv'            # 舊來源（finlab etf_0050.csv 的倉庫內副本）
f_aud = R / 'agents/audit_v2_recalc/s75/e50_spliced_audit.csv'
f_tx = R / 'agents/integrate_o6/data/taiex_twii.csv'
o = dict(files={str(p.relative_to(R)): sha(p) for p in (f_sp, f_old, f_aud, f_tx)})

raw_sp, sp = load(f_sp); _, old = load(f_old); _, aud = load(f_aud)
tx = pd.read_csv(f_tx, dtype={'date': str}); tx = pd.Series(tx['close'].values, index=pd.to_datetime(tx['date'], format='%Y-%m-%d'))

# 1. 格式與完整性（全檔＋窗）
o['format'] = dict(n_rows=len(sp), first=str(sp.index[0].date()), last=str(sp.index[-1].date()),
    dup_dates=int(sp.index.duplicated().sum()), monotonic=bool(sp.index.is_monotonic_increasing),
    nan=int(sp.isna().sum()), nonpos=int((sp <= 0).sum()),
    bad_date_strings=int((~raw_sp['date'].str.fullmatch(r'\d{4}-\d{2}-\d{2}')).sum()))
w = sp.loc[A:B]; ow = old.loc[A:B]; aw = aud.loc[A:B]; tw = tx.loc[A:B]
o['window'] = dict(n_rows=len(w), first=str(w.index[0].date()), last=str(w.index[-1].date()),
    weekend_rows=[str(d.date()) for d in w.index if d.weekday() >= 5],
    n_H_eval_days_2004_08_02_to_2007_12_31=int(len(sp.loc['2004-08-02':B])),
    has_2004_07_30=bool(pd.Timestamp('2004-07-30') in sp.index), has_2003_07_31=bool(pd.Timestamp('2003-07-31') in sp.index),
    has_2007_12_31=bool(pd.Timestamp('2007-12-31') in sp.index))

# 2. 銜接：窗內與舊來源是否等比例（應為常數 k）、日報酬是否逐日相同；與 audit 重算檔比對
ratio = (w / ow.reindex(w.index))
r_sp = w.pct_change().dropna(); r_old = ow.pct_change().dropna()
o['splice'] = dict(same_dates_as_old=bool(w.index.equals(ow.index)), k_first=float(ratio.iloc[0]),
    k_rel_range=float(ratio.max() / ratio.min() - 1), max_abs_ret_diff_vs_old=float((r_sp - r_old.reindex(r_sp.index)).abs().max()),
    max_rel_diff_vs_audit=float((w / aw.reindex(w.index) - 1).abs().max()), same_dates_as_audit=bool(w.index.equals(aw.index)),
    old_value_decimals_max=int(pd.read_csv(f_old, dtype=str)['adj'].str.split('.').str[1].str.len().max()))

# 3. 日報酬異常
r = r_sp
runs, cur = [], 0
for x in (r == 0).astype(int).values:
    cur = cur + 1 if x else 0; runs.append(cur)
o['returns'] = dict(n=len(r), n_zero=int((r == 0).sum()), longest_zero_run=int(max(runs)),
    n_abs_gt_7pct=int((r.abs() > 0.07 + 1e-9).sum()), gt_6pct=[(str(d.date()), round(float(v) * 100, 3)) for d, v in r[r.abs() > 0.06].items()],
    min_tick_check='只有還原價，無原始收盤，無法核對升降單位')

# 4. 日曆：與加權指數日期比對
e_d, t_d = set(w.index), set(tw.index)
o['calendar'] = dict(taiex_rows=len(tw), e50_rows=len(w), missing_in_e50=sorted(str(d.date()) for d in t_d - e_d),
    extra_in_e50=sorted(str(d.date()) for d in e_d - t_d))

# 5. 對加權指數（價格指數，不含息）殘差：檢查除息是否已還原、是否有錯價或錯日
j = pd.concat([w.pct_change(), tw.pct_change()], axis=1, keys=['e', 't']).dropna()
j['res'] = j.e - j.t
o['vs_taiex'] = dict(n=len(j), corr=round(float(j.e.corr(j.t)), 4), beta=round(float(np.polyfit(j.t, j.e, 1)[0]), 4),
    res_std_pct=round(float(j.res.std() * 100), 4),
    days_abs_res_gt_2pct=[dict(date=str(d.date()), r0050=round(float(x.e) * 100, 3), rTAIEX=round(float(x.t) * 100, 3), res=round(float(x.res) * 100, 3))
                          for d, x in j[j.res.abs() > 0.02].iterrows()],
    stale_zero_while_taiex_moves_gt_1pct=[(str(d.date()), round(float(x.t) * 100, 3)) for d, x in j[(j.e == 0) & (j.t.abs() > 0.01)].iterrows()],
    reversal_pairs_gt_1_5pct=[(str(a.date()), str(b.date()), round(float(j.res[a]) * 100, 3), round(float(j.res[b]) * 100, 3))
                              for a, b in zip(j.index[:-1], j.index[1:]) if abs(j.res[a]) > 0.015 and abs(j.res[b]) > 0.015 and j.res[a] * j.res[b] < 0])
# 每年最負殘差日（若除息未還原，除息日殘差應約 −3%～−7%）
o['vs_taiex']['most_negative_res_by_year'] = {str(y): dict(date=str(g.res.idxmin().date()), res=round(float(g.res.min()) * 100, 3))
                                               for y, g in j.groupby(j.index.year)}
# 5 月～7 月（0050 歷年除息季）殘差分布
m = j[j.index.month.isin([5, 6, 7, 8])]
o['vs_taiex']['may_aug_res_min_by_year'] = {str(y): round(float(g.res.min()) * 100, 3) for y, g in m.groupby(m.index.year)}
OUT.write_text(json.dumps(o, ensure_ascii=False, indent=1))
print(json.dumps(o, ensure_ascii=False, indent=1))
