#!/usr/bin/env python3
"""MON-47 第 1 步：自寫引擎重算 MIX-03 全部格（嚴成本、凍結格成本×2、C_GAP、D_GAP_ENG），與研究員 nav_main.csv.gz／trades_main.csv.gz 逐日逐筆比對；
重算選格、K1～K4、DSR、表格。python3 -I -B mon47_recompute.py。產出 recompute_*.csv、recompute_navs.pkl（scratchpad，供後續程式重用）。"""
import sys, time, json, pickle
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mon47_lib as M  # noqa: E402

OUT = Path(__file__).resolve().parent
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon47'); SCR.mkdir(exist_ok=True)
t_ = time.time()
D = M.load(); F = M.frozen_scores(D); IDX = D['IDX']
sig = M.gap_signals(IDX, D['MONEY'])
print(f'載入 {time.time()-t_:.0f} 秒；面板 {IDX[0].date()}～{IDX[-1].date()} {len(IDX)} 日；訊號日 {len(F["S"])}；GAPUP 執行日 {len(sig)} 在場 {sum(sig.values())}；'
      f'一年期定存最後月 {D["r1y_last"]}、一個月期 {D["r1m_last"]}；0050 無價市場日 {[str(d.date()) for d in IDX[~D["EOK"]]]}')
t0 = int(np.where(IDX == M.T0)[0][0])
e50 = pd.Series(D['E50'][t0:] / D['E50'][t0] * M.CAP0, IDX[t0:])
res = {}
for n, c in M.CELLS.items():
    res[n] = M.combo(D, F, c, sig)
res['H_CASH__x2'] = M.combo(D, F, M.CELLS['H_CASH'], sig, ck=2.0)
res['D_GAP_ENG'] = M.combo(D, F, ((0, 1), (0, 0)), sig)
g6, gmk = M.new06_gap(D, D['MONEY'])
navs = {n: r['nav'] for n, r in res.items()}; navs['C_GAP'] = gmk; navs['E50'] = e50
print(f'引擎 9 條 {time.time()-t_:.0f} 秒')
# ---- 對研究員 nav_main
nm = pd.read_csv(M.AG / 'mix03/nav_main.csv.gz', parse_dates=['date']).set_index('date')
rows = []
for n, s in navs.items():
    b = nm[n].reindex(s.index)
    d = (s.round(4) - b).abs()
    rows.append(dict(series=n, n_days=len(s), max_abs_diff=float(d.max()), max_rel_diff=float((d / b.abs()).max()), n_nan=int(b.isna().sum()),
                     end_mine=float(s.iloc[-1]), end_res=float(b.iloc[-1])))
for n in M.CELLS:
    for k, col in (('fs', '__stockfrac'), ('fe', '__e50frac')):
        d = (res[n][k].round(4) - nm[n + col].reindex(res[n][k].index)).abs()
        rows.append(dict(series=n + col, n_days=len(d), max_abs_diff=float(d.max())))
d = (res['H_CASH']['state'] - nm['GAP_state']).abs()
rows.append(dict(series='GAP_state', n_days=len(d), max_abs_diff=float(d.max())))
cmp_ = pd.DataFrame(rows); cmp_.to_csv(OUT / 'recompute_nav_compare.csv', index=False)
print(cmp_.to_string())
# NEW-06 正式 GAPUP 欄
n6 = pd.read_csv(M.AG / 'new06/nav_main.csv.gz', usecols=['date', 'GAPUP'], parse_dates=['date']).set_index('date')['GAPUP']
print('自寫 NEW-06 引擎 vs agents/new06/nav_main GAPUP 最大差', float((g6 - n6.reindex(g6.index)).abs().max()), '元')
m2 = pd.read_csv(M.AG / 'mix02/nav_main.csv.gz', usecols=['date', 'P_TMVG_L200_M52_N10Q'], parse_dates=['date']).set_index('date').iloc[:, 0]
print('自寫 C_SEL vs agents/mix02/nav_main 凍結格 最大差', float((navs['C_SEL'].round(2) - m2.reindex(navs['C_SEL'].index)).abs().max()), '元')
# ---- 交易逐筆（凍結 H_CASH）
tr = res['H_CASH']['trades'].copy()
tr['code'] = D['COLS'][tr['j'].to_numpy()]; tr['ent_date'] = IDX[tr['t_in'].to_numpy()].strftime('%Y-%m-%d'); tr['exit_date'] = IDX[tr['t_out'].to_numpy()].strftime('%Y-%m-%d')
tm = pd.read_csv(M.AG / 'mix03/trades_main.csv.gz', dtype={'code': str})
a = tr[['code', 'ent_date', 'exit_date', 'cost', 'proceeds', 'closed']].round(2).sort_values(['ent_date', 'code', 'exit_date']).reset_index(drop=True)
b = tm.sort_values(['ent_date', 'code', 'exit_date']).reset_index(drop=True)
same_keys = (len(a) == len(b)) and (a[['code', 'ent_date', 'exit_date']].values == b[['code', 'ent_date', 'exit_date']].astype(str).values).all()
print(f'交易筆數 自寫 {len(a)}／研究員 {len(b)}；代號進出日全同 {same_keys}；cost 最大差 {float((a["cost"]-b["cost"]).abs().max()) if same_keys else "NA"}；'
      f'proceeds 最大差 {float((a["proceeds"]-b["proceeds"]).abs().max()) if same_keys else "NA"}')
a.to_csv(OUT / 'recompute_trades_hcash.csv', index=False)
# ---- 表
tab = []
for n, s in navs.items():
    for w, ab in M.WINS.items():
        x = M.st(s, *ab); tab.append(dict(cell=n, win=w, **x))
tab = pd.DataFrame(tab); tab.to_csv(OUT / 'recompute_table.csv', index=False)
R = json.load(open(M.AG / 'mix03/results.json'))
dif = []
for _, r in tab.iterrows():
    if r['cell'] in R['table']:
        q = R['table'][r['cell']][r['win']]
        dif.append(max(abs(r['cagr'] - q['cagr']), abs(r['mdd'] - q['mdd']), abs(r['sharpe'] - q['sharpe'])))
print(f'表格 {len(dif)} 列 × 年化／MDD／Sharpe 與 results.json 最大差 {max(dif):.2e}')
piv = tab.pivot(index='cell', columns='win', values=['cagr', 'mdd', 'sharpe'])
print((piv * 1).round(4).to_string())
# ---- 選格、判定
trs = {n: tab[(tab.cell == n) & (tab.win == 'train')]['sharpe'].iloc[0] for n in M.HYB}
top3 = sorted(M.HYB, key=lambda n: (-trs[n], n))[:3]
tus = {n: tab[(tab.cell == n) & (tab.win == 'tune')]['sharpe'].iloc[0] for n in top3}
pick = sorted(top3, key=lambda n: (-tus[n], n))[0]
print('訓練 Sharpe', {k: round(v, 3) for k, v in trs.items()}, '前 3', top3, '調校', {k: round(v, 3) for k, v in tus.items()}, '凍結', pick)
sb = M.st(e50, *M.OOS)
s1 = M.st(navs[pick], *M.OOS, nt=4739); s2 = M.st(navs['H_CASH__x2'], *M.OOS)
k1, k2 = M.kchk(s1, sb), M.kchk(s2, sb)
print(f"凍結樣本外 {s1['cagr']:.6f}／{s1['mdd']:.6f}／{s1['sharpe']:.6f}；×2 {s2['cagr']:.6f}／{s2['mdd']:.6f}／{s2['sharpe']:.6f}；0050 {sb['cagr']:.6f}／{sb['mdd']:.6f}／{sb['sharpe']:.6f}")
print('K 嚴', k1, '×2', k2, 'K4', all(k2.values()))
for nt in (4733, 4739, 4745):
    print(f'DSR N={nt}: {M.st(navs[pick], *M.OOS, nt=nt)["dsr"]:.5f}')
print('results.json DSR', R['verdict']['oos_strict'].get('dsr'))
# 對照格成本×2
x2 = {}
for n in ('C_SEL', 'C_5050'):
    x2[n] = M.st(M.combo(D, F, M.CELLS[n], sig, ck=2.0)['nav'], *M.OOS)
x2['C_GAP'] = M.st(M.new06_gap(D, D['MONEY'], ck=2.0)[1], *M.OOS)
for n, v in x2.items():
    q = R['x2'][n]['oos']
    print(f"×2 {n} 樣本外 {v['cagr']:.4f}／{v['mdd']:.4f}／{v['sharpe']:.3f}（results {q['cagr']:.4f}／{q['mdd']:.4f}／{q['sharpe']:.3f}）")
pickle.dump(dict(navs=navs, res={k: dict(nav=v['nav'], fs=v['fs'], fe=v['fe'], state=v['state'], trades=v['trades'], cost=v['cost'], buy=v['buy'], elog=v['elog'])
                                for k, v in res.items()}, sig=sig, g6=g6), open(SCR / 'navs.pkl', 'wb'))
print(f'完成 {time.time()-t_:.0f} 秒')
