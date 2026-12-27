#!/usr/bin/env python3
"""round_engine.py 的測試，全用假行情。跑法：python3 -I -B <本檔絕對路徑>"""
import ast
import math
import sys
import types
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parents[1]
sys.path[:0] = [str(HERE), str(AG / 'r109_replicate_s108')]


def grab(path, names, env):
    for n in ast.parse(path.read_text()).body:
        if isinstance(n, ast.FunctionDef) and n.name in names:
            exec(compile(ast.Module([n], []), str(path), 'exec'), env)
    return env


st = grab(AG / 's1_shortterm_leaderboard/stlib.py', {'_fee', 'etf_tick'}, dict(np=np, math=math))
cs = grab(AG / 'o_ext_canslim_xs/cslib.py', {'tick'}, dict(np=np))
for name, d in dict(stlib=dict(FEE=0.001425 * 0.28, TAX=0.003, MINFEE=20.0, TAX_ETF=0.001, _fee=st['_fee'], etf_tick=st['etf_tick']),
                    cslib=dict(tick=cs['tick'], ODD_DATE=pd.Timestamp('2020-10-26')),
                    s10lib=dict(COSTS=dict(strict=dict(cmult=1.0, xslip=.003, oddx=0.0)))).items():
    sys.modules[name] = types.ModuleType(name)
    sys.modules[name].__dict__.update(d)
import judge as J
import round_engine as E
import run as X

ORIG = grab(AG / 'r109_replicate_s108/r109lib.py', {'simulate_lot'}, dict(sys=sys, np=np, pd=pd, math=math))['simulate_lot']


def fake(seed, thin=False, lo=12, hi=900, T=900, N=50):
    r = np.random.default_rng(seed)
    tk = cs['tick']
    O, C, REF, AMT = (np.full((T, N), np.nan) for _ in range(4))
    last = np.exp(r.uniform(np.log(lo), np.log(hi), N))
    last = np.round(last / tk(last)) * tk(last)
    m = r.normal(.0006, .01, T)
    for t in range(T):
        REF[t] = last
        O[t] = np.round(last * np.exp(r.normal(0, .01, N)) / tk(last)) * tk(last)
        C[t] = np.maximum(np.round(np.clip(O[t] * np.exp(m[t] + r.normal(0, .02, N)), last * .91, last * 1.09) / tk(last)) * tk(last), .5)
        last = C[t]
    AMT[:] = np.exp(r.normal(np.log(1e6 if thin else 3e8), .7, (T, N)))
    e = 90 * np.exp(np.cumsum(m))
    P = types.SimpleNamespace(T=T, N=N, t0=5, O=O, C=C, CF=C, R=C / REF - 1, REF=REF, AMT=AMT, LIMUP=REF * 1.1, LIMDN=REF * .9, MK=np.ones((T, N)), E50=e,
                              E50O=np.r_[90, e[:-1]], E50O_raw=np.r_[90, e[:-1]], IDX=pd.bdate_range('2019-06-03', periods=T), COLS=np.array([str(2000 + i) for i in range(N)]))
    S = dict(sig=np.zeros((T, N), bool), rank=np.full((T, N), np.nan), X=np.zeros((T, N), bool), max_hold=None, sigrows=np.zeros(T, bool), info=[])
    for k in range(20, T - 2, 21):
        s = r.random(N)
        o = np.argsort(-s)
        S['info'].append(dict(k=k)); S['sigrows'][k] = True
        S['X'][k] = True; S['X'][k, o[:18]] = False
        pick = o[:10][r.random(10) < .6]
        S['sig'][k, pick] = True; S['rank'][k, pick] = s[pick]
    return P, S, np.ones((T, N), bool)


def run(P, S, U, rule=None, **k):
    return E.simulate_round(P, S, U, rule=rule, **k)


def f(key, s, p, k=1.0, grp=None):
    return E.RULES[key, grp or ('滾大' if k == 1 else '固定規模')].want(s, p, k)[1]


class Rules(unittest.TestCase):
    def test_eight_by_two(self):
        self.assertEqual(list(E.RULES), [(k, g) for g in J.GROUPS for k in J.KEYS])
        for k in J.CAPS:
            self.assertEqual(E.SPEC[k][1] or math.inf, J.CAPS[k])

    def test_rolling(self):
        self.assertEqual([f('A無', s, 3000) for s in (1, 99, 100, 101, 1209, 1300)], [100, 100, 100, 200, 1300, 1300])
        for k, cap in (('A100', 100), ('A200', 200), ('A300', 300), ('A500', 500)):
            self.assertEqual((f(k, 1209, cap), f(k, 1209, cap + .5)), (1300, 1209))
        self.assertEqual([f('B200', s, 200) for s in (49, 50, 149, 150, 1249, 1250, 1209)], [49, 100, 100, 200, 1200, 1300, 1200])
        self.assertEqual((f('B200', 1209, 200.5), f('B500', 1209, 500), f('B500', 1209, 505)), (1209, 1200, 1209))
        self.assertEqual([f('C10', s, 900) for s in (1209, 1000, 1001, 91, 90, 1818, 1819, 182, 181)], [1300, 1000, 1100, 100, 90, 1900, 1900, 200, 181])
        self.assertEqual((f('A100', 123, float('nan')), f('A無', 123, float('nan'))), (123, 200))

    def test_fixed_by_hand(self):
        """k＝1.234 → L＝123.4：單位不先取整，w 才取整。"""
        k = 1.234
        self.assertEqual([f('A無', s, 9, k) for s in (1, 123, 124, 246, 247, 1209)], [123, 123, 247, 247, 370, 1234])   # 247 > 2 × 123.4 → 照條文 m＝3
        self.assertEqual((f('C10', 90, 9, .99), f('C10', 89, 9, .99)), (99, 89))      # 剛好一成也算
        self.assertEqual(f('A無', 1300, 9, k), 1357)                         # 11 × 123.4＝1357.4
        self.assertEqual([f('B200', s, 9, k) for s in (61, 62, 185, 186, 1209)], [61, 123, 123, 247, 1234])
        self.assertEqual([f('C10', s, 9, k) for s in (112, 111, 1209, 1300)], [123, 111, 1234, 1357])
        self.assertEqual(f('A無', 370, 9, 1.23333333333), 370)                # 3 × 123.333…＝370：剛好整數倍（容許 1e-9 內）
        self.assertEqual((f('A200', 1209, 200, 20.0), f('A200', 1209, 201, 20.0)), (2000, 1209))    # 股價上限不乘 k
        self.assertEqual(f('A無', 123, 9, 1.234), 123)                        # w 取整後等於 s

    def test_up_never_below_s(self):
        """進位 w 不小於 s；四捨五入離 s 不超過半個單位加取整。"""
        r = np.random.default_rng(0)
        for k in r.uniform(.6, 30, 300):
            for s in map(int, r.integers(1, 40000, 20)):
                w = f('A無', s, 9, k, '固定規模')
                self.assertTrue(s <= w <= s + 100 * k + 1)
                n = f('B200', s, 9, k, '固定規模')
                self.assertTrue(n == s or abs(n - s) <= 50 * k + 1)

    def test_k1_equals_hundred(self):
        for key in J.KEYS:
            for s in range(1, 3000, 7):
                self.assertEqual(f(key, s, 90, 1.0, '固定規模'), f(key, s, 90, 1.0, '滾大'))

    def test_fit(self):
        r = E.Rule('up')
        self.assertEqual([r.fit(1209, 13, 1300, 1.0, lambda q: q <= m) for m in (1300, 1299, 1209, 1100, 99)], [1300, 1200, 1200, 1100, 1209])
        self.assertEqual([r.fit(1209, 10, 1234, 1.234, lambda q: q <= m) for m in (1234, 1233, 1110, 122)], [1234, 1111, 987, 1209])

    def test_price_is_signal_day_close(self):
        P, S, U = fake(1)
        S['sig'][:] = False; S['sig'][20, 3] = True; S['rank'][20, 3] = 1.0
        P.LIMUP[21, 3], P.LIMDN[21, 3] = 240, 160
        for close, op, up in ((199.0, 201.0, True), (200.0, 201.0, True), (201.0, 199.0, False), (np.nan, 199.0, False)):
            P.CF[20, 3], P.O[21, 3] = close, op
            a, b = (run(P, S, U, r)[1].iloc[0].shares for r in (E.RULES['A200', '滾大'], None))
            self.assertGreater(b % 100, 0)
            self.assertEqual(a, -(-b // 100) * 100 if up else b)


class Judge(unittest.TestCase):
    CTL = dict(cagr=.4, dd=-.3, dd_worst=-.4, maxw=.25)

    def test_edges(self):
        g = lambda **k: J.compare(self.CTL | k, self.CTL)['ok']
        self.assertTrue(all(g(cagr=.39, dd=-.31, dd_worst=-.42, maxw=.28).values()))      # 剛好等於算在內
        for k, v in dict(cagr=.3899, dd=-.3101, dd_worst=-.4201, maxw=.2801).items():
            self.assertEqual([a for a, b in g(**{k: v}).items() if not b], [k])
        self.assertTrue(all(g(cagr=.9, dd=0, dd_worst=0, maxw=0).values()))

    def cells(self, bad=()):
        ok = J.compare(self.CTL, self.CTL)
        no = J.compare(self.CTL | dict(maxw=.9), self.CTL)
        return {(k, g, s): no if k in bad or (k, g, s) in bad else ok for k in J.KEYS for g in J.GROUPS for s in J.STARTS}

    def test_choose(self):
        p = lambda *bad: J.choose(self.cells(bad))['pick']
        self.assertEqual(p(), 'A無')
        self.assertEqual(p('A無'), 'A500')                                     # 與 B500 一樣高 → 進位
        self.assertEqual(p('A500'), 'B500')                                    # A 停在 300；A無 在內也不採用
        self.assertEqual(p('A500', 'B200'), 'A300')                            # B200 不過，B500 不採用
        self.assertEqual(p('A300', 'B500'), 'A200')
        self.assertEqual((p('A100'), p('A100', 'B200'), p('A100', 'B200', 'C10')), ('B500', 'C10', '不建議湊'))
        for g in J.GROUPS:
            for s in J.STARTS:                                                 # 任何一組一個起跑日不過就不算
                self.assertFalse(J.choose(self.cells([('A200', g, s)]))['inside']['A200'])
        c = self.cells(); c.popitem()
        with self.assertRaises(ValueError):
            J.choose(c)

    def test_four(self):
        rows = [dict(cagr=.01 * i, maxdd=-.01 * i, maxw=.02 * i) for i in range(20)]
        x = J.four(rows)
        for k, v in dict(cagr=.095, dd=-.095, dd_worst=-.19, maxw=.38).items():
            self.assertAlmostEqual(x[k], v)
        for b in (rows[:19], rows[:19] + [dict(rows[0], cagr=math.nan)]):
            with self.assertRaises(ValueError):
                J.four(b)

    def test_side(self):
        self.assertEqual([J.band(p) for p in (50, 50.05, 100, 200, 300, 500, 500.5)], [0, 1, 1, 2, 3, 4, 5])
        fl = lambda c, s, sh, cut=False: dict(close=c, s=s, sh=sh, cut=cut, extra=(sh - s) / 1e4)
        a = dict(days=[.0, .01], fills=[fl(40, 109, 200), fl(100, 200, 200), fl(150, 109, 100, True)])
        r = J.side_numbers([a, dict(days=[.03], fills=[fl(600, 9, 100)])], a)
        self.assertEqual((r['extra_0050_median'], r['extra_0050_max'], r['n_buy_days'], r['extra_buy_max']), (.01, .03, 3, .0091))
        t = r['std_table']
        self.assertEqual((t['50以下'], t['50～100'], t['100～200']), (dict(buys=1, changed=1, cut=0), dict(buys=1, changed=0, cut=0), dict(buys=1, changed=1, cut=1)))
        t['100～200']['changed'] = 10
        self.assertEqual([J.few(k, t) for k in ('A100', 'A200', 'B200', 'A無', 'C10')], [True, False, False, True, False])


class Reference(unittest.TestCase):
    def test_only_the_one_ruled_row_may_be_missing(self):
        sys.modules.setdefault('r109lib', types.ModuleType('r109lib'))        # 測試不載入真實資料
        import base as B
        one = ('2023-04-14', '2731', 169.0)
        ref = {('2021-01-13', '1533'): 50.0, ('2022-05-05', '2317'): 100.5}
        full = [('2021-01-13', '1533', 50.0), one, ('2022-05-05', '2317', 100.5)]
        self.assertTrue(B.check_open(full, ref)['ok'])
        self.assertEqual(B.check_open(full, ref)['n_same'], 2)
        for bad in ([full[0], full[2]],                                         # 少
                    full + [('2024-01-02', '1101', 30.0)],                      # 多
                    [full[0], ('2023-04-14', '1519', 97.7), full[2]],           # 換一筆
                    [full[0], ('2023-04-14', '2731', 169.5), full[2]],          # 缺的那筆價格不同
                    full + [one], [],
                    [('2021-01-13', '1533', 50.05), one, full[2]],              # 有的那筆價格不同
                    [('2021-01-13', '1533', math.nan), one, full[2]]):
            self.assertFalse(B.check_open(bad, ref)['ok'])


class Runner(unittest.TestCase):
    def test_gate(self):
        sha = 'ab' * 32
        row = f'| 2026-12-27 | D-999 | S-ROUND100 准予執行一次，登記 {sha[:12]} | 總監 |'
        self.assertTrue(X.allowed(row, 'D-999', sha))
        for t, d in ((row, 'D-99'), (row.replace('執行', ''), 'D-999'), (row.replace(sha[:12], ''), 'D-999'), (row.replace('S-ROUND100', ''), 'D-999'),
                     (row.replace('准予', '本列不是執行許可，准予'), 'D-999'), ('', 'D-999')):
            self.assertFalse(X.allowed(t, d, sha))

    def test_main_writes_file_with_real_path_rows(self):
        """主程式從頭到存檔走一遍：只把資料換成假行情，每條路徑的成績列用 base.Data.paths 的原程式組。"""
        import json, tempfile
        stub = types.ModuleType('r109lib')
        stub.SHIFTS, stub.MULTS = (0, 1, 2, 3), (.8, .9, 1.0, 1.1, 1.2)
        sys.modules['r109lib'] = stub
        sys.modules.pop('base', None)
        import base as B
        P, S, U = fake(2, thin=True, T=420)
        D = B.Data.__new__(B.Data)
        D.P, D.U, D.sig, D.strict = P, U, {s: S for s in range(4)}, sys.modules['s10lib'].COSTS['strict']
        D.stlib = types.SimpleNamespace(cagr=lambda n, a, b: float(n.iloc[-1] / n.iloc[0] - 1), maxdd=lambda n, a, b: float((n / n.cummax() - 1).min()))
        D.t = {J.STARTS[0]: 100, J.STARTS[1]: 5}
        B.Data, B.precheck = (lambda: D), (lambda d: (dict(ok=True), {s: d.paths(s) for s in J.STARTS}))
        old = X.allowed, X.HERE
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / 'step0.json').write_text(json.dumps(dict(ok=True, code_sha256=B.code_sha())))
            (tmp / 'run_started.json').write_text(json.dumps(dict(decision='D-1')))
            X.allowed, X.HERE = (lambda *a: True), tmp
            try:
                with self.assertRaises(SystemExit):
                    X.main(['--decision', 'D-1'], tmp)                         # 用過的決策列不能再用
                X.main(['--decision', 'D-2'], tmp)
                r = json.loads((tmp / 'my_numbers.json').read_text())
                self.assertTrue((tmp / 'run_started_D-2.json').exists())
                with self.assertRaises(SystemExit):
                    X.main(['--decision', 'D-3'], tmp)                         # 已有結果
            finally:
                X.allowed, X.HERE = old
                sys.modules.pop('base', None)
        self.assertEqual((len(r['cells']), len(r['cells']['A無|滾大|2018-12-28']['paths'])), (32, 20))
        self.assertGreater(sum(p['cut_cap'] for c in r['cells'].values() for p in c['paths']), 0)

    def test_whole_study_on_fake_data(self):
        """假資料走完 32 格：不湊的「湊法」差要全部為 0；真的湊法有差、判讀欄位齊。"""
        P, S, U = fake(3, T=420, hi=2500)
        def paths(start, rule):
            out = []
            for s in range(4):
                for m in (.8, .9, 1.0, 1.1, 1.2):
                    nav, lg, st = run(P, S, U, rule, capital=1e6 * m, sweep_min=2e4 * m, start_t=(5 if start == J.STARTS[1] else 100) + s)
                    v = nav.to_numpy()
                    out.append((dict(shift=s, mult=m, cagr=v[-1] / v[0] - 1, maxdd=float((v / np.maximum.accumulate(v) - 1).min()), maxw=st['maxw']), st))
            return out
        ctl = {s: paths(s, None) for s in J.STARTS}
        none = X.study(lambda s, r: ctl[s], ctl, E.RULES)
        self.assertTrue(all(v == 0 for c in none['cells'].values() for v in c['diff'].values()))
        self.assertEqual(none['verdict']['pick'], 'A無')
        r = X.study(paths, ctl, E.RULES)
        self.assertEqual(len(r['cells']), 32)
        self.assertGreater(r['cells']['A無|固定規模|2015-07-01']['side']['extra_buy_max'], .02)
        self.assertGreater(r['cells']['A無|滾大|2018-12-28']['diff']['maxw'], 0)
        import json
        json.dumps(r)


class Engine(unittest.TestCase):
    def test_none_is_identical(self):
        for seed in range(3):
            for thin in (False, True):
                P, S, U = fake(seed, thin)
                for lot in ('Z0all', 'Z0', 'W1', 'W2'):
                    for k in (dict(capital=1e6), dict(capital=8e5, start_t=300, sweep_min=16000.0)):
                        a, b = ORIG(P, S, U, lot=lot, **k), E.simulate_round(P, S, U, lot=lot, **k)
                        self.assertTrue(np.array_equal(a[0].to_numpy(), b[0].to_numpy(), equal_nan=True) and a[1].equals(b[1]))

    def test_shares_follow_rule(self):
        n = 0
        for seed in range(3):
            P, S, U = fake(seed)
            for (name, grp), rule in E.RULES.items():
                if grp != '滾大':
                    continue
                nav, lg, s = run(P, S, U, rule)
                self.assertTrue(np.all(nav > 0))
                self.assertEqual(len(s['fills']), len(lg))
                n += len(lg)
                for x in s['fills']:
                    self.assertTrue(x['sh'] % 100 == 0 or x['sh'] == x['s'])
                    self.assertTrue(x['cut'] or abs(x['sh'] - x['s']) < 100)
                    if name[0] in 'AC' and not x['cut']:
                        self.assertGreaterEqual(x['sh'], x['s'])
        self.assertGreater(n, 1000)

    def test_money_is_conserved(self):
        """不計成本、股價與 0050 都不動時，湊不湊淨值都不變（多買的錢確實從 0050 出）。"""
        P, S, U = fake(0)
        for a in ('O', 'C', 'CF', 'REF'):
            setattr(P, a, np.repeat(P.C[:1], P.T, 0))
        P.R = np.zeros_like(P.R); P.LIMUP, P.LIMDN = P.REF * 1.1, P.REF * .9
        P.E50 = P.E50O = P.E50O_raw = np.full(P.T, 90.0)
        for rule in (None, *E.RULES.values()):
            nav, lg, s = run(P, S, U, rule, cost=dict(cmult=0.0, xslip=0.0, oddx=0.0))
            self.assertLess(np.max(np.abs(nav / 1e6 - 1)), 1e-12)
            self.assertGreater(len(lg), 100)

    def test_one_buy_by_hand(self):
        """第一筆：100 萬、每檔 7 萬、股價 53 → 原 1,3xx 股；進位後多買的金額與持股成本都對得起來。"""
        P, S, U = fake(0)
        k = 20
        S['sig'][:] = False; S['sig'][k, 3] = True; S['rank'][k, 3] = 1.0
        P.O[k + 1, 3] = 53.0; P.LIMUP[k + 1, 3], P.LIMDN[k + 1, 3] = 58, 48
        P.C[k, 3] = 53.0
        a, b = run(P, S, U)[1].iloc[0], run(P, S, U, E.RULES['A無', '滾大'])[1].iloc[0]
        self.assertGreater(a.shares % 100, 0)
        self.assertEqual(b.shares, -(-a.shares // 100) * 100)
        px = 53 * (1 + .5 * .1 / 53 + .003)
        whole = b.shares // 1000 * 1000
        fee = sum(max(20, q * px * .000399) for q in (whole, b.shares - whole) if q)
        self.assertAlmostEqual(b.cost, b.shares * px + fee, places=6)

    def test_fee_uses_final_shares(self):
        P, S, U = fake(0)
        S['sig'][:] = False; S['sig'][20, 3] = True; S['rank'][20, 3] = 1.0
        P.O[21, 3], P.CF[20, 3], P.LIMUP[21, 3], P.LIMDN[21, 3] = 2000.0, 2000.0, 2200, 1800
        P.AMT[21, 3] = 1e12
        r = run(P, S, U, E.RULES['A無', '滾大'], capital=1.23e7)[1].iloc[0]
        px = 2000 * (1 + .5 * float(cs['tick'](2000.0)) / 2000 + .003)
        self.assertEqual(r.shares, 500)
        self.assertAlmostEqual(r.cost, 500 * px * (1 + .001425 * .28), places=6)

    def test_volume_cap(self):
        P, S, U = fake(2, thin=True)
        _, lg, s = run(P, S, U, E.RULES['A無', '滾大'])
        self.assertGreater(s['cut_cap'], 0)
        for _, r in lg.iterrows():
            self.assertLessEqual(r.shares * P.O[r.ent_t, r.j], .05 * P.AMT[r.ent_t, r.j] + 1e-6)

    def test_cap_cash_and_half_by_hand(self):
        """單一買進，原股數 n：5% 上限剛好擋住進位 → 退一百；擋到不足 100 股 → 照原股數；不足一半不買 → 不因湊整而買。"""
        P, S, U = fake(0)
        S['sig'][:] = False; S['sig'][20, 3] = True; S['rank'][20, 3] = 1.0
        def go(price, room, rule, **k):
            P.O[21, 3], P.CF[20, 3], P.LIMUP[21, 3], P.LIMDN[21, 3] = price, price, price * 1.1, price * .9
            P.AMT[21, 3] = room * price / .05 + 1e-3
            lg = run(P, S, U, rule, **k)[1]
            return None if lg.empty else int(lg.iloc[0].shares)
        n = go(53.0, 1e6, None)
        self.assertTrue(n % 100 and n > 1000)
        up = -(-n // 100) * 100
        A = E.RULES['A無', '滾大']
        self.assertEqual([go(53.0, m, A) for m in (up, up - 1, n)], [up, up - 100, up - 100])
        q = go(900.0, 1e6, None)                                             # 原股數不到 100：進位被擋就照原股數
        self.assertLess(q, 100)
        self.assertEqual([go(900.0, m, A) for m in (100, 99)], [100, q])
        self.assertIsNone(go(900.0, q // 3, None))                           # 不足一半不買
        self.assertIsNone(go(900.0, q // 3, A))
        self.assertEqual(go(9000.0, 1e6, A, capital=1e6), 100)               # 90 萬付得起
        small = go(9000.0, 1e6, None, capital=8e5)
        self.assertEqual(go(9000.0, 1e6, A, capital=8e5), small)             # 80 萬付不起 100 股：照原股數

    def test_expensive_stock_small_account(self):
        """高價股：一檔 3,000 元、目標 7 萬 → 原 23 股，進位成 100 股＝30 萬，單檔遠超過目標。"""
        P, S, U = fake(0)
        k = 20
        S['sig'][:] = False; S['sig'][k, 3] = True; S['rank'][k, 3] = 1.0
        P.O[k + 1, 3] = 3000.0; P.LIMUP[k + 1, 3], P.LIMDN[k + 1, 3] = 3300, 2700
        P.C[k, 3] = 3000.0
        base = run(P, S, U)[1].iloc[0].shares
        for name, want in (('A無', 100), ('A500', base), ('C10', base)):
            self.assertEqual(run(P, S, U, E.RULES[name, '滾大'])[1].iloc[0].shares, want)
        self.assertGreater(run(P, S, U, E.RULES['A無', '滾大'])[2]['fills'][0]['extra'], .2)

    def test_fixed_uses_account_size_before_first_buy(self):
        """固定規模：每一筆都用當天買第一檔前的帳戶總值算 k，同一天同一個 k；帳戶沒變大時與滾大相同。"""
        P, S, U = fake(4)
        P.E50O = P.E50O * 1.07                                                   # 0050 開盤跳空：k 要用今天開盤的總值，不是昨收
        for cap in (8e5, 1.2e6):
            rule = E.RULES['A無', '固定規模']
            seen = []
            real = E.Rule.want
            E.Rule.want = lambda self, s, p, k=1.0: (seen.append(k), real(self, s, p, k))[1]
            try:
                nav, lg, st = run(P, S, U, rule, capital=cap)
            finally:
                E.Rule.want = real
            days = {}
            for x, k in zip(st['fills'], seen):
                days.setdefault(x['t'], set()).add(k)
            self.assertTrue(all(len(v) == 1 for v in days.values()))
            first = min(days)
            self.assertAlmostEqual(days[first].pop(), nav.iloc[first - 1 - P.t0] / cap * (P.E50O[first] / P.E50[first - 1]), places=9)
            for x, k in zip(st['fills'], seen):
                if not x['cut']:
                    self.assertAlmostEqual(x['sh'], max(x['s'], round(math.ceil(x['s'] / (100 * k) - 1e-9) * 100 * k)), delta=1)
        self.assertGreater(max(seen) - min(seen), .1)

    def test_extra_0050_by_hand(self):
        """單筆買進、現金全在 0050：多賣額＝實際成本 − 照原股數的成本。"""
        P, S, U = fake(0)
        S['sig'][:] = False; S['sig'][20, 3] = True; S['rank'][20, 3] = 1.0
        P.O[21, 3], P.CF[20, 3], P.LIMUP[21, 3], P.LIMDN[21, 3] = 53.0, 53.0, 58, 48
        a, b = run(P, S, U), run(P, S, U, E.RULES['A無', '滾大'])
        self.assertEqual((len(b[2]['days']), a[2]['days']), (1, [0.0]))
        eq = (b[2]['fills'][0]['sh'] - b[2]['fills'][0]['s']) * 53 / b[2]['fills'][0]['extra']
        self.assertAlmostEqual(b[2]['days'][0], (b[1].iloc[0].cost - a[1].iloc[0].cost) / eq, places=12)


if __name__ == '__main__':
    unittest.main(verbosity=1)
