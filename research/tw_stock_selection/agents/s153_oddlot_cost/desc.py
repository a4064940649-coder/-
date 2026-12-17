#!/usr/bin/env python3
"""S153 步驟二：零股公開資料的描述性估計（不看任何策略報酬；不跑引擎）。
資料（全部本機、只讀）：
  ODD ＝ /home/user/stevenhsiehsheng-ctrl/tw-stock-screener/data/extras/oddlot_hist.csv.gz
        （公開 GitHub 倉庫的本機副本，commit f97d2cd2；來源＝證交所 TWT53U、櫃買 odd_result＝【盤後零股】14:30 單一價撮合；不是盤中零股）
  OFF ＝ ../o_open_impact_calib/data/official_daily.parquet（官方日 K，2023-10～2026-10-27）
  TRD ＝ ../s37_execution/trades_base.csv.gz（SURGE 標準引擎買進紀錄，20 條路徑）
  SD、BARS ＝ ../o_open_impact_calib/data/stockdays.parquet、bars.parquet（Yahoo 5 分 K，前 300 池，2024-02-15～2026-04-01）
輸出 desc.json。用法：python3 -I -B desc.py"""
import json, hashlib
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent
ODD = Path('/home/user/stevenhsiehsheng-ctrl/tw-stock-screener/data/extras/oddlot_hist.csv.gz')
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
R = dict(inputs={str(p): sha(p) for p in (ODD, AG / 'o_open_impact_calib/data/official_daily.parquet', AG / 's37_execution/trades_base.csv.gz')})

def q(v, bp=True):
    v = np.asarray(v, float); v = v[np.isfinite(v)]; k = 1e4 if bp else 1.0
    if len(v) == 0: return dict(n=0)
    return dict(n=int(len(v)), mean=float(v.mean() * k), sd=float(v.std(ddof=1) * k) if len(v) > 1 else None,
                p5=float(np.percentile(v, 5) * k), p25=float(np.percentile(v, 25) * k), p50=float(np.percentile(v, 50) * k),
                p75=float(np.percentile(v, 75) * k), p95=float(np.percentile(v, 95) * k), share_pos=float((v > 1e-9).mean()), share_zero=float((np.abs(v) <= 1e-9).mean()))

# ---------- A. 資料性質：盤後（單一價）還是盤中？
o = pd.read_csv(ODD, dtype={'code': str}); o['date'] = pd.to_datetime(o.date)
x = o[o.shares > 0]; e = x.amount - x.price * x.shares
R['A_nature'] = dict(rows=int(len(o)), rows_traded=int(len(x)), days=int(o.date.nunique()), d0=str(o.date.min().date()), d1=str(o.date.max().date()),
                     amount_minus_price_x_shares=dict(max=float(e.max()), min=float(e.min()), share_le0=float((e <= 1e-6).mean())),
                     big_rows_rel_dev_p99=float((x[x.amount >= 1e6].amount / x[x.amount >= 1e6].shares / x[x.amount >= 1e6].price - 1).abs().quantile(.99)),
                     note='成交金額一律 ≤ 價×股數、百萬元以上列相對差 p99 約 1bp → 每日單一成交價＝盤後零股（14:30 集合競價），不是盤中零股')

# ---------- B. 盤後零股相對整股收盤／開盤
h = pd.read_parquet(AG / 'o_open_impact_calib/data/official_daily.parquet'); h['date'] = pd.to_datetime(h.date); h['code'] = h.code.astype(str)
h = h.sort_values(['code', 'date']); h['val'] = h.vol * h.close
g = h.groupby('code'); h['V60_l1'] = g['val'].transform(lambda s: s.shift(1).rolling(60, min_periods=40).mean()); h['prevc'] = g['close'].shift(1)
m = o[(o.market == 'TWSE') & (o.code.str.len() == 4) & ~o.code.str.startswith('0')].merge(h[['code', 'date', 'open', 'close', 'vol', 'val', 'V60_l1', 'prevc']], on=['code', 'date'], how='inner')
m = m[(m.close > 0) & (m.vol > 0)]
m['px_prem'] = np.where(m.shares > 0, m.price / m.close - 1, np.nan)          # 盤後零股成交價 ÷ 整股收盤 − 1
m['px_open'] = np.where(m.shares > 0, m.price / m.open - 1, np.nan)           # 同上，對整股開盤（含整天行情，只看離散度）
m['buy_cost'] = m.ask / m.close - 1; m['sell_cost'] = 1 - m.bid / m.close    # 收盤後最佳賣價／買價相對整股收盤
m['day_ret'] = m.close / m.open - 1
m['odd_amt'] = m.amount
T = pd.read_csv(AG / 's37_execution/trades_base.csv.gz', dtype={'code': str}); T['ent_date'] = pd.to_datetime(T.ent_date); T['exit_date'] = pd.to_datetime(T.exit_date)
B = T[T.path == '100萬|+0']
codes_all = set(B.code); buys = set(zip(B.code, B.ent_date)); buys20 = set(zip(T.code, T.ent_date))
m['surge_code'] = m.code.isin(codes_all)
m['buy_day'] = [(c, d) in buys for c, d in zip(m.code, m.date)]
m['buy_day20'] = [(c, d) in buys20 for c, d in zip(m.code, m.date)]
hold = set()
days = sorted(h.date.unique())
for c, a, b_ in zip(B.code, B.ent_date, B.exit_date.fillna(pd.Timestamp('2026-10-22'))):
    for d in days:
        if a <= d <= b_: hold.add((c, d))
m['held'] = [(c, d) in hold for c, d in zip(m.code, m.date)]
R['B_universe'] = dict(rows=int(len(m)), codes=int(m.code.nunique()), surge_codes_in_window=int(m[m.surge_code].code.nunique()), surge_rows=int(m.surge_code.sum()),
                       buy_day_rows=int(m.buy_day.sum()), buy_day20_rows=int(m.buy_day20.sum()), held_rows=int(m.held.sum()))
def block(d):
    return dict(px_prem=q(d.px_prem), buy_cost=q(d.buy_cost), sell_cost=q(d.sell_cost), px_open=q(d.px_open), day_ret=q(d.day_ret),
                traded_share=float((d.shares > 0).mean()), odd_amt_median=float(d.odd_amt.median()), no_ask=float(d.ask.isna().mean()))
R['B_all_twse_stocks'] = block(m)
R['B_surge_codes_all_days'] = block(m[m.surge_code])
R['B_surge_held_days'] = block(m[m.held])
R['B_surge_buy_days_std_path'] = block(m[m.buy_day])
R['B_surge_buy_days_20paths'] = block(m[m.buy_day20])
R['B_buy_day_rows'] = m[m.buy_day][['date', 'code', 'open', 'close', 'price', 'shares', 'amount', 'bid', 'ask', 'px_prem', 'buy_cost', 'sell_cost']].assign(date=lambda d: d.date.dt.strftime('%Y-%m-%d')).round(5).to_dict('records')
s = m[m.surge_code].copy()
s['pbin'] = pd.cut(s.close, [0, 50, 100, 300, 1000, 1e9], labels=['<50', '50-100', '100-300', '300-1000', '>=1000'])
s['vbin'] = pd.cut(s.V60_l1, [0, 5e7, 2e8, 1e9, 1e13], labels=['<0.5億', '0.5-2億', '2-10億', '>=10億'])
R['B_surge_by_price'] = {str(k): block(d) for k, d in s.groupby('pbin', observed=True)}
R['B_surge_by_value'] = {str(k): block(d) for k, d in s.groupby('vbin', observed=True)}
# 跳動單位：半個跳動點相對價格
def tick(p): return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1.0 if p < 1000 else 5.0
s['tick_rel'] = s.close.map(tick) / s.close
s['buy_cost_ticks'] = (s.ask - s.close) / s.close.map(tick)
R['B_surge_tick'] = dict(tick_rel=q(s.tick_rel), buy_cost_in_ticks=q(s.buy_cost_ticks, bp=False))
# 0050
z = o[(o.code == '0050')]; 
R['B_0050_note'] = dict(rows=int(len(z)), odd_amt_median=float(z.amount.median()), spread_bp=q((z.ask - z.bid) / z.price))
# ---------- C. 09:00 開盤 → 之後幾分鐘的整股價格漂移（對帳雜訊的來源）
SD = pd.read_parquet(AG / 'o_open_impact_calib/data/stockdays.parquet'); BR = pd.read_parquet(AG / 'o_open_impact_calib/data/bars.parquet')
SD['date'] = pd.to_datetime(SD.date); BR['date'] = pd.to_datetime(BR.date); SD['code'] = SD.code.astype(str); BR['code'] = BR.code.astype(str)
d = SD[SD.full12].merge(BR, on=['code', 'date'])
d['r0900'] = np.log(d.c0900 / d.o_off)                       # 09:00 K 棒收盤（約 09:05）÷ 官方開盤
d['r0910'] = d.r0900 + d['09:05']                            # 09:10
d['r0915'] = d.r0910 + d['09:10']
d['r0930'] = d.r0915 + d[['09:15', '09:20', '09:25']].sum(axis=1)
d['rvwap'] = np.log(d.vwap_0905 / d.o_off)
d['buy'] = [(c, dd) in buys for c, dd in zip(d.code, d.date)]; d['buy20'] = [(c, dd) in buys20 for c, dd in zip(d.code, d.date)]
d['surge_code'] = d.code.isin(codes_all)
def drift(dd): return {k: q(dd[k]) for k in ('r0900', 'r0910', 'r0915', 'r0930', 'rvwap')}
R['C_drift_all'] = drift(d); R['C_drift_surge_codes'] = drift(d[d.surge_code]); R['C_drift_buy_std'] = drift(d[d.buy]); R['C_drift_buy_20paths'] = drift(d[d.buy20])
R['C_sig60_buy20_median'] = float(d[d.buy20].sig60_l1.median())
(HERE / 'desc.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=float), encoding='utf-8')
def show(k, f=('px_prem', 'buy_cost', 'sell_cost')):
    print(k)
    for ff in f:
        v = R[k][ff]; print('  ', ff, {a: (round(b, 1) if isinstance(b, float) else b) for a, b in v.items()})
    print('   traded', round(R[k]['traded_share'], 3), 'odd_amt_med', R[k]['odd_amt_median'], 'no_ask', round(R[k]['no_ask'], 3))
print(R['A_nature']); print(R['B_universe'])
for k in ('B_all_twse_stocks', 'B_surge_codes_all_days', 'B_surge_held_days', 'B_surge_buy_days_std_path', 'B_surge_buy_days_20paths'): show(k)
for kk in ('B_surge_by_price', 'B_surge_by_value'):
    for k, v in R[kk].items():
        print(kk, k, 'n', v['px_prem']['n'], 'px p50/p75/p95', [round(v['px_prem'].get(a, np.nan), 1) for a in ('p50', 'p75', 'p95')], 'ask p50/p75/p95', [round(v['buy_cost'].get(a, np.nan), 1) for a in ('p50', 'p75', 'p95')], 'bid p50/p75/p95', [round(v['sell_cost'].get(a, np.nan), 1) for a in ('p50', 'p75', 'p95')], 'oddamt', v['odd_amt_median'])
print(R['B_surge_tick']); print(R['B_0050_note'])
for k in ('C_drift_all', 'C_drift_surge_codes', 'C_drift_buy_std', 'C_drift_buy_20paths'):
    print(k, {a: (b['n'], round(b['mean'], 1), round(b['sd'], 1), round(b['p50'], 1)) for a, b in R[k].items()})
print(pd.DataFrame(R['B_buy_day_rows']).to_string())
