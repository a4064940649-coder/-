#!/usr/bin/env python3
"""MON-41 機制評估（描述）：GAPUP 是否實質為「落後的市場活絡度／價格動能」。不 import 研究員程式。python3 -I -B。
1) 證券劃撥存款對 M1B 年增率的貢獻率（10749 檔；該欄是每列唯一含小數點的欄位，可無歧義解析）與 gap 變化的關係；
2) GAPUP 執行日訊號與 0050 動能／均線訊號（執行日前一交易日可得）的一致率與相關；
3) Δgap(L, L−3) 與 0050 在資料月 L−3～L 期間報酬（同期）的相關。"""
import gzip, math
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection'); OUT = RS / 'agents/data_monitor/mon41'
CBC = RS / 'raw/ext_macro/cbc'
lines = []
P = lambda *a: (print(*a), lines.append(' '.join(str(x) for x in a)))

m = pd.read_csv(CBC / '6024_貨幣總計數/EF17M01.csv.gz', dtype=str, encoding='utf-8-sig')
per = pd.PeriodIndex([pd.Period(f'{s[:4]}-{s[5:]}', 'M') for s in m['期間']])
col = lambda key: pd.Series(pd.to_numeric(m[[c for c in m.columns if key in c][0]].replace('-', None), errors='coerce').values, index=per)
y1 = col('Ｍ１Ｂ-年增率'); y2 = col('Ｍ２-年增率'); GAP = y1 - y2
# 1) 證券劃撥存款貢獻率
raw = gzip.open(CBC / '10749_證券劃撥存款/證券劃撥上網資料.csv.gz', 'rt', encoding='utf-8-sig').read().splitlines()
ct = {}
bad = 0
for ln in raw[1:]:
    tok = ln.split(',')
    ym = tok[0]
    dec = [x for x in tok[1:] if '.' in x]
    if len(dec) != 1:
        bad += 1; continue
    y, mo = ym.split('/')
    ct[pd.Period(year=int(y) + 1911, month=int(mo), freq='M')] = float(dec[0])
ct = pd.Series(ct).sort_index()
P(f'證券劃撥貢獻率：{len(ct)} 月（{ct.index[0]}～{ct.index[-1]}），無法解析 {bad} 列')
df = pd.DataFrame({'gap': GAP, 'm1b': y1, 'm2': y2, 'sec_contrib': ct}).loc['2004-01':'2026-10'].dropna()
df['m1b_ex_sec'] = df['m1b'] - df['sec_contrib']
df['gap_ex_sec'] = df['m1b_ex_sec'] - df['m2']
df['dgap3'] = df['gap'] - df['gap'].shift(3)
df['dsec3'] = df['sec_contrib'] - df['sec_contrib'].shift(3)
df['dgapx3'] = df['gap_ex_sec'] - df['gap_ex_sec'].shift(3)
d = df.dropna()
P(f'2004～2026：Δgap(3月) 與 Δ證券劃撥貢獻(3月) 相關 {d.dgap3.corr(d.dsec3):.3f}；Δgap 符號與 Δ扣除劃撥後缺口 符號一致 {(np.sign(d.dgap3) == np.sign(d.dgapx3)).mean():.3f}')
P(f'證券劃撥貢獻率 平均 {df.sec_contrib.mean():.2f} 點；M1B 年增率平均 {df.m1b.mean():.2f}；貢獻率標準差 {df.sec_contrib.std():.2f}，M1B 年增率標準差 {df.m1b.std():.2f}')
var_share = d.dsec3.cov(d.dgap3) / d.dgap3.var()
P(f'Δgap 變異中可由 Δ劃撥貢獻 線性解釋（迴歸係數×）: beta {var_share:.3f}，R² {d.dgap3.corr(d.dsec3)**2:.3f}')

# 2) 與價格動能的關係
e = pd.read_csv(RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', parse_dates=['date']).set_index('date')['adj']
e = e[e.index <= '2026-10-22']
IDX = e.index; E = e.values; mon = pd.PeriodIndex(IDX, freq='M')
t0 = int(np.where(IDX <= '2007-12-31')[0][-1])
ex = [t0] + [int(np.where(mon == p)[0][1]) for p in pd.period_range('2008-01', '2026-10', freq='M')]
rows = []
for t in ex:
    L = mon[t] - 2
    g = int(GAP[L] > GAP[L - 3])
    ma = int(E[t - 1] > E[t - 200:t].mean())
    r3 = E[t - 1] / E[t - 1 - 63] - 1; r6 = E[t - 1] / E[t - 1 - 126] - 1; r12 = E[t - 1] / E[t - 1 - 245] - 1
    # 資料月 L−3 月底 → L 月底 的 0050 報酬（同期市場）
    a = e[e.index <= (L - 3).to_timestamp(how='end')].iloc[-1]; b = e[e.index <= L.to_timestamp(how='end')].iloc[-1]
    # 執行日之後 1 個月報酬（到下個執行日）
    rows.append(dict(date=IDX[t], gapup=g, ma200=ma, mom3=int(r3 > 0), mom6=int(r6 > 0), mom12=int(r12 > 0), r3=r3, r6=r6, dgap=GAP[L] - GAP[L - 3], r_same=b / a - 1))
x = pd.DataFrame(rows).set_index('date')
x['fwd'] = [E[ex[i + 1]] / E[ex[i]] - 1 if i + 1 < len(ex) else np.nan for i in range(len(ex))]
for nm_, s in [('全期', x.index >= '2008-01-01'), ('訓練', (x.index >= '2008-01-01') & (x.index < '2019-04-01')), ('驗證', x.index >= '2019-04-01')]:
    y = x[s]
    P(f'{nm_}（{len(y)} 個執行日）：GAPUP 與 MA200 一致 {(y.gapup == y.ma200).mean():.3f}（phi {y.gapup.corr(y.ma200):+.3f}）；'
      f'與 3 月動能一致 {(y.gapup == y.mom3).mean():.3f}（phi {y.gapup.corr(y.mom3):+.3f}）；6 月 {(y.gapup == y.mom6).mean():.3f}（{y.gapup.corr(y.mom6):+.3f}）；'
      f'12 月 {(y.gapup == y.mom12).mean():.3f}（{y.gapup.corr(y.mom12):+.3f}）')
    P(f'   Δgap 與 同期（資料月 L−3～L）0050 報酬 相關 {y.dgap.corr(y.r_same):+.3f}；與執行日前 3 月報酬 {y.dgap.corr(y.r3):+.3f}；與執行後 1 月報酬 {y.dgap.corr(y.fwd):+.3f}')
    P(f'   GAPUP 看多月 0050 次月平均報酬 {y[y.gapup == 1].fwd.mean()*100:+.2f}%（{(y.gapup == 1).sum()} 月）、看空月 {y[y.gapup == 0].fwd.mean()*100:+.2f}%（{(y.gapup == 0).sum()} 月）')
# 扣除劃撥存款後的 GAPUP 訊號與原訊號一致率
gx = df['gap_ex_sec']
agree = []
for t in ex[1:]:
    L = mon[t] - 2
    if L in gx.index and (L - 3) in gx.index:
        agree.append((IDX[t], int(GAP[L] > GAP[L - 3]), int(gx[L] > gx[L - 3])))
ag = pd.DataFrame(agree, columns=['date', 'orig', 'ex_sec']).set_index('date')
for nm_, s in [('訓練', ag.index < '2019-04-01'), ('驗證', ag.index >= '2019-04-01')]:
    P(f'扣除證券劃撥貢獻後的 GAPUP 訊號與原訊號一致率（{nm_}）：{(ag[s].orig == ag[s].ex_sec).mean():.3f}')
x.to_csv(OUT / 'mechanism_exec_days.csv')
(OUT / 'mon41_mechanism_out.txt').write_text('\n'.join(lines) + '\n')
