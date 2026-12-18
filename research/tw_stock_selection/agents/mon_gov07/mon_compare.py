#!/usr/bin/env python3
"""把 MON 重算結果與 GOV07_REACHABILITY_TABLE.txt 的數字並排（原表數字為人工抄錄自 TABLE 第三、四節與敏感度節）。python3 -I -B mon_compare.py"""
import json
from pathlib import Path
H = Path(__file__).parent
R = json.loads((H / 'mon_recalc_results.json').read_text()) if (H / 'mon_recalc_results.json').exists() else {}
MK = json.loads((H / 'mon_recalc_mask_results.json').read_text()) if (H / 'mon_recalc_mask_results.json').exists() else {}
S69 = json.loads((H / 'mon_s69_interplay_results.json').read_text()) if (H / 'mon_s69_interplay_results.json').exists() else {}
GOV_BOTH = {'N0_full': [2.4, 2.2, 2.3, 2.4], 'N0_late': [2.8, 2.6, 2.9, 2.5], 'N1_late': [1.9, 1.4, 1.2, 0.9], 'I_2.4': [3.0, 4.4, 5.2, 7.1],
            'I_9': [11.1, 17.6, 25.1, 38.7], 'I_20': [22.3, 39.7, 54.0, 75.7], 'II_2.4': [2.9, 2.7, 2.8, 2.3], 'II_9': [7.3, 10.6, 13.6, 18.9]}
GOV_EITHER = {'N0_full': [3.8, 3.6, 3.9, 4.0], 'N0_late': [3.6, 3.6, 3.8, 3.5], 'I_2.4': [7.0, 9.8, 11.4, 15.3], 'I_9': [15.8, 24.3, 33.6, 48.6],
              'I_20': [26.9, 45.8, 60.6, 80.9], 'II_2.4': [3.9, 3.7, 3.9, 3.3], 'II_9': [9.6, 13.4, 17.1, 23.3], 'N1_late': [2.6, 1.9, 1.8, 1.3]}
GOV_K5 = {'N0_full': [0.3, 0.3, 0.3, 0.2], 'N0_late': [0.5, 0.4, 0.5, 0.4], 'I_2.4': [0.4, 0.7, 0.9, 1.4], 'I_9': [2.4, 4.8, 7.7, 15.3],
          'I_20': [6.6, 15.6, 25.9, 47.7], 'II_9': [1.6, 2.3, 3.5, 5.1], 'II_2.4': [0.5, 0.4, 0.5, 0.4], 'N1_late': [0.3, 0.2, 0.2, 0.2]}
GOV_B1 = {'N0_full': [2.6, 2.6], 'N0_late': [3.5, 3.5], 'I_2.4': [4.4, 7.1], 'I_9': [19.2, 37.8], 'I_20': [39.8, 73.2], 'II_9': [12.2, 20.0]}
GOV_B63 = {'N0_full': [2.6, 2.8], 'N0_late': [2.5, 2.6], 'I_2.4': [5.0, 7.2], 'I_9': [17.2, 38.0], 'I_20': [38.3, 76.0], 'II_9': [9.4, 17.8]}
Y = [2, 4, 6, 10]
def row(res, name, b, key, ys=Y):
    return [100 * res['cells'][f'{name}|b{b}|{y}y'][key] for y in ys]
def show(title, gov, res, b, key, ys=Y):
    print('\n' + title); mx = 0
    for n, g in gov.items():
        r = row(res, n, b, key, ys); d = [a - c for a, c in zip(r, g)]; mx = max(mx, max(abs(x) for x in d))
        print(f'{n:8s} 原表 {g}  MON {[round(x,1) for x in r]}  差 {[round(x,1) for x in d]}')
    print('最大絕對差(pp)', round(mx, 2)); return mx
if R:
    br = R['V_BRIDGE']
    show('兩關都過 b=21', GOV_BOTH, br, 21, 'k1_both'); show('擇一 b=21', GOV_EITHER, br, 21, 'k1_either')
    show('k=5 兩關 b=21', GOV_K5, br, 21, 'k5_both'); show('b=1 兩關(4,10y)', GOV_B1, br, 1, 'k1_both', [4, 10]); show('b=63 兩關(4,10y)', GOV_B63, br, 63, 'k1_both', [4, 10])
    for k in (6, 7):
        print(f'\nk={k} 兩關 b=21'); [print(f'{n:8s}', [round(x, 1) for x in row(br, n, 21, f'k{k}_both')]) for n in GOV_BOTH]
    print('\nα 2.5% 兩關 b=21'); [print(f'{n:8s}', [round(x, 1) for x in row(br, n, 21, 'alpha2.5_both')]) for n in GOV_BOTH]
    print('\n單序列尺寸（無效情境；d0,dv,dt0,dtv；PSR∧HAC／只PSR／只HAC）')
    for b in (1, 21, 63):
        for n in ('N0_full', 'N0_late'):
            for y in ((2, 4, 6, 10) if b == 21 else (4, 10)):
                c = br['cells'][f'{n}|b{b}|{y}y']
                print(b, n, y, [round(100 * x, 1) for x in c['single_series_pass']], [round(100 * x, 1) for x in c['single_psr']], [round(100 * x, 1) for x in c['single_hac']])
    print('\nS1～S5（近似）b=21')
    for n in ('N0_full', 'I_2.4', 'I_9', 'II_9', 'I_20'):
        for y in (4, 6, 10):
            g = br['cells'][f'{n}|b21|{y}y'].get('gates')
            if g: print(n, y, {k: round(100 * v, 1) for k, v in g.items() if not k.startswith(('s69', 'both_or', 'k6'))}, 'both', round(100 * br['cells'][f'{n}|b21|{y}y']['k1_both'], 1))
for tag, res in (('V_MASK(主程式)', R.get('V_MASK')), ('V_MASK(平行)', MK.get('V_MASK'))):
    if not res: continue
    print('\n==', tag, 'h', res['h'])
    for key in ('k1_both', 'k1_either', 'k6_both', 'k7_both'):
        print(key); [print(f'{n:8s}', [round(x, 1) for x in row(res, n, 21, key)]) for n in GOV_BOTH]
    for n in ('I_2.4', 'I_9', 'I_20'):
        for y in (4, 6, 10):
            g = res['cells'][f'{n}|b21|{y}y'].get('gates')
            if g: print(n, y, {k: round(100 * v, 1) for k, v in g.items() if not k.startswith(('s69', 'both_or', 'k6'))})
if S69:
    print('\nS69 交互（近似）')
    for k, v in S69.items(): print(k, {a: round(100 * b, 1) for a, b in v.items()})
