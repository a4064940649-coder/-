# DATA-06 每月保存腳本（DATA-08 修訂，2026-12-06，MON-50 勘誤五～九）：只抓「當月最新發布」，同 DATA-06 規則
# （fetchlib：主機白名單、跨程序互斥鎖、相鄰請求開始間隔 ≥3 秒、通用 UA、遇 403/429/挑戰頁即停該站、不重試）。
# 追加不覆蓋：原始檔存 cbc|ndc/snapshots/<抓取日 YYYYMMDD>/...（國發會月刊 PDF 存 ndc/monthly_pdf/，與 DATA-06 同處）；已存在就不再抓；
#   整理表只追加「表上沒有的資料月」，既有列一律不改。
# 內容：
#   1. 央行新聞稿清單第 1～3 頁 → 「N年N月金融情況」新聞稿 → 解析日平均 M1B／M2 年增率初值 → 追加 cbc_m1b_m2_vintage.csv
#      取值規則與 build_cbc_table.py 相同（共用 cbc_parse.choose()）：文字句＞表；文字與表互核，不一致時取文字、note 寫明兩者數字並標
#      「⚠待人工確認」；「貨幣總計數」段未見「日平均」字樣時 口徑 欄填「未確認」、note 標記。note 以「monthly_snapshot <YYYYMMDD>」開頭，
#      與 build_cbc_table.py 由 cbc/snapshots/ 重建的列逐字相同。
#   2. 央行開放資料 EF15M01（日平均）、EF17M01（月底數）全歷史 CSV 當月版本（之後可比對逐月修正；EF17M01 是月底數初值的唯一保存管道）
#      口徑依據：央行金融統計月報頁 EF15＝「A.日平均數」、EF17＝「B.月底數」；年資料結構；新聞稿日平均初值與 EF15 逐月吻合（MON-50）。
#   3. 國發會（ws.ndc.gov.tw，data.gov.tw 31564／27543 清單）：31564 清單上尚未下載過的每一份「臺灣景氣指標月刊」PDF（同一期兩份也都抓；
#      以網址判斷是否已抓，檔名 <期號>_<序號>.pdf 與 ndc_monthly_fetch.py 同規則）→ 初值分數 → 追加 ndc_signal_vintage.csv
#      （www.ndc.gov.tw、index.ndc.gov.tw 為 Cloudflare 403，不在白名單，不抓）
# 主機白名單：www.cbc.gov.tw、ws.ndc.gov.tw（fetchlib.ALLOWED_HOSTS）；清單內其他主機的連結一律拒絕、記錄、略過。
# 用法（每月 25 日後、下個月第 2 個交易日前跑一次即可）：
#   cd research/tw_stock_selection/raw/ext_macro_vintage && python3 -I -B scripts/monthly_snapshot.py [--dry]
import sys, os, re, csv, json, hashlib, datetime, subprocess, tempfile, glob, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetchlib as F
import cbc_parse as P

MAX_NEW_PDF = 6     # 一次最多抓幾份新月刊 PDF（清單若突然大量變動，停下來人工看）
LISTRX = re.compile(r'<time>([\d-]+)</time><a href="([^"]*)" title="([^"]*)"')

def band(sc):
    return '紅燈' if sc >= 38 else '黃紅燈' if sc >= 32 else '綠燈' if sc >= 23 else '黃藍燈' if sc >= 17 else '藍燈'

def ndc_parse_text(t1):
    """月刊第一頁景氣概況（去空白後文字）→ dict；規則與 parse_ndc.py 相同。解析不到回 None。"""
    m = re.search(r'(\d{2,3})年(\d{1,2})月景氣對策信號綜合判斷分數為(\d{1,2})分', t1)
    if not m: return None
    dm = '%04d-%02d' % (int(m.group(1)) + 1911, int(m.group(2))); sc = int(m.group(3))
    seg = t1[m.end():m.end() + 120]
    lm = re.search(r'燈號(?:續呈|由[^，。]*?轉呈|轉呈|呈|轉為)([紅黃綠藍]{1,2}燈)', seg)
    light = lm.group(1) if lm else ''
    pm = re.search(r'較(?:\d+月|上月)(上修值|下修值|修正值|)(\d{1,2})分', seg)
    if pm:
        prev = int(pm.group(2)); prevtag = pm.group(1) or '明列（未註修正）'
    else:
        pm = re.search(r'較(?:\d+月|上月)(增加|減少)(\d{1,2})分', seg)
        if pm:
            prev = sc - int(pm.group(2)) if pm.group(1) == '增加' else sc + int(pm.group(2)); prevtag = '由增減推得（未註修正）'
        elif re.search(r'(與上月相同|持平|較上月持平)', seg):
            prev = sc; prevtag = '持平（未註修正）'
        else:
            prev = ''; prevtag = '未載'
    return dict(data_month=dm, score=sc, light=light or band(sc), light_from_band=band(sc),
                prev_month_value_in_release=prev, prev_month_revision=prevtag, light_text_found=bool(light))

def pdf_text(path):
    with tempfile.NamedTemporaryFile(suffix='.txt') as tf:
        subprocess.run(['pdftotext', '-l', '6', path, tf.name], check=True)
        return re.sub(r'\s+', '', open(tf.name, encoding='utf-8', errors='replace').read())

def have(path, col='data_month'):
    if not os.path.exists(path): return set()
    return {r[col] for r in csv.DictReader(open(path, encoding='utf-8'))}

def append(path, row):
    exists = os.path.exists(path)
    fields = list(csv.DictReader(open(path, encoding='utf-8')).fieldnames) if exists else list(row.keys())
    with open(path, 'a', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if not exists: w.writeheader()
        w.writerow({k: row.get(k, '') for k in fields})

def run(dry=False, today=None):
    TODAY = today or datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d')
    SNAP = 'snapshots/' + TODAY
    LOG = []
    def say(*a):
        s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.append(s)
    def get(url, source, rel):
        """回 (path, body)；白名單拒絕時回 (None, b'') 並記錄（不發請求）；被擋丟 F.Blocked。"""
        if dry:
            ok, host, why = F.check_url(url)
            say('[dry] 會抓' if ok else '[dry] 會拒絕（%s）' % why, url); return None, b''
        try:
            p, b, rec = F.fetch(url, source, rel, log_name='monthly_fetch_log.jsonl')
        except F.HostRejected as e:
            say('拒絕（主機白名單），未請求：', e); return None, b''
        say(rec.get('http', 'cached'), rel, len(b)); return p, b

    CBC_CSV = os.path.join(F.BASE, 'cbc_m1b_m2_vintage.csv')
    NDC_CSV = os.path.join(F.BASE, 'ndc_signal_vintage.csv')

    # ---------------- 1. 央行新聞稿
    try:
        L = set(); got_list = False
        for pg in (1, 2, 3):   # 新聞稿每頁 20 則；金融情況約每月 23 日發布，跑腳本時可能已被擠到第 2～3 頁
            p, bp = get('https://www.cbc.gov.tw/tw/lp-302-1-%d-20.html' % pg, 'cbc', SNAP + '/lp-302-1-%d-20.html' % pg)
            if bp:
                got_list = True
                L |= set(LISTRX.findall(bp.decode('utf-8', 'replace')))
        if got_list:
            done = have(CBC_CSV)
            groups = collections.defaultdict(list)
            for d, h, t in sorted(L):
                if not (h and re.search(r'\d{2,3}年\d{1,2}月(份)?金融情況', t)) or t.startswith('提前發布'): continue
                m = re.search(r'(\d{2,3})年(\d{1,2})月', t); groups[P.roc2iso(m.group(1), m.group(2))].append((d, h, t))
            for dm in sorted(groups):
                if dm in done: say('央行', dm, '已在表上，略過'); continue
                recs = []
                for d, h, t in groups[dm]:
                    url = h if h.startswith('http') else 'https://www.cbc.gov.tw' + h
                    pp, bb = get(url, 'cbc', SNAP + '/' + F.safe_name(os.path.basename(url)))
                    if not bb: continue
                    o, _ = P.parse(bb.decode('utf-8', 'replace'))
                    c = P.choose(o)
                    if c['m1b'] is None or c['m2'] is None or o.get('data_month') != dm:
                        say('央行', dm, '解析失敗，未寫表（原始檔已存）', os.path.basename(url)); continue
                    recs.append(dict(c, url=url, list_date=d, release_date=o.get('release_date_text') or d, sha=hashlib.sha256(bb).hexdigest()))
                if not recs: continue
                recs.sort(key=lambda r: r['release_date'])
                r = recs[0]
                note = ['monthly_snapshot %s' % TODAY]
                if len(recs) > 1:
                    note.append('同資料月另有 %d 則：%s' % (len(recs) - 1, '；'.join('%s %s/%s' % (x['release_date'], x['m1b'], x['m2']) for x in recs[1:])))
                note += P.note_parts(r['check'], r['mismatch'], r['release_date'], r['list_date'], r['daily_avg'])
                flag = r['check'] == 'MISMATCH' or not r['daily_avg']
                if flag: note.append('⚠待人工確認')
                append(CBC_CSV, {'data_month': dm, 'release_date': r['release_date'], 'm1b_yoy': r['m1b'], 'm2_yoy': r['m2'],
                                 '口徑': '日平均' if r['daily_avg'] else '未確認',
                                 'source_url': r['url'], 'source_file_sha256': r['sha'], 'note': '；'.join(note)})
                done.add(dm)
                say('央行', dm, '追加', r['m1b'], r['m2'], r['check'], ('⚠標記：' + '；'.join(note)) if flag else '')
    except F.Blocked as e:
        say('央行站被擋，停止：', e)

    # ---------------- 2. 央行開放資料全歷史（當月版本）：EF15M01＝日平均、EF17M01＝月底數
    for fn in ('EF17M01.csv', 'EF15M01.csv'):
        try:
            get('https://www.cbc.gov.tw/public/data/OpenData/經研處/' + fn, 'cbc', SNAP + '/' + fn)
        except F.Blocked as e:
            say('央行站被擋，停止：', e); break

    # ---------------- 3. 國發會月刊
    try:
        p, b = get('https://ws.ndc.gov.tw/Download.ashx?u=LzAwMS9hZG1pbmlzdHJhdG9yLzEwL3JlbGZpbGUvMC85ODYyL2ZiNmYyNmZlLWE0YzctNGYzOC04M2MwLTc4NjFmYmRjZjYzZi5jc3Y%3d&n=6Ie654Gj5pmv5rCj5oyH5qiZ5pyI5YiKLmNzdg%3d%3d&icon=..csv',
                   'ndc', SNAP + '/31564_monthly_list.csv')
        p2, b2 = get('https://ws.ndc.gov.tw/Download.ashx?u=LzAwMS9hZG1pbmlzdHJhdG9yLzEwL3JlbGZpbGUvNTc4MS8yNTEzOS85MThmYjdmMi00MTY1LTQ0ZjUtYjIzOC01NDc4NWQ0ODBlZTEuY3N2&n=5pyA5paw5pmv5rCj5qaC5rOB5paw6IGe56i%2fLmNzdg%3d%3d&icon=.csv',
                     'ndc', SNAP + '/27543_press_list.csv')
        if b and b2:
            rel = {}
            for r in list(csv.reader(b2.decode('utf-8-sig').splitlines()))[1:]:
                m = re.match(r'(\d+)年(\d+)月份景氣概況新聞稿', r[3])
                if m: rel['%04d-%02d' % (int(m.group(1)) + 1911, int(m.group(2)))] = '%s-%s-%s' % (r[2][:4], r[2][4:6], r[2][6:8])
            rows = [r for r in list(csv.reader(b.decode('utf-8-sig').splitlines()))[1:] if len(r) >= 5 and r[4]]
            pdfdir = os.path.join(F.BASE, 'ndc/monthly_pdf')
            fetched = set(); per = collections.Counter()
            for fa in glob.glob(os.path.join(pdfdir, '*.pdf.fetched_at')):
                fetched.add(open(fa, encoding='utf-8').read().strip().split('\t', 1)[-1])
            for f in glob.glob(os.path.join(pdfdir, '*.pdf')):
                mm = re.match(r'(\d{6})_(\d+)\.pdf$', os.path.basename(f))
                if mm: per[mm.group(1)] = max(per[mm.group(1)], int(mm.group(2)))
            todo = [r for r in rows if r[4] not in fetched]
            say('國發會月刊清單 %d 列（%d 期），已抓 %d 列，未抓 %d 列：%s' % (len(rows), len({r[1] for r in rows}), len(rows) - len(todo), len(todo),
                                                               [r[1] for r in todo]))
            if len(todo) > MAX_NEW_PDF:
                say('未抓列數 > %d，只抓期號最新的 %d 列，其餘請人工確認清單' % (MAX_NEW_PDF, MAX_NEW_PDF))
                todo = sorted(todo, key=lambda r: r[1])[-MAX_NEW_PDF:]
            ndc_done = have(NDC_CSV)
            for r in todo:
                per[r[1]] += 1
                name = 'monthly_pdf/%s_%d.pdf' % (r[1], per[r[1]])
                pp, bb = get(r[4], 'ndc', name)
                if not bb or not pp: continue
                x = ndc_parse_text(pdf_text(pp))
                if not x: say('國發會月刊解析失敗（原始檔已存）', name); continue
                dm = x['data_month']
                if dm in ndc_done: say('國發會', dm, '已在表上（%s）' % name); continue
                if not x['light_text_found'] or x['light'] != x['light_from_band']:
                    say('⚠國發會', dm, '燈號文字與分數區間不一致或未找到：', x['light'], x['light_from_band'])
                append(NDC_CSV, {'data_month': dm, 'release_date': rel.get(dm, ''), 'score': x['score'], 'light': x['light'],
                                 'light_from_band': x['light_from_band'], 'prev_month_value_in_release': x['prev_month_value_in_release'],
                                 'prev_month_revision': x['prev_month_revision'],
                                 'source': '臺灣景氣指標月刊 %s 期（第一頁景氣概況；monthly_snapshot %s）' % (r[1], TODAY), 'source_url': r[4],
                                 'source_file_sha256': hashlib.sha256(bb).hexdigest()})
                ndc_done.add(dm)
                say('國發會', dm, '追加', x['score'], x['light'], name)
            # 新聞稿清單有、月刊尚未出的最新資料月：只記公布日，等月刊
            say('國發會新聞稿清單最新：', max(rel.items()) if rel else '')
    except F.Blocked as e:
        say('國發會 ws 站被擋，停止：', e)

    if not dry:
        os.makedirs(os.path.join(F.BASE, 'snapshots'), exist_ok=True)
        with open(os.path.join(F.BASE, 'snapshots', 'monthly_snapshot_log.txt'), 'a', encoding='utf-8') as f:
            f.write('== %s\n%s\n' % (datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'), '\n'.join(LOG)))
    return LOG

if __name__ == '__main__':
    run(dry='--dry' in sys.argv)
