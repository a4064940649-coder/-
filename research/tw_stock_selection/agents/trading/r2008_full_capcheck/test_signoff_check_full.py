#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""signoff_check_full.py 的單元測試：全部用自造的假容量檔，不讀真的 CAPCHECK_FULL.json。  python3 -I -B test_signoff_check_full.py"""
import hashlib, importlib.util, json, os, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sp = importlib.util.spec_from_file_location('scf', os.path.join(HERE, 'signoff_check_full.py')); F = importlib.util.module_from_spec(sp); sp.loader.exec_module(F)
DEFS = '假檔頭'; REF = dict(PREREG='p' * 64, CODE='c' * 64)


def path(d1, m3=0.9, s3=0.9, pre=0.85, a=1.1, b=1.0, s9=1.0, n9=150, seg4=False, extra=False):
    p = {'#3_fill_ratio': dict(median=m3, share_ge60=s3, n_days=220), '#3_pass': m3 >= 0.6 and s3 >= 2 / 3,
         '#3_by_oddlot_era': {'pre_2020_10_26': dict(median=pre, n_days=150), 'from_2020_10_26': dict(median=1.0, n_days=70)},
         '#4_held_over_nominal': dict(median=a, min=0.5, n=220), '#4b_in_list': dict(median=b, min=0.5, n=215, n_months_offlist_full_not_counted=5),
         '#4a_pass': a >= 0.8, '#4b_pass': b >= 0.8, '#4_pass': a >= 0.8 and b >= 0.8}
    if d1: p.update({'#9_e50_lot_share': s9, '#9_n_days_pre_oddlot': n9, '#9_pass': bool(n9 and s9 >= 2 / 3)})
    else: p['#9_pass'] = True
    if seg4: p['#4_by_oddlot_era'] = {}
    if extra:
        for f in F.NOT_REPORTED: p[f] = {}
    return p


def build(over=None, **common):
    over = over or {}; cells = {}
    for c in F.CELLS:
        d1 = c.endswith('D1'); pv = {k: path(d1, **{**common, **over.get((c, k), {})}) for k in F.ALL_PATHS}
        okp = lambda p: p['#3_pass'] and p['#4_pass'] and p['#9_pass']
        jp = F.JUDGE_PATHS; fail = [k for k in jp if not okp(pv[k])]
        cells[c] = dict(gid=0, paths=pv, capacity_unexecutable=bool(fail), failed_judge_paths=fail, failed_by={k: [q for q in jp if not pv[q][f'{k}_pass']] for k in F.FB},
                        note_100w_fail=[k for k in pv if k.startswith('100萬') and not okp(pv[k])])
    flag = [c for c in cells if cells[c]['capacity_unexecutable']]
    return dict(PREREG_sha256=REF['PREREG'], dry=False, div='DIV-U1', window=list(F.WINDOW), definitions=DEFS, provenance=dict(CODE_sha256=REF['CODE']), e50raw_sha256='e' * 64, cells=cells,
                summary=dict(n_flagged=len(flag), flagged=flag, flagged_by={k: [c for c in cells if cells[c]['failed_by'][k]] for k in F.FB},
                             flagged_D1=sum(c.endswith('D1') for c in flag), flagged_D2=sum(c.endswith('D2') for c in flag), all_36_flagged=len(flag) == 36))


def run(cap, **kw):
    h = hashlib.sha256(json.dumps(cap, ensure_ascii=False).encode()).hexdigest()
    args = dict(ref=REF, definitions_src=DEFS, git_order=(True, 'ok')); args.update(kw)
    return F.check(cap, h, h, **args)


def st(R, item): return [r[1] for r in R.rows if r[0] == item][0]


class T(unittest.TestCase):
    def test_clean_file_as_program_writes_it(self):
        R, S = run(build()); self.assertEqual(R.n('不過'), 0, R.rows)
        self.assertEqual(st(R, '#4 分段'), '提問'); self.assertEqual(st(R, '只報告項目'), '提問'); self.assertEqual(R.n('提問'), 2); self.assertEqual(S['n_flagged'], 0)

    def test_all_clear_when_gaps_filled(self):
        R, S = run(build(seg4=True, extra=True)); self.assertEqual((R.n('不過'), R.n('提問')), (0, 0), R.rows)
        t = F.draft(R, S, 'a' * 64, REF, 'b' * 64, 'd'); self.assertIn('簽核：通過', t); self.assertIn('職位：交易研究員', t); self.assertIn('a' * 64, t)

    def test_draft_never_passes_with_open_questions(self):
        R, S = run(build()); t = F.draft(R, S, 'a' * 64, REF, 'b' * 64, 'd'); self.assertIn('簽核：不通過', t); self.assertNotIn('簽核：通過', t)

    def test_flags_and_failed_by(self):
        ov = {('A1-B1-C3-D1', '200萬|+0'): dict(m3=0.5), ('A1-B1-C2-D1', '300萬|+1'): dict(b=0.7), ('A1-B1-C1-D1', '500萬|+2'): dict(s9=0.5), ('A2-B1-C3-D2', '100萬|+0'): dict(m3=0.1)}
        R, S = run(build(ov, seg4=True, extra=True)); self.assertEqual(R.n('不過'), 0, R.rows)
        self.assertEqual(S['n_flagged'], 3); self.assertEqual(S['flagged_by'], {'#3': 1, '#4a': 0, '#4b': 1, '#9': 1}); self.assertTrue(S['D2_2_a']); self.assertEqual(S['n100_cells'], 1)

    def test_9_only_pre_oddlot(self):
        c = build({('A1-B1-C3-D1', '200萬|+0'): dict(n9=0)}); R, S = run(c); self.assertEqual(S['flagged'], ['A1-B1-C3-D1'])
        c = build(); c['cells']['A1-B1-C3-D1']['paths']['200萬|+0']['#9_n_days_pre_oddlot'] = 0; R, _ = run(c); self.assertEqual(st(R, '過關旗標重算'), '不過')
        c = build(); del c['cells']['A1-B1-C3-D1']['paths']['200萬|+0']['#9_n_days_pre_oddlot']; R, _ = run(c); self.assertEqual(st(R, '必報欄位（判定三項）'), '不過')

    def test_tamper(self):
        c = build({('A1-B1-C3-D1', '200萬|+0'): dict(m3=0.5)}); c['cells']['A1-B1-C3-D1']['paths']['200萬|+0']['#3_pass'] = True; self.assertEqual(st(run(c)[0], '過關旗標重算'), '不過')
        c = build({('A1-B1-C3-D1', '200萬|+0'): dict(m3=0.5)}); c['cells']['A1-B1-C3-D1']['failed_by']['#3'] = []; self.assertEqual(st(run(c)[0], '過關旗標重算'), '不過')
        c = build({('A1-B1-C3-D1', '200萬|+0'): dict(m3=0.5)}); c['summary']['flagged_by']['#3'] = []; self.assertEqual(st(run(c)[0], 'summary 重算'), '不過')
        c = build({('A1-B1-C3-D1', '200萬|+0'): dict(m3=0.5)}); c['cells']['A1-B1-C3-D1']['capacity_unexecutable'] = False; self.assertEqual(st(run(c)[0], '過關旗標重算'), '不過')

    def test_era_split(self):
        c = build(); del c['cells']['A1-B1-C3-D1']['paths']['200萬|+0']['#3_by_oddlot_era']['from_2020_10_26']; self.assertEqual(st(run(c)[0], '必報欄位（判定三項）'), '不過')
        c = build(); c['cells']['A1-B1-C3-D1']['paths']['200萬|+0']['#3_by_oddlot_era']['pre_2020_10_26']['n_days'] = 10; self.assertEqual(st(run(c)[0], '#3 兩段日數'), '不過')

    def test_masked_disclosure_does_not_change_flag(self):
        R, S = run(build({('A1-B1-C3-D1', '200萬|+0'): dict(pre=0.5)})); self.assertEqual(S['n_flagged'], 0); self.assertEqual(S['masked_cells'], ['A1-B1-C3-D1']); self.assertEqual(st(R, '過關旗標重算'), '過')

    def test_file_checks(self):
        c = build(); c['dry'] = True; self.assertEqual(st(run(c)[0], 'F1'), '不過')
        c = build(); c['window'] = ['2008-01-02', '2018-12-28']; self.assertEqual(st(run(c)[0], 'F4'), '不過')
        c = build(); c['provenance']['CODE_sha256'] = 'z' * 64; self.assertEqual(st(run(c)[0], 'F3'), '不過')
        c = build(); c['cells']['A1-B1-C3-D1']['paths']['200萬|+0']['cagr'] = 0.1; self.assertEqual(st(run(c)[0], 'F5'), '不過')
        self.assertEqual(st(run(build(), definitions_src='別的')[0], 'F7'), '不過'); self.assertEqual(st(run(build(), git_order=None)[0], 'F6'), '提問')
        c = build(); c['cells']['A1-B1-C3-D2']['paths']['200萬|+0']['#4_held_over_nominal']['median'] = 3.0; self.assertEqual(st(run(c)[0], '數值範圍'), '過')
        c = build(); c['cells']['A1-B1-C3-D2']['paths']['200萬|+0']['#3_fill_ratio']['median'] = 1.2; self.assertEqual(st(run(c)[0], '數值範圍'), '不過')

    def test_old_checker_untouched(self):
        p = os.path.join(HERE, '..', 'r2008_capcheck', 'signoff_check.py')
        self.assertEqual(hashlib.sha256(open(p, 'rb').read()).hexdigest(), 'c584622d540ca2dc4b08b31a1ae7a358386fa6f67649d813f0eb137587d1a931')


if __name__ == '__main__':
    unittest.main(verbosity=1)
