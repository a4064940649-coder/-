#!/usr/bin/env python3
"""MIX-05 前推工具 v3 共用程式庫（FWD-02，2026-12-06；修正 MON-53 勘誤 1～9）。一律 python3 -I -B。不連網、不下單。
v2 檔（fwdv2lib.py 等）一律不改；v3 程式只 import 本檔與 loader_v3。不含任何策略規則；規則一律以 PREREG.txt 與凍結程式為準。

本檔比 fwdv2lib 多的部分（對應 MON-53 勘誤）：
  [2][3] 「以 git 已 commit 版本為準」：GitAnchor 只呼叫唯讀的 git show／ls-files／log／diff／status（--no-optional-locks、清掉 GIT_* 環境變數），
         check_records() 要求正式紀錄（tracker、評估 ledger／JSON、驗收 ledger／JSON、輸入組登錄、名單）工作目錄＝HEAD，且在 git 歷史中
         JSON 從未改過、CSV 只追加、沒有被刪過；不符即拒跑。SimAnchor 以快照資料夾模擬提交歷史，只限測試（正式路徑一律禁止）。
  [6]    交叉日曆改比「判斷日以前」的該月交易日集合（cross_check）：交叉來源未涵蓋判斷日 → NotReady（拒寫）；不同 → DataError。
  [7]    正式路徑辨識改用 os.path.samefile／inode（is_same_file、is_official_dir、is_official_tracker）；正式紀錄有硬連結（st_nlink>1）即拒。
  [8]    verify_code：核對「實際被 import 的模組」的 __file__（realpath）是正式路徑且 sha 與 CODE_v3.sha256 相符；正在執行的程式必須是正式路徑；
         正式模式另要求 __main__＝正式程式本身、python -I、所有登錄檔與 HEAD 相同（已 commit）；掃描 sys.modules，研究目錄下未登錄的模組 → 拒。
  [5]    InputRecorder：載入期間以 audit hook（open 事件）＋包住 pandas.read_parquet 記錄「實際讀到的每一個輸入檔」，算 manifest（路徑＋sha）。
         d_digest()／panel_digest()：≤2026-10-22 載入後陣列與原始面板陣列的逐位元組摘要（依參考代號對齊欄位；NaN 正規化）。
交易日曆來源同 v2：主＝raw/tsd_extra/daily（market=twse、有收盤 ≥300 檔）；交叉＝raw/ext_ownership/trading_days.txt。"""
import os, sys, csv, glob, json, fnmatch, hashlib, subprocess, time
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents' / 'mix05'
FWD = MIX5 / 'forward'
CODE_V3 = FWD / 'CODE_v3.sha256'
OFFICIAL_TRACKER = FWD / 'forward_tracker.csv'
HIST_REF = FWD / 'hist_ref_v3.json'
NAV_HIST = MIX5 / 'nav_hist.csv.gz'
PRIMARY_CAL = RS / 'raw' / 'tsd_extra' / 'daily'
SECONDARY_CAL = RS / 'raw' / 'ext_ownership' / 'trading_days.txt'
CAL_MIN_STOCKS = 300
TPE_CLOSE_UTC = pd.Timedelta(hours=5, minutes=30)      # 台北 13:30 收盤＝UTC 05:30
HIST_END = pd.Timestamp('2026-10-22')
TOOL = 'v3'
# 正式紀錄（只看輸出資料夾頂層的檔名）：工作目錄必須＝HEAD，git 歷史中 JSON 不得改、CSV 只追加、不得刪除
RECORD_PATTERNS = ('forward_tracker.csv', 'forward_eval_v3_ledger.csv', 'forward_eval_v3_*.json', 'acceptance_v3_ledger.csv', 'acceptance_v3_*.json',
                   'inputs_registry.csv', 'inputs_manifest_*.json', 'picks_ledger.csv', 'picks_*.csv',
                   # 舊版（v2）正式紀錄檔名：若出現也一併納入鎖定（v2 工具已停用，不應產生）
                   'forward_eval_v2_ledger.csv', 'forward_eval_v2_*.json', 'acceptance_*.json')


class DataError(Exception):
    """輸入資料本身有錯（空白值、重複日期、非交易日列、無法解析、主／交叉日曆不一致）：直接報錯、不寫任何列。"""


class Refused(Exception):
    """程序拒絕（sha 不符、鎖定、git 未 commit、資料不足等）：不寫任何結果。"""


class NotReady(Refused):
    """資料尚未齊備（例：交叉日曆尚未涵蓋判斷日）：等資料更新後重跑。"""


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_text(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


def utc_now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


# ================================================================ [7] 正式路徑辨識（samefile／inode）
def is_same_file(a, b):
    """兩路徑是否指向同一個檔案或資料夾（os.path.samefile：同 st_dev＋st_ino；符號連結、硬連結、../ 變體、bind mount 都認得）。"""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def is_official_dir(d):
    return is_same_file(d, FWD)


def is_official_tracker(p):
    """正式 tracker：與 forward/forward_tracker.csv 同一檔（inode），或其所在資料夾就是 forward/ 且檔名相同（檔案尚未建立時）。"""
    p = Path(p)
    if p.exists() and OFFICIAL_TRACKER.exists() and is_same_file(p, OFFICIAL_TRACKER):
        return True
    return p.name == OFFICIAL_TRACKER.name and is_same_file(p.parent if str(p.parent) else '.', FWD)


def nlink(p):
    try:
        return os.stat(p).st_nlink
    except OSError:
        return 0


# ================================================================ [2] git 錨點（唯讀）
_GIT_READ = ('show', 'ls-files', 'log', 'diff', 'status')


def find_repo_root(p):
    p = Path(p).resolve()
    for q in [p] + list(p.parents):
        if (q / '.git').exists():
            return q
    return None


class GitAnchor:
    """正式紀錄的「已 commit 版本」。只執行唯讀 git 子指令（show／ls-files／log／diff／status），
    一律加 --no-optional-locks（不刷新 index）、清掉 GIT_DIR／GIT_WORK_TREE 等 GIT_* 環境變數（防止指向假 repo）。"""
    kind = 'git'

    def __init__(self, out_dir):
        self.out = Path(out_dir).resolve()
        self.root = find_repo_root(self.out)
        if self.root is None:
            raise Refused(f'{self.out} 不在 git 工作樹內：正式紀錄以 git 已 commit 的版本為準，無法核對，拒跑')
        self.prefix = self.out.relative_to(self.root).as_posix()
        if self._git('log', '-1', '--format=%H').returncode != 0:
            raise Refused(f'git log 失敗（{self.root}），無法核對已 commit 版本，拒跑')
        self.head_commit = self._git('log', '-1', '--format=%H').stdout.decode().strip()

    def _git(self, *args):
        assert args[0] in _GIT_READ, f'只准唯讀 git 指令：{args[0]}'
        env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        env.update(GIT_OPTIONAL_LOCKS='0', GIT_CONFIG_NOSYSTEM='1', GIT_TERMINAL_PROMPT='0', LC_ALL='C')
        return subprocess.run(['git', '--no-optional-locks', '-C', str(self.root), *args], capture_output=True, env=env, timeout=300)

    def rel(self, name):
        return f'{self.prefix}/{name}' if self.prefix else name

    def head(self, name):
        p = self._git('show', f'HEAD:{self.rel(name)}')
        return p.stdout if p.returncode == 0 else None

    def head_path(self, path):
        """repo 內任一檔（絕對路徑）在 HEAD 的內容；不在 HEAD → None。"""
        r = Path(os.path.realpath(path)).relative_to(self.root).as_posix()
        p = self._git('show', f'HEAD:{r}')
        return p.stdout if p.returncode == 0 else None

    def names_ever(self):
        p = self._git('log', '--format=', '--name-only', '--', f'{self.prefix}/' if self.prefix else '.')
        out = set()
        for line in p.stdout.decode('utf-8', 'replace').splitlines():
            line = line.strip().strip('"')
            if line.startswith(self.prefix + '/'):
                rest = line[len(self.prefix) + 1:]
                if '/' not in rest:
                    out.add(rest)
        return out

    def history(self, name):
        """由舊到新：[(commit, bytes 或 None＝該 commit 刪除)]。"""
        p = self._git('log', '--format=%H', '--', self.rel(name))
        out = []
        for c in reversed(p.stdout.decode().split()):
            q = self._git('show', f'{c}:{self.rel(name)}')
            out.append((c[:12], q.stdout if q.returncode == 0 else None))
        return out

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

    def desc(self):
        return f'模擬提交（測試用 {self.sim}，HEAD {self.head_commit}）'


def sim_commit(out_dir, sim_dir):
    """測試用：把 out_dir 頂層的正式紀錄檔複製成一個新快照（＝模擬總監 commit）。"""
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
    """正式紀錄核對（勘誤 2、3）：每個紀錄檔 (a) 工作目錄內容＝HEAD（未 commit 的新增／修改／刪除一律拒）；(b) git 歷史中 JSON 從未改過、
    CSV 每一版都以前一版為前綴（只追加）、曾存在過的檔沒有被刪；(c) 沒有硬連結。回傳 {檔名: sha}（HEAD＝工作目錄）。"""
    out = Path(out_dir)
    names = {n for n in anchor.names_ever() if is_record(n)}
    if out.exists():
        names |= {p.name for p in out.iterdir() if p.is_file() and is_record(p.name)}
    bad, ok = [], {}
    for n in sorted(names):
        p = out / n
        w = p.read_bytes() if p.exists() else None
        h = anchor.head(n)
        if w != h:
            st = '工作目錄有、HEAD 沒有（未 commit）' if h is None else ('HEAD 有、工作目錄沒有（被刪）' if w is None else '內容與 HEAD 不同（未 commit 的修改）')
            bad.append(f'{n}：{st}')
            continue
        if p.exists() and nlink(p) > 1:
            bad.append(f'{n}：有硬連結（st_nlink={nlink(p)}）')
        prev, seen = None, False
        for c, b in anchor.history(n):
            if b is None:
                if seen:
                    bad.append(f'{n}：在提交 {c} 被刪除（正式紀錄不得刪）')
                continue
            if prev is not None:
                if n.endswith('.json') and b != prev:
                    bad.append(f'{n}：在提交 {c} 內容被改（JSON 只新建、不得改）')
                elif n.endswith('.csv') and not b.startswith(prev):
                    bad.append(f'{n}：在提交 {c} 不是只追加（舊內容被改或刪）')
            prev, seen = b, True
        if w is not None:
            ok[n] = sha_bytes(w)
    if bad:
        raise Refused(f'正式紀錄與 git 已 commit 版本不符（{anchor.desc()}）：' + '；'.join(bad[:8]) + ('…' if len(bad) > 8 else '') +
                      '。正式紀錄以 git 已 commit 的版本為準：請總監先 commit 上一次的輸出（或查明改動）再跑')
    return ok


def committed_rows(out_dir, anchor, name):
    """從 HEAD（＝工作目錄，check_records 已核對）讀 CSV 列。"""
    b = anchor.head(name)
    if b is None:
        return []
    import io
    return list(csv.DictReader(io.StringIO(b.decode('utf-8'))))


def ever_rows(anchor, name):
    """git 歷史中任一版本出現過的 CSV 列（防止「刪列後 commit」）。"""
    import io
    seen = []
    for _, b in anchor.history(name):
        if b is not None:
            for r in csv.DictReader(io.StringIO(b.decode('utf-8'))):
                if r not in seen:
                    seen.append(r)
    return seen


# ================================================================ [8] CODE_v3.sha256 核對（實際 import 的模組）
# 模組名 → 相對 agents/mix05/ 的登錄路徑
MODULES = {'fwdv3lib': 'forward/fwdv3lib.py', 'loader_v3': 'forward/loader_v3.py', 'mix05lib': 'mix05lib.py', 'mix04lib_copy': 'mix04lib_copy.py',
           'mix02_mixlib_copy': 'mix02_mixlib_copy.py', 'forward_eval': 'forward_eval.py', 'swinglib': '../swing02/swinglib.py',
           'cslib': '../o_ext_canslim_xs/cslib.py', 'longlib': '../long_base_v3/longlib.py',
           'monthly_check_v3': 'forward/monthly_check_v3.py', 'forward_eval_v3': 'forward/forward_eval_v3.py', 'picks_snapshot_v3': 'forward/picks_snapshot_v3.py',
           'acceptance_check_v3': 'forward/acceptance_check_v3.py', 'register_inputs_v3': 'forward/register_inputs_v3.py'}
DATA_DEPS = ['PREREG.txt', 'nav_hist.csv.gz', 'forward/hist_ref_v3.json']


def read_code(path=CODE_V3):
    p = Path(path)
    if not p.exists():
        raise Refused(f'{p} 不存在：v3 程式尚未定版，拒絕寫入')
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


def verify_code(script_path, code_file=None, official=False, anchor=None):
    """勘誤 8：
      (1) 正在執行的程式（script_path）realpath 必須是 forward/ 下的正式檔，sha 與 CODE_v3 相符；
      (2) sys.modules 中每個已載入的登錄模組，其 __file__ realpath 必須＝登錄路徑、sha 相符（不是「正式路徑的檔」而是「實際 import 的檔」）；
      (3) sys.modules 中任何 __file__ 位在 research/ 下、卻不在登錄清單的模組 → 拒（防止旁邊放一個假模組）；
      (4) PREREG.txt＝PREREG.sha256；DATA_DEPS（PREREG、nav_hist、hist_ref_v3.json）sha 相符；
      (5) 正式模式：__main__ 必須就是正式程式本身（不得由其他程式 import 後呼叫）、必須 python3 -I；CODE_v3 與所有登錄檔須與 git HEAD 相同（已 commit）。"""
    cf = Path(code_file) if code_file else CODE_V3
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
    reg_files = {_real(MIX5 / rel): rel for rel in MODULES.values()}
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
    if official:
        mm = sys.modules.get('__main__')
        mf = _real(getattr(mm, '__file__', '') or '')
        if mf != sp:
            bad.append(f'正式模式必須直接執行正式程式（__main__＝{mf or "互動／-c"}，不是 {sp}）')
        if not sys.flags.isolated:
            bad.append('正式模式必須以 python3 -I 執行')
        if code_file is not None and not is_same_file(code_file, CODE_V3):
            bad.append('正式模式不接受替代 CODE 檔')
        if anchor is not None and anchor.kind == 'git':
            for rel in sorted(set(exp) | {'forward/CODE_v3.sha256'}):
                p = MIX5 / rel
                if not p.exists():
                    continue
                try:
                    h = anchor.head_path(p)
                except ValueError:
                    h = None           # repo 外的檔（不會發生：登錄檔都在 research/ 下）
                if h is None or h != p.read_bytes():
                    bad.append(f'{rel} 未 commit 或與 HEAD 不同')
    if bad:
        raise Refused('程式或依賴檔核對不符（CODE_v3.sha256／實際 import 的模組），拒寫：' + '；'.join(bad[:10]))
    return dict(code_v3_sha256=sha(cf), script_sha256=got, prereg_sha256=prereg, modules_verified=sorted(loaded))


# ================================================================ 交易日曆（同 v2）＋[6] 交叉核對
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
    """同 v2：回傳 (日期 or None, confirm, 說明)。"""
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
    """勘誤 6：交叉來源核對。
      (1) cal2 必須涵蓋 [a, need]（need＝判斷日／訊號日／窗末），否則 NotReady（拒寫，等交叉來源更新）；
      (2) 比對範圍＝[a, min(ext, cal2 最後一日)]（ext＝該月最後日曆日／該年 12-31；交叉來源若已有判斷日之後、同月的日期也一併比），
          兩來源日期集合必須完全相同，否則 DataError（拒寫）；
      (3) per 給定時：交叉來源必須「自己」也能以同一套規則確認 per 月最後交易日（有下月日期、或最後一日＝月底最後日曆日、或 --assume-last 的同一限制），
          且結果＝need；不能確認 → NotReady，不同 → DataError。回傳說明字串。"""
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
    """s 之後到執行當日（台北日期）為止的交易日數（以日曆已有的日期計；日曆未到的日子以平日估計）。"""
    now = pd.Timestamp(now_utc.replace('Z', '')) + pd.Timedelta(hours=8)
    today = now.normalize()
    d = cal['dates']
    n = int(((d > s) & (d <= today)).sum())
    if len(d) and d[-1] < today:
        n += int(len(pd.bdate_range(d[-1] + pd.Timedelta(days=1), today)))
    return n


# ================================================================ 嚴格讀檔（同 v2）
def read_strict(path, value_cols, required=None):
    p = Path(path)
    df = pd.read_csv(p, dtype=str, keep_default_na=False)
    need = ['date'] + list(required or value_cols)
    miss = [c for c in need if c not in df.columns]
    if miss:
        raise DataError(f'{p.name} 缺欄位 {miss}')
    for c in need:
        bl = df.index[df[c].astype(str).str.strip() == ''].tolist()
        if bl:
            raise DataError(f'{p.name} 欄 {c} 有空白值：第 {[i + 2 for i in bl[:5]]} 行（日期 {df.loc[bl[:5], "date"].tolist()}）')
    try:
        d = pd.to_datetime(df['date'].str.strip(), format='%Y-%m-%d')
    except (ValueError, TypeError) as e:
        raise DataError(f'{p.name} 有無法解析的日期：{e}')
    dup = d[d.duplicated(keep=False)]
    if len(dup):
        raise DataError(f'{p.name} 有同日重複列：{sorted(set(dup.dt.strftime("%Y-%m-%d")))[:5]}（共 {len(dup)} 列）')
    out = pd.DataFrame(index=pd.DatetimeIndex(d, name='date'))
    for c in need[1:]:
        v = pd.to_numeric(df[c].str.strip(), errors='coerce').to_numpy(float)
        bad = ~np.isfinite(v) | (v <= 0)
        if bad.any():
            ii = np.where(bad)[0][:5]
            raise DataError(f'{p.name} 欄 {c} 有非數值或非正值：日期 {df["date"].iloc[ii].tolist()}')
        out[c] = v
    return out.sort_index()


def rows_not_in_calendar(dates, cal):
    c = cal['dates']
    if not len(c):
        return []
    x = dates[(dates >= c[0]) & (dates <= c[-1])]
    return [str(v.date()) for v in x.difference(c)]


# ================================================================ 只追加 CSV（同 v2）
def read_rows(path):
    p = Path(path)
    if not p.exists():
        return []
    with open(p, newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def append_row(path, cols, row):
    p = Path(path)
    assert p.suffix == '.csv', f'{p} 不是 .csv'
    new = not p.exists()
    if not new:
        if nlink(p) > 1:
            raise Refused(f'{p} 有硬連結（st_nlink={nlink(p)}），拒絕追加')
        with open(p, newline='', encoding='utf-8') as f:
            head = next(csv.reader(f), None)
        if head != list(cols):
            raise Refused(f'{p} 表頭與 v3 欄位不同（可能是舊版檔），拒絕追加')
        before = p.read_bytes()
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, 'a', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(cols))
        if new:
            w.writeheader()
        w.writerow({c: row.get(c, '') for c in cols})
    if not new:
        assert p.read_bytes().startswith(before), f'{p} 追加後舊內容被改動'


def write_json_new(path, obj):
    with open(path, 'x', encoding='utf-8') as f:            # 'x'：已存在即失敗，不覆寫
        json.dump(obj, f, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o))
    return sha(path)


# ================================================================ [5] 實際讀到的輸入檔（manifest）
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
    """with InputRecorder() as rec: …載入… → rec.files（實際讀到的資料檔 realpath，排除 Python 程式庫與程式碼檔）。
    open() 以 audit hook 記錄；pandas.read_parquet（pyarrow 以 C++ 開檔，不經 Python open）另包一層記錄路徑。"""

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
            if p in (_real(NAV_HIST), _real(HIST_REF), _real(CODE_V3)):
                continue                   # 程式自己的參考檔（nav_hist、hist_ref、CODE_v3）不算輸入（另由 CODE_v3 核對）
            out.append(p)
        return out


def manifest_of(files):
    m = {p: sha(p) for p in sorted(files)}
    return dict(files=m, n_files=len(m), manifest_sha256=sha_text(''.join(f'{h}  {p}\n' for p, h in m.items())))


# ================================================================ [5] ≤2026-10-22 陣列摘要
def _canon(a):
    a = np.ascontiguousarray(a)
    if a.dtype.kind == 'f':
        a = a.copy(); a[np.isnan(a)] = np.nan          # NaN 正規化（payload 不同不算差異）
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
    """凍結 load_real() 在 END＝2026-10-22 載入後的 D：每個陣列依參考代號 ref_cols 對齊欄位後逐位元組 sha。
    排除：info（除權息修正統計）、ci（代號→欄位對照，由 COLS 決定）、rate_last（利率檔最後月份字串；利率值本身以 RATE 逐日比對）。
    REV（月營收表）只比 ≤ rev_last 的月份（2026-10 以後的月營收在 10-22 尚未公布，屬正常延伸）；FIN 事件依（代號、年、季、可得日）排序後比，
    只比參考代號的事件。新面板多出的代號：≤10-22 必須完全無價（has 全 False、MK 全 0），否則列為差異。"""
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
    F = D['FIN'].copy()
    cols = np.asarray(D['COLS']).astype(str)
    F['code'] = cols[F['j'].to_numpy()]
    F = F[F['code'].isin(set(ref_cols))].sort_values(['code', 'y', 'q', 'avail'], kind='stable')
    out['FIN'] = sha_text('\n'.join(f'{c},{y},{q},{a},{g!r}' for c, y, q, a, g in zip(F['code'], F['y'], F['q'], F['avail'], F['g'])))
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
    """原始面板快取（panel_cs.npz：O、C、AMT、CHG、MK；innov.npz：A）≤ end 的列，依參考代號對齊後逐位元組 sha；日期軸也比。"""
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


# ================================================================ 合成測試專用（同 v2）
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
