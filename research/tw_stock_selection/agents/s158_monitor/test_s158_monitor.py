#!/usr/bin/env python3
"""s158_monitor.py 的測試。python3 -I -B test_s158_monitor.py（S158_SKIP_HEAVY=1 跳過兩項重測試：歷史一致性、2026-09／10 試算；合計約 25 秒、峰值約 1.7GB）。
合成資料：觸線標註、冪等、拒絕改既有列、跳月拒絕、缺資料寫「資料不足」、持有期未結束不寫、同值排名、行事曆訊號日；
  D-183 起另測：登記日與 kind（B-3）、營收檔差異筆數與營收來源轉換（B-2）、快取 sha 不符拒絕（B-1）、視窗補算（m-1）、
  日 K 未到（m-2）、歷史月重跑（m-4）、資料不足報告句（m-6）、一致性輸出不覆寫（m-7）、拒絕不用 assert（m-9）、變異測試缺口（m-8）；
  D-185 起另測：換營收版本同月重跑 identical（n-1）、月 m 預設版本 m（n-2）、變異 N01／N06／N13／N09（n-3）、code_sha 三檔組合與登記檔鎖定（n-5）。
  D-194 起另測：登記檔不見一律結束碼 2（p-1）、--rev 留紀錄與正式紀錄檔上的限制、資料不足月用下一版補算（p-3）、
  --status 不出現空括號與 identical 的旁路紀錄檔（p-4）、上線登記日 2026-12-20 與第一筆前推月。
  D-208 起：測試一律只取正式紀錄檔的前 248 列（歷史段，hist_bytes()）當起點，不假設正式檔的列數與資料夾內容（q-1）；
  另測正式路徑端到端（路徑判定＋登記日讀檔→kind）、p-1 的歷史月（q-2）、--rev 檔名字元與旁路檔非 UTF-8（q-3）。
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


HIST_N = 248                                                          # 歷史段 2006-01～2026-08 的列數
HIST_SHA = 'f946e9cc6a5a8d366fffb92a25e68e9162bc62704d43e209cd76cc2ee475b260'   # 表頭＋歷史 248 列（76,874 位元組）的 sha256


def hist_bytes():
    """正式紀錄檔的歷史段＝表頭＋前 248 列的位元組（q-1：測試一律以此為起點，不管正式檔之後追加了多少列）。順便核對這一段沒被動過。"""
    b = b''.join(M.LOG.read_bytes().splitlines(keepends=True)[:1 + HIST_N])
    assert hashlib.sha256(b).hexdigest() == HIST_SHA, '正式紀錄檔的歷史 248 列被改過'
    return b


def hist_rows():
    return M.read_log(M.LOG)[:HIST_N]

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
            res, row = M.run_month('2026-10', self.log, pd.Timestamp('2026-12-19'), self.rev(), self.d / 'w', official=True, golive=pd.Timestamp(gl),
                                   rev_reason='測試')
            self.assertEqual((res, row['sig_date'], row['kind']), ('appended', '2026-11-11', want), gl)
        M.write_rows(self.log, synth_rows(40, start='2023-06'))       # 非正式路徑：一律試算（不論登記日）
        res, row = M.run_month('2026-10', self.log, pd.Timestamp('2026-12-19'), self.rev(), self.d / 'w', official=False, golive=pd.Timestamp('2026-11-10'))
        self.assertEqual(row['kind'], '試算')

    def test_official_cli_skip_month_refused_log_untouched(self):
        """正式紀錄檔（登記日已設定）：命令列跑「最後一月的下下個月」→ 跳月拒絕，結束碼 2，正式紀錄檔一個位元組都不動。
        （不對正式紀錄檔跑任何可能寫入的月份；月份由紀錄檔最後一月動態決定，所以日後紀錄檔變長也不會寫入。）"""
        b = M.LOG.read_bytes(); side = HERE / M.IDEM_LOG; sb = side.read_bytes() if side.exists() else None
        ins = sorted(x.name for x in (HERE / 'inputs').iterdir())
        last = pd.Period(M.latest_by_month(M.read_log(M.LOG))[-1]['rev_month'], 'M')
        rc = M.main(['--month', str(last + 2), '--asof', '2026-12-19', '--work', str(self.d / 'w')])
        self.assertEqual(rc, 2)
        self.assertEqual(M.LOG.read_bytes(), b)
        self.assertEqual(side.read_bytes() if side.exists() else None, sb)   # 被拒絕的執行不留旁路紀錄（不假設正式資料夾有沒有這個檔）
        self.assertEqual(sorted(x.name for x in (HERE / 'inputs').iterdir()), ins)

    # ---- q-2：正式路徑端到端（N03）：路徑判定為正式 → 登記日讀 GOLIVE_DATE 檔 → kind 依登記日標歷史／前推
    def test_official_path_end_to_end(self):
        self.assertTrue(M.is_official(M.LOG)); self.assertTrue(M.is_official(str(M.LOG.parent / '.' / M.LOG.name)))
        ln = self.d / 'link.csv'; os.symlink(M.LOG, ln); self.assertTrue(M.is_official(ln))        # 指向正式檔的符號連結也算正式
        self.assertFalse(M.is_official(self.log)); self.assertFalse(M.is_official(HERE / 'inputs' / 'monitor_log.csv'))
        real, parts = M.LOG, M.daily_parts
        ob = real.read_bytes()
        try:
            M.LOG = self.log                                          # 把「正式檔」換成暫存檔：official 由路徑判定（不傳 official、golive）
            # (a) 訊號日 2026-11-11 ≤ 登記日 2026-12-20 → 歷史。命令列、不帶 --log。沒附原因先被拒（正式路徑的 --rev 規定有生效）
            M.write_rows(self.log, synth_rows(40, start='2023-06')); b = self.log.read_bytes()   # 最後一月 2026-09
            argv = ['--month', '2026-10', '--asof', '2026-12-19', '--rev', str(self.rev()), '--work', str(self.d / 'w')]
            self.assertEqual(M.main(argv), 2); self.assertEqual(self.log.read_bytes(), b)
            self.assertEqual(M.main(argv + ['--rev-reason', '端到端測試']), 0)
            r = M.read_log(self.log)[-1]; self.assertEqual((r['rev_month'], r['sig_date'], r['kind'], r['status']), ('2026-10', '2026-11-11', '歷史', M.INSUFF))
            # (b) 訊號日 2027-01-12 > 登記日 → 前推。日 K 封存還沒到 2027-02，把分檔清單的最後一天往後標（只為走到寫列；缺的日子照實寫成資料不足）
            M.write_rows(self.log, synth_rows(40, start='2023-08'))   # 最後一月 2026-11
            pp = parts(); M.daily_parts = lambda root=M.DAILY: pp[:-1] + [(pp[-1][0], pp[-1][1], pd.Timestamp('2027-02-26'), pp[-1][3])]
            res, row = M.run_month('2026-12', self.log, pd.Timestamp('2027-02-13'), self.rev(), self.d / 'w', rev_reason='端到端測試')
            self.assertEqual((res, row['sig_date'], row['hold_end'], row['kind'], row['status']), ('appended', '2027-01-12', '2027-02-12', '前推', M.INSUFF))
            with self.assertRaises(M.NotYet):                         # 持有期終點 2027-02-12 之前還不能算
                M.run_month('2026-12', self.log, pd.Timestamp('2027-02-11'), self.rev(), self.d / 'w', rev_reason='端到端測試')
            # (c) 同一個檔若不被判定為正式（複本路徑）→ 試算
            cp = self.d / 'copy' / 'monitor_log.csv'; cp.parent.mkdir(); M.write_rows(cp, synth_rows(40, start='2023-08'))
            res, row = M.run_month('2026-12', cp, pd.Timestamp('2027-02-13'), self.rev(), self.d / 'w')
            self.assertEqual(row['kind'], '試算')
        finally:
            M.LOG = real; M.daily_parts = parts
        self.assertEqual(real.read_bytes(), ob)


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
        gl = M.read_golive()                                          # D-194 ①：總監登記 2026-12-20
        self.assertEqual(gl, pd.Timestamp('2026-12-20'))
        cal = M.calendar_days(); exc = M.deadline_exceptions()        # 訊號日 ≤ 登記日＝歷史；第一筆前推＝營收月 2026-12（訊號日 2027-01-12）
        got = [(m, str(M.sig_date_cal(m, cal, exc).date()), M.kind_for(M.sig_date_cal(m, cal, exc), gl)) for m in ('2026-09', '2026-10', '2026-11', '2026-12')]
        self.assertEqual(got, [('2026-09', '2026-10-13', '歷史'), ('2026-10', '2026-11-11', '歷史'), ('2026-11', '2026-12-11', '歷史'), ('2026-12', '2027-01-12', '前推')])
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


def temp_ledger(d, rows=None, sha_override=None):
    """把正式登記檔（可只取前 rows 個資料列、或改某版 sha）抄到 d，並依內容寫鎖定檔。回傳路徑。"""
    lines = BR.LEDGER.read_bytes().splitlines(keepends=True)
    lines = lines[:1 + (len(lines) - 1 if rows is None else rows)]
    if sha_override:
        v, sha = sha_override
        lines = [l.replace(l.split(b'\t')[2], sha.encode()) if l.startswith(v.encode() + b'\t') else l for l in lines]
    p = Path(d) / 'revenue_versions.tsv'; p.write_bytes(b''.join(lines))
    BR.lock_path(p).write_text(''.join(f'{n}\t{hashlib.sha256(b"".join(lines[:1 + n])).hexdigest()}\n' for n in range(1, len(lines))), encoding='utf-8')
    return p


class TestD185(unittest.TestCase):
    """D-185 次要意見 n-1～n-5。"""
    def setUp(self):
        self.d = tmpdir()

    def tearDown(self):
        shutil.rmtree(self.d)
        BR.LEDGER = HERE / 'revenue_versions.tsv'

    # ---- n-1：換營收版本後同月重跑，note 的營收檔名／差異筆數、漂移核對不同 → 仍 identical
    def test_n1_note_revenue_name_not_compared(self):
        log = self.d / 'monitor_log.csv'; rows = synth_rows(40); M.write_rows(log, rows)
        a = next_row(rows, 0.01, 0.04, data_sha='dA')
        a['note'] = '；'.join(['營收檔 tw_revenue_s158_2026-11.csv 對前一版 tw_revenue_s158_2026-10.csv：已記錄月份（≤2026-10）差異 0 筆',
                              '前推面板重算 2026-09：F1 差 0.00e+00、F2 差 0.00e+00', a['note']]).rstrip('；')
        self.assertEqual(M.append_row(log, a), 'appended'); b = log.read_bytes()
        # MON 的情境：同月改用前一版營收檔重跑（data_sha、營收檔名、前一版名、差異筆數、漂移值都不同；數值欄相同）
        a2 = dict(a, data_sha='dB', note=a['note'].replace('tw_revenue_s158_2026-11.csv 對前一版 tw_revenue_s158_2026-10.csv', 'tw_revenue_s158_2026-10.csv 對前一版 tw_revenue_ext.csv')
                  .replace('≤2026-10）差異 0 筆', '≤2026-09）差異 3 筆（月份 2026-09）').replace('F1 差 0.00e+00', 'F1 差 1.20e-05'))
        self.assertNotEqual(a2['note'], a['note'])
        self.assertEqual(M.append_row(log, a2), 'identical'); self.assertEqual(log.read_bytes(), b)
        # 數值欄（F1、M、旗標）不同 → 照樣拒絕
        for k, v in (('F1', M.fmt(0.0123)), ('M2', M.fmt(0.01)), ('M2_flag', '紅線'), ('n', '499')):
            with self.assertRaises(M.Refuse):
                M.append_row(log, dict(a2, **{k: v}))
        # note 的其他段（資料不足原因、人工確認停市日、視窗註記）仍要相同
        with self.assertRaises(M.Refuse):
            M.append_row(log, dict(a2, note=a2['note'] + '；人工確認臨時停市：2026-10-23'))
        self.assertEqual(log.read_bytes(), b)
        self.assertEqual(M.note_core('營收檔沒有 2026-10 的資料；營收檔 2026-10 上市只有 3 家（前 3 個月中位數 990）'),
                         '營收檔沒有 2026-10 的資料；營收檔 2026-10 上市只有 3 家（前 3 個月中位數 990）')   # 資料不足原因不被排除

    # ---- n-2：月 m 預設用登記版本 m
    def test_n2_month_uses_version_m(self):
        for m, want in (('2026-09', 'tw_revenue_ext.csv'), ('2026-10', 'tw_revenue_s158_2026-10.csv'), ('2026-11', 'tw_revenue_s158_2026-11.csv')):
            p, name, pp, pn = M.resolve_revenue(None, m)
            self.assertEqual(name, want)
            self.assertEqual(BC.sha_file(p), {r['version']: r['sha256'] for r in BR.read_ledger()}[m])
        self.assertEqual(M.resolve_revenue(None, '2026-10')[3], 'tw_revenue_ext.csv')               # 前一版＝登記檔裡的上一版
        with self.assertRaises(M.NotYet):
            M.resolve_revenue(None, '2027-06')                                                     # 版本未登記 → 結束碼 3

    def test_n2_unregistered_version_not_yet(self):
        """版本 m 未登記（登記檔只到 2026-09）→ --month 2026-10 結束碼 3、不寫列。"""
        BR.LEDGER = temp_ledger(self.d, rows=1)
        log = self.d / 'monitor_log.csv'; M.write_rows(log, synth_rows(40, start='2023-06')); b = log.read_bytes()
        with self.assertRaises(M.NotYet) as cm:
            M.run_month('2026-10', log, pd.Timestamp('2026-12-19'), None, self.d / 'w')
        self.assertIn('還沒登記', str(cm.exception)); self.assertEqual(log.read_bytes(), b)

    # ---- n-3：MON 變異 N01、N06、N13、N09
    def test_n3_N01_recompute_with_different_core_refused(self):
        """N01：舊列 status 正常、M＝資料不足（尚未補算視窗）時，送來 M 已算出、但當月值（F1）不同的列 → 拒絕（走 window_recompute_ok）。"""
        log = self.d / 'monitor_log.csv'; rows = synth_rows(40); M.write_rows(log, rows)
        r = M.read_log(log); bad = next_row(r, None, None, status=M.INSUFF); M.append_row(log, bad)
        r = M.read_log(log); nxt = next_row(r, 0.01, 0.04); M.append_row(log, nxt)
        r = M.read_log(log); fix = next_row([x for x in r if x['rev_month'] < bad['rev_month']], 0.01, 0.04); M.append_row(log, fix)
        cur = M.latest_by_month(M.read_log(log)); self.assertEqual(cur[-1]['M1'], M.INSUFF)          # 舊列仍卡在資料不足
        alt = next_row(cur[:-1], 0.5, 0.04, month=nxt['rev_month']); self.assertNotIn(alt['M1'], ('', M.INSUFF))
        self.assertFalse(M.window_recompute_ok(cur[-1], alt))
        b = log.read_bytes()
        with self.assertRaises(M.Refuse):
            M.append_row(log, alt)
        self.assertEqual(log.read_bytes(), b)
        ok = next_row(cur[:-1], 0.01, 0.04, month=nxt['rev_month'])                                 # 當月值相同 → 准追加（對照組）
        self.assertTrue(M.window_recompute_ok(cur[-1], ok))

    def test_n3_N06_history_recheck_different_refused(self):
        """N06：歷史段月份重跑，重算值與紀錄檔不同 → 拒絕（m-4）；相同 → identical。用合成的歷史列代替 history_rows（輕量）。"""
        rows = synth_rows(40, start='2023-01'); log = self.d / 'monitor_log.csv'; M.write_rows(log, rows)
        orig = M.history_rows
        try:
            M.history_rows = lambda manifest_dir=None: ([dict(r) for r in rows], 'd0', 'c0')
            self.assertEqual(M.recheck_history_month(pd.Period('2025-03', 'M'), log)[0], 'identical')
            alt = [dict(r) for r in rows]; i = [r['rev_month'] for r in alt].index('2025-03'); alt[i]['F2'] = M.fmt(0.0501)
            M.history_rows = lambda manifest_dir=None: (alt, 'd0', 'c0')
            b = log.read_bytes()
            with self.assertRaises(M.Refuse) as cm:
                M.recheck_history_month(pd.Period('2025-03', 'M'), log)
            self.assertIn('F2', str(cm.exception)); self.assertEqual(log.read_bytes(), b)
        finally:
            M.history_rows = orig

    def test_n3_N13_registered_sha_mismatch_refused(self):
        """N13：營收檔版本已存在但 sha 不等於登記值 → RevError／工具拒絕（結束碼 2），檔案不被覆寫。"""
        c = self.d / 'cache'; (c / 'revenue').mkdir(parents=True)
        led = temp_ledger(self.d)
        f = BR.version_path('2026-10', c); f.write_bytes(b'tampered\n')
        with self.assertRaises(BR.RevError) as cm:
            BR.ensure_version('2026-10', c, led)
        self.assertIn('不等於登記值', str(cm.exception)); self.assertEqual(f.read_bytes(), b'tampered\n')
        BR.LEDGER = led; old = M.BASE
        try:
            M.BASE = c
            with self.assertRaises(M.Refuse) as cm:
                M.resolve_revenue(None, '2026-10')
            self.assertEqual(cm.exception.code, 2)
        finally:
            M.BASE = old

    def test_n3_N09_ky_anywhere_in_name(self):
        """N09：名稱任何位置含 KY 都排除（不只 -KY 結尾；例：創新板「-KY創」、早年「KY 安瑞」寫法）。"""
        raw = ('stock_id,name,period,market,產業別,當月營收,上月營收\n'
               '1101,台泥,2026-10,twse,水泥工業,1,1\n6999,某某-KY創,2026-10,twse,電子,2,1\n3664,KY安瑞,2026-10,twse,電子,3,1\n'
               '8888,甲-KY,2026-10,twse,電子,4,1\n').encode()
        self.assertEqual(list(BR.convert(raw, '2026-10', 'twse', 'sii')['code']), ['1101'])

    # ---- n-5：code_sha 三檔組合；登記檔鎖定
    def test_n5_code_sha_covers_three_files(self):
        import subprocess
        want = subprocess.run('sha256sum build_cache.py build_revenue.py s158_monitor.py | sha256sum', shell=True, cwd=HERE,
                              capture_output=True, text=True, check=True).stdout.split()[0]
        self.assertEqual(M.code_sha(), want)
        self.assertEqual(M.CODE_FILES, ('build_cache.py', 'build_revenue.py', 's158_monitor.py'))
        for f in M.CODE_FILES:                                                                      # 任一檔改一個位元組，code_sha 就變
            for g in M.CODE_FILES:
                shutil.copy2(HERE / g, self.d / g)
            (self.d / f).write_bytes((HERE / f).read_bytes() + b'#')
            self.assertNotEqual(M.code_sha(d=self.d), want, f)

    def test_n5_ledger_lock(self):
        self.assertEqual(BR.verify_ledger(), len(BR.read_ledger()))                                 # 正式登記檔與鎖定檔相符
        led = temp_ledger(self.d); self.assertEqual(BR.verify_ledger(led), 3)
        data = led.read_bytes()
        cases = {'改舊列': data.replace(b'\t426405\t', b'\t426406\t'),
                 '刪最後一列': b''.join(data.splitlines(keepends=True)[:-1]),
                 '未經 --register 追加': data + b'2026-12\tx.csv\t' + b'0' * 64 + b'\t1\t\n'}
        for k, v in cases.items():
            led.write_bytes(v)
            with self.assertRaises(BR.RevError, msg=k):
                BR.read_ledger(led)
        led.write_bytes(data); BR.lock_path(led).unlink()
        with self.assertRaises(BR.RevError):
            BR.read_ledger(led)

    def test_n5_ledger_tampered_cli_exit_2(self):
        """登記檔被改（鎖定不符）→ --month 結束碼 2，紀錄檔不動。"""
        led = temp_ledger(self.d); led.write_bytes(led.read_bytes().replace(b'\t428272\t', b'\t428273\t')); BR.LEDGER = led
        log = self.d / 'monitor_log.csv'; M.write_rows(log, synth_rows(40, start='2023-06')); b = log.read_bytes()
        rc = M.main(['--month', '2026-10', '--log', str(log), '--asof', '2026-12-19', '--work', str(self.d / 'w')])
        self.assertEqual(rc, 2); self.assertEqual(log.read_bytes(), b)


class TestD194(unittest.TestCase):
    """D-194 次要意見 p-1、p-3、p-4（agents/mon_s158/MON_VERIFY_D189.txt 第四節）。全部用暫存紀錄檔與暫存登記檔。"""
    def setUp(self):
        self.d = tmpdir(); self.log = self.d / 'monitor_log.csv'

    @classmethod
    def setUpClass(cls):
        M.verify_base()

    def tearDown(self):
        shutil.rmtree(self.d)
        BR.LEDGER = HERE / 'revenue_versions.tsv'

    def rev(self):
        return M.BASE / 'tw_revenue_ext.csv'                          # ＝登記版本 2026-09

    # ---- p-1：登記檔不見（鎖定檔還在）→ --month／--status／--register 一律結束碼 2，不丟未處理例外，什麼都不寫
    def test_p1_ledger_missing_exit_2_everywhere(self):
        for keep_lock in (True, False):
            BR.LEDGER = HERE / 'revenue_versions.tsv'
            led = temp_ledger(self.d); lock = BR.lock_path(led); led.unlink()
            if not keep_lock:
                lock.unlink()
            lb = lock.read_bytes() if keep_lock else None
            BR.LEDGER = led
            M.write_rows(self.log, synth_rows(40, start='2023-06')); b = self.log.read_bytes()   # 最後一月 2026-09
            with self.assertRaises(BR.RevError):
                BR.read_ledger(led)
            with self.assertRaises(M.Refuse) as cm:
                M.run_month('2026-10', self.log, pd.Timestamp('2026-12-19'), None, self.d / 'w')
            self.assertEqual(cm.exception.code, 2); self.assertIn('找不到營收登記檔', str(cm.exception))
            for argv in (['--month', '2026-10'],                                      # 預設版本
                         ['--month', '2026-10', '--rev', str(self.rev())],            # 指定營收檔也一樣
                         ['--month', '2026-11'],                                      # 跳月
                         ['--month', '2027-03'],                                      # 持有期未結束的月（原本會是結束碼 3）
                         ['--month', '2026-08'], ['--month', '2025-03'],              # q-2（N25）：歷史段已記錄的月（不查登記檔的話會走歷史重算）
                         ['--month', '2020-01'],                                      # 歷史段、紀錄檔沒有的月
                         ['--status']):
                rc = M.main(argv + ['--log', str(self.log), '--asof', '2026-12-19', '--work', str(self.d / 'w')])
                self.assertEqual(rc, 2, argv)
            for argv in (['--register', '2026-12'], ['--register', '2026-11'], ['--ensure'], ['--list']):
                self.assertEqual(BR.main(argv + (['--cache-dir', str(self.d / 'c')] if argv[0] != '--list' else [])), 2, argv)
            self.assertEqual(self.log.read_bytes(), b)
            self.assertFalse(led.exists())                                            # 不重建登記檔
            self.assertEqual(lock.read_bytes() if keep_lock else None, lb)            # 鎖定檔不動
            self.assertFalse((self.d / 'c').exists())                                 # 沒有開始產生任何營收檔

    def test_p1_empty_ledger_register_refused(self):
        """登記檔只剩表頭、鎖定檔也清空（內部一致但沒有任何版本）→ --register 結束碼 2，不丟 IndexError。"""
        led = temp_ledger(self.d, rows=0); BR.LEDGER = led
        self.assertEqual(BR.read_ledger(led), [])
        self.assertEqual(BR.main(['--register', '2026-10', '--cache-dir', str(self.d / 'c')]), 2)
        self.assertEqual(len(led.read_bytes().splitlines()), 1)

    # ---- p-3：--rev 留紀錄；正式紀錄檔上必須是已登記版本＋原因
    def test_p3_rev_note_and_official_rules(self):
        gl = pd.Timestamp('2026-12-20'); asof = pd.Timestamp('2026-12-19'); sha9 = BC.FINAL_SHA['tw_revenue_ext.csv']
        M.write_rows(self.log, synth_rows(40, start='2023-06')); b = self.log.read_bytes()       # 最後一月 2026-09
        kw = dict(official=True, golive=gl)
        with self.assertRaises(M.Refuse) as cm:                                                  # 正式＋--rev 沒附原因 → 拒絕
            M.run_month('2026-10', self.log, asof, self.rev(), self.d / 'w', **kw)
        self.assertIn('--rev-reason', str(cm.exception)); self.assertEqual(cm.exception.code, 2)
        for bad in ('甲；乙', '甲\t乙', '甲\n乙'):                                               # 原因不可破壞 note 的分段
            with self.assertRaises(M.Refuse):
                M.run_month('2026-10', self.log, asof, self.rev(), self.d / 'w', rev_reason=bad, **kw)
        other = self.d / 'my_revenue.csv'; other.write_bytes(self.rev().read_bytes() + b'2026-10-01,sii,1101,x,1.0\n')
        with self.assertRaises(M.Refuse) as cm:                                                  # 正式＋未登記的檔 → 拒絕（有原因也一樣）
            M.run_month('2026-10', self.log, asof, other, self.d / 'w', rev_reason='測試', **kw)
        self.assertIn('已登記的營收檔版本', str(cm.exception))
        with self.assertRaises(M.Refuse):                                                        # 原因不能單獨給
            M.run_month('2026-10', self.log, asof, None, self.d / 'w', rev_reason='測試', **kw)
        self.assertEqual(self.log.read_bytes(), b)
        self.assertEqual(M.main(['--month', '2026-10', '--log', str(self.log), '--asof', '2026-12-19', '--rev-reason', 'x', '--work', str(self.d / 'w')]), 2)
        self.assertEqual(self.log.read_bytes(), b)
        # 正式＋已登記版本＋原因 → 寫入，note 寫明哪一版（檔名、登記版本、完整 sha256）與為何
        res, row = M.run_month('2026-10', self.log, asof, self.rev(), self.d / 'w', rev_reason='測試：指到版本 2026-09', **kw)
        seg = f'指定營收檔（--rev）：tw_revenue_ext.csv（登記版本 2026-09，sha256 {sha9}），原因：測試：指到版本 2026-09'
        self.assertEqual(res, 'appended'); self.assertIn(seg, row['note'].split('；')); self.assertEqual(row['kind'], '歷史')
        self.assertEqual(M.read_log(self.log)[-1]['note'], row['note']); self.assertTrue(self.log.read_bytes().startswith(b))
        self.assertNotIn(seg, M.note_core(row['note'])); self.assertIn('營收檔沒有 2026-10 的資料', M.note_core(row['note']))
        # 試算路徑：--rev 一樣留紀錄；未登記的檔照實寫「未登記的檔」、沒給原因寫「未填」
        log2 = self.d / 't' / 'trial.csv'; log2.parent.mkdir(); M.write_rows(log2, synth_rows(40, start='2023-06'))
        res, r2 = M.run_month('2026-10', log2, asof, other, self.d / 'w')
        self.assertEqual((res, r2['kind']), ('appended', '試算'))
        self.assertIn(f'指定營收檔（--rev）：my_revenue.csv（未登記的檔，sha256 {BC.sha_file(other)}），原因：未填', r2['note'])
        # 不帶 --rev 的列不會有這一段（歷史 248 列與預設路徑不受影響）
        self.assertFalse(any(M.REV_NOTE in r['note'] for r in hist_rows()))
        # q-3：--rev 的檔名含全形分號、定位字元 → 拒絕（正式與試算都一樣；否則 note 被切段，後半段會被當成核心段）
        for nm in ('a；人工確認臨時停市：2026-10-23.csv', 'a\tb.csv'):
            f = self.d / nm; f.write_bytes(self.rev().read_bytes()); b2 = self.log.read_bytes(); b3 = log2.read_bytes()
            with self.assertRaises(M.Refuse) as cm:
                M.run_month('2026-10', self.log, asof, f, self.d / 'w', rev_reason='測試', **kw)
            self.assertIn('檔名', str(cm.exception)); self.assertEqual(cm.exception.code, 2)
            with self.assertRaises(M.Refuse):
                M.run_month('2026-10', log2, asof, f, self.d / 'w')
            self.assertEqual((self.log.read_bytes(), log2.read_bytes()), (b2, b3))

    def test_p3_backfill_insufficient_keeps_old_row(self):
        """資料不足月用 --rev 補算（合成列，走 append_row）：新列追加、舊列不動；補算後不帶 --rev 重跑（仍是資料不足）→ 拒絕。"""
        rows = synth_rows(40); M.write_rows(self.log, rows)
        bad = next_row(rows, None, None, status=M.INSUFF); bad['note'] = '營收檔 2026-05 上市只有 3 家（前 3 個月中位數 990）；' + bad['note']
        self.assertEqual(M.append_and_log(self.log, bad), 'appended'); b = self.log.read_bytes()
        fix = next_row(rows, 0.01, 0.04, month=bad['rev_month'])
        fix['note'] = f'{M.REV_NOTE}tw_revenue_s158_2026-06.csv（登記版本 2026-06，sha256 {"a" * 64}），原因：版本 2026-05 營收不到齊'
        self.assertEqual(M.append_and_log(self.log, fix), 'appended')
        self.assertTrue(self.log.read_bytes().startswith(b))                                     # 舊的資料不足列一個位元組都沒動
        cur = M.latest_by_month(M.read_log(self.log)); self.assertEqual(cur[-1]['status'], '正常'); self.assertIn(M.REV_NOTE, cur[-1]['note'])
        b2 = self.log.read_bytes()
        with self.assertRaises(M.Refuse):                                                        # 預設版本重跑仍是資料不足 → 不准蓋回去
            M.append_and_log(self.log, bad)
        with self.assertRaises(M.Refuse):                                                        # 換一版補算而數值不同 → 拒絕
            M.append_and_log(self.log, dict(fix, F1=M.fmt(0.02)))
        self.assertEqual(self.log.read_bytes(), b2)

    # ---- p-4：--status 未登記月份不出現空括號；最新列仍是資料不足的月份列在 insufficient_months
    def test_p4_status_no_empty_brackets(self):
        rows = synth_rows(40, start='2023-07'); M.write_rows(self.log, rows)                     # 最後一月 2026-10
        M.append_row(self.log, next_row(rows, None, None, status=M.INSUFF))                      # 2026-11 資料不足
        b = self.log.read_bytes()
        st = M.status_table(self.log, pd.Timestamp('2026-12-19'))
        self.assertEqual([x['rev_month'] for x in st['months']][:2], ['2026-12', '2027-01'])
        for x in st['months']:
            self.assertNotIn('（）', x['revenue'], x); self.assertIn('還沒登記', x['revenue'])
        self.assertEqual(st['insufficient_months'], ['2026-11'])
        st2 = M.status_table(self.log, pd.Timestamp('2026-12-19'), str(self.rev()))             # 有檔名時括號照舊
        self.assertTrue(st2['months'][0]['revenue'].endswith('（tw_revenue_ext.csv）'))
        self.assertEqual(self.log.read_bytes(), b)

    # ---- p-4：identical 時新 note 追加到旁路紀錄檔（只增不改），紀錄檔不動
    def test_p4_identical_note_side_log(self):
        rows = synth_rows(40); M.write_rows(self.log, rows); side = self.d / M.IDEM_LOG
        a = next_row(rows, 0.01, 0.04, data_sha='dA')
        a['note'] = '營收檔 B.csv 對前一版 A.csv：已記錄月份（≤2026-04）差異 0 筆；前推面板重算 2026-04：F1 差 0.00e+00、F2 差 0.00e+00'
        self.assertEqual(M.append_and_log(self.log, a), 'appended'); b = self.log.read_bytes()
        self.assertFalse(side.exists())                                                          # 寫入新列不產生旁路紀錄
        self.assertEqual(M.append_and_log(self.log, dict(a)), 'identical'); self.assertFalse(side.exists())   # note 相同 → 不記
        a2 = dict(a, data_sha='dB', note=a['note'].replace('F1 差 0.00e+00', 'F1 差 1.20e-05').replace('差異 0 筆', '差異 3 筆（月份 2026-04）'))
        self.assertEqual(M.append_and_log(self.log, a2), 'identical')
        s1 = side.read_bytes(); l = s1.decode('utf-8').splitlines()
        self.assertEqual(len(l), 1); f = l[0].split('\t')
        self.assertEqual(f[1:], [a2['rev_month'], 'dB', a2['code_sha'], a2['note']]); self.assertRegex(f[0], r'^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$')
        self.assertEqual(M.append_and_log(self.log, a2), 'identical'); self.assertEqual(side.read_bytes(), s1)   # 同一筆不重複記
        a3 = dict(a2, note=a2['note'].replace('1.20e-05', '3.40e-05'))
        self.assertEqual(M.append_and_log(self.log, a3), 'identical')
        s2 = side.read_bytes(); self.assertTrue(s2.startswith(s1)); self.assertEqual(len(s2.decode('utf-8').splitlines()), 2)   # 只增不改
        with self.assertRaises(M.Refuse):                                                        # 被拒絕的重跑不留旁路紀錄
            M.append_and_log(self.log, dict(a3, F1=M.fmt(0.5), note=a3['note'].replace('3.40e-05', '9.99e-01')))
        self.assertEqual(side.read_bytes(), s2); self.assertEqual(self.log.read_bytes(), b)     # 紀錄檔從頭到尾不動

    def test_q3_side_log_not_utf8_refused(self):
        """q-3：idempotent_notes.log 含非 UTF-8 位元組 → identical 之後明確拒絕（結束碼 2），不丟未處理例外；旁路檔與紀錄檔都不動。"""
        rows = synth_rows(40); M.write_rows(self.log, rows); side = self.d / M.IDEM_LOG
        a = next_row(rows, 0.01, 0.04); a['note'] = '前推面板重算 2026-04：F1 差 0.00e+00、F2 差 0.00e+00'
        M.append_and_log(self.log, a); b = self.log.read_bytes()
        a2 = dict(a, note=a['note'].replace('F1 差 0.00e+00', 'F1 差 1.20e-05'))
        side.write_bytes(b'2026-12-20 10:00:00\t\xff\xfe bad\n'); sb = side.read_bytes()
        with self.assertRaises(M.Refuse) as cm:
            M.append_and_log(self.log, a2)
        self.assertEqual(cm.exception.code, 2); self.assertIn('UTF-8', str(cm.exception))
        self.assertEqual((side.read_bytes(), self.log.read_bytes()), (sb, b))
        self.assertEqual(M.append_and_log(self.log, dict(a)), 'identical')                       # note 相同的重跑不讀旁路檔，照舊 identical

    def test_p4_identical_via_run_month_logs_rev_note(self):
        """經 run_month：正式路徑同月用 --rev 換個原因重跑 → identical、紀錄檔不動、新 note 留在旁路紀錄檔。"""
        gl = pd.Timestamp('2026-12-20'); asof = pd.Timestamp('2026-12-19'); kw = dict(official=True, golive=gl)
        M.write_rows(self.log, synth_rows(40, start='2023-06'))
        res, r1 = M.run_month('2026-10', self.log, asof, self.rev(), self.d / 'w', rev_reason='第一次', **kw); b = self.log.read_bytes()
        res, r2 = M.run_month('2026-10', self.log, asof, self.rev(), self.d / 'w', rev_reason='第二次', **kw)
        self.assertEqual(res, 'identical'); self.assertEqual(self.log.read_bytes(), b)
        l = (self.d / M.IDEM_LOG).read_text(encoding='utf-8').splitlines()
        self.assertEqual(len(l), 1); self.assertIn('原因：第二次', l[0]); self.assertTrue(l[0].endswith(r2['note']))


@unittest.skipIf(os.environ.get('S158_SKIP_HEAVY') == '1', '跳過重測試')
class TestForwardTrial(unittest.TestCase):
    """重測試（真實資料，試算檔）：n-2 月 m 用版本 m；n-1 MON 的情境——2026-10 先用 2026-11 版寫入，改用預設（2026-10 版）重跑 → identical。"""
    def test_mon_n1_scenario_and_n2_default(self):
        d = tmpdir()
        try:
            hb = hist_bytes(); log = d / 'trial_log.csv'; log.write_bytes(hb)                         # q-1：只取歷史 248 列當起點
            res, r9 = M.run_month('2026-09', log, pd.Timestamp('2026-12-19'), None, d / 'w')
            self.assertEqual((res, r9['status'], r9['kind']), ('appended', '正常', '試算'))
            man = (d / 'inputs' / f'{r9["data_sha"]}.txt').read_text(encoding='utf-8')
            self.assertIn('revenue:tw_revenue_ext.csv ' + BC.FINAL_SHA['tw_revenue_ext.csv'], man)      # n-2：2026-09 用版本 2026-09
            v11 = BR.ensure_version('2026-11', M.BASE)
            res, r10 = M.run_month('2026-10', log, pd.Timestamp('2026-12-19'), str(v11), d / 'w')       # MON：先用 2026-11 版寫入
            self.assertEqual(res, 'appended'); self.assertIn('營收檔 tw_revenue_s158_2026-11.csv 對前一版', r10['note'])
            b = log.read_bytes()
            res, r10b = M.run_month('2026-10', log, pd.Timestamp('2026-12-19'), None, d / 'w')          # 預設＝版本 2026-10
            self.assertIn('營收檔 tw_revenue_s158_2026-10.csv 對前一版', r10b['note'])
            self.assertNotEqual(r10b['note'], r10['note'])
            self.assertEqual(res, 'identical'); self.assertEqual(log.read_bytes(), b)
            for k in ('F1', 'F2', 'M1', 'M2', 'M3', 'M1_flag', 'M2_flag', 'M3_flag', 'n'):
                self.assertEqual(r10b[k], r10[k], k)
            st = M.status_table(log, pd.Timestamp('2026-12-19'))
            self.assertEqual(st['months'][0]['rev_month'], '2026-11'); self.assertIn('tw_revenue_s158_2026-11.csv', st['months'][0]['revenue'])
            self.assertIn('還沒登記', st['months'][1]['revenue']); self.assertNotIn('（）', st['months'][1]['revenue'])   # p-4
            self.assertEqual(st['insufficient_months'], [])
            # D-194 p-3 補算路徑（真實資料）：下一個月 2026-11 還不能算，所以在另一份複本上重現——
            # 2026-10 先得到資料不足列（營收檔沒有 2026-10：用版本 2026-09 代表「版本 m 營收不到齊」），再用 --rev 指到含該月的登記版本補算。
            log3 = d / 'bf' / 'monitor_log.csv'; log3.parent.mkdir(); log3.write_bytes(hb + b[len(hb):].split(b'\n')[0] + b'\n')
            self.assertEqual([r['rev_month'] for r in M.read_log(log3)][-1], '2026-09')
            gl = pd.Timestamp('2026-12-20'); kw = dict(official=True, golive=gl)
            res, bad = M.run_month('2026-10', log3, pd.Timestamp('2026-12-19'), M.BASE / 'tw_revenue_ext.csv', d / 'w', rev_reason='重現資料不足', **kw)
            self.assertEqual((res, bad['status'], bad['M1']), ('appended', M.INSUFF, M.INSUFF)); b3 = log3.read_bytes()
            self.assertEqual(M.status_table(log3, pd.Timestamp('2026-12-19'))['insufficient_months'], ['2026-10'])
            v10 = BR.ensure_version('2026-10', M.BASE)
            with self.assertRaises(M.Refuse):                                                          # 沒附原因 → 拒絕
                M.run_month('2026-10', log3, pd.Timestamp('2026-12-19'), str(v10), d / 'w', **kw)
            res, fix = M.run_month('2026-10', log3, pd.Timestamp('2026-12-19'), str(v10), d / 'w', rev_reason='營收不到齊，用下一版補算', **kw)
            self.assertEqual((res, fix['status'], fix['kind']), ('appended', '正常', '歷史'))
            self.assertTrue(log3.read_bytes().startswith(b3))                                          # 資料不足列與之前各列不動
            sha10 = {r['version']: r['sha256'] for r in BR.read_ledger()}['2026-10']
            self.assertIn(f'指定營收檔（--rev）：tw_revenue_s158_2026-10.csv（登記版本 2026-10，sha256 {sha10}），原因：營收不到齊，用下一版補算', fix['note'].split('；'))
            for k in ('n', 'F1', 'F2', 'M1', 'M2', 'M3', 'M1_flag', 'M2_flag', 'M3_flag', 'report_line'):   # 補算值＝預設路徑（版本 2026-10）的值
                self.assertEqual(fix[k], r10b[k], k)
            self.assertEqual(M.status_table(log3, pd.Timestamp('2026-12-19'))['insufficient_months'], [])
            self.assertTrue(log3.read_bytes().startswith(hb)); self.assertEqual(M.read_log(log3)[:HIST_N], hist_rows())
            self.assertTrue(log.read_bytes().startswith(hb)); self.assertEqual(M.read_log(log)[:HIST_N], hist_rows())   # 歷史 248 列不動
            # 正式紀錄檔若已有 2026-09、2026-10 兩列：n、F1、F2、M1～M3、旗標、報告句必須與這裡的試算逐位相同（只有 kind 是歷史）
            off = {r['rev_month']: r for r in M.latest_by_month(M.read_log(M.LOG))}
            for m, mine in (('2026-09', r9), ('2026-10', r10b)):
                if m in off:
                    self.assertEqual(off[m]['kind'], '歷史')
                    for k in ('sig_date', 'hold_end', 'status', 'n', 'F1', 'F2', 'M1', 'M2', 'M3', 'M1_flag', 'M2_flag', 'M3_flag', 'report_line'):
                        self.assertEqual(off[m][k], mine[k], (m, k))
                    self.assertEqual(M.note_core(off[m]['note']), M.note_core(mine['note']))
        finally:
            shutil.rmtree(d)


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
                strip = lambda r: {k: r[k] for k in M.COLUMNS if k != 'code_sha'}                 # 逐欄（note 全文、data_sha）逐位相同
                self.assertEqual([strip(r) for r in off], [strip(r) for r in mine])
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
