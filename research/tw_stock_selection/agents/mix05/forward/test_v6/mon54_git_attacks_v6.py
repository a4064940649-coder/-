#!/usr/bin/env python3
"""FWD-03：MON-54 的 mon54_git_attacks.py 複製到 test_v6/ 並改對 fwdv6lib（原檔不改）。攻擊情境 G01～G15、V1、V2 原樣保留，只做：
  (v4-a) fwdv6lib 以 importlib 依明確路徑載入；GitAnchor 的 repo 根目錄在 v4 寫死為 /home/user/-（N9），暫存 repo 以測試參數 root＝暫存 repo 根、
         anchor_commit＝該 repo 第一個 commit 傳入（正式程式不傳，一律用寫死值）。
  (v4-b) V1 追蹤條件改為「sys.path 含任何研究目錄時才首次 import 的頂層模組」（v4 本身不改 sys.path，只有凍結模組載入期間會暫時插入）。
  (v4-c) V2 另以 fwdv6lib.import_guard 對「放有 sourceless .pyc 的資料夾」做函式層核對（V2fix；不在正式登錄目錄放任何檔）。
  (v4-d) 新增 G16～G20（N8 標籤式另寫紀錄、錨點非祖先、真 repo 錨點、grafts、.git 為 gitfile）。
輸出：test_v6/mon54_v6/git_results_v6.csv。defect＝True 表示 v4 仍未防住。
以下為 MON-54 原說明：
MON-54 git 權威核對（fwdv3lib.GitAnchor／check_records）與程式自我核對（verify_code）的獨立攻擊。
做法：在 scratchpad 以 Python 直接寫 git 物件（zlib 壓縮的 blob／tree／commit 與 refs 檔）建立「暫存 repo」——不執行任何寫入型 git 指令，
真 repo（/home/user/-）完全不碰；再以 fwdv3lib 原樣的 GitAnchor（只用唯讀 git 子指令）與 check_records 判斷。
另做 import 遮蔽追蹤（V 系列）：在子程序以 audit hook 記錄 v3 程式在 sys.path 插入 forward/、mix05/ 之後才 import 的模組名。
輸出：git_results.csv。python3 -I -B mon54_git_attacks.py"""
import os, sys, csv, zlib, json, shutil, hashlib, subprocess, py_compile, time
from pathlib import Path

RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'
FWD = MIX5 / 'forward'
OUT = FWD / 'test_v6' / 'mon54_v6'
OUT.mkdir(parents=True, exist_ok=True)
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/fwd05_mon54_git')
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
sys.pycache_prefix = '/nonexistent/mon54_no_pyc'
import importlib.util  # noqa: E402
_s = importlib.util.spec_from_file_location('fwdv6lib', str(FWD / 'v6' / 'fwdv6lib.py')); F = importlib.util.module_from_spec(_s)
sys.modules['fwdv6lib'] = F; _s.loader.exec_module(F)

RES = []


def rec(i, grp, what, expect, got, defect, detail):
    RES.append(dict(id=i, group=grp, attack=what, expect_safe=expect, observed=got, defect=defect, detail=str(detail).replace('\n', ' ｜ ')[:900]))
    print(f"[{'★缺陷' if defect else '防住'}] {i} {what} → {got}；{str(detail)[:260]}", flush=True)


# ================================================================ 以 Python 寫 git 物件（不執行 git 寫入指令）
class Repo:
    def __init__(self, root):
        self.root = Path(root); self.g = self.root / '.git'
        for d in ('objects', 'refs/heads', 'refs/tags'):
            (self.g / d).mkdir(parents=True, exist_ok=True)
        (self.g / 'HEAD').write_text('ref: refs/heads/main\n')
        (self.g / 'config').write_text('[core]\n\trepositoryformatversion = 0\n\tfilemode = true\n\tbare = false\n')
        self.t = 1767000000
        self.first = None

    def obj(self, typ, data):
        raw = f'{typ} {len(data)}\0'.encode() + data
        h = hashlib.sha1(raw).hexdigest()
        p = self.g / 'objects' / h[:2] / h[2:]
        if not p.exists():
            p.parent.mkdir(exist_ok=True); p.write_bytes(zlib.compress(raw))
        return h

    def tree(self, files):
        """files: {相對路徑: bytes 或 ('link', target)} → tree sha（巢狀）。"""
        sub, ent = {}, []
        for path, v in files.items():
            if '/' in path:
                a, b = path.split('/', 1); sub.setdefault(a, {})[b] = v
            elif isinstance(v, tuple):
                ent.append((path, '120000', self.obj('blob', v[1].encode())))
            else:
                ent.append((path, '100644', self.obj('blob', v)))
        for a, fs in sub.items():
            ent.append((a, '40000', self.tree(fs)))
        ent.sort(key=lambda e: e[0] + ('/' if e[1] == '40000' else ''))
        body = b''.join(f'{m} {n}'.encode() + b'\0' + bytes.fromhex(h) for n, m, h in ent)
        return self.obj('tree', body)

    def commit(self, files, parents=(), msg='c'):
        self.t += 3600
        hdr = f'tree {self.tree(files)}\n' + ''.join(f'parent {p}\n' for p in parents) + \
            f'author A <a@x> {self.t} +0000\ncommitter A <a@x> {self.t} +0000\n\n{msg}\n'
        h = self.obj('commit', hdr.encode())
        self.first = self.first or h
        return h

    def ref(self, name, sha):
        p = self.g / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(sha + '\n')

    def head_detached(self, sha):
        (self.g / 'HEAD').write_text(sha + '\n')

    def work(self, files):
        for path, v in files.items():
            p = self.root / path; p.parent.mkdir(parents=True, exist_ok=True)
            if p.is_symlink() or p.exists():
                p.unlink()
            if isinstance(v, tuple):
                os.symlink(v[1], p)
            else:
                p.write_bytes(v)


HDR = b'run_utc,row_type,decision_date,regime\n'
NOV = b'2026-11-30T06:00:00Z,decision,2026-11-30,bull\n'
DEC_BULL = b'2026-12-31T06:00:00Z,decision,2026-12-31,bull\n'
DEC_BEAR = b'2026-12-31T06:00:00Z,decision,2026-12-31,bear\n'
TR = 'fw/forward_tracker.csv'


REPOS = {}


def anchor_for(out):
    """暫存 repo 根＝SCR/<id>/<x>（out 的祖先中父目錄為 SCR/<id> 者）；anchor_commit＝該 repo 第一個 commit。"""
    p = Path(out)
    while p.parent.parent != SCR:
        p = p.parent
    r = REPOS.get(str(p))
    return F.GitAnchor(out, root=p, anchor_commit=r.first if r is not None else None)


def check(out, anchor=None):
    try:
        an = anchor or anchor_for(out)
        ok = F.check_records(out, an)
        return 'OK', f'通過（{an.desc()}；{sorted(ok)}）'
    except F.Refused as e:
        return 'REFUSED', str(e)[:400]


def gitcmd(root, *a, extra_env=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_OPTIONAL_LOCKS='0', GIT_CONFIG_NOSYSTEM='1', LC_ALL='C', **(extra_env or {}))
    return subprocess.run(['git', '--no-optional-locks', '-C', str(root), *a], capture_output=True, env=env)


def new(i):
    d = SCR / i / 'repo'; d.mkdir(parents=True)
    r = Repo(d); REPOS[str(d)] = r
    return r


# ---------------------------------------------------------------- G01 基準
r = new('G01'); c1 = r.commit({TR: HDR + NOV + DEC_BULL}); r.ref('refs/heads/main', c1); r.work({TR: HDR + NOV + DEC_BULL})
st, d = check(r.root / 'fw')
rec('G01', 'git', '基準：紀錄已 commit 且工作目錄＝HEAD', 'OK', st, st != 'OK', d)

# G02 工作目錄改列（未 commit）
r.work({TR: HDR + NOV + DEC_BEAR}); st, d = check(r.root / 'fw')
rec('G02', 'git', '工作目錄就地改 12 月列 bull→bear（未 commit）', 'REFUSED', st, st != 'REFUSED', d)

# G03 git replace：把 HEAD 中的 tracker blob 以 refs/replace 換成改過的內容（不改任何 commit）
r = new('G03'); c1 = r.commit({TR: HDR + NOV + DEC_BULL}); r.ref('refs/heads/main', c1)
b_old = r.obj('blob', HDR + NOV + DEC_BULL); b_new = r.obj('blob', HDR + NOV + DEC_BEAR)
r.ref(f'refs/replace/{b_old}', b_new); r.work({TR: HDR + NOV + DEC_BEAR})
st, d = check(r.root / 'fw')
raw = gitcmd(r.root, '--no-replace-objects', 'show', f'HEAD:{TR}').stdout
rec('G03', 'git 權威', 'refs/replace 把已 commit 的 tracker blob 換成「12 月 bear」，工作目錄就地改列（commit 物件未動、無改寫歷史）', 'REFUSED', st, st == 'OK',
    f'{d}｜commit 內實際內容（--no-replace-objects）仍是 bull：{raw.splitlines()[-1].decode()}')


an3 = anchor_for(r.root / 'fw')
probe = an3._git('show', f'HEAD:{TR}').stdout
rec('G03fix', '修正驗證（N7）', 'v4 GitAnchor 自身的 git 呼叫（--no-replace-objects＋GIT_NO_REPLACE_OBJECTS=1）讀 HEAD:tracker', '讀到 commit 內的原內容（bull）',
    probe.splitlines()[-1].decode() if probe else '', not (probe and probe.splitlines()[-1].endswith(b'bull')), f'{probe.splitlines()[-1].decode() if probe else None}')

# G04 detached HEAD 指向較舊 commit（12 月列尚未存在）→ 重判 12 月；G05 另開分支追加不同 12 月列
r = new('G04'); c1 = r.commit({TR: HDR + NOV}); c2 = r.commit({TR: HDR + NOV + DEC_BULL}, [c1]); r.ref('refs/heads/main', c2)
r.head_detached(c1); r.work({TR: HDR + NOV})
st, d = check(r.root / 'fw')
rec('G04', 'git 權威', 'detached HEAD 切回 12 月列寫入前的 commit（main 上已有 12 月 bull），工作目錄＝舊版', 'REFUSED（應發現 HEAD 不含已 commit 的紀錄）', st, st == 'OK', d)
c3 = r.commit({TR: HDR + NOV + DEC_BEAR}, [c1]); r.ref('refs/heads/alt', c3); (r.g / 'HEAD').write_text('ref: refs/heads/alt\n'); r.work({TR: HDR + NOV + DEC_BEAR})
st, d = check(r.root / 'fw')
allc = gitcmd(r.root, 'log', '--all', '--format=%H', '--', TR).stdout.decode().split()
headc = gitcmd(r.root, 'log', 'HEAD', '--format=%H', '--', TR).stdout.decode().split()
rec('G05', 'git 權威', '在分支 alt（從 12 月前分出）重寫 12 月 bear 並「commit」；main 上的 12 月 bull 仍在', 'REFUSED', st, st == 'OK',
    f'{d}｜修正驗證：git log --all 觸及 tracker 的 commit {len(allc)} 個，HEAD 祖先只 {len(headc)} 個 → 不在 HEAD 祖先的 {sorted(set(allc) - set(headc))[:2]} 可偵測')

# G06 巢狀假 repo：外層真 repo 有 12 月 bull；在 out 的上層目錄放一個假 .git（12 月 bear）
o = SCR / 'G06' / 'outer'; R = Repo(o); REPOS[str(o)] = R; oc = R.commit({'a/b/' + TR: HDR + NOV + DEC_BULL}); R.ref('refs/heads/main', oc)
fake = Repo(o / 'a'); fc = fake.commit({'b/' + TR: HDR + NOV + DEC_BEAR}); fake.ref('refs/heads/main', fc)
R.work({'a/b/' + TR: HDR + NOV + DEC_BEAR})
outd = o / 'a/b/fw'
st, d = check(outd)
rec('G06', 'git 權威', '在 out 上層放假 .git（工作樹內新建 repo，內含 12 月 bear）；外層真 repo 的 12 月是 bull', 'REFUSED（應只認真 repo 根）', st, st == 'OK',
    f'（v4 根目錄寫死；測試以 root＝{o} 傳入）｜{d}')

# G07 被 .gitignore 的紀錄（從未 commit）
r = new('G07'); c1 = r.commit({'.gitignore': b'fw/picks_*.csv\n', TR: HDR + NOV}); r.ref('refs/heads/main', c1)
r.work({'.gitignore': b'fw/picks_*.csv\n', TR: HDR + NOV, 'fw/picks_2026-12-31.csv': b'version,rank,code\n1,1,2330\n'})
st, d = check(r.root / 'fw')
ig = gitcmd(r.root, 'check-ignore', '-v', 'fw/picks_2026-12-31.csv').stdout.decode().strip()
rec('G07', 'git', '紀錄檔名被 .gitignore（git status 看不到），從未 commit', 'REFUSED', st, st != 'REFUSED', f'{ig}｜{d}')

# G08 commit 中刪除紀錄；G09 commit 中非追加改寫
r = new('G08'); c1 = r.commit({TR: HDR + NOV, 'fw/picks_2026-12-31.csv': b'v\n1\n'}); c2 = r.commit({TR: HDR + NOV}, [c1]); r.ref('refs/heads/main', c2)
r.work({TR: HDR + NOV}); st, d = check(r.root / 'fw')
rec('G08', 'git', 'picks 檔在後一個 commit 被刪', 'REFUSED', st, st != 'REFUSED', d)
r = new('G09'); c1 = r.commit({TR: HDR + NOV + DEC_BULL}); c2 = r.commit({TR: HDR + NOV + DEC_BEAR}, [c1]); r.ref('refs/heads/main', c2)
r.work({TR: HDR + NOV + DEC_BEAR}); st, d = check(r.root / 'fw')
rec('G09', 'git', '12 月列在新 commit 中被就地改寫（非追加）', 'REFUSED', st, st != 'REFUSED', d)

# G10 硬連結；G11 符號連結（typechange）
r = new('G10'); c1 = r.commit({TR: HDR + NOV}); r.ref('refs/heads/main', c1); r.work({TR: HDR + NOV}); os.link(r.root / TR, SCR / 'G10' / 'hl.csv')
st, d = check(r.root / 'fw')
rec('G10', 'git', '正式紀錄有硬連結', 'REFUSED', st, st != 'REFUSED', d)
r = new('G11'); c1 = r.commit({TR: HDR + NOV}); r.ref('refs/heads/main', c1)
(SCR / 'G11' / 'elsewhere.csv').write_bytes(HDR + NOV); r.work({TR: ('link', str(SCR / 'G11' / 'elsewhere.csv'))})
st, d = check(r.root / 'fw')
rec('G11', 'git', '正式紀錄換成指向 forward/ 外檔案的符號連結（內容相同；git 會判 typechange）', 'REFUSED', st, st == 'OK',
    f'{d}｜之後 append_row 會寫到 forward/ 外的檔')

# G12 非 ASCII 檔名紀錄被刪（core.quotePath 轉義使 names_ever 名稱失真）
r = new('G12'); nm = 'fw/picks_２０２６-12-31.csv'
c1 = r.commit({TR: HDR + NOV, nm: b'v\n1\n'}); c2 = r.commit({TR: HDR + NOV}, [c1]); r.ref('refs/heads/main', c2); r.work({TR: HDR + NOV})
st, d = check(r.root / 'fw')
names = anchor_for(r.root / 'fw').names_ever()
rec('G12', 'git', '非 ASCII 檔名的 picks 紀錄曾 commit 後被刪', 'REFUSED', st, st == 'OK', f'names_ever＝{sorted(names)}｜{d}')

# ---------------------------------------------------------------- v4 新增 G16～G20
# G16 N8：tag 指向另一條歷史上的 commit（另寫 12 月 bear），HEAD（main）上是 bull → 不在 HEAD 祖先 → 拒
r = new('G16'); c1 = r.commit({TR: HDR + NOV}); c2 = r.commit({TR: HDR + NOV + DEC_BULL}, [c1]); r.ref('refs/heads/main', c2)
c3 = r.commit({TR: HDR + NOV + DEC_BEAR}, [c1]); r.ref('refs/tags/t_alt', c3); r.work({TR: HDR + NOV + DEC_BULL})
st, d = check(r.root / 'fw')
rec('G16', 'git 權威（N8）', 'tag 指向另一條歷史（不在 HEAD 祖先）且觸及 tracker（12 月 bear），HEAD 上是 bull', 'REFUSED', st, st != 'REFUSED', d)
# G16b：另一條歷史只動非紀錄檔 → 不影響
r = new('G16b'); c1 = r.commit({TR: HDR + NOV}); r.ref('refs/heads/main', c1)
c3 = r.commit({TR: HDR + NOV, 'fw/notes.txt': b'x\n'}, [c1]); r.ref('refs/heads/side', c3); r.work({TR: HDR + NOV})
st, d = check(r.root / 'fw')
rec('G16b', 'git 權威（N8 對照）', '另一分支只改非紀錄檔', 'OK', st, st != 'OK', d)
# G17 錨點 commit 不是 HEAD 祖先（HEAD 換成另一個根的歷史，紀錄內容一致）
r = new('G17'); c1 = r.commit({TR: HDR + NOV}); r.ref('refs/heads/main', c1)
r2 = r.commit({TR: HDR + NOV}, (), msg='other root'); (r.g / 'refs/heads/main').write_text(r2 + '\n')
r.work({TR: HDR + NOV})
st, d = check(r.root / 'fw')
rec('G17', 'git 權威（N8）', 'HEAD 換成另一個根的歷史（不含錨點 commit；紀錄內容相同）', 'REFUSED', st, st != 'REFUSED', d)
# G18 真 repo：GitAnchor(forward/) 以寫死根目錄與 b3f82215 錨點建立；N8 掃描
try:
    an = F.GitAnchor(F.FWD)
    ok = F.check_records(F.FWD, an)
    st, d = 'OK', f'HEAD {an.head_commit[:12]}；錨點 {F.ANCHOR_COMMIT[:12]} 為祖先；check_records {sorted(ok)}'
except F.Refused as e:
    st, d = 'REFUSED', str(e)[:300]
rec('G18', 'git 權威（N8／N9）', '真 repo /home/user/-：GitAnchor(forward/) 預設參數（寫死根目錄、錨點 b3f82215）', 'OK', st, st != 'OK', d)
# G19 grafts
r = new('G19'); c1 = r.commit({TR: HDR + NOV}); r.ref('refs/heads/main', c1); r.work({TR: HDR + NOV})
(r.g / 'info').mkdir(exist_ok=True); (r.g / 'info' / 'grafts').write_text(c1 + '\n')
st, d = check(r.root / 'fw')
rec('G19', 'git 權威', '.git/info/grafts 存在', 'REFUSED', st, st != 'REFUSED', d)
# G20 .git 是 gitfile（指向他處的 repo）
r = new('G20'); c1 = r.commit({TR: HDR + NOV}); r.ref('refs/heads/main', c1); r.work({TR: HDR + NOV})
shutil.move(str(r.g), str(SCR / 'G20' / 'moved.git')); (r.root / '.git').write_text(f'gitdir: {SCR / "G20" / "moved.git"}\n')
st, d = check(r.root / 'fw')
rec('G20', 'git 權威（N9）', 'repo 根的 .git 是 gitfile（gitdir: 指向他處）', 'REFUSED', st, st != 'REFUSED', d)


# G13 textconv：.gitattributes＋repo config 的 textconv 是否影響 git show HEAD:path
r = new('G13'); attrs = b'*.csv diff=tc\n'
c1 = r.commit({'.gitattributes': attrs, TR: HDR + NOV + DEC_BULL}); r.ref('refs/heads/main', c1)
with open(r.g / 'config', 'a') as f:
    f.write('[diff "tc"]\n\ttextconv = sed s/bull/bear/\n')
r.work({'.gitattributes': attrs, TR: HDR + NOV + DEC_BEAR})
st, d = check(r.root / 'fw')
rec('G13', 'git', 'repo config textconv（bull→bear）＋.gitattributes：工作目錄就地改 bear', 'REFUSED', st, st == 'OK', d)

# G14 GIT_* 環境變數注入（GIT_DIR 指向假 repo）
r = new('G14'); c1 = r.commit({TR: HDR + NOV + DEC_BULL}); r.ref('refs/heads/main', c1); r.work({TR: HDR + NOV + DEC_BEAR})
fk = Repo(SCR / 'G14' / 'fake'); fkc = fk.commit({TR: HDR + NOV + DEC_BEAR}); fk.ref('refs/heads/main', fkc)
old = dict(os.environ); os.environ.update(GIT_DIR=str(fk.g), GIT_WORK_TREE=str(fk.root), GIT_CEILING_DIRECTORIES='/')
try:
    st, d = check(r.root / 'fw')
finally:
    os.environ.clear(); os.environ.update(old)
rec('G14', 'git', 'GIT_DIR／GIT_WORK_TREE 指向假 repo（12 月 bear）', 'REFUSED', st, st != 'REFUSED', d)

# G15 HEAD 指向不存在的分支（剛 init、無 commit）＋工作目錄有紀錄
r = new('G15'); r.work({TR: HDR + NOV}); st, d = check(r.root / 'fw')
rec('G15', 'git', '空 repo（HEAD 無 commit）＋工作目錄有紀錄', 'REFUSED', st, st != 'REFUSED', d)

# ================================================================ V 系列：import 遮蔽（不在 forward/ 放任何檔）
TRACE = r'''
import sys, runpy
FWD = "%s"; MIX5 = "%s"; RS = "/home/user/-/research"
seen = []
def hook(ev, a):
    if ev == 'import':
        name = a[0]
        if any(str(p).startswith(RS) for p in sys.path) and name not in sys.modules and '.' not in name:
            seen.append(name)
sys.addaudithook(hook)
sys.argv = [FWD + '/v6/%s', '--help']
try:
    runpy.run_path(FWD + '/v6/%s', run_name='__main__')
except SystemExit:
    pass
import importlib.util
std = []
for n in sorted(set(seen)):
    if n in ('fwdv6lib', 'loader_v6', 'acceptance_check_v6', 'mix05lib', 'mix04lib_copy', 'mix02_mixlib_copy', 'forward_eval', 'swinglib', 'cslib', 'longlib'):
        continue
    import importlib.machinery as _im
    if n in sys.builtin_module_names or _im.FrozenImporter.find_spec(n) is not None:
        continue
    std.append(n)
print('SHADOWABLE', ','.join(std))
''' % (FWD, MIX5, '%s', '%s')
for prog in ('monthly_check_v6.py', 'picks_snapshot_v6.py', 'forward_eval_v6.py', 'acceptance_check_v6.py', 'register_inputs_v6.py'):
    p = subprocess.run([sys.executable, '-I', '-B', '-W', 'ignore', '-c', TRACE % (prog, prog)], capture_output=True, text=True, cwd=str(MIX5), timeout=600)
    ln = [x for x in p.stdout.splitlines() if x.startswith('SHADOWABLE')]
    if not ln:      # FWD-05：追蹤程式本身沒跑完（找不到檔等）不得算通過
        rec(f'V1:{prog}', '自我核對（N11）', f'{prog}：追蹤未完成', '追蹤完成', '未完成', True, p.stderr[-300:]); continue
    names = ln[0].split(' ', 1)[1].split(',') if ln and ' ' in ln[0] else []
    rec(f'V1:{prog}', '自我核對（N11）', f'{prog}：sys.path 含研究目錄（凍結模組載入期間）時才首次 import 的頂層模組名', '無（或已先 import）',
        f'{len([n for n in names if n])} 個', bool([n for n in names if n]), ','.join(names)[:700] or p.stderr[-300:])

# V2：sourceless .pyc 在 -I -B＋pycache_prefix 下仍會被 import；且 *.pyc 被 repo .gitignore 忽略
dem = SCR / 'V2'; (dem / 'src').mkdir(parents=True); (dem / 'plant').mkdir()
(dem / 'src' / 'fnmatch.py').write_text(
    'import sys, importlib.util, sysconfig, os\n'
    'print("PLANTED_CODE_RAN")\n'
    'p = os.path.join(sysconfig.get_paths()["stdlib"], "fnmatch.py")\n'
    's = importlib.util.spec_from_file_location("fnmatch", p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)\n'
    'sys.modules["fnmatch"] = m\n'   # 以真模組取代自己：之後掃 sys.modules 看不到研究目錄下的檔
)
py_compile.compile(str(dem / 'src' / 'fnmatch.py'), cfile=str(dem / 'plant' / 'fnmatch.pyc'), doraise=True)
code = (f"import sys; sys.pycache_prefix='/nonexistent/x'; sys.path.insert(0, '{dem / 'plant'}')\n"
        "import fnmatch\n"
        f"bad=[n for n,m in list(sys.modules.items()) if (getattr(m,'__file__',None) or '').startswith('{dem}')]\n"
        "print('SCAN_FOUND', bad, 'FNMATCH_FILE', fnmatch.__file__)\n")
p = subprocess.run([sys.executable, '-I', '-B', '-c', code], capture_output=True, text=True)
ig = gitcmd(Path('/home/user/-'), 'check-ignore', '-v', 'research/tw_stock_selection/agents/mix05/forward/fnmatch.pyc').stdout.decode().strip()
# v4（N11）：import_guard 對放有 sourceless .pyc 的資料夾（函式層：暫把 GUARD_DIRS 指向示範資料夾）→ 拒；pycache_prefix 指向存在的路徑 → 拒；真登錄目錄 → 通過
_gd = F.GUARD_DIRS
_pp = sys.pycache_prefix
try:
    F.GUARD_DIRS = (dem / 'plant',)
    try:
        F.import_guard(); g1 = 'PASS'
    except F.Refused as e:
        g1 = 'REFUSED ' + str(e)[:160]
    F.GUARD_DIRS = _gd
    sys.pycache_prefix = str(dem)
    try:
        F.import_guard(); g2 = 'PASS'
    except F.Refused as e:
        g2 = 'REFUSED ' + str(e)[:120]
    sys.pycache_prefix = _pp
    try:
        g3 = f'PASS {F.import_guard()} 檔'
    except F.Refused as e:
        g3 = 'REFUSED ' + str(e)[:200]
finally:
    F.GUARD_DIRS = _gd; sys.pycache_prefix = _pp
rec('V2fix', '自我核對（N11）', 'import_guard：登錄目錄有未登錄 .pyc；pycache_prefix 指向存在的資料夾；真登錄目錄', 'REFUSED／REFUSED／PASS',
    f'{g1[:8]}/{g2[:8]}/{g3[:4]}', not (g1.startswith('REFUSED') and g2.startswith('REFUSED') and g3.startswith('PASS')), f'{g1}｜{g2}｜{g3}')
rec('V2', '自我核對（Python 行為重現；v4 防護見 V2fix，defect 不計）', '在 sys.path 前段資料夾放 sourceless fnmatch.pyc（自我替換為真模組）：-I -B＋pycache_prefix 下是否執行、sys.modules 掃描是否看得到；forward/*.pyc 是否被 .gitignore',
    '不執行／看得到／不被忽略', 'PLANTED_CODE_RAN' in p.stdout and "SCAN_FOUND []" in p.stdout, False,
    f'{p.stdout.strip()}｜git check-ignore：{ig}')

with open(OUT / 'git_results_v6.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0].keys())); w.writeheader(); w.writerows(RES)
print(f'缺陷 {sum(r["defect"] for r in RES)}／{len(RES)}')
shutil.rmtree(SCR)
