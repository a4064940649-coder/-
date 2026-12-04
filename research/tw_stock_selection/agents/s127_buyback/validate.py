#!/usr/bin/env python3
"""S127 步驟 4：驗證期（公告日 2020-11-01～2026-10-31），只跑凍結格、只跑一次。輸出 results.json、valid_trades.csv.gz。"""
import json, math, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s127lib as L
assert L.sha(L.HERE / 'PREREG.json') == open(L.HERE / 'PREREG.sha256').read().split()[0]
assert L.sha(L.HERE / 'FROZEN.json') == open(L.HERE / 'FROZEN.sha256').read().split()[0]
assert not (L.HERE / 'results.json').exists(), '驗證只能跑一次'
FZ = json.load(open(L.HERE / 'FROZEN.json')); cell = FZ['frozen_cell']
ev = pd.read_csv(L.HERE / 'events.csv.gz', parse_dates=['ann_date', 'board_date'], dtype={'code': str, 'ann_time': str})
P = L.Px(); cand = L.candidates(P, ev)
T = L.run_cell(P, cand, cell, L.VALID)
T.to_csv(L.HERE / 'valid_trades.csv.gz', index=False)
S = L.summ(T); ok = T[T['status'] == 'ok']
res = dict(id='S127', frozen_cell=cell, definition=L.CELLS[cell], period=L.VALID, cost='買 0.1425%、賣 0.1425%＋0.3%、滑價每邊 0.3%（主）', summary=S)
top5 = ok.nlargest(5, 'net')
res['top5'] = [f'{r.code} {r.entry} {r.net*100:+.1f}%' for r in top5.itertuples()]


def stats(r):
    r = pd.Series(r).dropna(); eq = (1 + r).cumprod(); n = len(r)
    return dict(days=int(n), total=float(eq.iloc[-1] - 1), cagr=float(eq.iloc[-1] ** (252 / n) - 1), vol=float(r.std() * math.sqrt(252)),
                sharpe=float(r.mean() / r.std() * math.sqrt(252)), maxdd=float((eq / eq.cummax() - 1).min()))


# ---------------- 日曆時間組合 ----------------
def portfolio(T, nslot=L.NSLOT, slip=L.SLIP_MAIN):
    tr = T[T['status'].isin(['ok', 'open'])].copy()
    tr['j'] = [P.ci[c] for c in tr['code']]
    by_e = {}
    for r in tr.sort_values(['e', 'code']).itertuples():
        by_e.setdefault(int(r.e), []).append(r)
    d0 = int(np.searchsorted(P.idx.values, np.datetime64(pd.Timestamp('2020-11-02')), side='left'))
    u50 = 1.0 / P.E50O[d0]; pos = []; nav = []; npos = []; wstk = []; skipped = 0; taken = 0; held = []
    for d in range(d0, P.T):
        flow = 0.0; keep = []
        val_open = 0.0
        for p in pos:
            po = P.AO[d, p['j']] if np.isfinite(P.AO[d, p['j']]) else P.AF[d - 1, p['j']]
            val_open += p['sh'] * po
            if p['x'] == d:
                px = P.AO[d, p['j']] if p['how'] == 'open' else P.AF[d, p['j']]
                flow += p['sh'] * px * (1 - L.SELL - slip)
            else:
                keep.append(p)
        nav_open = val_open + u50 * P.E50O[d]
        pos = keep
        for r in by_e.get(d, []):
            if len(pos) >= nslot:
                skipped += 1; continue
            amt = nav_open / nslot
            sh = amt / (1 + L.BUY + slip) / P.AO[d, r.j]
            x = int(r.x) if r.status == 'ok' else 10 ** 9
            pos.append(dict(j=r.j, sh=sh, x=x, how=r.how if r.status == 'ok' else 'open', code=r.code)); flow -= amt; taken += 1
        if flow > 0:
            u50 += flow * (1 - L.E50_BUY) / P.E50O[d]
        elif flow < 0:
            u50 -= (-flow) / (1 - L.E50_SELL) / P.E50O[d]
        sv = sum(p['sh'] * P.AF[d, p['j']] for p in pos)
        v = sv + u50 * P.E50C[d]
        nav.append(v); npos.append(len(pos)); wstk.append(sv / v); held.append([p['code'] for p in pos])
    idx = P.idx[d0:]
    nav = pd.Series(nav, idx)
    r = nav.pct_change(); r.iloc[0] = nav.iloc[0] / 1.0 - 1
    e50 = pd.Series(P.E50C[d0:], idx); rb = e50.pct_change(); rb.iloc[0] = e50.iloc[0] / P.E50O[d0] - 1
    return r, rb, dict(taken=taken, skipped_full=skipped, avg_positions=float(np.mean(npos)), max_positions=int(max(npos)), avg_stock_weight=float(np.mean(wstk)),
                       days_with_position=float(np.mean(np.array(npos) > 0)), min_u50=float(u50)), held, pd.Series(wstk, idx)


r, rb, info, held, wstk = portfolio(T)
r1, _, info1, _, _ = portfolio(T, slip=L.SLIP_ALT)
res['portfolio'] = dict(rule=f'最多 {L.NSLOT} 檔、進場時每檔佔當時淨值 1/{L.NSLOT}、閒置放 0050 含息（0050 進出：手續費 0.1425%、ETF 稅 0.1%、滑價 0.1%／邊）；2020-11-02 開盤～2026-10-22 收盤',
                        strategy=stats(r), e50=stats(rb), strategy_slip01=stats(r1), info=info,
                        by_year={int(y): dict(strategy=float((1 + g).prod() - 1), e50=float((1 + rb[g.index]).prod() - 1)) for y, g in r.groupby(r.index.year)})
# 純事件股等權（不含 0050）的日報酬：收盤對收盤，當日收盤前已持有的部位
AFr = pd.DataFrame(P.AF, index=P.idx).pct_change()
pure = []
for i, d in enumerate(r.index):
    hs = held[i - 1] if i > 0 else []
    pure.append(np.nanmean([AFr.iloc[P.idx.get_loc(d), P.ci[c]] for c in hs]) if hs else np.nan)
pure = pd.Series(pure, r.index)

# ---------------- 判定 ----------------
ps, bs = res['portfolio']['strategy'], res['portfolio']['e50']
J = dict(
    J1_net_gt0_t_ge2=bool(S['net_mean_pct'] > 0 and (S['t_net'] or 0) >= 2),
    J2_ex50_gt0=bool(S['ex50_mean_pct'] > 0),
    J3_ex_pool_gt0_t_ge2=bool(S['ex_pool_mean_pct'] > 0 and (S['t_ex_pool'] or 0) >= 2),
    J4_drop_top5_gt0=bool(S['net_drop_top5_pct'] > 0),
    J5_portfolio_cagr_and_sharpe_gt_0050=bool(ps['cagr'] > bs['cagr'] and ps['sharpe'] > bs['sharpe']))
res['verdict'] = dict(items=J, passed=bool(all(J.values())), text='通過' if all(J.values()) else '不通過')

# ---------------- SURGE ----------------
nv = pd.read_csv(L.SURGE_NAV, parse_dates=['date']).set_index('date')[L.SURGE_COL]
sr = nv.pct_change().dropna()
Jn = pd.concat([r.rename('port'), rb.rename('e50'), sr.rename('surge'), pure.rename('pure')], axis=1, join='inner')
Jn = Jn[Jn.index >= r.index[1]]
sg = dict(corr_port_vs_surge=float(Jn['port'].corr(Jn['surge'])), corr_e50_vs_surge=float(Jn['e50'].corr(Jn['surge'])),
          corr_port_excess_vs_surge=float((Jn['port'] - Jn['e50']).corr(Jn['surge'])), corr_port_excess_vs_surge_excess=float((Jn['port'] - Jn['e50']).corr(Jn['surge'] - Jn['e50'])),
          corr_pure_event_basket_vs_surge=float(Jn['pure'].corr(Jn['surge'])), n_days_pure=int(Jn['pure'].notna().sum()),
          corr_pure_event_basket_vs_e50=float(Jn['pure'].corr(Jn['e50'])), surge_stats_same_period=stats(Jn['surge']))
st = pd.read_csv(L.SURGE_TRADES, dtype={'code': str}, parse_dates=['ent_date', 'exit_date'])
mine = set(); 
for t in T[T['status'].isin(['ok', 'open'])].itertuples():
    x = int(t.x) if t.status == 'ok' else P.T - 1
    for d in P.idx[int(t.e):x]:
        mine.add((t.code, d))
sset = set()
for t in st.itertuples():
    for d in P.idx[(P.idx >= t.ent_date) & (P.idx < t.exit_date)]:
        sset.add((t.code, d))
sset = {k for k in sset if k[1] >= r.index[0]}
both = mine & sset
ovt = 0
for t in ok.itertuples():
    a, b = pd.Timestamp(t.entry), pd.Timestamp(t.exit)
    if ((st['code'] == t.code) & (st['ent_date'] < b) & (st['exit_date'] > a)).any():
        ovt += 1
sg['overlap'] = dict(my_stock_days=len(mine), surge_stock_days_same_period=len(sset), common_stock_days=len(both), share_of_mine=len(both) / max(len(mine), 1),
                     share_of_surge=len(both) / max(len(sset), 1), my_trades_overlapping_a_surge_holding=ovt, my_trades=int(len(ok)), common_codes=sorted({k[0] for k in both}))
wins = {'2022_full_year': ('2022-01-01', '2022-12-31'), '2024-07_to_2025-04': ('2024-07-01', '2025-04-30')}
bw = {}
for k, (a, b) in wins.items():
    g = Jn.loc[a:b]
    te = ok[(ok['entry'] >= a) & (ok['entry'] <= b)]
    bw[k] = dict(port=stats(g['port']), e50=stats(g['e50']), surge=stats(g['surge']), combo_50_50=stats(0.5 * g['port'] + 0.5 * g['surge']),
                 trades_entered=dict(n=int(len(te)), net_pct=float(te['net'].mean() * 100) if len(te) else None, ex50_pct=float(te['ex50'].mean() * 100) if len(te) else None,
                                     ex_pool_pct=float(te['ex_pool'].mean() * 100) if len(te) else None, win_pct=float((te['net'] > 0).mean() * 100) if len(te) else None),
                 avg_stock_weight=float(wstk.loc[a:b].mean()))
sg['bear_windows'] = bw
sg['combo_full_period'] = dict(surge=stats(Jn['surge']), port=stats(Jn['port']), half_half=stats(0.5 * Jn['port'] + 0.5 * Jn['surge']))
res['surge'] = sg
# ---------------- 容量 ----------------
v = ok['v20']
q = {f'p{int(k*100)}': float(x) for k, x in v.quantile([.1, .25, .5, .75, .9]).items()}
res['capacity'] = dict(v20_twd=q, note='事件股進場前 20 日均成交額。假設單筆下單不超過該股 20 日均成交額的 5%，每檔佔資金 1/20：',
                       capital_if_slot_le_5pct_adv=dict(at_p10=q['p10'] * 0.05 * L.NSLOT, at_p25=q['p25'] * 0.05 * L.NSLOT, at_median=q['p50'] * 0.05 * L.NSLOT),
                       events_per_year=float(len(ok) / 6.0), limit_up_missed=int((T['status'] == 'limit_up').sum()))
json.dump(res, open(L.HERE / 'results.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(res, ensure_ascii=False, indent=1))
