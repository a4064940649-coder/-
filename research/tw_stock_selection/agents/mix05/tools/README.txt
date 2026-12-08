MIX-05 治理標準附帶報告工具（T1／T2／T4）說明與固定格式
==========================================================================================
依據：agents/mix05/GOV_ADDENDUM_PREREG.txt v2.2（sha256 8a3b32d3…，D-050）；DECISIONS D-051（S6 口徑）、D-061（Q1～Q18 裁決）。
程式：govadd_common.py（共用）、govadd_t1_export.py（T1）、govadd_t2_calc.py（T2）、govadd_t4_manifest.py（T4）；測試 test_govadd.py。
執行一律 python3 -I -B -W ignore；正式模式只寫 agents/mix05/gov_addendum/，且須先有 MON-B 寫入的 gov_addendum/CODE_GOVADD.sha256。

一、正式執行順序（每個評估日 D）
  1. forward_eval_v7 產出 forward/forward_eval_v7_<D>.json 並 commit、推到 origin。
  2. T1：govadd_t1_export.py --real --eval-date <D> [--accept …] → series_<D>_<格>.csv、FREEZE_GOVADD.txt 凍結列、T1_RECORD_<D>.json；
     JSON 中已定案（locked）的格另寫 spa_only_series_<D>_<格>.csv（D-061 Q10，見第四節）。總監 commit 並推送。
  3. MON 收件：MON 提交 gov_addendum/FREEZE_RECEIPT_<D>.txt（第二節格式），總監 commit 並推送。
  4. T4：資料組產生 MANIFEST_MIX05GOVADD_<D>.json，總監 commit 並推送；MON 核對後提交 MANIFEST_CHECK_<D>.txt（第三節格式），commit 並推送。
  5. T2：govadd_t2_calc.py --real --eval-date <D>（不再有 --manifest-mon-ok、--freeze-receipt、--benchlib-mon-audited 參數）。
     benchlib v1.5 是否已稽核，由 governance/DECISIONS.md 的 T5-AUDIT 列決定（第五節）。

  T2 對上述檔案的處理：
    不存在、未 commit、工作目錄與 HEAD 不同、git 歷史中被改過、或 commit 未在 origin → 拒跑（rc＝5，不計算任何指標）。
    格式不符 → 未完成（輸入不符）；收件檔所列 sha 與 T1 紀錄不同 → 未完成（序列不一致）。未完成寫 REPORT_INCOMPLETE_*，視同未達標。

二、MON 收件檔 gov_addendum/FREEZE_RECEIPT_<D>.txt（D-061 Q4；3.4）
  編碼 UTF-8；欄位以一個 TAB 分隔；欄位不得空白、不得有前後空格；「#」開頭的列為註解；空列略過。
  第一個資料列固定為：
    receipt<TAB>MIX05GOVADD_FREEZE_RECEIPT<TAB><D>
  其後各列（順序不限；除註明可多列者外，每鍵恰一列；不得有其他鍵）：
    t1_record_sha256<TAB><T1_RECORD_<D>.json 位元組的 sha256，64 位小寫十六進位>
    series<TAB><格 M3|M4><TAB><series_sha256>        每個報告格一列；格的集合必須恰為 T1 紀錄的 cells
    spa_only<TAB><格 M3|M4><TAB><series_sha256>      每個 SPA 競爭欄格一列；集合必須恰為 T1 紀錄的 spa_only（沒有就不寫）
    mon<TAB>MON-<代號>                               代號只用大寫英文、數字、連字號，例 MON-C
    utc<TAB>YYYY-MM-DDTHH:MM:SSZ                      收件時間（UTC），不得早於 T1 紀錄的 run_utc
  範例：
    # MON-C 收件 2027-12-31 凍結列
    receipt	MIX05GOVADD_FREEZE_RECEIPT	2027-12-31
    t1_record_sha256	<64 hex>
    series	M3	<64 hex>
    series	M4	<64 hex>
    mon	MON-C
    utc	2028-01-20T03:00:00Z

三、MON 核對檔 gov_addendum/MANIFEST_CHECK_<D>.txt（D-061 Q5；7.2）
  格式規則同第二節。第一個資料列：
    check<TAB>MIX05GOVADD_MANIFEST_CHECK<TAB><D>
  其後每鍵恰一列：
    manifest_file<TAB>MANIFEST_MIX05GOVADD_<D>.json
    manifest_sha256<TAB><清單檔位元組的 sha256>
    result<TAB>PASS                                   只有 PASS 才可用；其他值＝未完成（輸入不符）
    mon<TAB>MON-<代號>
    utc<TAB>YYYY-MM-DDTHH:MM:SSZ
  T2 另要求 MANIFEST_MIX05GOVADD_<D>.json 本身已 commit 且在 origin，且已 commit 的內容 sha＝核對檔所列 sha，並照常做 T4 全部內容核對。

四、SPA 競爭欄模式（D-061 Q10）
  2029／2030 評估日若 JSON 中某格已定案（locked），T1 仍依同一 G_D 重算該格序列，但：
    只寫 spa_only_series_<D>_<格>.csv 並記入 T1 紀錄 spa_only（含 file_sha256、series_sha256、前綴核對）；不寫凍結列、不做 3.3 核對（JSON 已無該格 strict 值）。
    核對方式：截至該格最近一次凍結列末日的前綴 sha、首日、筆數必須與該凍結列相同；找不到凍結列或不同 → 未完成（序列不一致），不寫任何檔。
  T2 只把該序列加入層一 SPA 的競爭欄（p_SPA_L1 因而只會變大）；不進摘要表、不出 judge／excess 檔、不算 S1～S6、不參與 B-VOL 判讀。
  為了得到 d、d̃（需要該格兩個宣告下的 σ*、h 與基準序列），T2 在內部對該格呼叫 benchlib.judge；其輸出只用於重建，判讀捨棄、不寫檔。
  內部 judge 失敗 → 整份未完成（輸入不符）。

五、DECISIONS 的 T5 稽核列（D-061 Q17；8.5、MON-B 2）
  T5（MON 對 benchlib v1.5 的稽核）完成後，由總監在 governance/DECISIONS.md 另起一列（不放在表格內），整列逐字符合：
    T5-AUDIT benchlib.py=<sha> benchlib_v14.py=<sha> benchlib_v13.py=<sha> benchlib_v12.py=<sha> result=<PASS|FAIL> auditor=MON-<代號> date=YYYY-MM-DD
  規則：
    1. 行首即「T5-AUDIT」，欄位以單一半形空白分隔，順序固定，行尾不得有空白；sha 為 64 位小寫十六進位。
    2. 任何以 T5-AUDIT 開頭但不符上式的列存在 → 不承認稽核（B-VOL、口徑 A 描述、口徑 B 描述三欄一律「暫定」）。
    3. 四個 sha 與附帶報告第 1.4 節鎖值（govadd_common.BENCHLIB_LOCK）不完全相同的列略過（屬其他版本）。
    4. 其餘列中 date ≤ 執行日（UTC）的最後一列（檔案順序）為準；result＝PASS 才算已稽核。
    5. 正式模式另要求 DECISIONS.md 工作目錄＝HEAD 且最後一次修改的 commit 已在 origin；否則不承認稽核。
    6. 稽核判定與所依據的列號、DECISIONS sha、commit 記入 REPORT_<D>.json 的 inputs.t5_audit_q17 與 bvol.t5_audit。
  範例（sha 以第 1.4 節鎖值填入）：
    T5-AUDIT benchlib.py=063fab08…（64 位） benchlib_v14.py=9a2ff471…（64 位） benchlib_v13.py=2ec9a540…（64 位） benchlib_v12.py=83a95957…（64 位） result=PASS auditor=MON-T5 date=2027-11-30

六、其他裁決的落點（D-061）
  Q1 judge 一律 v1.5（內建 v1.4／v1.3／v1.2 底線）；Q2 S6 以口徑 B（N＝14）為準、口徑 A 並列；Q3 當日全部 judge 合併判讀；
  Q6 檔名照第一節，未完成紀錄另存新檔；Q8 excess 浮點 %.17g；Q11 S6-d 跨宣告（TRAIN、PRE）全部取最小；Q14 S1～S5 非有限值＝未達標；
  Q16「未完成」優先於「中期只描述」（statuses 與整份未完成兩處）；Q18(b) 5.0 抄本以 JSON sha 比對原檔。
  Q7：工具（tools/）與報告（gov_addendum/）分開 commit——屬總監操作，工具不 commit。
