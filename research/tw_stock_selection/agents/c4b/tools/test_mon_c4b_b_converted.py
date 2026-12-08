#!/usr/bin/env python3
"""MON-C4B-B 稽核測試（agents/data_monitor/mon_c4b_b/test_mon_c4b_b.py，sha b0050516…）依 D-071 修正後的轉寫版。
  * 獨立重算（fuzz）、真實 vintage 表介面（D-060 程式離線重建，只含總經數字）、引擎時序：照 MON 原意，改用修正後介面
    （核准檔、run_t1 由訊號帳＋vintage 表重算）。
  * 反例 CE1～CE10：原檔斷言的是缺陷行為；此處逐項改為斷言「被擋下」或「新的正確行為」（AUDIT.txt 第六節）。
  * MON 原檔未改動（屬 MON 稽核紀錄）。
執行：cd research/tw_stock_selection && TMPDIR=<暫存目錄> python3 -I -B agents/c4b/tools/test_mon_c4b_b_converted.py
只用合成 vintage／日曆／價格；真實 vintage 表只做離線重建核對與訊號（總經數字）；EF15M01 只讀表頭。不讀任何價格、nav、報酬。"""
import csv, os, random, subprocess, sys, tempfile, unittest
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c4b_signal as S   # noqa: E402
import c4b_t1 as T       # noqa: E402
import numpy as np       # noqa: E402
import pandas as pd      # noqa: E402
from test_c4b import make_approval, write_lines, _rb   # noqa: E402

ROOT = S.ROOT
VBASE = os.path.join(ROOT, 'raw/ext_macro_vintage')
URL0 = 'https://www.cbc.gov.tw/tw/cp-302-000000-synthetic-1.html'
EV = 'e' * 64


# ------------------------------------------------------------------ 獨立實作（MON 原文照錄：依 PREREG 第四節字面，不呼叫工具的規則函式）
def ym_shift(ym, k):
    y, m = int(ym[:4]), int(ym[5:7])
    n = y * 12 + m - 1 + k
    return '%04d-%02d' % (n // 12, n % 12 + 1)


def mon_month(table, dm, x):
    r = table.get(dm)
    if r is None:
        return 'INC', None
    if r['release_date'] >= x:
        return 'R06', None
    bad = (r['口徑'] != '日平均' or '解析：table_only' in r['note'] or '⚠' in r['note'] or '取表' in r['note']
           or not r['source_url'].startswith('https://www.cbc.gov.tw/') or len(r['source_file_sha256']) != 64)
    for k in ('m1b_yoy', 'm2_yoy'):
        s = r[k]
        if s.count('.') > 1 or not s.replace('-', '', 1).replace('.', '', 1).isdigit() or ('.' in s and len(s.split('.')[1]) > 2):
            bad = True
    if bad:
        return 'INC', None
    return 'OK', (Decimal(r['m1b_yoy']), Decimal(r['m2_yoy']))


def mon_sequence(table, xs):
    prev, out = 'CASH', []
    for x in xs:
        L = ym_shift(x[:7], -2); L3 = ym_shift(L, -3)
        a, b = mon_month(table, L, x), mon_month(table, L3, x)
        kinds = {a[0], b[0]}
        if 'INC' in kinds or ('R06' in kinds and prev is None):
            st, tgt, mg = 'INC', None, None
        elif 'R06' in kinds:
            st, tgt, mg = 'R06', prev, None
        else:
            mg = (a[1][0] - a[1][1]) - (b[1][0] - b[1][1])
            st, tgt = 'DONE', ('0050' if mg > 0 else 'CASH')
        out.append((x, st, tgt, mg))
        prev = tgt if st != 'INC' else None
    return out


def tool_norm(recs):
    m = {S.ST_DONE: 'DONE', S.ST_R06: 'R06', S.ST_INCOMPLETE: 'INC'}
    t = {S.STATE_0050: '0050', S.STATE_CASH: 'CASH', '': None}
    return [(r['x'], m[r['status']], t[r['target_state']], Decimal(r['margin']) if r['margin'] else None) for r in recs]


def weekday_cal(a, b):
    return [d.strftime('%Y-%m-%d') for d in pd.bdate_range(a, b) if d.strftime('%m-%d') != '01-01']


def write_vintage(path, rows):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f, lineterminator='\r\n'); w.writerow(S.VINTAGE_HEADER); w.writerows(rows)


def vrow(dm, rel, a, b, note=''):
    return [dm, rel, a, b, '日平均', URL0, 'b' * 64, note]


def f_rows():
    return [vrow('2026-08', '2026-09-23', '6.00', '6.10'), vrow('2026-09', '2026-10-27', '6.00', '6.20'),
            vrow('2026-10', '2026-11-23', '6.00', '6.30'), vrow('2026-11', '2026-12-23', '6.40', '6.20'),
            vrow('2026-12', '2027-01-25', '6.10', '6.20')]


class SynthD:
    def __init__(self, base, cal, seed=11, halts=()):
        self.IDX = pd.DatetimeIndex([pd.Timestamp(base)] + [pd.Timestamp(x) for x in cal if x > base])
        rng = np.random.default_rng(seed)
        self.C = 100 * np.cumprod(1 + rng.normal(0.0, 0.01, len(self.IDX)))
        self.TRADED = np.array([d.strftime('%Y-%m-%d') not in set(halts) for d in self.IDX])
        self.rf = np.full(len(self.IDX), 0.00004)
        self.t0 = 0


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = self.tmp.name
        self.ap, self.apsha = make_approval(self.d)
        self.vp = os.path.join(self.d, 'v.csv'); self.led = os.path.join(self.d, 'L.csv')

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, cal, through, as_of, extra=()):
        calp = write_lines(self.d, 'cal.txt', cal)
        return S.main(['--through', through, '--calendar', calp, '--t3', 'fixed', '--vintage', self.vp, '--ledger', self.led,
                       '--as-of', as_of, '--approval', self.ap, '--approval-sha', self.apsha] + list(extra))

    def monthly(self, cal, months):
        for ym in months:
            self.assertIn(self.cli(cal, ym, S.exec_date(cal, ym)), (0, 2), ym)

    def run_f(self, D, through):
        return T.run_t1(D, 'F', ledger_path=self.led, vintage_path=self.vp, through_month=through,
                        approval_path=self.ap, approval_sha=self.apsha)


# ------------------------------------------------------------------ 1. 獨立重算（合成 vintage 表 fuzz）
class TestIndependentRecompute(Base):
    def test_fuzz_synthetic_vintage(self):
        rng = random.Random(20261208)
        cal = weekday_cal('2026-06-01', '2029-12-31')
        n_cmp = n_tie = n_r06 = n_inc = 0
        for it in range(400):
            rows, table = [], {}
            for dm in S.ym_range('2026-06', '2029-10'):
                if rng.random() < 0.04:
                    continue
                rel_day = rng.choice([18, 23, 25, 27, 30])
                rel = '%s-%02d' % (ym_shift(dm, 1), min(rel_day, 28))
                if rng.random() < 0.05:
                    rel = '%s-%02d' % (ym_shift(dm, 2), rng.choice([1, 2, 3, 4, 5]))
                a = '%.2f' % rng.choice([rng.uniform(-5, 15), 5.0, 5.1])
                b = '%.2f' % rng.choice([rng.uniform(-5, 15), 5.0, 5.1])
                if rng.random() < 0.3:
                    a = a.rstrip('0').rstrip('.') if '.' in a else a
                note = rng.choice([''] * 20 + ['解析：table_only', '解析：sentence_only', '新聞稿文字與表不一致（x），取文字'])
                r = vrow(dm, rel, a, b, note)
                rows.append(r); table[dm] = dict(zip(S.VINTAGE_HEADER, r))
            p = os.path.join(self.d, 'v%d.csv' % it); write_vintage(p, rows)
            vt, _ = S.load_vintage(p)
            xs = [S.exec_date(cal, ym) for ym in S.ym_range('2026-12', '2029-12')]
            got = tool_norm(S.run_sequence(xs, vt))
            exp = mon_sequence(table, xs)
            self.assertEqual(got, exp, 'seed iter %d' % it)
            n_cmp += len(exp); n_tie += sum(1 for e in exp if e[3] == 0)
            n_r06 += sum(1 for e in exp if e[1] == 'R06'); n_inc += sum(1 for e in exp if e[1] == 'INC')
            os.remove(p)
        print('\n  fuzz：%d 個執行月逐月相符（平手 %d、R-06 %d、未完成 %d）' % (n_cmp, n_tie, n_r06, n_inc))
        self.assertGreater(n_tie, 0); self.assertGreater(n_r06, 0)

    def test_direction_tie_and_release_boundary(self):
        cal = weekday_cal('2026-12-01', '2027-03-31')
        x = S.exec_date(cal, '2027-01')
        self.assertEqual(x, '2027-01-05')
        rows = f_rows(); write_vintage(self.vp, rows)
        r = S.decide(x, S.STATE_CASH, S.load_vintage(self.vp)[0])
        self.assertEqual((r['gap_L'], r['gap_L3'], r['margin'], r['target_state']), ('0.20', '-0.10', '0.30', S.STATE_0050))
        rows[3] = vrow('2026-11', '2026-12-23', '6.00', '6.10'); write_vintage(self.vp, rows)
        r = S.decide(x, S.STATE_0050, S.load_vintage(self.vp)[0])
        self.assertEqual((r['margin'], r['target_state'], r['trade']), ('0.00', S.STATE_CASH, '是'))
        for rel, st in (('2027-01-05', S.ST_R06), ('2027-01-04', S.ST_DONE), ('2027-01-06', S.ST_R06)):
            rows = f_rows(); rows[3] = vrow('2026-11', rel, '6.40', '6.20'); write_vintage(self.vp, rows)
            self.assertEqual(S.decide(x, S.STATE_0050, S.load_vintage(self.vp)[0])['status'], st, rel)


# ------------------------------------------------------------------ 2. D-060 程式離線重建的真實 vintage 表（只算訊號）
class TestRealVintageInterface(Base):
    def test_rebuild_and_signal_recompute(self):
        out = os.path.join(self.d, 'rebuilt.csv')
        cp = subprocess.run([sys.executable, '-I', '-B', os.path.join(VBASE, 'scripts/build_cbc_table.py'), VBASE, '--out', out],
                            capture_output=True, text=True, cwd=self.d)
        self.assertEqual(cp.returncode, 0, cp.stdout[-800:] + cp.stderr[-800:])
        with open(os.path.join(VBASE, 'cbc_m1b_m2_vintage.csv'), 'rb') as f:
            self.assertEqual(_rb(out), f.read(), '重建結果與現表不同')
        rows, sha = S.load_vintage(out)
        self.assertEqual((min(rows), rows['2026-08']['_errors'], rows['2026-09']['_errors'], rows['2026-10']['_errors']), ('2007-07', [], [], []))
        table = {k: {c: v[c] for c in S.VINTAGE_HEADER} for k, v in rows.items()}
        last = max(rows)
        cal = weekday_cal('2007-09-01', '2027-03-31')
        xs = [S.exec_date(cal, ym) for ym in S.ym_range('2007-10', ym_shift(last, 2))]
        got, exp = tool_norm(S.run_sequence(xs, rows)), mon_sequence(table, xs)
        self.assertEqual(got, exp)
        print('\n  真實 vintage（sha %s…，%d 列至 %s）：%d 個執行月逐月相符' % (sha[:12], len(rows), last, len(exp)))


# ------------------------------------------------------------------ 3. T1 引擎時序（合成價格；經訊號帳）
class TestEngineTiming(Base):
    def test_weight_path_independent(self):
        cal = weekday_cal('2026-12-01', '2027-06-30')
        D = SynthD('2026-12-31', cal, halts=('2027-03-02',))
        rows = f_rows() + [vrow('2027-01', '2027-02-24', '6.00', '6.40'), vrow('2027-02', '2027-03-30', '6.00', '6.00'),
                           vrow('2027-03', '2027-05-04', '7.00', '6.00')]
        write_vintage(self.vp, rows)
        self.monthly(cal, S.ym_range('2027-01', '2027-05'))
        recs = S.latest_by_month(S.read_ledger(self.led))
        self.assertEqual([r['status'] for r in recs], [S.ST_DONE] * 4 + [S.ST_R06])
        sim = self.run_f(D, '2027-05')
        idx = [d.strftime('%Y-%m-%d') for d in D.IDX]
        exp_w, w, pend = [], 0.0, {}
        for r in recs:
            if r['status'] == S.ST_DONE:
                e = idx.index(r['x'])
                while not D.TRADED[e]:
                    e += 1
                pend[e] = float(r['target_weight'])
        for k in range(len(idx)):
            if k in pend:
                w = pend[k]
            exp_w.append(w)
        self.assertTrue(np.allclose(sim['x'].values, exp_w, atol=1e-12))
        self.assertEqual(sim['x'].loc['2027-01-04'], 0.0)
        self.assertEqual(sim['x'].loc['2027-03-02'], 1.0)
        self.assertEqual(sim['x'].loc['2027-03-03'], 0.0)
        t = idx.index('2027-01-05')
        gross = sim['nav'].iloc[t] + sim['cost'].iloc[t]
        self.assertAlmostEqual(gross / sim['nav'].iloc[t - 1] - 1, 0.00004, places=12)


# ------------------------------------------------------------------ 4. 反例（轉為被擋下／新的正確行為）
class TestCounterExamples(Base):
    def _ledger(self, cal, months=('2027-01', '2027-02')):
        write_vintage(self.vp, f_rows())
        self.monthly(cal, months)

    def test_CE1_no_synthetic_exemption(self):
        cal = weekday_cal('2026-12-01', '2027-03-31')
        self._ledger(cal)
        D = SynthD('2026-12-31', cal); D.SYNTHETIC = True
        with self.assertRaises(T.RefuseRun):                   # 預設核准（pin 未填）→ 拒跑；屬性無作用
            T.run_t1(D, 'F', ledger_path=self.led, vintage_path=self.vp, through_month='2027-02')
        self.run_f(D, '2027-02')                               # 只有暫存目錄自產核准檔才可跑合成資料
        Dr = T.B15.Data.__new__(T.B15.Data)
        with self.assertRaises(T.RefuseRun):                   # 測試核准不得用於真實 Data 型別
            self.run_f(Dr, '2027-02')

    def test_CE2_arbitrary_approval_file_refused(self):
        cal = weekday_cal('2026-12-01', '2027-03-31')
        self._ledger(cal)
        D = SynthD('2026-12-31', cal)
        fake = write_lines(self.d, 'anything.txt', ['隨手寫的檔 ' + ' '.join(T.code_sha().values())])
        with self.assertRaises(T.RefuseRun):                   # 格式不符
            T.run_t1(D, 'F', ledger_path=self.led, vintage_path=self.vp, through_month='2027-02',
                     approval_path=fake, approval_sha=S.sha256_file(fake))
        with self.assertRaises(T.RefuseRun):                   # 格式正確但 sha 未核定
            T.run_t1(D, 'F', ledger_path=self.led, vintage_path=self.vp, through_month='2027-02',
                     approval_path=self.ap, approval_sha='0' * 64)
        out = os.path.join(ROOT, 'agents/c4b/tools/CODE_C4B.sha256')   # 非暫存目錄（不建立檔，只驗路徑限制）
        with self.assertRaises(S.Refuse):
            S.verify_approval(out, self.apsha)

    def test_CE3_engine_recomputes_ledger(self):
        cal = weekday_cal('2026-12-01', '2027-03-31')
        self._ledger(cal)
        with open(self.led, encoding='utf-8', newline='') as f:
            rows = list(csv.reader(f))
        h = rows[0]; i = h.index('margin')
        rows[1][i] = '-0.30'                                    # margin＜0 卻標 0050
        with open(self.led, 'w', encoding='utf-8', newline='') as f:
            csv.writer(f, lineterminator='\n').writerows(rows)
        D = SynthD('2026-12-31', cal)
        with self.assertRaises(T.RefuseRun):                    # sha 鏈不符
            self.run_f(D, '2027-02')
        with open(S.chain_path(self.led), 'w') as f:            # 整條鏈一起偽造（D-072 s1 格式）：仍被重算核對擋下
            f.write('ok 2027-02-02T00:00:00+00:00 %s %d 2\n' % (S.sha256_file(self.led), os.path.getsize(self.led)))
        with self.assertRaises(T.RefuseRun) as cm:
            self.run_f(D, '2027-02')
        self.assertIn('重算不符', str(cm.exception))

    def test_CE4_future_attest_refused(self):
        cal = weekday_cal('2026-12-01', '2027-03-31')
        write_vintage(self.vp, f_rows()[:3])
        rc = self.cli(cal, '2027-01', '2026-12-20', ['--attest', '2026-11=unreleased@2027-01-05:' + EV])
        self.assertEqual(rc, 1); self.assertFalse(os.path.exists(self.led))
        rc = self.cli(cal, '2027-01', '2026-12-20', ['--attest', '2026-11=unreleased@2026-12-20:' + EV])
        self.assertEqual(rc, 3); self.assertFalse(os.path.exists(self.led))       # as_of＜x → 待定、不寫帳

    def test_CE5_future_months_skipped(self):
        cal = weekday_cal('2026-12-01', '2027-06-30')
        write_vintage(self.vp, f_rows()[:4])
        self.assertEqual(self.cli(cal, '2027-04', '2026-12-24'), 0)
        self.assertEqual([r['status'] for r in S.read_ledger(self.led)], [S.ST_DONE])

    def test_CE6_unscheduled_closure_supersedes(self):
        cal = weekday_cal('2026-12-01', '2027-03-31')
        write_vintage(self.vp, f_rows())
        self.assertEqual(self.cli(cal, '2027-01', '2027-01-05'), 0)
        cal2 = [d for d in cal if d != '2027-01-05']
        self.assertEqual(self.cli(cal2, '2027-01', '2027-01-06'), 0)
        L = S.read_ledger(self.led)
        self.assertEqual([(r['x'], r['supersedes_row']) for r in L], [('2027-01-05', ''), ('2027-01-06', '1')])
        self.assertIn('x_changed', L[1]['events'])
        sim = self.run_f(SynthD('2026-12-31', cal2), '2027-01')
        self.assertEqual(sim['x'].loc['2027-01-06'], 1.0)

    def test_CE7_old_discrepancy_does_not_block(self):
        cal = weekday_cal('2026-12-01', '2027-06-30')
        write_vintage(self.vp, f_rows()[:3])
        self.assertEqual(self.cli(cal, '2027-01', '2027-01-05', ['--attest', '2026-11=released@2027-01-05:' + EV]), 0)   # 認定錯：R-06
        write_vintage(self.vp, f_rows())                         # 後來取得：官方公布日其實是 12-23
        b = _rb(self.led)
        self.assertEqual(self.cli(cal, '2027-03', '2027-03-02'), 2)
        L = S.read_ledger(self.led)
        self.assertTrue(_rb(self.led).startswith(b))
        self.assertEqual([r['exec_month'] for r in L], ['2027-01', '2027-02', '2027-03'])   # 新月份照寫；2027-01 原列不動
        self.assertEqual(L[0]['status'], S.ST_R06)
        D = SynthD('2026-12-31', cal)
        with self.assertRaises(T.RefuseRun):                     # 未揭露前，引擎重算不符 → 未完成
            self.run_f(D, '2027-03')
        dec = write_lines(self.d, 'DECISIONS.md', ['| 2027-03-01 | D-998 | 其他 | 無關 |',
                                                   '| 2027-03-01 | D-999 | C4-B SIGNAL_LEDGER 2027-01 揭露 | 認定錯誤 |'])
        n0 = len(S.read_ledger(self.led))
        self.assertEqual(self.cli(cal, '2027-03', '2027-03-02', ['--disclosed', '2027-01=D-998', '--decisions', dec]), 2)  # J2：編號列不合 → 不採用
        self.assertEqual(self.cli(cal, '2027-03', '2027-03-02', ['--disclosed', '2027-01=D-12345', '--decisions', dec]), 2)
        self.assertEqual(len(S.read_ledger(self.led)), n0)
        self.assertEqual(self.cli(cal, '2027-03', '2027-03-02', ['--disclosed', '2027-01=D-999', '--decisions', dec]), 2)   # 2027-03 本身缺 L＝2027-01 → 未完成
        L = S.read_ledger(self.led)
        self.assertEqual((L[-1]['exec_month'], L[-1]['disclosure_ref'], L[-1]['supersedes_row'], L[-1]['status']), ('2027-01', 'D-999', '1', S.ST_DONE))
        self.assertEqual(len(self.run_f(D, '2027-02')), len(D.IDX))      # 揭露列後 2027-01～02 與重算一致
        with self.assertRaises(T.RefuseRun):
            self.run_f(D, '2027-03')                                     # 2027-03 未完成 → 仍拒跑

    def test_CE8_modified_signal_tool_refused(self):
        cal = weekday_cal('2026-12-01', '2027-03-31')
        d2 = os.path.join(self.d, 'tools'); os.makedirs(d2)
        for fn in ('c4b_signal.py', 'c4b_t1.py', 'approval_pin.txt'):
            with open(os.path.join(HERE, fn), encoding='utf-8') as f:
                src = f.read() + ('\n# modified\n' if fn == 'c4b_signal.py' else '')
            with open(os.path.join(d2, fn), 'w', encoding='utf-8') as f:
                f.write(src)
        write_vintage(self.vp, f_rows())
        calp = write_lines(self.d, 'cal.txt', cal)
        base = [sys.executable, '-I', '-B', os.path.join(d2, 'c4b_signal.py'), '--through', '2027-01', '--calendar', calp,
                '--t3', 'fixed', '--vintage', self.vp, '--ledger', self.led, '--as-of', '2027-01-05']
        cp = subprocess.run(base, capture_output=True, text=True, cwd=self.d)                       # 預設核准：pin 未填
        self.assertEqual(cp.returncode, 1, cp.stderr); self.assertIn('拒跑', cp.stderr)
        cp = subprocess.run(base + ['--approval', self.ap, '--approval-sha', self.apsha], capture_output=True, text=True, cwd=self.d)
        self.assertEqual(cp.returncode, 1, cp.stderr)                                                 # 核准檔記的是原程式 sha；
        self.assertTrue('程式已改動' in cp.stderr or '暫存根' in cp.stderr, cp.stderr)                # 副本置於暫存目錄時 ROOT 落在暫存根內，N1 先擋
        self.assertFalse(os.path.exists(self.led))

    def test_CE9_deleted_row_detected(self):
        cal = weekday_cal('2026-12-01', '2027-03-31')
        write_vintage(self.vp, f_rows())
        self.assertEqual(self.cli(cal, '2027-01', '2027-01-05'), 0)
        with open(self.led, encoding='utf-8') as f:
            hdr = f.readline()
        with open(self.led, 'w', encoding='utf-8') as f:
            f.write(hdr)
        self.assertEqual(self.cli(cal, '2027-01', '2027-01-05'), 1)
        os.remove(self.led)
        self.assertEqual(self.cli(cal, '2027-01', '2027-01-05'), 1)    # 整本刪除也察覺（sha 鏈仍在）

    def test_CE10_R14_zero_based_on_real_header(self):
        h = S.ef15_header_check(S.DEFAULT_EF15)                          # 只讀表頭；sha 核對
        self.assertEqual((S.EF15_COL_M1B, S.EF15_COL_M2), (28, 30))
        self.assertEqual((h[28], h[30]), (S.EF15_HDR_M1B, S.EF15_HDR_M2))
        self.assertIn('原始值', h[27])


if __name__ == '__main__':
    unittest.main(verbosity=2)
