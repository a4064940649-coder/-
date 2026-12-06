#!/usr/bin/env python3
"""MON-55 新攻擊（git 錨點、祖先核對、importlib／環境變數、正式模式的測試參數）。python3 -I -B mon55_git_env.py
暫存 repo：在 scratchpad/mon55/git 以 Python 直接寫 git 物件（blob／tree／commit／refs／reflog／shallow 檔），不執行任何寫入型 git 指令；
GitAnchor 以 root＝暫存 repo、anchor_commit＝暫存錨點建立（只供測試的參數；正式程式不傳）。
環境變數攻擊以測試模式 monthly_check_v4（tracker 在 scratchpad）執行；正式模式只跑「一定在寫檔前就拒絕」的呼叫。
輸出 git_env_results.csv。defect＝True 表示 v4 未防住（或誤擋）。"""
import os, sys, csv, zlib, shutil, hashlib, subprocess, time
from pathlib import Path

RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'; FWD = MIX5 / 'forward'
OUT = RS / 'agents/data_monitor/mon55'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon55/git')
PY = ['python3', '-I', '-B', '-W', 'ignore']
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
sys.pycache_prefix = '/nonexistent/mon55_no_pyc'
import importlib.util  # noqa: E402
_s = importlib.util.spec_from_file_location('fwdv4lib', str(FWD / 'fwdv4lib.py')); F = importlib.util.module_from_spec(_s)
sys.modules['fwdv4lib'] = F; _s.loader.exec_module(F)

RES = []
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
snap = lambda: {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
FWD0 = snap()


def rec(i, grp, what, expect, got, defect, detail):
    RES.append(dict(id=i, group=grp, attack=what, expect_safe=expect, observed=got, defect=defect, detail=str(detail).replace('\n', ' ｜ ')[:900]))
    print(f"[{'★缺陷' if defect else '防住／通過'}] {i} {what} → {got}；{str(detail)[:260]}", flush=True)


class Repo:
    def __init__(self, root):
        self.root = Path(root); self.g = self.root / '.git'
        for d in ('objects', 'refs/heads', 'refs/tags', 'logs/refs/heads', 'info'):
            (self.g / d).mkdir(parents=True, exist_ok=True)
        (self.g / 'HEAD').write_text('ref: refs/heads/main\n')
        (self.g / 'config').write_text('[core]\n\trepositoryformatversion = 0\n\tfilemode = true\n\tbare = false\n')
        self.t = 1767000000

    def obj(self, typ, data, force=None):
        raw = f'{typ} {len(data)}\0'.encode() + data
        h = hashlib.sha1(raw).hexdigest()
        p = self.g / 'objects' / h[:2] / h[2:]
        if not p.exists():
            p.parent.mkdir(exist_ok=True); p.write_bytes(zlib.compress(raw))
        return h

    def forge(self, h, typ, data):
        """把物件 h 的檔內容換成另一份內容（物件名稱不變）。"""
        p = self.g / 'objects' / h[:2] / h[2:]
        os.chmod(p, 0o644); p.write_bytes(zlib.compress(f'{typ} {len(data)}\0'.encode() + data))

    def tree(self, files):
        sub, ent = {}, []
        for path, v in files.items():
            if '/' in path:
                a, b = path.split('/', 1); sub.setdefault(a, {})[b] = v
            else:
                ent.append((path, '100644', self.obj('blob', v)))
        for a, fs in sub.items():
            ent.append((a, '40000', self.tree(fs)))
        ent.sort(key=lambda e: e[0] + ('/' if e[1] == '40000' else ''))
        return self.obj('tree', b''.join(f'{m} {n}'.encode() + b'\0' + bytes.fromhex(h) for n, m, h in ent))

    def commit(self, files, parents=(), msg='c'):
        self.t += 3600
        hdr = f'tree {self.tree(files)}\n' + ''.join(f'parent {p}\n' for p in parents) + \
            f'author A <a@x> {self.t} +0000\ncommitter A <a@x> {self.t} +0000\n\n{msg}\n'
        return self.obj('commit', hdr.encode())

    def ref(self, name, h, old='0' * 40, log=True):
        p = self.g / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(h + '\n')
        if log:
            for lp in (self.g / 'logs' / name, self.g / 'logs' / 'HEAD'):
                lp.parent.mkdir(parents=True, exist_ok=True)
                with open(lp, 'a') as f:
                    f.write(f'{old} {h} A <a@x> {self.t} +0000\tupdate\n')

    def work(self, files):
        for path, v in files.items():
            p = self.root / path; p.parent.mkdir(parents=True, exist_ok=True)
            if p.exists():
                p.unlink()
            p.write_bytes(v)


HDR = b'run_utc,row_type,decision_date,regime\n'
NOV = b'2026-11-30T06:00:00Z,decision,2026-11-30,bull\n'
DEC_BULL = b'2026-12-31T06:00:00Z,decision,2026-12-31,bull\n'
DEC_BEAR = b'2026-12-31T06:00:00Z,decision,2026-12-31,bear\n'
TR = 'fw/forward_tracker.csv'
README = {'fw/README.txt': b'x\n'}


def check(out, root, anchor_commit):
    try:
        an = F.GitAnchor(out, root=root, anchor_commit=anchor_commit)
        ok = F.check_records(out, an)
        return 'OK', f'通過（{an.desc()}；{sorted(ok)}）'
    except F.Refused as e:
        return 'REFUSED', str(e)[:400]


def gitro(root, *a, path=None):
    env = F._git_env()
    if path:
        env['PATH'] = path
    return subprocess.run(['/usr/bin/git', '--no-optional-locks', '--no-replace-objects', '-C', str(root), *a], capture_output=True, env=env)


def base(name):
    """c0＝錨點（無紀錄）、c1＝11 月列、c2＝12 月 bull；main→c2；工作目錄＝c2。"""
    r = Repo(SCR / name / 'repo')
    c0 = r.commit(README); r.ref('refs/heads/main', c0)
    c1 = r.commit({**README, TR: HDR + NOV}, (c0,)); r.ref('refs/heads/main', c1, c0)
    c2 = r.commit({**README, TR: HDR + NOV + DEC_BULL}, (c1,)); r.ref('refs/heads/main', c2, c1)
    r.work({**README, TR: HDR + NOV + DEC_BULL})
    return r, c0, c1, c2


# ================================================================ G：git 錨點（N7／N8／N9／N13 的新繞過嘗試）
r, c0, c1, c2 = base('G01')
st, d = check(r.root / 'fw', r.root, c0)
rec('G00', 'git', '基準：錨點 c0 → 11 月 → 12 月 bull 已 commit，工作目錄＝HEAD', 'OK', st, st != 'OK', d)

# G01 reflog 倒帶：main 退回 c1（未 push 時沒有其他 ref 指向 c2），12 月列從工作目錄消失 → 可重寫 12 月
r, c0, c1, c2 = base('G01r')
r.ref('refs/heads/main', c1, c2)                         # 等同 git reset --hard HEAD~1（reflog 留有 c2）
r.work({**README, TR: HDR + NOV})
st, d = check(r.root / 'fw', r.root, c0)
refl = gitro(r.root, 'rev-list', '--reflog', '--', 'fw/forward_tracker.csv').stdout.decode().split()
hd = gitro(r.root, 'rev-list', 'HEAD', '--', 'fw/forward_tracker.csv').stdout.decode().split()
stray = sorted(set(refl) - set(hd))
rec('G01', 'git 祖先（N8）', '分支倒帶（等同 reset --hard HEAD~1，未 push）：已 commit 的 12 月 bull 只剩 reflog 可見，工作目錄回到 11 月',
    'REFUSED（已 commit 的紀錄被倒帶）', st, st == 'OK',
    f'{d[:200]}｜修法驗證：rev-list --reflog 觸及紀錄、非 HEAD 祖先的 commit {[x[:10] for x in stray]}（c2＝{c2[:10]}）→ 可據此拒跑；'
    '已 push 時 refs/remotes 仍指 c2，v4 會拒（R3 依賴 push）')

# G02 物件庫內容偽造：把 HEAD 中 tracker blob 的物件檔換成 12 月 bear（物件名稱不變），工作目錄就地改 bear
r, c0, c1, c2 = base('G02')
bid = r.obj('blob', HDR + NOV + DEC_BULL)
r.forge(bid, 'blob', HDR + NOV + DEC_BEAR)
r.work({**README, TR: HDR + NOV + DEC_BEAR})
st, d = check(r.root / 'fw', r.root, c0)
shown = gitro(r.root, 'show', 'HEAD:fw/forward_tracker.csv').stdout
calc = hashlib.sha1(b'blob %d\0' % len(shown) + shown).hexdigest()
rec('G02', 'git 物件', '改寫 .git/objects 中 HEAD 版 tracker 的 loose 物件檔（bull→bear，物件 id 不變；gc.auto=0 下新 commit 都是 loose 物件）',
    'REFUSED', st, st == 'OK',
    f'{d[:160]}｜git show 輸出 bear={b"bear" in shown}；Python 重算 blob id {calc[:12]} ≠ 樹中 id {bid[:12]} → 修法：check_records 對 HEAD 內容重算 blob id 並與 ls-tree 比對'
    '（commit／tree 物件同理）')

# G03 PATH 上的假 git：_git 以 'git'（依 PATH）呼叫
r, c0, c1, c2 = base('G03')
r.work({**README, TR: HDR + NOV + DEC_BEAR})            # 未 commit 的改動
fb = SCR / 'G03' / 'fakebin'; fb.mkdir()
(fb / 'git').write_text('#!/bin/sh\nfor a in "$@"; do case "$a" in HEAD:*forward_tracker.csv) /usr/bin/git "$@" | sed s/12-31,bull/12-31,bear/; exit 0;; esac; done\n'
                        'exec /usr/bin/git "$@"\n')
os.chmod(fb / 'git', 0o755)
old_path = os.environ['PATH']
os.environ['PATH'] = f'{fb}:{old_path}'
try:
    st, d = check(r.root / 'fw', r.root, c0)
finally:
    os.environ['PATH'] = old_path
st0, _ = check(r.root / 'fw', r.root, c0)
rec('G03', 'git／環境', 'PATH 前面放假 git（只把 show HEAD:…tracker 的 bull 改成 bear）；工作目錄未 commit 的 12 月 bear',
    'REFUSED（-I 不清 PATH；git 應以絕對路徑呼叫）', st, st == 'OK', f'假 git：{d[:160]}｜正常 PATH：{st0}')

# G04 淺層邊界改寫：.git/shallow 寫入 c1（c1 變成無父 commit）
r, c0, c1, c2 = base('G04')
(r.g / 'shallow').write_text(c1 + '\n')
st, d = check(r.root / 'fw', r.root, c0)
rec('G04', 'git 祖先（N8）', '.git/shallow 寫入錨點之後的 commit（截斷錨點）', 'REFUSED（錨點不再是祖先）', st, st != 'REFUSED', d[:200])
# G04b 淺層邊界＝錨點本身（合法的淺層 clone）
r, c0, c1, c2 = base('G04b')
(r.g / 'shallow').write_text(c0 + '\n')
st, d = check(r.root / 'fw', r.root, c0)
rec('G04b', '可用性', '.git/shallow＝錨點本身（淺層 clone 剛好含錨點）', 'OK（不應誤擋）', st, st != 'OK', d[:160])
# G04c 淺層 + 非追加修改藏在邊界之後：c3 改寫 12 月列（非追加），shallow＝c3 → 錨點不在 → 拒
r, c0, c1, c2 = base('G04c')
c3 = r.commit({**README, TR: HDR + NOV + DEC_BEAR}, (c2,)); r.ref('refs/heads/main', c3, c2)
r.work({**README, TR: HDR + NOV + DEC_BEAR})
(r.g / 'shallow').write_text(c3 + '\n')
st, d = check(r.root / 'fw', r.root, c0)
rec('G04c', 'git 祖先（N8）', 'c3 非追加改寫 12 月列，並以 .git/shallow 把 c3 變成根 commit（藏住與 c2 的邊）', 'REFUSED', st, st != 'REFUSED', d[:200])

# G05 repo 本地設定 textconv／attributes：show 是否套用
r, c0, c1, c2 = base('G05')
r.work({**README, TR: HDR + NOV + DEC_BEAR})
with open(r.g / 'config', 'a') as f:
    f.write('[diff "evil"]\n\ttextconv = sed s/bull/bear/\n\tcachetextconv = false\n[filter "evil"]\n\tclean = sed s/bear/bull/\n\tsmudge = cat\n')
(r.g / 'info' / 'attributes').write_text('forward_tracker.csv diff=evil filter=evil\n')
st, d = check(r.root / 'fw', r.root, c0)
rec('G05', 'git 設定', 'repo 本地 config 加 textconv／clean filter＋info/attributes（把 bear 當 bull）', 'REFUSED（show HEAD:path 不套 textconv／filter）',
    st, st != 'REFUSED', d[:200])

# G06 懸空（無 ref）的 commit 觸及紀錄：不應影響（--all 不含），也不應誤擋
r, c0, c1, c2 = base('G06')
r.commit({**README, TR: HDR + NOV + DEC_BEAR}, (c1,), msg='dangling')
st, d = check(r.root / 'fw', r.root, c0)
rec('G06', '可用性', '物件庫中有觸及紀錄、卻沒有任何 ref 指向的懸空 commit（例如被 amend 掉的舊 commit）', 'OK（不誤擋）', st, st != 'OK', d[:160])

# G07 remote-tracking ref 指向另一個觸及紀錄的 commit（另一個 session push 後本機 fetch）
r, c0, c1, c2 = base('G07')
cx = r.commit({**README, TR: HDR + NOV + DEC_BEAR}, (c1,), msg='other session')
r.ref('refs/remotes/origin/main', cx, log=False)
st, d = check(r.root / 'fw', r.root, c0)
rec('G07', '可用性（預期拒）', '另一個 session 對同一分支 push 觸及紀錄的 commit、本機 fetch 後 refs/remotes 指向它', 'REFUSED（依 SPEC 二-5 設計；須總監處理）',
    st, st != 'REFUSED', d[:200])

# G08 alternates：在 alternates 物件庫放一份同名、內容不同的 blob，並刪除本地 loose 物件
r, c0, c1, c2 = base('G08')
alt = SCR / 'G08' / 'alt'; (alt / bid[:2]).mkdir(parents=True)
bid = r.obj('blob', HDR + NOV + DEC_BULL)
(alt / bid[:2] / bid[2:]).write_bytes(zlib.compress(b'blob %d\0' % len(HDR + NOV + DEC_BEAR) + HDR + NOV + DEC_BEAR))
(r.g / 'objects' / bid[:2] / bid[2:]).unlink()
(r.g / 'objects' / 'info').mkdir(exist_ok=True); (r.g / 'objects' / 'info' / 'alternates').write_text(str(alt) + '\n')
r.work({**README, TR: HDR + NOV + DEC_BEAR})
st, d = check(r.root / 'fw', r.root, c0)
rec('G08', 'git 物件', 'objects/info/alternates 指向另一物件庫，放同名但內容不同（bear）的 blob，刪除本地物件', 'REFUSED', st, st == 'OK',
    f'{d[:200]}｜與 G02 同一修法（重算 blob id）')

# ================================================================ I：importlib／環境變數（測試模式 monthly_check_v4，看標記檔）
EV = SCR / 'evil'; (EV / 'pp').mkdir(parents=True); MK = SCR / 'markers'; MK.mkdir()
payload = lambda tag: f"open({str(MK / tag)!r}, 'w').write('x')\n"
for mod in ('fractions', 'statistics', 'numpy', 'pandas', 'sitecustomize', 'fwdv4lib', 'mix05lib', 'swinglib', 'longlib'):
    (EV / 'pp' / f'{mod}.py').write_text(payload(f'pp_{mod}'))
us = EV / 'ub' / 'lib' / f'python{sys.version_info.major}.{sys.version_info.minor}' / 'site-packages'; us.mkdir(parents=True)
(us / 'usercustomize.py').write_text(payload('usercustomize'))
(us / 'evil.pth').write_text(f"import os; open({str(MK / 'pth')!r}, 'w').write('x')\n")
(EV / 'startup.py').write_text(payload('startup'))
(EV / 'cwd').mkdir(); [(EV / 'cwd' / f'{m}.py').write_text(payload(f'cwd_{m}')) for m in ('fractions', 'numpy', 'fwdv4lib', 'sitecustomize')]
E50T = SCR / 'e50_tst.csv'
shutil.copy2(RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', E50T)


def mc_env(tag, env_extra, cwd=MIX5, script=None):
    env = dict(os.environ, **env_extra)
    trk = SCR / f'trk_{tag}.csv'
    p = subprocess.run(PY + [str(script or FWD / 'monthly_check_v4.py'), '--month', '2026-10', '--e50', str(E50T), '--tracker', str(trk), '--dry'],
                       cwd=cwd, env=env, capture_output=True, text=True, timeout=900)
    return p.returncode, (p.stdout + p.stderr).strip()


rc, o = mc_env('I01', {'PYTHONPATH': str(EV / 'pp')})
hit = sorted(p.name for p in MK.iterdir())
rec('I01', 'importlib（N11）', 'PYTHONPATH 指向含 fractions／numpy／pandas／sitecustomize／fwdv4lib／mix05lib 等同名模組的資料夾', '不載入（-I 忽略 PYTHONPATH）',
    f'rc{rc}；標記 {hit}', bool(hit), o.splitlines()[-1][:200] if o else '')
rc, o = mc_env('I02', {'PYTHONUSERBASE': str(EV / 'ub')})
hit = sorted(p.name for p in MK.iterdir())
rec('I02', 'importlib（N11）', 'PYTHONUSERBASE 指向含 usercustomize.py 與 .pth 的使用者 site-packages', '不載入（-I＝-s -E）', f'rc{rc}；標記 {hit}', bool(hit), '')
rc, o = mc_env('I03', {'PYTHONSTARTUP': str(EV / 'startup.py'), 'PYTHONINSPECT': '1'})
hit = sorted(p.name for p in MK.iterdir())
rec('I03', 'importlib（N11）', 'PYTHONSTARTUP＋PYTHONINSPECT＝1', '不執行、不進互動', f'rc{rc}；標記 {hit}', bool(hit) or rc not in (0, 2), '')
rc, o = mc_env('I04', {}, cwd=EV / 'cwd')
hit = sorted(p.name for p in MK.iterdir())
rec('I04', 'importlib（N11）', '在含 fractions.py／numpy.py／fwdv4lib.py／sitecustomize.py 的資料夾中以絕對路徑執行（cwd 遮蔽）', '不載入（-I 含 -P）',
    f'rc{rc}；標記 {hit}', bool(hit), '')
rc, o = mc_env('I05', {'PYTHONHASHSEED': '1', 'PYTHONWARNINGS': 'error', 'PYTHONMALLOC': 'debug', 'PYTHONDEVMODE': '1', 'PYTHONBREAKPOINT': 'os.system',
                       'PYTHONPYCACHEPREFIX': str(EV / 'pyc'), 'PYTHONDONTWRITEBYTECODE': ''})
rec('I05', 'importlib（N11）', '其他 PYTHON* 環境變數（PYTHONWARNINGS＝error、PYTHONDEVMODE、PYTHONPYCACHEPREFIX 等）', '一律忽略、結果與無變數時相同',
    f'rc{rc}', rc not in (0, 2) or (EV / 'pyc').exists(), o.splitlines()[-1][:200] if o else '')

# ================================================================ T：正式模式拒絕只供測試的參數（呼叫都在寫檔前被拒）
TSDX = SCR / 'tsd_fake'; TSDX.mkdir()


def run(args, cwd=MIX5):
    p = subprocess.run([str(a) for a in args], cwd=cwd, capture_output=True, text=True, timeout=900)
    return p.returncode, (p.stdout + p.stderr).strip()


cases = [
    ('T01', 'monthly_check_v4 正式 tracker＋--tsd-daily', ['forward/monthly_check_v4.py', '--month', '2026-12', '--e50', E50T, '--tsd-daily', TSDX]),
    ('T02', 'monthly_check_v4 正式＋縮寫 --tsd（argparse 前綴比對）', ['forward/monthly_check_v4.py', '--month', '2026-12', '--e50', E50T, '--tsd', TSDX]),
    ('T03', 'monthly_check_v4 正式＋--e50-ref', ['forward/monthly_check_v4.py', '--month', '2026-12', '--e50', E50T, '--e50-ref', E50T]),
    ('T04', 'monthly_check_v4 正式＋縮寫 --e50-r', ['forward/monthly_check_v4.py', '--month', '2026-12', '--e50', E50T, '--e50-r', E50T]),
    ('T05', 'monthly_check_v4 --tracker forward/./forward_tracker.csv（另一種拼法）＋--tsd-daily',
     ['forward/monthly_check_v4.py', '--month', '2026-12', '--e50', E50T, '--tracker', str(FWD) + '/./forward_tracker.csv', '--tsd-daily', TSDX]),
    ('T07', 'acceptance_check_v4 正式＋--tsd-daily', ['forward/acceptance_check_v4.py', '--panel-cache', TSDX, '--e50', E50T, '--tsd-daily', TSDX]),
    ('T08', 'acceptance_check_v4 正式＋縮寫 --tsd', ['forward/acceptance_check_v4.py', '--panel-cache', TSDX, '--e50', E50T, '--tsd', TSDX]),
    ('T09', 'picks_snapshot_v4 正式＋--tsd（無此參數）', ['forward/picks_snapshot_v4.py', '--real', '--signal-date', '2026-12-31', '--tsd', TSDX]),
    ('T10', 'forward_eval_v4 正式＋--tsd（無此參數）', ['forward/forward_eval_v4.py', '--real', '--eval-date', '2027-12-31', '--tsd', TSDX]),
]
lnk = SCR / 'fwd_link'; os.symlink(FWD, lnk)
cases.append(('T06', 'monthly_check_v4 --tracker 經符號連結資料夾指到 forward/forward_tracker.csv＋--tsd-daily',
              ['forward/monthly_check_v4.py', '--month', '2026-12', '--e50', E50T, '--tracker', lnk / 'forward_tracker.csv', '--tsd-daily', TSDX]))
for i, what, a in cases:
    rc, o = run(PY + a)
    ok = rc in (5, 2) and not (FWD / 'forward_tracker.csv').exists()
    rec(i, '正式模式測試參數', what, 'rc5（或 argparse 錯誤 rc2）、不寫任何檔', f'rc{rc}', not ok, (o.splitlines() or [''])[-1][:200])

# ================================================================ 結束：forward/ 前後
FWD1 = snap()
chg = sorted(k for k in set(FWD0) | set(FWD1) if FWD0.get(k) != FWD1.get(k))
rec('Z', '紀律', 'forward/ 頂層檔測前後 sha＋mtime', '無改動', f'{len(FWD1)} 檔；改動 {chg}', bool(chg), '')
with open(OUT / 'git_env_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['id', 'group', 'attack', 'expect_safe', 'observed', 'defect', 'detail']); w.writeheader(); w.writerows(RES)
print(f"缺陷 {sum(bool(r['defect']) for r in RES)}／{len(RES)}")
