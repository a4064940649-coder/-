#!/usr/bin/env python3
"""DATA-03 核對。python3 -I -B check_all.py  → 印出結果並寫 tables/check_result.json
(a) 2015 接縫：官網 2015 抽樣日原檔 vs raw/tsd_extra/daily 上櫃列，逐筆比對全部欄位；2014-12-31→2015-01-05 前收接續
(b) 交易日曆：本資料交易日 vs 上市日 K（raw/pre2015）交易日，2007-07-02～2014-12-31
(c) 除權息：5 檔知名上櫃股，除權息日 收盤−漲跌＝官方參考價、前一交易日收盤＝官方前收
(d) 內部一致：收盤−漲跌＝前一交易日收盤 的比例（排除除權息／減資日）
(e) DATA-04 除權息計算結果表 2008～2014 vs otc_exright；補回 otc_exright 漏的事件
(f) DATA-04 三大法人逐股 tables/inst_tpex：與 tsd_extra 同口徑（2015-01-05 原檔逐筆）、內部加總、交易日與代號 vs 日 K
(g) DATA-04 外資持股早年段 tables/tpex_qfii_daily_early：交易日 vs 日 K、代號 vs 日 K"""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
RAW = HERE.parent
sys.path.insert(0, str(HERE))
import parse_lib as L
res = {}

P = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(HERE / 'tables/daily/*/*.parquet')))], ignore_index=True)
P['date'] = pd.to_datetime(P['date'])
days = sorted(P.date.unique())
empty = sorted((HERE / 'raw_dl/daily/_empty.txt').read_text().split())

# (a)
T = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/2015/*.parquet')))], ignore_index=True)
T = T[T.market == 'tpex'].copy(); T['date'] = pd.to_datetime(T['date'])
cols = ['name', 'open', 'high', 'low', 'close', 'volume', 'amount', 'change', 'limit', 'shares', 'transactions', 'price_basis']
seam = []
for f in sorted(glob.glob(str(HERE / 'raw_dl/daily/2015/*.json.gz'))):
    d, j, _ = L.read_raw(f); o, _ = L.to_panel(d); o['date'] = pd.to_datetime(o['date'])
    t = T[T.date == o.date.iloc[0]]
    m = t.merge(o, on='code', how='outer', suffixes=('_t', '_o'), indicator=True)
    both = m[m._merge == 'both']
    bad = {}
    for c in cols:
        a, b = both[c + '_t'], both[c + '_o']
        n = int((~((a == b) | (a.isna() & b.isna()))).sum())
        if n:
            bad[c] = n
    seam.append({'date': str(o.date.iloc[0].date()), 'official_rows': len(o), 'tsd_rows': len(t), 'matched': len(both),
                 'only_official': int((m._merge == 'right_only').sum()), 'only_tsd': int((m._merge == 'left_only').sum()), 'field_mismatch': bad})
res['a_seam_days'] = seam
last = P[P.date == P.date.max()][['code', 'close']]
first = T[T.date == T.date.min()][['code', 'close', 'change']]
mm = first.merge(last, on='code', suffixes=('', '_prev')).dropna()
ok = np.isclose(mm.close - mm.change, mm.close_prev, atol=1e-6)
res['a_continuity'] = {'prev_day': str(P.date.max().date()), 'next_day': str(T.date.min().date()), 'codes_both_traded': int(len(mm)),
                       'close_minus_change_eq_prev_close': int(ok.sum()), 'not_equal': mm[~ok].code.tolist()}
c14, c15 = set(P[P.date == P.date.max()].code), set(T[T.date == T.date.min()].code)
res['a_universe'] = {'codes_2014_12_31': len(c14), 'codes_2015_01_05': len(c15), 'only_2014': sorted(c14 - c15), 'only_2015': sorted(c15 - c14)}

# (b)
tw = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date'])['date'].unique()
tw = pd.to_datetime(pd.Series(tw)); tw = set(tw[(tw >= '2007-07-02') & (tw <= '2014-12-31')])
ours = set(days)
res['b_calendar'] = {'tpex_days': len(ours), 'twse_days': len(tw),
                     'in_twse_not_tpex': sorted(str(x.date()) for x in tw - ours),
                     'in_tpex_not_twse': sorted(str(pd.Timestamp(x).date()) for x in ours - tw),
                     'twse_days_marked_empty_by_tpex': sorted(str(x.date()) for x in tw if x.strftime('%Y%m%d') in empty)}

# (c) 除權息日：官方日 K 的漲跌欄在除權息日寫「除權／除息／除權息」字樣（數值欄因此是空值，與 tsd_extra 相同）
E = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(HERE / 'tables/daily_extra/*.parquet')))], ignore_index=True)
E['date'] = pd.to_datetime(E['date'])
ex = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(RAW / 'tsd_extra/otc_exright/*/*.parquet')))], ignore_index=True)
ex['date'] = pd.to_datetime(ex['date'])
ex = ex[ex.date <= '2014-12-31']
P = P.sort_values(['code', 'date']); P['prev_close'] = P.groupby('code')['close'].shift(); P['prev_date'] = P.groupby('code')['date'].shift()
PE = P.merge(E[['date', 'code', 'change_raw']], on=['date', 'code'], how='left')
chk = []
for code in ['8299', '5483', '5347', '3293', '4105']:
    for _, r in ex[ex.code == code].iterrows():
        x = PE[(PE.code == code) & (PE.date == r.date)]
        if x.empty:
            chk.append({'code': code, 'date': str(r.date.date()), 'status': 'no_row'}); continue
        x = x.iloc[0]
        chk.append({'code': code, 'date': str(r.date.date()), 'type': r['type'], 'mark': x.change_raw.strip(),
                    'mark_type_ok': x.change_raw.strip() == '除' + r['type'],
                    'off_prev_close': r.prev_close, 'our_prev_close': x.prev_close, 'prev_close_eq': bool(np.isclose(x.prev_close, r.prev_close, atol=0.006)),
                    'off_drop_pct': round((r.ref_price / r.prev_close - 1) * 100, 2),
                    'our_open_jump_pct': round((x.open / x.prev_close - 1) * 100, 2) if pd.notna(x.open) else None,
                    'our_close_vs_ref_pct': round((x.close / r.ref_price - 1) * 100, 2) if pd.notna(x.close) else None})
res['c_exright'] = chk
c = pd.DataFrame([z for z in chk if 'mark' in z])
res['c_summary'] = {'events': len(chk), 'no_row': sum('status' in z for z in chk), 'mark_type_ok': int(c.mark_type_ok.sum()), 'prev_close_eq': int(c.prev_close_eq.sum()),
                    'open_jump_within_7pt_of_official_drop': int(((c.our_open_jump_pct - c.off_drop_pct).abs() <= 7).sum()),
                    'open_jump_same_sign_as_drop': int((np.sign(c.our_open_jump_pct) == np.sign(c.off_drop_pct)).sum())}
# 全面：日 K 除權息字樣 vs otc_exright（2008～2014）
mk = E[E.change_raw.str.contains('除', na=False)]
mk = mk[mk.date >= '2008-01-01']
A = set(zip(mk.date, mk.code)); B = set(zip(ex.date, ex.code))
eo = ex[[(d, c) not in A for d, c in zip(ex.date, ex.code)]]
mo = mk[[(d, c) not in B for d, c in zip(mk.date, mk.code)]]
res['c_all_2008_2014'] = {'daily_marks': len(A), 'otc_exright_events': len(B), 'both': len(A & B),
                          'mark_not_in_otc_exright': len(mo), 'mark_not_in_otc_exright_by_year': mo.date.dt.year.value_counts().sort_index().to_dict(),
                          'otc_exright_not_marked': len(eo), 'otc_exright_not_marked_by_date': eo.date.dt.strftime('%Y-%m-%d').value_counts().sort_index().to_dict()}

# (d)
q = P.dropna(subset=['close', 'change', 'prev_close']).copy()
evd = set(zip(ex.code, ex.date))
red = []
for f in glob.glob(str(RAW / 'tsd_extra/otc_reduce/*/*.parquet')):
    red.append(pd.read_parquet(f, columns=['code', 'date']))
red = pd.concat(red); red['date'] = pd.to_datetime(red['date']); evd |= set(zip(red.code, red.date))
q = q[[(c, d) not in evd for c, d in zip(q.code, q.date)]]
okd = np.isclose(q.close - q.change, q.prev_close, atol=0.006)
res['d_internal'] = {'rows_checked': int(len(q)), 'ok': int(okd.sum()), 'ok_pct': round(float(okd.mean()) * 100, 3),
                     'bad_by_year': q[~okd].date.dt.year.value_counts().sort_index().to_dict(),
                     'bad_sample': q[~okd][['date', 'code', 'prev_close', 'close', 'change']].head(15).astype(str).values.tolist()}

# (e)
o = pd.read_parquet(HERE / 'tables/otc_exright_official_2007_2014.parquet'); o['date'] = pd.to_datetime(o['date'])
o8 = o[o.date >= '2008-01-01']
mo_ = o8.merge(ex, on=['date', 'code'], suffixes=('_o', '_x'))
em = pd.read_parquet(HERE / 'tables/exmark_from_daily.parquet'); em['date'] = pd.to_datetime(em['date'])
g = em[(em.date >= '2008-01-01') & ~em.in_otc_exright]
res['e_official_exright'] = {
    'official_rows_by_year': o.date.dt.year.value_counts().sort_index().to_dict(), 'official_2008_2014': len(o8),
    'otc_exright_2008_2014': len(ex), 'matched_same_date_code': len(mo_),
    'otc_exright_not_in_official': int(len(ex) - len(mo_)),
    'field_diff': {c: int((~np.isclose(mo_[c + '_o'], mo_[c + '_x'], atol=0.006)).sum()) for c in ['prev_close', 'ref_price', 'value', 'open_base']},
    'type_diff': int((mo_.type_o != mo_.type_x).sum()),
    'right_plus_div_eq_value_pct': round(float(np.isclose(o.right_value + o.div_value, o.value, atol=0.006).mean()) * 100, 3),
    'gap_marks_not_in_otc_exright': len(g), 'gap_filled_from_official': int(g.in_official.sum()),
    'gap_type_same': int((g.type == g.off_type).sum()),
    'gap_prev_close_eq_official': int(np.isclose(g.prev_close, g.off_prev_close, atol=0.006).sum()),
    'gap_unfilled': g[~g.in_official][['date', 'code', 'name', 'mark']].astype(str).values.tolist(),
    'official_invalid_rows': o[~o.valid][['date', 'code', 'name']].astype(str).values.tolist(),
    'unmarked_2007': (lambda u: {'rows': len(u), 'by_cls': u.cls.value_counts().to_dict(), 'in_official': int(u.in_official.sum())})(
        pd.read_parquet(HERE / 'tables/exmark_2007_unmarked.parquet')),
    'official_not_marked_in_daily': o8[[(d, c) not in A for d, c in zip(o8.date, o8.code)]][['date', 'code']].astype(str).values.tolist()}

# (f)
NUMI = ['foreign', 'trust', 'dealer', 'total', 'dealer_self', 'dealer_hedge']
I = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(HERE / 'tables/inst_tpex/*/*.parquet')))], ignore_index=True)
I['date'] = pd.to_datetime(I['date'])
TI = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(RAW / 'tsd_extra/inst_tpex/2015/2015-01.parquet')))], ignore_index=True)
TI['date'] = pd.to_datetime(TI['date'])
sys.path.insert(0, str(HERE)); import build_inst as BI
seam_i = []
for f in sorted(glob.glob(str(HERE / 'raw_dl/inst_probe/2015*.json.gz'))):
    oi = BI.read_one(f); oi['date'] = pd.to_datetime(oi['date'])
    t = TI[TI.date == oi.date.iloc[0]]
    mi = t.merge(oi, on='code', how='outer', suffixes=('_t', '_o'), indicator=True); bi = mi[mi._merge == 'both']
    seam_i.append({'date': str(oi.date.iloc[0].date()), 'official': len(oi), 'tsd': len(t), 'matched': len(bi),
                   'diff': {c: int((bi[c + '_t'] != bi[c + '_o']).sum()) for c in NUMI}})
Pd = P[P.date >= I.date.min()]
mI = I.merge(Pd[['date', 'code', 'volume']], on=['date', 'code'], how='left')
res['f_inst'] = {'rows': len(I), 'days': int(I.date.nunique()), 'first': str(I.date.min().date()), 'last': str(I.date.max().date()),
                 'seam_vs_tsd_extra': seam_i,
                 'sum_total_ok_pct': round(float((I.foreign + I.trust + I.dealer == I.total).mean()) * 100, 3),
                 'sum_dealer_ok_pct': round(float((I.dealer_self + I.dealer_hedge == I.dealer).mean()) * 100, 3),
                 'daily_days_same_period': int(Pd.date.nunique()),
                 'days_in_daily_not_inst': sorted(str(x.date()) for x in set(Pd.date) - set(I.date)),
                 'days_in_inst_not_daily': sorted(str(x.date()) for x in set(I.date) - set(Pd.date)),
                 'codes_not_in_daily': int(mI.volume.isna().sum()),
                 'dup_date_code': int(I.duplicated(['date', 'code']).sum())}

# (g)
qf = HERE / 'tables/tpex_qfii_daily_early.parquet'
if qf.exists():
    Q = pd.read_parquet(qf, columns=['date', 'code']); Q['date'] = pd.to_datetime(Q['date'])
    q14 = Q[Q.date <= '2014-12-31']
    qd, pdays = set(q14.date), set(P.date)
    mq = q14.merge(P[['date', 'code']].assign(x=1), on=['date', 'code'], how='left')
    res['g_qfii_early'] = {'rows': len(Q), 'days': int(Q.date.nunique()), 'first': str(Q.date.min().date()), 'last': str(Q.date.max().date()),
                           'rows_by_year': Q.date.dt.year.value_counts().sort_index().to_dict(),
                           'dup_date_code': int(Q.duplicated(['date', 'code']).sum()),
                           'days_2007_07_2014_in_daily_not_qfii': sorted(str(x.date()) for x in pdays - qd if x >= Q.date.min()),
                           'days_in_qfii_not_daily_2007_07_2014': sorted(str(x.date()) for x in qd - pdays if x >= pd.Timestamp('2007-07-02')),
                           'days_2015_2017_10_05_in_tsd_daily_not_qfii': (lambda td: sorted(str(x.date()) for x in td - set(Q.date)))(
                               set(pd.to_datetime(pd.concat([pd.read_parquet(f, columns=['date']) for y in (2015, 2016, 2017)
                                                             for f in glob.glob(str(RAW / f'tsd_extra/daily/{y}/*.parquet'))]).date.unique()))
                               .intersection(set(pd.date_range(max(Q.date.min(), pd.Timestamp('2015-01-01')), '2017-10-05')))),
                           'dtypes_same_as_derived': bool((lambda dv: list(dv.columns) == list(pd.read_parquet(qf).columns) and
                                                          dv.dtypes.astype(str).tolist() == pd.read_parquet(qf).iloc[:0].dtypes.astype(str).tolist())(
                               pd.read_parquet(RAW / 'ext_ownership/derived/tpex_qfii_daily.parquet').iloc[:0])),
                           'qfii_codes_not_in_daily_pct_2007_07_2014': round(float(mq[mq.date >= '2007-07-02'].x.isna().mean()) * 100, 3)}

(HERE / 'tables/check_result.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
for k, v in res.items():
    s = json.dumps(v, ensure_ascii=False, default=str)
    print(k, s[:3000])
