# COVERAGE_RECHECK：月營收涵蓋率獨立重算（D-292 ④，獨立複核研究員）

**結論：COVERAGE_D290.json 的月營收數字通過重算。**
- 2007～2026 每年的「全部公司月 有營收／掛牌」，分子與分母都逐位相符。
- 「後來下市（官方，上市）」也逐年逐位相符。
- 2018-10 的缺口確認存在：當月 1,012 筆，比前後月份少約 38%。前後月份的「中位數」，資料組取 1,623、本檔取 1,627.5，這是取法不同，結論相同。
- 不符的只有兩處，都不影響結論：
  - 上市、上櫃分欄的筆數在轉市場當月差 1～4 筆。
  - 資料組沒有寫明「終止當月算不算」，本檔試了兩種讀法，資料組的數字與「終止日晚於該月最後一天」那一種相符。

## 做法

- **沒有看 agents/data_ops/coverage_calc.py。** 只依 DATA_GAP_PLAN.md 6.1 與 6.4 第二節的文字自己寫程式，寫完才和 COVERAGE_D290.json 比對。程式碼附在文末。
- **時間：** 台北 2026-12-23 12:00～12:27 執行。
- **執行條件：** nice 19，峰值記憶體 1,730 MB，不連網。
- **只算筆數，** 沒有讀任何報酬欄。
- **讀的檔：**
  - raw/revenue_strategy/tw_revenue_ae3126d.csv.gz（NiklavsD 第三方檔，2005-01～2026-09）
  - raw/official/twse_openapi_delist/20261223/suspendListing.json（證交所終止上市清單）
  - 日 K：
    - 上市 2007～2014：raw/pre2015/asoul_twse_2007_2015H1.csv.gz
    - 上櫃 2007-07～2014：raw/ext_tpex_hist/tables/daily
    - 上市與上櫃 2015 起：raw/tsd_extra/daily
- 所有 raw 檔都只讀、不寫。上游 clone（raw/jb7k6295r7-bot_tw-stock-data）不需要讀，沒有碰。
- 禁讀路徑一律沒有開。runs.jsonl 沒有讀。

### 口徑（自己依文字實作的部分）

1. **公司月：**（營收月份, 代號）。代號限四碼、1～9 開頭的普通股代號。
2. **母體（V1，6.4 的寫法）：** 該月在日 K 至少有一列的代號。
   - 上市與上櫃同月都出現時（轉市場當月，共 94 列），只算一筆。
   - tsd_extra 從 2026-09 起多了 market＝emerging（興櫃）共 24,674 列，不屬上市櫃，排除。沒有排除時，2026 年的分母會多 363。
3. **有營收：** 營收檔有同一（月份, 代號）的列。營收檔沒有空值，也沒有重複鍵。
4. **後來下市（官方，上市）：** 當月屬上市母體，且清單中這個代號的終止日晚於該月。
   - 「晚於該月」有兩種讀法，兩種都算了：
     - 讀法 A：終止日晚於該月 1 日，也就是終止當月算在內。
     - 讀法 B：終止日晚於該月最後一天，也就是終止當月不算。
   - 清單共 267 家、267 個不同代號，終止日 2001-01-20～2026-12-21。
5. **另算 V2（6.1 的掛牌期間寫法）：** 母體改為每個代號從第一個交易月到最後一個交易月之間的每個月，包括中間整月沒有成交的月份。用來看「當月有列」和「掛牌期間」兩種寫法差多少。

## 逐年比對（2007～2026；2026 只到 09 月）

「後來下市」欄的分母是上市公司月，與資料組相同。

| 年 | 全部 有營收／掛牌（V1） | 後來下市（官方）讀法 B | 對 COVERAGE_D290 | 讀法 A（參考） | V2 掛牌期間口徑（參考） |
|---|---|---|---|---|---|
| 2007 | 11129/11376 = 97.8% | 771/931 = 82.8% | 逐位相符 | 771/936 = 82.4% | 11146/11393 = 97.8% |
| 2008 | 14535/14764 = 98.4% | 788/864 = 91.2% | 逐位相符 | 788/870 = 90.6% | 14641/14874 = 98.4% |
| 2009 | 14708/14913 = 98.6% | 745/878 = 84.9% | 逐位相符 | 745/878 = 84.9% | 14861/15078 = 98.6% |
| 2010 | 14685/15176 = 96.8% | 618/869 = 71.1% | 逐位相符 | 618/876 = 70.5% | 14856/15359 = 96.7% |
| 2011 | 15155/15739 = 96.3% | 559/807 = 69.3% | 逐位相符 | 559/807 = 69.3% | 15357/15961 = 96.2% |
| 2012 | 15634/16440 = 95.1% | 573/825 = 69.5% | 逐位相符 | 573/828 = 69.2% | 15888/16706 = 95.1% |
| 2013 | 14815/16899 = 87.7% | 12/815 = 1.5% | 逐位相符 | 12/818 = 1.5% | 15067/17175 = 87.7% |
| 2014 | 15284/17514 = 87.3% | 12/800 = 1.5% | 逐位相符 | 12/804 = 1.5% | 15545/17799 = 87.3% |
| 2015 | 16465/18766 = 87.7% | 12/797 = 1.5% | 逐位相符 | 12/799 = 1.5% | 16469/18790 = 87.6% |
| 2016 | 16978/19310 = 87.9% | 12/736 = 1.6% | 逐位相符 | 12/739 = 1.6% | 17000/19346 = 87.9% |
| 2017 | 17423/19714 = 88.4% | 12/669 = 1.8% | 逐位相符 | 12/673 = 1.8% | 17428/19742 = 88.3% |
| 2018 | 17369/20171 = 86.1% | 12/591 = 2.0% | 逐位相符 | 12/595 = 2.0% | 17380/20201 = 86.0% |
| 2019 | 18416/20535 = 89.7% | 12/495 = 2.4% | 逐位相符 | 12/500 = 2.4% | 18431/20566 = 89.6% |
| 2020 | 18712/20697 = 90.4% | 12/428 = 2.8% | 逐位相符 | 12/431 = 2.8% | 18721/20718 = 90.4% |
| 2021 | 19056/20920 = 91.1% | 12/316 = 3.8% | 逐位相符 | 12/319 = 3.8% | 19062/20947 = 91.0% |
| 2022 | 19465/21204 = 91.8% | 12/210 = 5.7% | 逐位相符 | 12/217 = 5.5% | 19478/21226 = 91.8% |
| 2023 | 19899/21531 = 92.4% | 12/147 = 8.2% | 逐位相符 | 12/148 = 8.1% | 19930/21562 = 92.4% |
| 2024 | 20521/22101 = 92.9% | 20/120 = 16.7% | 逐位相符 | 20/120 = 16.7% | 20531/22115 = 92.8% |
| 2025 | 21268/22848 = 93.1% | 24/94 = 25.5% | 逐位相符 | 24/96 = 25.0% | 21276/22857 = 93.1% |
| 2026 | 16533/17693 = 93.4% | 9/28 = 32.1% | 逐位相符 | 10/31 = 32.3% | 16535/17695 = 93.4% |

### 讀表

- **20 年全部逐位相符。** 「全部」欄與「後來下市（讀法 B）」欄的分子、分母，和 COVERAGE_D290.json 的 revenue_cover_by_year 完全一樣。
- **資料組用的是讀法 B（終止當月不算）。**
  - 這點 DATA_GAP_PLAN 6.4 的文字沒有寫清楚，建議補一句：「終止日晚於該月最後一天」。
  - 改用讀法 A，分母每年多 0～7 個公司月，比例最多差 0.6 個百分點（2008、2010）。結論不變。
- **6.1 的「掛牌期間」與 6.4 的「當月有列」不是同一個母體。** 資料組實際用「當月有列」。
  - 改用掛牌期間（V2），分母每年多 2～285 個公司月（2008～2014 較多，100～285），「全部」比例最多差 0.1 個百分點。
  - 下市公司涵蓋在 V2 讀法 A 下與 V1 讀法 A 幾乎相同（例如 2018：12/602 對 12/595）。
  - 建議 6.1 寫明採用「當月有列」，或注明兩者的差距小到可以忽略。
- **2013 年的結構斷點確認：**
  - 官方清單中 2013-01-01 以後終止的上市公司共 102 家，其中四碼普通股代號 85 家。
  - 這 85 家裡，只有 2314、6423 在 2013 以後有營收；21 家完全不在營收檔內；其餘最後一筆營收都在 2012-12 或更早。
  - 與 COVERAGE_D290 的 revenue_last_month_of_twse_delisted_after_2012 對照：85 家逐家相符，84 家的「最後營收月」逐家相同。
  - 3080 在本機上市日 K 裡沒有任何列：上櫃日 K 只到 2008-05，Asoul 上市檔沒有它。所以它不在本檔的上市母體，但在資料組的 85 家名單裡。它的最後營收月 2009-11 與資料組相同。這不影響逐年數字。

## 不符的地方與原因

1. **上市、上櫃分欄差 1～4 筆（總數相同）。**
   - 本檔讓轉市場當月優先算上市時，2007～2014 與 2018 年和資料組相符；優先算上櫃時，2007、2012～2013、2015～2025 年相符。
   - 2026 年兩種都不符，各差 1 筆。
   - 推斷資料組的分欄是依資料來源的讀入順序決定，不是固定規則。這點沒有讀程式證實。
   - 只影響「上市」「上櫃」兩欄的第一位小數，不影響「全部」與「後來下市」。
2. **2018-10 缺口的「前後中位數」取法。**
   - 資料組記 [1012, 1623]。本檔算出：
     - 2018-10 當月，四碼代號 1,012 筆（相符）；全部代號 1,013 筆。
     - 前後各 1、3、6、12 個月的中位數都是 1,627.5。前後月數量大致對稱遞增，所以中間兩個值永遠是 1,623 和 1,632。
   - 資料組的 1,623 和「前後各 3 個月加上當月共 7 個月的中位數」一致。這是推斷，沒有讀程式證實。
   - 缺口幅度：本檔 −37.8%，資料組 −37.6%。兩者都是「約 38%」，結論相同。

## 2018-10 缺口的補充

- **缺口幾乎全在上櫃。**

  | 月 | 營收檔上市筆數 | 營收檔上櫃筆數 |
  |---|---|---|
  | 2018-09 | 885 | 739 |
  | 2018-10 | 887 | 126 |
  | 2018-11 | 889 | 744 |

- **掛牌卻沒有營收的公司月：** 2018-09 為 187/1,687，2018-10 為 740/1,686，2018-11 為 181/1,694。
- 推斷是第三方檔在 2018-10 少收了上櫃彙總表的大部分，原因沒有查。
- 對 SURGE 的影響要另外評估：用到 2018-10 營收的訊號月份，上櫃股票約八成沒有營收（營收筆數 126，前後月約 740）。這點不在本次範圍，交資料組或 MON。
- 前後月份每月 1,596～1,659 筆，平穩遞增；2017-10～2019-10 之間只有 2018-10 這一個月異常。

## 附：程式（scratchpad 版，sha256 前 16 碼 419101aeb82a46d7）

用法：`nice -n 19 python3 -I -B recheck.py <research>/raw out.json`。

本文中的 85 家逐家核對、3080 的查證，是另外三段一次性的命令列檢查，沒有收進這支程式。

```python
"""獨立重算月營收涵蓋（不參考 agents/data_ops/coverage_calc.py）。只算筆數比率。
用法：python3 -I -B recheck.py <raw 目錄> <輸出 json>
"""
import sys, os, json, glob
import pandas as pd

RAW, OUT = sys.argv[1], sys.argv[2]

def ok_code(s):
    return s.str.fullmatch(r'[1-9]\d{3}')

# ---- 日 K：只取 (月, 代號, 市場) ----
parts = []
a = pd.read_csv(os.path.join(RAW, 'pre2015/asoul_twse_2007_2015H1.csv.gz'),
                usecols=['date', 'code'], dtype={'code': str})
a = a[a['date'] < '2015-01-01']
a['mkt'] = 'sii'
parts.append(a)
for f in sorted(glob.glob(os.path.join(RAW, 'ext_tpex_hist/tables/daily/*/*.parquet'))):
    o = pd.read_parquet(f, columns=['date', 'code'])
    o = o[o['date'].astype(str) < '2015-01-01']
    o['mkt'] = 'otc'
    parts.append(o)
for f in sorted(glob.glob(os.path.join(RAW, 'tsd_extra/daily/*/*.parquet'))):
    t = pd.read_parquet(f, columns=['date', 'code', 'market'])
    t['mkt'] = t['market'].map({'twse': 'sii', 'tpex': 'otc'})
    parts.append(t[['date', 'code', 'mkt']])
k = pd.concat(parts, ignore_index=True)
n_emerging = int(k['mkt'].isna().sum())
k = k[k['mkt'].notna()]  # 興櫃（2026-09 起 tsd 出現 emerging）不屬上市櫃母體
k['date'] = k['date'].astype(str)
k['code'] = k['code'].astype(str)
k = k[ok_code(k['code'])]
k['m'] = k['date'].str[:7]
first_last = k.groupby(['code', 'mkt'])['m'].agg(['min', 'max'])
km = k[['m', 'code', 'mkt']].drop_duplicates()
del k
km = km[km['m'] <= '2026-09']  # 營收檔到 2026-09
# 同月同代號兩市場（轉市場當月）：記一筆，市場取上市優先，另計次數
dup_both = int(km.duplicated(['m', 'code'], keep=False).sum())
km_otcfirst = km.sort_values('mkt').drop_duplicates(['m', 'code'])
km = km.sort_values('mkt', ascending=False).drop_duplicates(['m', 'code'])  # 'sii' > 'otc'

# ---- 營收 ----
r = pd.read_csv(os.path.join(RAW, 'revenue_strategy/tw_revenue_ae3126d.csv.gz'),
                dtype={'code': str})
r['m'] = r['month'].astype(str).str[:7]
rset = set(zip(r['m'], r['code']))

# ---- 官方終止上市清單 ----
dl = json.load(open(os.path.join(RAW, 'official/twse_openapi_delist/20261223/suspendListing.json'), encoding='utf-8'))
def roc(s):
    y, mo, d = s.split('/')
    return f'{int(y)+1911:04d}-{mo}-{d}'
dld = {}
for e in dl:
    dld.setdefault(e['Code'], []).append(roc(e['DelistingDate']))

def later_delisted(code, m, rule):
    ds = dld.get(code)
    if not ds:
        return False
    # rule A：終止日 > 該月第一天；rule B：終止日 > 該月最後一天（下月第一天以後）
    ref = m + '-01' if rule == 'A' else (pd.Period(m, 'M') + 1).strftime('%Y-%m-01')
    return any(d > ref if rule == 'A' else d >= ref for d in ds)

km['has_rev'] = [(m, c) in rset for m, c in zip(km['m'], km['code'])]
km['y'] = km['m'].str[:4]
km['dlA'] = [later_delisted(c, m, 'A') for c, m in zip(km['code'], km['m'])]
km['dlB'] = [later_delisted(c, m, 'B') for c, m in zip(km['code'], km['m'])]

res = {'note': '版本 V1：母體＝當月日K有≥1列的四碼普通股（1-9開頭）', 'both_market_same_month_rows': dup_both, 'by_year': {}}
for y, g in km.groupby('y'):
    if y < '2007':
        continue
    row = {'all': [int(g.has_rev.sum()), len(g)]}
    for mk in ('sii', 'otc'):
        h = g[g.mkt == mk]
        row[mk] = [int(h.has_rev.sum()), len(h)]
    s = g[g.mkt == 'sii']
    for rule in ('A', 'B'):
        h = s[s['dl' + rule]]
        row['later_delisted_sii_' + rule] = [int(h.has_rev.sum()), len(h)]
    res['by_year'][y] = row

# ---- 版本 V2：6.1 掛牌期間口徑（首月到末月連續，官方下市者末月取 min(末交易月, 終止月)）----
rows = []
for (code, mk), fl in first_last.iterrows():
    lo, hi = fl['min'], min(fl['max'], '2026-09')
    if lo > hi:
        continue
    for p in pd.period_range(lo, hi, freq='M'):
        rows.append((p.strftime('%Y-%m'), code, mk))
sp = pd.DataFrame(rows, columns=['m', 'code', 'mkt'])
sp = sp.sort_values('mkt', ascending=False).drop_duplicates(['m', 'code'])
sp = sp[sp.m >= '2007-01']
sp['has_rev'] = [(m, c) in rset for m, c in zip(sp['m'], sp['code'])]
sp['y'] = sp['m'].str[:4]
sp['dlA'] = [later_delisted(c, m, 'A') for c, m in zip(sp['code'], sp['m'])]
res['by_year_span'] = {}
for y, g in sp.groupby('y'):
    s = g[(g.mkt == 'sii') & g.dlA]
    res['by_year_span'][y] = {'all': [int(g.has_rev.sum()), len(g)],
                              'later_delisted_sii_A': [int(s.has_rev.sum()), len(s)]}

# ---- 2018-10 缺口 ----
cnt_all = r.groupby('m').size()
r4 = r[ok_code(r['code'])]
cnt4 = r4.groupby('m').size()
months = [p.strftime('%Y-%m') for p in pd.period_range('2017-10', '2019-10', freq='M')]
res['rev_rows_by_month'] = {m: [int(cnt_all.get(m, 0)), int(cnt4.get(m, 0))] for m in months}
def med(series, m, w):
    p = pd.Period(m, 'M')
    vals = [int(series.get((p + i).strftime('%Y-%m'), 0)) for i in list(range(-w, 0)) + list(range(1, w + 1))]
    return float(pd.Series(vals).median())
res['gap_2018_10'] = {f'w{w}': {'all': [int(cnt_all['2018-10']), med(cnt_all, '2018-10', w)],
                                 'four_digit': [int(cnt4['2018-10']), med(cnt4, '2018-10', w)]} for w in (1, 3, 6, 12)}
# 2018-10 按市場
res['gap_2018_10_by_market'] = {m: r[r.m == m].market.value_counts().to_dict() for m in ('2018-09', '2018-10', '2018-11')}
# 每月掛牌但無營收（2018-10 的母體缺口）
g = km[km.m.isin(['2018-09', '2018-10', '2018-11'])]
res['listed_no_rev_2018_09_11'] = {m: [int((~h.has_rev).sum()), len(h)] for m, h in g.groupby('m')}
res['delist_entries'] = len(dl)
res['n_emerging_rows_dropped'] = n_emerging
km_otcfirst['y'] = km_otcfirst['m'].str[:4]
res['split_otc_first'] = {y: {mk: int((g.mkt == mk).sum()) for mk in ('sii', 'otc')} for y, g in km_otcfirst.groupby('y') if y >= '2007'}
import resource
res['peak_rss_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
json.dump(res, open(OUT, 'w'), ensure_ascii=False, indent=1)
print('ok')
```
