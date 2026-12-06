#!/usr/bin/env python3
"""LONG-S45 主程式（只跑一次）：S45「股池門檻家族（60 日均成交值 × 股價 15 格）」用 longtool（2008～2026 長期引擎，long_base_v3 口徑）重跑。
規格見 PREREG.txt（sha256 在 PREREG.sha256）；程式 sha256 在 CODE.sha256。results.json 已存在就拒跑。
  python3 -I -B run_long_s45.py          正式跑（輸出寫本資料夾）
  python3 -I -B run_long_s45.py --dry    乾跑（CHECKLIST A2c）：不載入真實面板、不讀任何淨值檔或原題 results.json；
                                         面板、引擎、0050、基底全部換成合成亂數，只測試彙總與寫檔；輸出寫 scratchpad/long_s45_dry/。
股池換法：每格開跑前把 longtool._STATE['U'] 換成該格股池（只在本程序記憶體內），跑完換回原陣列；不改 longtool.py。"""
import sys, json, hashlib, time, gc, resource
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
AG = H.parent
DRY = '--dry' in sys.argv
OUTDIR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s45_dry') if DRY else H
OUTDIR.mkdir(parents=True, exist_ok=True)
OUT = OUTDIR / 'results.json'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
if not DRY:
    assert not OUT.exists(), 'results.json 已存在：本題只跑一次，拒絕重跑'
    assert sha(H / 'PREREG.txt') == (H / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與 PREREG.sha256 不符'
    for line in (H / 'CODE.sha256').read_text().splitlines():
        if line.strip():
            h, f = line.split()[:2]
            assert sha(H / f) == h, f'{f} 與 CODE.sha256 不符'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                            # noqa: E402  （import 不讀資料；面板只在 T.panel() 才載入）
from longtool import LB, K, COSTS                               # noqa: E402

t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
LOGF = open(OUTDIR / 'run_log.txt', 'w', encoding='utf-8')


def log(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True); LOGF.write(s + '\n'); LOGF.flush()


N_TRIALS = 4420 + 14                                            # trial_ledger 最新列 LONG-S133 累計 4,420 ＋ 本題 14 格（A1000_P10＝基底，驗收格不計）
ADVS = (3e6, 5e6, 1e7, 2e7, 3e7); PXS = (5.0, 10.0, 20.0)
cid = lambda a, p: f'A{int(a / 1e4)}_P{int(p)}'
CELLS = [(a, p) for a in ADVS for p in PXS]
ALLK = [cid(a, p) for a, p in CELLS]
CK = 'A1000_P10'
SHIFTS = list(K.SHIFTS); CAPS = list(K.CAPS)
assert SHIFTS == [0, 1, 2, 3] and [int(c) for c in CAPS] == [600000, 800000, 1000000, 1500000, 2000000]
PKEY = lambda cap, s: f'{int(cap / 1e4)}萬|+{s}'
KEYS = [PKEY(cap, s) for s in SHIFTS for cap in CAPS]
MAINP = PKEY(1e6, 0)
SEGS = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'full': ('2008-01', '2026-10'),
        'A_0801_1506': ('2008-01', '2015-06'), 'B_1507_1812': ('2015-07', '2018-12'), 'C_1001_1812': ('2010-01', '2018-12'),
        'V1_1901_2312': ('2019-01', '2023-12'), 'V2_2401_2610': ('2024-01', '2026-10')}
FSEGS = ('train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812', 'C_1001_1812', 'V1_1901_2312', 'V2_2401_2610')
BEAR_KEYS = list(LB.BEARS)

# ================================================================ 引擎介面（正式＝longtool；乾跑＝合成）
if not DRY:
    from s75lib import s4lib                                    # noqa: E402
    P, U0 = T.panel()
    INNOV, _ = s4lib.innov_panel(P)

    def set_U(u):
        T._STATE['U'] = u

    def get_U():
        return T._STATE['U']

    def run_engine(**kw):
        return T.run(**kw)

    def cap_engine(capital, cap_pct):
        """位移 0、v3 嚴、B2、W10_70，只改本金與 5% 上限（longtool.run 固定 cap_pct＝0.05，所以直接呼叫同一個 simulate_lt）。"""
        P_, U_ = T.panel(); T._set_version('v3')
        S2, _, _ = T._signal(P_, U_, T.surge_rt('B2'), 0, None)
        nav, lg, st = T.simulate_lt(P_, S2, U_, cost=COSTS['strict'], capital=capital, cap_pct=cap_pct, sat_w=0.7, sizing='W10', lock=False,
                                    band=0.10, slots=10, ndiv=None, idle='e50', H=None)
        return nav, lg, st

    def base_file(version, cost):
        return LB.load_base(version, cost)['navC']

    def bench_0050():
        return T.bench_nav(1e6)

    def paths20_nohook():
        return T.paths20()

    def orig_s45():
        o = json.loads((AG / 's45_universe_threshold_family' / 'results.json').read_text())
        return {k: float(o['cells'][k]['path_summary']['since2019_median']) for k in ALLK}
else:
    _rng = np.random.default_rng(12345)
    _idx = pd.bdate_range('2007-01-02', '2026-10-22')
    _T, _N = len(_idx), 40
    _t0 = int(np.searchsorted(_idx.values, np.datetime64('2008-01-02')))
    _C = np.exp(_rng.normal(3.0, 0.8, (_T, _N)))
    _AMT = np.exp(_rng.normal(16.5, 1.2, (_T, _N)))
    P = SimpleNamespace(T=_T, N=_N, t0=_t0, IDX=_idx, COLS=np.array([f'S{i:03d}' for i in range(_N)]), C=_C, O=_C * 1.001, AMT=_AMT,
                        V60=pd.DataFrame(_AMT).rolling(60, min_periods=60).mean().to_numpy(), has=_rng.random((_T, _N)) > 0.02,
                        not91=np.ones(_N, bool), MK=np.ones((_T, _N), np.int8))
    INNOV = np.zeros((_T, _N), bool)
    _UST = {}

    def set_U(u):
        _UST['U'] = u

    def get_U():
        return _UST['U']

    def _seed(*a):
        return int(hashlib.md5(repr(a).encode() + get_U().tobytes()).hexdigest()[:8], 16)

    def _fake_nav(capital, seed):
        r = np.random.default_rng(seed)
        idx = P.IDX[P.t0:]
        return pd.Series(capital * np.cumprod(1 + r.normal(0.0007, 0.015, len(idx))), index=idx)

    def _fake_trades(seed, n=40):
        r = np.random.default_rng(seed + 1)
        e = r.integers(P.t0 + 70, P.T - 30, n); j = r.integers(0, P.N, n)
        return pd.DataFrame(dict(ent_t=e, j=j, shares=r.integers(1, 30, n) * 1000, why=['E0'] * (n - 2) + ['open_end'] * 2, pnl=r.normal(0, 5e4, n),
                                 ret=r.normal(0, 0.1, n), code=[str(P.COLS[x]) for x in j], ent_date=[str(P.IDX[x].date()) for x in e]))

    def run_engine(version='v3', cost='strict', rule='B2', shift=0, capital=1e6, **kw):
        sd = _seed(version, cost, rule, shift, capital)
        nav = _fake_nav(capital, sd)
        tr = _fake_trades(sd)
        sig = [dict(month=f'{y}-{m:02d}', sig_date=f'{y}-{m:02d}-12', targets=' '.join(['S001', 'S002'][:(y + m) % 3])) for y in range(2008, 2027) for m in range(1, 13)
               if f'{y}-{m:02d}-12' <= '2026-10-12']
        return SimpleNamespace(nav=nav.rename(f'LT_{version}_{cost}'), trades=tr.drop(columns=['j']), trades_j=tr,
                               daily=pd.DataFrame({'npos': np.full(len(nav), 5.0)}, index=nav.index),
                               stats=dict(n_buy=40, blk_limup=1, blk_lot=2, blk_min=0, blk_cap=1, shrunk=0, sell_defer_limdn=0),
                               hook_warning_counts={}, hook_warnings=[], signals=sig,
                               meta=dict(version=version, cost=cost, rule=rule, shift=shift, capital=capital, engine_sha='dry'))

    def cap_engine(capital, cap_pct):
        sd = _seed('cap', capital, cap_pct)
        nav = run_engine().nav if (capital == 1e6 and cap_pct == 0.05) else _fake_nav(capital, sd)     # 合成：讓「同參數＝run」這條驗收邏輯可測
        return nav, _fake_trades(sd), dict(n_buy=40, blk_cap=int(cap_pct * 100))

    def base_file(version, cost):
        keep = get_U(); set_U(U0)
        n = run_engine(version=version, cost=cost).nav
        set_U(keep)
        return n

    def bench_0050():
        return _fake_nav(1e6, 99)

    def paths20_nohook():
        out = {}
        for s in SHIFTS:
            for cap in CAPS:
                out[PKEY(cap, s)] = dict(final_nav=float(run_engine(shift=s, capital=cap).nav.iloc[-1]))
        return dict(paths=out)

    def orig_s45():
        r = np.random.default_rng(7)
        return {k: float(r.normal(0.45, 0.02)) for k in ALLK}


def universe(adv, px):
    """PREREG 第三節公式（同原 s45lib.universe／stlib.load 的 P.liq＋只上市＋排除創新板）。"""
    return (P.V60 >= adv) & (P.C >= px) & P.has & P.not91[None, :] & (P.MK == 1) & ~INNOV


if DRY:
    U0 = universe(1e7, 10.0)
    set_U(U0)

WARN = Counter(); RUNS = [0]; WARN_RUNS = []


def run(**kw):
    r = run_engine(**kw)
    RUNS[0] += 1
    if r.hook_warning_counts:
        WARN.update(r.hook_warning_counts); WARN_RUNS.append(dict(run=RUNS[0], counts=dict(r.hook_warning_counts)))
    return r


def pstats(r):
    nav = r.nav; o = {}
    for s, (a, b) in SEGS.items():
        w = LB.window(nav, a, b)
        o[s] = dict(CAGR=w['CAGR'], CAGR_cal=w['CAGR_cal'], maxDD=w['maxDD'])
    o['bears'] = {k: v['mdd'] for k, v in LB.bears(nav).items()}
    tr = r.trades
    o.update(final=float(nav.iloc[-1]), n_trades=int(len(tr)), n_closed=int((tr['why'] != 'open_end').sum()) if len(tr) else 0,
             avg_npos=float(r.daily['npos'].mean()), n_buy=int(r.stats.get('n_buy', 0)))
    return o


per_of = lambda d: 'A_0801_1506' if d < '2015-07-01' else ('B_1507_1812' if d < '2019-01-01' else 'valid')


def list_stats(r):
    o = {}
    for p in ('A_0801_1506', 'B_1507_1812', 'valid'):
        n = [len(x['targets'].split()) for x in r.signals if per_of(x['sig_date']) == p]
        o[p] = dict(n_months=len(n), list_mean=float(np.mean(n)) if n else float('nan'), zero_months=int(sum(1 for z in n if z == 0)))
    return o


def univ_stats(u):
    iv = P.IDX; n = u.sum(1)
    m = {'A_0801_1506': (iv >= '2008-01-01') & (iv < '2015-07-01'), 'B_1507_1812': (iv >= '2015-07-01') & (iv < '2019-01-01'), 'valid': iv >= '2019-01-01'}
    return {k: float(n[v].mean()) for k, v in m.items()}


def yearly(nav):
    return {int(y): float(v) for y, v in LB.yearly(nav).items()}


def top5_share(r):
    tr = r.trades
    c = tr[tr['why'] != 'open_end']
    gain = float(r.nav.iloc[-1] - r.nav.iloc[0])
    return float(c['pnl'].nlargest(5).sum() / gain) if len(c) and gain > 0 else float('nan')


def dist(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    if not len(x):
        return dict(n=0)
    return dict(n=int(len(x)), mean=float(x.mean()), p50=float(np.percentile(x, 50)), p95=float(np.percentile(x, 95)),
                gt1pct=float((x > 0.01).mean()), gt5pct=float((x > 0.05).mean()))


def eq_cents(a, b):
    return bool(a.index.equals(b.index)) and int((a.round(2).to_numpy() != b.round(2).to_numpy()).sum()) == 0


res = dict(PREREG_sha256=(sha(H / 'PREREG.txt') if not DRY else 'dry'), n_trials=N_TRIALS, dry=DRY,
           code_sha256={f: sha(H / f) for f in ('run_long_s45.py', 'probe_universe.py')},
           ref_sha256={'longtool.py': sha(AG / 'long_tool' / 'longtool.py'), 'longlib.py': sha(AG / 'long_base_v3' / 'longlib.py')},
           path_keys=KEYS, main_path=MAINP, segs=SEGS, annualization='CAGR＝245 日口徑（Π(1+r)^(245/天數)−1）；CAGR_cal＝日曆天口徑')
log('start', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'DRY' if DRY else 'FORMAL', f'{time.time()-t_all:.0f}s', rss(), 'MB')

# ================================================================ 驗收 A0～A2（跑任何非現行格之前）
acc = {}
U_ORIG = get_U()
B0 = {}
for ver, cost in (('v3', 'strict'), ('v3', 'x2'), ('v2', 'strict')):
    r = run(version=ver, cost=cost)
    bf = base_file(ver, cost)
    B0[(ver, cost)] = r
    acc[f'A0_{ver}_{cost}'] = dict(n_days=int(len(r.nav)), same_index=bool(bf.index.equals(r.nav.index)), equal_cents=eq_cents(r.nav, bf),
                                  max_abs_diff=float((bf - r.nav).abs().max()), final=float(r.nav.iloc[-1]), n_trades=int(len(r.trades)))
UCELL = {k: universe(a, p) for k, (a, p) in zip(ALLK, CELLS)}
acc['A1_universe_bitwise'] = dict(equal=bool(np.array_equal(UCELL[CK], U_ORIG)), n_diff=int((UCELL[CK] != U_ORIG).sum()),
                                  distinct_object=bool(UCELL[CK] is not U_ORIG))
set_U(UCELL[CK])
cols = [c for c in ('sig_date', 'ent_date', 'exit_date', 'code', 'shares', 'why', 'pnl') if c in B0[('v3', 'strict')].trades.columns]
for ver, cost in (('v3', 'strict'), ('v3', 'x2'), ('v2', 'strict')):
    r = run(version=ver, cost=cost); b = B0[(ver, cost)]; bf = base_file(ver, cost)
    acc[f'A2_{ver}_{cost}'] = dict(bitwise_vs_A0=bool(np.array_equal(r.nav.to_numpy(), b.nav.to_numpy())), equal_cents_vs_base_file=eq_cents(r.nav, bf),
                                  trades_equal=bool(len(r.trades) == len(b.trades) and r.trades[cols].reset_index(drop=True).equals(b.trades[cols].reset_index(drop=True))),
                                  signals_equal=bool([x['targets'] for x in r.signals] == [x['targets'] for x in b.signals]))
    del r
navc, lgc, stc = cap_engine(1e6, 0.05)
acc['A2_cap_engine_same_as_run'] = bool(np.array_equal(navc.to_numpy(), B0[('v3', 'strict')].nav.to_numpy()))
set_U(U_ORIG)
acc['ok_A0_A2'] = bool(all(acc[f'A0_{v}_{c}']['equal_cents'] for v, c in B0) and acc['A1_universe_bitwise']['equal']
                       and all(all(acc[f'A2_{v}_{c}'][x] for x in ('bitwise_vs_A0', 'equal_cents_vs_base_file', 'trades_equal', 'signals_equal')) for v, c in B0)
                       and acc['A2_cap_engine_same_as_run'])
log('acceptance A0～A2 ok =', acc['ok_A0_A2'], f'{time.time()-t_all:.0f}s', rss(), 'MB')
log(json.dumps({k: v for k, v in acc.items()}, ensure_ascii=False, default=str))
if not acc['ok_A0_A2']:
    res['acceptance'] = acc
    (OUTDIR / 'acceptance_failed.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    raise SystemExit('驗收 A0～A2 失敗：停止、不跑非現行格、不報結果')
BASE_NAV = B0[('v3', 'strict')].nav.copy()
IDX_NAV = BASE_NAV.index
E50 = bench_0050().reindex(IDX_NAV)
base_x2_nav = B0[('v3', 'x2')].nav.copy()
del B0, navc, lgc, stc; gc.collect()

# ================================================================ 15 格主迴圈（逐格換股池、跑完換回）
PATHS, PATHS_X2, NAVS, MAIN, SENS_MAIN, CAPR, LISTS, USTAT, X2MAIN = {}, {}, {}, {}, {}, {}, {}, {}, {}
for k, (adv, px) in zip(ALLK, CELLS):
    u = UCELL[k]; set_U(u)
    USTAT[k] = univ_stats(u)
    PATHS[k] = {}; PATHS_X2[k] = {}; NAVS[k] = {}
    for s in SHIFTS:
        for cap in CAPS:
            pk = PKEY(cap, s)
            r = run(shift=s, capital=cap)
            assert r.nav.index.equals(IDX_NAV)
            PATHS[k][pk] = pstats(r); NAVS[k][pk] = r.nav.to_numpy().copy()
            if pk == MAINP:
                rep = T.report(r, N_TRIALS, bench=BASE_NAV)
                MAIN[k] = dict(train_valid={s_: {x: rep['train_valid'][s_][x] for x in ('CAGR', 'CAGR_cal', 'maxDD', 'sharpe', 'calmar', 'dsr')} for s_ in rep['train_valid']},
                               seg={s_: {x: rep['seg'][s_][x] for x in ('CAGR', 'CAGR_cal', 'maxDD', 'sharpe', 'dsr')} for s_ in rep['seg']},
                               bears={b: rep['bears'][b]['mdd'] for b in BEAR_KEYS}, yearly=yearly(r.nav), top5_share=top5_share(r),
                               vs_base=rep['vs_bench'],
                               stats={x: r.stats[x] for x in ('n_buy', 'blk_limup', 'blk_lot', 'blk_min', 'blk_cap', 'shrunk', 'sell_defer_limdn') if x in r.stats})
                LISTS[k] = list_stats(r)
                del rep
            del r
            r = run(shift=s, capital=cap, cost='x2')
            PATHS_X2[k][pk] = pstats(r)
            if pk == MAINP:
                X2MAIN[k] = r.nav.to_numpy().copy()
            del r
    SENS_MAIN[k] = {}
    for ver, rule in (('v2', 'B2'), ('v3', 'MASK')):
        r = run(version=ver, rule=rule)
        SENS_MAIN[k][f'{ver}|strict|{rule}'] = pstats(r)
        del r
    CAPR[k] = {}
    for capital, cp in ((1e7, 0.0), (1e7, 0.05), (3e7, 0.05)):
        nav, lg, st = cap_engine(capital, cp)
        o = dict(n_buy=int(st['n_buy']), n_capped=int(st['blk_cap']), capped_per_buy=float(st['blk_cap'] / max(st['n_buy'], 1)))
        for sg, (a, b) in (('train', SEGS['train']), ('valid', SEGS['valid']), ('full', SEGS['full'])):
            w = LB.window(nav, a, b); o[sg] = dict(CAGR=w['CAGR'], maxDD=w['maxDD'])
        if cp == 0.0:
            e = lg['ent_t'].to_numpy().astype(int); j = lg['j'].to_numpy().astype(int)
            part = lg['shares'].to_numpy() * P.O[e, j] / P.AMT[e, j]
            part60 = lg['shares'].to_numpy() * P.O[e, j] / P.V60[e - 1, j]
            ed = pd.DatetimeIndex(P.IDX[e])
            o['participation_day'] = {'full': dist(part), 'train': dist(part[ed < '2019-01-01']), 'valid': dist(part[ed >= '2019-01-01'])}
            o['participation_v60'] = {'full': dist(part60), 'train': dist(part60[ed < '2019-01-01']), 'valid': dist(part60[ed >= '2019-01-01'])}
        CAPR[k][f'{int(capital / 1e4)}萬|cap{cp:.2f}'] = o
        del nav, lg, st
    set_U(U_ORIG)
    gc.collect()
    log(k, 'done', f'{time.time()-t_all:.0f}s', rss(), 'MB')

# ================================================================ 驗收 A3、A4
p_base = paths20_nohook()
acc['A3_paths20_current_vs_nohook'] = dict(n=len(p_base['paths']), all_final_equal=bool(all(p_base['paths'][p]['final_nav'] == PATHS[CK][p]['final'] for p in KEYS)))
set_U(U_ORIG)
r = run()
acc['A4_restore_bitwise'] = bool(np.array_equal(r.nav.to_numpy(), BASE_NAV.to_numpy()))
del r
acc['ok'] = bool(acc['ok_A0_A2'] and acc['A3_paths20_current_vs_nohook']['all_final_equal'] and acc['A4_restore_bitwise'])
log('acceptance A3／A4 ok =', acc['ok'], json.dumps({x: acc[x] for x in ('A3_paths20_current_vs_nohook', 'A4_restore_bitwise')}, ensure_ascii=False))
if not acc['ok']:
    res['acceptance'] = acc
    (OUTDIR / 'acceptance_failed.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    raise SystemExit('驗收 A3／A4 失敗：不寫 results.json')


# ================================================================ 彙總（PREREG 第六節）
def med_of(D, k, seg, f='CAGR'):
    return float(np.median([D[k][p][seg][f] for p in KEYS]))


def family(D, seg, f='CAGR'):
    meds = {k: med_of(D, k, seg, f) for k in ALLK}
    dds = {k: med_of(D, k, seg, 'maxDD') for k in ALLK}
    fm = float(np.median(list(meds.values())))
    rank = 1 + sum(v > meds[CK] for v in meds.values())
    rank_dd = 1 + sum(v > dds[CK] for v in dds.values())
    allp = np.array([D[k][p][seg][f] for k in ALLK for p in KEYS])
    p3 = (meds[CK] - fm) * 100
    srt = sorted(meds.values(), reverse=True)
    return dict(seg=seg, field=f, n=len(ALLK), current_median=meds[CK], current_rank=int(rank), current_rank_dd=int(rank_dd), family_median=fm,
                family_min=float(min(meds.values())), family_max=float(max(meds.values())), best=max(meds, key=meds.get), worst=min(meds, key=meds.get),
                current_minus_second_pp=float((meds[CK] - srt[1]) * 100) if rank == 1 else None,
                all_paths_median=float(np.median(allp)), all_paths_p10=float(np.percentile(allp, 10)), n_all_paths=int(len(allp)),
                current_minus_median_pp=float(p3), verdict='偏樂觀（被挑過）' if p3 >= 3 else '沒被挑過（不必因門檻打折）', boundary=bool(2.995 <= p3 < 3.005),
                is_best='是' if rank == 1 else ('前段' if rank <= 4 else '不是'), medians=meds, maxdd_medians=dds)


def combine(fam):
    vt, vv = fam['train']['verdict'], fam['valid']['verdict']
    if vt.startswith('偏樂觀') and vv.startswith('偏樂觀'):
        return '偏樂觀（被挑過）：訓練段與驗證段都達標'
    if not vt.startswith('偏樂觀') and not vv.startswith('偏樂觀'):
        return '沒被挑過：訓練段與驗證段都未達 3 個百分點'
    return f'兩段不一致（訓練：{vt}；驗證：{vv}）'


FAM = {seg: family(PATHS, seg) for seg in FSEGS}
FAM['valid_cal'] = family(PATHS, 'valid', 'CAGR_cal')
FAM['full_cal'] = family(PATHS, 'full', 'CAGR_cal')
verdict = combine(FAM)
use_family = not verdict.startswith('沒被挑過')
expect = dict(rule='主判定為「偏樂觀」或「兩段不一致」→ 家族 300 條路徑中位數（附第 10 百分位）；「沒被挑過」→ 現行 20 條路徑中位數', use_family=use_family,
              valid=dict(value=FAM['valid']['all_paths_median'] if use_family else FAM['valid']['current_median'], family300_p10=FAM['valid']['all_paths_p10'],
                         family300_median=FAM['valid']['all_paths_median'], current_median=FAM['valid']['current_median']),
              full=dict(value=FAM['full']['all_paths_median'] if use_family else FAM['full']['current_median'], family300_p10=FAM['full']['all_paths_p10'],
                        family300_median=FAM['full']['all_paths_median'], current_median=FAM['full']['current_median']))


def seg_label(npos, med):
    return '好' if (npos >= 15 and med >= 2) else ('差' if (npos <= 5 and med <= -2) else '差不多')


def vs_current(D):
    VS = {}
    for k in ALLK:
        o = {}
        for seg in FSEGS:
            d = np.array([D[k][p][seg]['CAGR'] - D[CK][p][seg]['CAGR'] for p in KEYS]) * 100
            dd = np.array([D[k][p][seg]['maxDD'] - D[CK][p][seg]['maxDD'] for p in KEYS]) * 100
            npos, med = int((d > 1e-9).sum()), float(np.median(d))
            o[seg] = dict(n_pos=npos, median_pp=med, maxdd_median_pp=float(np.median(dd)), n_dd_shallower=int((dd > 1e-9).sum()), label=seg_label(npos, med))
        lt, lv = o['train']['label'], o['valid']['label']
        if k == CK:
            lab = '現行'
        elif lt == '好' and lv == '好':
            v1, v2 = o['V1_1901_2312']['median_pp'] > 0, o['V2_2401_2610']['median_pp'] > 0
            lab = '穩定地比較好' if (v1 and v2) else ('比現行好但只靠一段' if (v1 or v2) else '比現行好（兩段都達標；驗證子段都 ≤ 0）')
        elif lt == '差' and lv == '差':
            lab = '比現行差（兩段都達標）'
        else:
            lab = f'差不多／不一致（訓練{lt}、驗證{lv}）'
        o['label'] = lab
        VS[k] = o
    return VS


VS = vs_current(PATHS)
label_counts = Counter(VS[k]['label'] if not VS[k]['label'].startswith('差不多') else '差不多／不一致' for k in ALLK if k != CK)


def cap_grade(x):
    return '1,000 萬可行' if x < 0.15 else ('1,000 萬受限' if x < 0.30 else '只適合小資金（數百萬以下）')


GRADE_ORDER = {'1,000 萬可行': 0, '1,000 萬受限': 1, '只適合小資金（數百萬以下）': 2}
CAPG = {k: cap_grade(CAPR[k]['1000萬|cap0.00']['participation_day']['full'].get('gt5pct', float('nan'))) for k in ALLK}
cap_notes = {}
for k in ALLK:
    if k == CK:
        continue
    better = VS[k]['label'] in ('穩定地比較好', '比現行好但只靠一段') or VS[k]['label'].startswith('比現行好') or FAM['valid']['medians'][k] > FAM['valid']['medians'][CK]
    if better and GRADE_ORDER[CAPG[k]] > GRADE_ORDER[CAPG[CK]]:
        cap_notes[k] = '報酬較高但容量較差，小資金以外不可行'

CELLSUM = {}
for k, (adv, px) in zip(ALLK, CELLS):
    CELLSUM[k] = dict(adv=adv, px=px, universe_mean=USTAT[k],
                      path_median={seg: med_of(PATHS, k, seg) for seg in FSEGS},
                      path_median_cal={seg: med_of(PATHS, k, seg, 'CAGR_cal') for seg in ('valid', 'full')},
                      path_p10={seg: float(np.percentile([PATHS[k][p][seg]['CAGR'] for p in KEYS], 10)) for seg in FSEGS},
                      path_min={seg: float(min(PATHS[k][p][seg]['CAGR'] for p in KEYS)) for seg in FSEGS},
                      path_max={seg: float(max(PATHS[k][p][seg]['CAGR'] for p in KEYS)) for seg in FSEGS},
                      maxdd_median={seg: med_of(PATHS, k, seg, 'maxDD') for seg in FSEGS},
                      maxdd_worst={seg: float(min(PATHS[k][p][seg]['maxDD'] for p in KEYS)) for seg in FSEGS},
                      bears_median={b: float(np.median([PATHS[k][p]['bears'][b] for p in KEYS])) for b in BEAR_KEYS},
                      main_path={seg: PATHS[k][MAINP][seg] for seg in FSEGS}, main_path_bears=PATHS[k][MAINP]['bears'],
                      avg_npos_median=float(np.median([PATHS[k][p]['avg_npos'] for p in KEYS])),
                      n_closed_median=float(np.median([PATHS[k][p]['n_closed'] for p in KEYS])),
                      main=MAIN[k], lists_shift0=LISTS[k], vs_current=VS[k], capacity=CAPR[k], capacity_grade=CAPG[k], capacity_note=cap_notes.get(k),
                      costx2_path_median={seg: med_of(PATHS_X2, k, seg) for seg in ('train', 'valid', 'full')}, sens_main=SENS_MAIN[k])

# 七段空頭
rep_cur = T.report(BASE_NAV, N_TRIALS, bench=E50)
bears_tab = dict(current_main={b: PATHS[CK][MAINP]['bears'][b] for b in BEAR_KEYS}, e0050={b: rep_cur['bench']['bears'][b]['mdd'] for b in BEAR_KEYS},
                 current_20_median=CELLSUM[CK]['bears_median'],
                 family_median_of_cell_medians={b: float(np.median([CELLSUM[k]['bears_median'][b] for k in ALLK])) for b in BEAR_KEYS},
                 family_main_path_median={b: float(np.median([PATHS[k][MAINP]['bears'][b] for k in ALLK])) for b in BEAR_KEYS},
                 family_300_median={b: float(np.median([PATHS[k][p]['bears'][b] for k in ALLK for p in KEYS])) for b in BEAR_KEYS},
                 current_rank_shallow={b: int(1 + sum(CELLSUM[k]['bears_median'][b] > CELLSUM[CK]['bears_median'][b] for k in ALLK)) for b in BEAR_KEYS})
e50_stats = {seg: {x: LB.window(E50, a, b)[x] for x in ('CAGR', 'CAGR_cal', 'maxDD')} for seg, (a, b) in SEGS.items()}
main_report_current = dict(seg=rep_cur['seg'], train_valid=rep_cur['train_valid'], bears=rep_cur['bears'], yearly=rep_cur['yearly'])
del rep_cur

# 成本 ×2（20 條）
FAMX2 = {seg: family(PATHS_X2, seg) for seg in ('train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812', 'C_1001_1812')}
SENS = dict(costx2_20paths=dict(families=FAMX2, verdict=combine(FAMX2), vs_current_labels={k: v['label'] for k, v in vs_current(PATHS_X2).items()}))
for key in ('v2|strict|B2', 'v3|strict|MASK'):
    o = {}
    for seg in ('train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812', 'C_1001_1812'):
        v = {k: SENS_MAIN[k][key][seg]['CAGR'] for k in ALLK}
        fm = float(np.median(list(v.values())))
        o[seg] = dict(current=v[CK], family_median=fm, p3_pp=(v[CK] - fm) * 100, rank=int(1 + sum(x > v[CK] for x in v.values())),
                      verdict='偏樂觀（被挑過）' if (v[CK] - fm) * 100 >= 3 else '沒被挑過')
    SENS[key + '（主路徑口徑）'] = o
o = {}
for seg in ('train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812', 'C_1001_1812'):
    v = {k: PATHS[k][MAINP][seg]['CAGR'] for k in ALLK}
    fm = float(np.median(list(v.values())))
    o[seg] = dict(current=v[CK], family_median=fm, p3_pp=(v[CK] - fm) * 100, rank=int(1 + sum(x > v[CK] for x in v.values())),
                  verdict='偏樂觀（被挑過）' if (v[CK] - fm) * 100 >= 3 else '沒被挑過')
SENS['v3|strict|B2（主路徑口徑，對照用）'] = o
# 敏感度口徑的驗收格＝該口徑無換股池原版
set_U(U_ORIG)
SENS['current_equals_nohook'] = {}
for ver, rule in (('v2', 'B2'), ('v3', 'MASK')):
    r = run(version=ver, rule=rule)
    SENS['current_equals_nohook'][f'{ver}|{rule}'] = bool(abs(float(r.nav.iloc[-1]) - SENS_MAIN[CK][f'{ver}|strict|{rule}']['final']) == 0)
    del r
SENS['current_equals_nohook']['v3|x2|B2'] = bool(np.array_equal(X2MAIN[CK], base_x2_nav.to_numpy()))

# 邊際平均（20 條中位數）
marg = {seg: dict(by_adv={int(a / 1e4): float(np.mean([CELLSUM[cid(a, p)]['path_median'][seg] for p in PXS])) for a in ADVS},
                  by_px={int(p): float(np.mean([CELLSUM[cid(a, p)]['path_median'][seg] for a in ADVS])) for p in PXS}) for seg in ('train', 'valid', 'full')}

# 原 S45 對照（原 2019 起 20 條中位數；原題日曆天口徑 stlib.cagr）
om = orig_s45()
lv = {k: CELLSUM[k]['path_median_cal']['valid'] for k in ALLK}
lt = {k: CELLSUM[k]['path_median']['train'] for k in ALLK}
rk = lambda d: pd.Series(d).rank(ascending=False, method='min')
orig_cmp = dict(spearman_orig_vs_long_valid_cal=float(pd.Series(om).rank().corr(pd.Series(lv).rank())),
                spearman_orig_vs_long_train=float(pd.Series(om).rank().corr(pd.Series(lt).rank())),
                cells={k: dict(orig_2019_median=om[k], orig_rank=int(rk(om)[k]), long_valid_cal_median=lv[k], long_valid_cal_rank=int(rk(lv)[k]),
                               long_train_median=lt[k], long_train_rank=int(rk(lt)[k])) for k in ALLK})

for seg in FAM:
    FAM[seg].pop('maxdd_medians', None)
res.update(acceptance=acc, families=FAM, verdict=verdict, expectation=expect, label_counts=dict(label_counts), cells=CELLSUM,
           main_report_current=main_report_current, bears_table=bears_tab, e0050=e50_stats, sensitivity=SENS, marginal=marg, orig_s45=orig_cmp,
           paths=PATHS, paths_x2=PATHS_X2, hook_warning_counts_total=dict(WARN), hook_warning_runs=WARN_RUNS, n_runs=RUNS[0])

# ================================================================ 寫檔
nm = pd.DataFrame({'base_v3_nohook': BASE_NAV.to_numpy(), f'{CK}_v3_main': NAVS[CK][MAINP], f'{CK}_x2_main': X2MAIN[CK],
                   'base_x2_nohook': base_x2_nav.to_numpy(), 'e0050': E50.to_numpy()}, index=IDX_NAV)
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
log('verdict:', verdict)
log('done', json.dumps(res['meta'], ensure_ascii=False))
LOGF.close()
