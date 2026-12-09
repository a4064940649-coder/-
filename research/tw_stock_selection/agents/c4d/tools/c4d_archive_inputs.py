#!/usr/bin/env python3
"""C4-D 每日封存輸入（PREREG v1.8 7.4(a)(c)；D-085 ④ 明文＋sha 鏈；格式寫死於 agents/c4d/ARCHIVE_FORMAT.txt）。

用法（排程見 RUNBOOK.txt）：
  python3 -I -B agents/c4d/tools/c4d_archive_inputs.py --date D            # 每交易日 08:47 封存前一交易日 D
  python3 -I -B agents/c4d/tools/c4d_archive_inputs.py --init --strategy-start S   # 定版後、strategy_start 前一次：建立 inputs/_init/
輸出：agents/c4d/forward/inputs/<D>/（或 _init/）＋追加 agents/c4d/forward/INPUT_LOG.csv。終端只印檔數、sha 與 missing，不印任何價格。
規則：
  - 只追加：inputs/<D>/ 已存在 → 拒絕；D 不得早於或等於最後一個已封存日（不補做）；
    執行時間須早於「D 的次一交易日台北 09:00」，逾時拒絕（7.4(c) 封存缺，之後不得補做）。
  - 收件窗：上一個 MANIFEST 的 window_end_utc（含）～本次執行時間（不含）之間收到的處置快照、上游首見列、名單檔，全部放進本日；
    之後收到的放下一個封存日。收到時間以來源紀錄為準（disp runs.jsonl、list_pipeline first_seen.csv）。
  - 價格：agents/c4d/forward/tsd_extra/daily（C4-D 專用複本，D-087 ①；不讀共用 raw/tsd_extra）的 D 日列（只取上市上櫃、代號 [1-9]\\d{3} 與 0050）；D 日無任何列 → missing=["prices"]（整日封存缺）。
    ref_price＝前一有成交日收盤；不比價日（官方參考價列、取不到前收、change 空白、收盤 − change ≠ 前收）no_compare＝1、ref_price 空白（D-089 B-3）。
  - 官方參考價檔 ref_official.csv：C4-D 專用上游 clone agents/c4d/forward/upstream（D-089 C-1；位於 raw/ 底下一律拒絕）的
    exright／otcexright／reduce／otcreduce／parvalue／otcparvalue，檔名日期 ≥ D 者；只讀本機內容（GIT_NO_LAZY_FETCH=1、-c gc.auto=0）。
    取不到或內容不全 → missing 加 ref_official（引擎照常交易）。新上市、恢復交易沒有官方參考價來源 → 不收（no_compare＝1 → 不進場、出場順延）。
  - delisted：取 list_pipeline 中 received_utc 早於 D 日台北 09:00 的最新 delisted_meta 快照；以代號＋市場比對（D-089 C-3），
    delist_date ≤ D ≤ delist_date＋400 日曆日、且 delist_date 之後該代號＋市場沒有任何價格列者 delisted=1（無價格列者每日帶一列）；
    有衝突者不標示、記入 MANIFEST notes。取不到下市名單 → 全部 0 並在 notes 記錄。
  - 年度日曆：已封存日曆涵蓋到 Y 年、且已有 Y＋1 年休市日檔 → 當日附 calendar_<Y＋1>.txt（列入 MANIFEST；D-089 C-2、D-088 ②）。
結束碼：0 完成；1 程式或資料錯誤（未寫入）；2 拒絕（未寫入）。
"""
from __future__ import annotations
import argparse, csv, datetime as dt, gzip, hashlib, io, json, math, os, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
C4D = os.path.dirname(HERE)
ROOT = os.path.abspath(os.path.join(C4D, '..', '..'))
sys.path.insert(0, HERE)
import c4d_disp_fetch as FX  # noqa: E402

TPE = FX.TPE
FWD = os.path.join(C4D, 'forward')
DIRS = dict(forward=FWD, disp=os.path.join(C4D, 'disp_pipeline'), lists=os.path.join(C4D, 'list_pipeline'),
            daily=os.path.join(FWD, 'tsd_extra', 'daily'),   # D-087 ①：update_daily.py --out 的 C4-D 專用複本
            e50=os.path.join(FWD, 'derived', 'etf_0050_events.csv'), holidays=FX.HOLIDAY_DIR,   # D-087 ①：c4d_e50_events.py 產出
            upstream=os.path.join(FWD, 'upstream'))   # D-089 C-1：C4-D 專用上游 clone（不 commit）
PRICE_COLS = ['code', 'market', 'open', 'close', 'value', 'ref_price', 'limit', 'no_compare', 'delisted']
REF_COLS = ['date', 'code', 'market', 'ref_price', 'kind', 'source', 'prev_close', 'upstream_blob']
REF_FILE = 'ref_official.csv'
# 官方參考價來源（上游既有目錄；欄 stock_id,date,pre_close,ref_price…）→ (市場, kind)。新上市、恢復交易：上游沒有可用的官方參考價檔 → 不收
REF_SOURCES = (('data/universe/exright', 'twse', '除權息'), ('data/universe/otcexright', 'tpex', '除權息'),
               ('data/universe/reduce', 'twse', '減資'), ('data/universe/otcreduce', 'tpex', '減資'),
               ('data/universe/parvalue', 'twse', '面額變更'), ('data/universe/otcparvalue', 'tpex', '面額變更'))
REF_BY_DIR = {d: (m, k) for d, m, k in REF_SOURCES}
REF_TOL = 0.0051          # 收盤 − change 與前一收盤的容差（價格到 0.01 元）
REF_HIST_TD = 20          # 取前一有成交收盤時往前載入的交易日數
NOFETCH = dict(os.environ, GIT_NO_LAZY_FETCH='1')
GITC = ['-c', 'gc.auto=0', '-c', 'maintenance.auto=false', '-c', 'core.quotePath=false']   # D-089 C-1
HIST_COLS = ['date'] + PRICE_COLS
CODE_RE = re.compile(r'^[1-9]\d{3}$')
ETF = '0050'
LIST_FEEDS = ('fulldelivery_twse', 'chtm_tpex')
DELIST_CARRY_DAYS = 400
INIT_HIST_TD = 120
INPUT_LOG_COLS = ['date', 'file', 'sha256', 'bytes', 'source', 'source_commit', 'acquired_utc', 'archived_utc', 'run_id']
DISPHIST_COLS = ['market', 'code', 'name', 'sec_kind', 'announce_date', 'start_date', 'end_date', 'reason', 'measure', 'content',
                 'received_utc', 'upstream_commit_time', 'baseline', 'source']


class Refuse(Exception):
    pass


def iso(t):
    return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'


def pts(s):
    return dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))


def cut09(d):
    return dt.datetime.combine(d, dt.time(9, 0), TPE)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def gz(text):
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode='wb', compresslevel=9, mtime=0, filename='') as f:
        f.write(text.encode('utf-8'))
    return buf.getvalue()


def csv_text(cols, rows):
    s = io.StringIO()
    w = csv.DictWriter(s, fieldnames=cols, lineterminator='\n', extrasaction='ignore')
    w.writeheader(); w.writerows(rows)
    return s.getvalue()


def rd_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def num(x, nd=4):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return ''
    v = round(float(x), nd)
    return format(v, f'.{nd}f').rstrip('0').rstrip('.') if v != int(v) else str(int(v))


def git_commit(path):
    try:
        r = subprocess.run(['git', '-C', os.path.dirname(path), 'log', '-1', '--format=%H', '--', os.path.basename(path)],
                           capture_output=True, text=True, timeout=30)
        return r.stdout.strip() if r.returncode == 0 else ''
    except Exception:
        return ''


# ---------------------------------------------------------------- 價格
def load_daily(daily_dir, days):
    """forward/tsd_extra/daily 的指定日列（只讀需要的欄；不印）。回 {日: [列]}。"""
    import pyarrow.parquet as pq
    want = sorted(set(days))
    out = {d: [] for d in want}
    months = sorted({d[:7] for d in want})
    for ym in months:
        p = os.path.join(daily_dir, ym[:4], f'{ym}.parquet')
        if not os.path.exists(p):
            continue
        t = pq.read_table(p, columns=['date', 'code', 'market', 'open', 'close', 'amount', 'change', 'limit'])
        for r in t.to_pylist():
            d = r['date'].isoformat() if hasattr(r['date'], 'isoformat') else str(r['date'])
            if d in out:
                out[d].append(r)
    return out


def _ok(v):
    return v is not None and not (isinstance(v, float) and math.isnan(v))


def _traded(r):
    return _ok(r.get('open')) and _ok(r.get('close')) and r['open'] > 0 and r['close'] > 0


def _keep(r):
    mk, code = (r.get('market') or '').strip(), (r.get('code') or '').strip()
    return mk in ('twse', 'tpex') and (CODE_RE.match(code) or code == ETF)


class PriceState:
    """逐日累積：每檔（代號＋市場）最近一個有成交日的收盤與日期（ref_price 與下市旗標衝突判定用；不印）。"""

    def __init__(self):
        self.last = {}      # (code, market) -> (日期, 收盤)

    def feed(self, raw, d):
        for r in raw:
            if _keep(r) and _traded(r):
                self.last[(r['code'].strip(), r['market'].strip())] = (d, float(r['close']))


def price_rows(raw, d, st, flags, off, notes):
    """D-089 B-3：ref_price＝前一有成交日收盤（不再用 close − change）；不比價日 no_compare＝1、ref_price 空白（引擎改讀 ref_official.csv，
    沒有官方值 → 不進場、出場順延）。不比價判定（任一成立）：當日有官方參考價列；前一有成交日收盤取不到（新上市、長期停止買賣）；
    change 空白（上櫃除權息日）；收盤 − change 與前一收盤不一致（上市 X 不比價被存成 change＝0、前一日無收盤、恢復交易）。
    D-089 C-3：flags＝本日成立的下市旗標（代號＋市場）；當日有價格列者不標示、記入 notes。"""
    rows = []
    for r in raw:
        if not _keep(r):
            continue
        mk, code = r['market'].strip(), r['code'].strip()
        o, c, ch = r.get('open'), r.get('close'), r.get('change')
        tr = _traded(r)
        prev = st.last.get((code, mk))
        ref, nc = '', '0'
        if tr:
            if (code, mk) in off or prev is None or not _ok(ch) or abs(float(c) - float(ch) - prev[1]) > REF_TOL:
                nc = '1'
            else:
                ref = num(prev[1])
        dl = (code, mk) in flags
        if dl and tr:
            notes.append(f'delisted_conflict：{mk} {code} 下市旗標日後仍有價格列，不標示（D-089 C-3）')
            dl = False
        rows.append(dict(code=code, market=mk, open=num(o) if tr else '', close=num(c) if tr else '',
                         value=str(int(r['amount'])) if _ok(r.get('amount')) else '0', ref_price=ref, no_compare=nc,
                         limit=(r.get('limit') or '').strip(), delisted='1' if dl else '0'))
    return rows


def delisted_map(lists_dir, before):
    """received_utc 早於 before 的最新 delisted_meta 快照 → ({(代號, 市場): 下市日}, 快照列)。D-089 C-3：以代號＋市場為鍵。"""
    c = [r for r in rd_csv(os.path.join(lists_dir, 'first_seen.csv'))
         if r['feed'] == 'delisted_meta' and pts(r['received_utc']) < before]
    if not c:
        return None, None
    r = max(c, key=lambda x: x['received_utc'])
    dm = {}
    for x in rd_csv(os.path.join(lists_dir, r['snapshot'])):
        code, dd = (x.get('stock_id') or '').strip(), (x.get('delist_date') or '').strip()
        mk = (x.get('market') or '').strip().lower()
        if CODE_RE.match(code) and mk in ('twse', 'tpex') and re.fullmatch(r'\d{4}-\d{2}-\d{2}', dd):
            k = (code, mk)
            if k not in dm or dd > dm[k]:
                dm[k] = dd
    return dm, r


def delist_flags(dm, d, st, notes):
    """D-089 C-3：旗標成立＝市場相符、delist_date ≤ D ≤ delist_date＋400 日曆日，且該代號＋市場在 delist_date 之後沒有任何價格列（當日有價格列者由 price_rows 不標示）。"""
    flags = set()
    lo = (dt.date.fromisoformat(d) - dt.timedelta(days=DELIST_CARRY_DAYS)).isoformat()
    for k, dd in (dm or {}).items():
        if not (lo <= dd <= d):
            continue
        lt = st.last.get(k)
        if lt and lt[0] > dd:
            notes.append(f'delisted_conflict：{k[1]} {k[0]} 下市日 {dd} 之後仍有價格列，不標示（D-089 C-3）')
            continue
        flags.add(k)
    return flags


def build_prices(raw, d, dm, st, off=frozenset(), notes=None):
    """D 日價格列；st 為 D 之前的 PriceState（呼叫後由呼叫端 feed D）。off＝D 日有官方參考價的 (代號, 市場)。"""
    notes = [] if notes is None else notes
    tmp = PriceState(); tmp.last = dict(st.last); tmp.feed(raw, d)          # 旗標衝突要含 D 當日價格列
    flags = delist_flags(dm, d, tmp, notes)
    rows = price_rows(raw, d, st, flags, off, notes)
    seen = {(r['code'], r['market']) for r in rows}
    codes = {r['code'] for r in rows}
    for code, mk in sorted(flags):
        if (code, mk) in seen:
            continue
        if code in codes:                       # 同代號在另一市場仍有列（轉市場）：不帶旗標列，以免引擎以代號為鍵時互相覆蓋
            notes.append(f'delisted_skip：{mk} {code} 同代號另一市場當日有列，不帶下市列')
            continue
        rows.append(dict(code=code, market=mk, open='', close='', value='0', ref_price='', no_compare='0', limit='', delisted='1'))
    rows.sort(key=lambda r: (r['code'], r['market']))
    return rows


# ---------------------------------------------------------------- 官方參考價檔（D-089 B-3）
def _gitc(repo, *a, inp=None):
    r = subprocess.run(['git', '-C', repo, *GITC, *a], input=inp, capture_output=True, env=NOFETCH, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f'git {" ".join(a[:2])} 失敗：{r.stderr.decode(errors="replace")[-200:]}')
    return r.stdout


def refuse_raw(path, what='上游 clone'):
    rp, raw_root = os.path.realpath(path), os.path.realpath(os.path.join(ROOT, 'raw'))
    if rp == raw_root or rp.startswith(raw_root + os.sep):
        raise Refuse(f'{what}不得在共用 raw/ 底下（D-089 C-1；用 agents/c4d/forward/upstream）')


def load_ref_official(repo, since):
    """C4-D 專用上游 clone（refs/remotes/origin/main）中 REF_SOURCES 各目錄、檔名日期 ≥ since 的官方參考價列。
    只讀本機已有內容（GIT_NO_LAZY_FETCH=1、gc.auto=0，不連網；內容由 c4d_list_snap 的補抓帶進來）。
    回傳 (列, 上游 commit, 缺內容的檔數)。列：date,code,market,ref_price,kind,source,prev_close,upstream_blob。"""
    refuse_raw(repo)
    tip = _gitc(repo, 'rev-parse', 'refs/remotes/origin/main').decode().strip()
    ents = []
    for line in _gitc(repo, 'ls-tree', '-r', tip, '--', *[x[0] for x in REF_SOURCES]).decode('utf-8').splitlines():
        meta, path = line.split('\t', 1)
        b = meta.split()[2]
        m = re.fullmatch(r'(.+)/(\d{4}-\d{2}-\d{2})\.csv', path)
        if m and m.group(2) >= since and m.group(1) in REF_BY_DIR:
            ents.append((path, b, m.group(1)))
    if not ents:
        return [], tip, 0
    local = set(_gitc(repo, 'cat-file', '--batch-all-objects', '--unordered', '--batch-check=%(objectname)').decode().split())
    have = [e for e in ents if e[1] in local]
    out = []
    if have:
        buf = _gitc(repo, 'cat-file', '--batch', inp=('\n'.join(e[1] for e in have) + '\n').encode())
        pos = 0
        for path, b, dd in have:
            nl = buf.index(b'\n', pos)
            size = int(buf[pos:nl].split()[2]); body = buf[nl + 1:nl + 1 + size]; pos = nl + 1 + size + 1
            mk, kind = REF_BY_DIR[dd]
            for x in csv.DictReader(io.StringIO(body.decode('utf-8-sig'))):
                code = (x.get('stock_id') or x.get('code') or '').strip()
                day = (x.get('date') or '').strip()[:10]
                if not (CODE_RE.match(code) or code == ETF) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', day):
                    continue
                if (x.get('derived_from') or '').strip() == 'shares_ratio':   # 上游以股數比例推導，不是官方公告值 → 不收
                    continue
                try:
                    v = float(x.get('ref_price') or 'nan')
                except ValueError:
                    continue
                if not v > 0:
                    continue
                pc = x.get('pre_close') or x.get('prev_close') or ''
                out.append(dict(date=day, code=code, market=mk, ref_price=num(v), kind=kind, source=path,
                                prev_close=num(float(pc)) if _isnum(pc) else '', upstream_blob=b))
    out.sort(key=lambda r: (r['date'], r['market'], r['code'], r['kind'], r['source']))
    return out, tip, len(ents) - len(have)


def _isnum(x):
    try:
        return float(x) > 0
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------- 封存
class Archiver:
    def __init__(self, dirs=None, clock=time.time, daily_loader=load_daily, ref_loader=load_ref_official):
        self.d = dict(DIRS, **(dirs or {}))
        self.inputs = os.path.join(self.d['forward'], 'inputs')
        self.clock, self.load_daily, self.ref_loader = clock, daily_loader, ref_loader
        self.hol = None

    def refs(self, since, now, notes, missing):
        """官方參考價檔（D-089 B-3）。取不到 → missing 加 ref_official（引擎照常交易，不比價股不進場、出場順延）。"""
        try:
            rows, tip, nmiss = self.ref_loader(self.d['upstream'], since)
        except Refuse:
            raise
        except Exception as e:                  # clone 不在、git 失敗
            notes.append(f'ref_official_unavailable：{type(e).__name__} {str(e)[:120]}')
            missing.append('ref_official')
            return None, set()
        if nmiss:
            notes.append(f'ref_official_incomplete：上游 {nmiss} 檔內容未補抓')
            missing.append('ref_official')
        f = (REF_FILE, csv_text(REF_COLS, rows).encode('utf-8'), 'agents/c4d/forward/upstream:' + '／'.join(x[0] for x in REF_SOURCES),
             tip, iso(now))
        return f, {(r['date'], r['code'], r['market']) for r in rows}

    def covered_year(self, done):
        """已封存日曆涵蓋到的最後年度：_init calendar_last 與之前各日追加的 calendar_<年>.txt。"""
        with open(os.path.join(self.inputs, '_init', 'MANIFEST.json'), encoding='utf-8') as fh:
            y = int(json.load(fh)['calendar_last'][:4])
        for x in done:
            with open(os.path.join(self.inputs, x, 'MANIFEST.json'), encoding='utf-8') as fh:
                for e in json.load(fh).get('files', []):
                    m = re.fullmatch(r'calendar_(\d{4})\.txt', e['path'])
                    if m:
                        y = max(y, int(m.group(1)))
        return y

    def calendar_year_file(self, y, now):
        """D-089 C-2：有該年休市日檔 → calendar_<年>.txt（該年全部交易日）；沒有 → None。"""
        hol, missing = FX.load_holidays([y], self.d['holidays'])
        if y in missing:
            return None
        cal, x = [], dt.date(y, 1, 1)
        while x <= dt.date(y, 12, 31):
            if FX.is_bd(x, hol):
                cal.append(x.isoformat())
            x += dt.timedelta(days=1)
        return (f'calendar_{y}.txt', ('\n'.join(cal) + '\n').encode('utf-8'), 'raw/official/twse_holiday', '', iso(now))

    def prev_days(self, d, n):
        hol, _ = FX.load_holidays([d.year - 1, d.year], self.d['holidays'])
        out, x = [], d
        while len(out) < n:
            x -= dt.timedelta(days=1)
            if FX.is_bd(x, hol):
                out.append(x.isoformat())
        return sorted(out)

    def now(self):
        return dt.datetime.fromtimestamp(self.clock(), dt.timezone.utc)

    def holidays(self, years):
        hol, missing = FX.load_holidays(years, self.d['holidays'])
        if years[0] in missing:                  # 次年檔缺時只扣週末（12 月底跨年才用得到；2028 檔須於 2027 年底前補）
            raise Refuse(f'缺證交所休市日檔：{years[0]}')
        return hol

    def manifests(self):
        if not os.path.isdir(self.inputs):
            return []
        return sorted(x for x in os.listdir(self.inputs)
                      if re.fullmatch(r'\d{4}-\d{2}-\d{2}', x) and os.path.exists(os.path.join(self.inputs, x, 'MANIFEST.json')))

    def _write_dir(self, name, files, manifest, run_id, archived):
        """files: [(相對路徑, bytes, source, source_commit, acquired_utc)]。先寫暫存目錄，MANIFEST 最後，原子改名。"""
        final = os.path.join(self.inputs, name)
        if os.path.exists(final):
            raise Refuse(f'{final} 已存在，不得重寫')
        tmp = os.path.join(self.inputs, f'.tmp_{name}_{run_id}')
        os.makedirs(tmp)
        try:
            ents = []
            for rel, body, src, sc, acq in sorted(files, key=lambda x: x[0]):
                p = os.path.join(tmp, rel)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, 'xb') as fh:
                    fh.write(body)
                ents.append(dict(path=rel, sha256=sha(body), bytes=len(body), acquired_utc=acq, source=src, source_commit=sc))
            manifest['files'] = ents
            mb = (json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=1) + '\n').encode('utf-8')
            with open(os.path.join(tmp, 'MANIFEST.json'), 'xb') as fh:
                fh.write(mb)
            os.rename(tmp, final)
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
        log = os.path.join(self.d['forward'], 'INPUT_LOG.csv')
        new = not os.path.exists(log)
        with open(log, 'a', encoding='utf-8', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=INPUT_LOG_COLS, lineterminator='\n')
            if new:
                w.writeheader()
            for e in ents + [dict(path='MANIFEST.json', sha256=sha(mb), bytes=len(mb), acquired_utc='', source='c4d_archive_inputs', source_commit='')]:
                w.writerow(dict(date=name, file=e['path'], sha256=e['sha256'], bytes=e['bytes'], source=e['source'],
                                source_commit=e['source_commit'], acquired_utc=e['acquired_utc'], archived_utc=archived, run_id=run_id))
        return sha(mb), ents

    # 收件窗內的處置快照、上游首見列、名單檔
    def window_items(self, ws, we):
        inw = lambda s: s and (ws is None or pts(s) >= ws) and pts(s) < we
        files, notes = [], []
        for r in [json.loads(x) for x in _lines(os.path.join(self.d['disp'], 'runs.jsonl'))]:
            if r.get('status') != 'ok' or not inw(r.get('received_utc')):
                continue
            p = os.path.join(self.d['disp'], r['snapshot'])
            with open(p, 'rb') as fh:
                b = fh.read()
            if sha(b) != r['snapshot_sha256']:
                raise Refuse(f'處置快照 sha 不符：{p}')
            files.append((f'disp/{os.path.basename(p)}', b, 'agents/c4d/disp_pipeline/' + r['snapshot'], '', r['received_utc']))
        up = [r for r in rd_csv(os.path.join(self.d['lists'], 'disp_upstream_firstseen.csv')) if inw(r.get('received_utc'))]
        if up:
            body = csv_text(list(up[0].keys()), up).encode('utf-8')
            files.append(('disp_upstream_firstseen.csv', body, 'agents/c4d/list_pipeline/disp_upstream_firstseen.csv', '',
                          max(r['received_utc'] for r in up)))
        for r in rd_csv(os.path.join(self.d['lists'], 'first_seen.csv')):
            if r['feed'] in LIST_FEEDS and inw(r['received_utc']):
                p = os.path.join(self.d['lists'], r['snapshot'])
                with open(p, 'rb') as fh:
                    b = fh.read()
                if sha(b) != r['sha256']:
                    raise Refuse(f'名單快照 sha 不符：{p}')
                files.append((f"lists/{r['feed']}/{os.path.basename(p)}", b, 'agents/c4d/list_pipeline/' + r['snapshot'],
                              r['upstream_commit'], r['received_utc']))
        return files, notes

    def e50_file(self, now):
        p = self.d['e50']
        if not os.path.exists(p):
            return None
        with open(p, 'rb') as fh:
            b = fh.read()
        return ('etf_0050_events.csv', b, 'agents/c4d/forward/derived/etf_0050_events.csv', git_commit(p), iso(now))

    def daily(self, D):
        now = self.now()
        d = dt.date.fromisoformat(D)
        hol = self.holidays([d.year, d.year + 1])
        if not FX.is_bd(d, hol):
            raise Refuse(f'{D} 不是交易日')
        nxt = FX.add_bd(d, 1, hol)
        if now >= cut09(nxt):
            raise Refuse(f'已過 {nxt} 台北 09:00：{D} 為封存缺，不得補做（7.4(c)）')
        if now.astimezone(TPE).date() < d:
            raise Refuse(f'{D} 尚未到')
        init_man = os.path.join(self.inputs, '_init', 'MANIFEST.json')
        if not os.path.exists(init_man):
            raise Refuse('inputs/_init 尚未建立')
        done = self.manifests()
        if done and done[-1] >= D:
            raise Refuse(f'最後封存日 {done[-1]} ≥ {D}，不得補做或重寫')
        prev_path = os.path.join(self.inputs, done[-1], 'MANIFEST.json') if done else init_man
        with open(prev_path, 'rb') as fh:
            pb = fh.read()
        ws = pts(json.loads(pb)['window_end_utc'])
        run_id = now.strftime('%Y%m%dT%H%M%S') + f'{now.microsecond // 1000:03d}Z'
        files, notes = self.window_items(ws, now)
        missing = []
        dm, dsrc = delisted_map(self.d['lists'], cut09(d))
        if dm is None:
            notes.append('delisted_list_unavailable：delisted 一律 0')
        rf, off = self.refs(D, now, notes, missing)
        if rf:
            files.append(rf)
        cy = self.covered_year(done)
        if cy < d.year + 1:                                   # D-089 C-2：次年日曆一有休市日檔就追加（一次一年）
            cf = self.calendar_year_file(cy + 1, now)
            if cf:
                files.append(cf)
            elif cy < d.year:
                notes.append(f'calendar_missing：{cy + 1} 年休市日檔未取得')
        hist = self.prev_days(d, REF_HIST_TD)
        got = self.load_daily(self.d['daily'], hist + [D])
        st = PriceState()
        for hd in hist:
            st.feed(got.get(hd, []), hd)
        raw = got.get(D, [])
        if raw:
            rows = build_prices(raw, D, dm, st, {(c, m) for (x, c, m) in off if x == D}, notes)
            files.append((f'prices_{D}.csv.gz', gz(csv_text(PRICE_COLS, rows)), 'agents/c4d/forward/tsd_extra/daily', '', iso(now)))
        else:
            missing.insert(0, 'prices')
        e = self.e50_file(now)
        if e:
            files.append(e)
        else:
            missing.append('etf_0050_events')
        man = dict(date=D, prev_manifest_sha256=sha(pb), missing=missing, window_start_utc=iso(ws), window_end_utc=iso(now),
                   created_utc=iso(now), generator='c4d_archive_inputs.py', generator_sha256=_self_sha(),
                   delisted_source=(dsrc or {}).get('snapshot'), notes=sorted(set(notes)), format='C4D-ARCHIVE-1')
        msha, ents = self._write_dir(D, files, man, run_id, iso(now))
        return msha, ents, missing

    def init(self, S, cal_end=None):
        now = self.now()
        s = dt.date.fromisoformat(S)
        if now >= cut09(s):
            raise Refuse('_init 須在 strategy_start 台北 09:00 前建立')
        if os.path.exists(os.path.join(self.inputs, '_init')):
            raise Refuse('_init 已存在，不得重寫')
        years = [y for y in range(s.year - 1, (cal_end or s).year + 3)]
        hol, missing = FX.load_holidays(years, self.d['holidays'])
        have = [y for y in years if y not in missing]
        if s.year - 1 not in have or s.year not in have:
            raise Refuse(f'缺 {s.year - 1}／{s.year} 年休市日檔')
        last = max(y for y in have if all(z in have for z in range(s.year - 1, y + 1)))
        cal, x = [], dt.date(s.year - 1, 1, 1)
        while x <= dt.date(last, 12, 31):
            if FX.is_bd(x, hol):
                cal.append(x.isoformat())
            x += dt.timedelta(days=1)
        before = [c for c in cal if c < S]
        hist_days = before[-INIT_HIST_TD:]
        run_id = now.strftime('%Y%m%dT%H%M%S') + f'{now.microsecond // 1000:03d}Z'
        files = [('calendar.txt', ('\n'.join(cal) + '\n').encode('utf-8'), 'raw/official/twse_holiday', '', iso(now))]
        pre = self.prev_days(dt.date.fromisoformat(hist_days[0]), REF_HIST_TD) if hist_days else []
        got = self.load_daily(self.d['daily'], pre + hist_days)
        notes, rmiss = [], []
        rf, off = self.refs(hist_days[0] if hist_days else S, now, notes, rmiss)
        if rf:
            files.append(rf)
        st = PriceState()
        for hd in pre:
            st.feed(got.get(hd, []), hd)
        rows = []
        for hd in hist_days:
            dm, _ = delisted_map(self.d['lists'], cut09(dt.date.fromisoformat(hd)))
            if got.get(hd):
                rows += [dict(r, date=hd) for r in build_prices(got[hd], hd, dm, st, {(c, m) for (x, c, m) in off if x == hd}, notes)]
                st.feed(got[hd], hd)
        absent = [hd for hd in hist_days if not got.get(hd)]
        files.append(('prices_hist.csv.gz', gz(csv_text(HIST_COLS, rows)), 'agents/c4d/forward/tsd_extra/daily', '', iso(now)))
        # 處置歷史：上游首見列＋管道快照列（只取 strategy_start 台北 09:00 前收到者）
        cut = cut09(s)
        dh = []
        for r in rd_csv(os.path.join(self.d['lists'], 'disp_upstream_firstseen.csv')):
            if pts(r['received_utc']) < cut:
                dh.append(dict(r, source='upstream'))
        for r in [json.loads(x) for x in _lines(os.path.join(self.d['disp'], 'runs.jsonl'))]:
            if r.get('status') == 'ok' and pts(r['received_utc']) < cut:
                for x in rd_csv(os.path.join(self.d['disp'], r['snapshot'])):
                    dh.append(dict(x, received_utc=x.get('received_utc') or r['received_utc'], upstream_commit_time='', baseline='0',
                                   source='pipeline'))
        files.append(('disposal_history.csv', csv_text(DISPHIST_COLS, dh).encode('utf-8'),
                      'agents/c4d/list_pipeline＋agents/c4d/disp_pipeline', '', iso(now)))
        # 回看涵蓋：上游名單最早公告日～最後一次上游同步（收到）的台北日期
        syncs = [json.loads(x) for x in _lines(os.path.join(self.d['lists'], 'runs.jsonl'))]
        syncs = [r for r in syncs if r.get('status') == 'ok' and pts(r['received_utc']) < cut]
        cov = {}
        if syncs:
            end = max(pts(r['received_utc']) for r in syncs).astimezone(TPE).date().isoformat()
            for mk in ('twse', 'tpex'):
                a = [r['announce_date'] for r in dh if r.get('source') == 'upstream' and r['market'] == mk]
                if a:
                    cov[mk.upper()] = dict(start=min(a), end=end)
        if set(cov) != {'TWSE', 'TPEX'}:
            raise Refuse('上游處置名單同步不足，無法寫 coverage.json')
        files.append(('coverage.json', (json.dumps(cov, sort_keys=True) + '\n').encode('utf-8'), 'agents/c4d/list_pipeline', '', iso(now)))
        # 名單檔：strategy_start 09:00 前收到、資料日期 ≥ 前 10 個交易日者
        lo = before[-10] if len(before) >= 10 else before[0]
        for r in rd_csv(os.path.join(self.d['lists'], 'first_seen.csv')):
            if r['feed'] in LIST_FEEDS and pts(r['received_utc']) < cut and r['data_date'] >= lo:
                p = os.path.join(self.d['lists'], r['snapshot'])
                with open(p, 'rb') as fh:
                    b = fh.read()
                if sha(b) != r['sha256']:
                    raise Refuse(f'名單快照 sha 不符：{p}')
                files.append((f"lists/{r['feed']}/{os.path.basename(p)}", b, 'agents/c4d/list_pipeline/' + r['snapshot'],
                              r['upstream_commit'], r['received_utc']))
        e = self.e50_file(now)
        if not e:
            raise Refuse('缺 0050 除息檔')
        files.append(e)
        man = dict(date='_init', prev_manifest_sha256=None, missing=rmiss, strategy_start=S, calendar_last=cal[-1], notes=sorted(set(notes)),
                   prices_hist_days=len(hist_days), prices_hist_absent=absent, window_end_utc=iso(now), created_utc=iso(now),
                   generator='c4d_archive_inputs.py', generator_sha256=_self_sha(), format='C4D-ARCHIVE-1')
        return self._write_dir('_init', files, man, run_id, iso(now))


def _lines(p):
    if not os.path.exists(p):
        return []
    with open(p, encoding='utf-8') as fh:
        return [x for x in fh if x.strip()]


def _self_sha():
    with open(os.path.abspath(__file__), 'rb') as fh:
        return sha(fh.read())


def main(argv=None, _dirs=None, _clock=time.time, _loader=load_daily, _refs=load_ref_official):
    ap = argparse.ArgumentParser(description='C4-D 每日封存輸入')
    ap.add_argument('--date'); ap.add_argument('--init', action='store_true'); ap.add_argument('--strategy-start')
    a = ap.parse_args(argv)
    A = Archiver(_dirs, _clock, _loader, _refs)
    try:
        if a.init:
            if not a.strategy_start:
                raise Refuse('--init 須給 --strategy-start')
            msha, ents = A.init(a.strategy_start)
            print(f'written _init files {len(ents)} manifest_sha256 {msha}'); return 0
        if not a.date:
            raise Refuse('須給 --date')
        msha, ents, missing = A.daily(a.date)
        print(f'written {a.date} files {len(ents)} manifest_sha256 {msha} missing {missing or "none"}'); return 0
    except Refuse as e:
        print('拒絕：', e); return 2
    except (OSError, KeyError, ValueError) as e:
        print('錯誤：', type(e).__name__, str(e)[:200]); return 1


if __name__ == '__main__':
    sys.exit(main())
