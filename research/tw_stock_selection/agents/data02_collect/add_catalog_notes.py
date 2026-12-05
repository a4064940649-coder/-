#!/usr/bin/env python3
# DATA-02：把本席負責的表（raw/ext_events、ext_cb、ext_macro、ext_daily_snapshot）的內容說明與可得日規則寫進 data_catalog/catalog_notes.csv
# 可重跑：先刪掉這四個資料夾開頭的舊列，再補上；其他席位的列不動。
# 用法：python3 -I -B add_catalog_notes.py
import os, csv, glob, re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
NOTES = os.path.join(ROOT, 'data_catalog', 'catalog_notes.csv')
MINE = ('raw/ext_events', 'raw/ext_cb', 'raw/ext_macro', 'raw/ext_daily_snapshot')
COLS = ['資料夾', '檔案', '內容', '頻率', '資料日→可得日規則', '來源', '核對狀態', '備註']
EV_RULE = '發布日為交易日且時間<09:00→當日開盤；其餘（盤中、盤後、假日）→次一交易日開盤；表內 avail_date 欄已算好（2004-02-11 前用平日近似，cal_approx=1）'
UP = '上游倉庫 jb7k6295r7-bot/tw-stock-data（git show；詳見 raw/ext_events/SOURCE.txt）'


def macro_rows():
    out = []
    for d in sorted(glob.glob(os.path.join(ROOT, 'raw', 'ext_macro', '*', '*'))):
        if not os.path.isdir(d): continue
        rel = os.path.relpath(d, ROOT)
        org = rel.split('/')[2]
        name = os.path.basename(d).split('_', 1)[1] if '_' in os.path.basename(d) else os.path.basename(d)
        files = sorted(os.path.basename(f) for f in glob.glob(os.path.join(d, '*.gz')))
        src = {'cbc': '中央銀行開放資料（www.cbc.gov.tw/public/data/OpenData）', 'ndc': '國家發展委員會開放資料（ws.ndc.gov.tw）', 'dgbas': '行政院主計總處開放資料（ws.dgbas.gov.tw）'}.get(org, '')
        if org == 'cbc':
            rule = '檔名 *D01＝日表：當天收盤後公布→次一交易日；*M01＝月表：資料月 M 約 M+1 月 25 日發布→保守 M+2 月 1 日；*Q01＝季表→季底後第 3 個月 1 日；*Y01＝年表→次年 2 月；政策利率／準備率表的日期是生效日→生效日當天'
            if 'FTDOpenData' in ''.join(files): rule = 'FTDOpenData015＝日（16:00 收盤）→次一交易日開盤；016＝月平均→次月 1 日；017＝年平均→次年'
            freq = '依檔名：D 日／M 月／Q 季／Y 年'
        elif org == 'ndc':
            rule = '景氣指標：資料月 M 於 M+1 月 27 日前後公布（2018 起公布日見 27543 新聞稿清單 date 欄）→公布日次一交易日；無公布日用 M+2 月 1 日。⛔ 修正後版本（vintage 欄），非當時公布值' if '6099' in rel else '參考表（循環峰谷、新聞稿清單等），不當訊號'
            freq = '月' if '6099' in rel else '不定期'
        else:
            rule = '資料月 M 約 M+1 月上旬公布→保守 M+1 月 20 日'
            freq = '月'
        content = '%s：%s（%s）' % ({'cbc': '央行', 'ndc': '國發會', 'dgbas': '主計總處'}[org], name, '、'.join(files))
        out.append(dict(資料夾=rel, 檔案='*', 內容=content, 頻率=freq, **{'資料日→可得日規則': rule}, 來源=src, 核對狀態='見 raw/ext_macro/COVERAGE.txt',
                        備註='原檔 gzip 原樣保存；--refresh 每月更新並保留舊版 .vYYYYMMDD.gz'))
    out.append(dict(資料夾='raw/ext_macro/pricelimit', 檔案='*', 內容='每日漲跌停價：twse_pricelimit_<年>（上市；date＝適用日，limit_up/limit_down/open_base/prev_close…）、tpex_pricelimit_<年>（上櫃；date＝收盤日，close/next_limit_up/next_limit_down 給次一交易日）',
                    頻率='日', **{'資料日→可得日規則': '上市：date 當天開盤前已知（前一交易日收盤後確定）；上櫃：date 收盤後公布、next_limit_* 適用次一交易日——兩表要錯開一天對齊'},
                    來源='上游倉庫 data/universe/pricelimit、otcpricelimit（build_pricelimit.py）', 核對狀態='見 raw/ext_macro/COVERAGE.txt', 備註='2015-01-05 起'))
    return out


def main():
    old = list(csv.DictReader(open(NOTES, encoding='utf-8-sig')))
    keep = [r for r in old if not r['資料夾'].startswith(MINE)]
    R = []
    def add(folder, fn, content, freq, rule, src, chk, note=''):
        R.append({'資料夾': folder, '檔案': fn, '內容': content, '頻率': freq, '資料日→可得日規則': rule, '來源': src, '核對狀態': chk, '備註': note})
    C_EV = '見 raw/ext_events/COVERAGE.txt'
    add('raw/ext_events/news_subjects', '*', '公開資訊觀測站重大訊息主旨全歷史 1998-12～2026-12（上市、上櫃、公發、興櫃；含已下市）：代號、日期、時間、主旨、可得日；2015～2020 附官方公告類別 an_code；kw_class 關鍵字分類',
        '事件（逐則）', EV_RULE, UP + '的 data/mops/news、data/meta/mops_ezsearch', C_EV, 'market 是現在或下市前的市場別；約 160 萬則')
    add('raw/ext_events/events', 'ev_seo_cb.csv.gz', '現金增資決議／可轉債發行決議事件（董事會決議日；含私募、海外、上市前承銷旗標）1999～2026-10', '事件', EV_RULE, UP + '的 data/meta/seo_cb_events', C_EV + '（上游 50 則核對 94%）', 'category 含 _ipo 的要排除')
    add('raw/ext_events/events', 'ev_takeover.csv.gz', '被公開收購 E1（含後續）、經營權變動 E2、私募股權決議 E3 事件 2001～2026-10', '事件', EV_RULE + '；⛔ outcome、acq_date 為事後欄', UP + '的 data/meta/takeover_events', C_EV, 'followup=1 不是新事件')
    add('raw/ext_events/events', 'ev_placement_detail.csv.gz', '私募專區明細：應募人是否內部人／策略投資人、經營權變動、價格成數、財務數字（不含應募人姓名）2003～2026-10', '事件（逐案）',
        '明細以 report_date（申報日）次一交易日起可用（avail_date 欄）；決議重訊見 ev_takeover E3', UP + '的 data/meta/placement_detail', C_EV, '2010 前舊表無是／否欄')
    add('raw/ext_events/events', 'ev_treasury_buyback.csv.gz', '庫藏股買回（官方買回資訊彙總表）：決議日、目的、預定股數、價格區間、期間、執行結果 2000-08～2026-09', '事件',
        'board_date 次一交易日（avail_date 欄）；⛔ *_now 執行結果欄是期滿後才知道', UP + '的 data/meta/treasury_buyback.csv', C_EV + '（與主旨關鍵字對帳 ±3 天 74%）')
    add('raw/ext_events/events', 'ev_news_keyword.csv.gz', '由重大訊息主旨關鍵字新建的 11 類事件：庫藏股決議、減資決議、股利決議、澄清報導、召開股東會、董事選任、董事長異動、合併／股份轉換、轉換價調整、暫停交易、終止上市櫃',
        '事件', EV_RULE + '；用 repeat30=0 當主事件', '本席 build_events.py（主旨來自 data/mops/news）', C_EV + '（每類 15 則人工核對兩輪）')
    add('raw/ext_events/events', 'events_all.csv.gz', '全部分類事件合併長表：代號、日期時間、可得日、類別、主旨、來源表', '事件', EV_RULE, '本席 build_events.py', C_EV)
    add('raw/ext_events/events', 'kw_sample15.csv.gz', '關鍵字分類人工核對抽樣（每類 15 則，seed 20261205）', '—', '不適用（核對用）', '本席 build_events.py', C_EV)
    add('raw/ext_cb/cb_daily', '*', '櫃買可轉(交)換公司債每日行情（等價／議價／合計列）：收開高低、筆數、單位、金額、均價、次日參考價與漲跌停 2007 起', '日',
        '當天收盤後公布→次一交易日開盤（avail_date 欄）；next_* 欄本來就是次一交易日用', '櫃買中心靜態 CSV（fetch_tpex_cb.py；詳見 raw/ext_cb/SOURCE.txt）', '見 raw/ext_cb/COVERAGE.txt', '價格為百元價；無成交日 close 空白')
    add('raw/ext_cb/daily_orig/N', '*', '櫃買可轉債每日行情官方原檔（cp950 原樣 gzip，一日一檔；乾淨版看 raw/ext_cb/cb_daily）', '日', '同 cb_daily', '櫃買中心 https://www.tpex.org.tw/storage/bond_zone/tradeinfo/cb/', '見 raw/ext_cb/COVERAGE.txt', '原檔有 TITLE/HEADER/BODY 列，總目錄的筆數與欄位不準')
    add('raw/ext_cb/issue_terms', '*', '轉(交)換公司債發行資料最新一份（發行日、到期日、發行額、餘額、票面利率、轉換價、賣回贖回條件）', '快照', '出表日（Date）當天可用；只有當天值，歷史要靠 ext_daily_snapshot 累積',
        '櫃買 OpenAPI bond_ISSBD5_data', '見 raw/ext_cb/COVERAGE.txt')
    snap = {
        'taifex_DailyOptionsDelta': ('期交所選擇權每日 Delta 值（逐序列）', '收盤後公布→次一交易日；資料日由抓取時間推（無日期欄）'),
        'twse_t187ap12_L': ('上市內部人持股轉讓事前申報－轉讓日報表（含申報人身分、轉讓方式、股數、有效期間）', '出表日期當天傍晚公布→次一交易日'),
        'twse_t187ap13_L': ('上市內部人持股轉讓事前申報－未轉讓日報表（2026-12-05 回擋阻頁，已停用）', '出表日期當天傍晚→次一交易日'),
        'twse_t187ap42_L': ('上市認購(售)權證每日成交資料', '交易日期收盤後公布→次一交易日'),
        'tpex_3insti_qfii': ('上櫃僑外資及陸資持股比例逐股（OpenAPI 最新一天）', 'Date 收盤後公布→次一交易日'),
        'tpex_bond_ISSBD5': ('櫃買轉(交)換公司債發行資料逐日快照（可累積轉換價、餘額歷史）', 'Date＝出表日，當天可用'),
        'sitca_fund_nav': ('投信投顧公會境內基金（含 ETF）每日淨值', '淨值日晚上公布→次一交易日'),
        'tdcc_etf_2-41': ('集保 ETF 集保月分析（月底保管數、集保戶數＝受益人數）', '資料年月次月中旬公布→保守次月 20 日'),
    }
    for k, (c, rule) in snap.items():
        if not os.path.isdir(os.path.join(ROOT, 'raw', 'ext_daily_snapshot', k)): continue  # 還沒有任何一天存檔（例：被擋停用的端點）
        add('raw/ext_daily_snapshot/' + k, '*', c + '；從 2026-12-05 起每天累積一檔', '日（月）', rule, '官方 OpenAPI／開放資料（daily_snapshot.py；詳見 raw/ext_daily_snapshot/SOURCE.txt）', '見 raw/ext_daily_snapshot/COVERAGE.txt')
    R += macro_rows()
    with open(NOTES, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(old[0].keys()) if old else COLS); w.writeheader()
        for r in keep + R: w.writerow({c: r.get(c, '') for c in (list(old[0].keys()) if old else COLS)})
    print('保留他席 %d 列，本席 %d 列' % (len(keep), len(R)))


if __name__ == '__main__':
    main()
