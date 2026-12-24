> 〔2026-12-24 註〕本檔保留作歷史紀錄；全專案資料以 agents/data_ops/DATA_MASTER_INDEX.md 為準，兩者不一致時以總表為準（不一致清單見 DATA_INCONSISTENCIES.md）。

# 上市櫃股票全資料目錄（D-301，資料組，2026-12-23 台北晚上）

**依據**
- 上游資料倉庫 `jb7k6295r7-bot/tw-stock-data`，commit **7e6e6ed4**，共 91,640 個檔。檔案清單在 `agents/data_ops/UPSTREAM_TREE_20261223.txt.gz`。
- 上游自己的兩份文件：`data/meta/_db_status.md`（2026-12-23 05:26 版）、`docs/READ_CONTRACT.md`。
- 每類資料只讀了 1 個樣本檔的表頭與體積。

**讀取方式與界線**
- 只經既有上游管道：scratchpad 的 tsd clone，用 `git show`／`cat-file`，lazy fetch 只抓樣本。
- 沒有讀上游的 `backtest/`、`crypto*`、`certs`，沒有讀禁讀路徑。
- 新資料在 MON 核對前不得用於回測。

**意外事件**：18:40 前後我用 `ls-tree -r -l` 想取得各檔體積，在 blob:none clone 上觸發了逐檔 lazy fetch，加上 git 自動 gc。發現後立即中止（約 205 批）。clone 的 HEAD 不變、沒有壞，那些物件只是多下載到 scratchpad clone。之後改為只用檔名清單，加上每類 1 個樣本。

## ① 每一類資料

**欄位說明**
- **性質**：官方＝上游逐日抓官方端點、照原欄轉存；第三方＝FinMind 等；整理＝上游自己推導或合併的檔。
- **本機副本**：`raw/tsd_extra/<資料集>` 與它停在哪一天。
- **使用**：研究倉庫 `agents/` 等處有幾支 .py 用到這個本機資料集（靜態搜尋，不含禁讀路徑）。

### 逐日類（`data/universe/`，2015-01-05 起，除另註）

| 上游路徑 | 內容（樣本表頭） | 上游起訖 | 市場 | 性質 | 本機副本（停在） | 使用 |
|---|---|---|---|---|---|---|
| universe/daily | 日 K：key, date, stock_id, name, market, OHLC, volume, amount, change, limit, shares, transactions, price_basis, last_price | 2015-01-05～2026-12-22 | 上市、上櫃、興櫃（興櫃自 2026-09-03） | 官方 | daily（12-11） | 約 107 支 |
| universe/inst、otcinst | 三大法人買賣超（逐股） | 2015-01-05～12-22 | 上市／上櫃 | 官方 | inst_twse、inst_tpex（12-11） | 25／11 |
| universe/margin、otcmargin | 融資融券（逐股） | 同上 | 上市／上櫃 | 官方 | margin_twse、margin_tpex（12-10） | 14／10 |
| universe/sbl、otcsbl | 借券賣出 | 同上 | 上市／上櫃 | 官方 | sbl_twse、sbl_tpex（12-10） | 9／7 |
| universe/per、otcper | 本益比、殖利率、股價淨值比 | 同上 | 上市／上櫃 | 官方 | per_twse、per_tpex（12-11） | 29／5 |
| universe/instamt、otcinstamt | 法人買賣金額（全市場） | 上市 2015 起；上櫃 2017-01-03 起 | 上市／上櫃 | 官方 | instamt_*（12-11） | 2 |
| universe/marginmkt | 融資融券全市場彙總 | 2015 起 | 上市 | 官方 | marginmkt_twse_market（12-10） | 6 |
| universe/marginratio | 個股融資融券成數調整 | 2015 起 | 上市 | 官方 | marginratio_notices_twse（12-10） | 2 |
| universe/breadth | 漲跌家數 | 2015 起 | 上市 | 官方 | breadth_twse（12-11） | 7 |
| universe/chtm | 上櫃分盤／變更交易／管理股票 | 2015 起 | 上櫃 | 官方 | chtm_tpex（12-11） | 10 |
| universe/fulldelivery | 變更交易（全額交割） | 2015 起 | 上市 | 官方 | fulldelivery_twse（12-11） | 32 |
| universe/tib | 創新板名單 | 2022-09-22 起 | 上市 | 官方 | tib_twse（12-11） | 1 |
| universe/stophalt | 停止買賣名單 | 2026-09-11～11-17 | 兩市 | 官方 | stophalt（11-17） | 4 |
| universe/otcexright | 上櫃除權息 | 2008-01-10～12-23 | 上櫃 | 官方 | otc_exright（12-11） | 23 |
| universe/otcreduce | 上櫃減資 | 2013-01-16～11-30 | 上櫃 | 官方 | otc_reduce（11-30） | 12 |
| universe/otcparvalue | 上櫃面額變更 | 2019-09-09～2026-08-31 | 上櫃 | 官方 | otc_parvalue（08-31） | 6 |
| **universe/pricelimit** | 上市漲跌停價：date, stock_id, limit_up, limit_down, open_base, prev_close, prev_open_base, last_trade_date（每日約 82 KB） | 2015-01-05～12-22，2,917 檔 | 上市 | 官方 | **沒有** | — |
| **universe/otcpricelimit** | 上櫃次日漲跌停：date, stock_id, close, next_limit_up, next_limit_down（每日約 36 KB） | 同上 | 上櫃 | 官方 | **沒有** | — |
| **universe/daytrade、otcdaytrade** | 當沖：date, stock_id, flag, shares, buy_amt, sell_amt（每日約 31～49 KB） | 2015 起；上市 1,229 檔、上櫃 2,708 檔 | 上市／上櫃 | 官方 | **沒有** | — |
| **universe/exright** | 上市除權息（2026-09-13 起改為 10 欄） | 2015-01-05～12-23，1,819 檔，事件型 | 上市 | 官方 | **沒有**（e50_tr_official 與 C4-D 直接讀上游） | e50、C4-D |
| **universe/reduce** | 上市減資 | 2015-01-23～12-21，225 檔 | 上市 | 官方 | **沒有**（raw/twse_reduce 是另行整理的檔） | — |
| **universe/parvalue、etfsplit** | 上市面額變更；ETF 分割 | 2020-08 起；2024-12 起 | 上市 | 官方 | **沒有** | — |
| **universe/capital** | 公司基本資料（股本、產業別、地址） | 12 個快照 | 兩市 | 官方開放資料 | **沒有** | — |
| universe/esb | 興櫃逐檔（檔名是代號） | 3 檔 | 興櫃 | — | 不需要 | — |

### 2015 年以前（`data/early/`）

| 上游路徑 | 內容 | 起訖 | 市場 | 性質 | 本機副本 | 使用 |
|---|---|---|---|---|---|---|
| **early/daily** | 日 K（欄位同 universe/daily；每日約 168 KB） | 2004-02-11～2014-12-31，2,712 檔 | **上市 2004-02-11 起；上櫃 2007-07-02 起**（樣本：07-02 上櫃 826 列、06-29 沒有上櫃） | 官方 | **沒有**；研究用的是 Asoul（上市，第三方）與 ext_tpex_hist（上櫃，官方） | — |
| **early/exright** | 上市除權息 | 2003-05-05～2014-12-26，1,382 檔 | 上市 | 官方 | **沒有** | — |
| **early/reduce** | 上市減資 | 2011-01-25～2014-12-10，76 檔 | 上市 | 官方 | **沒有** | — |
| early/inst、instamt、marginmkt、otcmargin、per、otcper | 法人、融資融券、本益比（2015 年以前） | 2004～2014，起日各異 | 兩市 | 官方 | 有（*_early），停在 2014-12-31 | 11 支等 |
| early/otcinst | 上游狀態「✗ 有問題」，只有 1 檔 | — | 上櫃 | — | 沒有 | — |
| early/revenue | 月營收彙總 | 2003-01～2014-12 | 兩市 | 上游轉存 MOPS | 有（revenue_raw/first/early） | S154 等 |

### 月營收、財報（`data/mops/`、`data/meta/`）

| 上游路徑 | 內容 | 起訖 | 性質 | 本機副本 | 備註 |
|---|---|---|---|---|---|
| mops/revenue_hist | 月營收彙總（上市、上櫃、興櫃） | 2015-01～2026-11 | 上游轉存 MOPS | 有（revenue_raw/first/mops/revenue_hist，427 檔）；上游一樣 427 檔，看起來已到最新 | 2015 年後**沒有任何已下市公司**（上游 README） |
| mops/revenue | 當期月營收 | 2026-07～11 | 同上 | 有 | — |
| meta/revenue_seen | 月營收逐次抓取首見：stock_id, market, part, revenue | 2026-09 起，55 檔 | 上游自己記的首見時點 | 有（first/meta/revenue_seen） | 只從 2026-09 起 |
| **meta/revenue_filed** | **月營收申報日與時分秒**：filed_date, filed_time, stock_id, name, market, period | **2013-01～2026-12，168 檔（檔名＝申報月）** | MOPS「公告快易查」 | **沒有** | 見 ② |
| curated/revenue_delisted（＝meta/revenue_delisted） | 已下市普通股月營收 | 2013-01～2026-08 | 第三方 FinMind | 有（raw/alt/upstream_revenue_delisted/20261223，D-298） | — |
| mops/fs_hist、bs_hist、fin_hist、rd_hist | 季財報（損益、資產負債、財務比率、研發） | fs、bs 2015Q1～2026Q2；fin、rd 2013Q1～2026Q3 | 官方 | bs_hist、rd_hist 有；**fs_hist、fin_hist 沒有** | — |
| meta/fs_xbrl | XBRL 季營收等（含已下市） | 2013～2026 | 官方 | 有 | — |
| meta/filing_dates.csv | 財報申報日 | 2013～2026 | 官方 | 有 | 37 支 |
| mops/news | 重大訊息 | 1998～2026，30 檔 | 官方 | 沒有 | — |

### 名單、事件、對照類（`data/meta/`、`curated/`）

| 上游路徑 | 內容 | 性質 | 本機副本 |
|---|---|---|---|
| **meta/delisted.csv** | 終止上市櫃清單：上市 265、上櫃 240，1997-10～2026-11 | 官方端點彙整（上游「不吃日期參數，回全部」） | **沒有**（只用 git 讀過；官方上市清單另存在 raw/official） |
| **meta/otc_delist_reason/** | 上櫃終止原因：delist_date, stock_id, name, reason_code, reason_label, rule_text（約 46 KB） | 官方條文對照 | **沒有** |
| meta/otc_to_twse.csv、emerging_to_otc/ | 轉市場對照 | 整理 | 沒有 |
| meta/stocks.csv | 全代號主檔（first_seen／last_seen、market） | 整理 | 沒有 |
| **meta/industry_hist/** | 產業別歷史，例如 twse_id_notes：effective_date, stock_id, name, id_note | 官方＋整理 | **沒有** |
| meta/suspend.csv、suspend_twse.csv、halt_spans.csv、longhalt.csv | 暫停交易、長期停牌 | 官方＋整理 | 沒有 |
| meta/disposal.csv、attention.csv | 處置、注意股（2010～2026） | 官方 | 沒有（C4-D 另抓官方） |
| meta/otc_exright_official.csv、otc_exright_history.csv、otc_reduce_history.csv、otc_parvalue_history.csv、par_change.csv、par_timeline.csv、exright_pre.csv、twse_change_x.csv | 除權息、減資、面額歷史 | 官方＋整理 | 沒有（本機另有 ext_tpex_hist 官方 exDailyQ） |
| meta/capital.csv、industry.csv、sectors.csv、shares_official_tpex.csv、margin_membership.csv、treasury_buyback.csv、tdcc_level(s).csv | 基本資料、對照 | 官方＋整理 | 沒有 |
| meta/calendar_twse.csv、calendar_tpex.csv、holiday_*.csv；data/holiday/（官方休市頁 html） | 交易日曆、休市表 | 官方 | 本機另存官方休市表（raw/official） |
| curated/ 其他：foreign_holding、insider_*、placement_detail、seo_cb_events、takeover_events、mops_ezsearch、manual_reduce_*、twse_reduce_early、otc_reduce_early、tw50、market_turnover、ndc_signal | 外資持股、內部人、私募、增資與 CB、公開收購、董監等 | 多為官方，部分整理 | 沒有 |
| meta/_*.md／_*.csv（約 70 個） | 上游自己的探測與稽核紀錄 | 上游內部 | 不需要 |

### 衍生與其他

| 上游路徑 | 內容 | 性質 | 本機 |
|---|---|---|---|
| data/stocks、stocks_inst、stocks_margin、stocks_per | 逐檔轉置庫，各約 2,100～3,100 檔 | 上游衍生（由日檔重建） | 不需要，可由日檔重建 |
| data/adj | 還原因子，2,397 檔；上櫃那部分走 FinMind | 整理＋第三方 | 沒有 |
| data/history | 大盤加權指數 1990 起、上櫃指數等，99 檔 | 官方 | 沒有 |
| data/dividend、latest、extra | 少數個股的整理或最新快照 | 整理 | 不需要 |
| data/tdcc、tdcc_hist | 集保股權分散 | 官方＋使用者提供封存 | 有（12-04） |
| data/crypto*、backtest、certs、.github | 與台股個股無關 | — | 不納入 |

## ② 缺口表：要「所有資料」還缺什麼

| # | 缺口 | 現況 | 上游有沒有 | 能不能補、怎麼補 |
|---|---|---|---|---|
| G1 | **官方第二來源**（日 K、除權息、月營收的歷史獨立比對） | 歷史只有單一來源；本機 N 與上游 MOPS 彙總逐位相同，很可能同源 | 沒有：上游也是單一抓取路徑 | 只能向官方抓（證交所、MOPS 被 WAF 擋，D-278）。**目前補不到** |
| G2 | **2013～2014 下市公司的月營收** | 9 家完全沒有；2015～2018 下市的 31 家缺 2013～2014 的月份 | 沒有：revenue_hist 2015 後沒有下市公司；revenue_delisted 只收 last_seen ≥ 2015；early/revenue 只到 2014-12，但不含 2013～2014 下市者（⑤ 實算） | meta/fs_xbrl 有含下市公司的季營收，只能推到季；或連網找 MOPS 當期頁封存。**目前補不到月資料** |
| G3 | **2004-02 以前的日 K** | 本機上市從 2007-01（Asoul）起 | 沒有：early/daily 從 2004-02-11 起 | 上游沒有。官方 MI_INDEX 被擋。**補不到**；不過 early/daily 可以把上市往前補到 2004-02-11（③ B 類） |
| G4 | **上櫃 2015 年以前的日 K** | 本機有官方 ext_tpex_hist，2007-07-02～2014-12-31 | **有**：early/daily 含上櫃，自 2007-07-02 起，與本機起日相同 | 可以當第二份副本與 ext_tpex_hist 比對；但兩者同為官方來源 |
| G5 | **終止上櫃官方清單** | 6.1 用「最後交易日」近似 | 有 meta/delisted.csv（上櫃 240 家）＋ otc_delist_reason（含條文）：官方端點彙整 | ③ 收進來；交 MON 判斷能否取代近似 |
| G6 | **月營收公告日** | 已下市營收檔沒有公告日 | meta/revenue_filed 有**申報日＋時分秒**（2013-01 起，「公告快易查」） | **只能解決現存公司**：抽 2013-06、2016-06、2021-06 三個月，已下市（後來終止）的上市公司幾乎都不在檔內（0/83、1/68、1/30）。所以它和彙總頁一樣有存活者偏誤，**解決不了已下市營收的公告日**。revenue_seen 只從 2026-09 起，是首見時點，不是申報日 |
| G7 | 上市除權息 2008～2014 的官方檔 | 本機只有第三方鏡像 twt49u（2014 起） | **有** early/exright（2003-05 起，官方） | ③ 收進來 |
| G8 | 上市減資、面額、ETF 分割原檔 | 本機 raw/twse_reduce 是整理檔 | 有 universe/reduce、parvalue、etfsplit、early/reduce | ③ 收進來 |
| G9 | 漲跌停價、當沖 | 本機沒有，自己用規則算 | 有 pricelimit、otcpricelimit、daytrade、otcdaytrade | ③ 收進來 |
| G10 | 產業別歷史、轉市場、停牌與下市分辨 | 本機沒有 | 有 industry_hist、otc_to_twse、longhalt、halt_spans | ③ 收進來（小檔） |
| G11 | 興櫃歷史 | 不在研究範圍 | 2026-09 起才有 | 不補 |
| G12 | 分點進出 | 沒有 | 上游判定不可行 | 不補 |

## ③ 補齊本機副本的計畫

**A. 既有類別補到上游最新**
- 做法：用原工具 `raw/tsd_extra/update_daily.py`。它只抓有變動的 blob，按月分檔重寫，並更新各年的 SHA256SUMS、_sources.tsv 與總表 manifest.json。
- 先跑到 scratchpad 複本，檢查 `_revisions.tsv`：上游若改了已有日期的舊檔，另列差異清單、不直接覆蓋。檢查完，再把只含新日期的結果放回本機副本。
- 量：每類約 7～8 個交易日（12-12～12-22）。日 K 每天約 0.2 MB parquet，全部類別合計估計 < 10 MB。

**B. 新增類別**（只收與上市櫃個股直接相關、體積小的；單檔 < 5 MB）
- 估計值：上游 CSV 樣本體積 × 檔數；parquet 壓縮比照既有 daily（約 1:8～1:10）。存放前會再報實際體積。

| 類別 | 上游檔數 | 上游 CSV 約 | 本機 parquet 估計 |
|---|---|---|---|
| pricelimit | 2,917 | 240 MB | 25～35 MB |
| otcpricelimit | 2,917 | 100 MB | 10～15 MB |
| daytrade＋otcdaytrade | 3,937 | 140 MB | 15～20 MB |
| exright＋early/exright | 3,201 | 小 | < 3 MB |
| reduce、early/reduce、parvalue、etfsplit | 約 325 | 小 | < 1 MB |
| early/daily | 2,712 | 455 MB | 50～70 MB |
| meta/revenue_filed | 168 | 約 15 MB | 2～3 MB |
| delisted.csv、otc_delist_reason、industry_hist、otc_to_twse、longhalt、halt_spans、stocks.csv | 少量 | < 5 MB | 原檔 gzip 存 |
| **合計** | | | **約 110～150 MB**，低於 300 MB 上限 |

- **暫不收**：
  - stocks*、adj：衍生，可重建；adj 又含 FinMind。
  - fs_hist、fin_hist：季財報，另案。
  - mops/news、curated 的內部人、私募等：非本題。
  - capital：快照、大檔。
  - crypto、backtest、certs。

**C. 存放方式**
- 逐日類照既有格式：`raw/tsd_extra/<名稱>/<年>/<YYYY-MM>.parquet`，附 SHA256SUMS、_parts.tsv、_sources.tsv，manifest.json 加一項。
- 小名單類照 revenue_raw 的做法存原檔 gzip（first／rev），附來源 blob sha。
- 大類（例如日後若要 stocks*、adj）只存檔名清單與 blob sha，需要時再取。
- 新類別要在 update_daily.py 加資料集定義（同一支工具、同一種寫法）。這是改工具，不是改任何策略程式。

**D. 對現行例行程式的影響**
- 補日期只會在 `raw/tsd_extra/daily` 等目錄增加 12-12 以後的列。
- 讀這些目錄的現行程式：
  - S158 監測、coverage_calc：會多看到新日期；舊日期的值不變的話，舊輸出就不變。
  - 每日回測（audit_daily/daily_check.py）與網站正式管線：不讀 tsd_extra（D-292 6.5），不受影響。
  - C4-D：讀自己的複本，不受影響。
- 補完會在 commit 前用 `update_daily.py --verify` 驗 sha256。舊日期列逐位比對，必須相同。

## ④ 執行結果（2026-12-23 台北 19:10～19:30）

MON 提醒之後，做法從「直接更新 raw/tsd_extra」改為「**只追加到新路徑**」，既有檔一律不動。

**前後雜湊比對**
- 比對範圍：raw（不含 git clone 與新增的三個目錄）、data_panel、倉庫外 5 檔，共 18,669 檔，外加 scratchpad 上游 clone 的 HEAD 與 tree。
- 補前雜湊在 BASELINE_HASHES_20261223.txt。批次 1、批次 2 完成後各重算一次，**兩次都逐檔相同**。
- 每日回測（audit_daily/daily_check.py）：另存一份副本，只把暫存區與 log 改到 scratchpad，不寫正式 log。結果 **PASS**：48.86%、381 筆、淨值逐日差 0、中位數 46.42%。

| 批次 | 內容 | 新路徑 | 到哪一天 | 體積 |
|---|---|---|---|---|
| 1 | 既有 34 類補到上游 7e6e6ed4 | raw/tsd_extra_inc/7e6e6ed4 | daily、inst 等到 2026-12-22；margin、sbl 從 12-11 補起；otcexright 到 12-23；tdcc 到 12-18；revenue_raw 新增 6 檔、改版 8 檔（存 rev/） | 3.4 MB |
| 1 | 上游改了既有日期的檔（2026-12-11 的 daily、inst、otcinst、instamt、otcinstamt） | raw/tsd_extra_rev/7e6e6ed4（附 REVISIONS.tsv、DIFF.csv） | — | 0.26 MB |
| 2a | pricelimit_twse／tpex、daytrade_twse／tpex、events_raw（上市除權息、減資、面額、ETF 分割）、revenue_filed、meta_lists（delisted.csv 等 7 項） | raw/tsd_extra_new/7e6e6ed4 | 2026-12-22（事件與名單截至 7e6e6ed4） | 80 MB |
| 2b | daily_early（上市 2004-02-11 起；上櫃 2007-07-02 起） | 同上 | 2014-12-31 | 77 MB |

- 合計新增約 161 MB，低於 300 MB 上限。
- 2026-12-11 的上游改版內容：
  - daily：1,379 列只是 shares 欄由空白補上值；
  - inst_twse：22 列投信等數字更正，另多 3 檔；
  - inst_tpex：8 列更正；
  - instamt 兩類：全市場合計更正。
  要不要改用新版，由 MON 核定。
- 讀新資料時，要把 raw/tsd_extra 與 raw/tsd_extra_inc／tsd_extra_new 一起讀。依 D-278，MON 核對前不得用於回測。

## ⑤ D-309 更正與後續（2026-12-23 台北 19:50 以後）

**① 更正**
- **當沖資料的實際起訖**：③ 與 ④ 把 daytrade 寫成「2015～2026-12-22」是錯的。已同步改 raw/tsd_extra_new/7e6e6ed4/README.md。

  | 類別 | 實際有資料 | 缺 | 判定 |
  |---|---|---|---|
  | daytrade_twse（上市） | 2015-01-05～2019-12-31（每年 242～247 日）＋2026-12-15～12-22（6 日） | 2020-01～2026-12-14 上游沒有 | **暫不開放**（MON） |
  | daytrade_tpex（上櫃） | 2015～2025 每年 239～247 日 | 2026 年只有 26 日 | **暫不開放** |

- **npz 雜湊不同的原因**：EXT_PATHS 第四節寫成「zip 內含寫入時間」，這不正確。
  - MON 在不同時間重跑，得到的雜湊與資料組相同（44564a06…、ead51061…），所以重建結果是穩定的。
  - 差異比較可能來自原快取建立時的 numpy／zlib 版本不同。
  - 結論不變：逐陣列相同。新雜湊可以當日後重建的核對值。
  - 第③點的 s75、s154 重建，連檔案雜湊都和現有快取相同，也支持這個解釋：同一環境重建是逐位元穩定的。

**② 對帳計畫**（只核筆數與數值，不算報酬；完成前都不開放）

| 類別 | 對照 | 鍵與比對欄 | 判定門檻與做法 |
|---|---|---|---|
| events_raw 減資 | raw/twse_reduce/twse_reduce_events.csv（整理檔）；raw/tsd_extra/otc_reduce（上櫃） | (恢復買賣日, 代號)；停止前收盤、恢復參考價（0.01） | 鍵的聯集逐筆列出只在一邊有的；兩邊都有的相符率照 6.1。2011～2014 只有官方原檔一邊，記「單一來源」 |
| events_raw 面額變更、ETF 分割 | raw/tsd_extra/otc_parvalue；e50_tr_official 的分割事件（0050 2025-06-18） | (日期, 代號)；參考價 | 同上。ETF 分割要和 0050 事件檔一致，否則停 |
| events_raw 除權息 2003～2014 | 本機只有 twt49u 鏡像（2014 起）；2003～2013 沒有第二份 | (日期, 代號)；前收、參考價、息值 | 2014 年對 twt49u；2003～2013 記「單一來源（官方原檔）」，評等最高有保留 |
| revenue_filed 申報日 | revenue_raw/meta/revenue_seen（2026-09 起首見時點）；N0 營收月份 | (營收月, 代號)；申報日 ≤ 首見日 | 先定規則：晚於次月底 1 個月以上的申報日視為「不明」（MON 推定是更正日蓋過首次申報日），列筆數；2026-09 起逐筆核「申報日 ≤ 首見日」。不用於已下市公司 |
| industry_hist 產業別歷史 | meta_lists 的 stocks.csv、日 K name；raw/tsd_extra 沒有對照 | (生效日, 代號)；產業代碼 | 只作揭露，不用於選股（MON）。列出已下市公司只有公告段的家數 |

**④ 現行面板 2007～2014 缺價格的 49 家、19,024 個股日**
- 清單在 agents/data_ops/PX_GAP_2007_2014.csv，每家一列：代號、名稱、缺口起訖、缺口天數、原因、官方早期檔的起訖與列數、是否齊全、缺幾天。
- 口徑：官方 daily_early 上市列（四碼普通股、收盤 > 0）中，現行 S75 連續面板（scratchpad/s75/cache_cont/panel_cs.npz）沒有收盤的個股日。與 MON 第五節的數字相同：19,024 個股日、49 家。
- 原因分兩種：
  - 面板有這個代號欄、但收盤為空：41 家、15,462 個股日；
  - 面板根本沒有這個代號欄：8 家、3,562 個股日，即 1107、2341、2381、2396、2479、3053、3080、3142。〔2026-12-24 更正：前一版誤寫 4733，應為 3080；PX_GAP_2007_2014.csv 本身正確〕
- 依缺口開始年份分：2007 年 9,418、2008 年 8,239、2009 年 374、2010 年 993 個股日。
- 官方早期檔是否齊全：43 家在官方首末日之間每個交易日都有列。6 家有缺日，多半是停牌期間沒有列：1107（13 日）、2341（34）、2381（7）、2479（10）、3053（34）、6226（8）。
- 處理：不改現行面板。日後要補，須立 DATAVER-PX 新版本，經 MON 核、總監准用後才可算報酬（MON 第五節）。
