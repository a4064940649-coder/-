# DATA-01：把探測結果寫成 sources.json 與 SOURCE_MAP.txt（可重跑；不連網，只整理 2026-12-05 當天的探測紀錄）
# 用法：python3 -I -B build_source_map.py
import json, os
HERE = os.path.dirname(os.path.abspath(__file__))
PROBED = '2026-12-05'

def S(id, name, url, content, first, last, hist, reach, blocked, lic, cmd, sample=None, note='', kind='', used='未用過'):
    return dict(id=id, kind=kind, name=name, url=url, content=content, first=first, last=last, history=hist,
                reachable=reach, blocked=blocked, license=lic, fetch=cmd, sample=sample, note=note, research_use=used, probed_at=PROBED)

TSD = 'https://github.com/jb7k6295r7-bot/tw-stock-data'
TSD_LIC = '上游公開倉庫（內容取自證交所／櫃買／公開資訊觀測站公開頁；倉庫本身未標授權，僅研究自用、不轉散布）'
TSD_GET = 'git -C <tsd 部分複製> show HEAD:<路徑>（只取需要的檔）；ext_ownership/fetch_upstream.sh 已示範整批取回'
OFFI = '政府資料開放授權條款第 1 版（data.gov.tw 目錄標示）／各交易所網站使用條款：可自用與研究，轉載須註明出處'

SRC = [
 # ---------- A. 既有上游倉庫裡還沒用過的表 ----------
 S('up_insider_predeclare', '內部人持股轉讓事前申報（全市場，含下市）', TSD + '/tree/main/data/meta/insider_predeclare',
   '一列一筆申報：申報日、身分、轉讓方式（一般交易／贈與／信託…）、預計轉讓股數、有效期間、申報時持股。上市＋上櫃＋興櫃。',
   '2003-05', '2026-09', '23 年', True, False, TSD_LIC, TSD_GET, 'samples/upstream_tsd_insider_predeclare_insider_predeclare_2003_head.csv',
   '已由籌碼席取回到 raw/ext_ownership/upstream_tsd/data/meta/insider_predeclare/。declare_date＝可用日。', 'A 上游未用'),
 S('up_insider_holding', '董監、經理人、大股東持股水準（IRB110）與質押（IRB130）月報', TSD + '/tree/main/data/meta/insider_holding',
   '每家公司每月一列：董監持股股數與占比、本月增減、經理人與大股東持股；質押股數與質押比。', '2006-01', '2026', '20 年', True, False, TSD_LIC, TSD_GET,
   'samples/upstream_tsd_insider_holding_irb110_2006_head.csv', '有 published 欄＝實際發布日（例：2015-01 的資料 2015-02-24 才發布）。', 'A 上游未用'),
 S('up_insider_monthly', '董監質押設定／解除、轉讓 ≥100 萬股事件月報', TSD + '/tree/main/data/meta/insider_monthly',
   '三張事件表：質押設定、質押解除、轉讓持股達百萬股。', '2006-01', '2026', '20 年', True, False, TSD_LIC, TSD_GET,
   'samples/upstream_tsd_insider_monthly_insider_pledge_release_head.csv', '只有大額事件，不是全名單。', 'A 上游未用'),
 S('up_foreign_holding', '外資及陸資持股比例（逐股，月底快照）', TSD + '/tree/main/data/meta/foreign_holding',
   '每月最後一個交易日：發行股數、外資持股數與比例、尚可投資比例、上限。上市 2004-02 起、上櫃 2007-05 起。', '2004-02', '2026-09', '22 年（月頻）', True, False, TSD_LIC, TSD_GET,
   'samples/upstream_tsd_foreign_holding_foreign_holding_2004_head.csv', '是月底水準，不是逐日；逐日要另抓（櫃買逐日排行已由籌碼席在抓 raw/ext_ownership/tpex_qfii_daily）。', 'A 上游未用'),
 S('up_seo_cb_events', '現金增資決議／可轉債發行決議事件表', TSD + '/tree/main/data/meta/seo_cb_events', '由重大訊息主旨分類：現增、可轉債、私募、海外、上市前承銷旗標；有發布日與時間。',
   '1999', '2026-10', '27 年', True, False, TSD_LIC, TSD_GET, 'samples/upstream_tsd_seo_cb_events_sample50_head.csv', '本機 o_issuance_avoid 用的是金管會案件表，這張（董事會決議日）還沒用。', 'A 上游未用'),
 S('up_takeover_events', '被公開收購／經營權變動／私募決議事件表', TSD + '/tree/main/data/meta/takeover_events', 'E1 被公開收購（含後續與結果）、E2 經營權變動、E3 私募決議。',
   '1999', '2026-10', '27 年', True, False, TSD_LIC, TSD_GET, 'samples/upstream_tsd_takeover_events_sample50_head.csv', '事件數少（公開收購每年個位數到十幾件），統計力有限。', 'A 上游未用'),
 S('up_placement_detail', '私募明細（價格、對象、是否策略投資人）', TSD + '/tree/main/data/meta/placement_detail', '一案一列，可配 takeover_events 的 E3。', '2011', '2026-10', '15 年', True, False, TSD_LIC, TSD_GET,
   'samples/upstream_tsd_placement_detail_e3_placement_match_head.csv', '只涵蓋 E3 出現過的公司。', 'A 上游未用'),
 S('up_mops_news', '公開資訊觀測站重大訊息主旨（全歷史）', TSD + '/tree/main/data/mops/news', '一年一檔：日期、時間、代號、主旨。上市＋上櫃。', '1998', '2026', '28 年', True, False, TSD_LIC, TSD_GET, None,
   '本機只衍生過 2020-10 以前的上市部分；上游是全期全市場。mops_ezsearch（2015～2020 原始欄位含公告類別）可交叉核對。', 'A 上游部分用過', used='部分用過（o_cb_board_runup、s118 只用到片段）'),
 S('up_early_daily', '2004～2014 日 K、除權息、法人金額、融資（上游 data/early/*）', TSD + '/tree/main/data/early', '2015 年以前的上市日 K（2004-02-11 起）、除權息（2003 起）、月營收（2003 起）、上櫃融資（2007-07 起）。', '2004-02', '2014-12', '11 年', True, False, TSD_LIC, TSD_GET, None,
   'early/daily 與 early/reduce 本機程式沒直接讀過；raw/pre2015 是另一份 2015 前面板，兩者可互相核對。', 'A 上游未用'),
 S('up_pricelimit', '每日漲跌停價（上市 pricelimit、上櫃 otcpricelimit）', TSD + '/tree/main/data/universe/pricelimit', '每天每檔的漲停價、跌停價（官方參考價算出）。', '2015-01-05', '2026-12-04', '12 年', True, False, TSD_LIC, TSD_GET, None,
   '回測「開盤漲停買不到」目前用日 K 的 limit 註記；這張可以做精確的「離漲停還有幾檔」。', 'A 上游未用'),
 S('up_ndc_turnover', '景氣對策信號（ndc_signal）、市場成交值周轉（market_turnover）、台灣市場制度變更紀錄（tw_regime_log）', TSD + '/tree/main/data/meta/ndc_signal', '月頻景氣燈號分數；上市／上櫃每日成交值周轉；制度變更日期表（漲跌幅、當沖、交易稅等）。', '依檔案', '2026', '長（景氣燈號為數十年月資料，未逐一驗證）', True, False, TSD_LIC, TSD_GET, None,
   '景氣燈號每月 27 日左右公布上月，有修正值——只能用當時公布的版本。', 'A 上游未用'),
 S('up_stocks_per_stock', '逐股長表（data/stocks、stocks_inst、stocks_margin、stocks_per、adj）', TSD + '/tree/main/data/stocks_inst', '與 universe/* 同內容、改成一檔股票一個檔。', '同 universe', '2026-12', '同 universe', True, False, TSD_LIC, TSD_GET, None, '內容與已用的 universe/* 重複，沒有新資訊；只在需要單一股票長序列時省事。', 'A 上游未用（重複）'),
 S('up_crypto', '加密貨幣永續合約、資金費率（data/crypto*）', TSD + '/tree/main/data/crypto', 'BTC 等永續合約 K 線、標記價、資金費率。', '2019', '2026', '7 年', True, False, TSD_LIC, TSD_GET, None, '與台股策略無直接關係，列出備查。', 'A 上游未用'),

 # ---------- B. 官方 OpenAPI（為自動存取設計） ----------
 S('twse_openapi', '證交所 OpenAPI', 'https://openapi.twse.com.tw/v1/swagger.json', '143 個端點：每日行情、本益比、融資券、外資類股持股比、內部人事前申報日報、董監持股餘額、權證每日成交、處置／注意、除權息預告、財報彙總、股利分派、大股東名單等。',
   '最新一天', '最新一天', '無歷史（全部端點沒有日期參數）', True, False, OFFI, 'curl -s https://openapi.twse.com.tw/v1/opendata/t187ap12_L', 'samples/twse_openapi_insider_predeclare_latest.json',
   '只能從今天開始每天存一份累積。端點全表在 openapi_endpoints.json。', 'B 官方 OpenAPI', used='部分（上游倉庫每天在抓其中幾個）'),
 S('tpex_openapi', '櫃買中心 OpenAPI', 'https://www.tpex.org.tw/openapi/swagger.json', '225 個端點：上櫃行情、三大法人、融資券、借券、當沖統計、外資持股比例排行（逐股）、鉅額、權證、可轉債券商買賣日報、興櫃、指數成分、債券發行資料（含轉換債發行條件 bond_ISSBD5_data）。',
   '最新一天', '最新一天', '無歷史', True, False, OFFI, 'curl -s https://www.tpex.org.tw/openapi/v1/tpex_3insti_qfii', None, '外資持股比例逐股排行（tpex_3insti_qfii）與轉換債發行資料是研究缺的；歷史要走櫃買網站的日期查詢（見 tpex_site_hist）。', 'B 官方 OpenAPI'),
 S('taifex_openapi', '期交所 OpenAPI', 'https://openapi.taifex.com.tw/swagger.json', '135 個端點：期貨／選擇權每日行情、選擇權每日 Delta、Put/Call 比、三大法人（總表、分契約、買賣權分計）、大額交易人未沖銷、個股期貨交易量、最後結算價、保證金、每筆成交（當日）。',
   '最新一天', '最新一天', '無歷史', True, False, OFFI + '；期交所另有使用條款 https://www.taifex.com.tw/cht/edu/userTerms', 'curl -s https://openapi.taifex.com.tw/v1/OpenInterestOfLargeTradersFutures',
   'samples/taifex_openapi_largetrader_latest_head.json', '選擇權每日 Delta（DailyOptionsDelta，約 9,300 列／天）官網沒有長歷史下載，建議從今天起每天存。', 'B 官方 OpenAPI'),
 S('taifex_datagov', '期交所 data_gov 開放資料 CSV', 'https://www.taifex.com.tw/data_gov/taifex_open_data.asp?data_name=PutCallRatio', '與 OpenAPI 同一批資料的 CSV 版；Put/Call 比回最近約一個月。', '近一個月', '最新', '約一個月', True, False, OFFI,
   'curl -s "https://www.taifex.com.tw/data_gov/taifex_open_data.asp?data_name=<名稱>"', 'samples/taifex_opendata_PutCallRatio_latest.csv', '', 'B 官方開放資料'),
 S('datagov', '政府資料開放平臺（data.gov.tw）資料集目錄', 'https://data.gov.tw/datasets/export/csv?type=dataset&order=pubdate&qs=dtid%3A11549', '全平臺 52,839 個資料集目錄（一次匯出 69MB，已解析後刪除原檔）。證期局 752 個資料集，下載網址指向：mopsfin.twse.com.tw 151、tpex 142、taifex 112、opendata.tdcc.com.tw 86、stat.fsc.gov.tw 77、twse 36、sitca 9。',
   '—', '—', '目錄本身無歷史；各資料集多為最新一期', True, False, '政府資料開放授權條款第 1 版', 'curl -s -o catalog.csv "<網址>"；再跑 parse_datagov_catalog.py', 'datagov_finance_datasets.json（1,281 個金融相關資料集的名稱、網址、更新頻率、授權）',
   '/api/v2/rest/dataset 回 405（不給 GET）；匯出網址可用。注意：這個匯出不管參數都回整份 69MB，不要重複抓。', 'B 官方開放資料'),
 S('mops_opendata', '公開資訊觀測站開放資料 CSV（mopsfin.twse.com.tw/opendata）', 'https://mopsfin.twse.com.tw/opendata/t187ap03_L.csv', '公司基本資料、月營收、財報彙總、董監持股、內部人申報、股利等 151 個 CSV。',
   '—', '—', '最新一期', False, True, OFFI, '（本環境被擋）改用 openapi.twse.com.tw/v1/opendata/<同名> 取同一份資料', None, '回 947 bytes 的「因為安全性考量，您所執行的頁面無法呈現」擋阻頁。同名資料集在證交所／櫃買 OpenAPI 都有，從那邊拿。', 'B 官方開放資料'),
 S('twse_site_hist', '證交所網站歷史查詢（www.twse.com.tw/rwd/...?date=）', 'https://www.twse.com.tw/rwd/zh/dayTrading/TWTB4U?date=20170103&response=json', '各種盤後報表帶日期的歷史查詢（當沖 2014 起、外資持股、借券、鉅額等）。',
   '各表不同', '最新', '長', False, True, OFFI, '（本環境被擋）', None, '回 307＋安全性擋阻頁。照規定不重試、不繞過。上游倉庫在別的環境抓得到並每天更新，需要的表請上游加，或由產品擁有者在自己電腦下載。2016～2019 當沖資料因此在本環境補不到。', 'B 官方網站'),
 S('tpex_site_hist', '櫃買網站歷史查詢與靜態檔', 'https://www.tpex.org.tw/storage/bond_zone/tradeinfo/cb/2018/201801/RSta0113.20180102-C.csv', '可轉（交）換公司債每日行情（等價／議價：收市、開高低、筆數、單位、金額、均價、明日參考價與漲跌停價）；一個交易日一個 CSV。',
   '2018-01-02 已驗證（更早未驗證）', '最新', '≥ 8 年', True, False, OFFI, 'curl -s -o cb_YYYYMMDD.csv "https://www.tpex.org.tw/storage/bond_zone/tradeinfo/cb/<西元年>/<年月>/RSta0113.<YYYYMMDD>-C.csv"；編碼 cp950',
   'samples/tpex_cb_daily_quote_2018-01-02.csv', '一天約 450 列、40KB；全歷史約 2,000 多個請求（間隔 3 秒約 2 小時）。上櫃當沖歷史查詢（/www/zh-tw/intraday/stat）試了一次回「參數輸入錯誤」，正確參數未確認。', 'B 官方網站'),
 S('taifex_site_hist', '期交所網站歷史資料下載', 'https://www.taifex.com.tw/cht/3/futDataDown', '（1）期貨每日行情 futDataDown：全商品含個股期貨，有交易時段欄（一般／盤後＝夜盤）、結算價、未沖銷量；（2）選擇權每日行情 optDataDown：逐履約價、買賣權、週選；（3）大額交易人未沖銷 largeTraderFutDown／largeTraderOptDown；（4）三大法人各種表；（5）最後結算價。',
   '期貨 1998-07、選擇權 2001-12（官方起始；本次驗證 2015-01）', '最新', '期貨 28 年、選擇權 25 年', True, False, OFFI + '；期交所使用條款', 'curl -s -d "down_type=1&commodity_id=TX&queryStartDate=2015/01/05&queryEndDate=2015/01/16" https://www.taifex.com.tw/cht/3/futDataDown（cp950；單次查詢區間不可超過一個月）',
   'samples/taifex_fut_daily_TX_2015-01.csv、taifex_opt_daily_TXO_2015-01-05_head.csv、taifex_largetrader_fut_2015-01_head.csv', '期貨席（raw/ext_taifex/fetch_taifex.py）已在抓。該席紀錄顯示三大法人下載只給最近 3 年（更早回「查無資料」）；本機 chijiun/tx-flow-trend-backtest 有 2018-06 起的法人表可補。大額交易人兩週就 10,305 列（全商品），抓的時候只留需要的商品。', 'B 官方網站'),
 S('tdcc_opendata', '集保結算所開放資料', 'https://opendata.tdcc.com.tw/getOD.ashx?id=2-41', '86 個資料集：集保戶股權分散表（1-5，已用）、ETF 集保月分析（2-41：每檔 ETF 月底保管數、集保戶數）、私募登錄、基金淨值等。',
   '最新一期', '最新', '無歷史（每期覆蓋）', True, False, OFFI, 'curl -s "https://opendata.tdcc.com.tw/getOD.ashx?id=2-41"', 'samples/tdcc_etf_monthly_2-41.csv', 'ETF 受益人數月變化可當散戶熱度指標，但只能從現在開始累積。', 'B 官方開放資料'),
 S('fsc_stat', '金管會統計資料庫 API', 'https://stat.fsc.gov.tw/api/v1/public/datasets/129360/export', '77 個證期局統計表：外資持有股票占總市值比重、借券統計、期貨選擇權交易概況等（多為月／年彙總）。', '依表', '最新', '彙總層級，非逐股', True, False, '政府資料開放授權條款第 1 版',
   'curl -s https://stat.fsc.gov.tw/api/v1/public/datasets/<編號>/export', 'samples/fsc_foreign_mktcap_share.csv', '129360 只回最新一筆公告。', 'B 官方開放資料'),
 S('sitca_nav', '投信投顧公會：境內基金每日淨值', 'https://www.sitca.org.tw/MemberK0000/F/03/nav.csv', '所有境內基金（含 ETF）當日淨值、漲跌。', '最新一天', '最新一天', '無歷史', True, False, '政府資料開放授權條款第 1 版', 'curl -s https://www.sitca.org.tw/MemberK0000/F/03/nav.csv',
   None, '這是目前唯一找到能自動拿 ETF 官方淨值的端點；歷史淨值／折溢價沒有公開整批來源，只能從今天起每天存。', 'B 官方開放資料'),

 # ---------- C. GitHub 公開倉庫（新找到的） ----------
 S('gh_cast_data', 'jap963852741/Cast_Data（期交所期貨、選擇權每日行情年檔）', 'https://github.com/jap963852741/Cast_Data', 'csv_to_txt/<年>_fut.csv 1998～2019（期貨每日行情，全商品）；option_csv/<年>_opt*.csv 2001～2018（選擇權每日行情）。欄位與期交所官方下載相同。',
   '1998-07-21', '2019（期貨）／2018（選擇權）', '21 年', True, False, '未標授權（內容為期交所公開資料的轉存）', 'git clone --filter=blob:none --no-checkout --depth 1 https://github.com/jap963852741/Cast_Data；git show HEAD:csv_to_txt/1998_fut.csv',
   'samples/github_jap963852741_Cast_Data_1998_fut.csv', '最後更新 2022-01-30，232MB。用途：當官方下載的第二來源做核對，或省下 1998～2018 的官方請求數。未標授權，只自用核對、不轉散布。', 'C GitHub'),
 S('gh_auto_crawler', 'alextixu/auto_crawler_tw_stock（券商分點買賣日報爬蟲）', 'https://github.com/alextixu/auto_crawler_tw_stock', '程式為主；output/ 只有少數幾檔範例 CSV。', '—', '2026-08', '無（只有範例）', True, False, 'MIT', 'git clone --filter=blob:none --no-checkout --depth 1 …', None, '分點資料的官方來源（證交所 bsr）要過驗證碼，照規定不碰；這個倉庫沒有歷史資料可拿。', 'C GitHub'),
 S('gh_broker_corr', 'tw-lws/StockBrokerPriceCorrelation', 'https://github.com/tw-lws/StockBrokerPriceCorrelation', '分點進出樣本：只有 0050 與 2023-11-15～2023-12-15 一個月。', '2023-11-15', '2023-12-15', '1 個月', True, False, '未標', '同上', None, '歷史太短，不能用。', 'C GitHub'),
 S('gh_taifex_misc', '其他期交所相關倉庫（Andrew810523/taifex-data、zzac9ej/TAIFEX-Data-Analysis、hisopfun/Taifex_Time_Sales_data、MaxChiu1122/Delta_Hedging_Strategy）', 'https://github.com/Andrew810523/taifex-data',
   '分別是：最新籌碼 JSON 網頁、每日未平倉圖片（2026 年）、單日（2021-07-26）每筆成交壓縮檔、避險回測的處理後資料。', '—', '—', '皆無可用長歷史', True, False, '未標／MIT', '—', None, '看過目錄樹，不值得掛。', 'C GitHub'),
 S('gh_warrant', '權證倉庫（wky312/twse-warrant-analyzer、bamboo-trade-bot/taiwan-warrant-analytics）', 'https://github.com/wky312/twse-warrant-analyzer', '權證分析程式與少量匯出檔，沒有逐日歷史。', '—', '2026', '無', True, False, '未標', '—', None, '權證逐日歷史沒有找到公開倉庫；證交所 OpenAPI t187ap42_L（每日成交）可從今天起累積。', 'C GitHub'),
 S('gh_search_empty', 'GitHub 搜尋無結果的主題', 'gh api -X GET search/repositories', '外資持股比例、內部人申報、ETF 淨值折溢價歷史、分鐘 K 歷史、台股每日資料庫：18 個關鍵字搜尋，沒有找到比既有上游倉庫更長、更完整的公開資料倉庫。', '—', '—', '—', True, False, '—',
   "gh api -X GET search/repositories -f q='<關鍵字>'", None, '限制：本環境的 gh api 只能用搜尋；讀其他倉庫內容的 API 被限制（要走 git clone）。搜尋一次只看前 30 筆、依更新時間排序，可能漏掉舊而大的倉庫。', 'C GitHub'),

 # ---------- D. 國外公開市場資料 ----------
 S('fred', 'FRED（美國聖路易聯準銀行）', 'https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10&cosd=2000-01-01', '每日：美債殖利率 DGS2／DGS10（1962 起）、VIXCLS（1990 起）、NASDAQCOM（1971 起）、SP500（只給最近 10 年）、美元兌台幣 DEXTAUS、美元指數等。一次可帶多個代號（回 zip）。',
   '1962', '2026-12-03', '數十年', True, False, 'FRED 使用條款：可免費使用，個別序列版權屬原提供者（S&P、Cboe 序列不得轉散布）', 'curl -s "https://fred.stlouisfed.org/graph/fredgraph.csv?id=<代號>&cosd=2000-01-01"',
   'samples/fred_DGS10_2000_2026.csv、fred_multi_daily.csv、fred_SP500_NASDAQCOM_VIXCLS_DEXTAUS_DGS2_DGS10_close.csv', '不用金鑰。SP500 只有 10 年；匯率序列每週才更新一次。', 'D 國外'),
 S('cboe_vix', 'Cboe VIX 歷史', 'https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv', 'VIX 每日開高低收。', '1990-01-02', '最新', '36 年', True, False, 'Cboe 網站條款（自用）', 'curl -sL <網址>（會轉址一次）', 'samples/cboe_vix_history_1990_2026.csv', '', 'D 國外'),
 S('finmind_us', 'FinMind 公開 API：USStockPrice', 'https://api.finmindtrade.com/api/v4/data?dataset=USStockPrice&data_id=%5ESOX&start_date=2016-01-01', '美股與指數日 K（開高低收、還原收盤、量）：已驗證 ^SOX 費半 2016；可用同一資料集取 TSM、UMC、ASX 等 ADR 與 ^GSPC、^IXIC。',
   '2016-01-04 已驗證', '最新', '≥ 10 年', True, False, 'FinMind 免費層：不帶金鑰每小時 300 次；資料來源為公開行情，僅研究自用', 'curl -s "https://api.finmindtrade.com/api/v4/data?dataset=USStockPrice&data_id=TSM&start_date=2010-01-01"',
   'samples/finmind_USStockPrice_SOX_2016Q1.json', '免費層拿不到的：TaiwanStockConvertibleBondDaily（可轉債日行情，回 400 要升級），照規定不繞。籌碼席也在用 FinMind 抓外資持股（共用每小時額度，注意別互撞）。', 'D 國外'),
 S('us_treasury', '美國財政部每日殖利率曲線', 'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/2025/all?type=daily_treasury_yield_curve&field_tdr_date_value=2025&page&_format=csv', '1 個月到 30 年各天期每日殖利率，一年一檔。', '1990', '最新', '36 年', True, False, '美國政府公開資料（公有領域）', 'curl -s "<網址，把 2025 換成年份>"', 'samples/us_treasury_yield_curve_2025.csv', '', 'D 國外'),
 S('frankfurter', 'Frankfurter 匯率 API（歐洲央行參考匯率）', 'https://api.frankfurter.app/2015-01-01..2015-03-31?from=USD&to=TWD,JPY,CNY', '每日參考匯率，可換算美元兌台幣、日圓、人民幣。', '1999', '最新', '27 年', True, False, '開源服務，資料為歐洲央行公開參考匯率', 'curl -sL "<網址>"（會轉址一次）', 'samples/frankfurter_usd_twd_jpy_cny_2015Q1.json',
   '歐洲央行參考匯率是歐洲時間 14:15 左右定價（台北晚上），不是台北收盤價。歐洲央行原始檔 eurofxref-hist.zip 也連得上（645KB）。', 'D 國外'),
 S('stooq', 'Stooq 歷史行情 CSV', 'https://stooq.com/q/d/l/?s=%5Espx&i=d', '美股指數、個股、期貨日 K。', '—', '—', '長', False, False, '—', '（連不上）', None, '連線沒有回應（HTTP 000），沒有重試。', 'D 國外'),
 S('yahoo', 'Yahoo Finance chart API', 'https://query1.finance.yahoo.com/v8/finance/chart/%5ESOX', '全球行情日 K 與分鐘 K。', '—', '—', '長', False, True, '—', '（被擋）', None, '回 429 Too Many Requests（Edge 層擋），照規定不重試。', 'D 國外'),
 S('nasdaq_api', 'Nasdaq 官網歷史行情 API', 'https://api.nasdaq.com/api/quote/TSM/historical', '美股個股歷史日 K。', '—', '—', '10 年', False, False, '—', '（連不上）', None, '連線沒有回應（HTTP 000），沒有重試。', 'D 國外'),
]

# ---------- 前 10 名 ----------
TOP = [
 ('up_insider_predeclare', '內部人事前申報轉讓（2003～2026，上游已有）', 9, '23 年', '易（已在 raw/ext_ownership）',
  ['短線：申報「一般交易」賣出且股數占日均量很高的股票，申報後 1～10 天是否偏弱（可當 SURGE 之外的避開名單，或放空候選的觀察題）。',
   '短線：贈與、信託（不是真的賣）與一般交易分開看——市場是否把贈與也誤當利空，之後反彈。',
   '波段：連續多位內部人同月申報 vs 長期沒有任何申報的公司，之後 20～60 天報酬差。',
   '波段：申報有效期滿「未轉讓完」（unfinished 欄）＝內部人嫌價格低，是不是偏多訊號。',
   '期貨：全市場申報金額的月合計當大盤過熱指標（內部人集體賣），配台指期減碼。'],
  '資料日＝申報日 declare_date；申報當天傍晚後才在公開資訊觀測站看得到，保守用次一交易日開盤起算。申報後第 3 天起才能開始轉讓。',
  '（1）上游檔是「月彙總表」事後整理的，同一筆申報若事後更正（change_note 欄），表上是更正後的樣子；（2）valid_start／valid_end 是事後也看得到的欄，不能拿「實際有沒有賣完」當進場條件；（3）同一代號轉市場會分屬兩個 market，合併時別重複算。'),
 ('up_insider_holding', '董監持股水準與質押比月報（2006～2026，上游已有）＋質押／轉讓大額事件', 8, '20 年', '易',
  ['波段：董監持股比連續 3 個月增加 vs 減少（典型內部人因子），按市值分組看 1～3 個月報酬。',
   '波段：質押比突然上升或很高（> 50%）的公司，之後的下跌風險與斷頭賣壓（可做 SURGE 的排除條件測試）。',
   '波段：董監持股不足法定成數（OpenAPI t187ap08 可每日累積）＝被迫回補買進。',
   '短線：質押解除（IRB200）大額事件後 5～20 天。',
   '期貨：全市場平均質押比的變化當系統性槓桿風險指標，高檔時降低台指期多單。'],
  '資料月 data_ym 的月報在次月 15 日前後申報、之後才發布；一律用檔內 published 欄（實際發布日）的次一交易日。',
  '（1）不能用「資料月月底」當可用日——樣本顯示 2015-01 的資料 2015-02-24 才發布，晚了將近兩個月；（2）早年 published 欄若缺，保守用次月月底；（3）不含金控子公司；（4）下市公司是否完整要先稽核（存活者偏誤）。'),
 ('taifex_site_hist', '期交所期貨每日行情（1998～，含 2017-05 起夜盤時段與全部個股期貨）', 8, '28 年', '中（一次一個月，期貨席已在抓）',
  ['期貨：日盤收盤→夜盤→次日開盤的跳空與延續／反轉（夜盤漲跌幅對次日日盤的預測力）。',
   '期貨：近月與次月價差、正逆價差極端值後的均值回歸（接 s126_tx_extreme_basis，改用官方全期資料重做）。',
   '期貨：結算日前後（每月第三個週三）效應、結算價與收盤價的偏離。',
   '短線：個股期貨未平倉量暴增＋股價突破——有槓桿資金進場的股票隔日與 5 日表現。',
   '波段：個股期貨相對現貨的折溢價（除息前逆價差）當法人預期指標；個股期貨上市名單本身是「可放空、流動性好」的股票池。'],
  '日盤資料當天 13:45 收盤、約 15:00 後公布；夜盤（15:00～次日 05:00）在期交所檔案裡歸屬「次一交易日」，交易日期欄是歸屬日不是實際發生日。',
  '（1）夜盤列的日期是次一交易日——拿它預測「當天」日盤等於偷看；要用「前一晚夜盤」必須確認它在日盤開盤前已結束（是的，05:00 結束）；（2）結算價在收盤後才定；（3）連續月要自己接，換月日不能用到事後才知道的成交量；（4）個股期貨遇除權息會調整契約（另有調整表）。'),
 ('taifex_opt', '期交所選擇權每日行情（2001～，逐履約價）→ 自算隱含波動、偏斜、最大未平倉履約價', 8, '25 年', '中（檔大：一天 600～數千列）',
  ['期貨：自算的台指隱含波動指數（台版 VIX）高低分位→隔日／隔週台指期方向與波動策略。',
   '期貨：買賣權隱波偏斜（賣權比買權貴多少）極端值當恐慌指標做反向。',
   '期貨：最大未平倉履約價（支撐／壓力）與結算日「釘住」效應。',
   '短線：隱波急升日之後，高 beta 小型股（SURGE 類型）的隔日開盤風險——可當 SURGE 的進場日風險旗標。',
   '波段：隱波期限結構（近月高於遠月＝倒掛）出現後，動能股 20 日報酬是否變差。'],
  '同期貨：當天收盤後約 15:00～16:00 公布；夜盤列歸屬次一交易日。',
  '（1）自算隱波要用當時的無風險利率、剩餘天數與「同一時點」的期貨價，不能拿收盤後的結算價配盤中成交；（2）深價外合約成交稀少、收盤價是舊價，要用最後買賣價中點或剔除；（3）週選擇權 2012-11 才有、之後加掛規則變過多次，跨期比較要分段；（4）本機已有的 taifex_pcr 只有總量，這裡才是逐履約價。'),
 ('taifex_large', '期交所大額交易人未沖銷部位（前五大／前十大，分特定法人）', 6, '約 22 年（2004 起；已驗證 2015）', '中',
  ['期貨：前十大特定法人淨多空部位變化 vs 隔日～隔週台指期（比三大法人表更集中、歷史更長，三大法人官方只給 3 年）。',
   '期貨：前五大與前十大的差＝第 6～10 名的部位，市場集中度變化當轉折訊號。',
   '期貨：近月 vs 全部月份的大額部位差（換月意圖）。',
   '短線：個股期貨的大額交易人集中度飆高的股票，隔日現貨表現。',
   '波段：大額交易人淨空單持續累積期間，高融資小型股是否更容易回檔（做 SURGE 的大盤濾網對照組）。'],
  '當天收盤後公布（約 15:00～16:00），次一交易日開盤可用。',
  '（1）只算日盤結束時的部位；（2）「特定法人」定義與揭露商品範圍歷年有擴充，早年沒有個股期貨；（3）檔案含全部商品（兩週 10,305 列），篩選時用商品代號不要用中文名（改過名）。'),
 ('usmkt', '美股與國際市場日資料：費半、那斯達克、VIX、美債殖利率、匯率、台積電 ADR', 8, '10～36 年', '易（FRED、Cboe、FinMind、美國財政部都連得上）',
  ['短線：前一晚費半／台積電 ADR 漲跌幅 → 台股電子股隔日開盤跳空後是延續還是回補（SURGE 進場日要不要避開大跳空）。',
   '短線：ADR 相對台北收盤的溢價變化當外資隔日買賣超的領先指標。',
   '波段：VIX 分位、美債 10 年減 2 年利差、美元兌台幣趨勢當大盤風險開關，對動能策略的回撤有沒有幫助。',
   '期貨：美股收盤到台指期夜盤收盤已反映多少？剩下的在日盤開盤是否可預測（夜盤效率檢定）。',
   '期貨：台幣急貶日後的台指期表現（外資匯出）。'],
  '美股日期 D 的收盤是台北時間 D+1 的 04:00（夏令）或 05:00（冬令）——台北 D+1 開盤前可得；所以對齊規則是「美股 D 日 → 台股 D+1 交易日」，遇台灣假日要往後找下一個台股交易日，遇美國假日則沒有新資訊。',
  '（1）最常見的錯：把同一個日曆日的美股與台股併在一起＝偷看 15 小時後的資料；（2）FRED 的 SP500 只有近 10 年，更早要用 NASDAQCOM 或 FinMind；（3）還原收盤價（Adj_Close）是事後調整過的，算當日漲跌幅沒問題，但不能拿價位絕對值當訊號；（4）歐洲央行匯率是台北晚上定價，不能當台北當天收盤前已知；（5）夏令／冬令時間切換日；（6）FRED 匯率序列每週才發布一次，實盤拿不到當天值。'),
 ('up_foreign_holding', '外資持股比例：月底逐股（2004～，上游已有）＋櫃買逐日排行（籌碼席在抓）', 6, '22 年（月頻）', '易',
  ['波段：外資持股比 3～6 個月上升幅度當慢速籌碼因子（與已用過的買賣超流量不同：這是存量）。',
   '波段：外資持股比接近上限或「尚可投資比例」很低的股票（買不動了）之後表現。',
   '波段：外資持股從極低（< 3%）開始爬升的小型股＝被外資「發現」，是否領先股價。',
   '短線：月底快照與自己用每日買賣超累加值的差異（借券回補、匯撥）異常大的股票。',
   '期貨：全市場外資持股市值比的月變化 vs 台指期月報酬（配 fsc_stat 的官方總表核對）。'],
  '月底最後一個交易日的快照，當天晚上公布，次一交易日可用。',
  '（1）是月頻，不能內插成逐日再當每日訊號；（2）上游檔 2024-08 那段曾被擋後補抓，用前先對 fsc_stat 總表稽核一次；（3）last_report_date 欄顯示有些公司的數字是更早申報的舊值。'),
 ('up_events', '事件表：現增／可轉債決議、公開收購、經營權變動、私募（1999～）＋重大訊息主旨全歷史（1998～）', 7, '27 年', '易（上游已有；分類規則已寫死並附 50 則人工核對）',
  ['短線：公開收購首次宣告後，市價與收購價的價差收斂（套利型，持有到期滿）。',
   '短線：可轉債發行決議前 20 天的股價拉抬與決議後的回落（接 o_cb_board_runup，用全期全市場重做）。',
   '波段：現金增資決議後 60～250 天的長期弱勢（文獻上的增資後表現不佳），當 SURGE 的排除條件。',
   '波段：私募引進策略投資人（placement_detail 有對象與價格）後的 3～12 個月。',
   '波段：用重大訊息主旨全歷史建新事件：庫藏股、減資、董監改選、股利決議日、澄清媒體報導——每種都是一題。',
   '期貨：全市場每月現增＋可轉債決議件數當籌資熱度（市場過熱）指標。'],
  '有發布日與時間：盤中發布（09:00～13:30）當天可反應；盤後或晚上發布，最早次一交易日開盤。',
  '（1）time 欄 ≥ 13:30 一律算次日；（2）ipo=1 的現增是上市前承銷，要排除；（3）公開收購的 outcome（成功／失敗）是事後才知道的欄，不能當進場條件；（4）follow-up 公告不是新事件（followup=0 才是）；（5）事件表由主旨關鍵字分類，漏收與誤收率見各 README 的 50 則核對。'),
 ('tpex_cb', '櫃買可轉債每日行情（靜態 CSV，一天一檔；已驗證 2018）', 6, '≥ 8 年', '中（約 2,000 多個請求，慢慢抓兩小時）',
  ['短線：可轉債價格 < 100（跌破面額）的公司——債市先反映信用疑慮，股票隔週表現。',
   '短線：可轉債溢價率極低且成交量放大＝有人買債轉股套利，現股賣壓。',
   '波段：可轉債接近賣回日／到期日且價格在賣回價附近 → 公司有拉抬股價促轉換的動機（配 tpex_openapi 的 bond_ISSBD5_data 發行條件）。',
   '波段：可轉債掛牌首日漲幅當市場對該公司熱度的指標。',
   '期貨：全市場可轉債平均價格當小型股信用氣氛指標。'],
  '當天收盤後公布；檔內的「明日參考價、明日漲跌停價」是給次一交易日用的。',
  '（1）轉換價會隨除權息與反稀釋調整，要用當時的轉換價，發行資料 OpenAPI 只給「現在」的值——歷史轉換價要從重大訊息找或從今天開始每天存；（2）很多可轉債一天沒有成交（收市欄空白），不能拿前幾天的舊價當今天的價；（3）2018 以前的檔名規則未驗證。'),
 ('up_macro_regime', '大盤慢變數：景氣對策信號、市場周轉、每日漲跌停價、制度變更日期表（上游已有、沒用過）', 5, '12 年～數十年', '易',
  ['期貨：景氣燈號分數由低轉升／由高轉降時的台指期中期方向（月頻，交易次數少，只當濾網）。',
   '波段：全市場周轉率極高（過熱）之後，動能策略的回撤機率。',
   '短線：用每日漲跌停價算「收盤離漲停不到 1%卻沒鎖住」的股票隔日表現；「跌停打開」的反彈。',
   '短線：回測成交可行性改用官方漲跌停價（取代日 K 的 limit 註記），重算 SURGE 的「開盤漲停不買」影響。',
   '波段：制度變更日（漲跌幅 7%→10%、當沖降稅）前後策略績效是否斷層——檢查既有結論有沒有跨制度失效。'],
  '景氣燈號每月 27 日左右公布上月；周轉率當日盤後；漲跌停價是前一交易日收盤後就確定。',
  '（1）景氣燈號有回溯修正，只能用當時公布的版本（上游檔是否保留初值要先確認）；（2）制度變更表是事後整理的，拿來「分段檢定」可以，拿來當訊號不行。'),
]

BLOCKED = [
 ('證交所網站歷史查詢 www.twse.com.tw/rwd/…', '被擋', '回 307 與「因為安全性考量，您所執行的頁面無法呈現」擋阻頁（網站防護）。影響：2016～2019 當沖、逐日外資持股、借券歷史等在本環境補不到。'),
 ('公開資訊觀測站開放資料 mopsfin.twse.com.tw/opendata/*.csv', '被擋', '同樣的安全性擋阻頁。替代：同名資料在證交所／櫃買 OpenAPI 連得上（只有最新一期）。'),
 ('Yahoo Finance chart API', '被擋', 'HTTP 429（邊緣節點限流）。替代：FRED、Cboe、FinMind。'),
 ('Stooq', '連不上', '連線無回應（HTTP 000）。'),
 ('Nasdaq 官網 API', '連不上', '連線無回應（HTTP 000）。'),
 ('data.gov.tw /api/v2/rest/dataset', '不支援', 'HTTP 405；改用資料集匯出網址可拿到整份目錄。'),
 ('FinMind 可轉債日行情（TaiwanStockConvertibleBondDaily）', '需付費層', 'HTTP 400「Your level is free」。替代：櫃買靜態 CSV。'),
 ('證交所分點進出（bsr）', '未探測', '官方頁面要輸入驗證碼，照底線不碰；GitHub 上也沒有找到有歷史的公開倉庫。分點資料目前沒有合規來源。'),
 ('GitHub REST API 讀其他倉庫內容', '受限', '本環境 gh api 只開放搜尋；看倉庫目錄要用 git clone --filter=blob:none --no-checkout（可行）。'),
 ('櫃買上櫃當沖歷史查詢', '參數未確認', '試一次回「參數輸入錯誤」，沒有再試。'),
]

GAPS = [
 'ETF 歷史淨值與折溢價：沒有公開整批來源。只能從今天起每天存投信投顧公會 nav.csv（淨值）配日 K 收盤自己算。',
 '2024 年以前的分鐘 K：沒有找到公開來源。',
 '券商分點進出：官方要驗證碼，無合規來源。',
 '2016～2019 當沖：證交所網站在本環境被擋；請上游倉庫補，或由產品擁有者在自己電腦下載。',
 '選擇權隱含波動：沒有現成的，但逐履約價每日行情（2001 起）連得上，可以自己算。',
 '權證逐日歷史：只有最新一天（OpenAPI），可從今天起累積。',
 '股東會日、董監改選日的完整表：沒有現成的，可從重大訊息主旨全歷史（上游 data/mops/news）用關鍵字建。',
]

def main():
    json.dump({'id': 'DATA-01', 'written_at': PROBED,
               'probe_rules': '每個來源只做 1～2 次探測、間隔 ≥ 3 秒；被擋就記錄、不重試、不繞過、不偽裝；沒有送出任何個人資料。',
               'sources': SRC, 'blocked_or_unreachable': [dict(source=a, status=b, reason=c) for a, b, c in BLOCKED], 'gaps': GAPS,
               'top10': [dict(rank=i + 1, id=t[0], title=t[1], new_topics_score=t[2], history=t[3], difficulty=t[4], topics=t[5], timing=t[6], lookahead_traps=t[7]) for i, t in enumerate(TOP)]},
              open(os.path.join(HERE, 'sources.json'), 'w'), ensure_ascii=False, indent=1)
    up = json.load(open(os.path.join(HERE, 'upstream_tree.json')))
    L = []
    w = L.append
    w('DATA-01 資料來源地圖（稽核／資料席，2026-12-05）')
    w('=' * 60)
    w('這份文件回答：研究中心現在拿得到、但還沒用過的公開資料有哪些；各自能開什麼研究題目；怎麼拿；要小心什麼。')
    w('探測規則：每個來源只試 1～2 次、間隔 3 秒以上；被擋就記下來換下一個，沒有重試、沒有繞過、沒有送出個人資料。')
    w('機器可讀版：sources.json（外部來源）、upstream_tree.json（既有倉庫全路徑）、openapi_endpoints.json（三個官方 OpenAPI 的 503 個端點）、datagov_finance_datasets.json（政府開放平臺 1,281 個金融資料集）。樣本在 samples/。')
    w('')
    w('排序方法：新題目數（我列得出的不同題目數加上對短線／波段／期貨的涵蓋，1～10 分）× 歷史長度 × 取得難度（已在本機最好，其次官方可直接下載，再其次要抓很多次）。這是判斷，不是算式；分數只用來排先後。')
    w('')
    w('一、前 10 名')
    w('-' * 60)
    for i, t in enumerate(TOP):
        w(f'第 {i + 1} 名　{t[1]}')
        w(f'　題目分數 {t[2]}／10　歷史 {t[3]}　取得 {t[4]}')
        w('　可以做的題目：')
        for x in t[5]: w('　　- ' + x)
        w('　時點（資料日 → 公開可得日）：' + t[6])
        w('　偷看未來陷阱：' + t[7])
        s = [x for x in SRC if x['id'] == t[0]]
        if s:
            w('　怎麼拿：' + s[0]['fetch'])
            if s[0]['sample']: w('　樣本：' + s[0]['sample'])
        elif t[0] == 'taifex_opt':
            w('　怎麼拿：curl -s -d "down_type=1&commodity_id=TXO&queryStartDate=2015/01/05&queryEndDate=2015/01/06" https://www.taifex.com.tw/cht/3/optDataDown（cp950；一次最多一個月，建議一次幾天）')
            w('　樣本：samples/taifex_opt_daily_TXO_2015-01-05_head.csv（一天 657 列）；每日 Delta 最新版 samples/taifex_openapi_options_delta_latest_head.json')
        elif t[0] == 'taifex_large':
            w('　怎麼拿：curl -s -d "queryStartDate=2015/01/05&queryEndDate=2015/01/16" https://www.taifex.com.tw/cht/3/largeTraderFutDown（選擇權版 largeTraderOptDown）')
            w('　樣本：samples/taifex_largetrader_fut_2015-01_head.csv')
        elif t[0] == 'usmkt':
            w('　怎麼拿：FRED fredgraph.csv?id=<代號>；Cboe VIX_History.csv；FinMind USStockPrice（^SOX、TSM）；美國財政部年檔。指令見下方「全部來源」D 段。')
            w('　樣本：samples/fred_*.csv、cboe_vix_history_1990_2026.csv、finmind_USStockPrice_SOX_2016Q1.json、us_treasury_yield_curve_2025.csv')
        elif t[0] == 'up_events':
            w('　怎麼拿：' + TSD_GET + '；路徑 data/meta/seo_cb_events、takeover_events、placement_detail、data/mops/news')
            w('　樣本：samples/upstream_tsd_seo_cb_events_*、takeover_events_*、placement_detail_*')
        elif t[0] == 'tpex_cb':
            s = [x for x in SRC if x['id'] == 'tpex_site_hist'][0]
            w('　怎麼拿：' + s['fetch']); w('　樣本：' + s['sample'])
        elif t[0] == 'up_macro_regime':
            w('　怎麼拿：' + TSD_GET + '；路徑 data/meta/ndc_signal、market_turnover、tw_regime_log、data/universe/pricelimit、otcpricelimit')
        w('')
    w('注意：第 1、2、7、8 名的上游檔，籌碼席已經取回到 raw/ext_ownership/upstream_tsd/；第 3、4、5 名期貨席（raw/ext_taifex）正在抓；第 6 名美股席（raw/ext_usmkt）負責。研究席開題前先看 data_catalog/catalog.csv 有沒有現成的。')
    w('')
    w('二、全部外部來源（' + str(len(SRC)) + ' 個）')
    w('-' * 60)
    last = None
    names = {'A': 'A. 既有上游倉庫（jb7k6295r7-bot/tw-stock-data）裡還沒用過的表', 'B': 'B. 官方端點', 'C': 'C. GitHub 公開倉庫（這次新找的）', 'D': 'D. 國外公開市場資料'}
    for s in SRC:
        k = s['kind'][:1]
        if k != last:
            w(''); w(names[k]); last = k
        st = '連得上' if s['reachable'] else ('被擋' if s['blocked'] else '連不上')
        w(f"・{s['name']}［{st}］")
        w(f"　網址：{s['url']}")
        w(f"　內容：{s['content']}")
        w(f"　起訖：{s['first']} ～ {s['last']}（{s['history']}）　研究用過沒：{s['research_use']}")
        w(f"　授權：{s['license']}")
        w(f"　取得：{s['fetch']}")
        if s['sample']: w(f"　樣本：{s['sample']}")
        if s['note']: w(f"　備註：{s['note']}")
    w('')
    w('三、既有倉庫盤點摘要（細節在 upstream_tree.json）')
    w('-' * 60)
    r0 = up['repos'][0]
    dd = [e for e in r0['dirs'] if e['is_data']]
    w(f"官方上游倉庫 {r0['repo']}：{r0['total_files']} 個檔、{len(dd)} 個資料夾層級；其中 {sum(1 for e in dd if e['unused'])} 個資料夾本機研究程式沒有讀過。")
    w('判定方式：research/tw_stock_selection 下 2,900 多個 .py／.sh 裡有沒有出現該路徑字串（盤點腳本自己不算）。字串比對可能低估——有的研究先轉存再讀。')
    w('沒用過、且有研究價值的（檔數｜檔名推得的起訖）：')
    skip = ('crypto', 'manual_reduce', '_types', 'latest', 'capital/')
    for e in dd:
        if e['unused'] and not any(x in e['path'] for x in skip) and not e['path'].startswith('curated'):
            w(f"　{e['path']}｜{e['files']} 檔｜{e['first'] or '檔名無日期'} ～ {e['last'] or ''}")
    w('（curated/* 與 data/meta/* 同名資料夾內容相同，讀 data/meta 那份。）')
    w('')
    w('其他已掛的公開倉庫（restore_env.sh／data_sources.txt 共 35 個）：')
    for r in up['repos'][1:]:
        if r.get('missing_locally'):
            w(f"　{r['repo']}：本機沒有"); continue
        tag = '研究程式沒提過' if r['repo_referenced_by_code'] == 0 else f"{r['repo_referenced_by_code']} 支程式提過"
        w(f"　{r['repo']}｜{r['total_files']} 檔｜最後更新 {r['head_date']}｜{tag}｜資料夾 {r['data_dirs']} 個、沒用過 {r['unused_data_dirs']} 個")
    w('其中值得注意、還沒用過的：')
    w('　leochen0727/tdcc-weekly-report：data/warrant_daily、warrant_flow_by_stock（權證每日與依標的彙總，2026-05-22～2026-10-21，只有 5 個月）；data/futures_options/（Put/Call 比與期貨契約歷史彙總檔）；data/daily_price（2025-04 起）。歷史都短，只能當近期核對。')
    w('　cognitrek0901/chip-tracker：data/revenue（月營收 2021-09～2026-09 的 JSON，可當月營收第三來源核對）。')
    w('　hawan0228/fintech_ai：data/external/raw/per_pbr（113 檔個股本益比淨值比長序列）。')
    w('　sinotrade/shioaji-data：v1/tw/companies/json（1,991 檔公司基本資料）。')
    w('　wenchiehlee/python-actions.finmind：FinMind 各資料集的定期存檔（26 個資料夾、21 個沒用過），開新題前可先看這裡有沒有已經存好的。')
    w('　其餘沒被提過的倉庫（ptt、gooaye-notes、market-hotspot 等）是文字或他人回測輸出，不是原始市場資料。')
    w('　另：/home/user/trend-radar/trade-force-radar 是產品擁有者自己的倉庫，不在 data_sources.txt，未列入。')
    w('')
    w('四、連不上／被擋清單')
    w('-' * 60)
    for a, b, c in BLOCKED: w(f'・{a}［{b}］{c}')
    w('')
    w('五、目前仍然沒有合規來源的資料')
    w('-' * 60)
    for g in GAPS: w('・' + g)
    w('')
    w('六、建議（只建議，沒有動 restore_env.sh）')
    w('-' * 60)
    w('1. 從今天起每天存一份「只有最新一天」的官方端點，累積成歷史：期交所 DailyOptionsDelta、證交所 t187ap12_L／t187ap13_L（內部人日報）、t187ap42_L（權證每日成交）、櫃買 tpex_3insti_qfii（外資持股逐股）、bond_ISSBD5_data（轉換債條件）、投信投顧公會 nav.csv（ETF 淨值）、集保 2-41（ETF 受益人數）。合計 8 個請求／天。')
    w('2. jap963852741/Cast_Data 可考慮加進 data_sources.txt 當期貨／選擇權 1998～2018 的第二來源（未標授權，只自用核對）。要不要加由總監決定。')
    w('3. 證交所網站在本環境被擋的表（2016～2019 當沖、逐日外資持股），請上游倉庫維護者在能連的環境補，或產品擁有者自行下載後放進 raw/ext_twse_manual/。')
    w('4. 新資料啟用前照章程先稽核：內部人與外資持股用官方 OpenAPI 最新一天對上游檔的最新月份；期貨日行情用 Cast_Data 對官方下載。')
    w('')
    w('限制與沒做的事')
    w('・起訖日期：上游倉庫只由檔名推；官方下載只驗證了抽樣的那一小段（多為 2015-01 或 2018-01），「官方起始年」是官網說明的值，沒有逐年驗證。')
    w('・GitHub 搜尋只做了 18 個關鍵字、每個只看前 30 筆。')
    w('・沒有整批下載任何資料；樣本合計 1.8MB。')
    open(os.path.join(HERE, 'SOURCE_MAP.txt'), 'w', encoding='utf-8').write('\n'.join(L) + '\n')
    print('sources', len(SRC), 'top', len(TOP), 'lines', len(L))

main()
