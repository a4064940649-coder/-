# 網站狀態

- `holdings_after_2026-11.csv`：2026-11 換股（11/12 開盤）後的策略持股（100 萬比例縮放的回測持股＋新買 1802），0050 共 5,965 股、其中底倉 1,995 股。
- `cash_after_2026-11.txt`：同一時點的策略現金 **12,126 元**（2026-11-16 稽核更正：原本寫「現金約 0」是錯的）。
  - 原因：換股後持股是用訊號日收盤估的，沒有照成交日開盤重算；賣出股開盤都比收盤高，賣出實得較多，照上面的股數會剩約 12,126 元現金（研究中心嚴成本）。
  - 照 11/12 開盤重算，1802 應為 882 股（計 0.3% 滑價為 880 股）、0050 應為 6,067 股；**上線起點沿用已發布的股數（1802 862 股、0050 5,965 股），不改**，差額以現金記在這個檔。
  - `build_site_data.py` 會自動讀同月份的 `cash_after_YYYY-MM.txt`（和 `holdings_after_YYYY-MM.csv` 放同一個資料夾），計入 live.json 的策略淨值（起點和每日都加上現金）。
  - 出處：`research/tw_stock_selection/agents/audit_live_2026-11/AUDIT_REPORT.md` 問題 3、audit.json 的 `cash_left_implied_by_state`。
- **2026-11-19 起每月換股改用 `xq_scripts/site/monthly_rebalance.py`（見下面「每月換股流程」「跨月銜接」）**；它會自己算目前持股、現金（含期間現金股利）與底倉股數再呼叫 make_list.py，不用手打下面這一行。
- `segments.csv`：段落表（月份,生效日,持股檔,現金檔,底倉股數,備註），一列＝一次換股後的持股檔＋現金檔，生效日＝執行日（開盤換股）。`monthly_rebalance.py settle` 每月加一列；目前只有 2026-11（底倉 1,995 股）。
- 下次（2026-12）產生名單（舊的手動寫法，留作對照；`--cash` 要改成「12,126＋期間領到的現金股利」）：
  `python3 -I -B research/tw_stock_selection/agents/s18_live_list/live_surge/make_list.py list --month 2026-12 --holdings xq_scripts/site/state/holdings_after_2026-11.csv --cash 12126 --base-shares 1995 --repo research/tw_stock_selection/raw/jb7k6295r7-bot_tw-stock-data --repo <暫存>/tsd --out-prefix research/tw_stock_selection/agents/s18_live_list/lists/2026-12_strategy`
  （2026-11-16 起 make_list.py 預設開啟除權息參考價修正，輸出 meta.exright 會標明；TWT49U 封存 `research/tw_stock_selection/raw/twt49u/` 要每月補，見該資料夾 README。2026-11-17 起另預設開啟 `--deadline-fix`：換股日套用營收期限例外表 `research/tw_stock_selection/raw/rev_deadline_exceptions/`（每年依金管會公告更新），輸出 meta.deadline 標明。）
  然後**照成交日開盤的實際價格**算換股後持股（照輸出的賣出／續抱／買進與股數），存成 `holdings_after_2026-12.csv`，剩下的現金存成 `cash_after_2026-12.txt`（沒有現金也寫 0）。
- 回測淨值與逐年（profit.json）：`python3 -I -B xq_scripts/site/make_profit.py`（2026-11-17 起預設讀 `xq_scripts/site/navs_official.csv.gz`＝正式數字；**2026-11-21 起正式數字＝除權息＋期限修正＋0050 官方含息序列＋減資復牌修正（48.86%；改版前 48.76%）**，由 `research/tw_stock_selection/agents/official_nav/run_official.py` 產生，改版前的檔案備份在 `agents/official_nav/archive_2026-11-21_pre_v2/`、舊程式是 `run_official_v1_pre_reduce.py`；0050 來源 2026-11-21 起預設是 `research/tw_stock_selection/raw/e50_tr_official/etf_0050_tr.csv`；只修除權息的 `navs_exright.csv.gz`（exright_engine_fix/run_engine.py 1）與修正前的 s19 navs.csv.gz 保留，可當第一個參數給；XQ版用統一後換股日；0050 用官方含息序列的精確值，不用 navs 的四捨五入欄；每月出名單前（以及官方日 K 倉庫更新後）先重產兩份封存（2026-11-30 起安全版；先照 `research/tw_stock_selection/agents/eng_dryrun_2026-12/checklist_1211_1214.txt` S3-1 把 tsd 事件檔 blob 抓齊）：① 先產生到暫存比對：`python3 -I -B research/tw_stock_selection/agents/eng_v2_candidate_and_site/build_raw_archives.py --out-dir <暫存>/raw_new --tsd <暫存>/tsd --tail-only`；② 看到「比對通過」、結束碼 0 才覆蓋：同一指令再加 `--install`（比對通過才以原子 rename 覆蓋 `raw/twse_reduce`、`raw/e50_tr_official`）。結束碼 2＝本機缺事件檔／日 K 內容（什麼都沒寫，先補抓）；4＝新產出列數變少、歷史列被改或插在歷史中間（不覆蓋，看 `<暫存>/raw_new/compare_vs_official.json`）。`--tail-only`＝正式封存沒有、日期早於回測起點 2015-07-01 的新列不寫入（其餘插在歷史中間的列照樣結束碼 4）（2015-01～04 四個先前讀不到的減資事件補抓後會多 4 列，在回測起點前；要不要收進正式封存由總監另外決定，決定前一律加 --tail-only）。`--check` 只比對、不寫正式檔，必須給 `--out-dir`，結果寫 `<out-dir>/archives_check_vs_audit.json`（和 11/21 稽核檔只比重疊期間），不是換股日必跑項目（名單產生器 2026-11-21 起預設開減資復牌修正，會讀 `raw/twse_reduce/`）；週標籤＝當週最後一個交易日）。
- 網站資料：`python3 -I -B xq_scripts/site/build_site_data.py <月份 csv> <策略持股 csv> <月份 json> xq_scripts/site/profit.json <今天> <下次訊號日> <下次執行日> xq_scripts/site/data [<官方日K倉庫> <換股後持股 csv 或段落表 segments.csv> <上線起始日，給段落表時寫 ->]`（後三個參數讓 holdings 加股數、起始價與 0050 一列，並產生 live.json；持股表「本月以來%」＝最新收盤 ÷ 起始價 − 1，換股清單 actions 的欄位叫「訊號日以來%」＝對訊號日收盤）
  - 選用的第 12 個參數＝`make_list.py` 的位置、第 13 個參數＝TWT49U 封存資料夾（預設 `research/tw_stock_selection/raw/twt49u/twse-exright`）。
  - 2026-11 這一版實際用的指令（2026-11-18 重產）：
    `python3 -I -B xq_scripts/site/build_site_data.py research/tw_stock_selection/agents/s18_live_list/lists/2026-11_exright.csv research/tw_stock_selection/agents/s18_live_list/lists/2026-11_backtest_holdings_exright.csv research/tw_stock_selection/agents/s18_live_list/lists/2026-11_exright.json xq_scripts/site/profit.json 2026-11-18 2026-12-11 2026-12-14 xq_scripts/site/data <暫存>/tsd xq_scripts/site/state/holdings_after_2026-11.csv 2026-11-12`
- **live.json 含息總報酬口徑（2026-11-18 起；`xq_scripts/site/live_tr.py`，S69 前瞻驗證計畫的要求）**：
  - 以前 live.json 只用官方日 K 收盤（未含除息調整），跨除息日後策略與 0050 的比較會失真。現在策略帳戶與 0050 對照帳戶用同一段程式（`live_tr.simulate`）：
    - 起始日**之後**遇到持股的除息日：現金股利（息值 × 股數）加進帳戶現金，**留在現金、不再投入**。起始日當天除權息的不算（開盤價已是除權息後）。
    - 除權、權息、ETF 分割、面額變更、減資：股數 × 調整倍數（＝前收 ÷ 參考價；分割取整數倍）。
      權息合併、現金增資除權、退還股款的減資，官方表沒有把現金和股數分開，一律用股數調整（等同那筆現金在事件日以參考價再投入），事件紀錄標「近似」，不猜拆分比例。
  - **除權息資料來源**：官方日 K 倉庫的日期軸事件檔 `data/universe/exright`（上市除權息，每日一檔、有事件才有檔）、`etfsplit`、`parvalue`、`reduce`（上櫃是 `otcexright`、`otcparvalue`、`otcreduce`），讀 git HEAD；
    倉庫沒有那一天的除權息檔才用研究中心 TWT49U 封存 `research/tw_stock_selection/raw/twt49u/`（目前只到 2026-10-29）。2026-11-18 重產時倉庫的除權息檔到 **2026-11-18**。
  - **資料不足時不猜**：live、holdings、status 的 meta 都有三列——「除權息資料涵蓋」（`covered_through`＝最後一個有事件檔的日子）、「期間除權息事件」（`n_events`、`n_events_0050`）、
    「除權息警告」（`warning`＝true／false）。除權息資料最後一天早於最新股價日時，警告寫「上市除權息資料只涵蓋到 X，之後（到 Y）未調整」，程式同時在 stderr 印出；
    另外列出「漲跌價差＝0 但收盤有變、又不在除權息資料」的可疑格子（只提示、不調整）。看到警告要先更新官方日 K 倉庫（或補 TWT49U 封存）再重產。
    注意：沒有事件的日子倉庫不會有檔，所以倉庫若停在一個剛好沒有事件的日子，警告可能是多報；不會少報。
  - **持股表（holdings）遇到除權息時**：現金股利的錢放在「現金」列（成本金額＝起始現金、最新市值＝起始現金＋已領股利），損益記在該股那一列
    （該股 損益金額＝最新市值 − 成本金額＋已領現金股利，損益% 同口徑；現金列損益記 0），所以「各列損益加總＝累計損益」「個股＋0050＋現金＝合計＝live 最後一天」照舊逐元檢查。
    除權／分割後「股數」欄是調整後股數（成本仍用起始股數 × 起始價）。該股「備註」與合計列「備註」會寫出事件。
  - **沒有事件時數字和舊算法逐元相同**：2026-11-12～11-17 持股（3311、4938、2480、1802、0050）沒有任何除權息事件，2026-11-18 重產後 8 個資料檔的 rows 和改版前逐位相同，只有 meta 變。
  - **測試**：`python3 -I -B xq_scripts/site/test_live_tr.py <官方日K倉庫>`（歷史假想：只持有 0050，起始日設在除息日前一個交易日／分割前；含息後帳戶報酬對 `data/adj/0050.csv` 還原因子算的含息還原報酬）。
    改 `live_tr.py` 之後要跑，全部通過才重產資料。2026-11-18 的結果存在 `research/tw_stock_selection/agents/r69_replicate_s69/live_tr_test.json`。
  - **已知限制（要產品擁有者決定）**：現金股利留在現金、不再投入（2026-11-18 任務指定的做法）。
    - 策略帳戶：現金在下次換股會重新配置——**每月做 `holdings_after_YYYY-MM.csv`／`cash_after_YYYY-MM.txt` 時要把期間領到的現金股利算進去**（金額見 holdings 現金列備註的「持股檔口徑」）。
    - 0050 對照帳戶：股利會一直閒置，長期比「含息還原（股利再投入）」的 0050 低，等於讓策略相對 0050 佔便宜。
      歷史試算（`test_live_tr.py` 的 E 項）：2015-07-01～2026-10-22 只買 0050，現金留著期末 6.77 倍、含息還原 8.78 倍，**每年約少 2.8 個百分點**（期末現金占 9%）。
      `build_site_data.py` 開頭的 `BENCH_REINVEST`（預設 False）改成 True 就是「除息日收盤買回 0050」（測試 A'、C''：和含息還原報酬差 < 0.05 個百分點）。
      0050 下次除息（約 2027-01）之前兩種做法數字相同；**在那之前、最晚 S69 第 1 次檢視（2027-10）之前要決定**，改了在這裡註記變更日。
    - 驗收「含息後帳戶報酬＝含息還原報酬，差 < 0.05 個百分點」：現金留著的做法只在短窗、除息後漲跌不大時成立（差的理論值＝股利 ÷ 期初總值 ×（1 − 期末收盤 ÷ 參考價），
      扣掉這項後殘差 < 0.001 個百分點）；例如 2026-01-22 除息後 5 天漲 4%，差是 −0.057 個百分點。
  - **不連網的環境**：官方日 K 倉庫是 blob:none 的部分複製，`git show` 讀本機沒有的檔會向 GitHub 抓。除權息事件檔抓不到時 `live_tr.load_events` 會記在 `unreadable`、
    「除權息警告」會寫「有 N 個除權息事件檔讀不到內容」，不會當成沒有事件。要保證不連網：先設 `GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=protocol.allow GIT_CONFIG_VALUE_0=never`。
  - 多個月份的持股檔怎麼接：2026-11-19 已做，見下面「跨月銜接」（第 10 個參數給段落表 `segments.csv`）。只給一份持股檔＋上線起始日的舊用法照舊可用，數字逐位相同。
- **持股頁完整交易資訊（2026-11-18 起；後三個參數有給時才有）**：
  - **帳戶口徑**：策略模擬帳戶，起始日（2026-11-12）開盤＝100 萬元。持股檔股數在那天開盤連現金是 917,733 元，不是剛好 100 萬（live.json 一直把它正規化成 100 萬）。
    所以金額欄一律＝持股檔股數 × 換算倍數（100 萬 ÷ 917,733.4＝1.089641）× 價格；「股數」欄仍是持股檔原始股數，「帳戶股數」＝股數 × 換算倍數（四捨五入到整數股，只供閱讀）。百分比不受影響。
  - **holdings 新欄位**：列別（個股／0050／現金／合計）、帳戶股數、成本金額（× 起始價）、最新市值（× 最新收盤）、損益金額、損益%、占總資產%、
    季線價位、距季線%、試算名次、試算基準日、目前狀態、出場條件、本月交易、備註。另加「現金」「合計」兩列（代號欄就寫「現金」「合計」）。
    - 逐列金額四捨五入到元並調整到加總剛好等於合計列；合計列最新市值必須等於 live.json 最後一天的策略淨值，個股＋0050＋現金＝合計、各列損益加總＝累計損益，**不一致就報錯、不寫檔**。
    - 季線價位、距季線%、試算名次、目前狀態：直接呼叫名單產生器 `make_list.py` 的 `compute()`／`held_status()`（策略 E0 的還原收盤口徑，和前 20 名表的「距季線%」同一段程式）。
      程式先在訊號日重算一次、和名單的前 20 名與距季線逐檔比對（不同就報錯），再把日期換成最新一天。季線價位＝最新收盤 ÷（1＋距季線）。
    - 名次＝訊號日名次（月內不變）；試算名次＝同一份營收分數（名單的截止版），只把股價、季線、股池換成最新一天重排，季線下的股票不列入排名（空值）。下次訊號日會改用新月份營收。
    - 目前狀態＝試算「若今天就是訊號日會不會被賣」：續抱／會賣：跌破季線／會賣：跌出前 20 名／會賣：其他原因。**只是試算**；出場只在換股訊號日收盤檢查，平常跌破不賣。
    - 0050 列：底倉＋閒置資金，出場條件寫「不適用」；本月買賣股數取自名單 json 的 plan.e50（以訊號日收盤估算）。
  - **status 新欄位**：帳戶起始日、起始資金、目前總資產、累計損益金額、累計損益%、個股檔數、個股市值合計、0050市值、現金、同期只買0050總資產、同期只買0050損益%、
    領先0050_個百分點、下次換股檢查日、下次換股執行日、下次檢查條件、試算基準日、試算會賣檔數、試算說明、帳戶換算倍數、持股檔起始日開盤總值。
  - **actions 新欄位**：股數（賣出＝名單的持有股數；續抱、買進＝持股檔股數）、帳戶股數、成交日、成交價（執行日官方日 K 開盤價）、金額（100 萬帳戶口徑，未扣費用）、備註。
    續抱沒有買賣，成交日、成交價、金額是空值。賣出各檔的買進成本與已實現損益：資料不足（state 與 lists 都沒有），沒有填。
  - 需要 numpy／pandas 與研究中心的資料（`make_list.py` 內建路徑：raw 日 K 封存、月營收檔、TWT49U 封存）；`make_list.py` 的位置可用第 12 個參數指定。
  - **頁面（`index.html`，2026-11-18 本機已改、尚未上傳發布）**：欄位仍是寫死的（表頭與 `fillTable` 欄位清單），資料加新欄位要一起改頁面。目前頁面有：
    - 「帳戶總覽」（標題下方，讀 status）：目前總資產、累計損益金額與%、起始資金、個股市值、0050 市值、現金、同期只買 0050、領先／落後幾個百分點、資料日期。
    - 「策略目前持股」：代號、名稱、狀態、帳戶股數、買進價（起始價）、最新收盤、成本金額、最新市值、損益金額、損益%、占總資產%；現金列灰字、合計列加粗（看「列別」，沒有這欄時用代號判斷）。
    - 「換股點位」：開頭是 status 的下次換股檢查日／執行日、下次檢查條件、試算說明；每檔個股與 0050 各一張卡（季線價位、最新收盤、距季線%、訊號日名次 → 試算名次、目前狀態、出場條件、本月交易、備註）。
    - 「本月換股清單」加帳戶股數、成交日、成交價、金額、備註（空值顯示「—」）。
    - 「每檔持股貢獻」（calc `contrib`）改成 損益金額 ÷ 合計列成本金額（起始資金），排除現金／合計列，加總＝累計損益%；舊資料沒有損益金額時退回舊算法。
    - 缺欄位、舊資料或資料集載入失敗時顯示「—」，頁面其他部分照常。在新頁面上傳之前，線上舊頁面配新 holdings 會多出「現金」「合計」兩列、大部分欄是「—」。
- 網站：https://claude.ai/artifact/BB8g52evYQx8gSKGXyECnk（資料集 status、actions、holdings、top20、nav、yearly、live、risk；2026-11-19 的新頁面另需 trades＝`data/trades.json`，要在網站資料庫新增 `datasets/trades`；上傳新檔後更新 datasets/<id> 的 source.url 與 updated；2026-11-21 的新頁面另需 thermo＝`data/thermo.json`（環境溫度計，`make_thermo.py <輸出> <官方日K倉庫>` 產生，每天重產）、rules＝`data/rules.json`（照做須知 7 條，`agents/eng_v2_candidate_and_site/make_rules.py` 由 README 第 32.1 節產生），要在網站資料庫新增 `datasets/thermo`、`datasets/rules`；頁面在「風險提示」後面多「照做須知」「環境溫度計」兩個區塊，資料集不存在時只顯示「尚無資料」）

## 2026-11-16 產品擁有者的選擇
- 目前沒有持股，選 **A：不在月中進場，等 2026-12-11 收盤後的名單，2026-12-14 開盤照名單買進**（從空手開始）。
- 網站的「策略持股」仍是 100 萬比例的策略持股（用來追蹤策略本身），不是他的實際持股。
- 策略提案已放進趨勢雷達 repo（a4064940649-coder/trend-radar）分支 proposal/revenue-surge-strategy 的
  trade-force-radar/docs/策略提案_月營收驚奇SURGE/，給那邊的總監審；未改那邊的程式。
- 研究中心的每日研究照常進行。

## 實際下單方式與逐筆對帳（2026-11-16，S37 執行研究）
- 換股日隔天 08:30～09:00 送**整股 ROD 限價單**參加 09:00 開盤集合競價（＝回測成交價）。
- 買進限價掛「**漲停價下一檔**」；賣出掛「**跌停價上一檔**」。集合競價是單一價格成交，掛寬不會成交更差。
- 開盤漲停買不到：**當天放棄，09:00 開盤沒成交就立刻刪單**（ROD 單會繼續掛著，盤中打開時會在高價成交，那不是回測的做法），不追、不補（10 年約 4 次）。開盤跌停賣不掉：同樣**立刻刪單**，隔天開盤再掛。（S37 已獨立複製確認）
- 零股不參加整股開盤集合競價，盡量用整股；零股另記一列。
- 每筆記在 state/fill_log_template.csv 的格式（45 欄；產品擁有者帳戶用 13 欄）。每月成績單照 agents/trading/fill_cost/SCORECARD_SPEC.md。任何一個月或幾個月的平均，都不直接拿來調整回測預期；要改須另立題目、由總監記決策列（D-447）。參考：每邊成本每多 0.1%，每年約少 0.9 個百分點。
- 資金 3,000 萬以上要分日下單，回測不能直接套用。

## 跨月銜接（2026-11-19；`ledger.py`、`live_tr.simulate(switches=…)`、`build_site_data.py`）
- **做法**：`build_site_data.py` 第 10 個參數給段落表 `state/segments.csv`（第 11 個參數寫 `-`）。每一段＝一次換股後的 `holdings_after_<月>.csv`＋`cash_after_<月>.txt`，生效日＝執行日。
  live.json 逐段接成一條連續淨值：每段期間含息（沿用 `live_tr.py`）；換股日**先把當天的除權息事件套到舊持股**（除息日開盤才賣仍領得到股利），再在**開盤**把舊持股換成新持股，當天收盤用新持股算。
- **帳戶口徑（選「倍數帳戶」，不是另開一個整數股實帳戶）**：帳本用持股檔口徑（持股檔股數＋現金檔現金），網站金額＝持股檔口徑 × 換算倍數（100 萬 ÷ 第一段起始日開盤總值，2026-11 起算是 1.089641），**各月份同一個倍數、不重新正規化**。
  理由：① 已發布的 2026-11 數字（持股檔 917,733 元 → 100 萬）不用改，只有一段時 8 個資料檔 rows 逐位相同；② 每個月的持股檔是由上一份持股檔＋現金照開盤價換股算出來的整數股帳戶，本身就會平衡，
  乘固定倍數後淨值自然連續、合計列＝live 最後一筆；③ 若改成 100 萬整數股實帳戶，要重做 2026-11 的股數，和已發布的持股表對不上。代價：「帳戶股數」不是整數股（四捨五入顯示，金額用未四捨五入的股數算），照舊。
- **成交價與成本口徑（和現行一致）**：
  - 成交價＝執行日官方日 K 開盤價。actions／trades 的「金額」＝股數 × 換算倍數 × 開盤價，**未含費用**（和 2026-11 那版相同）。
  - 交易成本＝**研究中心嚴成本**（`make_list.plan()`：成交價 ±（半個跳動點＋每邊 0.3% 滑價）；手續費 0.1425% × 0.28、最低 20 元；證交稅個股 0.3%、0050 0.1%；0050 只算半個跳動點、不加 0.3%），
    在 `monthly_rebalance.py settle` 產生持股檔與現金檔時就扣掉了（和 `cash_after_2026-11.txt` 的 12,126 元同口徑）。帳本不另外算費用，只量「換股前開盤總值 − 換股後開盤總值」當這次的交易成本；
    這個差 < 0 或超過總值 3% 就報錯不寫檔（代表持股檔／現金檔有問題）。帳戶起始那一次（2026-11-12）不計費用（起始日開盤＝100 萬是換股後的狀態）。
  - 賣出的**買進成本**＝每股平均成本（移動平均）：帳戶起始持股用起始日開盤價，之後買的用買進那次執行日開盤價，未含費用；期間除權／分割後按新股數攤算。**已實現損益**＝賣出金額 − 賣出股數 × 平均成本（未含費用）。
- **現金股利規則**：持有期間領到的現金股利留在現金（`live_tr.py`）；**下一次換股時全部算進可用現金**——`monthly_rebalance.py` 給 make_list 的 `--cash`＝上一份現金檔＋這一段領到的現金股利（plan 用到訊號日為止、settle 用到執行日為止，含執行日當天除息的），
  換股後剩下的全部現金寫進新的 `cash_after_<月>.txt`。所以**現金檔永遠是「換股後的全部現金」，已經含之前領到的股利，不要再另外加一次**。帳本在換股那一刻把這一段的股利記成已實現（trades.json 的「現金股利」列）；
  最近一次換股之後領到的記在持股表各股的損益、錢在現金列（同 2026-11-18 的寫法）。除權／分割調整股數後可能出現不足 1 股的畸零股，模擬帳戶照留（實際帳戶會折現金）；0050 分割時底倉股數跟著同比例調整。
- **恆等式（程式逐元檢查，不過就報錯不寫檔）**：個股＋0050＋現金＝合計列最新市值＝live 最後一筆＝status 目前總資產；
  累計損益＝已實現（歷次賣出價差＋換股以前領到的現金股利 − 交易成本）＋目前持股損益；trades.json 已實現損益欄加總＝持股表「已實現」列＝status 累計已實現損益。
- **資料檔的變化**：
  - `trades.json`（新，一律產生，頁面還沒接）：換股序 0＝帳戶起始持股；之後每次換股列出賣出、買進（含 0050）、一列「現金股利」（有領才有）、一列「交易成本」。
    欄位：換股序、月份、成交日、動作（起始／賣出／買進／現金股利／交易成本）、代號、名稱、類別、股數、帳戶股數、成交價、金額、買進成本、成本金額、已實現損益、已實現損益%、持有起日、期間現金股利、備註。
  - `actions.json`（最近一次換股；**兩段以上或名單還沒結算時**多 5 欄）：買進成本、成本金額、已實現損益、已實現損益%、持有起日（賣出列才有值）。賣出／買進的股數改成實際結算的股數（不是名單以訊號日收盤估的）。
    動作多一種「未買進」（名單上有但沒買：已滿 10 檔、金額不到目標一半、開盤漲停）；名單要賣但開盤跌停沒賣掉的改列「續抱」並在備註寫順延。0050 的買賣不放進這張表（頁面的下單試算只認個股），寫在 meta「本次換股摘要」、持股表 0050 列與 trades.json。
  - `holdings.json`（兩段以上）：多一列「已實現」（代號、列別都寫「已實現」；只有損益金額、損益%，沒有市值與成本）；「起始價」變成每股平均成本；「本月以來%」的基準是最近一次換股日的開盤價，「損益%」的基準是平均成本；
    現金列成本金額＝最近一次換股後的現金。個股＋0050 成本＋現金成本＝起始資金＋已實現；合計列成本金額仍是起始資金 100 萬。
  - `status.json`（兩段以上）多：換股次數、最近換股日、累計已實現損益、累計已實現價差、換股前已領現金股利、累計交易成本、目前持股損益、本月以來損益金額。
  - **名單還沒結算時**（訊號日晚上跑完 plan 到執行日 settle 之前；判斷＝段落表最後一段的生效日 ≤ 名單訊號日）：actions 是「預計」（成交日＝預計執行日、成交價與金額是空的、備註寫以訊號日收盤估的金額），
    holdings 仍是換股前的持股，「狀態」＝續抱／**將賣出**，要買的還不在表上；status 多「名單狀態＝預計」「名單說明」，「下次換股檢查日／執行日」這時是名單自己的訊號日／執行日。
    訊號日晚上的名單 json 還沒有執行日，程式用「下一個平日」預估（只扣週末、不扣國定假日，文字會標「預估」）；settle 之後以持股檔的生效日為準。
  - 只有一段時（現在的 2026-11）：8 個資料檔的 rows 和改版前逐位相同（2026-11-19 重產確認；舊用法與段落表單列兩種給法都一樣），只多一個 trades.json、meta 變長。
- **測試**：`python3 -I -B xq_scripts/site/test_live_tr.py <官方日K倉庫>` 多了 F（換股日換成一模一樣的持股與現金＝和不換股逐位相同，平常日與除息日各一次）、G（除息日開盤全部換成現金，舊持股領得到當天股利）。

## 每月換股流程（2026-11-19；`monthly_rebalance.py`，只產生檔案、不下單）
- **訊號日（2026-12-11）收盤後，建議台北 22 點後**（先把官方日 K 倉庫更新到 12/11；TWT49U 封存有新月份就補）：
  **當晚以 `research/tw_stock_selection/agents/eng_dryrun_2026-12/checklist_1211_1214.txt` 為準**（步驟順序、封存要在出名單前補完、營收截止字串都照它；本段只是摘要）。
  0. 先跑兩個檢查（都只讀、不改檔）：
     - 月營收到齊：`python3 -I -B research/tw_stock_selection/agents/eng_audit_fixes_2026-11/check_revenue_ready.py --month 2026-11 --tsd <官方日K倉庫> --cutoff 2026-12-11T22:00:00Z --holdings xq_scripts/site/state/holdings_after_2026-11.csv`（注意 `--month` 是**營收月份**，12 月名單用 2026-11）。印出【可以出名單】才往下做；【還不能】先更新倉庫。**2026-11-21 起先跑總檢查**：`python3 -I -B research/tw_stock_selection/agents/eng_official_second_source/rebalance_readiness.py --signal-date 2026-12-11 --tsd <官方日K倉庫> --holdings xq_scripts/site/state/holdings_after_2026-11.csv --rev-cutoff 2026-12-11T22:00:00Z`（一次看日 K、兩來源營收、除權息、減資、每日回測檢查；會向官方公開資料站各請求 1 次）。GitHub 倉庫沒有當月營收、但總檢查說官方快照可用時走官方備援：`official_to_repo.py 2026-11 <新資料夾>` 後，`monthly_rebalance.py plan／settle` 都加 `--extra-repo <新資料夾>`（要先套用 `eng_official_second_source/diffs/monthly_rebalance_extra_repo.diff`）。兩個來源都沒有才走人工備援（同資料夾 `manual_revenue_to_repo.py`，做法見 `plan.json` 第 3 項）。
     - 除權息封存涵蓋：名單輸出的 meta.exright.days_after_twt49u_in_window 應該是空的；不是空的就先補 TWT49U 月檔（`convert_exright.py build`，見 `plan.json` 第 1 項）。
  1. `python3 -I -B xq_scripts/site/monthly_rebalance.py plan --month 2026-12 --tsd <暫存>/tsd --rev-cutoff 2026-12-11T22:00:00Z`
     - 跑 make_list.py 兩次：空倉 100 萬版 `lists/2026-12.{csv,json,md}`、策略帳戶版 `lists/2026-12_strategy.{csv,json,md}`（持股＝帳戶到訊號日的持股，現金含期間股利，底倉取段落表）。
     - 產生預計下單清單 `state/orders/orders_2026-12_strategy.csv`、`orders_2026-12_new1m.csv`、`orders_2026-12.md`：先賣後買；每檔股數（整張＋零股）、以訊號日收盤估的約略金額、
       掛單價（買＝漲停價下一檔、賣＝跌停價上一檔，整股 ROD 限價，08:30～09:00 送出）、開盤沒成交立刻刪單。漲跌停價以訊號日收盤當參考價估（執行日除權息時以交易所公告為準）。
       這兩份都是策略模擬帳戶的，不是產品擁有者的；他的下單表另由 owner_orders.py 產生（見下）。
     - 處置股提醒（2026-12-08 加；只提醒、不改名單）：`python3 -I -B xq_scripts/site/disposal_alert.py --exec-date 2026-12-14 --list xq_scripts/site/state/orders/orders_2026-12_strategy.csv --list xq_scripts/site/state/orders/orders_2026-12_new1m.csv --holdings xq_scripts/site/state/holdings_after_2026-11.csv`：印出名單每檔執行日是否在處置期間（起訖、撮合間隔與預收款券只依公告文字，沒有寫「需查證」）與會賣出的處置中持股，寫 `state/orders/disposal_alert_2026-12-14.json`；資料＝每日流程的 screener `warnings_hist.csv.gz`，開頭會寫涵蓋到哪天的公告，沒涵蓋到執行日前一交易日就照提示到證交所／櫃買公告確認。測試：`python3 -I -B xq_scripts/site/test_disposal_alert.py`。
  2. 網站資料（名單是「預計」）：
     `python3 -I -B xq_scripts/site/build_site_data.py <lists>/2026-12.csv <lists>/2026-12_strategy.csv <lists>/2026-12_strategy.json xq_scripts/site/profit.json 2026-12-11 2027-01-12 2027-01-13 xq_scripts/site/data <暫存>/tsd xq_scripts/site/state/segments.csv -`
     （2027-01-12／01-13 是 make_list 的預估，只扣週末，請對照行事曆；`<lists>`＝`research/tw_stock_selection/agents/s18_live_list/lists`。）
- **執行日（2026-12-14）收盤後**（官方日 K 倉庫更新到 12/14）：
  - **〔2026-12-28，D-509〕自 2027-01 名單起，那個月的下單表有交出才可以結算。** 先跑 `python3 -I -B research/tw_stock_selection/agents/data_ops/settle_gate.py --month <月份> --exec-date <下單日>`，結束碼 0 才跑下面的 settle；不是 0 就不跑，也不用 `--force`。做法見 agents/data_ops/RUNBOOK_2027-01-12.md 第 14 段。
  1. `python3 -I -B xq_scripts/site/monthly_rebalance.py settle --month 2026-12 --tsd <暫存>/tsd`
     - 用 12/14 實際開盤價重算一次 `make_list.plan()`（＝回測口徑：開盤成交、嚴成本；開盤漲停或沒有開盤價不買、不遞補；開盤跌停或沒有開盤價不賣、仍持有並在輸出標「需人工追蹤」），
       所以結算股數會和訊號日晚上以收盤估的預計下單清單略有不同（網站 actions 的備註會寫出來）。
     - 寫 `state/holdings_after_2026-12.csv`、`state/cash_after_2026-12.txt`、`state/rebalance_2026-12.json`（結算明細：換股前後持股、現金、期間股利、交易成本、沒買進／沒賣出、plan 全文），並在 `segments.csv` 加一列（含新的底倉股數）。
     - 營收截止時點沿用訊號日晚上名單的 `--rev-cutoff`；重算的前 20 名或買進名單和訊號日晚上不同就停下來（確定要用新的加 `--force`）。已結算過不會覆蓋（要重算加 `--force`）。
     - 衛星占比 > 80% 而且現金＋0050 不足、要等比例減碼續抱股的情況，程式只提醒、沒有自動做，要人工改持股檔。
  2. 網站資料（同上一行指令，「今天」改成 2026-12-14；之後每天也是這一行，只改「今天」）。
- **第一次從現金開始**（演練用；正式帳戶已經有 2026-11 的段落，不要用）：plan／settle 加 `--init-total 1000000`。帳戶起點＝第一次換股後的開盤總值（扣掉第一次的交易成本之後當 100 萬），和 2026-11 那版的起點定義相同。
- 其他參數：`--state`（段落表位置）、`--lists-dir`、`--orders-dir`、`--raw`、`--make-list`、`--twt49u-dir`。演練時把這三個資料夾都指到暫存，不要動正式的 state 與 lists。
- **演練（2026-11-19，假想帳戶，不是正式資料）**：2026-10（訊號 10/13、執行 10/14，從現金 100 萬開始）→ 2026-11（訊號 11/11、執行 11/12）→ 算到 11/18。
  結果：live 24 個交易日，逐日用持股檔 × 收盤＋現金獨立重算相同（最大差 0 元）；11/12 換股：前一日收盤 865,803 → 換股前開盤 879,622（隔夜 +13,819）→ 換股後開盤 877,097（交易成本 2,524 元，
  ＝嚴成本公式逐筆重算 2,517.09 元 × 倍數，差 0.00）→ 收盤 858,288；合計列＝live 最後一筆＝795,946 元；已實現 −58,510（價差 −55,986、交易成本 2,524）＋目前持股損益 −145,544＝累計損益 −204,054。
  另做一次「假除權息」演練（暫存的假 TWT49U 封存：期間除息、換股日當天除息、0050 除權）確認股利進可用現金、股數與底倉調整、各恆等式都過。
  **沒演練到的分支**：開盤漲停不買、開盤跌停不賣、等比例減碼（演練期間沒發生；程式有寫，只做過程式碼檢查），第一次遇到請人工核對 `rebalance_<月>.json`。
- **頁面已配合（`index.html`，2026-11-19 本機已改、尚未上傳發布；上傳時要同時在網站資料庫註冊 `datasets/trades`）**：
  - 判斷：**多段**＝status 有「換股次數」≥ 1 或持股表有「已實現」列；**預計**＝status「名單狀態＝預計」（沒有這欄時看 actions：有預計成交日但沒有任何成交價）。單段、已成交時畫面和改版前逐字相同（只多「歷次換股紀錄」區塊與換股清單下方一行「0050 本次買賣」）。
  - 帳戶總覽：status 有欄位才顯示 換股次數、最近換股日、累計已實現損益、目前持股損益、累計交易成本、已領現金股利（讀「換股前已領現金股利」）。費用說明多段時改成「每次換股的交易成本已扣；賣出交易稅與手續費照研究中心嚴成本估計」。
  - 持股表：「已實現」列排在現金與合計之間（彙總列樣式），不出換股點位卡，在「每檔持股貢獻」算一項；狀態「將賣出」用賣出色；多段時表頭「買進價（起始價）」改「平均成本」、多一欄「本月以來 %」，並加一段說明。
  - 換股清單：資料有 買進成本／成本金額／已實現損益／已實現損益%／持有起日 任一欄時加這 5 欄（只有賣出列顯示，其餘「—」）；「未買進」排最下面、灰字；預計時標題加「預計（尚未成交）」標籤並顯示名單狀態／名單說明；
    表格下方一行摘要取 actions（或 holdings）meta「本次換股摘要」，讀不到時改用持股表 0050 列的「本月交易」，都沒有就不顯示。
  - 新區塊「歷次換股紀錄」讀資料集 `trades`（日期＝成交日、動作、代號、名稱、股數＝帳戶股數、成交價、金額、已實現損益、備註；換股序大的在上；超過 30 列收合）。資料集不存在或沒有列時顯示「尚無紀錄」。
  - 還是寫死的地方：「上線後表現（2026-11-12 起）」的標題、圖的起點文字與說明（帳戶起始日不變所以仍正確，但說明裡的「未含除息」是舊文字）。
  - 本機測試：`<暫存>/page_test2/test.js`（單月／演練兩段／預計／假除權息＋缺 trades、缺 meta、舊資料、壞資料，各 1280px 與 400px）。

## 每日例行追加步驟（2026-11-21 起；接在官方日 K 倉庫 tsd 更新之後）
1. 自有資料快照每日更新：`python3 -I -B research/tw_stock_selection/raw/tsd_extra/update_daily.py <tsd>`（日 K、月營收、法人、融資融券、借券、財報等，存進版控；回傳 0＝成功或無新資料，1＝有類別失敗，失敗只記錄、不影響其他例行）。
2. 兩來源比對：**不在 06:49 做（D-536）**，改由另一支排程在交易日台北 09:12 跑 `python3 -I -B agents/data_ops/source_check_late/run_source_check.py --tsd <tsd>`（在 research/tw_stock_selection 下）。它先看今天有沒有主機被擋，再呼叫 daily_source_check.py；結果記到 `agents/audit_daily/source_check_log.csv`。非交易日不跑、不連網。**不要另外手動 curl 官方網站**。
3. 環境溫度計：`python3 -I -B xq_scripts/site/make_thermo.py xq_scripts/site/data/thermo.json <tsd> --check <暫存檔>`，rows 有變就更新網站 datasets/thermo。
4. 每日回測檢查：`python3 -I -B research/tw_stock_selection/agents/audit_daily/daily_check.py <今天>`（基準 48.86／34.46／381／46.42）。
5. 磁碟：`df -h /home/user`；可用空間低於 1GB 時不要派會產生大檔的工作，並在回報第一行提醒。大型資料檔不要反覆改寫後提交（版控每次都多存一份）。
換股日另照 `research/tw_stock_selection/agents/eng_official_second_source/FINDINGS.md`「換股日時程」。

## 股池提醒：KY 股（2026-11-22，S94）
現行名單不會出現 KY 股，是因為營收主檔（tw_revenue.csv）沒有 KY 公司的歷史營收、算不出 SURGE；引擎與 make_list.py **沒有**明文排除 KY 的條件。所以：**不要把營收主檔換成含 KY 的來源（例如 raw/tsd_extra/revenue_raw 或官方彙總表全量）**，否則名單會自動出現 KY，而這個狀態回測沒有採用過。要不要納入 KY 是股池定義的變更，須產品擁有者決定（S94：納入後報酬差在雜訊內、回撤略深、好處集中在單一檔）。官方備援（official_to_repo.py）只補「當月」彙總表，不影響這一點。


## 每日試算「今天若是換股日會買賣什麼」（2026-11-24 起，產品擁有者要求新增；第 12 個資料集 preview）
- 每天在 build_site_data.py 之後跑：
  `python3 -I -B xq_scripts/site/preview_today.py <訊號月份> xq_scripts/site/state/holdings_after_<最近一次換股月>.csv <cash_after 檔內現金> <底倉股數> xq_scripts/site/data/preview.json --repo research/tw_stock_selection/raw/jb7k6295r7-bot_tw-stock-data --repo <tsd>`
  - 〈訊號月份〉＝最新一期「已到齊」月營收的下一個月（11 月營收到齊前都用 2026-11＝10 月營收；12/11 之後改 2026-12）。
  - 2026-11 這一段：持股檔 holdings_after_2026-11.csv、現金 12126、底倉 1995。
- 做法：沿用 make_list.py 的 compute／plan，只把訊號日換成資料最後一天（不改 make_list.py）。金額與股數是持股檔口徑（未乘網站的帳戶換算倍數），網頁只顯示動作、名次、分數、漲幅、距季線、收盤、原因。
- rows 有變就上傳並更新 datasets/preview；每日回報要列出試算買進、試算賣出各幾檔與代號。
- **這只是試算，不是名單**：回報與網頁都要寫明不要照表下單；真正只看每月訊號日收盤，那天會改用新一期營收。

## 盤後選股表（2026-11-24 起，產品擁有者要求新增；第 13 個資料集 screener）
- 每天在 update_daily.py（tsd_extra）之後跑：
  `python3 -I -B xq_scripts/site/make_screener.py xq_scripts/site/data/screener.json --repo research/tw_stock_selection/raw/jb7k6295r7-bot_tw-stock-data --repo <tsd> --month <和 preview_today.py 同一個訊號月份>`
  回傳碼 1＝策略欄位與 make_list 不一致（前 20 名比對失敗），當天不要上傳，回報第一行寫明。
- 內容：上市＋上櫃四碼普通股約 1,200 檔、35 欄（價量、位置、均線、量、估值、法人、信用、策略）；20 日均成交值 < 500 萬、創新板、當日無成交者不列。沒有當沖比（無資料）；外資持股是月底資料；上櫃沒有 SURGE。
- rows 有變就上傳並更新 datasets/screener（檔案約 0.8MB）。tsd_extra 某類沒更新到基準日時該組欄位整組空值、meta 有「警告」，回報要提。
- 頁面區塊 id="screener"（環境溫度計之後）；漲跌顏色沿用頁面既有 pos／neg。抽查紀錄：state/screener_spot_check.csv（5 檔 × 32 欄全部相符）。

## 容器被重置時（2026-11-25 發生過）
雲端環境閒置後會被回收，/home/user 以外與未進版控的東西都會消失（外部資料倉庫、暫存的日 K 倉庫、pip 套件、面板快取）。症狀：daily_step0 報 pyarrow 找不到、daily_check 報 BrokenPipe、tsd 資料夾不存在。
處理：先跑 `bash research/tw_stock_selection/restore_env.sh`（約 5～10 分鐘），再照每日例行。重建面板後 daily_check 可能因 res_official.json 的 N（面板股票檔數，隨上游快照變）不同而標 FAIL，但四項數字與逐日淨值差為 0 才是判準；此時回報要照實寫「數字相符、N 不同」。

## 產品擁有者實際帳戶流程（2026-12-04；`owner_orders.py`、`owner_fills.py`，只產生檔案、不下單）
解決 eng_dryrun_2026-12 issues I06（零股掛價）與 I08（1 月起要用他自己的實際持股出名單）。和網站的策略模擬帳戶（`segments.csv`、`holdings_after_*.csv`）完全分開，互不影響；選股與配置沿用 `make_list.py` 的 `compute()`／`plan()`，沒有改任何既有程式。
- **資料夾 `state/owner/`**（只記代號、股數、價格、日期、現金；不放姓名、帳號、券商）：
  `account_init.json`（起始：空手、現金 ［已遮］）、`account.json`＋`holdings.csv`（目前帳戶狀態，`owner_fills.py` 產生）、`fill_log_template.csv`（成交紀錄空白範本，複製成 `fill_log.csv` 再填）、
  `cash_events_template.csv`（入金／出金／現金股利／股數調整，選用，複製成 `cash_events.csv`）、`orders/`（下單表）、`README.txt`（欄位怎麼填）。
- **訊號日晚上（接在 `monthly_rebalance.py plan` 之後）產生他的下單表**：
  `python3 -I -B xq_scripts/site/owner_orders.py --month 2026-12 --tsd <暫存>/tsd --rev-cutoff 2026-12-11T22:00:00Z`（備援營收時同樣加 `--extra-repo <資料夾>`）
  - 讀 `state/owner/account.json`、`holdings.csv`；寫 `state/owner/orders/owner_orders_2026-12.{csv,txt,json}`。給產品擁有者的是 `.txt`（或 `.csv`）＋ `eng_dryrun_2026-12/order_guide_1214.txt`。
  - 規則：總資產＝現金＋持股 × 訊號日收盤；保留「總資產 × 3%」現金（`--buffer 0.97`），其餘照策略規則算：賣出／續抱照名單判定、續抱不調整、新買每檔＝（投入計算的總資產 − 底倉）÷ 10（新開始＝總資產 × 0.97 × 7%）、
    空位與底倉放 0050、錢不夠先賣 0050 再少買（全部是 `make_list.plan()` 的現行邏輯）。現金比 3% 緩衝少時不會為了補緩衝去賣 0050（表上會註明）。
  - 掛單：買＝漲停價下一檔、賣＝跌停價上一檔，限價 ROD（直接呼叫 `monthly_rebalance.limit_prices()`，個股／ETF 級距）。零股採 A：整張 08:30～08:59 送整股單、零頭 09:00 起送盤中零股單，同一個價；開盤漲停／跌停沒成交立刻刪單，買不到不追、不遞補。
  - 會和 `lists/2026-12.json`（正式空倉版名單）核對訊號日、前 20 名、買進名單；不同就停（`--force` 才產生）。所以要用和 `plan` 相同的倉庫與 `--rev-cutoff`。
  - 表尾有合計、預估現金剩餘、「買進平均再貴幾 % 以內現金都夠」、下單步驟。金額都是訊號日收盤估的，實際以開盤成交為準。
- **執行日收盤後記成交、更新帳戶**：
  1. 產品擁有者把當天每一筆委託記到 `state/owner/fill_log.csv`（一筆委託一列；整股、零股分開；沒成交也記、成交股數填 0；累積往下加）。欄位：日期、代號、買賣、整股或零股、委託價、成交股數、成交均價、手續費、交易稅、當日整股開盤價、備註。
  2. `python3 -I -B xq_scripts/site/owner_fills.py --tsd <暫存>/tsd`（官方日 K 倉庫已更新到執行日；會補上／核對「當日整股開盤價」，填的和官方不同以官方為準）
     - 每次都從 `account_init.json` 把全部成交紀錄與 `cash_events.csv` 重算一遍（重跑結果相同，不會重複累加），寫 `account.json`、`holdings.csv`、`fill_stats.csv`（逐筆）、`fill_report.txt`。
     - 檢查：賣超過持有、現金變負、欄位填錯都會停下來不寫檔。底倉股數取當月下單表 json 的「換股後底倉股數」（不超過實際 0050 股數）。
     - `fill_report.txt` 第二節＝成交價相對當日整股開盤價的「不利差 %」（買貴／賣便宜為正），**整股、零股分開**統計——S86 指出零股實際差多少是最大的未驗證成本（回測假設每邊 0.3%＋半檔）。
  3. 期間有領現金股利、配股、分割、入金／出金：記到 `state/owner/cash_events.csv` 再重跑第 2 步（程式不會自動從除權息資料調整他的帳戶）。
- **下個月**：同一行 `owner_orders.py`（改月份）就會用他的實際持股與現金出賣出／續抱／買進。上個月漲停沒買到的錢留在現金，這時算進總資產重新分配。
- 單元測試（會讀正式 state/owner，**輸出不得貼出**）：`python3 -I -B xq_scripts/site/test_owner_tools.py`（漲跌停／跳動單位對獨立算法 12,250 個價位＋16 個手算價位、記帳逐元核對）。演練：`owner_orders.py --drill-signal-date latest --state-dir <暫存> …`（輸出標「演練」，不能指到正式 `state/owner`）。
- 已知限制與沙盒測試紀錄：`research/tw_stock_selection/agents/eng_owner_account_2026-12/CHANGES.txt`、`test_log.txt`。

【2026-12-05 產品擁有者決定】營收首見紀錄（revenue_seen）的檔名時間是台北時間，程式把它當 UTC 比對；所以 12 月起截止字串一律寫「訊號日T22:00:00Z」＝台北 22:00（原意）。舊寫法 T14:00:00Z 實際截在台北 14:00。比對方式不改。【2026-12-26 更正（D-431 ⑤⑥）】rebalance_readiness.py 的預設值已改成 T22:00:00Z；check_revenue_ready.py 從來沒有預設截止，沒給就不檢查（現在會印一行提醒）；owner_orders.py 找不到正式名單時會停止。當晚仍一定要明確給 --rev-cutoff／--cutoff 2026-12-11T22:00:00Z。證據：agents/eng_rehearsal_2026-12-05/logs/finding_revenue_seen_timezone.log。

## 換股操作指南（2026-12-11；`make_guide.py`，產品擁有者要求「什麼時候換股、換什麼股、當天要做什麼」每天寫在網站上）
- 每天在 build_site_data.py、make_thermo.py 之後跑：`python3 -I -B xq_scripts/site/make_guide.py xq_scripts/site/data xq_scripts/site/state/owner`，寫 `data/guide.json`（今天起的步驟）與 `data/guide_orders.json`（下單表），上傳成網站資料集 `guide`、`guide_orders`（頁面最上方「換股操作指南」）。
- 下單表來源：`state/owner/orders/owner_orders_<訊號日月份>.json` 存在（訊號日晚上 owner_orders.py 產生、非演練）且今天 ≤ 執行日 → 用正式下單表；否則用 preview.json 試算（他的帳戶空手時照「總資產 × 0.97 × 7% 一檔、其餘 0050」算股數與掛單價；已有持股時只列試算動作）。試算一律標「試算」。
- 階段：訊號日當天、正式名單已出、執行日但下單表未出、平常（倒數到下次訊號日）四種，各有對應步驟。掛單價算法與 monthly_rebalance.limit_prices() 相同。

- **頁面怎麼上傳（2026-12-18 釐清）**：線上頁面內容存在網站資料庫 `files/index.html` 文件的 `text` 欄（不是 Artifact 的檔案）。更新頁面＝讀該文件版本 → 以 `{text, edit}` 整份 set 並帶 `if_version`。不要用 Artifact 發布 `xq_scripts/site/index.html`（那只會多出一個不會被顯示的檔案；2026-12-18 誤傳過一次，檔案仍留在 Artifact 內、不影響頁面）。2026-12-18 上線版：files/index.html 版本 14；新增資料集 `datasets/longrun`（data/longrun.json，回測更新或補件時才更新，不在每日流程內）。

## 每個月換什麼股票（2026-12-26；`make_monthly.py`，資料集 `monthly`，頁面區塊 id="monthly"；D-425）
- 每天在 make_guide.py 之後跑：`python3 -I -B xq_scripts/site/make_monthly.py xq_scripts/site/data xq_scripts/site/state/owner <暫存>/monthly_full.json research/tw_stock_selection/agents/c4b/calendar/trading_days_2027_v20261226.txt`，rows 或 meta 有變就上傳**暫存的完整檔**並更新 `datasets/monthly`。倉庫公開，進版控的 `data/monthly.json` 不含「你的帳戶」一欄。
- 只整理既有紀錄：已換的月份取 trades.json（原因取 actions.json，過月後沿用舊的 monthly.json）；出名單日晚上取 actions.json（狀態「名單已出」）；未來月份只列日期。日期與 status 或成交紀錄不同就停。
- 「你的帳戶」只取 owner_orders 的動作與名稱，不寫股數、價格、金額。2027-02 若確定延長申報期限，改 `PENDING` 與期限例外表。2028 年日曆於 2027-12 接上。
- 頁面版本：files/index.html 版本 20（同日把下單詳細步驟收進可點開的一段，出名單日與下單日自動展開；「環境溫度計」標題改為「飆股溫度計：現在暴漲的股票多不多（不是大盤漲跌）」，產品擁有者 12-26 詢問大盤大跌為何顯示熱）。

## 20 年回測口徑（2026-12-31；資料集 `nav20`；D-528）
- 頁面現行版：files/index.html 版本 30，`index.html` 雜湊 23e60dca07c0（D-542、D-543；23.82% 旁並列 20 種做法的中間值與範圍）。版本 29 是 d097964eab98（D-530；只改文字），這次改的文字有問題就退回它；版本 28 是 4784b425b34e（D-529；風險提示補 20 年帳戶的滾動 12 個月落後與勝率）；版本 27 是 9cb9d3b8a644（圖、表與風險提示改成 2006～2026）；圖不對就退回改口徑前的 261da102e790，nav20 留著不影響。
- `data/nav20.json`（6202dcde1697，線上 `datasets/nav20` 版本 1）**不在每日流程**：資料固定到 2026-10-22，只有 20 年回測更新時才用 research/tw_stock_selection/agents/data_ops/nav20/make_nav20.py 重產、稽核部核過後重傳。先傳資料集，再換頁面。
- nav.json、yearly.json、risk.json 照舊每日產生，頁面折疊區還在用，不能停。

## 帳戶相關檔不進版控（2026-12-26，D-430）
- GitHub 倉庫是公開的。`state/owner/` 全部與 `data/guide.json`、`data/guide_orders.json` 自本日起移出版控並列入 `.gitignore`，**不得再 git add（含 -f）**；`data/monthly.json` 進版控的版本不含「你的帳戶」。
- 檔案照舊放在原路徑、程式照舊讀寫，只上傳網站（私人）。每次 `state/owner/` 有變動（下單表、成交紀錄、帳戶）後，由總監把整個資料夾加上兩個 guide 檔打包（path、sha256、base64）更新到網站資料庫文件 `private_backup/owner_state`。
- **換機器時**：先由總監把 `private_backup/owner_state` 解回原路徑並核 sha256，再跑每日例行；沒有還原以前不要跑 owner_orders.py、owner_fills.py、make_guide.py、make_monthly.py。
