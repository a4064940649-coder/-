#!/usr/bin/env python3
"""s158_monitor.py 的測試。python3 -I -B test_s158_monitor.py（S158_SKIP_HEAVY=1 跳過約 15 秒、1.5GB 的歷史一致性測試）。
合成資料：觸線標註、冪等、拒絕改既有列、跳月拒絕、缺資料寫「資料不足」、持有期未結束不寫、同值排名、行事曆訊號日。
真實資料：歷史一致性（對 S156 monitor_history.csv／monthly_B2.csv 逐位相同）、正式 monitor_log.csv 可由 --history 逐位重產。"""
import sys, os, json, shutil, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import s158_monitor as M

FORBIDDEN = ('建議', '減碼', '停止', '賣出', '調整', '暫停', '出場', '買進', '換股', '降低', '加碼')


def synth_rows(n, f1=0.01, f2=0.05, start='2023-01', status='正常'):
    rows = []
    for i in range(n):
        m = pd.Period(start, 'M') + i
        f1v = f1[i] if isinstance(f1, (list, np.ndarray)) else f1
        f2v = f2[i] if isinstance(f2, (list, np.ndarray)) else f2
        new = dict(rev_month=str(m), sig_date=f'{m + 1}-11', hold_end=f'{m + 2}-11', status=status, kind='測試', n='500',
                   F1=M.fmt(float(f1v)), F2=M.fmt(float(f2v)), note='', data_sha='d0', code_sha='c0')
        rows.append(M.fill_window(rows, new))
    return rows


def next_row(rows, f1, f2, status='正常', data_sha='d0', month=None):
    m = str(pd.Period(rows[-1]['rev_month'], 'M') + 1) if month is None else month
    new = dict(rev_month=m, sig_date=f'{pd.Period(m, "M") + 1}-11', hold_end=f'{pd.Period(m, "M") + 2}-11', status=status, kind='測試',
               n='' if status != '正常' else '500', F1='' if status != '正常' else M.fmt(float(f1)), F2='' if status != '正常' else M.fmt(float(f2)),
               note='' if status == '正常' else '營收檔沒有這個月', data_sha=data_sha, code_sha='c0')
    prev = [r for r in M.latest_by_month(rows) if r['rev_month'] < m]
    return M.fill_window(prev, new)


class TestConstants(unittest.TestCase):
    def test_thresholds_are_the_registered_ones(self):
        js = json.loads((M.S156 / 'results_main.json').read_text())['S158']
        for k in ('M1', 'M2', 'M3'):
            self.assertEqual(M.YELLOW[k], js[k]['yellow'])          # 寫死值＝S156 機械產生的第 10 百分位，逐位相同
            self.assertEqual(M.RED[k], js[k]['red'])
        self.assertEqual(M.WINDOW, 36)
        self.assertEqual(M.RED, {'M1': 0.0, 'M2': 0.0, 'M3': 0.5})


class TestFactor(unittest.TestCase):
    def test_f1_f2_monotone(self):
        s = np.arange(100.0); r = s * 0.001
        f1, f2 = M.f1_f2(s, r)
        self.assertAlmostEqual(f1, r[s >= np.quantile(s, 0.8)].mean() - r[s <= np.quantile(s, 0.2)].mean(), places=15)
        self.assertAlmostEqual(f2, 1.0, places=15)

    def test_ties_average_rank_deterministic(self):
        rng = np.random.default_rng(0)
        s = rng.normal(size=200); r = np.round(rng.normal(size=200), 1); r[:40] = 0.0   # 大量同值報酬（例如整段無成交）
        from scipy.stats import rankdata
        want = np.corrcoef(rankdata(s, method='average'), rankdata(r, method='average'))[0, 1]
        self.assertEqual(M.spearman_avg(s, r), float(want))
        for seed in range(5):                                    # 換資料排列順序，結果不變（口徑③：平均名次）
            p = np.random.default_rng(seed).permutation(200)
            self.assertAlmostEqual(M.spearman_avg(s[p], r[p]), want, places=14)

    def test_too_few(self):
        self.assertTrue(np.isnan(M.spearman_avg(np.arange(9.0), np.arange(9.0))))


class TestWindowFlags(unittest.TestCase):
    def test_short_window_blank(self):
        rows = synth_rows(35)
        self.assertEqual(rows[-1]['M1'], ''); self.assertIn('視窗未滿', rows[-1]['note'])
        rows = synth_rows(36)
        self.assertNotEqual(rows[-1]['M1'], '')

    def test_metrics_match_definition(self):
        rng = np.random.default_rng(1); f1 = rng.normal(0.01, 0.02, 36); f2 = rng.normal(0.05, 0.05, 36)
        r = synth_rows(36, f1, f2)[-1]
        self.assertEqual(float(r['M1']), float(f1.mean() / (f1.std(ddof=1) / 6)))
        self.assertEqual(float(r['M2']), float(f2.mean()))
        self.assertEqual(float(r['M3']), float((f1 > 0).mean()))

    def test_yellow_and_red_marks(self):
        r = synth_rows(36, f1=np.r_[np.full(27, 0.02), np.full(9, -0.01)], f2=0.03)[-1]   # M3＝27/36＝0.75（等於黃線）、M2 0.03
        self.assertEqual(r['M2_flag'], '黃線'); self.assertEqual(r['M3_flag'], '黃線'); self.assertEqual(r['M1_flag'], '')
        self.assertIn('指標 M2 於', r['report_line']); self.assertIn('觸及黃線', r['report_line'])
        r = synth_rows(36, f1=np.r_[np.full(18, 0.01), np.full(18, -0.02)], f2=-0.01)[-1]  # M1<0、M2<0、M3＝0.5
        self.assertEqual((r['M1_flag'], r['M2_flag'], r['M3_flag']), ('紅線', '紅線', '紅線'))
        self.assertEqual(r['report_line'].count('觸及紅線'), 3)
        r = synth_rows(36, f1=0.02 + np.linspace(0, 0.001, 36), f2=0.06)[-1]
        self.assertEqual((r['M1_flag'], r['M2_flag'], r['M3_flag'], r['report_line']), ('', '', '', ''))

    def test_boundary_uses_le(self):
        self.assertEqual(M.flag('M2', M.YELLOW['M2']), '黃線')
        self.assertEqual(M.flag('M2', np.nextafter(M.YELLOW['M2'], 1)), '')
        self.assertEqual(M.flag('M1', 0.0), '紅線')
        self.assertEqual(M.flag('M3', 0.5), '紅線')

    def test_no_action_words(self):
        rows = synth_rows(40, f1=np.r_[np.full(20, 0.01), np.full(20, -0.02)], f2=-0.01)
        for w in FORBIDDEN:
            self.assertNotIn(w, json.dumps(rows, ensure_ascii=False), w)


class TestAppend(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(dir=M.SCR / 's158_tmp' if (M.SCR / 's158_tmp').exists() else None)); self.log = self.d / 'monitor_log.csv'
        self.rows = synth_rows(40); M.write_rows(self.log, self.rows)

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_append_then_idempotent(self):
        new = next_row(self.rows, 0.01, 0.04)
        self.assertEqual(M.append_row(self.log, new), 'appended')
        b = self.log.read_bytes()
        self.assertEqual(M.append_row(self.log, dict(new)), 'identical')
        self.assertEqual(M.append_row(self.log, dict(new, data_sha='other', code_sha='other')), 'identical')   # 版本欄不同、數值相同 → 不動
        self.assertEqual(self.log.read_bytes(), b)
        self.assertEqual(len(M.read_log(self.log)), 41)

    def test_refuse_change_existing(self):
        b = self.log.read_bytes()
        old = dict(M.read_log(self.log)[-1]); old['F1'] = M.fmt(0.0123456)
        with self.assertRaises(M.Refuse):
            M.append_row(self.log, old)
        mid = dict(M.read_log(self.log)[10]); mid['note'] = '改寫'
        with self.assertRaises(M.Refuse):
            M.append_row(self.log, mid)
        self.assertEqual(self.log.read_bytes(), b)

    def test_refuse_gap(self):
        b = self.log.read_bytes()
        new = next_row(self.rows, 0.01, 0.04, month=str(pd.Period(self.rows[-1]['rev_month'], 'M') + 2))
        with self.assertRaises(M.Refuse):
            M.append_row(self.log, new)
        self.assertEqual(self.log.read_bytes(), b)

    def test_insufficient_written_not_guessed(self):
        new = next_row(self.rows, None, None, status=M.INSUFF)
        self.assertEqual(M.append_row(self.log, new), 'appended')
        r = M.read_log(self.log)[-1]
        self.assertEqual((r['status'], r['F1'], r['F2'], r['M1'], r['M2'], r['M3']), (M.INSUFF, '', '', M.INSUFF, M.INSUFF, M.INSUFF))
        self.assertIn('營收檔沒有', r['note'])
        # 下一個月：視窗含資料不足月 → 指標資料不足（不跳過、不內插）
        rows = M.read_log(self.log); nxt = next_row(rows, 0.01, 0.04)
        self.assertEqual(nxt['M2'], M.INSUFF); self.assertIn(r['rev_month'], nxt['note'])
        # 資料到齊後補算同月：追加新列，舊列不動；之後以新列為準
        b = self.log.read_bytes()
        fix = next_row(rows[:-1], 0.01, 0.04)
        self.assertEqual(fix['rev_month'], r['rev_month'])
        self.assertEqual(M.append_row(self.log, fix), 'appended')
        self.assertEqual(self.log.read_bytes()[:len(b)], b)
        cur = M.latest_by_month(M.read_log(self.log))
        self.assertEqual(cur[-1]['status'], '正常')
        # 已補成正常的月份，再寫資料不足或不同數值 → 拒絕
        with self.assertRaises(M.Refuse):
            M.append_row(self.log, new)

    def test_bad_header_refused(self):
        p = self.d / 'bad.csv'; p.write_text('a,b\n1,2\n')
        with self.assertRaises(M.Refuse):
            M.read_log(p)


class TestDataChecks(unittest.TestCase):
    def test_revenue_completeness(self):
        rows = []
        for mo, n in (('2026-06', 990), ('2026-07', 992), ('2026-08', 994), ('2026-09', 500)):
            rows += [dict(month=f'{mo}-01', market='sii') for _ in range(n)]
        rev = pd.DataFrame(rows)
        self.assertTrue(M.revenue_complete(rev, '2026-08')[0])
        ok, why = M.revenue_complete(rev, '2026-09'); self.assertFalse(ok); self.assertIn('只有 500 家', why)
        ok, why = M.revenue_complete(rev, '2026-10'); self.assertFalse(ok); self.assertIn('沒有', why)

    def test_daily_gaps(self):
        cal = pd.DatetimeIndex(['2026-11-02', '2026-11-03', '2026-11-04', '2026-11-05'])
        have = set(pd.DatetimeIndex(['2026-11-02', '2026-11-04']))
        self.assertEqual(M.daily_coverage_gaps(have, cal, '2026-11-01', '2026-11-04'), ['2026-11-03'])

    def test_calendar_signal_dates_match_history(self):
        """行事曆（含補行交易的星期六）扣掉歷史上的臨時停市日（＝行事曆有、日 K 沒有的日子，如 2015-07-10、2026-07-10 颱風）後，
        2008-01～2026-08 每個訊號日都與 S156 相同。前推時臨時停市要人工確認（--confirm-closed）。"""
        mb = pd.read_csv(M.S156 / 'monthly_B2.csv', dtype={'month': str})
        mb = mb[mb['month'] >= '2008-01']
        idx = pd.DatetimeIndex(np.load(M.BASE / 'panel_cs.npz', allow_pickle=False)['IDX'])
        cal0 = M.calendar_days(); cal0 = cal0[(cal0 >= '2008-01-01') & (cal0 <= idx[-1])]
        closed = [str(d.date()) for d in cal0.difference(idx)]
        extra = idx[idx >= '2008-01-01'].difference(cal0)
        self.assertIn('2026-07-10', closed); self.assertEqual([str(d.date()) for d in extra], ['2018-12-22'])   # 行事曆檔漏列的補行交易日（2019 年後沒有補行交易）
        cal = M.calendar_days(closed=closed).union(extra); exc = M.deadline_exceptions()
        n_diff_raw = sum(str(M.sig_date_cal(m, M.calendar_days(), exc).date()) != s for m, s in zip(mb['month'], mb['sig_date']))
        self.assertEqual(n_diff_raw, 2)                          # 不扣臨時停市：2015-06、2026-06 兩個月會差一天（所以前推要人工確認）
        got = [str(M.sig_date_cal(m, cal, exc).date()) for m in mb['month']]
        self.assertEqual(got, list(mb['sig_date']))
        self.assertEqual(str(M.sig_date_cal('2026-09', cal, exc).date()), '2026-10-13')
        self.assertEqual(str(M.sig_date_cal('2026-10', cal, exc).date()), '2026-11-11')


class TestRunMonthGuards(unittest.TestCase):
    """真實行事曆與營收檔，但不載入面板（在重計算之前就決定）。"""
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(dir=M.SCR / 's158_tmp' if (M.SCR / 's158_tmp').exists() else None)); self.log = self.d / 'monitor_log.csv'

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_not_yet_writes_nothing(self):
        M.write_rows(self.log, synth_rows(40, start='2023-07'))       # 最後一月 2026-10
        b = self.log.read_bytes()
        with self.assertRaises(M.NotYet):
            M.run_month('2026-11', self.log, pd.Timestamp('2026-12-19'), M.BASE / 'tw_revenue_ext.csv', None, self.d / 'w')
        self.assertEqual(self.log.read_bytes(), b)

    def test_missing_revenue_gives_insufficient(self):
        M.write_rows(self.log, synth_rows(40, start='2023-06'))       # 最後一月 2026-09
        res, row = M.run_month('2026-10', self.log, pd.Timestamp('2026-12-19'), M.BASE / 'tw_revenue_ext.csv', None, self.d / 'w')
        self.assertEqual(res, 'appended')
        self.assertEqual((row['status'], row['F1'], row['M2']), (M.INSUFF, '', M.INSUFF))
        self.assertIn('營收檔沒有 2026-10', row['note'])
        self.assertEqual(row['kind'], '試算')
        res2, _ = M.run_month('2026-10', self.log, pd.Timestamp('2026-12-19'), M.BASE / 'tw_revenue_ext.csv', None, self.d / 'w')
        self.assertEqual(res2, 'identical')

    def test_gap_refused_before_compute(self):
        M.write_rows(self.log, synth_rows(40, start='2023-05'))       # 最後一月 2026-08
        with self.assertRaises(M.Refuse):
            M.run_month('2026-10', self.log, pd.Timestamp('2026-12-19'), M.BASE / 'tw_revenue_ext.csv', None, self.d / 'w')


@unittest.skipIf(os.environ.get('S158_SKIP_HEAVY') == '1', '跳過重測試')
class TestHistory(unittest.TestCase):
    def test_history_matches_s156_and_official_log(self):
        d = Path(tempfile.mkdtemp(dir=M.SCR / 's158_tmp' if (M.SCR / 's158_tmp').exists() else None))
        try:
            out = d / 'monitor_log.csv'
            res = M.run_history(out)
            self.assertEqual(res['rows'], 248)
            chk = M.check_history(out)
            self.assertTrue(chk['all_pass'], chk)
            self.assertTrue(all(chk['exact_bitwise'].values()), chk['exact_bitwise'])   # 同一套邏輯：F1、F2、M1～M3 逐位相同
            self.assertEqual(chk['9_flags']['M2']['mine'], 22)
            self.assertEqual(M.run_history(out)['result'], 'identical')                  # 重跑逐位相同
            if M.LOG.exists():                                                           # 正式紀錄檔可由 --history 逐位重產（含版本欄）
                self.assertEqual(M.read_log(M.LOG)[:248], M.read_log(out))
        finally:
            shutil.rmtree(d)


if __name__ == '__main__':
    unittest.main(verbosity=2)
