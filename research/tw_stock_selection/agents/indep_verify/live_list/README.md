# 每月名單獨立重算程式（WORK_QUEUE B 項：1/12 名單）

> **更正（2026-12-26）：** 本檔原先把首見紀錄的檔名當成世界標準時間（UTC），是錯的，應為台北時間。差 1 檔的原因以 `../monthly_list/REPORT_2026-12.md` 為準。
> **1/12 正式比對用 `../monthly_list/recalc_list.py`，不用這一支（D-428 ②）。**

程式：recompute_list.py。規則寫在檔頭。不看、不 import make_list.py 或 make_list_v2.py。

## 1/12 晚上怎麼跑（換日期重跑）

1. 確認資料都到 1/12：
   - 日 K：raw/jb7k6295r7-bot_tw-stock-data 的 HEAD 要有 data/universe/daily/2027-01-12.csv。資料組每日例行會更新；程式只用 git cat-file 讀，讀不到就停、不補抓。
   - 營收：raw/tsd_extra/revenue_raw/first/meta/revenue_seen/2026-12/ 要有 1/12 截止以前的首見檔。2026-10、2026-11 的首見檔也會一併用到，因為策略用長表只到 2026-09。
   - 除權息與減資：raw/twt49u/twse-exright/2027/2027-01.csv.gz、raw/twse_reduce/twse_reduce_events.csv 要更新到 1/12（每月換股第 0 步）。
2. 開跑前：`pgrep -af python` 要為 0（一次一支），避開 21:25～21:45。
3. 執行：

```
cd research/tw_stock_selection
python3 -I -B agents/indep_verify/live_list/recompute_list.py \
  --signal-date 2027-01-12 --rev-month 2026-12 \
  --cutoff <當晚取資料的截止時刻，台北時間，例 2027-01-12T22:00:00> \
  --holdings <1/12 收盤時的持股代號，逗號分隔；2026-12 換股後為 6614> \
  --out agents/indep_verify/live_list/out/2027-01_indep.json \
  --compare agents/s18_live_list/lists/2027-01_strategy.json
```

- 訊號日依現行規則：營收月 2026-12 的期限是 1/10（星期日），期限後第一個交易日是 1/11，再下一個交易日 1/12。
- `--holdings` 只影響賣出判斷；買進名單不受影響。
- `--compare` 那個檔是研究員的名單輸出；檔還沒出來時先不加這個參數。
4. 先提交自己的輸出，再打開 --compare 的比對結果。比對項目：
   - 前 20 名代號與順序；
   - 股池、有 SURGE、L_MA 的檔數；
   - 買進名單；
   - 每檔持股的動作與原因；
   - 前 20 名各欄的數值差。

## 已知限制

- **截止時刻寫台北時間。** 2026-12 差 1 家（2886），是因為名單用的彙總表比首見紀錄慢，不是截止時刻不同。見 REPORT_2026-12.md。
- **15 日期限公司（ins15_list.csv）：** 本程式照實盤做法「截止前看得到就算」，不套回測的 INS15_MASK。
- 日 K 用 HEAD；名單若用較早的 commit，而之後每日檔有修訂，可能不同。程式輸出會記 HEAD 的雜湊。
- 新機器：先確認 python3 有 pandas、numpy；raw/ 的資料檔要在。
