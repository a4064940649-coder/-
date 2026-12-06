#!/usr/bin/env python3
"""MON-41 B2／B4／A1 補充檢查（python3 -I -B；不 import 研究員程式）：
(1) e50_spliced 與官方含息 raw/e50_tr_official/etf_0050_tr.csv 重疊期比對；抽 12 日列出；
(2) EF17M01 M1B／M2 年增率與第二來源（EF19M01 M1B 變動因素、EF21M01 M2 變動因素）若含年增率欄則比對；抽 12 月列出；
(3) 用自寫訊號重算第一階段 5 格的看空比例與切換次數，對照 phase1_feas.json（佐證 12:57 時訊號定義與現版相同）。"""
import json, gzip
from pathlib import Path
import numpy as np, pandas as pd
RS = Path('/home/user/-/research/tw_stock_selection'); CBC = RS / 'raw/ext_macro/cbc'
e = pd.read_csv(RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', parse_dates=['date']).set_index('date')['adj']
o = pd.read_csv(RS / 'raw/e50_tr_official/etf_0050_tr.csv', parse_dates=['date']).set_index('date')['adj']
j = pd.concat([e, o], axis=1, keys=['sp', 'off']).dropna()
j = j[j.index <= '2026-10-22']
re_ = j.pct_change().dropna()
print('(1) e50_spliced vs 官方 TR 重疊', len(j), '日；日報酬最大差', float((re_.sp - re_.off).abs().max()), '；價位相對差最大', float((j.sp / j.off - 1).abs().max()))
for d in ['2015-01-05', '2016-07-27', '2018-10-11', '2019-07-23', '2020-03-19', '2021-05-12', '2022-10-25', '2023-07-18', '2024-07-11', '2025-04-09', '2025-06-18', '2026-10-22']:
    d = pd.Timestamp(d)
    if d in j.index: print('   ', d.date(), round(j.at[d, 'sp'], 4), round(j.at[d, 'off'], 4))
ev = pd.read_csv(RS / 'raw/e50_tr_official/etf_0050_events.csv'); print('    事件檔列數', len(ev)); print(ev.tail(4).to_string())
# (2)
m = pd.read_csv(CBC / '6024_貨幣總計數/EF17M01.csv.gz', dtype=str, encoding='utf-8-sig')
for fn in ['10755_貨幣總計數M1B變動因素分析/EF19M01.csv.gz', '10756_貨幣總計數M2變動因素分析/EF21M01.csv.gz']:
    a = pd.read_csv(CBC / fn, dtype=str, encoding='utf-8-sig')
    print('(2)', fn, list(a.columns)[:6], '...', len(a.columns), '欄')
# M1B 原始值：EF19M01 是否有 M1B 餘額欄可比對
a = pd.read_csv(CBC / '10755_貨幣總計數M1B變動因素分析/EF19M01.csv.gz', dtype=str, encoding='utf-8-sig')
print(a.columns.tolist())
print(a.tail(2).to_string())
print(m[['期間'] + [c for c in m.columns if 'Ｍ１Ｂ' in c or 'Ｍ２' in c]].iloc[[200, 250, 300, 380, 400, 420, 440, 450, 460, 465, 470, 473]].to_string())
# (3)
per = pd.PeriodIndex([pd.Period(f'{s[:4]}-{s[5:]}', 'M') for s in m['期間']])
g = lambda k: pd.Series(pd.to_numeric(m[[c for c in m.columns if k in c][0]].replace('-', None), errors='coerce').values, index=per)
y1, y2 = g('Ｍ１Ｂ-年增率'), g('Ｍ２-年增率'); G = y1 - y2
IDX = e[e.index <= '2026-10-22'].index; mon = pd.PeriodIndex(IDX, freq='M')
t0 = int(np.where(IDX <= '2007-12-31')[0][-1])
ex = [t0] + [int(np.where(mon == p)[0][1]) for p in pd.period_range('2008-01', '2026-10', freq='M')]
pol = pd.read_csv(CBC / '10783_中央銀行利率/EG28D01.csv.gz', dtype=str, encoding='utf-8-sig')
pd_ = pd.to_datetime(pol.iloc[:, 0], format='%Y%m%d'); pr = pd.to_numeric(pol.iloc[:, 1])
hk = list(pd_[pr.diff() > 0])
def sig(kind, t):
    L = mon[t] - 2
    if kind == 'GAP0': return int(G[L] > 0)
    if kind == 'GAPUP': return int(G[L] > G[L - 3])
    if kind == 'M1BUP': return int(y1[L] > y1[L - 3])
    if kind == 'EITHER': return int(G[L] > 0 or G[L] > G[L - 3])
    if kind == 'RATE12':
        d = IDX[t]; return int(not any(h < d and h >= d - pd.Timedelta(days=365) for h in hk))
ph = json.load(open(RS / 'agents/new06/phase1_feas.json'))['signal_stats']
for k in ['GAP0', 'GAPUP', 'M1BUP', 'EITHER', 'RATE12']:
    s = pd.Series({IDX[t]: sig(k, t) for t in ex})
    for w, (a_, b_) in {'train': ('2008-01-01', '2019-03-31'), 'valid': ('2019-04-01', '2026-10-31')}.items():
        x = s[(s.index >= a_) & (s.index <= b_)]
        mine = (round(float((x == 0).mean()), 6), int((x.diff().abs() > 0).sum()))
        theirs = (round(ph[k][w]['frac_out'], 6), ph[k][w]['n_switch'])
        print('(3)', k, w, mine, theirs, mine == theirs)
