#!/usr/bin/env python3
"""MON-39 任務二：scope_trades.csv 中跨越部位的淨值影響近似。python3 -I -B mon39_scope_impact.py → scope_impact_est.csv
近似：持有跨越＝部位值以進場成本代替 × 錯誤日報酬；恢復日開盤賣出＝賣出所得反推前一日部位值 × (開盤÷停止前收盤 − 開盤÷重建參考價)。
÷ 該格前一交易日淨值（各題 nav 檔）＝一次性淨值高估比例。只描述，不重跑任何回測。"""
from pathlib import Path
import numpy as np, pandas as pd

AG = Path('/home/user/-/research/tw_stock_selection/agents'); OUT = Path(__file__).resolve().parent
cases = pd.read_csv(OUT / 'panel_rule_b_cases.csv', dtype={'code': str}).set_index(['code', 'date'])
S = pd.read_csv(OUT / 'scope_trades.csv', dtype={'code': str})
S = S[S['file'] != 'new03/monitor/m02_trades_D1_all.csv.gz'].drop_duplicates(['file', 'code', 'date', 'ent_date', 'exit_date', 'cost'])
navf = {'swing01/trades_main.csv.gz': 'swing01/nav_main.csv.gz', 'new03/trades_main.csv.gz': 'new03/nav_main.csv.gz',
        'long_s11/trades_main.csv.gz': 'long_s11/nav_main.csv.gz', 's77_rule_from_early_period/trades.csv.gz': 's77_rule_from_early_period/nav_s77.csv.gz'}
out = []
for f, g in S.groupby('file'):
    t = pd.read_csv(AG / f, dtype={'code': str})
    n = pd.read_csv(AG / navf[f], parse_dates=[0]); n = n.set_index(n.columns[0])
    seen = set()
    for _, r in g.iterrows():
        x = t[(t['code'] == r['code']) & (t['ent_date'] == r['ent_date']) & (t['exit_date'] == r['exit_date']) & (np.isclose(t['cost'], r['cost']))]
        for _, y in x.iterrows():
            col = y.get('cell', y.get('run', ''))
            if (col, r['code'], r['date'], y['cost']) in seen:
                continue
            seen.add((col, r['code'], r['date'], y['cost']))
            c = cases.loc[(r['code'], r['date'])]
            sold = r['exit_date'] == r['date']
            if sold:
                v = y['proceeds'] / (c['open'] / c['prev_close']) / 0.993; e = c['open'] / c['prev_close'] - c['open'] / c['ref_rebuilt']
            else:
                v = y['cost']; e = c['err']
            cand = [k for k in n.columns if str(col) == str(k)] or [k for k in n.columns if str(col) and str(col) in str(k)]
            nv = float(n[cand[0]].loc[:r['date']].iloc[-2]) if cand else np.nan
            out.append(dict(file=f, cell=col, code=r['code'], date=r['date'], type='恢復日開盤賣出' if sold else '持有跨越', v_est=round(v), err=round(e, 4),
                            dNAV_est=round(v * e), nav_col=cand[0] if cand else '', nav_prev=round(nv) if np.isfinite(nv) else None,
                            dNAV_pct=(v * e / nv) if np.isfinite(nv) else None))
O = pd.DataFrame(out); O.to_csv(OUT / 'scope_impact_est.csv', index=False, float_format='%.6f')
print(O.to_string())
