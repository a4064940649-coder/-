# 資料缺口與補抓計畫（D-278，資料組，2026-12-23 台北中午）

> 產品擁有者核准「缺什麼就去抓什麼」。本檔是第一步的計畫；第二步的探測結果記在第五節。
> 規則：只抓官方、公開、免登入、免付費的資料；同站間隔 ≥3.2 秒；遇 403、429 或任何 3xx 就停該站，不重試、不改 UA、不繞 WAF。
> 台北 08:00～08:50、18:15～19:10 不抓。新資料在 MON 核對前不得用於回測。
> 「最早」「最晚」都是從本機檔案直接讀出來的。

## 一、現有資料：最早日期與來源

| 資料 | 本機位置 | 期間 | 來源 | 單一來源／第三方？ |
|---|---|---|---|---|
| 日 K 上市＋上櫃（2015 起） | raw/tsd_extra/daily（上游 GitHub 倉庫 jb7k6295r7-bot/tw-stock-data） | 2015-01-05～2026-12-11 | 上游倉庫整理自證交所、櫃買 | **單一來源**；上游是第三方整理的 GitHub 倉庫，不是官方網站 |
| 日 K 上市（2015 前） | raw/pre2015/asoul_twse_2007_2015H1.csv.gz | 2007-01-02～2015-06-30 | Asoul/tsec（證交所原始行情的第三方副本） | **第三方、單一來源** |
| 日 K 上櫃（2015 前） | raw/ext_tpex_hist/tables/daily | 2007-07-02～2014-12-31 | 櫃買官網直接抓（DATA-03） | 官方；接縫與 tsd_extra 逐筆比對 0 差異 |
| 月營收（策略用） | raw/revenue_strategy/tw_revenue_ae3126d.csv.gz | 2005-01～2026-09 | GitHub NiklavsD/bottleneck-signals | **第三方、單一來源** |
| 月營收（2026-10 起） | raw/tsd_extra/revenue_raw | 上游 MOPS 彙總表 | 上游倉庫 | 單一來源 |
| 除權息 上市 | raw/twt49u | 2015 起；2026-11 由官方原檔轉 | 第三方鏡像（joeycchen72）＋官方 TWT49U 一個月 | **第三方為主** |
| 除權息 上櫃 | raw/tsd_extra/otc_exright | 2008-01-10～2026-12-11 | 櫃買 exDailyQ（13,153 列）＋finmind（246 列） | 官方為主，246 列第三方 |
| 減資 | raw/twse_reduce、tsd_extra/otc_reduce | 上櫃 2013-01-16 起 | 證交所 TWTAUU、櫃買 | 單一來源 |
| 0050 含息 | raw/e50_tr_official | 2015 起，22 次配息＋1 次分割 | TWT49U 與 tsd 除權息聯集 | 兩來源交叉 |
| 定存利率 | raw/ext_macro/cbc/.../A13Rate.csv.gz | 2001-01～2025-11 | 央行開放資料 | 官方、單一來源；**少 2025-12 以後** |
| 處置名單 | agents/o_disposal_official_fullhist 等研究資料夾；c4d 每日快照 | 官方名單 2006-04 起（研究用）；每日快照 2026-12 起 | 證交所、櫃買公告 | 歷史名單分散在研究資料夾，沒有統一封存到 raw/ |
| 全額交割 上市 | raw/tsd_extra/fulldelivery_twse | 2015-01-05～2026-12-11 | 上游倉庫 | 單一來源；**沒有上櫃**、沒有 2015 前 |
| 暫停交易 | raw/tsd_extra/stophalt | 2026-09-11～2026-11-17 | 上游倉庫 | 只有近 3 個月 |
| 下市公司 | 散在研究資料夾（o_delist_*、o_engine_delist_consideration） | — | 多為推算、新聞 | **沒有官方下市清單封存**；2013～2018 下市公司營收覆蓋約 20% |
| 交易日曆 | raw/official/twse_holiday、tpex_holiday | 上櫃 2008～2027；上市只拿到 2024～2027 | 官方 | 上市 2008～2023 被 WAF 擋（14/20 次 307） |

## 二、往前延伸與獨立驗證：缺什麼

依優先順序：

1. **2015 前上市日 K 的第二來源（官方）**：現在只有 Asoul 第三方副本。正式引擎 2008 起的連續回測（V_BRIDGE）要靠這段，所以最該補。
2. **月營收的官方來源**：2005～2026-09 全靠第三方 GitHub 倉庫。要用官方 MOPS 彙總表逐月對帳。
3. **下市公司清單（官方）**：上市、上櫃的終止上市（櫃）日期與原因。這是存活者偏誤檢查的基礎。
4. **下市公司價格與營收**：價格可以從官方每日全市場行情抓（同第 1 項，行情表當天有交易就有）；營收同第 2 項（MOPS 彙總表含當時存在的公司）。
5. **上市除權息官方來源 2008～2025**：TWT49U，取代第三方鏡像。
6. **上市交易日曆 2008～2023**：holidaySchedule。
7. **定存利率 2025-12 以後**：重抓 A13Rate。
8. **全額交割上櫃、2015 前**；**暫停交易歷史**：優先度較低。
9. **2007-01～06 上櫃日 K**：櫃買官方不提供，無法補（記為資料不足）。

## 三、對應的官方端點、請求數、時間、已知阻擋

請求數以每發一個月或一天估算；時間＝請求數 × 3.2 秒以上，再加回應時間，粗估每發 4～5 秒。

| # | 資料 | 官方端點 | 歷史最早（官方說法或先前紀錄） | 請求數 | 時間 | 已知阻擋 |
|---|---|---|---|---|---|---|
| A | 上市每日全市場行情（2008～2014） | www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date=YYYYMMDD&type=ALLBUT0999&response=json | 2004-02-11（證交所網頁說明，需探測確認） | 約 1,750 天 | 約 2.5 小時 | **www.twse.com.tw 常回 307 WAF**（D-227 holidaySchedule 14/20、TWT49U 1/1；C4-D 每天都遇到）。STOCK_DAY 個股查詢只到 2010-01-04 |
| B | 月營收彙總（上市／上櫃） | MOPS 靜態彙總頁 mops.twse.com.tw/nas/t21/{sii,otc}/t21sc03_<民國年>_<月>_0.html；另有 mopsov.twse.com.tw 同路徑 | 約民國 90 年（2001）起（需探測） | 約 2 × 260 個月＝520 | 約 40 分鐘 | **mops.twse.com.tw 先前兩次都是 WAF 頁**（2026-12-07、12-21）；mopsov 未試過 |
| C | 終止上市公司清單 | openapi.twse.com.tw/v1/company/suspendListingCsvAndHtml | 需探測 | 1 | 幾秒 | OpenAPI 網域目前都是 200 |
| D | 終止上櫃公司清單 | 櫃買網站（端點需查；OpenAPI 只有暫停／恢復交易 tpex_spendi_history） | 需探測 | 1～3 | 幾秒 | 櫃買網站目前多為 200；OpenAPI 12-23 早上回過一次 525 |
| E | 上市除權息計算結果 2008～2025 | www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=&endDate=&response=json | 需探測 | 約 18（一年一發） | 約 2 分鐘 | **307 WAF**（D-227 1/1 被擋） |
| F | 上市開休市日 2008～2023 | www.twse.com.tw/rwd/zh/holidaySchedule/holidaySchedule?date=YYYY0101&response=json | 2008 起 | 16 | 約 1 分鐘 | **307 WAF**（14/20） |
| G | 定存利率 | www.cbc.gov.tw/public/data/OpenData/A13Rate.csv | 2001-01 | 1 | 幾秒 | 先前 200 |
| H | 上櫃暫停／恢復交易歷史 | www.tpex.org.tw/openapi/v1/tpex_spendi_history | 需探測 | 1 | 幾秒 | 同 D |

## 四、分批順序

- **第 1 批（不受 WAF 影響、請求最少）**：C、D、G、H。每項先做 1 次探測，拿得到就是全量。
- **第 2 批（月營收）**：B。先在 mopsov 和 mops 各送 1 次探測，拿得到歷史才分批抓，每批 1 個市場、約 260 發。
- **第 3 批（證交所 www 網域）**：A、E、F。共用同一個 WAF，只先送 1 次探測（A 的 2008-01-02）。307 就整站停，記「資料不足」，三項一起停。拿得到才分批抓：A 每批 1 年（約 250 發、約 20 分鐘），E、F 隨後。
- 每批完成就存到 raw/official/<來源>/<抓取日>/，附 MANIFEST.csv（URL、UTC 時間、http、bytes、sha256）。單檔 <5 MB，超過就 gzip 或分檔。

## 五、探測與抓取結果

工具：agents/data_ops/fetch_official.py。不跟隨轉址；3xx、403、429 或 WAF 字樣就停；同站間隔 3.2 秒。每個目錄都有 MANIFEST.csv。
時間：2026-12-23 03:45～03:47 UTC（台北 11:45～11:47）。

| # | 來源 | 結果 | 拿到的範圍 | 存放 |
|---|---|---|---|---|
| C | 證交所 OpenAPI 終止上市公司 | 200，1 發 | 267 家，終止日 2001-01-20～2026-12-21（民國 090/01/20～115/12/21）；欄位只有終止日、公司名、代號，**沒有原因** | raw/official/twse_openapi_delist/20261223/ |
| H | 櫃買 OpenAPI 暫停／恢復交易歷史 | 200，1 發 | 382 列，**只有 2026 年**（Date＝115），不是全歷史 | raw/official/tpex_openapi_spendi/20261223/ |
| G | 央行 A13Rate | 200，1 發 | 臺灣銀行列仍是 2001-01～**2025-11**：央行檔本身沒更新，不是我們漏抓。2025-12 以後**資料不足** | raw/official/cbc_a13rate/20261223/ |
| I（新增） | 櫃買除權息計算結果 exDailyQ 2008～2014 | 200，7 發 | 2008～2014 共 2,870 列（每年 344～466 列）。可補 otc_exright 漏的 165 筆權息值（DATA-03 第五節列的待辦） | raw/official/tpex_exdailyq/20261223/ |
| D | 櫃買終止上櫃公司清單 | 未請求 | OpenAPI 目錄沒有這個端點；網站端點找不到，猜網址容易 3xx，所以沒有試。**資料不足／需查證** | — |
| B | MOPS 月營收彙總 | mopsov.twse.com.tw：第 1 發 404（路徑帶 _0），第 2 發 **307 WAF** → 停。mops.twse.com.tw：1 發 404（主機沒有 /nas 路徑） | **資料不足**。2005～2026-09 營收仍只有第三方來源 | raw/official/mops_revenue/20261223/（只有 MANIFEST） |
| A | 證交所每日全市場行情 MI_INDEX | 1 發 **307 WAF**（2008-01-02）→ www.twse.com.tw 整站停；E（TWT49U）、F（holidaySchedule）也不抓 | **資料不足**。2015 前上市日 K 仍只有 Asoul 第三方副本 | raw/official/twse_mi_index/20261223/（只有 MANIFEST） |

另外：D-277 查證時，www.tpex.org.tw/storage 的 PDF 回 403（web-fetch）。櫃買網站今天也停。

小結：
- 拿到三樣：官方終止上市清單（2001 起）、2008～2014 上櫃除權息官方表、A13Rate 最新檔（內容沒有新月份）。
- 最重要的兩項（2015 前上市日 K 的官方第二來源、月營收官方來源）**都被同一套 WAF（HiNetCDN）擋住**。照規則不能繞，所以兩項都是「資料不足」。
- 可行的替代（要總監或產品擁有者決定，資料組不自行做）：
  1. 換日子、換時段各探測 1 次。過去 www.twse.com.tw 偶爾會回 200，例如 C4-D 12-22 08:15、12-23 08:35 都成功。
  2. 政府資料開放平台（data.gov.tw）是否有歷史檔，需查證。
- 新資料在 MON 核對前不得用於回測。

### 5.2 D-281 ②：政府資料開放平台與 OpenAPI 清單（2026-12-23 03:51～03:53 UTC）

做法：
- 先查本機已存的兩份 OpenAPI 目錄（證交所 2026-12-21、櫃買 2026-12-07 的 swagger.json），挑出名稱含「歷史／行情／營收／除權／終止」的端點。
- 再查 data.gov.tw 的相關資料集。
- 每個候選各送 1 發。全部 200，沒有被擋。

| 候選 | 端點 | 結果 | 範圍 | 存放 |
|---|---|---|---|---|
| 櫃買 除權息計算結果 | openapi tpex_exright_daily | 200 | **只有當天**（1151223，7 列） | raw/official/tpex_openapi_probe/20261223/ |
| 櫃買 每日收盤行情 | openapi tpex_mainboard_daily_close_quotes | 200（5.3 MB，gzip 存） | **只有當天** | 同上 |
| 證交所 個股日收盤及月均價 | openapi STOCK_DAY_AVG_ALL | 200 | **只有當天**（1151222，32,236 列） | raw/official/twse_openapi_probe/20261223/ |
| 證交所 加權指數歷史 | openapi MI_5MINS_HIST | 200 | **只有當月**（2026-12-01～12-22，16 日） | 同上 |
| data.gov.tw 18420 上市月營收 | 下載點 mopsfin.twse.com.tw/opendata/t187ap05_L.csv | 200 | **只有最新一月**（資料年月 11511，1,090 家） | raw/official/datagovtw_meta/20261223/、raw/official/mopsfin_opendata/20261223/ |
| data.gov.tw 56510 上櫃月營收、94026 公開發行月營收 | t187ap05_O.csv、t187ap05_P.csv（同一主機） | 只讀了資料集說明，沒有另外請求 | 說明寫每月更新，同一路徑格式，判斷也是只有最新一月 | datagovtw_meta |
| data.gov.tw 11548 上市日收盤 | 下載點是 www.twse.com.tw/exchangeReport/STOCK_DAY_AVG_ALL | 沒有請求（證交所網站今天已停） | 和 OpenAPI 同一份當日資料 | datagovtw_meta |
| data.gov.tw 11633 上櫃除權息 | 下載點是 www.tpex.org.tw/web/stock/exright/dailyquo/exDailyQ_result.php | 沒有請求（櫃買網站今天已停） | 說明是「次一營業日要除權息」的當日資料 | datagovtw_meta |
| 終止上櫃清單 | OpenAPI 目錄沒有；data.gov.tw 搜尋沒有找到 | — | **確定沒有**開放資料版本 | — |

結論：
- **data.gov.tw 與兩個 OpenAPI 都只提供當日或最新一期的快照，沒有可下載的歷史檔。** 2015 年以前的日 K、2008 年前後的月營收、歷年除權息，在這兩個管道都**確定沒有**。
- 終止上市清單（2001 起）是例外，已在第一批拿到。終止上櫃清單在這兩個管道都沒有。
- 歷史資料只剩各站的查詢頁（www.twse.com.tw、mopsov、www.tpex.org.tw）。前兩個今天回 307 WAF，櫃買網站回過一次 403。
- 只靠快照的話，唯一辦法是從今天起每天自己存，往後累積，不能回補過去。
