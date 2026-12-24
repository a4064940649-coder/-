# N07B_PANEL_EQUIV：N07b 面板等價獨立重算（D-344；獨立複核研究員）

**狀態：已執行（台北 2026-12-25 00:28）。主張全部成立。** 執行前用 pgrep 確認沒有其他 python 程序；nice 19，峰值記憶體 500 MB，約 8 秒。

## 一、要驗的主張

出處：agents/n07b_bear_contra_cap/DATA_SOURCES_CHECK.md 二之 1。

- s140 面板快取 scratchpad/s140/cache/panel_cs.npz（fe45bc80efdb…）截到 2026-10-22 後，與原料 eng/cache/panel_cs.npz（e88c2642…）比：
  1. 在共同的 2,142 個代號上，C、O、H、L、VOL、AMT、CHG、MK 八個陣列逐格相同，NaN 位置也相同；
  2. IDX 前段相同；
  3. s140 多出的 3 個代號（7848、7869、7889）在 2026-10-22 以前 C 全空、MK 全 0；
  4. e50_ohlc.csv 前段逐列相同。

## 二、做法（agents/indep_verify/n07b_panel/n07b_panel_equiv.py）

- 只比陣列與雜湊，不算任何報酬。沒有看研究員比對用的程式。
- 原料不用研究員接回的那份。程式自己從 raw/ext_vendor/scratchpad_eng_cache 的分割檔，照檔名順序串接回暫存目錄，再核對雜湊 e88c2642…；也可以用 --eng 指定目錄。
- 核對四個雜湊：s140 面板與 e50_ohlc、原料面板與 e50_ohlc。不符照實記錄。
- 兩份 IDX 各自截到 2026-10-22，比列數與日期是否逐一相同。
- 代號：取共同代號、各自獨有的代號，並確認共同代號在兩檔中的相對順序相同。
- 八個陣列在窗內、共同代號上逐格比較：
  - 型別與形狀；
  - NaN 位置是否相同；
  - 非 NaN 的值是否完全相等（==，不設容差）；
  - 不同的格數；
  - 窗內位元組是否相同（僅供參考，因為兩檔的欄序可能不同）。
- 多出的代號：C 在窗內是否全為 NaN、MK 是否全為 0。
- e50_ohlc.csv：逐行比對前段（取兩檔較短者的行數）。
- 一次只載入一個陣列，峰值預估遠低於 3 GB。

執行指令（12-25）：
```
nice -n 19 python3 -I -B agents/indep_verify/n07b_panel/n07b_panel_equiv.py <research 目錄> <scratchpad>/s140/cache agents/indep_verify/n07b_panel/N07B_PANEL_EQUIV.json
```

## 三、結果

逐項輸出在 agents/indep_verify/n07b_panel/N07B_PANEL_EQUIV.json。

### 3.1 四個雜湊（實測）

| 檔 | sha256 | 與主張相符 |
|---|---|---|
| s140 panel_cs.npz | fe45bc80efdbc054d9f1f51367679d6d7a5907805aeb16411b089a05e21b6050 | 是 |
| 原料 panel_cs.npz（從 raw/ext_vendor/scratchpad_eng_cache 的 20 段分割檔自行接回） | e88c2642758d21dbd4c8d32cedaad73dd3d3947249627fd1d5315a50c06fe1f5 | 是 |
| s140 e50_ohlc.csv | dc32812bb2b2ad9a44e0a692f4da1348be156795f13f261e34aff64122485b20 | 是 |
| 原料 e50_ohlc.csv | 81e8f9819c2a36d610c0540f7d745470e807fcd86d207180eebf8b01292cfdc8 | 是 |

### 3.2 IDX

- s140 共 2,904 列，原料共 2,880 列。截到 2026-10-22 後兩邊都是 2,876 列。
- 這 2,876 列的日期逐一相同，從 2015-01-05 到 2026-10-22。

### 3.3 代號

- s140 有 2,145 個代號，原料 2,142 個，共同 2,142 個。
- s140 獨有：7848、7869、7889。原料沒有獨有的代號。
- 共同代號在兩檔中的相對順序相同。

### 3.4 八個陣列（窗內、共同代號，2,876 × 2,142）

| 陣列 | 型別 | NaN 位置相同 | 值完全相同（不設容差） | 不同的格數 | 窗內位元組相同 |
|---|---|---|---|---|---|
| C | float64 | 是 | 是 | 0 | 是 |
| O | float64 | 是 | 是 | 0 | 是 |
| H | float64 | 是 | 是 | 0 | 是 |
| L | float64 | 是 | 是 | 0 | 是 |
| VOL | float64 | 是 | 是 | 0 | 是 |
| AMT | float64 | 是 | 是 | 0 | 是 |
| CHG | float64 | 是 | 是 | 0 | 是 |
| MK | int8 | — | 是 | 0 | 是 |

### 3.5 多出的 3 個代號

- 7848、7869、7889 在 2026-10-22 以前：C、O、H、L、VOL、AMT、CHG 全為 NaN，MK 全為 0。
- 對面板窗沒有影響。

### 3.6 e50_ohlc.csv

- 原料共 2,876 行（含表頭）；s140 共 2,900 行。
- 前 2,876 行逐行相同，也就是表頭加 2,875 列資料，與主張的「前 2,875 列逐列相同」一致。

### 3.7 結論

- DATA_SOURCES_CHECK.md 二之 1 的四點主張全部成立，沒有任何不同。
- 兩檔雜湊不同的原因：s140 多了 2026-10-22 以後的日期，以及 3 個新代號。
- 揭露：陣列名稱的排列順序兩檔不同（s140 為 IDX、COLS、MK、O…；原料為 IDX、COLS、C、MK…）。只是 npz 內的存放順序，不影響內容。
