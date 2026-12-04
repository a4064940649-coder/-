#!/usr/bin/env python3
"""S116 驗證期（進場 2022-01～2026-10）：凍結格只跑一次 → results.json。另報其餘格（描述）、已知 D0 參考版、SURGE 重疊與相關、容量。
python3 -I -B validate.py"""
import json, hashlib, sys
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import s116lib as L

F = json.loads((H / 'FROZEN.json').read_text())
assert hashlib.sha256((H / 'FROZEN.json').read_bytes()).hexdigest() == (H / 'FROZEN.sha256').read_text().split()[0]
assert F['prereg_sha256'] == hashlib.sha256((H / 'PREREG.json').read_bytes()).hexdigest()
for f, h in F['code_sha256'].items():
    assert L.sha(H / f) == h, f
FZ = F['frozen_cell']

D = L.load_all()
dates = D['dates']
P = L.predicted_events(D)
R4 = pd.DataFrame([(c, int(i)) for c, s in D['run4'].items() for i in s], columns=['code', 'i'])
e5r = pd.Series(D['E5'], index=dates).pct_change()
e5_last = dates[np.flatnonzero(np.isfinite(D['E5']))[-1]]
PER = {'train': (pd.Timestamp(L.TRAIN[0]), pd.Timestamp(L.TRAIN[1])), 'valid': (pd.Timestamp(L.VALID[0]), e5_last)}

nav = pd.read_csv(L.SURGE_NAV, parse_dates=['date']).set_index('date')
sr = nav['E0|W10_70'].pct_change().reindex(dates)
st = pd.read_csv(L.SURGE_TRADES, dtype={'code': str}, parse_dates=['ent_date', 'exit_date'])
surge_held = {}
for r in st.itertuples():
    for t in dates[(dates >= r.ent_date) & (dates < r.exit_date)]:
        surge_held.setdefault(t, set()).add(r.code)
surge_last = st.exit_date.max()


def surge_rel(T, port_cash, per):
    mine = 0; both = 0; sdays = 0; sin = 0; my_days = set()
    for r in T.itertuples():
        for i in range(r.E, r.X + 1):
            t = dates[i]
            if t < pd.Timestamp('2016-02-17') or t > surge_last:
                continue
            mine += 1; my_days.add(t)
            both += r.code in surge_held.get(t, set())
    my_codes_by_day = {}
    for r in T.itertuples():
        for i in range(r.E, r.X + 1):
            my_codes_by_day.setdefault(dates[i], set()).add(r.code)
    for t in my_days:
        hs = surge_held.get(t, set()); sdays += len(hs); sin += len(hs & my_codes_by_day.get(t, set()))
    pc = port_cash.copy(); s = sr.reindex(pc.index); e = e5r.reindex(pc.index)
    ok = s.notna() & e.notna()
    held = pd.Series([t in my_days for t in pc.index], index=pc.index)
    o = dict(my_stock_days=mine, share_my_stock_days_also_held_by_SURGE=both / mine if mine else None,
             share_SURGE_stock_days_on_my_days_also_mine=sin / sdays if sdays else None,
             corr_daily_all_days=float(pc[ok].corr(s[ok])), corr_daily_excess_vs_0050_all_days=float((pc - e)[ok].corr((s - e)[ok])),
             corr_daily_on_held_days=float(pc[ok & held].corr(s[ok & held])),
             corr_daily_excess_on_held_days=float((pc - e)[ok & held].corr((s - e)[ok & held])),
             note='組合（現金版）日報酬 vs SURGE E0|W10_70 日報酬；SURGE 只到 2026-10-22、只有上市。')
    return o


def capacity(T):
    a = T.adv20
    return dict(adv20_median=float(a.median()), adv20_p25=float(a.quantile(.25)), adv20_p10=float(a.quantile(.10)),
                entry_day_amount_median=float(pd.Series(T.entry_amt, dtype=float).median()),
                capital_at_5pct_adv_median=float(0.05 * a.median() / L.CAP), capital_at_5pct_adv_p25=float(0.05 * a.quantile(.25) / L.CAP),
                note='單檔下單 ≤ 20 日均成交值 5%、每檔權重 ≤20% → 可容納總資金 ≈ 5%×ADV20÷20%（中位數／第 25 百分位）。')


res = dict(id='S116', frozen_cell=FZ, definition=F['definition'], train_gate_passed=F['train_gate_passed'],
           period=f'進場 {L.VALID[0]}～{L.VALID[1]}；組合與 0050 算到 {e5_last.date()}（0050 含息序列終點）')
b = L.perf(e5r[(e5r.index >= PER['valid'][0]) & (e5r.index <= PER['valid'][1])])
res['benchmark_0050'] = b
out_cells = {}
for k, c in L.CELLS.items():
    T, skip = L.gen_trades(D, P, c['L'], c['thr'], L.VALID)
    s = L.summarize(T); s['skipped'] = skip
    pc = L.portfolio(D, T, PER['valid'], 'cash'); p5 = L.portfolio(D, T, PER['valid'], '0050')
    s['portfolio_cash'] = L.perf(pc); s['portfolio_0050'] = L.perf(p5)
    if k == FZ:
        T.drop(columns=['path']).to_csv(H / 'valid_trades.csv.gz', index=False)
        s['events_per_year'] = {int(y): int(n) for y, n in pd.to_datetime(T.entry).dt.year.value_counts().sort_index().items()}
        s['capacity'] = capacity(T)
        s['surge'] = surge_rel(T, pc, PER['valid'])
        Tt, _ = L.gen_trades(D, P, c['L'], c['thr'], L.TRAIN)
        s['surge_train_period_descriptive'] = surge_rel(Tt, L.portfolio(D, Tt, PER['train'], 'cash'), PER['train'])
        s['capacity_train'] = capacity(Tt)
        To, sko = L.gen_trades(D, P, c['L'], c['thr'], L.VALID, mode='oracle', R4=R4)
        so = L.summarize(To)
        s['oracle_reference'] = {kk: so[kk] for kk in ('n', 'mean_net', 'mean_excess_net', 'median_excess_net', 't_month', 't_year', 'drop_top5_mean_excess_net', 'by_year')}
        c1 = s['mean_excess_net'] > 0
        c2 = max(s['t_month'] or -9, s['t_year'] or -9) >= 2
        c3 = s['drop_top5_mean_excess_net'] > 0
        c4 = (s['portfolio_0050']['cagr'] > b['cagr']) or (s['portfolio_0050']['sharpe'] > b['sharpe']) or (s['portfolio_cash']['sharpe'] > b['sharpe'])
        res['decision'] = dict(mean_excess_net_gt0=bool(c1), t_ge2=bool(c2), drop_top5_gt0=bool(c3), portfolio_beats_0050=bool(c4),
                               verdict='通過' if (c1 and c2 and c3 and c4) else '不通過')
        res['frozen'] = s
    else:
        out_cells[k] = {kk: s[kk] for kk in ('n', 'mean_net', 'mean_excess_net', 'median_excess_net', 't_month', 't_year', 'drop_top5_mean_excess_net', 'portfolio_cash', 'portfolio_0050', 'by_year') if kk in s}
    print(k, s['n'], round(s['mean_excess_net'], 4), s['t_month'], flush=True)
res['other_cells_descriptive'] = out_cells
(H / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
print(json.dumps(res['decision'], ensure_ascii=False))
print(json.dumps(res['frozen'], ensure_ascii=False, indent=1, default=str)[:5000])
