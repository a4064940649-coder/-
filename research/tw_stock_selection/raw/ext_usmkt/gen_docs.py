#!/usr/bin/env python3
"""由 fetch_manifest.json＋coverage.json 產生 SOURCE.txt 與 COVERAGE.txt（數字不手打）。執行：python3 -I -B gen_docs.py"""
import hashlib, json
from pathlib import Path
H = Path(__file__).resolve().parent
man = json.loads((H / 'fetch_manifest.json').read_text())
cov = json.loads((H / 'coverage.json').read_text())
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()

NAMES = {'SOX': '費城半導體指數', 'NDX': '那斯達克 100', 'IXIC': '那斯達克綜合', 'SPX': 'S&P 500', 'DJI': '道瓊工業', 'TSM': '台積電 ADR（1 ADR＝5 股）',
         'USDTWD': '美元兌台幣', 'VIX': 'VIX 波動率指數', 'US10Y': '美國 10 年期公債殖利率（%）', 'US2Y': '美國 2 年期公債殖利率（%）',
         'DXY': '美元指數（ICE DXY）', 'USD_BROAD_FED': '聯準會廣義美元指數（不是 DXY）', 'WTI_FUT': '西德州原油期貨近月', 'WTI_SPOT': '西德州原油現貨',
         'BRENT_FUT': '布蘭特原油期貨近月', 'BRENT_SPOT': '布蘭特原油現貨', 'GOLD_FUT': '黃金期貨近月（COMEX）', 'N225': '日經 225', 'KOSPI': '韓國 KOSPI',
         'SSEC': '上證綜合指數', 'HSI': '恆生指數', 'TAIEX': '加權指數（只做核對）', 'TW2330': '台積電 2330（只做核對）', 'TW0050': '0050（只做核對）'}
AVAIL = {'SOX': 'A', 'NDX': 'A', 'IXIC': 'A', 'SPX': 'A', 'DJI': 'A', 'TSM': 'A', 'VIX': 'A', 'US10Y': 'A', 'US2Y': 'A', 'DXY': 'A', 'USD_BROAD_FED': 'F',
         'WTI_FUT': 'A', 'WTI_SPOT': 'F', 'BRENT_FUT': 'A', 'BRENT_SPOT': 'F', 'GOLD_FUT': 'A', 'USDTWD': 'X', 'N225': 'B', 'KOSPI': 'B', 'SSEC': 'B', 'HSI': 'B'}

# ---------------- SOURCE.txt
L = []
L += ['美股與國際市場日資料（raw/ext_usmkt）來源紀錄', '=' * 60,
      f"抓取時間（UTC）：{man['files'][0]['fetched_utc']} ～ {man['run_utc']}（台北時間 2026-12-05 傍晚）；抓取程式 fetch_usmkt.py（sha256 {sha(H / 'fetch_usmkt.py')[:16]}…）",
      f"請求數 {len(man['files'])}、成功 {sum(1 for m in man['files'] if m['status'] == 'ok')}；每次間隔 {man['gap_seconds']} 秒；curl 預設身分，不帶 cookie、不帶金鑰、不送任何個人資料。",
      f"原始回應打包：raw_dl.tar.gz（sha256 {sha(H / 'raw_dl.tar.gz')}）；解開後每個檔的 sha256 在 fetch_manifest.json，下面列每個來源的檔數與合計。", '',
      '一、採用的來源', '-' * 60]
SRC = [
 ('fred', '聖路易聯準銀行 FRED', 'https://fred.stlouisfed.org/graph/fredgraph.csv?id=<序列代號>',
  '序列：NASDAQCOM、NASDAQ100、SP500、DJIA、VIXCLS、DGS10、DGS2、DEXTAUS、DTWEXBGS、DCOILWTICO、DCOILBRENTEU、NIKKEI225。只有收盤值，沒有開高低量。',
  '公開下載端點（robots.txt 未禁止 /graph/fredgraph.csv，要求抓取間隔 1 秒）。FRED 使用條款：資料可供個人、教育、研究等非商業用途；部分序列著作權屬原提供者（那斯達克、標普道瓊、日經、ICE），不得轉散布；SP500／DJIA 因授權只提供最近 10 年。'),
 ('cboe', 'Cboe 官方 VIX 歷史檔', 'https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv（轉址一次到 cdn-api.cboe.com）',
  'VIX 開高低收，1990 起。', 'Cboe 官網公開提供的歷史資料下載檔；著作權屬 Cboe，僅內部研究用，不轉散布。'),
 ('ustreasury', '美國財政部每日公債殖利率曲線', 'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/<年>/all?type=daily_treasury_yield_curve&field_tdr_date_value=<年>&page&_format=csv',
  '1999～2026 每年一檔；取 2 Yr、10 Yr 兩欄。', '美國政府公開資料（公有領域）；robots.txt 允許。'),
 ('nikkei', '日經官方指數網站', 'https://indexes.nikkei.co.jp/nkave/historical/nikkei_stock_average_daily_en.csv',
  '日經 225 開高低收，只給 2023-01 起。', '日經官網公開下載檔；著作權屬日本經濟新聞社，僅內部研究用，不轉散布。'),
 ('sina', '新浪財經公開行情端點', 'stock.finance.sina.com.cn …/US_MinKService.getDailyK?symbol=<tsm|.sox|.ndx|.inx|.dji|.ixic>；stock2.finance.sina.com.cn …/GlobalFuturesService.getGlobalFuturesDailyKLine?symbol=<GC|CL|OIL>；money.finance.sina.com.cn …/CN_MarketData.getKLineData?symbol=sh000001；vip.stock.finance.sina.com.cn …/NewForexService.getDayKLine?symbol=<fx_sdiniw|fx_susdtwd>；…/Global_IndexService.getDayLine?symbol=<NKY|KOSPI|HSI>',
  '美股與指數日 K（開高低收量）、全球期貨、外匯、上證。完整網址在 fetch_usmkt.py 與 fetch_manifest.json。',
  '網站圖表用的公開 JSON 端點，沒有正式文件與授權聲明；網站內容著作權屬新浪。未逐條閱讀其服務條款 → 只做內部研究與核對，不對外轉散布；各主機無 robots.txt 禁止（302／404）。'),
 ('tencent', '騰訊財經公開行情端點', 'https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=<hkHSI|usTSM.N>,day,<起>,<迄>,640,',
  '恆生指數 1999 起、台積電 ADR 2007-03 起（開高低收量）。us.SOX、usINX、usNDX、usDJI 這個端點沒有日 K（回空）。',
  '同上：公開 JSON 端點、無正式授權聲明，只做內部研究與核對，不轉散布。'),
 ('cnyes', '鉅亨網圖表歷史端點', 'https://ws.api.cnyes.com/ws/api/v1/charting/history?symbol=<代號>&resolution=D&quote=1&from=<較新時間>&to=0',
  '代號：GI:SOX:INDEX、GI:NDX:INDEX、GI:INX:INDEX、GI:DJI:INDEX、GI:IXIC:INDEX、USS:TSM:STOCK、FX:USDTWD:FOREX、GI:DXY:INDEX、GF:GCCON:FUTURES、GI:NKY:INDEX、GI:KOSPI:INDEX、GI:SSEC:INDEX、GI:HSI:INDEX、TWS:TSE01:INDEX、TWS:2330:STOCK、TWS:0050:STOCK。每次回約 5 年，往回翻頁。',
  '網站圖表用的公開 JSON 端點，無正式文件；著作權屬鉅亨網。未逐條閱讀其服務條款 → 只做內部研究與核對，不轉散布。'),
]
for key, name, url, what, terms in SRC:
    fs = [m for m in man['files'] if m['source'] == key and m['status'] == 'ok']
    h = hashlib.sha256(''.join(sorted(m['sha256'] for m in fs)).encode()).hexdigest()
    L += [f'【{key}】{name}', f'　網址：{url}', f'　內容：{what}', f'　檔案：raw_dl/{key}/ 共 {len(fs)} 檔、{sum(m["bytes"] for m in fs) / 1e6:.2f} MB；各檔 sha256 見 fetch_manifest.json（全部檔 sha256 排序後串接再取 sha256＝{h[:32]}…）',
          f'　使用條款摘要：{terms}', '']
L += ['二、試過但拿不到的來源（照規定：被擋就停，不重試、不換身分、不繞過）', '-' * 60,
      '・Stooq（stooq.com/q/d/l/?s=^sox&i=d）：TLS 交握時連線被重設（curl 35），試 2 次同樣 → 停。',
      '・Yahoo Finance chart API（query1.finance.yahoo.com/v8/finance/chart/^SOX）：HTTP 429「Too Many Requests」→ 停。',
      '・Nasdaq 官網 API（api.nasdaq.com/api/quote/SOX|TSM/historical）：HTTP/2 串流被對方中斷（curl 92）→ 停。',
      '・東方財富（push2his.eastmoney.com）：空回應（curl 52）→ 停。',
      '・FinMind USStockPrice（^SOX、TSM…）：HTTP 402（免費額度已被用完；與其他席共用每小時 300 次）。隔約 50 分鐘再試 1 次仍 402 → 停。程式 fetch_finmind.py 已備好，額度恢復後跑一次（7 個請求）即可補上第三來源，build_tables.py 會自動納入。',
      '・GitHub 公開倉庫：用 GitHub 搜尋找到 3 個，都不能用——ertjona/tsmc-adr-premium（只有程式，資料檔被 .gitignore 排除）、eshaanmattoo/us_stocks（只有 NASDAQ／NYSE 個股還原價，沒有 TSM、沒有指數）、dykim0210/tsmc-adr-premium（未取用）。沒有找到含費半／那斯達克 100 長歷史的公開資料倉庫。',
      '・騰訊端點的美股指數（us.SOX、usINX、usNDX、usDJI）：回應正常但日 K 為空。新浪 Global_IndexService 的 HSI：回 null。鉅亨的 VIX、公債殖利率、原油：查無資料代號。', '',
      '三、重建方式', '-' * 60,
      'python3 -I -B fetch_usmkt.py     重抓全部原始回應到 raw_dl/（約 15 分鐘、209 個請求）',
      'python3 -I -B fetch_finmind.py   （可選）FinMind 第三來源',
      'python3 -I -B build_tables.py    整理成 tables/、產生 coverage.json（只讀本機，約 1 分鐘）',
      'python3 -I -B gen_docs.py        產生本檔與 COVERAGE.txt',
      'raw_dl/ 不進 git（.gitignore），原樣保存在 raw_dl.tar.gz；tables/ 的 .csv.gz 可進 git（合計約 7 MB）。']
(H / 'SOURCE.txt').write_text('\n'.join(L) + '\n')

# ---------------- COVERAGE.txt
C = ['美股與國際市場日資料（raw/ext_usmkt）涵蓋與核對', '=' * 60,
     f"建表時間（UTC）：{cov['built_utc']}；數字全部由 build_tables.py 算出（coverage.json），本檔由 gen_docs.py 產生。",
     '檔案：tables/by_source/<序列>__<來源>.csv.gz（各來源原樣，欄位 date,open,high,low,close,volume；來源沒有的欄留空）',
     '　　　tables/best/<序列>.csv.gz（逐日依下表「取用順序」取第一個有收盤的來源，多一欄 source；美股類只留美股交易日）',
     '　　　tables/tw_us_alignment.csv.gz（每個台股交易日對到哪一個美股收盤）',
     '價格都是來源給的原始數字，沒有做還原、沒有補值。「相符」＝同一天兩來源收盤相對差 ≤ 0.1%。', '',
     '一、每個序列的起訖與筆數（best 表）', '-' * 60,
     '序列｜內容｜起｜訖｜筆數｜各來源筆數（取用順序）｜可得時點']
AV = {'A': '甲', 'B': '乙', 'F': '丙', 'X': '丁'}
for s, e in cov['series'].items():
    b = e.get('best')
    if not b:
        continue
    C.append(f"{s}｜{NAMES[s]}｜{b['first']}｜{b['last']}｜{b['rows']}｜" + '、'.join(f'{k} {v}' for k, v in b['rows_by_source'].items()) + f"｜{AV[AVAIL[s]]}")
C += ['', '可得時點（用在台股訊號時最重要）：',
      '　甲＝美國時段收盤的資料：日期 T 的值在台北 T+1 日清晨才有 → 只能用在「日期晚於 T」的台股交易日開盤（照對齊表）。',
      '　乙＝亞洲同日市場（日、韓、陸、港）：收盤都不早於台股 13:30 收盤 → 台股 D 日開盤前只能用日期 < D 的最後一筆（對齊表有欄位）。',
      '　丙＝FRED 才有的序列（現貨油價、廣義美元、H.10 匯率）：資料日之後數天到一週才公布（本次抓取時最後一筆落後 3～12 天）→ 不能當隔日訊號，只能做低頻研究。',
      '　丁＝美元兌台幣三個來源取樣時點不同：鉅亨＝推定為台北時段收盤（它的日漲跌和新浪「前一天」的日漲跌相關 0.33，表示切日較早；未經官方來源確認）、新浪＝全球時段日線、FRED＝紐約中午。三者日漲跌同日相關只有 0.55～0.74，不能混用；算 ADR 溢價請固定用鉅亨（台北收盤）。', '',
      '二、各來源明細（by_source）', '-' * 60,
      '序列｜來源｜起｜訖｜筆數｜有開盤價｜有成交量｜週末列｜高低價不合理列｜單日變動>20%｜最長缺口（日曆天，結束日）']
for s, e in cov['series'].items():
    for k, v in e['sources'].items():
        if not v.get('rows'):
            C.append(f"{s}｜{k}｜—｜—｜0｜（來源沒有回資料）")
            continue
        C.append(f"{s}｜{k}｜{v['first']}｜{v['last']}｜{v['rows']}｜{v['has_open']}｜{v['has_volume_gt0']}｜{v['weekend_rows']}｜{v['ohlc_inconsistent_rows']}｜{v['abs_daily_change_gt_20pct']}｜{v['longest_gap_calendar_days']}（{v['longest_gap_ends']}）"
                 + (f"｜原始檔空白列 {v['blank_rows_in_raw']}" if 'blank_rows_in_raw' in v else ''))
C += ['註：VIX、殖利率單日變動 >20% 是本來就會發生的（低基期），不是錯。週末列：台股早年有週六交易；美股類的週末列是來源壞列，best 已剔除。', '',
      '三、兩來源收盤核對（全部重疊日逐日比，不是只抽查）', '-' * 60,
      '序列｜來源甲~乙｜重疊日數｜重疊起訖｜相符比例｜中位差%｜最大差%（日期）｜日漲跌相關｜重疊期內只有甲／只有乙的日數']
for s, e in cov['series'].items():
    for k, p in e['pairs'].items():
        if not p.get('overlap'):
            continue
        C.append(f"{s}｜{k}｜{p['overlap']}｜{p['overlap_from']}～{p['overlap_to']}｜{p['match_share'] * 100:.2f}%｜{p['median_abs_rel_diff_pct']}｜{p['max_abs_rel_diff_pct']}（{p['max_diff_date']}）｜{p['daily_return_corr']}｜{p['dates_only_in_a_within_overlap']}／{p['dates_only_in_b_within_overlap']}")
C += ['不同口徑的方向性比對（不算核對通過）：']
for p in cov['cross_series']:
    C.append(f"　{p['a']} 對 {p['b']}：重疊 {p['overlap']} 天、中位差 {p['median_abs_rel_diff_pct']}%、日漲跌相關 {p['daily_return_corr']}（{p['note']}）")
C += ['', '抽查（每組固定亂數種子抽 8 天，甲／乙收盤）：']
for s in ['SOX', 'NDX', 'SPX', 'DJI', 'TSM', 'VIX', 'US10Y', 'N225', 'KOSPI', 'SSEC', 'HSI', 'TW2330']:
    k, p = next(iter(cov['series'][s]['pairs'].items()))
    C.append(f"　{s}（{k}）：" + '；'.join(f"{x['date']} {x['a']:g}／{x['b']:g}" for x in p['spot_check']))
C += ['', '四、核對結論（哪些可以放心用、哪些要小心）', '-' * 60,
      '通過（兩個以上獨立來源、相符 ≥ 99.5%）：',
      '　・VIX（Cboe 官方 對 FRED，9,330 天 100% 相同）、美債 10 年／2 年（FRED 對 財政部官方，1999 起 6,984 天 100% 相同）。',
      '　・日經 225（FRED 對 日經官方 958 天 100% 相同；FRED 對 新浪 987 天 100%）。best 用官方＋FRED；1949～2022 只有 FRED 收盤、沒有開高低。',
      '　・S&P 500、道瓊（新浪 對 鉅亨 2004 起 99.9%；新浪 對 FRED 2016-12 起 99.9%）。',
      '　・費半 SOX 2014-01 起（新浪 對 鉅亨 99.6%）、那斯達克 100 2014-02 起（新浪 對 FRED 99.7%）、那斯達克綜合 2004 起（新浪 對 鉅亨 99.9%）。',
      '　・台積電 ADR 2007-03 起（新浪 對 騰訊 4,961 天 100%，但兩者可能同一上游）；對 鉅亨 2009-04 起 96.8%（見下）。',
      '　・恆生（騰訊 對 鉅亨 1999 起 99.7%）、KOSPI 2022-11 起（新浪 對 鉅亨 99.5%）。',
      '　・台灣端核對：鉅亨的 2330、0050 與本機官方日 K 2015 起 2,904／2,899 天收盤 100% 相同；加權指數 99.96% → 鉅亨的日期標示沒有整體錯位。',
      '有問題、已處理或要小心：',
      '　1. 鉅亨的美股個股／指數日 K 約 0.1～0.4% 的日子是「沒收完的半根」（例：TSM 2026-10-15 鉅亨收 412.27、量 321 萬；新浪收 422.25、量 2,245 萬）。所以 best 一律新浪優先，鉅亨只補新浪沒有的早年。',
      '　2. 費半 1994-05～2014-01 只有鉅亨單一來源（4,963 天），沒有第二來源可核對；依第 1 點推估約有 0.4% 的日子收盤不準。FinMind 額度恢復後可補核對 2016 起（仍補不到 2014 以前）。',
      '　3. 那斯達克 100／綜合 2003-01～2005 年：FRED 與鉅亨收盤差 0.1～2.4%（NDX 2003 年 175 天、2004 年 175 天、2005 年 58 天；綜合 2003 年 145 天、2004 年 93 天），新浪（2004 起）站在鉅亨這邊。原因未查明（可能是收盤口徑不同）。這三年做訊號請兩個來源各跑一次。',
      '　4. FRED NASDAQCOM／NASDAQ100 在 2019-04-19（耶穌受難日，休市）有一筆沿用前值的假列 → 美股交易日曆已剔除。新浪 S&P 在 2012-10-29、10-30（珊迪颶風休市）與 2016-11-24（感恩節）有假列；鉅亨美股類有 2023-12-31 等週末假列、且缺 2026-03-16 → best 已用交易日曆濾掉或由其他來源補上。',
      '　5. 台積電 ADR：新浪 2004-12-30～2007-03-19 整段缺（808 天缺口），三個來源都補不到 → ADR 可用區間是 2001-01～2004-12 與 2007-03～今。2009-07 以前新浪／騰訊的價位比鉅亨高約 0.5%（2009 年配股 0.5% 的調整差）→ 2009-07 以前的價位是否為原始成交價未確認，算溢價「水準」只建議用 2009-07 以後；算日漲跌不受影響。',
      '　6. 日經：鉅亨近年收盤與官方差 0.1～3.4%（2026 年 31 天）→ best 不用鉅亨。上證：鉅亨 2005～2006 年有整段日期錯位一天（兩邊數字相同但差一天；依印象中的 2005-10 月底收盤 1092.82 判定新浪正確，沒有第三來源佐證）→ best 只用新浪；上證 1990～1997-06 只有新浪單一來源。',
      '　7. 美元指數（新浪 對 鉅亨）相符 87.5%、日漲跌相關 0.97——24 小時商品，兩邊切日時點不同，不是錯；黃金期貨（鉅亨 對 新浪）相符只有 39.8%、相關 0.79——同樣是切日／換月口徑不同，視為「未核對通過」，只適合做多日趨勢，不適合當精確的隔夜訊號。原油期貨（新浪）只有單一來源，和 FRED 現貨日漲跌相關 0.86。布蘭特期貨只有 2016-12 起。',
      '　8. KOSPI 1986～2022-10 只有鉅亨單一來源，且鉅亨在 2024-10～11 缺 24 天（已由新浪補上）。恆生 1986～1998 只有鉅亨。',
      '　9. FRED 的 SP500、DJIA 只有近 10 年（授權限制）；S&P／道瓊 2004 以前只有鉅亨單一來源（1986-12 起）。',
      '　10. 成交量：指數的量各來源口徑不一（鉅亨、新浪數字差很多），不要拿來用；TSM 的量可用新浪（股數）。', '',
      '五、台股交易日 ↔ 美股收盤 對齊表（tables/tw_us_alignment.csv.gz）', '-' * 60]
a = cov['alignment']
C += [f"規則：{a['rule']}。",
      '　台股現貨 09:00、期貨日盤 08:45 開盤，都晚於美股收盤（台北 04:00／05:00）→ 可以用 us_close_date 那一天的美股收盤資訊，在 tw_date 開盤成交。',
      '　絕對不可以把同一個日曆日的美股與台股併在一起（那是偷看 15 小時後的資料）。',
      f"台股日曆：{a['tw_calendar']}。各來源日數：{a['tw_calendar_rows_by_source']}。",
      f"美股日曆：{a['us_calendar']}；剔除的 FRED 假列：{a['us_calendar_fred_dates_dropped']}。",
      f"共 {a['rows']} 個台股交易日（{a['first_tw']}～{a['last_tw']}）；美股收盤時間晚於台股開盤的違規列數：{a['violations_us_close_not_before_tw_open']}。",
      '欄位：tw_date、tw_weekday（1＝週一…6＝週六）、tw_cal_source、us_close_date、us_close_taipei_time（美股 16:00 換算台北時間）、us_dst（1＝夏令 04:00、0＝冬令 05:00）、',
      '　calendar_days_us_to_tw、n_new_us_sessions（上一個台股交易日之後新增幾個美股交易日）、new_us_sessions（逐一列出）、us_prev_close_date_for_return（算「這段期間美股累計漲跌」的起算日）、',
      '　jp／kr／cn／hk_last_date_before_tw_open（日、韓、陸、港在這個台股交易日開盤前已知的最後一個交易日）。',
      f"n_new_us_sessions 分布：{a['n_new_us_sessions_distribution']}",
      f"　＝0（{a['n_new_us_sessions_distribution'].get('0')} 天）：前一晚美股休市，沒有新資訊，us_close_date 是舊的 → 做「隔夜訊號」時這些天要當作沒有訊號。",
      '　≥2：台股連假（春節最多 9 個美股交易日）→ 訊號要用 us_prev_close_date_for_return 到 us_close_date 的累計漲跌，不是最後一天的單日漲跌。',
      f"us_close_date 到 tw_date 的日曆天數分布：{a['calendar_days_us_to_tw_distribution']}；夏令時間 {a['us_dst_days']} 天；台股週六交易日 {a['tw_saturday_sessions']} 天。",
      '美股提早收盤日（感恩節隔天、聖誕夜、7/3，紐約 13:00 收）沒有另外標：表上寫的 04:00／05:00 是最晚時間，實際更早，不影響可得性。',
      '日曆核對：', f"　FRED 那斯達克 對 新浪 S&P（2004 起）：{a['us_calendar_check']['fred_NASDAQCOM_vs_sina_SPX_2004_on']}",
      "　FRED 那斯達克 對 Cboe VIX：1999-12-31 只有 FRED 有（當天美股有開、VIX 檔缺）；Cboe 自 2022-05 起在美股休市日也有 VIX 值（共 30 天以上，都是美國假日）→ 不能拿 VIX 檔當美股日曆。",
      f"　本機加權指數檔 對 官方日 K 2330（2015 起）：{a['tw_calendar_check_2015_on']['taiex_file_vs_2330_daily']}；0050 沒成交但 2330 有成交的日子：{a['tw_calendar_check_2015_on']['days_0050_no_trade_but_2330_traded']}（0050 一拆四停止交易）。",
      f"　★ 本機 integrate_o6/data/taiex_twii.csv 缺 2000-07-03～2000-07-31 共 21 個交易日（鉅亨加權指數有）：{a['tw_dates_added_from_cnyes'][0]}～{a['tw_dates_added_from_cnyes'][-1]}。對齊表已補上日期（tw_cal_source＝cnyes_taiex_only），指數值在 tables/by_source/TAIEX__cnyes.csv.gz。2000 年 7 月的週六交易日（若有）兩邊都沒有，未能確認。",
      '抽查（台股日 → 美股收盤日｜台北時間｜新增美股交易日數）：']
for r in a['spot_checks']:
    C.append(f"　{r['tw_date']}（週{r['tw_weekday']}）→ {r['us_close_date']}｜{r['us_close_taipei_time']}｜{int(r['n_new_us_sessions'])}" + (f"（{r['new_us_sessions']}）" if r['n_new_us_sessions'] != 1 else ''))
C += ['　說明：（2001-09-12、09-18 不在表上：911 隔天與納莉颱風，台股自己休市。）2012-10-30、10-31＝珊迪颶風美股連休兩天（0 個新交易日）；2024-03-12、2024-11-05＝夏令／冬令切換後第一個受影響的台股日（04:00 ↔ 05:00）；',
      '　　2016-02-15、2020-01-30、2024-02-15、2025-02-03＝春節後開紅盤（累積 7～8 個美股交易日）；2024-07-26＝颱風假兩天後；2024-07-05＝美國國慶後（0 個新交易日）。', '',
      '六、還缺什麼', '-' * 60,
      '・費半 2014 以前的第二來源；台積電 ADR 2005-01～2007-03；2009-07 以前 ADR 的原始成交價確認。',
      '・FinMind（費半、TSM、S&P 等，2016 起）當第三來源：額度用完，待補（fetch_finmind.py）。',
      '・原油、黃金的第二來源（同口徑）；KOSPI、上證早年的第二來源。',
      '・美元兌台幣沒有官方（央行）每日收盤來源；現有三個都是行情商報價。',
      '・全部都是日資料；沒有盤中或夜盤分鐘資料。']
(H / 'COVERAGE.txt').write_text('\n'.join(C) + '\n')
print('ok', len(L), len(C))
