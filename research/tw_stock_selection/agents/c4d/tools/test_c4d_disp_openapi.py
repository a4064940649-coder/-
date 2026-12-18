#!/usr/bin/env python3
"""c4d_disp_openapi 單元測試（**不發任何網路請求**：假傳輸層、假時鐘；fixture 為 agents/c4d/disp_openapi/raw/ 真實檔的暫存複本，
休市日檔亦為暫存複本；暫存目錄測完即刪；不讀寫原檔）。對應 OPENAPI_TOOL_SPEC 第八節 T1～T13 與邊界案例。
用法：python3 -I -B agents/c4d/tools/test_c4d_disp_openapi.py -v"""
import csv, datetime as dt, glob, gzip, hashlib, json, multiprocessing, os, shutil, sys, tempfile, time, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import c4d_disp_fetch as F  # noqa: E402
import c4d_disp_openapi as O  # noqa: E402



def _no_net(*a, **k):
    raise AssertionError('測試不得發出網路請求')


class _NoSubprocess:
    run = staticmethod(_no_net)


# 防呆：測試期間關掉真傳輸層與 subprocess（任何未注入假傳輸層的路徑都會直接失敗，不會連網）
_REAL_CURL = O.curl_transport        # 只供 D-176 ③(b) 參數測試在「假 subprocess」下呼叫（不執行 curl）
O.subprocess = _NoSubprocess()
O.curl_transport = _no_net
O.main.__defaults__ = (None, _no_net, time.time, time.sleep, O.HOLIDAY_DIR)
O.Runner.__init__.__defaults__ = (None, _no_net, time.time, time.sleep, None, ())
F.subprocess = _NoSubprocess()

UTC = dt.timezone.utc
SRC_RAW = os.path.join(O.C4D, 'disp_openapi', 'raw')
SRC_HOL = os.path.join(O.HOLIDAY_DIR, '20261207')
TW_HOST, TP_HOST = O.ENDPOINTS['twse'][0], O.ENDPOINTS['tpex'][0]
_FX = {}


def fixtures():
    """真實快照 → 暫存複本（只複製一次；原檔唯讀使用）。"""
    if not _FX:
        d = tempfile.mkdtemp(prefix='c4d_oa_fx_')
        for name in ('20261218T121922Z_twse_punish.json', '20261218T121922Z_tpex_disposal.json', '20261218T121922Z_twse_notice.json'):
            shutil.copy(os.path.join(SRC_RAW, name), os.path.join(d, name))
        _FX['dir'] = d
        for k, n in (('twse', 'twse_punish'), ('tpex', 'tpex_disposal'), ('notice', 'twse_notice')):
            with open(os.path.join(d, f'20261218T121922Z_{n}.json'), 'rb') as fh:
                _FX[k] = fh.read()
    return _FX


def tearDownModule():
    if _FX.get('dir'):
        shutil.rmtree(_FX['dir'], ignore_errors=True)


def holdir(years=(2026, 2027)):
    d = tempfile.mkdtemp(prefix='c4d_oa_hol_')
    os.makedirs(os.path.join(d, '20261207'))
    for y in years:
        shutil.copy(os.path.join(SRC_HOL, f'twse_holidaySchedule_{y}.json'), os.path.join(d, '20261207'))
    return d


# ---- 手造列
def cn(n):
    """int → 中文數字（測試用，0 < n < 200）。"""
    dg = '〇一二三四五六七八九'
    s = ''
    if n >= 100:
        s += '一百'; n -= 100
        if 0 < n < 10:
            return s + '零' + dg[n]
        if 10 <= n < 20:
            return s + '十' + (dg[n - 10] if n > 10 else '')
    if n >= 10:
        s += ('' if (n // 10 == 1 and not s) else dg[n // 10]) + '十'; n %= 10
    return s + (dg[n] if n else '')


def roc(d):
    return f'{d.year - 1911}/{d.month:02d}/{d.day:02d}'


def rocc(d):
    return f'{d.year - 1911}{d.month:02d}{d.day:02d}'


def tw_row(code, ann, s, e, nbd=5, detail=None, **kw):
    ann, s, e = map(dt.date.fromisoformat, (ann, s, e))
    if detail is None:
        detail = (f'１處置原因：該有價證券之交易，連續三個營業日達本公司「公布注意交易資訊」標準。\n２處置期間：自民國{cn(s.year - 1911)}年{cn(s.month)}月{cn(s.day)}日'
                  f'起至{cn(e.year - 1911)}年{cn(e.month)}月{cn(e.day)}日﹝{cn(nbd)}個營業日，如遇…〕。\n３處置措施：\nａ以人工管制之撮合終端機執行撮合作業。\n')
    r = dict(Number='1', Date=rocc(ann), Code=code, Name=f'測{code}', NumberOfAnnouncement='1', ReasonsOfDisposition='連續三次',
             DispositionPeriod=f'{roc(s)}～{roc(e)}', DispositionMeasures='第一次處置', Detail=detail, LinkInformation='x')
    r.update(kw)
    return r


def tp_row(code, ann, s, e, nbd=5, **kw):
    ann, s, e = map(dt.date.fromisoformat, (ann, s, e))
    y = lambda d: f'{d.year - 1911}年{d.month}月{d.day}日'
    cond = (f'* 公布日期：{roc(ann)}* 證券代號：{code}* 證券名稱：測{code}股份有限公司* 處置原因：連續3個營業日達本中心「公布注意交易資訊」標準。'
            f'* 處置起訖期間：自{y(s)}起{nbd}個營業日({y(s)}至{y(e)})，如遇：…。* 處置措施：(1)以人工管制之撮合終端機執行撮合作業。')
    r = dict(Date=rocc(ann), SecuritiesCompanyCode=code, CompanyName=f'測{code}', DispositionPeriod=f'{rocc(s)}~{rocc(e)}',
             DispositionReasons='連續3個營業日', DisposalCondition=cond)
    r.update(kw)
    return r


def J(rows):
    return json.dumps(rows, ensure_ascii=False).encode('utf-8')


def resp(code='200', body=b'[]', ctype='application/json', rc=0, headers=None):
    if isinstance(body, list):
        body = J(body)
    return dict(code=code, ctype=ctype, body=body, rc=rc, err='', headers=headers or {})


def rd(p, mode='r'):
    with open(p, mode, **({} if 'b' in mode else {'encoding': 'utf-8'})) as fh:
        return fh.read()


def jl(p):
    return [json.loads(x) for x in rd(p).splitlines() if x.strip()] if os.path.exists(p) else []


class FakeTransport:
    """依主機回應；每主機可給序列（用完改用 default）。記錄所有 URL（驗證白名單、請求數）。"""

    def __init__(self, seq=None, default=None):
        self.seq = {h: list(v) for h, v in (seq or {}).items()}
        self.default = default or {}
        self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        h = url.split('/')[2]
        if self.seq.get(h):
            return self.seq[h].pop(0)
        d = self.default.get(h, resp())
        return d() if callable(d) else d

    def n(self, host=None):
        return sum(1 for u in self.urls if host is None or u.split('/')[2] == host)


class FakeClock:
    def __init__(self):
        self.t = dt.datetime(2026, 12, 21, 10, 30, tzinfo=UTC).timestamp(); self.slept = []; self.starts = []

    def __call__(self):
        return self.t

    def sleep(self, d):
        self.slept.append(d); self.t += d

    def set(self, when):
        self.t = when.timestamp()


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='c4d_oa_test_')
        self.hd = holdir()
        self.clk = FakeClock()
        O.resolve_mode(self.d, O.MODE)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True); shutil.rmtree(self.hd, ignore_errors=True)

    def at(self, y, m, d, hh, mm, ss=0):
        self.clk.set(dt.datetime(y, m, d, hh, mm, ss, tzinfo=O.TPE))

    def main(self, args, tr):
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return O.main(['--out', self.d] + args, transport=tr, clock=self.clk, sleep=self.clk.sleep, holiday_dir=self.hd)

    def slot(self, tr, y, m, d, hh, mm, slot=None):
        self.at(y, m, d, hh, mm)
        return self.main(['--slot', slot or f'{hh:02d}:{mm:02d}'], tr)

    def runs(self):
        return jl(os.path.join(self.d, 'runs.jsonl'))

    def cov(self):
        p = os.path.join(self.d, 'coverage.csv')
        last = {}
        if os.path.exists(p):
            with open(p, encoding='utf-8') as fh:
                for r in csv.DictReader(fh):
                    last[(r['market'], r['tpe_date'])] = r
        return last


# ====================================================================== T1、T2、T3、解析邊界
class TestParseFixture(unittest.TestCase):
    def setUp(self):
        self.fx = fixtures()
        self.hol, self.miss = F.load_holidays([2026, 2027])

    def test_T1_fixture_counts_xcheck_and_keys(self):
        tw, twx, twi = O.parse_openapi('twse', self.fx['twse'], self.hol, self.miss)
        tp, tpx, tpi = O.parse_openapi('tpex', self.fx['tpex'], self.hol, self.miss)
        self.assertEqual((len(tw), len(tp)), (4, 21))
        self.assertTrue(all(e['xcheck'] == 'ok' for e in twx + tpx), [e for e in twx + tpx if e['xcheck'] != 'ok'])
        self.assertEqual(twi['n_xcheck_mismatch'] + tpi['n_xcheck_mismatch'], 0)
        self.assertEqual(twi['unknown_keys'] + tpi['unknown_keys'], [])
        k729 = [(r['announce_date'], r['start_date'], r['end_date']) for r in tp if r['code'] == '729186']
        self.assertEqual(sorted(k729), [('2026-12-11', '2026-12-14', '2026-12-18'), ('2026-12-16', '2026-12-17', '2026-12-23')])
        self.assertTrue(all(r['cumulative'] == '' for r in tp))
        self.assertTrue(all(r['cumulative'] == '1' for r in tw))
        r = [x for x in tw if x['code'] == '1795'][0]
        self.assertEqual((r['announce_date'], r['start_date'], r['end_date'], r['measure']), ('2026-12-17', '2026-12-18', '2026-12-24', '第一次處置'))
        self.assertEqual(r['reason'], '連續三次')
        e = [x for x in twx if x['code'] == '1795'][0]
        self.assertEqual(e['n_bd_text'], 5); self.assertIn('連續三個營業日', e['reason_full']); self.assertNotIn('處置期間', e['reason_full'])
        e = [x for x in tpx if x['code'] == '7717'][0]
        self.assertEqual(e['n_bd_text'], 7)                                      # 12/18～12/29，跨 12/25 休市
        self.assertEqual(e['name_full'], '英屬開曼群島商萊德光電(股)公司')
        x = [x for x in tp if x['code'] == '711809'][0]
        self.assertEqual(x['name'], '聖暉*永豐64購02')                            # "*" 原樣保留
        self.assertTrue(x['measure'].startswith('(1)以人工管制'))
        self.assertEqual(sum(e['supervisory_hit'] for e in twx + tpx), 0)
        self.assertEqual(set(tw[0]), set(O.OUT_COLS) - {'first_seen_utc', 'received_utc'})
        self.assertEqual(hashlib.sha256(self.fx['twse']).hexdigest(), 'cb7d6e30d7e4da9960f871d81c7435c4d3210c2e553016245d3f491b3eb62126')

    def test_notice_placeholder_is_zero_rows(self):
        rows, _, info = O.parse_openapi('twse', self.fx['notice'])
        self.assertEqual((rows, info['n_placeholder']), ([], 1))

    def test_T2_roc_compact_and_period(self):
        self.assertEqual(O.roc_compact('1151217'), '2026-12-17')
        self.assertEqual(O.roc_compact('991231'), '2010-12-31')
        for bad in ('1151301', '1150229', '115/12/17', '', '11512170', None):
            with self.assertRaises(O.ParseError, msg=bad):
                O.roc_compact(bad)
        self.assertEqual(O.split_period('twse', '115/12/18～115/12/24'), ('2026-12-18', '2026-12-24'))
        self.assertEqual(O.split_period('twse', '115/12/18 ~ 115/12/24'), ('2026-12-18', '2026-12-24'))
        self.assertEqual(O.split_period('tpex', '1151221~1151228'), ('2026-12-21', '2026-12-28'))
        for m, bad in (('twse', '115/12/18'), ('twse', '115/12/18～115/12/20～115/12/24'), ('tpex', '1151221'), ('tpex', '1151221~1151224~1151228'),
                       ('tpex', '115/12/21~115/12/28')):
            with self.assertRaises(O.ParseError, msg=bad):
                O.split_period(m, bad)

    def test_T3_cn_num(self):
        for s, n in (('一百十五', 115), ('十二', 12), ('二十四', 24), ('十', 10), ('三十一', 31), ('一百零五', 105), ('一一五', 115),
                     ('五', 5), ('一百十六', 116), ('７', 7)):
            self.assertEqual(O.cn_num(s), n, s)
        with self.assertRaises(ValueError):
            O.cn_num('十二a')
        for n in range(1, 130):
            self.assertEqual(O.cn_num(cn(n)), n)

    def test_cross_year_period(self):
        tw = [tw_row('2330', '2026-12-30', '2026-12-31', '2027-01-07', nbd=5)]
        tp = [tp_row('3441', '2026-12-30', '2026-12-31', '2027-01-07', nbd=5)]
        hol, miss = F.load_holidays([2026, 2027])
        for m, rows in (('twse', tw), ('tpex', tp)):
            r, x, _ = O.parse_openapi(m, J(rows), hol, miss)
            self.assertEqual((r[0]['start_date'], r[0]['end_date']), ('2026-12-31', '2027-01-07'))
            self.assertEqual(x[0]['xcheck'], 'ok', m)                         # 12/31、1/4～1/7＝5 營業日（1/1 休市）

    def test_cross_year_without_next_year_calendar_flags(self):
        hol, miss = F.load_holidays([2026, 2027], holiday_dir=os.path.join(tempfile.gettempdir(), 'nonexistent_c4d'))
        r, x, _ = O.parse_openapi('tpex', J([tp_row('3441', '2026-12-30', '2026-12-31', '2027-01-07')]), hol, miss)
        self.assertIn('flag:calendar_missing', x[0]['xcheck']); self.assertNotIn('mismatch', x[0]['xcheck'])

    def test_xcheck_mismatch_keeps_row_and_value(self):
        rows = [tw_row('2330', '2026-12-17', '2026-12-18', '2026-12-24', nbd=6),                  # 營業日數不符
                tw_row('2317', '2026-12-17', '2026-12-18', '2026-12-24', detail='沒有期間全文'),
                tp_row('3441', '2026-12-17', '2026-12-18', '2026-12-24', DispositionPeriod='1151218~1151225')]
        hol, miss = F.load_holidays([2026, 2027])
        r1, x1, i1 = O.parse_openapi('twse', J(rows[:2]), hol, miss)
        r2, x2, i2 = O.parse_openapi('tpex', J(rows[2:]), hol, miss)
        self.assertEqual(len(r1) + len(r2), 3)
        self.assertEqual({x['code']: x['xcheck'] for x in x1}, {'2330': 'mismatch:n_bd', '2317': 'mismatch:detail_period_absent'})
        self.assertIn('mismatch:cond_period', x2[0]['xcheck'])
        self.assertEqual(r2[0]['end_date'], '2026-12-25')                     # 以 DispositionPeriod 為準，不改值
        self.assertEqual(i1['n_xcheck_mismatch'] + i2['n_xcheck_mismatch'], 3)

    def test_same_day_effective_flag(self):
        _, x, _ = O.parse_openapi('twse', J([tw_row('2330', '2026-12-18', '2026-12-18', '2026-12-24')]))
        self.assertIn('flag:announce_ge_start', x[0]['xcheck'])

    def test_supervisory_any_field(self):
        hit = tw_row('2330', '2026-12-17', '2026-12-18', '2026-12-24', DispositionMeasures='經監視業務 督導會報決議')
        _, x, _ = O.parse_openapi('twse', J([hit]))
        self.assertEqual(x[0]['supervisory_hit'], 1)
        hit = tp_row('3441', '2026-12-17', '2026-12-18', '2026-12-24', DispositionReasons='監視業務督導會報')
        self.assertEqual(O.parse_openapi('tpex', J([hit]))[1][0]['supervisory_hit'], 1)

    def test_parse_errors(self):
        good = tw_row('2330', '2026-12-17', '2026-12-18', '2026-12-24')
        bad_cases = [b'<html>busy</html>', b'{"a":1}', b'"x"', J([1, 2]), J([{k: v for k, v in good.items() if k != 'DispositionPeriod'}]),
                     J([dict(good, Date='1151301')]), J([dict(good, DispositionPeriod='115/12/18')]), b'\xff\xfe', b'[{"Code":"1"']
        for b in bad_cases:
            with self.assertRaises(O.ParseError, msg=b[:30]):
                O.parse_openapi('twse', b)
        with self.assertRaises(O.ParseError):
            O.parse_openapi('tpex', J([{k: v for k, v in tp_row('3441', '2026-12-17', '2026-12-18', '2026-12-24').items() if k != 'CompanyName'}]))

    def test_duplicate_rows_and_unknown_keys(self):
        a = tw_row('2330', '2026-12-17', '2026-12-18', '2026-12-24', ClosingPrice='999.5')
        rows, x, info = O.parse_openapi('twse', J([a, dict(a), tw_row('2330', '2026-12-17', '2026-12-18', '2026-12-28', nbd=6)]))
        self.assertEqual((len(rows), info['n_dup_rows'], info['unknown_keys']), (2, 1, ['ClosingPrice']))
        self.assertNotIn('999.5', json.dumps(rows, ensure_ascii=False))       # 未知鍵照常解析但不進快照欄位

    def test_empty_list(self):
        self.assertEqual(O.parse_openapi('tpex', b'[]')[0], [])


# ====================================================================== 執行流程
class TestRun(Base):
    def ok_tr(self):
        fx = fixtures()
        return FakeTransport(default={TW_HOST: resp(body=fx['twse'], headers={'date': 'Mon, 21 Dec 2026 10:30:01 GMT', 'etag': '"abc"'}),
                                      TP_HOST: resp(body=fx['tpex'])})

    def test_ok_outputs_raw_snapshot_extra_firstseen(self):
        tr = self.ok_tr()
        self.assertEqual(self.slot(tr, 2026, 12, 21, 18, 30), 0)
        self.assertEqual(tr.urls, [O.ENDPOINTS['twse'][1], O.ENDPOINTS['tpex'][1]])       # 白名單、順序 twse → tpex
        runs = self.runs()
        self.assertEqual([r['status'] for r in runs], ['ok', 'ok'])
        for r in runs:
            self.assertEqual(list(r)[:len(O.RUN_FIELDS)], O.RUN_FIELDS)
            self.assertEqual((r['tool'], r['mode'], r['slot'], r['slot_key'], r['asof']), ('c4d_disp_openapi', O.MODE, '18:30', '2026-12-21|18:30', '2026-12-21'))
            self.assertEqual(r['tool_sha256'], O.tool_sha256())
            raw = os.path.join(self.d, r['raw_path'])
            body = gzip.decompress(rd(raw, 'rb'))
            self.assertEqual(hashlib.sha256(body).hexdigest(), r['raw_sha256'])
            lines = rd(raw + '.sha256').splitlines()
            self.assertEqual(lines[0].split()[0], r['raw_sha256']); self.assertEqual(lines[1].split()[0], hashlib.sha256(rd(raw, 'rb')).hexdigest())
            snap = os.path.join(self.d, r['snapshot'])
            self.assertEqual(hashlib.sha256(rd(snap, 'rb')).hexdigest(), r['snapshot_sha256'])
            self.assertTrue(os.path.exists(snap[:-4] + '.extra.csv.sha256'))
        self.assertEqual(runs[0]['hdr_etag'], '"abc"'); self.assertEqual((runs[0]['n_rows'], runs[1]['n_rows']), (4, 21))
        self.assertEqual(runs[1]['max_announce_date'], '2026-12-18')
        with open(os.path.join(self.d, 'first_seen.csv'), encoding='utf-8') as fh:
            self.assertEqual(len(list(csv.DictReader(fh))), 25)
        self.assertEqual(len(rd(os.path.join(self.d, 'SHA256SUMS')).splitlines()), 2)
        self.assertEqual(jl(os.path.join(self.d, 'unfetched.jsonl')), [])

    def test_T13_out_cols_identical(self):
        self.slot(self.ok_tr(), 2026, 12, 21, 18, 30)
        for r in self.runs():
            with open(os.path.join(self.d, r['snapshot']), encoding='utf-8') as fh:
                self.assertEqual(next(csv.reader(fh)), F.OUT_COLS)
            with open(os.path.join(self.d, r['snapshot'])[:-4] + '.extra.csv', encoding='utf-8') as fh:
                self.assertEqual(next(csv.reader(fh)), O.EXTRA_COLS)

    def test_set_cookie_not_stored(self):
        raw = 'HTTP/1.1 200 Connection established\r\n\r\nHTTP/2 200\r\ndate: X\r\nset-cookie: a=b\r\nETag: "e"\r\ncontent-type: application/json\r\n\r\n'
        h = O._parse_headers(raw)
        self.assertEqual(h, {'date': 'X', 'etag': '"e"', 'content-type': 'application/json'})

    def test_neutral_ua_no_redirect(self):
        self.assertNotIn('Mozilla', O.UA)
        src = rd(os.path.abspath(O.__file__))
        self.assertNotIn("'-L'", src); self.assertIn("'--proto', '=https'", src); self.assertIn("'--max-time', str(MAX_TIME_S)", src); self.assertEqual(O.MAX_TIME_S, 120)   # D-176 ③(b)

    def test_D176a_every_3xx_hard_stop_no_retry(self):
        """D-176 ③(a)：API 模式任何 3xx（含 307）即停、不重試；同時段只發 1 次，當日後續時段 0 請求。"""
        for code in ('300', '301', '302', '303', '304', '305', '307', '308', '399'):
            self.assertEqual(O.classify(resp(code, b''))[0], 'hard_blocked', code)
        tr = FakeTransport(seq={TW_HOST: [resp('307', b'')]}, default={TW_HOST: resp(body=fixtures()['twse']), TP_HOST: resp(body=fixtures()['tpex'])})
        self.assertEqual(self.slot(tr, 2026, 12, 21, 18, 30), 3)
        self.assertEqual(tr.n(TW_HOST), 1)                                       # 沒有同時段重試
        self.assertEqual(self.slot(tr, 2026, 12, 21, 21, 30), 3)
        self.assertEqual(tr.n(TW_HOST), 1)

    def test_D176b_curl_args_timeout_120(self):
        """D-176 ③(b)：實際組出的 curl 參數含 --max-time 120、不含 -L（以假 subprocess 擷取，不執行 curl）。"""
        seen = {}

        class _Cap:
            @staticmethod
            def run(args, **kw):
                seen['args'] = args
                class R:
                    stdout, stderr, returncode = '200\tapplication/json', '', 0
                return R()
        old = O.subprocess
        try:
            O.subprocess = _Cap()
            r = _REAL_CURL('https://openapi.twse.com.tw/v1/announcement/punish')
        finally:
            O.subprocess = old
        a = seen['args']
        self.assertEqual(a[a.index('--max-time') + 1], '120'); self.assertNotIn('-L', a); self.assertEqual(r['code'], '200')

    def test_T4_hard_block_variants(self):
        cases = [resp('307', b''), resp('302', b''), resp('403', b'x'), resp('429', b'x'), resp('200', b'<html>hi</html>', ctype='text/html; charset=utf-8'),
                 resp('200', '因為安全性考量'.encode()), resp('200', b'<title>Just a moment...</title>')]
        for c in cases:
            self.tearDown(); self.setUp()
            tr = FakeTransport(seq={TW_HOST: [c]}, default={TW_HOST: resp(body=fixtures()['twse']), TP_HOST: resp(body=fixtures()['tpex'])})
            self.assertEqual(self.slot(tr, 2026, 12, 21, 18, 30), 3, c['code'])
            self.assertEqual(self.runs()[0]['status'], 'hard_blocked')
            self.assertEqual(self.slot(tr, 2026, 12, 21, 21, 30), 3)
            self.assertEqual((tr.n(TW_HOST), tr.n(TP_HOST)), (1, 2), c)        # 上市當日不再請求；上櫃不受影響
            u = jl(os.path.join(self.d, 'unfetched.jsonl'))
            self.assertEqual((u[-1]['status'], u[-1]['requested']), ('blocked', False)); self.assertIn('hard_stop_today', u[-1]['reason'])
            self.assertEqual(self.slot(tr, 2026, 12, 22, 8, 15), 0)                # 次一交易日恢復
            self.assertEqual(tr.n(TW_HOST), 2)

    def test_T4_two_consecutive_days_notify(self):
        tr = FakeTransport(default={TW_HOST: resp('403', b'x'), TP_HOST: resp(body=b'[]')})
        self.assertEqual(self.slot(tr, 2026, 12, 21, 18, 30), 3)
        import io, contextlib
        buf = io.StringIO()
        self.at(2026, 12, 22, 8, 15)
        with contextlib.redirect_stdout(buf):
            self.assertEqual(O.main(['--out', self.d, '--slot', '08:15'], transport=tr, clock=self.clk, sleep=self.clk.sleep,
                                    holiday_dir=self.hd), 3)
        self.assertIn('通知資料組與 MON', buf.getvalue())

    def test_T5_fail_no_retry_next_slot_runs(self):
        for c in (resp('200', b'{"partial', rc=28), resp('500', b'err', ctype='text/html'), resp('404', b'x'), resp('200', b''), resp('', b'', rc=7)):
            self.tearDown(); self.setUp()
            tr = FakeTransport(seq={TP_HOST: [c]}, default={TW_HOST: resp(body=b'[]'), TP_HOST: resp(body=b'[]')})
            self.assertEqual(self.slot(tr, 2026, 12, 21, 18, 30), 2, c)
            r = self.runs()[1]
            self.assertEqual((r['market'], r['status'], r['raw_path']), ('tpex', 'fail', None))
            self.assertEqual(tr.n(TP_HOST), 1)                                       # 本時段不重試
            self.assertEqual(self.slot(tr, 2026, 12, 21, 21, 30), 0)
            self.assertEqual(tr.n(TP_HOST), 2)

    def test_T6_duplicate_window_nontrading_calendar(self):
        tr = self.ok_tr()
        self.slot(tr, 2026, 12, 21, 18, 30)
        self.assertEqual(self.slot(tr, 2026, 12, 21, 19, 10, slot='18:30'), 3)
        self.assertEqual(tr.n(), 2)
        self.assertEqual([r['status'] for r in self.runs()[2:]], ['refused_duplicate'] * 2)
        n = len(self.runs())
        for (y, m, d, hh, mm), s in (((2026, 12, 21, 20, 30), '18:30'), ((2026, 12, 21, 18, 29), '18:30'), ((2026, 12, 21, 23, 31), '21:30'),
                                     ((2026, 12, 22, 7, 0), '08:15'), ((2026, 12, 21, 21, 0), '21:30')):
            with self.assertRaises(SystemExit, msg=(hh, mm, s)):
                self.slot(tr, y, m, d, hh, mm, slot=s)
        for args in (['--slot', 'retry'], ['--slot', 'manual'], ['--slot', '23:30'], ['--slot', '18:30', '--asof', '2026-12-21'],
                     ['--slot', '18:30', '--start', '2026-12-01'], ['--slot', '18:30', '--lookback-days', '30'], ['--slot', '18:30', '--dump-dir', self.d], []):
            self.at(2026, 12, 22, 18, 30)
            with self.assertRaises(SystemExit, msg=args):
                self.main(args, tr)
        self.assertEqual(self.slot(tr, 2026, 12, 19, 18, 30), 0)                    # 週六
        self.assertEqual(self.slot(tr, 2026, 12, 25, 18, 30), 0)                    # 行憲紀念日休市
        self.assertEqual((tr.n(), len(self.runs())), (2, n))
        shutil.rmtree(self.hd); self.hd = holdir(years=(2026,))
        self.assertEqual(self.slot(tr, 2027, 1, 4, 18, 30), 2)                      # 缺當年休市表：拒絕、不推定
        self.assertEqual((tr.n(), len(self.runs())), (2, n))

    def test_daily_cap(self):
        tr = self.ok_tr()
        R = O.Runner(self.d, transport=tr, clock=self.clk, sleep=self.clk.sleep)
        for hh in (1, 2, 3):
            R.add_attempt(TW_HOST, dict(ts=O.iso(dt.datetime(2026, 12, 21, hh, tzinfo=UTC)), result='fail'))
        self.assertEqual(self.slot(tr, 2026, 12, 21, 18, 30), 3)
        self.assertEqual(tr.n(TW_HOST), 0)
        self.assertIn('daily_limit', jl(os.path.join(self.d, 'unfetched.jsonl'))[0]['reason'])

    def test_T7_gap_fake_clock(self):
        tr = self.ok_tr()
        self.slot(tr, 2026, 12, 21, 18, 30)
        self.assertEqual(len(self.clk.slept), 1); self.assertGreaterEqual(self.clk.slept[0], 3.2 - 1e-9)
        r = self.runs()
        self.assertGreaterEqual(r[1]['gap_prev_start_s'], 3.2 - 1e-6)

    def test_T8_vanished_and_correction(self):
        today_rows = [tp_row('1111', '2026-12-18', '2026-12-21', '2026-12-28'), tp_row('2222', '2026-12-11', '2026-12-14', '2026-12-18'),
                      tp_row('3333', '2026-12-18', '2026-12-21', '2026-12-28')]
        later = [tp_row('3333', '2026-12-18', '2026-12-21', '2026-12-29', nbd=6)]           # 1111 撤銷、3333 更正迄日、2222 自然下架
        tr = FakeTransport(seq={TP_HOST: [resp(body=today_rows), resp(body=later)]}, default={TW_HOST: resp(body=b'[]')})
        self.slot(tr, 2026, 12, 21, 18, 30); self.slot(tr, 2026, 12, 21, 21, 30)
        v = jl(os.path.join(self.d, 'vanished.jsonl'))
        self.assertEqual(sorted((x['key']['code'], x['key']['end_date']) for x in v), [('1111', '2026-12-28'), ('3333', '2026-12-28')])
        r = [x for x in self.runs() if x['market'] == 'tpex'][-1]
        self.assertEqual((r['n_vanished'], r['n_new_keys']), (2, 1))

    def test_T9_coverage_evening_fail_morning_ok_and_all_fail(self):
        tr = FakeTransport(seq={TW_HOST: [resp('500'), resp('500'), resp(body=b'[]')], TP_HOST: [resp('500'), resp('500'), resp('500')]},
                           default={TW_HOST: resp(body=b'[]'), TP_HOST: resp(body=b'[]')})
        self.slot(tr, 2026, 12, 21, 18, 30)
        c = self.cov()[('twse', '2026-12-21')]
        self.assertEqual((c['gap_type'], c['pit_ok']), ('pending', '0'))
        self.slot(tr, 2026, 12, 21, 21, 30); self.slot(tr, 2026, 12, 22, 8, 15)
        c = self.cov()
        tw, tp = c[('twse', '2026-12-21')], c[('tpex', '2026-12-21')]
        self.assertEqual((tw['slot_1830'], tw['slot_2130'], tw['slot_0815_next'], tw['pit_ok'], tw['n_ok_slots'], tw['gap_type']),
                         ('fail', 'fail', 'ok', '1', '1', 'thin'))
        self.assertEqual((tp['pit_ok'], tp['gap_type'], tp['obs_gap_run']), ('0', 'pit_gap', '1'))
        self.slot(tr, 2026, 12, 22, 18, 30); self.slot(tr, 2026, 12, 22, 21, 30); self.slot(tr, 2026, 12, 23, 8, 15)
        tw = self.cov()[('twse', '2026-12-22')]
        self.assertEqual((tw['gap_type'], tw['n_ok_slots']), ('none', '3'))

    def test_unchanged_content_across_windows_is_not_a_gap(self):
        """2026-12-18 晚上市 punish 20:19 與 23:51 本文相同：內容未變照計 ok、記 unchanged.jsonl 與 same_as_prev_window，不判漏窗。"""
        same = resp(body=fixtures()['twse'])
        tr = FakeTransport(default={TW_HOST: same, TP_HOST: resp(body=b'[]')})
        self.assertEqual(self.slot(tr, 2026, 12, 21, 18, 30), 0)
        self.assertEqual(self.slot(tr, 2026, 12, 21, 21, 30), 0)                   # 同窗相同
        self.assertEqual(self.slot(tr, 2026, 12, 22, 8, 15), 0)
        self.assertEqual(self.slot(tr, 2026, 12, 22, 18, 30), 0)                   # 跨窗相同
        self.slot(tr, 2026, 12, 23, 8, 15)
        tw = [r for r in self.runs() if r['market'] == 'twse']
        self.assertEqual([r['status'] for r in tw], ['ok'] * 5)
        self.assertEqual([r['same_as_prev'] for r in tw], [False, True, True, True, True])
        u = [x for x in jl(os.path.join(self.d, 'unchanged.jsonl')) if x['market'] == 'twse']
        self.assertEqual([(x['prev_window'], x['window'], x['cross_window']) for x in u],
                         [('2026-12-21', '2026-12-21', False), ('2026-12-21', '2026-12-21', False), ('2026-12-21', '2026-12-22', True),
                          ('2026-12-22', '2026-12-22', False)])
        c = self.cov()
        self.assertEqual((c[('twse', '2026-12-21')]['same_as_prev_window'], c[('twse', '2026-12-21')]['gap_type']), ('', 'none'))
        self.assertEqual((c[('twse', '2026-12-22')]['same_as_prev_window'], c[('twse', '2026-12-22')]['gap_type'],
                          c[('twse', '2026-12-22')]['pit_ok']), ('1', 'none', '1'))
        self.assertNotIn('pit_gap', {v['gap_type'] for v in c.values()})
        self.assertEqual(jl(os.path.join(self.d, 'unfetched.jsonl')), [])

    def test_T9_five_day_obs_gap_run(self):
        tr = FakeTransport(default={TW_HOST: resp('503'), TP_HOST: resp(body=b'[]')})
        days = [dt.date(2026, 12, 28), dt.date(2026, 12, 29), dt.date(2026, 12, 30), dt.date(2026, 12, 31), dt.date(2027, 1, 4)]
        nxt = days[1:] + [dt.date(2027, 1, 5)]
        for d, n in zip(days, nxt):
            self.slot(tr, d.year, d.month, d.day, 18, 30); self.slot(tr, d.year, d.month, d.day, 21, 30)
            self.slot(tr, n.year, n.month, n.day, 8, 15)
        c = self.cov()
        self.assertEqual([c[('twse', d.isoformat())]['obs_gap_run'] for d in days], ['1', '2', '3', '4', '5'])
        self.assertNotIn(('twse', '2027-01-01'), c)
        self.assertEqual(c[('tpex', '2027-01-04')]['gap_type'], 'none')
        self.assertEqual(c[('twse', '2026-12-31')]['slot_0815_next'], 'fail')     # 12/31 的次一交易日為 2027-01-04

    def test_T9_long_holiday_window(self):
        tr = FakeTransport(seq={TW_HOST: [resp('500'), resp('500')]}, default={TW_HOST: resp(body=b'[]'), TP_HOST: resp(body=b'[]')})
        self.slot(tr, 2027, 2, 1, 18, 30); self.slot(tr, 2027, 2, 1, 21, 30)
        for d in range(2, 11):
            self.assertEqual(self.slot(tr, 2027, 2, d, 8, 15), 0)                   # 長假：非交易日拒絕、不寫紀錄
        self.assertEqual(self.cov()[('twse', '2027-02-01')]['gap_type'], 'pending')
        self.slot(tr, 2027, 2, 11, 8, 15)
        c = self.cov()
        tw = c[('twse', '2027-02-01')]
        self.assertEqual((tw['slot_0815_next'], tw['pit_ok'], tw['gap_type']), ('ok', '1', 'thin'))
        self.assertFalse(any(k[1] in ('2027-02-0%d' % i for i in range(2, 10)) or k[1] == '2027-02-10' for k in c))

    def test_coverage_append_only(self):
        tr = self.ok_tr()
        self.slot(tr, 2026, 12, 21, 18, 30)
        p = os.path.join(self.d, 'coverage.csv')
        first = rd(p)
        self.slot(tr, 2026, 12, 21, 21, 30)
        self.assertTrue(rd(p).startswith(first))

    def test_T10_api_lag(self):
        k = tp_row('5555', '2026-12-21', '2026-12-22', '2026-12-28')
        early = tp_row('6666', '2026-12-18', '2026-12-21', '2026-12-25', nbd=4)
        tr = FakeTransport(seq={TP_HOST: [resp(body=[early]), resp(body=[early]), resp(body=[early, k])]}, default={TW_HOST: resp(body=b'[]')})
        self.slot(tr, 2026, 12, 21, 18, 30); self.slot(tr, 2026, 12, 21, 21, 30); self.slot(tr, 2026, 12, 22, 8, 15)
        r = [x for x in self.runs() if x['market'] == 'tpex']
        self.assertEqual([x['n_api_lag'] for x in r], [0, 0, 1])
        lag = jl(os.path.join(self.d, 'api_lag.jsonl'))
        self.assertEqual([x['key']['code'] for x in lag], ['5555'])
        self.assertEqual(self.cov()[('tpex', '2026-12-21')]['api_lag'], '1')

    def test_api_lag_not_when_prev_before_1830(self):
        prev = dt.datetime(2026, 12, 21, 10, 0, tzinfo=UTC)          # 台北 18:00
        self.assertEqual(O.api_lag_keys([dict(announce_date='2026-12-21')], prev), [])
        self.assertEqual(len(O.api_lag_keys([dict(announce_date='2026-12-18')], prev)), 1)
        self.assertEqual(O.api_lag_keys([dict(announce_date='2026-12-22')], prev), [])
        self.assertEqual(O.api_lag_keys([dict(announce_date='2026-12-21')], None), [])

    def test_T11_empty_and_unknown_keys(self):
        tr = FakeTransport(default={TW_HOST: resp(body=b'[]'), TP_HOST: resp(body=[tp_row('3441', '2026-12-18', '2026-12-21', '2026-12-25', nbd=4, NewField='x')])})
        self.assertEqual(self.slot(tr, 2026, 12, 21, 18, 30), 0)
        tw, tp = self.runs()
        self.assertEqual((tw['status'], tw['n_rows']), ('ok', 0))
        self.assertEqual(rd(os.path.join(self.d, tw['snapshot'])).splitlines(), [','.join(F.OUT_COLS)])
        self.assertEqual(tp['unknown_keys'], ['NewField'])

    def test_parse_error_raw_kept_no_snapshot(self):
        for body in (b'<!doctype x>not json', b'{"x":1}', J([{'Date': '1151218'}])):
            self.tearDown(); self.setUp()
            tr = FakeTransport(default={TW_HOST: resp(body=body), TP_HOST: resp(body=b'[]')})
            self.assertEqual(self.slot(tr, 2026, 12, 21, 18, 30), 1)
            r = self.runs()[0]
            self.assertEqual((r['status'], r['snapshot']), ('parse_error', None))
            self.assertEqual(gzip.decompress(rd(os.path.join(self.d, r['raw_path']), 'rb')), body)
            self.assertFalse(any('twse' in f for f in os.listdir(os.path.join(self.d, 'snapshots'))))
            self.assertEqual(jl(os.path.join(self.d, 'unfetched.jsonl'))[0]['status'], 'parse_error')
            fs = os.path.join(self.d, 'first_seen.csv')
            self.assertFalse(os.path.exists(fs) and 'twse' in rd(fs))

    def test_exit_code_max(self):
        tr = FakeTransport(default={TW_HOST: resp(body=b'not json'), TP_HOST: resp('500')})
        self.assertEqual(self.slot(tr, 2026, 12, 21, 18, 30), 2)
        self.tearDown(); self.setUp()
        tr = FakeTransport(default={TW_HOST: resp('429'), TP_HOST: resp(body=b'not json')})
        self.assertEqual(self.slot(tr, 2026, 12, 21, 18, 30), 3)

    def test_T12_no_overwrite_and_deterministic_gz(self):
        tr = self.ok_tr()
        R = O.Runner(self.d, transport=tr, clock=self.clk, sleep=self.clk.sleep)
        recv = dt.datetime(2026, 12, 21, 10, 30, tzinfo=UTC)
        rows = O.parse_openapi('twse', fixtures()['twse'])[0]
        R.write_snapshot('twse', rows, recv)
        fs = rd(os.path.join(self.d, 'first_seen.csv'))
        with self.assertRaises(SystemExit):
            R.write_snapshot('twse', rows[:1], recv)
        self.assertEqual(rd(os.path.join(self.d, 'first_seen.csv')), fs)
        p1 = R.write_raw('twse', fixtures()['twse'], recv)
        with self.assertRaises(SystemExit):
            R.write_raw('twse', b'other', recv)
        d2 = tempfile.mkdtemp(); O.resolve_mode(d2, O.MODE)
        try:
            p2 = O.Runner(d2, transport=tr).write_raw('twse', fixtures()['twse'], recv + dt.timedelta(seconds=7))
            self.assertEqual(hashlib.sha256(rd(os.path.join(self.d, p1), 'rb')).hexdigest(), hashlib.sha256(rd(os.path.join(d2, p2), 'rb')).hexdigest())
        finally:
            shutil.rmtree(d2)

    def test_mode_rules(self):
        d = tempfile.mkdtemp()
        try:
            with self.assertRaises(SystemExit):
                O.resolve_mode(d)
            with open(os.path.join(d, 'MODE'), 'w') as fh:
                fh.write('forward\n')                                                  # 舊工具目錄不可共用
            with self.assertRaises(SystemExit):
                O.resolve_mode(d)
            pipe = os.path.join(d, 'p')
            old = O.CANON_MODE
            O.CANON_MODE = {os.path.realpath(pipe): O.MODE}
            try:
                self.assertEqual(O.resolve_mode(pipe), O.MODE)
                with self.assertRaises(SystemExit):
                    O.resolve_mode(pipe, O.MODE)
            finally:
                O.CANON_MODE = old
        finally:
            shutil.rmtree(d)
        self.assertEqual(os.path.realpath(O.PIPELINE_DIR), os.path.realpath(os.path.join(O.C4D, 'disp_openapi_pipeline')))
        self.assertFalse(os.path.exists(O.PIPELINE_DIR))                               # 測試不得建立固定目錄

    def test_schedule_fn(self):
        t = lambda *a: dt.datetime(*a, tzinfo=O.TPE)
        c = O.forward_schedule_check
        self.assertIsNone(c('21:30', '2026-12-21', t(2026, 12, 21, 23, 29)))
        self.assertIsNotNone(c('21:30', '2026-12-21', t(2026, 12, 21, 23, 30)))
        self.assertIsNone(c('08:15', '2026-12-22', t(2026, 12, 22, 10, 14)))
        self.assertIsNotNone(c('08:15', '2026-12-21', t(2026, 12, 22, 8, 20)))         # 過去基準日
        self.assertIsNotNone(c('23:30', '2026-12-21', t(2026, 12, 21, 23, 31)))


# ====================================================================== 離線模式
class TestOffline(unittest.TestCase):
    def test_offline_cli_prints_counts_only(self):
        fx = fixtures()
        import io, contextlib
        buf = io.StringIO()
        files = [os.path.join(fx['dir'], '20261218T121922Z_twse_punish.json'), os.path.join(fx['dir'], '20261218T121922Z_tpex_disposal.json')]
        before = sorted(os.listdir(fx['dir']))
        with contextlib.redirect_stdout(buf):
            self.assertEqual(O.main(['--offline-parse'] + files, transport=None), 0)
        out = [json.loads(x) for x in buf.getvalue().splitlines()]
        self.assertEqual([(o['market'], o['n_rows'], o['n_xcheck_mismatch']) for o in out], [('twse', 4, 0), ('tpex', 21, 0)])
        self.assertNotIn('美時', buf.getvalue())                                     # 不印名單內容
        self.assertEqual(sorted(os.listdir(fx['dir'])), before)
        d = tempfile.mkdtemp()
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                O.main(['--offline-parse', files[1], '--dump-dir', d], transport=None)
            self.assertEqual(sorted(os.listdir(d)), ['20261218T121922Z_tpex_disposal.csv', '20261218T121922Z_tpex_disposal.extra.csv'])
        finally:
            shutil.rmtree(d)
        with self.assertRaises(SystemExit):
            O.main(['--offline-parse', files[0], '--dump-dir', O.PIPELINE_DIR])
        with self.assertRaises(SystemExit):
            O.main(['--offline-parse', files[0], '--out', O.PIPELINE_DIR])

    def test_offline_parse_error_rc1(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, 'x_twse_punish.json')
            with open(p, 'wb') as fh:
                fh.write(b'<html>')
            import io, contextlib
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(O.main(['--offline-parse', p]), 1)
        finally:
            shutil.rmtree(d)


# ====================================================================== T7：兩程序競爭鎖（真時鐘，約 3.3 秒）
def _child(out, q):
    R = O.Runner(out)
    with R.slot_lock() as info:
        q.put(info['start'])


class TestLockTwoProcesses(unittest.TestCase):
    def test_T7_two_processes(self):
        d = tempfile.mkdtemp()
        try:
            O.resolve_mode(d, O.MODE)
            ctx = multiprocessing.get_context('fork')
            q = ctx.Queue()
            ps = [ctx.Process(target=_child, args=(d, q)) for _ in range(2)]
            for p in ps:
                p.start()
            for p in ps:
                p.join(20)
            a, b = sorted([q.get(timeout=5), q.get(timeout=5)])
            self.assertGreaterEqual(b - a, 3.2 - 1e-3)
        finally:
            shutil.rmtree(d)


if __name__ == '__main__':
    unittest.main()
