#!/usr/bin/env python3
"""s158_monitor.py 的測試。python3 -I -B test_s158_monitor.py（S158_SKIP_HEAVY=1 跳過約 30 秒、1.6GB 的歷史一致性測試）。
合成資料：觸線標註、冪等、拒絕改既有列、跳月拒絕、缺資料寫「資料不足」、持有期未結束不寫、同值排名、行事曆訊號日；
  D-183 起另測：登記日與 kind（B-3）、營收檔差異筆數與營收來源轉換（B-2）、快取 sha 不符拒絕（B-1）、視窗補算（m-1）、
  日 K 未到（m-2）、歷史月重跑（m-4）、資料不足報告句（m-6）、一致性輸出不覆寫（m-7）、拒絕不用 assert（m-9）、變異測試缺口（m-8）。
真實資料：歷史一致性（對 S156 monitor_history.csv／monthly_B2.csv 逐位相同）、正式 monitor_log.csv 的數值欄與 data_sha 可由 --history 逐位重產
  （code_sha 會隨程式版本不同，這是換版的正常現象，見 GOLIVE 第七節）。
需要延伸面板快取（--cache-dir／S158_CACHE_DIR）；不存在時第一個用到它的測試會先跑 build_cache.py 重建（實測約 70 秒、峰值約 1.6GB）。"""
import sys, os, json, shutil, tempfile, unittest, hashlib, gzip, io
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import s158_monitor as M
import build_cache as BC
import build_revenue as BR
M.WORK_ROOT.mkdir(parents=True, exist_ok=True)


def tmpdir():
    return Path(tempfile.mkdtemp(dir=M.WORK_ROOT))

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
        self.d = tmpdir(); self.log = self.d / 'monitor_log.csv'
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
        self.d = tmpdir(); self.log = self.d / 'monitor_log.csv'

    @classmethod
    def setUpClass(cls):
        M.verify_base()                                               # 快取不存在就重建；sha 不符就拒絕

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_not_yet_writes_nothing(self):
        M.write_rows(self.log, synth_rows(40, start='2023-07'))       # 最後一月 2026-10
        b = self.log.read_bytes()
        with self.assertRaises(M.NotYet):
            M.run_month('2026-11', self.log, pd.Timestamp('2026-12-19'), self.rev(), self.d / 'w')
        self.assertEqual(self.log.read_bytes(), b)

    def rev(self):
        return M.BASE / 'tw_revenue_ext.csv'

    def test_missing_revenue_gives_insufficient(self):
        M.write_rows(self.log, synth_rows(40, start='2023-06'))       # 最後一月 2026-09
        res, row = M.run_month('2026-10', self.log, pd.Timestamp('2026-12-19'), self.rev(), self.d / 'w')
        self.assertEqual(res, 'appended')
        self.assertEqual((row['status'], row['F1'], row['M2']), (M.INSUFF, '', M.INSUFF))
        self.assertIn('營收檔沒有 2026-10', row['note'])
        self.assertEqual(row['kind'], '試算')
        # m-6：資料不足的月份，報告句寫明未計算（不是空白）
        self.assertIn('未計算（資料不足）', row['report_line']); self.assertIn('2026-10', row['report_line'])
        for w in FORBIDDEN:
            self.assertNotIn(w, row['report_line'])
        res2, _ = M.run_month('2026-10', self.log, pd.Timestamp('2026-12-19'), self.rev(), self.d / 'w')
        self.assertEqual(res2, 'identical')

    def test_gap_refused_before_compute(self):
        M.write_rows(self.log, synth_rows(40, start='2023-05'))       # 最後一月 2026-08
        with self.assertRaises(M.Refuse):
            M.run_month('2026-10', self.log, pd.Timestamp('2026-12-19'), self.rev(), self.d / 'w')

    def test_daily_not_yet_archived_writes_nothing(self):
        """m-2：持有期已結束但日 K 封存還沒到持有期終點 → 結束碼 3、不寫列（不是資料不足）。"""
        M.write_rows(self.log, synth_rows(40, start='2023-07'))       # 最後一月 2026-10
        b = self.log.read_bytes()
        with self.assertRaises(M.NotYet) as cm:
            M.run_month('2026-11', self.log, pd.Timestamp('2027-01-20'), self.rev(), self.d / 'w')
        self.assertIn('日 K 封存只到', str(cm.exception)); self.assertEqual(cm.exception.code, 3)
        self.assertEqual(self.log.read_bytes(), b)

    def test_history_month_not_in_log_refused_cleanly(self):
        """m-4：歷史段的月份不在紀錄檔 → 拒絕（結束碼 2），不建前推面板、不拋其他例外。"""
        M.write_rows(self.log, synth_rows(40, start='2023-07'))
        b = self.log.read_bytes()
        with self.assertRaises(M.Refuse):
            M.run_month('2020-01', self.log, pd.Timestamp('2026-12-19'), self.rev(), self.d / 'w')
        self.assertEqual(self.log.read_bytes(), b)

    # ---- B-3：上線登記日
    def test_official_log_refused_when_golive_unset(self):
        M.write_rows(self.log, synth_rows(40, start='2023-06'))       # 最後一月 2026-09
        b = self.log.read_bytes()
        with self.assertRaises(M.Refuse) as cm:
            M.run_month('2026-10', self.log, pd.Timestamp('2026-12-19'), self.rev(), self.d / 'w', official=True, golive=None)
        self.assertIn('上線登記日未設定', str(cm.exception)); self.assertEqual(cm.exception.code, 2)
        self.assertEqual(self.log.read_bytes(), b)

    def test_kind_from_golive_date(self):
        """訊號日等於、早於、晚於登記日三種情況（2026-10 的訊號日＝2026-11-11）。"""
        for gl, want in (('2026-11-11', '歷史'), ('2026-11-12', '歷史'), ('2026-11-10', '前推')):
            M.write_rows(self.log, synth_rows(40, start='2023-06'))
            res, row = M.run_month('2026-10', self.log, pd.Timestamp('2026-12-19'), self.rev(), self.d / 'w', official=True, golive=pd.Timestamp(gl))
            self.assertEqual((res, row['sig_date'], row['kind']), ('appended', '2026-11-11', want), gl)
        M.write_rows(self.log, synth_rows(40, start='2023-06'))       # 非正式路徑：一律試算（不論登記日）
        res, row = M.run_month('2026-10', self.log, pd.Timestamp('2026-12-19'), self.rev(), self.d / 'w', official=False, golive=pd.Timestamp('2026-11-10'))
        self.assertEqual(row['kind'], '試算')

    def test_official_default_refused_via_cli(self):
        """正式紀錄檔＋GOLIVE_DATE＝UNSET：命令列直接跑 → 結束碼 2，正式紀錄檔一個位元組都不動。"""
        if M.read_golive() is not None:
            self.skipTest('GOLIVE_DATE 已設定')
        h = hashlib.sha256(M.LOG.read_bytes()).hexdigest()
        rc = M.main(['--month', '2026-09', '--asof', '2026-12-19', '--rev', str(self.rev()), '--work', str(self.d / 'w')])
        self.assertEqual(rc, 2)
        self.assertEqual(hashlib.sha256(M.LOG.read_bytes()).hexdigest(), h)


class TestGoliveFile(unittest.TestCase):
    def test_read_golive(self):
        d = tmpdir()
        try:
            f = d / 'GOLIVE_DATE'
            f.write_text('# 註解\nUNSET\n', encoding='utf-8'); self.assertIsNone(M.read_golive(f))
            f.write_text('2027-01-11\n', encoding='utf-8'); self.assertEqual(M.read_golive(f), pd.Timestamp('2027-01-11'))
            for bad in ('2027/01/11\n', 'UNSET\n2027-01-11\n', ''):
                f.write_text(bad, encoding='utf-8')
                with self.assertRaises(M.Refuse):
                    M.read_golive(f)
        finally:
            shutil.rmtree(d)
        self.assertIsNone(M.read_golive())                            # 送審版：總監尚未登記
        self.assertEqual(M.kind_for('2027-01-12', '2027-01-11'), '前推')
        self.assertEqual(M.kind_for('2027-01-11', '2027-01-11'), '歷史')
        self.assertEqual(M.kind_for('2026-12-11', '2027-01-11'), '歷史')


class TestWindowRecompute(unittest.TestCase):
    """m-1：資料不足月補算後，之後已寫入、M 為資料不足的列依規格重算（追加一列，舊列不動）。"""
    def test_stuck_month_recomputed(self):
        d = tmpdir(); log = d / 'monitor_log.csv'
        try:
            rows = synth_rows(40); M.write_rows(log, rows)
            r = M.read_log(log); bad = next_row(r, None, None, status=M.INSUFF); M.append_row(log, bad)          # m 資料不足
            r = M.read_log(log); nxt = next_row(r, 0.01, 0.04); M.append_row(log, nxt)                          # m+1 正常、M＝資料不足
            self.assertEqual(nxt['M1'], M.INSUFF); self.assertIn('未計算（資料不足）', nxt['report_line'])
            self.assertEqual(M.pending_window_recompute(M.read_log(log)), [])                                   # m 還沒補算 → 不算待補
            r = M.read_log(log); fix = next_row([x for x in r if x['rev_month'] < bad['rev_month']], 0.01, 0.04)
            self.assertEqual(M.append_row(log, fix), 'appended')                                                # 補算 m
            self.assertEqual(M.pending_window_recompute(M.read_log(log)), [nxt['rev_month']])
            b = log.read_bytes()
            done = M.recompute_windows(log)
            self.assertEqual([x['rev_month'] for x in done], [nxt['rev_month']])
            self.assertEqual(log.read_bytes()[:len(b)], b)                                                      # 舊列不動
            last = M.latest_by_month(M.read_log(log))[-1]
            self.assertEqual(last['rev_month'], nxt['rev_month'])
            for k in M.CORE_FIELDS:
                self.assertEqual(last[k], nxt[k], k)
            want = next_row([x for x in M.latest_by_month(M.read_log(log)) if x['rev_month'] < nxt['rev_month']], 0.01, 0.04, month=nxt['rev_month'])
            self.assertEqual((last['M1'], last['M2'], last['M3']), (want['M1'], want['M2'], want['M3']))
            self.assertNotEqual(last['M1'], M.INSUFF); self.assertIn('視窗補算', last['note'])
            self.assertEqual(M.pending_window_recompute(M.read_log(log)), [])
            n = len(M.read_log(log)); self.assertEqual(M.recompute_windows(log), []); self.assertEqual(len(M.read_log(log)), n)
            # 當月值不同的「補算」→ 拒絕
            alt = dict(want, F1=M.fmt(0.5))
            with self.assertRaises(M.Refuse):
                M.append_row(log, alt)
        finally:
            shutil.rmtree(d)


class TestMutationGaps(unittest.TestCase):
    """m-8：變異測試沒抓到的 M09、M18、M20（見 TestRunMonthGuards.test_kind_from_golive_date）、M22、M23。"""
    def test_m3_strictly_positive(self):
        f1 = np.r_[np.full(27, 0.02), [0.0], np.full(8, -0.01)]       # 剛好一個月 F1＝0：不算 > 0
        r = synth_rows(36, f1=f1, f2=0.06)[-1]
        self.assertEqual(float(r['M3']), 27 / 36)
        self.assertEqual(r['M3_flag'], '黃線')                         # 若誤用 ≥ 0 會變 28/36 > 0.75

    def test_min_names_boundary(self):
        self.assertFalse(M.enough_names(49)); self.assertTrue(M.enough_names(50)); self.assertEqual(M.MIN_N, 50)

    def test_insufficient_over_insufficient_refused(self):
        d = tmpdir(); log = d / 'monitor_log.csv'
        try:
            rows = synth_rows(40); M.write_rows(log, rows)
            a = next_row(rows, None, None, status=M.INSUFF); M.append_row(log, a)
            b = dict(a, note='日 K 缺日：2026-10-23')
            before = log.read_bytes()
            with self.assertRaises(M.Refuse):
                M.append_row(log, b)
            self.assertEqual(log.read_bytes(), before)
        finally:
            shutil.rmtree(d)

    def test_prefix_check_refuses(self):
        M.check_prefix(b'abc', b'abcdef')
        with self.assertRaises(M.Refuse):
            M.check_prefix(b'abc', b'abXdef')

    def test_no_assert_guards(self):
        """m-9：關鍵防護一律 raise Refuse（結束碼 2），python -O 也不會跳過。"""
        import ast
        tree = ast.parse((HERE / 's158_monitor.py').read_text(encoding='utf-8'))
        self.assertEqual([n.lineno for n in ast.walk(tree) if isinstance(n, ast.Assert)], [])
        with self.assertRaises(M.Refuse):
            M.window_metrics(np.zeros(35), np.zeros(35))


class TestCheckOut(unittest.TestCase):
    """m-7：--check-history 預設寫到暫存目錄；目標已存在且內容不同 → 拒絕，不覆寫。"""
    def test_write_check(self):
        d = tmpdir()
        try:
            out = d / 'h.json'
            self.assertEqual(M.write_check({'a': 1}, out), 'written')
            self.assertEqual(M.write_check({'a': 1}, out), 'identical')
            with self.assertRaises(M.Refuse):
                M.write_check({'a': 2}, out)
            self.assertEqual(json.loads(out.read_text())['a'], 1)
        finally:
            shutil.rmtree(d)

    def test_cli_default_not_in_folder(self):
        d = tmpdir()
        try:
            frozen = (HERE / 'history_check.json').read_bytes()
            rc = M.main(['--check-history', '--work', str(d)])
            self.assertEqual(rc, 0)
            self.assertEqual((d / 'history_check.json').read_bytes(), frozen)   # 內容與凍結檔逐位相同
            self.assertEqual((HERE / 'history_check.json').read_bytes(), frozen)
        finally:
            shutil.rmtree(d)


class TestCacheAndRevenue(unittest.TestCase):
    def test_cache_registered_sha(self):
        """B-1：快取四檔（含 e50_ohlc.csv）sha＝登記值；不在程式裡寫死工作階段路徑。"""
        M.verify_base()
        self.assertTrue(all(ok for _, ok in BC.verify(M.BASE).values()))
        self.assertEqual(set(M.BASE_SHA), {'panel_cs.npz', 'innov.npz', 'tw_revenue_ext.csv', 'e50_ohlc.csv'})
        src = (HERE / 's158_monitor.py').read_text(encoding='utf-8') + (HERE / 'build_cache.py').read_text(encoding='utf-8')
        self.assertNotIn('/tmp/claude', src); self.assertNotIn('scratchpad/s154/cache_ext/', src.replace("BASE_LABEL = 'scratchpad/s154/cache_ext'", ''))

    def test_cache_mismatch_refused_not_overwritten(self):
        d = tmpdir()
        try:
            (d / 'panel_cs.npz').write_bytes(b'not the cache')
            with self.assertRaises(BC.BuildError):
                BC.ensure(d)
            self.assertEqual((d / 'panel_cs.npz').read_bytes(), b'not the cache')
            self.assertEqual(BC.main(['--cache-dir', str(d)]), 2)
        finally:
            shutil.rmtree(d)

    def test_revenue_diff_counts(self):
        d = tmpdir()
        try:
            a = pd.DataFrame(dict(month=['2026-08-01'] * 3 + ['2026-09-01'] * 3, market='sii', code=['1101', '1102', '1103'] * 2, name='x',
                                  revenue_k_twd=['1.0', '2.0', '', '4.0', '5.0', '6.0']))
            b = a.copy(); b.loc[1, 'revenue_k_twd'] = '2.5'                            # 2026-08 的 1102 改數值
            b = b.drop(index=5)                                                          # 2026-09 的 1103 消失
            b = pd.concat([b, pd.DataFrame(dict(month=['2026-09-01', '2026-10-01'], market='sii', code=['9999', '1101'], name='x', revenue_k_twd=['1.0', '7.0']))])
            # 2026-08 的 1103 兩邊都是空白（缺值）→ 不算差異
            a.to_csv(d / 'a.csv', index=False); b.to_csv(d / 'b.csv', index=False)
            r = BR.revenue_diff(d / 'b.csv', d / 'a.csv')
            self.assertEqual((r['n_diff'], r['prev_last_month'], r['months']), (3, '2026-09', ['2026-08', '2026-09']))   # 改值、消失、新增各 1；2026-10 不算
            self.assertEqual(BR.revenue_diff(d / 'a.csv', d / 'a.csv')['n_diff'], 0)
        finally:
            shutil.rmtree(d)

    def test_revenue_source_convert(self):
        """B-2：revenue_hist → 引擎格式；KY 與 -DR 不收；git blob sha 核對。"""
        raw = ('stock_id,name,period,market,產業別,當月營收,上月營收\n'
               '1101,台泥,2026-10,twse,水泥工業,14321556,1\n1256,鮮活果汁-KY,2026-10,twse,食品,100,1\n'
               '9105,泰金寶-DR,2026-10,twse,電子,5,1\n2330,台積電,2026-10,twse,半導體,,1\n').encode()
        df = BR.convert(raw, '2026-10', 'twse', 'sii')
        self.assertEqual(list(df['code']), ['1101', '2330'])
        self.assertEqual(list(df['market'].unique()), ['sii']); self.assertEqual(df['month'].iloc[0], '2026-10-01')
        self.assertEqual(df['revenue_k_twd'].iloc[0], 14321556.0); self.assertTrue(np.isnan(df['revenue_k_twd'].iloc[1]))
        self.assertEqual(BR.git_blob_sha(b'hello\n'), 'ce013625030ba8dba906f756967f9e9ca394464a')    # ＝git hash-object

    def test_registered_revenue_versions(self):
        """登記的每一版營收檔都能依登記重建，sha 等於登記值；前段（≤2026-09）與 tw_revenue_ext.csv 逐列相同。"""
        led = BR.read_ledger()
        self.assertEqual(led[0]['version'], BR.BASE_VERSION); self.assertEqual(led[0]['sha256'], BC.FINAL_SHA['tw_revenue_ext.csv'])
        vs = [r['version'] for r in led]
        self.assertEqual(vs, [str(pd.Period('2026-09', 'M') + i) for i in range(len(vs))])          # 每月一版，不跳月
        base = (M.BASE / 'tw_revenue_ext.csv').read_bytes()
        for r in led:
            p = BR.ensure_version(r['version'], M.BASE)
            self.assertEqual(BC.sha_file(p), r['sha256'])
            self.assertTrue(p.read_bytes().startswith(base))


@unittest.skipIf(os.environ.get('S158_SKIP_HEAVY') == '1', '跳過重測試')
class TestHistory(unittest.TestCase):
    def test_history_matches_s156_and_official_log(self):
        d = tmpdir()
        try:
            out = d / 'monitor_log.csv'
            res = M.run_history(out)
            self.assertEqual(res['rows'], 248)
            chk = M.check_history(out)
            self.assertTrue(chk['all_pass'], chk)
            self.assertTrue(all(chk['exact_bitwise'].values()), chk['exact_bitwise'])   # 同一套邏輯：F1、F2、M1～M3 逐位相同
            self.assertEqual(chk['9_flags']['M2']['mine'], 22)
            self.assertEqual(M.run_history(out)['result'], 'identical')                  # 重跑逐位相同
            if M.LOG.exists():                                                           # 正式紀錄檔的數值欄與 data_sha 可由 --history 逐位重產
                off, mine = M.read_log(M.LOG)[:248], M.read_log(out)                     # （code_sha 隨程式版本不同：換版的正常現象，GOLIVE 第七節）
                self.assertEqual([M.value_part(r) for r in off], [M.value_part(r) for r in mine])
                self.assertEqual([r['data_sha'] for r in off], [r['data_sha'] for r in mine])
            # m-4：重跑歷史段已記錄的月份 → identical（結束碼 0），不拋例外、不動檔案
            b = out.read_bytes()
            self.assertEqual(M.run_month('2026-08', out, pd.Timestamp('2026-12-19'), None, d / 'w')[0], 'identical')
            self.assertEqual(M.main(['--month', '2025-03', '--log', str(out), '--asof', '2026-12-19', '--work', str(d)]), 0)
            self.assertEqual(out.read_bytes(), b)
        finally:
            shutil.rmtree(d)


if __name__ == '__main__':
    unittest.main(verbosity=2)
