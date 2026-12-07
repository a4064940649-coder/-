GOV-03 試驗總表對帳：C3-H 指出的 7 個題名，加上 MON-58 的 governance 側修正（D-018 Q4、D-019、D-021）
====================================================================================
研究治理組 GOV-03，2026-12-07（UTC 時間見 FREEZE.sha256）。
方式：只讀既有檔案，包括 agents/<題>/ 的 FINDINGS、results.json 與 prereg、o_main_spa_breaks/data/family_members.csv 與
missing_members.csv、data_monitor/trial_ledger.csv、BACKLOG.md、governance/build_registry.py 與 reconciliation.csv，以及 original_o*/ 的報告。
掃描時先排除 live_tracking、o_forward_infra_live、o_g8p2a_protocol_addendum、mix05/forward 與所有 TAIFEX 檔。
整個過程沒有計算、也沒有檢視任何候選策略（C1／C2／C3／MIX-07）的報酬。
不改 DECISIONS.md，不改既有列。trial_registry.csv 只追加，第 1～275 行 PREFIX 雜湊不變。沒有連網，沒有 commit。

一、結論
  | 題名 | 結論 | 補 N | 補 N_upper | 帳列 |
  |---|---|---|---|---|
  | w3_rsrs | 未涵蓋 | 72 | 72 | 第 277 列 CORR-D018-W3_RSRS（F07） |
  | o_ext_zheng2_signal | 未涵蓋 | 633 | 642 | 第 278 列 CORR-D018-O_EXT_ZHENG2（F06） |
  | w3_adr25 | 未涵蓋 | 10 | 10 | 第 279 列 CORR-D018-W3_ADR25（F07） |
  | w4_0050_drawdown_add | 未涵蓋 | 6 | 6 | 第 280 列 CORR-D018-W4_0050_DRAWDOWN_ADD（F07） |
  | w12_pre_holiday_0050 | 未涵蓋 | 15 | 18 | 第 281 列 CORR-D018-W12_PRE_HOLIDAY_0050（F07） |
  | w12_foreign_flow_bollinger_timing | 未涵蓋 | 18 | 20 | 第 282 列 CORR-D018-W12_FOREIGN_FLOW_BOLLINGER（F07） |
  | breadth_derisk | 已涵蓋（只在 N_upper） | 0 | 0 | 第 71 列 FAM-SHORT；第 283 列為確認列，增量 0 |
  另外發現一處同類缺口（不確定，依較嚴原則處理）：o5 missing_members 中，帳上查不到的 116 條以下界計入 N_upper，見第 284 列與第四節。
  第 276 列 CORR-D016 依 D-016 把 N_upper 由 9,654 更正為 9,857（MON-58 G5）。
  合計：本次追加 9 列（第 276～284 列）。
    正式 N：4,922 → 5,676（＋754）。
    N_upper：9,857 → 10,741（＝9,857＋754＋14＋116）。

二、為什麼字串搜尋找不到（共同原因）
  (1) 五個 w-題（rsrs、adr25、0050_drawdown_add、pre_holiday、foreign_flow_bollinger）都在 2026-10-27 跑完，早於 o5（2026-10-28）。
      當時 N 的帳是 o5 長歷史族群 F_long 2,319 條，也就是第 1～70 列 FAM-*。這些列只收「有淨值檔、且涵蓋 W_long」的資料夾。
      這五題沒有存淨值，所以只出現在 o5 的 data/missing_members.csv：w3_rsrs、w3_adr、w4_ddadd、w12_preholiday、w12_ffboll。
      該檔共 121 條，o5 用相似成員「合成」，只作敏感度用。
      o5 FINDINGS 第 486 行的寫法：「合成成員（只做敏感度）：來源：data/missing_members.csv，121 條」。
      所以這五題既不在 2,319 條內，也不在 FAM-SHORT 的 4,553 條內。
      build_registry.py 的 A 段只讀 family_members.csv，不讀 missing_members.csv，因此沒有產生帳列。
      之後的帳本都沒有收這五題：O9／O10-O12／O13、S 鏈、trial_ledger（自 S135 起）、BACKLOG。
  (2) o_ext_zheng2_signal 是 2026-11-12 的外部專案查核。和它同類的 O-VCP、O-CANSLIM 都有帳列（第 75～77 列），
      它卻沒有被 BACKLOG 或 ledger 記帳；original_o20 只拿它當方法參考。
  (3) breadth_derisk 有 200 條在 family_members.csv，但 F_long＝False，所以屬 FAM-SHORT。
      依 D-012，這部分不改正式 N、計入 N_upper。字串搜尋找不到，只是因為第 71 列是彙總列，沒有列出資料夾名。

三、逐題證據與格數
  計數原則（與帳上慣例一致，取嚴）：
    - 原題 PREREG 列出、而且有報告結果的參數變體全部計入，包括主規格以外的敏感度格。
      依據一：o5 對同類 w-題（例如 w3_connors_crsi 32 條）是全部變體入 N。
      依據二：NEW-06-POST「事後敏感度保守另計」也入 N。
    - 同一規則只換成交時點、資料版本，或屬前視診斷：只入 N_upper（N_upper 2.7(c) 的「實跑－計入」）。
    - 只換成本或現金利率：不計。全帳慣例沒有任何一題把成本版計為試驗。
    - 對照組（0050 持有、DCA、固定比例、MA200、隨機擇時）不計。
  3.1 w3_rsrs_timing
      PREREG 的 sha 是 97dbf5fd…，2026-10-27T12:48:11Z。
      PREREG.variants.grid 為 score{z, zR2, zR2b}×N{16,18,20}×M{300,600}×門檻{0.7,1.0}×濾網{none, ma20up}，共 72 組，主規格包含在內。
      results.variants 也是 72 鍵。結果全部報告，沒有一組通過。
      沒有報酬序列：results.json 只有各期摘要和年報酬，程式可以重跑。
      結論：未涵蓋，N＋72。
  3.2 o_ext_zheng2_signal
      沒有 PREREG，是外部專案查核。
      grid_neighborhood.csv 有 630 列：MA 5×BUF 6×階梯 7×高點視窗 3，作者參數點 200／3%／20-30／252 包含在內。
      FINDINGS 4.6 自己用 n_trials＝630 算 DSR（results.robustness.deflated_sharpe_vs_0050.n_trials＝630）。
      規則拆解另有 3 格（contra_only、trend_only、no_leverage_variant）：N＋633。
      只入 N_upper 的 9 格：j1～j5 成交日偏移、synB／ALLsynA／ALLsynB 三個資料版本、blend_open_user 開盤成交。
      不計：成本、現金版（author_cost_cash1、stress、zero、cash0），以及對照（hold_L、s5050_L_cash）。
      沒有報酬序列。
      結論：未涵蓋，N＋633，N_upper＋642。
      不確定處：630 是鄰域穩健性，不是用來選格。這次依題目自述與 NEW-06-POST 前例計入正式 N（較嚴）。
      若總監改判它只屬描述格，應另開更正列把 630 移出 N，但仍要留在 N_upper。
  3.3 w3_adr25_breadth_timing
      PREREG 的 sha 是 8dff9100…。
      變體：N{25,10}×(L,H){(70,120),(75,115)}×{cross, immediate} 共 8 組，加 Q 版 2 組，合計 10 組，全部報告。
      沒有報酬序列。
      結論：未涵蓋，N＋10。
  3.4 w4_0050_drawdown_add
      PREREG 的 sha 是 de043c70…。
      計入 6 格：加碼主規格、預備金敏感度 S1～S3、KD 變體與 KD_same。
      DCA_same、DCA_1、LUMP 是對照，不計。
      沒有報酬序列，只有 XIRR 與事件摘要。
      結論：未涵蓋，N＋6。
  3.5 w12_pre_holiday_0050
      PREREG 時間 2026-10-27T13:51:03，未存 sha。
      results.S2S3_event 有 18 鍵。
      計入 15 格：窗口 5（main_h1、var_h2、LNY_h1～h3）×標的 3（0050、股池等權、加權指數）。
      只入 N_upper 的 3 格：股池 T-1 開盤成交 2 格、含颱風前視診斷 1 格。
      序列為「部分」：只有事件日曆與主版事件明細。
      結論：未涵蓋，N＋15，N_upper＋18。
  3.6 w12_foreign_flow_bollinger_timing
      PREREG 時間 2026-10-27T13:55:07，未存 sha。
      網格 flow{F1, F5}×N{60,120,252}×k{1.0,1.5,2.0} 共 18 組，全部報告。
      只入 N_upper 的 2 格：t+1 收盤成交、現金 1%。
      序列：main_daily.csv.gz 存了主版的每日淨報酬，所以這題 保存序列數估＝1（部分）。
      結論：未涵蓋，N＋18，N_upper＋20。
  3.7 breadth_derisk
      family_members.csv 有 200 條（navs_selval 132 欄、navs_hold 132 欄，去重後 200），F_long 全為 False。
      非長歷史成員合計 4,553＝strategy_ensemble 4,077＋其他 476；breadth_derisk 的 200 條在「其他 476」之內。
      第 71 列對帳備註寫的「4,070＋483」是 o5 文字口徑，總數相同。
      依 D-012，這 4,553 條已計入 N_upper，SPA 層三族群也已納入。
      結論：已涵蓋（N_upper，第 71 列），本次增量 0。
      原題規則數：D1×3、D2、D3，乘以全市場／排除金融，再乘以現金版／0050 版，共 20 個判定格。
      它未進正式 N 是 D-012 的裁決結果，本組不改。

四、同類缺口：o5 missing_members（不確定，較嚴，入 N_upper 下界）
  missing_members.csv 共 121 條。扣掉本次已補的 5 條，剩 116 條，來自 39 個以「agents/<資料夾>/」在帳上查無列的來源。
  其中 output/bt_factor_search 43 條、w1／w3／w4／w12 規則 22 題（各 1 條）、industry 6 條，其他依此類推。
  這些題目的實跑格數本次沒有逐題核對，所以以「每條至少 1 格」為下界，全部計入 N_upper（第 284 列），正式 N 不動。
  另外有 14 個 w-資料夾在 o5 族群中屬非長歷史（例如 w12_betting_against_beta、w1_canslim_proxy），已由第 71 列 FAM-SHORT 依 D-012 計入 N_upper。
  建議另派 GOV-04 逐題核這 39 個來源與 22 個 w-題的格數，核出後用新的更正列把應計者移入正式 N。
  在核完之前，這 116 條只算下界：真正的 N 與 N_upper 只會更大。
  o_ext_finlab_ai_agent_ref 只有 NOTES.md，沒有回測，不計。

五、對下游的影響
  - DSR：E[max SR]/√V 由 3.684（N 4,922）升到 3.720（N 5,676）；N_upper 10,741 時為 3.878。
    T 1,900、年化 V 0.25 時，所需年化 SR 由 2.445／2.532 升到 2.463／2.542。
  - p_bonf：這次補的 754 格中，只有 1 格有序列。帳本估計的 N_missing＝max(5,676−3,804, 10,741−8,357)＝2,384（N_upper 口徑）。
    管線執行時改用實際族群數計算（MON-58 G8）。
  - 已定版但 PREREG 寫入舊 N（4,922／9,654／9,857）的題目：依 6.3，起算以 PREREG 當時的最後一列為準，不追溯改寫。
    但這些題目在判定報告中應另列 N 5,676／N_upper 10,741 的 DSR 作敏感度。C3（D-018）PREREG 尚未定版，應直接用新值。
  - strategy_families.csv 是 build_registry 的輸出，已凍結，沒有重算，所以未含本次各家族的增量。
    增量為 F07＋121、F06＋633；F05 與跨家族列對 N 的增量為 0。

六、MON-58 的 governance 側修正摘要（D-019；D-021 為補充）
  G5：MULTIPLE_TESTING_SPEC v1.2（v1.1 全文逐字放在附錄 B）。內容：
      - N_upper 改為 9,857，再加上本次對帳，成為 10,741。
      - B-VOL_REF 入族群，p_adj 擴為三欄，並訂出程序；寫明三個檢定屬交集–聯集，不乘 3。
      - h 統一用對數口徑，一律讀 judge 輸出。
      - 9.2、4.4c 的舊敘述更新為 BENCH v1.3 的行為。
      - 說明 D-016 與 D-017 的版本記載並不矛盾。
      registry 第 276 列為 CORR-D016。
  G6：mtlib.p_adj_pipeline 一站式管線，並新增 mtlib.n_missing、mtlib.block_length；dsr_dual_report 加上 n_upper 與 n_hist 兩個口徑。
      規則：d 與 d̃ 取嚴、0.5L～2L 取最大、月頻與日頻族群、三版近似競爭者、分窗都取最大；評估窗 T<1,000 時改用 max(p_c, p_u)。
      B<10,000、alpha≠0.05，或缺任何輸入時，一律「暫定」，且 p_adj_final＝None。
      D-021（BENCH v1.4）：每個 variant 的 excess 都進族群；各基準鍵的 p_adj 取所有 variants 的最大值；ex_post 沒有 h 時以 d 計（h＝1）。
  G7：spa 與 reality_check 的自動區塊長度改用全部欄的中位數；管線再與候選欄自身長度取較大。
      測試確認打亂欄序後 L 與 p 完全相同，並以舊規則重現 MON-58 指出的缺陷。
      _boot_means 改為「次數矩陣×d」計算，數學上等價，原 24 項測試全部通過。
  G8：N_missing 在執行時依實際族群的 trial_ids 計算，兩個口徑取較大。
      v1.1 的 1,298 停用；依公式，9,857 下為 1,501（LONG-S32 進族群後為 1,301），現行估計為 2,384。
      MDE 表加上 1,501 與 2,384 兩欄。
  G9：build_registry.py 新增 refuse_if_frozen()。只要 FREEZE 存在、已有 CORR 列、前 275 行雜湊不符或鏈檔存在，就以結束碼 2 拒絕執行，沒有覆寫旗標。
      新增逐列鏈式雜湊 registry_chain.txt，以及 gov03_registry.py（verify／chain／append）。
  G14：FREEZE.sha256 納入 demo_mtlib.py、test/ 全部檔案、gov03_registry.py、registry_chain.txt、本檔與新測試。
      benchmark 側（out/metrics.json、excess_format_example.csv、review/）屬 BENCH-01，本組不動。
  測試：
    - governance/test/test_gov03.py：GOV-03 新測試，項數見 test/gov03_test_log.txt。
    - governance/test/test_mtlib.py：原測試 24/24 重跑通過，用來確認 mtlib 修改沒有改變既有行為。

七、檔案
  寫入（全部在 governance/ 內）：
    - trial_registry.csv（追加第 276～284 列）
    - registry_chain.txt（新）
    - gov03_registry.py（新）
    - build_registry.py（加防重跑保護）
    - mtlib.py
    - MULTIPLE_TESTING_SPEC.txt（v1.2）
    - test/test_gov03.py（新）
    - test/gov03_test_results.json、test/gov03_test_log.txt
    - test/test_results.json、test/test_log.txt（重跑原測試）
    - FREEZE.sha256
    - 本檔
  未改：DECISIONS.md、reconciliation.csv、strategy_families.csv、既有列。
