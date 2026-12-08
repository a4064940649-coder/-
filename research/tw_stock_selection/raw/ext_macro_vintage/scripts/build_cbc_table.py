# 由已下載的「金融情況」新聞稿建 cbc_m1b_m2_vintage.csv。
# 用法：python3 -I -B scripts/build_cbc_table.py <raw/ext_macro_vintage> [--out 另存路徑] [--check] [--verify]
# DATA-08 修訂（MON-50 勘誤七）：
#   - 輸入同時讀 cbc/news/*.html（DATA-06 一次補抓）與 cbc/snapshots/<YYYYMMDD>/cp-*.html（monthly_snapshot.py 每月追加）。
#     snapshots 來源列的標題／清單日期取自同一快照目錄的新聞稿清單頁（lp-302-1*.html），note 以「monthly_snapshot <YYYYMMDD>」開頭，
#     與 monthly_snapshot.py 追加時寫的列逐字相同。同一檔（sha 相同）在兩處只算一次。
#   - 防呆：寫回預設路徑前與現有表逐列比對；現有表若有任何一列在重建結果中消失或內容改變（例如來源不在 news/ 與 snapshots/），
#     一律拒絕覆寫（exit 2），列出差異，不寫任何檔。只新增列可寫；完全相同則不改寫檔案。
#     要看重建結果但不動現表：--out <路徑>（problems 存 <路徑>.problems.json）；--check 只比對不寫。
#   - 取值規則改用 cbc_parse.choose()（文字＞表、互核、檢查「日平均」字樣），與 monthly_snapshot.py 共用。
# CBC-FIX 修訂（2026-12-08，MON-50 勘誤六、七補強）：
#   - 單則取值與組列改用 cbc_parse.release_record()／build_row()，與 monthly_snapshot.py 逐字共用同一段程式（不再各寫一份）。
#   - 文字與表不一致（未經 cbc_parse.ADJUDICATED 人工裁定）、未見「日平均」、解析失敗、資料月不符 → 錯誤：列出後 exit 3，不寫現表。
#   - 快照來源列另以同一快照目錄的 EF15M01（日平均）／EF17M01（月底數）做數值核對（cbc_parse.ef_check），合 EF17 或都不合 → 錯誤。
#   - --verify：重建結果必須與現表逐列（依資料月）完全相同，否則 exit 4；monthly_snapshot.py 追加後自動呼叫，兩支程式互相核對。
#   - MON-CBC：快照目錄內的壞檔（EF15／EF17 不是預期 CSV、cp-*.html 不是金融情況新聞稿頁，例如維護頁）→ 跳過並列在「略過的壞快照」，
#     不讓整個重建失敗（monthly_snapshot.py 現在會把這類檔移到 quarantine/，此處防的是舊快照或人工放入的檔）。
#   ※ 重建一律讀 cbc/news/ ＋ cbc/snapshots/；不得改用只讀 news/ 的舊版（會刪掉每月追加列）。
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

VERIFY = '--verify' in args
skipped = []
efcache = {}   # 每個快照目錄的 EF15M01／EF17M01（壞檔一律在此先檢出並列入「略過」，不論該目錄有沒有新聞稿）
for d in sorted(glob.glob(os.path.join(BASE, 'cbc/snapshots/*/'))):
    pair = []
    for fn in ('EF15M01.csv', 'EF17M01.csv'):
        q = os.path.join(d, fn); b = open(q, 'rb').read() if os.path.exists(q) else None
        if b is not None and not P.ef_valid(b):
            skipped.append('%s：EF 檔不是預期 CSV 格式，不用於核對' % os.path.relpath(q, BASE)); b = None
        pair.append(b)
    efcache[os.path.normpath(d)] = (pair[0] or b'', pair[1])
def ef_of(path):
    """快照來源：同一快照目錄的 EF15M01／EF17M01；news/ 來源回 (None, None)。"""
    d = os.path.normpath(os.path.dirname(path))
    if os.path.basename(os.path.dirname(d)) != 'snapshots': return None, None
    return efcache.get(d, (b'', None))

recs = []; bad = []; seen_sha = set()
for name, path, ix, tag in inputs:
    fn = os.path.basename(path)
    if ix.get(fn, ('', '', ''))[1].startswith('提前發布'): continue  # 說明稿，非金融情況新聞稿
    raw = open(path, 'rb').read()
    sha = hashlib.sha256(raw).hexdigest()
    if tag and not P.looks_like_release(raw):
        skipped.append('%s：不是金融情況新聞稿頁（壞快照，例如維護頁），略過' % name); continue
    if tag and sha in seen_sha: continue   # 快照與 news/（或較早快照）同一檔只算一次；news/ 內部不去重（保持 DATA-06 原行為）
    seen_sha.add(sha)
    d, title, url = ix.get(fn, ('', '', ''))
    e15, e17 = ef_of(path)
    rec = P.release_record(raw, title, d, url, name=name, tag=tag, ef15_bytes=e15, ef17_bytes=e17)
    if 'snippet' in rec or rec.get('errors'):
        bad.append({k: rec[k] for k in ('file', 'list_date', 'title', 'url', 'data_month', 'dm_title', 'release_date', 'm1b', 'm2', 'check',
                                        'daily_avg', 'sha', 'mismatch', 'adjudicated', 'errors', 'ef_check', 'snippet') if k in rec})
    recs.append(rec)
by = collections.defaultdict(list)
for r in recs: by[r['data_month']].append(r)
rows = []; errors = []
for dm in sorted(by):
    row, errs = P.build_row(by[dm])
    errors += errs
    if row: rows.append(row)

buf = io.StringIO(newline='')
w = csv.DictWriter(buf, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
new_csv = buf.getvalue().encode('utf-8')
new_prob = json.dumps(bad, ensure_ascii=False, indent=1).encode('utf-8')
print('releases', len(recs), 'rows', len(rows), rows[0]['data_month'], rows[-1]['data_month'], 'problems', len(bad))
for b in bad: print(b['file'], b['title'], b['m1b'], b['m2'], b['check'], b.get('snippet', '')[:200])
print('重建結果 sha256', hashlib.sha256(new_csv).hexdigest())
for r in recs:
    if r.get('ef_check'): print('EF15 核對', r['data_month'], r['file'], r['ef_check'])
if skipped:
    print('略過的壞快照 %d 個（不參與重建；請移到 quarantine/ 或刪除後重抓）：' % len(skipped))
    for x in skipped: print('  略過', x)
if errors:
    print('錯誤 %d 筆（不寫現表；人工核對原文後，於 cbc_parse.ADJUDICATED 以 sha256 登錄裁定）：' % len(errors))
    for e in errors: print('  錯誤', e)

if OUT:
    open(OUT, 'wb').write(new_csv); open(OUT + '.problems.json', 'wb').write(new_prob)
    print('已另存', OUT, '（未動現表）'); sys.exit(3 if errors else 0)
if errors: sys.exit(3)

# ---- 防呆：與現表逐列比對
old_rows = list(csv.DictReader(open(CSV_PATH, encoding='utf-8', newline=''))) if os.path.exists(CSV_PATH) else []
new_by = {r['data_month']: {k: str(v) for k, v in r.items()} for r in rows}
gone = [r for r in old_rows if r['data_month'] not in new_by]
changed = [(r, new_by[r['data_month']]) for r in old_rows if r['data_month'] in new_by and dict(r) != new_by[r['data_month']]]
added = sorted(set(new_by) - {r['data_month'] for r in old_rows})
if VERIFY:
    if gone or changed or added:
        print('--verify 失敗：重建結果與現表不一致（消失 %d、改變 %d、現表缺 %d：%s）' % (len(gone), len(changed), len(added), added))
        for r in gone: print('  消失', r['data_month'], r['note'])
        for a, b in changed: print('  改變', a['data_month'], {k: (a.get(k), b.get(k)) for k in b if a.get(k) != b.get(k)})
        sys.exit(4)
    print('--verify：重建結果與現表 %d 列逐列相同。' % len(old_rows)); sys.exit(0)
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
