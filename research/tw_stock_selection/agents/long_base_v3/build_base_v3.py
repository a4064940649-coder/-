#!/usr/bin/env python3
"""LONG-BASE 基底：S75 連續帳戶 V_BRIDGE（2008-01-02～2026-10-22）逐日重建，欄位同 S139 base_daily.csv.gz（navC、navO、stockfrac、e50C、e50O、exec_day、sig_day）。
做法＝../s139_hedge_2008_2026/build_base.py 原樣（v2 設定＋在記憶體替 s10lib.simulate_s10 插 navO[t]＝eq_now(t)），
再加上 v3 唯一差別：載入面板後只在記憶體覆寫 P.LIMUP／P.LIMDN 的 2015-06-01 以前各列（7%；2008-10-13～10-24 跌幅 3.5%），
寫法逐行照 ../s75_continuous_2008_2026/v3_2026-11-25_limit7/run_v3.py 的 limits()。不改任何既有檔。
前提：連續面板快取 scratchpad/s75/cache_cont 已在（../s75_continuous_2008_2026/build_panel.py；panel_check 與倉庫相同）。
用法：python3 -I -B build_base_v3.py v3 strict      → base_daily_v3.csv.gz（主口徑），核對 nav_2008_2026_v3.csv.gz 的 V_BRIDGE 逐日
      python3 -I -B build_base_v3.py v3 strict_x2   → base_daily_v3_x2.csv.gz（成本 ×2）
      python3 -I -B build_base_v3.py v2 strict|strict_x2 → base_daily_v2(_x2).csv.gz（敏感度）；與 S139 的 base_daily(_x2).csv.gz 逐格比、與 nav_2008_2026_v2 的 V_BRIDGE 逐日比
寫檔精度 %.15g（S139 用 %.10g：淨值 5 千萬時只到 0.01 元，讀回四捨五入到分偶爾差 0.01；這裡改成讀回也逐日差 0）。"""
import sys, json, inspect, time, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
S75 = HERE.parent / 's75_continuous_2008_2026'
V2 = S75 / 'v2_2026-11-21'
V3 = S75 / 'v3_2026-11-25_limit7'
S139 = HERE.parent / 's139_hedge_2008_2026'
sys.path.insert(0, str(S75))
import s75lib as K                                              # noqa: E402
from s75lib import cslib, s10lib, L                            # noqa: E402
MODE, COST = sys.argv[1], sys.argv[2]
assert MODE in ('v2', 'v3') and COST in ('strict', 'strict_x2')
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
exec(compile(src, 'simulate_s10_navO', 'exec'), s10lib.__dict__)

P, U = K.load_cont()
assert getattr(P, 'reduce_fix', False) and str(getattr(P, 'e50_source', '')).endswith('e50_spliced.csv')

# ---------------- v3：漲跌幅照當時制度（同 run_v3.py）
CUT = '2015-06-01'; HALF = ('2008-10-13', '2008-10-24')


def limits(ref, up_pct, dn_pct):
    u = ref * (1 + up_pct); t = cslib.tick(u); u = np.floor(u / t + 1e-9) * t
    d = ref * (1 - dn_pct); t = cslib.tick(d); d = np.ceil(d / t - 1e-9) * t
    return u, d


lim_info = None
if MODE == 'v3':
    iv = P.IDX.values
    cut = int(np.searchsorted(iv, np.datetime64(CUT), side='left')); assert str(P.IDX[cut].date()) == CUT
    h0 = int(np.searchsorted(iv, np.datetime64(HALF[0]), side='left')); h1 = int(np.searchsorted(iv, np.datetime64(HALF[1]), side='right'))
    assert (str(P.IDX[h0].date()), str(P.IDX[h1 - 1].date())) == HALF and P.t0 < h0 < h1 < cut
    LU10, LD10 = P.LIMUP, P.LIMDN
    u, d = limits(P.REF, 0.10, 0.10)
    assert np.array_equal(u, LU10, equal_nan=True) and np.array_equal(d, LD10, equal_nan=True)
    del u, d
    u7, d7 = limits(P.REF[:cut], 0.07, 0.07)
    LU7 = LU10.copy(); LU7[:cut] = u7; LD7 = LD10.copy(); LD7[:cut] = d7
    _, d35 = limits(P.REF[h0:h1], 0.07, 0.035)
    LD35 = LD7.copy(); LD35[h0:h1] = d35
    assert np.array_equal(LU7[cut:], LU10[cut:], equal_nan=True) and np.array_equal(LD35[cut:], LD10[cut:], equal_nan=True)
    P.LIMUP, P.LIMDN = LU7, LD35
    del u7, d7, d35, LD7
    lim_info = dict(cut=CUT, half_dn_3_5pct=list(HALF), rows_7pct=[str(P.IDX[0].date()), str(P.IDX[cut - 1].date())])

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
chk = dict(mode=MODE, cost=COST, limit_override=lim_info, n_days=len(df), start=str(idx[0].date()), end=str(idx[-1].date()), final=float(nav.iloc[-1]),
           cagr=K.cagr(nav, idx[0], idx[-1]), maxdd=K.dd_info(nav), n_exec_days=int(ex.sum()), n_sig_days=int(sgd.sum()),
           n_closed=int((lg['why'] != 'open_end').sum()), n_all=int(len(lg)), blk_limup=int(st['blk_limup']), sell_defer_limdn=int(st['sell_defer_limdn']),
           navO_nan=int(df['navO'].isna().sum()), mean_stockfrac=float(df['stockfrac'].mean()))
out = HERE / (f'base_daily_{MODE}.csv.gz' if COST == 'strict' else f'base_daily_{MODE}_x2.csv.gz')
df.to_csv(out, float_format='%.15g')
back = pd.read_csv(out, parse_dates=['date']).set_index('date')
chk['file'] = out.name
chk['file_roundtrip_max_abs_diff'] = {c: float((back[c] - df[c]).abs().max()) for c in ('navC', 'navO', 'stockfrac', 'e50C', 'e50O')}
if MODE == 'v3':
    if COST == 'strict':
        refdf = pd.read_csv(V3 / 'nav_2008_2026_v3.csv.gz', index_col=0, parse_dates=True)
        ref = refdf['V_BRIDGE']; same_idx = ref.index.equals(idx)
        chk['same_index_as_v3_nav'] = bool(same_idx)
        chk['max_abs_diff_vs_v3_V_BRIDGE_rounded2'] = float((nav.round(2) - ref).abs().max()) if same_idx else None
        chk['n_days_diff_vs_v3_V_BRIDGE_rounded2'] = int((nav.round(2) != ref).sum()) if same_idx else None
        chk['file_navC_round2_vs_V_BRIDGE_max_abs_diff'] = float((back['navC'].round(2) - ref).abs().max()) if same_idx else None
        chk['e50_vs_v3_0050_ret_maxdiff'] = float((df['e50C'].pct_change() - refdf['0050'].pct_change()).abs().max())
        rv = json.loads((V3 / 'results_v3.json').read_text())['versions']['V_BRIDGE']
        chk['vs_results_v3'] = dict(cagr=[chk['cagr'], rv['cagr']], maxdd=[chk['maxdd']['maxdd'], rv['maxdd']['maxdd']], final=[chk['final'], rv['final_nav']],
                                    n_closed=[chk['n_closed'], rv['n_closed']], same=bool(abs(chk['cagr'] - rv['cagr']) < 1e-12 and chk['maxdd'] == rv['maxdd'] and chk['n_closed'] == rv['n_closed']))
        chk['target'] = dict(cagr_pct=round(chk['cagr'] * 100, 4), maxdd_pct=round(chk['maxdd']['maxdd'] * 100, 4), hit=bool(round(chk['cagr'] * 100, 4) == 23.5017 and round(chk['maxdd']['maxdd'] * 100, 4) == -49.9106))
        chk['pass'] = bool(same_idx and chk['max_abs_diff_vs_v3_V_BRIDGE_rounded2'] == 0 and chk['file_navC_round2_vs_V_BRIDGE_max_abs_diff'] == 0
                           and chk['vs_results_v3']['same'] and chk['target']['hit'])
else:
    ref = pd.read_csv(S139 / ('base_daily.csv.gz' if COST == 'strict' else 'base_daily_x2.csv.gz'), parse_dates=['date']).set_index('date')
    mine = df.copy()
    same_idx = ref.index.equals(mine.index)
    d = {}
    for col in ('navC', 'navO', 'stockfrac', 'e50C', 'e50O'):
        a_, b_ = mine[col].astype(float), ref[col].astype(float)
        d[col] = float(((a_ - b_).abs() / b_.abs().clip(lower=1e-12)).max())
    chk['vs_S139_same_index'] = bool(same_idx)
    chk['vs_S139_max_rel_diff'] = d
    chk['vs_S139_flags_same'] = bool((mine['exec_day'].values == ref['exec_day'].values).all() and (mine['sig_day'].values == ref['sig_day'].values).all())
    chk['pass'] = bool(same_idx and max(d.values()) < 1e-9 and chk['vs_S139_flags_same'])
    if COST == 'strict':
        refv = pd.read_csv(V2 / 'nav_2008_2026_v2.csv.gz', index_col=0, parse_dates=True)['V_BRIDGE']
        chk['max_abs_diff_vs_v2_V_BRIDGE_rounded2'] = float((nav.round(2) - refv).abs().max())
        chk['file_navC_round2_vs_v2_V_BRIDGE_max_abs_diff'] = float((back['navC'].round(2) - refv).abs().max())
        chk['pass'] = bool(chk['pass'] and chk['max_abs_diff_vs_v2_V_BRIDGE_rounded2'] == 0 and chk['file_navC_round2_vs_v2_V_BRIDGE_max_abs_diff'] == 0)
chk['runtime_s'] = round(time.time() - t0, 1); chk['maxrss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
print(json.dumps(chk, ensure_ascii=False, default=str))
(HERE / f'_chk_{MODE}_{COST}.json').write_text(json.dumps(chk, ensure_ascii=False, indent=1, default=str))
