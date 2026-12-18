"""MON 獨立邊界案例與完整日流程（假傳輸層、假時鐘；不連網；只寫 scratchpad）。
用法：python3 -B mon_edge.py <scratch tree 根> <raw 複本目錄> <工作目錄>
"""
import sys, os, json, csv, io, gzip, hashlib, shutil, socket, contextlib, datetime as dt

TREE, RAWC, WORK = sys.argv[1:4]
sys.path.insert(0, os.path.join(TREE, 'agents/c4d/tools'))


def _deny(*a, **k):
    raise OSError('MON: network denied')


socket.socket.connect = _deny
socket.create_connection = _deny
import c4d_disp_openapi as O   # noqa: E402  （scratch 複本，sha 與原檔相同）
import c4d_disp_fetch as F      # noqa: E402
import c4d_disp_verify_openapi as VO  # noqa: E402
assert O.__file__.startswith(TREE), O.__file__


class _NoSub:
    def run(self, *a, **k):
        raise RuntimeError('MON: subprocess 在流程測試中禁用（應走假傳輸層）')


O.subprocess = _NoSub()
HOL_DIR = os.path.join(TREE, 'raw/official/twse_holiday')
TPE = dt.timezone(dt.timedelta(hours=8))
RES = []


def check(name, cond, note=''):
    RES.append((name, bool(cond), note))
    print(('PASS ' if cond else 'FAIL ') + name + (('：' + note) if note else ''))


# ------------------------------------------------------------ 造資料
def cn(n):
    d = '〇一二三四五六七八九'
    if n < 10:
        return d[n]
    if n < 20:
        return '十' + (d[n % 10] if n % 10 else '')
    if n < 100:
        return d[n // 10] + '十' + (d[n % 10] if n % 10 else '')
    h, r = divmod(n, 100)
    s = d[h] + '百'
    if r == 0:
        return s
    if r < 10:
        return s + '零' + d[r]
    if r < 20:
        return s + '十' + (d[r % 10] if r % 10 else '')
    return s + cn(r)


def roc_parts(iso):
    y, m, d = map(int, iso.split('-'))
    return y - 1911, m, d


def tw_row(code, ann, s, e, nbd, cum='1', extra_reason='', name='測試甲'):
    ay, am, ad = roc_parts(ann); sy, sm, sd = roc_parts(s); ey, em, ed = roc_parts(e)
    det = (f'１處置原因：該有價證券之交易，連續三個營業日達本公司「公布注意交易資訊」標準。{extra_reason}\n'
           f'２處置期間：自民國{cn(sy)}年{cn(sm)}月{cn(sd)}日起至{cn(ey)}年{cn(em)}月{cn(ed)}日﹝{cn(nbd)}個營業日，如遇：ａ…〕。\n３處置措施：\nａ以人工管制之撮合終端機執行撮合作業。')
    return {'Number': '1', 'Date': f'{ay}{am:02d}{ad:02d}', 'Code': code, 'Name': name, 'NumberOfAnnouncement': cum,
            'ReasonsOfDisposition': '連續三次', 'DispositionPeriod': f'{sy}/{sm:02d}/{sd:02d}～{ey}/{em:02d}/{ed:02d}',
            'DispositionMeasures': '第一次處置', 'Detail': det, 'LinkInformation': ''}


def tp_row(code, ann, s, e, nbd, name='測試乙'):
    ay, am, ad = roc_parts(ann); sy, sm, sd = roc_parts(s); ey, em, ed = roc_parts(e)
    cond = (f'* 公布日期：{ay}/{am:02d}/{ad:02d}* 證券代號：{code}* 證券名稱：{name}股份有限公司* 處置原因：連續3個營業日達本中心「公布注意交易資訊」標準。'
            f'* 處置起訖期間：自{sy}年{sm}月{sd}日起{nbd}個營業日({sy}年{sm}月{sd}日至{ey}年{em}月{ed}日)，如遇：(1)…* 處置措施：(1)以人工管制')
    return {'Date': f'{ay}{am:02d}{ad:02d}', 'SecuritiesCompanyCode': code, 'CompanyName': name,
            'DispositionPeriod': f'{sy}{sm:02d}{sd:02d}~{ey}{em:02d}{ed:02d}', 'DispositionReasons': '連續3個營業日', 'DisposalCondition': cond}


def body(rows):
    return json.dumps(rows, ensure_ascii=False).encode('utf-8')


HOL, MISS = F.load_holidays(range(2009, 2029), HOL_DIR)

# ------------------------------------------------------------ 一、解析邊界
print('== 一、解析邊界（parse_openapi） ==')
# 1 跨年期間（2026-12-30～2027-01-06，01-01 休市 → 5 營業日）
rows, ex, info = O.parse_openapi('twse', body([tw_row('9901', '2026-12-29', '2026-12-30', '2027-01-06', 5)]), HOL, MISS)
check('E01 跨年期間（上市，中文數字全文）', rows[0]['start_date'] == '2026-12-30' and rows[0]['end_date'] == '2027-01-06' and ex[0]['xcheck'] == 'ok'
      and ex[0]['n_bd_text'] == 5, f'xcheck={ex[0]["xcheck"]} n_bd={ex[0]["n_bd_text"]}')
rows, ex, info = O.parse_openapi('tpex', body([tp_row('9902', '2026-12-29', '2026-12-30', '2027-01-06', 5)]), HOL, MISS)
check('E01b 跨年期間（上櫃）', (rows[0]['start_date'], rows[0]['end_date']) == ('2026-12-30', '2027-01-06') and ex[0]['xcheck'] == 'ok', ex[0]['xcheck'])
# 跨年且營業日數錯 → n_bd 不符旗標
rows, ex, info = O.parse_openapi('tpex', body([tp_row('9903', '2026-12-29', '2026-12-30', '2027-01-06', 6)]), HOL, MISS)
check('E01c 跨年期間營業日數與休市表不符 → mismatch:n_bd', 'mismatch:n_bd' in ex[0]['xcheck'], ex[0]['xcheck'])
# 2 民國 99→100 位數變化
rows, ex, info = O.parse_openapi('twse', body([tw_row('9904', '2010-12-30', '2010-12-31', '2011-01-06', 5)]), HOL, MISS)
check('E02 民國 99→100（上市：Date 6 位 991230、期間 99/12/31～100/01/06、全文 九十九→一百）',
      (rows[0]['announce_date'], rows[0]['start_date'], rows[0]['end_date']) == ('2010-12-30', '2010-12-31', '2011-01-06')
      and 'mismatch' not in ex[0]['xcheck'] and 'flag:calendar_missing' in ex[0]['xcheck'],
      f'xcheck={ex[0]["xcheck"]}（2010／2011 休市表缺 → 只標 calendar_missing，不推定）')
rows, ex, info = O.parse_openapi('tpex', body([tp_row('9905', '2010-12-30', '2010-12-31', '2011-01-06', 5)]), HOL, MISS)
check('E02b 民國 99→100（上櫃：991230、991231~1000106）', (rows[0]['announce_date'], rows[0]['end_date']) == ('2010-12-30', '2011-01-06')
      and 'mismatch' not in ex[0]['xcheck'], ex[0]['xcheck'])
def _try(f, a):
    try:
        f(a); return False
    except O.ParseError:
        return True
check('E02c 民國緊湊日期 6/7 位、不存在日期拒絕', O.roc_compact('1000101') == '2011-01-01' and O.roc_compact('991231') == '2010-12-31'
      and _try(O.roc_compact, '1151301') and _try(O.roc_compact, '11512') and _try(O.roc_compact, '1150230'))
check('E02d 中文數字 一百零五／一百十五／九十九／一百', [O.cn_num(x) for x in ('一百零五', '一百十五', '九十九', '一百', '十')] == [105, 115, 99, 100, 10])
# 4 重複列
r1 = tp_row('9906', '2026-12-29', '2026-12-30', '2027-01-06', 5)
rows, ex, info = O.parse_openapi('tpex', body([r1, dict(r1)]), HOL, MISS)
check('E04 重複列 → 去重保留 1 列、n_dup_rows=1', len(rows) == 1 and info['n_dup_rows'] == 1)
# 同代號不同期間（更正）兩鍵並存
r2 = tp_row('9906', '2026-12-29', '2026-12-30', '2027-01-07', 6)
rows, ex, info = O.parse_openapi('tpex', body([r1, r2]), HOL, MISS)
check('E04b 同代號不同迄日（更正）→ 兩鍵並存', len(rows) == 2 and info['n_dup_rows'] == 0)
# 5 空清單
rows, ex, info = O.parse_openapi('twse', b'[]', HOL, MISS)
check('E05 空清單 [] → ok 0 列', rows == [] and info['max_announce_date'] is None)
# 6 非 JSON／非陣列／BOM
check('E06 非 JSON → ParseError', _try(lambda b: O.parse_openapi('twse', b), b'<html>oops</html>'))
check('E06b JSON 物件非陣列 → ParseError', _try(lambda b: O.parse_openapi('twse', b), b'{"stat":"OK"}'))
check('E06c 列非物件 → ParseError', _try(lambda b: O.parse_openapi('twse', b), b'[["1","2"]]'))
rows, ex, info = O.parse_openapi('tpex', b'\xef\xbb\xbf' + body([r1]), HOL, MISS)
check('E06d UTF-8 BOM 可解析', len(rows) == 1)
# 7 欄位缺、佔位列
bad = dict(r1); bad.pop('DispositionPeriod')
check('E07 必要鍵缺（DispositionPeriod）→ 整份 ParseError（不落快照）', _try(lambda b: O.parse_openapi('tpex', b), body([r1, bad])))
ph = dict(r1, SecuritiesCompanyCode='')
rows, ex, info = O.parse_openapi('tpex', body([ph, r1]), HOL, MISS)
check('E07b 代號空字串佔位列 → 丟棄、其餘照收', len(rows) == 1 and info['n_placeholder'] == 1)
unk = dict(r1, ClosingPrice='12.3')
rows, ex, info = O.parse_openapi('tpex', body([unk]), HOL, MISS)
check('E07c 未知新鍵 → unknown_keys 記錄、照常解析、快照不含該欄', info['unknown_keys'] == ['ClosingPrice'] and 'ClosingPrice' not in rows[0])
sw = tp_row('9907', '2026-12-29', '2027-01-06', '2026-12-30', 5)
rows, ex, info = O.parse_openapi('tpex', body([sw]), HOL, MISS)
check('E07d 起日晚於迄日 → 照收、xcheck 含 start_gt_end（D-176 ②）', 'mismatch:start_gt_end' in ex[0]['xcheck'], ex[0]['xcheck'])
sup = tw_row('9908', '2026-12-29', '2026-12-30', '2027-01-06', 5, extra_reason='經監視業務督導 會報決議')
rows, ex, info = O.parse_openapi('twse', body([sup]), HOL, MISS)
check('E07e 督導會報字樣中間夾空白 → supervisory_hit=1（取嚴）', ex[0]['supervisory_hit'] == 1)
rows, ex, info = O.parse_openapi('twse', body([dict(tw_row('9909', '2026-12-29', '2026-12-30', '2027-01-06', 5), Detail='')]), HOL, MISS)
check('E07f 上市 Detail 空 → 照收、xcheck 標 detail_period_absent', 'detail_period_absent' in ex[0]['xcheck'], ex[0]['xcheck'])

# ------------------------------------------------------------ 二、流程（假傳輸層）
print('== 二、流程邊界（main＋假傳輸層、假時鐘） ==')


class World:
    def __init__(self):
        self.t = 0.0; self.resp = {}; self.calls = []

    def clock(self):
        return self.t

    def sleep(self, s):
        self.t += s

    def at(self, iso_tpe):
        self.t = dt.datetime.fromisoformat(iso_tpe).replace(tzinfo=TPE).timestamp()

    def transport(self, url):
        host = url.split('/')[2]
        self.calls.append((host, self.t))
        self.t += 1.0
        r = self.resp.get(host)
        if callable(r):
            r = r()
        return dict(dict(code='200', ctype='application/json; charset=utf-8', body=b'[]', rc=0, err='', headers={}), **(r or {}))


TW, TP = 'openapi.twse.com.tw', 'www.tpex.org.tw'


def new_out(name):
    d = os.path.join(WORK, name)
    shutil.rmtree(d, ignore_errors=True)
    O.main(['--out', d, '--init-mode', 'forward_openapi'])
    return d


def run(w, out, slot, when):
    w.at(when)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            rc = O.main(['--out', out, '--slot', slot], transport=w.transport, clock=w.clock, sleep=w.sleep, holiday_dir=HOL_DIR)
        except SystemExit as e:
            rc = ('SystemExit', str(e))
    return rc, buf.getvalue().strip()


def jl(out, name):
    p = os.path.join(out, name)
    return [json.loads(x) for x in open(p, encoding='utf-8')] if os.path.exists(p) else []


def cov(out):
    last = {}
    p = os.path.join(out, 'coverage.csv')
    if os.path.exists(p):
        for r in csv.DictReader(open(p, encoding='utf-8')):
            last[(r['market'], r['tpe_date'])] = r
    return last


real_tw = open(os.path.join(RAWC, '20261218T121922Z_twse_punish.json'), 'rb').read()
real_tp = open(os.path.join(RAWC, '20261218T121922Z_tpex_disposal.json'), 'rb').read()
J = lambda b: dict(body=b)

# 3 更正撤銷 → vanished
w = World(); out = new_out('e03_vanish')
a = tp_row('9911', '2026-12-28', '2026-12-29', '2027-01-05', 5); b_ = tp_row('9912', '2026-12-28', '2026-12-29', '2027-01-05', 5)
b_fix = tp_row('9912', '2026-12-28', '2026-12-29', '2027-01-04', 4)
w.resp = {TW: J(b'[]'), TP: J(body([a, b_]))}
run(w, out, '18:30', '2026-12-29T18:31:00')
w.resp = {TW: J(b'[]'), TP: J(body([b_fix]))}          # 9911 撤銷；9912 迄日更正
rc, msg = run(w, out, '21:30', '2026-12-29T21:31:00')
van = jl(out, 'vanished.jsonl')
check('E03 更正撤銷 → vanished 2 鍵（撤銷 1＋更正前舊鍵 1）、新鍵 1', len(van) == 2 and jl(out, 'runs.jsonl')[-1]['n_new_keys'] == 1, msg)

# 5b 空清單接在非空之後 → 全部記 vanished（API 異常回空時的放大效應）
w = World(); out = new_out('e05_empty_after')
w.resp = {TW: J(real_tw), TP: J(real_tp)}
run(w, out, '18:30', '2026-12-18T18:31:00')
w.resp = {TW: J(b'[]'), TP: J(b'[]')}
rc, msg = run(w, out, '21:30', '2026-12-18T21:31:00')
van = jl(out, 'vanished.jsonl'); last = jl(out, 'runs.jsonl')[-2:]
check('E05b 非空後突然回 [] → 照記 ok、所有迄日≥今日的鍵記 vanished、無任何「疑似異常」旗標',
      rc == 0 and all(r['status'] == 'ok' for r in last) and len(van) > 0, f'vanished={len(van)}；rc={rc}（MON：見報告 F-3）')

# 6 非 JSON（200 application/json）→ parse_error、raw 落檔、無快照
w = World(); out = new_out('e06_nonjson')
w.resp = {TW: dict(body=b'<html>maintenance</html>'), TP: J(real_tp)}
rc, msg = run(w, out, '18:30', '2026-12-18T18:31:00')
r0 = jl(out, 'runs.jsonl')[0]
check('E06e 200＋非 JSON → parse_error、原始回應落檔、不產生快照、另一站照常、結束碼 1',
      r0['status'] == 'parse_error' and r0['raw_path'] and os.path.exists(os.path.join(out, r0['raw_path'])) and not r0['snapshot']
      and jl(out, 'runs.jsonl')[1]['status'] == 'ok' and rc == 1, f'rc={rc}')
# 200 text/html → hard_blocked
w = World(); out = new_out('e06_html')
w.resp = {TW: dict(body=b'<html>x</html>', ctype='text/html'), TP: J(real_tp)}
rc, msg = run(w, out, '18:30', '2026-12-18T18:31:00')
check('E06f 200＋text/html → hard_blocked、結束碼 3', jl(out, 'runs.jsonl')[0]['status'] == 'hard_blocked' and rc == 3)

# 7 欄位缺 → 整份 parse_error
w = World(); out = new_out('e07_missing')
w.resp = {TW: J(real_tw), TP: J(body([a, bad]))}
rc, msg = run(w, out, '18:30', '2026-12-29T18:31:00')
check('E07g 一列缺必要鍵 → 該市場整份 parse_error、first_seen 不更新（其餘正常列也不收）',
      jl(out, 'runs.jsonl')[1]['status'] == 'parse_error' and not any('tpex' in x for x in open(os.path.join(out, 'first_seen.csv')).read().splitlines()[1:]))

# 8 內容與前窗相同、9 漏一窗、10 漏一整天、api_lag、stale 掩蓋
w = World(); out = new_out('e08_10_cov')
tw_d0 = body([tw_row('9921', '2026-12-28', '2026-12-29', '2027-01-05', 5)])
tp_d0 = body([tp_row('9931', '2026-12-28', '2026-12-29', '2027-01-05', 5)])
w.resp = {TW: J(tw_d0), TP: J(tp_d0)}
run(w, out, '18:30', '2026-12-28T18:31:00')
run(w, out, '21:30', '2026-12-28T21:31:00')                     # E08 內容相同
w.resp = {TW: dict(code='', rc=28, body=b''), TP: J(tp_d0)}     # E09 12-29 08:15 上市逾時
run(w, out, '08:15', '2026-12-29T08:16:00')
# 12-29：18:30 上市 fail、21:30 上市 ok（漏一窗）
w.resp = {TW: dict(code='500', body=b'err'), TP: J(tp_d0)}
run(w, out, '18:30', '2026-12-29T18:31:00')
w.resp = {TW: J(tw_d0), TP: J(tp_d0)}
run(w, out, '21:30', '2026-12-29T21:31:00')
# 12-30 全天未執行（漏一整天）；12-31 08:15 也未執行 → 12-30 窗 pit_gap
# 12-31 18:30 起恢復；上市「晚更新」：12-31 18:30、21:30 與 2027-01-04 08:15 內容不變（API 未更新），01-04 18:30 才出現 12-31 公告
tw_new = body([tw_row('9921', '2026-12-28', '2026-12-29', '2027-01-05', 5), tw_row('9922', '2026-12-31', '2027-01-04', '2027-01-08', 5)])
tp_new = body([tp_row('9931', '2026-12-28', '2026-12-29', '2027-01-05', 5), tp_row('9932', '2026-12-31', '2027-01-04', '2027-01-08', 5)])
w.resp = {TW: J(tw_d0), TP: J(tp_new)}
run(w, out, '18:30', '2026-12-31T18:31:00')
run(w, out, '21:30', '2026-12-31T21:31:00')
run(w, out, '08:15', '2027-01-04T08:16:00')
w.resp = {TW: J(tw_new), TP: J(tp_new)}
run(w, out, '18:30', '2027-01-04T18:31:00')
c = cov(out)
check('E08 內容與前一窗相同 → 照計 ok、same_as_prev＝true、unchanged.jsonl 有記錄、不判缺口',
      any(r.get('same_as_prev') for r in jl(out, 'runs.jsonl')) and len(jl(out, 'unchanged.jsonl')) > 0 and c[('twse', '2026-12-28')]['gap_type'] in ('none', 'thin'))
check('E09 漏一窗（12-28 窗 08:15 上市逾時）→ 其他時段 ok 即 pit_ok，gap_type none（n_ok 2）',
      c[('twse', '2026-12-28')]['pit_ok'] == '1' and c[('twse', '2026-12-28')]['slot_0815_next'] == 'fail' and c[('twse', '2026-12-28')]['gap_type'] == 'none')
check('E09b 12-29 窗：18:30 上市 5xx、21:30 ok、次日 08:15 未執行 → pit_ok、gap_type thin',
      c[('twse', '2026-12-29')]['gap_type'] == 'thin' and c[('twse', '2026-12-29')]['slot_0815_next'] == 'missing', str({k: c[('twse', '2026-12-29')][k] for k in ('slot_1830', 'slot_2130', 'slot_0815_next', 'gap_type')}))
check('E10 漏一整天（12-30 三時段皆無紀錄）→ 12-30 列 pit_gap、obs_gap_run 1（由後續執行補產生該列）',
      c[('twse', '2026-12-30')]['gap_type'] == 'pit_gap' and c[('twse', '2026-12-30')]['obs_gap_run'] == '1'
      and c[('tpex', '2026-12-30')]['gap_type'] == 'pit_gap', str({k: c[('twse', '2026-12-30')][k] for k in ('slot_1830', 'gap_type', 'obs_gap_run')}))
lag = jl(out, 'api_lag.jsonl')
check('E11 上市 API 晚更新：12-31 窗三份上市內容皆同前（pit_ok＝1、gap_type 非 pit_gap），12-31 公告到 01-04 18:30 才出現 → coverage 12-31 列 api_lag 1、gap_type 仍為 none',
      c[('twse', '2026-12-31')]['pit_ok'] == '1' and c[('twse', '2026-12-31')]['gap_type'] != 'pit_gap' and c[('twse', '2026-12-31')]['api_lag'] == '1'
      and any(x['market'] == 'twse' and x['announce_date'] == '2026-12-31' for x in lag),
      f'12-31 上市 gap_type={c[("twse", "2026-12-31")]["gap_type"]}、same_as_prev_window={c[("twse", "2026-12-31")]["same_as_prev_window"]}；'
      '事件實際未及收到，但 coverage 不記缺口（MON：見報告 F-2）')
fs = {tuple(r[:5]): r[5] for r in csv.reader(open(os.path.join(out, 'first_seen.csv')))}
k_tw = ('twse', '9922', '2026-12-31', '2027-01-04', '2027-01-08')
check('E11b 晚更新事件的 first_seen 晚於起日台北 09:00 → 依 U-07 為未及收到（規則端正確取嚴）',
      fs.get(k_tw, '9') > '2027-01-04T01:00:00Z', fs.get(k_tw))

# 12 3xx／403 即停、當日同站 0 請求、隔交易日恢復；另一站不受影響
w = World(); out = new_out('e12_block')
w.resp = {TW: dict(code='307', body=b''), TP: J(real_tp)}
rc1, _ = run(w, out, '18:30', '2026-12-29T18:31:00')
n_before = len(w.calls)
w.resp = {TW: J(real_tw), TP: J(real_tp)}
rc2, _ = run(w, out, '21:30', '2026-12-29T21:31:00')
tw_calls_2130 = [h for h, t in w.calls[n_before:] if h == TW]
rc3, _ = run(w, out, '08:15', '2026-12-30T08:16:00')
st = [(r['slot_key'], r['market'], r['status']) for r in jl(out, 'runs.jsonl')]
check('E12 證交所 307 → hard_blocked（rc 3）；同日 21:30 上市 0 請求記 blocked、上櫃照常；次一交易日 08:15 恢復',
      rc1 == 3 and not tw_calls_2130 and ('2026-12-29|21:30', 'twse', 'blocked') in st and ('2026-12-29|21:30', 'tpex', 'ok') in st
      and ('2026-12-30|08:15', 'twse', 'ok') in st, str(st))
w = World(); out = new_out('e12_403')
w.resp = {TW: dict(code='403', body=b'denied'), TP: J(real_tp)}
run(w, out, '18:30', '2026-12-29T18:31:00')
rc, msg = run(w, out, '18:30', '2026-12-30T18:31:00')
check('E12b 同站連續 2 個交易日 403 → 印「通知資料組與 MON」', '通知資料組與 MON' in msg and rc == 3, msg[-80:])
w = World(); out = new_out('e12_429')
w.resp = {TW: dict(code='429', body=b''), TP: dict(code='302', body=b'')}
rc, _ = run(w, out, '18:30', '2026-12-29T18:31:00')
check('E12c 429／302 → 兩站皆 hard_blocked、各只 1 次請求', rc == 3 and len(w.calls) == 2 and all(r['status'] == 'hard_blocked' for r in jl(out, 'runs.jsonl')))

# 13 間隔、時段窗、重複、非交易日、缺休市表
w = World(); out = new_out('e13_misc')
w.resp = {TW: J(real_tw), TP: J(real_tp)}
run(w, out, '18:30', '2026-12-29T18:31:00')
gaps = [w.calls[i + 1][1] - w.calls[i][1] for i in range(len(w.calls) - 1)]
rs = jl(out, 'runs.jsonl')
check('E13 相鄰請求開始間隔 ≥ 3.2 秒（runs gap_prev_start_s 亦 ≥ 3.2）', all(g >= 3.2 - 1e-6 for g in gaps) and rs[1]['gap_prev_start_s'] >= 3.2, f'{gaps} {rs[1]["gap_prev_start_s"]}')
n = len(w.calls)
rc, msg = run(w, out, '18:30', '2026-12-29T18:45:00')
check('E13b 同時段重複觸發 → refused_duplicate、0 請求、結束碼 3', len(w.calls) == n and rc == 3 and jl(out, 'runs.jsonl')[-1]['status'] == 'refused_duplicate')
rc, msg = run(w, out, '21:30', '2026-12-29T23:31:00')
check('E13c 時段窗外（21:30 時段於 23:31 執行）→ 拒絕、0 請求、不寫 runs', isinstance(rc, tuple) and len(w.calls) == n)
rc, msg = run(w, out, '08:15', '2026-12-29T08:14:59')
check('E13d 早於排定時刻 → 拒絕', isinstance(rc, tuple) and len(w.calls) == n)
nr = len(jl(out, 'runs.jsonl'))
rc, msg = run(w, out, '18:30', '2027-01-01T18:31:00')
check('E13e 非交易日（元旦）→ 結束碼 0、0 請求、不寫 runs', rc == 0 and len(w.calls) == n and len(jl(out, 'runs.jsonl')) == nr, msg)
rc, msg = run(w, out, '18:30', '2029-01-02T18:31:00')
check('E13f 缺當年休市表（2029）→ 結束碼 2、0 請求', rc == 2 and len(w.calls) == n, msg[:40])
rc, msg = run(w, out, '18:30', '2026-12-26T18:31:00')
check('E13g 週六 → 非交易日', rc == 0 and len(w.calls) == n)

# 14 快照不可覆寫：同毫秒時戳
w = World(); out = new_out('e14_overwrite')
w.resp = {TW: J(real_tw), TP: J(real_tp)}
run(w, out, '18:30', '2026-12-29T18:31:00')
snap = jl(out, 'runs.jsonl')[0]['snapshot']; sha0 = hashlib.sha256(open(os.path.join(out, snap), 'rb').read()).hexdigest()
R = O.Runner(out, 'forward_openapi', transport=w.transport, clock=w.clock, sleep=w.sleep, hol=HOL)
recv = F.parse_ts(jl(out, 'runs.jsonl')[0]['received_utc']).replace(microsecond=0)
ts_name = os.path.basename(snap).split('_')[0]
fake_recv = dt.datetime.strptime(ts_name[:15], '%Y%m%dT%H%M%S').replace(tzinfo=dt.timezone.utc, microsecond=int(ts_name[15:18]) * 1000)
try:
    R.write_snapshot('twse', [], fake_recv); ow = False
except SystemExit:
    ow = True
try:
    R.write_raw('twse', b'[]', fake_recv); owr = False
except SystemExit:
    owr = True
check('E14 同名快照／原始檔已存在 → 拒絕覆寫、原檔 sha 不變', ow and owr and hashlib.sha256(open(os.path.join(out, snap), 'rb').read()).hexdigest() == sha0)
g = gzip.compress(b'abc', mtime=0) == gzip.compress(b'abc', mtime=0)
check('E14b raw gz mtime=0 → 同內容同位元組', g)

# 15 挑戰頁字串誤判（合法 JSON 內含字串）
w = World(); out = new_out('e15_challenge_fp')
w.resp = {TW: J(body([tw_row('9941', '2026-12-28', '2026-12-29', '2027-01-05', 5, extra_reason='（基於市場安全性考量）')])), TP: J(real_tp)}
rc, _ = run(w, out, '18:30', '2026-12-29T18:31:00')
check('E15 合法 JSON 內文含「安全性考量」→ 工具判 hard_blocked（誤判；當日該站停止）', jl(out, 'runs.jsonl')[0]['status'] == 'hard_blocked',
      'MON：見報告 F-5（屬取嚴方向，但會造成整日 PIT 缺）')

# 16 寫入範圍：所有新檔都在 out 底下
allf = []
for root, ds, fs_ in os.walk(WORK):
    allf += [os.path.join(root, f) for f in fs_]
check('E16 流程測試所有產出都在工作目錄內', all(p.startswith(WORK) for p in allf), f'{len(allf)} 檔')

print('== 合計 ==', sum(1 for r in RES if r[1]), '/', len(RES), 'PASS')
json.dump(RES, open(os.path.join(WORK, '_edge_results.json'), 'w'), ensure_ascii=False, indent=1)
