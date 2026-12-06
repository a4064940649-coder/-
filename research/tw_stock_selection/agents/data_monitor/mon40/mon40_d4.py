# -*- coding: utf-8 -*-
"""MON-40：用自寫引擎（mon40_recompute.py）重算 A_T20 的 D4 禁買（驗證段新台幣損益／報酬率前 5／10，原持有期間全程禁買、名額遞補）、
容量 3,000 萬／1 億、驗證段 DSR（longlib.dsr，N=4,539）、與 SURGE 相關。用法：python3 -I -B mon40_d4.py"""
import sys
sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/data_monitor/mon40')
sys.path.insert(1, '/home/user/-/research/tw_stock_selection/agents/long_base_v3')
import numpy as np, pandas as pd
import mon40_recompute as M
import longlib as LB
K = M.case_table(); E = M.entries(K, 'A_T20')
nav, lg = M.run(E)
out = []
v = lg[lg.ent_date >= '2019-04-01']
for key in ('pnl', 'ret'):
    for n in (5, 10):
        top = v.sort_values(key, ascending=False).head(n)
        ban = {(int(r.j), t) for r in top.itertuples() for t in range(int(r.ent_t), int(r.exit_t) + 1)}
        nb, lb = M.run(E, ban=ban)
        out.append(f'D4 禁 {key} 前{n}：驗證 {M.win(nb, *M.W["VA"])[0]*100:.2f}% 全期 {M.win(nb, *M.W["FU"])[0]*100:.2f}% 交易 {len(lb)} 名單 {top.case_id.tolist()}')
for cap in (3e7, 1e8):
    nc, lc = M.run(E, capital=cap)
    out.append(f'容量 {cap/1e6:.0f}m：訓練 {M.win(nc, *M.W["TR"])[0]*100:.2f}% 驗證 {M.win(nc, *M.W["VA"])[0]*100:.2f}% 全期 {M.win(nc, *M.W["FU"])[0]*100:.2f}% 交易 {len(lc)}')
s = nav.loc['2019-03-29':'2026-10-22']; r = s.pct_change().dropna()
sh = r.mean() / r.std(ddof=1) * np.sqrt(245)
out.append(f'驗證 DSR（N=4539）{LB.dsr(sh, len(r), 4539, float(r.skew()), float(r.kurt() + 3)):.4f}；Sharpe {sh:.3f}')
x = lg[lg.ent_date >= '2019-04-01']; tot = x.pnl.sum()
out.append(f'K5 驗證交易 {len(x)} 損益 {tot:,.0f} 前10 新台幣 {x.pnl.nlargest(10).sum():,.0f} 占 {x.pnl.nlargest(10).sum()/tot*100:.2f}% 報酬率口徑 {x.ret.nlargest(10).sum()/x.ret.sum()*100:.2f}%')
sg = pd.read_csv('/home/user/-/research/tw_stock_selection/agents/long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')['navC']
a = pd.concat([nav.pct_change(), sg.reindex(nav.index).pct_change()], axis=1).dropna()
out.append(f'A_T20 vs SURGE 全期相關 {a.corr().iloc[0,1]:.4f}')
# 2025-10～2026-05 回撤期間交易
y = lg[(lg.exit_date >= '2025-09-01') & (lg.ent_date <= '2026-05-15')].copy()
y['code'] = [M.COLS[j] for j in y.j]
navv = nav.reindex(y.ent_date).to_numpy()
y['buy_frac_nav'] = y.cost / navv
out.append('回撤期間交易：' + y[['code', 'ent_date', 'exit_date', 'ret', 'pnl', 'buy_frac_nav']].round(4).to_string())
print('\n'.join(out)); open('/home/user/-/research/tw_stock_selection/agents/data_monitor/mon40/d4_capacity_check.txt', 'w', encoding='utf-8').write('\n'.join(out) + '\n')
