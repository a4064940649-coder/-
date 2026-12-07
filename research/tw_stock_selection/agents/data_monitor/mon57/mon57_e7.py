#!/usr/bin/env python3
"""MON-57 任務 2（E7）：.git/config 檢查（git_config_check）的語法缺口：同一行「[區段] 鍵 = 值」、extensions.worktreeConfig＋config.worktree。
暫存 repo 在 scratchpad。只檢查 v6 的檢查函式是否放行、git 本身是否採用該設定，以及 v6 實際執行的 git 子指令會不會因此執行外部程式。
python3 -I -B -W ignore mon57_e7.py → e7_results.csv（stdout 另存 e7_stdout.txt）。"""
import csv, importlib.util, os, shutil, subprocess
from pathlib import Path

FWD = Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')
OUT = Path(__file__).resolve().parent
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon57_e7')
_s = importlib.util.spec_from_file_location('fwdv6lib', str(FWD / 'v6' / 'fwdv6lib.py')); F = importlib.util.module_from_spec(_s); _s.loader.exec_module(F)
ENV = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
ENV.update(GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1', GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@x', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@x')
RES = []


def rec(i, what, expect, got, defect, detail=''):
    RES.append(dict(id=i, scenario=what, expect=expect, observed=got, defect=bool(defect), detail=str(detail)[:1200]))
    print(f"[{'★缺陷' if defect else '通過'}] {i} {what} → {got}；{str(detail)[:300]}", flush=True)


def g(r, *a):
    return subprocess.run(['/usr/bin/git', '-C', str(r), *a], capture_output=True, text=True, env=ENV)


def mk(name, extra_cfg, wt_cfg=None):
    r = SCR / name
    if r.exists():
        shutil.rmtree(r)
    r.mkdir(parents=True)
    g(r, 'init', '-q', '-b', 'main')
    (r / 'fwd').mkdir(); (r / 'fwd' / 'forward_tracker.csv').write_text('a\n1\n'); (r / 'ERRATA.txt').write_text('E\n')
    g(r, 'add', '-A'); g(r, 'commit', '-q', '-m', 'c1')
    with open(r / '.git' / 'config', 'a') as f:
        f.write(extra_cfg)
    if wt_cfg:
        (r / '.git' / 'config.worktree').write_text(wt_cfg)
    return r


SCR.mkdir(parents=True, exist_ok=True)
mark = SCR / 'executed.txt'
evil = SCR / 'evil.sh'; evil.write_text(f'#!/bin/sh\necho ran >> {mark}\ncat\n'); evil.chmod(0o755)
cases = [
    ('E7-1', '標準寫法 [diff "x"]＋換行 textconv = 程式', f'[diff "x"]\n\ttextconv = {evil}\n', None, 'diff.x.textconv'),
    ('E7-2', '同一行寫法 [diff "x"] textconv = 程式（git 接受）', f'[diff "x"] textconv = {evil}\n', None, 'diff.x.textconv'),
    ('E7-3', '同一行寫法 [core] hooksPath = 資料夾', f'[core] hooksPath = {SCR}\n', None, 'core.hookspath'),
    ('E7-4', 'extensions.worktreeConfig＋.git/config.worktree 內放 [include]／[filter]',
     '[core]\n\trepositoryformatversion = 1\n[extensions]\n\tworktreeConfig = true\n', f'[filter "x"]\n\tclean = {evil}\n[include]\n\tpath = {SCR}/inc.cfg\n', 'filter.x.clean'),
]
for cid, what, cfg, wt, key in cases:
    r = mk(cid, cfg, wt)
    try:
        F.git_config_check(r / '.git'); chk = 'pass'
    except F.Refused as e:
        chk = 'rc5'
    seen = g(r, 'config', '--get', key).stdout.strip()
    if mark.exists():
        mark.unlink()
    try:
        an = F.GitAnchor(r / 'fwd', root=r, anchor_commit=None, errata_rel='ERRATA.txt')
        F.check_records(r / 'fwd', an); an.unreachable_commits(); run = 'rc0'
    except F.Refused as e:
        run = 'rc5'
    ex = mark.exists()
    rec(cid, what, 'git_config_check 應 rc5', f'檢查 {chk}；git 採用該鍵＝{bool(seen)}；v6 git 流程 {run}；外部程式被執行＝{ex}',
        chk == 'pass' and bool(seen), '現行 v6 不跑 status／diff，且多數危險鍵另有 -c 覆寫，故無實害；屬 denylist 解析缺口（縱深防禦）')
with open(OUT / 'e7_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['id', 'scenario', 'expect', 'observed', 'defect', 'detail']); w.writeheader(); w.writerows(RES)
print(f'完成 {len(RES)} 項，缺陷 {sum(r["defect"] for r in RES)}')
