#!/usr/bin/env python3
"""LONG-S48 主程式（正式只跑一次）：S48「出場規則家族（排名門檻 N ∈ {15,20,25,30,不用} × 出場均線 M ∈ {20,40,60,120,不用}，24 格）」用 longtool（2008～2026 長期引擎，long_base_v3 口徑）重跑。
規格見 PREREG.txt（sha256 在 PREREG.sha256）；程式 sha256 在 CODE.sha256。results.json 已存在就拒跑。
  python3 -I -B run_long_s48.py          正式跑（輸出寫本資料夾）
  python3 -I -B run_long_s48.py --dry    乾跑（CHECKLIST A2c）：不載入真實面板、不讀任何淨值檔、base_daily、0050 或原題 results.json；
                                         面板、引擎、0050、基底、原題對照全部換成合成亂數；selector 掛勾在合成 ctx 上實際呼叫；輸出寫 long_s48/dry/（保留不刪）。
出場改法：longtool.run(selector=...) 每個訊號列回傳 dict(targets＝原名單, keep＝自建續抱集合)，longtool 在記憶體內設 X[k,:]=True、X[k,keep]=False（不改任何檔）。"""
import sys, json, hashlib, time, gc, resource
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
AG = H.parent
DRY = '--dry' in sys.argv
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
if DRY:
    OUTDIR = H / 'dry'
    OUTDIR.mkdir(parents=True, exist_ok=True)
    if (OUTDIR / 'run_log.txt').exists():                          # 舊乾跑輸出改名保留，不刪
        n = 1
        while list(OUTDIR.glob(f'run{n}_*')):
            n += 1
        for f in list(OUTDIR.iterdir()):
            if f.is_file() and not f.name.startswith('run'):
                f.rename(OUTDIR / f'run{n}_{f.name}')
else:
    OUTDIR = H
    assert not (OUTDIR / 'results.json').exists(), 'results.json 已存在：本題只跑一次，拒絕重跑'
    assert sha(H / 'PREREG.txt') == (H / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與 PREREG.sha256 不符'
    for line in (H / 'CODE.sha256').read_text().splitlines():
        if line.strip():
            h_, f_ = line.split()[:2]
            assert sha(H / f_) == h_, f'{f_} 與 CODE.sha256 不符'
OUT = OUTDIR / 'results.json'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                                # noqa: E402  （import 不讀資料；面板只在 T.panel() 才載入）
from longtool import LB, K                                          # noqa: E402
rmean = K.stlib.rmean

t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
LOGF = open(OUTDIR / 'run_log.txt', 'w', encoding='utf-8')


def log(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True); LOGF.write(s + '\n'); LOGF.flush()


N_TRIALS = 4463 + 23                                                # ledger 最新列 LONG-S47 累計 4,463 ＋ 本題 23 格（照原 S48 扣現行）
NS = (15, 20, 25, 30, None); MS = (20, 40, 60, 120, None)
MAS = (20, 40, 60, 120)
cid = lambda n, m: f"N{n if n else 'none'}_M{m if m else 'none'}"
CELLS = {cid(n, m): (n, m) for n in NS for m in MS if not (n is None and m is None)}
ALLK = list(CELLS)
assert len(ALLK) == 24
CK = cid(20, 60)
BETTER = cid(None, 20); N20M120 = cid(20, 120)
FAMS = dict(main24=ALLK, A16=[cid(n, m) for n in NS[:4] for m in MS[:4]], rank5=[cid(n, 60) for n in NS], ma5=[cid(20, m) for m in MS])
FAMNAME = dict(main24='主：排名門檻 × 出場均線 24 格', A16='次要 A：兩者都用 4 × 4＝16 格', rank5='次要：排名線 5 格（M＝60）', ma5='次要：均線線 5 格（N＝20）')
NEIGH = [cid(15, 60), cid(25, 60), cid(20, 40), cid(20, 120)]
SHIFTS = list(K.SHIFTS); CAPS = list(K.CAPS)
assert SHIFTS == [0, 1, 2, 3] and [int(c) for c in CAPS] == [600000, 800000, 1000000, 1500000, 2000000]
PKEY = lambda cap, s: f'{int(cap / 1e4)}萬|+{s}'
KEYS = [PKEY(cap, s) for s in SHIFTS for cap in CAPS]
MAINP = PKEY(1e6, 0)
SEGS = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'full': ('2008-01', '2026-10'),
        'A_0801_1506': ('2008-01', '2015-06'), 'B_1507_1812': ('2015-07', '2018-12'), 'C_1001_1812': ('2010-01', '2018-12'),
        'V1_1901_2312': ('2019-01', '2023-12'), 'V2_2401_2610': ('2024-01', '2026-10'), 'P_1603_1812': ('2016-03', '2018-12')}
FSEGS = list(SEGS)
SUBSEG = {'train': ('A_0801_1506', 'B_1507_1812'), 'valid': ('V1_1901_2312', 'V2_2401_2610')}
BEAR_KEYS = list(LB.BEARS)

# ================================================================ 引擎介面（正式＝longtool；乾跑＝合成）
if not DRY:
    P, U0 = T.panel()

    def run_engine(selector=None, **kw):
        return T.run(selector=selector, **kw)

    def base_file(version, cost):
        return LB.load_base(version, cost)['navC']

    def bench_0050():
        return T.bench_nav(1e6)

    def paths20_nohook():
        return T.paths20()

    def orig_s48():
        o = json.loads((AG / 's48_exit_rule_family' / 'results.json').read_text())
        return {k: float(o['cells'][k]['path']['median']) for k in ALLK}
else:
    _rng = np.random.default_rng(4848)
    _idx = pd.bdate_range('2007-01-02', '2026-10-22')
    _T, _N = len(_idx), 60
    _t0 = int(np.searchsorted(_idx.values, np.datetime64('2008-01-02')))
    _G = np.exp(np.cumsum(_rng.normal(0.0003, 0.02, (_T, _N)), axis=0)) * 50
    _G[:30, :5] = np.nan
    with np.errstate(invalid='ignore'):
        _F60 = _G > rmean(_G, 60)
        _F20 = _G > rmean(_G, 20)
    P = SimpleNamespace(T=_T, N=_N, t0=_t0, IDX=_idx, COLS=np.array([f'S{i:03d}' for i in range(_N)]), G=_G, F_MA60=_F60, F_MA20=_F20)
    _SIGK = [int(x) for x in np.arange(_t0 + 70, _T - 5, 21)]

    def _seed(*a):
        return int(hashlib.md5(repr(a).encode()).hexdigest()[:8], 16)

    def _fake_nav(capital, seed, drift=0.0007):
        r = np.random.default_rng(seed)
        idx = P.IDX[P.t0:]
        return pd.Series(capital * np.cumprod(1 + r.normal(drift, 0.015, len(idx))), index=idx)

    def _fake_trades(seed, n=40):
        r = np.random.default_rng(seed + 1)
        e = r.integers(P.t0 + 70, P.T - 30, n); j = r.integers(0, P.N, n)
        hd = r.integers(5, 120, n)
        return pd.DataFrame(dict(sig_date=[str(P.IDX[x - 1].date()) for x in e], ent_date=[str(P.IDX[x].date()) for x in e],
                                 exit_date=[str(P.IDX[min(x + h, P.T - 1)].date()) for x, h in zip(e, hd)], code=[str(P.COLS[x]) for x in j],
                                 shares=r.integers(1, 30, n) * 1000, why=['E0'] * (n - 2) + ['open_end'] * 2, pnl=r.normal(0, 5e4, n),
                                 ret=r.normal(0, 0.1, n), hold_days=hd.astype(float), ent_t=e, j=j))

    def _fake_ctx(k):
        r = np.random.default_rng(k)
        s = r.normal(0, 1, P.N); s[r.random(P.N) < 0.1] = np.nan
        fin = np.isfinite(s) & (r.random(P.N) < 0.95)
        ok = fin & P.F_MA60[k]
        o = np.flatnonzero(ok)[np.argsort(-s[ok], kind='stable')]
        return SimpleNamespace(P=P, k=int(k), score=s, eligible=fin, ranked_ma=o, default_targets=[int(x) for x in o[:3]], default_keep=[int(x) for x in o[:20]])

    def run_engine(selector=None, version='v3', cost='strict', rule='B2', shift=0, capital=1e6, **kw):
        tag = 'nohook'
        if selector is not None:                                     # 實際呼叫掛勾（測試 keep 邏輯），名稱只用來區分合成淨值
            outs = [selector(_fake_ctx(k + shift)) for k in _SIGK]
            assert all(isinstance(x, dict) and 'keep' in x for x in outs)
            tag = getattr(selector, 'cell', 'sel')
            if tag == CK:
                tag = 'nohook'                                       # 乾跑中現行格合成淨值＝無掛勾合成淨值（測試驗收程式碼路徑）
        sd = _seed(version, cost, rule, shift, capital, tag)
        nav = _fake_nav(capital, sd)
        tr = _fake_trades(sd)
        r = np.random.default_rng(sd + 2)
        sig = [dict(month=f'{y}-{m:02d}', sig_date=f'{y}-{m:02d}-12', targets='S001 S002') for y in range(2008, 2027) for m in range(1, 13) if f'{y}-{m:02d}' <= '2026-10']
        daily = pd.DataFrame({'navC': nav, 'npos': r.integers(0, 10, len(nav)).astype(float)}, index=nav.index)
        return SimpleNamespace(nav=nav.rename(f'LT_{version}_{cost}'), trades=tr.drop(columns=['j', 'ent_t']), trades_j=tr, daily=daily,
                               stats=dict(n_buy=40, blk_limup=1, blk_lot=2, blk_min=0, sell_defer_limdn=0),
                               hook_warning_counts={}, hook_warnings=[], signals=sig, meta=dict(version=version, cost=cost, rule=rule, shift=shift, capital=capital))

    def base_file(version, cost):
        return run_engine(version=version, cost=cost).nav

    def bench_0050():
        return _fake_nav(1e6, 99, 0.0004)

    def paths20_nohook():
        return dict(paths={PKEY(cap, s): dict(final_nav=float(run_engine(shift=s, capital=cap).nav.iloc[-1])) for s in SHIFTS for cap in CAPS})

    def orig_s48():
        r = np.random.default_rng(7)
        return {k: float(r.normal(0.46, 0.02)) for k in ALLK}

# ---------------------------------------------------------------- 出場均線（M 日）與驗收 A0b
FMA = {}
with np.errstate(invalid='ignore'):
    for M in MAS:
        FMA[M] = P.G > rmean(P.G, M)
A0b = dict(F_MA60_equal=bool(np.array_equal(FMA[60], P.F_MA60)),
           F_MA20_equal=(bool(np.array_equal(FMA[20], P.F_MA20)) if hasattr(P, 'F_MA20') else '無此欄'))

WARN = Counter(); RUNS = [0]; WARN_RUNS = []
CHK = dict(rows=0, mismatch=0, mismatch_rows=0)                      # 現行格 keep 對 default_keep 的逐列比對（A1 補充）


def make_sel(n, m, chk=False):
    """出場格 (n, m) 的 selector：進場名單照原樣，續抱集合 keep 依 PREREG 第三節自建（只用第 k 列）。"""
    def sel(c):
        s = c.score; fin = np.asarray(c.eligible, bool)
        keep = fin.copy()
        if n is not None:
            o = c.ranked_ma
            thr = s[o[n - 1]] if len(o) >= n else -np.inf
            with np.errstate(invalid='ignore'):
                keep &= np.nan_to_num(s, nan=-np.inf) >= thr
        if m is not None:
            keep &= FMA[m][c.k]
        if chk:
            ref = np.zeros(len(s), bool); ref[list(c.default_keep)] = True
            d = int((keep != ref).sum())
            CHK['rows'] += 1; CHK['mismatch'] += d; CHK['mismatch_rows'] += int(d > 0)
        return dict(targets=list(c.default_targets), keep=[int(x) for x in np.flatnonzero(keep)])
    sel.cell = cid(n, m)
    return sel


def run(cell=None, **kw):
    sel = None if cell is None else make_sel(*CELLS[cell], chk=(cell == CK))
    r = run_engine(selector=sel, **kw)
    RUNS[0] += 1
    if r.hook_warning_counts:
        WARN.update(r.hook_warning_counts); WARN_RUNS.append(dict(run=RUNS[0], cell=cell, counts=dict(r.hook_warning_counts)))
    return r


def seg_slice(s, a, b):
    d0, _, w1 = LB._bounds(s.index, a, b)
    return s.loc[d0:w1]


def pstats(r):
    nav = r.nav; o = {}
    for sg, (a, b) in SEGS.items():
        w = LB.window(nav, a, b)
        o[sg] = dict(CAGR=w['CAGR'], CAGR_cal=w['CAGR_cal'], maxDD=w['maxDD'])
    o['bears'] = {k: v['mdd'] for k, v in LB.bears(nav).items()}
    tr = r.trades
    cl = tr[tr['why'] != 'open_end'] if len(tr) else tr
    o.update(final=float(nav.iloc[-1]), n_trades=int(len(tr)), n_closed=int(len(cl)),
             hold_mean=float(cl['hold_days'].mean()) if len(cl) else float('nan'), hold_median=float(cl['hold_days'].median()) if len(cl) else float('nan'),
             avg_npos=float(r.daily['npos'].mean()), n_buy=int(r.stats.get('n_buy', 0)),
             why_counts={str(k): int(v) for k, v in tr['why'].value_counts().items()} if len(tr) else {})
    return o


def eq_cents(a, b):
    return bool(a.index.equals(b.index)) and int((a.round(2).to_numpy() != b.round(2).to_numpy()).sum()) == 0


res = dict(PREREG_sha256=(sha(H / 'PREREG.txt') if not DRY else 'dry'), n_trials=N_TRIALS, dry=DRY,
           code_sha256={'run_long_s48.py': sha(H / 'run_long_s48.py')},
           ref_sha256={'longtool.py': sha(AG / 'long_tool' / 'longtool.py'), 'longlib.py': sha(AG / 'long_base_v3' / 'longlib.py')},
           cells_def={k: dict(rank_N=v[0], ma_M=v[1]) for k, v in CELLS.items()}, current=CK, path_keys=KEYS, main_path=MAINP, segs=SEGS,
           annualization='CAGR＝245 日口徑（Π(1+r)^(245/天數)−1）；CAGR_cal＝日曆天口徑；段基底日＝段首月前最後一個交易日（longlib.window）')
log('start', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'DRY' if DRY else 'FORMAL', f'{time.time()-t_all:.0f}s', rss(), 'MB')

# ================================================================ 驗收 A0、A0b、A1（跑任何非現行格之前）
acc = dict(A0b=A0b)
B0 = {}
VERS = (('v3', 'strict', 'B2'), ('v3', 'x2', 'B2'), ('v2', 'strict', 'B2'), ('v3', 'strict', 'MASK'))
for ver, cost, rule in VERS:
    r = run(version=ver, cost=cost, rule=rule)
    B0[(ver, cost, rule)] = r
    if rule == 'B2':
        bf = base_file(ver, cost)
        acc[f'A0_{ver}_{cost}'] = dict(n_days=int(len(r.nav)), same_index=bool(bf.index.equals(r.nav.index)), equal_cents=eq_cents(r.nav, bf),
                                      max_abs_diff=float((bf - r.nav).abs().max()), final=float(r.nav.iloc[-1]), n_trades=int(len(r.trades)))
cols = [c for c in ('sig_date', 'ent_date', 'exit_date', 'code', 'shares', 'why', 'pnl') if c in B0[('v3', 'strict', 'B2')].trades.columns]
for ver, cost, rule in VERS:
    r = run(cell=CK, version=ver, cost=cost, rule=rule); b = B0[(ver, cost, rule)]
    o = dict(bitwise_vs_nohook=bool(np.array_equal(r.nav.to_numpy(), b.nav.to_numpy())),
             trades_equal=bool(len(r.trades) == len(b.trades) and r.trades[cols].reset_index(drop=True).equals(b.trades[cols].reset_index(drop=True))),
             signals_equal=bool([x['targets'] for x in r.signals] == [x['targets'] for x in b.signals]))
    if rule == 'B2':
        bf = base_file(ver, cost)
        o.update(equal_cents_vs_base_file=eq_cents(r.nav, bf), max_abs_diff_vs_base_file=float((bf - r.nav).abs().max()))
    acc[f'A1_{ver}_{cost}_{rule}'] = o
    del r
acc['A1_keep_check_before_loop'] = dict(CHK)
ok01 = bool(A0b['F_MA60_equal'] and A0b['F_MA20_equal'] in (True, '無此欄')
            and all(acc[f'A0_{v}_{c}']['equal_cents'] and acc[f'A0_{v}_{c}']['same_index'] for v, c, ru in VERS if ru == 'B2')
            and all(all(x for x in acc[f'A1_{v}_{c}_{ru}'].values() if isinstance(x, bool)) for v, c, ru in VERS)
            and CHK['mismatch'] == 0 and CHK['rows'] > 0)
acc['ok_A0_A1'] = ok01
log('acceptance A0／A0b／A1 ok =', ok01, f'{time.time()-t_all:.0f}s', rss(), 'MB')
log(json.dumps(acc, ensure_ascii=False, default=str))
if not ok01:
    res['acceptance'] = acc
    (OUTDIR / 'acceptance_failed.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    raise SystemExit('驗收 A0～A1 失敗：停止、不跑非現行格、不報結果')
BASE_NAV = B0[('v3', 'strict', 'B2')].nav.copy()
IDX_NAV = BASE_NAV.index
E50 = bench_0050().reindex(IDX_NAV)
base_x2_nav = B0[('v3', 'x2', 'B2')].nav.copy()
del B0; gc.collect()

# ================================================================ 24 格主迴圈（現行格先跑）
ORDER = [CK] + [k for k in ALLK if k != CK]
PATHS, PATHS_X2, NAVS, MAIN, SENS_MAIN, X2MAIN = {}, {}, {}, {}, {}, {}
for k in ORDER:
    PATHS[k] = {}; PATHS_X2[k] = {}; NAVS[k] = {}
    for s in SHIFTS:
        for cap in CAPS:
            pk = PKEY(cap, s)
            r = run(cell=k, shift=s, capital=cap)
            assert r.nav.index.equals(IDX_NAV)
            PATHS[k][pk] = pstats(r); NAVS[k][pk] = r.nav.to_numpy().copy()
            if pk == MAINP:
                rep = T.report(r.nav, N_TRIALS, bench=BASE_NAV)
                MAIN[k] = dict(train_valid={s_: {x: rep['train_valid'][s_][x] for x in ('CAGR', 'CAGR_cal', 'maxDD', 'sharpe', 'calmar', 'dsr', 'dd_peak', 'dd_trough', 'dd_recovered')}
                                            for s_ in rep['train_valid']},
                               seg={s_: {x: rep['seg'][s_][x] for x in ('CAGR', 'CAGR_cal', 'maxDD', 'sharpe', 'calmar', 'dsr')} for s_ in rep['seg']},
                               bears={b: rep['bears'][b]['mdd'] for b in BEAR_KEYS}, yearly={int(y): float(v) for y, v in LB.yearly(r.nav).items()},
                               vs_current=rep['vs_bench'], engine={x: r.stats[x] for x in ('n_buy', 'blk_limup', 'blk_lot', 'blk_min', 'sell_defer_limdn') if x in r.stats})
                if k == CK:
                    MAIN[k]['seg_start_nav'] = {sg: float(seg_slice(r.nav, *SEGS[sg]).iloc[0]) for sg in ('train', 'valid', 'V1_1901_2312', 'V2_2401_2610')}
                del rep
            del r
            r = run(cell=k, shift=s, capital=cap, cost='x2')
            PATHS_X2[k][pk] = pstats(r)
            if pk == MAINP:
                X2MAIN[k] = r.nav.to_numpy().copy()
            del r
    SENS_MAIN[k] = {}
    for ver, rule in (('v2', 'B2'), ('v3', 'MASK')):
        r = run(cell=k, version=ver, rule=rule)
        SENS_MAIN[k][f'{ver}|strict|{rule}'] = pstats(r)
        del r
    gc.collect()
    log(k, 'done', f'{time.time()-t_all:.0f}s', rss(), 'MB', 'keep_check', json.dumps(CHK))

# ================================================================ 驗收 A2、A3
p_base = paths20_nohook()
acc['A2_paths20_current_vs_nohook'] = dict(n=len(p_base['paths']), all_final_equal=bool(all(p_base['paths'][p]['final_nav'] == PATHS[CK][p]['final'] for p in KEYS)))
acc['A2b_current_x2_main_eq_base_x2'] = bool(np.array_equal(X2MAIN[CK], base_x2_nav.to_numpy()))
acc['A2c_current_main_eq_base'] = bool(np.array_equal(NAVS[CK][MAINP], BASE_NAV.to_numpy()))
r = run()
acc['A3_restore_bitwise'] = bool(np.array_equal(r.nav.to_numpy(), BASE_NAV.to_numpy()))
del r
acc['keep_check_all'] = dict(CHK)
acc['ok'] = bool(acc['ok_A0_A1'] and acc['A2_paths20_current_vs_nohook']['all_final_equal'] and acc['A2b_current_x2_main_eq_base_x2']
                 and acc['A2c_current_main_eq_base'] and acc['A3_restore_bitwise'] and CHK['mismatch'] == 0)
log('acceptance A2／A3 ok =', acc['ok'], json.dumps({x: acc[x] for x in ('A2_paths20_current_vs_nohook', 'A2b_current_x2_main_eq_base_x2', 'A2c_current_main_eq_base',
                                                                        'A3_restore_bitwise', 'keep_check_all')}, ensure_ascii=False))
if not acc['ok']:
    res['acceptance'] = acc
    (OUTDIR / 'acceptance_failed.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    raise SystemExit('驗收 A2／A3 失敗：不寫 results.json')
# 非現行格是否有逐位等於基底者（試驗數用）
eq_base_cells = [k for k in ALLK if k != CK and np.array_equal(NAVS[k][MAINP], BASE_NAV.to_numpy())]


# ================================================================ 彙總（PREREG 第六節）
def med_of(D, k, seg, f='CAGR'):
    return float(np.median([D[k][p][seg][f] for p in KEYS]))


VTXT = {True: '現行出場偏樂觀（被挑過）', False: '沒被挑過（不必因出場打折）'}
best = lambda r: '是' if r == 1 else ('前段' if r <= 6 else '不是')


def family(D, members, seg, f='CAGR', name=''):
    meds = {k: med_of(D, k, seg, f) for k in members}
    dds = {k: med_of(D, k, seg, 'maxDD') for k in members}
    fm = float(np.median(list(meds.values())))
    rank = int(1 + sum(v > meds[CK] for v in meds.values()))
    rank_dd = int(1 + sum(v > dds[CK] for v in dds.values()))
    allp = np.array([D[k][p][seg][f] for k in members for p in KEYS])
    p3 = (meds[CK] - fm) * 100
    o = dict(name=name, seg=seg, field=f, n=len(members), current_median=meds[CK], current_maxdd_median=dds[CK], current_rank=rank, current_rank_dd=rank_dd,
             family_median=fm, family_min=float(min(meds.values())), family_max=float(max(meds.values())), best=max(meds, key=meds.get), worst=min(meds, key=meds.get),
             all_paths_median=float(np.median(allp)), all_paths_p10=float(np.percentile(allp, 10)), n_all_paths=int(len(allp)),
             P3_pp=float(p3), boundary=bool(2.995 <= p3 < 3.005), optimistic=bool(p3 >= 3), verdict=VTXT[bool(p3 >= 3)], is_best=best(rank),
             medians=meds, maxdd_medians=dds)
    return o


def neighbours(D, seg):
    d = {k: (med_of(D, CK, seg) - med_of(D, k, seg)) * 100 for k in NEIGH}
    return dict(current_minus_neighbour_pp=d, isolated_peak=bool(all(v >= 2 for v in d.values())))


def seg_pair(D, k, seg):
    d = np.array([D[k][p][seg]['CAGR'] - D[CK][p][seg]['CAGR'] for p in KEYS]) * 100
    dd = np.array([D[k][p][seg]['maxDD'] - D[CK][p][seg]['maxDD'] for p in KEYS]) * 100
    npos, med = int((d > 1e-9).sum()), float(np.median(d))
    return dict(n_pos=npos, median_pp=med, maxdd_median_pp=float(np.median(dd)), n_dd_shallower=int((dd > 1e-9).sum()),
                label='好' if (npos >= 15 and med >= 2) else ('差' if (npos <= 5 and med <= -2) else '差不多'))


def single_seg(o, seg):
    x = o[seg]['label']; s1, s2 = SUBSEG[seg]
    if x == '好':
        return '比現行好且兩段都正' if (o[s1]['median_pp'] > 0 and o[s2]['median_pp'] > 0) else '比現行好'
    return {'差': '比現行差', '差不多': '差不多'}[x]


def vs_current(D):
    VS = {}
    for k in ALLK:
        if k == CK:
            continue
        o = {seg: seg_pair(D, k, seg) for seg in FSEGS}
        lt, lv = o['train']['label'], o['valid']['label']
        if lt == '好' and lv == '好':
            lab = '比現行好且兩段都正（長期）' if (o['V1_1901_2312']['median_pp'] > 0 and o['V2_2401_2610']['median_pp'] > 0) else '比現行好（兩段）'
        elif lt == '差' and lv == '差':
            lab = '比現行差（兩段）'
        else:
            lab = f'差不多／不一致（訓練{lt}、驗證{lv}）'
        o.update(label=lab, single_train=single_seg(o, 'train'), single_valid=single_seg(o, 'valid'))
        VS[k] = o
    return VS


def families_for(D, segs):
    out = {}
    for seg in segs:
        out[seg] = {fk: family(D, mem, seg, name=FAMNAME[fk]) for fk, mem in FAMS.items()}
        out[seg]['neighbours'] = neighbours(D, seg)
    return out


FAM = families_for(PATHS, FSEGS)
FAM['valid_cal'] = {fk: family(PATHS, mem, 'valid', 'CAGR_cal', name=FAMNAME[fk]) for fk, mem in FAMS.items()}
FAM['full_cal'] = {fk: family(PATHS, mem, 'full', 'CAGR_cal', name=FAMNAME[fk]) for fk, mem in FAMS.items()}


def combine(F, fk='main24'):
    ot, ov = F['train'][fk]['optimistic'], F['valid'][fk]['optimistic']
    if ot == ov:
        return f'{VTXT[ot]}（訓練段與驗證段一致）'
    return f'兩段不一致（訓練：{VTXT[ot]}；驗證：{VTXT[ov]}）'


verdict = combine(FAM)
verdict_sub = {fk: combine(FAM, fk) for fk in ('A16', 'rank5', 'ma5')}
use_family = bool(FAM['train']['main24']['optimistic'] or FAM['valid']['main24']['optimistic'])
expect = dict(rule='任一段偏樂觀 → 驗證段與全期用家族 480 條中位數（附 P10）；否則現行 20 條中位數', use_family=use_family)
for seg in ('valid', 'full'):
    f = FAM[seg]['main24']
    expect[seg] = dict(value=f['all_paths_median'] if use_family else f['current_median'], family480_median=f['all_paths_median'], family480_p10=f['all_paths_p10'],
                       current_median=f['current_median'], current_maxdd_median=f['current_maxdd_median'])
VS = vs_current(PATHS)
label_counts = dict(Counter(VS[k]['label'] if not VS[k]['label'].startswith('差不多') else '差不多／不一致' for k in VS))
label_counts_single = {sg: dict(Counter(VS[k][f'single_{sg}'] for k in VS)) for sg in ('train', 'valid')}

CELLSUM = {}
for k in ALLK:
    n, m = CELLS[k]
    CELLSUM[k] = dict(rank_N=n, ma_M=m,
                      path_median={seg: med_of(PATHS, k, seg) for seg in FSEGS},
                      path_median_cal={seg: med_of(PATHS, k, seg, 'CAGR_cal') for seg in ('valid', 'full')},
                      path_p10={seg: float(np.percentile([PATHS[k][p][seg]['CAGR'] for p in KEYS], 10)) for seg in FSEGS},
                      path_min={seg: float(min(PATHS[k][p][seg]['CAGR'] for p in KEYS)) for seg in FSEGS},
                      path_max={seg: float(max(PATHS[k][p][seg]['CAGR'] for p in KEYS)) for seg in FSEGS},
                      maxdd_median={seg: med_of(PATHS, k, seg, 'maxDD') for seg in FSEGS},
                      maxdd_worst={seg: float(min(PATHS[k][p][seg]['maxDD'] for p in KEYS)) for seg in FSEGS},
                      bears_median={b: float(np.median([PATHS[k][p]['bears'][b] for p in KEYS])) for b in BEAR_KEYS},
                      main_path={seg: PATHS[k][MAINP][seg] for seg in FSEGS}, main_path_bears=PATHS[k][MAINP]['bears'],
                      main_path_trades=dict(n_closed=PATHS[k][MAINP]['n_closed'], hold_mean=PATHS[k][MAINP]['hold_mean'], avg_npos=PATHS[k][MAINP]['avg_npos'],
                                            n_buy=PATHS[k][MAINP]['n_buy'], why_counts=PATHS[k][MAINP]['why_counts']),
                      avg_npos_median=float(np.median([PATHS[k][p]['avg_npos'] for p in KEYS])),
                      n_closed_median=float(np.median([PATHS[k][p]['n_closed'] for p in KEYS])),
                      hold_mean_median=float(np.median([PATHS[k][p]['hold_mean'] for p in KEYS])),
                      main=MAIN[k], vs_current=VS.get(k),
                      costx2_path_median={seg: med_of(PATHS_X2, k, seg) for seg in ('train', 'valid', 'full')},
                      costx2_main_path={seg: PATHS_X2[k][MAINP][seg] for seg in ('train', 'valid', 'full')}, sens_main=SENS_MAIN[k])

# 七段空頭
rep_cur = T.report(BASE_NAV, N_TRIALS, bench=E50)
bears_tab = dict(current_main={b: PATHS[CK][MAINP]['bears'][b] for b in BEAR_KEYS}, e0050={b: rep_cur['bench']['bears'][b]['mdd'] for b in BEAR_KEYS},
                 current_20_median=CELLSUM[CK]['bears_median'],
                 family_median_of_cell_medians={b: float(np.median([CELLSUM[k]['bears_median'][b] for k in ALLK])) for b in BEAR_KEYS},
                 family_main_path_median={b: float(np.median([PATHS[k][MAINP]['bears'][b] for k in ALLK])) for b in BEAR_KEYS},
                 current_rank_shallow={b: int(1 + sum(CELLSUM[k]['bears_median'][b] > CELLSUM[CK]['bears_median'][b] for k in ALLK)) for b in BEAR_KEYS},
                 by_cell_20_median={k: CELLSUM[k]['bears_median'] for k in ALLK},
                 col_M_mean={str(m): {b: float(np.mean([CELLSUM[cid(n, m)]['bears_median'][b] for n in NS if not (n is None and m is None)])) for b in BEAR_KEYS} for m in MS})
e50_stats = {seg: {x: LB.window(E50, a, b)[x] for x in ('CAGR', 'CAGR_cal', 'maxDD')} for seg, (a, b) in SEGS.items()}
main_report_current = dict(seg=rep_cur['seg'], train_valid=rep_cur['train_valid'], bears=rep_cur['bears'], yearly=rep_cur['yearly'], vs_0050=rep_cur['vs_bench'])
del rep_cur

# 原「比現行好」格與 N20_M120 專表
special = {}
for k in (BETTER, N20M120):
    special[k] = dict(vs_current=VS[k], path_median=CELLSUM[k]['path_median'], path_p10=CELLSUM[k]['path_p10'], maxdd_median=CELLSUM[k]['maxdd_median'],
                      main_path=CELLSUM[k]['main_path'], bears_median=CELLSUM[k]['bears_median'], main_path_bears=CELLSUM[k]['main_path_bears'],
                      hold_mean_median=CELLSUM[k]['hold_mean_median'], n_closed_median=CELLSUM[k]['n_closed_median'],
                      costx2_path_median=CELLSUM[k]['costx2_path_median'], sens_main=SENS_MAIN[k], yearly_main=MAIN[k]['yearly'], dsr_main=MAIN[k]['train_valid'])

# 成本 ×2（20 條）
FAMX2 = families_for(PATHS_X2, ('train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812', 'C_1001_1812', 'V1_1901_2312', 'V2_2401_2610'))
VSX2 = vs_current(PATHS_X2)
SENS = dict(costx2_20paths=dict(families=FAMX2, verdict=combine(FAMX2), verdict_sub={fk: combine(FAMX2, fk) for fk in ('A16', 'rank5', 'ma5')},
                                vs_current_labels={k: v['label'] for k, v in VSX2.items()},
                                vs_current_single={k: dict(train=v['single_train'], valid=v['single_valid']) for k, v in VSX2.items()},
                                better_cell=VSX2[BETTER]))
SENS['data05_C_1001_1812'] = {fk: dict(verdict=FAM['C_1001_1812'][fk]['verdict'], P3_pp=FAM['C_1001_1812'][fk]['P3_pp'], rank=FAM['C_1001_1812'][fk]['current_rank'])
                              for fk in FAMS}


def main_path_family(get):
    o = {}
    for seg in ('train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812', 'C_1001_1812'):
        o[seg] = {}
        for fk, mem in FAMS.items():
            v = {k: get(k)[seg]['CAGR'] for k in mem}
            fm = float(np.median(list(v.values())))
            p3 = (v[CK] - fm) * 100
            o[seg][fk] = dict(current=v[CK], family_median=fm, p3_pp=p3, rank=int(1 + sum(x > v[CK] for x in v.values())), optimistic=bool(p3 >= 3))
    return o


for key in ('v2|strict|B2', 'v3|strict|MASK'):
    SENS[key + '（主路徑口徑）'] = main_path_family(lambda k: SENS_MAIN[k][key])
SENS['v3|strict|B2（主路徑口徑，對照用）'] = main_path_family(lambda k: PATHS[k][MAINP])
SENS['current_v2_eq_base_file_cents'] = acc['A0_v2_strict']['equal_cents']

# 邊際平均（20 條中位數）
marg = {}
for seg in ('train', 'valid', 'full'):
    marg[seg] = dict(by_N={str(n): float(np.mean([CELLSUM[cid(n, m)]['path_median'][seg] for m in MS if not (n is None and m is None)])) for n in NS},
                     by_M={str(m): float(np.mean([CELLSUM[cid(n, m)]['path_median'][seg] for n in NS if not (n is None and m is None)])) for m in MS},
                     hold_by_M={str(m): float(np.mean([CELLSUM[cid(n, m)]['hold_mean_median'] for n in NS if not (n is None and m is None)])) for m in MS},
                     hold_by_N={str(n): float(np.mean([CELLSUM[cid(n, m)]['hold_mean_median'] for m in MS if not (n is None and m is None)])) for n in NS})

# 原 S48 對照
om = orig_s48()
lv = {k: CELLSUM[k]['path_median_cal']['valid'] for k in ALLK}
lt = {k: CELLSUM[k]['path_median']['train'] for k in ALLK}
sp = lambda a, b: float(pd.Series(a).rank().corr(pd.Series(b).rank()))
rk = lambda d: pd.Series(d).rank(ascending=False, method='min')
orig_cmp = dict(spearman_orig_vs_long_valid_cal=sp(om, lv), spearman_orig_vs_long_train=sp(om, lt),
                cells={k: dict(orig_2019_median=om[k], orig_rank=int(rk(om)[k]), long_valid_cal_median=lv[k], long_valid_cal_rank=int(rk(lv)[k]),
                               long_train_median=lt[k], long_train_rank=int(rk(lt)[k])) for k in ALLK})

res.update(acceptance=acc, eq_base_noncurrent_cells=eq_base_cells, families=FAM, verdict=verdict, verdict_sub=verdict_sub, expectation=expect,
           label_counts=label_counts, label_counts_single=label_counts_single, cells=CELLSUM, special=special,
           main_report_current=main_report_current, bears_table=bears_tab, e0050=e50_stats, sensitivity=SENS, marginal=marg, orig_s48=orig_cmp,
           paths=PATHS, paths_x2=PATHS_X2, hook_warning_counts_total=dict(WARN), hook_warning_runs=WARN_RUNS, n_runs=RUNS[0])

# ================================================================ 寫檔
nmc = {'base_v3_nohook': BASE_NAV.to_numpy(), 'base_x2_nohook': base_x2_nav.to_numpy(), 'e0050': E50.to_numpy(),
       f'{CK}_v3_main': NAVS[CK][MAINP], f'{CK}_x2_main': X2MAIN[CK], f'{BETTER}_v3_main': NAVS[BETTER][MAINP], f'{N20M120}_v3_main': NAVS[N20M120][MAINP]}
nm = pd.DataFrame(nmc, index=IDX_NAV)
nm.index.name = 'date'
nm.to_csv(OUTDIR / 'nav_main.csv.gz', float_format='%.6f')
fam_cols = {f'{k}|{p}': NAVS[k][p] for k in ALLK for p in KEYS}
fam_cols.update({f'{k}|x2|{MAINP}': X2MAIN[k] for k in ALLK})
nf = pd.DataFrame(fam_cols, index=IDX_NAV)
nf.index.name = 'date'
nf.to_csv(OUTDIR / 'navs_family.csv.gz', float_format='%.2f')
res['meta'] = dict(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss(), n_runs=RUNS[0], nav_main_cols=list(nm.columns), navs_family_cols_n=int(nf.shape[1]),
                   finished=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=lambda x: x.item() if hasattr(x, 'item') else str(x)))
if DRY:
    log('（乾跑：以下判定字串來自合成亂數，無意義）')
log('verdict:', verdict, '| sub:', json.dumps(verdict_sub, ensure_ascii=False), '| labels:', json.dumps(label_counts, ensure_ascii=False))
log('done', json.dumps(res['meta'], ensure_ascii=False))
LOGF.close()
