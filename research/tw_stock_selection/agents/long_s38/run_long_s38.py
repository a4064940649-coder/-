#!/usr/bin/env python3
"""LONG-S38：S38 風險偏好選擇表（16 格：衛星 50／60／70／80% × 底倉／空位 0050 占比 100／75／50／25%）定義不改，2008-01～2026-10 長期帳戶重跑。
用法：python3 -I -B run_long_s38.py   （只跑一次：results.json 已存在就拒跑；啟動時核對 PREREG.txt 與本檔 sha256）
規格、驗收、判準見 PREREG.txt。用 agents/long_tool/longtool.py（不改工具、不改任何既有檔）；不用任何掛勾。
0050 占比＜100% 的格：run 期間暫時把 0050 陣列換成「w×0050＋(1−w)×定存 1%」混合指數、0050 成本換成混合成本（照原 s38lib.cash_mix／base_swap），結束還原。"""
import sys, json, time, hashlib, gc, gzip
from pathlib import Path
from contextlib import contextmanager
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert not (HERE / 'results.json').exists(), 'results.json 已存在：本題 run 只跑一次'
assert sha(HERE / 'PREREG.txt') == (HERE / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與登記的 sha256 不符'
_code = dict(l.split()[::-1] for l in (HERE / 'CODE.sha256').read_text().splitlines() if l.strip())
assert _code.get('run_long_s38.py') == sha(Path(__file__)), '程式與 CODE.sha256 不符'

sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                           # noqa: E402
LB, K = T.LB, T.K
t_start = time.time()
LOG = open(HERE / 'run_log.txt', 'w', encoding='utf-8')


def say(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True); LOG.write(s + '\n'); LOG.flush()


N_LEDGER, N_RESERVE, N_CELLS = 4277, 0, 16
N_TRIALS = N_LEDGER + N_RESERVE + N_CELLS                      # 4,293（PREREG 第五節，第二次修訂後）
_last = (AG / 'data_monitor' / 'trial_ledger.csv').read_text().strip().splitlines()[-1].split(',')
assert int(_last[2]) == N_LEDGER, f'trial_ledger 最後一列不是 {N_LEDGER}：{_last}'

P, U = T.panel()
RT = T.surge_rt('B2')                                          # 任何替換前先快取（訊號不用 0050）
STL = T._G['stlib']
ETF0 = STL.etf_tick
TAX0 = T._G['TAX_ETF']
FEE = T.s10lib.FEE
assert TAX0 == 0.001 and abs(FEE - 0.001425 * 0.28) < 1e-15 and ETF0(60.0) == 0.05 and ETF0(40.0) == 0.01
E50_OBJ = P.E50
E50 = np.asarray(P.E50, float).copy(); E50O = np.asarray(P.E50O, float).copy()
t0 = P.t0
IDX = P.IDX
assert t0 == 247 and str(IDX[t0].date()) == '2008-01-02'
RF = 0.01
say('載入', f'{time.time() - t_start:.0f}s', T.rss_mb(), 'MB')

SATS = (0.5, 0.6, 0.7, 0.8); WS = (1.0, 0.75, 0.5, 0.25)
cell = lambda s, w: f'衛星{int(round(s * 100))}｜0050占{int(round(w * 100))}'
CUR = cell(0.7, 1.0)
CELLS = [CUR] + [cell(s, w) for s in SATS for w in WS if cell(s, w) != CUR]
SW = {cell(s, w): (s, w) for s in SATS for w in WS}
assert len(CELLS) == 16


# ------------------------------------------------------------------ 混合指數與替換（照原 s38lib，逐行搬來）
def cash_mix(w, cm=1.0):
    """w × 0050 含息＋(1−w) × 定存（年 1%），每月最後交易日收盤拉回；拉回的 0050 金額計手續費＋半個跳動點＋賣出 0.1% 稅（×cm）。用原始陣列與原始 etf_tick。"""
    Tn = P.T; idx = pd.DatetimeIndex(IDX)
    me = set(pd.Series(np.arange(Tn), index=idx).groupby(idx.to_period('M')).max().tolist())
    Dc = np.full(Tn, np.nan); Do = np.full(Tn, np.nan)
    Dc[:t0 + 1] = E50[:t0 + 1]; Do[:t0 + 1] = E50O[:t0 + 1]
    a = w * E50[t0]; b = (1 - w) * E50[t0]
    for t in range(t0 + 1, Tn):
        rf = RF * (idx[t] - idx[t - 1]).days / 365.0
        tot0 = a + b
        Do[t] = Dc[t - 1] * (a * E50O[t] / E50[t - 1] + b) / tot0
        a *= E50[t] / E50[t - 1]; b *= 1 + rf
        Dc[t] = Dc[t - 1] * (a + b) / tot0
        if t in me:
            W = a + b; x = abs(a - w * W)
            po = P.E50C_raw[t] if np.isfinite(P.E50C_raw[t]) and P.E50C_raw[t] > 0 else 100.0
            c = cm * x * (FEE + 0.5 * ETF0(po) / po + (TAX0 if a > w * W else 0.0))
            W2 = W - c; a = w * W2; b = (1 - w) * W2; Dc[t] *= W2 / W
        s = Dc[t] / (a + b); a *= s; b *= s
    return Dc, Do


def base_arrays(w, cm=1.0):
    if w >= 1.0:
        return None
    Dc, Do = cash_mix(w, cm)
    return dict(E50=np.array(Dc, float), E50O=np.array(Do, float), E50O_raw=np.full(P.T, 100.0), E50C_raw=np.full(P.T, 100.0),
                sb=w * 0.0002, tax=w * TAX0)


@contextmanager
def swap(B):
    """B＝None 完全不動；dict：暫時換 P 的 0050 陣列、stlib.etf_tick（滑價）與引擎副本的 TAX_ETF，離開時（含例外）還原。sb＝None 只換陣列。"""
    if B is None:
        yield; return
    keys = ('E50', 'E50O', 'E50O_raw', 'E50C_raw')
    old = {k: getattr(P, k) for k in keys}
    try:
        for k in keys:
            setattr(P, k, B[k])
        if B.get('sb') is not None:
            sb = float(B['sb'])
            STL.etf_tick = lambda p, _sb=sb: 2.0 * _sb * p
            T._G['TAX_ETF'] = float(B['tax'])
        yield
    finally:
        for k in keys:
            setattr(P, k, old[k])
        STL.etf_tick = ETF0; T._G['TAX_ETF'] = TAX0


def restored():
    return bool(STL.etf_tick is ETF0 and STL.etf_tick(60.0) == 0.05 and T._G['TAX_ETF'] == 0.001 and P.E50 is E50_OBJ
                and np.array_equal(P.E50O, E50O))


def run_cell(c, B, **kw):
    s, w = SW[c]
    with swap(B):
        r = T.run(sat_w=s, **kw)
    assert restored(), f'{c} 跑完沒有還原'
    return r


KEYS = [(f'{int(cap / 1e4)}萬|+{sh}', sh, cap) for sh in K.SHIFTS for cap in K.CAPS]      # 同 T.paths20 的順序
MAINK = '100萬|+0'
assert MAINK in [k for k, _, _ in KEYS] and len(KEYS) == 20
round2 = lambda x: np.round(np.asarray(x, float), 2)
acc = {}

# ------------------------------------------------------------------ 驗收（只比逐位，不印報酬）
r_cur = T.run(sat_w=0.7)
b3 = LB.load_base('v3', 'strict')['navC']
n_cur = r_cur.nav
acc['K1'] = dict(same_index=bool(n_cur.index.equals(b3.index)), n_days=int(len(n_cur)),
                 cents_equal=bool(np.array_equal(round2(n_cur.to_numpy()), round2(b3.to_numpy()))),
                 max_rel=float(np.max(np.abs(n_cur.to_numpy() / b3.to_numpy() - 1))),
                 final_cents=float(round2(n_cur.iloc[-1])), hook_warning_counts=r_cur.hook_warning_counts)
acc['K1']['ok'] = bool(acc['K1']['same_index'] and acc['K1']['n_days'] == 4618 and acc['K1']['cents_equal'] and acc['K1']['max_rel'] < 1e-12
                       and acc['K1']['final_cents'] == 52939143.42)
for nm, (v, cst) in dict(x2=('v3', 'x2'), v2=('v2', 'strict')).items():
    rb = T.run(sat_w=0.7, version=v, cost=cst)
    bb = LB.load_base(v, cst)['navC']
    acc[f'K2_{nm}'] = dict(cents_equal=bool(rb.nav.index.equals(bb.index) and np.array_equal(round2(rb.nav.to_numpy()), round2(bb.to_numpy()))),
                           max_rel=float(np.max(np.abs(rb.nav.to_numpy() / bb.to_numpy() - 1))))
    acc[f'K2_{nm}']['ok'] = acc[f'K2_{nm}']['cents_equal']
    del rb, bb
Bc = dict(E50=E50.copy(), E50O=E50O.copy(), E50O_raw=np.array(P.E50O_raw).copy(), E50C_raw=np.array(P.E50C_raw).copy(), sb=None, tax=None)
r_cp = run_cell(CUR, Bc)
tc = ['code', 'ent_t', 'exit_t', 'why', 'cost', 'proceeds', 'shares']
acc['K3'] = dict(copy_nav_bitwise=bool(np.array_equal(r_cp.nav.to_numpy(), n_cur.to_numpy())),
                 copy_trades=bool(r_cp.trades[tc].reset_index(drop=True).equals(r_cur.trades[tc].reset_index(drop=True))), restored=restored())
acc['K3']['ok'] = all(acc['K3'].values())
del r_cp, Bc
B25 = base_arrays(0.25)
r25 = run_cell(cell(0.7, 0.25), B25)
acc['K4'] = dict(signals_equal=bool(r25.signals == r_cur.signals), n_months=len(r_cur.signals), restored=restored())
acc['K4']['ok'] = bool(acc['K4']['signals_equal'] and acc['K4']['restored'])
del r25
Dc1, Do1 = cash_mix(1.0)
acc['K6'] = dict(max_rel_close=float(np.nanmax(np.abs(Dc1 / E50 - 1))), max_rel_open=float(np.nanmax(np.abs(Do1 / E50O - 1))))
acc['K6']['ok'] = bool(acc['K6']['max_rel_close'] < 1e-12 and acc['K6']['max_rel_open'] < 1e-12)
del Dc1, Do1
say('驗收 K1～K4、K6', json.dumps({k: v['ok'] for k, v in acc.items()}, ensure_ascii=False))
assert all(v['ok'] for v in acc.values()), '驗收不符，停止：' + json.dumps(acc, ensure_ascii=False, default=str)
SIG0 = {0: r_cur.signals}
del r_cur; gc.collect()

# ------------------------------------------------------------------ 指標
bench = pd.Series(E50, index=IDX).loc[IDX[t0]:]
WINS = ['訓練_2008-01～2018-12', '驗證_2019-01～2026-10', '2008-01～2015-06', '2015-07～2018-12', '全期', '對帳窗_2015-07～2026-10']
BEARK = list(LB.BEARS)


def roll12_worst(nav, base='2008-01'):
    s = nav.dropna(); q = bench.reindex(s.index)
    N = s.groupby(s.index.to_period('M')).last(); Bq = q.groupby(q.index.to_period('M')).last()
    N = N.loc[pd.Period(base, 'M'):].to_numpy(); Bq = Bq.loc[pd.Period(base, 'M'):].to_numpy()
    return float((N[12:] / N[:-12] - Bq[12:] / Bq[:-12]).min())


def metrics(nav, full=False):
    rep = LB.report(nav, N_TRIALS)
    wd = dict(rep['train_valid']); wd.update(rep['seg']); wd['對帳窗_2015-07～2026-10'] = LB.window(nav, '2015-07', '2026-10', N_TRIALS)
    m = dict(win={k: {x: wd[k][x] for x in ('CAGR', 'maxDD', 'sharpe', 'calmar', 'dsr', 'CAGR_cal', 'n_days')} for k in WINS},
             bears={k: rep['bears'][k]['mdd'] for k in BEARK},
             cagr_full_cal_s75=float(K.cagr(nav, nav.index[0], nav.index[-1])), maxdd_s75=float((nav / nav.cummax() - 1).min()), final_nav=float(nav.iloc[-1]))
    if full:
        m['yearly'] = rep['yearly']; m['roll12_worst_vs_0050'] = roll12_worst(nav)
        m['dd_dates'] = {k: [wd[k]['dd_peak'], wd[k]['dd_trough'], wd[k]['dd_recovered']] for k in WINS}
    return m


def seg_npos(res):
    d = res.daily
    o = {}
    for k, (a, b) in (('2008-01～2015-06', ('2008-01-01', '2015-06-30')), ('2015-07～2018-12', ('2015-07-01', '2018-12-31')), ('2019-01～2026-10', ('2019-01-01', '2026-10-31'))):
        o[k] = dict(npos_mean=float(d['npos'].loc[a:b].mean()), stockfrac_mean=float(d['stockfrac'].loc[a:b].mean()))
    nt = [(pd.Timestamp(x['sig_date']), len(x['targets'].split())) for x in res.signals]
    for k, (a, b) in (('2008-01～2015-06', ('2008-01-01', '2015-06-30')), ('2015-07～2018-12', ('2015-07-01', '2018-12-31')), ('2019-01～2026-10', ('2019-01-01', '2026-10-31'))):
        z = [n for d_, n in nt if pd.Timestamp(a) <= d_ <= pd.Timestamp(b)]
        o[k].update(n_months=len(z), months_lt10=int(sum(n < 10 for n in z)), months_lt5=int(sum(n < 5 for n in z)), targets_mean=float(np.mean(z)) if z else float('nan'))
    return o


# ------------------------------------------------------------------ 主口徑 16 格 × 20 條（每格一批）
BASES = {(w, 1.0): base_arrays(w, 1.0) for w in WS}
PATHM = {}; MAIN = {}; HOOKW = {}; NAVP = {}; N_EXIT = {}; NPOS = {}; K5 = {}
for c in CELLS:
    s, w = SW[c]
    B = BASES[(w, 1.0)]
    PATHM[c] = {}
    for key, sh, cap in KEYS:
        r = run_cell(c, B, shift=sh, capital=cap)
        HOOKW[f'{c}|{key}'] = r.hook_warning_counts
        if sh not in SIG0:
            SIG0[sh] = r.signals
        assert r.signals == SIG0[sh], f'{c} {key} 名單與現行不同'
        PATHM[c][key] = metrics(r.nav, full=(key == MAINK))
        NAVP[f'{c}|{key}'] = r.nav.to_numpy().copy()
        N_EXIT[f'{c}|{key}'] = int((r.trades['why'] != 'open_end').sum())
        if key == MAINK:
            MAIN[c] = PATHM[c][key]; NPOS[c] = seg_npos(r)
        del r; gc.collect()
    with swap(B):
        pz = T.paths20(sat_w=s)
    assert restored()
    bad = [k for k, _, _ in KEYS if not (pz['paths'][k]['cagr_full'] == PATHM[c][k]['cagr_full_cal_s75'] and pz['paths'][k]['maxdd'] == PATHM[c][k]['maxdd_s75']
                                          and pz['paths'][k]['final_nav'] == PATHM[c][k]['final_nav'])]
    K5[c] = dict(ok=not bad, bad=bad)
    assert not bad, f'K5 {c} 自己的迴圈與 T.paths20 不同：{bad}'
    del pz; gc.collect()
    say(c, '完成', f'{time.time() - t_start:.0f}s', T.rss_mb(), 'MB')
acc['K5'] = dict(ok=all(v['ok'] for v in K5.values()), cells=K5)
assert all(v == {} for v in HOOKW.values()), 'hook_warning_counts 非空（不應發生：沒有掛勾）'

# ------------------------------------------------------------------ 敏感度：主跑一條（100 萬、位移 0）
SENS = {}; NAVS = {}
BASES_X2 = {w: base_arrays(w, 2.0) for w in WS}
for nm, (v, cst, BB) in dict(x2=('v3', 'x2', BASES_X2), v2=('v2', 'strict', {w: BASES[(w, 1.0)] for w in WS})).items():
    SENS[nm] = {}
    for c in CELLS:
        s, w = SW[c]
        r = run_cell(c, BB[w], version=v, cost=cst)
        HOOKW[f'{c}|{nm}'] = r.hook_warning_counts
        SENS[nm][c] = metrics(r.nav, full=True)
        NAVS[f'{c}|{nm}'] = r.nav.copy()
        del r; gc.collect()
    say('敏感度', nm, '完成', f'{time.time() - t_start:.0f}s', T.rss_mb(), 'MB')
assert all(v == {} for v in HOOKW.values())
T._set_version('v3')

# ------------------------------------------------------------------ 彙整
pc = lambda x: round(100 * float(x), 2)
med, worst = {}, {}
for c in CELLS:
    ps = list(PATHM[c].values())
    med[c] = dict(win={k: {x: float(np.median([p['win'][k][x] for p in ps])) for x in ('CAGR', 'maxDD', 'sharpe', 'calmar', 'CAGR_cal')} for k in WINS},
                  bears={k: float(np.median([p['bears'][k] for p in ps])) for k in BEARK})
    worst[c] = dict(maxDD_full_worst=float(min(p['win']['全期']['maxDD'] for p in ps)),
                    maxDD_window_worst={k: float(min(p['win'][k]['maxDD'] for p in ps)) for k in WINS},
                    bears_worst={k: float(min(p['bears'][k] for p in ps)) for k in BEARK},
                    cagr_full_min=float(min(p['win']['全期']['CAGR'] for p in ps)), cagr_full_max=float(max(p['win']['全期']['CAGR'] for p in ps)),
                    paths20_cal=dict(cagr_full_median=float(np.median([p['cagr_full_cal_s75'] for p in ps])),
                                     maxdd_median=float(np.median([p['maxdd_s75'] for p in ps])), maxdd_worst=float(min(p['maxdd_s75'] for p in ps))))
dif = {}
for c in CELLS:
    o = {}
    for k in ('全期', '驗證_2019-01～2026-10', '訓練_2008-01～2018-12'):
        for x in ('CAGR', 'maxDD'):
            d = np.array([PATHM[c][kk]['win'][k][x] - PATHM[CUR][kk]['win'][k][x] for kk, _, _ in KEYS])
            o[f'{k}|{x}'] = dict(median_pp=float(np.median(d) * 100), p10_pp=float(np.percentile(d, 10) * 100), n_pos=int((d > 0).sum()))
    dif[c] = o

# 原 S38
ORIG = json.loads((AG / 's38_risk_menu' / 'results.json').read_text())
om = ORIG['median']
assert set(om) == set(CELLS)


def spearman(a, b):
    return float(pd.Series(a).rank().corr(pd.Series(b).rank()))


Q = {}
L_cagr = [med[c]['win']['全期']['CAGR'] for c in CELLS]; L_dd = [med[c]['win']['全期']['maxDD'] for c in CELLS]
O_cagr = [om[c]['cagr_full'] for c in CELLS]; O_dd = [om[c]['maxdd'] for c in CELLS]
q1 = dict(rho_cagr_full=spearman(L_cagr, O_cagr), rho_maxdd_full=spearman(L_dd, O_dd),
          rho_cagr_window=spearman([med[c]['win']['對帳窗_2015-07～2026-10']['CAGR'] for c in CELLS], O_cagr),
          rho_maxdd_window=spearman([med[c]['win']['對帳窗_2015-07～2026-10']['maxDD'] for c in CELLS], O_dd),
          rho_cagr_valid_vs_orig2019=spearman([med[c]['win']['驗證_2019-01～2026-10']['CAGR'] for c in CELLS], [om[c]['cagr_2019'] for c in CELLS]),
          rho_sharpe_full=spearman([med[c]['win']['全期']['sharpe'] for c in CELLS], [om[c]['sharpe'] for c in CELLS]))
q1['verdict'] = '排序仍成立' if (q1['rho_cagr_full'] >= 0.8 and q1['rho_maxdd_full'] >= 0.8) else \
    '排序不完全成立（' + '、'.join(n for n, r in (('年化', q1['rho_cagr_full']), ('回撤', q1['rho_maxdd_full'])) if r < 0.8) + '面 ρ<0.8）'
Q['Q1'] = q1

x = np.array([5.0, 6.0, 7.0, 8.0])
slope = lambda ys: float(np.polyfit(x, np.asarray(ys) * 100, 1)[0])
q2 = dict(slope_full_w100=slope([med[cell(s, 1.0)]['win']['全期']['maxDD'] for s in SATS]))
q2['verdict'] = '仍成立' if -2.05 <= q2['slope_full_w100'] <= -1.23 else ('長期較平' if q2['slope_full_w100'] > -1.23 else '長期較陡')
q2['slope_full_by_w'] = {int(w * 100): slope([med[cell(s, w)]['win']['全期']['maxDD'] for s in SATS]) for w in WS}
q2['slope_by_window_w100'] = {k: slope([med[cell(s, 1.0)]['win'][k]['maxDD'] for s in SATS]) for k in WINS}
q2['slope_bears_w100'] = {k: slope([med[cell(s, 1.0)]['bears'][k] for s in SATS]) for k in BEARK}
q2['slope_cagr_full_by_w'] = {int(w * 100): slope([med[cell(s, w)]['win']['全期']['CAGR'] for s in SATS]) for w in WS}
q2['s8_pred_7pct'] = -22.3 - 1.64 * 7; q2['long_cur_maxdd_full'] = pc(med[CUR]['win']['全期']['maxDD'])
q2['orig_slope_w100_same_method'] = slope([om[cell(s, 1.0)]['maxdd'] for s in SATS])
Q['Q2'] = q2


def eff_table(win, src='long'):
    if src == 'long':
        get = lambda c: (med[c]['win'][win]['CAGR'], med[c]['win'][win]['maxDD'])
    else:
        get = lambda c: (om[c]['cagr_full'], om[c]['maxdd'])
    cc, cd = get(CUR); o = {}
    for c in CELLS:
        if c == CUR:
            continue
        g, d = get(c)
        gain = (d - cd) * 100
        if gain > 0:
            o[c] = dict(dd_shallower_pp=gain, cagr_cost_pp=(cc - g) * 100, cost_per_pp=(cc - g) * 100 / gain)
    A = [cell(0.5, 1.0), cell(0.6, 1.0)]; Bd = [cell(0.7, 0.75), cell(0.7, 0.5), cell(0.7, 0.25)]
    ma = [o[c]['cost_per_pp'] for c in A if c in o]; mb = [o[c]['cost_per_pp'] for c in Bd if c in o]
    mc = [o[c]['cost_per_pp'] for c in o if c not in A + Bd]
    res = dict(cells=o, a_only_sat=float(np.mean(ma)) if ma else None, b_only_0050share=float(np.mean(mb)) if mb else None,
               c_both=float(np.mean(mc)) if mc else None, n_a=len(ma), n_b=len(mb))
    if not ma or not mb:
        res['verdict'] = '無法比'
    else:
        res['verdict'] = '降 0050 占比較便宜，仍成立' if res['b_only_0050share'] < res['a_only_sat'] else '不成立（降 0050 占比沒有比較便宜）'
    return res


Q['Q3'] = dict(full=eff_table('全期'), window=eff_table('對帳窗_2015-07～2026-10'), orig_recomputed=eff_table(None, 'orig'))


def menu(get_dd, get_cagr, get_sh, ths):
    rows = {}
    for th in ths:
        ok = [c for c in CELLS if get_dd(c) >= th - 1e-12]
        if not ok:
            rows[str(th)] = '無'; continue
        best = max(ok, key=lambda c: (get_cagr(c), get_sh(c)))
        rows[str(th)] = dict(cell=best, cagr=pc(get_cagr(best)), maxdd=pc(get_dd(best)))
    return rows


TH0 = [-0.20, -0.25, -0.30, -0.35]; THL = [-0.40, -0.45, -0.50]
fm = lambda win, k: (lambda c: med[c]['win'][win][k])
Q['Q4'] = dict(
    long_full_median=menu(fm('全期', 'maxDD'), fm('全期', 'CAGR'), fm('全期', 'sharpe'), TH0 + THL),
    long_full_worst=menu(lambda c: worst[c]['maxDD_full_worst'], fm('全期', 'CAGR'), fm('全期', 'sharpe'), TH0 + THL),
    window_median=menu(fm('對帳窗_2015-07～2026-10', 'maxDD'), fm('對帳窗_2015-07～2026-10', 'CAGR'), fm('對帳窗_2015-07～2026-10', 'sharpe'), TH0),
    window_worst=menu(lambda c: worst[c]['maxDD_window_worst']['對帳窗_2015-07～2026-10'], fm('對帳窗_2015-07～2026-10', 'CAGR'),
                      fm('對帳窗_2015-07～2026-10', 'sharpe'), TH0),
    orig_median=ORIG['menu_by_median_dd'], orig_worst=ORIG['menu_by_worst_path_dd'])
shs = [med[c]['win']['全期']['sharpe'] for c in CELLS]
Q['Q5'] = dict(sharpe_min=float(min(shs)), sharpe_max=float(max(shs)), range=float(max(shs) - min(shs)),
               min_cell=CELLS[int(np.argmin(shs))], max_cell=CELLS[int(np.argmax(shs))],
               verdict='仍擠在一起（沒有白拿的）' if max(shs) - min(shs) <= 0.10 else '不再擠在一起（範圍 > 0.10）',
               by_window={k: dict(min=float(min(med[c]['win'][k]['sharpe'] for c in CELLS)), max=float(max(med[c]['win'][k]['sharpe'] for c in CELLS))) for k in WINS})

# 參照列
REF = {}
b0 = bench / bench.iloc[0] * 1e6
REF['0050'] = metrics(b0, full=False)
for w in WS[1:]:
    sidx = pd.Series(BASES[(w, 1.0)]['E50'], index=IDX).loc[IDX[t0]:]
    REF[f'混合{int(w * 100)}'] = metrics(sidx / sidx.iloc[0] * 1e6)
S139 = json.loads((AG / 'long_base_v3' / 's139_on_v3.json').read_text())['tables']['v3|strict|A']
REF['S139_A_v3（s139_on_v3.json，%）'] = dict(seg=S139['seg'], bears=S139['bears'])

# ------------------------------------------------------------------ 寫檔
out = dict(
    topic='LONG-S38：S38 風險偏好選擇表 16 格，2008-01～2026-10 長期帳戶重跑（描述性；任何格都不改預設）',
    PREREG_sha256=sha(HERE / 'PREREG.txt'), CODE_sha256=sha(Path(__file__)), n_trials=N_TRIALS,
    n_trials_note='N＝4,277（trial_ledger 最後一列 LONG-S30）＋本題 16 格＝4,293（第一版 4,306、第二版 4,301 都在任何結果前修訂）；總監會依實際更正；格−現行一律自己相減，不用 bench=base',
    units='比例（0.2344＝23.44%）；*_pp 為百分點；CAGR＝245 日口徑，CAGR_cal／cagr_full_cal_s75＝日曆天口徑',
    acceptance=acc, cells=CELLS, current=CUR, path_keys=[k for k, _, _ in KEYS], main_path=MAINK,
    main=MAIN, main_npos=NPOS, median20=med, worst20=worst, diff_vs_CUR=dif, questions=Q,
    sensitivity=SENS, reference=REF, orig_s38=dict(median=om, menu_by_median_dd=ORIG['menu_by_median_dd'], menu_by_worst_path_dd=ORIG['menu_by_worst_path_dd'],
                                                     efficiency=ORIG['efficiency'], SPEC_sha256=ORIG['SPEC_sha256']),
    paths=PATHM, n_exit=N_EXIT, hook_warning_counts=dict(n_runs=len(HOOKW), n_nonempty=int(sum(1 for v in HOOKW.values() if v)), all=HOOKW),
    meta=dict(engine_sha=T.SRC_SHA, runtime_s=round(time.time() - t_start, 1), maxrss_mb=T.rss_mb(), n_runs_main=16 * 20, n_runs_paths20_check=16 * 20,
              n_runs_sens=32, n_runs_accept=6))
(HERE / 'results.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding='utf-8')

idx_nav = IDX[t0:]
dfp = pd.DataFrame({k: v for k, v in NAVP.items()}, index=idx_nav); dfp.index.name = 'date'
for k in NAVP:
    assert len(NAVP[k]) == len(idx_nav)
with gzip.open(HERE / 'nav_paths_v3.csv.gz', 'wt', encoding='utf-8') as f:
    dfp.to_csv(f, float_format='%.4f')
dfm = pd.DataFrame({f'{c}|v3_strict': pd.Series(NAVP[f'{c}|{MAINK}'], index=idx_nav) for c in CELLS})
for k, v in NAVS.items():
    dfm[k.replace('|x2', '|v3_x2').replace('|v2', '|v2_strict')] = v.reindex(idx_nav)
dfm['0050含息'] = b0.reindex(idx_nav)
for w in WS[1:]:
    sidx = pd.Series(BASES[(w, 1.0)]['E50'], index=IDX).loc[IDX[t0]:]
    dfm[f'混合指數{int(w * 100)}'] = (sidx / sidx.iloc[0] * 1e6).reindex(idx_nav)
dfm.index.name = 'date'
with gzip.open(HERE / 'nav_main.csv.gz', 'wt', encoding='utf-8') as f:
    dfm.to_csv(f, float_format='%.4f')

say('寫檔完成', f'{time.time() - t_start:.0f}s', T.rss_mb(), 'MB')
for c in CELLS:
    m = med[c]['win']
    say(c, '訓練', pc(m['訓練_2008-01～2018-12']['CAGR']), '驗證', pc(m['驗證_2019-01～2026-10']['CAGR']), '08-15H1', pc(m['2008-01～2015-06']['CAGR']),
        '15H2-18', pc(m['2015-07～2018-12']['CAGR']), '全期', pc(m['全期']['CAGR']), 'DD', pc(m['全期']['maxDD']), '最差', pc(worst[c]['maxDD_full_worst']),
        'Sh', round(m['全期']['sharpe'], 3), '窗', pc(m['對帳窗_2015-07～2026-10']['CAGR']), pc(m['對帳窗_2015-07～2026-10']['maxDD']))
say(json.dumps({k: v.get('verdict') if isinstance(v, dict) else None for k, v in Q.items()}, ensure_ascii=False))
LOG.close()
