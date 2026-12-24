#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""signoff_check.py 的單元測試：全部用自造的假容量檔結構，不讀真的 CAPCHECK.json。  python3 -I -B test_signoff_check.py"""
import copy, hashlib, importlib.util, json, os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sp = importlib.util.spec_from_file_location('signoff_check', os.path.join(HERE, 'signoff_check.py')); SC = importlib.util.module_from_spec(sp); sp.loader.exec_module(SC)
DEFS = '假定義：2015-06-01 前 7%、2008-10-13～10-24 跌幅 3.5%'
REF = dict(PREREG='p' * 64, PERIODS='q' * 64, CODE='c' * 64, DEPS='d' * 64)
WIN = ['2008-01-02', '2018-12-28']


def path(is_d1, m3=0.9, s3=0.9, a=1.1, b=0.95, s9=0.9, empty=False):
    if empty:
        return {'#3_pass': False, '#4_pass': False, '#4a_pass': False, '#4b_pass': False, '#9_pass': not is_d1, 'n_buy_attempts': 0, 'excluded_from_3': dict(noslot=0, noopen=0, limup=0)}
    seg = dict(median=m3, min=0.2, share_ge60=s3, n_days=100)
    p = {'#1_target_per_stock': dict(min=1.0, median=2.0, c_account_ratio_median=0.5, c_account_ratio_min=0.1), '#2_lot_value': dict(median=1.0, p75=2.0, p90=3.0),
         '#3_fill_ratio': dict(all=dict(seg), seg1=dict(seg), seg2=dict(seg)), '#3_pass': m3 >= 0.6 and s3 >= 2 / 3,
         '#4_held_over_nominal': dict(median=a, min=0.3, n=100), '#4b_in_list': dict(median=b, min=0.2, n=90, n_months_offlist_full_not_counted=10),
         '#4a_pass': a >= 0.8, '#4b_pass': b >= 0.8, '#4_pass': a >= 0.8 and b >= 0.8,
         '#5_amt_lt_10m_share': dict(all=0.05, seg1=0.08, seg2=0.02), '#6_participation': dict(share_amt_over_1pct=0.1, share_amt_over_0_34pct=0.3),
         '#7_limits': dict(blk_limup=3, sell_defer_limdn=2, sell_defer_noopen=1, max_defer_days=4, q4_2008_deferred_sells=1, q4_2008_max_defer_days=4),
         '#8_disposal_hits': 2, '#8_full_delivery': '未排除（倉庫無歷史名單）', '#11_min_fee': dict(n_lt_50125=5, n_lt_23392=1, fee_share_28=0.0001, fee_share_60=0.00002),
         'n_buy_attempts': 300, 'n_exec_days': 100, 'excluded_from_3': dict(noslot=7, noopen=1, limup=3)}
    if is_d1: p.update({'#9_e50_lot_share': s9, '#9_pass': s9 >= 2 / 3, '#9_n_days_with_price': 100})
    else: p['#9_pass'] = True
    return p


def build(over=None):
    """over＝{(cell, pathkey): dict(path 的參數)}；回傳照 capcheck.py 規則組好的假容量檔。"""
    over = over or {}; cells = {}
    for c in SC.CELLS:
        d1 = c.endswith('D1'); pv = {k: path(d1, **over.get((c, k), {})) for k in SC.ALL_PATHS}
        okp = lambda p: p['#3_pass'] and p['#4_pass'] and p['#9_pass']
        fail = [k for k in SC.JUDGE_PATHS if not okp(pv[k])]
        cells[c] = dict(gid=0, paths=pv, capacity_unexecutable=bool(fail), failed_judge_paths=fail, note_100w_fail=[k for k in pv if k.startswith('100萬') and not okp(pv[k])],
                        failed_judge_paths_4a=[k for k in SC.JUDGE_PATHS if not pv[k]['#4a_pass']], failed_judge_paths_4b=[k for k in SC.JUDGE_PATHS if not pv[k]['#4b_pass']])
    flag = [c for c in cells if cells[c]['capacity_unexecutable']]; d1n = sum(c.endswith('D1') for c in flag); d2n = sum(c.endswith('D2') for c in flag)
    return dict(PREREG_sha256=REF['PREREG'], PERIODS_sha256=REF['PERIODS'], dry=False, div='DIV-U1', window=list(WIN), definitions=DEFS,
                e50raw_pre2015_source='x', n_e50raw_pre2015=1, odd_lot='2020-10-26 前整股', hashes=dict(e50raw_series_sha256='e' * 64),
                provenance=dict(CODE_sha256=REF['CODE'], DEPS_sha256=REF['DEPS']), cells=cells,
                summary=dict(n_flagged=len(flag), flagged=flag, flagged_by_4a=[c for c in cells if cells[c]['failed_judge_paths_4a']], flagged_by_4b=[c for c in cells if cells[c]['failed_judge_paths_4b']],
                             flagged_D1=d1n, flagged_D2=d2n, D2_2_a_condition=(d1n - d2n) >= 3, all_36_flagged=len(flag) == 36))


def run(cap, sha_ok=True, **kw):
    h = hashlib.sha256(json.dumps(cap, ensure_ascii=False).encode()).hexdigest()
    args = dict(ref=REF, definitions_src=DEFS, window=WIN, git_order=(True, 'ok')); args.update(kw)
    return SC.check(cap, h, h if sha_ok else 'x' * 64, **args)


def st(R, item): return [r[1] for r in R.rows if r[0] == item][0]


class T(unittest.TestCase):
    def test_all_pass(self):
        R, S = run(build()); self.assertEqual(R.n('不過'), 0, R.rows); self.assertEqual(R.n('提問'), 0); self.assertEqual(S['n_flagged'], 0)

    def test_structure(self):
        self.assertEqual(len(SC.CELLS), 36); self.assertEqual(len(SC.ALL_PATHS), 20); self.assertEqual(len(SC.JUDGE_PATHS), 12); self.assertIn('200萬|+0', SC.JUDGE_PATHS); self.assertNotIn('150萬|+0', SC.JUDGE_PATHS)

    def test_flag_consistent_when_cells_fail(self):
        ov = {('A1-B1-C3-D1', '200萬|+0'): dict(m3=0.5), ('A1-B1-C2-D1', '300萬|+1'): dict(b=0.7), ('A1-B1-C1-D1', '500萬|+2'): dict(s9=0.5), ('A2-B1-C3-D2', '100萬|+0'): dict(m3=0.1), ('A2-B1-C3-D2', '150萬|+0'): dict(m3=0.1)}
        R, S = run(build(ov)); self.assertEqual(R.n('不過'), 0, R.rows)
        self.assertEqual(S['n_flagged'], 3); self.assertEqual((S['flagged_D1'], S['flagged_D2']), (3, 0)); self.assertTrue(S['D2_2_a']); self.assertEqual(S['n100_cells'], 1)

    def test_thresholds_inclusive(self):
        c = build({('A1-B1-C3-D1', '200萬|+0'): dict(m3=0.6, s3=2 / 3, a=0.8, b=0.8, s9=2 / 3)}); R, S = run(c); self.assertEqual(R.n('不過'), 0); self.assertEqual(S['n_flagged'], 0)
        c = build({('A1-B1-C3-D1', '200萬|+0'): dict(s3=0.66)}); R, S = run(c); self.assertEqual(S['n_flagged'], 1)

    def test_4a_over_one_allowed_4b_not(self):
        c = build({('A1-B1-C3-D2', '200萬|+0'): dict(a=4.0)}); R, _ = run(c); self.assertEqual(st(R, '數值範圍'), '過')
        c = build(); c['cells']['A1-B1-C3-D2']['paths']['200萬|+0']['#4b_in_list']['median'] = 1.2; R, _ = run(c); self.assertEqual(st(R, '數值範圍'), '不過')

    def test_tampered_pass_flag(self):
        c = build({('A1-B1-C3-D1', '200萬|+0'): dict(m3=0.5)}); c['cells']['A1-B1-C3-D1']['paths']['200萬|+0']['#3_pass'] = True
        R, _ = run(c); self.assertEqual(st(R, '#3 #4 #9 過關旗標重算'), '不過')

    def test_tampered_cell_flag_and_summary(self):
        c = build({('A1-B1-C3-D1', '200萬|+0'): dict(m3=0.5)}); c['cells']['A1-B1-C3-D1']['capacity_unexecutable'] = False
        R, _ = run(c); self.assertEqual(st(R, '#3 #4 #9 過關旗標重算'), '不過')
        c = build({('A1-B1-C3-D1', '200萬|+0'): dict(m3=0.5)}); c['summary']['n_flagged'] = 0; R, _ = run(c); self.assertEqual(st(R, 'summary 重算'), '不過')

    def test_4_needs_both(self):
        c = build({('A1-B1-C3-D2', '200萬|+0'): dict(a=1.5, b=0.4)}); R, S = run(c); self.assertEqual(R.n('不過'), 0); self.assertEqual(S['flagged'], ['A1-B1-C3-D2'])
        c['cells']['A1-B1-C3-D2']['paths']['200萬|+0']['#4_pass'] = True; R, _ = run(c); self.assertEqual(st(R, '#3 #4 #9 過關旗標重算'), '不過')

    def test_100w_150w_do_not_flag(self):
        c = build({('A1-B1-C3-D1', '100萬|+0'): dict(m3=0.1), ('A1-B1-C3-D1', '150萬|+3'): dict(m3=0.1)}); R, S = run(c); self.assertEqual(S['n_flagged'], 0)
        c['cells']['A1-B1-C3-D1']['capacity_unexecutable'] = True; R, _ = run(c); self.assertEqual(st(R, '#3 #4 #9 過關旗標重算'), '不過')

    def test_file_checks(self):
        c = build(); c['dry'] = True; self.assertEqual(st(run(c)[0], 'F1'), '不過')
        self.assertEqual(st(run(build(), sha_ok=False)[0], 'F2'), '不過')
        c = build(); c['provenance']['CODE_sha256'] = 'z' * 64; self.assertEqual(st(run(c)[0], 'F3'), '不過')
        c = build(); del c['cells']['A1-B1-C3-D1']; self.assertEqual(st(run(c)[0], 'F4'), '不過')
        c = build(); del c['cells']['A1-B1-C3-D1']['paths']['500萬|+3']; self.assertEqual(st(run(c)[0], 'F4'), '不過')
        c = build(); c['window'] = ['2008-01-02', '2026-10-22']; self.assertEqual(st(run(c)[0], 'F4'), '不過')
        c = build(); c['cells']['A1-B1-C3-D1']['paths']['200萬|+0']['nav_end'] = 1.0; self.assertEqual(st(run(c)[0], 'F5'), '不過')
        c = build(); c['summary']['top'] = '2330'; self.assertEqual(st(run(c)[0], 'F5'), '不過')
        self.assertEqual(st(run(build(), git_order=(False, 'x'))[0], 'F6'), '不過'); self.assertEqual(st(run(build(), git_order=None)[0], 'F6'), '提問')
        self.assertEqual(st(run(build(), definitions_src='別的')[0], 'F7'), '不過')

    def test_missing_and_range(self):
        c = build(); del c['cells']['A1-B1-C3-D1']['paths']['200萬|+0']['#3_fill_ratio']['seg1']; self.assertEqual(st(run(c)[0], '必報欄位'), '不過')
        c = build(); del c['cells']['A1-B1-C3-D1']['paths']['200萬|+0']['excluded_from_3']['noslot']; self.assertEqual(st(run(c)[0], '必報欄位'), '不過')
        c = build(); del c['summary']['flagged_D1']; self.assertEqual(st(run(c)[0], 'summary 重算'), '不過')
        c = build(); c['cells']['A1-B1-C3-D1']['paths']['200萬|+0']['#3_fill_ratio']['all']['min'] = 1.3; self.assertEqual(st(run(c)[0], '數值範圍'), '不過')
        c = build(); c['cells']['A1-B1-C3-D1']['paths']['200萬|+0']['#7_limits']['blk_limup'] = -1; self.assertEqual(st(run(c)[0], '數值範圍'), '不過')
        c = build(); c['definitions'] = '全期 10%'; R, _ = run(c, definitions_src='全期 10%'); self.assertEqual(st(R, '#7 漲跌停幅度'), '不過')

    def test_empty_path(self):
        c = build({('A1-B1-C3-D1', '200萬|+0'): dict(empty=True)}); R, S = run(c); self.assertEqual(R.n('不過'), 0, R.rows); self.assertEqual(S['flagged'], ['A1-B1-C3-D1'])
        c['cells']['A1-B1-C3-D1']['paths']['200萬|+0']['#3_pass'] = True; R, _ = run(c); self.assertEqual(st(R, '空路徑'), '不過')

    def test_all_36_flagged_still_valid_file(self):
        ov = {(c, '200萬|+0'): dict(m3=0.1) for c in SC.CELLS}; R, S = run(build(ov)); self.assertEqual(R.n('不過'), 0); self.assertTrue(S['all36'])

    def test_draft_words(self):
        R, S = run(build()); t = SC.draft(R, S, 'a' * 64, REF, 'b' * 64, '2026-12-25')
        self.assertIn('簽核：通過', t); self.assertIn('職位：交易研究員', t); self.assertIn('a' * 64, t)
        c = build(); c['dry'] = True; R, S = run(c); t = SC.draft(R, S, 'a' * 64, REF, 'b' * 64, '2026-12-25')
        self.assertIn('簽核：不通過', t); self.assertNotIn('簽核：通過', t)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            c = build(); c['PREREG_sha256'] = hashlib.sha256(b'P').hexdigest(); c['PERIODS_sha256'] = hashlib.sha256(b'DEV_START=2008-01-02\nDEV_END=2018-12-28\n').hexdigest()
            c['provenance'] = dict(CODE_sha256=hashlib.sha256(b'C').hexdigest(), DEPS_sha256=hashlib.sha256(b'D').hexdigest())
            for f, b in (('PREREG.txt', b'P'), ('PERIODS.txt', b'DEV_START=2008-01-02\nDEV_END=2018-12-28\n'), ('CODE.sha256', b'C'), ('DEPS.sha256', b'D')): open(os.path.join(d, f), 'wb').write(b)
            open(os.path.join(d, 'capcheck.py'), 'w', encoding='utf-8').write('"""' + DEFS + '"""\nimport nothing_that_exists\n')
            raw = json.dumps(c, ensure_ascii=False).encode(); open(os.path.join(d, 'CAPCHECK.json'), 'wb').write(raw)
            open(os.path.join(d, 'CAPCHECK.sha256'), 'w').write(hashlib.sha256(raw).hexdigest() + '  CAPCHECK.json\n')
            out = os.path.join(d, 'draft.txt'); rc = SC.main(['--ref-dir', d, '--out', out, '--no-git', '--date', '2026-12-25'])
            self.assertEqual(rc, 0); t = open(out, encoding='utf-8').read(); self.assertIn('簽核：通過', t); self.assertIn('提問', t)     # F6 沒查 git → 提問


if __name__ == '__main__':
    unittest.main(verbosity=1)
