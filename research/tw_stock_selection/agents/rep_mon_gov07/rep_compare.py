#!/usr/bin/env python3
"""REP-MON-GOV07 第五步：逐格比對（本程式是唯一讀 agents/mon_gov07/*_results.json 的地方；在自己的模擬全部算完之後才執行）。
只讀 MON 的結果 JSON，不讀 MON 的程式。輸出 rep_compare.json 與 rep_compare.txt。"""
import json, math
from pathlib import Path
H = Path(__file__).resolve().parent
MON = H.parent / 'mon_gov07'
T = json.load(open(H / 'rep_tables.json'))
MJ = json.load(open(MON / 'mon_recalc_results.json'))
MS = json.load(open(MON / 'mon_s69_interplay_results.json'))
RS = {(c['ver'], c['scen'], c['mode']): c for c in json.load(open(H / 'rep_s69_results.json'))['cells']}
MAP = {'N0_full': 'N0_full', 'N0_late': 'N0_late', 'I_2.4': 'I_early', 'I_9': 'I_full', 'I_20': 'I_late', 'II_9': 'II_full', 'II_2.4': 'II_early'}
rows = []
def add(group, ver, scen, yrs, item, rep, mon, n_rep=40000, n_mon=20000):
    se = math.sqrt(max(rep * (1 - rep), 1e-9) / n_rep + max(mon * (1 - mon), 1e-9) / n_mon)
    rows.append(dict(group=group, ver=ver, scen=scen, years=yrs, item=item, rep=100 * rep, mon=100 * mon, diff=100 * (rep - mon), se_diff=100 * se))
for ver in ['V_BRIDGE', 'V_MASK']:
    for ms, rs in MAP.items():
        for y in (2, 4, 6, 10):
            m = MJ[ver]['cells'].get(f'{ms}|b21|{y}y'); r = T.get(f'{ver}|{rs}|{y}|b21')
            if m is None or r is None: continue
            A = r['A']
            for mk, rk in [('k1_both', 'k1'), ('alpha2.5_both', 'a2.5'), ('k5_both', 'k5'), ('k6_both', 'k6'), ('k7_both', 'k7')]:
                add('統計關', ver, rs, y, rk, A[rk]['stat'], m[mk])
            g = m.get('gates')
            if g:
                for mk, val in [('S1', A['single']['S1']), ('S2', A['single']['S2']), ('S3', A['single']['S3']), ('S4', A['single']['S4']),
                                ('S5', A['single']['S5']), ('S1to5', A['allS']), ('both_and_S1to5', A['k1']['stat_and_allS'])]:
                    if mk in g: add('S關卡（等長近似A）', ver, rs, y, mk, val, g[mk])
                add('S關卡（日曆版B對MON）', ver, rs, y, 'both_and_S1to5', r['B']['k1']['stat_and_allS'], g['both_and_S1to5'])
                add('S關卡（日曆版B對MON）', ver, rs, y, 'S2', r['B']['single']['S2'], g['S2'])
                add('S關卡（日曆版B對MON）', ver, rs, y, 'S3', r['B']['single']['S3'], g['S3'])
    for b in (63,):                                             # 區塊 63 日的統計關（MON 只有 V_BRIDGE）
        for ms, rs in MAP.items():
            for y in (4, 6, 10):
                m = MJ[ver]['cells'].get(f'{ms}|b{b}|{y}y'); r = T.get(f'{ver}|{rs}|{y}|b{b}')
                if m and r: add(f'統計關 b{b}', ver, rs, y, 'k1', r['A']['k1']['stat'], m['k1_both'], n_rep=20000)
    for ms, rs in MAP.items():
        m = MS.get(f'{ver}|{ms}|10y')
        for mode in ('eq', 'cal'):
            r = RS.get((ver, rs, mode))
            if m is None or r is None: continue
            for mk, rk in [('both', 'conf'), ('both6', 'conf_k6'), ('s69_eff', 'eff'), ('eff_before_final', 'eff_before10'),
                           ('stop_before_end', 'stop_before10'), ('both_or_s69eff', 'union')]:
                add(f'S69 並行（{mode}）', ver, rs, 10, mk, r[rk], m[mk])
json.dump(rows, open(H / 'rep_compare.json', 'w'), ensure_ascii=False, indent=0)
L = ['group | ver | scen | 年 | 項目 | REP | MON | 差(pp) | 差的標準誤 | 旗標']
big = []
for r in rows:
    flag = '>2pp' if abs(r['diff']) > 2 else ''
    s = f"{r['group']} | {r['ver']} | {r['scen']} | {r['years']} | {r['item']} | {r['rep']:.2f} | {r['mon']:.2f} | {r['diff']:+.2f} | {r['se_diff']:.2f} | {flag}"
    L.append(s)
    if flag: big.append(s)
summ = {}
for r in rows:
    d = summ.setdefault(r['group'], dict(n=0, maxabs=0.0, n_gt2=0, where=''))
    d['n'] += 1
    if abs(r['diff']) > d['maxabs']: d['maxabs'] = abs(r['diff']); d['where'] = f"{r['ver']} {r['scen']} {r['years']}y {r['item']} REP {r['rep']:.1f} MON {r['mon']:.1f}"
    d['n_gt2'] += abs(r['diff']) > 2
L.append('\n=== 各組摘要'); 
for g, d in summ.items(): L.append(f"{g}: 格數 {d['n']}，最大絕對差 {d['maxabs']:.2f}（{d['where']}），超過 2pp 的格數 {d['n_gt2']}")
L.append('\n=== 超過 2pp 的格子'); L += big
open(H / 'rep_compare.txt', 'w').write('\n'.join(L) + '\n')
json.dump(summ, open(H / 'rep_compare_summary.json', 'w'), ensure_ascii=False, indent=1)
print('\n'.join(L[-(len(big) + len(summ) + 3):]))
