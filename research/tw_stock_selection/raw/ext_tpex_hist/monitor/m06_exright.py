#!/usr/bin/env python3
"""MON-D03 檢查 6：除權息處理。
 (a) 日 K 除權息字樣 vs tsd_extra/otc_exright（2008～2014）重算 165／42
 (b) 颱風日：42 筆的日期是否為上市＋上櫃都休市的平日；下一交易日 官方 收盤−漲跌 是否＝otc_exright 參考價（＝除權息實際在下一交易日）
 (c) 全部 otc_exright 事件：用 參考價/前收 還原，除權息日（颱風者順延到下一交易日）還原報酬是否在 ±7%（＋1 檔）內；不順延的話有幾筆假跳動
 (d) 抽 ≥10 事件列出明細（含 2008、2011、2014 與颱風順延者）
 (e) 2007 下半年：沒有 otc_exright；找「前一日有成交、收盤−漲跌≠前收」且沒有除權息字樣的列（＝日 K 沒標的除權息／減資候選）
 (f) 現行 tables/exmark_from_daily.parquet、otc_exright_official_2007_2014.parquet 的基本核對（這兩檔在稽核期間仍被改寫，只做快照核對）
python3 -I -B monitor/m06_exright.py → monitor/out_m06.json、monitor/exright_sample_m06.csv"""
import glob, hashlib, json
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent.parent
RAW = H.parent
OUT = Path(__file__).resolve().parent
res = {}
P = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(H / 'tables/daily/*/*.parquet')))], ignore_index=True)
E = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'change_raw']) for f in sorted(glob.glob(str(H / 'tables/daily_extra/*.parquet')))], ignore_index=True)
P = P.merge(E, on=['date', 'code'], how='left'); P['date'] = pd.to_datetime(P.date)
P = P.sort_values(['code', 'date']).reset_index(drop=True)
P['prev_close'] = P.groupby('code').close.transform(lambda s: s.ffill().shift())
P['prev_vol'] = P.groupby('code').volume.shift()
P['mark'] = P.change_raw.str.contains('除', na=False)
days = pd.DatetimeIndex(sorted(P.date.unique()))
nextday = lambda d: days[days.searchsorted(d, side='left')] if days.searchsorted(d) < len(days) else pd.NaT

ex = pd.concat([pd.read_parquet(f) for f in glob.glob(str(RAW / 'tsd_extra/otc_exright/*/*.parquet'))], ignore_index=True)
ex['date'] = pd.to_datetime(ex.date); ex = ex[ex.date <= '2014-12-31'].copy()
mk = P[P.mark & (P.date >= '2008-01-01')]
A = set(zip(mk.date, mk.code)); B = set(zip(ex.date, ex.code))
ex['marked_same_day'] = [(d, c) in A for d, c in zip(ex.date, ex.code)]
res['a_counts'] = {'marks_2008_2014': len(A), 'otc_exright': len(B), 'both': len(A & B), 'marks_not_in_exright': len(A - B),
                   'marks_not_in_exright_by_year': pd.Series([d.year for d, c in A - B]).value_counts().sort_index().to_dict(),
                   'exright_not_marked': len(B - A),
                   'exright_not_marked_by_date': pd.Series([str(d.date()) for d, c in B - A]).value_counts().sort_index().to_dict()}

# (b)
tw = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date'])
twd = set(pd.to_datetime(tw.date.unique()))
empty = set((H / 'raw_dl/daily/_empty.txt').read_text().split())
nm = ex[~ex.marked_same_day].copy()
nm['weekday'] = nm.date.dt.weekday
nm['closed_both'] = [(d not in twd) and (d not in set(days)) and d.strftime('%Y%m%d') in empty for d in nm.date]
nm['real_day'] = nm.date.map(nextday)
X = P.set_index(['date', 'code'])
chk = []
for r in nm.itertuples():
    try:
        x = X.loc[(r.real_day, r.code)]
    except KeyError:
        chk.append(dict(code=r.code, sched=r.date.date(), real=None, status='no row next day')); continue
    off_ref = x.close - x.change if pd.notna(x.change) else np.nan
    chk.append(dict(code=r.code, sched=r.date.date(), real=r.real_day.date(), change_raw=str(x.change_raw).strip(), mark_next=bool(x.mark),
                    prev_close_ours=x.prev_close, prev_close_off=r.prev_close, ref_off=r.ref_price, close_minus_change=off_ref,
                    ref_match=bool(np.isclose(off_ref, r.ref_price, atol=0.006)) if pd.notna(off_ref) else None))
C = pd.DataFrame(chk)
res['b_typhoon'] = {'events': len(nm), 'dates': sorted({str(d.date()) for d in nm.date}), 'all_weekdays': bool((nm.weekday < 5).all()),
                    'closed_both_markets': int(nm.closed_both.sum()),
                    'next_day_marked': int(C.mark_next.sum()) if 'mark_next' in C else None,
                    'next_day_close_minus_change_eq_ref': int(C.ref_match.fillna(False).sum()) if 'ref_match' in C else None,
                    'next_day_change_nan': int(C.close_minus_change.isna().sum()) if 'close_minus_change' in C else None,
                    'detail': C.astype(str).values.tolist()}

# (c) 還原報酬
ev = ex[['date', 'code', 'prev_close', 'ref_price', 'type']].copy()
ev['fac'] = ev.ref_price / ev.prev_close
ev['real'] = [d if (d, c) in A else nextday(d) for d, c in zip(ev.date, ev.code)]
Q = P[['date', 'code', 'close', 'prev_close', 'open']].copy()


def adj_check(evdate_col):
    f = ev[[evdate_col, 'code', 'fac']].rename(columns={evdate_col: 'date'})
    f = f.groupby(['date', 'code']).fac.prod().reset_index()
    z = Q.merge(f, on=['date', 'code'], how='left')
    z['fac'] = z.fac.fillna(1.0)
    z['ar'] = z.close / (z.prev_close * z.fac) - 1
    z['lim'] = 0.0705 + 0.05 / (z.prev_close * z.fac)
    evrows = z[z.fac != 1.0]
    bad = evrows[evrows.ar.abs() > evrows.lim]
    return z, evrows, bad


z0, er0, bad0 = adj_check('date')
z1, er1, bad1 = adj_check('real')
# 不順延：事件落在休市日、沒有列 → 下一交易日的原始報酬沒還原
miss0 = ev[~ev.date.isin(days)]
nd = Q.merge(miss0.assign(date=miss0.real)[['date', 'code']], on=['date', 'code'])
nd['r'] = nd.close / nd.prev_close - 1
res['c_adjusted'] = {'events': len(ev), 'event_rows_found_shifted': len(er1), 'adj_ret_beyond_limit_shifted': len(bad1),
                     'beyond_limit_rows': bad1[['date', 'code', 'prev_close', 'fac', 'close', 'ar']].round(4).astype(str).values.tolist()[:30],
                     'unshifted_events_on_closed_days': len(miss0),
                     'unshifted_next_day_raw_ret_beyond_7pct': int((nd.r.abs() > 0.0705 + 0.05 / nd.prev_close).sum()),
                     'unshifted_next_day_raw_ret_min': float(nd.r.min()) if len(nd) else None}

# (d) 抽樣
rng = np.random.default_rng(11)
smp = []
for y in (2008, 2009, 2010, 2011, 2012, 2013, 2014):
    c = ev[(ev.date.dt.year == y) & ev.date.isin(days)]
    smp.append(c.iloc[rng.choice(len(c), 2, replace=False)])
smp.append(ev[~ev.date.isin(days)].iloc[rng.choice(len(miss0), 4, replace=False)])
S = pd.concat(smp)
rows = []
for r in S.itertuples():
    g = Q[(Q.code == r.code) & (Q.date >= r.date - pd.Timedelta(days=8)) & (Q.date <= r.real + pd.Timedelta(days=6))].copy()
    x = g[g.date == r.real]
    if x.empty:
        continue
    x = x.iloc[0]
    raw = x.close / x.prev_close - 1
    adj = x.close / (x.prev_close * r.fac) - 1
    rows.append(dict(sched=r.date.date(), real=r.real.date(), code=r.code, type=r.type, prev_close_off=r.prev_close, prev_close_ours=x.prev_close,
                     ref=r.ref_price, close=x.close, raw_ret=round(raw, 4), adj_ret=round(adj, 4),
                     adj_within_limit=bool(abs(adj) <= 0.0705 + 0.05 / r.ref_price),
                     max_abs_adj_ret_window=round(float(np.nanmax(np.abs((g.close / g.prev_close - 1).where(g.date != r.real, adj)))), 4)))
S2 = pd.DataFrame(rows); S2.to_csv(OUT / 'exright_sample_m06.csv', index=False)
res['d_sample'] = {'n': len(S2), 'adj_within_limit': int(S2.adj_within_limit.sum()), 'prev_close_eq': int(np.isclose(S2.prev_close_off, S2.prev_close_ours, atol=0.006).sum()),
                   'rows': S2.astype(str).values.tolist()}

# (e) 2007H2：沒有字樣、前日有成交、收盤−漲跌 ≠ 前收
q = P[(P.date < '2008-01-01') & P.change.notna() & P.prev_close.notna() & (P.prev_vol > 0) & ~P.mark]
bad = q[~np.isclose(q.close - q.change, q.prev_close, atol=0.006)].copy()
bad['ref'] = bad.close - bad.change
bad['ref_over_prev'] = (bad.ref / bad.prev_close).round(4)
res['e_2007_unmarked_ref_breaks'] = {'rows': len(bad), 'list': bad[['date', 'code', 'name', 'prev_close', 'ref', 'ref_over_prev', 'close', 'change_raw']].astype(str).values.tolist()}
# 同口徑看 2008～2014：沒有字樣、前日有成交、ref≠前收 → 有多少不在 otc_exright／otc_reduce
q = P[(P.date >= '2008-01-01') & P.change.notna() & P.prev_close.notna() & (P.prev_vol > 0) & ~P.mark]
bad2 = q[~np.isclose(q.close - q.change, q.prev_close, atol=0.006)].copy()
red = pd.concat([pd.read_parquet(f) for f in glob.glob(str(RAW / 'tsd_extra/otc_reduce/*/*.parquet'))]); red['date'] = pd.to_datetime(red.date)
RS = set(zip(red.date, red.code))
RE = set(zip(ev.real, ev.code))
bad2['in_exright_shifted'] = [(d, c) in RE for d, c in zip(bad2.date, bad2.code)]
bad2['in_reduce'] = [(d, c) in RS for d, c in zip(bad2.date, bad2.code)]
bad2['ref_over_prev'] = ((bad2.close - bad2.change) / bad2.prev_close).round(4)
o = bad2[~bad2.in_exright_shifted & ~bad2.in_reduce]
res['e_2008_2014_unmarked_ref_breaks'] = {'rows': len(bad2), 'explained_by_typhoon_shift': int(bad2.in_exright_shifted.sum()), 'in_otc_reduce': int(bad2.in_reduce.sum()),
                                          'other': len(o), 'other_ref_over_prev_lt_0.9_or_gt_1.1': int(((o.ref_over_prev < 0.9) | (o.ref_over_prev > 1.1)).sum()),
                                          'other_sample': o[['date', 'code', 'name', 'prev_close', 'close', 'change', 'ref_over_prev']].astype(str).values.tolist()[:40]}

# (f)
cur = {}
for n in ('exmark_from_daily.parquet', 'otc_exright_official_2007_2014.parquet'):
    p = H / 'tables' / n
    cur[n] = {'sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'mtime': pd.Timestamp(p.stat().st_mtime, unit='s').isoformat()}
xm = pd.read_parquet(H / 'tables/exmark_from_daily.parquet'); xm['date'] = pd.to_datetime(xm.date)
cur['exmark'] = {'rows': len(xm), 'by_year': xm.date.dt.year.value_counts().sort_index().to_dict(), 'not_in_otc_exright': int((~xm.in_otc_exright).sum()),
                 'equals_daily_marks': len(xm) == int(P.mark.sum()), 'columns': list(xm.columns)}
oo = pd.read_parquet(H / 'tables/otc_exright_official_2007_2014.parquet'); oo['date'] = pd.to_datetime(oo.date)
oo = oo.merge(ev[['date', 'code', 'prev_close', 'ref_price']].rename(columns={'prev_close': 'pc_tsd', 'ref_price': 'ref_tsd'}), on=['date', 'code'], how='left')
mo = pd.merge_asof(oo.sort_values('date'), P[P.close.notna()][['date', 'code', 'close']].rename(columns={'date': 'pd'}).sort_values('pd'),
                   left_on='date', right_on='pd', by='code', allow_exact_matches=False)
cur['official'] = {'rows': len(oo), 'by_year': oo.date.dt.year.value_counts().sort_index().to_dict(), 'columns': list(oo.columns),
                   'in_tsd': int(oo.pc_tsd.notna().sum()),
                   'prev_close_eq_tsd': int(np.isclose(oo.prev_close, oo.pc_tsd, atol=0.006).sum()),
                   'ref_eq_tsd': int(np.isclose(oo.ref_price, oo.ref_tsd, atol=0.006).sum()),
                   'prev_close_eq_our_last_close': int(np.isclose(mo.prev_close, mo.close, atol=0.006).sum()),
                   'prev_close_ne_our_last_close': mo[~np.isclose(mo.prev_close, mo.close, atol=0.006)][['date', 'code', 'prev_close', 'pd', 'close']].astype(str).values.tolist()[:20],
                   'dup_date_code': int(oo.duplicated(['date', 'code']).sum())}
res['f_current_ex_tables'] = cur
(OUT / 'out_m06.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
for k, v in res.items():
    s = json.dumps(v, ensure_ascii=False, default=str)
    print(k, s[:2500])
