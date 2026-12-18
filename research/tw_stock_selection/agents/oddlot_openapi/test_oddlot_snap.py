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
_NO_DIR = os.path.join(tempfile.gettempdir(), 'oddlot_test_nonexistent_daily')
S.main.__defaults__ = (None, _no_net, time.time, time.sleep, F.HOLIDAY_DIR, _NO_DIR, _NO_DIR, _no_net)   # 測試預設不讀真日 K、不呼叫 git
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


class TestDateCheck(Base):
    """D-176 ④：date_check 接本機日 K（測試用暫存 parquet／假 git，不讀寫原檔）。"""
    T, TP = '2026-12-21', '2026-12-18'

    def setUp(self):
        super().setUp()
        self.dd = tempfile.mkdtemp(prefix='oddlot_daily_')

    def tearDown(self):
        super().tearDown(); shutil.rmtree(self.dd, ignore_errors=True)

    def write_parquet(self, days, parts_sha=True, bad_sha=False):
        """days＝{日期: [(code, market, close, change)]} → <dd>/<年>/<年-月>.parquet（＋_parts.tsv）。"""
        import pyarrow as pa, pyarrow.parquet as pq
        by = {}
        for d, rows in days.items():
            for code, m, c, ch in rows:
                by.setdefault(d[:7], []).append((dt.date.fromisoformat(d), code, m, c, ch))
        for ym, rows in by.items():
            os.makedirs(os.path.join(self.dd, ym[:4]), exist_ok=True)
            path = os.path.join(self.dd, ym[:4], f'{ym}.parquet')
            t = pa.table({'date': [r[0] for r in rows], 'code': [r[1] for r in rows], 'market': [r[2] for r in rows],
                          'close': [r[3] for r in rows], 'change': [r[4] for r in rows]})
            pq.write_table(t, path)
            if parts_sha:
                with open(path, 'rb') as fh:
                    h = hashlib.sha256(fh.read()).hexdigest()
                with open(os.path.join(self.dd, ym[:4], '_parts.tsv'), 'a') as fh:
                    fh.write(f'{ym}.parquet\t{len(rows)}\tx\ty\t{"0" * 64 if bad_sha else h}\t0\n')

    def k(self, ct=(101.0, 50.5), cp=(95.0, 48.0)):
        """T：2330 收 101 漲 1（參考 100）、1101 收 50.5 漲 0.5（參考 50）；T−1 收 95、48；另一上櫃列不得使用。"""
        return {self.T: [('2330', 'twse', ct[0], ct[0] - 100.0), ('1101', 'twse', ct[1], ct[1] - 50.0), ('6488', 'tpex', 300.0, 1.0)],
                self.TP: [('2330', 'twse', cp[0], 0.5), ('1101', 'twse', cp[1], 0.1)]}

    def evening(self, prices, when=(2026, 12, 21)):
        body = [dict(rows(1)[0], Code='2330', TradePrice=prices[0]), dict(rows(1)[0], Code='1101', TradePrice=prices[1])]
        tr = Tr(default=resp(body=body))
        self.assertEqual(self.run_at(tr, *when, 19, 5), 0)

    def dc(self, *extra, git_run=None, dd=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = S.main(['--out', self.d, '--date-check', *extra], clock=self.clk, sleep=self.clk.sleep, holiday_dir=self.hd,
                        daily_dir=dd or self.dd, clone=_NO_DIR, git_run=git_run or _no_net)
        return rc, out.getvalue()

    def test_confirmed_from_parquet_no_prices_written(self):
        self.write_parquet(self.k())
        self.evening(('100.5', '50.5'))
        rc, out = self.dc()
        self.assertEqual(rc, 0, out)
        last = self.days()[-1]
        self.assertEqual((last['trade_date_candidate'], last['method'], last['status']), (self.T, 'date_check', 'confirmed'))
        note = json.loads(last['note'])
        self.assertEqual((note['n'], note['out_ratio'], note['source'], note['prev_trade_date']), (2, 0.0, 'T:parquet,T-1:parquet', self.TP))
        self.assertEqual(last['snapshot'], self.days()[0]['snapshot'])
        with open(os.path.join(self.d, 'oddlot_days.csv'), encoding='utf-8') as fh:
            saved = fh.read()
        for txt in (out, saved):
            for price in ('100.5', '50.5', '101.0', '95.0'):
                self.assertNotIn(price, txt)                                          # 不輸出任何價格
        rc, out = self.dc()                                                            # 已 confirmed → 不再核對、不追加
        self.assertEqual(len(self.days()), 2); self.assertIn('核對 0 日', out)

    def test_ambiguous_when_closer_to_prev_close(self):
        self.write_parquet(self.k())
        self.evening(('95.5', '48.0'))
        self.dc()
        self.assertEqual(self.days()[-1]['status'], 'ambiguous')

    def test_missing_daily_no_row_no_inference(self):
        self.write_parquet({self.TP: self.k()[self.TP]})                              # 只有 T−1
        self.evening(('100.5', '50.5'))
        rc, out = self.dc()
        self.assertEqual(rc, 0); self.assertIn('日 K 缺', out)
        self.assertEqual([r['status'] for r in self.days()], ['candidate'])

    def test_parts_sha_mismatch_treated_as_missing(self):
        self.write_parquet(self.k(), bad_sha=True)
        self.evening(('100.5', '50.5'))
        rc, out = self.dc()
        self.assertIn('日 K 缺', out); self.assertEqual(len(self.days()), 1)

    def test_git_fallback_readonly_args(self):
        """parquet 不在 → 上游 clone 以 git cat-file 讀；檢查指令與環境（不補抓、不寫鎖）；假 git 不執行任何 git。"""
        calls = []
        k = self.k()

        def fake(cmd, **kw):
            calls.append((cmd, kw.get('env', {})))
            day = cmd[-1].split('/')[-1][:-4]
            class R:
                returncode, stdout = (0, ('key,date,stock_id,name,market,open,high,low,close,volume,amount,change\n' + ''.join(
                    f'{day}_{c},{day},{c},n,{m},1,1,1,{cl},1,1,{ch}\n' for c, m, cl, ch in k.get(day, []))).encode()) if day in k else (128, b'')
            return R()
        clone = tempfile.mkdtemp(prefix='oddlot_clone_')
        try:
            self.evening(('100.5', '50.5'))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = S.main(['--out', self.d, '--date-check'], clock=self.clk, holiday_dir=self.hd, daily_dir=_NO_DIR, clone=clone, git_run=fake)
        finally:
            shutil.rmtree(clone)
        self.assertEqual((rc, self.days()[-1]['status']), (0, 'confirmed'), out.getvalue())
        self.assertIn('T:git,T-1:git', self.days()[-1]['note'])
        for cmd, env in calls:
            self.assertEqual(cmd[:2], ['git', '--no-optional-locks']); self.assertIn('cat-file', cmd)
            self.assertEqual((env.get('GIT_NO_LAZY_FETCH'), env.get('GIT_OPTIONAL_LOCKS')), ('1', '0'))
            for bad in ('fetch', 'checkout', 'reset', 'update-ref', 'pull', 'gc'):
                self.assertNotIn(bad, cmd)
        self.assertEqual(sorted(c[0][-1].split('/')[-1] for c in calls), ['2026-12-18.csv', '2026-12-21.csv'])

    def test_changed_overnight_picks_the_confirmed_snapshot(self):
        self.write_parquet(self.k())
        b1 = [dict(rows(1)[0], Code='2330', TradePrice='95.5'), dict(rows(1)[0], Code='1101', TradePrice='48.0')]   # 晚間：像 T−1
        b2 = [dict(rows(1)[0], Code='2330', TradePrice='100.5'), dict(rows(1)[0], Code='1101', TradePrice='50.5')]  # 早上：像 T
        tr = Tr(seq=[resp(body=b1), resp(body=b2)])
        self.run_at(tr, 2026, 12, 21, 19, 5); self.run_at(tr, 2026, 12, 22, 8, 52)
        self.assertEqual(self.days()[-1]['status'], 'changed_overnight')
        self.dc()
        last = self.days()[-1]
        self.assertEqual((last['status'], last['snapshot']), ('confirmed', self.days()[1]['snapshot']))
        self.assertEqual(json.loads(last['note'])['n_snapshots'], 2)

    def test_tampered_snapshot_skipped_and_legacy_path(self):
        self.write_parquet(self.k())
        self.evening(('100.5', '50.5'))
        raw = os.path.join(self.d, self.days()[0]['snapshot'])
        os.chmod(raw, 0o644)
        with open(raw, 'wb') as fh:
            fh.write(gzip.compress(b'[]', mtime=0))
        rc, out = self.dc()
        self.assertIn('sha 與 oddlot_days.csv 不符', out); self.assertEqual(len(self.days()), 1)
        # 舊檔登記（相對 repo 研究目錄的路徑）：12-18 只有 T（12-18）沒有 T−1（12-17）→ 日 K 缺
        d2 = tempfile.mkdtemp(prefix='oddlot_t2_')
        try:
            S.resolve_mode(d2, S.MODE)
            with contextlib.redirect_stdout(io.StringIO()):
                S.main(['--out', d2, '--register-legacy', self.fx, '--legacy-date', self.TP], clock=self.clk)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                S.main(['--out', d2, '--date-check', '--check-date', self.TP], clock=self.clk, holiday_dir=self.hd, daily_dir=self.dd,
                       clone=_NO_DIR, git_run=_no_net)
            self.assertIn(f'{self.TP} skip：日 K 缺', out.getvalue())
        finally:
            shutil.rmtree(d2)

    def test_cli_refusals(self):
        for argv in (['--date-check', '--slot', '19:05'], ['--check-date', self.T]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                S.main(['--out', self.d] + argv)


class TestDateCheckRealDataReadOnly(unittest.TestCase):
    """真實本機日 K 只讀冒煙（不寫任何檔）：parquet 取 2026-12-11；上游 clone 以 cat-file 取 2026-12-03；12-18 日 K 尚未到 → 缺。"""

    def test_real_sources(self):
        m = S.daily_parquet('2026-12-11')
        if m is None:
            self.skipTest('本機無 2026-12 日 K（資料不足）')
        self.assertGreater(len(m), 900); self.assertIn('2330', m)
        self.assertIsNone(S.daily_parquet('2026-12-18'))
        if not os.path.isdir(S.UPSTREAM_CLONE):
            self.skipTest('無上游 clone')
        g = S.daily_git('2026-12-03')
        if g is None:
            self.skipTest('上游 clone 無 2026-12-03 本機物件（GIT_NO_LAZY_FETCH，不補抓）')
        p = S.daily_parquet('2026-12-03')
        self.assertEqual(g['2330'], p['2330'])                                         # 兩來源一致（不印值）


if __name__ == '__main__':
    unittest.main()
