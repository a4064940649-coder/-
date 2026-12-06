# MON-D04 複核：重算 SHA256SUMS、找出新增列、比對新表 sha
import hashlib, json
from pathlib import Path
H = Path('/home/user/-/research/tw_stock_selection/raw/ext_tpex_hist')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
L = {}
for l in (H/'SHA256SUMS.txt').read_text().splitlines():
    if l.strip(): h, p = l.split('  ', 1); L[p] = h
old = json.load(open(H/'monitor_d04/out_d07.json'))
out = {'listed': len(L), 'mismatch': [], 'missing': []}
for p, h in L.items():
    q = H/p[2:]
    if not q.exists(): out['missing'].append(p)
    elif sha(q) != h: out['mismatch'].append(p)
out['ok'] = len(L) - len(out['mismatch']) - len(out['missing'])
allf = {'./'+str(q.relative_to(H)) for q in H.rglob('*') if q.is_file() and q.name != 'SHA256SUMS.txt' and '__pycache__' not in q.parts}
out['unlisted'] = sorted(allf - set(L))
# 舊清單：MON-D04 第一次稽核時的 2,115 檔 = 當時所有檔（unlisted 0）。以檔名推：新增＝monitor_d04/*、MONITOR_D04.txt 等
out['listed_paths_new_vs_d04_files'] = sorted(p for p in L if p.startswith('./monitor_d04/') or p == './MONITOR_D04.txt')
out['listed_other_candidates'] = sorted(p for p in L if not (p.startswith('./monitor_d04/') or p == './MONITOR_D04.txt'))
out['new_tables'] = {t: (L.get('./'+t) == h, sha(H/t) == h) for t, h in old['new_tables_sha'].items()}
json.dump(out, open(Path(__file__).with_name('out_d08.json'), 'w'), ensure_ascii=False, indent=1)
print(json.dumps({k: v for k, v in out.items() if k != 'listed_other_candidates'}, ensure_ascii=False, indent=1)); print('other', len(out['listed_other_candidates']))
