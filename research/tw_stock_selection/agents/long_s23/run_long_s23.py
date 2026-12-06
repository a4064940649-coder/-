#!/usr/bin/env python3
"""LONG-S23 主程式（只跑一次）：S23 七條規則（凍結格 BRD_STOP_Q20）不改，用 longtool（2008～2026 長期引擎，v3 主、v2 敏感度）重跑。
規格見 PREREG.txt（sha256 寫在 PREREG.sha256）；程式 sha256 寫在 CODE.sha256。results.json 已存在就拒跑。
輸出（全部在本資料夾）：results.json、nav_main.csv.gz（主路徑逐日淨值）、nav_paths_v3.csv.gz（凍結格與原版 20 條路徑逐日淨值）、trades_frozen_v3.csv.gz。
python3 -I -B run_long_s23.py"""
import sys, json, hashlib, time, gc
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
AG = H.parent
OUT = H / 'results.json'
assert not OUT.exists(), 'results.json 已存在：本題只跑一次，拒絕重跑'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert sha(H / 'PREREG.txt') == (H / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與 PREREG.sha256 不符'
for line in (H / 'CODE.sha256').read_text().splitlines():
    if line.strip():
        h, f = line.split()[:2]
        assert sha(H / f) == h, f'{f} 與 CODE.sha256 不符'
sys.path.insert(0, str(AG / 'long_tool')); sys.path.insert(0, str(H))
import longtool as T                                            # noqa: E402
from longtool import s10lib, cslib, LB, K                       # noqa: E402
import longs23lib as L23                                        # noqa: E402

t_all = time.time()
N_TRIALS = 4251 + 7
P, U = T.panel()
IDX = P.IDX
SHIFTS = list(K.SHIFTS); CAPS = list(K.CAPS)
assert SHIFTS == [0, 1, 2, 3] and [int(c) for c in CAPS] == [600000, 800000, 1000000, 1500000, 2000000]
PKEY = lambda cap, s: f'{int(cap / 1e4)}萬|+{s}'
TV = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'A_0801_1506': ('2008-01', '2015-06'),
      'B_1507_1812': ('2015-07', '2018-12'), 'full': ('2008-01', '2026-10')}
WARN = {}
RUNS = [0]


def run(**kw):
    r = T.run(**kw)
    RUNS[0] += 1
    WARN[f'run{RUNS[0]}'] = dict(hooks=r.meta['hooks'], version=r.meta['version'], cost=r.meta['cost'], rule=r.meta['rule'], shift=r.meta['shift'],
                                 capital=r.meta['capital'], hook_warning_counts=dict(r.hook_warning_counts))
    return r


def pstats(nav):
    o = {}
    for k, (a, b) in TV.items():
        w = LB.window(nav, a, b)
        o[k] = dict(CAGR=w['CAGR'], maxDD=w['maxDD'], calmar=w['calmar'])
    o['bears'] = {k: v['mdd'] for k, v in LB.bears(nav).items()}
    return o


# ---------------------------------------------------------------- 環境變數（只用 ≤ k）
FE = {}
for rule in ('B2', 'MASK'):
    RT = T.surge_rt(rule)
    for s in (SHIFTS if rule == 'B2' else [0]):
        FE[(rule, s, 'm15')] = L23.features(P, U, RT, s, s10lib, cslib, masked=True)
        if rule == 'B2':
            FE[(rule, s, 'raw')] = L23.features(P, U, RT, s, s10lib, cslib, masked=False)
TRIG = {rid: {s: L23.trig_rows(FE[('B2', s, 'm15')], r) for s in SHIFTS} for rid, r in L23.RULE.items()}
BRD = {s: dict(zip(FE[('B2', s, 'm15')]['k'], FE[('B2', s, 'm15')]['BRD'])) for s in SHIFTS}
F0 = FE[('B2', 0, 'm15')]
per_of = lambda d: 'A_0801_1506' if d < '2015-07-01' else ('B_1507_1812' if d < '2019-01-01' else 'valid')
F0['per'] = [per_of(d) for d in F0['sig_date']]
res = dict(PREREG_sha256=sha(H / 'PREREG.txt'), n_trials=N_TRIALS, code_sha256={f: sha(H / f) for f in ('longs23lib.py', 'run_long_s23.py')},
           longtool_sha256=sha(AG / 'long_tool' / 'longtool.py'), engine_sha=None)
trig_info = {}
for rid, r in L23.RULE.items():
    g = L23.triggered(F0, r)
    trig_info[rid] = dict(n_by_period={p: int(g[(F0['per'] == p).to_numpy()].sum()) for p in ('A_0801_1506', 'B_1507_1812', 'valid')},
                          n_rows_by_period={p: int((F0['per'] == p).sum()) for p in ('A_0801_1506', 'B_1507_1812', 'valid')},
                          n_by_shift={s: len(TRIG[rid][s]) for s in SHIFTS},
                          months=[m for m, x in zip(F0['month'], g) if x],
                          f1_names_dropped=int(F0['n_tgt'][g].sum()), f1_names_total=int(F0['n_tgt'].sum()))
res['triggers_v3_B2_shift0'] = trig_info
res['features_first_row'] = dict(month=F0['month'].iloc[0], sig_date=F0['sig_date'].iloc[0], n_rows=int(len(F0)),
                                 ma200_valid_all=bool(np.isfinite(F0['ma200']).all()))
# 未遮罩（原 S23 寫法）與遮罩的觸發差異（敏感度）
res['raw_vs_masked_trigger_diff'] = {rid: {s: sorted(set(int(k) for k in (L23.trig_rows(FE[('B2', s, 'raw')], r) ^ TRIG[rid][s]))) for s in SHIFTS}
                                     for rid, r in L23.RULE.items() if r['var'] != 'MA200'}
print('features', f'{time.time()-t_all:.0f}s', flush=True)

# ---------------------------------------------------------------- 驗收
acc = {}
base0 = run()
res['engine_sha'] = base0.meta['engine_sha']
n0 = base0.nav
acc['A0_base'] = dict(final=float(n0.iloc[-1]), CAGR_cal=float(K.cagr(n0, n0.index[0], n0.index[-1])), maxDD=float((n0 / n0.cummax() - 1).min()),
                      n_trades=int(len(base0.trades)))
chk = {}
r = run(selector=L23.make_selector({s: set() for s in SHIFTS}, None, brd_by_shift=BRD, check=chk))
acc['A1_selector_off_equals_base'] = dict(max_abs_nav_diff=float((r.nav - n0).abs().max()), n_trades=int(len(r.trades)), brd_check=dict(chk))
del r
# A2 MA_EXIT：觸發列 k 的次一交易日收盤，持股檔數＝0（開盤跌停順延者除外，記數）
chk = {}
rx = run(selector=L23.make_selector(TRIG['MA_EXIT'], 'exit', brd_by_shift=BRD, check=chk))
npos = rx.daily['npos'].to_numpy()
left = [dict(sig=str(IDX[k].date()), npos_next_close=float(npos[k + 1 - P.t0])) for k in sorted(TRIG['MA_EXIT'][0]) if k + 1 < P.T and npos[k + 1 - P.t0] > 0]
acc['A2_ma_exit'] = dict(n_trig=len(TRIG['MA_EXIT'][0]), n_rows_with_positions_after=len(left), detail=left[:20], why_counts=rx.trades['why'].value_counts().to_dict())
del rx
# A3 stop：觸發列的次一交易日沒有任何新買
chk = {}
rs = run(selector=L23.make_selector(TRIG[L23.FROZEN_ID], 'stop', brd_by_shift=BRD, check=chk))
tj = rs.trades_j
acc['A3_stop_no_buy'] = dict(n_trig=len(TRIG[L23.FROZEN_ID][0]), n_buys_on_trig_exec=int(tj['ent_t'].isin([k + 1 for k in TRIG[L23.FROZEN_ID][0]]).sum()),
                             brd_check=dict(chk))
del rs, tj
res['acceptance'] = acc
print('acceptance', json.dumps(acc, ensure_ascii=False, default=str)[:600], flush=True)

# ---------------------------------------------------------------- 20 條路徑：原版與七條規則（v3、嚴成本、B2）
PATHS = {'BASE': {}}
PNAV = {}
for s in SHIFTS:
    for cap in CAPS:
        r = run(shift=s, capital=cap)
        PATHS['BASE'][PKEY(cap, s)] = pstats(r.nav); PNAV[f'BASE|{PKEY(cap, s)}'] = r.nav
        del r
for rid, rr in L23.RULE.items():
    PATHS[rid] = {}
    for s in SHIFTS:
        for cap in CAPS:
            chk = {}
            r = run(shift=s, capital=cap, selector=L23.make_selector(TRIG[rid], rr['action'], brd_by_shift=BRD, check=chk))
            assert chk['brd_maxabs'] < 1e-12, chk
            PATHS[rid][PKEY(cap, s)] = pstats(r.nav)
            if rid == L23.FROZEN_ID:
                PNAV[f'FZ|{PKEY(cap, s)}'] = r.nav
            del r
    gc.collect()
    print('paths', rid, f'{time.time()-t_all:.0f}s', flush=True)
KEYS = list(PATHS['BASE'])


def pair(rid, f, sub=None, base='BASE', src=None):
    src = src or PATHS
    g = (lambda d: d[sub][f]) if sub is not None else (lambda d: d[f])
    d = np.array([g(src[rid][k]) - g(src[base][k]) for k in KEYS]) * 100
    return dict(npos=int((d > 0).sum()), median_pp=float(np.median(d)), min_pp=float(d.min()), max_pp=float(d.max()))


def cal_pair(rid, sub):
    d = np.array([PATHS[rid][k][sub]['calmar'] - PATHS['BASE'][k][sub]['calmar'] for k in KEYS])
    return dict(npos=int((d > 0).sum()), median=float(np.median(d)), min=float(d.min()), max=float(d.max()))


def improved(rid, sub, cagr_tol=-1.0):
    n = 0
    for k in KEYS:
        a, b = PATHS[rid][k][sub], PATHS['BASE'][k][sub]
        if ((a['maxDD'] - b['maxDD']) > 0 or (a['calmar'] - b['calmar']) > 0) and (a['CAGR'] - b['CAGR']) * 100 >= cagr_tol:
            n += 1
    return n


summ = {}
for rid in L23.RULE:
    o = {}
    for sub in TV:
        o[sub] = dict(CAGR=pair(rid, 'CAGR', sub), maxDD=pair(rid, 'maxDD', sub), calmar=cal_pair(rid, sub), n_improved=improved(rid, sub))
    o['bears'] = {b: pair(rid, b, 'bears') for b in LB.BEARS}
    o['T0'] = dict(n_improved=o['train']['n_improved'], cagr_median_pp=o['train']['CAGR']['median_pp'],
                   pass_=bool(o['train']['n_improved'] >= 14 and o['train']['CAGR']['median_pp'] >= -1.0))
    o['V1'] = dict(npos=o['valid']['maxDD']['npos'], pass_=bool(o['valid']['maxDD']['npos'] >= 15))
    o['V2'] = dict(median_pp=o['valid']['CAGR']['median_pp'], pass_=bool(o['valid']['CAGR']['median_pp'] >= -2.0))
    o['V4'] = dict(seg2022=o['bears']['2022'], seg2407=o['bears']['2024-07～2025-04'],
                   pass_=bool(o['bears']['2022']['median_pp'] > 0 and o['bears']['2024-07～2025-04']['median_pp'] > 0))
    summ[rid] = o
res['paths_v3'] = PATHS
res['paths_v3_vs_base'] = summ
res['paths_v3_median'] = {rid: {sub: {f: float(np.median([PATHS[rid][k][sub][f] for k in KEYS])) for f in ('CAGR', 'maxDD', 'calmar')} for sub in TV}
                          for rid in PATHS}

# ---------------------------------------------------------------- V3：禁買最賺 5 筆聯集（驗證段；主路徑 100 萬、位移 0）
rb = run(); rf = run(selector=L23.make_selector(TRIG[L23.FROZEN_ID], 'stop'))
TRADES_FZ = rf.trades.copy()
ban = {}; top = []
for nm, rr_ in (('BASE', rb), ('FZ', rf)):
    x = rr_.trades_j
    x = x[(x['why'] != 'open_end') & (pd.to_datetime(x['ent_date']) >= pd.Timestamp('2019-01-01'))].sort_values('pnl', ascending=False).head(5)
    for y in x.itertuples():
        ban.setdefault(int(y.j), []).append((int(y.ent_t), int(y.exit_t)))
        top.append(dict(run=nm, code=str(y.code), ent=str(pd.Timestamp(y.ent_date).date()), exit=str(pd.Timestamp(y.exit_date).date()), pnl=float(y.pnl), ret=float(y.ret)))
del rb, rf
PB = {'BASE': {}, L23.FROZEN_ID: {}}
nb = {}
for s in SHIFTS:
    for cap in CAPS:
        for nm, act in (('BASE', None), (L23.FROZEN_ID, 'stop')):
            chk = {}
            r = run(shift=s, capital=cap, selector=L23.make_selector(TRIG[L23.FROZEN_ID], act, ban=ban, check=chk))
            PB[nm][PKEY(cap, s)] = pstats(r.nav); nb[f'{nm}|{PKEY(cap, s)}'] = chk['n_banned']
            del r
v3p = pair(L23.FROZEN_ID, 'CAGR', 'valid', src=PB)
res['V3_block'] = dict(top5=top, ban={str(P.COLS[j]): [[str(IDX[a].date()), str(IDX[b].date())] for a, b in v] for j, v in ban.items()},
                       n_banned_names=nb, valid_CAGR=v3p, pass_=bool(v3p['median_pp'] >= -2.0),
                       paths=PB)
fz = summ[L23.FROZEN_ID]
V = dict(T0=fz['T0']['pass_'], V1=fz['V1']['pass_'], V2=fz['V2']['pass_'], V3=res['V3_block']['pass_'], V4=fz['V4']['pass_'])
res['verdict'] = dict(**V, overall=('通過' if all(V.values()) else '不通過'),
                      T0_technical_note=dict(train_maxDD_median_pp=fz['train']['maxDD']['median_pp'], train_calmar_median=fz['train']['calmar']['median']))
print('verdict', res['verdict'], f'{time.time()-t_all:.0f}s', flush=True)

# ---------------------------------------------------------------- 主路徑（100 萬、位移 0）完整報告：七條規則（v3 嚴）＋凍結格各口徑
MAIN = {}; NAVM = {'0050': T.bench_nav(1e6)}
NAVM['BASE|v3|strict|B2'] = n0
for rid, rr in L23.RULE.items():
    r = run(selector=L23.make_selector(TRIG[rid], rr['action']))
    MAIN[f'{rid}|v3|strict|B2'] = dict(report=T.report(r, N_TRIALS, bench='base'), n_trades=int(len(r.trades)), stats=r.stats,
                                       avg_stockfrac=float(np.nanmean(r.daily['stockfrac'].to_numpy())))
    NAVM[f'{rid}|v3|strict|B2'] = r.nav
    del r
FT_MASK = {0: L23.trig_rows(FE[('MASK', 0, 'm15')], L23.RULE[L23.FROZEN_ID])}
FT_RAW = {s: L23.trig_rows(FE[('B2', s, 'raw')], L23.RULE[L23.FROZEN_ID]) for s in SHIFTS}
for ver, cost, rule, tr in (('v3', 'x2', 'B2', TRIG[L23.FROZEN_ID]), ('v2', 'strict', 'B2', TRIG[L23.FROZEN_ID]), ('v2', 'x2', 'B2', TRIG[L23.FROZEN_ID]),
                            ('v3', 'strict', 'MASK', FT_MASK), ('v3', 'strict', 'B2raw', FT_RAW)):
    rl = 'MASK' if rule == 'MASK' else 'B2'
    r = run(version=ver, cost=cost, rule=rl, selector=L23.make_selector(tr, 'stop'))
    rep = T.report(r, N_TRIALS, bench='base')
    MAIN[f'{L23.FROZEN_ID}|{ver}|{cost}|{rule}'] = dict(report=rep, n_trades=int(len(r.trades)), stats=r.stats)
    NAVM[f'{L23.FROZEN_ID}|{ver}|{cost}|{rule}'] = r.nav
    if rule != 'B2raw':
        NAVM[f'BASE|{ver}|{cost}|{rl}'] = T.run(version=ver, cost=cost, rule=rl).nav
    del r
MAIN['BASE|v3|strict|B2'] = dict(report=T.report(n0, N_TRIALS, bench=None))
MAIN['0050'] = dict(report=T.report(NAVM['0050'], N_TRIALS, bench=None))
res['main'] = MAIN
res['main_brief'] = {k: LB.brief(v['report']) for k, v in MAIN.items()}
res['triggers_MASK_shift0'] = dict(n=len(FT_MASK[0]), months=[m for m, k in zip(FE[('MASK', 0, 'm15')]['month'], FE[('MASK', 0, 'm15')]['k']) if k in FT_MASK[0]])
print('main', f'{time.time()-t_all:.0f}s', flush=True)

# ---------------------------------------------------------------- 隨機對照（登記的描述；位移 0、100 萬、20 種子）
nf = len(TRIG[L23.FROZEN_ID][0]); allk = np.array(F0['k'])
fzs = pstats(NAVM[f'{L23.FROZEN_ID}|v3|strict|B2']); bs = pstats(n0)
rnd = []
for i in range(20):
    rng = np.random.default_rng(20261116 + i)
    tk = set(int(k) for k in rng.choice(allk, size=nf, replace=False))
    r = run(selector=L23.make_selector({0: tk}, 'stop'))
    rnd.append(pstats(r.nav)); del r
pct = lambda x, arr: float((np.array(arr) < x).mean() + 0.5 * (np.array(arr) == x).mean())
rc = dict(n_months=nf, seeds=[20261116 + i for i in range(20)])
for sub in ('full', 'train', 'valid', 'A_0801_1506'):
    for f in ('CAGR', 'maxDD'):
        arr = [(x[sub][f] - bs[sub][f]) * 100 for x in rnd]
        rc[f'{sub}|{f}'] = dict(frozen_pp=(fzs[sub][f] - bs[sub][f]) * 100, random_q10_50_90=[float(np.quantile(arr, q)) for q in (0.1, 0.5, 0.9)],
                                frozen_pct=pct(fzs[sub][f], [x[sub][f] for x in rnd]))
res['random_control'] = rc

# ---------------------------------------------------------------- 2015-01-05 前 0050「開盤＝收盤」的影響量級（描述）
te = T._STATE['t_e50o']
bt = base0.trades_j
E = np.asarray(P.E50, float); nb0 = n0.to_numpy()
rows = []
for k in sorted(TRIG[L23.FROZEN_ID][0]):
    t = k + 1
    if t >= te:
        continue
    amt = float(bt.loc[bt['ent_t'] == t, 'cost'].sum())
    nv = float(nb0[t - 1 - P.t0])
    r50 = float(E[t] / E[t - 1] - 1)
    rows.append(dict(date=str(IDX[t].date()), buy_frac=amt / nv, r50=r50, contrib_pp=amt / nv * r50 * 100))
res['pre2015_e50_open_proxy'] = dict(n_exec_days=len(rows), sum_contrib_pp=float(sum(x['contrib_pp'] for x in rows)),
                                     sum_abs_contrib_pp=float(sum(abs(x['contrib_pp']) for x in rows)),
                                     mean_buy_frac=float(np.mean([x['buy_frac'] for x in rows])) if rows else 0.0, detail=rows)

# ---------------------------------------------------------------- 對照：原 S23、S139
o23 = json.loads((AG / 's23_market_regime' / 'results.json').read_text())
fr = json.loads((AG / 's23_market_regime' / 'FROZEN.json').read_text())
res['orig_S23'] = dict(verdict=o23['verdict'], T0=fr['train_score'], pairs_fresh=o23['pairs']['FZ_vs_CUR|fresh'], pairs_fresh_blk=o23['pairs']['FZ_vs_CUR|fresh_blk'],
                       pairs_cont=o23['pairs']['FZ_vs_CUR|cont'], main_cont={c: dict(since2019=o23['main'][f'{c}|cont']['windows']['since2019'],
                                                                                       full=o23['main'][f'{c}|cont']['windows']['full'], seg=o23['main'][f'{c}|cont']['seg'])
                                                                                for c in ('CUR', 'FZ')},
                       random_control=o23['random_control']['summary'], file_sha256=sha(AG / 's23_market_regime' / 'results.json'))
s139 = json.loads((AG / 'long_base_v3' / 's139_on_v3.json').read_text())
res['S139_v3'] = dict(A=s139['tables']['v3|strict|A'], orig=s139['tables']['v3|strict|orig'], file_sha256=sha(AG / 'long_base_v3' / 's139_on_v3.json'))
res['hook_warning_counts'] = dict(n_runs=RUNS[0], n_runs_with_warnings=int(sum(1 for v in WARN.values() if v['hook_warning_counts'])),
                                  total={}, per_run=WARN)
for v in WARN.values():
    for k_, c_ in v['hook_warning_counts'].items():
        res['hook_warning_counts']['total'][k_] = res['hook_warning_counts']['total'].get(k_, 0) + int(c_)
res['meta'] = dict(runtime_s=round(time.time() - t_all, 1), maxrss_mb=T.rss_mb(), n_runs=RUNS[0], written=time.strftime('%Y-%m-%dT%H:%M:%S'))

OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
pd.DataFrame(NAVM).round(2).to_csv(H / 'nav_main.csv.gz', index_label='date')
pd.DataFrame(PNAV).round(2).to_csv(H / 'nav_paths_v3.csv.gz', index_label='date')
TRADES_FZ.to_csv(H / 'trades_frozen_v3.csv.gz', index=False)
print(json.dumps(res['verdict'], ensure_ascii=False))
print(res['meta'])
