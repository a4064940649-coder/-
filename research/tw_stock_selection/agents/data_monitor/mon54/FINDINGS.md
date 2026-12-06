MON-54 稽核報告：MIX-05 前推工具 v3（FWD-02；agents/mix05/forward/*_v3.py、fwdv3lib.py、loader_v3.py、hist_ref_v3.json、CODE_v3.sha256、FORWARD_SPEC_v3.txt）
==========================================================================================================
數據監控組，2026-12-06（UTC）。監控員未參與 MIX-05／FWD-01／FWD-02。只用唯讀 git（--no-optional-locks）；未寫 forward/ 頂層任何檔；
未碰 o_g8p2a_protocol_addendum／live_tracking／o_forward_infra_live／audit_daily/log.csv；不連網、未用 TAIFEX。一律 python3 -I -B。
紀律核對：snapshot_before2.csv 與 snapshot_after.csv（forward/ 22 檔＋.git/index、HEAD、refs 的 sha＋mtime_ns）完全相同。
  註：稽核進行中 HEAD 由 b3f82215 前進到 dd00b789（「MON-54 稽核進行中快照」，非本監控員所為，內容只有本資料夾的 2 個檔）；
  snapshot_before.csv 是該 commit 之前的快照，snapshot_before2.csv 為之後的基準。
git 攻擊用的暫存 repo 是以 Python 直接寫 git 物件檔（blob／tree／commit／refs）建在 scratchpad，未執行任何寫入型 git 指令。

總判定
------
規則未改（任務 4：0 處）；凍結與 v2 檔未改（任務 1）；MON-53 10 項中 1（阻斷）、3（偽造 PASS）、4、7、8、9、10 確實修好，2、5、6 只修到一半。
新缺陷 15 項：阻斷 0、重要 8、次要 7。2026-12-31 首判可以照 v3 執行，但有條件（見「各工具判定」）。

各工具判定（可否用於 2026-12-31 首判／2026-Q4 名單）
- monthly_check_v3：有條件可用。條件：(1) 12-31 晚含息檔必須有 12-31 這一列才跑；若含息檔沒有 12-31 卻已有 1 月的列（halted_ffill），
  總監須先以 tsd_extra 日 K 或 OHLC 檔確認 0050 當天確實停牌，才可 commit（N1）；(2) 跑之前人工核對含息檔 ≤2026-10-22 的列與凍結的 e50_spliced.csv 逐列相同、12 月沒有缺日（N2、N3）。
  正式模式 --dry 實測（v3 已 commit）：git／CODE_v3／-I 核對全部通過，2026-11 判斷 range，未寫檔（O1）。
- register_inputs_v3 → acceptance_check_v3 → picks_snapshot_v3：有條件可用。E2E（合成延伸到 2027-01-08、真實固定路徑輸入、模擬提交）全流程通過：
  登錄 371 檔 → 驗收 PASS（A1～A4、B 差 0）→ 名單 10 檔、lag 7、late False。條件：(1) 驗收在固定的時段內執行，期間不得動任何輸入檔（N6）；
  (2) 只把 status＝FAIL 的驗收列當作「跳過」的依據之前，總監須確認有對應的 JSON 檔且 sha 相符（N5）；(3) 名單產生前須另外核對前推區段（10-23～12-31）的面板資料（N4）。
- forward_eval_v3：與首判無關（2028-01 才要用）；git 錨點的 N7～N9 須在 2027-12-31 中期檢視之前修好。

一、完整性（任務 1；mon54_integrity.py → integrity_results.csv，27/27 OK）
- CODE_v3.sha256 共 22 列（含註解列中的 SPEC_v3、make_hist_ref、3 個測試程式）、CODE_v2 15 列、CODE 10 列，全部與現檔相同；PREREG＝57ded5ca…。
- 與 CODE_v2／CODE 共同的 8 列登記值相同；mix04lib_copy／mix02_mixlib_copy 與 agents/mix04 的原檔相同。
- 凍結檔、v2 檔、SPEC v1/v2、nav_hist 共 26 檔：在 dd00b789、b3f82215、d8c83d65、10862539、ffee979c 五個 commit 中都與現檔逐位元組相同。
- b3f82215 只新增檔；ERRATA.txt（5209→7179B）、BACKLOG.md 都是只追加。agents/mix05 工作樹＝HEAD；CODE_v3 列出的檔全部已 commit。

二、規則是否改變（任務 4）：0 處
- v2→v3 的 execution、norm、month_rows、compute_picks、finalize、check_window、keys_for，AST 去掉 docstring 後完全相同。
- decide 呼叫的凍結規則函式相同（regime_on_rows、regime_daily、target、month_last_trading_day）；v3 只多了「停牌時向前帶」的分支。
- v3 程式指派到凍結模組的屬性只有載入層用的 SL.CACHE、E50_SPLICED、END、MX.END，再加上 np.load（innov 截斷）與 read_parquet（記錄讀到的檔）的包裝，沒有任何規則常數。
- 措辭上的注意（次要，寫入 ERRATA 即可）：PREREG 三-2 寫「月底＝0050 含息檔最後一個有列的日期」，v3 三-4 停牌時用市場月底日、並以向前帶的方式（引擎口徑）計算。
  依 PREREG 六-2「以引擎為準」，不算規則變更，但兩處文字不一致。PREREG 八-1 寫的 correction 列，v3 沒有實作。

三、MON-53 10 項逐項複核
1 阻斷（innov 截斷）：已修。延伸快取（innov 補到 2027-01-08）的驗收、B 診斷（END＝01-08）、名單（END＝2027-01-01）都能正常執行（E3、E4）。
2 git 為準：只修到一半。未 commit、就地改、刪檔、非追加、硬連結、被 .gitignore、GIT_DIR 注入、空 repo 都被擋下（G02、G07～G10、G14、G15）。
  另有 4 種新繞過方法：N7（refs/replace）、N8（detached HEAD／分支）、N9（上層假 .git）、N13（符號連結／非 ASCII 檔名）。
3 偽造驗收：偽造 PASS 已被擋下（閘門會重算 ≤10-22 摘要）；但偽造 FAIL 沒有被擋下（N5）。
4 真實模式只寫 forward/、登錄制：已修（O3～O6）；但選組結果仍能經 N5、N6 被操弄。
5 驗收涵蓋：≤10-22 部分已完整。實測 D 的鍵全部在摘要內，只有 info／ci／rate_last 不在，三者都是衍生值。前推區段完全沒有驗收（N4）；月檢用的含息檔也沒有驗收（N2）。
6 交叉日曆：程式邏輯已修（M11～M14 正確拒絕），但交叉來源不是獨立來源（N10）。
7 inode：已修（O2；FWD-02 的 MC13／MC14 迴歸）。
8 實際 import 的模組：已修；但有新的植入管道（N11）。
9 mismatch 去重鍵加 sha：已修；但「收盤不同、環境相同」的修正完全不會留痕，與 SPEC 三-4 (d) 的寫法不符（N12）。
10 文字更正：SPEC_v3 第九節已列入。

四、新缺陷（重現：見各 *_results.csv 的 id；腳本在本資料夾）
【重要】
N1 三-4 停牌規則會把資料缺漏靜默當成停牌（monthly_check_v3）。M02：含息檔缺 12-31、但有 01-04，而 OHLC 檔與 tsd 都顯示 0050 當天有成交 → rc0，
   以 12-30 的值寫入 decision。M03：整個 12 月 21 個交易日都沒有列 → rc0，用 11-30 收盤寫 2026-12 判斷（bear；正常資料下是 range）。
   R8 其實可以低成本修：tsd_extra/daily 有 0050 的逐日列，真實停牌的 2025-06-11～17 在 tsd 中正好沒有 0050 列；可規定 tsd 或 OHLC 檔有 d 的 0050 列 → rc4，
   並設停牌最長日數（例如超過 5 個交易日 → rc4）。
N2 月檢使用的 0050 含息檔沒有任何歷史核對。M06：判斷日前第 62～200 列（2026-03-12～10-01，全部在 ≤10-22 範圍內）×1.10 → rc0，環境 range→bear，沒有任何警示。
   這份檔與已驗收的輸入組無關，任何檔都能用。修：monthly_check 核對含息檔 ≤2026-10-22 的列等於 git HEAD 的 e50_spliced.csv（或 hist_ref 加一個摘要），
   並核對 10-23 之後的逐日報酬與 tsd 0050 收盤比（非除息日）一致。
N3 月中缺列不會被發現。M05：含息檔缺 12-10～12-24（11 個交易日）→ rc0，note 空白；200 日均線 558.66（正常 566.15）、60 日報酬 −1.7%（正常 −9.35%），
   本例環境剛好沒有翻轉。修：要求 [d−260 個交易日, d] 的每個市場日都有列，三-4 的停牌（經 N1 核對）除外。
N4 驗收完全不涵蓋前推區段，也沒有第二來源比對。S1：延伸面板中 3006（組 A 第 11 名）10-31 之後的價格漸增到 ×1.35 → 驗收 PASS（A2、A3 都相同），
   名單從 6277 換成 3006。資料組在 11～12 月的任何錯誤都會直接進入名單。修：名單閘門比對面板 10-23～訊號日的 C／CHG 與 tsd_extra/daily 收盤（容差 0），
   不符 → 拒；含息檔比對方式同 N2。
N5 偽造 FAIL 可以跳過先登錄的組。S2：對組 #1（資料正常）手寫一列 status＝FAIL 的 ledger（JSON 不存在、sha 全 0）並 commit → 閘門跳過 #1，選用 #2（名單＝組 B）。
   real_gate 對 FAIL 列完全不核對。修：FAIL 列也要核對 JSON 存在、sha＝ledger、official＝True、JSON 內程式 sha 與 CODE_v3 相符；最好由閘門重算該組的 A2／A3，
   若重算結果相同 → 拒跑，由總監查明。
N6 可在驗收執行中改動輸入檔，製造 A4 FAIL，讓資料正常的組永久作廢。S3：A1～A3 算完後，在 B 診斷期間對含息檔多寫一個換行，結束後還原 →
   rc1 FAIL「A4 執行期間輸入檔被改動」，檔案已回到登錄值，但該組不得重驗，之後只能選後登錄的組。
   修：「執行期間被改動」改成 rc5 拒跑（不寫 ledger、可重跑），不要記成 FAIL。這與 N5 一起使「預覽後挑組」（R6）變得容易。
N7 refs/replace 可繞過 git 為準的核對（G03）：git replace 把 HEAD 中 tracker 的 blob 換成 12 月 bear 的版本，工作目錄就地改列 → check_records 通過；
   但 commit 物件內實際仍是 bull。錨點清掉了 GIT_* 環境變數，卻沒有設定 GIT_NO_REPLACE_OBJECTS。修：git 呼叫加 --no-replace-objects（G03fix 驗證後被擋下）。
N8 detached HEAD 或分支可以重寫已 commit 的判斷（G04、G05）：HEAD 指回 12 月列寫入前的 commit（或從那裡分出的分支 alt）→ 可重新寫 12 月判斷並「commit」，
   main 上原本的 12 月 bull 依然存在。這不是改寫歷史，R3 涵蓋不到。修：以 git log --all -- <紀錄> 找出不是 HEAD 祖先的 commit → 拒；
   並要求 HEAD 的祖先中包含 b3f82215 這類已知錨點。
N9 上層假 .git 可取代真 repo（G06）：find_repo_root 往上找到第一個 .git 就停；在 forward/ 與 /home/user/- 之間任一層（例如 research/tw_stock_selection/）
   git init 一個假 repo，提交全部程式與竄改過的紀錄，就能通過核對（外層 repo 不會顯示巢狀的 .git）。修：repo 根目錄寫死為 /home/user/-（並核對 rev-parse 結果）。
N10 交叉日曆不是獨立來源：raw/ext_ownership/trading_days.txt 由 build_lists.py 從 tsd_extra/daily 產生，主日曆也來自同一份 tsd（上游 jb7k6295r7-bot 日 K）；
   面板、e50_tr_official 也同源。所以「兩源一致」只證明兩者都已更新，不能證明日期正確；R2 實際上是單一來源的風險。
   M07 中，含息檔有日曆沒有的 12-31 → rc4，是唯一的旁證。修：把證交所公告的 2026～2027 休市日表做成靜態檔並 commit，月底與年底以它核對（一次性、低成本）。
N11 import 遮蔽／植入管道（V1、V2）：五支 v3 程式都在 sys.path 最前面插入 forward/、mix05/，之後才首次 import fractions、statistics（實際執行時延遲 import 的模組更多）。
   sourceless .pyc 在 -I -B 加 pycache_prefix 下仍會被執行；被植入的模組可以把自己換成真模組，sys.modules 掃描看不到；而 forward/*.pyc 被 repo 的 .gitignore（*.pyc）忽略，
   git status 也看不到。結果是在 forward/ 放一個 fractions.pyc，就能在正式執行中跑任意程式碼且不留痕跡。
   修：程式用 importlib 依明確路徑載入 fwdv3lib／loader（或改用 sys.path.append），並以 os.listdir 拒絕 forward/、mix05/ 等登錄目錄中任何未登錄的 .py／.pyc（含被忽略的檔）。
【次要】
N12 SPEC 三-4 (d) 過度宣稱：halted_ffill 之後補上 12-31 的列重跑 → rc0「一致」，沒有 mismatch（M04b）。KEYS 不含 e50_tr_close／ma200／ret60。
   修：KEYS 加入這三個欄位，或在 note 有 halted_ffill 時只要 sha 不同就寫 recheck 列。
N13 git 核對的小漏洞：(a) 把正式紀錄換成指向 forward/ 外、內容相同的符號連結 → 通過，之後 append 會寫到 forward/ 外（G11）；
   (b) 非 ASCII 檔名的紀錄被刪後偵測不到，因為 core.quotePath 會把檔名轉義（G12）。修：拒絕符號連結（lstat）；git log 加 -c core.quotePath=false 或用 -z。
N14 monthly_check 的測試模式可以寫進 forward/（tracker 只要換檔名；M19 以 --dry 實證）；其他三支程式都禁止。修：同樣禁止（R1 可低成本關閉）。
N15 若證交所宣布 2026-12-31 休市：12 月判斷日會是 12-30，counted＝False（M09 note「定版前月份」），forward_eval 的起點 2026-12-31 也不在面板中 → 拒跑。
   機率低，但須在 12-30 前預備 ERRATA 處置程序（凍結規則不能改，只能由總監記錄）。
另：凍結面板快取（swinglib.CACHE＝scratchpad/s75/cache_cont）放在可能被清除的 scratchpad，月營收 REV_CSV 則在 repo 外（/home/user/niklavsd/…），都不受 git 管理。
上游若追溯修正 ≤2026-09 的月營收或財報，A2 會讓之後每一組都 FAIL，名單就產生不出來；SPEC 七只為 A13Rate 寫了處置方式。建議備份快取並寫出通用的處置程序（重要度：營運）。

五、殘餘風險 R1～R8 評估
R1 可低成本修（N14）。R2 被低估：實為單一來源（N10），可以用靜態休市表緩解。R3 部分可低成本緩解（N7 replace、N8 --all、N9 固定根目錄、核對錨點 commit）。
R4 程序問題，維持現狀；建議 tee log 與 monitor_log 記錄每次正式輸出的 sha。
R5 本質無解，但 N11 的植入管道可低成本關閉。
R6 本質無解，但 N5、N6 讓「預覽後挑組」更容易，修好後選組規則才真正有效。R7 維持現狀。
R8 可低成本修（N1：用 tsd 的 0050 列區分停牌與缺漏，並設停牌最長日數）。

六、首判流程 E2E（任務 3；mon54_e2e.py → e2e_results.csv、e2e_picks.csv）
E1 monthly_check：12-31 晚 decision（range，last_calendar_day），01-04 晚 execution（01-04）→ rc0／rc0。E2 登錄組 #1（371 檔）；E2b 登錄後、驗收前選組 → 依規則拒。
E3 驗收 PASS（B 差 0；現行固定路徑輸入 ≤10-22 仍等於 hist_ref）。E4 名單 10 檔（483 檔有分數），lag 7、late False。
D1 期限：01-22（第 15 個交易日）late False、01-25 late True，正確。
正式模式（v3 已 commit）：O1 --dry 通過全部核對；O2 加 --calendar → rc5；O7 不加 -I → rc5；O3 名單、O4 驗收、O5 評估、O6 閘門都正確拒絕，未寫檔。

七、建議修正的順序（12-31 前）
必修（成本低）：N1、N2、N3（monthly_check 加 tsd 0050 與歷史含息檔核對）；N5、N6（閘門核對 FAIL、A4 改為拒跑）；N7（--no-replace-objects）；N9（固定根目錄）。
修完後另出 v4 sha、跑本資料夾的攻擊腳本作迴歸。N4、N8、N10、N11 須在 2027-03-31 名單前修好；N12～N15 寫入 ERRATA。
若來不及在 12-31 前修：首判照「各工具判定」的條件人工核對，並由總監在 ERRATA 記錄核對結果。

檔案（agents/data_monitor/mon54/）：FINDINGS.txt；mon54_integrity.py（integrity_results.csv、integrity_stdout.txt）；mon54_git_attacks.py（git_results.csv、git_stdout.txt；22 項）；
mon54_mc_attacks.py（mc_results.csv、mc_stdout.txt；29 項）；mon54_e2e.py（e2e_results.csv、e2e_picks.csv、e2e_stdout.txt；11 項）；mon54_snapshot.py（snapshot_before.csv、snapshot_before2.csv、snapshot_after.csv）。
新攻擊共 62 項（其中 21 項發現缺陷；各 CSV 的 defect 欄）。大型合成快取在 scratchpad/mon54_e2e、mon54_mc（可刪）。
