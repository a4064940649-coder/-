# MON-D04 項目2：inst_tpex 2014-12。自寫解析，對 tsd_extra/inst_tpex 口徑、恆等式、日K交易日
import gzip, json, glob, hashlib, datetime as dt
from pathlib import Path
import numpy as np, pandas as pd, pyarrow.parquet as pq
H = Path('/home/user/-/research/tw_stock_selection/raw/ext_tpex_hist'); RAW = H.parent
out = {}
T = pd.read_parquet(H/'tables/inst_tpex/2014/2014-12.parquet')
S = pq.read_schema(H/'tables/inst_tpex/2014/2014-12.parquet'); S2 = pq.read_schema(RAW/'tsd_extra/inst_tpex/2015/2015-01.parquet')
out['schema_equal'] = S.remove_metadata().equals(S2.remove_metadata()); out['schema'] = str(S.remove_metadata()).split('\n')
out['rows'] = len(T); out['codes'] = T.code.nunique(); out['days'] = T.date.nunique(); out['dup'] = int(T.duplicated(['date','code']).sum())
F = {'外資及陸資淨買股數':'foreign','投信淨買股數':'trust','自營淨買股數':'dealer','三大法人買賣超股數':'total','自營商(自行買賣)淨買股數':'dealer_self','自營商(避險)淨買股數':'dealer_hedge'}
def num(x): return int(str(x).replace(',','').strip())
rows = []; raw_meta = {}
for f in sorted(glob.glob(str(H/'raw_dl/inst/2014/*.json.gz'))):
    j = json.loads(gzip.decompress(Path(f).read_bytes()))
    t = [t for t in j['tables'] if t][0]
    raw_meta[Path(f).name] = [j['date'], j['stat'], t['totalCount'], len(t['data']), t['date']]
    for r in t['data']:
        d = dict(zip(t['fields'], r))
        z = {'date': dt.date(int(j['date'][:4]), int(j['date'][4:6]), int(j['date'][6:])), 'code': d['代號'].strip()}
        for k, c in F.items(): z[c] = num(d[k])
        z['f_buy'] = num(d['外資及陸資買股數']); z['f_sell'] = num(d['外資及陸資賣股數'])
        z['ds_b'] = num(d['自營商(自行買賣)買股數']); z['ds_s'] = num(d['自營商(自行買賣)賣股數']); z['dh_b'] = num(d['自營商(避險)買股數']); z['dh_s'] = num(d['自營商(避險)賣股數'])
        z['t_b'] = num(d['投信買進股數']); z['t_s'] = num(d['投信賣股數'])
        rows.append(z)
R = pd.DataFrame(rows)
out['raw_files'] = len(raw_meta); out['raw_meta_bad'] = {k: v for k, v in raw_meta.items() if v[1] != 'ok' or v[2] != v[3] or v[0] != k[:8]}
out['raw_rows'] = len(R)
J = R.merge(T, on=['date','code'], how='outer', suffixes=('_r',''), indicator=True)
out['merge'] = J._merge.value_counts().to_dict()
b = J[J._merge=='both']
out['field_diff'] = {c: int((b[c+'_r'] != b[c]).sum()) for c in F.values()}
out['id_total'] = int((T.foreign+T.trust+T.dealer == T.total).sum())
out['id_dealer'] = int((T.dealer_self+T.dealer_hedge == T.dealer).sum())
out['id_buy_sell_net'] = int(((R.f_buy-R.f_sell==R.foreign)&(R.t_b-R.t_s==R.trust)&(R.ds_b-R.ds_s==R.dealer_self)&(R.dh_b-R.dh_s==R.dealer_hedge)).sum())
# 單位：外資買＋賣 ≤ 日K成交量（股）？ 與 tsd 2015-01 比較同指標
P = pd.concat([pd.read_parquet(f, columns=['date','code','volume']) for f in glob.glob(str(H/'tables/daily/2014/2014-12.parquet'))])
P['date'] = pd.to_datetime(P.date).dt.date
x = R.merge(P, on=['date','code'], how='left')
out['codes_not_in_dailyK'] = int(x.volume.isna().sum())
xx = x[x.volume.notna()]
out['abs_foreign_le_volume_pct'] = round(100*(xx.foreign.abs() <= xx.volume).mean(), 3)
out['f_buy_le_volume_pct'] = round(100*(xx.f_buy <= xx.volume).mean(), 3)
out['f_buy_plus_others_le_2vol_pct'] = round(100*((xx.f_buy+xx.t_b+xx.ds_b+xx.dh_b) <= xx.volume).mean(), 3)
out['ratio_absnet_over_volume_median_nonzero'] = float((xx.foreign.abs()/xx.volume.replace(0,np.nan))[xx.foreign!=0].median())
# 同指標在 tsd 2015-01
tsd = pd.read_parquet(RAW/'tsd_extra/inst_tpex/2015/2015-01.parquet')
D15 = pd.concat([pd.read_parquet(f, columns=['date','code','volume']) for f in glob.glob(str(RAW/'tsd_extra/daily/2015/2015-01*.parquet'))]) if glob.glob(str(RAW/'tsd_extra/daily/2015/2015-01*.parquet')) else None
if D15 is not None:
    D15['date'] = pd.to_datetime(D15.date).dt.date
    y = tsd.merge(D15, on=['date','code'], how='left'); y = y[y.volume.notna()]
    out['tsd2015_01_abs_foreign_le_volume_pct'] = round(100*(y.foreign.abs() <= y.volume).mean(), 3)
    out['tsd2015_01_ratio_absnet_over_volume_median_nonzero'] = float((y.foreign.abs()/y.volume.replace(0,np.nan))[y.foreign!=0].median())
out['all_values_multiple_of_1000_pct'] = round(100*float((T[list(F.values())] % 1000 == 0).all(axis=1).mean()), 2)
out['tsd2015_01_values_multiple_of_1000_pct'] = round(100*float((tsd[list(F.values())] % 1000 == 0).all(axis=1).mean()), 2)
# 日曆
cal = sorted(P.date.unique()); out['dailyK_days_2014_12'] = len(cal)
out['days_inst_not_dailyK'] = sorted(map(str, set(T.date) - set(cal))); out['days_dailyK_not_inst'] = sorted(map(str, set(cal) - set(T.date)))
out['saturday_included'] = str(dt.date(2014,12,27) in set(T.date))
# 代號型態
L = T.code.str.len().value_counts().to_dict(); L2 = tsd.code.str.len().value_counts().to_dict()
out['code_len_2014_12'] = {int(k): int(v) for k, v in L.items()}; out['code_len_tsd_2015_01'] = {int(k): int(v) for k, v in L2.items()}
out['rows_per_day'] = T.groupby('date').size().describe()[['min','max','mean']].round(1).to_dict()
out['tsd_rows_per_day_2015_01'] = tsd.groupby('date').size().describe()[['min','max','mean']].round(1).to_dict()
# 接縫 2014-12-31 vs 2015-01-05 代號集合
a = set(T[T.date==dt.date(2014,12,31)].code); bb = set(tsd[tsd.date==min(tsd.date)].code)
out['seam_codes'] = dict(d1231=len(a), d0105=len(bb), common=len(a & bb))
# 探測檔複製
p1 = H/'raw_dl/inst_probe/20141201.json.gz'; p2 = H/'raw_dl/inst/2014/20141201.json.gz'
out['probe_copy_identical'] = hashlib.sha256(p1.read_bytes()).hexdigest() == hashlib.sha256(p2.read_bytes()).hexdigest()
# 2015-01-05 原檔 vs tsd
p = H/'raw_dl/inst_probe/20150105.json.gz'
j = json.loads(gzip.decompress(p.read_bytes())); t = [t for t in j['tables'] if t][0]
q = pd.DataFrame([{**{'code': dict(zip(t['fields'], r))['代號'].strip()}, **{c: num(dict(zip(t['fields'], r))[k]) for k, c in F.items()}} for r in t['data']])
w = q.merge(tsd[tsd.date==dt.date(2015,1,5)], on='code', how='outer', suffixes=('_r',''), indicator=True)
out['seam_20150105'] = dict(merge=w._merge.value_counts().to_dict(), diff={c: int((w[c+'_r'] != w[c]).sum()) for c in F.values()})
# 抽 12 列明細
smp = R.sample(12, random_state=4).merge(T, on=['date','code'], suffixes=('_raw','_tab'))
smp[['date','code']+[c+s for c in ['foreign','trust','dealer','total'] for s in ('_raw','_tab')]].to_csv(Path(__file__).with_name('inst_sample_d04.csv'), index=False)
json.dump(out, open(Path(__file__).with_name('out_d04.json'),'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
