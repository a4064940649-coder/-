# 解析央行「XX年XX月金融情況」新聞稿 HTML → 資料月、公布日、日平均 M1B／M2 年增率（初值，未季調）。
# 只做字串處理；呼叫端以 python3 -I -B 執行。
# 取值規則：句子與表格各自解析，排除「累計…平均年增率」與「經調整季節性因素」的數字；兩者都有時必須一致。
# 兩者的取捨與互核統一在 choose()（文字＞表；不一致標 MISMATCH），build_cbc_table.py 與 monthly_snapshot.py 共用（DATA-08）。
# CBC-FIX（2026-12-08，MON-50 勘誤六補強）：
#   - 文字與表不一致 → 錯誤（不寫表），除非該檔 sha256 已列在 ADJUDICATED（人工核對原文後的裁定，須附依據）。
#   - 貨幣總計數段未見「日平均」字樣 → 錯誤（不再以「未確認」寫入）。
#   - 新增 ef_check()：以同一天快照的 EF15M01（日平均）／EF17M01（月底數）數值核對新聞稿初值確屬日平均口徑；
#     口徑依據：EF15M01＝A.日平均數、EF17M01＝B.月底數（金融統計月報頁、年資料結構、新聞稿初值 2012 起 178 月吻合；MON-50）。
#   - MON-CBC：新增 ef_valid()／looks_like_release()（判斷下載內容是否為預期格式）；ef_check() 遇壞檔回 missing，不再丟例外。
#   - 新增 release_record()／build_row()：單則新聞稿 → 紀錄（含錯誤清單）；同資料月多則 → 一列。兩支程式只透過這兩個函式取值與組列。
import re, html, csv, io, hashlib

def body_text(t):
    i = t.find('class="cp"')
    j = t.find('class="file_download"', i)
    if j < 0: j = t.find('fatfooter', i)
    s = t[i:j if j > 0 else i + 60000]
    s = re.sub(r'<script.*?</script>', '', s, flags=re.S)
    s = re.sub(r'<[^>]+>', ' ', s)
    s = html.unescape(s).replace('　', ' ').replace('\xa0', ' ')
    return re.sub(r'\s+', ' ', s)

FW = str.maketrans('０１２３４５６７８９．－％ＭＢＡ，', '0123456789.-%MBA,')

def roc2iso(y, m, d=None):
    y = int(y) + 1911
    return '%04d-%02d' % (y, int(m)) if d is None else '%04d-%02d-%02d' % (y, int(m), int(d))

N = r'(-?\d+(?:\.\d+)?)'

def _ok(s1, pos):
    pre = s1[max(0, pos - 80):pos]
    k = max(pre.rfind('。'), pre.rfind('；'))
    pre = pre[k + 1:]   # 同一句內
    if '調整季節' in pre or '季節調整' in pre or '季調' in pre: return False
    if re.search(r'(累計|平均)[^。；]{0,25}$', pre): return False
    return True

def parse(t):
    s = body_text(t).translate(FW)
    s1 = s.replace(' ', '')
    out = {}
    m = re.search(r'(\d{2,3})年(\d{1,2})月(\d{1,2})日發布', s1)
    if m: out['release_date_text'] = roc2iso(*m.groups())
    m = re.search(r'(\d{2,3})年(\d{1,2})月(?:份)?金融情況', s1)
    if m: out['data_month'] = roc2iso(*m.groups())
    # 只看「貨幣總計數」段（到「準備貨幣」段或「金融機構放款與投資」「直接金融與間接金融」段為止）
    a = s1.find('貨幣總計數')
    ends = [x for x in (s1.find('準備貨幣', a + 5), s1.find('金融機構放款與投資', a + 5), s1.find('直接金融與間接金融', a + 5), s1.find('(%)', a + 5)) if x > 0]
    b = min(ends) if ends else a + 2500
    sec = s1[a:b] if a >= 0 else s1
    cands = []
    for m in re.finditer(r'M1A(?:、|,)M1B(?:及|與)M2(?:之)?年增率(?:亦|則|均)?分別[^0-9%-]{0,14}?' + N + r'%(?:、|,)' + N + r'%(?:及|與)' + N + '%', sec):
        if _ok(sec, m.start()): cands.append((m.start(), 'triple', float(m.group(2)), float(m.group(3))))
    for m in re.finditer(r'(?:M1B(?:、|,)?(?:及|與)?M2(?:之)?)?年增率(?:亦|則|均)?分別[^0-9%-]{0,14}?' + N + r'%(?:及|與|、)' + N + '%', sec):
        if _ok(sec, m.start()) and not sec[max(0, m.start() - 4):m.start()].endswith('M1A、'):
            # 前面必須是 M1B 開頭或句首（避免抓到月增率）
            if sec[m.start():m.start() + 3] == 'M1B' or sec[max(0, m.start() - 1):m.start()] in ('。', '；', ','):
                cands.append((m.start(), 'pair', float(m.group(1)), float(m.group(2))))
    if not cands:
        m1 = [mm for mm in re.finditer(r'(?<![及、與])M1B(?![、及與,]M2)[^。；%]{0,60}?年增率[^。；]{0,45}?(?:為|至)' + N + '%', sec) if _ok(sec, mm.start())]
        m2 = [mm for mm in re.finditer(r'(?<![及、與])M2(?!月增率)[^。；%]{0,60}?年增率[^。；]{0,45}?(?:為|至)' + N + '%', sec) if _ok(sec, mm.start())]
        if m1 and m2: cands.append((0, 'separate', float(m1[0].group(1)), float(m2[0].group(1))))
    if cands:
        cands.sort()
        out['sentence_kind'] = cands[0][1]
        out['m1b_yoy_sentence'], out['m2_yoy_sentence'] = cands[0][2], cands[0][3]
    # 表（新式）：M1B 月增 年增 [累計] M2 月增 年增
    m = re.search(r'M1B\s+' + N + r'\s+' + N + r'(?:\s+' + N + r')?\s+M2\s+' + N + r'\s+' + N, s)
    if m:
        out['m1b_yoy_table'], out['m2_yoy_table'] = float(m.group(2)), float(m.group(5))
    else:
        # 表（舊式）：「M1B年增率 9.14 [7.36] M2年增率 4.65」
        s2 = re.sub(r'M\s*1\s*B\s*年\s*增\s*率', 'M1B年增率', s); s2 = re.sub(r'M\s*2\s*年\s*增\s*率', 'M2年增率', s2)
        m = re.search(r'M1B年增率\s*' + N + r'(?:\s+' + N + r')?\s+M2年增率\s*' + N, s2)
        if m: out['m1b_yoy_table'], out['m2_yoy_table'] = float(m.group(1)), float(m.group(3))
    out['mentions_daily_avg'] = ('日平均' in sec)
    return out, s

# 人工裁定：文字與表不一致、或無法自動取值的新聞稿，以原始檔 sha256 釘住。只能人工新增，每筆須寫依據。
#   take='sentence'／'table'：取該來源的數字；take='exclude'：該檔不用於整理表（例如解析不了、非金融情況新聞稿）。
ADJUDICATED = {
    '7795bf8ef7f08f533d6b078d7f39f937450b884bc3cf83c8453f6687b6bb8ab2': dict(
        data_month='2011-01', take='sentence',
        basis='民國100年1月金融情況：正文「M1B及M2年增率亦分別上升為9.35%及5.59%」，表 M2 印 5.5（少一位）；MON-50 原文檢查確認取文字正確'),
}

def choose(o, sha=None):
    """build_cbc_table.py 與 monthly_snapshot.py 共用的取值規則（兩者必須一致）。
    優先序：文字句（新聞稿正文）＞表；文字與表都有時互核，不一致 → check='MISMATCH'，並列入 errors（除非 sha 在 ADJUDICATED）。
    另檢查「貨幣總計數」段是否有「日平均」字樣（daily_avg），沒有 → errors。
    回 dict(m1b, m2, check, mismatch, daily_avg, errors, adjudicated)。"""
    adj = ADJUDICATED.get(sha) if sha else None
    m1 = o.get('m1b_yoy_sentence', o.get('m1b_yoy_table')); m2 = o.get('m2_yoy_sentence', o.get('m2_yoy_table'))
    chk = ''; mis = ''; err = []
    if 'm1b_yoy_table' in o and 'm1b_yoy_sentence' in o:
        chk = 'table=sentence' if (o['m1b_yoy_table'], o['m2_yoy_table']) == (o['m1b_yoy_sentence'], o['m2_yoy_sentence']) else 'MISMATCH'
    elif 'm1b_yoy_table' in o: chk = 'table_only'
    elif 'm1b_yoy_sentence' in o: chk = 'sentence_only'
    if chk == 'MISMATCH':
        mis = '文字 %s/%s；表 %s/%s' % (o['m1b_yoy_sentence'], o['m2_yoy_sentence'], o['m1b_yoy_table'], o['m2_yoy_table'])
        if adj and adj['take'] in ('sentence', 'table'):
            k = adj['take']; m1, m2 = o['m1b_yoy_' + k], o['m2_yoy_' + k]
        else:
            err.append('新聞稿文字與表不一致（%s），未經人工裁定' % mis)
    if m1 is None or m2 is None: err.append('M1B／M2 年增率解析失敗')
    if not o.get('mentions_daily_avg'): err.append('貨幣總計數段未見「日平均」字樣，口徑不能確認為日平均')
    if adj and adj['take'] == 'exclude': err = []
    return dict(m1b=m1, m2=m2, check=chk, mismatch=mis, daily_avg=o.get('mentions_daily_avg'), errors=err,
                adjudicated=(adj['take'] if adj else ''))

def ef_yoy(csv_bytes):
    """EF15M01／EF17M01 全歷史 CSV → {'YYYY-MM': (M1B 年增率, M2 年增率)}。"""
    rd = csv.reader(io.StringIO(csv_bytes.decode('utf-8-sig')))
    h = [c.replace(' ', '') for c in next(rd)]
    i1 = h.index('貨幣總計數-Ｍ１Ｂ-年增率'); i2 = h.index('貨幣總計數-Ｍ２-年增率')
    d = {}
    for r in rd:
        m = re.match(r'(\d{4})M(\d{2})$', r[0].strip()) if r else None
        if not m: continue
        try: d['%s-%s' % m.groups()] = (float(r[i1]), float(r[i2]))
        except (ValueError, IndexError): pass
    return d

def ef_valid(b):
    """EF15M01／EF17M01 內容是否為預期格式（CSV、含 M1B／M2 年增率欄、至少一個 YYYYMmm 列）。維護頁、錯誤頁、空檔 → False。"""
    if not b: return False
    try: return bool(ef_yoy(b))
    except Exception: return False

def looks_like_release(raw):
    """新聞稿原始檔是否為「金融情況」新聞稿頁（內文抓得到資料月與「貨幣總計數」段）。維護頁、錯誤頁、空檔 → False。
    （只判斷「是不是那一頁」；數字不一致、無日平均等屬 release_record 的錯誤，不在此處吞掉。）"""
    if not raw: return False
    try:
        o, s = parse(raw.decode('utf-8', 'replace'))
    except Exception: return False
    return bool(o.get('data_month')) and '貨幣總計數' in s

EF_TOL = 0.006   # 新聞稿印到小數 2 位；同一天的 EF15 未經修正，差應 ≤0.005

def ef_check(dm, m1b, m2, ef15_bytes=None, ef17_bytes=None):
    """以同一天快照的 EF15M01（日平均）核對新聞稿初值。回 (status, detail)：
    'ok'＝與 EF15 吻合；'eop'＝不合 EF15 但合 EF17（取到月底數，錯誤）；'mismatch'＝兩者都不合（錯誤）；
    'missing'＝沒有 EF15 檔或 EF15 尚未含該月（未做數值核對，只記 log）。"""
    if not ef15_bytes: return 'missing', '無同日 EF15M01 快照'
    if not ef_valid(ef15_bytes): return 'missing', 'EF15M01 快照格式不符（已略過）'
    if ef17_bytes is not None and not ef_valid(ef17_bytes): ef17_bytes = None
    a = ef_yoy(ef15_bytes).get(dm)
    if a is None: return 'missing', 'EF15M01 尚未含 %s' % dm
    if abs(a[0] - m1b) <= EF_TOL and abs(a[1] - m2) <= EF_TOL: return 'ok', 'EF15 %.5f/%.5f' % a
    b = ef_yoy(ef17_bytes).get(dm) if ef17_bytes else None
    if b is not None and abs(b[0] - m1b) <= EF_TOL and abs(b[1] - m2) <= EF_TOL:
        return 'eop', '新聞稿 %s/%s 合 EF17（月底數）%.5f/%.5f、不合 EF15（日平均）%.5f/%.5f' % ((m1b, m2) + b + a)
    return 'mismatch', '新聞稿 %s/%s 與 EF15（日平均）%.5f/%.5f 不合' % ((m1b, m2) + a)

def release_record(raw, title, list_date, url, name='', tag='', ef15_bytes=None, ef17_bytes=None):
    """單則「金融情況」新聞稿原始檔 → 紀錄 dict（兩支程式共用）。errors 非空＝不得寫表。
    ef15_bytes 有給（快照來源）時另做 EF15 數值核對；歷史 news/ 來源不給（EF15 已修正，不能拿來核初值）。"""
    sha = hashlib.sha256(raw).hexdigest()
    o, s = parse(raw.decode('utf-8', 'replace'))
    m = re.search(r'(\d{2,3})年(\d{1,2})月', title or '')
    dm_title = roc2iso(m.group(1), m.group(2)) if m else ''
    c = choose(o, sha)
    rec = dict(file=name, list_date=list_date, title=title, url=url, data_month=o.get('data_month') or dm_title, dm_title=dm_title,
               release_date=o.get('release_date_text') or list_date, m1b=c['m1b'], m2=c['m2'], check=c['check'],
               daily_avg=c['daily_avg'], sha=sha, tag=tag)
    if c['check'] == 'MISMATCH': rec['mismatch'] = c['mismatch']
    if c['adjudicated']: rec['adjudicated'] = c['adjudicated']
    err = list(c['errors'])
    if rec['data_month'] != dm_title: err.append('內文資料月 %s 與標題 %s 不符' % (rec['data_month'], dm_title))
    if c['adjudicated'] == 'exclude': err = []; rec['excluded'] = True
    if not err and ef15_bytes is not None and not rec.get('excluded'):
        st, det = ef_check(rec['data_month'], rec['m1b'], rec['m2'], ef15_bytes, ef17_bytes)
        rec['ef_check'] = st + '：' + det
        if st in ('eop', 'mismatch'): err.append('EF15 數值核對失敗：' + det)
    if err: rec['errors'] = err
    if c['check'] == 'MISMATCH' or err or c['m1b'] is None or rec['data_month'] != dm_title:
        i = s.find('貨幣總計數'); rec['snippet'] = s[i:i + 300]
    return rec

def build_row(recs):
    """同一資料月的紀錄 → 整理表一列（取最早公布者為初值，其他列在 note；note 開頭為該則的 tag，
    快照來源＝「monthly_snapshot <YYYYMMDD>」、news/ 來源＝空）。任何一則有錯誤 → 回 (None, 錯誤清單)，不產生列。"""
    recs = [r for r in recs if not r.get('excluded')]
    errs = ['%s %s：%s' % (r['data_month'], r.get('file') or r.get('url'), '；'.join(r['errors'])) for r in recs if r.get('errors')]
    if errs or not recs: return None, errs
    rs = sorted(recs, key=lambda r: r['release_date'])
    r = rs[0]
    note = [r['tag']] if r.get('tag') else []
    if len(rs) > 1: note.append('同資料月另有 %d 則：%s' % (len(rs) - 1, '；'.join('%s %s/%s' % (x['release_date'], x['m1b'], x['m2']) for x in rs[1:])))
    note += note_parts(r['check'], r.get('mismatch', ''), r['release_date'], r['list_date'], r['daily_avg'], r.get('adjudicated', ''))
    return {'data_month': r['data_month'], 'release_date': r['release_date'], 'm1b_yoy': r['m1b'], 'm2_yoy': r['m2'],
            '口徑': '日平均', 'source_url': r['url'], 'source_file_sha256': r['sha'], 'note': '；'.join(note)}, []

def note_parts(check, mismatch, release_date, list_date, daily_avg=True, take=''):
    """note 欄文字（與 DATA-06 原表格式相同；未見「日平均」字樣時另加警示）。"""
    note = []
    if check == 'MISMATCH': note.append('新聞稿文字與表不一致（%s），取%s' % (mismatch, '表' if take == 'table' else '文字'))
    elif check != 'table=sentence': note.append('解析：' + check)
    if list_date and release_date != list_date: note.append('清單日期 %s' % list_date)
    if not daily_avg: note.append('⚠貨幣總計數段未見「日平均」字樣，口徑待人工確認')
    return note
