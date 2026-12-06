#!/usr/bin/env python3
"""LONG-S80：S80 凍結格 EXIT_ALLCASH_M_BR40（寬度 < 40% 全出場、全現金）原樣搬到 2008-01～2026-10 長期帳戶（long_base_v3 口徑），長期統一切法重判。
規格見 PREREG.txt（sha256 在 PREREG.sha256）。一律 python3 -I -B；不連網、不改任何既有檔。
正式：python3 -I -B run_long_s80.py        （results.json 已存在就拒跑；啟動時核對 PREREG.txt 與本檔 sha256）
乾跑：DRY=1 python3 -I -B run_long_s80.py  （只做結構檢查：載入、import、替換斷言、A0 是否通過、A2 寬度重算、訊號列數；不跑加狀態層的帳戶、不印報酬）
"""
import sys, os, json, time, hashlib, gc, math, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
DRY = os.environ.get('DRY') == '1'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s80')
OUT = (SCR / 'dry') if DRY else HERE
OUT.mkdir(parents=True, exist_ok=True)
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
if not DRY:
    assert not (HERE / 'results.json').exists(), 'results.json 已存在：正式跑只跑一次'
assert sha(HERE / 'PREREG.txt') == (HERE / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與 PREREG.sha256 不符'
for line in (HERE / 'CODE.sha256').read_text().strip().split('\n'):
    h, f = line.split(); assert sha(HERE / f) == h, f'{f} 與 CODE.sha256 不符'

LOG = open(OUT / 'run_log.txt', 'w', encoding='utf-8')
T0 = time.time()
rss_mb = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)


def log(*a):
    s = ' '.join(str(x) for x in a)
    line = f'[{time.time() - T0:7.1f}s {rss_mb()}MB] {s}'
    print(line, flush=True); LOG.write(line + '\n'); LOG.flush()


log('LONG-S80 start', 'DRY' if DRY else 'FORMAL', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
# ---------------------------------------------------------------- 載入（longtool 面板＋原 s80lib）
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                            # noqa: E402
import longlib as LB                                            # noqa: E402
K = T.K
P, U = T.panel()
_tmp = (K.TMP, K.S71.TMP, K.R.TMP)
sys.path.insert(0, str(AG / 's80_market_regime_layer'))
import s80lib as S                                              # noqa: E402
K.TMP, K.S71.TMP, K.R.TMP = _tmp                                # import s80lib 會改暫存路徑，立刻還原
S.K.TMP = _tmp[0]
assert S.SRC_SHA == dict(simulate_s10='606cf0e4c024f1c9bd7376876c71833f589190e17bad7cce92bab4aed68519aa',
                         simulate_s80='bb6ae8a77b0dac1de5658f80ad7b798fbdc0fc05cc5f5290f8197ed8b75063aa'), '引擎副本 sha 與原 S80 PREREG 不符'
s10lib = T.s10lib
FZ = json.loads((AG / 's80_market_regime_layer' / 'FROZEN.json').read_text())
assert FZ['frozen'] == 'EXIT_ALLCASH_M_BR40'
CELL = S.CELL[FZ['frozen']]
assert CELL == FZ['rule']
RT = T.surge_rt('B2')
IND, BR = S.indicators(P, U); WE = S.week_ends(P)
RAW = IND['BR40']
log('panel', P.T, 'rows x', len(P.COLS), 'cols; t0', P.t0, str(P.IDX[P.t0].date()), '->', str(P.IDX[-1].date()))
COST = {'strict': T.COSTS['strict'], 'x125': dict(cmult=1.25, xslip=0.003, oddx=0.0), 'x2': T.COSTS['strict_x2']}
SHIFTS, CAPS = K.SHIFTS, K.CAPS
SG = {s: s10lib.make_signal_s10(P, U, RT, shift=s) for s in SHIFTS}
for s in SHIFTS:
    log('shift', s, 'signal rows', int(np.asarray(SG[s]['sigrows'], bool).sum()), 'first', str(P.IDX[int(np.flatnonzero(SG[s]['sigrows'])[0])].date()))
N_TRIALS = 4375


def sim(sg2, cm, cap=1e6, version='v3', cost='strict'):
    T._set_version(version)
    S2, ekw = s10lib.variant_S(sg2, 'E0')
    nav, lg, st = S.simulate_s80(P, S2, U, cost=COST[cost], capital=cap, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, cashmode=cm, **ekw)
    return nav, lg, st


def rule(s, raw=None):
    sg2, cm, szm, st, ch = S.apply_rule(P, U, SG[s], CELL, IND, WE, raw_override=raw)
    assert szm is None and cm is not None
    return sg2, cm, st


ACC = {}
# ---------------------------------------------------------------- A2 寬度獨立重算（G 與自己算的 60 日均線，不用 F_MA60）
G = P.G
ma = pd.DataFrame(G).rolling(60, min_periods=60).mean().to_numpy()
with np.errstate(invalid='ignore'):
    fma = np.isfinite(ma) & np.isfinite(G) & (G > ma)
del ma; gc.collect()
a2 = dict(max_abs=0.0, flag_diff=0, rows=0)
for s in SHIFTS:
    for k in np.flatnonzero(SG[s]['sigrows']):
        if k < P.t0:
            continue
        nu = U[k].sum()
        b2 = (U[k] & fma[k]).sum() / nu if nu >= 50 else np.nan
        a2['rows'] += 1
        if np.isfinite(b2) or np.isfinite(BR[k]):
            a2['max_abs'] = max(a2['max_abs'], float(abs(b2 - BR[k])))
        a2['flag_diff'] += int((np.isfinite(b2) and b2 < 0.4) != bool(RAW[k]))
a2['fma_vs_F_MA60_cells_diff_from_t0'] = int((fma[P.t0:] != P.F_MA60[P.t0:]).sum())
del fma; gc.collect()
ACC['A2'] = dict(**a2, ok=bool(a2['max_abs'] < 1e-12 and a2['flag_diff'] == 0))
log('A2', ACC['A2'])
assert ACC['A2']['ok'], 'A2 寬度重算不符'

# ---------------------------------------------------------------- A0／A1 原版＝基底
r2 = lambda x: np.round(np.asarray(x, float), 2)
A0 = {}
BASE_MAIN = {}
for ver, cst, bk in (('v3', 'strict', 'strict'), ('v3', 'x2', 'x2'), ('v2', 'strict', 'strict')):
    nav, lg, st = sim(SG[0], None, version=ver, cost=cst)
    b = LB.load_base(ver, bk)
    same_idx = bool(nav.index.equals(b.index))
    d = float(np.abs(r2(nav.values) - r2(b['navC'].values)).max()) if same_idx else float('nan')
    A0[f'{ver}_{cst}'] = dict(same_dates=same_idx, n=len(nav), max_abs_cents=d, final=float(nav.iloc[-1]))
    BASE_MAIN[(ver, cst)] = (nav, lg, st)
tr = T.run()
A0['v3_strict']['bitwise_vs_longtool_run'] = bool(np.array_equal(tr.nav.values, BASE_MAIN[('v3', 'strict')][0].values))
A0['v3_strict']['final_rounded'] = round(A0['v3_strict']['final'], 2)
del tr; gc.collect()
ok0 = all(v['same_dates'] and v['max_abs_cents'] == 0 for v in A0.values()) and A0['v3_strict']['bitwise_vs_longtool_run'] and A0['v3_strict']['final_rounded'] == 52939143.42
ACC['A0'] = dict(**A0, ok=bool(ok0))
log('A0 ok', ok0, {k: (v['same_dates'], v['max_abs_cents']) for k, v in A0.items()})
assert ok0, 'A0 原版≠基底'
if DRY:
    nsig = {s: int(np.asarray(SG[s]['sigrows'], bool).sum()) for s in SHIFTS}
    sg2, cm, st = rule(0, raw=np.zeros(P.T, bool))
    log('DRY structure: cm all zero', bool((cm == 0).all()), 'nsig', nsig, 'st keys of base engine', sorted(k for k in BASE_MAIN[('v3', 'strict')][2].keys())[:40])
    log('DRY done (no rule account simulated)')
    LOG.close()
    sys.exit(0)

# A1 永遠不弱
sg2, cm, st = rule(0, raw=np.zeros(P.T, bool))
n1, _, _ = sim(sg2, cm)
ACC['A1'] = dict(cm_all_zero=bool((cm == 0).all()), bitwise=bool(np.array_equal(n1.values, BASE_MAIN[('v3', 'strict')][0].values)))
ACC['A1']['ok'] = ACC['A1']['cm_all_zero'] and ACC['A1']['bitwise']
log('A1', ACC['A1']); assert ACC['A1']['ok']
del n1, sg2, cm, st

# ---------------------------------------------------------------- 20 條路徑（主口徑＋敏感度）
WINS = {'TR': ('2008-01', '2018-12'), 'VA': ('2019-01', '2026-10'), 'FULL': ('2008-01', '2026-10'), 'A_0815H1': ('2008-01', '2015-06'),
        'B_15H2_18': ('2015-07', '2018-12'), 'X08_09_18': ('2009-01', '2018-12'), 'D05_1003_18': ('2010-03', '2018-12')}
BEARK = list(LB.BEARS)


def full_underwater(nav, a, b):
    seg = nav.loc[a:b]; dd = seg / seg.cummax() - 1; tr_ = dd.idxmin()
    pk_val = nav.loc[:tr_].max(); pk = nav.loc[:tr_].idxmax()
    after = nav.loc[pk:]; rec = after[after >= pk_val]; rec = rec[rec.index > pk]
    end = rec.index[0] if len(rec) else nav.index[-1]
    w = nav.loc[pk:end]; trough = w.idxmin()
    return dict(peak=str(pk.date()), trough=str(trough.date()), recovered=(str(rec.index[0].date()) if len(rec) else None), depth=float(w.min() / pk_val - 1))


def stats(nav):
    o = {w: {k: v for k, v in LB.window(nav, a, b, N_TRIALS).items() if k in ('CAGR', 'CAGR_cal', 'maxDD', 'calmar', 'sharpe', 'dsr', 'dd_peak', 'dd_trough', 'dd_recovered')}
         for w, (a, b) in WINS.items()}
    o['bears'] = {k: float(v['mdd']) for k, v in LB.bears(nav).items()}
    o['uw'] = {k: full_underwater(nav, a, b) for k, (a, b) in LB.BEARS.items()}
    # 原切法（原 S80：日曆天 s80lib.cagr／maxdd；基底日 2015-12-31）
    A_, M_, E_ = P.IDX[P.t0], pd.Timestamp('2015-12-31'), P.IDX[-1]
    o['orig'] = {w: dict(cagr=S.cagr(S.window(nav, a, b)), maxdd=S.maxdd(S.window(nav, a, b))) for w, (a, b) in dict(train=(A_, M_), valid=(M_, E_), full=(A_, E_)).items()}
    for w in o['orig'].values():
        w['calmar'] = w['cagr'] / abs(w['maxdd'])
    o['final'] = float(nav.iloc[-1])
    return o


def run_paths(version, cost, keep=False):
    out = {'base': {}, 'rule': {}}; navs = {}; ep = {}
    for s in SHIFTS:
        sg2, cm, st = rule(s)
        for cap in CAPS:
            key = f'{int(cap / 1e4)}萬|+{s}'
            nb, lb, sb = sim(SG[s], None, cap, version, cost)
            nr, lr, sr = sim(sg2, cm, cap, version, cost)
            out['base'][key] = stats(nb); out['rule'][key] = stats(nr)
            out['base'][key]['n_trades'] = int(len(lb)); out['rule'][key]['n_trades'] = int(len(lr))
            ks = np.flatnonzero(SG[s]['sigrows']); w = st[ks]
            ep[key] = dict(n_weak_sig=int(w.sum()), n_events=int(((w[1:]) & (~w[:-1])).sum() + int(w[0])), cash_day_frac=float((cm[P.t0 + 1:P.T] == 2).mean()))
            if keep:
                navs[f'base|{key}'] = nb; navs[f'rule|{key}'] = nr
            del nb, lb, sb, nr, lr, sr
        gc.collect()
    return out, navs, ep


def paired(out):
    keys = list(out['base'])
    J = {}
    for w in WINS:
        b = lambda f: np.array([out['base'][k][w][f] for k in keys]); r = lambda f: np.array([out['rule'][k][w][f] for k in keys])
        dc = (r('CAGR') - b('CAGR')) * 100; dd = (r('maxDD') - b('maxDD')) * 100; dk = r('calmar') - b('calmar')
        J[w] = dict(dCAGR_med=float(np.median(dc)), dCAGR_min=float(dc.min()), dCAGR_max=float(dc.max()), nCAGR_pos=int((dc > 1e-9).sum()),
                    dMDD_med=float(np.median(dd)), nMDD_shallower=int((dd > 1e-9).sum()), dCalmar_med=float(np.median(dk)), nCalmar_pos=int((dk > 1e-12).sum()),
                    base_CAGR_med=float(np.median(b('CAGR'))), rule_CAGR_med=float(np.median(r('CAGR'))), base_MDD_med=float(np.median(b('maxDD'))), rule_MDD_med=float(np.median(r('maxDD'))),
                    base_calmar_med=float(np.median(b('calmar'))), rule_calmar_med=float(np.median(r('calmar'))))
    J['bears'] = {}
    for bk in BEARK:
        d = np.array([(out['rule'][k]['bears'][bk] - out['base'][k]['bears'][bk]) * 100 for k in keys])
        u = np.array([(out['rule'][k]['uw'][bk]['depth'] - out['base'][k]['uw'][bk]['depth']) * 100 for k in keys])
        J['bears'][bk] = dict(d_med=float(np.median(d)), n_shallower=int((d > 1e-9).sum()), d_min=float(d.min()), d_max=float(d.max()),
                              base_med=float(np.median([out['base'][k]['bears'][bk] for k in keys])), rule_med=float(np.median([out['rule'][k]['bears'][bk] for k in keys])),
                              uw_depth_d_med=float(np.median(u)))
    J['orig'] = {}
    for w in ('train', 'valid', 'full'):
        dc = np.array([(out['rule'][k]['orig'][w]['cagr'] - out['base'][k]['orig'][w]['cagr']) * 100 for k in keys])
        dd = np.array([(out['rule'][k]['orig'][w]['maxdd'] - out['base'][k]['orig'][w]['maxdd']) * 100 for k in keys])
        dk = np.array([out['rule'][k]['orig'][w]['calmar'] - out['base'][k]['orig'][w]['calmar'] for k in keys])
        J['orig'][w] = dict(dCAGR_med=float(np.median(dc)), nCAGR_pos=int((dc > 1e-9).sum()), dMDD_med=float(np.median(dd)), nMDD_shallower=int((dd > 1e-9).sum()),
                            nCalmar_pos=int((dk > 1e-12).sum()), base_cagr_med=float(np.median([out['base'][k]['orig'][w]['cagr'] for k in keys])),
                            rule_cagr_med=float(np.median([out['rule'][k]['orig'][w]['cagr'] for k in keys])),
                            base_mdd_med=float(np.median([out['base'][k]['orig'][w]['maxdd'] for k in keys])), rule_mdd_med=float(np.median([out['rule'][k]['orig'][w]['maxdd'] for k in keys])))
    return J


def gates(J):
    tr, va, fu, be = J['TR'], J['VA'], J['FULL'], J['bears']
    nb = sum(be[k]['d_med'] > 1e-9 for k in BEARK); nb6 = sum(be[k]['d_med'] > 1e-9 for k in BEARK if k != '2008')
    g = dict(T=bool(tr['dCAGR_med'] >= -1.0 and tr['dMDD_med'] >= 3.0 and tr['nCalmar_pos'] >= 15),
             V1=bool(va['dCAGR_med'] >= -2.0), V2=bool(va['nMDD_shallower'] >= 15 and va['dMDD_med'] >= 3.0), V3=bool(va['nCalmar_pos'] >= 15),
             V4=bool(fu['dCAGR_med'] >= -1.0 and fu['dMDD_med'] >= 5.0), B=bool(nb >= 5 and nb6 >= 4))
    g['n_bears_shallower'] = int(nb); g['n_bears_shallower_ex2008'] = int(nb6)
    g['all_pass'] = bool(all(g[x] for x in ('T', 'V1', 'V2', 'V3', 'V4', 'B')))
    edge = []
    for nm, v, th in (('T.dCAGR', tr['dCAGR_med'], -1.0), ('T.dMDD', tr['dMDD_med'], 3.0), ('V1', va['dCAGR_med'], -2.0), ('V2.dMDD', va['dMDD_med'], 3.0),
                      ('V4.dCAGR', fu['dCAGR_med'], -1.0), ('V4.dMDD', fu['dMDD_med'], 5.0)):
        if abs(v - th) < 0.005:
            edge.append(nm)
    g['edge'] = edge
    o = J['orig']
    g['orig_split'] = dict(train_eligible=bool(o['train']['dCAGR_med'] >= -1.0 and o['train']['dMDD_med'] >= 3.0 and o['train']['nCalmar_pos'] >= 15),
                           V1=bool(o['valid']['dCAGR_med'] >= -2.0), V2=bool(o['valid']['nMDD_shallower'] >= 15 and o['valid']['dMDD_med'] >= 3.0),
                           V3=bool(o['valid']['nCalmar_pos'] >= 15), V4=bool(o['full']['dCAGR_med'] >= -1.0 and o['full']['dMDD_med'] >= 5.0))
    return g


RES = dict(task='LONG-S80', frozen=FZ['frozen'], rule=CELL, n_trials=N_TRIALS, n_trials_note='4,375（ledger 最新 LONG-S10）＋0：凍結格已計入原 S80 的 +66；原版格逐位等於基底屬驗收格',
           sha=dict(PREREG=sha(HERE / 'PREREG.txt'), code=sha(HERE / 'run_long_s80.py'), longtool=sha(AG / 'long_tool' / 'longtool.py'), longlib=sha(AG / 'long_base_v3' / 'longlib.py'),
                    s80lib=sha(AG / 's80_market_regime_layer' / 's80lib.py'), FROZEN=sha(AG / 's80_market_regime_layer' / 'FROZEN.json'), engine=S.SRC_SHA),
           windows=WINS, bears_def=LB.BEARS)
PATHS = {}; JUDGE = {}; EP = {}
for ver, cst in (('v3', 'strict'), ('v3', 'x125'), ('v3', 'x2'), ('v2', 'strict')):
    key = f'{ver}_{cst}'
    out, navs, ep = run_paths(ver, cst, keep=(key == 'v3_strict'))
    if key == 'v3_strict':
        NAVP = navs
        # A0b：原版 20 條期末 vs results_v3
        rv = json.loads((AG / 's75_continuous_2008_2026' / 'v3_2026-11-25_limit7' / 'results_v3.json').read_text())['versions']['V_BRIDGE']['paths']
        rel = max(abs(out['base'][k]['final'] / rv[k]['final_nav'] - 1) for k in out['base'])
        ACC['A0b'] = dict(max_rel=float(rel), ok=bool(rel < 1e-9)); log('A0b', ACC['A0b']); assert ACC['A0b']['ok']
    J = paired(out); g = gates(J)
    PATHS[key] = out; JUDGE[key] = dict(paired=J, gates=g); EP[key] = ep
    log(key, 'gates', {k: g[k] for k in ('T', 'V1', 'V2', 'V3', 'V4', 'B', 'all_pass')}, 'TR dCAGR', round(J['TR']['dCAGR_med'], 2), 'VA dCAGR', round(J['VA']['dCAGR_med'], 2),
        'FULL dCAGR', round(J['FULL']['dCAGR_med'], 2), 'FULL dMDD', round(J['FULL']['dMDD_med'], 2))
RES['acceptance_pre'] = dict(ACC)
RES['judge'] = JUDGE
RES['verdict'] = ('通過：長期改變原結論，值得獨立複製（不改預設）' if JUDGE['v3_strict']['gates']['all_pass'] else '不通過：長期維持原結論，維持現行')
RES['events_paths'] = EP
RES['paths'] = PATHS

# ---------------------------------------------------------------- 主路徑詳細（v3 嚴＋各口徑）
nb, lb, sb = BASE_MAIN[('v3', 'strict')]
sg2, cm, st = rule(0)
nr, lr, sr = sim(sg2, cm)
assert np.array_equal(nr.values, NAVP['rule|100萬|+0'].values)
# A3 機械檢查
ks = np.flatnonzero(SG[0]['sigrows']); wk = st[ks]
weak_exec = set(int(k) + 1 for k in ks[wk])
ent = lr['ent_t'].astype(int).tolist() if len(lr) else []
npos = K.npos_series(P, lr).reindex(nr.index).fillna(0).to_numpy()
rr = nr.pct_change().to_numpy()
ti = np.arange(P.t0, P.T)
cmm = cm[P.t0:P.T]; cmp_ = np.r_[0, cm[P.t0:P.T - 1]]
mask = (cmm == 2) & (cmp_ == 2) & (npos == 0) & (np.r_[1, npos[:-1]] == 0)
held = (cmm == 2) & (cmp_ == 2) & (npos > 0)
ACC['A3'] = dict(buys_on_weak_exec_days=int(sum(1 for e in ent if e in weak_exec)), allcash_days=int(mask.sum()), allcash_max_abs_ret=float(np.nanmax(np.abs(rr[mask]))) if mask.any() else 0.0,
                 weak_days_with_positions=int(held.sum()), weak_days_with_positions_dates=[str(nr.index[i].date()) for i in np.flatnonzero(held)][:40],
                 engine_counts={k: sr[k] for k in ('sell_defer_limdn', 'sell_defer_noopen', 'sell_partial_cap', 'blk_limup', 'blk_lot', 'blk_min', 'n_buy') if k in sr})
ACC['A3']['ok'] = bool(ACC['A3']['buys_on_weak_exec_days'] == 0 and ACC['A3']['allcash_max_abs_ret'] < 1e-9)
log('A3', {k: v for k, v in ACC['A3'].items() if k != 'weak_days_with_positions_dates'}); assert ACC['A3']['ok']
RES['acceptance'] = ACC

bench = T.bench_nav()
REP = {}
REP['v3_strict'] = LB.report(nr, N_TRIALS, bench=nb)
REP['v3_strict_base'] = LB.report(nb, N_TRIALS, bench=bench)
MAIN = {'base_v3s': nb, 'rule_v3s': nr}
for ver, cst in (('v3', 'x125'), ('v3', 'x2'), ('v2', 'strict')):
    b_, _, _ = sim(SG[0], None, 1e6, ver, cst); r_, _, _ = sim(sg2, cm, 1e6, ver, cst)
    tag = f'{ver}{cst}'
    MAIN[f'base_{tag}'] = b_; MAIN[f'rule_{tag}'] = r_
    REP[f'{ver}_{cst}'] = LB.report(r_, N_TRIALS, bench=b_)
RES['main_report'] = REP
RES['main_trades'] = dict(base=int(len(lb)), rule=int(len(lr)), base_closed=int((lb['why'] != 'open_end').sum()), rule_closed=int((lr['why'] != 'open_end').sum()),
                          rule_why=lr['why'].value_counts().to_dict(), engine_base={k: sb[k] for k in ('n_buy', 'e50_orders', 'e50_cost') if k in sb},
                          engine_rule={k: sr[k] for k in ('n_buy', 'e50_orders', 'e50_cost') if k in sr})

# ---------------------------------------------------------------- 出場事件與集中度
dates = P.IDX
evs = []
i = 0
while i < len(ks):
    if wk[i]:
        j = i
        while j + 1 < len(ks) and wk[j + 1]:
            j += 1
        k_exit = int(ks[i]); k_back = int(ks[j + 1]) if j + 1 < len(ks) else None
        ex = k_exit + 1; bk = (k_back + 1) if k_back is not None else P.T - 1
        evs.append(dict(exit_sig=str(dates[k_exit].date()), exit_exec=str(dates[ex].date()), n_weak_sig=int(j - i + 1), br_at_exit=float(BR[k_exit]),
                        back_sig=(str(dates[k_back].date()) if k_back is not None else None), back_exec=(str(dates[bk].date()) if k_back is not None else None),
                        days_out=int(bk - ex), ret_0050=float(P.E50[bk] / P.E50[ex - 1] - 1),
                        ret_base=float(nb.loc[dates[bk]] / nb.loc[dates[ex - 1]] - 1), ret_rule=float(nr.loc[dates[bk]] / nr.loc[dates[ex - 1]] - 1), _ex=ex))
        i = j + 1
    else:
        i += 1
ld = (np.log(nr) - np.log(nb)).diff().fillna(0.0)
yr = ld.groupby(ld.index.year).sum() * 100
lab = pd.Series('pre', index=ld.index, dtype=object)
for n_, e in enumerate(evs):
    lab.loc[dates[e['_ex']]:] = f"E{n_ + 1:02d}_{e['exit_sig']}"
by_ev = ld.groupby(lab).sum() * 100
tot = float(ld.sum() * 100)
for n_, e in enumerate(evs):
    e['logdiff_pp_attrib'] = float(by_ev.get(f"E{n_ + 1:02d}_{e['exit_sig']}", 0.0)); e.pop('_ex')
ev2008 = [k for k in by_ev.index if k != 'pre' and k.split('_')[1].startswith('2008')]
conc = dict(total_logdiff_pp=tot, pre_first_event_pp=float(by_ev.get('pre', 0.0)), by_year_pp={int(k): float(v) for k, v in yr.items()},
            by_event_pp={k: float(v) for k, v in by_ev.items()}, events_2008=ev2008, sum_2008_events_pp=float(by_ev[ev2008].sum()) if ev2008 else 0.0,
            total_ex_2008_events_pp=float(tot - (by_ev[ev2008].sum() if ev2008 else 0.0)),
            top_event=(by_ev.drop('pre', errors='ignore').idxmax() if len(evs) else None), top_event_pp=(float(by_ev.drop('pre', errors='ignore').max()) if len(evs) else None),
            worst_event=(by_ev.drop('pre', errors='ignore').idxmin() if len(evs) else None), worst_event_pp=(float(by_ev.drop('pre', errors='ignore').min()) if len(evs) else None),
            n_events_positive=int((by_ev.drop('pre', errors='ignore') > 0).sum()), n_events=len(evs))
seg_weak = {}
for w, (a, b) in WINS.items():
    pa, pb = pd.Period(a, 'M').to_timestamp(), pd.Period(b, 'M').to_timestamp(how='end')
    sel = [(dates[k] >= pa) and (dates[k] <= pb) for k in ks]
    seg_weak[w] = dict(n_sig=int(np.sum(sel)), n_weak=int(np.sum(np.array(sel) & wk)))
weak_by_year = pd.Series(wk.astype(int), index=dates[ks].year).groupby(level=0).sum().to_dict()
RES['events'] = dict(main=evs, concentration=conc, weak_sig_by_segment=seg_weak, weak_sig_by_year={int(k): int(v) for k, v in weak_by_year.items()},
                     cash_day_frac_main=float((cm[P.t0 + 1:P.T] == 2).mean()))
log('events', len(evs), 'total logdiff pp', round(tot, 2), '2008 events', round(conc['sum_2008_events_pp'], 2), 'ex2008', round(conc['total_ex_2008_events_pp'], 2))

# ---------------------------------------------------------------- 安慰劑（照原 S80：循環平移 30 次，seed 80）
rng = np.random.default_rng(80)
PL = []
WP = {k: WINS[k] for k in ('TR', 'VA', 'FULL')}
bw = {w: LB.window(nb, a, b) for w, (a, b) in WP.items()}
for i, off in enumerate(rng.integers(250, P.T - 250, size=30)):
    s2, c2, _ = rule(0, raw=np.roll(RAW, int(off)))
    n2, _, _ = sim(s2, c2)
    row = dict(i=i, offset=int(off))
    for w, (a, b) in WP.items():
        x = LB.window(n2, a, b)
        row[f'{w}_dCAGR'] = (x['CAGR'] - bw[w]['CAGR']) * 100; row[f'{w}_dMDD'] = (x['maxDD'] - bw[w]['maxDD']) * 100
    PL.append(row); del n2, s2, c2
pl = pd.DataFrame(PL)
real = {}
for w, (a, b) in WP.items():
    x = LB.window(nr, a, b)
    real[f'{w}_dCAGR'] = (x['CAGR'] - bw[w]['CAGR']) * 100; real[f'{w}_dMDD'] = (x['maxDD'] - bw[w]['maxDD']) * 100
RES['placebo'] = {k: dict(real=float(v), p10=float(pl[k].quantile(.1)), p50=float(pl[k].median()), p90=float(pl[k].quantile(.9)), pct_below_real=float((pl[k] < v).mean() * 100))
                  for k, v in real.items()}
RES['placebo_rows'] = PL
log('placebo done')

# ---------------------------------------------------------------- DATA-05
gl = pd.read_csv(AG / 'data05_pre2015_gap' / 'gap_list.csv', dtype={'code': str})
gl.columns = [c.lstrip('﻿') for c in gl.columns]
selA = gl['verdict'].astype(str).str.startswith('轉上市：上市後部分 asoul 與 data_panel 都沒有') | (gl['code'] == '6176')
gA = gl[selA].copy()
gA['ld'] = pd.to_datetime(gA['list_date']); gA['ed'] = pd.to_datetime(gA['end_date'])
rows = []; flip_rows = []
for k in ks:
    d = dates[k]
    if d > pd.Timestamp('2010-03-31') or k < P.t0:
        continue
    n = int(U[k].sum()); a = int((U[k] & P.F_MA60[k]).sum())
    m = 0
    for _, g_ in gA.iterrows():
        if g_['ld'] <= d <= g_['ed']:
            j = P.ci.get(g_['code'])
            if j is None or not U[k, j]:
                m += 1
    lo, hi = a / (n + m), (a + m) / (n + m)
    fl = bool((lo < 0.4) != (hi < 0.4))
    rows.append(dict(sig=str(d.date()), n=n, above=a, m_missing=m, br=float(BR[k]), br_lo=lo, br_hi=hi, weak=bool(RAW[k]), flip_possible=fl))
    if fl:
        flip_rows.append(int(k))
rlo = RAW.copy(); rhi = RAW.copy()
rlo[flip_rows] = True; rhi[flip_rows] = False
D05 = dict(n_A_codes=int(len(gA)), rows=rows, flip_rows=[str(dates[k].date()) for k in flip_rows])
for nm, rw in (('all_weak', rlo), ('all_not_weak', rhi)):
    s2, c2, _ = rule(0, raw=rw); n2, _, _ = sim(s2, c2)
    MAIN[f'rule_d05_{nm}'] = n2
    D05[nm] = dict(same_as_main=bool(np.array_equal(n2.values, nr.values)),
                   seg={w: dict(CAGR=LB.window(n2, a, b)['CAGR'], maxDD=LB.window(n2, a, b)['maxDD']) for w, (a, b) in WINS.items()},
                   bears={k: v['mdd'] for k, v in LB.bears(n2).items()})
RES['data05'] = D05
log('DATA-05 flip rows', D05['flip_rows'])

# ---------------------------------------------------------------- 官方漲跌家數交叉核對（2015-01-05 起）
bt = ROOT / 'raw' / 'tsd_extra' / 'breadth_twse'
off = pd.concat([pd.read_parquet(f) for f in sorted(bt.glob('*/*.parquet'))], ignore_index=True)
off['date'] = pd.to_datetime(off['date']); off = off.drop_duplicates('date').set_index('date').sort_index()
psha = {str(f.relative_to(ROOT)): sha(f) for f in sorted(bt.glob('*/*.parquet'))}
Rr = P.R; Cr = P.C
traded = np.isfinite(Cr) & (Cr > 0)
mk = getattr(P, 'MK', None)
lst = (mk.astype(bool) if mk is not None else np.isfinite(Cr)) & traded
cmp_rows = []
t15 = int(np.searchsorted(dates.values, np.datetime64('2015-01-05')))
for t in range(t15, P.T):
    d = dates[t]
    if d not in off.index:
        continue
    r = Rr[t]
    for nm, msk in (('listed', lst[t]), ('pool', U[t] & traded[t])):
        cmp_rows.append(dict(date=d, univ=nm, up=int((msk & (r > 0)).sum()), down=int((msk & (r < 0)).sum()), flat=int((msk & (r == 0)).sum())))
cd = pd.DataFrame(cmp_rows)
X = {}
for nm in ('listed', 'pool'):
    c = cd[cd.univ == nm].set_index('date').join(off[['up', 'down', 'flat']], rsuffix='_off', how='inner')
    upr = c['up'] / (c['up'] + c['down']); upo = c['up_off'] / (c['up_off'] + c['down_off'])
    X[nm] = dict(n_days=int(len(c)), mad_up=float((c['up'] - c['up_off']).abs().mean()), mad_down=float((c['down'] - c['down_off']).abs().mean()),
                 mean_total_self=float((c['up'] + c['down'] + c['flat']).mean()), mean_total_off=float((c['up_off'] + c['down_off'] + c['flat_off']).mean()),
                 corr_up_ratio=float(np.corrcoef(upr, upo)[0, 1]), sign_agree_net=float((np.sign(c['up'] - c['down']) == np.sign(c['up_off'] - c['down_off'])).mean()))
adr = (off['up'] / (off['up'] + off['down'])).rolling(60, min_periods=60).mean()
sigd = [dates[k] for k in ks if dates[k] >= pd.Timestamp('2015-01-05')]
a_ = pd.Series([adr.get(d, np.nan) for d in sigd], index=sigd); b_ = pd.Series([BR[P.IDX.get_loc(d)] for d in sigd], index=sigd)
ok_ = a_.notna() & b_.notna()
wself = (b_[ok_] < 0.4)
q = float(wself.mean()); thr = float(a_[ok_].quantile(q)) if q > 0 else float('nan')
woff = a_[ok_] <= thr if q > 0 else pd.Series(False, index=a_[ok_].index)
X['signal_rows'] = dict(n=int(ok_.sum()), corr_br_vs_off_adr60=float(np.corrcoef(a_[ok_], b_[ok_])[0, 1]), weak_frac_self=q, off_threshold=thr,
                        weak_agree=float((wself == woff).mean()), weak_self_dates=[str(d.date()) for d in wself.index[wself]], weak_off_dates=[str(d.date()) for d in woff.index[woff]])
X['parquet_sha'] = psha
RES['official_crosscheck'] = X
log('official crosscheck', X['listed'], X['pool'], {k: v for k, v in X['signal_rows'].items() if 'dates' not in k})

# ---------------------------------------------------------------- 寫檔
RES['runtime_s'] = round(time.time() - T0, 1); RES['maxrss_mb'] = rss_mb()
RES['hook_warning'] = '不適用（本題不用 longtool 掛勾）'
dfm = pd.DataFrame({k: v for k, v in MAIN.items()}).round(2)
dfm['e0050'] = bench.reindex(dfm.index).round(4)
dfm['br'] = pd.Series(BR, index=P.IDX).reindex(dfm.index).round(6)
dfm['weak_state'] = pd.Series(st.astype(int), index=P.IDX).reindex(dfm.index)
dfm['cashmode'] = pd.Series(cm[:P.T], index=P.IDX).reindex(dfm.index)
dfm.index.name = 'date'; dfm.to_csv(HERE / 'nav_main.csv.gz')
dfp = pd.DataFrame(NAVP).round(2); dfp.index.name = 'date'; dfp.to_csv(HERE / 'nav_paths_v3.csv.gz')
(HERE / 'results.json').write_text(json.dumps(RES, ensure_ascii=False, indent=1, default=str))
log('done', RES['verdict'], 'runtime', RES['runtime_s'])
LOG.close()
