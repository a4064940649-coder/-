# KY 股示警設計（KY_ALERT_DESIGN，資料組，2026-12-25 台北 02:20，D-385 ③、D-392 ④；只寫設計，未改任何程式）

## 一、要做到什麼（D-385 ③）

1. 每日例行檢查加一項示警，**不影響選股**：
   - (a) 當月名單候選中出現 KY 股，就示警；
   - (b) 可算出分數（營收連續 37 個月齊全）的 KY 家數大於 0，就示警。
2. 任何基底營收檔更新時，記錄「含不含 KY、幾家、幾列」。

不改名單程式 make_list.py（有封存雜湊），也不改每日回測檢查 audit_daily/daily_check.py（屬稽核部）。設計是**另寫一支獨立的檢查程式**，由每日排程多呼叫一步。結果只寫紀錄與示警，不中斷其他步驟、不改任何資料。

## 二、KY 的判定（沿用已核定的規則，不另訂）

- 照 DATAVER-REV-U1 第 6 條 (6)，也就是 build_rev_union.py 的 KY 規則：任一來源名稱含「KY」，或以「F-」「F*」開頭。
- 名稱來源：
  - 當天官方日 K 的 name 欄（封存 clone 或上游 clone 的 data/universe/daily）；
  - 官方終止上市清單（raw/official/twse_openapi_delist）；
  - 營收檔本身的 name 欄。
- 創新板（「-KY創」）已由股池排除，仍算 KY 並另外標註，方便對照。

## 三、新程式 agents/data_ops/ky_alert_check.py（待寫；稽核部看過設計後才寫）

- 用法：`python3 -I -B ky_alert_check.py <今天 YYYY-MM-DD> <輸出 json>`。
- 只讀、不連網、不寫網站資料夾。結束碼：0＝無示警；10＝有示警；其他＝檢查本身失敗。每日排程只記錄，不依結束碼中止後續步驟。

| 檢查 | 讀什麼 | 怎麼判 |
|---|---|---|
| (a) 名單候選有 KY | 當月名單輸出：agents/s18_live_list/lists/<YYYY-MM>.json 的 top20 與 f1；網站 xq_scripts/site/data/top20.json 的代號欄（只讀代號與名稱，不讀帳戶相關資料集） | 任一代號判為 KY 就示警，列出代號與所在名次 |
| (b) 可算分數的 KY 家數 | make_list.py 實際用的營收：基底 tw_revenue.csv（REV_DEFAULT），加上它用來補新月份的上游 data/mops/revenue_hist/<月>_twse.csv（make_list.py 第 20 行、surge_table 第 188～198 行） | 對每個 KY 代號，看最新營收月往回 37 個月是否月月有值（和 surge_table 的 37 個月要求一致；只數有沒有值，不算分數、不算報酬）。家數 > 0 就示警，列出代號與齊全到哪個月 |
| (b′) 預警 | 同上 | 另報「離湊滿 37 個月還差幾個月」最少的 5 家。KY_UNIVERSE_NOTE 推估最早約 2029-10 營收月 |

- 讀營收時，用和 make_list.py 相同的合併方式（基底優先、補充月只補基底沒有的月份）。
  - **不 import make_list.py**，避免改動它的執行環境。
  - 改為逐行照抄所需的讀法，並在檔頭記 make_list.py 的 sha256（f92d7503a86e…）。
  - make_list.py 雜湊變了就停下示警「名單程式已變，請重核本檢查」。
- 輸出 json：today、名單月份、KY 判定用的名稱來源雜湊、(a) 命中清單、(b) 家數與清單、(b′) 前 5 家、各輸入檔的 sha256。
- 另寫一列到 agents/data_ops/ky_alert_log.csv：日期、名單月、a_hits、b_count、b_next_month、result。

## 四、基底營收檔更新時記錄含不含 KY

- 新程式 agents/data_ops/ky_rev_census.py（待寫）：`python3 -I -B ky_rev_census.py <營收檔>`。
  - 輸出：KY 代號數、KY 列數、最早與最晚月份、逐代號列數。
  - 判定規則同第二節。
- 程序面：
  - 任何新的 DATAVER-REV 版本，說明檔都要多一條「KY：代號 x 家、y 列（ky_rev_census.py 輸出雜湊）」。
  - 現有版本不回改；需要時用 ERRATA 補記。
  - 現值供參考（KY_UNIVERSE_NOTE）：現用基底檔名稱含 KY 或 F- 的有 2 個代號、8 列，都在 2009 年。
- 若產品擁有者更換基底營收檔（例如 tw_revenue.csv 上游更新），每日檢查 (b) 會自動反映。另外，ky_alert_check 在基底檔雜湊和 DATAVER-REV-N0（02657e7c4157）不同時，也示警「基底營收檔已變，請跑 ky_rev_census 並登記」。

## 五、要改的檔（都是新增；現行程式一律不改）

| 檔 | 動作 | 由誰 |
|---|---|---|
| agents/data_ops/ky_alert_check.py | 新增 | 資料組（設計核准後） |
| agents/data_ops/test_ky_alert_check.py | 新增：用合成名單與合成營收測 (a)、(b)、(b′)、雜湊變更示警 | 資料組 |
| agents/data_ops/ky_rev_census.py | 新增 | 資料組 |
| agents/data_ops/ky_alert_log.csv | 新增，每日附加一列 | 程式寫 |
| 每日研究排程的步驟清單 | 加一步「跑 ky_alert_check.py，結果附在每日回報」，放在網站資料更新之後；不改 daily_step0.sh 與 daily_check.py | 總監（排程屬總監） |
| 選股SOP.md 第 20 行旁註、s18 FINDINGS | 依 D-385 ③ 補一句說明 | 依 D-385 ③ 指定的人 |

## 六、時段與負載

- 讀日 K 名稱與營收檔，約數十 MB，1 分鐘內可跑完，屬輕量。
- 排在每日網站資料更新之後（06:49 那一輪之後），避開 06:25～06:50 與 08:00～08:50。

## 七、還要稽核部判定的

1. 示警門檻 (b)「家數 > 0」：是 D-385 ③ 的原文；是否只看上市（名單股池只有上市），請確認。設計上兩者都算，分開報。
2. 名單候選 (a) 的範圍：top20＋f1，或只看 f1（實際買進）。設計是兩者都檢查，分開報。
