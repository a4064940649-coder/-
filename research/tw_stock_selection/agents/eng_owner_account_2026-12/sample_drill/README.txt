這個資料夾全部是【演練產出，不是 12 月正式名單；不要照著下單】（EXEC-1204，2026-12-04 沙盒）。
  DRILL_empty_1m_sig2026-12-03_owner_orders.txt／.csv       空手 100 萬版下單表範例：把 2026-12-03（資料最後一天）當訊號日、用 2026-10 營收。
  DRILL_fake_fill_log_month1.csv、DRILL_fake_fill_report_month1.txt  對上面那張表造的假成交紀錄（整股照價、零股貴 0.3%）與 owner_fills 的報告。
  DRILL_with_holdings_sig2026-12-03_owner_orders.txt／.csv   有持股時的下單表範例（演練 B：10/13 進場 → 12/03 換股；有賣出／續抱／買進）。
  DRILL_fake_fill_report_chain.txt                          演練 B 兩個月假成交後的 owner_fills 報告。
正式的 12 月下單表要等 12/11 晚上跑 owner_orders.py --month 2026-12 才會產生在 xq_scripts/site/state/owner/orders/。
