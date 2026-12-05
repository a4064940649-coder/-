#!/usr/bin/env python3
"""REP-138 基底重建：用正式管線（agents/official_nav/run_official.py 的同一組開關與同一支 s10lib.simulate_s10）只跑 E0｜W10_70 標準路徑，
另外記錄每日開盤、交易前帳戶市值 navO（在引擎迴圈裡 0050 走到開盤之後、任何買賣之前呼叫引擎自己的 eq_now(t)），
與引擎自己回傳的收盤個股比例 stockfrac、換股執行日 exec_day（＝訊號列 k 的次一交易日）。
不寫網站、不寫正式檔；只寫本資料夾 base_daily.csv.gz。快取放本 session scratchpad。
用法：python3 -I -B build_base.py"""
import sys, inspect, json, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/rep138cache')
TMP.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(AG / 's19_xq_threshold'))
import s19lib                                              # noqa: E402
from s19lib import s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib, COSTS   # noqa: E402
for mod, attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                  (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
    setattr(mod, attr, TMP)
cslib.EXRIGHT_FIX = True; cslib.DEADLINE_FIX = True; cslib.INS15_MASK = True
cslib.REDUCE_FIX = True; cslib.E50_SOURCE = cslib.E50_OFFICIAL_CSV

# --- 在記憶體裡替 simulate_s10 加一行記錄開盤市值（不改檔案）
src = inspect.getsource(s10lib.simulate_s10)
a = '    for t in range(t0 + 1, T):\n'
b = '        sold_today = set()\n'
c = '    return navs, lg, st'
assert src.count(a) == 1 and src.count(b) == 1 and src.count(c) == 1
src = src.replace(a, '    navO = np.full(T, np.nan)\n' + a)
src = src.replace(b, '        navO[t] = eq_now(t)\n' + b)
src = src.replace(c, "    st['navO'] = pd.Series(navO[t0:T], index=P.IDX[t0:T])\n" + c)
ns = s10lib.__dict__
exec(compile(src, 'simulate_s10_navO', 'exec'), ns)
sim_navO = ns['simulate_s10']

P = s19lib.load()
s19lib.e50_fix_suspension(P)
INNOV, _ = s4lib.innov_panel(P)
U = stlib.universe(P, 'twse') & ~INNOV
S, _ = s19lib.rev_std(P)
months = list(S.index)
avA = s19lib.a10_rows(P, months)
Sg = s10lib.make_signal_s10(P, U, dict(S=S, av=avA), shift=0)
nav, lg, st = sim_navO(P, Sg, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'], capital=1e6)
exec_rows = sorted(set(int(x['k']) + 1 for x in Sg['info']))
idx = nav.index
ex = pd.Series(False, index=idx)
for r in exec_rows:
    if r < P.T and P.IDX[r] in ex.index:
        ex[P.IDX[r]] = True
e50 = pd.Series(P.E50, index=P.IDX).reindex(idx); e50o = pd.Series(P.E50O, index=P.IDX).reindex(idx)
df = pd.DataFrame({'navC': nav, 'navO': st['navO'], 'stockfrac': st['stockfrac'], 'e50C': e50, 'e50O': e50o, 'exec_day': ex})
df.index.name = 'date'
df.to_csv(HERE / 'base_daily.csv.gz')

off = pd.read_csv('/home/user/-/xq_scripts/site/navs_official.csv.gz', parse_dates=['date']).set_index('date')
d19 = idx[idx < '2019-01-01'][-1]
chk = dict(max_abs_diff_vs_navs_official=float((nav.round(2) - off['E0|W10_70']).abs().max()),
           cagr_since2019=stlib.cagr(nav, d19, idx[-1]), cagr_full=stlib.cagr(nav, idx[0], idx[-1]), maxdd=stlib.maxdd(nav, idx[0], idx[-1]),
           n_closed=int((lg['why'] != 'open_end').sum()), n_exec_days=int(ex.sum()),
           e50_ret_maxdiff_vs_official=float((e50.pct_change() - off['0050'].pct_change()).abs().max()))
json.dump(chk, open(HERE / 'base_check.json', 'w'), indent=1)
print(chk)
