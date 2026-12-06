# -*- coding: utf-8 -*-
"""MON-43 B4／MON-39／MON-40 查核（不 import 研究員程式）：
1) 6 主格全部交易的持有日（進場日次日～出場日）中，日報酬超過漲跌幅（>7.5%／>10.5%）或落在減資恢復日（上市 twse_reduce 2015-08 起、
   上櫃 otc_reduce 2013 起、2015-08 前上市以 MON-39 panel_rule_b_all_reduce.csv）的格，逐一列出記入報酬與官方參考價應得報酬。
2) 選中格最差 5 筆（含 5432 2009-04 −73.6%）逐日價格路徑。
3) MON-40 型問題：持有日中「前一交易日無成交」（上櫃參考價漂移）與「tsd／asoul 漲跌價差 0 而收盤≠前收」的格數；
   敏感度 S1（前一日無成交改用前一成交收盤）重跑 6 格選格與 FIRST_H20 K1～K5。
4) Q5：處置（2010-12 前）、全額交割／變更交易（2015 前）無資料期間的交易數與損益；以 2015 後實際遮罩比例描述影響。
5) 減資恢復日進場判斷（MON-40 4725 型）：進場日為減資恢復日者。
輸出 b4_check.txt、b4_flagged_days.csv、b4_worst_paths.csv。"""
import sys, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mon43_panel as MP  # noqa
import mon43_recompute as RC  # noqa  （監控員自寫引擎）
RAW = MP.RAW
out = []
def P(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); out.append(s)

D = MP.build(load_surge=False); EV, K = MP.events(D)
IDX, COLS, ci = D['IDX'], D['COLS'], D['ci']
T = D['T']; di = {d: i for i, d in enumerate(IDX)}
# 減資恢復日（官方參考價）
red = []
x = pd.read_csv(RAW / 'twse_reduce/twse_reduce_events.csv', dtype={'code': str}); red.append(x[['date', 'code', 'ref_price']].assign(src='twse_reduce'))
for f in sorted(glob.glob(str(RAW / 'tsd_extra/otc_reduce/*/*.parquet'))):
    y = pd.read_parquet(f); red.append(y[['date', 'code', 'ref_price']].assign(code=y.code.astype(str), src='otc_reduce'))
m39 = pd.read_csv(RS_ := MP.RS / 'agents/data_monitor/mon39/panel_rule_b_all_reduce.csv', dtype={'code': str})
red.append(m39[['date', 'code', 'ref_rebuilt']].rename(columns={'ref_rebuilt': 'ref_price'}).assign(src='mon39'))
RED = pd.concat(red, ignore_index=True); RED['date'] = pd.to_datetime(RED.date.astype(str)); RED = RED[RED.code.isin(ci) & RED.date.isin(di)]
RED = RED.drop_duplicates(['code', 'date'])
redset = {(di[d], ci[c]): (r, s) for d, c, r, s in zip(RED.date, RED.code, RED.ref_price, RED.src)}
P(f'減資恢復日（面板內）{len(RED)}：{RED.src.value_counts().to_dict()}')
cut = np.searchsorted(IDX.values, np.datetime64('2015-06-01'))
limv = np.where(np.arange(T) < cut, 0.075, 0.105)[:, None]
O, C, R, PREV, SRC, HAS = D['O'], D['C'], D['R'], D['PREV'], D['SRC'], D['HAS']
HASPREV = np.vstack([np.zeros((1, D['N']), bool), HAS[:-1]])

flag = []; S1cnt = 0; zchg = 0
cells = {}
for cell in RC.CELLS:
    E = RC.entries(D, K, cell); cells[cell] = E
    nav, lg, st = RC.run(D, E)
    for r in lg.itertuples():
        j = int(r.j)
        for t in range(int(r.ent_t) + 1, int(r.exit_t) + 1):
            big = HAS[t, j] and abs(R[t, j]) > limv[t, 0]
            rd = (t, j) in redset
            if big or rd:
                ref, s = redset.get((t, j), (np.nan, ''))
                corr = C[t, j] / ref - 1 if np.isfinite(ref) and ref > 0 and HAS[t, j] else np.nan
                flag.append(dict(cell=cell, case_id=r.case_id, code=COLS[j], date=IDX[t].date(), R=R[t, j], close=C[t, j], prev=PREV[t, j],
                                 src=int(SRC[t, j]), reduce_src=s, official_ref=ref, R_official=corr, trade_ret=r.ret))
            if cell == 'FIRST_H20':
                if HAS[t, j] and not HASPREV[t, j]:
                    S1cnt += 1
FL = pd.DataFrame(flag); FL.to_csv(HERE / 'b4_flagged_days.csv', index=False)
P(f'6 格持有日中 |日報酬| 超過漲跌幅或為減資恢復日的格（含重複格）：{len(FL)}；唯一 代號×日 {FL[["code", "date"]].drop_duplicates().shape[0] if len(FL) else 0}')
if len(FL):
    u = FL.drop_duplicates(['code', 'date'])
    for r in u.itertuples():
        P(f'  {r.code} {r.date} 記入 {r.R*100:+.2f}%（收 {r.close} 前收 {r.prev} 來源 {r.src}）減資表 {r.reduce_src or "-"} 官方參考價 {r.official_ref} → 應得 '
          f'{"" if not np.isfinite(r.R_official) else f"{r.R_official*100:+.2f}%"}；格 {sorted(set(FL[(FL.code == r.code) & (FL.date == r.date)].cell))}')
P(f'FIRST_H20 持有日中前一交易日無成交（MON-40 上櫃參考價漂移型）{S1cnt} 格')
# 進場日為減資恢復日
ent_red = []
for cell, E in cells.items():
    for e in E:
        if (e['t'], e['j']) in redset:
            ent_red.append((cell, e['cid'], IDX[e['t']].date(), redset[(e['t'], e['j'])]))
P(f'可進場事件的進場日落在減資恢復日：{len(ent_red)} {ent_red[:10]}')
for cell, cid, d, (ref, s) in ent_red:
    j = ci[cid.split('_')[0]]; t = di[pd.Timestamp(d)]
    from mon43_panel import lim
    u_off = lim(np.array([ref]), 0.07 if t < cut else 0.10)[0][0] if np.isfinite(ref) else np.nan
    P(f'  {cell} {cid} 進場 {d}：開盤 {O[t, j]}、引擎參考價 {D["REF"][t, j]:.4f} 漲停 {D["LU"][t, j]}；官方參考價 {ref}（{s}）漲停 {u_off}')

# 選中格最差 5 筆逐日
nav, lg, st = RC.run(D, cells['FIRST_H20'])
rows = []
for r in lg.sort_values('ret').head(5).itertuples():
    j = int(r.j)
    for t in range(int(r.ent_t) - 1, int(r.exit_t) + 1):
        rows.append(dict(case_id=r.case_id, date=IDX[t].date(), open=O[t, j], close=C[t, j], R=R[t, j], ref=D['REF'][t, j], src=int(SRC[t, j]),
                         amount=D['A'][t, j], LD=D['LD'][t, j]))
WP = pd.DataFrame(rows); WP.to_csv(HERE / 'b4_worst_paths.csv', index=False)
for cid, g in WP.groupby('case_id', sort=False):
    c0 = g.close.dropna()
    P(f'最差 {cid}：{g.date.iloc[0]}～{g.date.iloc[-1]} 收盤 {c0.iloc[0]}→{c0.iloc[-1]}（{c0.iloc[-1]/c0.iloc[0]-1:+.1%}）；|日報酬|最大 {g.R.abs().max()*100:.2f}%；'
      f'開盤≤跌停（賣不掉）日數 {int((g.open <= g.LD + 1e-9).sum())}；來源 {g.src.value_counts().to_dict()}')

# S1 敏感度
R_S1 = np.where(HAS & ~HASPREV & np.isfinite(PREV), C / PREV - 1, R)
R_S1 = np.where(np.isfinite(R_S1), R_S1, 0.0)
REF_S1 = np.where(HASPREV, D['REF'], PREV); REF_S1 = np.where(np.isfinite(REF_S1), REF_S1, D['REF'])
D2 = dict(D); D2['R'] = R_S1; D2['REF'] = REF_S1
res = {}
for cell, E in cells.items():
    n2, l2, s2 = RC.run(D2, E)
    res[cell] = {k: RC.win(n2, *w) for k, w in RC.W.items()}
    P(f'S1 {cell}：訓練 {res[cell]["train"]["CAGR"]*100:.2f}% Sh {res[cell]["train"]["sharpe"]:.4f}；驗證 {res[cell]["valid"]["CAGR"]*100:.2f}% MDD {res[cell]["valid"]["MDD"]*100:.2f}% DSR {res[cell]["valid"]["dsr"]:.4f}')
    if cell == 'FIRST_H20':
        x2, lx, sx = RC.run(D2, E, cm=2.0); P(f'  S1 FIRST_H20 成本×2 驗證 {RC.win(x2, *RC.W["valid"])["CAGR"]*100:.2f}%；K5 前 10 占 {RC.tstats(l2, *RC.W["valid"])["share"]*100:.1f}%')
P('S1 選格：' + max(res, key=lambda c: res[c]['train']['sharpe']))

# Q5：無名單資料期間
lgs = lg.copy()
a = lgs[lgs.ent_date < '2010-12-01']; b = lgs[lgs.ent_date < '2015-01-01']
P(f'Q5 FIRST_H20：處置名單無資料（進場 < 2010-12）交易 {len(a)} 筆、損益 {a.pnl.sum():,.0f}、平均 {a.ret.mean()*100:.2f}%；'
  f'全額交割／變更交易無資料（< 2015）{len(b)} 筆、損益 {b.pnl.sum():,.0f}、平均 {b.ret.mean()*100:.2f}%（均屬訓練段，不影響驗證段 K1～K5）')
# 2015 起被遮罩比例：事件訊號日在處置／全額交割名單的比率（first36、有成交、成交值與列數合格者）
k = K[K.first36]
ts = k.te.to_numpy() - 1; js = k.j.to_numpy()
base = D['HAS'][ts, js] & (np.cumsum(D['ROW'], 0)[ts, js] >= 60) & (np.nan_to_num(D['TV60'][ts, js]) >= 5e6)
dd = IDX[ts]
for lab, msk in (('2011～2014', (dd >= '2011-01-01') & (dd < '2015-01-01')), ('2015 起', dd >= '2015-01-01'), ('2008～2010-11', dd < '2010-12-01')):
    bb = base & msk
    P(f'  first36 {lab}：成交值合格 {int(bb.sum())}；其中處置遮罩 {int((D["X"][ts, js] & bb).sum())}、全額交割／變更交易遮罩 {int((D["FDX"][ts, js] & bb).sum())}')
(HERE / 'b4_check.txt').write_text('\n'.join(out) + '\n', encoding='utf-8')
