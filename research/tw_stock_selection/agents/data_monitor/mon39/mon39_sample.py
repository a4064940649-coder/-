#!/usr/bin/env python3
"""MON-39 任務一：事件抽查（≥15 筆 FIRST_H20 交易）與 2015-08 前重建參考價抽查（≥5 件，另 5 件 2015-08 後對官方值驗證公式）。
價格第二來源：raw/pre2015/asoul_twse_2007_2015H1.csv.gz（2015-06 前）、raw/tsd_extra/daily（2015 起官方日 K）。python3 -I -B mon39_sample.py → event_sample.csv、ref_sample.csv"""
import glob
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection'); RAW = RS / 'raw'; AG = RS / 'agents'
OUT = Path(__file__).resolve().parent
tr = pd.read_csv(AG / 'new04/trades_main.csv.gz', dtype={'code': str}, parse_dates=['ent_date', 'exit_date', 'sig_date'])
ev = pd.read_csv(OUT / 'event_list_mine.csv', dtype={'code': str}, parse_dates=['date'])
codes = set(tr['code'])
a = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, parse_dates=['date'])
a = a[a['code'].isin(codes | {'1315', '1410', '2412', '2906', '6136', '1451', '2365', '3040'})]
fs = sorted(glob.glob(str(RAW / 'tsd_extra/daily/*/*.parquet')))
b = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'open', 'close', 'market']) for f in fs])
b = b[b['market'].astype(str).str.lower().isin(['twse', 'sii', '上市'])] if b['market'].astype(str).str.lower().isin(['twse', 'sii', '上市']).any() else b
b['date'] = pd.to_datetime(b['date']); b['code'] = b['code'].astype(str)
px = pd.concat([a[a['date'] < '2015-01-05'][['date', 'code', 'open', 'close']], b[b['date'] >= '2015-01-05'][['date', 'code', 'open', 'close']]])
px = px.drop_duplicates(['date', 'code'], keep='last').set_index(['date', 'code']).sort_index()
red = pd.read_csv(RAW / 'twse_reduce/twse_reduce_events.csv', dtype={'code': str}, parse_dates=['date'])
news = []
for f in sorted(glob.glob(str(RAW / 'ext_events/news_subjects/news_*.csv.gz'))):
    d = pd.read_csv(f, dtype=str, usecols=['stock_id', 'date', 'time', 'subject'])
    news.append(d[d['subject'].str.contains('減資', na=False)])
news = pd.concat(news); news['date'] = pd.to_datetime(news['date'])
sel = tr.sort_values('ent_date').iloc[::8].head(17)
rows = []
for _, t in sel.iterrows():
    e = ev[(ev['code'] == t['code']) & (ev['date'] < t['ent_date'])].sort_values('date').iloc[-1]
    def g(d, k):
        try:
            return float(px.loc[(d, t['code']), k])
        except KeyError:
            return np.nan
    o_in = g(t['ent_date'], 'open'); o_out = g(t['exit_date'], 'open')
    sh = t['buyv'] / o_in if o_in > 0 else np.nan
    rr = red[(red['code'] == t['code']) & (red['date'] > e['date']) & (red['date'] < e['date'] + pd.Timedelta(days=500))]
    rows.append(dict(code=t['code'], pub_date=e['date'].date(), pub_time=e['time'], first=e['first'], subject=e['subject'], sig_date=t['sig_date'].date(),
                     ent_date=t['ent_date'].date(), entry_after_pub=t['ent_date'] > e['date'], open_in_src=o_in, implied_shares=sh,
                     shares_integer=bool(abs(sh - round(sh)) < 1e-6), lot_ok=bool(t['ent_date'] >= pd.Timestamp('2020-10-26') or round(sh) % 1000 == 0),
                     exit_date=t['exit_date'].date(), open_out_src=o_out, hold_days=t['hold_days'], why=t['why'], ret=t['ret'],
                     ret_gross_approx=o_out / o_in - 1 if o_in > 0 else np.nan,
                     later_official_reason=';'.join(rr['reason'].astype(str)) if len(rr) else ''))
S = pd.DataFrame(rows); S.to_csv(OUT / 'event_sample.csv', index=False, float_format='%.6f')
pd.set_option('display.width', 250); pd.set_option('display.max_colwidth', 60)
print(S.drop(columns=['subject']).to_string()); print(S[['code', 'pub_date', 'subject']].to_string())
# ---- 參考價抽查
fh = pd.concat([pd.read_csv(f, dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id', 'issued_shares'])
                for f in sorted(glob.glob(str(RAW / 'ext_ownership/upstream_tsd/data/meta/foreign_holding/foreign_holding_*.csv.gz')))])
fh = fh[fh['market'] == 'twse']; fh['date'] = pd.to_datetime(fh['date'])
cases = [('1315', '2014-10-31'), ('1410', '2014-10-20'), ('2412', '2011-01-25'), ('2906', '2008-11-27'), ('6136', '2008-10-29'), ('1451', '2010-09-10'), ('2365', '2008-12-05')]
out = []
for c, d in cases:
    d = pd.Timestamp(d)
    p = px.xs(c, level='code')
    pre = p[p.index < d]; gs = pre.index[-1]
    # 停止前最後成交日：往回找到有收盤的日子（停止期間無資料列）
    prevc = float(pre['close'].dropna().iloc[-1])
    s = fh[fh['stock_id'] == c].sort_values('date')
    s_b = s[s['date'] < d - pd.Timedelta(days=5)]; s_a = s[s['date'] >= d]
    # 停止期間第一日在 gs 之後；用 NEW-04 定義：停止前最後一份＝停止首日之前，恢復日（含）後第一份
    sb = float(s_b['issued_shares'].iloc[-1]); sa = float(s_a['issued_shares'].iloc[0])
    r = 1 - sa / sb; ref = (prevc - 10 * r) / (1 - r)
    cl = float(p.loc[d, 'close'])
    out.append(dict(code=c, resume=d.date(), last_trade_before=gs.date(), prev_close=prevc, shares_before=sb, shares_before_date=s_b['date'].iloc[-1].date(),
                    shares_after=sa, shares_after_date=s_a['date'].iloc[0].date(), r=r, ref=ref, close=cl, ret_correct=cl / ref - 1, ret_ruleb=cl / prevc - 1))
# 2015-08 後：同公式對官方參考價
for _, x in red[(red['reason'].astype(str).str.contains('退還')) & (red['date'] >= '2016-01-01')].head(40).iterrows():
    s = fh[fh['stock_id'] == x['code']].sort_values('date')
    s_b = s[s['date'] < x['date'] - pd.Timedelta(days=20)]; s_a = s[s['date'] >= x['date']]
    if not len(s_b) or not len(s_a):
        continue
    r = 1 - float(s_a['issued_shares'].iloc[0]) / float(s_b['issued_shares'].iloc[-1])
    if r < 0.01:
        continue
    ref = (x['prev_close'] - 10 * r) / (1 - r)
    out.append(dict(code=x['code'], resume=x['date'].date(), prev_close=x['prev_close'], r=r, ref=ref, official_ref=x['ref_price'], diff=ref / x['ref_price'] - 1))
    if sum(1 for o in out if 'official_ref' in o) >= 6:
        break
R = pd.DataFrame(out); R.to_csv(OUT / 'ref_sample.csv', index=False, float_format='%.6f'); print(R.to_string())
