#!/usr/bin/env python3
"""LONG-S47 主程式（只跑一次）：S47「資金配置家族（衛星 {50,60,70,80,100}% × 每檔 ÷{8,10,12}，15 格＋S70_D10_CASH）」用 longtool（2008～2026 長期引擎，long_base_v3 口徑）重跑。
規格見 PREREG.txt（sha256 在 PREREG.sha256）；程式 sha256 在 CODE.sha256。results.json 已存在就拒跑。
  python3 -I -B run_long_s47.py          正式跑（輸出寫本資料夾）
  python3 -I -B run_long_s47.py --dry    乾跑（CHECKLIST A2c）：不載入真實面板、不讀任何淨值檔、base_daily、0050 或原題 results.json；
                                         面板、引擎、0050、基底、原題對照全部換成合成亂數，只測試彙總與寫檔；輸出寫 scratchpad/long_s47_dry/。
配置只用 longtool.run 的參數 sat_w／div／idle（不改引擎內部、不用掛勾）。"""
import sys, json, hashlib, time, gc, resource
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
AG = H.parent
DRY = '--dry' in sys.argv
OUTDIR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s47_dry') if DRY else H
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
from longtool import LB, K                                      # noqa: E402

t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
LOGF = open(OUTDIR / 'run_log.txt', 'w', encoding='utf-8')


def log(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True); LOGF.write(s + '\n'); LOGF.flush()


N_TRIALS = 4450 + 13                                            # trial_ledger 最新列 LONG-S45 累計 4,450 ＋ 本題 13 格（照原 S47 扣現行、S50_D10、S100_D10）
SATS = (0.5, 0.6, 0.7, 0.8, 1.0); DIVS = (8, 10, 12)
cid = lambda s, d: f'S{int(round(s * 100))}_D{d}'
CELLS = {cid(s, d): dict(sat_w=s, div=d, idle='e50') for s in SATS for d in DIVS}
FAMK = list(CELLS)                                              # 15 格主家族
CK = 'S70_D10'; CASH = 'S70_D10_CASH'
CELLS[CASH] = dict(sat_w=0.7, div=10, idle='cash')
ALLK = list(CELLS)                                              # 16 格
ORIG_CANDS = ['S70_D8', 'S80_D10', 'S100_D12']
ROW10 = [k for k in FAMK if k.endswith('_D10')]; COL70 = [k for k in FAMK if k.startswith('S70_')]
SHIFTS = list(K.SHIFTS); CAPS = list(K.CAPS)
assert SHIFTS == [0, 1, 2, 3] and [int(c) for c in CAPS] == [600000, 800000, 1000000, 1500000, 2000000]
PKEY = lambda cap, s: f'{int(cap / 1e4)}萬|+{s}'
KEYS = [PKEY(cap, s) for s in SHIFTS for cap in CAPS]
MAINP = PKEY(1e6, 0)
SEGS = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'full': ('2008-01', '2026-10'),
        'A_0801_1506': ('2008-01', '2015-06'), 'B_1507_1812': ('2015-07', '2018-12'), 'C_1001_1812': ('2010-01', '2018-12'),
        'V1_1901_2312': ('2019-01', '2023-12'), 'V2_2401_2610': ('2024-01', '2026-10')}
FSEGS = list(SEGS)
BEAR_KEYS = list(LB.BEARS)


def engine_kw(c):
    """格 → longtool.run 參數；÷10 一律 div=None（原引擎 sizing='W10'，同原題）。"""
    return dict(sat_w=c['sat_w'], div=(None if c['div'] == 10 else c['div']), idle=c['idle'])


# ================================================================ 引擎介面（正式＝longtool；乾跑＝合成）
if not DRY:
    P, U0 = T.panel()

    def run_engine(**kw):
        return T.run(**kw)

    def base_file(version, cost):
        return LB.load_base(version, cost)['navC']

    def bench_0050():
        return T.bench_nav(1e6)

    def paths20_nohook():
        return T.paths20()

    def orig_s47():
        o = json.loads((AG / 's47_allocation_family' / 'results.json').read_text())
        return ({k: float(o['cells'][k]['path_summary']['since2019_median']) for k in ALLK},
                {k: float(o['cells'][k]['path_summary']['calmar_median']) for k in ALLK})
else:
    _rng = np.random.default_rng(4747)
    _idx = pd.bdate_range('2007-01-02', '2026-10-22')
    _T, _N = len(_idx), 40
    _t0 = int(np.searchsorted(_idx.values, np.datetime64('2008-01-02')))
    _C = np.exp(_rng.normal(3.0, 0.8, (_T, _N)))
    P = SimpleNamespace(T=_T, N=_N, t0=_t0, IDX=_idx, COLS=np.array([f'S{i:03d}' for i in range(_N)]), C=_C, O=_C * 1.001,
                        AMT=np.exp(_rng.normal(16.5, 1.2, (_T, _N))))

    def _seed(*a):
        return int(hashlib.md5(repr(a).encode()).hexdigest()[:8], 16)

    def _fake_nav(capital, seed, drift=0.0007):
        r = np.random.default_rng(seed)
        idx = P.IDX[P.t0:]
        return pd.Series(capital * np.cumprod(1 + r.normal(drift, 0.015, len(idx))), index=idx)

    def _fake_trades(seed, n=40):
        r = np.random.default_rng(seed + 1)
        e = r.integers(P.t0 + 70, P.T - 30, n); j = r.integers(0, P.N, n)
        return pd.DataFrame(dict(ent_t=e, j=j, shares=r.integers(1, 30, n) * 1000, why=['E0'] * (n - 2) + ['open_end'] * 2, pnl=r.normal(0, 5e4, n),
                                 ret=r.normal(0, 0.1, n), code=[str(P.COLS[x]) for x in j], ent_date=[str(P.IDX[x].date()) for x in e]))

    def run_engine(version='v3', cost='strict', rule='B2', shift=0, capital=1e6, sat_w=0.7, div=None, idle='e50', **kw):
        sd = _seed(version, cost, rule, shift, capital, sat_w, 10 if div is None else div, idle)
        nav = _fake_nav(capital, sd)
        tr = _fake_trades(sd)
        r = np.random.default_rng(sd + 2)
        sig = [dict(month=f'{y}-{m:02d}', sig_date=f'{y}-{m:02d}-12', targets=' '.join(['S001', 'S002'][:(y + m) % 3])) for y in range(2008, 2027) for m in range(1, 13)
               if f'{y}-{m:02d}-12' <= '2026-10-12']
        daily = pd.DataFrame({'navC': nav, 'stockfrac': r.uniform(0.2, 0.6, len(nav)), 'B': nav * (1 - sat_w), 'npos': r.integers(0, 10, len(nav)).astype(float)},
                             index=nav.index)
        return SimpleNamespace(nav=nav.rename(f'LT_{version}_{cost}'), trades=tr.drop(columns=['j']), trades_j=tr, daily=daily,
                               stats=dict(n_buy=40, blk_limup=1, blk_lot=2, blk_min=0, blk_cap=1, shrunk=0, sell_defer_limdn=0, rb_up=3, rb_down=4, e50_orders=50),
                               hook_warning_counts={}, hook_warnings=[], signals=sig,
                               meta=dict(version=version, cost=cost, rule=rule, shift=shift, capital=capital, engine_sha='dry'))

    def base_file(version, cost):
        return run_engine(version=version, cost=cost).nav

    def bench_0050():
        return _fake_nav(1e6, 99, 0.0004)

    def paths20_nohook():
        return dict(paths={PKEY(cap, s): dict(final_nav=float(run_engine(shift=s, capital=cap).nav.iloc[-1])) for s in SHIFTS for cap in CAPS})

    def orig_s47():
        r = np.random.default_rng(7)
        return {k: float(r.normal(0.45, 0.03)) for k in ALLK}, {k: float(r.normal(1.35, 0.05)) for k in ALLK}

WARN = Counter(); RUNS = [0]; WARN_RUNS = []


def run(**kw):
    r = run_engine(**kw)
    RUNS[0] += 1
    if r.hook_warning_counts:
        WARN.update(r.hook_warning_counts); WARN_RUNS.append(dict(run=RUNS[0], counts=dict(r.hook_warning_counts)))
    return r


def longest_lag(nav, bench):
    """原 s47lib.longest_lag 的重寫：rel＝淨值 ÷ 0050（同起點），rel 低於先前最高點的最長連續交易日數（期末未收復也算）。回傳 (天數, 起日, 止日)。"""
    rel = (nav / bench.reindex(nav.index)).dropna()
    uw = (rel < rel.cummax() * (1 - 1e-12)).to_numpy()
    best = (0, None, None); i = 0; n = len(uw)
    while i < n:
        if uw[i]:
            j = i
            while j + 1 < n and uw[j + 1]:
                j += 1
            if j - i + 1 > best[0]:
                best = (j - i + 1, str(rel.index[i - 1 if i > 0 else i].date()), str(rel.index[j].date()))
            i = j + 1
        else:
            i += 1
    return best


def seg_slice(s, a, b):
    d0, _, w1 = LB._bounds(s.index, a, b)
    return s.loc[d0:w1]


def pstats(r):
    nav = r.nav; o = {}
    full_mdd = LB.window(nav, *SEGS['full'])['maxDD']
    for sg, (a, b) in SEGS.items():
        w = LB.window(nav, a, b)
        o[sg] = dict(CAGR=w['CAGR'], CAGR_cal=w['CAGR_cal'], maxDD=w['maxDD'], calmar=w['calmar'],
                     calmar_fullmdd=float(w['CAGR'] / abs(full_mdd)) if full_mdd < 0 else float('nan'))
        if sg in ('train', 'valid'):
            o[sg]['lag_days'] = int(longest_lag(seg_slice(nav, a, b), seg_slice(E50, a, b))[0])
    o['bears'] = {k: v['mdd'] for k, v in LB.bears(nav).items()}
    lg = longest_lag(nav, E50)
    tr = r.trades
    o.update(lag_full=dict(days=int(lg[0]), start=lg[1], end=lg[2]), final=float(nav.iloc[-1]), n_trades=int(len(tr)),
             n_closed=int((tr['why'] != 'open_end').sum()) if len(tr) else 0, avg_npos=float(r.daily['npos'].mean()), n_buy=int(r.stats.get('n_buy', 0)))
    return o


def yearly(nav):
    return {int(y): float(v) for y, v in LB.yearly(nav).items()}


def top5_share(r):
    tr = r.trades
    c = tr[tr['why'] != 'open_end']
    gain = float(r.nav.iloc[-1] - r.nav.iloc[0])
    return float(c['pnl'].nlargest(5).sum() / gain) if len(c) and gain > 0 else float('nan')


def stock_stats(r):
    """主路徑股票層級統計（描述）。"""
    tr = r.trades; x = tr[tr['why'] != 'open_end']
    d = r.daily; nav = d['navC']; sf = d['stockfrac']
    lj = r.trades_j
    first = P.IDX[int(lj['ent_t'].min())] if len(lj) else nav.index[0]
    m = sf.index >= first
    idle = ((1 - sf) - d['B'] / nav)
    o = dict(n_closed=int(len(x)), win_rate=float((x['ret'] > 0).mean()) if len(x) else float('nan'), mean_ret=float(x['ret'].mean()) if len(x) else float('nan'),
             avg_npos=float(d['npos'].mean()), stockfrac_mean=float(sf[m].mean()), sat_idle_frac_mean=float(idle[m].mean()), top5_share=top5_share(r),
             engine={k: r.stats[k] for k in ('n_buy', 'blk_limup', 'blk_lot', 'blk_min', 'blk_cap', 'shrunk', 'sell_defer_limdn', 'rb_up', 'rb_down', 'e50_orders') if k in r.stats})
    for sg in ('train', 'valid'):
        a, b = SEGS[sg]; mm = (sf.index >= max(first, pd.Timestamp(a + '-01'))) & (sf.index <= pd.Period(b, 'M').to_timestamp(how='end'))
        o[f'{sg}_stockfrac_mean'] = float(sf[mm].mean()); o[f'{sg}_sat_idle_frac_mean'] = float(idle[mm].mean()); o[f'{sg}_avg_npos'] = float(d['npos'][mm].mean())
    # 容量描述：單筆 ÷ 進場日成交金額
    if len(lj):
        e = lj['ent_t'].to_numpy().astype(int); j = lj['j'].to_numpy().astype(int)
        part = lj['shares'].to_numpy() * P.O[e, j] / P.AMT[e, j]
        ed = pd.DatetimeIndex(P.IDX[e])
        cap = {}
        for sg, msk in (('train', ed < '2019-01-01'), ('valid', ed >= '2019-01-01'), ('full', np.ones(len(e), bool))):
            p = part[msk]; p = p[np.isfinite(p)]
            cap[sg] = dict(n=int(len(p)), p50=float(np.median(p)) if len(p) else float('nan'), gt5pct=float((p > 0.05).mean()) if len(p) else float('nan'))
        o['participation_day'] = cap
    o['seg_start_nav'] = {sg: float(seg_slice(nav, *SEGS[sg]).iloc[0]) for sg in ('train', 'valid')}
    return o


def eq_cents(a, b):
    return bool(a.index.equals(b.index)) and int((a.round(2).to_numpy() != b.round(2).to_numpy()).sum()) == 0


res = dict(PREREG_sha256=(sha(H / 'PREREG.txt') if not DRY else 'dry'), n_trials=N_TRIALS, dry=DRY,
           code_sha256={'run_long_s47.py': sha(H / 'run_long_s47.py')},
           ref_sha256={'longtool.py': sha(AG / 'long_tool' / 'longtool.py'), 'longlib.py': sha(AG / 'long_base_v3' / 'longlib.py')},
           cells_def=CELLS, path_keys=KEYS, main_path=MAINP, segs=SEGS,
           annualization='CAGR＝245 日口徑（Π(1+r)^(245/天數)−1）；CAGR_cal＝日曆天口徑；calmar＝段 CAGR(245) ÷ |段 MDD|；calmar_fullmdd＝段 CAGR ÷ |全期 MDD|（次要）')
log('start', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'DRY' if DRY else 'FORMAL', f'{time.time()-t_all:.0f}s', rss(), 'MB')

# ================================================================ 驗收 A0～A2（跑任何非現行格之前）
acc = {}
B0 = {}
VERS = (('v3', 'strict'), ('v3', 'x2'), ('v2', 'strict'))
for ver, cost in VERS:
    r = run(version=ver, cost=cost)
    bf = base_file(ver, cost)
    B0[(ver, cost)] = r
    acc[f'A0_{ver}_{cost}'] = dict(n_days=int(len(r.nav)), same_index=bool(bf.index.equals(r.nav.index)), equal_cents=eq_cents(r.nav, bf),
                                  max_abs_diff=float((bf - r.nav).abs().max()), final=float(r.nav.iloc[-1]), n_trades=int(len(r.trades)))
cols = [c for c in ('sig_date', 'ent_date', 'exit_date', 'code', 'shares', 'why', 'pnl') if c in B0[('v3', 'strict')].trades.columns]
for ver, cost in VERS:
    r = run(version=ver, cost=cost, sat_w=0.7, div=10, idle='e50'); b = B0[(ver, cost)]; bf = base_file(ver, cost)
    acc[f'A1_{ver}_{cost}'] = dict(bitwise_vs_A0=bool(np.array_equal(r.nav.to_numpy(), b.nav.to_numpy())), equal_cents_vs_base_file=eq_cents(r.nav, bf),
                                  max_abs_diff_vs_base_file=float((bf - r.nav).abs().max()),
                                  trades_equal=bool(len(r.trades) == len(b.trades) and r.trades[cols].reset_index(drop=True).equals(b.trades[cols].reset_index(drop=True))),
                                  signals_equal=bool([x['targets'] for x in r.signals] == [x['targets'] for x in b.signals]))
    del r
ok01 = bool(all(acc[f'A0_{v}_{c}']['equal_cents'] and acc[f'A0_{v}_{c}']['same_index'] for v, c in VERS)
            and all(all(acc[f'A1_{v}_{c}'][x] for x in ('bitwise_vs_A0', 'equal_cents_vs_base_file', 'trades_equal', 'signals_equal')) for v, c in VERS))
if ok01:
    ra = run(sat_w=0.5, div=10); rb = run(sat_w=0.5, div=None)
    acc['A2_S50_D10_div10_eq_None'] = bool(np.array_equal(ra.nav.to_numpy(), rb.nav.to_numpy()) and ra.trades[cols].reset_index(drop=True).equals(rb.trades[cols].reset_index(drop=True)))
    del ra, rb
else:
    acc['A2_S50_D10_div10_eq_None'] = None
acc['ok_A0_A2'] = bool(ok01 and acc['A2_S50_D10_div10_eq_None'])
log('acceptance A0～A2 ok =', acc['ok_A0_A2'], f'{time.time()-t_all:.0f}s', rss(), 'MB')
log(json.dumps(acc, ensure_ascii=False, default=str))
if not acc['ok_A0_A2']:
    res['acceptance'] = acc
    (OUTDIR / 'acceptance_failed.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    raise SystemExit('驗收 A0～A2 失敗：停止、不跑非現行格、不報結果')
BASE_NAV = B0[('v3', 'strict')].nav.copy()
IDX_NAV = BASE_NAV.index
E50 = bench_0050().reindex(IDX_NAV)
base_x2_nav = B0[('v3', 'x2')].nav.copy()
del B0; gc.collect()

# ================================================================ 16 格主迴圈
PATHS, PATHS_X2, NAVS, MAIN, SENS_MAIN, X2MAIN = {}, {}, {}, {}, {}, {}
for k in ALLK:
    kw = engine_kw(CELLS[k])
    PATHS[k] = {}; PATHS_X2[k] = {}; NAVS[k] = {}
    for s in SHIFTS:
        for cap in CAPS:
            pk = PKEY(cap, s)
            r = run(shift=s, capital=cap, **kw)
            assert r.nav.index.equals(IDX_NAV)
            PATHS[k][pk] = pstats(r); NAVS[k][pk] = r.nav.to_numpy().copy()
            if pk == MAINP:
                rep = T.report(r, N_TRIALS, bench=BASE_NAV)
                MAIN[k] = dict(train_valid={s_: {x: rep['train_valid'][s_][x] for x in ('CAGR', 'CAGR_cal', 'maxDD', 'sharpe', 'calmar', 'dsr', 'dd_peak', 'dd_trough', 'dd_recovered')}
                                            for s_ in rep['train_valid']},
                               seg={s_: {x: rep['seg'][s_][x] for x in ('CAGR', 'CAGR_cal', 'maxDD', 'sharpe', 'calmar', 'dsr')} for s_ in rep['seg']},
                               bears={b: rep['bears'][b]['mdd'] for b in BEAR_KEYS}, yearly=yearly(r.nav), vs_current=rep['vs_bench'],
                               stock=stock_stats(r))
                del rep
            del r
            r = run(shift=s, capital=cap, cost='x2', **kw)
            PATHS_X2[k][pk] = pstats(r)
            if pk == MAINP:
                X2MAIN[k] = r.nav.to_numpy().copy()
            del r
    SENS_MAIN[k] = {}
    for ver, rule in (('v2', 'B2'), ('v3', 'MASK')):
        r = run(version=ver, rule=rule, **kw)
        SENS_MAIN[k][f'{ver}|strict|{rule}'] = pstats(r)
        del r
    gc.collect()
    log(k, 'done', f'{time.time()-t_all:.0f}s', rss(), 'MB')

# ================================================================ 驗收 A3、A4
p_base = paths20_nohook()
acc['A3_paths20_current_vs_nohook'] = dict(n=len(p_base['paths']), all_final_equal=bool(all(p_base['paths'][p]['final_nav'] == PATHS[CK][p]['final'] for p in KEYS)))
r = run()
acc['A4_restore_bitwise'] = bool(np.array_equal(r.nav.to_numpy(), BASE_NAV.to_numpy()))
acc['A4b_main_loop_current_eq_base'] = bool(np.array_equal(NAVS[CK][MAINP], BASE_NAV.to_numpy()) and np.array_equal(X2MAIN[CK], base_x2_nav.to_numpy()))
del r
acc['ok'] = bool(acc['ok_A0_A2'] and acc['A3_paths20_current_vs_nohook']['all_final_equal'] and acc['A4_restore_bitwise'] and acc['A4b_main_loop_current_eq_base'])
log('acceptance A3／A4 ok =', acc['ok'], json.dumps({x: acc[x] for x in ('A3_paths20_current_vs_nohook', 'A4_restore_bitwise', 'A4b_main_loop_current_eq_base')}, ensure_ascii=False))
if not acc['ok']:
    res['acceptance'] = acc
    (OUTDIR / 'acceptance_failed.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    raise SystemExit('驗收 A3／A4 失敗：不寫 results.json')


# ================================================================ 彙總（PREREG 第六節）
def med_of(D, k, seg, f='CAGR'):
    return float(np.median([D[k][p][seg][f] for p in KEYS]))


VTXT = {'a': '沒被挑過（不必因配置打折）',
        'b': '現行報酬高是承擔較多風險換來的（風險偏好），不算挑過；報酬預期不因配置打折，但必須和回撤一起報',
        'c': '現行配置偏樂觀'}
best = lambda r: '是' if r == 1 else ('前段' if r <= 4 else '不是')


def family(D, seg, f='CAGR'):
    meds = {k: med_of(D, k, seg, f) for k in FAMK}
    dds = {k: med_of(D, k, seg, 'maxDD') for k in FAMK}
    cals = {k: med_of(D, k, seg, 'calmar') for k in FAMK}
    calf = {k: med_of(D, k, seg, 'calmar_fullmdd') for k in FAMK}
    fm, fc = float(np.median(list(meds.values()))), float(np.median(list(cals.values())))
    rank = lambda d, sub=None: int(1 + sum(d[x] > d[CK] for x in (sub or FAMK)))
    allp = np.array([D[k][p][seg][f] for k in FAMK for p in KEYS])
    alld = np.array([D[k][p][seg]['maxDD'] for k in FAMK for p in KEYS])
    p3 = (meds[CK] - fm) * 100
    p3c = cals[CK] - fc
    p3c_rel = p3c / fc if fc > 0 else float('nan')
    opt_r = p3 >= 3
    if fc > 0:
        opt_c = p3c_rel >= 0.10
        vc = '風險調整後偏樂觀' if opt_c else '風險調整後沒被挑過'
    else:
        opt_c = False
        vc = '無法判（Calmar 非正）'
    code = 'c' if opt_c else ('b' if opt_r else 'a')
    r_ret, r_dd, r_cal = rank(meds), rank(dds), rank(cals)
    return dict(seg=seg, field=f, n=len(FAMK), current_median=meds[CK], current_calmar=cals[CK], current_maxdd_median=dds[CK],
                current_rank_return=r_ret, current_rank_maxdd=r_dd, current_rank_calmar=r_cal,
                sub_rank=dict(row_D10_return=rank(meds, ROW10), row_D10_calmar=rank(cals, ROW10), col_S70_return=rank(meds, COL70), col_S70_calmar=rank(cals, COL70)),
                family_median=fm, family_min=float(min(meds.values())), family_max=float(max(meds.values())),
                best=max(meds, key=meds.get), worst=min(meds, key=meds.get), best_calmar=max(cals, key=cals.get),
                family_calmar_median=fc, family_calmar_fullmdd_median=float(np.median(list(calf.values()))), current_calmar_fullmdd=calf[CK],
                all_paths_median=float(np.median(allp)), all_paths_p10=float(np.percentile(allp, 10)),
                all_paths_maxdd_median=float(np.median(alld)), all_paths_maxdd_deepest10=float(np.percentile(alld, 10)), n_all_paths=int(len(allp)),
                P3_pp=float(p3), P3_calmar=float(p3c), P3_calmar_rel=float(p3c_rel),
                boundary_return=bool(2.995 <= p3 < 3.005), boundary_calmar=bool(fc > 0 and 0.0995 <= p3c_rel < 0.1005),
                verdict_return='報酬口徑偏樂觀' if opt_r else '報酬口徑沒被挑過', verdict_calmar=vc, verdict_code=code, verdict=VTXT[code],
                is_best_return=best(r_ret), is_best_calmar=best(r_cal), medians=meds, maxdd_medians=dds, calmar_medians=cals)


def combine(fam):
    ct, cv = fam['train']['verdict_code'], fam['valid']['verdict_code']
    if ct == cv:
        return f'{VTXT[ct]}（訓練段與驗證段一致）'
    return f'兩段不一致（訓練：{VTXT[ct]}；驗證：{VTXT[cv]}）'


def seg_pair(D, k, seg):
    d = np.array([D[k][p][seg]['CAGR'] - D[CK][p][seg]['CAGR'] for p in KEYS]) * 100
    dd = np.array([D[k][p][seg]['maxDD'] - D[CK][p][seg]['maxDD'] for p in KEYS]) * 100
    dc = np.array([D[k][p][seg]['calmar'] - D[CK][p][seg]['calmar'] for p in KEYS])
    npos, med = int((d > 1e-9).sum()), float(np.median(d))
    ncp, mc = int((dc > 0).sum()), float(np.median(dc))
    o = dict(n_pos=npos, median_pp=med, maxdd_median_pp=float(np.median(dd)), n_dd_shallower=int((dd > 1e-9).sum()), calmar_n_pos=ncp, calmar_median=mc,
             label='好' if (npos >= 15 and med >= 2) else ('差' if (npos <= 5 and med <= -2) else '差不多'),
             risk_label='較好' if (ncp >= 15 and mc >= 0.10) else ('較差' if (ncp <= 5 and mc <= -0.10) else '差不多'))
    if 'lag_days' in D[k][KEYS[0]][seg]:
        o['lag_days_median_diff'] = float(np.median([D[k][p][seg]['lag_days'] - D[CK][p][seg]['lag_days'] for p in KEYS]))
    return o


def single_seg(o, seg, s1, s2):
    """原題原句（單段）：好＋兩子段都 > 0 →穩定地比較好…；改進候選同原句。"""
    x = o[seg]; lab = {'好': '比現行好', '差': '比現行差', '差不多': '差不多'}[x['label']]
    if lab == '比現行好':
        v1, v2 = o[s1]['median_pp'] > 0, o[s2]['median_pp'] > 0
        lab = '穩定地比較好' if (v1 and v2) else '比現行好但只靠一段'
    rl = {'較好': '風險調整後較好', '較差': '風險調整後較差', '差不多': '風險調整後差不多'}[x['risk_label']]
    note = '報酬較高但回撤較深（風險換報酬），不算改進' if (lab in ('穩定地比較好', '比現行好但只靠一段') and x['maxdd_median_pp'] <= -2) else ''
    cand = bool(lab == '穩定地比較好' and x['risk_label'] != '較差' and x['maxdd_median_pp'] > -2)
    return dict(label=lab, risk_label=rl, risk_note=note, improvement_candidate=cand)


def vs_current(D):
    VS = {}
    for k in ALLK:
        if k == CK:
            continue
        o = {seg: seg_pair(D, k, seg) for seg in FSEGS}
        lt, lv = o['train']['label'], o['valid']['label']
        if lt == '好' and lv == '好':
            v1, v2 = o['V1_1901_2312']['median_pp'] > 0, o['V2_2401_2610']['median_pp'] > 0
            lab = '穩定地比較好' if (v1 and v2) else ('比現行好但只靠一段' if (v1 or v2) else '比現行好（兩段都達標；驗證子段都 ≤ 0）')
        elif lt == '差' and lv == '差':
            lab = '比現行差（兩段都達標）'
        else:
            lab = f'差不多／不一致（訓練{lt}、驗證{lv}）'
        rt, rv = o['train']['risk_label'], o['valid']['risk_label']
        rl = '風險調整後較好（兩段）' if (rt == rv == '較好') else ('風險調整後較差（兩段）' if (rt == rv == '較差') else f'風險調整後差不多／不一致（訓練{rt}、驗證{rv}）')
        better = lab.startswith('比現行好') or lab in ('穩定地比較好',)
        note = '報酬較高但回撤較深（風險換報酬），不算改進' if (better and min(o['train']['maxdd_median_pp'], o['valid']['maxdd_median_pp']) <= -2) else ''
        cand = bool(lab == '穩定地比較好' and rt != '較差' and rv != '較差' and o['train']['maxdd_median_pp'] > -2 and o['valid']['maxdd_median_pp'] > -2)
        o.update(label=lab, risk_label=rl, risk_note=note, improvement_candidate=cand,
                 single_valid=single_seg(o, 'valid', 'V1_1901_2312', 'V2_2401_2610'), single_train=single_seg(o, 'train', 'A_0801_1506', 'B_1507_1812'))
        VS[k] = o
    return VS


FAM = {seg: family(PATHS, seg) for seg in FSEGS}
FAM['valid_cal'] = family(PATHS, 'valid', 'CAGR_cal')
FAM['full_cal'] = family(PATHS, 'full', 'CAGR_cal')
verdict = combine(FAM)
use_family = 'c' in (FAM['train']['verdict_code'], FAM['valid']['verdict_code'])
expect = dict(rule='任一段 (c) → 家族 300 條中位數（附 P10）與 300 條 MDD 中位數（附最深 10%）；否則現行 20 條中位數（(b) 時與回撤一起報）', use_family=use_family)
for seg in ('valid', 'full'):
    f = FAM[seg]
    expect[seg] = dict(value=f['all_paths_median'] if use_family else f['current_median'], maxdd=f['all_paths_maxdd_median'] if use_family else f['current_maxdd_median'],
                       family300_median=f['all_paths_median'], family300_p10=f['all_paths_p10'], family300_maxdd_median=f['all_paths_maxdd_median'],
                       family300_maxdd_deepest10=f['all_paths_maxdd_deepest10'], current_median=f['current_median'], current_maxdd_median=f['current_maxdd_median'])
VS = vs_current(PATHS)
cands = [k for k in FAMK if k != CK and VS[k]['improvement_candidate']]
cands_single_valid = [k for k in FAMK if k != CK and VS[k]['single_valid']['improvement_candidate']]
cands_single_train = [k for k in FAMK if k != CK and VS[k]['single_train']['improvement_candidate']]
cashv = VS[CASH]
idle_verdict = '空位買 0050 不是較好的選擇' if cashv['label'].startswith('比現行好') or cashv['label'] == '穩定地比較好' else '空位買 0050 沒有吃虧'
idle_single = {sg: ('空位買 0050 不是較好的選擇' if cashv[f'single_{sg}']['label'] in ('穩定地比較好', '比現行好但只靠一段') else '空位買 0050 沒有吃虧') for sg in ('train', 'valid')}
label_counts = Counter(VS[k]['label'] if not VS[k]['label'].startswith('差不多') else '差不多／不一致' for k in FAMK if k != CK)

CELLSUM = {}
for k in ALLK:
    c = CELLS[k]
    CELLSUM[k] = dict(sat_w=c['sat_w'], div=c['div'], idle=c['idle'],
                      path_median={seg: med_of(PATHS, k, seg) for seg in FSEGS},
                      path_median_cal={seg: med_of(PATHS, k, seg, 'CAGR_cal') for seg in ('valid', 'full')},
                      path_p10={seg: float(np.percentile([PATHS[k][p][seg]['CAGR'] for p in KEYS], 10)) for seg in FSEGS},
                      path_min={seg: float(min(PATHS[k][p][seg]['CAGR'] for p in KEYS)) for seg in FSEGS},
                      path_max={seg: float(max(PATHS[k][p][seg]['CAGR'] for p in KEYS)) for seg in FSEGS},
                      maxdd_median={seg: med_of(PATHS, k, seg, 'maxDD') for seg in FSEGS},
                      maxdd_worst={seg: float(min(PATHS[k][p][seg]['maxDD'] for p in KEYS)) for seg in FSEGS},
                      calmar_median={seg: med_of(PATHS, k, seg, 'calmar') for seg in FSEGS},
                      calmar_fullmdd_median={seg: med_of(PATHS, k, seg, 'calmar_fullmdd') for seg in FSEGS},
                      lag_days_median=dict(full=float(np.median([PATHS[k][p]['lag_full']['days'] for p in KEYS])),
                                           train=float(np.median([PATHS[k][p]['train']['lag_days'] for p in KEYS])),
                                           valid=float(np.median([PATHS[k][p]['valid']['lag_days'] for p in KEYS]))),
                      bears_median={b: float(np.median([PATHS[k][p]['bears'][b] for p in KEYS])) for b in BEAR_KEYS},
                      main_path={seg: PATHS[k][MAINP][seg] for seg in FSEGS}, main_path_bears=PATHS[k][MAINP]['bears'], main_path_lag_full=PATHS[k][MAINP]['lag_full'],
                      avg_npos_median=float(np.median([PATHS[k][p]['avg_npos'] for p in KEYS])),
                      n_closed_median=float(np.median([PATHS[k][p]['n_closed'] for p in KEYS])),
                      main=MAIN[k], vs_current=VS.get(k),
                      costx2_path_median={seg: med_of(PATHS_X2, k, seg) for seg in ('train', 'valid', 'full')},
                      costx2_main_path={seg: PATHS_X2[k][MAINP][seg] for seg in ('train', 'valid', 'full')}, sens_main=SENS_MAIN[k])

# 七段空頭
rep_cur = T.report(BASE_NAV, N_TRIALS, bench=E50)
bears_tab = dict(current_main={b: PATHS[CK][MAINP]['bears'][b] for b in BEAR_KEYS}, e0050={b: rep_cur['bench']['bears'][b]['mdd'] for b in BEAR_KEYS},
                 current_20_median=CELLSUM[CK]['bears_median'],
                 family_median_of_cell_medians={b: float(np.median([CELLSUM[k]['bears_median'][b] for k in FAMK])) for b in BEAR_KEYS},
                 family_main_path_median={b: float(np.median([PATHS[k][MAINP]['bears'][b] for k in FAMK])) for b in BEAR_KEYS},
                 family_300_median={b: float(np.median([PATHS[k][p]['bears'][b] for k in FAMK for p in KEYS])) for b in BEAR_KEYS},
                 current_rank_shallow={b: int(1 + sum(CELLSUM[k]['bears_median'][b] > CELLSUM[CK]['bears_median'][b] for k in FAMK)) for b in BEAR_KEYS},
                 cash_20_median=CELLSUM[CASH]['bears_median'])
e50_stats = {seg: {x: LB.window(E50, a, b)[x] for x in ('CAGR', 'CAGR_cal', 'maxDD', 'calmar')} for seg, (a, b) in SEGS.items()}
main_report_current = dict(seg=rep_cur['seg'], train_valid=rep_cur['train_valid'], bears=rep_cur['bears'], yearly=rep_cur['yearly'], vs_0050=rep_cur['vs_bench'])
del rep_cur

# 原改進候選與留現金專表
cand_tab = {k: dict(vs_current={x: VS[k][x] for x in ('label', 'risk_label', 'risk_note', 'improvement_candidate', 'single_valid', 'single_train')},
                    seg_pairs={sg: VS[k][sg] for sg in FSEGS}, path_median=CELLSUM[k]['path_median'], maxdd_median=CELLSUM[k]['maxdd_median'],
                    calmar_median=CELLSUM[k]['calmar_median'], bears_median=CELLSUM[k]['bears_median'], lag_days_median=CELLSUM[k]['lag_days_median'],
                    participation_day=MAIN[k]['stock'].get('participation_day'), engine=MAIN[k]['stock']['engine'])
            for k in ORIG_CANDS + [CASH]}

# 成本 ×2（20 條）
FAMX2 = {seg: family(PATHS_X2, seg) for seg in ('train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812', 'C_1001_1812')}
VSX2 = vs_current(PATHS_X2)
SENS = dict(costx2_20paths=dict(families=FAMX2, verdict=combine(FAMX2), vs_current_labels={k: v['label'] for k, v in VSX2.items()},
                                improvement_candidates=[k for k in FAMK if k != CK and VSX2[k]['improvement_candidate']],
                                idle_label=VSX2[CASH]['label']))
SENS['data05_C_1001_1812'] = dict(verdict_code=FAM['C_1001_1812']['verdict_code'], verdict=FAM['C_1001_1812']['verdict'], P3_pp=FAM['C_1001_1812']['P3_pp'],
                                  P3_calmar_rel=FAM['C_1001_1812']['P3_calmar_rel'], rank=FAM['C_1001_1812']['current_rank_return'])


def main_path_family(get):
    o = {}
    for seg in ('train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812', 'C_1001_1812'):
        v = {k: get(k)[seg]['CAGR'] for k in FAMK}; cm = {k: get(k)[seg]['calmar'] for k in FAMK}
        fm, fc = float(np.median(list(v.values()))), float(np.median(list(cm.values())))
        p3, rel = (v[CK] - fm) * 100, ((cm[CK] - fc) / fc if fc > 0 else float('nan'))
        o[seg] = dict(current=v[CK], family_median=fm, p3_pp=p3, rank=int(1 + sum(x > v[CK] for x in v.values())),
                      calmar_current=cm[CK], calmar_family_median=fc, calmar_rel=rel, calmar_rank=int(1 + sum(x > cm[CK] for x in cm.values())),
                      verdict_code='c' if (fc > 0 and rel >= 0.10) else ('b' if p3 >= 3 else 'a'))
    return o


for key in ('v2|strict|B2', 'v3|strict|MASK'):
    SENS[key + '（主路徑口徑）'] = main_path_family(lambda k: SENS_MAIN[k][key])
SENS['v3|strict|B2（主路徑口徑，對照用）'] = main_path_family(lambda k: PATHS[k][MAINP])
SENS['current_v2_eq_base_file_cents'] = acc['A0_v2_strict']['equal_cents']

# 邊際平均（20 條中位數）
marg = {seg: dict(by_sat={int(s * 100): float(np.mean([CELLSUM[cid(s, d)]['path_median'][seg] for d in DIVS])) for s in SATS},
                  by_div={int(d): float(np.mean([CELLSUM[cid(s, d)]['path_median'][seg] for s in SATS])) for d in DIVS},
                  by_sat_maxdd={int(s * 100): float(np.mean([CELLSUM[cid(s, d)]['maxdd_median'][seg] for d in DIVS])) for s in SATS},
                  by_sat_calmar={int(s * 100): float(np.mean([CELLSUM[cid(s, d)]['calmar_median'][seg] for d in DIVS])) for s in SATS})
        for seg in ('train', 'valid', 'full')}

# 原 S47 對照
om, oc = orig_s47()
lv = {k: CELLSUM[k]['path_median_cal']['valid'] for k in FAMK}
lt = {k: CELLSUM[k]['path_median']['train'] for k in FAMK}
lcv = {k: CELLSUM[k]['calmar_median']['valid'] for k in FAMK}
lct = {k: CELLSUM[k]['calmar_median']['train'] for k in FAMK}
sp = lambda a, b: float(pd.Series({k: a[k] for k in FAMK}).rank().corr(pd.Series(b).rank()))
rk = lambda d: pd.Series({k: d[k] for k in FAMK}).rank(ascending=False, method='min')
orig_cmp = dict(spearman_return_orig_vs_long_valid_cal=sp(om, lv), spearman_return_orig_vs_long_train=sp(om, lt),
                spearman_calmar_orig_vs_long_valid=sp(oc, lcv), spearman_calmar_orig_vs_long_train=sp(oc, lct),
                cells={k: dict(orig_2019_median=om[k], orig_calmar=oc[k], orig_rank=(int(rk(om)[k]) if k in FAMK else None),
                               long_valid_cal_median=CELLSUM[k]['path_median_cal']['valid'], long_valid_cal_rank=(int(rk(lv)[k]) if k in FAMK else None),
                               long_train_median=CELLSUM[k]['path_median']['train'], long_train_rank=(int(rk(lt)[k]) if k in FAMK else None)) for k in ALLK})

fam_out = {seg: {x: v for x, v in f.items()} for seg, f in FAM.items()}
res.update(acceptance=acc, families=fam_out, verdict=verdict, expectation=expect, label_counts=dict(label_counts),
           improvement_candidates_long=cands, improvement_candidates_single_valid=cands_single_valid, improvement_candidates_single_train=cands_single_train,
           idle_verdict=idle_verdict, idle_verdict_single=idle_single, orig_candidates_table=cand_tab, cells=CELLSUM,
           main_report_current=main_report_current, bears_table=bears_tab, e0050=e50_stats, sensitivity=SENS, marginal=marg, orig_s47=orig_cmp,
           paths=PATHS, paths_x2=PATHS_X2, hook_warning_counts_total=dict(WARN), hook_warning_runs=WARN_RUNS, n_runs=RUNS[0])

# ================================================================ 寫檔
nmc = {'base_v3_nohook': BASE_NAV.to_numpy(), f'{CK}_v3_main': NAVS[CK][MAINP], f'{CK}_x2_main': X2MAIN[CK],
       'base_x2_nohook': base_x2_nav.to_numpy(), 'e0050': E50.to_numpy()}
nmc.update({f'{k}_v3_main': NAVS[k][MAINP] for k in ORIG_CANDS + [CASH]})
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
log('verdict:', verdict, '| idle:', idle_verdict, '| cands_long:', cands)
log('done', json.dumps(res['meta'], ensure_ascii=False))
LOGF.close()
