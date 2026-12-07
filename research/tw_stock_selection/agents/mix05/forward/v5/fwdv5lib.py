#!/usr/bin/env python3
"""MIX-05 前推工具 v5 共用程式庫（FWD-04，2026-12-07；修正 MON-55 D1～D16、R13）。一律 python3 -I -B。不連網、不下單；只寫呼叫端指定的紀錄檔。
v1～v4 檔一律不改；v5 程式放在 forward/v5/（不放 forward/ 頂層：v4 的 N11 目錄掃描會把 forward/ 頂層任何未登錄 .py 視為遮蔽而拒跑，
v5 檔若放頂層會使 v4（12-31 首判的正式工具）全部 rc 5）。v5 程式以 importlib 依明確路徑載入本檔（不改 sys.path）。不含任何策略規則。

v5 相對 fwdv4lib 的修正（對應 MON-55）：
  D1  e50_fwd_check()：含息檔在凍結檔最後一日（2026-11-20）之後的每一列，日報酬 adj_t／adj_{t−1} 必須＝tsd 0050 close_t／close_{t−1}（容差 1e-9）；
      tsd 顯示當日除權息（close_{t−1}＋change_t ≠ close_t）時改核寬鬆界限（含息報酬 ≥ 價格報酬，且與 close_t／參考價相差 ≤10%）；不符 → DataError（rc 4）。
  N2＋D13 e50_ref_check()：≤凍結檔最後一日的列（日期集合與數值）＝凍結檔，且檔案位元組必須以凍結檔位元組為前綴（逐字＋其後新增列）。
  D2  segment_compare()：A5／N4 比對 C、O、CHG、H、L、VOL、AMT 七欄與 MK（上市別）。
  D5  tsd 快照：登錄時把前推區段所需的 tsd 列存成 forward/tsd_snapshot_v5_<組號>.parquet（只新建、不改；sha 入登錄），A5／N4／A6 一律對快照比對；
      現行 tsd 與快照的差異（上游事後修正）只記錄（tsd_revisions_v5.csv），不阻擋。
  D6  停牌總日數：判斷視窗內停牌總日數也不得超過 HALT_CAP＝5。
  D7  tsd 無成交列（close 非正值或 volume＝0）不算成交。
  D8  git 物件完整性：拒絕 objects/info/alternates（與 http-alternates、commondir）；讀到的每一份 HEAD／歷史內容，以 sha1("<型別> <長度>\\0"＋內容)
      逐一核對 commit → tree → blob 的物件 id；所有 ref／reflog 可達的 commit 物件也逐一重算。
  D9  git 一律以絕對路徑 /usr/bin/git 執行（核對為 root 所有、非群組／他人可寫的一般檔），子程序 PATH 固定 /usr/bin:/bin。
  D10 reflog：rev-list --all --reflog 中觸及正式紀錄、卻不是 HEAD 祖先的 commit，其紀錄內容若不被 HEAD 版本涵蓋（CSV 不是 HEAD 的前綴、JSON／快照不同、
      或 HEAD 已無此檔）→ 拒（分支倒帶）；內容被涵蓋者（amend／rebase 未改紀錄）不擋。
  D11 ohlc_check()：OHLC 檔 2026-10-23 之後的列，open／close（及 high／low）必須＝tsd 0050 當日值（容差 0）。
  D14 import_guard()：只核對實際載入的模組（MODULES，sha 必須相符），以及登錄目錄中「名稱會遮蔽可被 import 的模組」的檔（同名於登錄模組、凍結程式
      import 的名稱、標準庫或已安裝套件）；他組目錄中與上述無關的 .py 新增或修改不再擋。
  D16 讀一次、算一次：模組依「讀到的位元組」核 sha 後編譯執行；InputRecorder 對 np.load／pd.read_csv／pd.read_parquet 讀入的每一個檔只讀一次，
      以同一份位元組計算 sha 並交給解析（manifest＝實際解析的位元組）。
  R13 淺層 clone 不含錨點 b3f82215：明確訊息要求操作者加深 clone（不是紀錄缺陷）。
交易日曆來源同 v4：主＝raw/tsd_extra/daily（market=twse、有收盤 ≥300 檔）；交叉＝raw/ext_ownership/trading_days.txt（同源，N10 未修）。"""
import os, sys, io, csv, glob, json, stat, fnmatch, hashlib, subprocess, time, ast, builtins, pkgutil
import importlib.util, importlib.machinery
import math, itertools, statistics, fractions, decimal, gzip, argparse   # noqa: F401  （先載入：之後凍結模組改 sys.path 時不會再搜尋研究目錄）
from pathlib import Path
import numpy as np, pandas as pd

REPO_ROOT = Path('/home/user/-')                                  # N9：寫死
RS = REPO_ROOT / 'research' / 'tw_stock_selection'
AG = RS / 'agents'
MIX5 = AG / 'mix05'
FWD = MIX5 / 'forward'
V5DIR = FWD / 'v5'
CODE_V5 = FWD / 'CODE_v5.sha256'
OFFICIAL_TRACKER = FWD / 'forward_tracker.csv'
HIST_REF = FWD / 'hist_ref_v3.json'                               # 歷史參考摘要沿用 v3（未改；sha 入 CODE_v5）
NAV_HIST = MIX5 / 'nav_hist.csv.gz'
E50_REF_REL = '../s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
E50_REF = AG / 's75_continuous_2008_2026' / 'v2_2026-11-21' / 'e50_spliced.csv'   # N2／D1／D13：凍結含息檔（git HEAD 版本為準）
PRIMARY_CAL = RS / 'raw' / 'tsd_extra' / 'daily'
TSD_DAILY = PRIMARY_CAL
SECONDARY_CAL = RS / 'raw' / 'ext_ownership' / 'trading_days.txt'
CAL_MIN_STOCKS = 300
TPE_CLOSE_UTC = pd.Timedelta(hours=5, minutes=30)
HIST_END = pd.Timestamp('2026-10-22')
FWD_SEG_START = pd.Timestamp('2026-10-23')
HALT_CAP = 5                                                      # N1／D6：停牌上限（連續與視窗總日數；真實停牌 2025-06-11～17 為 5 日）
E50_CODE = '0050'
RATIO_TOL = 1e-9                                                  # D1：含息日報酬＝tsd 收盤比的容差
EXDAY_BOUND = 0.10                                                # D1：除權息日寬鬆界限（含息報酬與 close／參考價相差 ≤10%）
ANCHOR_COMMIT = 'b3f8221588dcfddec19391e291e47266d711d040'        # N8：FWD-02 v3 定版 commit
GIT = '/usr/bin/git'                                              # D9：寫死
GIT_PATH_ENV = '/usr/bin:/bin'
TOOL = 'v5'
# 正式紀錄（只看輸出資料夾頂層的檔名）：工作目錄必須＝HEAD，git 歷史中 JSON／快照不得改、CSV 只追加、不得刪除、不得為符號連結
RECORD_PATTERNS = ('forward_tracker.csv', 'picks_ledger.csv', 'picks_*.csv',
                   'forward_eval_v5_ledger.csv', 'forward_eval_v5_*.json', 'acceptance_v5_ledger.csv', 'acceptance_v5_*.json',
                   'inputs_registry_v5.csv', 'inputs_manifest_v5_*.json', 'tsd_snapshot_v5_*.parquet', 'tsd_revisions_v5.csv',
                   # 舊版（v2～v4）正式紀錄檔名：一併鎖定（v5 不讀不寫；只准已 commit、不得改）
                   'forward_eval_v4_ledger.csv', 'forward_eval_v4_*.json', 'acceptance_v4_ledger.csv', 'acceptance_v4_*.json',
                   'inputs_registry_v4.csv', 'inputs_manifest_v4_*.json',
                   'forward_eval_v3_ledger.csv', 'forward_eval_v3_*.json', 'acceptance_v3_ledger.csv', 'acceptance_v3_*.json',
                   'inputs_registry.csv', 'inputs_manifest_*.json', 'forward_eval_v2_ledger.csv', 'forward_eval_v2_*.json', 'acceptance_*.json')
IMMUTABLE_SUFFIX = ('.json', '.parquet')


class DataError(Exception):
    """輸入資料本身有錯：直接報錯、不寫任何列（rc 4）。"""


class Refused(Exception):
    """程序拒絕（sha 不符、鎖定、git 未 commit 等）：不寫任何結果（rc 5）。"""


class NotReady(Refused):
    """資料尚未齊備：等資料更新後重跑（rc 2）。"""


class ShallowClone(Refused):
    """R13：repo 是淺層 clone、可見歷史不含錨點：操作者須加深 clone 後重跑（rc 5；不是紀錄缺陷）。"""


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_text(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


def read_once(p):
    """D16：讀一次，回傳 (bytes, sha256)。之後一律解析這份位元組。"""
    b = Path(p).read_bytes()
    return b, sha_bytes(b)


def utc_now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


# ================================================================ 正式路徑辨識（samefile／inode；同 v4）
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


# ================================================================ D9 git 執行檔
def git_binary():
    """D9：git 一律用寫死的 /usr/bin/git；核對實際檔為一般檔、root 所有、非群組／他人可寫、位於 /usr 或 /bin 之下。"""
    try:
        rp = os.path.realpath(GIT)
        st = os.stat(rp)
    except OSError as e:
        raise Refused(f'git 執行檔 {GIT} 不存在或無法讀取（{e}）；v5 不經 PATH 尋找 git，拒跑')
    if not stat.S_ISREG(st.st_mode) or not (rp.startswith('/usr/') or rp.startswith('/bin/')):
        raise Refused(f'git 執行檔 {GIT} → {rp} 不是 /usr 或 /bin 下的一般檔，拒跑（D9）')
    if st.st_uid != 0 or (st.st_mode & 0o022):
        raise Refused(f'git 執行檔 {rp} 不是 root 所有或可被群組／他人寫入（mode {oct(st.st_mode)}），拒跑（D9）')
    return rp


# ================================================================ N7／N8／N9／N13／D8／D9／D10／R13 git 錨點（唯讀）
_GIT_READ = ('show', 'ls-files', 'ls-tree', 'log', 'rev-list', 'rev-parse', 'merge-base', 'cat-file', 'diff', 'status')


def _git_env():
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_OPTIONAL_LOCKS='0', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_SYSTEM='/dev/null',
               GIT_TERMINAL_PROMPT='0', GIT_NO_REPLACE_OBJECTS='1', LC_ALL='C', PATH=GIT_PATH_ENV)
    for k in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR'):
        env.pop(k, None)
    return env


def record_pathspecs(prefix):
    return [f':(glob){prefix}/{pat}' if prefix else f':(glob){pat}' for pat in RECORD_PATTERNS]


class GitAnchor:
    """正式紀錄的「已 commit 版本」。只執行唯讀 git 子指令；repo 根目錄固定（N9），不依輸出資料夾往上找。
    讀到的每一份內容都經物件 id 重算核對（D8）。root／anchor_commit 參數只供測試（暫存 repo）；正式程式一律用預設值。"""
    kind = 'git'

    def __init__(self, out_dir, root=REPO_ROOT, anchor_commit=ANCHOR_COMMIT):
        self.root = Path(root)
        self.out = Path(os.path.realpath(out_dir))
        self.anchor_commit = anchor_commit
        self.git = git_binary()
        self._obj = {}
        if os.path.realpath(self.root) != str(self.root):
            raise Refused(f'repo 根目錄 {self.root} 不是實際路徑（符號連結？）')
        try:
            self.prefix = self.out.relative_to(self.root).as_posix()
        except ValueError:
            raise Refused(f'{self.out} 不在寫死的 repo 根目錄 {self.root} 之下：正式紀錄以該 repo 已 commit 的版本為準，拒跑')
        if self.prefix == '.':
            self.prefix = ''
        gd = self.root / '.git'
        self.gd = gd
        if not gd.is_dir() or is_symlink(gd):
            raise Refused(f'{gd} 不是資料夾（gitfile／符號連結／不存在），拒跑')
        q = self.out
        while q != self.root:                                  # N9：forward/ 到根目錄之間不得有任何 .git
            if os.path.lexists(q / '.git'):
                raise Refused(f'{q / ".git"} 存在：輸出資料夾到 repo 根目錄 {self.root} 之間有巢狀 git repo（可能是假 repo），拒跑')
            q = q.parent
        if (gd / 'info' / 'grafts').exists():
            raise Refused(f'{gd}/info/grafts 存在（可改寫歷史外觀），拒跑')
        for alt in ('objects/info/alternates', 'objects/info/http-alternates', 'commondir'):     # D8
            if os.path.lexists(gd / alt):
                raise Refused(f'{gd / alt} 存在（物件庫可由其他位置提供同名物件），拒跑（D8）；須總監查明並移除')
        top = self._git('rev-parse', '--show-toplevel')
        agd = self._git('rev-parse', '--absolute-git-dir')
        if top.returncode != 0 or os.path.realpath(top.stdout.decode().strip()) != str(self.root) or \
                os.path.realpath(agd.stdout.decode().strip()) != os.path.realpath(gd):
            raise Refused(f'git rev-parse 結果（{top.stdout.decode().strip()}｜{agd.stdout.decode().strip()}）不是寫死的 repo 根目錄 {self.root}，拒跑')
        fmt = self._git('rev-parse', '--show-object-format').stdout.decode().strip() or 'sha1'
        if fmt not in ('sha1', 'sha256'):
            raise Refused(f'未知的 git 物件格式 {fmt!r}，拒跑')
        self.algo = fmt
        p = self._git('rev-parse', '--verify', 'HEAD^{commit}')
        if p.returncode != 0:
            raise Refused(f'git HEAD 無 commit（{self.root}），無法核對已 commit 版本，拒跑')
        self.head_commit = p.stdout.decode().strip()
        self.shallow = (gd / 'shallow').exists()
        if self.anchor_commit is not None:
            have = self._git('cat-file', '-e', f'{self.anchor_commit}^{{commit}}').returncode == 0
            if not have and self.shallow:
                raise ShallowClone(self._shallow_msg('可見歷史中沒有錨點 commit 物件'))
            if not have:
                raise Refused(f'repo 中沒有錨點 commit {self.anchor_commit[:12]}（不是淺層 clone：歷史被換或 repo 不對），拒跑；須總監查明')
            a = self._git('merge-base', '--is-ancestor', self.anchor_commit, 'HEAD')
            if a.returncode != 0:
                if self.shallow:
                    raise ShallowClone(self._shallow_msg('錨點 commit 物件存在，但淺層邊界（.git/shallow）使它不再是 HEAD 的祖先') +
                                       '；若不是新 clone，.git/shallow 可能被改動，須總監查明')
                raise Refused(f'HEAD {self.head_commit[:12]} 的祖先不含錨點 commit {self.anchor_commit[:12]}（detached／分支被換），拒跑')
        # D8：所有 ref 與 reflog 可達的 commit 物件逐一重算 id
        allc = self._git('rev-list', '--all', '--reflog', 'HEAD').stdout.decode().split()
        self._verify_ids([(c, 'commit') for c in allc])
        specs = record_pathspecs(self.prefix)
        refc = set(self._git('rev-list', '--all', '--', *specs).stdout.decode().split())
        headc = set(self._git('rev-list', 'HEAD', '--', *specs).stdout.decode().split())
        stray = sorted(refc - headc)
        if stray:
            raise Refused(f'git 中有觸及正式紀錄、卻不是 HEAD 祖先的 commit {[c[:12] for c in stray[:5]]}（分支／detached HEAD／stash／遠端另寫紀錄），拒跑；'
                          '須總監查明（不得以切換分支繞過已 commit 的紀錄）')
        self.reflog_only = sorted(set(self._git('rev-list', '--all', '--reflog', '--', *specs).stdout.decode().split()) - refc - headc)
        self.reflog_checked = False

    def _shallow_msg(self, why):
        return (f'R13：repo {self.root} 是淺層 clone（.git/shallow 存在），{why}（錨點 {self.anchor_commit[:12]}，FWD-02 定版）。'
                '這不是正式紀錄的缺陷，而是 clone 深度不足：請操作者在 repo 根目錄執行 git fetch --deepen=500 origin（或 git fetch --shallow-since=2026-11-20 origin），'
                f'再以 git merge-base --is-ancestor {self.anchor_commit[:12]} HEAD 確認（回傳 0）後重跑同一指令；v5 程式只做唯讀 git，不會代為 fetch')

    def _git(self, *args, input=None):
        assert args[0] in _GIT_READ, f'只准唯讀 git 指令：{args[0]}'
        return subprocess.run([self.git, '--no-optional-locks', '--no-replace-objects', '-c', 'core.quotePath=false', '-c', 'core.fsmonitor=false',
                               f'--git-dir={self.root / ".git"}', f'--work-tree={self.root}', '-C', str(self.root), *args],
                              capture_output=True, env=_git_env(), timeout=600, input=input)

    # ---------------- D8 物件讀取與 id 重算
    def _hash(self, typ, data):
        h = hashlib.new(self.algo)
        h.update(f'{typ} {len(data)}\0'.encode() + data)
        return h.hexdigest()

    def _verify_ids(self, pairs):
        """pairs＝[(物件 id, 預期型別)]。以 cat-file --batch 一次讀出，重算 id 核對；回傳 {id: bytes}。不符／缺 → Refused。"""
        need = [(i, t) for i, t in pairs if i not in self._obj]
        if need:
            ids = list(dict.fromkeys(i for i, _ in need))
            p = self._git('cat-file', '--batch', input=('\n'.join(ids) + '\n').encode())
            if p.returncode != 0:
                raise Refused(f'git cat-file --batch 失敗（{p.stderr.decode(errors="replace")[:200]}），拒跑')
            buf, pos = p.stdout, 0
            for i in ids:
                nl = buf.index(b'\n', pos)
                hdr = buf[pos:nl].decode().split()
                pos = nl + 1
                if len(hdr) != 3:
                    raise Refused(f'git 物件 {i[:12]} 讀不到（{" ".join(hdr)}），拒跑（D8）')
                typ, n = hdr[1], int(hdr[2])
                data = buf[pos:pos + n]
                pos += n + 1
                if self._hash(typ, data) != i:
                    raise Refused(f'git 物件 {i[:12]}（{typ}）內容重算的 id 為 {self._hash(typ, data)[:12]}，與物件名稱不符：物件庫被改動，拒跑（D8）；須總監查明')
                self._obj[i] = (typ, data)
        out = {}
        for i, t in pairs:
            typ, data = self._obj[i]
            if typ != t:
                raise Refused(f'git 物件 {i[:12]} 型別 {typ} 不是預期的 {t}，拒跑（D8）')
            out[i] = data
        return out

    def _tree_entries(self, tid):
        data = self._verify_ids([(tid, 'tree')])[tid]
        hl = 20 if self.algo == 'sha1' else 32
        out, pos = {}, 0
        while pos < len(data):
            sp = data.index(b' ', pos); nul = data.index(b'\0', sp)
            mode = data[pos:sp].decode(); name = data[sp + 1:nul].decode('utf-8', 'surrogateescape')
            out[name] = (mode, data[nul + 1:nul + 1 + hl].hex())
            pos = nul + 1 + hl
        return out

    def _resolve_commit(self, rev):
        if len(rev) in (40, 64) and all(c in '0123456789abcdef' for c in rev):
            cid = rev
        else:
            p = self._git('rev-parse', '--verify', f'{rev}^{{commit}}')
            if p.returncode != 0:
                return None
            cid = p.stdout.decode().strip()
        data = self._verify_ids([(cid, 'commit')])[cid]
        return cid, data

    def entry(self, rev, relpath):
        """D8：rev 中 relpath 的 (mode, blob bytes)；逐層核對 commit／tree／blob 物件 id。不存在 → (None, None)。"""
        rc = self._resolve_commit(rev)
        if rc is None:
            return None, None
        _, cdata = rc
        first = cdata.split(b'\n', 1)[0].decode()
        if not first.startswith('tree '):
            raise Refused(f'commit {rev[:12]} 物件格式不符（第一行 {first[:40]}），拒跑（D8）')
        tid = first[5:].strip()
        parts = [x for x in relpath.split('/') if x]
        for k, part in enumerate(parts):
            ents = self._tree_entries(tid)
            if part not in ents:
                return None, None
            mode, oid = ents[part]
            if k < len(parts) - 1:
                if mode != '40000':
                    return None, None
                tid = oid
            else:
                if mode == '40000':
                    return None, None
                if mode == '160000':
                    return mode, None
                return mode, self._verify_ids([(oid, 'blob')])[oid]
        return None, None

    def rel(self, name):
        return f'{self.prefix}/{name}' if self.prefix else name

    def show(self, rev, relpath):
        return self.entry(rev, relpath)[1]

    def head(self, name):
        return self.show(self.head_commit, self.rel(name))

    def head_path(self, path):
        r = Path(os.path.realpath(path)).relative_to(self.root).as_posix()
        return self.show(self.head_commit, r)

    def head_mode(self, name):
        return self.entry(self.head_commit, self.rel(name))[0]

    def names_ever(self):
        p = self._git('log', '--all', '--reflog', '--full-history', '-z', '--format=', '--name-only', '--', f'{self.prefix}/' if self.prefix else '.')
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
        """--full-history：觸及該檔的每個 commit 與其每個父（實際父）。由舊到新：[(commit, 內容 or None, [(父, 父內容 or None)])]。"""
        p = self._git('log', '--full-history', '--format=%H %P', '--', f':(literal){self.rel(name)}')
        out = []
        for line in reversed(p.stdout.decode().splitlines()):
            cs = line.split()
            if not cs:
                continue
            c, parents = cs[0], cs[1:]
            _, cdata = self._resolve_commit(c)
            real_par = [ln[7:].strip() for ln in cdata.decode('utf-8', 'replace').split('\n\n', 1)[0].split('\n') if ln.startswith('parent ')]
            if not set(parents) <= set(real_par) and not self.shallow:
                raise Refused(f'git log 回報的父 commit 與 commit {c[:12]} 物件內容不符，拒跑（D8）')
            out.append((c[:12], self.show(c, self.rel(name)), [(q[:12], self.show(q, self.rel(name))) for q in parents]))
        return out

    def history(self, name):
        return [(c, b) for c, b, _ in self.edges(name)]

    def reflog_check(self, names):
        """D10：只在 reflog 可見（不在任何 ref、也不是 HEAD 祖先）且觸及紀錄的 commit：其紀錄內容必須被 HEAD 版本涵蓋，否則拒（分支倒帶）。"""
        bad = []
        for c in self.reflog_only:
            for n in sorted(names):
                b = self.show(c, self.rel(n))
                if b is None:
                    continue
                h = self.head(n)
                if h is None:
                    bad.append(f'{n}（reflog commit {c[:12]} 有、HEAD 沒有）')
                elif n.endswith(IMMUTABLE_SUFFIX) and h != b:
                    bad.append(f'{n}（reflog commit {c[:12]} 的內容與 HEAD 不同）')
                elif n.endswith('.csv') and not h.startswith(b):
                    bad.append(f'{n}（reflog commit {c[:12]} 的內容不是 HEAD 版本的前綴）')
        self.reflog_checked = True
        if bad:
            raise Refused('D10：reflog 顯示曾 commit 的正式紀錄已不在目前分支（分支倒帶／reset／改寫歷史）：' + '；'.join(bad[:6]) +
                          '。正式紀錄只准追加；須總監查明並在 ERRATA 揭露（reflog 過期前所有 v5 正式執行都會拒跑）')
        return len(self.reflog_only)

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

    def reflog_check(self, names):
        return 0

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
    """正式紀錄核對：每個紀錄檔 (a) 工作目錄內容＝HEAD；(b) 歷史中每一個 commit－父邊：JSON／快照不改、CSV 只追加、不得刪；(c) 無硬連結；
    (d) N13：不是符號連結；(e) D10：reflog 中被倒帶的紀錄 → 拒。回傳 {檔名: sha}。"""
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
                elif n.endswith(IMMUTABLE_SUFFIX) and b != pb:
                    bad.append(f'{n}：在提交 {c} 內容被改（相對父 {q}；JSON／快照只新建、不得改）')
                elif n.endswith('.csv') and not b.startswith(pb):
                    bad.append(f'{n}：在提交 {c} 不是只追加（相對父 {q}）')
        if w is not None:
            ok[n] = sha_bytes(w)
    if bad:
        raise Refused(f'正式紀錄與 git 已 commit 版本不符（{anchor.desc()}）：' + '；'.join(bad[:8]) + ('…' if len(bad) > 8 else '') +
                      '。正式紀錄以 git 已 commit 的版本為準：請總監先 commit 上一次的輸出（或查明改動）再跑')
    anchor.reflog_check(names)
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


# ================================================================ N11／D14／D16 依明確路徑載入模組（讀到的位元組核 sha 後執行）
MODULES = {'fwdv5lib': 'forward/v5/fwdv5lib.py', 'loader_v5': 'forward/v5/loader_v5.py', 'mix05lib': 'mix05lib.py', 'mix04lib_copy': 'mix04lib_copy.py',
           'mix02_mixlib_copy': 'mix02_mixlib_copy.py', 'forward_eval': 'forward_eval.py', 'swinglib': '../swing02/swinglib.py',
           'cslib': '../o_ext_canslim_xs/cslib.py', 'longlib': '../long_base_v3/longlib.py',
           'monthly_check_v5': 'forward/v5/monthly_check_v5.py', 'forward_eval_v5': 'forward/v5/forward_eval_v5.py',
           'picks_snapshot_v5': 'forward/v5/picks_snapshot_v5.py', 'acceptance_check_v5': 'forward/v5/acceptance_check_v5.py',
           'register_inputs_v5': 'forward/v5/register_inputs_v5.py'}
FROZEN_ORDER = ('longlib', 'cslib', 'swinglib', 'mix02_mixlib_copy', 'mix04lib_copy', 'mix05lib', 'forward_eval')
DATA_DEPS = ['PREREG.txt', 'nav_hist.csv.gz', 'forward/hist_ref_v3.json', E50_REF_REL]
GUARD_DIRS = (V5DIR, FWD, MIX5, AG / 'swing02', AG / 'o_ext_canslim_xs', AG / 'long_base_v3')
_IMPORTABLE = tuple(sorted(set(importlib.machinery.all_suffixes()) | {'.pyc', '.pyo', '.pyw', '.so', '.pyd'}))
_LOADED_SHA = {}          # D16：模組名稱 → 實際編譯執行的位元組 sha


def read_code(path=None):
    return read_code_sha(path)[0]


def read_code_sha(path=None):
    """D16：CODE 檔讀一次，回傳 ({相對路徑: sha}, CODE 檔本身 sha)。"""
    p = Path(path or CODE_V5)
    if not p.exists():
        raise Refused(f'{p} 不存在：v5 程式尚未定版，拒絕寫入')
    b, h = read_once(p)
    out = {}
    for line in b.decode('utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        hh, f = line.split()[:2]
        out[f] = hh
    return out, h


def _real(p):
    return os.path.realpath(str(p))


def _imported_names(src):
    names = set()
    try:
        t = ast.parse(src)
    except SyntaxError:
        return names
    for n in ast.walk(t):
        if isinstance(n, ast.Import):
            names |= {a.name.split('.')[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            names.add(n.module.split('.')[0])
    return names


_SHADOW_CACHE = {}


def shadow_names():
    """D14：會被遮蔽的名稱＝登錄模組名稱＋登錄模組 import 的頂層名稱＋標準庫＋內建＋目前 sys.path（登錄目錄除外）可 import 的頂層模組。"""
    if 'n' in _SHADOW_CACHE:
        return _SHADOW_CACHE['n']
    names = set(MODULES) | set(sys.stdlib_module_names) | set(sys.builtin_module_names)
    for rel in MODULES.values():
        p = MIX5 / rel
        if p.exists():
            names |= _imported_names(p.read_bytes())
    guard = {_real(d) for d in GUARD_DIRS}
    paths = [x for x in sys.path if x and _real(x) not in guard]
    names |= {m.name for m in pkgutil.iter_modules(paths)}
    _SHADOW_CACHE['n'] = names
    return names


def import_guard(code_file=None):
    """N11＋D14：(a) MODULES 中每個登錄模組的檔存在、非符號連結、sha＝CODE_v5 登記；(b) 登錄目錄頂層中，名稱（去副檔名）會遮蔽可被 import 的模組
    （shadow_names）而不是該登錄檔本身的 .py／.pyc／.so、套件資料夾（含 __init__）、符號連結 → 拒；(c) sys.pycache_prefix 所指路徑不得存在。
    與遮蔽無關的檔（例如他組新增的研究程式）不擋。回傳掃描的檔數。"""
    exp = read_code(code_file or CODE_V5)
    bad, n = [], 0
    pp = getattr(sys, 'pycache_prefix', None)
    if not pp:
        bad.append('sys.pycache_prefix 未設定（v5 程式一律在第一行設定）')
    elif os.path.lexists(pp):
        bad.append(f'sys.pycache_prefix 所指路徑 {pp} 存在（可預放 .pyc），拒跑')
    reg = {}
    for name, rel in MODULES.items():
        p = MIX5 / rel
        if is_symlink(p):
            bad.append(f'登錄模組 {rel} 是符號連結'); continue
        if not p.is_file():
            bad.append(f'登錄模組 {rel} 不存在'); continue
        if exp.get(rel) is None:
            bad.append(f'登錄模組 {rel} 未列在 CODE_v5'); continue
        if sha(p) != exp[rel]:
            bad.append(f'登錄模組 {rel} sha 與 CODE_v5 登記不符')
        reg[_real(p)] = name
    sn = shadow_names()
    for d in GUARD_DIRS:
        try:
            ents = sorted(os.listdir(d))
        except OSError as e:
            bad.append(f'無法列出登錄目錄 {d}：{e}'); continue
        for e in ents:
            p = Path(d) / e
            stem = e.split('.')[0]
            if p.is_dir() and not is_symlink(p):
                if stem in sn and any(x.startswith('__init__.') or x == '__init__' for x in os.listdir(p)):
                    bad.append(f'登錄目錄 {d} 下有套件資料夾 {e}/（含 __init__），名稱會遮蔽模組 {stem}')
                continue
            if not e.endswith(_IMPORTABLE) and not is_symlink(p):
                continue
            n += 1
            if stem not in sn:
                continue
            rp = _real(p)
            if is_symlink(p):
                bad.append(f'{p} 是符號連結，名稱會遮蔽模組 {stem}')
            elif reg.get(rp) != stem or not e.endswith('.py'):
                bad.append(f'{p}：名稱會遮蔽可被 import 的模組 {stem}，且不是該模組的登錄檔')
    if bad:
        raise Refused('import 防護（N11／D14）不符：' + '；'.join(bad[:10]) + ('…' if len(bad) > 10 else ''))
    return n


def exec_module_bytes(name, path, expect_sha=None):
    """D16：讀一次原始碼位元組 → 核 sha（有登記值時）→ 以同一份位元組編譯執行。回傳模組。"""
    path = _real(path)
    b, h = read_once(path)
    if expect_sha is not None and h != expect_sha:
        raise Refused(f'模組 {name}（{path}）sha {h[:16]}… 與 CODE_v5 登記 {str(expect_sha)[:16]}… 不符，拒絕載入')
    m = type(sys)(name)
    m.__file__ = path
    m.__loader__ = None
    m.__spec__ = importlib.util.spec_from_loader(name, loader=None, origin=path)
    m.__builtins__ = builtins
    sys.modules[name] = m
    try:
        exec(compile(b, path, 'exec', dont_inherit=True), m.__dict__)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    _LOADED_SHA[name] = h
    return m


def load_module(name, path=None):
    """依明確路徑載入（不經 sys.path）；已載入且路徑相同 → 直接回傳。登錄模組依 CODE_v5 核 sha 後才執行（D16）。"""
    path = _real(path or (MIX5 / MODULES[name]))
    m = sys.modules.get(name)
    if m is not None:
        if _real(getattr(m, '__file__', '') or '') != path:
            raise Refused(f'模組 {name} 已自 {getattr(m, "__file__", None)} 載入，不是 {path}')
        return m
    exp = None
    if name in MODULES and path == _real(MIX5 / MODULES[name]) and CODE_V5.exists():
        exp = read_code().get(MODULES[name])
    return exec_module_bytes(name, path, exp)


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


def verify_code(script_path, code_file=None, official=False, anchor=None, script_sha=None):
    """CODE_v5 核對（N11／D14／D16）：
      (1) 正在執行的程式 realpath＝forward/v5/ 正式檔、sha 相符（script_sha＝主程式啟動時讀到的位元組 sha）；
      (2) 已載入的登錄模組 __file__＝登錄路徑、實際執行的位元組 sha（_LOADED_SHA）＝登記；
      (3) sys.modules 中位在 research/ 下卻未登錄的模組 → 拒；(4) DATA_DEPS 與 PREREG.sha256；(5) 正式模式：__main__＝正式程式、-I、已 commit；
      (6) import_guard。"""
    cf = Path(code_file) if code_file else CODE_V5
    exp, code_sha = read_code_sha(cf)
    bad = []
    sp = _real(script_path)
    name = Path(sp).name
    key = f'forward/v5/{name}'
    if sp != _real(MIX5 / key):
        bad.append(f'執行檔 {sp} 不是正式路徑 {MIX5 / key}')
    got = script_sha or sha(sp)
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
            else:
                h = _LOADED_SHA.get(mn) or sha(rf)
                if exp.get(rel) != h:
                    bad.append(f'模組 {mn}（{rel}）執行的位元組 sha {h[:16]}… 與登記 {str(exp.get(rel))[:16]}… 不符')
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
        if code_file is not None and not is_same_file(code_file, CODE_V5):
            bad.append('正式模式不接受替代 CODE 檔')
        if anchor is not None and anchor.kind == 'git':
            for rel in sorted(set(exp) | {'forward/CODE_v5.sha256'}):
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
        raise Refused('程式或依賴檔核對不符（CODE_v5.sha256／實際 import 的模組／N11／D14），拒寫：' + '；'.join(bad[:10]))
    return dict(code_v5_sha256=code_sha, script_sha256=got, prereg_sha256=prereg, modules_verified=sorted(loaded))


# ================================================================ 交易日曆（同 v4；檔案讀一次）
def _cal_from_list(dates, src, file_sha=''):
    idx = pd.DatetimeIndex(sorted(dates))
    return dict(dates=idx, src=str(src), sha=sha_text('\n'.join(d.strftime('%Y-%m-%d') for d in idx)), file_sha=file_sha,
                first=str(idx[0].date()) if len(idx) else '', last=str(idx[-1].date()) if len(idx) else '')


def load_calendar_file(path):
    p = Path(path)
    b, h = read_once(p)
    txt = b.decode('utf-8').splitlines()
    vals = [x.strip() for x in txt if x.strip()]
    if vals and vals[0].lower().startswith('date'):
        df = pd.read_csv(io.BytesIO(b), dtype=str, keep_default_na=False)
        vals = [x.strip() for x in df['date']]
        if any(v == '' for v in vals):
            raise DataError(f'日曆檔 {p} 有空白日期')
    try:
        d = pd.to_datetime(pd.Series(vals), format='%Y-%m-%d')
    except (ValueError, TypeError) as e:
        raise DataError(f'日曆檔 {p} 有無法解析的日期：{e}')
    if d.duplicated().any():
        raise DataError(f'日曆檔 {p} 有重複日期：{sorted(set(d[d.duplicated()].dt.strftime("%Y-%m-%d")))[:5]}')
    return _cal_from_list(list(d), p, h)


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


# ================================================================ 嚴格讀檔（同 v4；可讀 bytes）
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


# ================================================================ N2／D13 含息檔歷史段＝凍結檔（位元組前綴）
def load_e50_ref(anchor=None, ref_path=None):
    """凍結含息檔參考：預設＝git HEAD 中的 e50_spliced.csv（物件 id 經 D8 核對；HEAD 版本 sha＝CODE_v5 登記）；ref_path 只限測試。
    回傳 (DataFrame, 原始位元組, 說明)。"""
    if ref_path is not None:
        b, _ = read_once(ref_path)
        return read_strict(ref_path, ['adj'], data=b), b, f'測試參考 {ref_path}'
    an = anchor if (anchor is not None and anchor.kind == 'git') else GitAnchor(FWD)
    b = an.head_path(E50_REF)
    if b is None:
        raise Refused(f'git HEAD 中沒有 {E50_REF}，無法核對含息檔歷史（N2）')
    exp = read_code().get(E50_REF_REL)
    if sha_bytes(b) != exp:
        raise Refused(f'git HEAD 的 e50_spliced.csv sha {sha_bytes(b)[:16]}… 與 CODE_v5 登記 {str(exp)[:16]}… 不符')
    return read_strict(E50_REF, ['adj'], data=b, label='HEAD:e50_spliced.csv'), b, f'{an.desc()}:e50_spliced.csv（sha {sha_bytes(b)[:12]}）'


def e50_hist_check(e50, ref, end=HIST_END):
    """N2（同 v4）：含息檔 ≤end 的列（日期集合、含息值）必須與參考完全相同；不符 → DataError（rc 4）。"""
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


def e50_ref_check(e50, ref, raw, ref_raw):
    """N2＋D13：(a) 含息檔 ≤凍結檔最後一日的列（日期集合與數值）＝凍結檔（N2 的終點由 10-22 延到凍結檔最後一日 2026-11-20）；
    (b) 含息檔的位元組必須以凍結檔的位元組為前綴（延伸含息檔＝e50_spliced.csv 原檔逐字＋其後新增列）。不符 → DataError（rc 4）。"""
    end = ref.index[-1]
    msg = e50_hist_check(e50, ref, end)
    ok = raw.startswith(ref_raw) and (ref_raw.endswith(b'\n') or len(raw) == len(ref_raw) or raw[len(ref_raw):len(ref_raw) + 1] in (b'\n', b'\r'))
    if not ok:
        k = next((i for i, (x, y) in enumerate(zip(raw, ref_raw)) if x != y), min(len(raw), len(ref_raw)))
        ln = raw[:k].count(b'\n') + 1
        raise DataError(f'0050 含息檔不是「凍結 e50_spliced.csv 原檔逐字＋其後新增列」：第 {ln} 行（位元組 {k}）起與凍結檔不同'
                        f'（D13：資料組須以凍結檔位元組原樣開頭，只在檔尾追加 {end.date()} 之後的列；數值相同但格式不同也不接受）')
    return msg + f'；位元組前綴＝凍結檔（{len(ref_raw)} bytes，D13）'


# ================================================================ tsd 上市日 K（N1、N4、D1、D2、D5、D7、D11）
TSD_COLS = ('date', 'code', 'market', 'open', 'high', 'low', 'close', 'change', 'volume', 'amount')


def _months(a, b):
    return pd.period_range(pd.Timestamp(a).to_period('M'), pd.Timestamp(b).to_period('M'), freq='M')


def tsd_files(a, b, root=TSD_DAILY):
    return [Path(root) / f'{per.year}' / f'{per.year}-{per.month:02d}.parquet' for per in _months(a, b)]


def tsd_rows(a, b, root=TSD_DAILY, columns=TSD_COLS, codes=None, with_sha=False):
    """tsd_extra/daily 中 [a, b] 的列（讀涵蓋月份的 YYYY/YYYY-MM.parquet；每檔讀一次、以同一份位元組算 sha，D16）。
    回傳 (DataFrame, 讀到的檔清單) 或 with_sha 時 (DataFrame, [(檔, sha)])。"""
    parts, files = [], []
    for f in tsd_files(a, b, root):
        if f.exists():
            raw, h = read_once(f)
            x = pd.read_parquet(io.BytesIO(raw), columns=list(columns))
            x['date'] = pd.to_datetime(x['date'].astype(str).str.slice(0, 10), format='%Y-%m-%d')
            x = x[(x['date'] >= pd.Timestamp(a)) & (x['date'] <= pd.Timestamp(b))]
            if codes is not None:
                x = x[x['code'].astype(str).isin(set(codes))]
            parts.append(x); files.append((str(f), h) if with_sha else str(f))
    if not parts:
        return pd.DataFrame(columns=list(columns)), files
    return pd.concat(parts, ignore_index=True), files


def tsd_market_days(df):
    x = df[(df['market'] == 'twse') & pd.to_numeric(df['close'], errors='coerce').gt(0)]
    cnt = x['date'].value_counts()
    return pd.DatetimeIndex(sorted(cnt[cnt >= CAL_MIN_STOCKS].index))


def traded_mask(df):
    """D7：有成交＝close 為正且 volume 為正（tsd 的無成交列 close＝NaN、volume＝0 不算）。"""
    c = pd.to_numeric(df['close'], errors='coerce')
    if 'volume' in df.columns:
        v = pd.to_numeric(df['volume'], errors='coerce')
        return c.gt(0) & v.gt(0)
    return c.gt(0)


class TsdSource:
    """tsd 來源：live＝raw/tsd_extra/daily（或測試資料夾）；snapshot＝登錄時存下的快照（D5）。統一提供 rows(a, b)、market_days(a, b)、desc。"""

    def __init__(self, root=None, snapshot=None):
        self.root = Path(root) if root is not None else None
        self.snap = snapshot                     # dict(df=…, market_days=DatetimeIndex, start, end, file, sha256)
        self.files = []
        self._cache = {}

    def rows(self, a, b):
        a, b = pd.Timestamp(a), pd.Timestamp(b)
        if self.snap is not None:
            df = self.snap['df']
            return df[(df['date'] >= a) & (df['date'] <= b)]
        if (a, b) not in self._cache:
            t, fs = tsd_rows(a, b, self.root, with_sha=True)
            self.files += [x for x in fs if x not in self.files]
            self._cache[(a, b)] = t
        return self._cache[(a, b)]

    def changed_files(self):
        """D15／N6：本次讀過的現行 tsd 檔，現在 sha 已不同者。"""
        return [f for f, h in self.files if not Path(f).exists() or sha(f) != h]

    def market_days(self, a, b, t=None):
        a, b = pd.Timestamp(a), pd.Timestamp(b)
        if self.snap is not None:
            md = self.snap['market_days']
            return md[(md >= a) & (md <= b)]
        t = self.rows(a, b) if t is None else t
        return tsd_market_days(t) if len(t) else pd.DatetimeIndex([])

    def covers(self, b):
        if self.snap is not None:
            return pd.Timestamp(b) <= self.snap['end']
        return True

    @property
    def desc(self):
        if self.snap is not None:
            return f'tsd 快照 {Path(self.snap["file"]).name}（sha {self.snap["sha256"][:12]}，{self.snap["start"].date()}～{self.snap["end"].date()}）'
        return f'tsd 上市日 K（{self.root}）'


def live_tsd(root=None):
    return TsdSource(root=root if root is not None else TSD_DAILY)


def e50_rows_check(e50, cal, d, pd_=None, ohlc=None, root=TSD_DAILY, cap=HALT_CAP, lookback=261):
    """N1＋N3＋D6＋D7（機械規則，monthly_check_v5 強制）：
      視窗 W＝市場日曆中 [w0, d]，w0＝（上月判斷日 pd_，沒有則 d）往回第 lookback 個市場交易日（含）；另加 d 之後、含息檔下一列之前的市場交易日。
      (a) W 內含息檔缺列的每一日：tsd 上市日 K（任一市場）有 0050「有成交」列（D7：close＞0 且 volume＞0）、或 OHLC 檔有該日 → 缺漏 → DataError（rc 4）。
      (a2) 缺列日不是 tsd 市場日（tsd 未更新到該日）→ NotReady（rc 2）。
      (b) 其餘缺列＝停牌；連續停牌超過 cap 個市場交易日、或 W 內停牌總日數超過 cap（D6）→ DataError（rc 4）。"""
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
    t, _ = tsd_rows(miss[0], miss[-1], root, columns=('date', 'code', 'market', 'close', 'volume'))
    t = t[t['date'].isin(miss)] if len(t) else t
    traded = set(pd.DatetimeIndex(t.loc[(t['code'].astype(str) == E50_CODE) & traded_mask(t), 'date'])) if len(t) else set()
    if ohlc is not None:
        traded |= set(ohlc.index)
    bad = [x for x in miss if x in traded]
    if bad:
        raise DataError(f'0050 含息檔缺 {len(bad)} 個市場交易日 {[str(x.date()) for x in bad[:8]]}，但 tsd 上市日 K（有成交列）或 OHLC 檔有 0050 當日列 → 資料缺漏、不是停牌'
                        '（N1；退回資料組補列）')
    mdays = set(tsd_market_days(t)) if len(t) else set()
    unc = [x for x in miss if x not in mdays]
    if unc:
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
    if len(miss) > cap:
        raise DataError(f'0050 含息檔在判斷視窗 [{w0.date()}, {d.date()}] 內共 {len(miss)} 個市場交易日無列（{len(runs)} 段：'
                        f'{[f"{r[0].date()}～{r[-1].date()}" for r in runs[:5]]}），超過停牌總日數上限 {cap} 日 → 視為資料缺漏（D6；退回資料組）')
    return f'停牌（tsd 無 0050 有成交列、OHLC 也無）{len(miss)} 日：{[str(x.date()) for x in miss[:10]]}；最長連續 {len(longest)} 日、總日數 {len(miss)} ≤ 上限 {cap}'


def _e50_tsd(src, a, b):
    t = src.rows(a, b)
    t = t[(t['code'].astype(str) == E50_CODE) & (t['market'] == 'twse')]
    t = t[traded_mask(t)].drop_duplicates('date', keep='first').set_index('date').sort_index()
    return t


def e50_fwd_check(e50, ref_last, src, tol=RATIO_TOL, bound=EXDAY_BOUND):
    """D1：含息檔在 ref_last（凍結檔最後一日）之後的每一列 x（前一列 p）：
      - x 不是 tsd 市場日 → NotReady（rc 2，等 tsd）；x 或 p 在 tsd 沒有 0050 有成交列（twse）→ DataError（含息檔在無成交日有列）；
      - tsd 當日非除權息（|close_p＋change_x − close_x| ≤ 1e-6）：|adj_x／adj_p − close_x／close_p| ≤ tol，否則 DataError（rc 4）；
      - 除權息日（tsd 顯示 close_p＋change_x ≠ close_x）：不做 1e-9 比對，改核 adj_x／adj_p ≥ close_x／close_p − tol 且
        |（adj_x／adj_p）÷（close_x／（close_x − change_x））− 1| ≤ bound（10%），否則 DataError。回傳說明。"""
    s = e50['adj']
    rows = s.index[s.index > ref_last]
    if not len(rows):
        return f'含息檔無凍結檔最後一日 {pd.Timestamp(ref_last).date()} 之後的列（D1 無需比對）'
    prev = s.index[s.index <= ref_last]
    if not len(prev):
        raise DataError(f'0050 含息檔沒有 ≤{pd.Timestamp(ref_last).date()} 的列，無法核對日報酬（D1）')
    if not src.covers(rows[-1]):
        raise NotReady(f'{src.desc} 未涵蓋含息檔最後一日 {rows[-1].date()}（D1）')
    a = prev[-1]
    md = src.market_days(a, rows[-1])
    unc = [x for x in rows if x not in md]
    if unc:
        raise NotReady(f'0050 含息檔有 {[str(x.date()) for x in unc[:5]]} 的列，但 {src.desc} 尚無這些日期的市場資料，無法核對日報酬；待 tsd 更新後重跑（D1）')
    t = _e50_tsd(src, a, rows[-1])
    allp = [a] + list(rows)
    notr = [x for x in allp if x not in t.index]
    if notr:
        raise DataError(f'0050 含息檔在 {[str(x.date()) for x in notr[:5]]} 有列，但 {src.desc} 沒有 0050 當日有成交列（twse）→ 含息檔與 tsd 不符（D1；退回資料組）')
    bad, exd = [], []
    for p, x in zip(allp[:-1], allp[1:]):
        re_ = float(s[x]) / float(s[p])
        cp, cx, ch = float(t.loc[p, 'close']), float(t.loc[x, 'close']), float(t.loc[x, 'change'])
        rt = cx / cp
        ex = (not np.isfinite(ch)) or abs(cp + ch - cx) > 1e-6
        if not ex:
            if abs(re_ - rt) > tol:
                bad.append(f'{x.date()}（含息日報酬 {re_:.10f}、tsd 收盤比 {rt:.10f}，差 {re_ - rt:+.2e}）')
        else:
            refp = cx - ch if np.isfinite(ch) else np.nan
            if not (np.isfinite(refp) and refp > 0):
                bad.append(f'{x.date()}（tsd 0050 漲跌價差缺值，無法核對除權息日）')
            elif re_ < rt - tol or abs(re_ / (cx / refp) - 1) > bound:
                bad.append(f'{x.date()}（除權息日：含息日報酬 {re_:.6f}、tsd 收盤比 {rt:.6f}、收盤÷參考價 {cx / refp:.6f}，超出界限 {bound:.0%}）')
            else:
                exd.append(str(x.date()))
    if bad:
        raise DataError(f'0050 含息檔 {pd.Timestamp(ref_last).date()} 之後有 {len(bad)} 日的日報酬與 {src.desc} 0050 收盤比不符：' + '；'.join(bad[:5]) +
                        '（D1；退回資料組）')
    return (f'{rows[0].date()}～{rows[-1].date()} 共 {len(rows)} 列日報酬＝tsd 0050 收盤比（容差 {tol:g}）' +
            (f'；除權息日 {exd}（寬鬆界限 {bound:.0%}）' if exd else ''))


def ohlc_check(ohlc_raw, src, start=FWD_SEG_START):
    """D11：OHLC 檔 start 之後的每一列：日期是 tsd 市場日 → open／close（有欄位時另含 high／low）必須＝tsd 0050（twse）當日值（容差 0），
    tsd 無 0050 有成交列 → 不符；日期尚非 tsd 市場日 → 列為「未核對」（回傳，供 D12 判斷）。不符 → DataError（rc 4）。回傳 (說明, 已核對日期集合)。"""
    df = pd.read_csv(io.BytesIO(ohlc_raw), dtype=str, keep_default_na=False)
    df['date'] = pd.to_datetime(df['date'].str.strip(), format='%Y-%m-%d')
    df = df[df['date'] >= pd.Timestamp(start)].set_index('date').sort_index()
    if not len(df):
        return 'OHLC 檔無 10-23 之後的列（D11 無需比對）', set()
    md = src.market_days(df.index[0], df.index[-1])
    t = _e50_tsd(src, df.index[0], df.index[-1])
    flds = [c for c in ('open', 'close', 'high', 'low') if c in df.columns]
    bad, ok, unv = [], set(), []
    for x in df.index:
        if x not in md:
            unv.append(str(x.date())); continue
        if x not in t.index:
            bad.append(f'{x.date()}（tsd 無 0050 有成交列）'); continue
        for c in flds:
            try:                                 # Python float()＝正確捨入（pd.to_numeric 對 17 位數字串可能差 1 ulp，容差 0 時會誤擋）
                v = float(str(df.loc[x, c]).strip())
            except ValueError:
                v = float('nan')
            if not (np.isfinite(v) and v == float(t.loc[x, c])):
                bad.append(f'{x.date()} {c}（OHLC {df.loc[x, c]}、tsd {t.loc[x, c]}）')
        ok.add(x)
    if bad:
        raise DataError(f'0050 OHLC 檔與 {src.desc} 不符：' + '；'.join(bad[:5]) + '（D11；退回資料組）')
    return f'OHLC 檔 {len(ok)} 列（{flds}）＝tsd 0050' + (f'；tsd 尚無 {unv[:5]}（未核對）' if unv else ''), ok


SEG_FIELDS = (('C', 'close'), ('O', 'open'), ('CHG', 'change'), ('H', 'high'), ('L', 'low'), ('VOL', 'volume'), ('AMT', 'amount'))


def segment_compare(panel_cache, end, src, start=FWD_SEG_START, panel_raw=None):
    """N4＋D2：面板 panel_cs.npz 在 [start, end] 的每個日期與每個代號，對照 tsd（src：快照或現行）：
      數值欄 C、O、CHG、H、L、VOL、AMT：參考值＝該代號當日 market=twse 列的 close／open／change／high／low／volume／amount；沒有 twse 列而面板有值時
      ＝其他市場列；都沒有＝NaN；逐值相等（NaN＝NaN，容差 0）。MK：twse 有列＝1、否則 tpex 有列＝2、否則 0。面板日期集合必須＝tsd 在 [start, end] 的市場日。
      src 未涵蓋 end → NotReady。回傳 dict（ok、mismatch…）。panel_raw＝已讀入的 panel_cs.npz 位元組（D16）。"""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    if end < start:
        return dict(start=str(start.date()), end=str(end.date()), tsd=src.desc, tsd_files=[], n_days=0, mismatch=[], n_cmp=0, n_mismatch=0,
                    ok=True, empty=True, fields=[k for k, _ in SEG_FIELDS] + ['MK'])
    if panel_raw is None:
        panel_raw, _ = read_once(Path(panel_cache) / 'panel_cs.npz')
    with np.load(io.BytesIO(panel_raw), allow_pickle=False) as z:
        idx = pd.DatetimeIndex(z['IDX']); cols = np.asarray(z['COLS']).astype(str)
        sel = (idx >= start) & (idx <= end)
        P = {k: z[k][sel] for k, _ in SEG_FIELDS}
        P['MK'] = z['MK'][sel]
    pdays = idx[sel]
    if not src.covers(end):
        raise NotReady(f'{src.desc} 未涵蓋 {end.date()}（N4）')
    t = src.rows(start, end)
    tdays = src.market_days(start, end, t)
    if not len(tdays) or tdays[-1] < end:
        raise NotReady(f'{src.desc} 最後市場日 {tdays[-1].date() if len(tdays) else "（無）"} 未涵蓋 {end.date()}；待 tsd 更新後重跑（N4）')
    out = dict(start=str(start.date()), end=str(end.date()), tsd=src.desc, tsd_files=list(src.files), n_days=int(len(pdays)), mismatch=[],
               fields=[k for k, _ in SEG_FIELDS] + ['MK'])
    if not pdays.equals(tdays[tdays <= end]):
        out['mismatch'].append(dict(kind='dates', panel_only=[str(x.date()) for x in pdays.difference(tdays)][:10],
                                    tsd_only=[str(x.date()) for x in tdays[tdays <= end].difference(pdays)][:10]))
    ci = {c: j for j, c in enumerate(cols)}
    n_cmp = 0
    t = t.assign(code=t['code'].astype(str))
    g = dict(tuple(t.groupby('date', sort=False)))
    empty = t.iloc[0:0]
    for i, d in enumerate(pdays):
        x = g.get(d, empty)
        tw = x[x['market'] == 'twse'].drop_duplicates('code', keep='first').set_index('code')
        tp = x[x['market'] == 'tpex'].drop_duplicates('code', keep='first').set_index('code')
        ot = x[x['market'] != 'twse'].drop_duplicates('code', keep='first').set_index('code')
        com = [c for c in cols if c in tw.index]
        jj = np.array([ci[c] for c in com], int)
        has = np.zeros(len(cols), bool); has[jj] = True
        for key, col in SEG_FIELDS:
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
        hasp = np.array([c in tp.index for c in cols], bool)
        mk = np.where(has, 1, np.where(hasp, 2, 0))
        m = P['MK'][i].astype(int) != mk
        n_cmp += len(mk)
        for j in np.where(m)[0][:20]:
            if len(out['mismatch']) < 200:
                out['mismatch'].append(dict(kind='MK', date=str(d.date()), code=str(cols[j]), panel=int(P['MK'][i][j]), tsd=int(mk[j])))
        if len(out['mismatch']) >= 200:
            break
    out['n_cmp'] = n_cmp
    out['n_mismatch'] = len(out['mismatch'])
    out['ok'] = not out['mismatch']
    return out


def forward_segment_check(panel_cache, end, root=TSD_DAILY, start=FWD_SEG_START):
    """相容介面：對現行 tsd（root）做 segment_compare。"""
    return segment_compare(panel_cache, end, live_tsd(root), start)


# ================================================================ D5 tsd 快照
SNAP_PREFIX = 'tsd_snapshot_v5_'


def snapshot_name(set_id):
    return f'{SNAP_PREFIX}{set_id}.parquet'


def make_tsd_snapshot(start, end, codes, root=TSD_DAILY):
    """D5：讀現行 tsd [start, end]（每檔讀一次、記 sha），只留 codes（面板代號＋0050）的列（全部市場）與 TSD_COLS 欄；
    另記 [start, end] 的 tsd 市場日（twse 有收盤 ≥300 檔，依完整 tsd 計算）。tsd 未涵蓋 end → NotReady。
    讀完後重算來源檔 sha；讀取期間被改（tsd 每晚原地重寫）→ Refused（D15：不寫任何紀錄，待更新完成後重跑）。回傳 (parquet 位元組, meta)。"""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    t, fs = tsd_rows(start, end, root, with_sha=True)
    md = tsd_market_days(t) if len(t) else pd.DatetimeIndex([])
    if not len(md) or md[-1] < end:
        raise NotReady(f'tsd 上市日 K（{root}）最後市場日 {md[-1].date() if len(md) else "（無）"} 未涵蓋 {end.date()}（前推區段／含息檔最後一日），'
                       '無法建立登錄快照；待 tsd 更新後重跑（D5）')
    changed = [f for f, h in fs if not Path(f).exists() or sha(f) != h]
    if changed:
        raise Refused(f'D15：建立 tsd 快照期間 tsd 檔被改動（每晚原地更新）{[Path(f).name for f in changed]}；未寫任何紀錄。'
                      '請待資料組的 tsd 更新完成（檔案 sha 連續兩次讀取相同）後，重跑同一指令（結果不受影響）')
    keep = set(map(str, codes)) | {E50_CODE}
    t = t[t['code'].astype(str).isin(keep)].copy()
    t['code'] = t['code'].astype(str); t['market'] = t['market'].astype(str)
    for c in ('open', 'high', 'low', 'close', 'change', 'volume', 'amount'):
        t[c] = pd.to_numeric(t[c], errors='coerce').astype('float64')
    t = t.sort_values(['date', 'market', 'code'], kind='stable').reset_index(drop=True)
    t['date'] = t['date'].dt.strftime('%Y-%m-%d')
    buf = io.BytesIO()
    t[list(TSD_COLS)].to_parquet(buf, index=False, compression='zstd')
    raw = buf.getvalue()
    meta = dict(start=str(start.date()), end=str(end.date()), n_rows=int(len(t)), codes='面板 COLS＋0050（全部市場）', columns=list(TSD_COLS),
                market_days=[str(x.date()) for x in md], src_root=str(root), src_files={f: h for f, h in fs}, sha256=sha_bytes(raw),
                rule='D5：A5／A6／N4 一律對本快照比對；現行 tsd 與快照的差異只記錄於 tsd_revisions_v5.csv、不阻擋')
    return raw, meta


def load_snapshot(path, exp_sha, meta):
    """D5＋D16：讀快照一次、核 sha＝登錄值，解析同一份位元組。回傳 TsdSource 用的 dict。"""
    p = Path(path)
    if is_symlink(p) or not p.is_file():
        raise Refused(f'tsd 快照 {p} 不存在或為符號連結（D5）')
    raw, h = read_once(p)
    if h != exp_sha:
        raise Refused(f'tsd 快照 {p.name} sha {h[:16]}… 與登錄 {str(exp_sha)[:16]}… 不符（D5），拒跑')
    df = pd.read_parquet(io.BytesIO(raw))
    df['date'] = pd.to_datetime(df['date'].astype(str), format='%Y-%m-%d')
    df['code'] = df['code'].astype(str)
    return dict(df=df, market_days=pd.DatetimeIndex(pd.to_datetime(meta['market_days'])), start=pd.Timestamp(meta['start']), end=pd.Timestamp(meta['end']),
                file=str(p), sha256=h)


REV_COLS = ['run_utc', 'tool', 'set_id', 'snapshot_file', 'snapshot_sha256', 'date', 'code', 'market', 'field', 'snapshot', 'current', 'key']


def tsd_revisions(snap, root=TSD_DAILY, limit=500):
    """D5：現行 tsd 與快照在快照範圍（只到現行 tsd 已涵蓋的日期）、快照代號上的差異（值不同、列新增或消失）。
    讀取期間 tsd 檔被改 → 回傳 (None, 說明)（D15：不阻擋，略過本次比對）。回傳 (差異列清單, 說明)。"""
    s = snap
    try:
        t, fs = tsd_rows(s['start'], s['end'], root, with_sha=True)
    except Exception as e:                      # tsd 正在重寫時 parquet 可能讀不完整
        return None, f'現行 tsd 讀取失敗（{type(e).__name__}；可能正在更新），本次略過事後修正比對（D15）'
    if [f for f, h in fs if not Path(f).exists() or sha(f) != h]:
        return None, '現行 tsd 在比對期間被更新，本次略過事後修正比對（D15；不影響結果，下次執行會再比對）'
    codes = set(s['df']['code'])
    t = t[t['code'].astype(str).isin(codes)].copy()
    t['code'] = t['code'].astype(str); t['market'] = t['market'].astype(str)
    cur_last = t['date'].max() if len(t) else s['start'] - pd.Timedelta(days=1)
    a = s['df'][s['df']['date'] <= cur_last].copy()
    k = ['date', 'market', 'code']
    a = a.drop_duplicates(k, keep='first').set_index(k)
    b = t.drop_duplicates(k, keep='first').set_index(k)
    out = []
    for ix in a.index.difference(b.index)[:limit]:
        out.append(dict(date=str(ix[0].date()), market=ix[1], code=ix[2], field='row', snapshot='present', current='absent'))
    for ix in b.index.difference(a.index)[:limit]:
        out.append(dict(date=str(ix[0].date()), market=ix[1], code=ix[2], field='row', snapshot='absent', current='present'))
    com = a.index.intersection(b.index)
    for c in ('open', 'high', 'low', 'close', 'change', 'volume', 'amount'):
        x = pd.to_numeric(a.loc[com, c], errors='coerce').to_numpy(float)
        y = pd.to_numeric(b.loc[com, c], errors='coerce').to_numpy(float)
        m = ~((x == y) | (np.isnan(x) & np.isnan(y)))
        for j in np.where(m)[0][:limit]:
            ix = com[j]
            out.append(dict(date=str(ix[0].date()), market=ix[1], code=ix[2], field=c, snapshot=repr(float(x[j])), current=repr(float(y[j]))))
        if len(out) >= limit:
            break
    return out[:limit], f'現行 tsd 對快照（至 {pd.Timestamp(cur_last).date()}）差異 {len(out)} 筆'


def record_revisions(out_dir, anchor, revs, set_id, snap, tool, run_utc):
    """D5：把 tsd 事後修正（現行 tsd≠快照）追加到 tsd_revisions_v5.csv（只追加；同一組、同一欄、同一對值只記一次）。回傳新增列數。"""
    if not revs:
        return 0
    p = Path(out_dir) / 'tsd_revisions_v5.csv'
    seen = {r['key'] for r in ever_rows(anchor, p.name)} if anchor is not None else set()
    seen |= {r['key'] for r in read_rows(p)}
    n = 0
    for r in revs:
        key = f"{set_id}|{r['date']}|{r['market']}|{r['code']}|{r['field']}|{r['snapshot']}|{r['current']}"
        if key in seen:
            continue
        append_row(p, REV_COLS, dict(r, run_utc=run_utc, tool=tool, set_id=set_id, snapshot_file=Path(snap['file']).name, snapshot_sha256=snap['sha256'], key=key))
        seen.add(key); n += 1
    return n


# ================================================================ 只追加 CSV（同 v4；N13 符號連結）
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
            raise Refused(f'{p} 表頭與 v5 欄位不同（可能是舊版檔），拒絕追加')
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


def write_bytes_new(path, raw):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o644)
    with os.fdopen(fd, 'wb') as f:
        f.write(raw)
    return sha(path)


# ================================================================ 實際讀到的輸入檔（manifest；D16 讀一次、算一次）
_REC = [None]
_SKIP_PREFIX = tuple(sorted({os.path.realpath(p) + os.sep for p in (sys.prefix, sys.base_prefix, sys.exec_prefix) if p} |
                            {'/proc' + os.sep, '/dev' + os.sep, '/sys' + os.sep}))
_TRUE_NPLOAD = np.load
_COMP = {'.gz': 'gzip', '.bz2': 'bz2', '.zip': 'zip', '.xz': 'xz', '.zst': 'zstd'}


def _audit(event, args):
    if event == 'open' and _REC[0] is not None:
        p, mode = args[0], (args[1] if len(args) > 1 else 'r')
        if isinstance(p, (str, bytes, os.PathLike)) and (mode is None or 'w' not in str(mode) and 'a' not in str(mode) and 'x' not in str(mode)):
            _REC[0].add(os.path.realpath(os.fsdecode(p)))


sys.addaudithook(_audit)


class InputRecorder:
    """記錄載入期間實際讀到的輸入檔。D16：np.load（凍結程式與載入層的包裝最後都呼叫 numpy 原函式，其內部 open 改由本類別供給）、
    pd.read_csv、pd.read_parquet 以路徑讀檔時，本類別先讀一次位元組、算 sha，再把同一份位元組交給解析；manifest 用這些 sha。
    其他方式開啟的檔（若有）於結束後補算，列在 post_hashed（應為空）。同一檔在載入期間兩次讀到不同位元組 → changed。"""

    def __enter__(self):
        self.raw = set()
        self.hashed = {}
        self.changed = []
        _REC[0] = self.raw
        self._orig = dict(read_parquet=pd.read_parquet, read_csv=pd.read_csv)
        raw, hashed, changed = self.raw, self.hashed, self.changed
        orig_rp, orig_rc = pd.read_parquet, pd.read_csv

        def grab(path):
            rp = os.path.realpath(os.fspath(path))
            b, h = read_once(rp)
            if rp in hashed and hashed[rp] != h:
                changed.append(rp)
            hashed[rp] = h
            raw.add(rp)
            return b, rp

        def rp_(path, *a, **k):
            if isinstance(path, (str, os.PathLike)) and os.path.isfile(os.fspath(path)):
                b, _ = grab(path)
                return orig_rp(io.BytesIO(b), *a, **k)
            return orig_rp(path, *a, **k)

        def rc_(path, *a, **k):
            if isinstance(path, (str, os.PathLike)) and os.path.isfile(os.fspath(path)):
                b, rp = grab(path)
                if 'compression' not in k:
                    k['compression'] = _COMP.get(Path(rp).suffix.lower())
                return orig_rc(io.BytesIO(b), *a, **k)
            return orig_rc(path, *a, **k)

        def open_(file, mode='r', *a, **k):
            if mode == 'rb' and isinstance(file, (str, os.PathLike)) and os.path.isfile(os.fspath(file)):
                b, _ = grab(file)
                return io.BytesIO(b)
            return builtins.open(file, mode, *a, **k)
        pd.read_parquet = rp_
        pd.read_csv = rc_
        self._g = _TRUE_NPLOAD.__globals__
        self._had_open = 'open' in self._g
        self._old_open = self._g.get('open')
        self._g['open'] = open_
        return self

    def __exit__(self, *exc):
        _REC[0] = None
        pd.read_parquet = self._orig['read_parquet']
        pd.read_csv = self._orig['read_csv']
        if self._had_open:
            self._g['open'] = self._old_open
        else:
            self._g.pop('open', None)
        return False

    def _keep(self, p):
        if p.startswith(_SKIP_PREFIX) or p.endswith(('.py', '.pyc', '.so', '.pth')) or '/site-packages/' in p or not os.path.isfile(p):
            return False
        return p not in (_real(NAV_HIST), _real(HIST_REF), _real(CODE_V5))

    @property
    def files(self):
        return _Files([p for p in sorted(self.raw) if self._keep(p)], self)

    def manifest(self):
        if self.changed:
            raise Refused(f'D16：載入期間同一輸入檔兩次讀到不同內容 {self.changed[:3]}（輸入檔在執行中被改動），拒跑')
        m, post = {}, []
        for p in self.files:
            if p in self.hashed:
                m[p] = self.hashed[p]
            else:
                m[p] = sha(p); post.append(p)
        out = _manifest_dict(m)
        out['post_hashed'] = post
        return out


def _manifest_dict(m):
    m = dict(sorted(m.items()))
    return dict(files=m, n_files=len(m), manifest_sha256=sha_text(''.join(f'{h}  {p}\n' for p, h in m.items())))


class _Files(list):
    """InputRecorder.files 的回傳值：帶著讀檔時算好的 sha（D16），manifest_of 直接採用、不再重讀。"""

    def __init__(self, items, rec):
        super().__init__(items)
        self.rec = rec


def manifest_of(files):
    if isinstance(files, _Files):
        return files.rec.manifest()
    return _manifest_dict({p: sha(p) for p in sorted(files)})


def manifest_sha_of(filemap):
    """D4：由逐檔 {路徑: sha} 重算 manifest_sha256（與 manifest_of 同一公式）。"""
    return _manifest_dict(dict(filemap))['manifest_sha256']


# ================================================================ ≤2026-10-22 陣列摘要（同 v4）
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


# ================================================================ 合成測試專用（同 v4）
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
