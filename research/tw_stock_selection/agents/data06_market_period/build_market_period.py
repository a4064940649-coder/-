#!/usr/bin/env python3
"""DATA-06 提案產物：每檔「市場期間表」（上市 twse／上櫃 tpex），2007-01-02～2015-06-30（含 2015 後轉換用於對照）。只讀，輸出只寫本資料夾。
市場別依據（優先序）：
  1 官方上櫃日 K raw/ext_tpex_hist/tables/daily（2007-07-02～2014-12-31）→ tpex（官方）
  2 raw/tsd_extra/daily 2015 起 market 欄 → twse/tpex（官方）
  3 2007-01～06（上櫃官方缺）：Asoul/tsec 原檔（SRC 環境變數；預設 scratchpad clone，sha256 與 manifest 926/926 相同）
    帶「+」號的列＝上櫃行情（build_twse_panel.py 同一判準）→ 該代號到最後一個 + 號列為止記 tpex（推定）
  4 asoul 長表（去掉 v2 的 44 列）與 data_panel close_raw 有值 → twse 的「有價格」日
段落：同一市場連續觀測成一段；轉上市日＝上櫃段最後一日的下一個上市交易日（start_how=after_tpex_last）。
上市段內「上市交易日、無任何價格」的天數＝n_twse_days_no_price（停牌與資料缺口無法分開，見 REPORT）。
python3 -I -B build_market_period.py → market_period_by_code.csv、market_period_summary.json
"""
import glob, json, os
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
RS = HERE.parents[1]
SRC = Path(os.environ.get('SRC', '/tmp/claude-0/s/948862544759/scratchpad/src_asoul/tsec/data'))
D0, D1 = pd.Timestamp('2007-01-02'), pd.Timestamp('2015-06-30')
is4 = lambda c: isinstance(c, str) and len(c) == 4 and c.isdigit() and c[0] != '0'

a = pd.read_csv(RS / 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, parse_dates=['date'])
# 轉換前上櫃尾段：v2 判準去掉的 50 列（44 列官方上櫃日＋6 列 2007H1 推定）→ 記為上櫃（推定），不算上市
bad = pd.read_csv(HERE / 'removed_rows_v2.csv', dtype={'code': str}, parse_dates=['date'])[['date', 'code']]
CAL = pd.DatetimeIndex(sorted(a['date'].unique()))                       # 上市交易日曆 2007-01-02～2015-06-30
a = a.merge(bad.assign(_b=1), on=['date', 'code'], how='left'); a = a[a['_b'].isna()]
dpc = pd.read_parquet(RS / 'data_panel/panel/close_raw.parquet').loc[D0:D1]
dpc.index = pd.DatetimeIndex(dpc.index).as_unit('ns')
dps = dpc.stack().dropna().reset_index(); dps.columns = ['date', 'code', 'c']   # pandas 3 stack keeps NaN
tw = pd.concat([a[['date', 'code']], dps[['date', 'code']]]).drop_duplicates()
tw['market'] = 'twse'; tw['how'] = 'price_asoul_or_dp'
tw = tw.merge(bad.assign(_b=1), on=['date', 'code'], how='left'); tw = tw[tw['_b'].isna()].drop(columns='_b')

tp = pd.concat([pd.read_parquet(f, columns=['date', 'code']) for f in sorted(glob.glob(str(RS / 'raw/ext_tpex_hist/tables/daily/*/*.parquet')))])
tp['date'] = pd.to_datetime(tp['date']); tp = tp[tp['code'].map(is4)]; tp['market'] = 'tpex'; tp['how'] = 'official_tpex_daily'
ts = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'market']) for f in sorted(glob.glob(str(RS / 'raw/tsd_extra/daily/*/*.parquet')))])
ts['date'] = pd.to_datetime(ts['date']); ts = ts[ts['code'].map(is4) & ts['market'].isin(['twse', 'tpex'])]; ts['how'] = 'official_tsd_extra'
CAL_TW = CAL.union(pd.DatetimeIndex(sorted(ts.loc[ts['market'] == 'twse', 'date'].unique())))

# 2007H1 推定上櫃：Asoul 原檔「+」號
pre = []
codes_all = sorted(set(tw['code']) | set(tp['code']))
for c in codes_all:
    p = SRC / f'{c}.csv'
    if not p.exists(): continue
    d = pd.read_csv(p, header=None, dtype=str, usecols=[0, 7])
    ymd = d[0].str.strip().str.split('/', expand=True)
    if ymd.shape[1] < 3: continue
    dt = pd.to_datetime(dict(year=pd.to_numeric(ymd[0], errors='coerce') + 1911, month=pd.to_numeric(ymd[1], errors='coerce'),
                             day=pd.to_numeric(ymd[2], errors='coerce')), errors='coerce')
    m = (dt >= D0) & (dt < pd.Timestamp('2007-07-02'))
    plus = d[7].astype(str).str.strip().str.startswith('+') & m
    if plus.any():
        last = dt[plus].max()
        pre.append(pd.DataFrame({'date': dt[m & (dt <= last)], 'code': c}))
pre = pd.concat(pre) if pre else pd.DataFrame(columns=['date', 'code'])
pre['market'] = 'tpex'; pre['how'] = 'asoul_plus_sign_2007H1'

orph = bad.assign(market='tpex', how='orphan_tail_presumed_tpex')
obs = pd.concat([tp, ts, pre, orph, tw], ignore_index=True)
# 同日同代號衝突：官方 > 推定 > 價格（上市價格列在官方上櫃日＝已在 v2 去掉；其餘衝突記數）
prio = {'official_tpex_daily': 0, 'official_tsd_extra': 0, 'asoul_plus_sign_2007H1': 1, 'orphan_tail_presumed_tpex': 1, 'price_asoul_or_dp': 2}
obs['p'] = obs['how'].map(prio)
conf = obs.groupby(['date', 'code'])['market'].nunique(); n_conf = int((conf > 1).sum())
obs = obs.sort_values(['code', 'date', 'p']).drop_duplicates(['code', 'date'])
obs = obs[obs['date'] <= pd.Timestamp('2026-12-31')]

rows = []
for c, g in obs.groupby('code', sort=True):
    g = g.reset_index(drop=True)
    seg = (g['market'] != g['market'].shift()).cumsum()
    segs = [(s['market'].iloc[0], s['date'].iloc[0], s['date'].iloc[-1], s) for _, s in g.groupby(seg)]
    for k, (mk, st, en, s) in enumerate(segs):
        start_how = 'first_obs'
        if mk == 'twse' and k > 0 and segs[k - 1][0] == 'tpex':
            i = CAL_TW.searchsorted(segs[k - 1][2], 'right')
            if i < len(CAL_TW): st, start_how = CAL_TW[i], 'after_tpex_last'
        r = dict(code=c, seg=k + 1, market=mk, start=st.date(), end=en.date(), start_how=start_how,
                 sources='|'.join(sorted(s['how'].unique())), n_obs=int(len(s)))
        if mk == 'twse':
            lo, hi = max(st, D0), min(en, D1)
            cal = CAL[(CAL >= lo) & (CAL <= hi)]
            have = set(tw.loc[tw['code'] == c, 'date'])
            r['n_twse_days_in_window'] = int(len(cal))
            r['n_twse_days_no_price'] = int(sum(1 for d in cal if d not in have))
        rows.append(r)
# 人工補列：3080 威力盟上市期（任何本機來源都沒有；DATA-05 gap_list：上櫃最後 2008-05-30，下市日前一日 2013-01-31）
if not ((pd.DataFrame(rows)['code'] == '3080') & (pd.DataFrame(rows)['market'] == 'twse')).any():
    cal = CAL[(CAL >= pd.Timestamp('2008-06-02')) & (CAL <= pd.Timestamp('2013-01-31'))]
    rows.append(dict(code='3080', seg=2, market='twse', start=pd.Timestamp('2008-06-02').date(), end=pd.Timestamp('2013-01-31').date(),
                     start_how='after_tpex_last', sources='manual_DATA05_delist_date', n_obs=0,
                     n_twse_days_in_window=int(len(cal)), n_twse_days_no_price=int(len(cal))))
mp = pd.DataFrame(rows).sort_values(['code', 'seg']).reset_index(drop=True)
mp['confidence'] = np.where(mp['sources'].str.contains('manual|orphan|asoul_plus'), 'presumed', 'official_or_price')
mp.to_csv(HERE / 'market_period_by_code.csv', index=False)
tr = mp[(mp['market'] == 'twse') & (mp['start_how'] == 'after_tpex_last')]
trw = tr[(pd.to_datetime(tr['start']) >= D0) & (pd.to_datetime(tr['start']) <= D1)]
summ = dict(n_codes=int(mp['code'].nunique()), n_segments=int(len(mp)), n_same_day_market_conflicts=n_conf,
            transfers_tpex_to_twse_2007_2015H1=int(len(trw)),
            transfers_by_year={int(y): int(n) for y, n in pd.to_datetime(trw['start']).dt.year.value_counts().sort_index().items()},
            twse_to_tpex_segments=int(((mp['market'] == 'tpex') & (mp['seg'] > 1)).sum()),
            twse_days_no_price_in_transfer_segments=int(trw['n_twse_days_no_price'].sum()),
            twse_days_no_price_by_year_of_transfer={int(y): int(v) for y, v in trw.groupby(pd.to_datetime(trw['start']).dt.year)['n_twse_days_no_price'].sum().items()},
            transfer_codes_with_gt20_missing=trw.loc[trw['n_twse_days_no_price'] > 20, 'code'].tolist())
(HERE / 'market_period_summary.json').write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(summ, ensure_ascii=False, indent=1))
