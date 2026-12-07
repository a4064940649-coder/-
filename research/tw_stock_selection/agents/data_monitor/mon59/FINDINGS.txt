MON-59 稽核報告：MIX-05 前推工具 v7（FWD-06；定版 commit d10d4aa9；CODE_v7.sha256＝dbec619b4443393c…）——取代 v6 前的獨立對抗稽核
==========================================================================================================
數據監控組，2026-12-07（UTC）。監控員未參與 MIX-05／FWD-01～06。本稽核不計入試驗數。
紀律：只用唯讀 git；沒有 commit、push，也沒改 git 設定；git 攻擊都在 scratchpad 暫存 repo。forward/ 全部 2182 檔在開工前與完工後的 sha256＋mtime 相同（見八）。
沒讀 live_tracking、o_forward_infra_live、o_g8p2a_protocol_addendum、任何 TAIFEX 檔；沒連網；Python 一律 python3 -I -B。正式模式只跑過 monthly_check_v7 --dry（A4）。
沒用 test_v7 的任何腳本（e2e 只唯讀借用 MON-54 留在 scratchpad 的合成快取 cache_A）。暫存資料 scratchpad/mon59* 已在結束時刪除。
注意：稽核期間其他 session 的「進行中快照／裁決」commit（36c38ed0、544e4364、33b1a2d6、a6b8ccf1…）把本資料夾的中間檔一併 commit 了，那不是本組的動作；
本資料夾的最終檔以完工時的內容為準。這些 commit 都沒有碰 agents/mix05/ 與 tsd／TWT49U／事件檔。

一、結論
------
【附條件 Go】v7 可以在 2027-01 名單（v6，MON-57 K1～K6）完成並 commit＋push 之後，自 2027-02 月判斷起取代 v6，條件是第六節 L1～L7。
forward_eval_v7（2027-12-31 首用）要等 J1、J2 修好並再經稽核才可正式使用。修版（FWD-07）請在 2027-06 前交付，因為 0050 七月除息會落在 J2 的範圍內。
- 規則未改：獨立驗證成立（第二節，30/30）。v6／v7 對同一份資料的判斷逐欄相同：真實 11 月一次、合成 2027-02 一次（三種接續＋v6 對照）。
- F1～F8：F1（merge 繞過）、F3（一般交易日偽造事件）、F4（MON-57 那三種寫法）、F5（虛構未來日與週末日）、F7 都修好了。
  F2 的放行三條件確實成立，但仍是程序控制：同一個人 commit 兩次就能自行放行（R20 已揭露）；「已 push」可以在本機偽造（J4）。
  新發現兩個重要缺陷：放行的差異摘要只涵蓋前 500 筆，大修正放行後可以夾帶竄改（J1）；真實除息日的息值實際上只有 TWT49U 一個來源（J2）。
- 缺陷：阻斷 0、重要 2（J1、J2）、次要 6（J3～J8）；另有觀察 4 項。
- 不會誤擋（實測）：真實 repo 10-23～12-02 的 tsd 定案核對，1222 代號和全市場 2795 代號都是 late 0，各約 3 秒；
  2027 年的春節長假、颱風停市、休市日例行 commit、例行在次日台北 06:54 commit、03-01 補假，F5 都不誤擋；
  長歷史加大量 merge（311 個每日 commit＋154 個 merge，到 2027-12-29、1800 代號）：登錄 30 秒、驗收重建 37 秒，最高記憶體 449 MB，沒有誤擋。
- 接續：v5／v6 寫的 tracker 交給 v7 寫 2027-02，前版列逐位元組不變，結果與純 v7、v6 對照都逐欄相同；v6 登錄＋驗收的組，v7 閘門照讀（以 v7 規則重做定案核對）。

二、規則未改的驗證（任務 1；mon59_integrity.py → integrity_results.csv、rules_ast_detail.csv、rules_closure_detail.csv；30/30 OK）
- I01～I05：CODE_v7 現檔＝HEAD blob＝d10d4aa9 版本，sha 前 16 碼是 dbec619b4443393c。它列出的 19 檔、註解列裡的 SPEC_v7 與 16 支 test_v7 程式，現檔 sha 都等於登記值，
  HEAD 的 blob id 也以 sha1 重算過。d10d4aa9 之後，沒有任何 ref 上的 commit 觸及 mix05/；工作樹也乾淨。
  I06：v6 七支、CODE_v6、SPEC_v6 自 207f6f65 起沒改；CODE_v4～v6 列出的檔現檔全部相符。
  I07（程序觀察）：forward/v7/ 的程式其實早已被他組的「進行中快照」commit（f2d1a5d8 等）提交進 HEAD，d10d4aa9 本身沒有改到 v7 程式。最終內容＝CODE_v7，不影響完整性。
- F01～F03：PREREG 57ded5ca、e50_spliced 54b94cda、hist_ref_v3 429b5bfb、nav_hist 33370507：現檔＝HEAD＝CODE_v7＝v6＝v5＝v4。CODE_v6.sha256＝da1fda05…。
  7 個凍結模組：現檔＝CODE＝CODE_v2～v7。凍結 commit 之後所有觸及它們的 commit（用 --full-history 列出），內容都＝現檔。
- R01：逐函式比對 AST（去 docstring；7 對檔案）。v4、v5、v6 各自→v7，規則相關函式都是 35/36 相同；唯一不同的 write_snapshot，把字串中的版本號正規化後就相同（R01w）。
  v6→v7 全部函式：相同 167、不同 40（都是程序）、v7 新增 18、只有 v6 有 2。
- R02、R05、R06：規則類常數（FWD0、RN、KEYS、EXKEYS、COLS、N15_DATE、HIST_END、FWD_SEG_START、HALT_CAP、CAL_MIN_STOCKS、TPE_CLOSE_UTC、ANCHOR_COMMIT、
  E50_CODE、TSD_COLS、SEG_FIELDS、PANEL_KEYS）：v4＝v5＝v6＝v7。R05b：SETTLE_MD＝2、RATIO_TOL＝1e-6，v6＝v7。
  R03、R04：對凍結模組的屬性寫入、使用的凍結名稱集合，v5＝v6＝v7。
- R07（新增的檢查）：把每個規則函式遞移呼叫到的本地函式都列出來。只有 write_rows 和 write_snapshot 間接呼叫了有改動的 append_row，
  而 append_row 的改動只是訊息字串「v6→v7」。

三、F1～F8 逐項攻擊（任務 2；mon59_git.py → git_results.csv；mon59_events.py → events_results.csv；mon59_cfg.py → cfg_results.csv）
| F1 | 有效（合併繞過已擋）；歷史改寫仍可繞過（J3） | C1：MON-57 型偽造分支 merge 後採用其 tsd → rc5。C2：merge 直接採用偽造側的 tsd → rc5。P1：無差異的 154 個 merge 不誤擋。
|    |   | C3：從被竄改日前一天起重放全部 commit，只改 tsd、正式紀錄逐字相同，再 force push → check_records rc0、登錄 rc0。誠實的定案 commit 仍在 reflog 裡，
|    |   | 但 v7 的 reflog／不可達核對只看正式紀錄檔，commits_touching 也只取 HEAD 可達的 commit。SPEC R3''(c) 說這種情形要「重新 clone」才會發生，實際上不需要。 |
| F2 | 三條件確實成立；但「已 push」可偽造（J4）；摘要截斷（J1） | 擋得住：放行行與其他檔同一 commit（B6）、--accept 只給 15 碼或前綴錯（B5）、訊息不給完整摘要（B0）、未 push（B2 前半）。
|    |   | 繞得過：(1) 同一個人先 commit 竄改、再 commit 只改 ERRATA 的放行行（作者名可自填「總監」）→ push → --accept → rc0（B1；R20 已揭露）。
|    |   | 摘要可以離線先算出來，所以放行行可以早於竄改 commit（B7）。
|    |   | (2) 不 push，只在本機執行 git update-ref refs/remotes/origin/main HEAD → rc0（B2）。把 remote.origin.url 改指自己的 bare repo 再 push → rc0（B3）。
|    |   | (3) 日期欄寫 2026-13-45、理由寫「不得放行，未查明」也被接受（B4）。
|    |   | (4) J1：差異摘要只涵蓋前 500 筆。C4：上游大修正（9 日×20 代號×3 欄＝540 筆）放行之後，再夾帶 1 筆 close 竄改，摘要不變（aa846c04…），登錄 rc0、驗收 rc0，
|    |   | 快照裡就是竄改值 12.34。--explain 也只印前 200 筆，看不到這筆。 |
| F3 | 一般交易日偽造已擋；真實除息日的息值只有單一來源（J2） | 真實 2025-01～2026-11 的 4 次除息＋1 次分割，用官方含息序列精確核對 → rc0（R1、R2）。
|    |   | 一般交易日只在 TWT49U 偽造、或兩個來源同時偽造 → rc4（S3、S3b）；只在事件檔偽造分割 → rc4（S5）；TWT49U 月檔有檔但沒有除息日 → rc2（S6、B9）。
|    |   | 若 TWSE 改成以參考價計算 change，誠實資料 rc0（S7），竄改息值 rc4（S8）。
|    |   | 缺口：真實的 tsd 慣例是除息日 change＝0，參考價就沒有任何 tsd 佐證，事件檔又依四-6' 不更新，所以息值只來自 TWT49U。
|    |   | 合成的 2027-01-21 除息，把 TWT49U 的息值從 1.2 改成 3.0（參考價同步改），含息檔照偽造值算 → rc0，含息終值偏高 +1.82%（S2）；改成 +0.05 也是 rc0（S9）。
|    |   | 收盤恰等於前收的一般交易日：只在 TWT49U 偽造 → rc2「須兩來源」；但資料組照 P5 重產事件檔時，build_raw_archives.py 是由 TWT49U∪tsd exright 產生，
|    |   | 偽造值就被複製成「第二來源」→ rc0（S4）。 |
| F4 | MON-57 的三種寫法已修；新缺口 BOM（J6，無實害） | C02、C03、C05、C07～C10、C12、C13 → rc5。C04：檔首 UTF-8 BOM 加 [include]，git 會讀，v7 卻放行。
|    |   | C06：值續行裡出現 [alias] 時 v7 誤擋（git 把它當成值；無實害）。C11：日後若啟用 git-lfs 的 [filter "lfs"] 會 rc5，屆時須另出版本。 |
| F5 | 有效；誤擋時沒有放行途徑（J5） | E1：MON-57 的虛構未來日 → rc5。E2：commit 時間比父 commit 早 599 秒 rc0，早 601 秒 rc5。E5：週六有全市場資料 → rc5（R22 已揭露）。
|    |   | 2027 真實情境不誤擋：E4a 春節（推定 02-03～02-11 休市）、休市日與週末的例行只 commit 附屬檔、例行在次日台北 06:54 commit；E4b 颱風停市日前後；
|    |   | E4c 終點未定案 → rc2；e2e B4b 03-01 補假。
|    |   | E3：只要歷史裡有一個 tsd commit 的時鐘比父（他組 commit）慢 16 分鐘，涵蓋該月檔的每一次登錄、驗收、閘門、forward_eval 都永久 rc5；
|    |   | 而 P4 規定「不放行、須另出版本」。真實 repo 的 467 個 commit 中，子 commit 時間早於父的有 0 個（最小間隔 6 秒），目前風險低。
|    |   | E6：春節期間平日休市日（已經過去的日子）夾帶虛構市場日，就能讓年前最後交易日的竄改值成為唯一定案版本 → rc0（R8'' 已揭露；第七節建議以交叉日曆過濾）。 |
| F6 | 部分（J8） | R3''(c)、R15''、二-15(b) 的文字不正確，見 J3、J2、J4；生效條件 (2) 與 P10b 寫「MON-58 稽核」，但本稽核是 MON-59（MON-58 是評估工具稽核）。 |
| F7 | 有效 | G1：每日例行已寫、還沒 commit → rc2；G3：整檔依 (date, code) 重排也是 rc2；G2：改了舊列 → rc5。
|    |   | 觀察：例行若改變欄位型別（float→int，值不變）會 rc5（G4，DataFrame.equals 太嚴；目前的寫法不會發生）。 |
| F8 | 程序上有效；但事件檔不是獨立的第二來源（J2） | 每次真實除息 TWT49U 都有（R2）。四-6' 不再要求更新事件檔，結果息值只剩 TWT49U 一個來源。 |

四、誤擋與效能（任務 2；git_results.csv 的 A、P、E4 與 e2e_results.csv 的 R）
- 真實 repo（演練時 HEAD 已前進到 544e4364／a6b8ccf1，tsd 不變）：v7 快照 10-23～12-02、1222 代號＋0050 → rc0，2.8 秒，13 個觸及 tsd 的 commit，late 0（R1）。
  終點 12-03 → rc2（R2）；驗收重建 rc0（R3）；全市場 2795 代號 → rc0（R5）。
  R4：v6 建的快照交給 v7 重做定案核對 → rc0，而且 v6 與 v7 的快照位元組相同。
  （第一次跑 R4 時遇到 rc5：其他 session 在兩步之間 commit，舊錨點的 HEAD 已過時，屬於測試寫法問題。正式程式每次執行都新建錨點，不受影響。）
- 長歷史（P1、P2）：到 2027-12-29 為止 620 個 commit、154 個 merge、15 個月檔、309,000 列，--full-history 比對 465 個 commit、2,922 組版本：
  登錄 30 秒、驗收重建 37 秒，記憶體 236→449 MB。forward_eval 規模沒有效能問題。

五、v6→v7 切換的接續演練（任務 3；mon59_e2e.py → e2e_results.csv）
A 部（真實資料到 12-04）：v6、v7 測試模式 --month 2026-11 → 都是 rc0，decision 11-30（range，含息 552.4466、200 日均 549.4309、60 日報酬 −8.80%）、execution 12-01，
  逐欄相同（A1、A2）。v6 寫的 tracker 交給 v7 重跑 → rc0，檔案逐位元組不變（A3）。v7 正式模式 --dry → rc0，8.7 秒，forward/ 前後相同，也沒有建立 forward_tracker.csv（A4）。
B 部（真實 tsd 複本＋合成延伸到 2027-03-03；01-21 除息 1.2，tsd change＝0；推定春節 02-03～02-11 休市；03-01 補假）：
  12-31 由 v5（或 v7）寫 decision；01-04 由 v5、v6、v7 寫 execution；02-01 晚 v6 寫 2027-01 decision 01-29＋execution 02-01（v6 用事件檔、v7 用 TWT49U）→ 全部 rc0（B1～B3）。
  02-26（週五）晚 → rc2；03-01（補假）晚 → rc2：這是凍結的月底確認規則（B4a、B4b）。
  03-02 晚，v7 接手寫 2027-02 decision 02-26（bull，prev 01-29）＋execution 03-02，三份 tracker 都 rc0，前版列逐位元組不變（B5）。
  三種接續＝純 v7＝v6 同資料計算，逐欄相同（B6）。v7 重跑不重寫（B7）。B9：TWT49U 沒有 01-21 → rc2。
  觀察 B8：v7 寫入之後，v6 對同一 tracker 重跑同月 → rc0、沒有寫入（v6 不認識 v7 列，但列相同就照「一致」通過）。v6 在下一個新月份仍可能寫在 v7 列之後，所以切換後要禁止再用 v6（L6）。
C 部（登錄與驗收的接續）：tsd 暫存 git repo（真實 2026-10＋由 cache_A 反推的 11-02～2027-01-12，共 52 個每日 commit，時間＝次日台北 06:54）。
  v6 登錄 → rc0，組 #1（C1）；v6 驗收 → PASS（C2）。v7 閘門（loader_v7.real_gate）讀 v6 的登錄＋驗收 → rc0：選中組 #1，以 v7 規則重做定案核對（52 個 commit），A6 也通過（C3）。
  版本順序：v6 列出現在 v7 列之後 → rc5（C4）。
  限制：真實模式的 picks_snapshot 只准寫正式資料夾，所以 picks 這一步以共用的 real_gate 代替。延伸面板仍是合成的（資料組還沒交付真實延伸面板）。

六、缺陷表、取代 v6 的條件（L）與操作清單
【阻斷】無。
【重要】
J1 TSD-LATE 差異摘要只涵蓋前 500 筆，放行範圍不等於全部差異（C4、C4b）。
   原因：settled_check 的 late 上限 500 筆；_diff_rows 每欄最多 500 筆，達上限就跳出、後面的欄位根本沒比。摘要＝這被截斷的集合；--explain 只印 200 筆。
   後果：上游大修正（>500 筆）一經放行，同一天或之後的任何竄改都被同一個摘要涵蓋；驗收、閘門、forward_eval 重算出相同的摘要，全部通過。
   修法：摘要以全部差異串流計算（不截斷）；把筆數寫進放行行（FWD7-ACCEPT-TSD-LATE <摘要> <筆數> …）並核對；明細全部寫到 --explain 輸出檔。
J2 真實除息日的息值只有 TWT49U 一個來源（S2、S9、S4）。
   原因：真實 tsd 的除息日 change＝0，參考價就沒有 tsd 佐證；四-6'／F8 不要求更新事件檔；而事件檔本來就是由 TWT49U 衍生（build_raw_archives.py 第 18、210～223 行），
   照 P5 重產時會把偽造值複製成「第二來源」。偽造 TWT49U 息值＋含息檔 → rc0。2027-01 的除息落在 v7 自 2027-02 起每次判斷的 60 日與 200 日窗內。R15'' 的描述不正確。
   修法：息事件要求 etf_0050_events.csv 中該日 source＝「兩者相同」（tsd 上游 exright 與 TWT49U 一致；資料組在每次除息後重產並由總監 commit），否則 rc2；
   或把總監依官方配息公告核對過的息值記入 ERRATA，程式只認 ERRATA 的值。在修好之前照 L3。
【次要】
J3 歷史改寫（重放全部 commit＋force push，或本機 reset 後 update-ref）可讓 tsd 竄改值成為唯一定案版本（C3）。誠實 commit 仍在 reflog（gc.auto＝0），v7 卻只為正式紀錄做 reflog 核對。
   修法：settled_check 的 commit 集合加入 reflog 可見與 fsck 不可達、且觸及 tsd 月檔的 commit（E6 已有這份清單）。另外改寫 R3''(c)。
J4 放行的「已 push」只看本機 refs/remotes/origin/<分支>：update-ref 或改 remote URL 就能偽造（B2、B3）。SPEC 二-15(b) 沒有揭露。
   修法：在 R20 寫明；P1b 的人工審查加上 git fetch 之後以 git ls-remote origin 核對該放行 commit。
J5 F5 rc5 沒有放行途徑（E3）：一個時鐘偏差超過 600 秒，或例行在台北日期之前 commit，就會永久擋住涵蓋該月的所有使用（含 v6 已登錄的組），只能另出版本。
   修法：增加 F2 式放行種類 FWD7-ACCEPT-F5 <commit id>（同樣三條件）。
J6 .git/config 檔首有 UTF-8 BOM 時，[include] 等區段被當成鍵而略過（C04）。git 會讀，但 v7 只跑唯讀指令加 -c 覆寫，目前無實害。修法：去 BOM；無法解析的行一律 rc5。
J7 放行行的日期不驗證（2026-13-45 被接受）、理由不限語意（B4）。修法：日期須能解析，而且 ≤ 引入該行的 commit 日期。
J8 SPEC_v7 文字：生效條件 (2) 與 P10b 寫「MON-58 稽核」，應為 MON-59；R15''（J2）、R3''(c)（J3）、二-15(b)（J4）描述不正確；四-6' 沒有揭露事件檔衍生自 TWT49U。
【觀察】G4（F7 比對太嚴）、B8（v6 仍能對含 v7 列的 tracker 執行）、C06（續行誤擋）、I07（WIP 快照先提交了 v7 程式）。

取代 v6 的條件（總監；先在 ERRATA 加 FWD-06 節，寫明 v7 自 2027-02 月判斷起取代 v6，並附 L1～L7）
L1 時點：2027-01 名單（v6，K1～K6）與 2027-01 月判斷（v6，02-01 晚，K5）都 commit＋push 之後才切換；2027-02 月判斷起改用 monthly_check_v7。
   同一組工作（登錄→驗收→名單）不得中途換版。
L2（J1）每一次 TSD-LATE 放行前，以 --explain 確認「定案後修正 N 筆」的 N＜500。N 達 500（訊息顯示剛好 500 筆）→ 不得放行，請監控組逐筆比對全部差異。
L3（J2）每次 0050 除息（2027-01、2027-07）用 v7 判斷之前：(a) TWT49U 的息值與參考價，要與 0050 官方配息公告人工核對一致；(b) 若資料組重產了事件檔，該日 source 須為「兩者相同」；
   (c) 結果記入 ERRATA。不一致 → 停，請監控組核對。
L4（J3、J4）每一步正式執行前：git fetch origin <本分支> 之後，git rev-parse HEAD 須是 git ls-remote origin <本分支> 所列 commit 的祖先或相同（沒有 force push、沒有本機改寫）；
   git reflog 不得有 reset／rebase／amend 觸及 raw/tsd_extra/daily（MON-57 K2 的 merge 計數這項可以取消，F1 已修）。
L5（F2／R20）沿用 SPEC P1b：ERRATA 的「==== FWD7 放行 ====」章節每一行，都須在 ERRATA 他處揭露原因，並由總監向使用者報告。出現不認得的放行行 → 停。
L6 切換後不得再以 v6 寫入 tracker、registry 或 ledger（B8：tracker 這邊沒有程式擋）。
L7（J5）若出現 F5 rc5「commit 時間」類拒跑，先請監控組查明是否為時鐘誤差；不得改寫歷史來繞過，須等修版。
forward_eval_v7：J1、J2 修好並再經稽核之前不得正式使用（首次使用 2027-12-31）。

七、殘餘風險
- R20 維持：放行是程序控制。同一個人可以兩次 commit 完成自我放行（B1、B7），「已 push」也可以在本機偽造（J4）。只能靠人工審 ERRATA 的 commit 與 L4、L5。
- R8'' 維持：竄改值從第一版就進入，或在平日休市日（2027 春節、颱風停市）夾帶虛構市場日（E6），都看不出來。
  建議下一版把定案日限定為「HEAD 交叉日曆 trading_days.txt 中的日期」；交叉日曆落後時回 rc2 等待。
- R15''：J2 修好之前，息值只有一個來源；修好之後，剩 TWT49U、tsd exright、官方公告三者同錯才看不出來。
- R22：若恢復週六交易會誤擋（E5）。C11：若啟用 git-lfs，會因設定檔檢查而 rc5。
- J3：只有能改寫 .git 或 force push 的人做得到；遠端的推送紀錄是主要保護（L4）。gc＋prune 之後連 reflog 證據也會消失（MON-57 E6-R2）。
- 真實延伸面板尚未交付，C 部以 cache_A 合成資料演練；第一次以 v7 正式登錄後，請確認 manifest 的 tsd_git.full_history＝true、late_n＝0、release＝null。

八、檔案（agents/data_monitor/mon59/；重現方式：在本資料夾執行 python3 -I -B -W ignore <腳本>）
FINDINGS.txt（本檔）。
mon59_integrity.py → integrity_results.csv、rules_ast_detail.csv、rules_closure_detail.csv、integrity_stdout.txt（30 項）。
mon59_git.py → git_results.csv、git_stdout.txt（32 項；群組 A、C、B、E、G、P）。
mon59_events.py → events_results.csv、events_stdout.txt（12 項）。
mon59_cfg.py → cfg_results.csv、cfg_stdout.txt（15 項）。
mon59_e2e.py → e2e_results.csv、e2e_stdout.txt（R、A、B、C 共 32 項；需要 MON-54 留在 scratchpad 的 cache_A）。
*_results.csv 的 defect 欄：Y＝缺陷；R20、R8、R22＝已揭露的殘餘風險；觀察＝不列缺陷。
forward/ 快照：開工前與完工後 2182 檔的 sha256＋mtime 逐檔比對，結果見 snapshot_compare.txt。
