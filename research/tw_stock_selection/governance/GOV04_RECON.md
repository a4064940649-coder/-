GOV-04 帳外來源逐題核對：o5 missing_members 中 39 個帳上查無列的來源（取代第 284 列的 116 條下界）
====================================================================================
研究治理組 GOV-04，2026-12-07（D-022 開題；UTC 時間見 FREEZE.sha256）。
方式：只讀既有檔案——agents/o_main_spa_breaks/data/missing_members.csv 與 build_missing.py（確定 39 來源與 116 條）、
各來源的程式與輸出（agents/<題>/ 的 FINDINGS、results*.json、recheck_*.json、PREREG；研究根目錄的 bt_*.py 與 output/*.json）、
agents/WEB_w12～w16_leftover.json、CENTER_REPORT_r1.md、governance/ 內帳本與 MT_SPEC v1.2。
掃描先排除 live_tracking、o_forward_infra_live、o_g8p2a_protocol_addendum、mix05/forward 與所有 TAIFEX 檔。
沒有計算、也沒有檢視任何候選策略（C3／MIX-07）的報酬。沒有改 DECISIONS.md、MULTIPLE_TESTING_SPEC.txt、mtlib.py。
trial_registry.csv 只經 gov03_registry.append_rows 追加（第 285～324 列），舊列未改（PREFIX 1～275、1～285 雜湊與逐列鏈皆驗證通過）。
沒有執行 build_registry.py；沒有連網；沒有 commit。

一、結論
  正式 N：5,676 → 6,288（＋612）。
  N_upper：10,741 → 11,642（＋901）。
    ＝ 10,741 － 116（第 284 列下界）＋ 1,017（39 來源各取 max(實數, 下界) 的合計）。
    39 來源實跑合計 1,015 格＝計入正式 N 612＋只入 N_upper 403；另 2 格是下界保留（見 3.3）。
  追加 40 列：第 285～323 列為 39 個來源各一列（CORR-D022-<來源>），第 324 列 CORR-D022-O5_MISSING_CLOSE 為結案列（N、N_upper 增量 0）。
  第 284 列不改。它的 116 條下界由第 285～323 列以「本來源計入 N_upper－該來源下界」逐列抵銷。
  因此 N_upper 在逐列對帳備註中只增不減（MT_SPEC v1.2 2.7(b2)）。
  歸屬統計（39 來源）：
    - 同時有 N 與 N_upper 格：28
    - 只入正式 N：10
    - 只入 N_upper：0
    - 已被其他帳列完整涵蓋：0
    - 無實跑：1（w12_ipo_secondary_listing_high；保留下界 1 格於 N_upper）
  有 7 個來源與既有帳列部分相關，但格不同，不抵銷：
    events 與 attention_disposal_mechanism 對處置家族、bt_aggressive 對處置單腿、timing_daily 對 LONG-TIMING、
    technical 與 bt_revenue_robust 對主策略重算、institutions 對 R5 重算。
  與 GOV-03 的差異：
    - GOV-03 只把這 116 條以每條 1 格的下界放進 N_upper，正式 N 沒有動。
    - GOV-04 逐題核出實數：大量格具選擇性質，應入正式 N（＋612）；N_upper 再多 901。
    - 原下界低估約 8.7 倍（1,017／116）。
    - 主要差在兩處：
      (1) 一個 w-題在 o5 只記 1 條，實際是完整網格。例：w1_bias_reversion 48 組、w3_volume_trough 18 組、w4_vr_volume_ratio 19 組。
      (2) 早期組別題目在 o5 只取 1～6 條代表。例：industry 6 條，實際 133 格；events 2 條，實際 70 格。

  逐來源（列序＝trial_registry 序；k＝第 284 列下界條數；ΔN_upper＝max(實跑, k)－k）：
  | 列 | 來源 | k | 實跑 | 計入 N | 只入 N_upper | ΔN_upper | 歸屬 | 家族 |
  |---|---|---|---|---|---|---|---|---|
  | 285 | output/bt_factor_search | 43 | 88 | 44 | 44 | +45 | N＋N_upper | F13_MULTIFACTOR |
  | 286 | output/bt_revenue_robust | 8 | 12 | 5 | 7 | +4 | N＋N_upper | F01_SURGE_SELECT |
  | 287 | output/bt_aggressive | 8 | 7 | 6 | 1 | +0 | N＋N_upper | F12_COMBO |
  | 288 | industry | 6 | 133 | 101 | 32 | +127 | N＋N_upper | F15_STANDALONE_OTHER |
  | 289 | ml | 4 | 52 | 13 | 39 | +48 | N＋N_upper | F13_MULTIFACTOR |
  | 290 | seasonal_statarb | 4 | 49 | 18 | 31 | +45 | N＋N_upper | F15_STANDALONE_OTHER |
  | 291 | output/bt_final_rule | 4 | 7 | 4 | 3 | +3 | N＋N_upper | F01_SURGE_SELECT |
  | 292 | attention_disposal_mechanism | 3 | 32 | 10 | 22 | +29 | N＋N_upper | F10_DISPOSAL |
  | 293 | etf_rebalance | 2 | 64 | 28 | 36 | +62 | N＋N_upper | F09_EVENT |
  | 294 | events | 2 | 70 | 36 | 34 | +68 | N＋N_upper | F09_EVENT |
  | 295 | institutions | 2 | 23 | 5 | 18 | +21 | N＋N_upper | F15_STANDALONE_OTHER |
  | 296 | short_term | 2 | 37 | 15 | 22 | +35 | N＋N_upper | F15_STANDALONE_OTHER |
  | 297 | technical | 2 | 51 | 38 | 13 | +49 | N＋N_upper | F11_WEB_RULES |
  | 298 | industry_revenue_long | 1 | 27 | 12 | 15 | +26 | N＋N_upper | F04_SURGE_FILTER |
  | 299 | insider_public | 1 | 10 | 10 | 0 | +9 | N | F09_EVENT |
  | 300 | o_prepriced_growth | 1 | 41 | 24 | 17 | +40 | N＋N_upper | F15_STANDALONE_OTHER |
  | 301 | timing_daily | 1 | 30 | 15 | 15 | +29 | N＋N_upper | F05_REGIME_OVERLAY |
  | 302 | w12_dividend_month_premium | 1 | 26 | 10 | 16 | +25 | N＋N_upper | F11_WEB_RULES |
  | 303 | w12_ipo_secondary_listing_high | 1 | 0 | 0 | 0 | +0 | 無實跑（保留下界 1） | F11_WEB_RULES |
  | 304 | w12_turn_of_month_0050 | 1 | 9 | 7 | 2 | +8 | N＋N_upper | F07_INDEX_TIMING |
  | 305 | w1_bias_reversion | 1 | 48 | 48 | 0 | +47 | N | F11_WEB_RULES |
  | 306 | w1_granville_pullback_ma60 | 1 | 12 | 12 | 0 | +11 | N | F11_WEB_RULES |
  | 307 | w1_kd_high_passivation | 1 | 16 | 13 | 3 | +15 | N＋N_upper | F11_WEB_RULES |
  | 308 | w1_ma_squeeze_breakout | 1 | 18 | 17 | 1 | +17 | N＋N_upper | F11_WEB_RULES |
  | 309 | w1_trust_first_buy_small | 1 | 5 | 5 | 0 | +4 | N | F11_WEB_RULES |
  | 310 | w1_tuyang_streak | 1 | 11 | 7 | 4 | +10 | N＋N_upper | F11_WEB_RULES |
  | 311 | w3_volume_trough | 1 | 21 | 18 | 3 | +20 | N＋N_upper | F11_WEB_RULES |
  | 312 | w4_bullish_engulfing_low | 1 | 5 | 3 | 2 | +4 | N＋N_upper | F11_WEB_RULES |
  | 313 | w4_choke_volume_first_red | 1 | 10 | 4 | 6 | +9 | N＋N_upper | F11_WEB_RULES |
  | 314 | w4_chu_jiahong_strong_bar_ma5_exit | 1 | 4 | 4 | 0 | +3 | N | F11_WEB_RULES |
  | 315 | w4_climax_volume_black_exit | 1 | 25 | 18 | 7 | +24 | N＋N_upper | F11_WEB_RULES |
  | 316 | w4_dryup_volume_rebound | 1 | 5 | 5 | 0 | +4 | N | F11_WEB_RULES |
  | 317 | w4_ma20_deduction_low | 1 | 12 | 12 | 0 | +11 | N | F11_WEB_RULES |
  | 318 | w4_obv_leads_new_high | 1 | 6 | 2 | 4 | +5 | N＋N_upper | F11_WEB_RULES |
  | 319 | w4_tower_line_n3 | 1 | 11 | 11 | 0 | +10 | N | F11_WEB_RULES |
  | 320 | w4_vol_leads_price_vma_cross | 1 | 4 | 4 | 0 | +3 | N | F11_WEB_RULES |
  | 321 | w4_vr_volume_ratio | 1 | 24 | 19 | 5 | +23 | N＋N_upper | F11_WEB_RULES |
  | 322 | w4_w_bottom_neckline | 1 | 5 | 4 | 1 | +4 | N＋N_upper | F11_WEB_RULES |
  | 323 | w4_xiao_volume_dimple_attack | 1 | 5 | 5 | 0 | +4 | N | F11_WEB_RULES |
  | 合計 | 39 來源 | 116 | 1,015 | 612 | 403 | +901 | | |
  逐來源的證據路徑、格的拆解與理由見 GOV04_RECON.csv 與各列「結論」欄。
  家族增量（正式 N）：
    F11 ＋259、F15 ＋163、F09 ＋74、F13 ＋57、F05 ＋15、F04 ＋12、F10 ＋10、F01 ＋9、F07 ＋7、F12 ＋6。
    合計 612。strategy_families.csv 已凍結，沒有重算。

二、為什麼 GOV-03 的下界嚴重偏低（共同原因）
  (1) build_missing.py 的 CURATED 表是人工從各 FINDINGS「結論段」摘一個代表值：
      每個 w-題 1 條，早期組別每個子題 1 條。它的用途是讓 o5 做 SPA 敏感度的「合成成員」，不是計數。
      所以一條代表的是一個題目，不是一格。
  (2) w-題 PREREG 的 variants 一律寫「全部報告」。
      GOV-03 對 w3_rsrs（72）、w3_adr25（10）等同類題已把全部變體計入正式 N。本次比照辦理。
  (3) 早期組別（industry、ml、seasonal_statarb、events、short_term、technical）沒有 PREREG 檔，但 FINDINGS 都寫「事前固定、全部報告」，
      而且有挑選期選格、驗證期檢驗的流程，選擇性質明確，入正式 N。
  (4) 研究根目錄的 output/bt_factor_search 等四檔在 o5 有逐訊號收錄（43＋8＋8＋4 條），所以下界與實數較接近。
      但 bt_factor_search 另有 A 段合成 1 格，以及 43 個 Q5−Q1 價差；bt_aggressive 與 bt_final_rule 則有組合格。

三、計數規則與逐類判定（取嚴；與 GOV-03 第三節一致）
  3.1 入正式 N（明確選格性質）：
      - 原題報告了績效的候選規則或參數格，包括主規格以外的敏感度格（比照 o5 對 w3_connors_crsi 全部入 N）。
      - 事後補跑的新組態（比照 NEW-06-POST，例：seasonal 重測新增的 2 月濾網 3 格、ml 重測補入的 shallow 合成 2 格）。
      - 組合或混合格，若曾被挑為標題結果。例：bt_aggressive 的「年化 92.9%」組合（CENTER_REPORT_r1 作廢前曾引用）。
      - 股池或標的變體，比照 GOV-03 對 w12_pre_holiday 的「標的 3」。例：attention 的流動股版、w12_turn_of_month 的股池版與加權指數版。
  3.2 只入 N_upper（不確定，或依帳上規則不計入 N）：
      - 同一規則只換成交時點：開盤或收盤成交、t+1 延遲、跌停能否賣出的假設。
      - 同一規則只換資料版本：面板修正、除息判定、真實最低價、粗分類、src3 剔除、2021 起營收版。
      - 上櫃或補充短窗（2025-09 起，不到 14 個月）。
      - 前視或事後條件的診斷：A 機制檢定、B3 未被處置、事件窗 pre20、剔除最好幾檔、低點日收盤等。
      - 描述用組合：Q5−Q1 價差、其他五分位、事件窗 CAR、核心衛星 0050 混合（比照第 82 列 S5 只入 N_upper）。
      - 與既有帳列同規則的重算：R5 舊資料、主策略日頻重算、處置 base／R0 參考。
      - 月份擇時篩選（seasonal 的 0050 與等權逐月 25 項）與 D 上下游 IC 12 項。它們有報酬但沒做成組合，不確定，依較嚴原則入 N_upper。
  3.3 不計：
      - 只換成本或現金利率（全帳慣例）、子期間切分、對照組（0050、同池等權、隨機、BASE 原策略、波動匹配現金混合、ALWAYS_top20）。
      - 純統計檢定（IC t、置換檢定、多重檢定表、加總方式比較）。
      - 逐位相同的重複格：bt_aggressive 的「選股30」與 bt_final_rule 的 FINAL_R5 為同一規則同一程式，只計一次。
      - 下界保留 2 格：bt_aggressive 實數 7＜下界 8，w12_ipo_secondary 實數 0＜下界 1。依「N_upper 只增不減」，保留下界，增量記 0，不退回。
  3.4 特別說明的來源：
      - institutions：agents/institutions/ 只有文獻 FINDINGS，沒有回測。
        o5 的 inst_trust、inst_foreign 兩條，t1 值 0.77 與 1.74 和 output/bt_flows.json 的 F1、F2 t_Q5_Q1 逐位相同。
        所以實際來源是 bt_flows.py（5 格入 N）。同主題的 bt_institution_horizons（15 個時間尺度價差，D0 為前視）併入本列的 N_upper。
      - w12_ipo_secondary_listing_high：沒有資料夾、沒有程式，只在 WEB_w12～w16_leftover 待辦清單出現。o5 註記「無 FINDINGS，記 0」。
        實跑 0，但保留第 284 列給它的 1 格。
      - timing_daily：第 237 列 LONG-TIMING 記「timing_daily S1～S5＋timing_switch 兩格」7 格，那是同樣 5 個開關改套 V_BRIDGE 基底。
        本題是套在 n30、n10、0050 三個對象的 15 格，對象不同，不抵銷，入 N。
      - events：ev5 處置子題屬處置家族。O9、O13、o_disposal_rejudge 等帳列沒有 ev5 的分組 10 格與出場時點 2 格，所以入 N（較嚴）。
        base 重現只入 N_upper。
      - industry 的 t5，以及 industry_revenue_long 的 B、C 屬 F04（主策略加濾網）。
        帳列家族取該來源格數多數者：industry 主表記 F15，industry_revenue_long 記 F04。

四、待裁決與同類缺口（本次未計入帳，N_upper 只增不減，所以未確定者不先放入；之後可再以更正列補）
  (a) industry t3 的 812 對產業 × 2 模型迴歸篩選（1,624 次檢定）。
      它們是 6 個交易組態的模型內估計步驟，不產生策略報酬，本次不計。若總監認為應計，可另開更正列入 N_upper（＋1,624）。
  (b) 研究根目錄其他早期回測不在 39 來源內，o5 也沒有收錄，帳上同樣查無列。這是同類缺口，建議另派 GOV-05 逐題核：
      - bt_revenue.py（R5 主規則的原始挑選：R1～R5、換股日 11／15 日等）
      - bt_52w_oos.py、bt_more_methods.py、bt_value_avoid.py、bt_rule_events.py、bt_rule_events2.py
      - bt_disposal_strategy.py、bt_disposal_robust.py、bt_disposal_proxy_history.py、bt_disposal_tpex.py、bt_cash_execution.py
      其中 bt_revenue.py 是現行主策略「52 週高點 × 月營收」的選格來源，選擇性質最明確。
  (c) 本次有幾處取嚴的判定，總監可改判。改判時只能另開更正列把格移出正式 N，仍要留在 N_upper：
      - bt_aggressive 的 5 個混合格入 N
      - events ev5 的分組格入 N
      - attention 的流動股版入 N
      - w-題的 NOVOL、HOLD20 等「診斷」變體依 PREREG「全部報告」入 N
      - 上櫃短窗只入 N_upper（較寬的一方，若改判入 N 則 N 再 ＋14：attention 10、w1_tuyang 4）
  (d) 39 來源都沒有依 MT_SPEC 6.4 保存逐格日報酬序列。部分 w-題有事件明細 csv.gz，o5 則是以相似成員合成，只作敏感度。
      所以這 1,015 格對 SPA 族群而言全部是「缺序列試驗」，各列「保存序列數估」記 0。

五、對下游的影響
  - DSR（mtlib.expected_max_sr／dsr；T 1,900、常態、每年 252 日，與 MT_SPEC 2.4 同口徑）：
    - E[max SR]/√V：N 5,676 時 3.720 → N 6,288 時 3.746；N_upper 10,741 時 3.878 → 11,642 時 3.898。
    - 達 DSR 0.95 所需的年化 SR，年化 V 0.25 時：
      正式 N 2.463 → 2.476，N_upper 2.542 → 2.552。
    - 年化 V 0.04 時：正式 N 1.344 → 1.349，N_upper 1.376 → 1.380。
    - 門檻約升 0.4～0.5%。判定仍主要由 V 決定。
  - p_bonf／N_missing：本次 612＋403 格都沒有序列。依 GOV-03 同一估法：
    N_missing ≈ max(6,288 − 3,804, 11,642 − 8,357) ＝ max(2,484, 3,285) ＝ 3,285（N_upper 口徑）。
    管線執行時仍依實際族群數計算（MON-58 G8、mtlib.n_missing）。
  - 已定版但 PREREG 寫入舊 N 的題目：依 MT_SPEC 6.3 不追溯。D-022 已規定判定報告要另列新 N 的 DSR 敏感度，現在新 N 是 6,288／11,642。
  - C3（D-018／D-022 指定直接用 5,676／10,741）：PREREG 若尚未定版，應改用本次帳尾 6,288／11,642（MT_SPEC 6.3：PREREG 定版時讀帳本最後一列）。
    本組不改 C3 文件，由 C3 研究席與總監處理。
  - governance/test/test_gov03.py 的 G5-05（最後一列累計 N＝5,676）與 G5-06（N_upper 鏈終值＝10,741）寫死 GOV-03 帳尾。
    本次追加後重跑這兩項會失敗：帳本現值為 6,288／11,642，逐列累計與 N_upper 鏈仍連續。
    本組依指示不改 test/。建議 MON-58R 或下一版把這兩項改為「第 285 行快照＝5,676／10,741」或「≥」。
  - MT_SPEC 2.7 的 N_upper 組成表與 2.4 的量級句仍寫 10,741／5,676。本組依指示不改 MT_SPEC。
    建議下一版（v1.3）增補一行「GOV-04 第 285～324 列：正式 N ＋612、N_upper ＋901（116 下界改實數），合計 6,288／11,642」。

六、檔案
  寫入（全部在 governance/ 內）：
    - trial_registry.csv（只追加第 285～324 列，共 40 列；經 gov03_registry.append_rows）
    - registry_chain.txt（append_rows 補鏈，325 行）
    - FREEZE.sha256（保留既有行；新增全檔 PREFIX 1～325 行；改 CHAIN 行與 registry_chain.txt 雜湊；納入 GOV04_* 三檔）
    - GOV04_append.py（核對資料、追加、CSV、FREEZE 更新的唯一來源）
    - GOV04_RECON.csv（每來源一列）
    - 本檔
  未改：
    - DECISIONS.md、MULTIPLE_TESTING_SPEC.txt、mtlib.py、gov03_registry.py、gov03_freeze.py、build_registry.py
    - strategy_families.csv、reconciliation.csv、test/
    - 第 1～284 列
  驗證：
    cd governance && python3 -I -B gov03_registry.py verify && grep -v '^#' FREEZE.sha256 | sha256sum -c
    其中 head -n 275／285 的 PREFIX 雜湊不變。
  重現：python3 -I -B GOV04_append.py plan（只印，不寫）。
