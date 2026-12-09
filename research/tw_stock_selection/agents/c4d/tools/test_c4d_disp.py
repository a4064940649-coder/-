#!/usr/bin/env python3
"""c4d_disp_fetch／c4d_disp_verify 單元測試（不發任何網路請求；假傳輸層與假時鐘；暫存目錄測完即刪）。
用法：python3 -I -B agents/c4d/tools/test_c4d_disp.py -v"""
import csv, datetime as dt, hashlib, json, os, shutil, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import c4d_disp_fetch as F  # noqa: E402
import c4d_disp_verify as VF  # noqa: E402

TWSE_FIELDS = ['編號', '公布日期', '證券代號', '證券名稱', '累計', '處置條件', '處置起迄時間', '處置措施', '處置內容', '備註']
TPEX_FIELDS = ['編號', '公布日期', '證券代號', '證券名稱', '累計', '處置起訖時間', '處置原因', '處置內容', '收盤價', '本益比', '']
UTC = dt.timezone.utc
S, E = dt.date(2026, 12, 1), dt.date(2026, 12, 23)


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


def rd(p, mode='r'):
    with open(p, mode, **({} if 'b' in mode else {'encoding': 'utf-8'})) as fh:
        return fh.read()


def jl(p):
    return [json.loads(x) for x in rd(p).splitlines() if x.strip()]


class FakeTransport:
    def __init__(self, responses=None, default=None):
        self.responses = list(responses or []); self.default = default; self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        code, body = self.responses.pop(0) if self.responses else self.default
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False).encode()
        return dict(code=code, ctype='application/json', location='', body=body, rc=0, err='')


class FakeClock:
    def __init__(self, t=dt.datetime(2026, 12, 9, 10, 30, tzinfo=UTC)):
        self.t = t.timestamp(); self.slept = []

    def __call__(self):
        return self.t

    def sleep(self, d):
        self.slept.append(d); self.t += d

    def set(self, when):
        self.t = when.timestamp()

    def adv(self, **kw):
        self.t += dt.timedelta(**kw).total_seconds()


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='c4d_test_')
        self.clk = FakeClock()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def runner(self, responses=None, mode='forward', out=None, default=None):
        self.tr = FakeTransport(responses, default)
        return F.Runner(out or self.d, mode=mode, transport=self.tr, clock=self.clk, sleep=self.clk.sleep)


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
        self.assertEqual(r['measure'], '')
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

    def test_neutral_ua(self):
        self.assertNotIn('Mozilla', F.UA)


class TestCalendar(unittest.TestCase):
    def test_ahead_10bd_with_holidays(self):
        hol = {dt.date(2026, 12, 25)}
        s, e = F.query_range(dt.date(2026, 12, 18), 30, 10, hol)
        self.assertEqual(s, dt.date(2026, 11, 18)); self.assertEqual(e, dt.date(2027, 1, 4))
        s, e = F.query_range(dt.date(2026, 12, 18), 30, 10, hol | {dt.date(2027, 1, 1)})
        self.assertEqual(e, dt.date(2027, 1, 5))

    def test_needs_extra(self):
        hol = {dt.date(2026, 12, 25)}
        self.assertTrue(F.needs_extra(dt.date(2026, 12, 4), hol))
        self.assertTrue(F.needs_extra(dt.date(2026, 12, 24), hol))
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


class TestMode(Base):
    def test_noncanonical_needs_init_and_is_immutable(self):
        with self.assertRaises(SystemExit):
            F.resolve_mode(self.d)
        self.assertEqual(F.resolve_mode(self.d, 'forward'), 'forward')
        self.assertEqual(F.resolve_mode(self.d), 'forward')
        with self.assertRaises(SystemExit):
            F.resolve_mode(self.d, 'prefreeze')

    def test_canonical_hardwired(self):
        pipe, off = os.path.join(self.d, 'p'), os.path.join(self.d, 'o')
        old = F.CANON_MODE
        F.CANON_MODE = {os.path.realpath(pipe): 'forward', os.path.realpath(off): 'prefreeze'}
        try:
            self.assertEqual(F.resolve_mode(pipe), 'forward'); self.assertEqual(F.resolve_mode(off), 'prefreeze')
            self.assertEqual(rd(os.path.join(off, 'MODE')).strip(), 'prefreeze')
            with self.assertRaises(SystemExit):
                F.resolve_mode(pipe, 'prefreeze')                      # 固定目錄不可 --init-mode
            with open(os.path.join(off, 'MODE'), 'w') as fh:
                fh.write('forward\n')
            with self.assertRaises(SystemExit):
                F.resolve_mode(off)                                     # 被改成錯模式即拒絕
        finally:
            F.CANON_MODE = old

    def test_forward_refuses_explicit_range(self):
        F.resolve_mode(self.d, 'forward')
        tr = FakeTransport()
        with self.assertRaises(SystemExit):
            F.main(['--out', self.d, '--start', '2026-12-01', '--end', '2027-01-15'], transport=tr, clock=self.clk, sleep=self.clk.sleep)
        self.assertEqual(tr.urls, [])

    def test_mode_and_slot_in_runs(self):
        F.resolve_mode(self.d, 'forward')
        tr = FakeTransport([('200', twse_payload('20261109'))])
        rc = F.main(['--out', self.d, '--markets', 'twse', '--asof', '2026-12-09', '--slot', '18:30'], transport=tr, clock=self.clk,
                    sleep=self.clk.sleep)
        self.assertEqual(rc, 0)
        r = jl(os.path.join(self.d, 'runs.jsonl'))[0]
        self.assertEqual((r['mode'], r['slot'], r['range_kind']), ('forward', '18:30', 'asof'))


class TestRunnerBasics(Base):
    def test_ok_snapshot_sha_firstseen(self):
        R = self.runner([('200', twse_payload())])
        rc, rows = R.fetch_market('twse', S, E, {})
        self.assertEqual(rc, 0); self.assertEqual(len(rows), 2)
        self.assertIn('startDate=20261201&endDate=20261223', self.tr.urls[0])
        snaps = sorted(f for f in os.listdir(os.path.join(self.d, 'snapshots')) if f.endswith('.csv'))
        p = os.path.join(self.d, 'snapshots', snaps[0])
        self.assertEqual(rd(p + '.sha256').split()[0], hashlib.sha256(rd(p, 'rb')).hexdigest())
        self.assertEqual(rd(p).splitlines()[0].split(','), F.OUT_COLS)
        self.assertEqual(jl(os.path.join(self.d, 'runs.jsonl'))[0]['result'], '取得')

    def test_firstseen_not_overwritten_and_append_only(self):
        R = self.runner([('200', twse_payload()), ('200', twse_payload())])
        R.fetch_market('twse', S, E, {})
        fs1 = rd(os.path.join(self.d, 'first_seen.csv'))
        self.clk.adv(seconds=100)
        R.fetch_market('twse', S, E, {})
        self.assertEqual(rd(os.path.join(self.d, 'first_seen.csv')), fs1)
        self.assertEqual(len([f for f in os.listdir(os.path.join(self.d, 'snapshots')) if f.endswith('.csv')]), 2)
        self.assertEqual(len(rd(os.path.join(self.d, 'SHA256SUMS')).splitlines()), 2)

    def test_snapshot_collision_leaves_first_seen_untouched(self):
        R = self.runner([('200', twse_payload())])
        recv = dt.datetime(2026, 12, 9, 10, 30, tzinfo=UTC)
        R.write_snapshot('twse', F.parse_payload('twse', twse_payload()), recv)
        fs1 = rd(os.path.join(self.d, 'first_seen.csv'))
        rows = F.parse_payload('twse', twse_payload(rows=[['3', '115/12/05', '1101', 'x', '1', 'c', '115/12/08～115/12/12', '', '', '']]))
        with self.assertRaises(SystemExit):
            R.write_snapshot('twse', rows, recv)
        self.assertEqual(rd(os.path.join(self.d, 'first_seen.csv')), fs1)

    def test_gap_32s(self):
        R = self.runner([('200', twse_payload()), ('200', tpex_payload())])
        R.fetch_market('twse', S, E, {}); R.fetch_market('tpex', S, E, {})
        self.assertEqual(len(self.clk.slept), 1); self.assertGreaterEqual(self.clk.slept[0], 3.2 - 1e-9)

    def test_403_429_challenge_stop(self):
        for code, body in (('403', b'x'), ('429', b'x'), ('200', '因為安全性考量'.encode())):
            self.tearDown(); self.setUp()
            R = self.runner([(code, body)])
            self.assertEqual(R.fetch_market('tpex', S, E, {})[0], 3, code)
            self.assertEqual(len(self.tr.urls), 1)

    def test_echo_mismatch_and_redirect(self):
        R = self.runner([('200', twse_payload(start='20261209')), ('302', b'')])
        self.assertEqual(R.fetch_market('twse', S, E, {})[0], 2)
        self.assertEqual(R.fetch_market('tpex', S, E, {})[0], 2)

    def test_parse_error_goes_to_unfetched(self):
        p = twse_payload(); p['total'] = 9
        R = self.runner([('200', p)])
        self.assertEqual(R.fetch_market('twse', S, E, {})[0], 1)
        self.assertEqual(jl(os.path.join(self.d, 'unfetched.jsonl'))[0]['status'], 'parse_error')

    def test_vanished(self):
        two = twse_payload()
        one = twse_payload(rows=[two['data'][0]])
        R = self.runner([('200', two), ('200', one)])
        R.fetch_market('twse', S, E, {}); self.clk.adv(minutes=5)
        R.fetch_market('twse', S, E, {})
        v = jl(os.path.join(self.d, 'vanished.jsonl'))
        self.assertEqual(len(v), 1); self.assertEqual(v[0]['key']['code'], '2330')


class TestForward(Base):
    """D-078 M2／D-079 B-1：每台北查詢日最多重試 3 次、間隔 ≥10 分鐘、跨日不累計、不永久停止。"""
    def at(self, y, m, d, hh, mm):            # 台北時間
        self.clk.set(dt.datetime(y, m, d, hh, mm, tzinfo=F.TPE))

    def test_same_day_retry_rules(self):
        R = self.runner(default=('307', b'x'))
        self.at(2026, 12, 9, 18, 30); self.assertEqual(R.fetch_market('twse', S, E, {}, '18:30')[0], 3)
        self.at(2026, 12, 9, 18, 35); self.assertEqual(R.fetch_market('twse', S, E, {}, 'retry')[0], 3)   # 未滿 10 分鐘
        self.assertEqual(len(self.tr.urls), 1)
        for mm in (40, 50):
            self.at(2026, 12, 9, 18, mm); R.fetch_market('twse', S, E, {}, 'retry')
        self.at(2026, 12, 9, 19, 0); R.fetch_market('twse', S, E, {}, 'retry')
        self.assertEqual(len(self.tr.urls), 4)                                                           # 首次＋3 次重試
        self.at(2026, 12, 9, 23, 30); self.assertEqual(R.fetch_market('twse', S, E, {}, '23:30')[0], 3)   # 當日第 4 次重試：不請求
        self.assertEqual(len(self.tr.urls), 4)
        self.assertIn('forward_day_limit', jl(os.path.join(self.d, 'unfetched.jsonl'))[-1]['reason'])
        self.at(2026, 12, 10, 8, 15); R.fetch_market('twse', S, E, {}, '08:15')                          # 次日自動恢復
        self.assertEqual(len(self.tr.urls), 5)

    def test_four_days_307_then_fifth_day_still_tries(self):
        R = self.runner(default=('307', b'x'))
        for day in (9, 10, 11, 12):                          # 連續 4 個查詢日，每日首次＋3 次重試都 307
            self.at(2026, 12, day, 18, 30); R.fetch_market('twse', S, E, {}, '18:30')
            for mm in (45, 55):
                self.at(2026, 12, day, 18, mm); R.fetch_market('twse', S, E, {}, 'retry')
            self.at(2026, 12, day, 19, 5); R.fetch_market('twse', S, E, {}, 'retry')
        self.assertEqual(len(self.tr.urls), 16)
        self.tr.default = ('200', twse_payload('20261113'))
        self.at(2026, 12, 13, 18, 30)
        rc, rows = R.fetch_market('twse', dt.date(2026, 11, 13), E, {}, '18:30')
        self.assertEqual(len(self.tr.urls), 17); self.assertEqual(rc, 0)

    def test_retry_slot_skips_when_not_needed(self):
        R = self.runner([('200', twse_payload())])
        self.at(2026, 12, 9, 18, 30); self.assertEqual(R.fetch_market('twse', S, E, {}, 'retry'), (0, None))
        self.assertEqual(self.tr.urls, [])
        R.fetch_market('twse', S, E, {}, '18:30')
        self.at(2026, 12, 9, 18, 45); self.assertEqual(R.fetch_market('twse', S, E, {}, 'retry'), (0, None))
        self.assertEqual(len(self.tr.urls), 1)

    def test_success_clears_day_count(self):
        R = self.runner([('307', b'x'), ('200', twse_payload()), ('307', b'x'), ('307', b'x')])
        self.at(2026, 12, 9, 18, 30); R.fetch_market('twse', S, E, {}, '18:30')
        self.at(2026, 12, 9, 18, 40); self.assertEqual(R.fetch_market('twse', S, E, {}, 'retry')[0], 0)
        self.at(2026, 12, 9, 23, 30); self.assertEqual(R.fetch_market('twse', S, E, {}, '23:30')[0], 3)
        self.at(2026, 12, 9, 23, 41); R.fetch_market('twse', S, E, {}, 'retry')
        self.assertEqual(len(self.tr.urls), 4)


class TestPrefreeze(Base):
    def test_24h_and_window_reset_and_w3_end(self):
        R = self.runner(mode='prefreeze', default=('307', b'x'))
        t0 = dt.datetime(2027, 1, 2, 10, 0, tzinfo=F.TPE)
        self.clk.set(t0); self.assertEqual(R.fetch_market('twse', S, E, {})[0], 3)
        self.clk.set(t0 + dt.timedelta(hours=23)); R.fetch_market('twse', S, E, {})
        self.assertEqual(len(self.tr.urls), 1)                                  # 未滿 24 小時
        self.assertIn('prefreeze_cooldown', jl(os.path.join(self.d, 'unfetched.jsonl'))[-1]['reason'])
        for k in (1, 2, 3):
            self.clk.set(t0 + dt.timedelta(hours=25 * k)); R.fetch_market('twse', S, E, {})
        self.assertEqual(len(self.tr.urls), 4)                                  # W1：首次＋3 次重試
        self.clk.set(t0 + dt.timedelta(days=10)); R.fetch_market('twse', S, E, {})
        self.assertEqual(len(self.tr.urls), 4)
        self.assertIn('prefreeze_window_limit', jl(os.path.join(self.d, 'unfetched.jsonl'))[-1]['reason'])
        self.clk.set(dt.datetime(2027, 2, 1, 10, 0, tzinfo=F.TPE)); R.fetch_market('twse', S, E, {})
        self.assertEqual(len(self.tr.urls), 5)                                  # W2 自動歸零，不需人手
        self.clk.set(dt.datetime(2027, 4, 2, 10, 0, tzinfo=F.TPE)); R.fetch_market('twse', S, E, {})
        self.assertEqual(len(self.tr.urls), 5)                                  # 03-31 後上市不查
        self.tr.default = ('200', tpex_payload())
        self.assertEqual(R.fetch_market('tpex', S, E, {})[0], 0)                # 上櫃照常

    def test_register_block(self):
        R = self.runner([('200', twse_payload())], mode='prefreeze')
        self.clk.set(dt.datetime(2026, 12, 9, 13, 0, tzinfo=F.TPE))
        R.register_block('www.twse.com.tw', '2026-12-09T04:47:41Z', '307')
        self.assertEqual(R.fetch_market('twse', S, E, {})[0], 3); self.assertEqual(self.tr.urls, [])
        self.clk.set(dt.datetime(2026, 12, 10, 13, 0, tzinfo=F.TPE))
        self.assertEqual(R.fetch_market('twse', S, E, {})[0], 0)


class TestVerify(Base):
    def setUp(self):
        super().setUp()
        self.off, self.pipe = os.path.join(self.d, 'verify_official'), os.path.join(self.d, 'disp_pipeline')
        F.resolve_mode(self.off, 'prefreeze'); F.resolve_mode(self.pipe, 'forward')

    def fill(self, off_resp, pipe_resps, pipe_slots=None):
        Ro = self.runner([off_resp], mode='prefreeze', out=self.off)
        Ro.fetch_market('twse', S, dt.date(2027, 1, 15), {'query_start': '2026-12-01', 'query_end': '2027-01-15'})
        Rp = self.runner(pipe_resps, mode='forward', out=self.pipe)
        for i, _ in enumerate(pipe_resps):
            self.clk.adv(minutes=11)
            Rp.fetch_market('twse', S, E, {'query_start': S.isoformat(), 'query_end': E.isoformat()},
                            (pipe_slots or ['18:30'] * len(pipe_resps))[i])

    def vf(self):
        return VF.main(['--from', '2026-12-01', '--to', '2026-12-31', '--markets', 'twse'], _official=self.off, _pipeline=self.pipe)

    def test_pass_union_of_daily_snapshots(self):
        a, b = twse_payload(), twse_payload()
        p1 = twse_payload(rows=[b['data'][1]]); p2 = twse_payload(rows=[b['data'][0]])
        self.fill(('200', a), [('200', p1), ('200', p2)], ['backfill', '18:30'])
        self.assertEqual(self.vf(), 0)

    def test_fail_when_pipeline_missing_row(self):
        a = twse_payload()
        self.fill(('200', a), [('200', twse_payload(rows=[a['data'][0]]))])
        self.assertEqual(self.vf(), 1)

    def test_official_duplicate_rows_kept(self):
        a = twse_payload(); a['data'].append(list(a['data'][0])); a['total'] = 3
        self.fill(('200', a), [('200', twse_payload())])
        self.assertEqual(self.vf(), 1)

    def test_refuse_same_dir_and_nested(self):
        self.assertEqual(VF.main(['--from', '2026-12-01', '--to', '2026-12-31'], _official=self.pipe, _pipeline=self.pipe), 2)
        inner = os.path.join(self.off, 'x'); F.resolve_mode(inner, 'forward')
        self.assertEqual(VF.main(['--from', '2026-12-01', '--to', '2026-12-31'], _official=self.off, _pipeline=inner), 2)

    def test_refuse_mode_mismatch(self):
        self.fill(('200', twse_payload()), [('200', twse_payload())])
        self.assertEqual(VF.main(['--from', '2026-12-01', '--to', '2026-12-31'], _official=self.pipe, _pipeline=self.off), 2)

    def test_refuse_shared_snapshot(self):
        self.fill(('200', twse_payload()), [('200', twse_payload())])
        r = jl(os.path.join(self.off, 'runs.jsonl'))[-1]
        for suf in ('', '.sha256'):
            shutil.copy(os.path.join(self.off, r['snapshot'] + suf), os.path.join(self.pipe, r['snapshot'] + suf))
        with open(os.path.join(self.pipe, 'runs.jsonl'), 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(r, ensure_ascii=False) + '\n')
        self.assertEqual(self.vf(), 2)

    def test_refuse_tampered_snapshot(self):
        self.fill(('200', twse_payload()), [('200', twse_payload())])
        r = jl(os.path.join(self.pipe, 'runs.jsonl'))[-1]
        with open(os.path.join(self.pipe, r['snapshot']), 'a', encoding='utf-8') as fh:
            fh.write('twse,9999,x,2026-12-05,2026-12-08,2026-12-12,,,,,2026-12-01T00:00:00Z,2026-12-01T00:00:00Z\n')
        self.assertEqual(self.vf(), 2)

    def test_empty_is_not_pass(self):
        self.fill(('200', twse_payload()), [('200', twse_payload())])
        self.assertEqual(VF.main(['--from', '2027-02-01', '--to', '2027-02-28', '--markets', 'twse'], _official=self.off,
                                 _pipeline=self.pipe), 1)


if __name__ == '__main__':
    unittest.main()
