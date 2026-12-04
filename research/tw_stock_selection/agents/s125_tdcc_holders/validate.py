#!/usr/bin/env python3
"""S125 驗證（只跑一次）：FROZEN 主格在 2022-01-03～2026-10-30 的判定＋必報項目。寫 results.json、valid_nav.csv.gz、valid_trades.csv.gz。"""
import json, resource, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s125lib as L

assert L.sha(L.HERE / 'PREREG.json') == (L.HERE / 'PREREG.sha256').read_text().split()[0]
assert L.sha(L.HERE / 'FROZEN.json') == (L.HERE / 'FROZEN.sha256').read_text().split()[0]
F = json.loads((L.HERE / 'FROZEN.json').read_text(encoding='utf-8'))
for f, h in F['code_sha256'].items():
    assert L.sha(L.HERE / f) == h, ('程式在凍結後被改過', f)
assert not (L.HERE / 'results.json').exists(), '驗證只能跑一次'
G = F['selected_cell']; c = L.CELLS[G]; H = c['H']
END = L.VALID[1]
D = L.load_prices(END)
T = L.load_tdcc(END, D['codes'])
sched = L.schedule(D, T)
V = L.VALID
e50 = L.cut(L.e50_ret(D), V)
out = {'id': 'S125', 'window': V, 'selected_cell': G, 'cell': c, 'frozen_sha256': L.sha(L.HERE / 'FROZEN.json'), 'prereg_sha256': L.sha(L.HERE / 'PREREG.json'),
       'data_loaded_to': str(D['dates'][-1].date()), 'e50': L.stats(e50)}
bench = {}


def pool_bench(Lk, Hk, pools, sc=sched):
    if (Lk, Hk) not in bench:
        bench[(Lk, Hk)] = L.cut(L.simulate(D, sc, pools, Hk, cost_mult=0.0, n_slots=None)[0], V)
    return bench[(Lk, Hk)]


picks, pools, info = L.build_picks(D, T, sched, G)
rb = pool_bench(c['L'], H, pools)
rfull, tr, st = L.simulate(D, sched, picks, H)
r = L.cut(rfull, V)
r01 = L.cut(L.simulate(D, sched, picks, H, slip=L.SLIP_ALT)[0], V)
r2 = L.cut(L.simulate(D, sched, picks, H, cost_mult=2.0)[0], V)
r0 = L.cut(L.simulate(D, sched, picks, H, cost_mult=0.0)[0], V)
trv = tr[tr.ent >= pd.Timestamp(V[0])].copy()
top5 = trv.nlargest(5, 'net')
rd = L.cut(L.simulate(D, sched, picks, H, drop={(int(a), int(b)) for a, b in zip(top5.i, top5.j)})[0], V)
s, sb, s2, sd, se = L.stats(r), L.stats(rb), L.stats(r2), L.stats(rd), out['e50']
mt = L.month_t(r, rb)
out['main'] = dict(net=s, gross=L.stats(r0), slip01=L.stats(r01), cost_x2=s2, drop_top5=sd, pool_ew=sb,
                   excess_ann_vs_pool=s['ann'] - sb['ann'], gross_excess_ann_vs_pool=L.stats(r0)['ann'] - sb['ann'], vs_pool_month=mt, gross_vs_pool_month=L.month_t(r0, rb),
                   vs_e50_month=L.month_t(r, e50), slip01_vs_pool_month=L.month_t(r01, rb),
                   top5_trades=[dict(code=x.code, ent=str(x.ent.date()), exit=str(x.exit.date()) if pd.notna(x.exit) else None, net=float(x.net)) for x in top5.itertuples()],
                   n_trades_valid=int(len(trv)), trade_mean_net=float(trv.net.mean()), trade_median_net=float(trv.net.median()), trade_hit=float((trv.net > 0).mean()),
                   exec_full_sim=st, how_counts=trv.how.value_counts().to_dict(), n_sell_delayed=int((trv.delay > 0).sum()),
                   mean_picks=float(np.mean([len(p) for p, x in zip(picks, sched) if p is not None and x['d'] >= pd.Timestamp('2021-12-25')])),
                   market_mix=D['mkt'].reindex(trv.code).value_counts(normalize=True).to_dict())
yrs = {}
for y in sorted(set(r.index.year)):
    f = lambda x: float((1 + x[x.index.year == y]).prod() - 1)
    yrs[str(y)] = dict(strat=f(r), pool_ew=f(rb), e50=f(e50), gross=f(r0))
out['main']['by_year'] = yrs
# 延後一個交易日進場（穩健性）
sched1 = L.schedule(D, T, delay=1)
p1, pl1, _ = L.build_picks(D, T, sched1, G)
rdl = L.cut(L.simulate(D, sched1, p1, H)[0], V)
rbl = L.cut(L.simulate(D, sched1, pl1, H, cost_mult=0.0, n_slots=None)[0], V)
out['delay1'] = dict(net=L.stats(rdl), pool_ew=L.stats(rbl), vs_pool_month=L.month_t(rdl, rbl))
# 判定
J = {'J0': bool(F['J0_pass']),
     'J1': bool(s['ann'] >= se['ann'] and s['sharpe'] >= se['sharpe']),
     'J2': bool(s['ann'] - sb['ann'] > 0 and mt.get('t', -9) >= 2),
     'J3': bool(sd['ann'] > 0 and sd['ann'] > sb['ann']),
     'J4': bool(s2['ann'] >= se['ann'])}
out['verdict'] = dict(J=J, detail=dict(J1=dict(ann=s['ann'], e50_ann=se['ann'], sharpe=s['sharpe'], e50_sharpe=se['sharpe']),
                                       J2=dict(excess_ann=s['ann'] - sb['ann'], t=mt.get('t')), J3=dict(ann_drop5=sd['ann'], pool_ann=sb['ann']),
                                       J4=dict(ann_cost_x2=s2['ann'], e50_ann=se['ann'])),
                      passed=bool(all(J.values())), text='通過' if all(J.values()) else '不通過')
# 其餘格（描述，不得換格）
out['other_cells_descriptive'] = {}
for g, cc in L.CELLS.items():
    if g == G:
        continue
    pk, pl, _ = L.build_picks(D, T, sched, g)
    rr = L.cut(L.simulate(D, sched, pk, cc['H'])[0], V)
    rr0 = L.cut(L.simulate(D, sched, pk, cc['H'], cost_mult=0.0)[0], V)
    bb = pool_bench(cc['L'], cc['H'], pl)
    out['other_cells_descriptive'][g] = dict(cell=cc, net=L.stats(rr), gross=L.stats(rr0), pool_ew=L.stats(bb), vs_pool_month=L.month_t(rr, bb), gross_vs_pool_month=L.month_t(rr0, bb))
# SURGE
nav = pd.read_csv(L.SURGE_NAV, index_col=0, parse_dates=True)[L.SURGE_COL].dropna()
sg = nav.pct_change().dropna()
Jn = pd.concat([r.rename('S125'), sg.rename('SURGE'), e50.rename('E50'), rb.rename('POOL')], axis=1).dropna()
out['surge'] = {'common_window': [str(Jn.index[0].date()), str(Jn.index[-1].date())], 'n_days': int(len(Jn)),
                'corr_daily': float(Jn.S125.corr(Jn.SURGE)), 'corr_daily_excess_over_e50': float((Jn.S125 - Jn.E50).corr(Jn.SURGE - Jn.E50)),
                'corr_monthly': float(L.monthly(Jn.S125).corr(L.monthly(Jn.SURGE))), 'corr_daily_S125_e50': float(Jn.S125.corr(Jn.E50)), 'corr_daily_SURGE_e50': float(Jn.SURGE.corr(Jn.E50)),
                'alone': {k: L.stats(Jn[k]) for k in Jn.columns}, 'half_half_daily_rebal': L.stats(0.5 * Jn.S125 + 0.5 * Jn.SURGE),
                'half_SURGE_half_e50（對照）': L.stats(0.5 * Jn.E50 + 0.5 * Jn.SURGE)}
segs = {'2022 全年': ('2022-01-03', '2022-12-30'), '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
out['surge']['bear_segments'] = {}
for k, (a, b) in segs.items():
    x = Jn.loc[a:b]
    out['surge']['bear_segments'][k] = {col: dict(total=float((1 + x[col]).prod() - 1), mdd=float(((1 + x[col]).cumprod() / (1 + x[col]).cumprod().cummax() - 1).min())) for col in x.columns}
    out['surge']['bear_segments'][k]['half_half'] = dict(total=float((1 + 0.5 * x.S125 + 0.5 * x.SURGE).prod() - 1))
# 持股重疊
stt = pd.read_csv(L.SURGE_TRADES, dtype={'code': str}, parse_dates=['ent_date', 'exit_date'])
days = Jn.index
mine = {d: set() for d in days}; theirs = {d: set() for d in days}
for x in tr.itertuples():
    b = x.exit if pd.notna(x.exit) else days[-1] + pd.Timedelta(days=1)
    for d in days[(days >= x.ent) & (days < b)]:
        mine[d].add(x.code)
for x in stt.itertuples():
    b = x.exit_date + (pd.Timedelta(days=1) if x.why == 'open_end' else pd.Timedelta(0))
    for d in days[(days >= x.ent_date) & (days < b)]:
        theirs[d].add(x.code)
ov = pd.DataFrame([dict(n_mine=len(mine[d]), n_surge=len(theirs[d]), n_both=len(mine[d] & theirs[d])) for d in days], index=days)
out['surge']['overlap'] = dict(mean_n_mine=float(ov.n_mine.mean()), mean_n_surge=float(ov.n_surge.mean()), mean_n_both=float(ov.n_both.mean()),
                               share_of_mine=float(ov.n_both.sum() / max(ov.n_mine.sum(), 1)), share_of_surge=float(ov.n_both.sum() / max(ov.n_surge.sum(), 1)),
                               days_any_overlap=float((ov.n_both > 0).mean()), max_n_both=int(ov.n_both.max()),
                               note='SURGE 只買上市股；本策略含上櫃。以「檔日」計。')
# 容量：部位 ≤ 20 日均額的 5%（或 1%）
adv = []
for sc, df in zip(sched, info):
    if df is not None and sc['d'] >= pd.Timestamp('2021-12-25'):
        adv += list(D['ADV'][sc['sig_row'], df['j'].to_numpy()])
adv = np.array(adv); q = {k: float(np.quantile(adv, v)) for k, v in dict(p10=0.1, p25=0.25, median=0.5).items()}
out['capacity'] = dict(pick_adv20_twd=q, n_positions=20 * H,
                       capital_cap_twd={f'{int(p * 100)}%ADV_{k}': float(p * v * 20 * H) for p in (0.05, 0.01) for k, v in q.items()},
                       note='資金上限＝參與率 × 該分位的 20 日均額 × 部位數（20 檔 × H 批）。開盤一筆成交量遠小於全日，實際容量更低。')
out['peak_rss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
(L.HERE / 'results.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
pd.concat([rfull.rename('S125_net').loc[V[0]:V[1]], rb.rename('pool_ew'), e50.rename('e50'), r0.rename('S125_gross')], axis=1).to_csv(L.HERE / 'valid_nav.csv.gz', float_format='%.6f')
trv.drop(columns=['i', 'j']).to_csv(L.HERE / 'valid_trades.csv.gz', index=False, float_format='%.5f')
print(json.dumps({k: out[k] for k in ('main', 'verdict', 'delay1')}, ensure_ascii=False, indent=1, default=str)[:6000])
