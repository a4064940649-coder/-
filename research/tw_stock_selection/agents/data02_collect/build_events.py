#!/usr/bin/env python3
# DATA-02 資料席：事件表整理（重大訊息主旨全歷史＋各類事件表）→ raw/ext_events/
#
# 來源：研究中心既有上游倉庫 jb7k6295r7-bot/tw-stock-data 的部分複製（git show 讀，不 checkout）
#   data/mops/news/<年>.csv                 重大訊息主旨 1998～2026（上市 sii、上櫃 otc、公發 pub、興櫃 rotc…）
#   data/meta/mops_ezsearch/<年月>.csv      2015～2020 官方「公告類別」AN_CODE／AN_NAME（以日期＋時間＋代號配對補進主旨表）
#   data/meta/seo_cb_events/seo_cb_events.csv     現增／可轉債發行決議（上游分類，附 2 輪 50 則人工核對）
#   data/meta/takeover_events/takeover_events.csv 被公開收購 E1、經營權變動 E2、私募決議 E3
#   data/meta/placement_detail/placement_detail.csv  私募專區明細（應募人是否內部人／策略投資人…）
#   data/meta/treasury_buyback.csv           庫藏股買回（官方買回資訊彙總表）
# 本程式另外用寫死的主旨關鍵字規則建 11 類事件（見 KW_RULES；2026-12-05 第一輪 15 則核對後修正一次；庫藏股另依官方彙總表對帳放寬一次）。
#
# 可得日（avail_date）規則（全部表共用）：
#   發布時間 < 09:00 且發布日是交易日 → 當日開盤可用；其餘（盤中 09:00～13:30、盤後、假日）→ 下一個交易日開盤。
#   intraday=1 表示在交易日 09:00～13:30 之間發布（盤中可反應，但回測用開盤價進場時一律用 avail_date）。
#   交易日曆：2004-02-11 起用上游日K檔名＋calendar_twse.csv；更早沒有日曆，用週一～週五近似（cal_approx=1；2001 年以前週六也有交易，這段會偏晚一天）。
#
# 用法：python3 -I -B research/tw_stock_selection/agents/data02_collect/build_events.py
import os, sys, csv, io, gzip, json, re, random, subprocess, datetime, bisect, hashlib, collections

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(ROOT, 'raw', 'ext_events')
TSD = '/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/tsd'
TD = os.path.join(HERE, 'trading_days_twse_2004_2026.txt')
CAL_START = '2004-02-11'
csv.field_size_limit(10 ** 9)

TDAYS = [l.strip() for l in open(TD) if l.strip()]
TSET = set(TDAYS)


def is_tday(d):
    if d >= CAL_START:
        if d <= TDAYS[-1]: return d in TSET
        return datetime.date.fromisoformat(d).weekday() < 5
    return datetime.date.fromisoformat(d).weekday() < 5


def next_tday(d):
    x = datetime.date.fromisoformat(d)
    while True:
        x += datetime.timedelta(days=1)
        s = x.isoformat()
        if is_tday(s): return s


def avail(date, time):
    """回傳 (avail_date, intraday, cal_approx)"""
    t = (time or '').strip()
    td = is_tday(date)
    approx = 1 if date < CAL_START else 0
    if td and t and t < '09:00:00':
        return date, 0, approx
    intra = 1 if (td and t and '09:00:00' <= t < '13:30:00') else 0
    return next_tday(date), intra, approx


def gshow(path):
    return subprocess.run(['git', '-C', TSD, 'show', 'HEAD:' + path], capture_output=True, check=True).stdout


def head_commit():
    return subprocess.run(['git', '-C', TSD, 'log', '-1', '--format=%H %cI'], capture_output=True, text=True).stdout.strip()


def read_csv_bytes(b):
    return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))


def wgz(path, cols, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.part'
    with gzip.open(tmp, 'wt', encoding='utf-8', newline='', compresslevel=9) as f:
        w = csv.writer(f); w.writerow(cols)
        for r in rows: w.writerow([r.get(c, '') for c in cols])
    os.replace(tmp, path)


SRC_SHA = {}

# ---------------- 主旨關鍵字分類（2026-12-05 寫死） ----------------
COMMON_EX = ['子公司', '孫公司', '更正', '補正', '補充', '代理發言人']
KW_RULES = collections.OrderedDict([
    ('buyback_board', dict(desc='董事會決議買回本公司股份（庫藏股）',
        any=['買回本公司股份', '買回庫藏股', '實施庫藏股', '買回公司股份', '買回本公司股票', '買回本行股份', '買回本公司普通股', '買回股份', '買回本公司之股份'],
        all=[], one=['決議', '通過', '董事會'], ex=['執行完畢', '期間屆滿', '未執行', '轉讓', '變更', '停止', '取消', '終止', '結果', '未完成', '完成', '金額達', '累積', '買回期間', '基準日', '減資基準'])),
    ('capital_reduction', dict(desc='董事會／股東會決議減資（現金減資、彌補虧損減資；不含註銷庫藏股）',
        any=['減資'], all=['決議'], ex=['註銷', '庫藏股', '投資', '應收回', '修改', '不予', '債權人', '股東常會', '股東臨時會', '股東會', '換發', '基準日', '變更登記', '停止過戶', '停止買賣', '恢復', '撤銷', '取消', '終止', '核准', '生效'])),
    ('dividend_board', dict(desc='董事會決議股利分派（含季配息）',
        any=['股利', '配息', '盈餘分配', '盈餘分派', '配發現金', '分派'], all=['決議'],
        ex=['基準日', '除息', '除權', '發放日', '停止過戶', '不分派', '員工酬勞', '特別股', '公積轉增資', '修正', '調整', '更改'])),
    ('clarification', dict(desc='澄清媒體報導', any=['澄清', '媒體報導', '新聞報導'], all=[], ex=[])),
    ('agm_egm_call', dict(desc='董事會決議召開股東常會／臨時會', any=['股東常會', '股東臨時會', '股東會'], all=['召開'],
        ex=['重要決議', '決議事項', '承認', '通過', '延期', '改期', '取消', '停止過戶', '變更'])),
    ('director_election', dict(desc='董事（監察人）選任結果／全面改選', any=['選任董事', '改選董事', '全面改選', '董事改選', '補選董事', '選任獨立董事'], all=[], ex=['子公司董事', '董事長'])),
    ('chairman_change', dict(desc='董事長異動', any=['董事長異動', '董事長變動', '董事長變更', '新任董事長', '選任董事長'], all=[], ex=['副董事長異動', '副董事長變動', '副董事長變更'])),
    ('merger_split', dict(desc='董事會決議合併／股份轉換／分割', any=['合併案', '吸收合併', '股份轉換', '公司分割', '分割案', '合併為存續', '為消滅公司'],
        all=['決議'], ex=['基準日', '停止過戶', '終止', '取消', '撤銷', '核准', '生效', '換發', '債權人', '代本公司母公司', '股東會決議', '股東常會決議', '股東臨時會決議'])),
    ('cb_conv_price_adj', dict(desc='轉換公司債轉換價格調整／重設', any=['轉換價格'], all=[], ex=[])),
    ('trading_halt', dict(desc='有重大訊息待公布等原因暫停交易（不含恢復交易）', any=['暫停交易'], all=[], ex=['恢復', '繼續買賣', '轉換公司債', '公司債', '權證'])),
    ('stock_delist', dict(desc='股票終止上市／終止上櫃（不含轉市場、興櫃撤銷、公司債到期終止櫃檯買賣）', any=['終止上市', '終止上櫃', '下市'], all=[],
        ex=['轉換公司債', '公司債', '轉上市', '初次上市', '申請上市', '轉申請', '興櫃', '輔導', '增資股票', '股款繳納憑證', '權證', '存託憑證', '子公司', '恢復'])),
])


def classify(subj_nospace):
    out = []
    for k, r in KW_RULES.items():
        s = subj_nospace
        if any(e in s for e in COMMON_EX): continue
        if r['all'] and not all(a in s for a in r['all']): continue
        if r.get('one') and not any(a in s for a in r['one']): continue
        if not any(a in s for a in r['any']): continue
        if any(e in s for e in r['ex']): continue
        out.append(k)
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    commit = head_commit()
    print('上游 HEAD', commit, flush=True)

    # ---- ezsearch 官方公告類別（2015～2020） ----
    ez = {}
    ez_codes = collections.Counter()
    for y in range(2015, 2021):
        for m in range(1, 13):
            p = 'data/meta/mops_ezsearch/%d-%02d.csv' % (y, m)
            b = gshow(p); SRC_SHA[p] = hashlib.sha256(b).hexdigest()
            for r in read_csv_bytes(b):
                cd = r['CDATE'].split('/')
                if len(cd) != 3 or not r['CTIME']: continue
                d = '%04d-%s-%s' % (int(cd[0]) + 1911, cd[1], cd[2])
                ez[(d, r['CTIME'].strip(), r['COMPANY_ID'].strip())] = (r['AN_CODE'], r['AN_NAME'])
                ez_codes[(r['AN_CODE'], r['AN_NAME'])] += 1
    print('ezsearch 鍵', len(ez), flush=True)

    # ---- 主旨全歷史 ----
    news_cols = ['stock_id', 'date', 'time', 'market', 'name', 'serial', 'subject', 'avail_date', 'intraday', 'cal_approx', 'an_code', 'an_name', 'kw_class']
    kw_rows = []
    news_stats = []
    ez_hit = collections.Counter(); ez_tot = collections.Counter()
    last30 = {}
    for y in range(1998, 2027):
        p = 'data/mops/news/%d.csv' % y
        b = gshow(p); SRC_SHA[p] = hashlib.sha256(b).hexdigest()
        rows = read_csv_bytes(b)
        out = []
        miss_time = 0; mk = collections.Counter()
        for r in rows:
            d, t = r['date'].strip(), r['time'].strip()
            if not t: miss_time += 1
            ad, intra, approx = avail(d, t)
            sid = r['stock_id'].strip()
            subj = r['subject'].replace('\r', ' ').replace('\n', ' ').strip()
            e = ez.get((d, t, sid)) if 2015 <= y <= 2020 else None
            if 2015 <= y <= 2020 and r['market'] in ('sii', 'otc'):
                ez_tot[y] += 1
                if e: ez_hit[y] += 1
            cls = classify(re.sub(r'\s+', '', subj))
            rec = dict(stock_id=sid, date=d, time=t, market=r['market'], name=r['name'].strip(), serial=r['serial'], subject=subj,
                       avail_date=ad, intraday=intra, cal_approx=approx, an_code=e[0] if e else '', an_name=e[1] if e else '', kw_class='|'.join(cls))
            out.append(rec); mk[r['market']] += 1
            for c in cls:
                dd = datetime.date.fromisoformat(d)
                prev = last30.get((sid, c))
                rep = 1 if (prev and (dd - prev).days <= 30) else 0
                if not rep: last30[(sid, c)] = dd
                kw_rows.append(dict(stock_id=sid, date=d, time=t, market=r['market'], name=rec['name'], category=c, subject=subj, avail_date=ad,
                                    intraday=intra, cal_approx=approx, repeat30=rep, an_code=rec['an_code'], serial=r['serial']))
        out.sort(key=lambda r: (r['date'], r['time'], r['stock_id'], r['serial']))
        wgz(os.path.join(OUT, 'news_subjects', 'news_%d.csv.gz' % y), news_cols, out)
        ds = [r['date'] for r in out]
        news_stats.append(dict(year=y, rows=len(out), first=min(ds) if ds else '', last=max(ds) if ds else '', miss_time=miss_time,
                               markets=dict(mk), stocks=len(set(r['stock_id'] for r in out))))
        print(y, len(out), flush=True)
        del rows, out

    kw_cols = ['stock_id', 'date', 'time', 'market', 'name', 'category', 'subject', 'avail_date', 'intraday', 'cal_approx', 'repeat30', 'an_code', 'serial']
    wgz(os.path.join(OUT, 'events', 'ev_news_keyword.csv.gz'), kw_cols, kw_rows)

    # ---- 上游分類事件表（加 avail_date） ----
    tabs = {}
    for name, p in [('seo_cb', 'data/meta/seo_cb_events/seo_cb_events.csv'), ('takeover', 'data/meta/takeover_events/takeover_events.csv'),
                    ('placement', 'data/meta/placement_detail/placement_detail.csv'), ('buyback', 'data/meta/treasury_buyback.csv')]:
        b = gshow(p); SRC_SHA[p] = hashlib.sha256(b).hexdigest()
        tabs[name] = (read_csv_bytes(b), list(csv.reader(io.StringIO(b.decode('utf-8-sig'))))[0])

    def add_avail(rows, dk='date', tk='time'):
        for r in rows:
            ad, intra, approx = avail(r[dk], r.get(tk, ''))
            r['avail_date'], r['intraday'], r['cal_approx'] = ad, intra, approx
        return rows

    rows, cols = tabs['seo_cb']; add_avail(rows)
    for r in rows:
        r['category'] = ('seo' if r['class'] == 'seo' else 'cb') + ('_ipo' if r['ipo'] == '1' else '') + ('_overseas' if r['overseas'] == '1' else '') + ('_private' if r['private'] == '1' else '')
    wgz(os.path.join(OUT, 'events', 'ev_seo_cb.csv.gz'), cols + ['category', 'avail_date', 'intraday', 'cal_approx'], rows)
    seo_rows = rows

    rows, cols = tabs['takeover']; add_avail(rows)
    for r in rows:
        r['category'] = {'E1': 'tender_offer_target', 'E2': 'control_change', 'E3': 'private_placement_board'}[r['class']] + ('_followup' if r.get('followup') == '1' else '')
    wgz(os.path.join(OUT, 'events', 'ev_takeover.csv.gz'), cols + ['category', 'avail_date', 'intraday', 'cal_approx'], rows)
    tk_rows = rows

    rows, cols = tabs['placement']
    for r in rows:
        r['avail_date_rule'] = '決議日 decide_date 的重訊另見 ev_takeover E3；明細欄位以 report_date（申報日）次一交易日起可用'
        rd = (r.get('report_date') or '').strip()
        r['avail_date'] = next_tday(rd) if re.fullmatch(r'\d{4}-\d{2}-\d{2}', rd) else ''
    wgz(os.path.join(OUT, 'events', 'ev_placement_detail.csv.gz'), cols + ['avail_date'], rows)
    pl_rows = rows

    rows, cols = tabs['buyback']
    for r in rows:
        bd = r['board_date'].strip()
        r['avail_date'] = next_tday(bd) if bd else ''
    wgz(os.path.join(OUT, 'events', 'ev_treasury_buyback.csv.gz'), cols + ['avail_date'], rows)
    bb_rows = rows

    # ---- 合併長表：代號、公告日期時間、類別、主旨 ----
    allr = []
    for r in seo_rows:
        allr.append(dict(stock_id=r['stock_id'], date=r['date'], time=r['time'], category=r['category'], subject=r['subject'], avail_date=r['avail_date'], intraday=r['intraday'], source='ev_seo_cb', market=r['market']))
    for r in tk_rows:
        allr.append(dict(stock_id=r['stock_id'], date=r['date'], time=r['time'], category=r['category'], subject=r['subject'], avail_date=r['avail_date'], intraday=r['intraday'], source='ev_takeover', market=r['market']))
    for r in bb_rows:
        allr.append(dict(stock_id=r['stock_id'], date=r['board_date'], time='', category='treasury_buyback_official_p' + r['purpose'], subject='庫藏股買回（官方彙總表）目的%s 預定 %s 股 區間 %s～%s 元 期間 %s～%s' % (r['purpose'], r['planned_shares'], r['price_low'], r['price_high'], r['period_start'], r['period_end']),
                         avail_date=r['avail_date'], intraday='', source='ev_treasury_buyback', market=r['market']))
    for r in kw_rows:
        if r['repeat30'] == 0:
            allr.append(dict(stock_id=r['stock_id'], date=r['date'], time=r['time'], category='kw_' + r['category'], subject=r['subject'], avail_date=r['avail_date'], intraday=r['intraday'], source='ev_news_keyword', market=r['market']))
    allr.sort(key=lambda r: (r['date'], r['time'], r['stock_id'], r['category']))
    wgz(os.path.join(OUT, 'events', 'events_all.csv.gz'), ['stock_id', 'date', 'time', 'avail_date', 'intraday', 'market', 'category', 'subject', 'source'], allr)

    # ---- 人工核對用抽樣（每類 15 則，seed 20261205） ----
    rnd = random.Random(20261205)
    samp = []
    bycat = collections.defaultdict(list)
    for r in kw_rows:
        if r['repeat30'] == 0: bycat[r['category']].append(r)
    for c, L in bycat.items():
        for r in rnd.sample(L, min(15, len(L))):
            samp.append(dict(category=c, stock_id=r['stock_id'], date=r['date'], subject=r['subject'], an_code=r['an_code']))
    wgz(os.path.join(OUT, 'events', 'kw_sample15.csv.gz'), ['category', 'stock_id', 'date', 'an_code', 'subject'], samp)

    # ---- 統計 ----
    stats = dict(upstream_head=commit, built=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'), src_sha256=SRC_SHA, news=news_stats,
                 ezsearch_match={str(y): [ez_hit[y], ez_tot[y]] for y in sorted(ez_tot)},
                 ez_codes=[[k[0], k[1], v] for k, v in ez_codes.most_common()],
                 kw={('%s|rep%d' % k): v for k, v in collections.Counter((r['category'], r['repeat30']) for r in kw_rows).items()},
                 kw_year={c: dict(collections.Counter(r['date'][:4] for r in L)) for c, L in bycat.items()},
                 seo_cb=dict(collections.Counter(r['category'] for r in seo_rows)), takeover=dict(collections.Counter(r['category'] for r in tk_rows)),
                 seo_range=[min(r['date'] for r in seo_rows), max(r['date'] for r in seo_rows)], tk_range=[min(r['date'] for r in tk_rows), max(r['date'] for r in tk_rows)],
                 placement=[len(pl_rows), min(r['decide_date'] for r in pl_rows if r['decide_date']), max(r['decide_date'] for r in pl_rows if r['decide_date'])],
                 buyback=[len(bb_rows), min(r['board_date'] for r in bb_rows), max(r['board_date'] for r in bb_rows), dict(collections.Counter(r['purpose'] for r in bb_rows))],
                 events_all=len(allr), events_all_cat=dict(collections.Counter(r['category'] for r in allr)))
    json.dump(stats, open(os.path.join(HERE, 'events_stats.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('done', len(allr))


if __name__ == '__main__':
    main()
