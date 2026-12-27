# 工作佇列歸檔（governance/WORK_QUEUE.md 移出的已完成項目）

治理組每週移一次。原文照搬、不改字；「待核」等字樣以當時為準。規則與未完成項目看 WORK_QUEUE.md。

## 2026-12-27 歸檔（58 件）

歸檔前查過：各件都有稽核部核過、總監裁定或已入帳的紀錄；第一批 56 件，當天再補 2 件（C4-B 央行初值補抓、owner_fills 換上；出處由稽核部查到）。
歸檔後仍要追的 1 件：OWNER_CONFIRM_REPLY_20270106.md 等產品擁有者回覆，已另列在 WORK_QUEUE.md 治理組。
佇列文字沒寫到、另外查到的核對出處：
- 每月檢核規格、部分 0050 改放定存：MON_OWNER_PAGES_R2_CHECK.txt；本週新方向：MON_QUEUE_STRATEGY_BATCH1.txt。
- daily_check v2、1/12 指令表：MON_RUNBOOK_0112_CHECK.txt、MON_DATA_BATCH_1226.txt；營收截止與下單表：MON_DATA_BATCH_1226.txt。
- 確認題進入點候選版：MON_CANDIDATE_PREREVIEW.txt；12-28 例會說明：MON_S27B_PREREG_CHECK.txt、MON_STRATEGY_BRIEF_TOPICS_CHECK.txt。
- C4-B 央行初值補抓：MON_C4B_DRY_CHECK.txt；owner_fills 與 P5 換上：MON_RUNBOOK_0112_CHECK.txt（第 50 行）。以上都在 agents/mon_gov07c/。

### 資料組
- [x] B C4-B 央行初值補抓（D-420 ①）——6d300535
- [x] A 每日例行第 2～11 步（12-26 補跑；72a8f5bc），之後每天照清單
- [x] B daily_check v2 試跑與換上——f12cb7ac，已送稽核部
- [x] A 1/12 晚上內部指令表與演練（含封存重產）——agents/data_ops/RUNBOOK_2027-01-12.md；稽核部必改 3 處已改
- [x] A 1/6 前：換上營收截止與下單表名單核對兩份修改稿（agents/data_ops/draft_cutoff_owner_20261226/）——12-26 已換上，測試全過
- [x] A 12-28 早上四件事的準備 — agents/data_ops/READY_20261228.md（提交規則要總監定）
- [x] B 6467 泰合一頁（確認題 H2 步驟 1）— agents/data_ops/H2_6467_20261226.md，稽核部已核（agents/mon_gov07c/MON_TZ_FIX_CHECK.txt 第四節）
- [x] A 確認題進入點候選版交件單（12-30 前）— agents/data_ops/GOV07_CANDIDATE_20261226.md
- [x] A 確認題營收基準檔產生程式與測試 — agents/data_ops/rev_base/；稽核部必改 1 處已改（72876cad89bf，20 過），稽核部通過（dd5024bda）；RUNBOOK_FORWARD 第一節補「每月封利率」，等利率條文定案一起改
- [x] A 確認題利率改用土地銀行、缺月從嚴：改三支鎖定程式、補測試、送稽核部重鎖（D-446 ②；目標 01-08，最晚 01-15）。修改稿與測試已備在 agents/data_ops/gov07_rate_land/，送稽核部核；T11（12-27 早上）跑完、核過才套用；舊版雜湊在 agents/data_ops/rev_base/GOV07_BEFORE_D446.sha256；**已套用、七套全過（e2e82ddb0）、稽核部已重鎖（5cec515cb）**
- [x] A 確認題封存原檔的私人備份（D-449 ②③、D-452、D-453）— agents/data_ops/fwd_backup/PLAN.md：稽核部已核過（d686a79a7），已生效；測試附件已刪。休市補記、判定第一次產生的當天，備份後要還原並核鏈一次
- [x] B 確認題稽核前缺件：逐行對照表現行行號（01-08）、基準輸入包試建與利率封包演練（01-12） — agents/data_ops/rev_base/PRE_AUDIT_FILL_20261226.md：三件走通，稽核部已核過（024fb250a）；正式利率包仍缺土地銀行 2026-12 的值
- [x] B 確認題營收程式時區更正（D-429 ①）— agents/gov07_confirm/TZ_FIX_20261226.md，稽核部已核（agents/mon_gov07c/MON_TZ_FIX_CHECK.txt，a5fcb3e4d）；已重鎖（D-438）

### 交易研究員
- [x] A 1/13 換股：1/7 整體演練的腳本與分工表 — agents/trading/2027-01/REHEARSAL_0107.md，已核
- [x] B 每月實際驗證成績單：成交價對開盤價的差、零股對整股的差、滑價與回測假設的比較（欄位與算法；不讀帳戶內容）— 規格 agents/trading/fill_cost/SCORECARD_SPEC.md eebfc9609，已核（稽核部 468652ec3）；3 個缺口已排進資料組（D-447）
- [x] C 回測成本假設（零股每邊 0.3% 加半檔）是否過寬或過嚴：用公開資料能查到什麼 — agents/trading/fill_cost/COST_ASSUMPTION_REVIEW.md r2，結論不改成本規則（沒有實測可換）；已核（稽核部 024fb250a）

### 策略研究員
- [x] B owner_fills.py 與 P5 新欄位換上 — 已由資料組完成（d1b8f8f14，D-443 ②）
- [x] B SURGE 上線後的每月檢核：哪些數字連續幾個月偏離到什麼程度算異常（對照 S27、S158，不重複；不讀前推淨值，只寫規格）——agents/strategy_monthly_check/MONTHLY_CHECK_SPEC.md，commit 31b82930，已送稽核部
- [x] C 「部分 0050 改放定存」給產品擁有者的決定材料：只用 LONG-S38 既有結果，不新增試驗——agents/docs_index/PARTIAL_0050_TO_DEPOSIT_PLAIN.md，commit 31b82930，已送稽核部
- [x] C 新方向（2026 第 52 週）：沒有——agents/strategy_monthly_check/NEW_DIRECTION_2026W52.md，commit 31b82930
- [x] A 「一個月只選到一檔正常嗎」白話頁與每月檢核 X6 缺的數：agents/docs_index/FEW_PICKS_PLAIN.md — 82bf1594，稽核部已核（MON_FEW_PICKS_R3_CHECK.txt）
- [x] A MIX-05 v6 登錄與驗收測試模式演練 — agents/data_ops/mix05_rev/REHEARSAL_V6.md，12e390ce，稽核部已核（MON_MIX05_REHEARSAL_V6.txt）
- [x] B 12-28 例會說明：C4-A 結案、N07b 四件 — agents/meetings/2026-12-28/opinions/strategy_C4A_N07B_brief.md
- [x] C RESEARCH_QUESTIONS_PLAIN.md — b6a9d288，稽核部已核（D-426）
- [x] C 白話第 5 題補一句「規則有效也約 27% 會被誤停，走完 10 年合計 42.3%」（S69 已有，不算新數字），第 4 題時程一併更新 — 稽核部已核（094899b01c03） — agents/docs_index/RESEARCH_QUESTIONS_PLAIN.md
- [x] A C4-D 候選稿試驗數字依 D-454 更新（v2.8.1；9.6 不動）、C4-A 草稿檔頭加註 — agents/c4d/PREREG_v2.8.1_CANDIDATE.txt，稽核部重算全部相符（MON_C4D_V281_CHECK.txt）

### 產業研究員
- [x] A 名單股票說明卡範本（6614）與做法一頁 — 4e6577143，agents/industry/stock_cards/，稽核部已核；是否上網站由總監決定
- [x] C 新假說檢索：空頭與盤整時期有沒有用公開免費資料、還沒試過的來源 — 結論：目前沒有值得開題的；4e6577143，agents/industry/NEW_SOURCES_202612.md，稽核部已核
- [x] B 2027 第 1 週新題目檢索（整張才做得到的做法、不靠月營收的訊號）— 99bd04769，agents/industry/NEW_HYPOTHESES_2027W1.md，稽核部已核；新股競價拍賣等產品擁有者決定新來源，集保大戶一題擱置

### 獨立複核研究員
- [x] A 獨立重算 2026-12 名單（賣出四檔、買進一檔的理由與名次）— 085e212a，稽核部已核、通過（agents/mon_gov07c/MON_MONTHLY_RECALC_REVIEW.txt，c8f1fb31b）
- [x] B 1/12 名單的獨立重算程式先備好 — 1/12 正式用 agents/indep_verify/monthly_list/recalc_list.py（d314be70fd40，599742d1），不用 live_list 那支；稽核部已核、改後差異通過（agents/mon_gov07c/MON_MONTHLY_RECALC_REVIEW.txt 末段，76afd3f26）
- [x] C 抽查帳本 LONG 其他題的未計試驗數 — b62ce2ce；稽核部已核、核定 N_upper +82（agents/mon_gov07c/MON_LONG_OTHERS_TRIALS.txt，8753d6c23），已入帳序 456～459

### 稽核部
- [x] A 網站「每個月換什麼股票」一節的內容核對 — 第 20 版通過，agents/mon_gov07c/MON_OWNER_PAGES_R2_CHECK.txt；1/7 演練時實際看一次畫面
- [x] B C4-B 工具 --dry 核對 — 通過，agents/mon_gov07c/MON_C4B_DRY_CHECK.txt
- [x] B 成交成本紀錄草稿（必改 1 處）、daily_check v2（可換上）、LONG 四題未計試驗數（核定 N_upper +82）
- [x] B 成交成本判定規則改後的差異 — 通過，agents/mon_gov07c/MON_FILL_COST_REVIEW.txt 末段（c8f1fb31b）
- [x] A 名單重算（085e212a）與 1/12 重算程式 — 通過，agents/mon_gov07c/MON_MONTHLY_RECALC_REVIEW.txt（c8f1fb31b、76afd3f26）

### 治理組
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
- [x] A 01-07 早上能不能停跑每日例行第 2 步：核登記條文（D-444 ⑥）— governance/STEP2_PAUSE_0107_CHECK.txt 已裁不停、例行照常（D-446 ⑤）
- [x] B 核警戒線重驗草稿的試驗數：+0，附 4 條件，已寫進草稿 r2（321d8347c）
- [x] A 登記前清單加除權息表雙簽（D-441 ②）— 登記草稿 v0.4v 17.19 第 9 點；已核
- [x] A 營收基準檔 01-19 建檔的登記草稿改字（倒數表第十三節）— 併入 v0.4u，已核
- [x] A 時區重鎖後的文字更新（D-438 ①）— 登記草稿 v0.4u、規則文字檔 v0.3h、RUNBOOK_FORWARD；已核
- [x] B 規則文字檔其餘 D-246 以後條文（01-15 前）— 三批都已寫（v0.3k 1a4547158、v0.3l ae784fef7、v0.3m 篩查對照）；稽核部必改 1 處已改成 v0.3n，稽核部已核（909a7f5e0）
- [x] A 封存原檔不進公開倉庫的乙案條文（D-449 ②，01-08 前）— governance/GOV07c_ARCHIVE_OPTION_B.txt r2 稽核部已核（9d0128778）、D-450 照准；r3 加備份紀錄、r4 填備份位置與甲案備份條款（D-452）；r5 稽核部已核（40638280a）、備份方案已核並生效（d686a79a7）；01-12 12:00 倉庫仍公開才寫入登記草稿與 20.17
- [x] A GOV07b 補件（OPEN_ITEMS 第 23 項）— governance/GOV07b_SUPPLEMENT.txt r2，稽核部已核、結案（312e62b88）
- [x] A N_FWD 逐題重核 — governance/GOV07c_NFWD_RECHECK.txt r3、登記草稿 v0.4z2 的 7.1 (d)、第 25 項意見 r3，D-454 已裁（650 改 652），數字稽核部已核；稽核部已核（MON_GOV07B_NFWD_CHECK.txt 第七節），71cc5773f

### 文件整理員
- [x] A 把 1/12～1/13 產品擁有者要做的事濃縮成一頁（以 r3e 為準）— 改由交易研究員交：agents/trading/2027-01/OWNER_ONE_PAGE_0113.md，已核
