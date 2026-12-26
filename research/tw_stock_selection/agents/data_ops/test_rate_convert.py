#!/usr/bin/env python3
"""rate_convert.py 的測試。用法：python3 -I -B test_rate_convert.py <全新的暫存資料夾>；用庫內央行原始檔加合成改動，不連網。"""
import csv, gzip, io, json, subprocess, sys
from pathlib import Path
H = Path(__file__).resolve().parent; S = Path(sys.argv[1]); S.mkdir(parents=True); RAW = (H.parents[1] / 'raw/official/cbc_a13rate/20261223/A13Rate.csv').read_bytes(); bad = n = 0
def run(name, raw, month, prev=None):
    f, o = S / f'{name}.csv', S / f'{name}.gz'; f.write_bytes(raw); r = subprocess.run([sys.executable, '-I', '-B', str(H / 'rate_convert.py'), str(f), str(o), '--month', month, *(['--prev', str(prev)] if prev else [])], capture_output=True, text=True)
    return r.returncode, (json.loads(r.stdout) if r.returncode == 0 else r.stderr), o
def ck(t, ok, x=''): global bad, n; n += 1; bad += not ok; print('PASS' if ok else 'FAIL', t, '' if ok else x)
T = RAW.decode('utf-8-sig'); L = T.split('\r\n'); K = next(i for i, x in enumerate(L) if x.startswith('土地銀行,11511,')); enc = lambda x: ('\ufeff' + x).encode('utf-8')
def edit(f): M = list(L); f(M); return enc('\r\n'.join(M))
c, j, o = run('a', RAW, '2026-12'); b = gzip.decompress(o.read_bytes()).decode('utf-8'); src = [[r['銀行'], r['年月'], r['定存利率-一年期-機動']] for r in csv.DictReader(io.StringIO(T))]
ck('1 真實檔逐列相同、無 BOM、欄名正確、標籤 2026-12', c == 0 and b.startswith('銀行,年月,定存利率-一年期-機動\n') and [x.split(',') for x in b.rstrip('\n').split('\n')[1:]] == src and j['late_seal'] is False, j)
ck('2 標籤 2027-01 缺 12 月 → 4，不留檔', (r := run('b', RAW, '2027-01'))[0] == 4 and not r[2].exists(), r)
new = edit(lambda M: M.insert(K + 1, M[K].replace(',11511,', ',11512,', 1))); r = run('c', new, '2027-01', o); ck('3 新增一個月 → added 只有那一列', r[0] == 0 and r[1]['added'] == ['土地銀行 2026-12'] and not r[1]['revised_months'] and not r[1]['removed'], r)
def rev(M): x = M[K - 5].split(','); x[15] = '9.990'; M[K - 5] = ','.join(x); M.insert(K + 1, M[K].replace(',11511,', ',11512,', 1))
r = run('d', edit(rev), '2027-01', o); ck('4 舊月份被改 → 照收並列出', r[0] == 0 and len(r[1]['revised_months']) == 1, r)
r = run('e', RAW, '2026-11'); ck('5 比標籤晚 → late_seal 為 true', r[0] == 0 and r[1]['late_seal'] is True and r[1]['latest_data_month'] == '2026-11', r)
def setv(v): return lambda M: M.__setitem__(K, ','.join([*M[K].split(',')[:15], v, *M[K].split(',')[16:]]))
ck('6 最新月空白 → 4', run('f', edit(setv('')), '2026-12')[0] == 4); ck('7 值是「-」→ 2', run('g', edit(setv('-')), '2026-12')[0] == 2)
ck('8 重複列 → 2', run('h', edit(lambda M: M.insert(K, M[K])), '2026-12')[0] == 2); ck('9 缺欄 → 2', run('i', enc(T.replace('定存利率-一年期-機動', '別欄')), '2026-12')[0] == 2)
f = S / 'a.csv'; ck('10 輸出已存在 → 2，不覆寫', subprocess.run([sys.executable, '-I', '-B', str(H / 'rate_convert.py'), str(f), str(o), '--month', '2026-12'], capture_output=True).returncode == 2)
print(f'{n - bad} PASS、{bad} FAIL'); sys.exit(bool(bad))
