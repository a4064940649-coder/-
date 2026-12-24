#!/usr/bin/env python3
"""N07b 訓練／驗證程式單元測試（合成資料；不讀任何真實價格、不算任何真實報酬）。用法：python3 -I -B test_n07b.py"""
import sys, json, tempfile, unittest, subprocess, os
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import n07blib as L      # noqa: E402
import fcaplib as FL     # noqa: E402


def toy(T=60, N=8, seed=1):
    """小型合成陣列：0050 固定 +0.1%／日、個股 +1%／日；全部可交易。"""
    rng = np.random.default_rng(seed)
    E = np.cumprod(np.r_[1.0, np.full(T - 1, 1.001)])
    C = np.tile(np.linspace(20, 90, N)[None, :], (T, 1)) * np.cumprod(np.r_[np.ones((1, N)), np.full((T - 1, N), 1.01)], axis=0)
    R = np.r_[np.zeros((1, N)), C[1:] / C[:-1] - 1]
    return dict(E50=E, E50O=E.copy(), E50C_raw=E * 100, R=R, AOR=np.ones((T, N)), C=C, LIMUP=C * 1.1, LIMDN=C * 0.9, HAS=np.ones((T, N), bool),
                V60=np.full((T, N), 2e8), AMT=np.full((T, N), 1e10), last_listed=np.full(N, T - 1), t0=1, IDX=[f'2020-01-{i:02d}' if i < 29 else f'2020-02-{i-28:02d}' for i in range(1, T + 1)],
                etf_tick=lambda p: 0.05)


class TestMix(unittest.TestCase):
    def test_identity_when_no_basket(self):
        A = toy(); sched = {10: ('build', 0), 20: ('exit', 0)}
        m = L.build_basket_mix(A, sched, lambda e: None, {10: 1e6, 20: 1e6}, {10: 1e6, 20: 1e6})
        self.assertTrue(m['identity']); self.assertIs(m['E50'], A['E50'])

    def test_weight_and_cap(self):
        A = toy(); sched = {10: ('build', 0), 30: ('exit', 0)}
        cand = np.arange(8)
        m = L.build_basket_mix(A, sched, lambda e: cand, {10: 1e6, 30: 1e6}, {10: 1e6, 30: 1e6})
        b = m['builds'][0]
        self.assertEqual(b['n_bought'], 5)
        self.assertLessEqual(b['bought'], b['cap_amt'] + 1e-6)
        self.assertAlmostEqual(b['weight'], b['bought'] / 1e6)
        for j, n in b['lots'].items():                         # 每檔目標 10 萬，整張
            self.assertLessEqual(n * A['C'][10, j] * 1000, 1e5 + 1e-6)
        # 混合指數在籃子期間應高於 0050（個股每日 +1% > 0050 +0.1%），出場後回到 0050 漲幅
        self.assertGreater(m['E50'][30] / m['E50'][10], A['E50'][30] / A['E50'][10])
        r = m['E50'][40] / m['E50'][31]; self.assertAlmostEqual(r, A['E50'][40] / A['E50'][31], places=12)

    def test_cap_reduction_by_code_desc(self):
        A = toy(); sched = {10: ('build', 0)}
        cand = np.arange(5)
        m = L.build_basket_mix(A, sched, lambda e: cand, {10: 1e6}, {10: 2e5})    # 本格 0050 部位只有 20 萬 → 上限 10 萬
        b = m['builds'][0]
        self.assertLessEqual(b['bought'], 1e5 + 1e-6)
        lots_full = {j: int(np.floor(1e5 / (A['C'][10, j] * 1000))) for j in cand}
        reduced = [j for j in cand if b['lots'].get(int(j), 0) < lots_full[j]]
        self.assertTrue(reduced)
        self.assertEqual(max(reduced), max(int(j) for j in cand if lots_full[j] > 0))   # 先從代號最大者減

    def test_limit_up_not_bought_and_limit_down_deferred(self):
        A = toy(); A['LIMUP'][10, 0] = A['C'][10, 0]; A['LIMDN'][30, 1] = A['C'][30, 1]
        sched = {10: ('build', 0), 30: ('exit', 0)}
        m = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 30: 1e6}, {10: 1e6, 30: 1e6})
        self.assertNotIn(0, m['builds'][0]['lots'])
        sells = [(tr['j'], tr['t']) for tr in m['trades'] if tr['side'] == 'sell']
        self.assertIn((1, 31), sells)                          # 跌停那天賣不掉，次一交易日賣
        self.assertNotIn((1, 30), sells)
        self.assertGreater(m['n_pending_days'], 0)

    def test_ban_refill_and_drop_seg(self):
        A = toy(); sched = {10: ('build', 0), 30: ('exit', 0)}
        cand = np.arange(8)
        m = L.build_basket_mix(A, sched, lambda e: cand, {10: 1e6, 30: 1e6}, {10: 1e6, 30: 1e6}, ban={(0, A['IDX'][10][:7])})
        self.assertEqual(m['builds'][0]['list'], [1, 2, 3, 4, 5])
        m2 = L.build_basket_mix(A, sched, lambda e: cand, {10: 1e6, 30: 1e6}, {10: 1e6, 30: 1e6}, drop_seg=0)
        self.assertTrue(m2['identity'])

    def test_delist(self):
        A = toy(); A['last_listed'][0] = 20; sched = {10: ('build', 0), 40: ('exit', 0)}
        m = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 40: 1e6}, {10: 1e6, 40: 1e6})
        m0 = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 40: 1e6}, {10: 1e6, 40: 1e6}, delist_zero=True)
        self.assertTrue(any(sp['why'] == 'delist' for sp in m['spells']))
        self.assertLess(m0['E50'][-1], m['E50'][-1])

    def test_costs_reduce(self):
        A = toy(); sched = {10: ('build', 0), 30: ('exit', 0)}
        a = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 30: 1e6}, {10: 1e6, 30: 1e6}, cm=1.0)
        b = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 30: 1e6}, {10: 1e6, 30: 1e6}, cm=2.0)
        c = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 30: 1e6}, {10: 1e6, 30: 1e6}, xslip=0.002)
        z = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 30: 1e6}, {10: 1e6, 30: 1e6}, cm=0.0)
        self.assertLess(b['E50'][-1], a['E50'][-1]); self.assertLess(c['E50'][-1], a['E50'][-1]); self.assertGreater(z['E50'][-1], a['E50'][-1])

    def test_slip_rate(self):
        self.assertAlmostEqual(L.slip_rate(6e8, 100.0), 0.003 + 0.25 / 100)
        self.assertAlmostEqual(L.slip_rate(5e7, 40.0), 0.005 + 0.025 / 40)


class TestSchedule(unittest.TestCase):
    def test_schedule(self):
        ON = np.ones(40, bool); ON[10:20] = False; ON[25:30] = False
        me = np.zeros(40, bool); me[14] = True
        s = L.exec_schedule(ON, me, 1, 39)
        self.assertEqual(s[10], ('build', 0)); self.assertEqual(s[15], ('build', 0)); self.assertEqual(s[20], ('exit', 0))
        self.assertEqual(s[25], ('build', 1)); self.assertEqual(s[30], ('exit', 1))
        self.assertEqual(L.off_segments(ON, 1, 39), [(10, 19), (25, 29)])

    def test_paths_and_seed(self):
        p = L.paths_of(1_200_000)
        self.assertEqual(len(p), 16); self.assertEqual(p[0], (0, 0, 1.2e6)); self.assertEqual(p[3], (3, 0, 1.5e6)); self.assertEqual(p[4], (4, 1, 1.2e6))
        self.assertEqual(L.RND_SEED(15, 49), 268000 + 750 + 49)


class TestStats(unittest.TestCase):
    def test_pairs_and_gate(self):
        keys = [L.path_key(s, c) for _, s, c in L.paths_of(1_000_000)]
        so = {L.path_key(s, c): s for _, s, c in L.paths_of(1_000_000)}
        x = {k: 0.12 for k in keys}; y = {k: 0.10 for k in keys}
        p = L.pairs(x, y, keys, so)
        self.assertAlmostEqual(p['median'], 2.0); self.assertEqual(p['n_ge025'], 16); self.assertTrue(L.gate_count(p, 1.0, 'n_ge025'))
        y2 = dict(y); [y2.__setitem__(k, 0.13) for k in keys if so[k] == 3]
        p2 = L.pairs(x, y2, keys, so)
        self.assertEqual(p2['n_ge025'], 12); self.assertFalse(p2['all_shifts_positive']); self.assertFalse(L.gate_count(p2, 1.0, 'n_ge025'))

    def test_verdict_status(self):
        self.assertEqual(L.verdict_status(True, True), '通過'); self.assertEqual(L.verdict_status(None, True), '暫定'); self.assertEqual(L.verdict_status(None, False), '不通過')

    def test_dsr_monotone(self):
        a = L.dsr(2.0, 1200, 6547); b = L.dsr(2.0, 1200, 12401)
        self.assertGreaterEqual(a, b)

    def test_seg_contrib(self):
        env = L.DryEnv(train=False)
        n = pd.Series(np.linspace(1, 2, env.T), index=env.idx)
        c = L.seg_contrib(n, n, env, env.idx[0], env.idx[-1])
        self.assertTrue(c and all(abs(v) < 1e-12 for v in c.values()))


class TestGates(unittest.TestCase):
    def test_release_sentence(self):
        self.assertTrue(L.release_text_ok('| 2026-12-30 | D-400 | 放行執行：N07b validate | 總監 |'))
        self.assertFalse(L.release_text_ok('| D-400 | 不放行執行：N07b validate |'))
        self.assertFalse(L.release_text_ok('| D-400 | 放行執行：N07b validate2 |'))
        self.assertFalse(L.release_text_ok('| D-400 | 放行執行：N07b train |'))

    def test_read_cstar_missing(self):
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            with self.assertRaises(L.Refuse):
                L.read_cstar(Path(d))

    def test_refuse_if_exists(self):
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            p = Path(d) / 'results_train.json'; p.write_text('{}')
            with self.assertRaises(L.Refuse):
                L.refuse_if_exists(p)

    def test_unfinished(self):
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            d = Path(d)
            (d / L.RUN_LOG).write_text('x｜train 正式開始：a\n', encoding='utf-8')
            self.assertTrue(L.unfinished('train', d)); self.assertFalse(L.unfinished('validate', d))
            (d / L.RUN_LOG).write_text('x｜train 正式開始：a\ny｜train 正式完成：b\n', encoding='utf-8')
            self.assertFalse(L.unfinished('train', d))

    def test_ledger_reads(self):
        lg = L.ledger()
        self.assertGreater(lg['N_upper'], lg['N'])

    def test_k8_and_fixed_texts(self):
        self.assertTrue(L.k8(extra=(L.AG / 'n04_regime_base' / 'n04lib.py', HERE / 'fcaplib.py', HERE / 'fcap.py')))
        self.assertEqual(FL.leaks_in_obj(L.FIXED_TEXTS, tuple(str(x) for x in range(1000, 10000))), [])

    def test_blocked_time(self):
        import datetime as dt
        T = lambda h, m: dt.datetime(2026, 12, 25, h, m, tzinfo=L.TPE)
        self.assertTrue(L.blocked_time(T(8, 10))); self.assertFalse(L.blocked_time(T(9, 0))); self.assertTrue(L.blocked_time(T(18, 30)))

    def test_not_committed(self):
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            p = Path(d) / 'x.txt'; p.write_text('a')
            self.assertFalse(L.committed(p))
        self.assertTrue(L.committed(HERE / 'PREREG.txt'))


class TestDryEnd2End(unittest.TestCase):
    def test_dry_cell_converges_and_k2b(self):
        env = L.DryEnv(train=True)
        nav, lg, st, mix, conv = env.cell('CT12_HALF', 0, 1.2e6)
        self.assertLess(conv[-1], 1e-3)
        import k_checks as KC
        self.assertTrue(KC.k2b(env, mix)['ok'])
        self.assertTrue(all(b['bought'] <= b['cap_amt'] + 1e-6 for b in mix['builds'] if not b['skipped']))

    def test_train_dry_runs(self):
        r = subprocess.run([sys.executable, '-I', '-B', str(HERE / 'train.py'), '--dry'], capture_output=True, text=True, timeout=1200)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertIn('dry ok', r.stdout)
        out = L.SCR / 'dry' / 'train' / 'seed268'
        res = json.loads((out / 'results_train.json').read_text(encoding='utf-8'))
        self.assertEqual(len(res['paths']), 16)
        self.assertEqual(set(res['cells']), set(L.CELLS))
        for c in L.CELLS:
            self.assertEqual(set(res['cells'][c]['gates']), {'T0_E0', 'T0_MECH', 'T0_RB', 'T0_CUR', 'T0_K7', 'T0_OFF'})
        fz = (out / 'FROZEN.txt').read_text(encoding='utf-8')
        self.assertIn('FROZEN_CELL', fz)


if __name__ == '__main__':
    unittest.main(verbosity=1)
