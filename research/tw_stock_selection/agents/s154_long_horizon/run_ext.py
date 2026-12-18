#!/usr/bin/env python3
"""S154-E2 延伸口徑（SPEC 第九節）。python3 -I -B run_ext.py accept  → 驗收 (a)(b)；python3 -I -B run_ext.py main → 2006-01-02 起成績。
只在記憶體改設定（快取位置、起日、營收檔路徑、漲跌停）；不改任何既有檔。"""
import sys, json, math, time, resource, hashlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import s154lib as X
from s154lib import K, cslib, stlib
HERE = X.HERE; MODE = sys.argv[1]; T0 = time.time()
assert hashlib.sha256((HERE / 'SPEC.txt').read_bytes()).hexdigest() in (HERE / 'SPEC.sha256').read_text(), 'SPEC 被改過'
EXT = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s154/cache_ext')
REV0 = stlib.REV_CSV; REVX = str(EXT / 'tw_revenue_ext.csv')
START, FM = ('2008-01-02', '2008-01') if MODE == 'accept' else ('2006-01-02', '2006-01')

def load(start):
    """同 s75lib.load_cont，只換快取位置與起日。"""
    assert cslib.REDUCE_FIX is False and cslib.E50_SOURCE is None
    cslib.E50_SOURCE = X.V2 / 'e50_spliced.csv'; cslib.REDUCE_FIX = True
    K.R.point_cache(EXT); stlib.START = pd.Timestamp(start)
    assert cslib.EXRIGHT_FIX and cslib.DEADLINE_FIX and cslib.INS15_MASK
    P = K.s20lib.load(); INNOV, _ = K.s4lib.innov_panel(P); U = stlib.universe(P, 'twse') & ~INNOV
    K.s17lib.e50_fix_suspension(P)
    for a in ('H', 'L', 'VOL', 'HF', 'VOLF', 'adjH', 'HI240', 'IDXC', 'NEARHI', 'F_HI'):
        if hasattr(P, a): delattr(P, a)
    assert str(P.IDX[0].date()) == '2005-01-03' and str(P.IDX[P.t0].date()) == start and str(P.IDX[-1].date()) == '2026-10-22'
    X.set_v3_limits(P)
    return P, U

P, U = load(START)
ref = pd.read_csv(X.V3 / 'nav_2008_2026_v3.csv.gz', parse_dates=['date']).set_index('date')
rf = pd.read_csv(X.AG.parent / 'benchmark/out/bench_daily.csv', parse_dates=['date']).set_index('date')['rf']
def surge(rule, rev, fm):
    stlib.REV_CSV = rev
    try: F = K.S71.rev_rule(P, rule, fm)
    finally: stlib.REV_CSV = REV0
    return F, dict(S=F['S']['STD'], av=F['av'])

if MODE == 'accept':
    Fx, RTx = surge('B2', REVX, FM); F0, RT0 = surge('B2', REV0, FM)
    zx, z0 = Fx['S']['STD'], F0['S']['STD']; assert zx.columns.equals(z0.columns)
    a = zx.loc[z0.index].to_numpy(); b = z0.to_numpy()
    zsame = bool(np.array_equal(a, b, equal_nan=True))
    nav, lg, st = K.sim(P, K.signal(P, U, RTx, 0), U, 1e6); nav = nav.loc[ref.index[0]:]
    d = (nav - ref['V_BRIDGE'].reindex(nav.index)).abs()
    out = dict(mode='accept', start=START, first_month=FM, z_identical_all_cells=zsame, z_months=[str(z0.index[0]), str(z0.index[-1])], z_ext_first_month=str(zx.index[0]),
               z_finite_cells=int(np.isfinite(b).sum()), nav_max_abs_diff_vs_v3=float(d.max()), n_days_differ=int((d > 0.01).sum()), cagr=X.cagr(nav), mdd=X.maxdd(nav), n_trades=int(len(lg)),
               ok=bool(zsame and d.max() < 0.01), panel=dict(T=int(P.T), N=int(P.N)), maxrss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
    json.dump(out, open(HERE / 'results_ext_accept.json', 'w'), ensure_ascii=False, indent=1); print(json.dumps(out, ensure_ascii=False, indent=1)); sys.exit(0 if out['ok'] else 3)

acc = json.load(open(HERE / 'results_ext_accept.json')); assert acc['ok'], '驗收未過'
D0, DE = P.IDX[P.t0], P.IDX[-1]
E50 = pd.Series(P.E50, index=P.IDX).loc[D0:]; E50 = E50 / E50.iloc[0] * 1e6
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
D20 = lastb('2006-10-23'); D08 = pd.Timestamp('2008-01-02'); D07e = lastb('2008-01-01')
def sharpe(s):
    r = s.pct_change().dropna(); f = rf.reindex(r.index)
    return dict(sharpe=float(((r - f).mean() / (r - f).std(ddof=1)) * math.sqrt(252)), rf_missing_days=int(f.isna().sum())) if f.notna().all() else dict(sharpe=None, sharpe_rf0=float(r.mean() / r.std(ddof=1) * math.sqrt(252)), rf_missing_days=int(f.isna().sum()))
def uw(s):
    hi = s.cummax(); last = s.index[0]; best = (0, None, None)
    for d_, f in (s >= hi).items():
        if f:
            if (d_ - last).days > best[0]: best = ((d_ - last).days, str(last.date()), str(d_.date()))
            last = d_
    if (s.index[-1] - last).days > best[0]: best = ((s.index[-1] - last).days, str(last.date()), str(s.index[-1].date()) + '（未收復）')
    return best
def block(s, a=None, b=None):
    x = s.loc[a:b]; dd = K.dd_info(x)
    return dict(start=str(x.index[0].date()), end=str(x.index[-1].date()), years=round((x.index[-1] - x.index[0]).days / 365.25, 2), cagr=X.cagr(x), vol=K.ann_vol(x), **sharpe(x), **dd, underwater=uw(x),
                end_value_per_1m=float(x.iloc[-1] / x.iloc[0] * 1e6))
OUT = dict(mode='main', SPEC_sha256=(HERE / 'SPEC.sha256').read_text().split()[0], start=START, first_month=FM, accept=acc, twenty_year_base=str(D20.date()))
NAV = {}; TR = {}
for ver, rule in (('V_BRIDGE', 'B2'), ('V_MASK', 'MASK')):
    F, RT = surge(rule, REVX, FM)
    if ver == 'V_BRIDGE':
        Z = F['S']['STD']; OUT['signal'] = dict(first_month_with_scores=str(Z.dropna(how='all').index[0]), n_scores_by_year={int(y): int(np.isfinite(Z[Z.index.year == y].to_numpy()).sum()) for y in range(2005, 2010)},
                                                 avail_row_first=str(P.IDX[RT['av'][pd.Period('2006-01', 'M')]].date()))
    paths = {}
    for cap in (K.CAPS if ver == 'V_BRIDGE' else (1e6,)):
        for s in (K.SHIFTS if ver == 'V_BRIDGE' else (0,)):
            nav, lg, st = K.sim(P, K.signal(P, U, RT, s), U, cap); nav = nav.loc[D0:]
            paths[f'{cap / 1e4:.0f}萬|+{s}'] = dict(cagr_full=X.cagr(nav), cagr_20y=X.cagr(nav, D20), mdd=X.maxdd(nav), cagr_from2008=X.cagr(nav, D08))
            if cap == 1e6 and s == 0:
                NAV[ver] = nav; TR[ver] = lg.assign(version=ver)
                b = E50
                yl = K.yearly_table(nav, b)
                OUT[ver] = dict(full=block(nav), e0050_full=block(b), twenty=block(nav, D20), e0050_twenty=block(b, D20),
                                seg_2006_2007=block(nav, D0, D07e), e0050_2006_2007=block(b, D0, D07e), from2008=block(nav, D08), e0050_from2008=block(b, D08),
                                seg_0812=block(nav, D07e, lastb('2013-01-01')), seg_1318=block(nav, lastb('2013-01-01'), lastb('2019-01-01')), seg_1926=block(nav, lastb('2019-01-01')),
                                e_0812=block(b, D07e, lastb('2013-01-01')), e_1318=block(b, lastb('2013-01-01'), lastb('2019-01-01')), e_1926=block(b, lastb('2019-01-01')),
                                yearly=yl, wins=[int(sum(r['strat'] > r['e0050'] for r in yl)), len(yl)],
                                yearly_20y_note='2006 年在 20 年窗內只含 10-20 之後', y2006_in_window=dict(strat=float(nav[lastb('2007-01-01')] / nav[D20] - 1), e0050=float(b[lastb('2007-01-01')] / b[D20] - 1)),
                                trades=dict(all=K.trade_block(P, lg, st), y2006_2007=K.trade_block(P, lg, st, '2006-01-02', '2007-12-31'), y2008_2012=K.trade_block(P, lg, st, '2008-01-01', '2012-12-31')),
                                st={k: (int(v) if isinstance(v, (int, np.integer)) else None) for k, v in st.items() if isinstance(v, (int, np.integer))},
                                vs_v3_from2008=dict(ext_cagr=X.cagr(nav, D08), v3_cagr=X.cagr(ref[ver]), ext_mdd=X.maxdd(nav.loc[D08:]), v3_mdd=X.maxdd(ref[ver]),
                                                    value_on_2008_01_02=float(nav[D08]), corr_daily_ret=float(np.corrcoef(nav.loc[D08:].pct_change().dropna(), ref[ver].pct_change().dropna())[0, 1]),
                                                    n_open_positions_2008_01_02=int(K.npos_series(P, lg)[D08])))
    if ver == 'V_BRIDGE':
        f = lambda k: [float(np.min([p[k] for p in paths.values()])), float(np.median([p[k] for p in paths.values()])), float(np.max([p[k] for p in paths.values()]))]
        OUT['paths20'] = dict(cagr_full_min_med_max=f('cagr_full'), cagr_20y_min_med_max=f('cagr_20y'), mdd_min_med_max=f('mdd'), detail=paths)
df = pd.DataFrame(dict(V_MASK=NAV['V_MASK'], V_BRIDGE=NAV['V_BRIDGE'])); df['0050'] = E50; df.index.name = 'date'
df.round(2).to_csv(HERE / 'nav_ext_2006_2026.csv.gz'); pd.concat(TR.values()).to_csv(HERE / 'trades_ext.csv.gz', index=False)
OUT['runtime_s'] = round(time.time() - T0, 1); OUT['maxrss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
json.dump(OUT, open(HERE / 'results_ext.json', 'w'), ensure_ascii=False, indent=1, default=str)
p = lambda x: f'{x * 100:.2f}%'
for ver in ('V_BRIDGE', 'V_MASK'):
    o = OUT[ver]
    for k in ('full', 'e0050_full', 'twenty', 'e0050_twenty', 'seg_2006_2007', 'e0050_2006_2007', 'from2008', 'e0050_from2008', 'seg_0812', 'seg_1318', 'seg_1926'):
        v = o[k]; print(ver, k, v['start'], v['end'], p(v['cagr']), 'Sh', v.get('sharpe') or v.get('sharpe_rf0'), 'MDD', p(v['maxdd']), v['peak'], v['trough'], v['recovered'], 'UW', v['underwater'], round(v['end_value_per_1m']))
    print(ver, 'wins', o['wins'], [(r['year'], round(r['strat'] * 100, 1), round(r['e0050'] * 100, 1)) for r in o['yearly'][:4]], o['y2006_in_window'], o['vs_v3_from2008'])
    print(json.dumps(o['trades']['y2006_2007'], ensure_ascii=False))
print(OUT['signal'], {k: v for k, v in OUT['paths20'].items() if k != 'detail'})
