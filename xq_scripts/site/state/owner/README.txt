產品擁有者實際帳戶（2026-12-04 建；流程見上一層 README.md「產品擁有者實際帳戶流程」）
只記代號、股數、價格、日期、現金；不要放姓名、帳號、券商名稱。

檔案
  account_init.json        起始狀態（空手、現金 1,000,000）。平常不改。
  account.json、holdings.csv  目前帳戶狀態（owner_fills.py 產生；owner_orders.py 讀這兩個）。不要手改。
  fill_log_template.csv    成交紀錄空白範本。第一次：複製成 fill_log.csv 再填；之後每個月往下加，不要刪舊列。
  cash_events_template.csv 現金事件空白範本（選用）。有入金／出金／領到現金股利／配股或分割時，複製成 cash_events.csv 再填。
  orders/                  owner_orders.py 產生的下單表（owner_orders_<月>.csv／.txt／.json）。
  fill_stats.csv、fill_report.txt  owner_fills.py 產生的逐筆與統計（成交價相對當日整股開盤價）。

fill_log.csv 怎麼填（一筆委託一列）
  日期            成交日，YYYY-MM-DD
  代號            例 2330、0050
  買賣            買／賣
  整股或零股      整股／零股（同一檔的整張和零頭是兩筆委託，各記一列）
  委託價          你掛的限價
  成交股數        實際成交股數；沒成交（開盤漲停／跌停刪單）填 0，後面三欄可以空白
  成交均價        分批成交填加權平均
  手續費、交易稅  照券商成交回報的實收金額（買進沒有交易稅，填 0）
  當日整股開盤價  該檔當天 09:00 的整股開盤價；可以空白，工程跑 owner_fills.py --tsd 會從官方日 K 補上並核對
  備註            例「開盤漲停刪單」

cash_events.csv 怎麼填
  類別＝入金／出金／現金股利：填 日期、金額（正數）；現金股利另填代號。
  類別＝股數調整（配股、分割、減資）：填 日期、代號、股數變動（增加填正、減少填負）；成本不變。
