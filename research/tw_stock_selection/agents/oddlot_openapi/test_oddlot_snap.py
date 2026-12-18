#!/usr/bin/env python3
"""oddlot_snap 單元測試（**不發任何網路請求**：假傳輸層、假時鐘；fixture 為 agents/c4d/disp_openapi/raw/ 盤後零股真實檔的暫存複本；
不讀寫原檔、不建立固定目錄）。用法：python3 -I -B agents/oddlot_openapi/test_oddlot_snap.py -v"""
import contextlib, csv, datetime as dt, gzip, hashlib, io, json, os, shutil, sys, tempfile, time, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oddlot_snap as S  # noqa: E402
F, O = S.F, S.O


def _no_net(*a, **k):
    raise AssertionError('測試不得發出網路請求')


S.curl_transport = _no_net
S.main.__defaults__ = (None, _no_net, time.time, time.sleep, F.HOLIDAY_DIR)
S.Runner.__init__.__defaults__ = (_no_net, time.time, time.sleep, None)

UTC = dt.timezone.utc
SRC = os.path.join(S.ROOT, 'agents', 'c4d', 'disp_openapi', 'raw', '20261218T122058Z_twse_oddlot_afterhours.json')
SRC_HOL = os.path.join(F.HOLIDAY_DIR, '20261207')


def resp(code='200', body=b'[]', ctype='application/json', rc=0, headers=None):
    if isinstance(body, list):
        body = json.dumps(body).encode()
    return dict(code=code, ctype=ctype, body=body, rc=rc, err='', headers=headers or {})


def rows(seed):
    return [dict(Code='2330', Name='x', TradeVolume='10', Transaction='1', TradeValue='100', TradePrice=str(seed), BestBidPrice='',
                 BestBidVolume='', BestAskPrice='', BestAskVolume=''),
            dict(Code='1101', Name='y', TradeVolume='', Transaction='', TradeValue='', TradePrice='', BestBidPrice='1', BestBidVolume='1',
                 BestAskPrice='', BestAskVolume='')]


class Tr:
    def __init__(self, seq=(), default=None):
        self.seq, self.default, self.urls = list(seq), default or resp(), []

    def __call__(self, url):
        self.urls.append(url)
        return self.seq.pop(0) if self.seq else self.default


class Clock:
    def __init__(self):
        self.t = 0.0; self.slept = []

    def __call__(self):
        return self.t

    def sleep(self, d):
        self.slept.append(d); self.t += d


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='oddlot_t_')
        self.hd = tempfile.mkdtemp(prefix='oddlot_hol_')
        os.makedirs(os.path.join(self.hd, '20261207'))
        for y in (2026, 2027):
            shutil.copy(os.path.join(SRC_HOL, f'twse_holidaySchedule_{y}.json'), os.path.join(self.hd, '20261207'))
        self.fx = os.path.join(self.hd, 'fx.json')
        shutil.copy(SRC, self.fx)
        self.clk = Clock()
        S.resolve_mode(self.d, S.MODE)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True); shutil.rmtree(self.hd, ignore_errors=True)

    def run_at(self, tr, y, m, d, hh, mm, slot=None):
        self.clk.t = dt.datetime(y, m, d, hh, mm, tzinfo=S.TPE).timestamp()
        with contextlib.redirect_stdout(io.StringIO()):
            return S.main(['--out', self.d, '--slot', slot or f'{hh:02d}:{mm:02d}'], transport=tr, clock=self.clk, sleep=self.clk.sleep,
                          holiday_dir=self.hd)

    def days(self):
        p = os.path.join(self.d, 'oddlot_days.csv')
        with open(p, encoding='utf-8') as fh:
            return list(csv.DictReader(fh))

    def runs(self):
        with open(os.path.join(self.d, 'runs.jsonl'), encoding='utf-8') as fh:
            return [json.loads(x) for x in fh]


class TestParse(Base):
    def test_fixture(self):
        with open(self.fx, 'rb') as fh:
            b = fh.read()
        self.assertEqual(S.parse_oddlot(b), dict(n_rows=1387, n_traded=1042, unknown_keys=[]))
        self.assertEqual(hashlib.sha256(b).hexdigest(), '3b6d37948317041678fa9da119ede1c94d97dce6d7a5b11e53cba73c3183da7b')

    def test_errors_and_edges(self):
        for b in (b'<html>', b'{"Code":"1"}', b'[1]', b'[{"Name":"x"}]'):
            with self.assertRaises(S.ParseError, msg=b):
                S.parse_oddlot(b)
        self.assertEqual(S.parse_oddlot(b'[]')['n_rows'], 0)
        self.assertEqual(S.parse_oddlot(json.dumps([dict(rows(1)[0], Extra='z')]).encode())['unknown_keys'], ['Extra'])


class TestRun(Base):
    def test_evening_candidate_then_morning_confirm_no_prices(self):
        with open(self.fx, 'rb') as fh:
            body = fh.read()
        tr = Tr(default=resp(body=body, headers={'last-modified': 'Mon, 21 Dec 2026 07:00:00 GMT', 'etag': '"e"'}))
        self.assertEqual(self.run_at(tr, 2026, 12, 21, 19, 5), 0)
        self.assertEqual(self.run_at(tr, 2026, 12, 22, 8, 52), 0)
        self.assertEqual(tr.urls, [S.URL, S.URL])
        d = self.days()
        self.assertEqual([(r['trade_date_candidate'], r['method'], r['status']) for r in d],
                         [('2026-12-21', 'evening', 'candidate'), ('2026-12-21', 'morning_confirm', 'confirmed_sha')])
        r = self.runs()[0]
        self.assertEqual((r['n_rows'], r['hdr_etag']), (1387, '"e"'))
        raw = os.path.join(self.d, r['raw_path'])
        with open(raw, 'rb') as fh:
            self.assertEqual(gzip.decompress(fh.read()), body)
        txt = ''
        for n in ('runs.jsonl', 'oddlot_days.csv'):
            with open(os.path.join(self.d, n), encoding='utf-8') as fh:
                txt += fh.read()
        self.assertNotIn('TradePrice', txt); self.assertNotIn('11.0700', txt)      # 紀錄檔不含價格

    def test_stale_and_changed_overnight_and_late_update(self):
        tr = Tr(seq=[resp(body=rows(1)), resp(body=rows(2)),                      # 12/21 晚 candidate；12/22 早 changed_overnight
                     resp(body=rows(2)), resp(body=rows(3)),                      # 12/22 晚與前一指派日同 → stale；12/23 早 新值 → late_update candidate
                     resp(body=rows(4), headers={'last-modified': 'Wed, 23 Dec 2026 05:00:00 GMT'})])  # 12/23 晚 LM 早於 14:30 → stale
        self.run_at(tr, 2026, 12, 21, 19, 5); self.run_at(tr, 2026, 12, 22, 8, 52)
        self.run_at(tr, 2026, 12, 22, 19, 5); self.run_at(tr, 2026, 12, 23, 8, 52)
        self.run_at(tr, 2026, 12, 23, 19, 5)
        got = [(r['trade_date_candidate'], r['method'], r['status']) for r in self.days()]
        self.assertEqual(got, [('2026-12-21', 'evening', 'candidate'), ('2026-12-21', 'morning_confirm', 'changed_overnight'),
                               ('2026-12-22', 'evening', 'stale'), ('2026-12-22', 'morning_late_update', 'candidate'),
                               ('2026-12-23', 'evening', 'stale')])

    def test_morning_after_holiday_points_to_last_trading_day(self):
        tr = Tr(default=resp(body=rows(1)))
        self.run_at(tr, 2026, 12, 24, 19, 5)
        self.assertEqual(self.run_at(tr, 2026, 12, 25, 8, 52), 0)                   # 休市：拒絕、不寫紀錄
        self.run_at(tr, 2026, 12, 28, 8, 52)
        self.assertEqual([(r['trade_date_candidate'], r['status']) for r in self.days()], [('2026-12-24', 'candidate'), ('2026-12-24', 'confirmed_sha')])
        self.assertEqual(len(tr.urls), 2)

    def test_rules_block_fail_dup_window(self):
        tr = Tr(seq=[resp('307', b'')], default=resp(body=rows(1)))
        self.assertEqual(self.run_at(tr, 2026, 12, 21, 19, 5), 3)
        self.assertEqual(self.run_at(tr, 2026, 12, 21, 19, 5), 3)                   # 重複時段
        self.assertEqual(len(tr.urls), 1)
        self.assertEqual(self.run_at(tr, 2026, 12, 22, 8, 52), 0)                   # 次日恢復
        tr2 = Tr(seq=[resp('500')])
        self.assertEqual(self.run_at(tr2, 2026, 12, 22, 19, 5), 2)
        self.assertEqual(len(tr2.urls), 1)
        st = [r['status'] for r in self.runs()]
        self.assertEqual(st, ['hard_blocked', 'refused_duplicate', 'ok', 'fail'])
        for hh, mm, slot in ((21, 6, '19:05'), (8, 51, '08:52'), (18, 30, '18:30')):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                self.run_at(tr, 2026, 12, 23, hh, mm, slot)

    def test_gap_and_parse_error(self):
        tr = Tr(seq=[resp(body=b'nope'), resp(body=rows(1))])
        self.assertEqual(self.run_at(tr, 2026, 12, 21, 19, 5), 1)
        r = self.runs()[0]
        self.assertEqual(r['status'], 'parse_error'); self.assertTrue(os.path.exists(os.path.join(self.d, r['raw_path'])))
        self.assertFalse(os.path.exists(os.path.join(self.d, 'oddlot_days.csv')))
        self.clk.t = 0
        self.run_at(tr, 2026, 12, 22, 8, 52)
        self.assertEqual(self.clk.slept, [])                                         # 時鐘相隔遠，不需等待
        R = S.Runner(self.d, transport=Tr(), clock=self.clk, sleep=self.clk.sleep)
        with R.slot_lock():
            pass
        with R.slot_lock():
            pass
        self.assertGreaterEqual(self.clk.slept[-1], 3.2 - 1e-9)

    def test_register_legacy_once(self):
        with contextlib.redirect_stdout(io.StringIO()):
            S.main(['--out', self.d, '--register-legacy', self.fx, '--legacy-date', '2026-12-18'])
        d = self.days()[0]
        self.assertEqual((d['trade_date_candidate'], d['status'], d['method']), ('2026-12-18', 'unresolved', 'evening'))
        with self.assertRaises(SystemExit):
            S.main(['--out', self.d, '--register-legacy', self.fx, '--legacy-date', '2026-12-18'])

    def test_mode_and_canonical_untouched(self):
        d = tempfile.mkdtemp()
        try:
            with self.assertRaises(SystemExit):
                S.Runner(d)
        finally:
            shutil.rmtree(d)
        self.assertFalse(os.path.exists(S.PIPELINE_DIR))


class TestPriceBand(unittest.TestCase):
    def test_confirmed_and_ambiguous(self):
        ref = {'2330': 100.0, '1101': 50.0, '0050': 100.0}
        ct, cp = {'2330': 101.0, '1101': 50.5, '0050': 1.0}, {'2330': 95.0, '1101': 48.0, '0050': 1.0}
        st, s = S.price_band_check([('2330', '100.5'), ('1101', '50.5'), ('0050', '999'), ('2330x', '1')], ref, ct, cp)
        self.assertEqual((st, s['n']), ('confirmed', 2))                            # ETF 與非四位代號不計
        st, _ = S.price_band_check([('2330', '96.0'), ('1101', '48.0')], ref, ct, cp)  # 較接近 T−1 收盤
        self.assertEqual(st, 'ambiguous')
        st, s = S.price_band_check([('2330', '120.0')], ref, ct, cp)                  # 超出漲停
        self.assertEqual((st, s['out_ratio']), ('ambiguous', 1.0))
        self.assertEqual(S.price_band_check([], ref, ct, cp)[0], 'ambiguous')
        self.assertEqual(S.tick(9.99), 0.01); self.assertEqual(S.tick(1500), 5.0)


if __name__ == '__main__':
    unittest.main()
