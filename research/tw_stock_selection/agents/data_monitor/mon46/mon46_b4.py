#!/usr/bin/env python3
"""MON-46 B4：凍結格持有期間的除權息（TWT49U）、減資恢復、無成交（停牌）、|R|>50% 退路事件，抽樣核對日報酬口徑。python3 -I -B mon46_b4.py > b4_stdout.txt"""
import sys, glob
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import mon46_lib as L  # noqa: E402
D = L.load_all(); F = L.factors(D); IDX = D['IDX']; COLS = D['COLS']
sp = L.cells()['P_TMVG_L200_M52_N10Q']; r = L.run(D, F, L.score_of(F, sp), 10, 'Q'); tr = r['trades']
tw = pd.concat([pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(str(L.RAW / 'twt49u/twse-exright/*/*.csv.gz')))]); tw['date'] = pd.to_datetime(tw['date'])
rd = pd.read_csv(L.RAW / 'twse_reduce/twse_reduce_events.csv', dtype={'code': str}); rd['date'] = pd.to_datetime(rd['date'])
held = set()
for _, x in tr.iterrows():
    for t in range(int(x.t_in) + 1, int(x.t_out) + 1):
        held.add((t, int(x.j)))
ex = [(t, j) for (t, j) in held if ((tw['date'] == IDX[t]) & (tw['code'] == COLS[j])).any()] if False else None
twk = set(zip(tw['date'], tw['code'])); rdk = set(zip(rd['date'], rd['code']))
exd = sorted((t, j) for (t, j) in held if (IDX[t], COLS[j]) in twk)
red = sorted((t, j) for (t, j) in held if (IDX[t], COLS[j]) in rdk)
halt = sorted((t, j) for (t, j) in held if not D['has'][t, j])
print(f'凍結格持有日中：TWT49U 除權息 {len(exd)} 次、減資恢復 {len(red)} 次、無成交 {len(halt)} 格日')
for t, j in exd[:3] + exd[-3:]:
    row = tw[(tw['date'] == IDX[t]) & (tw['code'] == COLS[j])].iloc[-1]
    print(f'  除權息 {IDX[t].date()} {COLS[j]}：前收 {row.prev_close} 參考價 {row.ref_price} 收盤 {D["C"][t, j]} → 引擎 R {D["R"][t, j]:+.5f}；收盤÷參考價−1 {D["C"][t, j]/row.ref_price-1:+.5f}；收盤÷前收−1 {D["C"][t, j]/row.prev_close-1:+.5f}')
for t, j in red[:3]:
    row = rd[(rd['date'] == IDX[t]) & (rd['code'] == COLS[j])].iloc[-1]
    print(f'  減資 {IDX[t].date()} {COLS[j]}：參考價 {row.ref_price} 收盤 {D["C"][t, j]} → R {D["R"][t, j]:+.5f}')
for t, j in halt[:5]:
    print(f'  無成交 {IDX[t].date()} {COLS[j]}：R {D["R"][t, j]}（估值不動）')
# MON-39：2015-08 前 28 件現金減資恢復日機械跳升，凍結格／全部 142 格是否持有
cs = pd.read_csv(L.AG / 'data_monitor/mon39/panel_rule_b_cases.csv', dtype={'code': str})
dcol = [c for c in cs.columns if 'date' in c][0]; cs[dcol] = pd.to_datetime(cs[dcol])
hit = [(d, c) for d, c in zip(cs[dcol], cs['code']) if d in set(IDX) and c in D['ci'] and (int(np.where(IDX == d)[0][0]), D['ci'][c]) in held]
print(f'MON-39 減資恢復日跳升 {len(cs)} 件中，凍結格持有中遇到 {len(hit)} 件：', [(str(d.date()), c) for d, c in hit])
for d, c in hit:
    row = cs[(cs[dcol] == d) & (cs['code'] == c)].iloc[0]
    t = int(np.where(IDX == d)[0][0]); j = D['ci'][c]
    w = None
    print(f'  {c} {d.date()}：類別 {row.news_class}，記錄報酬 {row.ret_recorded:+.4f}，正確 {row.ret_correct:+.4f}，誤差 {row.err:+.4f}，rule_b {row.rule_b}；本面板 R {D["R"][t, j]:+.4f}')
    nav = r['nav']; x = tr[(tr.j == j) & (tr.t_in < t) & (tr.t_out >= t)].iloc[0]
    # 持股占淨值：用前一日部位估值近似＝成本／淨值
    print(f'    該筆 進 {IDX[int(x.t_in)].date()} 出 {IDX[int(x.t_out)].date()} 成本 {x.cost:,.0f}，前一日淨值 {nav.iloc[t - int(np.where(IDX == L.T0)[0][0]) - 1]:,.0f}')
