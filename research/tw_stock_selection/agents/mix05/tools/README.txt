MIX-05 治理標準附帶報告工具（T1／T2／T4）說明與固定格式
==========================================================================================
依據：agents/mix05/GOV_ADDENDUM_PREREG.txt v2.2（sha256 8a3b32d3…，D-050）；DECISIONS D-051（S6 口徑）、D-061（Q1～Q18 裁決）、
      D-062（MON-B 稽核 B1、B2、I1～I3、m1～m5 全部採納；B2 更正 D-061 Q4／Q5 的固定檔名為帶版本序號）、
      D-063（MON-B2 稽核阻擋 1、2，重要 1、2(b)，次要 MON 核可列，全部採納；見第十～十二節）、D-064（Q19～Q23 維持；主線 ref 固定）、
      D-065（MON-B3：ls-remote 比對遠端、MON-C 全新 clone 覆核、兩段式 START、次要 2 項；見第十、十二、十三節）、
      D-066（MON-B4：覆核加 3a、改 4；ls-remote 不讀任何 repo 設定、拒 http.*／core.gitProxy；URL 正規化；總監重跑覆核；見第十、十三節）、
      D-067（MON-B5：覆核的 S 由 git 歷史推導、START 須接在主線最新 commit 上、採用版本＝S 時最大 k 且 PASS；
      平行推送打斷 → 未完成（平行推送）＋總監授權重跑；研究分支凍結；見第十二～十四節）、
      D-068（MON-B6：覆核加 3d（S..REPORT 之間只准本次輸出與 RUNLOG 追加列）；PASS 即終局；DIRECTOR-RERUN 須引用 DECISIONS 編號與打斷的 commit；見第十三、十四節）。
程式：govadd_common.py（共用）、govadd_t1_export.py（T1）、govadd_t2_calc.py（T2）、govadd_t4_manifest.py（T4）；測試 test_govadd.py。
執行一律 python3 -I -B -W ignore；正式模式只寫 agents/mix05/gov_addendum/，且須先有 MON-B 寫入的 gov_addendum/CODE_GOVADD.sha256
（每列「64 位小寫 sha256、兩個半形空白、檔名」，# 開頭為註解；格式不符或檔名重複一律拒跑，D-062 m3）。

一、正式執行順序（每個評估日 D）
  1. forward_eval_v7 產出 forward/forward_eval_v7_<D>.json 並 commit、推到 origin。
  2. T1：govadd_t1_export.py --real --eval-date <D> [--accept …]
       → series_<D>_<格>.csv、FREEZE_GOVADD.txt 追加凍結列、T1_RECORD_<D>.json；
       JSON 中已定案（locked）的格另寫 spa_only_series_<D>_<格>.csv（D-061 Q10，見第五節）。總監 commit 並推送。
  3. MON 收件：MON 提交 gov_addendum/FREEZE_RECEIPT_<D>_v<k>.txt（第二節），總監 commit 並推送。
  4. T4：govadd_t4_manifest.py --build --eval-date <D> --rev <k> --trading-days <檔>
       → MANIFEST_MIX05GOVADD_<D>_v<k>.json（k＝現有最大版本＋1）；總監 commit 並推送。
     MON 核對後提交 MANIFEST_CHECK_<D>_v<j>.txt（第三節），commit 並推送。T4 正式模式要求 CODE_GOVADD 相符且 T1 紀錄已推送（D-062 m5）。
     MON 另在 governance/DECISIONS.md 為採用的收件檔與核對檔各留一列 MON-APPROVE 核可列（第十一節），commit 並推送。
  5. 先 git fetch origin，並使本機 HEAD 包含 origin 主線（MAINLINE_REF，第十節）。T2 分兩段（D-065，第十二節）：
     (1) govadd_t2_calc.py --start --eval-date <D>：在 RUNLOG_T2.txt 附加 START 列；總監「只」commit RUNLOG_T2.txt、直接接在主線最新 commit 上
         推送（START commit 的第一個 parent 須＝START 列所記 origin_main，D-067 b）。自此到 REPORT 推送為止研究分支凍結（第十四節）。
     (2) govadd_t2_calc.py --real --eval-date <D>：計算。每次執行（含拒跑、未完成）都在 RUNLOG_T2.txt 附加結果列；
     下一次執行前，總監須先把 gov_addendum/ 的新檔與 RUNLOG_T2.txt commit 並推送，並重新 --start。
  6. 發布前：MON-C 在直接取自遠端的全新 clone 上執行 --verify 覆核，並在 DECISIONS 留 MON-VERIFY 列（第十三節）。
     沒有覆核列的 REPORT 不得對外引用（D-065）。研究分支不得 force-push。
     benchlib 是否已稽核、是否有 8.5 修正版，由 governance/DECISIONS.md 的 T5-AUDIT 列與 BENCHLIB-FIX 列決定（第六、七節）。

  T2 拒跑（rc＝5）的條件（不計算任何指標）：CODE_GOVADD 不符；REPORT_<D>.json 已產出過；forward JSON 或 T1 紀錄未 commit／未推送／被改過；
    FREEZE_GOVADD.txt 只追加核對不通過（第四節）；收件檔沒有已推送版本；DECISIONS.md 未 commit 或最後修改未推送；
    交接檔版本完整性違規（第二節「版本規則」）；0.2(1) 執行前、計算後或寫檔後核對不符（第八節）；
    D-063：origin 主線不是 HEAD 的祖先；REPORT_<D>.json 出現在 git 任何 ref 或 RUNLOG；曾進過 git 的版本未推送或與 HEAD 不同；
    有比已推送版本更高、但尚未推送的版本；RUNLOG_T2.txt 只追加核對不通過或上次的紀錄列未 commit／未推送；
    D-065：ls-remote 查不到遠端或與本機主線不同、有 insteadOf／pushInsteadOf、remote.origin.url 與常數不同；
    RUNLOG 最後一列不是本日尚無結果的 START、START 之後 DECISIONS 有變動或主線又有推送；
    D-067：START 列的 origin_main 不是 START commit 的第一個 parent；REPORT 已產出過而 DECISIONS 沒有對應的 DIRECTOR-RERUN 授權列
    （或有授權但 RUNLOG 在新 START 前沒有 VOID 列）；任何格式不符的 DIRECTOR-RERUN 列（不承認任何授權）。
  T2 未完成（rc＝3，寫 REPORT_INCOMPLETE_<D>_<utc>.json，視同未達標）：收件檔或核對檔內容不符、核對 FAIL、清單核對不過、
    採用的收件檔或核對檔在 DECISIONS 沒有對應的 MON-APPROVE 列（D-063）、judge 例外、
    其他任何未預期例外（保留例外型別，D-062 m3）。
  修正後補件或重跑（8.4「未完成不是終局」）：交新版號的收件檔／清單／核對檔，再跑 T2；舊版與先前的未完成、拒跑紀錄全部保留，
    REPORT 的 inputs 揭露全部版本（各版 k、檔名、sha、commit、是否已推送）與重跑次數（prior_runs_8_4）。

二、MON 收件檔 gov_addendum/FREEZE_RECEIPT_<D>_v<k>.txt（D-061 Q4；D-062 B2；3.4）
  編碼 UTF-8；欄位以一個 TAB 分隔；欄位不得空白、不得有前後空格；「#」開頭的列為註解；空列略過。
  第一個資料列固定為：
    receipt<TAB>MIX05GOVADD_FREEZE_RECEIPT<TAB><D>
  其後各列（順序不限；除註明可多列者外，每鍵恰一列；不得有其他鍵）：
    t1_record_sha256<TAB><T1_RECORD_<D>.json 位元組的 sha256，64 位小寫十六進位>
    series<TAB><格 M3|M4><TAB><series_sha256>        每個報告格一列；格的集合必須恰為 T1 紀錄的 cells
    spa_only<TAB><格 M3|M4><TAB><series_sha256>      每個 SPA 競爭欄格一列；集合必須恰為 T1 紀錄的 spa_only（沒有就不寫）
    mon<TAB>MON-<代號>                               代號只用大寫英文、數字、連字號，例 MON-C
    utc<TAB>YYYY-MM-DDTHH:MM:SSZ                      收件時間（UTC），不得早於 T1 紀錄的 run_utc
  版本規則（三種交接檔共用，D-062 B2）：
    k＝1, 2, 3 …（不補零），自 1 連續；每個版本檔只新建一次，不得修改或刪除（git 歷史中被改過或刪過 → 拒跑）。
    T2 採用「已 commit 且已在 origin 主線」的最大 k。git 任何 ref 曾有的版本須全部仍在工作目錄。
    D-063 阻擋 1：凡曾進過 git（任何 ref 的任何 commit 加入、修改或刪除過；或 HEAD 有）的版本，都必須已在 origin 主線、工作目錄＝HEAD、
      歷史中未改未刪，否則拒跑——不得略過而退回較小的 k。只有從未進過 git 的檔可以是 not_pushed（列入揭露）。
    D-063 重要 1：有任何 not_pushed 版本的 k 大於已推送的最大 k → T2 拒跑（等推送後再跑）。
  範例：
    # MON-C 收件 2027-12-31 凍結列（第一版）
    receipt	MIX05GOVADD_FREEZE_RECEIPT	2027-12-31
    t1_record_sha256	<64 hex>
    series	M3	<64 hex>
    series	M4	<64 hex>
    mon	MON-C
    utc	2028-01-20T03:00:00Z

三、MANIFEST_D 與 MON 核對檔（D-061 Q5；D-062 B2；7.2）
  清單：gov_addendum/MANIFEST_MIX05GOVADD_<D>_v<k>.json（T4 --build --rev k 產生；清單內 version 欄仍為 MIX05GOVADD_<D>，只有檔名帶版本）。
  核對檔：gov_addendum/MANIFEST_CHECK_<D>_v<j>.txt，格式規則同第二節。第一個資料列：
    check<TAB>MIX05GOVADD_MANIFEST_CHECK<TAB><D>
  其後每鍵恰一列：
    manifest_file<TAB>MANIFEST_MIX05GOVADD_<D>_v<k>.json   所核對的清單版本（可以不是最大的清單版本）
    manifest_sha256<TAB><該清單版本已 commit 內容的 sha256>
    result<TAB>PASS                                         只有 PASS 才可用；其他值＝未完成（輸入不符）
    mon<TAB>MON-<代號>
    utc<TAB>YYYY-MM-DDTHH:MM:SSZ
  T2 採用已推送的最大 j 的核對檔；它必須是 PASS，所指清單版本必須已 commit 並推送、sha 相同，並照常做 T4 全部內容核對（7.2）。

四、FREEZE_GOVADD.txt 只追加核對（D-062 B1；3.4）
  T2 要求：工作目錄＝HEAD；git 歷史由舊到新每一版都是下一版的位元組前綴（只追加，不得刪改既有列）；最後一個改動它的 commit 已在 origin；
  本評估日各報告格的凍結列（評估日、格、series_sha256）出現在某個已推送的 commit 版本中。REPORT 揭露其版本數與最後 commit。

五、SPA 競爭欄模式（D-061 Q10）
  2029／2030 評估日若 JSON 中某格已定案（locked），T1 仍依同一 G_D 重算該格序列，但：
    只寫 spa_only_series_<D>_<格>.csv 並記入 T1 紀錄 spa_only（含 file_sha256、series_sha256、前綴核對）；不寫凍結列、不做 3.3 核對。
    核對方式：截至該格最近一次凍結列末日的前綴 sha、首日、筆數必須與該凍結列相同；找不到凍結列或不同 → 未完成（序列不一致），不寫任何檔。
  T2 只把該序列加入層一 SPA 的競爭欄；不進摘要表、不出 judge／excess 檔、不算 S1～S6、不參與 B-VOL 判讀。
  為了得到 d、d̃，T2 在內部對該格呼叫 benchlib.judge；其輸出只用於重建，判讀捨棄、不寫檔（MON-B 已驗證改寫判讀欄不影響報告位元組）。
  層一 SPA 的他格競爭欄缺欄或日期與本格不同 → 未完成（序列不一致），不得略過或取交集（D-062 I3）。

六、DECISIONS 的 T5 稽核列（D-061 Q17；8.5、MON-B 2）
  T5（MON 對 benchlib v1.5 的稽核）完成後，由總監在 governance/DECISIONS.md 另起一列（不放在表格內），整列逐字符合：
    T5-AUDIT benchlib.py=<sha> benchlib_v14.py=<sha> benchlib_v13.py=<sha> benchlib_v12.py=<sha> result=<PASS|FAIL> auditor=MON-<代號> date=YYYY-MM-DD
  規則：
    1. 行首即「T5-AUDIT」，欄位以單一半形空白分隔，順序固定，行尾不得有空白；sha 為 64 位小寫十六進位。
    2. 任何以 T5-AUDIT 開頭但不符上式的列存在 → 不承認稽核（B-VOL、口徑 A 描述、口徑 B 描述三欄一律「暫定」）。
    3. 四個 sha 與有效版本鎖不完全相同的列略過。有效版本鎖＝第 1.4 節鎖值；有 BENCHLIB-FIX 列時 benchlib.py 一項改為修正版 sha（第七節）。
    4. 其餘列中 date ≤ 執行日（UTC）的最後一列（檔案順序）為準；result＝PASS 才算已稽核。
    5. 正式模式要求 DECISIONS.md 工作目錄＝HEAD 且最後一次修改的 commit 已在 origin，否則 T2 拒跑。
    6. 判定、列號、DECISIONS sha 與 commit 記入 REPORT_<D>.json 的 inputs.t5_audit_q17 與 bvol.t5_audit。
  未稽核時（D-062 m1）：三欄狀態顯示「暫定」，摘要列 note 寫明「暫定（benchlib v1.5 未經 T5 稽核；計算結果：B-VOL …、口徑 A 描述 …、口徑 B 描述 …）」；
    對外說明引用這三欄時，必須一併引用 note 中的計算結果（例如計算結果為「未達標」時，不得只說「暫定」）。
  範例（sha 以第 1.4 節鎖值填入）：
    T5-AUDIT benchlib.py=063fab08…（64 位） benchlib_v14.py=9a2ff471…（64 位） benchlib_v13.py=2ec9a540…（64 位） benchlib_v12.py=83a95957…（64 位） result=PASS auditor=MON-T5 date=2027-11-30

七、benchlib 修正版與舊版附加底線（8.5／A-N8；MON-A2 N2-2；D-062 I2）
  T5 若判定 benchlib v1.5 須修正：修正版以新檔名放在 benchmark/（與原 benchlib.py 及 v1.4／v1.3／v1.2 底線同資料夾），總監在 DECISIONS 另起一列：
    BENCHLIB-FIX file=<benchlib_*.py> sha256=<修正版 sha> replaces=<第 1.4 節 benchlib.py sha（063fab08…）> decision=D-<編號> date=YYYY-MM-DD
  規則：
    1. 格式比照 T5-AUDIT 列（行首、單一空白、順序固定、無行尾空白）；以 BENCHLIB-FIX 開頭但格式不符、replaces 不是 063fab08…、
       或檔名是四個鎖定檔名之一 → 未完成（輸入不符）（無法確定版本，fail-closed）。
    2. date ≤ 執行日的最後一列為準；沒有任何此類列 → 照第 1.4 節只用 v1.5。
    3. 有此列時：judge 用修正版（檔案 sha 須＝宣告值、同資料夾底線檔須＝鎖值、_FROZEN 須為 v1.5 對照表；judge 輸出的 sha256 欄須含修正版 sha）；
       並以 063fab08 舊版同參數再跑一次作附加底線。B-VOL 判讀把兩者合併取嚴（任一 beat_provisional＝False 即未打贏）；
       舊版附加底線任一報錯 → 該日「未完成（輸入不符）」。附加底線輸出另存 judge_<格>_<宣告>_<D>_extra_floor_063fab08.json。
    4. 修正版的 T5 稽核列，benchlib.py 一項填修正版 sha。
  工具本身的程式不需因修正版而改動（不觸發 14.3 重審）；但修正版必須符合第 3 點的介面要求，否則一律未完成。

八、0.2(1) 執行前後核對、拒跑紀錄（D-062 I1、m2）
  T1、T2 在執行前、計算後、寫檔後各核一次：第一節全部檔案 sha＝鎖值，且帳本與 forward 紀錄（ledger_paths）位元組不變；不符即拒跑並請 MON 查明。
  工具通過 CODE_GOVADD 核對、評估日合法之後的任何拒跑，都另寫 REFUSED_<T1|T2|T4>_<D>_<utc>.json（只新建），作為 6.2、8.4 逾期與重跑揭露的依據。

九、其他裁決的落點
  D-061：Q1 judge 一律 v1.5（內建 v1.4／v1.3／v1.2 底線）；Q2 S6 以口徑 B（N＝14）為準、口徑 A 並列；Q3 當日全部 judge 合併判讀；
    Q6 檔名照第一節，未完成紀錄另存新檔；Q8 excess 浮點 %.17g（讀回時用 float_precision＝'round_trip'）；Q11 S6-d 跨宣告全部取最小；
    Q14 S1～S5 非有限值＝未達標；Q16「未完成」優先於「中期只描述」；Q18(b) 5.0 抄本以 JSON sha 比對原檔。Q7 工具與報告分開 commit（總監操作）。
  D-062：m4 DSR 輸入含非有限值 → 無法評估（數值），不得由 mtlib 靜默丟棄；caliber_status 以有限值判斷。
    m5 T2 另核序列檔位元組 sha（file_sha256），不只報酬 sha。

十、git 前置條件（D-063 阻擋 2；D-064 主線 ref）
  1. origin 主線固定為 govadd_common.MAINLINE_REF＝refs/remotes/origin/claude/trusting-thompson-f9wa47（D-064；本 repo 遠端沒有 main／master）。
     不遞補 origin/main、origin/master、origin/HEAD；此 ref 不存在 → 拒跑。改主線須改常數（屬程式修改，依 14.3 重審）。
  2. origin 主線必須是 HEAD 的祖先（git merge-base --is-ancestor <origin 主線> HEAD）；否則拒跑（本機 reset 回舊 commit、落後或分岔都擋下）。
  3. 「已推送」一律指該 commit 是 origin 主線的祖先（只推到其他分支不算）。
  4. 交接檔的「曾有版本」、REPORT_<D>.json 是否已產出過、重跑次數（prior_runs_8_4），一律查 git log --all（含 refs/remotes/*），不只 HEAD；
     重跑次數另併入工作目錄與 RUNLOG_T2.txt 所列檔名。
  5. REPORT 的 inputs.git_d063 記錄執行時的 origin 主線 commit、HEAD commit 與 ls-remote 結果，供 MON-C 對照。T1 也做第 1、2 點核對，並查所有 ref 是否已有該日 T1 紀錄。
  6. D-065 阻擋 1 修法 1（本機 remote-tracking ref 可用 git update-ref 偽造，故不得只信本機）：
     - 遠端固定為常數 govadd_common.REMOTE_URL＝https://github.com/a4064940649-coder/-（在 govadd_common.py 內，隨 CODE_GOVADD 鎖定）。
     - 所有 git 指令在乾淨環境執行：GIT_CONFIG_NOSYSTEM＝1、GIT_CONFIG_GLOBAL＝/dev/null，不帶 GIT_CONFIG_COUNT 等環境設定；ls-remote 另帶代理與 CA 環境變數。
     - ls-remote 在新建的空暫存目錄執行，GIT_DIR＝/nonexistent、GIT_CEILING_DIRECTORIES＝其上層：不讀任何 repo 的設定
       （cd 到自建 repo 設 insteadOf 無效；D-066 第一層 1）。
     - 主線 ref 每次被採信前：受審 repo 設定有任何 url.*.insteadOf／pushInsteadOf，或任何 http.*、core.gitProxy → 拒跑（D-066 第一層 2）；
       remote.origin.url 與 REMOTE_URL 正規化後不同 → 拒跑（正規化：去結尾「/」與一個「.git」；D-066 重要 2）；
       git ls-remote REMOTE_URL refs/heads/<研究分支> 查不到（含無網路）→ 拒跑；查得的 commit ≠ 本機 MAINLINE_REF → 拒跑。
       這同時解決「執行前未 fetch」（次要 1）：本機落後也一律拒跑。
     - 正式模式需要網路；不能連網時只能拒跑（不降級）。
     - 限制（MON-B4 第五節 3）：代理與 CA 環境變數屬執行環境的信任根，工具照帶；第一層只能提高偽造門檻，最終防線是第十三節 MON-C 覆核。

十一、DECISIONS 的 MON 核可列（D-063 次要）
  T2 採用的收件檔（第二節）與核對檔（第三節）各須在 governance/DECISIONS.md 有一列，整列固定為（單一半形空白分隔、行首起、無行尾空白）：
    MON-APPROVE file=<檔名> sha256=<該版本檔已 commit 內容的 sha256，64 位小寫> result=PASS auditor=<MON-代號> date=<YYYY-MM-DD>
  例：MON-APPROVE file=MANIFEST_CHECK_2027-12-31_v2.txt sha256=<64 hex> result=PASS auditor=MON-C date=2028-01-12
  規則：
    1. file 為採用版本的檔名（含 _v<k>）；sha256＝該版本 sha；auditor＝該檔 mon 欄；檔內 utc 的日期 ≤ date ≤ T2 執行日（UTC）。
    2. 任何以 MON-APPROVE 開頭但格式不符的列 → 不承認任何核可（fail-closed）。result 只能是 PASS。
    3. 找不到符合的列 → 未完成（輸入不符），寫 REPORT_INCOMPLETE；REPORT 的 inputs.mon_approval_d063 記錄所用的列。
    4. DECISIONS.md 本身須工作目錄＝HEAD 且最後修改已在 origin 主線（既有規則）。建議 MON 以獨立帳號推送。

十二、T2 只追加執行紀錄 gov_addendum/RUNLOG_T2.txt（D-063 重要 2 採 (b)）
  格式：UTF-8；第一列為表頭，欄位以一個 TAB 分隔：
    run_utc<TAB>eval_date<TAB>outcome<TAB>file<TAB>sha256<TAB>detail
  outcome＝REPORT｜INCOMPLETE｜REFUSED；file＝該次寫出的 REPORT／REPORT_INCOMPLETE／REFUSED 檔名（寫不出時為 -）；sha256＝該檔 sha；
  detail＝原因（換行與連續空白壓成一個空白，最長 300 字）。
  outcome 另有 START（D-065 兩段式；file、sha256 為 -；detail＝「decisions_sha256=<64hex> origin_main=<commit>」）。
  outcome 另有 VOID（D-067 重要 1；經總監授權作廢的前版 REPORT；file＝該 REPORT 檔名、sha256＝其 sha、detail＝「未完成（平行推送）；<授權列>」），
    由 --start 在新 START 列之前自動附加。
  T2 每次正式執行（通過 CODE 核對、評估日合法之後）都附加一列，含拒跑與未完成。
  兩段式（D-065 重要 1）：
    a. --start 附加 START 列（拒跑時另寫 REFUSED_T2START_<D>_<utc>.json，不計入重跑次數），須 commit 並推送才能計算。
    b. --real 計算前要求：RUNLOG 最後一列是本評估日、尚無結果的 START；最後修改 RUNLOG 的 commit 就是遠端主線最新 commit
       （START 之後沒有任何其他推送）；DECISIONS sha＝START 所記；執行時間不早於 START。T5、BENCHLIB-FIX、MON-APPROVE 的日期條件一律以 START 當日為準。
    c. START 的下一列若不是本評估日的結果列（REPORT／INCOMPLETE／REFUSED），該 START 計為一次被丟棄的執行，
       計入 prior_runs_8_4（discarded_starts）並揭露。
    殘餘：同一個尚未接結果的 START 若被重複使用（跑完未 commit 即丟棄再跑），因主線與 DECISIONS 都不得變動，輸入完全相同、計算具決定性，
    結果逐位元相同；能隱藏的只有「同一結果被重算」的次數。
  T2 執行前核對：工作目錄與 git 所有 ref 都沒有此檔 → 首次執行；否則須工作目錄＝HEAD、git 歷史逐版為下一版的位元組前綴（只追加）、
  最後一個 commit 已在 origin 主線——即上一次執行留下的紀錄列必須先 commit 並推送，才可再跑。
  RUNLOG 已有該日 REPORT 列 → 拒跑（已產出過），唯一例外是第十四節的授權重跑；RUNLOG 所列的未完成／拒跑檔一律計入重跑次數，即使檔案已被刪除。

十三、MON-C 全新 clone 覆核與 DECISIONS 覆核列（D-065 阻擋 1 修法 2）
  程序（每份 REPORT_<D>.json（或授權重跑的 REPORT_<D>_v<n>.json）發布前；MON-C 以自己的帳號、在自己的環境執行）：
    1. clone 指令（固定；不得沿用既有工作目錄，不得用 --depth；受磁碟限制時可加 --filter=blob:none，保留完整 commit 歷史、blob 按需取得）：
         git -c core.fsmonitor=false clone --branch claude/trusting-thompson-f9wa47 https://github.com/a4064940649-coder/- <新資料夾>
       URL 寫成 https://github.com/a4064940649-coder/-.git 亦可（比對前正規化）。執行前確認無全域 insteadOf／http.* 設定影響 clone。
    2. 確認 clone 內 tools/ 各檔 sha＝gov_addendum/CODE_GOVADD.sha256 登記值。
    3. 在 clone 內執行（唯讀，不寫任何檔）：
         python3 -I -B -W ignore <clone>/research/tw_stock_selection/agents/mix05/tools/govadd_t2_calc.py --verify <clone> --eval-date <D>
       覆核對象＝本評估日最新一版 REPORT（REPORT_<D>.json，或授權重跑後的 REPORT_<D>_v<n>.json）。
       D-067：凡當作基準的值一律由 verify 從 git 歷史自行推導，不採信 REPORT 或 RUNLOG 的自報值（兩者都可手寫）。
       S＝RUNLOG 中該 REPORT 列（須恰一列，且緊接在本評估日 START 列之後）的 START 列，沿 RUNLOG 的 git 歷史（topo 順序，由舊到新）首次出現的 commit。
       覆核內容（共 14 項，任一項 NG → rc＝4、result＝FAIL）：
         1 本機主線＝ls-remote 遠端研究分支，且為 HEAD 的祖先；
         2 REPORT 已在遠端研究分支（已 commit、在主線上、未改過）；
         3 clone 內所有 REPORT*.json 記錄的 origin_main_commit 都是遠端研究分支的祖先（未被 force-push 抹掉）；
         3b REPORT 自報的 start_commit、origin_main_commit 都＝S，start_run_utc＝START 列時間，且 S 是遠端研究分支的祖先（D-067 a）；
         3c START 列 detail 的 origin_main＝S 的第一個 parent（START 直接提交在當時的主線最新 commit 上；D-067 b）；
         3a 遠端研究分支上「不是 S 祖先」的 commit 全部是 S 的後代（git rev-list <tip> ^S ＝ git rev-list --ancestry-path S..<tip>；
            S 之後沒有平行推送，含合併推送；D-066 a，基準改為 S）；
         3d git rev-list --ancestry-path S..<REPORT 結束 commit>（REPORT 檔加入的 commit 與 RUNLOG 中該 REPORT 列首次出現的 commit 取較後者）的每個 commit：
            不得是合併 commit；只准改 gov_addendum/ 中本次輸出（本版 REPORT、judge_*_<D>[_v<n>]*.json、excess_<D>[_v<n>]/、REPORT_INCOMPLETE_<D>_*、
            REFUSED_T2_<D>_*）與 RUNLOG_T2.txt（只准在 START 列之後追加本 REPORT 列）。
            改到 gov_addendum/ 其他檔（MON 收件／核對檔、清單、FREEZE、T1 紀錄等）、governance/（含 DECISIONS）、forward/ 或第一節鎖定檔，或改寫 RUNLOG → 禁改（FAIL）；
            其他路徑或合併 commit → 他人 commit（比照平行推送）（D-068）；
         4 三張版本表（收件檔、核對檔、清單）：clone 中凡加入 commit 是 S 祖先的版本，必須全部且逐值（k、檔名、sha、狀態）出現在 REPORT 揭露中，
            不以 REPORT 的最大 k 截斷；S 之後才新增的版本忽略（D-066 b）；
         4c REPORT 實際採用的收件檔、核對檔（freeze_receipt_q4、manifest_check_q5 的 k、檔名、sha）＝S 時已推送的最大 k；該核對檔（S 時內容）
            result＝PASS、manifest_file＝REPORT 所記（D-067 c）；
         5 以 RUNLOG（截至 START 列）與 REPORT 執行時間之前的紀錄檔重算重跑次數＝REPORT 揭露（含 discarded_starts、voided_reports）；
         6 RUNLOG 只追加核對通過，恰有一列本 REPORT 的 REPORT 列、其 sha＝REPORT 位元組 sha，且本日每一列 REPORT 列都指向現存的版本；
         7 第 n≥2 版（第十四節）：每一前版都「被打斷」（其 S 之後有平行 commit，或其 S..REPORT 之間夾有他人 commit），且其 S..REPORT 之間沒有禁改；
            前版在 S 時或遠端最新的 DECISIONS 都沒有 MON-VERIFY result=PASS 列（PASS 即終局，D-068 a）；
            S 時的 DECISIONS 有對應（檔名＋sha）的 DIRECTOR-RERUN 列（日期不晚於新 START；所引 decision 編號已列在 DECISIONS 表中；
            interrupt commit 存在、屬前版的平行 commit 或夾入的他人 commit、且其 commit 時間早於前版 REPORT 結束 commit，D-068 b）；
            RUNLOG 在新 START 列之前有該前版的 VOID 列；第 1 版此項恆 OK。
       判定（verdict）：全部 OK → PASS；NG 只在 3a／3d、且只因他人 commit（無禁改）→ 未完成（平行推送）（rc 仍＝4，result＝FAIL，
       覆核列草稿 result=INCOMPLETE-PARALLEL，依第十四節處理）；其餘 → FAIL（禁改不得授權重跑）。
    4. 全部 OK 時，工具印出覆核列草稿；MON-C 填入自己的代號後寫入 governance/DECISIONS.md，commit 並推送。
  DECISIONS 覆核列固定格式（單一半形空白分隔、行首起、無行尾空白）：
    MON-VERIFY report=<REPORT 檔名> sha256=<REPORT 位元組 sha256> report_commit=<40hex> mainline=<覆核時遠端研究分支 commit 40hex> result=PASS|FAIL|INCOMPLETE-PARALLEL auditor=MON-<代號> date=YYYY-MM-DD
  沒有 result=PASS 覆核列的 REPORT 不得對外引用；FAIL 時照 8.4 視同未完成並請總監／MON 查明。研究分支設定為禁止 force-push（D-065）。

  總監發布前重跑（D-066 重要 1；MON-VERIFY 列只是文字，任何有推送權者都能寫，故須可重現）：
    1. 發布任何 REPORT 前，總監依上面第 1 步自行 clone（不得用 MON-C 的 clone 或既有工作目錄），對 DECISIONS 中該 REPORT 的 MON-VERIFY 列重跑 --verify。
    2. 核對：工具輸出 result＝PASS；印出的 sha256、report_commit 與 MON-VERIFY 列相同；印出的 mainline 為 MON-VERIFY 列 mainline 的後代或相同。
    3. 結果寫入 governance/DECISIONS.md（commit 並推送），固定格式（單一半形空白分隔、行首起、無行尾空白）：
         DIRECTOR-REVERIFY report=<REPORT 檔名> sha256=<64hex> report_commit=<40hex> mainline=<重跑時遠端研究分支 commit 40hex> verify_row_date=<MON-VERIFY 列的 date> result=PASS|FAIL date=YYYY-MM-DD
    4. 對外引用 REPORT 須同時有 result=PASS 的 MON-VERIFY 列與 DIRECTOR-REVERIFY 列；任一 FAIL → 不得引用，照 8.4 視同未完成並請 MON 查明。

十四、研究分支凍結與平行推送打斷後的授權重跑（D-067 重要 1）
  營運規則（研究分支 claude/trusting-thompson-f9wa47）：
    1. 自 START commit 推送起，到該次 REPORT（或 REPORT_INCOMPLETE／拒跑紀錄）與 RUNLOG 結果列推送為止，研究分支凍結：
       只准總監推送本次執行產生的檔案（gov_addendum/ 的新檔與 RUNLOG_T2.txt）。其他代理人與 MON 不得推送，也不得合併任何在 START 之前分出的分支。
    2. 總監在 --start 前於 DECISIONS 或共用頻道公告凍結（評估日、預計時間），REPORT 推送後公告解除。
    3. START commit 只含 RUNLOG_T2.txt，直接提交在當時主線最新 commit 上並單獨推送（第一段 1）；不得與其他 commit 一起推送。
    4. 凍結期間若有人在 START 之後、--real 之前推送 → --real 拒跑（主線已有其他推送），照第十二節重新 --start 即可（舊 START 計為被丟棄）。
  被打斷（REPORT 已推送後才出現與 S 平行的 commit，例如在 START 之前分出的分支於 REPORT 之後合併；或 S 與 REPORT 之間夾了他人 commit）：
    1. MON-C 覆核判「未完成（平行推送）」（第十三節 verdict），在 DECISIONS 留 result=INCOMPLETE-PARALLEL 的 MON-VERIFY 列；該 REPORT 不得引用，照 8.4 視同未完成。
    2. 總監查明平行 commit 的來源後，可在 governance/DECISIONS.md 加一列授權重跑（commit 並推送），固定格式（單一半形空白分隔、行首起、無行尾空白）：
         DIRECTOR-RERUN eval_date=<D> void=<被打斷的 REPORT 檔名> sha256=<該 REPORT 位元組 sha256> interrupt=<打斷它的 commit 40hex> reason=PARALLEL-PUSH decision=D-<編號> date=YYYY-MM-DD
       interrupt＝覆核第 3a 項列出的平行 commit 或第 3d 項列出的他人 commit 之一；覆核核對它存在、確屬前版的打斷 commit、且 commit 時間早於前版 REPORT
       結束 commit（事後才以舊 commit 為基底製造的平行 commit 不算，D-068 b）。decision＝說明此事的 DECISIONS 編號，須已列在 DECISIONS 表中（「| 日期 | D-nnn |」）。
       任何以 DIRECTOR-RERUN 開頭但格式不符的列（含 D-067 舊格式、缺 interrupt）→ 工具與覆核都不承認任何授權（取嚴）。
       reason 只能是 PARALLEL-PUSH：其他原因不得重跑已產出的 REPORT。
       PASS 即終局（D-068 a）：DECISIONS 已有該 REPORT（檔名＋sha）的 MON-VERIFY result=PASS 列者不得作廢，工具拒跑、覆核第 7 項 NG。
       覆核第 3d 項判禁改（FAIL）者亦不得作廢重跑。
    3. 授權列推送後，依第一節第 5 步重新 --start、--real：
       --start 確認既有的每一版 REPORT 都仍在、已推送、各有對應（檔名＋sha）的授權列（日期不晚於 START 當日），在 RUNLOG 為每一前版附加 VOID 列，再附加 START；
       --real 寫 REPORT_<D>_v<n>.json（n＝前版數＋1；judge、excess 輸出檔名同加 _v<n>，不覆寫前版）。
       前版 REPORT 與其輸出全部保留；新 REPORT 的 inputs.report_version_d067 揭露版本號與作廢的前版（含授權列），
       prior_runs_8_4.voided_reports 列出作廢的前版並計入重跑次數（n_prior_runs）。
    4. MON-C 對 REPORT_<D>_v<n>.json 重跑 --verify：第 7 項核對前版確實被平行推送打斷、授權列在新 START 之前已在 DECISIONS（以 S 時的 DECISIONS 為準）、
       VOID 列在新 START 之前；其餘各項以新 START 的 S 為準。PASS 後照第十三節留 MON-VERIFY 與 DIRECTOR-REVERIFY 列，對外只引用最新一版。
  凍結期間 MON 推送新版核對檔（如 v3＝FAIL）屬 3d 禁改 → 該 REPORT 判 FAIL，不得藉授權重跑略過；MON 的新版於下一個 START 起生效（第 4、4c 項）。
  commit 時間由提交者設定，可偽造，屬共用身分殘餘風險；覆核以之擋下未偽造時間的事後製造。
  覆核無法區分「無關的平行 commit」與「藏版本的平行 commit」（git 不記推送時間），故兩者都判未完成；
  藏版本者經授權重跑時，新 S 已包含被藏的版本，第 4、4c 項要求揭露並採用 S 時最大 k，藏不住。

