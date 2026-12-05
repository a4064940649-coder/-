#!/usr/bin/env python3
"""S127 事後分析（不改判定；不重跑驗證、不換格、不改 s127lib／validate.py／results.json）。輸出 posthoc.json。

為什麼需要：validate.py 的日曆時間組合在 2025-06 0050 分割停牌日（0050 沒有開盤價）之後淨值變成 NaN，
results.json 裡的組合數字只反映到 2025-06 中為止（1,094 天），J5 與 SURGE 相關等數字因此不完整；另有 7 筆交易缺 0050 對照。
這裡只在記憶體裡把「0050 無開盤日」補成前一日含息收盤，用 valid_trades.csv.gz 既有的那批交易（不重新選事件）重算組合與 SURGE 對照。
J1、J3、J4 與這個缺值無關，第一次執行的數字就是正式數字。"""
import json, math, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s127lib as L
P = L.Px()
prev = pd.Series(P.E50C).shift(1).to_numpy()
miss = ~np.isfinite(P.E50O) & np.isfinite(prev)
fill_days = [str(d.date()) for d in P.idx[miss]]
P.E50O = np.where(np.isfinite(P.E50O), P.E50O, prev)
T = pd.read_csv(L.HERE / 'valid_trades.csv.gz', dtype={'code': str})
ok = T[T['status'] == 'ok'].copy()
out = dict(label='事後分析，不改判定', e50_open_filled_days=fill_days)
# 0050 對照補齊
e = ok['e'].astype(int).to_numpy(); xn = ok['x_nom'].astype(int).to_numpy()
ok['e50_f'] = P.E50O[xn] / P.E50O[e] - 1; ok['ex50_f'] = ok['net'] - ok['e50_f']
out['ex50_all_trades'] = dict(n=int(len(ok)), ex50_mean_pct=float(ok['ex50_f'].mean() * 100), t=L.cluster_t(ok['ex50_f'], ok['ym']), e50_mean_pct=float(ok['e50_f'].mean() * 100),
                              by_year={int(k): float(g['ex50_f'].mean() * 100) for k, g in ok.groupby('yr')})


def stats(r):
    r = pd.Series(r).dropna(); eq = (1 + r).cumprod(); n = len(r)
    return dict(days=int(n), total=float(eq.iloc[-1] - 1), cagr=float(eq.iloc[-1] ** (252 / n) - 1), vol=float(r.std() * math.sqrt(252)),
                sharpe=float(r.mean() / r.std() * math.sqrt(252)), maxdd=float((eq / eq.cummax() - 1).min()))


def portfolio(T, nslot=L.NSLOT, slip=L.SLIP_MAIN, idle50=True):
    """與 validate.py 同一套規則；idle50=False＝閒置資金放現金（報酬 0），用來看事件股本身的貢獻。"""
    tr = T[T['status'].isin(['ok', 'open'])].copy()
    tr['j'] = [P.ci[c] for c in tr['code']]
    by_e = {}
    for r in tr.sort_values(['e', 'code']).itertuples():
        by_e.setdefault(int(r.e), []).append(r)
    d0 = int(np.searchsorted(P.idx.values, np.datetime64(pd.Timestamp('2020-11-02')), side='left'))
    EO = P.E50O if idle50 else np.ones(P.T); EC = P.E50C if idle50 else np.ones(P.T)
    cb, cs = (L.E50_BUY, L.E50_SELL) if idle50 else (0.0, 0.0)
    u50 = 1.0 / EO[d0]; pos = []; nav = []; npos = []; wstk = []; skipped = 0; taken = 0; held = []
    for d in range(d0, P.T):
        flow = 0.0; keep = []; val_open = 0.0
        for p in pos:
            po = P.AO[d, p['j']] if np.isfinite(P.AO[d, p['j']]) else P.AF[d - 1, p['j']]
            val_open += p['sh'] * po
            if p['x'] == d:
                px = P.AO[d, p['j']] if p['how'] == 'open' else P.AF[d, p['j']]
                flow += p['sh'] * px * (1 - L.SELL - slip)
            else:
                keep.append(p)
        nav_open = val_open + u50 * EO[d]
        pos = keep
        for r in by_e.get(d, []):
            if len(pos) >= nslot:
                skipped += 1; continue
            amt = nav_open / nslot
            sh = amt / (1 + L.BUY + slip) / P.AO[d, r.j]
            x = int(r.x) if r.status == 'ok' else 10 ** 9
            pos.append(dict(j=r.j, sh=sh, x=x, how=r.how if r.status == 'ok' else 'open', code=r.code)); flow -= amt; taken += 1
        if flow > 0:
            u50 += flow * (1 - cb) / EO[d]
        elif flow < 0:
            u50 -= (-flow) / (1 - cs) / EO[d]
        sv = sum(p['sh'] * P.AF[d, p['j']] for p in pos)
        v = sv + u50 * EC[d]
        nav.append(v); npos.append(len(pos)); wstk.append(sv / v); held.append([p['code'] for p in pos])
    idx = P.idx[d0:]
    nav = pd.Series(nav, idx); r = nav.pct_change(); r.iloc[0] = nav.iloc[0] - 1
    e50 = pd.Series(P.E50C[d0:], idx); rb = e50.pct_change(); rb.iloc[0] = e50.iloc[0] / P.E50O[d0] - 1
    info = dict(taken=taken, skipped_full=skipped, avg_positions=float(np.mean(npos)), max_positions=int(max(npos)), avg_stock_weight=float(np.mean(wstk)),
                days_with_position=float(np.mean(np.array(npos) > 0)), min_idle_units=float(u50))
    return r, rb, info, held, pd.Series(wstk, idx)


r, rb, info, held, wstk = portfolio(T)
r1 = portfolio(T, slip=L.SLIP_ALT)[0]
rc, _, infoc, _, _ = portfolio(T, idle50=False)
out['portfolio'] = dict(rule='同 validate.py（最多 20 檔、每檔 1/20、閒置放 0050 含息）；2020-11-02 開盤～2026-10-22 收盤', strategy=stats(r), e50=stats(rb), strategy_slip01=stats(r1), info=info,
                        idle_in_cash_version=dict(stats=stats(rc), info=infoc, note='閒置放現金（0 報酬）：只看事件股部位的貢獻'),
                        by_year={int(y): dict(strategy=float((1 + g).prod() - 1), e50=float((1 + rb[g.index]).prod() - 1)) for y, g in r.groupby(r.index.year)})
ps, bs = out['portfolio']['strategy'], out['portfolio']['e50']
out['J5_recomputed'] = dict(passed=bool(ps['cagr'] > bs['cagr'] and ps['sharpe'] > bs['sharpe']), note='補值後重算的 J5；正式判定仍以 results.json 為準（那裡也是不過）')
AFr = pd.DataFrame(P.AF, index=P.idx).pct_change()
pure = [np.nan]
for i in range(1, len(r)):
    hs = held[i - 1]
    pure.append(float(np.nanmean([AFr.iat[P.idx.get_loc(r.index[i]), P.ci[c]] for c in hs])) if hs else np.nan)
pure = pd.Series(pure, r.index)
nv = pd.read_csv(L.SURGE_NAV, parse_dates=['date']).set_index('date')[L.SURGE_COL]
sr = nv.pct_change().dropna()
J = pd.concat([r.rename('port'), rb.rename('e50'), sr.rename('surge'), pure.rename('pure'), rc.rename('cashver')], axis=1, join='inner').iloc[1:]
sg = dict(n_days=int(len(J)), corr_port_vs_surge=float(J['port'].corr(J['surge'])), corr_e50_vs_surge=float(J['e50'].corr(J['surge'])),
          corr_port_minus_e50_vs_surge=float((J['port'] - J['e50']).corr(J['surge'])), corr_port_minus_e50_vs_surge_minus_e50=float((J['port'] - J['e50']).corr(J['surge'] - J['e50'])),
          corr_pure_event_basket_vs_surge=float(J['pure'].corr(J['surge'])), corr_pure_event_basket_vs_e50=float(J['pure'].corr(J['e50'])), n_days_pure=int(J['pure'].notna().sum()),
          monthly_corr_port_vs_surge=float(((1 + J['port']).groupby(J.index.to_period('M')).prod() - 1).corr((1 + J['surge']).groupby(J.index.to_period('M')).prod() - 1)),
          monthly_corr_pure_vs_surge=float(((1 + J['pure'].fillna(0)).groupby(J.index.to_period('M')).prod() - 1).corr((1 + J['surge']).groupby(J.index.to_period('M')).prod() - 1)))
bw = {}
for k, (a, b) in {'2022_full_year': ('2022-01-01', '2022-12-31'), '2024-07_to_2025-04': ('2024-07-01', '2025-04-30')}.items():
    g = J.loc[a:b]; te = ok[(ok['entry'] >= a) & (ok['entry'] <= b)]
    bw[k] = dict(port=stats(g['port']), e50=stats(g['e50']), surge=stats(g['surge']), half_half=stats(0.5 * g['port'] + 0.5 * g['surge']), event_basket_idle_cash=stats(g['cashver']),
                 trades_entered=dict(n=int(len(te)), net_pct=float(te['net'].mean() * 100), win_pct=float((te['net'] > 0).mean() * 100), ex50_pct=float(te['ex50_f'].mean() * 100), ex_pool_pct=float(te['ex_pool'].mean() * 100)),
                 avg_stock_weight=float(wstk.loc[a:b].mean()))
sg['bear_windows'] = bw
sg['full_period'] = dict(surge=stats(J['surge']), port=stats(J['port']), e50=stats(J['e50']), half_half=stats(0.5 * J['port'] + 0.5 * J['surge']), surge50_e50_50=stats(0.5 * J['e50'] + 0.5 * J['surge']))
out['surge'] = sg
# 既有交易的切片（描述）
def sl(g):
    return dict(n=int(len(g)), net_pct=float(g['net'].mean() * 100), median_net_pct=float(g['net'].median() * 100), ex_pool_pct=float(g['ex_pool'].mean() * 100), t_ex_pool=L.cluster_t(g['ex_pool'], g['ym']), ex50_pct=float(g['ex50_f'].mean() * 100))
out['slices_of_frozen_cell_trades'] = dict(note='都是凍結格 G2 那 188 筆的再切片，僅供描述',
    drop_gt10=sl(ok[ok['r20'] < -0.10]), drop_le10=sl(ok[ok['r20'] >= -0.10]),
    v20_lt_1e8=sl(ok[ok['v20'] < 1e8]), v20_1e8_1e9=sl(ok[(ok['v20'] >= 1e8) & (ok['v20'] < 1e9)]), v20_ge_1e9=sl(ok[ok['v20'] >= 1e9]),
    y2020_2022=sl(ok[ok['yr'] <= 2022]), y2023_2026=sl(ok[ok['yr'] >= 2023]),
    ex_pool_positive_share=float((ok['ex_pool'] > 0).mean()), ex_pool_winsor_1_99_mean_pct=float(ok['ex_pool'].clip(ok['ex_pool'].quantile(.01), ok['ex_pool'].quantile(.99)).mean() * 100))
json.dump(out, open(L.HERE / 'posthoc.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
