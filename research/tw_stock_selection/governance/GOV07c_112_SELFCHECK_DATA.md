# 確認題 11.2 自查：資料組（每日例行、每日回測檢查、網站程式、成績單匯出）

2026-12-28（台北），D-494 ⑪。**只讀程式，沒有執行，沒有讀前推淨值或帳戶內容。** 試驗數 +0。待稽核部核。
「判定量」照 GOV07c_PREREG_DRAFT.txt 11.2：對判定序列、網站模擬帳戶或實際帳戶的淨值，算出的 t、z、p 值、PSR、DSR、「大於 0 的機率」，或拿它們和界線比。只算報酬、報酬差、回撤不算在內。

## 結論

1. **我負責的程式都沒有算出判定量。** 逐支結果在下面。
2. **一個陷阱**：共用程式庫裡有現成函式，會算「策略對 0050 月超額的 t 值」。現在的例行沒有呼叫到，但以後誰順手一用就犯規，建議寫進作業規則（第三節）。
3. **★ 一支請稽核部認定**：fill_ratio_export.py 會對零股成本算 95% 上限並和界線比，對象不是淨值。
4. daily_step0.sh 在禁讀目錄，這份沒有查；和其他禁讀目錄的程式另交一份（D-496 ④，01-15 前）。

## 一、每天跑的

| 程式 | 算什麼 | 算不算 |
|---|---|---|
| 每日回測檢查 daily_check.py，和它執行的 official_nav/run_official.py | 重跑歷史回測，核年化、回撤、筆數、20 條路徑中位數和登記值一不一樣 | **沒有**。只呼叫算年化與回撤的函式（stlib.cagr、stlib.maxdd） |
| build_site_data.py | 模擬帳戶總資產、對只買 0050 的報酬差、回撤 | **沒有**。S27 警戒線的現值、「輸 0050 機率約四分之一」等是寫死的歷史說明文字，程式不會用新資料重算 |
| make_guide.py、make_monthly.py、preview_today.py | 換股步驟、每月換股表、當天試算 | **沒有** |
| make_screener.py | 選股表。標準差只用在布林通道 | **沒有** |
| make_thermo.py | 全市場熱度，和 2008～2015 訂的門檻比 | **沒有**。不用任何淨值；策略超額那一句是寫死的歷史文字 |
| daily_source_check.py、fetch_official.py、ss_lib.py | 兩個來源的筆數與數值比對 | **沒有** |
| ky_alert_check.py | KY 股票的分數；標準差是分數公式的一部分 | **沒有** |
| update_daily.py、make_halt_days.py、halt_followup.py | 更新日 K、停止交易日 | **沒有** |

## 二、每月或有事才跑的

| 程式 | 算什麼 | 算不算 |
|---|---|---|
| make_list.py、monthly_rebalance.py、owner_orders.py | 名單、換股、下單張數 | **沒有** |
| ledger.py、live_tr.py、owner_events.py、owner_fills.py | 帳戶股數、現金、股利、成交紀錄 | **沒有** |
| rebalance_night.py、disp_0815_compare.py、disposal_alert.py | 檢查與處置股比對 | **沒有** |
| build_revenue.py（S158 的資料步驟）、build_cbc_table.py、monthly_snapshot.py、c4b_signal.py、c4b_health.py | 登記資料版本、央行數字、C4-B 訊號 | **沒有**。S158 監測本身由策略研究員自查，稽核部已認定不算 |
| make_profit.py | 用歷史回測檔做網站的成績頁 | **沒有** |
| ★ fill_ratio_export.py | 零股成交比當下整股價貴多少：平均、標準差、單邊 95% 上限，和寫死的成本界線比 | **字面不算**：對象是交易成本，不是淨值，也不是對 0050 的超額。但它有「標準誤＋界線」的形式，請稽核部認定 |
| fwd_backup.py | 打包備份、核雜湊 | **沒有** |

成績單的內容與判讀由交易研究員自查，這裡只看匯出程式。

## 三、那個陷阱

- agents/s1_shortterm_leaderboard/stlib.py 的 `monthly_excess_t`、`window`，以及 agents/o_ext_canslim_xs/cslib.py 的 `window_stats`、`drop_best3_t`，都會算對 0050 月超額的 t 值。
- 餵進去的若是確認題的判定序列，或網站、實際帳戶在 2027-01-29 以後的淨值，**算出來就是判定量**，不論有沒有寫進報告。
- 查過的方式：run_official.py 只用到 stlib 的 cagr、maxdd、universe；make_list.py 只用到 cslib 的讀檔與價格修正；網站程式沒有匯入這兩個程式庫的統計函式。
- **建議**在 11.2 或作業規則加一句：「登記後到評估日前，不得把判定序列、網站或實際帳戶的淨值餵給 stlib.monthly_excess_t、stlib.window、cslib.window_stats、cslib.drop_best3_t，或任何同類函式。」不改程式庫（12-31 起到 1 月名單完成前也不准改）。

## 四、怎麼查的、沒查什麼

- 用關鍵字找統計函式（t 值、p 值、PSR、DSR、夏普、標準誤、機率、scipy 等），命中的逐行看；再核例行程式實際呼叫了程式庫的哪些函式。
- 沒有執行程式，所以「執行時才組出來的呼叫」查不到；上述程式沒有看到這種寫法。
- 網頁前端 index.html 也看過：腰斬機率等是寫死的歷史模擬文字，畫面程式沒有算檢定量。
- 沒有查：禁讀目錄。
