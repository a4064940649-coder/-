# R2008-FULL 正式執行操作清單（RUNBOOK）

策略研究員，台北 2026-12-25 撰寫。
- 依據：PREREG.txt（定版 70b1846c0df0…）、CODE.sha256（43fd90ba14d1…）、MON_R2008_FULL_V3_REVIEW.txt 第五、六節（11 步）。
- **本檔只是操作清單，不是放行。** 每一步都要等總監在決策列放行後才能執行。任何一步中途失敗即停，照實回報，不改程式、不重跑。

## 〇、每一步開跑前都要做的檢查（共同）

1. `pgrep -a python3`：沒有其他 python 重程式在跑。若有，等它結束，不並跑。
2. 記憶體 ≤ 3 GB。重運算只在總監指定的時段，06:20 前停手。
3. `cd /home/user/-/research/tw_stock_selection/agents/r2008_full`
4. `sha256sum -c CODE.sha256`：四檔都要 OK。
5. `sha256sum PREREG.txt` 要等於 `70b1846c0df01ce0453b7ca8b7b3278e31a737dc7db2234cd74968ce00115a27`。
6. `git -c gc.auto=0 status --short .`：本目錄沒有未提交的修改。RUN_LOG.jsonl 只允許上一步留下、已提交的內容。
7. 帳本已有唯一的 R2008-FULL 列。程式的 C7 門禁會自動核；人工另看 governance/trial_registry.csv。
8. 本步結果檔還不存在。程式會自動拒跑，人工另確認。
9. 一律用 `nice -n 19 python3 -I -B <程式> <參數>` 執行，不用其他包裝（機器上沒有 /usr/bin/time）。

**提交紀律**（每一步相同）
- 新檔先 `git -c gc.auto=0 add -- <路徑>`。
- 再 `git -c gc.auto=0 commit --only -m … -- <路徑…>`。
- 提交後用 `git show --stat HEAD` 核對只含本步的檔。
- push 用 fast-forward；被拒時用 `pull --rebase`（不加 --autostash）。
- 不 merge、不 amend、不 force。
- 提交前不得打開結果檔看數字；只允許用 `sha256sum`、`ls -l`、`wc -c` 確認檔案存在與大小。

## 一、步驟總表

| # | 步驟 | 由誰 | 放行條件 | 指令 | 輸出 | 提交 |
|---|---|---|---|---|---|---|
| 1 | 定版 commit | 策略研究員 | MON V3 回審 | — | — | **已完成**：5fd1ed62 |
| 2 | MON 看差異 | MON | 只有 V1～V3 與雜湊變動 | — | — | MON 報告 |
| 3 | 治理組入帳（題目代號 R2008-FULL；正式 N +36、N_upper +180） | 治理組 | 第 2 步通過；沒有其他程式在跑 | — | 帳本一列 | 治理組 |
| 4 | 容量檢核一次 | 策略研究員 | 已入帳；交易研究員的核對程式已對齊 v3 欄位並提交；總監排時段 | 見第二節 | CAPCHECK_FULL.json、CAPCHECK_FULL.sha256、series/capcheck_full_e50raw.csv、RUN_LOG.jsonl | 4 檔 |
| 5 | 交易研究員簽核、MON 抽核 | 交易研究員、MON | 第 4 步已提交 | 交易研究員的 signoff_check_full.py | CAPCHECK_FULL_SIGNOFF.txt（含「簽核：通過」「職位：交易研究員」與容量檔雜湊）；MON 抽核檔 | 各自提交 |
| 6 | 主口徑一次 | 策略研究員 | 第 5 步兩份都已提交；總監放行（只跑一次、時段、失敗處理） | `nice -n 19 python3 -I -B full.py --part U1` | series/full_part_U1.json、series/full_U1_r.csv.gz、series/full_U1_d.csv.gz、RUN_LOG.jsonl | 4 檔 |
| 7 | 選格一次 | 策略研究員 | 第 6 步結果已提交，提交前不打開 | `nice -n 19 python3 -I -B full.py --final` | FULL_TABLE.csv、RANK.txt、RANK.sha256、FULL_RESULTS.json、RUN_LOG.jsonl | 5 檔 |
| 8 | 敏感度兩組，各一次 | 策略研究員 | 選格四個檔已提交（程式會擋） | `… full.py --part N0`，提交後再 `… full.py --part MASK` | 各 series/full_part_{N0,MASK}.json、full_{N0,MASK}_{r,d}.csv.gz、RUN_LOG.jsonl | 每組 4 檔，分兩次提交 |
| 9 | 敏感度彙整一次 | 策略研究員 | 兩組敏感度都已提交 | `… full.py --sens-final` | FULL_SENS.json、RUN_LOG.jsonl | 2 檔 |
| 10 | MON 與獨立複核各自重算 | MON、獨立複核 | 全部結果已提交 | 各自程式 | 各自報告 | 各自提交 |
| 11 | 向產品擁有者報告 | 總監 | 兩份重算都相符；與切窗版並列 | — | — | — |

**順序**
- 登記的順序是選格（第 7 步）在前、敏感度（第 8、9 步）在後。程式會擋：沒有 RANK.txt、RANK.sha256、FULL_RESULTS.json、FULL_TABLE.csv 四個已提交的檔，--part N0、MASK 與 --sens-final 一律拒跑。
- 每一步之間，帳本不得在程式讀取帳尾的期間改動。第 7 步讀 N 與 N_upper 算 DSR。

## 二、容量檢核（第 4 步，單獨一節）

**開跑前另外要核的事**
- 交易研究員的 signoff_check_full.py 與測試已依 REVIEW_R1_RESPONSE.md 第六節的欄位對齊，並已提交。核對方式：看其最後一次 commit 晚於本題定版 commit 5fd1ed62。
- 決策列已記下總監排定的時段。
- 本目錄沒有 CAPCHECK_FULL.json、CAPCHECK_FULL.sha256、series/capcheck_full_e50raw.csv。
- 依賴：raw/tsd_extra_new/7e6e6ed4/daily_early 與 scratchpad 的 s75/cache_cont/e50_ohlc.csv 都在。程式會核以下兩個雜湊，不符即拒跑：
  - 早期日 K 檔案清單雜湊＝847b68112caf…；
  - 截至 2018-12-28 的 0050 序列雜湊＝dcf0722dbb57…。

**指令**
```
nice -n 19 python3 -I -B capcheck_full.py
```
- 預期：每格印一行耗時與記憶體，最後印 `wrote … CAPCHECK_FULL.json {summary}`。
- **summary 這一行只看「有沒有印出」，不讀內容；記錄時把它截掉。**
- 乾跑 2 格 × 2 條約 12 秒；正式 36 格 × 20 條估約 1～2 小時（未實測），記憶體約 1.3～1.5 GB。

**預期輸出與提交**
- CAPCHECK_FULL.json（只有比例、次數、金額分布，沒有報酬、淨值、代號、名單）
- CAPCHECK_FULL.sha256
- series/capcheck_full_e50raw.csv
- RUN_LOG.jsonl（capcheck_full 的開始列與結束列，結束列記三檔雜湊）
- 四檔一起提交，提交前不打開 JSON。

**中途失敗**
- RUN_LOG 會留下「有開始沒結束」。之後程式會拒跑，要總監決定才能處理。
- 不得刪 RUN_LOG 列，不得自行重跑。

**第 5 步（簽核）的放行**
- full.py 的 capacity_gate 會核以下各項，任一不符即拒跑第 6 步：
  - 三檔已提交，且與 RUN_LOG 結束列相同；
  - JSON 不是乾跑；
  - PREREG 雜湊相同；
  - 36 格 × 20 條；
  - 由現行 CODE 產生；
  - 簽核檔含容量檔雜湊、「簽核：通過」「職位：交易研究員」。
- 36 格全被標時，第 6 步以後照常執行，TOP 記「無」（總監裁定（乙））。
- 若有「整股或零股時代單獨看不過」的格，結論另寫一句，不只引用全期旗標（MON 第七節建議）。

## 三、各步的「提交前不得打開」清單

| 步 | 不得打開（提交前） | 可以做的 |
|---|---|---|
| 4 | CAPCHECK_FULL.json | sha256sum、檔案大小 |
| 6 | series/full_part_U1.json、full_U1_r.csv.gz、full_U1_d.csv.gz；終端每格印的那一行只有耗時與記憶體，沒有報酬 | sha256sum、大小（每檔須 ≤ 5 MB；程式超過即停） |
| 7 | FULL_TABLE.csv、RANK.txt、FULL_RESULTS.json；終端會印 `TOP <格> <編號>`，記錄時只記「有印出」 | sha256sum |
| 8 | 各 part 檔 | 同 6 |
| 9 | FULL_SENS.json | 同 6 |
- 第 7 步提交後到第 10 步完成前，選格結果不對外（MON 第六節 5）。
- 打開之後若發現任何問題，照實回報，不改準則、不改程式。

## 四、20 條路徑淨值：現行程式沒有輸出（請總監決定要不要動程式）

- 現況：
  - full.py --part 只輸出每格**主跑**（200 萬、位移 0）的日對數報酬 `full_<tag>_r.csv.gz`，以及對 B-VOL 的差 `full_<tag>_d.csv.gz`；
  - 20 條路徑只在 part JSON 留下彙總統計（s、年化、回撤、Sharpe、對 0050 與 B-VOL 的差、分段 s）；
  - 逐日淨值沒有存。
- 所以獨立複核目前只能全部重算主跑，以及現行格與切窗版的逐日比對。其他 19 條只能核彙總值，或自己跑引擎重算。
- 若要輸出，必須改 full.py 並重鎖 CODE.sha256，MON 要再看一次差異。我沒有動。
- 可行的改法（供決定用）：
  - run_part 另寫 `series/full_<tag>_nav_<格編號>.csv.gz`，一格一檔，每檔 20 欄（N0、MASK 為 12 欄）；
  - 用 `float_format='%.10g'`，每檔估約 0.5～1 MB，不超過 5 MB；
  - U1 共 36 檔，N0、MASK 各 36 檔；
  - 檔名記入 RUN_LOG 結束列，load_part 與 step_gate 一併核雜湊。
- 估計：程式改動約 10 行，單元測試與乾跑再過一次即可。執行時間幾乎不變，只多寫檔。
- 不建議把 720 欄放進同一檔：估計壓縮後 20 MB 以上，超過 5 MB 上限。
