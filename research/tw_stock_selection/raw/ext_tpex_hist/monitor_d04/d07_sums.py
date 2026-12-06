# MON-D04 項目5：重算 SHA256SUMS.txt；檢查 ext_ownership SHA256SUMS 是否涵蓋新 qfii 原檔
import hashlib, json, os, datetime as dt
from pathlib import Path
H = Path('/home/user/-/research/tw_stock_selection/raw/ext_tpex_hist'); EO = H.parent/'ext_ownership'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def load(f):
    d = {}
    for l in f.read_text().splitlines():
        if l.strip():
            h, p = l.split('  ', 1); d[p] = h
    return d
L = load(H/'SHA256SUMS.txt')
out = {'listed': len(L), 'sums_mtime': dt.datetime.utcfromtimestamp((H/'SHA256SUMS.txt').stat().st_mtime).isoformat()}
bad, missing = [], []
for p, h in L.items():
    q = H/p[2:]
    if not q.exists(): missing.append(p); continue
    if sha(q) != h: bad.append((p, dt.datetime.utcfromtimestamp(q.stat().st_mtime).isoformat()))
out['missing'] = missing; out['mismatch'] = bad; out['ok'] = len(L) - len(bad) - len(missing)
unlisted = []
for q in sorted(H.rglob('*')):
    if q.is_file() and q.name != 'SHA256SUMS.txt' and '__pycache__' not in q.parts:
        r = './' + str(q.relative_to(H))
        if r not in L and not r.startswith('./monitor_d04/') and r != './MONITOR_D04.txt':
            unlisted.append(r)
out['unlisted_excluding_my_files'] = unlisted
# 新表的 sha（供報告引用）
for t in ['tables/otc_exright_official_2007_2014.parquet','tables/exmark_from_daily.parquet','tables/exmark_2007_unmarked.parquet','tables/inst_tpex/2014/2014-12.parquet','tables/tpex_qfii_daily_early.parquet']:
    out.setdefault('new_tables_sha', {})[t] = sha(H/t)
# 年度 SHA256SUMS（inst_tpex）
for y in (H/'tables/inst_tpex').iterdir():
    if (y/'SHA256SUMS').exists():
        for l in (y/'SHA256SUMS').read_text().splitlines():
            h, f = l.split('  ', 1); out.setdefault('inst_year_sums', []).append((str(y.name)+'/'+f, sha(y/f) == h))
    if (y/'_sources.tsv').exists():
        rows = [l.split('\t') for l in (y/'_sources.tsv').read_text().splitlines()[1:] if l]
        out['inst_sources_ok'] = sum(sha(H/r[0]) == r[1] for r in rows); out['inst_sources_n'] = len(rows)
# ext_ownership
E = load(EO/'SHA256SUMS.txt')
out['ext_ownership_sums_listed'] = len(E); out['ext_ownership_sums_mtime'] = dt.datetime.utcfromtimestamp((EO/'SHA256SUMS.txt').stat().st_mtime).isoformat()
raw = sorted(EO.glob('tpex_qfii_daily/*/*.json.gz'))
notin = [str(p.relative_to(EO)) for p in raw if './' + str(p.relative_to(EO)) not in E]
out['qfii_raw_files_total'] = len(raw); out['qfii_raw_not_in_ext_ownership_sums'] = len(notin)
out['qfii_raw_not_in_sums_range'] = [notin[0], notin[-1]] if notin else None
out['qfii_raw_not_in_sums_by_year'] = {}
for x in notin: out['qfii_raw_not_in_sums_by_year'][x.split('/')[1]] = out['qfii_raw_not_in_sums_by_year'].get(x.split('/')[1], 0) + 1
em = EO/'tpex_qfii_daily/_empty.txt'
out['empty_txt_in_sums'] = './tpex_qfii_daily/_empty.txt' in E
out['empty_txt_hash_matches'] = (E.get('./tpex_qfii_daily/_empty.txt') == sha(em)) if out['empty_txt_in_sums'] else None
rp = lambda p: p[2:] if p.startswith('./') else p
emis = [p for p, h in E.items() if (EO/rp(p)).exists() and sha(EO/rp(p)) != h]
out['ext_ownership_listed_mismatch'] = emis
out['ext_ownership_listed_missing'] = [p for p in E if not (EO/rp(p)).exists()]
json.dump(out, open(Path(__file__).with_name('out_d07.json'), 'w'), ensure_ascii=False, indent=1)
print(json.dumps({k: (v if not isinstance(v, list) or len(v) < 30 else v[:30] + ['...%d' % len(v)]) for k, v in out.items()}, ensure_ascii=False, indent=1))
