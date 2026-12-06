#!/usr/bin/env python3
"""MON-50 檔案完整性、抓取紀錄、舊式表格、國發會抽查（監控員自寫；不 import DATA-06 程式；不連網）。一律 python3 -I -B。
用法：python3 -I -B mon50_files_logs.py <raw/ext_macro_vintage> <scratch_dir_for_pdftotext>
"""
import sys, os, re, json, csv, hashlib, html, subprocess, datetime, collections
B = sys.argv[1]; SCR = sys.argv[2]
os.makedirs(SCR, exist_ok=True)

print('== 1. 每個下載檔 .sha256 是否吻合')
n = ok = 0; bad = []; nosha = []
for root, ds, fs in os.walk(B):
    if '/scripts' in root: continue
    for f in fs:
        p = os.path.join(root, f)
        if f.endswith('.sha256'):
            n += 1
            exp = open(p).read().split()[0]
            q = p[:-7]
            if not os.path.exists(q): bad.append((q, 'missing')); continue
            got = hashlib.sha256(open(q, 'rb').read()).hexdigest()
            if got == exp: ok += 1
            else: bad.append((q, exp[:12], got[:12]))
        elif not (f.endswith('.fetched_at') or f.endswith('.jsonl')) and root.split(os.sep)[-1] not in ('',) and \
                any(seg in root for seg in ('/cbc/list', '/cbc/news', '/cbc/attach', '/cbc/probe', '/cbc/snapshots', '/ndc/lists', '/ndc/monthly_pdf', '/ndc/snapshots')):
            if not os.path.exists(p + '.sha256'): nosha.append(os.path.relpath(p, B))
print('  .sha256 檔', n, '吻合', ok, '不符／缺', len(bad), bad[:5])
print('  下載目錄內沒有 .sha256 的檔：', len(nosha), nosha[:10])

print('\n== 2. 抓取紀錄')
recs = []
for lf in ('cbc/fetch_log.jsonl', 'ndc/fetch_log.jsonl', 'cbc/monthly_fetch_log.jsonl', 'ndc/monthly_fetch_log.jsonl'):
    for line in open(os.path.join(B, lf), encoding='utf-8'):
        r = json.loads(line); r['_log'] = lf; recs.append(r)
host = collections.Counter(re.sub(r'^https?://([^/]+).*$', r'\1', r['url']) for r in recs)
fhost = collections.Counter(re.sub(r'^https?://([^/]+).*$', r'\1', r.get('final_url') or '') for r in recs)
print('  紀錄數', len(recs), {k: sum(1 for r in recs if r['_log'] == k) for k in sorted(set(r['_log'] for r in recs))})
print('  請求主機', dict(host), '；最終主機', dict(fhost))
print('  HTTP', collections.Counter(r['http'] for r in recs), '；result', collections.Counter(r['result'] for r in recs), '；curl_rc', collections.Counter(r['curl_rc'] for r in recs))
print('  任何網址含 ndc.gov.tw 但非 ws.ndc.gov.tw：', [r['url'] for r in recs if 'ndc.gov.tw' in r['url'] and '://ws.ndc.gov.tw' not in r['url']])
print('  重新導向（final_url≠url，忽略編碼差）：', [(r['url'][-40:], r['final_url'][-40:]) for r in recs
       if r.get('final_url') and urllib_unq(r['final_url']) != urllib_unq(r['url'])] if False else '見下')
import urllib.parse as U
red = [(r['url'], r['final_url']) for r in recs if r.get('final_url') and U.unquote(r['final_url']) != U.unquote(U.quote(r['url'], safe=':/?&=;%~+#,'))
       and U.unquote(r['final_url']) != U.unquote(r['url'])]
print('  重新導向筆數', len(red), red[:5])
ts = sorted(datetime.datetime.fromisoformat(r['ts']) for r in recs)
print('  時間範圍', ts[0], '～', ts[-1])
gaps = [(b - a).total_seconds() for a, b in zip(ts, ts[1:])]
print('  相鄰紀錄時間差（秒，紀錄時間為完成時間、秒精度）min', min(gaps), '；<3 秒的筆數', sum(g < 3 for g in gaps), '；=0 的筆數', sum(g == 0 for g in gaps))
same = collections.Counter(r['ts'] for r in recs); print('  同一秒多筆：', {k: v for k, v in same.items() if v > 1})
tot_sec = (ts[-1] - ts[0]).total_seconds(); print('  總秒數 %.0f，平均每請求 %.2f 秒' % (tot_sec, tot_sec / (len(recs) - 1)))
# 挑戰頁特徵掃描（全部已存 html）
chal = []
for root, ds, fs in os.walk(B):
    for f in fs:
        if f.endswith('.html'):
            b = open(os.path.join(root, f), 'rb').read()[:20000].lower()
            if any(k in b for k in (b'cf-chl', b'just a moment', b'attention required', b'access denied', b'captcha', b'cloudflare')):
                chal.append(os.path.relpath(os.path.join(root, f), B))
print('  已存 html 中含挑戰頁／Cloudflare 字樣：', len(chal), chal[:5])
print('  stderr 非空：', [r['stderr'][:80] for r in recs if r.get('stderr')][:5])

print('\n== 3. 「只有文字」列是否其實 HTML 內有舊式直欄表（準備貨幣、M1B、M2 × 月增／年增／累計）')
rows = list(csv.DictReader(open(os.path.join(B, 'cbc_m1b_m2_vintage.csv'), encoding='utf-8')))
by_sha = {}
for f in os.listdir(os.path.join(B, 'cbc/news')):
    if f.endswith('.html'):
        b = open(os.path.join(B, 'cbc/news', f), 'rb').read(); by_sha[hashlib.sha256(b).hexdigest()] = b
N = r'(-?\d+\.\d+)'
cnt = collections.Counter(); mism = []
for r in rows:
    if 'sentence_only' not in r['note']: continue
    t = by_sha[r['source_file_sha256']].decode('utf-8', 'replace')
    t = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', t))).replace('Ｍ', 'M')
    m = re.search(r'M\s*1\s*B\s+M\s*2\s+' + r'\s+'.join([N] * 6), t)
    if m:
        cnt['有舊式直欄表'] += 1
        a, b2 = float(m.group(5)), float(m.group(6))
        if (a, b2) == (float(r['m1b_yoy']), float(r['m2_yoy'])): cnt['表值＝表上初值'] += 1
        else: mism.append((r['data_month'], a, b2, r['m1b_yoy'], r['m2_yoy']))
    else:
        cnt['無'] += 1
print('  sentence_only 列', sum(1 for r in rows if 'sentence_only' in r['note']), dict(cnt), '不一致', mism[:10])

print('\n== 4. 國發會：月刊 PDF 第一頁分數（pdftotext 第 1～6 頁）對 ndc_signal_vintage.csv；公布日表')
nd = list(csv.DictReader(open(os.path.join(B, 'ndc_signal_vintage.csv'), encoding='utf-8')))
pdfs = {}
for f in os.listdir(os.path.join(B, 'ndc/monthly_pdf')):
    if f.endswith('.pdf'):
        pdfs[hashlib.sha256(open(os.path.join(B, 'ndc/monthly_pdf', f), 'rb').read()).hexdigest()] = f
res = []
for r in nd:
    f = pdfs.get(r['source_file_sha256'])
    if not f: res.append((r['data_month'], 'sha 找不到 PDF')); continue
    o = os.path.join(SCR, f + '.txt')
    subprocess.run(['pdftotext', '-l', '6', '-enc', 'UTF-8', os.path.join(B, 'ndc/monthly_pdf', f), o], check=True, capture_output=True)
    s = re.sub(r'\s+', '', open(o, encoding='utf-8', errors='replace').read())
    ms = re.findall(r'(\d{2,3})年(\d{1,2})月(?:份)?景氣對策信號綜合判斷分數為(\d{1,2})分', s)
    got = [('%04d-%02d' % (int(y) + 1911, int(m)), int(sc)) for y, m, sc in ms]
    k = s.find('景氣對策信號綜合判斷分數為')
    lt = re.search(r'燈號[^；。，]{0,8}?(黃紅燈|黃藍燈|紅燈|綠燈|藍燈)(?![^；。，]{0,3}轉)', s[k:k + 90]) if k >= 0 else None   # 只看分數句後 90 字
    okk = (r['data_month'], int(r['score'])) in got
    res.append((r['data_month'], f, r['score'], r['light'], '分數吻合' if okk else ('不符 ' + str(got[:2])), lt.group(1) if lt else '?'))
for x in res: print('  ', x)
# 公布日表
pl = list(csv.reader(open(os.path.join(B, 'ndc/lists/27543_press_list.csv'), encoding='utf-8-sig')))[1:]
late = []; offs = []
for r in pl:
    m = re.match(r'(\d+)年(\d+)月份景氣概況新聞稿', r[3])
    if not m: continue
    y, mo = int(m.group(1)) + 1911, int(m.group(2))
    d = datetime.date(int(r[2][:4]), int(r[2][4:6]), int(r[2][6:8]))
    ny, nm = (y + (mo == 12), mo % 12 + 1)
    offs.append((d - datetime.date(ny, nm, 1)).days + 1)
    if (d.year, d.month) != (ny, nm): late.append(('%04d-%02d' % (y, mo), str(d)))
print('  27543 清單景氣概況新聞稿', len(offs), '則；公布日距 M+1 月 1 日第幾天 min/中位/max', min(offs), sorted(offs)[len(offs) // 2], max(offs))
print('  落在 M+2 月以後：', len(late), late)
rt = list(csv.DictReader(open(os.path.join(B, 'ndc_release_dates.csv'), encoding='utf-8')))
print('  ndc_release_dates.csv 列數', len(rt), rt[0]['data_month'], '～', rt[-1]['data_month'])
