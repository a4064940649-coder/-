MON-55 稽核報告：MIX-05 前推工具 v4（FWD-03；commit 662a5565；CODE_v4.sha256＝7f3b360c…84a9）——2026-12-31 首判前獨立對抗稽核
==========================================================================================================
數據監控組，2026-12-06（UTC）。監控員未參與 MIX-05／FWD-01～03。只用唯讀 git（--no-optional-locks）；未寫 forward/ 頂層任何檔；未碰 o_g8p2a_protocol_addendum、
live_tracking、o_forward_infra_live、audit_daily/log.csv；不連網、未用 TAIFEX；一律 python3 -I -B。
紀律核對：forward/ 頂層 31 檔在每支攻擊腳本前後 sha＋mtime_ns 完全相同（各 *_results.csv 的 Z 列）；snapshot_before.csv／snapshot_after.csv（forward/ 遞迴 844 檔）相同。
  註：稽核期間 HEAD 由 662a5565 前進到 4fab8bb2（每日例行）→ 4b3d29e5、59ae3944（總監的「MON-55 稽核進行中快照」，只含本資料夾檔案與每日例行資料）；
  已在 59ae3944 重跑完整性（11/11 OK），v4 程式、CODE_v4、凍結檔、PREREG 均未被觸及；收尾時 HEAD 再前進到 7356839b（MIX-06-SEL 選題盤點），mix05／swing02／long_base_v3／o_ext_canslim_xs／s75 無任何變動，CODE_v4 列出檔 sha 仍全符。.git 的 HEAD／refs 變動為上述 commit 所致，非本監控員所為。
git 攻擊用的暫存 repo 以 Python 直接寫 git 物件（blob／tree／commit／refs／reflog／shallow）建在 scratchpad，未執行任何寫入型 git 指令。

總判定
------
完整性 11/11 OK；策略規則 0 處改變（獨立 AST：規則相關函式 27 個中 24 個逐 AST 相同，3 個只差字串／變數名，見二）。
MON-54 的 14 項（N1～N9、N11～N15）：確實修好 9 項（N3、N6、N7、N9、N11、N12、N13、N14、N15），只修到一部分 4 項（N1、N2、N4、N5），N8 修好但有小繞過。
新攻擊 66 項（git／環境 26、資料／流程 36、補充 4），發現新缺陷 16 項：阻斷 0、重要 5、次要 11（其中 5 項是「誤擋合法執行」的可用性問題）。
首判 2026-12-31（monthly_check_v4）：可以執行（有條件，見「各工具判定」與第七節）。沒有任何缺陷會讓合法的 12-31 正式執行被誤擋——
只要遵守第七節的 5 項條件；最可能誤擋的是他組在 swing02／long_base_v3／o_ext_canslim_xs 新增或修改 .py（U04）。

各工具判定（2026-12-31 首判／2026-Q4 名單）
- monthly_check_v4（12-31 晚 decision、01-04 晚 execution）：【有條件可用】。
  12-31 全時序實測正確：資料未齊 → rc2（E01～E03），齊備 → --dry rc0、正式 rc0、counted True（E04），01-04 執行列 rc0（E05）；真實停牌 2025-06 照常通過（U01）；
  正式模式在真實 git／CODE_v4／-I／import 防護下 --dry rc0（U02）。
  條件：(1) commit 前人工核對延伸含息檔 2026-10-23～12-31 每日報酬＝tsd 0050 收盤比（v4 完全沒核對，重要缺陷 D1；本資料夾 P01：×0.92 使 range→bear 而 rc0）；
  (2) 延伸含息檔 ≤2026-10-22 的列必須逐字取自 e50_spliced.csv（否則 rc4，P04）；(3) 他組 12-31 前不得在三個登錄目錄新增／修改 .py（U04）；
  (4) 在含錨點 b3f82215 的 repo 執行（新 session 預設 50 層淺層 clone 會不含，見 R13）；(5) 01-04 先確認日曆已含 01-04 再跑 --ohlc（E06），並人工核對 OHLC 與 tsd 0050 開收盤（P06）。
- register_inputs_v4 → acceptance_check_v4 → picks_snapshot_v4（2027-01 產生 2026-Q4 名單）：【有條件可用】。全流程 E07 通過（登錄→驗收 PASS→選組 #1→名單 10 檔）。
  條件：(1) 名單前人工比對選定組面板 10-23～12-31 的 AMT、H、L、VOL、MK 與 tsd（A5 只比 C、O、CHG；A01：第 1 名 2352 的成交值被改即被換掉而 A5 PASS）；
  (2) 登錄、驗收、名單在同一晚連續完成，且不與 tsd 每晚更新同時跑（A09 rc5；A04：驗收後 tsd 被上游事後修正 → 選定組被 N4 永久拒跑，規則上無出路）；
  (3) 任何 status＝FAIL 的驗收紀錄，總監須以 forward/acceptance_v4_log.txt 的 tee 紀錄確認確為程式產生，才可 commit（A05、A08：手寫 FAIL 仍可跳過資料正常的組）。
- forward_eval_v4：與首判無關（第一次使用 2027-12-31 中期）。【暫不可用於正式評估，須先修】D3、D4、D5，並補上「輸入組含息檔前推段」的核對（同 D1，評估的 K1～K4 直接依賴它）。

一、完整性（任務 1；mon55_integrity.py → integrity_results.csv，11/11 OK；在 662a5565 與 59ae3944 各跑一次）
- CODE_v4.sha256＝7f3b360c…84a9（與任務單相同）。列出 51 檔（含註解列中的 SPEC_v4 與 9 支測試程式）現檔 sha 全符。
- 每一檔與 CODE_v4 本身：現檔＝HEAD blob，且以 Python 重算 git blob id 與樹中 id 相符（排除物件庫被改的可能，見 D8）。forward/ 工作樹乾淨（含未追蹤檔）。
- v4 程式 7 支、CODE_v4、SPEC_v4：662a5565 的版本＝現檔，之後（所有 ref）沒有任何 commit 觸及。
- 凍結檔、PREREG、v1～v3 程式／SPEC／CODE／test_v2／test_v3、nav_hist、hist_ref_v3、凍結含息檔共 459 檔：可見歷史中每一個觸及它的 commit（460 個檔×commit）內容都＝現檔
  （MIX-05 凍結 commit 0f594630 之後）；唯一差異是 cslib.py 在 6c0c633f（2026-11-21，早於凍結）的舊版，預期內。
- 凍結依賴登記值 CODE_v4＝CODE_v3＝CODE_v2＝CODE.sha256；CODE_v3、CODE_v2 列出檔全部仍相符；PREREG.txt＝PREREG.sha256＝57ded5ca…。
- 注意：repo 是淺層 clone（邊界 6c0c633f，2026-11-21）；錨點 b3f82215 與凍結 commit 都在可見歷史內，但邊界之前的歷史本 repo 無法驗證。

二、規則是否改變（任務 2；mon55_rules_ast.py → rules_ast_results.csv；不使用 FWD-03 的腳本）：0 處
- 逐檔比對 v3→v4 每一個頂層函式與類別方法（去 docstring 的 ast.dump）。規則相關 27 個：decide、execution、norm、month_rows、compute_picks、check_signal、
  nav_frame、compare、finalize、check_window、keys_for、month_last_trading_day、year_last_trading_day、trading_lag、panel_digest、arr_sha、truncate_synth、
  configure、restore、load、panel_info、usable_last、hist_digests、verify_hist → 24 個完全相同；d_digest（區域變數 F 改名 F_）、read_strict（加 data／label 參數，
  只用於讀 HEAD 版凍結含息檔）、verify_loaded_set（訊息中 v3→v4）→ 語意相同。
- v4 對凍結模組的屬性指派只有 SL.CACHE、SL.E50_SPLICED、SL.END、MX.END（載入層，同 v3），以及 np.load、pd.read_parquet 的暫時包裝（同 v3）；無任何規則常數。
- 使用到的凍結名稱集合 v3＝v4（7 對檔案全部相同）。常數差異全屬程序（KEYS 加 e50_tr_close／ma200／ret60＝N12；HALT_CAP 等新程序常數）。
- 新增的 load_frozen 以明確路徑依序載入 7 個凍結模組；凍結程式內的 import 都命中 sys.modules，載入後插入的 sys.path 被移除。E07 驗收 A1（nav 15 欄逐位元組）PASS，
  證明此載入方式與 v3 結果相同。

三、MON-54 N1～N9、N11～N15 逐項複核（本次新攻擊；id 見各 CSV）
| 項 | 判定 | 本次證據 |
| N1 停牌／缺漏 | 部分修好 | tsd 或 OHLC 有 0050 列 → rc4（H08）；tsd 未更新、或當日只寫一半 → rc2（H05、H06）；連 6 日 → rc4（H03）；真實 2025-06 停牌通過（U01）。
|              |          | 但：兩段各 5 日只隔一天（11 日缺 10 日）→ rc0（H02，D6）；tsd 用「無成交列」列出停牌的 0050 → 誤判 rc4（H04，D7）；
|              |          | 含息檔與 tsd 同步漏列 ≤5 日 → 照寫（H01、H07；R8／R9 設計內）。 |
| N2 含息檔歷史 | 部分修好 | ≤10-22 與 HEAD 凍結檔逐值相同才通過（P05 repr 重寫通過；P04 改 8 位小數 → rc4）。但 10-23 之後完全沒核對：×0.92 → bear、×1.08、12-31 單日 ×0.85 → bear、
|              |          | 甚至凍結檔本身就有的 10-23～11-20 列 ×1.03 都 rc0（P01～P03，D1）。MON-54 N2 的修法原本含「10-23 後對照 tsd 0050」，v4 未做。 |
| N3 月中缺列 | 修好 | 視窗 [上月判斷日往回 261 市場日, d]＋d 之後到下一列；H02／H03／H05 都在視窗內被處理（H02 的問題屬 HALT_CAP 規則本身）。 |
| N4 前推區段 | 部分修好 | C、O、CHG 逐值比對有效（A00、E07；FWD-03 S1）。但 AMT、H、L、VOL、MK 不比（A01 名單改變、A02），且這 4 欄面板與 tsd 歷史上逐值相同、可零成本加入（D2）；
|              |          | 面板與 tsd 同步被改則無法察覺（A03，R8）；選股分數用的本益比／淨值比／殖利率／月營收／財報的前推段沒有任何第二來源（新 R11）。 |
| N5 偽造 FAIL | 部分修好 | JSON 不存在／A2 重算相同／A5 終點在前推區段之前 → 拒（A06、A07）。但 A5 終點由 JSON 決定 → 偽造 end＝面板之後的日期即「重現」（A05，D3）；
|              |          | FAIL JSON 的逐檔 manifest 與登錄 manifest_sha256 未互相核對 → 改動已登錄組＋偽造即可跳組（A08，D4）。 |
| N6 驗收中改檔 | 修好 | tsd 檔在驗收中被改 → rc5、不寫（A09；安全方向）。讀檔與算 sha 之間有 TOCTOU 視窗，但閘門會重算 ≤10-22 摘要與前推區段，驗收階段的競態無法單獨得逞（D16 為名單階段）。 |
| N7 replace | 修好 | 以 --no-replace-objects／GIT_NO_REPLACE_OBJECTS；另發現物件庫層級的偽造（D8，與 N7 同類但不同機制）。 |
| N8 分支／祖先 | 修好（有小繞過） | 淺層邊界截斷錨點 → 拒（G04、G04c）；邊界＝錨點不誤擋（G04b）；懸空 commit 不誤擋（G06）；另一 session push 後 fetch → 依設計拒（G07）。
|              |          | 未 push 時「分支倒帶」只剩 reflog 可見 → 通過，可重寫已 commit 的 12 月判斷（G01，D10）。 |
| N9 根目錄寫死 | 修好 | 程式審閱＋正式模式 --dry 實跑通過（U02）；符號連結資料夾指到 forward/ 的 tracker 被認定為正式（T06）。 |
| N11 import | 修好 | PYTHONPATH、PYTHONUSERBASE（usercustomize、.pth）、PYTHONSTARTUP、cwd 遮蔽、其他 PYTHON* 變數一律無效（I01～I05）。但 git 經 PATH 解析（G03、U03，D9）；
|              |          | 登錄目錄掃描與 CODE_v4 綁住他組目錄，會誤擋（U04，D14）。 |
| N12 mismatch | 修好 | 12-31 寫入後次日修正收盤 +0.3% → rc3＋mismatch 列、原列不動；再跑不重複（X01、X02）。 |
| N13 符號連結 | 修好 | 程式審閱；FWD-03 G11／G12；本次 T05／T06 路徑變形都被正確辨識。 |
| N14 測試模式 | 修好 | 程式審閱（任何非正式 tracker 在 forward/ 頂層 → rc5）。 |
| N15 12-31 休市 | 修好 | 日曆／tsd／含息檔都無 12-31 → decision 12-30、counted False、note 記 N15、rc0（X03）。 |
另：只供測試的參數在正式模式全部被拒（T01～T10）：--tsd-daily、--e50-ref 及其 argparse 縮寫（--tsd、--e50-r）都落到同一變數 → rc5；
tracker 以「forward/./」或符號連結資料夾拼寫仍被認定為正式 → rc5；picks／forward_eval 根本沒有 tsd 參數（argparse 錯誤）。

四、新缺陷（重現：各 CSV 的 id；腳本在本資料夾）
【重要】
D1 0050 含息檔前推段（2026-10-23 之後）完全沒有核對（monthly_check_v4；N2 未完成）。P01：10-23～12-31 每列 ×0.92 → rc0、環境 range→bear（ma200 555.29、60 日報酬 −16.6%）；
   P02：只改 12-31 一列 ×0.85 → rc0、bear；P03：凍結 e50_spliced.csv 本身就有的 10-23～11-20 共 19 列 ×1.03 → rc0。12-31 判斷直接取決於這段約 48 列。
   修法（低成本、機械）：(a) e50_hist_check 的比對終點由 10-22 改為凍結檔最後一日 2026-11-20；(b) 其後每日核對 adj_t／adj_{t−1}＝tsd 0050 close_t／close_{t−1}
   （容差 1e-9），只在 tsd 顯示當日有除權息（close_{t−1}＋change_t ≠ close_t）時跳過；tsd 無該日 → rc2。實證：凍結檔 10-23～11-20 與 tsd 收盤比最大差 8.9e-14；
   2025-01～2026-11 共 451 日只有 5 日（2025-01-17、06-18 分割、07-21、2026-01-22、07-21 除息）不符，全是除權息日。同一核對也應套用在輸入組的含息檔（forward_eval 的 K1～K4 依賴它）。
   12-31 前不改程式時：總監在 commit 前以上式人工核對（第七節條件 1）。
D2 驗收 A5／閘門 N4 只比 C、O、CHG（N4 未完成）。A01：把組 A 第 1 名 2352 的 AMT 在 10-23 後改成 1 → A5 ok、名單 2352 換成 3006（流動性門檻 60 日均成交值 ≥3e7）；
   A02：全部股票 H、L、VOL ×1.5、MK 1→2 → A5 ok。實測面板 AMT、VOL、H、L 在 2026-10-29 與 tsd amount、volume、high、low 1091 檔逐值相同 →
   修法：forward_segment_check 加比 H／L／VOL／AMT（同一套對照規則）與 MK 對 tsd market。
D3 FAIL 重現閘門的 A5 終點取自 FAIL JSON（可被偽造者控制）。A05：抄真 PASS JSON 改成 FAIL、A5.end＝2027-01-15（面板只到 01-08、tsd 到 01-15）並 commit →
   閘門「重現 A5（日期集合不同）」→ 跳過資料正常的組 #1、選 #2。修法：重算一律用 end＝usable_last(該組面板)，並要求 J['A5']['end']＝usable_last，否則拒。
D4 FAIL JSON 的逐檔 manifest 未與登錄 manifest_sha256 互相核對（三-1 (f) 也因此沒被強制）。A08：事後改動已登錄組 #1 的含息檔一列，偽造 FAIL（manifest_sha256 照登錄值、
   逐檔 dict 改成改後 sha、fail_reasons＝A2）→ 閘門重現 A2 → 跳過 #1。修法：reproduce_fail 先以 sha_text 重算 J['manifest'] 必須＝登錄 manifest_sha256，
   或直接改讀已 commit 的 inputs_manifest_v4_<組號>.json 的逐檔 sha。
D5 （可用性）tsd 事後修正會讓已 PASS 的組在閘門被 N4 永久拒跑，規則上沒有出路（卡死）。A04：組 #1 PASS 後 tsd 修正一檔一日收盤 +0.05 → 閘門拒；資料組依新 tsd 重建組 #2
   並驗收 PASS → 閘門仍先選 #1 再拒，#2 永遠輪不到。這不是假設：raw/tsd_extra/daily/_revisions.tsv 已記錄上游在隔天改寫 2026-11-30、12-01 兩天的檔，
   update_daily.py 註明「上游事後改了舊檔也會跟著更新」。修法（擇一，機械）：(a) 閘門 N4 不符且 tsd 檔 sha ≠ 驗收 JSON 的 A5.tsd_files（tsd 已在驗收後變動）→
   把該組視同「重現的 FAIL」跳過並記錄，改選下一個 PASS 組；(b) 登錄時把前推區段的 tsd 月檔複製進輸入組並列入 manifest，A5／N4 對該快照比對，另以現行 tsd 比對結果只記錄差異。
   2027-01 名單：登錄→驗收→名單同晚完成可把風險降到很低；2027-12 起的評估一定會碰到。
【次要】
D6 HALT_CAP 只限單段連續日數。H02：12-16～22 與 12-24～30 兩段各 5 日、只隔 12-23（11 個交易日缺 10 日），含息檔與 tsd 同步刪 → rc0。修法：再加「視窗內停牌總日數 ≤5」
   （0050 歷來只有一次 5 日停牌，不影響真實資料）。
D7 tsd 有「無成交列」（close NaN、volume 0；2026-10 有 234 筆 twse），v4 把任何 0050 列都當成「有成交」。H04：若停牌的 0050 以這種列出現 → rc4（誤擋，安全方向）。
   修法：只把 close＞0（或 volume＞0）的列當成交。
D8 物件庫偽造可騙過 check_records。G02：改寫 HEAD 版 tracker 的 loose 物件檔（物件 id 不變；本 repo gc.auto＝0，新 commit 都是 loose）→ git show 輸出偽造內容、核對通過；
   G08：objects/info/alternates 放同名不同內容的物件、刪本地物件 → 通過。修法：對讀到的每份 HEAD／歷史內容以 sha1("blob <長度>\0"＋內容) 重算並與 ls-tree 的 id 比對
   （commit／tree 物件同理）。需要 .git 寫入權，屬 R3 一類，但修法便宜。
D9 git 以 PATH 解析（-I 不清 PATH）。G03：PATH 前放假 git（只改 show HEAD:…tracker 的輸出）→ 未 commit 的 12 月 bear 通過；U03：正式模式 --dry 呼叫了 PATH 上的 git 50 次。
   修法：寫死 /usr/bin/git（並核對 realpath／sha），或 shutil.which 結果須等於寫死值。
D10 分支倒帶（未 push）只留在 reflog。G01：main 退回前一個 commit（等同 reset --hard HEAD~1）、工作目錄回到 11 月 → 通過，可重寫 12 月判斷。
   修法：stray 核對改用 rev-list --all --reflog（唯讀）；程序上每次 commit 後立即 push（refs/remotes 會保護，G07 證明會拒）。
D11 OHLC 檔沒有任何核對。P06：01-04 開盤 ×1.05 → rc0，execution 列記錄假開盤。修法：對照 tsd 0050 當日 open／close（容差 0）。執行列只供描述，影響小。
D12 日曆未確認執行日就寫 execution 列。E06：含息檔與 OHLC 已有 01-04、tsd／trading_days 還沒更新 → rc0，exec_date_market 空白、note 註記，之後也不會補 confirm 列。
   修法：exec_date_market 為空 → rc2 不寫。另（H08 觀察）：先以 halted_ffill 寫了 decision、之後 OHLC 證明當日有成交 → 只有 rc4 拒寫，tracker 不留「前列實為缺漏」的痕跡；
   建議此時寫一列 data_error 留痕。
D13 （可用性）N2 要求 ≤10-22 浮點逐值相等，但 SPEC 十-2 沒寫「延伸含息檔 ≤10-22 的列須逐字取自 e50_spliced.csv」。P04：改以 8 位小數輸出 → 5485 列不同、rc4。
   修法：寫進總監清單與資料組交付規格（程式不必改）。
D14 （可用性）登錄目錄掃描與 CODE_v4 把他組目錄綁進 MIX-05。U04：LONG 組在 long_base_v3/ 新增任何 .py → 所有 v4 程式 rc5；CODE_v4 還登記了 swing02／long_base_v3／
   o_ext_canslim_xs 的 run.py、dryrun_checks.py、build_base_v3.py、s139_on_v3.py、verify_longlib.py（非執行鏈），他組合法修改並 commit 也會 rc5，且只能另出 CODE 版本。
   這三個目錄 12-06 當天仍有其他研究 commit。修法：凍結的 swinglib／cslib／longlib 複製到 mix05/frozen/（新版時），登錄目錄只剩 MIX-05 自己的；12-31 前以程序處理（第七節條件 3）。
D15 （可用性）tsd 每晚原地重寫當月檔，驗收期間被重寫 → rc5（A09，重跑即可）。SPEC 十未提醒避開 tsd 更新時段。
D16 名單階段的 TOCTOU：loader_v4.load 讀檔與 manifest_of 算 sha 是兩次獨立讀取；閘門檢查之後、名單載入期間若有另一程序換檔再換回，名單會用到換過的資料而 manifest 相符。
   需要同時執行的惡意程序（接近 R5），未實作攻擊。修法：先把輸入檔讀進記憶體（或複製到私有暫存資料夾）算 sha，再從同一份位元組載入。

五、誤擋合法 12-31 執行的風險（任務 5）
- 不會誤擋（實測）：資料未齊的各種時序都是 rc2 等待、齊了即 rc0（E01～E04）；01-04 rc0（E05）；真實 2025-06 停牌（U01）；含息檔以 repr 重寫（P05）；
  淺層 clone 剛好含錨點（G04b）；懸空 commit（G06）；正式模式 --dry 真實資料 rc0（U02）；12-31 休市走 N15（X03）；N12 修正留痕 rc3 不會擋後續（X01）。
- 會誤擋（依可能性排序）：
  1. 他組在 swing02／long_base_v3／o_ext_canslim_xs 新增或修改 .py → rc5（D14、U04）。
  2. 新 session 的淺層 clone 不含 b3f82215 → rc5（R13）：本 repo 15 天 425 個 commit，錨點之後已有 8 個；create_session 預設 clone_depth＝50，
     以目前速度（約每天 28 個）兩天內新 clone 就不含錨點。12-31 若在新 session 執行，須先 git fetch --deepen（或 --shallow-since=2026-12-01）並確認 merge-base --is-ancestor。
  3. 資料組重新產生延伸含息檔時改了 ≤10-22 的數字格式 → rc4（D13、P04）。
  4. 另一 session 對同一分支 push 觸及 forward/ 紀錄的 commit 後 fetch → rc5（G07，依設計）。
  5. 0050 真停牌而 tsd 以無成交列列出 → rc4（D7）；停牌 >5 日 → rc4（R9 設計）。
  6. 2027-01 名單：tsd 在驗收後被上游修正 → 永久 rc5（D5）；驗收與 tsd 更新撞期 → rc5（D15）。
  7. /nonexistent/fwd_v4_no_pyc 被建立 → 所有 v4 程式 rc5（程式審閱；任何人可造成，只是 DoS）。

六、12-31 首判全流程（任務 4；合成延伸資料＋測試 tracker／模擬提交；mon55_data_e2e.py E01～E07）
12-31 16:00 只有含息檔 → rc2；19:00 tsd 到 12-31、trading_days 未更新 → rc2；20:00 tsd 與 trading_days 都到但含息檔只到 12-30 → rc2；
21:00 三者齊 → --dry rc0、正式 rc0（decision 12-31，last_calendar_day，counted True）；01-04 晚 --ohlc → rc0，decision 一致不重寫、execution 01-04。
登錄組 #1 → 驗收 PASS（A5 53 日）→ 選組 #1（E07）；同組名單 10 檔與 FWD-03 E4 完全相同（A00）。tsd 在 12-31 晚上更新這個現實情境沒有問題：
程式只要求「跑的當下」tsd 涵蓋所需日期，未涵蓋一律 rc2，不會寫錯。

七、SPEC 十「總監 12-31 收盤前必做」是否足夠：大致正確，但缺下列 5 項（建議總監直接照做，不必改程式）
1. commit 12-31 decision 前，以「adj_t／adj_{t−1}＝tsd 0050 close_t／close_{t−1}」核對延伸含息檔 10-23～12-31 每一日（D1；11-21 之後的列尤其要核）；結果記入 ERRATA。
2. 交付規格：延伸含息檔＝e50_spliced.csv 原檔逐字＋其後新增列（D13）。
3. 12-30 前通知 LONG／SWING 等組：12-31～01 月名單完成前，swing02／long_base_v3／o_ext_canslim_xs 不得新增或修改 .py（D14）；12-31 下午先跑一次 --dry 確認。
4. 在含錨點的 repo 執行；每次 commit 後立即 push（D10、R13）。
5. 01-04：確認日曆（tsd、trading_days）已含 01-04 再加 --ohlc 重跑（D12）；人工核對 OHLC 01-04 開收盤＝tsd 0050（D11）。
另 2027-01 名單：登錄→驗收→名單同一晚、避開 tsd 更新時段（D5、D15）；名單前人工比對選定組 AMT／H／L／VOL／MK 前推段與 tsd（D2）；FAIL 驗收紀錄須有 tee log 佐證（D3、D4）。
SPEC 九的「N2、N4、N5 全修」措辭過度，應改為「部分」，並把 D1～D5 列入 ERRATA。

八、殘餘風險 R1～R10 複核與新增
R1 維持（MC04 設計外）。R2 維持；靜態休市日表仍是最便宜的獨立來源（屬使用者決定）。
R3 可再低成本收窄：reflog 納入 stray 核對（D10）、對讀到的物件重算 id（D8）、每次 commit 後 push。
R4、R6 維持。R5：git 以 PATH 解析可低成本關閉（D9）；其餘（改直譯器、site-packages、sitecustomize）維持。
R7 部分由程式強制的說法不完全成立：三-1 (f)「已登錄組的檔被改 → 選組拒跑」只在 FAIL 重算時檢查、且可被逐檔 manifest 偽造繞過（D4）；PASS 組被改則由 verify_hist／N4／verify_loaded_set 擋下（安全）。
R8 被低估：含息檔前推段其實「完全沒比」而不是「與 tsd 比」（D1）；面板前推段只比 3 欄（D2）。tsd 是唯一第二來源這一點本身維持。
R9 維持，另加總日數上限（D6）。R10 維持：本稽核期間總監兩次快照 commit 都沒有觸及 forward/，正式模式只用了 --dry。
新 R11：選股分數的前推段輸入（本益比、淨值比、殖利率、月營收 2026-10／11、2026Q3 財報）由 manifest 釘住檔案，但沒有任何第二來源核對；上游錯誤直接進名單。
新 R12：tsd 上游會事後修正（_revisions.tsv），使 N4／A5 的結果與執行時間有關（D5）。
新 R13：淺層 clone 深度（見五-2）。

九、建議
12-31 前：不改程式（新程式需要再稽核、風險大於收益），照第七節 5 項條件執行 monthly_check_v4；總監在 ERRATA 記錄 D1～D16 與條件核對結果。
2027-01 名單前（若來得及）或 2027-03-31 名單前：出 v5 修 D1、D2、D3、D4、D5（都是小改：比對終點、加 4 欄、固定 A5 終點、核對 manifest、tsd 修正的機械規則），
順手修 D6、D7、D8、D9、D10、D11、D12、D16；D14 需搬移凍結檔，可在 v5 一併處理。forward_eval 第一次使用（2027-12-31）前必須完成。

檔案（agents/data_monitor/mon55/）：FINDINGS.txt；mon55_snapshot.py（snapshot_before.csv、snapshot_after.csv）；mon55_integrity.py（integrity_results.csv、integrity_stdout.txt）；
mon55_rules_ast.py（rules_ast_results.csv、rules_ast_stdout.txt）；mon55_git_env.py（git_env_results.csv、git_env_stdout.txt；26 項）；
mon55_data_e2e.py（data_e2e_results.csv、data_e2e_picks.csv、data_e2e_stdout.txt；36 項）；mon55_extra.py（extra_results.csv、extra_stdout.txt；4 項）。
大型合成資料在 scratchpad/mon55（稽核結束已刪除；以 mon54_e2e/cache_A 為起點可重建）。
