# -*- coding: utf-8 -*-
"""MON-40 敏感度 S5：信昌化 4725 2020-07-20 減資（彌補虧損）恢復日，tsd 漲跌價差記 0 ⇒ 研究員參考價＝當日收盤 16.10，開盤 16.10 被判可買；
官方參考價 14.64（raw/twse_reduce），漲停 16.10 ⇒ 依 PREREG 不能買。修正該格參考價後重跑 6 格。用法：python3 -I -B mon40_s5_4725.py"""
import sys
sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/data_monitor/mon40')
import numpy as np
import mon40_recompute as M
t = M.pos_of[M.pd.Timestamp('2020-07-20')]; j = M.cj['4725']
print('修正前 REF', M.REFv[t, j], 'LU', M.LU[t, j], 'R', M.Rr[t, j])
M.REFv[t, j] = 14.64; M.LU[t, j], M.LD[t, j] = [x[0] for x in M.lim(np.array([14.64]), 0.10)]
M.Rr[t, j] = M.C[t, j] / 14.64 - 1
print('修正後 REF', M.REFv[t, j], 'LU', M.LU[t, j], 'R', round(M.Rr[t, j], 4))
K = M.case_table(); out = []
for cell in M.CELLS:
    nav, lg = M.run(M.entries(K, cell))
    x = lg[lg.case_id == '4725_1']
    s = f'[S5] {cell} 訓練 {M.win(nav, *M.W["TR"])[0]*100:.2f}% Sh {M.win(nav, *M.W["TR"])[2]:.3f} 驗證 {M.win(nav, *M.W["VA"])[0]*100:.2f}% 全期 {M.win(nav, *M.W["FU"])[0]*100:.2f}%；4725：' + \
        '；'.join(f'{r.ent_date.date()}→{r.exit_date.date()} {r.ret*100:.2f}% {r.pnl:,.0f}' for r in x.itertuples())
    print(s); out.append(s)
open('/home/user/-/research/tw_stock_selection/agents/data_monitor/mon40/sens_4725.txt', 'w', encoding='utf-8').write('\n'.join(out) + '\n')
