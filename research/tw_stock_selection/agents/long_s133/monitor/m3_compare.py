#!/usr/bin/env python3
"""MON-29 m3：用 m1_out.pkl（自己重跑的淨值）自己算所有判定量，再和研究員 results.json／nav_paths_v3.csv.gz 逐項比較。只讀。python3 -I -B m3_compare.py"""
import json, math, pickle
from statistics import NormalDist
from pathlib import Path
import numpy as np, pandas as pd

MON = Path('/home/user/-/research/tw_stock_selection/agents/long_s133/monitor')
D = MON.parent
O = pickle.load(open(MON / 'm1_out.pkl', 'rb'))
RJ = json.load(open(D / 'results.json'))
IDX = pd.DatetimeIndex(O['NAV_IDX'])
NAV = O['NAV']
CIDS = ['base'] + [c for c in RJ['cells']]
PATHS = [f'{int(c / 1e4)}萬|+{s}' for s in (0, 1, 2, 3) for c in (6e5, 8e5, 1e6, 1.5e6, 2e6)]
MAIN = '100萬|+0'; FOUR = [f'100萬|+{s}' for s in (0, 1, 2, 3)]
DIFF = []


def cmp(name, mine, theirs, tol):
    d = abs(mine - theirs) if (mine is not None and theirs is not None) else float('nan')
    DIFF.append((name, mine, theirs, d, d <= tol))
    return d


# ---------------------------------------------------------------- 0. 淨值到分
npth = pd.read_csv(D / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
assert (npth.index == IDX).all()
bad = []; maxrel = 0
for c in CIDS:
    for p in PATHS:
        a = np.round(NAV[(c, p)], 2); b = npth[f'{c}|{p}'].values
        n = int((np.abs(a - b) > 0.0051).sum())
        maxrel = max(maxrel, float(np.max(np.abs(a / b - 1))))
        if n: bad.append((c, p, n))
print('[0] 340 paths vs nav_paths_v3: paths with any cent diff', len(bad), bad[:5], 'max rel diff', maxrel)


# ---------------------------------------------------------------- 1. 自己的區間統計
def bounds(a, b):
    pa, pb = pd.Period(a, 'M'), pd.Period(b, 'M')
    w = np.flatnonzero((IDX >= pa.to_timestamp()) & (IDX <= pb.to_timestamp(how='end')))
    i0 = w[0] - 1 if w[0] > 0 else w[0]
    return i0, w[0], w[-1]


WIN = dict(TR=('2008-01', '2018-12'), VA=('2019-01', '2026-10'), FULL=('2008-01', '2026-10'), A0815=('2008-01', '2015-06'), B1518=('2015-07', '2018-12'),
           VA1=('2019-01', '2023-12'), VA2=('2024-01', '2026-10'), D05=('2010-03', '2018-12'), OTR=('2015-07', '2021-12'), OVA=('2022-01', '2026-10'))
WB = {w: bounds(*v) for w, v in WIN.items()}


def st(v, w):
    i0, _, i1 = WB[w]
    s = v[i0:i1 + 1]; r = s[1:] / s[:-1] - 1; n = len(r)
    cagr = np.prod(1 + r) ** (245 / n) - 1
    mdd = float(np.min(s / np.maximum.accumulate(s) - 1))
    sh = r.mean() / r.std(ddof=1) * math.sqrt(245)
    sk = float(pd.Series(r).skew()); ku = float(pd.Series(r).kurt()) + 3
    return dict(CAGR=cagr, maxDD=mdd, sharpe=sh, skew=sk, kurt=ku, n=n, cal=(s[-1] / s[0]) ** (365.25 / (IDX[i1] - IDX[i0]).days) - 1)


def dsr(sr_ann, n, N, sk, ku, var):
    nd = NormalDist(); sr = sr_ann / math.sqrt(245); v = var / 245; g = 0.5772156649
    em = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * math.e)))
    return nd.cdf((sr - em) * math.sqrt(n - 1) / math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr * sr))


S = {(c, p): {w: st(NAV[(c, p)], w) for w in WIN} for c in CIDS for p in PATHS}
TRM = O['TRM']


def ntr(c, w):
    lg = TRM[c]; _, a, b = WB[w]
    return int(((lg.ent_date >= IDX[a]) & (lg.exit_date <= IDX[b]) & (lg.why != 'open_end')).sum())


# 主路徑表 vs results
for c in CIDS:
    for w in WIN:
        for f in ('CAGR', 'maxDD', 'sharpe'):
            cmp(f'main {c} {w} {f}', S[(c, MAIN)][w][f], RJ['paths'][c]['v3_strict'][MAIN]['W'][w][f], 1e-9)


# ---------------------------------------------------------------- 2. 選格（四條件）與凍結
def select(trw):
    b = S[('base', MAIN)][trw]; b4 = np.median([S[('base', p)][trw]['sharpe'] for p in FOUR]); bt = ntr('base', trw)
    rows = []
    for c in CIDS[1:]:
        x = S[(c, MAIN)][trw]; m4 = np.median([S[(c, p)][trw]['sharpe'] for p in FOUR]); nt = ntr(c, trw)
        ok = (x['sharpe'] >= b['sharpe'] + 0.05, x['maxDD'] >= b['maxDD'] - 0.01, m4 > b4, nt >= 0.7 * bt)
        rows.append(dict(cell=c, sh=x['sharpe'], d=x['sharpe'] - b['sharpe'], mdd=x['maxDD'], m4=m4, nt=nt, ok=ok, q=all(ok)))
    q = sorted([r for r in rows if r['q']], key=lambda r: -r['sh'])
    picked = []
    for r in q:
        if r['cell'].split('|')[1] not in [p.split('|')[1] for p in picked]:
            picked.append(r['cell'])
        if len(picked) == 2:
            break
    return dict(base=dict(sh=b['sharpe'], mdd=b['maxDD'], m4=b4, nt=bt), rows=rows, q=[r['cell'] for r in q], picked=picked)


def paired(c, w, f='CAGR'):
    d = np.array([S[(c, p)][w][f] - S[('base', p)][w][f] for p in PATHS]) * 100
    return float(np.median(d)), int((d > 1e-9).sum()), float(np.median([S[(c, p)][w][f] for p in PATHS]) * 100 - np.median([S[('base', p)][w][f] for p in PATHS]) * 100)


def verdict(c, w, N):
    x = S[(c, MAIN)][w]; b = S[('base', MAIN)][w]
    ds = dsr(x['sharpe'], x['n'], N, x['skew'], x['kurt'], 0.25); ds4 = dsr(x['sharpe'], x['n'], N, x['skew'], x['kurt'], 0.04)
    ok = (x['CAGR'] > b['CAGR'] or x['sharpe'] > b['sharpe'], x['maxDD'] >= b['maxDD'], ds > 0.95)
    return dict(CAGR=x['CAGR'], sharpe=x['sharpe'], mdd=x['maxDD'], dsr=ds, dsr04=ds4, ok=ok, paired=paired(c, w))


SEL = select('TR')
print('\n[2] TR base', {k: round(v, 4) for k, v in SEL['base'].items()})
for r in SEL['rows']:
    print(f"  {r['cell']:24s} sh {r['sh']:.4f} d {r['d']:+.4f} mdd {r['mdd'] * 100:.2f} m4 {r['m4']:.4f} nt {r['nt']} ok {r['ok']} {'Q' if r['q'] else ''}")
print('  qualified', SEL['q'], 'picked', SEL['picked'], '| results:', RJ['judge']['v3_strict']['select']['picked'],
      [r['cell'] for r in RJ['judge']['v3_strict']['select']['rows'] if r['qualified']])
for r, rr in zip(SEL['rows'], RJ['judge']['v3_strict']['select']['rows']):
    assert r['cell'] == rr['cell']
    cmp(f"sel {r['cell']} m4", r['m4'], rr['med4'], 1e-9); cmp(f"sel {r['cell']} trades", r['nt'], rr['trades'], 0)
    DIFF.append((f"sel {r['cell']} qualified", r['q'], rr['qualified'], 0, r['q'] == rr['qualified']))
bv = {}
for N in (4414, 4420, 4419):
    bx = S[('base', MAIN)]['VA']
    bv[N] = (dsr(bx['sharpe'], bx['n'], N, bx['skew'], bx['kurt'], 0.25), dsr(bx['sharpe'], bx['n'], N, bx['skew'], bx['kurt'], 0.04))
print('\n[3] VA base: CAGR %.4f sharpe %.4f mdd %.4f DSR N4414 %.4f/%.4f N4420 %.4f/%.4f N4419 %.4f' % (
    bx['CAGR'] * 100, bx['sharpe'], bx['maxDD'] * 100, *bv[4414], *bv[4420], bv[4419][0]))
for c in SEL['picked']:
    for N in (4414, 4420):
        v = verdict(c, 'VA', N)
        print(f"  {c} N{N}: CAGR {v['CAGR'] * 100:.2f} Sh {v['sharpe']:.3f} MDD {v['mdd'] * 100:.2f} DSR {v['dsr']:.4f} ({v['dsr04']:.4f}) ok {v['ok']} paired med {v['paired'][0]:.2f} npos {v['paired'][1]} diff-of-med {v['paired'][2]:.2f}")
    rv = [x for x in RJ['judge']['v3_strict']['valid'] if x['cell'] == c][0]
    v = verdict(c, 'VA', 4414)
    cmp(f'VA {c} dsr4414', v['dsr'], rv['dsr'], 1e-9); cmp(f'VA {c} paired med', v['paired'][0], rv['paired20']['med'], 1e-9)
    cmp(f'VA {c} npos', v['paired'][1], rv['paired20']['npos'], 0)

# 全 16 格 20 條配對差（所有窗）
for c in CIDS[1:]:
    for w in ('TR', 'VA', 'A0815', 'B1518', 'VA1', 'VA2', 'OTR', 'OVA', 'D05', 'FULL'):
        m, n, dm = paired(c, w)
        rr = RJ['judge']['v3_strict']['paired'][c][w]['CAGR']
        cmp(f'paired {c} {w} med', m, rr['med'], 1e-9); cmp(f'paired {c} {w} npos', n, rr['npos'], 0); cmp(f'paired {c} {w} dom', dm, rr['diff_of_medians'], 1e-9)
    m, n, _ = paired(c, 'VA', 'maxDD'); rr = RJ['judge']['v3_strict']['paired'][c]['VA']['maxDD']
    cmp(f'paired {c} VA mdd med', m, rr['med'], 1e-9); cmp(f'paired {c} VA mdd npos', n, rr['npos'], 0)
print('  VA paired npos>=15 cells:', [c for c in CIDS[1:] if paired(c, 'VA')[1] >= 15], ' VA paired med max:', max((paired(c, 'VA')[0], c) for c in CIDS[1:]))


# ---------------------------------------------------------------- 4. P3、Spearman
def p3(w):
    meds = {c: np.median([S[(c, p)][w]['CAGR'] for p in PATHS]) * 100 for c in CIDS}
    fam = np.median(list(meds.values())); rank = 1 + sum(v > meds['base'] for c, v in meds.items() if c != 'base')
    allv = np.array([S[(c, p)][w]['CAGR'] for c in CIDS for p in PATHS]) * 100
    return meds['base'], fam, meds['base'] - fam, rank, np.median(allv), np.percentile(allv, 10)


print('\n[4] P3')
for w in ('TR', 'VA', 'OTR', 'OVA'):
    x = p3(w); r = RJ['judge']['v3_strict']['P3'][w]
    print(f'  {w}: base {x[0]:.2f} fam {x[1]:.2f} P3 {x[2]:+.2f} rank {x[3]} all340 med {x[4]:.2f} p10 {x[5]:.2f} | results P3 {r["P3"]:+.2f} rank {r["base_rank"]}')
    cmp(f'P3 {w}', x[2], r['P3'], 1e-9); cmp(f'P3 rank {w}', x[3], r['base_rank'], 0)
a = pd.Series({c: np.median([S[(c, p)]['TR']['CAGR'] for p in PATHS]) for c in CIDS[1:]})
b = pd.Series({c: np.median([S[(c, p)]['VA']['CAGR'] for p in PATHS]) for c in CIDS[1:]})
sp = a.rank().corr(b.rank()); print('  spearman', round(sp, 4), RJ['judge']['v3_strict']['spearman_TR_VA']); cmp('spearman', sp, RJ['judge']['v3_strict']['spearman_TR_VA'], 1e-9)

# ---------------------------------------------------------------- 5. 七段空頭
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'),
         '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-07～2025-04': ('2024-07-01', '2025-04-30')}


def bear(v, a, b):
    m = (IDX >= pd.Timestamp(a)) & (IDX <= pd.Timestamp(b)); s = v[m]
    return float(np.min(s / np.maximum.accumulate(s) - 1))


print('\n[5] bears (main path, %) and paired labels')
BEAR_LAB = {}
for c in CIDS:
    row = {}
    for k, (a_, b_) in BEARS.items():
        mv = bear(NAV[(c, MAIN)], a_, b_)
        cmp(f'bear {c} {k}', mv, RJ['paths'][c]['v3_strict'][MAIN]['bears'][k], 1e-9)
        if c != 'base':
            d = np.array([bear(NAV[(c, p)], a_, b_) - bear(NAV[('base', p)], a_, b_) for p in PATHS]) * 100
            med, npos = float(np.median(d)), int((d > 1e-9).sum())
            lab = '較淺' if (npos >= 15 and med >= 1) else ('較深' if (npos <= 5 and med <= -1) else '差不多')
            rr = RJ['judge']['v3_strict']['bears_paired'][c][k]
            cmp(f'bearpair {c} {k} med', med, rr['med'], 1e-9); DIFF.append((f'bearlab {c} {k}', lab, rr['label'], 0, lab == rr['label']))
            row[k] = (round(mv * 100, 2), round(med, 2), npos, lab)
        else:
            row[k] = round(mv * 100, 2)
    BEAR_LAB[c] = row
for c in ('base', 'rerank|DSNET|1', 'tilt|FH|0.5'):
    print(' ', c, BEAR_LAB[c])
bn = O['BENCH']; print('  0050', {k: round(bear(bn, *v) * 100, 2) for k, v in BEARS.items()})

# ---------------------------------------------------------------- 6. 集中度、逐年、拿掉最好一年
print('\n[6] concentration (main path)')
bp = TRM['base'].groupby('code')['pnl'].sum()
for c in CIDS[1:]:
    cp = TRM[c].groupby('code')['pnl'].sum(); u = bp.index.union(cp.index)
    dd = cp.reindex(u).fillna(0) - bp.reindex(u).fillna(0); tot = dd.sum(); srt = dd.sort_values(ascending=(tot < 0))
    t1, t3 = srt.iloc[0] / tot, srt.iloc[:3].sum() / tot
    fn = NAV[(c, MAIN)][-1] - NAV[('base', MAIN)][-1]
    rc = RJ['concentration_main'][c]
    cmp(f'conc {c} tot', tot, rc['pnl_diff_total'], 1e-3); cmp(f'conc {c} top1', t1, rc['top1_share'], 1e-9); cmp(f'conc {c} top3', t3, rc['top3_share'], 1e-9)
    if c in ('tilt|FH|0.5', 'rerank|DSNET|1', 'rerank|DSNET|0.5', 'excl|FH|FH<=-0.5'):
        print(f'  {c}: pnl diff {tot / 1e4:.0f}萬 navdiff {fn / 1e4:.0f}萬 top1 {t1:.3f} top3 {t3:.3f} top3 codes {list(srt.index[:3])} {[round(x / 1e4) for x in srt.iloc[:3]]}')
    ny = pd.Series(NAV[(c, MAIN)], index=IDX); nb = pd.Series(NAV[('base', MAIN)], index=IDX)
    yc = ny.groupby(IDX.year).last(); yb = nb.groupby(IDX.year).last()
    rcy = yc / pd.concat([pd.Series([ny.iloc[0]]), yc.iloc[:-1]]).values - 1; rby = yb / pd.concat([pd.Series([nb.iloc[0]]), yb.iloc[:-1]]).values - 1
    yd = (rcy - rby) * 100
    DIFF.append((f'years won/lost {c}', (int((yd > 1e-9).sum()), int((yd < -1e-9).sum())), (rc['years_won'], rc['years_lost']), 0,
                 (int((yd > 1e-9).sum()), int((yd < -1e-9).sum())) == (rc['years_won'], rc['years_lost'])))
for c in SEL['picked']:
    rc_ = pd.Series(NAV[(c, MAIN)], index=IDX).pct_change(); rb_ = pd.Series(NAV[('base', MAIN)], index=IDX).pct_change()
    i0, _, i1 = WB['VA']; dates = IDX[i0 + 1:i1 + 1]; dif = (rc_ - rb_).loc[dates]
    yb = int(dif.groupby(dif.index.year).sum().idxmax())
    r2 = rc_.loc[dates].copy(); r2[r2.index.year == yb] = rb_.loc[dates][rb_.loc[dates].index.year == yb]
    n = len(dates); base_c = (1 + rb_.loc[dates]).prod() ** (245 / n)
    a1 = ((1 + rc_.loc[dates]).prod() ** (245 / n) - base_c) * 100; a2 = ((1 + r2).prod() ** (245 / n) - base_c) * 100
    print(f'  drop best year {c}: year {yb} VA diff {a1:.2f} -> {a2:.2f}'); cmp(f'drop {c}', a2, RJ['drop_best_year'][c]['VA_CAGR_diff_drop_best_pp'], 1e-9)

# ---------------------------------------------------------------- 7. 原切法
OS = select('OTR')
print('\n[7] orig split: qualified', OS['q'], 'picked', OS['picked'], '| results', RJ['judge']['v3_strict']['orig_split']['select']['picked'])
r = [x for x in OS['rows'] if x['cell'] == 'rerank|DSNET|0.5'][0]
print('  base OTR', {k: round(v, 4) for k, v in OS['base'].items()}, 'OTR CAGR %.2f MDD %.2f' % (S[('base', MAIN)]['OTR']['CAGR'] * 100, S[('base', MAIN)]['OTR']['maxDD'] * 100))
print('  rerank|DSNET|0.5 OTR sh %.4f d %+.4f mdd %.2f m4 %.4f ok %s; OVA CAGR %.2f MDD %.2f; base OVA %.2f' % (
    r['sh'], r['d'], r['mdd'] * 100, r['m4'], r['ok'], S[('rerank|DSNET|0.5', MAIN)]['OVA']['CAGR'] * 100, S[('rerank|DSNET|0.5', MAIN)]['OVA']['maxDD'] * 100,
    S[('base', MAIN)]['OVA']['CAGR'] * 100))
D5 = select('D05'); print('  DATA-05 select: qualified', D5['q'], 'picked', D5['picked'])

# ---------------------------------------------------------------- 8. 名單描述、警告
print('\n[8] desc')
BT = O['BASE_TG']
for c in CIDS[1:]:
    tg = O['DESC'][c]['tg']
    if c.startswith('tilt'):
        tg = BT
    ov = np.mean([len(set(tg[k]) & set(BT[k])) / len(BT[k]) for k in BT if BT[k]])
    cmp(f'overlap {c}', ov, RJ['desc'][c]['overlap_vs_base'], 1e-12)
    if c.startswith('excl'):
        nf = O['DESC'][c]['nflag']; cmp(f'nflag {c}', np.mean(list(nf.values())), RJ['desc'][c]['nflag_top20_avg'], 1e-12)
for c in ('tilt|FH|0.25', 'tilt|FH|0.5', 'tilt|DSNET|0.25', 'tilt|DSNET|0.5'):
    w = O['WARN'][(c, MAIN)]
    tot = sum(O['WARN'][(c, p)].get('size_min_frac_skip', 0) for p in PATHS)
    print(f"  {c}: main warn {w}  20-path size_min_frac_skip total {tot}; results main {RJ['hook_warnings_main_v3_strict'][c]}")
print('  base main blk_min', O['WARN'][('base', MAIN)]['blk_min'], ' tilt main blk_min', {c: O['WARN'][(c, MAIN)]['blk_min'] for c in CIDS if c.startswith('tilt')})

# ---------------------------------------------------------------- 9. FH 股本變動／DSNET 分母敏感度（描述）
print('\n[9] FH vs FH_adj rank corr (shift0 rows): median %.4f min %.4f' % (np.median(O['FH_vs_adj_rankcorr']), np.min(O['FH_vs_adj_rankcorr'])))
print('    DSNET vs DSNET(FH issued) rank corr: median %.4f min %.4f' % (np.median(O['DSNET_vs_fhiss_rankcorr']), np.min(O['DSNET_vs_fhiss_rankcorr'])))
for k, v in O['EXTRA'].items():
    c = k.rsplit('|', 1)[0]
    s1 = {w: st(v, w) for w in ('TR', 'VA')}; s0 = S[(c, MAIN)]
    print(f"  {k}: TR {s1['TR']['CAGR'] * 100:.2f} (orig {s0['TR']['CAGR'] * 100:.2f}) Sh {s1['TR']['sharpe']:.3f} ({s0['TR']['sharpe']:.3f}); VA {s1['VA']['CAGR'] * 100:.2f} ({s0['VA']['CAGR'] * 100:.2f}) Sh {s1['VA']['sharpe']:.3f} ({s0['VA']['sharpe']:.3f})")

# ---------------------------------------------------------------- 10. PIT
PIT = O['PIT']
print('\n[10] PIT rows', len(PIT), 'FH e1<k', int(PIT.fh_ok.sum()), 'pub<k', int(PIT.ds_ok.sum()))
PIT['sh'] = None
print('  fh gap days min/max', PIT.fh_gap.min(), PIT.fh_gap.max(), ' ds months back counts', PIT.ds_age.value_counts().to_dict())
print(PIT[PIT.ds_age == 1].head(10).to_string())

# ---------------------------------------------------------------- 總結
df = pd.DataFrame(DIFF, columns=['item', 'mine', 'theirs', 'absdiff', 'ok'])
print('\n[SUMMARY] items', len(df), 'not ok', int((~df.ok).sum()))
print(df[~df.ok].head(40).to_string())
num = df[df.absdiff.apply(lambda x: isinstance(x, float) and not math.isnan(x))]
print('max abs diff (numeric):', num.absdiff.max())
df.to_csv(MON / 'm3_diff.csv', index=False)
