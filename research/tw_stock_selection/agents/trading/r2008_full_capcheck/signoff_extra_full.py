#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全期版簽核附帶統計（只讀 CAPCHECK_FULL.json；每條路徑的最小／中位／最大與計數，不加總、不讀報酬、不輸出 #1 的格間比較）。
  python3 -I -B signoff_extra_full.py > SIGNOFF_EXTRA_FULL_OUTPUT.txt
這支是看到容量檔之後才寫的，只做彙總，不參與過不過的判定（判定只用事前提交的 signoff_check_full.py）。"""
import json, os, importlib.util
H = os.path.dirname(os.path.abspath(__file__))
sp = importlib.util.spec_from_file_location('scf', os.path.join(H, 'signoff_check_full.py')); F = importlib.util.module_from_spec(sp); sp.loader.exec_module(F)
cap = json.load(open(os.path.join(F.REF_DEFAULT, 'CAPCHECK_FULL.json'), encoding='utf-8')); C = cap['cells']; J = F.JUDGE_PATHS
f3 = lambda x: '—' if x is None else '最小 %.3f／中位 %.3f／最大 %.3f' % x
g = lambda d, *ks: (g(d.get(ks[0]) or {}, *ks[1:]) if len(ks) > 1 else (d or {}).get(ks[0]))
def grp(name, keys, sel=lambda c: True):
    ps = [C[c]['paths'][k] for c in F.CELLS if sel(c) for k in keys]; ne = [p for p in ps if p.get('n_buy_attempts')]
    print(f'== {name}：{len(ps)} 條（空路徑 {len(ps) - len(ne)}）')
    print('  過關：#3 %d、#4a %d、#4b %d、#9 %d' % tuple(sum(bool(p[f'{k}_pass']) for p in ps) for k in ('#3', '#4a', '#4b', '#9')))
    print('  #3 中位數：全期', f3(F.rng([g(p, '#3_fill_ratio', 'median') for p in ne])), '；達 60% 日數占比', f3(F.rng([g(p, '#3_fill_ratio', 'share_ge60') for p in ne])), '；最小值', f3(F.rng([g(p, '#3_fill_ratio', 'min') for p in ne])))
    for e in F.SEGS:
        print(f'  #3 {e}：中位數', f3(F.rng([g(p, '#3_by_segment', e, 'median') for p in ne])), '；占比', f3(F.rng([g(p, '#3_by_segment', e, 'share_ge60') for p in ne])), '；日數', F.rng([g(p, '#3_by_segment', e, 'n_days') for p in ne]))
    print('  #4(A) 全期中位數', f3(F.rng([g(p, '#4_held_over_nominal', 'median') for p in ne])), '；#4(B)', f3(F.rng([g(p, '#4b_in_list', 'median') for p in ne])), '；(B) 有效月數', F.rng([g(p, '#4b_in_list', 'n') for p in ne]), '；(A) 月數', F.rng([g(p, '#4_held_over_nominal', 'n') for p in ne]))
    for e in F.ERA:
        print(f'  #4 {e}：(A)', f3(F.rng([g(p, '#4_by_segment', e, 'A', 'median') for p in ne])), '；(B)', f3(F.rng([g(p, '#4_by_segment', e, 'B', 'median') for p in ne])))
    for e in F.ALLSEG:
        print(f'  #6 {e}：超過 1%', f3(F.rng([g(p, '#6_participation', e, 'share_amt_over_1pct') for p in ne])), '；超過 0.34%', f3(F.rng([g(p, '#6_participation', e, 'share_amt_over_0_34pct') for p in ne])))
    for e in F.ALLSEG:
        v = [g(p, '#5_amt_lt_10m_share', e) for p in ne]
        print(f'  #5 {e}：', f3(F.rng(v)), '；超過 10% 的路徑', sum(1 for x in v if F.num(x) and x > 0.10))
    for e in F.ALLSEG:
        print(f'  0050 接近 0 {e}：', f3(F.rng([g(p, '#E50_near0_share', e, 'share') for p in ne])))
    print('  #9（2020-10-26 以前）占比', f3(F.rng([p.get('#9_e50_lot_share') for p in ne if '#9_e50_lot_share' in p])), '；可用日數', F.rng([p.get('#9_n_days_pre_oddlot') for p in ne if '#9_n_days_pre_oddlot' in p]))
    for k in ('blk_limup', 'sell_defer_limdn', 'sell_defer_noopen', 'max_defer_days', 'q4_2008_deferred_sells', 'q4_2008_max_defer_days'):
        print(f'  #7 {k}', F.rng([g(p, '#7_limits', k) for p in ne]))
    print('  #3 排除：名額已滿', F.rng([g(p, 'excluded_from_3', 'noslot') for p in ne]), '、無開盤價', F.rng([g(p, 'excluded_from_3', 'noopen') for p in ne]), '、開盤漲停', F.rng([g(p, 'excluded_from_3', 'limup') for p in ne]), '；進 #3 的買進嘗試', F.rng([p.get('n_buy_attempts') for p in ne]), '；執行日數', F.rng([p.get('n_exec_days') for p in ne]))
    print('  #8 處置命中', F.rng([p.get('#8_disposal_hits') for p in ne]), '；#11 < 50,125 元筆數', F.rng([g(p, '#11_min_fee', 'n_lt_50125') for p in ne]), '、< 23,392 元', F.rng([g(p, '#11_min_fee', 'n_lt_23392') for p in ne]), '；2.8 折占比', f3(F.rng([g(p, '#11_min_fee', 'fee_share_28') for p in ne])))
grp('判定路徑全部', J); grp('判定路徑 D1 格', J, lambda c: c.endswith('D1')); grp('判定路徑 D2 格', J, lambda c: c.endswith('D2'))
for cp in (200, 300, 500): grp(f'{cp} 萬路徑', [k for k in J if k.startswith(f'{cp}萬')])
P100 = [k for k in F.ALL_PATHS if k.startswith('100萬')]; P150 = [k for k in F.ALL_PATHS if k.startswith('150萬')]
grp('100 萬路徑（只報告）', P100); grp('150 萬路徑（只報告）', P150)
okp = lambda p: p['#3_pass'] and p['#4_pass'] and p['#9_pass']
print('== 100 萬不過而加註的格：', sum(bool(C[c]['note_100w_fail']) for c in C), '／36；D1', sum(bool(C[c]['note_100w_fail']) for c in C if c.endswith('D1')), '、D2', sum(bool(C[c]['note_100w_fail']) for c in C if c.endswith('D2')), '；不過的路徑數', sum(not okp(C[c]['paths'][k]) for c in C for k in P100), '／144；其中 #3', sum(not C[c]['paths'][k]['#3_pass'] for c in C for k in P100), '、#4a', sum(not C[c]['paths'][k]['#4a_pass'] for c in C for k in P100), '、#4b', sum(not C[c]['paths'][k]['#4b_pass'] for c in C for k in P100), '、#9', sum(not C[c]['paths'][k]['#9_pass'] for c in C for k in P100))
print('   150 萬不過的路徑數', sum(not okp(C[c]['paths'][k]) for c in C for k in P150), '／144')
for nm, fld in (('整股時代單獨看不過（全期過）', 'note_pre_era_alone_fail'), ('零股時代單獨看不過（全期過）', 'note_post_era_alone_fail')):
    cs = [c for c in F.CELLS if C[c][fld]]; n = sum(len(C[c][fld]) for c in cs)
    by3 = sum(1 for c in cs for k in C[c][fld] if not C[c]['paths'][k][fld.replace('note_', '').replace('_fail', '')]['#3_pass'])
    by4 = sum(1 for c in cs for k in C[c][fld] if not C[c]['paths'][k][fld.replace('note_', '').replace('_fail', '')]['#4_pass'])
    print(f'== {nm}：{len(cs)} 格、{n} 條判定路徑（因 #3：{by3} 條；因 #4：{by4} 條）；D1 {sum(c.endswith("D1") for c in cs)} 格、D2 {sum(c.endswith("D2") for c in cs)} 格')
    for c in cs: print('   ', c, C[c]['gid'], C[c][fld])
    caps = {cp: sum(1 for c in cs for k in C[c][fld] if k.startswith(f'{cp}萬')) for cp in (200, 300, 500)}; print('    依資金：', caps)
    det = [(c, k, g(C[c]['paths'][k], '#3_by_segment', 'pre_2020_10_26' if 'pre' in fld else 'from_2020_10_26')) for c in cs for k in C[c][fld]]
    print('    該時代 #3 中位數', f3(F.rng([d[2]['median'] for d in det])), '；占比', f3(F.rng([d[2]['share_ge60'] for d in det])), '；日數', F.rng([d[2]['n_days'] for d in det]))
lowB = [(c, k) for c in F.CELLS for k in F.ALL_PATHS if C[c]['paths'][k].get('n_buy_attempts') and C[c]['paths'][k]['#4b_in_list']['n'] < 0.5 * C[c]['paths'][k]['#4_held_over_nominal']['n']]
print('== (B) 有效月數不到 (A) 一半的路徑：', len(lowB), lowB[:10])
print('== summary', cap['summary']); print('== odd_lot', cap.get('odd_lot')); print('== hashes', cap.get('hashes')); print('== n_e50raw_pre2015', cap.get('n_e50raw_pre2015'), '；runtime_s', cap.get('runtime_s'))
