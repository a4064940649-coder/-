#!/usr/bin/env python3
"""MIX-05 前推工具 v7 共用程式庫（FWD-06，2026-12-07；修正 MON-57 F1～F8）。一律 python3 -I -B。不連網、不下單；只寫呼叫端指定的紀錄檔。
v1～v6 檔一律不改；v7 程式放在 forward/v7/（理由同 v5／v6）。v7 程式以明確路徑載入本檔（不改 sys.path）。
不含任何策略規則：規則函式與規則常數與 v4／v5／v6 逐 AST 相同（test_v7/test_v7_rules_ast.py）。
v6 的修正（MON-55 D1～D16、R13；MON-56 E1～E8）全部保留；v7 相對 fwdv6lib 的修正（對應 MON-57）：
  F1  tsd 定案核對改用 git rev-list --full-history（合併 commit 的每一側都看得到），且快照每一日必須＝「HEAD 可達、觸及月檔的每一個 commit 中，
      該日已定案的每一個版本」（不再只比第一個定案版本）；任一版本不同 → 定案後修正（rc 5，除非依 F2 放行）。
  F2  放行（FWD7-ACCEPT-TSD-LATE／FWD7-ACCEPT-REFLOG）須同時成立：(a) 記號在 git HEAD 的 ERRATA.txt「==== FWD7 放行 ====」章節內，且整行符合
      「FWD7-ACCEPT-<種類> <完整 id> <YYYY-MM-DD> 理由：<理由> 核准：總監」；(b) 引入該行的 commit 不是 merge、只改動 ERRATA.txt 一檔；
      (c) 本次執行的命令列帶 --accept <id 前 16 碼（REFLOG 至少 12 碼）>。放行內容（行、引入 commit、作者、時間）印出並寫入 manifest／驗收 JSON／評估 JSON。
      rc 5 訊息不再附完整記號（只給摘要前 16 碼；完整摘要與差異以 register_inputs_v7 --explain 取得）。v6 的 FWD6-ACCEPT 記號一律不再有效。
  F3  除權息事件須與 tsd 相符：tsd 當日顯示一般交易日（change≠0 且 close_p＋change＝close_x）→ rc 4；change≠0 時 close_x−change 須＝參考價（±1 檔位）；
      參考價須＝前收−息（±1 檔位）；息事件必須在 git HEAD 的 TWT49U 月檔有該日（月檔未 commit → rc 2；月檔有、無該日 → rc 4），事件檔有則須一致；
      分割以事件檔為準；tsd change＝0 且收盤不變（無法由 tsd 判斷）時須兩來源皆有（否則 rc 2）。
  F4  .git/config 檢查：「[區段] 鍵＝值」同一行寫法、extensions.worktreeConfig、.git/config.worktree 一律擋。
  F5  定案用的市場日不得晚於該 commit 的 committer 時間（台北日期）：tsd commit 含晚於 commit 時間的市場日 → rc 5；觸及月檔的 commit 時間早於其父 commit
      超過 10 分鐘 → rc 5；正式 repo 另要求 commit 時間不晚於執行時間＋10 分鐘。
  F7  登錄時工作目錄的 tsd 月檔＝HEAD 加上「只多出 HEAD 最後市場日之後的列」（每日例行已寫檔、尚未 commit）→ rc 2（原為 rc 5）。
  紀錄檔：輸入組登錄、驗收、快照、事後修正沿用 v6 的檔名（inputs_registry_v6.csv、inputs_manifest_v6_*.json、tsd_snapshot_v6_*.parquet、
  acceptance_v6_ledger.csv、acceptance_v6_*.json、tsd_revisions_v6.csv；與 forward_tracker 相同的共用方式，tool_version 區分），v7 可接續 v6 的登錄紀錄；
  v6 寫的列在 v7 一律以 v7 的規則重做快照與含息檔核對。評估紀錄改 forward_eval_v7_*（v6 評估檔名只鎖定）。
交易日曆來源同 v4：主＝raw/tsd_extra/daily（market=twse、有收盤 ≥300 檔）；交叉＝raw/ext_ownership/trading_days.txt（同源，N10 未修）。"""
import os, sys, io, re, csv, glob, json, stat, fnmatch, hashlib, subprocess, time, ast, builtins, pkgutil
import importlib.util, importlib.machinery
import math, itertools, statistics, fractions, decimal, gzip, argparse   # noqa: F401  （先載入：之後凍結模組改 sys.path 時不會再搜尋研究目錄）
from pathlib import Path
import numpy as np, pandas as pd

REPO_ROOT = Path('/home/user/-')                                  # N9：寫死
RS = REPO_ROOT / 'research' / 'tw_stock_selection'
AG = RS / 'agents'
MIX5 = AG / 'mix05'
FWD = MIX5 / 'forward'
V7DIR = FWD / 'v7'
CODE_V7 = FWD / 'CODE_v7.sha256'
CODE_V6_PRED = FWD / 'CODE_v6.sha256'                             # v7 接續 v6 的登錄／驗收紀錄：v6 程式 sha 以此檔為準（sha 入 CODE_v7）
OFFICIAL_TRACKER = FWD / 'forward_tracker.csv'
HIST_REF = FWD / 'hist_ref_v3.json'                               # 歷史參考摘要沿用 v3（未改；sha 入 CODE_v7）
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
RATIO_TOL = 1e-6                                                  # D1／E3：含息日報酬÷參考報酬 − 1 的相對容差（v5 為絕對 1e-9）
SETTLE_MD = 2                                                     # E1：tsd 某日之後已有 2 個市場日的 commit＝該日的「定案版本」
ERRATA = MIX5 / 'ERRATA.txt'                                      # F2：總監放行記號只認 git HEAD 版本、固定章節與格式
REL_SECTION = '==== FWD7 放行 ===='                               # F2：放行章節標題（整行）
REL_RE = re.compile(r'^FWD7-ACCEPT-(TSD-LATE|REFLOG) ([0-9a-f]{40}|[0-9a-f]{64}) (\d{4}-\d{2}-\d{2}) 理由：(\S.{3,}?) 核准：總監$')
ACK_MIN = {'TSD-LATE': 16, 'REFLOG': 12}                         # F2：命令列 --accept 前綴最少碼數
TIME_SKEW = 600   # F5：commit 時間容許的時鐘誤差（秒）
WEEKEND_FROM = pd.Timestamp('2019-01-01')   # F5b：此日起 tsd 不得出現週六／日市場日（真實 tsd 最後一個週六交易日 2018-12-22）
E50_EVENTS = RS / 'raw' / 'e50_tr_official' / 'etf_0050_events.csv'   # E2：0050 除權息事件（已 commit 的公開資料）
TWT49U_DIR = RS / 'raw' / 'twt49u' / 'twse-exright'               # E2：證交所 TWT49U 除權除息計算結果表封存（核對用）
ANCHOR_COMMIT = 'b3f8221588dcfddec19391e291e47266d711d040'        # N8：FWD-02 v3 定版 commit
GIT = '/usr/bin/git'                                              # D9：寫死
GIT_PATH_ENV = '/usr/bin:/bin'
TOOL = 'v7'
# 正式紀錄（只看輸出資料夾頂層的檔名）：工作目錄必須＝HEAD，git 歷史中 JSON／快照不得改、CSV 只追加、不得刪除、不得為符號連結
RECORD_PATTERNS = ('forward_tracker.csv', 'picks_ledger.csv', 'picks_*.csv',
                   'forward_eval_v7_ledger.csv', 'forward_eval_v7_*.json', 'acceptance_v6_ledger.csv', 'acceptance_v6_*.json',
                   'inputs_registry_v6.csv', 'inputs_manifest_v6_*.json', 'tsd_snapshot_v6_*.parquet', 'tsd_revisions_v6.csv',
                   # 舊版正式紀錄檔名：一併鎖定（v7 不讀不寫；只准已 commit、不得改）
                   'forward_eval_v6_ledger.csv', 'forward_eval_v6_*.json',
                   'forward_eval_v5_ledger.csv', 'forward_eval_v5_*.json', 'acceptance_v5_ledger.csv', 'acceptance_v5_*.json',
                   'inputs_registry_v5.csv', 'inputs_manifest_v5_*.json', 'tsd_snapshot_v5_*.parquet', 'tsd_revisions_v5.csv',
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
        raise Refused(f'git 執行檔 {GIT} 不存在或無法讀取（{e}）；v7 不經 PATH 尋找 git，拒跑')
    if not stat.S_ISREG(st.st_mode) or not (rp.startswith('/usr/') or rp.startswith('/bin/')):
        raise Refused(f'git 執行檔 {GIT} → {rp} 不是 /usr 或 /bin 下的一般檔，拒跑（D9）')
    if st.st_uid != 0 or (st.st_mode & 0o022):
        raise Refused(f'git 執行檔 {rp} 不是 root 所有或可被群組／他人寫入（mode {oct(st.st_mode)}），拒跑（D9）')
    return rp


# ================================================================ N7／N8／N9／N13／D8／D9／D10／R13 git 錨點（唯讀）
_GIT_READ = ('show', 'ls-files', 'ls-tree', 'log', 'rev-list', 'rev-parse', 'merge-base', 'cat-file', 'diff', 'status', 'fsck')
# E7：每個 git 子程序一律以命令列 -c 覆寫可執行外部程式的設定（命令列設定優先於 .git/config）
GIT_SAFE_CFG = ('core.quotePath=false', 'core.fsmonitor=false', 'log.showSignature=false', 'gpg.program=/bin/false', 'gpg.openpgp.program=/bin/false',
                'gpg.ssh.program=/bin/false', 'gpg.x509.program=/bin/false', 'core.hooksPath=/dev/null', 'core.pager=cat', 'core.sshCommand=/bin/false',
                'core.askPass=/bin/false', 'diff.external=/bin/false', 'core.alternateRefsCommand=/bin/false', 'core.untrackedCache=false',
                'fetch.recurseSubmodules=false', 'protocol.allow=never', 'safe.bareRepository=explicit')
# E7：.git/config 中這些區段或鍵可讓 git 執行外部程式（或引入其他設定檔），出現即拒（大小寫不分；子區段名不計）
GIT_CFG_DENY_SECTIONS = ('include', 'includeif', 'filter', 'gpg', 'credential', 'url', 'alias', 'pager', 'difftool', 'mergetool', 'merge', 'sequence', 'uploadpack')
GIT_CFG_DENY_KEYS = ('core.hookspath', 'core.fsmonitor', 'core.pager', 'core.sshcommand', 'core.alternaterefscommand', 'core.gitproxy', 'core.editor', 'core.askpass',
                     'core.worktree', 'diff.external', 'log.showsignature', 'status.showuntrackedfiles', 'submodule.recurse')
GIT_CFG_DENY_SUFFIX = ('.textconv', '.command', '.cmd', '.program', '.driver', '.process', '.smudge', '.clean', '.helper', '.hook')


def _cfg_header(t):
    """F4：解析「[區段 "子區段"] 其後同行內容」。回傳 (區段名小寫, 標頭原文, 同一行 ']' 之後的內容)。子區段名中的 ']' 依引號略過。"""
    k, inq, esc = 1, False, False
    while k < len(t):
        c = t[k]
        if esc:
            esc = False
        elif c == '\\' and inq:
            esc = True
        elif c == '"':
            inq = not inq
        elif c == ']' and not inq:
            break
        k += 1
    body = t[1:k]
    rest = t[k + 1:] if k < len(t) else ''
    name = body.split('"', 1)[0].strip().split()[0] if body.strip() and body.split('"', 1)[0].strip() else ''
    return name.split('.')[0].lower(), body, rest


def git_config_check(gd):
    """E7＋F4：讀 .git/config 原文（不經 git），列出可執行外部程式或引入其他設定檔的區段／鍵；有任何一項 → Refused。回傳讀到的鍵清單。
    F4：「[區段] 鍵 = 值」寫在同一行時同樣解析該鍵；extensions.worktreeConfig（非 false）或 .git/config.worktree 存在 → 拒（git 會另讀該檔）。"""
    p = Path(gd) / 'config'
    bad = []
    for extra in ('config.worktree',):
        if os.path.lexists(Path(gd) / extra):
            bad.append(f'.git/{extra}（另一個設定檔）')
    if not p.exists():
        if bad:
            raise Refused(f'E7／F4：{gd} 含 {bad}，拒跑；須總監查明並移除')
        return []
    if is_symlink(p):
        raise Refused(f'{p} 是符號連結，拒跑（E7）')
    sec, keys = '', []
    for ln in p.read_text(encoding='utf-8', errors='replace').splitlines():
        t = ln.strip()
        if not t or t[0] in '#;':
            continue
        if t.startswith('['):
            sec, body, rest = _cfg_header(t)
            if sec in GIT_CFG_DENY_SECTIONS:
                bad.append(f'[{body}]')
            t = rest.strip()
            if not t or t[0] in '#;':
                continue
        k = t.split('=', 1)[0].strip().lower()
        v = t.split('=', 1)[1].strip().lower() if '=' in t else 'true'
        full = f'{sec}.{k}'
        keys.append(full)
        if full in GIT_CFG_DENY_KEYS and not (full == 'core.fsmonitor' and v in ('false', '0', 'no', 'off')):
            bad.append(full)
        elif full.endswith(GIT_CFG_DENY_SUFFIX):
            bad.append(full)
        elif full == 'extensions.worktreeconfig' and v not in ('false', '0', 'no', 'off'):
            bad.append(full)
    if bad:
        raise Refused(f'E7／F4：{p} 含可執行外部程式或引入其他設定檔的設定 {sorted(set(bad))[:8]}，拒跑；須總監查明並移除（正式 repo 的 .git/config 只應有 core／gc／remote／branch 的一般鍵）')
    return keys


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

    def __init__(self, out_dir, root=REPO_ROOT, anchor_commit=ANCHOR_COMMIT, errata_rel=None):
        self.root = Path(root)
        self.errata_rel = errata_rel if errata_rel is not None else (ERRATA.relative_to(REPO_ROOT).as_posix() if Path(root) == REPO_ROOT else None)
        self._unreach = None
        self.require_pushed = Path(root) == REPO_ROOT          # F2：正式 repo 的放行 commit 必須已 push（origin/<本分支> 可達）；測試 repo 可手動開啟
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
        git_config_check(gd)                                   # E7：先檢查設定檔，再執行任何 git 指令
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
        b = self._git('rev-parse', '--abbrev-ref', 'HEAD').stdout.decode().strip()
        self.branch = b if b and b != 'HEAD' and all(c.isalnum() or c in '-_./' for c in b) else '<本分支名稱>'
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
                f'這不是正式紀錄的缺陷，而是 clone 深度不足：請操作者在 repo 根目錄只取本分支加深：git fetch --deepen=500 origin {self.branch}'
                f'（或 git fetch --shallow-since=2026-11-20 origin {self.branch}；E4：不要用不帶分支名的 git fetch origin，會連帶取回他 session 的分支），'
                f'再以 git merge-base --is-ancestor {self.anchor_commit[:12]} HEAD 確認（回傳 0）後重跑同一指令；v7 程式只做唯讀 git，不會代為 fetch')

    def _git(self, *args, input=None):
        assert args[0] in _GIT_READ, f'只准唯讀 git 指令：{args[0]}'
        cfg = [x for kv in GIT_SAFE_CFG for x in ('-c', kv)]
        return subprocess.run([self.git, '--no-optional-locks', '--no-replace-objects', *cfg,
                               f'--git-dir={self.root / ".git"}', f'--work-tree={self.root}', '-C', str(self.root), *args],
                              capture_output=True, env=_git_env(), timeout=900, input=input)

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

    # ---------------- E1：tsd 已 commit 版本（不快取 blob 位元組，避免大量 parquet 版本佔記憶體）
    def entry_oid(self, rev, relpath):
        """rev 中 relpath 的 (mode, blob id)，逐層核對 commit／tree 物件 id（D8）；不存在 → (None, None)。"""
        rc = self._resolve_commit(rev)
        if rc is None:
            return None, None
        first = rc[1].split(b'\n', 1)[0].decode()
        if not first.startswith('tree '):
            raise Refused(f'commit {rev[:12]} 物件格式不符，拒跑（D8）')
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
                return (mode, oid) if mode not in ('40000', '160000') else (None, None)
        return None, None

    def blob_nocache(self, oid):
        """讀一個 blob（重算 id 核對，D8），不放入快取。"""
        if oid in self._obj:
            return self._verify_ids([(oid, 'blob')])[oid]
        p = self._git('cat-file', '--batch', input=(oid + '\n').encode())
        hdr, _, rest = p.stdout.partition(b'\n')
        h = hdr.decode().split()
        if p.returncode != 0 or len(h) != 3 or h[1] != 'blob':
            raise Refused(f'git blob {oid[:12]} 讀不到（{hdr[:80]!r}），拒跑（D8）')
        data = rest[:int(h[2])]
        if self._hash('blob', data) != oid:
            raise Refused(f'git blob {oid[:12]} 內容重算的 id 不符：物件庫被改動，拒跑（D8）')
        return data

    def commits_touching(self, relpaths, upto):
        """F1：upto 可達、觸及 relpaths 的每一個 commit（--full-history：合併 commit 的每一側都列出，不做歷史簡化），由舊到新（每個 commit 物件 id 經 D8 核對）。"""
        p = self._git('rev-list', '--full-history', '--reverse', '--topo-order', upto, '--', *[f':(literal){r}' for r in relpaths])
        if p.returncode != 0:
            raise Refused(f'git rev-list 失敗（{p.stderr.decode(errors="replace")[:200]}），拒跑')
        cs = p.stdout.decode().split()
        self._verify_ids([(c, 'commit') for c in cs])
        return cs

    def commit_info(self, c):
        """F2／F5：commit 物件（D8 核對）中的父 commit、作者、committer 與 committer 時間（epoch 秒）。"""
        rc = self._resolve_commit(c)
        if rc is None:
            raise Refused(f'commit {c[:12]} 不存在，拒跑')
        hdr = rc[1].split(b'\n\n', 1)[0].decode('utf-8', 'replace').split('\n')
        parents = [ln[7:].strip() for ln in hdr if ln.startswith('parent ')]

        def who(tag):
            ln = next((x for x in hdr if x.startswith(tag + ' ')), '')
            parts = ln[len(tag) + 1:].rsplit(' ', 2)
            t = int(parts[1]) if len(parts) == 3 and parts[1].lstrip('-').isdigit() else None
            return parts[0], t
        an, at = who('author')
        cn, ct = who('committer')
        return dict(parents=parents, author=an, author_time=at, committer=cn, ctime=ct)

    def release_origin(self, line):
        """F2：引入 ERRATA 放行行 line 的 commit 必須：不是 merge、有父 commit、相對父只改動 ERRATA.txt 一檔。
        「引入」＝該 commit 的 ERRATA 章節有此行、而它的每一個父都沒有（--full-history 列出 HEAD 可達、觸及 ERRATA 的全部 commit）。
        回傳 dict(commit, author, time) 或 dict(error=原因)。"""
        if not self.errata_rel:
            return dict(error='未設定 ERRATA 路徑')
        p = self._git('rev-list', '--full-history', '--topo-order', '--reverse', self.head_commit, '--', f':(literal){self.errata_rel}')
        cs = p.stdout.decode().split()
        self._verify_ids([(c, 'commit') for c in cs])
        memo = {}

        def has(c):
            if c not in memo:
                try:
                    b = self.show(c, self.errata_rel)
                except Refused:
                    b = None
                memo[c] = b is not None and any(v[0] == line for v in release_lines(b.decode('utf-8', 'replace')).values())
            return memo[c]
        intro = []
        for c in cs:
            if has(c):
                par = self.commit_info(c)['parents']
                if not any(has(q) for q in par):
                    intro.append((c, par))
        if not intro:
            return dict(error='找不到引入此放行行的 commit（淺層 clone 邊界？），不放行')
        for c, par in intro:
            if len(par) != 1:
                return dict(error=f'引入放行行的 commit {c[:12]} 是 merge 或無父 commit（F2：放行須以只改 ERRATA.txt 的一般 commit 寫入），不放行')
            d = self._git('diff', '--name-only', '--no-renames', '--no-ext-diff', '--no-textconv', '-z', par[0], c)
            if d.returncode != 0:
                return dict(error=f'無法比較放行 commit {c[:12]} 與其父（{d.stderr.decode(errors="replace")[:120]}；淺層 clone？），不放行')
            names = [x for x in d.stdout.decode('utf-8', 'surrogateescape').split('\0') if x]
            if names != [self.errata_rel]:
                return dict(error=f'引入放行行的 commit {c[:12]} 同時改動了 ERRATA.txt 以外的檔 {[x for x in names if x != self.errata_rel][:4]}'
                                  '（F2：放行須單獨一個只改 ERRATA.txt 的 commit），不放行')
        if self.require_pushed:
            up = f'refs/remotes/origin/{self.branch}'
            p = self._git('rev-parse', '--verify', '--quiet', up + '^{commit}')
            upc = p.stdout.decode().strip()
            if p.returncode != 0 or not upc:
                return dict(error=f'找不到 {up}（F2：放行 commit 須先 push 到共用 repo，供 MON 稽核），不放行')
            self._verify_ids([(upc, 'commit')])
            for c, _ in intro:
                if not self.is_ancestor(c, upc):
                    return dict(error=f'引入放行行的 commit {c[:12]} 尚未 push（不是 {up} 的祖先；F2：放行須先公開到共用 repo），不放行')
        c = intro[-1][0]
        ci = self.commit_info(c)
        return dict(commit=c, author=ci['author'].split('<')[0].strip(), time=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(ci['ctime'] or 0)),
                    n_intro=len(intro))

    def is_ancestor(self, c, of=None):
        return self._git('merge-base', '--is-ancestor', c, of or self.head_commit).returncode == 0

    def errata_text(self):
        """E1／E5：git HEAD 的 ERRATA.txt（已 commit 版本；工作目錄的修改不算）。"""
        if not self.errata_rel:
            return ''
        b = self.show(self.head_commit, self.errata_rel)
        return b.decode('utf-8', 'replace') if b else ''

    def unreachable_commits(self):
        """E6：git fsck --connectivity-only --unreachable --no-reflogs 列出的不可達 commit（含只剩 reflog 指向者）。只在 reflog_check 時執行一次。"""
        if self._unreach is None:
            p = self._git('fsck', '--connectivity-only', '--unreachable', '--no-reflogs', '--no-progress')
            if p.returncode not in (0, 2, 3, 4, 5, 6, 7) and not p.stdout:
                raise Refused(f'git fsck 失敗（rc {p.returncode}；{p.stderr.decode(errors="replace")[:200]}），拒跑（E6）')
            self._unreach = sorted({ln.split()[2] for ln in p.stdout.decode(errors='replace').splitlines()
                                    if ln.startswith('unreachable commit ') and len(ln.split()) >= 3})
        return self._unreach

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
        """D10＋E6：只在 reflog 可見（不在任何 ref、也不是 HEAD 祖先）、或 fsck 列為不可達（reflog 被刪也算）的 commit：其紀錄內容必須被 HEAD 版本涵蓋，
        否則拒（分支倒帶）。F2：該 commit 依 resolve_release('REFLOG', 完整 id) 放行（ERRATA 固定章節＋只改 ERRATA 的 commit＋命令列 --accept）才略過。"""
        bad = []
        cand = list(dict.fromkeys(list(self.reflog_only) + list(self.unreachable_commits())))
        self.reflog_accepted = []
        self.unreach_checked = len(cand)
        why_not = []
        for c in cand:
            bc = []
            for n in sorted(names):
                b = self.show(c, self.rel(n))
                if b is None:
                    continue
                h = self.head(n)
                if h is None:
                    bc.append(f'{n}（reflog commit {c[:12]} 有、HEAD 沒有）')
                elif n.endswith(IMMUTABLE_SUFFIX) and h != b:
                    bc.append(f'{n}（reflog commit {c[:12]} 的內容與 HEAD 不同）')
                elif n.endswith('.csv') and not h.startswith(b):
                    bc.append(f'{n}（reflog commit {c[:12]} 的內容不是 HEAD 版本的前綴）')
            if bc:
                rel, why = resolve_release(self, 'REFLOG', c)
                if rel is not None:
                    self.reflog_accepted.append(c)
                    continue
                bad += bc
                why_not.append(f'{c[:12]}：{why}')
        self.reflog_checked = True
        if bad:
            raise Refused('D10／E6：reflog 或不可達 commit 顯示曾 commit 的正式紀錄已不在目前分支（分支倒帶／reset／amend 改了紀錄／改寫歷史）：' + '；'.join(bad[:6]) +
                          '。正式紀錄只准追加，commit 後不得 amend／reset／rebase。本 repo gc.auto＝0，reflog 與不可達物件不會自動消失：在解除前所有 v7 正式執行都會拒跑。'
                          f'未放行原因：{why_not[:3]}。解除程序（F2，SPEC_v7 二-9）：總監查明後，以一個只改 ERRATA.txt 的 commit 在「{REL_SECTION}」章節逐一寫入'
                          '「FWD7-ACCEPT-REFLOG <完整 commit id> <日期> 理由：<…> 核准：總監」，push 後以同一指令加 --accept <該 id 前 12 碼以上> 重跑')
        return len(cand)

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

    def errata_text(self):
        """測試用：<sim>/ERRATA.txt（模擬「已 commit 的 ERRATA」）。"""
        p = self.sim / 'ERRATA.txt'
        return p.read_text(encoding='utf-8') if p.is_file() else ''

    def release_origin(self, line):
        return dict(commit='(sim)', author='(sim)', time='')

    def desc(self):
        return f'模擬提交（測試用 {self.sim}，HEAD {self.head_commit}）'


OPERATOR_ACK = set()          # F2：本次執行命令列 --accept 的前綴（小寫十六進位）
EXPLAIN = [False]             # F2：register_inputs_v7 --explain（只印差異與完整摘要，不寫檔）
RELEASES_USED = []            # F2：本次執行實際用到的放行（寫入 manifest／驗收 JSON／評估 JSON）


def set_operator(accept=(), explain=False):
    """F2：設定本次執行者在命令列確認的放行前綴（--accept，可多個）。每支程式 run() 開頭呼叫。"""
    OPERATOR_ACK.clear()
    for x in accept or ():
        x = str(x).strip().lower()
        if x and all(c in '0123456789abcdef' for c in x):
            OPERATOR_ACK.add(x)
    EXPLAIN[0] = bool(explain)
    del RELEASES_USED[:]


def release_lines(text):
    """F2：ERRATA 文字中「==== FWD7 放行 ====」章節（到下一個 ==== 開頭的行為止）內，整行符合
    FWD7-ACCEPT-<TSD-LATE|REFLOG> <完整 id> <YYYY-MM-DD> 理由：<…> 核准：總監 的行 → {(種類, id): (行, 日期, 理由)}。其他位置或格式一律不算（含否定句）。"""
    out, inside = {}, False
    for ln in (text or '').splitlines():
        t = ln.strip()
        if t.startswith('===='):
            inside = (t == REL_SECTION)
            continue
        if not inside:
            continue
        m = REL_RE.match(t)
        if m:
            out[(m.group(1), m.group(2))] = (t, m.group(3), m.group(4))
    return out


def resolve_release(src, kind, oid):
    """F2：放行三條件全部成立才回傳放行 dict：(a) git HEAD 的 ERRATA 固定章節有整行合格的記號（含完整 id、日期、理由、核准：總監）；
    (b) 引入該行的 commit 不是 merge、只改 ERRATA.txt（src.release_origin；模擬來源不查）；(c) 命令列 --accept 有該 id 的前綴（≥ACK_MIN 碼）。
    回傳 (放行 dict 或 None, 不成立原因)。放行會印出並記入 RELEASES_USED。"""
    hit = release_lines(src.errata_text()).get((kind, oid))
    if hit is None:
        return None, f'ERRATA（git HEAD）「{REL_SECTION}」章節中沒有整行合格的 FWD7-ACCEPT-{kind} 記號（id 前 16 碼 {oid[:16]}）'
    org = src.release_origin(hit[0])
    if org.get('error'):
        return None, org['error']
    acks = sorted(a for a in OPERATOR_ACK if len(a) >= ACK_MIN[kind] and oid.startswith(a))
    if not acks:
        return None, f'ERRATA 已有記號，但本次命令列未帶 --accept（id 前 {ACK_MIN[kind]} 碼以上；F2：放行須執行者在命令列確認並寫入 log）'
    rel = dict(kind=kind, id=oid, line=hit[0], date=hit[1], reason=hit[2], ack=acks[0], commit=org.get('commit', ''), author=org.get('author', ''),
               time=org.get('time', ''))
    if rel not in RELEASES_USED:
        RELEASES_USED.append(rel)
        print(f'放行（F2）：FWD7-ACCEPT-{kind} {oid[:16]}…（{hit[1]}；理由：{hit[2][:80]}）由 commit {str(rel["commit"])[:12]}（{rel["author"]}，{rel["time"]}）引入；'
              f'命令列確認 --accept {acks[0]}', flush=True)
    return rel, ''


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
MODULES = {'fwdv7lib': 'forward/v7/fwdv7lib.py', 'loader_v7': 'forward/v7/loader_v7.py', 'mix05lib': 'mix05lib.py', 'mix04lib_copy': 'mix04lib_copy.py',
           'mix02_mixlib_copy': 'mix02_mixlib_copy.py', 'forward_eval': 'forward_eval.py', 'swinglib': '../swing02/swinglib.py',
           'cslib': '../o_ext_canslim_xs/cslib.py', 'longlib': '../long_base_v3/longlib.py',
           'monthly_check_v7': 'forward/v7/monthly_check_v7.py', 'forward_eval_v7': 'forward/v7/forward_eval_v7.py',
           'picks_snapshot_v7': 'forward/v7/picks_snapshot_v7.py', 'acceptance_check_v7': 'forward/v7/acceptance_check_v7.py',
           'register_inputs_v7': 'forward/v7/register_inputs_v7.py'}
FROZEN_ORDER = ('longlib', 'cslib', 'swinglib', 'mix02_mixlib_copy', 'mix04lib_copy', 'mix05lib', 'forward_eval')
DATA_DEPS = ['PREREG.txt', 'nav_hist.csv.gz', 'forward/hist_ref_v3.json', E50_REF_REL, 'forward/CODE_v6.sha256']
GUARD_DIRS = (V7DIR, FWD, MIX5, AG / 'swing02', AG / 'o_ext_canslim_xs', AG / 'long_base_v3')
_IMPORTABLE = tuple(sorted(set(importlib.machinery.all_suffixes()) | {'.pyc', '.pyo', '.pyw', '.so', '.pyd'}))
_LOADED_SHA = {}          # D16：模組名稱 → 實際編譯執行的位元組 sha


def read_code(path=None):
    return read_code_sha(path)[0]


def read_code_sha(path=None):
    """D16：CODE 檔讀一次，回傳 ({相對路徑: sha}, CODE 檔本身 sha)。"""
    p = Path(path or CODE_V7)
    if not p.exists():
        raise Refused(f'{p} 不存在：v7 程式尚未定版，拒絕寫入')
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
    """N11＋D14：(a) MODULES 中每個登錄模組的檔存在、非符號連結、sha＝CODE_v7 登記；(b) 登錄目錄頂層中，名稱（去副檔名）會遮蔽可被 import 的模組
    （shadow_names）而不是該登錄檔本身的 .py／.pyc／.so、套件資料夾（含 __init__）、符號連結 → 拒；(c) sys.pycache_prefix 所指路徑不得存在。
    與遮蔽無關的檔（例如他組新增的研究程式）不擋。回傳掃描的檔數。"""
    exp = read_code(code_file or CODE_V7)
    bad, n = [], 0
    pp = getattr(sys, 'pycache_prefix', None)
    if not pp:
        bad.append('sys.pycache_prefix 未設定（v7 程式一律在第一行設定）')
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
            bad.append(f'登錄模組 {rel} 未列在 CODE_v7'); continue
        if sha(p) != exp[rel]:
            bad.append(f'登錄模組 {rel} sha 與 CODE_v7 登記不符')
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
        raise Refused(f'模組 {name}（{path}）sha {h[:16]}… 與 CODE_v7 登記 {str(expect_sha)[:16]}… 不符，拒絕載入')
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
    """依明確路徑載入（不經 sys.path）；已載入且路徑相同 → 直接回傳。登錄模組依 CODE_v7 核 sha 後才執行（D16）。"""
    path = _real(path or (MIX5 / MODULES[name]))
    m = sys.modules.get(name)
    if m is not None:
        if _real(getattr(m, '__file__', '') or '') != path:
            raise Refused(f'模組 {name} 已自 {getattr(m, "__file__", None)} 載入，不是 {path}')
        return m
    exp = None
    if name in MODULES and path == _real(MIX5 / MODULES[name]) and CODE_V7.exists():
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
    """CODE_v7 核對（N11／D14／D16）：
      (1) 正在執行的程式 realpath＝forward/v7/ 正式檔、sha 相符（script_sha＝主程式啟動時讀到的位元組 sha）；
      (2) 已載入的登錄模組 __file__＝登錄路徑、實際執行的位元組 sha（_LOADED_SHA）＝登記；
      (3) sys.modules 中位在 research/ 下卻未登錄的模組 → 拒；(4) DATA_DEPS 與 PREREG.sha256；(5) 正式模式：__main__＝正式程式、-I、已 commit；
      (6) import_guard。"""
    cf = Path(code_file) if code_file else CODE_V7
    exp, code_sha = read_code_sha(cf)
    bad = []
    sp = _real(script_path)
    name = Path(sp).name
    key = f'forward/v7/{name}'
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
        if code_file is not None and not is_same_file(code_file, CODE_V7):
            bad.append('正式模式不接受替代 CODE 檔')
        if anchor is not None and anchor.kind == 'git':
            for rel in sorted(set(exp) | {'forward/CODE_v7.sha256'}):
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
        raise Refused('程式或依賴檔核對不符（CODE_v7.sha256／實際 import 的模組／N11／D14），拒寫：' + '；'.join(bad[:10]))
    return dict(code_v6_sha256=code_sha, script_sha256=got, prereg_sha256=prereg, modules_verified=sorted(loaded))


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
    """凍結含息檔參考：預設＝git HEAD 中的 e50_spliced.csv（物件 id 經 D8 核對；HEAD 版本 sha＝CODE_v7 登記）；ref_path 只限測試。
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
        raise Refused(f'git HEAD 的 e50_spliced.csv sha {sha_bytes(b)[:16]}… 與 CODE_v7 登記 {str(exp)[:16]}… 不符')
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
    """N1＋N3＋D6＋D7（機械規則，monthly_check_v7 強制）：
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


def _ev_csv(b, label):
    df = pd.read_csv(io.BytesIO(b), dtype=str, keep_default_na=False)
    for c in ('date', 'kind', 'prev_close', 'ref_price', 'value'):
        if c not in df.columns:
            raise DataError(f'事件檔 {label} 缺欄位 {c}（E2）')
    return df


class EventTable(dict):
    """F3：{日期: 事件 dict}；另記 twt_months＝已讀到（git HEAD 已 commit／測試資料夾）的 TWT49U 月份集合（'YYYY-MM'）。"""
    twt_months = frozenset()
    twt_label = ''

    def derive(self, d):
        """同一 TWT49U 月份資訊、換成內容 d 的事件表（測試與內部用）。"""
        t = EventTable(d)
        t.twt_months, t.twt_label = self.twt_months, self.twt_label
        return t


def load_e50_events(anchor=None, events_path=None, twt_dir=None, start=None, end=None):
    """E2＋F3：0050 除權息事件（只用倉庫內已 commit 的公開資料；不連網）。
      來源 A＝raw/e50_tr_official/etf_0050_events.csv（date,kind,prev_close,ref_price,value,factor,…；kind＝息／分割），
      來源 B＝raw/twt49u/twse-exright/YYYY/YYYY-MM.csv.gz（date,code,prev_close,ref_price,value,type；只取 code＝0050）。
      預設兩者都讀 git HEAD 的版本（物件 id 經 D8 核對；工作目錄未 commit 的修改不算）；events_path／twt_dir 只限測試（直接讀檔；
      F3：只給 events_path 時 TWT49U 仍讀 git HEAD，與正式相同）。
      同一日 A、B 都有 → 種類、息值、前收、參考價必須相同（差 ≤1e-9），否則 DataError（事件來源互相矛盾，rc 4）。
      回傳 (EventTable{日期: dict(kind, prev_close, ref_price, value, src, in_events, in_twt)}, 說明)；EventTable.twt_months＝讀到的 TWT49U 月份。"""
    a0 = pd.Timestamp(start) if start is not None else FWD_SEG_START
    a1 = pd.Timestamp(end) if end is not None else pd.Timestamp('2100-12-31')
    an = anchor if (anchor is not None and getattr(anchor, 'kind', '') == 'git') else None
    if events_path is not None:
        ba, la = read_once(events_path)[0], f'測試事件檔 {events_path}'
    else:
        an = an or GitAnchor(FWD)
        ba = an.head_path(E50_EVENTS)
        la = f'{an.desc()}:{E50_EVENTS.relative_to(RS)}'
        if ba is None:
            raise Refused(f'git HEAD 中沒有 {E50_EVENTS}（E2 事件檔），拒跑')
    evs = EventTable()
    for _, r in _ev_csv(ba, la).iterrows():
        d = pd.Timestamp(str(r['date']).strip())
        if not (a0 <= d <= a1):
            continue
        kind = str(r['kind']).strip()
        try:
            pc = float(r['prev_close']); rp = float(r['ref_price'])
            v = float(r['value']) if str(r['value']).strip() else float('nan')
        except ValueError:
            raise DataError(f'事件檔 {la} {d.date()} 數值無法解析（E2）')
        if d in evs:
            raise DataError(f'事件檔 {la} {d.date()} 有重複事件（E2）')
        evs[d] = dict(kind=kind, prev_close=pc, ref_price=rp, value=v, src='etf_0050_events', in_events=True, in_twt=False)
    nb, have = 0, set()
    months = pd.period_range(a0.to_period('M'), min(a1, pd.Timestamp('2100-01-01')).to_period('M'), freq='M') if end is not None else []
    if twt_dir is None and len(months) and an is None:
        an = GitAnchor(FWD)
    lt = f'測試 TWT49U {twt_dir}' if twt_dir is not None else (f'{an.desc()}:{TWT49U_DIR.relative_to(RS)}' if an is not None else '')
    for per in months:
        rel = f'{per.year}/{per.year}-{per.month:02d}.csv.gz'
        if twt_dir is not None:
            f = Path(twt_dir) / rel
            bb = read_once(f)[0] if f.is_file() else None
        else:
            bb = an.head_path(TWT49U_DIR / rel)
        if bb is None:
            continue
        have.add(str(per))
        try:
            df = pd.read_csv(io.BytesIO(gzip.decompress(bb)), dtype=str, keep_default_na=False)
        except Exception as e:
            raise DataError(f'TWT49U 月檔 {rel} 無法解析（{type(e).__name__}；E2）')
        df = df[df['code'].astype(str).str.strip() == E50_CODE]
        for _, r in df.iterrows():
            d = pd.Timestamp(str(r['date']).strip())
            if not (a0 <= d <= a1):
                continue
            nb += 1
            try:
                pc, rp, v = float(r['prev_close']), float(r['ref_price']), float(r['value'])
            except ValueError:
                raise DataError(f'TWT49U 月檔 {rel} {d.date()} 0050 數值無法解析（E2）')
            typ = str(r.get('type', '')).strip()
            if d in evs:
                e = evs[d]
                if e.get('in_twt'):
                    raise DataError(f'TWT49U {d.date()} 0050 有重複事件（E2）')
                if e['kind'] != '息' or typ != '息' or abs(e['value'] - v) > 1e-9 or abs(e['prev_close'] - pc) > 1e-9 or abs(e['ref_price'] - rp) > 1e-9:
                    raise DataError(f'0050 {d.date()} 除權息事件：etf_0050_events（{e["kind"]}，前收 {e["prev_close"]}、參考價 {e["ref_price"]}、息值 {e["value"]}）'
                                    f'與 TWT49U（{typ}，前收 {pc}、參考價 {rp}、值 {v}）不一致（E2／F3；事件來源互相矛盾，須資料組查明）')
                e['src'] = 'etf_0050_events＋twt49u'
                e['in_twt'] = True
            else:
                evs[d] = dict(kind=typ, prev_close=pc, ref_price=rp, value=v, src='twt49u', in_events=False, in_twt=True)
    evs.twt_months = frozenset(have)
    evs.twt_label = lt
    miss = [str(q) for q in months if str(q) not in have]
    return evs, (f'事件 {len(evs)} 筆（{a0.date()}～{a1.date() if end is not None else "…"}；{la}；TWT49U 0050 列 {nb}，月檔 {len(have)}／{len(months)}'
                 + (f'，缺 {miss[:4]}' if miss else '') + '）')


def tick_0050(p):
    """F3：ETF 升降單位（價格 <50：0.01；≥50：0.05）。"""
    return 0.01 if p < 50 else 0.05


def e50_fwd_check(e50, ref_last, src, events=None, tol=RATIO_TOL, raw=None):
    """D1＋E2＋E3＋F3：含息檔在 ref_last（凍結檔最後一日）之後的每一列 x（前一列 p）：
      - x 不是 tsd 市場日 → NotReady（rc 2，等 tsd）；x 或 p 在 tsd 沒有 0050 有成交列（twse）→ DataError；
      - 事件表（events＝load_e50_events 的結果）有 x 的事件（F3：事件必須與 tsd 相符）：
          tsd 顯示一般交易日（change≠0 且 close_p＋change＝close_x）→ DataError（事件與 tsd 矛盾，rc 4）；
          tsd change≠0 時 close_x−change 必須＝參考價（±1 檔位）；事件前收必須＝tsd close_p（差 ≤1e-9×close_p）；
          息：參考價＝前收−息（±1 檔位）；息事件必須在 TWT49U 有該日（該月 TWT49U 未 commit → NotReady；月檔有、無該日 → DataError）；
              adj_x／adj_p＝close_x／(close_p − 息值)；
          分割：事件檔為準（TWT49U 不列分割；TWT49U 有該日 → 種類矛盾）；倍數 k＝round(前收／參考價) ≥2、參考價＝前收／k（±1 檔位）；adj_x／adj_p＝close_x×k／close_p；
          tsd change＝0 且收盤不變（tsd 無法判斷是否除權息）→ 須事件檔與 TWT49U 兩來源皆有，否則 NotReady；
          其他種類 → Refused（人工處理）；
      - 事件表沒有 x、tsd 顯示當日除權息（|close_p＋change_x − close_x| > 1e-6）→ NotReady（rc 2，待事件來源 commit）；
      - 其餘（一般交易日）：adj_x／adj_p＝close_x／close_p。
      比對一律為相對容差：|（adj_x／adj_p）÷ 參考報酬 − 1| ≤ tol（E3：1e-6）；不符 → DataError（rc 4）。回傳說明。"""
    s = e50['adj']
    rows = s.index[s.index > ref_last]
    if not len(rows):
        return f'含息檔無凍結檔最後一日 {pd.Timestamp(ref_last).date()} 之後的列（D1 無需比對）'
    if events is None:
        raise Refused('e50_fwd_check 未取得除權息事件（E2；程式錯誤），拒跑')
    twt_months = getattr(events, 'twt_months', None)
    if twt_months is None:
        raise Refused('e50_fwd_check 的事件表沒有 TWT49U 月份資訊（F3；程式錯誤），拒跑')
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
    gap = [d for d in t.index if a < d <= rows[-1] and d not in s.index]
    if gap:
        raise DataError(f'0050 含息檔缺 {len(gap)} 個 {src.desc} 有 0050 成交列的市場日 {[str(d.date()) for d in gap[:8]]} → 資料缺漏、不是停牌'
                        '（D1／N1；退回資料組補列；E2 不以相隔兩列的收盤比判斷除權息）')
    bad, exd, wait, evbad = [], [], [], []
    for p, x in zip(allp[:-1], allp[1:]):
        re_ = float(s[x]) / float(s[p])
        cp, cx, ch = float(t.loc[p, 'close']), float(t.loc[x, 'close']), float(t.loc[x, 'change'])
        plain = np.isfinite(ch) and abs(cp + ch - cx) <= 1e-6
        tsd_ex = not plain
        ev = events.get(x)
        if ev is not None:
            rp, v = float(ev['ref_price']), float(ev['value'])
            # F3 (a)：事件必須與 tsd 相符
            if plain and abs(ch) > 1e-9:
                evbad.append(f'{x.date()}（{ev["src"]} 有 {ev["kind"]} 事件，但 tsd 當日 change {ch:+g}＝收盤差 {cx - cp:+g}，顯示一般交易日：事件與 tsd 矛盾）'); continue
            if np.isfinite(ch) and abs(ch) > 1e-9 and abs((cx - ch) - rp) > tick_0050(rp) + 1e-9:
                evbad.append(f'{x.date()}（tsd close_x−change＝{cx - ch:g} ≠ 事件參考價 {rp}）'); continue
            if not abs(ev['prev_close'] - cp) <= 1e-9 * max(1.0, cp):
                evbad.append(f'{x.date()}（事件前收 {ev["prev_close"]} ≠ tsd 前一成交日 {p.date()} 收盤 {cp}）'); continue
            if ev['kind'] == '息':
                if not (np.isfinite(v) and 0 < v < cp):
                    evbad.append(f'{x.date()}（息值 {v} 不合理）'); continue
                if abs(rp - (cp - v)) > tick_0050(cp) + 1e-9:
                    evbad.append(f'{x.date()}（參考價 {rp} ≠ 前收 {cp} − 息 {v}（±1 檔位））'); continue
                if not ev.get('in_twt'):
                    if f'{x.year}-{x.month:02d}' not in twt_months:
                        wait.append(f'{x.date()}（息事件只有 {ev["src"]}；TWT49U {x.year}-{x.month:02d} 月檔尚未 commit）'); continue
                    evbad.append(f'{x.date()}（{ev["src"]} 有息事件，但已 commit 的 TWT49U {x.year}-{x.month:02d} 月檔沒有該日 0050：單一來源，不放行）'); continue
                exp, how = cx / (cp - v), f'息 {v}'
            elif ev['kind'] == '分割':
                if ev.get('in_twt'):
                    evbad.append(f'{x.date()}（分割事件卻出現在 TWT49U：種類矛盾）'); continue
                k = round(ev['prev_close'] / rp) if rp > 0 else 0
                if k < 2 or abs(rp - ev['prev_close'] / k) > tick_0050(rp) + 1e-9:
                    evbad.append(f'{x.date()}（分割前收／參考價 {ev["prev_close"]}／{rp} 不合理）'); continue
                exp, how = cx * k / cp, f'分割 1→{k}'
            else:
                raise Refused(f'0050 {x.date()} 的事件種類「{ev["kind"]}」v7 不支援自動核對（只支援息、分割）；拒跑，由總監依 SPEC_v7 人工核對並記入 ERRATA')
            if plain and not (ev.get('in_events') and ev.get('in_twt')) and ev['kind'] == '息':
                wait.append(f'{x.date()}（tsd change＝0 且收盤不變，無法由 tsd 確認除息；須事件檔與 TWT49U 兩來源皆有）'); continue
            if plain and ev['kind'] != '息':
                evbad.append(f'{x.date()}（{ev["kind"]}事件，但 tsd 收盤不變且 change＝0）'); continue
            if not abs(re_ / exp - 1) <= tol:
                bad.append(f'{x.date()}（除權息日 {how}：含息日報酬 {re_:.10f}、應為 {exp:.10f}，相對差 {re_ / exp - 1:+.2e}）')
            else:
                exd.append(f'{x.date()}（{how}，{ev["src"]}）')
        elif tsd_ex:
            wait.append(f'{x.date()}（tsd 顯示除權息、事件來源沒有該日）')
        else:
            rt = cx / cp
            if not abs(re_ / rt - 1) <= tol:
                bad.append(f'{x.date()}（含息日報酬 {re_:.10f}、tsd 收盤比 {rt:.10f}，相對差 {re_ / rt - 1:+.2e}）')
    if evbad:
        raise DataError(f'0050 除權息事件與 tsd／兩來源不符 {len(evbad)} 日：' + '；'.join(evbad[:5]) + '（F3；事件來源或含息檔可能被偽造，退回資料組並由總監查明）')
    if bad:
        dec = _new_row_decimals(raw, ref_last)
        hint = (f'；新增列最少只有 {dec} 位小數：若差異在 1e-6 量級，請資料組依 SPEC_v7 四-1 以 Python repr（或 ≥10 位小數）重新輸出新增列（E3）'
                if dec is not None and dec < 6 else '')
        raise DataError(f'0050 含息檔 {pd.Timestamp(ref_last).date()} 之後有 {len(bad)} 日的日報酬與 {src.desc} 0050 收盤比／除權息事件不符：' + '；'.join(bad[:5]) +
                        f'（D1／E2，相對容差 {tol:g}；退回資料組）' + hint)
    if wait:
        raise NotReady(f'0050 除權息日待事件來源：{wait[:5]}；待資料組更新（TWT49U 月檔、必要時 etf_0050_events.csv）並由總監 commit 後重跑'
                       '（E2／F3；不得以寬鬆界限放行）')
    return (f'{rows[0].date()}～{rows[-1].date()} 共 {len(rows)} 列日報酬＝tsd 0050 收盤比（相對容差 {tol:g}）' +
            (f'；除權息日 {exd} 依事件來源精確核對並與 tsd 相符（E2／F3）' if exd else ''))


def _new_row_decimals(raw, ref_last):
    """E3 訊息輔助：含息檔原始位元組中，ref_last 之後各列 adj 字串的最少小數位數（無法判斷 → None）。"""
    if not raw:
        return None
    ds = []
    for ln in raw.decode('utf-8', 'replace').splitlines()[1:]:
        parts = ln.strip().split(',')
        if len(parts) < 2:
            continue
        try:
            if pd.Timestamp(parts[0]) <= pd.Timestamp(ref_last):
                continue
        except ValueError:
            continue
        v = parts[1].strip()
        ds.append(len(v.split('.', 1)[1]) if '.' in v and 'e' not in v.lower() else 0)
    return min(ds) if ds else None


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


# ================================================================ D5＋E1 tsd 快照（綁 git 已 commit 版本）
SNAP_PREFIX = 'tsd_snapshot_v6_'
NUM_FIELDS = ('open', 'high', 'low', 'close', 'change', 'volume', 'amount')
LATE_KIND = 'TSD-LATE'                 # F2：FWD7-ACCEPT-TSD-LATE <64 位摘要>


def snapshot_name(set_id):
    return f'{SNAP_PREFIX}{set_id}.parquet'


def tsd_keys(a, b, extra=0):
    """[a, b] 涵蓋的 tsd 月檔鍵（YYYY/YYYY-MM.parquet），另加其後 extra 個月（定案判斷用）。"""
    ps = pd.period_range(pd.Timestamp(a).to_period('M'), pd.Timestamp(b).to_period('M') + extra, freq='M')
    return [f'{q.year}/{q.year}-{q.month:02d}.parquet' for q in ps]


def git_blob_id(b, algo='sha1'):
    h = hashlib.new(algo)
    h.update(f'blob {len(b)}\0'.encode() + b)
    return h.hexdigest()


class GitTsd:
    """E1：tsd 上市日 K 的 git 已 commit 版本（正式＝寫死 repo 的 raw/tsd_extra/daily；讀取一律經 GitAnchor 的 D8 物件 id 核對）。"""
    kind = 'git'

    def __init__(self, anchor, root=TSD_DAILY):
        if getattr(anchor, 'kind', '') != 'git':
            raise Refused('GitTsd 需要 git 錨點')
        self.an = anchor
        self.root = Path(os.path.realpath(root))
        try:
            self.relroot = self.root.relative_to(anchor.root).as_posix()
        except ValueError:
            raise Refused(f'tsd 資料夾 {self.root} 不在 repo {anchor.root} 之下（E1）')
        self.head = anchor.head_commit

    def rel(self, key):
        return f'{self.relroot}/{key}'

    def oid(self, commit, key):
        return self.an.entry_oid(commit, self.rel(key))[1]

    def blob(self, oid):
        return self.an.blob_nocache(oid)

    def commits(self, keys, upto):
        return self.an.commits_touching([self.rel(k) for k in keys], upto)

    def has_commit(self, c):
        try:
            return self.an._resolve_commit(c) is not None and self.an.is_ancestor(c)
        except Refused:
            return False

    def worktree(self, key):
        q = self.root / key
        if is_symlink(q):
            raise Refused(f'tsd 檔 {q} 是符號連結（E1）')
        return q.read_bytes() if q.is_file() else None

    def errata_text(self):
        return self.an.errata_text()

    def release_origin(self, line):
        return self.an.release_origin(line)

    def commit_info(self, c):
        return self.an.commit_info(c)

    @property
    def official(self):
        return Path(self.an.root) == REPO_ROOT

    @property
    def desc(self):
        return f'git:{self.relroot}@{self.head[:12]}'


class SimTsd:
    """只限測試：<hist>/c0001、c0002…（字典序，最後一個＝HEAD）各放一份 tsd 資料夾（YYYY/YYYY-MM.parquet），模擬 tsd 的 git 提交歷史；
    worktree＝模擬的工作目錄（預設＝HEAD）。blob id 以 git 的 blob 公式計算。"""
    kind = 'sim'

    def __init__(self, hist, worktree=None, errata=''):
        self.hist = Path(hist)
        self.snaps = sorted(q.name for q in self.hist.iterdir() if q.is_dir()) if self.hist.exists() else []
        self.head = self.snaps[-1] if self.snaps else '(none)'
        self.wt = Path(worktree) if worktree else None
        self._paths = {}
        self._errata = errata

    def oid(self, commit, key):
        q = self.hist / commit / key
        if not q.is_file():
            return None
        o = git_blob_id(q.read_bytes())
        self._paths[o] = q
        return o

    def blob(self, oid):
        b = self._paths[oid].read_bytes()
        if git_blob_id(b) != oid:
            raise Refused(f'模擬 tsd blob {oid[:12]} 內容被改動（測試）')
        return b

    def commits(self, keys, upto):
        return [c for c in self.snaps if c <= upto]

    def has_commit(self, c):
        return c in self.snaps

    def worktree(self, key):
        q = (self.wt if self.wt is not None else self.hist / self.head) / key
        return q.read_bytes() if q.is_file() else None

    def errata_text(self):
        return self._errata

    def release_origin(self, line):
        return dict(commit='(sim)', author='(sim)', time='')

    official = False

    @property
    def desc(self):
        return f'sim:{self.hist.name}@{self.head}'


def sim_tsd_commit(tsd_root, hist):
    """只限測試：把 tsd_root 現況（YYYY/YYYY-MM.parquet）存成 hist 的下一個模擬 commit。回傳 commit 名稱。"""
    hist = Path(hist); hist.mkdir(parents=True, exist_ok=True)
    n = len([q for q in hist.iterdir() if q.is_dir()]) + 1
    d = hist / f'c{n:04d}'
    for f in sorted(Path(tsd_root).glob('*/*.parquet')):
        (d / f.parent.name).mkdir(parents=True, exist_ok=True)
        (d / f.parent.name / f.name).write_bytes(f.read_bytes())
    d.mkdir(exist_ok=True)
    return d.name


def make_tsd_git(anchor, official=False, tsd_sim=None, tsd_daily=None, tsd_git_repo=None):
    """E1：建立 tsd 已 commit 版本的來源。正式＝GitTsd(寫死 repo, raw/tsd_extra/daily)；其餘只限測試：
      tsd_git_repo＝另一個（暫存）git repo，tsd 資料夾＝tsd_daily；tsd_sim＝模擬歷史資料夾（工作目錄＝tsd_daily）；
      SimAnchor 而未給 tsd_sim → 歷史資料夾＝<anchor_sim>_tsdgit（第一次使用時自動以 tsd_daily 現況建立 c0001）；
      SimAnchor 而 tsd_daily 也未給 → 真實 repo 已 commit 的 tsd（唯讀）。"""
    if official:
        if tsd_sim is not None or tsd_daily is not None or tsd_git_repo is not None:
            raise Refused('正式資料夾不接受替代 tsd（--tsd-daily／--tsd-sim／--tsd-git-repo）')
        return GitTsd(anchor, TSD_DAILY)
    if tsd_git_repo is not None:
        if tsd_daily is None:
            raise Refused('--tsd-git-repo 須同時給 --tsd-daily（repo 內的 tsd 資料夾）')
        return GitTsd(GitAnchor(tsd_daily, root=tsd_git_repo, anchor_commit=None, errata_rel='ERRATA.txt'), tsd_daily)   # 測試 repo：根目錄的 ERRATA.txt
    er = anchor.errata_text() if hasattr(anchor, 'errata_text') else ''
    if tsd_sim is not None:
        return SimTsd(tsd_sim, worktree=tsd_daily, errata=er)
    if getattr(anchor, 'kind', '') == 'sim' and tsd_daily is None:
        return GitTsd(GitAnchor(TSD_DAILY), TSD_DAILY)              # 測試：模擬紀錄提交＋真實 repo 已 commit 的 tsd（唯讀）
    if getattr(anchor, 'kind', '') == 'sim':
        hist = Path(str(anchor.sim) + '_tsdgit')
        if (not hist.exists() or not any(q.is_dir() for q in hist.iterdir())) and tsd_daily is not None:
            sim_tsd_commit(tsd_daily, hist)
        return SimTsd(hist, worktree=tsd_daily, errata=er)
    return GitTsd(anchor, tsd_daily or TSD_DAILY)


def _tsd_df(b, columns=TSD_COLS):
    x = pd.read_parquet(io.BytesIO(b), columns=list(columns))
    x['date'] = pd.to_datetime(x['date'].astype(str).str.slice(0, 10), format='%Y-%m-%d')
    return x


def _norm_frame(t, codes=None):
    """快照比對的標準形：只留 codes（None＝全部）、TSD_COLS、code／market 為字串、數值欄 float64、依 (date, market, code) 排序。"""
    t = t.copy()
    t['code'] = t['code'].astype(str); t['market'] = t['market'].astype(str)
    if codes is not None:
        t = t[t['code'].isin(codes)]
    for c in NUM_FIELDS:
        t[c] = pd.to_numeric(t[c], errors='coerce').astype('float64')
    if not np.issubdtype(t['date'].dtype, np.datetime64):
        t['date'] = pd.to_datetime(t['date'].astype(str).str.slice(0, 10), format='%Y-%m-%d')
    return t[list(TSD_COLS)].sort_values(['date', 'market', 'code'], kind='stable').reset_index(drop=True)


def _diff_rows(a, b, limit=500):
    """a（快照）與 b（比對對象）在 (date, market, code) 上的差異：列有／無、數值欄不同（NaN＝NaN）。"""
    k = ['date', 'market', 'code']
    a = a.drop_duplicates(k, keep='first').set_index(k)
    b = b.drop_duplicates(k, keep='first').set_index(k)
    out = []
    for ix in a.index.difference(b.index)[:limit]:
        out.append(dict(date=str(ix[0].date()), market=ix[1], code=ix[2], field='row', snapshot='present', current='absent'))
    for ix in b.index.difference(a.index)[:limit]:
        out.append(dict(date=str(ix[0].date()), market=ix[1], code=ix[2], field='row', snapshot='absent', current='present'))
    com = a.index.intersection(b.index)
    for c in NUM_FIELDS:
        x = a.loc[com, c].to_numpy(float); y = b.loc[com, c].to_numpy(float)
        m = ~((x == y) | (np.isnan(x) & np.isnan(y)))
        for j in np.where(m)[0][:limit]:
            ix = com[j]
            out.append(dict(date=str(ix[0].date()), market=ix[1], code=ix[2], field=c, snapshot=repr(float(x[j])), current=repr(float(y[j]))))
        if len(out) >= limit:
            break
    return out[:limit]


def _snap_from_bytes(filebytes, start, end, codes):
    """E1：由 tsd 月檔位元組（git blob）建立快照：回傳 (parquet 位元組, 標準形 DataFrame, [start, end] 的 tsd 市場日)。與 v5 快照同欄、同篩選。"""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    parts = [_tsd_df(b) for b in filebytes.values()]
    t = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=list(TSD_COLS))
    t = t[(t['date'] >= start) & (t['date'] <= end)]
    md = tsd_market_days(t) if len(t) else pd.DatetimeIndex([])
    n = _norm_frame(t, codes)
    w = n.copy(); w['date'] = w['date'].dt.strftime('%Y-%m-%d')
    buf = io.BytesIO()
    w.to_parquet(buf, index=False, compression='zstd')
    return buf.getvalue(), n, md


def _key_of(d):
    return f'{d.year}/{d.year}-{d.month:02d}.parquet'


def settled_check(tg, keys, days, codes, upto, snap_n):
    """E1＋F1＋F5 定案核對：upto 可達、觸及 keys 的每一個 commit（--full-history，含合併 commit 的每一側），由舊到新逐一看；
    commit c 中「其 tsd 在 d 之後已有 SETTLE_MD 個市場日」的快照日 d，c 的 d 當日 codes 列＝d 的一個定案版本；
    快照（snap_n，標準形）每一日必須＝該日的每一個定案版本（F1：不再只比第一個）。
    F5（git 來源）：c 的 tsd 含晚於 c 的 committer 時間（台北日期）的市場日 → Refused（虛構未來市場日）；c 的 committer 時間早於其父 commit 超過 TIME_SKEW
    → Refused（時間被竄改）；正式 repo 另要求 committer 時間不晚於執行時間＋TIME_SKEW。
    回傳 dict(late＝差異列清單（快照值, 定案版本值, commit）, first＝{日期: 第一個定案 commit}, nseen＝有定案日的 commit 數, pending＝未定案日, n_cmp＝比對的 (blob, 日) 組數)。"""
    days = sorted(pd.DatetimeIndex(days))
    commits = tg.commits(keys, upto)
    info_of = getattr(tg, 'commit_info', None) if getattr(tg, 'kind', '') == 'git' else None
    now_ep = time.time() if getattr(tg, 'official', False) else None
    md_cache, done, first, late = {}, {}, {}, {}
    nseen, n_cmp = 0, 0
    settled_any = set()
    for c in commits:
        vers = {k: tg.oid(c, k) for k in keys}
        allmd = set()
        for k, o in vers.items():
            if o is None:
                continue
            if o not in md_cache:
                md_cache[o] = list(tsd_market_days(_tsd_df(tg.blob(o), ('date', 'market', 'close'))))
            allmd |= set(md_cache[o])
        allmd = sorted(allmd)
        wk = [d for d in allmd if d >= WEEKEND_FROM and d.dayofweek >= 5]
        if wk:
            raise Refused(f'F5：tsd commit {c[:12]} 含 {WEEKEND_FROM.date()} 之後的週末市場日 {[str(d.date()) for d in wk[:4]]}'
                          '（2019 起台股無週六補行交易；虛構週末市場日可讓竄改值提前「定案」），拒跑；須總監查明')
        if info_of is not None:
            ci = info_of(c)
            ct = ci['ctime']
            if ct is not None and allmd:
                tpe = (pd.Timestamp(ct, unit='s') + pd.Timedelta(hours=8)).normalize()
                fut = [d for d in allmd if d > tpe]
                if fut:
                    raise Refused(f'F5：tsd commit {c[:12]}（committer 時間 {pd.Timestamp(ct, unit="s")} UTC，台北 {tpe.date()}）含晚於 commit 時間的市場日 '
                                  f'{[str(d.date()) for d in fut[:4]]}（虛構未來市場日可讓竄改值提前「定案」），拒跑；須總監查明')
            for q in ci['parents']:
                try:
                    pt = info_of(q)['ctime']
                except Refused:
                    pt = None                                   # 淺層邊界之外的父
                if pt is not None and ct is not None and ct < pt - TIME_SKEW:
                    raise Refused(f'F5：tsd commit {c[:12]} 的 committer 時間早於其父 commit {q[:12]} 超過 {TIME_SKEW} 秒（commit 時間被竄改？），拒跑；須總監查明')
            if now_ep is not None and ct is not None and ct > now_ep + TIME_SKEW:
                raise Refused(f'F5：tsd commit {c[:12]} 的 committer 時間 {pd.Timestamp(ct, unit="s")} UTC 晚於現在（commit 時間被竄改？），拒跑；須總監查明')
        if not allmd:
            continue
        arr = np.array(allmd, dtype='datetime64[ns]')
        sett = [d for d in days if len(allmd) - int(np.searchsorted(arr, np.datetime64(d), side='right')) >= SETTLE_MD]
        if not sett:
            continue
        nseen += 1
        for d in sett:
            first.setdefault(str(d.date()), c)
            settled_any.add(d)
        bykey = {}
        for d in sett:
            bykey.setdefault(_key_of(d), []).append(d)
        for k, ds in bykey.items():
            o = vers.get(k)
            ck = o if o is not None else f'(none){k}'
            seen = done.setdefault(ck, set())
            new = [d for d in ds if d not in seen]
            if not new:
                continue
            seen.update(new)
            n_cmp += len(new)
            if o is None:
                xn = _norm_frame(pd.DataFrame(columns=list(TSD_COLS)))
            else:
                x = _tsd_df(tg.blob(o))
                xn = _norm_frame(x[x['date'].isin(new)], codes)
            sx = snap_n[snap_n['date'].isin(new)]
            for r in _diff_rows(sx, xn):
                kk = (r['date'], r['market'], r['code'], r['field'], r['snapshot'], r['current'])
                if kk not in late and len(late) < 500:
                    late[kk] = dict(r, commit=c[:12])
    pending = [d for d in days if d not in settled_any]
    return dict(late=[late[k] for k in sorted(late)], first=first, nseen=nseen, pending=pending, n_cmp=n_cmp, n_commits=len(commits))


def _late_digest(late):
    return sha_text('\n'.join(sorted({f"{r['date']}|{r['market']}|{r['code']}|{r['field']}|{r['snapshot']}|{r['current']}" for r in late})))


def _codes(codes):
    return set(map(str, codes)) | {E50_CODE}


def _wip_only(hb, wb, head_last):
    """F7：工作目錄月檔 wb 是否＝HEAD 版 hb 加上「只多出 HEAD 最後市場日 head_last 之後的列」（每日例行已寫檔、尚未 commit）。"""
    try:
        w = pd.read_parquet(io.BytesIO(wb))
        wd = pd.to_datetime(w['date'].astype(str).str.slice(0, 10), format='%Y-%m-%d')
        old = w[(wd <= head_last).to_numpy()].reset_index(drop=True)
        if hb is None:
            return len(old) == 0 and len(w) > 0
        h = pd.read_parquet(io.BytesIO(hb)).reset_index(drop=True)
        return len(w) > len(h) and list(old.columns) == list(h.columns) and old.equals(h)
    except Exception:
        return False


def _late_fail(late, dg, head, why, explain_hint=True):
    lines = [(r['date'], r['code'], r['field'], r['snapshot'], r['current'], r.get('commit', '')) for r in late[:4]]
    if EXPLAIN[0]:
        print(f'--explain（F2）：定案後修正 {len(late)} 筆，完整摘要 {dg}', flush=True)
        for r in late[:200]:
            print(f"  {r['date']} {r['market']} {r['code']} {r['field']}：快照 {r['snapshot']}、定案版本 {r['current']}（commit {r.get('commit', '')}）", flush=True)
    return Refused(f'E1／F1：快照（git HEAD {head[:12]} 的 tsd）有 {len(late)} 筆與 git 歷史中該日的某個定案版本不同（定案後被改過，含合併 commit 的另一側）：'
                   f'{lines}（快照值, 定案值, commit）；差異摘要前 16 碼 {dg[:16]}。未放行原因：{why}。'
                   '可能是 tsd 被改動以配合面板，或上游在定案後才修正。未寫任何紀錄；須總監查明：完整摘要與明細以 register_inputs_v7 同一指令加 --explain 取得（不寫檔），'
                   f'確認為上游合法修正後依 SPEC_v7 二-15 放行（ERRATA「{REL_SECTION}」章節、單獨 commit、命令列 --accept）'
                   if explain_hint else '')


def make_tsd_snapshot(tg, start, end, codes):
    """D5＋E1＋F1＋F2＋F5＋F7：由 git HEAD 已 commit 的 tsd 建立快照（不讀工作目錄的內容）。
      (a) 快照涵蓋月檔（另加下一個月，定案判斷用）工作目錄必須＝HEAD blob，否則 Refused（rc 5）；
          F7：工作目錄＝HEAD 加上只多出 HEAD 最後市場日之後的列（每日例行已寫、尚未 commit）→ NotReady（rc 2，等例行 commit）；
      (b) HEAD 的 tsd 未涵蓋 end → NotReady；end 之後 HEAD 的 tsd 市場日不足 SETTLE_MD 日（終點尚未定案）→ NotReady（rc 2）；
      (c) 定案核對（settled_check）：快照每一日的列＝git 歷史（--full-history）中該日的每一個定案版本；不同 → Refused，除非依 F2 放行
          （resolve_release('TSD-LATE', 差異摘要)：ERRATA 固定章節＋單獨 commit＋命令列 --accept）。
    回傳 (parquet 位元組, meta；meta['tsd_git'] 記 HEAD commit、每個月檔的 blob id、放行內容）。"""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    cs = _codes(codes)
    keys, keys_s = tsd_keys(start, end), tsd_keys(start, end, extra=1)
    head = tg.head
    fb, info, wts = {}, {}, {}
    for k in keys_s:
        o = tg.oid(head, k)
        wts[k] = (o, tg.worktree(k))
        if o is None:
            continue
        b = tg.blob(o)
        fb[k] = b
        info[k] = dict(oid=o, sha256=sha_bytes(b))
    allmd = sorted(set().union(*[set(tsd_market_days(_tsd_df(b, ('date', 'market', 'close')))) for b in fb.values()])) if fb else []
    bad, wip = [], []
    for k, (o, w) in wts.items():
        b = fb.get(k)
        if o is None:
            if w is not None:
                (wip if (allmd and _wip_only(None, w, allmd[-1])) else bad).append(f'{k}（工作目錄有、HEAD 沒有：未 commit）')
            continue
        if w is None:
            bad.append(f'{k}（HEAD 有、工作目錄沒有）')
        elif w != b:
            (wip if (allmd and _wip_only(b, w, allmd[-1])) else bad).append(f'{k}（工作目錄與 HEAD 不同）')
    if bad:
        raise Refused('E1：登錄快照涵蓋的 tsd 月檔必須是 git HEAD 已 commit 的版本，且工作目錄＝HEAD：' + '；'.join((bad + wip)[:6]) +
                      '。未寫任何紀錄；工作目錄的改動不只是「HEAD 最後市場日之後的新列」（未 commit 的修改或被暫時改動）：請資料組／總監查明並還原或 commit 後重跑')
    if wip:
        raise NotReady('F7：tsd 月檔工作目錄＝HEAD 加上 HEAD 最後市場日 ' + str(allmd[-1].date()) + ' 之後的新列（每日例行已寫檔、尚未 commit）：' + '；'.join(wip[:4]) +
                       '。未寫任何紀錄；待每日例行 commit 後（git status --porcelain research/tw_stock_selection/raw/tsd_extra/daily 為空）重跑')
    if not allmd or allmd[-1] < end:
        raise NotReady(f'git HEAD 已 commit 的 tsd（{tg.desc}）最後市場日 {allmd[-1].date() if allmd else "（無）"} 未涵蓋 {end.date()}（前推區段／含息檔最後一日），'
                       '無法建立登錄快照；待 tsd 更新並 commit 後重跑（D5／E1）')
    after = [d for d in allmd if d > end]
    if len(after) < SETTLE_MD:
        raise NotReady(f'E1：快照終點 {end.date()} 尚未定案（git HEAD 的 tsd 在其後只有 {len(after)} 個市場日，須 ≥{SETTLE_MD}）；'
                       f'上游常在當天或隔天修正，須等 tsd 再 commit {SETTLE_MD - len(after)} 個市場日後重跑登錄（未寫任何紀錄）')
    raw, n, md = _snap_from_bytes({k: fb[k] for k in keys if k in fb}, start, end, cs)
    res = settled_check(tg, keys_s, md, cs, head, n)
    if res['pending']:
        raise NotReady(f'E1：{[str(d.date()) for d in res["pending"][:5]]} 在 git 歷史中尚未定案（程式內部不一致），未寫；待 tsd 再 commit 後重跑')
    late = res['late']
    dg = _late_digest(late) if late else ''
    rel = None
    if late:
        rel, why = resolve_release(tg, LATE_KIND, dg)
        if rel is None:
            raise _late_fail(late, dg, head, why)
    meta = dict(start=str(start.date()), end=str(end.date()), n_rows=int(len(n)), codes='面板 COLS＋0050（全部市場）', codes_sha256=sha_text('\n'.join(sorted(cs))),
                columns=list(TSD_COLS), market_days=[str(x.date()) for x in md], sha256=sha_bytes(raw),
                tsd_git=dict(kind=tg.kind, src=tg.desc, head_commit=head, files=info, keys=keys, settle_keys=keys_s, settle_md=SETTLE_MD,
                             settled_by=[str(x.date()) for x in after[:SETTLE_MD]], history_commits=res['nseen'], history_commits_all=res['n_commits'],
                             full_history=True, settled_versions_compared=res['n_cmp'],
                             first_settled_commits=sorted(set(res['first'].values())), late_n=len(late), late_digest=dg, late_accepted=bool(rel),
                             release=rel, late=late[:50]),
                rule='D5＋E1＋F1：快照＝git HEAD 已 commit 的 tsd（工作目錄＝HEAD）；每日＝該日的每一個定案版本（--full-history）；A5／A6／N4 一律對本快照比對，'
                     '驗收與閘門依記錄的 commit／blob 由 git 重建核對；登錄後 tsd 的修正只記錄於 tsd_revisions_v6.csv（v6／v7 共用）')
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
                file=str(p), sha256=h, meta=meta)


def verify_snapshot_git(tg, snap, codes):
    """E1＋F1＋F2（驗收、閘門）：(1) 記錄的 tsd commit 必須存在且是 HEAD 的祖先；(2) 該 commit 中每個月檔的 blob id／sha＝登錄值；(3) 由這些 blob 重建快照，
    與快照檔逐值相同、市場日相同；(4) 代號集合摘要相同；(5) 以 v7 規則（--full-history、每一個定案版本、F5）重做定案核對，差異摘要必須＝登錄值；
    有差異者每次使用都須依 F2 放行（ERRATA 固定章節＋單獨 commit＋命令列 --accept）。v6 登錄的快照同樣以 v7 規則核對。不符 → Refused。"""
    meta = snap.get('meta') or {}
    g = meta.get('tsd_git') or {}
    if not g.get('head_commit') or not g.get('files'):
        raise Refused(f'tsd 快照 {Path(snap["file"]).name} 沒有 git 綁定紀錄（v6／v7 E1 要求快照由已 commit 的 tsd 建立），拒跑；須以 register_inputs_v7 重新登錄')
    if g.get('kind') != tg.kind:
        raise Refused(f'tsd 快照的來源種類 {g.get("kind")} 與本次 {tg.kind} 不同，拒跑（E1）')
    head = g['head_commit']
    if not tg.has_commit(head):
        raise Refused(f'E1：tsd 快照記錄的 commit {head[:12]} 不存在或不是目前 HEAD 的祖先（歷史被改寫或分支不對），拒跑；須總監查明')
    cs = _codes(codes)
    if sha_text('\n'.join(sorted(cs))) != meta.get('codes_sha256'):
        raise Refused('E1：面板代號集合與登錄快照記錄的不同，拒跑')
    fb = {}
    for k, inf in g['files'].items():
        o = tg.oid(head, k)
        if o != inf.get('oid'):
            raise Refused(f'E1：tsd 月檔 {k} 在 commit {head[:12]} 的 blob {str(o)[:12]} ≠ 登錄 {str(inf.get("oid"))[:12]}，拒跑')
        b = tg.blob(o)
        if sha_bytes(b) != inf.get('sha256'):
            raise Refused(f'E1：tsd 月檔 {k} 的 sha 與登錄不符，拒跑')
        fb[k] = b
    keys = g.get('keys') or tsd_keys(meta['start'], meta['end'])
    _, n2, md2 = _snap_from_bytes({k: fb[k] for k in keys if k in fb}, meta['start'], meta['end'], cs)
    n1 = _norm_frame(snap['df'])
    if not n1.equals(n2):
        d = _diff_rows(n1, n2, limit=10)
        raise Refused(f'E1：tsd 快照 {Path(snap["file"]).name} 與由 git commit {head[:12]} 重建的內容不同 {d[:4]}（快照檔與已 commit 的 tsd 不符），拒跑；須總監查明')
    if [str(x.date()) for x in md2] != list(meta.get('market_days', [])) or not pd.DatetimeIndex(md2).equals(pd.DatetimeIndex(snap['market_days'])):
        raise Refused('E1：tsd 快照的市場日與由 git 重建的不同，拒跑')
    res = settled_check(tg, g.get('settle_keys') or tsd_keys(meta['start'], meta['end'], 1), md2, cs, head, n2)
    if res['pending']:
        raise Refused(f'E1：快照日期 {[str(d.date()) for d in res["pending"][:5]]} 在記錄的 commit 時尚未定案，與登錄紀錄矛盾，拒跑')
    late = res['late']
    dg = _late_digest(late) if late else ''
    if dg != g.get('late_digest', ''):
        raise Refused(f'E1／F1：以 v7 規則（--full-history、每一個定案版本）重做定案核對的差異摘要 {dg[:16] or "（無差異）"} 與登錄紀錄 '
                      f'{str(g.get("late_digest"))[:16] or "（無差異）"} 不同（例 {[(r["date"], r["code"], r["field"], r["snapshot"], r["current"], r.get("commit")) for r in late[:3]]}），拒跑；'
                      '須總監查明（v6 登錄的組若因合併 commit 的另一側而不符，屬 MON-57 F1 情形，須重新登錄並記入 ERRATA）')
    if late:
        rel, why = resolve_release(tg, LATE_KIND, dg)
        if rel is None:
            raise Refused(f'E1／F2：快照含定案後修正 {len(late)} 筆（摘要前 16 碼 {dg[:16]}），本次未放行：{why}，拒跑')
    return f'快照＝git {head[:12]} 的 tsd 重建（{len(fb)} 個月檔、{len(n2)} 列）；定案核對 {len(md2)} 日（--full-history {res["n_commits"]} 個 commit）' + \
        (f'；已放行定案後修正 {len(late)} 筆' if late else '')


REV_COLS = ['run_utc', 'tool', 'set_id', 'snapshot_file', 'snapshot_sha256', 'date', 'code', 'market', 'field', 'snapshot', 'current', 'key', 'current_commit']


def committed_revisions(tg, snap, codes, limit=500):
    """D5＋E1＋E8：git HEAD 已 commit 的 tsd 與快照在快照範圍、快照代號上的差異（登錄後的修正）。讀 git blob（不可變），不會因 tsd 正在更新而略過。
    回傳 (差異列清單, 說明)。只記錄、不阻擋（快照已於登錄時核對過 git 歷史）。"""
    meta = snap.get('meta') or {}
    keys = (meta.get('tsd_git') or {}).get('keys') or tsd_keys(snap['start'], snap['end'])
    fb = {}
    for k in keys:
        o = tg.oid(tg.head, k)
        if o is not None:
            fb[k] = tg.blob(o)
    _, cur, _ = _snap_from_bytes(fb, snap['start'], snap['end'], _codes(codes))
    revs = _diff_rows(_norm_frame(snap['df']), cur, limit)
    return revs, f'git HEAD {tg.head[:12]} 已 commit 的 tsd 對快照差異 {len(revs)} 筆（E8：比對已 commit 版本，不受 tsd 原地更新影響）'


def record_revisions(out_dir, anchor, revs, set_id, snap, tool, run_utc, current_commit=''):
    """D5：把 tsd 登錄後的修正（HEAD tsd≠快照）追加到 tsd_revisions_v6.csv（只追加；同一組、同一欄、同一對值只記一次）。回傳新增列數。"""
    if not revs:
        return 0
    p = Path(out_dir) / 'tsd_revisions_v6.csv'
    seen = {r['key'] for r in ever_rows(anchor, p.name)} if anchor is not None else set()
    seen |= {r['key'] for r in read_rows(p)}
    n = 0
    for r in revs:
        key = f"{set_id}|{r['date']}|{r['market']}|{r['code']}|{r['field']}|{r['snapshot']}|{r['current']}"
        if key in seen:
            continue
        append_row(p, REV_COLS, dict(r, run_utc=run_utc, tool=tool, set_id=set_id, snapshot_file=Path(snap['file']).name, snapshot_sha256=snap['sha256'], key=key,
                                     current_commit=current_commit))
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
            raise Refused(f'{p} 表頭與 v7 欄位不同（可能是舊版檔），拒絕追加')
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
        return p not in (_real(NAV_HIST), _real(HIST_REF), _real(CODE_V7))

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
