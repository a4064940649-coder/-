#!/usr/bin/env python3
"""兩份修改稿的測試（只在暫存套用，不碰正式檔；帳戶用假的）。
用法：python3 -I -B test_drafts.py --tsd <官方日K倉庫> [--work 暫存]
A：1_cutoff.diff；B：2_owner_list_check.diff（有名單相同、不同、沒有名單、--force）。結束碼 0＝全過。"""
import argparse, ast, json, os, re, shutil, subprocess, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(H, '..', '..', '..', '..', '..')); E = 'research/tw_stock_selection/agents/'
RD, CK, MR, OO = E + 'eng_official_second_source/rebalance_readiness.py', E + 'eng_audit_fixes_2026-11/check_revenue_ready.py', 'xq_scripts/site/monthly_rebalance.py', 'xq_scripts/site/owner_orders.py'
ap = argparse.ArgumentParser(); ap.add_argument('--tsd', required=True); ap.add_argument('--work'); A = ap.parse_args()
W = A.work or tempfile.mkdtemp(prefix='drafts_'); n = [0, 0]


def ok(c, m):
    n[0 if c else 1] += 1; print(('過　' if c else '不過') + '｜' + m)


def tree(name, diffs):
    d = os.path.join(W, name); shutil.rmtree(d, ignore_errors=True)
    for p in ('xq_scripts/site', E + 'eng_official_second_source', E + 'eng_audit_fixes_2026-11'):
        shutil.copytree(os.path.join(ROOT, p), os.path.join(d, p), ignore=shutil.ignore_patterns('state', 'data', 'draft_20y', '__pycache__'))
    for l in ('s18_live_list', 'audit_daily'):
        os.symlink(os.path.join(ROOT, E, l), os.path.join(d, E, l))
    os.symlink(os.path.join(ROOT, 'research/tw_stock_selection/raw'), os.path.join(d, 'research/tw_stock_selection/raw'))
    for f in diffs:
        r = subprocess.run(['patch', '-p1', '--batch', '-i', os.path.join(H, f)], cwd=d, capture_output=True, text=True)
        ok(r.returncode == 0 and 'fuzz' not in r.stdout, f'{name}：{f} 套得上')
    return d


def run(d, p, *a):
    r = subprocess.run([sys.executable, '-I', '-B', os.path.join(d, p), *a], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def code(d, p):                       # 去掉所有字串後的程式結構：用來證明只改文字
    t = ast.parse(open(os.path.join(d, p), encoding='utf-8').read())
    for x in ast.walk(t):
        if isinstance(x, ast.Constant) and isinstance(x.value, str):
            x.value = ''
    return ast.dump(t)


old = tree('old', []); new = tree('new', ['1_cutoff.diff', '2_owner_list_check.diff'])
print('== A 截止時點')
ok(code(old, RD) == code(new, RD) and code(old, MR) == code(new, MR), '總檢查與 monthly_rebalance.py 除了字串以外完全沒變')
ok(not any(re.search(r'T14:00:00Z', open(os.path.join(new, p), encoding='utf-8').read()) for p in (RD, CK, MR, OO)), '四支程式都沒有 T14:00:00Z')
hold = os.path.join(W, 'hold.csv'); open(hold, 'w').write('代號,股數\n6614,1\n')
for d, want in ((old, '2026-12-11T14:00:00Z'), (new, '2026-12-11T22:00:00Z')):
    j = os.path.join(d, 'r.json'); run(d, RD, '--signal-date', '2026-12-11', '--tsd', A.tsd, '--no-fetch', '--holdings', hold, '--json', j, '--work', os.path.join(d, 'w'))
    ok(json.load(open(j))['rev_cutoff'] == want, f'總檢查沒給 --rev-cutoff 時用 {want}（{os.path.basename(d)}）')
b = ['--month', '2026-11', '--tsd', A.tsd]; c = b + ['--cutoff', '2026-12-11T22:00:00Z']
o, m = run(old, CK, *c), run(new, CK, *c); cut = lambda t: [x for x in t.splitlines() if not x.startswith('首見紀錄')]
ok(o[0] == m[0] and cut(o[1]) == cut(m[1]), '到齊檢查有給 --cutoff 時，除了首見時間那一行，新舊輸出與結束碼逐字相同')
x = next(l for l in m[1].splitlines() if l.startswith('首見紀錄')); f = re.findall(r'T(\d\d)(\d\d)(\d\d)\.csv', subprocess.run(['git', '-C', A.tsd, 'ls-tree', '--name-only', 'HEAD', 'data/meta/revenue_seen/2026-11/'], capture_output=True, text=True).stdout)
ok('UTC' not in x and '：台北 '.replace('：', '最後一份 ') in x and ':'.join(f[-1]) in x, '首見時間照檔名印台北時間，沒有多加 8 小時')
o, m = run(old, CK, *b), run(new, CK, *b)
ok('沒有給 --cutoff' in m[1] and '沒有給 --cutoff' not in o[1] and o[0] == m[0], '到齊檢查沒給 --cutoff 時多印一行提醒，結束碼不變')

print('== B 下單表的名單核對')
L = json.load(open(os.path.join(ROOT, E, 's18_live_list/lists/2026-12.json'), encoding='utf-8'))
st = os.path.join(W, 'owner'); os.makedirs(st, exist_ok=True)
json.dump({'截至': '測試', '現金': 1000000, '底倉股數': None}, open(os.path.join(st, 'account.json'), 'w')); open(os.path.join(st, 'holdings.csv'), 'w').write('代號,名稱,股數,總成本\n')
dirs = {k: os.path.join(W, 'lists_' + k) for k in ('same', 'diff', 'none')}
for k, d in dirs.items():
    shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
json.dump(L, open(os.path.join(dirs['same'], '2026-12.json'), 'w')); X = json.loads(json.dumps(L)); X['top20'][0], X['top20'][1] = X['top20'][1], X['top20'][0]; json.dump(X, open(os.path.join(dirs['diff'], '2026-12.json'), 'w'))


def owner(d, k, *more):
    out = os.path.join(W, 'o_' + os.path.basename(d) + '_' + k + ('_f' if more else '')); shutil.rmtree(out, ignore_errors=True)
    rc, t = run(d, OO, '--month', '2026-12', '--tsd', A.tsd, '--rev-cutoff', '2026-12-11T22:00:00Z', '--state-dir', st, '--out-dir', out, '--lists-dir', dirs[k], *more)
    p = os.path.join(out, 'owner_orders_2026-12'); return rc, t, (json.load(open(p + '.json')) if os.path.exists(p + '.json') else None), (open(p + '.txt', encoding='utf-8').read() if os.path.exists(p + '.txt') else '')


a0 = owner(old, 'same'); a1 = owner(new, 'same')
ok(a1[0] == 0 and a1[2]['名單核對'].endswith('相同') and a0[2] == a1[2] and a0[3] == a1[3], '名單相同：照出，下單表 json、txt 新舊完全相同')
r = owner(new, 'diff'); ok(r[0] != 0 and r[2] is None and '不同' in r[1], '名單不同：停，沒有下單表')
z = owner(old, 'none'); ok(z[0] == 0 and z[2] is not None, '（對照）舊程式沒有名單時照樣出表')
r = owner(new, 'none'); ok(r[0] != 0 and r[2] is None and '停止，沒有產生下單表' in r[1], '沒有名單：停，沒有下單表')
for k in ('none', 'diff'):
    r = owner(new, k, '--force'); ok(r[0] == 0 and '不可發出' in r[2]['名單核對'] and '不可發出' in r[3] and r[2]['下單表'] == a1[2]['下單表'], f'--force（{k}）：照出，json 與 txt 都標「不可發出」，股數與價格不變')
print(f'結果：{n[0]} 項過、{n[1]} 項不過'); sys.exit(1 if n[1] else 0)
