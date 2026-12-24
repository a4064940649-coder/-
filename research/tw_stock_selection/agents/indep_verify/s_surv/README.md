# S-SURV 獨立判定表（獨立複核研究員；MON_SSURV_CODE.txt A6、PREREG 六 L1、SB2_RULE 5.3）

- 撰寫與執行：台北 2026-12-24 16:30～16:45；nice 19，峰值記憶體 1.9 GB，執行 14 秒。
- 只算鍵數與日期，不算任何報酬，沒有載入價格面板。
- **沒有看 agents/s_surv_bias/survlib.py、surv.py。**
- 規則依據：
  - S-SURV PREREG（d43036929f05…）3.2～3.4、第四節（Sb1、Sb2、最後交易日）、第六節 L1；
  - SB2_RULE r2（54ed96b885dd…）第一～五節；
  - MON_SSURV_CODE_Q.txt ④（Sb1 往前 12 個月）；
  - 總監指示的 Sb1 定義。
- 禁讀路徑沒有開。

## 執行

```
python3 -I -B s_surv_indep.py <research 目錄> <tw_revenue_ext.csv（V_N(B)）> <輸出目錄>
```

### 輸入（程式內核對雜湊）

| 版本 | 帳本序 | 檔 | sha256 |
|---|---|---|---|
| V_N(A)＝REV-N0 | 390 | raw/revenue_strategy/tw_revenue_ae3126d.csv.gz | 解壓後 02657e7c… |
| V_N(B) | — | S154 延伸檔，由 agents/data_ops/rebuild_tw_revenue_ext.py 重建 | 7f6df7de… |
| V_U(A)＝REV-U1 | 391 | tw_revenue_U1.csv.gz | 解壓後 6cdf0eaad0b0…；DATAVER.txt 4b51579f110b… |
| V_U(B)＝REV-U2 | 392 | 兩個分割檔串接後解壓 | DATAVER.txt ee32c33c4bef… |

- 官方終止上市清單：suspendListing.json（267 筆）。
- 日 K：Asoul（2014 年以前）、ext_tpex_hist（2014 年以前）、tsd_extra/daily（2015 年起，不含興櫃），只用來取 L(c) 與交易日曆。
- 季報上傳時間：filing_dates 14 檔（雜湊記在 L1_summary.json）。
- 期限例外表。

### 定義（寫死）

- **新增鍵**：V_U 的（營收月, 代號）減去 V_N 的鍵，只用集合差，不看旁檔。
  - 新代號＝V_N 完全沒有這個代號；其餘為既有代號補月。
- **V_U-DEL**（PREREG 3.3，按公司篩）：代號在官方終止上市清單內，而且營收月不晚於終止當月。
- **V_U-ALL**：全部新增鍵。
- **L(c)**：本機日 K 的最後一天，只算到官方終止上市日為止，而且不晚於 2026-10-22（PREREG 第四節、SB2_RULE 1.3）。
- **Sb2**：照 SB2_RULE r2 的 S1～S7 依序判定，對象是 V_U-DEL(A) 的補進鍵。判為 S4 LATE 或 S6 MISSING 的鍵延後。
- **Sb1**：營收月 m ≥「L(c) 所在月往前 12 個月」者延後，含 L 當月共 13 個營收月；晚於 L 當月的也延後，另列；L 不存在的不延後，另列。
- **訊號日**：A10，期限日＝次月 10 日（期限例外表 apply＝1 時取兩者較晚），期限列＝期限日（含）起第一個交易日，訊號日＝期限列的下一個交易日。
  - 交易日曆＝上列日 K 日期的聯集，到 2026-10-22。
  - 延後一個月＝改用營收月 m＋1 的訊號日。

### 輸出

| 檔 | 內容 |
|---|---|
| L1_summary.json | A、B 各自：V_N 與 V_U 鍵數、重複鍵、V_N ⊆ V_U、新增鍵（逐年、逐市場、逐年×市場、新代號／既有代號）、V_U-DEL 與 V_U-ALL 列數與代號數；A、B 補值鍵與數值是否逐鍵相同；旁檔 fill_del 的對照（只對照，不採用） |
| L1_added_A.csv.gz、L1_added_B.csv.gz | 欄位 `month,code,market,del,new_code`；del＝1 表示屬 V_U-DEL |
| SB_table_A.csv.gz | V_U-DEL(A) 每個補進鍵一列，欄位 `month,code,y,q,D,U,L,sb2,sb2_delay,sb1_class,sb1_delay,sig_date,avail_sb1,avail_sb2`。D＝季報實際期限，U＝主報表首次上傳日，L＝最後交易日，avail_*＝該敏感度下的可用訊號日（不延後者就是 sig_date） |
| SB_summary.json | Sb2 各判定的鍵數與代號數（含逐年）、延後鍵數與代號數；Sb1 各類鍵數與代號數 |

## 結果摘要

### L1

| 項目 | A（N0 → U1） | B（延伸檔 → U2） |
|---|---|---|
| V_N 鍵數 | 398,585 | 426,405 |
| V_U 鍵數 | 407,055 | 434,875 |
| 新增鍵 | **8,470** | **8,470** |
| 重複鍵 | 0 | 0 |
| V_N ⊆ V_U | 是 | 是 |

- 新增鍵的範圍：2011-01～2026-09。
- 依市場：上櫃 4,516、上市 3,889、空白 65。
- 新代號 15 家 665 列；既有代號補月 752 家 7,805 列。
- A、B 的補值鍵與數值逐鍵相同；B 在 2005 年以前沒有補值。
- **V_U-DEL：3,872 列、64 家。**
  - 依市場：上市 3,845、空白 26、上櫃 1。
  - 新代號 146 列，既有代號補月 3,726 列。
  - 與旁檔 fill_del＝1 的 3,872 鍵**逐鍵相同**。
- 以上數字都與 DATAVER（8,470、3,872）相符。
- 旁檔來源計數 A 4,144、F 3,431、T 634、R 189、L 72，與 DATAVER 相同。這一項是直接數旁檔，不是獨立重算。
  逐來源的獨立重算已在 12-23 的 DATAVER_REV_RECHECK.md 對當時版本（8,503 鍵）做過；本版改了代號重用規則（剩 1 個代號），本表沒有重做逐來源重算。

### Sb2（V_U-DEL(A) 3,872 鍵、64 家）

| 判定 | 鍵數 | 代號數 | 延後？ |
|---|---|---|---|
| S5 ONTIME | 3,375 | 38 | 否 |
| S4 LATE | 158 | 10 | **延後** |
| S3 NA_PRE2013 | 122 | 53 | 否 |
| S7 NA_NO_YEAR_PAGE | 109 | 4 | 否 |
| S2 NA_DELISTED | 96 | 37 | 否 |
| S6 MISSING | 12 | 4 | **延後** |
| S1 NA_FUTURE | 0 | — | — |

- 延後合計 **170 鍵、12 家**；其中 31 鍵同時落在 Sb1 的 13 個月內。

### Sb1

- 延後 **441 鍵、38 家**（全部屬 L 前 13 個月內）。
- 晚於 L 當月的 0 鍵；L 不存在的 0 家。

## 比對（待研究員 precheck／lists 輸出）

- 研究員的 precheck、lists 依 MON 指示還沒跑。輸出後逐鍵比：
  - 新增鍵清單（A、B）；
  - V_U-DEL 旗標；
  - Sb2 判定與是否延後；
  - Sb1 是否延後；
  - 延後後的可用訊號日。
- 比對結果寫成門禁檔 **agents/indep_verify/SSURV_KEYS_CHECK.json** 並 commit。格式照 survlib.indep_gate 的說明：
  - PRECHECK_sha256＝所比對的現行 PRECHECK.json 雜湊；
  - L1_added_keys_identical、Sb2_table_identical、Sb1_keys_identical 三項的值。
- COMPARE.md 同時保留，作為差異的文字說明。
- 只有三項都逐鍵相同才填 true。不相同就照實填 false 並列出差異，不為了過門禁而調整任何一方。
- 12-24 傍晚為了確認檔名與格式，只看了 survlib.py 的 indep_gate 說明。這是在本目錄判定表 commit 8fe4e26d 之後；判定表程式沒有因此改動。
