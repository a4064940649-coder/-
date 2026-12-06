#!/usr/bin/env python3
"""MON-50 GAPUP 訊號獨立重算（監控員自寫；不 import NEW-06／MIX-03／DATA-06 程式）。一律 python3 -I -B。
用法：python3 -I -B mon50_signals.py <research/tw_stock_selection> <out_csv>
執行日：e50_spliced.csv 日曆（截到 2026-10-22）；t0＝≤2007-12-31 最後交易日；之後每月第 2 個交易日。資料月 L＝執行月−2。
GAPUP：gap(L) > gap(L−3) → 1（0050），否則 0（定存）；gap＝M1B 年增率 − M2 年增率。
三種資料：A＝EF17M01（NEW-06 實際讀的檔；月底數）修正值；B＝EF15M01（日平均）修正值；C＝新聞稿初值（日平均）兩端；
另 D＝L 用初值、L−3 用 EF15 修正值。分段：NEW-06 訓練 2008-01～2019-03、驗證 2019-04～2026-10；MIX-03 TRAIN 2008-01～2016-12、TUNE 2017-01～2019-03、OOS 2019-04～2026-10。
"""
import sys, os, re, gzip, io
import numpy as np, pandas as pd

RS = sys.argv[1]; OUT = sys.argv[2]
CBC = os.path.join(RS, 'raw/ext_macro/cbc/6024_貨幣總計數')

def rd(fn):
    a = pd.read_csv(io.StringIO(gzip.open(os.path.join(CBC, fn)).read().decode('utf-8-sig')), dtype=str)
    a.columns = [re.sub(r'\s', '', c) for c in a.columns]
    p = pd.PeriodIndex([pd.Period(s.replace('M', '-'), 'M') for s in a.iloc[:, 0]])
    f = lambda c: pd.to_numeric(a[c].replace('-', np.nan), errors='coerce').to_numpy(float)
    return pd.Series(f('貨幣總計數-Ｍ１Ｂ-年增率') - f('貨幣總計數-Ｍ２-年增率'), index=p)

gA = rd('EF17M01.csv.gz'); gB = rd('EF15M01.csv.gz')
v = pd.read_csv(os.path.join(RS, 'raw/ext_macro_vintage/cbc_m1b_m2_vintage.csv'), dtype=str)
gC = pd.Series(v['m1b_yoy'].astype(float).values - v['m2_yoy'].astype(float).values, index=pd.PeriodIndex(v['data_month'], freq='M'))
rel = pd.Series(pd.to_datetime(v['release_date']).values, index=gC.index)

e = pd.read_csv(os.path.join(RS, 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'), parse_dates=['date'])
days = pd.DatetimeIndex(sorted(e['date']))
days = days[days <= '2026-10-22']
t0 = days[days <= '2007-12-31'][-1]
after = days[days > t0]
per = after.to_period('M')
pos = pd.Series(1, index=after).groupby(per).cumsum().values
ex = [t0] + list(after[pos == 2])

rows = []
for d in ex:
    m = pd.Period(d, 'M'); L = m - 2
    g = lambda s, p: s.get(p, np.nan)
    rA = g(gA, L) - g(gA, L - 3); rB = g(gB, L) - g(gB, L - 3); rC = g(gC, L) - g(gC, L - 3); rD = g(gC, L) - g(gB, L - 3)
    ms = str(m)
    p_new06 = 't0' if d == t0 else ('train' if ms <= '2019-03' else 'valid')
    p_mix03 = 't0' if d == t0 else ('TRAIN' if ms <= '2016-12' else ('TUNE' if ms <= '2019-03' else 'OOS'))
    rows.append(dict(exec_date=d.date(), data_month=str(L), release_L=rel.get(L, pd.NaT).date() if L in rel.index else '',
                     days_release_to_exec=(d - rel[L]).days if L in rel.index else np.nan,
                     gapL_A=g(gA, L), gapL_B=g(gB, L), gapL_C=g(gC, L), margin_A_eop_rev=rA, margin_B_avg_rev=rB, margin_C_init=rC, margin_D_initL_avgL3=rD,
                     sig_A=int(rA > 0), sig_B=int(rB > 0), sig_C=int(rC > 0), sig_D=int(rD > 0), tie_C=int(abs(rC) < 1e-9),
                     period_new06=p_new06, period_mix03=p_mix03))
R = pd.DataFrame(rows)
R.round(6).to_csv(OUT, index=False)
print('執行日數', len(R), '首', R.exec_date.iloc[0], '末', R.exec_date.iloc[-1])
print('資料月 L 全部有初值：', R.release_L.ne('').all(), '；公布日嚴格早於執行日：', (R.days_release_to_exec > 0).all(),
      '；公布→執行天數 min/中位/max', R.days_release_to_exec.min(), R.days_release_to_exec.median(), R.days_release_to_exec.max())
print('初值邊際剛好 0（2 位小數平手，規則判 0）：', int(R.tie_C.sum()), R.loc[R.tie_C == 1, 'exec_date'].tolist())
for a, b in (('A', 'C'), ('A', 'B'), ('B', 'C'), ('B', 'D'), ('A', 'D')):
    f = R[f'sig_{a}'] != R[f'sig_{b}']
    print(f'翻轉 {a} vs {b}：{int(f.sum())}  NEW-06 分段', R[f].period_new06.value_counts().to_dict(), ' MIX-03 分段', R[f].period_mix03.value_counts().to_dict())
fAC = R.sig_A != R.sig_C; fAB = R.sig_A != R.sig_B
print('A vs C 與 A vs B 翻轉集合相同：', bool((fAC == fAB).all()))
for k in 'ABCD':
    s = R[f'sig_{k}'].values
    print(f'切換次數 {k}（相鄰執行日訊號改變，含 t0 後第一次）：', int((s[1:] != s[:-1]).sum()))
print('\n翻轉清單（A→C）：')
for _, r in R[fAC].iterrows():
    print(f"  {r.exec_date} L={r.data_month} {r.period_new06:5s} {r.period_mix03:5s} A {r.margin_A_eop_rev:+.3f} B {r.margin_B_avg_rev:+.4f} C {r.margin_C_init:+.2f}  {r.sig_A}→{r.sig_C}")
dBC = (R.margin_C_init - R.margin_B_avg_rev)
print('\n初值 vs 日平均修正值 邊際差：平均 %.4f 標準差 %.4f |差|中位 %.4f P90 %.4f 最大 %.4f' % (dBC.mean(), dBC.std(), dBC.abs().median(), dBC.abs().quantile(.9), dBC.abs().max()))
print('2020-03 執行日：', R[R.exec_date.astype(str).str.startswith('2020-03')][['exec_date', 'margin_A_eop_rev', 'margin_B_avg_rev', 'margin_C_init']].to_dict('records'))
sm = R[R.margin_C_init.abs() < 0.1]
print('初值 |邊際|<0.1：', len(sm), [(str(a), round(b, 2)) for a, b in zip(sm.exec_date, sm.margin_C_init)])
print('|邊際|<0.1 中 B 與 C 符號不同：', int((sm.sig_B != sm.sig_C).sum()))
