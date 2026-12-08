MIX-05 治理標準附帶報告工具（T1／T2／T4）說明與固定格式
==========================================================================================
依據：agents/mix05/GOV_ADDENDUM_PREREG.txt v2.2（sha256 8a3b32d3…，D-050）；DECISIONS D-051（S6 口徑）、D-061（Q1～Q18 裁決）、
      D-062（MON-B 稽核 B1、B2、I1～I3、m1～m5 全部採納；B2 更正 D-061 Q4／Q5 的固定檔名為帶版本序號）。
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
  5. T2：govadd_t2_calc.py --real --eval-date <D>（無其他參數）。
     benchlib 是否已稽核、是否有 8.5 修正版，由 governance/DECISIONS.md 的 T5-AUDIT 列與 BENCHLIB-FIX 列決定（第六、七節）。

  T2 拒跑（rc＝5）的條件（不計算任何指標）：CODE_GOVADD 不符；REPORT_<D>.json 已產出過；forward JSON 或 T1 紀錄未 commit／未推送／被改過；
    FREEZE_GOVADD.txt 只追加核對不通過（第四節）；收件檔沒有已推送版本；DECISIONS.md 未 commit 或最後修改未推送；
    交接檔版本完整性違規（第二節「版本規則」）；0.2(1) 執行前、計算後或寫檔後核對不符（第八節）。
  T2 未完成（rc＝3，寫 REPORT_INCOMPLETE_<D>_<utc>.json，視同未達標）：收件檔或核對檔內容不符、核對 FAIL、清單核對不過、judge 例外、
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
    T2 採用「已 commit 且已推到 origin」的最大 k；未推送的版本不採用，但列入揭露。git 歷史中曾有的版本須全部仍在工作目錄。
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
