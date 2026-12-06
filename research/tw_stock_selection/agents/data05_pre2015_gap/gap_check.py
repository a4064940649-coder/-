#!/usr/bin/env python3
"""DATA-05 part A：raw/pre2015/asoul_twse_2007_2015H1.csv.gz 缺口查證（只讀，不改任何既有檔）。
1. 找出 2007-01～2015-06 新進上市的股票（轉上市＝之前在上櫃；或其他新上市），推估上市期間，
   比對 asoul 列數、data_panel 列數、s75 連續面板（long_base_v3／longtool 用的 scratchpad/s75/cache_cont）MK=1 格數。
2. 全體股票：asoul 與 data_panel 逐格差異、每日檔數對照、外資持股月表（上市家數）對照、下市股尾段。
獨立的「上市身分」來源：外資及陸資持股月表 foreign_holding（market 欄；上市 2004 起、上櫃 2007-05 起）、
DATA-03 上櫃日 K（raw/ext_tpex_hist/tables/daily，2007-07～2014-12）、tsd_extra daily（2015 起，market 欄）、delisted.csv。
python3 -I -B gap_check.py → gap_list.csv、newlist_all.csv、daily_counts.csv、gap_check.json"""
import json, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
RS = Path('/home/user/-/research/tw_stock_selection')
META = RS / 'raw/ext_ownership/upstream_tsd/data/meta'
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont/panel_cs.npz')
D0, D1 = pd.Timestamp('2007-01-02'), pd.Timestamp('2015-06-30')
SEAM = pd.Timestamp('2015-01-05')
is4 = lambda c: isinstance(c, str) and len(c) == 4 and c.isdigit() and c[0] != '0'

# ---------------------------------------------------------------- asoul
a = pd.read_csv(RS / 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, usecols=['date', 'code', 'close'])
a['date'] = pd.to_datetime(a['date'])
CAL = pd.DatetimeIndex(sorted(a['date'].unique())); T = len(CAL); di = {d: i for i, d in enumerate(CAL)}
assert CAL[0] == D0 and CAL[-1] == D1
AS = {c: np.sort(g['date'].map(di).to_numpy()) for c, g in a.groupby('code')}
as_daily = a.groupby('date')['code'].nunique().reindex(CAL)
del a

# ---------------------------------------------------------------- data_panel
dc = pd.read_parquet(RS / 'data_panel/panel/close_raw.parquet').loc[D0:D1]
assert dc.index.equals(CAL)
dsrc = pd.read_parquet(RS / 'data_panel/panel/src.parquet').loc[D0:D1]
DP = {c: np.flatnonzero(dc[c].notna().to_numpy()) for c in dc.columns if dc[c].notna().any()}
dp_daily = dc.notna().sum(1)

# ---------------------------------------------------------------- s75 連續面板（pre 段＝2007-01-02～2014-12-31）
z = np.load(CACHE, allow_pickle=False)
PIDX = pd.DatetimeIndex(z['IDX']); PCOLS = np.array(z['COLS']).astype(str)
npre = int((PIDX < SEAM).sum()); assert (PIDX[:npre] == CAL[:npre]).all()
MK = z['MK'][:T]; PC = z['C'][:T]                     # 前 T 列：pre 段 npre 列＋官方面板 2015-01-05～06-30（日期相同）
assert (PIDX[:T] == CAL).all()
pci = {c: j for j, c in enumerate(PCOLS)}
mk_daily = (MK == 1).sum(1)

# ---------------------------------------------------------------- 獨立來源：外資持股月表、上櫃日 K、tsd_extra 2015、下市表
fh = pd.concat([pd.read_csv(f, dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id'])
                for y in range(2006, 2016) for f in [META / f'foreign_holding/foreign_holding_{y}.csv.gz']])
fh = fh[fh['stock_id'].map(is4)]
fh['m'] = pd.PeriodIndex(fh['date'], freq='M')
FH_TW = fh[fh['market'] == 'twse'].groupby('stock_id')['m'].agg(['min', 'max', 'count'])
FH_TP = fh[fh['market'] == 'tpex'].groupby('stock_id')['m'].agg(['min', 'max'])
fh_tw_count = fh[fh['market'] == 'twse'].groupby('m')['stock_id'].nunique()

tp = pd.concat([pd.read_parquet(f, columns=['date', 'code']) for f in sorted(glob.glob(str(RS / 'raw/ext_tpex_hist/tables/daily/*/*.parquet')))])
ts = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'market', 'close']) for f in sorted(glob.glob(str(RS / 'raw/tsd_extra/daily/2015/2015-0[1-6].parquet')))])
ts['date'] = pd.to_datetime(ts['date']); tp['date'] = pd.to_datetime(tp['date'])
tp = pd.concat([tp, ts.loc[ts['market'] == 'tpex', ['date', 'code']]])
tp = tp[tp['code'].map(is4)]
TP = tp.groupby('code')['date'].agg(['min', 'max'])
TS_TW = ts[(ts['market'] == 'twse') & ts['code'].map(is4)].groupby('code')['date'].agg(['min', 'max', 'count'])
dl = pd.read_csv(META / 'delisted.csv.gz', dtype={'stock_id': str}, parse_dates=['delist_date'])
DL = dl[dl['market'] == 'twse'].drop_duplicates('stock_id', keep='last').set_index('stock_id')['delist_date']
names = pd.read_csv(META / 'stocks.csv.gz', dtype={'stock_id': str}).drop_duplicates('stock_id').set_index('stock_id')['name']
dlname = dl.drop_duplicates('stock_id', keep='last').set_index('stock_id')['name']


def tix(d, side='left'):
    return int(np.searchsorted(CAL.values, np.datetime64(d), side=side))


def mend(p):
    return tix(p.end_time.normalize(), 'right') - 1        # 該月最後一個交易日的索引


def mstart(p):
    return tix(p.start_time)


# ---------------------------------------------------------------- 新進上市名單（2007-02～2015-06 第一次出現在上市月表）
pre_tw = set(fh[(fh['market'] == 'twse') & (fh['m'] <= pd.Period('2006-12', 'M'))]['stock_id'])
rows = []
for c, r in FH_TW.iterrows():
    if c in pre_tw or r['min'] < pd.Period('2007-01', 'M') or r['min'] > pd.Period('2015-06', 'M'):
        continue
    first_tw_m = r['min']
    # 上櫃證據：上櫃日 K 最後一天在第一個上市月月底以前，或月表曾為上櫃
    tp_last = TP['max'].get(c, pd.NaT)
    from_tpex = (pd.notna(tp_last) and tp_last <= first_tw_m.end_time) or (c in FH_TP.index and FH_TP.loc[c, 'min'] < first_tw_m)
    a_i = AS.get(c, np.array([], int)); d_i = DP.get(c, np.array([], int))
    if pd.notna(tp_last) and tp_last <= first_tw_m.end_time and tix(tp_last, 'right') < T:
        s = tix(tp_last, 'right'); s_how = 'tpex_last+1'
    else:
        cands = [x[0] for x in (a_i, d_i) if len(x)]
        s0 = min(cands) if cands else None
        if s0 is not None and s0 <= mend(first_tw_m):
            s = s0; s_how = 'first_obs'
        else:
            s = mstart(first_tw_m); s_how = 'month_start(approx)'
    # 上市期間的結束
    if (c in TS_TW.index) or r['max'] >= pd.Period('2015-06', 'M'):
        e = T - 1; e_how = 'listed_2015-06'
    elif c in DL.index and D0 < DL[c] <= D1 + pd.Timedelta(days=40):
        e = min(T - 1, tix(DL[c]) - 1); e_how = 'delist_date-1'
    else:
        e = mend(r['max']); e_how = 'last_fh_month_end(approx)'
    if e < s:
        continue
    exp = np.arange(s, e + 1)
    a_in = np.intersect1d(a_i, exp); d_in = np.intersect1d(d_i, exp)
    j = pci.get(c)
    pre_e = min(e, npre - 1)
    exp_pre = np.arange(s, pre_e + 1) if pre_e >= s else np.array([], int)
    if j is not None and len(exp_pre):
        mk_pre = int((MK[exp_pre, j] == 1).sum()); px_pre = int(np.isfinite(PC[exp_pre, j]).sum())
    else:
        mk_pre = 0; px_pre = 0
    union_ad = np.union1d(a_in, d_in)
    miss = np.setdiff1d(exp, a_in)
    miss_both = np.setdiff1d(exp, union_ad)
    rows.append(dict(code=c, name=names.get(c, dlname.get(c, '')), kind='轉上市(自上櫃)' if from_tpex else '新上市(無上櫃紀錄)',
                     list_date=str(CAL[s].date()), list_date_how=s_how, tpex_last=str(tp_last.date()) if pd.notna(tp_last) else '',
                     end_date=str(CAL[e].date()), end_how=e_how, expected_days=len(exp),
                     asoul_rows=int(len(a_i)), asoul_rows_in_window=int(len(a_in)), asoul_first=str(CAL[a_i[0]].date()) if len(a_i) else '',
                     data_panel_rows=int(len(d_i)), data_panel_rows_in_window=int(len(d_in)), dp_first=str(CAL[d_i[0]].date()) if len(d_i) else '',
                     missing_asoul=int(len(miss)), missing_asoul_and_dp=int(len(miss_both)),
                     missing_lead_block=int(((a_i[0] if len(a_i) else e + 1) - s)),
                     miss_both_first=str(CAL[miss_both[0]].date()) if len(miss_both) else '', miss_both_last=str(CAL[miss_both[-1]].date()) if len(miss_both) else '',
                     in_s75_panel=j is not None, exp_days_pre2015=len(exp_pre), s75_mk1_pre2015=mk_pre, s75_price_pre2015=px_pre,
                     s75_missing_pre2015=len(exp_pre) - mk_pre))
NL = pd.DataFrame(rows).sort_values(['list_date', 'code'])
NL.to_csv(HERE / 'newlist_all.csv', index=False, encoding='utf-8-sig')
GAP = NL[(NL['missing_asoul'] > 5)].copy()
def verdict(r):
    if r['kind'].startswith('轉上市'):
        if r['s75_missing_pre2015'] > 5:
            return '轉上市：上市後部分 asoul 與 data_panel 都沒有 → s75 面板未補（MK=0、無價格）'
        return '轉上市：asoul 缺、data_panel（k66）已補齊 → s75 面板無缺'
    if r['s75_missing_pre2015'] > 100:
        return '推定轉上市（2007 上半年，上櫃日 K 2007-07 起才有、無法直接確認）：asoul 只有轉換前幾列 → s75 面板未補'
    if r['list_date_how'].startswith('month_start'):
        return '新上市：上市日推估誤差（外資月表早一個月出現），非缺口'
    return '新上市：少數天數，推定停牌或下市日推估誤差，非系統缺口'
GAP['verdict'] = GAP.apply(verdict, axis=1)
GAP = GAP.rename(columns={'list_date': 'list_date'})
GAP.to_csv(HERE / 'gap_list.csv', index=False, encoding='utf-8-sig')

# ---------------------------------------------------------------- 全體股票：asoul vs data_panel 逐格
allc = sorted(set(AS) | set(DP))
only_dp = sum(len(np.setdiff1d(DP.get(c, []), AS.get(c, []))) for c in allc)
only_as = sum(len(np.setdiff1d(AS.get(c, []), DP.get(c, []))) for c in allc)
per = []
for c in allc:
    x, y = AS.get(c, np.array([], int)), DP.get(c, np.array([], int))
    od = np.setdiff1d(y, x); oa = np.setdiff1d(x, y)
    if len(od) or len(oa):
        per.append(dict(code=c, asoul=len(x), dp=len(y), dp_only=len(od), asoul_only=len(oa),
                        dp_only_first=str(CAL[od[0]].date()) if len(od) else '', dp_only_last=str(CAL[od[-1]].date()) if len(od) else ''))
PER = pd.DataFrame(per).sort_values('dp_only', ascending=False)
PER.to_csv(HERE / 'asoul_vs_dp_by_code.csv', index=False, encoding='utf-8-sig')

# ---------------------------------------------------------------- 每日檔數
dd = pd.DataFrame({'asoul': as_daily, 'data_panel': dp_daily, 's75_MK1': mk_daily}, index=CAL)
dd['fh_twse_month'] = [fh_tw_count.get(pd.Period(d, 'M'), np.nan) for d in CAL]
dd.index.name = 'date'
dd.to_csv(HERE / 'daily_counts.csv', encoding='utf-8-sig')
yr = dd.groupby(dd.index.year).agg(['median', 'min', 'max'])

# ---------------------------------------------------------------- 上市股：asoul 尾段（下市股）與月表對照
# 每一檔「月表上市月份」裡，asoul 該月是否有列；月表上市但 asoul 整月沒列＝缺口月（停牌整月除外，這裡不扣）
tw_month = fh[fh['market'] == 'twse'][['stock_id', 'm']].drop_duplicates()
tw_month = tw_month[(tw_month['m'] >= pd.Period('2007-01', 'M')) & (tw_month['m'] <= pd.Period('2015-06', 'M'))]
calm = pd.PeriodIndex(CAL, freq='M')
as_m = {c: set(calm[v]) for c, v in AS.items()}
dp_m = {c: set(calm[v]) for c, v in DP.items()}
pk_m = {}
for c, j in pci.items():
    v = np.flatnonzero(MK[:, j] == 1)
    if len(v): pk_m[c] = set(calm[v])
tw_month['in_asoul'] = [m in as_m.get(c, ()) for c, m in zip(tw_month['stock_id'], tw_month['m'])]
tw_month['in_dp'] = [m in dp_m.get(c, ()) for c, m in zip(tw_month['stock_id'], tw_month['m'])]
tw_month['in_s75'] = [m in pk_m.get(c, ()) for c, m in zip(tw_month['stock_id'], tw_month['m'])]
miss_m = tw_month[~tw_month['in_asoul']]
miss_m.assign(m=miss_m['m'].astype(str)).to_csv(HERE / 'fh_twse_month_missing_in_asoul.csv', index=False, encoding='utf-8-sig')
newset = set(NL['code'])
mm_new = miss_m[miss_m['stock_id'].isin(newset)]; mm_old = miss_m[~miss_m['stock_id'].isin(newset)]
# asoul 有、月表沒有上市紀錄的代號（抓錯市場的可能）
not_fh = sorted(set(AS) - set(FH_TW.index))

out = dict(
    calendar=dict(T=T, first=str(CAL[0].date()), last=str(CAL[-1].date()), npre_s75=npre),
    asoul_codes=len(AS), data_panel_codes=len(DP), s75_cols=len(PCOLS),
    cells=dict(dp_only=int(only_dp), asoul_only=int(only_as)),
    newlist=dict(n=len(NL), by_kind=NL['kind'].value_counts().to_dict(),
                 n_missing_asoul_gt5=len(GAP), gap_by_kind=GAP['kind'].value_counts().to_dict(),
                 missing_asoul_days=int(GAP['missing_asoul'].sum()), missing_asoul_and_dp_days=int(GAP['missing_asoul_and_dp'].sum()),
                 s75_missing_pre2015_days=int(GAP['s75_missing_pre2015'].sum()),
                 n_codes_s75_missing_gt5=int((GAP['s75_missing_pre2015'] > 5).sum()),
                 by_listyear=GAP.assign(y=GAP['list_date'].str[:4]).groupby('y').agg(n=('code', 'size'), miss_asoul=('missing_asoul', 'sum'),
                     miss_both=('missing_asoul_and_dp', 'sum'), s75_miss=('s75_missing_pre2015', 'sum')).to_dict('index')),
    fh_month_check=dict(twse_stock_months=int(len(tw_month)), missing_in_asoul=int(len(miss_m)),
                        missing_in_asoul_newlisted=int(len(mm_new)), missing_in_asoul_other=int(len(mm_old)),
                        other_missing_in_dp_too=int((~mm_old['in_dp']).sum()), other_missing_in_s75_too=int((~mm_old['in_s75']).sum()),
                        new_missing_in_s75_too=int((~mm_new['in_s75']).sum()),
                        other_codes=sorted(mm_old['stock_id'].unique().tolist())[:80], n_other_codes=int(mm_old['stock_id'].nunique())),
    asoul_codes_never_twse_in_fh=not_fh,
    daily_counts_by_year={int(y): {f'{k}_{s}': float(v) for (k, s), v in r.items()} for y, r in yr.iterrows()},
)
(HERE / 'gap_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps({k: v for k, v in out.items() if k != 'daily_counts_by_year'}, ensure_ascii=False, indent=1, default=str))
print(GAP[['code', 'name', 'kind', 'list_date', 'end_date', 'expected_days', 'asoul_rows_in_window', 'data_panel_rows_in_window', 'missing_asoul', 'missing_asoul_and_dp', 's75_missing_pre2015']].to_string())
