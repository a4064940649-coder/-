#!/usr/bin/env python3
"""MIX-05 名單用的月營收延伸檔（原檔不動，另存一份）。不連網、不算報酬、不讀 forward。
內容＝固定營收檔原位元組（02657e7c…，到 2026-09）＋ 上游官方彙總表的新月份列（格式同原檔五欄）。
  涵蓋：只收上游逐批檔 part＝0（國內公司），同原檔；值：彙總表「當月營收」（千元），彙總表沒有才用逐批檔的值。
  時點：--asof 台北時間以前的最後一個上游提交；逐批檔名也要不晚於它（檔名是台北時間）。
  自檢：同一套方法重做 2026-09，逐家和原檔比；不同的分成「原檔之後公司才更正」（原檔值＝逐批首見值）與「說不清」兩類。
用法：python3 -I -B extend_rev.py --tsd <上游倉庫> --asof 2026-12-31T22:00 --out <資料夾> [--months 2026-10,2026-11]
結束碼 0＝可用；1＝不可用（缺月、家數不到前一月 97%、自檢不符太多）。"""
import argparse, csv, hashlib, io, json, os, subprocess, sys
BASE = '/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv'; BASE_SHA = '02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898'
ap = argparse.ArgumentParser(); ap.add_argument('--tsd', required=True); ap.add_argument('--asof', required=True); ap.add_argument('--out', required=True)
ap.add_argument('--months', default='2026-10,2026-11'); a = ap.parse_args()
sha = lambda b: hashlib.sha256(b).hexdigest()
def git(*x): return subprocess.run(['git', '-c', 'gc.auto=0', '-C', a.tsd, *x], check=True, capture_output=True).stdout
raw = open(BASE, 'rb').read(); assert sha(raw) == BASE_SHA and raw.endswith(b'\n'), '原檔雜湊不符，停'
C = git('rev-list', '-1', f'--before={a.asof}:00+08:00', 'HEAD').decode().strip(); assert C, '找不到時點以前的提交'
names = git('ls-tree', '-r', '--name-only', C, 'data/meta/revenue_seen').decode().split('\n')
tab = lambda p: list(csv.DictReader(io.StringIO(git('show', f'{C}:{p}').decode('utf-8-sig'))))
MK = {'twse': 'sii', 'tpex': 'otc'}; stamp = a.asof.replace(':', '') + '00'
def month(m):
    first = {}                                                                          # (市場, 代號) → 逐批檔的值（part＝0）
    for p in sorted(x for x in names if x.startswith(f'data/meta/revenue_seen/{m}/') and x.rsplit('/', 1)[1][:17] <= stamp):
        for r in tab(p):
            if r['part'].strip() == '0': first.setdefault((MK.get(r['market'], r['market']), r['stock_id'].strip()), float(r['revenue']))
    hist = {(MK[k], r['stock_id'].strip()): (r['name'].strip(), float(r['當月營收'])) for k in MK for r in tab(f'data/mops/revenue_hist/{m}_{k}.csv') if r['當月營收'].strip()}
    rows = {k: hist.get(k, ('', v)) for k, v in first.items()}
    return rows, first, dict(家數=len(rows), 只有逐批檔=sorted(k[1] for k in rows if k not in hist), 值被更正=sorted(k[1] for k in rows if k in hist and hist[k][1] != first[k]))
old = {}
for x in csv.reader(io.StringIO(raw.decode('utf-8'))):
    if x[0] == '2026-09-01': old[(x[1], x[2])] = float(x[4])
chk, chk0, _ = month('2026-09'); both = old.keys() & chk.keys()
R = dict(原檔=BASE_SHA, 上游提交=C, 提交時間=git('show', '-s', '--format=%cI', C).decode().strip(), 時點台北=a.asof, 自檢2026_09=dict(原檔家數=len(old), 重做家數=len(chk), 只在原檔=sorted(k[1] for k in old.keys() - chk.keys()),
         只在重做=sorted(k[1] for k in chk.keys() - old.keys()), 事後更正_原檔不動=[(k[1], old[k], chk[k][1]) for k in sorted(both) if old[k] != chk[k][1] and old[k] == chk0[k]],
         說不清的不同=[(k[1], old[k], chk0[k], chk[k][1]) for k in sorted(both) if old[k] not in (chk0[k], chk[k][1])]), 月份={})
out = io.StringIO(); w = csv.writer(out, lineterminator='\n'); n_prev = len(old); bad = []
for m in a.months.split(','):
    rows, _, st = month(m); R['月份'][m] = st
    if len(rows) < 0.97 * n_prev: bad.append(f'{m} 只有 {len(rows)} 家')
    n_prev = len(rows)
    for k in sorted(rows, key=lambda k: (k[0] != 'sii', k[1])): w.writerow([f'{m}-01', k[0], k[1], rows[k][0], rows[k][1]])
c = R['自檢2026_09']
if len(c['只在原檔']) + len(c['只在重做']) + len(c['說不清的不同']) > 10: bad.append('自檢說不清的不同超過 10 家')
new = raw + out.getvalue().encode('utf-8'); assert new[:len(raw)] == raw
os.makedirs(a.out, exist_ok=True); f = os.path.join(a.out, f"tw_revenue_ext_{a.months.split(',')[-1]}.csv")
with open(f, 'wb') as fh: fh.write(new)
R.update(輸出=f, 輸出sha256=sha(new), 結論='不可用：' + '；'.join(bad) if bad else '可用'); assert sha(open(BASE, 'rb').read()) == BASE_SHA
print(json.dumps(R, ensure_ascii=False, indent=1)[:4000]); sys.exit(bool(bad))
