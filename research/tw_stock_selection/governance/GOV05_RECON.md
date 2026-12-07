GOV-05 早期回測對帳：research/tw_stock_selection/ 根目錄 bt_*.py（D-023；併 D-024 H4～H10、D-026 綁定、C3 治理參數）
====================================================================================
研究治理組 GOV-05，2026-12-07（UTC 時間見 FREEZE.sha256）。
方式
- 只讀既有檔案：
  · 研究根目錄的 bt_*.py 與 output/*.json；
  · governance/ 內的帳本、GOV04_RECON.txt、MT_SPEC v1.2；
  · agents/o_main_spa_breaks/data/ 的 family_members.csv 與 missing_members.csv（只讀 id 與旗標）；
  · agents/data_monitor/mon58r/AUDIT_MON58R.txt；
  · benchmark/benchlib.py 與 test_benchlib.py（v1.5，只讀，整合測試以 import 方式呼叫）；
  · agents/c3/PREREG_DRAFT.txt（只讀規則文字）。
- 掃描先排除 live_tracking、o_forward_infra_live、o_g8p2a_protocol_addendum、mix05/forward 與所有 TAIFEX 檔。

沒有做的事
- 沒有重跑任何回測，沒有改任何策略程式或 SURGE 檔。
- 沒有計算或檢視 C3／MIX-07 的任何報酬。
- 沒有改 DECISIONS.md，沒有執行 build_registry.py，沒有連網，沒有 commit。
- trial_registry.csv 只經 gov03_registry.append_rows 追加（第 326～337 行，序 325～336），舊列未改。

一、結論
  正式 N：6,288 → 6,334（＋46）。
  N_upper：11,642 → 11,734（＋92；＝計入 N 的 46 格＋只入 N_upper 的 46 格）。
  追加 12 列：
    - 序 325～335：11 個來源各一列（CORR-D023-<來源>）；
    - 序 336：結案列 CORR-D023-GOV05_CLOSE（增量 0）。
  帳尾：第 337 行，registry sha256 8a06d99fe84821e83fea89110ee294dde89ea2450e3bc2cf54010b9f34c9a83c，
        鏈頭 3c882710819a0aee64600ffecf9b34a4b644fcc8635ae43ab5c7759612548d58。兩者已寫入 FREEZE（PREFIX／CHAIN 337）與 gov03_registry.ANCHORS。
  覆蓋情形
    - 根目錄 bt_*.py 共 17 支，至此全部在帳：GOV-04 已處理 6 支，本次 11 支。
    - GOV-04 已處理的 6 支：bt_factor_search、bt_revenue_robust、bt_aggressive、bt_final_rule、bt_flows、bt_institution_horizons。
    - o5 missing_members 不含本次 11 個來源，所以本次全部是帳外新增，不與第 284 列的下界抵銷。

二、逐來源歸屬（明細與證據見 GOV05_RECON.csv；計數規則同 GOV04_RECON.txt 第三節）
  | 來源 | 家族 | 計入 N | 只入 N_upper | 理由摘要 |
  | bt_revenue（現行主策略「52 週高點×月營收」格點的原始選定處） | F01 | 7 | 12 | day11 的 R1Q5、R2Q5、R3、R4、R5、R5b、R6 為選擇格；day15 的 7 格是換股日時點變形，5 個訊號價差為描述 |
  | bt_52w_oos | F13 | 4 | 4 | A Q5、B、C、D 入 N；E（lag1 時點變形）、A 價差、2 個存活者格入 N_upper |
  | bt_more_methods | F13 | 10 | 5 | M1～M4 各取五分位 Q5 與 top30、T1 含擇時、T2 含擇時入 N；4 個價差與 T1 不擇時入 N_upper；T2 不擇時與 FINAL_R5 逐位元相同，不計 |
  | bt_value_avoid | F13 | 5 | 6 | V1～V3 Q5、V4、V5 入 N；3 個價差、R5_same_window、D1、D2 入 N_upper |
  | bt_rule_events | F09 | 6 | 8 | E1×2、E3 after、E4×2、E6 LNY 入 N；E2×3 與 E3 during（前視）、E5×3（不可交易）、E6 TOM（第 304 列重算）入 N_upper |
  | bt_rule_events2 | F15 | 6 | 2 | E2'×2、E5'×3、E1' 組合入 N；E3' first-day（處置基底）與 E3' after（重算）入 N_upper |
  | bt_disposal_strategy | F10 | 0 | 2 | 處置本體已由 O9／O13／o_disposal_rejudge 計入；本檔閒置現金、閒置 0050 兩格只入 N_upper |
  | bt_disposal_robust | F10 | 6 | 3 | exit2early、first5、first-only 與 50/40/10、30/50/20、60/30/10 三種配置入 N；base、lag1、40/40/20 入 N_upper |
  | bt_disposal_proxy_history | F10 | 0 | 1 | 以價格近似重建處置名單的事件均值版 |
  | bt_disposal_tpex | F10 | 0 | 1 | 上櫃短窗資料版本 |
  | bt_cash_execution | F17 | 2 | 2 | affordable_only、n20 改變選股名單，入 N；整股、零股成交模式只入 N_upper |
  | 合計 | | 46 | 46 | |
  不計：純成本變更、子期間、對照組、純統計量、資金規模掃描、與已計格逐位元相同者。

三、待裁決（本次採較嚴或較保守的處理；改判只能以新增更正列補記，而且 N_upper 只增不減）
  (1) bt_revenue 的 day15 共 7 格
      - 本次處理：視為換股日時點變形，只入 N_upper。
      - 若裁定為獨立選擇格（day11 與 day15 是並列比較後才選 11 日），正式 N 再 ＋7，N_upper 不變。
  (2) bt_revenue 的 R5b
      - 本次處理：計入 N。
      - 若裁定為 R5 的實作檢查（同規則重算），可改只入 N_upper。改判只能另加更正列，不改已記帳數。
  (3) bt_rule_events 的事件 CAR 格
      - 本次處理：可交易者視為可據以交易的規則格，入 N；前視或不可交易者只入 N_upper。
      - 若裁定事件 CAR 屬純統計，不計，則可交易格改入 N_upper，正式 N 減 6；但正式 N 只能以新增更正列調整。
  (4) 家族歸屬
      - bt_52w_oos、bt_more_methods、bt_value_avoid 歸 F13（多因子選股）；bt_rule_events2 歸 F15；bt_cash_execution 歸 F17。
      - 家族歸屬不影響 N，只影響族群與 V_fam 的口徑。

四、已知缺口（未計入，建議另開題）
  - research/tw_rule_edges/：factor_52w_top30 等，即 bt_52w_oos 所稱的「第一輪」52 週規則。
  - research/smc_ict_taiwan_backtest/。
  這兩處不在 D-023 指定範圍（research/tw_stock_selection/ 根目錄）內，本次沒有讀其結果，也不讀其 TAIFEX／TX 檔。
  估計會再增加 N_upper，正式 N 視格點而定。

五、對門檻的影響（MT_SPEC v1.3 2.4；DSR，T＝1,900，常態）
  | 口徑 | GOV-04 後 | GOV-05 後 | 達 DSR 0.95 所需年化 SR̂（V 0.25） | 同（V 0.04） | E[max SR]/√V |
  | 正式 N | 6,288 | 6,334 | 2.476 → 2.477 | 1.349 → 1.350 | 3.746 → 3.748 |
  | N_upper | 11,642 | 11,734 | 2.552 → 2.553 | 1.380 → 1.380 | 3.898 → 3.900 |
  - 門檻變動不到 0.1%，判定仍主要由 V 決定（D-003）。
  - N_missing（MT 4.6）以現行族群估約 3,377，執行時由 mtlib.n_missing 計算。
  - 下游：PREREG 一律以定版當時「已裁決」帳尾起算（D-025 P7）。GOV-05 列獲裁決後，C3 起算值由 6,288／11,642 改為 6,334／11,734。
  - D-023(4) 已寫入 MT_SPEC v1.3（2.7(e)、6.0(f)）：模型內部估計步驟不產生策略報酬，所以不計入試驗數。
    例：industry t3 的 1,624 次迴歸不計。

六、MT_SPEC v1.3（v1.2 全文逐字保留於附錄 C，sha256 cabe976f…）
  - 2.4、2.7 改為帳尾 6,334／11,734，並列 GOV-04（＋612／＋901）與 GOV-05（＋46／＋92）兩次增量。
  - D-023(4) 寫入本文。
  - 帳尾數字一律讀帳本（6.3）。
  - 移除「回填 evaluate」等舊介面敘述（H9），舊文只留在附錄。
  - 10.1、10.3、10.4、10.6 改寫為 D-026 綁定。

七、D-024（MON-58R）治理側修正
  H4 p_adj_pipeline 輸入綁定（mtlib.py）
     - D-026 錨點：
       · judge 輸出的 judge_core_sha256 由 mtlib.judge_core_sha256() 依 benchlib.judge_core 同法重算，須與 judge 宣告值相同；
       · 也須與 prereg 記錄值相同（有記錄時）；
       · 不符即 PipelineInputError；judge 無此值（非 v1.5 輸出）只能「暫定」。
     - variants 須等於 judge sha256 欄記錄的版本，也須等於 prereg 記錄的版本；三個 p_raw 鍵必須齊全。
       刪除 variant 而保留其 sha256 鍵（P3b）或連 prereg 一起改（P3c）都會被拒絕。
     - 候選序列：
       · 建議以 components 輸入：策略全期序列、rf、各評估窗基準的 series_sha256 須與 judge sha256 欄相同，管線據以重建 d、d̃，h 取自 judge；
       · 整合測試證實重建結果與 v1.5 judge 內部超額的年化均值差小於 1e-12；
       · 直接給陣列時，若 judge 未記錄其指紋，只能「暫定」；若記錄而不符，則拒絕（P4）。
     - N、N_upper 一律讀帳尾（gov03_registry.tail，含錨點與 git 驗證）。prereg 帶 N＝1 等值 → 拒絕（P5）。
     - trial_ids 須在 o5 族群檔內，in_N 須等於 F_long，且不得重複。灌入 280 個假 id → 拒絕（P6b）。
     - 改 judge 的 p_raw → 與 judge_core_sha256 不符 → 拒絕（P7）。
     - 輸出：
       · 記錄 judge_core_sha256（原樣抄錄）與 inputs_sha256（judge、judge_core、prereg、候選模式與各序列、族群、帳本 sha／行數／鏈頭、族群檔、mtlib.py）；
       · mtlib.save_pipeline_output() 存成 JSON，回傳 {'path','sha256'}，即 judge 的 p_adj_source。
  H5 帳本驗證（gov03_registry.verify）
     - 錨點來源：程式內 ANCHORS（285、325、337）加上 FREEZE 的全部 PREFIX／CHAIN 行。
     - 鏈檔不得短於最大錨點，鏈長須等於行數；嚴格模式要求帳尾已凍結。
     - git 歷史中，FREEZE 存在後的各版帳本須為前綴。
     - 截短鏈檔、刪除後重建、偽造整條鏈並改寫 FREEZE 錨點，皆被拒絕（G16）。
     - gov03_freeze.py 改為錨點只增不刪的累加凍結；未宣告就變更的已凍結檔會被拒絕。
  H6 逐列算術：累計N＝前列＋計入數；序號連續；計入數為非負整數。append_rows 拒絕負數、字串、bool（G17）。
  H9 MT_SPEC 本文移除舊敘述（G5-09）。
  H10 FREEZE 只凍結決定性輸出：test_mtlib 不再輸出耗時，各測試輸出重跑逐位元相同（G18-01）。

八、測試（結果見 test/test_results.json、test/gov03_test_results.json）
  - test_mtlib：24／24 通過。
  - test_gov03：全部通過，項數見其 summary。
    · G19 為與 benchlib v1.5 judge 的整合測試，使用真 judge、合成策略：
      管線定版 → judge 定版；p_adj 差 1 ulp、JSON 的 judge_core_sha256 被改、宣告 sha 不符、管線暫定、綁定另一 judge → 皆為暫定；
      components 任一序列不符、真 judge 的 p_raw 被改 → 管線拒絕。
  - 兩支測試各重跑一次，輸出逐位元相同。

九、C3 PREREG v3 治理參數：另見 governance/C3_PREREG_PARAMS.txt（不改 agents/c3/；由 C3 組抄入第九節）。
  - V：取年化 0.25 與資料計算值的較大者（F 段評估窗於定義時無序列，依 2.3(d)）。
  - 種子 20261207；B＝10,000。
  - 族群：層一為本題 7 格；層二 F07 以 F05＋F14 代理；層三為 o5 全帳。
  - 4 選 1：不乘進 p_adj，另加 4·p_raw ≤ 0.05 條件；不採交集檢定。
  - 6.4：正式 N ＋0，N_upper ＋2／段。
  - 待裁決 B1：C3 各格與 LONG-*／NEW-06* 不在 o5 族群檔。mtlib 的成員核對須擴充到 FREEZE 所列的補充成員檔，否則 C3 的管線會拒絕。

十、本次寫入的檔案（皆在 governance/）
  - GOV05_append.py
  - GOV05_RECON.csv
  - GOV05_RECON.txt
  - C3_PREREG_PARAMS.txt
  - trial_registry.csv（只追加）
  - registry_chain.txt
  - FREEZE.sha256
  - MULTIPLE_TESTING_SPEC.txt（v1.3）
  - mtlib.py（D-024 許可）
  - gov03_registry.py
  - gov03_freeze.py
  - test/test_mtlib.py、test/test_gov03.py 及兩者的輸出
  未寫入：DECISIONS.md、build_registry.py、benchmark/、agents/、任何策略程式與 SURGE 檔。
