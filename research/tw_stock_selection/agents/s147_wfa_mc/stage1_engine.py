#!/usr/bin/env python3
"""S147 第一階段：照 S46 run.py 的鏈重跑 45 格「標準路徑」（100 萬、位移 0），存逐日淨值；並存正式交易明細的還原收盤路徑。
設定逐行取自 agents/s46_momentum_gate_family/run.py（不改任何既有檔）。用法：python3 -I -B stage1_engine.py"""
import sys, json, time, gc, itertools
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s147/cache')
CACHE.mkdir(parents=True, exist_ok=True)
OUT = HERE / 'out'; OUT.mkdir(exist_ok=True)
t0 = time.time()
sys.path.insert(0, str(AG / 's20_persistent_growth'))
import s20lib                                              # noqa: E402
from s20lib import s17lib, s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib, COSTS   # noqa: E402
for mod, attr in ((s20lib, 'S20'), (s17lib, 'S17'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                  (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
    setattr(mod, attr, CACHE)
assert cslib.DEADLINE_FIX is False and cslib.INS15_MASK is False
cslib.EXRIGHT_FIX = True
P = s20lib.load()
assert P.exright_fix
assert (P.T, str(P.IDX[-1].date())) == (2876, '2026-10-22'), '面板不符'
print('面板 N', P.N, '（S46 當時 2142；面板後來多了新上市代號，是否影響由下方逐位驗收判斷）', flush=True)
INNOV, _ = s4lib.innov_panel(P)
U = stlib.universe(P, 'twse') & ~INNOV
del INNOV
F = s17lib.rev_family(P, defs=['STD'])
s17lib.e50_fix_suspension(P)

# ---- 正式交易明細的還原收盤路徑（B4 用；G 只用比值，出場日補到實際 pnl）
tr = pd.read_csv(AG / 'official_nav' / 'out' / 'trades_E0.csv', dtype={'code': str})
codes = [str(c) for c in P.COLS]
pos = {c: i for i, c in enumerate(codes)}
G = np.asarray(P.G, float)
LMAX = int((tr.exit_t - tr.ent_t).max()) + 1
paths = np.full((len(tr), LMAX), np.nan)
for i, r in tr.iterrows():
    g = pd.Series(G[r.ent_t:r.exit_t + 1, pos[r.code]]).ffill().to_numpy()
    paths[i, :len(g)] = g / g[0]
    assert str(P.IDX[r.ent_t].date()) == r.ent_date and str(P.IDX[r.exit_t].date()) == r.exit_date
np.savez_compressed(OUT / 'trade_paths.npz', paths=paths, t0=int(P.t0), idx=np.array([str(d.date()) for d in P.IDX]))
print('trade paths', paths.shape, 'nan first col', int(np.isnan(paths[:, 0]).sum()), flush=True)

for a in ('H', 'L', 'VOL', 'CHG', 'HF', 'VOLF', 'adjH', 'HI240', 'MA60', 'nbar', 'F_HI', 'IDXC', 'AO', 'listed', 'NEARHI', 'V60', 'liq'):
    if hasattr(P, a):
        delattr(P, a)
S0 = F['S']['STD']; months = list(S0.index)
del F; gc.collect()
cslib.DEADLINE_FIX = True; cslib.INS15_MASK = True
AV = cslib.rev_avail_days(P, months, True)
RT = dict(S=S0, av=AV)
RET = {20: P.RET20}
for L in (10, 40):
    RET[L] = P.G / cslib.shift(P.G, L) - 1
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
TB = P.IDX[-1]; D19 = lastb('2019-01-01'); FULL0 = P.IDX[P.t0]
CELL = dict(sat_w=0.7, sizing='W10', lock=False)
GATES = (0.0, 0.05, 0.10, 0.15, 0.20); LBS = (10, 20, 40); DEPTHS = (8, 10, 12)
cid = lambda c: f'g{int(round(c[0]*100))}_L{c[1]}_D{c[2]}'


def signal(c, shift):
    g, L, D = c
    orig = P.RET20
    P.RET20 = RET[L]
    try:
        sg = s10lib.make_signal_s10(P, U, RT, shift=shift, depth=D, mom_lo=g, nsel=10)
    finally:
        P.RET20 = orig
    return sg


ref = json.loads((AG / 's46_momentum_gate_family' / 'results.json').read_text())['cells']
navs = {}; chk = {}
for c in itertools.product(GATES, LBS, DEPTHS):
    k = cid(c)
    sg = signal(c, 0)
    S2, ekw = s10lib.variant_S(sg, 'E0')
    nav, lg, st = s10lib.simulate_s10(P, S2, U, cost=COSTS['strict'], capital=1e6, **CELL, **ekw)
    m = dict(since2019=stlib.cagr(nav, D19, TB), full=stlib.cagr(nav, FULL0, TB), maxdd_full=stlib.maxdd(nav, FULL0, TB),
             n_closed=int((lg['why'] != 'open_end').sum()))
    r = ref[k]['main']
    ok = all(m[x] == r[x] for x in m)
    chk[k] = dict(m, bitwise=bool(ok))
    navs[k] = nav
    print(k, f"{m['since2019']:.4%}", 'bitwise' if ok else 'DIFF', flush=True)
    assert ok, f'{k} 與 S46 results.json 不同'
df = pd.DataFrame(navs).loc[FULL0:]
df.index.name = 'date'
df.to_csv(OUT / 'cell_navs.csv.gz', float_format='%.6f')
(OUT / 'stage1_check.json').write_text(json.dumps(dict(n_cells=len(chk), all_bitwise=all(v['bitwise'] for v in chk.values()), cells=chk,
                                                      runtime_s=round(time.time() - t0, 1)), ensure_ascii=False, indent=1))
print('done', df.shape, round(time.time() - t0, 1), 's')
