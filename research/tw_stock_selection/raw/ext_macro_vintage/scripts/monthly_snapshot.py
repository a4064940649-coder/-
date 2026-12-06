# DATA-06 每月保存腳本：只抓「當月最新發布」，同 DATA-06 規則（間隔 ≥3 秒、通用 UA、遇 403/429/挑戰頁即停該站、不重試）。
# 追加不覆蓋：原始檔存 snapshots/<抓取日 YYYYMMDD>/...（已存在就不再抓）；整理表只追加「表上沒有的資料月」，既有列一律不改。
# 內容：
#   1. 央行新聞稿清單第 1 頁 → 最新「N年N月金融情況」新聞稿 → 解析日平均 M1B／M2 年增率初值 → 追加 cbc_m1b_m2_vintage.csv
#   2. 央行開放資料 EF17M01（日平均）、EF15M01（期底）全歷史 CSV 當月版本（之後可比對逐月修正、也是期底初值的唯一保存管道）
#   3. 國發會（ws.ndc.gov.tw，data.gov.tw 31564／27543 清單）：新一期「臺灣景氣指標月刊」PDF → 初值分數 → 追加 ndc_signal_vintage.csv
#      （www.ndc.gov.tw、index.ndc.gov.tw 為 Cloudflare 403，不抓）
# 用法（每月 25 日後、下個月第 2 個交易日前跑一次即可）：
#   cd research/tw_stock_selection/raw/ext_macro_vintage && python3 -I -B scripts/monthly_snapshot.py [--dry]
import sys, os, re, csv, json, hashlib, datetime, subprocess, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetchlib as F
import cbc_parse as P
DRY = '--dry' in sys.argv
TODAY = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d')
SNAP = 'snapshots/' + TODAY
LOG = []
def say(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.append(s)
def get(url, source, rel):
    if DRY: say('[dry] 會抓', url); return None, b''
    p, b, rec = F.fetch(url, source, rel, log_name='monthly_fetch_log.jsonl')
    say(rec.get('http', 'cached'), rel, len(b)); return p, b

CBC_CSV = os.path.join(F.BASE, 'cbc_m1b_m2_vintage.csv')
NDC_CSV = os.path.join(F.BASE, 'ndc_signal_vintage.csv')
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

# ---------------- 1. 央行新聞稿
try:
    p, b = get('https://www.cbc.gov.tw/tw/lp-302-1.html', 'cbc', SNAP + '/lp-302-1.html')
    if b:
        L = re.findall(r'<time>([\d-]+)</time><a href="([^"]*)" title="([^"]*)"', b.decode('utf-8', 'replace'))
        L += [(m[1], m[0], m[2]) for m in re.findall(r'<li><span class="num">\d+</span><time>([\d-]+)</time><a href="([^"]*)" title="([^"]*)"', b.decode('utf-8', 'replace'))]
        cand = [(d, h, t) for d, h, t in L if re.search(r'\d{2,3}年\d{1,2}月(份)?金融情況', t) and h]
        done = have(CBC_CSV)
        for d, h, t in sorted(set(cand)):
            m = re.search(r'(\d{2,3})年(\d{1,2})月', t); dm = P.roc2iso(m.group(1), m.group(2))
            if dm in done: say('央行', dm, '已在表上，略過'); continue
            url = h if h.startswith('http') else 'https://www.cbc.gov.tw' + h
            pp, bb = get(url, 'cbc', SNAP + '/' + F.safe_name(os.path.basename(url)))
            if not bb: continue
            o, _ = P.parse(bb.decode('utf-8', 'replace'))
            m1 = o.get('m1b_yoy_table', o.get('m1b_yoy_sentence')); m2 = o.get('m2_yoy_table', o.get('m2_yoy_sentence'))
            if m1 is None or m2 is None or o.get('data_month') != dm:
                say('央行', dm, '解析失敗，未寫表（原始檔已存）'); continue
            append(CBC_CSV, {'data_month': dm, 'release_date': o.get('release_date_text', d), 'm1b_yoy': m1, 'm2_yoy': m2, '口徑': '日平均',
                             'source_url': url, 'source_file_sha256': hashlib.sha256(bb).hexdigest(),
                             'note': 'monthly_snapshot %s' % TODAY})
            say('央行', dm, '追加', m1, m2)
except F.Blocked as e:
    say('央行站被擋，停止：', e)

# ---------------- 2. 央行開放資料全歷史（當月版本，含期底）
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
        rows = list(csv.reader(b.decode('utf-8-sig').splitlines()))[1:]
        rows.sort(key=lambda r: r[1])
        latest = rows[-1]
        name = 'monthly_pdf/%s_latest_%s.pdf' % (latest[1], TODAY)
        existing = [f for f in os.listdir(os.path.join(F.BASE, 'ndc/monthly_pdf')) if f.startswith(latest[1] + '_')] if os.path.isdir(os.path.join(F.BASE, 'ndc/monthly_pdf')) else []
        if existing: say('國發會月刊', latest[1], '已有', existing)
        else:
            pp, bb = get(latest[4], 'ndc', name)
            if bb:
                with tempfile.NamedTemporaryFile(suffix='.txt') as tf:
                    subprocess.run(['pdftotext', '-l', '6', pp, tf.name], check=True)
                    t1 = re.sub(r'\s+', '', open(tf.name, encoding='utf-8', errors='replace').read())
                m = re.search(r'(\d{2,3})年(\d{1,2})月景氣對策信號綜合判斷分數為(\d{1,2})分', t1)
                if m:
                    dm = '%04d-%02d' % (int(m.group(1)) + 1911, int(m.group(2))); sc = int(m.group(3))
                    if dm in have(NDC_CSV): say('國發會', dm, '已在表上')
                    else:
                        band = '紅燈' if sc >= 38 else '黃紅燈' if sc >= 32 else '綠燈' if sc >= 23 else '黃藍燈' if sc >= 17 else '藍燈'
                        append(NDC_CSV, {'data_month': dm, 'release_date': rel.get(dm, ''), 'score': sc, 'light': band, 'light_from_band': band,
                                         'source': '臺灣景氣指標月刊 %s 期（monthly_snapshot %s）' % (latest[1], TODAY), 'source_url': latest[4],
                                         'source_file_sha256': hashlib.sha256(bb).hexdigest()})
                        say('國發會', dm, '追加', sc)
                else: say('國發會月刊解析失敗（原始檔已存）')
        # 新聞稿清單有、月刊尚未出的最新資料月：只記公布日，等月刊
        say('國發會新聞稿清單最新：', max(rel.items()) if rel else '')
except F.Blocked as e:
    say('國發會 ws 站被擋，停止：', e)

if not DRY:
    os.makedirs(os.path.join(F.BASE, 'snapshots'), exist_ok=True)
    with open(os.path.join(F.BASE, 'snapshots', 'monthly_snapshot_log.txt'), 'a', encoding='utf-8') as f:
        f.write('== %s\n%s\n' % (datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'), '\n'.join(LOG)))
