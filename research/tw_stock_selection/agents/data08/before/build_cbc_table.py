# 由已下載的「金融情況」新聞稿建 cbc_m1b_m2_vintage.csv。
# 用法：python3 -I -B scripts/build_cbc_table.py <raw/ext_macro_vintage> [--out 另存路徑] [--check]
# DATA-08 修訂（MON-50 勘誤七）：
#   - 輸入同時讀 cbc/news/*.html（DATA-06 一次補抓）與 cbc/snapshots/<YYYYMMDD>/cp-*.html（monthly_snapshot.py 每月追加）。
#     snapshots 來源列的標題／清單日期取自同一快照目錄的新聞稿清單頁（lp-302-1*.html），note 以「monthly_snapshot <YYYYMMDD>」開頭，
#     與 monthly_snapshot.py 追加時寫的列逐字相同。同一檔（sha 相同）在兩處只算一次。
#   - 防呆：寫回預設路徑前與現有表逐列比對；現有表若有任何一列在重建結果中消失或內容改變（例如來源不在 news/ 與 snapshots/），
#     一律拒絕覆寫（exit 2），列出差異，不寫任何檔。只新增列可寫；完全相同則不改寫檔案。
#     要看重建結果但不動現表：--out <路徑>（problems 存 <路徑>.problems.json）；--check 只比對不寫。
#   - 取值規則改用 cbc_parse.choose()（文字＞表、互核、檢查「日平均」字樣），與 monthly_snapshot.py 共用。
import sys, os, csv, re, hashlib, json, collections, io, glob
args = [a for a in sys.argv[1:]]
BASE = args[0]
OUT = None; CHECK = '--check' in args
if '--out' in args: OUT = args[args.index('--out') + 1]
sys.path.insert(0, os.path.join(BASE, 'scripts'))
import cbc_parse as P
CSV_PATH = os.path.join(BASE, 'cbc_m1b_m2_vintage.csv')
PROB_PATH = os.path.join(BASE, 'cbc_parse_problems.json')
LISTRX = re.compile(r'<time>([\d-]+)</time><a href="([^"]*)" title="([^"]*)"')

def full(h): return h if h.startswith('http') else 'https://www.cbc.gov.tw' + h

idx = {}
for r in csv.DictReader(open(os.path.join(BASE, 'cbc/cbc_news_index.csv'), encoding='utf-8')):
    if r['href']:
        h = full(r['href'])
        idx[os.path.basename(h)] = (r['date'], r['title'], h)

# 輸入清單：(顯示名, 路徑, 索引, 來源標記)
inputs = []
for fn in sorted(os.listdir(os.path.join(BASE, 'cbc/news'))):
    if fn.endswith('.html'): inputs.append((fn, os.path.join(BASE, 'cbc/news', fn), idx, ''))
for d in sorted(glob.glob(os.path.join(BASE, 'cbc/snapshots/*/'))):
    day = os.path.basename(os.path.dirname(d))
    sidx = {}
    for lp in sorted(glob.glob(os.path.join(d, 'lp-302-1*.html'))):
        for dt, h, t in LISTRX.findall(open(lp, 'rb').read().decode('utf-8', 'replace')):
            if h: sidx[os.path.basename(full(h))] = (dt, t, full(h))
    for fn in sorted(os.listdir(d)):
        if fn.startswith('cp-') and fn.endswith('.html'):
            ix = dict(idx); ix.update(sidx)
            inputs.append(('snapshots/%s/%s' % (day, fn), os.path.join(d, fn), ix, 'monthly_snapshot %s' % day))

recs = []; bad = []; seen_sha = set()
for name, path, ix, tag in inputs:
    fn = os.path.basename(path)
    if ix.get(fn, ('', '', ''))[1].startswith('提前發布'): continue  # 說明稿，非金融情況新聞稿
    raw = open(path, 'rb').read()
    sha = hashlib.sha256(raw).hexdigest()
    if tag and sha in seen_sha: continue   # 快照與 news/（或較早快照）同一檔只算一次；news/ 內部不去重（保持 DATA-06 原行為）
    seen_sha.add(sha)
    o, s = P.parse(raw.decode('utf-8', 'replace'))
    d, title, url = ix.get(fn, ('', '', ''))
    m = re.search(r'(\d{2,3})年(\d{1,2})月', title)
    dm_title = P.roc2iso(m.group(1), m.group(2)) if m else ''
    c = P.choose(o)   # 文字＞表；不一致 MISMATCH
    rec = dict(file=name, list_date=d, title=title, url=url, data_month=o.get('data_month') or dm_title, dm_title=dm_title,
               release_date=o.get('release_date_text') or d, m1b=c['m1b'], m2=c['m2'], check=c['check'], daily_avg=c['daily_avg'],
               sha=sha)
    if c['check'] == 'MISMATCH': rec['mismatch'] = c['mismatch']
    if c['m1b'] is None or c['m2'] is None or rec['data_month'] != dm_title or c['check'] == 'MISMATCH' or not c['daily_avg']:
        rec['snippet'] = s[s.find('貨幣總計數'):s.find('貨幣總計數') + 300]; bad.append(rec)
    rec['_tag'] = tag
    recs.append(rec)
by = collections.defaultdict(list)
for r in recs:
    if r['m1b'] is not None and r['m2'] is not None and r['data_month'] == r['dm_title']:
        by[r['data_month']].append(r)
rows = []
for dm in sorted(by):
    rs = sorted(by[dm], key=lambda r: r['release_date'])
    r = rs[0]
    note = [r['_tag']] if r['_tag'] else []
    if len(rs) > 1: note.append('同資料月另有 %d 則：%s' % (len(rs) - 1, '；'.join('%s %s/%s' % (x['release_date'], x['m1b'], x['m2']) for x in rs[1:])))
    note += P.note_parts(r['check'], r.get('mismatch', ''), r['release_date'], r['list_date'], r['daily_avg'])
    if r['_tag'] and (r['check'] == 'MISMATCH' or not r['daily_avg']): note.append('⚠待人工確認')   # 與 monthly_snapshot.py 相同
    rows.append({'data_month': dm, 'release_date': r['release_date'], 'm1b_yoy': r['m1b'], 'm2_yoy': r['m2'],
                 '口徑': '日平均' if r['daily_avg'] else '未確認',
                 'source_url': r['url'], 'source_file_sha256': r['sha'], 'note': '；'.join(note)})
for r in recs: r.pop('_tag', None)

buf = io.StringIO(newline='')
w = csv.DictWriter(buf, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
new_csv = buf.getvalue().encode('utf-8')
new_prob = json.dumps(bad, ensure_ascii=False, indent=1).encode('utf-8')
print('releases', len(recs), 'rows', len(rows), rows[0]['data_month'], rows[-1]['data_month'], 'problems', len(bad))
for b in bad: print(b['file'], b['title'], b['m1b'], b['m2'], b['check'], b.get('snippet', '')[:200])
print('重建結果 sha256', hashlib.sha256(new_csv).hexdigest())

if OUT:
    open(OUT, 'wb').write(new_csv); open(OUT + '.problems.json', 'wb').write(new_prob)
    print('已另存', OUT, '（未動現表）'); sys.exit(0)

# ---- 防呆：與現表逐列比對
old_rows = list(csv.DictReader(open(CSV_PATH, encoding='utf-8', newline=''))) if os.path.exists(CSV_PATH) else []
new_by = {r['data_month']: {k: str(v) for k, v in r.items()} for r in rows}
gone = [r for r in old_rows if r['data_month'] not in new_by]
changed = [(r, new_by[r['data_month']]) for r in old_rows if r['data_month'] in new_by and dict(r) != new_by[r['data_month']]]
added = sorted(set(new_by) - {r['data_month'] for r in old_rows})
if gone or changed:
    print('拒絕覆寫 %s：現表 %d 列會消失、%d 列會改變（現表可能含 news/、snapshots/ 以外來源的列，或解析規則已變）。未寫任何檔。'
          % (CSV_PATH, len(gone), len(changed)))
    for r in gone: print('  消失', r['data_month'], r['m1b_yoy'], r['m2_yoy'], r['source_file_sha256'][:12], r['note'])
    for a, b in changed:
        print('  改變', a['data_month'], {k: (a.get(k), b.get(k)) for k in b if a.get(k) != b.get(k)})
    print('如需檢視重建結果，請用 --out <路徑> 另存後人工比對。')
    sys.exit(2)
old_csv = open(CSV_PATH, 'rb').read() if os.path.exists(CSV_PATH) else b''
old_prob = open(PROB_PATH, 'rb').read() if os.path.exists(PROB_PATH) else b''
if new_csv == old_csv and new_prob == old_prob:
    print('重建結果與現表逐位元組相同，不改寫。'); sys.exit(0)
if CHECK:
    print('--check：可安全寫入（只新增 %d 列：%s；problems %s），未寫。' % (len(added), added, '不變' if new_prob == old_prob else '會更新')); sys.exit(0)
if new_csv != old_csv: open(CSV_PATH, 'wb').write(new_csv)
if new_prob != old_prob: open(PROB_PATH, 'wb').write(new_prob)
print('已寫入：新增 %d 列 %s' % (len(added), added))
