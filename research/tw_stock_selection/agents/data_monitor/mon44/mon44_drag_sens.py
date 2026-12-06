#!/usr/bin/env python3
"""MON-44 敏感度：把「原題 0050 進出成本」從本體扣回（偏保守的量化），重跑 W1／W3／W5／W6 驗證段。python3 -I -B mon44_drag_sens.py
沿用 MON-44 自寫 mon44_recompute.py 的函式（runpy 執行、輸出丟棄）；不 import 研究員程式。
成本＝當日淨流量×(流入 0.09%／流出 0.19%)÷1.23（÷1.23：把研究員近似費率校正到各原題 results.json engine.e50_cost 實際總額，見 MON44 報告），除以前一日淨值，加回本體日報酬。"""
import io, contextlib, runpy
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
with contextlib.redirect_stdout(io.StringIO()):
    G = runpy.run_path(str(HERE / 'mon44_recompute.py'), run_name='mon44')
AG = G['AG']; IDX = G['IDX']; Bdf = G['Bdf'].copy(); Fdf = G['Fdf']; KEYS = G['KEYS']; start = G['start']; cost = G['cost']
sim, wtab, stat, METH, NAV = G['sim'], G['wtab'], G['stat'], G['METH'], G['NAV']
src = {'S1': ('swing01', 'E_M40'), 'S2': ('swing02', 'EI40X'), 'N3': ('new03', 'NDX_K5'), 'N4': ('new04', None), 'N7': ('new07', None), 'N9': ('new09', None)}
for k, (d, cell) in src.items():
    t = pd.read_csv(AG / d / 'trades_main.csv.gz')
    if cell:
        t = t[t['cell'] == cell]
    o = t.groupby('ent_date')['cost'].sum(); i = t.groupby('exit_date')['proceeds'].sum(); ix = i.index.union(o.index)
    net = i.reindex(ix, fill_value=0) - o.reindex(ix, fill_value=0); net.index = pd.to_datetime(net.index)
    c = pd.Series(np.where(net > 0, net * 0.0009, -net * 0.0019) / 1.23, net.index).reindex(IDX, fill_value=0)
    navprev = NAV[k].shift(1)
    Bdf[k] = Bdf[k] + (c / navprev).fillna(0).where(Bdf[k].notna())
b = stat(G['E50'], 'valid')
for m in ('W1_EW', 'W3_ERC', 'W5_EW_IDLE_GAPUP', 'W6_EW_IDLE_0050'):
    s0 = stat(G['sims'][m][0]['nav'], 'valid')
    tab = wtab(m, KEYS, Bdf, start); s = sim(Bdf, Fdf, KEYS, tab, cost, start, METH[m][1]); v = stat(s['nav'], 'valid')
    print(f'{m}：驗證 {s0["CAGR"]*100:.2f}% → 扣回後 {v["CAGR"]*100:.2f}%（Sh {s0["sharpe"]:.3f}→{v["sharpe"]:.3f}，MDD {v["maxDD"]*100:.2f}%）；'
          f'K1 {v["sharpe"] > b["sharpe"]} K3 {v["CAGR"] >= b["CAGR"] - 0.05}')
