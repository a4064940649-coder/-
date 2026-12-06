# 台股研究中心 總資料庫地圖（先看這份再抓資料）

**規則：要用任何資料，先查這份地圖與 `catalog.csv`；這裡有的不准重抓。** 新抓的資料一律放進下表對應的類別資料夾，並更新 `catalog.csv`（`python3 -I -B research/tw_stock_selection/data_catalog/build_catalog.py`）與本檔。

- 總資料庫根目錄：`research/tw_stock_selection/raw/`
- 逐表明細（起訖、筆數、欄位、資料日→可得日規則、核對狀態）：`research/tw_stock_selection/data_catalog/catalog.csv`
- 手寫說明（內容、可得日規則）：`research/tw_stock_selection/data_catalog/catalog_notes.csv`
- 每個 `ext_*` 資料夾都有 `SOURCE.txt`（來源、抓取時間、sha256）與 `COVERAGE.txt`（涵蓋範圍與核對）
- 讀下載資料的 Python 一律 `python3 -I -B`
- 狀態：**第一版（2026-12-05）**；上櫃逐日外資持股已補到 2017-12-26

## 一、台股價格與交易（主力資料）

| 內容 | 位置 | 期間 |
|---|---|---|
| 日 K（上市、上櫃、興櫃同表） | `raw/tsd_extra/daily/` | 2015-01～ |
| 2015 年以前上市日 K | `raw/pre2015/asoul_twse_2007_2015H1.csv.gz` | 2007-01～2015-06 |
| 舊 E3 面板（上市，舊主策略與 w 系列用；調整價、收盤、旗標等） | `research/tw_stock_selection/data_panel/panel/` | 2004～ |
| 上游官方日 K 倉庫（本機部分複製） | `raw/jb7k6295r7-bot_tw-stock-data/`；最新一份在 scratchpad `tsd/` | 2015～ |
| 上市每日漲跌家數、漲跌停家數 | `raw/tsd_extra/breadth_twse/` | 2015～ |
| 0050 官方含息累積報酬（基準） | `raw/e50_tr_official/` | 2015～ |
| 加權指數日 K（開高低收；舊題 integrate_o6 產生，TWMA 類訊號用） | `agents/integrate_o6/data/taiex_twii.csv` | 1999-01～2026-10-22 |
| **2008～2026 長期回測共用基底（v3 主、v2 敏感度；逐日淨值、開盤淨值、個股比例）＋工具 longlib.py** | `agents/long_base_v3/` | 2008-01～2026-10-22 |
| 0050 含息還原收盤（2015-01 前由 s75 v2 銜接；只有收盤，沒有開盤；2008 起與長期基底 e50C 相同，2007 年可當暖機）（MON-09 建議補登） | `agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv` | 2003-07-01～2026-11-20 |
| 個股股本（逐日寬表）⚠ **2013 年前不是 PIT**：2005-06～2012 用後來股本回填（固定 802 欄、年變動僅數百次），2014 起與官方月檔相符；2013 年前要用時改用 `raw/ext_ownership/upstream_tsd/data/meta/foreign_holding/` 的 issued_shares 月底快照（MON-13，2026-12-06） | `agents/o_lc_sector_rotation_pit/data/shares_full.parquet` | 2005-06～ |

## 二、除權息、減資、面額變更（還原價必用）

| 內容 | 位置 | 期間 |
|---|---|---|
| 上市除權除息計算結果表 TWT49U | `raw/twt49u/twse-exright/` | 2014～ |
| 上市減資恢復買賣 | `raw/twse_reduce/` | 2015-08～ |
| 上櫃除權息、減資、面額變更 | `raw/tsd_extra/otc_exright/`、`otc_reduce/`、`otc_parvalue/` | 2008／2013／2019～ |
| 上櫃日 K 2007-07～2014（DATA-03；欄位口徑同 tsd_extra/daily；舊式 5 碼權證另放 daily_old_warrants/）✅ MON-D03 通過（2026-12-06），以 SHA256SUMS sha b2a1f497…abe3 版本為準；使用前必讀 raw/ext_tpex_hist/MONITOR.txt 第四節 12 條注意事項（2007 上半年無資料、2007 無權息值、2013 前減資靠參考價斷點、與 pre2015／data_panel 合併要去重等） | `raw/ext_tpex_hist/tables/daily/` | 2007-07-02～2014-12-31 |
| 上櫃除權息日標記（從日 K 字樣抽出；補 otc_exright 漏的 165 筆；2,827 列帶官方權息值）✅ MON-D04 通過（sha b6ccf296…c903；2007 不完整，另見 exmark_2007_unmarked.parquet） | `raw/ext_tpex_hist/tables/exmark_from_daily.parquet` | 2007-07～2014 |
| 上櫃除權息計算結果表（官方，2007 年僅 3 筆）✅ MON-D04 通過（sha 5a9b14cb…a516；須濾 valid=True，3454 為 False） | `raw/ext_tpex_hist/tables/otc_exright_official_2007_2014.parquet` | 2007-12～2014 |
| ⚠ 上市日 K 2007～2015H1（asoul）已知缺口：2007-05～2009-12 轉上市的約 40 檔，轉上市後的交易全缺（2010 起由 data_panel 補齊）；另有 19 檔共 44 列是轉換前的上櫃行情誤放在上市檔（DATA-05） | `raw/pre2015/asoul_twse_2007_2015H1.csv.gz` | — |
| ⚠ otc_exright 已知問題：2008～2014 漏 165 筆（多為後來下市／轉上市）；42 筆日期記在颱風休市日（2008-07-28、2009-08-07、2012-08-02、2013-08-21、2014-07-23），實際順延下一交易日 | `raw/tsd_extra/otc_exright/` | — |

## 三、基本面

| 內容 | 位置 | 期間 |
|---|---|---|
| 月營收彙總表原檔快照 | `raw/tsd_extra/revenue_raw/` | — |
| 月營收（策略用基底檔） | `research/tw_stock_selection/agents/…/tw_revenue.csv`（見 make_list.py 的 REV_DEFAULT） | — |
| 月營收申報期限例外 | `raw/rev_deadline_exceptions/` | — |
| 資產負債表（簡明表） | `raw/tsd_extra/bs_hist/` | 2015Q1～ |
| 財報 XBRL 細項、研發費用 | `raw/tsd_extra/fs_xbrl/`、`rd_hist/` | 2013～ |
| 財報實際上傳時間 | `raw/tsd_extra/filing_dates/` | 2013～ |
| 本益比、殖利率、淨值比（官方） | `raw/tsd_extra/per_twse/`、`per_tpex/`（含 `_early` 2012～2014） | 2012～ |

## 四、籌碼

| 內容 | 位置 | 期間 |
|---|---|---|
| 三大法人逐股買賣超 | `raw/tsd_extra/inst_twse/`、`inst_tpex/`、`inst_twse_early/` | 2012-05～ |
| 三大法人全市場金額 | `raw/tsd_extra/instamt_*` | 2004～ |
| 融資融券逐股、全市場 | `raw/tsd_extra/margin_twse/`、`margin_tpex/`、`marginmkt_*` | 2004／2007～ |
| 借券賣出餘額 | `raw/tsd_extra/sbl_twse/`、`sbl_tpex/` | 2015～ |
| 集保股權分散（週） | `raw/tsd_extra/tdcc/`、`tdcc_summary/`；歷史另見 `raw/ext_ownership/upstream_tsd/data/tdcc_hist/` | 2017-07～（2019-06 起連續） |
| 外資持股比例 | `raw/ext_ownership/finmind_shareholding/`、`derived/`、`upstream_tsd/data/meta/foreign_holding/`、`tpex_qfii_daily/` | 2004～ |
| 內部人持股轉讓事前申報 | `raw/ext_ownership/upstream_tsd/data/meta/insider_predeclare/` | 2003-05～ |
| 董監經理人大股東持股與質押（月） | `raw/ext_ownership/upstream_tsd/data/meta/insider_holding/`、`insider_monthly/` | 2006～ |
| 融資融券（上游另一份） | `raw/ext_ownership/upstream_tsd/data/stocks_margin/` | — |
| 上櫃外資持股逐日（官方） | `raw/ext_ownership/derived/tpex_qfii_daily.parquet`（原檔 `tpex_qfii_daily/`） | 2017-12-26～（另 DATA-03 補 2017-10-06～12-25 於 raw/ext_tpex_hist/tables/tpex_qfii_daily_early.parquet，尚未併入 derived；2,174 天、175 萬列；DATA-04 已補到 2012-07-09；2007-05～2012-07-06 官方回 520，暫停抓取，見 COVERAGE 第九節；勿自行續抓） |
| 注意股、處置股 | `raw/ext_ownership/upstream_tsd/data/meta/attention.csv`、`disposal.csv` | 2010-12～ |
| 庫藏股彙總 | `raw/ext_ownership/upstream_tsd/data/meta/treasury_buyback.csv` | 2000-08～ |
| 重訊主旨含「買回」「現金增資」 | `raw/ext_ownership/derived/news_buyback.csv.gz`、`news_seo.csv.gz` | 1998～ |

註：`upstream_tsd/`（182MB）不進 git，容器重置後用 `raw/ext_ownership/fetch_upstream.sh` 重建。外資持股逐日上市沒有來源（證交所擋、FinMind 額度用完）。

## 五、交易制度名單

| 內容 | 位置 | 期間 |
|---|---|---|
| 上市全額交割、上櫃變更交易方法 | `raw/tsd_extra/fulldelivery_twse/`、`chtm_tpex/` | 2015～ |
| 停止買賣 | `raw/tsd_extra/stophalt/` | 2026-09～ |
| 調整融資比率／融券成數公告 | `raw/tsd_extra/marginratio_notices_twse/` | 2015～ |
| 創新板名單 | `raw/tsd_extra/tib_twse/` | 2022-09～ |
| 每日漲跌停價（上市＝適用當天；上櫃＝收盤日、給次日用，合併要錯一天） | `raw/ext_macro/pricelimit/` | 2015-01～ |

## 六、公告與事件

| 內容 | 位置 | 期間 |
|---|---|---|
| 分類事件表（現增、可轉債、公開收購、經營權、私募、庫藏股等） | `raw/ext_events/events/` | 1999～ |
| 全部事件長表（含可得日 avail_date，17 萬列） | `raw/ext_events/events/events_all` | 1998～ |
| 主旨關鍵字 11 類事件（減資、股利、澄清、董事長異動、合併等） | `raw/ext_events/events/ev_news_keyword` | 1998～ |
| 重大訊息主旨全歷史 | `raw/ext_events/news_subjects/`、`raw/ext_ownership/upstream_tsd/data/mops/news/` | 1998～ |
| 公告快易查原始欄位 | `raw/ext_ownership/upstream_tsd/data/meta/mops_ezsearch/` | 2015～2019 |
| 私募明細、現增可轉債事件、公開收購 | `raw/ext_ownership/upstream_tsd/data/meta/placement_detail/`、`seo_cb_events/`、`takeover_events/` | 1999～ |

## 七、可轉債

| 內容 | 位置 | 期間 |
|---|---|---|
| 櫃買可轉債每日行情 | `raw/ext_cb/cb_daily/`、原檔 `daily_orig/` | 2007-01～（4,894 天不缺） |
| 發行條件（官方只給當天，從 2026-12-05 起每日累積） | `raw/ext_cb/issue_terms/`、`raw/ext_daily_snapshot/tpex_bond_ISSBD5/` | 2026-12～ |

## 八、期貨與選擇權

| 內容 | 位置 | 期間 |
|---|---|---|
| 期貨各契約日行情（年檔、TX／MTX／TMF） | `raw/ext_taifex/raw/fut_annual/`、`fut_daily_*` | 1998～ |
| 整理後表格 | `raw/ext_taifex/tables/` | 1998～ |
| 三大法人期貨選擇權 | `raw/ext_taifex/raw/inst_official_3y/` | 2023-12～（官方只給三年） |
| 大額交易人未平倉（期貨、選擇權） | `raw/ext_taifex/raw/large_fut/` 等 | 2004-07～ |
| Put/Call ratio | `raw/ext_taifex/raw/pcr/` | 2001-12～ |
| GitHub 第二來源（核對用） | `raw/ext_taifex/github_secondary/` | — |
| 臺指選擇權各履約價日行情 | `raw/ext_taifex/raw/`、`tables/` | 2001-12～（509 萬列） |
| 每日彙整（TX 近月、未平倉、PCR、大額、法人、散戶多空比） | `raw/ext_taifex/tables/daily_summary.csv.gz` | 1998～ |

註：期交所條款禁止重製散布，倉庫是公開的，**期交所資料檔不進 git**，只存在本機；容器重置後用 `fetch_taifex.py`、`build_tables.py` 重建（約 1,230 個請求）。三大法人只有 2023-12 起（官方只給三年）。

## 九、美股與國際市場、總經

| 內容 | 位置 | 期間 |
|---|---|---|
| 費半、那指、S&P、道瓊、台積電 ADR、VIX、美債、美元、油、金、日韓陸港 | `raw/ext_usmkt/tables/best/`（各來源原檔 `by_source/`、`raw_dl/`） | 1949～（依序列） |
| 台股交易日 ↔ 美股收盤對齊表 | `raw/ext_usmkt/tables/tw_us_alignment.csv.gz` | 1999～ |
| 央行 31 個資料集（M1B/M2、新台幣收盤匯率逐日、拆款利率、政策利率、公債殖利率等） | `raw/ext_macro/cbc/` | 1960～（依表） |
| 景氣燈號與指標（**是修正後數字，不是當時公布值，不能直接當回測訊號**） | `raw/ext_macro/ndc/` | 1982～ |
| 進出口物價 | `raw/ext_macro/dgbas/` | 依表 |

## 十、每日快照（官方 API 只給最新一天，每天存一份累積歷史）

| 內容 | 位置 |
|---|---|
| 選擇權 Delta、上市內部人日報、上櫃外資持股、ETF 受益人數、基金淨值、債券發行等 | `raw/ext_daily_snapshot/<端點>/<日期>` |
| 每日累積程式 | `research/tw_stock_selection/data_catalog/daily_snapshot.py` |

## 十一、官方第二來源快照（換股日核對用）

| 內容 | 位置 |
|---|---|
| 官方營收、除權息、減資快照 | `raw/official_snapshots/` |

## 十二、目前沒有合規來源（需要產品擁有者協助找）

- ETF 歷史淨值與折溢價
- 2024 年以前的分鐘 K
- 券商分點進出歷史
- 權證逐日歷史
- 2014～2020-10 當沖資料、上市逐日外資持股（證交所網站歷史查詢被擋）
- 期貨三大法人 2023-12 以前（官方只給三年；FinMind 需註冊）
- 集保股權分散 2019-06 以前
- 景氣燈號當時公布值、主計總處 CPI／GDP／失業率
- 可轉債歷史轉換價、期貨保證金歷史
- 上櫃 2015 年以前日 K：DATA-03 已補 2007-07-02～2014-12-31（MON-D03 通過，日 K 主表可用）；2007-01～06 官方無資料。上櫃三大法人 2007-07～2014-11 端點不提供（只有 2014-12）；外資持股 2007-05～2012-07-06 因 HTTP 520 暫停（DATA-04）。

- ✅ DATA-04 新表（2026-12-06 MON-D04 複核通過、開放；僅限 MONITOR_D04 複核節列的 5 個 sha 版本；使用前必讀 MONITOR_D04.txt 第四節 11 條注意）：
  - `raw/ext_tpex_hist/tables/otc_exright_official_2007_2014.parquet`（加 right_value／div_value／valid；研究須濾 valid=True，2,872 列）
  - `raw/ext_tpex_hist/tables/inst_tpex/2014/2014-12.parquet`（上櫃三大法人僅 2014-12；2007-07～2014-11 端點不提供）
  - `raw/ext_tpex_hist/tables/tpex_qfii_daily_early.parquet`（上櫃外資持股 2012-07-09～2017-12-25；2007-05～2012-07-06 因 HTTP 520 暫停）
  - `raw/ext_tpex_hist/tables/exmark_2007_unmarked.parquet`（17 筆 2007 未標記斷點）

- 補登（MON-20 指出，2026-12-06）：
  - `agents/s39_first_print_revenue/data/first_print.csv.gz`：月營收首次公布值（2024-07 起；sha 0b9f96f2…c43e27）
  - `agents/s40_revenue_deadline_pit/data/visibility_cells.csv`：訊號日看不到的股月表（sha 25e0dcb9…b1ac）
  - `agents/s40_revenue_deadline_pit/data/deadline_calendar.csv`：營收申報期限日曆（sha 5a900a4e…aa1e）

- 補登（MON-27，2026-12-06）：處置名單 o19 衍生檔 DISP_OFFICIAL_v2（證交所處置年檔封存，2003 起；2011 起與 upstream_tsd 來源逐筆核對，去掉 DR／ETF 後 1,496／1,496 一致；2010 以前列數偏低、未驗證）。路徑見 agents/long_s14/PREREG.txt。另：本檔處置來源的 disposal 檔實際副檔名為 .csv.gz。

### 補登（2026-12-06，MON-28 發現）：o_pead 衍生季報檔
- `agents/o_pead_margin_surprise_low_attention/data/fin_long.parquet`（sha256 前綴 a30e5a14）：季報長表（單季營收、EPS 等），由 fs_xbrl 衍生；單季營收可由 fs_xbrl 累計值相減核對（MON-28 抽 12 筆全同），EPS 無第二來源。使用者：S11、LONG-S11、o_pead。
- `agents/o_pead_margin_surprise_low_attention/data/avail_dates.parquet`（sha256 前綴 098f38e3）：財報上傳／可得日，用於 PIT 篩選。

### 補登（2026-12-06，MON-34 發現）：長期帳戶共用快取 s75/cache_cont（scratchpad，不進 git）
位置：/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont/（暫存區，重開機可能消失；由 agents/long_base_v3/build_base_v3.py 等建置程式由已登錄的上市日 K、TWT49U、減資檔重建）
使用者：long_tool/longtool.py、long_base_v3、所有 long_* 題、swing01。
- panel_cs.npz（約 91MB）sha256 77a6aeee…（以 build 當日為準）：價格主面板（還原價、成交值等）。
- innov.npz sha256 940ce4b1…：創新板旗標。
- e50_ohlc.csv sha256 81e8f981…：0050 開高低收（缺 2025-06-11～17 五天，原始日 K 亦缺，待補）。
（sha 前綴依 2026-12-06 sha256sum；s75/cache_cont 三檔與 cache_is 的 e50 同為 81e8… 之說明見 MON-34 monitor/。若重建後 sha 改變，需重新驗證 long_base_v3 逐日差 0。）

### 資料疑點（2026-12-06，NEW-02 發現，未證實）
- raw/ext_cb/issue_terms ISSBD5 的轉換價欄名為 Conversion/ExchangePriceAtIssuance，388 檔掛牌債中 100 檔發行後有「轉換價格調整」主旨但值未變（例：11011 在 2025-06、2026-06 有調整主旨，ISSBD5 仍 36.5）。
  強烈跡象顯示此欄是「發行時轉換價」而非現行值；若屬實，ext_daily_snapshot 逐日累積 ISSBD5 也得不到轉換價歷史。使用前需第二來源確認。

### 資料註記（2026-12-06，MON-37）：raw/ext_cb/cb_daily
- 2007～2008 有 782 列「無成交但 close 欄填參考價」，另 14 列有筆數無開盤、47 列有筆數無收盤；判斷成交須同時要求 open 與 close 有值且 trades>0。
- 下櫃前最後成交可能早於下櫃數月（最長 514 交易日），結清／估值不可用最後成交價，應用官方參考價（next_ref／avg_price）或面額＋賣回價。
- 定存利率 A13Rate 只到 2025-11，待更新。轉換公司債證交稅率法源未記載，待資料席補。
- 0050 e50_spliced 2026-11-20 −6.375% 經核對為真實市場下跌，非資料錯。

### 資料註記（2026-12-06，MON-39）：共用面板減資恢復日
- cslib.exright_fix_chg 規則(b) 在 2015-08 前（無官方減資表）把 28 個上市現金減資恢復日的機械跳升記成報酬（mon39/panel_rule_b_cases.csv）。SURGE 基底影響 0；其他題年化 ≤0.04pp。修正方案（改用重建參考價）待工程席另案，修後需重產基底並確認 SURGE 逐日差 0。
- 上面 cache_cont 三檔 sha 原本對調，已依 MON-39 更正。

### 資料註記（2026-12-06，MON-40）：交易日曆陷阱
- 不可用 e50_spliced（0050）日期當台股交易日曆：0050 分割停牌 2025-06-11～17 五天市場照常交易，會漏算個股報酬。請用市場層級日曆。
- 上櫃股無成交日官方參考價會依最後揭示買賣價漂移，「收盤÷參考價」連乘會漏算漂移；減資恢復日 tsd 漲跌價差記 0 時參考價會錯成當日收盤。
- E1 公開收購事件表只收現存上市櫃公司（漏下市者 42 案，市場別 pub），有倖存者偏誤。

### 資料註記（2026-12-06，MON-41）：央行貨幣供給
- 本機央行（cbc）M1B／M2 為 2026-12-05 抓的「最新修正值，非當時公布值」，回測若用於邊際判斷須揭露；初值待補（需產品擁有者同意開新來源）。
- 證券劃撥存款檔 10749 的「對 M1B 年增率之貢獻率」欄（每列唯一有小數點的欄）430 列可無歧義解析。

### 資料註記（2026-12-06，MON-43）：除權息日參考價
- new05/talib 載入函式（NEW-05、NEW-09 共用）：上櫃除權息日參考價變前收（股利被當跌幅，約 9.8 千天）；上市 tsd 除權息日與減資恢復日漲跌價差記 0（當日漲跌被抹掉）。回測須改用官方參考價（TWT49U／上櫃除權息表）。NEW-05 影響待另案量化。
- E3 私募表只收現存上市櫃；缺漏 803 則中從未上市櫃 299、公告時上市櫃後下市 375。

### 交易歷史缺口總登記（2026-12-06，GOV-01）
完整清單：agents/data_monitor/gov01/B5_gap_register.csv（21 項，含分類、證據、補法）。主日曆＝上市日 K 全市場日期 2004-01-02～2026-12-04，共 5,639 交易日。上市／上櫃日 K、三大法人、融資融券、借券、本益比、外資持股月快照、上櫃外資持股（2017-12-26 起）在各自期間零缺漏、零重複。
- 資料缺漏：G01 data_panel/panel 缺 2024-01-02～02-05 共 25 交易日（2024-02-15 報酬為 25 日累積，最大 65.6%；35 支程式引用；本機可由 tsd 日 K＋TWT49U 重建，重建屬第 3 級待決定）；G07 轉上市股 2009 前缺（DATA-05，需上網）；G08／G09 上櫃三大法人全市場金額缺 2018-01-12、2017-01～2018-01-11 無外資與合計列；G10 上櫃外資持股缺 4 個週六補班日；G11／G12 集保 2017-07～2019-06 缺 91 週、之後另缺 3 週。
- 資料錯誤：G02 data_panel 有 2018-01-13（週六）假列；G03 加權指數檔有 2026-09-20（週日）假列。
- 真實無交易／制度：G04 0050 2025-06-11～17 分割停牌（上游停牌表漏記）；G06 重貼現率最後調整 2024-03-22（事件表，非缺漏）；G13 集保春節 4 週；G16 2008-10～11 禁止融券賣出。G05 A13Rate：土地銀行到 2026-11 且利率未變，「2025-12 起沿用」影響 0。
- 日期語意：G14／G15 除權息表與減資表 247 列記在颱風休市日，實際生效為下一交易日（先前只註記 42 列）。

### 補登（2026-12-06，MON-45）：產業別 PIT 表
- agents/o_lc_sector_rotation_pit/raw/industry_pit.csv：證交所官方產業別日期快照（NEW-10 使用）。注意非完全 PIT：成分股日約 5.8% 的產業別為事後觀測；用於回測須只取當日已觀測者。
- 加權指數開盤值對大型股實際跳空的反映度長期遞減（2008 0.88→2017 0.33），以加權開盤值做跳空研究須揭露。
