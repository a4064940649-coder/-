#!/usr/bin/env python3
"""MON-37：下櫃結清價與沒成交日估值的敏感度（自寫引擎 m02_engine）。python3 -I -B m05_settle_sensitivity.py  → stdout（tee -a m05_out.txt）
  settle='ref'：結清改用生命段最後一列官方 next_ref（不是好幾個月前的舊成交價）
  mark='ref'：沒成交日以當日列 next_ref 估值（只當淨值／回撤敏感度；同時也使結清用最後參考價）"""
import sys, json
sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/new01/monitor')
import numpy as np, pandas as pd
import m02_engine as E
W = E.W
def line(lab, nav, tr):
    v = E.stats(nav, *W['valid']); t = E.stats(nav, *W['train']); f = E.stats(nav, *W['full']); k5 = E.tstats(tr, *W['valid'])
    print(f"{lab:34s} 訓練 {t['CAGR']*100:5.2f}% Sh {t['Sharpe']:.3f} MDD {t['MDD']*100:6.2f}% | 驗證 {v['CAGR']*100:5.2f}% Sh {v['Sharpe']:.2f} MDD {v['MDD']*100:6.2f}% "
          f"前10占 {k5['top10_share']:.3f} 損益 {k5['total_pnl']/1e4:.0f}萬 | 全期 {f['CAGR']*100:5.2f}% MDD {f['MDD']*100:.2f}%", flush=True)
    return dict(train=t, valid=v, full=f, k5=k5)
res = {}
for name, (U, TP) in E.cells.items():
    for lab, kw in (('原規則', {}), ('結清用最後參考價', dict(settle='ref')), ('參考價估值+結清', dict(mark='ref'))):
        nav, tr, _ = E.run(U, TP, **kw)
        res[(name, lab)] = line(f'{name} {lab}', nav, tr)
        if name == 'P101_TP120' and lab == '原規則':
            base_tr = tr
        if name == 'P101_TP120' and lab == '結清用最後參考價':
            ref_tr = tr
    nav2, tr2, _ = E.run(U, TP, cost=2.0, settle='ref'); res[(name, 'x2 結清參考價')] = line(f'{name} ×2 結清用最後參考價', nav2, tr2)
for lab in ('原規則', '結清用最後參考價', '參考價估值+結清'):
    el = {n: res[(n, lab)] for n in E.cells}
    s = sorted(el, key=lambda n: (-el[n]['train']['Sharpe'], -el[n]['train']['CAGR']))[0]
    print(f'選格（{lab}）：{s}（訓練 Sharpe {el[s]["train"]["Sharpe"]:.3f}）')
# 驗證段前 10 大新台幣獲利交易明細（原規則 vs 結清參考價）
for lab, tr in (('原規則', base_tr), ('結清用最後參考價', ref_tr)):
    x = tr[tr.ent_date >= pd.Timestamp('2019-05-01')].sort_values('pnl', ascending=False).head(10)
    print(f'\n驗證段前 10 大（{lab}）：'); print(x[['code', 'ent_date', 'exit_date', 'why', 'epx', 'xpx', 'ret', 'pnl']].to_string(index=False))
# 全部結清：最後成交價 vs 最後參考價差異
s = base_tr[base_tr.why == 'settle'].copy()
s['ref'] = [E.LASTREF[j] for j in s['j']]
s['diff'] = s['xpx'] - s['ref']
print('\n結清 126 筆：最後成交價−最後參考價 分位', s['diff'].quantile([0, .05, .5, .95, 1]).round(3).to_dict(), '；|差|>5 的筆數', int((s['diff'].abs() > 5).sum()))
print(s[s['diff'].abs() > 3][['code', 'exit_date', 'xpx', 'ref', 'pnl']].to_string(index=False))
