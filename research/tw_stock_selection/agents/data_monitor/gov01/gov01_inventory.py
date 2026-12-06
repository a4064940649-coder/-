# -*- coding: utf-8 -*-
"""GOV-01 任務 A：結構與冗餘盤點（唯讀）。
執行：cd /home/user/- && python3 -I -B research/tw_stock_selection/agents/data_monitor/gov01/gov01_inventory.py
只寫 research/tw_stock_selection/agents/data_monitor/gov01/ 底下的 A_*.csv 與 A_summary.txt。
紅線路徑（o_g8p2a_protocol_addendum、live_tracking、o_forward_infra_live、agents/mix01、agents/new10）
一律在讀任何內容前就濾掉：不 hash、不 grep、不列入清單（只報被排除的檔數）。
重複判定：先用 git 索引的 blob id（同 blob = 位元組相同），再對 >=1MB 的群組用 sha256 讀工作目錄檔確認。
"""
import os, re, csv, sys, hashlib, subprocess, collections, fnmatch

ROOT = '/home/user/-'
OUT = os.path.join(ROOT, 'research/tw_stock_selection/agents/data_monitor/gov01')
RS = 'research/tw_stock_selection/'
AG = RS + 'agents/'
FORBID = re.compile(r'o_g8p2a_protocol_addendum|(^|/)live_tracking(/|$)|o_forward_infra_live|^research/tw_stock_selection/agents/(mix01|new10)/')
SELF = 'research/tw_stock_selection/agents/data_monitor/gov01/'
MB = 1024 * 1024


def git(*a, inp=None):
    return subprocess.run(['git', '-C', ROOT, '-c', 'core.quotepath=off'] + list(a), input=inp,
                          capture_output=True, check=True).stdout


def w(name, header, rows):
    with open(os.path.join(OUT, name), 'w', newline='', encoding='utf-8') as f:
        cw = csv.writer(f)
        cw.writerow(header)
        cw.writerows(rows)


def sha256(p):
    h = hashlib.sha256()
    with open(os.path.join(ROOT, p), 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


# ---------- 0. 追蹤檔清單 ----------
recs = []
nforb = 0
for ent in git('ls-files', '-s', '-z').split(b'\0'):
    if not ent:
        continue
    meta, path = ent.split(b'\t', 1)
    mode, blob, _ = meta.split()
    path = path.decode('utf-8', 'surrogateescape')
    if FORBID.search(path):
        nforb += 1
        continue
    if path.startswith(SELF):
        continue
    recs.append((path, mode.decode(), blob.decode()))
blobs = sorted({b for _, _, b in recs})
sizes = {}
outb = git('cat-file', '--batch-check=%(objectname) %(objectsize)', inp=('\n'.join(blobs) + '\n').encode())
for ln in outb.decode().splitlines():
    o, s = ln.split()
    sizes[o] = int(s)
files = [(p, m, b, sizes.get(b, -1)) for p, m, b in recs]
pathset = {p for p, _, _, _ in files}
S = []  # summary lines
S.append(f'追蹤檔（排除紅線後）：{len(files)}；紅線路徑被排除（未讀內容）：{nforb}')
S.append(f'追蹤檔總大小（blob）：{sum(f[3] for f in files)/MB:,.1f} MB')

# ---------- 文字語料（供引用搜尋） ----------
CODE_EXT = ('.py', '.sh', '.ipynb', '.txt', '.md', '.json', '.yaml', '.yml', '.toml', '.cfg', '.r', '.R', '.sql')
corpus = {}
for p, m, b, s in files:
    if p.endswith(CODE_EXT) and 0 < s < 3 * MB:
        try:
            with open(os.path.join(ROOT, p), 'r', encoding='utf-8', errors='replace') as f:
                corpus[p] = f.read()
        except OSError:
            pass
code_only = {p: t for p, t in corpus.items() if p.endswith(('.py', '.sh', '.ipynb', '.r', '.R', '.sql'))}


def topic_of(p):
    if p.startswith(AG):
        return AG + p[len(AG):].split('/')[0] + '/'
    if p.startswith(RS + 'raw/'):
        parts = p.split('/')
        return '/'.join(parts[:4]) + '/'
    return os.path.dirname(p) + '/'


def refs_for(p):
    """回傳 (本題程式引用數, 他處程式以路徑引用數, 例子)。"""
    base = os.path.basename(p)
    topic = topic_of(p)
    rel_in_topic = p[len(topic):]  # e.g. data/value.parquet
    tail2 = '/'.join(p.split('/')[-2:])
    same, other, ex = 0, 0, []
    for q, t in code_only.items():
        if base not in t:
            continue
        if q.startswith(topic):
            same += 1
            if len(ex) < 2:
                ex.append(q)
        else:
            # 他處要以較完整路徑引用（避免同名誤判）
            tname = topic.rstrip('/').split('/')[-1]
            if (tname in t and (rel_in_topic in t or base in t)) or tail2 in t or p in t:
                other += 1
                if len(ex) < 4:
                    ex.append(q)
    return same, other, ex


# ---------- 1. 重複檔 ----------
groups = collections.defaultdict(list)
for p, m, b, s in files:
    if s > 0:
        groups[b].append((p, s))
dup_rows, dup_files_rows = [], []
tot_save = tot_save_big = 0
ngroups = ngroups_big = 0
for b, lst in groups.items():
    if len(lst) < 2:
        continue
    s = lst[0][1]
    ngroups += 1
    save = s * (len(lst) - 1)
    tot_save += save
    big = s >= MB
    shas = set()
    if big:
        ngroups_big += 1
        tot_save_big += save
        for p, _ in lst:
            if os.path.exists(os.path.join(ROOT, p)):
                shas.add(sha256(p))
    gid = b[:12]
    ext = os.path.splitext(lst[0][0])[1].lower()
    dup_rows.append([gid, len(lst), s, round(s / MB, 3), round(save / MB, 3), ext,
                     (list(shas)[0] if len(shas) == 1 else ('不一致' if shas else '')),
                     ' | '.join(p for p, _ in lst)])
    if big:
        for p, _ in lst:
            sm, ot, ex = refs_for(p)
            dup_files_rows.append([gid, p, s, round(s / MB, 3), sm, ot, '; '.join(ex),
                                   '本題程式有引用→刪除會使原題無法重現' if sm or ot else '未找到程式引用'])
dup_rows.sort(key=lambda r: -r[4])
w('A2_duplicate_groups.csv', ['group_blob', 'n_copies', 'size_bytes', 'size_MB', 'saveable_MB', 'ext', 'sha256', 'paths'], dup_rows)
dup_files_rows.sort(key=lambda r: (-r[2], r[0], r[1]))
w('A2_duplicate_big_refs.csv', ['group_blob', 'path', 'size_bytes', 'size_MB', 'refs_in_own_topic_code', 'refs_from_other_code', 'example_refs', 'judgement'], dup_files_rows)
S.append(f'位元組相同的重複群組：{ngroups} 群，全部可省 {tot_save/MB:,.1f} MB；其中 >=1MB 的 {ngroups_big} 群可省 {tot_save_big/MB:,.1f} MB')
# 依副檔名
byext = collections.Counter()
for r in dup_rows:
    byext[r[5]] += r[4]
S.append('重複可省空間依副檔名（MB）：' + '，'.join(f'{k or "(無)"} {v:,.1f}' for k, v in byext.most_common(10)))
# 每檔判斷：保留一份（引用最多者），其餘若無引用 = 第 2 級候選
cand = collections.defaultdict(list)
for r in dup_files_rows:
    cand[r[0]].append(r)
lvl2 = lvl3 = 0.0
for g, rs in cand.items():
    size = rs[0][3]
    unref = [r for r in rs if r[4] == 0 and r[5] == 0]
    if len(unref) == len(rs):
        lvl2 += size * (len(rs) - 1)
    else:
        lvl2 += size * len(unref)
    lvl3 += size * (len(rs) - 1) - (size * (len(rs) - 1) if len(unref) == len(rs) else size * len(unref))
S.append(f'>=1MB 重複中，無任何程式引用、可列第 2 級（保留一份）約 {lvl2:,.1f} MB；有程式引用、刪了會影響重現（第 3 級，需改路徑或保留）約 {lvl3:,.1f} MB')

# ---------- 3. 垃圾檔 ----------
junk = []
JPAT = [('.DS_Store', lambda p: os.path.basename(p) == '.DS_Store'),
        ('Thumbs.db', lambda p: os.path.basename(p) == 'Thumbs.db'),
        ('__pycache__/*.pyc', lambda p: '/__pycache__/' in '/' + p or p.endswith(('.pyc', '.pyo'))),
        ('暫存/備份檔', lambda p: re.search(r'(~$|\.swp$|\.swo$|\.tmp$|\.bak$|\.orig$|\.rej$|^\.~lock|/\.~lock|\.ipynb_checkpoints/)', p) is not None),
        ('nohup/log 暫存', lambda p: os.path.basename(p) in ('nohup.out',))]
for p, m, b, s in files:
    for name, fn in JPAT:
        if fn(p):
            junk.append([name, p, s])
            break
    else:
        if s == 0 and os.path.basename(p) not in ('__init__.py', '.gitkeep', '.keep'):
            junk.append(['空檔（0 位元組）', p, s])
ign = [x for x in git('ls-files', '-ci', '--exclude-standard', '-z').decode('utf-8', 'surrogateescape').split('\0') if x and not FORBID.search(x)]
bmap = {p: b for p, _, b, _ in files}
ign_rows = []
ign_by_dir = collections.Counter()
ign_sz_dir = collections.Counter()
for x in ign:
    s = sizes.get(bmap.get(x, ''), 0)
    d = '/'.join(x.split('/')[:6])
    ign_by_dir[d] += 1
    ign_sz_dir[d] += s
for d, n in ign_by_dir.most_common():
    ign_rows.append([d, n, round(ign_sz_dir[d] / MB, 2)])
w('A3_junk_files.csv', ['kind', 'path', 'size_bytes'], junk)
w('A3_ignored_but_tracked_by_dir.csv', ['dir_prefix', 'n_files', 'MB'], ign_rows)
with open(os.path.join(OUT, 'A3_ignored_but_tracked_files.txt'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(ign) + '\n')
jc = collections.Counter(r[0] for r in junk)
S.append('垃圾檔：' + '，'.join(f'{k} {v}' for k, v in jc.items()) + f'；合計 {len(junk)}')
S.append(f'已被 .gitignore 規則涵蓋卻仍被追蹤：{len(ign)} 檔，{sum(r[2] for r in ign_rows):,.1f} MB')

# ---------- 6. 大檔 ----------
big = sorted([(s, p) for p, m, b, s in files if s > 20 * MB], reverse=True)
w('A6_large_files_over_20MB.csv', ['size_MB', 'path', 'ignored_but_tracked'], [[round(s / MB, 1), p, p in set(ign)] for s, p in big])
S.append(f'>20MB 追蹤檔：{len(big)} 檔，合計 {sum(s for s,_ in big)/MB:,.1f} MB')

# ---------- 1. 結構 ----------
struct = []
for p, m, b, s in files:
    if '/' not in p:
        struct.append(['根目錄散落檔', p, s, ''])
    elif p.startswith(RS) and p.count('/') == 2:
        bn = os.path.basename(p)
        kind = 'research/tw_stock_selection 散落腳本' if bn.endswith('.py') else 'research/tw_stock_selection 散落檔'
        tag = ''
        if re.match(r'bt_.*\.py$', bn):
            tag = 'bt_* 回測腳本（應歸入題目資料夾或 tools/）'
        elif re.search(r'_today\.py$', bn):
            tag = '*_today 每日執行腳本（應歸入 ops/ 或 daily/）'
        struct.append([kind, p, s, tag])
    elif p.startswith(AG) and p.count('/') == 3:
        struct.append(['agents/ 根層散落檔', p, s, ''])
# 題目資料夾
topics = collections.defaultdict(set)
for p, m, b, s in files:
    if p.startswith(AG) and p.count('/') >= 4:
        t = p[len(AG):].split('/')[0]
        topics[t].add(p[len(AG) + len(t) + 1:])
on_disk = sorted(d for d in os.listdir(os.path.join(ROOT, AG)) if os.path.isdir(os.path.join(ROOT, AG, d)) and not FORBID.search(AG + d + '/'))
NAMEPAT = [('s 題號', r'^s\d+'), ('long_s 題號', r'^long_s\d+'), ('w 題號', r'^w\d+'), ('WEB_w', r'^WEB_w'), ('WEB_REPORT_w', r'^WEB_REPORT_w'),
           ('r 題號', r'^r\d+'), ('new 題號', r'^new\d+'), ('o_ 題目', r'^o_'), ('original_o', r'^original_o'), ('integrate_o', r'^integrate_o'),
           ('mon/data/comp/rep/eng 等職能', r'^(mon|data|comp|rep|eng|audit|gov)'), ('其他自由命名', r'.')]
topic_rows = []
for d in on_disk:
    fl = topics.get(d, set())
    cat = next(n for n, rx in NAMEPAT if re.match(rx, d))
    top = {x for x in fl if '/' not in x}
    fin = sorted(x for x in top if x.upper().startswith('FINDINGS'))
    pre = sorted(x for x in top if x.upper().startswith('PREREG'))
    issues = []
    if re.search(r'[A-Z]', d) and not d.startswith('WEB'):
        issues.append('含大寫')
    if re.search(r'[^\x00-\x7f]', d):
        issues.append('含中文')
    if '-' in d:
        issues.append('含連字號')
    m2 = re.match(r'^(s|w|r|new|long_s)(\d+)(.*)$', d)
    if m2 and m2.group(3) and not m2.group(3).startswith('_'):
        issues.append('題號後未接底線')
    if m2 and m2.group(1) in ('s', 'long_s') and m2.group(3) == '':
        issues.append('只有題號無描述')
    topic_rows.append([d, cat, len(fl), 'Y' if fl else 'N（未追蹤或空）', ';'.join(fin) or '缺', ';'.join(pre) or '缺',
                       'Y' if ('FINDINGS.md' in fin and 'FINDINGS.txt' in fin) else '', ';'.join(issues)])
w('A1_topic_folders.csv', ['folder', 'name_class', 'n_tracked', 'has_tracked', 'findings', 'prereg', 'findings_md_and_txt', 'naming_issues'], topic_rows)
w('A1_loose_files.csv', ['kind', 'path', 'size_bytes', 'note'], struct)
# 空資料夾（工作目錄）
empt = []
for base in [ROOT]:
    for dp, dn, fn in os.walk(base):
        rel = os.path.relpath(dp, ROOT)
        if rel.startswith('.git') or FORBID.search(rel + '/'):
            dn[:] = []
            continue
        dn[:] = [x for x in dn if not FORBID.search(os.path.join(rel, x) + '/') and x != '.git']
        if not dn and not fn:
            empt.append([rel])
w('A1_empty_dirs.csv', ['dir'], empt)
cc = collections.Counter(r[1] for r in topic_rows)
S.append(f'agents/ 題目資料夾（排除紅線）：{len(on_disk)}；命名分類：' + '，'.join(f'{k} {v}' for k, v in cc.most_common()))
S.append(f'  缺 FINDINGS：{sum(1 for r in topic_rows if r[4]=="缺")}；缺 PREREG：{sum(1 for r in topic_rows if r[5]=="缺")}；FINDINGS .md/.txt 並存：{sum(1 for r in topic_rows if r[6]=="Y")}；完全沒有追蹤檔：{sum(1 for r in topic_rows if r[3]!="Y")}')
S.append(f'  命名問題：' + '，'.join(f'{k} {v}' for k, v in collections.Counter(i for r in topic_rows for i in r[7].split(';') if i).most_common()))
S.append(f'根目錄散落檔 {sum(1 for r in struct if r[0]=="根目錄散落檔")}；research/tw_stock_selection 層散落檔 {sum(1 for r in struct if r[0].startswith("research"))}（bt_* {sum(1 for r in struct if r[3].startswith("bt_"))}、*_today {sum(1 for r in struct if "_today" in r[3])}）；agents 根層散落檔 {sum(1 for r in struct if r[0].startswith("agents"))}')
S.append(f'空資料夾（工作目錄）：{len(empt)}')

# ---------- 4. 格式 ----------
fmt = collections.defaultdict(collections.Counter)
for p, m, b, s in files:
    if not p.startswith(RS + 'raw/'):
        continue
    parts = p.split('/')
    key = '/'.join(parts[:5]) if len(parts) > 5 else '/'.join(parts[:4])
    bn = parts[-1].lower()
    for e in ('.csv.gz', '.json.gz', '.jsonl.gz', '.parquet', '.csv', '.json', '.jsonl', '.pkl', '.npz', '.txt', '.zip', '.html', '.xls', '.xlsx', '.py', '.sh', '.md'):
        if bn.endswith(e):
            fmt[key][e] += 1
            break
    else:
        fmt[key]['(other)'] += 1
DATAEXT = {'.csv.gz', '.parquet', '.csv', '.json', '.jsonl', '.json.gz', '.jsonl.gz', '.pkl', '.npz', '.zip', '.xls', '.xlsx', '.html'}
fmt_rows = []
for k, c in sorted(fmt.items()):
    de = [e for e in c if e in DATAEXT]
    fmt_rows.append([k, sum(c.values()), ' '.join(f'{e}:{n}' for e, n in c.most_common()), 'Y' if len(de) >= 2 else ''])
w('A4_raw_format_by_dir.csv', ['raw_dir', 'n_files', 'ext_counts', 'mixed_data_formats'], fmt_rows)
# 題目資料夾的結果檔格式
agext = collections.Counter()
for p, m, b, s in files:
    if p.startswith(AG):
        bn = p.lower()
        for e in ('.csv.gz', '.parquet', '.csv', '.json', '.pkl', '.npz', '.txt', '.md', '.py'):
            if bn.endswith(e):
                agext[e] += 1
                break
S.append('agents/ 追蹤檔副檔名分布：' + '，'.join(f'{e} {n}' for e, n in agext.most_common()))
S.append(f'raw/ 子資料夾同時混用 2 種以上資料格式：{sum(1 for r in fmt_rows if r[3]=="Y")} 個（見 A4_raw_format_by_dir.csv）')

# ---------- 5. TAIFEX ----------
tx = []
TXP = re.compile(r'taifex|ext_taifex|fut_daily|fut_annual|opt_daily|large_fut|largetrader|PutCallRatio|_TXO_|Cast_Data', re.I)
DOCEXT = ('.txt', '.md', '.py', '.sh', '.json', '.gitignore')
for p, m, b, s in files:
    if TXP.search(p):
        kind = '說明／程式（非資料）' if p.endswith(DOCEXT) or os.path.basename(p) == '.gitignore' else '疑似資料檔'
        if p.endswith('coverage.json'):
            kind = '覆蓋統計 json（需人工確認不含行情數值）'
        tx.append([kind, p, s])
w('A5_taifex_tracked.csv', ['kind', 'path', 'size_bytes'], tx)
hist = git('log', '--all', '--diff-filter=A', '--name-only', '--format=@@%h %ad', '--date=short').decode('utf-8', 'surrogateescape')
hrows = []
cur = ''
for ln in hist.splitlines():
    if ln.startswith('@@'):
        cur = ln[2:]
        continue
    if ln and TXP.search(ln) and not FORBID.search(ln) and not ln.endswith(DOCEXT):
        hrows.append([cur, ln, 'Y' if ln in pathset else 'N'])
w('A5_taifex_history.csv', ['added_commit_date', 'path', 'still_tracked'], hrows)
S.append(f'TAIFEX：目前追蹤路徑含期交所字樣 {len(tx)} 檔（疑似資料檔 {sum(1 for r in tx if r[0]=="疑似資料檔")}）；歷史曾新增的期交所資料檔（非 txt/md/py/json）{len(set(r[1] for r in hrows))} 個路徑，其中仍追蹤 {sum(1 for r in hrows if r[2]=="Y")}')

with open(os.path.join(OUT, 'A_summary.txt'), 'w', encoding='utf-8') as f:
    f.write('GOV-01 任務 A 自動盤點摘要（gov01_inventory.py 產出）\n\n' + '\n'.join(S) + '\n')
print('\n'.join(S))
