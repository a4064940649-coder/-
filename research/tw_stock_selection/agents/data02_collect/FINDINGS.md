# DATA-02 交回摘要（2026-12-05）
- 事件：raw/ext_events（重訊主旨 160 萬則、現增可轉債、收購、私募、庫藏股、關鍵字 11 類，events_all 17 萬列，含 avail_date）
- 可轉債：raw/ext_cb，2007-01～2026-12-04 每日行情 4,894 天不缺，137 萬列；漲跌停 ±10% 符合率 100%（2026）
- 總經：raw/ext_macro（央行 31 集、國發會景氣燈號 1982 起〔修正後數字〕、主計總處進出口物價）；漲跌停價 raw/ext_macro/pricelimit（上市日期＝適用日，上櫃＝收盤日，要錯一天）
- 每日累積：data_catalog/daily_snapshot.py，台北 18:00 後每交易日跑；證交所 t187ap13_L 被擋已停用
- 缺：CPI/GDP/失業率、景氣燈號當時公布值、可轉債歷史轉換價、2004-02 以前交易日曆（近似）
詳見各 raw/ext_*/SOURCE.txt、COVERAGE.txt 與本資料夾 *_check.json。
