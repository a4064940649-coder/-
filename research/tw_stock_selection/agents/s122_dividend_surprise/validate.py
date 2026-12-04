#!/usr/bin/env python3
"""S122 驗證期（2020-01～2026-10）：只跑凍結格、只跑一次。python3 -I -B validate.py"""
import json, sys, resource
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import s122lib as L

assert L.sha(HERE / 'PREREG.json') == (HERE / 'PREREG.sha256').read_text().split()[0]
assert L.sha(HERE / 'FROZEN.json') == (HERE / 'FROZEN.sha256').read_text().split()[0]
assert not (HERE / 'results.json').exists(), '驗證期已跑過，不得重跑'
FZ = json.loads((HERE / 'FROZEN.json').read_text(encoding='utf-8'))
cell = FZ['frozen']
M = L.load_market(); idx = M['idx']
Y, _ = L.load_yield(idx, M['codes'])
EV = L.build_events(M, Y); del Y
e50 = L.load_e50(idx)
S = L.Sim(M, e50)
T, st = L.run_cell(S, EV, cell, L.VALID)
mk = M['MK']
T['market'] = [mk.at[d, c] for d, c in zip(T['T'], T['code'])]
o = L.summarize(T); o['status_counts'] = st
o['by_market'] = {m: dict(n=int(len(g)), mean_net=float(g['net'].mean()), mean_excess=float(g['excess'].mean())) for m, g in T.groupby('market')}
res = {'prereg_sha256': L.sha(HERE / 'PREREG.json'), 'frozen_sha256': L.sha(HERE / 'FROZEN.json'), 'cell': cell, 'def': L.CELLS[cell], 'period': L.VALID, 'trades': o}
a = int(np.searchsorted(idx.values, np.datetime64(pd.Timestamp(L.VALID[0])))); b = int(np.searchsorted(idx.values, np.datetime64(pd.Timestamp(L.VALID[1])), side='right'))
rb = e50.iloc[a - 1:b].pct_change().dropna()
rc, hold, info = L.portfolio(S, T, L.VALID, idle='cash')
re_, _, _ = L.portfolio(S, T, L.VALID, idle='e50')
rc2, _, _ = L.portfolio(S, T, L.VALID, idle='cash', slip=0.002)
re2, _, _ = L.portfolio(S, T, L.VALID, idle='e50', slip=0.002)
pf = dict(cash=L.perf(rc), idle_e50=L.perf(re_), cash_slip02=L.perf(rc2), idle_e50_slip02=L.perf(re2), e50=L.perf(rb), info=info,
          by_year={int(y): dict(cash=float((1 + rc[rc.index.year == y]).prod() - 1), idle_e50=float((1 + re_[re_.index.year == y]).prod() - 1),
                                e50=float((1 + rb[rb.index.year == y]).prod() - 1)) for y in sorted(set(rc.index.year))})
res['portfolio'] = pf
# 判定
V1 = bool(o['mean_net'] > 0 and (o['t_month_net'] or 0) >= 2)
V2 = bool(o['mean_excess'] > 0)
V3 = bool(o['drop_top5_mean_net'] > 0)
V4 = bool(pf['idle_e50']['cagr'] > pf['e50']['cagr'] and pf['idle_e50']['sharpe'] > pf['e50']['sharpe'])
res['verdict'] = dict(V1_net_gt0_and_t_ge2=V1, V2_excess_gt0=V2, V3_drop_top5_gt0=V3, V4_portfolio_beats_0050=V4, PASS=bool(V1 and V2 and V3 and V4))
# SURGE
sr = L.surge_returns(); sh, st_ = L.surge_holdings(idx)
hs = set(hold)
lo, hi = pd.Timestamp(L.VALID[0]), sr.index.max()
hs_v = {(d, c) for d, c in hs if lo <= d <= hi}
sh_v = {(d, c) for d, c in sh if lo <= d <= hi}
days_in = {d for d, _ in hs_v}
allh = set()
for r in T.itertuples():
    for i in range(r.e, r.x):
        if lo <= idx[i] <= hi:
            allh.add((idx[i], r.code))
j = pd.concat([rc.rename('x'), sr.rename('s'), rb.rename('b')], axis=1, join='inner').dropna()
inm = j['x'] != 0
res['surge'] = dict(
    strategy_holding_days=len(hs_v), share_also_in_surge=float(len(hs_v & sh_v) / max(1, len(hs_v))),
    surge_holding_days_total=len(sh_v), share_surge_days_in_strategy_portfolio=float(len(hs_v & sh_v) / max(1, len(sh_v))),
    share_surge_days_in_any_event_position=float(len(allh & sh_v) / max(1, len(sh_v))),
    surge_days_while_strategy_in_market=int(sum(1 for d, c in sh_v if d in days_in)),
    share_of_those_overlap=float(len(hs_v & sh_v) / max(1, sum(1 for d, c in sh_v if d in days_in))),
    corr_daily_all=float(j['x'].corr(j['s'])), corr_daily_in_market=float(j.loc[inm, 'x'].corr(j.loc[inm, 's'])),
    corr_excess_in_market=float((j.loc[inm, 'x'] - j.loc[inm, 'b']).corr(j.loc[inm, 's'] - j.loc[inm, 'b'])),
    corr_with_0050_in_market=float(j.loc[inm, 'x'].corr(j.loc[inm, 'b'])), n_days=int(len(j)), n_in_market=int(inm.sum()),
    in_market_by_month_of_year={int(m): float(v) for m, v in inm.groupby(j.index.month).mean().items()})
# 容量
res['capacity'] = dict(note='每筆可投入金額＝T 日 20 日均成交額 × 參與率',
                       adv20_median=float(T['adv20'].median()), adv20_p10=float(T['adv20'].quantile(.1)), adv20_p25=float(T['adv20'].quantile(.25)),
                       per_trade_1pct_median=float(T['adv20'].median() * 0.01), per_trade_1pct_p10=float(T['adv20'].quantile(.1) * 0.01),
                       per_trade_5pct_median=float(T['adv20'].median() * 0.05), per_trade_5pct_p10=float(T['adv20'].quantile(.1) * 0.05),
                       portfolio_20slots_at_p10_1pct=float(T['adv20'].quantile(.1) * 0.01 * 20), portfolio_20slots_at_p10_5pct=float(T['adv20'].quantile(.1) * 0.05 * 20))
res['entry_day_concentration'] = dict(n_entry_days=int(T['entry'].nunique()), top_days={str(k.date()): int(v) for k, v in T['entry'].value_counts().head(6).items()},
                                      share_top_day_per_year={int(y): float(g['entry'].value_counts().iloc[0] / len(g)) for y, g in T.groupby('year')})
res['peak_rss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
(HERE / 'results.json').write_text(json.dumps(L.rnd(res), ensure_ascii=False, indent=1), encoding='utf-8')
T2 = T[['T', 'code', 'market', 'S', 'old', 'new', 'entry', 'exit', 'how', 'ld_delay', 'buy_px', 'adv20', 'gross', 'net', 'net_slip02', 'e50', 'excess']]
T2.to_csv(HERE / 'valid_trades.csv.gz', index=False, float_format='%.6f')
print(json.dumps(L.rnd(res, 4), ensure_ascii=False, indent=1))
