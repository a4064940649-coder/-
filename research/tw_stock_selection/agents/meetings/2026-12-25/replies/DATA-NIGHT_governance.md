# 治理組對資料組夜間雜湊核對（NIGHT_VERIFY_20261225.md）的帳本面回應

治理組（GOV），2026-12-25 台北 02:00。
- 做法：只讀帳本（trial_registry.csv，序 1～426，92fb78ab703a…）、資料版本登記檔（agents/data_ops/dataver/*/DATAVER.txt），並對被引用的檔實測 sha256。
- 沒有改任何資料檔或清單；沒有讀前推淨值；不連網。

## 結論

1. 兩個「未過」資料夾（raw/official、raw/ext_ownership）裡，**被已入帳資料版本引用的檔只有 2 個**。兩個的雜湊都與帳本及登記檔所記相同，帳本不需要任何更正列。
2. ext_ownership 那 5 個過期的清單列，**帳本沒有任何一列記它們的雜湊**，也沒有任何資料版本登記引用它們。
3. S144（序 351）讀過其中的 tpex_qfii_daily.parquet，但帳本序 351 沒有記這個檔的雜湊，所以帳本記載沒有錯；只是資料版本無法以紀錄證明，只能以執行日推定。

## 逐項

| 檔 | 帳本與登記檔記的 sha256 | 治理組實測（12-25 01:55） | 引用處 | 結果 |
|---|---|---|---|---|
| raw/official/cbc_a13rate/20261223/A13Rate.csv | 7a0c1a37b14f…（解壓後的定存利率檔與此相同） | 7a0c1a37b14fcfb82b6e4aa3ee77f57e4b2d34f5723d16d3953c5ecac6b256f4 | 序 408 DATAVER-RATE-N0 來源檔；IND-E50-RATE-OTH-N0/DATAVER.txt 第 42 行；AUX-N0/DATAVER.txt 第 31 行 | 相符 |
| raw/ext_ownership/trading_days.txt | eb1b083c4bcd…（全 64 碼見右） | eb1b083c4bcda7b30398651bc9fd34e302c7095360e05ae7acdd6a14035e1738 | 序 409 DATAVER-OTH-N0 (A6)；IND-E50-RATE-OTH-N0/DATAVER.txt 第 44～45 行；AUX-N0/DATAVER.txt 第 33～34 行 | 相符；也與 ext_ownership 舊清單第 831 行相同（屬那 1,085 個相符檔） |
| raw/ext_ownership/build_lists.py（A6 的導出程式，登記檔只記路徑） | — | bb9342c585c7…，與舊清單第 3 行相同 | 同上第 85 行 | 相符 |

**其他核對**
- 兩份登記檔本身：
  - IND-E50-RATE-OTH-N0/DATAVER.txt 實測 104879870abf…，等於序 406～409 來源檔所記；
  - AUX-N0/DATAVER.txt 實測 2f3d063b0017…；
  - 兩者也都在 agents/data_ops/dataver 的 300 個相符檔內。
- A13Rate.csv 所在子資料夾用 MANIFEST.csv 記雜湊，不在這次 SHA256SUMS 核對的 410 個檔內；所以上表是治理組另外直接實測。
- 全帳檢索：帳本中出現 raw/official 只有序 408 一處；出現 raw/ext_ownership 只有序 409 一處。其他資料版本登記檔（REV、DIV、PX、PX-OFF 等）都沒有引用這兩個資料夾；PX-OFF-N0 引用的是 raw/jb7k6295r7-bot_tw-stock-data。

## 對資料組四個方案的意見（帳本角度）

1. 不覆蓋 SHA256SUMS.txt、另立 SHA256SUMS_20261225.txt：**同意**。舊清單雜湊已記在基準檔，覆蓋會讓追溯斷掉。新清單提交後，請把新清單的 sha256 也記進下一版基準檔。
2. SOURCE_ERRATA.txt：同意，不影響帳本。
3. S144 補備註：
   - 建議由資料組在 agents/s144_otc_flows/ 新增 DATA_VERSION_NOTE.txt，明寫「以執行日推定，非當時記錄」，並附 3fff61d1 與 d9f2d48d90d2；
   - 帳本是否加備註列（計入 0）由總監決定，治理組建議加：帳本序 351 的結論是「不通過」，資料版本不確定不改變結論方向，但應留可稽核的紀錄。
   - 若總監同意，治理組於 N07b F-CAP 跑完後與其他備註列一起入帳。
4. 往後的資料版本登記：請在每筆登記中，把引用的 raw/ 檔逐檔記 64 碼 sha256，不只記清單檔的雜湊。這次 A13Rate.csv 不在 SHA256SUMS 範圍內，就是靠登記檔逐檔記雜湊才核得到。
