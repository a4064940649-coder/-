#!/usr/bin/env python3
"""資料組 D-301：把 raw/tsd_extra 補到上游最新，但**不改任何既有檔**（MON 提醒：只追加新日期；既有日期上游若改了，另存新路徑並列差異）。

做法：
  1. 事先把 raw/tsd_extra 整份複製到 scratchpad 的工作複本 WORK，用原工具 update_daily.py（未改）對 WORK 增量更新。
  2. 本程式比對 BASE（原 raw/tsd_extra，唯讀）與 WORK：
     - 表格類：WORK 的 _sources.tsv 裡 BASE 沒有的來源檔 → 「新日期」，把這些來源鍵的列寫到
       <INC>/<資料集>/<年>/<分檔>.parquet（格式同 update_daily：zstd 19、同欄位、同排序）＋ _sources.tsv、SHA256SUMS。
     - 表格類：BASE 有、但上游 blob 變了的來源檔 → 「上游改了既有日期」，把上游新版的列寫到 <REV>/<資料集>/…，舊檔不動，列入差異清單。
     - 原檔快照類（revenue_raw）：WORK 比 BASE 多出的 first/、rev/ 檔原樣複製到 <INC>/revenue_raw/…，並寫 _index_inc.tsv（新增或變動的索引列）。
  3. 寫 <INC>/manifest_inc.json：上游 commit、每類新增的來源檔數、鍵範圍、列數、每檔 sha256。
用法：python3 -I -B tsd_extra_increment.py <BASE> <WORK> <INC> <REV>
"""
import sys, os, json, shutil, hashlib, importlib.util
import pyarrow as pa
import pyarrow.parquet as pq

BASE, WORK, INC, REV = sys.argv[1:5]
spec_ = importlib.util.spec_from_file_location('ud', os.path.join(BASE, 'update_daily.py'))
ud = importlib.util.module_from_spec(spec_); spec_.loader.exec_module(ud)
sha = lambda b: hashlib.sha256(b).hexdigest()
man = dict(what='raw/tsd_extra 的增量（只含 BASE 沒有的新來源檔的列）；BASE 原檔一個都沒改', base='research/tw_stock_selection/raw/tsd_extra', datasets={})
revlist = []


def write_rows(root, spec, keys_by_src, wsrc):
    """把 WORK 面板中屬於 keys 的列，依分檔寫到 root；回傳 (檔清單, 列數, 鍵範圍)。"""
    keys = set(k for ks in keys_by_src.values() for k in ks)
    parts = sorted({'/'.join(spec['part'](k)) for k in keys})
    files = []; nrows = 0; allk = []
    for part in parts:
        y, nm = part.split('/')
        f = os.path.join(WORK, spec['name'], y, nm + '.parquet')
        t = ud.widen(pq.read_table(f), spec['cols'])
        ks = ud.key_strings(t, spec)
        t = t.filter(pa.array([k in keys for k in ks]))
        if t.num_rows == 0:
            continue
        t = ud.sort_table(t, spec)
        data = ud.parquet_bytes(t)
        out = os.path.join(root, spec['name'], y, nm + '.parquet')
        os.makedirs(os.path.dirname(out), exist_ok=True)
        open(out, 'wb').write(data)
        k2 = ud.key_strings(t, spec)
        files.append(dict(file=os.path.relpath(out, root), rows=t.num_rows, key_min=min(k2), key_max=max(k2), sha256=sha(data), bytes=len(data)))
        nrows += t.num_rows; allk += k2
    by_y = {}
    for p, (s, r) in wsrc.items():
        by_y.setdefault(ud.State.year_of(p), []).append((p, s, r))
    for y, rs in by_y.items():
        d = os.path.join(root, spec['name'], y); os.makedirs(d, exist_ok=True)
        open(os.path.join(d, '_sources.tsv'), 'wb').write(ud.tsv_bytes(['source_path', 'blob_sha', 'rows'], sorted(rs)))
        ents = [x for x in files if x['file'].split(os.sep)[1] == y]
        open(os.path.join(d, 'SHA256SUMS'), 'w').write(''.join('%s  %s\n' % (x['sha256'], os.path.basename(x['file'])) for x in ents))
    return files, nrows, [min(allk), max(allk)] if allk else None


for spec in ud.DATASETS:
    name = spec['name']
    if not os.path.isdir(os.path.join(BASE, name)):
        continue
    if spec['kind'] == 'raw':
        bi = {r[0]: r for r in ud.read_tsv(os.path.join(BASE, name, '_index.tsv'))}
        wi = {r[0]: r for r in ud.read_tsv(os.path.join(WORK, name, '_index.tsv'))}
        ch = [wi[p] for p in sorted(wi) if p not in bi or bi[p] != wi[p]]
        copied = []
        for dp, dn, fn in os.walk(os.path.join(WORK, name)):
            for f in fn:
                w = os.path.join(dp, f); rel = os.path.relpath(w, WORK)
                if f == '_index.tsv' or os.path.exists(os.path.join(BASE, rel)):
                    continue
                out = os.path.join(INC, rel); os.makedirs(os.path.dirname(out), exist_ok=True); shutil.copy2(w, out)
                b = open(out, 'rb').read(); copied.append(dict(file=rel, sha256=sha(b), bytes=len(b)))
        if ch:
            os.makedirs(os.path.join(INC, name), exist_ok=True)
            open(os.path.join(INC, name, '_index_inc.tsv'), 'wb').write(ud.tsv_bytes(['source_path', 'first_blob_sha', 'first_seen_upstream_commit', 'first_seen_commit_time',
                                                                                    'latest_blob_sha', 'latest_upstream_commit', 'latest_commit_time', 'n_versions'], ch))
        man['datasets'][name] = dict(kind='raw', changed_index_rows=len(ch), new_files=copied)
        continue
    bs = ud.State(os.path.join(BASE, name)).src
    ws = ud.State(os.path.join(WORK, name)).src
    new = {p: v for p, v in ws.items() if p not in bs}
    rev = {p: v for p, v in ws.items() if p in bs and bs[p][0] != v[0]}
    ent = dict(kind='table', new_source_files=len(new), revised_source_files=len(rev))
    if new:
        def keys_of(paths):
            out = {}
            for p in paths:
                s = next(x for x in spec['src'] if p.startswith(x['dir']))
                out[p] = s['srckeys'](os.path.basename(p)) if s.get('srckeys') else None
            return out
        kb = keys_of(new)
        if any(v is None for v in kb.values()) or spec.get('whole'):
            ent['note'] = '來源檔沒有可對應的鍵（整檔型），未拆增量；請人工處理'
        else:
            files, n, kr = write_rows(INC, spec, kb, new)
            ent.update(files=files, rows=n, key_range=kr)
    if rev:
        kb = {p: (next(x for x in spec['src'] if p.startswith(x['dir']))['srckeys'](os.path.basename(p))) for p in rev}
        files, n, kr = write_rows(REV, spec, kb, rev)
        ent['revised'] = dict(files=files, rows=n, key_range=kr, sources=[[p, bs[p][0], v[0]] for p, v in rev.items()])
        for p, v in rev.items():
            revlist.append([name, p, bs[p][0], v[0], bs[p][1], v[1]])
    man['datasets'][name] = ent
wm = json.load(open(os.path.join(WORK, 'manifest.json'), encoding='utf-8'))
man['upstream_commits_in_work_manifest'] = sorted({d.get('last_change_commit') or '' for d in wm['datasets'].values()} - {''})
os.makedirs(INC, exist_ok=True)
open(os.path.join(INC, 'manifest_inc.json'), 'w', encoding='utf-8').write(json.dumps(man, ensure_ascii=False, indent=1, sort_keys=True) + '\n')
if revlist:
    os.makedirs(REV, exist_ok=True)
    open(os.path.join(REV, 'REVISIONS.tsv'), 'wb').write(ud.tsv_bytes(['dataset', 'source_path', 'base_blob_sha', 'upstream_blob_sha', 'base_rows', 'upstream_rows'], revlist))
print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk in ('new_source_files', 'revised_source_files', 'rows', 'key_range', 'changed_index_rows')} for k, v in man['datasets'].items()}, ensure_ascii=False))
