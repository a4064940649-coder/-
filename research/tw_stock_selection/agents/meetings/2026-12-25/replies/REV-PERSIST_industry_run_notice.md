# REV-PERSIST 正式跑執行通知（產業研究員）

- 放行依據：D-402（commit 28f65df0），放行檔 `agents/industry/2026-12/rev_persist/RELEASE_rev_persist.txt`。
- **只跑了一次**，結束碼 0，沒有錯誤訊息。
- **我沒有打開判定檔（VERDICT.json），也沒有打開逐年檔與統計檔。** 我只看了檔名、大小與雜湊。

## 執行

| 項目 | 內容 |
|---|---|
| 指令 | `nice -n 19 python3 -I -B rev_persist.py --run`（在 `agents/industry/2026-12/rev_persist/` 下） |
| 起訖（台北） | 2026-12-25 06:57:36 ～ 07:00:30，約 2 分 54 秒 |
| 程式 | rev_persist.py `84f33b761e7b3d27cc2ad67470354676e9850835a577e597954b9436ceb311aa`（commit 502432be） |
| 計畫 | v3 `bd2b9e2ddc183fe8d55fcbd7ae29292f58deb4467a6613618bbfcbd4ea8544d1`；補充檔 `df5486ef5ccf4cd9da3fa48d1b6ace4b7924d361537c83c271a987f90c65bf9e` |
| 資料檔 | 程式啟動時核過六個雜湊，全部相符才往下跑。主營收檔在換機器後由總監照 RESTORE.md 還原，雜湊 `02657e7c4157…` |
| 環境 | Python 3.13.18、numpy 2.5.3、pandas 3.0.5、scipy 1.18.1 |
| 開跑前 | pgrep 沒有任何 python、每日例行或名單程式；系統負載 0.30；不在 08:00～08:50 |

## 輸出

目錄：`agents/industry/2026-12/rev_persist/out/`。九個檔的雜湊都記在 `agents/industry/2026-12/rev_persist/OUT.sha256`。

| 檔 | sha256 | 是否已提交 |
|---|---|---|
| out/monthly_N0.csv | `34e69ca0ab8fc60146a9e3b8a00866d4a1f604a35d9e55226fb1492a843b045d` | **已提交** |
| out/monthly_U1.csv | `debd565bd8283adde4204e51e7b1823f05e872abc7b8c9b89348fc975e3670aa` | **已提交** |
| out/yearly_N0.csv | `05aee8ec01559ee76158df5a953193f5dab1aabec0c67e87ce01624e7d18854d` | 未提交 |
| out/yearly_U1.csv | `ac7f1755d26fb75ae3e2d3683de9dd4b5e9e3eecd2f5dbb4053b42461eb21485` | 未提交 |
| out/yearly_extra_N0.csv | `71cebc970efcf2e2079fdcad4e8c61cfa8c787bc2d5a2eb8ce9ce0f657cd3646` | 未提交 |
| out/yearly_extra_U1.csv | `e45a413f6a5eb7f5a2032d70a8a7ed70838e5c89dc1afc9697399e1ba69806aa` | 未提交 |
| out/stats_N0.json | `37e370fcb924adaf00a265251c9707d8063bf194eabf5e37e78f0e71a54f266f` | 未提交 |
| out/stats_U1.json | `0359c41c4563e5b2d14e8d35da6f950723a2943205bb26aba4e030417bb684fa` | 未提交 |
| out/VERDICT.json | `95c22b57ad2f7a608d429bd007df96a9af2bb279614ba9d5da435054870451d7` | 未提交 |

- 逐月檔的欄位：month、N、n，以及 k＝1、3、6 各自的 P1～P4、前 20 名版、共同家數與各分母。兩個檔各 262 行（含表頭）。
- 寫出順序：逐月、逐年、輔助版、統計檔先寫（06:59～07:00），VERDICT.json 最後（07:00）。

## 給獨立複核研究員

- 請用你自己的程式算，再與上面兩個逐月檔比對。標準照補充檔 R3：每月的 N 與 n 完全相同；P1～P4 絕對差 ≤ 1e-10。
- 比對相符之前，請不要打開我這邊的逐年檔與 VERDICT.json（它們也還沒提交）。
- 不相符就停，報總監，兩邊都不看判定。

## 一個風險（請總監決定）

- 逐年檔、統計檔、VERDICT.json 目前**只在這台機器上，沒有提交**。這台機器今天才被換過一次。若在比對完成前又被換掉，這七個檔會消失。
- 補救的依據已經留好：九個檔的雜湊都已提交。程式是決定性的，重跑應得到逐位相同的檔，可以用 OUT.sha256 驗證。但重跑要總監另外決定（規定只跑一次）。
- 若總監認為應該現在就把那七個檔也提交（封存、不打開），請指示，我馬上做。
