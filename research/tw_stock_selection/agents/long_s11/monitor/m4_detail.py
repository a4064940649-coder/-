#!/usr/bin/env python3
"""MON-28 m4：主路徑（PX、v3 嚴、100 萬、位移 0）細節獨立重算：交易明細對 trades_main、逐年、Q 勝負年、C−C0／C−E0 對數差逐年、拿掉最好一年、
最賺 5／10 筆占比、禁買最賺 5 筆、八項檢查、兩半重疊、SURGE 半比例、每筆統計、DSR（N＝4,404 與 4,403）、成本 ×2（Q、C）、
事件層選股（IC、前 1/5、前 10、對 0050，PX 與 XB）。訊號用 m1 自建，不 import 研究員程式。python3 -I -B m4_detail.py"""
import sys, pickle, json, math
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T   # noqa
import longlib as LB   # noqa  只用 dsr 公式
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon28')
OUT = open(HERE / 'm4_out.txt', 'w', encoding='utf-8')


def say(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); OUT.write(s + '\n'); OUT.flush()


P, U = T.panel(); T._set_version('v3'); IDX = P.IDX; iv = IDX.values; COLS = [str(c) for c in P.COLS]
SIG = pickle.load(open(SCR / 'signals.pkl', 'rb'))
RT = T.surge_rt('B2'); SG0 = T._signal(P, U, RT, 0, None)[0]
bench = T.bench_nav(); BI = bench.index


def sim(S, cap, cost='strict', block=None):
    return T.simulate_lt(P, S, U, cost=T.COSTS[cost], capital=cap, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10, ndiv=None,
                         idle='e50', H=None, block=block)


def bounds(a, b):
    pa, pb = pd.Period(a, 'M'), pd.Period(b, 'M')
    w = BI[(BI >= pa.to_timestamp()) & (BI <= pb.to_timestamp(how='end'))]
    return BI[BI < w[0]][-1], w[-1]


WD = {'TR': bounds('2014-05', '2018-12'), 'VA': bounds('2019-01', '2026-10'), 'FULL': bounds('2014-05', '2026-10')}
i0 = BI.get_loc(WD['FULL'][0]); iE = len(BI) - 1; im = (i0 + iE) // 2
WD['H1'] = (BI[i0], BI[im]); WD['H2'] = (BI[im], BI[iE])
FS = WD['FULL'][0]


def cagr(n, w):
    a, b = WD[w]; s = n.loc[a:b]; return (s.iloc[-1] / s.iloc[0]) ** (245 / (len(s) - 1)) - 1


R = {}
for nm, S, cap in (('E0', SG0, 1e6), ('E0h', SG0, 5e5), ('Q', SIG[('PX', 0, 'Q')], 1e6), ('QF', SIG[('PX', 0, 'QF')], 1e6), ('QR', SIG[('PX', 0, 'QR')], 1e6),
                   ('Qh', SIG[('PX', 0, 'Q')], 5e5), ('QFh', SIG[('PX', 0, 'QF')], 5e5)):
    R[nm] = sim(S, cap)
NV = {'E0': R['E0'][0], 'Q': R['Q'][0], 'QF': R['QF'][0], 'QR': R['QR'][0], 'C': R['E0h'][0] + R['Qh'][0], 'CF': R['E0h'][0] + R['QFh'][0],
      'C0': R['E0h'][0] + 5e5 * bench / bench.iloc[0]}
LG = {'E0': R['E0'][1], 'Q': R['Q'][1], 'QF': R['QF'][1], 'QR': R['QR'][1], 'C': pd.concat([R['E0h'][1].assign(sl='E0'), R['Qh'][1].assign(sl='Q')]),
      'CF': pd.concat([R['E0h'][1].assign(sl='E0'), R['QFh'][1].assign(sl='QF')]), 'C0': R['E0h'][1].assign(sl='E0')}
# 交易明細對照
TM = pd.read_csv(HERE.parent / 'trades_main.csv.gz')
for c in ('E0', 'Q', 'QF', 'QR', 'C', 'CF'):
    a = LG[c]; b = TM[TM.run == c]
    ka = sorted(zip(a.code.astype(str), pd.to_datetime(a.ent_date).dt.strftime('%Y-%m-%d'), np.round(a.pnl.astype(float), 0)))
    kb = sorted(zip(b.code.astype(str).str.zfill(4), b.ent_date, np.round(b.pnl.astype(float), 0)))
    say(f'trades {c}: mine {len(a)} researcher {len(b)} identical(code, entry date, pnl rounded) {ka == kb}')
# 逐年
def yearly(n):
    n = n.loc[FS:]; ye = n.groupby(n.index.year).last(); prev = n.iloc[0]; o = {}
    for y, v in ye.items():
        o[int(y)] = round(float(v / prev - 1) * 100, 1); prev = v
    return o


YR = {c: yearly(NV[c]) for c in NV}; YR['0050'] = yearly(bench)
say('yearly %:'); [say(' ', c, YR[c]) for c in YR]
win = [y for y in YR['Q'] if (NV['Q'].loc[FS:].groupby(NV['Q'].loc[FS:].index.year).last() / 1).index.size and YR['Q'][y] > YR['0050'][y]]
# 精確（不四捨五入）比較
def yearly_raw(n):
    n = n.loc[FS:]; ye = n.groupby(n.index.year).last(); prev = n.iloc[0]; o = {}
    for y, v in ye.items():
        o[int(y)] = float(v / prev - 1); prev = v
    return o


qy, by = yearly_raw(NV['Q']), yearly_raw(bench)
say('Q beats 0050 years', [y for y in qy if qy[y] > by[y]], 'lose', [y for y in qy if qy[y] <= by[y]])


def logdiff(a, b):
    x = (np.log(a) - np.log(b)).diff().loc[FS:].iloc[1:]
    return x, x.groupby(x.index.year).sum() * 100


for a, b in (('C', 'C0'), ('C', 'E0'), ('Q', '0050')):
    x, y = logdiff(NV[a], bench if b == '0050' else NV[b])
    say(f'logdiff {a}-{b}: pos {int((y > 0).sum())} neg {int((y < 0).sum())} total {y.sum():.2f} best {int(y.idxmax())} {y.max():.2f} years_pos {list(y.index[y > 0])}')
x, y = logdiff(NV['C'], NV['C0']); best = int(y.idxmax()); x2 = x.copy(); x2[x2.index.year == best] = 0
alt = NV['C0'].loc[FS:] * np.exp(np.r_[0.0, x2.cumsum().values])
say(f'drop best year {best}: FULL diff {(cagr(alt, "FULL") - cagr(NV["C0"], "FULL")) * 100:.2f} VA diff {(cagr(alt, "VA") - cagr(NV["C0"], "VA")) * 100:.2f}')
# 集中度
def top_share(c, n=5):
    lg = LG[c]; lg = lg[(lg.why != 'open_end') & (pd.to_datetime(lg.ent_date) > FS)].sort_values('pnl', ascending=False)
    gain = float(NV[c].iloc[-1] - NV[c].loc[FS])
    return float(lg.head(n).pnl.sum() / gain), list(lg.head(n).code.astype(str))


for c in ('E0', 'Q', 'C', 'C0'):
    s5, l5 = top_share(c, 5); s10, l10 = top_share(c, 10)
    say(f'top5 share FULL {c}: {s5 * 100:.1f}% {l5}; top10 {s10 * 100:.1f}% {l10}')


def block_top5(lg):
    x = lg[lg.why != 'open_end'].sort_values('pnl', ascending=False).head(5); o = {}
    for r in x.itertuples():
        o.setdefault(int(r.j), []).append((int(r.ent_t), int(r.exit_t)))
    return o


bl = {}
for c in ('E0', 'Q', 'C', 'C0'):
    blk = block_top5(LG[c])
    if c == 'E0':
        nb = sim(SG0, 1e6, block=blk)[0]
    elif c == 'Q':
        nb = sim(SIG[('PX', 0, 'Q')], 1e6, block=blk)[0]
    elif c == 'C':
        nb = sim(SG0, 5e5, block=blk)[0] + sim(SIG[('PX', 0, 'Q')], 5e5, block=blk)[0]
    else:
        nb = sim(SG0, 5e5, block=blk)[0] + 5e5 * bench / bench.iloc[0]
    bl[c] = (cagr(NV[c], 'VA') - cagr(nb, 'VA')) * 100
    say(f'block top5 {c}: VA loss {bl[c]:.2f}pp; blocked VA {cagr(nb, "VA") * 100:.2f} FULL {cagr(nb, "FULL") * 100:.2f} (0050 VA {cagr(bench, "VA") * 100:.2f} FULL {cagr(bench, "FULL") * 100:.2f})')
s5C, s5E = top_share('C')[0], top_share('E0')[0]
say('winners verdict C:', '較不依賴大贏家' if (s5C < s5E and bl['C'] < bl['E0']) else '沒有降低')
# 成本 ×2（Q、C、E0 主路徑）與八項（Q、C）
x2 = {'E0': sim(SG0, 1e6, 'strict_x2')[0], 'Q': sim(SIG[('PX', 0, 'Q')], 1e6, 'strict_x2')[0],
      'C': sim(SG0, 5e5, 'strict_x2')[0] + sim(SIG[('PX', 0, 'Q')], 5e5, 'strict_x2')[0]}
for c in x2:
    say(f'cost x2 {c}: VA {cagr(x2[c], "VA") * 100:.2f} FULL {cagr(x2[c], "FULL") * 100:.2f}; H1 {cagr(NV[c], "H1") * 100:.2f} H2 {cagr(NV[c], "H2") * 100:.2f} (0050 H1 {cagr(bench, "H1") * 100:.2f} H2 {cagr(bench, "H2") * 100:.2f})')
# 兩半重疊、SURGE 半比例
def holds(lg):
    H = {}
    for r in lg.itertuples():
        H.setdefault(int(r.j), []).append((int(r.ent_t), int(r.exit_t) + (1 if r.why == 'open_end' else 0)))
    return H


HE, HQ = holds(R['E0h'][1]), holds(R['Qh'][1])
rows = range(int(np.searchsorted(iv, np.datetime64(FS), side='right')), P.T, 5)
ov = []
for t in rows:
    a = {j for j, v in HE.items() if any(s <= t < e for s, e in v)}; b = {j for j, v in HQ.items() if any(s <= t < e for s, e in v)}
    if b:
        ov.append(len(a & b) / len(b))
say(f'overlap Q-half held also in SURGE-half (every 5 days): {np.mean(ov) * 100:.2f}%')
w = R['E0h'][0] / NV['C']
say('C surge-half weight', {d: round(float(w.loc[:d].iloc[-1]) * 100, 1) for d in ('2014-05-16', '2019-01-02', '2026-10-22')})
# 每筆統計
def tst(lg, a, b):
    x = lg[(lg.why != 'open_end') & (pd.to_datetime(lg.ent_date) > pd.Timestamp(a)) & (pd.to_datetime(lg.ent_date) <= pd.Timestamp(b))]
    return dict(n=len(x), win=round(float((x.ret > 0).mean()) * 100, 1), mean=round(float(x.ret.mean()) * 100, 2), median=round(float(x.ret.median()) * 100, 2),
                hold=round(float(x.hold_days.mean()), 1))


for c in ('Q', 'E0'):
    say(f'trade stats {c}: FULL {tst(LG[c], FS, IDX[-1])}; 2024~ {tst(LG[c], "2023-12-31", IDX[-1])}; ext {tst(LG[c], FS, "2015-10-31")}')
# DSR
def dsr(n, w, N):
    a, b = WD[w]; r = n.loc[a:b].pct_change().iloc[1:]
    sh = r.mean() / r.std(ddof=1) * math.sqrt(245)
    return sh, LB.dsr(sh, len(r), N, float(r.skew()), float(r.kurt() + 3))


for c, n in (('Q', NV['Q']), ('C', NV['C']), ('E0', NV['E0']), ('0050', bench)):
    a = dsr(n, 'VA', 4404); b = dsr(n, 'VA', 4403)
    say(f'DSR VA {c}: sharpe {a[0]:.3f} DSR N=4404 {a[1]:.4f} N=4403 {b[1]:.4f}')
# 事件層選股（m1 存的每季可選股票與 SUE⊥ 分數；持有＝執行日開盤到下一個執行日開盤，還原開盤＝開盤×還原收盤÷收盤）
EL = pickle.load(open(SCR / 'elig.pkl', 'rb'))
AO = P.O * P.G / P.C
tt = lambda v: float(np.mean(v) / (np.std(v, ddof=1) / np.sqrt(len(v))))
for ds in ('PX', 'XB'):
    L = EL[ds]; recs = []
    for i, (kq, k, w, sc) in enumerate(L):
        e0 = k + 1; e1 = min(L[i + 1][1] + 1, P.T - 1) if i + 1 < len(L) else P.T - 1
        r = AO[e1, w] / AO[e0, w] - 1; b50 = P.E50O[e1] / P.E50O[e0] - 1
        ok = np.isfinite(r); w2, r = w[ok], r[ok]; s_ = sc[w2]; o = np.argsort(-s_, kind='stable')
        t10 = r[o[:10]].mean(); q5 = r[o[:max(1, len(o) // 5)]].mean(); al = r.mean()
        ic = pd.Series(s_).rank().corr(pd.Series(r).rank())
        recs.append(dict(d=str(IDX[k].date()), q5a=q5 - al, t10a=t10 - al, q5b=q5 - b50, t10b=t10 - b50, ab=al - b50, ic=ic))
    df = pd.DataFrame(recs)
    for nm, m in (('all', df.d > ''), ('2014-05~2015-10', df.d < '2015-11-01'), ('2015-11~2018', (df.d >= '2015-11-01') & (df.d < '2019-01-01')),
                  ('2019~2023', (df.d >= '2019-01-01') & (df.d < '2024-01-01')), ('2024~', df.d >= '2024-01-01')):
        x = df[m]
        if len(x) < 3:
            continue
        say(f'event {ds} {nm} n {len(x)}: ' + ' '.join(f'{c} {x[c].mean() * (1 if c == "ic" else 100):.3f}(t {tt(x[c]):.2f})' for c in ('q5a', 't10a', 'q5b', 't10b', 'ab', 'ic')))
OUT.close()
