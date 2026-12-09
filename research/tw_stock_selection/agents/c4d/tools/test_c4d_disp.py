#!/usr/bin/env python3
"""c4d_disp_fetch／c4d_disp_verify 單元測試（不發任何網路請求；假傳輸層；暫存目錄測完即刪）。
用法：python3 -I -B agents/c4d/tools/test_c4d_disp.py -v"""
import csv, datetime as dt, json, os, shutil, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import c4d_disp_fetch as F  # noqa: E402
import c4d_disp_verify as VF  # noqa: E402

TWSE_FIELDS = ['編號', '公布日期', '證券代號', '證券名稱', '累計', '處置條件', '處置起迄時間', '處置措施', '處置內容', '備註']
TPEX_FIELDS = ['編號', '公布日期', '證券代號', '證券名稱', '累計', '處置起訖時間', '處置原因', '處置內容', '收盤價', '本益比', '']


def twse_payload(start='20261201', rows=None):
    rows = rows if rows is not None else [
        ['1', '115/12/04', '8996', '高力', '3', '連續三次', '115/12/07～115/12/11', '第一次處置', '約每五分鐘撮合一次', ''],
        ['2', '115/12/02', '2330', '台積電', '1', '連續三次', '115/12/03～115/12/09', '第一次處置', '內容', '備註']]
    return {'stat': 'OK', 'date': start, 'title': '處置有價證券', 'fields': TWSE_FIELDS, 'data': rows, 'total': len(rows)}


def tpex_payload(start='2026/12/01'):
    rows = [[1, '115/12/01', '', '', '', '', '', '本日無處置資料', '', '', ''],
            [2, '115/12/04', '3441', '聯一光(../../mainboard/x?code=3441)', '2', '115/12/07 ~ 115/12/11', '連續三次(註)',
             '約每10分鐘撮合', '123.45', '30.1', '']]
    return {'stat': 'ok', 'tables': [{'title': f'處置期間為 {start}', 'date': start.replace('/', ''), 'fields': TPEX_FIELDS, 'data': rows}]}


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses); self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        code, body = self.responses.pop(0)
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False).encode()
        return dict(code=code, ctype='application/json', location='', body=body, rc=0, err='')


class FakeClock:
    def __init__(self):
        self.t = 1_000_000.0; self.slept = []

    def __call__(self):
        return self.t

    def sleep(self, d):
        self.slept.append(d); self.t += d


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='c4d_test_')

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def runner(self, responses):
        self.tr = FakeTransport(responses); self.clk = FakeClock()
        return F.Runner(self.d, transport=self.tr, clock=self.clk, sleep=self.clk.sleep)


class TestParse(unittest.TestCase):
    def test_twse_fields(self):
        rows = F.parse_payload('twse', twse_payload())
        self.assertEqual(len(rows), 2)
        r = [x for x in rows if x['code'] == '8996'][0]
        self.assertEqual((r['announce_date'], r['start_date'], r['end_date']), ('2026-12-04', '2026-12-07', '2026-12-11'))
        self.assertEqual(r['measure'], '第一次處置'); self.assertEqual(r['content'], '約每五分鐘撮合一次')
        self.assertEqual(set(r), set(F.OUT_COLS) - {'first_seen_utc', 'received_utc'})

    def test_tpex_drops_price_and_placeholder(self):
        rows = F.parse_payload('tpex', tpex_payload())
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r['name'], '聯一光'); self.assertEqual(r['reason'], '連續三次')
        self.assertEqual((r['start_date'], r['end_date']), ('2026-12-07', '2026-12-11'))
        self.assertEqual(r['measure'], '')                         # 回應沒有「處置措施」欄 → 空
        self.assertNotIn('123.45', json.dumps(r)); self.assertNotIn('30.1', json.dumps(r))

    def test_positional_fallback(self):
        p = twse_payload(); p.pop('fields')
        self.assertEqual(len(F.parse_payload('twse', p)), 2)

    def test_total_mismatch(self):
        p = twse_payload(); p['total'] = 5
        with self.assertRaises(F.ParseError):
            F.parse_payload('twse', p)

    def test_echo(self):
        self.assertTrue(F.echo_ok(['20261201'], dt.date(2026, 12, 1))[0])
        self.assertTrue(F.echo_ok(['處置期間為 115/12/01 ~ 115/12/31'], dt.date(2026, 12, 1))[0])
        self.assertFalse(F.echo_ok(['20261209'], dt.date(2026, 12, 1))[0])

    def test_roc(self):
        self.assertEqual(F.roc_to_iso('*115/02/29'), '')
        self.assertEqual(F.roc_to_iso('115/1/5'), '2026-01-05')


class TestCalendar(unittest.TestCase):
    def test_ahead_10bd_with_holidays(self):
        hol = {dt.date(2026, 12, 25)}
        s, e = F.query_range(dt.date(2026, 12, 18), 30, 10, hol)     # 週五
        self.assertEqual(s, dt.date(2026, 11, 18))
        self.assertEqual(e, dt.date(2027, 1, 4))                       # 21,22,23,24,(25 休),28,29,30,31,1/1,1/4 → 10 個營業日；1/1 未列休市
        s, e = F.query_range(dt.date(2026, 12, 18), 30, 10, hol | {dt.date(2027, 1, 1)})
        self.assertEqual(e, dt.date(2027, 1, 5))

    def test_needs_extra(self):
        hol = {dt.date(2026, 12, 25)}
        self.assertTrue(F.needs_extra(dt.date(2026, 12, 4), hol))     # 週五
        self.assertTrue(F.needs_extra(dt.date(2026, 12, 24), hol))    # 休市前一交易日
        self.assertFalse(F.needs_extra(dt.date(2026, 12, 8), hol))

    def test_holiday_file(self):
        d = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(d, '20261207'))
            with open(os.path.join(d, '20261207', 'twse_holidaySchedule_2027.json'), 'w') as fh:
                json.dump({'data': [['2027-01-01', '開國紀念日', ''], ['2027-01-04', '國曆新年開始交易日', ''],
                                    ['2027-02-02', '市場無交易，僅辦理結算交割作業。', '']]}, fh)
            hol, miss = F.load_holidays([2026, 2027], d)
            self.assertEqual(hol, {dt.date(2027, 1, 1), dt.date(2027, 2, 2)}); self.assertEqual(miss, [2026])
        finally:
            shutil.rmtree(d)


class TestRunner(Base):
    S, E = dt.date(2026, 12, 1), dt.date(2026, 12, 23)

    def test_ok_snapshot_sha_firstseen(self):
        R = self.runner([('200', twse_payload())])
        rc, rows = R.fetch_market('twse', self.S, self.E, {})
        self.assertEqual(rc, 0); self.assertEqual(len(rows), 2)
        self.assertIn('startDate=20261201&endDate=20261223', self.tr.urls[0])
        snaps = sorted(f for f in os.listdir(os.path.join(self.d, 'snapshots')) if f.endswith('.csv'))
        self.assertEqual(len(snaps), 1)
        p = os.path.join(self.d, 'snapshots', snaps[0])
        import hashlib
        self.assertEqual(open(p + '.sha256').read().split()[0], hashlib.sha256(open(p, 'rb').read()).hexdigest())
        hdr = next(csv.reader(open(p, encoding='utf-8')))
        self.assertEqual(hdr, F.OUT_COLS)
        run = [json.loads(x) for x in open(os.path.join(self.d, 'runs.jsonl'))][0]
        self.assertEqual(run['result'], '取得'); self.assertEqual(len(run['raw_sha256']), 64)

    def test_firstseen_not_overwritten_and_append_only(self):
        R = self.runner([('200', twse_payload()), ('200', twse_payload())])
        R.fetch_market('twse', self.S, self.E, {})
        fs1 = open(os.path.join(self.d, 'first_seen.csv')).read()
        self.clk.t += 100
        R.fetch_market('twse', self.S, self.E, {})
        self.assertEqual(open(os.path.join(self.d, 'first_seen.csv')).read(), fs1)
        snaps = [f for f in os.listdir(os.path.join(self.d, 'snapshots')) if f.endswith('.csv')]
        self.assertEqual(len(snaps), 2)
        self.assertEqual(len(open(os.path.join(self.d, 'SHA256SUMS')).read().splitlines()), 2)

    def test_gap_32s(self):
        R = self.runner([('200', twse_payload()), ('200', tpex_payload())])
        R.fetch_market('twse', self.S, self.E, {}); R.fetch_market('tpex', self.S, self.E, {})
        self.assertEqual(len(self.clk.slept), 1); self.assertGreaterEqual(self.clk.slept[0], 3.2 - 1e-9)

    def test_twse_307_blocked_no_retry(self):
        R = self.runner([('307', b'<html>security</html>')])
        rc, rows = R.fetch_market('twse', self.S, self.E, {})
        self.assertEqual((rc, rows), (3, None)); self.assertEqual(len(self.tr.urls), 1)
        un = [json.loads(x) for x in open(os.path.join(self.d, 'unfetched.jsonl'))]
        self.assertEqual(un[0]['result'], '未取得')
        self.assertEqual([f for f in os.listdir(os.path.join(self.d, 'snapshots'))], [])
        # 24 小時內再跑：不發請求
        rc2, _ = R.fetch_market('twse', self.S, self.E, {})
        self.assertEqual(rc2, 3); self.assertEqual(len(self.tr.urls), 1)

    def test_403_429_and_challenge(self):
        for code, body in (('403', b'x'), ('429', b'x'), ('200', '因為安全性考量'.encode())):
            self.tearDown(); self.setUp()
            R = self.runner([(code, body)])
            rc, _ = R.fetch_market('tpex', self.S, self.E, {})
            self.assertEqual(rc, 3, code)

    def test_cooldown_expiry_and_limit(self):
        R = self.runner([('200', twse_payload())])
        old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=25)).isoformat()
        R.register_block('www.twse.com.tw', old, '307')
        rc, _ = R.fetch_market('twse', self.S, self.E, {})                # 已滿 24 小時 → 可單次重試
        self.assertEqual(rc, 0)
        self.assertEqual(R.blocks()['www.twse.com.tw']['active'], [])     # 成功後移入 history
        for _ in range(4):
            R.register_block('www.twse.com.tw', old, '307')
        rc, _ = R.fetch_market('twse', self.S, self.E, {})
        self.assertEqual(rc, 3); self.assertEqual(len(self.tr.urls), 1)
        self.assertIn('上限', [json.loads(x) for x in open(os.path.join(self.d, 'unfetched.jsonl'))][-1]['reason'])

    def test_echo_mismatch_discarded(self):
        R = self.runner([('200', twse_payload(start='20261209'))])
        rc, _ = R.fetch_market('twse', self.S, self.E, {})
        self.assertEqual(rc, 2)

    def test_other_redirect_is_fail(self):
        R = self.runner([('302', b'')])
        self.assertEqual(R.fetch_market('tpex', self.S, self.E, {})[0], 2)

    def test_main_exit_code_and_two_markets(self):
        tr = FakeTransport([('307', b'x'), ('200', tpex_payload('2026/11/09'))])
        rc = F.main(['--out', self.d, '--asof', '2026-12-09'], transport=tr)
        self.assertEqual(rc, 3); self.assertEqual(len(tr.urls), 2)


class TestVerify(Base):
    def w(self, name, rows, hdr=('market', 'code', 'announce_date', 'start_date', 'end_date')):
        p = os.path.join(self.d, name)
        with open(p, 'w', newline='', encoding='utf-8') as f:
            c = csv.writer(f); c.writerow(hdr); c.writerows(rows)
        return p

    def test_pass_and_fail(self):
        rows = [('twse', '2330', '2026-12-02', '2026-12-03', '2026-12-09'), ('tpex', '3441', '2026-12-04', '2026-12-07', '2026-12-11')]
        a = self.w('a.csv', rows)
        b = self.w('b.csv', [(r[1], r[0], r[2], r[3], r[4]) for r in rows], hdr=('stock_id', 'market', 'announce_date', 'start_date', 'end_date'))
        self.assertEqual(VF.main(['--a', a, '--b', b, '--from', '2026-12-01', '--to', '2026-12-31']), 0)
        c = self.w('c.csv', [rows[0], ('tpex', '3441', '2026-12-04', '2026-12-07', '2026-12-12')])
        self.assertEqual(VF.main(['--a', a, '--b', c, '--from', '2026-12-01', '--to', '2026-12-31']), 1)
        d = self.w('d.csv', rows + [rows[1]])
        self.assertEqual(VF.main(['--a', a, '--b', d, '--from', '2026-12-01', '--to', '2026-12-31']), 1)   # 筆數不同
        self.assertEqual(VF.main(['--a', a, '--b', a, '--from', '2027-01-01', '--to', '2027-01-31']), 1)   # 無資料不算通過

    def test_date_window(self):
        a = self.w('a.csv', [('twse', '2330', '2026-11-30', '2026-12-01', '2026-12-05'), ('tpex', '1', '2026-12-02', '2026-12-03', '2026-12-09'),
                             ('twse', '2', '2026-12-02', '2026-12-03', '2026-12-09')])
        b = self.w('b.csv', [('tpex', '1', '2026-12-02', '2026-12-03', '2026-12-09'), ('twse', '2', '2026-12-02', '2026-12-03', '2026-12-09')])
        self.assertEqual(VF.main(['--a', a, '--b', b, '--from', '2026-12-01', '--to', '2026-12-31']), 0)

    def test_bad_input(self):
        a = self.w('a.csv', [('x', '1')], hdr=('foo', 'bar'))
        self.assertEqual(VF.main(['--a', a, '--b', a, '--from', '2026-12-01', '--to', '2026-12-31']), 2)


if __name__ == '__main__':
    unittest.main()
