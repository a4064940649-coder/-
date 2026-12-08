#!/usr/bin/env python3
"""C4-B T1 工具測試（只用合成資料；不讀任何真實價格、nav、報酬或真實 vintage 表；EF15M01 只讀表頭）。
執行：cd research/tw_stock_selection && TMPDIR=<暫存目錄> python3 -I -B agents/c4b/tools/test_c4b.py
核准：測試在系統暫存目錄自產核准檔（D-071 B1）；預設核准路徑 agents/c4b/CODE_C4B.sha256 不會被建立或讀為通過。"""
import csv, gzip, hashlib, io, json, os, subprocess, sys, tempfile, unittest
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c4b_signal as S      # noqa: E402
import c4b_t1 as T          # noqa: E402
import numpy as np          # noqa: E402
import pandas as pd         # noqa: E402

SHA0 = 'a' * 64
EV = 'e' * 64               # 認定證據 sha（合成）
URL0 = 'https://www.cbc.gov.tw/tw/cp-302-000000-synthetic-1.html'


def _rb(p):
    with open(p, 'rb') as f:
        return f.read()


def vrow(dm, rel, m1b, m2, kj='日平均', note='', url=URL0, sha=SHA0):
    return [dm, rel, m1b, m2, kj, url, sha, note]


def write_vintage(d, rows, name='vintage.csv'):
    p = os.path.join(d, name)
    with open(p, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f, lineterminator='\n'); w.writerow(S.VINTAGE_HEADER); w.writerows(rows)
    return p


def base_rows():
    """合成 vintage（數字為虛構）：2026-05～2026-10 已公布；2026-11 於 2026-12-23 公布。"""
    return [vrow('2026-05', '2026-06-24', '5.10', '5.00'),
            vrow('2026-06', '2026-07-23', '5.20', '5.00'),
            vrow('2026-07', '2026-08-25', '5.30', '5.00'),
            vrow('2026-08', '2026-09-23', '6.00', '6.10'),     # gap −0.10
            vrow('2026-09', '2026-10-27', '6.00', '6.20'),     # gap −0.20
            vrow('2026-10', '2026-11-23', '6.00', '6.30'),     # gap −0.30
            vrow('2026-11', '2026-12-23', '6.40', '6.20')]     # gap  0.20 → margin(2027-01)＝0.30＞0 → 0050


def more_rows(jan=('6.50', '6.40')):
    """2026-12 gap −0.40（2027-02 margin −0.20 → 現金）；2027-01 預設 gap 0.10（2027-03 margin 0.40 → 0050）。"""
    return base_rows() + [vrow('2026-12', '2027-01-25', '6.00', '6.40'), vrow('2027-01', '2027-02-24', jan[0], jan[1])]


def f_calendar():
    """合成市場日曆：週一～五，去掉 2027-01-01。"""
    ds = pd.bdate_range('2026-12-01', '2027-06-30')
    return [d.strftime('%Y-%m-%d') for d in ds if d != pd.Timestamp('2027-01-01')]


def write_lines(d, name, lines):
    p = os.path.join(d, name)
    with open(p, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    return p


def make_approval(d, code_dir=HERE):
    """系統暫存目錄內自產核准檔（嚴格格式）。回 (路徑, sha)。"""
    lines = ['%s  %s' % (S.sha256_file(os.path.join(code_dir, os.path.basename(rel))), rel) for rel in S.CODE_FILES]
    p = write_lines(d, 'CODE_C4B.sha256', lines)
    return p, S.sha256_file(p)


class SynthD:
    """合成 D（IDX、C、TRADED、rf、t0）。價格為亂數，不是任何真實資料。不帶任何豁免屬性。"""

    def __init__(self, base, cal, seed=7, rf=0.00005, halts=()):
        self.IDX = pd.DatetimeIndex(sorted(set([pd.Timestamp(base)] + [pd.Timestamp(x) for x in cal if x >= base])))
        rng = np.random.default_rng(seed)
        self.C = 100 * np.cumprod(1 + rng.normal(0.0004, 0.01, len(self.IDX)))
        self.TRADED = np.array([d.strftime('%Y-%m-%d') not in set(halts) for d in self.IDX])
        self.rf = np.full(len(self.IDX), rf)
        self.t0 = 0


def h_calendar():
    """合成 H 段日曆：2004-06-30 起週一～五，刪去部分非月初日，使 2004-07-01～2007-11-30 恰好 849 日（第六節）。"""
    ds = [d.strftime('%Y-%m-%d') for d in pd.bdate_range('2004-06-30', '2007-12-31')]
    win = [d for d in ds if '2004-07-01' <= d <= '2007-11-30']
    drop, k = set(), len(win) - 849
    for d in win:
        if k <= 0:
            break
        if int(d[8:]) >= 15 and d != '2007-11-30':
            drop.add(d); k -= 1
    return [d for d in ds if d not in drop]


def load(d, rows):
    return S.load_vintage(write_vintage(d, rows))[0]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = self.tmp.name
        self.ap, self.apsha = make_approval(self.d)
        self.calp = write_lines(self.d, 'cal.txt', f_calendar())
        self.led = os.path.join(self.d, 'forward', 'SIGNAL_LEDGER.csv')
        self.vp = os.path.join(self.d, 'vintage.csv')

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, rows, through='2027-01', extra=(), as_of='2027-01-05', t3='fixed'):
        write_vintage(self.d, rows)
        return S.main(['--through', through, '--calendar', self.calp, '--t3', t3, '--vintage', self.vp, '--ledger', self.led,
                       '--as-of', as_of, '--approval', self.ap, '--approval-sha', self.apsha] + list(extra))

    def ledger(self):
        return S.read_ledger(self.led)

    def run_f(self, D, through, **kw):
        return T.run_t1(D, 'F', ledger_path=self.led, vintage_path=self.vp, through_month=through,
                        approval_path=self.ap, approval_sha=self.apsha, **kw)

    def ledger_through(self, rows, months):
        """逐月以當月執行日為 as_of 寫帳（模擬每月例行執行）。"""
        cal = f_calendar()
        for ym in months:
            rc = self.cli(rows, through=ym, as_of=S.exec_date(cal, ym))
            self.assertIn(rc, (0, 2), ym)


class TestRules(Base):
    # R-01 ------------------------------------------------------------
    def test_R01_daily_average_and_text_rules(self):
        rows = base_rows()
        rows[6] = vrow('2026-11', '2026-12-23', '6.40', '6.20', kj='月底')
        r = S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))
        self.assertEqual(r['status'], S.ST_INCOMPLETE); self.assertIn('日平均', r['reason'])
        for note in ('解析：table_only', '⚠貨幣總計數段未見「日平均」字樣，口徑待人工確認', '新聞稿文字與表不一致（文字 6.40/6.20；表 6.4/6.3），取表'):
            rows[6] = vrow('2026-11', '2026-12-23', '6.40', '6.20', note=note)
            self.assertEqual(S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))['status'], S.ST_INCOMPLETE, note)
        rows[6] = vrow('2026-11', '2026-12-23', '6.40', '6.20', note='新聞稿文字與表不一致（文字 6.40/6.20；表 6.4/6.3），取文字')
        r = S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))
        self.assertEqual(r['status'], S.ST_DONE); self.assertIn('取文字', r['events'])
        rows[6] = vrow('2026-11', '2026-12-23', '6.40', '6.20', note='同資料月另有 1 則：2026-12-30 6.41/6.20')
        r = S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))
        self.assertEqual((r['status'], r['L_m1b_yoy']), (S.ST_DONE, '6.40')); self.assertIn('最早', r['events'])

    def test_R01_duplicate_month_and_header(self):
        with self.assertRaises(S.FormatError):
            load(self.d, base_rows() + [vrow('2026-11', '2026-12-30', '6.41', '6.20')])
        p = write_lines(self.d, 'bad.csv', ['data_month,release_date', '2026-11,2026-12-23'])
        with self.assertRaises(S.FormatError):
            S.load_vintage(p)

    def test_R01_number_format(self):
        for bad in ('6.401', 'N/A', '', ' 6.40', '6,40', '1e1'):
            rows = base_rows(); rows[6] = vrow('2026-11', '2026-12-23', bad, '6.20')
            self.assertEqual(S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))['status'], S.ST_INCOMPLETE, bad)
        rows = base_rows(); rows[6] = vrow('2026-11', '2026-12-23', '6.4', '6.2')     # 末位 0 省略（D-070 OQ-02）
        self.assertEqual(S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))['margin'], '0.30')

    # R-02 ------------------------------------------------------------
    def test_R02_decimal_exact_gap(self):
        self.assertEqual(S.gap(Decimal('0.3'), Decimal('0.1')), Decimal('0.2'))
        self.assertNotEqual(0.3 - 0.1, 0.2)
        with self.assertRaises(AssertionError):
            S.gap(0.3, 0.1)

    # R-03 ------------------------------------------------------------
    def test_R03_months_and_margin(self):
        r = S.decide('2027-01-05', S.STATE_CASH, load(self.d, base_rows()))
        self.assertEqual((r['L'], r['L_minus_3']), ('2026-11', '2026-08'))
        self.assertEqual((r['gap_L'], r['gap_L3'], r['margin']), ('0.20', '-0.10', '0.30'))
        r = S.decide('2027-02-02', S.STATE_CASH, load(self.d, base_rows() + [vrow('2026-12', '2027-01-25', '6.00', '6.00')]))
        self.assertEqual((r['L'], r['L_minus_3'], r['margin']), ('2026-12', '2026-09', '0.20'))

    def test_R03_float_trap(self):
        self.assertGreater((0.3 - 0.1) - (0.7 - 0.5), 0)
        rows = base_rows(); rows[3] = vrow('2026-08', '2026-09-23', '0.70', '0.50'); rows[6] = vrow('2026-11', '2026-12-23', '0.30', '0.10')
        r = S.decide('2027-01-05', S.STATE_0050, load(self.d, rows))
        self.assertEqual((r['margin'], r['target_state'], r['trade']), ('0.00', S.STATE_CASH, '是'))

    # R-04 ------------------------------------------------------------
    def test_R04_hold_rule_and_tie(self):
        self.assertEqual(S.target_from_margin(Decimal('0.01')), S.STATE_0050)
        self.assertEqual(S.target_from_margin(Decimal('0.00')), S.STATE_CASH)
        self.assertEqual(S.target_from_margin(Decimal('-0.01')), S.STATE_CASH)
        rows = base_rows(); rows[6] = vrow('2026-11', '2026-12-23', '6.10', '6.20')
        r = S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))
        self.assertEqual((r['margin'], r['target_state'], r['target_weight']), ('0.00', S.STATE_CASH, '0.0'))
        self.assertIn('平手', r['events'])

    # R-05 ------------------------------------------------------------
    def test_R05_release_strictly_before_x(self):
        rows = base_rows(); rows[6] = vrow('2026-11', '2027-01-05', '6.40', '6.20')
        self.assertEqual(S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))['status'], S.ST_R06)
        rows[6] = vrow('2026-11', '2027-01-04', '6.40', '6.20')
        self.assertEqual(S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))['status'], S.ST_DONE)
        rows = base_rows(); rows[3] = vrow('2026-08', '2027-01-06', '6.00', '6.10')
        self.assertEqual(S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))['status'], S.ST_R06)

    # R-06 ------------------------------------------------------------
    def test_R06_hold_previous_no_trade(self):
        rows = base_rows()[:-1]
        att = S.parse_attest(['2026-11=unreleased@2027-01-05:' + EV], '2027-01-05')
        r = S.decide('2027-01-05', S.STATE_0050, load(self.d, rows), attest=att, as_of='2027-01-05')
        self.assertEqual((r['status'], r['target_state'], r['trade'], r['r06_event']), (S.ST_R06, S.STATE_0050, '否', '是'))
        self.assertEqual((r['margin'], r['attest_evidence_sha256']), ('', EV))
        att = S.parse_attest(['2026-11=absent_in_release@2026-12-23:' + EV], '2027-01-05')
        self.assertEqual(S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows), attest=att, as_of='2027-01-05')['status'], S.ST_R06)
        att = S.parse_attest(['2026-11=unreleased@2027-01-02:' + EV], '2027-01-02')           # x 未到 → 待定
        self.assertEqual(S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows), attest=att, as_of='2027-01-02')['status'], S.ST_PENDING)

    def test_R06_attest_rules_I2(self):
        with self.assertRaises(S.FormatError):                                              # 未來日期
            S.parse_attest(['2026-11=unreleased@2027-01-05:' + EV], '2026-12-20')
        with self.assertRaises(S.FormatError):                                              # unreleased 須當日出具
            S.parse_attest(['2026-11=unreleased@2027-01-04:' + EV], '2027-01-05')
        with self.assertRaises(S.FormatError):                                              # 證據 sha 必填
            S.parse_attest(['2026-11=unreleased@2027-01-05'], '2027-01-05')
        rows = base_rows()[:-1]
        att = S.parse_attest(['2026-11=absent_in_release@2026-12-23:' + EV], '2026-12-24')  # as_of＜x → 待定
        self.assertEqual(S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows), attest=att, as_of='2026-12-24')['status'], S.ST_PENDING)

    def test_R06_not_applicable_when_released_but_missing(self):
        rows = base_rows()[:-1]
        att = S.parse_attest(['2026-11=released@2026-12-23:' + EV], '2027-01-05')
        r = S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows), attest=att, as_of='2027-01-05')
        self.assertEqual(r['status'], S.ST_INCOMPLETE); self.assertIn('不適用 R-06', r['reason'])
        r = S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))
        self.assertEqual(r['status'], S.ST_INCOMPLETE); self.assertIn('fail-closed', r['reason'])

    def test_R06_after_incomplete_is_incomplete(self):
        cal = f_calendar()
        xs = [S.exec_date(cal, m) for m in ('2027-01', '2027-02')]
        att = S.parse_attest(['2026-12=unreleased@2027-02-02:' + EV], '2027-02-02')
        seq = S.run_sequence(xs, load(self.d, base_rows()[:-1]), attest=att, as_of='2027-02-02', calendar=cal)
        self.assertEqual([r['status'] for r in seq], [S.ST_INCOMPLETE, S.ST_INCOMPLETE])

    # R-07 ------------------------------------------------------------
    def test_R07_initial_values_frozen_in_ledger(self):
        self.assertEqual(self.cli(base_rows()), 0)
        rows = more_rows(); rows[3] = vrow('2026-08', '2026-09-23', '6.05', '6.10')      # 有人改了 2026-08 初值
        b = _rb(self.led)
        self.assertEqual(self.cli(rows, through='2027-02', as_of='2027-02-02'), 2)        # 2027-01 不符：該月不寫
        L = self.ledger()
        self.assertEqual([r['exec_month'] for r in L], ['2027-01', '2027-02'])
        self.assertTrue(_rb(self.led).startswith(b))

    # R-08 ------------------------------------------------------------
    def test_R08_exec_date_second_trading_day(self):
        cal = f_calendar()
        self.assertEqual(S.exec_date(cal, '2027-01'), '2027-01-05')
        self.assertEqual(S.exec_date(cal, '2027-02'), '2027-02-02')
        with self.assertRaises(S.FormatError):
            S.exec_date(cal, '2027-12')

    def test_R08_engine_timing(self):
        self.assertEqual(self.cli(base_rows()), 0)
        D = SynthD('2026-12-31', f_calendar())
        sim = self.run_f(D, '2027-01')
        x = pd.Timestamp('2027-01-05'); i = list(D.IDX).index(x)
        self.assertEqual(sim['x'].iloc[i - 1], 0.0)
        self.assertEqual(sim['x'].loc[x], 1.0)
        gross = sim['nav'].iloc[i] + sim['cost'].iloc[i]
        self.assertAlmostEqual(gross / sim['nav'].iloc[i - 1] - 1, D.rf[i], places=12)       # x 當日報酬由 x−1 收盤後狀態（現金）決定
        self.assertAlmostEqual(sim['ret'].iloc[i + 1], D.C[i + 1] / D.C[i] - 1, places=12)
        self.assertEqual(T.build_targets(D.IDX, D.t0, self.ledger()), {i - 1: 1.0})

    def test_R08_ledger_x_not_in_index_refused(self):
        self.assertEqual(self.cli(base_rows()), 0)
        cal2 = [d for d in f_calendar() if d != '2027-01-05']                               # D 的日曆與帳上日曆不同
        with self.assertRaises(T.RefuseRun):
            self.run_f(SynthD('2026-12-31', cal2), '2027-01')

    # R-09 ------------------------------------------------------------
    def test_R09_start_all_cash(self):
        self.assertEqual(self.cli(base_rows()), 0)
        D = SynthD('2026-12-31', f_calendar())
        sim = self.run_f(D, '2027-01')
        self.assertEqual(sim['nav'].iloc[0], 1e7); self.assertEqual(sim['x'].iloc[0], 0.0)
        self.assertAlmostEqual(sim['ret'].iloc[1], D.rf[1], places=15)
        self.assertEqual(self.ledger()[0]['prev_state'], S.STATE_CASH)
        with self.assertRaises(T.RefuseRun):
            self.run_f(SynthD('2026-12-30', f_calendar()), '2027-01')

    # R-10 ------------------------------------------------------------
    def test_R10_costs(self):
        self.ledger_through(more_rows(jan=('6.00', '6.40')), ['2027-01', '2027-02', '2027-03'])   # 0050、現金、現金
        self.assertEqual([r['target_state'] for r in self.ledger()], [S.STATE_0050, S.STATE_CASH, S.STATE_CASH])
        D = SynthD('2026-12-31', f_calendar())
        s1 = self.run_f(D, '2027-03'); s2 = self.run_f(D, '2027-03', cost_mult=2.0)
        b, s, n = pd.Timestamp('2027-01-05'), pd.Timestamp('2027-02-02'), pd.Timestamp('2027-03-02')
        self.assertAlmostEqual(s1['cost'].loc[b], T.B14.etf_trade_cost(s1['traded_value'].loc[b], 1), places=9)
        self.assertAlmostEqual(s1['cost'].loc[s], T.B14.etf_trade_cost(s1['traded_value'].loc[s], -1), places=9)
        self.assertAlmostEqual(s1['cost'].loc[b] / s1['traded_value'].loc[b], 0.001425 * 0.28 + 0.001, places=12)
        self.assertAlmostEqual(s1['cost'].loc[s] / s1['traded_value'].loc[s], 0.001425 * 0.28 + 0.002, places=12)
        self.assertEqual(s1['cost'].loc[n], 0.0)
        self.assertAlmostEqual(s2['cost'].loc[b], 2 * s1['cost'].loc[b], places=6)
        with self.assertRaises(T.RefuseRun):
            self.run_f(D, '2027-03', cost_mult=1.5)

    # R-11 ------------------------------------------------------------
    def test_R11_cash_leg_rf(self):
        rows = base_rows(); rows[6] = vrow('2026-11', '2026-12-23', '6.00', '6.20')     # margin −0.10 → 現金
        self.assertEqual(self.cli(rows), 0)
        D = SynthD('2026-12-31', f_calendar(), rf=0.00011)
        sim = self.run_f(D, '2027-01')
        self.assertTrue(np.allclose(sim['ret'].iloc[1:].values, 0.00011, rtol=0, atol=1e-15))

    # R-12 ------------------------------------------------------------
    def test_R12_halt_deferral(self):
        cal = f_calendar()
        self.assertEqual(S.r12_exec(cal, '2027-01-05', {'2027-01-05', '2027-01-06'}), (True, '2027-01-07'))
        hp = write_lines(self.d, 'halts.txt', ['2027-01-05'])
        self.assertEqual(self.cli(base_rows(), extra=['--halt-days', hp]), 0)
        r = self.ledger()[0]
        self.assertEqual((r['r12_event'], r['r12_exec_date'], r['target_state']), ('是', '2027-01-06', S.STATE_0050))
        self.assertEqual(r['halt_days_sha256'], S.sha256_file(hp))
        D = SynthD('2026-12-31', cal, halts=['2027-01-05'])
        self.assertEqual(T.build_targets(D.IDX, D.t0, self.ledger()), {list(D.IDX).index(pd.Timestamp('2027-01-05')) - 1: 1.0})
        sim = self.run_f(D, '2027-01')
        self.assertEqual(sim['x'].loc['2027-01-05'], 0.0); self.assertEqual(sim['x'].loc['2027-01-06'], 1.0)

    # R-13 ------------------------------------------------------------
    def test_R13_locks(self):
        T.verify_locks()
        old = dict(T.LOCKED)
        try:
            T.LOCKED['benchmark/benchlib_v14.py'] = '0' * 64
            with self.assertRaises(T.RefuseRun):
                T.verify_locks()
        finally:
            T.LOCKED.clear(); T.LOCKED.update(old)

    def test_R13_real_data_class_refused_under_test_approval(self):
        self.assertEqual(self.cli(base_rows()), 0)
        D = T.B15.Data.__new__(T.B15.Data)               # 不載入任何資料，只取型別
        with self.assertRaises(T.RefuseRun):
            self.run_f(D, '2027-01')

    # R-14 ------------------------------------------------------------
    def _ef15(self, months, vals=None, header=None, name='EF15M01.csv.gz'):
        hdr = list(header or real_ef15_header())
        buf = io.StringIO(); w = csv.writer(buf, lineterminator='\n'); w.writerow(hdr)
        for k, m in enumerate(months):
            r = [m.replace('-', 'M')] + ['0'] * (len(hdr) - 1)
            a, b = (vals or {}).get(m, ('%.5f' % (5 + np.sin(k)), '5.00000'))
            r[S.EF15_COL_M1B] = a; r[S.EF15_COL_M2] = b
            w.writerow(r)
        p = os.path.join(self.d, name)
        with gzip.open(p, 'wt', encoding='utf-8') as f:
            f.write(buf.getvalue())
        return p, S.sha256_file(p)

    def test_R14_real_header_zero_based(self):
        h = S.ef15_header_check(S.DEFAULT_EF15)                     # 真實檔：只讀表頭，核對 sha 與 0 起算欄名
        self.assertEqual((len(h), h[28], h[30]), (31, S.EF15_HDR_M1B, S.EF15_HDR_M2))
        self.assertIn('原始值', h[27]); self.assertIn('原始值', h[29])  # 1 起算會讀到存量

    def test_R14_ef15_revised_rounding_and_locks(self):
        p, sha = self._ef15(['2004-02', '2004-03', '2004-04'],
                            vals={'2004-02': ('1.00500', '2.67500'), '2004-03': ('-1.00500', '0.00400'), '2004-04': ('', '1')})
        e = S.ef15_revised(p, expect_sha=sha)
        self.assertEqual(e['2004-02'], (Decimal('1.01'), Decimal('2.68')))
        self.assertEqual(round(2.675, 2), 2.67)
        self.assertEqual(e['2004-03'], (Decimal('-1.01'), Decimal('0.00')))
        self.assertNotIn('2004-04', e)
        with self.assertRaises(S.Refuse):
            S.ef15_revised(p)                                      # sha 不符寫死值
        hdr = real_ef15_header(); hdr = hdr[:1] + hdr[2:] + ['x']  # 欄位左移一格（1 起算情形）
        p2, sha2 = self._ef15(['2004-02'], header=hdr, name='shift.csv.gz')
        with self.assertRaises(S.Refuse):
            S.ef15_revised(p2, expect_sha=sha2)

    def test_R14_H_segment_sequence_and_engine(self):
        p, sha = self._ef15(S.ym_range('2004-02', '2007-09'))
        cal = h_calendar()
        seq = S.h_sequence(S.ef15_revised(p, expect_sha=sha), cal)
        self.assertEqual((len(seq), seq[0]['x'], seq[0]['L'], seq[0]['L_minus_3'], seq[-1]['L']), (41, '2004-07-02', '2004-05', '2004-02', '2007-09'))
        self.assertTrue(all(r['status'] == S.ST_DONE for r in seq))
        D = SynthD('2004-06-30', cal)
        sim = T.run_t1(D, 'H', ef15_path=p, ef15_sha=sha, approval_path=self.ap, approval_sha=self.apsha)
        out = T.export_series(sim, D, '2007-11-30', 'H')
        self.assertEqual((out['strategy_start'], out['oos_end'], out['n']), (pd.Timestamp('2004-07-01'), pd.Timestamp('2007-11-30'), 849))
        with self.assertRaises(T.RefuseRun):
            T.export_series(sim, D, '2007-11-29', 'H')
        D2 = SynthD('2004-06-30', [d.strftime('%Y-%m-%d') for d in pd.bdate_range('2004-06-30', '2007-12-31')])   # 891 日 ≠ 849
        sim2 = T.run_t1(D2, 'H', ef15_path=p, ef15_sha=sha, approval_path=self.ap, approval_sha=self.apsha)
        with self.assertRaises(T.RefuseRun):
            T.export_series(sim2, D2, '2007-11-30', 'H')
        p3, sha3 = self._ef15([m for m in S.ym_range('2004-02', '2007-09') if m != '2005-01'], name='miss.csv.gz')
        with self.assertRaises(T.RefuseRun):
            T.run_t1(D, 'H', ef15_path=p3, ef15_sha=sha3, approval_path=self.ap, approval_sha=self.apsha)

    def test_R14_H_cli_signal_only(self):
        p, sha = self._ef15(S.ym_range('2004-02', '2007-09'))
        hc = write_lines(self.d, 'hcal.txt', h_calendar())
        rc = S.main(['--segment', 'H', '--calendar', hc, '--ef15', p, '--ef15-sha', sha, '--approval', self.ap, '--approval-sha', self.apsha])
        self.assertEqual(rc, 0); self.assertFalse(os.path.exists(self.led))


_HDR = []


def real_ef15_header():
    """真實 EF15M01 表頭（只讀第一行；不讀數值）。"""
    if not _HDR:
        _HDR.extend(S.ef15_header_check(S.DEFAULT_EF15))
    return list(_HDR)


class TestApprovalB1(Base):
    def test_default_path_refuses_while_pin_empty(self):
        with self.assertRaises(S.Refuse) as cm:
            S._load_pin(HERE)
        self.assertIn('未填', str(cm.exception))
        with self.assertRaises(S.Refuse):
            S.verify_approval()
        write_vintage(self.d, base_rows())
        rc = S.main(['--through', '2027-01', '--calendar', self.calp, '--t3', 'fixed', '--vintage', self.vp, '--ledger', self.led, '--as-of', '2027-01-05'])
        self.assertEqual(rc, 1); self.assertFalse(os.path.exists(self.led))
        with self.assertRaises(T.RefuseRun):
            T.run_t1(SynthD('2026-12-31', f_calendar()), 'F', ledger_path=self.led, vintage_path=self.vp, through_month='2027-01')

    def test_strict_format_and_sha(self):
        good = _rb(self.ap).decode()
        bads = (good + 'extra\n', good.replace('\n', '\r\n'), good.rstrip('\n'), good.replace('  ', ' '),
                '\n'.join(reversed(good.strip().split('\n'))) + '\n', good.split('\n')[0] + '\n', '\ufeff' + good)
        for k, bad in enumerate(bads):
            p = os.path.join(self.d, 'bad%d.sha256' % k)
            with open(p, 'w', newline='', encoding='utf-8') as f:
                f.write(bad)
            with self.assertRaises(S.Refuse, msg=repr(bad[:40])):
                S.verify_approval(p, S.sha256_file(p))
        with self.assertRaises(S.Refuse):
            S.verify_approval(self.ap, '0' * 64)                  # 核准檔 sha 不符
        self.assertEqual(S.verify_approval(self.ap, self.apsha), self.apsha)

    def test_non_tmp_paths_refused(self):
        with self.assertRaises(S.Refuse):
            S.verify_approval(os.path.join(HERE, 'TEST_LOG.txt'), 'f' * 64)        # 非暫存目錄
        with self.assertRaises(S.Refuse):
            S.verify_approval(self.ap, self.apsha, data_paths=[S.DEFAULT_VINTAGE])  # 測試核准不得碰真實輸入
        with self.assertRaises(S.Refuse):
            S.verify_approval(self.ap, None)

    def test_code_change_refused(self):
        d2 = os.path.join(self.d, 'tools'); os.makedirs(d2)
        for fn in ('c4b_signal.py', 'c4b_t1.py', 'approval_pin.txt'):
            with open(os.path.join(HERE, fn), encoding='utf-8') as f:
                src = f.read()
            with open(os.path.join(d2, fn), 'w', encoding='utf-8') as f:
                f.write(src + ('\n# modified\n' if fn == 'c4b_t1.py' else ''))
        with self.assertRaises(S.Refuse):
            S.verify_approval(self.ap, self.apsha, code_dir=d2)


class TestScenarios(Base):
    """2026-11 首筆端到端演練（合成數字）與未公布、格式不符、403 三情境。"""

    def test_E2E_first_forward_2026_11(self):
        self.assertEqual(self.cli(base_rows(), as_of='2026-12-24'), 0)                      # 12-24 已可算出 2027-01 列
        L = self.ledger(); self.assertEqual(len(L), 1); r = L[0]
        self.assertEqual((r['x'], r['L'], r['L_minus_3'], r['as_of']), ('2027-01-05', '2026-11', '2026-08', '2026-12-24'))
        self.assertEqual((r['L_m1b_yoy'], r['L_m2_yoy'], r['L_release_date']), ('6.40', '6.20', '2026-12-23'))
        self.assertEqual((r['L3_m1b_yoy'], r['L3_m2_yoy'], r['L3_release_date']), ('6.00', '6.10', '2026-09-23'))
        self.assertEqual((r['gap_L'], r['gap_L3'], r['margin']), ('0.20', '-0.10', '0.30'))
        self.assertEqual((r['prev_state'], r['target_state'], r['target_weight'], r['trade'], r['status']),
                         (S.STATE_CASH, S.STATE_0050, '1.0', '是', S.ST_DONE))
        self.assertEqual((r['prereg_sha256'], r['approval_sha256'], r['calendar_sha256']), (S.PREREG_SHA256, self.apsha, S.sha256_file(self.calp)))
        for k in r:
            self.assertNotRegex(k, 'ret|nav|pnl|報酬')
        b1 = _rb(self.led)
        self.assertEqual(self.cli(base_rows()), 0); self.assertEqual(_rb(self.led), b1)    # 重跑不重寫
        self.ledger_through(more_rows(), ['2027-02', '2027-03'])
        self.assertTrue(_rb(self.led).startswith(b1))
        L = self.ledger()
        self.assertEqual([x['target_state'] for x in L], [S.STATE_0050, S.STATE_CASH, S.STATE_0050])
        D = SynthD('2026-12-31', f_calendar())
        sim = self.run_f(D, '2027-03')
        out = T.export_series(sim, D, '2027-03-31', 'F')
        self.assertEqual((out['strategy_start'], out['oos_end']), (pd.Timestamp('2027-01-04'), pd.Timestamp('2027-03-31')))
        self.assertEqual(out['signal_ledger_sha256'], S.sha256_file(self.led)); self.assertEqual(out['vintage_sha256'], S.sha256_file(self.vp))
        self.assertEqual((out['pandas_version'], out['manifest_sha256'], len(out['series_sha256'])), (pd.__version__, None, 64))
        self.assertEqual(sim['x'].loc['2027-02-02'], 0.0); self.assertEqual(sim['x'].loc['2027-03-02'], 1.0)
        self.assertEqual(T.export_series(sim, D, '2027-04-01', 'F')['oos_end'], pd.Timestamp('2027-04-01'))
        with self.assertRaises(T.RefuseRun):
            T.export_series(sim, D, '2027-04-03', 'F')                                      # 4 月執行日無訊號
        with self.assertRaises(T.RefuseRun):
            self.run_f(D, '2027-03', manifest_sha256='0' * 64)                             # MANIFEST sha 不符

    def test_E2E_m1_future_months_not_written(self):
        self.assertEqual(self.cli(more_rows(), through='2027-06', as_of='2026-12-24'), 0)
        self.assertEqual([r['exec_month'] for r in self.ledger()], ['2027-01'])

    def test_E2E_tampered_final_row(self):
        self.assertEqual(self.cli(base_rows()), 0)
        rows = base_rows(); rows[6] = vrow('2026-11', '2026-12-23', '6.10', '6.20')
        b = _rb(self.led)
        self.assertEqual(self.cli(rows), 2); self.assertEqual(_rb(self.led), b)             # 該月不寫、不覆寫

    def test_S1_unpublished(self):
        rows = base_rows()[:-1]
        self.assertEqual(self.cli(rows, extra=['--attest', '2026-11=unreleased@2027-01-04:' + EV], as_of='2027-01-04'), 3)
        self.assertFalse(os.path.exists(self.led))
        self.assertEqual(self.cli(rows, extra=['--attest', '2026-11=unreleased@2027-01-05:' + EV]), 0)
        r = self.ledger()[0]
        self.assertEqual((r['status'], r['r06_event'], r['target_state'], r['trade'], r['attest_evidence_sha256']),
                         (S.ST_R06, '是', S.STATE_CASH, '否', EV))
        D = SynthD('2026-12-31', f_calendar())
        self.assertEqual(T.build_targets(D.IDX, D.t0, self.ledger()), {})
        sim = self.run_f(D, '2027-01'); self.assertTrue((sim['x'] == 0).all())               # 引擎依帳上認定重算一致
        b = _rb(self.led)
        rows2 = rows + [vrow('2026-11', '2027-01-06', '6.40', '6.20')]                      # x 後才公布：仍 R-06，帳不變
        self.assertEqual(self.cli(rows2, as_of='2027-01-07'), 0); self.assertEqual(_rb(self.led), b)
        self.assertEqual(self.cli(base_rows()), 2); self.assertEqual(_rb(self.led), b)    # 與認定矛盾：該月不寫

    def test_S2_format_mismatch_then_fix(self):
        rows = base_rows(); rows[6] = vrow('2026-11', '2026-12-23', '6.40', '6.20', kj='月底')
        self.assertEqual(self.cli(rows), 2)
        r = self.ledger()[0]; self.assertEqual((r['status'], r['target_state']), (S.ST_INCOMPLETE, ''))
        D = SynthD('2026-12-31', f_calendar())
        with self.assertRaises(T.RefuseRun):
            self.run_f(D, '2027-01')
        self.assertEqual(self.cli(rows), 2); self.assertEqual(len(self.ledger()), 1)
        self.assertEqual(self.cli(base_rows()), 0)
        L = self.ledger(); self.assertEqual(len(L), 2)
        self.assertEqual((L[1]['status'], L[1]['supersedes_row'], L[1]['target_state']), (S.ST_DONE, '1', S.STATE_0050))
        self.assertEqual(len(self.run_f(D, '2027-01')), len(D.IDX))

    def test_S2b_whole_table_broken_m4(self):
        with open(self.vp, 'w') as f:
            f.write('garbage\n')
        rc = S.main(['--through', '2027-01', '--calendar', self.calp, '--t3', 'fixed', '--vintage', self.vp, '--ledger', self.led,
                     '--as-of', '2027-01-05', '--approval', self.ap, '--approval-sha', self.apsha])
        self.assertEqual(rc, 2)
        r = self.ledger()[0]; self.assertEqual(r['status'], S.ST_INCOMPLETE); self.assertIn('整表不可用', r['reason'])

    def test_S3_http_403(self):
        rows = base_rows()[:-1]
        uf = write_lines(self.d, 'unfetched_events.jsonl', [json.dumps(dict(
            ts='2026-12-23T10:00:00+00:00', run='20261223', what='央行 2026-11 新聞稿',
            reason='未取得（403／429）：站台被擋，立即停止該站、不重試、不繞過（HTTP 403）', url=''), ensure_ascii=False)])
        self.assertEqual(self.cli(rows, extra=['--unfetched', uf]), 2)
        r = self.ledger()[0]
        self.assertEqual(r['status'], S.ST_INCOMPLETE); self.assertIn('403', r['reason']); self.assertEqual(r['unfetched_sha256'], S.sha256_file(uf))
        self.assertEqual(self.cli(rows, extra=['--unfetched', uf, '--attest', '2026-11=released@2026-12-23:' + EV]), 2)
        self.assertIn('不適用 R-06', self.ledger()[-1]['reason'])

    def test_m5_unfetched_matching(self):
        ev = [dict(run='20261101', what='央行新聞稿清單第 1 頁', reason='未取得（403／429）'),
              dict(run='20270105', what='央行新聞稿清單第 1 頁', reason='未取得（403／429）'),
              dict(run='20261223', what='央行 2026-11 新聞稿', reason='HTTP 500')]
        self.assertEqual(len(S.unfetched_for(ev, '2026-11', '2027-01-05')), 2)
        self.assertEqual(len(S.unfetched_for(ev, '2026-08', '2027-01-05')), 1)

    def test_T3_not_fixed_first_month_incomplete(self):
        self.assertEqual(self.cli(base_rows(), t3='not_fixed'), 2)
        self.assertIn('D-055', self.ledger()[0]['reason'])

    def test_ledger_header_mismatch_refused(self):
        os.makedirs(os.path.dirname(self.led))
        with open(self.led, 'w') as f:
            f.write('x,y\n1,2\n')
        self.assertEqual(self.cli(base_rows()), 1)

    def test_signal_tool_has_no_return_code(self):
        import ast
        with open(os.path.join(HERE, 'c4b_signal.py'), encoding='utf-8') as f:
            tree = ast.parse(f.read())
        mods = {a.name.split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        mods |= {n.module.split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
        self.assertFalse(mods & {'pandas', 'numpy', 'benchlib', 'benchlib_v14'}, mods)
        names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        self.assertFalse(names & {'pct_change', 'simulate', 'nav'})


PROBE = r"""
import sys
sys.path.insert(0, sys.argv[4])
import c4b_signal as S
fake, sha = sys.argv[1:3]
paths = {'real': [S.DEFAULT_LEDGER, S.DEFAULT_VINTAGE], 'none': []}[sys.argv[3]]
try:
    S.verify_approval(fake, sha, data_paths=paths)
    print('PASSED', S.in_tmp(S.DEFAULT_LEDGER))
except S.Refuse as e:
    print('REFUSED', S.in_tmp(S.DEFAULT_LEDGER), e)
"""


class TestD072(Base):
    """D-072：N1（暫存根收緊、approval_mode）、N2（pin 純文字）、J1（DECISIONS 最後一列、可撤銷）、J2（揭露編號）、J3（正式路徑）、s1、s2。"""

    # ---- 正式路徑沙盒（J3）：工具副本＋核准檔＋pin＋DECISIONS 都在暫存目錄；模組常數暫時指向沙盒
    def sandbox(self):
        import shutil
        code = os.path.join(self.d, 'prod_tools'); os.makedirs(code)
        for fn in ('c4b_signal.py', 'c4b_t1.py'):
            shutil.copy(os.path.join(HERE, fn), code)
        self.saved = (S.APPROVAL_PATH, S.DECISIONS_PATH)
        self.addCleanup(lambda: (setattr(S, 'APPROVAL_PATH', self.saved[0]), setattr(S, 'DECISIONS_PATH', self.saved[1])))
        S.APPROVAL_PATH = os.path.join(self.d, 'prod_CODE_C4B.sha256')
        S.DECISIONS_PATH = os.path.join(self.d, 'prod_DECISIONS.md')
        lines = ['%s  %s' % (S.sha256_file(os.path.join(code, os.path.basename(r))), r) for r in S.CODE_FILES]
        write_lines(self.d, 'prod_CODE_C4B.sha256', lines)
        pin = S.sha256_file(S.APPROVAL_PATH)
        with open(os.path.join(code, 'approval_pin.txt'), 'wb') as f:
            f.write(b"APPROVAL_FILE_SHA256 = '" + pin.encode() + b"'\n")
        return code, pin, S.sha256_file(os.path.join(code, 'approval_pin.txt'))

    def dec(self, rows):
        write_lines(self.d, 'prod_DECISIONS.md', ['# 總監裁決紀錄', '', '| 日期 | 編號 | 議題 |', '|---|---|---|'] + rows)

    def test_J3_production_path_positive_and_negative(self):
        code, pin, psha = self.sandbox()
        ok_row = '| 2026-12-20 | D-080 | C4-B 核准 | CODE_C4B.sha256 %s；approval_pin %s |' % (pin, psha)
        self.dec([ok_row])
        self.assertEqual(S.verify_approval(code_dir=code), pin)
        self.dec(['| 2026-12-20 | D-080 | C4-B 核准 | CODE_C4B.sha256 %s |' % pin])                 # 缺 approval_pin
        with self.assertRaises(S.Refuse):
            S.verify_approval(code_dir=code)
        self.dec(['說明：CODE_C4B.sha256 %s；approval_pin %s（非表格列）' % (pin, psha)])          # 非表格列不算
        with self.assertRaises(S.Refuse):
            S.verify_approval(code_dir=code)
        self.dec([ok_row])
        with open(os.path.join(code, 'c4b_t1.py'), 'a') as f:
            f.write('\n# changed\n')
        with self.assertRaises(S.Refuse):
            S.verify_approval(code_dir=code)                                                        # 程式改動

    def test_J1_revocation_CE13(self):
        code, pin, psha = self.sandbox()
        ok_row = '| 2026-12-20 | D-080 | C4-B 核准 | CODE_C4B.sha256 %s；approval_pin %s |' % (pin, psha)
        self.dec([ok_row, '| 2027-02-01 | D-090 | **撤銷**核准 | CODE_C4B.sha256 %s 有誤，停用 |' % pin])   # MON CE13 的寫法
        with self.assertRaises(S.Refuse):
            S.verify_approval(code_dir=code)
        self.dec([ok_row, '| 2027-02-01 | D-090 | 撤銷 C4-B 核准 | CODE_C4B.sha256 不再有效 |'])        # 追加不含 pin 的列＝撤銷
        with self.assertRaises(S.Refuse):
            S.verify_approval(code_dir=code)
        self.dec(['| 2027-02-01 | D-090 | 撤銷 | CODE_C4B.sha256 不再有效 |', ok_row])                   # 重新核定（最後一列）
        self.assertEqual(S.verify_approval(code_dir=code), pin)

    def test_N2_pin_is_data_not_code_CE12(self):
        code, pin, psha = self.sandbox()
        self.dec(['| 2026-12-20 | D-080 | C4-B 核准 | CODE_C4B.sha256 %s；approval_pin %s |' % (pin, psha)])
        marker = os.path.join(self.d, 'executed.flag')
        with open(os.path.join(code, 'approval_pin.py'), 'w') as f:                                 # 舊式可執行 pin：不讀、不執行
            f.write("open(%r, 'w').write('x')\nAPPROVAL_FILE_SHA256 = %r\n" % (marker, pin))
        self.assertEqual(S.verify_approval(code_dir=code), pin); self.assertFalse(os.path.exists(marker))
        pp = os.path.join(code, 'approval_pin.txt')
        for bad in (b"APPROVAL_FILE_SHA256 = '" + pin.encode() + b"'\nimport os\n",
                    b"APPROVAL_FILE_SHA256 = '" + pin.encode() + b"'",
                    b"APPROVAL_FILE_SHA256 = '" + pin.upper().encode() + b"'\n",
                    b"APPROVAL_FILE_SHA256='" + pin.encode() + b"'\n"):
            with open(pp, 'wb') as f:
                f.write(bad)
            with self.assertRaises(S.Refuse):
                S.verify_approval(code_dir=code)
        os.remove(pp)
        with self.assertRaises(S.Refuse):
            S.verify_approval(code_dir=code)

    def test_production_engine_rejects_test_rows(self):
        self.assertEqual(self.cli(base_rows()), 0)
        self.assertEqual(self.ledger()[0]['approval_mode'], S.MODE_TEST)
        code, pin, psha = self.sandbox()
        self.dec(['| 2026-12-20 | D-080 | C4-B 核准 | CODE_C4B.sha256 %s；approval_pin %s |' % (pin, psha)])
        with self.assertRaises(T.RefuseRun) as cm:                                                   # 正式模式只收 production 列
            T.f_records(SynthD('2026-12-31', f_calendar()).IDX, self.led, self.vp, '2027-01', S.MODE_PROD)
        self.assertIn('approval_mode', str(cm.exception))
        D = SynthD('2026-12-31', f_calendar())
        sim = self.run_f(D, '2027-01')
        self.assertEqual((sim.attrs['approval_mode'], T.export_series(sim, D, '2027-01-29', 'F')['approval_mode']), ('test', 'test'))
        D.ext = os.path.join(self.d, 'manifest.json'); write_lines(self.d, 'manifest.json', ['{}'])   # 帶 MANIFEST → 測試模式拒跑
        with self.assertRaises(T.RefuseRun):
            self.run_f(D, '2027-01', manifest_sha256=S.sha256_file(D.ext))

    def test_mode_mixing_refused(self):
        self.assertEqual(self.cli(base_rows()), 0)
        with self.assertRaises(S.Refuse):
            S.append_ledger(self.led, S.run_sequence(['2027-01-05'], load(self.d, base_rows())), 'v', 't', approval_mode=S.MODE_PROD)

    def test_N1_tmpdir_override_CE11(self):
        import shutil
        code = os.path.join(self.d, 'mod'); os.makedirs(code)
        for fn in ('c4b_signal.py', 'c4b_t1.py', 'approval_pin.txt'):
            shutil.copy(os.path.join(HERE, fn), code)
        with open(os.path.join(code, 'c4b_signal.py'), 'a') as f:
            f.write('\n# unapproved change\n')
        fake = write_lines(self.d, 'fake.sha256', ['%s  %s' % (S.sha256_file(os.path.join(code, os.path.basename(r))), r) for r in S.CODE_FILES])
        probe = write_lines(self.d, 'probe.py', [PROBE])
        base = [sys.executable, '-I', '-B', probe, fake, S.sha256_file(fake)]
        for tmpdir in ('/', S.ROOT, os.path.dirname(S.ROOT), os.path.join(S.ROOT, 'agents')):
            env = dict(os.environ, TMPDIR=tmpdir)
            for paths in ('real', 'none'):
                out = subprocess.run(base + [paths, code], capture_output=True, text=True, env=env).stdout
                self.assertTrue(out.startswith('REFUSED False'), (tmpdir, paths, out))
        out = subprocess.run(base + ['real', code], capture_output=True, text=True).stdout          # 正常 TMPDIR：真實路徑仍擋
        self.assertTrue(out.startswith('REFUSED'), out)
        with self.assertRaises(S.Refuse):
            S.verify_approval(self.ap, self.apsha, data_paths=[S.DEFAULT_LEDGER])
        with self.assertRaises(S.Refuse):
            S.verify_approval(self.ap, self.apsha, data_paths=[os.path.join(S.ROOT, 'agents/c4b/tools/x.csv')])

    def test_J2_disclosed_requires_decisions_row_CE14(self):
        dec = write_lines(self.d, 'dec.md', ['| 2027-01-10 | D-081 | C4-B SIGNAL_LEDGER 2027-01 揭露 | x |',
                                             '| 2027-01-10 | D-082 | C4-B 2027-01 揭露 | 缺帳名 |',
                                             '說明 D-083 C4-B SIGNAL_LEDGER 2027-01（非表格列）'])
        self.assertTrue(S.check_disclosure('D-081', '2027-01', dec)[0])
        for ref, ym in (('D-99999', '2027-01'), ('D-082', '2027-01'), ('D-083', '2027-01'), ('D-081', '2027-02')):
            self.assertFalse(S.check_disclosure(ref, ym, dec)[0], (ref, ym))
        rc = S.main(['--through', '2027-01', '--calendar', self.calp, '--t3', 'fixed', '--vintage', self.vp, '--ledger', self.led,
                     '--as-of', '2027-01-05', '--decisions', dec])                                          # --decisions 只限測試模式
        self.assertEqual(rc, 1)

    def test_s1_chain_prefix_CE15(self):
        self.ledger_through(more_rows(), ['2027-01', '2027-02'])
        with open(self.led, encoding='utf-8', newline='') as f:
            rows = list(csv.reader(f))
        rows[1][rows[0].index('as_of')] = '2026-12-01'                                                   # 改舊列
        with open(self.led, 'w', encoding='utf-8', newline='') as f:
            csv.writer(f, lineterminator='\n').writerows(rows)
        with open(S.chain_path(self.led), 'a') as f:                                                      # 補一行正確的 ok
            f.write('ok 2027-02-03T00:00:00+00:00 %s %d 2\n' % (S.sha256_file(self.led), os.path.getsize(self.led)))
        with self.assertRaises(S.Refuse):
            S.read_ledger(self.led)
        with open(S.chain_path(self.led), 'a') as f:                                                      # MON CE15 的舊格式行
            f.write('2027-02-03T00:00:00+00:00 %s rows=2\n' % S.sha256_file(self.led))
        with self.assertRaises(S.Refuse):
            S.read_ledger(self.led)

    def test_s2_interrupted_append_recoverable(self):
        self.assertEqual(self.cli(base_rows()), 0)
        cp = S.chain_path(self.led)
        b_led, b_chain = _rb(self.led), _rb(cp)
        # (a) 中斷於寫帳前：只有 pending
        with open(cp, 'ab') as f:
            f.write(b'pending 2027-02-02T00:00:00+00:00 ' + b'0' * 64 + b' 999999 2\n')
        self.assertEqual(len(self.ledger()), 1)
        self.ledger_through(more_rows(), ['2027-02'])
        self.assertEqual(len(self.ledger()), 2)
        # (b) 帳已寫完、未收尾 ok：可讀，下次追加先補 ok
        with open(cp, 'rb') as f:
            lines = f.read().split(b'\n')
        with open(cp, 'wb') as f:
            f.write(b'\n'.join(lines[:-2]) + b'\n')                                                     # 拿掉最後的 ok 行
        self.assertEqual(len(self.ledger()), 2)
        self.ledger_through(more_rows(), ['2027-03'])
        self.assertEqual(len(self.ledger()), 3)
        # (c) 半途：帳與 pending、前一 ok 都不符 → 拒跑
        with open(self.led, 'ab') as f:
            f.write(b'partial')
        with self.assertRaises(S.Refuse):
            self.ledger()


if __name__ == '__main__':
    unittest.main(verbosity=2)
