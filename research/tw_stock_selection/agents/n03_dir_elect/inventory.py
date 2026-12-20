# N03 DIR-ELECT 資料盤點（零試驗）：只數事件、日期間隔、覆蓋率與成交值；不算任何報酬、超額、勝率。
# 用法：python3 -I -B agents/n03_dir_elect/inventory.py   （只讀；輸出 inventory.json）
# 注意：本檔的「股東常會日」是用「改選結果公告日」當代理（事後才有的資料），只用來數樣本與估日期間隔，不是可上線的事件日曆。
#       「停止過戶起日＝股東常會日往前 60 個日曆日」「最後買進日＝再往前 2 個營業日」都是未查證的假設（見 DATA_INVENTORY.md）。
import glob, gzip, json, os, re
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))
out = {}
d = pd.read_csv(os.path.join(ROOT, 'raw/ext_events/events/ev_news_keyword.csv.gz'), dtype=str)
d['s'] = d['subject'].fillna('').str.replace(r'\s+', '', regex=True)
d['y'] = d['date'].str[:4]; d['mm'] = d['date'].str[5:7]
el = d[d['category'] == 'director_election']; ca = d[d['category'] == 'agm_egm_call']
out['director_election'] = {'rows': int(len(el)), 'date_min': el['date'].min(), 'date_max': el['date'].max(), 'market': el['market'].value_counts().to_dict(),
                            'by_month': el['mm'].value_counts().sort_index().to_dict(), 'repeat30': el['repeat30'].value_counts().to_dict(),
                            'kw': {k: int(el['s'].str.contains(k).sum()) for k in ['全面改選', '改選', '補選', '臨時會', '股東常會', '當選', '提名|候選人']}}
out['agm_egm_call'] = {'rows': int(len(ca)), 'date_min': ca['date'].min(), 'date_max': ca['date'].max(), 'market': ca['market'].value_counts().to_dict(),
                       'by_month': ca['mm'].value_counts().sort_index().to_dict(),
                       'kw': {k: int(ca['s'].str.contains(k).sum()) for k in ['股東常會', '臨時會', '改選|選舉', '提名', '過戶', r'\d+月\d+日', '撤銷|取消', '變更|修改|更正|新增|補充|延期|延至']}}
# 事件：上市櫃、常會季（4～8 月）、全面改選或改選（不含補選、臨時會）的結果公告；同代號同年取最早一則
E = el[el['market'].isin(['sii', 'otc']) & el['mm'].isin(['04', '05', '06', '07', '08']) & el['s'].str.contains('改選') & ~el['s'].str.contains('補選|臨時會')]
E = E.sort_values('date').drop_duplicates(['stock_id', 'y']).copy()
E['agm'] = pd.to_datetime(E['date'])
out['events_def'] = '上市櫃；director_election；4～8 月；主旨含「改選」、不含「補選|臨時會」；同代號同年取最早一則；股東常會日＝該則公告日（代理）'
out['events_by_year'] = E.groupby('y').size().to_dict()
out['events_by_year_market'] = {y: g['market'].value_counts().to_dict() for y, g in E.groupby('y')}
out['events_total'] = {'all': int(len(E)), '2007_2018': int(E['y'].between('2007', '2018').sum()), '2019_2026': int(E['y'].between('2019', '2026').sum()),
                       'codes': int(E['stock_id'].nunique()), 'subject_has_全面改選': int(E['s'].str.contains('全面改選').sum())}
# 召開公告（同年、結果公告之前、不含臨時會）
C = ca[ca['market'].isin(['sii', 'otc']) & ~ca['s'].str.contains('臨時會')].copy()
C['av'] = pd.to_datetime(C['avail_date'])
first = C.sort_values('av').groupby(['stock_id', 'y'])['av'].first().rename('call_av').reset_index()
ncall = C.groupby(['stock_id', 'y']).size().rename('n_call').reset_index()
revise = C[C['s'].str.contains('變更|修改|更正|新增|補充|延期|延至|撤銷|取消')].groupby(['stock_id', 'y']).size().rename('n_revise').reset_index()
E = E.merge(first, on=['stock_id', 'y'], how='left').merge(ncall, on=['stock_id', 'y'], how='left').merge(revise, on=['stock_id', 'y'], how='left')
E.loc[E['call_av'] >= E['agm'], 'call_av'] = pd.NaT
E['bc_start'] = E['agm'] - pd.Timedelta(days=60)          # 假設（需查證）
bd = lambda a, b: np.busday_count(a.values.astype('datetime64[D]'), b.values.astype('datetime64[D]'))
ok = E['call_av'].notna()
E.loc[ok, 'bd_call_to_bc'] = bd(E.loc[ok, 'call_av'], E.loc[ok, 'bc_start'])   # 平日近似，未扣國定假日
E.loc[ok, 'cd_call_to_agm'] = (E.loc[ok, 'agm'] - E.loc[ok, 'call_av']).dt.days
def cov(g):
    k = g['call_av'].notna(); x = g.loc[k, 'bd_call_to_bc']
    return {'n': int(len(g)), 'has_call': int(k.sum()), 'has_call_pct': round(100 * k.mean(), 1),
            'call_revised_any': int((g['n_revise'].fillna(0) > 0).sum()),
            'call_before_bc_minus_2bd': int((x >= 3).sum()), 'call_before_bc_minus_22bd': int((x >= 22).sum()),
            'call_after_bc_start(假設下公告已晚於停止過戶)': int((x < 0).sum()),
            'bd_call_to_bc_median': float(x.median()) if len(x) else None, 'bd_call_to_bc_p25': float(x.quantile(.25)) if len(x) else None,
            'bd_call_to_bc_p75': float(x.quantile(.75)) if len(x) else None,
            'cd_call_to_agm_median': float(g.loc[k, 'cd_call_to_agm'].median()) if k.any() else None}
out['calendar_cov'] = {'2007_2018': cov(E[E['y'].between('2007', '2018')]), '2019_2026': cov(E[E['y'].between('2019', '2026')])}
out['calendar_cov_by_year'] = {y: cov(g) for y, g in E.groupby('y') if y >= '2007'}
# 改選年可否事前推得：同代號 3 年前（或 2、4 年前）也有事件
have = set(zip(E['stock_id'], E['y'].astype(int)))
for lag in (2, 3, 4):
    E[f'prev{lag}'] = [(s, int(y) - lag) in have for s, y in zip(E['stock_id'], E['y'])]
G = E[E['y'] >= '2010']
out['predictability_2010plus'] = {'n': int(len(G)), 'has_event_3y_before': int(G['prev3'].sum()), 'has_event_2y_before': int(G['prev2'].sum()), 'has_event_4y_before': int(G['prev4'].sum()),
                                  'none_of_2_3_4': int((~(G['prev2'] | G['prev3'] | G['prev4'])).sum())}
# 反向：Y 年有事件者，Y+3 年是否真的有（2010～2023 起算；需該代號 Y+3 年仍有任何重訊才算在分母）
alive = set(zip(d['stock_id'], d['y'].astype(int)))
F = E[E['y'].between('2010', '2023')]
den = [(s, int(y)) for s, y in zip(F['stock_id'], F['y']) if (s, int(y) + 3) in alive]
out['forward_3y_rule'] = {'n_still_reporting_at_Y+3': len(den), 'has_event_at_Y+3': sum((s, y + 3) in have for s, y in den)}
# 事件擁擠度：股東常會日（代理）的月份分布、不同日期數
out['agm_month'] = E[E['y'] >= '2007']['mm'].value_counts().sort_index().to_dict()
out['distinct_agm_dates_per_year_median'] = float(E[E['y'] >= '2007'].groupby('y')['date'].nunique().median())
out['bc_start_month(假設)'] = E[E['y'] >= '2007']['bc_start'].dt.strftime('%m').value_counts().sort_index().to_dict()
# 董監持股（IRB110）覆蓋：事件年 2 月資料月、published ≤ 停止過戶起日（假設）
ih = []
for fp in sorted(glob.glob(os.path.join(ROOT, 'raw/ext_ownership/upstream_tsd/data/meta/insider_holding/irb110_*.csv.gz'))):
    x = pd.read_csv(fp, dtype=str, usecols=['data_ym', 'published', 'market', 'stock_id', 'ds_pct_of_issued'])
    ih.append(x)
out['insider_holding_on_disk'] = len(ih) > 0
if ih:
    ih = pd.concat(ih)
    out['insider_holding'] = {'files': len(glob.glob(os.path.join(ROOT, 'raw/ext_ownership/upstream_tsd/data/meta/insider_holding/irb110_*.csv.gz'))), 'rows': int(len(ih)),
                              'data_ym_min': ih['data_ym'].min(), 'data_ym_max': ih['data_ym'].max(), 'ds_pct_null': int(ih['ds_pct_of_issued'].isna().sum())}
    ih['ym'] = ih['data_ym'].str.replace('-', '').str.replace('/', '').str[:6]
    ih['pub'] = pd.to_datetime(ih['published'], errors='coerce')
    E['ym_need'] = E['y'] + '01'      # 1 月資料月（約 2 月中下旬發布）
    M = E.merge(ih[['stock_id', 'ym', 'pub', 'ds_pct_of_issued']], left_on=['stock_id', 'ym_need'], right_on=['stock_id', 'ym'], how='left')
    M['pct'] = pd.to_numeric(M['ds_pct_of_issued'], errors='coerce')
    def icov(g):
        k = g['pct'].notna()
        return {'n': int(len(g)), 'has_jan_ds_pct': int(k.sum()), 'pct': round(100 * k.mean(), 1),
                'published_before_bc_start': int((g['pub'] <= g['bc_start']).sum()),
                'ds_pct_median': float(g['pct'].median()) if k.any() else None, 'ds_pct_p25': float(g['pct'].quantile(.25)) if k.any() else None,
                'ds_pct_lt_10': int((g['pct'] < 10).sum())}
    out['insider_cov'] = {'2007_2018': icov(M[M['y'].between('2007', '2018')]), '2019_2026': icov(M[M['y'].between('2019', '2026')])}
    out['insider_sample_ym_format'] = ih['data_ym'].iloc[0]
# 流動性（2015 起）：召開公告可得日前 60 個交易日的日均成交值
rows = []
for fp in sorted(glob.glob(os.path.join(ROOT, 'raw/tsd_extra/daily/*/*.parquet'))):
    x = pd.read_parquet(fp, columns=['date', 'code', 'market', 'amount'])
    rows.append(x[x['market'].isin(['twse', 'tpex']) & x['code'].str.match(r'^[1-9]\d{3}$')][['date', 'code', 'amount']])
k = pd.concat(rows); k['date'] = pd.to_datetime(k['date'].astype(str))
pv = k.pivot_table(index='date', columns='code', values='amount', aggfunc='first').sort_index().fillna(0)
v60 = pv.rolling(60, min_periods=40).mean()
L = E[(E['y'] >= '2016') & E['call_av'].notna()].copy()
vals = []
for s, a in zip(L['stock_id'], L['call_av']):
    if s in v60.columns:
        i = v60.index.searchsorted(a) - 1
        vals.append(v60[s].iloc[i] if i >= 0 else np.nan)
    else:
        vals.append(np.nan)
L['v60'] = vals
def lq(g):
    v = g['v60']
    return {'n': int(len(g)), 'v60_found': int(v.notna().sum()), 'v60_median_million': round(float(v.median()) / 1e6, 2),
            'ge_3000萬(COST_RULES 4.2 可交易下限)': int((v >= 3e7).sum()), 'ge_1000萬': int((v >= 1e7).sum()), 'ge_500萬': int((v >= 5e6).sum()), 'lt_200萬': int((v < 2e6).sum())}
out['liquidity_2016plus'] = {'2016_2018': lq(L[L['y'] <= '2018']), '2019_2026': lq(L[L['y'] >= '2019']),
                             'by_year_ge_3000萬': {y: int((g['v60'] >= 3e7).sum()) for y, g in L.groupby('y')}}
if 'insider_cov' in out:
    LL = L.merge(M[['stock_id', 'y', 'pct']], on=['stock_id', 'y'], how='left')
    T = LL[LL['v60'] >= 3e7]
    out['liquid_and_low_holding'] = {y: {'liquid': int(len(g)), 'liquid_with_pct': int(g['pct'].notna().sum()), 'liquid_pct_below_year_median': int((g['pct'] < g['pct'].median()).sum())} for y, g in T.groupby('y')}
E[['stock_id', 'y', 'market', 'date', 'call_av', 'n_call', 'n_revise', 'bc_start', 'bd_call_to_bc', 'prev3']].to_csv(os.path.join(HERE, 'event_calendar_proxy_COUNT_ONLY.csv'), index=False)
json.dump(out, open(os.path.join(HERE, 'inventory.json'), 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
