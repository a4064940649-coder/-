# DATA-01 步驟 1：既有上游倉庫全路徑盤點（只用 git ls-tree，不讀內容、不觸發補抓）
# 用法：python3 -I -B build_upstream_tree.py
import os, re, json, subprocess, collections, sys
HOME = '/home/user'
TSD = '/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/tsd'
BASE = '/home/user/-/research/tw_stock_selection'
OUT = os.path.join(BASE, 'agents/data01_source_map/upstream_tree.json')
ENV = dict(os.environ, GIT_NO_LAZY_FETCH='1')

def git(d, *a):
    return subprocess.run(['git', '-C', d] + list(a), capture_output=True, text=True, env=ENV).stdout

# ---- 讀所有研究程式（判斷「用過沒」）----
code = {}
for root, dirs, files in os.walk(BASE):
    # 盤點腳本本身（idea01／idea02 的 build_inventory、本題）只是列清單，不算「研究用過」
    if 'jb7k6295r7-bot_tw-stock-data' in root or '/data01_source_map' in root or '/agents/idea01_candidates' in root or '/agents/idea02_candidates' in root:
        dirs[:] = []; continue
    for f in files:
        if f.endswith(('.py', '.sh')):
            p = os.path.join(root, f)
            try:
                code[os.path.relpath(p, BASE)] = open(p, encoding='utf-8', errors='ignore').read()
            except OSError:
                pass
low = {k: v.lower() for k, v in code.items()}
print('程式檔數', len(code), file=sys.stderr)

def files_with(key, pool=None):
    key = key.lower()
    return [k for k in (pool if pool is not None else low) if key in low[k]]

RX = [
    (re.compile(r'(?<!\d)((?:19|20)\d{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])(?!\d)'), lambda m: f'{m[1]}-{m[2]}-{m[3]}'),
    (re.compile(r'(?<!\d)((?:19|20)\d{2})Q([1-4])', re.I), lambda m: f'{m[1]}Q{m[2]}'),
    (re.compile(r'(?<!\d)((?:19|20)\d{2})[-_]?(0[1-9]|1[0-2])(?!\d)'), lambda m: f'{m[1]}-{m[2]}'),
    (re.compile(r'(?<!\d)((?:19|20)\d{2})(?!\d)'), lambda m: f'{m[1]}'),
]
def fdate(name):
    for rx, fmt in RX:
        m = rx.search(name)
        if m:
            return fmt(m)
    return None

def tree(d):
    names = git(d, '-c', 'core.quotepath=off', 'ls-tree', '-r', '--name-only', 'HEAD').splitlines()
    by = collections.defaultdict(list)
    for n in names:
        n = n.strip('"')
        dn, fn = os.path.split(n)
        by[dn].append(fn)
    return names, by

def dir_entry(dn, fns):
    ds = [x for x in (fdate(f) for f in fns) if x]
    # 只有四位數字的（可能是股票代號被當成年份）：只要有一個落在 1990～2027 之外就整批不採
    yo = [x for x in ds if len(x) == 4]
    if yo and (any(not ('1990' <= x <= '2027') for x in yo) or len(yo) > 60):
        ds = [x for x in ds if len(x) != 4]
    ds.sort()
    ext = collections.Counter(os.path.splitext(f)[1].lower() or '(無)' for f in fns)
    e = {'path': dn or '(根目錄)', 'files': len(fns), 'ext': dict(ext.most_common(5)),
         'first': ds[0] if ds else None, 'last': ds[-1] if ds else None,
         'dated_files': len(ds), 'examples': sorted(fns)[:3]}
    return e

DATA_EXT = ('.csv', '.gz', '.parquet', '.json', '.jsonl', '.xlsx', '.xls', '.db', '.sqlite', '.zip', '.txt', '.pkl', '.feather', '.tsv', '.accdb', '.mdb', '.7z')
out = {'id': 'DATA-01', 'written_at': '2026-12-05',
       'method': 'git ls-tree -r --name-only HEAD（GIT_NO_LAZY_FETCH=1，不讀內容）；起訖日期只由檔名推（檔名沒日期的是 null，不代表沒有歷史）；used_by_code＝research/tw_stock_selection 下 .py／.sh 內有出現該路徑字串的檔數（字串比對，可能低估：有些研究先轉存成別的檔再讀）。',
       'code_files_scanned': len(code), 'repos': []}

# ---- 官方倉庫 tsd ----
names, by = tree(TSD)
inv = json.load(open(os.path.join(BASE, 'agents/idea02_candidates/data_inventory.json')))
extra_tables = set(inv['raw_tsd_extra'].keys())
upd = code.get('raw/tsd_extra/update_daily.py', '')
rep = {'repo': 'jb7k6295r7-bot/tw-stock-data', 'local_path': TSD, 'partial_clone': True,
       'head': git(TSD, 'rev-parse', 'HEAD').strip(), 'head_date': git(TSD, 'log', '-1', '--format=%cs').strip(),
       'total_files': len(names), 'dirs': []}
for dn in sorted(by):
    e = dir_entry(dn, by[dn])
    is_data = dn.startswith(('data', 'curated'))
    e['is_data'] = is_data
    if is_data:
        keys = [dn]
        parts = dn.split('/')
        if len(parts) >= 3: keys.append('/'.join(parts[1:]))
        base = parts[-1]
        hits = set()
        for k in keys: hits |= set(files_with(k))
        if parts[0] == 'curated' or (len(parts) >= 2 and parts[1] == 'meta' and len(parts) == 3):
            hits |= set(files_with(base))
        hits_noupd = {h for h in hits if not h.startswith('raw/tsd_extra/')}
        e['in_tsd_extra_pipeline'] = dn in upd
        e['used_by_code'] = len(hits_noupd)
        e['used_examples'] = sorted(hits_noupd)[:4]
        e['unused'] = (len(hits_noupd) == 0 and not e['in_tsd_extra_pipeline'])
        # 小資料夾逐檔列出（data/meta 等單檔表）
        if len(by[dn]) <= 160 and (dn in ('data', 'data/meta', 'data/extra', 'data/dividend', 'data/mops/news', 'data/tdcc_hist', 'data/universe') or dn.startswith('curated')):
            fl = []
            for f in sorted(by[dn]):
                stem = f.split('.')[0]
                h = set(files_with(dn + '/' + f)) | (set(files_with(stem)) if len(stem) >= 8 else set())
                h = {x for x in h if not x.startswith('raw/tsd_extra/')}
                fl.append({'file': f, 'used_by_code': len(h), 'in_tsd_extra_pipeline': (dn + '/' + f) in upd})
            e['file_list'] = fl
    rep['dirs'].append(e)
out['repos'].append(rep)

# ---- 其他公開倉庫 ----
srcs = {}
for line in open(os.path.join(BASE, 'data_sources.txt')):
    if line.startswith('#') or not line.strip(): continue
    p, c, u = line.split()
    srcs[p] = u
extra_local = []
for o in sorted(os.listdir(HOME)):
    if o == '-': continue
    od = os.path.join(HOME, o)
    if not os.path.isdir(od): continue
    for r in sorted(os.listdir(od)):
        p = f'{o}/{r}'
        if os.path.isdir(os.path.join(od, r, '.git')) and p not in srcs:
            extra_local.append(p); srcs[p] = git(os.path.join(od, r), 'remote', 'get-url', 'origin').strip()
for p in sorted(srcs):
    d = os.path.join(HOME, p)
    if not os.path.isdir(os.path.join(d, '.git')):
        out['repos'].append({'repo': p, 'url': srcs[p], 'missing_locally': True}); continue
    names, by = tree(d)
    rname = p.split('/')[1]
    pool = files_with(rname) if len(rname) >= 6 else files_with(p)
    rep = {'repo': p, 'url': srcs[p], 'local_path': d, 'in_data_sources_txt': p not in extra_local,
           'head': git(d, 'rev-parse', 'HEAD').strip(), 'head_date': git(d, 'log', '-1', '--format=%cs').strip(),
           'total_files': len(names), 'repo_referenced_by_code': len(pool), 'repo_ref_examples': sorted(pool)[:4], 'dirs': []}
    # 資料夾太多的倉庫（逐股一資料夾）收斂到兩層
    dkeys = sorted(by)
    collapse = len(dkeys) > 400
    agg = collections.defaultdict(list)
    for dn in dkeys:
        k = '/'.join(dn.split('/')[:2]) if collapse else dn
        agg[k] += [(dn + '/' if dn != k else '') + f if collapse and dn != k else f for f in by[dn]]
    for dn in sorted(agg):
        fns = agg[dn]
        e = dir_entry(dn, [os.path.basename(f) for f in fns])
        if collapse: e['collapsed_subdirs'] = len({os.path.dirname(f) for f in fns})
        nd = sum(1 for f in fns if f.lower().endswith(DATA_EXT))
        e['data_like_files'] = nd
        e['is_data'] = nd > 0 and nd >= 0.3 * len(fns)
        if dn:
            hit = [k for k in pool if dn.lower() in low[k] or (len(dn.split('/')[-1]) >= 5 and dn.split('/')[-1].lower() in low[k])]
        else:
            hit = pool
        e['used_by_code'] = len(hit)
        e['unused'] = e['is_data'] and len(hit) == 0
        rep['dirs'].append(e)
    rep['data_dirs'] = sum(1 for e in rep['dirs'] if e['is_data'])
    rep['unused_data_dirs'] = sum(1 for e in rep['dirs'] if e['unused'])
    out['repos'].append(rep)

out['summary'] = {
    'repos': len(out['repos']),
    'tsd_data_dirs': sum(1 for e in out['repos'][0]['dirs'] if e['is_data']),
    'tsd_unused_dirs': [e['path'] for e in out['repos'][0]['dirs'] if e.get('unused')],
    'repos_never_referenced': [r['repo'] for r in out['repos'][1:] if r.get('repo_referenced_by_code') == 0],
}
json.dump(out, open(OUT, 'w'), ensure_ascii=False, indent=1)
print(json.dumps(out['summary'], ensure_ascii=False, indent=1))
print(os.path.getsize(OUT))
