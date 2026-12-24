#!/usr/bin/env python3
"""R2008 乾跑驗收（PREREG 第九節 K1～K3；會算出報酬，只輸出逐位比對的布林值與差異計數，不輸出任何報酬數字以外的名單）。
排程：台北 22:00～23:10 或 12-25 休市日（D-327 ②）；記憶體 ≤ 3GB。
  python3 -I -B k_checks.py --k1k2     除權息 DIV-N0（既有基底的口徑）：
        K1 現行 A1-B1-C3-D1（100 萬、位移 0）＝long_base_v3 基底 base_daily_v3.csv.gz 的 navC（逐日到分）、交易 627 筆、全期年化 23.50%、MDD −49.91%（日曆天口徑、四捨五入到 0.01）
        K2 A1-B1-C3-D2＝LONG-S47 navs_family「S100_D10|100萬|+0」；A2-B1-C3-D1、A3-B1-C3-D1＝LONG-S17 nav_main「NOMU|W10_70」「SM3|W10_70」；
           A1-B1-C2-D1＝LONG-S46 nav_main「g0_L20_D10」（皆 100 萬、位移 0）。D-361：照參考檔存檔精度逐字相同（S47 小數 2 位、S17／S46 小數 6 位，
           寫死、不設容差；參考值以文字讀入；ref_prec_eq）；舊的「逐日到分」只作紀錄。第一次執行（2026-12-24 22:05）因捨入兩次不過，結果改名留存為 K_CHECKS_k1k2_FAIL_20261224.json；C1、C2 的進場均線以自算 60 日線與面板 F_MA60 比對（同 LONG-S49 A0b）
        另：wf.py 的時變底倉引擎在底倉固定時與 simulate_lt 逐位相同（現行格、100 萬、位移 0）。
  python3 -I -B k_checks.py --k3       除權息 DIV-U1：K3 開發窗不讀之後的資料——把 DEV_END 之後的面板價格與 DEV_END 所在月以後的營收換成亂數，
        (a) A1、A2、A3 三種分數在開發窗用得到的月份（訊號日 ≤ DEV_END）逐位不變；(b) 現行格與 A3-B2-C1-D1（MON D7）主跑（200 萬、位移 0）的開發窗每日淨值、σ*、s 逐位不變。
  python3 -I -B k_checks.py --k3wf     MON H10、R5：**保留窗結果 commit 之後才准跑**（含保留窗）；wf.py 以本檔為門禁。
        (a) 滾動推進每一折（Y＝2012～2025，2018 除外）——全期跑的主跑淨值切到 Y，與「面板截斷到 Y」跑的淨值逐位相同（現行格、A3-B2-C1-D1）；
        (b) MON R7 c：每年都選現行格、不強制拉底倉時，串接帳戶（simulate_wf）與同日開張的現行帳戶逐位相同；
        (c) MON R7 b 的引擎層檢查：換格 D1→D2→CUR→D1（2013～2016），每年第一個換股日用開盤口徑 B×E50O÷E50÷navO 與新格水位 1−SW 差 ≤ 0.01、CUR 年第一個換股日起到年底無新買進且 20 個交易日內持股降到 0（MON M1、D-336；r2008lib.wf_level_check）；
            FORCE 只含各年第一個換股執行日。只輸出布林值。
輸出：agents/r2008_redo/K_CHECKS_<mode>.json（布林值、差異筆數、最大差；記 CODE、DEPS 雜湊；MON D7：dev.py 讀它當門禁，須 commit）。"""
import sys, json, time, resource, gc, functools
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import r2008lib as R                                    # noqa: E402

MODE = sys.argv[1] if len(sys.argv) > 1 else ''
assert MODE in ('--k1k2', '--k3', '--k3wf'), __doc__
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t_all = time.time()
PER = R.read_periods(); R.check_prereg(); R.check_data(); R.check_code()
R.WORK.mkdir(parents=True, exist_ok=True)
OUT = H / f'K_CHECKS_{MODE.strip("-")}.json'
res = dict(mode=MODE, PERIODS_sha256=PER.sha256)


def cents_eq(a, b):
    a = pd.Series(a, dtype=float); b = pd.Series(b, dtype=float).reindex(a.index)
    d = (a.round(2) - b.round(2)).abs()
    return dict(equal=bool(d.max() == 0 and len(a) == len(b.dropna())), n_diff_cents=int((d > 0).sum()), max_abs=float((a - b).abs().max()), n=len(a))


REF_DECIMALS = {'S47': 2, 'S17': 6, 'S46': 6}       # D-361、MON_R2008_K2_FAIL 五：原寫檔程式的小數位數（run_long_s47.py 第 561 行 '%.2f'；run_long_s17.py 第 515 行、run_long_s46.py 第 363 行 '%.6f'）


def ref_prec_eq(nav, ref_str, p):
    """D-361（K2 比對口徑）：照參考檔存檔精度逐字相同，不設容差。ref_str＝以文字讀入的參考欄（index＝日期）；p＝寫死的小數位數。
       條件：參考檔每個值小數恰 p 位；日期完全相同；引擎值以 '%.*f' 印到 p 位後與參考檔逐字相同（0 日不符）。"""
    nav = pd.Series(nav, dtype=float)
    ok_fmt = bool(all(isinstance(x, str) and '.' in x and len(x.split('.')[1]) == p for x in ref_str))
    same = bool(len(nav) == len(ref_str) and nav.index.equals(ref_str.index))
    n = int(sum('%.*f' % (p, v) != x for v, x in zip(nav.to_numpy(), ref_str.to_numpy()))) if same else None
    return dict(equal=bool(ok_fmt and same and n == 0), decimals=p, n_mismatch=n, n=len(nav), format_ok=ok_fmt, same_dates=same)


if MODE == '--k1k2':
    R.set_div('N0')
    T = R.engine()
    R.check_deps()
    P, U = T.panel()
    Z, _F = R.scores(P, 'B2'); del _F; gc.collect()
    base = pd.read_csv(R.AG / 'long_base_v3' / 'base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')['navC']
    r = R.run_cell(T, P, U, Z, R.CURRENT, *R.K1_PATH)
    n = r.nav
    cal = (n.iloc[-1] / n.iloc[0]) ** (365.25 / (n.index[-1] - n.index[0]).days) - 1
    res['K1'] = dict(**cents_eq(n, base), n_trades=int(len(r.lg)), trades_627=bool(len(r.lg) == 627),
                     cagr_cal_2350=bool(round(cal * 100, 2) == 23.50), mdd_4991=bool(round(R.mdd(n) * 100, 2) == -49.91))
    # wf 引擎（底倉固定）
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
    rd = lambda f, cols: (lambda d: d.set_index(pd.to_datetime(d.pop('date'))))(pd.read_csv(f, dtype=str, usecols=['date'] + cols))   # 參考值以文字讀入（D-361）
    s47 = rd(R.AG / 'long_s47' / 'navs_family.csv.gz', ['S100_D10|100萬|+0']).iloc[:, 0]
    s17 = rd(R.AG / 'long_s17' / 'nav_main.csv.gz', ['NOMU|W10_70', 'SM3|W10_70'])
    s46 = rd(R.AG / 'long_s46' / 'nav_main.csv.gz', ['g0_L20_D10']).iloc[:, 0]
    for cell, ref, src in (('A1-B1-C3-D2', s47, 'S47'), ('A2-B1-C3-D1', s17['NOMU|W10_70'], 'S17'), ('A3-B1-C3-D1', s17['SM3|W10_70'], 'S17'), ('A1-B1-C2-D1', s46, 'S46')):
        r = R.run_cell(T, P, U, Z, cell, *R.K1_PATH)
        k2 = ref_prec_eq(r.nav, ref, REF_DECIMALS[src])                     # 判定（D-361）
        k2['record_only_cents'] = cents_eq(r.nav, ref.astype(float))        # 舊口徑（到分）只作紀錄，不進判定
        res[f'K2_{cell}'] = k2; del r; gc.collect()
    G60 = pd.DataFrame(P.G).rolling(60, min_periods=60).mean().to_numpy()
    with np.errstate(invalid='ignore'):
        mine = P.G > G60
    res['K2_F_MA60_selfcalc_equals_panel'] = bool(np.array_equal(mine, P.F_MA60))
    res['K2_F_MA60_n_diff'] = int((mine != P.F_MA60).sum())
    res['ok'] = bool(res['K1']['equal'] and res['K1']['trades_627'] and res['K1']['cagr_cal_2350'] and res['K1']['mdd_4991']
                     and all(res[f'K2_{c}']['equal'] for c in ('A1-B1-C3-D2', 'A2-B1-C3-D1', 'A3-B1-C3-D1', 'A1-B1-C2-D1'))
                     and res['wf_engine_fixed_satw_equals_simulate_lt'] and res['wf_engine_const_array_equals_simulate_lt'])
elif MODE == '--k3':
    R.set_div('U1')
    T = R.engine()
    R.check_deps()
    P0, U0 = T.panel()
    d0, d1 = pd.Timestamp(PER.DEV_START), pd.Timestamp(PER.DEV_END)
    Z, _F = R.scores(P0, 'B2'); del _F; gc.collect()
    B = R.benchlib()
    P, U = R.truncate(P0, U0, PER.DEV_END)
    CK = [R.CURRENT, 'A3-B2-C1-D1']
    base = {}
    for c in CK:
        na = R.run_cell(T, P, U, Z, c, *R.MAIN).nav.loc[d0:d1]
        bva = R.bvol_dev(B, na, d0, d1)
        base[c] = (na, bva['sigma_star'], R.s_stat(R.logret(na), bva['lr'].reindex(R.logret(na).index)))
    n = int(np.searchsorted(P0.IDX.values, np.datetime64(d1), side='right'))
    rng = np.random.default_rng(275)
    saved = {}
    for k in ('O', 'C', 'CF', 'R', 'REF', 'AMT', 'G', 'E50', 'E50O', 'LIMUP', 'LIMDN', 'F_MA60', 'RET20'):
        v = getattr(P0, k, None)
        if isinstance(v, np.ndarray) and v.shape[0] == P0.T:
            saved[k] = v
            w = v.copy()
            if w.dtype == bool:
                w[n:] = rng.uniform(size=w[n:].shape) > 0.5
            else:
                w[n:] = w[n:] * rng.uniform(0.5, 1.5, w[n:].shape)
            setattr(P0, k, w)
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
    # (a) 開發窗用得到的月份：訊號日 ≤ DEV_END 的營收月（月份 < DEV_END 所在月）
    used = {a: Z[a].index[Z[a].index < pd.Period(d1, 'M')] for a in R.A_LEVELS}
    res['K3_scores'] = {a: bool(np.array_equal(Z[a].loc[used[a]].to_numpy(), Zp[a].loc[used[a]].to_numpy(), equal_nan=True)) for a in R.A_LEVELS}
    Pp, Up = R.truncate(P0, U0, PER.DEV_END)
    res['K3_cells'] = {}
    for c in CK:
        nb = R.run_cell(T, Pp, Up, Zp, c, *R.MAIN).nav.loc[d0:d1]
        bvb = R.bvol_dev(B, nb, d0, d1)
        sb = R.s_stat(R.logret(nb), bvb['lr'].reindex(R.logret(nb).index))
        na, sga, sa = base[c]
        res['K3_cells'][c] = dict(nav_bitwise_equal=bool(np.array_equal(na.to_numpy(), nb.to_numpy())), s_equal=bool(sa == sb), sigma_equal=bool(sga == bvb['sigma_star']))
    for k, v in saved.items():
        setattr(P0, k, v)
    res['K3_perturbed_arrays'] = sorted(saved); res['K3_revenue_months_from'] = str(pd.Period(d1, 'M'))
    res['ok'] = bool(all(res['K3_scores'].values()) and all(all(v.values()) for v in res['K3_cells'].values()))
else:
    if not ((H / 'HOLDOUT_RESULTS.json').exists() and R.committed(H / 'HOLDOUT_RESULTS.json')):
        raise R.Refuse('MON R5：--k3wf 要在保留窗結果 commit 之後才跑')
    R.set_div('U1')
    T = R.engine()
    R.check_deps()
    P0, U0 = T.panel()
    Z, _F = R.scores(P0, 'B2'); del _F; gc.collect()
    IDX = P0.IDX
    CK = [R.CURRENT, 'A3-B2-C1-D1']
    full = {c: R.run_cell(T, P0, U0, Z, c, *R.MAIN).nav for c in CK}
    res['K3wf'] = {}
    for Y in range(2012, 2026):
        if Y == 2018:
            continue
        end = IDX[IDX.year == Y][-1]
        Pt, Ut = R.truncate(P0, U0, end)
        res['K3wf'][str(Y)] = {c: bool(np.array_equal(full[c].loc[:end].to_numpy(), R.run_cell(T, Pt, Ut, Z, c, *R.MAIN).nav.to_numpy())) for c in CK}
        gc.collect()
    src = (H / 'wf.py').read_text(encoding='utf-8')
    PATCH = eval(src[src.index('PATCH = ['):src.index(']\n\n\ndef build_engine') + 1].split('=', 1)[1])
    s_ = T._SRC
    for a, b in PATCH:
        assert s_.count(a) == 1; s_ = s_.replace(a, b)
    G = dict(T._G); exec(compile(s_, '<wf>', 'exec'), G); SIMWF = G['simulate_wf']
    from types import SimpleNamespace
    t_start = int(np.searchsorted(IDX.values, np.datetime64(IDX[IDX.year == 2012][-1]), side='right')) - 1
    Q = SimpleNamespace(**vars(P0)); Q.t0 = t_start
    cur_nav = R.run_cell(T, Q, U0, Z, R.CURRENT, *R.MAIN).nav
    ch = R.run_cell(T, Q, U0, Z, R.CURRENT, *R.MAIN, sim=functools.partial(SIMWF, SWv=np.full(P0.T, 0.7), FORCE=frozenset())).nav
    res['R7c_all_current_no_force_equals_current'] = bool(np.array_equal(ch.to_numpy(), cur_nav.to_numpy()))
    choice = {2013: 'A1-B1-C3-D1', 2014: 'A1-B1-C3-D2', 2015: None, 2016: 'A1-B1-C3-D1'}
    choice.update({y: 'A1-B1-C3-D1' for y in range(2017, 2027)})

    def disp():
        sels = {}

        def sel(ctx):
            kind, v = R.wf_dispatch(choice, ctx.date.year)
            if kind == 'CUR':
                return v
            if v not in sels:
                a, b, cc, d = v.split('-'); sels[v] = R.make_selector(Z[a], Q, U0, b, cc)
            return sels[v](ctx)
        return sel
    S2, _, _ = T._signal(Q, U0, T.surge_rt('B2'), 0, disp())
    ex = [int(x['k']) + 1 for x in S2['info'] if int(x['k']) + 1 < P0.T]
    SW, FORCE = R.wf_satw_force(IDX, ex, choice)
    rr = R.run_cell(T, Q, U0, Z, R.CURRENT, *R.MAIN, selector=disp(), sim=functools.partial(SIMWF, SWv=SW, FORCE=FORCE))
    Bs = rr.st['B'].reindex(IDX); nO = rr.st['navO'].reindex(IDX)
    npos = T.K.npos_series(Q, rr.lg).reindex(IDX)
    firsts = {}
    for t in sorted(ex):
        firsts.setdefault(IDX[t].year, t)
    # MON M1（D-336）：D1、D2 年用開盤口徑 B×E50O÷E50÷navO 對 1−SW（差 ≤ 0.01）；CUR 年＝到年底無新買進、20 個交易日內持股降到 0
    chk = R.wf_level_check(IDX, SW, firsts, Bs, Q.E50, Q.E50O, nO, npos, rr.lg['ent_t'].to_numpy() if len(rr.lg) else [],
                           levels=(2013, 2014, 2016), flat_years=(2015,))
    lv = {y: bool(v['ok']) for y, v in chk.items()}
    res['R7b_engine_level'] = lv
    res['R7b_engine_level_detail'] = chk
    res['R7b_force_only_first_exec_days'] = bool(FORCE == frozenset(t for y, t in firsts.items() if y >= 2013))
    res['ok'] = bool(all(all(v.values()) for v in res['K3wf'].values()) and res['R7c_all_current_no_force_equals_current'] and all(lv.values())
                     and res['R7b_force_only_first_exec_days'])
res['provenance'] = R.provenance()
res['runtime_s'] = round(time.time() - t_all, 1); res['maxrss_mb'] = rss()
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))
R.log_event(f'k_checks_{MODE.strip("-")}', ok=res.get('ok'), out_sha256=R.sha(OUT))     # MON 建議 2：失敗也留紀錄
print(json.dumps({k: v for k, v in res.items() if k in ('ok', 'runtime_s', 'maxrss_mb')}, ensure_ascii=False))
