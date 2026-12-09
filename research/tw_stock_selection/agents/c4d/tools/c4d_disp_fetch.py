#!/usr/bin/env python3
"""C4-D 每日處置名單抓取（資料組；PREREG v1.2 14.1(1)；D-077 ④⑦⑧）。

來源（只用上游 tw-stock-data suspend.py 既有的兩個官方端點，不開新來源）：
  上市 https://www.twse.com.tw/rwd/zh/announcement/punish?startDate=YYYYMMDD&endDate=YYYYMMDD&response=json
  上櫃 https://www.tpex.org.tw/www/zh-tw/bulletin/disposal?startDate=YYYY/MM/DD&endDate=YYYY/MM/DD&response=json
  （兩站日期格式相反；寫錯不報錯、會回「今天」——以回應自報日期核對，不符整發丟棄。）

查詢區間：起＝基準日 − lookback 個日曆日（預設 30）；終＝基準日之後第 N 個營業日（預設 10；D-077 ⑦）。
  官方端點依「處置期間」篩選，終點只到當天會漏掉次一營業日才開始的處置（GOV_DATA_PREREQ 3.5）。
  營業日＝週一～週五扣除證交所休市日（raw/official/twse_holiday 的 holidaySchedule JSON；缺年份時退回只扣週末並記錄）。
  週五與連假前一個交易日加查：排程另跑一次並加 --extra（README）；每次執行都在紀錄中寫 needs_extra（次一交易日距今 >1 日曆日）。

輸出（--out 目錄；全部 append-only，既有檔不覆寫）：
  snapshots/<UTC 時戳>_<market>.csv  每次每市場一檔，只有名單欄位：
      market,code,name,announce_date,start_date,end_date,cumulative,reason,measure,content,first_seen_utc,received_utc
      （measure／content＝官方「處置措施」「處置內容」原文，取得到才填；價格、本益比、編號、備註等欄位解析時即丟棄，不落檔、不顯示）
  snapshots/<同名>.csv.sha256 與 SHA256SUMS（追加）；原始回應不落檔，只記 sha256。
  first_seen.csv  鍵 (market,code,announce_date,start_date,end_date) 第一次收到的 UTC 時間；只追加新鍵。
  runs.jsonl      每次請求一行（URL、HTTP 碼、bytes、原始回應 sha256、開始／收到時間、與上一請求間隔、結果）。
  unfetched.jsonl 「未取得」紀錄（被擋、冷卻中、達重試上限、網路錯誤、回應不符）。
狀態（--state 目錄，預設 <out>/.state）：.last_request（請求間隔）、.fetch.lock（跨程序互斥）、host_blocks.json（被擋紀錄）。

限流與被擋（D-077 ④；14.1(1)）：
  相鄰請求開始時間 ≥ 3.2 秒（跨程序檔案鎖）。不跟重導。
  403、429、證交所 307（限流），或 200 但內容為安全性／挑戰頁 → 記「未取得」，該站本次不再請求，不重試、不繞過，結束碼 3。
  被擋後 24 小時內再執行 → 不發請求，記「未取得（冷卻中）」，結束碼 3。
  同一站被擋次數累計達 4（首次＋D-077 ④ 的 3 次重試）→ 不再請求，記「達重試上限，回報總監」，結束碼 3；
  解除須總監裁定後由人手動編輯 host_blocks.json（程式不提供繞過參數）。某站成功取得後，其被擋紀錄移入 history。
結束碼：0 全部取得；1 解析或程式錯誤（該市場不落檔）；2 其他未取得（網路錯誤、非 200、回應日期不符等）；3 被擋／冷卻／達上限。多種並存取最大。

用法：
  python3 -I -B c4d_disp_fetch.py --out DIR [--asof YYYY-MM-DD] [--markets twse,tpex] [--lookback-days 30] [--ahead-bd 10] [--extra]
  python3 -I -B c4d_disp_fetch.py --out DIR --start 2026-12-01 --end 2027-01-15   （指定查詢區間，例如 12 月整月核對）
  python3 -I -B c4d_disp_fetch.py --out DIR --register-block www.twse.com.tw 2026-12-09T04:47:41Z "307（GOV_DATA_PREREQ 4.1）"
      （把程式外已發生的被擋事件記入狀態，使 24 小時冷卻與重試上限照算；不發請求）
"""
from __future__ import annotations
import argparse, contextlib, csv, datetime as dt, glob, hashlib, io, json, os, re, subprocess, sys, tempfile, time, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))          # research/tw_stock_selection
HOLIDAY_DIR = os.path.join(ROOT, 'raw', 'official', 'twse_holiday')
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36'
GAP = 3.2
COOLDOWN_H = 24
MAX_BLOCKS = 4                     # 首次被擋＋最多 3 次重試（D-077 ④）
TPE = dt.timezone(dt.timedelta(hours=8))
ENDPOINTS = {
    'twse': ('www.twse.com.tw', 'https://www.twse.com.tw/rwd/zh/announcement/punish?startDate={s}&endDate={e}&response=json', '%Y%m%d'),
    'tpex': ('www.tpex.org.tw', 'https://www.tpex.org.tw/www/zh-tw/bulletin/disposal?startDate={s}&endDate={e}&response=json', '%Y/%m/%d'),
}
ALLOWED_HOSTS = {v[0] for v in ENDPOINTS.values()}
OUT_COLS = ['market', 'code', 'name', 'announce_date', 'start_date', 'end_date', 'cumulative', 'reason', 'measure', 'content',
            'first_seen_utc', 'received_utc']
KEY_COLS = ['market', 'code', 'announce_date', 'start_date', 'end_date']
# 上游 suspend.py 記錄的欄序（回應沒有 fields 時才用）：
POS = {'twse': dict(announce=1, code=2, name=3, cum=4, reason=5, period=6, measure=7, content=8),   # 編號,公布日期,證券代號,證券名稱,累計,處置條件,處置起迄時間,處置措施,處置內容,備註
       'tpex': dict(announce=1, code=2, name=3, cum=4, period=5, reason=6, content=7)}             # 編號,公布日期,證券代號,證券名稱,累計,處置起訖時間,處置原因,處置內容,收盤價,本益比,(空)


class ParseError(Exception):
    pass


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def iso(t):
    return t.isoformat(timespec='seconds').replace('+00:00', 'Z')


# ------------------------------------------------------------------ 營業日
def load_holidays(years, holiday_dir=HOLIDAY_DIR):
    """證交所 holidaySchedule JSON（最新一個抓取資料夾優先）。回傳 (休市日集合, 缺少的年份)。
    名稱含「交易日」者（開始交易日、最後交易日）是交易日，其餘列為休市（含「市場無交易，僅辦理結算交割作業」）。"""
    hol, missing = set(), []
    for y in sorted(set(years)):
        cands = sorted(glob.glob(os.path.join(holiday_dir, '*', f'twse_holidaySchedule_{y}.json')))
        if not cands:
            missing.append(y); continue
        with open(cands[-1], encoding='utf-8') as fh:
            d = json.load(fh)
        for r in d.get('data') or []:
            if len(r) >= 2 and '交易日' not in str(r[1]):
                try:
                    hol.add(dt.date.fromisoformat(str(r[0])[:10]))
                except ValueError:
                    pass
    return hol, missing


def is_bd(d, hol):
    return d.weekday() < 5 and d not in hol


def add_bd(d, n, hol):
    x = d
    while n > 0:
        x += dt.timedelta(days=1)
        if is_bd(x, hol):
            n -= 1
    return x


def needs_extra(d, hol):
    """基準日是交易日且次一交易日距今 >1 日曆日（週五、連假前一交易日）→ 應加查。"""
    return is_bd(d, hol) and (add_bd(d, 1, hol) - d).days > 1


# ------------------------------------------------------------------ 解析
def roc_to_iso(v):
    m = re.match(r'^\s*\*?\s*(\d{2,3})[/.\-](\d{1,2})[/.\-](\d{1,2})\s*$', str(v or ''))
    if not m:
        return ''
    try:
        return dt.date(int(m.group(1)) + 1911, int(m.group(2)), int(m.group(3))).isoformat()
    except ValueError:
        return ''


def clean_name(v):
    return re.sub(r'\s*\([^)]*\)\s*$', '', str(v or '')).strip()


def clean_text(v):
    return re.sub(r'\s+', ' ', str(v or '').replace('　', ' ')).strip()


def _num(v):
    s = '' if v is None else str(v).replace(',', '').strip()
    return s if re.fullmatch(r'-?\d+', s) else ''


def field_map(fields):
    """依欄名找出名單欄位的位置；其他欄（編號、收盤價、本益比、備註…）一律不取。"""
    ix = {}
    for i, f in enumerate(fields or []):
        f = str(f).strip()
        if f in ('公布日期', '公告日期'): ix.setdefault('announce', i)
        elif f == '證券代號': ix.setdefault('code', i)
        elif f == '證券名稱': ix.setdefault('name', i)
        elif f.startswith('累計'): ix.setdefault('cum', i)
        elif f.startswith('處置起') or f == '處置期間': ix.setdefault('period', i)
        elif f in ('處置條件', '處置原因'): ix.setdefault('reason', i)
        elif f == '處置措施': ix.setdefault('measure', i)
        elif f == '處置內容': ix.setdefault('content', i)
    return ix


def table_of(payload):
    """回傳 (fields, rows, echo)。頂層 data／fields（證交所），或 tables[0]（櫃買）。"""
    if not isinstance(payload, dict):
        raise ParseError('回應不是 JSON 物件')
    echo = [str(payload.get(k)) for k in ('date', 'title') if payload.get(k)]
    if isinstance(payload.get('data'), list):
        return payload.get('fields'), payload['data'], echo
    for t in payload.get('tables') or []:
        if isinstance(t, dict) and isinstance(t.get('data'), list):
            echo += [str(t.get(k)) for k in ('date', 'title', 'subtitle') if t.get(k)]
            return t.get('fields'), t['data'], echo
    return None, None, echo


def echo_ok(echo, start):
    """回應自報日期須含查詢起日（西元或民國，只比數字）；回應沒有自報日期時無法核對，視為通過並記錄。"""
    if not echo:
        return True, '（回應沒有自報日期，無法核對）'
    ymd = start.strftime('%Y%m%d'); roc = f'{start.year - 1911}{start:%m%d}'
    flat = ' '.join(re.sub(r'\D', '', e) for e in echo)
    return (ymd in flat or roc in flat), ' | '.join(echo)[:200]


def parse_payload(market, payload):
    """官方 JSON → 名單列（只含名單欄位）。無資料佔位列（代號空）丟棄。"""
    fields, rows, _ = table_of(payload)
    if rows is None:
        stat = str(payload.get('stat', ''))
        if '沒有符合' in stat or '查無' in stat:
            return []
        raise ParseError(f'回應沒有資料表（stat={stat[:60]!r}）')
    if fields:
        ix = field_map(fields)
        need = {'announce', 'code', 'name', 'period'} - set(ix)
        if need:
            raise ParseError(f'欄名缺 {sorted(need)}；fields={fields}')
    else:
        ix = POS[market]
    if market == 'twse' and isinstance(payload.get('total'), (int, str)) and str(payload.get('total')).isdigit():
        if int(payload['total']) != len(rows):
            raise ParseError(f'total {payload["total"]} 與列數 {len(rows)} 不符')
    get = lambda r, k: (r[ix[k]] if k in ix and ix[k] < len(r) else '')
    out = []
    for r in rows:
        if not isinstance(r, list):
            raise ParseError('資料列不是陣列')
        code = str(get(r, 'code') or '').strip()
        if not code:
            continue                                   # 櫃買「本日無處置資料」佔位列
        per = re.findall(r'(\d{2,3}[/.\-]\d{1,2}[/.\-]\d{1,2})', str(get(r, 'period') or ''))
        rec = dict(market=market, code=code, name=clean_name(get(r, 'name')), announce_date=roc_to_iso(get(r, 'announce')),
                   start_date=roc_to_iso(per[0]) if per else '', end_date=roc_to_iso(per[1]) if len(per) > 1 else '',
                   cumulative=_num(get(r, 'cum')), reason=clean_text(re.sub(r'\s*\([^)]*\)\s*$', '', str(get(r, 'reason') or ''))),
                   measure=clean_text(get(r, 'measure')), content=clean_text(get(r, 'content')))
        if not (rec['announce_date'] and rec['start_date'] and rec['end_date']):
            raise ParseError(f'日期無法解析：{code} {get(r, "announce")!r} {get(r, "period")!r}')
        out.append(rec)
    return out


# ------------------------------------------------------------------ 請求
def curl_transport(url):
    """發一次請求（不跟重導）。回 dict(code, ctype, location, body, rc, err)。原始回應只在記憶體，暫存檔立即刪除。"""
    with tempfile.TemporaryDirectory(prefix='c4d_disp_') as td:
        tmp = os.path.join(td, 'body')
        cp = subprocess.run(['curl', '-s', '--proto', '=https', '-A', UA, '-H', 'Accept: application/json,text/plain,*/*',
                             '-o', tmp, '-w', '%{http_code}\t%{content_type}\t%{redirect_url}', '--max-time', '60', url],
                            capture_output=True, text=True)
        body = b''
        if os.path.exists(tmp):
            with open(tmp, 'rb') as fh:
                body = fh.read()
    code, ctype, loc = (cp.stdout.split('\t') + ['', '', ''])[:3]
    return dict(code=code, ctype=ctype, location=loc, body=body, rc=cp.returncode, err=(cp.stderr or '')[-300:])


class Runner:
    def __init__(self, out, state=None, transport=curl_transport, clock=time.time, sleep=time.sleep):
        self.out = out
        self.state = state or os.path.join(out, '.state')
        self.transport, self.clock, self.sleep = transport, clock, sleep
        os.makedirs(os.path.join(out, 'snapshots'), exist_ok=True)
        os.makedirs(self.state, exist_ok=True)
        self.n_requests = 0

    # ---- 狀態檔
    def _p(self, *a):
        return os.path.join(*a)

    def blocks(self):
        try:
            with open(self._p(self.state, 'host_blocks.json'), encoding='utf-8') as fh:
                return json.load(fh)
        except Exception:
            return {}

    def save_blocks(self, b):
        tmp = self._p(self.state, 'host_blocks.json.tmp')
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(b, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self._p(self.state, 'host_blocks.json'))

    def register_block(self, host, ts, why):
        b = self.blocks(); h = b.setdefault(host, {'active': [], 'history': []})
        h['active'].append(dict(ts=ts, why=why, source='register-block（程式外事件）'))
        self.save_blocks(b)

    def gate(self, host, now):
        """回 None（可請求）或未取得原因。"""
        act = self.blocks().get(host, {}).get('active', [])
        if len(act) >= MAX_BLOCKS:
            return f'blocked_limit：被擋 {len(act)} 次已達上限（首次＋3 次重試，D-077 ④），不再請求，回報總監'
        if act:
            last = dt.datetime.fromisoformat(act[-1]['ts'].replace('Z', '+00:00'))
            if (now - last).total_seconds() < COOLDOWN_H * 3600:
                return f'cooldown：上次被擋 {act[-1]["ts"]}（{act[-1]["why"]}）未滿 {COOLDOWN_H} 小時，不發請求'
        return None

    def append(self, name, obj):
        with open(self._p(self.out, name), 'a', encoding='utf-8') as f:
            f.write(json.dumps(obj, ensure_ascii=False) + '\n')

    @contextlib.contextmanager
    def slot(self):
        import fcntl
        with open(self._p(self.state, '.fetch.lock'), 'a') as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            try:
                with open(self._p(self.state, '.last_request')) as fh:
                    last = float(fh.read())
            except Exception:
                last = 0.0
            d = GAP - (self.clock() - last)
            if d > 0:
                self.sleep(d)
            start = self.clock()
            with open(self._p(self.state, '.last_request'), 'w') as f:
                f.write('%.6f' % start)
            try:
                yield dict(start=start, gap_prev=(round(start - last, 3) if last else None), slept=round(max(d, 0), 3))
            finally:
                fcntl.flock(lk, fcntl.LOCK_UN)

    # ---- 一個市場
    def fetch_market(self, market, s, e, run_meta):
        host, tmpl, fmt = ENDPOINTS[market]
        url = tmpl.format(s=s.strftime(fmt), e=e.strftime(fmt))
        u = urllib.parse.urlsplit(url)
        if u.scheme != 'https' or u.hostname not in ALLOWED_HOSTS:
            raise SystemExit(f'拒絕：主機不在白名單 {u.hostname}')
        base = dict(run_meta, market=market, url=url)
        why = self.gate(host, now_utc())
        if why:
            rec = dict(base, ts=iso(now_utc()), result='未取得', status='blocked', reason=why, requested=False)
            self.append('runs.jsonl', rec); self.append('unfetched.jsonl', rec)
            return 3, None
        with self.slot() as info:
            r = self.transport(url)
            self.n_requests += 1
        recv = now_utc()
        body = r['body'] or b''
        sha = hashlib.sha256(body).hexdigest()
        head = body[:8000]
        challenge = (b'cf-chl' in head.lower() or b'captcha' in head.lower() or b'just a moment' in head.lower()
                     or '安全性考量'.encode() in head or b'access denied' in head.lower() or b'request rejected' in head.lower())
        rec = dict(base, start_utc=iso(dt.datetime.fromtimestamp(info['start'], dt.timezone.utc)), received_utc=iso(recv),
                   gap_prev_start_s=info['gap_prev'], http=r['code'], ctype=r['ctype'], location=r.get('location', ''), bytes=len(body),
                   raw_sha256=sha, curl_rc=r['rc'], requested=True)
        blocked = r['code'] in ('403', '429') or (market == 'twse' and r['code'] == '307') or (r['code'] == '200' and challenge)
        if blocked:
            b = self.blocks(); h = b.setdefault(host, {'active': [], 'history': []})
            h['active'].append(dict(ts=iso(recv), why=f'HTTP {r["code"]}' + ('（挑戰頁）' if challenge else ''), source='c4d_disp_fetch'))
            self.save_blocks(b)
            rec.update(result='未取得', status='blocked', reason=f'HTTP {r["code"]}{"／挑戰頁" if challenge else ""}：不重試、不繞過；本站本次停止')
            self.append('runs.jsonl', rec); self.append('unfetched.jsonl', rec)
            return 3, None
        if r['code'] != '200' or r['rc'] != 0 or not body:
            rec.update(result='未取得', status='fail', reason=f'HTTP {r["code"]} curl_rc {r["rc"]} {r.get("err", "")[:120]}')
            self.append('runs.jsonl', rec); self.append('unfetched.jsonl', rec)
            return 2, None
        try:
            payload = json.loads(body.decode('utf-8'))
        except Exception as ex:
            rec.update(result='未取得', status='fail', reason=f'JSON 解析失敗 {type(ex).__name__}')
            self.append('runs.jsonl', rec); self.append('unfetched.jsonl', rec)
            return 2, None
        _f, _r, echo = table_of(payload) if isinstance(payload, dict) else (None, None, [])
        ok, echo_s = echo_ok(echo, s)
        rec['echo'] = echo_s
        if not ok:
            rec.update(result='未取得', status='fail', reason='回應自報日期與查詢起日不符（日期格式錯誤時官方會回今天），整發丟棄')
            self.append('runs.jsonl', rec); self.append('unfetched.jsonl', rec)
            return 2, None
        try:
            rows = parse_payload(market, payload)
        except ParseError as ex:
            rec.update(result='解析錯誤', status='parse_error', reason=str(ex)[:300])
            self.append('runs.jsonl', rec)
            return 1, None
        del payload, body                               # 原始回應（含價格欄）不保留
        snap = self.write_snapshot(market, rows, recv)
        b = self.blocks()
        if host in b and b[host].get('active'):
            b[host]['history'] += [dict(x, cleared=iso(recv)) for x in b[host]['active']]; b[host]['active'] = []
            self.save_blocks(b)
        rec.update(result='取得', status='ok', n_rows=len(rows), snapshot=os.path.relpath(snap[0], self.out), snapshot_sha256=snap[1],
                   n_new_keys=snap[2])
        self.append('runs.jsonl', rec)
        return 0, rows

    def write_snapshot(self, market, rows, recv):
        fs_path = self._p(self.out, 'first_seen.csv')
        seen = {}
        if os.path.exists(fs_path):
            with open(fs_path, encoding='utf-8') as fh:
                for r in csv.DictReader(fh):
                    seen.setdefault(tuple(r[k] for k in KEY_COLS), r['first_seen_utc'])
        new = []
        ts = iso(recv)
        for r in rows:
            k = tuple(r[c] for c in KEY_COLS)
            if k not in seen:
                seen[k] = ts; new.append(k)
        if new:
            hdr = not os.path.exists(fs_path)
            with open(fs_path, 'a', encoding='utf-8', newline='') as f:
                w = csv.writer(f)
                if hdr:
                    w.writerow(KEY_COLS + ['first_seen_utc'])
                for k in new:
                    w.writerow(list(k) + [ts])
        stamp = recv.strftime('%Y%m%dT%H%M%S') + f'{recv.microsecond // 1000:03d}Z'
        path = self._p(self.out, 'snapshots', f'{stamp}_{market}.csv')
        if os.path.exists(path):
            raise SystemExit(f'拒絕覆寫既有快照 {path}')
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=OUT_COLS, lineterminator='\n')
        w.writeheader()
        for r in sorted(rows, key=lambda r: (r['announce_date'], r['code'], r['start_date'], r['end_date'])):
            w.writerow(dict(r, first_seen_utc=seen[tuple(r[c] for c in KEY_COLS)], received_utc=ts))
        data = buf.getvalue().encode('utf-8')
        with open(path, 'xb') as f:
            f.write(data)
        sha = hashlib.sha256(data).hexdigest()
        with open(path + '.sha256', 'x', encoding='utf-8') as f:
            f.write(f'{sha}  {os.path.basename(path)}\n')
        with open(self._p(self.out, 'SHA256SUMS'), 'a', encoding='utf-8') as f:
            f.write(f'{sha}  snapshots/{os.path.basename(path)}\n')
        return path, sha, len(new)


def query_range(asof, lookback, ahead, hol):
    return asof - dt.timedelta(days=lookback), add_bd(asof, ahead, hol)


def main(argv=None, transport=curl_transport):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', required=True)
    ap.add_argument('--state')
    ap.add_argument('--asof', help='基準日（台北日期）；預設今天')
    ap.add_argument('--markets', default='twse,tpex')
    ap.add_argument('--lookback-days', type=int, default=30)
    ap.add_argument('--ahead-bd', type=int, default=10)
    ap.add_argument('--start'); ap.add_argument('--end')
    ap.add_argument('--extra', action='store_true', help='週五／連假前加查（只標記本次為加查）')
    ap.add_argument('--holiday-dir', default=HOLIDAY_DIR)
    ap.add_argument('--register-block', nargs=3, metavar=('HOST', 'TS_UTC', 'WHY'))
    a = ap.parse_args(argv)
    R = Runner(a.out, a.state, transport=transport)
    if a.register_block:
        host, ts, why = a.register_block
        if host not in ALLOWED_HOSTS:
            raise SystemExit('拒絕：主機不在白名單')
        dt.datetime.fromisoformat(ts.replace('Z', '+00:00'))
        R.register_block(host, ts, why)
        print('已記錄被擋事件', host, ts, why)
        return 0
    asof = dt.date.fromisoformat(a.asof) if a.asof else now_utc().astimezone(TPE).date()
    hol, missing = load_holidays([asof.year, asof.year + 1], a.holiday_dir)
    if a.start or a.end:
        if not (a.start and a.end):
            raise SystemExit('--start 與 --end 須同時給')
        s, e = dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end)
    else:
        s, e = query_range(asof, a.lookback_days, a.ahead_bd, hol)
    run_meta = dict(run_id=iso(now_utc()), asof=asof.isoformat(), query_start=s.isoformat(), query_end=e.isoformat(),
                    extra=a.extra, needs_extra=needs_extra(asof, hol), holiday_years_missing=missing, pid=os.getpid())
    rcs, summary = [], []
    for m in [x.strip() for x in a.markets.split(',') if x.strip()]:
        if m not in ENDPOINTS:
            raise SystemExit(f'未知市場 {m}')
        rc, rows = R.fetch_market(m, s, e, run_meta)
        rcs.append(rc)
        summary.append(f'{m}：' + (f'取得 {len(rows)} 筆' if rc == 0 else {1: '解析錯誤（未落檔）', 2: '未取得', 3: '未取得（被擋／冷卻／達上限）'}[rc]))
    rc = 3 if 3 in rcs else (1 if 1 in rcs else (2 if 2 in rcs else 0))
    print(f'查詢 {s}～{e}（基準日 {asof}；加查 {a.extra}；應加查 {run_meta["needs_extra"]}；缺休市表年份 {missing or "無"}）；'
          f'實際請求 {R.n_requests} 次；' + '；'.join(summary) + f'；結束碼 {rc}')
    return rc


if __name__ == '__main__':
    sys.exit(main())
