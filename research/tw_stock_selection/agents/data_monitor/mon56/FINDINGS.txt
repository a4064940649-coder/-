MON-56 稽核報告：MIX-05 前推工具 v5（FWD-04；定版 commit c41de9e8；CODE_v5.sha256＝9eed1430…8837）——2026-12-31 首判前獨立對抗稽核
==========================================================================================================
數據監控組，2026-12-07（UTC）。監控員未參與 MIX-05／FWD-01～04。本稽核不計入試驗數。
紀律：只用唯讀 git（--no-optional-locks；含唯讀 fsck）；未 commit／push、未改 git 設定；未寫 forward/ 任何檔（forward/ 遞迴 1285 檔 sha＋mtime_ns 在全部工作前後相同：
snapshot_before.csv＝snapshot_after.csv）；未碰 o_g8p2a_protocol_addendum、live_tracking、o_forward_infra_live、audit_daily/log.csv；不連網、未用 TAIFEX；
讀資料的 Python 一律 python3 -I -B。git 攻擊用的暫存 repo 以 Python 直接寫物件／refs／reflog 建在 scratchpad。scratchpad/mon56 已於結束時刪除。
唯一的正式模式執行是 monthly_check_v5 --dry（A5、M1），--dry 不寫檔，前後快照證明 forward/ 未變。

一、結論
------
【附條件 Go】v5 可以取代 v4 執行 2026-12-31 首判（monthly_check_v5），條件是第七節 C1～C5（其中 C1＝延伸含息檔新增列須以 repr 或 ≥10 位小數輸出，否則 v5 會誤擋 rc4）。
- 規則未改：獨立驗證成立（第二節，17/17）。v4 與 v5 對同一份 12-31 資料的判斷逐欄相同（B7）。
- 12-31 實況演練：真實資料到 12-04 與「真實 tsd＋合成延伸到 12-31／01-04」兩部共 14 情境全部符合預期（第四節）；正式模式 --dry 在真實 git／CODE_v5／-I 下 rc0。
- D1～D16、R13：16 項有效、無法繞過；D1 部分有效（除權息日的寬鬆界限實際上退化，E2）；D5 修掉了 v4 的卡死，卻開了新漏洞（E1）；D10 可被針對性刪 reflog 繞過（E6，R3 類）。
- 缺陷：阻斷 0、重要 3（E1～E3）、次要 7（E4～E10）。
- 名單流程（register／acceptance／picks，2027-01 產生 2026-Q4 名單）：【附條件可用】，必須先修 E1，或在修好前照 C6 人工把關。
- 2027-01-29 月判斷：期間大概會碰到 0050 一月除息日。E2 修好前，總監須照 C7 人工核對除息日的含息報酬。
- forward_eval_v5：第一次使用是 2027-12-31，修好 E1、E2 前不得正式使用。

二、規則未改的驗證（任務 1；mon56_integrity_rules.py → integrity_rules_results.csv、rules_ast_detail.csv；17/17 OK；不使用 test_v5 的任何腳本）
- I01～I03 CODE_v5.sha256＝HEAD blob＝c41de9e8 版本；它列出的 18 檔、註解列裡的 SPEC_v5 和 14 支 test_v5 程式，現檔 sha 都等於登記值。
  每一檔都以 sha1("blob <長度>\0"＋內容) 重算物件 id，與 HEAD 的 tree 相符。
- I04 c41de9e8 之後，沒有任何 ref 上的 commit 觸及 forward/。I05 mix05/ 工作樹乾淨（含未追蹤檔）。I06 v4 七支程式、CODE_v4、SPEC_v4 自 662a5565 起未變，CODE_v4 列出的檔現檔全部相符。
- F01 PREREG.txt＝57ded5ca…a5e4（＝PREREG.sha256）、e50_spliced.csv＝54b94cda…e4e7、hist_ref_v3.json＝429b5bfb…b1bb、nav_hist.csv.gz＝33370507…e3：
  現檔＝CODE_v5＝CODE_v4＝任務單值。
- F02 凍結模組 7 檔（mix05lib、mix04lib_copy、mix02_mixlib_copy、forward_eval、swinglib、cslib、longlib）：現檔 sha＝CODE＝CODE_v2＝v3＝v4＝v5
  （原始 CODE.sha256 本來就沒有列他組三檔）。F03 自凍結 commit 0f594630 起，所有觸及這 11 檔的 commit，內容都等於現檔。
- R01 逐函式 AST 比對（去掉 docstring；7 對檔案、全部頂層函式與類別方法）：規則相關函式 36 個中，35 個逐 AST 相同
  （decide、execution、norm、month_rows、write_rows、compute_picks、check_signal、nav_frame、compare、finalize、check_window、keys_for、
  month_last_trading_day、year_last_trading_day、trading_lag、cross_check、panel_digest、d_digest、arr_sha、read_strict、truncate_synth、configure、restore、load、
  panel_info、usable_last、hist_digests、verify_hist、verify_loaded_set 等）。唯一不同的是 picks_snapshot 的 write_snapshot，只差 meta 鍵名 code_v4→code_v5 與
  tool_version 字串（已人工 diff）。全部函式：相同 83、不同 42（都是程序：git／匯入防護／run／閘門）、v5 新增 43、v4 才有 0。
- R02、R05、R06 規則類常數 0 處差異（HIST_END、FWD_SEG_START、HALT_CAP、CAL_MIN_STOCKS、TPE_CLOSE_UTC、ANCHOR_COMMIT；monthly 的 COLS、KEYS、EXKEYS、FWD0、RN、
  N15_DATE 全同）。新增常數全屬程序（RATIO_TOL、EXDAY_BOUND、GIT、RECORD_PATTERNS…）。
- R04 7 對檔案使用到的凍結名稱集合 v4＝v5。R03 對凍結模組的屬性寫入與 v4 相同（SL.CACHE、SL.E50_SPLICED、SL.END、MX.END、np.load 暫時包裝），
  v5 只多一項 pd.read_csv 暫時包裝（D16 InputRecorder：先讀位元組再交給 pandas，並依副檔名明確指定壓縮格式）。
  這只改讀檔方式、不改數值；A1（nav 15 欄逐位元組）與 A2／A3 摘要會擋下任何差異，P5 誠實組在此包裝下驗收 PASS。
- R07 mix05lib 中的 FWD_START＝2026-12-31、CELLS（M3＝B3、M4＝B4）、regime_on_rows、target 都在 sha 已核的凍結檔內。
  B7 實測：v4 與 v5 對同一份 12-31 資料寫出的 decision_date、regime、M3／M4 權重、e50_tr_close、ma200、ret60、prev_regime、counted 逐字相同。

三、D1～D16、R13 逐項（本次新攻擊；id 見各 *_results.csv）
| 項 | 判定 | 證據 |
| D1 | 部分有效 | 非除權息日：有效。官方 0050 含息序列 2025-01～2026-12-04 共 460 日，非除權息日 0 日不符（S03）；真實延伸檔（凍結檔逐字＋官方序列 11-23～12-04）通過（S05、A1）；
|    |          | tsd 0050 的除權息判定與事件檔 23 筆完全一致（S02）；01-04 前 tsd 事後修正 12-31 收盤 → rc4（B8）。
|    |          | 除權息日：tsd 在除息日的 change 一律是 0（4 個除息日都是，S07b），「參考價＝close−change」因此退化成 close，界限變成 |含息日報酬−1|≤10%，與股利大小無關。
|    |          | 07-21 除息日含息報酬 ×1.05 → 通過（S08b）、漏算整筆股利 → 通過（S09），見 E2。
|    |          | 另：1e-9 容差搭配未規定的小數位數 → 6 位小數 rc4（S11-6），見 E3。 |
| D2 | 有效 | P0：AMT 一欄被改，對現行 tsd 比對即抓到 53 筆（七欄＋MK）。 |
| D3 | 有效 | 程式審閱：A5 終點固定為 usable_last，且 JSON 的 A5.end 必須等於它；FWD-04 data_e2e A05 已實證。 |
| D4 | 有效 | 程式審閱：manifest 三方互核（重算值＝登錄值＝JSON 值），且逐檔等於已 commit 的 manifest JSON；現檔 sha 也須等於 manifest。 |
| D5 | 修掉卡死、引入新漏洞 | 「驗收後 tsd 被修正 → 永久拒跑」確實不再發生（設計）。但快照在登錄當下由現行 tsd 產生，之後只核快照 sha、不再阻擋差異：
|    |                      | 登錄當下把 tsd 暫時改成與偽造面板一致，事後還原 → 驗收 PASS、名單閘門選定該組，偽造只留在 tsd_revisions_v5.csv 的 53 列（P1～P4）。
|    |                      | 同一面板以 v4 的作法（對現行 tsd 比對）會被擋（P0）。見 E1。 |
| D6 | 有效 | 程式審閱＋FWD-04 H02；真實資料中，12-31 判斷視窗 [2025-11-03, 2026-12-31] 284 日無缺列（B3），2025-06 的停牌不在視窗內。 |
| D7 | 有效 | 真實 tsd 0050（2015～2026-12-04，2900 列）無成交列 0、有成交卻缺 change 0（S01），不會誤擋。 |
| D8 | 有效（R3 類有小繞過） | 真實 repo：rev-list --all --reflog 的全部 commit 逐一重算 id，1.0 秒（G6）；物件讀取逐層重算。
|    |                      | 但 .git/config 仍會被讀取，可經 log.showSignature＋gpg.program 讓 git log 執行任意程式（G5），見 E7。 |
| D9 | 有效 | M1：PATH 前放假 git，正式模式 --dry 呼叫假 git 0 次。/usr/bin/git 為 root 所有、0755、一般檔。 |
| D10 | 有效（可被繞過） | 倒帶改判斷 → rc5（G3a）；合法 amend（紀錄內容不變）→ 不擋（G1）。
|     |                  | 但以 git reflog delete --rewrite 刪掉該筆 reflog（不需 gc、物件仍在）→ 通過（G3b），見 E6。
|     |                  | 改了紀錄內容的 amend → rc5，且本 repo gc.auto＝0，reflog 永不自動過期：等於永久拒跑，沒有解除程序（G2），見 E5。 |
| D11 | 有效 | 真實 OHLC（tsd 0050 以 repr 輸出）29 列逐值相符（A1）；01-04 合成列相符（B5）。 |
| D12 | 有效 | 01-04 時 trading_days 未含 01-04 → rc2、不寫 execution（B4）；齊了 → 寫入（B5）。 |
| D13 | 有效 | 位元組前綴核對通過真實延伸檔（S05）；新增列格式另見 E3。 |
| D14 | 有效 | 真實 repo 現況通過（D14-0）；他組新增無關 .py 不擋（D14-3）；與標準庫／已安裝套件同名的 .py、.so、套件資料夾都擋（D14-4～7）。
|     |      | 凍結模組載入窗口內沒有搜尋任何未快取的名稱（D14-11），選用依賴同名檔無實害（D14-10）。
|     |      | 誤擋基準率：agents/ 下 3538 支 .py，只有 1 支（mon53 的測試 evil/time.py）屬遮蔽名稱（D14-1）。
|     |      | 但 calendar、signal、profile、trace、code、select、token、types、random、statistics 等 25 個常見檔名屬遮蔽名稱，須通知他組（C4）。 |
| D15 | 有效 | 程式審閱：登錄建快照期間 tsd 被改 → rc5；驗收、閘門對快照比對，不受 tsd 更新影響（P2、P4 實測）。 |
| D16 | 有效（主程式除外） | 驗收 JSON 的 manifest_post_hashed 為空（P3），所有輸入檔都經 InputRecorder「讀一次、算一次」。
|     |                    | 主程式的 _SELF_SHA 是直譯器之後再讀一次，不是實際執行的位元組，見 E9（R5 類）。 |
| R13 | 有效 | 程式審閱＋FWD-04 G04 系列。但訊息給的加深指令會連帶取回 origin 的所有分支，見 E4。 |

四、端到端 dry 演練（任務 4；mon56_e2e_real.py → e2e_real_results.csv；14/14 符合預期；測試 tracker 都在 scratchpad）
A 部：真實資料到 2026-12-04。真實 tsd、真實主日曆與 trading_days.txt、HEAD 凍結參考；延伸含息檔＝e50_spliced.csv 原位元組＋官方序列
（raw/e50_tr_official/etf_0050_tr.csv）11-23～12-04 以 repr 追加；OHLC＝tsd 0050。
- A1／A2 --month 2026-11：--dry rc0，寫入 rc0（約 8 秒）。decision 2026-11-30＝range（含息 552.4466、200 日均 549.4309、60 日報酬 −8.80%；
  上月 10-30＝bull；counted False），execution 2026-12-01（開 97.0、收 97.9）。訊息 N2/D13 5754 列相同、D1 10 列相符、N1 282 日無缺列、D11 29 列相符。
- A3 重跑：一致、不重寫。A4 --month 2026-12：rc2（月未結束）。
- A5／A6 正式模式 --dry（正式 tracker、真實 git、CODE_v5 已 commit、-I）：rc0；forward/ 前後相同，forward_tracker.csv 未被建立。
B 部：12-31 實況模擬。真實 tsd 2025～2026-12-04 複製到 scratchpad，以 12-04 全市場列為樣板延伸到 12-31 與 01-04（0050 隨機漫步，change＝close−前收）；
交叉日曆＝真實 trading_days.txt＋合成日。
- B1 16:00 含息檔已到 12-31、tsd 只到 12-30 → rc2（D1 等 tsd）。B2 tsd 到 12-31、trading_days 未更新 → rc2。
- B3 三者都到 12-31 → --dry rc0、寫入 rc0：decision 2026-12-31（calendar_last_calendar_day，counted True；D1 29 列相符；視窗 284 日無缺列）。
- B4 01-04：trading_days 未含 01-04 → rc2（D12），只有 decision 列。B5 四者都齊 → rc0，decision 一致不重寫，execution 01-04。
- B6 12-31 由 monthly_check_v4 寫 decision、01-04 由 v5 接手寫 execution → 都 rc0，v4 列不重寫（v4→v5 可在月份之間切換）。B7 v4＝v5 逐欄相同。
- B8 decision 寫入後，tsd 上游事後修正 12-31 收盤（_revisions.tsv 已有 11-30、12-01 兩次前例）→ rc4、不寫 execution（正確：退回資料組重交含息檔）。
結論：12-31 實況下 v5 可跑。唯一的時序風險是交叉日曆：12-07 稽核當下 trading_days.txt 只到 12-03、tsd 已到 12-04（M3）。
12-31 晚若 trading_days.txt 未更新，v4、v5 都會 rc2 等待（E10，不是 v5 缺陷）。

五、缺陷表（E1…；重現指令都在 agents/mix05/ 下執行，腳本在本資料夾）
【阻斷】無。

【重要】
E1 D5 tsd 快照「只記不擋」：登錄當下 tsd 被暫時改動，快照就永久釘住偽造值（名單／評估流程；比 v4 退步）
   說明：register_inputs_v5 以「當下」的 raw/tsd_extra/daily 產生快照，之後 A5、A6、N4 只核快照 sha 與登錄值相符；現行 tsd 與快照的差異只寫進 tsd_revisions_v5.csv，
   SPEC_v5 十只要求「記入 ERRATA」。資料組同時掌握面板與 tsd：登錄前把 tsd 改成與偽造面板一致、登錄後還原，此後驗收 PASS、名單閘門照選，
   v4 的「對現行 tsd 比對」本來會擋下（P0）。快照 meta 的 src_files 只記檔案 sha256，沒有綁到 git（raw/tsd_extra/daily 是 git 追蹤檔，P6）。
   另：比對時若現行 tsd 正在更新，事後修正比對會整個略過，連 tsd_revisions 的痕跡都不留（E8）。
   重現：python3 -I -B -W ignore agents/data_monitor/mon56/mon56_d5.py（約 2 分鐘）→ P1 登錄 rc0、P2 驗收 PASS（tsd_revisions 53 列）、P4 閘門選定組 #1；
   對照 P0：同一面板對現行 tsd 不符 53 筆；P5 誠實組 PASS。
   修法（擇一或並用，皆機械）：(a) 登錄時要求快照涵蓋的 tsd 月檔＝git HEAD blob（工作樹乾淨），並把 blob id 與 HEAD commit 寫進 manifest；
   驗收、閘門時以 git cat-file 依記錄的 blob 重建快照、比對位元組（快照因此可由 git 重現，不再只信 parquet 檔）。
   (b) 事後修正只放行「日期 ≥ 登錄日前 2 個市場日」的列（上游修正的實例都是隔天改前一兩天）；更早日期的差異 → 驗收 FAIL／閘門拒。
   修好前照 C6 人工把關。
E2 D1 除權息日寬鬆界限退化：tsd 除息日 change＝0，界限實際上是 |含息日報酬−1|≤10%（影響 2027-01 起的月判斷）
   說明：e50_fwd_check 以 refp＝close_x − change_x 當參考價。tsd 0050 在 2025-01-17、2025-07-21、2026-01-22、2026-07-21 四個除息日的 change 都是 0.00（S07b），
   refp 因此等於 close，檢查變成「含息報酬 ≥ 價格報酬 且 |含息報酬−1|≤10%」。以 2026-07-21 為例：真實含息報酬 1.0395，放行區間 [1.0333, 1.10]。
   ×1.05（S08b）、漏算整筆股利（S09）都通過；×1.05 使 2026-08-31 的 60 日報酬由 +0.75% 變成 +5.79%（S10；落在 0 附近的月份會改變環境判斷）。
   R15 自稱只會漏掉「<10% 的除權息日錯誤」，實際上界限與股利大小無關。0050 一月除息（2025-01-17、2026-01-22），2027-01-29 的判斷視窗內大概會有一次。
   重現：python3 -I -B -W ignore agents/data_monitor/mon56/mon56_d1_data.py → S07b、S08b、S09、S10。
   修法：除權息日改用事件資料（raw/e50_tr_official/etf_0050_events.csv 或 raw/twt49u 的除息金額 div、分割比例），
   核對 adj_x／adj_p＝close_x／(close_p − div)（分割日依比例），容差 1e-9（事件的 prev_close 已與日 K 相符）；事件資料沒有該日 → rc2。
   12-31 前 11-21～12-31 沒有除權息日，不影響首判。
E3 D1 的 1e-9 容差，加上 SPEC_v5 四-1 未規定新增列的小數位數 → 合法交付被誤擋（12-31 首判可能碰到）
   說明：真實官方序列 11-23～12-04 以 6 位小數追加 → rc4（12-03 差 1.29e-9），4 位 → rc4（9 日），7 位以上與 repr 才通過（S11-4～S11-9）。
   數值本身沒錯，只是捨入；12-31 時新增列有 29 列，6 位小數幾乎必定 rc4。rc4 訊息只說「退回資料組」，沒點出位數。v4 不檢查，所以不受影響。
   重現：mon56_d1_data.py → S11-6 rc4、S11-7 pass。
   修法：SPEC_v5 四-1 加「新增列以 Python repr（或 ≥10 位小數）輸出」，並寫進資料組交付規格；或容差改為 1e-9＋輸出捨入誤差（|Δ| ≤ 1e-9 ＋ 10^(−位數)／adj_p×2）。
   12-31 前不改程式時照 C1。

【次要】
E4 R13 訊息與 SPEC 二-10 的加深指令 `git fetch --deepen=500 origin`：本 repo 的 refspec 是 +refs/heads/*，會連帶取回 origin 所有分支。
   任一他 session 分支只要曾提交與正式紀錄同名的檔，「不是 HEAD 祖先的紀錄 commit」核對就會 rc5，且無解除程序（G4，以暫存 repo 模擬；無網路，無法確認 origin 現況）。
   修法：指令改為只取本分支：git fetch --deepen=500 origin claude/trusting-thompson-f9wa47（或 --shallow-since=2026-11-20 加同一 refspec）。
E5 D10 對「改了紀錄內容的 amend」永久拒跑：本 repo gc.auto＝0，reflog 永不自動過期，訊息「reflog 過期前」不正確；SPEC 也沒有解除程序（G2）。
   修法：SPEC 寫明正式紀錄 commit 後一律不得 amend 或 reset（改錯只能以新列更正）；另由使用者決定解除程序（例：ERRATA 揭露後，以 ERRATA 登記的 commit id 白名單放行）。
E6 D10 可被 `git reflog delete --rewrite` 針對性刪除繞過（不需 gc、物件仍在；G3b）。屬 R3 類（需寫 .git）。
   修法：reflog 檢查之外，再以唯讀 git fsck --connectivity-only --unreachable --no-reflogs 列出不可達的 commit，比照 reflog_only 做內容涵蓋核對。
   G3c 證明可抓到；真實 repo 執行 30 秒，目前 0 個不可達 commit，不會誤擋（M2）。
E7 .git/config 仍被讀取：加 log.showSignature＝true、gpg.program＝任意程式，歷史中只要有帶 gpgsig 的 commit，v5 的 git log 就會執行該程式（G5）。
   這繞過了 D9（寫死 git）的用意。屬 R3／R5 類。修法：_git 加 -c log.showSignature=false -c gpg.program=/bin/false -c core.hooksPath=/dev/null，
   或核對 .git/config 只含已知鍵。
E8 tsd_revisions 在現行 tsd 更新中會整個略過（驗收、閘門都是），不留任何紀錄；和 E1 合用時連「只記」都沒有。修法：略過時在 ledger 標記，名單須等下一次比對成功才產生。
E9 D16 對主程式只是名義：_SELF_SHA 是直譯器載入之後再讀一次的位元組，不是實際執行的位元組；fwdv5lib 也在 verify_code 之前就已執行。
   需要能同時改檔的程序（R5 類），且自我核對本來就有極限。修法：程序上以 git HEAD 為準（正式模式已比 HEAD），在 SPEC 的殘餘風險中寫明即可。
E10（操作，v4／v5 共同）交叉日曆 trading_days.txt 比 tsd 落後：12-07 當下只到 12-03（tsd 到 12-04；M3）。
   12-31 晚若 trading_days.txt 未更新到 12-31，判斷列要等它更新才能寫（B2 rc2），execution 也一樣（B4）。
   修法：總監事先與負責 ext_ownership 的人確認 12-31 晚的更新時間，或接受判斷列延到 01-01～01-04 才寫（run_utc 會顯示）。

六、規則以外的觀察（不列缺陷）
- 不會誤擋（實測）：真實 tsd 0050 無無成交列、無缺 change（S01）；除權息判定與事件檔完全一致（S02）；真實延伸檔以 repr 或 10 位小數輸出都通過（S05、S06）；
  他組新增一般研究檔不擋（D14-3）；真實 repo GitAnchor＋check_records 1.0 秒通過、reflog_only 0（G6）；v4 寫的 12-31 列由 v5 接手（B6）。
- v5 與 v4 共用 forward_tracker.csv；B7 證明兩版判斷相同，12-31 用 v4 或 v5 結果一致。

七、12-31 給總監的操作清單（v5 版；v5 須先在 ERRATA 寫明「v5 取代 v4」）
C1（E3）資料組交付延伸含息檔：e50_spliced.csv 原檔位元組逐字複製，其後新增列以 Python repr（或 ≥10 位小數）輸出、LF 換行；另存新檔。
    交付後先跑一次 --dry；若 rc4 且訊息是 D1 差 1e-9 量級，先查新增列的位數。
C2（R13／E4）在含錨點的 repo 執行：git merge-base --is-ancestor b3f8221588dcfddec19391e291e47266d711d040 HEAD 須回傳 0。
    淺層 clone 須加深時，只取本分支：git fetch --deepen=500 origin claude/trusting-thompson-f9wa47；不要用不帶分支名的 git fetch origin。
C3（E10）12-31 下午確認 tsd 與 trading_days.txt 的更新時間。三者（含息檔、tsd、trading_days）都到 12-31 後，依序執行：
    python3 -I -B -W ignore forward/v5/monthly_check_v5.py --month 2026-12 --e50 <延伸含息檔> --dry 2>&1 | tee -a forward/monthly_check_v5_log.txt
    → rc0，且 log 中的「N2/D13 … 5754 列相同」「D1 2026-11-23～2026-12-31 共 N 列…相符」「N1/N3/D6 … 無缺列」三行都在；
    再去掉 --dry 正式執行 → 立即 commit forward_tracker.csv 與 log，並立即 push。rc2 → 等資料；rc4 → 退回資料組；rc5 → 照訊息處理，不得改用 v4 重跑以繞過。
C4（D14／R14）12-30 前通知 LONG、SWING 等組：12-31～名單完成前不得修改 swinglib.py、cslib.py、longlib.py，
    不得在 swing02、long_base_v3、o_ext_canslim_xs 新增與標準庫或已安裝套件同名的 .py（例：calendar.py、signal.py、profile.py、trace.py、code.py、types.py、random.py）。
C5（E5）正式紀錄 commit 後一律不得 amend、reset 或 rebase 改內容；寫錯只能另寫更正列並記入 ERRATA。
    01-04：tsd 與 trading_days.txt 都含 01-04 後，加 --ohlc <OHLC 檔> 重跑（rc2＝日曆未到，D12）；OHLC 須等於 tsd 0050（D11 會強制）。
C6（E1；2027-01 名單）修好 E1 前：register_inputs_v5 執行前後各跑一次 git status --porcelain research/tw_stock_selection/raw/tsd_extra/daily，都必須為空
    （tsd 必須是已 commit 版本），兩次輸出記入 ERRATA；驗收或名單只要新增任何 tsd_revisions_v5.csv 列，就先停、查明後再 commit，不得只記入 ERRATA；
    E8 的「本次略過事後修正比對」訊息出現時，須重跑到比對成功。
C7（E2；2027-01-29 判斷）修好 E2 前：若 0050 在 1 月除息，總監以事件檔的除息金額 div 人工核對該日 adj_x／adj_p＝close_x／(close_p − div)（容差 1e-9），結果記入 ERRATA。
若 12-31 前 ERRATA 尚未寫明 v5 取代 v4：照 FORWARD_SPEC_v5 十的「v4 欄」執行 v4，並可用 monthly_check_v5 測試模式（--tracker 指到 forward/ 以外）
當 D1 的輔助核對（本稽核 A1 已證明可用）；C1 的位數問題在 v4 不會造成 rc4，但仍建議照 C1 交付。

八、殘餘風險
- R8 維持：tsd 是唯一第二來源；tsd 與面板／含息檔同錯時比對會通過。E1 修好前，名單流程實際上比 v4 更弱（暫時改 tsd 即可）。
- R3 維持：可寫 .git 者仍有手段（E6、E7）；立即 push 是主要保護。R5 維持（E9：直譯器、標準庫、site-packages、/usr/bin/git 本身）。
- R11 維持：選股分數的前推段輸入（本益比、淨值比、殖利率、月營收、財報）沒有第二來源。
- R12：v5 改為「只記錄」，代價是 E1 與 E8；名單以登錄快照為準，上游真實修正也不會改變名單，只能揭露。
- R14：凍結三檔仍在他組目錄。R15 低估：見 E2。R16：v4 的登錄、驗收紀錄 v5 不讀，切換後須重新登錄與驗收。
- 新 R17：交叉日曆（trading_days.txt）的更新時點決定判斷列何時能寫（E10）；它與主日曆同源（N10 未修）。
- 本稽核沒有真實的延伸面板（資料組尚未交付 2026-10-23 之後的面板），名單流程以 MON-54 合成延伸面板 cache_A（≤10-22 為真實）測試；
  真實交付後，第一次登錄與驗收時請另行確認 manifest_post_hashed 為空、A5 不符 0 筆。

九、檔案（agents/data_monitor/mon56/）
FINDINGS.txt；mon56_snapshot.py（snapshot_before.csv、snapshot_after.csv：forward/ 遞迴 1285 檔前後相同）；
mon56_integrity_rules.py（integrity_rules_results.csv、rules_ast_detail.csv、integrity_rules_stdout.txt；17 項）；
mon56_d1_data.py（d1_data_results.csv、d1_data_stdout.txt；17 項：S01～S11）；mon56_guard.py（guard_results.csv、guard_stdout.txt；12 項）；
mon56_git.py（git_results.csv、git_stdout.txt；8 項）；mon56_e2e_real.py（e2e_real_results.csv、e2e_real_stdout.txt；14 項）；
mon56_d5.py（d5_results.csv、d5_stdout.txt；7 項）；misc_results.csv（M1 假 git、M2 fsck 成本、M3 日曆時差）。
*_results.csv 的 defect 欄：S04 是資訊列（真實除息日對 tsd「參考價」的偏差，原因即 E2）；其餘 True 都對應到 E1～E10。
大型合成資料（tsd 複本、面板複本、暫存 git repo）都在 scratchpad/mon56，已刪除；以 mon54_e2e/cache_A 與各腳本可重建。
