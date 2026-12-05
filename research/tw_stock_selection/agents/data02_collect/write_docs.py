#!/usr/bin/env python3
# DATA-02：產生 raw/ext_events、ext_cb、ext_macro、ext_daily_snapshot 的 SOURCE.txt 與 COVERAGE.txt（由各 *_stats.json／*_check.json 與抓取紀錄組成；可重跑）
# 用法：python3 -I -B write_docs.py
import os, json, glob, hashlib, datetime, collections, gzip, csv, io

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
RAW = os.path.join(ROOT, 'raw')
NOW = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime('%Y-%m-%d %H:%M 台北')
LIC_GOV = '政府資料開放授權條款－第 1 版（data.gov.tw 目錄標示）：可自由利用、須註明出處；各機關網站使用條款：可自用與研究，轉載須註明出處。'
LIC_UP = '上游公開倉庫 jb7k6295r7-bot/tw-stock-data（研究中心既有資料來源；內容取自證交所／櫃買／公開資訊觀測站公開頁面；倉庫本身未標授權，僅研究自用、不轉散布）。'


def J(n):
    p = os.path.join(HERE, n)
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()


def filelist(folder, pats=('*.gz',)):
    out = []
    for pat in pats:
        out += glob.glob(os.path.join(folder, '**', pat), recursive=True)
    return sorted(set(out))


def w(path, text):
    open(path, 'w', encoding='utf-8').write(text.rstrip() + '\n')


def sha_block(folder, skip=()):
    L = []
    for p in filelist(folder):
        rel = os.path.relpath(p, folder)
        if any(rel.startswith(s) for s in skip): continue
        L.append('  %s  %s  %d bytes' % (sha(p), rel, os.path.getsize(p)))
    return '\n'.join(L)


# ---------------------------------------------------------------- ext_events
def events():
    F = os.path.join(RAW, 'ext_events')
    s = J('events_stats.json'); c = J('events_check.json')
    src = '\n'.join('  %s  %s' % (v, k) for k, v in sorted(s.get('src_sha256', {}).items()))
    w(os.path.join(F, 'SOURCE.txt'), f"""ext_events 來源（DATA-02 資料席，建立 {NOW}）
================================================================
來源：研究中心既有上游倉庫 https://github.com/jb7k6295r7-bot/tw-stock-data （本機 blob:none 部分複製，用 git show 讀，不改上游）
上游 HEAD：{s.get('upstream_head', '')}
整理時間（UTC）：{s.get('built', '')}
整理程式：research/tw_stock_selection/agents/data02_collect/build_events.py（主表與分類）、check_events.py（交叉核對）
使用條款：{LIC_UP}
  上游原始來源：公開資訊觀測站重大訊息（mops.twse.com.tw）、公開資訊觀測站私募專區、證交所／櫃買「庫藏股買回資訊」彙總表。
注意：籌碼席已把同一批上游原檔原樣複本放在 raw/ext_ownership/upstream_tsd/（news、seo_cb_events、takeover_events、placement_detail、treasury_buyback）；
  本資料夾是整理後的乾淨表（加可得日、官方公告類別、關鍵字分類、合併長表），不是重複下載。

讀入的上游檔 sha256（原始位元組）：
{src}

本資料夾檔案 sha256（壓縮檔）：
{sha_block(F)}
""")
    news = s.get('news', [])
    tot = sum(x['rows'] for x in news)
    ylines = '\n'.join('  %d  %7d 列  %s～%s  代號 %d  無時間 %d  市場 %s' % (x['year'], x['rows'], x['first'], x['last'], x['stocks'], x['miss_time'], x['markets']) for x in news)
    ez = s.get('ezsearch_match', {})
    ezl = '、'.join('%s 年 %d/%d（%.1f%%）' % (y, a, b, 100 * a / b) for y, (a, b) in sorted(ez.items()))
    kw = s.get('kw', {})
    kwl = []
    for k in ['buyback_board', 'capital_reduction', 'dividend_board', 'clarification', 'agm_egm_call', 'director_election', 'chairman_change', 'merger_split', 'cb_conv_price_adj', 'trading_halt', 'stock_delist']:
        kwl.append('  %-20s 主事件 %6d（30 天內重複另 %d）  2015～2020 官方類別最多：%s' % (k, kw.get(k + '|rep0', 0), kw.get(k + '|rep1', 0),
                   '、'.join('%s %d' % (a, b) for a, b in c.get('kw_vs_ancode_2015_2020', {}).get(k, [])[:3])))
    bo, bk = c.get('buyback_official_vs_kw', {}), c.get('buyback_kw_vs_official', {})
    w(os.path.join(F, 'COVERAGE.txt'), f"""ext_events 涵蓋與核對（{NOW}）
================================================================
共同的「資料日 → 可得日」規則（每張表都有 avail_date 欄，照這條算好）：
  - 發布日是交易日、且發布時間 < 09:00 → 當天開盤可用（avail_date＝發布日）。
  - 其餘（盤中 09:00～13:30、盤後、週末假日）→ 下一個交易日開盤（avail_date＝次一交易日）。
  - intraday=1：交易日盤中發布（盤中可反應；用開盤價回測時一律用 avail_date）。
  - 交易日曆：2004-02-11 起用上游日K檔名＋calendar_twse.csv；更早沒有日曆，用週一～週五近似（cal_approx=1；2001 年以前週六也有交易、國定假日沒排除，這段 avail_date 可能偏晚或落在假日）。
  - 沒有時間的表（庫藏股官方表只有決議日）一律用決議日的次一交易日。

1. news_subjects/news_<年>.csv.gz — 公開資訊觀測站重大訊息主旨全歷史
  欄：stock_id, date, time, market（sii 上市／otc 上櫃／pub 公發／rotc 興櫃…，是「現在或下市前」的市場別）, name, serial, subject, avail_date, intraday, cal_approx,
      an_code/an_name（2015～2020 才有：官方公告類別，取自上游 mops_ezsearch 以 日期＋時間＋代號 配對）, kw_class（本表關鍵字分類，可多類以 | 分隔）
  合計 {tot:,} 列，{news[0]['first'] if news else ''}～{news[-1]['last'] if news else ''}：
{ylines}
  缺值：time 空白見上「無時間」欄；1998 只有 12 月底 38 則（上游起點）。
  核對：上市＋上櫃主旨對得上官方 ezsearch 類別的比例 {ezl}；
        對不上的主要是已下市公司與公司在 ezsearch 第一則之前的公告（上游 mops_ezsearch/README 已對帳：兩邊都有的 285,878 則主旨完全一致）。

2. events/ev_seo_cb.csv.gz — 現金增資決議／可轉債發行決議（上游 seo_cb_events，原欄位＋category＋avail_date）
  {s.get('seo_range', ['', ''])[0]}～{s.get('seo_range', ['', ''])[1]}，{sum(s.get('seo_cb', {}).values()):,} 筆：{s.get('seo_cb', {})}
  category：seo／cb＋_ipo（上市櫃前承銷，事件研究要排除）＋_overseas＋_private。
  核對：上游兩輪各 50 則人工核對，第二輪 94% 正確（上游 README）。「決議日」是董事會日，不是申報生效日或發行日。

3. events/ev_takeover.csv.gz — 被公開收購 E1、經營權變動 E2、私募股權決議 E3（上游 takeover_events）
  {s.get('tk_range', ['', ''])[0]}～{s.get('tk_range', ['', ''])[1]}：{s.get('takeover', {})}
  ⛔ outcome（收購成敗）、acq_date 是事後才知道的欄，不能當進場條件；followup=1 不是新事件。核對：E1 98%、E3 96%（上游第二輪 50 則）；E2 嚴格 72%／寬鬆 100%。

4. events/ev_placement_detail.csv.gz — 私募專區明細（上游 placement_detail；應募人是否內部人／策略投資人、價格成數…；不含應募人姓名）
  {s.get('placement', ['', '', ''])[0]:,} 案，決議日 {s.get('placement', ['', '', ''])[1]}～{s.get('placement', ['', '', ''])[2]}
  可得日：明細欄位以 report_date（申報日）的次一交易日起可用（avail_date 欄）；決議當天的重訊見 ev_takeover 的 E3。2010 年以前是舊表，沒有是／否欄。

5. events/ev_treasury_buyback.csv.gz — 庫藏股買回（上游 treasury_buyback，官方「買回資訊」彙總表）
  {s.get('buyback', ['', '', '', {}])[0]:,} 筆，董事會決議日 {s.get('buyback', ['', '', ''])[1]}～{s.get('buyback', ['', '', ''])[2]}；目的別 {s.get('buyback', ['', '', '', {}])[3]}（1 轉讓員工、2 股權轉換、3 維護公司信用及股東權益）
  可得日：board_date 次一交易日（表內沒有發布時間；要精確時間請配 ev_news_keyword 的 buyback_board）。
  ⛔ *_now 欄（done_now、bought_shares_now、ratio_pct_now、not_done_reason_now…）是期滿後才知道的執行結果，不能當進場條件。
  核對（兩個獨立來源）：官方表 {bo.get('official', 0):,} 筆中，±3 天內同代號有主旨關鍵字 buyback_board 的 {bo.get('matched_within3d', 0):,} 筆（{100 * bo.get('rate', 0):.1f}%）；
        反向：關鍵字主事件 {bk.get('kw_events', 0):,} 筆中 {bk.get('matched_within3d', 0):,} 筆（{100 * bk.get('rate', 0):.1f}%）對得上官方表。
        對不上的多為主旨沒寫「決議／通過／董事會」或寫法特殊（例 2000 年「買回本公司股份相關資料」）。研究庫藏股以官方表為母體、主旨表補時間。

6. events/ev_news_keyword.csv.gz — 用主旨關鍵字新建的 11 類事件（規則寫死在 build_events.py 的 KW_RULES）
  repeat30=1：同代號同類 30 天內第二次以後（多半是同案後續），事件研究用 repeat30=0。
{chr(10).join(kwl)}
  人工核對（每類隨機 15 則，seed 20261205，樣本在 events/kw_sample15.csv.gz）：
    第一輪：chairman_change 14/15、clarification 15/15、agm_egm_call 15/15、director_election 14/15、dividend_board 13/15、capital_reduction 9/15、
            cb_conv_price_adj 15/15、merger_split 11/15、buyback_board 15/15、halt_delist（舊版，多為公司債到期終止櫃買）約 2/15 ⇒ 修規則：
            halt_delist 拆成 trading_halt、stock_delist；減資排除投資對象減資／股東會／債權人公告／庫藏股註銷；合併排除債權人公告與子公司代公告；董事選任排除「選任董事長」。
    第二輪（修後重抽）：dividend_board 15/15、director_election 15/15、trading_halt 15/15、capital_reduction 15/15、stock_delist 14/15、merger_split 12/15、buyback_board 14/15（放寬後）。
  已知限制：只看主旨；漏收率沒有全面估（庫藏股對官方表的召回約 74%）；dividend_board 含「決議不發放股利」；merger_split 仍有金控子公司間合併與同案後續。

7. events/events_all.csv.gz — 合併長表：stock_id, date, time, avail_date, intraday, market, category, subject, source
  {s.get('events_all', 0):,} 列＝2～6 的全部事件（關鍵字類只放 repeat30=0，category 前綴 kw_；官方庫藏股表 category＝treasury_buyback_official_p<目的>）。
  類別筆數：{s.get('events_all_cat', {})}

可得日規則抽查（events_check.json）：{c.get('avail_examples', {})}
""")


# ---------------------------------------------------------------- ext_cb
def cb():
    F = os.path.join(RAW, 'ext_cb')
    s = J('cb_stats.json')
    fe = s.get('_fetch', {})
    ys = sorted(k for k in s if k[:1] == '2')
    yl = '\n'.join('  %s  檔 %4d  列 %7d（有成交 %6d）  代號 %4d  %s～%s  類型 %s%s' % (y, s[y]['files'], s[y]['rows'], s[y]['traded_rows'], s[y]['ids'], s[y]['first'], s[y]['last'], s[y]['types'],
                   ('  DATADATE 不符 %s' % s[y]['datadate_mismatch']) if s[y]['datadate_mismatch'] else '') for y in ys)
    log = [json.loads(l) for l in open(os.path.join(F, 'fetch_log.jsonl'), encoding='utf-8')]
    t0 = min(r['ts'] for r in log); t1 = max(r['ts'] for r in log)
    w(os.path.join(F, 'SOURCE.txt'), f"""ext_cb 來源（DATA-02 資料席，{NOW}）
================================================================
1. 可轉(交)換公司債每日行情（櫃買中心靜態 CSV，一個交易日一檔，cp950）
   網址：https://www.tpex.org.tw/storage/bond_zone/tradeinfo/cb/<西元年>/<年月>/RSta0113.<YYYYMMDD>-C.csv
   抓取時間（UTC）：{t0} ～ {t1}；請求 {fe.get('requests', 0)} 次，間隔 ≥ 3.2 秒，一般 curl 身分；逐檔 sha256 在 fetch_log.jsonl
   抓取程式：research/tw_stock_selection/agents/data02_collect/fetch_tpex_cb.py（可續傳）；整理：build_cb_tables.py
   原檔：daily_orig/<年>/RSta0113.<YYYYMMDD>-C.csv.gz（官方位元組原樣 gzip）；乾淨表：cb_daily/cb_daily_<年>.csv.gz
   不存在的日子：官方回 302 轉到 /errors（不是擋阻），紀錄 result=nofile，不再重抓。
2. 轉(交)換公司債發行資料（發行條件、現行轉換價等）：櫃買 OpenAPI https://www.tpex.org.tw/openapi/v1/bond_ISSBD5_data
   只給「現在」一份；issue_terms/ 放最新一份複本，逐日累積在 raw/ext_daily_snapshot/tpex_bond_ISSBD5/（daily_snapshot.py）。
使用條款：{LIC_GOV}
FinMind 可轉債日行情（TaiwanStockConvertibleBondDaily）要付費層，未使用。

本資料夾壓縮檔 sha256（daily_orig 逐檔 sha256 改看 fetch_log.jsonl 的原始位元組 sha256）：
{sha_block(F, skip=('daily_orig',))}
""")
    w(os.path.join(F, 'COVERAGE.txt'), f"""ext_cb 涵蓋與核對（{NOW}）
================================================================
1. cb_daily/cb_daily_<年>.csv.gz — 櫃買可轉債每日行情（全部上櫃轉(交)換公司債）
  欄：date, cb_id（債券代號，5 碼＝股票代號＋序號）, name, trade_type（等價／議價／早年另有鉅額；「合計」列＝當日全市場合計）,
      close, change, open, high, low, trades（筆數）, units（單位＝面額 10 萬元）, amount_twd, avg_price, next_ref（次一交易日參考價）, next_limit_up, next_limit_down, avail_date, file_date_roc
  價格以「百元價」計（面額 100）。沒有成交的債：close 等成交欄空白，但 avg_price／next_* 仍有值（是參考價，不是成交價）。
  逐年：
{yl}
  官方起點：2006-01-02、2006-06-01 回 302（無檔），2007-01-02 有檔；實際第一個有檔的交易日見上表最早年份的 first。
  抓取結果：交易日 {fe.get('dates', 0)} 天，有檔 {fe.get('ok', 0)}，無檔（302）{len(fe.get('nofile', []))} 天；被擋或異常 {len(fe.get('blocked', []))} 次。
  無檔日期（前 40 個）：{fe.get('nofile', [])[:40]}
  資料日 → 可得日：當天收盤後公布 ⇒ avail_date＝次一交易日開盤；next_ref／next_limit_* 本來就是給次一交易日用的。
  核對：每檔的 DATADATE（民國日期）都和檔名日期比對過（不符清單在上表）；2018-01-02 與 DATA-01 樣本檔同日同網址。
  第二來源（cb_pl_check.json）：2026-12-04 行情表代號 {J('cb_pl_check.json').get('cb_vs_issbd5_20261204', {})}（ISSBD5 多出的 10 檔沒查原因，推測是當天未掛牌、停止交易或私募債）；
        2026 年 next_limit = next_ref ±10%（依升降單位 150 以下 0.05、150～1000 為 1、1000 以上 5 進位）符合率 {J('cb_pl_check.json').get('cb_limit_rule_2026', {}).get('rate', '')}。
  ⛔ 陷阱：轉換價會隨除權息與反稀釋調整，這張表沒有轉換價；歷史轉換價請用 raw/ext_events 的 cb_conv_price_adj 主旨（公告日）或從今天起逐日存的 ISSBD5。
          不能拿前幾天的舊成交價當今天的價。

2. issue_terms/tpex_ISSBD5_<日期>.csv.gz — 轉(交)換公司債發行資料最新一份（OpenAPI 原欄位：發行日、到期日、發行額、餘額、票面利率、轉換價、賣回／贖回條件…）
  只有「抓取當天」的值（Date 欄＝出表日）；之前的轉換價、餘額變化要靠 ext_daily_snapshot 每天累積。資料日 → 可得日：出表日當天可用。
""")


# ---------------------------------------------------------------- ext_macro
def macro():
    F = os.path.join(RAW, 'ext_macro')
    st = J('macro_stats.json'); ck = J('macro_check.json'); pl = J('pricelimit_stats.json')
    log = [json.loads(l) for l in open(os.path.join(F, 'fetch_log.jsonl'), encoding='utf-8')]
    ok = [r for r in log if r['result'] == 'ok']
    bad = [r for r in log if r['result'] != 'ok']
    sl = '\n'.join('  [%s] %s  %s\n      %s\n      抓取 %s  HTTP %s  %d bytes  sha256 %s  更新頻率 %s' % (r['id'], r['name'], r['file'], r['url'], r['ts'], r['http'], r['bytes'], r['sha256'], r.get('freq', '')) for r in ok)
    w(os.path.join(F, 'SOURCE.txt'), f"""ext_macro 來源（DATA-02 資料席，{NOW}）
================================================================
A. 國發會／中央銀行／主計總處 官方開放資料
  資料集清單取自 agents/data01_source_map/datagov_finance_datasets.json（DATA-01 已解析的 data.gov.tw 目錄；本次沒有再抓 69MB 目錄）。
  抓取程式：research/tw_stock_selection/agents/data02_collect/fetch_macro.py（間隔 ≥ 3.2 秒；--refresh 每月重抓、舊版另存 .vYYYYMMDD.gz 保留當時公布值）
  整理：build_macro_tables.py（國發會 ZIP 解成 5 表、主計總處 XML 轉長表）；核對：check_macro.py
  使用條款：{LIC_GOV}
  成功 {len(ok)} 個檔；失敗或被擋 {len(bad)} 個。
{sl}

B. 每日漲跌停價（pricelimit/）
  來源：研究中心既有上游倉庫 https://github.com/jb7k6295r7-bot/tw-stock-data 的 data/universe/pricelimit（上市）、data/universe/otcpricelimit（上櫃）
        （上游取自證交所／櫃買每日公告；本機 blob:none 部分複製用 git show 讀，每次向 GitHub 補抓後等 3 秒）
  程式：research/tw_stock_selection/agents/data02_collect/build_pricelimit.py
  使用條款：{LIC_UP}

壓縮檔 sha256：
{sha_block(F)}
""")
    def g(rel_prefix):
        return {k: v for k, v in st.items() if k.startswith(rel_prefix)}
    tl = []
    for k, v in sorted(st.items()):
        if '.zip' in k or k.endswith('.xml.gz'): continue
        tl.append('  %s：%s 列、%s 欄，%s～%s，"-"／空白格 %s' % (k, v.get('rows', ''), v.get('ncols', ''), v.get('first', ''), v.get('last', ''), v.get('dash', '')))
    nd = ck.get('ndc_vintage_compare', {}); fx = ck.get('usdtwd', {}); on = ck.get('overnight', {})
    pll = ''
    for mk in ('twse', 'tpex'):
        if mk in pl:
            x = pl[mk]; pll += '  %s：%d 個交易日檔、%s 列，%s～%s，欄 %s，空檔 %s，表頭不一致 %d 天\n' % (mk, x['files'], format(x['rows'], ','), x['first'], x['last'], x['header'], x['empty_files'][:10], x['header_mismatch'])
    w(os.path.join(F, 'COVERAGE.txt'), f"""ext_macro 涵蓋與核對（{NOW}）
================================================================
一、逐檔起訖與筆數（第一欄是期間；YYYYMnn＝月、YYYYQn＝季、YYYYMMDD＝日、YYYY＝年；民國日期照原檔）
{chr(10).join(tl)}
  主計總處進出口物價（XML 原檔＋_long.csv.gz 長表）：{ {k: (v['first'], v['last'], v['obs']) for k, v in ck.get('dgbas_xml', {}).items()} }

二、資料日 → 可得日（保守規則；研究用前請照這裡，不可用期末日）
  - 國發會景氣指標與燈號（ndc6099_*）：資料月 M 約在 M+1 月 27 日前後公布（2018 年起每次公布日見 ndc/27543_最新景氣概況新聞稿 的 date 欄）⇒ 公布日的次一交易日起可用；
    沒有公布日的年份保守用 M+2 月 1 日。⛔ 本檔是「修正後」版本（vintage 欄＝ZIP 內檔案時間 {nd.get('new_last', '')} 期這版為 2026-11-26），歷史值每月回溯修正，不是當時公布值。
  - 央行月資料（貨幣總計數、準備貨幣、利率月表、股市統計、債市統計、外匯收支…，*M01）：資料月 M 約 M+1 月 25 日前後發布 ⇒ 保守 M+2 月 1 日起可用。年表（*Y01）同理用次年 2 月。
  - 央行日資料：銀行間收盤匯率 7232（每日 16:00 收盤）、BP01D01、EG51D01、EG55D01、拆款 EG37D01／WebF2 ⇒ 當天收盤後公布，次一交易日開盤可用。
  - 央行政策利率（EG28D01、webF1）：日期欄是生效日；理監事會通常在生效日前一天（週四）下午公布 ⇒ 生效日當天可用（保守）。
  - 季資料（存放款加權平均利率 EG39Q01、國際收支證券投資 BPK2Q01）：季底後約 50～55 天公布 ⇒ 保守季底後第 3 個月 1 日。
  - 主計總處進出口物價（月）：約 M+1 月上旬公布 ⇒ 保守 M+1 月 20 日。
  - 每日漲跌停價：上市 twse_pricelimit 的 date＝適用當天（前一交易日收盤後就確定）⇒ 當天開盤前可用；
                  上櫃 tpex_pricelimit 的 date＝收盤日、next_limit_* 是「次一交易日」用的 ⇒ 收盤後可用、適用於次一交易日。兩表欄位定義不同，合併時要錯開一天。

三、第二來源核對（macro_check.json）
  - 國發會景氣指標：本次 vintage 與上游 data/meta/ndc_signal（vintage 2026-09-29）重疊 {nd.get('overlap_periods', '')} 期：
    燈號分數不同 {nd.get('signal_score_changed', '')} 期 {nd.get('changed_examples', '')}；領先指標綜合指數有變的 {nd.get('leading_index_changed', '')} 期（最大差 {nd.get('leading_index_max_abs_diff', '')}）
    ⇒ 證實每月回溯修正（整條指數重算）；要回測請從今天起每月 --refresh 存 vintage，或另抓新聞稿當時值。
  - 美元兌新台幣：央行 7232 銀行間收盤 {fx.get('cbc7232_days', '')} 天 {fx.get('cbc7232_range', '')}；
    對央行 BP01D01：{fx.get('vs_BP01D01', '')}（同一來源兩張表，幾乎全同）；
    對 FRED DEXTAUS（美股席 raw/ext_usmkt 已抓，紐約中午買入價，時點不同）：{fx.get('vs_FRED_DEXTAUS', '')}。
  - 隔夜拆款：WebF2 {on.get('webf2_days', '')} 天 {on.get('webf2_range', '')} vs EG37D01 {on.get('eg37_days', '')} 天 {on.get('eg37_range', '')}：
    重疊 {on.get('overlap', '')} 天、差 ≤0.001 的 {on.get('equal_le_0_001', '')} 天、最大差 {on.get('max_abs', '')}。⚠ WebF2 停在 2026-03-18，請用 EG37D01。

四、每日漲跌停價（pricelimit/<twse|tpex>_pricelimit_<年>.csv.gz）
{pll or '  （尚在彙整，見 build_pricelimit.py）'}
  核對（cb_pl_check.json，2024 全年）：上市 limit_up/limit_down ＝ open_base ×1.1／×0.9（依升降單位）符合率 {J('cb_pl_check.json').get('pricelimit_rule_2024_twse', {}).get('rate', '')}，
        不符的主要是槓桿／反向 ETF（±20% 等）；上櫃 next_limit ＝ close ×1.1／×0.9 符合率 {J('cb_pl_check.json').get('pricelimit_rule_2024_tpex', {}).get('rate', '')}，
        不符的是次日參考價≠收盤（除權息、減資恢復等）。9999.95／0.01 表示無漲跌幅限制（如新上市首五日），用前要排除。
        未另行逐筆對官方網頁（證交所網站歷史查詢在本環境被擋）。

五、沒抓到／不收的
  - 主計總處 CPI、GDP、失業率：DATA-01 解析的金融類目錄裡沒有這些資料集（只有進出口物價），依指示不重抓 69MB 目錄，故未收；需要時請 DATA-01 補目錄或給資料集編號。
  - 國發會景氣指標「當時公布值」：只在每月新聞稿（PDF／網頁）；index.ndc.gov.tw 曾回 403（上游紀錄），本次未碰。
  - 證交所 TWT84U（股價升降幅度）等 twse.com.tw 網站端點：本環境被擋（DATA-01 紀錄），未試。
""")


# ---------------------------------------------------------------- ext_daily_snapshot
def snapshot():
    F = os.path.join(RAW, 'ext_daily_snapshot')
    log = [json.loads(l) for l in open(os.path.join(F, 'fetch_log.jsonl'), encoding='utf-8')]
    ll = '\n'.join('  %s %-26s HTTP %s %8s bytes %-17s 資料日 %s  sha256 %s' % (r['ts'], r['endpoint'], r['http'], r['bytes'], r['result'], r.get('data_date', ''), r.get('sha256', '')) for r in log)
    eps = sorted(d for d in os.listdir(F) if os.path.isdir(os.path.join(F, d)))
    cov = []
    for d in eps:
        fs = sorted(glob.glob(os.path.join(F, d, '*.csv.gz')))
        L = []
        for p in fs:
            with gzip.open(p, 'rt', encoding='utf-8') as f:
                rd = csv.reader(f); h = next(rd); n = sum(1 for _ in rd)
            L.append('%s（%d 列）' % (os.path.basename(p)[:-7], n))
        cov.append('  %s：%d 天 %s；欄 %s' % (d, len(fs), '、'.join(L[-5:]), '、'.join(h[:12]) if fs else ''))
    w(os.path.join(F, 'SOURCE.txt'), f"""ext_daily_snapshot 來源（DATA-02 資料席，建立 {NOW}）
================================================================
程式：research/tw_stock_selection/data_catalog/daily_snapshot.py（每天跑一次；說明在檔頭）
端點（SOURCE_MAP 第六節建議，官方只給最新一天）：
  taifex_DailyOptionsDelta  https://openapi.taifex.com.tw/v1/DailyOptionsDelta
  twse_t187ap12_L           https://openapi.twse.com.tw/v1/opendata/t187ap12_L   內部人持股轉讓事前申報－轉讓日報
  twse_t187ap13_L           https://openapi.twse.com.tw/v1/opendata/t187ap13_L   內部人持股轉讓事前申報－未轉讓日報（2026-12-05 回 307 擋阻頁，已停用）
  twse_t187ap42_L           https://openapi.twse.com.tw/v1/opendata/t187ap42_L   權證每日成交
  tpex_3insti_qfii          https://www.tpex.org.tw/openapi/v1/tpex_3insti_qfii  上櫃外資持股比例逐股（籌碼席另有官網逐日歷史 raw/ext_ownership/tpex_qfii_daily；這份可當第二來源）
  tpex_bond_ISSBD5          https://www.tpex.org.tw/openapi/v1/bond_ISSBD5_data  轉(交)換債發行資料
  sitca_fund_nav            https://www.sitca.org.tw/MemberK0000/F/03/nav.csv    境內基金（含 ETF）每日淨值
  tdcc_etf_2-41             https://opendata.tdcc.com.tw/getOD.ashx?id=2-41      ETF 集保月分析（受益人數）
使用條款：{LIC_GOV} 期交所另有使用條款 https://www.taifex.com.tw/cht/edu/userTerms
被擋紀錄：2026-12-05 第一次實跑時 t187ap13_L 回 HTTP 307＋947 bytes「因為安全性考量…」擋阻頁（與 DATA-01 記錄的 mopsfin／twse 網站擋阻頁相同），
  依規定停用該端點、不重試。當次程式把同主機的 t187ap42_L 跳過；數分鐘後修改程式時再跑一次，t187ap42_L（不同端點、第一次請求）回 200 正常存檔。
  之後的規則：端點被擋就永久停用（要人工確認後加 --retry-blocked 才會再試一次），同主機其他端點當天全部跳過（跨次執行也算）。
注意：t187ap12_L 內含申報人姓名（官方公開欄位，原樣保存）；本程式不送出任何個人資料。

抓取紀錄（fetch_log.jsonl 全文摘要）：
{ll}
""")
    w(os.path.join(F, 'COVERAGE.txt'), f"""ext_daily_snapshot 涵蓋（{NOW}）
================================================================
每個端點一個資料夾，一個資料日一檔 <資料日>.csv.gz（JSON 端點已攤平成 CSV，欄名照官方）。
{chr(10).join(cov)}

資料日的認定：取內容的日期欄（出表日期／Date／日期／資料年月）；期交所 DailyOptionsDelta 沒有日期欄，用「台北 15:00 以後抓算當天、以前算前一個平日、週末推到週五」（國定假日沒處理：假日跑會把前一交易日的資料記成假日前的平日，若該平日已存則不覆寫）。
資料日 → 可得日：
  - DailyOptionsDelta、t187ap42_L（權證）、tpex_3insti_qfii、t187ap12_L：當天收盤後（傍晚）公布 ⇒ 次一交易日開盤可用。
  - tpex_bond_ISSBD5：Date＝出表日，當天可用；轉換價是「當時有效值」，逐日累積後才有歷史。
  - sitca_fund_nav：日期＝淨值日，晚上公布 ⇒ 次一交易日可用。
  - tdcc_etf_2-41：資料年月＝月底保管狀況，次月中旬後公布 ⇒ 保守用次月 20 日。
核對：首次實跑 2026-12-05（週六），各端點列數見上；tpex_3insti_qfii 可與 raw/ext_ownership/tpex_qfii_daily 同日檔比對。
""")


if __name__ == '__main__':
    which = set(os.sys.argv[1:]) or {'events', 'cb', 'macro', 'snapshot'}
    if 'events' in which: events()
    if 'cb' in which and os.path.exists(os.path.join(HERE, 'cb_stats.json')): cb()
    if 'macro' in which: macro()
    if 'snapshot' in which: snapshot()
    print('ok')
