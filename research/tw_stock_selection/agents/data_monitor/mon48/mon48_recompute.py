#!/usr/bin/env python3
"""MON-48 重算 1：全部 6 格＋C_SEL（嚴）、B4／C_SEL 成本×2，與 agents/mix04 的 nav_main、trades_main、switches_pick、results.json 比對。
python3 -I -B mon48_recompute.py > recompute_stdout.txt。只寫 mon48/ 下的 .csv 與 scratchpad 快取。"""
import sys, json, pickle, time
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mon48_lib as M  # noqa: E402  （監控員自寫）

MIX = M.AG / 'mix04'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon48'); SCR.mkdir(parents=True, exist_ok=True)
t_ = time.time()
D = M.load(); F = M.frozen_scores(D); EO = M.e50_open(D)
IDX = D['IDX']; t0 = int(np.where(IDX == M.T0)[0][0])
reg = M.regime(D['E50'])
print('載入', round(time.time() - t_, 1), '秒；訊號日', len(F['S']), '；環境＝frozen_scores reg_daily：', bool(np.array_equal(reg, F['reg_daily'])))
nm = pd.read_csv(MIX / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
R = json.load(open(MIX / 'results.json'))
# 環境欄（第 t 日用 t−1 收盤）
lab = pd.Series(np.r_[1, reg[:-1]], index=IDX).iloc[t0:]
print('regime_prevclose 欄差異日數（t0 之後）：', int((nm['regime_prevclose'].iloc[1:].astype(int) != lab.iloc[1:].to_numpy()).sum()))
res = {}
for n, cell in M.CELLS.items():
    res[n] = M.mix04(D, F, cell, reg, EO)
res['B4__x2'] = M.mix04(D, F, M.CELLS['B4'], reg, EO, ck=2.0)
res['C_SEL__x2'] = M.mix04(D, F, M.CELLS['C_SEL'], reg, EO, ck=2.0)
pickle.dump(dict(res=res), open(SCR / 'main.pkl', 'wb'))
rows = []
for n in list(M.CELLS) + ['B4__x2']:
    a = res[n]['nav'].round(4); b = nm[n].reindex(a.index)
    d = float((a - b).abs().max())
    x = dict(col=n, max_abs_diff_yuan=d, n_nan=int(b.isna().sum()), last_mine=float(a.iloc[-1]), last_theirs=float(b.iloc[-1]))
    if n in M.CELLS:
        x['stockfrac_maxdiff'] = float((res[n]['fs'].round(4) - nm[f'{n}__stockfrac']).abs().max())
        x['e50frac_maxdiff'] = float((res[n]['fe'].round(4) - nm[f'{n}__e50frac']).abs().max())
    rows.append(x); print(x)
pd.DataFrame(rows).to_csv(HERE / 'recompute_nav_compare.csv', index=False)
e50 = pd.Series(D['E50'], IDX).iloc[t0:]; e50 = e50 / e50.iloc[0] * M.CAP0
print('E50 欄差', float((e50.round(4) - nm['E50']).abs().max()))
# 表格
tab = []
for n in list(M.CELLS) + ['E50']:
    nv = e50 if n == 'E50' else res[n]['nav']
    for w, ab in M.WINS.items():
        s = M.st(nv, *ab); r = R['table'][n][w]
        tab.append(dict(cell=n, win=w, cagr=s['cagr'], mdd=s['mdd'], sharpe=s['sharpe'], vol=s['vol'],
                        d_cagr=s['cagr'] - r['cagr'], d_mdd=s['mdd'] - r['mdd'], d_sharpe=s['sharpe'] - r['sharpe']))
for n, src in (('B4', 'B4__x2'), ('C_SEL', 'C_SEL__x2')):
    for w, ab in M.WINS.items():
        s = M.st(res[src]['nav'], *ab); r = R['x2'][n][w]
        tab.append(dict(cell=src, win=w, cagr=s['cagr'], mdd=s['mdd'], sharpe=s['sharpe'], vol=s['vol'],
                        d_cagr=s['cagr'] - r['cagr'], d_mdd=s['mdd'] - r['mdd'], d_sharpe=s['sharpe'] - r['sharpe']))
tb = pd.DataFrame(tab); tb.to_csv(HERE / 'recompute_table.csv', index=False)
print('表格 %d 列；最大差 年化 %.2e MDD %.2e Sharpe %.2e' % (len(tb), tb.d_cagr.abs().max(), tb.d_mdd.abs().max(), tb.d_sharpe.abs().max()))
for n in M.CELLS:
    o = tb[(tb.cell == n) & (tb.win == 'oos')].iloc[0]
    print(f'  {n} 樣本外 {o.cagr*100:.2f}%／{o.mdd*100:.1f}%／{o.sharpe:.3f}')
# 選格
shtr = {n: M.st(res[n]['nav'], *M.TRAIN)['sharpe'] for n in M.SELECTABLE}
top3 = sorted(M.SELECTABLE, key=lambda n: (-shtr[n], n))[:3]
shtu = {n: M.st(res[n]['nav'], *M.TUNE)['sharpe'] for n in top3}
pick = sorted(top3, key=lambda n: (-shtu[n], n))[0]
print('訓練 Sharpe', {k: round(v, 4) for k, v in shtr.items()}, '前 3', top3, '調校', {k: round(v, 4) for k, v in shtu.items()}, '凍結', pick)
# 交易逐筆（B4）
tr = res['B4']['trades'].copy()
tr['code'] = D['COLS'][tr['j'].to_numpy()]; tr['ent_date'] = IDX[tr['t_in'].to_numpy()].strftime('%Y-%m-%d'); tr['exit_date'] = IDX[tr['t_out'].to_numpy()].strftime('%Y-%m-%d')
th = pd.read_csv(MIX / 'trades_main.csv.gz', dtype={'code': str})
mine = tr[['code', 'ent_date', 'exit_date', 'cost', 'proceeds', 'closed']].round(2).reset_index(drop=True)
print('B4 交易筆數 mine', len(mine), 'theirs', len(th))
if len(mine) == len(th):
    same_key = (mine[['code', 'ent_date', 'exit_date']].astype(str).values == th[['code', 'ent_date', 'exit_date']].astype(str).values).all()
    print('  代號／進出日逐筆相同', bool(same_key), '；cost 最大差', float((mine.cost - th.cost).abs().max()), '；proceeds 最大差', float((mine.proceeds - th.proceeds).abs().max()),
          '；closed 相同', bool((mine.closed.values == th.closed.values).all()))
mine.to_csv(HERE / 'recompute_trades_b4.csv', index=False)
# 切換
sw = res['B4']['sw']; sp = pd.read_csv(MIX / 'switches_pick.csv')
print('B4 切換次數 mine', len(sw), 'theirs', len(sp), '；t 逐筆相同', bool(len(sw) == len(sp) and (sw['t'].to_numpy() == sp['t'].to_numpy()).all()),
      '；to 相同', bool(len(sw) == len(sp) and all(str(tuple(float(v) for v in a)) == b for a, b in zip(sw['to'], sp['to']))))
okc = all(reg[t - 1] != reg[t - 2] for t in sw['t'])
print('  每次切換都在環境改變的次一交易日開盤：', okc)
for n in ('B3', 'B4', 'B6'):
    for w, ab in M.WINS.items():
        x = M.win(res[n]['nav'], *ab).index[1:]
        s_ = res[n]['sw']; ns = int(np.isin(IDX[s_['t'].to_numpy()], x).sum())
print('C_SEL 對 MIX-02 正式淨值：', end=' ')
m2 = pd.read_csv(M.AG / 'mix02/nav_main.csv.gz', usecols=['date', 'P_TMVG_L200_M52_N10Q'], parse_dates=['date']).set_index('date').iloc[:, 0]
a = res['C_SEL']['nav']; print('最大差', float((a - m2.reindex(a.index)).abs().max()), '元；缺', int(m2.reindex(a.index).isna().sum()))
print('完成', round(time.time() - t_, 1), '秒')
