#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""signoff_check_full.py 的單元測試（欄位對齊 capcheck_full.py v3）：全部用自造的假容量檔，不讀真的 CAPCHECK_FULL.json，不跑容量檢核。
  python3 -I -B test_signoff_check_full.py"""
import contextlib, hashlib, importlib.util, io, json, os, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sp = importlib.util.spec_from_file_location('scf', os.path.join(HERE, 'signoff_check_full.py')); F = importlib.util.module_from_spec(sp); sp.loader.exec_module(F)
DEFS = '假檔頭：2015-06-01 前 7%、2008-10-13～10-24 跌幅 3.5%'; REF = dict(PREREG='p' * 64, CODE='c' * 64)
ND = {'pre_2020_10_26': 150, 'from_2020_10_26': 70, 'y2008_2012': 58, 'y2013_2018': 70, 'y2019_2026': 92}


def s3(m, sh, n): return dict(median=m, min=0.2, share_ge60=sh, n_days=n)
def ab(a, b, n): return dict(A=dict(median=a, min=0.5, n=n), B=dict(median=b, min=0.5, n=n, n_nan=0), pass_A=bool(n and a >= 0.8), pass_B=bool(n and b >= 0.8))


def path(d1, m3=0.9, sh3=0.9, pre=0.85, pre_sh=0.9, post=1.0, post_sh=1.0, a=1.1, b=1.0, pre_b=1.0, post_b=1.0, s9=1.0, n9=150, empty=False, nd=None):
    if empty:
        return {'#3_pass': False, '#4_pass': False, '#4a_pass': False, '#4b_pass': False, '#9_pass': not d1, 'n_buy_attempts': 0, 'excluded_from_3': dict(noslot=0, noopen=0, limup=0)}
    nd = nd or ND; seg3 = {e: s3(pre if e == 'pre_2020_10_26' else post if e == 'from_2020_10_26' else m3, pre_sh if e == 'pre_2020_10_26' else post_sh if e == 'from_2020_10_26' else sh3, nd[e]) for e in F.SEGS}
    seg4 = {e: ab(a, pre_b if e == 'pre_2020_10_26' else post_b if e == 'from_2020_10_26' else b, nd[e]) for e in F.SEGS}
    r3 = s3(m3, sh3, nd['pre_2020_10_26'] + nd['from_2020_10_26'])
    ok3 = lambda x: bool(x['n_days'] and x['median'] >= 0.6 and x['share_ge60'] >= 2 / 3)
    p = {'#1_target_per_stock': dict(min=1.0, median=2.0, c_account_ratio_median=0.5, c_account_ratio_min=0.1), '#2_lot_value': dict(median=1.0, p75=2.0, p90=3.0),
         '#3_fill_ratio': r3, '#3_by_segment': seg3, '#3_pass': ok3(r3),
         '#4_held_over_nominal': dict(median=a, min=0.5, n=220), '#4b_in_list': dict(median=b, min=0.5, n=215, n_months_offlist_full_not_counted=5), '#4_by_segment': seg4,
         '#4a_pass': a >= 0.8, '#4b_pass': b >= 0.8, '#4_pass': a >= 0.8 and b >= 0.8,
         '#5_amt_lt_10m_share': {e: 0.05 for e in F.ALLSEG}, '#6_participation': {e: dict(share_amt_over_1pct=0.3, share_amt_over_0_34pct=0.6, n_buys=10) for e in F.ALLSEG},
         '#7_limits': dict(blk_limup=3, sell_defer_limdn=2, sell_defer_noopen=1, max_defer_days=4, q4_2008_deferred_sells=1, q4_2008_max_defer_days=4),
         '#8_disposal_hits': 2, '#8_full_delivery': '未排除（倉庫無歷史名單）', '#11_min_fee': dict(n_lt_50125=5, n_lt_23392=1, fee_share_28=0.0001, fee_share_60=0.00002),
         'n_buy_attempts': 300, 'n_exec_days': 220, 'excluded_from_3': dict(noslot=7, noopen=1, limup=3),
         'pre_era_alone': {'#3_pass': ok3(seg3['pre_2020_10_26']), '#4_pass': bool(seg4['pre_2020_10_26']['pass_A'] and seg4['pre_2020_10_26']['pass_B'])},
         'post_era_alone': {'#3_pass': ok3(seg3['from_2020_10_26']), '#4_pass': bool(seg4['from_2020_10_26']['pass_A'] and seg4['from_2020_10_26']['pass_B'])},
         '#E50_near0_share': {e: dict(share=0.0 if d1 else 0.4, n_days=10) for e in F.ALLSEG}}
    if d1: p.update({'#9_e50_lot_share': s9, '#9_n_days_pre_oddlot': n9, '#9_pass': bool(n9 and s9 >= 2 / 3)})
    else: p['#9_pass'] = True
    return p


def build(over=None):
    over = over or {}; cells = {}; jp = F.JUDGE_PATHS
    okp = lambda p: p['#3_pass'] and p['#4_pass'] and p['#9_pass']
    al = lambda p, f: 'pre_era_alone' in p and not (p[f]['#3_pass'] and p[f]['#4_pass'])
    for c in F.CELLS:
        d1 = c.endswith('D1'); pv = {k: path(d1, **over.get((c, k), {})) for k in F.ALL_PATHS}; fail = [k for k in jp if not okp(pv[k])]
        cells[c] = dict(gid=0, paths=pv, capacity_unexecutable=bool(fail), failed_judge_paths=fail, failed_by={k: [q for q in jp if not pv[q][f'{k}_pass']] for k in F.FB},
                        note_100w_fail=[k for k in pv if k.startswith('100萬') and not okp(pv[k])],
                        note_pre_era_alone_fail=[q for q in jp if okp(pv[q]) and al(pv[q], 'pre_era_alone')], note_post_era_alone_fail=[q for q in jp if okp(pv[q]) and al(pv[q], 'post_era_alone')])
    flag = [c for c in cells if cells[c]['capacity_unexecutable']]; n1 = sum(c.endswith('D1') for c in flag); n2 = sum(c.endswith('D2') for c in flag)
    return dict(PREREG_sha256=REF['PREREG'], dry=False, div='DIV-U1', window=list(F.WINDOW), definitions=DEFS, n_e50raw_pre2015=1700,
                odd_lot=dict(boundary='2020-10-26', engine_cslib_ODD_DATE='2020-10-26', rule='x', cost=dict(oddx=0)),
                hashes=dict(e50raw_series_file='series/capcheck_full_e50raw.csv', e50raw_series_sha256='s' * 64, e50raw_to_2018_12_28_sha256=F.E50_TO_2018_SHA, early_daily_files_sha256_of_list=F.EARLY_LIST_SHA,
                            n_early_files=131, e50_ohlc_sha256='o' * 64, disposal_sha256='d' * 64, R2008_DEPS_sha256='e' * 64),
                provenance=dict(CODE_sha256=REF['CODE']), note_1='x', cells=cells,
                summary=dict(n_flagged=len(flag), flagged=flag, flagged_by={k: [c for c in cells if cells[c]['failed_by'][k]] for k in F.FB}, flagged_D1=n1, flagged_D2=n2, D2_2_a_condition=(n1 - n2) >= 3,
                             n_cells_with_pre_era_alone_fail=sum(bool(cells[c]['note_pre_era_alone_fail']) for c in cells), n_cells_with_post_era_alone_fail=sum(bool(cells[c]['note_post_era_alone_fail']) for c in cells),
                             all_36_flagged=len(flag) == 36, all_36_flagged_rule='x'))


def run(cap, **kw):
    h = hashlib.sha256(json.dumps(cap, ensure_ascii=False).encode()).hexdigest()
    args = dict(ref=REF, definitions_src=DEFS, git_order=(True, 'ok'), runlog={'CAPCHECK_FULL.json': h, 'CAPCHECK_FULL.sha256': 'f' * 64, 'capcheck_full_e50raw.csv': 's' * 64}, sha_file_sha='f' * 64); args.update(kw)
    return F.check(cap, h, h, **args)


def st(R, item): return [r[1] for r in R.rows if r[0] == item][0]
P0 = ('A1-B1-C3-D1', '200萬|+0'); P2 = ('A1-B1-C3-D2', '200萬|+0')
def pth(c, key=P0): return c['cells'][key[0]]['paths'][key[1]]


class T(unittest.TestCase):
    def test_clean(self):
        R, S = run(build()); self.assertEqual((R.n('不過'), R.n('提問')), (0, 0), R.rows); self.assertEqual(S['n_flagged'], 0)
        t = F.draft(R, S, 'a' * 64, REF, 'b' * 64, 'd'); self.assertIn('簽核：通過', t); self.assertIn('職位：交易研究員', t); self.assertIn('a' * 64, t)

    def test_flags_and_failed_by(self):
        ov = {P0: dict(m3=0.5), ('A1-B1-C2-D1', '300萬|+1'): dict(b=0.7), ('A1-B1-C1-D1', '500萬|+2'): dict(s9=0.5), ('A2-B1-C3-D2', '100萬|+0'): dict(m3=0.1), ('A2-B1-C3-D2', '150萬|+0'): dict(m3=0.1)}
        R, S = run(build(ov)); self.assertEqual(R.n('不過'), 0, R.rows)
        self.assertEqual(S['n_flagged'], 3); self.assertEqual(S['flagged_by'], {'#3': 1, '#4a': 0, '#4b': 1, '#9': 1}); self.assertTrue(S['D2_2_a']); self.assertEqual(S['n100_cells'], 1)
        t = F.draft(R, S, 'a' * 64, REF, 'b' * 64, 'd'); self.assertIn('簽核：通過', t)          # 有格被標，檔案正確照樣簽

    def test_thresholds_inclusive(self):
        R, S = run(build({P0: dict(m3=0.6, sh3=2 / 3, a=0.8, b=0.8, s9=2 / 3)})); self.assertEqual((R.n('不過'), S['n_flagged']), (0, 0), R.rows)
        R, S = run(build({P0: dict(sh3=0.66)})); self.assertEqual(S['n_flagged'], 1)

    def test_9_only_pre_oddlot(self):
        R, S = run(build({P0: dict(n9=0)})); self.assertEqual(S['flagged'], ['A1-B1-C3-D1'])
        c = build(); pth(c)['#9_n_days_pre_oddlot'] = 0; self.assertEqual(st(run(c)[0], '過關旗標重算'), '不過')
        c = build(); del pth(c)['#9_n_days_pre_oddlot']; self.assertEqual(st(run(c)[0], '必報欄位'), '不過')

    def test_era_alone_disclosure_both_directions(self):
        R, S = run(build({P0: dict(pre=0.5), P2: dict(post_sh=0.5), ('A2-B1-C3-D2', '300萬|+0'): dict(post_b=0.5)})); self.assertEqual((R.n('不過'), S['n_flagged']), (0, 0), R.rows)
        self.assertEqual(S['pre_cells'], ['A1-B1-C3-D1']); self.assertEqual(sorted(S['post_cells']), ['A1-B1-C3-D2', 'A2-B1-C3-D2'])
        c = build({P0: dict(pre=0.5)}); c['cells'][P0[0]]['note_pre_era_alone_fail'] = []; self.assertEqual(st(run(c)[0], '過關旗標重算'), '不過')
        c = build({P0: dict(pre=0.5)}); pth(c)['pre_era_alone']['#3_pass'] = True; self.assertEqual(st(run(c)[0], '過關旗標重算'), '不過')
        c = build({P0: dict(pre=0.5)}); c['summary']['n_cells_with_pre_era_alone_fail'] = 0; self.assertEqual(st(run(c)[0], 'summary 重算'), '不過')
        c = build(); pth(c)['#4_by_segment']['from_2020_10_26']['pass_B'] = False; self.assertEqual(st(run(c)[0], '過關旗標重算'), '不過')

    def test_era_alone_not_noted_when_cell_path_fails(self):
        R, S = run(build({P0: dict(m3=0.5, pre=0.5)})); self.assertEqual(R.n('不過'), 0, R.rows); self.assertEqual(S['pre_cells'], [])

    def test_zero_day_era_is_question(self):
        nd = dict(ND, from_2020_10_26=0, y2019_2026=22); R, S = run(build({P0: dict(nd=nd)})); self.assertEqual(R.n('不過'), 0, R.rows); self.assertEqual(st(R, '時代沒有執行日'), '提問')
        t = F.draft(R, S, 'a' * 64, REF, 'b' * 64, 'd'); self.assertNotIn('簽核：通過', t)

    def test_segments(self):
        c = build(); del pth(c)['#3_by_segment']['y2019_2026']; self.assertEqual(st(run(c)[0], '必報欄位'), '不過')
        c = build(); pth(c)['#3_by_segment']['pre_2020_10_26']['n_days'] = 10; self.assertEqual(st(run(c)[0], '#3 分段日數'), '不過')
        c = build(); pth(c)['#3_by_segment']['y2013_2018']['n_days'] = 1; self.assertEqual(st(run(c)[0], '#3 分段日數'), '不過')
        c = build(); del pth(c)['#4_by_segment']['pre_2020_10_26']; self.assertEqual(st(run(c)[0], '必報欄位'), '不過')
        c = build(); del pth(c)['#6_participation']['y2019_2026']; self.assertEqual(st(run(c)[0], '必報欄位'), '不過')
        c = build(); del pth(c)['#3_fill_ratio']['min']; self.assertEqual(st(run(c)[0], '必報欄位'), '不過')

    def test_report_only_items_required(self):
        for f in ('#1_target_per_stock', '#2_lot_value', '#5_amt_lt_10m_share', '#6_participation', '#7_limits', '#8_disposal_hits', '#11_min_fee', '#E50_near0_share', 'excluded_from_3'):
            c = build(); del pth(c)[f]; self.assertEqual(st(run(c)[0], '必報欄位'), '不過', f)
        c = build(); del pth(c, P2)['#E50_near0_share']['y2019_2026']; self.assertEqual(st(run(c)[0], '必報欄位'), '不過')
        c = build(); pth(c, P2)['#E50_near0_share']['all']['share'] = 1.5; self.assertEqual(st(run(c)[0], '數值範圍'), '不過')

    def test_tamper(self):
        c = build({P0: dict(m3=0.5)}); pth(c)['#3_pass'] = True; self.assertEqual(st(run(c)[0], '過關旗標重算'), '不過')
        c = build({P0: dict(m3=0.5)}); c['cells'][P0[0]]['failed_by']['#3'] = []; self.assertEqual(st(run(c)[0], '過關旗標重算'), '不過')
        c = build({P0: dict(m3=0.5)}); c['summary']['flagged_by']['#3'] = []; self.assertEqual(st(run(c)[0], 'summary 重算'), '不過')
        c = build({P0: dict(m3=0.5)}); c['cells'][P0[0]]['capacity_unexecutable'] = False; self.assertEqual(st(run(c)[0], '過關旗標重算'), '不過')
        c = build(); c['summary']['D2_2_a_condition'] = True; self.assertEqual(st(run(c)[0], 'summary 重算'), '不過')
        c = build({('A1-B1-C3-D1', '100萬|+0'): dict(m3=0.1)}); c['cells']['A1-B1-C3-D1']['capacity_unexecutable'] = True; self.assertEqual(st(run(c)[0], '過關旗標重算'), '不過')

    def test_file_checks(self):
        c = build(); c['dry'] = True; self.assertEqual(st(run(c)[0], 'F1'), '不過')
        c = build(); c['window'] = ['2008-01-02', '2018-12-28']; self.assertEqual(st(run(c)[0], 'F4'), '不過')
        c = build(); c['provenance']['CODE_sha256'] = 'z' * 64; self.assertEqual(st(run(c)[0], 'F3'), '不過')
        c = build(); pth(c)['cagr'] = 0.1; self.assertEqual(st(run(c)[0], 'F5'), '不過')
        self.assertEqual(st(run(build(), definitions_src='別的')[0], 'F7'), '不過'); self.assertEqual(st(run(build(), git_order=None)[0], 'F6'), '提問')
        self.assertEqual(st(run(build(), runlog=None)[0], 'F8'), '提問'); self.assertEqual(st(run(build(), runlog={'CAPCHECK_FULL.json': 'x'})[0], 'F8'), '不過')
        self.assertEqual(st(run(build(), sha_file_sha='q' * 64)[0], 'F8'), '不過')
        c = build(); c['hashes']['e50raw_to_2018_12_28_sha256'] = 'x' * 64; self.assertEqual(st(run(c)[0], 'F9'), '不過')
        c = build(); del c['hashes']['early_daily_files_sha256_of_list']; self.assertEqual(st(run(c)[0], 'F9'), '不過')
        c = build(); c['odd_lot']['engine_cslib_ODD_DATE'] = '2020-10-27'; self.assertEqual(st(run(c)[0], 'F10'), '不過')
        c = build(); pth(c, P2)['#4_held_over_nominal']['median'] = 3.0; self.assertEqual(st(run(c)[0], '數值範圍'), '過')
        c = build(); pth(c, P2)['#3_fill_ratio']['median'] = 1.2; self.assertEqual(st(run(c)[0], '數值範圍'), '不過')
        c = build(); c['definitions'] = '沒寫幅度'; R, _ = run(c, definitions_src='沒寫幅度'); self.assertEqual(st(R, '#7 漲跌停幅度'), '提問')

    def test_empty_path(self):
        R, S = run(build({P0: dict(empty=True)})); self.assertEqual(R.n('不過'), 0, R.rows); self.assertEqual(S['flagged'], ['A1-B1-C3-D1']); self.assertEqual(S['n_empty'], 1)
        c = build({P0: dict(empty=True)}); pth(c)['#3_pass'] = True; self.assertEqual(st(run(c)[0], '過關旗標重算'), '不過')

    def test_all_36_flagged_still_valid_file(self):
        R, S = run(build({(c, '200萬|+0'): dict(m3=0.1) for c in F.CELLS})); self.assertEqual(R.n('不過'), 0, R.rows); self.assertTrue(S['all36'])

    def test_draft_never_passes_with_fail_or_question(self):
        c = build(); c['dry'] = True; R, S = run(c); t = F.draft(R, S, 'a' * 64, REF, 'b' * 64, 'd'); self.assertIn('簽核：不通過', t); self.assertNotIn('簽核：通過', t)
        R, S = run(build(), runlog=None); t = F.draft(R, S, 'a' * 64, REF, 'b' * 64, 'd'); self.assertNotIn('簽核：通過', t)

    def test_cli_and_runlog(self):
        with tempfile.TemporaryDirectory() as d:
            c = build(); c['PREREG_sha256'] = hashlib.sha256(b'P').hexdigest(); c['provenance'] = dict(CODE_sha256=hashlib.sha256(b'C').hexdigest())
            open(os.path.join(d, 'PREREG.txt'), 'wb').write(b'P'); open(os.path.join(d, 'CODE.sha256'), 'wb').write(b'C')
            open(os.path.join(d, 'capcheck_full.py'), 'w', encoding='utf-8').write('"""' + DEFS + '"""\nimport nothing_that_exists\n')
            raw = json.dumps(c, ensure_ascii=False).encode(); open(os.path.join(d, 'CAPCHECK_FULL.json'), 'wb').write(raw); h = hashlib.sha256(raw).hexdigest()
            shatxt = (h + '  CAPCHECK_FULL.json\n').encode(); open(os.path.join(d, 'CAPCHECK_FULL.sha256'), 'wb').write(shatxt)
            with open(os.path.join(d, 'RUN_LOG.jsonl'), 'w', encoding='utf-8') as fh:
                fh.write(json.dumps(dict(step='capcheck_full', event='start')) + '\n')
                fh.write(json.dumps(dict(step='capcheck_full', event='end', outputs={'CAPCHECK_FULL.json': h, 'CAPCHECK_FULL.sha256': hashlib.sha256(shatxt).hexdigest(), 'capcheck_full_e50raw.csv': 's' * 64})) + '\n')
            out = os.path.join(d, 'draft.txt')
            with contextlib.redirect_stdout(io.StringIO()) as buf: rc = F.main(['--ref-dir', d, '--out', out, '--no-git', '--date', '2026-12-25'])
            self.assertEqual(rc, 0); self.assertIn('[過] F8', buf.getvalue()); self.assertIn('[提問] F6', buf.getvalue()); self.assertNotIn('簽核：通過', open(out, encoding='utf-8').read())

    def test_commit_order_rule(self):
        cap = [['ccc', '300'], ['bbb', '200']]                                      # 容量檔第一次 commit＝bbb（時間 200）
        ok = {'capcheck_full.py': [['a1', '100']], 'CODE.sha256': [['a2', '150']], 'PREREG.txt': [['a2', '150']]}
        self.assertTrue(F.order_verdict(ok, cap)[0])
        self.assertFalse(F.order_verdict(dict(ok, **{'CODE.sha256': [['z', '250']]}), cap)[0])        # 定版晚於容量結果
        self.assertFalse(F.order_verdict(dict(ok, **{'PREREG.txt': [['bbb', '200']]}), cap)[0])       # 同一個 commit
        self.assertFalse(F.order_verdict(dict(ok, **{'capcheck_full.py': []}), cap)[0])               # 沒有紀錄
        self.assertEqual(set(F.LOCKED_BEFORE), {'capcheck_full.py', 'CODE.sha256', 'PREREG.txt'})

    def test_old_checker_untouched(self):
        p = os.path.join(HERE, '..', 'r2008_capcheck', 'signoff_check.py')
        self.assertEqual(hashlib.sha256(open(p, 'rb').read()).hexdigest(), 'c584622d540ca2dc4b08b31a1ae7a358386fa6f67649d813f0eb137587d1a931')


if __name__ == '__main__':
    unittest.main(verbosity=1)
