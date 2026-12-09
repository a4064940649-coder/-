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

    def meta(self, explicit=False):
        if explicit:
            return dict(asof=self.clk_tpe().isoformat(), range_kind='explicit', query_start='2026-12-01', query_end='2027-01-15')
        return dict(asof=self.clk_tpe().isoformat(), range_kind='asof', query_start=S.isoformat(), query_end=E.isoformat())

    def clk_tpe(self):
        return dt.datetime.fromtimestamp(self.clk(), UTC).astimezone(F.TPE).date()

    def fm(self, R, market='twse', slot='18:30', s=S, e=E):
        """forward：以假時鐘當日為基準日；prefreeze：slot manual、指定區間。"""
        if R.mode == 'prefreeze':
            return R.fetch_market(market, s, e, self.meta(True), 'manual')
        return R.fetch_market(market, s, e, self.meta(), slot)

    def at(self, y, m, d, hh, mm):            # 台北時間
        self.clk.set(dt.datetime(y, m, d, hh, mm, tzinfo=F.TPE))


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
            with self.assertRaises(SystemExit):
                F.resolve_mode(pipe, 'prefreeze')
            with open(os.path.join(off, 'MODE'), 'w') as fh:
                fh.write('forward\n')
            with self.assertRaises(SystemExit):
                F.resolve_mode(off)
        finally:
            F.CANON_MODE = old

    def main(self, args, tr):
        return F.main(['--out', self.d] + args, transport=tr, clock=self.clk, sleep=self.clk.sleep)

    def test_forward_refusals(self):
        """D-081 T-2：拒絕 --start/--end、manual、backfill、過去基準日、排定時刻外、改查詢區間；皆不發請求。"""
        F.resolve_mode(self.d, 'forward')
        tr = FakeTransport(default=('200', twse_payload('20261109')))
        self.at(2026, 12, 9, 18, 40)
        for args in (['--slot', '18:30', '--start', '2026-12-01', '--end', '2027-01-15'],
                     ['--slot', 'manual'], ['--slot', '18:30', '--asof', '2026-12-08'],
                     ['--slot', '08:15'], ['--slot', '23:30'], ['--slot', '18:30', '--ahead-bd', '15'], []):
            with self.assertRaises(SystemExit, msg=args):
                self.main(args + ['--markets', 'twse'], tr)
        with self.assertRaises(SystemExit):
            self.main(['--slot', 'backfill', '--markets', 'twse'], tr)       # argparse 已無 backfill
        self.at(2026, 12, 9, 20, 31)
        with self.assertRaises(SystemExit):
            self.main(['--slot', '18:30', '--markets', 'twse'], tr)          # 超過 2 小時
        self.assertEqual(tr.urls, [])

    def test_forward_scheduled_ok_and_recorded(self):
        F.resolve_mode(self.d, 'forward')
        tr = FakeTransport([('200', twse_payload('20261109'))])
        self.at(2026, 12, 9, 18, 30)
        self.assertEqual(self.main(['--slot', '18:30', '--markets', 'twse'], tr), 0)
        r = jl(os.path.join(self.d, 'runs.jsonl'))[0]
        self.assertEqual((r['mode'], r['slot'], r['range_kind'], r['asof']), ('forward', '18:30', 'asof', '2026-12-09'))

    def test_prefreeze_refusals(self):
        F.resolve_mode(self.d, 'prefreeze')
        tr = FakeTransport(default=('200', twse_payload()))
        self.at(2027, 1, 5, 10, 0)
        with self.assertRaises(SystemExit):
            self.main(['--slot', '18:30', '--start', '2026-12-01', '--end', '2027-01-15'], tr)
        self.assertEqual(tr.urls, [])

    def test_schedule_check_fn(self):
        t = lambda *a: dt.datetime(*a, tzinfo=F.TPE)
        c = F.forward_schedule_check
        self.assertIsNone(c('08:15', '2026-12-10', 'asof', t(2026, 12, 10, 8, 15)))
        self.assertIsNone(c('23:30', '2026-12-11', 'asof', t(2026, 12, 11, 23, 59)))
        self.assertIsNotNone(c('23:30', '2026-12-11', 'asof', t(2026, 12, 12, 0, 5)))    # 跨日：基準日≠執行當日
        self.assertIsNone(c('retry', '2026-12-10', 'asof', t(2026, 12, 10, 18, 45)))
        self.assertIsNotNone(c('retry', '2026-12-10', 'asof', t(2026, 12, 10, 14, 0)))
        self.assertIsNotNone(c('18:30', '2026-12-10', 'explicit', t(2026, 12, 10, 18, 31)))
        self.assertIsNotNone(c('backfill', '2026-12-10', 'asof', t(2026, 12, 10, 18, 31)))


class TestRunnerBasics(Base):
    def test_ok_snapshot_sha_firstseen(self):
        R = self.runner([('200', twse_payload())])
        rc, rows = self.fm(R)
        self.assertEqual(rc, 0); self.assertEqual(len(rows), 2)
        self.assertIn('startDate=20261201&endDate=20261223', self.tr.urls[0])
        snaps = sorted(f for f in os.listdir(os.path.join(self.d, 'snapshots')) if f.endswith('.csv'))
        p = os.path.join(self.d, 'snapshots', snaps[0])
        self.assertEqual(rd(p + '.sha256').split()[0], hashlib.sha256(rd(p, 'rb')).hexdigest())
        self.assertEqual(rd(p).splitlines()[0].split(','), F.OUT_COLS)
        self.assertEqual(jl(os.path.join(self.d, 'runs.jsonl'))[0]['result'], '取得')

    def test_firstseen_not_overwritten_and_append_only(self):
        R = self.runner([('200', twse_payload()), ('200', twse_payload())])
        self.fm(R)
        fs1 = rd(os.path.join(self.d, 'first_seen.csv'))
        self.at(2026, 12, 9, 23, 30)
        self.fm(R, slot='23:30')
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
        self.fm(R, 'twse'); self.fm(R, 'tpex')
        self.assertEqual(len(self.clk.slept), 1); self.assertGreaterEqual(self.clk.slept[0], 3.2 - 1e-9)

    def test_echo_mismatch_and_redirect(self):
        R = self.runner([('200', twse_payload(start='20261209')), ('302', b'')])
        self.assertEqual(self.fm(R, 'twse')[0], 2)
        self.assertEqual(self.fm(R, 'tpex')[0], 2)

    def test_parse_error_goes_to_unfetched(self):
        p = twse_payload(); p['total'] = 9
        R = self.runner([('200', p)])
        self.assertEqual(self.fm(R)[0], 1)
        self.assertEqual(jl(os.path.join(self.d, 'unfetched.jsonl'))[0]['status'], 'parse_error')

    def test_vanished(self):
        two = twse_payload()
        one = twse_payload(rows=[two['data'][0]])
        R = self.runner([('200', two), ('200', one)])
        self.fm(R); self.at(2026, 12, 9, 23, 30)
        self.fm(R, slot='23:30')
        v = jl(os.path.join(self.d, 'vanished.jsonl'))
        self.assertEqual(len(v), 1); self.assertEqual(v[0]['key']['code'], '2330')


class TestForward(Base):
    """D-082 ②：每站每排定時段只執行一次；每時段首次＋只對證交所 307 最多 3 次重試（含成功全部計入 4 次上限）、間隔 ≥10 分鐘、
    排定後 2 小時內且同一台北日；成功即結束；硬擋當日停；跨日不累計。"""

    def n(self):
        return len(self.tr.urls)

    def last_reason(self, f='runs.jsonl'):
        return jl(os.path.join(self.d, f))[-1].get('reason', '')

    def test_mon_scenario1_slot_cap(self):
        """MON 情境 1（週五）：08:15 成功；18:30 307＋重試 +11、+22、+33 皆 307 → 第 4 次重試（+44）被擋，該時段止於 4 次。"""
        R = self.runner([('200', twse_payload())], default=('307', b'x'))
        self.at(2026, 12, 11, 8, 15); self.assertEqual(self.fm(R, slot='08:15')[0], 0)
        self.at(2026, 12, 11, 18, 30); self.fm(R, slot='18:30')
        for mm in (41, 52):
            self.at(2026, 12, 11, 18, mm); self.fm(R, slot='retry')
        self.at(2026, 12, 11, 19, 3); self.fm(R, slot='retry')
        self.assertEqual(self.n(), 5)                                   # 08:15 一次＋18:30 時段 4 次
        self.at(2026, 12, 11, 19, 14); self.assertEqual(self.fm(R, slot='retry')[0], 3)
        self.assertEqual(self.n(), 5)
        self.assertIn('forward_slot_limit', self.last_reason('unfetched.jsonl'))
        self.at(2026, 12, 11, 18, 30)                                     # 同時段重跑
        self.assertEqual(self.fm(R, slot='18:30')[0], 3); self.assertEqual(self.n(), 5)

    def test_mon_scenario2_repeat_same_slot(self):
        """MON 情境 2：18:30 時段在 18:30～19:05 每 5 分鐘重跑（全部成功）→ 只有第一次發請求。"""
        R = self.runner(default=('200', twse_payload()))
        for k in range(8):
            self.clk.set(dt.datetime(2026, 12, 11, 18, 30, tzinfo=F.TPE) + dt.timedelta(minutes=5 * k))
            self.fm(R, slot='18:30')
        self.assertEqual(self.n(), 1)
        self.assertEqual(sum(1 for r in jl(os.path.join(self.d, 'runs.jsonl')) if r['status'] == 'refused_duplicate'), 7)
        self.at(2026, 12, 11, 18, 45); self.assertEqual(self.fm(R, slot='retry'), (0, None))   # 已成功：retry 不發
        self.assertEqual(self.n(), 1)

    def test_friday_three_slots(self):
        """週五三時段全是 307：08:15 1＋3、18:30 1＋3、23:30 1＋2（24:00 前）＝11 次 ≤ 3×4。"""
        R = self.runner(default=('307', b'x'))
        plan = [((8, 15), '08:15'), ((8, 25), 'retry'), ((8, 35), 'retry'), ((8, 45), 'retry'), ((8, 55), 'retry'),
                ((18, 30), '18:30'), ((18, 40), 'retry'), ((18, 50), 'retry'), ((19, 0), 'retry'), ((19, 10), 'retry'),
                ((23, 30), '23:30'), ((23, 40), 'retry'), ((23, 50), 'retry')]
        for (hh, mm), sl in plan:
            self.at(2026, 12, 11, hh, mm); self.fm(R, slot=sl)
        self.assertEqual(self.n(), 11)
        with self.assertRaises(SystemExit):                                # 00:00 後已不是同一台北日／不在 23:30 後 2 小時同日內
            self.at(2026, 12, 12, 0, 0); self.fm(R, slot='retry')
        self.assertEqual(self.n(), 11)

    def test_retry_gap_and_window(self):
        R = self.runner(default=('307', b'x'))
        self.at(2026, 12, 9, 18, 30); self.fm(R, slot='18:30')
        self.at(2026, 12, 9, 18, 35); self.assertEqual(self.fm(R, slot='retry')[0], 3)       # 未滿 10 分鐘
        self.assertIn('forward_gap', self.last_reason('unfetched.jsonl'))
        self.assertEqual(self.n(), 1)
        with self.assertRaises(SystemExit):
            self.at(2026, 12, 9, 20, 31); self.fm(R, slot='retry')                         # 超過排定後 2 小時
        self.assertEqual(self.n(), 1)

    def test_four_days_307_then_fifth_day_still_tries(self):
        R = self.runner(default=('307', b'x'))
        for day in (9, 10, 11, 12):
            self.at(2026, 12, day, 18, 30); self.fm(R, slot='18:30')
            for mm in (45, 55):
                self.at(2026, 12, day, 18, mm); self.fm(R, slot='retry')
            self.at(2026, 12, day, 19, 5); self.fm(R, slot='retry')
        self.assertEqual(self.n(), 16)
        self.tr.default = ('200', twse_payload('20261113'))
        self.at(2026, 12, 13, 18, 30)
        rc, rows = self.fm(R, slot='18:30', s=dt.date(2026, 11, 13))
        self.assertEqual(self.n(), 17); self.assertEqual(rc, 0)

    def test_hard_block_stops_day_no_retry(self):
        for code, body in (('403', b'x'), ('429', b'x'), ('200', '因為安全性考量'.encode())):
            self.tearDown(); self.setUp()
            R = self.runner(default=(code, body))
            self.at(2026, 12, 9, 18, 30); self.assertEqual(self.fm(R, 'tpex', '18:30')[0], 3)
            self.at(2026, 12, 9, 18, 45); self.assertEqual(self.fm(R, 'tpex', 'retry')[0], 3)
            self.at(2026, 12, 9, 23, 30); self.assertEqual(self.fm(R, 'tpex', '23:30')[0], 3)
            self.assertEqual(self.n(), 1, code)
            self.assertIn('forward_hard_stop', self.last_reason('unfetched.jsonl'))
            self.at(2026, 12, 10, 8, 15); self.fm(R, 'tpex', '08:15')
            self.assertEqual(self.n(), 2, code)

    def test_tpex_307_is_not_retryable_block(self):
        R = self.runner([('307', b'')])
        self.assertEqual(self.fm(R, 'tpex')[0], 2)
        self.at(2026, 12, 9, 18, 45); self.assertEqual(self.fm(R, 'tpex', 'retry'), (0, None))   # 只對證交所 307 重試
        self.assertEqual(self.n(), 1)

    def test_success_ends_slot_and_counts(self):
        R = self.runner([('307', b'x'), ('200', twse_payload())])
        self.at(2026, 12, 9, 18, 30); self.fm(R, slot='18:30')
        self.at(2026, 12, 9, 18, 40); self.assertEqual(self.fm(R, slot='retry')[0], 0)
        self.at(2026, 12, 9, 18, 50); self.assertEqual(self.fm(R, slot='retry'), (0, None))
        self.assertEqual(self.n(), 2)
        a = [x for x in R.attempts()['www.twse.com.tw'] if x['slot_key'] == '2026-12-09|18:30']
        self.assertEqual([x['result'] for x in a], ['blocked', 'ok'])                          # 成功也計入時段

    def test_markets_tracked_per_host(self):
        R = self.runner([('200', twse_payload()), ('200', tpex_payload())])
        self.fm(R, 'twse', '18:30'); self.fm(R, 'tpex', '18:30')
        self.assertEqual(self.n(), 2)
        self.assertEqual(self.fm(R, 'tpex', '18:30')[0], 3); self.assertEqual(self.n(), 2)


class TestPrefreeze(Base):
    def test_windows_gap_and_limit(self):
        R = self.runner(mode='prefreeze', default=('307', b'x'))
        for when in (dt.datetime(2026, 12, 10, 10, 0, tzinfo=UTC), dt.datetime(2027, 1, 2, 10, 0, tzinfo=UTC),
                     dt.datetime(2027, 1, 4, 1, 59, tzinfo=UTC)):
            self.clk.set(when); self.assertEqual(self.fm(R)[0], 3)                         # 2027-01-01 前、窗 1 起始前
        self.assertEqual(self.tr.urls, [])
        self.assertIn('prefreeze_outside_window', jl(os.path.join(self.d, 'unfetched.jsonl'))[-1]['reason'])
        t0 = dt.datetime(2027, 1, 4, 2, 0, tzinfo=UTC)
        self.clk.set(t0); self.fm(R)
        self.clk.set(t0 + dt.timedelta(hours=23)); self.fm(R)
        self.assertEqual(len(self.tr.urls), 1)                                              # 未滿 24 小時
        for k in (1, 2, 3):
            self.clk.set(t0 + dt.timedelta(hours=25 * k)); self.fm(R)
        self.assertEqual(len(self.tr.urls), 4)                                              # 首次＋3 次重試
        self.clk.set(t0 + dt.timedelta(days=10)); self.fm(R)
        self.assertEqual(len(self.tr.urls), 4)
        self.assertIn('prefreeze_window_limit', jl(os.path.join(self.d, 'unfetched.jsonl'))[-1]['reason'])
        self.clk.set(dt.datetime(2027, 1, 31, 10, 0, tzinfo=UTC)); self.fm(R)                # 窗 1、2 之間
        self.clk.set(dt.datetime(2027, 2, 1, 2, 0, tzinfo=UTC)); self.fm(R)                  # 窗 2 自動歸零
        self.assertEqual(len(self.tr.urls), 5)
        self.clk.set(dt.datetime(2027, 3, 31, 16, 0, tzinfo=UTC)); self.fm(R)
        self.tr.default = ('200', tpex_payload())
        self.assertEqual(self.fm(R, 'tpex')[0], 3)
        self.assertEqual(len(self.tr.urls), 5)
        self.assertIn('prefreeze_after_w3', jl(os.path.join(self.d, 'unfetched.jsonl'))[-1]['reason'])

    def test_hard_block_stops_window(self):
        R = self.runner(mode='prefreeze', default=('403', b'x'))
        t0 = dt.datetime(2027, 1, 4, 2, 0, tzinfo=UTC)
        self.clk.set(t0); self.assertEqual(self.fm(R)[0], 3)
        self.clk.set(t0 + dt.timedelta(days=3)); self.assertEqual(self.fm(R)[0], 3)
        self.assertEqual(len(self.tr.urls), 1)
        self.assertIn('回報總監', jl(os.path.join(self.d, 'unfetched.jsonl'))[-1]['reason'])
        self.tr.default = ('200', twse_payload())
        self.clk.set(dt.datetime(2027, 2, 1, 2, 0, tzinfo=UTC)); self.assertEqual(self.fm(R)[0], 0)

    def test_register_block(self):
        R = self.runner([('200', twse_payload())], mode='prefreeze')
        R.register_block('www.twse.com.tw', '2027-01-04T02:10:00Z', 'HTTP 307')
        self.clk.set(dt.datetime(2027, 1, 4, 12, 0, tzinfo=UTC))
        self.assertEqual(self.fm(R)[0], 3); self.assertEqual(self.tr.urls, [])
        self.clk.set(dt.datetime(2027, 1, 5, 3, 0, tzinfo=UTC))
        self.assertEqual(self.fm(R)[0], 0)


class TestVerify(Base):
    def setUp(self):
        super().setUp()
        self.off, self.pipe = os.path.join(self.d, 'verify_official'), os.path.join(self.d, 'disp_pipeline')
        F.resolve_mode(self.off, 'prefreeze'); F.resolve_mode(self.pipe, 'forward')

    def official(self, resp):
        Ro = self.runner([resp], mode='prefreeze', out=self.off)
        self.clk.set(dt.datetime(2027, 1, 4, 2, 5, tzinfo=UTC))
        self.assertEqual(Ro.fetch_market('twse', S, dt.date(2027, 1, 15), self.meta(True), 'manual')[0], 0)

    def daily(self, resps, start=(2026, 12, 9)):
        Rp = self.runner(resps, mode='forward', out=self.pipe)
        d0 = dt.date(*start)
        for i, _ in enumerate(resps):
            d = d0 + dt.timedelta(days=i)
            self.at(d.year, d.month, d.day, 18, 31)
            self.assertEqual(self.fm(Rp, 'twse', '18:30')[0], 0)

    def ontime(self, p):
        """假 commit 時間：該快照收到後 10 分鐘（測試目錄不在 git 內）。"""
        for r in jl(os.path.join(self.pipe, 'runs.jsonl')):
            if r.get('snapshot') and os.path.join(self.pipe, r['snapshot']) == p:
                return F.parse_ts(r['received_utc']) + dt.timedelta(minutes=10)
        return None

    def vf(self, d0='2026-12-01', d1='2026-12-31', ct=None, report=None):
        argv = ['--from', d0, '--to', d1, '--markets', 'twse'] + (['--report', report] if report else [])
        return VF.main(argv, _official=self.off, _pipeline=self.pipe, _commit_time=ct or self.ontime)

    def test_pass_union_of_daily_snapshots(self):
        a = twse_payload()
        self.daily([('200', twse_payload(rows=[a['data'][1]])), ('200', twse_payload(rows=[a['data'][0]]))])
        self.official(('200', a))
        self.assertEqual(self.vf(), 0)

    def test_fail_when_pipeline_missing_row(self):
        a = twse_payload()
        self.daily([('200', twse_payload(rows=[a['data'][0]]))])
        self.official(('200', a))
        self.assertEqual(self.vf(), 1)

    def test_single_after_the_fact_backfill_rejected(self):
        """MON_AUDIT5 T-2 情境：管道側只有一次事後回補 → 寫不進管道目錄；硬塞紀錄也不計入 → 不通過。"""
        a = twse_payload()
        Rp = self.runner([('200', a)], mode='forward', out=self.pipe)
        self.at(2026, 12, 21, 18, 31)
        for slot, asof in (('manual', '2026-12-21'), ('backfill', '2026-12-21'), ('18:30', '2026-12-08')):
            with self.assertRaises(SystemExit):
                Rp.fetch_market('twse', S, E, dict(asof=asof, range_kind='asof', query_start='2026-12-01', query_end='2026-12-23'), slot)
        self.assertEqual(self.tr.urls, [])
        # 即使有人用另一個目錄取得後把快照與紀錄搬進管道目錄（slot＝manual／過去 asof），核對也不計入
        other = os.path.join(self.d, 'other'); F.resolve_mode(other, 'prefreeze')
        Rx = self.runner([('200', a)], mode='prefreeze', out=other)
        self.clk.set(dt.datetime(2027, 1, 4, 3, 0, tzinfo=UTC))
        Rx.fetch_market('twse', S, E, dict(asof='2026-12-21', range_kind='asof', query_start='2026-12-01', query_end='2026-12-23'), 'manual')
        r = jl(os.path.join(other, 'runs.jsonl'))[-1]
        for suf in ('', '.sha256'):
            shutil.copy(os.path.join(other, r['snapshot'] + suf), os.path.join(self.pipe, 'snapshots', os.path.basename(r['snapshot']) + suf))
        for fake in (dict(r, mode='forward', slot='manual'), dict(r, mode='forward', slot='backfill'),
                     dict(r, mode='forward', slot='18:30', asof='2026-12-21')):
            with open(os.path.join(self.pipe, 'runs.jsonl'), 'a', encoding='utf-8') as fh:
                fh.write(json.dumps(fake, ensure_ascii=False) + '\n')
        self.official(('200', a))
        self.assertEqual(self.vf(), 1)

    def test_official_must_be_in_window(self):
        a = twse_payload()
        self.daily([('200', a)])
        Ro = self.runner([('200', a)], mode='prefreeze', out=self.off)
        self.clk.set(dt.datetime(2026, 12, 31, 3, 0, tzinfo=UTC))
        self.assertEqual(Ro.fetch_market('twse', S, dt.date(2027, 1, 15), self.meta(True), 'manual')[0], 3)   # 窗外不發請求
        self.assertEqual(self.vf(), 1)                                                   # 官方側無合格快照 → A 0 筆

    def test_official_duplicate_rows_kept(self):
        a = twse_payload(); a['data'].append(list(a['data'][0])); a['total'] = 3
        self.daily([('200', twse_payload())])
        self.official(('200', a))
        self.assertEqual(self.vf(), 1)

    def test_refuse_same_dir_and_nested(self):
        self.assertEqual(VF.main(['--from', '2026-12-01', '--to', '2026-12-31'], _official=self.pipe, _pipeline=self.pipe), 2)
        inner = os.path.join(self.off, 'x'); F.resolve_mode(inner, 'forward')
        self.assertEqual(VF.main(['--from', '2026-12-01', '--to', '2026-12-31'], _official=self.off, _pipeline=inner), 2)

    def test_refuse_mode_mismatch(self):
        self.daily([('200', twse_payload())]); self.official(('200', twse_payload()))
        self.assertEqual(VF.main(['--from', '2026-12-01', '--to', '2026-12-31'], _official=self.pipe, _pipeline=self.off), 2)

    def test_refuse_shared_snapshot(self):
        self.daily([('200', twse_payload())]); self.official(('200', twse_payload()))
        r = jl(os.path.join(self.off, 'runs.jsonl'))[-1]
        for suf in ('', '.sha256'):
            shutil.copy(os.path.join(self.off, r['snapshot'] + suf), os.path.join(self.pipe, r['snapshot'] + suf))
        with open(os.path.join(self.pipe, 'runs.jsonl'), 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(r, ensure_ascii=False) + '\n')
        self.assertEqual(self.vf(), 2)

    def test_refuse_tampered_snapshot(self):
        self.daily([('200', twse_payload())]); self.official(('200', twse_payload()))
        r = jl(os.path.join(self.pipe, 'runs.jsonl'))[-1]
        with open(os.path.join(self.pipe, r['snapshot']), 'a', encoding='utf-8') as fh:
            fh.write('twse,9999,x,2026-12-05,2026-12-08,2026-12-12,,,,,2026-12-01T00:00:00Z,2026-12-01T00:00:00Z\n')
        self.assertEqual(self.vf(), 2)

    def test_g1_friday_snapshot_monday_commit(self):
        """D-083 G-1：週五 18:30 快照 → 期限＝週一台北 09:00。週一 08:00 commit 計入；09:30 不計入；未 commit 不計入。"""
        a = twse_payload()
        self.daily([('200', a)], start=(2026, 12, 11)); self.official(('200', a))
        mon = lambda hh, mm: (lambda p: dt.datetime(2026, 12, 14, hh, mm, tzinfo=F.TPE))
        self.assertEqual(self.vf(ct=mon(8, 0)), 0)
        self.assertEqual(self.vf(ct=mon(9, 0)), 1)                                       # 恰在期限 → 不早於 → 不計
        rp = os.path.join(self.d, 'rep.txt')
        self.assertEqual(self.vf(ct=mon(9, 30), report=rp), 1)
        with open(rp, encoding='utf-8') as fh:
            self.assertIn('台北 09:00 1', fh.read())
        self.assertEqual(self.vf(ct=lambda p: None, report=rp), 1)
        with open(rp, encoding='utf-8') as fh:
            self.assertIn('未 commit 1', fh.read())

    def test_g1_holiday_extends_deadline(self):
        """收到日的次一交易日扣休市日：直接檢查期限函式（2026-12-31 → 2027-01-04 09:00，若 1/1 休市）。"""
        d = VF.commit_deadline(dt.datetime(2026, 12, 31, 10, 31, tzinfo=UTC))
        self.assertEqual(d.astimezone(F.TPE).time(), dt.time(9, 0))
        self.assertGreater(d.astimezone(F.TPE).date(), dt.date(2027, 1, 1))
        self.assertEqual(VF.commit_deadline(dt.datetime(2026, 12, 9, 10, 31, tzinfo=UTC)),
                         dt.datetime(2026, 12, 10, 9, 0, tzinfo=F.TPE))

    def test_g2_duplicate_slot_only_voids_that_slot(self):
        """D-083 G-2：同時段多次實際執行 → 只作廢該時段並揭露，其他時段照常核對（不回 2）。"""
        a = twse_payload()
        self.daily([('200', a), ('200', a)]); self.official(('200', a))
        r = jl(os.path.join(self.pipe, 'runs.jsonl'))[0]
        with open(os.path.join(self.pipe, 'runs.jsonl'), 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(r, ensure_ascii=False) + '\n')
        rp = os.path.join(self.d, 'rep.txt')
        self.assertEqual(self.vf(report=rp), 0)                                          # 12-10 時段仍可通過
        with open(rp, encoding='utf-8') as fh:
            t = fh.read()
        self.assertIn('所屬時段作廢 2', t); self.assertIn('作廢時段（D-083 G-2）1', t); self.assertIn('2026-12-09|18:30', t)

    def test_g2_all_slots_void_fails_not_refuses(self):
        a = twse_payload()
        self.daily([('200', a)]); self.official(('200', a))
        r = jl(os.path.join(self.pipe, 'runs.jsonl'))[-1]
        with open(os.path.join(self.pipe, 'runs.jsonl'), 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(r, ensure_ascii=False) + '\n')
        self.assertEqual(self.vf(), 1)

    def test_g2_refused_duplicate_does_not_void(self):
        """「多次執行」只算實際發出請求者：被工具擋下的重複觸發（refused_duplicate、0 請求）不作廢時段。"""
        a = twse_payload()
        Rp = self.runner([('200', a)], mode='forward', out=self.pipe)
        self.at(2026, 12, 9, 18, 31)
        self.assertEqual(self.fm(Rp, 'twse', '18:30')[0], 0)
        self.at(2026, 12, 9, 18, 50)
        self.assertEqual(self.fm(Rp, 'twse', '18:30')[0], 3)
        self.assertEqual([r['status'] for r in jl(os.path.join(self.pipe, 'runs.jsonl'))][-1], 'refused_duplicate')
        self.official(('200', a))
        rp = os.path.join(self.d, 'rep.txt')
        self.assertEqual(self.vf(report=rp), 0)
        with open(rp, encoding='utf-8') as fh:
            self.assertIn('所屬時段作廢 0', fh.read())

    def test_summary_readonly(self):
        a = twse_payload()
        self.daily([('200', a)])
        before = sorted(os.listdir(self.pipe))
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(VF.main(['--from', '2026-12-01', '--to', '2026-12-31', '--summary'], _official=self.off, _pipeline=self.pipe), 0)
        self.assertIn('2026-12-09|18:30 | twse', buf.getvalue())
        self.assertEqual(sorted(os.listdir(self.pipe)), before)

    def test_empty_is_not_pass(self):
        self.daily([('200', twse_payload())]); self.official(('200', twse_payload()))
        self.assertEqual(self.vf('2027-02-01', '2027-02-28'), 1)


if __name__ == '__main__':
    unittest.main()
