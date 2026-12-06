#!/usr/bin/env python3
"""LONG-S20 主程式（正式只跑一次）：S20「持續成長」篩選（7 條候選＋安慰劑 LOW）搬到 2008～2026 長期引擎重跑。
規格見 PREREG.txt（sha256 在 PREREG.sha256）；程式 sha256 在 CODE.sha256。results.json 已存在就拒跑。
  python3 -I -B run_long_s20.py          正式跑（輸出寫本資料夾）
  python3 -I -B run_long_s20.py --dry    乾跑：引擎換成「收訊號、淨值用合成亂數」的假引擎（看不到任何真實報酬）；輸出寫 scratchpad/long_s20/dry/。
輸出（正式）：results.json、nav_main.csv.gz（主路徑：9 格連續、9 格重新起跑、0050）、nav_paths_v3.csv.gz（主口徑 9 格 × 20 條 × 連續／重新起跑，到分）。"""
import sys, json, hashlib, time, gc, resource
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
AG = H.parent
DRY = '--dry' in sys.argv
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s20')
OUTDIR = SCR / 'dry' if DRY else H
OUTDIR.mkdir(parents=True, exist_ok=True)
OUT = OUTDIR / 'results.json'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
CODE_FILES = ('run_long_s20.py', 's20long.py', 'probe_signal.py')
if not DRY:
    assert not OUT.exists(), 'results.json 已存在：本題只跑一次，拒絕重跑'
    assert sha(H / 'PREREG.txt') == (H / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與 PREREG.sha256 不符'
    for line in (H / 'CODE.sha256').read_text().splitlines():
        if line.strip():
            h_, f_ = line.split()[:2]
            assert sha(H / f_) == h_, f'{f_} 與 CODE.sha256 不符'
sys.path.insert(0, str(H))
import s20long as SL                                            # noqa: E402
T, K, LB = SL.T, SL.K, SL.LB

t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
N_TRIALS = 4382 + 8                                             # trial_ledger.csv 最後一列（LONG-TIMING）累計 4,382 ＋ 本題 8（照原 S20：7 候選＋安慰劑；CUR 不計）
CELLS = SL.CELLS; CAND = SL.CAND
KEYS = [SL.PKEY(s, c) for s, c in SL.PATHS]
MAINK = SL.PKEY(*SL.MAIN)
LOG = []


def log(*a):
    s = ' '.join(str(x) for x in a)
    s = f'[{time.strftime("%H:%M:%S", time.gmtime())} +{time.time()-t_all:.0f}s {rss()}MB] ' + s
    print(s, flush=True); LOG.append(s)


P, U = SL.setup()
FB = SL.get_feat('B2'); FM = SL.get_feat('MASK')
log('panel+features ready')

# ---------------------------------------------------------------- 乾跑用假引擎（收訊號、合成淨值）
if DRY:
    _IDX = P.IDX[P.t0:]

    def fake_sim(P_, S2, U_, cost=None, capital=1e6, block=None, **kw):
        nsig = int(S2['sig'].sum())
        seed = (nsig * 7919 + int(capital) // 1000 + int(1000 * cost['cmult']) + 31 * len(block or {})) % (2 ** 32)
        rng = np.random.default_rng(seed)
        nav = pd.Series(capital * np.cumprod(1 + rng.normal(0.0007, 0.014, len(_IDX))), index=_IDX)
        ks = np.flatnonzero(S2['sig'].any(axis=1))[:12]
        rows = []
        for i, k in enumerate(ks):
            j = int(np.flatnonzero(S2['sig'][k])[0])
            rows.append(dict(sig_t=int(k), ent_t=int(k + 1), exit_t=int(min(k + 30, P_.T - 1)), cost=1.0, proceeds=1.0, why=('E0' if i < 11 else 'open_end'),
                             shares=1000, code=str(P_.COLS[j]), ret=0.1, pnl=float(rng.normal(1e4, 3e4)), hold_days=29, sig_date=str(P_.IDX[k].date()),
                             ent_date=P_.IDX[k + 1], exit_date=P_.IDX[min(k + 30, P_.T - 1)], j=j))
        lg = pd.DataFrame(rows) if rows else pd.DataFrame(columns=['sig_t', 'ent_t', 'exit_t', 'why', 'code', 'pnl', 'j', 'ent_date', 'shares'])
        return nav, lg, dict(n_buy=len(rows))
    SL.SIM['f'] = fake_sim

RUNS = [0]


def run(cell, **kw):
    RUNS[0] += 1
    return SL.myrun(cell, **kw)


def cents_diff(a, b):
    return int((a.round(2).to_numpy() != b.round(2).to_numpy()).sum())


res = dict(PREREG_sha256=(sha(H / 'PREREG.txt') if not DRY else 'dry'), n_trials=N_TRIALS, dry=DRY,
           code_sha256={f: sha(H / f) for f in CODE_FILES},
           ref_sha256={'longtool.py': sha(AG / 'long_tool' / 'longtool.py'), 'longlib.py': sha(AG / 'long_base_v3' / 'longlib.py'),
                       'long_tool/README.txt': sha(AG / 'long_tool' / 'README.txt'), 'base_daily_v3.csv.gz': sha(AG / 'long_base_v3' / 'base_daily_v3.csv.gz')},
           engine_sha=T.SRC_SHA, path_keys=KEYS, main_path=MAINK, segs=SL.SEGS, rules={k: {a: (float(b) if isinstance(b, float) else b) for a, b in v.items()} for k, v in SL.RULE.items()})

# ---------------------------------------------------------------- 驗收
acc = {}
nav0, lg0, st0, _ = run('CUR')
for (ver, cost, ckey) in (('v3', 'strict', 'strict'), ('v3', 'x2', 'x2'), ('v2', 'strict', 'strict')):
    b = LB.load_base(ver, ckey)['navC']
    n = nav0 if (ver, cost) == ('v3', 'strict') else run('CUR', version=ver, cost=cost)[0]
    acc[f'A0_CUR_vs_base_{ver}_{cost}'] = dict(same_index=bool(b.index.equals(n.index)), n_days=int(len(b)), n_diff_cents=(cents_diff(b, n) if b.index.equals(n.index) else -1),
                                               max_abs_diff=float((b - n).abs().max()) if b.index.equals(n.index) else None)
acc['A0_CUR_main'] = dict(final=float(nav0.iloc[-1]), CAGR_cal_full=float(K.cagr(nav0, nav0.index[0], nav0.index[-1])), maxDD=float((nav0 / nav0.cummax() - 1).min()),
                          n_trades=int(len(lg0)))
if not DRY:
    r_t = T.run()
    acc['A1_myrun_CUR_bitwise_vs_T_run'] = dict(bitwise=bool(np.array_equal(r_t.nav.to_numpy(), nav0.to_numpy())), n_trades_equal=bool(len(r_t.trades) == len(lg0)),
                                                hook_warning_counts=dict(r_t.hook_warning_counts))
    del r_t
else:
    acc['A1_myrun_CUR_bitwise_vs_T_run'] = dict(bitwise=True, note='dry: skipped')
na, la, sa, rem = run('ALLPASS')
cols = ['sig_t', 'ent_t', 'exit_t', 'code', 'shares', 'why', 'pnl']
cc = [c for c in cols if c in la.columns]
acc['A2_ALLPASS_equals_CUR'] = dict(bitwise=bool(np.array_equal(na.to_numpy(), nav0.to_numpy())), n_removed=len(rem),
                                    trades_equal=bool(len(la) == len(lg0) and la[cc].reset_index(drop=True).equals(lg0[cc].reset_index(drop=True))))
del na, la, sa
nf, lf, sf, _ = run('CUR', fresh=True)
first_ent = (str(pd.Timestamp(lf['ent_date'].min()).date()) if len(lf) else None)
acc['A3_fresh_CUR_no_trade_before_2019'] = dict(ok=bool(len(lf) == 0 or pd.Timestamp(lf['ent_date'].min()) >= pd.Timestamp('2019-01-01')), first_entry=first_ent,
                                                nav_2018_12_28=float(nf.loc[:'2018-12-31'].iloc[-1]))
# 特徵驗收（probe 已做全套；這裡重做 B2＝MASK（≥2016-01）與 F1 目標特徵無缺值）
r16 = np.asarray(FB['Rv'].index >= pd.Period('2016-01', 'M'))
acc['A5_B2_eq_MASK_from_2016'] = {f: bool(np.array_equal(FB[f].to_numpy()[r16], FM[f].to_numpy()[r16], equal_nan=True)) for f in ('MS', 'MU', 'NPOS12')}
sg0 = SL.get_sig('B2', 0)
nnan = sum(int(not np.isfinite(FB[f].at[pd.Period(x['month'], 'M'), c])) for x in sg0['info'] for c in x['targets'] for f in ('MS', 'NPOS12'))
acc['A5_F1_targets_feature_nan'] = nnan
# A6：自寫統計對 longlib
st_my = SL.stats(nav0)
w = {k: LB.window(nav0, a, b) for k, (a, b) in SL.SEGS.items()}
bb = LB.bears(nav0)
acc['A6_stats_vs_longlib_maxabs'] = float(max([abs(st_my[k]['cagr'] - w[k]['CAGR']) for k in w] + [abs(st_my[k]['mdd'] - w[k]['maxDD']) for k in w] +
                                              [abs(st_my['bears'][k] - bb[k]['mdd']) for k in bb]))
res['acceptance'] = acc
log('acceptance', json.dumps(acc, ensure_ascii=False, default=str))
ok = (all(v['n_diff_cents'] == 0 for k, v in acc.items() if k.startswith('A0_CUR_vs')) and acc['A1_myrun_CUR_bitwise_vs_T_run']['bitwise']
      and acc['A2_ALLPASS_equals_CUR']['bitwise'] and acc['A2_ALLPASS_equals_CUR']['trades_equal'] and acc['A2_ALLPASS_equals_CUR']['n_removed'] == 0
      and acc['A3_fresh_CUR_no_trade_before_2019']['ok'] and all(acc['A5_B2_eq_MASK_from_2016'].values()) and nnan == 0 and acc['A6_stats_vs_longlib_maxabs'] < 1e-10)
if not ok and not DRY:
    log('驗收沒過：停止，不報結果')
    (SCR / 'formal_stopped_log.txt').write_text('\n'.join(LOG))
    sys.exit(3)
del lf, sf

# ---------------------------------------------------------------- 重新起跑的本金縮放
FCAPS = {}


def fcaps(version, cost, rule):
    key = (version, cost, rule)
    if key not in FCAPS:
        n, _, _, _ = run('CUR', version=version, cost=cost, rule=rule, fresh=True)
        g = float(n.loc[:'2018-12-31'].iloc[-1]) / 1e6
        FCAPS[key] = (g, {c: c / g for c in K.CAPS})
    return FCAPS[key][1]


# ---------------------------------------------------------------- 群組執行
NAVS = {}                                                       # 主口徑淨值（寫 nav 檔）
LGMAIN = {}                                                     # 主路徑交易明細


def run_group(cells, version='v3', cost='strict', rule='B2', fresh=False, block=None, keep_nav=False, tag=''):
    out = {c: {} for c in cells}
    fc = fcaps(version, cost, rule) if fresh else None
    for c in cells:
        for s, cap in SL.PATHS:
            k = SL.PKEY(s, cap)
            n, lg, st, rem = run(c, version=version, cost=cost, rule=rule, shift=s, capital=(fc[cap] if fresh else cap), fresh=fresh, block=block)
            o = SL.stats(n)
            o['n_trades'] = int(len(lg)); o['n_removed'] = len(rem)
            out[c][k] = o
            if keep_nav:
                NAVS[f'{tag}{c}|{k}'] = n.round(2)
            if k == MAINK and keep_nav:
                LGMAIN[f'{tag}{c}'] = lg
            del n, lg, st
        gc.collect()
    log('group done', tag or '', version, cost, rule, 'fresh' if fresh else 'cont', 'block' if block else '', len(cells), 'cells', 'runs', RUNS[0])
    return out


def col(G, c, seg, key='cagr'):
    if seg == 'bears':
        return np.array([G[c][k]['bears'][key] for k in KEYS])
    if seg == 'uw':
        return np.array([G[c][k]['uw'][key]['depth'] for k in KEYS])
    return np.array([G[c][k][seg][key] for k in KEYS])


def train_select(G, seg='TR', keep_frac=None):
    sc = {}
    for c in CAND:
        d = SL.pairdiff(col(G, c, seg), col(G, 'CUR', seg))
        sc[c] = SL.summ(d)
        sc[c]['keep_frac'] = (keep_frac or {}).get(c, float('nan'))
    order = sorted(CAND, key=lambda c: (sc[c]['med'], sc[c]['npos'], np.nan_to_num(sc[c]['keep_frac'])), reverse=True)
    fz = order[0]
    t0 = bool(sc[fz]['med'] >= 1.0 and sc[fz]['npos'] >= 14)
    return dict(scores=sc, order=order, frozen=fz, T0=t0, T0_edge=bool(abs(sc[fz]['med'] - 1.0) < 0.005))


def vjudge(Gf, fz, Gblk=None):
    d = SL.pairdiff(col(Gf, fz, 'VA'), col(Gf, 'CUR', 'VA'))
    v = dict(V1=dict(SL.summ(d), need='npos >= 15'), V2=dict(SL.summ(d), need='med >= +2'))
    v['V1']['pass'] = bool(v['V1']['npos'] >= 15); v['V2']['pass'] = bool(v['V2']['med'] >= 2.0); v['V2']['edge'] = bool(abs(v['V2']['med'] - 2.0) < 0.005)
    if Gblk is not None:
        db = SL.pairdiff(col(Gblk, fz, 'VA'), col(Gblk, 'CUR', 'VA'))
        v['V3'] = dict(SL.summ(db), need='med > 0', pass_=bool(np.median(db) > 0))
        v['V3']['pass'] = v['V3'].pop('pass_')
    v4 = {}
    for b in SL.VBEARS:
        dbr = SL.pairdiff(col(Gf, fz, 'bears', b), col(Gf, 'CUR', 'bears', b))
        v4[b] = dict(SL.summ(dbr), diff_of_medians=float((np.median(col(Gf, fz, 'bears', b)) - np.median(col(Gf, 'CUR', 'bears', b))) * 100),
                     pass_=bool(np.median(dbr) >= -2.0), edge=bool(abs(np.median(dbr) + 2.0) < 0.005))
        v4[b]['pass'] = v4[b].pop('pass_')
    v['V4'] = dict(bears=v4, pass_=bool(all(x['pass'] for x in v4.values())),
                   two_bear_original=bool(all(v4[b]['pass'] for b in ('2022', '2024-07～2025-04'))))
    v['V4']['pass'] = v['V4'].pop('pass_')
    return v


def family_p3(G, seg, cells=None):
    cells = cells or (['CUR'] + CAND)
    med = {c: float(np.median(col(G, c, seg))) for c in cells}
    mdd = {c: float(np.median(col(G, c, seg, 'mdd'))) for c in cells} if seg != 'bears' else None
    allp = np.concatenate([col(G, c, seg) for c in cells])
    fm = float(np.median(list(med.values())))
    p3 = (med['CUR'] - fm) * 100
    return dict(medians=med, family_median=fm, family_min=min(med.values()), family_max=max(med.values()), all_paths_median=float(np.median(allp)),
                all_paths_p10=float(np.percentile(allp, 10)), CUR_rank=SL.rank_of(med, 'CUR'), CUR_rank_mdd=(SL.rank_of(mdd, 'CUR') if mdd else None),
                P3_pp=p3, optimistic=bool(p3 >= 3), edge=bool(abs(p3 - 3) < 0.005))


def med_table(G, cells, segs):
    return {c: {s: dict(cagr_med=float(np.median(col(G, c, s))), cagr_min=float(col(G, c, s).min()), cagr_max=float(col(G, c, s).max()),
                        mdd_med=float(np.median(col(G, c, s, 'mdd')))) for s in segs} for c in cells}


def pair_table(G, cells, segs):
    o = {}
    for c in cells:
        if c == 'CUR':
            continue
        o[c] = {s: SL.summ(SL.pairdiff(col(G, c, s), col(G, 'CUR', s))) for s in segs}
        o[c].update({f'mdd_{s}': SL.summ(SL.pairdiff(col(G, c, s, 'mdd'), col(G, 'CUR', s, 'mdd'))) for s in segs})
    return o


def bear_table(G, cells, bears=None):
    bears = bears or list(SL.BEARS)
    o = {}
    for c in cells:
        o[c] = {}
        for b in bears:
            x = col(G, c, 'bears', b); u = col(G, c, 'uw', b)
            o[c][b] = dict(med=float(np.median(x)), uw_med=float(np.median(u)))
            if c != 'CUR':
                d = SL.pairdiff(x, col(G, 'CUR', 'bears', b)); du = SL.pairdiff(u, col(G, 'CUR', 'uw', b))
                lab = '較淺' if ((d > SL.EPS).sum() >= 15 and np.median(d) >= 1) else ('較深' if ((d > SL.EPS).sum() <= 5 and np.median(d) <= -1) else '差不多')
                o[c][b].update(diff=SL.summ(d), uw_diff=SL.summ(du), label=lab)
    return o


# ---------------------------------------------------------------- 訓練期 F1 留下比例（平手規則用）
def keep_fracs(F, rule='B2', months=None):
    sg = SL.get_sig(rule, 0)
    out = {}
    for rid in CAND + ['LOW']:
        r = SL.RULE[rid]; v = []
        for x in sg['info']:
            m = pd.Period(x['month'], 'M')
            if months is not None and not months(m):
                continue
            v += [SL.keep_value(F, r, m, c) for c in x['targets']]
        out[rid] = float(np.mean(v)) if v else float('nan')
    return out


KF_TR = keep_fracs(FB, months=lambda m: m <= SL.TRAIN_LAST_MONTH)
KF_VA = keep_fracs(FB, months=lambda m: m >= SL.VALID_FIRST_MONTH)
res['keep_frac'] = dict(train=KF_TR, valid=KF_VA)

# ---------------------------------------------------------------- 主口徑：連續（訓練選格）＋重新起跑（驗證判定）
GC = run_group(CELLS, keep_nav=True, tag='cont|')
SEL = train_select(GC, 'TR', KF_TR)
FZ = SEL['frozen']
log('training selection', json.dumps(dict(order=SEL['order'], frozen=FZ, T0=SEL['T0'], score=SEL['scores'][FZ]), ensure_ascii=False))
GF = run_group(CELLS, fresh=True, keep_nav=True, tag='fresh|')
VCELLS = [FZ] + (['MS33'] if FZ != 'MS33' else [])               # 長期凍結格；原 S20 凍結格 MS33（若不同，另做描述）
BLK = {}
GB = {}
for c in VCELLS:
    bc, xc = SL.block_from(LGMAIN[f'fresh|{c}'], 5)
    bu, xu = SL.block_from(LGMAIN['fresh|CUR'], 5)
    blk = SL.merge_block(bc, bu)
    BLK[c] = {str(P.COLS[j]): [[str(P.IDX[a].date()), str(P.IDX[b].date())] for a, b in v] for j, v in blk.items()}
    GB[c] = run_group(['CUR', c], fresh=True, block=blk, tag=f'blk_{c}')
V = {c: vjudge(GF, c, GB[c]) for c in VCELLS}
passed = bool(SEL['T0'] and all(V[FZ][k]['pass'] for k in ('V1', 'V2', 'V3', 'V4')))
res['main'] = dict(train_selection=SEL, frozen=FZ, frozen_rule=SL.RULE[FZ], V=V, V3_block_union=BLK,
                   verdict=dict(T0=SEL['T0'], V1=V[FZ]['V1']['pass'], V2=V[FZ]['V2']['pass'], V3=V[FZ]['V3']['pass'], V4=V[FZ]['V4']['pass'],
                                overall=('通過' if passed else '不通過')),
                   fresh_capital_scale=FCAPS[('v3', 'strict', 'B2')][0])
log('verdict', json.dumps(res['main']['verdict'], ensure_ascii=False))

# 描述：各格各段（連續）、配對、家族 P3、空頭
SEGL = list(SL.SEGS)
res['cont'] = dict(med=med_table(GC, CELLS, SEGL), pairs=pair_table(GC, CELLS, SEGL), bears=bear_table(GC, CELLS),
                   half=dict({c: dict(half1_med=float(np.median([GC[c][k]['half1'] for k in KEYS])), half2_med=float(np.median([GC[c][k]['half2'] for k in KEYS])),
                                       full_cal_med=float(np.median([GC[c][k]['full_cal'] for k in KEYS]))) for c in CELLS}),
                   n_removed_main={c: GC[c][MAINK]['n_removed'] for c in CELLS}, n_trades_main={c: GC[c][MAINK]['n_trades'] for c in CELLS},
                   main_path={c: {s: GC[c][MAINK][s] for s in SEGL} | dict(bears=GC[c][MAINK]['bears'], uw=GC[c][MAINK]['uw'], half1=GC[c][MAINK]['half1'],
                                                                         half2=GC[c][MAINK]['half2'], full_cal=GC[c][MAINK]['full_cal'], final=GC[c][MAINK]['final'])
                              for c in CELLS})
res['fresh'] = dict(med=med_table(GF, CELLS, ['VA', 'V1', 'V2']), pairs=pair_table(GF, CELLS, ['VA', 'V1', 'V2']), bears=bear_table(GF, CELLS, SL.VBEARS),
                    main_path={c: dict(VA=GF[c][MAINK]['VA'], V1=GF[c][MAINK]['V1'], V2=GF[c][MAINK]['V2'], bears={b: GF[c][MAINK]['bears'][b] for b in SL.VBEARS},
                                       n_trades=GF[c][MAINK]['n_trades']) for c in CELLS},
                    all_rules_V={c: vjudge(GF, c) for c in CAND + ['LOW']})
res['family_P3'] = {s: family_p3(GC, s) for s in ('TR', 'VA', 'H1', 'H2', 'V1', 'V2', 'FULL', 'D5')}
res['family_P3']['VA_fresh'] = family_p3(GF, 'VA')
fp = res['family_P3']
res['family_P3_verdict'] = ('現行被挑過（偏樂觀）' if fp['TR']['optimistic'] and fp['VA']['optimistic'] else
                            ('沒被挑過' if not fp['TR']['optimistic'] and not fp['VA']['optimistic'] else '兩段不一致'))
res['D5_train_selection'] = train_select(GC, 'D5', KF_TR)
res['train_spearman_TR_VA'] = float(pd.Series([np.median(col(GC, c, 'TR')) for c in CAND]).rank().corr(pd.Series([np.median(col(GF, c, 'VA')) for c in CAND]).rank()))
log('descriptive main done')

# ---------------------------------------------------------------- 主路徑：逐年、集中度、八項、DSR
e50 = T.bench_nav() if not DRY else pd.Series(1e6 * np.cumprod(1 + np.random.default_rng(1).normal(0.0004, 0.012, len(nav0))), index=nav0.index)
st50 = SL.stats(e50)
res['e0050'] = {s: st50[s] for s in SEGL} | dict(bears=st50['bears'], uw=st50['uw'], half1=st50['half1'], half2=st50['half2'], full_cal=st50['full_cal'])
ECELLS = ['CUR'] + VCELLS + ['LOW']
nm = lambda tag, c: NAVS[f'{tag}{c}|{MAINK}']
yr = {c: LB.yearly(nm('cont|', c)) for c in ECELLS}
res['yearly_main_cont'] = yr
res['yearly_diff_main_cont'] = {c: {y: (yr[c][y] - yr['CUR'][y]) * 100 for y in yr['CUR']} for c in ECELLS if c != 'CUR'}


def conc(lgA, lgB):
    a = lgA.groupby('code')['pnl'].sum() if len(lgA) else pd.Series(dtype=float)
    b = lgB.groupby('code')['pnl'].sum() if len(lgB) else pd.Series(dtype=float)
    d = a.reindex(a.index.union(b.index)).fillna(0) - b.reindex(a.index.union(b.index)).fillna(0)
    tot = float(d.sum())
    ds = d.sort_values(key=lambda x: -x.abs())
    return dict(total_diff=tot, top=[dict(code=str(k), diff=float(v)) for k, v in ds.head(8).items()],
                top1_share=float(ds.iloc[:1].sum() / tot) if tot else float('nan'), top3_share=float(ds.iloc[:3].sum() / tot) if tot else float('nan'))


def top5(lg):
    x = lg[lg['why'] != 'open_end'].sort_values('pnl', ascending=False).head(5) if len(lg) else lg
    return [dict(code=str(r.code), ent=str(pd.Timestamp(r.ent_date).date()), pnl=float(r.pnl)) for r in x.itertuples()]


res['concentration'] = {}
for tag in ('cont|', 'fresh|'):
    for c in VCELLS + ['LOW']:
        res['concentration'][f'{tag}{c}_vs_CUR'] = conc(LGMAIN[f'{tag}{c}'], LGMAIN[f'{tag}CUR'])
    res['concentration'][f'{tag}top5'] = {c: top5(LGMAIN[f'{tag}{c}']) for c in ECELLS}
    res['concentration'][f'{tag}avg_npos'] = ({c: float(K.npos_series(P, LGMAIN[f'{tag}{c}']).loc[nm(tag, c).index].mean()) for c in ECELLS} if not DRY else None)
# 八項（主路徑連續）：驗證段、全期、成本×2 兩項、禁買自己最賺 5 筆兩項、前半、後半 都高於 0050
eight = {}
for c in ECELLS:
    s0 = GC[c][MAINK]
    n2 = run(c, cost='x2')[0]; s2 = SL.stats(n2)
    bk, _ = SL.block_from(LGMAIN[f'cont|{c}'], 5)
    nb = run(c, block=bk)[0]; sb = SL.stats(nb)
    items = dict(VA=s0['VA']['cagr'], FULL=s0['FULL']['cagr'], x2_VA=s2['VA']['cagr'], x2_FULL=s2['FULL']['cagr'], blk5_VA=sb['VA']['cagr'], blk5_FULL=sb['FULL']['cagr'],
                 half1=s0['half1'], half2=s0['half2'])
    ref = dict(VA=st50['VA']['cagr'], FULL=st50['FULL']['cagr'], x2_VA=st50['VA']['cagr'], x2_FULL=st50['FULL']['cagr'], blk5_VA=st50['VA']['cagr'],
               blk5_FULL=st50['FULL']['cagr'], half1=st50['half1'], half2=st50['half2'])
    beat = {k: bool(items[k] > ref[k]) for k in items}
    lab = '值得上 XQ 測' if all(beat.values()) else ('不值得' if (not beat['VA'] and not beat['FULL']) else '有條件')
    eight[c] = dict(values=items, e0050=ref, beat=beat, n_beat=int(sum(beat.values())), label=lab)
    del n2, nb
res['eight_checks_main_cont'] = eight
# DSR（主路徑各段，N＝N_TRIALS）
res['dsr_main'] = {}
for c in ECELLS:
    rep = LB.report(nm('cont|', c), N_TRIALS, bench=(nm('cont|', 'CUR') if c != 'CUR' else None))
    res['dsr_main'][c] = dict(seg={k: dict(CAGR=v['CAGR'], sharpe=v['sharpe'], dsr=v['dsr']) for k, v in rep['seg'].items()},
                              train_valid={k: dict(CAGR=v['CAGR'], sharpe=v['sharpe'], dsr=v['dsr']) for k, v in rep['train_valid'].items()})
log('main-path extras done')

# ---------------------------------------------------------------- 事後描述：F1 名單（B2、位移 0）被凍結規則篩掉／留下的 E0 持有期超額
sgB = SL.get_sig('B2', 0)
rows = []
for x in sgB['info']:
    m = pd.Period(x['month'], 'M')
    for c in x['targets']:
        rows.append(dict(month=str(m), k=int(x['k']), j=int(P.ci[c]), code=c, keepFZ=SL.keep_value(FB, SL.RULE[FZ], m, c), MS=float(FB['MS'].at[m, c])))
cand = pd.DataFrame(rows)
if DRY:                                                         # 乾跑不算真實報酬（第 1 次乾跑曾算到真實值，已在 PREREG 揭露）
    _r = np.random.default_rng(2).normal(0.05, 0.3, len(cand))
    oc = pd.DataFrame(dict(ret=_r, r50=0.0, exit_t=0, how='dry', limup_open=False, excess=_r), index=cand.index)
else:
    oc = SL.outcomes(P, sgB['X'], [x['k'] for x in sgB['info']], cand, P.T - 1)
cand = cand.join(oc)
cand['period'] = np.where(cand['month'] <= str(SL.TRAIN_LAST_MONTH), 'train', 'valid')


def mcd(df, keep):
    d = []
    for m, g in df.groupby('month'):
        g = g[np.isfinite(g['excess'])]
        kk = keep.reindex(g.index).fillna(False).to_numpy(bool)
        if kk.sum() == 0 or len(g) == 0:
            continue
        d.append(g['excess'].to_numpy()[kk].mean() - g['excess'].mean())
    d = np.array(d)
    return dict(mean=float(d.mean()) if len(d) else float('nan'), t=(float(d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))) if len(d) >= 3 else float('nan')), n_months=int(len(d)))


ph = {}
for per in ('train', 'valid'):
    g = cand[cand['period'] == per]
    gk, gr = g[g['keepFZ']], g[~g['keepFZ']]
    ph[per] = dict(n=int(len(g)), n_kept=int(len(gk)), n_removed=int(len(gr)), mean_excess_kept=float(gk['excess'].mean()), mean_excess_removed=float(gr['excess'].mean()),
                   mean_excess_all=float(g['excess'].mean()), share_of_total_excess_removed=float(gr['excess'].sum() / g['excess'].sum()) if g['excess'].sum() else float('nan'),
                   removed_ex_top5=float(gr['excess'].sort_values(ascending=False).iloc[5:].mean()) if len(gr) > 5 else float('nan'),
                   month_cluster_kept_vs_all=mcd(g, g['keepFZ']))
res['posthoc_outcomes'] = ph
res['posthoc_big_removed'] = cand[~cand['keepFZ']].sort_values('excess', ascending=False).head(8)[['month', 'code', 'MS', 'excess']].to_dict('records')
log('posthoc done')

# ---------------------------------------------------------------- 敏感度（只描述）
SENS = {}
for nm_, kw in (('x125', dict(cost='x125')), ('x2', dict(cost='x2')), ('v2', dict(version='v2')), ('MASK', dict(rule='MASK'))):
    Gc = run_group(CELLS, tag=nm_, **kw)
    kf = keep_fracs(FM if nm_ == 'MASK' else FB, rule=('MASK' if nm_ == 'MASK' else 'B2'), months=lambda m: m <= SL.TRAIN_LAST_MONTH)
    sel = train_select(Gc, 'TR', kf)
    Gf = run_group(['CUR'] + VCELLS + ['LOW'], fresh=True, tag=nm_, **kw)
    SENS[nm_] = dict(train_selection_would_be=sel, FZ_train=sel['scores'][FZ], FZ_T0=bool(sel['scores'][FZ]['med'] >= 1 and sel['scores'][FZ]['npos'] >= 14),
                     V={c: vjudge(Gf, c) for c in VCELLS + ['LOW']}, cont_med=med_table(Gc, CELLS, ['TR', 'VA', 'FULL']), cont_pairs=pair_table(Gc, CELLS, ['TR', 'VA', 'FULL']),
                     fresh_med=med_table(Gf, ['CUR'] + VCELLS + ['LOW'], ['VA']), P3_TR=family_p3(Gc, 'TR'), P3_VA=family_p3(Gc, 'VA'))
    del Gc, Gf; gc.collect()
res['sensitivity'] = SENS
res['fresh_capital_scale'] = {f'{k[0]}|{k[1]}|{k[2]}': v[0] for k, v in FCAPS.items()}

# ---------------------------------------------------------------- 輸出
res['runs'] = RUNS[0]; res['runtime_s'] = round(time.time() - t_all, 1); res['maxrss_mb'] = rss()


def conv(o):
    if isinstance(o, dict):
        return {str(k): conv(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [conv(v) for v in o]
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, float) and not np.isfinite(o):
        return None
    if isinstance(o, pd.Period):
        return str(o)
    return o


OUT.write_text(json.dumps(conv(res), ensure_ascii=False, indent=1))
main_cols = {k.replace(f'|{MAINK}', ''): v for k, v in NAVS.items() if k.endswith(f'|{MAINK}')}
dm = pd.DataFrame(main_cols); dm['e0050'] = e50.reindex(dm.index).round(2)
dm.index.name = 'date'
dm.to_csv(OUTDIR / 'nav_main.csv.gz', compression='gzip')
dp = pd.DataFrame(NAVS); dp.index.name = 'date'
dp.to_csv(OUTDIR / 'nav_paths_v3.csv.gz', compression='gzip')
log('written', OUT, 'runs', RUNS[0])
(OUTDIR / ('run_log.txt' if not DRY else 'dry_log.txt')).write_text('\n'.join(LOG) + '\n')
