#!/usr/bin/env python3
"""MON-56：v5 git 新機制（D8 物件 id、D10 reflog、R13、設定檔）的攻擊與誤擋測試。
暫存 repo 一律以 Python 直接寫 git 物件（blob／tree／commit）、refs、reflog 建在 scratchpad；不執行任何寫入型 git 指令；v5 只以 /usr/bin/git 唯讀讀取。
python3 -I -B -W ignore mon56_git.py → git_results.csv（stdout 另存 git_stdout.txt）。"""
import sys, csv, os, shutil, zlib, hashlib, time, subprocess, importlib.util
from pathlib import Path

sys.pycache_prefix = '/nonexistent/mon56_no_pyc'
RS = Path('/home/user/-/research/tw_stock_selection')
FWD = RS / 'agents/mix05/forward'
OUT = Path(__file__).resolve().parent
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon56/git')
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
_s = importlib.util.spec_from_file_location('fwdv5lib', str(FWD / 'v5' / 'fwdv5lib.py')); F = importlib.util.module_from_spec(_s)
sys.modules['fwdv5lib'] = F; _s.loader.exec_module(F)
RES = []
Z40 = '0' * 40


def rec(i, what, expect, got, defect, detail):
    RES.append(dict(id=i, attack=what, expect=expect, observed=got, defect=bool(defect), detail=str(detail).replace('\n', ' ｜ ')[:1500]))
    print(f"[{'★缺陷' if defect else '通過／防住'}] {i} {what} → {got}；{str(detail)[:400]}", flush=True)


class Repo:
    def __init__(self, name):
        self.root = SCR / name
        self.gd = self.root / '.git'
        for d in ('objects', 'refs/heads', 'refs/remotes/origin', 'logs/refs/heads', 'info'):
            (self.gd / d).mkdir(parents=True, exist_ok=True)
        (self.gd / 'HEAD').write_text('ref: refs/heads/main\n')
        (self.gd / 'config').write_text('[core]\n\trepositoryformatversion = 0\n\tbare = false\n\tlogallrefupdates = true\n[gc]\n\tauto = 0\n')
        self.t = 1767000000
        self.log = []

    def obj(self, typ, data):
        h = hashlib.sha1(f'{typ} {len(data)}\0'.encode() + data).hexdigest()
        p = self.gd / 'objects' / h[:2] / h[2:]
        if not p.exists():
            p.parent.mkdir(exist_ok=True)
            p.write_bytes(zlib.compress(f'{typ} {len(data)}\0'.encode() + data))
        return h

    def tree(self, files):
        """files＝{路徑: bytes}（巢狀資料夾）。"""
        sub, ents = {}, []
        for k, v in files.items():
            if '/' in k:
                a, b = k.split('/', 1); sub.setdefault(a, {})[b] = v
            else:
                ents.append((k, '100644', self.obj('blob', v)))
        for a, fs in sub.items():
            ents.append((a, '40000', self.tree(fs)))
        ents.sort(key=lambda e: e[0] + ('/' if e[1] == '40000' else ''))
        return self.obj('tree', b''.join(f'{m} {n}'.encode() + b'\0' + bytes.fromhex(h) for n, m, h in ents))

    def commit(self, files, parents=(), msg='c', extra_hdr=b''):
        self.t += 60
        tr = self.tree(files)
        body = f'tree {tr}\n'.encode() + b''.join(f'parent {p}\n'.encode() for p in parents)
        body += f'author A <a@x> {self.t} +0000\ncommitter A <a@x> {self.t} +0000\n'.encode() + extra_hdr + f'\n{msg}\n'.encode()
        return self.obj('commit', body)

    def set_ref(self, ref, new, msg):
        p = self.gd / ref
        old = p.read_text().strip() if p.exists() else Z40
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(new + '\n')
        line = f'{old} {new} A <a@x> {self.t} +0000\t{msg}\n'
        for lg in ([self.gd / 'logs' / ref] + ([self.gd / 'logs/HEAD'] if ref == 'refs/heads/main' else [])):
            lg.parent.mkdir(parents=True, exist_ok=True)
            with open(lg, 'a') as f:
                f.write(line)

    def checkout(self, files):
        for k, v in files.items():
            p = self.root / k; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(v)

    def anchor_try(self, anchor_commit):
        try:
            a = F.GitAnchor(self.root / 'fwd', root=self.root, anchor_commit=anchor_commit)
            F.check_records(self.root / 'fwd', a)
            return 'pass', f'reflog_only={len(a.reflog_only)}'
        except F.Refused as e:
            return 'rc5', str(e)
        except Exception as e:
            return f'crash:{type(e).__name__}', str(e)


HDR = b'run_utc,row_type,decision_date,regime\n'
ROW_BEAR = b'2026-12-31T13:00:00Z,decision,2026-12-31,bear\n'
ROW_BULL = b'2026-12-31T13:00:00Z,decision,2026-12-31,bull\n'
BASE = {'fwd/README.txt': b'x\n', 'other/a.txt': b'a\n'}

# ---------------------------------------------------------------- G1：合法 amend（只改 commit 訊息／補 log，紀錄內容不變）→ 不擋
r = Repo('g1')
c0 = r.commit(BASE, msg='anchor'); r.set_ref('refs/heads/main', c0, 'commit (initial): anchor')
f1 = dict(BASE, **{'fwd/forward_tracker.csv': HDR + ROW_BEAR})
c1 = r.commit(f1, [c0], 'decision'); r.set_ref('refs/heads/main', c1, 'commit: decision')
f1b = dict(f1, **{'fwd/monthly_check_v5_log.txt': b'log\n'})
c1b = r.commit(f1b, [c0], 'decision + log'); r.set_ref('refs/heads/main', c1b, 'commit (amend): decision + log')
r.checkout(f1b)
g, m = r.anchor_try(c0)
rec('G1', '合法 amend（紀錄內容不變、補 log）後跑 v5', 'pass', g, g != 'pass', m[:300])
# ---------------------------------------------------------------- G2：amend 改了紀錄（例：12-31 列先以 v4 寫、發現 run_utc／e50 檔名寫錯，重跑後 amend）→ 永久拒跑
r = Repo('g2')
c0 = r.commit(BASE, msg='anchor'); r.set_ref('refs/heads/main', c0, 'commit (initial): anchor')
c1 = r.commit(dict(BASE, **{'fwd/forward_tracker.csv': HDR + ROW_BEAR}), [c0], 'decision'); r.set_ref('refs/heads/main', c1, 'commit: decision')
row2 = b'2026-12-31T13:30:00Z,decision,2026-12-31,bear\n'
f2 = dict(BASE, **{'fwd/forward_tracker.csv': HDR + row2})
c1b = r.commit(f2, [c0], 'decision (amend)'); r.set_ref('refs/heads/main', c1b, 'commit (amend): decision')
r.checkout(f2)
g, m = r.anchor_try(c0)
rec('G2', 'amend 改了紀錄列（環境相同、只 run_utc 不同）後跑 v5', 'rc5（設計）；問題在於無解除程序：本 repo gc.auto=0，reflog 永不自動過期',
    g, False, m[:400])
# ---------------------------------------------------------------- G3：分支倒帶改判斷 → D10 擋；再刪 reflog 中該筆（等同 git reflog delete，不需 gc）→ 繞過
r = Repo('g3')
c0 = r.commit(BASE, msg='anchor'); r.set_ref('refs/heads/main', c0, 'commit (initial): anchor')
fb = dict(BASE, **{'fwd/forward_tracker.csv': HDR + ROW_BEAR})
c1 = r.commit(fb, [c0], 'bear'); r.set_ref('refs/heads/main', c1, 'commit: bear')
r.set_ref('refs/heads/main', c0, 'reset: moving to HEAD~1')
fu = dict(BASE, **{'fwd/forward_tracker.csv': HDR + ROW_BULL})
c2 = r.commit(fu, [c0], 'bull'); r.set_ref('refs/heads/main', c2, 'commit: bull')
r.checkout(fu)
g, m = r.anchor_try(c0)
rec('G3a', '分支倒帶（reset HEAD~1）後重寫 12 月判斷 bear→bull', 'rc5（D10）', g, g != 'rc5', m[:300])
for lg in (r.gd / 'logs/HEAD', r.gd / 'logs/refs/heads/main'):
    ls_, outl, prev = lg.read_text().splitlines(True), [], Z40
    for l in ls_:                                  # git reflog delete --rewrite：刪掉 new＝c1 的項，下一項的 old 改接上一項的 new
        o_, n_ = l.split()[:2]
        if n_ == c1:
            continue
        outl.append(l.replace(o_, prev, 1)); prev = n_
    lg.write_text(''.join(outl))
g, m = r.anchor_try(c0)
rec('G3b', '同 G3a，再刪除 reflog 中指向舊 commit 的項目（git reflog delete --rewrite 的效果；物件仍在、不需 gc／expire）', '理想：rc5', g, g == 'pass', m[:300])
fs = subprocess.run(['/usr/bin/git', '--no-optional-locks', f'--git-dir={r.gd}', 'fsck', '--unreachable', '--no-reflogs', '--no-progress'], capture_output=True, text=True)
found = c1 in fs.stdout
rec('G3c', '修法驗證：唯讀 git fsck --unreachable --no-reflogs 是否列出被倒帶的舊 commit', '列出', 'listed' if found else 'not listed', not found, fs.stdout[:300])
# ---------------------------------------------------------------- G4：R13 指引的 git fetch --deepen origin（refspec 為 refs/heads/*）帶進他分支：他分支有紀錄檔名
r = Repo('g4')
c0 = r.commit(BASE, msg='anchor'); r.set_ref('refs/heads/main', c0, 'commit (initial): anchor')
c1 = r.commit(dict(BASE, **{'fwd/forward_tracker.csv': HDR + ROW_BEAR}), [c0], 'decision'); r.set_ref('refs/heads/main', c1, 'commit: decision')
r.set_ref('refs/remotes/origin/main', c1, 'fetch')
x1 = r.commit(dict(BASE, **{'fwd/picks_ledger.csv': b'a,b\n1,2\n'}), [c0], 'another session test')
r.set_ref('refs/remotes/origin/claude/other-session', x1, 'fetch: storing head')
r.checkout(dict(BASE, **{'fwd/forward_tracker.csv': HDR + ROW_BEAR}))
g, m = r.anchor_try(c0)
rec('G4', '加深 clone 時（R13 指引 git fetch --deepen=500 origin；本 repo refspec＝+refs/heads/*）一併取回他 session 分支，該分支曾提交紀錄檔名',
    'rc5（設計；操作指引應只 fetch 本分支）', g, False, m[:300])
# ---------------------------------------------------------------- G5：repo 設定檔注入（.git/config 由攻擊者寫入；R3 類）：log.showSignature＋gpg.program
r = Repo('g5')
marker = SCR / 'gpg_ran.txt'
evil = SCR / 'evilgpg.sh'
evil.write_text(f'#!/bin/sh\necho ran >> {marker}\nexit 0\n'); evil.chmod(0o755)
c0 = r.commit(BASE, msg='anchor'); r.set_ref('refs/heads/main', c0, 'commit (initial): anchor')
sig = b'gpgsig -----BEGIN PGP SIGNATURE-----\n \n AAAA\n -----END PGP SIGNATURE-----\n'
fb = dict(BASE, **{'fwd/forward_tracker.csv': HDR + ROW_BEAR})
c1 = r.commit(fb, [c0], 'decision', extra_hdr=sig); r.set_ref('refs/heads/main', c1, 'commit: decision')
r.checkout(fb)
with open(r.gd / 'config', 'a') as f:
    f.write(f'[log]\n\tshowSignature = true\n[gpg]\n\tprogram = {evil}\n')
g, m = r.anchor_try(c0)
ran = marker.exists()
rec('G5', '.git/config 加 log.showSignature＋gpg.program（指向任意程式），歷史中有帶 gpgsig 的 commit', '理想：v5 以 -c 關閉或拒絕非預期設定',
    f'{g}；任意程式被執行 {ran}', ran, m[:300])
# ---------------------------------------------------------------- G6：真實 repo 的 GitAnchor 建構時間與結果（rev-list --all --reflog 全部 commit 重算 id）
t0 = time.time()
try:
    a = F.GitAnchor(FWD)
    ok = F.check_records(FWD, a)
    rec('G6', '真實 repo：GitAnchor(forward/)＋check_records（D8 全 commit 重算、D10）', 'pass', f'pass；{time.time() - t0:.1f}s；reflog_only {len(a.reflog_only)}；紀錄檔 {len(ok)}',
        False, f'HEAD {a.head_commit[:12]} shallow {a.shallow}')
except Exception as e:
    rec('G6', '真實 repo：GitAnchor＋check_records', 'pass', type(e).__name__, True, str(e)[:400])
with open(OUT / 'git_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0])); w.writeheader(); w.writerows(RES)
print(f'完成：缺陷 {sum(r["defect"] for r in RES)}／{len(RES)}')
