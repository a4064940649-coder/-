# 研究題目總索引（RESEARCH_INDEX）

文件整理員彙整，2026-12-24。只讀、只彙整：沒有跑回測、沒有算任何報酬、沒有改任何既有檔。

## 怎麼讀這份索引

- **一列＝試驗帳本的一列**。骨幹是 `governance/trial_registry.csv`（序 1～413，共 413 列）。帳尾：正式 N 6,547、N_upper 12,401（帳本序 413；D-351）。本索引各列「計入 N」加總＝6,547，與帳尾相符。
- **「在測什麼」**：優先取 `BACKLOG.md` 該題條目的標題，其次 `agents/INDEX.txt` 的首行摘要。開頭有「※」的是整理員依資料夾名與帳本結論欄推寫的，來源沒有現成的一句話。
- **「期間」**：只在帳本結論欄、BACKLOG 條目或題目標題裡明寫了日期區間時才填，括號註明出處（帳＝帳本、B＝BACKLOG）。其餘寫「未載」，請看依據檔。413 列中 356 列未載（見 INDEX_ISSUES 第 2 項）。
- **「結果」分六類**：
  - 通過：帳本寫明通過且被採用。**依這個分法目前 0 題**（LONG-S51 帳本寫照協定「通過」但壓線，BACKLOG 記為只當風險偏好選項、未採用，本索引列在結案）。
  - 不通過：測了一個改法或一條策略，判定不通過、不可用或不採用。
  - 結案：描述性、盤點、資料收集、資料不足而停、中止；或帳本結論欄沒寫判定（主因欄會註明）。
  - 進行中：已事前登記、還沒執行完。
  - 前推中：等未來的真實資料才判定。
  - 紀錄：不是試驗（帳本更正列、資料版本登記、獨立複核、稽核紀錄、結案列）。
- **「結論摘要／主因」**：直接節錄帳本結論欄（太長截斷，以「…」表示），數字都出自該欄；要引用請回到依據檔核對。
- **「決策」**：帳本該列提到的決策編號，加上 `governance/DECISIONS.md`（D-001～D-352）中提到該代號的決策；超過 7 項只列前 7 項並註明總數。
- 結果分類是整理員依帳本結論欄的用字歸類的，沒有逐份重讀 427 份 FINDINGS；帳本與 FINDINGS 對不上的已知例子列在 `INDEX_ISSUES.md`。
- 依指示沒有讀取的路徑（只列名）：`agents/live_tracking`、`agents/o_forward_infra_live`、`agents/mix05/forward`、`agents/c4a/forward`、NEW-06* 與 MIX-07 的前推目錄、`agents/n04_regime_base` 的結果檔、`xq_scripts/site/state` 的帳戶與淨值、`raw/` 下的 clone。

## 總覽

帳本列數 413。各結果類別：通過 0、不通過 195、結案 160、進行中 4、前推中 5、紀錄 49。

| 主題 | 列數 | 計入 N 合計 | 通過 | 不通過 | 結案 | 進行中 | 前推中 | 紀錄 |
|---|---|---|---|---|---|---|---|---|
| 月營收類（SURGE 選股定義與加條件） | 75 | 1,065 | 0 | 29 | 43 | 1 | 1 | 1 |
| 籌碼類（法人、融資券、借券、股權分散） | 20 | 224 | 0 | 14 | 6 | 0 | 0 | 0 |
| 事件類（公司事件、處置股） | 30 | 467 | 0 | 17 | 10 | 0 | 0 | 3 |
| 環境判斷類（大盤環境減碼、指數擇時、總經） | 47 | 404 | 0 | 27 | 15 | 2 | 1 | 2 |
| 資金配置類（部位、底倉、避險、跨資產、策略組合） | 53 | 2,690 | 0 | 31 | 21 | 0 | 0 | 1 |
| 進出場規則類（出場、續抱、分批） | 16 | 243 | 0 | 11 | 5 | 0 | 0 | 0 |
| 執行與容量類（成交、成本、零股、資金上限） | 11 | 7 | 0 | 1 | 10 | 0 | 0 | 0 |
| 其他選股與網路／書籍規則類（多因子、技術面、短線、波段） | 101 | 1,223 | 0 | 58 | 36 | 0 | 3 | 4 |
| 資料與治理類（資料版本、引擎、稽核複核、帳本更正） | 60 | 224 | 0 | 7 | 14 | 1 | 0 | 38 |
| 合計 | 413 | 6,547 | 0 | 195 | 160 | 4 | 5 | 49 |

## 目前還沒有結果的題目（進行中、前推中）

| 序 | 代號 | 在測什麼 | 結果 | 帳本結論欄節錄 | 決策 |
|---|---|---|---|---|---|
| 260 | NEW-10 | 美股 23/5 新制對台股影響的事件研究 | 前推中 | 結論待 2027-03／2027-06 評估 | D-030 |
| 266 | MIX-05 | 月底判環境 × MIX-02 凍結選股（M3／M4）前推研究 | 前推中 | 判定待前推 2028-12-31（可延至 2030-12-31） | D-001、D-043、D-044、D-045、D-046、D-047、D-048 等 31 項 |
| 340 | MIX-05-FWD | MIX-05 前推段計數列 | 前推中 | 段計數列（MIX-05 前推段）：依 D-044 Q6 比照 D-018 Q5「同一格跨段各計一次」，M3、M4 前推段各計一次，計入正式 N 2；序 266 MIX-05… | D-018、D-044 |
| 343 | C4-B-F | C4-B（GAPUP 貨幣擇時）F 段前推登記 | 前推中 | 登記列：C4-B F 段前推登記，計入 3 格（GAPUP、GAPUP_H、D1_MA200；後兩格不執行仍計入，依 D-054 Q-01）；實跑 0 | D-051、D-054、D-057、D-059 |
| 373 | S158 | SURGE 失效監測指標 M1～M3（只記錄、不觸發） | 前推中 | 每月只記錄、不觸發；登記時 M2＝0.0354 已在黃線下（帳） | D-155、D-158、D-173、D-181、D-182、D-183、D-184 等 15 項 |
| 383 | N04 | 0050 部位依 200 日線（D_MA200B）轉弱時降水位 | 進行中 | N04 REGIME-BASE，SURGE 衛星不動、0050 部位依 D_MA200B（LONG-TIMING 凍結）轉弱時降水位；2 格 RB_HALF（主格）、RB_… | D-195、D-222、D-223、D-224、D-225、D-263、D-266 等 8 項 |
| 397 | R2008 | SURGE 從 2008 年重做（只用 2008～2018 挑規則，2019 後只跑一次當否證） | 進行中 | R2008，SURGE 從 2008 年重做——開發窗 2008-01-02～2018-12-28 在事前寫死的 36 格（營收算法 3 × 名次 2 × 進場確認 3 ×… | D-275、D-276、D-277、D-278、D-279、D-280、D-282 等 52 項 |
| 398 | S-SURV | 把找得到的下市公司營收補回，估計既有回測的倖存者偏誤（揭露題） | 進行中 | S-SURV，揭露題、不判通過——現行凍結規則（W10_70、A10、E0、STD、前 10、季線＋20 日 >10%、底倉 30%）不動，只把營收換成併檔，估計既有回測（… | D-302、D-303、D-304、D-305、D-306、D-307、D-309 等 22 項 |
| 405 | N07b | N07 原樣，先掃描最低可行資金 C* 再跑（空頭反向整張版） | 進行中 | N07b BEAR-CONTRA-CAP，N07 規則原樣（SURGE 衛星不動、0050 部位依 D_MA200B 轉弱時一半改持流動性池輸家 5 檔），只把資金改為先掃… | D-051、D-266、D-268、D-270、D-272、D-277、D-279 等 22 項 |

另有三題在決策紀錄裡有、但帳本還沒有登記列（都還沒定版）：C4-D（處置股前推題，定版時限 2027-01-29，D-190、D-334）、C4-A（否證型前推紀錄，基期預計 2027-02-26，D-146）、GOV07c（SURGE 確認題，登記期限 2027-01-22、是否順延由產品擁有者 2027-01-19 決定，D-187、D-284、D-302）。

## 月營收類（SURGE 選股定義與加條件）

共 75 列：不通過 29、結案 43、進行中 1、前推中 1、紀錄 1

| 序 | 代號 | 在測什麼 | 家族 | 期間 | 計入 N | 結果 | 結論摘要／不通過主因（節錄帳本結論欄） | 依據檔 | 決策 |
|---|---|---|---|---|---|---|---|---|---|
| 16 | FAM-main_refine | 主策略細部改良（main_refine） | F01 | 未載 | 14 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/main_refine/FINDINGS.md | — |
| 17 | FAM-momentum_family | 價格動能家族（momentum_family，第 2 輪） | F01 | 未載 | 14 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/momentum_family/FINDINGS.md | — |
| 24 | FAM-rev_announce | 月營收公告時點與金融股（rev_announce） | F01 | 未載 | 10 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/rev_announce/FINDINGS.md | — |
| 28 | FAM-manual_screen | 免費網站手動選股版（manual_screen） | F01 | 未載 | 8 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/manual_screen/FINDINGS.md | — |
| 32 | FAM-o_largecap_leg | 大型股池第二條腿（o_largecap_leg） | F01 | 未載 | 7 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/o_largecap_leg/FINDINGS.md | — |
| 49 | FAM-tpex_main | 主策略延伸到上櫃股（tpex_main） | F01 | 未載 | 4 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/tpex_main/FINDINGS.md | — |
| 65 | FAM-revenue_longhistory | 主策略「52 週高點 × 月營收」2006～2020 長期樣本外（revenue_longhistory，第 2 輪） | F01 | 2006～2020（標題） | 1 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/revenue_longhistory/FINDINGS.md | — |
| 78 | S1 | 短線選股規則盤點（53 條舊規則）與統一引擎重跑 | F01 | 未載 | 0 | 結案 | 盤點 53 條舊短線選股規則；嚴格 ≤ 20 日的技術面規則扣成本後最好也輸 0050 6.7 個百分點；贏的全是「月營收事件、持有約 1 個月」 | agents/s1_shortterm_leaderboard/FINDINGS.md | D-002、D-012、D-043、D-049、D-051、D-078、D-159 等 20 項 |
| 79 | S2 | 月營收驚奇 SURGE 在較嚴成本下還剩多少、哪些細節能改善 | F01 | 未載 | 0 | 結案 | 帳本結論欄只寫「完成」，沒寫判定；判定見依據檔 | agents/s2_surge_strict_details/FINDINGS.md | D-126、D-164、D-247 |
| 80 | S3 | ※「贏家動能」版本能否重現（s3_winners_momentum） | F01 | 未載 | 0 | 結案 | 可重現（58.78%／44.02%；差異來自碎股部位占名額） | agents/s3_winners_momentum/FINDINGS.md | D-025、D-035、D-049、D-126、D-164、D-247、D-248 等 8 項 |
| 81 | S4 | 把 E3 版本的優勢留下、雜訊去掉（排除創新板、最小買進金額） | F01 | 未載 | 0 | 結案 | 排除創新板、最小買進金額（< 目標一半不買） | agents/s4_e3_purity/FINDINGS.md | D-247、D-248、D-251、D-252 |
| 86 | S9 | ※每月哪一天換股（訊號日）比較（s9_signal_timing） | F01 | 未載 | 34 | 結案 | A10 報酬兩格皆第 1／7（結構性：營收到齊後最早），回撤排 3、4 | agents/s9_signal_timing/FINDINGS.md | — |
| 88 | S11 | 季報盈餘驚奇當第二訊號（LONG-S11 標題所述） | F04 | 未載 | 6 | 結案 | 帳本結論欄只寫「完成」，沒寫判定；判定見依據檔 | agents/s11_pead_second_signal/FINDINGS.md | D-225 |
| 90 | S13 | ※大贏家進場前有沒有可辨認的特徵（s13_big_winner_features） | F04 | 未載 | 24 | 結案 | 帳本結論欄只寫「完成」，沒寫判定；判定見依據檔 | agents/s13_big_winner_features/FINDINGS.md | — |
| 92 | S15 | ※強勢股拉回買進（s15_strong_pullback） | F01 | 未載 | 3 | 結案 | 帳本結論欄只寫「完成」，沒寫判定；判定見依據檔 | agents/s15_strong_pullback/FINDINGS.md | — |
| 93 | S16 | ※SURGE 套用到上櫃股（s16_surge_otc） | F01 | 未載 | 3 | 結案 | 帳本結論欄只寫「完成」，沒寫判定；判定見依據檔 | agents/s16_surge_otc/FINDINGS.md | — |
| 94 | S17 | 營收驚奇的定義家族（不同算法；LONG-S17 標題所述） | F01 | 未載 | 12 | 結案 | NOMU 51.03／67.11、STD 46.23／55.33（第 2）、SM3、W36、ROB、RATE、W12 | agents/s17_surge_definition_family/FINDINGS.md | D-225 |
| 95 | S18 | 現行策略的每月名單產生器＋前瞻紙上追蹤 | F01 | 未載 | 0 | 結案 | 帳本結論欄只寫「完成」，沒寫判定；判定見依據檔 | agents/s18_live_list/FINDINGS.md | — |
| 96 | S19 | ※XQ 選股門檻對照（s19_xq_threshold） | F01 | 未載 | 11 | 結案 | 帳本結論欄只寫「完成」，沒寫判定；判定見依據檔 | agents/s19_xq_threshold/FINDINGS.md | — |
| 97 | S20 | 持續成長篩選（LONG-S20 標題所述） | F01 | 未載 | 8 | 結案 | 帳本結論欄只寫「完成」，沒寫判定；判定見依據檔 | agents/s20_persistent_growth/FINDINGS.md | — |
| 98 | S21 | ※同產業營收共振（s21_industry_resonance） | F04 | 未載 | 6 | 結案 | 帳本結論欄只寫「完成」，沒寫判定；判定見依據檔 | agents/s21_industry_resonance/FINDINGS.md | — |
| 101 | S24 | ※報酬來源拆解（大盤、因子、選股；s24_return_attribution） | F01 | 未載 | 0 | 結案 | 2019 起算術 43.80% ＝ 無風險 1.0＋大盤 32.6（CAPM β≈0.97，不是 0.23）＋因子淨 +2.6（小型 −4.2、價值 −0.6、動能 +4.… | agents/s24_return_attribution/FINDINGS.md | — |
| 102 | S25 | 因子動能（講義做法）在台股是否成立 | F04 | 未載 | 4 | 不通過 | 因子動能台股方向同講義但不顯著（差 +0.85%／月，t 1.55；WIN Sharpe 只多 0.03）；產業動能涵蓋因子動能（與講義相反） | agents/s25_factor_momentum/FINDINGS.md | D-127、D-134、D-137、D-141、D-142、D-333 |
| 104 | S27 | 「期待區間」：落後 0050 多久、多深算正常 | F01 | 未載 | 0 | 結案 | 某 12 個月輸 0050（5 年 97%）、一年以上追不上（88%）屬正常；警戒 A（36 個月年化落後 > 8）、E（相對前高 < −24%），紅燈＝同月兩條 | agents/s27_expectation_ranges/FINDINGS.md | — |
| 106 | S29 | ※課程講義的 QMV 篩選（s29_course_qmv） | F04 | 未載 | 6 | 不通過 | 不通過（驗證 0/20、−3.90；隨機遞補更好） | agents/s29_course_qmv/FINDINGS.md | — |
| 108 | S31 | ※產業中性化（s31_industry_neutral） | F04 | 未載 | 4 | 不通過 | 不通過（驗證中位數 −4.68，5/20）；中性化越徹底越差，最賺 5 筆占比反而升高 | agents/s31_industry_neutral/FINDINGS.md | — |
| 110 | S33 | ※52 週高點過濾（s33_52w_high） | F04 | 未載 | 5 | 不通過 | 不通過（驗證 2/20、−6.10） | agents/s33_52w_high/FINDINGS.md | — |
| 111 | S35 | ※上櫃轉機股（s35_turnaround_otc） | F01 | 未載 | 0 | 不通過 | 不通過（差 +2.64，t 1.18；兩段方向不同） | agents/s35_turnaround_otc/FINDINGS.md | — |
| 113 | S36 | ※營收公布後立即進場（s36_announce_entry） | F01 | 未載 | 9 | 不通過 | 不通過（Tasi 28 個月；T0 不過；驗證好處幾乎全來自 2408 一筆；全期主跑無差別） | agents/s36_announce_entry/FINDINGS.md | — |
| 118 | S41 | ※15 日期限保險／金控股怎麼處理（s41_ins15_handling） | F04 | 未載 | 2 | 結案 | 維持現狀 (a)（(b) 無差、(c) 較差）；make_list.py 說明文字已補 | agents/s41_ins15_handling/FINDINGS.md | — |
| 119 | S42 | 實盤可預期報酬描述（不測新規則） | F01 | 未載 | 0 | 結案 | 實盤可預期報酬描述（中性約 42%），不測新規則 | agents/s42_realistic_expectation/FINDINGS.md | — |
| 121 | S44 | 名次＋最低 SURGE 門檻 | F01 | 未載 | 5 | 不通過 | 不通過（凍結 ABS_2.5 訓練 +0.38、驗證 −0.79；被剔除股票不是假性爆發，含 2482 大贏家） | agents/s44_rank_plus_threshold/FINDINGS.md | — |
| 122 | S45 | 股池門檻家族（成交值×股價 15 格，正式開關全開 | F01 | 未載 | 14 | 結案 | 現行−家族中位數 +1.85 個百分點 <3 → 沒被挑過、不打折；第 1 名很薄（領先 0.01 個百分點）；保守參考 44.50% | agents/s45_universe_threshold_family/FINDINGS.md | — |
| 123 | S46 | 動能門檻家族（45 格，正式開關 | F01 | 未載 | 44 | 結案 | 成功（56 項，最大差 0.0049 個百分點）→ 網站風險表加「參數挑選後可預期 40.4%」，履歷報告同步 | agents/s46_momentum_gate_family/FINDINGS.md | D-136、D-143、D-144 |
| 137 | S60 | 因子歸因（正式淨值 | F04 | 未載 | 0 | 結案 | CAPM α +12.2（t 2.68）→ 四因子＋營收 α +5.16（t 1.18），58% 可由因子解釋，主要是動能＋營收動能；五因子 +13.1；XQ 版扣因子 α≈0 | agents/s60_factor_attribution/FINDINGS.md | — |
| 145 | S68 | 上櫃獨立股池（正式開關＋除權息修正 | F01 | 未載 | 2 | 不通過 | 對 0050 超額 −1.19（t −0.30）／2019 起 −1.61（t −0.28）、3/20 條為正 → 不支持；與 S16 同向 | agents/s68_otc_universe_oos/FINDINGS.md | — |
| 147 | S70 | 獲利確認（營業虧損不買／毛利資產低不買／依毛利資產排序 | F04 | 未載 | 3 | 不通過 | 不通過（獲利能力確認未改善） | agents/s70_profitability_confirm/FINDINGS.md | D-277 |
| 149 | S72 | S72 安慰劑檢定：超額來自 SURGE 排名，還是來自「季線＋動能＋集中」這個殼？ | F01 | 未載 | 0 | 結案 | 成功；公平版（檔數對齊，1000 次）現行仍顯著（p 0.001），但 2016～2018 不顯著、對 SURGE 前 50 名內隨機的差約 14.5 個百分點 | agents/s72_surge_placebo/FINDINGS.md | — |
| 150 | S73 | 開局大跌的歷史 | F01 | 未載 | 0 | 結案 | 6 日 −13% 非常少見（117 次新起跑僅 1 次更差）；最差 10% 起點之後 12 個月中位數 +34%（與平常相近）；第 6 日停手改放 0050 的 12 個月… | agents/s73_bad_start_history/FINDINGS.md | — |
| 153 | S76 | 前後段診斷 | F01 | 未載 | 0 | 結案 | 前後段診斷——SURGE 排名廣度前後段一樣有效（等級相關 0.046／0.049；季線上前 50 名對 0050 +10.4／+10.7），差在①前 10 名大飆股只在 … | agents/s76_early_vs_late_diagnosis/FINDINGS.md | — |
| 154 | S77 | 只用 2008–2015 訂規則（147 格）、後段驗證一次 | F01 | 2008～2015 訂規則、後段驗證（BACKLOG） | 146 | 不通過 | 挑到的仍是同一個 SURGE（改 120 日線、不設漲幅門檻），前段 +4.59（t 1.28，不顯著），後段 37.80% 對現行 38.86%（−1.06；20 條路徑… | agents/s77_rule_from_early_period/FINDINGS.md | D-030 |
| 155 | S78 | 全期四區塊交叉驗證（288 格 | F01 | 未載 | 288 | 不通過 | 區塊外四塊超額 +7.1／−0.7／+23.2／+16.8，2013–2016 沒贏；前後段差距沒縮（11.43→13.28） | agents/s78_full_period_consistent_rule/FINDINGS.md | D-272 |
| 156 | S79 | 營收加其他資訊（110 格 | F04 | 未載 | 109 | 不通過 | 訓練段 0 格合格，凍結＝現行；變體到後段中位數比現行少 3.26，現行排第 15／110 | agents/s79_revenue_plus_other_signals/FINDINGS.md | — |
| 159 | S82 | 大贏家依賴 | F01 | 未載 | 0 | 結案 | 帳本結論欄是別題殘句；BACKLOG：前 5%（32 筆）交易占獲利約 75%，拿掉後年化 23.5%→13.4%（見 INDEX_ISSUES 1） | agents/s82_big_winner_dependence/FINDINGS.md | — |
| 164 | S87 | 課程講義未測做法 | F04 | 未載 | 16 | 結案 | 課程講義未測做法——講義現有 12 項做法中 10 項已測、1 項做不到（ROIC 缺資產負債表）、1 項沒測過（風格 ETF 順風檢查換 0050 部位）→ 照協定測，不… | agents/s87_course_notes_untested/FINDINGS.md | D-127 |
| 165 | S88 | 財報品質過濾（20 格 | F04 | 未載 | 19 | 不通過 | 訓練期「應計高或現金流負不買」+3.12（20/20），驗證期 −3.16（0/20），擋掉 2408 等大贏家；與隨機剔除無分別 | agents/s88_fundamental_quality_filter/FINDINGS.md | — |
| 169 | S92 | 應收／存貨與財報實際公告日（12 格 | F04 | 未載 | 12 | 不通過 | 凍結格訓練 +0.98、驗證 −2.84（0/20），隨機剔除 20 次全部比它好；存貨類擋到 AI 伺服器／散熱大贏家；S88 改用實際公告日仍 −5.05，時點不是原因… | agents/s92_receivables_inventory_filing/FINDINGS.md | — |
| 171 | S94 | 補齊營收涵蓋（KY 與下市公司 | F01 | 未載 | 2 | 結案 | 補齊營收涵蓋（KY 與下市公司）——官方彙總表補得了 KY（涵蓋率 91%→99.5%）、補不了下市公司（2013 起無任何後來下市者）→ 存活者偏誤仍無法實測 | agents/s94_revenue_coverage_ky/FINDINGS.md | — |
| 172 | S95 | 「財報剛公告／季報月進場較好」樣本外檢驗 | F04 | 未載 | 1 | 結案 | 2008～2015 合併平均超額差 −1.1（p 0.65）；S92 的觀察只靠 2022 年後（2016～2021 的 ≤10 天組方向相反） | agents/s95_fresh_filing_oos/FINDINGS.md | — |
| 173 | S96 | 估值（官方本益比／淨值比／殖利率，10 格 | F04 | 未載 | 10 | 不通過 | 凍結格驗證 −5.14（0/20），擋掉 2408、3047、1524 | agents/s96_valuation/FINDINGS.md | — |
| 179 | S102 | U1（上期前 10 名遞補）／U2（破線賣出後站回買回 | F01 | 未載 | 5 | 不通過 | 兩題都不通過，正式策略不改 | agents/s102_u1_u2/FINDINGS.md | — |
| 184 | S107 | ROIC／研發強度品質過濾（講義最後一項未測做法 | F04 | 未載 | 4 | 不通過 | 不通過 | agents/s107_roic_quality/FINDINGS.md | — |
| 186 | S109 | 訊號新鮮度（U3 | F01 | 未載 | 3 | 不通過 | 不通過 | agents/s109_signal_freshness/FINDINGS.md | — |
| 229 | LONG-S27 | LONG-S27 FINDINGS：S27「期待區間」用 2008～2026 長期帳戶重做（研究席，2026-12-06 | F01 | 2008～2026（標題） | 0 | 結案 | 描述題不加試驗 | agents/long_s27/FINDINGS.md；agents/long_s27/PREREG.txt | — |
| 231 | LONG-S46 | LONG-S46 FINDINGS：S46「進場動能門檻 × 回看期 × 深度」45 格家族，2008-01～2026- | F01 | 2008-01～2026（標題） | 44 | 結案 | 動能閘門家族 45 格 | agents/long_s46/FINDINGS.md；agents/long_s46/PREREG.txt | — |
| 232 | LONG-S17 | 營收驚奇定義家族 20 年重跑 | F01 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 12 | 結案 | 營收驚奇定義家族 20 年重跑，主格 W10_70 不是事後挑的：訓練段 7.73%（7 種第 3、P3 +0.92）、驗證段 47.28%（第 2、P3 +2.26）；但… | agents/long_s17/FINDINGS.md；agents/long_s17/PREREG.txt | — |
| 233 | LONG-S42 | 實盤可預期報酬長期版（描述性） | F01 | 訓練 2008～2018（B） | 0 | 結案 | 描述性、不選格 | agents/long_s42/FINDINGS.md；agents/long_s42/PREREG.txt | D-174 |
| 234 | LONG-S72 | 安慰劑檢定長期版（描述性） | F01 | 訓練 2008～2018（B） | 0 | 結案 | 描述性安慰劑 | agents/long_s72/FINDINGS.md；agents/long_s72/PREREG.txt | — |
| 239 | LONG-S20 | 持續成長篩選 20 年版 | F01 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 8 | 不通過 | 持續成長篩選 20 年版不通過 | agents/long_s20/FINDINGS.md；agents/long_s20/PREREG.txt | — |
| 241 | LONG-S11 | LONG-S11 研究報告：季報盈餘驚奇（SUE⊥）當第二訊號——用最長可得資料重跑（研究席，2026-12-06） | F04 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 6 | 不通過 | 季報盈餘驚奇當第二訊號，2014-05 起長期版不通過 | agents/long_s11/FINDINGS.md；agents/long_s11/PREREG.txt | — |
| 242 | LONG-S133 | LONG-S133：SURGE 進場加籌碼確認（外資持股 FH、董監持股淨增減 DSNET 兩訊號 16 格），原格原判 | F04 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 16 | 不通過 | 籌碼確認層（外資持股、董監持股）20 年版不通過 | agents/long_s133/FINDINGS.md；agents/long_s133/PREREG.txt | — |
| 243 | LONG-S133B | LONG-S133B：SURGE 進場加籌碼確認（董監質押 PLEDGE、內部人轉讓事前申報 PDSELL 兩訊號 16 | F04 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 16 | 不通過 | 董監質押／事前申報轉讓 16 格訓練段 0 格合格，判未通過；原凍結格 C2 長期重判未通過（驗證 47.82% 對基底 50.15%，0／20） | agents/long_s133b/FINDINGS.md；agents/long_s133b/PREREG.txt | — |
| 244 | LONG-S45 | LONG-S45 FINDINGS：S45「股池門檻家族（60 日均成交值 × 股價 15 格）」原格原判定，2008- | F01 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 14 | 結案 | 股池門檻家族長期版判「沒被挑過」（訓練 P3 +0.00、驗證 +1.63），不改預設；試驗數 +14，排序後累計 4450 | agents/long_s45/FINDINGS.md；agents/long_s45/PREREG.txt | — |
| 248 | SURGE-DIAG | 現行 SURGE 弱點體檢（描述性） | F01 | 未載 | 0 | 結案 | 描述性弱點體檢，不測新規則 | agents/surge_diag/FINDINGS.md | — |
| 268 | LONG-S32 | S32 長期重跑（中止） | F01 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 0 | 結案 | 中止，無結果 | agents/long_s32/；agents/long_s32/PREREG_AMEND1.txt | D-016 |
| 286 | CORR-D022-BT_REVENUE_ROBUST | 早期營收策略穩健性回測補登 | F01 | 未載 | 5 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「output/… | bt_revenue_robust.py | D-022 |
| 291 | CORR-D022-BT_FINAL_RULE | 早期最終規則回測補登 | F01 | 未載 | 4 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「output/… | bt_final_rule.py | D-022 |
| 298 | CORR-D022-INDUSTRY_REVENUE_LONG | 產業營收循環長期驗證（industry_revenue_long） | F04 | 未載 | 12 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「industr… | agents/industry_revenue_long/FINDINGS.md | D-022 |
| 325 | CORR-D023-BT_REVENUE | 早期營收回測（bt_revenue.py）補登 | F01 | 未載 | 7 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：研究根目錄早期回測「bt_revenue.py」帳上查無列（o5 missing_members 亦… | bt_revenue.py | D-023 |
| 337 | CORR-D027-BT_REVENUE_DAY15 | 早期 bt_revenue 換股日 15 日 7 格補計 | F01 | 未載 | 7 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：依 D-027(2)，bt_revenue 換股日 15 日的 7 格（R1Q5、R2Q5、R3、R… | bt_revenue.py | D-027 |
| 354 | S147 | 現行 SURGE 補做滾動推進與蒙地卡羅（描述性） | F01 | 未載 | 0 | 結案 | 描述性：現行 SURGE 補做滾動推進（WFE 3 年窗 129%、5 年窗 97%、擴張窗 132%；選格不穩定）與蒙地卡羅（最大回撤 95% 分位 −40.7%～−45… | agents/s147_wfa_mc/FINDINGS.md | D-136、D-143、D-150 |
| 372 | S156 | 營收動能年代解剖（2019 年前後落差） | F01 | 未載 | 0 | 結案 | 描述性：營收動能年代解剖；2019 年前後落差原因無法確定（選擇偏誤、因子預測力變化、資料覆蓋皆無法分辨；市場結構僅相容）；不得據此改規則；未獨立重現（REP-S156 進… | agents/s156_revenue_momentum_eras/FINDINGS.md | D-155、D-158、D-173、D-177、D-182、D-291 |
| 373 | S158 | SURGE 失效監測指標 M1～M3（只記錄、不觸發） | F01 | 未載 | 0 | 前推中 | 每月只記錄、不觸發；登記時 M2＝0.0354 已在黃線下（帳） | agents/s156_revenue_momentum_eras/FINDINGS.md | D-155、D-158、D-173、D-181、D-182、D-183、D-184 等 15 項 |
| 397 | R2008 | SURGE 從 2008 年重做（只用 2008～2018 挑規則，2019 後只跑一次當否證） | F01 | 開發窗 2008-01-02～2018-12-28；保留窗 2018-12-28～2026-10-22（帳） | 36 | 進行中 | R2008，SURGE 從 2008 年重做——開發窗 2008-01-02～2018-12-28 在事前寫死的 36 格（營收算法 3 × 名次 2 × 進場確認 3 ×… | agents/r2008_redo/；agents/r2008_redo/PREREG.txt | D-275、D-276、D-277、D-278、D-279、D-280、D-282 等 52 項 |
| 401 | CORR-D331-R2008 | R2008 登記列 N_upper 增量更正 | F01 | 未載 | 0 | 紀錄 | 序 397 R2008 登記列的 N_upper 增量由 ＋124 更正為 ＋126（帳上 N_upper 12,220→12,222；正式 N 不變，仍 ＋36）。理由：… | agents/r2008_redo/；agents/r2008_redo/PREREG.txt | D-018、D-316、D-330、D-331 |

## 籌碼類（法人、融資券、借券、股權分散）

共 20 列：不通過 14、結案 6

| 序 | 代號 | 在測什麼 | 家族 | 期間 | 計入 N | 結果 | 結論摘要／不通過主因（節錄帳本結論欄） | 依據檔 | 決策 |
|---|---|---|---|---|---|---|---|---|---|
| 67 | FAM-w12_gap_fill_daytrade | ※跳空回補當沖（w12_gap_fill_daytrade） | F11 | 未載 | 1 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w12_gap_fill_daytrade/ | — |
| 99 | S22 | ※三大法人買超當確認訊號（s22_institutional_confirm） | F04 | 未載 | 0 | 結案 | 三大法人逐股逐日只到 2021-10-08 起，可用 60 個訊號月 < 72，沒寫 PREREG、沒算報酬 | agents/s22_institutional_confirm/FINDINGS.md | — |
| 105 | S28 | ※融資變化當確認訊號（s28_margin_confirm） | F04 | 未載 | 4 | 不通過 | 不通過（驗證 0/20、−7.02；比隨機剔除還差） | agents/s28_margin_confirm/FINDINGS.md | — |
| 167 | S90 | 三大法人買賣超（2015 起完整資料，30 格 | F04 | 未載 | 30 | 不通過 | 法人特徵與交易報酬等級相關 −0.07～+0.08；「法人買超才買」訓練期就 −1.7～−10.2；凍結格（投信賣超不買）訓練 +1.04、驗證 −5.08（0/20），比… | agents/s90_institutional_flow/FINDINGS.md | — |
| 168 | S91 | 融資融券與借券（2015 起，28 格 | F04 | 未載 | 28 | 不通過 | 凍結格訓練 +1.44、驗證 −10.35（0/20），比隨機剔除差 | agents/s91_margin_short_interest/FINDINGS.md | — |
| 170 | S93 | 集保大戶／散戶持股變化（12 格，含 2 格出場端 | F04 | 未載 | 12 | 不通過 | 訓練期全部為負（進場過濾 −7～−14；出場 −1.4～−2.3），驗證 −1.07（5/20），提早賣掉大贏家 3017、沒救到任何大輸家 | agents/s93_tdcc_holder_concentration/FINDINGS.md | — |
| 189 | S112 | 外資台指期淨未平倉波段 | F07 | 未載 | 8 | 不通過 | 不可用 | agents/s112_foreign_oi_swing/FINDINGS.md | — |
| 193 | S116 | 融券強制回補軋空 | F09 | 未載 | 6 | 不通過 | 不可用 | agents/s116_short_squeeze/FINDINGS.md | — |
| 202 | S125 | 集保股東人數減／大戶比增選股 | F04 | 未載 | 6 | 不通過 | 不通過 | agents/s125_tdcc_holders/FINDINGS.md | D-131 |
| 208 | S131 | 個股籌碼與持股資料收集（美股、期交所、籌碼） | F04 | 未載 | 0 | 結案 | 改為純資料收集（美股與國際市場、期交所、個股籌碼與持股，全歷史、雙來源核對、附 SOURCE／COVERAGE），S132 先建多訊號合成＋多策略配置引擎與候選訊號清單；資… | agents/s131_ownership_flow/FINDINGS.md | D-077 |
| 210 | S133 | SURGE 加籌碼確認層 | F04 | 未載 | 32 | 不通過 | 未通過（兩凍結候選驗證期輸原版 SURGE，DSR 0.22～0.23） | agents/s133_chip_overlay/FINDINGS.md；agents/s133_chip_overlay/PREREG.txt | — |
| 282 | CORR-D018-W12_FOREIGN_FLOW_BOLLINGER | w12 外資總買超布林擇時（北向資金布林擇時的台股版） | F07 | 未載 | 18 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：原題（2026-10-27，o5 前）未入任何帳列；o5 只列 missing_members 合成… | agents/w12_foreign_flow_bollinger_timing/FINDINGS.md | D-018 |
| 295 | CORR-D022-INSTITUTIONS | 台灣資本機構怎麼賺錢？散戶（只做現股）能複製哪些？ | F15 | 未載 | 5 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「institu… | agents/institutions/FINDINGS.md | D-022 |
| 299 | CORR-D022-INSIDER_PUBLIC | 合法公開的內部人與公司行為申報（insider_public） | F09 | 未載 | 10 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「insider… | agents/insider_public/FINDINGS.md | D-022 |
| 309 | CORR-D022-W1_TRUST_FIRST_BUY | 投信首買／投信認養中小型股（chips） | F11 | 未載 | 5 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w1_trus… | agents/w1_trust_first_buy_small/FINDINGS.md | D-022 |
| 347 | S140 | ※借券訊號（s140_sbl_signal） | F16 | 未載 | 13 | 不通過 | 不通過，結案：訓練 12 格無一過 T0；凍結格 LVL｜B｜X50 驗證段對 0050 −6.42 個百分點（0/20）；B-VOL 暫定未打贏。計入正式 N 13（PR… | agents/s140_sbl_signal/FINDINGS.txt；agents/s140_sbl_signal/PREREG.txt | D-127、D-128、D-132、D-142、D-144 |
| 349 | S142 | ※融資融券相關公告（s142_margin_notices） | F09 | 未載 | 11 | 不通過 | 不通過，結案：避開凍結格 EXIT_ENT 驗證段對 SURGE −5.25 個百分點（1/20）；買進凍結格 DN_H10 訓練 T0 未過、驗證對 0050 +2.28… | agents/s142_margin_notices/FINDINGS.txt；agents/s142_margin_notices/PREREG.txt | D-018、D-044、D-129、D-130、D-133、D-134、D-142 等 8 項 |
| 351 | S144 | ※上櫃資金流（s144_otc_flows） | F16 | 未載 | 11 | 不通過 | 不通過，結案：訓練 11 格無一贏 0050；凍結格 FL｜M300 驗證段對 0050 −4.11 個百分點（0/20）；B-VOL 暫定未打贏。計入正式 N 11（PR… | agents/s144_otc_flows/FINDINGS.txt；agents/s144_otc_flows/PREREG.txt | D-131、D-132、D-142 |
| 357 | S148 | ※自營商避險（s148_dealer_hedge） | F16 | 未載 | 12 | 不通過 | 不通過，結案：訓練 12 格全輸 0050，T0 不過；凍結格 H5｜W300 驗證期對 0050 −15.03 個百分點（0/20），V1～V4 皆不過；B-VOL 未打… | agents/s148_dealer_hedge/FINDINGS.md；agents/s148_dealer_hedge/PREREG.txt | D-137、D-139、D-142、D-144 |
| 360 | S151 | ※投信季底作帳（s151_trust_quarter_end） | F09 | 未載 | 12 | 不通過 | 不通過，結案：訓練 12 格對不剔除骨架全為負（0/20），T0 無一通過；凍結格 T50｜W10｜H20 驗證期對骨架 +0.10、對 0050 −1.27（0/20）；… | agents/s151_trust_quarter_end/FINDINGS.md；agents/s151_trust_quarter_end/PREREG.txt | D-142、D-144 |

## 事件類（公司事件、處置股）

共 30 列：不通過 17、結案 10、紀錄 3

| 序 | 代號 | 在測什麼 | 家族 | 期間 | 計入 N | 結果 | 結論摘要／不通過主因（節錄帳本結論欄） | 依據檔 | 決策 |
|---|---|---|---|---|---|---|---|---|---|
| 11 | FAM-o_disposal_rejudge | 主策略要不要排除處置股（o_disposal_rejudge） | F10 | 未載 | 18 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/o_disposal_rejudge/FINDINGS.md | — |
| 21 | FAM-o_msci_inclusion_avoid | 主策略的 MSCI 新納入股避開規則（o_msci_inclusion_avoid） | F09 | 未載 | 12 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/o_msci_inclusion_avoid/FINDINGS.md | — |
| 59 | FAM-o_cb_board_runup | CB 發行前推升的事前可交易版本（主題，閘門關閉），以及替代題「新上市股的內部人鎖定期供給」（o_cb_board_ru | F09 | 未載 | 2 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/o_cb_board_runup/FINDINGS.md | — |
| 60 | FAM-o_issuance_avoid | 可轉債與現金增資的避開名單——主策略是不是站在「選在高點發行」的公司對面？（o_issuance_avoid） | F09 | 未載 | 2 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/o_issuance_avoid/FINDINGS.md | — |
| 73 | O9 | ※早期 o9 四題（處置股相關，F10） | F10 | 未載 | 46 | 不通過 | o9 四題皆不可投資 | agents/original_o9/ | — |
| 74 | O13 | 處置腿 d0（只做上市）可執行重建與結案判定 | F10 | 未載 | 208 | 不通過 | K1 觸發，結案（不可投資） | agents/o_disposal_d0_exec_close/FINDINGS.md | — |
| 91 | S14 | ※公司事件補充腿（s14_corporate_events；LONG-S14 稱處置股補充腿） | F09 | 未載 | 4 | 結案 | 帳本結論欄只寫「完成」，沒寫判定；判定見依據檔 | agents/s14_corporate_events/FINDINGS.md | D-074、D-075、D-076 |
| 183 | S106 | 新股抽籤＋處置股盤點 | F09 | 未載 | 0 | 結案 | 抽籤（篩選：現增價差 ≥5%、初上市櫃興櫃價差 ≥20%，撥券日開盤賣，扣 20 元處理費、50 元郵寄費、賣出成本）每身分證年期望淨收益 2020～2025 中位數約 1… | agents/s106_ipo_events/FINDINGS.md | — |
| 192 | S115 | 財報季效應（截止日後營收年增率前 1/5 | F09 | 未載 | 6 | 不通過 | 不可用 | agents/s115_earnings_season/FINDINGS.md | — |
| 195 | S118 | 現金增資除權前買進 | F09 | 訓練 2015-04～2019-04（B） | 8 | 不通過 | 不可用 | agents/s118_rights_issue/FINDINGS.md | — |
| 199 | S122 | 股利公告驚奇 | F09 | 未載 | 7 | 不通過 | 不通過 | agents/s122_dividend_surprise/FINDINGS.md | — |
| 204 | S127 | 庫藏股公告後買進 | F09 | 未載 | 7 | 不通過 | 不通過 | agents/s127_buyback/FINDINGS.md | — |
| 213 | S136 | 事件驅動第二策略：取代 SURGE 組合部分 0050 | F09 | 未載 | 14 | 不通過 | 未通過（不建議把事件部位放進 SURGE 組合） | agents/s136_event_sleeve/FINDINGS.md；agents/s136_event_sleeve/PREREG.txt | — |
| 240 | LONG-S14 | 處置股補充腿 2011 起長期版 | F09 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 8 | 不通過 | 處置股補充腿 2011 起長期版不通過 | agents/long_s14/FINDINGS.md；agents/long_s14/PREREG.txt | D-076、D-282 |
| 254 | NEW-04 | 現金減資事件 | F09 | 未載 | 7 | 不通過 | 不通過（事件股顯著落後同池） | agents/new04/FINDINGS.md；agents/new04/PREREG.txt | — |
| 255 | NEW-05 | 公開收購事件 | F09 | 未載 | 7 | 不通過 | 不通過（盲測） | agents/new05/FINDINGS.md；agents/new05/PREREG.txt | D-203 |
| 258 | NEW-07 | 內部人贈與申報 | F09 | 未載 | 7 | 不通過 | 不通過（只過 K3） | agents/new07/FINDINGS.md；agents/new07/PREREG.txt | — |
| 259 | NEW-09 | 私募普通股 | F09 | 未載 | 7 | 不通過 | 不通過（只過 K3） | agents/new09/FINDINGS.md；agents/new09/PREREG.txt | — |
| 271 | NEW-08 | 低波動／低 β 防禦組合（未開跑即停） | F09 | 未載 | 0 | 結案 | 低波動／低 β 防禦組合已有 6 題同核心全不通過（2019 後低配台積電、崩盤時低 β 一樣跌），方向結案；景氣燈號擇時本機只有修正值（vintage 僅 2026-11… | agents/new08/ | — |
| 292 | CORR-D022-ATTENTION_DISPOSAL | 注意股／處置股機制研究補登 | F10 | 未載 | 10 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「attenti… | agents/attention_disposal_mechanism/FINDINGS.md | D-022 |
| 293 | CORR-D022-ETF_REBALANCE | ETF 成分股調整事件（第 2 輪新題）— FINDINGS（全文） | F09 | 未載 | 28 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「etf_reb… | agents/etf_rebalance/FINDINGS.md | D-022 |
| 294 | CORR-D022-EVENTS | 公司事件組 FINDINGS（研究員中途被停止；主研究員依 results.json 整理） | F09 | 未載 | 36 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「events」… | agents/events/FINDINGS.md | D-022 |
| 329 | CORR-D023-BT_RULE_EVENTS | 早期事件規則回測補登 | F09 | 未載 | 6 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：研究根目錄早期回測「bt_rule_events.py」帳上查無列（o5 missing_membe… | bt_rule_events.py | D-023 |
| 331 | CORR-D023-BT_DISPOSAL_STRATEGY | 早期處置股策略回測（計 0） | F10 | 未載 | 0 | 紀錄 | 研究根目錄早期回測「bt_disposal_strategy.py」帳上查無列（o5 missing_members 亦未收錄）；核實計入 2 格，計入正式 N 0（無），… | bt_disposal_strategy.py | D-023 |
| 332 | CORR-D023-BT_DISPOSAL_ROBUST | 早期處置股穩健性回測補登 | F10 | 未載 | 6 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：研究根目錄早期回測「bt_disposal_robust.py」帳上查無列（o5 missing_m… | bt_disposal_robust.py | D-023 |
| 333 | CORR-D023-BT_DISPOSAL_PROXY_HISTORY | 早期處置股代理歷史（計 0） | F10 | 未載 | 0 | 紀錄 | 研究根目錄早期回測「bt_disposal_proxy_history.py」帳上查無列（o5 missing_members 亦未收錄）；核實計入 1 格，計入正式 N … | bt_disposal_proxy_history.py | D-023 |
| 334 | CORR-D023-BT_DISPOSAL_TPEX | 早期上櫃處置股回測（計 0） | F10 | 未載 | 0 | 紀錄 | 研究根目錄早期回測「bt_disposal_tpex.py」帳上查無列（o5 missing_members 亦未收錄）；核實計入 1 格，計入正式 N 0（無），只入 N… | bt_disposal_tpex.py | D-023 |
| 345 | C4-E | C4-E（PEAD-M 前推） | F09 | 未載 | 0 | 結案 | C4-E（PEAD-M 前推）結案、不開前推：MON-C4E-P1 不可核准（B8、m11、n8；上櫃事件可得日與基準分布有前視疑慮），未產生任何前推資料。計入正式 N 0… | agents/c4e/ | D-122、D-123、D-124、D-125、D-126、D-155 |
| 348 | S141 | ※重大訊息事件（s141_mops_events；NEXT_HYPOTHESES 稱法說會、澄清報導） | F09 | 未載 | 11 | 不通過 | 不通過，結案：買進凍結格 CLRDN_H10 驗證段對 0050 −11.95 個百分點（0/20）；避開凍結格 SKIP_CLR20 對 SURGE −1.93（0/20… | agents/s141_mops_events/FINDINGS.txt；agents/s141_mops_events/PREREG.txt | D-128、D-129、D-133、D-142 |
| 364 | S152 | ※公司治理事件（s152_governance_events） | F09 | 未載 | 0 | 結案 | 資料不足，依事前規則停，結案：登記 9 格（避開 5、買進 4）沒有一格達最低樣本數（SKIP_CHX60 訓練擋 1／279 檔次，門檻 30；解除事件正式池 5、寬鬆池… | agents/s152_governance_events/FINDINGS.md；agents/s152_governance_events/PREREG.txt | D-142、D-144、D-145、D-177、D-223 |

## 環境判斷類（大盤環境減碼、指數擇時、總經）

共 47 列：不通過 27、結案 15、進行中 2、前推中 1、紀錄 2

| 序 | 代號 | 在測什麼 | 家族 | 期間 | 計入 N | 結果 | 結論摘要／不通過主因（節錄帳本結論欄） | 依據檔 | 決策 |
|---|---|---|---|---|---|---|---|---|---|
| 85 | S8 | 壓回撤：單檔上限／衛星比例（LONG-S8 標題所述） | F05 | 未載 | 5 | 結案 | 帳本結論欄只寫「完成」，沒寫判定；判定見依據檔 | agents/s8_drawdown_cap/FINDINGS.md | D-272 |
| 100 | S23 | 市場環境減碼 7 規則（市場轉弱時衛星新買改放 0050） | F05 | 未載 | 7 | 不通過 | 帳本：凍結 BRD_STOP_Q20，T0 只是技術性通過；LONG-S23 列寫「不通過，維持原結論」 | agents/s23_market_regime/FINDINGS.md | — |
| 124 | S49 | 進場均線家族（6 格，只改進場、E0 不動 | F05 | 未載 | 5 | 結案 | 現行 60 日排第 1 但−中位數 +1.80 個百分點 <3 → 沒被挑過；家族很平（44.31～46.40%）；長均線回撤較淺可另立題 | agents/s49_trend_filter_family/FINDINGS.md | — |
| 131 | S54 | 大盤濾網家族 | F05 | 未載 | 7 | 不通過 | 空位買 0050 版無效；空位留現金版回撤淺 9～11、Calmar 較好但年化少 7～10 → 0 格明顯較好，改善主要來自留現金本身 | agents/s54_market_filter_family/FINDINGS.md | D-272 |
| 136 | S59 | 環境歸因（描述 | F05 | 未載 | 0 | 結案 | 7 變數皆無法解釋超額，差在選股命中率；2011～2014 型環境預期每年落後 0050 0～6 個百分點；建議健康度燈號（另題） | agents/s59_regime_attribution/FINDINGS.md | — |
| 138 | S61 | 健康度燈號 | F05 | 未載 | 0 | 結案 | 5 年誤報 68.5%（遠高於預期 5～25%），樣本內紅燈後反而大賺 → 只當資料檢查提示；暫不上網站 | agents/s61_health_light/FINDINGS.md | — |
| 157 | S80 | 市場狀態層（66 格 | F05 | 未載 | 66 | 不通過 | 凍結規則（寬度<40% 全部出場抱現金）前段跌幅 −50%→−24%、年化 +2.9（全靠 2008），後段年化 −8.6（0/20 條較好）、跌幅沒變淺；66 格在後段年… | agents/s80_market_regime_layer/FINDINGS.md | — |
| 160 | S83 | 環境溫度計 | F05 | 未載 | 0 | 結案 | 飆股密度、大漲家數比例、右尾厚度可當「環境溫度計」放進健康燈號（不可擇時） | agents/s83_environment_thermometer/FINDINGS.md | — |
| 161 | S84 | 大盤急跌後那次換股的歷史 | F05 | 未載 | 0 | 結案 | 後段去掉大贏家後超額「接近零」（取法敏感）；12 個月為日曆一年口徑；S76 L1 與重點數字是兩種算法 | agents/s84_entry_after_market_crash/FINDINGS.md | — |
| 191 | S114 | 台指期隔夜效應 | F07 | 未載 | 4 | 不通過 | 不可用 | agents/s114_tx_overnight/FINDINGS.md | — |
| 194 | S117 | 台指期月底月初效應 | F07 | 未載 | 6 | 不通過 | 不可用 | agents/s117_tx_turn_of_month/FINDINGS.md | — |
| 196 | S119 | 台指期均線趨勢濾網 | F07 | 未載 | 5 | 不通過 | 依事前登記不通過 | agents/s119_tx_trend_filter/FINDINGS.md | — |
| 198 | S121 | 台指選擇權 PCR（未平倉比）擇時 | F07 | 未載 | 6 | 不通過 | 不通過 | agents/s121_pcr_timing/FINDINGS.md | D-229、D-230 |
| 200 | S123 | 台指期結算日效應 | F07 | 未載 | 6 | 不通過 | 不通過 | agents/s123_tx_settlement/FINDINGS.md | — |
| 201 | S124 | 除息季台指期逆價差換倉（取代 0050 | F07 | 未載 | 7 | 不通過 | 不通過 | agents/s124_tx_dividend_basis/FINDINGS.md | — |
| 203 | S126 | 台指期逆價差極端後做多 3 日 | F07 | 未載 | 6 | 不通過 | 不通過 | agents/s126_tx_extreme_basis/FINDINGS.md | D-012 |
| 205 | S128 | 恐慌後做多大盤（跌停家數暴增且融資急減 | F07 | 訓練 2008～2021（B） | 6 | 不通過 | 不通過 | agents/s128_panic_rebound/FINDINGS.md | — |
| 207 | S130 | 期交所公開部位資料（只做資料收集） | F07 | 未載 | 0 | 結案 | 未跑策略（只做期交所資料收集） | agents/s130_taifex_positioning/FINDINGS.md | — |
| 211 | S134 | SURGE 加「大盤風險開關」 | F05 | 訓練 2015-07～2021-12；驗證 2022-01～2026-10-22（FINDINGS） | 33 | 不通過 | 帳本結論欄寫「通過；…」是監控紀錄的殘句；FINDINGS 原文為「未通過」：33 格訓練期無一格讓回撤淺 5 個百分點（見 INDEX_ISSUES 1） | agents/s134_market_switch/FINDINGS.md；agents/s134_market_switch/PREREG.txt | — |
| 217 | LONG-S134 | 大盤風險開關 2008～2026 重跑 | F05 | 2008～2026（標題） | 33 | 不通過 | 未通過，結論同原研究 | agents/long_s134/FINDINGS.md；agents/long_s134/PREREG.txt | — |
| 222 | LONG-S54 | LONG-S54：S54 大盤濾網家族（0050 轉弱暫停衛星新買；主要判定格 MA120_CASH）規則不改，拉長到  | F05 | 訓練段 2008～2018（B） | 7 | 不通過 | 長期維持原結論，MA120_CASH 不列候選 | agents/long_s54/FINDINGS.md；agents/long_s54/PREREG.txt | — |
| 223 | LONG-S23 | LONG-S23：S23「市場轉弱時衛星新買改放 0050」規則不改，用 2008～2026 長期引擎重跑（研究席，20 | F05 | 2008～2026（標題） | 7 | 不通過 | 不通過，維持原結論 | agents/long_s23/FINDINGS.md；agents/long_s23/PREREG.txt | — |
| 225 | LONG-S8 | LONG-S8：原 S8「壓回撤：單檔上限／衛星比例」改套現行 W10_70，拉長到 2008-01～2026-10 | F05 | 2008-01～2026-10（標題） | 5 | 不通過 | 主格 C06（W10_70 加每檔 ≤ 總資產 6%）判不能，5 格無一三項全過 | agents/long_s8/FINDINGS.md；agents/long_s8/PREREG.txt | — |
| 236 | LONG-S80 | 寬度 <40% 全出場 20 年版 | F05 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 0 | 不通過 | 寬度 <40% 全出場 20 年版不通過 | agents/long_s80/FINDINGS.md；agents/long_s80/PREREG.txt | — |
| 237 | LONG-TIMING | 加權指數 200 日線擇時改套 SURGE 20 年版 | F05 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 7 | 不通過 | 加權指數 200 日線擇時改套 SURGE 20 年版不通過 | agents/long_timing/FINDINGS.md；agents/long_timing/PREREG.txt | D-222、D-266 |
| 249 | LONG-S49 | LONG-S49 結果（FINDINGS）：S49「進場均線家族（6 格；現行＝站上 60 日均線）」原格原判定，長期帳 | F05 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 5 | 結案 | 進場均線沒被挑過（訓練 +0.18、驗證 +1.00），不改預設；試驗 +5（4503） | agents/long_s49/FINDINGS.md；agents/long_s49/PREREG.txt | — |
| 256 | NEW-06 | 央行貨幣資金面擇時（GAPUP） | F14 | 未載 | 9 | 不通過 | 不通過（僅 K5 DSR 0.466 未過） | agents/new06/FINDINGS.md；agents/new06/PREREG.txt | D-027、D-030、D-035、D-036、D-053、D-054、D-056 等 8 項 |
| 257 | NEW-06-POST | NEW-06 事後描述變體 | F14 | 未載 | 8 | 結案 | 描述、不改判定），保守另計 | agents/new06/FINDINGS.md；agents/new06/PREREG.txt | D-036 |
| 267 | NEW-06R | 央行貨幣資金面擇時重做（GAPUP，非盲） | F14 | 未載 | 7 | 不通過 | 不通過（選中 GAPUP，K1～K4、K6 過，K5 DSR 0.305） | agents/new06r/FINDINGS.md；agents/new06r/PREREG.txt | D-003、D-030、D-035、D-036、D-054 |
| 277 | CORR-D018-W3_RSRS | RSRS 阻力支撐相對強度擇時（光大證券）（w3_rsrs_timing） | F07 | 未載 | 72 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：原題（2026-10-27，o5 前）未入任何帳列；o5 族群因無淨值檔只列 missing_mem… | agents/w3_rsrs_timing/FINDINGS.md | D-018 |
| 279 | CORR-D018-W3_ADR25 | 騰落レシオ（ADR25 漲跌家數比）逆勢擇時（w3_adr25_breadth_timing） | F07 | 未載 | 10 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：原題（2026-10-27，o5 前）未入任何帳列；o5 只列 missing_members 合成… | agents/w3_adr25_breadth_timing/FINDINGS.md | D-018 |
| 280 | CORR-D018-W4_0050_DRAWDOWN_ADD | 0050 定期定額＋跌深分批加碼（w4_0050_drawdown_add） | F07 | 未載 | 6 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：原題（2026-10-27，o5 前）未入任何帳列；o5 只列 missing_members 合成… | agents/w4_0050_drawdown_add/FINDINGS.md | D-018 |
| 281 | CORR-D018-W12_PRE_HOLIDAY_0050 | w12 假日前效應（Quantpedia #83；台股 Lin–Liu 2002、Gupta–Yuan 農曆年前） | F07 | 未載 | 15 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：原題（2026-10-27，o5 前）未入任何帳列；o5 只列 missing_members 合成… | agents/w12_pre_holiday_0050/FINDINGS.md | D-018 |
| 283 | CORR-D018-BREADTH_DERISK | 新高家數廣度減碼（確認已涵蓋） | F05 | 未載 | 0 | 紀錄 | breadth_derisk 已涵蓋——o5 族群 200 條（非長歷史）屬第 71 列 FAM-SHORT 4,553 條，依 D-012 計入 N_upper、不計正式… | agents/o_main_spa_breaks/FINDINGS.md | D-012、D-018 |
| 301 | CORR-D022-TIMING_DAILY | 擇時開關日頻長期驗證（timing_daily） | F05 | 未載 | 15 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「timing_… | agents/timing_daily/FINDINGS.md | D-022 |
| 304 | CORR-D022-W12_TURN_OF_MONTH_0050 | w12 月底月初效應（Turn-of-the-Month；Lakonishok–Smidt 1988；Quantpedi | F07 | 未載 | 7 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w12_tur… | agents/w12_turn_of_month_0050/FINDINGS.md | D-022 |
| 338 | C3-D | C3 VOL-TREND（波動＋趨勢擇時）D 段閘門 | F07 | D 段 2008-01-02～2026-11-20（帳） | 7 | 不通過 | C3 VOL-TREND 7 格（主格 M1～M4，M1 事前指定；控制 V、T2、T1），計入正式 N 7；6.4 描述報告（D）T2、T1 的 s_on／s_off 只… | agents/c3/FINDINGS.md | D-027、D-038、D-039 |
| 339 | C3-D-CLOSE | C3 D 段結案列 | F07 | 未載 | 0 | 不通過 | D 段 P0 不通過，結案；H、F 不執行（PREREG 6.1、8.2；D-041）。D 段 7 格（M1～M4、V、T2、T1）已於序 338 C3-D 計入正式 N … | agents/data_monitor/ | D-040、D-041 |
| 343 | C4-B-F | C4-B（GAPUP 貨幣擇時）F 段前推登記 | F14 | 未載 | 3 | 前推中 | 登記列：C4-B F 段前推登記，計入 3 格（GAPUP、GAPUP_H、D1_MA200；後兩格不執行仍計入，依 D-054 Q-01）；實跑 0 | agents/c4b/；agents/c4b/PREREG_v1.2.txt | D-051、D-054、D-057、D-059 |
| 383 | N04 | 0050 部位依 200 日線（D_MA200B）轉弱時降水位 | F05 | 未載 | 2 | 進行中 | N04 REGIME-BASE，SURGE 衛星不動、0050 部位依 D_MA200B（LONG-TIMING 凍結）轉弱時降水位；2 格 RB_HALF（主格）、RB_… | agents/n04_regime_base/FINDINGS.md；agents/n04_regime_base/PREREG.txt | D-195、D-222、D-223、D-224、D-225、D-263、D-266 等 8 項 |
| 384 | N05 | 同一訊號，離場資金改放可轉債籃 | F07 | 未載 | 3 | 不通過 | N05 TREND-CB，同一條 D_MA200B，離場資金改放可轉債籃；3 格 R0_DEP（定存，機制對照）、R1_NP、R2_BAL（主格）計入正式 N 3；先跑零試… | agents/n05_trend_cb/；agents/n05_trend_cb/PREREG.txt | D-203、D-222、D-223、D-224、D-229 |
| 385 | N05-CLOSE | N05 結案列 | F07 | 未載 | 0 | 不通過 | N05 結案列：零試驗可行性關卡不通過（F2「100 萬建倉達 80%」R1、R2 皆 0/6 段；R1 另 F1 不過），依 PREREG 第八節整題停在 0 格，實跑 … | agents/n05_trend_cb/；agents/n05_trend_cb/PREREG.txt | D-223、D-224 |
| 386 | N06 | 0050 部位依台指選擇權情緒訊號降半水位 | F05 | 訓練 2016-02～2021-12；驗證未跑（帳） | 3 | 不通過 | N06 OPT-REGIME（選擇權情緒監測），SURGE 衛星不動、0050 部位依台指選擇權 PCR／未沖銷量訊號轉弱時降半水位；3 格 OPT_OI_HALF（主格，… | agents/n06_options_regime/FINDINGS.md；agents/n06_options_regime/PREREG.txt | D-185、D-189、D-222、D-223、D-229、D-230、D-234 等 9 項 |
| 387 | N07 | 空頭時 0050 部位一半改持輸家反轉籃 | F05 | 未載 | 2 | 不通過 | N07 BEAR-CONTRA，SURGE 衛星不動、0050 部位依 D_MA200B（N04 凍結）轉弱時一半改持流動性池過去報酬最差 5 檔的輸家反轉籃；2 格 CT… | agents/n07_bear_contra/；agents/n07_bear_contra/PREREG.txt | D-222、D-263、D-265、D-266、D-268、D-277、D-284 等 8 項 |
| 388 | N07-CLOSE | N07 結案列 | F05 | 未載 | 0 | 不通過 | N07 結案列：第二階段 F-CAP 容量關卡不通過（主跑 100 萬整股可建比例中位數 CT12_HALF 50.4%、CT1_HALF 50.4%，均低於事前門檻 60… | agents/n07_bear_contra/；agents/n07_bear_contra/PREREG.txt | D-223、D-266 |
| 389 | N07-FCAP-CORR | N07 容量關卡揭露文字更正 | F05 | 未載 | 0 | 紀錄 | N07 FCAP_RESULT.md 揭露文字更正，取代序 388 來源檔所記版本（8ecc5f4720aa…，commit cd0cd361；其後 2e0cc7c4 補揭… | agents/n07_bear_contra/；agents/n07_bear_contra/PREREG.txt | D-266、D-277、D-280、D-284 |
| 405 | N07b | N07 原樣，先掃描最低可行資金 C* 再跑（空頭反向整張版） | F05 | 訓練 2016-01-29～2021-12-30；驗證 2021-12-30～2026-10-22（帳） | 2 | 進行中 | N07b BEAR-CONTRA-CAP，N07 規則原樣（SURGE 衛星不動、0050 部位依 D_MA200B 轉弱時一半改持流動性池輸家 5 檔），只把資金改為先掃… | agents/n07b_bear_contra_cap/；agents/n07b_bear_contra_cap/PREREG.txt | D-051、D-266、D-268、D-270、D-272、D-277、D-279 等 22 項 |

## 資金配置類（部位、底倉、避險、跨資產、策略組合）

共 53 列：不通過 31、結案 21、紀錄 1

| 序 | 代號 | 在測什麼 | 家族 | 期間 | 計入 N | 結果 | 結論摘要／不通過主因（節錄帳本結論欄） | 依據檔 | 決策 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | FAM-strategy_ensemble | 多策略綜合投組（strategy_ensemble） | F12 | 未載 | 1015 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/strategy_ensemble/FINDINGS.md | — |
| 2 | FAM-combo_search | 多訊號交叉搜尋（combo_search，第 3 輪） | F12 | 未載 | 516 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/combo_search/FINDINGS.md | — |
| 9 | FAM-o_stagger_tranche | 換股日分批錯開——時點運氣、營收新鮮度與單日開盤容量（o_stagger_tranche） | F03 | 未載 | 23 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/o_stagger_tranche/FINDINGS.md | — |
| 12 | FAM-integrate_o4 | 整合測試 o4——主策略單一正式數字 V4 與既有配置選項的整合（integrate_o4） | F12 | 未載 | 17 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/integrate_o4/FINDINGS.md | — |
| 15 | FAM-concentration_equity | 持股集中度與淨值曲線濾網（concentration_equity） | F03 | 未載 | 15 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/concentration_equity/FINDINGS.md | — |
| 37 | FAM-integrate_o1 | 整合測試 o1——主策略＋台積電固定權重（integrate_o1） | F12 | 未載 | 6 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/integrate_o1/FINDINGS.md | — |
| 38 | FAM-integrate_o2 | 整合測試 o2——營收存活者偏誤修補與主策略的整合（integrate_o2） | F12 | 未載 | 6 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/integrate_o2/FINDINGS.md | — |
| 71 | FAM-SHORT | o5 族群的短窗成員（未入帳，只有視窗報酬序列） | F12 | 未載 | 0 | 紀錄 | 未入帳；有視窗報酬序列（family_excess.parquet） | agents/o_main_spa_breaks/FINDINGS.md | — |
| 82 | S5 | 0050 底倉＋已在漲的前 10 名當衛星 | F03 | 未載 | 0 | 結案 | 帳本結論欄只寫「完成」，沒寫判定；判定見依據檔 | agents/s5_core_satellite/FINDINGS.md | D-043、D-049、D-051、D-159、D-160、D-164、D-167 等 9 項 |
| 83 | S6 | ※衛星部位怎麼配（每檔比重、前幾名加碼；s6_satellite_sizing） | F03 | 未載 | 0 | 結案 | W10_70 48.13%／34.08%／−33.40%；RW10_70（前 5 名 ×1.5）54.88%／39.02%／−33.88%；RWN_70 66.87%／46… | agents/s6_satellite_sizing/FINDINGS.md | D-002、D-003、D-012、D-020、D-025、D-051、D-054 等 9 項 |
| 84 | S7 | ※底倉鎖定（s7_locked_base） | F03 | 未載 | 9 | 結案 | 帳本結論欄只寫「完成」，沒寫判定；判定見依據檔 | agents/s7_locked_base/FINDINGS.md | — |
| 89 | S12 | ※SURGE 依資金大小分級（s12_surge_size_tiers） | F03 | 未載 | 5 | 結案 | 帳本結論欄只寫「完成」，沒寫判定；判定見依據檔 | agents/s12_surge_size_tiers/FINDINGS.md | D-078 |
| 107 | S30 | 底倉＋空位改成低 β 組合（LONG-S30 標題所述） | F03 | 未載 | 4 | 不通過 | 不通過（回撤淺 4、2022 淺 11，但年化少 5.78～9.19；台股無低 β 溢酬） | agents/s30_defensive_base/FINDINGS.md | — |
| 109 | S32 | 衛星每檔金額依波動度調整 | F03 | 未載 | 5 | 不通過 | 不通過（凍結 IB60 反 β：V1 11/20、2022 段沒較淺；反 β 反而加碼剛爆發的大贏家、更集中；反波動少押大贏家、年化少 2～4） | agents/s32_vol_weighting/FINDINGS.md | — |
| 115 | S38 | 風險偏好選擇表（降回撤要付多少報酬） | F03 | 未載 | 0 | 結案 | 降回撤最便宜＝底倉 0050 換部分定存（約 0.9 個百分點年化／1 個百分點回撤）；砍衛星最貴 | agents/s38_risk_menu/FINDINGS.md | D-012、D-272 |
| 126 | S47 | 資金配置家族（衛星×每檔 15 格＋空位現金 | F03 | 未載 | 13 | 結案 | 現行排 8/15、−中位數 0.00、Calmar +1.5% → 沒被挑過、不打折；候選 S70_D8／S80_D10／S100_D12（每檔約 8%，回撤深 1～2 個… | agents/s47_allocation_family/FINDINGS.md | D-272、D-277 |
| 128 | S51 | 每檔加碼訓練／驗證 | F03 | 未載 | 0 | 不通過 | 「每檔多押一點（S70_D8）」不採用，維持現行 W10_70 | agents/s51_position_size_validation/FINDINGS.md | D-016、D-272、D-277 |
| 130 | S53 | 波動調整部位（A 1/σ60、B 衛星波動目標，6 格 | F03 | 未載 | 6 | 不通過 | Calmar 0 格較好、報酬少 1.6～2.9 → 不採用；加碼好處來自總曝險 | agents/s53_vol_managed_sizing/FINDINGS.md | — |
| 133 | S56 | 同產業持股上限（2/3/4 檔×遞補與否 | F03 | 未載 | 6 | 不通過 | 0 格明顯較好；上限 2 檔 Calmar 較差；最大回撤段是全市場跌，分散不了 | agents/s56_industry_cap_family/FINDINGS.md | — |
| 140 | S63 | 散戶做法比較 | F03 | 未載 | 0 | 結案 | 季換股超額消失、只持 5 檔是集中度、營收新高懶人版樣本外為負、0050 半數＝現行稀釋一半；無建議選項，不改預設 | agents/s63_retail_simple_alternatives/FINDINGS.md | D-272 |
| 142 | S65 | 新手進場方式（117 個起始月新起跑 | F03 | 未載 | 0 | 結案 | 一次到位最好；分 3／6 個月、等 0050 回落 10% 皆較差 | agents/s65_new_starter_entry/FINDINGS.md | — |
| 143 | S66 | 散戶 ETF 對照（17 檔，含息 | F08 | 未載 | 0 | 結案 | 無一檔贏 0050（006208 除外）或現行策略；高股息回撤淺 6～12 但年化少 5～8 個百分點；70/30 組合不優於單買 0050 | agents/s66_retail_etf_comparison/FINDINGS.md | — |
| 144 | S67 | 名單 ≤2 檔的處理（加倍／不買／放寬補足 | F03 | 未載 | 3 | 不通過 | 訓練 +0.20／−0.17／−0.57 → 不改；驗證也不過 | agents/s67_few_picks_handling/FINDINGS.md | D-272 |
| 158 | S81 | 名單放寬／遞補／拉長持有（192 格 × 整張、零股 | F03 | 未載 | 192 | 不通過 | 不通過（192 格 0 格全過） | agents/s81_breadth_fill_hold/FINDINGS.md | — |
| 162 | S85 | 兩套策略合併／閒置資金（4 個同口徑候選＋3 個參考 × 4 種結構＝28 格 | F12 | 未載 | 28 | 不通過 | 訓練段 0 格合格、無凍結格；候選在冷月與 SURGE 相關 0.58～0.70、SURGE 輸的月份沒有一個候選是賺的；處置股 70/30 是近失；主策略合併全面較差；2… | agents/s85_two_strategy_blend/FINDINGS.md | D-284 |
| 177 | S100 | 分批買進（先買半份、通過第一次檢查才補滿；8 格 | F03 | 未載 | 8 | 不通過 | 訓練期全負（−3.24～−9.35），驗證 R1 同曝險隨機對照只贏 4/20，回撤反而深 6 個百分點；前 5% 占比 69.6%→79.6%、其餘 95% 超額 −0.… | agents/s100_staged_entry/FINDINGS.md | — |
| 180 | S103 | 台指期疊加（F1a beta 中性、F1b 期貨加槓桿、F2 條件避險、F3 底倉改 TX | F06 | 未載 | 16 | 不通過 | 驗證期全部不及格（0/20 路徑三項全過），不採用 | agents/s103_futures_overlay/FINDINGS.md | D-030 |
| 181 | S104 | 空方／權證 | F06 | 未載 | 20 | 不通過 | 三題不可用 | agents/s104_short_and_warrant/FINDINGS.md | — |
| 182 | S105 | 底倉改 00631L（L1 衛星 85%＋15% 正2、L2 多放現金、L3 加曝險 | F06 | 未載 | 6 | 不通過 | 不採用 | agents/s105_l2_base/FINDINGS.md | — |
| 197 | S120 | 跨資產 ETF 月頻輪動／配置 | F08 | 訓練期 2017-01～2021-12（B） | 6 | 不通過 | 不通過 | agents/s120_cross_asset_etf/FINDINGS.md | — |
| 209 | S132 | 多訊號合成＋多策略配置引擎（第一階段框架） | F12 | 未載 | 0 | 結案 | combo_engine.py＋signals.py | agents/s132_combo/FINDINGS.md | — |
| 212 | S135 | SURGE 風險開關：風險高時轉現金或放空台指期 | F06 | 未載 | 41 | 不通過 | 判定不通過（J1～J3 過、DSR 0.46） | agents/s135_hedge_switch/FINDINGS.md；agents/s135_hedge_switch/PREREG.txt | — |
| 214 | S137 | 底倉改跨資產 | F08 | 未載 | 6 | 不通過 | 不通過 | agents/s137_cross_asset_sleeve/FINDINGS.md；agents/s137_cross_asset_sleeve/PREREG.txt | D-272 |
| 215 | S138 | S135 費半年線訊號改用反向 ETF 00632R | F06 | 未載 | 4 | 不通過 | 判定不通過（J1～J3 過、DSR 0.46） | agents/s138_inverse_etf_hedge/FINDINGS.md；agents/s138_inverse_etf_hedge/PREREG_ADDENDUM.txt | — |
| 216 | S139 | S135 費半年線期貨避險套 2008～2026 | F06 | 2008～2026（BACKLOG） | 2 | 結案 | 帳本結論欄寫「LONG-S134 通過」是別題殘句；BACKLOG：事前三項在 2008～2015-06 全過，但 DSR 0.0001／0.002（見 INDEX_ISSUES 1） | agents/s139_hedge_2008_2026/FINDINGS.md；agents/s139_hedge_2008_2026/PREREG.txt | — |
| 218 | LONG-S119 | 台指期均線濾網 2008～2026 重跑 | F06 | 2008～2026（標題） | 15 | 不通過 | 不通過 | agents/long_s119/FINDINGS.md；agents/long_s119/PREREG.txt | — |
| 219 | LONG-S53 | 組合層波動目標 2008～2026 重跑 | F03 | 2008～2026（標題） | 4 | 不通過 | 不採用，結論同原研究 | agents/long_s53/FINDINGS.md；agents/long_s53/PREREG.txt | — |
| 220 | LONG-S137 | 底倉改美債／黃金 2008～2026 重跑 | F08 | 訓練段 2008～2018；驗證段 2019～2026（B） | 6 | 不通過 | 未通過，同原研究 | agents/long_s137/FINDINGS.md；agents/long_s137/PREREG.txt | — |
| 221 | LONG-S138 | LONG-S138 00632R 版長期重跑（2015-01 起）＋併 S139 期貨版 —— 未通過（待監控） | F06 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 2 | 不通過 | G2 未通過（2015-01～2018 回撤只淺 2.52 個百分點；2019～2026 三項過但 DSR 0.59） | agents/long_s138/FINDINGS.md；agents/long_s138/PREREG.txt | — |
| 226 | LONG-S30 | LONG-S30 FINDINGS：S30「底倉＋空位改成低 β 組合（R_LOWB）」2008-01～2026-10  | F03 | 2008-01～2026-10（標題） | 2 | 不通過 | 低 β 底倉（市值前 150 中最低 β 30 檔等權取代 0050）長期不通過 | agents/long_s30/FINDINGS.md；agents/long_s30/PREREG.txt | — |
| 227 | LONG-S38 | LONG-S38 FINDINGS：S38 風險偏好選擇表（16 格）用 2008-01～2026-10 長期帳戶重跑（ | F03 | 2008-01～2026-10（標題） | 16 | 結案 | 16 格風險選擇表長期重跑（描述題，不改預設） | agents/long_s38/FINDINGS.md；agents/long_s38/PREREG.txt | D-222 |
| 228 | LONG-S51 | LONG-S51：原 S51「每檔多押一點（S70_D8／S80_D10／S100_D12）」拉長到 2008-01～2 | F03 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 3 | 結案 | 照協定「通過」但壓線；BACKLOG：建議只當風險偏好選項，SURGE 規則凍結、改動須產品擁有者決定 | agents/long_s51/FINDINGS.md；agents/long_s51/PREREG.txt | — |
| 230 | LONG-S67 | 少檔處理（名單 ≤2 檔）長期重跑 | F03 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 3 | 不通過 | 少檔處理不通過，維持現行 | agents/long_s67/FINDINGS.md；agents/long_s67/PREREG.txt | — |
| 238 | LONG-S104 | 放空腿 20 年版 | F06 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 0 | 不通過 | 放空腿 20 年版不通過 | agents/long_s104/FINDINGS.md；agents/long_s104/PREREG.txt | — |
| 245 | LONG-S47 | LONG-S47 FINDINGS：S47「資金配置家族（衛星比例 × 每檔份數 15 格＋70% 空位留現金 1 格） | F03 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 13 | 結案 | 資金配置沒被挑過，長期口徑無改進候選（S70_D8 等「每檔約 8%」訓練段只多 0.6～1pp，不一致）→ 支持 S51「每檔約 8%」維持預設；試驗數 +13，累計 4… | agents/long_s47/FINDINGS.md；agents/long_s47/PREREG.txt | D-277 |
| 261 | MIX-01 | 把所有獨立題選中格在淨值層級混合 | F12 | 未載 | 9 | 不通過 | 不通過（選中 W3 風險平價只過 K2） | agents/mix01/FINDINGS.md；agents/mix01/PREREG.txt | — |
| 269 | LONG-S56 | S56 長期重跑（中止） | F03 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 0 | 結案 | 中止，只有 PREREG | agents/long_s56/；agents/long_s56/PREREG.txt | — |
| 273 | MIX-06-SEL | 選題盤點：還有哪些方向沒試過 | F12 | 未載 | 0 | 結案 | 已試盡五類（指數擇時降曝險、防禦低β、選股贏 0050、淨值層組合、事件驅動）；未盡兩塊：可轉債當工具、擇時離場放什麼 | agents/mix06_sel/FINDINGS.md | — |
| 274 | MIX-07-SEL | 258 條非 SURGE 序列盤點 | F12 | 未載 | 0 | 結案 | 258 條非 SURGE 序列全期過 S1～S5 僅 4 條／2 機制；全部未過 S6 | agents/mix07/ | D-003、D-054 |
| 278 | CORR-D018-O_EXT_ZHENG2 | 外部專案 zheng2-signal（00631L／0050 兩桶訊號）能否顯著打敗 0050 | F06 | 未載 | 633 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：2026-11-12 外部專案 zheng2-signal 查核未入任何帳列；FINDINGS 4.… | agents/o_ext_zheng2_signal/FINDINGS.md | D-018 |
| 287 | CORR-D022-BT_AGGRESSIVE | 早期積極版回測補登 | F12 | 未載 | 6 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「output/… | agents/CENTER_REPORT_r1/ | D-022 |
| 344 | FWD-SEL-01 | 前推候選盤點 | F12 | 未載 | 0 | 結案 | 前推候選盤點（P1 PEAD-M、P2 臺灣50 刪除股、P3 大型低β）；不跑回測、未算任何新報酬。計入正式 N 0（無），只入 N_upper 0（無）；不計／備註：盤… | agents/fwd_sel_01/ | D-122、D-126 |
| 346 | FWD-SEL-02 | 資料缺口盤點（還有哪些未測方向） | F12 | 未載 | 0 | 結案 | 資料缺口盤點：現有資料仍有 5 個未測方向（後開 S140～S144）；不跑回測。計入正式 N 0（無），只入 N_upper 0（無）；不計／備註：盤點選題，比照序 27… | agents/fwd_sel_02/ | D-127、D-128、D-129、D-130、D-131、D-132 |

## 進出場規則類（出場、續抱、分批）

共 16 列：不通過 11、結案 5

| 序 | 代號 | 在測什麼 | 家族 | 期間 | 計入 N | 結果 | 結論摘要／不通過主因（節錄帳本結論欄） | 依據檔 | 決策 |
|---|---|---|---|---|---|---|---|---|---|
| 4 | FAM-exit_rules | 停損、停利與移動停損（exit_rules） | F02 | 未載 | 96 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/exit_rules/FINDINGS.md | — |
| 44 | FAM-turnover_buffer | 持股緩衝區（turnover_buffer，第 2 輪） | F02 | 未載 | 5 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/turnover_buffer/FINDINGS.md | — |
| 64 | FAM-o_hold_buffer_fresh | 換股緩衝帶與延長持有：只續抱訊號仍新鮮的舊持股（o_hold_buffer_fresh） | F02 | 未載 | 1 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/o_hold_buffer_fresh/FINDINGS.md | — |
| 87 | S10 | ※出場細節比較（s10_exit_details；LONG-S10 稱 11 種） | F02 | 未載 | 20 | 結案 | 帳本結論欄只寫「完成」，沒寫判定；判定見依據檔 | agents/s10_exit_details/FINDINGS.md | D-243、D-244、D-245 |
| 120 | S43 | ※營收公布後才出場（s43_announce_exit） | F02 | 未載 | 6 | 不通過 | 不通過（驗證 V1 10/20、−0.25；延遲天數正負交替＝時點運氣） | agents/s43_announce_exit/FINDINGS.md | — |
| 125 | S48 | 出場規則家族（24 格 | F02 | 未載 | 23 | 結案 | 現行排 13、−中位數 −0.03 個百分點 → 沒被挑過；60 日出場均線反而最差一欄 | agents/s48_exit_rule_family/FINDINGS.md | — |
| 127 | S50 | 出場候選訓練／驗證 | F02 | 未載 | 3 | 不通過 | 訓練凍結 C2（不用排名＋20 日均線，+6.53），驗證 V1 10/20、V2 −0.10、V3 −1.03 不過，只 V4 過 → 不改，E0 維持 | agents/s50_exit_candidate_validation/FINDINGS.md | — |
| 134 | S57 | 月中出場檢查 | F02 | 未載 | 5 | 不通過 | D_MA2 依規則剛好明顯較好（Calmar +0.108），但好處只來自 2025-04 單一事件、2019～2023 較差 → 列候選不優先、不改預設；−15% 停損不採用 | agents/s57_intramonth_exit/FINDINGS.md | — |
| 151 | S74 | 月中跌破季線事件（132 件 | F02 | 未載 | 0 | 結案 | 撐到換股日對 0050 超額平均 +0.15%、勝率 47% → 看不出差別；越深越難站回但超額不更差 | agents/s74_below_ma_midmonth/FINDINGS.md | — |
| 166 | S89 | 進場後轉弱提早出場（26 格 | F02 | 未載 | 26 | 不通過 | 訓練期全部為負（−0.10～−3.32），凍結格驗證 +0.49（門檻 +2）且靠 2 筆；輸家看得出來時已跌完大半（賣在 −14.5%、不賣平均回到 −7.4%）；「沒動… | agents/s89_early_weakness_exit/FINDINGS.md | — |
| 176 | S99 | 針對兩個弱點的優化（先盤點 25 個已測方向，再選 1 題 | F02 | 未載 | 6 | 不通過 | 月中第二次進場檢查——不通過 | agents/s99_weakness_targeted_optimization/FINDINGS.md | — |
| 187 | S110 | 讓獲利奔跑（浮盈大的部位放寬出場 | F02 | 未載 | 4 | 不通過 | 不通過 | agents/s110_let_winners_run/FINDINGS.md | — |
| 224 | LONG-S57 | LONG-S57 結果：S57 月中出場檢查（主格 D_MA2）2008-01～2026-10 長期重跑（研究席，202 | F02 | 訓練段 2008～2018（B） | 5 | 不通過 | 原結論翻轉，長期不支持，撤銷候選 | agents/long_s57/FINDINGS.md；agents/long_s57/PREREG.txt | — |
| 235 | LONG-S10 | 出場細節 11 種 20 年版 | F02 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 20 | 不通過 | 出場細節 11 種 20 年版不通過，維持現行 E0；訓練段 20 個比較最好只 +0.09pp（門檻 +2） | agents/long_s10/FINDINGS.md；agents/long_s10/PREREG.txt | — |
| 246 | LONG-S48 | LONG-S48 FINDINGS：S48「出場規則家族（排名門檻 N × 出場均線 M，24 格）」原格原判定，200 | F02 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 23 | 結案 | 出場規則沒被挑過（訓練 P3 +0.24、驗證 −0.27），寬鬆出場只是 2019 後現象；試驗 +23（4486，排 SWING-01 前，SWING-01 改 4498） | agents/long_s48/FINDINGS.md；agents/long_s48/PREREG.txt | — |
| 250 | LONG-S50 | LONG-S50 FINDINGS：S50「S48 事後出場候選 C2（不用排名＋20 日均線）能否取代現行 E0」原格 | F02 | 長期口徑（2008 年起，章程；確切窗見依據檔） | 0 | 結案 | 判定維持 E0（+0 格） | agents/long_s50/FINDINGS.md；agents/long_s50/PREREG.txt | — |

## 執行與容量類（成交、成本、零股、資金上限）

共 11 列：不通過 1、結案 10

| 序 | 代號 | 在測什麼 | 家族 | 期間 | 計入 N | 結果 | 結論摘要／不通過主因（節錄帳本結論欄） | 依據檔 | 決策 |
|---|---|---|---|---|---|---|---|---|---|
| 43 | FAM-o_capacity_tsmc_gap | 大型基金的容量與單一持股上限——主策略的超額是不是中型股溢酬、輸 0050 是不是台積電缺口（o_capacity_ts | F03 | 未載 | 5 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/o_capacity_tsmc_gap/FINDINGS.md | — |
| 114 | S37 | ※實際下單可行性：開盤買得到嗎、成本多少（s37_execution） | F17 | 未載 | 0 | 結案 | 開盤買得到（漲停只 0.8%）、開盤價優於均價；成本每邊多 0.1% 約 −0.9 個百分點／年；1,000 萬以下容量無虞 | agents/s37_execution/FINDINGS.md | D-148 |
| 139 | S62 | 小資金可行性（5～50 萬 | F03 | 未載 | 0 | 結案 | 可買零股時各本金基準情境 2019 起仍贏 0050 +14～16 個百分點，無「不如 0050」門檻；只買整張 50 萬以下超額被吃掉一半以上；低消 20 元在 5 萬本… | agents/s62_small_capital_retail/FINDINGS.md | — |
| 141 | S64 | 散戶行為與稅 | F03 | 未載 | 0 | 結案 | 關鍵數字成功（15 項全符）→ 散戶建議表可上網站 | agents/s64_retail_behavior_tax/FINDINGS.md | — |
| 163 | S86 | 散戶稅後與實際摩擦 | F03 | 未載 | 0 | 結案 | ——在同樣假設下大致重現、結論方向不變；補 6 處對外寫法（假設標註、個股股利為下限、低消是第一年、零股滑價基準為制度回推、雜訊幅度） | agents/s86_retail_after_tax_frictions/FINDINGS.md | — |
| 174 | S97 | 開盤鎖漲跌停 | F17 | 未載 | 0 | 結案 | 引擎本來就有「開盤漲停不買、跌停順延」（s10lib 第 247、322 行；總監派題時誤以為沒有，已更正） | agents/s97_limit_lock_execution/FINDINGS.md | — |
| 185 | S108 | 只買整張、資金彈性（描述性，N+0，80 格；基準 48.86／34.46／381／46.42 逐日差 0 | F03 | 未載 | 0 | 結案 | 2019 起 20 路徑中位數（0050 28.82%）Z0 零股 100 萬 46.72%；W1 整張買不起放棄 100/200/300/500 萬＝41.65/44.5… | agents/s108_whole_lot_flex/FINDINGS.md | D-012 |
| 335 | CORR-D023-BT_CASH_EXECUTION | 早期現金執行回測補登 | F17 | 未載 | 2 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：研究根目錄早期回測「bt_cash_execution.py」帳上查無列（o5 missing_me… | bt_cash_execution.py | D-023 |
| 356 | O-CAP-2 | SURGE 資金容量再校準 | F17 | 未載 | 0 | 結案 | 待觀察：SURGE 資金容量再校準；依事前規則的資金上限保守 300 萬、中性與樂觀 ≥1,000 萬；舊級距表（AB_V4）不得再用於 SURGE；未經獨立重現。計入正式… | agents/o_cap2_impact_calib/FINDINGS.md | D-051、D-138、D-144、D-150 |
| 365 | S153 | 盤中零股成本估計 | F17 | 未載 | 0 | 結案 | 待觀察：盤中零股成本估計；本機只有盤後零股代理（買方平均 +0.29%）；100 萬帳戶 2019 起中情境少 0.66、高情境少 2.00、壓力少 5.00 個百分點；未… | agents/s153_oddlot_cost/FINDINGS.md | D-148、D-150、D-156、D-171 |
| 371 | S155 | ※盤中零股資料（s155_intraday_oddlot） | F17 | 未載 | 0 | 結案 | 資料不足：證交所資料端點第 1 次請求即回 HTTP 307，依守則停止；取得 0 天、0 筆；未產生任何報酬。計入正式 N 0（無），只入 N_upper 0（無）；不計… | agents/s155_intraday_oddlot/FINDINGS.md | D-154、D-156、D-170、D-171 |

## 其他選股與網路／書籍規則類（多因子、技術面、短線、波段）

共 101 列：不通過 58、結案 36、前推中 3、紀錄 4

| 序 | 代號 | 在測什麼 | 家族 | 期間 | 計入 N | 結果 | 結論摘要／不通過主因（節錄帳本結論欄） | 依據檔 | 決策 |
|---|---|---|---|---|---|---|---|---|---|
| 6 | FAM-w3_connors_crsi | ConnorsRSI（CRSI）超賣＋限價低接（w3_connors_crsi） | F11 | 未載 | 32 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_connors_crsi/FINDINGS.md | — |
| 7 | FAM-w12_connors_pctb | Connors %b 策略（SMA200 之上、%b 連 3 日 < 0.2 買、%b > 0.8 賣）（w12_con | F11 | 未載 | 26 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w12_connors_pctb/FINDINGS.md | — |
| 10 | FAM-w12_limit_hit_lottery | 漲停次數樂透股（淨觸板率 NET20／NET60、Hung–Yang 修正 MAX） | F11 | 未載 | 22 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w12_limit_hit_lottery/FINDINGS.md | — |
| 13 | FAM-w1_minervini_trend_template | Minervini 趨勢模板（SEPA 第二階段，8 條件）（w1_minervini_trend_template） | F11 | 未載 | 16 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w1_minervini_trend_template/FINDINGS.md | — |
| 14 | FAM-w4_lin_pencil_base_breakout | 林則行《飆股的長相》鉛筆型平穩期後創新高＋量增＋營收成長（w4_lin_pencil_base_breakout） | F11 | 未載 | 16 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w4_lin_pencil_base_breakout/FINDINGS.md | — |
| 19 | FAM-w3_idio_vol | 特質波動率（AHXZ IVOL，雙向測）月換股 | F11 | 未載 | 14 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_idio_vol/FINDINGS.md | — |
| 22 | FAM-w12_residual_momentum | 殘差動能（Blitz–Huij–Martens 2011；Robeco、Quantpedia #136） | F11 | 未載 | 12 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w12_residual_momentum/FINDINGS.md | — |
| 23 | FAM-w3_size_rotation_28 | 二八輪動（大小型股動能輪動，空手濾網） | F11 | 未載 | 12 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_size_rotation_28/FINDINGS.md | — |
| 25 | FAM-w12_connors_mdd | Connors 多日下跌（MDD, Multiple Days Down），200 日線上、5 日線下、5 日中 4 日 | F11 | 未載 | 10 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w12_connors_mdd/FINDINGS.md | — |
| 26 | FAM-w12_dogs_of_tw50 | 台灣版道瓊狗股（Dogs of the Dow）—大型股中殖利率最高 10 檔、每年換一次 | F11 | 未載 | 10 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w12_dogs_of_tw50/FINDINGS.md | — |
| 27 | FAM-w3_connors_tps | Connors TPS（時間、價格、分批加碼）（w3_connors_tps） | F11 | 未載 | 10 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_connors_tps/FINDINGS.md | — |
| 29 | FAM-w3_ath_breakout_duke | DUKE 新高値ブレイク（上市以來新高＋營收成長） | F11 | 未載 | 8 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_ath_breakout_duke/FINDINGS.md | — |
| 30 | FAM-w3_connors_rsi2_sma5 | Connors RSI(2) 均值回歸，200 日均線濾網、站上 5 日均線出場（w3_connors_rsi2_sma | F11 | 未載 | 8 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_connors_rsi2_sma5/FINDINGS.md | — |
| 31 | FAM-w3_vcp_contraction_breakout | 波動收縮型態（VCP）突破，程式化近似版 | F11 | 未載 | 8 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_vcp_contraction_breakout/FINDINGS.md | — |
| 33 | FAM-w3_bollinger_squeeze | 布林通道壓縮（Bollinger Squeeze：BandWidth 6 個月新低後突破） | F11 | 未載 | 7 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_bollinger_squeeze/FINDINGS.md | — |
| 34 | FAM-w3_connors_r3 | Connors R3（RSI(2) 連三降、RSI>70 出場）（w3_connors_r3） | F11 | 未載 | 7 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_connors_r3/FINDINGS.md | — |
| 35 | FAM-w3_frog_in_pan_momentum | 溫水煮青蛙動能（FIP／資訊離散度 ID 篩選的 12-1 動能） | F11 | 未載 | 7 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_frog_in_pan_momentum/FINDINGS.md | — |
| 36 | FAM-w3_high_volume_premium | 高成交量報酬溢酬／異常成交量（GKM 2001、Kaniel-Ozoguz-Starks 41 國、Lee-Kim-Ki | F11 | 未載 | 7 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_high_volume_premium/FINDINGS.md | — |
| 39 | FAM-w3_amihud_illiquidity | Amihud 非流動性溢酬（流動股池內，含 Lou-Shu 成交值分量） | F11 | 未載 | 6 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_amihud_illiquidity/FINDINGS.md | — |
| 40 | FAM-w3_psy12_cross | PSY12 心理線 12 日穿越（w3_psy12_cross） | F11 | 未載 | 6 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_psy12_cross/FINDINGS.md | — |
| 41 | FAM-w3_weekly_reversal | 一週短期反轉（Lehmann 週反轉，含產業調整、殘差、量縮輸家、持有 2 週版本） | F11 | 未載 | 6 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_weekly_reversal/FINDINGS.md | — |
| 42 | FAM-w4_lev2_half_rebalance | 正 2（00631L）50％＋現金 50％ 再平衡（w4_lev2_half_rebalance） | F11 | 未載 | 6 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w4_lev2_half_rebalance/FINDINGS.md | — |
| 45 | FAM-w12_bensdorp_weekly_rotation | Bensdorp 週輪動（Weekly Rotation） | F11 | 未載 | 5 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w12_bensdorp_weekly_rotation/FINDINGS.md | — |
| 46 | FAM-w1_rev_yoy_turnaround | 營收年增率由負轉正／連 3 月遞增（營收轉機股，CMoney 教學） | F11 | 未載 | 5 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w1_rev_yoy_turnaround/FINDINGS.md | — |
| 47 | FAM-w3_clenow_stocks_on_move | Clenow《Stocks on the Move》回歸斜率×R² 動能（w3_clenow_stocks_on_mov | F11 | 未載 | 5 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_clenow_stocks_on_move/FINDINGS.md | — |
| 48 | FAM-w3_price_delay | 價格延遲溢酬（Hou-Moskowitz 2005 D1） | F11 | 未載 | 5 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_price_delay/FINDINGS.md | — |
| 50 | FAM-w12_macd_zero_200ema_rush | Trading Rush MACD（200 EMA 之上、零軸下黃金交叉、1.5R 停利） | F11 | 未載 | 4 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w12_macd_zero_200ema_rush/FINDINGS.md | — |
| 51 | FAM-w1_turtle_donchian | 海龜通道（S1 20/10、S2 55/20、2N 停損、加碼） | F11 | 未載 | 4 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w1_turtle_donchian/FINDINGS.md | — |
| 52 | FAM-w3_52w_low_nearness | 接近 52 週低點（Chen-Yu 錨定低點 NL）與 52 週低點反彈 | F11 | 未載 | 4 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_52w_low_nearness/FINDINGS.md | — |
| 53 | FAM-w3_revenue_sue | 標準化月營收驚奇 SURGE（季節性隨機漫步加漂移） | F11 | 未載 | 4 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_revenue_sue/FINDINGS.md | — |
| 54 | FAM-w3_weinstein_stage2 | Weinstein 階段分析：第二階段突破（w3_weinstein_stage2） | F11 | 未載 | 4 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_weinstein_stage2/FINDINGS.md | — |
| 55 | FAM-w12_first_board_gap_down | 首板低開（昨日首板、今日低開 1%～4% 開盤買） | F11 | 未載 | 3 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w12_first_board_gap_down/FINDINGS.md | — |
| 56 | FAM-w12_second_board_relay | 一進二／二板接力（A 股連板戰法、日本ストップ高翌日） | F11 | 未載 | 3 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w12_second_board_relay/FINDINGS.md | — |
| 57 | FAM-w12_stop_low_next_open_rebound | 跌停翌日開盤買反彈（日本ストップ安翌日寄り買い） | F11 | 未載 | 3 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w12_stop_low_next_open_rebound/FINDINGS.md | — |
| 58 | FAM-w3_radge_weekend_trend | Nick Radge 週末趨勢交易者（Weekend Trend Trader） | F11 | 未載 | 3 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_radge_weekend_trend/FINDINGS.md | — |
| 61 | FAM-w12_radge_bbo | Nick Radge 布林突破（BBO：100 日、上軌 +3σ 突破買、跌破下軌 −1σ 賣） | F11 | 未載 | 2 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w12_radge_bbo/FINDINGS.md | — |
| 62 | FAM-w1_bull_alignment_rising | 均線多頭排列且均線同步上揚（月換股）（w1_bull_alignment_rising） | F11 | 未載 | 2 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w1_bull_alignment_rising/FINDINGS.md | — |
| 63 | FAM-w3_connors_double7 | Connors 雙重 7 日（Double 7s），SMA200 之上收盤創 7 日新低時買、創 7 日新高時賣（w3_ | F11 | 未載 | 2 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_connors_double7/FINDINGS.md | — |
| 66 | FAM-w12_broken_board_fanbao | 炸板次日反包（A 股「曾漲停未封」反包戰法） | F11 | 未載 | 1 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w12_broken_board_fanbao/FINDINGS.md | — |
| 68 | FAM-w1_rev_13m_high_stop7 | 營收 13 個月新高＋連 2 月年增＋營收 >1 億，停損停利各 7%（商周版） | F11 | 未載 | 1 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w1_rev_13m_high_stop7/FINDINGS.md | — |
| 69 | FAM-w1_rev_record_high | 月營收創歷史新高（CMoney 被動投資實驗室版；含 48／13 個月新高變體） | F11 | 未載 | 1 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w1_rev_record_high/FINDINGS.md | — |
| 70 | FAM-w3_limitup_pullback | 漲停回馬槍（首板漲停後縮量回檔、收盤不破漲停日開盤） | F11 | 未載 | 1 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/w3_limitup_pullback/FINDINGS.md | — |
| 75 | O-VCP | 公開貼文「VCP 突破警示」XS 腳本，忠實重做後不可投資；真錢維持 100% 0050，不要照這支警示下單 | F11 | 未載 | 12 | 不通過 | VCP 突破警示不可投資 | agents/o_ext_vcp_xs/FINDINGS.md | — |
| 76 | O-CANSLIM | CAN SLIM 台股版（XQ／XS 腳本）不可投資——扣成本後 2019 起年化 12.33%，0050 同期 28. | F11 | 未載 | 34 | 不通過 | CAN SLIM 腳本原樣不可投資 | agents/o_ext_canslim_xs/FINDINGS.md | — |
| 77 | O-CANSLIM-WIDE | CAN SLIM 進場＋較寬的出場——不可用。主規格扣成本後 2019 起年化 32.17%，0050 同期 28.91 | F11 | 未載 | 81 | 不通過 | 判不可用（+3.26pp，t 0.41） | agents/o_canslim_wide_exit/FINDINGS.md | — |
| 190 | S113 | 短線盤點＋投信首次連買短線 | F16 | 未載 | 6 | 不通過 | 盤點 26 列，個股短線全數不可用（共通原因：來回成本約 1.2% 吃光毛優勢、盤後資訊要隔天開盤才能用、毛效應多集中在 2015 前、2024 起權值股行情）；能過的只有… | agents/s113_short_term_new/FINDINGS.md | — |
| 206 | S129 | 美股隔夜資訊 → 台股隔日（改做資料收集） | F15 | 未載 | 0 | 結案 | 未跑策略（改做美股資料收集） | agents/s129_us_overnight/FINDINGS.md | — |
| 247 | SWING-01 | 獨立短／中波段策略（財報、籌碼、價值為主訊號） | F16 | 未載 | 12 | 不通過 | 已勘誤（判定不通過不變）；引擎經自寫程式重算逐位相符 | agents/swing01/FINDINGS.md；agents/swing01/PREREG.txt | — |
| 251 | SWING-02 | 獨立中波段策略第二輪（財報盈餘驚奇核心） | F16 | 未載 | 6 | 不通過 | 不通過（非盲測） | agents/swing02/FINDINGS.md；agents/swing02/PREREG.txt | — |
| 252 | NEW-01 | 可轉債「近平價債底」組合 | F15 | 未載 | 8 | 不通過 | 不通過（盲測） | agents/new01/FINDINGS.md；agents/new01/PREREG.txt | — |
| 253 | NEW-03 | 美股同業牽動、台股落後補漲 | F15 | 未載 | 8 | 不通過 | 不通過（盲測） | agents/new03/FINDINGS.md；agents/new03/PREREG.txt | — |
| 260 | NEW-10 | 美股 23/5 新制對台股影響的事件研究 | F15 | 未載 | 11 | 前推中 | 結論待 2027-03／2027-06 評估 | agents/new10/FINDINGS.md；agents/new10/PREREG.txt | D-030 |
| 262 | MIX-02 | 多因子混合選股 | F13 | 未載 | 143 | 不通過 | 不通過（凍結格 P_TMVG_L200_M52_N10Q 只過 K3） | agents/mix02/FINDINGS.md；agents/mix02/PREREG.txt | — |
| 263 | MIX-03 | 多因子選股 × 貨幣擇時 | F13 | 未載 | 6 | 不通過 | 不通過（選中 H_CASH 過 K1、K2，K3～K5 不過） | agents/mix03/FINDINGS.md；agents/mix03/PREREG.txt | — |
| 264 | MIX-04 | 只在多頭做選股 | F13 | 未載 | 6 | 不通過 | 不通過（選中 B4 只過 K3） | agents/mix04/FINDINGS.md；agents/mix04/PREREG.txt | — |
| 266 | MIX-05 | 月底判環境 × MIX-02 凍結選股（M3／M4）前推研究 | F13 | 歷史期 2008-01～2026-10（序 403）；前推判定 2028-12-31（帳） | 2 | 前推中 | 判定待前推 2028-12-31（可延至 2030-12-31） | agents/mix05/FINDINGS.md；agents/mix05/PREREG.txt | D-001、D-043、D-044、D-045、D-046、D-047、D-048 等 31 項 |
| 270 | NEW-02 | 可轉債「雙低」（可行性關卡） | F15 | 未載 | 0 | 結案 | 可行性關卡未過（本機無 PIT 歷史轉換價；重訊主旨不寫數字、ISSBD5 只有一天且疑為「發行時轉換價」），停在第一階段，0 格不入帳 | agents/new02/ | — |
| 272 | MIX-06 | ※MIX-06 可行性關卡（流動性檔數檢查） | F15 | 未載 | 0 | 結案 | 訓練段每月可用中位數 69（PASS），但 2008 年中位數 14、月最少 5 檔（每年 ≥20 FAIL）；主因 2008 底流動性（帶內 53～62 檔、有量僅 6～… | agents/mix06/ | — |
| 285 | CORR-D022-BT_FACTOR_SEARCH | 早期因子搜尋回測（bt_factor_search.py）補登 | F13 | 未載 | 44 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「output/… | bt_factor_search.py | D-022 |
| 288 | CORR-D022-INDUSTRY | 產業分析組 FINDINGS（上市股，現股做多） | F15 | 未載 | 101 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「industr… | agents/industry/FINDINGS.md | D-022 |
| 289 | CORR-D022-ML | 機器學習組 FINDINGS（研究員中途被停止；主研究員依 results_price.json 整理） | F13 | 未載 | 13 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「ml」所記下界… | agents/ml/FINDINGS.md | D-022 |
| 290 | CORR-D022-SEASONAL_STATARB | 季節性與套利組 FINDINGS（研究員中途被停止；主研究員依 results.json 整理） | F15 | 未載 | 18 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「seasona… | agents/seasonal_statarb/FINDINGS.md | D-022 |
| 296 | CORR-D022-SHORT_TERM | 短線型態組 FINDINGS（研究員中途被停止；主研究員依 results_r1.json、results_r2.jso | F15 | 未載 | 15 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「short_t… | agents/short_term/FINDINGS.md | D-022 |
| 297 | CORR-D022-TECHNICAL | 技術分析組 FINDINGS：經典技術分析扣成本後能否打敗大盤（上市股、只做多現股） | F11 | 未載 | 38 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「technic… | agents/technical/FINDINGS.md | D-022 |
| 300 | CORR-D022-O_PREPRICED_GROWTH | 搶在價格之前的成長股（o_prepriced_growth） | F15 | 未載 | 24 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「o_prepr… | agents/o_prepriced_growth/FINDINGS.md | D-022 |
| 302 | CORR-D022-W12_DIVIDEND_MONTH_PREMIUM | 預期配息月溢酬（Hartzmark–Solomon 2013 JFE） | F11 | 未載 | 10 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w12_div… | agents/w12_dividend_month_premium/FINDINGS.md | D-022 |
| 303 | CORR-D022-W12_IPO_SECONDARY | IPO／轉上市題（未執行，計 0） | F11 | 未載 | 0 | 紀錄 | 取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w12_ipo_secondary_listing_high」所記下界 1 條（每條 … | agents/w12_ipo_secondary_listing_high/ | D-022 |
| 305 | CORR-D022-W1_BIAS_REVERSION | 葛蘭碧買點4「負乖離過大買進」（w1_bias_reversion） | F11 | 未載 | 48 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w1_bias… | agents/w1_bias_reversion/FINDINGS.md | D-022 |
| 306 | CORR-D022-W1_GRANVILLE | 葛蘭碧買點 2/3「上揚季線量縮回測不破」（w1_granville_pullback_ma60） | F11 | 未載 | 12 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w1_gran… | agents/w1_granville_pullback_ma60/FINDINGS.md | D-022 |
| 307 | CORR-D022-W1_KD_HIGH_PASSIVATION | KD 高檔鈍化視為強勢買進（羅威派） | F11 | 未載 | 13 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w1_kd_h… | agents/w1_kd_high_passivation/FINDINGS.md | D-022 |
| 308 | CORR-D022-W1_MA_SQUEEZE | 均線糾結（5/10/20）帶量長紅突破（w1_ma_squeeze_breakout） | F11 | 未載 | 17 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w1_ma_s… | agents/w1_ma_squeeze_breakout/FINDINGS.md | D-022 |
| 310 | CORR-D022-W1_TUYANG_STREAK | w1_tuyang_streak：土洋合作（外資＋投信同步連買 3 日） | F11 | 未載 | 7 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w1_tuya… | agents/w1_tuyang_streak/FINDINGS.md | D-022 |
| 311 | CORR-D022-W3_VOLUME_TROUGH | 地量見地價（w3_volume_trough） | F11 | 未載 | 18 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w3_volu… | agents/w3_volume_trough/FINDINGS.md | D-022 |
| 312 | CORR-D022-W4_BULLISH_ENGULFING | 低檔多頭吞噬（紅 K 吞噬黑 K）＋放量＋確認 K（w4_bullish_engulfing_low） | F11 | 未載 | 3 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w4_bull… | agents/w4_bullish_engulfing_low/FINDINGS.md | D-022 |
| 313 | CORR-D022-W4_CHOKE_VOLUME | 窒息量後的第一根表態紅 K（w4_choke_volume_first_red） | F11 | 未載 | 4 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w4_chok… | agents/w4_choke_volume_first_red/FINDINGS.md | D-022 |
| 314 | CORR-D022-W4_CHU_STRONG_BAR | 朱家泓 多頭排列＋漲幅 3.5% 長紅過前高，跌破 5 日線出場（w4_chu_jiahong_strong_bar_m | F11 | 未載 | 4 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w4_chu_… | agents/w4_chu_jiahong_strong_bar_ma5_exit/FINDINGS.md | D-022 |
| 315 | CORR-D022-W4_CLIMAX_VOLUME_EXIT | 高檔爆量長黑出場（疊加在主策略上的出場規則）（w4_climax_volume_black_exit） | F11 | 未載 | 18 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w4_clim… | agents/w4_climax_volume_black_exit/FINDINGS.md | D-022 |
| 316 | CORR-D022-W4_DRYUP_VOLUME | 低檔窒息量後首根帶量紅 K（w4_dryup_volume_rebound） | F11 | 未載 | 5 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w4_dryu… | agents/w4_dryup_volume_rebound/FINDINGS.md | D-022 |
| 317 | CORR-D022-W4_MA20_DEDUCTION | 均線扣抵「月線剛翻揚＋扣抵低價區上揚」（w4_ma20_deduction_low） | F11 | 未載 | 12 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w4_ma20… | agents/w4_ma20_deduction_low/FINDINGS.md | D-022 |
| 318 | CORR-D022-W4_OBV_LEADS | OBV 能量潮先創新高、股價還沒創新高；OBV 均線黃金交叉（w4_obv_leads_new_high） | F11 | 未載 | 2 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w4_obv_… | agents/w4_obv_leads_new_high/FINDINGS.md | D-022 |
| 319 | CORR-D022-W4_TOWER_LINE | 寶塔線（3 日收盤）翻紅買、第 2 根轉黑賣（莊文宗雙線戰法）（w4_tower_line_n3） | F11 | 未載 | 11 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w4_towe… | agents/w4_tower_line_n3/FINDINGS.md | D-022 |
| 320 | CORR-D022-W4_VOL_LEADS_PRICE | 量先價行，5 日均量黃金交叉 20 日均量、價格均線尚未交叉（w4_vol_leads_price_vma_cross） | F11 | 未載 | 4 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w4_vol_… | agents/w4_vol_leads_price_vma_cross/FINDINGS.md | D-022 |
| 321 | CORR-D022-W4_VR_VOLUME_RATIO | VR 成交量比率，低檔底部量買進、過熱出場（附 PSY 心理線）（w4_vr_volume_ratio） | F11 | 未載 | 19 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w4_vr_v… | agents/w4_vr_volume_ratio/FINDINGS.md | D-022 |
| 322 | CORR-D022-W4_W_BOTTOM | W 底突破頸線（w4_w_bottom_neckline） | F11 | 未載 | 4 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w4_w_bo… | agents/w4_w_bottom_neckline/FINDINGS.md | D-022 |
| 323 | CORR-D022-W4_XIAO_DIMPLE | 蕭明道 凹洞量後攻擊量（量縮整理後放量）（w4_xiao_volume_dimple_attack） | F11 | 未載 | 5 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：取代第 284 列（CORR-D018-O5_MISSING_MEMBERS）對來源「w4_xiao… | agents/w4_xiao_volume_dimple_attack/FINDINGS.md | D-022 |
| 326 | CORR-D023-BT_52W_OOS | 早期 52 週高點樣本外回測補登 | F13 | 未載 | 4 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：研究根目錄早期回測「bt_52w_oos.py」帳上查無列（o5 missing_members 亦… | bt_52w_oos.py | D-023 |
| 327 | CORR-D023-BT_MORE_METHODS | 早期其他方法回測補登 | F13 | 未載 | 10 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：研究根目錄早期回測「bt_more_methods.py」帳上查無列（o5 missing_memb… | bt_more_methods.py | D-023 |
| 328 | CORR-D023-BT_VALUE_AVOID | 早期價值避開回測補登 | F13 | 未載 | 5 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：研究根目錄早期回測「bt_value_avoid.py」帳上查無列（o5 missing_membe… | bt_value_avoid.py | D-023 |
| 330 | CORR-D023-BT_RULE_EVENTS2 | 早期事件規則回測（二）補登 | F15 | 未載 | 6 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：研究根目錄早期回測「bt_rule_events2.py」帳上查無列（o5 missing_memb… | bt_rule_events2.py | D-023 |
| 340 | MIX-05-FWD | MIX-05 前推段計數列 | F13 | 未載 | 2 | 前推中 | 段計數列（MIX-05 前推段）：依 D-044 Q6 比照 D-018 Q5「同一格跨段各計一次」，M3、M4 前推段各計一次，計入正式 N 2；序 266 MIX-05… | agents/mix05/FINDINGS.md；agents/mix05/PREREG.txt | D-018、D-044 |
| 341 | MIX-05-GOVADD | MIX-05 治理標準附帶報告 | F13 | 未載 | 0 | 紀錄 | 紀錄列：MIX-05 治理標準附帶報告（對 B-VOL 與 S1～S6，只報告，不改 MIX-05 PREREG 與 K1～K4／E1～E3 判定）登記，供追溯（D-044… | agents/mix05/FINDINGS.md；agents/mix05/PREREG.txt | D-043、D-044 |
| 342 | MIX-05-GOVADD-CORR | MIX-05 治理標準附帶報告補記 | F13 | 未載 | 0 | 紀錄 | 補記 MIX-05 治理標準附帶報告定版 sha（序 341 登記時為草案、PREREG_sha256 空白）；不新增候選，不改 MIX-05 PREREG 與判定 | agents/mix05/FINDINGS.md；agents/mix05/PREREG.txt | D-045、D-050 |
| 350 | S143 | ※品質投資（s143_quality_invest） | F13 | 未載 | 12 | 不通過 | 不通過，結案：凍結格 ACC｜B 訓練 T0 過（+4.23，17/20），驗證段對 0050 −9.08 個百分點（0/20），V1～V4 全不過；B-VOL 暫定未打贏… | agents/s143_quality_invest/FINDINGS.txt；agents/s143_quality_invest/PREREG.txt | D-130、D-131、D-133、D-142 |
| 352 | S145 | ※0050 成分排除（s145_0050_exclude） | F15 | 未載 | 7 | 不通過 | 不通過，結案：凍結格 ACC_A 訓練對複製基準 REP +0.83（未達 T0 +1），驗證段對 REP −0.14（0/20）、對 0050 含息 −1.30（0/20… | agents/s145_0050_exclude/FINDINGS.txt；agents/s145_0050_exclude/PREREG.txt | D-132、D-133、D-142、D-144 |
| 355 | S146 | ※財報公告時點（s146_filing_timing） | F16 | 未載 | 12 | 不通過 | 不通過，結案：凍結格 EARLY｜M300｜C 驗證期對 0050 −3.56 個百分點（0/20），T0 過、V1～V4 皆不過；B-VOL 未打贏；事前主候選 ADV2… | agents/s146_filing_timing/FINDINGS.md；agents/s146_filing_timing/PREREG.txt | D-137、D-142、D-144、D-145 |
| 358 | S149 | ※隔夜／盤中報酬拆分（s149_overnight_intraday） | F13 | 未載 | 12 | 不通過 | 不通過，結案：凍結格 HIID｜W20｜M300 訓練 +8.22（20/20），驗證期對 0050 −2.18 個百分點（10/20），V1～V4 皆不過；B-VOL 未… | agents/s149_overnight_intraday/FINDINGS.md；agents/s149_overnight_intraday/PREREG.txt | D-137、D-140、D-142 |
| 359 | S150 | ※自由現金流殖利率（s150_fcf_yield） | F13 | 未載 | 12 | 不通過 | 不通過，結案：凍結格 CFOY｜M300｜RAW 訓練 +6.73（20/20），驗證期對 0050 −2.95 個百分點（5/20），T0、V4 過，V1～V3 不過；B… | agents/s150_fcf_yield/FINDINGS.md；agents/s150_fcf_yield/PREREG.txt | D-141、D-142 |
| 362 | CORR-D144-TIMING-F13 | S143 時點版補計 | F13 | 未載 | 3 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：依 D-144 ④，S143 凍結格 DL 時點版、S149 凍結格 KEEP 版、S150 凍結格… | governance/GOV06_RECON.md | D-027、D-128、D-144 |
| 363 | CORR-D144-TIMING-F16 | S146 延遲 0 日版補計 | F16 | 未載 | 2 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：依 D-144 ④，S146 凍結格延遲 0 日版、S148 凍結格延遲 0 日版共 2 格改判計入… | governance/GOV06_RECON.md | D-144 |
| 403 | CORR-D339-MIX05 | MIX-05 歷史期 16 格補入 N_upper | F13 | 未載 | 0 | 紀錄 | 依 MT_SPEC P2 與 D-333 ②，將 MIX-05 歷史期（描述性診斷，2008-01～2026-10）另跑、依當時慣例未計的 16 格補入 N_upper：D… | agents/mon_gov07c/ | D-044、D-051、D-333、D-339 |
| 404 | CORR-D341-MIX05 | MIX-05 判斷日前後移等格改計正式 N | F13 | 未載 | 14 | 結案 | 帳本補登／更正列，結論欄只記計數，沒記原題判定：序 403 CORR-D339-MIX05 補入 N_upper 的 16 格中，D3 判斷日前後移… | agents/mon_gov07c/ | D-044、D-051、D-128、D-144、D-339、D-341 |

## 資料與治理類（資料版本、引擎、稽核複核、帳本更正）

共 60 列：不通過 7、結案 14、進行中 1、紀錄 38

| 序 | 代號 | 在測什麼 | 家族 | 期間 | 計入 N | 結果 | 結論摘要／不通過主因（節錄帳本結論欄） | 依據檔 | 決策 |
|---|---|---|---|---|---|---|---|---|---|
| 3 | FAM-o_infra_v3_rebuild | 回測基礎設施三缺口修補與主策略正式數字 V3（o_infra_v3_rebuild） | F17 | 未載 | 100 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/o_infra_v3_rebuild/FINDINGS.md | — |
| 5 | FAM-o_rev_survivorship | 營收面板存活者偏誤修補後重算主策略 v2（o_rev_survivorship） | F17 | 未載 | 52 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/o_rev_survivorship/FINDINGS.md | — |
| 8 | FAM-main_v2 | 主策略正式版 v2（main_v2） | F17 | 未載 | 24 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/main_v2/FINDINGS.md | — |
| 18 | FAM-o_v4_revenue_patch_official | 營收面板截斷修補與主策略單一正式數字 V4（o_v4_revenue_patch_official） | F17 | 未載 | 14 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/o_v4_revenue_patch_official/FINDINGS.md | — |
| 20 | FAM-independent_audit | 主策略獨立重建稽核（independent_audit） | F17 | 未載 | 13 | 不通過 | o1～o20 無任何成員通過 G1～G8（帳本只記族群結論，沒逐題寫主因） | agents/independent_audit/FINDINGS.md | — |
| 72 | O10-O12 | ※早期 o10～o12 題（明細不足） | F17 | 未載 | 0 | 結案 | 明細不足 | agents/original_o12/ | — |
| 103 | S26 | 除權息修正後重驗 S6～S25 的判定 | F17 | 未載 | 0 | 結案 | S6～S25 主判定全部不變；只有 S17 WN_70（非現行）改判偏樂觀 | agents/s26_exright_robustness/ | — |
| 112 | S34 | ※春節月份處理（s34_lunar_new_year） | F17 | 未載 | 4 | 不通過 | 不通過（驗證 0/20、−4.38） | agents/s34_lunar_new_year/FINDINGS.md | — |
| 116 | S39 | ※用初次公布的營收（非修正後）重算（s39_first_print_revenue） | F17 | 未載 | 0 | 結案 | 回測輕微高估約 0.8～0.9 個百分點／年（2024-07～2026-10，20 條全部偏低；F1 名單沒變） | agents/s39_first_print_revenue/FINDINGS.md | — |
| 117 | S40 | ※營收申報期限與可得日修正（s40_revenue_deadline_pit） | F17 | 未載 | 0 | 結案 | 引擎加期限例外表＋2026 起 15 日期限公司遮蔽（opt-in 旗標） | agents/s40_revenue_deadline_pit/FINDINGS.md | — |
| 129 | S52 | 資料窺探校正 | F17 | 未載 | 0 | 結案 | 全期 DSR≈0、廣族群 SPA p 0.068（切點中位數約 0.13）、BHY 打折後約 0.5 個百分點 → 不顯著，G3 不通過；近親族群內顯著（p 0.028） | agents/s52_snooping_adjusted_significance/FINDINGS.md | — |
| 132 | S55 | 真正樣本外 2008-01～2013-01 | F17 | 2008-01～2013-01（BACKLOG） | 0 | 結案 | 成功（主做法 +1.34／t 0.52，判定不變）→ 履歷加樣本外一句 | agents/s55_pre2015_oos/FINDINGS.md | — |
| 135 | S58 | 春節 1、2 月合併 YoY（C1/C2/C3 | F17 | 未載 | 3 | 不通過 | 訓練 −0.02／−0.21／−0.76 → 凍結不改；驗證 C1 V1 10/20、V2 +0.13；與 S34 一致 | agents/s58_lunar_new_year_revenue/FINDINGS.md | — |
| 146 | S69 | 十年前瞻驗證計畫（已登記凍結，待 R69、待擁有者決定是否採用停用規則 | F17 | 未載 | 0 | 結案 | 成功（72 項） | agents/s69_forward_validation_plan/FINDINGS.md | D-160、D-164、D-167 |
| 148 | S71 | IFRS 斷點水準校正（B2 | F17 | 2013-02～2015-06（帳） | 0 | 結案 | 2013-02～2015-06 超額 +3.68（t 1.49）、合併 2008-01～2015-06 +2.10（IR 0.39、t 1.08）→ 方向一致但不顯著 | agents/s71_ifrs_bridge_oos/FINDINGS.md | D-012 |
| 152 | S75 | 連續帳戶 2008-01～2026-10 | F17 | 2008-01～2026-10（BACKLOG） | 0 | 結案 | 連續帳戶 v3 完成（7% 漲跌幅＋2008-10 跌幅 3.5%），與 R97 完全相符 | agents/s75_continuous_2008_2026/FINDINGS.md | D-150、D-151、D-152、D-157、D-174、D-312 |
| 175 | S98 | 多重檢定更新＋十年計畫檢定力 | F17 | 未載 | 0 | 結案 | 多重檢定更新＋十年計畫檢定力——試驗數核為 4,026；校正後仍不顯著（兩段都 0／3）；2008～2015 樣本外 t 0.86 | agents/s98_power_and_multiple_testing/FINDINGS.md | — |
| 178 | S101 | 報告警訊診斷（描述性，試驗 +0 | F17 | 未載 | 0 | 結案 | ⚠/△ 中第 8、9、13、11 日版主要為規格口徑；第 7 項市場結構為底、2011～2013／2019 選股超額為負推過門檻；策略弱點集中在超額層（超額 SR 0.65… | agents/s101_report_warning_diagnosis/FINDINGS.md | — |
| 188 | S111 | 月初試算 vs 訊號日正式名單（描述性 | F17 | 未載 | 0 | 結案 | 訊號日前 5 個交易日的試算買進名單只有 22% 進正式名單、78% 沒進（前 10 日 83%）；照試算提前買 E5／E10 2019 起每年少 3.20／4.19 個百… | agents/s111_preview_vs_signal/FINDINGS.md | — |
| 265 | MON-48事後 | MON-48 事後描述 12 變體（MIX 系列月底判環境） | F13 | 未載 | 12 | 結案 | MON-48 事後描述 12 變體，非研究格、保守計入 | agents/data_monitor/ | — |
| 275 | CORR-D011 | 帳本總數更正（4,766→4,922） | — | 未載 | 0 | 紀錄 | 正式 N 由帳上 4,766 改為逐列加總 4,922（D-011，差 +156，六項原因 A～F 見 reconciliation.csv）；4,766 保留為歷史帳值。… | governance/DECISIONS.md D-011 | D-011、D-012、D-013 |
| 276 | CORR-D016 | N_upper 記錄值更正 | — | 未載 | 0 | 紀錄 | 第 275 列（CORR-D011）對帳備註所記 N_upper＝9,654 更正為 9,857（D-016：另納入 LONG-S32 乾跑 200 條與 S51 3 格）… | governance/DECISIONS.md D-016 | D-016 |
| 284 | CORR-D018-O5_MISSING_MEMBERS | o5 漏列成員的保守補計（後由 D-022 各列取代） | — | 未載 | 0 | 紀錄 | o5 missing_members 121 條中，扣本次已補 5 題（5 條）後，116 條來自 39 個帳上以「agents/<資料夾>/」查無列的來源（output/… | agents/o_main_spa_breaks/FINDINGS.md | D-018 |
| 324 | CORR-D022-O5_MISSING_CLOSE | o5 漏列成員補計結案 | — | 未載 | 0 | 紀錄 | 第 284 列（CORR-D018-O5_MISSING_MEMBERS）的 116 條下界已由本列之前 39 列（CORR-D022-*）逐來源以實數取代；39 來源合計… | governance/GOV04_RECON.csv、GOV04_RECON.txt | D-022 |
| 336 | CORR-D023-GOV05_CLOSE | 早期 bt_*.py 補登結案 | — | 未載 | 0 | 紀錄 | 研究根目錄 bt_*.py 共 17 檔已全部在帳（GOV-04 已核 6 檔：bt_factor_search、bt_revenue_robust、bt_aggressi… | governance/GOV05_RECON.csv、GOV05_RECON.txt | D-023、D-024 |
| 353 | REP-S142 | 獨立複製 S142 | F09 | 未載 | 0 | 紀錄 | 紀錄列：獨立複製 S142 凍結買進格 DN_H10：確認（v2 關鍵數字差 ≤0.01 個百分點、S25 判定相同；v1 因 −10.000% 浮點邊界漏 1 事件，差最… | agents/rep_s142/ | D-134 |
| 361 | GOV06-CLOSE | D-122～D-142 補登結案 | — | 未載 | 0 | 紀錄 | D-122～D-142 已完成題目補登完畢（序 344～360 共 17 題）：S140～S145 合計 N +65、S146、S148～S151 合計 N +60（與 D… | governance/GOV06_RECON.csv、GOV06_RECON.md | D-122、D-142 |
| 366 | S154 | 長期口徑重算與整體 20 年延伸（描述性） | F17 | 2006-10-20～2026-10-22（帳） | 0 | 結案 | 描述性：長期口徑重算（S75 v3 三段、蒙地卡羅、容量、零股）與整體 20 年延伸（2006-10-20～2026-10-22 SURGE 24.00%／−50.47%）… | agents/s154_long_horizon/FINDINGS.md | D-150、D-151、D-152、D-155、D-157、D-177、D-303 等 13 項 |
| 367 | REP-S154 | 獨立重現整體 20 年 | F17 | 未載 | 0 | 紀錄 | 獨立重現整體 20 年：確認（2008-01-02 起與 S75 v3 逐日相同，627 筆逐筆相同；20 年各項零差距）；延伸段可信度有保留。計入正式 N 0（無），只入… | agents/rep_s154/ | D-151、D-152、D-161、D-163、D-166、D-177、D-318 |
| 368 | RPT-20Y-REG | 對外 20 年口徑數字登記 | F17 | 未載 | 0 | 紀錄 | 登記列：對產品擁有者的長期報告口徑。主口徑＝整體 20 年嚴格版（帳戶 2006-10-20 開張，SURGE 年化 23.82%、最大回撤 −51.69%、16／21；回… | governance/DECISIONS.md | D-150、D-151、D-152、D-155、D-163、D-166 |
| 369 | REP-S154B | 獨立重現 S154 A～D | F17 | 未載 | 0 | 紀錄 | 獨立重現 S154 A～D：數字確認（三段、V_MASK 21.53%／6.93%、容量 16 格、零股成本差 0.00；蒙地卡羅分位差 ≤0.5）；說法部分確認並更正。計… | agents/rep_s154b/ | D-155、D-157 |
| 370 | REP-S154C | 20 年嚴格版逐日淨值補件 | F17 | 未載 | 0 | 紀錄 | 補件：20 年嚴格版逐日淨值、逐年、交易明細存檔；四個主數字與 REP-S154 原 log 整行字串相同。計入正式 N 0（無），只入 N_upper 0（無（嚴格版序列… | agents/rep_s154c/FINDINGS.md | D-165、D-166 |
| 374 | REP-S147 | 獨立重現 S147 | F01 | 未載 | 0 | 紀錄 | 獨立重現 S147：確認（WFE 與樣本外年化／回撤差 0.00、逐窗選格相同；蒙地卡羅最大差 0.9）；對外說法收緊（原始 WFE 下架、改引超額版）。計入正式 N 0（… | agents/rep_s147/ | D-136、D-142、D-143 |
| 375 | GOV07-SERIES | 確認題可達性表（GOV07→07a→07b） | F01 | 未載 | 0 | 紀錄 | 治理組確認題可達性表（GOV07→07a→07b；07b 技術版以送產品擁有者版留底檔記雜湊，其後 F17 裁定同步改稿另存原檔名）：對既有 SURGE 淨值（V_BRID… | governance/GOV07_CONFIRMATORY_PROPOSAL.md | D-159、D-167、D-169 |
| 376 | MON-GOV07 | 稽核部審 GOV07 | F01 | 未載 | 0 | 紀錄 | MON 審 GOV07：附條件同意、現稿不可送（阻擋 4）；可達性表獨立重算確認；併入 S1～S5 與 S69 並行之模擬。計入正式 N 0（無），只入 N_upper 0… | governance/MON_REVIEW_GOV07.txt | D-160、D-197、D-207 |
| 377 | MON-GOV07a | 稽核部審 GOV07a | F01 | 未載 | 0 | 紀錄 | MON 審 GOV07a：改完白話頁 12 句即可送；正式日曆口徑 2,028 格最大差 1.71 個百分點。計入正式 N 0（無），只入 N_upper 0（無）；不計／… | governance/MON_REVIEW_GOV07a.txt | D-168、D-169 |
| 378 | REP-MON-GOV07 | 獨立複核 MON-GOV07 新算數字 | F01 | 未載 | 0 | 紀錄 | 獨立複核 MON-GOV07 新算數字：部分確認（688 格差 ≤2 個百分點）；「越久越難過」措辭更正。計入正式 N 0（無），只入 N_upper 0（無）；不計／備註… | agents/rep_mon_gov07/FINDINGS.md | D-164 |
| 379 | MON-SITE-20Y | 網站 20 年口徑改版稽核 | — | 未載 | 0 | 紀錄 | 網站 20 年口徑改版稽核：附條件通過，C1 補件解除（MON 由淨值檔重算嚴格版 364 格 0 不符）。計入正式 N 0（無），只入 N_upper 0（無）；不計／備… | agents/mon_site20y/ | D-163、D-165、D-166 |
| 380 | REP-S156 | 獨立複核 S156 | F01 | 未載 | 0 | 紀錄 | 獨立複核 S156：部分確認；D-158 引用數字全部重現（差異在小數第 3 位內）；市場結構假說改判無法分辨；結論方向不變，不改規則。計入正式 N 0（無（沒有新策略格）… | agents/rep_s156/FINDINGS.md | D-158、D-173、D-177 |
| 381 | MON-REPORT-20Y | 完整報告與說明文件 20 年口徑改版稽核 | — | 未載 | 0 | 紀錄 | 完整報告與說明文件 20 年口徑改版稽核：改完 4 處即可套用，已套用（8 檔與 MON 驗證副本逐位元組相同）。計入正式 N 0（無），只入 N_upper 0（無）；不… | agents/mon_report20y/ | D-172、D-174、D-177 |
| 382 | GOV08-CLOSE | D-144～D-174 入帳結案 | — | 未載 | 0 | 紀錄 | D-144～D-174 待處理項目入帳完畢（序 362～381 共 20 列）：D-144 ④ 時點變形改入正式 N +5（F13 3、F16 2）；只入 N_upper … | governance/GOV08_RECON.md、GOV08_rows_DRAFT.csv | D-144、D-173、D-174、D-175、D-176 |
| 390 | DATAVER-REV-N0 | 資料版本登記：REV（月營收）既有現用檔，第三方（NiklavsD bottleneck-signals 管線 | F17 | 期間 2005-01～2026-09（帳） | 0 | 紀錄 | REV（月營收）既有現用檔，第三方（NiklavsD bottleneck-signals 管線，抓 MOPS t21sc03 國內公司彙總頁）。期間 2005-01～20… | agents/data_ops/ | D-292、D-302、D-303、D-304、D-310 |
| 391 | DATAVER-REV-U1 | 資料版本登記：REV（月營收）V_U(A)，主跑 A 的併檔；相對 DATAVER-REV-N0（序 390） | F17 | 期間 2005-01～2026-09（帳） | 0 | 紀錄 | REV（月營收）V_U(A)，主跑 A 的併檔；相對 DATAVER-REV-N0（序 390）只補不改：新增鍵 8,470、改值 0、刪除 0，407,055 列、重複鍵… | agents/data_ops/ | D-302、D-310 |
| 392 | DATAVER-REV-U2 | 資料版本登記：REV（月營收）V_U(B)，主跑 B（S154 20 年嚴格版）的併檔；相對 S154 延伸檔 | F17 | 期間 2003-01～2026-09（帳） | 0 | 紀錄 | REV（月營收）V_U(B)，主跑 B（S154 20 年嚴格版）的併檔；相對 S154 延伸檔只補不改：新增鍵 8,470（與 DATAVER-REV-U1（序 391）… | agents/data_ops/ | D-302、D-310 |
| 393 | DATAVER-DIV-N0 | 資料版本登記：DIV（上市除權息事件）既有現用檔。2014-01-16～2026-10 為第三方鏡像 joey | F17 | 期間 2014-01-16～2026-12-11（帳） | 0 | 紀錄 | DIV（上市除權息事件）既有現用檔。2014-01-16～2026-10 為第三方鏡像 joeycchen72/taiwan-market-history（commit f… | agents/data_ops/ | D-313、D-314 |
| 394 | DATAVER-DIV-U1 | 資料版本登記：DIV（上市除權息事件）；相對 DATAVER-DIV-N0（序 393）只補不改：N0 156 | F17 | 期間 2003-05-05～2026-12-11（帳） | 0 | 紀錄 | DIV（上市除權息事件）；相對 DATAVER-DIV-N0（序 393）只補不改：N0 156 檔逐位元照搬，新增 125 個月檔＝2003-05～2013-12 共 6… | agents/data_ops/ | D-313、D-314 |
| 395 | DATAVER-DIV-ERRATA | 資料版本登記：為序 393 DATAVER-DIV-N0、序 394 DATAVER-DIV-U1 補記文字更 | F17 | 未載 | 0 | 紀錄 | 為序 393 DATAVER-DIV-N0、序 394 DATAVER-DIV-U1 補記文字更正（ERRATA）。兩份已入帳的 DATAVER.txt 未改（治理組實測仍… | agents/data_ops/ | D-315 |
| 396 | DATAVER-DIV-ERRATA2 | 資料版本登記：為序 393 DATAVER-DIV-N0、序 394 DATAVER-DIV-U1 補記第二次 | F17 | 未載 | 0 | 紀錄 | 為序 393 DATAVER-DIV-N0、序 394 DATAVER-DIV-U1 補記第二次文字更正（ERRATA2）。更正：12 筆引擎未還原事件（休市順延 8＋官方… | agents/data_ops/ | D-315、D-318 |
| 398 | S-SURV | 把找得到的下市公司營收補回，估計既有回測的倖存者偏誤（揭露題） | F17 | 主跑 A 2008-01-02～2026-10-22；主跑 B 2006-10-20～2026-10-22（帳） | 2 | 進行中 | S-SURV，揭露題、不判通過——現行凍結規則（W10_70、A10、E0、STD、前 10、季線＋20 日 >10%、底倉 30%）不動，只把營收換成併檔，估計既有回測（… | agents/s_surv_bias/；agents/s_surv_bias/PREREG.txt | D-302、D-303、D-304、D-305、D-306、D-307、D-309 等 22 項 |
| 399 | DATAVER-PX-N0 | 資料版本登記：PX（日 K）既有現行面板兩份——第一份（S75／long_base_v3、R2008 開發窗與 | F17 | 未載 | 0 | 紀錄 | PX（日 K）既有現行面板兩份——第一份（S75／long_base_v3、R2008 開發窗與保留窗、S-SURV 主跑 A）2007-01-02～2026-10-30、… | agents/data_ops/ | D-317、D-325、D-327、D-328 |
| 400 | DATAVER-PX-U1 | 資料版本登記：PX（日 K）補丁版，相對 DATAVER-PX-N0（序 399）兩份面板只補缺格：2007～ | F17 | 未載 | 0 | 紀錄 | PX（日 K）補丁版，相對 DATAVER-PX-N0（序 399）兩份面板只補缺格：2007～2014 年 49 家 19,024 個股日（含 8 家新代號欄 1107、… | agents/data_ops/ | D-325、D-328 |
| 402 | CORR-D333-P2 | 過去未計的禁買重跑格補入 N_upper | F17 | 未載 | 0 | 紀錄 | 依 MT_SPEC P2，將過去依慣例不計的 S25 式 V3 禁買重跑 78 格（55 題，含 R2008 未跑 1、S13 取嚴 1）、同批 S 題成本 ×2 62 格… | agents/mon_gov07c/ | D-144、D-333 |
| 406 | DATAVER-IND-N0 | 資料版本登記：IND（產業別）既有檔 stock_list.csv，第三方 GitHub 倉庫整理，1,993 | F17 | 未載 | 0 | 紀錄 | IND（產業別）既有檔 stock_list.csv，第三方 GitHub 倉庫整理，1,993 列，欄位 code, name, market, industry，狀態到… | agents/data_ops/ | D-344、D-345、D-347、D-348、D-350 |
| 407 | DATAVER-E50-N0 | 資料版本登記：E50（0050 含息）既有檔三份——(A2) 官方自建序列 2015-01-05～2026-1 | F17 | 2015-01-05～2026（標題） | 0 | 紀錄 | E50（0050 含息）既有檔三份——(A2) 官方自建序列 2015-01-05～2026-12-11（隨官方日 K 封存更新，之後只准檔尾追加、舊值逐筆相同者記新雜湊與… | agents/data_ops/ | D-344、D-345、D-347、D-348、D-350 |
| 408 | DATAVER-RATE-N0 | 資料版本登記：RATE（定存利率）既有檔，中央銀行官方開放資料 A13Rate（2026-12-05 抓取）， | F17 | 未載 | 0 | 紀錄 | RATE（定存利率）既有檔，中央銀行官方開放資料 A13Rate（2026-12-05 抓取），民國 90 年 1 月～115 年 11 月、6 家銀行；引擎用臺灣銀行「定… | agents/data_ops/ | D-344、D-345、D-347、D-348、D-350 |
| 409 | DATAVER-OTH-N0 | 資料版本登記：OTH（其他）——(A4) 加權指數 taiex_twii.csv，第三方 GitHub 倉庫， | F17 | 未載 | 0 | 紀錄 | OTH（其他）——(A4) 加權指數 taiex_twii.csv，第三方 GitHub 倉庫，價格指數不含息，1999-01-05～2026-10-22（只到引擎截止日）… | agents/data_ops/ | D-344、D-345、D-347、D-348、D-350 |
| 410 | DATAVER-PX-OFF-N0 | 資料版本登記：PX（日 K）網站正式管線 2015 年起的面板快取（offfix/cache），與序 399  | F17 | 未載 | 0 | 紀錄 | PX（日 K）網站正式管線 2015 年起的面板快取（offfix/cache），與序 399 DATAVER-PX-N0（S75、S154 兩份連續面板）不是同一份、不可… | agents/data_ops/ | D-344、D-345、D-347、D-348、D-350 |
| 411 | DATAVER-DIV-ERRATA3 | 資料版本登記：為序 393 DATAVER-DIV-N0 補記兩份 ERRATA。ERRATA3：補記減資檔  | F17 | 未載 | 0 | 紀錄 | 為序 393 DATAVER-DIV-N0 補記兩份 ERRATA。ERRATA3：補記減資檔 raw/twse_reduce/twse_reduce_events.csv… | agents/data_ops/ | D-344、D-345、D-348、D-350 |
| 412 | DATAVER-REV-ERRATA | 資料版本登記：為序 390 DATAVER-REV-N0 補記兩份 ERRATA。ERRATA：補記期限例外表 | F17 | 未載 | 0 | 紀錄 | 為序 390 DATAVER-REV-N0 補記兩份 ERRATA。ERRATA：補記期限例外表 raw/rev_deadline_exceptions/deadline_… | agents/data_ops/ | D-345、D-347、D-348、D-350 |
| 413 | DATAVER-PX-ERRATA | 資料版本登記：為序 399 DATAVER-PX-N0 補記 ERRATA——創新板標記（INNOV）的導出規 | F17 | 未載 | 0 | 紀錄 | 為序 399 DATAVER-PX-N0 補記 ERRATA——創新板標記（INNOV）的導出規則：agents/s4_e3_purity/s4lib.py innov_p… | agents/data_ops/ | D-345、D-347、D-350 |

## 附錄 A：帳本裡找不到對應列的工作資料夾

`agents/` 下共 538 個資料夾，其中 173 個在帳本的來源檔、結論、備註、序列檔四欄都沒被提到。多數是工程、稽核、重現、資料工作，本來就不是試驗；也有可能是以別的名字併在族群列裡（整理員無法從帳本確認）。摘要欄取自 `agents/INDEX.txt`（2026-12-06 自動產生，之後新增的資料夾沒有摘要）。

| 資料夾 | 性質（整理員依名稱歸類） | INDEX.txt 首行摘要 | 有 FINDINGS |
|---|---|---|---|
| attrib_live_2026-12 | 盤點／企劃／其他 | （INDEX.txt 無此資料夾） | 有 |
| audit_2026-12-04 | 稽核 | AUD-1204 稽核／複製席 FINDINGS（2026-12-04） | 有 |
| audit_2026-12-04b | 稽核 | AUD-1204b 稽核／複製席 FINDINGS（2026-12-04） | 有 |
| audit_daily | 稽核 | （無 FINDINGS／README） | 無 |
| audit_data_2008_2026 | 稽核 | 原始資料與交易逐筆稽核（數據稽核部，2026-11-20） | 有 |
| audit_data_integrity | 稽核 | 資料完整性與資料設定清冊稽核（數據稽核部，2026-11-20） | 有 |
| audit_live_2026-11 | 稽核 | （無 FINDINGS／README） | 無 |
| audit_live_2026-12 | 稽核 | （INDEX.txt 無此資料夾） | 有 |
| audit_published_numbers | 稽核 | 已發布數字總對帳（數據稽核部，2026-11-20） | 有 |
| audit_v2_recalc | 稽核 | 稽核——新口徑重算風險表、S75 核對、對外檔案重產（2026-11-22 存檔） | 有 |
| c4a | 前推題（未定版，帳本尚無列） | （INDEX.txt 無此資料夾） | 無 |
| c4d | 前推題（未定版，帳本尚無列） | （INDEX.txt 無此資料夾） | 無 |
| claims_audit | 稽核 | 網路宣稱賺錢 vs 研究中心回測（claims_audit） | 有 |
| comp01_taifex_sweep | 盤點／企劃／其他 | （無 FINDINGS／README） | 無 |
| data01_source_map | 資料 | （無 FINDINGS／README） | 無 |
| data05_pre2015_gap | 資料 | （無 FINDINGS／README） | 無 |
| data08 | 資料 | （INDEX.txt 無此資料夾） | 無 |
| data_exright_fix | 資料 | （無 FINDINGS／README） | 無 |
| deadline_engine_fix | 工程／基底 | deadline_engine_fix：營收申報期限修正接進共用引擎（預設關閉） | 無 |
| disposal_reconcile | 資料 | 處置股事件定義對帳（disposal_reconcile，第 2 輪） | 有 |
| disposal_v2 | 盤點／企劃／其他 | 處置股策略再驗證（disposal_v2） | 有 |
| disposal_x_main | 盤點／企劃／其他 | 處置股 × 主策略排名（disposal_x_main） | 有 |
| eng_arch_safe_2026-12 | 工程／基底 | （無 FINDINGS／README） | 無 |
| eng_audit_fixes_2026-11 | 工程／基底 | 工程——數據總稽核待修清單（2026-11-21） | 有 |
| eng_dryrun_2026-12 | 工程／基底 | （無 FINDINGS／README） | 無 |
| eng_full_report_2026-11-27 | 工程／基底 | ENG-RPT 依第三方「策略完整報告框架規格書」產出完整報告（2026-11-27） | 有 |
| eng_official_second_source | 工程／基底 | 資料第二來源小組——官方公開資料第二來源與換股日保險（2026-11-21） | 有 |
| eng_owner_account_2026-12 | 工程／基底 | （無 FINDINGS／README） | 無 |
| eng_rehearsal_2026-12-05 | 工程／基底 | （無 FINDINGS／README） | 無 |
| eng_switch_v2_2026-11-21 | 工程／基底 | 工程——正式數字切換到修正版（2026-11-21） | 有 |
| eng_tsd_extra_data | 工程／基底 | 資料工程——把官方資料倉庫補抓成自有快照並每日更新（2026-11-21） | 有 |
| eng_v2_candidate_and_site | 工程／基底 | 工程——修正版候選（A＋B）與網站兩個新區塊（2026-11-21） | 有 |
| eng_v3_sync_2026-11-26 | 工程／基底 | （無 FINDINGS／README） | 無 |
| exec_rebuild | 工程／基底 | 可成交設定下重建兩條策略（exec_rebuild） | 有 |
| exright_engine_fix | 工程／基底 | （無 FINDINGS／README） | 無 |
| forum_gurus | 盤點／企劃／其他 | 論壇大神貼文績效驗證（forum_gurus） | 有 |
| gov07_confirm | 盤點／企劃／其他 | （INDEX.txt 無此資料夾） | 無 |
| idea01_candidates | 盤點／企劃／其他 | IDEA-01 策略工廠：候選點子清單＋前 5 名初篩報告（2026-12-04） | 有 |
| idea02_candidates | 盤點／企劃／其他 | IDEA-02 第二輪策略候選盤點（研究三席，2026-12-04） | 有 |
| idea_c4 | 盤點／企劃／其他 | （INDEX.txt 無此資料夾） | 無 |
| integrate_o11 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| integrate_o14 | 早期 o 系列（原題／整合／衍生） | integrate_o14（o14 整合測試：G8 前瞻協定＋金融排除勘誤 × 主策略） | 有 |
| integrate_o15 | 早期 o 系列（原題／整合／衍生） | integrate_o15（o15 整合測試：G8P-2 前瞻協定 v2 ＋ 營收截斷勘誤 ER2 × 主策略） | 有 |
| integrate_o16 | 早期 o 系列（原題／整合／衍生） | integrate_o16（o16 整合測試：G8P-2a 前瞻協定補遺 ＋ FM 金融遮罩 PIT 勘誤 × 主策略） | 有 |
| integrate_o17 | 早期 o 系列（原題／整合／衍生） | integrate_o17（o17 整合測試：營收可得時點、存活者缺口、處置 PIT 勘誤，加上下市對價引擎，套到主策略） | 有 |
| integrate_o18 | 早期 o 系列（原題／整合／衍生） | > **研究中心附註（2026-11-09）**：(1) D2「對價界限兩端 > 0」不接受，加註改為條件式（見 original_o18/ | 有 |
| integrate_o19 | 早期 o 系列（原題／整合／衍生） | > **研究中心附註（2026-11-12）**：(1) 紙上表沿用 o18 管線，帶有 2021-09 後紙上處置遮罩前視漏洞（見 o_d | 有 |
| integrate_o20 | 早期 o 系列（原題／整合／衍生） | > **研究中心附註（2026-11-12）**：總監裁定正式數字本輪維持 M1（事前規則 D1 不取代、現行遮罩前視 0、M2 未獨立複製 | 有 |
| integrate_o5 | 早期 o 系列（原題／整合／衍生） | 整合測試 o5——J+1 固定換股日、主策略真實顯著性（SPA）與主策略的整合（integrate_o5） | 有 |
| integrate_o7 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| integrate_o8 | 早期 o 系列（原題／整合／衍生） | integrate_o8（V7X 可執行引擎 × 主策略整合） | 有 |
| integrate_o9 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| live_tracking | 前推追蹤（依指示不讀，只列名） | （不讀） | （不查） |
| long00_rerun_inventory | 盤點／企劃／其他 | （無 FINDINGS／README） | 無 |
| long_base_v3 | 工程／基底 | LONG-BASE 長期共用基底 v3＋longlib（2026-12-06） | 有 |
| long_s89 | 盤點／企劃／其他 | LONG-S89 中止紀錄（總監，2026-12-06）：產品擁有者指示研究脫離主策略，約 11:20 UTC 停止。只有 dry/ 空資料 | 無 |
| long_tool | 工程／基底 | LONG-TOOL 長期引擎掛勾工具（2026-12-06） | 有 |
| mon_c4d_openapi | 稽核 | （INDEX.txt 無此資料夾） | 無 |
| mon_gov07a | 稽核 | （INDEX.txt 無此資料夾） | 無 |
| mon_s158 | 稽核 | （INDEX.txt 無此資料夾） | 無 |
| n01_tax_swap | 新題草稿（零試驗結案或待資料，D-203） | （INDEX.txt 無此資料夾） | 無 |
| n02_to_arb | 新題草稿（零試驗結案或待資料，D-203） | （INDEX.txt 無此資料夾） | 無 |
| n03_dir_elect | 新題草稿（零試驗結案或待資料，D-203） | （INDEX.txt 無此資料夾） | 無 |
| o_0050_tilt_pit | 早期 o 系列（原題／整合／衍生） | 0050 骨架選股 2.0：重建 PIT 股數後，只在 0050 成分與市值前 100 名內、分層權重中性地做 52 週×營收傾斜 | 有 |
| o_buyback_gate_core_rebal | 早期 o 系列（原題／整合／衍生） | o_buyback_gate_core_rebal | 有 |
| o_capmatched_pit_close | 早期 o 系列（原題／整合／衍生） | o7「大型股選股力 t 4.02」的 PIT 重驗與結案：用 PIT 股數並納入下市股，重跑衛星替換對隨機分數 | 有 |
| o_capmatched_selection | 早期 o 系列（原題／整合／衍生） | 市值匹配選股：以 0050 權重為骨架，只在各市值層內用「52 週高點×營收」替換成分，把主策略的選股力搬到 2019 年後權值集中的市場結 | 有 |
| o_concentration_regime | 早期 o 系列（原題／整合／衍生） | 權值集中狀態的持續性：用「0050 對中型股池」的相對強弱，在 0050 核心與主策略之間輪動（樣式動能，2019 年後結構） | 有 |
| o_cost_aware_swap_exec | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| o_cost_model_sensitivity_recon | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| o_delist_rev_backfill_allpit | 早期 o 系列（原題／整合／衍生） | o_delist_rev_backfill_allpit（o18） | 有 |
| o_delist_terms_dispmask_fix | 早期 o 系列（原題／整合／衍生） | o_delist_terms_dispmask_fix（o18） | 有 |
| o_disposal_list_pit_audit_pkl18 | 早期 o 系列（原題／整合／衍生） | o_disposal_list_pit_audit_pkl18（o19） | 有 |
| o_disposal_official_fullhist | 早期 o 系列（原題／整合／衍生） | 處置股衛星最高標準重驗：用官方名單 2003～2026 全期，含分盤撮合可成交性、容量，以及「0050 核心＋處置衛星」對 0050 的檢定 | 有 |
| o_engine_delist_consideration | 早期 o 系列（原題／整合／衍生） | o_engine_delist_consideration（o17） | 有 |
| o_etf_flow_predict | 早期 o 系列（原題／整合／衍生） | ETF 被動資金流：用公告前公開資訊預測高股息 ETF 與臺灣50 的成分調整，依「被動需求÷成交值」劑量在事件前布局 | 有 |
| o_exec_capacity_tiers | 早期 o 系列（原題／整合／衍生） | 實盤執行規格：30 萬～1,000 萬資金級距的可執行回測（o_exec_capacity_tiers） | 有 |
| o_exec_engine_rewrite_v7x | 早期 o 系列（原題／整合／衍生） | V7 可執行引擎獨立重寫（V7X）：依 model_spec7.json 逐條實作，修正四項偏樂觀設定，產出可執行正式表並與原表對帳 | 有 |
| o_ext_finlab_ai_agent_ref | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| o_finmask_delisted_fin_erratum | 早期 o 系列（原題／整合／衍生） | o_finmask_delisted_fin_erratum（o16） | 有 |
| o_forward_infra_live | 前推追蹤（依指示不讀，只列名） | （不讀） | （不查） |
| o_forward_sequential_v2 | 早期 o 系列（原題／整合／衍生） | 可證偽的前瞻序貫規則 2.0：以真實資料 CV 選版、依校準斜率放寬先驗、檢定力事前寫死，並建好 2026-11 起的前瞻追蹤產生腳本 | 有 |
| o_g2_feasibility_stoprule | 早期 o 系列（原題／整合／衍生） | G2 門檻可達性與研究中心停損規則：2,334 條策略淨資訊比率分布、台灣頂尖主動基金對照、真實 IR 通過機率模擬（判定以可用／不可用表示 | 有 |
| o_g6_allpit_list_trace_stage2 | 早期 o 系列（原題／整合／衍生） | o_g6_allpit_list_trace_stage2（o20） | 有 |
| o_g6_spec_v2 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| o_g6_stage3 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| o_g6_v7x_cleanroom_rewrite | 早期 o 系列（原題／整合／衍生） | o_g6_v7x_cleanroom_rewrite（o19） | 有 |
| o_g8_protocol_fin_erratum | 早期 o 系列（原題／整合／衍生） | o_g8_protocol_fin_erratum（o14） | 有 |
| o_g8p2_protocol_refreeze | 早期 o 系列（原題／整合／衍生） | o_g8p2_protocol_refreeze（o15） | 有 |
| o_g8p2a_protocol_addendum | 早期 o 系列（原題／整合／衍生） | （INDEX.txt 無此資料夾） | 有 |
| o_index_deletion_flow | 早期 o 系列（原題／整合／衍生） | 被規則強迫的指數賣壓：刪除股的收盤承接，與主策略遇到納入時提前賣出（o_index_deletion_flow） | 有 |
| o_intraday_momentum | 早期 o 系列（原題／整合／衍生） | 盤中累積與開盤情緒——把 52 週高點拆成「盤中推上去」和「隔夜跳上去」，兼檢驗換股成交時點（o_intraday_momentum） | 有 |
| o_lc_sector_rotation_pit | 早期 o 系列（原題／整合／衍生） | 大型股產業輪動（PIT 市值前 100；產業營收與產業強度；有上限的產業超配與低配；台積電與金融中性） | 有 |
| o_lc_sector_strong_stocks | 早期 o 系列（原題／整合／衍生） | 產業輪動＋強勢大型股（o_lc_sector_strong_stocks，題 2） | 有 |
| o_open_impact_calib | 早期 o 系列（原題／整合／衍生） | 開盤集合競價衝擊與盤中零股成本校準（o_open_impact_calib） | 有 |
| o_pit_margin_qfii_inventory2 | 早期 o 系列（原題／整合／衍生） | o_pit_margin_qfii_inventory2（o14） | 有 |
| o_pit_shares_industry_2006_2013 | 早期 o 系列（原題／整合／衍生） | 2006～2013 PIT 股數與證交所產業別快照盤點（只做資料重建與 D1／D2 閘門檢核，不回測任何報酬） | 有 |
| o_rev_avail_ds_pit_count | 早期 o 系列（原題／整合／衍生） | o_rev_avail_ds_pit_count（o17） | 有 |
| o_rev_event_clock_ts | 早期 o 系列（原題／整合／衍生） | 營收時效可執行化：逐檔營收公告觸發換股（事件時鐘），上市前 300 股池，以上游 git commit 與 MOPS 公開封存時間戳重建 P | 有 |
| o_rev_event_trigger | 早期 o 系列（原題／整合／衍生） | 逐檔營收公告觸發換股（閘門未過）→ 後備題：J0／J+1 固定換股日正式化與前視清理 | 有 |
| o_rev_freshness_attention | 早期 o 系列（原題／整合／衍生） | 營收訊號新鮮度：關注度 × 換股時點 j 的異質衰減，以及逐檔公告即換股的滾動版 | 有 |
| o_rev_gap_news_2013 | 早期 o 系列（原題／整合／衍生） | 2013～2021 營收缺口的 PIT 新聞代理與首次公告值擴充（o_rev_gap_news_2013） | 有 |
| o_rev_trunc_2009_erratum | 早期 o 系列（原題／整合／衍生） | o_rev_trunc_2009_erratum（o15） | 有 |
| o_sbl_foreign_level | 早期 o 系列（原題／整合／衍生） | 資訊型放空與外資持股水準（o_sbl_foreign_level） | 有 |
| o_shrink_core_satellite | 早期 o 系列（原題／整合／衍生） | 主策略優勢的經驗貝氏收縮與核心衛星比例（o_shrink_core_satellite，方法題） | 有 |
| o_tier_shrink_sequential | 早期 o 系列（原題／整合／衍生） | 分資金級距、GROW／FIX、群內挑選懲罰的階層收縮配置表，並把 2026-11 起前瞻盲測的序貫判定規則一併事前登記（主策略、0050 混 | 有 |
| o_tpex_pool_extension | 早期 o 系列（原題／整合／衍生） | 上櫃股票池延伸：主策略（52 週高×營收）與處置策略移到法人覆蓋少的上櫃股，含上市＋上櫃合併池與「0050 核心＋上櫃衛星」，以 V7X 可 | 有 |
| o_turnover_fixedcost_diagnosis | 早期 o 系列（原題／整合／衍生） | o_turnover_fixedcost_diagnosis（o20） | 有 |
| o_v5_pit_revenue | 早期 o 系列（原題／整合／衍生） | 營收首次公告值（point-in-time）面板與 2006～2012 缺口代理，主策略正式數字 V5（o_v5_pit_revenue） | 有 |
| o_v6_price_panel_official | 早期 o 系列（原題／整合／衍生） | V6 價格面板修補（o_v6_price_panel_official） | 有 |
| o_v7_listing_exec_engine | 早期 o 系列（原題／整合／衍生） | V7：以全市場上市身分為母體重建股池，修補颱風除權息與 2024-01 前視，並用 V7 名單重跑可執行引擎（每個 j 實際模擬衝擊、處置期 | 有 |
| oddlot_openapi | 資料 | （INDEX.txt 無此資料夾） | 無 |
| original_o10 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| original_o11 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| original_o13 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| original_o14 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| original_o15 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| original_o16 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| original_o17 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| original_o18 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| original_o19 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| original_o2 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| original_o20 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| original_o3 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| original_o4 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| original_o5 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| original_o6 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| original_o7 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| original_o8 | 早期 o 系列（原題／整合／衍生） | （無 FINDINGS／README） | 無 |
| r0_cleanroom_engine | 獨立重現／複核 | R0 清潔室重寫回測引擎（數據稽核部，2026-11-20） | 有 |
| r107_report_replicate | 獨立重現／複核 | （無 FINDINGS／README） | 無 |
| r108_replicate_u2 | 獨立重現／複核 | （無 FINDINGS／README） | 無 |
| r109_replicate_s108 | 獨立重現／複核 | （無 FINDINGS／README） | 無 |
| r110_replicate_s111 | 獨立重現／複核 | （無 FINDINGS／README） | 無 |
| r46_replicate_s46 | 獨立重現／複核 | R46：獨立重現 S46「進場動能門檻家族」——重現成功 | 有 |
| r51_replicate_s51 | 獨立重現／複核 | （無 FINDINGS／README） | 無 |
| r52_replicate_s52 | 獨立重現／複核 | （無 FINDINGS／README） | 無 |
| r55_replicate_s55 | 獨立重現／複核 | （無 FINDINGS／README） | 無 |
| r64_replicate_retail | 獨立重現／複核 | （無 FINDINGS／README） | 無 |
| r65_replicate_s63_s65 | 獨立重現／複核 | （無 FINDINGS／README） | 無 |
| r69_replicate_s69 | 獨立重現／複核 | （無 FINDINGS／README） | 無 |
| r72_replicate_s72 | 獨立重現／複核 | （無 FINDINGS／README） | 無 |
| r75_replicate_s75 | 獨立重現／複核 | （無 FINDINGS／README） | 無 |
| r76_r84_replicate | 獨立重現／複核 | R76＋R84 獨立複製（2026-11-21） | 有 |
| r82_r83_replicate | 獨立重現／複核 | R82／R83 獨立複製（2026-11-21） | 有 |
| r86_replicate | 獨立重現／複核 | R86 獨立複製 S86「散戶稅後與實際摩擦」（2026-11-21） | 有 |
| r97_replicate_limit7 | 獨立重現／複核 | R97 獨立重現「2015-06-01 前漲跌幅應為 7%」（2026-11-24，數據稽核部） | 有 |
| r98_trade_stats_replicate | 獨立重現／複核 | R98 逐筆統計與 t 值獨立重算（2026-11-26，數據稽核部） | 有 |
| r_fix_e50_reduce | 獨立重現／複核 | 稽核——獨立複製「0050 含息序列自建」（A）與「減資恢復買賣日用參考價」（B）（2026-11-21） | 有 |
| rebal_day_unify | 工程／基底 | （無 FINDINGS／README） | 無 |
| rep138_independent | 獨立重現／複核 | REP-138 獨立複製 S135 期貨版／S138 G2 —— 複製成功（2026-12-06） | 有 |
| rep_s158 | 獨立重現／複核 | （INDEX.txt 無此資料夾） | 有 |
| s158_monitor | 盤點／企劃／其他 | （INDEX.txt 無此資料夾） | 有 |
| s_core | 盤點／企劃／其他 | （INDEX.txt 無此資料夾） | 無 |
| timing_switch | 盤點／企劃／其他 | （無 FINDINGS／README） | 無 |
| trading | 盤點／企劃／其他 | （INDEX.txt 無此資料夾） | 無 |
| value_fix | 資料 | 面板成交值異常修正（value_fix） | 有 |
| w12_betting_against_beta | 網路／書籍規則（帳本查無對應列） | 低 Beta／押注反 Beta（Frazzini–Pedersen 2014 BAB，只做多版） | 有 |
| w12_conservative_formula | 網路／書籍規則（帳本查無對應列） | Robeco 保守公式（van Vliet–Blitz 2018：低波動＋淨配息率＋動能），台股上市殖利率版 | 有 |
| w12_foreign_intensity_monthly | 網路／書籍規則（帳本查無對應列） | w12_foreign_intensity_monthly，外資買超強度月選股（北向資金增持因子台股版） | 有 |
| w12_foreign_streak_pullback | 網路／書籍規則（帳本查無對應列） | w12_foreign_streak_pullback，外資連續買超＋拉回（외국인 연속 순매수 + 눌림） | 有 |
| w12_trend_factor_hzz | 網路／書籍規則（帳本查無對應列） | 多均線趨勢因子（Han–Zhou–Zhu 2016 JFE；中國 A 股版 Liu–Zhou–Zhu） | 有 |
| w1_canslim_proxy | 網路／書籍規則（帳本查無對應列） | CAN SLIM 代理版（盈餘成長＋接近新高＋強勢＋法人＋大盤）（fundamental） | 有 |
| w1_pe_river_low | 網路／書籍規則（帳本查無對應列） | 本益比河流圖下緣買進（w1_pe_river_low） | 有 |
| w3_dividend_lowvol | 網路／書籍規則（帳本查無對應列） | 紅利低波（中證紅利低波 H30269／00713 選股法，簡化版） | 有 |
| w3_pead_ttm_eps_proxy | 網路／書籍規則（帳本查無對應列） | w3_pead_ttm_eps_proxy（盈餘公告漂移 PEAD，用本益比反推近四季 EPS 的 SUE 近似） | 有 |
| w4_buffett_roe_pe_screen | 網路／書籍規則（帳本查無對應列） | 存股族的巴菲特條件（w4_buffett_roe_pe_screen） | 有 |
| w4_daytrade_ratio_screen | 網路／書籍規則（帳本查無對應列） | 當沖比率籌碼濾網（w4_daytrade_ratio_screen） | 有 |
| w4_historical_price_band | 網路／書籍規則（帳本查無對應列） | 存股估價，歷年股價法（高低價法）與股利法（便宜價買、昂貴價賣） | 有 |
| w4_peg_revenue_growth | 網路／書籍規則（帳本查無對應列） | w4_peg_revenue_growth，「PEG < 0.75 低估成長股」（以營收成長率代替 EPS 成長率） | 有 |
| w4_roe_yield_compounder | 網路／書籍規則（帳本查無對應列） | 存股 ROE＋殖利率＋本益比篩選（隱含 ROE = PB/PE） | 有 |
| w4_sun_7pct_dividend_bible | 網路／書籍規則（帳本查無對應列） | 孫慶龍「7% 存股聖經」（5 年平均現金股利殖利率 ≥ 7% 買、≤ 5% 賣一半、≤ 3% 全賣） | 有 |
| xq_recon_screener | 工程／基底 | （無 FINDINGS／README） | 無 |

## 附錄 B：家族代號

| 家族 | 名稱（帳本） | 列數 | 計入 N |
|---|---|---|---|
| F01_SURGE_SELECT | SURGE 主策略選股定義 | 60 | 784 |
| F02_SURGE_EXIT | SURGE 出場規則 | 16 | 243 |
| F03_SURGE_SIZING | SURGE 部位與資金配置 | 30 | 335 |
| F04_SURGE_FILTER | SURGE 名單加條件過濾／重排 | 29 | 393 |
| F05_REGIME_OVERLAY | 市場環境減碼層 | 25 | 211 |
| F06_HEDGE_OVERLAY | 衍生品／反向 ETF 避險或槓桿疊加 | 10 | 739 |
| F07_INDEX_TIMING | 大盤獨立擇時（TX／0050） | 20 | 192 |
| F08_CROSS_ASSET | 跨資產配置／底倉替代 | 4 | 18 |
| F09_EVENT | 個股公司事件策略 | 27 | 218 |
| F10_DISPOSAL | 處置股策略 | 8 | 288 |
| F11_WEB_RULES | 網路／書籍規則 | 68 | 705 |
| F12_COMBO | 策略組合／窮舉組合 | 14 | 1,603 |
| F13_MULTIFACTOR | 多因子選股混合 | 19 | 300 |
| F14_MACRO_TIMING | 總經／貨幣擇時 | 4 | 27 |
| F15_STANDALONE_OTHER | 其他獨立策略 | 13 | 203 |
| F16_SWING | 中波段策略 | 8 | 74 |
| F17_SURGE_DATA_ENGINE | SURGE 資料／引擎版本 | 49 | 214 |

不屬任何家族的更正列、紀錄列共 9 列，計入 N 合計 0。
