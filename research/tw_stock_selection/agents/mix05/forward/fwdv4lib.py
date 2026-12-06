#!/usr/bin/env python3
"""MIX-05 前推工具 v4 共用程式庫（FWD-03，2026-12-06；修正 MON-54 N1～N9、N11～N15）。一律 python3 -I -B。不連網、不下單、不寫檔（只讀）。
v3 檔（fwdv3lib.py 等）一律不改；v4 程式以 importlib 依明確路徑載入本檔（不改 sys.path）。不含任何策略規則；規則一律以 PREREG.txt 與凍結程式為準。

本檔比 fwdv3lib 多的部分（對應 MON-54）：
  N7  所有 git 呼叫加 --no-replace-objects、GIT_NO_REPLACE_OBJECTS=1，並拒絕 .git/info/grafts；另加 -c core.quotePath=false、core.fsmonitor=false，
      清掉 GIT_* 環境變數、GIT_CONFIG_GLOBAL／SYSTEM 指向 /dev/null。
  N8  GitAnchor：git log --all 觸及正式紀錄的 commit 必須全部是 HEAD 的祖先；HEAD 的祖先必須包含錨點 commit b3f82215（FWD-02 v3）。
      紀錄歷史改用 --full-history 並逐「commit－父 commit」邊核對（CSV 只追加、JSON 不改、不得刪），合併 commit 的每一個父也核對。
  N9  repo 根目錄寫死 /home/user/-；核對 rev-parse --show-toplevel、--absolute-git-dir；forward/ 到根目錄之間任何一層出現 .git → 拒。
  N13 正式紀錄不得是符號連結（lstat；git 樹中 mode 120000 也拒）；git 檔名一律以 -z 讀取（非 ASCII 檔名不失真）。
  N11 import_guard()：登錄目錄（forward/、mix05/、swing02/、o_ext_canslim_xs/、long_base_v3/）中任何 .py／.pyc／.so 都必須以 sha 登錄在 CODE_v4.sha256，
      任何含 __init__ 的子資料夾 → 拒；sys.pycache_prefix 所指路徑不得存在。load_module()／load_frozen()：依明確路徑以 importlib 載入登錄模組，
      凍結模組載入期間自己插入的 sys.path 項目在載入後立即移除（凍結程式不改）。
  N1/N3 e50_rows_check()：含息檔在判斷視窗（上月判斷日往回 261 個市場交易日～本月判斷日，及判斷日之後到含息檔下一列為止）內缺的每個市場交易日，
      tsd 上市日 K 或 0050 OHLC 檔若有 0050 列 → 缺漏（DataError，rc 4）；tsd 尚未涵蓋該日（非 tsd 市場日）→ NotReady（rc 2，等 tsd）；
      否則（tsd 確認當日開市而 0050 無列）視為停牌，連續停牌超過 HALT_CAP＝5 個市場交易日 → DataError（rc 4）。
  N2  e50_hist_check()：含息檔 ≤2026-10-22 的列（日期集合與數值）必須與 git HEAD 的凍結 e50_spliced.csv 完全相同，否則 DataError（rc 4）。
  N4  forward_segment_check()：面板 2026-10-23～指定日的 C、O、CHG 與 tsd 上市日 K（容差 0）逐檔逐日比對；面板日期集合＝tsd 市場日。
交易日曆來源同 v3：主＝raw/tsd_extra/daily（market=twse、有收盤 ≥300 檔）；交叉＝raw/ext_ownership/trading_days.txt（與主來源同源，N10 未修，見 SPEC_v4）。"""
import os, sys, io, csv, glob, json, stat, fnmatch, hashlib, subprocess, time
import importlib.util, importlib.machinery
import math, itertools, statistics, fractions, decimal, gzip, argparse   # noqa: F401  （先載入：之後凍結模組改 sys.path 時不會再搜尋研究目錄）
from pathlib import Path
import numpy as np, pandas as pd

REPO_ROOT = Path('/home/user/-')                                  # N9：寫死
RS = REPO_ROOT / 'research' / 'tw_stock_selection'
AG = RS / 'agents'
MIX5 = AG / 'mix05'
FWD = MIX5 / 'forward'
CODE_V4 = FWD / 'CODE_v4.sha256'
OFFICIAL_TRACKER = FWD / 'forward_tracker.csv'
HIST_REF = FWD / 'hist_ref_v3.json'                               # 歷史參考摘要沿用 v3（未改；sha 入 CODE_v4）
NAV_HIST = MIX5 / 'nav_hist.csv.gz'
E50_REF = AG / 's75_continuous_2008_2026' / 'v2_2026-11-21' / 'e50_spliced.csv'   # N2：凍結含息檔（git HEAD 版本為準）
PRIMARY_CAL = RS / 'raw' / 'tsd_extra' / 'daily'
TSD_DAILY = PRIMARY_CAL
SECONDARY_CAL = RS / 'raw' / 'ext_ownership' / 'trading_days.txt'
CAL_MIN_STOCKS = 300
TPE_CLOSE_UTC = pd.Timedelta(hours=5, minutes=30)
HIST_END = pd.Timestamp('2026-10-22')
FWD_SEG_START = pd.Timestamp('2026-10-23')
HALT_CAP = 5                                                      # N1：連續停牌上限（市場交易日；真實停牌 2025-06-11～17 為 5 日）
E50_CODE = '0050'
ANCHOR_COMMIT = 'b3f8221588dcfddec19391e291e47266d711d040'        # N8：FWD-02 v3 定版 commit
TOOL = 'v4'
# 正式紀錄（只看輸出資料夾頂層的檔名）：工作目錄必須＝HEAD，git 歷史中 JSON 不得改、CSV 只追加、不得刪除、不得為符號連結
RECORD_PATTERNS = ('forward_tracker.csv', 'forward_eval_v4_ledger.csv', 'forward_eval_v4_*.json', 'acceptance_v4_ledger.csv', 'acceptance_v4_*.json',
                   'inputs_registry_v4.csv', 'inputs_manifest_v4_*.json', 'picks_ledger.csv', 'picks_*.csv',
                   # 舊版（v2、v3）正式紀錄檔名：一併鎖定（舊工具已停用，不應產生）
                   'forward_eval_v3_ledger.csv', 'forward_eval_v3_*.json', 'acceptance_v3_ledger.csv', 'acceptance_v3_*.json',
                   'inputs_registry.csv', 'inputs_manifest_*.json', 'forward_eval_v2_ledger.csv', 'forward_eval_v2_*.json', 'acceptance_*.json')


class DataError(Exception):
    """輸入資料本身有錯：直接報錯、不寫任何列（rc 4）。"""


class Refused(Exception):
    """程序拒絕（sha 不符、鎖定、git 未 commit 等）：不寫任何結果（rc 5）。"""


class NotReady(Refused):
    """資料尚未齊備：等資料更新後重跑（rc 2）。"""


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_text(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


def utc_now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


# ================================================================ 正式路徑辨識（samefile／inode；同 v3）
def is_same_file(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def is_official_dir(d):
    return is_same_file(d, FWD)


def is_official_tracker(p):
    p = Path(p)
    if p.exists() and OFFICIAL_TRACKER.exists() and is_same_file(p, OFFICIAL_TRACKER):
        return True
    return p.name == OFFICIAL_TRACKER.name and is_same_file(p.parent if str(p.parent) else '.', FWD)


def nlink(p):
    try:
        return os.stat(p).st_nlink
    except OSError:
        return 0


def is_symlink(p):
    try:
        return stat.S_ISLNK(os.lstat(p).st_mode)
    except OSError:
        return False


# ================================================================ N7／N8／N9／N13 git 錨點（唯讀）
_GIT_READ = ('show', 'ls-files', 'ls-tree', 'log', 'rev-list', 'rev-parse', 'merge-base', 'cat-file', 'diff', 'status')


def _git_env():
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_OPTIONAL_LOCKS='0', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_SYSTEM='/dev/null',
               GIT_TERMINAL_PROMPT='0', GIT_NO_REPLACE_OBJECTS='1', LC_ALL='C')
    return env


def record_pathspecs(prefix):
    return [f':(glob){prefix}/{pat}' if prefix else f':(glob){pat}' for pat in RECORD_PATTERNS]


class GitAnchor:
    """正式紀錄的「已 commit 版本」。只執行唯讀 git 子指令；repo 根目錄固定（N9），不依輸出資料夾往上找。
    root／anchor_commit 參數只供測試（暫存 repo）；正式程式一律用預設值（make_anchor 不傳）。"""
    kind = 'git'

    def __init__(self, out_dir, root=REPO_ROOT, anchor_commit=ANCHOR_COMMIT):
        self.root = Path(root)
        self.out = Path(os.path.realpath(out_dir))
        self.anchor_commit = anchor_commit
        if os.path.realpath(self.root) != str(self.root):
            raise Refused(f'repo 根目錄 {self.root} 不是實際路徑（符號連結？）')
        try:
            self.prefix = self.out.relative_to(self.root).as_posix()
        except ValueError:
            raise Refused(f'{self.out} 不在寫死的 repo 根目錄 {self.root} 之下：正式紀錄以該 repo 已 commit 的版本為準，拒跑')
        if self.prefix == '.':
            self.prefix = ''
        gd = self.root / '.git'
        if not gd.is_dir() or is_symlink(gd):
            raise Refused(f'{gd} 不是資料夾（gitfile／符號連結／不存在），拒跑')
        q = self.out
        while q != self.root:                                  # N9：forward/ 到根目錄之間不得有任何 .git
            if os.path.lexists(q / '.git'):
                raise Refused(f'{q / ".git"} 存在：輸出資料夾到 repo 根目錄 {self.root} 之間有巢狀 git repo（可能是假 repo），拒跑')
            q = q.parent
        if (gd / 'info' / 'grafts').exists():
            raise Refused(f'{gd}/info/grafts 存在（可改寫歷史外觀），拒跑')
        top = self._git('rev-parse', '--show-toplevel')
        agd = self._git('rev-parse', '--absolute-git-dir')
        if top.returncode != 0 or os.path.realpath(top.stdout.decode().strip()) != str(self.root) or \
                os.path.realpath(agd.stdout.decode().strip()) != os.path.realpath(gd):
            raise Refused(f'git rev-parse 結果（{top.stdout.decode().strip()}｜{agd.stdout.decode().strip()}）不是寫死的 repo 根目錄 {self.root}，拒跑')
        p = self._git('rev-parse', '--verify', 'HEAD^{commit}')
        if p.returncode != 0:
            raise Refused(f'git HEAD 無 commit（{self.root}），無法核對已 commit 版本，拒跑')
        self.head_commit = p.stdout.decode().strip()
        if self.anchor_commit is not None:
            a = self._git('merge-base', '--is-ancestor', self.anchor_commit, 'HEAD')
            if a.returncode != 0:
                raise Refused(f'HEAD {self.head_commit[:12]} 的祖先不含錨點 commit {self.anchor_commit[:12]}（detached／分支被換／淺層截斷），拒跑')
        allc = set(self._git('rev-list', '--all', '--', *record_pathspecs(self.prefix)).stdout.decode().split())
        headc = set(self._git('rev-list', 'HEAD', '--', *record_pathspecs(self.prefix)).stdout.decode().split())
        stray = sorted(allc - headc)
        if stray:
            raise Refused(f'git 中有觸及正式紀錄、卻不是 HEAD 祖先的 commit {[c[:12] for c in stray[:5]]}（分支／detached HEAD／stash 另寫紀錄），拒跑；'
                          '須總監查明（不得以切換分支繞過已 commit 的紀錄）')

    def _git(self, *args):
        assert args[0] in _GIT_READ, f'只准唯讀 git 指令：{args[0]}'
        return subprocess.run(['git', '--no-optional-locks', '--no-replace-objects', '-c', 'core.quotePath=false', '-c', 'core.fsmonitor=false',
                               f'--git-dir={self.root / ".git"}', f'--work-tree={self.root}', '-C', str(self.root), *args],
                              capture_output=True, env=_git_env(), timeout=300)

    def rel(self, name):
        return f'{self.prefix}/{name}' if self.prefix else name

    def show(self, rev, relpath):
        p = self._git('show', f'{rev}:{relpath}')
        return p.stdout if p.returncode == 0 else None

    def head(self, name):
        return self.show('HEAD', self.rel(name))

    def head_path(self, path):
        r = Path(os.path.realpath(path)).relative_to(self.root).as_posix()
        return self.show('HEAD', r)

    def head_mode(self, name):
        p = self._git('ls-tree', '-z', 'HEAD', '--', f':(literal){self.rel(name)}')
        s = p.stdout.decode('utf-8', 'replace').split('\0')[0]
        return s.split(' ')[0] if s else None

    def names_ever(self):
        p = self._git('log', '--all', '--full-history', '-z', '--format=', '--name-only', '--', f'{self.prefix}/' if self.prefix else '.')
        out = set()
        for line in p.stdout.decode('utf-8', 'surrogateescape').split('\0'):
            line = line.strip('\n')
            if self.prefix and line.startswith(self.prefix + '/'):
                rest = line[len(self.prefix) + 1:]
            elif not self.prefix:
                rest = line
            else:
                continue
            if rest and '/' not in rest:
                out.add(rest)
        return out

    def edges(self, name):
        """--full-history：觸及該檔的每個 commit 與其每個父（實際父，不是簡化後的）。由舊到新：[(commit, 該 commit 內容 or None, [(父, 父內容 or None)])]。"""
        p = self._git('log', '--full-history', '--format=%H %P', '--', f':(literal){self.rel(name)}')
        out = []
        for line in reversed(p.stdout.decode().splitlines()):
            cs = line.split()
            if not cs:
                continue
            c, parents = cs[0], cs[1:]
            out.append((c[:12], self.show(c, self.rel(name)), [(q[:12], self.show(q, self.rel(name))) for q in parents]))
        return out

    def history(self, name):
        """由舊到新（HEAD 線性化、full-history）：[(commit, bytes 或 None)]（ever_rows 用）。"""
        return [(c, b) for c, b, _ in self.edges(name)]

    def desc(self):
        return f'git HEAD {self.head_commit[:12]}（{self.root}）'


class SimAnchor:
    """只限測試：以 <sim>/c0001、c0002…（字典序；最後一個＝HEAD）的快照資料夾模擬「總監 commit」的歷史。正式路徑一律禁止使用。"""
    kind = 'sim'

    def __init__(self, sim_dir, out_dir):
        self.sim = Path(sim_dir)
        self.out = Path(out_dir)
        self.snaps = sorted(p for p in self.sim.iterdir() if p.is_dir()) if self.sim.exists() else []
        self.head_commit = self.snaps[-1].name if self.snaps else '(none)'

    def head(self, name):
        if not self.snaps:
            return None
        p = self.snaps[-1] / name
        return p.read_bytes() if p.exists() else None

    def head_path(self, path):
        return None

    def head_mode(self, name):
        return '100644' if self.head(name) is not None else None

    def names_ever(self):
        return {p.name for s in self.snaps for p in s.iterdir() if p.is_file()}

    def history(self, name):
        out, seen = [], False
        for s in self.snaps:
            p = s / name
            if p.exists():
                out.append((s.name, p.read_bytes())); seen = True
            elif seen:
                out.append((s.name, None))
        return out

    def edges(self, name):
        h, out, prev = self.history(name), [], (None, None)
        for c, b in h:
            out.append((c, b, [prev] if prev[0] is not None else []))
            prev = (c, b)
        return out

    def desc(self):
        return f'模擬提交（測試用 {self.sim}，HEAD {self.head_commit}）'


def sim_commit(out_dir, sim_dir):
    sim = Path(sim_dir); sim.mkdir(parents=True, exist_ok=True)
    n = len([p for p in sim.iterdir() if p.is_dir()]) + 1
    d = sim / f'c{n:04d}'; d.mkdir()
    for p in Path(out_dir).iterdir():
        if p.is_file() and is_record(p.name):
            (d / p.name).write_bytes(p.read_bytes())
    return d


def is_record(name):
    return any(fnmatch.fnmatchcase(name, pat) for pat in RECORD_PATTERNS)


def make_anchor(out_dir, anchor_sim=None, official=False):
    if official and anchor_sim:
        raise Refused('正式資料夾 forward/ 不接受 --anchor-sim（模擬提交只限測試）')
    if anchor_sim:
        return SimAnchor(anchor_sim, out_dir)
    return GitAnchor(out_dir)


def check_records(out_dir, anchor):
    """正式紀錄核對：每個紀錄檔 (a) 工作目錄內容＝HEAD；(b) 歷史中每一個 commit－父邊：JSON 不改、CSV 只追加、不得刪；(c) 無硬連結；
    (d) N13：不是符號連結（工作目錄 lstat 與 HEAD 樹 mode 120000 都拒）。回傳 {檔名: sha}。"""
    out = Path(out_dir)
    if is_symlink(out):
        raise Refused(f'輸出資料夾 {out} 是符號連結，拒跑')
    names = {n for n in anchor.names_ever() if is_record(n)}
    if out.exists():
        names |= {p.name for p in out.iterdir() if (p.is_file() or is_symlink(p)) and is_record(p.name)}
    bad, ok = [], {}
    for n in sorted(names):
        p = out / n
        if is_symlink(p):
            bad.append(f'{n}：是符號連結（正式紀錄不得為符號連結）')
            continue
        if anchor.head_mode(n) == '120000':
            bad.append(f'{n}：在 HEAD 中是符號連結（mode 120000）')
            continue
        w = p.read_bytes() if p.exists() else None
        h = anchor.head(n)
        if w != h:
            st = '工作目錄有、HEAD 沒有（未 commit）' if h is None else ('HEAD 有、工作目錄沒有（被刪）' if w is None else '內容與 HEAD 不同（未 commit 的修改）')
            bad.append(f'{n}：{st}')
            continue
        if p.exists() and nlink(p) > 1:
            bad.append(f'{n}：有硬連結（st_nlink={nlink(p)}）')
        for c, b, parents in anchor.edges(n):
            for q, pb in parents:
                if pb is None:
                    continue
                if b is None:
                    bad.append(f'{n}：在提交 {c} 被刪除（父 {q} 有此檔；正式紀錄不得刪）')
                elif n.endswith('.json') and b != pb:
                    bad.append(f'{n}：在提交 {c} 內容被改（相對父 {q}；JSON 只新建、不得改）')
                elif n.endswith('.csv') and not b.startswith(pb):
                    bad.append(f'{n}：在提交 {c} 不是只追加（相對父 {q}）')
        if w is not None:
            ok[n] = sha_bytes(w)
    if bad:
        raise Refused(f'正式紀錄與 git 已 commit 版本不符（{anchor.desc()}）：' + '；'.join(bad[:8]) + ('…' if len(bad) > 8 else '') +
                      '。正式紀錄以 git 已 commit 的版本為準：請總監先 commit 上一次的輸出（或查明改動）再跑')
    return ok


def committed_rows(out_dir, anchor, name):
    b = anchor.head(name)
    if b is None:
        return []
    return list(csv.DictReader(io.StringIO(b.decode('utf-8'))))


def ever_rows(anchor, name):
    seen = []
    for _, b in anchor.history(name):
        if b is not None:
            for r in csv.DictReader(io.StringIO(b.decode('utf-8'))):
                if r not in seen:
                    seen.append(r)
    return seen


# ================================================================ N11 依明確路徑載入模組＋登錄目錄掃描
MODULES = {'fwdv4lib': 'forward/fwdv4lib.py', 'loader_v4': 'forward/loader_v4.py', 'mix05lib': 'mix05lib.py', 'mix04lib_copy': 'mix04lib_copy.py',
           'mix02_mixlib_copy': 'mix02_mixlib_copy.py', 'forward_eval': 'forward_eval.py', 'swinglib': '../swing02/swinglib.py',
           'cslib': '../o_ext_canslim_xs/cslib.py', 'longlib': '../long_base_v3/longlib.py',
           'monthly_check_v4': 'forward/monthly_check_v4.py', 'forward_eval_v4': 'forward/forward_eval_v4.py', 'picks_snapshot_v4': 'forward/picks_snapshot_v4.py',
           'acceptance_check_v4': 'forward/acceptance_check_v4.py', 'register_inputs_v4': 'forward/register_inputs_v4.py'}
FROZEN_ORDER = ('longlib', 'cslib', 'swinglib', 'mix02_mixlib_copy', 'mix04lib_copy', 'mix05lib', 'forward_eval')
DATA_DEPS = ['PREREG.txt', 'nav_hist.csv.gz', 'forward/hist_ref_v3.json', '../s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv']
GUARD_DIRS = (FWD, MIX5, AG / 'swing02', AG / 'o_ext_canslim_xs', AG / 'long_base_v3')
_IMPORTABLE = tuple(sorted(set(importlib.machinery.all_suffixes()) | {'.pyc', '.pyo', '.pyw', '.so', '.pyd'}))


def read_code(path=CODE_V4):
    p = Path(path)
    if not p.exists():
        raise Refused(f'{p} 不存在：v4 程式尚未定版，拒絕寫入')
    out = {}
    for line in p.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        h, f = line.split()[:2]
        out[f] = h
    return out


def _real(p):
    return os.path.realpath(str(p))


def import_guard(code_file=None):
    """N11：登錄目錄頂層任何可被 import 的檔（.py／.pyc／.so…）都必須登錄在 CODE_v4（路徑＋sha 相符）；含 __init__ 的子資料夾 → 拒；
    sys.pycache_prefix 所指路徑不得存在（不得預放 .pyc）。回傳掃描的檔數。不符 → Refused。"""
    exp = read_code(code_file or CODE_V4)
    reg = {_real(MIX5 / rel): h for rel, h in exp.items()}
    bad, n = [], 0
    pp = getattr(sys, 'pycache_prefix', None)
    if not pp:
        bad.append('sys.pycache_prefix 未設定（v4 程式一律在第一行設定）')
    elif os.path.lexists(pp):
        bad.append(f'sys.pycache_prefix 所指路徑 {pp} 存在（可預放 .pyc），拒跑')
    for d in GUARD_DIRS:
        try:
            ents = sorted(os.listdir(d))
        except OSError as e:
            bad.append(f'無法列出登錄目錄 {d}：{e}'); continue
        for e in ents:
            p = Path(d) / e
            if p.is_dir() and not is_symlink(p):
                if any(x.startswith('__init__.') or x == '__init__' for x in os.listdir(p)):
                    bad.append(f'登錄目錄 {d} 下有套件資料夾 {e}/（含 __init__），可遮蔽模組')
                continue
            if not e.endswith(_IMPORTABLE):
                continue
            n += 1
            rp = _real(p)
            if is_symlink(p):
                bad.append(f'{p} 是符號連結（登錄目錄內一律不准）')
            elif rp not in reg:
                bad.append(f'未登錄的可 import 檔 {p}')
            elif reg[rp] != sha(rp):
                bad.append(f'{p} sha 與 CODE_v4 登記不符')
    if bad:
        raise Refused('import 防護（N11）不符：' + '；'.join(bad[:10]) + ('…' if len(bad) > 10 else ''))
    return n


def load_module(name, path=None):
    """依明確路徑載入（不經 sys.path）；已載入且路徑相同 → 直接回傳。"""
    path = _real(path or (MIX5 / MODULES[name]))
    m = sys.modules.get(name)
    if m is not None:
        if _real(getattr(m, '__file__', '') or '') != path:
            raise Refused(f'模組 {name} 已自 {getattr(m, "__file__", None)} 載入，不是 {path}')
        return m
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    try:
        spec.loader.exec_module(m)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return m


def load_frozen(upto='mix05lib'):
    """依 FROZEN_ORDER 以明確路徑載入凍結模組到 upto 為止；每個模組載入後，把它自己插入 sys.path 的項目移除（凍結程式原樣不改）。"""
    for name in FROZEN_ORDER:
        before = list(sys.path)
        try:
            load_module(name)
        finally:
            sys.path[:] = before
        if name == upto:
            return sys.modules[name]
    raise KeyError(upto)


def verify_code(script_path, code_file=None, official=False, anchor=None):
    """同 v3 的 CODE 核對（改核 CODE_v4；N11 的 import_guard 一併執行）：
      (1) 正在執行的程式 realpath＝forward/ 正式檔、sha 相符；(2) 已載入的登錄模組 __file__＝登錄路徑、sha 相符；
      (3) sys.modules 中位在 research/ 下卻未登錄的模組 → 拒；(4) DATA_DEPS 與 PREREG.sha256；(5) 正式模式：__main__＝正式程式、-I、已 commit；
      (6) N11：import_guard（登錄目錄無未登錄 .py／.pyc／.so、無套件資料夾）。"""
    cf = Path(code_file) if code_file else CODE_V4
    exp = read_code(cf)
    bad = []
    sp = _real(script_path)
    name = Path(sp).name
    key = f'forward/{name}'
    if sp != _real(MIX5 / key):
        bad.append(f'執行檔 {sp} 不是正式路徑 {MIX5 / key}')
    got = sha(sp)
    if exp.get(key) != got:
        bad.append(f'{key}（執行檔 sha {got[:16]}…，登記 {str(exp.get(key))[:16]}…）')
    reg_files = {_real(MIX5 / rel): rel for rel in exp}
    loaded = []
    for mn, m in list(sys.modules.items()):
        f = getattr(m, '__file__', None)
        if not f:
            continue
        rf = _real(f)
        if mn in MODULES:
            rel = MODULES[mn]
            if rf != _real(MIX5 / rel):
                bad.append(f'模組 {mn} 實際載入自 {rf}，不是正式路徑 {MIX5 / rel}')
            elif exp.get(rel) != sha(rf):
                bad.append(f'模組 {mn}（{rel}）sha {sha(rf)[:16]}… 與登記 {str(exp.get(rel))[:16]}… 不符')
            loaded.append(mn)
        elif rf.startswith(str(RS) + os.sep) and mn != '__main__':
            if rf not in reg_files:
                bad.append(f'未登錄的研究目錄模組被載入：{mn}（{rf}）')
    for rel in DATA_DEPS:
        p = MIX5 / rel
        g = sha(p) if p.exists() else 'MISSING'
        if exp.get(rel) != g:
            bad.append(f'{rel}（現檔 {g[:16]}…，登記 {str(exp.get(rel))[:16]}…）')
    prereg = (MIX5 / 'PREREG.sha256').read_text().split()[0]
    if sha(MIX5 / 'PREREG.txt') != prereg:
        bad.append('PREREG.txt 與 PREREG.sha256 不符')
    try:
        import_guard(cf)
    except Refused as e:
        bad.append(str(e))
    if official:
        mm = sys.modules.get('__main__')
        mf = _real(getattr(mm, '__file__', '') or '')
        if mf != sp:
            bad.append(f'正式模式必須直接執行正式程式（__main__＝{mf or "互動／-c"}，不是 {sp}）')
        if not sys.flags.isolated:
            bad.append('正式模式必須以 python3 -I 執行')
        if code_file is not None and not is_same_file(code_file, CODE_V4):
            bad.append('正式模式不接受替代 CODE 檔')
        if anchor is not None and anchor.kind == 'git':
            for rel in sorted(set(exp) | {'forward/CODE_v4.sha256'}):
                p = MIX5 / rel
                if not p.exists():
                    continue
                try:
                    h = anchor.head_path(p)
                except ValueError:
                    h = None
                if h is None or h != p.read_bytes():
                    bad.append(f'{rel} 未 commit 或與 HEAD 不同')
    if bad:
        raise Refused('程式或依賴檔核對不符（CODE_v4.sha256／實際 import 的模組／N11），拒寫：' + '；'.join(bad[:10]))
    return dict(code_v4_sha256=sha(cf), script_sha256=got, prereg_sha256=prereg, modules_verified=sorted(loaded))


# ================================================================ 交易日曆（同 v3）
def _cal_from_list(dates, src, file_sha=''):
    idx = pd.DatetimeIndex(sorted(dates))
    return dict(dates=idx, src=str(src), sha=sha_text('\n'.join(d.strftime('%Y-%m-%d') for d in idx)), file_sha=file_sha,
                first=str(idx[0].date()) if len(idx) else '', last=str(idx[-1].date()) if len(idx) else '')


def load_calendar_file(path):
    p = Path(path)
    txt = p.read_text(encoding='utf-8').splitlines()
    vals = [x.strip() for x in txt if x.strip()]
    if vals and vals[0].lower().startswith('date'):
        df = pd.read_csv(p, dtype=str, keep_default_na=False)
        vals = [x.strip() for x in df['date']]
        if any(v == '' for v in vals):
            raise DataError(f'日曆檔 {p} 有空白日期')
    try:
        d = pd.to_datetime(pd.Series(vals), format='%Y-%m-%d')
    except (ValueError, TypeError) as e:
        raise DataError(f'日曆檔 {p} 有無法解析的日期：{e}')
    if d.duplicated().any():
        raise DataError(f'日曆檔 {p} 有重複日期：{sorted(set(d[d.duplicated()].dt.strftime("%Y-%m-%d")))[:5]}')
    return _cal_from_list(list(d), p, sha(p))


def load_calendar_primary(root=PRIMARY_CAL):
    fs = sorted(glob.glob(str(Path(root) / '*' / '*.parquet')))
    if not fs:
        raise DataError(f'主日曆來源 {root} 沒有 parquet 檔')
    parts = []
    for f in fs:
        x = pd.read_parquet(f, columns=['date', 'market', 'close'])
        x = x[(x['market'] == 'twse') & pd.to_numeric(x['close'], errors='coerce').gt(0)]
        parts.append(x['date'].astype(str).str.slice(0, 10))
    s = pd.concat(parts, ignore_index=True)
    cnt = pd.to_datetime(s, format='%Y-%m-%d').value_counts()
    days = sorted(cnt[cnt >= CAL_MIN_STOCKS].index)
    cal = _cal_from_list(days, f'{root}（market=twse、有收盤 ≥{CAL_MIN_STOCKS} 檔；與 GOV-01「有列」定義 2015-01-05～2026-12-04 逐日相同）')
    cal['n_files'] = len(fs)
    return cal


def load_calendar(src=None):
    if src is None:
        return load_calendar_primary()
    p = Path(src)
    return load_calendar_primary(p) if p.is_dir() else load_calendar_file(p)


def synth_calendar():
    return _cal_from_list(list(pd.bdate_range('2007-01-02', '2026-10-22')), 'synthetic bdate 2007-01-02～2026-10-22')


def month_last_trading_day(cal, per, assume_last=False, now_utc=None):
    dates = cal['dates']
    md = dates[dates.to_period('M') == per]
    if not len(md):
        return None, '', f'交易日曆（最後一日 {cal["last"]}）尚無 {per} 的交易日'
    mend = per.end_time.normalize()
    if (dates > mend).any():
        return md[-1], 'calendar_next_month', ''
    if md[-1] == mend:
        return md[-1], 'calendar_last_calendar_day', ''
    if not assume_last:
        return None, '', (f'交易日曆最後一日 {md[-1].date()} 不是 {per} 最後一個日曆日、也還沒有下月日期，無法確認為該月最後交易日；'
                          f'待日曆更新，或確認後加 --assume-last')
    rest = pd.date_range(md[-1] + pd.Timedelta(days=1), mend)
    wk = [str(d.date()) for d in rest if d.weekday() < 5]
    if wk:
        return None, '', f'--assume-last 拒絕：日曆最後一日 {md[-1].date()} 之後本月仍有平日 {wk}（可能是交易日）；請等日曆更新'
    now = pd.Timestamp(now_utc.replace('Z', '')) if now_utc else pd.Timestamp.utcnow().tz_localize(None)
    if now < md[-1] + TPE_CLOSE_UTC:
        return None, '', f'--assume-last 拒絕：執行時間 {now}（UTC）早於 {md[-1].date()} 台北 13:30 收盤（UTC 05:30）'
    return md[-1], 'manual_assume_last', '人工確認（之後日曆出現下月日期時會自動複核）'


def year_last_trading_day(cal, year):
    d, conf, why = month_last_trading_day(cal, pd.Period(f'{year}-12', 'M'), assume_last=False)
    return d, (conf if d is not None else why)


def cross_check(cal1, cal2, a, need, ext, per=None, assume_last=False, now_utc=None):
    a, need, ext = pd.Timestamp(a), pd.Timestamp(need), pd.Timestamp(ext)
    d2 = cal2['dates']
    if not len(d2) or d2[-1] < need:
        raise NotReady(f'交叉日曆 {cal2["src"]}（最後一日 {cal2["last"]}）未涵蓋 {need.date()}，不得只憑單一來源確認；待交叉來源更新後重跑')
    if d2[0] > a:
        raise NotReady(f'交叉日曆 {cal2["src"]}（第一日 {cal2["first"]}）未涵蓋起點 {a.date()}')
    b = min(ext, d2[-1])
    x = set(cal1['dates'][(cal1['dates'] >= a) & (cal1['dates'] <= b)])
    y = set(d2[(d2 >= a) & (d2 <= b)])
    if x != y:
        raise DataError(f'主日曆與交叉日曆在 [{a.date()}, {b.date()}] 不一致：主有交叉無 {sorted(str(v.date()) for v in x - y)[:5]}、'
                        f'交叉有主無 {sorted(str(v.date()) for v in y - x)[:5]}')
    if per is not None:
        d2, conf2, why2 = month_last_trading_day(cal2, per, assume_last, now_utc)
        if d2 is None:
            raise NotReady(f'交叉日曆尚不能獨立確認 {per} 最後交易日（{why2}）；待交叉來源更新後重跑')
        if d2 != need:
            raise DataError(f'交叉日曆確認的 {per} 最後交易日 {d2.date()} ≠ 主日曆 {need.date()}')
    return f'交叉日曆 {Path(str(cal2["src"]).split("（")[0]).name} 一致（[{a.date()}, {b.date()}] {len(x)} 日；sha {cal2["sha"][:12]}）'


def trading_lag(cal, s, now_utc):
    now = pd.Timestamp(now_utc.replace('Z', '')) + pd.Timedelta(hours=8)
    today = now.normalize()
    d = cal['dates']
    n = int(((d > s) & (d <= today)).sum())
    if len(d) and d[-1] < today:
        n += int(len(pd.bdate_range(d[-1] + pd.Timedelta(days=1), today)))
    return n


# ================================================================ 嚴格讀檔（同 v3；另可讀 bytes）
def read_strict(path, value_cols, required=None, data=None, label=None):
    p = Path(path)
    nm = label or p.name
    df = pd.read_csv(io.BytesIO(data) if data is not None else p, dtype=str, keep_default_na=False)
    need = ['date'] + list(required or value_cols)
    miss = [c for c in need if c not in df.columns]
    if miss:
        raise DataError(f'{nm} 缺欄位 {miss}')
    for c in need:
        bl = df.index[df[c].astype(str).str.strip() == ''].tolist()
        if bl:
            raise DataError(f'{nm} 欄 {c} 有空白值：第 {[i + 2 for i in bl[:5]]} 行（日期 {df.loc[bl[:5], "date"].tolist()}）')
    try:
        d = pd.to_datetime(df['date'].str.strip(), format='%Y-%m-%d')
    except (ValueError, TypeError) as e:
        raise DataError(f'{nm} 有無法解析的日期：{e}')
    dup = d[d.duplicated(keep=False)]
    if len(dup):
        raise DataError(f'{nm} 有同日重複列：{sorted(set(dup.dt.strftime("%Y-%m-%d")))[:5]}（共 {len(dup)} 列）')
    out = pd.DataFrame(index=pd.DatetimeIndex(d, name='date'))
    for c in need[1:]:
        v = pd.to_numeric(df[c].str.strip(), errors='coerce').to_numpy(float)
        bad = ~np.isfinite(v) | (v <= 0)
        if bad.any():
            ii = np.where(bad)[0][:5]
            raise DataError(f'{nm} 欄 {c} 有非數值或非正值：日期 {df["date"].iloc[ii].tolist()}')
        out[c] = v
    return out.sort_index()


def rows_not_in_calendar(dates, cal):
    c = cal['dates']
    if not len(c):
        return []
    x = dates[(dates >= c[0]) & (dates <= c[-1])]
    return [str(v.date()) for v in x.difference(c)]


# ================================================================ N2 含息檔 ≤2026-10-22 歷史核對
def load_e50_ref(anchor=None, ref_path=None):
    """凍結含息檔參考：預設＝git HEAD 中的 e50_spliced.csv（並核對 HEAD 版本＝工作目錄＝CODE_v4 登記 sha）；ref_path 只限測試。"""
    if ref_path is not None:
        return read_strict(ref_path, ['adj']), f'測試參考 {ref_path}'
    an = anchor if (anchor is not None and anchor.kind == 'git') else GitAnchor(FWD)
    b = an.head_path(E50_REF)
    if b is None:
        raise Refused(f'git HEAD 中沒有 {E50_REF}，無法核對含息檔歷史（N2）')
    exp = read_code().get('../s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv')
    if sha_bytes(b) != exp:
        raise Refused(f'git HEAD 的 e50_spliced.csv sha {sha_bytes(b)[:16]}… 與 CODE_v4 登記 {str(exp)[:16]}… 不符')
    return read_strict(E50_REF, ['adj'], data=b, label='HEAD:e50_spliced.csv'), f'{an.desc()}:e50_spliced.csv（sha {sha_bytes(b)[:12]}）'


def e50_hist_check(e50, ref, end=HIST_END):
    """N2：含息檔 ≤end 的列（日期集合、含息值）必須與參考完全相同（以相同文字解析的浮點數逐值相等）；不符 → DataError（rc 4）。"""
    a = e50.loc[e50.index <= end, 'adj']
    b = ref.loc[ref.index <= end, 'adj']
    if not a.index.equals(b.index):
        raise DataError(f'0050 含息檔 ≤{end.date()} 的日期與凍結 e50_spliced.csv 不同：含息檔多 {[str(x.date()) for x in a.index.difference(b.index)][:5]}、'
                        f'少 {[str(x.date()) for x in b.index.difference(a.index)][:5]}（N2：歷史段必須與凍結檔相同）')
    neq = a.to_numpy() != b.to_numpy()
    if neq.any():
        ii = np.where(neq)[0]
        raise DataError(f'0050 含息檔 ≤{end.date()} 有 {len(ii)} 列數值與凍結 e50_spliced.csv 不同：{[str(a.index[i].date()) for i in ii[:5]]}'
                        f'（例 {a.iloc[ii[0]]!r} vs {b.iloc[ii[0]]!r}；N2）')
    return f'≤{end.date()} 共 {len(a)} 列與凍結含息檔相同'


# ================================================================ tsd 上市日 K（N1、N4）
def _months(a, b):
    return pd.period_range(pd.Timestamp(a).to_period('M'), pd.Timestamp(b).to_period('M'), freq='M')


def tsd_rows(a, b, root=TSD_DAILY, columns=('date', 'code', 'market', 'open', 'close', 'change'), codes=None):
    """tsd_extra/daily 中 [a, b] 的列（讀涵蓋月份的 YYYY/YYYY-MM.parquet）。回傳 (DataFrame, 讀到的檔清單)。"""
    parts, files = [], []
    for per in _months(a, b):
        f = Path(root) / f'{per.year}' / f'{per.year}-{per.month:02d}.parquet'
        if f.exists():
            x = pd.read_parquet(f, columns=list(columns))
            x['date'] = pd.to_datetime(x['date'].astype(str).str.slice(0, 10), format='%Y-%m-%d')
            x = x[(x['date'] >= pd.Timestamp(a)) & (x['date'] <= pd.Timestamp(b))]
            if codes is not None:
                x = x[x['code'].astype(str).isin(set(codes))]
            parts.append(x); files.append(str(f))
    if not parts:
        return pd.DataFrame(columns=list(columns)), files
    return pd.concat(parts, ignore_index=True), files


def tsd_market_days(df):
    x = df[(df['market'] == 'twse') & pd.to_numeric(df['close'], errors='coerce').gt(0)]
    cnt = x['date'].value_counts()
    return pd.DatetimeIndex(sorted(cnt[cnt >= CAL_MIN_STOCKS].index))


def e50_rows_check(e50, cal, d, pd_=None, ohlc=None, root=TSD_DAILY, cap=HALT_CAP, lookback=261):
    """N1＋N3（機械規則，monthly_check_v4 強制）：
      視窗 W＝市場日曆中 [w0, d]，w0＝（上月判斷日 pd_，沒有則 d）往回第 lookback 個市場交易日（含）；另加 d 之後、含息檔下一列之前的市場交易日。
      (a) W 內含息檔缺列的每一日：tsd 上市日 K（任一市場）有 0050 列、或 OHLC 檔有該日 → 不是停牌而是缺漏 → DataError（rc 4）。
      (a2) 缺列日不是 tsd 市場日（tsd 未更新到該日）→ NotReady（rc 2）：不能確認停牌，等 tsd。
      (b) 其餘缺列（tsd 確認當日開市、0050 無列）＝停牌；連續停牌（依市場日曆連續）超過 cap 個市場交易日 → DataError（rc 4）。
      回傳說明字串（停牌日清單）。"""
    cd = cal['dates']
    base = pd_ if pd_ is not None else d
    upto = cd[cd <= base]
    w0 = upto[max(0, len(upto) - lookback)] if len(upto) else d
    W = cd[(cd >= w0) & (cd <= d)]
    after = e50.index[e50.index > d]
    if len(after):
        W = W.union(cd[(cd > d) & (cd < after[0])])
    miss = W.difference(e50.index)
    if not len(miss):
        return f'含息檔在 [{w0.date()}, {d.date()}] 的 {len(W)} 個市場交易日無缺列'
    t, _ = tsd_rows(miss[0], miss[-1], root, columns=('date', 'code', 'market', 'close'))
    t = t[t['date'].isin(miss)] if len(t) else t
    traded = set(pd.DatetimeIndex(t.loc[t['code'].astype(str) == E50_CODE, 'date'])) if len(t) else set()
    if ohlc is not None:
        traded |= set(ohlc.index)
    bad = [x for x in miss if x in traded]
    if bad:
        raise DataError(f'0050 含息檔缺 {len(bad)} 個市場交易日 {[str(x.date()) for x in bad[:8]]}，但 tsd 上市日 K 或 OHLC 檔有 0050 當日列 → 資料缺漏、不是停牌'
                        '（N1；退回資料組補列）')
    mdays = set(tsd_market_days(t)) if len(t) else set()
    unc = [x for x in miss if x not in mdays]
    if unc:      # tsd 尚未涵蓋該日（未更新）→ 無法確認是停牌：等 tsd，不得當停牌
        raise NotReady(f'0050 含息檔缺 {[str(x.date()) for x in unc[:8]]}，而 tsd 上市日 K（{root}）尚無這些日期的市場資料，無法確認 0050 停牌；'
                       '待 tsd 更新後重跑（N1）')
    pos = {x: i for i, x in enumerate(W)}
    runs, cur = [], [miss[0]]
    for x in miss[1:]:
        if pos[x] == pos[cur[-1]] + 1:
            cur.append(x)
        else:
            runs.append(cur); cur = [x]
    runs.append(cur)
    longest = max(runs, key=len)
    if len(longest) > cap:
        raise DataError(f'0050 含息檔連續 {len(longest)} 個市場交易日無列（{longest[0].date()}～{longest[-1].date()}），超過停牌上限 {cap} 日 → 視為資料缺漏'
                        '（N1／N3；退回資料組）')
    return f'停牌（tsd 與 OHLC 均無 0050 列）{len(miss)} 日：{[str(x.date()) for x in miss[:10]]}；最長連續 {len(longest)} 日 ≤ 上限 {cap}'


def forward_segment_check(panel_cache, end, root=TSD_DAILY, start=FWD_SEG_START):
    """N4：面板快取 panel_cs.npz 在 [start, end] 的每個日期與每個代號，對照 tsd 上市日 K（容差 0）：
      參考值＝該代號當日 market=twse 列的 close／open／change；沒有 twse 列而面板有值時＝該代號其他市場列的值；都沒有＝NaN。
      面板 C、O、CHG 必須逐值等於參考值（NaN＝NaN）；面板日期集合必須＝tsd 在 [start, end] 的市場日（twse 有收盤 ≥300 檔）。
      tsd 未涵蓋 end（tsd 市場日最後一日 < end）→ NotReady。回傳 dict（n_days、n_cmp、mismatch 清單…）；有不符 → dict['ok']＝False。"""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    if end < start:      # 前推區段為空（載入只到歷史段）：無可比對日，不需 tsd
        return dict(start=str(start.date()), end=str(end.date()), tsd_root=str(root), tsd_files=[], n_days=0, mismatch=[], n_cmp=0, n_mismatch=0,
                    ok=True, empty=True)
    with np.load(Path(panel_cache) / 'panel_cs.npz', allow_pickle=False) as z:
        idx = pd.DatetimeIndex(z['IDX']); cols = np.asarray(z['COLS']).astype(str)
        sel = (idx >= start) & (idx <= end)
        P = {k: z[k][sel] for k in ('C', 'O', 'CHG')}
    pdays = idx[sel]
    t, files = tsd_rows(start, end, root)
    tdays = tsd_market_days(t) if len(t) else pd.DatetimeIndex([])
    if not len(tdays) or tdays[-1] < end:
        raise NotReady(f'tsd 上市日 K（{root}）最後市場日 {tdays[-1].date() if len(tdays) else "（無）"} 未涵蓋 {end.date()}；待 tsd 更新後重跑（N4）')
    out = dict(start=str(start.date()), end=str(end.date()), tsd_root=str(root), tsd_files=[(f, sha(f)) for f in files], n_days=int(len(pdays)), mismatch=[])
    if not pdays.equals(tdays[tdays <= end]):
        out['mismatch'].append(dict(kind='dates', panel_only=[str(x.date()) for x in pdays.difference(tdays)][:10],
                                    tsd_only=[str(x.date()) for x in tdays[tdays <= end].difference(pdays)][:10]))
    ci = {c: j for j, c in enumerate(cols)}
    n_cmp = 0
    t = t.assign(code=t['code'].astype(str))
    for i, d in enumerate(pdays):
        x = t[t['date'] == d]
        tw = x[x['market'] == 'twse'].drop_duplicates('code', keep='first').set_index('code')
        ot = x[x['market'] != 'twse'].drop_duplicates('code', keep='first').set_index('code')
        com = [c for c in cols if c in tw.index]
        jj = np.array([ci[c] for c in com], int)
        has = np.zeros(len(cols), bool); has[jj] = True
        for key, col in (('C', 'close'), ('O', 'open'), ('CHG', 'change')):
            a = P[key][i].astype(float)
            b = np.full(len(cols), np.nan)
            if len(jj):
                b[jj] = pd.to_numeric(tw.loc[com, col], errors='coerce').to_numpy(float)
            fill = [j for j in np.where(~has & np.isfinite(a))[0] if cols[j] in ot.index]
            if fill:
                b[fill] = pd.to_numeric(ot.loc[cols[fill], col], errors='coerce').to_numpy(float)
            m = ~((a == b) | (np.isnan(a) & np.isnan(b)))
            n_cmp += len(a)
            for j in np.where(m)[0][:20]:
                if len(out['mismatch']) < 200:
                    out['mismatch'].append(dict(kind=key, date=str(d.date()), code=str(cols[j]), panel=None if np.isnan(a[j]) else float(a[j]),
                                                tsd=None if np.isnan(b[j]) else float(b[j])))
            if m.any() and len(out['mismatch']) >= 200:
                break
    out['n_cmp'] = n_cmp
    out['n_mismatch'] = len(out['mismatch'])
    out['ok'] = not out['mismatch']
    return out


# ================================================================ 只追加 CSV（同 v3；N13 符號連結）
def read_rows(path):
    p = Path(path)
    if not p.exists():
        return []
    with open(p, newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def append_row(path, cols, row):
    p = Path(path)
    assert p.suffix == '.csv', f'{p} 不是 .csv'
    if is_symlink(p):
        raise Refused(f'{p} 是符號連結，拒絕追加（N13）')
    new = not p.exists()
    if not new:
        if nlink(p) > 1:
            raise Refused(f'{p} 有硬連結（st_nlink={nlink(p)}），拒絕追加')
        with open(p, newline='', encoding='utf-8') as f:
            head = next(csv.reader(f), None)
        if head != list(cols):
            raise Refused(f'{p} 表頭與 v4 欄位不同（可能是舊版檔），拒絕追加')
        before = p.read_bytes()
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(p, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0), 0o644)
    with os.fdopen(fd, 'a', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(cols))
        if new:
            w.writeheader()
        w.writerow({c: row.get(c, '') for c in cols})
    if not new:
        assert p.read_bytes().startswith(before), f'{p} 追加後舊內容被改動'


def write_json_new(path, obj):
    with open(path, 'x', encoding='utf-8') as f:            # 'x'＝O_EXCL：已存在（含符號連結）即失敗
        json.dump(obj, f, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o))
    return sha(path)


# ================================================================ 實際讀到的輸入檔（manifest；同 v3）
_REC = [None]
_SKIP_PREFIX = tuple(sorted({os.path.realpath(p) + os.sep for p in (sys.prefix, sys.base_prefix, sys.exec_prefix) if p} |
                            {'/proc' + os.sep, '/dev' + os.sep, '/sys' + os.sep}))


def _audit(event, args):
    if event == 'open' and _REC[0] is not None:
        p, mode = args[0], (args[1] if len(args) > 1 else 'r')
        if isinstance(p, (str, bytes, os.PathLike)) and (mode is None or 'w' not in str(mode) and 'a' not in str(mode) and 'x' not in str(mode)):
            _REC[0].add(os.path.realpath(os.fsdecode(p)))


sys.addaudithook(_audit)


class InputRecorder:
    def __enter__(self):
        self.raw = set()
        _REC[0] = self.raw
        self._orig = pd.read_parquet
        raw = self.raw

        def rp(path, *a, **k):
            if isinstance(path, (str, os.PathLike)):
                raw.add(os.path.realpath(os.fspath(path)))
            return self._orig(path, *a, **k)
        pd.read_parquet = rp
        return self

    def __exit__(self, *exc):
        _REC[0] = None
        pd.read_parquet = self._orig
        return False

    @property
    def files(self):
        out = []
        for p in sorted(self.raw):
            if p.startswith(_SKIP_PREFIX) or p.endswith(('.py', '.pyc', '.so', '.pth')) or '/site-packages/' in p or not os.path.isfile(p):
                continue
            if p in (_real(NAV_HIST), _real(HIST_REF), _real(CODE_V4)):
                continue
            out.append(p)
        return out


def manifest_of(files):
    m = {p: sha(p) for p in sorted(files)}
    return dict(files=m, n_files=len(m), manifest_sha256=sha_text(''.join(f'{h}  {p}\n' for p, h in m.items())))


# ================================================================ ≤2026-10-22 陣列摘要（同 v3）
def _canon(a):
    a = np.ascontiguousarray(a)
    if a.dtype.kind == 'f':
        a = a.copy(); a[np.isnan(a)] = np.nan
    return a


def arr_sha(a):
    a = _canon(np.asarray(a))
    h = hashlib.sha256(f'{a.dtype.str}|{a.shape}|'.encode())
    h.update(a.tobytes())
    return h.hexdigest()


def _align_cols(cols_new, ref_cols):
    pos = {c: j for j, c in enumerate(map(str, cols_new))}
    miss = [c for c in ref_cols if c not in pos]
    extra = [c for c in map(str, cols_new) if c not in set(ref_cols)]
    return [pos.get(c) for c in ref_cols], miss, extra


def d_digest(D, ref_cols, rev_last='2026-09'):
    out, notes = {}, {}
    IDX = D['IDX']; T = len(IDX)
    idx_pos, miss, extra = _align_cols(D['COLS'], ref_cols)
    if miss:
        notes['missing_ref_codes'] = miss[:20]
        return dict(error=f'參考代號 {len(miss)} 個不在新面板：{miss[:10]}'), notes
    sel = np.array(idx_pos, int)
    out['IDX'] = arr_sha(IDX.values.astype('datetime64[ns]').astype(np.int64))
    out['COLS'] = sha_text('\n'.join(ref_cols))
    for k, v in sorted(D.items()):
        if k in ('IDX', 'COLS', 'info', 'ci', 'rate_last', 'REV', 'FIN'):
            continue
        if isinstance(v, np.ndarray):
            if v.ndim == 2 and v.shape[0] == T:
                out[k] = arr_sha(v[:, sel])
            elif v.ndim == 1 and v.shape[0] == len(D['COLS']) and v.shape[0] != T:
                out[k] = arr_sha(v[sel])
            else:
                out[k] = arr_sha(v)
        elif isinstance(v, (str, int, float, bool)):
            out[k] = str(v)
    R = D['REV']
    R = R[R.index <= pd.Period(rev_last, 'M')].reindex(columns=list(ref_cols))
    out['REV'] = sha_text('|'.join(map(str, R.index))) + ':' + arr_sha(R.to_numpy(float))
    F_ = D['FIN'].copy()
    cols = np.asarray(D['COLS']).astype(str)
    F_['code'] = cols[F_['j'].to_numpy()]
    F_ = F_[F_['code'].isin(set(ref_cols))].sort_values(['code', 'y', 'q', 'avail'], kind='stable')
    out['FIN'] = sha_text('\n'.join(f'{c},{y},{q},{a},{g!r}' for c, y, q, a, g in zip(F_['code'], F_['y'], F_['q'], F_['avail'], F_['g'])))
    if extra:
        xi = np.array([list(map(str, D['COLS'])).index(c) for c in extra], int)
        busy = [c for c, j in zip(extra, xi) if D['has'][:, j].any() or (D['MK'][:, j] != 0).any()]
        notes['extra_codes'] = len(extra)
        out['EXTRA_COLS_EMPTY'] = 'ok' if not busy else f'新增代號 ≤{IDX[-1].date()} 有價：{busy[:10]}'
    else:
        out['EXTRA_COLS_EMPTY'] = 'ok'
    return out, notes


PANEL_KEYS = ('O', 'C', 'AMT', 'CHG', 'MK')


def panel_digest(panel_cache, ref_cols, end=HIST_END):
    pc = Path(panel_cache)
    out = {}
    with np.load(pc / 'panel_cs.npz', allow_pickle=False) as z:
        idx = pd.DatetimeIndex(z['IDX']); k = int((idx <= end).sum())
        pos, miss, extra = _align_cols(np.asarray(z['COLS']).astype(str), ref_cols)
        if miss:
            return dict(error=f'參考代號 {len(miss)} 個不在新面板：{miss[:10]}')
        sel = np.array(pos, int)
        out['IDX'] = arr_sha(idx[:k].values.astype('datetime64[ns]').astype(np.int64))
        for key in PANEL_KEYS:
            out[key] = arr_sha(z[key][:k][:, sel])
        if extra:
            xi = np.array([list(np.asarray(z['COLS']).astype(str)).index(c) for c in extra], int)
            C = z['C'][:k][:, xi]
            busy = [c for c, j in zip(extra, range(len(extra))) if np.isfinite(C[:, j]).any() and (C[:, j] > 0).any()]
            out['EXTRA_COLS_EMPTY'] = 'ok' if not busy else f'新增代號 ≤{end.date()} 有價：{busy[:10]}'
        else:
            out['EXTRA_COLS_EMPTY'] = 'ok'
    with np.load(pc / 'innov.npz', allow_pickle=False) as z:
        iidx = pd.DatetimeIndex(z['IDX']); ki = int((iidx <= end).sum())
        pos, miss, _ = _align_cols(np.asarray(z['COLS']).astype(str), ref_cols)
        if miss:
            return dict(error=f'innov 缺參考代號 {miss[:10]}')
        out['innov_IDX'] = arr_sha(iidx[:ki].values.astype('datetime64[ns]').astype(np.int64))
        out['innov_A'] = arr_sha(z['A'][:ki][:, np.array(pos, int)])
    return out


def compare_digest(new, ref):
    diff = sorted(k for k in set(ref) | set(new) if ref.get(k) != new.get(k))
    return dict(equal=not diff, diff_keys=diff)


def load_hist_ref(path=HIST_REF):
    return json.load(open(path, encoding='utf-8'))


# ================================================================ 合成測試專用（同 v3）
def truncate_synth(D, end):
    IDX = D['IDX']
    t = int(np.searchsorted(IDX.values, np.datetime64(pd.Timestamp(end)), side='right'))
    T = len(IDX)
    out = {}
    for k, v in D.items():
        if k == 'IDX':
            out[k] = IDX[:t]
        elif isinstance(v, np.ndarray) and v.ndim >= 1 and v.shape[0] == T and k not in ('COLS', 'common'):
            out[k] = v[:t]
        elif k == 'FIN':
            out[k] = v[v['avail'] < t].reset_index(drop=True)
        else:
            out[k] = v
    return out
