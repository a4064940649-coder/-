#!/usr/bin/env python3
"""S118 驗證期（只跑一次）：凍結格 → results.json、valid_trades.csv.gz。"""
import json, hashlib, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s118lib as L

H = L.HERE
pre = (H / 'PREREG.json').read_text(encoding='utf-8')
fro = (H / 'FROZEN.json').read_text(encoding='utf-8')
assert hashlib.sha256(pre.encode('utf-8')).hexdigest() == (H / 'PREREG.sha256').read_text().split()[0]
assert hashlib.sha256(fro.encode('utf-8')).hexdigest() == (H / 'FROZEN.sha256').read_text().split()[0]
F = json.loads(fro); cell = F['frozen_cell']
C = pd.read_csv(H / 'events_classified.csv.gz', dtype={'code': str}, parse_dates=['date', 'ann_date', 'fsc_eff'])
EV = C[C['cls'] == 'RIGHTS'].reset_index(drop=True)
P = L.Prices(set(EV['code']))
e50 = L.e50_series()
a, b = pd.Timestamp(L.VALID[0]), pd.Timestamp(L.VALID[1])

T, st = L.run_cell(P, EV, cell, L.VALID)
S = L.summarize(T, e50); S['status_counts'] = st
# 組合
port, r50, cinfo = L.combo(T, e50, a, b, M=5)
pc, p50 = L.perf(port), L.perf(r50)
J = dict(J1_mean_net_gt0=bool(S['mean_net'] > 0), J2_t_ge2=bool((S['t_month_cluster'] or -9) >= 2),
         J3_drop_top5_gt0=bool((S['drop_top5_mean_net'] or -9) > 0),
         J4_combo_beats_0050=bool(pc['cagr'] > p50['cagr'] or pc['sharpe'] > p50['sharpe']))
J['pass_all'] = all(J.values())
# 診斷：除權日開盤賣
Tx, stx = L.run_cell(P, EV, cell, L.VALID, exit_mode='open_x')
Sx = L.summarize(Tx, e50)
# 描述（不參與判定）：原發現的窗 G1
T1, st1 = L.run_cell(P, EV, 'G1', L.VALID)
S1 = L.summarize(T1, e50); S1['status_counts'] = st1
# 每年事件數
yr = {}
for y in range(2015, 2027):
    allr = EV[EV['date'].dt.year == y]
    yr[y] = dict(rights_twse=int((allr['mkt'] == 'twse').sum()), rights_tpex=int((allr['mkt'] == 'tpex').sum()),
                 traded_frozen=int((pd.to_datetime(T['exdate']).dt.year == y).sum()) if len(T) else 0)
# 容量
adv = T['adv60']
cap = dict(adv60_median=float(adv.median()), adv60_p25=float(adv.quantile(.25)), adv60_p75=float(adv.quantile(.75)),
           per_trade_5pct_adv_median=float(0.05 * adv.median()), per_trade_5pct_adv_p25=float(0.05 * adv.quantile(.25)),
           trades_per_year=float(len(T) / ((b - a).days / 365.25)),
           note='單筆以進場日成交 ≤ 5% 的 60 日均成交金額估；組合 5 份時，總資金上限約 5 × 單筆上限（取 p25 偏保守）。')
cap['portfolio_cap_5slots_p25'] = 5 * cap['per_trade_5pct_adv_p25']
# SURGE 重疊與相關
st_ = pd.read_csv(L.SURGE_TRADES, dtype={'code': str}, parse_dates=['ent_date', 'exit_date'])
ov = []
for r in T.itertuples():
    s = st_[(st_['code'] == r.code) & (st_['ent_date'] <= r.exit) & (st_['exit_date'] >= r.entry)]
    ov.append(len(s) > 0)
sd = L.surge_daily()
j = pd.concat([port - r50, port, sd, sd - r50.reindex(sd.index)], axis=1, keys=['combo_ex', 'combo', 'surge', 'surge_ex']).dropna()
# 事件段（只在有持股的日子）：等權持股日報酬
act = {}
for r in T.itertuples():
    for d, x in r.daily:
        act.setdefault(d, []).append(x)
sl = pd.Series({d: np.mean(v) for d, v in act.items()}).sort_index()
js = pd.concat([sl, sd], axis=1, keys=['sleeve', 'surge']).dropna()
sur = dict(overlap_share=float(np.mean(ov)) if ov else None, n_overlap=int(np.sum(ov)),
           corr_combo_excess_vs_surge=float(j['combo_ex'].corr(j['surge'])), corr_combo_vs_surge=float(j['combo'].corr(j['surge'])),
           corr_combo_excess_vs_surge_excess=float(j['combo_ex'].corr(j['surge_ex'])),
           corr_sleeve_activedays_vs_surge=float(js['sleeve'].corr(js['surge'])), n_days=int(len(j)), n_active_days=int(len(js)),
           surge_source=str(L.SURGE_NAV) + ' 欄 ' + L.SURGE_COL + '（到 2026-10-22）')
# 逐年組合 vs 0050
cy = {}
for y, g in pd.concat([port, r50], axis=1, keys=['c', 'e']).groupby(port.index.year):
    cy[int(y)] = dict(combo=float((1 + g['c']).prod() - 1), e50=float((1 + g['e']).prod() - 1))
R = dict(prereg_sha256=hashlib.sha256(pre.encode('utf-8')).hexdigest(), frozen_sha256=hashlib.sha256(fro.encode('utf-8')).hexdigest(),
         frozen_cell=cell, spec=L.CELLS[cell], period=list(L.VALID), summary=S, judgment=J,
         combo=dict(info=cinfo, combo=pc, e50=p50, by_year=cy, M=5),
         diagnostic_exit_open_x=dict(summary=Sx, status_counts=stx, note='除權日開盤賣、拿不到認股權價值（不參與判定）'),
         descriptive_G1_original_window=dict(summary=S1, note='原發現的 k=10 窗，驗證期描述用，不參與判定（事後多看一格，試驗數 +1）'),
         events_by_year=yr, capacity=cap, surge=sur)
json.dump(R, open(H / 'results.json', 'w'), ensure_ascii=False, indent=1, default=str)
T.drop(columns=['daily']).to_csv(H / 'valid_trades.csv.gz', index=False)
print(json.dumps(dict(n=S['n'], mean_net=S['mean_net'], t=S['t_month_cluster'], drop5=S['drop_top5_mean_net'], J=J, combo=pc, e50=p50,
                      G1=dict(n=S1['n'], mean=S1.get('mean_net'), t=S1.get('t_month_cluster')), openx=dict(n=Sx['n'], mean=Sx.get('mean_net'))), indent=1, default=str))
