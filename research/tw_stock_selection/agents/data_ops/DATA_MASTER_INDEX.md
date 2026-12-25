# 資料總表（DATA_MASTER_INDEX，資料組，2026-12-24 台北晚上，今日版）

本表是全專案資料的總目錄。舊的 DATA_CATALOG.md、LOCAL_DATA_INVENTORY.md、EXT_PATHS_20261223.md、OPS_INVENTORY.md、DATAVER_COVERAGE_GAPS.md 都保留，**與本表不一致時以本表為準**。

**怎麼量的**
- 雜湊是今天實測（agents/data_ops/data_master_hash.py，sha256 835a53b80109…；輸出 DATA_MASTER_HASHES.json）。
  - 單檔：sha256。
  - 資料夾：dir_digest＝把每個檔的「相對路徑<TAB>sha256」排序串接後再算一次 sha256。表中只寫前 12 碼。
  - 全部串流讀取，149 秒。
  - 不讀 runs.jsonl、__pycache__、.git；git clone 只記 HEAD。
- 起訖、筆數取自各資料夾的 manifest.json、DATAVER 說明檔或既有盤點，本次沒有逐列重算；要載入大檔的核對排 12-25（見 DATA_VOLATILE.md 與文末「還沒核到」）。
- 不連網；沒有改任何資料檔或已入帳的說明檔；沒有讀禁讀路徑。

**欄位與代號**
- **存放**：
  - R＝研究倉庫內、git 追蹤、已在 GitHub 分支 claude/trusting-thompson-f9wa47；
  - RI＝研究倉庫內，但被 .gitignore 排除，不在雲端；
  - C＝封存 clone（raw/ 下，blob:none 部分複製，被 .gitignore 排除）；
  - S1＝工作階段暫存 /tmp/claude-0/-home-user--/4a4e…/scratchpad；
  - S2＝工作階段暫存 /tmp/claude-0/-home-user/4a4e…/scratchpad；
  - X＝研究倉庫外的本機 clone（/home/user/<他人>/…）。
- **來源**：官＝官方；上＝上游倉庫 jb7k6295r7-bot/tw-stock-data 轉存官方；三＝第三方；整＝本中心整理或推算。
- **帳本**：governance/trial_registry.csv 的序號。DATAVER 說明檔在 agents/data_ops/dataver/。

## 一、日 K

| 內容 | 路徑 | 上市 | 上櫃 | 筆數／檔數 | 實測雜湊 | 來源 | 帳本 | 誰讀 | 已知缺口與限制 | 最後更新 | 存放／遺失時重建 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 上市日 K 2007～2015H1（Asoul） | raw/pre2015/ | 2007-01-02～2015-06-30 | — | 4 檔 29.5 MB | 5f444f0e4c0e | 三 | 序 399 PX-N0 的原料 | s75 build_panel.py | 49 家 19,024 個股日缺價（PX_GAP_2007_2014.csv） | 11-24 | R |
| 上櫃日 K 2007～2014（官方） | raw/ext_tpex_hist/ | — | 2007-07-02～2014-12-31 | 2,141 檔 118.8 MB | 068b6e6638b1 | 官 | — | S16、上櫃研究 | 2015 年起不在這裡 | 12-06 | R |
| 官方日 K（上游轉存）2015 起 | raw/tsd_extra/daily/ | 2015-01-05～2026-12-11 | 同左 | 5,795,865 列、181 檔 130.4 MB | 9d8619058370 | 上 | — | S158 監測、coverage_calc、MON 核對 | 停在 12-11；12-14～12-22 在增量夾 | 12-11 | R；raw/tsd_extra/update_daily.py |
| 同上增量 | raw/tsd_extra_inc/7e6e6ed4/daily/ | 2026-12-14～12-22 | 同左 | 19,625 列 | 55352e9422f3 | 上 | — | 同上（要與上一列併讀） | MON 核前不得用於回測 | 12-23 | R |
| 同上 12-11 上游改版 | raw/tsd_extra_rev/7e6e6ed4/ | 12-11 | 12-11 | 18 檔 | b20cccaa1b9e | 上 | — | — | 只是 shares 欄補值等，待 MON 定 | 12-23 | R |
| 官方早期日 K | raw/tsd_extra_new/7e6e6ed4/daily_early/ | 2004-02-11～2014-12-31 | 2007-07-02～2014-12-31 | 3,598,052 列 77.5 MB | 262e5286f248 | 上 | PX-U1 的來源 | build_px_u1.py | 2004-02-11 以前沒有 | 12-23 | R |
| 封存 clone（網站與引擎的日 K 原料） | raw/jb7k6295r7-bot_tw-stock-data/ | data/universe/daily 2015-01-05～2026-12-03 | 同左 | 3,730 物件、pack 228 MB | HEAD 3223a615bf58 | 上 | 序 410 PX-OFF-N0、序 399 的原料 | cslib._git_blobs（正式管線、eng 快取、創新板標記） | 淺複製；上游已改寫歷史（scratch tsd clone 也只有 1 個 commit），**3223a61 能否從 GitHub 取回未證實** | 12-03 | **C（不在雲端）**；見 CLOUD_PRESERVATION |
| 上游倉庫 clone | S1/tsd | 全部 | 全部 | 92,784 物件、pack 1.5 GB | HEAD 1da47b55a5ef（2026-12-23 21:21 UTC） | 上 | — | 資料組讀上游 | 淺複製 1 個 commit；先前文件寫的 7e6e6ed4 已不是 HEAD | 12-23 | S1；remote github.com/jb7k6295r7-bot/tw-stock-data |
| data_panel 面板 | data_panel/ | 2005～2026 | 有 | 29 檔 296.4 MB | b67f663876e9 | 整 | 序 399 原料 | s75、s154 build | 最低價、量缺（PX-N0 10 (2)） | 12-06 | R |
| PX-N0 第一份連續面板 | S2/s75/cache_cont/ | 2007-01-02～2026-10-30 | 只含曾上市代號 | 3 檔 91.2 MB | 1d557b3766e5（panel 77a6aeee7c54） | 整 | **序 399** ＋ERRATA（序 413） | S75／long_base_v3、R2008、S-SURV 主跑 A | 同上 49 家缺價 | 12-18 | S2；agents/data_ops/rebuild_s75_s154.py（約 1 分鐘，逐位元相同） |
| PX-N0 第二份延伸面板 | S2/s154/cache_ext/ | 2005-01-03～2026-10-30 | 同上 | 4 檔 113.2 MB | e4d7c84cca48（panel e631a6710c2b） | 整 | 序 399 | S154、20 年嚴格版、S-SURV 主跑 B | 同上 | 12-18 | S2；同上 |
| 樣本內快取（官方日 K 2015 起） | S1/eng/cache/（S2/s75/cache_is 是同內容副本） | 2015-01-05～2026-10-30 | 有 | 3 檔 78.5 MB | b91d3e6a3c14（panel e88c2642758d） | 上 | 序 399 原料 | s75 build_panel | — | 11-27 | S1；備份 raw/ext_vendor/scratchpad_eng_cache（24 檔，cafff6cef759）＋rebuild_eng_panel.py／rebuild_eng_aux.py |
| 正式管線面板快取 | S1/offfix/cache/ | 2015-01-05～2026-11-24 | 有 | 3 檔 101.8 MB | a3f3a0d8612f（panel 650079605913） | 上 | **序 410 PX-OFF-N0** | 網站正式管線 run_official.py | 只看形狀不看內容 | 11-24 | S1；rebuild_offfix_panel.py（55 秒，需封存 clone） |
| 短期面板（parquet） | S1/panel/ | — | — | 10 檔 137.1 MB | 37df2c338017 | 整 | — | short_term/stlib | 與 data_panel/panel 同名檔，是否逐位元相同待 12-25 核 | 11-24 | S1 |
| PX-U1 補丁 | agents/data_ops/dataver/PX-U1/ | 2007～2014 補 19,024 格 | — | 9 檔 | 9fac125a1c61 | 整（官方早期日 K） | **序 400**（只限另行登記的揭露題） | 目前沒有題目可用 | 不得用於 R2008、S-SURV、現行規則、網站、確認題 | 12-24 | R |
| 漲跌停價 | raw/tsd_extra_new/7e6e6ed4/pricelimit_twse／_tpex | 2015-01-05～12-22 | 同左 | 3,295,224／2,492,948 列 | bb8c7e624b23／975eca1f814f | 上 | — | 尚無 | MON 核前不得用 | 12-23 | R |
| 當沖 | 同上 daytrade_twse／_tpex | 2015～2019 ＋ 2026-12-15～22 | 2015～2025 | 944,634／1,646,776 列 | 9591d5d7c0f6／ebf97475fd6a | 上 | — | 暫不開放（MON） | 上市 2020-01～2026-12-14 上游沒有 | 12-23 | R |

## 二、月營收

| 內容 | 路徑 | 涵蓋 | 筆數 | 實測雜湊 | 來源 | 帳本 | 誰讀 | 已知缺口 | 存放／重建 |
|---|---|---|---|---|---|---|---|---|---|
| 現用檔 N0 | X /home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv；保全 raw/ext_vendor/niklavsd/（分割 4 檔）、raw/revenue_strategy/tw_revenue_ae3126d.csv.gz | 2005-01～2026-09，上市＋上櫃 | 398,585 列 | 02657e7c4157（三處內容相同） | 三（NiklavsD 抓 MOPS 彙總頁） | **序 390** ＋ERRATA、ERRATA2（序 412） | stlib.REV_CSV：正式管線、S75、S154、GOV07c、S158 | 2013 年以後下市公司幾乎沒有（2013 年 1.8%）；2018-10 上櫃缺 | R（兩份保全） |
| U1 併檔 | dataver/REV-U1/ | 2005-01～2026-09 | 407,055 列（補 8,470） | 3ee6c9f01472 | 整（N、T、R、A、L、F 六源） | **序 391** | S-SURV 主跑 A | 仍缺 44 家（排除 KY／DR）1,147 個公司月 | R；build_rev_union.py |
| U2 併檔 | dataver/REV-U2/（分割 2 檔） | 2003-01～2026-09 | 434,875 列 | 396f4b98a26d | 整 | **序 392** | S-SURV 主跑 B | 同上 | R；同上 |
| 併檔旁檔 | dataver/union_20261223/ | — | 3 檔 | c49e1814c258 | 整 | 序 391、392 附件 | MON | — | R |
| S154 延伸營收檔 | S2/s154/cache_ext/tw_revenue_ext.csv（S2/s158_cache_w/c/ 同檔） | 2003-01～2026-09 | — | 7f6df7de1034 | 整 | — | S154、S158 | — | S2；rebuild_tw_revenue_ext.py（逐位元相同） |
| 上游 MOPS 彙總（T） | raw/tsd_extra/revenue_raw/（＋inc 增量） | 2003-01～2026-11，上市、上櫃、興櫃 | 810 檔 | d360b774d957／931497e8a65b | 上 | U1 來源 T | build_rev_union.py | 2013 年起只列現存公司 | R |
| 申報日與時分秒 | raw/tsd_extra_new/7e6e6ed4/revenue_filed/ | 2013-01～2026-12 | 169 檔 | a7a64821172c | 上（公告快易查） | — | 尚無 | 只含現存公司 | R |
| taiwanan（A） | agents/o_rev_survivorship/src_taiwanan.csv | 2015-01～2019-08 | — | 6eacc673463e | 三 | U1 來源 A | build_rev_union.py | — | R |
| FinMind 下市公司（F） | raw/alt/upstream_revenue_delisted/20261223/ | 2013-01～2026-08 | 8,358 列 | 8918778b0217 | 三（上游 curated） | U1 來源 F | 同上 | 2015～2018 年下市的公司一家都沒有；可能是重編值 | R |
| MOPS 上櫃彙總頁原檔 | raw/ext_vendor/chijiun_mops_monthly/ | 2003～2026-09 | 277 檔 | c5781b78bdfb | 官（他人存檔） | — | coverage_local_union.py | 上市頁沒有 | R |
| 2018-10 上櫃補洞 | agents/s16_surge_otc/rev_patch_otc_201810.csv＋raw/ext_vendor/chijiun/（原始頁） | 2018-10 | 616 列 | 011f0b0acced／113f529ab368 | 官 | — | s16lib.py | — | R |
| leochen MOPS 當月頁（L） | X /home/user/leochen0727/…/mops_html（100 檔，未收） | 2024-05～2026-05 | — | 逐檔雜湊在 ext_uncollected_hashes_20261223.csv | 官（事後重產生的頁） | U1 來源 L | build_rev_union.py | 不在倉庫 | X；可依 URL＋commit 取回 |
| 季報推月營收評估 | agents/data_ops/DELISTED_REVENUE_OPTIONS.md／.json | 2013～2026 | — | bd191c21ca46（json） | 整 | — | — | 只算筆數 | R |

## 三、除權息與減資

| 內容 | 路徑 | 涵蓋 | 筆數 | 實測雜湊 | 來源 | 帳本 | 誰讀 | 已知缺口 | 存放 |
|---|---|---|---|---|---|---|---|---|---|
| 上市除權息 TWT49U | raw/twt49u/ | 2014-01～2026-12（2026-11 起官方，其餘第三方鏡像） | 158 檔 | a893090c3ced | 三＋官 | **序 393 DIV-N0**＋ERRATA～ERRATA4（序 395、396、411） | cslib EXRIGHT_FIX：正式管線、S75、S154、GOV07c | 鏡像與官方逐月對帳未做 | R |
| 除權息補 2003～2013 | dataver/DIV-U1/ | 2003-05～2026 | 281 個月檔 | 8e1fd785864f | 官（上游早期） | **序 394** | S-SURV 等 | — | R |
| 上市減資、面額變更 | raw/twse_reduce/ | 2015-08-24～2026-11-23 | 321 列 | e6aa795e1016（events 9044fa822fdc） | 上 | 記在序 393 的 ERRATA3、4（序 411） | cslib REDUCE_FIX：正式管線、S75、S154、GOV07c；make_list、monthly_rebalance、owner_events | 2015-08-24 以前沒有；README 過期（README_ERRATA） | R |
| 上游除權息、減資、面額、ETF 分割原檔 | raw/tsd_extra_new/7e6e6ed4/events_raw/ | 除權息 2003-05 起、減資 2011 起 | 3,521 檔 | ef1313d21bf9 | 上 | DIV-U1 來源 | build_div_u1.py | 2011～2014 減資單一來源 | R |
| 上櫃除權息、減資、面額 | raw/tsd_extra/otc_exright／otc_reduce／otc_parvalue | 2008-01-10～12-11／2013-01-16～11-30／2019-09-09～2026-08-31 | 13,399／302／14 列 | d3dd9c83341e／6262baec8d20／6fe379253f69 | 上 | — | 上櫃研究 | — | R |
| 訊號日官方原檔 | raw/official_snapshots/ | 2026-10～12 | 31 檔 | 044bac863716 | 官 | — | 換股例行 | derived/ 一部分被 gitignore | R（derived 部分 RI） |
| 0050 含息序列 | raw/e50_tr_official/ | 2015-01-05～2026-12-11 | 2,905 日 | a9e4ff592e10（tr ecfdd7538bec） | 整（官方日 K＋事件） | **序 407 E50-N0** | 正式管線、網站、GOV07c、R2008 DEPS | README 過期 | R |
| 0050 銜接版 | agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv | 2003-07-01～2026-11-20 | 5,754 列 | 54b94cda4e9a | 整＋三 | 序 407 | S75、S154、R2008、benchlib | 停在 11-20 | R |
| 0050 舊來源 | X /home/user/jonatw/…/etf_0050.csv；保全 raw/ext_vendor/jonatw/ | 2003-07-01～2026-10-22 | 5,737 列 | 771fabfbe0a3 | 三 | 序 407 附記 | cslib E50_CSV（沒設 E50_SOURCE 時） | 2025-07 以後有已知誤差 | R（保全） |

## 四、季報

| 內容 | 路徑 | 涵蓋 | 實測雜湊 | 來源 | 含下市公司 | 誰讀 | 存放 |
|---|---|---|---|---|---|---|---|
| XBRL 季報細項 fs_xbrl | raw/tsd_extra/fs_xbrl/ | 2013Q1～2026Q2，112,750 列 | f432670df82e | 官（上游解析 mopsov 整包） | 有（66 家中 65 家） | 研究題；DELISTED_REVENUE_OPTIONS | R |
| 財務比率 fin_hist | 只在上游 clone（S1/tsd 的 data/mops/fin_hist，55 檔） | 2013Q1～2026Q3 | 未收進倉庫 | 官 | 有 | delisted_revenue_options.py | S1（上游已在雲端） |
| 簡明損益表 fs_hist | 只在上游 clone（372 檔） | 2015Q1～2026Q2 | 未收 | 官 | 幾乎沒有（66 家中 2 家） | 同上 | S1 |
| 資產負債表 bs_hist | raw/tsd_extra/bs_hist/ | 2015Q1～2026Q2，1,361,440 列 | 3683d522dd54 | 官 | — | 研究題 | R |
| 研發 rd_hist | raw/tsd_extra/rd_hist/ | 2013Q1～2026Q3 | 13cb49790c09 | 官 | — | 研究題 | R |
| 財報申報日 | raw/tsd_extra/filing_dates/ | 2013～2026，145,139 列 | 5f31bc20c6e7 | 官 | — | 37 支程式 | R |
| PEAD 季 EPS、可得日、月營收長表 | agents/o_pead_margin_surprise_low_attention/data/ | — | e79378ad625f（19 檔 85.9 MB） | 整 | — | cslib.load_eps／load_rev3（CANSLIM） | R |

## 五、籌碼（三大法人、融資券、借券、本益比、集保）

全部在 raw/tsd_extra/（上游轉存官方），2015-01-05 起，到 12-10 或 12-11；12-11～12-22 在 raw/tsd_extra_inc/7e6e6ed4/ 同名夾。存放都是 R，重建用 update_daily.py。

| 資料集 | 上市 | 上櫃 | 列數 | 雜湊 |
|---|---|---|---|---|
| 三大法人 inst_twse／inst_tpex | 2015-01-05～12-11 | 同左 | 3,049,714／1,894,353 | fbda96b86a7d／dcf0949acaef |
| 早期法人 inst_twse_early | 2012-05-02～2014-12-31 | — | 528,919 | b041438454b5 |
| 融資融券 margin_twse／margin_tpex | 2015-01-05～12-10 | 同左；早期 margin_tpex_early 2007-07-02～2014 | 3,110,576／2,115,445／863,296 | 40cecde89aa1／36ec2ad99201／1403c5cbf209 |
| 借券 sbl_twse／sbl_tpex | 2015-01-05～12-10 | 同左 | 3,120,700／2,176,919 | 9d64594234bc／ba0ff5fe8ad3 |
| 法人金額 instamt_* | 2015～（早期 2004-04-07～2014） | 2017-01-03～ | 16,736／18,352／10,712 | bf3f55516ddf／06a010f5509a／9ec0d90bd7c4 |
| 融資券全市場 marginmkt_* | 2015～（早期 2004-02-11～2014） | — | 8,727／8,136 | 32cad2f41454／d259c97680b8 |
| 融資成數調整 marginratio_notices_twse | 2015～12-10 | — | 925,502 | 871b9420a208 |
| 本益比 per_twse／per_tpex（早期 2012～2014） | 2015～12-11 | 同左 | 2,773,734／2,274,085 | 16e7db6f272c／7a4e4a547907 |
| 漲跌家數 breadth_twse | 2015～12-11 | — | 2,910 | a2ac71644e3f |
| 集保 tdcc／tdcc_summary | 2017-07-21～2026-12-04 | 同左 | 21,897,394／1,288,082 | c27fe57cbb24／790690ad2e2f |
| S131 個股籌碼收集 raw/ext_ownership/ | — | — | 3,800 檔 309 MB | f882f872da92（其中 upstream_tsd/ 186 MB 被 gitignore＝RI） |

## 六、處置、注意、全額交割、變更交易、停牌、創新板

| 內容 | 路徑 | 涵蓋 | 雜湊 | 來源 | 誰讀 | 限制 | 存放 |
|---|---|---|---|---|---|---|---|
| 上市全額交割（變更交易） | raw/tsd_extra/fulldelivery_twse/ | 2015-01-05～12-11，54,289 列 | a4b8e1253c1c | 上 | 32 支（N07b 等） | 2015 年以前沒有 | R |
| 上櫃變更交易、分盤、管理股票 | raw/tsd_extra/chtm_tpex/ | 2015-01-05～12-11，95,177 列 | 8a1b7ad70807 | 上 | 10 支 | 同上 | R |
| 停止買賣名單 | raw/tsd_extra/stophalt/ | 2026-09-11～11-17，43 列 | b35298a15b4a | 上 | 4 支 | 只有兩個月；長期停牌與停牌區間在 meta_lists | R |
| 創新板名單 | raw/tsd_extra/tib_twse/ | 2022-09-22～12-11 | e3ede9123268 | 上 | 1 支；引擎改用名稱「-創」導出（序 413） | — | R |
| 處置事件（官方，研究用） | agents/o_disposal_list_pit_audit_pkl18/data/ | 2010～2026 | 5884bcde6e73 | 官＋整 | cslib.disposal_mask（DISP_CSV） | 上櫃沒有 | R |
| C4-D 處置名單每日存檔 | agents/c4d/disp_pipeline/（snapshots、first_seen） | 2026-12 起逐日 | b37b40c6d408（不含 runs.jsonl） | 官 | C4-D | 證交所常回 307 | R |
| C4-D 開放資料補充快照 | agents/c4d/disp_openapi/（raw、MANIFEST） | 2026-12 起 | 35bae4f2430c | 官 | 只留底 | TWT53U 常 307 | R |
| 長期停牌、停牌區間、終止清單、轉市場、全代號、上櫃終止原因、產業別歷史 | raw/tsd_extra_new/7e6e6ed4/meta_lists/ | 1997-10～2026-11 | db97f4ea064e | 上 | build_rev_union.py（delisted.csv） | MON 核前只作揭露 | R |
| 官方終止上市清單 | raw/official/twse_openapi_delist/20261223/ | 到 2026-12-23 | cfe007f8fe0a（suspendListing 04921266738d） | 官 | build_rev_union.py、coverage | — | R |
| 下市原因分類表 | agents/industry/delist_reason/ | 2006-10-20～2026-10-22 終止上市 138 家＋DR 26 檔 | 6fe5d4638f92 | 整 | S-SURV 揭露 | 不明 14 家 | R |

## 七、指數、利率、日曆、期限、產業

| 內容 | 路徑 | 涵蓋 | 雜湊 | 來源 | 帳本 | 誰讀 | 限制 | 存放 |
|---|---|---|---|---|---|---|---|---|
| 加權指數 | X /home/user/jonatw/…/taiex_twii.csv；保全 raw/ext_vendor/jonatw/ | 1999-01-05～2026-10-22 | 648adb5c8c60 | 三 | **序 409 OTH-N0** | cslib.Panel（所有引擎） | 只到 10-22＝引擎截止日 | R（保全） |
| 定存利率 A13Rate | raw/ext_macro/cbc/10359_…/A13Rate.csv.gz；官方快照 raw/official/cbc_a13rate/20261223/ | 民國 90-01～115-11；臺銀到 114-11 | 9b5fbc55ac21（解壓 7a0c1a37b14f） | 官 | **序 408 RATE-N0** | benchlib v1.5／v14 → R2008、S-SURV、N04、N07b、GOV07c | 2026-01 起是沿用的假設值 | R |
| 交易日清單 | raw/ext_ownership/trading_days.txt | 2015-01-05～2026-12-03 | eb1b083c4bcd | 整 | 序 409 | benchlib、fwd_bench | 只到 12-03 | R |
| 另一份交易日檔 | agents/data02_collect/trading_days_twse_2004_2026.txt | 2004-02-11～2026-12-04 | 6466220360b3 | 整 | 序 409 附記 | N07b 可行性檢查 | 與上一列不同檔 | R |
| 官方休市表 | raw/official/twse_holiday／tpex_holiday | 公告年份 | 7aadf49a0b2f／b2c49cf8dd44 | 官 | — | GOV07c calendar、休市檢查 | — | R |
| 申報期限例外表、保險業 15 日名單 | raw/rev_deadline_exceptions/ | 例外到 2023-03；名單從 2026-01 起 | 36ffaa8fc4d1（c537ad07524d、deca13fcfee6） | 整（新聞轉述） | 序 390 的 ERRATA、ERRATA2（序 412） | DEADLINE_FIX、INS15_MASK、make_list | 2023-04 以後沒有新增；2867 已下市沒標 | R |
| 產業別 | X tw-stock-screener/data/stock_list.csv；保全 raw/ext_vendor/stevenhsiehsheng-ctrl/ | 現在名單 1,993 列 | 6edf1116538e | 三 | **序 406 IND-N0** | 研究題、disposal_alert.py；SURGE 引擎不讀 | 不是時點資料 | R（保全） |
| 產業別歷史 | meta_lists/industry_hist | — | 含在 db97f4ea064e | 上 | — | 尚無 | 只作揭露 | R |

## 八、官方開放資料每日存檔與其他官方、外部資料

| 內容 | 路徑 | 雜湊 | 存放 | 備註 |
|---|---|---|---|---|
| 開放資料每日存檔 | raw/official/openapi_daily/<日期>/ | e21417691c0d（7 檔） | R | 只有當天或最新一期，從 2026-12 起累積（OPENAPI_DAILY_SNAP.md） |
| DATA-02 每日快照 | raw/ext_daily_snapshot/ | 4a89e6569e9d | R（1 檔 RI） | data_catalog/daily_snapshot.py |
| 證交所／櫃買 OpenAPI 其他 | raw/official/twse_openapi、tpex_openapi、twse_mi_index | 93e05db292b3／9164447c9eeb／f5fd853ee129 | R | MI_INDEX 原始檔只有探測 |
| raw/official 全部（31 個子資料夾，含法規、稅、標售等） | raw/official/ | 14b2552b4d76（473 檔 97 MB） | R | 總索引 raw/official/SOURCES.csv |
| 上游事件、新聞主旨 | raw/ext_events/ | 74c2d02113df | R | — |
| 可轉債 | raw/ext_cb/ | b27b5267004c | R | — |
| 期交所 | raw/ext_taifex/ | d6871dad857b（1,327 檔 362 MB） | **raw/、tables/、github_secondary/ 都是 RI** | 期交所條款不得重製散布，倉庫公開，不進 git |
| 美股與國際 | raw/ext_usmkt/ | ae6fa96fa89b | raw_dl/ 約 17 MB 是 RI | — |
| 總經 | raw/ext_macro/、raw/ext_macro_vintage/ | 8652dcd177f4／2ae2a2057fba | R | — |
| 盤中零股 | raw/oddlot_intraday_twse/ | cc96b041fa46 | R | — |

## 帳本對照（序 390～413）

| 序 | 代號 | 說明檔（sha256 前 12 碼） |
|---|---|---|
| 390 | DATAVER-REV-N0 | REV-N0/DATAVER.txt 4b0a524f5223；ERRATA 69b614951632、ERRATA2 acf102167f93 |
| 391 | DATAVER-REV-U1 | REV-U1/DATAVER.txt 4b51579f110b |
| 392 | DATAVER-REV-U2 | REV-U2/DATAVER.txt ee32c33c4bef |
| 393 | DATAVER-DIV-N0 | DIV-N0/DATAVER.txt f7567af8a87b；ERRATA 5f5235171509、ERRATA2 bbc7c9bfbb0d、ERRATA3 6a011ca22495、ERRATA4 a5e297ee576c |
| 394 | DATAVER-DIV-U1 | DIV-U1/DATAVER.txt 86d33dc2a944 |
| 395、396 | DATAVER-DIV-ERRATA、ERRATA2 | 備註列 |
| 397、398、401～405 | R2008、S-SURV、CORR、N07b | 試驗與更正列，不是資料版本 |
| 399 | DATAVER-PX-N0 | PX-N0/DATAVER.txt 69d40055b0a1；ERRATA 8e6497e9a720 |
| 400 | DATAVER-PX-U1 | PX-U1/DATAVER.txt 756369d40da3 |
| 406～409 | DATAVER-IND-N0、E50-N0、RATE-N0、OTH-N0 | IND-E50-RATE-OTH-N0/DATAVER.txt 104879870abf |
| 410 | DATAVER-PX-OFF-N0 | PX-OFF-N0/DATAVER.txt 2fe332b3ad1f |
| 411 | DATAVER-DIV-ERRATA3 | DIV-N0 ERRATA3、ERRATA4 |
| 412 | DATAVER-REV-ERRATA | REV-N0 ERRATA、ERRATA2 |
| 413 | DATAVER-PX-ERRATA | PX-N0 ERRATA |

## 還沒核到的項目（排 12-25 休市日）

1. 各資料夾的 SHA256SUMS 與實檔逐檔核對（今天只算 dir_digest，沒有對照各夾自帶清單）。
2. 起訖與列數逐檔重算：今天取自 manifest 與說明檔，沒有載入 parquet、npz 重數。
3. S1/panel 與 data_panel/panel 同名檔是否逐位元相同。
4. raw/twt49u 鏡像對官方 TWT49U 逐月對帳。
5. 上游 clone 新 HEAD 1da47b5 與 7e6e6ed4 之間新增了哪些檔、本機副本要不要補（需讀上游，屬輕量，但本機 clone 是淺複製，只能比 tree）。
6. 封存 clone 3223a61 能否從 GitHub 取回（要連網，需放行）。
7. o_forward_infra_live 等禁讀目錄只記大小，不核內容。

## 補記（2026-12-24 台北 22:50～23:00，D-363 ②，不載入大檔的部分）

- **第 3 項已核**：S1/panel 的 10 個檔與 data_panel/panel 同名檔逐檔 sha256 相同（例：close_raw f3b158eba867、adj c5d4707bd7a1、value d7280bb511d2），屬第 1 類。
- **s_surv UALL 已核**：S2/s_surv/rev/UALL_A_cf351a65ce1bd0b2.csv 的 sha256 6cdf0eaad0b0…，等於 REV-U1 解壓後內容，屬第 1 類。
- **第 5 項已核（只比檔名清單）**：上游新 HEAD 1da47b5 比 7e6e6ed4 多了 1,924 個檔、少了 0 個。
  - 上市當沖 data/universe/daytrade 新增 1,689 檔，涵蓋 2020-01-02～2026-12-23。**原本上游沒有的 2020～2026 上市當沖補上了**（DATA_GAPS_OPEN C6 要改）。
  - 上櫃當沖 otcdaytrade 新增 210 檔，全在 2026 年。
  - 其餘各類多 1 天（12-23），另有 holiday 頁、stocks 衍生檔。
  - 本機副本還沒收；收不收、何時收，等 MON 與總監定。
- **2018-10 上櫃營收已逐鍵核**：該月上櫃四碼普通股 763 家，U1 有 719 家。缺的 44 家中，34 家是 KY（依規則不補），10 家是 2596、3299、4103、5255、5864、6015、6020、6026、6547、6576（上游原值是負數或 0，或被異常值規則剔除）。先前說「約 760」是沒排除 KY 前的數字。
- SHA256SUMS 逐檔核對：程式 verify_sha256sums.py、執行腳本 night_verify_20261225.sh 已備好，排夜間空檔。今晚只在 raw/twse_reduce 試跑，1／1 相符。

## 最近一次核對（SHA256SUMS 逐檔，2026-12-25 台北 01:02；詳見 NIGHT_VERIFY_20261225.md）

| 資料夾 | 最近一次核對 | 結果 |
|---|---|---|
| raw/twse_reduce、raw/twt49u、raw/e50_tr_official、raw/revenue_strategy、raw/oddlot_intraday_twse、raw/tsd_extra_rev、raw/tsd_extra_inc、agents/data_ops/dataver、agents/industry/delist_reason、agents/c4d/disp_pipeline、raw/ext_tpex_hist、raw/tsd_extra_new、raw/ext_macro_vintage、raw/tsd_extra、raw/ext_taifex | 2026-12-25 01:02 | 通過（清單內全部相符） |
| raw/official | 2026-12-25 01:10（v2 程式重跑） | 通過：20 份清單 410 檔，雜湊與位元組全部相符；其餘子資料夾只有 MANIFEST，未核 |
| raw/ext_ownership | 2026-12-25 01:02 | **部分核對**：1,085 相符；5 檔清單過期（現值＝git HEAD，非損壞）；2,709 檔不在清單內，未核 |
| 其他（data_panel、raw/pre2015、raw/ext_vendor、raw/ext_cb、raw/ext_events、raw/ext_usmkt、raw/ext_macro 等） | 2026-12-24 20:10 | 只有整夾雜湊（DATA_MASTER_HASHES.json），沒有自帶 SHA256SUMS 可對 |

## 補記（2026-12-25 台北 02:00，D-383）

- raw/ext_ownership：新增 SHA256SUMS_20261225.txt（1ad913734722…，3,799 檔現值，全部 OK）與 SOURCE_ERRATA.txt（28cfe3e53536…）。舊清單 SHA256SUMS.txt 保留。最近一次核對改為「通過（依新清單）」。
- raw/official：13 個只有 MANIFEST 的子資料夾補建 SHA256SUMS_20261225。補建前先對 MANIFEST 記的雜湊比，25／25 相符。說明檔 raw/official/SHA256SUMS_20261225_README.txt。
- S144 讀取版本備註：agents/s144_otc_flows/DATA_VERSION_NOTE_20261225.txt（推定 d9f2d48d90d2）。
- 雲端保全批次 1 已上傳（raw/ext_vendor/scratchpad_preserve_20261225/batch1/，commit 583649eb）。存放欄中，DATA_VOLATILE 第三節第 1 批的項目改為「R（保全分割檔）」。
- 批次 2 已備妥未上傳（CLOUD_PRESERVATION 第五節）。

## 補記（2026-12-25 台北晚上，整併建議中只改清單或說明的部分）

- **兩份交易日檔不同**：
  - raw/ext_ownership/trading_days.txt：2015-01-05～2026-12-03。benchlib、fwd_bench 讀這一份。
  - agents/data02_collect/trading_days_twse_2004_2026.txt：2004-02-11～2026-12-04。N07b 可行性檢查讀這一份。
  - 兩份都不合併，各題照自己 PREREG 寫的檔讀。要統一成一份須由總監定，統一時以官方休市表 raw/official/twse_holiday 導出的開市日核對。
- **raw/ 配置索引**：raw/RAW_LAYOUT_INDEX.md，說明三個 7e6e6ed4 資料夾與三處官方資料夾的關係。
- **tsd_extra_inc 重疊**：說明寫在 raw/tsd_extra_inc/7e6e6ed4/OVERLAP_NOTE_20261225.md。
- **倉庫內 1 MB 以上的重複檔清單**：agents/data_ops/DUP_FILES_20261225.tsv。依 git 物件比對，共 36 組；禁讀路徑內的檔不列。這些檔不刪，git 本來就去重。
- **rep156 dump.npz**：見 REP156_DUMP_CONCLUSION_20261225.md，歸第 1 類（可重建、不保全）。
