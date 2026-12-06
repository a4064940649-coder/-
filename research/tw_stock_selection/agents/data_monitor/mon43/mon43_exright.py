# -*- coding: utf-8 -*-
"""MON-43 除權息／減資恢復日參考價查核（不 import 研究員程式）。
1) 各價格來源（tsd 上市、tsd 上櫃、tpex_hist、asoul、data_panel）在官方除權息日（TWT49U 上市 2014-01 起、otc_exright 上櫃 2008 起）與減資恢復日
   （twse_reduce、otc_reduce）的「收盤−漲跌價差」對官方參考價：相同／等於前收（股利被當成跌幅）／等於收盤（漲跌價差 0，當日漲跌被抹掉）／其他。
2) 6 主格持有日中落在這些日子的格數與記入誤差。
3) 敏感度 S2：這些日子改用官方參考價算日報酬（並以官方參考價算漲跌停、賣出估值），重跑 6 格：選格、K1～K5。
輸出 exright_check.txt、exright_holding_days.csv。"""
import sys, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mon43_panel as MP  # noqa
import mon43_recompute as RC  # noqa
RAW = MP.RAW
out = []
def P(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); out.append(s)

D = MP.build(load_surge=False); EV, K = MP.events(D)
IDX, ci = D['IDX'], D['ci']; di = {d: i for i, d in enumerate(IDX)}
ev = []
for f in sorted(glob.glob(str(RAW / 'twt49u/twse-exright/*/*.csv.gz'))):
    x = pd.read_csv(f, dtype={'code': str}); ev.append(x[['date', 'code', 'ref_price']].assign(kind='twt49u'))
for f in sorted(glob.glob(str(RAW / 'tsd_extra/otc_exright/*/*.parquet'))):
    x = pd.read_parquet(f); ev.append(x[['date', 'code', 'ref_price']].assign(code=x.code.astype(str), kind='otc_exright'))
x = pd.read_csv(RAW / 'twse_reduce/twse_reduce_events.csv', dtype={'code': str}); ev.append(x[['date', 'code', 'ref_price']].assign(kind='twse_reduce'))
for f in sorted(glob.glob(str(RAW / 'tsd_extra/otc_reduce/*/*.parquet'))):
    x = pd.read_parquet(f); ev.append(x[['date', 'code', 'ref_price']].assign(code=x.code.astype(str), kind='otc_reduce'))
m39 = pd.read_csv(MP.RS / 'agents/data_monitor/mon39/panel_rule_b_all_reduce.csv', dtype={'code': str})
m39 = m39[m39.ref_ok.astype(str) == 'True']
ev.append(m39[['date', 'code', 'ref_rebuilt']].rename(columns={'ref_rebuilt': 'ref_price'}).assign(kind='mon39_reduce'))
EVX = pd.concat(ev, ignore_index=True); EVX['date'] = pd.to_datetime(EVX.date.astype(str))
EVX = EVX[EVX.code.isin(ci) & EVX.date.isin(di) & (EVX.ref_price > 0)].drop_duplicates(['code', 'date'], keep='first')
t = EVX.date.map(di).to_numpy(); j = EVX.code.map(ci).to_numpy()
EVX['src'] = D['SRC'][t, j]; EVX['mkt_src'] = np.select([EVX.src == 0, EVX.src == 1, EVX.src == 2, EVX.src == 3], ['tsd', 'tpex_hist', 'asoul', 'dpanel'], 'none')
EVX['close'] = D['C'][t, j]; EVX['prev'] = D['PREV'][t, j]; EVX['eng_ref'] = D['REF'][t, j]; EVX['R_eng'] = D['R'][t, j]
EVX['R_off'] = EVX.close / EVX.ref_price - 1
tol = lambda a, b: np.abs(a - b) <= 0.0051 + 1e-9
EVX['cat'] = np.select([~np.isfinite(EVX.close), tol(EVX.eng_ref, EVX.ref_price), tol(EVX.eng_ref, EVX.prev), tol(EVX.eng_ref, EVX.close)],
                       ['無成交', '＝官方參考價', '＝前收（股利/減資當成漲跌）', '＝收盤（漲跌價差 0）'], '其他')
EVX['mkt'] = np.where(EVX.kind.isin(['otc_exright', 'otc_reduce']), 'tpex', 'twse')
tb = EVX.groupby(['kind', 'mkt_src', 'cat']).size().unstack(fill_value=0)
P('官方除權息／減資日：引擎參考價分類（列＝事件表×價格來源）'); P(tb.to_string())
# 年份 × 類別（上櫃除權息）
y = EVX[EVX.kind == 'otc_exright']
P('上櫃除權息日分年：'); P(y.groupby([y.date.dt.year, 'cat']).size().unstack(fill_value=0).to_string())
# 持有日
key = {(di[d], ci[c]): k for d, c, k in zip(EVX.date, EVX.code, EVX.index)}
rows = []
logs = {}
for cell in RC.CELLS:
    E = RC.entries(D, K, cell); nav, lg, st = RC.run(D, E); logs[cell] = (E, lg)
    for r in lg.itertuples():
        for tt in range(int(r.ent_t) + 1, int(r.exit_t) + 1):
            k = key.get((tt, int(r.j)))
            if k is not None:
                e = EVX.loc[k]; rows.append(dict(cell=cell, case_id=r.case_id, date=e.date.date(), code=e.code, kind=e['kind'], cat=e['cat'], R_eng=e['R_eng'], R_off=e['R_off'],
                                                  err=e['R_eng'] - e['R_off']))
H = pd.DataFrame(rows); H.to_csv(HERE / 'exright_holding_days.csv', index=False)
P('6 格持有日中落在官方除權息／減資日：'); P(H.groupby(['cell', 'cat']).agg(n=('err', 'size'), sum_err=('err', 'sum')).to_string())
# S2：改用官方參考價
D2 = dict(D); R2 = D['R'].copy(); REF2 = D['REF'].copy()
ok = np.isfinite(EVX.close.to_numpy()) & (EVX.cat.to_numpy() != '＝官方參考價')
t2, j2 = t[ok], j[ok]
R2[t2, j2] = EVX.R_off.to_numpy()[ok]; REF2[t2, j2] = EVX.ref_price.to_numpy()[ok]
LU2, LD2 = D['LU'].copy(), D['LD'].copy()
cut = np.searchsorted(IDX.values, np.datetime64('2015-06-01'))
for a, b in ((t2 < cut, 0.07), (t2 >= cut, 0.10)):
    u, d_ = MP.lim(REF2[t2[a], j2[a]], b); LU2[t2[a], j2[a]] = u; LD2[t2[a], j2[a]] = d_
D2.update(R=R2, REF=REF2, LU=LU2, LD=LD2)
P(f'S2 改用官方參考價的格 {int(ok.sum())}')
res = {}
for cell in RC.CELLS:
    E = RC.entries(D2, K, cell); n2, l2, s2 = RC.run(D2, E)
    res[cell] = {k: RC.win(n2, *w) for k, w in RC.W.items()}; ts = RC.tstats(l2, *RC.W['valid'])
    base = RC.win(RC.run(D, logs[cell][0])[0], *RC.W['valid'])
    P(f'S2 {cell}：訓練 {res[cell]["train"]["CAGR"]*100:.2f}% Sh {res[cell]["train"]["sharpe"]:.4f}；驗證 {res[cell]["valid"]["CAGR"]*100:.2f}%（原 {base["CAGR"]*100:.2f}%）'
      f' MDD {res[cell]["valid"]["MDD"]*100:.2f}% DSR {res[cell]["valid"]["dsr"]:.4f}；全期 {res[cell]["full"]["CAGR"]*100:.2f}%；驗證前 10 占 {ts["share"]*100:.1f}%')
    if cell == 'FIRST_H20':
        x2 = RC.run(D2, E, cm=2.0)[0]; P(f'  S2 FIRST_H20 成本×2 驗證 {RC.win(x2, *RC.W["valid"])["CAGR"]*100:.2f}%')
P('S2 選格：' + max(res, key=lambda c: res[c]['train']['sharpe']))
(HERE / 'exright_check.txt').write_text('\n'.join(out) + '\n', encoding='utf-8')

# 附：進場日／出場日落在官方除權息／減資日（漲跌停判斷、賣出估值用到的參考價受影響）
out2 = []
for cell in RC.CELLS:
    E, lg = logs[cell]
    ne = sum(1 for e in E if (e['t'], e['j']) in key)
    nt = sum(1 for r in lg.itertuples() if (int(r.ent_t), int(r.j)) in key)
    nx = sum(1 for r in lg.itertuples() if (int(r.exit_t), int(r.j)) in key)
    out2.append(f'{cell}：可進場事件進場日在除權息／減資日 {ne}，實際交易進場 {nt}、出場 {nx}')
for s in out2:
    print(s)
with open(HERE / 'exright_check.txt', 'a', encoding='utf-8') as fh:
    fh.write('\n'.join(out2) + '\n')
