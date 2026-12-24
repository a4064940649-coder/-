#!/usr/bin/env python3
"""R2008 乾跑驗收（PREREG 第九節 K1～K3；會算出報酬，只輸出逐位比對的布林值與差異計數，不輸出任何報酬數字以外的名單）。
排程：台北 22:00～23:10 或 12-25 休市日（D-327 ②）；記憶體 ≤ 3GB。
  python3 -I -B k_checks.py --k1k2     除權息 DIV-N0（既有基底的口徑）：
        K1 現行 A1-B1-C3-D1（100 萬、位移 0）＝long_base_v3 基底 base_daily_v3.csv.gz 的 navC（逐日到分）、交易 627 筆、全期年化 23.50%、MDD −49.91%（日曆天口徑、四捨五入到 0.01）
        K2 A1-B1-C3-D2＝LONG-S47 navs_family「S100_D10|100萬|+0」；A2-B1-C3-D1、A3-B1-C3-D1＝LONG-S17 nav_main「NOMU|W10_70」「SM3|W10_70」；
           A1-B1-C2-D1＝LONG-S46 nav_main「g0_L20_D10」（皆 100 萬、位移 0，逐日到分）；C1、C2 的進場均線以自算 60 日線與面板 F_MA60 比對（同 LONG-S49 A0b）
        另：wf.py 的時變底倉引擎在底倉固定時與 simulate_lt 逐位相同（現行格、100 萬、位移 0）。
  python3 -I -B k_checks.py --k3       除權息 DIV-U1：K3 開發窗不讀之後的資料——把 DEV_END 之後的面板價格與 DEV_END 所在月以後的營收換成亂數，
        開發窗現行格主跑（200 萬、位移 0）的 s 與每日淨值逐位不變。
輸出：scratchpad/r2008/k_checks_<mode>.json（布林值、差異筆數、最大差）。"""
import sys, json, time, resource, gc, functools
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import r2008lib as R                                    # noqa: E402

MODE = sys.argv[1] if len(sys.argv) > 1 else ''
assert MODE in ('--k1k2', '--k3'), __doc__
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t_all = time.time()
PER = R.read_periods(); R.check_prereg(); R.check_data(); R.check_code()
R.WORK.mkdir(parents=True, exist_ok=True)
OUT = R.WORK / f'k_checks_{MODE.strip("-")}.json'
res = dict(mode=MODE, PERIODS_sha256=PER.sha256)


def cents_eq(a, b):
    a = pd.Series(a, dtype=float); b = pd.Series(b, dtype=float).reindex(a.index)
    d = (a.round(2) - b.round(2)).abs()
    return dict(equal=bool(d.max() == 0 and len(a) == len(b.dropna())), n_diff_cents=int((d > 0).sum()), max_abs=float((a - b).abs().max()), n=len(a))


if MODE == '--k1k2':
    R.set_div('N0')
    T = R.engine()
    P, U = T.panel()
    Z, _F = R.scores(P, 'B2'); del _F; gc.collect()
    base = pd.read_csv(R.AG / 'long_base_v3' / 'base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')['navC']
    r = R.run_cell(T, P, U, Z, R.CURRENT, *R.K1_PATH)
    n = r.nav
    cal = (n.iloc[-1] / n.iloc[0]) ** (365.25 / (n.index[-1] - n.index[0]).days) - 1
    res['K1'] = dict(**cents_eq(n, base), n_trades=int(len(r.lg)), trades_627=bool(len(r.lg) == 627),
                     cagr_cal_2335=bool(round(cal * 100, 2) == 23.50), mdd_4991=bool(round(R.mdd(n) * 100, 2) == -49.91))
    # wf 引擎（底倉固定）
    sys.argv = [sys.argv[0], '--selftest']
    import importlib.util
    spec = importlib.util.spec_from_file_location('wfmod_src', H / 'wf.py')
    src = (H / 'wf.py').read_text(encoding='utf-8')
    PATCH = eval(src[src.index('PATCH = ['):src.index(']\n\n\ndef build_engine') + 1].split('=', 1)[1])
    s_ = T._SRC
    for a, b in PATCH:
        assert s_.count(a) == 1; s_ = s_.replace(a, b)
    G = dict(T._G); exec(compile(s_, '<wf>', 'exec'), G)
    sim = functools.partial(G['simulate_wf'], SWv=None, FORCE=frozenset())
    r2 = R.run_cell(T, P, U, Z, R.CURRENT, *R.K1_PATH, sim=sim)
    res['wf_engine_fixed_satw_equals_simulate_lt'] = bool(np.array_equal(r2.nav.to_numpy(), n.to_numpy()))
    SWc = np.full(P.T, 0.7)
    r3 = R.run_cell(T, P, U, Z, R.CURRENT, *R.K1_PATH, sim=functools.partial(G['simulate_wf'], SWv=SWc, FORCE=frozenset()))
    res['wf_engine_const_array_equals_simulate_lt'] = bool(np.array_equal(r3.nav.to_numpy(), n.to_numpy()))
    del r, r2, r3; gc.collect()
    s47 = pd.read_csv(R.AG / 'long_s47' / 'navs_family.csv.gz', parse_dates=['date'], usecols=['date', 'S100_D10|100萬|+0']).set_index('date').iloc[:, 0]
    s17 = pd.read_csv(R.AG / 'long_s17' / 'nav_main.csv.gz', parse_dates=['date'], usecols=['date', 'NOMU|W10_70', 'SM3|W10_70']).set_index('date')
    s46 = pd.read_csv(R.AG / 'long_s46' / 'nav_main.csv.gz', parse_dates=['date'], usecols=['date', 'g0_L20_D10']).set_index('date').iloc[:, 0]
    for cell, ref in (('A1-B1-C3-D2', s47), ('A2-B1-C3-D1', s17['NOMU|W10_70']), ('A3-B1-C3-D1', s17['SM3|W10_70']), ('A1-B1-C2-D1', s46)):
        r = R.run_cell(T, P, U, Z, cell, *R.K1_PATH)
        res[f'K2_{cell}'] = cents_eq(r.nav, ref); del r; gc.collect()
    G60 = pd.DataFrame(P.G).rolling(60, min_periods=60).mean().to_numpy()
    with np.errstate(invalid='ignore'):
        mine = P.G > G60
    res['K2_F_MA60_selfcalc_equals_panel'] = bool(np.array_equal(mine, P.F_MA60))
    res['K2_F_MA60_n_diff'] = int((mine != P.F_MA60).sum())
    res['ok'] = bool(res['K1']['equal'] and res['K1']['trades_627'] and res['K1']['cagr_cal_2335'] and res['K1']['mdd_4991']
                     and all(res[f'K2_{c}']['equal'] for c in ('A1-B1-C3-D2', 'A2-B1-C3-D1', 'A3-B1-C3-D1', 'A1-B1-C2-D1'))
                     and res['wf_engine_fixed_satw_equals_simulate_lt'] and res['wf_engine_const_array_equals_simulate_lt'])
else:
    R.set_div('U1')
    T = R.engine()
    P0, U0 = T.panel()
    d0, d1 = pd.Timestamp(PER.DEV_START), pd.Timestamp(PER.DEV_END)
    Z, _F = R.scores(P0, 'B2'); del _F; gc.collect()
    B = R.benchlib()
    P, U = R.truncate(P0, U0, PER.DEV_END)
    na = R.run_cell(T, P, U, Z, R.CURRENT, *R.MAIN).nav.loc[d0:d1]
    bva = R.bvol_dev(B, na, d0, d1)
    sa = R.s_stat(R.logret(na), bva['lr'].reindex(R.logret(na).index))
    # 擾動：DEV_END 之後的價格陣列與 DEV_END 所在月以後的營收
    n = int(np.searchsorted(P0.IDX.values, np.datetime64(d1), side='right'))
    rng = np.random.default_rng(275)
    saved = {}
    for k in ('O', 'C', 'CF', 'R', 'REF', 'AMT', 'G', 'E50', 'E50O', 'LIMUP', 'LIMDN'):
        v = getattr(P0, k, None)
        if isinstance(v, np.ndarray) and v.shape[0] == P0.T:
            saved[k] = v
            w = v.copy(); w[n:] = w[n:] * rng.uniform(0.5, 1.5, w[n:].shape); setattr(P0, k, w)
    S71 = T.K.S71
    orig_rt = S71.rev_table

    def rt_pert(cols):
        Rv = orig_rt(cols)
        m = Rv.index >= pd.Period(d1, 'M')
        Rv.loc[m] = Rv.loc[m].to_numpy() * rng.uniform(0.2, 5.0, Rv.loc[m].shape)
        return Rv
    S71.rev_table = rt_pert
    Zp, _F = R.scores(P0, 'B2'); del _F
    S71.rev_table = orig_rt
    Pp, Up = R.truncate(P0, U0, PER.DEV_END)
    nb = R.run_cell(T, Pp, Up, Zp, R.CURRENT, *R.MAIN).nav.loc[d0:d1]
    bvb = R.bvol_dev(B, nb, d0, d1)
    sb = R.s_stat(R.logret(nb), bvb['lr'].reindex(R.logret(nb).index))
    for k, v in saved.items():
        setattr(P0, k, v)
    res['K3'] = dict(nav_bitwise_equal=bool(np.array_equal(na.to_numpy(), nb.to_numpy())), s_equal=bool(sa == sb),
                     sigma_equal=bool(bva['sigma_star'] == bvb['sigma_star']), perturbed_arrays=sorted(saved), revenue_months_from=str(pd.Period(d1, 'M')))
    res['ok'] = bool(res['K3']['nav_bitwise_equal'] and res['K3']['s_equal'] and res['K3']['sigma_equal'])
res['runtime_s'] = round(time.time() - t_all, 1); res['maxrss_mb'] = rss()
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))
print(json.dumps({k: v for k, v in res.items() if k in ('ok', 'runtime_s', 'maxrss_mb')}, ensure_ascii=False))
