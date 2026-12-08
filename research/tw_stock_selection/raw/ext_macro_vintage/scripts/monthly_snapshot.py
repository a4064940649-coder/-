# DATA-06 每月保存腳本（DATA-08 修訂，2026-12-06，MON-50 勘誤五～九）：只抓「當月最新發布」，同 DATA-06 規則
# （fetchlib：主機白名單、跨程序互斥鎖、相鄰請求開始間隔 ≥3 秒、通用 UA、遇 403/429/挑戰頁即停該站、不重試）。
# 追加不覆蓋：原始檔存 cbc|ndc/snapshots/<抓取日 YYYYMMDD>/...（國發會月刊 PDF 存 ndc/monthly_pdf/，與 DATA-06 同處）；已存在就不再抓；
#   整理表只追加「表上沒有的資料月」，既有列一律不改。
# 內容：
#   1. 央行新聞稿清單第 1～3 頁 → 「N年N月金融情況」新聞稿 → 解析日平均 M1B／M2 年增率初值 → 追加 cbc_m1b_m2_vintage.csv
#      取值與組列和 build_cbc_table.py 共用同一段程式（cbc_parse.release_record()／build_row()）：文字句＞表；文字與表都有時互核，
#      不一致 → 錯誤、不寫表（除非原始檔 sha256 已登錄於 cbc_parse.ADJUDICATED）；「貨幣總計數」段未見「日平均」字樣 → 錯誤、不寫表；
#      另以同日快照 EF15M01（日平均）數值核對：合 EF17M01（月底數）或兩者都不合 → 錯誤、不寫表（EF15 尚未含該月時只記 log）。
#      note 以「monthly_snapshot <YYYYMMDD>」開頭。追加後自動跑 build_cbc_table.py --verify（由 cbc/news/＋cbc/snapshots/ 重建，須與現表逐列相同）。
#      有任何錯誤時程式結束碼 1，log 開頭列「錯誤」。（CBC-FIX 2026-12-08）
# 下載失敗與壞檔（MON-CBC 修正）：
#   - 非 200（404、500 等）：fetchlib 不存檔；本程式記「未取得」事件、不重試，照常處理其餘項目。
#   - 403／429／挑戰頁：fetchlib 丟 Blocked → 該站停止（寫 .stopped_hosts.json），之後不再請求，不重試、不繞過。
#   - 200 但內容不是預期格式（例如 HTML 維護頁）：檔案移到 quarantine/<來源>/<原路徑>（不在 snapshots/ 內，重建不會讀到），記「未取得」。
#     既有快照若是壞檔，先移去隔離區再抓一次（新一次執行的正常補抓，不是對同一失敗回應重試）。
#   - EF15M01 未取得時，新聞稿照常解析寫表（只少了數值核對，log 記明）；新聞稿本身未取得 → 該月不寫表，下次執行自動補抓。
#   - 403／429（含之前已停站）：該項與本次尚未處理的資料月都記「未取得（403／429）」，立即停止該站，不重試、不繞過。
#   - 「未取得」事件同時寫 snapshots/unfetched_events.jsonl。結束碼：有錯誤 1；有站台被擋（403／429）3；其餘未取得 2；全部正常 0。
#   2. 央行開放資料 EF15M01（日平均）、EF17M01（月底數）全歷史 CSV 當月版本（之後可比對逐月修正；EF17M01 是月底數初值的唯一保存管道）
#      口徑依據：央行金融統計月報頁 EF15＝「A.日平均數」、EF17＝「B.月底數」；年資料結構；新聞稿日平均初值與 EF15 逐月吻合（MON-50）。
#   3. 國發會（ws.ndc.gov.tw，data.gov.tw 31564／27543 清單）：31564 清單上尚未下載過的每一份「臺灣景氣指標月刊」PDF（同一期兩份也都抓；
#      以網址判斷是否已抓，檔名 <期號>_<序號>.pdf 與 ndc_monthly_fetch.py 同規則）→ 初值分數 → 追加 ndc_signal_vintage.csv
#      （www.ndc.gov.tw、index.ndc.gov.tw 為 Cloudflare 403，不在白名單，不抓）
# 主機白名單：www.cbc.gov.tw、ws.ndc.gov.tw（本檔 ALLOWED_HOSTS，須與 fetchlib.ALLOWED_HOSTS 相同，啟動時核對）；
#   停止主機：www.ndc.gov.tw、index.ndc.gov.tw（本檔 STOP_HOSTS，Cloudflare 403，永不請求）。
#   清單內其他主機的連結一律拒絕、記錄、略過；本檔先檢查一次、fetchlib.fetch() 發請求前（含每一跳重導）再檢查一次。
# 請求：經 fetchlib 跨程序鎖逐一發出（不並行），相鄰請求開始間隔 ≥3.2 秒（fetchlib.GAP）。
# 順序（CBC-FIX）：先抓 EF15M01／EF17M01，再抓新聞稿（新聞稿初值要和同日 EF15 核對）。
# 用法（每月 25 日後、下個月第 2 個交易日前跑一次即可）：
#   cd research/tw_stock_selection/raw/ext_macro_vintage && python3 -I -B scripts/monthly_snapshot.py [--dry]
import sys, os, re, csv, json, hashlib, datetime, subprocess, tempfile, glob, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetchlib as F
import cbc_parse as P

ALLOWED_HOSTS = ('www.cbc.gov.tw', 'ws.ndc.gov.tw')
STOP_HOSTS = ('www.ndc.gov.tw', 'index.ndc.gov.tw')
assert tuple(F.ALLOWED_HOSTS) == ALLOWED_HOSTS and set(STOP_HOSTS) <= set(F.KNOWN_BLOCKED), 'fetchlib 白名單／停止主機與 monthly_snapshot 不一致'
assert F.GAP >= 3.2, 'fetchlib.GAP 小於 3.2 秒'

def host_ok(url):
    """本檔的主機白名單（第一道）；回 (ok, 原因)。"""
    import urllib.parse
    try: u = urllib.parse.urlsplit(url); h = (u.hostname or '').lower()
    except Exception as e: return False, 'URL 無法解析：%s' % e
    if h in STOP_HOSTS: return False, '停止主機 %s（不請求）' % h
    if u.scheme != 'https': return False, '非 https'
    if h not in ALLOWED_HOSTS: return False, '主機 %s 不在白名單 %s' % (h, ALLOWED_HOSTS)
    return True, ''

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

def csv_ok(b):
    """國發會清單 CSV 是否為預期格式（非 HTML、至少 2 列且每列 ≥4 欄）。"""
    try:
        t = b.decode('utf-8-sig')
        rows = [r for r in csv.reader(t.splitlines()) if r]
        return not t.lstrip().startswith('<') and len(rows) >= 2 and all(len(r) >= 4 for r in rows[:5])
    except Exception: return False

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
    LOG = []; ERR = []; UNF = []; BLK = []
    def say(*a):
        s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.append(s)
    def error(*a):
        s = '錯誤 ' + ' '.join(str(x) for x in a); ERR.append(s); say(s)
    def unfetched(what, why, url=''):
        UNF.append(dict(ts=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'), run=TODAY, what=what, reason=why, url=url))
        say('未取得', what, '：', why)
    def blocked(what, e):
        BLK.append(str(e)); unfetched(what, '未取得（403／429）：站台被擋，立即停止該站、不重試、不繞過（%s）' % e)
    def quarantine(path, source, rel, why):
        """壞檔移出快照目錄（連同 .sha256／.fetched_at），重建不會讀到；同日重跑會重新下載。"""
        dst = os.path.join(F.BASE, 'quarantine', source, rel); k = 1
        while os.path.exists(dst): dst = os.path.join(F.BASE, 'quarantine', source, rel) + '.%d' % k; k += 1
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        for suf in ('', '.sha256', '.fetched_at'):
            if os.path.exists(path + suf): os.replace(path + suf, dst + suf)
        say('隔離壞檔：', os.path.relpath(path, F.BASE), '→', os.path.relpath(dst, F.BASE), '（%s）' % why)
    def get(url, source, rel, valid=None, what=''):
        """回 (path, body)；白名單拒絕、非 200、內容格式不符時回 (None, b'')（後兩者記「未取得」）；被擋（403／429／挑戰頁）丟 F.Blocked。"""
        what = what or rel
        ok0, why0 = host_ok(url)
        if not ok0:
            say('拒絕（主機白名單），未請求：', why0, url); return None, b''
        if dry:
            ok, host, why = F.check_url(url)
            say('[dry] 會抓' if ok else '[dry] 會拒絕（%s）' % why, url); return None, b''
        try:
            p, b, rec = F.fetch(url, source, rel, log_name='monthly_fetch_log.jsonl')
            if rec.get('cached') and valid and not valid(b):
                quarantine(p, source, rel, '既有快照內容格式不符')
                p, b, rec = F.fetch(url, source, rel, log_name='monthly_fetch_log.jsonl')
        except F.HostRejected as e:
            say('拒絕（主機白名單），未請求：', e); return None, b''
        if not rec.get('cached') and rec.get('result') != 'ok':
            unfetched(what, 'HTTP %s（%s），未存檔、不重試' % (rec.get('http'), rec.get('result')), url); return None, b''
        if valid and not valid(b):
            if p and os.path.exists(p): quarantine(p, source, rel, '內容格式不符')
            unfetched(what, '回應內容不是預期格式（可能是維護頁），已隔離、不重試', url); return None, b''
        say(rec.get('http', 'cached'), rel, len(b)); return p, b

    CBC_CSV = os.path.join(F.BASE, 'cbc_m1b_m2_vintage.csv')
    NDC_CSV = os.path.join(F.BASE, 'ndc_signal_vintage.csv')

    # ---------------- 2. 央行開放資料全歷史（當月版本）：EF15M01＝日平均、EF17M01＝月底數（先抓，供第 1 節核對口徑）
    EF = {}
    for fn in ('EF15M01.csv', 'EF17M01.csv'):
        try:
            p, b = get('https://www.cbc.gov.tw/public/data/OpenData/經研處/' + fn, 'cbc', SNAP + '/' + fn, valid=P.ef_valid, what='央行 ' + fn)
            EF[fn] = b or None
            if fn == 'EF15M01.csv' and not b and not dry: say('EF15M01 未取得：本次新聞稿照常寫表，但不做 EF15 數值核對（只有「日平均」字樣檢查）')
        except F.Blocked as e:
            say('央行站被擋，停止：', e)
            for fn2 in ('EF15M01.csv', 'EF17M01.csv')[('EF15M01.csv', 'EF17M01.csv').index(fn):]: blocked('央行 ' + fn2, e)
            break

    # ---------------- 1. 央行新聞稿
    stage = ['央行新聞稿清單（本次應抓的新資料月）']; todo_dm = []
    try:
        L = set(); got_list = False
        for pg in (1, 2, 3):   # 新聞稿每頁 20 則；金融情況約每月 23 日發布，跑腳本時可能已被擠到第 2～3 頁
            p, bp = get('https://www.cbc.gov.tw/tw/lp-302-1-%d-20.html' % pg, 'cbc', SNAP + '/lp-302-1-%d-20.html' % pg,
                        valid=lambda x: bool(LISTRX.search(x.decode('utf-8', 'replace'))), what='央行新聞稿清單第 %d 頁' % pg)
            if bp:
                got_list = True
                L |= set(LISTRX.findall(bp.decode('utf-8', 'replace')))
        if got_list:
            done = have(CBC_CSV)
            groups = collections.defaultdict(list)
            for d, h, t in sorted(L):
                if not (h and re.search(r'\d{2,3}年\d{1,2}月(份)?金融情況', t)) or t.startswith('提前發布'): continue
                m = re.search(r'(\d{2,3})年(\d{1,2})月', t); groups[P.roc2iso(m.group(1), m.group(2))].append((d, h, t))
            appended = 0
            todo_dm[:] = [dm for dm in sorted(groups) if dm not in done]
            for dm in sorted(groups):
                if dm in done: say('央行', dm, '已在表上，略過'); continue
                stage[0] = '央行 %s 新聞稿' % dm
                recs = []
                for d, h, t in groups[dm]:
                    url = h if h.startswith('http') else 'https://www.cbc.gov.tw' + h
                    rel = SNAP + '/' + F.safe_name(os.path.basename(url))
                    pp, bb = get(url, 'cbc', rel, valid=P.looks_like_release, what='央行 %s 新聞稿' % dm)
                    if not bb: continue
                    # 同一檔（sha 相同）若已存在較早的快照目錄，build_cbc_table.py 只算最早那份 → tag 用最早日期，兩邊 note 才會逐字相同
                    sh = hashlib.sha256(bb).hexdigest(); day0 = TODAY
                    for q in sorted(glob.glob(os.path.join(F.BASE, 'cbc/snapshots/*', os.path.basename(rel)))):
                        if hashlib.sha256(open(q, 'rb').read()).hexdigest() == sh: day0 = min(day0, os.path.basename(os.path.dirname(q)))
                    r = P.release_record(bb, t, d, url, name=rel, tag='monthly_snapshot %s' % day0,
                                         ef15_bytes=EF.get('EF15M01.csv') or b'', ef17_bytes=EF.get('EF17M01.csv'))
                    if r.get('ef_check'): say('央行', dm, 'EF15 核對', r['ef_check'])
                    recs.append(r)
                todo_dm.remove(dm)   # 本月下載階段已結束（之後的 403／429 不再算到本月）
                if not recs:
                    if not dry: say('央行', dm, '未取得：本次不寫表，下次執行會再抓')
                    continue
                row, errs = P.build_row(recs)
                if errs:
                    for e in errs: error('央行', dm, '未寫表（原始檔已存）：', e)
                    continue
                append(CBC_CSV, row)
                done.add(dm); appended += 1
                say('央行', dm, '追加', row['m1b_yoy'], row['m2_yoy'], row['口徑'], row['release_date'], row['note'])
            if not dry:
                # 兩支程式互相核對：由 cbc/news/＋cbc/snapshots/ 重建，須與（追加後的）現表逐列相同
                cp = subprocess.run([sys.executable, '-I', '-B', os.path.join(F.BASE, 'scripts', 'build_cbc_table.py'), F.BASE, '--verify'],
                                    capture_output=True, text=True)
                last = (cp.stdout.strip().splitlines() or [''])[-1]
                if cp.returncode != 0: error('build_cbc_table.py --verify 失敗（exit %d）：' % cp.returncode, cp.stdout[-1500:], cp.stderr[-500:])
                else: say('重建核對：', last)
    except F.Blocked as e:
        say('央行站被擋，停止：', e)
        if todo_dm:
            for dm in list(todo_dm): blocked('央行 %s 新聞稿' % dm, e)
        else: blocked(stage[0], e)

    # ---------------- 3. 國發會月刊
    nstage = ['國發會月刊清單']
    try:
        p, b = get('https://ws.ndc.gov.tw/Download.ashx?u=LzAwMS9hZG1pbmlzdHJhdG9yLzEwL3JlbGZpbGUvMC85ODYyL2ZiNmYyNmZlLWE0YzctNGYzOC04M2MwLTc4NjFmYmRjZjYzZi5jc3Y%3d&n=6Ie654Gj5pmv5rCj5oyH5qiZ5pyI5YiKLmNzdg%3d%3d&icon=..csv',
                   'ndc', SNAP + '/31564_monthly_list.csv', valid=csv_ok, what='國發會月刊清單')
        p2, b2 = get('https://ws.ndc.gov.tw/Download.ashx?u=LzAwMS9hZG1pbmlzdHJhdG9yLzEwL3JlbGZpbGUvNTc4MS8yNTEzOS85MThmYjdmMi00MTY1LTQ0ZjUtYjIzOC01NDc4NWQ0ODBlZTEuY3N2&n=5pyA5paw5pmv5rCj5qaC5rOB5paw6IGe56i%2fLmNzdg%3d%3d&icon=.csv',
                     'ndc', SNAP + '/27543_press_list.csv', valid=csv_ok, what='國發會新聞稿清單')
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
                say('未抓列數 > %d，只抓期號最新、合計不超過 %d 列的整期（同期兩份不拆開），其餘請人工確認清單' % (MAX_NEW_PDF, MAX_NEW_PDF))
                # 以「期」為單位截斷：同一期的兩份 PDF 不會被拆開（勘誤九）
                keep, n = set(), 0
                for per_no in sorted({r[1] for r in todo}, reverse=True):
                    k = sum(1 for r in todo if r[1] == per_no)
                    if n + k > MAX_NEW_PDF and keep: break
                    keep.add(per_no); n += k
                todo = [r for r in todo if r[1] in keep]
            ndc_done = have(NDC_CSV)
            for r in todo:
                per[r[1]] += 1
                name = 'monthly_pdf/%s_%d.pdf' % (r[1], per[r[1]])
                nstage[0] = '國發會月刊 %s' % name
                pp, bb = get(r[4], 'ndc', name, valid=lambda x: x[:5] == b'%PDF-', what='國發會月刊 %s' % name)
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
        blocked(nstage[0] + '（及本次其後項目）', e)

    if not dry:
        os.makedirs(os.path.join(F.BASE, 'snapshots'), exist_ok=True)
        with open(os.path.join(F.BASE, 'snapshots', 'monthly_snapshot_log.txt'), 'a', encoding='utf-8') as f:
            f.write('== %s\n%s\n' % (datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
                                    '\n'.join((['錯誤 %d 筆（見下）' % len(ERR)] if ERR else []) + (['未取得 %d 項（見下）' % len(UNF)] if UNF else []) + LOG)))
        if UNF:
            with open(os.path.join(F.BASE, 'snapshots', 'unfetched_events.jsonl'), 'a', encoding='utf-8') as f:
                for e in UNF: f.write(json.dumps(e, ensure_ascii=False) + '\n')
    run.errors = ERR; run.unfetched = UNF; run.blocked = BLK
    return LOG

if __name__ == '__main__':
    run(dry='--dry' in sys.argv)
    if run.errors:
        print('有 %d 筆錯誤，結束碼 1：' % len(run.errors)); [print(' ', e) for e in run.errors]
        sys.exit(1)
    if run.blocked:
        print('站台被擋（403／429），結束碼 3；未取得 %d 項：' % len(run.unfetched)); [print(' ', e['what'], e['reason']) for e in run.unfetched]
        sys.exit(3)
    if run.unfetched:
        print('有 %d 項未取得（下次執行會補抓），結束碼 2：' % len(run.unfetched)); [print(' ', e['what'], e['reason']) for e in run.unfetched]
        sys.exit(2)
