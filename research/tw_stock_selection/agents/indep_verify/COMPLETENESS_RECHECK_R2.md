# COMPLETENESS_RECHECK_R2：上市除權息涵蓋第二次獨立重算（D-313 條件 ①；獨立複核研究員）

- 受核：agents/mon_gov07c/DATA_COMPLETENESS_REPORT_DRAFT.md 2.3，以及 MON_DATAVER_DIV.txt 的 F2、F3（commit d25e08ad）。
- 執行：台北 2026-12-23 20:38～20:50，nice 19，峰值記憶體 792 MB，避開 21:25～21:45 與 08:00～08:50。
- 沒有看 cov_div_main.py、cov_div_bound.py。只照 2.3「算法」七點的文字，另寫 r2.py（scratchpad，sha256 前 16 碼 0fb7a32d8b091785）。
- 只算筆數與價差是否吻合，不算任何報酬。禁讀路徑沒有開，runs.jsonl 沒有讀。

## 結論：**條件 ① 成立。**

1. **主要算法與休市順延版逐年逐位相符。** 2008～2013 與對照年 2014，分子、分母都和 MON 相同。
2. **最保守下界：** 2008、2009 年與 MON 相同；2010～2014 年我的分母多 1～12。原因是 2.3 沒寫要扣減資日，我沒有扣，所以我的下界比 MON 更保守（見二之 3）。
   - 兩種下界每年都 ≥ 80%，最低都是 2009 年的 87.5%。
3. **涵蓋定義合理，沒有循環論證。**
   - 分母取自日 K 報價表（漲跌價差欄），不是取自除權息表，兩張表是分開的。
   - 偵測器對已知事件的召回率 97.8%～99.5%。抓不到的全部是「收盤剛好等於前收」，沒有一筆是「價差與漲跌一致」。
   - 抓到的日子在休市順延後，2005～2014 年全部都能由除權息表解釋，精確度 100%。
   - 仍有兩個盲點，見二之 2：同一公司同年第二次漏件、完全沒有日 K 的公司。前者只會使下界偏高一點，影響很小；後者在本題股池以外。
4. **R1 我得到 42～65% 的原因，確實就是漏了「前一個市場交易日有成交」這一項。**
   - 拿掉這一項，2008～2013 多出 2,891 個日子，沒有一個在除權息表內。與 MON 相同。
   - 我 R1 說的「非事件 X 日」，就是「前一日沒有成交、所以漲跌價差記 0」的日子。
   - 撤回 R1 中「MON 數字無法重現」的保留。
5. **MON 新增的三項揭露：**
   - 137 筆現金增資：逐位相符。
   - 12 筆休市順延未還原：2008～2013 的 3 筆相符；2004 年有出入，不影響本題。
   - 132 筆疑似復牌跳價：我得 123 筆，往上跳的 82 筆相同；計數差在停牌日數的算法，見三之 3。

## 一、逐年對照（2008～2013，2014 為對照年）

| 年 | 主要算法 | 休市順延後 | 最保守下界（本檔：不扣減資日） | MON（主；順延；下界） | 偵測器召回（官方事件中被第 5 項抓到） |
|---|---|---|---|---|---|
| 2008 | 577／590＝97.8% | 590／590＝100.0% | 577／633＝91.2%（分母加 43 家） | 577／590＝97.8%；100%；91.2% | 590／593＝99.5% |
| 2009 | 481／487＝98.8% | 487／487＝100.0% | 481／550＝87.5%（分母加 63 家） | 481／487＝98.8%；100%；87.5% | 487／494＝98.6% |
| 2010 | 585／585＝100.0% | 585／585＝100.0% | 585／624＝93.8%（分母加 39 家） | 585／585＝100%；100%；93.9% | 585／592＝98.8% |
| 2011 | 677／677＝100.0% | 677／677＝100.0% | 677／713＝95.0%（分母加 36 家） | 677／677＝100%；100%；96.2% | 677／682＝99.3% |
| 2012 | 598／615＝97.2% | 615／615＝100.0% | 598／660＝90.6%（分母加 45 家） | 598／615＝97.2%；100%；92.1% | 615／622＝98.9% |
| 2013 | 627／632＝99.2% | 632／632＝100.0% | 627／672＝93.3%（分母加 40 家） | 627／632＝99.2%；100%；95.0% | 632／646＝97.8% |
| 2014 | 675／685＝98.5% | 685／685＝100.0% | 675／717＝94.1%（分母加 32 家） | 675／685＝98.5%；100%；95.5% | 685／691＝99.1% |

- 2004～2007（P 段暖機，參考）：
  - 主要算法：94.6、96.8、100、100%；
  - 順延：97.2、100、100、100%；
  - 下界：87.9、88.4、90.3、92.0%。
  - 與 MON 全部相同。
- 2014 年用現用檔（twt49u）算主要算法：675／685，與官方原檔相同。
- 主要算法的漏件日：2008-07-29（10）、2008-09-30（3）、2009-08-10（6）、2012-08-03（17）、2013-08-22（5）、2014-07-24（10）。順延以後全部補上。
- 官方表中原定日不是市場交易日的事件：2008 年 14、2009 年 6、2012 年 17、2013 年 5、2014 年 11；2010、2011 年 0。

## 二、這個涵蓋定義合不合理

### 二之 1　有沒有循環論證：沒有

- 分母是「前一個市場交易日有成交、收盤 ≠ 前收、而且漲跌價差 ≠ 收盤 − 前收（差 > 0.005 元）」的日子，完全由日 K 報價表決定。
- 分子是這些日子中，除權息表有同日同代號的。
- 兩者同出證交所，算單一來源，2.3 也這樣寫了。但分母並沒有用到除權息表，所以不是用 A 證明 A。
- 這個分母能代表除權息母體，因為有兩個方向的檢驗：
  - **召回：** 官方事件順延後、當日與前一日都有成交者，被第 5 項條件抓到的比例是 97.8%～99.5%（上表最右欄）。
    - 2005～2014 年抓不到的 68 筆，全部是「收盤剛好等於前收」，沒有一筆是「價差與漲跌一致」。
    - 也就是說，只要價格有變動，除權息日一定會出現價差不一致；這正是交易所在除權息日把漲跌價差記 0 的慣例。
  - **精確：** 2005～2014 年，偵測到的日子在休市順延後，全部能由除權息表解釋（順延欄全部 100%）。2004 年剩 14 筆。
    - 所以分母沒有混入其他事件。減資與面額變更另有表，已先扣掉。
- 結論：主要算法量的是「交易所在日 K 上留下除權息痕跡的日子」中，除權息表收錄的比例。前提成立，定義合理。

### 二之 2　抓不到的部分，以及下界夠不夠保守

主要算法看不到四類：

| 類別 | 影響 | 處理 |
|---|---|---|
| (a) 收盤 = 前收的事件日 | 約 1～2%（召回欄） | 表內的這類事件不影響分子；表外若有同類漏件，量級也只在 1～2% 的再一小部分，可忽略 |
| (b) 前一日沒成交的事件日 | 主要風險 | 下界：當年有「前一日沒成交、今日價格有變動」的日子、而且當年表內沒有任何事件的公司，每家視為漏一次，加進分母 |
| (c) 同一公司同年漏第二次 | 下界沒涵蓋 | 台股多數公司一年一次除權息，權與息通常同日（權息類）。分開兩天的情形少，影響小 |
| (d) 完全沒有日 K 的公司 | 不在本題股池（股池要有日 K），對回測沒有影響 | 揭露即可 |

- **下界夠不夠保守：**
  - (b) 的假設是「每家有前一日無成交而價格變動的公司，都漏了一次除權息」。實際上這些公司多半只是成交稀少，並非真的漏件，所以這個假設對分母是寬估，方向保守。
  - 沒涵蓋的 (c)、(d)，前者量小，後者與股池無關。
  - 我認為就「每年都 ≥ 80%」這個判斷而言，夠保守。
  - 即使把 (c) 也算進去，例如再假設 (b) 那群公司裡有一成漏兩次，2009 年下界也只會從 87.5% 降到約 86.5%，仍然 ≥ 80%。這是示意計算，不是估計。
- **下界與 MON 的差：**
  - 2.3 寫「前一日沒成交、今日價格有變動，而當年官方表沒有它的事件」。我照字面做，沒有扣減資或面額變更日。
  - 2011 年起有減資表，所以我多算了因減資而價格變動的公司：2010 年起差 1～12 家。
  - 我的下界比 MON 低 0.1～1.7 點：2011 年 95.0 對 96.2、2012 年 90.6 對 92.1、2013 年 93.3 對 95.0、2014 年 94.1 對 95.5。
  - 建議 2.3 寫明下界有沒有扣減資日。兩種版本每年都 ≥ 80%。

### 二之 3　每年都 ≥ 80% 嗎

- 是。三種算法、兩種下界版本，2008～2013 每年都 ≥ 80%。最低是 2009 年下界 87.5%（兩版相同），離門檻 7.5 點。
- 照 3.2b，單一來源且整體涵蓋 ≥ 80%，評「有保留」。官方除權息原檔 2008～2013 每年評「有保留」，我這邊同意。

## 三、MON 新增揭露的核對

1. **137 筆現金增資（MON_DATAVER_DIV F3）：逐位相符。**
   - 2008～2013 四碼事件 3,633 筆；ex_div_ref 與 ref_price 相對差 > 1% 的 137 筆，其中「權」120 筆、「權息」17 筆；中位差 2.02%；> 3% 的 35 筆。
2. **12 筆休市順延未還原：2008～2013 部分相符，2004 部分不同。**
   - 判定：順延到下一個市場交易日後，當日漲跌價差仍記 0。
   - 2008～2013：2008-09-30 的 1519、2009-08-10 的 1229、2012-08-03 的 6702，3 筆與 MON 相同。
   - 2004-08-26：我只得 3003 一筆。MON 列 1308、1531、2376、2884、3003 五筆。差異原因未查，可能是 2004-08-24、25 兩個休市日的順延處理不同。不影響開發窗。
   - 2015 年以後的 4 筆（2023、2024 年）不在本次重算範圍，沒有核。
   - 另外：官方表 2004-02-11 以前的事件順延到日 K 第一日（2004-02-11）會造成假象，不能算進這份名單。我的程式有這個假象，已在判讀時排除。
3. **132 筆疑似復牌跳價（2008～2010）：我得 123 筆，往上跳的 82 筆相同。**
   - 條件：前一筆成交距今至少隔 5 個市場交易日、|收盤 / 前收 − 1| > 10.5%、漲跌價差記 0。
   - 逐年：我 54、43、26 筆，MON 60、46、26 筆；往上跳的我 27、30、25 筆，合計 82，與 MON 相同。
   - 同一條件在 2011～2014 年：我 85 筆，其中 70 筆在減資表內；MON 88 筆、70 筆。在表內的筆數相同。
   - 差在往下跳的 9 筆，應是「停牌 5 個交易日」的計法不同，例如算不算當日、用市場交易日還是曆日。2.3 沒寫細節，建議補上。
   - 這是揭露項，計數差不影響評等。
   - 我同意 MON 的判讀：這些可能多是減資，但不能逐筆確認，不得據以補資料。

## 四、對 R1 的更正

- R1（COMPLETENESS_RECHECK.md）的〇之 2 與一之 2、一之 3 說「MON 反推法照字面做不出來」。原因是 MON 第一版漏寫了「前一個市場交易日有成交」這一項。補上以後完全重現，R1 的這項保留撤回。
- R1 推測的「非事件 X 日」，就是前一日沒有成交、漲跌價差因此記 0 的日子。
- R1 四之「放行條件 1」現在成立。條件 2（2008～2010 上市減資沒有來源，要揭露）、條件 3（2003 暖機年資料不足的處理）仍待總監與文件處理，但不屬於條件 ①。
- R1 的 PERIODS 暫定值不變：開發窗 2008-01-02～2018-12-28、保留窗 2018-12-28～2026-10-22、P 段 2006-01～2007-12、情況 B。

## 附：程式

scratchpad 版 r2.py，sha256 前 16 碼 0fb7a32d8b091785。

用法：`nice -n 19 python3 -I -B r2.py <research> out.json`。

二之 2 的「再假設一成漏兩次」示意計算，是另外的一次性計算，不在 r2.py 內。

```python
"""除權息涵蓋 R2：只照 DATA_COMPLETENESS_REPORT_DRAFT.md 2.3（commit d25e08ad）文字重做。只算筆數與價差。
python3 -I -B r2.py <research> <out.json>"""
import sys, glob, json, resource
import pandas as pd, numpy as np
RS, OUT = sys.argv[1], sys.argv[2]
B = RS + '/raw/tsd_extra_new/7e6e6ed4'
YRS = range(2004, 2015)
# 1. 日 K：2004～2014 官方早期日 K，只取上市；收盤 > 0
d = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'market', 'close', 'change'])
               for f in sorted(glob.glob(B + '/daily_early/*/*.parquet'))])
d = d[(d.market == 'twse') & (d.close > 0)].copy()
d['date'] = d.date.astype(str)
# 2. 市場交易日：檔內任何一檔有成交（含非四碼）
mdays = sorted(d.date.unique()); midx = {x: i for i, x in enumerate(mdays)}
d = d[d.code.str.fullmatch(r'[1-9]\d{3}')].sort_values(['code', 'date']).copy()
d['i'] = d.date.map(midx)
d['prev'] = d.groupby('code').close.shift(1)           # 3. 上一筆有成交的收盤
d['previ'] = d.groupby('code').i.shift(1)
d['prevday_traded'] = d.previ == d.i - 1              # 4. 前一個市場交易日有成交
d['dp'] = d.close - d.prev
d['mis'] = (d.change - d.dp).abs() > 0.005
d['moved'] = d.dp.abs() > 1e-6
# 事件表
rd_ = lambda pat: pd.concat([pd.read_csv(f, dtype=str) for f in sorted(glob.glob(B + pat))])
ex = rd_('/events_raw/first/early/exright/*.csv.gz'); ex = ex[ex.stock_id.str.fullmatch(r'[1-9]\d{3}')]
red = pd.concat([rd_('/events_raw/first/early/reduce/*.csv.gz'), rd_('/events_raw/first/universe/reduce/*.csv.gz'), rd_('/events_raw/first/universe/parvalue/*.csv.gz')])
EX = set(zip(ex.date, ex.stock_id)); RD = set(zip(red.date, red.stock_id))
# 休市順延：事件日不是市場交易日 → 移到下一個市場交易日
def shift(x):
    if x in midx: return x
    j = np.searchsorted(mdays, x); return mdays[j] if j < len(mdays) else x
ex['date2'] = ex.date.map(shift)
EX2 = set(zip(ex.date2, ex.stock_id))
nshift = int((ex.date != ex.date2).sum())
cur = pd.concat([pd.read_csv(f, dtype=str) for f in sorted(glob.glob(RS + '/raw/twt49u/twse-exright/2014/*.csv.gz'))])
CUR = set(zip(cur.date, cur.code))
res = {'shifted_events_total': nshift, 'years': {}}
for y in YRS:
    ys = str(y); g = d[d.date.str[:4] == ys]
    cand = g[g.prevday_traded & g.moved & g.mis]
    keys = set(zip(cand.date, cand.code))
    keys_main = {k for k in keys if not (k in RD and k not in EX)}       # 6. 扣減資／面額變更（不在除權息表者）
    cov = len({k for k in keys_main if k in EX})
    keys_sh = {k for k in keys if not (k in RD and k not in EX2)}
    cov_sh = len({k for k in keys_sh if k in EX2})
    # 下界：前一日沒成交、今日價格有變動，而當年官方表沒有它事件的公司，每家加 1
    ey = ex[ex.date.str[:4] == ys]; ecodes = set(ey.stock_id)
    nt = g[(~g.prevday_traded) & g.previ.notna() & g.moved]
    extra = set(nt.code) - ecodes
    # 不含前一日條件（R1 的算法）作對照
    k_nocond = {k for k in set(zip(g[g.moved & g.mis & g.prev.notna()].date, g[g.moved & g.mis & g.prev.notna()].code)) if not (k in RD and k not in EX)}
    r = {'need_main': len(keys_main), 'cov_main': cov, 'need_shift': len(keys_sh), 'cov_shift': cov_sh,
         'bound_extra_codes': len(extra), 'bound': [cov, len(keys_main) + len(extra)],
         'need_without_prevday_condition': len(k_nocond), 'cov_without_prevday_condition': len({k for k in k_nocond if k in EX}),
         'extra_days_without_prevday_in_EX': len({k for k in (k_nocond - keys_main) if k in EX}),
         'official_events': len(set(zip(ey.date, ey.stock_id))),
         'events_on_nonmarket_day': int((~ey.date.isin(midx)).sum()),
         'missed_main_top_dates': pd.Series([a for a, b in keys_main - EX]).value_counts().head(4).to_dict()}
    if y == 2014:
        r['cov_main_twt49u'] = len({k for k in keys_main if k in CUR})
    res['years'][ys] = r
# 休市順延後未還原（順延日漲跌價差記 0）的事件
sh = ex[ex.date != ex.date2].merge(d[['date', 'code', 'change', 'dp', 'prevday_traded']], left_on=['date2', 'stock_id'], right_on=['date', 'code'], how='left')
res['shifted_change0'] = sorted([[a, b] for a, b, c in zip(sh.date2, sh.stock_id, sh.change) if c == 0])
res['shifted_by_date'] = ex[ex.date != ex.date2].groupby('date').size().to_dict()
# 揭露：疑似復牌跳價（停牌 ≥5 個市場交易日、|跳動| > 10.5%、漲跌價差記 0），2008～2014
d['gapdays'] = d.i - d.previ - 1
jump = d[(d.gapdays >= 5) & ((d.dp / d.prev).abs() > 0.105) & (d.change == 0)]
jump = jump[jump.date.str[:4].between('2008', '2014')]
jump['inRD'] = [(a, b) in RD for a, b in zip(jump.date, jump.code)]
jump['inEX'] = [(a, b) in EX for a, b in zip(jump.date, jump.code)]
res['resume_jump'] = {y: {'n': len(g), 'up': int((g.dp > 0).sum()), 'in_reduce': int(g.inRD.sum()), 'in_exright': int(g.inEX.sum())}
                      for y, g in jump.groupby(jump.date.str[:4])}
# 揭露：現金增資（減除股利參考價 ex_div_ref 與參考價差 > 1%）2008～2013
e = ex[(ex.date >= '2008') & (ex.date < '2014')].copy()
for c in ('ref_price', 'ex_div_ref'): e[c] = pd.to_numeric(e[c], errors='coerce')
rel = (e.ex_div_ref - e.ref_price).abs() / e.ref_price
res['cash_increase'] = {'events_2008_2013': len(e), 'gt1pct': int((rel > 0.01).sum()), 'median_of_gt1pct': float(rel[rel > 0.01].median()),
                        'gt3pct': int((rel > 0.03).sum()), 'by_kind_gt1pct': e[rel > 0.01].kind.value_counts().to_dict()}
res['peak_rss_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
json.dump(res, open(OUT, 'w'), ensure_ascii=False, indent=1, default=str); print('ok')
# 偵測器對已知事件的召回：官方事件（順延後）當日有成交且前一日有成交者，被第 5 項條件抓到的比例
j = ex.merge(d[['date', 'code', 'prevday_traded', 'moved', 'mis']], left_on=['date2', 'stock_id'], right_on=['date', 'code'], how='left')
j = j[j.date2.str[:4].between('2005', '2014')]
has = j.prevday_traded.fillna(False).astype(bool)
det = has & j.moved.fillna(False).astype(bool) & j.mis.fillna(False).astype(bool)
res['recall'] = {y: [int(det[g.index].sum()), int(has[g.index].sum()), int((~j.loc[g.index, 'mis'].notna()).sum())] for y, g in j.groupby(j.date2.str[:4])}
nodet = j[has & ~det]
res['recall_miss_reason'] = {'close_eq_prev': int((~nodet.moved.astype(bool)).sum()), 'change_consistent': int((nodet.moved.astype(bool) & ~nodet.mis.astype(bool)).sum())}
json.dump(res, open(OUT, 'w'), ensure_ascii=False, indent=1, default=str)
```
