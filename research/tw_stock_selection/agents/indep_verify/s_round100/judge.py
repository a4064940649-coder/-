"""登記第六、七節的界線與選法，和第八節 1 的附帶數字。只吃數字，不碰資料。"""
import math

import numpy as np

GROUPS = ('滾大', '固定規模')
STARTS = ('2018-12-28', '2015-07-01')
CAPS = dict(A100=100, A200=200, A300=300, A500=500, A無=math.inf, B200=200, B500=500)
LADDER = dict(A=('A100', 'A200', 'A300', 'A500', 'A無'), B=('B200', 'B500'))
KEYS = (*LADDER['A'], *LADDER['B'], 'C10')
BINS = (50, 100, 200, 300, 500, math.inf)
NAMES = ('50以下', '50～100', '100～200', '200～300', '300～500', '500以上')
NEW = dict(A100=(0, 1), A200=(2,), A300=(3,), A500=(4,), A無=(5,), B200=(0, 1, 2), B500=(3, 4))   # 各上限新增的股價區間
TOL = 1e-9


def four(rows):
    """20 條路徑 → 四項數字。"""
    if len(rows) != 20:
        raise ValueError(f'要 20 條，實得 {len(rows)}')
    c, d, w = (np.array([r[k] for r in rows], float) for k in ('cagr', 'maxdd', 'maxw'))
    if not (np.isfinite(c).all() and np.isfinite(d).all() and np.isfinite(w).all()):
        raise ValueError('路徑成績有缺')
    return dict(cagr=float(np.median(c)), dd=float(np.median(d)), dd_worst=float(d.min()), maxw=float(w.max()))


def compare(x, ctl):
    """湊法減對照組，四項各自在不在界線內（剛好等於算在內）。"""
    diff = {k: x[k] - ctl[k] for k in ctl}
    ok = dict(cagr=diff['cagr'] >= -.01 - TOL, dd=diff['dd'] >= -.01 - TOL, dd_worst=diff['dd_worst'] >= -.02 - TOL, maxw=diff['maxw'] <= .03 + TOL)
    return dict(diff=diff, ok=ok)


def choose(cells):
    """cells[(湊法, 組, 起跑日)]＝compare 的結果 → 每種在不在界線內、各類可用上限、建議。"""
    if set(cells) != {(k, g, s) for k in KEYS for g in GROUPS for s in STARTS}:
        raise ValueError('32 格不齊')
    inside = {k: all(all(cells[k, g, s]['ok'].values()) for g in GROUPS for s in STARTS) for k in KEYS}
    best = {}
    for f, ladder in LADDER.items():
        best[f] = None
        for k in ladder:
            if not inside[k]:
                break
            best[f] = k
    a, b = best['A'], best['B']
    if a and b:
        pick = b if CAPS[b] > CAPS[a] else a
    else:
        pick = a or b or ('C10' if inside['C10'] else None)
    return dict(inside=inside, usable=best, pick=pick or '不建議湊')


def band(price):
    return next(i for i, b in enumerate(BINS) if price <= b)


def side_numbers(paths, std):
    """第八節 1(b)(c)(d)。paths＝20 條的 st；std＝標準路徑（晚 0 天、100 萬）的 st。"""
    days = np.concatenate([p['days'] for p in paths])
    table = {n: dict(buys=0, changed=0, cut=0) for n in NAMES}
    for f in std['fills']:
        if math.isfinite(f['close']):
            r = table[NAMES[band(f['close'])]]
            r['buys'] += 1; r['changed'] += f['sh'] != f['s']; r['cut'] += f['cut']
    return dict(extra_0050_median=float(np.median(days)), extra_0050_max=float(days.max()), n_buy_days=len(days), std_table=table,
                extra_buy_max=float(max(f['extra'] for p in paths for f in p['fills'])))


def few(key, table):
    """這個上限新增的股價區間，標準路徑股數有變的不到 10 筆。"""
    return key in NEW and sum(table[NAMES[i]]['changed'] for i in NEW[key]) < 10
