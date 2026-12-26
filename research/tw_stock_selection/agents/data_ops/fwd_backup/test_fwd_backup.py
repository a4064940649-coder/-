#!/usr/bin/env python3
"""fwd_backup.py 與 forward.gitignore 的測試（純合成資料）。用法：python3 -I -B test_fwd_backup.py <空的暫存資料夾>"""
import json, shutil, subprocess, sys
from pathlib import Path
H = Path(__file__).resolve().parent; T = Path(sys.argv[1]); T.mkdir(parents=True, exist_ok=True); assert not any(T.iterdir()), '要空資料夾'
bad = 0


def run(*a):
    r = subprocess.run([sys.executable, '-I', '-B', str(H / 'fwd_backup.py'), *map(str, a)], capture_output=True, text=True); return r.returncode, r.stdout + r.stderr


def ck(n, ok, note=''):
    global bad; bad += not ok; print(('PASS ' if ok else 'FAIL ') + n, note if not ok else '')


F, O = T / 'forward', T / 'outputs'; O.mkdir()
def w(p, s):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(s, encoding='utf-8')
w(F / 'inputs/_init/REV_BASE.csv', ''.join(f'{i},{i * 7919 % 10007}\n' for i in range(20000))); w(F / 'inputs/_init/MANIFEST.json', '{}')
R = ['--root', f'forward={F}', '--root', f'outputs={O}']; rc = [run('pack', *R, '--store', T / 'S', '--name', '_init')]
days = ['2027-01-29', '2027-02-01', '2027-02-02']
for i, d in enumerate(days):
    w(F / f'inputs/{d}/daily_{d}.csv', f'{d},' + 'x' * 500); w(F / f'inputs/{d}/MANIFEST.json', '{"d":"%s"}' % d)
    for f in ('INPUT_LOG.csv', 'revenue/REV_VERSIONS.csv'):
        w(F / f, ''.join(f'{x},{f}\n' for x in days[:i + 1]))
    w(O / d / 'nav.csv', 'date,nav\n' + ''.join(f'{x},1\n' for x in days[:i + 1]))
    rc.append(run('pack', *R, '--store', T / 'S', '--name', d))
    if i == 1:
        base = (F / 'inputs/_init/REV_BASE.csv').read_text().split('\n'); base[5] = '5,更正'; base[15000] = '15000,更正'
        for q in ('revenue/pending', 'inputs/2027-02-02'):    # 營收快照：基準檔改兩行＋尾端加列；次日再抄一份進每日包
            w(F / q / 'rev_snap_2027-01.csv', '\n'.join(base) + 'new,1\n')
        rc.append(run('pack', *R, '--store', T / 'S', '--name', d + 'x'))
        snap = rc[-1][1]
        rc.append(run('pack', *R, '--store', T / 'M', '--name', '2027-02')); shutil.copytree(F, T / 'F_month')
ck('b1 逐日打包', all(c == 0 for c, _ in rc), rc)
L = T / 'S/BACKUP_LOG.csv'
a = run('restore', '--bundles', T / 'S/bundles', '--log', L, '--out', T / 'r1'); b = run('compare', *R, '--restored', T / 'r1'); ck('b2 全部日包還原，逐檔相同', a[0] == b[0] == 0, (a, b))
a = run('restore', '--bundles', T / 'M/bundles', '--log', T / 'M/BACKUP_LOG.csv', '--out', T / 'rm')
b = run('restore', '--bundles', T / 'S/bundles', '--log', L, '--out', T / 'r2', '--from-dir', T / 'rm', '--after', days[1] + 'x'); c = run('compare', *R, '--restored', T / 'r2')
ck('b3 月包＋月底後日包還原，逐檔相同', a[0] == b[0] == c[0] == 0, (a, b, c))
ck('b4 兩種還原產生的 STATE 與原本相同', json.loads((T / 'r1/STATE.json').read_text()) == json.loads((T / 'S/STATE.json').read_text()) == json.loads((T / 'r2/STATE.json').read_text()))
shutil.copytree(T / 'S/bundles', T / 'x1'); (T / 'x1/2027-02-01.p01.json').unlink(); ck('b5 缺一片即停，且不留下 files', run('restore', '--bundles', T / 'x1', '--log', L, '--out', T / 'n1')[0] == 3 and not (T / 'n1/files').exists())
shutil.copytree(T / 'S/bundles', T / 'x2'); p = T / 'x2/2027-02-01.p01.json'; s = p.read_text(); k = s.index('"data":"') + 40; p.write_text(s[:k] + ('A' if s[k] != 'A' else 'B') + s[k + 1:])
ck('b6 改一個字即停', run('restore', '--bundles', T / 'x2', '--log', L, '--out', T / 'n2')[0] == 3)
shutil.copytree(T / 'S/bundles', T / 'x3'); p = T / 'x3/2027-02-01.p01.json'; p.write_text('<tag> notice {"notice":"x"}\n' + p.read_text() + '\n</tag> more'); p.rename(T / 'x3/zz.txt')
ck('b7 工具外加說明、檔名不同仍可還原', run('restore', '--bundles', T / 'x3', '--log', L, '--out', T / 'n3')[0] == 0)
f = F / f'inputs/{days[0]}/daily_{days[0]}.csv'; old = f.read_text(); f.write_text('改寫'); ck('b8 已備份的檔被改寫即停', run('pack', *R, '--store', T / 'S', '--name', 'z')[0] == 3); f.write_text(old)
f.rename(T / 'gone'); ck('b9 本機少檔即停', run('pack', *R, '--store', T / 'S', '--name', 'z')[0] == 2); (T / 'gone').rename(f)
ck('b10 沒有新檔不打包', '沒有新檔' in run('pack', *R, '--store', T / 'S', '--name', 'z')[1])
ck('b11 營收快照只存不同的行', int((T / 'S/BACKUP_LOG.csv').read_text().split('2027-02-01x,')[1].split('\n')[0].split(',')[-1]) < 60, snap)
# 記憶體：40 份 15 MB 快照（原始 600 MB）還原，峰值須遠低於總量
G = T / 'big'; G.mkdir(); body = ''.join(f'{i:07d},{i * 7919 % 1000003}\n' for i in range(900000)); names = []
for i in range(40):
    body += f'new{i},1\n'; w(G / f'rev_{2027 + i // 12}-{i % 12 + 1:02d}.csv', body); names.append(run('pack', '--root', f'g={G}', '--store', T / 'SG', '--name', f'n{i:02d}')[0])
code = "import resource,subprocess,sys;r=subprocess.run(sys.argv[1:]).returncode;print(r,resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss//1024)"
o = subprocess.run([sys.executable, '-I', '-c', code, sys.executable, '-I', '-B', str(H / 'fwd_backup.py'), 'restore', '--bundles', str(T / 'SG/bundles'), '--log', str(T / 'SG/BACKUP_LOG.csv'), '--out', str(T / 'rg')], capture_output=True, text=True).stdout.split()
tot = sum(x.stat().st_size for x in G.iterdir()) >> 20; peak = int(o[-1]); a = run('compare', '--root', f'g={G}', '--restored', T / 'rg')
ck(f'b12 還原記憶體不隨總量成長（原始 {tot} MB、峰值 {peak} MB）', set(names) == {0} and o[-2] == '0' and a[0] == 0 and peak < 200 and tot > 400, (o, a))
# 推送名單：.gitignore 與 pushlist 兩個方法須得到同一份
P = T / 'push'; ok = ['INPUT_LOG.csv', 'SEALED_LOG.csv', 'OPS_LOG.csv', 'CLOSURE_LIST.csv', 'AMEND_LOG.csv', 'AMEND_PENDING_LOG.csv', 'AMEND_REPLAY_LOG.csv', 'COMPARE_LOG.csv', 'DEADLINE_LOG.csv',
     'RULEUPD_LOG.csv', 'RULEUPD_REPLAY_LOG.csv', 'RULECHECK_LOG.csv', 'PREFIX_LOG.csv', 'JUDGE_LOG.csv', 'revenue/REV_INGEST_LOG.csv', 'revenue/REV_BATCH_LOG.csv', 'inputs/_init/MANIFEST.json',
     'inputs/2027-01-29/MANIFEST.json', 'inputs/2027-01-29.amend1/MANIFEST.json', 'receipts/rate_2027-01.json', 'held/2027-02-01.json', 'amend_pending/2027-02-01.C.1.json']
no = ['revenue/REV_VERSIONS.csv', 'inputs/2027-01-29/daily_2027-01-29.csv', 'inputs/_rate_2027-01/A13Rate.csv.gz', 'evidence/a.json', 'evidence/MANIFEST.json', 'inputs/_init/REV_BASE.csv',
      'inputs/_init/calendar.csv', 'inputs/_year_2027/twse_holidaySchedule_2027.json', 'inputs/_init/e50_state.json', 'revenue/pending/rev_snap_2027-01.csv', 'revenue/pending/rev_snap_2027-01.meta.json',
      'receipts/x.csv', 'inputs/a/b/MANIFEST.json', 'outputs/nav.csv', 'rates_revised/A13Rate.csv.gz', 'outputs_amend/x/old.json', 'INPUT_LOG.pending.csv', 'other.csv']
for x in ok + no:
    w(P / x, 'x')
c, out = run('pushlist', '--forward', P); ck('p1 pushlist 只列名單內', c == 0 and set(ok) == {x for x in out.split('\n') if x and not x.startswith('可推')}, out)
cases = [('inputs/_init/MANIFEST.json', '{"source": "/home/user/somebody-acct/x.csv"}', 3), ('OPS_LOG.csv', 'utc,day,--out /tmp/abc/o,0,', 3), ('AMEND_REPLAY_LOG.csv', 'P,/root/w/old,/root/w/new', 3),
         ('RULEUPD_REPLAY_LOG.csv', 'P,/home/user/fwdwork/../acct/o', 3), ('receipts/rate_2027-01.json', '{"by":"a.b@example.com"}', 3), ('INPUT_LOG.csv', 'x,~/acct/y', 3),
         ('inputs/_init/MANIFEST.json', '{"source": "/home/user/fwdwork2/x.csv"}', 3),
         ('OPS_LOG.csv', 'x,沒有/home/acct/a.csv', 3), ('OPS_LOG.csv', 'src:/home/acct/a.csv', 3), ('OPS_LOG.csv', 'file:///home/acct/a', 3), ('OPS_LOG.csv', '/workspaces/acct/a', 3),
         ('OPS_LOG.csv', '見 https://a.example/x，/home/acct/b', 3), ('OPS_LOG.csv', 'https://a.example/x,/root/acct', 3), ('OPS_LOG.csv', '/home/user/fwdwork:/home/acct', 3),
         ('OPS_LOG.csv', '/home/user/fwdwork/a與/home/acct', 3), ('OPS_LOG.csv', '/home/user/fwdwork王acct/a', 3),
         ('OPS_LOG.csv', '沒有/home/user/fwdwork/a.csv（/home/user/fwdwork）', 0),
         ('inputs/_init/MANIFEST.json', '{"source": "/home/user/fwdwork/src/data/x.csv"}', 0), ('receipts/rate_2027-01.json', '{"u":"https://www.example.com/home/data/x.csv","s":"upstream data/universe/daily/a.csv@0af"}', 0)]
res = []
for f, txt, want in cases:
    (P / f).write_text(txt, encoding='utf-8'); r = run('pushlist', '--forward', P, '--path-ok', '/home/user/fwdwork'); (P / f).write_text('x'); res.append((f, r[0], want, 'acct' in r[1]))
ck('p3 夾帶本機路徑、信箱即停，允許的前綴與網址放行，訊息不印內容', all(g == w and not leak for _, g, w, leak in res), res)
(P / 'OPS_LOG.csv').write_text('/home/acct/a'); (P / 'INPUT_LOG.csv').write_text('/home/acct/b')
h1 = run('pushlist', '--forward', P, '--hold', 'OPS_LOG.csv'); h2 = run('pushlist', '--forward', P, '--hold', 'OPS_LOG.csv', '--hold', 'INPUT_LOG.csv'); h3 = run('pushlist', '--forward', P, '--hold', 'revenue/REV_VERSIONS.csv')
ck('p4 --hold 只停指名的檔並印雜湊；沒指名的仍整批停；名單外的不收', h1[0] == 3 and h2[0] == 0 and '\nOPS_LOG.csv' not in '\n' + h2[1] and '停推 OPS_LOG.csv sha256 ' in h2[1] and 'SEALED_LOG.csv' in h2[1] and h3[0] == 2, (h1, h2, h3))
(P / 'OPS_LOG.csv').write_text('x'); (P / 'INPUT_LOG.csv').write_text('x')
shutil.copy(H / 'forward.gitignore', P / '.gitignore')
subprocess.run(['git', 'init', '-q', str(P)], check=True); subprocess.run(['git', '-C', str(P), 'add', '.'], check=True)
got = set(subprocess.run(['git', '-C', str(P), 'ls-files'], capture_output=True, text=True).stdout.split('\n')) - {''}
ck('p2 .gitignore 只放行名單內', got == set(ok) | {'.gitignore'}, sorted(got ^ (set(ok) | {'.gitignore'})))
print(f'{"全部通過" if not bad else str(bad) + " 項失敗"}'); sys.exit(bool(bad))
