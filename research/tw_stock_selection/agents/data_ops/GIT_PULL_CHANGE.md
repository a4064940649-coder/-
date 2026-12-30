# 推送被拒時怎麼拉：現行寫法清單與改法（資料組，2026-12-30；D-519 ②；**提案，待稽核部核、總監記決策後才改**）

## 結論
1. **把 `--autostash` 全部拿掉就夠了，不用另寫檢查。** 沒有它時，工作目錄只要有未提交的修改，git 自己就會拒絕拉，檔案一個都不會動（12-30 在暫存倉庫試過；git 2.43）。
2. **平常根本不用拉。** 所有人共用同一個工作目錄，別人提交了，你這邊就已經有。本機紀錄：12-24 換機以來推送 926 次，**真的拉到東西只有 1 次**（12-25）。開工前先拉的習慣（包括資料組自己）也停掉。
3. 1/12 晚上有一個要先講好的情形，見第三節。

## 一、共同寫法（建議放進 governance/AGENT_BRIEF.md，其他地方都指到這裡）
> 直接推：`git push origin HEAD:claude/trusting-thompson-f9wa47`。**開工前不用先 pull。**
> 推送被拒才拉：`git -c gc.auto=0 -c maintenance.auto=false -c rebase.autoStash=false pull --rebase origin claude/trusting-thompson-f9wa47`，成功再推。
> **不得加 `--autostash`，不得自己 git stash。**
> 印「You have unstaged changes」或「index contains uncommitted changes」＝有別人未提交的檔：不要動它，等 5 分鐘再試，最多 3 次；還是不行就報總監，已提交的留在本機，不會不見。
> 有衝突：`git rebase --abort`，報總監。

## 二、要改的地方
**A. 文件（可以直接改）**

| 檔 | 位置 | 現在 | 改成 |
|---|---|---|---|
| governance/AGENT_BRIEF.md | 第 8、10 行 | 有 --autostash | 第一節全文（由總監或治理組改） |
| agents/data_ops/RUNBOOK_2027-01-12.md | 第 12 段、12-nolist 的 P=1 那兩行 | 被拒就 pull --autostash 再推 | 拿掉 `--autostash`，加 `-c rebase.autoStash=false`；「算通過」下加第三節那一句 |
| agents/data_ops/READY_MIX05_1231_0106.md | 第 23 行 | 有 --autostash | 同第一節 |
| agents/data_ops/DAILY_ROUTINE_CHECKLIST.md | — | **沒有寫到 pull，不用改** | — |

**B. C4-D 文件（前推線的例行文字，D-421 ②，要另記決策才改）**

| 檔 | 位置 | 改成 |
|---|---|---|
| agents/c4d/tools/RUNBOOK.txt（1e00424f58df） | 第 39、119、120、122、141 行 | 第 39、119、141 行拿掉 --autostash；第 120、122 行（檢查 stash 有沒有放回去）整行刪；加「有別人未提交的檔時等 5 分鐘、最多 3 次」 |
| agents/c4d/GOLIVE_20261230.txt | 第 113 行（舊工具備援） | 拿掉 --autostash |

agents/c4d 底下的 OPENAPI_GOLIVE_STEPS.txt、RUNBOOK_v2_DRAFT.txt、OPENAPI_CHANGES、OPENAPI_LIVE_TRIAL_PLAN、COLDSTART_NOTES、ops/ 舊版是切換過程的紀錄，不改；以後回退要用到時，照新規則做。

**C. 排程提示（讀過線上全部啟用中的排程；由總監改）**

| 排程 | 現在 | 要不要改 |
|---|---|---|
| C4-D 08:15（trig_019B…52MN）、18:30（trig_01Kd…SqUst）、21:30（trig_012A…3CCA） | pull --rebase **--autostash**，另有「autostash 放不回去」一句 | **要**；兩處一起改 |
| 每日官方快照 21:35（trig_01WY…E5e1） | pull --rebase **--autostash** | **要**；12-31 晚上本來就要改這支，建議同一次改，**SNAP_NOON_SCHED_TEXT.txt 寫「第 5 點不動」要跟著改成只換這一句** |
| 舊工具備援 1/7（trig_01Vn…s2dB）、1/13（trig_01TY…QBRuf） | pull --rebase **--autostash** | **要** |
| C4-D 留底 08:52（trig_01U4…cog4）、19:05（trig_01TF…4RJ）、21:50（trig_01AJ…TJ1） | pull --rebase，沒有 --autostash | 不用；已經安全 |
| 每日研究 06:49（trig_018u…2SD3） | 「被拒只用 pull --rebase」，沒有 --autostash | 不用 |
| 換股例行 22:06（trig_011d…scDn） | 指到 AGENT_BRIEF | 不用；AGENT_BRIEF 改了就跟著變 |
| 其他啟用中的排程（巡檢、提醒、MIX-05 三則等） | 沒有寫到 pull | 不用 |

**D. 沒有列的**：agents/gov07_confirm/RUNBOOK_FORWARD.txt 與確認題作業說明沒有搜到這種寫法；禁讀目錄沒有搜。

## 三、1/12 晚上：工作目錄本來就不會乾淨
- 封存（raw/twt49u、twse_reduce、e50_tr_official、official_snapshots）當晚重產後**不提交**（D-431 ②），所以那幾天一直有未提交的修改，照新規則一定拉不下來。
- 只有推送被拒才會碰到；照過去的次數，機會很小。
- **被拒時的做法**：名單已提交在本機，不會不見。印「不過」就報總監，**不要為了推上去而 stash 或還原封存**；下單表照四個條件交，不等推送。隔天由總監決定什麼時候處理。
- 不影響交表、記錄「有沒有交出」、網站上傳：這些都不靠推送。

## 四、試過的
暫存倉庫裡：遠端有新提交、本機有一個已提交、另有一個別人寫到一半的檔。
- 不加 --autostash：拒絕（結束碼 128），寫到一半的檔沒有變，stash 沒有增加。
- 檔案收乾淨後再拉、再推：成功，兩邊的提交都在。
