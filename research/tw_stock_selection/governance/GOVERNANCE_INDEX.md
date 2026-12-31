# 治理文件總索引（GOVERNANCE_INDEX）

治理組（GOV），2026-12-24（台北）製表；同日依 MON_C4D_PREREG_V23 第九節、MON_C4D_PREREG_V24、D-357 更新（v3 生效列改引 D-342、補 N07b 附錄、C4-D v2.5、舊題核實 ERRATA）。
2026-12-25 夜再更新到 D-415、帳尾序 455：LONG 演化線七題更正列（序 449～455）入帳；新增登記前倒數表、LONG 更正列草稿；凍結草稿 r3、舊題清單 r2、試驗數說明稿 r3。
2026-12-26 晚更新到 D-426：全部雜湊重測；帳尾序 459（D-427 ③）；補 AGENT_BRIEF.md、1/13 換股文件（第九節）、確認題草稿 v0.4r、健康表規格生效雜湊。
2026-12-26 更新到 D-425（工作佇列；倒數表 r3）；先前更新到 D-423（C4-B R-12 揭露欄）：新增 C4-B 訊號帳寫入時點查證、2027-12-31 休市對照表、V_MASK 歸類說明（D-417 已更正 D-415）、C4-B 揭露紀錄檔；確認題草稿 v0.4r、倒數表 r2、說明稿 r3-a。帳尾未變。
2026-12-25（台北）依 D-389 ⑤ 更新，同日依 D-403 再更新（路徑組條文生效、更正列序 435～443 入帳、新增待入帳總表與結案列草稿）：補 12-24 晚至 12-25 凌晨新增的治理文件（R2008 放行程序、全期版與補計草稿、路徑盤點、M 系列、結案列草稿、C4-D v2.7），並新增第八節 D-360～D-389 決策索引。

**用途**：一份看懂「該讀哪個檔」。
- 每列寫用途、現行狀態、sha256 前 12 碼（製表時實測），以及取代或被取代的關係。
- 本檔只是索引，不是規則。規則以各檔原文與 governance/DECISIONS.md 的生效列為準。
- 雜湊會隨檔案追加而變；引用時請重新實測。

**製表時帳尾**：序 463（STRICT20-SENS 結案列）、正式 N 6,892、N_upper 16,263（已知下界）；trial_registry.csv sha256 4b383b800138…。

**讀法**：
- 標「**現行**」的才是要遵守或引用的版本。
- 標「只供追溯」的不得引用為口徑依據。
- 「草稿」「候選」未生效。

## 一、多重測試與試驗數口徑（先讀這裡）
| 檔案 | 用途 | 現行狀態 | sha256 前 12 碼 | 取代／被取代 |
|---|---|---|---|---|
| `governance/MULTIPLE_TESTING_SPEC.txt` | 多重測試方法規格 v1.3：DSR、PBO、RC／SPA、N 與 N_upper 定義（2.7）、帳本格式（第六節） | **現行**（FREEZE 鎖定，不得改） | 9f89103e5531 | — |
| `governance/MT_SUPPLEMENT_v3.txt` | 補充規則 v3＝v2 全文＋戊節「計數口徑統一」（成本×2、壓力情境、V3、時點變形、資料版本敏感度怎麼計）；**資金 × 位移路徑組要併讀 MT_SUPPLEMENT_v3_PATHSET.txt（D-403 ① 已生效，檔頭「草稿，未生效」是舊字）** | **現行**（生效列 DECISIONS D-342，以定稿 commit 4c43ed9b 起算，D-354 S3；以生效列所記雜湊為準） | 1bb6f8df0067 | 取代 v2（v2 全文逐字保留在 v3 內） |
| `governance/MT_SUPPLEMENT_v3.sha256` | v3 雜湊檔 | **現行** | 708a1d1b3f39 | — |
| `governance/MT_SUPPLEMENT_v2.txt` | 補充規則 v2：甲 驗證窗、乙 同假說、丙 資料版本 DATAVER、丁 過渡 | 已生效（D-304）；與 v3 並行（D-342），v2 全文逐字保留在 v3 內；已引用 v2 的定版文件繼續有效 | d023b7c18835 | 取代 v1；由 v3 增補 |
| `governance/MT_SUPPLEMENT_v1.txt` | 補充規則 v1（甲、乙） | 只供追溯（全文併入 v2） | 1e83bdb64e72 | 由 v2 取代 |
| `governance/MT_SUPPLEMENT_v3_DRAFT_ADD_r2.txt` | 戊節草稿 r2 | 只供追溯 | dce12757c470 | 由 v3 取代 |
| `governance/MT_SUPPLEMENT_v3_DRAFT_ADD.txt` | 戊節草稿 r1 | 只供追溯 | a9e9fbecc0f8 | 由 r2、v3 取代 |
| `governance/MT_SUPPLEMENT_v2_DRAFT.txt` | v2 增補草稿 | 只供追溯 | 70e7984bdf25 | 由 v2 取代 |
| `governance/MULTIPLE_TESTING_SPEC_AMEND_DRAFT.txt` | v1 前身草稿 | 只供追溯 | 60b7c8cd0e0d | 由 v1 取代 |
| `governance/D333_SMALLN_REVIEW.txt` | MIX-05、C4-B、C4-D 小 N 檢視（D-333 ③） | 有錯，須連同 ERRATA 讀 | 3f68d8e0a00e | 由 ERRATA 更正 |
| `governance/D333_SMALLN_REVIEW_ERRATA.txt` | 上檔更正（K4、D4、規則變體、C4-B 揭露、C4-D +8／+20、序 403 家族名稱筆誤） | **現行** | ffed402ed30e | 更正 D333_SMALLN_REVIEW |
| `governance/MT_SUPPLEMENT_v3_PATHSET.txt` | 補充條文「資金 × 位移路徑組」計數界線（戊.1-單位 (f)）：判定組外的路徑每條計 1 入 N_upper；位移被拿來選擇或單獨成格者計正式 N；隨機擾動只報分布者不計 | **現行**（D-403 ① 生效；與 v2、v3 並行；與 _DRAFT 檔逐位相同，雜湊 f28c6e90696f…） | f28c6e90696f | 增補 v3 戊.1-單位 |
| `governance/MT_SUPPLEMENT_v3_PATHSET_DRAFT.txt` | 上檔的草稿檔名（r4 即生效版） | 只供追溯（D-403 記錄的雜湊即本檔；內容與正式檔名逐位相同） | f28c6e90696f | 由 MT_SUPPLEMENT_v3_PATHSET.txt 取代檔名 |
| `governance/FORWARD_LINES_HEALTH_SPEC.txt` | 前推監測線每週健康檢查表規格 r3（只看輸入與執行紀錄指定欄；四種燈號與未到期；RUN_LOG 與當天推送通則） | **現行**（D-420 ⑥ 起以 437882a73317 為生效版，取代 D-410 ① 所記 9aa89bf652ae） | 82e495025009 | — |
| `governance/D341_N_READ_CHECK.txt` | 正式 N 改變後各題怎麼讀帳尾 | **現行**（製表時點的核對紀錄） | eaf19e0dcfb9 | — |

## 二、帳本與帳本操作
| 檔案 | 用途 | 現行狀態 | sha256 前 12 碼 | 取代／被取代 |
|---|---|---|---|---|
| `governance/trial_registry.csv` | 試驗帳本（只增不改；每列一題或一更正） | **現行**（帳尾見檔頭） | 4b383b800138 | — |
| `governance/registry_chain.txt` | 帳本逐列鏈式雜湊 | **現行** | be83e6078ba9 | — |
| `governance/FREEZE.sha256` | 帳本前綴與鏈的錨點（累加凍結） | **現行** | 2b3abdd79b54 | — |
| `governance/gov03_registry.py` | 帳本程式：append_rows、verify、tail() | **現行**（不改） | 2e87bd1600ea | — |
| `governance/gov03_freeze.py` | 凍結程式：每次追加後執行 | **現行**（不改） | 33f363584911 | — |
| `governance/GOV03_OPS_NOTE.txt` | 帳本操作附註：對帳備註每列必寫全形「N_upper：a→b」、入帳程序、檢查程式 | **現行**（D-337 ②） | 4e4176c43ada | — |
| `governance/strategy_families.csv` | 家族代號表（F01～F17） | 參考（F10 列「272」為舊值，見 C4-D 9.1） | 5e747c287aca | — |
| `governance/DECISIONS.md` | 總監裁決紀錄（D-xxx）；生效列、定版雜湊都在這裡 | **現行**（總監寫，治理組不改） | a13dc0c147eb | — |
| `governance/ORG.md` | 職位與分工 | 參考 | ec278a0d0a4c | — |
| `governance/WORKFLOW.md` | 七關流程（D-279） | 參考 | 0e1896363a6f | — |

## 三、驗證窗紀錄
| 檔案 | 用途 | 現行狀態 | sha256 前 12 碼 | 取代／被取代 |
|---|---|---|---|---|
| `governance/VALIDATION_WINDOW_LOG.md` | 各期間被哪些題目、以何種用法用過（W1、W2、R2008、S-SURV、N07b、S-ROUND100…）；檔頭有資料版本說明段與兩個舊雜湊 | **現行**（只增不刪；新表格帶資料版本欄） | aabd781300be | — |

## 四、各題的試驗數文件與入帳列

### 4.1 入帳列草稿與定稿（草稿入帳後，以帳本該列為準）
| 檔案 | 用途 | 現行狀態 | sha256 前 12 碼 | 取代／被取代 |
|---|---|---|---|---|
| `governance/R2008_REGISTRY_ROW_DRAFT.txt` | R2008 入帳列草稿 | 已入帳＝帳本序 397（以帳本為準） | 2bbb4fe6b886 | — |
| `governance/N07B_REGISTRY_ROW_DRAFT.txt` | N07b 入帳列草稿 | 已入帳＝帳本序 405（以帳本為準） | a345da03ab0d | — |
| `governance/N07B_A7_LOTS_TRIALS.txt` | N07b「籃子張數不動」重算的試驗數意見 r2（D-465 A7、D-466；正式 N +0、N_upper +8，序 405 另補 +2，合計 +10）與擬列 | 稽核部已核（3eb6df652）；未入帳，帳本解凍後入 | 68c9035efe85 | — |
| `governance/SROUND100_TRIALS.txt` | S-ROUND100（股數湊成 100 股的倍數）試驗數與入帳時點意見 r3（D-470、D-471；正式 N +32、N_upper +32，獨立複核另計）與擬列（已入帳序 460、結案列序 461；入帳程式 SROUND100_append.py、SROUND100_CLOSE_append.py） | 稽核部已核；已入帳 | ed5b83b08786 | — |
| `governance/C4D_RETRY_TIMING_OPINION.txt` | 處置名單舊抓取工具補試時刻：與既有決策的核對、影響、決策列草稿、要同步的文件 | 稽核部已核；待總監記決策列 | d393d91f5937 | — |
| `governance/DATAVER-REV-N0_DRAFT.txt` | DATAVER-REV-N0 樣板與登記列草稿 | 已入帳＝帳本序 390；實際說明檔見第五節 | 24af221750ae | — |
| `governance/R2008_DIV_SENS_TRIALS.txt` | R2008 除權息與 V_MASK 敏感度的試驗數 | 已裁（D-316） | 72a0b2b2332f | — |
| `governance/R2008_STRESS_TRIALS.txt` | R2008 壓力情境試驗數（序 401） | 有補充，須連同 ERRATA 讀 | f9f8b6823bd0 | 由 ERRATA 補充 |
| `governance/R2008_STRESS_TRIALS_ERRATA.txt` | 上檔補充（成本類前例原為不計；D-333 統一） | **現行** | a1375b2da6a6 | 補充 R2008_STRESS_TRIALS |
| `governance/C4D_V22_FREEZE_TODO_v2.txt` | C4-D v2.2 定版待辦 12 項（含總監裁定） | **現行** | 68ac706bb690 | 取代 C4D_V22_FREEZE_TODO.txt |
| `governance/C4D_V22_FREEZE_TODO.txt` | C4-D 定版待辦 v1 | 只供追溯 | 89b97fd3dd14 | 由 v2 取代 |
| `governance/C4D_PRIOR_TOPICS_CHECK.txt` | C4-D 舊處置題逐題核實（314 次） | 須連同 ERRATA 讀（「沒有一題被採用」不完整） | 238bdf2ec61b | 由 ERRATA 更正 |
| `governance/C4D_PRIOR_TOPICS_CHECK_ERRATA.txt` | 上檔更正：曾列入建議配置（上限 20%）、11-02 降為 0、11-04 結案並寫明不做新制版；S14、LONG-S14 處置腿揭露；序 292 位置 | **現行** | 5f8df134e564 | 更正 C4D_PRIOR_TOPICS_CHECK |
| `governance/SOP_DISPOSAL_NOTE_DRAFT.txt` | 選股SOP.md 註記文字草稿 | 只供追溯（已依 D-357 改用 MON 建議句加入選股SOP.md） | 890447fd43de | — |
| `governance/LEDGER_NOTE_ROWS_DRAFT.txt` | 帳本備註列草稿 12 列（序 123、132、141、146、149、159、163、209、211、216 結論欄放錯；序 372／380、383／405 矛盾）；第五、六節為入帳時窗條件與入帳前檢查清單 | 已入帳＝帳本序 414～425（另序 426 P 段未執行備註；以帳本為準）；檢查清單仍為現行入帳程序 | 8d40d264094a | — |
| `governance/R2008_RELEASE_PROCEDURE.txt` | R2008 各程式的放行檔欄位、決策列固定句格式（只用佔位）、先後與門禁 | 參考（照凍結版程式整理；切窗版已全部執行完） | 44a028bc338c | — |
| `governance/R2008_FULL_REGISTRY_ROW_DRAFT.txt` | R2008-FULL（全期版）登記列草稿：正式 N +36、N_upper +180、九條限制 | 已入帳＝帳本序 434（以帳本為準） | 27819cf184fb | — |
| `governance/CORR_V3_R2008_PATHS_DRAFT.txt` | R2008 切窗版 100、150 萬路徑補計（＋218）更正列與 NOTE-366-S154 擬稿 | 已入帳＝帳本序 427、428（D-384 ①、D-387 ③） | bc37db528213 | — |
| `governance/NUPPER_PATHS_INVENTORY.md` | 各題路徑與資金級距漏計盤點（N04、N07、N07b、S-SURV、MIX-05、C4-B、C4-E、S154） | **現行**（D-389 ①：一律取較嚴讀法，S-SURV 取 +38；待稽核部逐題核後分批補計）；N_upper 為已知下界 | 1c4cd658a655 | — |
| `governance/M_SERIES_REGISTRY_DRAFT.txt` | M 系列登記列草稿 r3：M-PLACEBO、M-SHRINK 不立題；M-LITFACTOR 正式 N +5、N_upper +6 | 只供追溯（D-406：M-LITFACTOR 不立題，三項全不立題） | c46008d2e45a | — |
| `governance/CLOSE_R2008_SSURV_DRAFT.txt` | R2008（切窗版）與 S-SURV 結案列草稿 | 已入帳＝帳本序 444、445（以帳本為準） | 76f82cd5b787 | — |
| `governance/PENDING_CORRECTIONS_20261225.md` | 待入帳更正列總表（S1～S6、S71～S83、R2008 兩題路徑單位）與確認題時程 | 第 1～9 列已入帳＝帳本序 435～443；第 11、12 列（M-LITFACTOR、GOV07c-FWD）待登記 | 19edaaf68ef4 | — |
| `governance/NUPPER_ORIGIN_CORR_PLAN.txt` | N_upper 起點 9,654 與 S1～S6、S71～S83 實數更正方案 r3 | 已入帳（以帳本與 PENDING_CORRECTIONS 為準） | 7a1eb20f3571 | — |
| `governance/NUPPER_PATHS_INVENTORY.md` | 各題路徑與資金級距漏計盤點 | 已入帳＝序 430～433；序 1～382 舊題仍待盤點（已知下界） | 1c4cd658a655 | — |
| `governance/CORR_V3_R2008_PATHS_DRAFT.txt` | R2008 100、150 萬路徑補計（＋218）與 NOTE-366 擬稿 | 已入帳＝序 427、428；單位統一另見序 442 | bc37db528213 | — |
| `governance/CLOSE_R2008_FULL_DRAFT.txt` | R2008-FULL 結案列草稿 r2 | 已入帳＝帳本序 446（以帳本為準） | 592523872338 | — |
| `governance/N04_CLOSE_PREREQ.txt` | N04 結案前置清單 r2 | 已結案＝帳本序 448（以帳本為準） | a0209b741da0 | — |
| `governance/CLOSE_N04_DRAFT.txt` | N04 結案列與驗證窗補列草稿 | 已入帳＝帳本序 448；驗證窗補 8a 列 | 91d57b64a177 | — |
| `governance/LEDGER_FREEZE_0115_DRAFT.txt` | 1/15 起帳本凍結決策列草稿 r4（照 D-494 ⑦：登記完成或 01-23 00:00 先到為準、不延長；不設格數門檻） | **已生效**（D-495，2027-01-15 起；以決策列為準） | e46dfcebb57b | 取代 r2 7308a9082df2 |
| `governance/CORR_LONG_EVOLUTION_DRAFT.txt` | LONG 演化線七題未計試驗數更正列草稿 r3 | 已入帳＝帳本序 449～455（D-414、D-415） | 627e7502892f | 取代 r1 594bf5073398、r2 24a10e3bfe9d |
| `governance/CORR_LONG_OTHERS_DRAFT.txt` | LONG-S38、S51、S8、S57 未計試驗數更正列草稿 r1（列文由 CORR_LONG_OTHERS_append.py 產生） | 已入帳＝帳本序 456～459（D-427 ③） | 1ae8f57c2898 | — |
| `governance/UNAUDITED_TRIALS_BACKLOG.txt` | 舊題（序 1～382）尚未盤點的試驗數清單與量級估計 r2（扣掉已入帳的 LONG 七題；剩餘 N_upper ＋900～＋2,900、正式 N ＋60～＋460，治理組估計） | 現行（只列不入帳） | 7961bec0182a | 取代 r1 2e1c5364f907 |
| `governance/M_MCS_TRIALS_OPINION.txt` | M-MCS 試驗數核定意見 | 只供追溯（M-MCS 不立題，D-408 ②） | c2537c55009d | — |
| `governance/N6547_OCCURRENCES_20261225.txt` | 「6,547」字樣出現位置清單（要改 9、草稿 6、不改 45） | 交資料整理員；更正列入帳完成後一次更新為最終帳尾 | 6f0ffd33f460 | — |
| `governance/MT_SUPPLEMENT_v3_PATHSET.txt` | （同第一節）路徑組計數界線 | **現行**（D-403 ①） | f28c6e90696f | — |

### 4.2 各題事前登記（PREREG）
| 檔案 | 用途 | 現行狀態 | sha256 前 12 碼 | 取代／被取代 |
|---|---|---|---|---|
| `agents/r2008_redo/PREREG.txt` | R2008 定版 PREREG | **現行**（D-289）；帳本序 397；更正列序 401、402 | efcd68e60819 |  |
| `agents/r2008_redo/PERIODS.txt` | R2008 期間鎖定 | **現行**（D-327） | 38e56b7985fb |  |
| `agents/s_surv_bias/PREREG.txt` | S-SURV 定版 PREREG | **現行**（D-328）；帳本序 398 | d43036929f05 |  |
| `agents/n07b_bear_contra_cap/PREREG.txt` | N07b 定版 PREREG | **現行**（D-282）；帳本序 405；資料來源以 DATA_SOURCES_CHECK.md 與帳本列為準（PREREG 3.1 營收檔名誤列） | 1550f2195ff1 |  |
| `agents/n07b_bear_contra_cap/DATA_SOURCES_CHECK.md` | N07b 資料來源核對 | **現行**（須連同附錄 DATA_SOURCES_CHECK_ADD.md 讀） | c5c8271d414a |  |
| `agents/n07b_bear_contra_cap/DATA_SOURCES_CHECK_ADD.md` | N07b 資料來源核對附錄（處置與全額交割檔等，D-348 ①） | **現行**（DATA_SOURCES_CHECK.md 的附錄） | 6a145bfb30af |  |
| `agents/n07_bear_contra/PREREG.txt` | N07 定版 PREREG（F-CAP 不過、0 格結案） | 結案（序 387、388、389） | bd96ad311217 |  |
| `agents/mix05/PREREG.txt` | MIX-05 定版 PREREG | **現行**；更正列序 403、404 | 57ded5cacd56 |  |
| `agents/c4b/PREREG_v1.2.txt` | C4-B 定版 PREREG | **現行**（D-059） | 34ecae74f0bb |  |
| `agents/c4d/PREREG_v2.9_CANDIDATE.txt` | C4-D v2.9 定版候選稿（14.1(1) 選定開放資料管道，D-493） | 候選，未定版；稽核部已核；12-30 沒切換即作廢 | a98b6bdb9b08 | — |
| `agents/c4d/PREREG_v2.10_CANDIDATE.txt` | C4-D 候選稿 v2.10：加主機停用通則、管道切換寫成已完成（D-534、D-515） | 候選稿，未定版；稽核部已核（8e2171bf9） | 0632924f980c | 取代 v2.9 |
| `agents/c4d/RUNBOOK_HOST_RULE_DRAFT.txt` | C4-D RUNBOOK 與補充快照要改的逐字文字（D-534） | r2 稽核部已核；已套用（D-535 ①；RUNBOOK 1f4249786424），只供追溯 | e0b826f402d4 | — |
| `agents/c4d/PREREG_v2.8.1_CANDIDATE.txt` | C4-D v2.8.1 定版候選稿（D-454 只改試驗數字；甲、乙兩案並存） | 候選，未定版；12-30 沒切換時退回本版 | 3dbc0ddfe0ee | — |
| `agents/c4d/PREREG_v2.8_CANDIDATE.txt` | C4-D v2.8 定版候選稿（MON_C4D_V27_REVIEW T1～T3；14.1(1) 管道待 12-30 試跑後擇一） | 候選，未定版 | 5a276c66977f | — |
| `agents/c4d/PREREG_v2.7_CANDIDATE.txt` | C4-D v2.7 定版候選稿（MON_C4D_V27_REVIEW 受審版） | 只供追溯（由 v2.8 取代） | 9b3848fa84ca | — |
| `agents/c4d/PREREG_v2.6_CANDIDATE.txt` | C4-D v2.6 定版候選稿（MON_C4D_V26_REVIEW 受審版） | 只供追溯（由 v2.7 取代） | cb7a0e454845 |  |
| `agents/r2008_full/PREREG.txt` | R2008-FULL 全期版事前登記（2008-01-02～2026-10-22 不切窗；D-375、D-376） | 已定版（D-393）；已執行並結案（帳本序 446） | 70b1846c0df0 |  |
| `agents/methodology/m_placebo/PREREG_DRAFT.txt` | M-PLACEBO 事前登記草稿（D-386 甲） | 只供追溯（不立題，D-406） | b53521164e6b |  |
| `agents/methodology/m_litfactor/PREREG_DRAFT.txt` | M-LITFACTOR 事前登記草稿（D-386 乙） | 只供追溯（不立題，D-406） | 408c7cd6fea0 |  |
| `agents/methodology/LIT_REVIEW_OVERFITTING_20261225.md` | 方法論文獻回顧（28 項方法；須連同 ERRATA 讀） | 參考（D-386；「需查證」書目不得當已核實） | 21697a7f4723 |  |
| `agents/c4d/PREREG_v2.5_CANDIDATE.txt` | C4-D v2.5 定版候選稿（D-357 採其 1.6 條文） | 只供追溯（由 v2.6 取代） | 494886068973 |  |
| `../../選股SOP.md` | 選股 SOP（研究倉庫根目錄）；處置股策略節第 88 行加〔2026-12 註記〕指到 D-357 | **現行**（註記依 D-357；原文未改） | 54d5bc5cffba |  |
| `agents/c4d/PREREG_v2.4_CANDIDATE.txt` | C4-D v2.4 定版候選稿 | 只供追溯（由 v2.5 取代） | aca7764aff93 |  |
| `agents/c4d/PREREG_v2.3_CANDIDATE.txt` | C4-D v2.3 定版候選稿 | 只供追溯（由 v2.4 取代） | be84ec475f6d |  |
| `agents/c4d/PREREG_v2.2_DRAFT.txt` | C4-D v2.2 草稿 | 草稿（v2.3 候選稿的底稿） | 47eb40c9690c |  |
| `governance/GOV07c_PREREG_DRAFT.txt` | GOV07c 確認題登記草稿 v0.4z10（11.2、13.5 補 D-496、D-497；7.3 補 D-494；利率三支程式重鎖雜湊已換；前推利率改看土地銀行；登記前除權息表雙簽，D-441 ②；示意值換成序 461；第五節未動） | 草稿，未登記（v0.4x 稽核部已核；v0.4y 稽核部已核；v0.4z 稽核部已核，85ffcfc2b；v0.4z2 稽核部已核，71cc5773f；v0.4z3 稽核部已核；v0.4z4 稽核部已核；v0.4z6 稽核部已核；v0.4z8 稽核部已核；v0.4z9 稽核部已核；v0.4z10 稽核部已核） | 4e77e0d8cbc9 | — |

## 五、資料版本（DATAVER）說明檔與帳本序號
| 檔案 | 用途 | 現行狀態 | sha256 前 12 碼 | 取代／被取代 |
|---|---|---|---|---|
| `agents/data_ops/dataver/REV-N0/DATAVER.txt` | DATAVER-REV-N0 說明檔 | 帳本序 390（入帳後不得修改） | 4b0a524f5223 |  |
| `agents/data_ops/dataver/REV-U1/DATAVER.txt` | DATAVER-REV-U1 說明檔 | 帳本序 391（入帳後不得修改） | 4b51579f110b |  |
| `agents/data_ops/dataver/REV-U2/DATAVER.txt` | DATAVER-REV-U2 說明檔 | 帳本序 392（入帳後不得修改） | ee32c33c4bef |  |
| `agents/data_ops/dataver/DIV-N0/DATAVER.txt` | DATAVER-DIV-N0 說明檔 | 帳本序 393（入帳後不得修改） | f7567af8a87b |  |
| `agents/data_ops/dataver/DIV-U1/DATAVER.txt` | DATAVER-DIV-U1 說明檔 | 帳本序 394（入帳後不得修改） | 86d33dc2a944 |  |
| `agents/data_ops/dataver/PX-N0/DATAVER.txt` | DATAVER-PX-N0 說明檔 | 帳本序 399（入帳後不得修改） | 69d40055b0a1 |  |
| `agents/data_ops/dataver/PX-U1/DATAVER.txt` | DATAVER-PX-U1 說明檔 | 帳本序 400（入帳後不得修改） | 756369d40da3 |  |
| `agents/data_ops/dataver/PX-OFF-N0/DATAVER.txt` | DATAVER-PX-OFF-N0 說明檔 | 帳本序 410（入帳後不得修改） | 2fe332b3ad1f |  |
| `agents/data_ops/dataver/IND-E50-RATE-OTH-N0/DATAVER.txt` | IND、E50、RATE、OTH 四列共用說明檔 | 帳本序 406～409（第 7 條 N07b 資料夾名筆誤，以帳本列為準） | 104879870abf |  |
| `agents/data_ops/dataver/AUX-N0/DATAVER.txt` | AUX-N0 草稿 | 只供追溯 | 2f3d063b0017 | 由 IND-E50-RATE-OTH-N0 與 PX-OFF-N0 取代 |

**ERRATA（說明檔入帳後不改，更正一律另存 ERRATA 並在帳本加備註列；引用該版本須同時引用全部 ERRATA）**
| 檔案 | 用途 | 現行狀態 | sha256 前 12 碼 | 取代／被取代 |
|---|---|---|---|---|
| `agents/data_ops/dataver/DIV-N0/ERRATA.txt` | 更正 DIV-N0 說明檔的文字 | 帳本序 395（DATAVER-DIV-ERRATA） | 5f5235171509 |  |
| `agents/data_ops/dataver/DIV-N0/ERRATA2.txt` | 更正 DIV-N0 說明檔的文字 | 帳本序 396（DATAVER-DIV-ERRATA2） | bbc7c9bfbb0d |  |
| `agents/data_ops/dataver/DIV-N0/ERRATA3.txt` | 更正 DIV-N0 說明檔的文字 | 帳本序 411（DATAVER-DIV-ERRATA3） | 6a011ca22495 |  |
| `agents/data_ops/dataver/DIV-N0/ERRATA4.txt` | 更正 DIV-N0 說明檔的文字 | 帳本序 411（DATAVER-DIV-ERRATA3（同列）） | a5e297ee576c |  |
| `agents/data_ops/dataver/DIV-U1/ERRATA.txt` | 更正 DIV-U1 說明檔的文字 | 帳本序 395（DATAVER-DIV-ERRATA） | f9bfe42ce717 |  |
| `agents/data_ops/dataver/DIV-U1/ERRATA2.txt` | 更正 DIV-U1 說明檔的文字 | 帳本序 396（DATAVER-DIV-ERRATA2） | 3cc81a52bd2e |  |
| `agents/data_ops/dataver/REV-N0/ERRATA.txt` | 更正 REV-N0 說明檔的文字 | 帳本序 412（DATAVER-REV-ERRATA） | 69b614951632 |  |
| `agents/data_ops/dataver/REV-N0/ERRATA2.txt` | 更正 REV-N0 說明檔的文字 | 帳本序 412（DATAVER-REV-ERRATA（同列）） | acf102167f93 |  |
| `agents/data_ops/dataver/PX-N0/ERRATA.txt` | 更正 PX-N0 說明檔的文字 | 帳本序 413（DATAVER-PX-ERRATA） | 8e6497e9a720 |  |

## 六、確認題（GOV07c）相關（未登記）
| 檔案 | 用途 | 現行狀態 | sha256 前 12 碼 | 取代／被取代 |
|---|---|---|---|---|
| `governance/GOV07c_PREREG_DRAFT.txt` | 登記文件草稿 v0.4z10 | 草稿或參考（以 DECISIONS 為準） | 4e77e0d8cbc9 | — |
| `governance/GOV07c_CHANGES.txt` | 版本變更紀錄（到第五十五節 v0.4z10） | 草稿或參考（以 DECISIONS 為準） | 5dfc08a51596 | — |
| `governance/GOV07c_RATE_BACKUP_CLAUSES.txt` | 確認題定存利率備用來源的條文稿（D-517 ③、D-518） | r3 稽核部已核；未寫入登記草稿 | c0ecc80dd1f4 | — |
| `governance/MIX05_TRADING_DAYS_DECISION.md` | MIX-05 交易日清單停在 2026-12-03 怎麼辦（一頁） | 稽核部已核；已裁 D-527 | 0e7ebf263313 | — |
| `governance/STRICT20_append.py` | STRICT20-SENS 登記列入帳程式（20 年主要帳戶三項敏感度） | 已入帳序 462（D-531），只供追溯 | c5233419c7c7 | — |
| `governance/STRICT20_CLOSE_append.py` | STRICT20-SENS 結案列入帳程式（獨立複核補計 +31） | 已入帳序 463（D-542），只供追溯 | 68b4a8643b45 | — |
| `governance/STRICT20_WEB_DECISION_DRAFT.md` | STRICT20-SENS 結案入帳與網站呈現的決策列草稿 | 已記成 D-542，只供追溯 | b436313fa6f4 | — |
| `governance/STEP0_OFFICIAL_REV_NOTE.md` | 每日例行第 1 步能不能不抓官方月營收（條文查核） | r3 待核差異；已裁照常抓（D-535 ②） | ad3f22130b60 | — |
| `governance/MONTH_WITNESS_PRIVACY_OPINION.md` | 前推線月份完成紀錄能不能推上倉庫、倉庫改私人的影響 | r2 稽核部已核；已裁甲案（D-540） | a096431dede5 | — |
| `governance/OWNER_CONFIRM_ONE_PAGE.md` | 給產品擁有者的十行白話頁（要不要驗證這套選股） | 稽核部已核 | 54e2ce06f3d8 | — |
| `governance/SIM_SETTLE_NO_TABLE_OPINION.md` | 沒交下單表的月份，策略模擬帳戶要不要結算（D-421 ② 查證） | 稽核部已核；已裁 D-509 | a8f7b11df414 | — |
| `governance/GOV07c_112_SELFCHECK_TRADING.md` | 確認題 11.2 自查：每月成績單、實盤歸因（交易研究員） | 稽核部已核 | b19e39e3f1fd | — |
| `governance/GOV07c_OPEN_ITEMS.txt` | 待辦清單 | 草稿或參考（以 DECISIONS 為準） | c2afd893558d |  |
| `governance/GOV07c_REMAINING.txt` | 登記前剩餘事項與順延排程（辛節 v2） | 草稿或參考（以 DECISIONS 為準；12-25 起現況改看 GOV07c_COUNTDOWN） | 2bc85eab067d |  |
| `governance/GOV07c_ITEM25_C4D_C4A_OPINION.txt` | OPEN_ITEMS 第 25 項書面意見 r3：C4-D、C4-A 的 k 與 N_FWD 因確認題登記要改的字（C4-D N_FWD 與 D-188 ③ 相反） | 稽核部已核；待總監裁（12-28 例會第 3 項） | d0abb51ccc2b | — |
| `governance/GOVERNANCE_MD_QUOTA_ONCE_DRAFT.txt` | GOVERNANCE.md 新節「確認題名額一次」備稿 r1（第 19 項，併第 29 項） | 草稿（待稽核部審；登記時總監寫入） | e68f755563a8 | — |
| `governance/WORK_QUEUE.md` | 各職位的工作清單（做完自己接下一件、交件直接送稽核部） | **現行**（D-425；D-426 ①：只作清單，不作制度，與治理文件不同時以治理文件為準；常改，雜湊只代表製表當時） | 99a89b214628 | — |
| `governance/WORK_QUEUE_ARCHIVE.md` | 工作佇列移出的已完成項目（每週） | 現行；只增列 | 19f9232720bc | — |
| `governance/AGENT_BRIEF.md` | 接手須知一頁：禁讀路徑、連網、提交、時段、權限 | **現行**（D-426 ②；三處改字已照 D-428 ⑧ 寫入；MIX-05 期間凍結與 fetch 限制依 D-436 ②、D-437 ⑤ 加入） | bc9c0d608b04 | — |
| `governance/WORK_QUEUE_CONFLICT_CHECK.txt` | 佇列規則、接手須知與既有治理文件的衝突檢查 r2（合併成一句位階加三處改字） | 草稿（待總監裁） | a1a8531505c5 | — |
| `governance/GOV07c_RULES_TEXT_DRAFT.txt` | SURGE 現行正式規則逐條文字 v0.3n（第二十節配合登記草稿 v0.4x；D-246～D-448 三批都已併入） | 草稿（v0.3n 稽核部已核；尚未鎖定） | ad268feb4369 | — |
| `governance/GOV07c_COUNTDOWN.txt` | 登記前剩餘事項倒數表 r7（第十三節營收基準檔 01-19 建檔與新日程，D-437 ②；第十二節基準營收檔取版範圍，已裁 D-434；第十一節營收檔名時區問題，已准改 D-429 ①；第九節重查〔12-23〕各項；第十節 H2 結案步驟、1/8 其餘細項、12-28 前各職位要更新的現況） | 草稿或參考（以 DECISIONS 為準） | 3532fee2f7d8 | 接續 GOV07c_REMAINING 甲～戊節 |
| `governance/MIX05_MOUNT_OPINION.txt` | MIX-05 用掛載接延伸檔，登記容不容許：r3：交易日清單規格禁止；營收、處置名單補了 ERRATA 就可以（附擬稿） | 待稽核部核差異；ERRATA 待總監記列才寫入 | 835a3d016b28 | — |
| `governance/TRADING_DAYS_UPDATE_IMPACT.txt` | 正式更新交易日清單原檔對各題的影響、鎖舊雜湊的題怎麼處理（D-440 ③、D-442 ⑦） | r3，已裁（D-445、D-446 ④）；ERRATA 已寫入 | 1c0e2e3b9418 | — |
| `governance/MIX05_NEWVER_CALENDAR_DRAFT.txt` | MIX-05 前推工具新版（改讀另一個日曆檔）的條件部分，9 項逐項（D-445 ③） | r4 草稿，沒有效力；稽核部已核（429cdbb0c）；待總監另記決策列 | e210b707f986 | — |
| `governance/GOV07c_RATE_GAP_OPTIONS.txt` | 確認題利率檔缺口：三個選項、影響大小與方向、擬稿（D-444 ③） | r2，已裁（D-446 ①）；條文已寫入草稿 | b17a34115ddf | — |
| `governance/STEP2_PAUSE_0107_CHECK.txt` | 01-07 早上每日例行第 2 步能不能停一次：逐線核登記條文（D-444 ⑥） | 已裁不停（D-446 ⑤）；留紀錄 | 112dcc4aeeb6 | — |
| `governance/GOV07c_ARCHIVE_OPTION_B.txt` | 確認題封存原檔不進公開倉庫：乙案條文（D-449 ②） | r5，備用稿，加甲案備份條款（D-452、D-453）；r5 稽核部已核（40638280a）；01-12 台北 12:00 倉庫仍公開才寫入 | 63490d7eacc0 | — |
| `governance/GOV07b_SUPPLEMENT.txt` | GOV07b 補件：B2 模擬加註、R3 列哪些格經稽核部重算（D-169 ③） | r2，稽核部已核、結案（312e62b88） | 7589bcb16a46 | — |
| `governance/GOV07c_NFWD_RECHECK.txt` | N_FWD 逐題重核表：650 的出處、帳本序號、對不上的 9 項 | r3，稽核部已核、結案；2026-12-27 補一點，已核 | c8f4fa292b54 | — |
| `governance/C4B_LEDGER_TIMING_NOTE.txt` | C4-B 訊號帳寫入時點查證 r3（登記 4.3 允許第 1 天先寫；r2 更正「未完成」會寫一列；第六節 R-12 停牌揭露欄查證與 D-423 裁定） | 參考（裁定見 D-421～D-423） | 90a0d0a26ccf | — |
| `governance/EVALDATE_20271231_HOLIDAY_TABLE.txt` | 2027-12-31 休市：各題評估日條款對照表 r2 | 參考（裁定見 D-421 ④、D-422 ③④） | a0d0ec47d5c5 | — |
| `governance/VMASK_CLASSIFICATION_NOTE.txt` | V_MASK 計數歸類現況與 D-415 不一致的說明 | 已由 D-417 更正 D-415（V_MASK 屬資料版本）；本檔只供追溯 | 6036c2a4e044 | — |
| `agents/c4b/ERRATA.txt` | C4-B 揭露紀錄（定版檔以外；2027-12-31 休市勘誤；R-12 事前欄偏離揭露 D-423） | **現行**（只追加） | a5b06347b01d | — |
| `governance/GOV07c_AMEND_SPEC.txt` | 補列包規格 | 草稿或參考（以 DECISIONS 為準） | 4b89de425b8c |  |
| `governance/GOV07c_PARAMS.json` | σ*、h₀、h_V 凍結參數 | 草稿或參考（以 DECISIONS 為準） | 0536222b76e3 |  |
| `governance/GOV07c_PENDING_RESOLUTION.txt` | 待定處的擬定案文字 | 草稿或參考（以 DECISIONS 為準） | bdb7d11e9bde |  |
| `governance/GOV07c_OWNER_DISCLOSURE_DRAFT.md` | 明講清單草稿（24 項；第 12 項已定案，稽核部已核；第 24 項 2026-12-27 補一點，已核；第 1、20 項 2026-12-29、30 補，已核） | 草稿或參考（以 DECISIONS 為準） | 714479004307 | — |
| `governance/GOV07c_OWNER_NOTE_TRIALS_20261225.md` | 向產品擁有者說明試驗次數增加、通過機率不變的白話稿 r5（帳尾序 459：6,860、16,138；剩餘估計只涵蓋 SURGE 類） | 草稿（供總監 1/8 前使用；r5 稽核部已核） | fe8bb0e6d79a | 取代 r2 |
| `governance/OWNER_CONFIRM_REPLY_20270106.md` | 交給產品擁有者的確認題回覆頁（甲必答、乙請回覆；附件一＝明講清單 24 項、附件二＝試驗數說明，去掉內部紀錄） | **最終版，稽核部已核；由總監於 01-06 前交**；取代 12-26 交出的 bf0236825c53（D-434 ⑤） | 87e0c70e0417 | 由上列兩檔整成 |

## 八、決策索引 D-360～D-461（只列開頭摘句；全文與裁定以 DECISIONS.md 為準）
| 編號 | 日期 | 開頭摘句 |
|---|---|---|
| D-360 | 2026-12-24 | R2008 乾跑驗收結果（台北 22:05 執行；agents/r2008_redo/K_CHECKS_k1k2.json 23a90cbe2079…、RUN_LOG.jsonl，… |
| D-361 | 2026-12-24 | R2008 K2 不過的查明與裁決（MON_R2008_K2_FAIL.txt，commit 33bd7971）。事實：不符的一日為 2024-09-27，A3-B1-C3-D1 … |
| D-362 | 2026-12-24 | R2008 乾跑驗收重跑通過。K2 比對修改（commit 44ae91ee）經 MON 核過（MON_R2008_K2_FIX.txt，commit 2750f874：通過、無必… |
| D-363 | 2026-12-24 | 產品擁有者於 2026-12-24 晚間指示：「該研究的繼續研究」「所有人員給我開工」「總監我給你權限，不用給我決定，你持續做自動化研究」。總監的理解與適用範圍：① 研究事項（開題… |
| D-364 | 2026-12-24 | 晚間彙整（D-363 授權後）。① R2008 容量檢核乾跑於台北 22:48 正常結束（CODE.sha256 9685ff718c2f…；真引擎 2 格 × 2 條、13 秒、… |
| D-365 | 2026-12-25 | R2008 容量檢核結果與 dev 的執行准許。① 容量檢核於台北 2026-12-24 23:43:04～23:46:53 正式執行一次（233 秒、峰值 1,337MB、未中斷… |
| D-366 | 2026-12-25 | R2008 開發窗主口徑選格結果（台北 2026-12-24 23:52～23:56；CODE.sha256 9685ff718c2f…；series/dev_part_U1.js… |
| D-367 | 2026-12-25 | R2008 開發窗結果的獨立重算（MON_R2008_DEV_VERIFY.txt，commit 6e9e3923）：可採信，凍結「無」是正確結果、非程式錯誤。MON 以引擎重跑 … |
| D-368 | 2026-12-25 | R2008 敏感度結果與 V_MASK 揭露（先於任何保留窗執行記錄；MON_R2008_HOLDOUT_GO.txt，commit 0bc44e7c；DEV_SENS.json … |
| D-369 | 2026-12-25 | R2008 P 段程式的執行准許（只限這一支；凍結「無」，此程式只寫「凍結無、P 段不跑」的紀錄檔，不載入面板、不算任何報酬）。依據：D-366、D-367、D-368；MON_R… |
| D-370 | 2026-12-25 | R2008 保留窗程式的執行准許（只限這一支、只跑一次）。凍結「無」，本次只描述現行格 E0、CUR 與 B-VOL 在保留窗 2018-12-28～2026-10-22 的數字，… |
| D-371 | 2026-12-25 | R2008 P 段與保留窗的執行紀錄（策略研究員；各只跑一次、結束碼 0、輸出先提交後才打開）。① P 段程式：台北 2026-12-25 00:17:26 執行，凍結「無」只寫紀… |
| D-372 | 2026-12-25 | R2008 保留窗結果的獨立核對（MON_R2008_HOLDOUT_VERIFY.txt，commit 39901757）：執行符合放行條件、數字正確、只描述不判定。更正 D-3… |
| D-373 | 2026-12-25 | S-SURV 名單層結果與驗收步驟的執行准許（MON_K3WF_AND_SSURV_COUNTS.txt，commit fe477bc1；lists 五版與 COUNTS.json… |
| D-374 | 2026-12-25 | R2008 滾動推進程式的執行准許（只限這一支、只跑一次）。依據：k3wf 驗收通過（agents/r2008_redo/K_CHECKS_k3wf.json 33df06c4d1… |
| D-375 | 2026-12-25 | 產品擁有者於台北 2026-12-25 00:3x 指示：「你就不要分，你就是 2008-2026 這樣做」——R2008 不要切成開發窗與保留窗，改用整段 2008～2026 來… |
| D-376 | 2026-12-25 | ① R2008 滾動推進結果（台北 00:30 起 340 秒；agents/r2008_redo/WF_RESULTS.json f6cd619b7eaa…、WF_NAVS.cs… |
| D-377 | 2026-12-25 | ① S-SURV 補值版結果（agents/s_surv_bias/RESULTS.json 7d72b0c57b4b…；commit 986702d1、b65dc540、925b… |
| D-378 | 2026-12-25 | 產品擁有者於台北 2026-12-25 凌晨指示：「全員都要給我動工我要看到」「所有成員要互相討論」「你要派工出去持續推進」。總監處置：① 八個職位全數派工（策略研究員：R2008… |
| D-379 | 2026-12-25 | 產品擁有者再次指示（台北 2026-12-25 凌晨）：策略要整段做、不要分兩段給報酬；用量上限到了就等恢復後接回去；總監自行派工。總監處置：① 對產品擁有者的報告改以整段 200… |
| D-380 | 2026-12-25 | ① 產品擁有者指示（台北 2026-12-25 凌晨）：起點用 2008 年；同意要防止過度擬合，「照你們的方法做，用所有的理論、所有的論文，可以去搜尋，都去做檢驗」；持續優化策略… |
| D-381 | 2026-12-25 | ① 台北 01:1x 用量達上限，九位人員（策略研究員、資料組、治理組、獨立複核、交易研究員、N07 研究員、三位一次性人員）工作中斷；01:50 重設後由總監逐一接回（產品擁有者… |
| D-382 | 2026-12-25 | 研究索引與白話總結已更新到 D-381（agents/docs_index/RESEARCH_INDEX.md、RESEARCH_SUMMARY_PLAIN.md，commit 2… |
| D-383 | 2026-12-25 | ① 資料組夜間雜湊核對定稿（agents/data_ops/NIGHT_VERIFY_20261225.md 2c768859a216…，commit ed131484）：17 個… |
| D-384 | 2026-12-25 | 稽核部核對與討論板回應（agents/meetings/2026-12-25/replies/CAP-FULL_mon.md、IND-SSURV_mon.md，commit 589… |
| D-385 | 2026-12-25 | 產業研究員三件交件。① 營收驚奇持續性檢查的事前計畫（agents/industry/2026-12/REV_PERSISTENCE_PLAN.md，commit 9f6ba6d7… |
| D-386 | 2026-12-25 | 方法論文獻回顧完成（agents/methodology/LIT_REVIEW_OVERFITTING_20261225.md，commit 46f80fd5；28 項方法：已做 … |
| D-387 | 2026-12-25 | ① N07b 的 F-CAP 正式掃描已執行（台北 01:57:15～01:58:41，只跑一次；agents/n07b_bear_contra_cap/FCAP_RESULT.j… |
| D-388 | 2026-12-25 | 資料組交件（D-383 五件）。① 雲端保全第一批已上傳（raw/ext_vendor/scratchpad_preserve_20261225/batch1/，commit 58… |
| D-389 | 2026-12-25 | 治理組交件。① 帳本入帳兩列（commit e4c9c41b；入帳前確認無任何 python 程序、F-CAP 已完成）：序 427 CORR-V3-R2008-PATHS，N_u… |
| D-390 | 2026-12-25 | 更正 D-386：方法論研究員起草事前登記時重讀既有研究，發現其文獻回顧有三處判斷錯誤（勘誤檔 agents/methodology/LIT_REVIEW_OVERFITTING_… |
| D-391 | 2026-12-25 | 稽核部五件交件。① R2008 全期版事前登記 v3 與程式回審（MON_R2008_FULL_V3_REVIEW.txt，commit 756a2eaf）：可以定版；先前必改與總… |
| D-392 | 2026-12-25 | 資料組交件。① 雲端保全第二批已上傳（raw/ext_vendor/scratchpad_preserve_20261225/batch2/，commit 1fa0f6da）：上傳… |
| D-393 | 2026-12-25 | ① R2008 全期版已定版（commit 5fd1ed62；PREREG.txt 70b1846c0df01ce0453b7ca8b7b3278e31a737dc7db2234c… |
| D-394 | 2026-12-25 | 雲端保全第一批的事後全檔掃描完成（agents/data_ops/BATCH1_SCAN_20261225.md b716ac0b195c…，commit c67e1b1b；先核 … |
| D-395 | 2026-12-25 | ① R2008 全期版定版確認：稽核部核對定版差異通過（MON_R2008_FULL_CAP_PRECONFIRM.txt，commit 7f6fc0af、b61d9b62；610… |
| D-396 | 2026-12-25 | ① 帳本入帳序 430～434（commit 03150bde）：路徑補計 N04 +10、S-SURV +38、C4-E +14、S154 +50（N_upper 12,619→… |
| D-397 | 2026-12-25 | 稽核部審完 E～I（報告五份，HEAD 1a542b50）。① H1：准許下載政府開放資料平臺目錄檔一次（D-392 ④ 甲）並附稽核部四個條件——下載前寫死「讀哪一個資料集」的規… |
| D-398 | 2026-12-25 | ① R2008 全期容量檢核已執行一次（台北 02:16:35～02:23:19，404 秒，rc 0；agents/r2008_full/CAPCHECK_FULL.json 4… |
| D-399 | 2026-12-25 | R2008 全期版：容量抽核完成與主跑各步的執行准許。① 口徑先定：獨立複核第一階段抽核發現 181 欄以「實買金額」為分子的比例與研究員不同（一律低約 0.4%～0.6%），事前… |
| D-400 | 2026-12-25 | R2008 全期版（產品擁有者指示不切窗、2008-01-02～2026-10-22 整段；D-375）執行與核對結果。① 執行：第 6～9 步依 D-399 ③ 各跑一次（台北 … |
| D-401 | 2026-12-25 | 台北約 03:45 用量達上限，全體工作中斷；06:50 重設後接回。中斷期間本工作階段的機器被換成新的：已推送到遠端的內容全部在（HEAD b8be1600，D-400 為最後一… |
| D-402 | 2026-12-25 | 營收驚奇持續性檢查（只用月營收、不算報酬、不計試驗數）的執行准許，只跑一次。依據：計畫 v3（agents/industry/2026-12/REV_PERSISTENCE_PLA… |
| D-403 | 2026-12-25 | ① 多重測試補充條文「路徑組計數界線」生效：governance/MT_SUPPLEMENT_v3_PATHSET_DRAFT.txt r4（f28c6e90696fd208c97… |
| D-404 | 2026-12-25 | ① 營收驚奇持續性檢查結案（只用月營收、不算報酬、試驗數 +0）。執行：產業研究員依 D-402 正式跑一次（台北 06:57:36～07:00:30；逐月檔 commit f28… |
| D-405 | 2026-12-25 | ① 三題結案列與一列紀錄列已入帳（commit 17ad9b73；帳尾序 447，N 6,818、N_upper 15,419，仍為已知下界；verify 通過；帳本 561f06… |
| D-406 | 2026-12-25 | ① 總監疏失紀錄：台北 12-25 約 07:22 至 19:13 未派新工作，團隊空轉約 12 小時，違反產品擁有者「持續做、不要停」的指示；19:15 重新派工八個職位，並排定… |
| D-407 | 2026-12-25 | ① N04 驗證補記（照稽核部 agents/mon_gov07c/MON_N04_EXEC_RECORD.txt，commit 43bc9d24 所擬文字）：依 PREREG 第… |
| D-408 | 2026-12-25 | ① 更正 D-407 ⑥：1/13 檢核表第 3 項原意為「總監的聯絡方式，以及 1/13 早上由誰通知產品擁有者」，非產品擁有者的聯絡方式。② Model Confidence … |
| D-409 | 2026-12-25 | ① N04 結案入帳：序 448 N04-CLOSE（計入 0；結論不通過；commit 663eb84f），帳尾 N 6,818、N_upper 15,419（已知下界）不變，帳… |
| D-410 | 2026-12-25 | ① 前推監測線每週健康檢查表規格生效：governance/FORWARD_LINES_HEALTH_SPEC.txt r3（sha256 9aa89bf652ae05249ad0… |
| D-411 | 2026-12-25 | 核准把 1/13 處置狀態確認提示換上正式程式 xq_scripts/site/make_guide.py 與 owner_orders.py（修改稿 agents/trading… |
| D-412 | 2026-12-25 | 補記與更正（文件整理員 agents/docs_index/INDEX_ISSUES.md 第 9.4 節，commit 3028dfd3 … |
| D-413 | 2026-12-25 | ① 裁定稽核部與治理組的分歧（稽核部例會書面意見 agents/meetings/2026-12-28/opinions/mon.md，co… |
| D-414 | 2026-12-25 | 現行規則演化線 LONG 七題（LONG-S17、S45、S46、S47、S48、S10、S20）未計試驗數的核定與裁定（稽核部 agent… |
| D-415 | 2026-12-25 | 更正 D-414 ②（一）的明文（稽核部 agents/mon_gov07c/MON_LONG_EVOLUTION_R2_CHECK.txt… |
| D-416 | 2026-12-26 | 前推監測線健康檢查表試填（governance/forward_health/FWD_HEALTH_2026-W52_DRAFT.md，co… |
| D-417 | 2026-12-26 | ① 更正 D-415 的列舉（照稽核部 agents/mon_gov07c/MON_DATA_VERSION_CLASS_AND_NOTE_… |
| D-418 | 2026-12-26 | ① 前推監測線健康檢查表 ISO 2026-W52 的 C4-D 每日抓取為紅燈（稽核部代填，agents/mon_gov07c/MON_F… |
| D-419 | 2026-12-26 | 補記與裁定：① 「到 08:55 處置名單仍未更新時，請產品擁有者送單前自行在券商軟體看名單股票有無處置標示」一句，出自總監 12-26 凌… |
| D-420 | 2026-12-26 | 資料組逐條核對 DECISIONS 排定事項與排程（agents/data_ops/SCHEDULE_AUDIT_D416.md 80e4e… |
| D-421 | 2026-12-26 | ① C4-B 訊號帳寫入時點：准予維持每日例行清單月度步驟 M2 的新寫法「每月第 1 或第 2 個市場交易日到期，第 1 天先寫、未成功則… |
| D-422 | 2026-12-26 | 更正與補充 D-421（稽核部 agents/mon_gov07c/MON_C4B_HALT_AND_MIX05_WINDOW.txt 07… |
| D-423 | 2026-12-26 | C4-B 的 R-12 停牌揭露做法（稽核部建議 agents/mon_gov07c/MON_C4B_HALT_SOURCE.txt a44… |
| D-424 | 2026-12-26 | C4-B 次一交易日停牌補記（M2b，D-423）之稽核與補充（稽核部 agents/mon_gov07c/MON_C4B_HALT_FOL… |
| D-425 | 2026-12-26 | ① 產品擁有者 12-26 下午指示（逐字節錄）：「你現在就是把我們現在該實際驗證的去做好……每一個月要換什麼股票……你都要在網站上說清楚、… |
| D-426 | 2026-12-26 | ① 產品擁有者（12-26 下午）：「固定制度不用……變成一個自動化工作流程」……D-425 的 WORK_QUEUE.md 只作工作清單，不作制度… |
| D-427 | 2026-12-26 | 依稽核部六件核對裁定：C4-B 工具可用；監控員驗算另跑從嚴計入 N_upper；LONG 四題 N_upper +82 准入帳… |
| D-428 | 2026-12-26 | 1/12 晚換股前提（重算相符、名單核對相同、KY 示警 0；23:30 上限）、出名單 22:06、營收截止台北 22:00、找不到正式名單要停、12-28 必決四件… |
| D-429 | 2026-12-26 | 准改確認題營收程式的時區錯誤（只改程式，不改登記文字）；稽核部全面檢查讀首見檔名的程式；產品擁有者一頁交付… |
| D-430 | 2026-12-26 | 產品擁有者帳戶檔與 guide*.json 移出公開版控，備份在網站私人資料庫… |
| D-431 | 2026-12-26 | 資料組 1/12 指令表與演練（commit fca9e861、bfd694f3 等）裁定：① 2026-12 名單照指令表於沙盒重出，與正… |
| D-432 | 2026-12-26 | 稽核部第二次掃描（目前版控中其餘帳戶相關內容）處理：28 個舊工程檔移出版控並列入 .gitignore（原路徑檔案保留），另 2 檔（一份… |
| D-433 | 2026-12-26 | 資料組週一準備與 MIX-05 缺件之裁定（commit 91052373、b47fc925）：① 官方抓檔提交範圍：C4-D 處置名單（0… |
| D-434 | 2026-12-26 | 確認題營收基準檔（倒數表 r6 第十二節，8faed6ad2622）裁定，均在登記前、尚無前推資料：① 2026-12 以前各月營收於建基準… |
| D-435 | 2026-12-26 | 稽核部複查 D-432（改用不受中文字元影響的掃描，11,162 個文字檔）：仍有寫明帳戶本金之處。處理：4 檔各遮去本金數字（含本檔一列，… |
| D-436 | 2026-12-26 | MIX-05 首判（12-31）與 1/6 名單之前置（稽核部 agents/mon_gov07c/MON_MIX05_INPUT_PATH… |
| D-437 | 2026-12-26 | 資料組交件裁定（commit 400b8d5c 止）：① 其所請第 1～4 點已裁於 D-436。② 確認題營收基準檔建檔日原則採 2027… |
| D-438 | 2026-12-26 | ① 重鎖確認題第一層程式 agents/gov07_confirm/fwd_revenue.py：9be8bbb83b5039e89e4e8… |
| D-439 | 2026-12-26 | ① 准稽核部只讀 FORWARD_SPEC_v5、FORWARD_SPEC_v6 兩份規格文字檔（規則條文，不是前推紀錄… |
| D-440 | 2026-12-26 | ① MIX-05 交易日清單不得用掛載（稽核部 agents/mon_gov07c/MON_MIX05_SPEC_CHE… |
| D-441 | 2026-12-26 | 確認題上線前演練（資料組 agents/data_ops/rev_base/TRIAL_LOG.md，commit bf… |
| D-442 | 2026-12-26 | 修正 D-441 ①（稽核部依前提未成立而停下，處置正確；agents/mon_gov07c/MON_REV_BASE_… |
| D-443 | 2026-12-26 | ① C4-A 期限：若例會與產品擁有者決定繼續，採較嚴之 D-155 ⑥（2027-01-29 缺項不齊即結案、不展延）… |
| D-444 | 2026-12-26 | ① 確認題利率缺口（資料組 TRIAL_LOG.md；總監自行讀檔確認）：央行 A13Rate.csv 中臺灣銀行、合庫… |
| D-445 | 2026-12-26 | 依稽核部 MON_TRADING_DAYS_UPDATE.txt（30cc46ceaf3c）、MON_RATE_GAP.… |
| D-446 | 2026-12-26 | 依治理組 GOV07c_RATE_GAP_OPTIONS.txt（03e1f2f63aab）與稽核部 MON_RATE_… |
| D-447 | 2026-12-26 | 每月實際驗證成績單（規格 agents/trading/fill_cost/SCORECARD_SPEC.md；稽核部 MON_SCOREC… |
| D-448 | 2026-12-26 | T11 時段提前：D-442 ① 原定 12-27 台北 09:00 後，改為 12-26 台北 20:20 至 21:15 之間由稽核部跑… |
| D-449 | 2026-12-26 | ① T11 通過（稽核部 MON_T11_RESULT.txt，commit 5f4f4bd1e）：至 2026-10-22 逐日淨值 2,… |
| D-450 | 2026-12-26 | 確認題乙案條文 GOV07c_ARCHIVE_OPTION_B.txt r2 之 B3 (丙) 末句「逾時補齊的也要記錄，由 MON 核，不… |
| D-451 | 2026-12-26 | 確認題三支程式重鎖（更新 D-258 所列值；依 D-446 ②、D-448；稽核部 MON_RATE_LAND_CHECK.txt 第十節… |
| D-452 | 2026-12-26 | 確認題封存原檔之存放（資料組 agents/data_ops/fwd_backup/PLAN.md，commit c8ae2552b；以稽核… |
| D-453 | 2026-12-26 | ① 准資料組於稽核部核完後，刪除月包補測另留的 3 個測試附件，連同 D-452 ③ 的 4 個，共 7 個，只刪自己上傳並列於 UPLOA… |
| D-454 | 2026-12-26 | N_FWD 計數裁定（依治理組 GOV07c_NFWD_RECHECK.txt 與稽核部 MON_GOV07B_NFWD_CHECK.txt）：650 改 652… |
| D-455 | 2026-12-26 | C4-D 候選稿 8.6(c) 准改一句：「截止日之後的第一個原定評估日」改為「截止日當日或之後的第一個原定評估日」… |
| D-456 | 2026-12-26 | 回測成本揭露（依 agents/trading/fill_cost/COST_ASSUMPTION_REVIEW.m… |
| D-457 | 2026-12-26 | ① rate_convert.py（f43b7599f81a）與其測試（5d1543ff5e9a）列入確認題第二層雜… |
| D-458 | 2026-12-27 | MIX-05 新版（改讀另一個日曆檔；草稿 governance/MIX05_NEWVER_CALENDAR_DRA… |
| D-459 | 2026-12-27 | 警戒線重驗登記草稿之三點（agents/long_s27b_alerts/OPEN_POINTS.txt，commi… |
| D-460 | 2026-12-27 | 依稽核部 MON_MIX05_NEWVER_CALENDAR_CHECK.txt、MON_S27B_CODE_CHE… |
| D-461 | 2026-12-27 | ① MIX-05：依黑箱測試（commit 9d3f257ef、ab8a20234），v7 遇前月留白會照寫當月、不… |

## 九、2027-01-13 換股文件（下單步驟的依據，不是治理規則；列在這裡方便找）
| 檔案 | 用途 | 現行狀態 | sha256 前 12 碼 | 取代／被取代 |
|---|---|---|---|---|
| `agents/trading/2027-01/STEPS_2027-01-13.md` | 換股步驟定稿第二版 | **現行**（D-297；須連同 ERRATA_r2 讀） | 332480fb41ca | — |
| `agents/trading/2027-01/STEPS_2027-01-13.ERRATA_r2.md` | 上檔勘誤：處置提醒看兩次 | **現行** | 9b9d8c050f37 | 取代 ERRATA.md |
| `agents/trading/2027-01/REBALANCE_0113_CHECKLIST_r3f.md` | 1/12～1/13 流程（交表四個條件，D-487；08:10 起的安排，D-486） | **現行**（稽核部已核 65ea348f9b04，a8d5ba3ed；12-28 照 D-493 改，稽核部已核 b8db42b29，12-30 沒切換就還原 ⑥；⑦ 代理人與 D-500 稽核部已核） | 4018a2c3a027 | 取代 r3e |
| `agents/trading/2027-01/REBALANCE_0113_CHECKLIST_r3e.md` | 1/12～1/13 流程 | 舊版，只供追溯 | 00cfc38feb08 | 取代 r3d |
| `agents/trading/2027-01/FUNDING_PRIORITY_FOR_OWNER_r4.md` | 錢不夠時的兩題選項 | 已交產品擁有者，待回覆（1/8） | 25b9d0155825 | 取代 r3 |
| `agents/trading/2027-01/OWNER_ONE_PAGE_0113.md` | 產品擁有者一頁 | **現行**（12-28 依 D-486、D-487 改，稽核部已核） | a9ea0e073a62 | — |
| `agents/trading/2027-01/REHEARSAL_0107.md` | 1/7 整體演練腳本與分工 | **現行**（12-28 依 D-486、D-487 改，再照 D-491 改；稽核部已核 b5404db889f5，a8d5ba3ed；r5 照 D-493 改，稽核部已核 b8db42b29；r6、r7 稽核部已核） | 074656103af7 | — |

## 七、怎麼用這份索引
- 要計試驗數：讀 MT_SPEC v1.3 第 2.7 節 → MT_SUPPLEMENT_v3 戊節 → 帳本前例（用 gov03_registry.tail() 讀帳尾）。
- 要入帳：照 GOV03_OPS_NOTE.txt；提交用 `git commit --only -m … -- <路徑>`（D-349）。
- 要選驗證窗或寫新題：查 VALIDATION_WINDOW_LOG.md，並引用它當時的雜湊（MT_SUPPLEMENT 甲.2 (c)）。
- 要引用資料：查第五節的帳本序號，並連同全部 ERRATA 引用（丙.5）。
- 本索引之後新增或取代的檔，由治理組在入帳或定稿時同步更新本檔（只增列、標註取代）。
