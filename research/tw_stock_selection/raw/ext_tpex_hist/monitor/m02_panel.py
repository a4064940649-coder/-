#!/usr/bin/env python3
"""MON-D03 檢查 2：主表計數、日曆、欄位口徑、異常值掃描、內部一致性。
python3 -I -B monitor/m02_panel.py → monitor/out_m02.json、monitor/anomalies_m02.csv"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent.parent
RAW = H.parent
OUT = Path(__file__).resolve().parent
res = {}
P = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(H / 'tables/daily/*/*.parquet')))], ignore_index=True)
E = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(H / 'tables/daily_extra/*.parquet')))], ignore_index=True)
P['date'] = pd.to_datetime(P['date']); E['date'] = pd.to_datetime(E['date'])
P = P.merge(E[['date', 'code', 'change_raw', 'next_limit_up', 'next_limit_down']], on=['date', 'code'], how='left', validate='1:1')
days = pd.DatetimeIndex(sorted(P.date.unique()))
res['counts'] = {'rows': len(P), 'days': len(days), 'first': str(days[0].date()), 'last': str(days[-1].date()),
                 'by_year': P.groupby(P.date.dt.year).agg(days=('date', 'nunique'), rows=('code', 'size')).astype(int).to_dict('index'),
                 'saturdays': [str(d.date()) for d in days if d.weekday() == 5], 'sundays': [str(d.date()) for d in days if d.weekday() == 6],
                 'dup_date_code': int(P.duplicated(['date', 'code']).sum()),
                 'warrant_like_codes_in_main': int(P.code.str.fullmatch(r'7\d{4}').sum()),
                 'markets': P.market.unique().tolist(), 'null_code': int(P.code.isna().sum())}
# 日曆 vs 上市
tw = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'code'], dtype={'code': str})
tw['date'] = pd.to_datetime(tw['date'])
twd = set(tw.date[(tw.date >= '2007-07-02') & (tw.date <= '2014-12-31')].unique())
res['calendar'] = {'twse_days': len(twd), 'tpex_days': len(days), 'only_twse': sorted(str(pd.Timestamp(x).date()) for x in twd - set(days)),
                   'only_tpex': sorted(str(pd.Timestamp(x).date()) for x in set(days) - twd),
                   'twse_saturdays_in_window': sorted(str(pd.Timestamp(x).date()) for x in twd if pd.Timestamp(x).weekday() == 5)}
# 每日檔數的極端
n = P.groupby('date').size()
res['rows_per_day'] = {'min': [str(n.idxmin().date()), int(n.min())], 'max': [str(n.idxmax().date()), int(n.max())],
                       'big_jumps': {str(d.date()): int(v) for d, v in n.diff().abs().loc[lambda s: s > 15].items()}}

# 口徑
nt = P.volume.eq(0)
res['convention'] = {
    'no_trade_rows': int(nt.sum()),
    'no_trade_with_price': int(P.loc[nt, ['open', 'high', 'low', 'close']].notna().any(axis=1).sum()),
    'no_trade_basis_ok': bool((P.loc[nt, 'price_basis'] == '無成交').all() and (P.loc[~nt, 'price_basis'] == '').all()),
    'traded_but_close_nan': int((~nt & P.close.isna()).sum()),
    'exmark_rows': int(P.change_raw.str.contains('除', na=False).sum()),
    'exmark_change_not_nan': int((P.change_raw.str.contains('除', na=False) & P.change.notna()).sum()),
    'change_raw_values_nonnumeric': P.loc[P.change.isna() & ~nt, 'change_raw'].str.strip().value_counts().head(15).to_dict(),
    'limit_values': P.limit.value_counts().to_dict(),
}
# limit 規則在 tsd_extra 2015 上獨立重驗
T = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/2015/*.parquet')))], ignore_index=True)
T = T[T.market == 'tpex']
one = T.open.eq(T.high) & T.high.eq(T.low) & T.low.eq(T.close) & T.close.notna()
rule = np.where(~one, '', np.where(T.change > 0, 'up', np.where(T.change < 0, 'down', 'flat')))
res['limit_rule_tsd2015'] = {'rows': len(T), 'agree': int((rule == T.limit.fillna('').values).sum()),
                             'tsd_limit_values': T.limit.value_counts().to_dict(),
                             'tsd_exday_change_nan_share': None}
one = P.open.eq(P.high) & P.high.eq(P.low) & P.low.eq(P.close) & P.close.notna()
rule = np.where(~one, '', np.where(P.change > 0, 'up', np.where(P.change < 0, 'down', 'flat')))
res['limit_rule_ours'] = {'agree': int((rule == P.limit.values).sum()), 'rows': len(P),
                          'one_price_change_nan_limit': P.loc[one & P.change.isna(), 'limit'].value_counts().to_dict()}

# 異常值
P = P.sort_values(['code', 'date']).reset_index(drop=True)
P['prev_close'] = P.groupby('code')['close'].transform(lambda s: s.ffill().shift())
P['prev_date_row'] = P.groupby('code')['date'].shift()
P['first_row'] = P.prev_date_row.isna()
A = []


def add(mask, kind):
    for r in P.loc[mask].itertuples():
        A.append({'kind': kind, 'date': r.date.date(), 'code': r.code, 'name': r.name, 'open': r.open, 'high': r.high, 'low': r.low,
                  'close': r.close, 'prev_close': r.prev_close, 'change': r.change, 'change_raw': str(r.change_raw).strip(), 'volume': r.volume})


add(P.close.le(0) | P.open.le(0) | P.high.le(0) | P.low.le(0), 'price<=0')
add(P.high < P.low, 'high<low')
add((P.close > P.high + 1e-9) | (P.close < P.low - 1e-9) | (P.open > P.high + 1e-9) | (P.open < P.low - 1e-9), 'open/close outside high-low')
add(P.volume < 0, 'volume<0'); add(P.amount < 0, 'amount<0')
# 成交均價應落在 高低 之間（量、額一致性）
avg = P.amount / P.volume.where(P.volume > 0)
add((avg > P.high * 1.001 + 0.01) | (avg < P.low * 0.999 - 0.01), 'avg price outside high-low')
# 漲跌幅：用官方 change 推前收（change 有值時）；檢查 |change|/前收 > 7%＋一檔
base = P.close - P.change
pct = P.change / base
tick_tol = 0.0705 + 0.05 / base.where(base > 0)  # 寬一點容許跳動單位進位
add(pct.abs() > tick_tol, 'official change > 7% limit')
# 不靠官方 change：收盤對前一有成交收盤
r = P.close / P.prev_close - 1
ex = P.change_raw.str.contains('除', na=False)
big = (r.abs() > 0.0705 + 0.05 / P.prev_close) & ~ex & ~P.first_row & P.close.notna()
P['gap_days'] = (P.date - P.prev_date_row).dt.days
add(big, 'close/prev_close beyond 7% (not ex-day, not first row)')
AD = pd.DataFrame(A)
AD.to_csv(OUT / 'anomalies_m02.csv', index=False)
res['anomalies'] = AD.kind.value_counts().to_dict() if len(AD) else {}

# 內部一致：收盤−漲跌＝前一有成交收盤（不排除任何事件，看全部不符的分類）
q = P[P.change.notna() & P.prev_close.notna() & P.close.notna()]
okd = np.isclose(q.close - q.change, q.prev_close, atol=0.006)
res['close_minus_change'] = {'rows': int(len(q)), 'ok': int(okd.sum()), 'ok_pct': round(float(okd.mean() * 100), 4), 'bad': int((~okd).sum())}
q[~okd][['date', 'code', 'name', 'prev_close', 'close', 'change', 'change_raw']].to_csv(OUT / 'close_minus_change_bad_m02.csv', index=False)
# next_limit 檢查：次日漲停價應約為 收盤×1.07（無除權息時），用來驗證 7% 制度
nl = P[P.close.notna() & P.next_limit_up.notna() & (P.close > 10)]
ratio = nl.next_limit_up / nl.close
res['next_limit_ratio'] = {'median': float(ratio.median()), 'p01': float(ratio.quantile(0.01)), 'p99': float(ratio.quantile(0.99))}
(OUT / 'out_m02.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
print(json.dumps(res, ensure_ascii=False, default=str)[:6000])

# 追加：照 DATA-03 口徑（前一列須有收盤、不 ffill；排除 otc_exright／otc_reduce 事件）重算 99.983%
ex = pd.concat([pd.read_parquet(f, columns=['code', 'date']) for f in glob.glob(str(RAW / 'tsd_extra/otc_exright/*/*.parquet'))])
rd = pd.concat([pd.read_parquet(f, columns=['code', 'date']) for f in glob.glob(str(RAW / 'tsd_extra/otc_reduce/*/*.parquet'))])
ev = set(zip(ex.code, pd.to_datetime(ex.date))) | set(zip(rd.code, pd.to_datetime(rd.date)))
P['pc_strict'] = P.groupby('code').close.shift()
q = P[P.change.notna() & P.pc_strict.notna() & P.close.notna()]
q = q[[(c, d) not in ev for c, d in zip(q.code, q.date)]]
ok = np.isclose(q.close - q.change, q.pc_strict, atol=0.006)
res['close_minus_change_strict'] = {'rows': int(len(q)), 'ok': int(ok.sum()), 'ok_pct': round(float(ok.mean() * 100), 3), 'bad': int((~ok).sum())}
(OUT / 'out_m02.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
print(res['close_minus_change_strict'])
