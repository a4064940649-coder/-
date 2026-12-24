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

    def test_cap_reduction_round_robin(self):
        """T4：五檔同價、超過 50% → 依代號由大到小每檔輪流減一張（不得把一檔減到 0 才換下一檔）。"""
        A = toy(); A['C'][10, :5] = 10.0; sched = {10: ('build', 0)}
        m = L.build_basket_mix(A, sched, lambda e: np.arange(5), {10: 1e6}, {10: 7.4e5})    # 每檔目標 10 萬＝10 張；上限 37 萬＝37 張
        lots = [m['builds'][0]['lots'].get(j, 0) for j in range(5)]
        self.assertEqual(sum(lots), 37); self.assertEqual(lots, [8, 8, 7, 7, 7])
        self.assertLessEqual(max(lots) - min(lots), 1)

    def test_sell_cap_5pct_deferred(self):
        """T2／R3 P1(b)：5% 上限不足一張 → 當日一張都不賣，全部順延。"""
        A = toy(); sched = {10: ('build', 0), 30: ('exit', 0)}
        A['AMT'][30, :] = 1e5                                    # 5% ＝ 5,000 元：連一張都賣不了 → 全部順延
        m = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 30: 1e6}, {10: 1e6, 30: 1e6})
        self.assertFalse(any(t['t'] == 30 and t['side'] in ('sell', 'adjust_out') for t in m['trades']))
        self.assertTrue(any(t['t'] == 31 and t['side'] == 'sell' for t in m['trades']))
        self.assertGreater(m['n_pending_days'], 0)

    def test_buy_cap_on_delta(self):
        """T2：買單 5% 上限看買賣差額；少買時不賣現有部位。"""
        A = toy(); sched = {10: ('build', 0), 20: ('build', 0)}
        m0 = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 20: 1e6}, {10: 1e6, 20: 1e6})
        A['AMT'][20, :] = 1.0                                    # 重建日成交值極小：不能加碼，也不得因此賣掉
        m = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 20: 2e6}, {10: 1e6, 20: 2e6})
        self.assertFalse(any(t['t'] == 20 and t['side'] == 'sell' for t in m['trades']))

    def test_hold_limit_up_not_sold(self):
        """T3：仍在名單的續抱股，重建日收盤漲停 → 不加碼、不被整檔賣掉。"""
        A = toy(); sched = {10: ('build', 0), 20: ('build', 0)}
        A['LIMUP'][20, 0] = A['C'][20, 0]
        m = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 20: 1e6}, {10: 1e6, 20: 1e6})
        self.assertFalse(any(t['t'] == 20 and t['j'] == 0 for t in m['trades'] if t['side'] == 'sell' and t['lots'] >= m['builds'][0]['lots'].get(0, 0)))
        self.assertGreater(m['builds'][1]['holding_ntd'].get(0, 0.0), 0.0)          # 減碼可、不得整檔賣掉
        self.assertFalse(any(t['t'] == 20 and t['j'] == 0 and t['side'] in ('buy', 'adjust_in') for t in m['trades']))   # 漲停不加碼、不補零頭

    def test_hold_notrade_unchanged(self):
        A = toy(); sched = {10: ('build', 0), 20: ('build', 0)}
        A['HAS'][20, 0] = False
        m = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 20: 1e6}, {10: 1e6, 20: 1e6})
        self.assertFalse(any(t['t'] == 20 and t['j'] == 0 for t in m['trades']))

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
        self.assertFalse(L.release_text_ok('| D-400 | 不得放行執行：N07b validate |'))
        self.assertFalse(L.release_text_ok('| D-400 | 尚未放行執行：N07b validate |'))
        self.assertTrue(L.release_text_ok('| D-400 | ① 放行執行：N07b validate。 |'))
        self.assertTrue(L.release_text_ok('| D-400 | 前文。放行執行：N07b validate |'))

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
        self.assertEqual(len(conv), L.N_PASS); self.assertLess(conv[-1], L.GAP_STOP)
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


class TestMON(unittest.TestCase):
    def test_swap_rates(self):
        """T1：f＝0.5 時引擎 0050 流量的滑價率＝0.5×0050 半跳動率＋0.5×籃子滑價、稅率＝0.5×0.1%＋0.5×0.3%；f＝1 時逐位為原值。"""
        import types
        P = types.SimpleNamespace(E50=np.ones(3), E50O=np.ones(3), E50O_raw=np.array([100.0, 100.0, 100.0]), E50C_raw=np.array([100.0, 100.0, 100.0]))
        orig = lambda p: 0.05
        st = types.SimpleNamespace(etf_tick=orig); s10 = types.SimpleNamespace(TAX_ETF=0.001)
        mix = dict(E50=np.ones(3), E50O=np.ones(3), f_open=np.array([1.0, 0.5, 1.0]), sb_open=np.array([0.0, 0.004, 0.0]))
        with L.swapped_basket(P, mix, st, s10, orig):
            po = P.E50O_raw[1]
            rate = 0.5 * st.etf_tick(po) / po
            self.assertAlmostEqual(rate, 0.5 * (0.5 * 0.05 / 100) + 0.5 * 0.004, places=15)
            self.assertAlmostEqual(s10.TAX_ETF * 1.0, 0.5 * 0.001 + 0.5 * 0.003, places=15)
            self.assertEqual(P.E50O_raw[0], 100.0)
            self.assertEqual(st.etf_tick(P.E50O_raw[0]), 0.05)
            self.assertEqual(s10.TAX_ETF * 1.0, 0.001)
        self.assertIs(st.etf_tick, orig); self.assertEqual(s10.TAX_ETF, 0.001)

    def test_rnd_reseed_valid(self):
        """V1：fresh 時，驗證窗第一次建籃的排列＝以同一種子新建 rng 的第一個排列。"""
        env = L.DryEnv(train=False)
        sd = L.RND_SEED(0, 0)
        ref, lists = env.lists_for(0, 1.2e6, True, 'RND', sd)
        e1 = min(e for e in lists if e > env.TB and lists[e] is not None)
        ref2, held = env.ref_info(0, 1.2e6, True)
        base = env.eligible_sorted(e1, held[e1], 'RND')
        self.assertTrue(np.array_equal(lists[e1], base[np.random.default_rng(sd).permutation(len(base))]))

    def test_train_valid_same_in_window(self):
        """T5：固定輪數下，訓練版與驗證版在訓練窗內的淨值逐位相同。"""
        a = L.DryEnv(train=True).cell('CT12_HALF', 0, 1.2e6)[0]
        bb = L.DryEnv(train=False).cell('CT12_HALF', 0, 1.2e6)[0]
        tb = L.DryEnv(train=True).TB
        self.assertTrue(np.array_equal(a.iloc[:tb + 1].to_numpy(), bb.iloc[:tb + 1].to_numpy()))

    def test_read_k_checks_refuses(self):
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            with self.assertRaises(L.Refuse):
                L.read_k_checks('x', Path(d))


class TestN1(unittest.TestCase):
    """MON R2 N1：股價全程不動、第一次建籃後重建一次；本格 0050 部位金額改變時，重建後指數內權重＝回報權重，損益只等於成本。"""
    def flat(self):
        A = toy(); T, N = A['C'].shape
        A['C'] = np.tile(np.linspace(20, 90, N)[None, :], (T, 1)); A['R'] = np.zeros((T, N))
        A['LIMUP'] = A['C'] * 1.1; A['LIMDN'] = A['C'] * 0.9
        A['E50'] = np.ones(T); A['E50O'] = np.ones(T)
        return A

    def check(self, second):
        A = self.flat(); sched = {10: ('build', 0), 20: ('build', 0)}
        m = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 20: 1e6}, {10: 1e6, 20: second})
        b = m['builds'][1]
        self.assertAlmostEqual(b['index_weight_precost'], b['weight'], places=9)
        self.assertTrue(all(b['filled'].values()))
        lhs = sum(b['want'][j] * b['px'][j] * 1000.0 for j in b['list']) / second
        self.assertAlmostEqual(lhs, b['index_weight_precost'], places=6)
        costs = {}
        for t in m['trades']:
            costs[t['j']] = costs.get(t['j'], 0.0) + t['cost_ntd']
        for sp in m['spells']:
            self.assertAlmostEqual(sp['pnl_ntd'], -costs.get(sp['j'], 0.0), places=4)    # 股價不動：損益只等於成本

    def test_same(self):
        self.check(1e6)

    def test_double(self):
        self.check(2e6)

    def test_quadruple(self):
        self.check(4e6)

    def test_half(self):
        self.check(5e5)


class TestWholeLot(unittest.TestCase):
    """MON R3 P1、P2（未於提交時執行；排在明早）。"""
    def flat(self, N=8, T=60, px=None):
        A = toy(T=T, N=N)
        A['C'] = np.tile((np.linspace(20, 90, N) if px is None else np.asarray(px, float))[None, :], (T, 1)); A['R'] = np.zeros((T, N))
        A['LIMUP'] = A['C'] * 1.1; A['LIMDN'] = A['C'] * 0.9; A['E50'] = np.ones(T); A['E50O'] = np.ones(T)
        return A

    def test_cap_examples(self):
        """一張 5 萬元、每檔目標 2 張：5%＝7.5 萬 → 買 1 張；5%＝1 萬 → 買 0 張。"""
        for amt5, want in ((7.5e4, 1), (1e4, 0)):
            A = self.flat(N=8, px=[50.0] * 8); A['AMT'][10, :] = amt5 / 0.05
            m = L.build_basket_mix(A, {10: ('build', 0)}, lambda e: np.arange(8), {10: 1e6}, {10: 1e6})
            buys = [t for t in m['trades'] if t['side'] == 'buy']
            self.assertTrue(all(t['lots'] == want for t in buys) if want else not buys)

    def test_rebuild_whole_lots(self):
        """名單與目標不變、本格金額 100 萬→130 萬→80 萬：每次重建後持有＝目標張數（整張）；下單張數皆為整數；換算調整 ≤ 0.5 張；股價不動時損益只等於成本。"""
        A = self.flat(); sched = {10: ('build', 0), 20: ('build', 0), 30: ('build', 0)}
        m = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 20: 1e6, 30: 1e6}, {10: 1e6, 20: 1.3e6, 30: 8e5})
        for b in m['builds']:
            self.assertTrue(all(b['lots'].get(j) == b['want'][j] for j in b['list'] if b['want'][j] > 0))
            self.assertAlmostEqual(b['index_weight_precost'], b['weight'], places=9)
        orders = [t for t in m['trades'] if t['side'] in ('buy', 'sell')]
        self.assertTrue(orders and all(float(t['lots']).is_integer() for t in orders))
        self.assertTrue(all(abs(t['lots']) <= 0.5 + 1e-9 for t in m['trades'] if t['side'] in ('adjust_in', 'adjust_out')))
        self.assertTrue(all(0 <= t['lots'] < 1.0 for t in m['trades'] if t['side'] == 'adjust_clear'))
        costs = {}
        for t in m['trades']:
            costs[t['j']] = costs.get(t['j'], 0.0) + t['cost_ntd']
        for sp in m['spells']:
            self.assertAlmostEqual(sp['pnl_ntd'], -costs.get(sp['j'], 0.0), places=4)

    def test_orders_within_cap(self):
        A = self.flat(); A['AMT'][:] = 2e6                       # 5%＝10 萬元
        sched = {10: ('build', 0), 20: ('build', 0), 30: ('exit', 0)}
        m = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 20: 1e6, 30: 1e6}, {10: 1e6, 20: 2e6, 30: 1e6})
        over = [t for t in m['trades'] if t['side'] in ('buy', 'sell') and t['lots'] > int(np.floor(0.05 * A['AMT'][t['t'], t['j']] / (t['price'] * 1000) + 1e-12))]
        self.assertEqual(over, [])
        self.assertTrue(all(float(t['lots']).is_integer() for t in m['trades'] if t['side'] in ('buy', 'sell')))

    def test_k2b_with_limit_down_replaced(self):
        """P2：被換掉的股票重建日跌停賣不掉，仍留在指數內；K2b 不得因此判不過。"""
        import k_checks as KC
        A = self.flat(); A['LIMDN'][20, 0] = A['C'][20, 0]
        sched = {10: ('build', 0), 20: ('build', 0)}
        pick = lambda e: np.arange(8) if e == 10 else np.arange(3, 8)
        m = L.build_basket_mix(A, sched, pick, {10: 1e6, 20: 1e6}, {10: 1e6, 20: 1e6})
        self.assertGreater(m['builds'][1]['n_other_held'], 0)
        env = L.DryEnv(train=True)
        env2 = type('E', (), {})(); env2.A = A
        r = KC.k2b(env2, m)
        self.assertTrue(r['ok'], r)
        self.assertEqual(r['n_nonint_orders'], 0)


class TestCostsAndGates2(unittest.TestCase):
    def test_order_costs_formula(self):
        """成本：買＝金額×滑價＋max(手續費, 20 元)；賣另加 0.3% 證交稅；換算調整不收最低 20 元。"""
        A = toy(); sched = {10: ('build', 0), 30: ('exit', 0)}
        m = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 30: 1e6}, {10: 1e6, 30: 1e6})
        for t in m['trades']:
            if t['side'] not in ('buy', 'sell'):
                continue
            s_ = L.slip_rate(float(A['V60'][t['t'] - 1, t['j']]), t['price'])
            exp = t['ntd'] * s_ + max(L.FEE * t['ntd'], L.MIN_FEE) + (t['ntd'] * L.TAX_STOCK if t['side'] == 'sell' else 0.0)
            self.assertAlmostEqual(t['cost_ntd'], exp, places=6)
        x2 = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 30: 1e6}, {10: 1e6, 30: 1e6}, cm=2.0)
        for t in x2['trades']:                                   # 成本 ×2：每筆成本＝2×一般成本公式（含最低手續費一起乘）
            if t['side'] in ('buy', 'sell'):
                s_ = L.slip_rate(float(A['V60'][t['t'] - 1, t['j']]), t['price'])
                exp = 2 * (t['ntd'] * s_ + max(L.FEE * t['ntd'], L.MIN_FEE) + (t['ntd'] * L.TAX_STOCK if t['side'] == 'sell' else 0.0))
                self.assertAlmostEqual(t['cost_ntd'], exp, places=6)

    def test_rebalance_weight_equals_bought(self):
        A = toy(); sched = {10: ('build', 0), 20: ('build', 0)}
        m = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 20: 1e6}, {10: 1e6, 20: 1.2e6})
        for b in m['builds']:
            self.assertAlmostEqual(b['weight'], b['bought'] / (2 * b['cap_amt']), places=12)
            self.assertAlmostEqual(b['index_weight_precost'], b['weight'], places=6)
            self.assertLessEqual(b['bought'], b['cap_amt'] + 1e-6)

    def test_check_code_refuses_on_mismatch(self):
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            d = Path(d)
            for n in L.CODE_FILES:
                (d / n).write_text('x', encoding='utf-8')
            (d / L.CODE_LOCK).write_text('\n'.join(f'{"0" * 64}  {n}' for n in L.CODE_FILES) + '\n')
            with self.assertRaises(L.Refuse):
                L.check_code(d)

    def test_release_missing_refuses(self):
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            with self.assertRaises(L.Refuse):
                L.require_release('x' * 64, here=Path(d))

    def test_prereg_mismatch_refuses(self):
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            d = Path(d); (d / 'PREREG.txt').write_text('x'); (d / 'PREREG.sha256').write_text('y  PREREG.txt\n')
            with self.assertRaises(L.Refuse):
                L.check_prereg(d)


class TestR4(unittest.TestCase):
    """MON R4：R1 單獨結清收最低 20 元；R2 重建日剩不到半張且目標 0 → 當天賣；R3 重建日無成交、該減碼 → 順延到下一個可成交日。"""
    def flat(self):
        A = toy(); T, N = A['C'].shape
        A['C'] = np.tile(np.linspace(20, 90, N)[None, :], (T, 1)); A['R'] = np.zeros((T, N))
        A['LIMUP'] = A['C'] * 1.1; A['LIMDN'] = A['C'] * 0.9; A['E50'] = np.ones(T); A['E50O'] = np.ones(T)
        return A

    def test_r2_sell_small_remainder_same_day(self):
        A = self.flat(); sched = {10: ('build', 0), 20: ('build', 0)}
        pick = lambda e: np.arange(8) if e == 10 else np.arange(3, 8)          # 第二次名單不含 0～2
        m = L.build_basket_mix(A, sched, pick, {10: 1e6, 20: 1e6}, {10: 1e6, 20: 6e4})   # 本格金額縮到 6%，原持股剩不到半張
        sold20 = {t['j'] for t in m['trades'] if t['t'] == 20 and t['side'] in ('sell', 'adjust_clear')}
        held10 = set(m['builds'][0]['holding_ntd'])
        self.assertTrue({j for j in held10 if j not in range(3, 8)} <= sold20)
        self.assertFalse(any(t['t'] == 21 for t in m['trades']))

    def test_r1_standalone_clear_min_fee(self):
        A = self.flat(); sched = {10: ('build', 0), 20: ('exit', 0)}
        m = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 20: 1e6}, {10: 1e6, 20: 3e4})   # 出場時每檔不到一張
        clr = [t for t in m['trades'] if t['side'] == 'adjust_clear' and t['t'] == 20]
        self.assertTrue(clr)
        for t in clr:
            s_ = L.slip_rate(float(A['V60'][19, t['j']]), t['price'])
            self.assertAlmostEqual(t['cost_ntd'], t['ntd'] * s_ + max(L.FEE * t['ntd'], L.MIN_FEE) + t['ntd'] * L.TAX_STOCK, places=6)

    def test_r3_notrade_reduction_deferred(self):
        A = self.flat(); A['HAS'][20, 0] = False
        sched = {10: ('build', 0), 20: ('build', 0)}
        m = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 20: 2e5}, {10: 1e6, 20: 1e6})   # 每檔目標降到 2 萬 → 第 0 檔應由 5 張減到 1 張
        self.assertFalse(any(t['t'] == 20 and t['j'] == 0 for t in m['trades']))
        self.assertTrue(any(t['t'] == 21 and t['j'] == 0 and t['side'] == 'sell' for t in m['trades']))
        self.assertFalse(any(t['t'] == 21 and t['j'] == 0 and t['side'] == 'buy' for t in m['trades']))


if __name__ == '__main__':
    unittest.main(verbosity=1)
