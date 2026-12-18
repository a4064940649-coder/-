#!/usr/bin/env python3
"""REP-MON-GOV07 第四步：把 rep_sim_*_results.json 整理成表（rep_tables.json 與 rep_tables.txt）。只讀自己的結果。"""
import json
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent
G = ['STAT', 'S1', 'S2', 'S3n', 'S3w', 'S4', 'S5']
bits = np.arange(128)
def has(i): return (bits >> i & 1) > 0
ALL_S = np.ones(128, bool)
for i in range(1, 7): ALL_S &= has(i)

def summarize(c):
    out = {}
    for md in 'AB':
        o = {}
        for k, h in c['hist'][md].items():
            h = np.array(h); n = h.sum()
            o[k] = {'stat': h[has(0)].sum() / n, 'stat_and_allS': h[has(0) & ALL_S].sum() / n}
        h = np.array(c['hist'][md]['k1']); n = h.sum()
        o['single'] = {g: h[has(i)].sum() / n for i, g in enumerate(G)}
        o['single']['S3'] = h[has(3) & has(4)].sum() / n
        o['allS'] = h[ALL_S].sum() / n
        o['stat_and'] = {g: h[has(0) & has(i)].sum() / n for i, g in enumerate(G) if i}
        o['stat_and']['S3'] = h[has(0) & has(3) & has(4)].sum() / n
        loo = {}
        for i, g in enumerate(G):                      # 拿掉第 i 關後其餘全過
            m = np.ones(128, bool)
            for j in range(7):
                if j != i: m &= has(j)
            loo[g] = h[m].sum() / n
        m = has(0) & has(1) & has(2) & has(5) & has(6); loo['S3'] = h[m].sum() / n
        m = has(0) & has(1) & has(5) & has(6); loo['S2_S3'] = h[m].sum() / n
        o['leave_one_out'] = loo
        o['meta'] = c['meta'][md]; o['mdd_q'] = c['mdd_monthend_q'][md]; o['worst_q'] = c['worst_year_q'][md]
        out[md] = o
    return out

T = {}
for what in ['main', 'sens']:
    p = H / f'rep_sim_{what}_results.json'
    if not p.exists(): continue
    J = json.load(open(p))
    for c in J['cells']:
        key = f"{c['ver']}|{c['scen']}|{c['years']}|b{c['block']}"
        T[key] = {'pool': c['pool'], 'series_pass_k1': c['series_pass_k1'], 'psr_d0_k1': c['psr_d0_k1'], 'hac_d0_k1': c['hac_d0_k1'], **summarize(c)}
json.dump(T, open(H / 'rep_tables.json', 'w'), ensure_ascii=False, indent=1)
f = lambda x: f'{100 * x:5.1f}'
L = []
SC = ['N0_full', 'N0_late', 'I_early', 'I_full', 'I_late', 'II_full', 'II_early']
for ver in ['V_BRIDGE', 'V_MASK']:
    for md in 'AB':
        L.append(f'\n=== {ver}　S 關卡口徑 {md}　區塊 21　（2/4/6/10 年）')
        L.append('情境 | 統計關 k1 | k1∧S全 | k6 | k6∧S全 | k7 | S2 單項 | S全（不含統計）')
        for sc in SC:
            r = [T.get(f'{ver}|{sc}|{y}|b21') for y in (2, 4, 6, 10)]
            if None in r: continue
            g = lambda fn: '/'.join(f(fn(x[md])) for x in r)
            L.append(f"{sc:9s} | {g(lambda o: o['k1']['stat'])} | {g(lambda o: o['k1']['stat_and_allS'])} | {g(lambda o: o['k6']['stat'])} | {g(lambda o: o['k6']['stat_and_allS'])} | {g(lambda o: o['k7']['stat'])} | {g(lambda o: o['single']['S2'])} | {g(lambda o: o['allS'])}")
        L.append('各關單獨達標率（k1；4/6/10 年）：STAT S1 S2 S3n S3w S3 S4 S5 ｜ 拿掉該關後其餘全過：S2 S3 S4 S5 S2_S3')
        for sc in SC:
            r = [T.get(f'{ver}|{sc}|{y}|b21') for y in (4, 6, 10)]
            if None in r: continue
            a = '  '.join('/'.join(f(x[md]['single'][g]) for x in r) for g in ['STAT', 'S1', 'S2', 'S3n', 'S3w', 'S3', 'S4', 'S5'])
            b = '  '.join('/'.join(f(x[md]['leave_one_out'][g]) for x in r) for g in ['S2', 'S3', 'S4', 'S5', 'S2_S3'])
            L.append(f'{sc:9s} | {a} ｜ {b}')
L.append('\n=== 區塊長度敏感度（k1；4/6/10 年）：統計關 ｜ S2 單項 ｜ k1∧S全')
for ver in ['V_BRIDGE', 'V_MASK']:
    for md in 'AB':
        for sc in ['N0_full', 'I_early', 'I_full', 'I_late']:
            for b in [1, 21, 63, 126, 250]:
                r = [T.get(f'{ver}|{sc}|{y}|b{b}') for y in (4, 6, 10)]
                if None in r: continue
                g = lambda fn: '/'.join(f(fn(x[md])) for x in r)
                L.append(f"{ver} {md} {sc:8s} b{b:<3d} | {g(lambda o: o['k1']['stat'])} ｜ {g(lambda o: o['single']['S2'])} ｜ {g(lambda o: o['k1']['stat_and_allS'])}")
open(H / 'rep_tables.txt', 'w').write('\n'.join(L) + '\n')
print('\n'.join(L))
