# N07B_PANEL_EQUIV：N07b 面板等價獨立重算（D-344；獨立複核研究員）

**狀態：程式已寫好，尚未執行。** 這項要載入兩份面板。依總監指示，排在 12-25 休市日執行，避開台北 06:25～06:55 與 21:25～21:45，記憶體 ≤ 3 GB。執行後結果補在本檔第三節。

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

（12-25 執行後補上。）
