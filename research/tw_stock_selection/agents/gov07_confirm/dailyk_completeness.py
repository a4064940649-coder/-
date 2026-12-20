#!/usr/bin/env python3
"""GOV07c 確認題　日 K 每日收件完整度：歷史分布（資料統計；不是績效、不執行引擎）。
用法：python3 -I -B dailyk_completeness.py --repo <官方日 K 的 git 倉庫> --out <json> [--csv <逐日 csv>]
只以 git ls-tree／cat-file --batch 讀（--no-optional-locks、GIT_NO_LAZY_FETCH=1）；本機沒有內容的檔列為 unreadable，不當成 0 列。
算法（登記文件 13.6(b)）：每個日檔的「四碼普通股列數」（代號符合 [1-9]ddd），上市（twse）、上櫃（tpex）分計；
  完整度＝當日列數 ÷ 前 20 個交易日列數的中位數（前面不足 20 日的頭 20 個日檔不算）。
另算一個候選分母「前 20 日的最大值」供比較，以及每日列數相對前一日的增減（新上市櫃、下市櫃造成的正常變動幅度）。"""
import sys, os, json, argparse, subprocess, statistics

ap = argparse.ArgumentParser(); ap.add_argument('--repo', required=True); ap.add_argument('--out', required=True); ap.add_argument('--csv')
a = ap.parse_args()
env = dict(os.environ, GIT_NO_LAZY_FETCH='1')
ls = subprocess.run(['git', '--no-optional-locks', '-C', a.repo, 'ls-tree', 'HEAD', 'data/universe/daily/'], capture_output=True, text=True, check=True, env=env).stdout
items = [(l.split()[2], l.split('\t')[1].rsplit('/', 1)[1][:10]) for l in ls.strip().split('\n') if l.endswith('.csv') and l.split('\t')[1].rsplit('/', 1)[1][:4].isdigit()]
head = subprocess.run(['git', '--no-optional-locks', '-C', a.repo, 'rev-parse', 'HEAD'], capture_output=True, text=True, check=True, env=env).stdout.strip()
have = set(x.split()[0] for x in subprocess.run(['git', '--no-optional-locks', '-C', a.repo, 'cat-file', '--batch-check', '--batch-all-objects'],
                                                   capture_output=True, text=True, check=True, env=env).stdout.splitlines())
p = subprocess.Popen(['git', '--no-optional-locks', '-C', a.repo, 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
rows = []; unreadable = []
for sha, day in items:
    if sha not in have:
        unreadable.append(day); continue
    p.stdin.write((sha + '\n').encode()); p.stdin.flush()
    hdr = p.stdout.readline().decode().split(); n = int(hdr[2]); data = p.stdout.read(n); p.stdout.read(1)
    lines = data.decode('utf-8-sig').split('\n'); cols = lines[0].strip().split(',')
    ci, mi, cl = cols.index('stock_id'), cols.index('market'), cols.index('close')
    cnt = dict(twse=0, tpex=0); traded = dict(twse=0, tpex=0); has50 = 0
    for ln in lines[1:]:
        f = ln.split(',')
        if len(f) <= max(ci, mi, cl):
            continue
        c = f[ci]
        if c == '0050':
            has50 = 1
        if len(c) == 4 and c.isdigit() and c[0] != '0' and f[mi] in cnt:
            cnt[f[mi]] += 1; traded[f[mi]] += int(f[cl] not in ('', '--'))
    rows.append((day, cnt['twse'], cnt['tpex'], traded['twse'], traded['tpex'], has50))
p.stdin.close(); p.wait()
rows.sort()
res = dict(repo_head=head, n_files=len(items), n_read=len(rows), unreadable=unreadable, first=rows[0][0], last=rows[-1][0], no_0050_row=[r[0] for r in rows if not r[5]], markets={})
out_csv = ['date,twse,tpex,twse_traded,tpex_traded,has_0050,ratio_twse_med20,ratio_tpex_med20']
ratios = {}
for k, col in (('twse', 1), ('tpex', 2)):
    v = [r[col] for r in rows]
    rm, rx, dd = [], [], []
    for i in range(20, len(v)):
        w = v[i - 20:i]
        rm.append((v[i] / statistics.median(w), rows[i][0])); rx.append((v[i] / max(w), rows[i][0])); dd.append((v[i] - v[i - 1], rows[i][0]))
    ratios[k] = {d: x for x, d in rm}
    s = sorted(rm); q = lambda p_: s[int(p_ * (len(s) - 1))][0]
    res['markets'][k] = dict(n=len(rm), rows_min=min(v), rows_max=max(v), ratio_med20_min=s[0], ratio_med20_5_lowest=s[:5], ratio_med20_p001=q(0.001), ratio_med20_p01=q(0.01),
                             ratio_med20_median=q(0.5), ratio_med20_max=s[-1], n_below={str(t): sum(1 for x, _ in rm if x < t) for t in (0.98, 0.985, 0.99, 0.995)},
                             ratio_max20_min=min(rx), n_below_max20={str(t): sum(1 for x, _ in rx if x < t) for t in (0.98, 0.985, 0.99)},
                             day_change_min=min(dd), day_change_max=max(dd), n_day_drop_ge={str(t): sum(1 for x, _ in dd if x <= -t) for t in (3, 5, 10)})
for r in rows:
    out_csv.append(','.join(map(str, r)) + ',' + ','.join(f'{ratios[k][r[0]]:.6f}' if r[0] in ratios[k] else '' for k in ('twse', 'tpex')))
if a.csv:
    open(a.csv, 'w', encoding='utf-8').write('\n'.join(out_csv) + '\n')
open(a.out, 'w', encoding='utf-8').write(json.dumps(res, ensure_ascii=False, indent=1) + '\n')
print('ok', res['n_read'], 'files', {k: (round(m['ratio_med20_min'][0], 4), m['ratio_med20_min'][1]) for k, m in res['markets'].items()})
