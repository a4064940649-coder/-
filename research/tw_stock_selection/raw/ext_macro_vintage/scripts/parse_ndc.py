# 解析國發會「臺灣景氣指標月刊」PDF（每期第一頁即當月景氣概況新聞稿）→ 當月公布的景氣對策信號分數與燈號（初值），
# 以及新聞稿對上月的修正值。公布日取自 data.gov.tw 27543「最新景氣概況新聞稿」清單（國發會發布）。
# 用法：python3 -I -B scripts/parse_ndc.py <raw/ext_macro_vintage 路徑>
import sys, os, re, csv, glob, hashlib, subprocess, tempfile
BASE = sys.argv[1]
def band(s):
    return '紅燈' if s >= 38 else '黃紅燈' if s >= 32 else '綠燈' if s >= 23 else '黃藍燈' if s >= 17 else '藍燈'
rel = {}
for r in list(csv.reader(open(os.path.join(BASE, 'ndc/lists/27543_press_list.csv'), encoding='utf-8-sig')))[1:]:
    m = re.match(r'(\d+)年(\d+)月份景氣概況新聞稿', r[3])
    if m:
        dm = '%04d-%02d' % (int(m.group(1)) + 1911, int(m.group(2)))
        d = r[2]; rel[dm] = '%s-%s-%s' % (d[:4], d[4:6], d[6:8])
listrows = list(csv.reader(open(os.path.join(BASE, 'ndc/lists/31564_monthly_list.csv'), encoding='utf-8-sig')))[1:]
url_of = {}
import collections; cnt = collections.Counter()
for r in listrows:
    cnt[r[1]] += 1; url_of['%s_%d.pdf' % (r[1], cnt[r[1]])] = r[4]
out = []
for f in sorted(glob.glob(os.path.join(BASE, 'ndc/monthly_pdf/*.pdf'))):
    sha = hashlib.sha256(open(f, 'rb').read()).hexdigest()
    with tempfile.NamedTemporaryFile(suffix='.txt') as tf:
        subprocess.run(['pdftotext', '-l', '6', f, tf.name], check=True)
        t = open(tf.name, encoding='utf-8', errors='replace').read()
    t1 = re.sub(r'\s+', '', t)
    m = re.search(r'(\d{2,3})年(\d{1,2})月景氣對策信號綜合判斷分數為(\d{1,2})分', t1)
    if not m:
        print('未解析', f); continue
    dm = '%04d-%02d' % (int(m.group(1)) + 1911, int(m.group(2)))
    sc = int(m.group(3))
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
    out.append(dict(data_month=dm, release_date=rel.get(dm, ''), score=sc, light=light or band(sc), light_from_band=band(sc),
                    prev_month_value_in_release=prev, prev_month_revision=prevtag,
                    source='臺灣景氣指標月刊 ' + os.path.basename(f)[:6] + ' 期（第一頁景氣概況）',
                    source_url=url_of.get(os.path.basename(f), ''), source_file_sha256=sha))
# 同一資料月多份（同月兩期）時，保留內容一致者；不一致就全列並標記
by = collections.defaultdict(list)
for r in out: by[r['data_month']].append(r)
final = []
for dm in sorted(by):
    rs = by[dm]
    if len({r['score'] for r in rs}) > 1: print('同資料月分數不一致', dm, [r['score'] for r in rs])
    final.append(rs[0])
with open(os.path.join(BASE, 'ndc_signal_vintage.csv'), 'w', newline='', encoding='utf-8') as g:
    w = csv.DictWriter(g, fieldnames=list(final[0].keys())); w.writeheader(); w.writerows(final)
print(len(final), 'rows', final[0]['data_month'], final[-1]['data_month'])
