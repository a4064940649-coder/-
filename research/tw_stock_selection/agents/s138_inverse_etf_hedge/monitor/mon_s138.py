#!/usr/bin/env python3
"""MON-04 監控員獨立檢查 S138（不 import 原研究程式）。python3 -I -B mon_s138.py
1) 00632R 反分割、停牌、除息、其他日「收盤−漲跌＝前收」；0050 分割。
2) 自建 00632R 調整報酬，對「−1×0050 價格」與「−1×台指期近月」的日差年化、追蹤誤差、beta；整段持有報酬。
   台指期只在本機讀（raw/ext_taifex/），輸出只寫報酬統計，不寫任何期貨價格。
3) 凍結格 G2 淨值在反分割／停牌日附近有無假跳動。
4) 100 萬帳戶實務抽查：第一筆交易金額與張數、每筆占當日成交金額比例、每張金額範圍。
輸出 monitor/mon_s138_out.json。"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
TOP = HERE.parents[2]
RAW = TOP / 'raw'
OUT = {}
TRAIN = ('2015-07-02', '2021-12-31'); VALID = ('2022-01-01', '2026-10-22')

px = []
for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/*/*.parquet'))):
    d = pd.read_parquet(f, columns=['date', 'code', 'open', 'close', 'change', 'volume', 'amount', 'shares'])
    px.append(d[d.code.isin(['00632R', '0050'])])
px = pd.concat(px); px['date'] = pd.to_datetime(px['date']); px = px.drop_duplicates(['date', 'code'])
inv = px[px.code == '00632R'].set_index('date').sort_index()
e50 = px[px.code == '0050'].set_index('date').sort_index()

# ---------- 1. 事件 ----------
prev = inv.close.shift(1)
gap = (inv.close - inv.change - prev).abs()
big = gap[gap > 0.011]
OUT['inv_close_minus_change_ne_prev'] = {str(k.date()): dict(prev_close=float(prev[k]), close=float(inv.close[k]), change=float(inv.change[k]),
                                                             implied_ref=float(inv.close[k] - inv.change[k]),
                                                             ratio=float((inv.close[k] - inv.change[k]) / prev[k]),
                                                             shares_ratio=float(inv.shares.shift(1)[k] / inv.shares[k]))
                                         for k in big.index}
bd = pd.read_csv(TOP / 'agents/s135_hedge_switch/base_daily.csv.gz', parse_dates=['date']).set_index('date')
OUT['inv_halt_days_in_base'] = [str(x.date()) for x in bd.index.difference(inv.index) if x >= pd.Timestamp('2015-01-05')]
OUT['e50_halt_days_in_base'] = [str(x.date()) for x in bd.index.difference(e50.index)]
OUT['exec_days_in_inv_halt'] = [str(x.date()) for x in bd.index[bd.exec_day] if x in set(bd.index.difference(inv.index))]
OUT['exec_days_in_e50_halt'] = [str(x.date()) for x in bd.index[bd.exec_day] if x in set(bd.index.difference(e50.index))]
p50 = e50.close.shift(1); g50 = (e50.close - e50.change - p50).abs()
OUT['e50_close_minus_change_ne_prev'] = {str(k.date()): dict(prev_close=float(p50[k]), ref=float(e50.close[k] - e50.change[k])) for k in g50[g50 > 0.011].index}
ev = []
for f in sorted(glob.glob(str(RAW / 'twt49u/twse-exright/*/*.csv.gz'))):
    e = pd.read_csv(f, dtype={'code': str}); ev.append(e[e.code == '00632R'])
for f in sorted(glob.glob(str(RAW / 'tsd_extra/otc_exright/*/*.parquet'))):
    e = pd.read_parquet(f); ev.append(e[e.code == '00632R'])
OUT['inv_exright_rows'] = int(sum(len(x) for x in ev))

# ---------- 2. 調整報酬與工具統計 ----------
RS = pd.Timestamp('2024-12-11')
adj_i = inv.close.where(inv.index >= RS, inv.close * 7.0)
SP = pd.Timestamp('2025-06-18')
adj_5 = e50.close.where(e50.index >= SP, e50.close / 4.0)
ri = adj_i.pct_change(); r5 = adj_5.pct_change()
OUT['inv_ret_on_rsplit_day'] = float(ri[RS]); OUT['e50_price_ret_on_split_day'] = float(r5[SP])
OUT['inv_ret_on_rsplit_day_unadjusted'] = float(inv.close[RS] / inv.close.shift(1)[RS] - 1)

# 台指期近月（一般時段、非價差單）：每日持有「最後交易日 > 次一交易日」的最近月契約；日報酬＝昨日持有契約 今收/昨收
tx = pd.read_csv(RAW / 'ext_taifex/tables/fut_daily_TX.csv.gz', usecols=['date', 'expiry', 'session', 'is_spread', 'close', 'settle', 'volume'])
tx = tx[(tx.session == 'regular') & (tx.is_spread == 0)].copy(); tx['date'] = pd.to_datetime(tx['date'])
tx['p'] = tx.close.fillna(tx.settle)
lastd = tx[tx.volume > 0].groupby('expiry')['date'].max()
C = tx.pivot_table(index='date', columns='expiry', values='p', aggfunc='last')
cal = bd.index[bd.index >= '2015-06-01']
held = {}
for i, t in enumerate(cal):
    nxt = cal[i + 1] if i + 1 < len(cal) else t + pd.Timedelta(days=1)
    for e in sorted(lastd.index):
        if lastd[e] > nxt and t in C.index and np.isfinite(C.at[t, e]):
            held[t] = e; break
rtx = {}
for i in range(1, len(cal)):
    t, y = cal[i], cal[i - 1]
    e = held.get(y)
    if e is not None and t in C.index and np.isfinite(C.at[t, e]):
        rtx[t] = C.at[t, e] / C.at[y, e] - 1
rtx = pd.Series(rtx)
del tx, C


def stats(a, z):
    both = inv.index.intersection(e50.index)
    i_ = ri.reindex(both).loc[a:z].dropna(); f_ = r5.reindex(i_.index)
    d1 = i_ - (-f_)
    beta = float(np.cov(i_, f_)[0, 1] / np.var(f_, ddof=1))
    t_ = rtx.reindex(i_.index).dropna(); d2 = i_.reindex(t_.index) - (-t_)
    tw = r5.reindex(t_.index)
    hold = dict(inv=float((1 + i_).prod() - 1), ideal=float((1 - f_).prod() - 1), neg_tw50=float(-((1 + f_).prod() - 1)))
    return dict(days=int(len(i_)), gap_vs_minus50_mean_ann=float(d1.mean() * 245), te_vs_minus50_ann=float(d1.std() * np.sqrt(245)),
                beta_vs_50=beta, gap_vs_minus_tx_mean_ann=float(d2.mean() * 245), te_vs_minus_tx_ann=float(d2.std() * np.sqrt(245)),
                tx_minus_50price_ann=float((t_ - tw).mean() * 245), tx_days=int(len(t_)), hold_whole=hold)


OUT['inst_stats_mine'] = {'train': stats(*TRAIN), 'valid': stats(*VALID)}
rv = json.load(open(HERE.parent / 'results_valid.json'))
OUT['inst_stats_research'] = {p: {k: rv['inst_stats'][p][k] for k in ['days', 'gap_vs_ideal_mean_ann', 'te_vs_ideal_ann', 'beta_vs_tw50',
                                                                         'gap_vs_minus_tx_mean_ann', 'te_vs_minus_tx_ann', 'tx_minus_tw50_price_ann', 'hold_whole_period']}
                              for p in ['train', 'valid']}

# ---------- 3. G2 淨值在事件附近 ----------
nv = pd.read_csv(HERE.parent / 'valid_nav_INV_e50_k1.0.csv.gz', parse_dates=[0]); nv = nv.set_index(nv.columns[0])
g = nv['ret']; base = bd.navC.pct_change()
win = g.loc['2024-12-02':'2024-12-13']
OUT['G2_vs_base_daily_ret_rsplit_window'] = {str(k.date()): dict(G2=round(float(v), 5), base=round(float(base[k]), 5)) for k, v in win.items()}
OUT['G2_vs_base_daily_ret_e50split_window'] = {str(k.date()): dict(G2=round(float(g[k]), 5), base=round(float(base[k]), 5)) for k in g.loc['2025-06-10':'2025-06-19'].index}
eqg = (1 + g).cumprod()
OUT['G2_valid_metrics_from_file'] = dict(cagr=float(eqg.iloc[-1] ** (245 / len(g)) - 1), mdd=float((eqg / eqg.cummax() - 1).min()), n=int(len(g)))
OUT['G2_hedge_days_rsplit_window'] = {str(k.date()): float(v) for k, v in nv['hedge'].loc['2024-12-02':'2024-12-13'].items()}

# ---------- 4. 100 萬帳戶實務抽查 ----------
tr = rv['practical']['valid']['INV_e50_k1.0']['trades']
t0 = pd.Timestamp(tr[0]['date'])
# 第一筆：帳戶 100 萬從 2022-01-03 起跑，前一筆交易前沒有避險 → T＝100 萬×navO[t0]/navC[期初前一日]；V*＝1.0×stockfrac[t0 前一日]×T
d0 = bd.index[bd.index >= '2022-01-03'][0]; pre = bd.index[bd.index.get_loc(d0) - 1]; yday = bd.index[bd.index.get_loc(t0) - 1]
T = 1e6 * bd.navO[t0] / bd.navC[pre]; V = 1.0 * bd.stockfrac[yday] * T
o = float(inv.open[t0]); sh = V / o
OUT['first_trade_check'] = dict(date=str(t0.date()), mine_ntd=round(V), research_ntd=tr[0]['ntd_inv'], open_px_raw=o, research_px=tr[0]['px_inv'],
                                mine_lots=int(sh // 1000), mine_odd=int(round(sh - 1000 * (sh // 1000))), research_lots=tr[0]['lots_inv'],
                                research_odd=tr[0]['odd_inv'])
pct = []
for x in tr:
    d = pd.Timestamp(x['date']); amt = float(inv.amount[d])
    pct.append(dict(date=x['date'], mine=x['ntd_inv'] / amt, research=x['pct_of_day_amount'], amt_match=abs(amt - x['inv_day_amount_ntd']) < 1))
OUT['pct_of_day_amount_check'] = dict(max_mine=max(p['mine'] for p in pct), max_research=max(p['research'] for p in pct),
                                      all_amount_match=all(p['amt_match'] for p in pct), n_trades=len(tr),
                                      trade_months=[x['date'][:7] for x in tr])
OUT['ntd_range_G2'] = (min(x['ntd_inv'] for x in tr), max(x['ntd_inv'] for x in tr))
sel = inv.loc['2015-07-02':'2026-10-22'].close
OUT['inv_raw_price_range'] = dict(all=(float(sel.min()), float(sel.max())), trades=(min(x['px_inv'] for x in tr), max(x['px_inv'] for x in tr)),
                                  after_rsplit=(float(sel.loc['2024-12-11':].min()), float(sel.loc['2024-12-11':].max())))
amt_med = dict(train=float(inv.loc[TRAIN[0]:TRAIN[1]].amount.median()), y2024_2026=float(inv.loc['2024-01-01':'2026-10-22'].amount.median()),
               valid=float(inv.loc[VALID[0]:VALID[1]].amount.median()))
OUT['inv_amount_median'] = amt_med

# 17 筆交易的 00632R、0050 成交價對原始日 K 開盤價（逐筆）
pxchk = []
for x in tr:
    d = pd.Timestamp(x['date'])
    pxchk.append(dict(date=x['date'], inv_ok=abs(float(inv.open[d]) - x['px_inv']) < 1e-6,
                      e50_ok=(d in e50.index) and abs(float(e50.open[d]) - x['px_0050']) < 1e-6))
OUT['trade_price_vs_raw_open'] = dict(n=len(pxchk), inv_all_ok=all(p_['inv_ok'] for p_ in pxchk), e50_all_ok=all(p_['e50_ok'] for p_ in pxchk),
                                      bad=[p_ for p_ in pxchk if not (p_['inv_ok'] and p_['e50_ok'])])
json.dump(OUT, open(HERE / 'mon_s138_out.json', 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(OUT, ensure_ascii=False, indent=1, default=str))
