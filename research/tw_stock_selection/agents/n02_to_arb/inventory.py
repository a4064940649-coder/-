# N02 TO-ARB 可行性關卡（零試驗）：只盤點欄位、計數、成交值與股價水準；不算任何報酬、價差、勝率。
# 用法：python3 -I -B agents/n02_to_arb/inventory.py   （只讀；輸出 inventory.json）
import glob, json, os, re
import pandas as pd
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))
out = {}
d = pd.read_csv(os.path.join(ROOT, 'raw/ext_events/events/ev_takeover.csv.gz'), dtype=str)
out['ev_takeover'] = {'rows': int(len(d)), 'columns': d.columns.tolist(), 'date_min': d['date'].min(), 'date_max': d['date'].max(),
                      'class': d['class'].value_counts().to_dict(), 'category': d['category'].value_counts().to_dict(),
                      'market': d['market'].value_counts().to_dict()}
e = d[d['class'] == 'E1'].copy()
m = e[e['followup'] == '0'].copy(); f = e[e['followup'] == '1'].copy()
m['y'] = m['date'].str[:4]
strip = lambda s: re.sub(r'\s+', '', s)
m['s'] = m['subject'].map(strip); f['s'] = f['subject'].map(strip)
PRICE = re.compile(r'(每股|價格|對價)[^。]{0,12}?\d+(\.\d+)?元|\d+(\.\d+)?元')
PERIOD = re.compile(r'(收購期間|期間)[^。]{0,20}?\d+年\d+月\d+日|\d+/\d+/\d+[~～至-]')
out['E1_main'] = {
    'n': int(len(m)), 'codes': int(m['stock_id'].nunique()), 'market': m['market'].value_counts().to_dict(),
    'date_min': m['date'].min(), 'date_max': m['date'].max(),
    'by_year': m.groupby('y').size().to_dict(),
    'outcome': m['outcome'].fillna('blank').value_counts().to_dict(),
    'outcome_blank_by_year': m[m['outcome'].isna()].groupby('y').size().to_dict(),
    'acq_date_nonnull': int(m['acq_date'].notna().sum()),
    'first12m': m['first12m'].value_counts().to_dict(),
    'subject_has_price_like': int(m['s'].map(lambda s: bool(PRICE.search(s))).sum()),
    'subject_has_period_like': int(m['s'].map(lambda s: bool(PERIOD.search(s))).sum()),
    'subject_kw_cash(現金)': int(m['s'].str.contains('現金').sum()),
    'subject_kw_swap(換股|股份轉換|股份交換|以股)': int(m['s'].str.contains('換股|股份轉換|股份交換|以股').sum()),
    'subject_kw_common(普通股)': int(m['s'].str.contains('普通股').sum()),
    'subject_kw_pref_or_other(特別股|存託憑證|公司債)': int(m['s'].str.contains('特別股|存託憑證|公司債').sum()),
}
fk = {'條件成就': '條件成就|條件已成就|條件均已成就|已達最低', '期間屆滿': '屆滿', '延長': '延長', '對價匯入／交割': '匯入|交割|撥付',
      '更正／更新／修正': '更正|更新|修正|補充', '審議委員會／回應說明': '審議委員會|相關事宜說明|會議結果|回應',
      '失敗／撤回／停止／未成就': '未達|未成就|撤回|撤銷|停止|終止|未通過|不予|未獲', '提高價格／變更條件': '提高|調高|變更'}
out['E1_followup'] = {'n': int(len(f)), 'by_keyword(可重複)': {k: int(f['s'].str.contains(v).sum()) for k, v in fk.items()},
                      'subject_has_price_like': int(f['s'].map(lambda s: bool(PRICE.search(s))).sum())}
out['E1_followup']['price_like_subjects'] = f[f['s'].map(lambda s: bool(PRICE.search(s)))][['date', 'stock_id', 'subject']].to_dict('records')[:10]
out['E1_main']['price_like_subjects'] = m[m['s'].map(lambda s: bool(PRICE.search(s)))][['date', 'stock_id', 'subject']].to_dict('records')[:10]

# 全部重大訊息主旨中含「公開收購」者（含收購方、未上市櫃被收購方）
ns = []
for fp in sorted(glob.glob(os.path.join(ROOT, 'raw/ext_events/news_subjects/news_*.csv.gz'))):
    x = pd.read_csv(fp, dtype=str, usecols=['stock_id', 'date', 'market', 'name', 'subject', 'avail_date'])
    x = x[x['subject'].fillna('').map(strip).str.contains('公開收購')]
    ns.append(x)
ns = pd.concat(ns); ns['s'] = ns['subject'].map(strip); ns['y'] = ns['date'].str[:4]
out['news_subjects_tender'] = {
    'rows': int(len(ns)), 'date_min': ns['date'].min(), 'date_max': ns['date'].max(), 'market': ns['market'].value_counts().to_dict(),
    'by_year': ns.groupby('y').size().to_dict(),
    'has_price_like': int(ns['s'].map(lambda s: bool(PRICE.search(s))).sum()),
    'kw_cash(現金)': int(ns['s'].str.contains('現金').sum()),
    'kw_swap(換股|股份轉換|股份交換)': int(ns['s'].str.contains('換股|股份轉換|股份交換').sum()),
    'kw_extend(延長)': int(ns['s'].str.contains('延長').sum()),
    'kw_cond(條件成就|已達最低)': int(ns['s'].str.contains('條件.{0,3}成就|已達最低').sum()),
    'kw_fail(未達最低|未成就|撤回|停止公開收購|不予核准|未獲)': int(ns['s'].str.contains('未達最低|未成就|撤回|停止公開收購|不予核准|未獲').sum()),
    'kw_price_raise(提高|調高)': int(ns['s'].str.contains('提高|調高').sum()),
    'kw_escrow(匯入)': int(ns['s'].str.contains('匯入').sum()),
    'kw_foreign_target(日本|美國|海外|香港|新加坡|株式)': int(ns['s'].str.contains('日本|美國|海外|香港|新加坡|株式').sum()),
}
out['news_subjects_tender']['price_like_examples'] = ns[ns['s'].map(lambda s: bool(PRICE.search(s)))][['date', 'stock_id', 'subject']].to_dict('records')[:12]
out['news_subjects_tender']['fail_examples'] = ns[ns['s'].str.contains('未達最低|未成就|撤回|停止公開收購|不予核准|未獲')][['date', 'stock_id', 'subject']].to_dict('records')[:25]

# NEW-05 第一階段已建的案件表（146 案；2008～2026 可交易的被收購上市櫃股）——只取筆數與成交值欄，不讀其報酬結果
c = pd.read_csv(os.path.join(ROOT, 'agents/new05/phase1_cases.csv'), dtype={'stock_id': str})
c['y'] = c['entry_date'].astype(str).str[:4]
thr = [1e6, 2e6, 5e6, 1e7, 2e7, 5e7]
def liq(x):
    return {'n': int(len(x)), 'tv20_post_median_million': round(float(x['tv20_post'].median()) / 1e6, 2),
            'tv20_post_p25_million': round(float(x['tv20_post'].quantile(.25)) / 1e6, 2),
            'tv20_post_p10_million': round(float(x['tv20_post'].quantile(.10)) / 1e6, 2),
            'tv20_pre_median_million': round(float(x['tv20_pre'].median()) / 1e6, 2),
            'n_tv20_post_ge': {str(int(t / 1e4)) + '萬': int((x['tv20_post'] >= t).sum()) for t in thr}}
out['new05_cases'] = {'all': liq(c), '2008_2018': liq(c[c['y'] <= '2018']), '2019_2026': liq(c[c['y'] >= '2019']),
                      'by_year': c.groupby('y').size().to_dict(), 'mkt': c['mkt'].value_counts().to_dict(),
                      'has_COND': int((c['n_COND'] > 0).sum()), 'has_END': int((c['n_END'] > 0).sum()), 'has_FAIL': int((c['n_FAIL'] > 0).sum()),
                      'has_EXT': int((c['n_EXT'] > 0).sum()), 'has_any_end_signal': int(((c['n_COND'] > 0) | (c['n_END'] > 0) | (c['n_FAIL'] > 0)).sum()),
                      'price_in_subject': int(c['price_in_subject'].sum()),
                      'buyable_day0': int((c['k_first_buyable'] == 0).sum()), 'buyable_day1_4': int(c['k_first_buyable'].between(1, 4).sum()),
                      'not_buyable_in_10': int(c['k_first_buyable'].isna().sum())}
# 公告到期間屆滿公告的日曆天數（只看日期）
dd = (pd.to_datetime(c['first_END']) - pd.to_datetime(c['ev_avail'])).dt.days.dropna()
out['new05_cases']['days_avail_to_END'] = {'n': int(len(dd)), 'median': float(dd.median()), 'p25': float(dd.quantile(.25)), 'p75': float(dd.quantile(.75)), 'max': float(dd.max())}
# 小帳戶可成交性：每筆 7 萬與 10 萬；單筆不超過日成交值 5%（COST_RULES 4.1）→ 需要日均成交值 ≥ 140 萬／200 萬
for amt in (70000, 100000):
    need = amt / 0.05
    out['new05_cases'][f'n_tv20_post_ge_need_for_{amt}'] = {'need_daily_value': need, 'all': int((c['tv20_post'] >= need).sum()),
                                                            '2019_2026': int((c[c['y'] >= '2019']['tv20_post'] >= need).sum()), 'of_2019_2026': int((c['y'] >= '2019').sum())}
# 2015 起案件：進場日收盤價水準（判斷一張是否超過每筆預算；2020-10-26 起有盤中零股）
px = {}
need_months = sorted(set(c[c['y'] >= '2015']['entry_date'].astype(str).str[:7]))
rows = []
for ym in need_months:
    fp = os.path.join(ROOT, 'raw/tsd_extra/daily', ym[:4], ym + '.parquet')
    if os.path.exists(fp):
        x = pd.read_parquet(fp, columns=['date', 'code', 'close', 'amount']); x['date'] = x['date'].astype(str)
        rows.append(x[x['code'].isin(set(c['stock_id']))])
k = pd.concat(rows)
cc = c[c['y'] >= '2015'].merge(k, left_on=['stock_id', 'entry_date'], right_on=['code', 'date'], how='left')
out['price_level_2015plus'] = {'n_cases': int(len(cc)), 'close_found': int(cc['close'].notna().sum()),
                               'close_median': float(cc['close'].median()),
                               'one_lot_le_70k(close<=70)': int((cc['close'] <= 70).sum()), 'one_lot_le_100k(close<=100)': int((cc['close'] <= 100).sum()),
                               'one_lot_gt_100k': int((cc['close'] > 100).sum()),
                               'entry_on_or_after_2020-10-26(盤中零股上路)': int((cc['entry_date'].astype(str) >= '2020-10-26').sum())}
# 上游原表是否在磁碟、與 ev_takeover 是否同筆數
up = os.path.join(ROOT, 'raw/ext_ownership/upstream_tsd/data/meta/takeover_events/takeover_events.csv.gz')
out['upstream_takeover_events_on_disk'] = os.path.exists(up)
if os.path.exists(up):
    u = pd.read_csv(up, dtype=str); out['upstream_takeover_events'] = {'rows': int(len(u)), 'columns': u.columns.tolist()}
json.dump(out, open(os.path.join(HERE, 'inventory.json'), 'w'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
