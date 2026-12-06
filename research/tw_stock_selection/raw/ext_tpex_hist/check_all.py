#!/usr/bin/env python3
"""DATA-03 核對。python3 -I -B check_all.py  → 印出結果並寫 tables/check_result.json
(a) 2015 接縫：官網 2015 抽樣日原檔 vs raw/tsd_extra/daily 上櫃列，逐筆比對全部欄位；2014-12-31→2015-01-05 前收接續
(b) 交易日曆：本資料交易日 vs 上市日 K（raw/pre2015）交易日，2007-07-02～2014-12-31
(c) 除權息：5 檔知名上櫃股，除權息日 收盤−漲跌＝官方參考價、前一交易日收盤＝官方前收
(d) 內部一致：收盤−漲跌＝前一交易日收盤 的比例（排除除權息／減資日）"""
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
(HERE / 'tables/check_result.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
for k, v in res.items():
    s = json.dumps(v, ensure_ascii=False, default=str)
    print(k, s[:3000])
