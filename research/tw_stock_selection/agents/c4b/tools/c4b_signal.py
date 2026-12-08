#!/usr/bin/env python3
"""C4-B GAPUP 每月訊號工具（T1 的訊號部分；只算訊號，不算任何報酬）。

依據：agents/c4b/PREREG_v1.2.txt（定版 sha256 34ecae74f0bb215a25047f11086ba4744783fe21b1fbb0dc94d312fe47b7e18f，D-059）
      第四節 R-01～R-14、4.3 訊號帳；DECISIONS D-054～D-060。
執行：python3 -I -B agents/c4b/tools/c4b_signal.py --through 2027-01 --calendar <日曆檔> --t3 fixed [--attest ...] [--unfetched ...]
      （在 research/tw_stock_selection 下執行；預設讀 raw/ext_macro_vintage/cbc_m1b_m2_vintage.csv、寫 agents/c4b/forward/SIGNAL_LEDGER.csv）

本檔：
  * 只讀央行 vintage 表（總經數字）、市場日曆（日期）、停牌日（日期）、資料組未取得事件、MON 認定；不讀任何價格、nav 或報酬，不 import pandas／benchlib。
  * 一律十進位（decimal.Decimal）計算 gap 與 margin，不經浮點（R-02、R-03）。
  * 訊號帳只追加：既有位元組一律不改；同一執行日已有終局列（已定／R-06）時不重寫；前列為「未完成」時才追加補正列（12.3、D-057 I3(c)）。
結束碼：0＝全部終局；2＝有「未完成（輸入不符）」；3＝有「待定」（執行日前無法認定 R-06，未寫帳）；1＝拒跑（輸入或帳與規則不符）。
"""
import csv, hashlib, io, gzip, json, os, re, sys, datetime
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

PREREG_SHA256 = '34ecae74f0bb215a25047f11086ba4744783fe21b1fbb0dc94d312fe47b7e18f'
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))   # research/tw_stock_selection
DEFAULT_VINTAGE = os.path.join(ROOT, 'raw/ext_macro_vintage/cbc_m1b_m2_vintage.csv')
DEFAULT_LEDGER = os.path.join(ROOT, 'agents/c4b/forward/SIGNAL_LEDGER.csv')
F_FIRST_EXEC_MONTH = '2027-01'          # 第六節：F 段首個執行日＝2027-01 第 2 個市場交易日（L＝2026-11、L−3＝2026-08）
H_FIRST_EXEC_MONTH, H_LAST_EXEC_MONTH = '2004-07', '2007-11'   # 第六節 H 段
EF15M01_SHA256 = '543ed18be4eb8089fba3b699f2bbd317986bc502fe1b2c87b2af388600818350'   # R-14 寫死
EF15_COL_M1B, EF15_COL_M2 = 28, 30      # R-14「第 28 欄」「第 30 欄」，以 1 起算解讀（OPEN_QUESTIONS OQ-03），另以欄名核對
EF15_HDR_M1B, EF15_HDR_M2 = '貨幣總計數-Ｍ１Ｂ-年增率', '貨幣總計數-Ｍ２-年增率'

VINTAGE_HEADER = ['data_month', 'release_date', 'm1b_yoy', 'm2_yoy', '口徑', 'source_url', 'source_file_sha256', 'note']
STATE_0050, STATE_CASH = '0050', '現金'
WEIGHT = {STATE_0050: 1.0, STATE_CASH: 0.0}
ST_DONE = '已定'                         # 依 R-03／R-04 定出目標
ST_R06 = 'R-06'                          # L 或 L−3 官方 x 前未公布：維持前一狀態、不交易
ST_INCOMPLETE = '未完成（輸入不符）'     # 12.3
ST_PENDING = '待定'                      # 執行日前無法認定（不寫帳）
FINAL = (ST_DONE, ST_R06)

LEDGER_HEADER = ['recorded_utc', 'segment', 'exec_month', 'x', 'L', 'L_minus_3',
                 'L_m1b_yoy', 'L_m2_yoy', 'L_release_date', 'L_source_url', 'L_source_sha256',
                 'L3_m1b_yoy', 'L3_m2_yoy', 'L3_release_date', 'L3_source_url', 'L3_source_sha256',
                 'gap_L', 'gap_L3', 'margin', 'prev_state', 'target_state', 'target_weight', 'trade',
                 'status', 'r06_event', 'r12_event', 'r12_exec_date', 'events', 'reason', 'supersedes_row',
                 'vintage_sha256', 'tool_sha256', 'prereg_sha256']

NUM_RX = re.compile(r'^-?\d{1,3}(\.\d{1,2})?$')    # 新聞稿印 2 位小數；表上末位 0 可能被省略（OQ-02）
YM_RX = re.compile(r'^(\d{4})-(\d{2})$')
DATE_RX = re.compile(r'^\d{4}-\d{2}-\d{2}$')


class FormatError(ValueError):
    pass


class Refuse(RuntimeError):
    """拒跑：輸入、帳或程式與規則不符。"""


# ---------------------------------------------------------------- 小工具
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def ym_add(ym, k):
    m = YM_RX.match(ym)
    if not m:
        raise FormatError('月份格式不符：%r' % ym)
    n = int(m.group(1)) * 12 + int(m.group(2)) - 1 + k
    return '%04d-%02d' % (n // 12, n % 12 + 1)


def ym_range(a, b):
    out, m = [], a
    while m <= b:
        out.append(m); m = ym_add(m, 1)
    return out


def parse_date(s, where=''):
    if not isinstance(s, str) or not DATE_RX.match(s):
        raise FormatError('%s 日期格式不符：%r' % (where, s))
    try:
        datetime.date.fromisoformat(s)
    except ValueError:
        raise FormatError('%s 日期無效：%r' % (where, s))
    return s


def parse_yoy(s, where=''):
    """新聞稿年增率字串 → Decimal（不經浮點）。格式不符 → FormatError。"""
    if not isinstance(s, str) or not NUM_RX.match(s.strip()) or s != s.strip():
        raise FormatError('%s 年增率格式不符：%r' % (where, s))
    try:
        return Decimal(s)
    except InvalidOperation:
        raise FormatError('%s 年增率無法解析：%r' % (where, s))


def taipei_today():
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo('Asia/Taipei')).date().isoformat()
    except Exception:
        return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=8)).date().isoformat()


# ---------------------------------------------------------------- 日曆（R-08）
def load_calendar(path):
    """市場交易日曆：每行一個 ISO 日期（# 起為註解）。只讀日期。"""
    ds = []
    with open(path, encoding='utf-8') as f:
        for ln in f:
            s = ln.split('#', 1)[0].strip()
            if s:
                ds.append(parse_date(s, '日曆'))
    if ds != sorted(set(ds)):
        raise FormatError('日曆未排序或有重複')
    return ds


def exec_date(calendar, ym):
    """R-08：ym 月第 2 個市場交易日。日曆該月不足 2 日 → FormatError。"""
    ds = [d for d in calendar if d[:7] == ym]
    if len(ds) < 2:
        raise FormatError('日曆 %s 月不足 2 個市場交易日（日曆未涵蓋？）' % ym)
    return ds[1]


def r12_exec(calendar, x, halt_days):
    """R-12：x 為 0050 停牌日 → 順延至復牌後第一個市場交易日（訊號不重算）。回 (是否事件, 實際成交日或 '')。"""
    if x not in halt_days:
        return False, ''
    for d in calendar:
        if d > x and d not in halt_days:
            return True, d
    return True, ''


# ---------------------------------------------------------------- vintage 表（R-01、R-05、R-07）
def load_vintage(path):
    """回 (rows, table_sha)。rows[data_month]＝dict(原欄位＋'_errors'、'_events'、'_m1b'、'_m2')。
    整表結構錯（表頭不符、資料月重複）→ FormatError（整表不可用）；單列錯 → 該列 _errors（只影響用到該列的月份）。"""
    with open(path, 'rb') as fh:
        raw = fh.read()
    sha = hashlib.sha256(raw).hexdigest()
    try:
        txt = raw.decode('utf-8')
    except UnicodeDecodeError:
        raise FormatError('vintage 表不是 UTF-8')
    rd = csv.reader(io.StringIO(txt, newline=''))
    hdr = next(rd, None)
    if hdr != VINTAGE_HEADER:
        raise FormatError('vintage 表頭不符：%r' % (hdr,))
    rows = {}
    for i, r in enumerate(rd, start=2):
        if not r:
            continue
        if len(r) != len(VINTAGE_HEADER):
            raise FormatError('vintage 第 %d 行欄數 %d ≠ %d' % (i, len(r), len(VINTAGE_HEADER)))
        d = dict(zip(VINTAGE_HEADER, r))
        dm = d['data_month']
        if not YM_RX.match(dm):
            raise FormatError('vintage 第 %d 行資料月格式不符：%r' % (i, dm))
        if dm in rows:
            raise FormatError('vintage 資料月 %s 重複（初值須唯一，R-01／R-07）' % dm)
        errs, ev = [], []
        try:
            parse_date(d['release_date'], '%s release_date' % dm)
            if d['release_date'] <= ym_add(dm, 1) + '-00':
                errs.append('release_date %s 不晚於資料月 %s' % (d['release_date'], dm))
        except FormatError as e:
            errs.append(str(e))
        for k in ('m1b_yoy', 'm2_yoy'):
            try:
                d['_' + k.split('_')[0]] = parse_yoy(d[k], '%s %s' % (dm, k))
            except FormatError as e:
                errs.append(str(e))
        if d['口徑'] != '日平均':
            errs.append('口徑＝%r，不是「日平均」（R-01：EF15 日平均；不得用月底數）' % d['口徑'])
        note = d['note']
        if '⚠' in note or '未見「日平均」' in note:
            errs.append('「貨幣總計數」段未見「日平均」字樣（R-01）')
        if '解析：table_only' in note:
            errs.append('數字只取自新聞稿表格、內文文字無該數字（R-01 以文字為準；待 MON 依 R-01 認定，OQ-01）')
        if '取表' in note:
            errs.append('文字與表不一致且取表值（R-01 須用文字）')
        elif '新聞稿文字與表不一致' in note:
            ev.append('R-01 文字與表不符，取文字（揭露）：' + note)
        if '同資料月另有' in note:
            ev.append('R-01 同資料月另有更正／重發稿，初值取最早一則（揭露）')
        if not d['source_url'].startswith('https://www.cbc.gov.tw/'):
            errs.append('source_url 不是央行官方網址：%r' % d['source_url'])
        if not re.match(r'^[0-9a-f]{64}$', d['source_file_sha256']):
            errs.append('source_file_sha256 格式不符')
        d['_errors'], d['_events'] = errs, ev
        rows[dm] = d
    return rows, sha


def load_unfetched(path):
    """monthly_snapshot 的 snapshots/unfetched_events.jsonl（只讀事件文字）。"""
    out = []
    if not path:
        return out
    with open(path, encoding='utf-8') as f:
        for ln in f:
            ln = ln.strip()
            if ln:
                out.append(json.loads(ln))
    return out


def unfetched_for(events, dm):
    hit = []
    for e in events:
        w = '%s %s' % (e.get('what', ''), e.get('reason', ''))
        if dm in w or ('央行' in w and ('403' in w or '429' in w)):
            hit.append(w.strip())
    return hit


def parse_attest(items):
    """MON 認定（官方新聞稿層面的事實；vintage 表上沒有該資料月時才需要）：
      YYYY-MM=unreleased@D          截至台北日期 D，央行尚未發布該資料月「金融情況」新聞稿
      YYYY-MM=released@D            央行已於台北日期 D 發布（資料組未取得或未解析）
      YYYY-MM=absent_in_release@D   D 日新聞稿內確實沒有該月日平均 M1B／M2 年增率（R-01：視同未公布）"""
    out = {}
    for it in items or []:
        m = re.match(r'^(\d{4}-\d{2})=(unreleased|released|absent_in_release)@(\d{4}-\d{2}-\d{2})$', it)
        if not m:
            raise FormatError('--attest 格式不符：%r' % it)
        parse_date(m.group(3), '--attest')
        out[m.group(1)] = (m.group(2), m.group(3))
    return out


def month_input(dm, x, rows, unfetched=(), attest=None, as_of=None):
    """單一資料月在執行日 x 的可用性。回 dict(kind=ok|r06|incomplete|pending, row, reason)。"""
    attest = attest or {}
    r = rows.get(dm)
    if r is not None:
        rel_ok = not any('release_date' in e for e in r['_errors'])
        if rel_ok and r['release_date'] >= x:       # R-05／R-06：官方公布日（台北）不早於 x
            return dict(kind='r06', row=r, reason='%s 初值官方公布日 %s ≥ x %s（R-05、R-06）' % (dm, r['release_date'], x))
        if r['_errors']:
            return dict(kind='incomplete', row=r, reason='%s 輸入不符：%s' % (dm, '；'.join(r['_errors'])))
        return dict(kind='ok', row=r, reason='')
    uf = unfetched_for(unfetched, dm)
    ufs = ('；資料組未取得事件：' + ' | '.join(uf)) if uf else ''
    a = attest.get(dm)
    if a:
        kind, d = a
        if kind == 'absent_in_release':
            return dict(kind='r06', row=None, reason='%s：MON 認定 %s 新聞稿內確實沒有該數字，視同未公布（R-01、R-06）' % (dm, d))
        if kind == 'released':
            if d >= x:
                return dict(kind='r06', row=None, reason='%s：MON 認定官方公布日 %s ≥ x %s（R-06）' % (dm, d, x))
            return dict(kind='incomplete', row=None,
                        reason='%s：央行已於 %s 公布，但 vintage 表無此列（未取得／未解析；不適用 R-06）%s' % (dm, d, ufs))
        if kind == 'unreleased':
            if d >= x:
                return dict(kind='r06', row=None, reason='%s：MON 認定截至 %s（≥ x %s）央行尚未公布（R-06）' % (dm, d, x))
            return dict(kind='pending', row=None,
                        reason='%s：截至 %s 尚未公布，但 x＝%s 未到，R-06 尚無法認定（不寫帳）' % (dm, d, x))
    return dict(kind='incomplete', row=None,
                reason='%s：vintage 表無此列，且無 MON 官方公布狀態認定 → 不得推定未公布（fail-closed，R-06 只限官方 release_date ≥ x）%s' % (dm, ufs))


def ef15_revised(path, expect_sha=EF15M01_SHA256):
    """R-14：H 段訊號資料（EF15M01 日平均修正值）。檔案 sha 不符或欄名不符 → Refuse。
    回 {'YYYY-MM': (m1b, m2)}（Decimal(原字串).quantize(0.01, ROUND_HALF_UP)，不經浮點）。"""
    if sha256_file(path) != expect_sha:
        raise Refuse('EF15M01 檔 sha256 不符 R-14 寫死值')
    op = gzip.open if path.endswith('.gz') else open
    with op(path, 'rt', encoding='utf-8-sig', newline='') as f:
        rd = csv.reader(f)
        hdr = [c.replace(' ', '') for c in next(rd)]
        i1, i2 = EF15_COL_M1B - 1, EF15_COL_M2 - 1
        if len(hdr) <= i2 or hdr[i1] != EF15_HDR_M1B or hdr[i2] != EF15_HDR_M2:
            raise Refuse('EF15M01 第 %d／%d 欄（1 起算）欄名不是 %s／%s：%r／%r（OQ-03）'
                         % (EF15_COL_M1B, EF15_COL_M2, EF15_HDR_M1B, EF15_HDR_M2,
                            hdr[i1] if len(hdr) > i1 else None, hdr[i2] if len(hdr) > i2 else None))
        out = {}
        q = Decimal('0.01')
        for r in rd:
            m = re.match(r'^(\d{4})M(\d{2})$', r[0].strip()) if r else None
            if not m:
                continue
            try:
                out['%s-%s' % m.groups()] = (Decimal(r[i1].strip()).quantize(q, ROUND_HALF_UP),
                                             Decimal(r[i2].strip()).quantize(q, ROUND_HALF_UP))
            except (InvalidOperation, IndexError):
                pass       # 該月缺值 → 用到時記未完成
    return out


# ---------------------------------------------------------------- 規則（R-02～R-06、R-09）
def gap(m1b, m2):
    """R-02：十進位精確相減。"""
    assert isinstance(m1b, Decimal) and isinstance(m2, Decimal)
    return m1b - m2


def target_from_margin(margin):
    """R-04：margin＞0 → 0050；否則（含 0）→ 現金。"""
    assert isinstance(margin, Decimal)
    return STATE_0050 if margin > 0 else STATE_CASH


def decide(x, prev_state, rows, unfetched=(), attest=None, as_of=None, t3_fixed=True, first=False, segment='F'):
    """單一執行日 x 的訊號紀錄（dict，欄位同 LEDGER_HEADER 的子集）。prev_state＝前一狀態（None＝前月未完成而未定）。"""
    ym = x[:7]
    L = ym_add(ym, -2); L3 = ym_add(L, -3)        # R-03
    rec = dict(segment=segment, exec_month=ym, x=x, L=L, L_minus_3=L3, prev_state=prev_state or '',
               gap_L='', gap_L3='', margin='', target_state='', target_weight='', trade='',
               r06_event='', events='', reason='')
    ins = {}
    for tag, dm in (('L', L), ('L3', L3)):
        if segment == 'H':
            v = rows.get(dm)
            ins[tag] = dict(kind='ok', row=dict(_m1b=v[0], _m2=v[1], _events=[], release_date='', source_url='', source_file_sha256='',
                                                m1b_yoy=str(v[0]), m2_yoy=str(v[1])), reason='') if v else \
                dict(kind='incomplete', row=None, reason='%s：EF15M01 無該月數值（R-14）' % dm)
        else:
            ins[tag] = month_input(dm, x, rows, unfetched, attest, as_of)
        r = ins[tag]['row'] if ins[tag]['kind'] == 'ok' else None     # 只記 x 前已公布、可用的初值（R-05）；其餘情形寫在 reason
        for k, src in (('m1b_yoy', 'm1b_yoy'), ('m2_yoy', 'm2_yoy'), ('release_date', 'release_date'),
                       ('source_url', 'source_url'), ('source_sha256', 'source_file_sha256')):
            rec['%s_%s' % (tag, k)] = (r or {}).get(src, '')
    events = []
    for t in ('L', 'L3'):
        r = ins[t]['row']
        if r and ins[t]['kind'] == 'ok':
            events += r.get('_events', [])
    kinds = [ins['L']['kind'], ins['L3']['kind']]
    reasons = [ins[t]['reason'] for t in ('L', 'L3') if ins[t]['reason']]
    if segment == 'F' and first and not t3_fixed:
        kinds.append('incomplete'); reasons.append('D-055：T3 未修好前首月訊號記「未完成」')
    if 'incomplete' in kinds:                  # 取嚴：任一輸入不符即未完成（含另一輸入屬 R-06 時；OQ-04）
        rec.update(status=ST_INCOMPLETE, reason='；'.join(reasons))
    elif 'r06' in kinds:
        if prev_state is None:
            rec.update(status=ST_INCOMPLETE, reason='；'.join(reasons + ['R-06 維持前一狀態，但前一狀態因前月未完成而未定']))
        else:
            rec.update(status=ST_R06, r06_event='是', target_state=prev_state, target_weight=repr(WEIGHT[prev_state]),
                       trade='否', reason='；'.join(reasons + ['R-06：維持前一狀態、當月不交易；不以其他月份替代、不延後補執行']))
    elif 'pending' in kinds:
        rec.update(status=ST_PENDING, reason='；'.join(reasons))
    else:
        gL = gap(ins['L']['row']['_m1b'], ins['L']['row']['_m2'])
        gL3 = gap(ins['L3']['row']['_m1b'], ins['L3']['row']['_m2'])
        mg = gL - gL3                            # R-03：十進位精確相減
        tgt = target_from_margin(mg)
        rec.update(gap_L=str(gL), gap_L3=str(gL3), margin=str(mg), target_state=tgt, target_weight=repr(WEIGHT[tgt]),
                   status=ST_DONE, trade=('未定' if prev_state is None else ('是' if tgt != prev_state else '否')))
        if mg == 0:
            events.append('R-04 平手（margin＝0）→ 現金')
    rec['events'] = '；'.join(events)
    return rec


def run_sequence(exec_dates, rows, unfetched=(), attest=None, as_of=None, t3_fixed=True, halt_days=(), calendar=None,
                 segment='F'):
    """自第一個執行日起逐月計算（R-09：起始狀態現金）。回紀錄清單。"""
    prev = STATE_CASH                            # R-09：基期收盤全現金
    out = []
    for i, x in enumerate(exec_dates):
        rec = decide(x, prev, rows, unfetched, attest, as_of, t3_fixed, first=(i == 0), segment=segment)
        ev12, d12 = r12_exec(calendar or [], x, set(halt_days))
        rec['r12_event'] = '是' if ev12 else ''
        rec['r12_exec_date'] = d12
        out.append(rec)
        if rec['status'] == ST_DONE or rec['status'] == ST_R06:
            prev = rec['target_state']
        elif rec['status'] == ST_INCOMPLETE:
            prev = None
        # ST_PENDING：其後月份同樣待定（不前進）
        if rec['status'] == ST_PENDING:
            break
    return out


def h_sequence(ef15, calendar):
    """H 段（R-14）：執行月 2004-07～2007-11，x＝各月第 2 個市場交易日；不適用 R-05／R-06（修正值、非 PIT）。"""
    xs = [exec_date(calendar, ym) for ym in ym_range(H_FIRST_EXEC_MONTH, H_LAST_EXEC_MONTH)]
    return run_sequence(xs, ef15, segment='H', calendar=calendar)


# ---------------------------------------------------------------- 訊號帳（4.3；只追加）
KEY_FIELDS = ('x', 'L', 'L_minus_3', 'L_m1b_yoy', 'L_m2_yoy', 'L_release_date', 'L3_m1b_yoy', 'L3_m2_yoy', 'L3_release_date',
              'gap_L', 'gap_L3', 'margin', 'target_state', 'status')


def read_ledger(path):
    if not os.path.exists(path):
        return []
    with open(path, 'rb') as fh:
        raw = fh.read()
    rd = csv.reader(io.StringIO(raw.decode('utf-8'), newline=''))
    hdr = next(rd, None)
    if hdr != LEDGER_HEADER:
        raise Refuse('訊號帳表頭與本工具不符，拒絕追加：%r' % (hdr,))
    return [dict(zip(LEDGER_HEADER, r)) for r in rd if r]


def latest_by_x(ledger_rows):
    """訊號帳 → 每個執行日最後一列（補正列取代前面的「未完成」列）。依 x 排序。"""
    d = {}
    for r in ledger_rows:
        d[r['x']] = r
    return [d[k] for k in sorted(d)]


def append_ledger(path, recs, vintage_sha, tool_sha, now_utc=None):
    """依 4.3 只追加。回 (寫入列數, 訊息清單)。終局列與規則重算不符 → Refuse（不寫任何列）。"""
    old = read_ledger(path)
    now_utc = now_utc or datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    msgs, new = [], []
    # R-07：已入帳的初值不得改動
    seen = {}
    for i, r in enumerate(old):
        for t, dmk in (('L', 'L'), ('L3', 'L_minus_3')):
            if r.get('%s_m1b_yoy' % t):
                v = (r['%s_m1b_yoy' % t], r['%s_m2_yoy' % t], r['%s_release_date' % t])
                if r[dmk] in seen and seen[r[dmk]] != v:
                    raise Refuse('訊號帳內資料月 %s 初值前後不一（R-07）' % r[dmk])
                seen[r[dmk]] = v
    for rec in recs:
        for t, dmk in (('L', 'L'), ('L3', 'L_minus_3')):
            if rec.get('%s_m1b_yoy' % t) and rec[dmk] in seen:
                v = (rec['%s_m1b_yoy' % t], rec['%s_m2_yoy' % t], rec['%s_release_date' % t])
                if seen[rec[dmk]] != v:
                    raise Refuse('資料月 %s 初值與訊號帳既有值不同（帳 %s；vintage 表 %s）：R-07 初值公布後不改，須 MON 查明' %
                                 (rec[dmk], seen[rec[dmk]], v))
    for rec in recs:
        if rec['status'] == ST_PENDING:
            msgs.append('%s 待定，不寫帳：%s' % (rec['x'], rec['reason'])); continue
        prior = [(i, r) for i, r in enumerate(old) if r['x'] == rec['x']]
        if prior:
            i, last = prior[-1]
            if last['status'] in FINAL:
                if all(str(last.get(k, '')) == str(rec.get(k, '')) for k in KEY_FIELDS):
                    msgs.append('%s 已有終局列（帳第 %d 列），與重算相同，不重寫' % (rec['x'], i + 1)); continue
                raise Refuse('%s 帳上終局列（第 %d 列）與規則重算不符：%s → 依 4.3 以規則重算值為準，差異須由 MON 揭露；本工具不覆寫' %
                             (rec['x'], i + 1, {k: (last.get(k), rec.get(k)) for k in KEY_FIELDS if str(last.get(k, '')) != str(rec.get(k, ''))}))
            if last['status'] == rec['status'] and last['reason'] == rec['reason']:
                msgs.append('%s 仍為%s，與帳第 %d 列相同，不重寫' % (rec['x'], rec['status'], i + 1)); continue
            rec = dict(rec, supersedes_row=str(i + 1))
        row = dict(rec, recorded_utc=now_utc, vintage_sha256=vintage_sha, tool_sha256=tool_sha, prereg_sha256=PREREG_SHA256)
        new.append({k: row.get(k, '') for k in LEDGER_HEADER})
        msgs.append('%s 追加：%s %s' % (rec['x'], rec['status'], rec.get('target_state', '')))
    if new:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        exists = os.path.exists(path) and os.path.getsize(path) > 0
        if exists:
            with open(path, 'rb') as f:
                f.seek(-1, os.SEEK_END)
                if f.read(1) != b'\n':
                    raise Refuse('訊號帳末行未以換行結尾（可能被截斷），拒絕追加')
        with open(path, 'a', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=LEDGER_HEADER, lineterminator='\n')
            if not exists:
                w.writeheader()
            w.writerows(new)
    return len(new), msgs


# ---------------------------------------------------------------- CLI
def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='C4-B GAPUP 每月訊號（只算訊號，不算報酬）')
    ap.add_argument('--through', required=True, help='最後一個執行月 YYYY-MM（自 2027-01 起逐月重算）')
    ap.add_argument('--calendar', required=True, help='市場交易日曆（每行一個 ISO 日期）')
    ap.add_argument('--t3', required=True, choices=('fixed', 'not_fixed'), help='T3 狀態（D-055；D-060 已核准上線）')
    ap.add_argument('--vintage', default=DEFAULT_VINTAGE)
    ap.add_argument('--ledger', default=DEFAULT_LEDGER)
    ap.add_argument('--unfetched', default=None, help='snapshots/unfetched_events.jsonl')
    ap.add_argument('--attest', action='append', default=[], help='MON 認定，見 parse_attest')
    ap.add_argument('--halt-days', default=None, help='0050 停牌日（每行一個 ISO 日期）')
    ap.add_argument('--as-of', default=None, help='台北日期（預設今日）')
    ap.add_argument('--dry', action='store_true', help='只印不寫帳')
    a = ap.parse_args(argv)
    try:
        if not YM_RX.match(a.through) or a.through < F_FIRST_EXEC_MONTH:
            raise FormatError('--through 須為 %s 以後的 YYYY-MM' % F_FIRST_EXEC_MONTH)
        as_of = parse_date(a.as_of, '--as-of') if a.as_of else taipei_today()
        cal = load_calendar(a.calendar)
        halts = load_calendar(a.halt_days) if a.halt_days else []
        rows, vsha = load_vintage(a.vintage)
        unf = load_unfetched(a.unfetched)
        att = parse_attest(a.attest)
        xs = [exec_date(cal, ym) for ym in ym_range(F_FIRST_EXEC_MONTH, a.through)]
        recs = run_sequence(xs, rows, unf, att, as_of, a.t3 == 'fixed', halts, cal)
        for r in recs:
            print(json.dumps({k: r.get(k, '') for k in ('x', 'L', 'L_minus_3', 'gap_L', 'gap_L3', 'margin', 'status',
                                                      'target_state', 'trade', 'r12_event', 'reason', 'events')}, ensure_ascii=False))
        if not a.dry:
            n, msgs = append_ledger(a.ledger, recs, vsha, sha256_file(os.path.abspath(__file__)))
            for m in msgs:
                print(m)
    except (FormatError, Refuse) as e:
        print('拒跑：%s' % e, file=sys.stderr)
        return 1
    st = {r['status'] for r in recs}
    if ST_PENDING in st:
        return 3
    if ST_INCOMPLETE in st:
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
