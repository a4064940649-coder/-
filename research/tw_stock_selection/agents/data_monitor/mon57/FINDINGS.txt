MON-57 稽核報告：MIX-05 前推工具 v6（FWD-05；定版 commit 207f6f65；CODE_v6.sha256＝da1fda05…6518）——2027-01 名單與月判斷前的獨立對抗稽核
==========================================================================================================
數據監控組，2026-12-07（UTC）。監控員未參與 MIX-05／FWD-01～05。本稽核不計入試驗數。
紀律：只用唯讀 git；沒有 commit、push，也沒改 git 設定。git 攻擊都在 scratchpad 的暫存 repo 進行。forward/ 的 1732 個檔，在全部工作前後的 sha256 與 mtime 都相同
（snapshot_before.csv＝snapshot_after.csv）。沒碰 o_g8p2a_protocol_addendum、live_tracking、o_forward_infra_live、audit_daily/log.csv；沒連網、沒用 TAIFEX；Python 一律 python3 -I -B。
所有測試 tracker 都在 scratchpad。唯一的正式模式執行是 monthly_check_v6 --dry（A6），--dry 不寫檔，前後快照證明 forward/ 沒變。
重測試逐支單獨執行。scratchpad/mon57* 已在結束時刪除。沒有使用 test_v6 的任何腳本（R 部只唯讀借用 MON-54 留在 scratchpad 的合成快取 cache_A 的代號清單 COLS）。

一、結論
------
【附條件 Go】v6 可以自 2027-01 名單（register／acceptance／picks，2026-Q4，訊號日 12-31）與 2027-01 月判斷起取代 v5，條件是第六節 K1～K6。
修好 F1～F3 之前，forward_eval_v6（2027-12-31 首用）不得正式使用；FWD-06 應在 2027-06 前修好。2026-12-31 首判與 01-04 執行照原定仍用 v5（MON-56 C1～C5）。
- 規則未改：獨立驗證成立（第二節，22/22）。v5 與 v6 對同一份資料的判斷逐欄相同：真實 11 月、合成 12-31、合成 2027-01（含除息日）三次都相同。
- E1～E10：E3、E4、E6、E8 有效；E1 只在線性歷史下有效，合併 commit 就能繞過（F1）；兩種 ERRATA 放行記號沒有綁定總監（F2）；
  E2 修好了 v5 的寬鬆界限，卻開了新漏洞：只偽造一個事件來源，就能在一般交易日放進假股利，而同一個攻擊 v5 擋得住（F3，退步）；E7 有解析缺口但目前無實害（F4）。
- 缺陷：阻斷 0、重要 3（F1～F3）、次要 5（F4～F8）。
- 不會誤擋（實測）：真實 repo 的 tsd 快照（10-23～12-02，1222 檔＋0050）定案核對差異 0、2.3 秒；真實 tsd 歷史 13 個 commit 全部已定案的日子＝HEAD（0 差異）；
  真實 2025-01～2026-11 五個除權息事件（含分割）精確核對通過；官方序列 4／6 位小數交付通過；正式模式 --dry 跑完 fsck 與 config 檢查只要 8.6 秒。
- 接續：v5 寫的 12-31 decision、v5 或 v6 寫的 01-04 execution，交給 v6 寫 2027-01 都正常，三種接續方式的結果與純 v6 逐欄相同（B5、B6）。

二、規則未改的驗證（任務 1；mon57_integrity.py → integrity_results.csv、rules_ast_detail.csv；22/22 OK）
- I01～I03 CODE_v6＝HEAD blob＝207f6f65 版本。它列出的 18 檔、註解列裡的 SPEC_v6 與 15 支 test_v6 程式，現檔 sha 都等於登記值，HEAD 的 blob 物件 id 也重算過。
  I04 207f6f65 之後沒有任何 ref 上的 commit 觸及 mix05/。I05 工作樹乾淨。I06 v5 七支、CODE_v5、SPEC_v5 自 c41de9e8 起沒改；CODE_v4、CODE_v5 列出的檔，現檔全部相符。
- F01 PREREG 57ded5ca…a5e4、e50_spliced 54b94cda…e4e7、hist_ref_v3 429b5bfb…b1bb、nav_hist 33370507…e3：現檔＝HEAD＝CODE_v6＝v5＝v4＝任務單值。
  F02 7 個凍結模組：現檔＝CODE＝CODE_v2＝v3＝v4＝v5＝v6。F03 凍結 commit 之後，所有觸及這 11 檔的 commit，內容都等於現檔。
- R01 逐函式 AST 比對（去 docstring；7 對檔案）：v4→v6、v5→v6 的規則相關函式各 36 個，35 個逐 AST 相同。唯一不同的是 write_snapshot：
  把字串中的 v4／v5／v6 正規化之後就相同（R01w），差別只在 meta 鍵名與 tool_version。v5→v6 全部函式：相同 129、不同 38（都是程序）、v6 新增 42、只有 v5 有 1（tsd_revisions，程序）。
- R02 規則類常數（FWD0、RN、KEYS、EXKEYS、COLS、N15_DATE、HIST_END、FWD_SEG_START、HALT_CAP、CAL_MIN_STOCKS、TPE_CLOSE_UTC、ANCHOR_COMMIT、PANEL_KEYS 等）：v4→v6、v5→v6 都是 0 處差異。
  R03／R04 對凍結模組的屬性寫入、使用的凍結名稱集合：v5＝v6（v4 比較時只多 v5 起的 pd.read_csv 包裝）。
- 同資料判斷：A2／A3（真實到 12-04，11 月 decision／execution）、B2（合成 12-31）、B6（合成 2027-01，含 01-21 除息）的 v5 與 v6 都逐欄相同。

三、E1～E10 逐項（任務 2；id 見各 *_results.csv）
| 項 | 判定 | 證據 |
| E1 | 線性歷史有效；合併 commit 可繞過（F1）；放行記號不綁人（F2） | 有效的部分：定案後以新 commit 改值 → rc5（E1-B1）；多次修正，經放行一次後第二次修正 rc5、改回原值 rc0（D1）；定案後補列 → rc5（H1）；
|    |   | 終點未定案 → rc2（A2；真實 repo 12-03 終點 → rc2，R2）；每日例行寫了檔但還沒 commit → rc5（G1）；驗收重建核對 rc0（A3、R3）。
|    |   | 繞過：從被竄改日的前一天開分支，commit「偽造日＋其後全部日子」，再用 merge commit 採用分支版的 tsd。git rev-list 的預設歷史簡化只走分支那條線，
|    |   | 誠實的定案 commit 全部看不見（33 個只看到 11 個），登錄 rc0、驗收重建 rc0、其後的每日例行照常（C1～C3）。不需要改寫歷史，也能正常 push。
|    |   | 第一個定案版本：線性、多次修正都正確。淺層 clone：真實 repo 的 tsd_extra/daily 是在 0132e06d（11-21 12:20）才首次出現，晚於淺層邊界 6c0c633f，
|    |   | 所以 tsd 的完整 git 歷史本來就都看得到，加深也不會改變任何結果；SPEC R17' 的描述不正確（F6）。邊界之前就竄改則看不到（F1 測試 depth 10 → rc0，這點已揭露）。
|    |   | 虛構未來市場日：竄改當天的 commit 夾帶 2 個假的未來日（含週六），竄改值就成了「第一個定案版本」（E1-E1；F5）。 |
| E2 | 真實事件有效；偽造單一來源可繞過，且比 v5 退步（F3） | 真實 2025-01～2026-11 共 4 次除息＋1 次分割，精確核對通過（E2-1）；事件檔與 TWT49U 息值不一致 → rc4（B1）；除息日含息報酬少算 0.2% → rc4（e2e B8）；
|    |   | 事件未 commit → rc2（e2e B4）。漏洞：只在 etf_0050_events.csv 加一筆（A1），或只在 TWT49U 月檔加一筆（A3），就能在一般交易日 11-26
|    |   | （tsd change＝+2.55＝收盤差，明明不是除息日）放進假息 3.0，含息檔 ×1.0344 → rc0；兩來源只在「同一天兩邊都有」時才比對；
|    |   | 真實除息日的 TWT49U 月檔不在時，只有事件檔一個來源也放行（B2）。11 月判斷的 60 日報酬由 −8.80% 變成 −5.67%（M1）。
|    |   | 同一份偽造含息檔交給 v5 → rc4（M2）：v5 在一般交易日用 tsd 收盤比精確核對，v6 卻只要事件來源有這一天就改用事件公式。 |
| E3 | 有效 | 官方序列 11-23～12-04 以 4、6 位小數交付 → rc0，2 位 → rc4（E3-2/4/6）；每日 0.9e-6 的系統性漂移會放過（R19' 已揭露，累積量級 <1e-4）。 |
| E4 | 有效 | 程式審閱：分支名由 git 讀出，訊息只取本分支；SPEC O4 相同。 |
| E5 | 訊息與程序有效；放行記號不綁人（F2） | 倒帶改判斷 → rc5；同一個人自己 commit「FWD6-ACCEPT-REFLOG <id>」→ rc0（E5-R1）。 |
| E6 | 有效 | fsck 不可達核對在正式 --dry 中執行，整體 8.6 秒（A6）。reflog expire＋gc --prune=now 真的刪除物件後 → rc0（E6-R2；R3' 已揭露，只有遠端 push 防得住）。 |
| E7 | -c 覆寫有效；denylist 有解析缺口（F4） | 標準寫法 → rc5（E7-1）。同一行寫法「[diff "x"] textconv = …」「[core] hooksPath = …」，以及 extensions.worktreeConfig＋.git/config.worktree，
|    |   | git 都會採用，v6 的檢查卻放行（E7-2～4）。v6 只跑 rev-parse／cat-file／rev-list／log／merge-base／fsck，加上 -c 覆寫，外部程式都沒有被執行，目前無實害。 |
| E8 | 有效 | 真實 repo：committed_revisions 對 HEAD 已 commit 的 tsd 為 0 筆（R4）；讀的是 blob，不受工作目錄影響。 |
| E9 | 維持殘餘風險 | 同 SPEC R5'。 |
| E10 | 操作 | 同 SPEC O3；另見第六節 K5（2027-01-29 是週五）。 |

四、新機制的誤擋風險與演練（任務 3／4；mon57_e2e.py → e2e_results.csv；27/27 符合預期）
R 部（真實 repo，git HEAD 207f6f65）
- R1 make_tsd_snapshot（register 用的同一函式）10-23～12-02、1222 檔＋0050：rc0，2.3 秒。看了 13 個 commit，late_n 0，以 12-03、12-04 定案。
  R2 終點 12-03 → rc2。R3 verify_snapshot_git → rc0。R4 登錄後修正 0 筆。
- R5 用 --full-history 列出全部 13 個 commit、涵蓋全部 twse 代號：每個 commit 中已定案的日子都＝HEAD。F1 建議的修法在真實歷史上不會誤擋。
- 上游修正的前例（raw/tsd_extra/daily/_revisions.tsv：11-30、12-01）都是當天修正，在 2 個市場日內，不會觸發 rc5。
A 部（真實資料到 12-04）
- A1 v6、v5 測試模式 --month 2026-11 → 都是 rc0，decision 11-30 range（含息 552.4466、200 日均 549.4309、60 日報酬 −8.80%、counted False），execution 12-01。
  A2／A3 逐欄相同。A4 重跑一致。A5 v5 寫的 tracker 交給 v6 重跑 → rc0，v5 列不重寫。
  A6 v6 正式模式 --dry → rc0，forward/ 前後相同，forward_tracker.csv 沒被建立。
B 部（真實 tsd 複本＋合成延伸到 2027-02-01；01-21 合成除息 1.2，tsd change＝0，照真實慣例）
- B1 12-31：v5 寫 decision（三份 tracker 中兩份）、v6 寫一份 → 都 rc0，decision 12-31，counted True。B2 v5＝v6。
- B3 01-04：v5 或 v6 寫 execution → 都 rc0，decision 不重寫。
- B4 2027-01：事件還沒 commit → rc2（E2 等待）。B4b 事件已更新、01-29（週五）晚 → rc2：這是凍結規則，要看到 2 月的日期才能確認 1 月最後交易日（v4／v5 相同）。
- B5 02-01 晚（tsd、交叉日曆含 02-01）→ 三份 tracker 都寫入 decision 01-29（prev 12-31）＋execution 02-01。B6 三種接續＝純 v6＝v5 單獨計算。B7 重跑一致。B8 除息日錯 0.2% → rc4。
誤擋風險結論
- 每日例行會 commit raw/tsd_extra/daily：名單登錄只要在例行 commit 之後、下一次寫檔之前執行，就不會無故 rc5；例行寫了檔、還沒 commit 時是 rc5（G1；F7）。
- 定案需要 2 個市場日：登錄終點＝max(面板可用最後一日, 含息檔最後一日)。資料組若把延伸含息檔／面板切在 12-31，tsd 至少要 commit 到 01-05，最早可在 01-06 登錄；
  2026-Q4 名單期限是 2027 年第 15 個交易日（沒有假日時是 01-22），足夠。延伸檔若含 1 月資料（例如到 01-20），就要等 tsd 到 01-22，會壓到期限當天（F7）。
- 2027-01-29 判斷：遇到 0050 一月除息時，TWT49U 2027-01 月檔（每日例行會延伸）或事件檔有該事件並 commit 之前會 rc2；判斷列最快在 02-01 晚寫入（K5）。
  etf_0050_events.csv 自 11-21 起沒更新過（每日例行不維護它，F8）；依現行程式，只有 TWT49U 一個來源也會放行（這正是 F3 的漏洞）。

五、缺陷表（重現：在 agents/data_monitor/mon57/ 下執行 python3 -I -B -W ignore <腳本>）
【阻斷】無。

【重要】
F1 E1「第一個定案版本」可被合併 commit 繞過（不需改寫歷史、可正常 push；SPEC R3' 稱「需改寫已 push 的歷史」不正確）
   說明：settled_history 經 commits_touching 呼叫 `git rev-list --reverse --topo-order HEAD -- <月檔>`，沒加 --full-history。merge 的 tsd 只要與某個父相同，
   git 就只沿那個父走，另一側的誠實定案 commit 整段消失。即使加了 --full-history，「第一個」在 --topo-order 下的平行分支之間也沒有時間意義，仍可能先排到偽造那一側。
   重現：mon57_e1_git.py → E1-C1／C2／C3 rc0（HEAD 值 77.77≠誠實定案值）；--full-history 下該日已定案的版本值集合＝{77.77, 55.32}。
   修法（機械）：(a) commits_touching 改用 `rev-list --full-history`，定案核對改成「HEAD 可達、觸及月檔的每一個 commit 中，凡該日已定案的版本，都必須＝快照」，任一不同就算 late；
   (b) 或更簡單：自 FWD_SEG_START 起，只要有任何觸及 tsd 月檔的 merge commit（`rev-list --merges --full-history HEAD -- <月檔>` 非空）→ rc5。
   (a) 在真實歷史上誤擋 0（R5）。修好前照 K2。
F2 兩種 ERRATA 放行記號（FWD6-ACCEPT-TSD-LATE、FWD6-ACCEPT-REFLOG）沒有綁定總監：任何能 commit 的人（包括竄改者本人）都能自行放行
   說明：errata_tokens 只找「標籤＋空白＋≥40 位十六進位」，不看寫的人、所在章節、行格式與語意；rc5 訊息還直接附上可整段貼上的完整記號。
   重現：mon57_e1_git.py → E1-B2（竄改者自己 commit 記號 → 登錄 rc0，驗收 B3 rc0）、E1-B4（記號寫在「不得放行」的否定句中也算）、E5-R1（倒帶改判斷後自行寫 REFLOG 記號 → rc0）。
   能防竄改的只剩「有人審 ERRATA 的 commit」，SPEC 卻寫成「須總監核准」，也沒有列為殘餘風險。
   修法：(a) 記號只在 ERRATA 的固定章節（例：「==== FWD6 放行 ====」之後）、整行固定格式（`FWD6-ACCEPT-… <值> <YYYY-MM-DD> 核准：總監`）才算；
   (b) 每次放行，把記號本身與引入它的 commit id／作者寫進 manifest、驗收 JSON、picks_ledger 與 log，讓稽核看得到；(c) rc5 訊息不要給完整記號，改為只給摘要前 16 碼、說明全文在 log。
   另在 SPEC 殘餘風險寫明：這兩種記號是程序控制，不是技術控制。修好前照 K3。
F3 E2 事件來源只偽造一個就能在一般交易日放進假股利（比 v5 退步）
   說明：load_e50_events 合併兩個來源，只在「同一天兩邊都有」時才比對；只有一邊有的事件照收。e50_fwd_check 只要事件表有 x，就改用 close_x／(close_p−息)，
   不核對 tsd 是否真的顯示除權息（tsd 除息日 change＝0；一般交易日 change＝close_x−close_p）。
   重現：mon57_e2.py → E2-A1（只改事件檔）、E2-A3（只改 TWT49U）、E2-B2（真實除息日改息值、TWT49U 月檔不在）都 rc0；E2-M1 11 月判斷 60 日報酬 −8.80%→−5.67%；
   E2-M2 同一份偽造含息檔，v5 → rc4。
   修法：(a) 事件日 x 必須同時有 tsd_ex（|close_p＋change_x−close_x|＞1e-6），否則 rc4（事件與 tsd 矛盾）；(b) 息事件必須 TWT49U 有該日（每日例行會更新），
   事件檔有則須一致；分割仍以事件檔為準，並另核 tsd_ex；(c) 參考價須＝前收−息（差 ≤ 1 檔位）。(a) 對真實 5 個事件都成立（tsd 除息日 change 都是 0，MON-56 S07b）。
   修好前照 K4。

【次要】
F4 E7 denylist 的解析缺口：「[區段] 鍵 = 值」寫在同一行時，鍵被略過；extensions.worktreeConfig＋.git/config.worktree 沒有讀（E7-2～4；git 都會採用）。
   目前沒有實害（v6 不跑 status／diff，危險鍵大多另有 -c 覆寫）。修法：解析 ']' 之後的同行內容；extensions.worktreeConfig 為 true、或 config.worktree 存在 → rc5。
F5 定案用的「其後市場日」直接取同一份 tsd，沒有與交叉日曆或 commit 時間核對：竄改當天的 commit 夾帶 2 個虛構的未來日（含週六），就能讓竄改值成為第一個定案版本（E1-E1）。
   效果等同 R8'「第一版即錯」，但 2 個市場日的觀察期可以被跳過。修法：定案日只算交叉日曆（HEAD 的 trading_days.txt）確認過的市場日；或拒絕 commit 中日期晚於 commit 時間的列。
F6 SPEC_v6 文字：(a) R3' 說「讓偽造版成為第一個定案版本需改寫已 push 的歷史」，實際上 merge 就可以（F1）；(b) R17' 說淺層邊界 6c0c633f 之前的定案核對看不到，
   實際上 tsd_extra/daily 是在 0132e06d（11-21 12:20，晚於邊界）才匯入，10-23～11-18 的「第一個定案版本」就是匯入 commit，匯入之前的上游修正在任何深度都看不到；
   (c) 放行記號是程序控制，沒有列入殘餘風險（F2）。修法：改寫 R3'、R17'，新增一條殘餘風險。
F7 登錄時序：(a) 每日例行寫了 tsd 月檔、還沒 commit 時是 rc5「拒跑」（G1），其實只是時序問題；(b) 快照終點綁 max(面板, 含息檔)最後一日，延伸檔若含 1 月資料，
   定案要求會把登錄推向 15 交易日期限。修法：(a) 工作目錄的月檔＝HEAD 加上「只多出 HEAD 最後一日之後的列」時，改回 rc2；(b) SPEC 四規定名單用的延伸檔切在訊號日（12-31）。操作上照 K1。
F8 SPEC 四-6 要求更新並 commit etf_0050_events.csv，但它由 build_raw_archives.py 產生，自 11-21 起沒更新，每日例行也不維護；實務上靠 TWT49U 月檔。
   若照 F3 修成「TWT49U 必要、事件檔有則一致」，就不必另外維護事件檔；否則須指定負責人與時點。

六、給總監的 2027-01 名單與月判斷操作清單（v6 版；先完成 SPEC_v6 O9：ERRATA 加 FWD-05 一節，寫明 v6 自 2027-01 名單與 2027-01 月判斷起取代 v5，並附本節 K1～K6）
K0 12-31 decision 與 01-04 execution 照 MON-56 C1～C5 用 monthly_check_v5（B3 證明 01-04 改用 v6 也可以，但不必）。
K1（F7）名單資料：延伸含息檔與面板切在 2026-12-31（含息檔新增列用 repr）。tsd 由每日例行 commit 到 01-05 之後（01-06 早上的例行 commit），
   在該次例行 commit 之後、下一次寫檔之前執行：git status --porcelain research/tw_stock_selection/raw/tsd_extra/daily 為空 → register_inputs_v6（rc2＝還沒定案，等下一次例行 commit）
   → 立即 commit＋push → acceptance_check_v6 → commit＋push → picks_snapshot_v6 --real --signal-date 2026-12-31 → commit＋push。期限：2027 年第 15 個交易日（沒有假日時是 01-22）。
K2（F1）register、acceptance、picks 每一步執行前：git rev-list --merges --count HEAD 必須是 0（現況 0），git branch -a 只有本分支與其 origin。不是 0 → 停，請監控組核對。
K3（F2）每一步正式執行前：git log -p -S FWD6-ACCEPT -- research/tw_stock_selection/agents/mix05/ERRATA.txt 必須為空，
   或每一筆都是總監本人寫的、經查明並揭露。出現不認得的記號 → 停，請監控組核對。總監自己放行時，記號一律寫在 ERRATA 的獨立章節，並在名單 commit 訊息中註明。
K4（F3）2027-01 月判斷（0050 一月除息）：執行前確認 (a) TWT49U 2027-01 月檔已 commit，而且有該日的 0050 息事件；(b) tsd 0050 當日 change＝0，且 close_p−息 與 TWT49U 的參考價相符；
   (c) 事件檔若也有該日，兩者一致；(d) 判斷視窗（11-23 起）中，除了這次除息之外，兩個來源都沒有其他 0050 事件。結果記入 ERRATA。
   名單與驗收的 A6 若涵蓋除息日，也照此核對。
K5（E10）2027-01-29 是週五：v6（與 v4／v5 相同的凍結規則）要等日曆出現 2 月日期才確認 1 月的最後交易日。02-01 晚 tsd 與 trading_days.txt 都含 02-01 後，
   以同一指令加 --ohlc 一次寫入 decision（01-29）與 execution（02-01）：--dry → 正式 → commit＋push。不要用 --assume-last 提前寫。
K6 正式紀錄與 tsd commit 後不得 amend／reset／rebase／force push（O6）；tsd_revisions_v6.csv 有新增列，就記入 ERRATA 再 commit 名單（O8）。

七、殘餘風險
- R8' 維持：tsd 仍是唯一的第二來源；偽造從第一版就進入（F5 讓這件事不必等 2 個市場日）、或與上游同錯時，比對會通過。
- R3' 修正：只有能寫 .git 者（reflog expire＋gc，E6-R2）與能 commit merge 者（F1，修好前）有手段；遠端 push 紀錄是主要保護。
- F2 修好前：放行記號是程序控制，竄改者若同時能 commit ERRATA，只能靠人工審 ERRATA 的 commit 發現（K3）。
- R15' 修正：F3 修好前，單一來源偽造事件就能在一般交易日改變含息報酬（K4 人工把關）；修好後，剩兩來源加上 tsd 同錯才看不出來。
- R5'（E9）、R11（選股分數輸入沒有第二來源）、R14（凍結三檔在他組目錄）維持。
- 本稽核仍沒有真實的延伸面板（資料組尚未交付 10-23 之後的面板）。真實 git 上的 E1 只以 make_tsd_snapshot／verify_snapshot_git 驗證（R1～R4，代號＝cache_A 的 COLS），
  沒有跑完整的 register→acceptance→picks。第一次正式登錄後，請另行確認 manifest 的 tsd_git.late_n＝0、late_accepted＝False、驗收 JSON 的 tsd_git_check 通過。

八、檔案（agents/data_monitor/mon57/）
FINDINGS.txt；snapshot_before.csv、snapshot_after.csv（forward/ 1732 檔的 sha256＋mtime，前後相同）；
mon57_integrity.py → integrity_results.csv、rules_ast_detail.csv、integrity_stdout.txt（22 項）；
mon57_e1_git.py → e1_git_results.csv、e1_git_stdout.txt（18 項：E1 定案核對、合併繞過、放行記號、淺層、REFLOG、gc）；
mon57_e2.py → e2_results.csv、e2_stdout.txt（14 項：事件偽造、真實除權息、容差、v5 對照）；
mon57_e7.py → e7_results.csv、e7_stdout.txt（4 項：config 解析缺口）；
mon57_e2e.py → e2e_results.csv、e2e_stdout.txt（27 項：真實 repo E1、真實 11 月、合成 12-31～2027-02-01 接續）。
*_results.csv 的 defect 欄：E1-B2/B4/C1～C3、E5-R1 對應 F1／F2；E2-A1/A3/B2/M1 對應 F3；E7-2～4 對應 F4；其餘 False。
大型合成資料（tsd 複本、暫存 git repo）都在 scratchpad/mon57*，已刪除；可用各腳本重建（mon57_e2e.py 需要 MON-54 留在 scratchpad 的 mon54_e2e/cache_A，只取它的代號清單）。
