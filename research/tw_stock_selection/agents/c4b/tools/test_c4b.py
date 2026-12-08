#!/usr/bin/env python3
"""C4-B T1 工具測試（只用合成資料；不讀任何真實價格、nav、報酬或真實 vintage 表）。
執行：cd research/tw_stock_selection && python3 -I -B -m unittest -v agents/c4b/tools/test_c4b.py
     （或 python3 -I -B agents/c4b/tools/test_c4b.py）"""
import csv, gzip, hashlib, io, json, os, sys, tempfile, unittest
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c4b_signal as S      # noqa: E402
import c4b_t1 as T          # noqa: E402
import numpy as np          # noqa: E402
import pandas as pd         # noqa: E402

SHA0 = 'a' * 64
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
            vrow('2026-11', '2026-12-23', '6.40', '6.20')]     # gap  0.20 → margin(2027-01)＝0.20−(−0.10)＝0.30＞0 → 0050


def f_calendar():
    """合成市場日曆：週一～五，去掉 2027-01-01。"""
    ds = pd.bdate_range('2026-12-01', '2027-06-30')
    return [d.strftime('%Y-%m-%d') for d in ds if d != pd.Timestamp('2027-01-01')]


def write_lines(d, name, lines):
    p = os.path.join(d, name)
    with open(p, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    return p


class SynthD:
    """合成 D（IDX、C、TRADED、rf、t0）。價格為亂數，不是任何真實資料。"""
    SYNTHETIC = True

    def __init__(self, base, cal, seed=7, rf=0.00005, halts=()):
        self.IDX = pd.DatetimeIndex(sorted(set([pd.Timestamp(base)] + [pd.Timestamp(x) for x in cal if x >= base])))
        rng = np.random.default_rng(seed)
        self.C = 100 * np.cumprod(1 + rng.normal(0.0004, 0.01, len(self.IDX)))
        self.TRADED = np.array([d.strftime('%Y-%m-%d') not in set(halts) for d in self.IDX])
        self.rf = np.full(len(self.IDX), rf)
        self.t0 = 0


def load(d, rows):
    return S.load_vintage(write_vintage(d, rows))[0]


class TestRules(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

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
        rows = base_rows() + [vrow('2026-11', '2026-12-30', '6.41', '6.20')]
        with self.assertRaises(S.FormatError):
            load(self.d, rows)
        p = write_lines(self.d, 'bad.csv', ['data_month,release_date', '2026-11,2026-12-23'])
        with self.assertRaises(S.FormatError):
            S.load_vintage(p)

    def test_R01_number_format(self):
        for bad in ('6.401', 'N/A', '', ' 6.40', '6,40', '1e1'):
            rows = base_rows(); rows[6] = vrow('2026-11', '2026-12-23', bad, '6.20')
            self.assertEqual(S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))['status'], S.ST_INCOMPLETE, bad)
        rows = base_rows(); rows[6] = vrow('2026-11', '2026-12-23', '6.4', '6.2')     # 末位 0 省略（OQ-02）
        self.assertEqual(S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))['margin'], '0.30')

    # R-02 ------------------------------------------------------------
    def test_R02_decimal_exact_gap(self):
        self.assertEqual(S.gap(Decimal('0.3'), Decimal('0.1')), Decimal('0.2'))
        self.assertNotEqual(0.3 - 0.1, 0.2)                      # 浮點會錯
        with self.assertRaises(AssertionError):
            S.gap(0.3, 0.1)

    # R-03 ------------------------------------------------------------
    def test_R03_months_and_margin(self):
        r = S.decide('2027-01-05', S.STATE_CASH, load(self.d, base_rows()))
        self.assertEqual((r['L'], r['L_minus_3']), ('2026-11', '2026-08'))
        self.assertEqual((r['gap_L'], r['gap_L3'], r['margin']), ('0.20', '-0.10', '0.30'))
        rows = base_rows() + [vrow('2026-12', '2027-01-25', '6.00', '6.00')]
        r = S.decide('2027-02-02', S.STATE_CASH, load(self.d, rows))
        self.assertEqual((r['L'], r['L_minus_3'], r['margin']), ('2026-12', '2026-09', '0.20'))

    def test_R03_float_trap(self):
        # gap(L)＝0.3−0.1、gap(L−3)＝0.7−0.5：浮點 margin＝2.8e-17＞0（會誤持 0050）；十進位＝0 → 現金
        self.assertGreater((0.3 - 0.1) - (0.7 - 0.5), 0)
        rows = base_rows(); rows[3] = vrow('2026-08', '2026-09-23', '0.70', '0.50'); rows[6] = vrow('2026-11', '2026-12-23', '0.30', '0.10')
        r = S.decide('2027-01-05', S.STATE_0050, load(self.d, rows))
        self.assertEqual((r['margin'], r['target_state'], r['trade']), ('0.00', S.STATE_CASH, '是'))

    # R-04 ------------------------------------------------------------
    def test_R04_hold_rule_and_tie(self):
        self.assertEqual(S.target_from_margin(Decimal('0.01')), S.STATE_0050)
        self.assertEqual(S.target_from_margin(Decimal('0.00')), S.STATE_CASH)
        self.assertEqual(S.target_from_margin(Decimal('-0.01')), S.STATE_CASH)
        rows = base_rows(); rows[6] = vrow('2026-11', '2026-12-23', '6.10', '6.20')      # gap −0.10 ＝ gap(L−3) → 平手
        r = S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))
        self.assertEqual((r['margin'], r['target_state'], r['target_weight']), ('0.00', S.STATE_CASH, '0.0'))
        self.assertIn('平手', r['events'])

    # R-05 ------------------------------------------------------------
    def test_R05_release_strictly_before_x(self):
        rows = base_rows(); rows[6] = vrow('2026-11', '2027-01-05', '6.40', '6.20')     # 公布日＝x
        r = S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))
        self.assertEqual(r['status'], S.ST_R06)
        rows[6] = vrow('2026-11', '2027-01-04', '6.40', '6.20')                          # x 前一日
        self.assertEqual(S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))['status'], S.ST_DONE)
        rows = base_rows(); rows[3] = vrow('2026-08', '2027-01-06', '6.00', '6.10')      # L−3 同樣適用
        self.assertEqual(S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))['status'], S.ST_R06)

    # R-06 ------------------------------------------------------------
    def test_R06_hold_previous_no_trade(self):
        rows = base_rows()[:-1]
        att = S.parse_attest(['2026-11=unreleased@2027-01-05'])
        r = S.decide('2027-01-05', S.STATE_0050, load(self.d, rows), attest=att)
        self.assertEqual((r['status'], r['target_state'], r['trade'], r['r06_event']), (S.ST_R06, S.STATE_0050, '否', '是'))
        self.assertEqual(r['margin'], '')                                     # 不以其他月份替代
        att = S.parse_attest(['2026-11=absent_in_release@2026-12-23'])
        self.assertEqual(S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows), attest=att)['status'], S.ST_R06)
        att = S.parse_attest(['2026-11=unreleased@2027-01-02'])                 # x 未到 → 待定
        self.assertEqual(S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows), attest=att)['status'], S.ST_PENDING)

    def test_R06_not_applicable_when_released_but_missing(self):
        rows = base_rows()[:-1]
        att = S.parse_attest(['2026-11=released@2026-12-23'])
        r = S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows), attest=att)
        self.assertEqual(r['status'], S.ST_INCOMPLETE); self.assertIn('不適用 R-06', r['reason'])
        r = S.decide('2027-01-05', S.STATE_CASH, load(self.d, rows))            # 無認定：不得推定未公布
        self.assertEqual(r['status'], S.ST_INCOMPLETE); self.assertIn('fail-closed', r['reason'])

    def test_R06_after_incomplete_is_incomplete(self):
        rows = base_rows()[:-1]
        cal = f_calendar()
        xs = [S.exec_date(cal, m) for m in ('2027-01', '2027-02')]
        att = S.parse_attest(['2026-12=unreleased@2027-02-02'])
        seq = S.run_sequence(xs, load(self.d, rows), attest=att, calendar=cal)  # 2027-01 未完成；2027-02 R-06 但前一狀態未定
        self.assertEqual([r['status'] for r in seq], [S.ST_INCOMPLETE, S.ST_INCOMPLETE])

    # R-07 ------------------------------------------------------------
    def test_R07_initial_values_frozen_in_ledger(self):
        cal = f_calendar(); led = os.path.join(self.d, 'L.csv')
        seq = S.run_sequence([S.exec_date(cal, '2027-01')], load(self.d, base_rows()), calendar=cal)
        S.append_ledger(led, seq, 'v1', 't1')
        rows = base_rows(); rows[3] = vrow('2026-08', '2026-09-23', '6.05', '6.10')      # 有人改了 2026-08 初值
        rows += [vrow('2026-12', '2027-01-25', '6.0', '6.0')]
        seq = S.run_sequence([S.exec_date(cal, m) for m in ('2027-01', '2027-02')], load(self.d, rows), calendar=cal)
        with self.assertRaises(S.Refuse):
            S.append_ledger(led, seq, 'v2', 't1')

    # R-08 ------------------------------------------------------------
    def test_R08_exec_date_second_trading_day(self):
        cal = f_calendar()
        self.assertEqual(S.exec_date(cal, '2027-01'), '2027-01-05')
        self.assertEqual(S.exec_date(cal, '2027-02'), '2027-02-02')
        with self.assertRaises(S.FormatError):
            S.exec_date(cal, '2027-12')

    def test_R08_engine_timing(self):
        cal = f_calendar(); D = SynthD('2026-12-31', cal)
        recs = [dict(x='2027-01-05', status=S.ST_DONE, target_state=S.STATE_0050, target_weight='1.0')]
        sim = T.run_t1(D, recs, 'F')
        x = pd.Timestamp('2027-01-05'); i = list(D.IDX).index(x)
        self.assertEqual(sim['x'].iloc[i - 1], 0.0)                        # x 前一日收盤仍現金
        self.assertEqual(sim['x'].loc[x], 1.0)                              # x 收盤成交
        self.assertAlmostEqual(sim['ret'].loc[x], D.rf[i] - sim['cost'].loc[x] / sim['nav'].iloc[i - 1] / 1, places=4)
        self.assertAlmostEqual(sim['ret'].iloc[i + 1], D.C[i + 1] / D.C[i] - 1, places=12)   # x+1 報酬由 x 收盤後狀態決定
        self.assertEqual(T.build_targets(D.IDX, D.t0, recs), {i - 1: 1.0})  # 鍵＝pos(x)−1

    def test_R08_wrong_exec_date_refused(self):
        cal = f_calendar(); D = SynthD('2026-12-31', cal)
        with self.assertRaises(T.RefuseRun):
            T.run_t1(D, [dict(x='2027-01-06', status=S.ST_DONE, target_state=S.STATE_0050, target_weight='1.0')], 'F')

    # R-09 ------------------------------------------------------------
    def test_R09_start_all_cash(self):
        cal = f_calendar(); D = SynthD('2026-12-31', cal)
        sim = T.run_t1(D, [dict(x='2027-01-05', status=S.ST_DONE, target_state=S.STATE_0050, target_weight='1.0')], 'F')
        self.assertEqual(sim['nav'].iloc[0], 1e7); self.assertEqual(sim['x'].iloc[0], 0.0)
        self.assertAlmostEqual(sim['ret'].iloc[1], D.rf[1], places=15)       # 2027-01-04 必為現金
        seq = S.run_sequence([S.exec_date(cal, '2027-01')], load(self.d, base_rows()), calendar=cal)
        self.assertEqual(seq[0]['prev_state'], S.STATE_CASH)
        with self.assertRaises(T.RefuseRun):                                 # 基期不符
            T.run_t1(SynthD('2026-12-30', cal), [dict(x='2027-01-05', status=S.ST_DONE, target_state='0050', target_weight='1.0')], 'F')

    # R-10 ------------------------------------------------------------
    def test_R10_costs(self):
        cal = f_calendar(); D = SynthD('2026-12-31', cal)
        recs = [dict(x='2027-01-05', status=S.ST_DONE, target_state=S.STATE_0050, target_weight='1.0'),
                dict(x='2027-02-02', status=S.ST_DONE, target_state=S.STATE_CASH, target_weight='0.0'),
                dict(x='2027-03-02', status=S.ST_DONE, target_state=S.STATE_CASH, target_weight='0.0')]
        s1 = T.run_t1(D, recs, 'F'); s2 = T.run_t1(D, recs, 'F', cost_mult=2.0)
        b, s, n = pd.Timestamp('2027-01-05'), pd.Timestamp('2027-02-02'), pd.Timestamp('2027-03-02')
        self.assertAlmostEqual(s1['cost'].loc[b], T.B14.etf_trade_cost(s1['traded_value'].loc[b], 1), places=9)
        self.assertAlmostEqual(s1['cost'].loc[s], T.B14.etf_trade_cost(s1['traded_value'].loc[s], -1), places=9)
        self.assertAlmostEqual(s1['cost'].loc[b] / s1['traded_value'].loc[b], 0.001425 * 0.28 + 0.001, places=12)
        self.assertAlmostEqual(s1['cost'].loc[s] / s1['traded_value'].loc[s], 0.001425 * 0.28 + 0.002, places=12)
        self.assertEqual(s1['cost'].loc[n], 0.0)                              # 目標不變不交易
        self.assertAlmostEqual(s2['cost'].loc[b], 2 * s1['cost'].loc[b], places=6)
        with self.assertRaises(T.RefuseRun):
            T.run_t1(D, recs, 'F', cost_mult=1.5)

    # R-11 ------------------------------------------------------------
    def test_R11_cash_leg_rf(self):
        cal = f_calendar(); D = SynthD('2026-12-31', cal, rf=0.00011)
        sim = T.run_t1(D, [dict(x='2027-01-05', status=S.ST_DONE, target_state=S.STATE_CASH, target_weight='0.0')], 'F')
        self.assertTrue(np.allclose(sim['ret'].iloc[1:].values, 0.00011, rtol=0, atol=1e-15))

    # R-12 ------------------------------------------------------------
    def test_R12_halt_deferral(self):
        cal = f_calendar()
        ev, d = S.r12_exec(cal, '2027-01-05', {'2027-01-05', '2027-01-06'})
        self.assertEqual((ev, d), (True, '2027-01-07'))
        seq = S.run_sequence(['2027-01-05'], load(self.d, base_rows()), calendar=cal, halt_days=['2027-01-05'])
        self.assertEqual((seq[0]['r12_event'], seq[0]['r12_exec_date'], seq[0]['target_state']), ('是', '2027-01-06', S.STATE_0050))
        D = SynthD('2026-12-31', cal, halts=['2027-01-05'])
        recs = [dict(x='2027-01-05', status=S.ST_DONE, target_state=S.STATE_0050, target_weight='1.0')]
        self.assertEqual(T.build_targets(D.IDX, D.t0, recs), {list(D.IDX).index(pd.Timestamp('2027-01-05')) - 1: 1.0})  # 鍵不改
        sim = T.run_t1(D, recs, 'F')
        self.assertEqual(sim['x'].loc['2027-01-05'], 0.0); self.assertEqual(sim['x'].loc['2027-01-06'], 1.0)

    # R-13 ------------------------------------------------------------
    def test_R13_price_only_from_D_and_real_data_refused(self):
        cal = f_calendar(); D = SynthD('2026-12-31', cal)
        recs = [dict(x='2027-01-05', status=S.ST_DONE, target_state=S.STATE_0050, target_weight='1.0')]
        D.SYNTHETIC = False                                                   # 冒充非合成資料
        with self.assertRaises(T.RefuseRun):
            T.run_t1(D, recs, 'F')
        ap = os.path.join(self.d, 'approval.txt'); write_lines(self.d, 'approval.txt', ['MON-C4B-B 核准 sha: deadbeef'])
        with self.assertRaises(T.RefuseRun):
            T.run_t1(D, recs, 'F', approval=ap)
        write_lines(self.d, 'approval.txt', list(T.code_sha().values()))
        self.assertEqual(len(T.run_t1(D, recs, 'F', approval=ap)), len(D.IDX))

    def test_R13_locks(self):
        T.verify_locks()
        old = dict(T.LOCKED)
        try:
            T.LOCKED['benchmark/benchlib_v14.py'] = '0' * 64
            with self.assertRaises(T.RefuseRun):
                T.verify_locks()
        finally:
            T.LOCKED.clear(); T.LOCKED.update(old)

    # R-14 ------------------------------------------------------------
    def _ef15(self, months, hdr_shift=0, vals=None):
        hdr = ['期間'] + ['c%d' % i for i in range(2, 36)]
        hdr[S.EF15_COL_M1B - 1 + hdr_shift] = '貨幣總計數-Ｍ１Ｂ-年增率'; hdr[S.EF15_COL_M2 - 1 + hdr_shift] = '貨幣總計數-Ｍ２-年增率'
        buf = io.StringIO(); w = csv.writer(buf, lineterminator='\n'); w.writerow(hdr)
        for k, m in enumerate(months):
            r = [m.replace('-', 'M')] + ['0'] * 34
            a, b = (vals or {}).get(m, ('%.3f' % (5 + 0.1 * np.sin(k)), '5.000'))
            r[S.EF15_COL_M1B - 1] = a; r[S.EF15_COL_M2 - 1] = b
            w.writerow(r)
        p = os.path.join(self.d, 'EF15M01.csv.gz')
        with gzip.open(p, 'wt', encoding='utf-8') as f:
            f.write(buf.getvalue())
        return p, S.sha256_file(p)

    def test_R14_ef15_revised_rounding_and_locks(self):
        p, sha = self._ef15(['2004-02', '2004-03', '2004-04'],
                            vals={'2004-02': ('1.005', '2.675'), '2004-03': ('-1.005', '0.004'), '2004-04': ('', '1')})
        e = S.ef15_revised(p, expect_sha=sha)
        self.assertEqual(e['2004-02'], (Decimal('1.01'), Decimal('2.68')))   # HALF_UP；浮點 round(2.675,2)＝2.67
        self.assertEqual(round(2.675, 2), 2.67)
        self.assertEqual(e['2004-03'], (Decimal('-1.01'), Decimal('0.00')))
        self.assertNotIn('2004-04', e)
        with self.assertRaises(S.Refuse):
            S.ef15_revised(p)                                                  # sha 不符寫死值
        p2, sha2 = self._ef15(['2004-02'], hdr_shift=1)
        with self.assertRaises(S.Refuse):
            S.ef15_revised(p2, expect_sha=sha2)                                # 欄位不是第 28／30 欄

    def test_R14_H_segment_sequence_and_engine(self):
        months = S.ym_range('2004-02', '2007-09')
        p, sha = self._ef15(months)
        ef = S.ef15_revised(p, expect_sha=sha)
        cal = [d.strftime('%Y-%m-%d') for d in pd.bdate_range('2004-06-30', '2007-12-31')]
        seq = S.h_sequence(ef, cal)
        self.assertEqual(len(seq), 41); self.assertEqual(seq[0]['x'], '2004-07-02')
        self.assertEqual((seq[0]['L'], seq[0]['L_minus_3']), ('2004-05', '2004-02'))
        self.assertEqual(seq[-1]['L'], '2007-09')
        self.assertTrue(all(r['status'] == S.ST_DONE for r in seq))
        D = SynthD('2004-06-30', cal)
        sim = T.run_t1(D, seq, 'H')
        out = T.export_series(sim, D, '2007-11-30', 'H')
        self.assertEqual(out['strategy_start'], pd.Timestamp('2004-07-01')); self.assertEqual(out['oos_end'], pd.Timestamp('2007-11-30'))
        with self.assertRaises(T.RefuseRun):
            T.export_series(sim, D, '2007-11-29', 'H')
        del ef['2005-01']                                                      # 缺月 → 未完成 → 引擎拒跑
        seq = S.h_sequence(ef, cal)
        self.assertIn(S.ST_INCOMPLETE, {r['status'] for r in seq})
        with self.assertRaises(T.RefuseRun):
            T.run_t1(D, seq, 'H')


class TestScenarios(unittest.TestCase):
    """2026-11 首筆端到端演練（合成數字）與未公布、格式不符、403 三情境。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = self.tmp.name
        self.cal = write_lines(self.d, 'cal.txt', f_calendar())
        self.led = os.path.join(self.d, 'forward', 'SIGNAL_LEDGER.csv')

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, rows, through='2027-01', extra=(), as_of='2027-01-05'):
        v = write_vintage(self.d, rows)
        return S.main(['--through', through, '--calendar', self.cal, '--t3', 'fixed', '--vintage', v, '--ledger', self.led,
                       '--as-of', as_of] + list(extra))

    def ledger(self):
        return S.read_ledger(self.led)

    def test_E2E_first_forward_2026_11(self):
        self.assertEqual(self.cli(base_rows()), 0)
        L = self.ledger(); self.assertEqual(len(L), 1); r = L[0]
        self.assertEqual((r['x'], r['L'], r['L_minus_3']), ('2027-01-05', '2026-11', '2026-08'))
        self.assertEqual((r['L_m1b_yoy'], r['L_m2_yoy'], r['L_release_date']), ('6.40', '6.20', '2026-12-23'))
        self.assertEqual((r['L3_m1b_yoy'], r['L3_m2_yoy'], r['L3_release_date']), ('6.00', '6.10', '2026-09-23'))
        self.assertEqual((r['gap_L'], r['gap_L3'], r['margin']), ('0.20', '-0.10', '0.30'))
        self.assertEqual((r['prev_state'], r['target_state'], r['target_weight'], r['trade'], r['status']),
                         (S.STATE_CASH, S.STATE_0050, '1.0', '是', S.ST_DONE))
        self.assertEqual(r['prereg_sha256'], S.PREREG_SHA256)
        for k in r:                                                              # 訊號帳不含任何報酬欄
            self.assertNotRegex(k, 'ret|nav|pnl|報酬')
        b1 = _rb(self.led)
        self.assertEqual(self.cli(base_rows()), 0)                               # 重跑：不重寫
        self.assertEqual(_rb(self.led), b1)
        rows = base_rows() + [vrow('2026-12', '2027-01-25', '6.00', '6.40'), vrow('2027-01', '2027-02-24', '6.50', '6.40')]
        self.assertEqual(self.cli(rows, through='2027-03', as_of='2027-03-02'), 0)
        b2 = _rb(self.led); self.assertTrue(b2.startswith(b1))     # 只追加
        L = self.ledger(); self.assertEqual([x['x'] for x in L], ['2027-01-05', '2027-02-02', '2027-03-02'])
        self.assertEqual([x['target_state'] for x in L], [S.STATE_0050, S.STATE_CASH, S.STATE_0050])  # −0.60、+0.40
        # 引擎（合成價格）
        cal = f_calendar(); D = SynthD('2026-12-31', cal)
        sim = T.run_t1(D, S.latest_by_x(L), 'F')
        out = T.export_series(sim, D, '2027-03-31', 'F')
        self.assertEqual(out['strategy_start'], pd.Timestamp('2027-01-04'))
        self.assertEqual(out['oos_end'], pd.Timestamp('2027-03-31')); self.assertEqual(len(out['series_sha256']), 64)
        self.assertEqual(sim['x'].loc['2027-02-02'], 0.0); self.assertEqual(sim['x'].loc['2027-03-02'], 1.0)
        out2 = T.export_series(sim, D, '2027-04-01', 'F')                        # 4 月第 2 個交易日（04-02）之前：不缺月
        self.assertEqual(out2['oos_end'], pd.Timestamp('2027-04-01'))
        with self.assertRaises(T.RefuseRun):                                      # 04-02 為 4 月執行日、無訊號紀錄 → 未完成
            T.export_series(sim, D, '2027-04-03', 'F')                            # （週六 → oos_end＝04-02）

    def test_E2E_tampered_final_row_refused(self):
        self.assertEqual(self.cli(base_rows()), 0)
        rows = base_rows(); rows[6] = vrow('2026-11', '2026-12-23', '6.10', '6.20')
        self.assertEqual(self.cli(rows), 1)

    def test_S1_unpublished(self):
        rows = base_rows()[:-1]
        self.assertEqual(self.cli(rows, extra=['--attest', '2026-11=unreleased@2027-01-04'], as_of='2027-01-04'), 3)   # x 前：待定、不寫帳
        self.assertFalse(os.path.exists(self.led))
        self.assertEqual(self.cli(rows, extra=['--attest', '2026-11=unreleased@2027-01-05']), 0)
        r = self.ledger()[0]
        self.assertEqual((r['status'], r['r06_event'], r['target_state'], r['trade']), (S.ST_R06, '是', S.STATE_CASH, '否'))
        cal = f_calendar(); D = SynthD('2026-12-31', cal)
        self.assertEqual(T.build_targets(D.IDX, D.t0, self.ledger()), {})        # R-06 不放鍵
        sim = T.run_t1(D, self.ledger(), 'F'); self.assertTrue((sim['x'] == 0).all())
        # 之後於 x 後公布（release_date ≥ x）：重算仍為 R-06，帳不變（不延後補執行）
        b = _rb(self.led)
        rows2 = base_rows()[:-1] + [vrow('2026-11', '2027-01-06', '6.40', '6.20')]
        self.assertEqual(self.cli(rows2, as_of='2027-01-07'), 0); self.assertEqual(_rb(self.led), b)
        # 認定與表上公布日矛盾（表稱 x 前已公布）→ 拒跑，不覆寫
        self.assertEqual(self.cli(base_rows()), 1); self.assertEqual(_rb(self.led), b)

    def test_S2_format_mismatch_then_fix(self):
        rows = base_rows(); rows[6] = vrow('2026-11', '2026-12-23', '6.40', '6.20', kj='月底')
        self.assertEqual(self.cli(rows), 2)
        r = self.ledger()[0]; self.assertEqual((r['status'], r['target_state']), (S.ST_INCOMPLETE, ''))
        cal = f_calendar(); D = SynthD('2026-12-31', cal)
        with self.assertRaises(T.RefuseRun):
            T.run_t1(D, S.latest_by_x(self.ledger()), 'F')
        self.assertEqual(self.cli(rows), 2); self.assertEqual(len(self.ledger()), 1)   # 同樣未完成：不重寫
        self.assertEqual(self.cli(base_rows()), 0)                                    # 修正後依規則重算補列
        L = self.ledger(); self.assertEqual(len(L), 2)
        self.assertEqual((L[1]['status'], L[1]['supersedes_row'], L[1]['target_state']), (S.ST_DONE, '1', S.STATE_0050))
        self.assertEqual(len(T.run_t1(D, S.latest_by_x(L), 'F')), len(D.IDX))

    def test_S3_http_403(self):
        rows = base_rows()[:-1]
        uf = write_lines(self.d, 'unfetched_events.jsonl', [json.dumps(dict(
            ts='2026-12-23T10:00:00+00:00', run='20261223', what='央行 2026-11 新聞稿',
            reason='未取得（403／429）：站台被擋，立即停止該站、不重試、不繞過（HTTP 403）', url=''), ensure_ascii=False)])
        self.assertEqual(self.cli(rows, extra=['--unfetched', uf]), 2)
        r = self.ledger()[0]
        self.assertEqual(r['status'], S.ST_INCOMPLETE); self.assertIn('403', r['reason'])
        self.assertEqual(self.cli(rows, extra=['--unfetched', uf, '--attest', '2026-11=released@2026-12-23']), 2)  # 已公布未取得：不適用 R-06
        self.assertIn('不適用 R-06', self.ledger()[-1]['reason'])

    def test_T3_not_fixed_first_month_incomplete(self):
        v = write_vintage(self.d, base_rows())
        rc = S.main(['--through', '2027-01', '--calendar', self.cal, '--t3', 'not_fixed', '--vintage', v, '--ledger', self.led, '--as-of', '2027-01-05'])
        self.assertEqual(rc, 2); self.assertIn('D-055', self.ledger()[0]['reason'])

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
        self.assertFalse(names & {'pct_change', 'simulate', 'nav'}, names & {'pct_change', 'simulate', 'nav'})


if __name__ == '__main__':
    unittest.main(verbosity=2)
