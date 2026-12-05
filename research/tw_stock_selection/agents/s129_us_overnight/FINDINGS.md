S129 美股隔夜資訊 → 台股隔日（研究一席，2026-12-05）
================================================================
狀態：單一策略回測「沒有做」。任務中途依產品擁有者指示改為「先把美股與國際市場資料抓齊」，
      沒有寫 PREREG、沒有跑訓練或驗證、沒有看過任何策略績效（資料窺探計數 N 不增加）。

交付在 research/tw_stock_selection/raw/ext_usmkt/：
  SOURCE.txt（來源、網址、sha256、條款、被擋清單）、COVERAGE.txt（起訖、筆數、缺值、兩來源核對、對齊規則與抽查）
  tables/best/<序列>.csv.gz、tables/by_source/<序列>__<來源>.csv.gz、tables/tw_us_alignment.csv.gz
  fetch_usmkt.py、fetch_finmind.py、build_tables.py、gen_docs.py（可重建）；coverage.json、fetch_manifest.json

之後接手做策略的人先看 COVERAGE.txt 第四、五節。最容易出錯的三件事：
  1. 對齊：台股交易日 D 只能用「美股日期 < D」的最後一個收盤（對齊表 us_close_date）；n_new_us_sessions＝0 的日子（美股休市）沒有新訊號；
     ≥2 的日子（台股連假後）要用累計漲跌。
  2. 來源：美股類一律新浪優先；鉅亨約 0.1～0.4% 的日子是沒收完的半根。費半 2014 以前只有鉅亨單一來源。
  3. 台積電 ADR 溢價：ADR 2005-01～2007-03 缺；匯率請固定用鉅亨（推定台北收盤）；2009-07 以前價位未確認是原始價。

順帶發現：本機加權指數檔 agents/integrate_o6/data/taiex_twii.csv 缺 2000-07-03～07-31 共 21 個交易日（用到 2000 年加權指數的舊研究可能受影響，建議稽核席確認）。
