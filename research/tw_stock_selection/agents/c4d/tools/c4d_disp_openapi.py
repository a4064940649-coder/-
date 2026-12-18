#!/usr/bin/env python3
"""C4-D 前推處置名單快照：官方開放資料 API（資料組；PREREG v2.2 草稿 14.1(1)(6)；D-170、D-171、D-175；規格 OPENAPI_TOOL_SPEC.txt）。

**草稿：MON-C4D-B4 稽核通過前不作為正式程序（D-155 ⑦、D-170 ④）。**

來源（白名單寫死；不接受 URL 參數；兩端點皆無查詢區間、只回「目前公布中」名單）：
  twse  https://openapi.twse.com.tw/v1/announcement/punish
  tpex  https://www.tpex.org.tw/openapi/v1/tpex_disposal_information
  notice、notetrans、TWT53U 不在本工具（不屬 C4-D 判定輸入；OPENAPI_TOOL_SPEC 第二節）。

模式：只有 forward_openapi（固定目錄 agents/c4d/disp_openapi_pipeline/ 寫死；其他目錄須 --init-mode forward_openapi，只可寫一次）。
時段：--slot 18:30／21:30／08:15；基準日＝執行當日（台北）；執行須在排定時刻後 2 小時內且同一台北日；沒有 retry、manual、--asof、--start/--end。
  非交易日 → 結束碼 0、不寫 runs；缺當年休市表 → 結束碼 2、不推定、不寫 runs；時段窗外 → SystemExit（0 請求、不寫 runs）。
  每時段每站一次（重複 → refused_duplicate、0 請求）；當日硬擋後該站不再請求（blocked）；每站每日實際請求上限 3。
請求：curl -s --proto =https、不跟重導、--max-time 120（官方 API 逾時上限，D-176 ③(b)）、中性 UA、Accept: application/json、-D 存標頭（只記 Date、Last-Modified、ETag、
  Content-Type、Content-Length）；相鄰請求開始時間 ≥ 3.2 秒（.state/.fetch.lock＋.last_request，沿用 c4d_disp_fetch）；順序 twse → tpex。
判定（依序）：403／429／任何 3xx（含 307；API 模式一律即停、不重試，D-176 ③(a)；PREREG 7.1(i) 的 307 重試只屬舊網頁端）／2xx 挑戰頁／2xx text/html → hard_blocked（該站當日停止；次一交易日恢復；連續 2 交易日 → 印「通知資料組與 MON」）；
  curl 錯誤（含 rc 28）／5xx／其他非 200／空本文 → fail（不重試）；200 但非 JSON 陣列、列非物件、必要鍵缺、日期解析失敗 → parse_error
  （原始回應仍落檔 raw/，不產生快照、不更新 first_seen）；其餘 → ok。
輸出（--out；全部只追加，既有檔不覆寫）：
  raw/<UTC 毫秒時戳>Z_<market>.json.gz（gzip mtime=0）＋ .sha256（未壓縮本文與 gz 各一行）
  snapshots/<同時戳>_<market>.csv（恰為 c4d_disp_fetch.OUT_COLS 12 欄）＋ .sha256、SHA256SUMS 追加
  snapshots/<同時戳>_<market>.extra.csv（＋.sha256；不進封存）：market,code,announce_date,start_date,end_date,reason_full,n_bd_text,
      supervisory_hit,xcheck,name_full,source
  first_seen.csv、runs.jsonl、unfetched.jsonl、vanished.jsonl、api_lag.jsonl、unchanged.jsonl、coverage.csv
  內容未變（2026-12-18 晚追加）：ok 回應本文 sha 與該市場前一份 ok 相同 → runs 記 same_as_prev＝true 並追加 unchanged.jsonl（含前後兩份所屬 PIT 窗）；
    照常寫快照、照常算 ok——**內容相同不是漏窗，不記 fail、不記 pit_gap**；coverage.csv 另記 same_as_prev_window（該窗最後一份 ok 與前一交易日窗最後一份 ok 本文相同＝1）。
    背景：上市 API 收盤後更新時點資料不足（2026-12-18 台北 20:19、23:51 兩份上市 punish 本文相同），由此欄累積判斷。
狀態（<out>/.state）：.fetch.lock、.last_request、.write.lock、.slot.lock（不進版控）；attempts.json、slot_runs.json（進版控）。
結束碼：0 兩站皆 ok（或非交易日）；1 parse_error／程式錯誤；2 fail（或缺休市表）；3 hard_blocked／blocked／refused_duplicate；多種並存取最大。

用法：
  python3 -I -B agents/c4d/tools/c4d_disp_openapi.py --out agents/c4d/disp_openapi_pipeline --slot 18:30
  python3 -I -B agents/c4d/tools/c4d_disp_openapi.py --out DIR --init-mode forward_openapi          （試跑目錄初始化，不發請求）
  python3 -I -B agents/c4d/tools/c4d_disp_openapi.py --offline-parse agents/c4d/disp_openapi/raw/20261218T121922Z_twse_punish.json
      （離線：只解析既有存檔、印摘要（不印名單內容）；--dump-dir 另寫解析結果 CSV 至非固定目錄；不發任何請求）
"""
from __future__ import annotations
import argparse, csv, datetime as dt, gzip, hashlib, io, json, os, re, subprocess, sys, tempfile, time, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c4d_disp_fetch as F  # noqa: E402  （沿用：營業日、鎖、時段紀錄、快照寫入、first_seen）

C4D = F.C4D
HOLIDAY_DIR = F.HOLIDAY_DIR
PIPELINE_DIR = os.path.join(C4D, 'disp_openapi_pipeline')
MODE = 'forward_openapi'
MODES = (MODE,)
CANON_MODE = {os.path.realpath(PIPELINE_DIR): MODE}
SLOTS = ('18:30', '21:30', '08:15')
SCHED = {'18:30': dt.time(18, 30), '21:30': dt.time(21, 30), '08:15': dt.time(8, 15)}
LATE_H = 2
DAILY_MAX_REQ = 3
PIT_END = dt.time(9, 0)
UA = 'c4d-disp-openapi/1.0 (research data pipeline; curl)'
MAX_TIME_S = 120                   # 官方 API 單次逾時上限（D-176 ③(b)；原草稿 60）
TPE = F.TPE
OUT_COLS, KEY_COLS = F.OUT_COLS, F.KEY_COLS
ParseError = F.ParseError
ENDPOINTS = {
    'twse': ('openapi.twse.com.tw', 'https://openapi.twse.com.tw/v1/announcement/punish'),
    'tpex': ('www.tpex.org.tw', 'https://www.tpex.org.tw/openapi/v1/tpex_disposal_information'),
}
MARKET_ORDER = ('twse', 'tpex')
ALLOWED_HOSTS = {v[0] for v in ENDPOINTS.values()}
REQUIRED = {'twse': ('Date', 'Code', 'Name', 'DispositionPeriod'),
            'tpex': ('Date', 'SecuritiesCompanyCode', 'CompanyName', 'DispositionPeriod')}
KNOWN = {'twse': {'Number', 'Date', 'Code', 'Name', 'NumberOfAnnouncement', 'ReasonsOfDisposition', 'DispositionPeriod',
                  'DispositionMeasures', 'Detail', 'LinkInformation'},
         'tpex': {'Date', 'SecuritiesCompanyCode', 'CompanyName', 'DispositionPeriod', 'DispositionReasons', 'DisposalCondition'}}
EXTRA_COLS = ['market', 'code', 'announce_date', 'start_date', 'end_date', 'reason_full', 'n_bd_text', 'supervisory_hit', 'xcheck',
              'name_full', 'source']
COVERAGE_COLS = ['market', 'tpe_date', 'slot_1830', 'slot_2130', 'slot_0815_next', 'pit_ok', 'n_ok_slots', 'last_ok_received_utc',
                 'gap_type', 'obs_gap_run', 'api_lag', 'same_as_prev_window', 'computed_utc']
RUN_FIELDS = ['run_id', 'tool', 'tool_sha256', 'mode', 'slot', 'slot_key', 'asof', 'is_trading_day', 'market', 'host', 'url', 'requested',
              'start_utc', 'received_utc', 'gap_prev_start_s', 'slept_s', 'http', 'ctype', 'hdr_date', 'hdr_last_modified', 'hdr_etag',
              'hdr_content_length', 'curl_rc', 'bytes', 'raw_sha256', 'raw_path', 'status', 'result', 'reason', 'n_rows', 'n_new_keys',
              'n_vanished', 'max_announce_date', 'unknown_keys', 'n_xcheck_mismatch', 'snapshot', 'snapshot_sha256',
              'holiday_years_missing', 'n_dup_rows', 'n_api_lag', 'same_as_prev', 'prev_raw_sha256', 'pid']
HDR_KEEP = ('date', 'last-modified', 'etag', 'content-type', 'content-length')
CHALLENGE = (b'cf-chl', b'captcha', b'just a moment', '安全性考量'.encode(), b'access denied', b'request rejected')
SUPERVISORY = '監視業務督導會報'
CN_DIG = {'〇': 0, '零': 0, '一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
CN_CHARS = '〇零一二三四五六七八九十百'
FW_DIG = str.maketrans('０１２３４５６７８９', '0123456789')


def tool_sha256():
    with open(os.path.abspath(__file__), 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


iso, parse_ts, tpe_date = F.iso, F.parse_ts, F.tpe_date


# ------------------------------------------------------------------ 日期（OPENAPI_FIELD_MAP 3.1、3.2）
def roc_compact(s):
    """民國緊湊 6～7 位數 "1151217" → "2026-12-17"；不合格 → ParseError。"""
    s = str(s if s is not None else '').strip()
    if not re.fullmatch(r'\d{6,7}', s):
        raise ParseError(f'民國緊湊日期格式不符：{s!r}')
    try:
        return dt.date(int(s[:-4]) + 1911, int(s[-4:-2]), int(s[-2:])).isoformat()
    except ValueError:
        raise ParseError(f'民國緊湊日期不存在：{s!r}')


def roc_slash(s):
    v = F.roc_to_iso(s)
    if not v:
        raise ParseError(f'民國斜線日期無法解析：{s!r}')
    return v


def roc_ymd(s):
    """「115年12月21日」→ ISO；不合格回 ''（只用於交叉核對）。"""
    m = re.fullmatch(r'\s*(\d{2,3})年(\d{1,2})月(\d{1,2})日\s*', str(s or ''))
    if not m:
        return ''
    try:
        return dt.date(int(m.group(1)) + 1911, int(m.group(2)), int(m.group(3))).isoformat()
    except ValueError:
        return ''


def cn_num(s):
    """中文數字 → int（十前無數字視為 1；一百十五＝115、二十四＝24、一百零五＝105；無單位時逐位：一一五＝115）。阿拉伯／全形數字亦可。"""
    s = str(s or '').strip().translate(FW_DIG)
    if re.fullmatch(r'\d+', s):
        return int(s)
    if not s or any(ch not in CN_CHARS for ch in s):
        raise ValueError(f'不是中文數字：{s!r}')
    if '十' not in s and '百' not in s:
        return int(''.join(str(CN_DIG[ch]) for ch in s))
    total, cur = 0, 0
    for ch in s:
        if ch in CN_DIG:
            cur = CN_DIG[ch]
        elif ch == '十':
            total += (cur or 1) * 10; cur = 0
        elif ch == '百':
            total += (cur or 1) * 100; cur = 0
    return total + cur


def split_period(market, s):
    s = str(s if s is not None else '').strip()
    if market == 'twse':
        parts = re.split(r'\s*[～~〜－\-至]\s*', s)
        if len(parts) != 2:
            raise ParseError(f'上市處置期間段數 ≠ 2：{s!r}')
        return roc_slash(parts[0]), roc_slash(parts[1])
    parts = s.split('~')
    if len(parts) != 2:
        raise ParseError(f'上櫃處置期間段數 ≠ 2：{s!r}')
    return roc_compact(parts[0].strip()), roc_compact(parts[1].strip())


def n_bd(start, end, hol):
    a, b = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    n, x = 0, a
    while x <= b:
        n += F.is_bd(x, hol); x += dt.timedelta(days=1)
    return n


# ------------------------------------------------------------------ 解析（OPENAPI_FIELD_MAP 3.3～3.6）
_CN = f'[{CN_CHARS}0-9０-９]+'
TWSE_DETAIL_PERIOD = re.compile(rf'自(?:民國)?\s*({_CN})年({_CN})月({_CN})日\s*起至\s*(?:民國)?\s*({_CN})年({_CN})月({_CN})日')
TWSE_DETAIL_NBD = re.compile(rf'[﹝〔\[\(（]\s*({_CN})\s*個營業日')
TPEX_LABELS = ('公布日期', '證券代號', '證券名稱', '處置原因', '處置起訖期間', '處置措施')
TPEX_LABEL_RE = re.compile(r'(?:^|\*)\s*(' + '|'.join(TPEX_LABELS) + r')：')
TPEX_PERIOD = re.compile(r'自\s*(\d{2,3}年\d{1,2}月\d{1,2}日)\s*起\s*(\d+)\s*個營業日\s*[\(（]\s*(\d{2,3}年\d{1,2}月\d{1,2}日)\s*至\s*'
                         r'(\d{2,3}年\d{1,2}月\d{1,2}日)\s*[\)）]')


def tpex_segments(text):
    """DisposalCondition 依「* 標記：」切段 → {標記: 原文}（以已知標記定位，名稱內的 * 不影響）。"""
    text = str(text or '')
    ms = list(TPEX_LABEL_RE.finditer(text))
    out = {}
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
        out.setdefault(m.group(1), text[m.end():end].strip().rstrip('*').strip())
    return out


def _cn_date(y, m, d):
    try:
        return dt.date(cn_num(y) + 1911, cn_num(m), cn_num(d)).isoformat()
    except ValueError:
        return ''


def supervisory_hit(*texts):
    for t in texts:
        if SUPERVISORY in re.sub(r'\s+', '', str(t or '').replace('　', ' ')):
            return 1
    return 0


def parse_row(market, r, hol, hol_missing):
    """一列 → (rec 10 欄, extra)。必要鍵缺或日期解析失敗 → ParseError。"""
    if not isinstance(r, dict):
        raise ParseError('資料列不是物件')
    ck = REQUIRED[market][1]
    if ck in r and not str(r.get(ck) if r.get(ck) is not None else '').strip():
        return None, None                                # 佔位列（代號空字串，3.5）：丟棄，先於必要鍵檢查
    miss = [k for k in REQUIRED[market] if k not in r]
    if miss:
        raise ParseError(f'必要鍵缺 {miss}')
    g = lambda k: '' if r.get(k) is None else str(r.get(k))
    flags, mism = [], []
    if market == 'twse':
        code = g('Code').strip()
        if not code:
            return None, None
        announce = roc_compact(g('Date'))
        start, end = split_period('twse', g('DispositionPeriod'))
        detail = g('Detail')
        m = re.search(r'處置原因：(.*?)(?=[0-9０-９]\s*處置期間|$)', detail, re.S)
        reason_full = F.clean_text(m.group(1)) if m else ''
        pm = TWSE_DETAIL_PERIOD.search(detail)
        if not pm:
            mism.append('detail_period_absent')
        else:
            if (_cn_date(*pm.group(1, 2, 3)), _cn_date(*pm.group(4, 5, 6))) != (start, end):
                mism.append('detail_period')
        nm = TWSE_DETAIL_NBD.search(detail)
        nbd_text = ''
        if nm:
            try:
                nbd_text = cn_num(nm.group(1))
            except ValueError:
                nbd_text = ''
        rec = dict(market='twse', code=code, name=g('Name').strip(), announce_date=announce, start_date=start, end_date=end,
                   cumulative=F._num(g('NumberOfAnnouncement')), reason=F.clean_text(g('ReasonsOfDisposition')),
                   measure=F.clean_text(g('DispositionMeasures')), content=F.clean_text(detail))
        sup = supervisory_hit(g('ReasonsOfDisposition'), reason_full, g('DispositionMeasures'), detail)
        name_full = ''
    else:
        code = g('SecuritiesCompanyCode').strip()
        if not code:
            return None, None
        announce = roc_compact(g('Date'))
        start, end = split_period('tpex', g('DispositionPeriod'))
        cond = g('DisposalCondition')
        seg = tpex_segments(cond)
        if '公布日期' in seg and F.roc_to_iso(seg['公布日期']) != announce:
            mism.append('cond_announce')
        if '證券代號' in seg and seg['證券代號'].strip() != code:
            mism.append('cond_code')
        nbd_text = ''
        pm = TPEX_PERIOD.search(seg.get('處置起訖期間', ''))
        if not pm:
            mism.append('cond_period_absent')
        else:
            nbd_text = int(pm.group(2))
            if roc_ymd(pm.group(1)) != start or (roc_ymd(pm.group(3)), roc_ymd(pm.group(4))) != (start, end):
                mism.append('cond_period')
        reason_full = F.clean_text(seg.get('處置原因', ''))
        rec = dict(market='tpex', code=code, name=g('CompanyName').strip(), announce_date=announce, start_date=start, end_date=end,
                   cumulative='', reason=F.clean_text(g('DispositionReasons')), measure=F.clean_text(seg.get('處置措施', '')),
                   content=F.clean_text(cond))
        sup = supervisory_hit(g('DispositionReasons'), seg.get('處置原因', ''), seg.get('處置措施', ''), cond)
        name_full = F.clean_text(seg.get('證券名稱', ''))
    if start > end:
        mism.append('start_gt_end')
    if announce >= start:
        flags.append('announce_ge_start')                 # U-07：當日公告當日生效（照存，事件帳記錄）
    if nbd_text != '':
        yrs = {int(start[:4]), int(end[:4])}
        if yrs & set(hol_missing):
            flags.append('calendar_missing')
        elif start <= end and n_bd(start, end, hol) != nbd_text:
            mism.append('n_bd')
    xc = (['mismatch:' + x for x in mism] + ['flag:' + x for x in flags])
    extra = dict(market=market, code=code, announce_date=announce, start_date=start, end_date=end, reason_full=reason_full,
                 n_bd_text=nbd_text, supervisory_hit=sup, xcheck=(';'.join(xc) if xc else 'ok'), name_full=name_full, source='openapi')
    return rec, extra


def parse_openapi(market, body, hol=frozenset(), hol_missing=()):
    """API 回應本文（bytes 或 str）→ (rows, extras, info)。不合格 → ParseError（整發不落快照）。"""
    if isinstance(body, (bytes, bytearray)):
        try:
            body = bytes(body).decode('utf-8-sig')
        except UnicodeDecodeError as ex:
            raise ParseError(f'本文不是 UTF-8：{ex}')
    try:
        payload = json.loads(body)
    except ValueError as ex:
        raise ParseError(f'不是合法 JSON：{type(ex).__name__}')
    if not isinstance(payload, list):
        raise ParseError(f'回應不是 JSON 陣列（{type(payload).__name__}）')
    rows, extras, seen = [], [], {}
    unknown, n_ph, n_dup = set(), 0, 0
    for r in payload:
        if isinstance(r, dict):
            unknown |= set(r) - KNOWN[market]
        rec, ex = parse_row(market, r, hol, hol_missing)
        if rec is None:
            n_ph += 1; continue
        k = tuple(rec[c] for c in KEY_COLS)
        if k in seen:
            n_dup += 1; continue                         # 去重鍵 KEY_COLS（3.6）：重複列保留第一列
        seen[k] = 1; rows.append(rec); extras.append(ex)
    info = dict(unknown_keys=sorted(unknown), n_placeholder=n_ph, n_dup_rows=n_dup,
                n_xcheck_mismatch=sum(1 for e in extras if 'mismatch:' in e['xcheck']),
                max_announce_date=max((r['announce_date'] for r in rows), default=None))
    return rows, extras, info


# ------------------------------------------------------------------ 請求
def _parse_headers(raw):
    """curl -D 輸出 → 最後一個回應區塊的五項標頭（經代理時前面會有 CONNECT 區塊）。Set-Cookie 等其他標頭不存。"""
    blocks = [b for b in re.split(r'\r?\n\r?\n', raw or '') if b.strip()]
    out = {}
    if blocks:
        for line in blocks[-1].splitlines()[1:]:
            if ':' in line:
                k, v = line.split(':', 1)
                k = k.strip().lower()
                if k in HDR_KEEP:
                    out[k] = v.strip()
    return out


def curl_transport(url):
    """發一次請求（不跟重導、--max-time MAX_TIME_S＝120）。回 dict(code, ctype, body, rc, err, headers)。"""
    with tempfile.TemporaryDirectory(prefix='c4d_oa_') as td:
        tmp, hdr = os.path.join(td, 'body'), os.path.join(td, 'hdr')
        cp = subprocess.run(['curl', '-s', '--proto', '=https', '-A', UA, '-H', 'Accept: application/json', '-D', hdr,
                             '-o', tmp, '-w', '%{http_code}\t%{content_type}', '--max-time', str(MAX_TIME_S), url],
                            capture_output=True, text=True)
        body, hraw = b'', ''
        if os.path.exists(tmp):
            with open(tmp, 'rb') as fh:
                body = fh.read()
        if os.path.exists(hdr):
            with open(hdr, encoding='latin-1') as fh:
                hraw = fh.read()
    code, ctype = (cp.stdout.split('\t') + ['', ''])[:2]
    return dict(code=code, ctype=ctype, body=body, rc=cp.returncode, err=(cp.stderr or '')[-300:], headers=_parse_headers(hraw))


def classify(r):
    """回 (status, why)：hard_blocked／fail／None（交給解析）。OPENAPI_TOOL_SPEC 4.2，依序。"""
    code = str(r.get('code') or '')
    body = r.get('body') or b''
    head = body[:8192].lower()
    ctype = str(r.get('ctype') or '').lower()
    if code in ('403', '429') or code.startswith('3'):    # 任何 3xx（含 307）：API 模式即停、不重試（D-176 ③(a)）
        return 'hard_blocked', f'HTTP {code}'
    if code.startswith('2') and any(s.lower() in head for s in CHALLENGE):
        return 'hard_blocked', f'HTTP {code}（挑戰頁特徵）'
    if code.startswith('2') and 'text/html' in ctype:
        return 'hard_blocked', f'HTTP {code}（Content-Type {ctype}）'
    if r.get('rc', 0) != 0:
        return 'fail', f'curl_rc {r.get("rc")}（{"逾時" if r.get("rc") == 28 else "連線錯誤"}）HTTP {code or "-"} {str(r.get("err", ""))[:120]}'
    if code != '200':
        return 'fail', f'HTTP {code or "-"}'
    if not body:
        return 'fail', 'HTTP 200 但本文為空'
    return None, ''


# ------------------------------------------------------------------ 時段
def slot_start(slot, d):
    return dt.datetime.combine(d, SCHED[slot], TPE)


def forward_schedule_check(slot, asof, t):
    """回 None（合格）或原因。t＝執行時刻（UTC aware）。核對工具可以同一函式篩管道側快照。"""
    if slot not in SCHED:
        return f'時段 {slot!r} 不是排定時段（18:30／21:30／08:15）'
    today = tpe_date(t)
    if str(asof) != today.isoformat():
        return f'基準日 {asof} 不是執行當日（台北 {today}）'
    st = slot_start(slot, today)
    lt = t.astimezone(TPE)
    if not (st <= lt < st + dt.timedelta(hours=LATE_H)):
        return f'執行時間 {lt:%H:%M}（台北）不在排定時刻 {slot} 後 {LATE_H} 小時內'
    return None


def resolve_mode(out, init_mode=None):
    """MODE 檔：固定目錄寫死 forward_openapi；其他目錄只能以 --init-mode 寫一次。"""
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
        if not cur:
            os.makedirs(out, exist_ok=True)
            with open(p, 'x', encoding='utf-8') as fh:
                fh.write(MODE + '\n')
        return MODE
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
        raise SystemExit(f'拒絕：{out} 沒有 MODE 檔；非固定目錄須先 --init-mode {MODE}')
    return cur


def prev_bd(d, hol):
    x = d - dt.timedelta(days=1)
    while not F.is_bd(x, hol):
        x -= dt.timedelta(days=1)
    return x


# ------------------------------------------------------------------ coverage（OPENAPI_FIELD_MAP 5.1、5.2；TOOL_SPEC 5.7）
def compute_coverage(runs, lags, market, hol, hol_missing, now):
    """純函式：runs（runs.jsonl 各列）、lags（api_lag.jsonl 各列）→ coverage 列（不含 computed_utc）。
    交易日 D 的 PIT 窗＝〔D 台北 18:30, 次一交易日台北 09:00）；窗未結束（次一交易日 08:15 尚未執行且未過 09:00）且尚無 ok → gap_type＝pending。"""
    mr = [r for r in runs if r.get('market') == market]
    if not mr:
        return []
    status = {}
    for r in mr:                                          # 每時段取第一筆非 refused_duplicate 的紀錄
        k = r.get('slot_key')
        if k and r.get('status') != 'refused_duplicate' and k not in status:
            status[k] = r['status']
    oks = sorted(parse_ts(r['received_utc']) for r in mr if r.get('status') == 'ok' and r.get('received_utc'))
    sha_at = {parse_ts(r['received_utc']): r.get('raw_sha256') for r in mr if r.get('status') == 'ok' and r.get('received_utc')}
    last_sha_by_win = {}
    lag_by_day = {}
    for x in lags:
        if x.get('market') == market:
            lag_by_day[x['announce_date']] = lag_by_day.get(x['announce_date'], 0) + 1

    def owner(r):
        d = dt.date.fromisoformat(r['slot_key'].split('|')[0])
        return prev_bd(d, hol) if r.get('slot') == '08:15' else d
    d0 = min(owner(r) for r in mr if r.get('slot_key'))
    nl = now.astimezone(TPE)
    out, run, d = [], 0, d0
    while d <= nl.date():
        if not F.is_bd(d, hol):
            d += dt.timedelta(days=1); continue
        if slot_start('18:30', d) > nl:
            break
        nxt = F.add_bd(d, 1, hol)
        ws, we = slot_start('18:30', d), dt.datetime.combine(nxt, PIT_END, TPE)
        s1 = status.get(f'{d}|18:30', 'missing'); s2 = status.get(f'{d}|21:30', 'missing')
        s3 = status.get(f'{nxt}|08:15', 'missing')
        in_win = [t for t in oks if ws <= t < we]
        pit_ok = bool(in_win)
        n_ok = sum(1 for s in (s1, s2, s3) if s == 'ok')
        cal_missing = bool({d.year, nxt.year} & set(hol_missing))
        closed = nl >= we or s3 != 'missing'              # 08:15 時段已執行即為該窗最後一次機會（TOOL_SPEC 5.7：08:15 產生前一交易日最終列）
        if cal_missing:
            gt, ogr = 'calendar_missing', ''
        elif pit_ok:
            gt = 'none' if n_ok >= 2 else 'thin'; run = 0; ogr = 0
        elif closed:
            run += 1; gt, ogr = 'pit_gap', run
        else:
            gt, ogr = 'pending', ''
        cur_sha = sha_at.get(in_win[-1]) if in_win else None
        prev_sha = last_sha_by_win.get(prev_bd(d, hol))
        same = '' if (cur_sha is None or prev_sha is None) else int(cur_sha == prev_sha)   # 內容未變：照記，不影響 pit_ok／gap_type
        last_sha_by_win[d] = cur_sha
        out.append(dict(market=market, tpe_date=d.isoformat(), slot_1830=s1, slot_2130=s2, slot_0815_next=s3, pit_ok=int(pit_ok),
                        n_ok_slots=n_ok, last_ok_received_utc=(iso(in_win[-1]) if in_win else ''), gap_type=gt, obs_gap_run=ogr,
                        api_lag=lag_by_day.get(d.isoformat(), 0), same_as_prev_window=same))
        d += dt.timedelta(days=1)
    return out


def api_lag_keys(new_rows, prev_recv):
    """5.2(a)：新出現的鍵，公布日 ≤ 前一份 ok 快照的台北日期，且前一份快照取得時間 ≥ 該公布日台北 18:30 → api_lag。"""
    if prev_recv is None:
        return []
    pd_ = tpe_date(prev_recv)
    out = []
    for r in new_rows:
        a = dt.date.fromisoformat(r['announce_date'])
        if a <= pd_ and prev_recv >= slot_start('18:30', a):
            out.append(r)
    return out


# ------------------------------------------------------------------ Runner
class Runner(F.Runner):
    """沿用 c4d_disp_fetch.Runner 的狀態檔、鎖（.fetch.lock 間隔 3.2 秒、.write.lock、.slot.lock）與 write_snapshot。"""

    def __init__(self, out, mode=None, transport=curl_transport, clock=time.time, sleep=time.sleep, hol=None, hol_missing=()):
        self.out = out
        self.mode = resolve_mode(out) if mode is None else mode
        if self.mode != MODE:
            raise SystemExit(f'未知模式 {self.mode}')
        self.state = os.path.join(out, '.state')
        self.transport, self.clock, self.sleep = transport, clock, sleep
        self.hol, self.hol_missing = (hol if hol is not None else set()), list(hol_missing)
        for sub in ('snapshots', 'raw', '.state'):
            os.makedirs(os.path.join(out, sub), exist_ok=True)
        self.n_requests = 0
        self._tool_sha = tool_sha256()

    def rec(self, base, **kw):
        r = {k: None for k in RUN_FIELDS}
        r.update(base); r.update(kw)
        return r

    def read_jsonl(self, name):
        p = self._p(self.out, name)
        if not os.path.exists(p):
            return []
        with open(p, encoding='utf-8') as fh:
            return [json.loads(x) for x in fh if x.strip()]

    def last_ok(self, market):
        last = None
        for r in self.read_jsonl('runs.jsonl'):
            if r.get('market') == market and r.get('status') == 'ok':
                last = r
        return last

    def write_raw(self, market, body, recv):
        stamp = recv.strftime('%Y%m%dT%H%M%S') + f'{recv.microsecond // 1000:03d}Z'
        name = f'{stamp}_{market}.json.gz'
        path = self._p(self.out, 'raw', name)
        gz = gzip.compress(body, compresslevel=9, mtime=0)
        try:
            with open(path, 'xb') as f:
                f.write(gz)
        except FileExistsError:
            raise SystemExit(f'拒絕覆寫既有原始回應 {path}')
        sb, sg = hashlib.sha256(body).hexdigest(), hashlib.sha256(gz).hexdigest()
        with open(path + '.sha256', 'x', encoding='utf-8') as f:
            f.write(f'{sb}  {name[:-3]}（未壓縮本文）\n{sg}  {name}\n')
        return os.path.relpath(path, self.out)

    def write_extra(self, snap_path, extras):
        path = snap_path[:-4] + '.extra.csv'
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=EXTRA_COLS, lineterminator='\n')
        w.writeheader()
        for e in sorted(extras, key=lambda r: (r['announce_date'], r['code'], r['start_date'], r['end_date'])):
            w.writerow(e)
        data = buf.getvalue().encode('utf-8')
        with open(path, 'xb') as f:
            f.write(data)
        with open(path + '.sha256', 'x', encoding='utf-8') as f:
            f.write(f'{hashlib.sha256(data).hexdigest()}  {os.path.basename(path)}\n')

    def seen_keys(self):
        p = self._p(self.out, 'first_seen.csv')
        if not os.path.exists(p):
            return set()
        with open(p, encoding='utf-8') as fh:
            return {tuple(r[k] for k in KEY_COLS) for r in csv.DictReader(fh)}

    def fetch_market(self, market, run_meta, slot):
        host, url = ENDPOINTS[market]
        u = urllib.parse.urlsplit(url)
        if u.scheme != 'https' or u.hostname not in ALLOWED_HOSTS:
            raise SystemExit(f'拒絕：主機不在白名單 {u.hostname}')
        now = self.now()
        bad = forward_schedule_check(slot, run_meta.get('asof'), now)
        if bad:
            raise SystemExit(f'拒絕（排定條件）：{bad}')
        today = tpe_date(now)
        skey = f'{today.isoformat()}|{slot}'
        base = dict(run_meta, tool='c4d_disp_openapi', tool_sha256=self._tool_sha, mode=self.mode, slot=slot, slot_key=skey,
                    market=market, host=host, url=url)
        with self.lock('.slot.lock'):
            if f'{host}|{skey}' in self.slot_runs():
                self.append('runs.jsonl', self.rec(base, start_utc=iso(now), requested=False, status='refused_duplicate', result='拒絕',
                                                   reason=f'時段 {skey} 本站已執行過，同一時段只能執行一次，不發請求'))
                return 3, None
            self.mark_slot_run(f'{host}|{skey}', iso(now))
        att_today = [x for x in self.attempts().get(host, []) if tpe_date(parse_ts(x['ts'])) == today]
        why = None
        if any(x['result'] == 'hard_blocked' for x in att_today):
            why = (f'hard_stop_today：台北 {today} 本站已遇 403／429／3xx／挑戰頁，當日不再請求；次一交易日第一個時段自動恢復')
        elif len(att_today) >= DAILY_MAX_REQ:
            why = f'daily_limit：台北 {today} 本站已請求 {len(att_today)} 次（上限 {DAILY_MAX_REQ}），不發請求'
        if why:
            self.unfetched(self.rec(base, start_utc=iso(now), requested=False, status='blocked', result='未取得', reason=why))
            return 3, None
        with self.slot_lock() as info:
            r = self.transport(url)
            self.n_requests += 1
        recv = self.now()
        body = r.get('body') or b''
        hd = r.get('headers') or {}
        rec = self.rec(base, requested=True, start_utc=iso(dt.datetime.fromtimestamp(info['start'], dt.timezone.utc)),
                       received_utc=iso(recv), gap_prev_start_s=info['gap_prev'], slept_s=info['slept'], http=r.get('code'),
                       ctype=r.get('ctype'), hdr_date=hd.get('date'), hdr_last_modified=hd.get('last-modified'), hdr_etag=hd.get('etag'),
                       hdr_content_length=hd.get('content-length'), curl_rc=r.get('rc'), bytes=len(body),
                       raw_sha256=hashlib.sha256(body).hexdigest())
        att = dict(ts=iso(recv), slot=slot, slot_key=skey, http=r.get('code'))
        st, why = classify(r)
        if st == 'hard_blocked':
            self.add_attempt(host, dict(att, result='hard_blocked', why=why))
            rec.update(status='hard_blocked', result='未取得',
                       reason=f'{why}：該站當日停止，不重試、不繞過、不換網路與 UA；次一交易日第一個時段自動恢復')
            self.unfetched(rec)
            return 3, None
        if st == 'fail':
            self.add_attempt(host, dict(att, result='fail', why=why))
            rec.update(status='fail', result='未取得', reason=f'{why}：本時段不重試，由下一個排定時段收取')
            self.unfetched(rec)
            return 2, None
        with self.lock('.write.lock'):
            rec['raw_path'] = self.write_raw(market, body, recv)
            try:
                rows, extras, pinfo = parse_openapi(market, body, self.hol, self.hol_missing)
            except ParseError as ex:
                self.add_attempt(host, dict(att, result='parse_error'))
                rec.update(status='parse_error', result='未取得', reason=f'解析錯誤：{str(ex)[:300]}（原始回應已落檔，不產生快照、不更新 first_seen）')
                self.unfetched(rec)
                return 1, None
            prev = self.last_ok(market)
            seen = self.seen_keys()
            new_rows = [x for x in rows if tuple(x[c] for c in KEY_COLS) not in seen]
            lag = api_lag_keys(new_rows, parse_ts(prev['received_utc']) if prev else None)
            path, sha, n_new = self.write_snapshot(market, rows, recv)
            self.write_extra(path, extras)
        self.add_attempt(host, dict(att, result='ok'))
        rec.update(status='ok', result='取得', reason='', n_rows=len(rows), n_new_keys=n_new, max_announce_date=pinfo['max_announce_date'],
                   unknown_keys=pinfo['unknown_keys'], n_xcheck_mismatch=pinfo['n_xcheck_mismatch'], n_dup_rows=pinfo['n_dup_rows'],
                   snapshot=os.path.relpath(path, self.out), snapshot_sha256=sha, n_api_lag=len(lag))
        for x in lag:
            self.append('api_lag.jsonl', dict(market=market, key={c: x[c] for c in KEY_COLS}, announce_date=x['announce_date'],
                                              prev_snapshot=prev['snapshot'], prev_received_utc=prev['received_utc'],
                                              snapshot=rec['snapshot'], detected_utc=rec['received_utc'],
                                              note='前一份 ok 快照取得於公布日 18:30 後仍無此鍵（API 未更新或漏列）'))
        rec['n_vanished'] = self.check_vanished_oa(market, prev, rows, rec) if prev else 0
        same = bool(prev) and prev.get('raw_sha256') == rec['raw_sha256']
        rec.update(same_as_prev=same, prev_raw_sha256=(prev.get('raw_sha256') if prev else None))
        if same:
            win = lambda r: (prev_bd(dt.date.fromisoformat(r['slot_key'][:10]), self.hol) if r.get('slot') == '08:15'
                             else dt.date.fromisoformat(r['slot_key'][:10])).isoformat()
            self.append('unchanged.jsonl', dict(market=market, raw_sha256=rec['raw_sha256'], prev_snapshot=prev['snapshot'],
                                                prev_received_utc=prev['received_utc'], prev_slot_key=prev.get('slot_key'), prev_window=win(prev),
                                                snapshot=rec['snapshot'], received_utc=rec['received_utc'], slot_key=skey, window=win(rec),
                                                cross_window=win(prev) != win(rec),
                                                note='本文與前一份 ok 相同（API 未更新或確無新公告，資料不足以區分）；照常計 ok，不是漏窗'))
        self.append('runs.jsonl', rec)
        return 0, rows

    def check_vanished_oa(self, market, prev, rows, rec):
        """5.4：前一份 ok 快照有、本份沒有、且 end_date ≥ 本份台北日期的鍵（撤銷／更正／提前下架）。"""
        with open(self._p(self.out, prev['snapshot']), encoding='utf-8') as fh:
            prev_rows = list(csv.DictReader(fh))
        cur = {tuple(r[c] for c in KEY_COLS) for r in rows}
        today = tpe_date(parse_ts(rec['received_utc'])).isoformat()
        n = 0
        for r in prev_rows:
            k = tuple(r[c] for c in KEY_COLS)
            if k not in cur and r['end_date'] >= today:
                n += 1
                self.append('vanished.jsonl', dict(market=market, key=dict(zip(KEY_COLS, k)), first_seen_utc=r['first_seen_utc'],
                                                   prev_snapshot=prev['snapshot'], snapshot=rec['snapshot'], detected_utc=rec['received_utc'],
                                                   snapshot_tpe_date=today,
                                                   note='前一份 ok 快照有、本份沒有、且迄日 ≥ 本份台北日期（撤銷、更正或提前下架）'))
        return n

    def update_coverage(self):
        """每次執行後重算；只追加與該 (market, tpe_date) 最後一列不同的列（舊列不改）。"""
        runs, lags = self.read_jsonl('runs.jsonl'), self.read_jsonl('api_lag.jsonl')
        p = self._p(self.out, 'coverage.csv')
        last = {}
        if os.path.exists(p):
            with open(p, encoding='utf-8') as fh:
                for r in csv.DictReader(fh):
                    last[(r['market'], r['tpe_date'])] = {k: r[k] for k in COVERAGE_COLS if k != 'computed_utc'}
        now = self.now()
        add = []
        for m in MARKET_ORDER:
            for row in compute_coverage(runs, lags, m, self.hol, self.hol_missing, now):
                cmp = {k: str(v) for k, v in row.items()}
                if last.get((m, row['tpe_date'])) != cmp:
                    add.append(dict(row, computed_utc=iso(now)))
        if add:
            hdr = not os.path.exists(p)
            with open(p, 'a', encoding='utf-8', newline='') as f:
                w = csv.DictWriter(f, fieldnames=COVERAGE_COLS, lineterminator='\n')
                if hdr:
                    w.writeheader()
                w.writerows(add)
        return add

    def consecutive_hard_block(self, host, today):
        days = {tpe_date(parse_ts(x['ts'])) for x in self.attempts().get(host, []) if x['result'] == 'hard_blocked'}
        return today in days and prev_bd(today, self.hol) in days


# ------------------------------------------------------------------ 離線解析
def market_of_file(path):
    b = os.path.basename(path)
    if 'twse_punish' in b:
        return 'twse'
    if 'tpex_disposal' in b:
        return 'tpex'
    return None


def offline_parse(paths, market=None, dump_dir=None, holiday_dir=HOLIDAY_DIR):
    """離線：讀既有存檔解析，只印摘要（列數、交叉不符、未知鍵），不印名單內容；不發任何請求。"""
    if dump_dir and os.path.realpath(dump_dir) in CANON_MODE:
        raise SystemExit('拒絕：--dump-dir 不可為前推固定目錄')
    rc = 0
    for p in paths:
        m = market or market_of_file(p)
        if m not in ENDPOINTS:
            raise SystemExit(f'無法判斷市場（請加 --market twse|tpex）：{p}')
        with open(p, 'rb') as fh:
            body = fh.read()
        if p.endswith('.gz'):
            body = gzip.decompress(body)
        try:
            dates = re.findall(rb'"Date"\s*:\s*"(\d{6,7})"', body)
            yrs = {int(x[:-4]) + 1911 for x in dates} or {dt.date.today().year}
            hol, miss = F.load_holidays(sorted(yrs | {y + 1 for y in yrs}), holiday_dir)
            rows, extras, info = parse_openapi(m, body, hol, miss)
        except ParseError as ex:
            print(json.dumps(dict(file=p, market=m, status='parse_error', reason=str(ex)[:300]), ensure_ascii=False))
            rc = max(rc, 1); continue
        print(json.dumps(dict(file=p, market=m, status='ok', sha256=hashlib.sha256(body).hexdigest(), n_rows=len(rows), **info,
                              n_supervisory=sum(e['supervisory_hit'] for e in extras),
                              n_flag=sum(1 for e in extras if 'flag:' in e['xcheck'])), ensure_ascii=False))
        if dump_dir:
            os.makedirs(dump_dir, exist_ok=True)
            stem = os.path.join(dump_dir, os.path.basename(p).split('.json')[0])
            for suffix, cols, data in (('.csv', OUT_COLS[:-2], rows), ('.extra.csv', EXTRA_COLS, extras)):
                with open(stem + suffix, 'x', encoding='utf-8', newline='') as f:
                    w = csv.DictWriter(f, fieldnames=cols, lineterminator='\n')
                    w.writeheader(); w.writerows(data)
    return rc


# ------------------------------------------------------------------ main
def main(argv=None, transport=curl_transport, clock=time.time, sleep=time.sleep, holiday_dir=HOLIDAY_DIR):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out')
    ap.add_argument('--init-mode', choices=MODES, help='非固定目錄第一次使用時寫入 MODE（只可一次）')
    ap.add_argument('--slot', choices=SLOTS)
    ap.add_argument('--offline-parse', nargs='+', metavar='FILE', help='離線解析既有存檔（不發請求、不寫前推目錄）')
    ap.add_argument('--market', choices=tuple(ENDPOINTS), help='--offline-parse 用；檔名無法判斷市場時指定')
    ap.add_argument('--dump-dir', help='--offline-parse 用：解析結果 CSV 寫到此（非固定）目錄')
    a = ap.parse_args(argv)
    if a.offline_parse:
        if a.out or a.slot or a.init_mode:
            raise SystemExit('拒絕：--offline-parse 不可與 --out／--slot／--init-mode 併用')
        return offline_parse(a.offline_parse, a.market, a.dump_dir, holiday_dir)
    if a.market or a.dump_dir:
        raise SystemExit('拒絕：--market、--dump-dir 只用於 --offline-parse')
    if not a.out:
        raise SystemExit('須指定 --out')
    if a.init_mode and not a.slot:
        resolve_mode(a.out, a.init_mode)
        print(f'已寫入 MODE {a.init_mode}：{a.out}')
        return 0
    if not a.slot:
        raise SystemExit('須指定 --slot（18:30／21:30／08:15）')
    now = dt.datetime.fromtimestamp(clock(), dt.timezone.utc)
    today = tpe_date(now)
    bad = forward_schedule_check(a.slot, today.isoformat(), now)
    if bad:
        raise SystemExit(f'拒絕（排定條件）：{bad}')
    hol, missing = F.load_holidays([today.year - 1, today.year, today.year + 1], holiday_dir)
    if today.year in missing:
        print(f'拒絕：缺 {today.year} 年休市表，無法判斷交易日（不推定）；未發請求、未寫紀錄；結束碼 2')
        return 2
    if not F.is_bd(today, hol):
        print(f'非交易日（台北 {today}）：未發請求、未寫紀錄；結束碼 0')
        return 0
    mode = resolve_mode(a.out, a.init_mode)
    R = Runner(a.out, mode, transport=transport, clock=clock, sleep=sleep, hol=hol, hol_missing=missing)
    run_meta = dict(run_id=iso(now), asof=today.isoformat(), is_trading_day=True, holiday_years_missing=missing, pid=os.getpid())
    rcs, summary = [], []
    for m in MARKET_ORDER:
        rc, rows = R.fetch_market(m, run_meta, a.slot)
        rcs.append(rc)
        last = R.read_jsonl('runs.jsonl')[-1]
        summary.append(f'{m} {last["status"]}' + (f' {len(rows)} 列 新鍵 {last["n_new_keys"]} vanished {last["n_vanished"]}' if rows is not None else ''))
    R.update_coverage()
    notify = [h for h in sorted(ALLOWED_HOSTS) if R.consecutive_hard_block(h, today)]
    rc = max(rcs) if rcs else 0
    print(f'模式 {mode}；時段 {a.slot}；台北日 {today}；' + '；'.join(summary) + f'；實際請求 {R.n_requests} 次；結束碼 {rc}'
          + (f'；{",".join(notify)} 連續 2 個交易日硬擋：通知資料組與 MON' if notify else ''))
    return 3 if notify else rc


if __name__ == '__main__':
    sys.exit(main())
