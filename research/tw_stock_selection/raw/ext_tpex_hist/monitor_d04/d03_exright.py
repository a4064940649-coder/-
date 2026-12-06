# MON-D04 項目1：除權息計算結果表＋exmark 新欄位。自寫解析（不 import parse_lib / build_exright）
import gzip, json, glob, datetime as dt
from pathlib import Path
import numpy as np, pandas as pd
H = Path('/home/user/-/research/tw_stock_selection/raw/ext_tpex_hist'); RAW = H.parent
out = {}
def n(x):
    x = str(x).replace(',', '').strip()
    try: return float(x)
    except: return np.nan
rows = []
for f in sorted(glob.glob(str(H/'raw_dl/exright/exDailyQ_*.json.gz'))):
    j = json.loads(gzip.decompress(Path(f).read_bytes())); t = j['tables'][0]
    out.setdefault('raw_counts', {})[Path(f).name] = [t['totalCount'], len(t['data']), j['stat']]
    for r in t['data']:
        rows.append(dict(zip(t['fields'], r)))
R = pd.DataFrame(rows)
y, m_, d_ = zip(*[s.split('/') for s in R['除權息日期']])
R['date'] = [dt.date(int(a)+1911, int(b), int(c)) for a, b, c in zip(y, m_, d_)]
R['code'] = R['代號'].str.strip()
for k, c in [('prev','除權息前收盤價'),('ref','除權息參考價'),('rv','權值'),('dv','息值'),('val','權值+息值'),('lu','漲停價'),('ld','跌停價'),('ob','開始交易基準價'),('cash','現金股利'),('sd','每仟股無償配股'),('seo_sh','現金增資股數'),('seo_px','現金增資認購價'),('orig_sh','原股東認購股數'),('emp','員工紅利轉增資'),('k_per1000','按持股比例仟股認購')]:
    R[k] = R[c].map(n)
R['kind'] = R['權/息'].str.strip()
out['raw_rows'] = len(R); out['raw_dup_date_code'] = int(R.duplicated(['date','code']).sum()); out['raw_dup_full'] = int(R.duplicated(subset=[c for c in R.columns if c not in ('date',)]).sum())
O = pd.read_parquet(H/'tables/otc_exright_official_2007_2014.parquet')
out['table_rows'] = len(O); out['table_valid_true'] = int(O.valid.sum()); out['table_invalid'] = O[~O.valid][['date','code','name','prev_close','ref_price']].astype(str).values.tolist()
out['table_dup_date_code'] = int(O.duplicated(['date','code']).sum())
M = R.merge(O, on=['date','code'], how='outer', indicator=True)
out['merge'] = M._merge.value_counts().to_dict()
b = M[M._merge=='both']
diffs = {}
for a, c in [('prev','prev_close'),('ref','ref_price'),('rv','right_value'),('dv','div_value'),('val','value'),('lu','limit_up'),('ld','limit_down'),('ob','open_base'),('cash','cash_div'),('sd','stock_div_per1000')]:
    diffs[c] = int((~np.isclose(b[a], b[c], atol=1e-9, equal_nan=True)).sum())
diffs['type/kind_raw'] = int((b.kind != b.kind_raw).sum())
out['field_diffs_raw_vs_table'] = diffs
# valid 旗標：自己的規則 prev>0、ref>0、ref<=prev*1.5、limit_down>0
bad = O[(O.prev_close<=0)|(O.ref_price<=0)|(O.limit_down<=0)|(O.limit_up<=0)]
out['my_invalid_rule_hits'] = bad[['date','code','valid']].astype(str).values.tolist()
out['valid_flag_matches_my_rule'] = bool(set(map(tuple, bad[['date','code']].astype(str).values)) == set(map(tuple, O[~O.valid][['date','code']].astype(str).values)))
out['neg_right_value_rows'] = int((O.right_value<0).sum())
out['rv_plus_dv_eq_value'] = int(np.isclose(O.right_value+O.div_value, O.value, atol=0.006).sum())
out['prev_minus_ref_eq_value'] = int(np.isclose(O.prev_close-O.ref_price, O.value, atol=0.006).sum())
# 公式重算參考價：ref = (prev − cash + px×r_seo)/(1 + sd/1000 + r_seo)；r_seo＝k_per1000/1000 × seo_sh/orig_sh
r = R.copy()
r['r_seo'] = np.where((r.orig_sh>0)&(r.k_per1000>0), r.k_per1000/1000*r.seo_sh/r.orig_sh, 0.0)
r['ref_hat'] = (r.prev - r.cash + r.seo_px.fillna(0)*r.r_seo)/(1 + r.sd/1000 + r.r_seo)
ok = r.prev > 0
r['err'] = (r.ref_hat - r.ref).abs()
r['rel'] = r.err / r.ref
out['formula_rows'] = int(ok.sum())
out['formula_abs_err_le_0.01'] = int((r.err[ok] <= 0.01).sum())
out['formula_rel_err_le_0.5pct'] = int((r.rel[ok] <= 0.005).sum())
worst = r[ok].sort_values('rel', ascending=False).head(8)
out['formula_worst'] = worst[['date','code','kind','prev','ref','ref_hat','cash','sd','r_seo']].round(4).astype(str).values.tolist()

# 精緻版公式：加入員工紅利轉增資（股數÷日K前一日發行股數）
SH = pd.concat([pd.read_parquet(f, columns=['date','code','shares']) for f in sorted(glob.glob(str(H/'tables/daily/*/*.parquet')))], ignore_index=True)
SH['date'] = pd.to_datetime(SH.date).astype('datetime64[ns]'); SH = SH.sort_values('date')
r['dts'] = pd.to_datetime(r.date).astype('datetime64[ns]')
r2 = pd.merge_asof(r.sort_values('dts'), SH.rename(columns={'date':'dts'}).assign(dts=lambda z: z.dts + pd.Timedelta(hours=1)), on='dts', by='code', allow_exact_matches=False, direction='backward')
r2['r_emp'] = np.where(r2.shares>0, r2.emp.fillna(0)/r2.shares, np.nan)
r2['ref_hat2'] = (r2.prev - r2.cash + r2.seo_px.fillna(0)*r2.r_seo)/(1 + r2.sd/1000 + r2.r_emp + r2.r_seo)
r2['rel2'] = (r2.ref_hat2 - r2.ref).abs()/r2.ref
ok2 = (r2.prev>0) & r2.ref_hat2.notna()
out['formula2_rows'] = int(ok2.sum())
out['formula2_rel_le_0.5pct'] = int((r2.rel2[ok2] <= 0.005).sum())
out['formula2_rel_le_1pct'] = int((r2.rel2[ok2] <= 0.01).sum())
out['formula2_worst'] = r2[ok2].sort_values('rel2', ascending=False).head(10)[['date','code','kind','prev','ref','ref_hat2','cash','sd','r_emp','r_seo']].round(4).astype(str).values.tolist()
r = r2.set_index(['date','code']).rename(columns={'ref_hat':'ref_hat1','ref_hat2':'ref_hat'})

# 日K：前一有成交日收盤、前一交易日 next_limit_up/down
P = pd.concat([pd.read_parquet(f, columns=['date','code','close']) for f in sorted(glob.glob(str(H/'tables/daily/*/*.parquet')))], ignore_index=True)
X = pd.concat([pd.read_parquet(f, columns=['date','code','change_raw','next_limit_up','next_limit_down']) for f in sorted(glob.glob(str(H/'tables/daily_extra/*.parquet')))], ignore_index=True)
P = P.merge(X, on=['date','code'], how='left').sort_values(['code','date'])
P['date'] = pd.to_datetime(P.date)
def prior(code, d):
    g = P[(P.code==code)&(P.date<pd.Timestamp(d))]
    if g.empty: return None
    last = g.iloc[-1]; tr = g[g.close.notna()]
    return dict(prev_day=str(last.date.date()), prev_day_close=last.close, last_trade_close=(tr.close.iloc[-1] if len(tr) else np.nan), nlu=last.next_limit_up, nld=last.next_limit_down)
# 全部官方列：前收＝日K前一有成交收盤；次日漲跌停（前一日公布）＝官方漲跌停
res = []
for _, x in O[O.valid].iterrows():
    p = prior(x.code, x.date)
    if p is None: res.append((str(x.date), x.code, 'no_prior')); continue
    res.append((str(x.date), x.code, bool(np.isclose(p['last_trade_close'], x.prev_close, atol=0.006)), bool(np.isclose(p['nlu'], x.limit_up, atol=0.006)), bool(np.isclose(p['nld'], x.limit_down, atol=0.006))))
rr = pd.DataFrame([z for z in res if len(z)==5], columns=['date','code','prev_ok','lu_ok','ld_ok'])
out['all_valid_vs_dailyK'] = dict(n=len(rr), no_prior=sum(1 for z in res if len(z)==3), prev_ok=int(rr.prev_ok.sum()), next_limit_up_ok=int(rr.lu_ok.sum()), next_limit_down_ok=int(rr.ld_ok.sum()))
out['prev_mismatch'] = rr[~rr.prev_ok][['date','code']].values.tolist()[:20]
out['limit_mismatch_n'] = int((~(rr.lu_ok & rr.ld_ok)).sum())
rr2 = rr[~(rr.lu_ok & rr.ld_ok)].merge(O[['date','code','open_base','prev_close','ref_price']].astype({'date':str}), on=['date','code'])
rr2['seo_basis'] = np.isclose(rr2.open_base, rr2.prev_close)
rr2['dow_after_holiday'] = rr2.date.isin(['2008-07-29','2009-08-10','2012-08-03','2013-08-22','2014-07-24'])
out['limit_mismatch_class'] = dict(n=len(rr2), seo_open_base_eq_prev=int(rr2.seo_basis.sum()), day_after_typhoon=int((~rr2.seo_basis & rr2.dow_after_holiday).sum()), other=rr2[~rr2.seo_basis & ~rr2.dow_after_holiday][['date','code']].values.tolist())
out['limit_mismatch_sample'] = rr[~(rr.lu_ok & rr.ld_ok)][['date','code']].values.tolist()[:15]
# 抽樣 ≥10 筆：每年 2 筆（含除息、除權、權息、現增）＋ 2 筆補回的 gap 事件
rng = np.random.default_rng(20261206)
Ov = O[O.valid].copy(); Ov['y'] = pd.to_datetime(Ov.date).dt.year
samp = []
for yy, g in Ov.groupby('y'):
    samp += list(g.sample(min(2, len(g)), random_state=int(rng.integers(1e9))).index)
gapi = Ov[~Ov.in_otc_exright].index
samp += list(rng.choice(gapi, 4, replace=False))
S = []
rr_idx = r
for i in samp:
    x = O.loc[i]; p = prior(x.code, x.date); q = rr_idx.loc[(x.date, x.code)]
    S.append(dict(date=str(x.date), code=x.code, name=x['name'], kind=x.kind_raw, off_prev=x.prev_close, dailyK_prev_trade_close=p['last_trade_close'], prev_day=p['prev_day'],
                  off_ref=x.ref_price, ref_formula=round(float(q.ref_hat), 4), cash=x.cash_div, stock_per1000=x.stock_div_per1000, seo_ratio=round(float(q.r_seo), 5),
                  right_value=x.right_value, div_value=x.div_value, prev_minus_ref=round(x.prev_close-x.ref_price, 4), off_limit_up=x.limit_up, dailyK_next_limit_up=p['nlu'], in_otc_exright=bool(x.in_otc_exright)))
Sd = pd.DataFrame(S); Sd.to_csv(Path(__file__).with_name('exright_sample_d03.csv'), index=False)
out['sample_n'] = len(Sd)
out['sample_prev_ok'] = int(np.isclose(Sd.off_prev, Sd.dailyK_prev_trade_close, atol=0.006).sum())
out['sample_formula_ok_0.5pct'] = int((abs(Sd.ref_formula-Sd.off_ref)/Sd.off_ref <= 0.005).sum())
out['sample_value_ok'] = int(np.isclose(Sd.prev_minus_ref, Sd.right_value+Sd.div_value, atol=0.006).sum())
# exmark 新欄位
E = pd.read_parquet(H/'tables/exmark_from_daily.parquet')
out['exmark_rows'] = len(E); out['exmark_dup'] = int(E.duplicated(['date','code']).sum()); out['exmark_in_official'] = int(E.in_official.sum())
k = E.merge(O[['date','code','prev_close','ref_price','right_value','div_value','value','type']], on=['date','code'], how='left', suffixes=('','_o'))
kk = k[k.in_official]
out['exmark_fill_diffs'] = {c: int((~np.isclose(kk[a], kk[b], atol=1e-9)).sum()) for a, b, c in [('off_prev_close','prev_close_o','prev'),('off_ref_price','ref_price','ref'),('right_value','right_value_o','rv'),('div_value','div_value_o','dv'),('value','value_o','value')]}
out['exmark_fill_type_diff'] = int((kk.off_type != kk.type_o).sum())
out['exmark_in_official_flag_consistent'] = bool(((k.prev_close_o.notna()) == k.in_official).all())
out['exmark_type_vs_off_type_diff'] = kk[kk.type != kk.off_type][['date','code','type','off_type']].astype(str).values.tolist()
E['y'] = pd.to_datetime(E.date).dt.year
g = E[(E.y>=2008) & ~E.in_otc_exright]
out['gap_165'] = dict(n=len(g), filled=int(g.in_official.sum()), unfilled=g[~g.in_official][['date','code','name','mark']].astype(str).values.tolist(),
                      prev_close_eq_off=int(np.isclose(g.prev_close, g.off_prev_close, atol=0.006).sum()))
out['exmark_prev_close_eq_off_all'] = int(np.isclose(kk.prev_close, kk.off_prev_close, atol=0.006).sum())
out['exmark_prev_close_neq_off'] = kk[~np.isclose(kk.prev_close, kk.off_prev_close, atol=0.006)][['date','code','prev_close','off_prev_close']].astype(str).values.tolist()
# 2 筆缺值：官方表前後 30 日同代號有無
for d0, c0 in [('2011-01-04','8111'),('2012-04-26','3303')]:
    dd = pd.Timestamp(d0)
    near = R[(R.code==c0) & (abs(pd.to_datetime(R.date)-dd) <= pd.Timedelta(days=60))]
    pp = P[(P.code==c0)&(P.date>=dd-pd.Timedelta(days=7))&(P.date<=dd+pd.Timedelta(days=1))][['date','close','change_raw','next_limit_up']]
    out[f'missing_{c0}'] = dict(official_within_60d=near[['date','kind']].astype(str).values.tolist(), dailyK=pp.astype(str).values.tolist())
# otc_exright 2,705 交叉
T = pd.concat([pd.read_parquet(f) for f in glob.glob(str(RAW/'tsd_extra/otc_exright/*/*.parquet'))], ignore_index=True)
T['date'] = pd.to_datetime(T.date).dt.date
T = T[(pd.to_datetime(T.date)>='2008-01-01')&(pd.to_datetime(T.date)<='2014-12-31')]
J = T.merge(O, on=['date','code'], how='left', suffixes=('_t','_o'), indicator=True)
out['otc_exright_2008_2014'] = len(T); out['otc_exright_matched'] = int((J._merge=='both').sum())
out['otc_exright_field_diff'] = {c: int((~np.isclose(J[c+'_t'], J[c+'_o'], atol=0.006)).sum()) for c in ['prev_close','ref_price','value','open_base']}
out['otc_exright_type_diff'] = int((J.type_t != J.type_o).sum())
json.dump(out, open(Path(__file__).with_name('out_d03.json'),'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(Sd.to_string())
