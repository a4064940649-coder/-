#!/usr/bin/env python3
"""抽核結果與 CAPCHECK_FULL.json 逐欄比對。容差：計數逐位相同；比例相對差 ≤ 1e-12（兩邊皆 0 視為相同）。
basis：''＝不含成本（股數 × 原始開盤價）；'_cost'＝含成本（引擎入帳買進金額）。舊版結果檔（第一階段）只有 ''。
用法：python3 -I -B cap_spot_compare.py <mine.json> <CAPCHECK_FULL.json> <out.json> [basis ...]"""
import sys, json

mine = json.load(open(sys.argv[1])); ref = json.load(open(sys.argv[2]))
BASES = sys.argv[4:] or ['']
SEG = {'all': None, 'whole_lot_era': 'pre_2020_10_26', 'odd_lot_era': 'from_2020_10_26', '2008～2012': 'y2008_2012', '2013～2018': 'y2013_2018', '2019～2026': 'y2019_2026'}
ERA = {'whole_lot_era': 'pre_era_alone', 'odd_lot_era': 'post_era_alone'}
out = {}


def run(basis):
    rows, bad = [], []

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
        Rc = ref['cells'][c['def']]
        for pk, m in c['paths'].items():
            r = Rc['paths'][pk]; t = f'{g}|{pk}'
            m3 = m['#3' + basis]
            for sk, rk in SEG.items():
                rr = r['#3_fill_ratio'] if rk is None else r['#3_by_segment'][rk]
                cmp(f'{t}|#3|{sk}|median', m3[sk]['median'], rr['median']); cmp(f'{t}|#3|{sk}|min', m3[sk]['min'], rr['min'])
                cmp(f'{t}|#3|{sk}|share_ge60', m3[sk]['share_ge'], rr['share_ge60']); cmp(f'{t}|#3|{sk}|n', m3[sk]['n'], rr['n_days'], True)
                for q, mk, rkey in (('A', '#4A', '#4_held_over_nominal'), ('B', '#4B', '#4b_in_list')):
                    r4 = r[rkey] if rk is None else r['#4_by_segment'][rk][q]
                    m4 = m[mk][sk]
                    cmp(f'{t}|#4{q}|{sk}|median', m4['median'], r4['median']); cmp(f'{t}|#4{q}|{sk}|min', m4['min'], r4['min']); cmp(f'{t}|#4{q}|{sk}|n', m4['n'], r4['n'], True)
                rz = r['#E50_near0_share'][rk or 'all']; mz = m['e50_near_zero'][sk]
                if 'mean' in mz:
                    cmp(f'{t}|e50near0|{sk}|share', mz['mean'], rz['share'])
                cmp(f'{t}|e50near0|{sk}|n', mz['n'], rz['n_days'], True)
            cmp(f'{t}|#3_pass', int(m['#3_pass' + basis]), int(r['#3_pass']), True)
            cmp(f'{t}|#4a_pass', int(m['#4A_pass']), int(r['#4a_pass']), True); cmp(f'{t}|#4b_pass', int(m['#4B_pass']), int(r['#4b_pass']), True)
            cmp(f'{t}|#4B_n_nan', m['#4B_n_nan'], r['#4b_in_list'].get('n_months_offlist_full_not_counted'), True)
            for k in ('noslot', 'noopen', 'limup'):
                cmp(f'{t}|excluded|{k}', m['#3_excluded'].get(k, 0), r['excluded_from_3'].get(k, 0), True)
            m6 = m['#6' + basis]
            cmp(f'{t}|#6|over1', m6['share_amt_over_1pct'], r['#6_participation']['all']['share_amt_over_1pct'])
            cmp(f'{t}|#6|over034', m6['share_amt_over_0_34pct'], r['#6_participation']['all']['share_amt_over_0_34pct'])
            if 'era_alone' + basis in m:
                for era, rk in ERA.items():
                    cmp(f'{t}|{rk}|#3', int(m['era_alone' + basis][era]['#3']), int(r[rk]['#3_pass']), True)
                    cmp(f'{t}|{rk}|#4', int(m['era_alone' + basis][era]['#4']), int(r[rk]['#4_pass']), True)
            if '#9' in m:
                cmp(f'{t}|#9|share', m['#9']['share'], r['#9_e50_lot_share']); cmp(f'{t}|#9|n', m['#9']['n_days'], r['#9_n_days_pre_oddlot'], True)
                cmp(f'{t}|#9_pass', int(m['#9_pass']), int(r['#9_pass']), True)
        cmp(f'{g}|capacity_unexecutable', 0, int(bool(Rc['capacity_unexecutable'])), True)
    return {'n_compared': len(rows), 'n_mismatch': len(bad), 'mismatches': bad}


for b in BASES:
    out[b or 'no_cost'] = run(b)
    print(b or 'no_cost', 'compared', out[b or 'no_cost']['n_compared'], 'mismatch', out[b or 'no_cost']['n_mismatch'])
    for x in out[b or 'no_cost']['mismatches'][:20]:
        print('  ', x)
json.dump(out, open(sys.argv[3], 'w'), ensure_ascii=False, indent=0)
