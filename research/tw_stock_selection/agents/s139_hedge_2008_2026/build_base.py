#!/usr/bin/env python3
"""S139 基底：S75 v2 連續帳戶 V_BRIDGE（2008-01-02～2026-10-22）逐日重建，另記每日開盤、交易前帳戶市值 navO。
設定照 ../s75_continuous_2008_2026/v2_2026-11-21/run_v2.py 的 v2 模式：E50_SOURCE＝v2/e50_spliced.csv、REDUCE_FIX＝True、規則 B2、位移 0、100 萬。
在記憶體裡替 s10lib.simulate_s10 插一行 navO[t]＝eq_now(t)（同 REP-138 build_base.py；不改任何檔）。
用法：python3 -I -B build_base.py strict      → base_daily.csv.gz（主結果），並核對與 nav_2008_2026_v2.csv.gz 的 V_BRIDGE 逐日一致
      python3 -I -B build_base.py strict_x2   → base_daily_x2.csv.gz（成本 ×2 敏感度，基底引擎 COSTS['strict_x2']）"""
import sys, json, inspect, time, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
S75 = HERE.parent / 's75_continuous_2008_2026'
V2 = S75 / 'v2_2026-11-21'
sys.path.insert(0, str(S75))
import s75lib as K                                              # noqa: E402
from s75lib import cslib, s10lib, L                            # noqa: E402
COST = sys.argv[1]
assert COST in ('strict', 'strict_x2')
t0 = time.time()

cslib.E50_SOURCE = V2 / 'e50_spliced.csv'
cslib.REDUCE_FIX = True

src = inspect.getsource(s10lib.simulate_s10)
a = '    for t in range(t0 + 1, T):\n'
b = '        sold_today = set()\n'
c = '    return navs, lg, st'
assert src.count(a) == 1 and src.count(b) == 1 and src.count(c) == 1
src = src.replace(a, '    navO = np.full(T, np.nan)\n' + a)
src = src.replace(b, '        navO[t] = eq_now(t)\n' + b)
src = src.replace(c, "    st['navO'] = pd.Series(navO[t0:T], index=P.IDX[t0:T])\n" + c)
exec(compile(src, 'simulate_s10_navO', 'exec'), s10lib.__dict__)     # 只換記憶體中的函式；s47lib.sim 以 s10lib.simulate_s10 呼叫

P, U = K.load_cont()
assert getattr(P, 'reduce_fix', False) and str(getattr(P, 'e50_source', '')).endswith('e50_spliced.csv')
F, RT = K.surge(P, 'B2')
sg = K.signal(P, U, RT, 0)
nav, lg, st = L.sim(P, sg, U, cap=1e6, cost=COST)
idx = nav.index
assert (str(idx[0].date()), str(idx[-1].date())) == ('2008-01-02', '2026-10-22')
ex = pd.Series(False, index=idx); sgd = pd.Series(False, index=idx)
for x in sg['info']:
    k = int(x['k'])
    if k + 1 < P.T and P.IDX[k + 1] in ex.index:
        ex[P.IDX[k + 1]] = True
    if P.IDX[k] in sgd.index:
        sgd[P.IDX[k]] = True
df = pd.DataFrame({'navC': nav, 'navO': st['navO'], 'stockfrac': st['stockfrac'],
                   'e50C': pd.Series(P.E50, index=P.IDX).reindex(idx), 'e50O': pd.Series(P.E50O, index=P.IDX).reindex(idx),
                   'exec_day': ex, 'sig_day': sgd})
df.index.name = 'date'
out = HERE / ('base_daily.csv.gz' if COST == 'strict' else 'base_daily_x2.csv.gz')
df.to_csv(out, float_format='%.10g')
chk = dict(cost=COST, n_days=len(df), start=str(idx[0].date()), end=str(idx[-1].date()), final=float(nav.iloc[-1]),
           cagr=K.cagr(nav, idx[0], idx[-1]), maxdd=K.dd_info(nav), n_exec_days=int(ex.sum()), n_closed=int((lg['why'] != 'open_end').sum()),
           navO_nan=int(df['navO'].isna().sum()), mean_stockfrac=float(df['stockfrac'].mean()),
           runtime_s=round(time.time() - t0, 1), maxrss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
if COST == 'strict':
    ref = pd.read_csv(V2 / 'nav_2008_2026_v2.csv.gz', index_col=0, parse_dates=True)['V_BRIDGE']
    same_idx = ref.index.equals(idx)
    chk.update(same_index_as_v2=bool(same_idx), max_abs_diff_vs_v2_rounded=float((nav.round(2) - ref).abs().max()) if same_idx else None,
               e50_vs_v2_0050_ret_maxdiff=float((df['e50C'].pct_change() - pd.read_csv(V2 / 'nav_2008_2026_v2.csv.gz', index_col=0, parse_dates=True)['0050'].pct_change()).abs().max()))
    chk['pass'] = bool(same_idx and chk['max_abs_diff_vs_v2_rounded'] < 0.006)
json.dump(chk, open(HERE / f'base_check_{COST}.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(chk, ensure_ascii=False, indent=1))
