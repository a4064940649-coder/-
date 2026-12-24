#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""簽核附帶統計（只讀 CAPCHECK.json；只出比例與次數的彙總，不讀報酬；不輸出 #1 的格間比較）。  python3 -I -B signoff_extra.py > SIGNOFF_EXTRA_OUTPUT.txt"""
import json, os, importlib.util
H = os.path.dirname(os.path.abspath(__file__))
sp = importlib.util.spec_from_file_location('sc', os.path.join(H, 'signoff_check.py')); SC = importlib.util.module_from_spec(sp); sp.loader.exec_module(SC)
cap = json.load(open(os.path.join(SC.REF_DEFAULT, 'CAPCHECK.json'), encoding='utf-8')); cells = cap['cells']
J = SC.JUDGE_PATHS; P100 = [k for k in SC.ALL_PATHS if k.startswith('100萬')]; P150 = [k for k in SC.ALL_PATHS if k.startswith('150萬')]
def rng(vals):
    v = [x for x in vals if x is not None]; return (min(v), sorted(v)[len(v) // 2], max(v)) if v else None
f3 = lambda x: '—' if x is None else '最小 %.3f／中位 %.3f／最大 %.3f' % x
def grp(name, keys, sel=lambda c: True):
    ps = [cells[c]['paths'][k] for c in SC.CELLS if sel(c) for k in keys]
    ne = [p for p in ps if p.get('n_buy_attempts')]
    print(f'== {name}：{len(ps)} 條路徑（空路徑 {len(ps) - len(ne)}）')
    print('  #3 中位數          ', f3(rng([p['#3_fill_ratio']['all']['median'] for p in ne])))
    print('  #3 ≥60% 日數占比   ', f3(rng([p['#3_fill_ratio']['all']['share_ge60'] for p in ne])))
    print('  #3 2008～2012 中位數', f3(rng([p['#3_fill_ratio']['seg1']['median'] for p in ne])))
    print('  #3 2013～2018 中位數', f3(rng([p['#3_fill_ratio']['seg2']['median'] for p in ne])))
    print('  #3 2008～2012 ≥60% 占比', f3(rng([p['#3_fill_ratio']['seg1']['share_ge60'] for p in ne])))
    print('  #4(A) 中位數       ', f3(rng([p['#4_held_over_nominal']['median'] for p in ne])))
    print('  #4(B) 中位數       ', f3(rng([p['#4b_in_list']['median'] for p in ne])))
    print('  #5 全期            ', f3(rng([p['#5_amt_lt_10m_share']['all'] for p in ne])), '；>10% 的路徑數', sum(1 for p in ne if (p['#5_amt_lt_10m_share']['all'] or 0) > 0.10))
    print('  #5 2008～2012      ', f3(rng([p['#5_amt_lt_10m_share']['seg1'] for p in ne])), '；>10% 的路徑數', sum(1 for p in ne if (p['#5_amt_lt_10m_share']['seg1'] or 0) > 0.10))
    print('  #5 2013～2018      ', f3(rng([p['#5_amt_lt_10m_share']['seg2'] for p in ne])))
    print('  #6 超過 1% 金額占比 ', f3(rng([p['#6_participation']['share_amt_over_1pct'] for p in ne])))
    print('  #6 超過 0.34% 金額占比', f3(rng([p['#6_participation']['share_amt_over_0_34pct'] for p in ne])))
    print('  #9 D1 一張 0050 占比', f3(rng([p.get('#9_e50_lot_share') for p in ne if '#9_e50_lot_share' in p])))
    print('  #11 2.8 折手續費占比', f3(rng([p['#11_min_fee']['fee_share_28'] for p in ne])), '；6 折', f3(rng([p['#11_min_fee']['fee_share_60'] for p in ne])))
    print('  過關：#3 %d、#4a %d、#4b %d、#9 %d（共 %d 條）' % (sum(p['#3_pass'] for p in ps), sum(p['#4a_pass'] for p in ps), sum(p['#4b_pass'] for p in ps), sum(p['#9_pass'] for p in ps), len(ps)))
grp('判定路徑（200／300／500 萬）全部', J)
grp('判定路徑 D1 格', J, lambda c: c.endswith('D1')); grp('判定路徑 D2 格', J, lambda c: c.endswith('D2'))
for cp in (200, 300, 500): grp(f'{cp} 萬路徑', [k for k in J if k.startswith(f'{cp}萬')])
grp('100 萬路徑（只報告）', P100); grp('150 萬路徑（只報告）', P150)
print('== 100 萬路徑不過而加註的格：', sum(1 for c in cells.values() if c['note_100w_fail']), '／36；其中 D1', sum(1 for k, c in cells.items() if c['note_100w_fail'] and k.endswith('D1')), '、D2', sum(1 for k, c in cells.items() if c['note_100w_fail'] and k.endswith('D2')))
print('   100 萬路徑各項不過條數：#3', sum(not cells[c]['paths'][k]['#3_pass'] for c in cells for k in P100), '、#4a', sum(not cells[c]['paths'][k]['#4a_pass'] for c in cells for k in P100), '、#4b', sum(not cells[c]['paths'][k]['#4b_pass'] for c in cells for k in P100), '、#9', sum(not cells[c]['paths'][k]['#9_pass'] for c in cells for k in P100), '（共 144 條）')
print('   150 萬路徑不過條數（#3 或 #4 或 #9）：', sum(not (cells[c]['paths'][k]['#3_pass'] and cells[c]['paths'][k]['#4_pass'] and cells[c]['paths'][k]['#9_pass']) for c in cells for k in P150), '（共 144 條）')
print('== (B) 名單內口徑：有效月數不到「(A) 月數的一半」的格與路徑')
lowB = []
for c in SC.CELLS:
    for k in SC.ALL_PATHS:
        p = cells[c]['paths'][k]
        if not p.get('n_buy_attempts'): continue
        na, nb, nn = p['#4_held_over_nominal']['n'], p['#4b_in_list']['n'], p['#4b_in_list']['n_months_offlist_full_not_counted']
        if nb < 0.5 * na: lowB.append((c, k, na, nb, nn, k in J))
print('  條數：', len(lowB), '；其中判定路徑', sum(x[5] for x in lowB))
for x in lowB: print('   ', x[0], x[1], f'(A) {x[2]} 個月、(B) 有效 {x[3]} 個月、名單外占滿不計 {x[4]} 個月', '【判定路徑】' if x[5] else '')
allr = [(cells[c]['paths'][k]['#4b_in_list']['n'] / max(cells[c]['paths'][k]['#4_held_over_nominal']['n'], 1)) for c in SC.CELLS for k in J if cells[c]['paths'][k].get('n_buy_attempts')]
print('  判定路徑 (B) 有效月數÷(A) 月數：', f3(rng(allr)))
print('  判定路徑 (B) 有效月數：', rng([cells[c]['paths'][k]['#4b_in_list']['n'] for c in SC.CELLS for k in J if cells[c]['paths'][k].get('n_buy_attempts')]))
print('== #7 判定路徑：最長順延天數各路徑', rng([cells[c]['paths'][k]['#7_limits']['max_defer_days'] for c in SC.CELLS for k in J]), '；2008Q4 最長', rng([cells[c]['paths'][k]['#7_limits']['q4_2008_max_defer_days'] for c in SC.CELLS for k in J]), '；2008Q4 順延次數各路徑', rng([cells[c]['paths'][k]['#7_limits']['q4_2008_deferred_sells'] for c in SC.CELLS for k in J]))
print('   每條路徑：開盤漲停不買', rng([cells[c]['paths'][k]['#7_limits']['blk_limup'] for c in SC.CELLS for k in J]), '、跌停順延', rng([cells[c]['paths'][k]['#7_limits']['sell_defer_limdn'] for c in SC.CELLS for k in J]), '、無開盤價賣不掉', rng([cells[c]['paths'][k]['#7_limits']['sell_defer_noopen'] for c in SC.CELLS for k in J]))
print('== #3 排除（每條判定路徑）：名額已滿', rng([cells[c]['paths'][k]['excluded_from_3']['noslot'] for c in SC.CELLS for k in J]), '、無開盤價', rng([cells[c]['paths'][k]['excluded_from_3']['noopen'] for c in SC.CELLS for k in J]), '、開盤漲停', rng([cells[c]['paths'][k]['excluded_from_3']['limup'] for c in SC.CELLS for k in J]), '；進 #3 的買進嘗試數', rng([cells[c]['paths'][k]['n_buy_attempts'] for c in SC.CELLS for k in J]))
print('== #8 處置命中（每條判定路徑）', rng([cells[c]['paths'][k]['#8_disposal_hits'] for c in SC.CELLS for k in J]))
print('== #9 可用價格日數（D1 判定路徑）', rng([cells[c]['paths'][k]['#9_n_days_with_price'] for c in SC.CELLS if c.endswith('D1') for k in J]), '；n_e50raw_pre2015', cap.get('n_e50raw_pre2015'), '；來源', cap.get('e50raw_pre2015_source'))
print('== 執行日數（判定路徑）', rng([cells[c]['paths'][k]['n_exec_days'] for c in SC.CELLS for k in J]), '；window', cap['window'], '；summary', {k: v for k, v in cap['summary'].items()})
print('== 頂層欄位', sorted(cap.keys()))
