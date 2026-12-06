#!/usr/bin/env python3
"""LONG-S133B：S133 籌碼確認層（董監質押 PLEDGE、內部人轉讓事前申報 PDSELL 兩訊號 16 格）原格原判定，搬到 2008～2026 長期帳戶（long_base_v3 口徑），並重判原凍結格 C2（rerank|PLEDGE|1）。規格見 PREREG.txt。
架構與判定程式沿用 agents/long_s133/run_long_s133.py（複製後只換訊號、試驗數、輸出路徑，並加 C2 重判段）。
一律 python3 -I -B；不連網、不改任何既有檔。
正式：python3 -I -B run_long_s133b.py        （results.json 已存在就拒跑；啟動時核對 PREREG.txt 與程式 sha256）
乾跑：DRY=1 python3 -I -B run_long_s133b.py  （引擎換成假引擎：淨值與交易都是和報酬無關的亂數；0050 也換亂數；不讀任何真實帳戶淨值）
"""
import sys, os, ast, json, time, hashlib, gc, math, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
DRY = os.environ.get('DRY') == '1'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s133b')
OUT = (SCR / 'dry') if DRY else HERE
OUT.mkdir(parents=True, exist_ok=True)
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
if not DRY:
    assert not (HERE / 'results.json').exists(), 'results.json 已存在：正式跑只跑一次'
assert sha(HERE / 'PREREG.txt') == (HERE / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與 PREREG.sha256 不符'
for line in (HERE / 'CODE.sha256').read_text().strip().split('\n'):
    h, f = line.split(); assert sha(HERE / f) == h, f'{f} 與 CODE.sha256 不符'

LOG = open(OUT / ('run_log_dry.txt' if DRY else 'run_log.txt'), 'w', encoding='utf-8')
T0 = time.time()
rss_mb = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)


def log(*a):
    s = ' '.join(str(x) for x in a)
    line = f'[{time.time() - T0:7.1f}s {rss_mb()}MB] {s}'
    print(line, flush=True); LOG.write(line + '\n'); LOG.flush()


log('LONG-S133B start', 'DRY(合成資料)' if DRY else 'FORMAL', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
sys.path.insert(0, str(AG / 'long_tool')); sys.path.insert(0, str(HERE))
import longtool as T                                            # noqa: E402
import longlib as LB                                            # noqa: E402
import s133blong as S                                           # noqa: E402
K = T.K
N_TRIALS = 4436
SRV, SRV2 = 0.25, 0.04
SHIFTS, CAPS = list(K.SHIFTS), list(K.CAPS)
PATHS = [f'{int(c / 1e4)}萬|+{s}' for s in SHIFTS for c in CAPS]
MAIN = '100萬|+0'
FOUR = [f'100萬|+{s}' for s in SHIFTS]
COST = {'strict': T.COSTS['strict'], 'x125': dict(cmult=1.25, xslip=0.003, oddx=0.0), 'x2': T.COSTS['strict_x2']}
VCS = [('v3', 'strict'), ('v3', 'x125'), ('v3', 'x2'), ('v2', 'strict')]
vck = lambda v, c: f'{v}_{c}'
CFG = [('base', None, None)] + list(S.GRID)
cid = lambda m, s_, p: 'base' if m == 'base' else S.trial_id(m, s_, p)
CIDS = [cid(*c) for c in CFG]
ACC = {}
RES = dict(task='LONG-S133B', dry=DRY, n_trials=N_TRIALS, prereg_sha256=sha(HERE / 'PREREG.txt'),
           code_sha256={l.split()[1]: l.split()[0] for l in (HERE / 'CODE.sha256').read_text().strip().split('\n')},
           ref_sha256=dict(longtool=sha(AG / 'long_tool/longtool.py'), longlib=sha(AG / 'long_base_v3/longlib.py'), s133lib=sha(AG / 's133_chip_overlay/s133lib.py'),
                           combo_engine=sha(AG / 's132_combo/combo_engine.py')),
           cells=CIDS[1:], engine_sha=T.SRC_SHA)


# ================================================================ A-copy：原檔逐字比對
def segs(path, names):
    src = Path(path).read_text(encoding='utf-8'); tree = ast.parse(src)
    return {n.name: ast.get_source_segment(src, n) for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names}


o1 = segs(AG / 's133_chip_overlay' / 's133lib.py', ('nscore', 'chip_score', 'bad_mask', 'trial_id'))
o2 = segs(AG / 's132_combo' / 'combo_engine.py', ('xs_z',))
me = segs(HERE / 's133blong.py', ('nscore', 'chip_score', 'bad_mask', 'trial_id', 'xs_z'))
ACC['copy'] = {n: (o1.get(n) or o2.get(n)) == me[n] for n in me}
src = (AG / 's133_chip_overlay' / 's133lib.py').read_text(encoding='utf-8')
ns_ = {}; exec(src[src.index('GRID = []'):src.index('assert len(GRID) == 32')], ns_)
ns_src_mkt = eval(src[src.index('MKT_TRADE = ') + len('MKT_TRADE = '):].split('\n')[0])
ACC['copy']['GRID_PLEDGE_PDSELL'] = [g for g in ns_['GRID'] if g[1] in ('PLEDGE', 'PDSELL')] == S.GRID
ACC['copy']['MKT_TRADE'] = (ns_src_mkt == S.MKT_TRADE)
ACC['copy']['ok'] = all(ACC['copy'].values())
log('copy check', ACC['copy']); assert ACC['copy']['ok'], '原檔副本不同'

# ================================================================ 面板、訊號列、籌碼
P, U = T.panel()
RT = T.surge_rt('B2')
IDX = P.IDX
log('panel', P.T, 'x', P.N, str(IDX[P.t0].date()), '->', str(IDX[-1].date()))
KS = {}
for sh in SHIFTS:
    sg = T.s10lib.make_signal_s10(P, U, RT, shift=sh)
    KS[sh] = [int(x['k']) for x in sg['info']]
    del sg
gc.collect()
RAW = S.load_raw_long()
CHIPS, CMETA = S.build_chips_long(P, sorted(set(k for v in KS.values() for k in v)), RAW)
# A-orig：同一批訊號列，直接呼叫原 s133lib.build_chips（只在記憶體把 CE.signal_rows 換成長期訊號列；raw 給全部年檔），PLV／PCH／PD30／PD90／PDPCT90 須逐位相同
import types                                                    # noqa: E402
sys.path.insert(0, str(AG / 's133_chip_overlay'))
import s133lib as OL                                            # noqa: E402
_i110, _ = S._read_all('insider_holding/irb110_*.csv.gz')
_i110 = _i110[_i110['market'] == 'sii'].copy(); _i110['published'] = pd.to_datetime(_i110['published']); _i110['ym'] = pd.PeriodIndex(_i110['data_ym'], freq='M')
_sr = OL.CE.signal_rows
OL.CE.signal_rows = lambda ctx, freq='monthly', shift=0: [(None, k) for k in KS[shift]]
try:
    _oc = OL.build_chips(types.SimpleNamespace(P=P), raw=dict(fh=RAW['fh'], i110=_i110, i130=RAW['i130'], pd=RAW['pd']), shifts=tuple(SHIFTS))
finally:
    OL.CE.signal_rows = _sr
ACC['A_orig_build_chips'] = dict(rows=len(_oc), same_rows=(sorted(_oc) == sorted(CHIPS)),
                                 same={c: all(np.array_equal(_oc[k][c], CHIPS[k][c], equal_nan=True) for k in CHIPS) for c in ('PLV', 'PCH', 'PD30', 'PD90', 'PDPCT90')})
ACC['A_orig_build_chips']['ok'] = ACC['A_orig_build_chips']['same_rows'] and all(ACC['A_orig_build_chips']['same'].values())
log('A-orig build_chips', ACC['A_orig_build_chips']); assert ACC['A_orig_build_chips']['ok'], '與原 build_chips 不同'
del _oc, _i110; gc.collect()
bad_pit = [m for m in CMETA.values() if not ((m['fh_e1'] is None or m['fh_e1'] < m['date']) and (m['pl_pub'] is None or m['pl_pub'] < m['date'])
                                              and (m['pd_last'] is None or m['pd_last'] < m['date']) and m['pch_prev_pub_before'])]
ACC['A2_pit'] = dict(rows=len(CMETA), violations=len(bad_pit), ok=(len(bad_pit) == 0 and len(CMETA) == 900))
log('A2 PIT', ACC['A2_pit']); assert ACC['A2_pit']['ok']
cov = {}
for col in ('PLV', 'PCH', 'PD30', 'PD90', 'PDPCT90'):
    cov[col] = float(np.mean([np.isfinite(CHIPS[k][col][U[k]]).mean() for k in KS[0]]))
RES['chip_coverage_in_universe_shift0'] = cov
RES['raw_files'] = RAW['files']
del RAW; gc.collect()


# ================================================================ 引擎（正式＝longtool simulate_lt；乾跑＝假引擎）
def sim_real(S2, cap, version, cost, H=None):
    T._set_version(version)
    return T.simulate_lt(P, S2, U, cost=COST[cost], capital=cap, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10, ndiv=None,
                         idle='e50', H=H)


NAV_IDX = IDX[P.t0:]


def sim_fake(S2, cap, version, cost, H=None):
    """合成資料：種子只依名單格數、本金、成本、口徑；淨值與交易都和任何真實報酬無關。"""
    sig = S2['sig']
    seed = (int(sig.sum()) * 7919 + int(cap) + int(COST[cost]['cmult'] * 100) + (version == 'v2')) % (2 ** 32)
    rng = np.random.default_rng(seed)
    nav = pd.Series(cap * np.cumprod(1 + rng.normal(0.0004, 0.012, len(NAV_IDX))), index=NAV_IDX)
    kk, jj = np.nonzero(sig)
    n = min(len(kk), 400)
    pick = rng.choice(len(kk), size=n, replace=False) if n else np.array([], int)
    rows = []
    for i in pick:
        k, j = int(kk[i]), int(jj[i])
        e = min(k + 1, P.T - 1); x = min(e + int(rng.integers(5, 80)), P.T - 1)
        rows.append(dict(j=j, code=str(P.COLS[j]), sig_t=k, ent_t=e, exit_t=x, ent_date=IDX[e], exit_date=IDX[x], sig_date=IDX[k],
                         pnl=float(rng.normal(5e3, 4e4)), ret=float(rng.normal(0.03, 0.2)), why='open_end' if x == P.T - 1 else 'E0'))
    lg = pd.DataFrame(rows, columns=['j', 'code', 'sig_t', 'ent_t', 'exit_t', 'ent_date', 'exit_date', 'sig_date', 'pnl', 'ret', 'why'])
    st = dict(n_buy=n, blk_limup=0, blk_lot=0, blk_min=0, shrunk=0, avg_npos=5.0)
    return nav, lg, st


sim = sim_fake if DRY else sim_real


def build(mode, sig, param, shift, rt=None):
    rec = {}
    sel = None if mode == 'base' else S.make_selector(P, CHIPS, mode, sig, param, rec)
    S2, score, sg = T._signal(P, U, RT if rt is None else rt, shift, sel)
    del sg
    return S2, rec


def hooks(mode, rec, version):
    if mode != 'tilt':
        return None
    return T._Hooks(P, None, None, False, S.make_size(rec['WM']), None, version)


# ================================================================ 區間統計
WIN = dict(TR=('2008-01', '2018-12'), VA=('2019-01', '2026-10'), FULL=('2008-01', '2026-10'), A0815=('2008-01', '2015-06'), B1518=('2015-07', '2018-12'),
           VA1=('2019-01', '2023-12'), VA2=('2024-01', '2026-10'), D05=('2010-03', '2018-12'), OTR=('2015-07', '2021-12'), OVA=('2022-01', '2026-10'))
WB = {w: LB._bounds(NAV_IDX, a, b) for w, (a, b) in WIN.items()}           # (基底日, 段首, 段尾)
WI = {w: (NAV_IDX.get_loc(d0), NAV_IDX.get_loc(w1)) for w, (d0, w0, w1) in WB.items()}
BEARK = list(LB.BEARS)


def wstat(v, w, full=False):
    i0, i1 = WI[w]
    s = v[i0:i1 + 1]
    r = s[1:] / s[:-1] - 1
    n = len(r); g = float(np.prod(1 + r))
    o = dict(CAGR=g ** (245 / n) - 1, maxDD=float((s / np.maximum.accumulate(s) - 1).min()))
    sd = float(r.std(ddof=1)); o['sharpe'] = float(r.mean() / sd * math.sqrt(245)) if sd > 0 else float('nan')
    if full:
        yrs = (NAV_IDX[i1] - NAV_IDX[i0]).days / 365.25
        o['CAGR_cal'] = float((s[-1] / s[0]) ** (1 / yrs) - 1)
        rs = pd.Series(r); o['skew'] = float(rs.skew()); o['kurt'] = float(rs.kurt() + 3); o['n'] = int(n)
        o['dsr'] = LB.dsr(o['sharpe'], n, N_TRIALS, o['skew'], o['kurt'], SRV); o['dsr04'] = LB.dsr(o['sharpe'], n, N_TRIALS, o['skew'], o['kurt'], SRV2)
    return o


def ntrades(lg, w):
    if not len(lg):
        return 0
    d0, w0, w1 = WB[w]
    m = (lg['ent_date'] >= w0) & (lg['exit_date'] <= w1) & (lg['why'] != 'open_end')
    return int(m.sum())


def full_underwater(nav, a, b_):
    seg = nav.loc[a:b_]; dd = seg / seg.cummax() - 1; tr_ = dd.idxmin()
    pk_val = nav.loc[:tr_].max(); pk = nav.loc[:tr_].idxmax()
    after = nav.loc[pk:]; rec = after[after >= pk_val]; rec = rec[rec.index > pk]
    end = rec.index[0] if len(rec) else nav.index[-1]
    w = nav.loc[pk:end]; trough = w.idxmin()
    return dict(peak=str(pk.date()), trough=str(trough.date()), recovered=(str(rec.index[0].date()) if len(rec) else None), depth=float(w.min() / pk_val - 1))


FULLW = ('TR', 'VA', 'FULL', 'OTR', 'OVA', 'D05')


def metrics(nav, lg, st, main=False):
    v = nav.to_numpy(float)
    assert len(v) == len(NAV_IDX) and (nav.index == NAV_IDX).all()
    o = dict(W={w: wstat(v, w, full=(main or w in FULLW)) for w in WIN},
             bears={k: float(x['mdd']) for k, x in LB.bears(nav).items()},
             trades={w: ntrades(lg, w) for w in ('TR', 'VA', 'OTR', 'OVA', 'D05', 'FULL')},
             final=float(v[-1]), n_trades_all=int(len(lg)),
             stats={k: (float(st[k]) if k in st else None) for k in ('n_buy', 'blk_limup', 'blk_lot', 'blk_min', 'shrunk', 'avg_npos')})
    if main:
        o['uw'] = {k: full_underwater(nav, a, b_) for k, (a, b_) in LB.BEARS.items()}
        o['yearly'] = LB.yearly(nav)
    return o


# ================================================================ 驗收 A0／A3
r2 = lambda x: np.round(np.asarray(x, float), 2)
S2b, _ = build('base', None, None, 0)
BASE0 = {}
A0 = {}
for ver, cst in (('v3', 'strict'), ('v3', 'x2'), ('v2', 'strict')):
    nav, lg, st = sim(S2b, 1e6, ver, cst)
    BASE0[(ver, cst)] = (nav, lg, st)
    if DRY:
        A0[vck(ver, cst)] = 'dry：假引擎，不比對'
        continue
    bb = LB.load_base(ver, cst)['navC']
    same_idx = bool((bb.index == nav.index).all())
    d = int((r2(bb.values) != r2(nav.values)).sum()) if same_idx else -1
    A0[vck(ver, cst)] = dict(days=int(len(nav)), cent_diff_days=d, final=round(float(nav.iloc[-1]), 2), n_trades=int(len(lg)), ok=(same_idx and d == 0))
if not DRY:
    tr_ = T.run()
    A0['v3_strict']['bitwise_vs_longtool_run'] = bool(np.array_equal(tr_.nav.values, BASE0[('v3', 'strict')][0].values))
    A0['v3_strict']['final_expected'] = 52939143.42
    A0['ok'] = all(x['ok'] for x in A0.values() if isinstance(x, dict)) and A0['v3_strict']['bitwise_vs_longtool_run'] and A0['v3_strict']['final'] == 52939143.42
    del tr_
else:
    A0['ok'] = 'dry'
ACC['A0'] = A0
log('A0', A0); assert DRY or A0['ok'], 'A0 不符'
nb = BASE0[('v3', 'strict')][0]
if not DRY:
    A3 = {}
    for w, (a, b_) in (('TR', WIN['TR']), ('VA', WIN['VA']), ('FULL', WIN['FULL'])):
        lw = LB.window(nb, a, b_); mw = wstat(nb.to_numpy(float), w, full=True)
        A3[w] = max(abs(lw['CAGR'] - mw['CAGR']), abs(lw['maxDD'] - mw['maxDD']), abs(lw['sharpe'] - mw['sharpe']), abs(lw['CAGR_cal'] - mw['CAGR_cal']))
    A3['ok'] = all(v < 1e-12 for v in A3.values())
    ACC['A3'] = A3; log('A3', A3); assert A3['ok']

# ---------------------------------------------------------------- A1 退化情形
A1 = {}
nb_lg = BASE0[('v3', 'strict')][1]
for sig in ('PLEDGE', 'PDSELL'):
    for nm, (mode, param) in (('excl_none', ('excl', ('PLV' if sig == 'PLEDGE' else 'PD30', 'ge', 1e9))), ('rerank_0', ('rerank', 0.0)), ('tilt_0', ('tilt', 0.0)), ('surge', ('surge', None))):
        S2x, rec = build(mode, sig, param, 0)
        H = hooks(mode, rec, 'v3')
        nav, lg, st = sim(S2x, 1e6, 'v3', 'strict', H)
        bit = bool(np.array_equal(nav.values, nb.values))
        o = dict(bitwise=bit, n_trades=int(len(lg)), n_trades_base=int(len(nb_lg)),
                 nflag_total=int(sum(rec.get('nflag', {}).values())), hook_warnings=(H.warnings and pd.Series([w['kind'] for w in H.warnings]).value_counts().to_dict()) if H else None)
        if not DRY:
            o['cent_diff_vs_base_daily'] = int((r2(LB.load_base('v3', 'strict')['navC'].values) != r2(nav.values)).sum())
            o['ok'] = bit and o['cent_diff_vs_base_daily'] == 0 and o['n_trades'] == o['n_trades_base']
        A1[f'{sig}|{nm}'] = o
        del S2x, rec
A1['ok'] = 'dry' if DRY else all(v['ok'] for v in A1.values() if isinstance(v, dict))
ACC['A1'] = A1; log('A1', A1); assert DRY or A1['ok'], 'A1 退化情形不等於基底'
del S2b; gc.collect()

# ================================================================ 主迴圈：17 帳戶 × 4 位移 × (4 口徑 × 5 本金)
R = {c: {vck(*vc): {} for vc in VCS} for c in CIDS}
NAVP = {}; NAVM = {}; LGM = {}; DESC = {}; HW = {c: {vck(*vc): {} for vc in VCS} for c in CIDS}
BASE_TG = {}
t_loop = time.time()
for ci, (mode, sig, param) in enumerate(CFG):
    c = CIDS[ci]
    for sh in SHIFTS:
        S2, rec = build(mode, sig, param, sh)
        if sh == 0:
            tg = {int(x['k']): [P.ci[q] for q in x['targets']] for x in S2['info']}
            if mode == 'base':
                BASE_TG = tg
            d = dict(avg_targets=float(np.mean([x['n_tgt'] for x in S2['info']])),
                     overlap_vs_base=float(np.mean([len(set(tg[k]) & set(BASE_TG[k])) / len(BASE_TG[k]) for k in BASE_TG if BASE_TG[k]])),
                     months_identical=int(sum(sorted(tg[k]) == sorted(BASE_TG[k]) for k in BASE_TG)), n_months=len(BASE_TG))
            if mode == 'excl':
                fl = rec['nflag']
                d['nflag_top20_avg'] = float(np.mean(list(fl.values())))
                d['nflag_top20_avg_TR'] = float(np.mean([v for k, v in fl.items() if IDX[k] <= pd.Timestamp('2018-12-31')]))
                d['nflag_top20_avg_VA'] = float(np.mean([v for k, v in fl.items() if IDX[k] >= pd.Timestamp('2019-01-01')]))
                d['months_with_flag'] = int(sum(v > 0 for v in fl.values()))
                d['_nflag'] = {int(k): int(v) for k, v in fl.items()}
            if mode == 'tilt':
                mm = np.array(list(rec['WM'].values()))
                d['tilt_m'] = dict(min=float(mm.min()), max=float(mm.max()), sd=float(mm.std()))
            DESC[c] = d
        for ver, cst in VCS:
            key = vck(ver, cst)
            for cap in CAPS:
                p = f'{int(cap / 1e4)}萬|+{sh}'
                H = hooks(mode, rec, ver)
                nav, lg, st = sim(S2, cap, ver, cst, H)
                main = (p == MAIN)
                R[c][key][p] = metrics(nav, lg, st, main=main)
                if H is not None and H.warnings:
                    HW[c][key][p] = pd.Series([w['kind'] for w in H.warnings]).value_counts().to_dict()
                if key == 'v3_strict':
                    NAVP[f'{c}|{p}'] = nav.round(2)
                if main:
                    NAVM[f'{c}|{key}'] = nav.round(2)
                    if key == 'v3_strict':
                        LGM[c] = lg[['code', 'ent_date', 'exit_date', 'pnl', 'ret', 'why']].copy()
                del nav, lg, st, H
        del S2, rec; gc.collect()
    rb = R[c]['v3_strict'][MAIN]['W']
    log(f'[{ci + 1}/17] {c}', 'TR', round(rb['TR']['CAGR'] * 100, 2), round(rb['TR']['sharpe'], 3), 'VA', round(rb['VA']['CAGR'] * 100, 2),
        round(rb['VA']['sharpe'], 3), f'{time.time() - t_loop:.0f}s')
    if c == 'base' and not DRY:
        rv = json.loads((AG / 's75_continuous_2008_2026' / 'v3_2026-11-25_limit7' / 'results_v3.json').read_text())['versions']['V_BRIDGE']['paths']
        rel = max(abs(R['base']['v3_strict'][p]['final'] / rv[p]['final_nav'] - 1) for p in PATHS)
        ACC['A0b'] = dict(max_rel=float(rel), ok=bool(rel < 1e-9)); log('A0b', ACC['A0b']); assert ACC['A0b']['ok']

# ---------------------------------------------------------------- 逐位等於基底的格（驗收格，不計試驗數）
ident = [c for c in CIDS[1:] if all(np.array_equal(NAVP[f'{c}|{p}'].values, NAVP[f'base|{p}'].values) for p in PATHS)]
RES['cells_identical_to_base'] = ident
log('cells identical to base (20 paths, v3 strict):', ident)

# ================================================================ 0050
if DRY:
    rng0 = np.random.default_rng(7)
    bench = pd.Series(1e6 * np.cumprod(1 + rng0.normal(0.0003, 0.012, len(NAV_IDX))), index=NAV_IDX)
else:
    bench = T.bench_nav()
assert (bench.index == NAV_IDX).all()
BM = dict(W={w: wstat(bench.to_numpy(float), w, full=True) for w in WIN}, bears={k: float(x['mdd']) for k, x in LB.bears(bench).items()},
          uw={k: full_underwater(bench, a, b_) for k, (a, b_) in LB.BEARS.items()}, yearly=LB.yearly(bench))
RES['bench_0050'] = BM


# ================================================================ 判定工具
def select(key, w):
    b = R['base'][key]
    bsh = b[MAIN]['W'][w]['sharpe']; bmdd = b[MAIN]['W'][w]['maxDD']; bmed4 = float(np.median([b[p]['W'][w]['sharpe'] for p in FOUR]))
    btr = b[MAIN]['trades'][w]
    rows = []
    for c in CIDS[1:]:
        x = R[c][key]
        sh_ = x[MAIN]['W'][w]['sharpe']; md = x[MAIN]['W'][w]['maxDD']; m4 = float(np.median([x[p]['W'][w]['sharpe'] for p in FOUR])); nt = x[MAIN]['trades'][w]
        ok = [sh_ >= bsh + 0.05, md >= bmdd - 0.01, m4 > bmed4, nt >= 0.7 * btr]
        bd = [abs(sh_ - (bsh + 0.05)) < 0.005, abs(md - (bmdd - 0.01)) < 0.00005, abs(m4 - bmed4) < 0.005, False]
        rows.append(dict(cell=c, signal=c.split('|')[1], sharpe=sh_, d_sharpe=sh_ - bsh, CAGR=x[MAIN]['W'][w]['CAGR'], maxDD=md, med4=m4, trades=nt,
                         ok1=bool(ok[0]), ok2=bool(ok[1]), ok3=bool(ok[2]), ok4=bool(ok[3]), qualified=bool(all(ok)), boundary=[i + 1 for i, z in enumerate(bd) if z]))
    q = sorted([r for r in rows if r['qualified']], key=lambda r: -r['sharpe'])
    picked = []
    for r in q:
        if r['signal'] in {p_.split('|')[1] for p_ in picked}:
            continue
        picked.append(r['cell'])
        if len(picked) == 2:
            break
    best = max(rows, key=lambda r: r['sharpe'])['cell']
    return dict(window=w, base=dict(sharpe=bsh, maxDD=bmdd, med4=bmed4, trades=btr, CAGR=b[MAIN]['W'][w]['CAGR']), rows=rows, n_qualified=len(q), picked=picked, best_sharpe_cell=best)


def paired(key, c, w, field='CAGR'):
    a = np.array([R[c][key][p]['W'][w][field] for p in PATHS]); b = np.array([R['base'][key][p]['W'][w][field] for p in PATHS])
    d = (a - b) * 100
    return dict(med=float(np.median(d)), npos=int((d > 1e-9).sum()), min=float(d.min()), max=float(d.max()),
                med_cell=float(np.median(a) * 100), med_base=float(np.median(b) * 100), diff_of_medians=float((np.median(a) - np.median(b)) * 100))


def verdict(key, c, w):
    x = R[c][key][MAIN]['W'][w]; b = R['base'][key][MAIN]['W'][w]
    ok1 = bool(x['CAGR'] > b['CAGR'] or x['sharpe'] > b['sharpe']); ok2 = bool(x['maxDD'] >= b['maxDD']); ok3 = bool(x['dsr'] > 0.95)
    pr = paired(key, c, w)
    passed = ok1 and ok2 and ok3
    lab = '未通過' if not passed else ('通過（路徑穩健）' if (pr['npos'] >= 15 and pr['med'] > 0) else '通過但路徑不穩健')
    return dict(cell=c, window=w, CAGR=x['CAGR'], sharpe=x['sharpe'], maxDD=x['maxDD'], dsr=x['dsr'], dsr04=x['dsr04'],
                base=dict(CAGR=b['CAGR'], sharpe=b['sharpe'], maxDD=b['maxDD'], dsr=b['dsr'], dsr04=b['dsr04']),
                ok1_cagr_or_sharpe=ok1, ok2_mdd=ok2, ok3_dsr=ok3, paired20=pr, verdict=lab)


def judge(key, trw='TR', vaw='VA'):
    sl = select(key, trw)
    vs = [verdict(key, c, vaw) for c in sl['picked']]
    if not sl['picked']:
        overall = '未通過（訓練段即無候選）'
    else:
        overall = '長期通過：值得獨立複製（不改 SURGE、不改預設）' if any(v['verdict'] == '通過（路徑穩健）' for v in vs) else '未通過'
    return dict(select=sl, valid=vs, best_sharpe_cell_valid=verdict(key, sl['best_sharpe_cell'], vaw), overall=overall)


def p3(key, w):
    meds = {c: float(np.median([R[c][key][p]['W'][w]['CAGR'] for p in PATHS])) * 100 for c in CIDS}
    allv = np.array([R[c][key][p]['W'][w]['CAGR'] for c in CIDS for p in PATHS]) * 100
    fam = float(np.median(list(meds.values())))
    rank = 1 + sum(v > meds['base'] for c, v in meds.items() if c != 'base')
    return dict(base_med=meds['base'], family_med=fam, P3=meds['base'] - fam, optimistic=bool(meds['base'] - fam >= 3), base_rank=int(rank),
                fam_min=float(min(meds.values())), fam_max=float(max(meds.values())), all340_med=float(np.median(allv)), all340_p10=float(np.percentile(allv, 10)), meds=meds)


def bear_pair(key, c):
    o = {}
    for sg_ in BEARK:
        d = np.array([R[c][key][p]['bears'][sg_] - R['base'][key][p]['bears'][sg_] for p in PATHS]) * 100
        med = float(np.median(d)); npos = int((d > 1e-9).sum())
        o[sg_] = dict(med=med, npos=npos, label=('較淺' if (npos >= 15 and med >= 1) else ('較深' if (npos <= 5 and med <= -1) else '差不多')))
    return o


def spearman(key):
    a = pd.Series({c: np.median([R[c][key][p]['W']['TR']['CAGR'] for p in PATHS]) for c in CIDS[1:]})
    b = pd.Series({c: np.median([R[c][key][p]['W']['VA']['CAGR'] for p in PATHS]) for c in CIDS[1:]})
    return float(a.rank().corr(b.rank()))


# ================================================================ 判定與描述
JUD = {}
for ver, cst in VCS:
    key = vck(ver, cst)
    J = judge(key)
    J['P3'] = {w: p3(key, w) for w in ('TR', 'VA', 'OTR', 'OVA')}
    tv = (J['P3']['TR']['optimistic'], J['P3']['VA']['optimistic'])
    J['P3_label'] = '原版被挑過（偏樂觀）' if all(tv) else ('沒被挑過' if not any(tv) else '兩段不一致')
    J['paired'] = {c: {w: dict(CAGR=paired(key, c, w), maxDD=paired(key, c, w, 'maxDD')) for w in ('TR', 'VA', 'FULL', 'A0815', 'B1518', 'VA1', 'VA2', 'D05', 'OTR', 'OVA')}
                   for c in CIDS[1:]}
    J['bears_paired'] = {c: bear_pair(key, c) for c in CIDS[1:]}
    J['spearman_TR_VA'] = spearman(key)
    J['orig_split'] = judge(key, 'OTR', 'OVA')
    J['data05_select'] = judge(key, 'D05', 'VA')
    # 原凍結格 C2 重判（PLAN：原題 FROZEN 原樣套用、不重新挑格）：不論是否被選格選中，直接套原第十節三條件＋20 條配對加嚴；另列它在訓練段四條件的結果
    C2 = 'rerank|PLEDGE|1'
    J['C2'] = dict(cell=C2, TR_conditions=[r for r in J['select']['rows'] if r['cell'] == C2][0], VA=verdict(key, C2, 'VA'),
                   OTR_conditions=[r for r in J['orig_split']['select']['rows'] if r['cell'] == C2][0], OVA=verdict(key, C2, 'OVA'),
                   picked_by_selection=(C2 in J['select']['picked']))
    JUD[key] = J
    log(key, 'qualified', J['select']['n_qualified'], 'picked', J['select']['picked'], '->', [(v['cell'], v['verdict']) for v in J['valid']], '|', J['overall'],
        '| orig split picked', J['orig_split']['select']['picked'], [(v['cell'], v['verdict']) for v in J['orig_split']['valid']], '| P3', J['P3_label'],
        '| C2', J['C2']['VA']['verdict'], 'orig', J['C2']['OVA']['verdict'])
RES['judge'] = JUD
RES['verdict'] = dict(main=JUD['v3_strict']['overall'], picked=JUD['v3_strict']['select']['picked'],
                      valid=[(v['cell'], v['verdict']) for v in JUD['v3_strict']['valid']],
                      C2_rejudge=JUD['v3_strict']['C2']['VA']['verdict'], C2_orig_split=JUD['v3_strict']['C2']['OVA']['verdict'])

# ---------------------------------------------------------------- 主路徑集中度、逐年
CONC = {}
bl = LGM['base']; bp = bl.groupby('code')['pnl'].sum(); byr = R['base']['v3_strict'][MAIN]['yearly']
nbm = NAVM['base|v3_strict']
for c in CIDS[1:]:
    cp = LGM[c].groupby('code')['pnl'].sum()
    dd = cp.reindex(bp.index.union(cp.index)).fillna(0) - bp.reindex(bp.index.union(cp.index)).fillna(0)
    tot = float(dd.sum())
    srt = dd.sort_values(ascending=(tot < 0))
    yr = R[c]['v3_strict'][MAIN]['yearly']
    yd = {y: (yr[y] - byr[y]) * 100 for y in yr}
    CONC[c] = dict(pnl_diff_total=tot, final_nav_diff=float(NAVM[f'{c}|v3_strict'].iloc[-1] - nbm.iloc[-1]),
                   top1_share=float(srt.iloc[0] / tot) if tot else None, top3_share=float(srt.iloc[:3].sum() / tot) if tot else None,
                   top5=[(k, round(float(v))) for k, v in srt.iloc[:5].items()], bottom5=[(k, round(float(v))) for k, v in srt.iloc[::-1].iloc[:5].items()],
                   yearly_diff_pp=yd, years_won=int(sum(v > 1e-9 for v in yd.values())), years_lost=int(sum(v < -1e-9 for v in yd.values())),
                   n_trades=int(len(LGM[c])), win_rate=float((LGM[c]['ret'] > 0).mean()) if len(LGM[c]) else None)
RES['concentration_main'] = CONC
RES['desc'] = {c: {k: v for k, v in d.items() if k != '_nflag'} for c, d in DESC.items()}
RES['hook_warnings'] = HW
RES['hook_warnings_main_v3_strict'] = {c: HW[c]['v3_strict'].get(MAIN, {}) for c in CIDS}

# 凍結候選：拿掉 VA 好處最大的一年
DROP = {}
for c in list(dict.fromkeys(JUD['v3_strict']['select']['picked'] + ['rerank|PLEDGE|1'])):
    rc = NAVM[f'{c}|v3_strict'].pct_change(); rb_ = nbm.pct_change()
    i0, i1 = WI['VA']; dates = NAV_IDX[i0 + 1:i1 + 1]
    dif = (rc - rb_).loc[dates]
    yb = int(dif.groupby(dif.index.year).sum().idxmax())
    rc2 = rc.loc[dates].copy(); rc2[rc2.index.year == yb] = rb_.loc[dates][rb_.loc[dates].index.year == yb]
    n = len(dates)
    DROP[c] = dict(best_year=yb, VA_CAGR_diff_pp=float(((1 + rc.loc[dates]).prod() ** (245 / n) - (1 + rb_.loc[dates]).prod() ** (245 / n)) * 100),
                   VA_CAGR_diff_drop_best_pp=float(((1 + rc2).prod() ** (245 / n) - (1 + rb_.loc[dates]).prod() ** (245 / n)) * 100))
RES['drop_best_year'] = DROP

# 凍結候選若是排除用法：安慰劑（隨機剔除同樣檔數）
PLC = {}
for c in [x for x in JUD['v3_strict']['select']['picked'] if x.startswith('excl')]:
    nfl = DESC[c]['_nflag']
    rng = np.random.default_rng(20261206)
    vals = []
    n_pl = 5 if DRY else 500
    for it in range(n_pl):
        def sel(cx, rng=rng, nfl=nfl):
            o_ma = cx.ranked_ma; n = nfl.get(cx.k, 0); b = np.zeros(P.N, bool)
            if n > 0:
                b[rng.choice(o_ma[:20], size=min(n, len(o_ma[:20])), replace=False)] = True
            pool = o_ma[~b[o_ma]][:10]
            return [int(j) for j in pool[P.RET20[cx.k][pool] > 0.10][:10]]
        S2p, _, sgp = T._signal(P, U, RT, 0, sel); del sgp
        nav, lg, st = sim(S2p, 1e6, 'v3', 'strict')
        vals.append(wstat(nav.to_numpy(float), 'VA')['CAGR']); del S2p, nav, lg, st
    cv = R[c]['v3_strict'][MAIN]['W']['VA']['CAGR']
    PLC[c] = dict(n=n_pl, cand_VA_CAGR=cv, pct_rank=float((np.array(vals) < cv).mean()), placebo_med=float(np.median(vals)),
                  placebo_p5=float(np.percentile(vals, 5)), placebo_p95=float(np.percentile(vals, 95)))
    log('placebo', c, PLC[c])
RES['placebo'] = PLC

# ---------------------------------------------------------------- MASK 主路徑
RTM = T.surge_rt('MASK')
MASK = {}
for ci, (mode, sig, param) in enumerate(CFG):
    c = CIDS[ci]
    S2, rec = build(mode, sig, param, 0, rt=RTM)
    H = hooks(mode, rec, 'v3')
    nav, lg, st = sim(S2, 1e6, 'v3', 'strict', H)
    m = metrics(nav, lg, st)
    MASK[c] = dict(TR=m['W']['TR'], VA=m['W']['VA'], FULL=m['W']['FULL'], hook_warnings=(pd.Series([w['kind'] for w in H.warnings]).value_counts().to_dict() if H and H.warnings else {}))
    NAVM[f'{c}|v3_strict_MASK'] = nav.round(2)
    del S2, rec, nav, lg, st, H; gc.collect()
for c in CIDS[1:]:
    for w in ('TR', 'VA', 'FULL'):
        MASK[c][f'd_{w}_CAGR_pp'] = (MASK[c][w]['CAGR'] - MASK['base'][w]['CAGR']) * 100
        MASK[c][f'd_{w}_sharpe'] = MASK[c][w]['sharpe'] - MASK['base'][w]['sharpe']
RES['mask_main'] = MASK
log('MASK done', {c: (round(MASK[c]['d_TR_sharpe'], 3), round(MASK[c]['d_VA_CAGR_pp'], 2)) for c in CIDS[1:]})

# ================================================================ 存檔
RES['acceptance'] = ACC
RES['paths'] = R
RES['meta'] = dict(windows={w: [str(d0.date()), str(w0.date()), str(w1.date())] for w, (d0, w0, w1) in WB.items()}, bears_def=LB.BEARS,
                   runtime_s=round(time.time() - T0, 1), maxrss_mb=rss_mb(), finished=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
(OUT / 'results.json').write_text(json.dumps(RES, ensure_ascii=False, indent=1, default=str))
nm = pd.DataFrame(NAVM); nm['0050'] = bench.round(2)
nm.to_csv(OUT / 'nav_main.csv.gz', index_label='date')
pd.DataFrame(NAVP).to_csv(OUT / 'nav_paths_v3.csv.gz', index_label='date')
log('done', RES['meta']['runtime_s'], 's', RES['meta']['maxrss_mb'], 'MB')
LOG.close()
