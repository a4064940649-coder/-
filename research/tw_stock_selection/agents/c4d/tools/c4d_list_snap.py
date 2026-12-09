#!/usr/bin/env python3
"""C4-D 全額交割／變更交易方法名單與上游處置備份的取得時間戳快照（資料組；PREREG v1.7 14.1(2)(4)、U-03、R-09、U-07；
D-078 M2／M3、D-084 ②；MON_AUDIT8 第四節 P7、P8）。

來源（不開新來源）：只讀上游 tw-stock-data（https://github.com/jb7k6295r7-bot/tw-stock-data）本機 clone 的 git 物件，
  也就是 raw/tsd_extra/update_daily.py 既有讀取的同一批檔：
    上市全額交割名單  data/universe/fulldelivery/<日期>.csv  → feed fulldelivery_twse
    上櫃變更交易方法等 data/universe/chtm/<日期>.csv         → feed chtm_tpex
    上游處置名單備份  data/meta/disposal.csv                → 逐列 git 首見（14.1(2)、U-07 備援收到來源）
    上游下市名單      data/meta/delisted.csv                → feed delisted_meta（整檔；7.4(a) 價格快照 delisted 旗標用）
    另只補抓（不快照）data/universe/exright、etfsplit 中資料日期 ≥ since 的檔，供 c4d_e50_events.py 離線讀取。
  不連官方端點、不 checkout、不執行上游任何程式；clone 的 origin 必須是上列網址（否則拒絕）。

每次執行最多 2 次網路動作（間隔 ≥ 3.2 秒；跨程序以 <out>/.state/.last_request 計；--no-fetch 時略過 ①）：
  ① git fetch origin（新 commit 與目錄表；blob:none 部分 clone 不抓內容）；
  ② 需要而本機沒有的檔案內容一次批次抓回（與 update_daily.fetch_blobs 同法）；本機都有則不發。
  遇 HTTP 403、429、307、rate limit、「安全性」頁 → 記「未取得」、不重試、不繞過，結束碼 3；其他網路失敗 → 記「未取得」，結束碼 2。

輸出（--out，預設 agents/c4d/list_pipeline；全部只追加，既有檔不覆寫）：
  snapshots/<feed>/<資料日期>__<blob 前 12 碼>.csv  上游原檔逐位元原樣（欄位須在白名單內，否則不落檔、記 parse_error）；
      同一資料日期上游事後改版 → 另存一檔（blob 不同），舊檔保留。附 .sha256，並追加 SHA256SUMS。
  first_seen.csv   每個 (feed, 上游路徑, blob) 一列：feed,market,data_date,upstream_path,blob_sha,snapshot,sha256,rows,
                   received_utc（本程式第一次取得內容的 UTC 時間＝「取得時間戳」），upstream_commit,upstream_commit_time（引入此 blob 的上游 commit，
                   upstream_time_ok＝0 表示該 commit 是淺 clone 邊界、時間只是上限）,run_id。
  disp_upstream_firstseen.csv  上游 disposal.csv 每個鍵 (market,code,announce_date,start_date,end_date) 第一次出現：
                   名單欄位（name,sec_kind,count,reason）＋upstream_commit,upstream_commit_time,received_utc,baseline,run_id。
                   baseline＝1：第一次同步時就已在檔內，上游首見時間不可得（只記本程式收到時間）。只存名單欄位，不存其他欄。
  runs.jsonl       每次執行一行（tip、網路動作次數與結果、新增檔數、新增鍵數、狀態）；unfetched.jsonl「未取得」紀錄。
  狀態：.state/.last_request、.state/.lock、.state/disp_tip（上次處理到的上游 commit）。

取得時間戳的用法（U-03、R-09；D-078 M3）：pick_list(out, market, X, min_date) 取 received_utc 早於 X 日台北 09:00、且資料日期 ≥ min_date
  的最近一份（資料日期最大；同日多版取 09:00 前最後收到者）；無 → None（＝名單缺）。命令列：--pick twse 2027-01-05 2027-01-04。
  upstream_commit_time 只作揭露與交叉；判定一律用 received_utc（取嚴，見 TEST_LOG 第六輪說明）。

用法：
  python3 -I -B agents/c4d/tools/c4d_list_snap.py --repo <上游 clone>                 # 排程用（RUNBOOK.txt）
  python3 -I -B agents/c4d/tools/c4d_list_snap.py --pick tpex 2027-01-05 2027-01-04  # 只讀查詢
結束碼：0 成功（含無新資料）；1 解析或程式錯誤；2 拒絕執行或一般網路失敗（未取得）；3 被擋（未取得）。
"""
from __future__ import annotations
import argparse, csv, datetime as dt, hashlib, io, json, os, re, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
C4D = os.path.dirname(HERE)
LIST_DIR = os.path.join(C4D, 'list_pipeline')
UPSTREAM_URL = 'https://github.com/jb7k6295r7-bot/tw-stock-data'
TPE = dt.timezone(dt.timedelta(hours=8))
GAP = 3.2
MAX_NET = 2
FEEDS = {
    'fulldelivery_twse': dict(market='twse', dir='data/universe/fulldelivery',
                              cols={'date', 'code', 'stock_id', 'name', 'split_auction'}),
    'chtm_tpex': dict(market='tpex', dir='data/universe/chtm',
                      cols={'date', 'code', 'stock_id', 'name', 'changed', 'split_auction', 'managed', 'match_cycle_min', 'halted', 'fin_watch'}),
}
# 單檔類（整檔快照，內容變了才另存；data_date＝上游 tip 的台北日期）：下市名單，供 7.4(a) 價格快照的 delisted 旗標（R-09、D-086 H-4）
META_FEEDS = {
    'delisted_meta': dict(market='', path='data/meta/delisted.csv', cols={'delist_date', 'stock_id', 'name', 'asof', 'market'}),
}
# 只補抓、不快照：0050 事件檔產生程式（c4d_e50_events.py，D-087 ①）與官方參考價檔（c4d_archive_inputs.py ref_official，
# D-089 B-3）需要的上游事件檔內容（不另發網路動作，併入 ②）
PREFETCH_DIRS = ('data/universe/exright', 'data/universe/etfsplit', 'data/universe/reduce', 'data/universe/parvalue',
                 'data/universe/otcexright', 'data/universe/otcreduce', 'data/universe/otcparvalue')
DISP_PATH = 'data/meta/disposal.csv'
DISP_IN = {'stock_id', 'name', 'market', 'sec_kind', 'announce_date', 'start_date', 'end_date', 'count', 'reason', 'source', 'asof'}
DISP_KEY = ('market', 'code', 'announce_date', 'start_date', 'end_date')
DISP_OUT = list(DISP_KEY) + ['name', 'sec_kind', 'count', 'reason', 'upstream_commit', 'upstream_commit_time', 'received_utc', 'baseline', 'run_id']
FS_COLS = ['feed', 'market', 'data_date', 'upstream_path', 'blob_sha', 'snapshot', 'sha256', 'rows', 'received_utc',
           'upstream_commit', 'upstream_commit_time', 'upstream_time_ok', 'run_id']
BLOCK_RE = re.compile(r'\b(403|429|307)\b|rate.?limit|too many requests|安全性', re.I)
NOFETCH = dict(os.environ, GIT_NO_LAZY_FETCH='1')
# D-089 C-1：所有 git 指令（含 fetch）固定 GIT_NO_LAZY_FETCH=1 與 -c gc.auto=0（不觸發自動 gc／維護）；clone 不得在共用 raw/ 底下
GITC = ['-c', 'gc.auto=0', '-c', 'maintenance.auto=false', '-c', 'core.quotePath=false']
RAW_ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'raw'))


def refuse_raw(path, what='clone'):
    rp = os.path.realpath(path)
    if rp == RAW_ROOT or rp.startswith(RAW_ROOT + os.sep):
        raise Refuse(f'{what} 不得在共用 raw/ 底下（D-089 C-1）：{path}')


class Refuse(Exception):
    pass


class Blocked(Exception):
    pass


class NetFail(Exception):
    pass


def iso(t):
    return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')[:-4] + 'Z'


def parse_ts(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00'))


class Git:
    """只讀 git 操作；網路動作只有 fetch() 與 fetch_blobs()。run 可注入（測試）。"""

    def __init__(self, repo, expect_url=UPSTREAM_URL, run=subprocess.run):
        refuse_raw(repo)
        self.repo, self.run = repo, run
        url = self.q('remote', 'get-url', 'origin').strip()
        if url.rstrip('/').removesuffix('.git') != expect_url:
            raise Refuse(f'clone 的 origin 不是上游 {expect_url}：{url}')

    def _git(self, *a, inp=None, env=NOFETCH):
        return self.run(['git', '-C', self.repo, *GITC, *a], input=inp, capture_output=True, env=env)

    def q(self, *a, inp=None):
        r = self._git(*a, inp=inp)
        if r.returncode != 0:
            raise RuntimeError(f'git {" ".join(a[:3])} 失敗：{_s(r.stderr)[-400:]}')
        return _s(r.stdout)

    def _net(self, args, inp=None):
        r = self.run(['git', '-C', self.repo, *GITC, *args], input=inp, capture_output=True, env=NOFETCH)
        if r.returncode != 0:
            err = _s(r.stderr)[-600:]
            raise (Blocked if BLOCK_RE.search(err) else NetFail)(err.strip() or f'rc={r.returncode}')

    def fetch(self):
        self._net(['fetch', 'origin', '--no-tags', '-q'])

    def missing(self, shas):
        if not shas:
            return []
        # 部分 clone 缺的 blob 用 --batch-check 會直接 fatal（不印 missing），所以比照 update_daily 列出本機全部物件再比
        local = set(self.q('cat-file', '--batch-all-objects', '--unordered', '--batch-check=%(objectname)').split())
        return [x for x in shas if x not in local]

    def fetch_blobs(self, shas):
        self._net(['-c', 'fetch.negotiationAlgorithm=noop', 'fetch', 'origin', '--no-tags', '--no-write-fetch-head',
                   '--recurse-submodules=no', '--filter=blob:none', '--stdin', '-q'], inp=('\n'.join(shas) + '\n').encode())

    def tip(self):
        try:
            ref = self.q('symbolic-ref', 'refs/remotes/origin/HEAD').strip()
        except RuntimeError:
            ref = 'refs/remotes/origin/main'
        h = self.q('rev-parse', ref).strip()
        return h, self.q('log', '-1', '--format=%cI', h).strip()

    def ls(self, tip, path):
        out = {}
        for ln in self.q('ls-tree', '-r', tip, '--', path).splitlines():
            meta, p = ln.split('\t', 1)
            m = meta.split()
            if m[1] == 'blob':
                out[p] = m[2]
        return out

    def blob(self, sha):
        r = self._git('cat-file', 'blob', sha)
        if r.returncode != 0:
            raise RuntimeError(f'讀不到 blob {sha}')
        return r.stdout

    def shallow(self):
        p = os.path.join(self.q('rev-parse', '--git-dir').strip(), 'shallow')
        p = p if os.path.isabs(p) else os.path.join(self.repo, p)
        if not os.path.exists(p):
            return set()
        with open(p, encoding='utf-8') as fh:
            return set(fh.read().split())

    def last_commit(self, tip, path):
        h, t = self.q('log', '-1', '--format=%H %cI', tip, '--', path).split()
        return h, t

    def has(self, commit):
        return self._git('cat-file', '-e', commit + '^{commit}').returncode == 0

    def commits(self, a, b, path):
        """a..b 之間改到 path 的 commit（舊→新），[(hash, 時間)]。"""
        out = self.q('log', '--reverse', '--format=%H %cI', f'{a}..{b}', '--', path)
        return [tuple(ln.split()) for ln in out.splitlines() if ln.strip()]

    def blob_at(self, commit, path):
        r = self._git('rev-parse', f'{commit}:{path}')
        return _s(r.stdout).strip() if r.returncode == 0 else None


def _s(b):
    return b.decode('utf-8', 'replace') if isinstance(b, (bytes, bytearray)) else (b or '')


def read_csv_bytes(body, allowed, what):
    text = body.decode('utf-8-sig')
    rd = csv.DictReader(io.StringIO(text))
    cols = set(rd.fieldnames or [])
    if not cols or not cols <= allowed:
        raise ValueError(f'{what} 欄位不在白名單（上游改格式或含非名單欄位）：{sorted(cols - allowed)}')
    return list(rd)


def _jl_append(path, obj):
    with open(path, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(obj, ensure_ascii=False) + '\n')


def _csv_rows(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def _csv_append(path, cols, rows):
    if not rows:
        return
    hdr = not os.path.exists(path)
    with open(path, 'a', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator='\n')
        if hdr:
            w.writeheader()
        w.writerows(rows)


class Snap:
    def __init__(self, out, git, clock=time.time, sleep=time.sleep, since=None, fetch=True):
        self.out, self.git, self.clock, self.sleep = out, git, clock, sleep
        self.st = os.path.join(out, '.state')
        os.makedirs(self.st, exist_ok=True)
        os.makedirs(os.path.join(out, 'snapshots'), exist_ok=True)
        self.since, self.fetch = since, fetch
        self.net = 0
        self.run_id = None

    def now(self):
        return dt.datetime.fromtimestamp(self.clock(), dt.timezone.utc)

    def _gap(self):
        p = os.path.join(self.st, '.last_request')
        if os.path.exists(p):
            with open(p, encoding='utf-8') as fh:
                last = float(fh.read().strip() or 0)
            w = last + GAP - self.clock()
            if w > 0:
                self.sleep(w)
        if self.net >= MAX_NET:
            raise Refuse(f'本次執行網路動作已達 {MAX_NET} 次')
        self.net += 1
        with open(p, 'w', encoding='utf-8') as fh:
            fh.write(repr(self.clock()))

    def _rec(self, status, **kw):
        r = dict(run_id=self.run_id, ts=iso(self.now()), status=status, net_ops=self.net, **kw)
        _jl_append(os.path.join(self.out, 'runs.jsonl'), r)
        if status in ('hard_blocked', 'net_fail', 'parse_error'):
            _jl_append(os.path.join(self.out, 'unfetched.jsonl'), dict(r, note='未取得'))
        return r

    def run(self):
        lock = os.path.join(self.st, '.lock')
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise Refuse(f'另一個執行中（{lock}）；確認無程序在跑後才可手動刪除')
        os.close(fd)
        try:
            return self._run()
        finally:
            os.remove(lock)

    def _run(self):
        t0 = self.now()
        self.run_id = t0.strftime('%Y%m%dT%H%M%S') + f'{t0.microsecond // 1000:03d}Z'
        since = self.since or (t0.astimezone(TPE).date() - dt.timedelta(days=40)).isoformat()
        try:
            if self.fetch:
                self._gap(); self.git.fetch()
        except Blocked as e:
            self._rec('hard_blocked', step='fetch', err=str(e)[:300]); return 3
        except NetFail as e:
            self._rec('net_fail', step='fetch', err=str(e)[:300]); return 2
        tip, tip_time = self.git.tip()
        fs_path = os.path.join(self.out, 'first_seen.csv')
        have = {(r['feed'], r['upstream_path'], r['blob_sha']) for r in _csv_rows(fs_path)}
        todo = []
        for feed, spec in FEEDS.items():
            for p, b in sorted(self.git.ls(tip, spec['dir']).items()):
                m = re.fullmatch(re.escape(spec['dir']) + r'/(\d{4}-\d{2}-\d{2})\.csv', p)
                if m and m.group(1) >= since and (feed, p, b) not in have:
                    todo.append((feed, spec['market'], m.group(1), p, b))
        tip_day = parse_ts(tip_time).astimezone(TPE).date().isoformat()
        for feed, spec in META_FEEDS.items():
            b = self.git.blob_at(tip, spec['path'])
            if b and (feed, spec['path'], b) not in have:
                todo.append((feed, spec['market'], tip_day, spec['path'], b))
        pre = set()
        for dd in PREFETCH_DIRS:
            for p, b in self.git.ls(tip, dd).items():
                m = re.fullmatch(re.escape(dd) + r'/(\d{4}-\d{2}-\d{2})\.csv', p)
                if m and m.group(1) >= since:
                    pre.add(b)
        # 上游 disposal：上次處理到的 tip 之後改到 disposal.csv 的每一版
        tip_file = os.path.join(self.st, 'disp_tip')
        prev = ''
        if os.path.exists(tip_file):
            with open(tip_file, encoding='utf-8') as fh:
                prev = fh.read().strip()
        baseline = not prev or not self.git.has(prev)
        if baseline:
            b = self.git.blob_at(tip, DISP_PATH)
            versions = [(tip, tip_time, b)] if b else []
        else:
            versions = [(c, t, self.git.blob_at(c, DISP_PATH)) for c, t in self.git.commits(prev, tip, DISP_PATH)]
            versions = [v for v in versions if v[2]]
        need = self.git.missing(sorted({x[4] for x in todo} | {v[2] for v in versions} | pre))
        if need:
            try:
                self._gap(); self.git.fetch_blobs(need)
            except Blocked as e:
                self._rec('hard_blocked', step='fetch_blobs', tip=tip, n_blobs=len(need), err=str(e)[:300]); return 3
            except NetFail as e:
                self._rec('net_fail', step='fetch_blobs', tip=tip, n_blobs=len(need), err=str(e)[:300]); return 2
        recv = iso(self.now())
        shallow = self.git.shallow()
        rc, errs, new_fs = 0, [], []
        sums = []
        for feed, market, d, p, b in todo:
            body = self.git.blob(b)
            try:
                rows = read_csv_bytes(body, (FEEDS.get(feed) or META_FEEDS[feed])['cols'], p)
            except ValueError as e:
                errs.append(str(e)); rc = 1; continue
            rel = f'snapshots/{feed}/{d}__{b[:12]}.csv'
            path = os.path.join(self.out, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            try:
                with open(path, 'xb') as fh:
                    fh.write(body)
            except FileExistsError:
                with open(path, 'rb') as fh:
                    if fh.read() != body:
                        raise Refuse(f'既有快照內容不同，拒絕覆寫：{rel}')
            sha = hashlib.sha256(body).hexdigest()
            if not os.path.exists(path + '.sha256'):
                with open(path + '.sha256', 'x', encoding='utf-8') as fh:
                    fh.write(f'{sha}  {os.path.basename(path)}\n')
            sums.append(f'{sha}  {rel}\n')
            c, ct = self.git.last_commit(tip, p)
            new_fs.append(dict(feed=feed, market=market, data_date=d, upstream_path=p, blob_sha=b, snapshot=rel, sha256=sha,
                               rows=len(rows), received_utc=recv, upstream_commit=c, upstream_commit_time=ct,
                               upstream_time_ok=0 if c in shallow else 1, run_id=self.run_id))
        if sums:
            with open(os.path.join(self.out, 'SHA256SUMS'), 'a', encoding='utf-8') as fh:
                fh.writelines(sums)
        _csv_append(fs_path, FS_COLS, new_fs)
        # disposal 逐列首見
        dpath = os.path.join(self.out, 'disp_upstream_firstseen.csv')
        known = {tuple(r[k] for k in DISP_KEY) for r in _csv_rows(dpath)}
        new_d = []
        for c, t, b in versions:
            try:
                rows = read_csv_bytes(self.git.blob(b), DISP_IN, f'{DISP_PATH}@{c[:12]}')
            except ValueError as e:
                errs.append(str(e)); rc = 1; break
            for r in rows:
                k = (r['market'], r['stock_id'], r['announce_date'], r['start_date'], r['end_date'])
                if k in known:
                    continue
                known.add(k)
                new_d.append(dict(zip(DISP_KEY, k), name=r.get('name', ''), sec_kind=r.get('sec_kind', ''), count=r.get('count', ''),
                                  reason=r.get('reason', ''), upstream_commit='' if baseline else c,
                                  upstream_commit_time='' if baseline else t, received_utc=recv,
                                  baseline=1 if baseline else 0, run_id=self.run_id))
        else:
            with open(tip_file, 'w', encoding='utf-8') as fh:
                fh.write(tip)
        _csv_append(dpath, DISP_OUT, new_d)
        st = 'parse_error' if rc else 'ok'
        self._rec(st, tip=tip, tip_time=tip_time, since=since, received_utc=recv, new_list_files=len(new_fs), prefetch_blobs=len(pre),
                  disp_versions=len(versions), new_disp_keys=len(new_d), baseline=baseline, errors=errs[:5])
        return rc


def pick_list(out, market, x_date, min_date):
    """U-03／R-09：received_utc 早於 X 日台北 09:00 且資料日期 ≥ min_date 的最近一份名單（資料日期最大；同日取 09:00 前最後收到者）。"""
    cut = dt.datetime.combine(dt.date.fromisoformat(str(x_date)), dt.time(9, 0), TPE)
    c = [r for r in _csv_rows(os.path.join(out, 'first_seen.csv'))
         if r['market'] == market and r['data_date'] >= str(min_date) and parse_ts(r['received_utc']) < cut]
    return max(c, key=lambda r: (r['data_date'], r['received_utc'])) if c else None


def main(argv=None, _git=None, _clock=time.time, _sleep=time.sleep):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--repo'); ap.add_argument('--out', default=LIST_DIR)
    ap.add_argument('--since', help='只收資料日期 ≥ 此日的名單檔（預設台北今日 − 40 日）')
    ap.add_argument('--pick', nargs=3, metavar=('MARKET', 'X', 'MIN_DATE'))
    ap.add_argument('--no-fetch', action='store_true', help='同一排程剛 git fetch 過時用：不再 fetch，只補抓缺的內容（最多 1 次網路動作）')
    a = ap.parse_args(argv)
    try:
        if a.pick:
            r = pick_list(a.out, *a.pick)
            print(json.dumps(r, ensure_ascii=False) if r else '名單缺'); return 0
        if not a.repo and _git is None:
            raise Refuse('須給 --repo <上游 clone>')
        refuse_raw(a.out, '輸出')
        g = _git or Git(a.repo)
        rc = Snap(a.out, g, _clock, _sleep, a.since, fetch=not a.no_fetch).run()
        print({0: '完成', 1: '部分解析錯誤（見 runs.jsonl）', 2: '未取得（網路失敗）', 3: '未取得（被擋，不重試）'}[rc]); return rc
    except Refuse as e:
        print('拒絕執行：', e); return 2


if __name__ == '__main__':
    sys.exit(main())
