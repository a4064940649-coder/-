# 解析央行「XX年XX月金融情況」（舊稱可能不同）新聞稿 HTML → 資料月、公布日、日平均 M1B／M2 年增率（初值）。
# 只做字串處理，不執行下載內容。呼叫端以 python3 -I -B 執行。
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

FW = str.maketrans('０１２３４５６７８９．－％ＭＢ', '0123456789.-%MB')

def roc2iso(y, m, d=None):
    y = int(y) + 1911
    return '%04d-%02d' % (y, int(m)) if d is None else '%04d-%02d-%02d' % (y, int(m), int(d))

NUM = r'(-?\d+(?:\.\d+)?)'

def parse(t):
    s = body_text(t).translate(FW)
    s1 = s.replace(' ', '')
    out = {}
    m = re.search(r'(\d{2,3})年(\d{1,2})月(\d{1,2})日發布', s1)
    if m: out['release_date_text'] = roc2iso(*m.groups())
    # 資料月：「本(115)年10月日平均貨幣總計數」或標題「115年10月金融情況」
    m = re.search(r'(\d{2,3})年(\d{1,2})月(?:份)?金融情況', s1)
    if m: out['data_month'] = roc2iso(*m.groups())
    # 句子：「M1B及M2年增率分別(上升|下降)?為x%及y%」
    m = re.search(r'M1B及M2年增率分別(?:[^0-9%-]{0,12}?)' + NUM + r'%及' + NUM + '%', s1)
    if m: out['m1b_yoy_sentence'], out['m2_yoy_sentence'] = float(m.group(1)), float(m.group(2))
    if 'm1b_yoy_sentence' not in out:
        m = re.search(r'M1A[、,]M1B及M2年增率分別(?:[^0-9%-]{0,12}?)' + NUM + r'%[、,]' + NUM + r'%及' + NUM + '%', s1)
        if m: out['m1b_yoy_sentence'], out['m2_yoy_sentence'] = float(m.group(2)), float(m.group(3))
    # 舊表（2007～）：「M1B年增率 9.14 7.36 M2年增率 4.65 5.16」（第一個數＝當月）
    m = re.search(r'M1B年增率\s*' + NUM + r'\s+' + NUM + r'\s+M2年增率\s*' + NUM, s.replace('M1B 年增率', 'M1B年增率').replace('M2 年增率', 'M2年增率'))
    if m: out['m1b_yoy_table'], out['m2_yoy_table'] = float(m.group(1)), float(m.group(3))
    # 表：M1B 月增 年增 累計年增 ；M2 同
    m = re.search(r'M1B\s+' + NUM + r'\s+' + NUM + r'(?:\s+' + NUM + r')?\s+M2\s+' + NUM + r'\s+' + NUM, s)
    if m:
        out['m1b_mom_table'], out['m1b_yoy_table'] = float(m.group(1)), float(m.group(2))
        out['m2_mom_table'], out['m2_yoy_table'] = float(m.group(4)), float(m.group(5))
    out['mentions_daily_avg'] = ('日平均' in s1)
    out['mentions_eop'] = bool(re.search(r'(月底|期底)[^。]{0,20}(M1B|M2)', s1))
    return out, s
