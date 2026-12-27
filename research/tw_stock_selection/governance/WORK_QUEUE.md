# 公司工作佇列（總監，2026-12-26 起；產品擁有者指示「變成一個公司的體制」，不必一句一句交代）

## 運作規則
**本檔只是工作清單（D-426 ①）。** 與 GOVERNANCE.md、ORG.md、MT_SUPPLEMENT、DECISIONS 或已鎖定程式的核准程序不同時，以那些為準：題目定案另須兩個非提案職位的書面意見（其中一個是稽核部）；已鎖定或已核准的程式，修錯也要走原核准程序；會產生新報酬序列的，不論自認計不計，先寫事前登記、由治理組核試驗數；帳本凍結期間不入帳。（D-428 ⑧）
1. 每個職位做完手上的事，**自己接自己佇列的下一件**，不等總監派工。佇列剩不到兩件時，自己提新的，寫進佇列並註明理由。
2. 交件流程固定：做完 → 提交推送 → 直接通知稽核部核 → 稽核部通過才算完成。會用到報酬數字的結論，再加獨立複核重算。
3. 優先順序：**A 每月實際換股與網站說清楚 ＞ B 實際驗證（前推各線、成交對帳、確認題）＞ C 研究**。A、B 有事時先做 A、B。
4. 自己可以決定：文件、資料整理、程式修錯、不新增試驗數的分析、開題前的檢索與事前登記草稿。
5. 要總監記決策列才能動：已定版前推線的例行步驟（D-421 ②）、入帳、跑新的回測（要先有事前登記與稽核）、網站主頁面。
6. 只有產品擁有者能決定：選股、進出場、資金配置規則；下單步驟；動用資金；新的對外資料來源；對外分享（D-413）。沒回覆不算同意。
7. 既有界線全部照舊：只用公開資料、不下真單、禁讀路徑、倉庫公開期間不新增第三方副本、被擋就停不繞、一次只跑一支重程式、提交只用 --only 帶路徑、不 merge。
8. 沒有值得做的新回測就照實寫「沒有」，不為了看起來在忙而增加試驗數。
9. 總監每 2 小時巡檢：看佇列有沒有人停住、交件有沒有人核、有沒有要問產品擁有者的事。

## 佇列（做完打勾並寫 commit；自己往下加）

### 資料組
- [x] A 每日例行第 2～11 步（12-26 補跑；72a8f5bc），之後每天照清單
- [x] B C4-B 央行初值補抓（D-420 ①）——6d300535
- [x] B daily_check v2 試跑與換上——f12cb7ac，已送稽核部
- [x] A 1/12 晚上內部指令表與演練（含封存重產）——agents/data_ops/RUNBOOK_2027-01-12.md；稽核部必改 3 處已改
- [x] A 1/6 前：換上營收截止與下單表名單核對兩份修改稿（agents/data_ops/draft_cutoff_owner_20261226/）——12-26 已換上，測試全過
- [ ] A 1/4～1/8：把除權息封存補到當天（指令表「事前」一節）
- [ ] B 前推健康表第一張 — governance/forward_health/FWD_HEALTH_2026-W52.md 已填，只剩 12-27（12-28 早上補）
- [x] A 12-28 早上四件事的準備 — agents/data_ops/READY_20261228.md（提交規則要總監定）
- [x] B 6467 泰合一頁（確認題 H2 步驟 1）— agents/data_ops/H2_6467_20261226.md，稽核部已核（agents/mon_gov07c/MON_TZ_FIX_CHECK.txt 第四節）
- [ ] A MIX-05 四樣延伸檔（面板、處置名單、0050 含息、營收）— agents/data_ops/mix05_rev/；試作全過，正式版 12/31 收盤後做，1/5 前送稽核部；1/6 凍結期要停的例行已列在 READY_MIX05_1231_0106.md，稽核部已核（agents/mon_gov07c/MON_DATA_OPS_R2.txt）；1/7 不停例行、照常跑，日後需要時另裁（D-446 ⑤）
- [x] A 確認題進入點候選版交件單（12-30 前）— agents/data_ops/GOV07_CANDIDATE_20261226.md
- [x] A 確認題營收基準檔產生程式與測試 — agents/data_ops/rev_base/；稽核部必改 1 處已改（72876cad89bf，20 過），稽核部通過（dd5024bda）；RUNBOOK_FORWARD 第一節補「每月封利率」，等利率條文定案一起改
- [ ] A 確認題登記前演練（01-12 前）：建檔、組包已走通；T11 由稽核部跑（D-441）；每日封存、營收快照、利率封包合成資料已連走完，稽核部通過；利率部分的不得登記限制已解除（D-451，稽核部 7355de7df），真實利率檔封包演練照做
- [x] A 確認題利率改用土地銀行、缺月從嚴：改三支鎖定程式、補測試、送稽核部重鎖（D-446 ②；目標 01-08，最晚 01-15）。修改稿與測試已備在 agents/data_ops/gov07_rate_land/，送稽核部核；T11（12-27 早上）跑完、核過才套用；舊版雜湊在 agents/data_ops/rev_base/GOV07_BEFORE_D446.sha256；**已套用、七套全過（e2e82ddb0）、稽核部已重鎖（5cec515cb）**
- [x] A 確認題封存原檔的私人備份（D-449 ②③、D-452、D-453）— agents/data_ops/fwd_backup/PLAN.md：稽核部已核過（d686a79a7），已生效；測試附件已刪。休市補記、判定第一次產生的當天，備份後要還原並核鏈一次
- [ ] B 成績單 3 個缺口寫程式（D-447 ③；規格 agents/trading/fill_cost/SCORECARD_SPEC.md r2）：先和策略研究員對過；排在利率程式重鎖與 1/12 換股準備之後；正式結論那一段不動、既有 14 項測試照過；先送稽核部核、總監准才換上
- [ ] A 央行利率檔 12-29、01-11 各抓一次，抓完回報（D-444 ②）— agents/data_ops/READY_CBC_RATE.md；登記前檢查清單 PRE_REG_CHECK.md — agents/data_ops/rev_base/TRIAL_LOG.md
- [ ] A 01-19 台北 22:00 後正式建營收基準檔（D-437 ②）
- [x] B 確認題稽核前缺件：逐行對照表現行行號（01-08）、基準輸入包試建與利率封包演練（01-12） — agents/data_ops/rev_base/PRE_AUDIT_FILL_20261226.md：三件走通，稽核部已核過（024fb250a）；正式利率包仍缺土地銀行 2026-12 的值
- [x] B 確認題營收程式時區更正（D-429 ①）— agents/gov07_confirm/TZ_FIX_20261226.md，稽核部已核（agents/mon_gov07c/MON_TZ_FIX_CHECK.txt，a5fcb3e4d）；已重鎖（D-438）
- [ ] B 每月成績單程式的 3 個缺口（D-447 ③）：照 agents/trading/fill_cost/SCORECARD_SPEC.md r2 第三節改 fill_ratio_export.py（自讀官方日 K 補並核對開盤價；加算 C、D、E 與金額加權；多讀 exec_log.csv 算沒成交與部分成交），不改 owner_fills.py、不動正式結論那一段。規格差異稽核部已核過（468652ec3），開始前先和策略研究員對過；排在利率程式重鎖與 1/12 換股準備之後，1/13 前沒完成不影響紀錄；寫完送稽核部，總監准許才換上
- [ ] B MIX-05 新版日曆草稿兩題（D-458 ②；01-29 前回答，不為此連網）：參考摘要要不要重建；臨時休市的官方公告怎麼取得、存哪裡（被擋即停、不繞）— governance/MIX05_NEWVER_CALENDAR_DRAFT.txt 第四節
- [ ] B MIX-05 新版日曆的程式（D-458 ①；目標 02-05，趕不上順延一個月）：稽核部核過條件草稿後才開始，排在換股與確認題登記之後；寫完送稽核部
- [ ] C make_list.py 說明文字的截止例子（1/13 後改）

### 交易研究員
- [x] A 1/13 換股：1/7 整體演練的腳本與分工表 — agents/trading/2027-01/REHEARSAL_0107.md，已核
- [ ] A 1/7 演練當天代替產品擁有者走一遍；1/6 前對一次資料組 RUNBOOK 與腳本
- [x] B 每月實際驗證成績單：成交價對開盤價的差、零股對整股的差、滑價與回測假設的比較（欄位與算法；不讀帳戶內容）— 規格 agents/trading/fill_cost/SCORECARD_SPEC.md eebfc9609，已核（稽核部 468652ec3）；3 個缺口已排進資料組（D-447）
- [x] C 回測成本假設（零股每邊 0.3% 加半檔）是否過寬或過嚴：用公開資料能查到什麼 — agents/trading/fill_cost/COST_ASSUMPTION_REVIEW.md r2，結論不改成本規則（沒有實測可換）；已核（稽核部 024fb250a）

### 策略研究員
- [x] B SURGE 上線後的每月檢核：哪些數字連續幾個月偏離到什麼程度算異常（對照 S27、S158，不重複；不讀前推淨值，只寫規格）——agents/strategy_monthly_check/MONTHLY_CHECK_SPEC.md，commit 31b82930，已送稽核部
- [x] C 「部分 0050 改放定存」給產品擁有者的決定材料：只用 LONG-S38 既有結果，不新增試驗——agents/docs_index/PARTIAL_0050_TO_DEPOSIT_PLAIN.md，commit 31b82930，已送稽核部
- [x] C 新方向（2026 第 52 週）：沒有——agents/strategy_monthly_check/NEW_DIRECTION_2026W52.md，commit 31b82930
- [x] A 「一個月只選到一檔正常嗎」白話頁與每月檢核 X6 缺的數：agents/docs_index/FEW_PICKS_PLAIN.md — 82bf1594，稽核部已核（MON_FEW_PICKS_R3_CHECK.txt）
- [x] A MIX-05 v6 登錄與驗收測試模式演練 — agents/data_ops/mix05_rev/REHEARSAL_V6.md，12e390ce，稽核部已核（MON_MIX05_REHEARSAL_V6.txt）
- [x] B 12-28 例會說明：C4-A 結案、N07b 四件 — agents/meetings/2026-12-28/opinions/strategy_C4A_N07B_brief.md
- [ ] B 每月檢核 X1～X8 第一次照表執行（1/12～1/13 換股時；X1 由獨立複核做）
- [ ] C 新方向：每週最多一題，先檢索、先寫事前登記（下一次 2027 第 1 週）
- [x] C RESEARCH_QUESTIONS_PLAIN.md — b6a9d288，稽核部已核（D-426）
- [ ] B 警戒線用 2008 年起資料重驗誤報率（D-443 ③）：登記草稿 r3、程式、測試稽核部全部核過；登記已定版（PREREG.txt fb46dd602424，D-461 ③，稽核部已核；此檔不得再改字）；未執行；試驗數治理組已核 +0 — agents/long_s27b_alerts/PREREG_DRAFT.txt；門檻不動；執行排在確認題登記完成、帳本解凍之後（D-445 ④），另記決策列（理由：白話第 4 題，LONG-S27 寫明沒重算）
- [x] B owner_fills.py 與 P5 新欄位換上 — 已由資料組完成（d1b8f8f14，D-443 ②）
- [ ] B 1/13 後第一次用真實成交算成本：由資料組執行程式；我的報告只寫紀錄完不完整，不寫帳戶數字；成本數字只放網站給產品擁有者（D-443 ②）— agents/strategy_monthly_check/QUEUE_TOPICS_202701.md 甲（理由：白話第 1 題）
- [x] C 白話第 5 題補一句「規則有效也約 27% 會被誤停，走完 10 年合計 42.3%」（S69 已有，不算新數字），第 4 題時程一併更新 — 稽核部已核（094899b01c03） — agents/docs_index/RESEARCH_QUESTIONS_PLAIN.md
- [x] A C4-D 候選稿試驗數字依 D-454 更新（v2.8.1；9.6 不動）、C4-A 草稿檔頭加註 — agents/c4d/PREREG_v2.8.1_CANDIDATE.txt，稽核部重算全部相符（MON_C4D_V281_CHECK.txt）
- [ ] A C4-D 9.6 與中心欄口徑（652 或約 2,941）：等 12-28 例會第 3 項裁定後改；同一版一併：刪 9.6「C4-A 登記後依順序累加」（免得 22 加兩次）、「待稽核部核」與狀態段更新、8.6(c)「截止日之後」改「截止日當日或之後」（稽核部建議，屬條文改動，須總監同意）

### 產業研究員
- [x] A 名單股票說明卡範本（6614）與做法一頁 — 4e6577143，agents/industry/stock_cards/，稽核部已核；是否上網站由總監決定
- [ ] A 1/12 正式名單宣布後，照 agents/industry/stock_cards/README.md 填買進名單的說明卡（不影響選股）
- [x] C 新假說檢索：空頭與盤整時期有沒有用公開免費資料、還沒試過的來源 — 結論：目前沒有值得開題的；4e6577143，agents/industry/NEW_SOURCES_202612.md，稽核部已核
- [x] B 2027 第 1 週新題目檢索（整張才做得到的做法、不靠月營收的訊號）— 99bd04769，agents/industry/NEW_HYPOTHESES_2027W1.md，稽核部已核；新股競價拍賣等產品擁有者決定新來源，集保大戶一題擱置

### 獨立複核研究員
- [x] A 獨立重算 2026-12 名單（賣出四檔、買進一檔的理由與名次）— 085e212a，稽核部已核、通過（agents/mon_gov07c/MON_MONTHLY_RECALC_REVIEW.txt，c8f1fb31b）
- [x] B 1/12 名單的獨立重算程式先備好 — 1/12 正式用 agents/indep_verify/monthly_list/recalc_list.py（d314be70fd40，599742d1），不用 live_list 那支；稽核部已核、改後差異通過（agents/mon_gov07c/MON_MONTHLY_RECALC_REVIEW.txt 末段，76afd3f26）
- [x] C 抽查帳本 LONG 其他題的未計試驗數 — b62ce2ce；稽核部已核、核定 N_upper +82（agents/mon_gov07c/MON_LONG_OTHERS_TRIALS.txt，8753d6c23），已入帳序 456～459

### 稽核部
- [x] A 網站「每個月換什麼股票」一節的內容核對 — 第 20 版通過，agents/mon_gov07c/MON_OWNER_PAGES_R2_CHECK.txt；1/7 演練時實際看一次畫面
- [ ] A 1/13 檢核表 MON_0113_READINESS 逐項推進
- [x] B C4-B 工具 --dry 核對 — 通過，agents/mon_gov07c/MON_C4B_DRY_CHECK.txt
- [x] B 成交成本紀錄草稿（必改 1 處）、daily_check v2（可換上）、LONG 四題未計試驗數（核定 N_upper +82）
- [x] B 成交成本判定規則改後的差異 — 通過，agents/mon_gov07c/MON_FILL_COST_REVIEW.txt 末段（c8f1fb31b）
- [x] A 名單重算（085e212a）與 1/12 重算程式 — 通過，agents/mon_gov07c/MON_MONTHLY_RECALC_REVIEW.txt（c8f1fb31b、76afd3f26）

### 治理組
- [ ] B 確認題 1/22 登記倒數表逐項追（最早的硬條件 1/8）— r4 第十節稽核部已核；r5 新增第十一節（營收檔名時區，要總監裁）；下一步：規則文字檔營收一節 01-05、明講清單數字換最新帳尾於 01-06 前
- [x] B 治理文件索引、12-28 會議彙整補到 D-426；佇列與接手須知的衝突檢查 r2 — 已採用並改字（D-428 ⑧）
- [x] A LONG 四題更正列（D-427 ③，N_upper +82）— 已入帳序 456～459，a5b6a261；帳尾 N 6,860、N_upper 16,138，稽核部已核
- [x] A 帳尾改序 459：登記草稿 v0.4s、明講清單第 24 項、試驗數說明稿 r4 — 已核，必改已改
- [x] A 交產品擁有者的「請您明確回覆」：governance/OWNER_CONFIRM_REPLY_20270106.md 最終版 87e0c70e0417 — 稽核部已核，總監已交，等產品擁有者回覆
- [x] B 規則文字檔 v0.3f 營收一節 — 已核，必改已改；時區改好前不鎖
- [x] A 基準營收檔取版範圍（倒數表第十二節）— 已裁、文字已定案（D-434、D-437、D-438）
- [x] B 12-28 會議彙整更新到 D-437、稽核部必改 5 處已改；議程必決改三件 — 已核
- [x] A MIX-05 用掛載接延伸檔容不容許（D-436 ③）— governance/MIX05_MOUNT_OPINION.txt：r3：交易日清單不得掛載、等待（D-440 ①②）；營收與處置名單規格不禁止，ERRATA 擬稿稽核部已核；1 月名單不執行（D-446 ⑤），擬稿留存，日後要用時總監另記列才寫入
- [x] A 正式更新交易日清單原檔，鎖舊雜湊的各題怎麼辦（D-440 ③、D-442 ⑦）— governance/TRADING_DAYS_UPDATE_IMPACT.txt r3：原檔不動已裁（D-445 ①）；第八節寫記缺後能照登記繼續、新版 9 項條件、判斷列留白已裁；換版條件 L1 已寫入 agents/mix05/ERRATA.txt（D-446 ④，稽核部已核）
- [x] A 確認題利率檔缺口：登記前改條文的選項（D-444 ③，12-31 前）— governance/GOV07c_RATE_GAP_OPTIONS.txt r2：已裁土地銀行、缺月從嚴（D-446 ①）；條文已寫入登記草稿 v0.4x、規則文字檔 v0.3j（稽核部已核）；請示文件不用改；程式清單已交資料組（目標 01-08，最晚 01-15）
- [x] A 三支利率程式重鎖後，更換登記草稿 1.4 表的雜湊並送稽核部（D-446 ②；最晚 01-15）— 登記草稿 v0.4y、AMEND 規格 v0.5e，稽核部已核（bb1c279a0）；RUNBOOK_FORWARD 的利率雜湊稽核部已核（7355de7df）；該檔定版 ccb0e0760cfe 已寫進登記草稿 v0.4z，稽核部已核（85ffcfc2b）
- [ ] B MIX-05 新版規格（改讀另一個日曆檔）：協助策略研究員起草，9 項條件見 governance/TRADING_DAYS_UPDATE_IMPACT.txt 第八節（建議 02-05 前）；條件部分草稿 r3：governance/MIX05_NEWVER_CALENDAR_DRAFT.txt，稽核部已核；規格全文與程式待總監指定寫程式的人
- [x] A 01-07 早上能不能停跑每日例行第 2 步：核登記條文（D-444 ⑥）— governance/STEP2_PAUSE_0107_CHECK.txt 已裁不停、例行照常（D-446 ⑤）
- [x] B 核警戒線重驗草稿的試驗數：+0，附 4 條件，已寫進草稿 r2（321d8347c）
- [x] A 登記前清單加除權息表雙簽（D-441 ②）— 登記草稿 v0.4v 17.19 第 9 點；已核
- [x] A 營收基準檔 01-19 建檔的登記草稿改字（倒數表第十三節）— 併入 v0.4u，已核
- [x] A 時區重鎖後的文字更新（D-438 ①）— 登記草稿 v0.4u、規則文字檔 v0.3h、RUNBOOK_FORWARD；已核
- [x] B 規則文字檔其餘 D-246 以後條文（01-15 前）— 三批都已寫（v0.3k 1a4547158、v0.3l ae784fef7、v0.3m 篩查對照）；稽核部必改 1 處已改成 v0.3n，稽核部已核（909a7f5e0）
- [x] A 封存原檔不進公開倉庫的乙案條文（D-449 ②，01-08 前）— governance/GOV07c_ARCHIVE_OPTION_B.txt r2 稽核部已核（9d0128778）、D-450 照准；r3 加備份紀錄、r4 填備份位置與甲案備份條款（D-452）；r5 稽核部已核（40638280a）、備份方案已核並生效（d686a79a7）；01-12 12:00 倉庫仍公開才寫入登記草稿與 20.17
- [x] A GOV07b 補件（OPEN_ITEMS 第 23 項）— governance/GOV07b_SUPPLEMENT.txt r2，稽核部已核、結案（312e62b88）
- [x] A N_FWD 逐題重核 — governance/GOV07c_NFWD_RECHECK.txt r3、登記草稿 v0.4z2 的 7.1 (d)、第 25 項意見 r3，D-454 已裁（650 改 652），數字稽核部已核；稽核部已核（MON_GOV07B_NFWD_CHECK.txt 第七節），71cc5773f
- [ ] C 舊題未計試驗數盤點（登記後入帳）
- [ ] 每週把本檔已完成的項目歸檔

### 文件整理員
- [x] A 把 1/12～1/13 產品擁有者要做的事濃縮成一頁（以 r3e 為準）— 改由交易研究員交：agents/trading/2027-01/OWNER_ONE_PAGE_0113.md，已核
- [ ] 索引與白話總結每三天更新一次
