#!/usr/bin/env python3
"""LONG-S8：原 S8「壓回撤：單檔上限／衛星比例」改套現行 W10_70，2008-01～2026-10 長期帳戶重跑。
用法：python3 -I -B run_long_s8.py   （只跑一次：results.json 已存在就拒跑；啟動時核對 PREREG.txt 與本檔 sha256）
規格與判定見 PREREG.txt。用 agents/long_tool/longtool.py（不改工具、不改任何既有檔）。掛勾程式碼全部在本檔（make_cap）。"""
import sys, json, time, hashlib, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert not (HERE / 'results.json').exists(), 'results.json 已存在：本題 run 只跑一次'
assert sha(HERE / 'PREREG.txt') == (HERE / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與登記的 sha256 不符'
_code = dict(l.split()[::-1] for l in (HERE / 'CODE.sha256').read_text().splitlines() if l.strip())
assert _code.get('run_long_s8.py') == sha(Path(__file__)), '程式與 CODE.sha256 不符'

sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                           # noqa: E402
LB = T.LB
t_start = time.time()

N_LEDGER, N_RESERVE, N_CELLS = 4270, 0, 5
N_TRIALS = N_LEDGER + N_RESERVE + N_CELLS                      # 4,275（PREREG 第五節）
_last = (AG / 'data_monitor' / 'trial_ledger.csv').read_text().strip().splitlines()[-1].split(',')
assert int(_last[2]) == N_LEDGER, f'trial_ledger 最後一列不是 {N_LEDGER}：{_last}'

P, U = T.panel()
T0 = int(P.t0)

CUR = 'W10_70'
CELLS = ['C08', 'C06', 'C05', 'C04', 'S60']
MAIN = 'C06'
CFGS = [CUR] + CELLS
CAPS = dict(C08=0.08, C06=0.06, C05=0.05, C04=0.04)


def make_cap(cap):
    """工廠函式（每次 run／每條路徑重建）。size(c)＝min(c.u, cap × 前一天收盤淨值)。
    只讀 c.u（金額基準）與 c.nav_hist[-1]；不讀 cash、v50、B、eq、sv、navO（README 第十節規則 6）。
    cnt['bind']：u 大於上限的次數，只計數、不影響回傳值。"""
    cnt = dict(calls=0, bind=0, cap=cap)

    def size(c):
        nv = float(c.nav_hist[-1])
        if not (np.isfinite(nv) and nv > 0):
            raise RuntimeError(f'K4：nav_hist[-1] 不是正的有限值（{c.date}）')
        lim = cap * nv
        cnt['calls'] += 1
        if c.u > lim:
            cnt['bind'] += 1
        return min(c.u, lim)
    return size, cnt


def run_cfg(cfg, **kw):
    """回傳 (Result, 綁到計數或 None)。"""
    if cfg == CUR:
        return T.run(**kw), None
    if cfg == 'S60':
        return T.run(sat_w=0.6, **kw), None
    f, cnt = make_cap(CAPS[cfg])
    return T.run(size=f, **kw), cnt


def same(a, b):
    return bool(np.array_equal(a.nav.to_numpy(), b.nav.to_numpy()) and len(a.trades) == len(b.trades))


# ------------------------------------------------------------------ 驗收（只比陣列與計數，不印報酬）
acc = {}
base_main = T.run()
for (ver, cst), r in ((('v3', 'strict'), base_main), (('v3', 'x2'), None), (('v2', 'strict'), None)):
    if r is None:
        r = T.run(version=ver, cost=cst)
    b = LB.load_base(ver, cst)
    d = r.daily
    assert len(d) == len(b) == 4618 and (d.index == b.index).all()
    nd = int((d['navC'].round(2) != b['navC'].round(2)).sum())
    ro = d['navO'].iloc[1:].to_numpy(); bo = b['navO'].iloc[1:].to_numpy()
    rel_o = float(np.nanmax(np.abs(ro / bo - 1)))
    rel_s = float(np.nanmax(np.abs(d['stockfrac'].to_numpy() - b['stockfrac'].to_numpy())))
    acc[f'K0_{ver}_{cst}'] = dict(navC_days_diff=nd, navO_maxrel=rel_o, stockfrac_maxabs=rel_s, final=round(float(r.nav.iloc[-1]), 2))
    assert nd == 0 and rel_o < 1e-12 and rel_s < 1e-12, f'驗收 K0 {ver} {cst} 失敗'
    if r is not base_main:
        del r
    gc.collect()
assert acc['K0_v3_strict']['final'] == 52939143.42, '驗收 K0 期末不符'
r = T.run(size=lambda c: c.u)
acc['K1_identity_bitwise'] = same(r, base_main)
acc['K1_minfrac_eq_engine'] = int(r.hook_warning_counts.get('size_min_frac_skip', 0)) == int(r.stats['blk_min'])
acc['K1_hook_warning_counts'] = dict(r.hook_warning_counts)
assert acc['K1_identity_bitwise'] and acc['K1_minfrac_eq_engine'], '驗收 K1 失敗'
del r
for cap in (0.10, 0.12):
    f, cnt = make_cap(cap)
    r = T.run(size=f)
    acc[f'K2_cap{int(cap * 100)}_bitwise'] = same(r, base_main)
    acc[f'K2_cap{int(cap * 100)}_bind'] = cnt['bind']
    acc[f'K2_cap{int(cap * 100)}_calls'] = cnt['calls']
    assert acc[f'K2_cap{int(cap * 100)}_bitwise'] and cnt['bind'] == 0, f'驗收 K2 {cap} 失敗'
    del r
f1, _ = make_cap(0.06); f2, _ = make_cap(0.06)
r1 = T.run(size=f1); r2 = T.run(size=f2)
acc['K5_factory_repeat_bitwise'] = same(r1, r2)
assert acc['K5_factory_repeat_bitwise'], '驗收 K5 失敗'
del r1, r2; gc.collect()
acc['ok_pre'] = True
print('驗收 K0～K2、K5 通過', json.dumps(acc, ensure_ascii=False), f'{time.time()-t_start:.0f}s', T.rss_mb(), 'MB', flush=True)

# ------------------------------------------------------------------ 主口徑 20 條路徑（v3、嚴成本、B2）
TV = dict(train=('2008-01', '2018-12'), valid=('2019-01', '2026-10'), p1=('2008-01', '2015-06'), p2=('2015-07', '2018-12'),
          full=('2008-01', '2026-10'), since1507=('2015-07', '2026-10'))


def path_metrics(nav):
    o = {}
    for k, (a, b) in TV.items():
        w = LB.window(nav, a, b)
        o[k] = dict(CAGR=w['CAGR'], maxDD=w['maxDD'], calmar=w['calmar'], sharpe=w['sharpe'])
    o['full']['CAGR_cal'] = LB.window(nav, '2008-01', '2026-10')['CAGR_cal']
    o['bears'] = {k: v['mdd'] for k, v in LB.bears(nav).items()}
    return o


def k3_check(r, cap):
    """每筆買進「股數 × 開盤價」≤ cap × 前一天收盤淨值 ＋ 1 元（原 S8 A4 定義）；另記 cost（含費用）超過上限的筆數與最大比值（描述）。"""
    nv = r.nav.to_numpy()
    tr = r.trades
    et = tr['ent_t'].to_numpy().astype(int)
    prev = nv[et - 1 - T0]
    o = np.array([P.O[t, P.ci[str(c)]] for t, c in zip(et, tr['code'])], float)
    shxo = tr['shares'].to_numpy().astype(float) * o
    assert np.isfinite(shxo).all()
    viol = int((shxo > cap * prev + 1.0).sum())
    cst = tr['cost'].to_numpy()
    return dict(n=int(len(tr)), violations=viol, max_shxo_over_cap=float((shxo / (cap * prev)).max()),
                cost_over_cap_n=int((cst > cap * prev + 1.0).sum()), cost_over_cap_max_yuan=float((cst - cap * prev).max()),
                max_cost_over_prevnav=float((cst / prev).max()))


def per_stock_weight(r):
    d = r.daily
    m = d['npos'] > 0
    return dict(avg_stockfrac=float(d['stockfrac'].mean()), avg_npos=float(d['npos'].mean()),
                avg_weight_per_stock=float((d['stockfrac'][m] / d['npos'][m]).mean()))


PATHS = {}; NAVP = {}; MAINRES = {}; BIND = {}; K3 = {}
for cfg in CFGS:
    PATHS[cfg] = {}
    for s in (0, 1, 2, 3):
        for cap in (6e5, 8e5, 1e6, 1.5e6, 2e6):
            r, cnt = run_cfg(cfg, shift=s, capital=cap)
            key = f'{int(cap / 1e4)}萬|+{s}'
            m = path_metrics(r.nav)
            m.update(n_trades=int(len(r.trades)), hook_warning_counts=dict(r.hook_warning_counts), final_nav=float(r.nav.iloc[-1]),
                     bind=(dict(cnt) if cnt else None))
            if cfg in CAPS:
                kk = k3_check(r, CAPS[cfg])
                m['k3'] = kk
                assert kk['violations'] == 0, f'驗收 K3 {cfg} {key} 失敗'
            PATHS[cfg][key] = m
            NAVP[f'{cfg}|{key}'] = r.nav.round(2)
            if s == 0 and cap == 1e6:
                MAINRES[cfg] = r
                BIND[cfg] = dict(cnt) if cnt else None
                if cfg in CAPS:
                    K3[cfg] = m['k3']
            else:
                del r
            gc.collect()
    print('路徑', cfg, f'{time.time()-t_start:.0f}s', T.rss_mb(), 'MB', flush=True)
acc['K3'] = K3
acc['K3_all_paths_ok'] = True
acc['K4_ok'] = True
acc['ok'] = True
KEYS = list(PATHS[CUR])

# ------------------------------------------------------------------ 主跑 report＋敏感度
REPORTS = {}; NAVM = {}; MAINSTATS = {}
VARIANTS = [('v3_strict', dict()), ('v3_x2', dict(cost='x2')), ('v2_strict', dict(version='v2'))]
for vname, vkw in VARIANTS:
    for cfg in CFGS:
        if vname == 'v3_strict':
            r, cnt = MAINRES[cfg], BIND[cfg]
        else:
            r, cnt = run_cfg(cfg, **vkw)
        rep = T.report(r, N_TRIALS, bench='base')
        REPORTS[f'{cfg}|{vname}'] = rep
        NAVM[f'{cfg}|{vname}'] = r.nav.round(2)
        MAINSTATS[f'{cfg}|{vname}'] = dict(n_trades=int(len(r.trades)), hook_warning_counts=dict(r.hook_warning_counts), bind=(dict(cnt) if cnt else None),
                                           stats={k: r.stats[k] for k in ('n_buy', 'blk_limup', 'blk_lot', 'blk_min', 'blk_nocash', 'skip_cash', 'shrunk', 'rb_up', 'rb_down', 'rb_trim_days', 'e50_orders') if k in r.stats},
                                           weight=per_stock_weight(r), final_nav=float(r.nav.iloc[-1]),
                                           meta={k: v for k, v in r.meta.items() if k not in ('runtime_s', 'maxrss_mb')})
        if vname != 'v3_strict':
            del r
        gc.collect()
    print('敏感度', vname, f'{time.time()-t_start:.0f}s', T.rss_mb(), 'MB', flush=True)
REP0050 = T.report(T.bench_nav(), N_TRIALS, bench=None)
HOOKW_TOTAL = {}
for d in list(MAINSTATS.values()) + [m for c in PATHS.values() for m in c.values()]:
    for k, v in d['hook_warning_counts'].items():
        HOOKW_TOTAL[k] = HOOKW_TOTAL.get(k, 0) + int(v)

# ------------------------------------------------------------------ 判定（PREREG 第六節）
TRK, VAK = '訓練_2008-01～2018-12', '驗證_2019-01～2026-10'


def judge(cfg, vname='v3_strict'):
    vb = REPORTS[f'{cfg}|{vname}']['vs_bench']['train_valid']
    dd_tr, dd_va = vb[TRK]['maxDD_pp'], vb[VAK]['maxDD_pp']
    cg_tr, cg_va = vb[TRK]['CAGR_pp'], vb[VAK]['CAGR_pp']
    o = dict(train_maxDD_pp=dd_tr, valid_maxDD_pp=dd_va, train_CAGR_pp=cg_tr, valid_CAGR_pp=cg_va,
             item1=bool(dd_tr >= 1.0 and dd_va >= 1.0), item2=bool(cg_tr >= -3.0 and cg_va >= -3.0))
    if vname == 'v3_strict':
        dD = np.array([(PATHS[cfg][p]['full']['maxDD'] - PATHS[CUR][p]['full']['maxDD']) * 100 for p in KEYS])
        dR = np.array([(PATHS[cfg][p]['full']['CAGR'] - PATHS[CUR][p]['full']['CAGR']) * 100 for p in KEYS])
        o.update(paths_full_maxdd_n_shallower=int((dD > 1e-9).sum()), paths_full_maxdd_diff_median_pp=float(np.median(dD)),
                 paths_full_cagr_n_higher=int((dR > 1e-9).sum()), paths_full_cagr_diff_median_pp=float(np.median(dR)))
        o['item3'] = bool(o['paths_full_maxdd_n_shallower'] >= 15)
        o['pass_all'] = bool(o['item1'] and o['item2'] and o['item3'])
    return o


JUDGE = {c: judge(c) for c in CELLS}
JUDGE_SENS = {v: {c: judge(c, v) for c in CELLS} for v in ('v3_x2', 'v2_strict')}
PRIMARY = dict(cell=MAIN, **JUDGE[MAIN])
PRIMARY['verdict'] = ('能：長期支持在 W10_70 上加單檔上限 6%（列為後續候選，仍不改 SURGE 正式規則）' if JUDGE[MAIN]['pass_all'] else '不能')

# 保住率、效率
SEGK = {'train': TRK, 'valid': VAK}
R50 = REP0050
RETAIN = {}; EFF = {}
for c in CELLS:
    rc, rb = REPORTS[f'{c}|v3_strict'], REPORTS[f'{CUR}|v3_strict']
    RETAIN[c] = dict(full=(rc['seg']['全期']['CAGR'] - R50['seg']['全期']['CAGR']) / (rb['seg']['全期']['CAGR'] - R50['seg']['全期']['CAGR']),
                     valid=(rc['train_valid'][VAK]['CAGR'] - R50['train_valid'][VAK]['CAGR']) / (rb['train_valid'][VAK]['CAGR'] - R50['train_valid'][VAK]['CAGR']),
                     train=(rc['train_valid'][TRK]['CAGR'] - R50['train_valid'][TRK]['CAGR']) / (rb['train_valid'][TRK]['CAGR'] - R50['train_valid'][TRK]['CAGR']))
    e = {}
    for nm, blk in (('train', rc['vs_bench']['train_valid'][TRK]), ('valid', rc['vs_bench']['train_valid'][VAK]), ('full', rc['vs_bench']['seg']['全期'])):
        e[nm] = dict(CAGR_pp=blk['CAGR_pp'], maxDD_pp=blk['maxDD_pp'], cost_per_pp_dd=(-blk['CAGR_pp'] / blk['maxDD_pp']) if blk['maxDD_pp'] > 1e-9 else None)
    EFF[c] = e

# C06 對 S60（逐條配對）
C6S60 = {}
for seg in ('train', 'valid', 'full'):
    dR = np.array([(PATHS['C06'][p][seg]['CAGR'] - PATHS['S60'][p][seg]['CAGR']) * 100 for p in KEYS])
    dD = np.array([(PATHS['C06'][p][seg]['maxDD'] - PATHS['S60'][p][seg]['maxDD']) * 100 for p in KEYS])
    C6S60[seg] = dict(cagr_diff_median_pp=float(np.median(dR)), cagr_n_c06_higher=int((dR > 1e-9).sum()),
                      maxdd_diff_median_pp=float(np.median(dD)), maxdd_n_c06_shallower=int((dD > 1e-9).sum()))

# 20 條統計
PATHMED = {}
for c in CFGS:
    PATHMED[c] = {}
    for seg in TV:
        cg = [PATHS[c][p][seg]['CAGR'] for p in KEYS]; md = [PATHS[c][p][seg]['maxDD'] for p in KEYS]
        PATHMED[c][seg] = dict(CAGR_median=float(np.median(cg)), CAGR_min=float(min(cg)), CAGR_max=float(max(cg)),
                               maxDD_median=float(np.median(md)), maxDD_worst=float(min(md)), maxDD_best=float(max(md)))
    PATHMED[c]['full']['CAGR_cal_median'] = float(np.median([PATHS[c][p]['full']['CAGR_cal'] for p in KEYS]))
    PATHMED[c]['bears_median'] = {b: float(np.median([PATHS[c][p]['bears'][b] for p in KEYS])) for b in LB.BEARS}
    PATHMED[c]['hook_warning_total'] = {}
    for p in KEYS:
        for k, v in PATHS[c][p]['hook_warning_counts'].items():
            PATHMED[c]['hook_warning_total'][k] = PATHMED[c]['hook_warning_total'].get(k, 0) + int(v)

# 每檔重量 vs 20 條中位數 MDD（描述）
WREL = dict(points={})
xs = []; ys_full = []; ys_1507 = []; ys_valid = []
for c in CFGS:
    w = MAINSTATS[f'{c}|v3_strict']['weight']['avg_weight_per_stock'] * 100
    WREL['points'][c] = dict(weight_pct=w, full=PATHMED[c]['full']['maxDD_median'] * 100, since1507=PATHMED[c]['since1507']['maxDD_median'] * 100,
                             valid=PATHMED[c]['valid']['maxDD_median'] * 100)
    xs.append(w); ys_full.append(WREL['points'][c]['full']); ys_1507.append(WREL['points'][c]['since1507']); ys_valid.append(WREL['points'][c]['valid'])
for nm, ys in (('full', ys_full), ('since1507', ys_1507), ('valid', ys_valid)):
    b1, b0 = np.polyfit(xs, ys, 1)
    rr = np.corrcoef(xs, ys)[0, 1] ** 2
    WREL[nm] = dict(intercept=float(b0), slope=float(b1), r2=float(rr))
WREL['orig_s8_rule'] = dict(note='原 S8（2015-07 起、S26 後）：20 條中位數 MDD ≈ −22.28 − 1.642 × 每檔％（R² 0.926）；複製員版 −23.1 − 1.58 ×',
                            pred_since1507={c: -22.28 - 1.642 * WREL['points'][c]['weight_pct'] for c in CFGS})

print('判定', json.dumps(PRIMARY, ensure_ascii=False), f'{time.time()-t_start:.0f}s', flush=True)

# ------------------------------------------------------------------ 輸出
pd.DataFrame(NAVM).to_csv(HERE / 'nav_main.csv.gz', index_label='date')
pd.DataFrame(NAVP).to_csv(HERE / 'nav_paths_v3.csv.gz', index_label='date')
res = dict(id='LONG-S8', prereg_sha256=sha(HERE / 'PREREG.txt'), code_sha256=sha(Path(__file__)), n_trials=N_TRIALS,
           n_trials_note=f'{N_LEDGER}（trial_ledger 最後一列 LONG-S57；S23、S57 已登錄）＋本題 {N_CELLS} 格；總監依實際更正',
           cells=CELLS, main=MAIN, caps=CAPS, acceptance=acc, primary=PRIMARY, judge=JUDGE, judge_sensitivity=JUDGE_SENS,
           retention=RETAIN, efficiency=EFF, c06_vs_s60=C6S60, path_medians=PATHMED, weight_vs_maxdd=WREL,
           reports=REPORTS, report_0050=REP0050, main_stats=MAINSTATS, hook_warning_total=HOOKW_TOTAL,
           paths=PATHS, path_keys=KEYS, engine_sha=T.SRC_SHA, runtime_s=round(time.time() - t_start, 1), maxrss_mb=T.rss_mb())
(HERE / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o)))
print('done', res['runtime_s'], 's', res['maxrss_mb'], 'MB')
