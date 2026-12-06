#!/usr/bin/env python3
"""LONG-S49 主程式（只跑一次）：S49「進場均線家族（MA20／MA40／MA60／MA120／MA240／不設均線，6 格；現行＝MA60）」用 longtool（2008～2026 長期引擎，long_base_v3 口徑）重跑。
規格見 PREREG.txt（sha256 在 PREREG.sha256）；程式 sha256 在 CODE.sha256。results.json 已存在就拒跑。
  python3 -I -B run_long_s49.py          正式跑（輸出寫本資料夾）
  python3 -I -B run_long_s49.py --dry    乾跑（CHECKLIST A2c）：不 import longtool、不載入真實面板、不讀任何淨值檔、base_daily、0050 或原題 results.json；
                                         面板、引擎、0050、基底、原題對照全部換成合成亂數（只 import longlib 的純計算函式），selector 在合成 ctx 上實際呼叫；
                                         輸出寫 long_s49/dry/（保留不刪）。
進場均線只用 longtool.run 的 selector 掛勾（只換買進名單，不給 keep → E0 出場沿用 L_MA60 前 20 名＝原 S49 的「只改進場」拆法）。不改任何檔、不改引擎內部。"""
import sys, json, hashlib, time, gc, resource
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
AG = H.parent
DRY = '--dry' in sys.argv
OUTDIR = (H / 'dry') if DRY else H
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
sys.path.insert(0, str(AG / 'long_base_v3'))
import longlib as LB                                            # noqa: E402  （純計算函式；import 不讀資料）
if not DRY:
    sys.path.insert(0, str(AG / 'long_tool'))
    import longtool as T                                        # noqa: E402  （import 不讀資料；面板只在 T.panel() 才載入）
    from longtool import K                                      # noqa: E402

t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
LOGF = open(OUTDIR / 'run_log.txt', 'w', encoding='utf-8')


def log(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True); LOGF.write(s + '\n'); LOGF.flush()


N_TRIALS = 4475 + 5                                             # trial_ledger 最新列 SWING-01 累計 4,475 ＋ 本題 5 格（照原 S49：6 格扣現行）
MAS = (20, 40, 60, 120, 240, 'NONE')
cid = lambda n: f'MA{n}' if n != 'NONE' else 'NONE'
ALLK = [cid(n) for n in MAS]
CK = 'MA60'
MA5 = [cid(n) for n in MAS if n != 'NONE']
NEIGH = ['MA40', 'MA120']
SHIFTS = [0, 1, 2, 3]; CAPS = [6e5, 8e5, 1e6, 1.5e6, 2e6]
PKEY = lambda cap, s: f'{int(cap / 1e4)}萬|+{s}'
KEYS = [PKEY(cap, s) for s in SHIFTS for cap in CAPS]
MAINP = PKEY(1e6, 0)
SEGS = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'full': ('2008-01', '2026-10'),
        'A_0801_1506': ('2008-01', '2015-06'), 'B_1507_1812': ('2015-07', '2018-12'), 'C_1001_1812': ('2010-01', '2018-12'),
        'V1_1901_2312': ('2019-01', '2023-12'), 'V2_2401_2610': ('2024-01', '2026-10'), 'P_1603_1812': ('2016-03', '2018-12')}
FSEGS = list(SEGS)
SUBS = {'train': ('A_0801_1506', 'B_1507_1812'), 'valid': ('V1_1901_2312', 'V2_2401_2610')}
BEAR_KEYS = list(LB.BEARS)
YEARS = list(range(2008, 2027))


def rmean(a, n):
    """同 stlib.rmean（乾跑用；正式跑用 K.stlib.rmean，驗收 A0b 比對面板 P.F_MA60）。"""
    return pd.DataFrame(a).rolling(n, min_periods=n).mean().to_numpy()


# ================================================================ 引擎介面（正式＝longtool；乾跑＝合成）
if not DRY:
    P, U0 = T.panel()
    RMEAN = K.stlib.rmean

    def run_engine(**kw):
        return T.run(**kw)

    def base_file(version, cost):
        return LB.load_base(version, cost)['navC']

    def bench_0050():
        return T.bench_nav(1e6)

    def paths20_nohook():
        return T.paths20()

    def orig_s49():
        o = json.loads((AG / 's49_trend_filter_family' / 'results.json').read_text())
        return {k: float(o['cells'][k]['path']['median']) for k in ALLK}
else:
    RMEAN = rmean
    _rng = np.random.default_rng(4949)
    _idx = pd.bdate_range('2007-01-02', '2026-10-22')
    _T, _N = len(_idx), 60
    _t0 = int(np.searchsorted(_idx.values, np.datetime64('2008-01-02')))
    _G = 50 * np.exp(np.cumsum(_rng.normal(0.0003, 0.02, (_T, _N)), axis=0))
    _R20 = np.full((_T, _N), np.nan); _R20[20:] = _G[20:] / _G[:-20] - 1
    P = SimpleNamespace(T=_T, N=_N, t0=_t0, IDX=_idx, COLS=np.array([f'S{i:03d}' for i in range(_N)]), G=_G, RET20=_R20)
    P.F_MA60 = P.G > rmean(P.G, 60)
    P.ci = {str(c): i for i, c in enumerate(P.COLS)}
    _SIGK = list(range(_t0 + 5, _T - 2, 21))                   # 合成訊號列
    _SC = {}
    for _k in _SIGK:
        _r = np.random.default_rng(_k)
        _s = _r.normal(0, 1, _N); _s[_r.random(_N) < 0.15] = np.nan
        _SC[_k] = (_s, _r.random(_N) < 0.9)

    def _seed(*a):
        return int(hashlib.md5(repr(a).encode()).hexdigest()[:8], 16)

    def _fake_nav(capital, seed, drift=0.0007):
        r = np.random.default_rng(seed)
        idx = P.IDX[P.t0:]
        return pd.Series(capital * np.cumprod(1 + r.normal(drift, 0.015, len(idx))), index=idx)

    def run_engine(version='v3', cost='strict', rule='B2', shift=0, capital=1e6, selector=None, **kw):
        sigs = []
        for k0 in _SIGK:
            k = k0 + shift
            s, uu = _SC[k0]
            fin = uu & np.isfinite(s)
            ok = fin & P.F_MA60[k]
            o = np.flatnonzero(ok)[np.argsort(-s[ok], kind='stable')]
            pool = o[:10]; dflt = [int(j) for j in pool[P.RET20[k, pool] > 0.10][:10]]
            tg = dflt
            if selector is not None:
                c = SimpleNamespace(P=P, k=int(k), t_exec=int(k + 1), month=str(P.IDX[k0].to_period('M')), date=P.IDX[k], score=s, eligible=fin, ranked_ma=o,
                                    default_targets=list(dflt), default_keep=[int(j) for j in o[:20]], shift=shift)
                x = selector(c)
                tg = dflt if x is None else [int(j) for j in x]
            sigs.append(dict(month=str(P.IDX[k0].to_period('M')), sig_date=str(P.IDX[k].date()), targets=' '.join(str(P.COLS[j]) for j in tg)))
        sd = _seed(version, cost, rule, shift, capital, tuple(x['targets'] for x in sigs))
        nav = _fake_nav(capital, sd)
        r = np.random.default_rng(sd + 1); n = 40
        e = r.integers(P.t0 + 70, P.T - 30, n); j = r.integers(0, P.N, n)
        tr = pd.DataFrame(dict(sig_date=[str(P.IDX[x - 1].date()) for x in e], ent_date=[str(P.IDX[x].date()) for x in e], exit_date=[str(P.IDX[x + 20].date()) for x in e],
                               code=[str(P.COLS[x]) for x in j], shares=r.integers(1, 30, n) * 1000, why=['E0'] * (n - 2) + ['open_end'] * 2,
                               pnl=r.normal(0, 5e4, n), ret=r.normal(0, 0.1, n), hold_days=r.integers(5, 80, n)))
        daily = pd.DataFrame({'navC': nav, 'npos': r.integers(0, 10, len(nav)).astype(float)}, index=nav.index)
        return SimpleNamespace(nav=nav.rename(f'LT_{version}_{cost}'), trades=tr, daily=daily, stats=dict(n_buy=40, blk_limup=1, blk_lot=2, blk_min=0),
                               hook_warning_counts={}, hook_warnings=[], signals=sigs, meta=dict(version=version, cost=cost, rule=rule, shift=shift, capital=capital))

    def base_file(version, cost):
        return run_engine(version=version, cost=cost).nav

    def bench_0050():
        return _fake_nav(1e6, 99, 0.0004)

    def paths20_nohook():
        return dict(paths={PKEY(cap, s): dict(final_nav=float(run_engine(shift=s, capital=cap).nav.iloc[-1])) for s in SHIFTS for cap in CAPS})

    def orig_s49():
        r = np.random.default_rng(7)
        return {k: float(r.normal(0.45, 0.01)) for k in ALLK}

WARN = Counter(); RUNS = [0]; WARN_RUNS = []
MISMATCH = dict(rows=0, diff=0, runs=0)                         # A1：MA60 自算名單 vs ctx.default_targets


def run(**kw):
    r = run_engine(**kw)
    RUNS[0] += 1
    if r.hook_warning_counts:
        WARN.update(r.hook_warning_counts); WARN_RUNS.append(dict(run=RUNS[0], counts=dict(r.hook_warning_counts)))
    return r


# ================================================================ 均線與 selector
FMA = {}
for n in MAS:
    FMA[n] = np.ones((P.T, P.N), bool) if n == 'NONE' else (P.G > RMEAN(P.G, n))
acc_ma60 = bool(np.array_equal(FMA[60], P.F_MA60))


def make_selector(n):
    """每次 run 新建（有統計狀態）。ent＝n：買進池＝fin & F_MA_n 依遮罩後 SURGE 由高到低前 10 名中 RET20 > 10%（最多 10 檔）；不給 keep → E0 沿用 L_MA60 前 20 名。只用第 k 列。"""
    FE = FMA[n]
    st = dict(rows=0, diff=0, ntgt=[], nen=[], below60=0, ntot=0, first=None)

    def sel(c):
        k = c.k; s = c.score; fin = c.eligible
        ok = fin & FE[k]
        o = np.flatnonzero(ok)[np.argsort(-s[ok], kind='stable')]
        pool = o[:10]
        tgt = [int(j) for j in pool[P.RET20[k, pool] > 0.10][:10]]
        st['rows'] += 1
        if tgt != [int(j) for j in c.default_targets]:
            st['diff'] += 1
        st['ntgt'].append(len(tgt)); st['nen'].append(int(ok.sum()))
        if tgt:
            st['below60'] += int((~P.F_MA60[k, tgt]).sum()); st['ntot'] += len(tgt)
            if st['first'] is None:
                st['first'] = c.month
        return tgt
    sel.st = st
    return sel


def run_cell(n, **kw):
    sel = make_selector(n)
    r = run(selector=sel, **kw)
    if n == 60:
        MISMATCH['rows'] += sel.st['rows']; MISMATCH['diff'] += sel.st['diff']; MISMATCH['runs'] += 1
    return r, sel.st


def pstats(r):
    nav = r.nav; o = {}
    for sg, (a, b) in SEGS.items():
        w = LB.window(nav, a, b)
        o[sg] = dict(CAGR=w['CAGR'], CAGR_cal=w['CAGR_cal'], maxDD=w['maxDD'])
    o['bears'] = {k: v['mdd'] for k, v in LB.bears(nav).items()}
    o['yearly'] = {int(y): float(v) for y, v in LB.yearly(nav).items()}
    tr = r.trades; cl = tr[tr['why'] != 'open_end'] if len(tr) else tr
    o.update(final=float(nav.iloc[-1]), n_trades=int(len(tr)), n_closed=int(len(cl)), n_buy=int(r.stats.get('n_buy', 0)),
             avg_npos=float(r.daily['npos'].mean()), avg_hold_days=float(cl['hold_days'].mean()) if len(cl) else float('nan'))
    return o


def list_stats(st):
    a = np.array(st['ntgt'])
    return dict(n_signal_months=int(len(a)), list_mean=float(a.mean()) if len(a) else float('nan'), list_zero_months=int((a == 0).sum()),
                first_nonempty_month=st['first'], lma_entry_mean=float(np.mean(st['nen'])) if st['nen'] else float('nan'),
                buys_below_ma60_frac=(st['below60'] / st['ntot']) if st['ntot'] else None, list_total=int(st['ntot']))


def eq_cents(a, b):
    return bool(a.index.equals(b.index)) and int((a.round(2).to_numpy() != b.round(2).to_numpy()).sum()) == 0


res = dict(PREREG_sha256=(sha(H / 'PREREG.txt') if not DRY else 'dry'), n_trials=N_TRIALS, dry=DRY,
           code_sha256={'run_long_s49.py': sha(H / 'run_long_s49.py')},
           ref_sha256=({'longtool.py': sha(AG / 'long_tool' / 'longtool.py'), 'longlib.py': sha(AG / 'long_base_v3' / 'longlib.py')} if not DRY else 'dry'),
           cells_def={cid(n): dict(entry_ma=n) for n in MAS}, path_keys=KEYS, main_path=MAINP, segs=SEGS,
           annualization='CAGR＝245 日口徑（Π(1+r)^(245/天數)−1）；CAGR_cal＝日曆天口徑；段基底＝段首月前最後一個交易日（longlib.window）')
log('start', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'DRY' if DRY else 'FORMAL', f'{time.time()-t_all:.0f}s', rss(), 'MB')

# ================================================================ 驗收 A0、A0b、A1（跑任何非現行格之前）
acc = {'A0b_F_MA60_bitwise': acc_ma60}
B0 = {}
VERS = (('v3', 'strict'), ('v3', 'x2'), ('v2', 'strict'))
for ver, cost in VERS:
    r = run(version=ver, cost=cost)
    bf = base_file(ver, cost)
    B0[(ver, cost, 'B2')] = r
    acc[f'A0_{ver}_{cost}'] = dict(n_days=int(len(r.nav)), same_index=bool(bf.index.equals(r.nav.index)), equal_cents=eq_cents(r.nav, bf),
                                  max_abs_diff=float((bf - r.nav).abs().max()), final=float(r.nav.iloc[-1]), n_trades=int(len(r.trades)))
B0[('v3', 'strict', 'MASK')] = run(rule='MASK')
cols = [c for c in ('sig_date', 'ent_date', 'exit_date', 'code', 'shares', 'why', 'pnl') if c in B0[('v3', 'strict', 'B2')].trades.columns]
for ver, cost, rule in (('v3', 'strict', 'B2'), ('v3', 'x2', 'B2'), ('v2', 'strict', 'B2'), ('v3', 'strict', 'MASK')):
    r, st = run_cell(60, version=ver, cost=cost, rule=rule); b = B0[(ver, cost, rule)]
    o = dict(bitwise_vs_nohook=bool(np.array_equal(r.nav.to_numpy(), b.nav.to_numpy())),
             trades_equal=bool(len(r.trades) == len(b.trades) and r.trades[cols].reset_index(drop=True).equals(b.trades[cols].reset_index(drop=True))),
             signals_equal=bool([x['targets'] for x in r.signals] == [x['targets'] for x in b.signals]), selector_rows=st['rows'], selector_diff_rows=st['diff'])
    if rule == 'B2':
        bf = base_file(ver, cost)
        o.update(equal_cents_vs_base_file=eq_cents(r.nav, bf), max_abs_diff_vs_base_file=float((bf - r.nav).abs().max()))
    acc[f'A1_{ver}_{cost}_{rule}'] = o
    del r
ok0 = bool(acc_ma60 and all(acc[f'A0_{v}_{c}']['equal_cents'] and acc[f'A0_{v}_{c}']['same_index'] for v, c in VERS))
ok1 = bool(all(all(v for kk, v in acc[x].items() if kk in ('bitwise_vs_nohook', 'trades_equal', 'signals_equal', 'equal_cents_vs_base_file'))
               and acc[x]['selector_diff_rows'] == 0 and acc[x]['selector_rows'] > 0 for x in acc if x.startswith('A1_')))
acc['ok_A0_A1'] = bool(ok0 and ok1)
log('acceptance A0/A0b/A1 ok =', acc['ok_A0_A1'], f'{time.time()-t_all:.0f}s', rss(), 'MB')
log(json.dumps(acc, ensure_ascii=False, default=str))
if not acc['ok_A0_A1']:
    res['acceptance'] = acc
    (OUTDIR / 'acceptance_failed.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    raise SystemExit('驗收 A0／A0b／A1 失敗：停止、不跑非現行格、不報結果')
BASE_NAV = B0[('v3', 'strict', 'B2')].nav.copy()
IDX_NAV = BASE_NAV.index
E50 = bench_0050().reindex(IDX_NAV)
base_x2_nav = B0[('v3', 'x2', 'B2')].nav.copy()
del B0; gc.collect()
MISMATCH.update(rows=0, diff=0, runs=0)                          # 主迴圈重新累計（A1 已各自記錄）

# ================================================================ 6 格主迴圈（MA60 先跑）
PATHS, PATHS_X2, NAVS, MAIN, SENS_MAIN, X2MAIN, LISTS = {}, {}, {}, {}, {}, {}, {}
ORDER = [60] + [n for n in MAS if n != 60]
for n in ORDER:
    k = cid(n)
    PATHS[k] = {}; PATHS_X2[k] = {}; NAVS[k] = {}
    for s in SHIFTS:
        for cap in CAPS:
            pk = PKEY(cap, s)
            r, st = run_cell(n, shift=s, capital=cap)
            assert r.nav.index.equals(IDX_NAV)
            PATHS[k][pk] = pstats(r); NAVS[k][pk] = r.nav.to_numpy().copy()
            if pk == MAINP:
                LISTS[k] = list_stats(st)
                if not DRY:
                    rep = T.report(r, N_TRIALS, bench=BASE_NAV)
                else:
                    rep = LB.report(r.nav, N_TRIALS, bench=BASE_NAV)
                MAIN[k] = dict(train_valid={s_: {x: rep['train_valid'][s_][x] for x in ('CAGR', 'CAGR_cal', 'maxDD', 'sharpe', 'calmar', 'dsr', 'dd_peak', 'dd_trough', 'dd_recovered')}
                                            for s_ in rep['train_valid']},
                               seg={s_: {x: rep['seg'][s_][x] for x in ('CAGR', 'CAGR_cal', 'maxDD', 'sharpe', 'calmar', 'dsr')} for s_ in rep['seg']},
                               bears={b: rep['bears'][b]['mdd'] for b in BEAR_KEYS}, vs_current=rep['vs_bench'],
                               exit_reasons={str(a): int(b) for a, b in r.trades['why'].value_counts().items()},
                               engine={x: r.stats[x] for x in ('n_buy', 'blk_limup', 'blk_lot', 'blk_min', 'blk_cap', 'shrunk', 'sell_defer_limdn') if x in r.stats},
                               seg_start_nav={sg: float(r.nav.loc[LB._bounds(r.nav.index, *SEGS[sg])[0]]) for sg in ('train', 'valid', 'B_1507_1812')})
                del rep
            del r
            r, _ = run_cell(n, shift=s, capital=cap, cost='x2')
            PATHS_X2[k][pk] = pstats(r)
            if pk == MAINP:
                X2MAIN[k] = r.nav.to_numpy().copy()
            del r
    SENS_MAIN[k] = {}
    for ver, rule in (('v2', 'B2'), ('v3', 'MASK')):
        r, _ = run_cell(n, version=ver, rule=rule)
        SENS_MAIN[k][f'{ver}|strict|{rule}'] = pstats(r)
        del r
    gc.collect()
    log(k, 'done', f'{time.time()-t_all:.0f}s', rss(), 'MB')

# ================================================================ 驗收 A1（主迴圈累計）、A2、A3
p_base = paths20_nohook()
acc['A1_main_loop_selector_diff'] = dict(MISMATCH)
acc['A2_paths20_current_vs_nohook'] = dict(n=len(p_base['paths']), all_final_equal=bool(all(p_base['paths'][p]['final_nav'] == PATHS[CK][p]['final'] for p in KEYS)))
acc['A2b_main_current_eq_base'] = bool(np.array_equal(NAVS[CK][MAINP], BASE_NAV.to_numpy()) and np.array_equal(X2MAIN[CK], base_x2_nav.to_numpy()))
r = run()
acc['A3_restore_bitwise'] = bool(np.array_equal(r.nav.to_numpy(), BASE_NAV.to_numpy()))
del r
acc['ok'] = bool(acc['ok_A0_A1'] and MISMATCH['diff'] == 0 and MISMATCH['runs'] == 42 and acc['A2_paths20_current_vs_nohook']['all_final_equal']
                 and acc['A2b_main_current_eq_base'] and acc['A3_restore_bitwise'])
acc['noncurrent_paths_bitwise_eq_current'] = {k: int(sum(np.array_equal(NAVS[k][p], NAVS[CK][p]) for p in KEYS)) for k in ALLK if k != CK}
log('acceptance A1(main)/A2/A3 ok =', acc['ok'], json.dumps({x: acc[x] for x in ('A1_main_loop_selector_diff', 'A2_paths20_current_vs_nohook', 'A2b_main_current_eq_base',
                                                                               'A3_restore_bitwise', 'noncurrent_paths_bitwise_eq_current')}, ensure_ascii=False))
if not acc['ok']:
    res['acceptance'] = acc
    (OUTDIR / 'acceptance_failed.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    raise SystemExit('驗收 A1(主迴圈)／A2／A3 失敗：不寫 results.json')


# ================================================================ 彙總（PREREG 第六節）
def med_of(D, k, seg, f='CAGR'):
    return float(np.median([D[k][p][seg][f] for p in KEYS]))


VTXT = {True: '現行 60 日進場均線偏樂觀（被挑過）', False: '沒被挑過（不必因進場均線打折）'}
best = lambda r: '是' if r == 1 else ('前段' if r == 2 else '不是')


def family(D, seg, members=None, f='CAGR'):
    members = members or ALLK
    meds = {k: med_of(D, k, seg, f) for k in members}
    dds = {k: med_of(D, k, seg, 'maxDD') for k in members}
    fm = float(np.median(list(meds.values())))
    rank = int(1 + sum(meds[x] > meds[CK] for x in members)); rank_dd = int(1 + sum(dds[x] > dds[CK] for x in members))
    allp = np.array([D[k][p][seg][f] for k in members for p in KEYS])
    p3 = (meds[CK] - fm) * 100
    opt = bool(p3 >= 3)
    return dict(seg=seg, field=f, n=len(members), current_median=meds[CK], current_maxdd_median=dds[CK], current_rank=rank, current_rank_maxdd=rank_dd,
                family_median=fm, family_min=float(min(meds.values())), family_max=float(max(meds.values())), best=max(meds, key=meds.get), worst=min(meds, key=meds.get),
                all_paths_median=float(np.median(allp)), all_paths_p10=float(np.percentile(allp, 10)), n_all_paths=int(len(allp)),
                P3_pp=float(p3), boundary=bool(2.995 <= p3 < 3.005), optimistic=opt, verdict=VTXT[opt], is_best=best(rank),
                medians=meds, maxdd_medians=dds)


def combine(fam):
    a, b = fam['train']['optimistic'], fam['valid']['optimistic']
    if a == b:
        return f'{VTXT[a]}（訓練段與驗證段一致）'
    return f'兩段不一致（訓練：{VTXT[a]}；驗證：{VTXT[b]}）'


def seg_pair(D, k, seg):
    d = np.array([D[k][p][seg]['CAGR'] - D[CK][p][seg]['CAGR'] for p in KEYS]) * 100
    dd = np.array([D[k][p][seg]['maxDD'] - D[CK][p][seg]['maxDD'] for p in KEYS]) * 100
    npos, med = int((d > 1e-9).sum()), float(np.median(d))
    return dict(n_pos=npos, median_pp=med, maxdd_median_pp=float(np.median(dd)), n_dd_shallower=int((dd > 1e-9).sum()),
                label='好' if (npos >= 15 and med >= 2) else ('差' if (npos <= 5 and med <= -2) else '差不多'))


def vs_current(D):
    VS = {}
    for k in ALLK:
        if k == CK:
            continue
        o = {seg: seg_pair(D, k, seg) for seg in FSEGS}
        single = {}
        for seg, (s1, s2) in SUBS.items():
            lab = o[seg]['label']
            if lab == '好':
                single[seg] = '比現行好且兩段都正' if (o[s1]['median_pp'] > 0 and o[s2]['median_pp'] > 0) else '比現行好'
            else:
                single[seg] = {'差': '比現行差', '差不多': '差不多'}[lab]
        lt, lv = o['train']['label'], o['valid']['label']
        if lt == '好' and lv == '好':
            lab = '比現行好且兩段都正（長期）' if (o['V1_1901_2312']['median_pp'] > 0 and o['V2_2401_2610']['median_pp'] > 0) else '比現行好（兩段）'
        elif lt == '差' and lv == '差':
            lab = '比現行差（兩段）'
        else:
            lab = f'差不多／不一致（訓練{lt}、驗證{lv}）'
        o.update(single_seg=single, label=lab)
        VS[k] = o
    return VS


def neighbours(D, seg):
    d = {k: (med_of(D, CK, seg) - med_of(D, k, seg)) * 100 for k in NEIGH}
    return dict(current_minus_neighbour_pp=d, isolated_peak=bool(all(v >= 2 for v in d.values())))


FAM = {seg: family(PATHS, seg) for seg in FSEGS}
FAM['valid_cal'] = family(PATHS, 'valid', f='CAGR_cal')
FAM['full_cal'] = family(PATHS, 'full', f='CAGR_cal')
FAM5 = {seg: family(PATHS, seg, MA5) for seg in ('train', 'valid', 'full')}
verdict = combine(FAM)
use_family = bool(FAM['train']['optimistic'] or FAM['valid']['optimistic'])
expect = dict(rule='任一段偏樂觀 → 驗證段與全期改用家族 120 條中位數（附 P10）；否則現行 20 條中位數', use_family=use_family)
for seg in ('valid', 'full'):
    f = FAM[seg]
    expect[seg] = dict(value=f['all_paths_median'] if use_family else f['current_median'], family120_median=f['all_paths_median'], family120_p10=f['all_paths_p10'],
                       current_median=f['current_median'])
VS = vs_current(PATHS)
label_counts = Counter(VS[k]['label'] if not VS[k]['label'].startswith('差不多') else '差不多／不一致' for k in ALLK if k != CK)
NB = {seg: neighbours(PATHS, seg) for seg in ('train', 'valid', 'full')}

# 逐年
yr = {}
for y in YEARS:
    v = {k: float(np.median([PATHS[k][p]['yearly'][y] for p in KEYS])) for k in ALLK if y in PATHS[k][KEYS[0]]['yearly']}
    if CK in v:
        yr[str(y)] = dict(medians=v, current_rank=int(1 + sum(x > v[CK] for x in v.values())), current_minus_median_pp=(v[CK] - float(np.median(list(v.values())))) * 100)

CELLSUM = {}
for k in ALLK:
    CELLSUM[k] = dict(path_median={seg: med_of(PATHS, k, seg) for seg in FSEGS},
                      path_median_cal={seg: med_of(PATHS, k, seg, 'CAGR_cal') for seg in ('valid', 'full')},
                      path_p10={seg: float(np.percentile([PATHS[k][p][seg]['CAGR'] for p in KEYS], 10)) for seg in FSEGS},
                      path_min={seg: float(min(PATHS[k][p][seg]['CAGR'] for p in KEYS)) for seg in FSEGS},
                      path_max={seg: float(max(PATHS[k][p][seg]['CAGR'] for p in KEYS)) for seg in FSEGS},
                      maxdd_median={seg: med_of(PATHS, k, seg, 'maxDD') for seg in FSEGS},
                      maxdd_worst={seg: float(min(PATHS[k][p][seg]['maxDD'] for p in KEYS)) for seg in FSEGS},
                      bears_median={b: float(np.median([PATHS[k][p]['bears'][b] for p in KEYS])) for b in BEAR_KEYS},
                      main_path={seg: PATHS[k][MAINP][seg] for seg in FSEGS}, main_path_bears=PATHS[k][MAINP]['bears'], main_path_yearly=PATHS[k][MAINP]['yearly'],
                      main_path_counts={x: PATHS[k][MAINP][x] for x in ('final', 'n_trades', 'n_closed', 'n_buy', 'avg_npos', 'avg_hold_days')},
                      avg_npos_median=float(np.median([PATHS[k][p]['avg_npos'] for p in KEYS])),
                      n_closed_median=float(np.median([PATHS[k][p]['n_closed'] for p in KEYS])),
                      avg_hold_days_median=float(np.median([PATHS[k][p]['avg_hold_days'] for p in KEYS])),
                      lists_main=LISTS[k], main=MAIN[k], vs_current=VS.get(k),
                      costx2_path_median={seg: med_of(PATHS_X2, k, seg) for seg in ('train', 'valid', 'full')},
                      costx2_maxdd_median={seg: med_of(PATHS_X2, k, seg, 'maxDD') for seg in ('train', 'valid', 'full')},
                      costx2_main_path={seg: PATHS_X2[k][MAINP][seg] for seg in ('train', 'valid', 'full')}, sens_main=SENS_MAIN[k])

# 七段空頭
if not DRY:
    rep_cur = T.report(BASE_NAV, N_TRIALS, bench=E50)
else:
    rep_cur = LB.report(BASE_NAV, N_TRIALS, bench=E50)
bears_tab = dict(current_main={b: PATHS[CK][MAINP]['bears'][b] for b in BEAR_KEYS}, e0050={b: rep_cur['bench']['bears'][b]['mdd'] for b in BEAR_KEYS},
                 cell_20_median={k: CELLSUM[k]['bears_median'] for k in ALLK},
                 cell_main={k: PATHS[k][MAINP]['bears'] for k in ALLK},
                 family_median_of_cell_medians={b: float(np.median([CELLSUM[k]['bears_median'][b] for k in ALLK])) for b in BEAR_KEYS},
                 current_rank_shallow={b: int(1 + sum(CELLSUM[k]['bears_median'][b] > CELLSUM[CK]['bears_median'][b] for k in ALLK)) for b in BEAR_KEYS})
e50_stats = {seg: {x: LB.window(E50, a, b)[x] for x in ('CAGR', 'CAGR_cal', 'maxDD')} for seg, (a, b) in SEGS.items()}
main_report_current = dict(seg=rep_cur['seg'], train_valid=rep_cur['train_valid'], bears=rep_cur['bears'], yearly=rep_cur['yearly'], vs_0050=rep_cur['vs_bench'])
del rep_cur

# 成本 ×2（20 條）
FAMX2 = {seg: family(PATHS_X2, seg) for seg in ('train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812', 'C_1001_1812', 'V1_1901_2312', 'V2_2401_2610')}
VSX2 = vs_current(PATHS_X2)
SENS = dict(costx2_20paths=dict(families=FAMX2, verdict=combine(FAMX2), vs_current_labels={k: v['label'] for k, v in VSX2.items()},
                                vs_current_single={k: v['single_seg'] for k, v in VSX2.items()},
                                vs_current_pairs={k: {sg: VSX2[k][sg] for sg in ('train', 'valid')} for k in VSX2}))
SENS['data05_C_1001_1812'] = dict(verdict=FAM['C_1001_1812']['verdict'], P3_pp=FAM['C_1001_1812']['P3_pp'], rank=FAM['C_1001_1812']['current_rank'])


def main_path_family(get):
    o = {}
    for seg in ('train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812', 'C_1001_1812'):
        v = {k: get(k)[seg]['CAGR'] for k in ALLK}
        fm = float(np.median(list(v.values()))); p3 = (v[CK] - fm) * 100
        o[seg] = dict(current=v[CK], family_median=fm, p3_pp=p3, rank=int(1 + sum(x > v[CK] for x in v.values())), optimistic=bool(p3 >= 3), values=v)
    return o


for key in ('v2|strict|B2', 'v3|strict|MASK'):
    SENS[key + '（主路徑口徑）'] = main_path_family(lambda k: SENS_MAIN[k][key])
SENS['v3|strict|B2（主路徑口徑，對照用）'] = main_path_family(lambda k: PATHS[k][MAINP])
SENS['current_v2_eq_base_file_cents'] = acc['A0_v2_strict']['equal_cents']

# 原 S49 對照
om = orig_s49()
lv = {k: CELLSUM[k]['path_median_cal']['valid'] for k in ALLK}
lt = {k: CELLSUM[k]['path_median']['train'] for k in ALLK}
sp = lambda a, b: float(pd.Series(a).rank().corr(pd.Series(b).rank()))
rk = lambda d: pd.Series(d).rank(ascending=False, method='min')
orig_cmp = dict(spearman_orig_vs_long_valid_cal=sp(om, lv), spearman_orig_vs_long_train=sp(om, lt),
                cells={k: dict(orig_2019_median=om[k], orig_rank=int(rk(om)[k]), long_valid_cal_median=lv[k], long_valid_cal_rank=int(rk(lv)[k]),
                               long_train_median=lt[k], long_train_rank=int(rk(lt)[k])) for k in ALLK})

res.update(acceptance=acc, families=FAM, families_ma5_secondary=FAM5, verdict=verdict, expectation=expect, label_counts=dict(label_counts),
           neighbours=NB, yearly_family=yr, cells=CELLSUM, main_report_current=main_report_current, bears_table=bears_tab, e0050=e50_stats,
           sensitivity=SENS, orig_s49=orig_cmp, paths=PATHS, paths_x2=PATHS_X2, hook_warning_counts_total=dict(WARN), hook_warning_runs=WARN_RUNS, n_runs_counted=RUNS[0],
           n_runs_note='n_runs_counted＝經過 run() 計數的帳戶模擬次數；另 A2 的 paths20（正式跑在 longtool 內部 T.run 20 次）不經計數器')

# ================================================================ 寫檔
nmc = {'base_v3_nohook': BASE_NAV.to_numpy(), 'base_x2_nohook': base_x2_nav.to_numpy(), 'e0050': E50.to_numpy()}
nmc.update({f'{k}_v3_main': NAVS[k][MAINP] for k in ALLK})
nmc[f'{CK}_x2_main'] = X2MAIN[CK]
nm = pd.DataFrame(nmc, index=IDX_NAV)
nm.index.name = 'date'
nm.to_csv(OUTDIR / 'nav_main.csv.gz', float_format='%.6f')
fam_cols = {f'{k}|{p}': NAVS[k][p] for k in ALLK for p in KEYS}
fam_cols.update({f'{k}|x2|{MAINP}': X2MAIN[k] for k in ALLK})
nf = pd.DataFrame(fam_cols, index=IDX_NAV)
nf.index.name = 'date'
nf.to_csv(OUTDIR / 'navs_family.csv.gz', float_format='%.2f')
res['meta'] = dict(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss(), n_runs_counted=RUNS[0], nav_main_cols=list(nm.columns), navs_family_cols_n=int(nf.shape[1]),
                   finished=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=lambda x: x.item() if hasattr(x, 'item') else str(x)))
if DRY:
    log('（乾跑：以下判定字串與數字來自合成亂數，無意義）')
log('verdict:', verdict, '| train P3', round(FAM['train']['P3_pp'], 4), 'rank', FAM['train']['current_rank'], '| valid P3', round(FAM['valid']['P3_pp'], 4), 'rank', FAM['valid']['current_rank'])
log('labels:', json.dumps({k: VS[k]['label'] for k in VS}, ensure_ascii=False))
log('done', json.dumps(res['meta'], ensure_ascii=False))
LOGF.close()
