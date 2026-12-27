#!/usr/bin/env python3
"""稽核部：S-ROUND100 兩邊結果比對（登記第六、七節、第八節第 4 點）。用法：python3 -I -B sround100_compare.py
兩邊都提交後才跑。界線、選法由本檔自己從 20 條路徑重算，不用兩邊寫好的判讀；再和兩邊的判讀對。"""
import json
from pathlib import Path
import numpy as np
A = Path(__file__).resolve().parents[1]
X = json.loads((A / 's_round100/results.json').read_text()); Y = json.loads((A / 'indep_verify/s_round100/my_numbers.json').read_text())
V = ['A100', 'A200', 'A300', 'A500', 'A無', 'B200', 'B500', 'C10']; CAP = dict(A100=100, A200=200, A300=300, A500=500, A無=1e9, B200=200, B500=500)
W = {'2019': '2018-12-28', '2015': '2015-07-01'}; G = {'滾大': '滾大', '固定': '固定規模'}
N = ('年化中位', '回撤中位', '最差回撤', '單檔最大'); LIM = (.01, .01, .02, .03); TOLS = (.003, .003, .003, .005)


def four(p, w):
    assert len(p) == 20
    c, d, m = (np.array([r[k] for r in p]) for k in ('cagr', 'maxdd', w)); assert np.isfinite(np.r_[c, d, m]).all()
    return np.array([np.median(c), np.median(d), d.min(), m.max()])


def inside(d):
    return [d[0] >= -LIM[0] - 1e-9, d[1] >= -LIM[1] - 1e-9, d[2] >= -LIM[2] - 1e-9, d[3] <= LIM[3] + 1e-9]


def pick(ok):
    def top(ks):
        r = None
        for k in ks:
            if not ok[k]:
                break
            r = k
        return r
    a, b = top(V[:5]), top(V[5:7])
    if a and b:
        return b if CAP[b] > CAP[a] else a
    return a or b or ('C10' if ok['C10'] else '不建議湊')


ina = {v: True for v in V}; inb = dict(ina); bad = 0; mx = np.zeros(4); same = tot = 0
for w, s in W.items():
    pa, pb = X['paths'][f'{w}|對照|滾大'], Y['control'][s]['paths']; ca, cb = four(pa, 'wmax'), four(pb, 'maxw')
    print(f'\n{s} 對照組', np.round(ca * 100, 2), '兩邊最大差', np.abs(ca - cb).max())
    for g, h in G.items():
        for v in V:
            pa, pb = X['paths'][f'{w}|{v}|{g}'], Y['cells'][f'{v}|{h}|{s}']['paths']
            same += sum(p['cagr'] == q['cagr'] and p['maxdd'] == q['maxdd'] and p['wmax'] == q['maxw'] for p, q in zip(pa, pb)); tot += 20
            da, db = four(pa, 'wmax') - ca, four(pb, 'maxw') - cb; oa, ob = inside(da), inside(db); e = np.abs(da - db); mx = np.maximum(mx, e)
            f = X['cells'][f'{w}|{v}|{g}']['ok']; y = Y['cells'][f'{v}|{h}|{s}']['ok']
            t = [all(e <= np.array(TOLS) + 1e-12), oa == ob, list(f.values()) == oa, [y[k] for k in ('cagr', 'dd', 'dd_worst', 'maxw')] == ob]; bad += not all(t)
            ina[v] &= all(oa); inb[v] &= all(ob)
            print(s, h, v, '差(百分點)', np.round(da * 100, 2), '過' if all(oa) else '不過：' + '、'.join(n for n, o in zip(N, oa) if not o), '' if all(t) else f'兩邊不符 {t}')
print('\n兩邊差的最大值（百分點）', dict(zip(N, (mx * 100).round(6))), '路徑三數字逐位相同', same, '/', tot, '不符格', bad)
print('在界線內 策略端', ina, ina == X['within'], '；獨立', inb, inb == Y['verdict']['inside'], '；兩邊同', ina == inb)
print('建議 本檔重算', pick(ina), pick(inb), '策略端', X['recommend'], '獨立', Y['verdict']['usable'], Y['verdict']['pick'])
