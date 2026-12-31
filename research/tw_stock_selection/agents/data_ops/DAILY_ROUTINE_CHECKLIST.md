# 每日例行步驟清單（DAILY_ROUTINE_CHECKLIST，資料組，2026-12-25 台北 07:30；同日 19:25 依 MON 審查補 4 處並加第四、五節）

- 來源只用資料組可讀的檔：
  - xq_scripts/site/state/README.md：指令以它為準；
  - xq_scripts/README.md；
  - 各程式的檔頭：update_daily.py、daily_source_check.py、make_thermo.py、build_site_data.py、preview_today.py、make_screener.py、make_guide.py、daily_check.py、ky_alert_check.py。
- 〔2026-12-29 更正，D-512〕這份清單原本把「官方日 K 倉庫更新」寫成由 daily_step0.sh 做，**是錯的**：那支更新的是另外兩份複本，不碰 `<tsd>`。現在分成第 1 步與第 1b 步。
- 佔位符：
  - `<tsd>`＝**第 1b 步剛更新過的那一份**官方日 K 暫存 clone（目前是 /tmp/claude-0/s/487935851133/scratchpad/tsd）。〔12-25 晚 MON 必改 1〕不要用 restore_env.sh 建在舊暫存路徑的那一份，裡面沒有月營收補充檔（data/mops/revenue_hist），拿它跑 KY 示警會「檢查失敗」。restore_env.sh 結尾也會印出這句提醒；
  - `<raw>`＝research/tw_stock_selection/raw/jb7k6295r7-bot_tw-stock-data；
  - `<今天>`＝YYYY-MM-DD；
  - `<訊號月>`＝最新一期已到齊營收的下一個月。
- 下表的路徑都相對於倉庫根目錄 /home/user/-（R＝research/tw_stock_selection、X＝xq_scripts/site）。

## 一、步驟表

| # | 步驟 | 指令 | 讀什麼 | 輸出（網站資料集） | 必做？ | 失敗時 | 連網 |
|---|---|---|---|---|---|---|---|
| 0 | 環境 | 容器被重置時先 `bash R/restore_env.sh`（state/README「容器被重置時」） | data_sources.txt、ext_vendor | — | 只在重置後 | 照 README；面板 N 不同屬已知 | github.com（clone 外部倉庫與上游） |
| 1 | 前推線第 0 步 | `bash R/agents/o_forward_infra_live/daily_step0.sh`（一天只能跑一次，D-431 ④） | 它自己的兩份複本（和 `<tsd>` 是不同的上游） | R/agents/live_tracking/main_forward（禁讀） | 必做 | **結束碼 0 不代表 `<tsd>` 已更新**：這支完全不碰 `<tsd>`（D-512；STEP0_CLONE_20261229.md）。失敗時照它印的訊息報總監，不影響第 1b 步以後 | github.com（stevenhsiehsheng-ctrl/tw-stock-screener、jonatw/finlab-txd）；每月 9～20 日另抓官方月營收 |
| 1b | **官方日 K 倉庫更新**（2026-12-29 起；D-512 ④） | 貼本檔「第 1b 步」那一段 | 上游 GitHub | `<tsd>` | 必做，每天都做 | **先核是不是真的沒有新資料**：git -C <tsd> ls-remote origin refs/heads/main 的版本和 <tsd> 的 HEAD 不同，就是複本沒更新，照 RUNBOOK_2027-01-12.md 第 1 段更新一次，再往下做。版本相同才是上游沒更新；當天 14:00、19:15 各再看一次，有了就補跑第 2、4～8b、11 步；daily_step0.sh 不重跑。<br>還沒到前一個交易日以前：第 9、10 步照跑；第 2、4～8、8b、11 步不跑、不上傳；回報第一行寫「日 K 未更新，網站停在 <日期>」 | github.com（jb7k6295r7-bot/tw-stock-data） |
| 2 | 自有資料快照 | `python3 -I -B R/raw/tsd_extra/update_daily.py <tsd>` | `<tsd>` 的 git 目錄表與新檔（git cat-file） | raw/tsd_extra/（進版控；不是網站資料集） | state/README 每日追加第 1 步 | 回 1＝有類別失敗，只記錄、不影響其他例行 | 不連網（只讀本機 clone） |
| 3 | **兩來源比對**（**06:49 不做**；D-536；改由另一支排程在交易日 09:12 跑） | `python3 -I -B R/agents/data_ops/source_check_late/run_source_check.py --tsd <tsd>`（在 research/tw_stock_selection 下跑） | 官方月營收（上市、上櫃）、近 30 日 TWT49U；`<tsd>`；raw/twt49u；今天有沒有主機被擋 | R/agents/audit_daily/source_check_log.csv（不是網站資料集） | 交易日必做；非交易日不跑、不連網 | 0 做完；10 做完，但有主機被擋或今天沒連網（回報寫一句，不補跑）；9 非交易日；4 時間不對；1 沒有留下紀錄，報資料組。不要另外手動 curl 官方網站 | **連網，最多 3 個請求**：openapi.twse.com.tw、www.tpex.org.tw、www.twse.com.tw 各 1。任一台今天已被擋，三發都不連。2027-01-07、01-13 由程式自動不連網（D-512 ⑤） |
| 4 | 環境溫度計 | `python3 -I -B X/make_thermo.py X/data/thermo.json <tsd> --check <暫存檔>` | `<tsd>`、`<raw>`、raw/twt49u、S83 研究存檔 | thermo | 必做（每日追加第 3 步；--reduce-fix 不帶） | rows 有變才上傳 | 不連網 |
| 4b | **補做結算**（只有前一個交易日是下單日、當天還沒結算時才做；D-509） | `python3 -I -B R/agents/data_ops/settle_gate.py --month <名單月> --exec-date <下單日> && python3 -I -B X/monthly_rebalance.py settle --month <名單月> --tsd <tsd>` | R/agents/strategy_monthly_check/no_list/NO_LIST_LOG.csv 該月**最後一列**、當晚的名單檔、`<tsd>` | 段落表、換股後持股檔與現金檔（不是網站資料集；第 5 步會讀） | 有補做時才做；**前半沒有過，後半不得跑** | 「否」：不結算，永遠不補。「延後」：原日期不結算，新的下單日有交表才照新日期結算。**沒有這一列**：先查前一晚的交表訊息，23:30 前有交 → 補記、稽核部核過才結算；查不到 → 當成沒有交出。三種都不用 `--force`。「是」但記得太晚（記在出名單日隔天 00:00 以後；或同一個出名單日先記「否」、23:30 以後才改成「是」），或名單檔不見、和紀錄不同、日期對不起來：不跑，報總監。原因：settle 找不到當晚名單時不會停，會自己重算一份照樣換股 | 不連網 |
| 5 | 網站資料 | `python3 -I -B X/build_site_data.py <月份 csv> <策略持股 csv> <月份 json> X/profit.json <今天> <下次訊號日> <下次執行日> X/data <tsd> X/state/segments.csv -`（state/README「網站資料」） | 名單 R/agents/s18_live_list/lists/（**沒交表的月份仍用上個月的名單檔**）、profit.json、`<tsd>`、段落表 | status、actions、holdings、nav、yearly、top20、risk、live、trades 等 | 必做 | 合計列總資產對不上就報錯、不寫檔 | 不連網 |
| 5b | 排名前 20 的漲跌（2026-12-30 起；D-517 ①） | `python3 -I -B X/make_top20_perf.py <月份 json（和第 5 步同一個月的空倉版，不是 _strategy）> X/data <tsd>` | 名單 json、X/data/top20.json、`<tsd>` 的日 K 與除權息檔；不讀帳戶檔 | top20（只在第 5 步的輸出後面加欄位與兩列對照） | 必做，**一定接在第 5 步之後、上傳之前** | 印「停，沒有改檔」：top20 仍可照第 5 步的樣子上傳，新欄位會顯示「—」，回報寫明原因。印「待查」有股票：照樣上傳，回報寫明，請資料組查有沒有除權息 | 不連網 |
| 6 | 每日試算 | `python3 -I -B X/preview_today.py <訊號月> X/state/holdings_after_<月>.csv <現金> <底倉股數> X/data/preview.json --repo <raw> --repo <tsd>` | 同 make_list.py | preview（第 12 個資料集） | 必做（state/README，2026-11-24 起） | rows 有變才上傳；回報列試算買賣檔數與代號 | 不連網 |
| 7 | **盤後選股表** | `python3 -I -B X/make_screener.py X/data/screener.json --repo <raw> --repo <tsd> --month <和第 6 步同一個訊號月>` | `<raw>`、`<tsd>`、raw/tsd_extra（法人、融資融券、本益比等） | **screener（第 13 個資料集）** | **state/README 寫「每天在 update_daily.py 之後跑」** | 回 1＝策略欄位與 make_list 不一致，當天不要上傳，回報第一行寫明；tsd_extra 某類沒更新到基準日時該組欄位整組空值、meta 有「警告」，回報要提 | 不連網 |
| 8 | 換股操作指南（新版 12-28 換上，D-502；**沒交出下單表的月份也照常重產、上傳**。出名單日當晚一定先記「有沒有交表」（RUNBOOK_2027-01-12.md 第 10b 段），再產生網站） | `python3 -I -B X/make_guide.py X/data X/state/owner` | status、preview、state/owner 的帳戶與下單表、NO_LIST_LOG.csv | guide、guide_orders。**只產生、只上傳網站，不提交**（D-430：含帳戶內容，倉庫是公開的；兩檔與 state/owner/ 已移出版控，不得用 git add -f 或 commit --only 帶進去） | 必做（2026-12-11 起，接在 build_site_data、make_thermo 之後）。換過機器時，先請總監還原帳戶檔並核 sha256 才能跑 | 〔MON 必改 3〕失敗：不上傳 guide、guide_orders，保留舊版，回報第一行寫明（印「每月名單紀錄…停」＝NO_LIST_LOG.csv 不在或壞了，先修紀錄再重跑）；訊號日與下單日失敗要立刻通知總監 | 不連網 |
| 8b | 每月換股說明（新版 12-28 換上，D-502；**沒交表的月份也照常重產、上傳**，一樣先記再產生；monthly，2026-12-26 起；D-425 總監指示加入；同日改成四個參數） | `python3 -I -B X/make_monthly.py X/data X/state/owner <暫存>/monthly_full.json R/agents/c4b/calendar/trading_days_2027_v20261226.txt` | status、trades、actions、舊的 monthly.json、state/owner、交易日曆、NO_LIST_LOG.csv | monthly。**上傳網站用 `<暫存>/monthly_full.json`（完整檔，不進版控）**；進版控的 X/data/monthly.json 不含「你的帳戶」一欄（倉庫是公開的），不要拿它上傳 | 必做（接在第 8 步之後） | 失敗：不上傳 monthly，保留舊版，回報第一行寫明。提交前確認 `grep -c '"你的帳戶"' X/data/monthly.json` 是 0（只查欄名，D-427 ①；說明文字可能出現同樣四個字），不是 0 就不提交 | 不連網 |
| 9 | 每日回測檢查 | `python3 -I -B R/agents/audit_daily/daily_check.py <今天>` | 正式管線（複製到暫存執行）、navs_official.csv.gz、status、live | R/agents/audit_daily/log.csv | 必做（每日追加第 4 步） | 五項數字（2019 起年化 48.86、全期年化 34.46、20 條中位數 46.42、已出場 381 筆、總筆數 389）與逐日淨值差 0 才是判準；N、reduce_info、exright_info 不同視為通過（產品擁有者 12-01、12-05 決定） | 不連網 |
| 10 | 磁碟 | `df -h /home/user` | — | — | 必做（每日追加第 5 步） | 可用空間 < 1 GB 時，回報第一行提醒 | — |
| 11 | **KY 示警（12-26 起加入，接法見第四節）** | `python3 -I -B R/agents/data_ops/ky_alert_check.py <今天> R/agents/s18_live_list/lists/<名單月>.json <暫存>/ky_alert_<今天>.json --repo <raw> --repo <tsd>` | 名單 json、基底營收檔、`<tsd>` 的 data/mops/revenue_hist、官方終止上市清單 | R/agents/data_ops/ky_alert_log.csv（不是網站資料集） | 必做（D-385 ③；12-26 起） | 〔MON 必改 4〕平日：0 寫「KY：無示警」；10 回報第一行寫明內容；1 回報第一行寫「KY：檢查失敗」加原因，修好當天重跑。**訊號日：10 或 1 時下單表先不交**（10 問總監；1 修好重跑到 0）。不影響其他步驟 | 不連網 |

### 第 1b 步：更新並核對日 K 複本（約 10 秒；連 GitHub；每天第 1 步之後都貼）

```bash
T=/tmp/claude-0/s/487935851133/scratchpad/tsd; CAL=/home/user/-/research/tw_stock_selection/agents/c4b/calendar/trading_days_2027_v20261226.txt
G="git -C $T -c gc.auto=0 -c fetch.negotiationAlgorithm=noop"
A=$($G ls-remote origin refs/heads/main | cut -f1); B=$(git -C $T rev-parse HEAD)
if [ -z "$A" ]; then echo "連不上上游"; elif [ "$A" = "$B" ]; then echo "版本相同，不用更新"; else $G fetch -q --no-tags --depth=1 origin main && $G update-ref refs/heads/main refs/remotes/origin/main; echo "更新結束碼 $?"; fi
B=$(git -C $T rev-parse HEAD); L=$(git -C $T ls-tree --name-only HEAD data/universe/daily/ | grep -oE '20[0-9-]{8}\.csv$' | sort | tail -1); L=${L%.csv}
TD=$(TZ=Asia/Taipei date +%F); W=$({ printf '2026-12-%s\n' 28 29 30 31; grep -oE '^20[0-9]{2}-[0-9]{2}-[0-9]{2}' $CAL; } | awk -v d=$TD '$1<d' | tail -1)
echo "複本 ${B:0:8}，上游 ${A:0:8}；日 K 最後一天 $L，前一個交易日 $W"
[ -n "$A" ] && [ -n "$W" ] && [ "$A" = "$B" ] && [ ! "$L" \< "$W" ] && echo 過 || echo 不過
```

- **算通過**：印「過」（複本和上游同一版，而且日 K 最後一天不早於前一個交易日）。過了才做第 2 步以後。
- **印「版本相同」但日 K 不夠新**：上游真的還沒更新。先做第 9、10 步，網站不更新；當天 14:00、19:15 各再貼一次，過了就補跑。
- **補跑**：只做第 2、4～8b、11 步並上傳；第 3 步由 09:12 那支排程做、第 9 步當天已 PASS，都不重跑；**daily_step0.sh 不重跑**。08:00～08:50、18:15～19:10 不跑。
- 連不上、更新結束碼不是 0：隔 10 分鐘再貼一次；還是不行就報總監，照「不夠新」處理。
- **編號不同但結束碼是 0**：上游剛好在這幾秒又更新了，立刻再貼一次。
- **遇到臨時休市（颱風等）**：前一天沒有開市，這段會一直印「不過」。先確認兩所公告，報總監同意後照「過」往下做。

- **今天有沒有主機被擋，看 raw/official/openapi_daily/<今天>/STOPPED_HOSTS.txt（D-534）**：說明寫 waf（大小寫都算）、blocked、被擋、403、429 或任何 3xx 才算被擋，那台主機今天所有程式都不碰。`http=curl_` 開頭（逾時、斷線）或 5xx 不算被擋，只是那支快照自己停，其他程式照跑。沒有這個檔＝沒有人記過被擋，另看 agents/c4d/disp_openapi/MANIFEST.csv 今天的列。
- 上傳網站資料集的方式照 state/README 末段（網站資料庫文件，帶 if_version），本清單不涉及。
- **`nav20`（20 年回測圖）不在每日流程**，不用每天產生或上傳；回測更新才重傳（D-528）。頁面現行雜湊 23e60dca07c0（版本 30，D-543）；文字有問題退回 d097964eab98，圖不對退回 261da102e790。
- 換股日另照 eng_official_second_source/FINDINGS.md「換股日時程」，以及 1/13 的 REBALANCE_0113_CHECKLIST_r3f.md（雜湊看 agents/mon_gov07c/MON_0113_READINESS.txt 第十節）。

## 二、兩項從 12-11 左右起沒有跑的

**這兩項中斷，是總監排每日例行時漏掉的（總監 12-25 說明）。** 兩項在 state/README 裡都寫成每日步驟：
- 兩來源比對：README「每日例行追加步驟」第 2 步。
- 盤後選股表：README「盤後選股表」一節，「每天在 update_daily.py 之後跑」，是第 13 個資料集 screener。
- xq_scripts/README.md 沒有提到 screener。網站資料夾 X/data 確有 screener.json。

| 項目 | 最後一次 | 現況 |
|---|---|---|
| 兩來源比對 | source_check_log.csv 最後一列 2026-12-11（之前 12-08、12-10、12-11 都有） | 12-12 起沒有紀錄 |
| 盤後選股表 | 網站 screener.json 的基準日 2026-12-10（1,161 檔：上市 742、上櫃 419；營收月 2026-10） | 網站上的資料停在 12-10 |

**raw/tsd_extra 的現況（更正資料組先前的說法）**
- 先前資料組寫「raw/tsd_extra 停在 12-10、12-11」，那是 12-23 的狀態。
- 今天值班人員的每日例行（commit fab9d8e5，2026-12-24 23:07 UTC）改了 raw/tsd_extra 下 101 個檔。manifest.json 顯示每日類全部到 **2026-12-24**：
  - daily、inst_twse、inst_tpex、margin_twse、margin_tpex、sbl_twse、sbl_tpex、per_twse、per_tpex、instamt 兩類、marginmkt、marginratio、breadth、chtm、fulldelivery、tib、otc_exright；
  - tdcc 與 tdcc_summary 也到 2026-12-24；
  - 上游 commit 7c1ae6d571。
- 不是逐日類的：otc_reduce 到 2026-11-30、otc_parvalue 到 2026-08-31、stophalt 到 2026-11-17。都和上游一致，是有事件才有檔，不是漏。
- **籌碼資料已補齊到 12-24。**
- 注意：今天是直接更新 raw/tsd_extra。資料組 12-23 另存的增量資料夾 raw/tsd_extra_inc（12-14～12-22）與它重疊，以後讀 12-11 以後的資料以 raw/tsd_extra 為準，增量資料夾只作歷史。依 D-278，新資料經 MON 核對前不得用於回測。

## 三、結論：明天（12-26）起該不該加回去

| 項目 | 建議 | 加回前要先滿足 |
|---|---|---|
| 兩來源比對（第 3 步） | **加回**，照 README 原樣、每日一次 | (1) 總監確認連網許可仍適用：3 個官方請求，主機 openapi.twse.com.tw、www.tpex.org.tw、www.twse.com.tw。openapi_daily 12-23、12-24 的 STOPPED_HOSTS.txt 顯示有主機當天被停，加回後被擋照 D-278 只記錄、不重試。(2) 和 C4-D、開放資料每日存檔錯開時間，避免證交所主站同一天超過 3 次請求。(3) 第一次加回後核對 source_check_log.csv 多了一列 |
| 盤後選股表（第 7 步） | **加回**，接在第 2、6 步之後 | (1) raw/tsd_extra 已到 12-24，已滿足。(2) `--month` 用和 preview_today.py 同一個訊號月（12-11 之後是 2026-12）。(3) 回 1 時當天不上傳。(4) 第一次跑完先核 meta 有沒有「警告」再上傳，網站資料集約 0.8 MB |
| KY 示警（第 11 步） | **加入**，接在第 5、6 步之後 | (1) 程式測試 14／14 已過；稽核部兩項必改已納入，**需稽核部最後確認**。(2) 名單 json 用當月正式名單 R/agents/s18_live_list/lists/<月>.json，2026-12 這份存在。(3) 結束碼 1 一律回報「檢查失敗」，不可當成無示警。(4) 是否列入每日回報的固定欄位，由總監定 |

- 三項都不影響選股與網站其他資料集；失敗時都只記錄，不中止其他步驟。
- 例外（12-25 晚 MON 必改 4）：KY 示警在**訊號日**結束碼 10 或 1 時，下單表先不交，見第四節。

## 四、KY 示警接入每日例行（12-25 晚定稿；依 MON_DAILY_CHECKLIST_REVIEW.txt，commit eb8ceabb）

- **位置**：第 6 步（每日試算）之後、第 7 步之前。它只需要第 1b 步的 `<tsd>` 和名單檔。第 1b 步沒有過時不跑。
- **指令**：`python3 -I -B R/agents/data_ops/ky_alert_check.py <今天> R/agents/s18_live_list/lists/<名單月>.json <暫存>/ky_alert_<今天>.json --repo <raw> --repo <tsd>`
  - `<名單月>`：平日用最近一期正式名單，現在是 2026-12。1/12 名單產生後改用 2027-01。月初新名單還沒出來時沿用上個月的，不算失敗。
  - `<tsd>`：第 1b 步剛更新的那一份（見上方佔位符說明）。
- **輸出**：
  - 明細 json 寫到暫存，`<暫存>/ky_alert_<今天>.json`，不進版控、不上網站；
  - 每次一列記到 R/agents/data_ops/ky_alert_log.csv（程式預設的 --log）。
- **回報**：每日回報固定列一行「KY：<結果>（結束碼 n）」，和每日回測檢查並列。連續沒有這一行，就是漏跑。

| 結束碼 | 平日 | 訊號日（名單產生後、交給產品擁有者之前再跑一次） |
|---|---|---|
| 0 | 回報寫「KY：無示警」 | 可交 |
| 10 | 回報第一行寫明示警內容（哪一項：名單內有 KY、可算分數的 KY 上市家數 > 0、程式或營收檔雜湊變了） | **下單表先不交**，問總監 |
| 1 | 回報第一行寫「KY：檢查失敗」加原因；修好後當天重跑 | **下單表先不交**，修好重跑到 0 |

- 結束碼 1 一律當「檢查失敗」，不可當成無示警。

## 五、每日回報的完成欄（MON 建議 1）

每天在回報裡逐步寫「0～11：做／沒做＋結束碼」，沒做的寫原因。例如「1 做 0；2 做 0；3 由 09:12 做；…；11 做 0（KY：無示警）」。這次兩步漏跑兩週沒人發現，有這一欄就看得出來。

## 六、月度步驟（2026-12-26 補，D-416 ②；同日依 D-420 ② 補「怎麼判斷今天是否到期」、M2 改用 c4b_health.py；再依稽核部 MON_C4B_CALENDAR_CHECK 改 M1 判斷、M2 提早到第 1 個交易日；D-422 加 M2 前提與停牌日檔；D-423 停牌檔註解改寫、新增 M2b。**此後已定版前推線的例行步驟變更，一律等總監記決策列才改（D-421 ②）**）

06:49 每日例行的排程提示已改成照本清單逐步做（D-420 ②③），所以月度步驟**不另建排程**，每天例行都先跑下面的「到期判斷」，到期才做。判斷指令只讀本機檔，不連網。

**到期判斷**（在 research/tw_stock_selection 下，每天例行都跑；`<今天>` 是台北日期）

| 步驟 | 什麼時候到期 | 判斷指令（印 DUE 才做） |
|---|---|---|
| M1 C4-B 央行初值 | 23 日（含）以後要有上個月的初值；23 日以前要有上上個月的。缺就到期（月初也會繼續補抓，直到拿到；稽核部 MON_C4B_CALENDAR_CHECK 第二節必改） | `python3 -I -B -c "import csv,datetime as D; t=D.date.fromisoformat('<今天>'); k=1 if t.day>=23 else 2; m=t.year*12+t.month-1-k; need='%04d-%02d'%(m//12,m%12+1); last=max(r['data_month'] for r in csv.DictReader(open('raw/ext_macro_vintage/cbc_m1b_m2_vintage.csv',encoding='utf-8'))); print('DUE' if last<need else 'not due', last, need)"` |
| M2 C4-B 訊號帳 | 今天是本月第 1 或第 2 個市場交易日（依 C4-B 日曆版本檔；2027 年用 agents/c4b/calendar/trading_days_2027_v20261226.txt）。**D-422 ① 前提**：所需央行初值已入表（M1 判斷印 not due），第 1 個市場交易日才跑；還沒入表就等第 2 個市場交易日，第 2 天（＝執行日 x）收盤前一定要跑。原因：初值沒入表時，工具會寫一列「未完成」，而不是不寫帳。工具遇到已有、且與重算相同的終局列不會重寫（c4b_signal.py 第 722 行）。首次：初值入庫且稽核部 --dry 核過後，2027-01-04 | `python3 -I -B -c "import sys; sys.path.insert(0,'agents/c4b/tools'); import c4b_signal as S; c=S.load_calendar('agents/c4b/calendar/trading_days_2027_v20261226.txt'); t='<今天>'; ds=[d for d in c if d[:7]==t[:7]]; print('DAY1' if t[:4]=='2027' and t==ds[0] else 'DAY2' if t[:4]=='2027' and t==ds[1] else 'not due')"`；印 DAY1 時再看 M1 判斷：not due（已入表）才跑，DUE（未入表）就等明天；印 DAY2 一定跑 |
| M2b 次一交易日補記 | 今天晚於某個執行日 x（每月第 2 個市場交易日，自 2027-01-05 起），而補記檔裡該 x 還沒有最終結論（確認未停牌或疑似停牌）；從最早的 x 開始（首次 2027-01-06；漏跑一天也會持續到期） | `python3 -I -B agents/c4b/halt_followup/halt_followup.py --due <今天>`（印 DUE <x> 才做） |
| M3 S158 營收版本 | 今天是換股**執行日**（訊號日的下一個交易日；訊號日照 A10 與期限例外表，和每月換股例行同一套判斷）。例：2027-01 訊號日 01-12、執行日 01-13 | 和第 5、6 步判斷訊號日的方法相同；status 的「本月執行日」等於今天就是到期 |

- 2028 年起的 M2 日曆，要在 2027-12 證交所公告次年休市日後，用同樣的方法另存新版本檔，並送稽核部。
- 注意：2027-12-31 是補假、市場休市，2027 年最後一個交易日是 12-30。

**步驟**

| 步驟 | 指令 | 輸出 | 誰做 | 失敗時 |
|---|---|---|---|---|
| M1 C4-B 央行初值 | `cd raw/ext_macro_vintage && python3 -I -B scripts/monthly_snapshot.py`（D-060 核准、雜湊 18efb373551f；會連央行 www.cbc.gov.tw 與國發會 ws.ndc.gov.tw，兩個都在程式的主機白名單上，D-420 ①；可先加 --dry 看會抓哪些網址） | 追加 cbc_m1b_m2_vintage.csv 一列（只追加）與 cbc/snapshots/<抓取日>/；程式會自動跑 build_cbc_table.py --verify。回報寫央行實際公布日與取得時間 | 資料組 | 結束碼 1：解析錯誤、不寫表，回報總監與稽核部。2：有項目沒拿到（多半是還沒公布），隔天例行再判斷、再跑。3：被擋，當天停，回報主機名。不換 UA、不重試、不繞過 |
| M2 C4-B 訊號帳 | ① 先產生當天的 0050 停牌日檔（D-421 ③、D-422 ②、**D-423：不開新來源**）：`python3 -I -B agents/c4b/calendar/make_halt_days.py --date <今天> --source "上游轉存的證交所日成交（倉庫 HEAD <前 12 碼>）；未查暫停交易公告" --queried "<查詢時間，台北>" --result "截至寫帳時無停牌公告依據（未查公告），不代表確認未停牌；最近交易日 <日期> 0050 有成交；執行日 <x> 於次一交易日以日成交補記" [--halt YYYY-MM-DD ...]`。程式固定加註「未查暫停交易公告，不代表確認未停牌；若已從任何管道得知停牌，仍須列入」。**若已從任何管道得知 x 有停牌公告，仍要用 --halt 列入，不得寫成無依據。**寫出 agents/c4b/calendar/halt_days_0050_v<今天 YYYYMMDD>.txt 與 .sha256（不改舊檔）。② 寫帳（指令不變）：`python3 -I -B agents/c4b/tools/c4b_health.py -- --through <本月 YYYY-MM> --calendar agents/c4b/calendar/trading_days_2027_v20261226.txt --halt-days agents/c4b/calendar/halt_days_0050_v<今天 YYYYMMDD>.txt --t3 fixed --as-of <今天 YYYY-MM-DD>` | 追加 agents/c4b/forward/SIGNAL_LEDGER.csv 與健康檔；**停牌檔和訊號帳同一次提交**，收盤前推送 | 資料組 | 寫不出來就回報總監與稽核部；收盤前沒推送就記「未完成」（PREREG 12.3）。央行已公布但我們沒拿到初值，不得寫成「央行未公布」（R-06）。第 1 天寫成「已定」後才得知 x 停牌，再跑也不會補記，要照 4.3 另立揭露紀錄 |
| M2b 次一交易日補記（D-423） | `python3 -I -B agents/c4b/halt_followup/halt_followup.py --repo <tsd> --x <執行日> --check-date <今天>`（在第 1 步日 K 更新完之後跑；<tsd> 用第 1 步更新過的那份） | 追加 agents/c4b/halt_followup/HALT_FOLLOWUP.csv 一列與 .sha256（forward 以外；只追加；只寫是／否與 0050 那一列原文的 sha256，不寫價格、成交量或報酬；不改訊號帳），當天提交推送 | 資料組 | 結束碼 0＝確認未停牌；10＝疑似停牌（其他股票有資料、0050 沒有列）→ 當天報總監與稽核部，並另立揭露紀錄；3＝資料未到（上市列不足 500，或本機日 K 倉庫還沒有那天的檔；只有上櫃先到也算資料未到）→ 次日例行再查，直到有資料；**4＝同一執行日連續 3 次補記都是資料未到 → 示警：當天報總監與稽核部（D-424 ③；只是示警，不改判法，次日照常再查）**；1＝輸入錯（含 x 不是該月第 2 個交易日、補記檔與 .sha256 不符）。0050 有列但成交量為 0 或空白也判疑似停牌（結束碼 10） |
| M3 S158 營收版本 | 照 agents/s158_monitor 的 RUNBOOK 跑 build_revenue.py | revenue_versions.tsv 追加一列（只增不改、不准跳月） | 資料組 | 回報；該月記缺 |

- 完成欄（第五節）每天加寫「M1／M2／M3：到期與否、做／沒做＋結束碼」。
- 沒抓到初值時，回報要寫明是「央行未公布」還是「已公布但我們沒拿到」，兩者處理不同（C4-B PREREG R-06）。
