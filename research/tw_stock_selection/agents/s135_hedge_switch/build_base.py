#!/usr/bin/env python3
"""S135 第 0 步（照抄 S134 build_base.py，只改快取路徑與輸出資料夾）。原 S134 第 0 步：用 S132 框架（正式引擎）跑一次正式 SURGE，額外記錄「每日開盤時的帳戶市值」（navO），
供後面的部位層開關使用（換倉在開盤成交，所以隔夜漲跌歸舊權重、盤中歸新權重）。
不改任何正式規則：只在 simulate_s10 的每日迴圈開頭插一行紀錄（eq_now(t)，開盤估值、交易前）。
驗收：收盤淨值和 navs_official.csv.gz 的 E0|W10_70 逐日相同。輸出 base_daily.csv.gz（本資料夾）。
python3 -I -B build_base.py"""
import sys, inspect, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 's132_combo'))
import combo_engine as CE
CE.SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s135_cache')
CE.CACHE = CE.SCR

ctx = CE.setup_official()
s10 = ctx.s10lib
src = inspect.getsource(s10.simulate_s10)
anchor = "        sold_today = set()\n"
assert src.count(anchor) == 1
src = src.replace(anchor, "        _HOOK['navO'][t] = eq_now(t)\n" + anchor)
ns = dict(s10.__dict__)
ns['_HOOK'] = {'navO': {}}
exec(compile(src, 'simulate_s10_hooked', 'exec'), ns)
Sg = CE.make_signal_combo(ctx)
nav, lg, st = ns['simulate_s10'](ctx.P, Sg, ctx.U, sat_w=0.7, sizing='W10', lock=False, cost=ctx.COSTS['strict'], capital=1e6)
P = ctx.P
navO = pd.Series(ns['_HOOK']['navO']).sort_index()
navO.index = P.IDX[navO.index.values]
off = pd.read_csv(CE.NAV, parse_dates=['date']).set_index('date')
d = pd.DataFrame({'navC': nav, 'navO': navO, 'stockfrac': st['stockfrac']})
d['e50C'] = pd.Series(P.E50, index=P.IDX).reindex(d.index)
d['e50O'] = pd.Series(P.E50O, index=P.IDX).reindex(d.index)
common = d.index.intersection(off.index)
diff = float((d.loc[common, 'navC'] - off.loc[common, CE.SURGE_COL]).abs().max())
r50 = d['e50C'].pct_change(); r50o = off['0050'].pct_change().reindex(d.index)
diff50 = float((r50 - r50o).abs().max())
exec_days = sorted(int(x['k']) + 1 for x in Sg['info'])
d['exec_day'] = False
d.loc[d.index.intersection(P.IDX[[k for k in exec_days if k < P.T]]), 'exec_day'] = True
d['sig_day'] = False
d.loc[P.IDX[[int(x['k']) for x in Sg['info']]], 'sig_day'] = True
d.index.name = 'date'
d.to_csv(HERE / 'base_daily.csv.gz', float_format='%.10g')
cst = ctx.COSTS['strict']
info = dict(n_days=len(d), start=str(d.index[0].date()), end=str(d.index[-1].date()), max_abs_diff_vs_official=diff,
            n_common=len(common), e50_ret_maxdiff=diff50, n_exits=int((lg['why'] != 'open_end').sum()),
            n_exec_days=int(d['exec_day'].sum()), costs_strict={k: (float(v) if np.isscalar(v) else str(v)) for k, v in cst.items()},
            FEE=float(s10.FEE), TAX=float(s10.TAX), TAX_ETF=float(s10.TAX_ETF), MINFEE=float(s10.MINFEE),
            mean_stockfrac=float(d['stockfrac'].mean()), navO_nan=int(d['navO'].isna().sum()))
json.dump(info, open(HERE / 'base_check.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(info, ensure_ascii=False, indent=1))
