#!/usr/bin/env python3
"""NEW-07 第一階段可行性（只算件數、分布、PIT 時差；不算任何報酬、淨值、超額）。python3 -I -B phase1_feas.py
讀：insider_predeclare（上市 sii）、insider_holding irb110（只算 published 時差）、foreign_holding（issued_shares 月底快照）、
    new04/evlib.load_prices_ev（上市面板，只用成交值、掛牌、處置、全額交割做股池判定；不用報酬）。
輸出：phase1_feas.json（覆寫；本檔自己的產出）。"""
import sys, json, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
RAW = Path('/home/user/-/research/tw_stock_selection/raw')
META = RAW / 'ext_ownership/upstream_tsd/data/meta'
sys.path.insert(0, str(AG / 'new04'))
import evlib as E  # noqa: E402  只讀函式

out = {}
# ---------------- 事前申報（上市）
fs = sorted(glob.glob(str(META / 'insider_predeclare/insider_predeclare_*.csv.gz')))
P = pd.concat([pd.read_csv(f, dtype={'stock_id': str, 'holder_key': str}) for f in fs], ignore_index=True)
P = P[(P.market == 'sii') & P.stock_id.str.fullmatch(r'\d{4}', na=False)].copy()
P['declare_date'] = pd.to_datetime(P.declare_date)
P['qty'] = P.plan_own.fillna(0) + P.plan_trust.fillna(0)
mth = P.method.fillna('')
P['gift'] = mth.str.split('+').apply(lambda x: x == ['gift'])
P['trust'] = mth.str.split('+').apply(lambda x: x == ['trust'])
out['sii_rows'] = int(len(P)); out['sii_gift_rows'] = int(P.gift.sum()); out['sii_trust_rows'] = int(P.trust.sum())
out['gift_mixed_methods'] = int((mth.str.contains('gift') & ~P.gift).sum())
out['gift_transferee_type'] = P[P.gift].transferee_type.fillna('blank').value_counts().to_dict()
out['gift_valid_start_minus_declare_days'] = P[P.gift].assign(x=(pd.to_datetime(P.valid_start) - P.declare_date).dt.days).x.describe().to_dict()
out['gift_valid_len_days'] = P[P.gift].assign(x=(pd.to_datetime(P.valid_end) - pd.to_datetime(P.valid_start)).dt.days).x.describe().to_dict()
out['gift_declare_weekday'] = P[P.gift].declare_date.dt.weekday.value_counts().sort_index().to_dict()

# 發行股數：foreign_holding 月底快照（上市），取 declare_date 之前最近月底
fh = []
for f in sorted(glob.glob(str(META / 'foreign_holding/foreign_holding_*.csv.gz'))):
    d = pd.read_csv(f, dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id', 'issued_shares'])
    fh.append(d[(d.market == 'twse') & (d.issued_shares > 0)])
fh = pd.concat(fh, ignore_index=True); fh['date'] = pd.to_datetime(fh.date)
out['foreign_holding_range'] = [str(fh.date.min().date()), str(fh.date.max().date())]

G = P[P.gift].groupby(['stock_id', 'declare_date']).agg(qty=('qty', 'sum'), n_holder=('holder_key', 'nunique')).reset_index()
G = G.sort_values('declare_date')
fh = fh.sort_values('date').rename(columns={'stock_id': 'code'})
G = pd.merge_asof(G, fh[['date', 'code', 'issued_shares']].rename(columns={'date': 'sh_date'}), left_on='declare_date', right_on='sh_date',
                  left_by='stock_id', right_by='code', allow_exact_matches=False)
G['pct'] = G.qty / G.issued_shares * 100
out['gift_events_stockday'] = int(len(G)); out['gift_events_no_shares'] = int(G.issued_shares.isna().sum())
out['gift_pct_quantiles'] = G.pct.quantile([.1, .25, .5, .75, .9, .95, .99]).to_dict()
out['gift_month_dist_all'] = G.declare_date.dt.month.value_counts().sort_index().to_dict()

# MULTI：同公司 [d−30, d] 日曆日內 ≥ 2 位不同申報人有贈與申報（只用 d 以前已申報的）
rows = P[P.gift][['stock_id', 'declare_date', 'holder_key']].drop_duplicates()
multi = []
for c, g in rows.groupby('stock_id'):
    g = g.sort_values('declare_date')
    for d in g.declare_date.unique():
        w = g[(g.declare_date >= d - pd.Timedelta(days=30)) & (g.declare_date <= d)]
        multi.append((c, d, w.holder_key.nunique()))
M = pd.DataFrame(multi, columns=['stock_id', 'declare_date', 'n30'])
G = G.merge(M, on=['stock_id', 'declare_date'], how='left')

# ---------------- 股池（訊號日＝申報日之後第一個交易日的前一日）
D = E.load_prices_ev(None)
IDX, ci = D['IDX'], D['ci']
D['DISP_X'], D['FD_X'], _ = E.load_lists(IDX, ci)
codes = pd.Series(D['COLS'])
D['common'] = (codes.str.fullmatch(r'[1-9]\d{3}') & ~codes.str.startswith('91')).to_numpy()
amt60 = E.roll_mean(D['AMT0'], 60)
base = (D['MK'] == 1) & D['common'][None, :] & ~D['INNOV'] & D['has'] & (D['nbar'] >= 60) & ~D['DISP_X'] & ~D['FD_X']
out['calendar'] = dict(first=str(IDX[0].date()), last=str(IDX[-1].date()), n=len(IDX), has_2025_06_12=bool(pd.Timestamp('2025-06-12') in IDX))
tt, jj, inp = [], [], []
for c, d in zip(G.stock_id, G.declare_date):
    e = int(np.searchsorted(IDX.values, np.datetime64(d), side='right'))
    if c not in ci or e >= len(IDX) or e < 1:
        tt.append(-1); jj.append(-1); continue
    tt.append(e - 1); jj.append(ci[c])
G['t'] = tt; G['j'] = jj
ok = G.t >= 0
G['amt60'] = np.nan; G.loc[ok, 'amt60'] = amt60[G.t[ok], G.j[ok]]
G['base'] = False; G.loc[ok, 'base'] = base[G.t[ok], G.j[ok]]
G['sig_date'] = pd.NaT; G.loc[ok, 'sig_date'] = IDX[G.t[ok].to_numpy()]
G['y'] = G.declare_date.dt.year
tr = (G.declare_date >= '2007-12-31') & (G.declare_date <= '2019-03-31')
va = (G.declare_date >= '2019-04-01') & (G.declare_date <= '2026-10-22')
res = {}
for thr in [5e6, 1e7, 3e7, 1e8]:
    u = G.base & (G.amt60 >= thr)
    for nm, extra in [('ALL', u), ('BIG0.1', u & (G.pct >= 0.1)), ('BIG0.05', u & (G.pct >= 0.05)), ('MULTI', u & (G.n30 >= 2))]:
        res[f'{nm}|liq>={int(thr / 1e4)}萬'] = dict(train=int((extra & tr).sum()), valid=int((extra & va).sum()),
                                                  train_stocks=int(G[extra & tr].stock_id.nunique()), valid_stocks=int(G[extra & va].stock_id.nunique()))
out['events_in_universe'] = res
u = G.base & (G.amt60 >= 3e7)
out['year_table_liq3000'] = {int(y): dict(all=int((u & (G.y == y)).sum()), big01=int((u & (G.y == y) & (G.pct >= 0.1)).sum()),
                                         multi=int((u & (G.y == y) & (G.n30 >= 2)).sum())) for y in range(2008, 2027)}
out['month_dist_liq3000_train'] = G[u & tr].declare_date.dt.month.value_counts().sort_index().to_dict()
# 單一公司事件占比（集中度的事前檢查）
vc = G[u & tr].stock_id.value_counts()
out['train_top_company_event_share'] = dict(top1=float(vc.iloc[0] / vc.sum()), top10=float(vc.iloc[:10].sum() / vc.sum()), n_companies=int(len(vc)))
# 同時持有估計（不含報酬）：每個交易日，過去 H 個交易日內的股池事件數（上限前）
for H in (60, 120, 250):
    cnt = np.zeros(len(IDX))
    for t in G[u].t:
        cnt[t + 1: t + 1 + H] += 1
    s = pd.Series(cnt, index=IDX)
    out[f'concurrent_events_H{H}_liq3000'] = dict(train_median=float(s['2008-01':'2019-03'].median()), train_p10=float(s['2008-01':'2019-03'].quantile(.1)),
                                                 valid_median=float(s['2019-04':'2026-10'].median()), valid_p10=float(s['2019-04':'2026-10'].quantile(.1)))
# ---------------- IRB110 published 時差（PIT）
irb = pd.concat([pd.read_csv(f, usecols=['data_ym', 'published', 'market']) for f in sorted(glob.glob(str(META / 'insider_holding/irb110_*.csv.gz')))])
irb = irb[irb.market == 'sii'].drop_duplicates(['data_ym', 'published'])
me = pd.to_datetime(irb.data_ym.astype(str)) + pd.offsets.MonthEnd(0)
lag = (pd.to_datetime(irb.published) - me).dt.days
out['irb110_published_minus_monthend_days'] = lag.describe().to_dict()
out['irb110_months'] = int(irb.data_ym.nunique())
json.dump(out, open(HERE / 'phase1_feas.json', 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
