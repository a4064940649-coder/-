#!/usr/bin/env python3
"""S119 事後診斷（驗證之後才寫，只描述、不改判定）：close 版與 open 版的差距來自哪裡。
用法：python3 -I -B posthoc.py → results_posthoc.json
"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import s119lib as L, run_s119 as R

near, allc, tw, mk = R.base()
fz = json.loads((HERE / 'FROZEN.json').read_text(encoding='utf-8'))
p = R.pos_array(tw, mk, fz['frozen_grid'])
n = len(mk.dates)
gap = np.full(n, np.nan); gap[1:] = mk.o[1:] / mk.pc[1:] - 1          # i−1 收盤 → i 開盤（同契約）
intr = np.full(n, np.nan); intr[1:] = mk.c[1:] / mk.o[1:] - 1
prev = np.r_[0.0, p[:-1]]
df = pd.DataFrame({'p': p, 'prev': prev, 'gap_next': np.r_[gap[1:], np.nan], 'intr_next': np.r_[intr[1:], np.nan]}, index=mk.dates)
# 訊號日 d：gap_next＝d 收盤 → d+1 開盤。close 版在這一晚已是新部位，open 版還是舊部位。
out = {'note': '驗證之後才算，只描述。gap_next＝訊號日收盤到隔日開盤的 TX 同契約報酬；entry＝當日由空手轉多、exit＝當日由多轉空手。'}
for lab, per in {'train': L.TRAIN, 'valid': L.VALID, 'full': ('2016-10-01', '2026-10-31')}.items():
    s = df.loc[per[0]:per[1]].dropna()
    ent = s[(s['p'] == 1) & (s['prev'] == 0)]['gap_next']; ext = s[(s['p'] == 0) & (s['prev'] == 1)]['gap_next']
    hold = s[(s['p'] == 1) & (s['prev'] == 1)]['gap_next']; flat = s[(s['p'] == 0) & (s['prev'] == 0)]['gap_next']
    yrs = len(s) / L.ANN
    o = {}
    for k, v in {'entry_nights(close 版多拿)': ent, 'exit_nights(close 版躲掉)': ext, 'holding_nights': hold, 'flat_nights': flat}.items():
        o[k] = {'n': int(len(v)), 'mean_bps': float(v.mean() * 1e4), 't': L.tstat(v), 'sum_pct': float(v.sum() * 100)}
    o['close_minus_open_gross_pp_per_year'] = float((ent.sum() - ext.sum()) / yrs * 100)
    sc = L.simulate(mk, p, 'close'); so = L.simulate(mk, p, 'open')
    a = L.series_metrics(R.cut(sc, per)['net'], yearly=False); b = L.series_metrics(R.cut(so, per)['net'], yearly=False)
    o['CAGR_close'] = a['CAGR']; o['CAGR_open'] = b['CAGR']; o['sharpe_close'] = a['sharpe']; o['sharpe_open'] = b['sharpe']
    # 最大的幾個差異夜
    d = pd.concat([ent.rename('g'), (-ext).rename('g')]).sort_values()
    o['top3_nights_favoring_close'] = {str(k.date()): round(float(v) * 100, 2) for k, v in d.iloc[-3:].items()}
    o['top3_nights_favoring_open'] = {str(k.date()): round(float(v) * 100, 2) for k, v in d.iloc[:3].items()}
    dd = (R.cut(sc, per)['net'] - R.cut(so, per)['net'])
    o['close_minus_open_net_by_year_pp'] = {str(k): round(float(v) * 100, 2) for k, v in dd.groupby(dd.index.year).sum().items()}
    out[lab] = o
# 收盤成交若滑價更大：close 版要多少點才會讓 J1／J3 翻轉（驗證期）
be = {}
for sl in (2, 5, 8, 10, 15, 20, 30):
    oo, mb = R.eval_grid(mk, p, L.VALID, k_fixed=fz['lev_k'], slip=float(sl))
    bh2 = R.bh_sim(mk)                                   # 買進持有維持 2 點
    mb2 = L.series_metrics(R.cut(bh2, L.VALID)['net'], yearly=False)
    be[f'slip{sl}'] = {'close_sharpe': oo['close']['sharpe'], 'close_levered_CAGR': oo['close']['levered']['CAGR'], 'open_sharpe': oo['open']['sharpe'],
                       'bh_sharpe_same_slip': mb['sharpe'], 'bh_sharpe_slip2': mb2['sharpe'], 'bh_CAGR_slip2': mb2['CAGR']}
out['valid_slippage_ladder(策略滑價加大)'] = be
# 2022 以外：把 2022 拿掉後的 Sharpe（驗證期）
for e in L.EXECS:
    s = R.cut(L.simulate(mk, p, e), ('2023-01-01', '2026-10-31'))['net']; b = R.cut(R.bh_sim(mk), ('2023-01-01', '2026-10-31'))['net']
    out[f'valid_ex2022_{e}'] = {'sharpe': L.series_metrics(s, yearly=False)['sharpe'], 'CAGR': L.series_metrics(s, yearly=False)['CAGR'],
                                'bh_sharpe': L.series_metrics(b, yearly=False)['sharpe'], 'bh_CAGR': L.series_metrics(b, yearly=False)['CAGR']}
(HERE / 'results_posthoc.json').write_text(json.dumps(L.rnd(out), ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(L.rnd(out), ensure_ascii=False, indent=1))
