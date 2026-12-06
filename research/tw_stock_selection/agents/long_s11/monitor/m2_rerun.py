#!/usr/bin/env python3
"""MON-28 m2：用 m1 自建訊號跑引擎（longtool.simulate_lt，同 W10_70 參數），PX 與 XB 的 v3 嚴 20 條路徑；
淨值與研究員 nav_paths_v3.csv.gz 到分比對；自寫 245 日分段、MDD、空頭段、配對、判定、相關、訓練選格；E0 對 long_base_v3 逐日到分。
不 import 研究員程式。python3 -I -B m2_rerun.py"""
import sys, pickle, json, time, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T          # noqa: E402
import longlib as LB          # noqa: E402  只用 BEARS 段落定義、load_base、dsr 公式
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon28')
LOG = open(HERE / 'm2_log.txt', 'w', encoding='utf-8')


def say(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.write(s + '\n'); LOG.flush()


P, U = T.panel(); T._set_version('v3')
IDX = P.IDX
SIG = pickle.load(open(SCR / 'signals.pkl', 'rb'))
RT = T.surge_rt('B2')
SG = {s: T._signal(P, U, RT, s, None)[0] for s in range(4)}
CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6)


def sim(S, cap, block=None):
    return T.simulate_lt(P, S, U, cost=T.COSTS['strict'], capital=cap, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10, ndiv=None,
                         idle='e50', H=None, block=block)


bench = T.bench_nav()
# ---------------------------------------------------------------- 驗收：E0＝基底
e0 = sim(SG[0], 1e6)
bb = LB.load_base('v3', 'strict')
d = np.abs(np.round(e0[0].values, 2) - np.round(bb['navC'].values, 2)).max()
say('C1 E0 v3 strict vs long_base_v3 navC: days', len(e0[0]), 'same dates', bool(e0[0].index.equals(bb.index)), 'max abs diff (cents rounded)', d, 'final', round(float(e0[0].iloc[-1]), 2))
del bb

# ---------------------------------------------------------------- 20 條路徑
t0 = time.time()
NAV = {}
E0C = {}
for ds in ('PX', 'XB'):
    for s in range(4):
        for cap in CAPS:
            key = f'{int(cap / 1e4)}萬|+{s}'
            if (s, cap) not in E0C:
                E0C[(s, cap)] = (sim(SG[s], cap)[0], sim(SG[s], cap / 2)[0])
            ef, eh = E0C[(s, cap)]
            NAV[(ds, 'E0', key)] = ef
            NAV[(ds, 'C0', key)] = eh + cap / 2 * bench / bench.iloc[0]
            for x in ('Q', 'QF', 'QR'):
                NAV[(ds, x, key)] = sim(SIG[(ds, s, x)], cap)[0]
            for x, c in (('Q', 'C'), ('QF', 'CF')):
                NAV[(ds, c, key)] = eh + sim(SIG[(ds, s, x)], cap / 2)[0]
        say(ds, 'shift', s, 'done', round(time.time() - t0, 1), 's')
pickle.dump(NAV, open(SCR / 'navs.pkl', 'wb'))

# ---------------------------------------------------------------- 與研究員 nav_paths_v3 比對（PX）
NP = pd.read_csv(HERE.parent / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
mx = 0.0; ncol = 0
for (ds, c, key), n in NAV.items():
    if ds != 'PX':
        continue
    col = f'{c}|{key}'
    a = np.round(n.values, 2); b = NP[col].reindex(n.index).values
    mx = max(mx, float(np.nanmax(np.abs(a - b)))); ncol += 1
say('C2 PX v3 strict: my', ncol, 'paths vs researcher nav_paths_v3: max abs diff (yuan, rounded to cents)', mx)

# ---------------------------------------------------------------- 分段
BI = bench.index


def bounds(a, b):
    pa, pb = pd.Period(a, 'M'), pd.Period(b, 'M')
    w = BI[(BI >= pa.to_timestamp()) & (BI <= pb.to_timestamp(how='end'))]
    pre = BI[BI < w[0]]
    return pre[-1], w[-1]


WD = {'TR': bounds('2014-05', '2018-12'), 'VA': bounds('2019-01', '2026-10'), 'FULL': bounds('2014-05', '2026-10'), 'VA1': bounds('2019-01', '2023-12'),
      'VA2': bounds('2024-01', '2026-10'), 'EXT': bounds('2014-05', '2015-10'), 'O1526': bounds('2015-07', '2026-10'),
      'TR_XB': bounds('2015-11', '2018-12'), 'FULL_XB': bounds('2015-11', '2026-10')}
i0 = BI.get_loc(WD['FULL'][0]); iE = len(BI) - 1; im = (i0 + iE) // 2
WD['H1'] = (BI[i0], BI[im]); WD['H2'] = (BI[im], BI[iE])


def cagr(n, w):
    a, b = WD[w]; s = n.loc[a:b]; return (s.iloc[-1] / s.iloc[0]) ** (245 / (len(s) - 1)) - 1


def mdd(n, w):
    a, b = WD[w]; s = n.loc[a:b]; return float((s / s.cummax() - 1).min())


BE5 = ['2015', '2018', '2020上半', '2022', '2024-07～2025-04']


def bear(n, k):
    a, b = LB.BEARS[k]; s = n.loc[a:b]; return float((s / s.cummax() - 1).min())


def mexc(n, w):
    a, b = WD[w]; s = n.loc[a:b]; q = bench.loc[a:b]
    ms = s.groupby(s.index.to_period('M')).last(); mq = q.groupby(q.index.to_period('M')).last()
    ms = pd.concat([pd.Series([s.iloc[0]]), ms.reset_index(drop=True)]); mq = pd.concat([pd.Series([q.iloc[0]]), mq.reset_index(drop=True)])
    return ms.pct_change().dropna().values, mq.pct_change().dropna().values


def corr_ex(a, b, w):
    x, m = mexc(a, w); y, _ = mexc(b, w); return float(np.corrcoef(x - m, y - m)[0, 1])


KEYS = [f'{int(c / 1e4)}萬|+{s}' for s in range(4) for c in CAPS]
RES = {}
RJ = json.load(open(HERE.parent / 'results.json'))
for ds in ('PX', 'XB'):
    TRk = 'TR' if ds == 'PX' else 'TR_XB'; FUk = 'FULL' if ds == 'PX' else 'FULL_XB'
    g = lambda c, k: NAV[(ds, c, k)]
    vb = cagr(bench, 'VA')
    out = {}
    for x in ('Q', 'QF', 'QR'):
        a = np.array([cagr(g(x, k), 'VA') for k in KEYS]); med = float(np.median(a)); nab = int((a > vb).sum())
        fd = cagr(g(x, '100萬|+0'), FUk) - cagr(bench, FUk)
        v = '贏 0050' if (med > vb and nab >= 15 and fd > 0) else ('輸 0050' if (med < vb and nab <= 5) else '不確定')
        out[f'beat_{x}'] = (v, round(med * 100, 3), nab, round(fd * 100, 3), round(vb * 100, 3))
        out[f'corr_{x}'] = round(corr_ex(g(x, '100萬|+0'), g('E0', '100萬|+0'), FUk), 4)

    def pair(a, b, w):
        A = np.array([cagr(g(a, k), w) for k in KEYS]); B = np.array([cagr(g(b, k), w) for k in KEYS]) if b != '0050' else np.full(20, cagr(bench, w))
        dd = (A - B) * 100; return int((dd > 1e-9).sum()), float(np.median(dd)), float((np.median(A) - np.median(B)) * 100)

    def pmdd(a, b, w):
        A = np.array([mdd(g(a, k), w) for k in KEYS]); B = np.array([mdd(g(b, k), w) for k in KEYS]) if b != '0050' else np.full(20, mdd(bench, w))
        dd = (A - B) * 100; return int((dd > 1e-9).sum()), float(np.median(dd))

    def pbear(a, b, k_):
        A = np.array([bear(g(a, k), k_) for k in KEYS]); B = np.array([bear(g(b, k), k_) for k in KEYS]) if b != '0050' else np.full(20, bear(bench, k_))
        dd = (A - B) * 100; ns = int((dd > 1e-9).sum()); md = float(np.median(dd)); return ns, md, bool(ns >= 15 and md >= 1.0)

    for c in ('C', 'CF'):
        pr = pair(c, 'E0', 'VA'); pm = pmdd(c, 'E0', FUk)
        c_ok = pm[0] >= 15 and pr[1] >= -2.0
        segs = {k_: pbear(c, 'E0', k_) for k_ in BE5}; nseg = sum(v[2] for v in segs.values()); n4 = sum(segs[k_][2] for k_ in BE5[1:])
        att = pair(c, 'C0', 'VA'); q_ok = att[0] >= 15
        d_ok = nseg >= 4
        v = ('有分散效果' if q_ok else '回撤變淺，但來自少押 SURGE，不是 Q') if (c_ok and d_ok) else ('部分' if (c_ok or d_ok) else '沒有分散效果')
        out[f'div_{c}'] = dict(verdict=v, VA_vs_E0=pr, FULLmdd_vs_E0=pm, segs=segs, nseg=nseg, orig4=n4, VA_vs_C0=att)
    for a, b in (('C', 'E0'), ('C', 'C0'), ('CF', 'C0'), ('C0', 'E0'), ('Q', '0050'), ('QF', 'Q'), ('QR', 'Q'), ('Q', 'E0'), ('QR', '0050'), ('QF', '0050')):
        out[f'pair_{a}-{b}'] = {w: pair(a, b, w) for w in (TRk, 'VA', 'VA1', 'VA2', FUk, 'EXT')}
        out[f'pairmdd_{a}-{b}'] = pmdd(a, b, FUk)
    for a, b in (('C', 'E0'), ('Q', '0050')):
        out[f'bear_{a}-{b}'] = {k_: pbear(a, b, k_) for k_ in BE5}
    # 訓練選格
    trc = {c: pair(c, 'C0', TRk) for c in ('C', 'CF')}
    el = [c for c in ('C', 'CF') if trc[c][0] >= 15 and trc[c][1] > 1e-9]
    sel_c = max(el, key=lambda c: (trc[c][1], -('C', 'CF').index(c))) if el else None
    trs = {x: pair(x, '0050', TRk) for x in ('Q', 'QF', 'QR')}
    el2 = [x for x in ('Q', 'QF', 'QR') if trs[x][0] >= 15 and trs[x][1] > 1e-9]
    sel_q = max(el2, key=lambda x: (trs[x][1], -('Q', 'QF', 'QR').index(x))) if el2 else None
    out['train'] = dict(combo=trc, sel_combo=sel_c, single=trs, sel_single=sel_q)
    fc = out['div_C']['verdict'] == '有分散效果'; fq = out['beat_Q'][0] == '贏 0050' and out['corr_Q'] < 0.6
    sc = sel_c is not None and out[f'div_{sel_c}']['verdict'] == '有分散效果'
    sq = sel_q is not None and out[f'beat_{sel_q}'][0] == '贏 0050' and out[f'corr_{sel_q}'] < 0.6
    out['overall'] = '長期通過' if ((fc and sc) or (fq and sq)) else '不通過'
    # 主路徑分段表與 20 條中位數
    tab = {}
    for c in ('E0', 'Q', 'QF', 'QR', 'C', 'CF', 'C0'):
        tab[c] = dict(main={w: round(cagr(g(c, '100萬|+0'), w) * 100, 3) for w in (TRk, 'VA', FUk, 'EXT', 'O1526', 'H1', 'H2')},
                      mdd_main=round(mdd(g(c, '100萬|+0'), FUk) * 100, 3), mdd_med=round(float(np.median([mdd(g(c, k), FUk) for k in KEYS])) * 100, 3),
                      med={w: round(float(np.median([cagr(g(c, k), w) for k in KEYS])) * 100, 3) for w in (TRk, 'VA', FUk)},
                      VA_rng=(round(min(cagr(g(c, k), 'VA') for k in KEYS) * 100, 3), round(max(cagr(g(c, k), 'VA') for k in KEYS) * 100, 3)),
                      bears={k_: round(bear(g(c, '100萬|+0'), k_) * 100, 3) for k_ in BE5})
    tab['0050'] = dict(main={w: round(cagr(bench, w) * 100, 3) for w in (TRk, 'VA', FUk, 'EXT', 'O1526', 'H1', 'H2')}, mdd=round(mdd(bench, FUk) * 100, 3),
                       bears={k_: round(bear(bench, k_) * 100, 3) for k_ in BE5})
    out['table'] = tab
    RES[ds] = out
    say(f'===== {ds}'); [say(k, v) for k, v in out.items()]

# ---------------------------------------------------------------- 與 results.json 判定／配對比對（差的最大值）
def cmp_px():
    J = RJ['judge']['PX_v3_strict']; o = RES['PX']; dif = []
    for x in ('Q', 'QF', 'QR'):
        b = J['beat'][x]
        dif.append((f'beat {x}', o[f'beat_{x}'][0] == b['verdict'], abs(o[f'beat_{x}'][1] - b['VA_median'] * 100), o[f'beat_{x}'][2] == b['n_above']))
        dif.append((f'corr {x}', abs(o[f'corr_{x}'] - J['corr'][x]['main_FULL'])))
    for c in ('C', 'CF'):
        d_ = J['div'][c]
        dif.append((f'div {c}', o[f'div_{c}']['verdict'] == d_['verdict'], o[f'div_{c}']['nseg'] == d_['d_segments_passed'], abs(o[f'div_{c}']['VA_vs_E0'][1] - d_['VA_vs_E0']['med']),
                    o[f'div_{c}']['VA_vs_C0'][0] == d_['VA_vs_C0']['npos']))
    for pk in ('C-E0', 'C-C0', 'CF-C0', 'C0-E0', 'Q-0050', 'QF-Q', 'QR-Q', 'Q-E0'):
        for w in ('TR', 'VA', 'VA1', 'VA2', 'FULL', 'EXT'):
            m = o[f'pair_{pk}'][w]; r = J['pairs'][pk][w]
            dif.append((pk, w, m[0] == r['npos'], round(abs(m[1] - r['med']), 6), round(abs(m[2] - r['med_minus_med']), 6)))
    return dif


D = cmp_px()
mxd = max(max([v for v in t[1:] if isinstance(v, float)] or [0]) for t in D)
allb = all(all(v for v in t[1:] if isinstance(v, bool)) for t in D)
say('compare PX judge/pairs with results.json: all booleans equal', allb, 'max abs numeric diff (pp)', mxd)
J = RJ['judge']['XB_v3_strict']
say('XB researcher beat', {x: (J['beat'][x]['verdict'], round(J['beat'][x]['VA_median'] * 100, 3), J['beat'][x]['n_above'], round(J['beat'][x]['main_full_diff_pp'], 3)) for x in J['beat']},
    'div C', J['div']['C']['verdict'], 'sel', J['select_combo']['selected'], J['select_single']['selected'], J['overall'])
json.dump(RES, open(HERE / 'm2_out.json', 'w'), ensure_ascii=False, indent=1, default=str)
say('done', round(time.time() - t0, 1))
