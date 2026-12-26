#!/usr/bin/env python3
"""s27b.py 的測試：全部用亂數造的假淨值，不讀任何帳戶檔。python3 -I -B test_s27b.py"""
import ast, copy, datetime as dt, hashlib, importlib.util, json, math, tempfile, unittest
from pathlib import Path
import numpy as np
import pandas as pd

H = Path(__file__).resolve().parent
sp = importlib.util.spec_from_file_location('s27b', H / 's27b.py'); S = importlib.util.module_from_spec(sp); sp.loader.exec_module(S)
N = 400


def fake_daily(seed=1, edge=0.0004):
    idx = pd.bdate_range('2008-01-02', '2026-10-22'); g = np.random.default_rng(seed)
    b = g.normal(0.0004, 0.012, len(idx)); d = {}
    for i, c in enumerate(S.COLS):
        d[c] = 1e6 * np.cumprod(1 + b + edge * (0.5 + i / 20) + g.normal(0, 0.010, len(idx)))
    d['0050'] = 50 * np.cumprod(1 + b)
    return pd.DataFrame(d, index=idx)


FULL = S.month_table(fake_daily())
S27M = S.sub_period(FULL, '2016-01', '2026-10')


def original_s27(mon):
    """只把 S27 analyze.py 的函式定義取出來執行（不跑主程式、不讀它的資料），當獨立對照。"""
    src = (H.parent / 's27_expectation_ranges/analyze.py').read_text(encoding='utf-8')
    want = {'run_under', 'dd_series', 'boot_idx', 'simulate', 'alert_stats', 'trig'}
    fs = [x for x in ast.parse(src).body if isinstance(x, ast.FunctionDef) and x.name in want]
    assert {f.name for f in fs} == want
    ns = dict(np=np, pd=pd, MON=mon, PATHS=list(S.COLS)); exec(compile(ast.Module(fs, []), 'analyze.py', 'exec'), ns)
    return ns


class T(unittest.TestCase):
    def ref(self, nsim, block=(6, 12), seed=S.SEED_S27):
        m = S27M.copy(); m.index = [str(x) for x in m.index.to_period('M')]
        o = original_s27(m); sim = o['simulate']('2016-01', *block, nsim=nsim, seed=seed); out = {}
        for sc, k in (('EFF', 0.0), ('HALF', 0.5), ('ZERO', 1.0)):
            a = o['alert_stats'](sim['rs0'] - k * sim['dbar'][:, None], sim['rb'])
            out[sc] = {key: {f'{y}y': float(o['trig'](a[y][key], key, S.TH[key]).mean()) for y in (1, 3, 5)} for key in 'ABCDE'}
        return out

    def test_01_same_as_s27(self):
        for bk in ('B6_12', 'B12', 'B24', 'B60'):
            r = self.ref(N, S.BLOCKS[bk]); g = S.run_group(S27M, S.BLOCKS[bk], S.SEED_S27, S.SCEN_S27, N)
            for sc in S.SCEN_S27:
                for k in 'ABCDE':
                    for y in ('1y', '3y', '5y'):
                        self.assertEqual(g[sc][k][y]['p'], r[sc][k][y])

    def test_02_k2_checker(self):
        r = self.ref(N)
        ref = {k: dict(threshold=S.TH[k], prob={sc: {y: round(p, 4) for y, p in r[sc][k].items()} for sc in r}) for k in 'ABCDE'}
        c = S.check_k2(S27M, ref, N); self.assertTrue(c['ok']); self.assertEqual(c['n'], 45)
        bad = copy.deepcopy(ref); bad['E']['prob']['ZERO']['5y'] += 0.0001
        self.assertFalse(S.check_k2(S27M, bad, N)['ok'])
        bad = copy.deepcopy(ref); bad['A']['threshold'] = -0.09
        self.assertFalse(S.check_k2(S27M, bad, N)['ok'])

    def test_03_scenarios(self):
        rs = np.zeros((2, 96)); d = np.array([0.01, -0.02])
        z = S.scenario(rs, d, 'ZERO_LATE')
        self.assertTrue((z[:, :36] == 0).all()); self.assertTrue((z[0, 36:] == -0.01).all()); self.assertTrue((z[1, 36:] == 0.02).all())
        self.assertTrue((rs == 0).all())
        self.assertTrue((S.scenario(rs, d, 'HALF')[0] == -0.005).all()); self.assertTrue((S.scenario(rs, d, 'ZERO')[0] == -0.01).all())

    def test_04_hand_case_and_window(self):
        """0050 不動；策略只在某一個月跌 30%：E 當月起響。第 36 月以前跌、之後立刻回來則不算。"""
        def p(month, back=None):
            rs = np.zeros((1, 96)); rs[0, month - 1] = -0.30
            if back: rs[0, back - 1] = 1 / 0.7 - 1
            return S.alert_probs(rs, np.zeros((1, 96)))
        a = p(37); self.assertEqual([a['E'][y]['p'] for y in ('1y', '3y', '5y')], [1, 1, 1])
        a = p(49); self.assertEqual([a['E'][y]['p'] for y in ('1y', '3y', '5y')], [0, 1, 1])
        a = p(73); self.assertEqual([a['E'][y]['p'] for y in ('1y', '3y', '5y')], [0, 0, 1])
        a = p(20, 36); self.assertEqual(a['E']['5y']['p'], 0)          # 第 36 月已回到前高
        a = p(20, 37); self.assertEqual(a['E']['1y']['p'], 0)          # 第 37 月底才檢查，已回來
        a = p(20, 38); self.assertEqual(a['E']['1y']['p'], 1)

    def test_04b_two_or_more(self):
        """第 13 月漲 20%、第 37 月跌 25%：第 37～48 月只有 E 響；第 49 月起 A 也響。"""
        rs = np.zeros((1, 96)); rs[0, 12] = 0.20; rs[0, 36] = -0.25
        a = S.alert_probs(rs, np.zeros((1, 96)))
        self.assertEqual([a[k]['1y']['p'] for k in 'ABCDE'], [0, 0, 0, 0, 1])
        self.assertEqual([a['TWO_OR_MORE'][y]['p'] for y in ('1y', '3y')], [0, 1])

    def test_05_strict_threshold(self):
        x = {k: np.array([[np.nan, S.TH[k], S.TH[k] - 1e-9]]) for k in 'ABCE'}; x['D'] = np.array([[49, 50, 51]])
        h = S.hits(x)
        for k in 'ABCE': self.assertEqual(h[k].tolist(), [[False, False, True]])
        self.assertEqual(h['D'].tolist(), [[False, True, True]])

    def test_06_union(self):
        g = S.run_group(FULL, (6, 12), 5, nsim=N)
        for sc in S.SCEN:
            for y in ('1y', '3y', '5y'):
                a, e, u = (g[sc][k][y]['p'] for k in ('A', 'E', 'A_or_E'))
                self.assertGreaterEqual(u + 1e-12, max(a, e)); self.assertLessEqual(u, a + e + 1e-12)
                self.assertAlmostEqual(g[sc]['A_or_E'][y]['se'], math.sqrt(u * (1 - u) / N))
        self.assertEqual(set(g['EFF']), set('ABCDE') | {'A_or_E', 'TWO_OR_MORE'})

    def test_07_periods(self):
        self.assertEqual(len(FULL) - 1, 226)
        self.assertEqual(str(FULL.index[0].date()), '2008-01-02')
        self.assertEqual(len(S27M) - 1, 129)
        p = S.sub_period(FULL, None, '2015-06'); self.assertEqual(len(p) - 1, 90); self.assertEqual(p.index[0], FULL.index[0])
        with self.assertRaises(AssertionError): S.sub_period(FULL.drop(FULL.index[50]), None, '2015-06')
        x = FULL.copy(); x.iloc[5, 3] = np.nan
        with self.assertRaises(AssertionError): S.returns(x)

    def test_08_history(self):
        x = FULL.copy()
        for c in S.COLS: x[c] = x['0050'].to_numpy() * 2.0
        i = 100; x.iloc[i:i + 3, 0] *= 0.7; x.iloc[150, 0] *= 0.7
        h = S.history(x)[S.COLS[0]]['E']
        lab = lambda j: str(x.index[j].to_period('M'))
        self.assertEqual((h['n_months'], h['n_episodes'], h['episodes']), (4, 2, [[lab(100), lab(102)], [lab(150), lab(150)]]))
        self.assertAlmostEqual(h['worst'], -0.3); self.assertEqual(S.history(x)[S.COLS[1]]['E']['n_months'], 0)

    def grp(self, a, e, u, late=0.9):
        f = lambda p: {'5y': dict(p=p)}
        return dict(EFF=dict(A=f(a), E=f(e), A_or_E=f(u)), ZERO=dict(A=f(.9), E=f(.9)), ZERO_LATE=dict(A=f(late), E=f(.9)))

    def test_09_reading(self):
        lo = self.grp(.1, .12, .18)
        lg = dict(B6_12=lo, B12=lo, B24=self.grp(.11, .09, .19), B60=self.grp(.3, .3, .1))
        r = S.reading(lg, lo); self.assertTrue(r['main_below_limit']); self.assertEqual((r['main'], r['A_max'], r['E_max']), (.19, .11, .12))
        self.assertEqual(len(r['sentences']), 1); self.assertIn('19.0%', r['sentences'][0])
        self.assertEqual(len(S.reading(dict(lg, B60=self.grp(0, 0, .2)), lo)['sentences']), 2)
        self.assertEqual(len(S.reading(lg, self.grp(0, 0, .2))['sentences']), 2)
        r = S.reading(dict(lg, B24=self.grp(.1, .1, .20)), lo); self.assertFalse(r['main_below_limit'])     # 剛好 20% 算超過
        r = S.reading(dict(lg, B24=self.grp(.1, .1, .1999999)), lo); self.assertTrue(r['main_below_limit'])  # 不四捨五入
        r = S.reading(dict(lg, B12=self.grp(.1, .1, .1, late=.4999)), lo); self.assertTrue(any('【A 線】' in x for x in r['sentences']))
        r = S.reading(dict(lg, B60=self.grp(.1, .1, .1, late=.1)), lo); self.assertFalse(any('【A 線】' in x for x in r['sentences']))

    def test_09b_fmt_and_cause(self):
        for q, s in ((.1234, '12.3%'), (.1996, '19.96%'), (.2, '20.0%'), (.2004, '20.04%'), (.2006, '20.1%'), (.19996, '19.996%'), (.4996, '49.96%'), (.5, '50.0%'), (.5003, '50.03%')):
            self.assertEqual(S.fmt(q), s)
        self.assertEqual([S.cause(*x) for x in ((.2, .1), (.1, .2), (.2, .2), (.1999, .1999))],
                         ['是 A 線造成', '是 E 線造成', '是 A、E 兩條線造成', '兩條合起來才超過'])
        x = self.grp(.15, .15, .25, late=.4996); r = S.reading({b: x for b in S.BLOCKS}, x)
        self.assertIn('約 25.0%（A 線約 15.0%、E 線約 15.0%）；兩條合起來才超過', r['sentences'][1]); self.assertEqual(r['display']['zero_late_min']['A'], '49.96%')

    def test_10_compute_repeatable_and_no_returns(self):
        a = S.compute(FULL, S27M, N); b = S.compute(FULL, S27M, N)
        self.assertEqual(json.dumps(a, allow_nan=False), json.dumps(b))
        b = S.run_group(S27M, (6, 12), 20261127, S.SCEN_S27, N)
        self.assertEqual(a['S27_any'], {sc: b[sc]['A_or_E'] for sc in b}); self.assertNotEqual(a['S27_any']['ZERO'], b['ZERO']['A'])
        for grp in list(a['long'].values()) + [a['P1602'], a['P0815']]:
            for sc in grp.values():
                for line in sc.values():
                    for y in line.values(): self.assertEqual(set(y), {'p', 'se'})

    def test_10b_groups(self):
        """分段、段長、種子照登記逐組重算，要和 compute 的結果相同。"""
        a = S.compute(FULL, S27M, N); p = FULL.index.to_period('M').astype(str)
        self.assertEqual(a['P0815'], S.run_group(FULL.iloc[:91], (6, 12), 20270124, nsim=N)); self.assertEqual(p[90], '2015-06')
        i = list(p).index('2016-01'); self.assertEqual(a['P1602'], S.run_group(FULL.iloc[i:], (6, 12), 20270123, nsim=N))
        for b, r, s in (('B6_12', (6, 12), 20270113), ('B12', (12, 12), 20270114), ('B24', (24, 24), 20270115), ('B60', (60, 60), 20270116)):
            self.assertEqual(a['long'][b], S.run_group(FULL, r, s, nsim=N))

    def test_11_seeds(self):
        self.assertEqual(S.SEEDS, dict(B6_12=20270113, B12=20270114, B24=20270115, B60=20270116))
        self.assertEqual((S.SEED_P1602, S.SEED_P0815, S.SEED_S27, S.NSIM), (20270123, 20270124, 20261127, 10000))

    def test_11b_real_column_order(self):
        """只讀真實檔的欄名那一行，不讀任何數值。"""
        import gzip
        hd = lambda p: gzip.open(H.parent / p, 'rt', encoding='utf-8').readline().strip().split(',')
        self.assertEqual(hd('s27_expectation_ranges/monthly_paths.csv.gz'), ['month'] + S.COLS + ['0050'])
        self.assertEqual([c[len(S.PREF):] for c in hd('long_s38/nav_paths_v3.csv.gz') if c.startswith(S.PREF)], S.COLS)

    def test_12_gate(self):
        def code(here, root):
            with self.assertRaises(S.Stop) as c: S.load_permit(here, root)
            return c.exception.code
        with tempfile.TemporaryDirectory() as t:
            root = Path(t); here = root / 'agents/x'; here.mkdir(parents=True); (root / 'governance').mkdir()
            self.assertEqual(code(here, root), 3)                                   # 沒有准許檔
            hs = lambda b: hashlib.sha256(b).hexdigest()
            (here / 'PREREG.txt').write_bytes(b'p'); (here / 's27b.py').write_bytes(b'c')
            old = S.INPUTS; S.INPUTS = {}; self.assertTrue(len(old) == 8 and all(len(v) == 64 for v in old.values()))
            try:
                for i, rel in enumerate(old):
                    f = root / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b'%d' % i); S.INPUTS[rel] = hs(b'%d' % i)
                q = dict(decision='D-999', prereg_sha256=hs(b'p'), code_sha256=hs(b'c'))
                w = lambda **k: (here / 'PERMIT.json').write_text(json.dumps({**q, **k}))
                D = root / 'governance/DECISIONS.md'; D.write_text('| 2027 | D-998 | LONG-S27B 准予執行 | 總監 |\n'); w(); self.assertEqual(code(here, root), 3)
                D.write_text('| 2027 | D-999 | 別的題准予執行 | 總監 |\n'); self.assertEqual(code(here, root), 3)
                D.write_text('| 2027 | D-999 | LONG-S27B 准予執行一次 | 總監 |\n'); self.assertEqual(S.load_permit(here, root)['decision'], 'D-999')
                w(prereg_sha256=None); self.assertEqual(code(here, root), 3)
                w(code_sha256='0' * 64); self.assertEqual(code(here, root), 4)
                w(prereg_sha256='0' * 64); self.assertEqual(code(here, root), 4)
                w(); (root / next(iter(old))).write_bytes(b'changed'); self.assertEqual(code(here, root), 4)
            finally:
                S.INPUTS = old

    def test_13_quiet_hours(self):
        q = lambda h, m: S.quiet_hours(dt.datetime(2027, 2, 1, h, m))
        self.assertTrue(q(6, 25) and q(6, 55) and q(8, 0) and q(18, 15) and q(21, 45)); self.assertFalse(q(6, 24) or q(7, 0) or q(0, 30) or q(21, 46))

    def test_14_not_permitted_now(self):
        """目前資料夾沒有准許檔，正式指令必須在讀資料前就停。"""
        self.assertFalse((H / 'PERMIT.json').exists())
        with self.assertRaises(S.Stop) as c: S.load_permit()
        self.assertEqual(c.exception.code, 3); self.assertEqual(S.main([]), 2)
        self.assertFalse((H / 'RUN_STARTED.json').exists() or (H / 'results.json').exists())

    def test_15_no_overwrite(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'r.json'; S.dump_new(p, {}); self.assertRaises(FileExistsError, S.dump_new, p, {})

    def test_16_formal_end_to_end(self):
        """假的 repo、假的淨值、假的 longlib，把正式流程從頭跑到寫檔；另測驗收不過與重跑。"""
        import sys
        with tempfile.TemporaryDirectory() as t:
            root = Path(t); here = root / 'agents/long_s27b_alerts'; sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
            for d in ('agents/long_s27b_alerts', 'agents/long_s38', 'agents/long_base_v3', 'agents/s27_expectation_ranges', 'governance'): (root / d).mkdir(parents=True)
            day = fake_daily()
            day = day.iloc[np.linspace(0, len(day) - 1, 4618).round().astype(int)]
            day[S.COLS].rename(columns=lambda c: S.PREF + c).assign(**{'別組|100萬|+0': 1.0}).to_csv(root / 'agents/long_s38/nav_paths_v3.csv.gz', index_label='date')
            m = S27M.copy(); m.index = [str(x) for x in m.index.to_period('M')]; m.to_csv(root / 'agents/s27_expectation_ranges/monthly_paths.csv.gz', index_label='month')
            back = pd.read_csv(root / 'agents/s27_expectation_ranges/monthly_paths.csv.gz', index_col='month')
            base = pd.DataFrame(dict(navC=day[S.STD], e50C=day['0050']))
            for f in ('base_daily_v3', 'base_daily_v3_x2', 'base_daily_v2'): base.to_csv(root / f'agents/long_base_v3/{f}.csv.gz', index_label='date')
            (root / 'agents/long_base_v3/longlib.py').write_text(
                "from pathlib import Path\nimport pandas as pd\nH=Path(__file__).resolve().parent\n"
                "F={('v3','strict'):'base_daily_v3',('v3','x2'):'base_daily_v3_x2',('v2','strict'):'base_daily_v2'}\n"
                "def load_base(v,c): return pd.read_csv(H/(F[v,c]+'.csv.gz'),parse_dates=['date']).set_index('date')\n"
                "def window(n,a,b): return dict(CAGR=0.2344,maxDD=-0.4991,dd_peak='2008-05-19',dd_trough='2008-11-20')\n")
            g = S.run_group(back, (6, 12), S.SEED_S27, S.SCEN_S27, N)
            fa = {k: dict(threshold=S.TH[k], prob={sc: {y: round(v['p'], 4) for y, v in g[sc][k].items()} for sc in S.SCEN_S27}) for k in 'ABCDE'}
            rj = root / 'agents/s27_expectation_ranges/results.json'
            put = lambda x: rj.write_text(json.dumps(dict(part2_simulation=dict(main_2016_b6to12=dict(alerts=dict(fa10=x))))))
            put(fa)
            (root / 'agents/long_s38/results.json').write_text(json.dumps(dict(paths={S.PREF[:-1]: {c: dict(win={'全期': dict(CAGR=0.2344)}) for c in S.COLS}})))
            (here / 'PREREG.txt').write_text('p'); (here / 's27b.py').write_text('c')
            (root / 'governance/DECISIONS.md').write_text('| 2027 | D-999 | LONG-S27B 准予執行一次 | 總監 |\n')
            def permit():
                S.INPUTS = {r: sha(root / r) for r in S.INPUTS}
                (here / 'PERMIT.json').write_text(json.dumps(dict(decision='D-999', prereg_sha256=sha(here / 'PREREG.txt'), code_sha256=sha(here / 's27b.py'))))
            old = S.INPUTS, S.quiet_hours, S.compute, S.check_k2, list(sys.path)
            S.quiet_hours = lambda now=None: True
            with self.assertRaises(S.Stop) as c: S.formal(here, root)
            self.assertEqual(c.exception.code, 7); S.quiet_hours = lambda now=None: False
            c0, k0 = S.compute, S.check_k2; S.compute = lambda *a: c0(*a, N); S.check_k2 = lambda a, b: k0(a, b, N)
            try:
                bad = copy.deepcopy(fa); bad['A']['prob']['EFF']['5y'] += 0.0001; put(bad); permit()
                with self.assertRaises(S.Stop) as c: S.formal(here, root)
                self.assertEqual(c.exception.code, 5); self.assertFalse((here / 'results.json').exists())
                with self.assertRaises(S.Stop) as c: S.formal(here, root)
                self.assertEqual(c.exception.code, 6)
                put(fa); permit()
                for n in ('RUN_STARTED.json', 'ACCEPTANCE.json'): (here / n).unlink()
                h, meta = S.formal(here, root); self.assertEqual(h, sha(here / 'results.json')); self.assertTrue(meta['acceptance']['ok'])
                r = json.loads((here / 'results.json').read_text()); self.assertEqual(set(r['long']), set(S.BLOCKS)); self.assertEqual(len(r['history']), 20)
                with self.assertRaises(S.Stop) as c: S.formal(here, root)
                self.assertEqual(c.exception.code, 6)
            finally:
                S.INPUTS, S.quiet_hours, S.compute, S.check_k2 = old[:4]; sys.path[:] = old[4]; sys.modules.pop('longlib', None)

    def test_18_acceptance_each_gate(self):
        """每次只弄壞一項，對應的關卡要不過，其他關卡不變。"""
        day = fake_daily(); day = day.iloc[np.linspace(0, len(day) - 1, 4618).round().astype(int)]
        good = dict(CAGR=0.2344, maxDD=-0.4991, dd_peak='2008-05-19', dd_trough='2008-11-20')
        def run(win=good, days=4618, nav=None, pp=None, b2=None, bx=None, ref=0.2344, full=FULL, k2=True):
            d = day.iloc[:days]; PP = d[S.COLS] if pp is None else pp; nv = d[S.STD] if nav is None else nav
            class LB: window = staticmethod(lambda n, a, b: win)
            s38 = dict(paths={S.PREF[:-1]: {c: dict(win={'全期': dict(CAGR=ref if c == S.COLS[7] else win['CAGR'])}) for c in S.COLS}})
            old = S.check_k2; S.check_k2 = lambda a, b: dict(ok=k2, bad=[])
            try: a = S.acceptance(LB, PP, nv, d if b2 is None else b2, d if bx is None else bx, s38, full, S27M, None)
            finally: S.check_k2 = old
            fail = [k for k in ('L27_K1', 'L27_K2', 'L27_K3', 'L27_K5', 'K2', 'K3') if not a[k]]
            self.assertEqual(a['ok'], not fail); return fail
        self.assertEqual(run(), [])
        for k, v in (('CAGR', .2346), ('CAGR', .2342), ('maxDD', -.4993), ('dd_peak', '2008-05-20'), ('dd_trough', '2008-11-21')):
            self.assertEqual(run(win={**good, k: v}, ref={**good, k: v}['CAGR']), ['L27_K1'])
        nv = day[S.STD].copy(); nv.iloc[2000] *= 1 + 1e-7; self.assertEqual(run(nav=nv), ['L27_K2'])
        self.assertEqual(run(days=4617), ['L27_K3'])
        self.assertEqual(run(b2=day.iloc[1:]), ['L27_K3']); self.assertEqual(run(bx=day.iloc[1:]), ['L27_K3'])
        x = day[S.COLS].copy(); x.iloc[9, 0] = np.nan; self.assertEqual(run(pp=x), ['L27_K3'])
        self.assertEqual(run(ref=0.2344 + 5e-6), ['L27_K5']); self.assertEqual(run(k2=False), ['K2'])
        self.assertEqual(run(full=FULL.iloc[:-1]), ['K3']); x = FULL.copy(); x.iloc[9, 0] = np.nan; self.assertEqual(run(full=x), ['K3'])

    def test_17_fake_data_is_informative(self):
        """假資料要真的有響有不響，否則前面的比對沒有意義。"""
        g = S.run_group(S27M, (6, 12), S.SEED_S27, S.SCEN_S27, N)
        for k in 'AE': self.assertTrue(0 < g['ZERO'][k]['5y']['p'] < 1, (k, g['ZERO'][k]['5y']['p']))


if __name__ == '__main__':
    unittest.main(verbosity=2)
