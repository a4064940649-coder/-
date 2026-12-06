#!/usr/bin/env python3
"""MIX-03 事後描述（正式執行之後才寫；不屬 PREREG、不改判定、不計入選格、不計試驗）。python3 -I -B -W ignore posthoc.py
起因：總監轉達 MON-46 稽核 MIX-02 發現「回撤淺主要來自容量造成的被迫閒置現金」。本程式量化 MIX-03 選中格回撤改善中，
GAPUP 擇時與容量閒置現金各占多少：同一引擎、同一訊號，只改 (a) 拿掉單筆 ≤20 日均成交值 5% 上限、(b) 帳戶 100 萬元。
只讀資料、寫 posthoc.json；不改 results.json 等正式產出。"""
import sys, json, time
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mix03lib as L  # noqa: E402
MX = L.MX

t0_ = time.time()
D = L.load_real()
IDX = D['IDX']
P = MX.prepare(D)
SC = L.sel_scores(P)
sig = L.gap_signal(D)
t0 = int(np.searchsorted(IDX.values, np.datetime64(MX.T0)))
e50 = pd.Series(D['E50C'], index=IDX); e50nav = e50.iloc[t0:] / e50.iloc[t0] * L.CAPITAL
sb = L.stats(e50nav, *L.OOS)
CELLS = ['H_CASH', 'C_SEL', 'H_MIX', 'C_5050']
VARS = {'正式（1,000 萬、5% 上限）': (1e7, 0.05), '拿掉成交值上限（1,000 萬）': (1e7, 1e12), '100 萬（5% 上限）': (1e6, 0.05)}
out = {}
for vn, (cap, pct) in VARS.items():
    MX.CAP_PCT = pct
    out[vn] = {}
    for n in CELLS:
        r = L.simulate(D, P, SC, L.CELLS[n], sig, capital=cap)
        w = MX.window(r['nav'], *L.OOS).index[1:]
        st = r['state'].loc[w]
        s = L.stats(r['nav'], *L.OOS)
        on = (st.shift(1) == 1) & (st == 1)
        out[vn][n] = dict(oos=s, full=L.stats(r['nav'], *L.FULL), K=L.kchk(s, sb),
                          avg_stock_frac=float(r['frac'].loc[w].mean()), avg_e50_frac=float(r['frac_e'].loc[w].mean()),
                          avg_stock_frac_when_on=float(r['frac'].loc[w][on].mean()))
        print(f"{vn} {n}：樣本外 {s['cagr']:.4f}／MDD {s['mdd']:.4f}／Sharpe {s['sharpe']:.3f}；股票 {out[vn][n]['avg_stock_frac']:.3f}"
              f"（在場時 {out[vn][n]['avg_stock_frac_when_on']:.3f}）0050 {out[vn][n]['avg_e50_frac']:.3f}；K {out[vn][n]['K']}", flush=True)
MX.CAP_PCT = 0.05
# 回撤改善拆解（樣本外 MDD，百分點）
f, u = out['正式（1,000 萬、5% 上限）'], out['拿掉成交值上限（1,000 萬）']
dec = dict(e50_mdd=sb['mdd'],
           sel_capped=f['C_SEL']['oos']['mdd'], sel_uncapped=u['C_SEL']['oos']['mdd'],
           hcash_capped=f['H_CASH']['oos']['mdd'], hcash_uncapped=u['H_CASH']['oos']['mdd'])
dec['total_improve_vs_e50_pp'] = (dec['hcash_capped'] - dec['e50_mdd']) * 100
dec['gap_timing_pp_uncapped'] = (dec['hcash_uncapped'] - dec['sel_uncapped']) * 100      # 全曝險下，加 GAPUP 的回撤改善
dec['capacity_cash_pp_in_hcash'] = (dec['hcash_capped'] - dec['hcash_uncapped']) * 100   # 同為 H_CASH，容量閒置造成的改善
dec['uncapped_hcash_vs_e50_pp'] = (dec['hcash_uncapped'] - dec['e50_mdd']) * 100
print('回撤拆解（pp）：', {k: round(v * (1 if k.endswith('pp') or 'pp' in k else 100), 2) for k, v in dec.items()}, flush=True)
json.dump(dict(note='事後描述，不改判定、不計試驗、不計入選格', e50_oos=sb, variants=out, mdd_decomposition=dec,
               runtime_sec=round(time.time() - t0_, 1)), open(HERE / 'posthoc.json', 'w'), ensure_ascii=False, indent=1,
          default=lambda o: o.item() if hasattr(o, 'item') else str(o))
print(f'完成 {time.time() - t0_:.1f} 秒 → posthoc.json')
