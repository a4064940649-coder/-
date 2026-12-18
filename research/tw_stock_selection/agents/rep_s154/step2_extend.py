#!/usr/bin/env python3
"""REP-S154 第二步：延伸面板（2005-01-03 起）＋早期營收（2003-01 起），自寫引擎。
(a) 延伸面板上把起點設回 2008-01-02／第一個營收月 2008-01 → 對 S75 v3 淨值；(b) 起點 2006-01-02／第一個營收月 2006-01 → 整體 20 年與延伸段。
python3 -I -B step2_extend.py → out_extend.json、nav_rep_2006_2026.csv.gz、trades_rep.csv.gz"""
import sys, json, time, resource, math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import replib as L
HERE = Path(__file__).resolve().parent
V3 = L.RS / 'agents/s75_continuous_2008_2026/v3_2026-11-25_limit7'
t0 = time.time()
raw = L.assemble('2005-01-03'); print(raw['info'], flush=True)
out = dict(panel=raw['info'])
ref = pd.read_csv(V3 / 'nav_2008_2026_v3.csv.gz', index_col=0, parse_dates=True)

# ---- (a) 延伸面板、起點設回 2008
P = L.derive(raw, '2008-01-02')
acc = {}
for early in (False, True):
    Z, M = L.surge(P, 'B2', '2008-01', with_early=early)
    nav, tr, st = L.simulate(P, L.signals(P, Z))
    acc['early_rev' if early else 'strategy_rev_only'] = dict(cagr=L.cagr(nav), maxdd=L.drawdown(nav)['maxdd'], final=float(nav.iloc[-1]), n_trades=int(len(tr)),
                                                               nav_max_abs_diff_vs_s75=float((nav.round(2) - ref['V_BRIDGE']).abs().max()))
out['accept_2008_on_ext_panel'] = acc; print(acc, flush=True)

# ---- (b) 延伸
P.t0 = int(P.IDX.searchsorted(pd.Timestamp('2006-01-02'))); assert str(P.IDX[P.t0].date()) == '2006-01-02'
bench_all = pd.Series(P.E50, index=P.IDX)
rf = pd.read_csv(L.RS / 'benchmark/out/bench_daily.csv', parse_dates=['date']).set_index('date')['rf']
D20 = P.IDX[P.IDX < '2006-10-23'][-1]; assert str(D20.date()) == '2006-10-20'


def sharpe(s):
    r = s.pct_change().dropna(); x = r - rf.reindex(r.index)
    return float(x.mean() / x.std(ddof=1) * math.sqrt(252)) if x.notna().all() else None


def block(nav, b, a=None, z=None):
    s = nav.loc[a:z] if a is not None or z is not None else nav; q = b.reindex(s.index)
    yr = L.yearly(s, q)
    return dict(start=str(s.index[0].date()), end=str(s.index[-1].date()), days=int((s.index[-1] - s.index[0]).days),
                cagr=L.cagr(s), dd=L.drawdown(s), final_per_1m=float(s.iloc[-1] / s.iloc[0] * 1e6), sharpe=sharpe(s),
                cagr_0050=L.cagr(q), dd_0050=L.drawdown(q), final_per_1m_0050=float(q.iloc[-1] / q.iloc[0] * 1e6), sharpe_0050=sharpe(q),
                yearly=yr, years_win=int(sum(y['win'] for y in yr)), years=len(yr), years_lost=[y['year'] for y in yr if not y['win']])


res = {}
for ver, rule in (('V_BRIDGE', 'B2'), ('V_MASK', 'MASK')):
    Z, M = L.surge(P, rule, '2006-01', with_early=True)
    paths = {}
    for sh in (0, 1, 2, 3):
        SG = L.signals(P, Z, shift=sh)
        for cap in (6e5, 8e5, 1e6, 1.5e6, 2e6):
            if ver == 'V_MASK' and not (sh == 0 and cap == 1e6):
                continue
            nav, tr, st = L.simulate(P, SG, capital=cap)
            w = nav.loc[D20:]
            paths[f'{int(cap / 1e4)}萬|+{sh}'] = dict(cagr_20y=L.cagr(w), maxdd_20y=L.drawdown(w)['maxdd'], cagr_from2006=L.cagr(nav))
            if sh == 0 and cap == 1e6:
                std = (nav, tr, st, SG)
    nav, tr, st, SG = std
    bench = bench_all.reindex(nav.index)
    r = dict(full_2006=block(nav, bench), win20=block(nav, bench, D20), sub2008=block(nav, bench, '2008-01-02'), seg_2006_2007=block(nav, bench, None, '2007-12-31'),
             seg_20y_to_2007=block(nav, bench, D20, '2007-12-31'))
    rr = pd.DataFrame(dict(a=nav.loc['2008-01-02':].pct_change(), b=ref[ver].pct_change())).dropna()
    r['sub2008_vs_s75'] = dict(corr_daily=float(rr.corr().iloc[0, 1]), nav_2008_01_02=float(nav.loc['2008-01-02']), n_pos_2008_01_02=float(st['npos'].loc['2008-01-02']))
    A, B = pd.Timestamp('2006-01-02'), pd.Timestamp('2007-12-31')
    x = tr[(tr['ent_date'] >= A) & (tr['ent_date'] <= B)]; xc = x[x['why'] != 'open_end']
    seg = (nav.index > A) & (nav.index <= B)
    r['ext_trades'] = dict(n_entered_2006_2007=int(len(x)), n_entered_and_exited_by_2007_12_31=int((x['exit_date'] <= B).sum()), n_exits_in_2006_2007=int(((tr['exit_date'] <= B) & (tr['why'] != 'open_end')).sum()),
                           n_entered_from_2006_10_20=int((x['ent_date'] > D20).sum()), win_rate_entered=float((xc['ret'] > 0).mean()), mean_ret=float(xc['ret'].mean()),
                           avg_npos=float(st['npos'][seg].mean()), avg_idle_frac=float(1 - st['stock_w'][seg].mean()),
                           first_entry=str(x['ent_date'].min().date()), n_signal_months_2006_2007=int(sum(1 for k in SG if P.IDX[k] <= B)),
                           n_buy_names_listed=int(sum(len(v['buy']) for k, v in SG.items() if P.IDX[k] <= B)),
                           top_trades=[dict(code=c, ent=str(e.date()), exit=str(z.date()), ret=round(float(q), 4), pnl=round(float(p))) for c, e, z, q, p in
                                       zip(*[xc.sort_values('pnl', ascending=False).head(8)[k] for k in ('code', 'ent_date', 'exit_date', 'ret', 'pnl')])])
    r['counts'] = st['cnt']; r['n_trades_all'] = int(len(tr))
    cf = [p['cagr_20y'] for p in paths.values()]; md = [p['maxdd_20y'] for p in paths.values()]
    r['paths'] = paths; r['paths_summary'] = dict(n=len(paths), cagr_20y_min=min(cf), cagr_20y_median=float(np.median(cf)), cagr_20y_max=max(cf), maxdd_shallowest=max(md), maxdd_deepest=min(md))
    res[ver] = r
    if ver == 'V_BRIDGE':
        pd.DataFrame({'V_BRIDGE': nav, '0050': bench / bench.iloc[0] * 1e6}).round(2).rename_axis('date').to_csv(HERE / 'nav_rep_2006_2026.csv.gz')
        tr.drop(columns=['j']).to_csv(HERE / 'trades_rep.csv.gz', index=False)
        navB = nav
    print(ver, {k: (round(v, 5) if isinstance(v, float) else v) for k, v in r['win20'].items() if k != 'yearly'}, r['ext_trades'], r['paths_summary'], flush=True)
out['results'] = res
out['runtime_s'] = round(time.time() - t0, 1); out['maxrss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
(HERE / 'out_extend.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(out['runtime_s'], out['maxrss_mb'])
