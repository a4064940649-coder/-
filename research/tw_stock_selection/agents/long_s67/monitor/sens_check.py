"""MON-17 敏感度重跑（只 import longtool；掛勾自己寫，同 engine_check.make_cell 的邏輯，複製在本檔）：
成本 ×1.25（記憶體內加鍵 cmult 1.25、滑價 0.003、oddx 0，不改檔）、成本 ×2、v2 三種口徑 × 4 格 × 20 條，重算訓練段選擇、T0、V1、V2、V4，
並與 results.json sensitivity_protocol 比對。輸出 sens_check.json。"""
import sys, json, gc, time
from pathlib import Path
import numpy as np, pandas as pd
MON = Path(__file__).resolve().parent; D = MON.parent; AG = D.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T  # noqa: E402
t0 = time.time()
P, U = T.panel()
R = json.load(open(D / 'results.json'))
T.COSTS['mon_x125'] = dict(cmult=1.25, xslip=0.003, oddx=0.0); T.COST_KEYS['mon_x125'] = 'mon_x125'


def make_cell(cell):
    rec = dict(n={})

    def sel_record(c):
        rec['n'][int(c.k)] = len(c.default_targets)
        return None
    if cell == 'CUR':
        return dict(selector=sel_record)
    if cell == 'C1':
        def size(c):
            n = rec['n'].get(int(c.t) - 1)
            return min(2.0 * c.u, 0.14 * float(c.nav_hist[-1])) if (n is not None and 1 <= n <= 2) else c.u
        return dict(selector=sel_record, size=size)
    if cell == 'C2':
        return dict(selector=lambda c: [] if len(c.default_targets) <= 2 else None)
    if cell == 'C3':
        def sel(c):
            dt = list(c.default_targets)
            if len(dt) > 2:
                return None
            pool = [int(j) for j in c.ranked_ma[:10]]; r20 = c.P.RET20[c.k]; add = []
            for j in pool:
                if len(dt) + len(add) >= 3:
                    break
                if np.isfinite(r20[j]) and 0.05 < r20[j] <= 0.10:
                    add.append(j)
            keep = set(dt) | set(add)
            return [j for j in pool if j in keep]
        return dict(selector=sel)


def win(nav, a, b):
    idx = nav.index; m = (idx >= a) & (idx <= b); i0 = np.flatnonzero(m)[0]; i1 = np.flatnonzero(m)[-1]
    s = nav.iloc[max(i0 - 1, 0):i1 + 1].to_numpy(float)
    return (s[-1] / s[0]) ** (245 / (len(s) - 1)) - 1, float((s / np.maximum.accumulate(s) - 1).min())


def bear(nav, a, b):
    s = nav.loc[a:b].to_numpy(float); return float((s / np.maximum.accumulate(s) - 1).min())


VB = {'2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6)
VARS = {'v3_x125': dict(cost='mon_x125'), 'v3_x2': dict(cost='x2'), 'v2_strict': dict(version='v2')}
NAME = {'C1': 'C1_double', 'C2': 'C2_skip', 'C3': 'C3_fill3'}
OUT = {}
for vn, kw in VARS.items():
    M = {}; hw = {}
    for cell in ('CUR', 'C1', 'C2', 'C3'):
        M[cell] = []; hw[cell] = 0
        for s in range(4):
            for cap in CAPS:
                r = T.run(shift=s, capital=cap, **make_cell(cell), **kw)
                tr, trdd = win(r.nav, '2008-01-01', '2018-12-31'); va, vadd = win(r.nav, '2019-01-01', '2026-10-31')
                M[cell].append(dict(train=tr, train_dd=trdd, valid=va, bears={b: bear(r.nav, a, z) for b, (a, z) in VB.items()}))
                hw[cell] += len(r.hook_warnings)
                del r; gc.collect()
    A = lambda c, k: np.array([x[k] for x in M[c]])
    o = dict(hook_warnings=hw, cands={})
    ctm = np.median(A('CUR', 'train')); cdd = np.median(A('CUR', 'train_dd'))
    for c in ('C1', 'C2', 'C3'):
        pt = (A(c, 'train') - A('CUR', 'train')) * 100; pv = (A(c, 'valid') - A('CUR', 'valid')) * 100
        bb = {b: float(np.median([(x['bears'][b] - y['bears'][b]) * 100 for x, y in zip(M[c], M['CUR'])])) for b in VB}
        o['cands'][c] = dict(train_median=float(np.median(A(c, 'train'))), mm=float((np.median(A(c, 'train')) - ctm) * 100), ddm=float((np.median(A(c, 'train_dd')) - cdd) * 100),
                             T0=float(np.median(pt)), T0_n025=int((pt >= 0.25).sum()), V=float(np.median(pv)), V_npos=int((pv > 1e-12).sum()), V4=bb)
    order = sorted(('C1', 'C2', 'C3'), key=lambda k: (-o['cands'][k]['train_median'], -o['cands'][k]['T0_n025'], ('C1', 'C2', 'C3').index(k)))
    top = order[0]; tc = o['cands'][top]
    o['selected'] = top if (tc['mm'] >= 1 and tc['ddm'] >= -2) else '不改'
    o['T0'] = bool(tc['T0'] >= 1 and tc['T0_n025'] >= 14); o['V1'] = bool(tc['V_npos'] >= 15); o['V2'] = bool(tc['V'] >= 2)
    o['V4'] = bool(all(v >= -2 for v in tc['V4'].values()))
    o['pass_exV3'] = bool(o['selected'] != '不改' and o['T0'] and o['V1'] and o['V2'] and o['V4'])
    # 比對
    th = R['sensitivity_protocol'][vn]; diffs = {}
    for c in ('C1', 'C2', 'C3'):
        x = th['selection']['cands'][c]; v = th['validation'][NAME[c]]; mine = o['cands'][c]
        diffs[c] = dict(mm=abs(mine['mm'] - x['median_minus_cur_pp']), T0=abs(mine['T0'] - x['paired_train']['median']), T0_n025=mine['T0_n025'] - x['paired_train']['n_ge025'],
                        V=abs(mine['V'] - v['paired_valid']['median']), V_npos=mine['V_npos'] - v['paired_valid']['n_pos'],
                        V4=max(abs(mine['V4'][b] - v['paired_bears'][b]['median']) for b in VB))
    o['diff_vs_results'] = diffs
    o['theirs_overall'] = th['overall_exV3']
    OUT[vn] = o
    print(vn, 'sel', o['selected'], 'T0', o['T0'], 'V1', o['V1'], 'V2', o['V2'], 'V4', o['V4'], 'pass', o['pass_exV3'], '| theirs', th['overall_exV3'], flush=True)
    for c in ('C1', 'C2', 'C3'):
        m = o['cands'][c]; print('   ', c, 'mm %.4f ddm %.4f T0 %.4f(%d) V %.4f(%d) V4 %s' % (m['mm'], m['ddm'], m['T0'], m['T0_n025'], m['V'], m['V_npos'], {b: round(v, 4) for b, v in m['V4'].items()}), 'diff', diffs[c])
    print('   hook warnings', hw, f'{time.time()-t0:.0f}s', flush=True)
json.dump(OUT, open(MON / 'sens_check.json', 'w'), ensure_ascii=False, indent=1)
print('done', f'{time.time()-t0:.0f}s', T.rss_mb(), 'MB')
