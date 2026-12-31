#!/usr/bin/env python3
"""python3 -I -B test_strict20.py。只用亂數做的假股價，不讀任何真實行情、營收、淨值；模擬用真的引擎 replib.simulate。"""
import sys, io, unittest, tempfile, contextlib
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent; sys.path[:0] = [str(H), str(H.parent / 'rep_s154')]
import strict20 as X, replib as L


def fake(seed=1, T=700, N=40, t0=60):
    g = np.random.default_rng(seed); P = L.Obj(); P.T, P.t0 = T, t0
    P.IDX = pd.bdate_range('2021-01-04', periods=T); P.COLS = np.array([f'{1000 + i}' for i in range(N)])
    r = g.normal(0.0006, 0.02, (T, N)); P.R = r; P.CF = 50 * np.exp(np.cumsum(np.log1p(r), 0)); P.REF = P.CF / (1 + r)
    P.O = P.REF * (1 + g.normal(0, 0.004, (T, N))); P.AMT = np.full((T, N), 5e8); P.MK = np.ones((T, N)); P.U = np.ones((T, N), bool)
    P.LIMUP, P.LIMDN = P.REF * 1.1, P.REF * 0.9; P.odd_t = 0
    e = g.normal(0.0004, 0.01, T); P.E50 = 100 * np.exp(np.cumsum(e)); P.E50O = P.E50 * (1 - e / 2); P.E50O_raw = P.E50O.copy()
    rows = list(range(65, T - 1, 21)) + [T - 2]; order = {k: list(map(int, g.permutation(N))) for k in rows}

    def sig(s):
        return {k + s: dict(month=str(k), buy=order[k][:5], keep=set(order[k][:12])) for k in rows if k + s < T}
    return P, sig, rows


def quiet(f, *a, **k):
    b = io.StringIO()
    with contextlib.redirect_stdout(b):
        try:
            return f(*a, **k), b.getvalue()
        except X.Stop as e:
            return e, b.getvalue()


class T(unittest.TestCase):
    def setUp(self):
        self.P, self.sig, self.rows = fake()

    def test_01_all(self):
        (res, run), log = quiet(X.compute, L, self.P, self.sig)
        self.assertEqual(len(run), 31); self.assertNotIn('不過', log)
        v = sorted(L.cagr(run[f's{s}_{int(c / 1e4)}'][0]) * 100 for s in X.SHIFTS for c in X.CAPS)
        self.assertAlmostEqual(res['路徑20']['年化中位數'], (v[9] + v[10]) / 2, places=10); self.assertEqual((res['路徑20']['年化最低'], res['路徑20']['年化最高']), (v[0], v[-1]))
        a, z = ([L.cagr(run[f'{x}_{c}'][0]) * 100 for c in (60, 80, 100, 150, 200)] for x in ('d2', 's0'))
        self.assertAlmostEqual(res['晚下單']['晚2天']['中位數相減'], sorted(a)[2] - sorted(z)[2], places=10)
        self.assertAlmostEqual(res['晚下單']['晚2天']['配對差']['150萬'], a[3] - z[3], places=10)

    def test_02_delay_days(self):
        SG = self.sig(0)
        for d in (1, 2):
            t = X.sim_delay(L, self.P, SG, d, 1e6)[1]; ok = {k + d + 1 for k in self.rows}
            self.assertTrue(set(t.ent_t) <= ok); self.assertEqual(int(t.ent_t.min()), self.rows[0] + d + 1)
            out = t[t.why == 'rule']; self.assertGreater(len(out), 20); self.assertTrue(set(out.exit_t) <= ok)      # 賣出也晚 d 天

    def test_03_delay_ignores_pool_on_late_day(self):
        k = self.rows[0]; self.P.U[k + 1] = False
        self.assertGreater((X.sim_delay(L, self.P, self.sig(0), 1, 1e6)[1].ent_t == k + 2).sum(), 0)
        self.assertFalse(self.P.U[k + 1].any())                                                                  # 股池有還原
        self.assertEqual((L.simulate(self.P, X.delay_sg(self.sig(0), 1, self.P.T))[1].ent_t == k + 2).sum(), 0)

    def test_04_tail_dropped(self):
        D = X.delay_sg(self.sig(0), 2, self.P.T); self.assertLess(max(D), self.P.T); self.assertEqual(len(D), sum(k + 2 < self.P.T for k in self.rows)); self.assertLess(len(D), len(self.rows))

    def test_05_ban_edges(self):
        SG = {k: dict(month=str(k), buy=[1, 2] if k == 9 else [1], keep={1}) for k in (8, 9, 19, 20)}
        B = X.ban_sg(SG, {1: [(10, 20)]})
        self.assertEqual([B[k]['buy'] for k in (8, 9, 19, 20)], [[1], [2], [], [1]]); self.assertEqual(SG[9]['buy'], [1, 2]); self.assertEqual(B[9]['keep'], {1})

    def test_06_block_same_as_original(self):
        src = (H.parent / 's2_surge_strict_details/s2lib.py').read_text(); i = src.index('def block_from'); ns = {}
        exec(src[i:src.index('\n\n\n', i)], ns)
        t = L.simulate(self.P, self.sig(0))[1]; a, x = X.block_from(t); b, y = ns['block_from'](t, 5)
        self.assertEqual(a, b); self.assertTrue(x.equals(y)); self.assertNotIn('open_end', set(x.why)); self.assertEqual(len(x), 5)

    def test_07_cross_open_day_stops(self):
        self.P.t0 = self.rows[0] + 1; e, log = quiet(X.compute, L, self.P, self.sig)
        self.assertIsInstance(e, X.Stop); self.assertIn('不過　出名單晚 1 天：沒有開張前', log)

    def test_08_wrong_shift_stops(self):
        e, _ = quiet(X.compute, L, self.P, lambda s: self.sig(0 if s == 2 else s)); self.assertIsInstance(e, X.Stop)

    def ref(self):
        n, t, _ = L.simulate(self.P, self.sig(0)); I = self.P.IDX; x = X.block_from(t)[1]
        return dict(nav=n, trades=t, cagr=L.cagr(n), maxdd=L.drawdown(n)['maxdd'], final=float(n.iloc[-1]), cagr_0050=L.cagr(pd.Series(self.P.E50, index=I).reindex(n.index)), top5=[(r.code, str(I[r.ent_t].date()), str(I[r.exit_t].date())) for r in x.itertuples()])

    def test_09_ref_ok_and_each_mismatch_stops_without_numbers(self):
        self.assertNotIsInstance(quiet(X.compute, L, self.P, self.sig, self.ref())[0], X.Stop)
        r = self.ref(); n = r['nav'].copy(); n.iloc[300] = np.nextafter(n.iloc[300], 0); t = r['trades'].copy(); t.loc[3, 'shares'] += 1
        for k, v in (('nav', n), ('trades', t), ('cagr', r['cagr'] + 1e-15), ('final', r['final'] + 1e-6), ('maxdd', 0.0), ('cagr_0050', r['cagr_0050'] - 1e-15), ('top5', r['top5'][::-1])):
            hit = []; e, log = quiet(X.compute, L, self.P, self.sig, dict(r, **{k: v}), lambda: hit.append(1)); self.assertIsInstance(e, X.Stop, k); self.assertEqual(hit, [], k)
            self.assertNotIn('年化', log); self.assertNotIn('%', log)

    def test_10_bad_delay_is_caught(self):
        old = X.sim_delay; X.sim_delay = lambda L_, P, SG, d, c: old(L_, P, SG, d + 1 if d else 0, c)
        try: self.assertIsInstance(quiet(X.compute, L, self.P, self.sig)[0], X.Stop)
        finally: X.sim_delay = old

    def test_11_bad_ban_is_caught(self):
        old = X.ban_sg
        for bad in (lambda SG, b: {k: dict(v, buy=v['buy'][1:] if b else v['buy']) for k, v in SG.items()}, lambda SG, b: SG):
            X.ban_sg = bad
            try: self.assertIsInstance(quiet(X.compute, L, self.P, self.sig)[0], X.Stop)
            finally: X.ban_sg = old

    def test_12_files_round_trip_and_registry(self):
        (res, run), _ = quiet(X.compute, L, self.P, self.sig)
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); X.save(d, res, run, {}); n = pd.read_csv(d / 'navs.csv.gz', index_col=0, parse_dates=True, float_precision='round_trip')
            self.assertEqual(n.shape, (self.P.T - self.P.t0, 31)); self.assertTrue(np.array_equal(n['d1_60'].to_numpy(), run['d1_60'][0].to_numpy()))
            self.assertEqual(pd.read_csv(d / 'trades.csv.gz')['run'].nunique(), 31)
            (d / 'r.csv').write_text('題目代號\nOTHER\n'); self.assertFalse(X.registered(d / 'r.csv')); (d / 'r.csv').write_text(f'題目代號\n{X.TASK}\n'); self.assertTrue(X.registered(d / 'r.csv'))
            (d / 'STARTED.txt').write_text('x'); self.assertEqual(quiet(X.main, [str(d), str(d)])[0], 2)

    def test_13_no_registry_row_refuses(self):
        old, ol = X.registered, X.load_real; X.registered = lambda: False; X.load_real = lambda c: self.fail('不該讀資料')
        try:
            with tempfile.TemporaryDirectory() as d: self.assertEqual(quiet(X.main, [d, d + '/o'])[0], 2); self.assertFalse(Path(d + '/o').exists())
        finally: X.registered, X.load_real = old, ol


    def test_14_started_only_after_main_matches(self):
        old, ol, od = X.registered, X.load_real, X.sim_delay; X.registered = lambda: True; good = self.ref(); bad = dict(good, final=good['final'] + 1)
        load = lambda ref: (lambda c: (L, self.P, self.sig, ref, {'版本': {}}))
        try:
            with tempfile.TemporaryDirectory() as d:
                o = Path(d) / 'o'; X.load_real = load(bad); rc, log = quiet(X.main, [d, str(o)])
                self.assertEqual(rc, 2); self.assertFalse(o.exists()); self.assertIn('不算用掉', log)                 # 主跑對不上：沒有記號，可以再試
                X.load_real = load(good); rc, log = quiet(X.main, [d, str(o)]); self.assertEqual(rc, 0)
                self.assertEqual({p.name for p in o.iterdir()}, {'STARTED.txt', 'navs.csv.gz', 'trades.csv.gz', 'results.json'})
                self.assertEqual(quiet(X.main, [d, str(o)])[0], 2)
                o = Path(d) / 'p'; X.sim_delay = lambda L_, P, SG, k, c: od(L_, P, SG, k + 1, c); rc, log = quiet(X.main, [d, str(o)])
                self.assertEqual((rc, [p.name for p in o.iterdir()]), (2, ['STARTED.txt'])); self.assertIn('算用掉，先報總監', log); self.assertNotIn('年化', log)
        finally: X.registered, X.load_real, X.sim_delay = old, ol, od

    def test_15_extra_inputs_cover_replib(self):
        src = (H.parent / 'rep_s154/replib.py').read_text()
        for s in ('raw/twt49u/twse-exright/*/*.csv.gz', 'raw/twse_reduce/twse_reduce_events.csv', 'raw/rev_deadline_exceptions/deadline_exceptions.csv',
                  'raw/rev_deadline_exceptions/ins15_list.csv', 'raw/tsd_extra/revenue_raw/first/early/revenue'): self.assertIn(s, src)
        self.assertTrue(all(X.extra_inputs(X.RS).values())); self.assertFalse(any(X.extra_inputs(Path('/nonexistent')).values()))


if __name__ == '__main__':
    unittest.main(verbosity=1)
