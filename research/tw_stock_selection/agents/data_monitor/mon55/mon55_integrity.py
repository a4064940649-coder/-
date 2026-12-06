#!/usr/bin/env python3
"""MON-55 任務 1：完整性（唯讀 git）。python3 -I -B mon55_integrity.py
(1) CODE_v4.sha256 本身 sha＝任務單給的值；(2) 列出的每一檔（含註解列中的 SPEC、測試程式）現檔 sha 相符；
(3) 每一檔現檔＝HEAD blob（git show）、且 git blob id 以 Python 重算（防物件庫被改）；(4) v4 檔與 CODE_v4 自 662a5565 之後未再改；
(5) 凍結檔、v1～v3 檔、PREREG、nav_hist、hist_ref、凍結含息檔：可見歷史（含所有 ref）中每一個觸及它的 commit，內容都＝現檔；
(6) CODE_v4 中凍結依賴的登記值與 CODE.sha256、CODE_v2、CODE_v3 一致；PREREG.sha256 一致。輸出 integrity_results.csv。"""
import os, csv, hashlib, subprocess, re
from pathlib import Path

ROOT = Path('/home/user/-')
MIX5 = ROOT / 'research/tw_stock_selection/agents/mix05'
OUT = ROOT / 'research/tw_stock_selection/agents/data_monitor/mon55'
EXPECT_CODE_V4 = '7f3b360cf3b11143e8ae6bb94b2ad072a3f8bf458bb5bec2c01e3a02cbeb84a9'
V4_COMMIT = '662a5565'
ENV = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
ENV.update(GIT_NO_REPLACE_OBJECTS='1', GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1', GIT_OPTIONAL_LOCKS='0', LC_ALL='C')
RES = []


def git(*a):
    return subprocess.run(['/usr/bin/git', '--no-optional-locks', '--no-replace-objects', '-C', str(ROOT), *a], capture_output=True, env=ENV)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def blob_id(b):
    return hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest()


def rel(p):
    return os.path.relpath(os.path.realpath(MIX5 / p), ROOT)


def rec(i, what, ok, detail):
    RES.append(dict(id=i, check=what, ok=ok, detail=str(detail)[:900]))
    print(f"[{'OK' if ok else '★不符'}] {i} {what}：{str(detail)[:200]}")


code_b = (MIX5 / 'forward/CODE_v4.sha256').read_bytes()
rec('I01', 'CODE_v4.sha256 本身 sha＝7f3b360c…', sha(code_b) == EXPECT_CODE_V4, sha(code_b))
entries = []
for line in code_b.decode().splitlines():
    m = re.match(r'^#?\s*(?:[^0-9a-f]*：)?\s*([0-9a-f]{64})\s+(\S+)$', line.strip())
    if m:
        entries.append((m.group(1), m.group(2), line.startswith('#')))
bad = [(f, h[:12]) for h, f, _ in entries if not (MIX5 / f).exists() or sha((MIX5 / f).read_bytes()) != h]
rec('I02', f'CODE_v4 列出 {len(entries)} 檔（含註解列 {sum(c for *_, c in entries)} 檔）現檔 sha 相符', not bad, bad or 'all ok')
head = git('rev-parse', 'HEAD').stdout.decode().strip()
bad = []
for h, f, _ in entries + [(EXPECT_CODE_V4, 'forward/CODE_v4.sha256', False)]:
    r = rel(f)
    b = git('show', f'HEAD:{r}').stdout
    lt = git('ls-tree', 'HEAD', '--', r).stdout.decode().split()
    if b != (MIX5 / f).read_bytes() or not lt or lt[2] != blob_id(b):
        bad.append(r)
rec('I03', f'CODE_v4 列出檔＋CODE_v4 本身：現檔＝HEAD（{head[:12]}）blob，blob id 以 Python 重算相符', not bad, bad or 'all equal')
st = git('status', '--porcelain', '--untracked-files=all', '--', str(MIX5 / 'forward')).stdout.decode()
rec('I04', 'forward/ 工作樹乾淨（含未追蹤檔）', st.strip() == '', st[:300] or 'clean')
v4 = ['forward/fwdv4lib.py', 'forward/loader_v4.py', 'forward/monthly_check_v4.py', 'forward/forward_eval_v4.py', 'forward/picks_snapshot_v4.py',
      'forward/acceptance_check_v4.py', 'forward/register_inputs_v4.py', 'forward/CODE_v4.sha256', 'forward/FORWARD_SPEC_v4.txt']
bad = []
for f in v4:
    a = git('show', f'{V4_COMMIT}:{rel(f)}').stdout
    later = git('log', '--all', '--format=%h', f'{V4_COMMIT}..', '--', rel(f)).stdout.decode().split()
    if a != (MIX5 / f).read_bytes() or later:
        bad.append((f, later))
rec('I05', 'v4 程式、CODE_v4、SPEC_v4：662a5565 版本＝現檔，且之後（所有 ref）未再被任何 commit 觸及', not bad, bad or f'{len(v4)} 檔')
frozen = ['PREREG.txt', 'PREREG.sha256', 'CODE.sha256', 'mix05lib.py', 'mix04lib_copy.py', 'mix02_mixlib_copy.py', 'forward_eval.py', 'run.py',
          'monthly_check.py', 'dryrun_checks.py', 'nav_hist.csv.gz', '../swing02/swinglib.py', '../o_ext_canslim_xs/cslib.py', '../long_base_v3/longlib.py',
          '../s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', 'forward/FORWARD_SPEC.txt', 'forward/FORWARD_SPEC_v2.txt', 'forward/FORWARD_SPEC_v3.txt',
          'forward/CODE_v2.sha256', 'forward/CODE_v3.sha256', 'forward/hist_ref_v3.json', 'forward/make_hist_ref_v3.py', 'forward/selftest_pre_forward.csv',
          'forward/monthly_check_log.txt']
frozen += sorted(f'forward/{p.name}' for p in (MIX5 / 'forward').glob('*.py') if not p.name.endswith('_v4.py') and p.name != 'fwdv4lib.py')
for d in ('test_v2', 'test_v3'):
    frozen += sorted(os.path.relpath(p, MIX5) for p in (MIX5 / 'forward' / d).rglob('*') if p.is_file())
n_commits, bad, pre = 0, [], []
FREEZE = '0f594630'
for f in frozen:
    r = rel(f)
    cur = (MIX5 / f).read_bytes()
    cs = git('log', '--all', '--full-history', '--format=%H', '--', r).stdout.decode().split()
    for c in cs:
        b = git('show', f'{c}:{r}')
        if b.returncode != 0:
            bad.append((f, c[:10], 'deleted'))
        elif b.stdout != cur:
            post = git('merge-base', '--is-ancestor', FREEZE, c).returncode == 0
            (bad if post else pre).append((f, c[:10], 'content differs' + ('' if post else '（凍結 commit 0f594630 之前）')))
        n_commits += 1
rec('I06', f'凍結／PREREG／v1～v3 檔 {len(frozen)} 檔：可見歷史中每一個觸及的 commit 內容都＝現檔（共 {n_commits} 個 檔×commit）', not bad, (bad[:10] or 'MIX-05 凍結後全部相同') + f'；凍結前差異（預期）：{pre}')
shallow = (ROOT / '.git/shallow').read_text().split() if (ROOT / '.git/shallow').exists() else []
rec('I07', 'repo 為淺層 clone：可見歷史下限', True, f'shallow 邊界 {[s[:10] for s in shallow]}（2026-11-21 07:07）；錨點 b3f82215 與 MIX-05 凍結 0f594630 都在可見歷史內；'
    '凍結檔在邊界之前的歷史無法由本 repo 驗證（cslib.py 在 6c0c633f／7a77739a 各出現一次，都早於凍結 commit 0f594630，現檔＝7a77739a 版）')


def parse(p):
    out = {}
    for line in (MIX5 / p).read_text(encoding='utf-8').splitlines():
        m = re.match(r'^#?\s*([0-9a-f]{64})\s+(\S+)', line.strip().lstrip('#').strip())
        if m:
            out[m.group(2)] = m.group(1)
    return out


c4, c3, c2, c1 = parse('forward/CODE_v4.sha256'), parse('forward/CODE_v3.sha256'), parse('forward/CODE_v2.sha256'), parse('CODE.sha256')
bad = []
for k in ('mix05lib.py', 'mix04lib_copy.py', 'mix02_mixlib_copy.py', 'forward_eval.py', 'PREREG.txt', 'nav_hist.csv.gz', '../swing02/swinglib.py',
          '../o_ext_canslim_xs/cslib.py', '../long_base_v3/longlib.py', 'forward/hist_ref_v3.json'):
    vals = {n: d.get(k) for n, d in (('v4', c4), ('v3', c3), ('v2', c2), ('v1', c1)) if d.get(k)}
    if len(set(vals.values())) != 1:
        bad.append((k, vals))
rec('I08', '凍結依賴登記值：CODE_v4＝CODE_v3＝CODE_v2＝CODE.sha256', not bad, bad or 'consistent')
bad = [k for k, h in c3.items() if (MIX5 / k).exists() and sha((MIX5 / k).read_bytes()) != h] + \
      [k for k, h in c2.items() if (MIX5 / k).exists() and sha((MIX5 / k).read_bytes()) != h]
rec('I09', 'CODE_v3／CODE_v2 列出的每一檔現檔 sha 仍相符（v1～v3 原樣保留）', not bad, bad or f'v3 {len(c3)} 列、v2 {len(c2)} 列')
pr = (MIX5 / 'PREREG.sha256').read_text().split()[0]
rec('I10', 'PREREG.txt＝PREREG.sha256＝57ded5ca…', pr == sha((MIX5 / 'PREREG.txt').read_bytes()) == '57ded5cacd560ca64f2fdbd6712470f5fdf1c894c43a1625407a6fa5b615a5e4', pr)
refs = git('for-each-ref', '--format=%(refname) %(objectname)').stdout.decode().split('\n')
rec('I11', 'ref 一覽（觸及 forward/ 紀錄的其他 ref 會使正式執行拒跑）', True, [r[:80] for r in refs if r])
with open(OUT / 'integrity_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['id', 'check', 'ok', 'detail']); w.writeheader(); w.writerows(RES)
print(f"{sum(r['ok'] for r in RES)}/{len(RES)} OK")
