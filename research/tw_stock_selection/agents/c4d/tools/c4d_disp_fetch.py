#!/usr/bin/env python3
"""C4-D 每日處置名單抓取（資料組；PREREG v1.3／v1.4 14.1(1)；D-077 ④⑦⑧、D-078 M2、D-079 B-1～B-3）。

來源（只用上游 tw-stock-data suspend.py 既有的兩個官方端點，不開新來源）：
  上市 https://www.twse.com.tw/rwd/zh/announcement/punish?startDate=YYYYMMDD&endDate=YYYYMMDD&response=json
  上櫃 https://www.tpex.org.tw/www/zh-tw/bulletin/disposal?startDate=YYYY/MM/DD&endDate=YYYY/MM/DD&response=json
  （兩站日期格式相反；寫錯不報錯、會回「今天」——以回應自報日期核對，不符整發丟棄。）
  User-Agent 為中性字串（見 UA），不偽裝瀏覽器。

模式（D-079 B-1、D-081 T-1／T-2；寫在輸出目錄的 MODE 檔，不是執行參數；一經寫入不可改）：
  被擋分兩類（D-081 T-1）：證交所 307（限流）＝可重試；403、429、挑戰頁＝硬擋，兩種模式都立即停止、不重試。
  forward   ＝前推（F 段每日管道；固定目錄 agents/c4d/disp_pipeline/）：
              只接受排定時段（--slot 18:30／23:30／08:15，或 retry）、基準日＝執行當日（台北）、執行時間在該排定時刻後 2 小時內（台北當日內），
              查詢區間固定為 −30 日、+10 營業日；拒絕過去基準日、--start/--end、manual（D-081 T-2）。
              上限以「時段」計（D-082 ②）：每站每個排定時段（台北日＋18:30／23:30／08:15）只能執行一次，重複執行拒絕、不發請求；
              每時段＝首次 1 次＋只對證交所 307 最多 3 次重試（retry，與上次請求間隔 ≥ 10 分鐘），須在排定時刻後 2 小時內且同一台北日；
              成功即結束該時段；所有請求（含成功、失敗）都計入該時段 4 次上限。23:30 時段因同日限制最多重試 2 次，其餘由次日 08:15 收取。
              每日請求上限＝當日時段數 × 4。硬擋：該站當日停止。全部在次一台北查詢日自動恢復，跨日不累計、不永久停止。
  prefreeze ＝定版前核對（固定目錄 agents/c4d/verify_official/；PREREG 7.1(i)、D-077 ④、D-081）：
              只在三個窗內請求（UTC）：W1 2027-01-04T02:00～01-29T16:00、W2 02-01T02:00～02-28T16:00、W3 03-01T02:00～03-31T16:00；
              窗外（含 2027-01-01 前、各窗起始時刻前、W3 之後）一律拒絕。每窗每站最多 4 次請求（首次＋3 次重試），相鄰請求間隔 ≥ 24 小時；
              硬擋 → 該站本窗停止並記「回報總監」。窗切換自動歸零，不需人手。只用 --slot manual。
  其他目錄（測試、試跑）須先以 --init-mode 寫入 MODE（只可寫一次；固定目錄不可用）。兩種模式都沒有任何繞過參數；
  狀態目錄固定為 <out>/.state，不可另指。

查詢區間：起＝基準日 − lookback 個日曆日（預設 30）；終＝基準日之後第 N 個營業日（預設 10；D-077 ⑦）。
  營業日＝週一～週五扣除證交所休市日（raw/official/twse_holiday 的 holidaySchedule JSON；缺年份時退回只扣週末並記錄）。
  排定時段（--slot；寫入 runs.jsonl 供 MON 核對漏跑）：18:30（每交易日）、23:30（週五與連假前，--extra）、08:15（每交易日開盤前）、
  retry（forward：當日最近一次請求是證交所 307 才發請求，否則不發）；manual 只限 prefreeze。

輸出（--out 目錄；全部 append-only，既有檔不覆寫）：
  snapshots/<UTC 時戳>_<market>.csv  每次每市場一檔，只有名單欄位：
      market,code,name,announce_date,start_date,end_date,cumulative,reason,measure,content,first_seen_utc,received_utc
      （measure／content＝官方「處置措施」「處置內容」原文，取得到才填；價格、本益比、編號、備註等欄位解析時即丟棄，不落檔、不顯示）
  snapshots/<同名>.csv.sha256 與 SHA256SUMS（追加）；原始回應不落檔，只記 sha256。
  first_seen.csv  鍵 (market,code,announce_date,start_date,end_date) 第一次收到的 UTC 時間；快照寫成功後才追加新鍵。
  runs.jsonl      每次每市場一行（模式、時段、URL、HTTP 碼、原始回應 sha256、時間、間隔、結果）。
  unfetched.jsonl 「未取得」紀錄（被擋、冷卻、達上限、網路錯誤、回應不符、解析錯誤）。
  vanished.jsonl  前次快照有、本次查詢區間應涵蓋卻消失的鍵（撤銷／更正偵測，供事件帳揭露）。
狀態（<out>/.state）：.last_request（請求間隔）、.fetch.lock、.write.lock、.slot.lock、attempts.json（每站每次請求結果與時段鍵）、slot_runs.json（已執行的排定時段）。

結束碼：0 全部取得（或 retry 時段無需重試）；1 解析或程式錯誤；2 其他未取得；3 被擋／間隔未滿／達上限／窗外。多種並存取最大。
  不符排定條件（forward）或模式規則的執行：程式直接拒絕（SystemExit，未發請求、不寫 runs）。
間隔：相鄰請求開始時間 ≥ 3.2 秒（跨程序檔案鎖）。不跟重導。被擋（403、429、證交所 307、200 挑戰頁）→ 本站本次停止、本次執行內不重試。

用法：
  python3 -I -B c4d_disp_fetch.py --out agents/c4d/disp_pipeline --slot 18:30
  python3 -I -B c4d_disp_fetch.py --out agents/c4d/verify_official --slot manual --start 2026-12-01 --end 2027-01-15
  python3 -I -B c4d_disp_fetch.py --out DIR --register-block www.twse.com.tw 2026-12-09T04:47:41Z "307（GOV_DATA_PREREQ 4.1）"
      （把程式外已發生的被擋事件記入狀態，使該模式的間隔與次數照算；不發請求）
"""
from __future__ import annotations
import argparse, contextlib, csv, datetime as dt, glob, hashlib, io, json, os, re, subprocess, sys, tempfile, time, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
C4D = os.path.dirname(HERE)                                            # agents/c4d
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))          # research/tw_stock_selection
HOLIDAY_DIR = os.path.join(ROOT, 'raw', 'official', 'twse_holiday')
PIPELINE_DIR = os.path.join(C4D, 'disp_pipeline')
OFFICIAL_DIR = os.path.join(C4D, 'verify_official')
CANON_MODE = {os.path.realpath(PIPELINE_DIR): 'forward', os.path.realpath(OFFICIAL_DIR): 'prefreeze'}
MODES = ('forward', 'prefreeze')
SLOTS = ('18:30', '23:30', '08:15', 'retry', 'manual')
SCHED = {'18:30': dt.time(18, 30), '23:30': dt.time(23, 30), '08:15': dt.time(8, 15)}
FW_SLOTS = ('18:30', '23:30', '08:15', 'retry')
FW_LATE_H = 2                      # 排定時刻後 2 小時內（D-081 T-2）
FW_LOOKBACK, FW_AHEAD = 30, 10     # 15.2 凍結
UA = 'c4d-disp-fetch/1.1 (research data pipeline; curl)'
GAP = 3.2
TPE = dt.timezone(dt.timedelta(hours=8))
# prefreeze（D-077 ④、7.1）
PF_GAP_H = 24
PF_MAX_REQ = 4                     # 每窗每站：首次＋最多 3 次重試（D-081 C-1）
_U = lambda *a: dt.datetime(*a, tzinfo=dt.timezone.utc)
PF_WINDOWS = [('W1', _U(2027, 1, 4, 2), _U(2027, 1, 29, 16)), ('W2', _U(2027, 2, 1, 2), _U(2027, 2, 28, 16)),
              ('W3', _U(2027, 3, 1, 2), _U(2027, 3, 31, 16))]
# forward（D-078 M2、D-079 B-1）
FW_SLOT_MAX_REQ = 4                # 每時段：首次 1 次＋證交所 307 最多 3 次重試，含成功全部計入（D-082 ②）
FW_RETRY_GAP_MIN = 10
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



def parse_ts(s):
    return dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))


def tpe_date(t):
    return t.astimezone(TPE).date()


def pf_window(t):
    """UTC 時刻 → 所在窗名；窗外回 None。"""
    for name, a, b in PF_WINDOWS:
        if a <= t < b:
            return name
    return None


def slot_of(slot, t):
    """請求所屬的排定時段鍵（台北日期|時段）；retry 歸到其排定時刻後 2 小時內的那個時段；找不到回 None。"""
    today = tpe_date(t); lt = t.astimezone(TPE)
    for n in ([slot] if slot in SCHED else list(SCHED)):
        st = dt.datetime.combine(today, SCHED[n], TPE)
        if st <= lt < st + dt.timedelta(hours=FW_LATE_H):
            return f'{today.isoformat()}|{n}'
    return None


def forward_schedule_check(slot, asof, range_kind, t):
    """前推排定條件（D-081 T-2）：回 None（合格）或原因。t＝請求時刻（UTC）。核對工具以同一函式篩管道側快照。"""
    if slot not in FW_SLOTS:
        return f'時段 {slot!r} 不是排定時段（18:30／23:30／08:15／retry）'
    if range_kind != 'asof':
        return '查詢區間不是基準日區間'
    today = tpe_date(t)
    if str(asof) != today.isoformat():
        return f'基準日 {asof} 不是執行當日（台北 {today}）'
    lt = t.astimezone(TPE)
    names = [slot] if slot in SCHED else list(SCHED)
    for n in names:
        st = dt.datetime.combine(today, SCHED[n], TPE)
        if st <= lt < st + dt.timedelta(hours=FW_LATE_H):
            return None
    return f'執行時間 {lt:%H:%M}（台北）不在排定時刻後 {FW_LATE_H} 小時內'


def resolve_mode(out, init_mode=None):
    """MODE 檔決定模式；固定目錄的模式寫死；其他目錄只能以 --init-mode 寫一次。"""
    real = os.path.realpath(out)
    p = os.path.join(out, 'MODE')
    cur = None
    if os.path.exists(p):
        with open(p, encoding='utf-8') as fh:
            cur = fh.read().strip()
        if cur not in MODES:
            raise SystemExit(f'拒絕：{p} 內容不是 {MODES}')
    if real in CANON_MODE:
        if init_mode:
            raise SystemExit('拒絕：固定目錄的模式寫死，不可 --init-mode')
        want = CANON_MODE[real]
        if cur and cur != want:
            raise SystemExit(f'拒絕：{p} 為 {cur}，固定目錄須為 {want}')
        if not cur:
            os.makedirs(out, exist_ok=True)
            with open(p, 'x', encoding='utf-8') as fh:
                fh.write(want + '\n')
        return want
    if init_mode:
        if cur:
            raise SystemExit(f'拒絕：{p} 已是 {cur}，模式一經寫入不可改')
        if init_mode not in MODES:
            raise SystemExit(f'未知模式 {init_mode}')
        os.makedirs(out, exist_ok=True)
        with open(p, 'x', encoding='utf-8') as fh:
            fh.write(init_mode + '\n')
        return init_mode
    if not cur:
        raise SystemExit(f'拒絕：{out} 沒有 MODE 檔；非固定目錄須先 --init-mode forward|prefreeze')
    return cur


class Runner:
    def __init__(self, out, mode=None, transport=curl_transport, clock=time.time, sleep=time.sleep):
        self.out = out
        self.mode = resolve_mode(out) if mode is None else mode
        if self.mode not in MODES:
            raise SystemExit(f'未知模式 {self.mode}')
        self.state = os.path.join(out, '.state')
        self.transport, self.clock, self.sleep = transport, clock, sleep
        os.makedirs(os.path.join(out, 'snapshots'), exist_ok=True)
        os.makedirs(self.state, exist_ok=True)
        self.n_requests = 0

    def now(self):
        return dt.datetime.fromtimestamp(self.clock(), dt.timezone.utc)

    # ---- 狀態檔
    def _p(self, *a):
        return os.path.join(*a)

    def attempts(self):
        try:
            with open(self._p(self.state, 'attempts.json'), encoding='utf-8') as fh:
                return json.load(fh)
        except FileNotFoundError:
            return {}

    def add_attempt(self, host, rec):
        a = self.attempts(); a.setdefault(host, []).append(rec)
        tmp = self._p(self.state, 'attempts.json.tmp')
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(a, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self._p(self.state, 'attempts.json'))

    def register_block(self, host, ts, why):
        parse_ts(ts)
        res = 'blocked' if '307' in why else 'hard_blocked'
        self.add_attempt(host, dict(ts=ts, result=res, why=why, source='register-block（程式外事件）', mode=self.mode))

    def gate(self, host, now, slot):
        """回 (None 可請求 | 'skip' 無需請求 | 原因字串)。"""
        att = self.attempts().get(host, [])
        if self.mode == 'forward':
            today = tpe_date(now)
            at = [x for x in att if tpe_date(parse_ts(x['ts'])) == today]
            if any(x['result'] == 'hard_blocked' for x in at):
                return (f'forward_hard_stop：台北查詢日 {today} 已遇 403／429／挑戰頁（D-081 T-1），該站當日不再請求；'
                        '下一個排定查詢日自動恢復')
            key = slot_of(slot, now)
            sa = [x for x in att if x.get('slot_key') == key]
            if slot == 'retry':
                if not sa or sa[-1]['result'] != 'blocked':
                    return 'skip'                   # 本時段未執行、已成功、或最近一次不是證交所 307
                if len(sa) >= FW_SLOT_MAX_REQ:
                    return (f'forward_slot_limit：時段 {key} 已請求 {len(sa)} 次（首次＋3 次重試，D-082 ②），'
                            '本時段結束；由下一個排定時段收取')
                last = parse_ts(sa[-1]['ts'])
                if (now - last).total_seconds() < FW_RETRY_GAP_MIN * 60:
                    return f'forward_gap：距本時段上次請求 {iso(last)} 未滿 {FW_RETRY_GAP_MIN} 分鐘，不發請求'
            return None
        # prefreeze
        if slot != 'manual':
            return 'prefreeze 模式只用 manual 時段'
        win = pf_window(now)
        if win is None:
            if now >= PF_WINDOWS[-1][2]:
                return ('prefreeze_after_w3：窗 3 已結束（上市 → 縮為只做上櫃；上櫃 → 無法定版，D-078 M2、D-080 ②），不再請求')
            return 'prefreeze_outside_window：不在 7.1(i) 三窗內（含 2027-01-01 前與各窗起始時刻前），不發請求'
        wa = [x for x in att if pf_window(parse_ts(x['ts'])) == win]
        if any(x['result'] == 'hard_blocked' for x in wa):
            return f'prefreeze_hard_stop：窗 {win} 已遇 403／429／挑戰頁（D-081 T-1），本窗停止，須回報總監'
        if len(wa) >= PF_MAX_REQ:
            return (f'prefreeze_window_limit：窗 {win} 已請求 {len(wa)} 次（首次＋3 次重試，D-077 ④、D-081 C-1），'
                    '本窗不再請求；下一窗自動恢復（7.1）')
        if wa:
            last = max(parse_ts(x['ts']) for x in wa)
            if (now - last).total_seconds() < PF_GAP_H * 3600:
                return f'prefreeze_gap：本窗上次請求 {iso(last)} 未滿 {PF_GAP_H} 小時，不發請求'
        return None

    def slot_runs(self):
        try:
            with open(self._p(self.state, 'slot_runs.json'), encoding='utf-8') as fh:
                return json.load(fh)
        except FileNotFoundError:
            return {}

    def mark_slot_run(self, k, ts):
        d = self.slot_runs(); d[k] = ts
        tmp = self._p(self.state, 'slot_runs.json.tmp')
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(d, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self._p(self.state, 'slot_runs.json'))

    def append(self, name, obj):
        with open(self._p(self.out, name), 'a', encoding='utf-8') as f:
            f.write(json.dumps(obj, ensure_ascii=False) + '\n')

    def unfetched(self, rec):
        self.append('runs.jsonl', rec); self.append('unfetched.jsonl', rec)

    @contextlib.contextmanager
    def lock(self, name):
        import fcntl
        with open(self._p(self.state, name), 'a') as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lk, fcntl.LOCK_UN)

    @contextlib.contextmanager
    def slot_lock(self):
        with self.lock('.fetch.lock'):
            try:
                with open(self._p(self.state, '.last_request')) as fh:
                    last = float(fh.read())
            except (FileNotFoundError, ValueError):
                last = 0.0
            d = GAP - (self.clock() - last)
            if d > 0:
                self.sleep(d)
            start = self.clock()
            with open(self._p(self.state, '.last_request'), 'w') as f:
                f.write('%.6f' % start)
            yield dict(start=start, gap_prev=(round(start - last, 3) if last else None), slept=round(max(d, 0), 3))

    # ---- 一個市場
    def fetch_market(self, market, s, e, run_meta, slot='manual'):
        host, tmpl, fmt = ENDPOINTS[market]
        url = tmpl.format(s=s.strftime(fmt), e=e.strftime(fmt))
        u = urllib.parse.urlsplit(url)
        if u.scheme != 'https' or u.hostname not in ALLOWED_HOSTS:
            raise SystemExit(f'拒絕：主機不在白名單 {u.hostname}')
        base = dict(run_meta, mode=self.mode, slot=slot, market=market, url=url)
        now = self.now()
        skey = None
        if self.mode == 'forward':
            bad = forward_schedule_check(slot, run_meta.get('asof'), run_meta.get('range_kind'), now)
            if bad:
                raise SystemExit(f'拒絕（forward 排定條件，D-081 T-2）：{bad}')
            skey = slot_of(slot, now)
            base['slot_key'] = skey
            if slot in SCHED:
                with self.lock('.slot.lock'):
                    done = self.slot_runs()
                    if f'{host}|{skey}' in done:
                        self.append('runs.jsonl', dict(base, ts=iso(now), result='拒絕', status='refused_duplicate', requested=False,
                                                        reason=f'時段 {skey} 本站已執行過，同一時段只能執行一次（D-082 ②），不發請求'))
                        return 3, None
                    self.mark_slot_run(f'{host}|{skey}', iso(now))
        why = self.gate(host, now, slot)
        if why == 'skip':
            self.append('runs.jsonl', dict(base, ts=iso(now), result='無需重試', status='skip', requested=False,
                                            reason='retry：本時段未執行、已成功，或最近一次不是證交所 307'))
            return 0, None
        if why:
            self.unfetched(dict(base, ts=iso(now), result='未取得', status='blocked', reason=why, requested=False))
            return 3, None
        with self.slot_lock() as info:
            r = self.transport(url)
            self.n_requests += 1
        recv = self.now()
        body = r['body'] or b''
        sha = hashlib.sha256(body).hexdigest()
        head = body[:8000]
        challenge = (b'cf-chl' in head.lower() or b'captcha' in head.lower() or b'just a moment' in head.lower()
                     or '安全性考量'.encode() in head or b'access denied' in head.lower() or b'request rejected' in head.lower())
        rec = dict(base, start_utc=iso(dt.datetime.fromtimestamp(info['start'], dt.timezone.utc)), received_utc=iso(recv),
                   gap_prev_start_s=info['gap_prev'], http=r['code'], ctype=r['ctype'], location=r.get('location', ''), bytes=len(body),
                   raw_sha256=sha, curl_rc=r['rc'], requested=True)
        att = dict(ts=iso(recv), mode=self.mode, slot=slot, slot_key=skey, http=r['code'])
        hard = r['code'] in ('403', '429') or (r['code'] == '200' and challenge)
        soft = market == 'twse' and r['code'] == '307'
        if hard or soft:
            why = f'HTTP {r["code"]}' + ('（挑戰頁）' if challenge else '')
            self.add_attempt(host, dict(att, result='hard_blocked' if hard else 'blocked', why=why))
            tail = ('硬擋：' + ('該站當日不再請求' if self.mode == 'forward' else '該站本窗停止，須回報總監') if hard
                    else '證交所 307：依模式的重試規則另行重試')
            rec.update(result='未取得', status='hard_blocked' if hard else 'blocked',
                       reason=f'{why}：本站本次停止，本次執行內不重試、不繞過；{tail}')
            self.unfetched(rec)
            return 3, None
        if r['code'] != '200' or r['rc'] != 0 or not body:
            self.add_attempt(host, dict(att, result='fail'))
            rec.update(result='未取得', status='fail', reason=f'HTTP {r["code"]} curl_rc {r["rc"]} {r.get("err", "")[:120]}')
            self.unfetched(rec)
            return 2, None
        try:
            payload = json.loads(body.decode('utf-8'))
        except Exception as ex:
            self.add_attempt(host, dict(att, result='fail'))
            rec.update(result='未取得', status='fail', reason=f'JSON 解析失敗 {type(ex).__name__}')
            self.unfetched(rec)
            return 2, None
        _f, _r, echo = table_of(payload) if isinstance(payload, dict) else (None, None, [])
        ok, echo_s = echo_ok(echo, s)
        rec['echo'] = echo_s
        if not ok:
            self.add_attempt(host, dict(att, result='fail'))
            rec.update(result='未取得', status='fail', reason='回應自報日期與查詢起日不符（日期格式錯誤時官方會回今天），整發丟棄')
            self.unfetched(rec)
            return 2, None
        try:
            rows = parse_payload(market, payload)
        except ParseError as ex:
            self.add_attempt(host, dict(att, result='fail'))
            rec.update(result='未取得', status='parse_error', reason=f'解析錯誤：{str(ex)[:300]}')
            self.unfetched(rec)
            return 1, None
        del payload, body                               # 原始回應（含價格欄）不保留
        self.add_attempt(host, dict(att, result='ok'))
        with self.lock('.write.lock'):
            prev = self.last_ok_snapshot(market)
            snap = self.write_snapshot(market, rows, recv)
        rec.update(result='取得', status='ok', n_rows=len(rows), snapshot=os.path.relpath(snap[0], self.out), snapshot_sha256=snap[1],
                   n_new_keys=snap[2])
        self.append('runs.jsonl', rec)
        if prev:
            self.check_vanished(market, prev, rows, s, e, rec)
        return 0, rows

    def last_ok_snapshot(self, market):
        p = self._p(self.out, 'runs.jsonl')
        if not os.path.exists(p):
            return None
        last = None
        with open(p, encoding='utf-8') as fh:
            for line in fh:
                r = json.loads(line)
                if r.get('market') == market and r.get('status') == 'ok':
                    last = r['snapshot']
        return last

    def check_vanished(self, market, prev_rel, rows, s, e, rec):
        with open(self._p(self.out, prev_rel), encoding='utf-8') as fh:
            prev = list(csv.DictReader(fh))
        cur = {tuple(r[c] for c in KEY_COLS) for r in rows}
        s_, e_ = s.isoformat(), e.isoformat()
        for r in prev:
            k = tuple(r[c] for c in KEY_COLS)
            if k not in cur and r['end_date'] >= s_ and r['start_date'] <= e_:
                self.append('vanished.jsonl', dict(market=market, key=dict(zip(KEY_COLS, k)), first_seen_utc=r['first_seen_utc'],
                                                   prev_snapshot=prev_rel, snapshot=rec['snapshot'], detected_utc=rec['received_utc'],
                                                   query_start=s_, query_end=e_, note='前次快照有、本次查詢區間應涵蓋卻消失（撤銷或更正）'))

    def write_snapshot(self, market, rows, recv):
        """先寫快照（存在即拒絕），成功後才追加 first_seen 新鍵（MON B-S4）。"""
        fs_path = self._p(self.out, 'first_seen.csv')
        seen = {}
        if os.path.exists(fs_path):
            with open(fs_path, encoding='utf-8') as fh:
                for r in csv.DictReader(fh):
                    seen.setdefault(tuple(r[k] for k in KEY_COLS), r['first_seen_utc'])
        ts = iso(recv)
        new = []
        for r in rows:
            k = tuple(r[c] for c in KEY_COLS)
            if k not in seen and k not in new:
                new.append(k)
        fs_of = lambda k: seen.get(k, ts)
        stamp = recv.strftime('%Y%m%dT%H%M%S') + f'{recv.microsecond // 1000:03d}Z'
        path = self._p(self.out, 'snapshots', f'{stamp}_{market}.csv')
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=OUT_COLS, lineterminator='\n')
        w.writeheader()
        for r in sorted(rows, key=lambda r: (r['announce_date'], r['code'], r['start_date'], r['end_date'])):
            w.writerow(dict(r, first_seen_utc=fs_of(tuple(r[c] for c in KEY_COLS)), received_utc=ts))
        data = buf.getvalue().encode('utf-8')
        try:
            with open(path, 'xb') as f:
                f.write(data)
        except FileExistsError:
            raise SystemExit(f'拒絕覆寫既有快照 {path}（first_seen 未變動）')
        sha = hashlib.sha256(data).hexdigest()
        with open(path + '.sha256', 'x', encoding='utf-8') as f:
            f.write(f'{sha}  {os.path.basename(path)}\n')
        with open(self._p(self.out, 'SHA256SUMS'), 'a', encoding='utf-8') as f:
            f.write(f'{sha}  snapshots/{os.path.basename(path)}\n')
        if new:
            hdr = not os.path.exists(fs_path)
            with open(fs_path, 'a', encoding='utf-8', newline='') as f:
                cw = csv.writer(f)
                if hdr:
                    cw.writerow(KEY_COLS + ['first_seen_utc'])
                for k in new:
                    cw.writerow(list(k) + [ts])
        return path, sha, len(new)


def query_range(asof, lookback, ahead, hol):
    return asof - dt.timedelta(days=lookback), add_bd(asof, ahead, hol)


def main(argv=None, transport=curl_transport, clock=time.time, sleep=time.sleep):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', required=True)
    ap.add_argument('--init-mode', choices=MODES, help='非固定目錄第一次使用時寫入 MODE（只可一次）')
    ap.add_argument('--slot', choices=SLOTS)
    ap.add_argument('--asof', help='基準日（台北日期）；預設今天')
    ap.add_argument('--markets', default='twse,tpex')
    ap.add_argument('--lookback-days', type=int, default=30)
    ap.add_argument('--ahead-bd', type=int, default=10)
    ap.add_argument('--start'); ap.add_argument('--end')
    ap.add_argument('--extra', action='store_true', help='週五／連假前加查（23:30 時段）')
    ap.add_argument('--holiday-dir', default=HOLIDAY_DIR)
    ap.add_argument('--register-block', nargs=3, metavar=('HOST', 'TS_UTC', 'WHY'))
    a = ap.parse_args(argv)
    mode = resolve_mode(a.out, a.init_mode)
    R = Runner(a.out, mode, transport=transport, clock=clock, sleep=sleep)
    if a.register_block:
        host, ts, why = a.register_block
        if host not in ALLOWED_HOSTS:
            raise SystemExit('拒絕：主機不在白名單')
        R.register_block(host, ts, why)
        print('已記錄被擋事件', host, ts, why, '模式', mode)
        return 0
    if not a.slot:
        raise SystemExit('須指定 --slot')
    asof = dt.date.fromisoformat(a.asof) if a.asof else R.now().astimezone(TPE).date()
    if mode == 'forward':
        if a.slot not in FW_SLOTS:
            raise SystemExit(f'拒絕：forward 只接受排定時段 {FW_SLOTS}（D-081 T-2）')
        if asof != R.now().astimezone(TPE).date():
            raise SystemExit('拒絕：forward 基準日須為執行當日（台北），不得用過去或未來基準日（D-081 T-2）')
        if (a.lookback_days, a.ahead_bd) != (FW_LOOKBACK, FW_AHEAD):
            raise SystemExit('拒絕：forward 查詢區間固定為 −30 日、+10 營業日（15.2）')
    elif a.slot != 'manual':
        raise SystemExit('拒絕：prefreeze 只用 --slot manual')
    hol, missing = load_holidays([asof.year, asof.year + 1], a.holiday_dir)
    if a.start or a.end:
        if mode == 'forward':
            raise SystemExit('拒絕：forward（前推管道）不得用 --start/--end；整月核對須在 prefreeze 的 verify_official 目錄執行（D-079 B-3）')
        if not (a.start and a.end):
            raise SystemExit('--start 與 --end 須同時給')
        s, e = dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end)
    else:
        s, e = query_range(asof, a.lookback_days, a.ahead_bd, hol)
    run_meta = dict(run_id=iso(R.now()), asof=asof.isoformat(), query_start=s.isoformat(), query_end=e.isoformat(),
                    range_kind='explicit' if a.start else 'asof', extra=a.extra, needs_extra=needs_extra(asof, hol),
                    holiday_years_missing=missing, pid=os.getpid())
    rcs, summary = [], []
    for m in [x.strip() for x in a.markets.split(',') if x.strip()]:
        if m not in ENDPOINTS:
            raise SystemExit(f'未知市場 {m}')
        rc, rows = R.fetch_market(m, s, e, run_meta, slot=a.slot)
        rcs.append(rc)
        summary.append(f'{m}：' + (f'取得 {len(rows)} 筆' if (rc == 0 and rows is not None) else
                                   {0: '無需重試', 1: '解析錯誤（未落檔）', 2: '未取得', 3: '未取得（被擋／間隔未滿／達上限／窗外）'}[rc]))
    rc = 3 if 3 in rcs else (1 if 1 in rcs else (2 if 2 in rcs else 0))
    print(f'模式 {mode}；時段 {a.slot}；查詢 {s}～{e}（基準日 {asof}；加查 {a.extra}；應加查 {run_meta["needs_extra"]}；'
          f'缺休市表年份 {missing or "無"}）；實際請求 {R.n_requests} 次；' + '；'.join(summary) + f'；結束碼 {rc}')
    return rc


if __name__ == '__main__':
    sys.exit(main())
