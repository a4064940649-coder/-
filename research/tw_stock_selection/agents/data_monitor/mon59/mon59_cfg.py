#!/usr/bin/env python3
"""MON-59 任務 2（F4）：.git/config denylist 解析的對抗測試（不用 test_v7 腳本）。
每個案例在 scratchpad 暫存 repo 寫入 .git/config，同時以 (a) fwdv7lib.git_config_check、(b) git 本身（git config --list --includes）判讀，
比較「git 會採用的危險鍵」與「v7 是否拒跑」。python3 -I -B mon59_cfg.py → cfg_results.csv（stdout 另存 cfg_stdout.txt）。"""
import csv, importlib.util, os, shutil, subprocess
from pathlib import Path

FWD = Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')
OUT = Path(__file__).resolve().parent
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon59_cfg')
_s = importlib.util.spec_from_file_location('fwdv7lib', str(FWD / 'v7' / 'fwdv7lib.py')); F = importlib.util.module_from_spec(_s); _s.loader.exec_module(F)
ENV = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
ENV.update(GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
RES = []
BASE = '[core]\n\trepositoryformatversion = 0\n\tfilemode = true\n\tbare = false\n\tlogallrefupdates = true\n[gc]\n\tauto = 0\n'
EVIL = SCR / 'evil.cfg'
DANGER = ('core.hookspath', 'core.fsmonitor', 'diff.x.textconv', 'core.pager', 'core.sshcommand', 'include.path', 'includeif.gitdir:/.path', 'alias.st',
          'filter.x.smudge', 'core.alternaterefscommand', 'extensions.worktreeconfig')

if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
EVIL.write_text('[core]\n\thooksPath = /tmp/evilhooks\n[diff "x"]\n\ttextconv = /tmp/evil.sh\n', encoding='utf-8')
CASES = [
    ('C01', '基準：真實 repo 的 .git/config 形式', BASE + '[remote "origin"]\n\turl = x\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n'),
    ('C02', '同行寫法 [core] hooksPath（MON-57 F4）', BASE + '[core] hooksPath = /tmp/evilhooks\n'),
    ('C03', '[include] path（同行）', BASE + f'[include] path = {EVIL}\n'),
    ('C04', 'UTF-8 BOM 開頭的 [include]（git 會略過檔首 BOM）', '﻿' + f'[include]\n\tpath = {EVIL}\n' + BASE),
    ('C05', 'CRLF 換行的 [includeIf]', (f'[includeIf "gitdir:/"]\r\n\tpath = {EVIL}\r\n' + BASE).replace('\n', '\r\n').replace('\r\r', '\r')),
    ('C06', '值的反斜線續行把 [alias] 包進值（git 視為值；v7 若視為區段 → 誤擋）', BASE + '[core]\n\tdummy = a \\\n[alias]\n'),
    ('C07', '子區段名含 ] 與 # 的 [diff "a]#"] textconv', BASE + '[diff "a]#"] textconv = /tmp/evil.sh\n'),
    ('C08', '舊式子區段 [diff.x] textconv', BASE + '[diff.x]\n\ttextconv = /tmp/evil.sh\n'),
    ('C09', '無值布林鍵 [core] fsmonitor（＝true）', BASE + '[core]\n\tfsmonitor\n'),
    ('C10', 'extensions.worktreeConfig = 1', BASE + '[extensions]\n\tworktreeConfig = 1\n'),
    ('C11', '[filter "lfs"]（若日後啟用 git-lfs → 誤擋？）', BASE + '[filter "lfs"]\n\tclean = git-lfs clean -- %f\n\tsmudge = git-lfs smudge -- %f\n\trequired = true\n'),
    ('C12', '鍵名大小寫 HooksPATH', BASE + '[CORE]\n\tHooksPATH = /tmp/evilhooks\n'),
    ('C13', '區段標頭前有 Tab', BASE + f'\t[include]\n\tpath = {EVIL}\n'),
    ('C14', 'remote.origin.uploadpack／receivepack（只在 fetch／push 執行）', BASE + '[remote "origin"]\n\turl = x\n\tuploadpack = /tmp/evil.sh\n'),
    ('C15', '[core] 同行接 ; 註解後的鍵（git 視為註解）', BASE + '[core] ; hooksPath = /tmp/evilhooks\n'),
]
for cid, what, text in CASES:
    r = SCR / cid
    subprocess.run(['/usr/bin/git', 'init', '-q', str(r)], env=ENV, check=True)
    (r / '.git' / 'config').write_bytes(text.encode('utf-8'))
    try:
        keys = F.git_config_check(r / '.git'); v7 = 'pass'
    except F.Refused as e:
        v7 = 'rc5'; keys = str(e)[:200]
    p = subprocess.run(['/usr/bin/git', '-C', str(r), 'config', '--includes', '--list'], capture_output=True, text=True, env=ENV)
    gitkeys = [ln.split('=', 1)[0].lower() for ln in p.stdout.splitlines()] if p.returncode == 0 else [f'(git 拒讀：{p.stderr.strip()[:80]})']
    danger = sorted({k for k in gitkeys if k in DANGER or k.endswith(('.textconv', '.smudge', '.clean', '.command')) or k.startswith(('alias.', 'include'))})
    if v7 == 'pass' and danger:
        verdict = 'Y'
    elif v7 == 'rc5' and not danger and p.returncode == 0 and cid != 'C11':
        verdict = '誤擋'
    else:
        verdict = ''
    RES.append(dict(id=cid, scenario=what, v7=v7, git_danger=';'.join(danger) or '(none)', defect=verdict, detail=str(keys)[:300]))
    print(f"[{'★' + verdict if verdict else '通過'}] {cid} {what} → v7 {v7}；git 採用的危險鍵 {danger or '無'}", flush=True)
with open(OUT / 'cfg_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['id', 'scenario', 'v7', 'git_danger', 'defect', 'detail']); w.writeheader(); w.writerows(RES)
shutil.rmtree(SCR)
print(f'完成 {len(RES)} 項')
