#!/usr/bin/env python3
"""c4d_disp_verify_openapi 單元測試（**不發任何網路請求**：管道側以 c4d_disp_openapi 的假傳輸層與假時鐘實跑產生；官方側快照手造；
休市日檔為暫存複本；commit 時間以注入函式代替 git；暫存目錄測完即刪）。
用法：python3 -I -B agents/c4d/tools/test_c4d_disp_verify_openapi.py -v"""
import contextlib, csv, datetime as dt, hashlib, io, json, os, shutil, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_c4d_disp_openapi as T  # noqa: E402  （同時裝上「不得連網」防呆）
import c4d_disp_verify_openapi as VO  # noqa: E402

O, F = T.O, T.F
UTC = dt.timezone.utc
D0, D1 = '2027-01-04', '2027-01-22'


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='c4d_vo_test_')
        self.hd = T.holdir()
        self.off = os.path.join(self.d, 'verify_official')
        self.pipe = os.path.join(self.d, 'disp_openapi_pipeline')
        os.makedirs(self.off)
        with open(os.path.join(self.off, 'MODE'), 'w', encoding='utf-8') as fh:
            fh.write('prefreeze\n')
        O.resolve_mode(self.pipe, O.MODE)
        self.clk = T.FakeClock()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True); shutil.rmtree(self.hd, ignore_errors=True)

    # ---- 管道側：實跑新工具（假傳輸層）
    def slot(self, tr, y, m, d, hh, mm):
        self.clk.set(dt.datetime(y, m, d, hh, mm, tzinfo=O.TPE))
        with contextlib.redirect_stdout(io.StringIO()):
            return O.main(['--out', self.pipe, '--slot', f'{hh:02d}:{mm:02d}'], transport=tr, clock=self.clk, sleep=self.clk.sleep,
                          holiday_dir=self.hd)

    def ontime(self, p):
        for r in T.jl(os.path.join(self.pipe, 'runs.jsonl')):
            if r.get('snapshot') and os.path.join(self.pipe, r['snapshot']) == p:
                return F.parse_ts(r['received_utc']) + dt.timedelta(minutes=10)
        return None

    # ---- 官方側：手造 prefreeze 紀錄與快照（欄位同 c4d_disp_fetch.OUT_COLS）
    def official(self, market, keys, when, qs='2027-01-01', qe='2027-01-31', name=None):
        recv = when + dt.timedelta(seconds=2)
        stamp = recv.strftime('%Y%m%dT%H%M%S') + '000Z'
        rel = f'snapshots/{name or stamp}_{market}.csv'
        os.makedirs(os.path.join(self.off, 'snapshots'), exist_ok=True)
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=F.OUT_COLS, lineterminator='\n')
        w.writeheader()
        for code, a, s, e in keys:
            w.writerow(dict(market=market, code=code, name='x', announce_date=a, start_date=s, end_date=e, cumulative='', reason='',
                            measure='', content='', first_seen_utc=F.iso(recv), received_utc=F.iso(recv)))
        data = buf.getvalue().encode()
        sha = hashlib.sha256(data).hexdigest()
        with open(os.path.join(self.off, rel), 'wb') as fh:
            fh.write(data)
        with open(os.path.join(self.off, rel + '.sha256'), 'w') as fh:
            fh.write(f'{sha}  {os.path.basename(rel)}\n')
        with open(os.path.join(self.off, 'runs.jsonl'), 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(dict(mode='prefreeze', range_kind='explicit', market=market, status='ok', start_utc=F.iso(when),
                                     received_utc=F.iso(recv), query_start=qs, query_end=qe, snapshot=rel, snapshot_sha256=sha)) + '\n')

    def vo(self, *extra, ct=None, now=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = VO.main(['--from', D0, '--to', D1] + list(extra), _official=self.off, _pipeline=self.pipe,
                         _commit_time=ct or self.ontime, _holiday_dir=self.hd, _now=now)
        return rc, out.getvalue()

    # 共用情境：01-04、01-05 兩晚 18:30，上市 A→A+B，上櫃 C
    A = ('2330', '2027-01-04', '2027-01-05', '2027-01-11')
    B = ('2317', '2027-01-05', '2027-01-06', '2027-01-12')
    C = ('3441', '2027-01-04', '2027-01-05', '2027-01-11')

    def two_nights(self):
        tw1 = [T.tw_row(self.A[0], *self.A[1:])]
        tw2 = tw1 + [T.tw_row(self.B[0], *self.B[1:])]
        tp = T.resp(body=[T.tp_row(self.C[0], *self.C[1:])])
        tr = T.FakeTransport(seq={T.TW_HOST: [T.resp(body=tw1), T.resp(body=tw2)]}, default={T.TP_HOST: tp})
        self.assertEqual(self.slot(tr, 2027, 1, 4, 18, 30), 0)
        self.assertEqual(self.slot(tr, 2027, 1, 5, 18, 30), 0)
        return tr

    def good_official(self, **kw):
        w = kw.pop('when', dt.datetime(2027, 1, 25, 2, 5, tzinfo=UTC))
        self.official('twse', [self.A, self.B], w, **kw)
        self.official('tpex', [self.C], w + dt.timedelta(seconds=5), **kw)


class TestWindows(unittest.TestCase):
    def test_v22_window_bounds_and_differs_from_fetch(self):
        u = lambda *a: dt.datetime(*a, tzinfo=UTC)
        self.assertIsNone(VO.v22_window(u(2027, 1, 4, 2, 0)))                   # 舊窗 1 起點：v2.2 不算
        self.assertEqual(F.pf_window(u(2027, 1, 4, 2, 0)), 'W1')                # c4d_disp_fetch 未改（既有檔不動）
        self.assertIsNone(VO.v22_window(u(2027, 1, 25, 1, 59, 59)))
        self.assertEqual(VO.v22_window(u(2027, 1, 25, 2, 0)), 'W1')
        self.assertIsNone(VO.v22_window(u(2027, 1, 29, 16, 0)))
        self.assertEqual(VO.v22_window(u(2027, 2, 1, 2, 0)), 'W2')
        self.assertEqual(VO.v22_window(u(2027, 3, 31, 15, 59)), 'W3')
        self.assertIsNone(VO.v22_window(u(2027, 3, 31, 16, 0)))
        self.assertEqual(VO.V22_WINDOWS[1:], F.PF_WINDOWS[1:])                   # 只有窗 1 起點不同


class TestVerify(Base):
    def test_pass_union(self):
        self.two_nights(); self.good_official()
        rc, out = self.vo()
        self.assertEqual(rc, 0, out)
        self.assertIn('[twse] A 2 筆／B 2 筆 → 通過', out); self.assertIn('[tpex] A 1 筆／B 1 筆 → 通過', out)
        self.assertIn('（W1；', out)
        self.assertNotIn('早於 --to 的次一交易日', out)

    def test_official_before_v22_w1_not_counted(self):
        self.two_nights()
        self.good_official(when=dt.datetime(2027, 1, 10, 2, 5, tzinfo=UTC))
        rc, out = self.vo()
        self.assertEqual(rc, 1)
        self.assertIn('早於 v2.2 窗 1 起始〔2027-01-25T02:00Z〕者 2 份', out)
        self.assertIn('官方側沒有 v2.2 窗內', out)

    def test_query_end_warning_only(self):
        self.two_nights(); self.good_official(qe='2027-01-22')
        rc, out = self.vo()
        self.assertEqual(rc, 0)
        self.assertIn('早於 --to 的次一交易日 2027-01-25', out)

    def test_query_must_cover_range(self):
        self.two_nights(); self.good_official(qs='2027-01-05')
        self.assertEqual(self.vo()[0], 1)

    def test_pipeline_missing_row_fails(self):
        self.two_nights()
        self.official('twse', [self.A, self.B, ('1101', '2027-01-06', '2027-01-07', '2027-01-13')], dt.datetime(2027, 1, 25, 2, 5, tzinfo=UTC))
        self.official('tpex', [self.C], dt.datetime(2027, 1, 25, 2, 6, tzinfo=UTC))
        rc, out = self.vo()
        self.assertEqual(rc, 1); self.assertIn('只在 A 1：1101', out)

    def test_uncommitted_and_late_not_counted(self):
        self.two_nights(); self.good_official()
        rc, out = self.vo(ct=lambda p: None)
        self.assertEqual(rc, 1); self.assertIn('未 commit 4', out)
        late = lambda p: F.parse_ts(T.jl(os.path.join(self.pipe, 'runs.jsonl'))[0]['received_utc']) + dt.timedelta(days=3)
        rc, out = self.vo(ct=late)
        self.assertEqual(rc, 1); self.assertIn('台北 09:00 4', out)

    def test_slot_void_and_off_schedule_records(self):
        self.two_nights(); self.good_official()
        runs = T.jl(os.path.join(self.pipe, 'runs.jsonl'))
        tw2 = [r for r in runs if r['market'] == 'twse'][1]
        with open(os.path.join(self.pipe, 'runs.jsonl'), 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(dict(tw2, status='fail', snapshot=None)) + '\n')        # 同時段第二次實際請求 → 該時段作廢
            first = [r for r in runs if r['market'] == 'tpex'][0]
            fh.write(json.dumps(dict(first, slot='manual', slot_key='2027-01-04|manual')) + '\n')                     # 不合排定條件（同 sha 另一列）
            fh.write(json.dumps(dict(first, asof='2027-01-03', slot_key='2027-01-03|18:30')) + '\n')
            fh.write(json.dumps(dict(first, slot_key='2027-01-04|21:30', requested=False, status='refused_duplicate')) + '\n')
        rc, out = self.vo()
        self.assertEqual(rc, 1)                                                          # B 鍵只在作廢時段 → 只在 A
        self.assertIn('作廢時段（D-083 G-2）1：twse 2027-01-05|18:30', out)
        self.assertIn('不合排定條件 2', out); self.assertIn('只在 A 1：2317', out)

    def test_refusals(self):
        self.two_nights(); self.good_official()
        old = os.path.join(self.d, 'old'); os.makedirs(old)
        with open(os.path.join(old, 'MODE'), 'w') as fh:
            fh.write('forward\n')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(VO.main(['--from', D0, '--to', D1], _official=self.pipe, _pipeline=self.pipe, _holiday_dir=self.hd), 2)
            self.assertEqual(VO.main(['--from', D0, '--to', D1], _official=self.off, _pipeline=old, _holiday_dir=self.hd), 2)
            self.assertEqual(VO.main(['--from', D1, '--to', D0], _official=self.off, _pipeline=self.pipe), 2)
            self.assertEqual(VO.main(['--from', D0, '--to', D1, '--markets', 'xx'], _official=self.off, _pipeline=self.pipe), 2)
        # 同一快照同時出現在兩側 → 拒絕
        r = [x for x in T.jl(os.path.join(self.pipe, 'runs.jsonl')) if x['status'] == 'ok'][0]
        with open(os.path.join(self.off, 'runs.jsonl'), 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(dict(r, mode='prefreeze', range_kind='explicit', query_start='x', query_end='0')) + '\n')
        rc, out = self.vo()
        self.assertEqual(rc, 2); self.assertIn('同時出現在兩側', out)

    def test_snapshot_sha_tamper_refused(self):
        self.two_nights(); self.good_official()
        r = [x for x in T.jl(os.path.join(self.pipe, 'runs.jsonl')) if x['status'] == 'ok'][0]
        with open(os.path.join(self.pipe, r['snapshot']), 'a', encoding='utf-8') as fh:
            fh.write('x\n')
        self.assertEqual(self.vo()[0], 2)

    def test_report_written_once(self):
        self.two_nights(); self.good_official()
        rep = os.path.join(self.d, 'rep.txt')
        self.assertEqual(self.vo('--report', rep)[0], 0)
        self.assertIn('總結：通過', T.rd(rep))
        self.assertEqual(self.vo('--report', rep)[0], 2)                               # 不覆寫


class TestReadOnly(Base):
    def gap_days(self):
        """上市每時段 ok；上櫃 01-04～01-06 三個 PIT 窗全部 500 → 連續 3 日 pit_gap。"""
        tw = T.resp(body=[T.tw_row(*self.A)])
        tr = T.FakeTransport(default={T.TW_HOST: tw, T.TP_HOST: T.resp('500', b'')})
        seq = [(4, 18, 30), (4, 21, 30), (5, 8, 15), (5, 18, 30), (5, 21, 30), (6, 8, 15), (6, 18, 30), (6, 21, 30), (7, 8, 15)]
        for d, hh, mm in seq:
            self.assertEqual(self.slot(tr, 2027, 1, d, hh, mm), 2)
        return tr

    def test_summary_and_coverage_runbook_command(self):
        self.gap_days()
        before = {n: T.rd(os.path.join(self.pipe, n)) for n in ('runs.jsonl', 'coverage.csv')}
        rc, out = self.vo('--summary', '--coverage', now=dt.datetime(2027, 1, 7, 2, 0, tzinfo=UTC))
        self.assertEqual(rc, 0, out)
        self.assertIn('| 2027-01-04|18:30 | tpex | fail（HTTP 500） | 1 |', out)
        self.assertIn('[tpex] 交易日列 3；gap_type pit_gap×3；pit_gap 3 日（2027-01-04、2027-01-05、2027-01-06）；最長 obs_gap_run 3；api_lag 0；內容同前一窗 0 日（不是缺口）', out)
        self.assertIn('通知資料組與 MON', out); self.assertNotIn('8.6(d) 候選缺口', out)
        self.assertIn('[twse] 交易日列 3；gap_type none×3；', out)
        self.assertIn('內容同前一窗 2 日（不是缺口）', out)                            # 上市每窗回同一本文                        # 01-07 的 18:30 尚未到 → 無列
        self.assertIn('unfetched fail×9', out)
        self.assertIn('重算比對：不一致 0', out); self.assertNotIn('缺休市表', out)
        self.assertEqual(before, {n: T.rd(os.path.join(self.pipe, n)) for n in before})  # 只讀

    def test_coverage_detects_tampered_row_and_stuck_pending(self):
        tr = self.gap_days()
        self.assertEqual(self.slot(tr, 2027, 1, 7, 18, 30), 2)                          # 01-07 窗開始、記為 pending
        p = os.path.join(self.pipe, 'coverage.csv')
        with open(p, encoding='utf-8') as fh:
            rows = list(csv.DictReader(fh))
        bad = dict([r for r in rows if r['market'] == 'tpex' and r['tpe_date'] == '2027-01-05'][-1], gap_type='none', obs_gap_run='0', pit_ok='1')
        with open(p, 'a', encoding='utf-8', newline='') as fh:
            csv.DictWriter(fh, fieldnames=O.COVERAGE_COLS, lineterminator='\n').writerow(bad)
        rc, out = self.vo('--coverage', now=dt.datetime(2027, 1, 8, 3, 0, tzinfo=UTC))   # 01-07 窗已過 → 紀錄停在 pending
        self.assertEqual(rc, 0)
        self.assertIn('不一致 1（2027-01-05：pit_ok,gap_type,obs_gap_run）', out)
        self.assertIn('紀錄停在 pending、重算已結束 1（2027-01-07→pit_gap）', out)

    def test_coverage_no_file_and_mode_refusal(self):
        rc, out = self.vo('--coverage')
        self.assertEqual(rc, 0); self.assertIn('檔案不存在或無資料列', out)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(VO.main(['--from', D0, '--to', D1, '--coverage'], _official=self.off, _pipeline=self.off, _holiday_dir=self.hd), 2)

    def test_coverage_gap_86d(self):
        tw = T.resp(body=[T.tw_row(*self.A)])
        tr = T.FakeTransport(default={T.TW_HOST: tw, T.TP_HOST: T.resp('503', b'')})
        days = [4, 5, 6, 7, 8, 11]
        for i, d in enumerate(days[:-1]):
            self.slot(tr, 2027, 1, d, 18, 30); self.slot(tr, 2027, 1, d, 21, 30); self.slot(tr, 2027, 1, days[i + 1], 8, 15)
        rc, out = self.vo('--coverage', '--markets', 'tpex', now=dt.datetime(2027, 1, 11, 1, 0, tzinfo=UTC))
        self.assertIn('最長 obs_gap_run 5', out); self.assertIn('8.6(d) 候選缺口', out); self.assertNotIn('[twse]', out)

    def test_runbook_v2_draft_command_uses_this_tool(self):
        txt = T.rd(os.path.join(O.HERE, 'RUNBOOK_v2_DRAFT.txt'))
        self.assertIn('agents/c4d/tools/c4d_disp_verify_openapi.py --from <月初> --to <月底> --summary --coverage', txt)
        self.assertNotIn('尚未撰寫', txt)


if __name__ == '__main__':
    unittest.main()
