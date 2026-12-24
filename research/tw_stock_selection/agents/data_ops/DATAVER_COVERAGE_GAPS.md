> 〔2026-12-24 註〕本檔保留作歷史紀錄；全專案資料以 agents/data_ops/DATA_MASTER_INDEX.md 為準，兩者不一致時以總表為準（不一致清單見 DATA_INCONSISTENCIES.md）。

# 引擎會讀、但 DATAVER 說明檔沒列的檔（D-344）

資料組，2026-12-24。只盤點，不改任何 DATAVER、ERRATA 或資料檔；不連網。

**範圍。** 四份說明檔都連同它們的 ERRATA 一起看：DIV-N0、DIV-U1、REV-N0、PX-N0。

**「引擎」指哪些程式。** 共用引擎 agents/o_ext_canslim_xs/cslib.py（sha256 201e9a101bbf…），以及打開它各個開關的現行程式：
- 網站正式管線 agents/official_nav/run_official.py；
- S75／R2008 基準 agents/long_base_v3/build_base_v3.py；
- S154 與 20 年嚴格版 agents/s154_long_horizon/s154lib.py、run_ext.py；
- GOV07c agents/gov07_confirm/forward_entry.py。

**怎麼判斷「有沒有列」。** 在說明檔全文找路徑、檔名與雜湊。
- 只提到規則、沒有路徑和雜湊的，算「只提規則」。
- 「已列」指路徑或雜湊至少有一項，加上期間。

## 表

| # | 檔（路徑） | 實測 sha256（前 12 碼） | 誰讀 | 歸哪一份 | 說明檔現況 | 建議 |
|---|---|---|---|---|---|---|
| 1 | raw/twse_reduce/twse_reduce_events.csv（減資、面額變更） | 9044fa822fdc | cslib REDUCE_FIX：正式管線、build_base_v3、s154lib／run_ext、forward_entry | DIV-N0 | 只說「減資另見第 10 (3) 條」，沒有路徑和雜湊 | **已補**：DIV-N0/ERRATA3.txt |
| 1′ | 同上 | 同上 | 同上 | DIV-U1 | 已列（第 10 條 (a)，含雜湊） | 不用 |
| 2 | raw/rev_deadline_exceptions/deadline_exceptions.csv（申報期限例外表：2019-01、2023-03、2020-01） | c537ad07524d | cslib DEADLINE_FIX（rev_avail_days）：正式管線、S75、S154、GOV07c | REV-N0 | 只提規則（第 7 條「期限例外表照用」），沒有路徑和雜湊 | 以 ERRATA 補記路徑、雜湊、內容列數 |
| 3 | raw/rev_deadline_exceptions/ins15_list.csv（15 日期限名單） | deca13fcfee6 | cslib INS15_MASK（s10lib.make_signal_s10）：正式管線 E0、S75、S154、GOV07c | REV-N0 | 只提規則（第 7 條「INS15 照 6.2 遮蔽」），沒有路徑和雜湊 | 同上，與 #2 合寫一份 ERRATA |
| 4 | /home/user/stevenhsiehsheng-ctrl/tw-stock-screener/data/stock_list.csv（產業別） | 6edf1116538e | s4lib.industry_map → s75lib（S75 系列） | 四份都不屬（產業對照，不是 DIV、REV、PX） | 四份都沒列 | 要不要另立一類（例如 META）由總監決定。原檔在研究倉庫外；保全副本 raw/ext_vendor/stevenhsiehsheng-ctrl/…/stock_list.csv 雜湊相同 |
| 5 | 創新板標記 innov（s4lib.innov_panel：由日 K 的 name 欄「-創」導出，快取 scratchpad/s4/innov.npz） | 是導出物，沒有固定檔 | 正式管線、s75lib、S154 run_ext（股池排除創新板） | PX-N0 | 沒列；只有 PX-U1 第 3 條 (e) 提到要一起擴充 | 補記導出規則和來源（日 K 的 name 欄），不必另給雜湊 |
| 6 | 交易日曆 | 沒有獨立檔：引擎用面板的 IDX 陣列 | 所有引擎（DIV-N0「休市日順延」也用它） | PX-N0 | 已列（第 3 條的陣列名有 IDX；第 5 條鍵是交易日） | 不用。GOV07c 前推另有 calendar.csv，屬確認題的登記文件，不在這四份範圍 |
| 7 | 正式管線的面板快取 scratchpad/offfix/cache/panel_cs.npz（由封存 clone raw/jb7k6295r7-bot_tw-stock-data 的 data/universe/daily 建，2015 起） | 這次沒有重算（快取不在 git） | 正式管線、s19lib／s10lib 系列 | PX-N0 | 範圍外：第 3 條寫「網站正式管線用的是 2015 年起的樣本內面板，不是這兩份」 | 不是漏列，是範圍沒涵蓋。要不要另立 PX 版本（記 clone HEAD 3223a61 與快取雜湊）由總監決定 |
| 8 | 0050 含息序列：raw/e50_tr_official/etf_0050_tr.csv（正式管線）、agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv（S75、S154） | ecfdd7538bec；54b94cda4e9a | cslib E50_SOURCE | 四份都不屬（基準指數） | DIV-U1 只順帶提到 0050 分割；e50_spliced 四份都沒列 | 基準檔不屬這四類；要登記就另立一類 |
| 9 | 加權指數 /home/user/jonatw/finlab-txd/data/raw/taiex_twii.csv | 648adb5c8c60 | cslib.Panel（TWII_CSV） | 四份都不屬 | 沒列 | 同 #8。原檔在研究倉庫外；保全副本 raw/ext_vendor/jonatw/…/taiex_twii.csv 雜湊相同 |
| 10 | 除權息 TWT49U raw/twt49u/twse-exright | — | cslib EXRIGHT_FIX | DIV-N0 | 已列 | 不用 |
| 11 | 月營收 tw_revenue.csv（stlib.REV_CSV） | 02657e7c4157 | 正式管線、S75、S154 | REV-N0 | 已列 | 不用 |

**其他讀檔函式（現行 SURGE 引擎沒有用到，不列入缺口）。** 下面三個都只用在 CANSLIM 和處置題：
- cslib.load_eps：讀 o_pead 的 fin_long.parquet、avail_dates.parquet；
- cslib.load_rev3：讀 rev_long.parquet；
- cslib.disposal_mask：讀 universe_announce.csv。

## 小結

1. **真正「引擎會讀、本類說明檔卻沒記」的有三項。**
   - DIV-N0 的減資檔，已由 ERRATA3 補上。
   - REV-N0 的期限例外表與 ins15 名單（#2、#3）。這兩項建議同樣用 ERRATA 補記，等總監指示。
2. **PX-N0 的創新板標記（#5）** 是由日 K 導出，建議補一句導出規則。
3. **不屬四類的輸入（#4、#8、#9）** 和正式管線的 2015 起面板（#7），目前沒有任何 DATAVER 涵蓋。
   - 其中 stock_list.csv 和 taiex_twii.csv 的原檔在研究倉庫外，但 raw/ext_vendor 有保全副本，雜湊相同。
   - 要不要另立類別，由總監決定。
4. 這次只對本機檔實測雜湊，沒有重建任何快取。#7 的快取雜湊沒有算。

## 更正（D-345，2026-12-24）

- **第 4 列（stock_list.csv）的「誰讀」寫錯了。** 原文是「s4lib.industry_map → s75lib（S75 系列）」。
  - 打開核對後：現行 SURGE 管線都不讀，包括正式管線、S75、S154、GOV07c。GOV07c 的 forward_entry.py 第 351、355 行還刻意把 s4lib.STOCK_LIST 指到不存在的路徑。
  - 讀它的是產業與其他研究題，例如 agents/industry/ilib.py、combo_search、o_tpex_pool_extension。
  - 詳見 dataver/AUX-N0/DATAVER.txt 第 7 條 A1。
- 第 2、3、5 列已分別以 REV-N0/ERRATA.txt、PX-N0/ERRATA.txt 補記。第 4、7、8、9 列另擬 AUX-N0（草稿）。
