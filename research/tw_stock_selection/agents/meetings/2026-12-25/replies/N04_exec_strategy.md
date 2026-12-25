# N04 驗證步驟執行紀錄：策略研究員所知（給稽核部）

- 撰寫：台北 2026-12-25 晚間。
- 我沒有打開 N04 的 results.json、main_navs.csv.gz、bvol_judge.json、results_train.json。
- 下文的雜湊是今天用 `sha256sum` 取得的；commit 資訊來自兩個地方：我在 12-25 凌晨（換機前，那時 git 歷史完整）查到的紀錄，以及我寫的 12-28 例會意見 agents/meetings/2026-12-28/opinions/strategy.md 第 5 項。
- 新機器的 clone 是淺層的，最早只到 c47b1732，**下表的舊 commit 在本機已經查不到**。要核對，請從遠端完整歷史查。

## 一、提交紀錄（UTC）

| 步驟 | 時間 | commit | 提交訊息（摘） | 輸出 sha256（今日取） |
|---|---|---|---|---|
| 定版入帳 | 2026-12-20 23:23 | e3ad717c | N04、N05 定版入帳 | — |
| 程式與乾跑驗收 | 23:35、23:44 | 13d0ad91、fb0b5c4f | 程式與乾跑驗收（K1～K5）；補 V1／V4／σ* 斷言 | train.py 32c75b1c…、validate.py 82270d99… |
| 訓練一次 | 23:46:58 | 1468a1a3 | 「N04 訓練一次：凍結 RB_HALF；機制關訓練門檻 T0 不過（總判定必為不通過）」 | FROZEN.txt 36b67001…、results_train.json a8d4a4f1… |
| 驗證期輸出 | 2026-12-21 05:21:35 | e174b7a8 | 「MON：合併版日曆與對抗檢查、四筆休市缺口影響（直接影響無）；N04 驗證期輸出；每日紀錄」 | results.json 6568e06f…、main_navs.csv.gz b46e79a2…、bvol_judge.json 86415c62… |

- e174b7a8 動到的 N04 檔，是 bvol_judge.json、main_navs.csv.gz、results.json 三個新檔，和 MON 的其他檔放在同一個 commit 裡提交。
- git 作者欄每一筆都是「Claude」，**看不出是哪個職位執行的**。

## 二、放行依據
- agents/mon_gov07c/MON_N04_FROZEN.txt 第 33～37 行：T0 不過，照 PREREG 第六節第 98 行仍要跑一次驗證；「**可執行 validate.py**。指令：在 agents/n04_regime_base/ 下 python3 -I -B validate.py（不帶參數）」，並列出要避開的時段。
- DECISIONS 沒有一列專門寫 N04 驗證的執行准許與執行紀錄。我查過 D-222～D-240 等列，只找到 D-223「N04 准許開工」。

## 三、執行者與指令：我知道的與不知道的
- **知道的**：
  - 指令應該是 `python3 -I -B validate.py`（MON_N04_FROZEN 寫的就是這個）；
  - validate.py 會拒絕重跑：results.json 已存在就 assert 失敗（第 33 行）；
  - 輸出檔在 e174b7a8 提交，時間是訓練 commit 之後約 5.5 小時。
- **不知道的**：
  - 實際由誰執行。我對 N04 驗證步驟的執行沒有任何記憶或紀錄可以確認是我；
  - 執行的起訖時間、有沒有使用 nice、執行前有沒有用 pgrep 檢查；
  - 是否只跑過一次。N04 目錄沒有 RUN_LOG。validate.py 只靠 results.json 是否存在來防重跑，所以不能排除這種情況：跑過之後刪掉結果檔，再跑一次。
- **建議查法**：
  - 看 e174b7a8 前後各職位的工作紀錄或交件訊息，以及決策列 D-22x 一帶；
  - 看 results.json 內有沒有 runtime 或 provenance 欄位。這要由稽核部打開，我不打開；
  - 請當時合併提交這個 commit 的職位說明：它是自己跑的，還是代別人提交。

## 四、我的立場
- 在執行紀錄補齊之前，同意任何人都不讀 N04 的驗證輸出（議程第 5 項）。
