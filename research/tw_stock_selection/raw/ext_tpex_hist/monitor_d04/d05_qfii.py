# MON-D04 項目3：tpex_qfii_daily_early。全量自寫解析原檔、缺日、接縫、比率、發行股數跳動
import gzip, json, glob, datetime as dt
from pathlib import Path
import numpy as np, pandas as pd
H = Path('/home/user/-/research/tw_stock_selection/raw/ext_tpex_hist'); RAW = H.parent; SRC = RAW/'ext_ownership/tpex_qfii_daily'
out = {}
Q = pd.read_parquet(H/'tables/tpex_qfii_daily_early.parquet')
out['rows'] = len(Q); out['days'] = Q.date.nunique(); out['first'] = str(Q.date.min().date()); out['last'] = str(Q.date.max().date())
out['dup'] = int(Q.duplicated(['date','code']).sum())
out['rows_by_year'] = Q.groupby(Q.date.dt.year).size().to_dict()
def n(x):
    x = str(x).replace(',', '').replace('%', '').strip()
    try: return float(x)
    except: return np.nan
recs = []; meta_bad = []; files = []; fsets = {}
for f in sorted(glob.glob(str(SRC/'*/*.json.gz'))):
    k = Path(f).name[:8]
    if k > '20171225': continue
    files.append(k)
    j = json.loads(gzip.decompress(Path(f).read_bytes())); t = j['tables'][0]
    fsets.setdefault(tuple(t['fields']), 0); fsets[tuple(t['fields'])] += 1
    if j.get('stat') != 'ok' or str(j.get('date')) != k or t.get('totalCount') != len(t['data']): meta_bad.append(k)
    for r in t['data']:
        recs.append((pd.Timestamp(k), r[1].strip(), n(r[3]), n(r[4]), n(r[5]), n(r[6]), n(r[7]), n(r[8]), r[9].strip() if len(r) > 9 else ''))
R = pd.DataFrame(recs, columns=['date','code','A','B','C','D','E','F','note'])
out['raw_files'] = len(files); out['raw_rows'] = len(R); out['raw_meta_bad'] = meta_bad; out['field_sets'] = len(fsets)
out['files_by_year'] = pd.Series([x[:4] for x in files]).value_counts().sort_index().to_dict()
Qd = Q.assign(date=Q.date.astype('datetime64[ns]')); R['date'] = R.date.astype('datetime64[ns]')
M = R.merge(Qd, on=['date','code'], how='outer', indicator=True)
out['merge'] = M._merge.value_counts().to_dict()
b = M[M._merge=='both']
out['field_diff'] = {c: int((~np.isclose(b[a], b[c], equal_nan=True)).sum()) for a, c in [('A','issued_shares'),('B','foreign_avail_shares'),('C','foreign_shares'),('D','foreign_avail_pct'),('E','foreign_pct'),('F','limit_pct')]}
out['note_diff'] = int((b.note_x.fillna('') != b.note_y.fillna('')).sum())
# 抽 12 筆明細
rng = np.random.default_rng(7)
idx = rng.choice(len(b), 12, replace=False)
b.iloc[idx][['date','code','A','issued_shares','C','foreign_shares','E','foreign_pct']].to_csv(Path(__file__).with_name('qfii_sample_d05.csv'), index=False)
out['sample12'] = b.iloc[idx][['date','code','A','issued_shares','C','foreign_shares','E','foreign_pct']].astype(str).values.tolist()
# 日曆
P14 = pd.concat([pd.read_parquet(f, columns=['date','code','shares','volume']) for f in sorted(glob.glob(str(H/'tables/daily/*/*.parquet')))])
P15 = pd.concat([pd.read_parquet(f, columns=['date','code','market','shares','volume']) for y in (2015,2016,2017) for f in sorted(glob.glob(str(RAW/f'tsd_extra/daily/{y}/*.parquet')))])
P15 = P15[P15.market=='tpex'].drop(columns='market')
P = pd.concat([P14, P15]); P['date'] = pd.to_datetime(P.date).astype('datetime64[ns]')
cal = sorted(P[(P.date>='2012-07-09')&(P.date<='2017-12-25')].date.unique())
qd = set(Qd.date.unique())
out['calendar_days'] = len(cal)
out['missing_days'] = [str(pd.Timestamp(d).date()) for d in cal if d not in qd]
out['extra_days'] = [str(pd.Timestamp(d).date()) for d in sorted(qd) if d not in set(cal)]
# 代號
x = Qd.merge(P[['date','code','shares','volume']], on=['date','code'], how='left')
out['codes_not_in_dailyK_pct'] = round(100*x.shares.isna().mean(), 3)
out['codes_not_in_dailyK_by_year'] = x[x.shares.isna()].groupby(x.date.dt.year).size().to_dict()
nd = x[x.shares.isna()]
out['codes_not_in_dailyK_examples'] = nd.groupby('code').size().sort_values(ascending=False).head(8).to_dict()
# 日K有但外資表沒有（同日）
y = P[(P.date>='2012-07-09')&(P.date<='2017-12-25')].merge(Qd[['date','code']].assign(q=1), on=['date','code'], how='left')
y4 = y[y.code.str.fullmatch(r'\d{4}')]
out['dailyK_4digit_not_in_qfii_pct'] = round(100*y4.q.isna().mean(), 3)
# 發行股數 vs 日K shares
xs = x[x.shares.notna()]
out['issued_eq_dailyK_shares_pct'] = round(100*np.isclose(xs.issued_shares, xs.shares).mean(), 2)
out['issued_eq_dailyK_shares_pct_by_year'] = xs.assign(e=np.isclose(xs.issued_shares, xs.shares)).groupby(xs.date.dt.year).e.mean().round(4).to_dict()
out['issued_within_5pct_of_dailyK_pct'] = round(100*(abs(xs.issued_shares/xs.shares-1) <= 0.05).mean(), 2)
# 比率
Q2 = Qd.copy()
Q2['E_hat'] = 100*Q2.foreign_shares/Q2.issued_shares
out['issued_le0'] = int((Q2.issued_shares <= 0).sum())
out['pct_hat_vs_pct_absdiff_le_0.01'] = round(100*(abs(Q2.E_hat - Q2.foreign_pct) <= 0.0051).mean(), 3)
out['pct_hat_vs_pct_absdiff_gt_0.05_n'] = int((abs(Q2.E_hat - Q2.foreign_pct) > 0.05).sum())
out['pct_diff_examples'] = Q2[abs(Q2.E_hat - Q2.foreign_pct) > 0.05].head(6)[['date','code','issued_shares','foreign_shares','foreign_pct','E_hat']].astype(str).values.tolist()
out['foreign_pct_range'] = [float(Q2.foreign_pct.min()), float(Q2.foreign_pct.max())]
out['foreign_pct_gt_100_n'] = int((Q2.foreign_pct > 100).sum()); out['foreign_pct_gt_100_codes'] = Q2[Q2.foreign_pct > 100].groupby('code').size().to_dict()
out['foreign_pct_lt_0_n'] = int((Q2.foreign_pct < 0).sum())
out['foreign_shares_lt0'] = int((Q2.foreign_shares < 0).sum())
out['avail_negative_n'] = int((Q2.foreign_avail_shares < 0).sum())
out['identity_B_eq_A_F_minus_C_pct'] = round(100*(abs(Q2.issued_shares*Q2.limit_pct/100 - Q2.foreign_shares - Q2.foreign_avail_shares) <= 1).mean(), 3)
out['identity_B_le0_when_capped'] = int(((Q2.foreign_avail_shares==0)&(Q2.issued_shares*Q2.limit_pct/100 - Q2.foreign_shares < -1)).sum())
out['limit_pct_values'] = Q2.limit_pct.value_counts().head(6).to_dict()
# 發行股數跳動
Q2 = Q2.sort_values(['code','date'])
Q2['prevA'] = Q2.groupby('code').issued_shares.shift()
ch = Q2[Q2.prevA.notna() & (Q2.issued_shares != Q2.prevA)].copy()
ch['ratio'] = ch.issued_shares/ch.prevA
out['issued_changes_n'] = len(ch); out['issued_change_codes'] = ch.code.nunique()
out['issued_change_ratio_quantiles'] = ch.ratio.quantile([0, .01, .05, .5, .95, .99, 1]).round(4).to_dict()
big = ch[(ch.ratio > 2) | (ch.ratio < 0.5)]
out['issued_big_jumps_n'] = len(big)
# 大跳動是否在日K shares 也有同向變化（±10 交易日內）
Ps = P.sort_values(['code','date'])
def k_change(code, d):
    g = Ps[(Ps.code==code)&(Ps.date>=d-pd.Timedelta(days=20))&(Ps.date<=d+pd.Timedelta(days=20))].shares.dropna()
    return (g.max()/g.min()) if len(g) else np.nan
big = big.assign(dailyK_ratio=[k_change(c, d) for c, d in zip(big.code, big.date)])
big['confirmed'] = [ (abs(np.log(dk) - abs(np.log(r))) < 0.1) if dk == dk else False for dk, r in zip(big.dailyK_ratio, big.ratio)]
out['issued_big_jumps_confirmed_by_dailyK_shares'] = int(big.confirmed.sum())
out['issued_big_jumps_list'] = big[['date','code','prevA','issued_shares','ratio','dailyK_ratio','confirmed']].round(3).astype(str).values.tolist()[:40]
# 跳回（A→B→A 在 5 日內）：異常抖動
Q2['nextA'] = Q2.groupby('code').issued_shares.shift(-1)
flip = Q2[(Q2.prevA.notna()) & (Q2.nextA.notna()) & (Q2.issued_shares != Q2.prevA) & (Q2.nextA == Q2.prevA)]
out['issued_flipflop_1day_n'] = len(flip); out['issued_flipflop_examples'] = flip.head(10)[['date','code','prevA','issued_shares','nextA']].astype(str).values.tolist()
# 中度變化對照日K：小變化（0.5～2 倍）中，前後 20 日日K shares 有變化的比例
mid = ch[(ch.ratio <= 2) & (ch.ratio >= 0.5)].sample(min(300, len(ch)), random_state=1)
mid = mid.assign(dk=[k_change(c, d) for c, d in zip(mid.code, mid.date)])
out['issued_changes_sample300_dailyK_also_changed_pct'] = round(100*float((mid.dk > 1.0000001).mean()), 1)
# 接縫
D = pd.read_parquet(RAW/'ext_ownership/derived/tpex_qfii_daily.parquet')
a = Qd[Qd.date=='2017-12-25'].set_index('code'); d26 = D[D.date==D.date.min()].set_index('code')
out['derived_first_date'] = str(D.date.min().date())
com = a.index.intersection(d26.index)
out['seam'] = dict(d1225=len(a), d1226=len(d26), common=len(com), only_1225=sorted(set(a.index)-set(d26.index))[:10], only_1226=sorted(set(d26.index)-set(a.index))[:10],
                   issued_same_pct=round(100*float((a.loc[com].issued_shares == d26.loc[com].issued_shares).mean()), 2),
                   pct_absdiff_lt1_pct=round(100*float((abs(a.loc[com].foreign_pct - d26.loc[com].foreign_pct) < 1).mean()), 2),
                   pct_absdiff_gt3=[(c, float(a.loc[c].foreign_pct), float(d26.loc[c].foreign_pct)) for c in com if abs(a.loc[c].foreign_pct - d26.loc[c].foreign_pct) > 3][:10])
out['dtypes_same_as_derived'] = bool((Q.dtypes.astype(str) == D.dtypes.astype(str)).all()) and list(Q.columns) == list(D.columns)
out['derived_overlap_dates'] = int(D[D.date <= '2017-12-25'].date.nunique())
json.dump(out, open(Path(__file__).with_name('out_d05.json'),'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
