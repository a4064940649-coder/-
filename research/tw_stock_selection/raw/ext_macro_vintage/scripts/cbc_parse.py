# 解析央行「XX年XX月金融情況」新聞稿 HTML → 資料月、公布日、日平均 M1B／M2 年增率（初值，未季調）。
# 只做字串處理；呼叫端以 python3 -I -B 執行。
# 取值規則：句子與表格各自解析，排除「累計…平均年增率」與「經調整季節性因素」的數字；兩者都有時必須一致。
# 兩者的取捨與互核統一在 choose()（文字＞表；不一致標 MISMATCH），build_cbc_table.py 與 monthly_snapshot.py 共用（DATA-08）。
import re, html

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

def choose(o):
    """DATA-08：build_cbc_table.py 與 monthly_snapshot.py 共用的取值規則（兩者必須一致）。
    優先序：文字句（新聞稿正文）＞表；文字與表都有時互核，不一致→check='MISMATCH'（取文字、note 記錄、標記待人工確認）。
    另檢查「貨幣總計數」段是否有「日平均」字樣（daily_avg）。回 dict(m1b, m2, check, mismatch, daily_avg)。"""
    m1 = o.get('m1b_yoy_sentence', o.get('m1b_yoy_table')); m2 = o.get('m2_yoy_sentence', o.get('m2_yoy_table'))
    chk = ''; mis = ''
    if 'm1b_yoy_table' in o and 'm1b_yoy_sentence' in o:
        chk = 'table=sentence' if (o['m1b_yoy_table'], o['m2_yoy_table']) == (o['m1b_yoy_sentence'], o['m2_yoy_sentence']) else 'MISMATCH'
    elif 'm1b_yoy_table' in o: chk = 'table_only'
    elif 'm1b_yoy_sentence' in o: chk = 'sentence_only'
    if chk == 'MISMATCH':
        mis = '文字 %s/%s；表 %s/%s' % (o['m1b_yoy_sentence'], o['m2_yoy_sentence'], o['m1b_yoy_table'], o['m2_yoy_table'])
    return dict(m1b=m1, m2=m2, check=chk, mismatch=mis, daily_avg=o.get('mentions_daily_avg'))

def note_parts(check, mismatch, release_date, list_date, daily_avg=True):
    """note 欄文字（與 DATA-06 原表格式相同；未見「日平均」字樣時另加警示）。"""
    note = []
    if check == 'MISMATCH': note.append('新聞稿文字與表不一致（%s），取文字' % mismatch)
    elif check != 'table=sentence': note.append('解析：' + check)
    if list_date and release_date != list_date: note.append('清單日期 %s' % list_date)
    if not daily_avg: note.append('⚠貨幣總計數段未見「日平均」字樣，口徑待人工確認')
    return note
