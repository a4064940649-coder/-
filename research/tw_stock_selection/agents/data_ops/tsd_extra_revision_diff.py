#!/usr/bin/env python3
"""資料組 D-301：上游改了既有日期的來源檔 → 比對本機面板（BASE，不改）與另存的上游新版（REV）同一來源鍵的列，寫差異清單。
用法：python3 -I -B tsd_extra_revision_diff.py <BASE=raw/tsd_extra> <REV=raw/tsd_extra_rev/<commit>> <輸出 CSV>"""
import sys, os, csv, glob, importlib.util
import pyarrow as pa, pyarrow.parquet as pq
BASE, REV, OUT = sys.argv[1:4]
sp = importlib.util.spec_from_file_location('ud', os.path.join(BASE, 'update_daily.py')); ud = importlib.util.module_from_spec(sp); sp.loader.exec_module(ud)
rows = [['dataset', 'source_path', 'key', 'base_rows', 'upstream_rows', 'only_base', 'only_upstream', 'changed', 'examples']]
for name, p, bsha, usha, br, urw in ud.read_tsv(os.path.join(REV, 'REVISIONS.tsv')):
    spec = ud.BY_NAME[name]; src = next(s for s in spec['src'] if p.startswith(s['dir'])); keys = set(src['srckeys'](os.path.basename(p)))
    def load(root):
        out = []
        for f in glob.glob(os.path.join(root, name, '*', '*.parquet')):
            t = ud.widen(pq.read_table(f), spec['cols']); k = ud.key_strings(t, spec)
            t = t.filter(pa.array([x in keys for x in k]))
            if t.num_rows: out.append(t)
        return pa.concat_tables(out) if out else None
    a, b = load(BASE), load(REV)
    cols = list(spec['cols']); idc = [c for c in ('date', 'code', 'item', 'investor', 'market') if c in cols]
    def recs(t):
        d = {}
        for r in (t.select(cols).to_pylist() if t is not None else []):
            d.setdefault(tuple(str(r[c]) for c in idc), []).append(tuple(str(r[c]) for c in cols))
        return d
    A, B = recs(a), recs(b)
    ob = sorted(set(A) - set(B)); ou = sorted(set(B) - set(A)); ch = sorted(k for k in set(A) & set(B) if sorted(A[k]) != sorted(B[k]))
    ex = []
    for k in ch[:3]:
        diffc = [c for c, x, y in zip(cols, A[k][0], B[k][0]) if x != y]
        ex.append(f"{k}: " + '；'.join(f"{c} {x}→{y}" for c, x, y in zip(cols, A[k][0], B[k][0]) if x != y))
    ex += [f"只在上游 {k}" for k in ou[:2]] + [f"只在本機 {k}" for k in ob[:2]]
    rows.append([name, p, ','.join(sorted(keys)), a.num_rows if a is not None else 0, b.num_rows if b is not None else 0, len(ob), len(ou), len(ch), ' | '.join(ex)[:600]])
with open(OUT, 'w', newline='', encoding='utf-8') as f: csv.writer(f).writerows(rows)
for r in rows: print(r)
