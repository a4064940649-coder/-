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
| 舊 E3 面板（上市，舊主策略與 w 系列用；調整價、收盤、旗標等）⚠ 缺 2024-01-02～02-05（G01），2024-02-15 報酬為 25 日累積；有 2018-01-13 週六假列（G02）。保留供舊研究重現；新研究改用 panel_v2。scratchpad/panel 是本檔的複本（restore_env.sh）。 | `research/tw_stock_selection/data_panel/panel/` | 2004～ |
| 舊 E3 面板修正版 v2（補 2024-01-02～02-05 共 25 交易日、刪 2018-01-13 週六假列；欄位、型別、口徑同原檔；**新研究一律直接讀 data_panel/panel_v2；舊研究維持 data_panel/panel 以便重現**；⚠ restore_env.sh 仍把「原檔」複製到 scratchpad/panel，讀 scratchpad/panel 的程式拿到的是原檔）✅ MON-49 有條件可用（2026-12-06） | `research/tw_stock_selection/data_panel/panel_v2/`（說明 BUILD_v2.txt、sha256 panel_v2.sha256；程式 data_panel/scripts_v2/） | 2004-01-02～2026-10-22（5,610 交易日；以市場層級日曆核對零缺漏、零多餘、零重複） |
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
| 央行 31 個資料集（M1B/M2、新台幣收盤匯率逐日、拆款利率、政策利率、公債殖利率等）。⚠ 6024 貨幣總計數：EF15M01／EF15Y01＝日平均、EF17M01／EF17Y01＝月底數（央行金融統計月報頁 EF15＝『A.日平均數』、EF17＝『B.月底數』；年資料結構與新聞稿初值逐月核對，MON-50）。NEW-06／MIX-03 PREREG 與 mlib 把 EF17M01 標成日平均，實際用的是月底數。初值見 raw/ext_macro_vintage/。 | `raw/ext_macro/cbc/` | 1960～（依表） |
| 景氣燈號與指標（**是修正後數字，不是當時公布值，不能直接當回測訊號**）。初值只有 2024-01～2025-10 共 22 月（raw/ext_macro_vintage/ndc_signal_vintage.csv）；2018-02～2026-10 公布日有 10 個月落在 M+2 月（8 個在 M+2 月 1 日之後，最晚 2026-01→2026-03-09），『M+2 月 1 日可用』不安全，改用實際公布日或 M+2 月 10 日。 | `raw/ext_macro/ndc/` | 1982～ |
| 央行 M1B／M2 年增率「當時公布初值」（日平均、未季調，新聞稿；含公布日、來源網址、原始檔 sha256）；同口徑修正值差異與 GAPUP 訊號比對 | `raw/ext_macro_vintage/cbc_m1b_m2_vintage.csv`（比對：`cbc_init_vs_revised.csv`、`gapup_signal_init_vs_revised.csv`；說明 `COVERAGE.txt`；稽核 MON-50） | 資料月 2007-07～2026-10（232 月，缺 0） |
| 景氣對策信號「當時公布初值」（分數、燈號、公布日；月刊 PDF 第一頁新聞稿）；另有初值公布日表 | `raw/ext_macro_vintage/ndc_signal_vintage.csv`、`ndc_release_dates.csv` | 初值 2024-01～2025-10（22 月）；公布日 2018-02～2026-10 |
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

### 補登（2026-12-06，DATA-06；MON-50 稽核）：央行貨幣總計數與景氣燈號初值（vintage）
- 位置：`raw/ext_macro_vintage/`（SOURCE.txt、COVERAGE.txt；程式在 scripts/，讀下載檔一律 python3 -I -B）。產品擁有者 2026-12-06 授權；www.cbc.gov.tw 531 次、ws.ndc.gov.tw 26 次請求，全部 200，無 403／429／挑戰頁；www.ndc.gov.tw／index.ndc.gov.tw（Cloudflare 403）0 次請求。間隔：平均每請求 3.5 秒，但 17:16:48～17:17:52 有三個程序並行（60 秒內合計 40 次），未全程維持「3.2 秒」。557 個原始檔 sha256 全部吻合。
- 央行初值 `cbc_m1b_m2_vintage.csv`：每月「金融情況」新聞稿的日平均 M1B、M2 年增率（2 位小數、未季調）與公布日；資料月 2007-07～2026-10 共 232 月、缺 0（2026-11 預定 2026-12-23 發布）。公布日皆在 M+1 月 18～31 日 →「M+2 月 1 日可用」232 月全成立。2011-01 新聞稿文字 M2 5.59 與表 5.5 不一致，取文字（對訊號無影響）。
- ⚠ 口徑：EF15M01＝日平均、EF17M01＝月底數。NEW-06 mlib.py／PREREG 第 36 行／SELECTION／FINDINGS 把 EF17M01 標為日平均，正式執行實際用月底數；MIX-03 經 new06_mlib_copy 同樣；NEW-06 posthoc 的「期底版」與 MON-41 gapup_margins.csv 的 eop_* 欄實際是日平均。
- 初值 vs 同口徑（EF15 日平均）修正值：2012-01 起 178 個月 M1B、M2 各自差 ≤0.005（純捨入，缺口差 ≤0.009）；實質修正只在 2007～2011 的 M2（最大 0.40、>0.2 共 9 月）。GAPUP 227 個執行日：初值訊號＝日平均修正值訊號（翻轉 0）。
- 初值（日平均）vs NEW-06 實際（月底修正值）：翻轉 24 個執行日（NEW-06 訓練 16、驗證 8；MIX-03 TRAIN 11、TUNE 5、OOS 8），全部由口徑造成；切換次數 44→38。清單見 COVERAGE.txt 第三節、agents/data_monitor/mon50/gapup_signals_mine.csv。
- 月底數初值：新聞稿不含、金融統計月報網頁無歷史各期 → 無歷史初值；`scripts/monthly_snapshot.py` 自 2026-12-06 起每月保存 EF15M01／EF17M01 當月版本。
- 景氣燈號初值 `ndc_signal_vintage.csv`：只有資料月 2024-01～2025-10 共 22 月（data.gov.tw 31564 月刊清單只列 22 期、停在 202511 期；更早的月刊與新聞稿只在被擋的 www.ndc.gov.tw）。與 ndc6099 修正值比：6 月差 ±1 分、燈號 0 次改變。`ndc_release_dates.csv`：2018-02～2026-10 公布日（無分數），10 個月落在 M+2 月。2008～2023 燈號初值仍「無合規來源」（NEW-08 PIT 關卡未解除）。
- 每月保存：`cd raw/ext_macro_vintage && python3 -I -B scripts/monthly_snapshot.py`（原始檔存 cbc|ndc/snapshots/<日期>/、整理表只追加）。注意：不要再跑 build_cbc_table.py 重建（會刪掉每月追加的列）；monthly_snapshot 的 EF15／EF17 註解口徑寫反，解析優先序與重建程式相反、無主機白名單（MON-50 勘誤，待資料席修）。
- 容量：ndc 106 MB（月刊 PDF）、cbc 33 MB；是否進 git（或改 LFS／只留 sha）由總監決定。
- 取代：第 195 行 MON-41 註記「初值待補」→ 日平均初值已補（本節）；月底數仍只有修正值。

### 補登（2026-12-06，DATA-07；MON-49 稽核有條件可用）：data_panel/panel_v2（舊 E3 面板修正版；原檔保留）
- 位置：research/tw_stock_selection/data_panel/panel_v2/（檔名同原檔：close_raw、open、high、value、adj、ret、flag、src .parquet、meta.json、delisted_unknown.json；
  另 BUILD_v2.txt、panel_v2.sha256）。程式：data_panel/scripts_v2/build_panel_v2.py、verify_panel_v2.py（CODE.sha256）。紀錄：agents/data_monitor/data07/；稽核：agents/data_monitor/mon49/。
- 使用規則：**新研究一律直接讀 data_panel/panel_v2；舊研究維持 data_panel/panel 以便重現**（原檔一個位元組未改，與 git HEAD 相同）。
  注意：restore_env.sh 仍把 data_panel/panel（原檔）複製到 scratchpad/panel；約 150 支程式讀 scratchpad/panel（字面 131 支＋組路徑 20 支），另 13 支讀題目內 raw/panel 副本，
  它們都還是原檔口徑。完整清單 agents/data_monitor/mon49/refs_panel_users.csv。
- sha256（前 8…後 4）：adj b94ad876…4805、close_raw e3ac089c…6ecc、flag 7292df35…3abe、high 156459c4…fede、open 098f7def…976e、ret e1e6e41b…acfa、
  src 328681b7…7975、value 49460519…5ab2、meta a00881d8…19ec、delisted_unknown 8912b162…c585（與原檔同）。重跑 build_panel_v2.py 輸出位元組相同（MON-49 實測）。
- 與原檔差異：
  1. 補 2024-01-02～02-05 共 25 交易日、24,901 格（1,001 檔有值；股池＝缺口兩側原檔有資料的 1,003 檔；來源 raw/tsd_extra/daily 上市官方日 K，src＝5 新代碼，只出現在這 24,901 格）；
     收盤／開盤／最高／成交值（元）對 tsd、s75 panel_cs 逐格差 0，收盤／成交值另對第二上游 MI_INDEX（joeyc）逐格差 0。
     除權息 8 筆用 TWT49U 官方參考價（flag 2）、減資 3432（2024-01-22，參考價 19.69，R −9.85%）用 twse_reduce 官方參考價（flag 3）；
     tsd 在「個股前一交易日無成交」後漲跌價差一律記 0（2023-11～2025-10 上市 927 例全為 0），這 44 格以最後收盤為參考價（flag 0）。
     4 檔存託憑證（9103、9105、9110、9136）原檔 2019-05-17～2025-09-23 整段無資料，不補。
  2. 刪 2018-01-13（週六）假列；46 檔 2018-01-15 報酬改以 01-12 為前收（tsd 漲跌價差 46/46 一致；只有 9110 值變 1.4327%→1.1429%；flag 45 格 3／1→0）。
  3. 2024-02-15 報酬改回單日（899 格；最大 |R| 65.6%→10.0%；2911、3308 依原規則改收盤／開盤，flag 3）；
     2024-03-18 有 92 格、2025-09-24 有 10 格跨個股缺列的報酬改以 2024-02-05 為前收（仍 flag 4；其中值改變 89＋10 格）。
  4. close_raw、open、high、value、src 在共同 5,585 列逐格相同；ret 993 格、flag 948 格只在上述預期格不同；
     adj 依原式全欄重算：2018-01-13 前逐格相同，之後 266,632 格只差浮點（相對 ≤1e-12），17,110 格實質不同（49 檔：假列 42 檔＋2762、2911、3308、3432、4588、6446、6906），
     每檔在最後更正點之後 v2/v1 為常數（相對離散 ≤5e-15）＝不含更正點的任一區間 adj 報酬與原檔相同（MON-49 抽 23,543 個區間差 ≤3e-15）。
- 仍有的已知限制（未修；沿自原檔）：
  a. 個股層級缺列：tsd 上市有成交、面板無列 2015～2025 共 39,844 格（342 檔；占同期有成交格成交值 0.53%；清單 agents/data_monitor/data07/v2_stock_level_missing_vs_tsd.csv.gz）。
     其中 16,450 格是 32 檔面板停在 2019-05-16、實際交易到 2021～2023 才下市（2019-05～2023 回測有存活者偏誤；清單 mon49/doubt1_panel_ends_early.csv）；
     4 檔存託憑證 6,154 格；2024-02-15～03-15 每日約 108～111 檔缺。洞後報酬多記 flag 0（多為 1 日洞）、flag 4 或 5。另 2007～2014 asoul 有成交而面板無列 317 格（10 檔）。
  b. 2024-02-15～2025-09-23 為 src 3（Yahoo 近似收盤）口徑：對官方收盤中位偏離 0.29pp／日，>2pp 4,142 格（1.1%）；
     沒有整段尺度不同的股票，但 25 檔有局部段偏離 >10%（221 格；如 2911 2024-02-15～02-27 ×1.39、3308 02-15～03-20 ×1.17、2607 2025-09-08～23 ×4.0、4414 2025-05～07 ×3.8、4763 2025-05～06 ×0.10），
     段邊界多被原規則 flag 3／5 擋下，少數漏網（例 2374 2025-09-08 −10.8%／09-17 +8.7%，官方 +0.1%／−2.6%；6120 2025-09-08 +10.1%，官方 −0.9%）。
  c. 6446 原檔 2019-05-15 有一列孤立的上櫃期資料；v2 2024-01-25（轉上市首日）記 flag 5、報酬空值。
- GOV-01 缺口登記 G01、G02 狀態：在 panel_v2 已修；data_panel/panel 依決定保留原狀。
