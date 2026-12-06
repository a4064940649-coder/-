#!/usr/bin/env python3
"""MON-22 稽核 LONG-S10：每日型出場（DMA60、DMA60_lit、TS15、TS25）逐筆重算＋停牌／除權息／減資事件（python3 -I -B m2_events.py）。
不 import 研究員程式；訊號同 m1 自寫（只用位移 0）。輸出 m2_out.json、m2_log.txt。"""
import sys, json, time
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                            # noqa: E402

LOG = open(HERE / 'm2_log.txt', 'w')


def log(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.write(s + '\n'); LOG.flush()


P, U = T.panel(); T._set_version('v3')
RT = T.surge_rt('B2'); G = P.G
ma60 = pd.DataFrame(G).rolling(60, min_periods=60).mean().to_numpy()
with np.errstate(invalid='ignore'):
    F60 = G > ma60
    R20 = np.full(G.shape, np.nan); R20[20:] = G[20:] / G[:-20] - 1
traded = np.isfinite(P.C) & (P.C > 0)


def build_signal(shift=0):
    S, av = RT['S'], RT['av']
    sig = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan); XE = np.zeros((P.T, P.N), bool)
    info = []
    for m in S.index:
        k0 = av[m]
        if k0 >= P.T or k0 < 61:
            continue
        s = S.loc[m].to_numpy()
        if int((U[k0] & np.isfinite(s)).sum()) < 50:
            continue
        k = k0 + shift
        if k >= P.T:
            continue
        s = T.cslib.ins15_mask_row(P, m, k, s)
        fin = U[k] & np.isfinite(s); idx = np.flatnonzero(fin & F60[k]); lma = idx[np.argsort(-s[idx], kind='stable')]
        pool = lma[:10]; tgt = pool[R20[k, pool] > 0.10][:10]
        sig[k, tgt] = True; rank[k, tgt] = s[tgt]; XE[k, :] = True; XE[k, lma[:20]] = False
        info.append(dict(month=str(m), k=int(k), sig_date=str(P.IDX[k].date()), n_tgt=int(len(tgt)), targets=[]))
    sr = np.zeros(P.T, bool); sr[[x['k'] for x in info]] = True
    return dict(sig=sig, rank=rank, info=info, RQ={}, sigrows=sr, SD=None, max_hold=None), XE


S0, XE = build_signal(0)
sigrows = S0['sigrows']
XD = XE | (~F60 & traded); XL = XE | ~F60
CFG = {'DMA60': (XD, {}), 'DMA60_lit': (XL, {}), 'TS15': (XE, dict(trail=0.15, trail_daily=True)), 'TS25': (XE, dict(trail=0.25, trail_daily=True)), 'E0': (XE, {})}


def run(eid, sizing):
    X, kw = CFG[eid]; S = dict(S0); S['X'] = X
    return T.simulate_lt(P, S, U, cost=dict(T.COSTS['strict']), capital=1e6, cap_pct=0.05, sat_w=0.7, sizing=sizing, lock=False, band=0.10, slots=10,
                         ndiv=None, idle='e50', H=None, min_frac=0.5, block={}, **kw)


# 推定事件（自己的定義）：raw 收盤日變動 vs R 的落差
with np.errstate(invalid='ignore', divide='ignore'):
    rawchg = np.full(G.shape, np.nan); rawchg[1:] = P.C[1:] / P.CF[:-1] - 1
gap = P.R - rawchg                         # >0：還原把跌幅補回（除權息）；<0：raw 大漲但 R 沒漲（減資恢復交易等）
EXR = np.isfinite(gap) & (gap > 0.02)
RED = np.isfinite(gap) & (gap < -0.02)


def first_sellable(m, j):
    u = m + 1
    while u < P.T:
        o = P.O[u, j]
        if np.isfinite(o) and o > 0 and o > P.LIMDN[u, j] + 1e-9:
            return u
        u += 1
    return None


OUT = {}
for sizing, cell in (('W10', 'W10_70'), ('WN', 'WN_70')):
    for eid in ('DMA60', 'DMA60_lit', 'TS15', 'TS25'):
        nav, lg, st = run(eid, sizing)
        why = 'trail' if eid.startswith('TS') else 'ma_daily'
        th = {'TS15': 0.15, 'TS25': 0.25}.get(eid)
        x = lg[lg['why'] == why]
        bad = []; late = 0; on_susp = 0; on_ex = []; on_red = 0; n = 0
        for r in x.itertuples():
            n += 1
            j, e, xt = int(r.j), int(r.ent_t), int(r.exit_t)
            days = np.arange(e, xt)
            if th:
                g = (P.CF[e, j] / P.O[e, j]) * G[e:xt, j] / G[e, j]
                pk = np.maximum.accumulate(g)
                cond = g <= pk * (1 - th) * (1 + 1e-9)
            else:
                cond = (G[e:xt, j] <= ma60[e:xt, j]) & ~sigrows[e:xt]
                if eid == 'DMA60':
                    cond &= traded[e:xt, j]
            # 訊號日 E0 已標記（原因會是 rule）就不可能是每日型
            pre_rule = sigrows[e:xt] & XE[e:xt, j]
            hit = np.flatnonzero(cond)
            if not len(hit):
                bad.append((str(P.COLS[j]), str(P.IDX[e].date()), 'no_trigger')); continue
            m = e + int(hit[0])
            if pre_rule[:hit[0] + 1].any():
                bad.append((str(P.COLS[j]), str(P.IDX[e].date()), 'rule_first')); continue
            su = first_sellable(m, j)
            if su != xt:
                late += 1
            if not traded[m, j]:
                on_susp += 1
            if EXR[m, j]:
                # 用「未還原」價格算一次，看是不是只有原始價才會觸發
                on_ex.append(dict(code=str(P.COLS[j]), mark=str(P.IDX[m].date()), G=float(G[m, j]), MA60=float(ma60[m, j]),
                                  g_ratio=(float(((P.CF[e, j] / P.O[e, j]) * G[m, j] / G[e, j]) / np.max((P.CF[e, j] / P.O[e, j]) * G[e:m + 1, j] / G[e, j])) if th else None),
                                  rawchg=float(rawchg[m, j]), R=float(P.R[m, j])))
            if RED[m, j]:
                on_red += 1
        OUT[f'{eid}|{cell}'] = dict(n=n, bad=bad, late=late, on_suspend=on_susp, on_exright=on_ex, on_reduce=on_red)
        log(eid, cell, dict(n=n, bad=len(bad), late=late, on_suspend=on_susp, on_exright=len(on_ex), on_reduce=on_red), bad[:3], on_ex)
        # 持有期內的停牌、除權息、減資日（所有已平倉部位）：當天有沒有被每日規則標記
        held_ev = dict(susp=0, susp_marked=0, ex=0, ex_marked=0, red=0, red_marked=0)
        ex_examples = []
        for r in lg.itertuples():
            j, e, xt = int(r.j), int(r.ent_t), int(r.exit_t)
            md = (xt - 1) if r.why == why else None      # 每日型出場的近似標記日（第一個可賣日前一天；分批的已在上面另算）
            for t in range(e + 1, xt):
                for key, M in (('susp', ~traded), ('ex', EXR), ('red', RED)):
                    if M[t, j]:
                        held_ev[key] += 1
                        if md == t:
                            held_ev[key + '_marked'] += 1
                        if key in ('ex', 'red') and len(ex_examples) < 400:
                            ex_examples.append((key, str(P.COLS[j]), str(P.IDX[t].date()), int(t), int(j), int(e), str(r.why), str(P.IDX[xt].date())))
        OUT[f'{eid}|{cell}']['held_events'] = held_ev
        OUT[f'{eid}|{cell}']['ex_examples'] = ex_examples
        log('  持有期內事件', held_ev)


# 抽 4 個監控員自己的事件，印逐日 O／C／R／G／MA60／F60／g
def show(eid, cell, code, t, e):
    j = P.ci[code]; th = {'TS15': 0.15, 'TS25': 0.25}.get(eid)
    rows = []
    for u in range(max(t - 3, e), min(t + 4, P.T)):
        g = (P.CF[e, j] / P.O[e, j]) * G[u, j] / G[e, j]
        pk = np.max((P.CF[e, j] / P.O[e, j]) * G[e:u + 1, j] / G[e, j])
        rows.append(dict(date=str(P.IDX[u].date()), O=float(P.O[u, j]), C=float(P.C[u, j]), CF=float(P.CF[u, j]), R=round(float(P.R[u, j]), 5),
                         G=round(float(G[u, j]), 5), MA60=round(float(ma60[u, j]), 5), F60=bool(F60[u, j]), traded=bool(traded[u, j]),
                         g_over_peak=round(float(g / pk), 4)))
    return rows


EV = []
want = [('TS15', 'W10_70', 'ex', lambda d: d >= '2016-01-01'), ('TS15', 'WN_70', 'ex', lambda d: d < '2014-01-01'),
        ('DMA60', 'W10_70', 'red', lambda d: True), ('DMA60', 'WN_70', 'red', lambda d: True), ('TS25', 'WN_70', 'red', lambda d: True),
        ('TS15', 'W10_70', 'ex', lambda d: '2014-01-01' <= d < '2016-01-01')]
used = set()
for eid, cell, key, f in want:
    for ex in OUT[f'{eid}|{cell}']['ex_examples']:
        k2, code, d, t, j, e, why, xd = ex
        if k2 == key and f(d) and (code, d) not in used and code not in ('2347', '2108', '9906', '1104', '2457', '2375'):
            used.add((code, d))
            EV.append(dict(exit_rule=eid, cell=cell, kind=key, code=code, day=d, ent=str(P.IDX[e].date()), exit=xd, why=why, days=show(eid, cell, code, t, e)))
            break
OUT['events'] = EV
for ev in EV:
    log('事件', ev['exit_rule'], ev['cell'], ev['kind'], ev['code'], ev['day'], '進', ev['ent'], '出', ev['exit'], ev['why'])
    for r in ev['days']:
        log('   ', r)
# 研究員的 3 筆除權息日標記，監控員獨立看
for eid, cell, code, d in (('DMA60', 'W10_70', '2347', '2026-07-13'), ('TS15', 'W10_70', '2108', '2015-07-28'), ('TS15', 'W10_70', '9906', '2024-09-10')):
    j = P.ci[code]; t = int(np.searchsorted(P.IDX.values, np.datetime64(d)))
    log('研究員除權息標記', eid, code, d, 'G', round(float(G[t, j]), 5), 'MA60', round(float(ma60[t, j]), 5), 'rawchg', round(float(rawchg[t, j]), 4), 'R', round(float(P.R[t, j]), 4))
json.dump(OUT, open(HERE / 'm2_out.json', 'w'), ensure_ascii=False, indent=1, default=str)
log('完成')
