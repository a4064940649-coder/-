#!/usr/bin/env python3
"""抽核結果與 CAPCHECK_FULL.json 逐欄比對。容差：計數逐位相同；比例相對差 ≤ 1e-12（兩邊皆 0 視為相同）。
用法：python3 -I -B cap_spot_compare.py <mine.json> <CAPCHECK_FULL.json> <out.json>"""
import sys, json, math

mine = json.load(open(sys.argv[1])); ref = json.load(open(sys.argv[2]))
SEG = {'all': None, 'whole_lot_era': 'pre_2020_10_26', 'odd_lot_era': 'from_2020_10_26', '2008～2012': 'y2008_2012', '2013～2018': 'y2013_2018', '2019～2026': 'y2019_2026'}
rows = []; bad = []


def cmp(tag, a, b, count=False):
    if a is None and b is None:
        ok = True
    elif a is None or b is None:
        ok = False
    elif count:
        ok = int(a) == int(b)
    else:
        a, b = float(a), float(b)
        ok = (a == b) or (abs(a - b) <= 1e-12 * max(abs(a), abs(b)))
    rows.append([tag, a, b, ok])
    if not ok:
        bad.append([tag, a, b])


for g, c in mine['cells'].items():
    R = ref['cells'][c['def']]
    for pk, m in c['paths'].items():
        r = R['paths'][pk]; t = f'{g}|{pk}'
        for sk, rk in SEG.items():
            rr = r['#3_fill_ratio'] if rk is None else r['#3_by_segment'][rk]
            mm = m['#3'][sk]
            cmp(f'{t}|#3|{sk}|median', mm['median'], rr['median']); cmp(f'{t}|#3|{sk}|min', mm['min'], rr['min'])
            cmp(f'{t}|#3|{sk}|share_ge60', mm['share_ge'], rr['share_ge60']); cmp(f'{t}|#3|{sk}|n', mm['n'], rr['n_days'], True)
            for q, mk, rkey in (('A', '#4A', '#4_held_over_nominal'), ('B', '#4B', '#4b_in_list')):
                r4 = r[rkey] if rk is None else r['#4_by_segment'][rk][q]
                m4 = m[mk][sk]
                cmp(f'{t}|#4{q}|{sk}|median', m4['median'], r4['median']); cmp(f'{t}|#4{q}|{sk}|min', m4['min'], r4['min']); cmp(f'{t}|#4{q}|{sk}|n', m4['n'], r4['n'], True)
            rz = r['#E50_near0_share'][rk or 'all']; mz = m['e50_near_zero'][sk]
            if 'mean' in mz:
                cmp(f'{t}|e50near0|{sk}|share', mz['mean'], rz['share'])
            cmp(f'{t}|e50near0|{sk}|n', mz['n'], rz['n_days'], True)
        cmp(f'{t}|#3_pass', int(m['#3_pass']), int(r['#3_pass']), True)
        cmp(f'{t}|#4a_pass', int(m['#4A_pass']), int(r['#4a_pass']), True); cmp(f'{t}|#4b_pass', int(m['#4B_pass']), int(r['#4b_pass']), True)
        cmp(f'{t}|#4B_n_nan', m['#4B_n_nan'], r['#4b_in_list'].get('n_months_offlist_full_not_counted'), True)
        for k in ('noslot', 'noopen', 'limup'):
            cmp(f'{t}|excluded|{k}', m['#3_excluded'].get(k, 0), r['excluded_from_3'].get(k, 0), True)
        cmp(f'{t}|#6|over1', m['#6']['share_amt_over_1pct'], r['#6_participation']['all']['share_amt_over_1pct'])
        cmp(f'{t}|#6|over034', m['#6']['share_amt_over_0_34pct'], r['#6_participation']['all']['share_amt_over_0_34pct'])
        if '#9' in m:
            cmp(f'{t}|#9|share', m['#9']['share'], r['#9_e50_lot_share']); cmp(f'{t}|#9|n', m['#9']['n_days'], r['#9_n_days_pre_oddlot'], True)
            cmp(f'{t}|#9_pass', int(m['#9_pass']), int(r['#9_pass']), True)
    cmp(f'{g}|capacity_unexecutable', 0, int(bool(R['capacity_unexecutable'])), True)
json.dump({'n_compared': len(rows), 'n_mismatch': len(bad), 'mismatches': bad, 'rows': rows}, open(sys.argv[3], 'w'), ensure_ascii=False, indent=0)
print('compared', len(rows), 'mismatch', len(bad)); [print(b) for b in bad[:40]]
