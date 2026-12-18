#!/usr/bin/env python3
"""上市盤後零股行情（TWT53U）每日存檔與交易日指派（資料組；規格 agents/c4d/OPENAPI_ODDLOT_SPEC.txt；D-170 ⑤、D-171 ①④、D-175）。

**草稿：不屬 C4-D 判定輸入、不屬任何已登記程序；送 MON 稽核通過、總監核可後才取代臨時 snap.sh 的零股部分。**

端點白名單（寫死）：https://openapi.twse.com.tw/v1/exchangeReport/TWT53U（只此一個）。
時段：--slot 19:05（交易日 T 晚間主收，候選日 T）／08:52（次一交易日 T' 早上確認，候選日＝T' 的前一交易日）；
  排定後 2 小時內且同一台北日；每時段一次（重複 → refused_duplicate、0 請求）；非交易日、缺當年休市表 → 拒絕、不寫紀錄。
請求規則同 c4d_disp_openapi（OPENAPI_TOOL_SPEC 3.7、4.1、4.2）：本工具自己的 .state/.fetch.lock，間隔 ≥ 3.2 秒；不跟重導；中性 UA；
  403／429／3xx／挑戰頁 → 當日停止；逾時、5xx → 不重試；--max-time 60；存 Date／Last-Modified／ETag 標頭。每日請求上限 2。
輸出（--out；只追加）：raw/<UTC 毫秒時戳>Z_twt53u.json.gz（gzip mtime=0，原樣）＋ .sha256；runs.jsonl；unfetched.jsonl；
  oddlot_days.csv（trade_date_candidate, snapshot, raw_sha256, slot, method, status, decided_utc, note；一律追加，同一 trade_date 以最後一列為準）。
  **不輸出任何價格**；終端只印一行摘要（列數、有成交列數、狀態）。
日期指派（OPENAPI_ODDLOT_SPEC 第二節；無法判定一律不推定）：
  19:05：候選 T；Last-Modified 早於 T 14:30（台北）或本文 sha 同「前一個已指派交易日」→ stale（T 暫列未定）；否則 candidate。
  08:52：T 晚間為 candidate 且 sha 相同 → confirmed_sha；不同 → changed_overnight（兩份都保留，待 2.4 決定）；
         T 晚間 stale／缺：sha 與前一指派日不同 → candidate（method＝morning_late_update），相同 → stale。
  2.4 價格帶核對（confirmed／ambiguous）：price_band_check()，離線、事後；讀本機日 K 的 date_check 程式未寫（另案，見 README 段）。
結束碼：0 ok（或非交易日）；1 parse_error；2 fail（或缺休市表）；3 hard_blocked／blocked／refused_duplicate。

用法：
  python3 -I -B agents/oddlot_openapi/oddlot_snap.py --out agents/oddlot_openapi/pipeline --slot 19:05
  python3 -I -B agents/oddlot_openapi/oddlot_snap.py --out DIR --init-mode oddlot_openapi
  python3 -I -B agents/oddlot_openapi/oddlot_snap.py --out agents/oddlot_openapi/pipeline \\
      --register-legacy agents/c4d/disp_openapi/raw/20261218T122058Z_twse_oddlot_afterhours.json --legacy-date 2026-12-18
  python3 -I -B agents/oddlot_openapi/oddlot_snap.py --offline-parse FILE      （離線：只印列數，不發請求）
"""
from __future__ import annotations
import argparse, csv, datetime as dt, email.utils, gzip, hashlib, json, os, re, statistics, sys, time, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))                      # research/tw_stock_selection
sys.path.insert(0, os.path.join(ROOT, 'agents', 'c4d', 'tools'))
import c4d_disp_fetch as F  # noqa: E402  （營業日、鎖、狀態檔）
import c4d_disp_openapi as O  # noqa: E402  （判定規則 classify、標頭解析、curl 參數）

PIPELINE_DIR = os.path.join(HERE, 'pipeline')
MODE = 'oddlot_openapi'
CANON = {os.path.realpath(PIPELINE_DIR)}
HOST, URL = 'openapi.twse.com.tw', 'https://openapi.twse.com.tw/v1/exchangeReport/TWT53U'
SLOTS = {'19:05': dt.time(19, 5), '08:52': dt.time(8, 52)}
LATE_H, DAILY_MAX_REQ = 2, 2
UA = 'oddlot-openapi-snap/1.0 (research data pipeline; curl)'
TPE = F.TPE
KNOWN = {'Code', 'Name', 'TradeVolume', 'Transaction', 'TradeValue', 'TradePrice', 'BestBidPrice', 'BestBidVolume', 'BestAskPrice',
         'BestAskVolume'}
DAY_COLS = ['trade_date_candidate', 'snapshot', 'raw_sha256', 'slot', 'method', 'status', 'decided_utc', 'note']
ASSIGNED = ('candidate', 'confirmed_sha', 'changed_overnight', 'confirmed')
iso, parse_ts, tpe_date = F.iso, F.parse_ts, F.tpe_date
ParseError = F.ParseError


def curl_transport(url):
    """同 c4d_disp_openapi.curl_transport（不跟重導、--max-time 60、-D 存標頭），只換 UA。"""
    import subprocess, tempfile
    with tempfile.TemporaryDirectory(prefix='oddlot_') as td:
        tmp, hdr = os.path.join(td, 'body'), os.path.join(td, 'hdr')
        cp = subprocess.run(['curl', '-s', '--proto', '=https', '-A', UA, '-H', 'Accept: application/json', '-D', hdr,
                             '-o', tmp, '-w', '%{http_code}\t%{content_type}', '--max-time', '60', url], capture_output=True, text=True)
        body, hraw = b'', ''
        if os.path.exists(tmp):
            with open(tmp, 'rb') as fh:
                body = fh.read()
        if os.path.exists(hdr):
            with open(hdr, encoding='latin-1') as fh:
                hraw = fh.read()
    code, ctype = (cp.stdout.split('\t') + ['', ''])[:2]
    return dict(code=code, ctype=ctype, body=body, rc=cp.returncode, err=(cp.stderr or '')[-300:], headers=O._parse_headers(hraw))


def parse_oddlot(body):
    """→ dict(n_rows, n_traded, unknown_keys)。非 JSON 陣列、列非物件、缺 Code → ParseError。不回傳任何價格。"""
    try:
        payload = json.loads(bytes(body).decode('utf-8-sig'))
    except (ValueError, UnicodeDecodeError) as ex:
        raise ParseError(f'不是合法 JSON：{type(ex).__name__}')
    if not isinstance(payload, list):
        raise ParseError('回應不是 JSON 陣列')
    unknown, n_traded, n = set(), 0, 0
    for r in payload:
        if not isinstance(r, dict):
            raise ParseError('資料列不是物件')
        if 'Code' not in r:
            raise ParseError('必要鍵 Code 缺')
        unknown |= set(r) - KNOWN
        if not str(r.get('Code') or '').strip():
            continue
        n += 1
        n_traded += bool(str(r.get('TradePrice') or '').strip())
    return dict(n_rows=n, n_traded=n_traded, unknown_keys=sorted(unknown))


def schedule_check(slot, t):
    if slot not in SLOTS:
        return f'時段 {slot!r} 不是排定時段（19:05／08:52）'
    d = tpe_date(t)
    st = dt.datetime.combine(d, SLOTS[slot], TPE)
    lt = t.astimezone(TPE)
    if not (st <= lt < st + dt.timedelta(hours=LATE_H)):
        return f'執行時間 {lt:%H:%M}（台北）不在排定時刻 {slot} 後 {LATE_H} 小時內'
    return None


def resolve_mode(out, init_mode=None):
    p = os.path.join(out, 'MODE')
    cur = None
    if os.path.exists(p):
        with open(p, encoding='utf-8') as fh:
            cur = fh.read().strip()
        if cur != MODE:
            raise SystemExit(f'拒絕：{p} 內容不是 {MODE}')
    if os.path.realpath(out) in CANON:
        if init_mode:
            raise SystemExit('拒絕：固定目錄不可 --init-mode')
        if not cur:
            os.makedirs(out, exist_ok=True)
            with open(p, 'x', encoding='utf-8') as fh:
                fh.write(MODE + '\n')
        return MODE
    if init_mode:
        if cur:
            raise SystemExit(f'拒絕：{p} 已寫入，不可改')
        os.makedirs(out, exist_ok=True)
        with open(p, 'x', encoding='utf-8') as fh:
            fh.write(MODE + '\n')
        return MODE
    if not cur:
        raise SystemExit(f'拒絕：{out} 沒有 MODE 檔；非固定目錄須先 --init-mode {MODE}')
    return cur


def last_modified_utc(s):
    if not s:
        return None
    try:
        t = email.utils.parsedate_to_datetime(s)
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def decide(days, slot, T, sha, last_mod):
    """日期指派（純函式）：days＝oddlot_days.csv 既有列；回 (method, status, note)。"""
    prev = [r for r in days if r['trade_date_candidate'] < T.isoformat() and r['status'] in ASSIGNED]
    prev_h = prev[-1]['raw_sha256'] if prev else None
    lm = last_modified_utc(last_mod)
    lm_bad = lm is not None and lm < dt.datetime.combine(T, dt.time(14, 30), TPE)
    if slot == '19:05':
        if lm_bad:
            return 'evening', 'stale', 'Last-Modified 早於 T 14:30（2.2(a)）'
        if prev_h is not None and sha == prev_h:
            return 'evening', 'stale', '本文 sha 同前一指派日（2.2(b)）；T 暫列未定'
        return 'evening', 'candidate', ('首份或無前一指派日，只能用 2.2(a)、2.4（2.2(c)）' if prev_h is None else '')
    ev = [r for r in days if r['trade_date_candidate'] == T.isoformat() and r['method'] == 'evening']
    ev = ev[-1] if ev else None
    if ev and ev['status'] == 'candidate':
        if sha == ev['raw_sha256']:
            return 'morning_confirm', 'confirmed_sha', ''
        return 'morning_confirm', 'changed_overnight', '早上與晚間 sha 不同；兩份都保留，以 2.4 決定哪一份屬 T'
    if lm_bad:
        return 'morning_late_update', 'stale', 'Last-Modified 早於 T 14:30'
    if prev_h is not None and sha == prev_h:
        return 'morning_late_update', 'stale', '晚間未更新／缺，早上 sha 仍同前一指派日'
    return 'morning_late_update', 'candidate', '晚間 ' + (ev['status'] if ev else '缺') + '；早上為新值（API 晚於 19:05 才更新），待 2.4'


def tick(p):
    return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1.0 if p < 1000 else 5.0


def price_band_check(trades, ref, close_t, close_prev):
    """2.4（離線、事後）：trades＝[(code, TradePrice 字串)]；ref／close_t／close_prev＝{code: float}（T 參考價、T 收盤、T−1 收盤）。
    只用普通股代號 [1-9]\\d{3} 且 TradePrice 非空者。回 (status, stats)；stats 只含比例與中位數，不含個股價格。"""
    out, n, dev_t, dev_p = 0, 0, [], []
    for code, p in trades:
        if not re.fullmatch(r'[1-9]\d{3}', str(code)) or not str(p or '').strip():
            continue
        if code not in ref or code not in close_t or code not in close_prev:
            continue
        p = float(p); r = ref[code]; n += 1
        if p < r * 0.9 - tick(r) - 1e-9 or p > r * 1.1 + tick(r) + 1e-9:
            out += 1
        dev_t.append(abs(p / close_t[code] - 1)); dev_p.append(abs(p / close_prev[code] - 1))
    if n == 0:
        return 'ambiguous', dict(n=0, out_ratio=None, m_t=None, m_prev=None)
    st = dict(n=n, out_ratio=out / n, m_t=statistics.median(dev_t), m_prev=statistics.median(dev_p))
    ok = st['out_ratio'] <= 0.005 and st['m_t'] < st['m_prev']
    return ('confirmed' if ok else 'ambiguous'), st


class Runner(F.Runner):
    def __init__(self, out, transport=curl_transport, clock=time.time, sleep=time.sleep, hol=None):
        self.out, self.mode = out, resolve_mode(out)
        self.state = os.path.join(out, '.state')
        self.transport, self.clock, self.sleep = transport, clock, sleep
        self.hol = hol if hol is not None else set()
        for sub in ('raw', '.state'):
            os.makedirs(os.path.join(out, sub), exist_ok=True)
        self.n_requests = 0

    def days(self):
        p = self._p(self.out, 'oddlot_days.csv')
        if not os.path.exists(p):
            return []
        with open(p, encoding='utf-8') as fh:
            return list(csv.DictReader(fh))

    def add_day(self, row):
        p = self._p(self.out, 'oddlot_days.csv')
        hdr = not os.path.exists(p)
        with open(p, 'a', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=DAY_COLS, lineterminator='\n')
            if hdr:
                w.writeheader()
            w.writerow(row)

    def write_raw(self, body, recv):
        stamp = recv.strftime('%Y%m%dT%H%M%S') + f'{recv.microsecond // 1000:03d}Z'
        name = f'{stamp}_twt53u.json.gz'
        path = self._p(self.out, 'raw', name)
        gz = gzip.compress(body, compresslevel=9, mtime=0)
        try:
            with open(path, 'xb') as f:
                f.write(gz)
        except FileExistsError:
            raise SystemExit(f'拒絕覆寫既有原始回應 {path}')
        with open(path + '.sha256', 'x', encoding='utf-8') as f:
            f.write(f'{hashlib.sha256(body).hexdigest()}  {name[:-3]}（未壓縮本文）\n{hashlib.sha256(gz).hexdigest()}  {name}\n')
        return os.path.relpath(path, self.out)

    def run(self, slot):
        now = self.now()
        bad = schedule_check(slot, now)
        if bad:
            raise SystemExit(f'拒絕（排定條件）：{bad}')
        today = tpe_date(now)
        T = today if slot == '19:05' else O.prev_bd(today, self.hol)
        skey = f'{today}|{slot}'
        base = dict(run_id=iso(now), slot=slot, slot_key=skey, tpe_date=today.isoformat(), trade_date_candidate=T.isoformat(),
                    host=HOST, url=URL, requested=False)
        u = urllib.parse.urlsplit(URL)
        if u.scheme != 'https' or u.hostname != HOST:
            raise SystemExit('拒絕：主機不在白名單')
        with self.lock('.slot.lock'):
            if f'{HOST}|{skey}' in self.slot_runs():
                self.append('runs.jsonl', dict(base, status='refused_duplicate', reason=f'時段 {skey} 已執行過'))
                return 3, None
            self.mark_slot_run(f'{HOST}|{skey}', iso(now))
        att = [x for x in self.attempts().get(HOST, []) if tpe_date(parse_ts(x['ts'])) == today]
        why = ('hard_stop_today：當日已遇 403／429／3xx／挑戰頁' if any(x['result'] == 'hard_blocked' for x in att) else
               f'daily_limit：當日已請求 {len(att)} 次' if len(att) >= DAILY_MAX_REQ else None)
        if why:
            self.unfetched(dict(base, status='blocked', reason=why))
            return 3, None
        with self.slot_lock() as info:
            r = self.transport(URL)
            self.n_requests += 1
        recv = self.now()
        body, hd = r.get('body') or b'', r.get('headers') or {}
        rec = dict(base, requested=True, received_utc=iso(recv), gap_prev_start_s=info['gap_prev'], http=r.get('code'), ctype=r.get('ctype'),
                   hdr_date=hd.get('date'), hdr_last_modified=hd.get('last-modified'), hdr_etag=hd.get('etag'), curl_rc=r.get('rc'),
                   bytes=len(body), raw_sha256=hashlib.sha256(body).hexdigest())
        a = dict(ts=iso(recv), slot=slot, slot_key=skey, http=r.get('code'))
        st, why = O.classify(r)
        if st:
            self.add_attempt(HOST, dict(a, result=st, why=why))
            self.unfetched(dict(rec, status=st, reason=why + '：不重試'))
            return (3 if st == 'hard_blocked' else 2), None
        with self.lock('.write.lock'):
            rec['raw_path'] = self.write_raw(body, recv)
            try:
                info2 = parse_oddlot(body)
            except ParseError as ex:
                self.add_attempt(HOST, dict(a, result='parse_error'))
                self.unfetched(dict(rec, status='parse_error', reason=str(ex)[:200]))
                return 1, None
            method, status, note = decide(self.days(), slot, T, rec['raw_sha256'], hd.get('last-modified'))
            self.add_day(dict(trade_date_candidate=T.isoformat(), snapshot=rec['raw_path'], raw_sha256=rec['raw_sha256'], slot=slot,
                              method=method, status=status, decided_utc=iso(recv), note=note))
        self.add_attempt(HOST, dict(a, result='ok'))
        rec.update(info2, status='ok', day_status=status, day_method=method, reason='')
        self.append('runs.jsonl', rec)
        return 0, rec

    def register_legacy(self, path, trade_date):
        with open(path, 'rb') as fh:
            body = fh.read()
        sha = hashlib.sha256(body).hexdigest()
        if any(r['raw_sha256'] == sha for r in self.days()):
            raise SystemExit('拒絕：此檔已登記')
        parse_oddlot(body)
        self.add_day(dict(trade_date_candidate=trade_date, snapshot=os.path.relpath(os.path.abspath(path), ROOT), raw_sha256=sha, slot='',
                          method='evening', status='unresolved', decided_utc=iso(self.now()),
                          note='snap.sh 首份；無標頭；source_path 參照，不搬不改（OPENAPI_ODDLOT_SPEC 2.6、3.6）'))
        return sha

    def append_date_check(self, trade_date, status, stats, snapshot='', sha=''):
        """2.4 結果追加一列（confirmed／ambiguous）；stats 只含比例與中位數。"""
        if status not in ('confirmed', 'ambiguous'):
            raise ValueError(status)
        self.add_day(dict(trade_date_candidate=trade_date, snapshot=snapshot, raw_sha256=sha, slot='', method='date_check', status=status,
                          decided_utc=iso(self.now()), note=json.dumps(stats, ensure_ascii=False)))


def main(argv=None, transport=curl_transport, clock=time.time, sleep=time.sleep, holiday_dir=F.HOLIDAY_DIR):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out')
    ap.add_argument('--init-mode', choices=(MODE,))
    ap.add_argument('--slot', choices=tuple(SLOTS))
    ap.add_argument('--register-legacy', metavar='FILE')
    ap.add_argument('--legacy-date')
    ap.add_argument('--offline-parse', metavar='FILE')
    a = ap.parse_args(argv)
    if a.offline_parse:
        with open(a.offline_parse, 'rb') as fh:
            body = fh.read()
        try:
            print(json.dumps(dict(file=a.offline_parse, sha256=hashlib.sha256(body).hexdigest(), **parse_oddlot(body)), ensure_ascii=False))
            return 0
        except ParseError as ex:
            print(json.dumps(dict(file=a.offline_parse, status='parse_error', reason=str(ex)), ensure_ascii=False))
            return 1
    if not a.out:
        raise SystemExit('須指定 --out')
    if a.init_mode:
        if a.slot or a.register_legacy:
            raise SystemExit('拒絕：--init-mode 單獨使用')
        resolve_mode(a.out, a.init_mode); print(f'已寫入 MODE {MODE}'); return 0
    if a.register_legacy:
        if a.slot or not a.legacy_date:
            raise SystemExit('--register-legacy 須搭配 --legacy-date，且不可與 --slot 併用')
        dt.date.fromisoformat(a.legacy_date)
        R = Runner(a.out, transport=transport, clock=clock, sleep=sleep)
        print('已登記', R.register_legacy(a.register_legacy, a.legacy_date)); return 0
    if not a.slot:
        raise SystemExit('須指定 --slot（19:05／08:52）')
    now = dt.datetime.fromtimestamp(clock(), dt.timezone.utc)
    bad = schedule_check(a.slot, now)
    if bad:
        raise SystemExit(f'拒絕（排定條件）：{bad}')
    today = tpe_date(now)
    hol, missing = F.load_holidays([today.year - 1, today.year, today.year + 1], holiday_dir)
    if today.year in missing:
        print(f'拒絕：缺 {today.year} 年休市表；未發請求、未寫紀錄；結束碼 2'); return 2
    if not F.is_bd(today, hol):
        print(f'非交易日（台北 {today}）：未發請求、未寫紀錄；結束碼 0'); return 0
    R = Runner(a.out, transport=transport, clock=clock, sleep=sleep, hol=hol)
    rc, rec = R.run(a.slot)
    print(f'時段 {a.slot}；台北日 {today}；' + (f'ok {rec["n_rows"]} 列、有成交 {rec["n_traded"]} 列；候選日 {rec["trade_date_candidate"]} '
                                              f'{rec["day_method"]}／{rec["day_status"]}' if rec else '未取得') + f'；實際請求 {R.n_requests} 次；結束碼 {rc}')
    return rc


if __name__ == '__main__':
    sys.exit(main())
