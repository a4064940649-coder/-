#!/usr/bin/env python3
"""MON-C4B-B：C4-B 訊號工具與 T1 引擎的獨立稽核測試（反例＋獨立重算）。
執行：cd research/tw_stock_selection && TMPDIR=<scratchpad> python3 -I -B agents/data_monitor/mon_c4b_b/test_mon_c4b_b.py
只用：合成 vintage 表／合成日曆／合成價格（亂數）；D-060 央行程式以既有存檔離線重建的 vintage 表（只含總經數字，到 2026-10）；
EF15M01 只讀表頭與 H 段資料月是否齊全（不印數值）。不讀任何真實價格、nav、報酬、live_tracking、NEW-06／MIX-07 檔。
測試名以 CE_ 開頭者為「反例」：assert 的是現行工具的（有缺陷的）行為，用來證明稽核發現；修好後這些測試應改為斷言拒跑。"""
import csv, os, random, shutil, subprocess, sys, tempfile, unittest
from decimal import Decimal

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
TOOLS = os.path.join(ROOT, 'agents/c4b/tools')
sys.path.insert(0, TOOLS)
import c4b_signal as S   # noqa: E402
import c4b_t1 as T       # noqa: E402
import numpy as np       # noqa: E402
import pandas as pd      # noqa: E402

VBASE = os.path.join(ROOT, 'raw/ext_macro_vintage')
EF15 = os.path.join(ROOT, 'raw/ext_macro/cbc/6024_貨幣總計數/EF15M01.csv.gz')
URL0 = 'https://www.cbc.gov.tw/tw/cp-302-000000-synthetic-1.html'


# ------------------------------------------------------------------ 獨立實作（依 PREREG 第四節字面，不呼叫工具的規則函式）
def ym_shift(ym, k):
    y, m = int(ym[:4]), int(ym[5:7])
    n = y * 12 + m - 1 + k
    return '%04d-%02d' % (n // 12, n % 12 + 1)


def second_day(cal, ym):
    ds = [d for d in cal if d.startswith(ym)]
    return ds[1]


def mon_month(table, dm, x):
    r = table.get(dm)
    if r is None:
        return 'INC', None                          # R-06 只限官方 release_date ≥ x；表上沒有 → 不得推定（D-070 Q5）
    if r['release_date'] >= x:
        return 'R06', None                          # R-05：嚴格早於 x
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
    prev, out = 'CASH', []                         # R-09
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
    SYNTHETIC = True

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

    def tearDown(self):
        self.tmp.cleanup()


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
                    continue                                        # 表上缺月
                rel_day = rng.choice([18, 23, 25, 27, 30])
                rel = '%s-%02d' % (ym_shift(dm, 1), min(rel_day, 28))
                if rng.random() < 0.05:
                    rel = '%s-%02d' % (ym_shift(dm, 2), rng.choice([1, 2, 3, 4, 5]))     # 晚公布 → 常落在 x 前後
                a = '%.2f' % rng.choice([rng.uniform(-5, 15), 5.0, 5.1])
                b = '%.2f' % rng.choice([rng.uniform(-5, 15), 5.0, 5.1])
                if rng.random() < 0.3:
                    a = a.rstrip('0').rstrip('.') if '.' in a else a        # 表上末位 0 省略（OQ-02）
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
        print('\n  fuzz：%d 個執行月逐月相符（平手 %d、R-06 %d、未完成 %d）' % (n_cmp, n_tie, n_r06, n_inc))
        self.assertGreater(n_tie, 0); self.assertGreater(n_r06, 0)

    def test_direction_tie_and_release_boundary(self):
        cal = weekday_cal('2026-12-01', '2027-03-31')
        x = S.exec_date(cal, '2027-01')
        self.assertEqual(x, '2027-01-05')
        p = os.path.join(self.d, 'v.csv')
        # gap＝M1B−M2（非 M2−M1B）；margin＝gap(L)−gap(L−3)（非反向）
        rows = f_rows(); write_vintage(p, rows)
        r = S.decide(x, S.STATE_CASH, S.load_vintage(p)[0])
        self.assertEqual((r['gap_L'], r['gap_L3'], r['margin'], r['target_state']), ('0.20', '-0.10', '0.30', S.STATE_0050))
        # 平手 → 現金（即使前狀態 0050）
        rows[3] = vrow('2026-11', '2026-12-23', '6.00', '6.10'); write_vintage(p, rows)
        r = S.decide(x, S.STATE_0050, S.load_vintage(p)[0])
        self.assertEqual((r['margin'], r['target_state'], r['trade']), ('0.00', S.STATE_CASH, '是'))
        # 公布日＝x → R-06；x 前一日 → 可用
        for rel, st in (('2027-01-05', S.ST_R06), ('2027-01-04', S.ST_DONE), ('2027-01-06', S.ST_R06)):
            rows = f_rows(); rows[3] = vrow('2026-11', rel, '6.40', '6.20'); write_vintage(p, rows)
            self.assertEqual(S.decide(x, S.STATE_0050, S.load_vintage(p)[0])['status'], st, rel)


# ------------------------------------------------------------------ 2. D-060 程式離線重建的真實 vintage 表（只算訊號）
class TestRealVintageInterface(Base):
    def test_rebuild_and_signal_recompute(self):
        out = os.path.join(self.d, 'rebuilt.csv')
        cp = subprocess.run([sys.executable, '-I', '-B', os.path.join(VBASE, 'scripts/build_cbc_table.py'), VBASE, '--out', out],
                            capture_output=True, text=True, cwd=self.d)
        self.assertEqual(cp.returncode, 0, cp.stdout[-800:] + cp.stderr[-800:])
        with open(out, 'rb') as f:
            raw = f.read()
        with open(os.path.join(VBASE, 'cbc_m1b_m2_vintage.csv'), 'rb') as f:
            self.assertEqual(raw, f.read(), '重建結果與現表不同')
        rows, sha = S.load_vintage(out)                      # 表頭、欄數、CRLF 都讀得進去
        self.assertEqual((len(rows), min(rows), max(rows)), (232, '2007-07', '2026-10'))
        table = {k: {c: v[c] for c in S.VINTAGE_HEADER} for k, v in rows.items()}
        for k in ('2026-08', '2026-09', '2026-10'):
            self.assertEqual(rows[k]['_errors'], [], k)      # F 段首月 L−3＝2026-08 可用
        cal = weekday_cal('2007-09-01', '2027-02-28')
        xs = [S.exec_date(cal, ym) for ym in S.ym_range('2007-10', '2026-12')]
        got, exp = tool_norm(S.run_sequence(xs, rows)), mon_sequence(table, xs)
        self.assertEqual(got, exp)
        st = {}
        for e in exp:
            st[e[1]] = st.get(e[1], 0) + 1
        print('\n  真實 vintage（sha %s…）：%d 個執行月逐月相符；狀態分布 %s' % (sha[:12], len(exp), st))


# ------------------------------------------------------------------ 3. T1 引擎時序（合成價格）
class TestEngineTiming(Base):
    def test_weight_path_independent(self):
        cal = weekday_cal('2026-12-01', '2027-06-30')
        D = SynthD('2026-12-31', cal, halts=('2027-03-02',))
        p = os.path.join(self.d, 'v.csv')
        rows = f_rows() + [vrow('2027-01', '2027-02-24', '6.00', '6.40'), vrow('2027-02', '2027-03-30', '6.00', '6.00'),
                           vrow('2027-03', '2027-05-04', '7.00', '6.00')]        # 2027-03 晚公布 → 2027-05 R-06
        write_vintage(p, rows)
        xs = T.exec_dates_from_index(D.IDX, '2027-01', '2027-05')
        recs = S.run_sequence(xs, S.load_vintage(p)[0])
        self.assertEqual([r['status'] for r in recs], [S.ST_DONE] * 4 + [S.ST_R06])
        sim = T.run_t1(D, recs, 'F')
        idx = [d.strftime('%Y-%m-%d') for d in D.IDX]
        # 獨立推導：x 收盤（停牌順延至下一成交日）後的持有比例；R-06 不放鍵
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
        self.assertEqual(sim['x'].loc['2027-01-04'], 0.0)            # 基期後首日全現金（R-09）
        self.assertEqual(sim['x'].loc['2027-03-02'], 1.0)            # 停牌日不成交，維持前倉
        self.assertEqual(sim['x'].loc['2027-03-03'], 0.0)            # 順延到復牌第一日
        # 第 t 日報酬由 t−1 收盤後狀態決定：x＝2027-01-05 當日報酬只有現金 rf（扣成本前）
        t = idx.index('2027-01-05')
        gross = sim['nav'].iloc[t] + sim['cost'].iloc[t]
        self.assertAlmostEqual(gross / sim['nav'].iloc[t - 1] - 1, 0.00004, places=12)


# ------------------------------------------------------------------ 4. 反例（現行行為＝缺陷；修好後應改斷言拒跑）
class TestCounterExamples(Base):
    def _recs(self, cal):
        p = os.path.join(self.d, 'v.csv'); write_vintage(p, f_rows())
        xs = [S.exec_date(cal, ym) for ym in ('2027-01', '2027-02')]
        return S.run_sequence(xs, S.load_vintage(p)[0])

    def test_CE1_synthetic_flag_bypasses_approval(self):
        cal = weekday_cal('2026-12-01', '2027-03-31')
        D = SynthD('2026-12-31', cal); D.SYNTHETIC = False
        with self.assertRaises(T.RefuseRun):
            T.run_t1(D, self._recs(cal), 'F')
        D.SYNTHETIC = True                                 # 呼叫端在任何物件（含 benchlib.Data）設此屬性即可免核准
        T.run_t1(D, self._recs(cal), 'F')

    def test_CE2_any_file_with_shas_is_approval(self):
        cal = weekday_cal('2026-12-01', '2027-03-31')
        D = SynthD('2026-12-31', cal); D.SYNTHETIC = False
        fake = os.path.join(self.d, 'anything.txt')
        with open(fake, 'w') as f:
            f.write('隨手寫的檔 ' + ' '.join(T.code_sha().values()))
        T.run_t1(D, self._recs(cal), 'F', approval=fake)  # 不限 agents/c4b/CODE_C4B.sha256，也不核對檔本身

    def test_CE3_engine_trusts_ledger_rows(self):
        cal = weekday_cal('2026-12-01', '2027-03-31')
        recs = self._recs(cal)
        bad = [dict(recs[0], margin='-0.30', target_state=S.STATE_0050, target_weight='1.0'), recs[1]]
        T.run_t1(SynthD('2026-12-31', cal), bad, 'F')       # margin＜0 卻持 0050：引擎不重算、不核對 vintage／訊號帳 sha

    def test_CE4_future_attest_and_as_of_unused(self):
        cal = weekday_cal('2026-12-01', '2027-03-31')
        p = os.path.join(self.d, 'v.csv'); write_vintage(p, f_rows()[:3])        # 2026-11 尚未在表上
        led = os.path.join(self.d, 'L.csv'); calp = os.path.join(self.d, 'cal.txt')
        with open(calp, 'w') as f:
            f.write('\n'.join(cal) + '\n')
        rc = S.main(['--through', '2027-01', '--calendar', calp, '--t3', 'fixed', '--vintage', p, '--ledger', led,
                     '--as-of', '2026-12-20', '--attest', '2026-11=unreleased@2027-01-05'])
        self.assertEqual(rc, 0)                              # 12-20 就以「截至 2027-01-05 未公布」寫入終局 R-06
        self.assertEqual(S.read_ledger(led)[0]['status'], S.ST_R06)

    def test_CE5_future_months_written_as_incomplete(self):
        cal = weekday_cal('2026-12-01', '2027-06-30')
        p = os.path.join(self.d, 'v.csv'); write_vintage(p, f_rows()[:4])
        led = os.path.join(self.d, 'L.csv'); calp = os.path.join(self.d, 'cal.txt')
        with open(calp, 'w') as f:
            f.write('\n'.join(cal) + '\n')
        rc = S.main(['--through', '2027-04', '--calendar', calp, '--t3', 'fixed', '--vintage', p, '--ledger', led,
                     '--as-of', '2026-12-24'])
        self.assertEqual(rc, 2)
        self.assertEqual([r['status'] for r in S.read_ledger(led)], [S.ST_DONE] + [S.ST_INCOMPLETE] * 3)

    def test_CE6_unscheduled_closure_strands_ledger(self):
        cal = weekday_cal('2026-12-01', '2027-03-31')
        p = os.path.join(self.d, 'v.csv'); write_vintage(p, f_rows())
        led = os.path.join(self.d, 'L.csv')
        rows = S.load_vintage(p)[0]
        S.append_ledger(led, S.run_sequence([S.exec_date(cal, '2027-01')], rows), 'v', 't')
        cal2 = [d for d in cal if d != '2027-01-05']                         # 颱風臨時休市：第 2 個交易日變 01-06
        S.append_ledger(led, S.run_sequence([S.exec_date(cal2, '2027-01')], rows), 'v', 't')
        L = S.read_ledger(led)
        self.assertEqual([r['x'] for r in L], ['2027-01-05', '2027-01-06'])   # 同月兩列、無 supersedes
        D = SynthD('2026-12-31', cal2)
        with self.assertRaises(T.RefuseRun):
            T.run_t1(D, S.latest_by_x(L), 'F')                               # 舊列無法作廢 → 永遠拒跑

    def test_CE7_one_old_discrepancy_blocks_all_new_months(self):
        cal = weekday_cal('2026-12-01', '2027-06-30')
        p = os.path.join(self.d, 'v.csv'); write_vintage(p, f_rows()[:3])
        led = os.path.join(self.d, 'L.csv')
        xs = [S.exec_date(cal, '2027-01')]
        S.append_ledger(led, S.run_sequence(xs, S.load_vintage(p)[0], attest=S.parse_attest(['2026-11=released@2027-01-05'])), 'v', 't')
        write_vintage(p, f_rows())                                           # 後來取得：官方公布日其實是 12-23（認定錯）
        xs2 = [S.exec_date(cal, ym) for ym in ('2027-01', '2027-02', '2027-03')]
        with self.assertRaises(S.Refuse):
            S.append_ledger(led, S.run_sequence(xs2, S.load_vintage(p)[0]), 'v', 't')
        self.assertEqual(len(S.read_ledger(led)), 1)                         # 2027-02 起的新月份全部寫不進去

    def test_CE8_signal_tool_runs_after_modification(self):
        cal = weekday_cal('2026-12-01', '2027-03-31')
        d2 = os.path.join(self.d, 'tools'); os.makedirs(d2)
        with open(os.path.join(TOOLS, 'c4b_signal.py'), encoding='utf-8') as f:
            src = f.read() + '\n# modified\n'
        with open(os.path.join(d2, 'c4b_signal.py'), 'w', encoding='utf-8') as f:
            f.write(src)
        p = os.path.join(self.d, 'v.csv'); write_vintage(p, f_rows())
        calp = os.path.join(self.d, 'cal.txt')
        with open(calp, 'w') as f:
            f.write('\n'.join(cal) + '\n')
        led = os.path.join(self.d, 'L.csv')
        cp = subprocess.run([sys.executable, '-I', '-B', os.path.join(d2, 'c4b_signal.py'), '--through', '2027-01', '--calendar', calp,
                             '--t3', 'fixed', '--vintage', p, '--ledger', led], capture_output=True, text=True, cwd=self.d)
        self.assertEqual(cp.returncode, 0, cp.stderr)                       # 改過的程式照樣寫帳（D-070 Q10 要求拒跑）
        self.assertTrue(os.path.exists(led))

    def test_CE9_deleted_row_silently_reappended(self):
        cal = weekday_cal('2026-12-01', '2027-03-31')
        p = os.path.join(self.d, 'v.csv'); write_vintage(p, f_rows())
        led = os.path.join(self.d, 'L.csv')
        rows = S.load_vintage(p)[0]
        S.append_ledger(led, S.run_sequence([S.exec_date(cal, '2027-01')], rows), 'v', 't', now_utc='2027-01-04T00:00:00+00:00')
        with open(led, encoding='utf-8') as f:
            hdr = f.readline()
        with open(led, 'w', encoding='utf-8') as f:
            f.write(hdr)                                                     # 刪掉終局列
        n, _ = S.append_ledger(led, S.run_sequence([S.exec_date(cal, '2027-01')], rows), 'v', 't', now_utc='2027-02-01T00:00:00+00:00')
        self.assertEqual(n, 1)                                               # 工具無法察覺（只能靠 git 歷史）

    def test_CE10_R14_column_base_on_real_header(self):
        with self.assertRaises(S.Refuse) as cm:
            S.ef15_revised(EF15)                                             # 1 起算第 28／30 欄是「原始值」→ 拒跑
        self.assertIn('原始值', str(cm.exception))
        import gzip
        with gzip.open(EF15, 'rt', encoding='utf-8-sig', newline='') as f:
            h = [c.replace(' ', '') for c in next(csv.reader(f))]
        self.assertEqual((h[28], h[30]), (S.EF15_HDR_M1B, S.EF15_HDR_M2))  # 0 起算才對得上 R-14 括號內欄名


if __name__ == '__main__':
    unittest.main(verbosity=2)
