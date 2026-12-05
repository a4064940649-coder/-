S131（研究三席，2026-12-05）
====================================================================
本題原本是「外資持股／內部人申報／董監質押」單一訊號回測。開題後總監轉達產品擁有者指示：先把資料抓齊、之後做交叉組合，
所以沒有寫 PREREG、沒有跑任何策略報酬、沒有開驗證期。本資料夾只有這份說明。
資料、來源紀錄、涵蓋範圍與核對都在：research/tw_stock_selection/raw/ext_ownership/
  SOURCE.txt（來源、抓取時間、條款、被擋紀錄）、COVERAGE.txt（各表起訖、筆數、時點、缺口、抽查）、coverage.json、SHA256SUMS.txt、
  fetch_upstream.sh／fetch_tpex_qfii.py／fetch_finmind_shareholding.py／build_lists.py／build_derived.py／coverage.py、
  fetch_twse_daily_NOT_RUN.py（沒執行、沒測試）。
存疑之處：見 COVERAGE.txt 第三節缺口與第四節最後一行。
下一步值得試：(1) 用 fetch_tpex_qfii.py 把上櫃逐日外資持股補到 2015；(2) 上市逐日需要一條沒被擋的連線或 FinMind token（需產品擁有者決定）；
(3) 交叉組合可先用月頻的「外資持股月變化 × 董監淨增減 × 質押比 × 事前申報賣出」，這四項都有 2007 年起、上市上櫃齊全、時點明確的資料。
