#!/usr/bin/env python3
"""S-ROUND100 測試（全為合成資料）：python3 -I -B test_rnd.py
開頭會檢查 run_rnd、rndlib 是從本目錄載入：2026-12-27 第一次測試時，曾因同名的 run.py 誤載並執行了 s4_e3_purity 的主程式（結果檔已還原，試驗數 +0）。"""
import sys, math, types, unittest, tempfile
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rndlib as K, run_rnd as R
assert Path(R.__file__).resolve().parent == Path(__file__).resolve().parent == Path(K.__file__).resolve().parent   # 不得載到別的目錄的同名程式
L = K.L; YES = lambda q: True


def panel(T=260, N=40, seed=3, lo=1.0, hi=3.6):
    g = np.random.default_rng(seed); IDX = pd.bdate_range('2020-01-01', periods=T)
    r = g.normal(0.001, 0.02, (T, N)); C = np.round(10 ** g.uniform(lo, hi, N) * np.cumprod(1 + r, 0), 2)
    prev = np.vstack([C[:1], C[:-1]]); O = np.round(prev * (1 + g.normal(0, 0.005, (T, N))), 2)
    P = types.SimpleNamespace(T=T, N=N, t0=5, IDX=IDX, COLS=np.array([str(1101 + i) for i in range(N)]), O=O, C=C, CF=C.copy(), REF=prev, R=C / prev - 1,
                              AMT=np.full((T, N), 1e9), MK=np.ones((T, N)), LIMUP=prev * 1.1, LIMDN=prev * 0.9)
    P.G = np.cumprod(1 + P.R, 0); e = 100 * np.cumprod(1 + g.normal(0.0005, 0.01, T)); P.E50 = e; P.E50O = np.r_[e[0], e[:-1]] * 1.001
    P.E50O_raw = P.E50O.copy(); P.E50C_raw = P.E50.copy()
    return P


def signal(P, shift=0, every=20, n=10, seed=1, hold=40):
    g = np.random.default_rng(seed); sig = np.zeros((P.T, P.N), bool); X = np.zeros_like(sig); row = np.zeros(P.T, bool); info = []
    for k in range(6 + shift, P.T - 2, every):
        c = g.choice(P.N, n, replace=False); sig[k, c] = True; row[k] = True; X[k] = True; X[k, c] = False; info.append(dict(k=k, n_tgt=n))
    return dict(sig=sig, rank=np.tile(np.arange(P.N, 0, -1.0), (P.T, 1)), X=X, max_hold=None, sigrows=row, info=info, strict=None)


def synth():
    P = panel(); return P, np.ones((P.T, P.N), bool), lambda s: signal(P, s)


class Rule(unittest.TestCase):
    def q(self, s, v, pc=50.0, ok=YES, unit=100.0):
        return K.round_shares(s, *K.VARIANTS[v], pc, unit, ok)

    def test_modes(self):
        for s, up, near in ((1209, 1300, 1200), (1250, 1300, 1300), (1249, 1300, 1200), (1200, 1200, 1200), (10, 100, 10), (49, 100, 49), (50, 100, 100), (1, 100, 1), (1201, 1300, 1200)):
            self.assertEqual(self.q(s, 'A100')[0], up); self.assertEqual(self.q(s, 'B200')[0], near)
        for s, w in ((1209, 1300), (1000, 1000), (1001, 1100), (910, 1000), (909, 909), (90, 90), (91, 100), (272, 272), (273, 300), (510, 510), (819, 900), (545, 545), (546, 600)):
            self.assertEqual(self.q(s, 'C10')[0], w, s)
        self.assertEqual(K.wanted(1000, 'ten', 1100.0)[0], 1100); self.assertEqual(K.wanted(999, 'ten', 1100.0)[0], 999)      # 剛好一成算
        for n in range(1, 4000):                              # 和整數定義逐一相同
            u = -(-n // 100) * 100
            self.assertEqual(K.wanted(n, 'up')[0], u); self.assertEqual(K.wanted(n, 'ten')[0], u if 10 * (u - n) <= n else n)
            r = (n + 50) // 100 * 100; self.assertEqual(K.wanted(n, 'near')[0], r or n)

    def test_cap_price(self):
        for v, (m, c) in K.VARIANTS.items():
            if c == K.INF:
                self.assertNotEqual(self.q(1209 if v != 'C10' else 1250, v, pc=9999.0)[0], 1209); self.assertEqual(self.q(1250, v, pc=float('nan'))[0], 1300)
            else:
                self.assertEqual(self.q(1250, v, pc=c)[0], 1300); self.assertEqual(self.q(1250, v, pc=c + 0.01), (1250, 'skip')); self.assertEqual(self.q(1250, v, pc=float('nan')), (1250, 'skip'))

    def test_unaffordable(self):
        self.assertEqual(self.q(1209, 'A100', ok=lambda q: q <= 1299), (1200, 'cut')); self.assertEqual(self.q(1209, 'A100', ok=lambda q: q <= 1209), (1200, 'cut'))
        self.assertEqual(self.q(1209, 'A100', ok=lambda q: q <= 1050), (1000, 'cut')); self.assertEqual(self.q(10, 'A無', ok=lambda q: q <= 85), (10, 'back'))

    def test_fixed_unit(self):
        self.assertEqual(self.q(24180, 'A100', unit=2000.0)[0], 26000); self.assertEqual(self.q(24180, 'B200', unit=2000.0)[0], 24000)
        self.assertEqual(self.q(900, 'B200', unit=2000.0)[0], 900); self.assertEqual(self.q(1000, 'B200', unit=2000.0)[0], 2000)

    def test_fixed_rounding_to_one_share(self):
        self.assertEqual(self.q(103, 'A100', unit=103.4), (103, 'same'))                  # w 取整後等於 s
        self.assertEqual(K.wanted(1034, 'up', 103.45)[0], 1035)
        self.assertEqual(self.q(1209, 'A100', unit=150.5, ok=lambda q: q <= 1204), (1204, 'cut')); self.assertEqual(self.q(60, 'C10', unit=250.0), (60, 'same'))

    def test_judge(self):
        c = dict(cagr=0.46, dd_med=-0.33, dd_worst=-0.39, wmax=0.28)
        edge = dict(cagr=0.45, dd_med=-0.34, dd_worst=-0.41, wmax=0.31); self.assertTrue(all(K.judge(edge, c)[1].values()))
        for k, e in dict(cagr=-1e-6, dd_med=-1e-6, dd_worst=-1e-6, wmax=1e-6).items():
            x = dict(edge); x[k] += e; ok = K.judge(x, c)[1]; self.assertEqual([a for a in ok if not ok[a]], [k])
        self.assertTrue(all(K.judge(dict(cagr=0.9, dd_med=-0.1, dd_worst=-0.1, wmax=0.1), c)[1].values()))
        with self.assertRaises(AssertionError):
            K.judge(dict(c, cagr=float('nan')), c)

    def test_recommend(self):
        f = lambda *on: K.recommend({v: v in on for v in K.VARIANTS})['pick']
        self.assertEqual(f('A100', 'A300', 'A500', 'A無'), 'A100'); self.assertEqual(f('A300'), '不建議湊'); self.assertEqual(f(), '不建議湊')
        self.assertEqual(f('A100', 'A200', 'B200'), 'A200'); self.assertEqual(f('A100', 'A200', 'B200', 'B500'), 'B500'); self.assertEqual(f('B500', 'A100'), 'A100')
        self.assertEqual(f('C10'), 'C10'); self.assertEqual(f('C10', 'A100'), 'A100'); self.assertEqual(f(*K.VARIANTS), 'A無'); self.assertEqual(f('A200', 'C10'), 'C10')


class Engine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.P, cls.U, f = synth(); cls.sig = staticmethod(f)

    def go(self, v, P=None, S=None, cap=1e6, fixed=False):
        P = P or self.P; return K.sim(P, S or self.sig(0), np.ones((P.T, P.N), bool), cap, v, P.t0, fixed=fixed)

    def test_off_same(self):
        a = L.sim(self.P, self.sig(0), self.U, 1e6, 'Z0', self.P.t0); b = self.go(None)
        self.assertTrue(np.array_equal(a[0].to_numpy(), b[0].to_numpy())); self.assertTrue(a[1].equals(b[1])); self.assertEqual(b[2]['rlog'], [])

    def test_engine_uses_signal_close_and_whole_hundreds(self):
        P = self.P; S = self.sig(0); nav, lg, st = self.go('A200'); rl = st['rlog']; self.assertGreater(len(rl), 50); self.assertTrue(all(S['sig'][r[0] - 1, r[1]] for r in rl))
        lo = [r for r in rl if P.C[r[0] - 1, r[1]] <= 200]; hi = [r for r in rl if P.C[r[0] - 1, r[1]] > 200]; self.assertTrue(lo and hi)
        self.assertTrue(all(r[3] % 100 == 0 or r[4] == 'back' for r in lo)); self.assertTrue(all(r[3] == r[2] and r[4] == 'skip' for r in hi))
        got = {(int(r.ent_t), int(r.j)): int(r.shares) for r in lg.itertuples()}; self.assertTrue(all(got[(r[0], r[1])] == r[3] for r in rl))
        for r in rl:                                          # 多買的手續費、滑價照新股數算，並記進成本
            px = r[6] * (1 + 0.5 * float(L.cslib.tick(r[6])) / r[6] + 0.003); self.assertAlmostEqual(r[8], r[3] * px + L.stlib._fee(r[3], px, L.stlib.FEE, 20.0), places=6)
        cost = {(int(r.ent_t), int(r.j)): r.cost for r in lg.itertuples()}; self.assertTrue(all(abs(cost[(r[0], r[1])] - r[8]) < 1e-6 for r in rl))
        # 開盤跳過上限、訊號日收盤在上限內 → 仍要湊；反過來 → 不湊
        t, j = rl[0][0], next(x for x in range(P.N) if S['sig'][rl[0][0] - 1, x])
        for pc, op, want in ((199.0, 205.0, True), (201.0, 195.0, False)):
            Q = types.SimpleNamespace(**vars(P)); Q.C = P.C.copy(); Q.CF = P.CF.copy(); Q.O = P.O.copy(); Q.REF = P.REF.copy(); Q.LIMUP = P.LIMUP.copy(); Q.LIMDN = P.LIMDN.copy()
            Q.CF[t - 1, j] = Q.C[t - 1, j] = Q.REF[t, j] = pc; Q.O[t, j] = op; Q.LIMUP[t, j] = pc * 1.1; Q.LIMDN[t, j] = pc * .9
            r = next(x for x in self.go('A200', P=Q)[2]['rlog'] if x[0] == t and x[1] == j); self.assertEqual(r[4] != 'skip', want); self.assertEqual(r[5], pc)

    def test_true_price_not_adjusted(self):
        """減資：訊號日收盤 150 元，成交日參考價 300 元；還原價另為 3 倍。判斷上限用當時的 150 元、股數用當天真正的開盤價。"""
        P = panel(); S = signal(P); t = 7; j = int(np.flatnonzero(S['sig'][6])[0])
        P.C[:7, j] = P.CF[:7, j] = 150.0; P.C[7:, j] = P.CF[7:, j] = 300.0; P.O[:7, j] = 150.0; P.O[7:, j] = 300.0; P.REF[:7, j] = 150.0; P.REF[7:, j] = 300.0
        P.R[:, j] = 0.0; P.LIMUP[:, j] = P.REF[:, j] * 1.1; P.LIMDN[:, j] = P.REF[:, j] * .9; P.G = P.G * 3
        r = next(x for x in self.go('A200', P=P, S=S)[2]['rlog'] if x[0] == t and x[1] == j)
        self.assertEqual((r[5], r[6]), (150.0, 300.0)); self.assertTrue(225 < r[2] < 238); self.assertEqual(r[3], 300)

    def test_volume_cap_and_cash(self):
        P = panel(); P.AMT[:] = 1.23e5 / 0.05; rl = self.go('A無', P=P)[2]['rlog']
        for r in rl:
            self.assertLessEqual(r[3], max(int(0.05 * P.AMT[r[0], r[1]] / r[6]), 0))
        self.assertTrue(any(r[4] in ('cut', 'back') for r in rl))
        P = panel(lo=3.3, hi=3.9); nav, lg, st = self.go('A無', P=P); self.assertTrue(any(r[4] == 'back' for r in st['rlog'])); self.assertTrue(np.isfinite(nav).all())
        d = pd.DataFrame(st['rlog'], columns=R.COL)
        for t, g in d.groupby('t'):                           # 當天花的錢不超過帳戶總值
            self.assertLessEqual(g['c1'].sum(), g['eq'].iloc[0] + 1)
        self.assertTrue(all(r[3] == r[2] for r in st['rlog'] if r[4] == 'back'))

    def test_sells_not_rounded(self):
        nav, lg, st = self.go('B200'); self.assertTrue(((lg['why'] != 'open_end')).any()); self.assertGreaterEqual(st['rb_trim_orders'], 0)
        self.assertEqual(st['sell_partial_cap'], 0)

    def test_fixed_scale(self):
        """固定規模：帳戶大 20 倍、起始本金 100 萬的換算和 100 萬帳戶同樣的相對多買幅度。"""
        rl = self.go('A無', fixed=True)[2]['rlog']
        for r in rl:
            u = 100 * r[10] / 1e6
            if r[4] == 'done':
                self.assertLess(abs(r[3] / u - round(r[3] / u)), 0.5 / u + 1e-9); self.assertGreaterEqual(r[3] + 1, r[2]); self.assertLess(r[3] - r[2], u + 1)
        self.assertEqual(rl[0][3] % 100, 0)

    def test_k_is_one(self):
        """k＝1：起跑當天就買、帳戶總值等於起始本金時，固定規模和 100 股寫法逐筆相同；k 換了，結果就不同。"""
        P = panel(); P.E50[:] = 100.0; P.E50O[:] = 100.0; P.O[:] = P.REF; P.C[:] = P.CF[:] = P.O; P.R[:] = 0.0
        Q = panel(); S = signal(P); t = S['info'][0]['k'] + 1; S['info'] = S['info'][:1]; S['sig'][t:] = False; S['X'][:] = False
        for v in K.VARIANTS:
            a = K.simulate_rnd(P, S, np.ones((P.T, P.N), bool), capital=1e6, start_t=t - 1, sweep_min=2e4, track=True, odd_from='all', rnd=K.VARIANTS[v], fixed=False, **L.KW)
            b = K.simulate_rnd(P, S, np.ones((P.T, P.N), bool), capital=1e6, start_t=t - 1, sweep_min=2e4, track=True, odd_from='all', rnd=K.VARIANTS[v], fixed=True, **L.KW)
            self.assertEqual(a[2]['rlog'], b[2]['rlog']); self.assertTrue(np.array_equal(a[0].to_numpy(), b[0].to_numpy())); self.assertEqual(len(a[2]['rlog']), 10)
            self.assertEqual(a[2]['rlog'][0][10], 1e6)
        for s in range(1, 3000, 7):
            for m in ('up', 'near', 'ten'):
                self.assertEqual(K.wanted(s, m, 100.0 * 1.0), K.wanted(s, m))

    def test_real_order_of_checks(self):
        """不足目標一半就不買：湊整前就擋掉，湊整後不再檢查；多檔依名次先後。"""
        P = panel(); P.AMT[:] = 3.0e4 / 0.05; rl = self.go('A無', P=P)[2]['rlog']; self.assertEqual(rl, [])
        S = self.sig(0); rl = self.go('A100')[2]['rlog']; d = pd.DataFrame(rl, columns=R.COL)
        for t, g in d.groupby('t'):
            rk = S['rank'][t - 1, g['j'].to_numpy()]; self.assertTrue((np.diff(rk) <= 0).all())

    def test_extra_0050(self):
        mk = lambda t, c0, c1, cash, eq=1000.0: (t, 0, 1, 1, 'done', 1.0, 1.0, c0, c1, cash, eq)
        self.assertEqual([round(x, 9) for x in R.extra_0050([mk(1, 100., 150., 120.), mk(1, 10., 30., 120.), mk(2, 50., 60., 500.), mk(3, 200., 150., 0.)])], [0.06, 0.0, -0.05])
        c = R.counts([mk(1, 1., 1., 1.), (1, 0, 5, 100, 'done', 200.0, 1., 1., 1., 1., 1.), (1, 0, 5, 5, 'back', 200.5, 1., 1., 1., 1., 1.)])
        self.assertEqual(c['100~200'], dict(buys=1, changed=1, cut=0)); self.assertEqual(c['200~300'], dict(buys=1, changed=0, cut=1))

    def test_price_check(self):
        """D-473：從買進逐筆找；多缺、少缺、換一筆、任何價格不同都停。"""
        ev = pd.DataFrame([('2021-01-05', 'B', '1101', 50.0, 0), ('2023-04-14', 'B', '1519', 90.0, 2), ('2023-04-14', 'S', '2731', 169.0, 0)], columns=['date', 'side', 'code', 'whole_open', 'shift'])
        ok = [('2021-01-05', '1101', 50.0), ('2023-04-14', '1519', 90.0), ('2023-04-14', '2731', 169.0)]; R.price_check(ok, ev)
        for bad in (ok[:2], ok + [('2024-01-02', '9999', 1.0)], ok[:2] + [('2023-04-14', '2731', 168.5)], [('2021-01-05', '1101', 50.05)] + ok[1:], ok[:2] + [('2023-04-14', '2732', 169.0)]):
            with self.assertRaises(SystemExit):
                R.price_check(bad, ev)

    def test_gate_refuses(self):
        old = R.FIXED_ADOPTED
        try:
            R.FIXED_ADOPTED = None
            with self.assertRaises(SystemExit):
                R.gate()
            R.FIXED_ADOPTED = True
            with tempfile.TemporaryDirectory() as d, self.assertRaises(SystemExit):
                R.gate(here=Path(d))
        finally:
            R.FIXED_ADOPTED = old


if __name__ == '__main__':
    unittest.main()
