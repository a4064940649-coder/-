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
        self.assertAlmostEqual(L.slip_rate(6e8, 100.0, 100.0), 0.005 + 0.25 / 100)      # C1：一個跳動 0.5 元÷前收 100 元＝0.5%
        self.assertAlmostEqual(L.slip_rate(6e8, 100.0, 99.0), 0.003 + 0.25 / 100)       # 跳動單位依前收的級距
        self.assertAlmostEqual(L.slip_rate(5e7, 40.0, 40.0), 0.005 + 0.025 / 40)
        self.assertAlmostEqual(L.slip_rate(2e8, 9.0, 10.0), 0.005 + 0.005 / 9)
        C = np.array([[50.0], [np.nan], [0.0]]); self.assertEqual(L.last_close(C, 2, 0), 50.0)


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
        KC = L.own_module('k_checks')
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
        self.assertTrue((out / 'results_train_meta.json').stat().st_size > 0 and (out / 'FROZEN.sha256').read_text().split()[0] == L.sha(out / 'FROZEN.txt'))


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
        KC = L.own_module('k_checks')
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
            s_ = L.slip_rate(float(A['V60'][t['t'] - 1, t['j']]), t['price'], L.last_close(A['C'], t['t'] - 1, t['j']))
            exp = t['ntd'] * s_ + max(L.FEE * t['ntd'], L.MIN_FEE) + (t['ntd'] * L.TAX_STOCK if t['side'] == 'sell' else 0.0)
            self.assertAlmostEqual(t['cost_ntd'], exp, places=6)
        x2 = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 30: 1e6}, {10: 1e6, 30: 1e6}, cm=2.0)
        for t in x2['trades']:                                   # 成本 ×2：每筆成本＝2×一般成本公式（含最低手續費一起乘）
            if t['side'] in ('buy', 'sell'):
                s_ = L.slip_rate(float(A['V60'][t['t'] - 1, t['j']]), t['price'], L.last_close(A['C'], t['t'] - 1, t['j']))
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
            s_ = L.slip_rate(float(A['V60'][19, t['j']]), t['price'], L.last_close(A['C'], t['t'] - 1, t['j']))
            self.assertAlmostEqual(t['cost_ntd'], t['ntd'] * s_ + max(L.FEE * t['ntd'], L.MIN_FEE) + t['ntd'] * L.TAX_STOCK, places=6)

    def test_r3_notrade_reduction_deferred(self):
        A = self.flat(); A['HAS'][20, 0] = False
        sched = {10: ('build', 0), 20: ('build', 0)}
        m = L.build_basket_mix(A, sched, lambda e: np.arange(8), {10: 1e6, 20: 2e5}, {10: 1e6, 20: 1e6})   # 每檔目標降到 2 萬 → 第 0 檔應由 5 張減到 1 張
        self.assertFalse(any(t['t'] == 20 and t['j'] == 0 for t in m['trades']))
        self.assertTrue(any(t['t'] == 21 and t['j'] == 0 and t['side'] == 'sell' for t in m['trades']))
        self.assertFalse(any(t['t'] == 21 and t['j'] == 0 and t['side'] == 'buy' for t in m['trades']))


class TestD465(unittest.TestCase):
    """D-465～D-467 與 PREREG_ADDENDUM_1.txt。全部合成資料。"""

    def bad_env(self, train, bad, gap=2e-4, lots=False):
        """指定的呼叫回報 gap，其餘照合成環境。bad(cell, s, cap, kw) → bool。lots：沒有格過關時是否仍走張數不動。"""
        env = L.DryEnv(train=train); env.force_lots = lots; orig = L.iter_gap; cell0 = env.cell

        def cell(c, s, cap, **kw):
            L.iter_gap = (lambda *a: gap) if bad(c, s, cap, kw) else orig
            try:
                return cell0(c, s, cap, **kw)
            finally:
                L.iter_gap = orig
        env.cell = cell
        return env

    def test_check_gap(self):
        L.check_gap(1e-4, False); L.check_gap(1.01e-4, True)
        for g, r in ((1.01e-4, False), (float('nan'), False), (float('nan'), True), (float('inf'), True)):
            with self.assertRaises(L.Refuse):
                L.check_gap(g, r)

    def test_d1_both_gaps(self):
        nan = float('nan')
        self.assertAlmostEqual(L.iter_gap({1: 101.0, 2: 50.0, 9: 1.0}, {1: 100.0, 2: 50.0, 9: 9.0}, [1, 2, 9], 5), 0.01)
        for new, old in (({1: 101.0, 2: nan}, {1: 100.0, 2: 50.0}), ({1: 101.0, 2: 50.0}, {1: 100.0, 2: nan})):
            self.assertTrue(np.isnan(L.iter_gap(new, old, [1, 2], 5)))
        ix = pd.bdate_range('2020-01-01', periods=4); s = lambda *v: pd.Series(v, index=ix, dtype=float)
        g = lambda a, b, amt=100.0: L.round_gap({1: amt}, {1: 100.0}, [1], 5, a, b, ix[2])
        self.assertAlmostEqual(g(s(1, 1.03, 1, 1), s(1, 1, 1, 1)), 0.03)           # 建籃日金額沒差、平日淨值有差
        self.assertAlmostEqual(g(s(1, 1, 1, 9), s(1, 1, 1, 1)), 0.0)               # 訓練窗結束後不看
        self.assertAlmostEqual(g(s(1, 1.03, 1, 1), s(1, 1, 1, 1), 105.0), 0.05); self.assertEqual(g(s(1, 2, 1, 1), None), 0.0)
        self.assertTrue(np.isnan(g(s(1, nan, 1, 1), s(1, 1, 1, 1))))

    def test_both_env_use_same_rule(self):
        import inspect
        for K_ in (L.RealEnv, L.DryEnv):
            src = inspect.getsource(K_.cell)
            for x in ('check_gap(conv[-1], rnd_seed is not None)', 'units=units, lots=lots, ev=ev)', "ev = mix['bits_n'] > 0 if it == 1 else ev", 'units, ev = self.e0_units(s, cap, fresh), None', "units = park_units(", 'check_cover(mix, self.t_end)',
                      'round_gap(new, cell_amt, builds, self.t_end, nav, prev, self.idx[self.t_end]); prev = nav'):
                self.assertIn(x, src)

    def test_d2_d8_limits(self):
        f = L.RndFlags(800)
        for i in range(8):
            f.add('甲', f'p{i // 2}', i, 1.0)                                       # 8 組、每條路徑 2 組：不停
        f.add('乙', 'p0', 0, 1.0)                                                   # 另一種情境各自算
        self.assertEqual(f.summary()['by_scenario'], {'甲': 8, '乙': 1}); self.assertEqual(f.summary()['by_scenario_path']['甲|p0'], 2)
        with self.assertRaises(L.Refuse):
            f.add('甲', 'p9', 9, 1.0)
        f = L.RndFlags(800); f.add('甲', 'p0', 0, 1.0); f.add('甲', 'p0', 1, 1.0); f.add('乙', 'p0', 2, 1.0)
        with self.assertRaises(L.Refuse) as c:
            f.add('甲', 'p0', 3, 1.0)
        self.assertIn('甲|p0|3', str(c.exception))

    def test_d3_both(self):
        self.assertEqual([L.both(a, b) for a, b in ((True, True), (True, False), (False, True))], [True, False, False])
        self.assertEqual(L.both(dict(V1=True, V2=True), dict(V1=True, V2=False)), dict(V1=True, V2=False))

    def test_rnd_median_keeps_all(self):
        g = [dict(cagr=x, dd=-x, sharpe=2 * x, seg={'a': x + 1}) for x in (1.0, 2.0, 9.0)]
        self.assertEqual(L.rnd_median(g), dict(cagr=2.0, dd=-2.0, sharpe=4.0, seg={'a': 3.0}))
        with self.assertRaises(L.Refuse):
            L.rnd_median([])

    def scale(self, values, gaps, rnd):
        """fn 依序回傳指定的 TB 淨值比例與迭代差距。"""
        V = L.own_module('validate')
        sc = V.Scale(800); tb = pd.Timestamp('2020-01-02'); it = iter(zip(values, gaps))

        def fn(c):
            v, g = next(it)
            return (pd.Series([100.0 * v], index=[tb]), None, None, None, [g])
        sc('x', fn, 100.0, tb, rnd=rnd)
        return sc

    def test_d4_rescale_any_group_stops(self):
        R_ = ('一般', 'p', 0)
        for r in (None, R_):
            for v in (1.06, 0.94, float('nan')):
                with self.assertRaises(L.Refuse):
                    self.scale([v] * 6, [0] * 6, r)
            self.assertEqual(self.scale([1.04] * 6, [0] * 6, r).summary()['over_1pct'], ['x'])

    def test_scale_gap_any_attempt(self):
        s = self.scale([1.03, 1.0], [2e-4, 0.0], ('一般', 'p', 0))
        self.assertEqual(s.gap.items[('一般', 'p', 0)], dict(max_gap=2e-4, adopted_gap=0.0))
        self.assertFalse(self.scale([1.0], [1e-4], ('一般', 'p', 0)).gap.items)

    # ---- A3
    def flat(self, N=8, T=40, px=20.0):
        A = toy(T=T, N=N); A['C'][:] = px; A['R'][:] = 0.0; A['AOR'][:] = 1.0; A['LIMUP'] = A['C'] * 1.1; A['LIMDN'] = A['C'] * 0.9
        return A

    def test_a3_min_left(self):
        f = L._min_left
        self.assertEqual(f(1e5, False, 20.0, 18.0, 1e9, False), 1e5); self.assertEqual(f(1e5, True, 18.0, 18.0, 1e9, False), 1e5); self.assertEqual(f(1e5, True, 18.0, 18.0, 1e9, True), 1.08e5)   # 名單內可補零頭到 6 張
        self.assertEqual(f(1e5, True, 20.0, 18.0, 1e9, False), 0.0)
        self.assertAlmostEqual(f(1e5, True, 20.0, 18.0, 8e5, False), 6e4)          # 5 張、當天只能賣 2 張 → 剩 3 張
        self.assertAlmostEqual(f(1e5, True, 20.0, 18.0, float('nan'), False), 1e5)

    def two(self, A, cell2, pick2):
        sched = {10: ('build', 0), 20: ('build', 0)}
        m = L.build_basket_mix(A, sched, lambda e: np.arange(8) if e == 10 else pick2, {10: 1e6, 20: 1e6}, {10: 1e6, 20: cell2})
        return m, m['builds'][1]

    def test_a3_stuck_outside_list(self):
        """第 0～2 檔不在新名單又跌停：剩約 30 萬，新名單只能再買約 20 萬（上限 50 萬）。"""
        KC = L.own_module('k_checks')
        A = self.flat(); A['LIMDN'][20, :3] = 20.0; pick = np.array([3, 4, 5, 6, 7])
        m, b = self.two(A, 1e6, pick)
        self.assertAlmostEqual(b['stuck_ntd'], b['other_held_ntd'], delta=1.0)
        tot = sum(b['holding_ntd'].values()) + b['other_held_ntd']
        self.assertGreater(b['other_held_ntd'], 2.5e5); self.assertLessEqual(tot, 5e5 + 1e-6); self.assertGreater(tot, 5e5 - 2e4 - 1500)
        b2 = self.two(self.flat(), 1e6, pick)[1]
        self.assertEqual(b2['stuck_ntd'], 0.0); self.assertGreater(sum(b2['holding_ntd'].values()), 4.9e5)
        env = type('E', (), {})(); env.A = A; self.assertTrue(KC.k2b(env, m)['cap_ok'])

    def test_a3_stuck_inside_list_and_over_cap(self):
        """名單不變、本格縮到 40 萬（上限 20 萬），第 0 檔跌停：先減其他檔；全部跌停時不買不賣。"""
        KC = L.own_module('k_checks')
        A = self.flat(); A['LIMDN'][20, 0] = 20.0
        m, b = self.two(A, 4e5, np.arange(8)); h = b['holding_ntd']
        self.assertAlmostEqual(b['stuck_ntd'], h[0], delta=1.0); self.assertLessEqual(sum(h.values()), 2e5 + 1e-6)
        self.assertFalse(any(t['t'] == 20 and t['side'] == 'buy' for t in m['trades']))
        A = self.flat(); A['LIMDN'][20, :5] = 20.0; m, b = self.two(A, 1e5, np.arange(8))
        self.assertGreater(b['stuck_ntd'], 0); self.assertFalse(any(t['t'] == 20 and t['side'] in ('buy', 'sell') for t in m['trades']))
        env = type('E', (), {})(); env.A = A; self.assertTrue(KC.k2b(env, m)['cap_ok'])

    def test_a3_k2b_catches_overbuy(self):
        KC = L.own_module('k_checks')
        A = self.flat(); m, b = self.two(A, 1e6, np.arange(8)); b['cap_amt'] *= 0.9
        env = type('E', (), {})(); env.A = A; self.assertFalse(KC.k2b(env, m)['cap_ok'])

    # ---- B1、B3、另列的次數
    def test_b1_sell_when_not_enough(self):
        A = self.flat(); m = L.build_basket_mix(A, {10: ('build', 0), 20: ('build', 0)}, lambda e: np.arange(8) if e == 10 else None, {10: 1e6, 20: 1e6}, {10: 1e6, 20: 1e6})
        self.assertTrue(m['builds'][1]['skipped']); self.assertEqual({t['j'] for t in m['trades'] if t['t'] == 20 and t['side'] == 'sell'}, set(range(5)))
        self.assertFalse(any(t['t'] > 20 for t in m['trades']))

    def test_b3_ban_held(self):
        A = self.flat(); sched = {10: ('build', 0), 30: ('build', 0), 35: ('build', 0)}; A['IDX'] = [f'2020-{1 + (i >= 25) + (i >= 33):02d}-01' for i in range(40)]
        m = L.build_basket_mix(A, sched, lambda e: np.arange(8), {e: 1e6 for e in sched}, {e: 1e6 for e in sched}, ban={(0, '2020-02')})
        self.assertEqual(m['builds'][1]['ban_held'], [0]); self.assertEqual(m['builds'][1]['list'], [1, 2, 3, 4, 5])
        self.assertTrue(any(t['t'] == 30 and t['j'] == 0 and t['side'] == 'sell' for t in m['trades']))
        self.assertEqual(L.ban_report(m['builds'], 0), dict(n_sold_by_ban=1, n_rebought_next=1)); self.assertEqual(L.ban_report(m['builds'], 30)['n_sold_by_ban'], 0)

    def test_side_report(self):
        ix = pd.bdate_range('2020-01-01', periods=5)
        mix = dict(bits_n=np.array([5, 0, 0, 5, 4]), bits_ntd=np.array([9e9, 0, 0, 1e5, 5e4]), bits_fee=np.array([1, 0, 0, 60, 70.0]),
                   trades=[dict(j=7, t=2, side='buy', ntd=1e4)], builds=[dict(t=2, skipped=False, list=[7, 8])])
        r = L.side_report(pd.DataFrame(dict(j=[7], ent_t=[2], exit_t=[4])), mix, ix, ix[0], ix[4])
        self.assertEqual((r['bits_days'], r['bits_trades'], r['bits_ntd'], r['bits_min_fee_topup_ntd'], r['bits_share_of_orders']), (2, 9, 1.5e5, 130.0, 15.0))
        self.assertEqual((r['n_list_overlap_satellite'], r['n_same_day_same_stock']), (1, 1))

    def test_c5_leg50(self):
        """建籃、出場、下市收回時 0050 那一腿：滑價 0.1%、手續費最低 20 元、賣出稅 0.1%；成本 ×2 加倍。"""
        self.assertAlmostEqual(L.leg50_cost(1e6, True), 2000 + 399.0); self.assertAlmostEqual(L.leg50_cost(1e4, False), 10 + 20.0)
        for cm in (1.0, 2.0):
            A = self.flat(); A['E50'][:] = 1.0; A['E50O'][:] = 1.0; A['last_listed'][0] = 14; s = {10: ('build', 0), 30: ('exit', 0)}; amt = {10: 1e6, 30: 1e6}
            m = L.build_basket_mix(A, s, lambda e: np.arange(8), amt, amt, cm=cm); S = 1e6
            for t in (10, 15, 30):
                tr = [x for x in m['trades'] if x['t'] == t]; S = m['builds'][0]['S'] if t < 30 else amt[30] / m['E50'][29]
                net = sum((1 if x['side'] == 'buy' else -1) * x['ntd'] + (x['cost_ntd'] if x['side'] == 'delist' else 0) for x in tr)
                self.assertAlmostEqual((m['E50'][t - 1] - m['E50'][t]) * S, sum(x['cost_ntd'] for x in tr) + cm * L.leg50_cost(abs(net), net > 0), places=4)

    def test_a11_event_days_fixed_after_round2(self):
        """哪幾天算有進出：第 3 輪起沿用第 2 輪；剛好在門檻上的那天不會讓迭代翻來翻去。"""
        A = self.flat(); A['E50'][:] = 1.0; A['E50O'][:] = 1.0; s = {10: ('build', 0), 30: ('exit', 0)}; amt = {10: 1e6, 30: 1e6}; U = np.full(40, 1e6); U[15] += 5e3
        go = lambda ev: L.build_basket_mix(A, s, lambda e: np.arange(8), amt, amt, units=U, ev=ev)['bits_n']
        e = np.zeros(40, bool); self.assertEqual(go(e).sum(), 0); e[16] = True; self.assertEqual(list(np.flatnonzero(go(e))), [16]); self.assertEqual(list(np.flatnonzero(go(None))), [15, 16])
        seen = []; old = L.build_basket_mix

        def spy(*a, **k):
            m = old(*a, **k); seen.append((k['ev'], m['bits_n'] > 0)); return m
        try:
            L.build_basket_mix = spy; L.DryEnv(train=False).cell('CT12_HALF', 1, 1.2e6, fresh=True, cost='strict_x2')
        finally:
            L.build_basket_mix = old
        self.assertEqual([x[0] is None for x in seen], [True, True, False, False]); self.assertTrue((seen[2][0] == seen[1][1]).all() and (seen[3][0] == seen[1][1]).all())

    # ---- A10、A11
    def test_a10_delist_full_cost(self):
        A = self.flat(); A['last_listed'][0] = 15; A['E50'][:] = 1.0; A['E50O'][:] = 1.0; s = {10: ('build', 0), 30: ('exit', 0)}; amt = {10: 1e6, 30: 1e6}
        small = {10: 2.2e5, 30: 2.2e5}                        # 每檔 1 張、2 萬元：手續費不到 20 元，以 20 元計
        for cm, amt in ((1.0, amt), (2.0, amt), (1.0, small), (2.0, small)):
            m = L.build_basket_mix(A, s, lambda e: np.arange(8), amt, amt, cm=cm); d = [t for t in m['trades'] if t['side'] == 'delist'][0]
            self.assertEqual(L.FEE * d['ntd'] < 20.0, amt is small)
            self.assertAlmostEqual(d['cost_ntd'], cm * (d['ntd'] * (L.slip_rate(2e8, 20.0, 20.0) + L.TAX_STOCK) + max(L.FEE * d['ntd'], 20.0)), places=6)
        z = [t for t in L.build_basket_mix(A, s, lambda e: np.arange(8), amt, amt, delist_zero=True)['trades'] if t['side'] == 'delist'][0]; self.assertEqual(z['cost_ntd'], 0.0)

    def test_a11_min_fee_on_bits(self):
        """等比例動：某天衛星拿走 10%。每檔零碎進出 1 萬元、手續費約 4 元 → 每檔補收約 16 元（成本 ×2 加倍）；沒有真的進出的現金差不算。"""
        A = self.flat(); A['E50'][:] = 1.0; A['E50O'][:] = 1.0; s = {10: ('build', 0), 30: ('exit', 0)}; amt = {10: 1e6, 30: 9e5}
        U = np.full(40, 1e6); U[15:] = 9e5; go = lambda **k: L.build_basket_mix(A, s, lambda e: np.arange(8), amt, amt, **k)
        m0 = go(); self.assertEqual(m0['bits_n'].sum(), 0)
        for cm in (1.0, 2.0):
            m0, m = go(cm=cm), go(cm=cm, units=U)
            self.assertEqual((m['bits_n'][15], (m['bits_n'] > 0).sum()), (5, 1)); self.assertAlmostEqual(m['bits_ntd'][15], 5e4, delta=200)
            self.assertAlmostEqual(m['bits_fee'][15], cm * (100 - L.FEE * m['bits_ntd'][15]), places=6)
            self.assertAlmostEqual((m0['E50'][15] - m['E50'][15]) * 9e5, m['bits_fee'][15], places=6)
        U2 = np.full(40, 1e6); U2[15] += 150.0; self.assertEqual(go(units=U2)['bits_n'].sum(), 0)
        big = np.full(40, 1e6); big[15:] = 4e5; b = go(units=big); self.assertEqual((b['bits_n'][15], b['bits_fee'][15]), (5, 0.0))      # 每檔 6 萬元，手續費已超過 20 元
        self.assertEqual(go(units=U, lots=True)['bits_n'].sum(), 0)
        A['E50'][15:] = 1.05; A['E50O'][15:] = 1.05; U3 = np.full(40, 1e6); U3[15:] = 1e6 - 400            # 指數漲 5% 時，剩餘現金造成的差最多 1,000 元
        self.assertEqual(go(units=U3)['bits_n'].sum(), 0)

    # ---- A7：張數不動
    def test_park_units(self):
        np.testing.assert_allclose(L.park_units([np.nan, 100, 220], [1, 1, 1.1]), [np.nan, 100, 200])

    def test_a12_sell_to_cover(self):
        A = self.flat(); hold = {j: 1e5 for j in range(5)}; rate = lambda j, o: 0.005; f = lambda need, cm=1.0, h=hold: L.sell_to_cover(A, 15, h, need, rate, cm)
        s, net, ok = f(1.0); self.assertEqual((ok, {j: x[0] for j, x in s.items()}), (True, {4: 1.0}))                 # 代號最大的先賣
        s, net, ok = f(1.2e5); self.assertTrue(ok); self.assertEqual({j: x[0] for j, x in s.items()}, {4: 2.0, 3: 2.0, 2: 1.0, 1: 1.0, 0: 1.0})
        self.assertGreaterEqual(net, 1.2e5); self.assertAlmostEqual(s[4][2], 4e4 * (0.005 + 0.003) + 20.0)              # 每檔手續費最低 20 元
        self.assertAlmostEqual(f(1.0, 2.0)[0][4][2], 2 * (2e4 * 0.008 + 20.0))
        self.assertFalse(f(5e5)[2]); self.assertAlmostEqual(sum(x[1] for x in f(5e5)[0].values()), 5e5)                   # 賣光仍不足
        s = f(9.9e4, h={0: 1.05e5})[0]; self.assertAlmostEqual(s[0][0], 5.0); s = f(1.02e5, h={0: 1.05e5})[0]; self.assertAlmostEqual(s[0][0], 5.25)   # 最後賣零頭
        A['LIMDN'][15, 4] = 20.0; A['HAS'][15, 3] = False; A['AMT'][15, 2] = 2 * 2e4 / 0.05                               # 跌停、停牌、5% 上限 2 張
        s, net, ok = f(2.2e5); self.assertTrue(ok); self.assertEqual({j: x[0] for j, x in s.items()}, {2: 2.0, 1: 5.0, 0: 5.0}); self.assertFalse(f(2.5e5)[2])

    def ledger_replay(self, A, m, F, cell0, t1):
        """獨立帳：用元記帳，籃子只在交易時變動、進出只動 0050。回傳 (每日 0050 部位合計, 每日籃子市值)。"""
        E, EO = A['E50'], A['E50O']; T = len(E); e50 = cell0; hold = {}; by = {}
        for x in m['trades']:
            by.setdefault(x['t'], []).append(x)
        P = np.full(T, np.nan); H_ = np.zeros(T); P[t1 - 1] = cell0
        for t in range(t1, T):
            a = e50 * EO[t] / E[t - 1]; ho = {j: v * A['AOR'][t, j] for j, v in hold.items()}
            flow = (F[t] - 1.0) * (a + sum(ho.values())); a += flow
            cost = 0.0
            for x in by.get(t, []):
                if x['side'] == 'flow_sell':
                    ho[x['j']] -= x['ntd']; a += x['ntd'] - x['cost_ntd']
            hold = {j: v * (1 + A['R'][t, j]) / A['AOR'][t, j] for j, v in ho.items()}; a = a * E[t] / EO[t]
            x50 = 0.0
            for x in by.get(t, []):
                if x['side'] in ('buy', 'adjust_in'):
                    hold[x['j']] = hold.get(x['j'], 0.0) + x['ntd']; x50 -= x['ntd']; cost += x['cost_ntd']
                elif x['side'] in ('sell', 'adjust_out', 'adjust_clear'):
                    hold[x['j']] -= x['ntd']; x50 += x['ntd']; cost += x['cost_ntd']
            a += x50
            if abs(x50) > 0:
                cost += L.leg50_cost(abs(x50), x50 < 0)
            e50 = a - cost; P[t] = e50 + sum(hold.values()); H_[t] = sum(hold.values())
        return P, H_

    def test_lots_fixed_matches_ntd_ledger(self):
        """張數不動：與獨立的元帳逐日一致；張數在兩次建籃之間不變；進出只計 0050 成本。"""
        A = toy(T=60, N=12); A['LIMUP'] = A['C'] * 9; A['LIMDN'] = A['C'] * 0.1; A['last_listed'][:] = 59; A['HAS'][:] = True
        rng = np.random.default_rng(3); F = np.ones(60); F[11:50] = np.where(rng.random(39) < 0.4, rng.uniform(0.8, 1.25, 39), 1.0); F[25] = 0.2
        sched = {10: ('build', 0), 30: ('build', 0), 45: ('exit', 0)}; cell = {10: 1e6}
        for _ in range(60):                                                       # 讓 cell_amt 與元帳一致（正式程式由迭代達成）
            m = L.build_basket_mix(A, sched, lambda e: np.arange(12), {e: 1e6 for e in sched}, {e: cell.get(e, 1e6) for e in sched}, units=np.cumprod(F), lots=True)
            P, H_ = self.ledger_replay(A, m, F, 1e6 / (A['E50'][10] / A['E50'][9]), 10); cell = {e: P[e] + self.cost_on(A, m, e) for e in sched}
        idx_path = P[10] * np.cumprod(np.r_[1.0, F[11:]]) * m['E50'][10:] / m['E50'][10]
        np.testing.assert_allclose(idx_path, P[10:], rtol=1e-9)
        self.assertTrue((m['f_open'] == 1).all() and (m['sb_open'] == 0).all()); fs = [t for t in m['trades'] if t['side'] == 'flow_sell']; self.assertTrue(fs); self.assertEqual(m['short_fail'], [])
        self.assertTrue(all(H_[t] <= P[t] + 1e-6 for t in range(10, 60)))              # 0050 部位從不為負
        orders = [t for t in m['trades'] if t['side'] in ('buy', 'sell')]
        self.assertTrue(all(float(t['lots']).is_integer() for t in orders)); self.assertEqual({t['t'] for t in m['trades'] if t['side'] != 'flow_sell'}, {10, 30, 45})

    def cost_on(self, A, m, e):
        """當日收盤交易的成本（程式的 S 用扣成本前的指數值，元帳的 P 是扣成本後）。"""
        tr = [t for t in m['trades'] if t['t'] == e and t['side'] != 'flow_sell']
        x50 = sum((-1 if t['side'] in ('buy', 'adjust_in') else 1) * t['ntd'] for t in tr)
        return sum(t['cost_ntd'] for t in tr) + (L.leg50_cost(abs(x50), x50 < 0) if x50 else 0.0)

    def test_lots_units_constant_and_shortfall(self):
        """股價不動、0050 不動：進出後籃子元不變；抽走 80% 時 0050 不夠，賣整張補足，之後到出場都不買回；補不足即停。"""
        A = self.flat(); A['E50'][:] = 100.0; A['E50O'][:] = 100.0; s = {10: ('build', 0), 30: ('exit', 0)}; amt = {10: 1e6, 30: 1e6}
        go = lambda F, c: L.build_basket_mix(A, s, lambda e: np.arange(8), amt, {10: 1e6, 30: c}, units=np.cumprod(F), lots=True)
        F = np.ones(40); F[15] = 0.7; m = go(F, 7e5); b = m['builds'][0]
        sold = sum(t['ntd'] for t in m['trades'] if t['t'] == 30 and t['side'] in ('sell', 'adjust_clear'))
        self.assertAlmostEqual(sold, b['bought'], delta=0.005 * b['bought'])       # 出場張數＝建籃張數（差額只來自 cell_amt 未扣成本）
        self.assertAlmostEqual(m['E50'][15], m['E50'][14], places=9); self.assertFalse([t for t in m['trades'] if t['side'] == 'flow_sell'])
        F[15] = 0.2; F[20] = 2.0; m = go(F, 4e5); fs = {t['j']: t for t in m['trades'] if t['side'] == 'flow_sell'}
        self.assertEqual({t['t'] for t in fs.values()}, {15}); self.assertEqual({j: t['lots'] for j, t in fs.items()}, {4: 4.0, 3: 3.0, 2: 3.0, 1: 3.0, 0: 3.0})
        for t in fs.values():
            self.assertAlmostEqual(t['cost_ntd'], t['ntd'] * (L.slip_rate(2e8, 20.0, 20.0) + L.TAX_STOCK) + max(L.FEE * t['ntd'], 20.0), places=6)
        self.assertFalse(any(15 < t['t'] < 30 for t in m['trades'])); self.assertLess(m['E50'][15], m['E50'][14]); L.check_cover(m, 39)
        left = sum(t['lots'] for t in m['trades'] if t['t'] == 30 and t['side'] == 'sell'); self.assertAlmostEqual(left, 25 - 16, delta=1)
        ix = pd.bdate_range('2020-01-01', periods=40); C = L.CoverLog(ix, ix[0], ix[-1]); C.add('x', m); C.add('x', go(np.ones(40), 1e6))
        self.assertEqual((C.d['x']['n_runs'], C.d['x']['n_runs_with'], C.d['x']['n_events']), (2, 1, 1)); self.assertAlmostEqual(C.d['x']['ntd'], sum(t['ntd'] for t in fs.values()))
        A['LIMDN'][15, :] = 20.0; m = go(F, 4e5); self.assertEqual(m['short_fail'], [15]); L.check_cover(m, 14)
        with self.assertRaises(L.Refuse):
            L.check_cover(m, 15)

    def test_a12_shares_daily_volume_cap(self):
        """同一天開盤補錢賣掉的張數，要從收盤的 5% 上限扣掉。"""
        A = self.flat(); A['E50'][:] = 100.0; A['E50O'][:] = 100.0; A['AMT'][15, :] = 4 * 2e4 / 0.05                    # 每檔當天最多 4 張
        s = {10: ('build', 0), 15: ('exit', 0)}; F = np.ones(40); F[15] = 0.2
        m = L.build_basket_mix(A, s, lambda e: np.arange(8), {10: 1e6, 15: 1e6}, {10: 1e6, 15: 2e5}, units=np.cumprod(F), lots=True)
        for j in range(5):
            self.assertLessEqual(sum(t['lots'] for t in m['trades'] if t['t'] == 15 and t['j'] == j), 4 + 1e-9)
        self.assertTrue(any(t['t'] == 16 for t in m['trades']))
        # A15：第 4 檔開盤被迫賣 4 張、收盤重建只選它又要買回 4 張；當天上限 5 張 → 只能再買 1 張，之後不補
        for lim, up, want in ((5, 1.0, 1), (100, 1.0, 4), (4, 1.2, 0)):              # 最後一種：收盤價漲 20%，5% 上限換算成 3 張，扣完不到 0 張
            A = self.flat(); A['E50'][:] = 100.0; A['E50O'][:] = 100.0; A['AMT'][15, 4] = (lim + 0.01) * 2e4 / 0.05
            A['C'][15:, 4] = 20.0 * up; A['R'][15, 4] = up - 1; A['LIMUP'][15:, 4] = 30.0
            s = {10: ('build', 0), 15: ('build', 0), 30: ('exit', 0)}; ref = {10: 1e6, 15: 2e6, 30: 1e6}
            m = L.build_basket_mix(A, s, lambda e: np.arange(8) if e == 10 else np.array([4]), ref, {10: 1e6, 15: 2.05e5, 30: 2.05e5}, units=np.cumprod(F), lots=True)
            q = lambda side: sum(t['lots'] for t in m['trades'] if t['t'] == 15 and t['j'] == 4 and t['side'] == side)
            self.assertEqual(q('flow_sell'), 4.0); self.assertEqual(q('buy'), want); self.assertFalse(any(15 < t['t'] < 30 for t in m['trades']))
            self.assertAlmostEqual(m['builds'][1]['holding_ntd'][4], (1 + want) * 2e4 * up, delta=700)

    def test_a12_suspended_with_missing_prices(self):
        """停牌日開盤、收盤、漲跌停價與成交值都缺值（正式面板就是這樣）：由其他檔補足，停牌的不動；全部停牌才算補不足。"""
        def blank(A, js):
            A['O'] = A['C'].copy(); A['HAS'][15, js] = False
            for f in ('O', 'C', 'LIMUP', 'LIMDN', 'AMT'):
                A[f][15, js] = np.nan
            return A
        rate = lambda j, o: 0.005
        s, net, ok = L.sell_to_cover(blank(self.flat(), [1]), 15, {0: 1e5, 1: 1e5}, 1e4, rate, 1.0)
        self.assertTrue(ok); self.assertEqual({j: x[0] for j, x in s.items()}, {0: 1.0}); self.assertAlmostEqual(net, 2e4 - 2e4 * 0.008 - L.MIN_FEE)
        s, net, ok = L.sell_to_cover(blank(self.flat(), [0, 1]), 15, {0: 1e5, 1: 1e5}, 1e4, rate, 1.0); self.assertEqual((s, net, ok), ({}, 0, False))
        F = np.ones(40); F[15] = 0.35; sch = {10: ('build', 0), 30: ('exit', 0)}
        for js, fail in (([4], []), (list(range(8)), [15])):
            A = blank(self.flat(), js); A['E50'][:] = 100.0; A['E50O'][:] = 100.0
            m = L.build_basket_mix(A, sch, lambda e: np.arange(8), {10: 1e6, 30: 1e6}, {10: 1e6, 30: 3.5e5}, units=np.cumprod(F), lots=True)
            fs = [t for t in m['trades'] if t['side'] == 'flow_sell']; self.assertEqual(m['short_fail'], fail); self.assertEqual(bool(fs), not fail)
            self.assertFalse({t['j'] for t in fs} & set(js))
            if not fail:
                self.assertTrue(np.isfinite(m['E50'][9:]).all() and np.isfinite(m['E50O'][9:]).all())
                self.assertAlmostEqual(sum(t['lots'] for t in m['trades'] if t['j'] == 4 and t['t'] == 30), 5, delta=0.1)          # 停牌那檔的張數沒動

    def test_a15_cap_is_amount_when_close_below_open(self):
        """開盤高、收盤低：同一天開盤與收盤的成交金額合計 ≤ 當日成交值 5%，而且額度有用到剩不足一張；賣不掉的金額照同一上限算。"""
        F = np.ones(40); F[15] = 0.2; saw = 0
        for lim in np.arange(3.0, 7.0, 0.13):
            for act in ('exit', 'build'):
                A = self.flat(); A['E50'][:] = 100.0; A['E50O'][:] = 100.0; A['AMT'][15, 1:] = lim * 2e4 / 0.05
                A['AOR'][15, :] = 1.08; A['C'][15:, :] = 18.4; A['R'][15, :] = -0.08; A['LIMDN'][15:, :] = 10.0
                m = L.build_basket_mix(A, {10: ('build', 0), 15: (act, 0), 30: ('exit', 0)}, lambda e: np.arange(8) if e == 10 else np.array([0]), {10: 1e6, 15: 1e5, 30: 1e5},
                                       {10: 1e6, 15: 2e5, 30: 2e5}, units=np.cumprod(F), lots=True)
                stuck = 0.0
                for j in range(1, 5):
                    d = [t for t in m['trades'] if t['t'] == 15 and t['j'] == j]; tot = sum(t['ntd'] for t in d if t['side'] in ('flow_sell', 'sell'))
                    late = sum(t['lots'] for t in m['trades'] if t['t'] == 16 and t['j'] == j); op = sum(t['lots'] for t in d if t['side'] == 'flow_sell')
                    self.assertLessEqual(tot, 0.05 * A['AMT'][15, j] + 1e-3); stuck += late * 18400
                    if late >= 1:
                        self.assertGreater(tot + 18400, 0.05 * A['AMT'][15, j] - 1e-3); saw += int(op > 0 and op * 21600 + (int(lim * 2e4 / 18400) - op) * 18400 > lim * 2e4)
                if act == 'build':
                    self.assertAlmostEqual(m['builds'][1]['stuck_ntd'], stuck, delta=1.0)
        self.assertGreater(saw, 0)                                                   # 確實有「用張數算會超過」的情形

    def test_cover_log_window(self):
        """賣籃子補錢的紀錄：預設只算判定窗，全期連續主跑改從模擬起點算。"""
        ix = pd.bdate_range('2020-01-01', periods=40); C = L.CoverLog(ix, ix[20], ix[30]); m = dict(trades=[dict(t=t, side='flow_sell', ntd=10.0) for t in (5, 5, 25, 35)])
        C.add('窗', m); C.add('全期', m, a=ix[0]); C.add('窗', dict(trades=[])); z = lambda k: tuple(C.d[k].values())
        self.assertEqual((z('窗'), z('全期')), ((2, 1, 1, 10.0), (1, 1, 2, 30.0)))

    def test_lots_basket_equals_0050(self):
        """籃子≡0050、成本 0：不論每天進出多少，指數都等於 0050。"""
        A = toy(T=60, N=8); E = A['E50']; A['last_listed'][:] = 59
        A['R'] = np.tile(np.r_[0.0, E[1:] / E[:-1] - 1][:, None], (1, 8)); A['AOR'] = np.tile(np.r_[1.0, A['E50O'][1:] / E[:-1]][:, None], (1, 8))
        F = np.random.default_rng(1).uniform(0.8, 1.3, 60); s = {10: ('build', 0), 30: ('build', 0), 45: ('exit', 0)}; amt = {e: 1e6 for e in s}
        m = L.build_basket_mix(A, s, lambda e: np.arange(8), amt, amt, cm=0.0, units=np.cumprod(F), lots=True)
        self.assertFalse(m['identity']); np.testing.assert_allclose(m['E50'], E, rtol=1e-10); np.testing.assert_allclose(m['E50O'], A['E50O'], rtol=1e-10)

    def test_lots_off_by_default_and_cell(self):
        """不開開關時輸出與加開關前相同；開了之後名單相同、結果不同、會收斂。"""
        env = L.DryEnv(train=False); a = env.cell('CT12_HALF', 0, 1.2e6); b = env.cell('CT12_HALF', 0, 1.2e6, lots=False); c = env.cell('CT12_HALF', 0, 1.2e6, lots=True)
        self.assertTrue(a[0].equals(b[0])); self.assertFalse(a[0].equals(c[0])); self.assertLess(c[4][-1], L.GAP_STOP)
        self.assertEqual([x.get('list') for x in a[3]['builds']], [x.get('list') for x in c[3]['builds']]); self.assertTrue((c[3]['f_open'] == 1).all())

    # ---- 門禁與 X1
    def test_addendum_locked(self):
        import shutil
        L.check_prereg()
        self.assertEqual(L.sha(HERE / L.ADDENDUM), (HERE / 'PREREG_ADDENDUM_1.sha256').read_text().split()[0])
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            for bad in (L.ADDENDUM, L.ADDENDUM2, L.ADDENDUM3):
                for n in ('PREREG.txt', 'PREREG.sha256', L.ADDENDUM, L.ADDENDUM2, L.ADDENDUM3):
                    shutil.copy(HERE / n, d)
                L.check_prereg(Path(d)); (Path(d) / bad).write_text('x')
                with self.assertRaises(L.Refuse):
                    L.check_prereg(Path(d))
        for i, n in ((2, L.ADDENDUM2), (3, L.ADDENDUM3)):
            self.assertEqual(L.sha(HERE / n), (HERE / f'PREREG_ADDENDUM_{i}.sha256').read_text().split()[0])

    # ---- 補充檔三（D-483）：載入位置、檢查中途出錯時的存檔
    def test_own_module_ignores_search_path(self):
        """搜尋路徑最前面有同名檔時，仍載入本題的；位置不對即停；載入失敗不留半成品。"""
        keys = {n: sys.modules.pop(f'n07b_own_{n}', None) for n in ('validate', 'fcap')}; path = list(sys.path); H0 = L.H
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            try:
                for n in ('validate', 'fcap', 'longlib'):
                    (Path(d) / f'{n}.py').write_text('raise RuntimeError("別題的檔")')
                sys.path.insert(0, d)
                for n in ('validate', 'fcap'):
                    self.assertEqual(Path(L.own_module(n).__file__).resolve(), HERE / f'{n}.py'); self.assertIs(L.own_module(n), L.own_module(n))
                import types
                with self.assertRaises(L.Refuse):
                    L.check_origin(types.SimpleNamespace(__file__=str(Path(d) / 'validate.py')), HERE / 'validate.py')
                old = sys.modules.get('longlib'); sys.modules['longlib'] = types.SimpleNamespace(__file__=str(Path(d) / 'longlib.py'))
                try:
                    with self.assertRaises(L.Refuse):
                        L.longlib()
                finally:
                    sys.modules.pop('longlib') if old is None else sys.modules.__setitem__('longlib', old)
                L.H = Path(d); sys.modules.pop('n07b_own_validate')
                for _ in range(2):
                    with self.assertRaises(RuntimeError):
                        L.own_module('validate')
            finally:
                L.H = H0; sys.path[:] = path
                for n, m in keys.items():
                    sys.modules.pop(f'n07b_own_{n}', None)
                    if m is not None:
                        sys.modules[f'n07b_own_{n}'] = m

    def test_env_attributes_exist_in_real_env(self):
        """訓練、驗證、檢查三支用到的 env 屬性，真實環境都有（合成環境有、真實環境沒有的，會到正式執行才出錯）。"""
        import re, inspect
        have = set(dir(L.RealEnv)) | set(re.findall(r'self\.(\w+)(?=[ ,=\[])', inspect.getsource(L.RealEnv)))
        for n in ('train', 'validate', 'k_checks'):
            used = set(re.findall(r'\benv\.(\w+)', (HERE / f'{n}.py').read_text(encoding='utf-8')))
            self.assertEqual(used - have - {'force_lots', 'G'}, set(), n)            # 這兩個只在 --dry 用

    def test_after_real_engine_loaded(self):
        """另開一個程序：先載入真實引擎的程式（不讀資料），再用合成資料走一遍檢查、訓練、驗證的載入與存檔步驟。"""
        code = '''import sys, unittest, importlib.util
from pathlib import Path
H = Path(sys.argv[1]); sys.path.insert(0, str(H))
import test_n07b as T
L = T.L; sys.path.insert(0, str(L.AG / 'n04_regime_base'))
import n04lib
o = Path(importlib.util.find_spec('validate').origin).resolve()
assert o.parent != H, '搜尋路徑前面已沒有同名檔，這個測試失去意義'
def no_data(*a, **k): raise RuntimeError('不得讀資料')
from n04lib import cslib, stlib
cslib._git_blobs = no_data; stlib.build_panel = no_data
L.import_engine()
for n in ('fcap', 'validate', 'train', 'k_checks'):
    assert Path(L.own_module(n).__file__).resolve() == H / f'{n}.py', n
want = set(l.split(None, 1)[1].strip() for l in (H / L.DEPS_LOCK).read_text().splitlines() if l.strip())
assert set(L.dep_modules()) <= want, sorted(set(L.dep_modules()) - want)
s = unittest.TestSuite(T.TestD465(x) for x in ('test_smoke_validate_still_strict', 'test_formal_mains_run_to_saved_files', 'test_k_checks_error_keeps_finished_items'))
sys.exit(0 if unittest.TextTestRunner(verbosity=0).run(s).wasSuccessful() else 1)
'''
        r = subprocess.run([sys.executable, '-I', '-B', '-c', code, str(HERE)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])

    def test_k_checks_error_keeps_finished_items(self):
        """檢查中途出錯：已算出的項目與錯誤訊息都存檔，紀錄寫未完成、結束碼非 0；有錯誤訊息的結果檔一律不能放行訓練。"""
        KC = L.own_module('k_checks'); real_log, real_k8, real_run = L.run_log, L.k8, KC.run; names = ('run_log', 'RealEnv', 'blocked_time', 'check_prereg', 'check_code', 'require_exec', 'check_committed', 'check_data', 'read_cstar', 'check_deps', 'start_watchdog', 'k8', 'committed')
        keep = {k: getattr(L, k) for k in names}; kh = KC.H, sys.argv
        need = ('K1', 'K1_trades_equal', 'K1_e0_five_stats', 'K1b', 'K2', 'K2_engine', 'K2c_engine_trades', 'K2b', 'K3', 'K4', 'K5', 'K6_ge_50', 'K8', 'T8_smoke', 'N2_smoke_gaps', 'N4_smoke_validate', 'K2_lots', 'LOTS_smoke_gaps')

        def real(train):
            e = L.DryEnv(train=train); e.files = dict(L.PANEL_SHA); e.archive_head = 'h'; return e

        def go(run, k8=real_k8):
            with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
                d = Path(d); KC.H = d; KC.run = run; L.k8 = k8; (d / L.CODE_LOCK).write_text('x'); (d / L.DEPS_LOCK).write_text('y'); L.run_log = lambda m, *a: real_log(m, d); code = None
                try:
                    KC.main()
                except SystemExit as e:
                    code = e.code
                try:
                    L.read_k_checks('c', d); passed = True
                except L.Refuse:
                    passed = False
                return json.loads((d / L.K_CHECKS).read_text(encoding='utf-8')), (d / L.RUN_LOG).read_text(encoding='utf-8'), code, passed

        def boom(**k):
            raise RuntimeError('中途')
        try:
            nop = lambda *a, **k: None; L.blocked_time = lambda *a: False; L.RealEnv = real; L.read_cstar = lambda *a: (1_200_000, 'c'); sys.argv = ['x']; L.committed = lambda p: True
            L.check_prereg = L.check_code = L.require_exec = L.check_committed = L.check_data = L.check_deps = L.start_watchdog = nop
            k, log, code, passed = go(lambda env, c, dry, out: real_run(env, c, True, out), boom)            # 真的走檢查流程，在 K8 出錯
            self.assertIn('RuntimeError: 中途', k['error']); self.assertIs(k['K2'], True); self.assertIs(k['K5'], True); self.assertIs(k['K2b']['ok'], True); self.assertNotIn('T8_smoke', k)
            self.assertIn('k_checks 未完成', log); self.assertNotIn('正式完成', log); self.assertTrue(code); self.assertFalse(passed)

            def full(env, c, dry, out, bad=False):
                out.update({n: True for n in need})
                if bad:
                    raise ValueError('最後才出錯')
            k, log, code, passed = go(lambda *a: full(*a, bad=True)); self.assertTrue(all(k[n] is True for n in need)); self.assertTrue(code); self.assertFalse(passed)
            k, log, code, passed = go(full); self.assertNotIn('error', k); self.assertIn('k_checks 正式完成', log); self.assertIsNone(code); self.assertTrue(passed)
            k, log, code, passed = go(lambda env, c, dry, out: out.update(K1=np.bool_(True), 壞=object()))
            self.assertIs(k['K1'], True); self.assertEqual(k['壞'], '算出但存不了'); self.assertIn('不認得的型別', k['error']); self.assertFalse(passed)
        finally:
            KC.H, sys.argv = kh; KC.run = real_run
            for n, v in keep.items():
                setattr(L, n, v)

    # ---- 補充檔二（D-481）：截止日＋面板雜湊、開跑前錯誤入紀錄
    def test_locked_panel(self):
        """只讀截止日以前的日檔；舊快取一律刪掉重建；任一檔雜湊不符即拒跑；之後讀創新板標記也看不到較晚的日檔。"""
        import types, io
        days = ['2026-12-02', '2026-12-03', '2026-12-04', '2027-01-04']; seen = []
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            d = Path(d); old = dict(L.PANEL_SHA)

            def go(e50='e', skip=False):
                cs = types.SimpleNamespace(_git_blobs=lambda sub: ((f'{sub}/{x}.csv', io.BytesIO(x.encode())) for x in days))

                def build():
                    if (d / 'panel_cs.npz').exists() and (d / 'e50_ohlc.csv').exists():
                        return
                    if not skip:
                        (d / 'panel_cs.npz').write_bytes(b''.join(f.read() for _, f in cs._git_blobs('x')))
                    (d / 'e50_ohlc.csv').write_text(e50)
                got = L.build_locked_panel(types.SimpleNamespace(build_panel=build), cs, d); seen.append([Path(p).stem for p, _ in cs._git_blobs('x')]); return got
            try:
                h = lambda b: __import__('hashlib').sha256(b).hexdigest()
                L.PANEL_SHA.update({'panel_cs.npz': h(b'2026-12-022026-12-03'), 'e50_ohlc.csv': h(b'e')})
                for n in ('panel_cs.npz', 'e50_ohlc.csv', L.INNOV_FILE):
                    (d / n).write_text('舊')
                self.assertEqual(go(), L.PANEL_SHA); self.assertEqual(seen, [days[:2]]); self.assertFalse((d / L.INNOV_FILE).exists())
                for kw in (dict(e50='x'), dict(skip=True)):
                    with self.assertRaises(L.Refuse):
                        go(**kw)
                days[0] = '2026-12-01'
                with self.assertRaises(L.Refuse):
                    go()
            finally:
                L.PANEL_SHA.update(old)
        self.assertEqual((L.PANEL_CUT, L.PANEL_SHA['panel_cs.npz'][:12]), ('2026-12-03', 'fe45bc80efdb'))
        self.assertEqual(json.loads((HERE / 'FCAP_RESULT.json').read_text(encoding='utf-8'))['meta']['panel_cs_npz_sha256'], L.PANEL_SHA['panel_cs.npz'])

    def test_check_data_each_file(self):
        """封存版本不再是門檻；其餘每一類資料壞一個都拒跑。"""
        FC = L.own_module('fcap')
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            d = Path(d); fs = dict(a=d / 'a', m=d / 'raw/twt49u/m.csv', f=d / 'fd/x/2016/2016.parquet', r=d / 'r'); keep = FC.DATA_SHA, FC.ROOT, FC.FD_SHA, FC.FD_DIR, FC.CLONE_HEAD, L.A13, L.A13_SHA, L.committed

            def fill():
                for k, p in fs.items():
                    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(k)
            fill(); H = {k: L.sha(p) for k, p in fs.items()}; (d / 'raw/twt49u/SHA256SUMS').write_text(f'{H["m"]}  m.csv\n')
            try:
                FC.DATA_SHA, FC.ROOT, FC.FD_SHA, FC.FD_DIR, FC.CLONE_HEAD = {'甲': (str(fs['a']), H['a'])}, d, {('x', 2016): H['f']}, d / 'fd', '沒有這一版'
                L.A13, L.A13_SHA = fs['r'], H['r']; L.committed = lambda p: True
                g = L.check_data(); self.assertEqual((g['DIV-N0 月檔逐檔相符'], g['全額交割／變更交易名單年檔逐檔相符'], g['甲']), (1, 1, H['a']))
                for p in fs.values():
                    p.write_text('壞')
                    with self.assertRaises(L.Refuse):
                        L.check_data()
                    fill()
                L.committed = lambda p: Path(p).name != 'fcap.py'
                with self.assertRaises(L.Refuse):
                    L.check_data()
            finally:
                FC.DATA_SHA, FC.ROOT, FC.FD_SHA, FC.FD_DIR, FC.CLONE_HEAD, L.A13, L.A13_SHA, L.committed = keep

    def test_check_inputs(self):
        import types
        ok = dict(L.PANEL_SHA, **{L.INNOV_FILE: 'i'}); old = L.check_deps, L.K_CHECKS
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            try:
                L.check_deps = lambda: None; w = lambda x: (Path(d) / L.K_CHECKS).write_text(json.dumps(x)); E_ = lambda f: types.SimpleNamespace(files=f)
                w(dict(data_files=ok)); L.check_inputs(E_(ok), Path(d))
                for k, f in ((dict(data_files=ok), dict(ok, **{L.INNOV_FILE: 'j'})), (dict(data_files=dict(ok, **{'e50_ohlc.csv': 'z'})), ok), ({}, ok), (dict(data_files=dict(L.PANEL_SHA)), dict(L.PANEL_SHA))):
                    w(k)
                    with self.assertRaises(L.Refuse):
                        L.check_inputs(E_(f), Path(d))
                w(dict(data_files=ok)); L.check_deps = lambda: (_ for _ in ()).throw(L.Refuse('依賴'))
                with self.assertRaises(L.Refuse):
                    L.check_inputs(E_(ok), Path(d))
            finally:
                L.check_deps, L.K_CHECKS = old

    def test_prestart_errors_are_logged(self):
        """三支程式：開跑前不論是拒跑、AssertionError 或載入面板出錯，都寫進執行紀錄並註明未開始，不算未完成，也不留結果檔。"""
        KC = L.own_module('k_checks'); TR = L.own_module('train'); V = L.own_module('validate')
        d0 = tempfile.TemporaryDirectory(dir=str(L.SCR.parent)); d = Path(d0.name); real_log = L.run_log
        keep = {k: getattr(L, k) for k in ('run_log', 'RealEnv', 'blocked_time', 'check_prereg', 'check_code', 'require_exec', 'check_committed', 'check_data', 'read_cstar', 'check_deps', 'check_inputs')}
        kh = KC.H, TR.H, TR.gates, V.H, V.gates, sys.argv

        def boom(e):
            def f(*a, **k):
                raise e
            return f
        try:
            L.run_log = lambda m, *a: real_log(m, d); KC.H = TR.H = V.H = d; sys.argv = ['x']; nop = lambda *a, **k: None; L.blocked_time = lambda *a: False
            L.check_prereg = L.check_code = L.require_exec = L.check_committed = L.check_data = L.check_deps = L.check_inputs = nop; L.read_cstar = lambda *a: (1, 'c')
            for prog, m in (('k_checks', KC), ('train', TR), ('validate', V)):
                for stage in ('gate', 'env', 'inputs'):
                    for e, want in ((L.Refuse('資料甲'), '拒跑：資料甲'), (AssertionError('版本\n不符'), '開跑前錯誤：AssertionError：版本 不符')):
                        g = boom(e) if stage == 'gate' else (lambda *a: dict(cstar=1)); TR.gates = V.gates = g; L.check_data = g
                        L.RealEnv = boom(e) if stage == 'env' else nop; L.check_deps = L.check_inputs = boom(e) if stage == 'inputs' else nop
                        with self.assertRaises(SystemExit) as c:
                            m.main()
                        self.assertNotIn(c.exception.code, (0, None)); last = (d / L.RUN_LOG).read_text(encoding='utf-8').splitlines()[-1]
                        self.assertTrue(last.endswith(f'｜{prog} 未開始，{want}'), last); self.assertFalse(L.unfinished(prog, d))
            self.assertEqual([x.name for x in d.iterdir()], [L.RUN_LOG]); self.assertEqual(len((d / L.RUN_LOG).read_text(encoding='utf-8').splitlines()), 18)
        finally:
            KC.H, TR.H, TR.gates, V.H, V.gates, sys.argv = kh
            for k, v in keep.items():
                setattr(L, k, v)
            d0.cleanup()

    def test_require_exec(self):
        old = L.committed
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            d = Path(d); (d / 'governance').mkdir(); (d / L.CODE_LOCK).write_text('x'); h = L.sha(d / L.CODE_LOCK)[:12]; D = d / 'governance/DECISIONS.md'
            try:
                L.committed = lambda p: True
                for row, ok in ((f'| 2027 | D-900 | 放行執行：N07b train {h} | 總監 |', True), ('| 2027 | D-900 | 放行執行：N07b train | 總監 |', False),
                                (f'| 2027 | D-900 | 不得放行執行：N07b train {h} | 總監 |', False), (f'| 2027 | D-900 | 放行執行：N07b k_checks {h} | 總監 |', False)):
                    D.write_text(row + '\n', encoding='utf-8')
                    if ok:
                        self.assertEqual(L.require_exec('train', d, d), 'D-900')
                    else:
                        with self.assertRaises(L.Refuse):
                            L.require_exec('train', d, d)
            finally:
                L.committed = old

    def test_lots_entry_must_be_booked(self):
        import inspect; V = L.own_module('validate')
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            d = Path(d); (d / 'governance').mkdir(); f = d / 'governance/trial_registry.csv'
            f.write_text('序,題目代號\n1,N07b\n', encoding='utf-8')
            with self.assertRaises(L.Refuse):
                L.require_lots_booked(d)
            f.write_text('序,題目代號\n1,N07b\n2,N07b-A7-LOTS\n', encoding='utf-8'); L.require_lots_booked(d)
        self.assertIn('L.require_lots_booked()', inspect.getsource(V.gates))

    def test_x1_unfinished(self):
        import inspect; TR = L.own_module('train'); V = L.own_module('validate')
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            d = Path(d); L.run_log('validate 正式開始：x', d); L.mark_unfinished('validate', '原因', d)
            self.assertTrue(L.unfinished('validate', d)); self.assertIn('不得寫通過', (d / 'UNFINISHED_validate.txt').read_text(encoding='utf-8'))
        for m, p in ((TR, 'train'), (V, 'validate')):
            self.assertIn(f"L.mark_unfinished('{p}'", inspect.getsource(m.main)); self.assertIn(f'UNFINISHED_{p}.txt', inspect.getsource(m.gates))

    def judge_env(self, judge):
        import types
        env = L.DryEnv(train=False); r0 = env.cell('CT12_HALF', 0, 1.2e6)[0].loc[env.idx[env.A['t0']]:].pct_change().dropna()
        env.BL = types.SimpleNamespace(sigma_star_from_returns=lambda *a: (0.2, None), load_calendar_and_e50=lambda: (r0.index, None), judge=judge, series_sha256=lambda s: 'x', judge_json=json.dumps)
        return env

    def test_x1_judge_failure_leaves_nothing(self):
        """judge 出錯：停下，輸出資料夾裡不留任何已算出的數字。正常時也不先寫檔。"""
        V = L.own_module('validate')
        FZ = dict(frozen='CT12_HALF', cstar=1_200_000, tvol=0.2)

        def boom(*a, **k):
            raise ValueError('x')
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            with self.assertRaises(L.Refuse) as c:
                V.pre_checks(self.judge_env(boom), FZ, Path(d), False)
            self.assertIn('judge 未完成', str(c.exception)); self.assertEqual(list(Path(d).iterdir()), [])
            out, beat, _ = V.pre_checks(self.judge_env(lambda *a, **k: dict(verdict='v', beat=True)), FZ, Path(d), False)
            self.assertTrue(beat); self.assertEqual(out['_judge'], dict(verdict='v', beat=True)); self.assertEqual(list(Path(d).iterdir()), [])

    def test_x2_bvol_nonconvergence_is_reported(self):
        V = L.own_module('validate')
        env = self.judge_env(lambda *a, **k: dict(verdict='v', beat=True)); cell0 = env.cell

        def cell(c, s, cap, **kw):
            if kw.get('cost') == 'strict_x2':
                raise L.Refuse('迭代 4 輪後差距過大')
            return cell0(c, s, cap, **kw)
        env.cell = cell
        self.assertEqual(V.pre_checks(env, dict(frozen='CT12_HALF', cstar=1_200_000, tvol=0.2), Path('.'), False)[0]['bvol']['costx2_report']['status'], '不收斂')

    # ---- 全流程
    def run_train(self, bad=lambda *a: False, lots=False):
        TR = L.own_module('train')
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            r, h = TR.run(self.bad_env(True, bad, lots=lots), 1_200_000, Path(d) / 'o', True)
            TR.write_frozen(r, h, {}, Path(d) / 'o', True)
            return dict(r, _frozen_txt=(Path(d) / 'o' / 'FROZEN.txt').read_text(encoding='utf-8'))

    def test_train_cell_stops(self):
        with self.assertRaises(L.Refuse):
            self.run_train(lambda c, s, cap, kw: c == 'CT1_HALF')

    def test_train_rnd_listed_and_both(self):
        """4 條路徑各 2 組（共 8 組＝1%）不收斂：不停、列出、含全部的數字不變、排除後只有那 4 條路徑改變；第 9 組即停。"""
        seeds = {L.RND_SEED(p, g) for p in range(4) for g in range(2)}
        r = self.run_train(lambda c, s, cap, kw: kw.get('rnd_seed') in seeds)
        base = self.run_train()
        cv = r['convergence']['rnd5']
        self.assertEqual(cv['by_scenario'], {'一般': 8}); self.assertEqual(cv['n_total_per_scenario'], 800)
        self.assertEqual(r['metrics'], base['metrics'])
        for c in L.CELLS:
            a, b = r['cells'][c], base['cells'][c]; ax, bx = a['vs_rnd5_excluding_flagged'], b['vs_rnd5_excluding_flagged']
            self.assertEqual(a['vs_rnd5'], b['vs_rnd5']); self.assertEqual(bx['pairs'], b['vs_rnd5'])
            ch = {k for k in r['paths'] if ax['per_path'][k] != bx['per_path'][k]}; self.assertTrue(ch and ch <= set(r['paths'][:4]))
        seeds.add(L.RND_SEED(5, 0))
        with self.assertRaises(L.Refuse):
            self.run_train(lambda c, s, cap, kw: kw.get('rnd_seed') in seeds)

    def patched_train(self, main_ok, lots_ok, bad=lambda *a: False):
        """關卡結果改成指定值（只測次序與選格）。main_ok(格)、lots_ok(關卡序)。"""
        TR = L.own_module('train')
        old = L.gate_count, L.pairs, L.off_segments, L.N_RND, L.RND_FAIL_PCT, L.seg_contrib, L.maxdd; n = {'i': 0}
        LC = TR.lots_check; state = {'lots': False, 'calls': []}

        def lc(env, cstar, c, *a):
            state['lots'] = True; state['calls'].append((c, a[1]))
            try:
                return LC(env, cstar, c, *a)
            finally:
                state['lots'] = False

        def gc(p, *a, **k):
            n['i'] += 1
            if state['lots']:
                state['li'] = state.get('li', 0) + 1
                return lots_ok(state['li'])
            return main_ok(n['i'])
        try:
            L.N_RND, L.RND_FAIL_PCT = 2, 100
            TR.lots_check, L.gate_count = lc, gc
            L.pairs = lambda *a: dict(old[1](*a), median=1.0)
            L.off_segments = lambda *a: [(0, 30), (40, 60)]
            L.maxdd = lambda *a: -0.1
            cg = L.cagr; L.cagr = lambda nav, a, b: cg(nav, a, b)
            env_bad = bad
            r = self.run_train(env_bad)
            return r, state
        finally:
            L.gate_count, L.pairs, L.off_segments, L.N_RND, L.RND_FAIL_PCT, L.seg_contrib, L.maxdd = old
            TR.lots_check = LC; L.cagr = cg

    def test_a7_order_in_training(self):
        """D-466 ①：只核選出的那一格；不過即凍結「無」，不改選另一格；沒有格過關時不跑。"""
        TR = L.own_module('train')
        r, st = self.patched_train(lambda i: False, lambda i: True)
        self.assertEqual(st['calls'], []); self.assertIsNone(r['lots_check']); self.assertIn('LOTS_CHECK 未跑', r['_frozen_txt'])
        src = self.force_k7()
        try:
            r, st = self.patched_train(lambda i: True, lambda i: True)
            pick = r['selection']['picked']; self.assertIsNotNone(pick)
            self.assertEqual([c for c, _ in st['calls']], [pick]); self.assertEqual(st['calls'][0][1], r['cells'][pick]['k7']['dropped_segment'])
            self.assertEqual(r['selection']['frozen'], pick); self.assertTrue(r['lots_check']['passed']); self.assertEqual(len(r['selection']['passed']), 2)
            for bad in range(1, 5):                                              # 對 E0、對隨機含、對隨機不含、對 CUR：任一不過
                r, st = self.patched_train(lambda i: True, lambda i, b=bad: i != b)
                self.assertEqual([c for c, _ in st['calls']], [pick]); self.assertIsNone(r['selection']['frozen']); self.assertEqual(r['selection']['picked'], pick)
                self.assertIn('FROZEN_CELL 無', r['_frozen_txt']); self.assertIn('不過，整題不通過', r['_frozen_txt'])
        finally:
            L.DryEnv.cell = src

    def force_k7(self):
        """讓拿掉一段後的主跑（T0-K7）一定比 E0 好，好讓關卡全過。回傳原函式。"""
        src = L.DryEnv.cell

        def cell(self_, *a, **kw):
            o = src(self_, *a, **kw)
            if kw.get('drop_seg') is not None:
                return (o[0] * np.exp(np.linspace(0, 3, len(o[0]))),) + o[1:]
            return o
        L.DryEnv.cell = cell
        return src

    def test_train_lots_scenario_counted_separately(self):
        """張數不動自成一種情境：該情境第 3 組同路徑即停；一般情境的數字不受影響。"""
        old = L.N_RND, L.RND_FAIL_PCT
        try:
            L.N_RND, L.RND_FAIL_PCT = 4, 100
            f = lambda n: (lambda c, s, cap, kw: kw.get('lots') and kw.get('rnd_seed') in {L.RND_SEED(0, g) for g in range(n)})
            r = self.run_train(f(2), lots=True); self.assertEqual({k: v['n_runs'] for k, v in r['lots_check']['cover_by_basket'].items()}, {'選出格': 16, 'RND5': 64, '選出格|拿掉最大一段': 1})
            self.assertEqual(r['convergence']['rnd5']['by_scenario'], {L.LOTS: 2})
            self.assertIsNone(r['selection']['frozen'] if not r['selection']['passed'] else None)
            for bad in (f(3), lambda c, s, cap, kw: kw.get('lots') and c == 'CT12_HALF'):
                with self.assertRaises(L.Refuse):
                    self.run_train(bad, lots=True)
        finally:
            L.N_RND, L.RND_FAIL_PCT = old

    def test_train_mech_needs_both(self):
        r, st = self.patched_train(lambda i: i % 6 != 3, lambda i: True)          # 每格依序：T0-E0、含全部、排除後、T0-CUR、並列兩次
        for c in L.CELLS:
            self.assertFalse(r['cells'][c]['gates']['T0_MECH']); self.assertTrue(r['cells'][c]['gates']['T0_CUR'] and r['cells'][c]['gates']['T0_E0'])
        self.assertEqual(st['calls'], [])

    def run_valid(self, bad=lambda *a: False, lots=False):
        V = L.own_module('validate')
        FZ = dict(frozen='CT12_HALF', cstar=1_200_000, tvol=None, sha256='DRY', cstar_sha='DRY')
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            return V.run(self.bad_env(False, bad, lots=lots), FZ, Path(d) / 'o', True, 6547, 12401)

    def test_validate_end_to_end(self):
        """組數縮成 4、比例上限暫放寬（只測流程）：2 組成本 ×2 不收斂 → 列出、含全部不變、只有該情境該路徑的排除值改變；第 3 組停；凍結格停。"""
        old = L.N_RND, L.RND_FAIL_PCT
        x2 = lambda n: (lambda c, s, cap, kw: kw.get('rnd_seed') in {L.RND_SEED(3, g) for g in range(n)} and kw.get('cost') == 'strict_x2' and not kw.get('lots'))
        js = lambda x: json.dumps(x, sort_keys=True)                            # 合成日期不含兩段空頭，段內值是 NaN，改比文字
        try:
            L.N_RND, L.RND_FAIL_PCT = 4, 100
            base, r = self.run_valid(), self.run_valid(x2(2), lots=True); k3 = r['paths'][3]
            self.assertEqual(r['rnd5_gap']['n_total_per_scenario'], 64); self.assertEqual(r['rnd5_gap']['by_scenario_path'], {f'成本x2|{k3}': 2})
            for f in ('metrics', 'pairs'):
                self.assertEqual(js(r[f]), js(base[f]))
            a, b = r['both_versions'], base['both_versions']
            self.assertEqual(js(b['excluding']['vs_rnd5']), js(base['pairs']['vs_rnd5'])); self.assertEqual(js(b['metrics_excluding']['RND5_HALF']), js(base['metrics']['RND5_HALF']))
            self.assertEqual([(n, k) for n in a['metrics_excluding'] for k in r['paths'] if js(a['metrics_excluding'][n][k]) != js(b['metrics_excluding'][n][k])], [('RND5_HALF|x2', k3)])
            self.assertEqual({k: v for k, v in r['verdict']['mech_vs_rnd5'].items() if k != 'passed'}, L.both(a['mech_all'], a['mech_excluding']))
            self.assertEqual(len(r['V3_block']), 5); self.assertGreater(sum(js(r['metrics']['CT12_HALF|blk'][k]) != js(r['metrics']['CT12_HALF'][k]) for k in r['paths']), 0)
            self.assertEqual(set(r['ban_report']), set(r['paths'])); self.assertGreater(r['side_report']['bits_ntd'], 0)
            self.assertFalse(base['lots_check']['run']); self.assertTrue(r['lots_check']['run'])
            self.assertEqual(set(r['lots_check']['gates']), {'gate1_bvol', 'vs_cur', 'mech', 'V_E0', 'V_K7', 'costx2', 'floor', 'dsr'})
            self.assertEqual({k: v['n_runs'] for k, v in r['lots_check']['cover_by_basket'].items()}, {**{f'凍結格|{x}': 16 for x in ('一般', '禁買', '成本x2')}, **{f'RND5|{x}': 64 for x in ('一般', '禁買', '成本x2')},
                              '凍結格|拿掉最大一段': 1, '凍結格|全期連續': 1})
            self.assertEqual(sum(1 for k in r['rescale_errs'] if k.startswith(L.LOTS)), 16 * 3 + 16 * 4 * 3 + 1)
            lt = lambda f: (lambda c, s, cap, kw: kw.get('lots') and f(c, kw))
            for bad in (x2(3), lambda c, s, cap, kw: c == 'CT12_HALF' and kw.get('cost') == 'strict_x2', lambda c, s, cap, kw: kw.get('delist_zero')):
                with self.assertRaises(L.Refuse):
                    self.run_valid(bad)
            for f in (lambda c, kw: c == 'CT12_HALF' and kw.get('ban'), lambda c, kw: c == 'CT12_HALF' and not kw.get('fresh'), lambda c, kw: kw.get('drop_seg') is not None):
                with self.assertRaises(L.Refuse):
                    self.run_valid(lt(f), lots=True)
        finally:
            L.N_RND, L.RND_FAIL_PCT = old

    def test_validate_lots_only_turns_pass_into_fail(self):
        """D-466 ①：等比例動不通過時張數不動不跑；沒有不通過才跑；張數不動任一關不過 → 不通過。"""
        old = L.N_RND, L.verdict_status; seen = []
        try:
            L.N_RND = 1; self.assertEqual(old[1](None, True), '暫定')

            def go(prop, lots):
                """第 1 次呼叫＝等比例動；第 2 次＝張數不動；第 3 次＝合併（把兩邊的關卡換成指定值再用原函式）。"""
                seen.clear()

                def vs(*c):
                    seen.append(len(c))
                    return old[1](prop) if len(seen) == 1 else old[1](lots) if len(seen) == 2 else old[1](prop, lots)
                L.verdict_status = vs
                return self.run_valid()
            r = go(False, True); self.assertEqual((r['verdict']['status'], r['lots_check']['run'], seen), ('不通過', False, [8]))
            r = go(True, False); self.assertEqual((r['verdict']['status'], r['verdict']['status_proportional'], r['verdict']['status_lots']), ('不通過', '通過', '不通過'))
            self.assertEqual(seen, [8, 8, 16])                                    # 合併判定吃到兩種口徑的全部 16 個關卡
            self.assertEqual(go(True, True)['verdict']['status'], '通過')
        finally:
            L.N_RND, L.verdict_status = old

    def test_validate_costx2_needs_both(self):
        """成本關：排除不收斂組後的中位數 ≤ 0，成本關就不過。"""
        old = L.N_RND, L.pairs, L.rnd_median
        try:
            L.N_RND = 1; calls = []

            def pairs(x, y, *a):
                calls.append(1); return dict(old[1](x, y, *a), median=1.0)
            L.pairs = pairs
            self.assertTrue(self.run_valid()['verdict']['costx2']); n = len(calls)     # 最後四次依序為：含全部、排除後、對 E0、對 CUR（成本 ×2）
            for back in (4, 3, 2):
                calls.clear()

                def pairs2(x, y, *a, back=back):
                    calls.append(1); return dict(old[1](x, y, *a), median=-1.0 if len(calls) == n - back + 1 else 1.0)
                L.pairs = pairs2
                self.assertFalse(self.run_valid()['verdict']['costx2'])
        finally:
            L.N_RND, L.pairs, L.rnd_median = old

    def test_validate_mech_needs_both(self):
        """機制關：排除不收斂組後任一項不過，那一項就不過（含不收斂組都過也一樣）。"""
        old = L.N_RND, L.pairs, L.both; got = []
        try:
            L.N_RND = 1

            def both(a, b):
                got.append((a, b)); return {k: k != 'V2' for k in a}
            L.both = both; r = self.run_valid()
        finally:
            L.N_RND, L.pairs, L.both = old
        self.assertEqual(len(got), 1); self.assertEqual(got[0], (r['both_versions']['mech_all'], r['both_versions']['mech_excluding']))
        self.assertEqual({k: v for k, v in r['verdict']['mech_vs_rnd5'].items()}, dict(V1=True, V2=False, V3=True, V4=True, passed=False))

    def test_save_reads_back(self):
        """存檔工具：numpy 型別照值存、讀回相同；不認得的型別、讀回不符、缺檔、空檔都停。"""
        with tempfile.TemporaryDirectory(dir=str(L.SCR.parent)) as d:
            d = Path(d); x = dict(a=np.bool_(True), b=np.int64(3), c=np.float64(0.1), d=(1, float('nan')), e=pd.Timestamp('2020-01-02'), f=np.arange(2), g={2: None})
            L.save_json(d / 'x.json', x); r = json.loads((d / 'x.json').read_text(encoding='utf-8'))
            self.assertIs(r['a'], True); self.assertEqual((r['b'], r['c'], r['f'], r['g']), (3, 0.1, [0, 1], {'2': None}))
            for bad in (dict(a=object()), dict(a={1, 2}), {1: 0, '1': 1}):
                with self.assertRaises(L.Refuse):
                    L.save_json(d / 'y.json', bad)
            df = pd.DataFrame({'v': [1 / 3, np.nan, 2e-17]}, index=pd.bdate_range('2020-01-01', periods=3)); L.save_csv(d / 'v.csv.gz', df)
            t = pd.DataFrame([['0050', '2020-01-02', 1.5], ['1101', '2020-01-03', 2.0]], columns=['code', 'date', 'ntd']); L.save_csv(d / 't.csv', t, index=False); L.save_csv(d / 'e.csv', t[:0], index=False)
            old = pd.read_csv
            try:
                pd.read_csv = lambda *a, **k: old(*a, **k).iloc[:-1]
                with self.assertRaises(L.Refuse):
                    L.save_csv(d / 'v.csv.gz', df)
            finally:
                pd.read_csv = old
            (d / 'z').write_text('')
            for n in ('z', '沒有'):
                with self.assertRaises(L.Refuse):
                    L.check_saved(d, ('x.json', n))

    def test_formal_mains_run_to_saved_files(self):
        """正式流程（非 --dry）從 main 走到存檔：假的門禁與合成面板；訓練寫出的 FROZEN 直接交給驗證讀。存檔失敗要記「未完成」。"""
        import types; TR = L.own_module('train'); V = L.own_module('validate')
        logs, undone = [], []; d0 = tempfile.TemporaryDirectory(dir=str(L.SCR.parent)); d = Path(d0.name); src = self.force_k7()
        keep = {k: getattr(L, k) for k in ('N_RND', 'RND_FAIL_PCT', 'RealEnv', 'check_inputs', 'start_watchdog', 'run_log', 'mark_unfinished', 'pause_if_blocked', 'gate_count', 'pairs', 'save_csv', 'dsr')}
        kt = TR.H, TR.gates, V.H, V.gates, sys.argv; ctl = {'tvol': None}

        def real(train):
            e = L.DryEnv(train=train); e.force_lots = False; e.clear_cache = getattr(e, 'clear_cache', lambda: None)
            j = dict(verdict='合成', beat=np.bool_(True), beat_provisional=None, n=np.int64(3))
            e.BL = types.SimpleNamespace(sigma_star_from_returns=lambda *a: (ctl['tvol'],), load_calendar_and_e50=lambda: (e.idx,), series_sha256=lambda s: 'x', judge=lambda *a, **k: j, judge_json=lambda x: json.dumps(L.plain(x)))
            return e
        led = dict(N=np.int64(6892), N_upper=16202)
        (d / L.CODE_LOCK).write_text('x')
        try:
            L.N_RND, L.RND_FAIL_PCT = 1, 100; L.RealEnv = real; L.check_inputs = L.start_watchdog = L.pause_if_blocked = lambda *a: None
            L.run_log = lambda m, *a: logs.append(m); L.mark_unfinished = lambda p, m, *a: undone.append((p, m)); TR.H = V.H = d
            L.gate_count = lambda *a, **k: True; L.pairs = lambda *a: dict(keep['pairs'](*a), median=3.0, npos=16, all_shifts_positive=True)
            TR.gates = lambda: dict(cstar=1_200_000, cstar_sha256='c' * 64, ledger=led); sys.argv = ['x']
            old = L.off_segments, L.maxdd; L.off_segments = lambda *a: [(0, 30), (40, 60)]; L.maxdd = lambda *a: -0.1
            try:
                TR.main()
            finally:
                L.off_segments, L.maxdd = old
            self.assertEqual(undone, []); self.assertTrue(any('正式完成' in x for x in logs))
            for n in TR.OUTS + ('results_train_meta.json',):
                self.assertGreater((d / n).stat().st_size, 0, n)
            FZ = V.read_frozen(d); rt = json.loads((d / 'results_train.json').read_text(encoding='utf-8')); self.assertIsNotNone(FZ['frozen'])
            self.assertEqual((FZ['frozen'], FZ['tvol']), (rt['selection']['frozen'], rt['selection']['BENCH01_TARGET_VOL'])); self.assertIs(rt['selection']['lots_passed'], True)
            L.dsr = lambda *a, **k: 0.99; ctl['tvol'] = FZ['tvol']; V.gates = lambda: dict(frozen=FZ, ledger=led, release=dict(N_UPPER='16202')); logs.clear()
            V.main(); self.assertEqual(undone, []); self.assertTrue(any('validate 正式完成' in x for x in logs))
            r = json.loads((d / 'results.json').read_text(encoding='utf-8')); self.assertIs(r['dry'], False); self.assertIs(r['verdict']['gate1_bvol'], True); self.assertIs(r['lots_check']['run'], True)
            self.assertIs(r['lots_check']['gates']['gate1_bvol'], True); self.assertEqual(json.loads((d / 'bvol_judge.json').read_text(encoding='utf-8')), dict(verdict='合成', beat=True, beat_provisional=None, n=3))
            for n in V.OUTS + ('results_meta.json',):
                self.assertGreater((d / n).stat().st_size, 0, n)
            nv = pd.read_csv(d / 'VALID_NAVS.csv.gz', index_col=0); self.assertIn('RND5_g00', nv.columns); self.assertIn('e0_fresh', nv.columns); self.assertIn(f'{L.LOTS}_fresh', nv.columns)

            def boom(p, *a, **k):
                raise TypeError('存不了')
            L.save_csv = boom; logs.clear()
            for m, nm in ((TR, 'train'), (V, 'validate')):
                with self.assertRaises(SystemExit):
                    m.main()
                self.assertEqual(undone[-1], (nm, 'TypeError'))
            self.assertFalse(any('正式完成' in x for x in logs))
        finally:
            L.DryEnv.cell = src; TR.H, TR.gates, V.H, V.gates, sys.argv = kt
            for k, v in keep.items():
                setattr(L, k, v)
            d0.cleanup()

    def test_smoke_validate_still_strict(self):
        """真實面板前的煙霧測試維持一組都不准：RND5 任一組不收斂，K 檢查就不過。"""
        KC = L.own_module('k_checks')

        def go(bad):
            env = self.bad_env(False, bad); env.set_fake = lambda *a: None
            return KC.smoke_validate(env, 1_200_000)
        r = go(lambda *a: False); self.assertIsNone(r['rescale_error']); self.assertTrue(r['rescale_finite']); self.assertLess(r['rnd_max_gap'], L.GAP_STOP)
        r = go(lambda c, s, cap, kw: kw.get('rnd_seed') == L.RND_SEED(0, 49)); self.assertFalse(r['rescale_finite']); self.assertFalse(r['ok']); self.assertEqual(r['rnd_max_gap'], 2e-4)


if __name__ == '__main__':
    unittest.main(verbosity=1)
