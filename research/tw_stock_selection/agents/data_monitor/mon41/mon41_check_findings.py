#!/usr/bin/env python3
"""MON-41：把 new06/results.json、posthoc.json 印成 FINDINGS 表格的格式，供逐數字比對（只讀）；
另以自寫引擎重算 5 組事後敏感度（LAG3、WIN2、WIN4、EOP、EXEC1）。不 import 研究員程式。python3 -I -B。"""
import json, math
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection'); N6 = RS / 'agents/new06'; OUT = RS / 'agents/data_monitor/mon41'
r = json.load(open(N6 / 'results.json')); ph = json.load(open(N6 / 'posthoc.json'))
lines = []
P = lambda *a: (print(*a), lines.append(' '.join(str(x) for x in a)))
f = lambda d: f'{d["CAGR"]*100:.2f}／{d["maxDD"]*100:.2f}／{d["sharpe"]:.3f}'
for nm, c in r['cells'].items():
    s = c['strict']; st = c['stats']
    P(f'{nm:9s} {f(s["train"])}  {f(s["valid"])}  {f(s["full"])}  DSR {s["valid"]["dsr"]:.3f}  x2驗證年化 {c["x2"]["valid"]["CAGR"]*100:.2f}  '
      f'權重 {st["full"]["avg_weight_e50"]:.2f}  切換/年 {st["full"]["switches_per_year"]:.2f}  成本% {st["full"]["cost_pct_nav_per_year"]*100:.2f}  '
      f'相關 {c["corr"]["train"]["surge"]:.2f}／{c["corr"]["valid"]["surge"]:.2f}／{c["corr"]["full"]["surge"]:.2f}  vol {s["train"]["vol"]*100:.1f}/{s["valid"]["vol"]*100:.1f}/{s["full"]["vol"]*100:.1f}'
      f'  MDD窗 訓練 {s["train"]["dd_peak"]}→{s["train"]["dd_trough"]} 驗證 {s["valid"]["dd_peak"]}→{s["valid"]["dd_trough"]}')
b = r['bench']
P('0050', f(b['E50']['train']), f(b['E50']['valid']), f(b['E50']['full']), 'DSR', round(b['E50']['valid']['dsr'], 3))
P('定存', [round(b['CASH'][w]['CAGR'] * 100, 3) for w in ('train', 'valid', 'full')])
gx = r['cells']['GAPUP']['x2']; gz = r['cells']['GAPUP']['zero']
P('GAPUP x2', f(gx['train']), f(gx['valid']), f(gx['full']), 'DSR', round(gx['valid']['dsr'], 3))
P('GAPUP zero', f(gz['train']), f(gz['valid']), f(gz['full']))
P('GAPUP_H x2 valid', f(r['cells']['GAPUP_H']['x2']['valid']))
P('GAP0 bears', {k: round(v['seg_ret'] * 100, 2) for k, v in r['cells']['GAP0']['bears'].items()})
P('D1 bears 2020上半', r['cells']['D1_MA200']['bears']['2020上半'])
P('mix', {w: f(v) for w, v in r['mix_surge_5050'].items()}, 'surge', {w: f(v) for w, v in r['surge'].items()})
P('posthoc independent', ph['independent'] if not isinstance(ph['independent'], dict) else {k: v for k, v in ph['independent'].items() if not isinstance(v, (list, dict))})

# ---------------- 敏感度自寫重算
CBC = RS / 'raw/ext_macro/cbc'
def gap_of(fn):
    m = pd.read_csv(CBC / '6024_貨幣總計數' / fn, dtype=str, encoding='utf-8-sig')
    per = pd.PeriodIndex([pd.Period(f'{s[:4]}-{s[5:]}', 'M') for s in m['期間']])
    g = lambda k: pd.Series(pd.to_numeric(m[[c for c in m.columns if k in c][0]].replace('-', None), errors='coerce').values, index=per)
    return g('Ｍ１Ｂ-年增率') - g('Ｍ２-年增率')
GA, GE = gap_of('EF17M01.csv.gz'), gap_of('EF15M01.csv.gz')
e = pd.read_csv(RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', parse_dates=['date']).set_index('date')['adj']
e = e[e.index <= '2026-10-22']; IDX = e.index; E = e.values; T = len(E); mon = pd.PeriodIndex(IDX, freq='M')
dep = pd.read_csv(CBC / '10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz', encoding='utf-8-sig')
dep = dep[dep['銀行'] == '第一銀行'][['年月', '定存利率-一個月-機動']].dropna()
dps = pd.Series(dep.iloc[:, 1].astype(float).values, index=pd.PeriodIndex([pd.Period(year=int(x) // 100 + 1911, month=int(x) % 100, freq='M') for x in dep['年月']])).sort_index()
R = (1 + np.array([dps[dps.index <= p].iloc[-1] for p in mon]) / 100) ** (1 / 245) - 1
t0 = int(np.where(IDX <= '2007-12-31')[0][-1])
FEE, SLIP, TAX = 0.001425 * 0.28, 0.001, 0.001
def run(tg, k=1.0):
    ve, vc, last = 0.0, 1e7, None; nav = np.full(T, np.nan)
    for t in range(t0, T):
        if t > t0: ve *= E[t] / E[t - 1]; vc *= 1 + R[t]
        if t in tg and (last is None or tg[t] != last):
            w = tg[t]
            if w == 1 and vc > 0:
                x = vc / (1 + k * (FEE + SLIP)); c = k * max(FEE * x, 20) + k * SLIP * x
                if k * FEE * x < k * 20: x = (vc - k * 20) / (1 + k * SLIP); c = vc - x
                ve += x; vc -= x + c
            elif w == 0 and ve > 0:
                x = ve; c = k * max(FEE * x, 20) + k * (TAX + SLIP) * x; ve = 0.0; vc += x - c
            last = w
        nav[t] = ve + vc
    return pd.Series(nav[t0:], index=IDX[t0:])
def st(nav, a, b):
    pre = nav[nav.index < a]; s = pd.concat([pre.iloc[-1:], nav[(nav.index >= a) & (nav.index <= b)]]); rr = s.pct_change().iloc[1:]
    return (s.iloc[-1] / s.iloc[0]) ** (245 / len(rr)) - 1, (s / s.cummax() - 1).min(), rr.mean() / rr.std() * math.sqrt(245)
def ex_days(nth):
    o = [t0]
    for p in pd.period_range('2008-01', '2026-10', freq='M'):
        ii = np.where(mon == p)[0]; o.append(int(ii[nth - 1]))
    return o
cfg = {'LAG3': dict(lag=3), 'WIN2': dict(win=2), 'WIN4': dict(win=4), 'EOP': dict(gap='eop'), 'EXEC1': dict(nth=1), 'EXEC10': dict(nth=10)}
for nm, c in cfg.items():
    lag, win, nth, G = c.get('lag', 2), c.get('win', 3), c.get('nth', 2), (GE if c.get('gap') == 'eop' else GA)
    tg = {t: int(G[mon[t] - lag] > G[mon[t] - lag - win]) for t in ex_days(nth)}
    nav = run(tg)
    a = st(nav, '2008-01-01', '2019-03-31'); v = st(nav, '2019-04-01', '2026-10-31')
    P(f'敏感度 {nm}: 訓練 {a[0]*100:.2f}/{a[2]:.3f}/{a[1]*100:.2f}  驗證 {v[0]*100:.2f}/{v[2]:.3f}/{v[1]*100:.2f}')
(OUT / 'mon41_check_findings_out.txt').write_text('\n'.join(lines) + '\n')
