#!/usr/bin/env python3
"""LONG-S17 主程式（只跑一次）：S17「SURGE 定義家族」7 定義 × 2 格（W10_70 主、WN_70），用 longtool（2008～2026 長期引擎，v3 主、v2 敏感度）重跑。
規格見 PREREG.txt（sha256 在 PREREG.sha256）；程式 sha256 在 CODE.sha256。results.json 已存在就拒跑。
  python3 -I -B run_long_s17.py          正式跑（輸出寫本資料夾）
  python3 -I -B run_long_s17.py --dry    乾跑：引擎換成「只產生訊號（呼叫 selector）、淨值用合成亂數」的假引擎，只測彙總／輸出程式；
                                         輸出寫 scratchpad/long_s17_dry/，看不到任何真實報酬。
輸出（正式）：results.json、nav_main.csv.gz（原版、WN 原版、0050、14 組合主路徑逐日淨值）、nav_paths_v3.csv.gz（14 組合 × 20 條逐日淨值）。"""
import sys, json, hashlib, time, gc, resource, random
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
AG = H.parent
DRY = '--dry' in sys.argv
OUTDIR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s17_dry') if DRY else H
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
sys.path.insert(0, str(AG / 'long_tool')); sys.path.insert(0, str(H))
import longtool as T                                            # noqa: E402
from longtool import LB, K                                      # noqa: E402
import s17long as SL                                            # noqa: E402

t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
N_TRIALS = 4344 + 12                                            # trial_ledger.csv 最後一列累計 4,344 ＋ 本題 12（14 組合扣 STD 兩格，照原 S17）
DEFS = SL.DEFS; NEW = DEFS[1:]
CELLS = {'W10_70': dict(sizing='W10', sat_w=0.7, lock=False), 'WN_70': dict(sizing='WN', sat_w=0.7, lock=False)}
MAINC = 'W10_70'
COMBOS = [(d, c) for d in DEFS for c in CELLS]
ck = lambda d, c: f'{d}|{c}'
SHIFTS = list(K.SHIFTS); CAPS = list(K.CAPS)
assert SHIFTS == [0, 1, 2, 3] and [int(x) for x in CAPS] == [600000, 800000, 1000000, 1500000, 2000000]
PKEY = lambda cap, s: f'{int(cap / 1e4)}萬|+{s}'
KEYS = [PKEY(cap, s) for s in SHIFTS for cap in CAPS]
MAINP = PKEY(1e6, 0)
SEGS = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'A_0801_1506': ('2008-01', '2015-06'), 'B_1507_1812': ('2015-07', '2018-12'),
        'full': ('2008-01', '2026-10'), 'v_1901_2312': ('2019-01', '2023-12'), 'v_2401_2610': ('2024-01', '2026-10'),
        't_0901_1812': ('2009-01', '2018-12'), 'ifrs_1301_1512': ('2013-01', '2015-12')}
SUBSEGS = ('A_0801_1506', 'B_1507_1812', 'v_1901_2312', 'v_2401_2610')
BEAR_KEYS = list(LB.BEARS)
MF = (0.45, 0.55)
S139_GIVEN = dict(full_CAGR_cal=24.03, full_maxDD=-36.64, bears=[-36.64, -22.95, -14.95, -21.73, -23.37, -20.28, -24.78])

P, U = T.panel()
FAM = {r: SL.family(P, r) for r in ('B2', 'MASK')}
Z = {r: FAM[r]['S'] for r in FAM}
Rv = FAM['B2']['Rv']; KS = FAM['B2']['k']
print('scores built', f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)


# ---------------------------------------------------------------- 執行包裝（＝T.run 的訊號＋引擎兩步；多傳原引擎參數 min_frac、block）
def _real_myrun(version='v3', cost='strict', rule='B2', shift=0, capital=1e6, selector=None, sizing='W10', sat_w=0.7, lock=False, min_frac=0.5, block=None):
    P_, U_ = T.panel(); T._set_version(version)
    RT = T.surge_rt(rule)
    S2, score, sg = T._signal(P_, U_, RT, shift, selector)
    kw = dict(cost=T.COSTS[T.COST_KEYS[cost]], capital=capital, cap_pct=0.05, sat_w=sat_w, sizing=sizing, lock=lock, band=0.10, slots=10, ndiv=None,
              idle='e50', H=None, min_frac=min_frac, block=block)
    nav, lg, st = T.simulate_lt(P_, S2, U_, **kw)
    del sg
    return SimpleNamespace(nav=nav, lg=lg, st=st, signals=[dict(month=i['month'], sig_date=i['sig_date'], targets=' '.join(i['targets'])) for i in S2['info']])


if DRY:
    _IDX = LB.base_nav('v3').index

    def myrun(version='v3', cost='strict', rule='B2', shift=0, capital=1e6, selector=None, sizing='W10', sat_w=0.7, lock=False, min_frac=0.5, block=None):
        S2, _, _ = T._signal(P, U, T.surge_rt(rule), shift, selector)
        seed = abs(hash((str(selector is None), shift, capital, version, cost, rule, sizing, min_frac, id(selector) % 97))) % (2 ** 32)
        rng = np.random.default_rng(seed)
        nav = pd.Series(capital * np.cumprod(1 + rng.normal(0.0008, 0.015, len(_IDX))), index=_IDX)
        lg = pd.DataFrame(dict(why=['E0'] * 5 + ['open_end'], code=['x'] * 6, j=[0] * 6, ent_t=[100] * 6, exit_t=[120] * 6, pnl=[1.0] * 6, ret=[0.1] * 6,
                               ent_date=pd.to_datetime(['2010-01-04'] * 6), exit_date=pd.to_datetime(['2010-02-01'] * 6), shares=[1000] * 6, sig_date=['2010-01-01'] * 6))
        return SimpleNamespace(nav=nav, lg=lg, st=dict(n_buy=6), signals=[dict(month=i['month'], sig_date=i['sig_date'], targets=' '.join(i['targets'])) for i in S2['info']])
    T.run = lambda **kw: SimpleNamespace(**vars(myrun(**{k: v for k, v in kw.items() if k in ('version', 'cost', 'rule', 'shift', 'capital', 'selector', 'sizing', 'sat_w', 'lock')})),
                                         trades=pd.DataFrame(dict(why=['E0'], code=['x'])), hook_warning_counts={}, daily=None, meta=dict(engine_sha='dry'))
else:
    myrun = _real_myrun
RUNS = [0]


def run(**kw):
    RUNS[0] += 1
    return myrun(**kw)


def sel(d, rule='B2', log=None, ties=None):
    return SL.make_selector(Z[rule][d], P, U, log=log, ties=ties)


def block_from(lg, n):
    """同 s2lib.block_from：已平倉交易中損益金額最大的 n 筆 → {j: [(進場列, 出場列)]}（整段持有期禁買）。"""
    x = lg[lg['why'] != 'open_end'].sort_values('pnl', ascending=False).head(n)
    out = {}
    for r in x.itertuples():
        out.setdefault(int(r.j), []).append((int(r.ent_t), int(r.exit_t)))
    return out, x


def pstats(r, cap):
    nav = r.nav; o = {}
    for s, (a, b) in SEGS.items():
        w = LB.window(nav, a, b)
        o[s] = dict(CAGR=w['CAGR'], CAGR_cal=w['CAGR_cal'], maxDD=w['maxDD'])
    o['bears'] = {k: v['mdd'] for k, v in LB.bears(nav).items()}
    lg = r.lg
    x = lg[lg['why'] != 'open_end'].sort_values('pnl', ascending=False).head(5) if len(lg) else lg
    o.update(final=float(nav.iloc[-1]), n_trades=int(len(lg)), n_closed=int((lg['why'] != 'open_end').sum()) if len(lg) else 0,
             avg_npos=float(K.npos_series(P, lg).loc[nav.index].mean()) if (len(lg) and not DRY) else float('nan'),
             top5_share=float(x['pnl'].sum() / (nav.iloc[-1] - cap)) if len(x) else float('nan'), n_buy=int(r.st.get('n_buy', 0)))
    return o


res = dict(PREREG_sha256=(sha(H / 'PREREG.txt') if not DRY else 'dry'), n_trials=N_TRIALS, dry=DRY,
           code_sha256={f: sha(H / f) for f in ('run_long_s17.py', 's17long.py', 'probe_signal.py')},
           ref_sha256={'longtool.py': sha(AG / 'long_tool' / 'longtool.py'), 'longlib.py': sha(AG / 'long_base_v3' / 'longlib.py'),
                       'long_tool/README.txt': sha(AG / 'long_tool' / 'README.txt')},
           path_keys=KEYS, main_path=MAINP, segs=SEGS, cells=CELLS, main_cell=MAINC, sigma0={r: FAM[r]['n_sigma0'] for r in FAM})

# ---------------------------------------------------------------- 驗收
acc = {}
# A5 分數：STD＝longtool 原分數；MASK 版 2016-01 起＝原 S17 s17lib.rev_family；純 Python 獨立重算（每定義 × 規則 30 個有值、10 個缺值）
for r in ('B2', 'MASK'):
    a = T.surge_rt(r)['S']; b = Z[r]['STD']
    acc[f'A5_STD_{r}_equals_longtool'] = bool(a.index.equals(b.index) and list(a.columns) == list(b.columns) and np.array_equal(a.to_numpy(), b.to_numpy(), equal_nan=True))
ref17 = SL.s17lib.rev_family(P)
acc['A5_MASK_2016on_equals_original_s17'] = {d: bool(np.array_equal(ref17['S'][d].loc[ref17['S'][d].index >= pd.Period('2016-01', 'M')].to_numpy(),
                                                                       Z['MASK'][d].loc[Z['MASK'][d].index >= pd.Period('2016-01', 'M')].to_numpy(), equal_nan=True)) for d in DEFS}
del ref17
rng = random.Random(20261206)
col_has = Rv.notna().any().to_numpy()
ind = {}
for r in ('B2', 'MASK'):
    for d in DEFS:
        zv = Z[r][d].to_numpy()
        m08 = int(np.searchsorted(np.array([p.ordinal for p in Z[r][d].index]), SL.FIRST_MONTH.ordinal))
        fin = np.argwhere(np.isfinite(zv)); nan = np.argwhere(~np.isfinite(zv[m08:])) + [m08, 0]
        nan = nan[col_has[nan[:, 1]]]
        # 有值格一半抽 2012-07～2015-12（斷點附近），一半全期
        near = fin[(fin[:, 0] >= m08 + 54) & (fin[:, 0] < m08 + 96)]
        picks = [tuple(near[rng.randrange(len(near))]) for _ in range(15)] + [tuple(fin[rng.randrange(len(fin))]) for _ in range(15)] + \
                [tuple(nan[rng.randrange(len(nan))]) for _ in range(10)]
        bad = 0; maxrel = 0.0
        for i, j in picks:
            x = SL.indep_value(Rv, KS, r, d, int(i), Z[r][d].columns[j]); y = zv[i, j]
            if np.isfinite(x) != np.isfinite(y):
                bad += 1
            elif np.isfinite(x):
                rel = abs(x - y) / max(1.0, abs(x)); maxrel = max(maxrel, rel)
                bad += int(rel > 1e-8)
        ind[f'{r}|{d}'] = dict(n=len(picks), mismatch=bad, max_rel=maxrel)
acc['A5_independent'] = ind
HW = Counter(); HWN = [0]


def hw(r):
    HWN[0] += 1
    HW.update(dict(getattr(r, 'hook_warning_counts', {}) or {}))
    return r


base = hw(T.run())
res['engine_sha'] = getattr(base, 'meta', {}).get('engine_sha')
n0 = base.nav
b3 = LB.load_base('v3')['navC']
acc['A0_base_vs_long_base_v3'] = dict(same_index=bool(b3.index.equals(n0.index)), n_days=int(len(b3)), n_diff_cents=int((b3.round(2).to_numpy() != n0.round(2).to_numpy()).sum()),
                                      max_abs_diff=float((b3 - n0).abs().max()), final=float(n0.iloc[-1]), CAGR_cal_full=float(K.cagr(n0, n0.index[0], n0.index[-1])),
                                      maxDD=float((n0 / n0.cummax() - 1).min()), n_trades=int(len(base.trades)))
r0 = run()
acc['A1_wrapper_nohook_bitwise_vs_T_run'] = bool(np.array_equal(r0.nav.to_numpy(), n0.to_numpy()))
del r0
tl = []
r = run(selector=sel('STD', ties=tl))
cols = ['sig_date', 'ent_date', 'exit_date', 'code', 'shares', 'why']
lgc = [c for c in cols if c in r.lg.columns and c in base.trades.columns]
acc['A2_STD_W10_70'] = dict(bitwise_vs_T_run=bool(np.array_equal(r.nav.to_numpy(), n0.to_numpy())), max_abs_diff=float((r.nav - n0).abs().max()),
                            n_diff_cents_vs_long_base_v3=int((b3.round(2).to_numpy() != r.nav.round(2).to_numpy()).sum()),
                            trades_equal=bool(len(r.lg) == len(base.trades) and r.lg[lgc].reset_index(drop=True).equals(base.trades[lgc].reset_index(drop=True))),
                            signals_equal=bool([x['targets'] for x in r.signals] == [x['targets'] for x in base.signals]), score_ties_top21_shift0=len(tl))
del r
bWN = hw(T.run(sizing='WN'))
rWN = run(sizing='WN', selector=sel('STD'))
acc['A2b_STD_WN_70_vs_T_run_WN'] = dict(bitwise=bool(np.array_equal(rWN.nav.to_numpy(), bWN.nav.to_numpy())), hook_warning_counts=dict(bWN.hook_warning_counts))
nWN = bWN.nav.copy()
del bWN, rWN
r = hw(T.run(selector=sel('STD')))
acc['A2c_T_run_with_STD_selector'] = dict(bitwise=bool(np.array_equal(r.nav.to_numpy(), n0.to_numpy())), hook_warning_counts=dict(r.hook_warning_counts))
del r
p_base = T.paths20()
p_cur = T.paths20(factory=lambda: dict(selector=sel('STD')))
acc['A3_paths20_STD_vs_base'] = dict(n_paths=len(p_base['paths']), all_final_equal=bool(all(p_base['paths'][k]['final_nav'] == p_cur['paths'][k]['final_nav'] for k in p_base['paths'])),
                                     cagr_full_median_base=p_base['cagr_full_median'], cagr_full_median_cur=p_cur['cagr_full_median'])
acc['ok'] = bool(all(acc[f'A5_STD_{r}_equals_longtool'] for r in ('B2', 'MASK')) and all(acc['A5_MASK_2016on_equals_original_s17'].values())
                 and all(v['mismatch'] == 0 for v in ind.values()) and acc['A0_base_vs_long_base_v3']['n_diff_cents'] == 0 and acc['A1_wrapper_nohook_bitwise_vs_T_run']
                 and acc['A2_STD_W10_70']['bitwise_vs_T_run'] and acc['A2_STD_W10_70']['n_diff_cents_vs_long_base_v3'] == 0 and acc['A2_STD_W10_70']['trades_equal']
                 and acc['A2_STD_W10_70']['signals_equal'] and acc['A2b_STD_WN_70_vs_T_run_WN']['bitwise'] and acc['A2c_T_run_with_STD_selector']['bitwise']
                 and acc['A3_paths20_STD_vs_base']['all_final_equal'])
res['acceptance'] = acc
print('acceptance ok =', acc['ok'], f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
if not DRY:
    assert acc['ok'], '驗收失敗：停止、不報結果（' + json.dumps(acc, ensure_ascii=False, default=str)[:1500] + '）'

# ---------------------------------------------------------------- 主迴圈：14 組合 × 20 條（v3、嚴成本、B2、min_frac 0.5）＋ min_frac 0.45／0.55
PATHS, NAVS, MAIN, NOREB, TIES, MFP = {}, {}, {}, {}, {}, {}
IDX_NAV = n0.index
BENCH = {'W10_70': n0.copy(), 'WN_70': nWN}
E50 = T.bench_nav(1e6)
for d in DEFS:
    for c, cp in CELLS.items():
        key = ck(d, c); PATHS[key] = {}; NAVS[key] = {}; MFP[key] = {str(m): {} for m in MF}
        for s in SHIFTS:
            for cap in CAPS:
                pk = PKEY(cap, s)
                lg_, tl_ = ([], []) if cap == 1e6 else (None, None)
                r = run(shift=s, capital=cap, selector=sel(d, log=lg_, ties=tl_), **cp)
                assert r.nav.index.equals(IDX_NAV)
                PATHS[key][pk] = pstats(r, cap); NAVS[key][pk] = r.nav.to_numpy().copy()
                if cap == 1e6 and c == MAINC:
                    NOREB.setdefault(d, {})[str(s)] = lg_; TIES.setdefault(d, {})[str(s)] = len(tl_)
                if pk == MAINP:
                    rep = T.report(r.nav, N_TRIALS, bench=BENCH[c])
                    blk, top = block_from(r.lg, 5)
                    MAIN[key] = dict(brief=T.brief(rep, keys=('CAGR', 'CAGR_cal', 'maxDD', 'sharpe', 'calmar', 'dsr')), vs_cell_base=rep['vs_bench'],
                                     yearly=rep['yearly'], dd=dict(peak=rep['seg']['全期']['dd_peak'], trough=rep['seg']['全期']['dd_trough']),
                                     stats={x: r.st[x] for x in ('n_buy', 'blk_limup', 'blk_lot', 'blk_min', 'shrunk', 'sell_defer_limdn') if x in r.st},
                                     block5_top=[dict(code=str(y.code), ent=str(pd.Timestamp(y.ent_date).date()), exit=str(pd.Timestamp(y.exit_date).date()),
                                                      ret=float(y.ret), pnl=float(y.pnl)) for y in top.itertuples()],
                                     _block=blk)
                    del rep
                for mf in MF:
                    rm = run(shift=s, capital=cap, selector=sel(d), min_frac=mf, **cp)
                    MFP[key][str(mf)][pk] = {sg: LB.window(rm.nav, *SEGS[sg])['CAGR'] for sg in ('train', 'valid') + SUBSEGS}
                    del rm
                del r
        gc.collect()
        print('combo', key, 'done', f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
acc['A4_mainloop_STD_W10_equals_paths20'] = bool(all(PATHS[ck('STD', MAINC)][p]['final'] == p_cur['paths'][p]['final_nav'] for p in KEYS))
if not DRY:
    assert acc['A4_mainloop_STD_W10_equals_paths20'], '主迴圈 STD 與 paths20 不一致'

# ---------------------------------------------------------------- 八項（主路徑）：成本 ×2、禁買最賺 5 筆
EIGHT = {}
e50w = {sg: LB.window(E50, *SEGS[sg])['CAGR'] for sg in ('valid', 'full')}
iv = IDX_NAV
DM = iv[(len(iv) - 1) // 2]
c245 = lambda s: float((s.iloc[-1] / s.iloc[0]) ** (245 / (len(s) - 1)) - 1)
half = lambda s: (c245(s.loc[:DM]), c245(s.loc[DM:]))
e50h = half(E50.reindex(iv))
X2MAIN = {}
for d in DEFS:
    for c, cp in CELLS.items():
        key = ck(d, c)
        nx = run(cost='x2', selector=sel(d), **cp).nav
        nb = run(selector=sel(d), block=MAIN[key]['_block'], **cp).nav
        nm = pd.Series(NAVS[key][MAINP], index=iv)
        X2MAIN[key] = nx
        h1, h2 = half(nm)
        it = dict(valid=LB.window(nm, *SEGS['valid'])['CAGR'] > e50w['valid'], full=LB.window(nm, *SEGS['full'])['CAGR'] > e50w['full'],
                  x2_valid=LB.window(nx, *SEGS['valid'])['CAGR'] > e50w['valid'], x2_full=LB.window(nx, *SEGS['full'])['CAGR'] > e50w['full'],
                  block5_valid=LB.window(nb, *SEGS['valid'])['CAGR'] > e50w['valid'], block5_full=LB.window(nb, *SEGS['full'])['CAGR'] > e50w['full'],
                  half1=h1 > e50h[0], half2=h2 > e50h[1])
        it = {k: bool(v) for k, v in it.items()}
        cls = '值得上 XQ 測' if all(it.values()) else ('不值得' if (not it['valid'] and not it['full']) else '有條件')
        EIGHT[key] = dict(items=it, cls=cls, x2={sg: LB.window(nx, *SEGS[sg])['CAGR'] for sg in ('train', 'valid', 'full')},
                          block5={sg: LB.window(nb, *SEGS[sg])['CAGR'] for sg in ('train', 'valid', 'full')}, halves=dict(h1=h1, h2=h2))
        del nb
        MAIN[key].pop('_block')
EIGHT['_0050'] = dict(valid=e50w['valid'], full=e50w['full'], half1=e50h[0], half2=e50h[1], mid=str(DM.date()))
print('eight done', f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)


# ---------------------------------------------------------------- 彙總
def med_of(key, seg, f='CAGR', src=None):
    src = PATHS if src is None else src
    return float(np.median([src[key][p][seg][f] for p in KEYS]))


def family(c, seg, f='CAGR', src=None, defs=DEFS):
    src = PATHS if src is None else src
    meds = {d: med_of(ck(d, c), seg, f, src) for d in defs}
    dds = {d: med_of(ck(d, c), seg, 'maxDD', src) for d in defs}
    fm = float(np.median(list(meds.values())))
    rank = 1 + sum(v > meds['STD'] for v in meds.values())
    rank_dd = 1 + sum(v > dds['STD'] for v in dds.values())
    allp = np.array([src[ck(d, c)][p][seg][f] for d in defs for p in KEYS])
    p3 = (meds['STD'] - fm) * 100
    return dict(cell=c, seg=seg, field=f, n=len(defs), medians=meds, maxdd_medians=dds, order=sorted(meds, key=lambda d: -meds[d]),
                STD_median=meds['STD'], STD_rank=int(rank), STD_rank_dd=int(rank_dd), family_median=fm, family_min=float(min(meds.values())),
                family_max=float(max(meds.values())), best=max(meds, key=meds.get), worst=min(meds, key=meds.get),
                all_paths_median=float(np.median(allp)), all_paths_p10=float(np.percentile(allp, 10)), n_all_paths=int(len(allp)),
                all_paths_dd_median=float(np.median([src[ck(d, c)][p][seg]['maxDD'] for d in defs for p in KEYS])),
                P3_pp=float(p3), verdict='偏樂觀（被挑過）' if p3 >= 3 else '沒被挑過', boundary=bool(2.995 <= p3 < 3.005))


FAMS = {c: {seg: family(c, seg) for seg in SEGS} for c in CELLS}
for c in CELLS:
    FAMS[c]['valid_cal'] = family(c, 'valid', 'CAGR_cal'); FAMS[c]['full_cal'] = family(c, 'full', 'CAGR_cal')


def two_seg(vt, vv):
    if vt.startswith('偏樂觀') and vv.startswith('偏樂觀'):
        return '偏樂觀（被挑過）：訓練段與驗證段都達標'
    if not vt.startswith('偏樂觀') and not vv.startswith('偏樂觀'):
        return '沒被挑過：訓練段與驗證段都未達 3 個百分點'
    return f'兩段不一致（訓練：{vt}；驗證：{vv}）'


VERD = {}
for c in CELLS:
    v = two_seg(FAMS[c]['train']['verdict'], FAMS[c]['valid']['verdict'])
    use = not v.startswith('沒被挑過')
    VERD[c] = dict(verdict=v, use_family=use,
                   expect_valid=dict(value=FAMS[c]['valid']['all_paths_median'] if use else FAMS[c]['valid']['STD_median'], p10=FAMS[c]['valid']['all_paths_p10'],
                                     cal=FAMS[c]['valid_cal']['all_paths_median'] if use else FAMS[c]['valid_cal']['STD_median']),
                   expect_full=dict(value=FAMS[c]['full']['all_paths_median'] if use else FAMS[c]['full']['STD_median'], p10=FAMS[c]['full']['all_paths_p10'],
                                    cal=FAMS[c]['full_cal']['all_paths_median'] if use else FAMS[c]['full_cal']['STD_median']))
IS_BEST = {}
for seg in SEGS:
    rk = [FAMS[c][seg]['STD_rank'] for c in CELLS]
    IS_BEST[seg] = '是' if all(x == 1 for x in rk) else ('前段' if all(x <= 3 for x in rk) else '不是')


def lab(npos, med):
    return '好' if (npos >= 15 and med >= 2) else ('差' if (npos <= 5 and med <= -2) else '差不多')


def dlab(nsh, med, thr):
    return '較淺' if (nsh >= 15 and med >= thr) else ('較深' if (nsh <= 5 and med <= -thr) else '差不多')


VS = {}
for d in NEW:
    for c in CELLS:
        key, sk = ck(d, c), ck('STD', c)
        o = {}
        for seg in SEGS:
            df = np.array([PATHS[key][p][seg]['CAGR'] - PATHS[sk][p][seg]['CAGR'] for p in KEYS]) * 100
            dd = np.array([PATHS[key][p][seg]['maxDD'] - PATHS[sk][p][seg]['maxDD'] for p in KEYS]) * 100
            npos, md = int((df > 1e-9).sum()), float(np.median(df))
            nsh, mdd = int((dd > 1e-9).sum()), float(np.median(dd))
            o[seg] = dict(n_pos=npos, median_pp=md, min_pp=float(df.min()), max_pp=float(df.max()), label=lab(npos, md),
                          maxdd_n_shallower=nsh, maxdd_median_pp=mdd, dd_label=('能壓回撤' if (nsh >= 15 and mdd >= 2) else '不能'))
        o['bears'] = {}
        for b in BEAR_KEYS:
            db = np.array([PATHS[key][p]['bears'][b] - PATHS[sk][p]['bears'][b] for p in KEYS]) * 100
            nsh, mdd = int((db > 1e-9).sum()), float(np.median(db))
            o['bears'][b] = dict(n_shallower=nsh, median_pp=mdd, label=dlab(nsh, mdd, 1.0))
        o['minfrac'] = {}
        for mf in MF:
            om = {}
            for seg in ('train', 'valid') + SUBSEGS:
                df = np.array([MFP[key][str(mf)][p][seg] - MFP[sk][str(mf)][p][seg] for p in KEYS]) * 100
                npos, md = int((df > 1e-9).sum()), float(np.median(df))
                om[seg] = dict(n_pos=npos, median_pp=md, label=lab(npos, md))
            o['minfrac'][str(mf)] = om
        lt, lv = o['train']['label'], o['valid']['label']
        o['label'] = ('比標準好（訓練、驗證都達標）' if (lt == '好' and lv == '好') else ('比標準差（訓練、驗證都達標）' if (lt == '差' and lv == '差')
                                                                         else f'差不多／不一致（訓練{lt}、驗證{lv}）'))
        VS[key] = o

STABLE = {}
for d in NEW:
    two = [VS[ck(d, c)]['label'].startswith('比標準好') for c in CELLS]
    subs_ok = all(VS[ck(d, c)][sg]['median_pp'] > 0 for c in CELLS for sg in SUBSEGS)
    mf_ok = all(VS[ck(d, c)]['minfrac'][str(mf)][sg]['label'] == '好' for c in CELLS for mf in MF for sg in ('train', 'valid'))
    if all(two) and subs_ok and mf_ok:
        v = '穩定地比較好'
    elif all(two) and not subs_ok:
        v = '比標準好但只靠部分子段'
    elif all(two) and not mf_ok:
        v = '比標準好但對最小買進門檻敏感'
    elif any(two):
        v = '只有一格較好'
    else:
        v = '否'
    # 原 S17 規則原樣套在長期驗證段（描述，與原 S17 並列用）
    vb = [VS[ck(d, c)]['valid']['label'] == '好' for c in CELLS]
    h_ok = all(VS[ck(d, c)][sg]['median_pp'] > 0 for c in CELLS for sg in ('v_1901_2312', 'v_2401_2610'))
    m_ok = all(VS[ck(d, c)]['minfrac'][str(mf)]['valid']['label'] == '好' for c in CELLS for mf in MF)
    vo = ('穩定地比較好' if (all(vb) and h_ok and m_ok) else ('比標準好但只靠一段' if (all(vb) and not h_ok) else
          ('比標準好但對最小買進門檻敏感' if all(vb) else ('只有一格較好' if any(vb) else '否'))))
    tb = [VS[ck(d, c)]['train']['label'] == '好' for c in CELLS]
    th_ok = all(VS[ck(d, c)][sg]['median_pp'] > 0 for c in CELLS for sg in ('A_0801_1506', 'B_1507_1812'))
    tm_ok = all(VS[ck(d, c)]['minfrac'][str(mf)]['train']['label'] == '好' for c in CELLS for mf in MF)
    to = ('穩定地比較好' if (all(tb) and th_ok and tm_ok) else ('比標準好但只靠一段' if (all(tb) and not th_ok) else
          ('比標準好但對最小買進門檻敏感' if all(tb) else ('只有一格較好' if any(tb) else '否'))))
    STABLE[d] = dict(long_verdict=v, orig_rule_on_valid=vo, orig_rule_on_train=to)

CELLSUM = {}
for d, c in COMBOS:
    key = ck(d, c)
    CELLSUM[key] = dict(defn=d, cell=c, path_median={sg: med_of(key, sg) for sg in SEGS}, path_median_cal={sg: med_of(key, sg, 'CAGR_cal') for sg in ('valid', 'full')},
                        path_p10={sg: float(np.percentile([PATHS[key][p][sg]['CAGR'] for p in KEYS], 10)) for sg in SEGS},
                        path_min={sg: float(min(PATHS[key][p][sg]['CAGR'] for p in KEYS)) for sg in SEGS},
                        path_max={sg: float(max(PATHS[key][p][sg]['CAGR'] for p in KEYS)) for sg in SEGS},
                        maxdd_median={sg: med_of(key, sg, 'maxDD') for sg in SEGS}, maxdd_worst={sg: float(min(PATHS[key][p][sg]['maxDD'] for p in KEYS)) for sg in SEGS},
                        bears_median={b: float(np.median([PATHS[key][p]['bears'][b] for p in KEYS])) for b in BEAR_KEYS},
                        avg_npos_median=float(np.median([PATHS[key][p]['avg_npos'] for p in KEYS])), n_closed_median=float(np.median([PATHS[key][p]['n_closed'] for p in KEYS])),
                        top5_share_median=float(np.median([PATHS[key][p]['top5_share'] for p in KEYS])),
                        n_above_0050={sg: int(sum(PATHS[key][p][sg]['CAGR'] > LB.window(E50, *SEGS[sg])['CAGR'] for p in KEYS)) for sg in ('train', 'valid', 'full')},
                        main=MAIN[key], eight=EIGHT[key], vs_STD=VS.get(key))

# 七段空頭（主路徑）
s139 = json.loads((AG / 'long_base_v3' / 's139_on_v3.json').read_text())['tables']['v3|strict|A']
rep_cur = T.report(base, N_TRIALS, bench='0050')
bears_tab = dict(current_v3={b: MAIN[ck('STD', MAINC)]['brief']['bears'][b] for b in BEAR_KEYS},
                 e0050={b: round(rep_cur['bench']['bears'][b]['mdd'] * 100, 2) for b in BEAR_KEYS},
                 S139_A_v3_file=s139['bears'], S139_A_v3_given=dict(zip(BEAR_KEYS, S139_GIVEN['bears'])), S139_A_v3_file_full=s139['seg']['全期'],
                 combos_main_path={ck(d, c): MAIN[ck(d, c)]['brief']['bears'] for d, c in COMBOS},
                 combos_20_median={ck(d, c): {b: round(CELLSUM[ck(d, c)]['bears_median'][b] * 100, 2) for b in BEAR_KEYS} for d, c in COMBOS},
                 family140_median={c: {b: round(float(np.median([PATHS[ck(d, c)][p]['bears'][b] for d in DEFS for p in KEYS])) * 100, 2) for b in BEAR_KEYS} for c in CELLS})
bears_tab['S139_given_matches_file'] = bool(all(abs(bears_tab['S139_A_v3_file'][b] - bears_tab['S139_A_v3_given'][b]) < 0.006 for b in BEAR_KEYS))
e50_full = dict(seg={s: {kk: rep_cur['bench']['seg'][s][kk] for kk in ('CAGR', 'CAGR_cal', 'maxDD')} for s in rep_cur['bench']['seg']},
                tv={s: {kk: rep_cur['bench']['train_valid'][s][kk] for kk in ('CAGR', 'CAGR_cal', 'maxDD')} for s in rep_cur['bench']['train_valid']},
                segs={sg: {kk: LB.window(E50, *SEGS[sg])[kk] for kk in ('CAGR', 'CAGR_cal', 'maxDD')} for sg in SEGS})
main_report_current = dict(seg=rep_cur['seg'], train_valid=rep_cur['train_valid'], bears=rep_cur['bears'], yearly=rep_cur['yearly'])
del rep_cur

# ---------------------------------------------------------------- 敏感度（主路徑 100 萬、位移 0；14 組合各 1 次）＋ MASK 20 條（W10_70，7 定義）
SENS = {}
for ver, cost, rule in (('v2', 'strict', 'B2'), ('v3', 'x2', 'B2'), ('v3', 'strict', 'MASK')):
    keyc = f'{ver}|{cost}|{rule}'
    o = dict(cells={})
    for c, cp in CELLS.items():
        b = hw(T.run(version=ver, cost=cost, rule=rule, **cp))
        for d in DEFS:
            if (ver, cost, rule) == ('v3', 'x2', 'B2'):
                nav = X2MAIN[ck(d, c)]
                r = SimpleNamespace(nav=nav)
            else:
                r = run(version=ver, cost=cost, rule=rule, selector=sel(d, rule=rule), **cp)
            st = {sg: dict(CAGR=LB.window(r.nav, *SEGS[sg])['CAGR'], maxDD=LB.window(r.nav, *SEGS[sg])['maxDD']) for sg in SEGS}
            st['bears'] = {k: v['mdd'] for k, v in LB.bears(r.nav).items()}
            if d == 'STD':
                st['equals_nohook_base'] = bool(np.array_equal(r.nav.to_numpy(), b.nav.to_numpy()))
            o['cells'][ck(d, c)] = st
            del r
        for seg in SEGS:
            v = {d: o['cells'][ck(d, c)][seg]['CAGR'] for d in DEFS}
            fm = float(np.median(list(v.values())))
            o.setdefault(c, {})[seg] = dict(STD=v['STD'], family_median=fm, P3_pp=(v['STD'] - fm) * 100, rank=int(1 + sum(x > v['STD'] for x in v.values())),
                                            order=sorted(v, key=lambda d: -v[d]), verdict='偏樂觀（被挑過）' if (v['STD'] - fm) * 100 >= 3 else '沒被挑過')
        del b
    SENS[keyc] = o
    gc.collect()
    print('sens', keyc, f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
o = {}
for c in CELLS:
    for seg in SEGS:
        v = {d: PATHS[ck(d, c)][MAINP][seg]['CAGR'] for d in DEFS}
        fm = float(np.median(list(v.values())))
        o.setdefault(c, {})[seg] = dict(STD=v['STD'], family_median=fm, P3_pp=(v['STD'] - fm) * 100, rank=int(1 + sum(x > v['STD'] for x in v.values())),
                                        order=sorted(v, key=lambda d: -v[d]), verdict='偏樂觀（被挑過）' if (v['STD'] - fm) * 100 >= 3 else '沒被挑過')
SENS['v3|strict|B2（主路徑口徑，對照用）'] = o
# MASK 20 條（W10_70）
PM = {}
for d in DEFS:
    key = ck(d, MAINC); PM[key] = {}
    for s in SHIFTS:
        for cap in CAPS:
            r = run(shift=s, capital=cap, rule='MASK', selector=sel(d, rule='MASK'), **CELLS[MAINC])
            PM[key][PKEY(cap, s)] = {sg: dict(CAGR=LB.window(r.nav, *SEGS[sg])['CAGR'], maxDD=LB.window(r.nav, *SEGS[sg])['maxDD']) for sg in SEGS}
            del r
    gc.collect()
print('mask20 done', f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
MASK20 = {seg: family(MAINC, seg, src=PM) for seg in SEGS}
MASK20['verdict'] = two_seg(MASK20['train']['verdict'], MASK20['valid']['verdict'])
MASK20['vs_STD'] = {}
for d in NEW:
    o2 = {}
    for seg in ('train', 'valid', 'ifrs_1301_1512'):
        df = np.array([PM[ck(d, MAINC)][p][seg]['CAGR'] - PM[ck('STD', MAINC)][p][seg]['CAGR'] for p in KEYS]) * 100
        o2[seg] = dict(n_pos=int((df > 1e-9).sum()), median_pp=float(np.median(df)), label=lab(int((df > 1e-9).sum()), float(np.median(df))))
    MASK20['vs_STD'][d] = o2
# 斷點敏感度（描述）：每定義主路徑 B2 − MASK，2013-01～2015-12 與訓練段
IFRS_SENS = {ck(d, c): {sg: (PATHS[ck(d, c)][MAINP][sg]['CAGR'] - SENS['v3|strict|MASK']['cells'][ck(d, c)][sg]['CAGR']) * 100
                        for sg in ('ifrs_1301_1512', 'train', 'valid', 'full')} for d, c in COMBOS}

# ---------------------------------------------------------------- 原 S17 並列
orig = json.loads((AG / 's17_surge_definition_family' / 'results.json').read_text())
orig_cmp = {}
for c in CELLS:
    of = orig['family'][c]
    om = of['path_median']
    lv = {d: CELLSUM[ck(d, c)]['path_median_cal']['valid'] for d in DEFS}
    lt = {d: CELLSUM[ck(d, c)]['path_median']['train'] for d in DEFS}
    orig_cmp[c] = dict(orig_path_median_2019on=om, orig_STD_rank=of['P2']['STD_rank_path_median'], orig_P3=of['P3_STD_minus_family_median_pp'],
                       orig_family_median=of['P1']['family_median_of_path_medians'], orig_order=of['P2']['order_path_median'],
                       orig_pairs={d: orig['pairs'][ck(d, c)]['verdict_ret'] for d in NEW},
                       orig_pairs_median_pp={d: orig['pairs'][ck(d, c)]['median_pp'] for d in NEW},
                       spearman_orig_vs_long_valid_cal=float(pd.Series(om).rank().corr(pd.Series(lv).rank())),
                       spearman_orig_vs_long_train=float(pd.Series(om).rank().corr(pd.Series(lt).rank())))
orig_cmp['orig_stable_better'] = orig['verdict']['stable_better']

res.update(acceptance=acc, families=FAMS, verdict=VERD, is_best=IS_BEST, vs_STD=VS, stable=STABLE, combos=CELLSUM, bears_table=bears_tab, e0050=e50_full,
           main_report_current=main_report_current, sensitivity=SENS, mask20=MASK20, ifrs_b2_minus_mask_pp=IFRS_SENS, orig_s17=orig_cmp, eight_0050=EIGHT['_0050'],
           no_rebalance_months_W10=NOREB, score_ties_top21_W10=TIES, paths=PATHS, paths_minfrac=MFP, paths_mask20=PM, n_runs=RUNS[0],
           hook_warning_counts_total=dict(HW), hook_warning_T_run_calls_checked=HWN[0],
           hook_note='主迴圈用 T._signal＋T.simulate_lt（H＝None：只有 selector，沒有 entry／exit／size／account 掛勾），hook 警告在構造上為 0；T.run 路徑的驗收 run 也記錄為空。')

# ---------------------------------------------------------------- 寫檔
nm = pd.DataFrame({'base_v3_W10_70_nohook': n0.to_numpy(), 'base_v3_WN_70_nohook': nWN.reindex(IDX_NAV).to_numpy(), 'e0050': E50.reindex(IDX_NAV).to_numpy()}, index=IDX_NAV)
for d, c in COMBOS:
    nm[ck(d, c)] = NAVS[ck(d, c)][MAINP]
nm.index.name = 'date'
nm.to_csv(OUTDIR / 'nav_main.csv.gz', float_format='%.6f')
npth = pd.DataFrame({f'{ck(d, c)}|{p}': NAVS[ck(d, c)][p] for d, c in COMBOS for p in KEYS}, index=IDX_NAV)
npth.index.name = 'date'
npth.to_csv(OUTDIR / 'nav_paths_v3.csv.gz', float_format='%.6f')
res['meta'] = dict(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss(), n_runs=RUNS[0], nav_main_cols=list(nm.columns), nav_paths_cols_n=int(npth.shape[1]))
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=lambda x: x.item() if hasattr(x, 'item') else str(x)))
print('verdict:', {c: VERD[c]['verdict'] for c in CELLS})
print('done', res['meta'], flush=True)
