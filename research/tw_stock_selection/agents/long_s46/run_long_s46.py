#!/usr/bin/env python3
"""LONG-S46 主程式（只跑一次）：S46「進場動能門檻 × 回看期 × 深度」45 格家族，用 longtool（2008～2026 長期引擎，v3 主、v2 敏感度）重跑。
規格見 PREREG.txt（sha256 在 PREREG.sha256）；程式 sha256 在 CODE.sha256。results.json 已存在就拒跑。
  python3 -I -B run_long_s46.py          正式跑（輸出寫本資料夾）
  python3 -I -B run_long_s46.py --dry    乾跑：longtool.run 換成「只產生訊號（呼叫 selector）、淨值用合成亂數」的假引擎，
                                         只為測試彙總／輸出程式碼；輸出寫 scratchpad/long_s46_dry/，不看任何真實報酬。
輸出（正式）：results.json、nav_main.csv.gz（45 格主路徑＋原版＋0050 逐日淨值）、nav_paths_v3.csv.gz（主格與前 5 名格 20 條路徑逐日淨值）。"""
import sys, json, hashlib, time, gc, itertools, resource
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
AG = H.parent
DRY = '--dry' in sys.argv
OUTDIR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s46_dry') if DRY else H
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
import longtool as T                                            # noqa: E402
from longtool import cslib, LB, K                               # noqa: E402

t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
N_TRIALS = 4296 + 45                                            # trial_ledger.csv 最後一列累計 4,296 ＋ 本題 45 格
GATES = (0.0, 0.05, 0.10, 0.15, 0.20); LBS = (10, 20, 40); DEPTHS = (8, 10, 12)
CUR = (0.10, 20, 10)
cid = lambda c: f'g{int(round(c[0] * 100))}_L{c[1]}_D{c[2]}'
CELLS = list(itertools.product(GATES, LBS, DEPTHS))
ALLK = [cid(c) for c in CELLS]
CK = cid(CUR)
SHIFTS = list(K.SHIFTS); CAPS = list(K.CAPS)
assert SHIFTS == [0, 1, 2, 3] and [int(c) for c in CAPS] == [600000, 800000, 1000000, 1500000, 2000000]
PKEY = lambda cap, s: f'{int(cap / 1e4)}萬|+{s}'
KEYS = [PKEY(cap, s) for s in SHIFTS for cap in CAPS]
MAINP = PKEY(1e6, 0)
SEGS = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'A_0801_1506': ('2008-01', '2015-06'),
        'B_1507_1812': ('2015-07', '2018-12'), 'full': ('2008-01', '2026-10')}
BEAR_KEYS = list(LB.BEARS)
S139_GIVEN = dict(full_CAGR_cal=24.03, full_maxDD=-36.64, bears=[-36.64, -22.95, -14.95, -21.73, -23.37, -20.28, -24.78])

P, U = T.panel()
RT = T.surge_rt('B2')
RET = {20: P.RET20, 10: P.G / cslib.shift(P.G, 10) - 1, 40: P.G / cslib.shift(P.G, 40) - 1}   # 訊號列 k 只讀 RET_L[k]（≤ k 的還原收盤）
_r20 = P.G / cslib.shift(P.G, 20) - 1
RET20_BITWISE = bool(np.array_equal(_r20, P.RET20, equal_nan=True)); del _r20
assert RET20_BITWISE


def make_selector(g, L, D, ties=None, tie_excluded=False):
    """工廠：每次 run 重建。L_MA（股池＋SURGE 有值＋還原收盤 > 60 日線，SURGE 由高到低）前 D 名中 RET_L > g（float64 嚴格大於，同引擎）者，
    依 SURGE 由高到低最多 10 檔、不往下遞補。續抱集合不動（原版 E0＝L_MA 前 20 名）。ties：記錄 |RET_L − g| < 1e-9 的邊界個案（只記錄，不改決策）。"""
    R_ = RET[L]

    def sel(c):
        pool = c.ranked_ma[:D]
        x = R_[c.k, pool]
        if ties is not None:
            for i in np.flatnonzero(np.abs(x - g) < 1e-9):
                ties.append(dict(sig_date=str(c.date.date()), code=str(P.COLS[pool[i]]), rank_in_LMA=int(i) + 1, ret=repr(float(x[i])), passed=bool(x[i] > g)))
        ok = x > g
        if tie_excluded:                                        # 敏感度：|RET_L − g| < 1e-9 一律當平手、不通過
            ok = ok & ~(np.abs(x - g) < 1e-9)
        return [int(j) for j in pool[ok][:10]]
    return sel


# ---------------------------------------------------------------- 乾跑用假引擎（不看真實報酬）
if DRY:
    _real_run = T.run
    _IDX = LB.base_nav('v3').index

    def _fake_run(selector=None, shift=0, capital=1e6, version='v3', cost='strict', rule='B2', **kw):
        T._signal(P, U, T.surge_rt(rule), shift, selector)           # 只為了實際呼叫 selector
        seed = abs(hash((str(selector is None), shift, capital, version, cost, rule, id(selector) % 97))) % (2 ** 32)
        rng = np.random.default_rng(seed)
        nav = pd.Series(capital * np.cumprod(1 + rng.normal(0.0008, 0.015, len(_IDX))), index=_IDX)
        tr = pd.DataFrame(dict(why=['E0'] * 5 + ['open_end'], code=['x'] * 6, ent_date=['2010-01-04'] * 6, exit_date=['2010-02-01'] * 6, shares=[1000] * 6))
        return SimpleNamespace(nav=nav, trades=tr, trades_j=tr, daily=pd.DataFrame({'npos': np.full(len(_IDX), 4.0)}, index=_IDX), stats=dict(n_buy=6),
                               hook_warning_counts={}, hook_warnings=[], signals=[dict(month='2008-01', sig_date='2008-02-13', targets='2330')],
                               meta=dict(version=version, cost=cost, rule=rule, shift=shift, capital=capital, hooks=dict(selector=selector is not None), engine_sha='dry'))
    T.run = _fake_run                                                 # paths20 也會用到

WARN = Counter(); RUNS = [0]; WARN_RUNS = []


def run(**kw):
    r = T.run(**kw)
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


res = dict(PREREG_sha256=(sha(H / 'PREREG.txt') if not DRY else 'dry'), n_trials=N_TRIALS, dry=DRY,
           code_sha256={f: sha(H / f) for f in ('run_long_s46.py', 'probe_signal.py')},
           ref_sha256={'longtool.py': sha(AG / 'long_tool' / 'longtool.py'), 'longlib.py': sha(AG / 'long_base_v3' / 'longlib.py')},
           ret20_bitwise=RET20_BITWISE, path_keys=KEYS, main_path=MAINP, segs=SEGS)

# ---------------------------------------------------------------- 驗收
acc = {}
base = run()
res['engine_sha'] = base.meta['engine_sha']
n0 = base.nav
acc['A0_base'] = dict(final=float(n0.iloc[-1]), CAGR_cal_full=float(K.cagr(n0, n0.index[0], n0.index[-1])), maxDD=float((n0 / n0.cummax() - 1).min()),
                      n_trades=int(len(base.trades)), n_closed=int((base.trades['why'] != 'open_end').sum()))
b3 = LB.load_base('v3')['navC']
acc['A0_base_vs_long_base_v3'] = dict(same_index=bool(b3.index.equals(n0.index)), n_days=int(len(b3)),
                                      n_diff_cents=int((b3.round(2).to_numpy() != n0.round(2).to_numpy()).sum()), max_abs_diff=float((b3 - n0).abs().max()))
r = run(selector=lambda c: None)
acc['A1_selector_none'] = dict(bitwise=bool(np.array_equal(r.nav.to_numpy(), n0.to_numpy())), max_abs_diff=float((r.nav - n0).abs().max()))
del r
tl = []
r = run(selector=make_selector(*CUR, ties=tl))
cols = ['sig_date', 'ent_date', 'exit_date', 'code', 'shares', 'why']
cols = [c for c in cols if c in r.trades.columns and c in base.trades.columns]
acc['A2_current_cell_vs_base'] = dict(bitwise_vs_run=bool(np.array_equal(r.nav.to_numpy(), n0.to_numpy())), max_abs_diff_vs_run=float((r.nav - n0).abs().max()),
                                      n_diff_cents_vs_long_base_v3=int((b3.round(2).to_numpy() != r.nav.round(2).to_numpy()).sum()),
                                      max_abs_diff_vs_long_base_v3=float((b3 - r.nav).abs().max()),
                                      trades_equal=bool(len(r.trades) == len(base.trades) and r.trades[cols].reset_index(drop=True).equals(base.trades[cols].reset_index(drop=True))),
                                      signals_equal=bool([x['targets'] for x in r.signals] == [x['targets'] for x in base.signals]), boundary_ties=tl)
del r
p_base = T.paths20()
p_cur = T.paths20(factory=lambda: dict(selector=make_selector(*CUR)))
acc['A3_paths20_current_vs_base'] = dict(n_paths=len(p_base['paths']), all_final_equal=bool(all(p_base['paths'][k]['final_nav'] == p_cur['paths'][k]['final_nav'] for k in p_base['paths'])),
                                         cagr_full_median_base=p_base['cagr_full_median'], cagr_full_median_cur=p_cur['cagr_full_median'])
acc['ok'] = bool(acc['A0_base_vs_long_base_v3']['n_diff_cents'] == 0 and acc['A1_selector_none']['bitwise'] and acc['A2_current_cell_vs_base']['bitwise_vs_run']
                 and acc['A2_current_cell_vs_base']['n_diff_cents_vs_long_base_v3'] == 0 and acc['A2_current_cell_vs_base']['trades_equal']
                 and acc['A2_current_cell_vs_base']['signals_equal'] and acc['A3_paths20_current_vs_base']['all_final_equal'])
res['acceptance'] = acc
print('acceptance ok =', acc['ok'], f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
if not DRY:
    assert acc['ok'], '驗收失敗：停止、不報結果（' + json.dumps(acc, ensure_ascii=False, default=str)[:800] + '）'

# ---------------------------------------------------------------- 45 格 × 20 條路徑（v3、嚴成本、B2）；依門檻分 5 批，每批 9 格，跑完釋放
PATHS, NAVS, MAIN, TIES, LISTS = {}, {}, {}, {}, {}
IDX_NAV = n0.index
BENCH = n0.copy()
E50 = T.bench_nav(1e6)
for bi, g in enumerate(GATES):
    for L in LBS:
        for D in DEPTHS:
            k = cid((g, L, D)); PATHS[k] = {}; NAVS[k] = {}; TIES[k] = {}
            for s in SHIFTS:
                for cap in CAPS:
                    tl = [] if cap == 1e6 else None
                    r = run(shift=s, capital=cap, selector=make_selector(g, L, D, ties=tl))
                    assert r.nav.index.equals(IDX_NAV)
                    pk = PKEY(cap, s)
                    PATHS[k][pk] = pstats(r); NAVS[k][pk] = r.nav.to_numpy().copy()
                    if tl is not None:
                        TIES[k][str(s)] = tl
                    if pk == MAINP:
                        rep = T.report(r, N_TRIALS, bench=BENCH)
                        MAIN[k] = dict(brief=T.brief(rep, keys=('CAGR', 'CAGR_cal', 'maxDD', 'sharpe', 'calmar', 'dsr')), vs_base=rep['vs_bench'],
                                       stats={x: r.stats[x] for x in ('n_buy', 'blk_limup', 'blk_lot', 'blk_min', 'shrunk', 'sell_defer_limdn') if x in r.stats})
                        LISTS[k] = list_stats(r)
                        del rep
                    del r
    gc.collect()
    print(f'batch {bi + 1}/5 g={g:.2f} done', f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
acc['A4_mainloop_current_equals_paths20'] = bool(all(PATHS[CK][p]['final'] == p_cur['paths'][p]['final_nav'] for p in KEYS))
if not DRY:
    assert acc['A4_mainloop_current_equals_paths20'], '主迴圈現行格與 paths20 不一致'


# ---------------------------------------------------------------- 彙總（PREREG 第七節）
def med_of(k, seg, f='CAGR'):
    return float(np.median([PATHS[k][p][seg][f] for p in KEYS]))


def family(members, seg, name, f='CAGR'):
    meds = {k: med_of(k, seg, f) for k in members}
    dds = {k: med_of(k, seg, 'maxDD') for k in members}
    fm = float(np.median(list(meds.values())))
    rank = 1 + sum(v > meds[CK] for v in meds.values())
    rank_dd = 1 + sum(v > dds[CK] for v in dds.values())
    allp = np.array([PATHS[k][p][seg][f] for k in members for p in KEYS])
    p3 = (meds[CK] - fm) * 100
    o = dict(name=name, seg=seg, field=f, n=len(members), current_median=meds[CK], current_rank=int(rank), current_rank_dd=int(rank_dd), family_median=fm,
             family_min=float(min(meds.values())), family_max=float(max(meds.values())), best=max(meds, key=meds.get), worst=min(meds, key=meds.get),
             all_paths_median=float(np.median(allp)), all_paths_p10=float(np.percentile(allp, 10)), n_all_paths=int(len(allp)),
             current_minus_median_pp=float(p3), verdict='偏樂觀（被挑過）' if p3 >= 3 else '沒被挑過', boundary=bool(2.995 <= p3 < 3.005))
    if len(members) == 45:
        o['is_best'] = '是' if rank == 1 else ('前段' if rank <= 11 else '不是')
    return o


SUBS = dict(main45=(ALLK, '主：門檻 × 回看期 × 深度 45 格'),
            A15=([cid((g, L, 10)) for g in GATES for L in LBS], '次要 A：門檻 × 回看期 15 格（D＝10）'),
            B3=([cid((0.10, 20, D)) for D in DEPTHS], '次要 B：深度 3 格（g＝10%、L＝20）'),
            gate5=([cid((g, 20, 10)) for g in GATES], '次要：門檻線 5 格（L＝20、D＝10）'),
            lb3=([cid((0.10, L, 10)) for L in LBS], '次要：回看期線 3 格（g＝10%、D＝10）'))
NB = [cid(c) for c in ((0.05, 20, 10), (0.15, 20, 10), (0.10, 10, 10), (0.10, 40, 10), (0.10, 20, 8), (0.10, 20, 12))]
FAM = {}
for seg in SEGS:
    FAM[seg] = {n: family(m, seg, t) for n, (m, t) in SUBS.items()}
    nbd = {k: (med_of(CK, seg) - med_of(k, seg)) * 100 for k in NB}
    FAM[seg]['neighbours'] = dict(current_minus_neighbour_pp=nbd, isolated_peak=bool(all(v >= 2 for v in nbd.values())))
FAM['valid_cal'] = {n: family(m, 'valid', t, f='CAGR_cal') for n, (m, t) in SUBS.items()}    # 與原 S46（2019 起日曆天年化）對照用（描述）
FAM['full_cal'] = {'main45': family(ALLK, 'full', SUBS['main45'][1], f='CAGR_cal')}

vt, vv = FAM['train']['main45']['verdict'], FAM['valid']['main45']['verdict']
if vt.startswith('偏樂觀') and vv.startswith('偏樂觀'):
    verdict = '偏樂觀（被挑過）：訓練段與驗證段都達標'
elif not vt.startswith('偏樂觀') and not vv.startswith('偏樂觀'):
    verdict = '沒被挑過：訓練段與驗證段都未達 3 個百分點'
else:
    verdict = f'兩段不一致（訓練：{vt}；驗證：{vv}）'
use_family = not verdict.startswith('沒被挑過')
expect = dict(rule='主判定為「偏樂觀」或「兩段不一致」→ 參考預期改用家族 900 條路徑中位數（附第 10 百分位）；「沒被挑過」→ 用現行 20 條路徑中位數',
              use_family=use_family,
              valid=dict(value=FAM['valid']['main45']['all_paths_median'] if use_family else FAM['valid']['main45']['current_median'],
                         p10=FAM['valid']['main45']['all_paths_p10']),
              full=dict(value=FAM['full']['main45']['all_paths_median'] if use_family else FAM['full']['main45']['current_median'],
                        p10=FAM['full']['main45']['all_paths_p10']))


def seg_label(npos, med):
    return '好' if (npos >= 15 and med >= 2) else ('差' if (npos <= 5 and med <= -2) else '差不多')


VS = {}
for k in ALLK:
    o = {}
    for seg in SEGS:
        d = np.array([PATHS[k][p][seg]['CAGR'] - PATHS[CK][p][seg]['CAGR'] for p in KEYS]) * 100
        dd = np.array([PATHS[k][p][seg]['maxDD'] - PATHS[CK][p][seg]['maxDD'] for p in KEYS]) * 100
        npos, med = int((d > 1e-9).sum()), float(np.median(d))
        o[seg] = dict(n_pos=npos, median_pp=med, maxdd_median_pp=float(np.median(dd)), n_dd_shallower=int((dd > 1e-9).sum()), label=seg_label(npos, med))
    lt, lv = o['train']['label'], o['valid']['label']
    o['label'] = '現行' if k == CK else ('比現行好（訓練、驗證都達標）' if (lt == '好' and lv == '好') else
                                      ('比現行差（訓練、驗證都達標）' if (lt == '差' and lv == '差') else f'差不多／不一致（訓練{lt}、驗證{lv}）'))
    VS[k] = o
label_counts = Counter(VS[k]['label'] if not VS[k]['label'].startswith('差不多') else '差不多／不一致' for k in ALLK if k != CK)

CELLSUM = {}
for k, c in zip(ALLK, CELLS):
    CELLSUM[k] = dict(gate=c[0], lookback=c[1], depth=c[2],
                      path_median={seg: med_of(k, seg) for seg in SEGS}, path_median_cal={seg: med_of(k, seg, 'CAGR_cal') for seg in ('valid', 'full')},
                      path_p10={seg: float(np.percentile([PATHS[k][p][seg]['CAGR'] for p in KEYS], 10)) for seg in SEGS},
                      path_min={seg: float(min(PATHS[k][p][seg]['CAGR'] for p in KEYS)) for seg in SEGS},
                      path_max={seg: float(max(PATHS[k][p][seg]['CAGR'] for p in KEYS)) for seg in SEGS},
                      maxdd_median={seg: med_of(k, seg, 'maxDD') for seg in SEGS},
                      maxdd_worst={seg: float(min(PATHS[k][p][seg]['maxDD'] for p in KEYS)) for seg in SEGS},
                      bears_median={b: float(np.median([PATHS[k][p]['bears'][b] for p in KEYS])) for b in BEAR_KEYS},
                      avg_npos_median=float(np.median([PATHS[k][p]['avg_npos'] for p in KEYS])),
                      n_closed_median=float(np.median([PATHS[k][p]['n_closed'] for p in KEYS])),
                      main=MAIN[k], lists_shift0=LISTS[k], vs_current=VS[k],
                      boundary_ties_n={s: len(v) for s, v in TIES[k].items()})

# 七段空頭（主路徑）
s139 = json.loads((AG / 'long_base_v3' / 's139_on_v3.json').read_text())['tables']['v3|strict|A']
rep_cur = T.report(base, N_TRIALS, bench='0050')                 # 原版＝主格（驗收 A2 逐位相同）
bears_tab = dict(current_v3={b: MAIN[CK]['brief']['bears'][b] for b in BEAR_KEYS},
                 e0050={b: round(rep_cur['bench']['bears'][b]['mdd'] * 100, 2) for b in BEAR_KEYS},
                 S139_A_v3_file=s139['bears'], S139_A_v3_given=dict(zip(BEAR_KEYS, S139_GIVEN['bears'])),
                 S139_A_v3_file_full=s139['seg']['全期'],
                 family_main_path_median={b: round(float(np.median([MAIN[k]['brief']['bears'][b] for k in ALLK])), 2) for b in BEAR_KEYS},
                 family_main_path_min={b: round(float(min(MAIN[k]['brief']['bears'][b] for k in ALLK)), 2) for b in BEAR_KEYS},
                 family_main_path_max={b: round(float(max(MAIN[k]['brief']['bears'][b] for k in ALLK)), 2) for b in BEAR_KEYS},
                 family_900_paths_median={b: round(float(np.median([PATHS[k][p]['bears'][b] for k in ALLK for p in KEYS])) * 100, 2) for b in BEAR_KEYS},
                 current_20_paths_median={b: round(CELLSUM[CK]['bears_median'][b] * 100, 2) for b in BEAR_KEYS})
bears_tab['S139_given_matches_file'] = bool(all(abs(bears_tab['S139_A_v3_file'][b] - bears_tab['S139_A_v3_given'][b]) < 0.006 for b in BEAR_KEYS))
e50_full = dict(seg={s: {kk: rep_cur['bench']['seg'][s][kk] for kk in ('CAGR', 'CAGR_cal', 'maxDD')} for s in rep_cur['bench']['seg']},
                tv={s: {kk: rep_cur['bench']['train_valid'][s][kk] for kk in ('CAGR', 'CAGR_cal', 'maxDD')} for s in rep_cur['bench']['train_valid']})
main_report_current = dict(seg=rep_cur['seg'], train_valid=rep_cur['train_valid'], bears=rep_cur['bears'], yearly=rep_cur['yearly'])
del rep_cur

# 前 5 名格（訓練段、驗證段各依 20 條路徑中位數）
top_train = [k for k in sorted(ALLK, key=lambda k: -med_of(k, 'train')) if k != CK][:5]
top_valid = [k for k in sorted(ALLK, key=lambda k: -med_of(k, 'valid')) if k != CK][:5]
top_full = [k for k in sorted(ALLK, key=lambda k: -med_of(k, 'full')) if k != CK][:5]
SAVE = [CK] + list(dict.fromkeys(top_train + top_valid + top_full))
top_reports = {}
for k in dict.fromkeys(top_train + top_valid + top_full):
    top_reports[k] = MAIN[k]

# ---------------------------------------------------------------- 敏感度（主路徑 100 萬、位移 0；45 格各 1 次）
SENS = {}
for ver, cost, rule, tx in (('v2', 'strict', 'B2', False), ('v3', 'x2', 'B2', False), ('v3', 'strict', 'MASK', False), ('v3', 'strict', 'B2', True)):
    key = f'{ver}|{cost}|{rule}' + ('|平手不通過' if tx else '')
    b = run(version=ver, cost=cost, rule=rule)
    cells = {}
    for k, c in zip(ALLK, CELLS):
        r = run(version=ver, cost=cost, rule=rule, selector=make_selector(*c, tie_excluded=tx))
        st = pstats(r)
        if k == CK:
            st['equals_nohook_base'] = bool(np.array_equal(r.nav.to_numpy(), b.nav.to_numpy()))
        cells[k] = st
        del r
    o = dict(cells=cells)
    for seg in ('train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812'):
        v = {k: cells[k][seg]['CAGR'] for k in ALLK}
        fm = float(np.median(list(v.values())))
        o[seg] = dict(current=v[CK], family_median=fm, p3_pp=(v[CK] - fm) * 100, rank=int(1 + sum(x > v[CK] for x in v.values())),
                      verdict='偏樂觀（被挑過）' if (v[CK] - fm) * 100 >= 3 else '沒被挑過')
    SENS[key] = o
    del b; gc.collect()
    print('sens', key, f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
o = {}
for seg in ('train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812'):
    v = {k: PATHS[k][MAINP][seg]['CAGR'] for k in ALLK}
    fm = float(np.median(list(v.values())))
    o[seg] = dict(current=v[CK], family_median=fm, p3_pp=(v[CK] - fm) * 100, rank=int(1 + sum(x > v[CK] for x in v.values())),
                  verdict='偏樂觀（被挑過）' if (v[CK] - fm) * 100 >= 3 else '沒被挑過')
SENS['v3|strict|B2（主路徑口徑，對照用）'] = o

# ---------------------------------------------------------------- 原 S46 並列（原 2015-07 起正式引擎；2019 起日曆天年化 20 條中位數）
orig = json.loads((AG / 's46_momentum_gate_family' / 'results.json').read_text())
om = {k: orig['cells'][k]['path']['median'] for k in ALLK}
lv = {k: CELLSUM[k]['path_median_cal']['valid'] for k in ALLK}
lt = {k: CELLSUM[k]['path_median']['train'] for k in ALLK}
rk = lambda d: pd.Series(d).rank(ascending=False, method='min')
orig_cmp = dict(orig_main45=orig['families']['main45'], orig_label_counts=orig['label_counts'],
                spearman_orig_vs_long_valid_cal=float(pd.Series(om).rank().corr(pd.Series(lv).rank())),
                spearman_orig_vs_long_train=float(pd.Series(om).rank().corr(pd.Series(lt).rank())),
                cells={k: dict(orig_2019_cal_median=om[k], orig_rank=int(rk(om)[k]), long_valid_cal_median=lv[k], long_valid_rank=int(rk(lv)[k]),
                               long_train_median=lt[k], long_train_rank=int(rk(lt)[k]), orig_label=orig['cells'][k]['vs_current']['label']) for k in ALLK})

res.update(acceptance=acc, families=FAM, verdict=verdict, expectation=expect, label_counts=dict(label_counts), cells=CELLSUM,
           top=dict(train=top_train, valid=top_valid, full=top_full, saved_paths=SAVE, main_reports=top_reports),
           main_report_current=main_report_current, bears_table=bears_tab, e0050=e50_full, sensitivity=SENS, orig_s46=orig_cmp,
           boundary_ties=TIES, paths=PATHS, hook_warning_counts_total=dict(WARN), hook_warning_runs=WARN_RUNS, n_runs=RUNS[0])

# ---------------------------------------------------------------- 寫檔
nm = pd.DataFrame({'base_v3_nohook': n0.to_numpy(), 'e0050': E50.reindex(IDX_NAV).to_numpy()}, index=IDX_NAV)
for k in ALLK:
    nm[k] = NAVS[k][MAINP]
nm.index.name = 'date'
nm.to_csv(OUTDIR / 'nav_main.csv.gz', float_format='%.6f')
npth = pd.DataFrame({f'{k}|{p}': NAVS[k][p] for k in SAVE for p in KEYS}, index=IDX_NAV)
npth.index.name = 'date'
npth.to_csv(OUTDIR / 'nav_paths_v3.csv.gz', float_format='%.6f')
res['meta'] = dict(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss(), n_runs=RUNS[0], nav_main_cols=list(nm.columns), nav_paths_cols_n=int(npth.shape[1]))
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=lambda x: x.item() if hasattr(x, 'item') else str(x)))
print('verdict:', verdict)
print('done', res['meta'], flush=True)
