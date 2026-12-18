GOV-08 試驗帳本入帳草稿與對帳：D-144～D-174 待處理項目（預定序 362～382）【草稿，未入帳；已套用 MON-GOV08 必改 M1～M4】
====================================================================================
研究治理組 GOV-08，2026-12-18（台北 20:25～，非限制時段；所跑程式皆數秒內完成）。

狀態
- **本檔與 GOV08_append_DRAFT.py、GOV08_rows_DRAFT.csv 都是草稿。trial_registry.csv、registry_chain.txt、FREEZE.sha256、DECISIONS.md 都沒有動**
  （帳本執行前後 cmp 相同；sha256 仍為 8548a338…bac18，第 362 行帳尾序 361 GOV06-CLOSE）。
- 入帳須總監裁決（DECISIONS 新列）後，以 `python3 -I -B GOV08_append_DRAFT.py append --execute` 追加，再跑 gov03_freeze.py 更新 FREEZE；預設執行只做 dry-run。
- 只讀：governance/、各題 PREREG／SPEC／FROZEN／FINDINGS／REPLICATION 與結果檔的鍵名；未重跑任何回測；未連網；未動 git；未碰 raw/。
- 未讀：agents/live_tracking、o_forward_infra_live、mix05/forward、c4a/forward、NEW-06*、MIX-07 forward。
  （agents/attrib_live_2026-12 只讀 FINDINGS 標頭確認是模擬帳戶月度歸因、非選股試驗，DECISIONS 未記，未入帳。）

一、結論
  草稿新增 21 列（20 項＋結案列 GOV08-CLOSE；含 MON-GOV08 M1 REP-S156、M2 MON-REPORT-20Y）。
  正式 N：6,478 → **6,483**（+5＝D-144 ④ 時點變形改入 N：F13 3、F16 2）。
  N_upper：12,009 → **12,070**（+61＝S152 5＋S154 3＋REP-S154 1＋S156 44＋REP-S156 8；+5 更正依 D-027 前例不再加 N_upper）。
  替代算法（GOV08_append_DRAFT.py alt）：下限 12,035；若照 C4-A 草稿把 +5 更正也加進 N_upper 為 12,075；若 S152 登記未跑 9 格也入 N_upper 再 +9。
  宣稱 +0 的 14 項逐一核對：**都沒有新增選股格**；其中 S154（宣稱選股 +0）與 REP-S154（宣稱 +0）有新淨值序列，取嚴只入 N_upper（N 仍 +0）。

二、逐項對帳表（定版檔與來源檔 sha256 全長見 GOV08_rows_DRAFT.csv「來源檔」欄；dry-run 前程式逐檔重算核對，全部相符）
| 預定序 | 項目 | 宣稱（DECISIONS／原檔） | 核對結果 | 入帳列數 | N 變化 | N_upper 變化 | 依據檔 |
|---|---|---|---|---|---|---|---|
| 362 | D-144 ④ 嚴格口徑更正（F13） | +5（與 S152 一併入帳） | 相符；S143 DL、S149 KEEP、S150 DL 3 格已在序 350／358／359 的 N_upper | 1 | +3 | 0（已在 N_upper） | GOV06_RECON.md 六 Q2；DECISIONS D-144 ④ |
| 363 | D-144 ④ 嚴格口徑更正（F16） | 同上 | 相符；S146、S148 延遲 0 日版 2 格已在序 355／357 | 1 | +2 | 0 | 同上 |
| 364 | S152 公司治理事件 | N +0；描述 5 組交治理組定 | 相符：9 格全未達最低樣本數，算過報酬的候選 0；描述 5 組（CHX、ROUTINE、解除 ALL／L／U）取嚴入 N_upper | 1 | 0 | +5 | s152 PREREG.txt（0893425f）、FINDINGS.md 第六節、FROZEN.txt、mech_train.json |
| 365 | S153 盤中零股成本 | +0 | 相符：只換零股成本情境 7 種與資金級距 3 種，名單／出場／配置不變 | 1 | 0 | 0 | s153 SPEC.txt（94d2d67b）、FINDINGS.md、results.json 鍵名 |
| 366 | S154 長期口徑與 20 年延伸 | 選股 +0；新報告口徑另登記 | **差異**：N +0 相符；但延伸到 2006 的 V_BRIDGE、V_MASK 兩條序列與零股「現行制度回推」1 條是新淨值，取嚴入 N_upper | 1 | 0 | +3 | s154 SPEC.txt（99e1c84c；v1 b0b72d81）、FINDINGS.md 第一、五節、nav_ext_2006_2026.csv.gz 欄名 |
| 367 | REP-S154 | 未提（REPLICATION：無新變體） | **差異**：重現本身 +0；另算「帳戶 2006-10-20 開張」嚴格版（23.82%），D-152 ③ 升為對外主口徑，取嚴入 N_upper | 1 | 0 | +1 | rep_s154/REPLICATION.txt 第 89 行、audit_3_coverage_exdiv.log |
| 368 | 20 年報告口徑登記（D-150） | 須登記 | 登記列：主口徑嚴格版 23.82%／−51.69%／16／21，並列 S75 v3 與三段、V_MASK 21.53%／6.93% | 1 | 0 | 0（序列已在 366、367） | DECISIONS D-150、D-151 ①、D-152 ③、D-155 ⑤、D-163、D-166 |
| 369 | REP-S154B | +0（未明寫） | 相符：全部是 S154 既有項目的獨立重算（V_MASK 數字出自 S75 v3 既有欄） | 1 | 0 | 0 | rep_s154b/REPLICATION.txt（第 13 行） |
| 370 | REP-S154C | +0 | 相符：嚴格版重跑整行字串與原 log 相同，只是存檔 | 1 | 0 | 0 | rep_s154c/FINDINGS.md 第 7、10 行 |
| 371 | S155 盤中零股行情 | 0 資料 | 相符：第 1 次請求即 307，取得 0 筆，未算報酬 | 1 | 0 | 0 | s155 SPEC.txt（66dbe16b）、FINDINGS.md |
| 372 | S156 營收動能年代解剖 | 選股 +0；N_upper 22（上界 44） | 相符；**取上界 44**（MASK 版 21 項與 B2 版非逐位相同，不能適用「逐位相同不計」） | 1 | 0 | +44 | s156 SPEC.txt（048aaf37）、FINDINGS.md 第七節 |
| 373 | S158 失效監測登記 | +0，只記錄 | 相符：M1～M3 是 S156 F1、F2 的函數 | 1 | 0 | 0 | S158_MONITOR_SPEC.txt（ef4d4b17）、D-158 ⑤ |
| 374 | REP-S147 | +0 | 相符：三條串接序列已在序 354 S147 計 3；其餘為對照與純統計 | 1 | 0 | 0 | rep_s147/REPLICATION.txt 第 3 行、rep_extra.py |
| 375 | GOV07／07a／07b 可達性 | +0 | 相符：既有淨值拔靴，未跑回測 | 1 | 0 | 0 | GOV07*_CONFIRMATORY_PROPOSAL.md |
| 376 | MON-GOV07 | +0 | 相符：mon_recalc、mon_s69_interplay 為拔靴模擬 | 1 | 0 | 0 | MON_REVIEW_GOV07.txt |
| 377 | MON-GOV07a | +0 | 相符：mon7a_sim 為拔靴模擬；評估日選項非策略變體 | 1 | 0 | 0 | MON_REVIEW_GOV07a.txt |
| 378 | REP-MON-GOV07 | +0 | 相符：不同種子拔靴；拿掉 S2 為判定關卡敏感度 | 1 | 0 | 0 | rep_mon_gov07/FINDINGS.md |
| 379 | MON-SITE-20Y（含 C1） | +0 | 相符：recalc_strict.py 只讀淨值檔、不 import 引擎 | 1 | 0 | 0 | mon_site20y/MON_AUDIT_SITE20Y.txt 第 4 行、c1/MON_C1.txt 第 5 行 |
| 380 | REP-S156（D-173；MON M1） | 試驗數 +0（N_upper 未提） | **差異**：訊號日後移 +2／+5 的 F1_A、F2_A 4（資料時點變形）＋資料缺口極端界 IC、F1 4（資料處理變形），取多入 N_upper；r1～r5 重算、r6 抽查、S4 市場描述、子期間不計 | 1 | 0 | +8 | rep_s156/FINDINGS.md（dbc57ff5）、rep_results.json（319ddb02）、r7_gap_bounds.json（fd35c86f）；MON_REVIEW_GOV08 第四節 |
| 381 | MON-REPORT-20Y（D-172、D-174；MON M2） | +0 | 相符：tools/ 只做文字差異、數字比對與截圖，未算報酬 | 1 | 0 | 0 | mon_report20y/MON_AUDIT_REPORT20Y.txt（a42fe8e5） |
| 382 | GOV08-CLOSE | — | 結案列（記 D-144 ⑨ 查明結果、家族對帳與 F17 裁定） | 1 | 0 | 0 | 本檔 |
| 合計 | | | | 21 | **+5** | **+61** | |

三、差異項與原因
  1. **D-144 ④ +5 尚未入帳**：D-144 已裁定（12-17），帳本仍 6,478；GOV07 系列、C4-A v1.13 草稿所引「全帳 N 6,478」在本草稿入帳後應改 6,483。
  2. **+5 更正是否也加 N_upper**：C4-A 草稿 V_VALUES_C4A_DRAFT.txt 第 69 行寫「+5 更正後 6,487／12,018」（N_upper 也 +5）。這 5 格已在序 350～359 計入 N_upper；
     依序 337 CORR-D027（day15 7 格改入 N，N_upper 不變）前例，本草稿 N_upper 不加。C4-A 定版時須照入帳後的實際帳尾改寫（D-144 ⑧）。
  3. **S154**：原檔只說「選股 N +0、另行登記口徑」。延伸段是同規則換資料期間（及延伸面板）重算，屬「同規則換資料版本」類，取嚴 +2（兩版本）；零股「現行制度回推」改變了持股檔數（不只是成本），取嚴 +1。
  4. **REP-S154**：帳戶開張日不同的嚴格版，近似子期間（按慣例不計），但淨值不同且被定為主口徑，取嚴 +1。
  5. **S156**：DECISIONS 與任務單記 22；研究員給上界 44，依「有疑義從多計」取 44。
  6. **S152**：D-145 未定是否入 N_upper；L、U 池只報筆數（n<30 未報平均），取嚴仍計，合計 5。登記未跑 9 格依 MT 2.7(e) 不計（S150 POS 前例），列疑義。
  7. **S46 的 44 對 45（D-144 ⑨，已查明）**：S46 事前 45 格含現行格（門檻 10%、回看 20、前 10 名）；現行格即主策略基底、屬驗收格，不是新試驗。
     S46 FINDINGS.md 第 37 行原文「資料窺探 N +44」；序 231 LONG-S46 對帳備註記「總監原登 45、MON-18 更正為 44（現行格即基底、屬驗收格）」。帳列 44 正確，D-136／S147 所說「45 格」是格子總數。不改舊列。
  8. **test_gov03 在序 341 失敗（D-144 ⑨，已查明，未執行測試以免覆寫凍結的測試輸出）**：用 test_gov03.py G5-06 同一切法重放，只有序 341 MIX-05-GOVADD 失敗：
     其對帳備註為「N_upper：11,745→11,745。計數依據…」，以句號接續，測試只切「（」「；」，得到 '11745。計數依據' 而 int() 失敗。
     gov03_registry.tail() 用正規式不受影響（帳尾讀出 6,478／12,009 正常）。屬測試解析器過嚴，舊列不改；建議修測試（改用 tail() 同一正規式）。本草稿 19 列都已用同一切法自檢通過。
  9. **SURGE 家族 1,719 對 1,684（已重算確認）**：帳本至序 361，F01～F04＝748＋243＋335＋393＝1,719；strategy_families.csv（凍結快照，等於序 1～284 的加總）＝725＋243＋335＋381＝1,684。
     差 35＝F01 +23（序 286 CORR-D022-BT_REVENUE_ROBUST 5、序 291 CORR-D022-BT_FINAL_RULE 4、序 325 CORR-D023-BT_REVENUE 7、序 337 CORR-D027-BT_REVENUE_DAY15 7）
     ＋F04 +12（序 298 CORR-D022-INDUSTRY_REVENUE_LONG）。與 GOV07a m6 說法相符，並補上逐列出處。
  10. **F17 計入與否（已裁定：計入）**：總監 2026-12-18 依「有疑義一律從多計」裁定 F17 計入，SURGE 家族＝F01～F04＋F17＝**1,931**（彙總定義，F17 各列不改；已登記門檻不受影響；甲案 SR0 6.36→6.42，通過機率仍 0%，MON_REVIEW_GOV08 第五節；治理組以 mtlib.expected_max_sr 複算 6.363→6.422、z 4.020→4.047 相同）。以下為原對帳說明——帳上 F17＝212（快照 210，差 2＝序 335 CORR-D023-BT_CASH_EXECUTION）。不含 F17 為 1,719、含 F17 為 1,931。
      本草稿的 F01 列（S156、S158、REP-S147、GOV07 系列等）與 F17 列（S153、S154、REP-S154、S155 等）N 皆 +0，入帳後兩數**不變**（仍 1,719／1,931）；
      但 F17 列的實跑格數增加 4（S154 3、REP-S154 1）。原「待總監裁定（D-168 ⑤ 登記前必補）」已解，結案列已改寫為已裁定。
  11. **strategy_families.csv 為舊快照**（GOV-04 以後各次都未更新，GOV06 Q9 同），本次同樣未動；引用家族格數一律以帳本逐列加總為準。

四、2026-12-18 當天各題試驗數與帳本一致性
  | 決定 | 項目 | DECISIONS 所記 N | 本草稿 N | 本草稿 N_upper |
  |---|---|---|---|---|
  | D-146 | C4-A v1.13 草稿 | 未定版，不寫列 | 0（不入帳） | 0 |
  | D-148 | S153 | +0 | 0 | 0 |
  | D-151／D-152 | S154、REP-S154、20 年口徑 | +0（口徑另登記） | 0 | +4 |
  | D-156 | S155 | 0 筆資料 | 0 | 0 |
  | D-157 | REP-S154B | +0 | 0 | 0 |
  | D-158 | S156、S158 | +0；N_upper 22（上界 44） | 0 | +44 |
  | D-159／D-160／D-164／D-167／D-168／D-169 | GOV07 系列、MON、REP-MON | +0 | 0 | 0 |
  | D-163／D-165／D-166 | MON-SITE-20Y、REP-S154C | +0 | 0 | 0 |
  | D-149、D-153、D-162、D-170、D-171 | C4-D 抓取與開放資料存檔 | 不涉試驗 | 不入帳 | 0 |
  | D-147、D-150、D-154、D-155、D-161、D-172 | 程序、指示、會議、網站與報告草稿 | 不涉試驗（D-155 撤回 S157，無目錄、無計算） | 0 | 0 |
  - 12-18 當天各題 N 合計 **0**，帳本 N 6,478 在「當天」這一層一致；帳本上沒有任何 12-18 列，所以當天的 N_upper（+48）與前一日 D-144 ④ 的 N +5、D-145 S152 的 N_upper +5 都還沒入帳。
    入帳後應為 N 6,483、N_upper 12,070（含 D-173 REP-S156 +8）。
  - 12-18 的 DECISIONS 沒有任何一列寫出非 0 的正式 N 增量，與研究員原檔一致。

五、未入帳與理由
  - C4-A（v1.13 草稿，D-146、D-155 ⑥）、C4-D（草稿，來源條文待改，D-170 ④）：未定版，依 MT 6.1 定版時才寫登記列。C4-A 草稿敏感度 U1 6 條（12,019 一說）也待定版。
  - 【已依 MON-GOV08 M1、M2 改為入帳（序 380、381），下段為原稿紀錄】REP-S156：本草稿編製當時（UTC 12:2x）只有中間檔、無 FINDINGS、DECISIONS 未收件；編製期間 DECISIONS.md 被他人追加 D-173（REP-S156 收件，宣稱試驗數 +0）與 D-174
    （UTC 12:31:50；不在本次 D-144～D-172 範圍）。初讀 rep_s156/FINDINGS.md：另算「全股池」版大漲比例與資料缺口極端界（r6、r7），屬描述，
    取嚴可能各入 N_upper（約 +1～+3，未逐項核）→ **未核，留待下次入帳**；本草稿 N／N_upper 不含 D-173、D-174。
  - agents/attrib_live_2026-12：模擬帳戶月度歸因（非回測、非選股），DECISIONS 未記，不入帳。

六、資料不足
  - REP-S156（D-173）的新增描述項目數：已由 MON 逐項核對（MON_REVIEW_GOV08 第四節），照其 +8 入帳（每類一項的下限 +2）。
  - S152 L、U 池是否實際算過平均報酬（mech_train.json 只存筆數與「不報平均」註記）：程式未讀，取嚴當作有算。
  - S154 V_MASK 延伸序列是否有在任何報告中被引用作挑選依據：FINDINGS 主表只用 V_BRIDGE；不影響計數（已取嚴計入）。
  - MON-GOV07a 第 2.4 節所列 W2／W3、E0 W10_70 欄沒有人重算：屬可達性模擬，不影響試驗數。

七、需總監裁定的疑義
  Q1 S156 取上界 44 或規格內 22（差 27 對 N_upper；N 不受影響）。
  Q2 S154 延伸兩版本＋零股回推 3、REP-S154 嚴格開張版 1 是否入 N_upper（本草稿入；若不入，N_upper 少 4）。
  Q3 +5 更正的 N_upper：本草稿依 D-027 前例不加（12,062）；C4-A 草稿算法為 12,067。兩份文件須一致。
  Q4 S152 登記未跑 9 格：本草稿不計（MT 2.7(e)）；若取嚴入 N_upper 再 +9。S152 家族記 F09 或 F10（N +0，不影響 C4-D 的 N_B）。
  Q5 F17（212 格）是否計入 SURGE 家族：**已裁定計入**（總監 2026-12-18，有疑義一律從多計），SURGE 家族 1,931；須於 DECISIONS 新列記載（治理組不動 DECISIONS）。
  Q6 test_gov03 G5-06 解析器：建議修測試而非改舊列；修改屬凍結檔變更，須另案。
  Q7 REP、MON、GOV 系列紀錄列（+0）是否需要逐項各一列；本草稿為檢索方便各列一列（比照序 353 REP-S142）。

八、完整性核對（只驗證，未改任何既有檔）
  - `grep -v '^#' FREEZE.sha256 | sha256sum -c`：**37／37 OK**。
  - FREEZE 的 PREFIX 行 11 條（行 1-275、285、325、337、338、339、340、342、343、344、362）：**全部相符**。
  - FREEZE 的 CHAIN 錨點 10 條：在 registry_chain.txt 對應列找到相同鏈值（檔頭 2 行註解，位移 2），全部相符。
  - `gov03_registry.py verify`：PREFIX、全鏈 362、錨點 25、帳尾已凍結、git 歷史 38 版（唯讀）皆通過；`tail`：N 6,478、N_upper 12,009。
  - 草稿 dry-run：19 列對帳備註都可被 tail() 正規式與 test_gov03 G5-06 切法解析，N_upper 鏈連續只增。

檔案
  governance/GOV08_RECON.md（本檔）、governance/GOV08_append_DRAFT.py、governance/GOV08_rows_DRAFT.csv（帳本欄位格式，序與累計N為預估）。

九、MON-GOV08 必改 M1～M4 套用與驗證（2026-12-18，治理組）
  套用（只改 GOV08_append_DRAFT.py、GOV08_rows_DRAFT.csv、本檔三個草稿）：
  - M1：S 清單末加 REP-S156（D-173，F01，N 0、N_upper +8），照 MON 第六節逐字。
  - M2：再加 MON-REPORT-20Y（D-172、D-174，紀錄列，+0），照 MON 第六節逐字。ORDER 加兩項；check() 的 N_upper 合計 53→61；檔頭改 D-144～D-174、21 列、序 362～382；
        結案列改「只入 N_upper 61（…、REP-S156 8）」、+0 名單加 MON-REPORT-20Y、「D-173、D-174 一併入帳；D-175、D-176 為 C4-D 草稿與工具，不涉試驗」，並把 F17 改為已裁定（見三-10）。
  - M3：append() 在 GR.append_rows() 前呼叫 GR.tail()（完整 verify，含 git 歷史），明寫核對 registry sha256＝8548a3384a2a7b7c967ec55ad4826be4d3b15d2eece516898abb4faeeb7bac18
        與 (N, N_upper)＝(6,478, 12,009)，不符即 RegistryError 中止（plan 也顯示同一比對）。
  - M4：append_rows() 後以 GR.tail(allow_unfrozen_tail=True) 重讀帳本，核對 (N, N_upper, 帳尾代號)＝(6,483, 12,070, GOV08-CLOSE)，不符即中止。
  - 次要：刪除未用的 import re。GOV07-SERIES 列的 GOV07b 技術版來源改指送出版留底檔 GOV07b_CONFIRMATORY_PROPOSAL_sent_20261218.md（sha256 同為 89a3566e…，因原檔名已依 F17 裁定改稿），res 加註一句。S156 列（序 372）文字照 MON 指示不改（其「REP-S156 進行中」為 D-158 當時狀態，複核結果見序 380）。
  草稿 sha256：GOV08_append_DRAFT.py c0ea610d41601ab5d41147edf2adc69c586f2ac877f0cec140abf2c602afe404；
              GOV08_rows_DRAFT.csv f563222ab073a816d83766e61e4f0eed5413a1da04d7741df227820a5e894a66（21 列；正本以 csv 子命令重產，與副本產出逐位元組相同）。

  暫存副本寫入模式驗證（/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/gov08_fix/；台北約 21:00 首跑、12-19 00:00 改稿後重跑，程式皆 1 秒內；23:15～23:59 只做文書）：
  - 作法：複製 governance/、agents 唯讀連結，沿用 MON 副本的暫存 git 歷史（帳本／鏈檔／FREEZE 版本），帳本起始 sha256 8548a338…bac18。
  - plan：21 列、序 362～382，REP-S156 列 N_upper 12,062→12,070；新 N 6,483、N_upper 12,070。
  - append --execute：M3 通過 → 寫入 21 列 → M4 讀回 序 382 GOV08-CLOSE、N 6,483／N_upper 12,070；
    舊 362 行逐位元組不變（新檔以舊檔為前綴），新增 21 行 24,359 位元組＝GOV08_rows_DRAFT.csv 去表頭後內容；鏈檔舊 364 行不變、延至 385 行；新帳本 sha256 0766bd28…5144（僅副本）。
  - 重跑 append --execute：帳尾已非序 361，拒絕（不重複寫入）。
  - 家族加總（寫入後）：F01～F04 1,719、F17 212、SURGE 1,931、全帳 6,483。
  - 副本跑 gov03_freeze.py 後 gov03_registry.py verify 全過（PREFIX、鏈 383、錨點 27、git 版本 37）；FREEZE 37／37 OK。
  - M3 反例：帳本還原為正本後，把預期 sha 或 N_upper 改錯，append --execute 皆在附加前拒絕，帳本與鏈檔不變。
  正本 dry-run（12-19 台北 00:00 最終版）：帳尾實讀 序 361 GOV06-CLOSE、6,478／12,009、sha256 8548a338…bac18，與假設相符；印出 21 列，新 N 6,483、N_upper 12,070；未寫入。
  前後 trial_registry.csv、registry_chain.txt、FREEZE.sha256、DECISIONS.md sha256 皆不變。
  附記：治理組清理時誤刪 governance/__pycache__/（未入版控的 Python 位元組快取，非凍結檔，任何不帶 -B 的執行會自動重建），特此記錄。

十、F17 裁定的同步修改（總監 2026-12-18：F17 212 格計入 SURGE 家族，1,719→1,931）
  - GOV07b_OWNER_PAGE.md：第二節甲案句改為「至少 1,931 個版本計（含 212 個只換資料或程式版本的重算；總監已依『有疑義一律從多計』裁定算進去，門檻因此只高約 1%，通過機率仍是 0%）」；
    狀態列下加一行說明送出後更正。送出原版留底：GOV07b_OWNER_PAGE_sent_20261218.md（與改前逐位元組相同）；技術版亦留底 GOV07b_CONFIRMATORY_PROPOSAL_sent_20261218.md（89a3566e…，GOV08 帳列引用）。更正版須總監核對後再送。
  - GOV07b_CONFIRMATORY_PROPOSAL.md：m6 對帳列（已裁定、1,931、SR0 6.36→6.42、z 4.020→4.047、不重跑）、「名額一次」規則第 2 點（現 1,931）、
    5.4 ⑤ 全帳欄、第六節第 8 項（改為已解）。「名額一次」規則尚未寫入 GOVERNANCE.md（該檔無此節），故不另產 .patch；總監依裁決寫入時直接用 1,931。
  - GOV08 結案列與 alt 說明：改為已裁定（見九）。
  - 未改：DECISIONS.md（F17 裁定須總監記新列）、GOV07／GOV07a 可達性程式與結果檔（N_A＝1719，MON 判定不必重跑）、strategy_families.csv（凍結舊快照）。

十一、正本寫入的確切指令（總監執行；治理組未對正本執行寫入）
  前提：DECISIONS 已記新列裁決 GOV-08 入帳（含 D-173、D-174 兩列與 F17 計入），且台北時間不在 23:15～23:59。
    cd /home/user/-/research/tw_stock_selection/governance
    sha256sum trial_registry.csv          # 應為 8548a3384a2a7b7c967ec55ad4826be4d3b15d2eece516898abb4faeeb7bac18
    python3 -I -B GOV08_append_DRAFT.py plan
    python3 -I -B GOV08_append_DRAFT.py append --execute
    python3 -I -B gov03_freeze.py --label 'GOV-08 入帳（D-xxx）'     # D-xxx 換成本次裁決編號
    python3 -I -B gov03_registry.py verify
    grep -v '^#' FREEZE.sha256 | sha256sum -c
  預期：append 印「附加前檢查通過」「附加後重讀核對通過：序 382 GOV08-CLOSE；N 6,483／N_upper 12,070」；verify 錨點 27。
  不要在正本跑 test_gov03（會覆寫凍結的測試輸出）。commit 時只包含 trial_registry.csv、registry_chain.txt、FREEZE.sha256、GOV08_*、DECISIONS 新列。
