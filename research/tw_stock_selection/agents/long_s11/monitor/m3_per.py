#!/usr/bin/env python3
"""MON-28 m3：本益比反推 EPS（重點 1）獨立檢查。
(1) TTM＝收盤÷本益比 對 XBRL 四季 EPS 合計（2013Q4～2016Q4，快照＝訊號列＋10、與訊號列當天）；
(2) 反推 D＝TTM_q − TTM_{q−1} 對 XBRL D＝EPS_q − EPS_{q−4}：Spearman、正負號一致（2014Q1～2016Q4；訊號列與＋10 兩種快照）；
(3) 2011Q4～2013Q4 各快照：與上一快照相同的比例、快照後 5 個交易日內又變動的比例（快照太早的下限）；
(4) 虧損公司：XBRL TTM ≤ 0 的公司 PER 是否缺值；2014Q1 可選股票中分母不足的家數；
(5) PX 與 XB 的 SUE 在 2015Q3、2015Q4 是否不同（分母窗是否仍含本益比反推的 D）；
(6) 面板收盤＝本益比檔收盤（per_twse 2015 起有收盤欄）。
python3 -I -B m3_per.py"""
import sys, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent.parent; ROOT = AG.parent; RAW = ROOT / 'raw' / 'tsd_extra'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T  # noqa
OUT = open(HERE / 'm3_out.txt', 'w', encoding='utf-8')


def say(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); OUT.write(s + '\n')


P, U = T.panel(); IDX = P.IDX; iv = IDX.values; COLS = [str(c) for c in P.COLS]


def deadline(y, q):
    return {1: pd.Timestamp(y, 5, 15), 2: pd.Timestamp(y, 8, 14), 3: pd.Timestamp(y, 11, 14), 4: pd.Timestamp(y + 1, 3, 31)}[q]


def qrow(kq):
    y, q = kq // 4, kq % 4 + 1
    return int(np.searchsorted(iv, np.datetime64(deadline(y, q)), side='left')) + 1


per = []
for sub in ('per_twse_early', 'per_twse'):
    for p in sorted(glob.glob(str(RAW / sub / '*' / '*.parquet'))):
        if int(Path(p).parent.name) <= 2017:
            per.append(pd.read_parquet(p, columns=['date', 'code', 'close', 'per']))
per = pd.concat(per); per['date'] = pd.to_datetime(per.date); per = per.drop_duplicates(['date', 'code'])
per['per'] = per.per.astype(float).round(2)
PE = per.pivot(index='date', columns='code', values='per').reindex(columns=COLS)
PC = per.pivot(index='date', columns='code', values='close').reindex(columns=COLS)
CS = pd.DataFrame(P.C, index=IDX, columns=COLS)
# (6) 收盤一致
d6 = PC.loc['2015-01-05':'2017-12-29']; c6 = CS.reindex(d6.index)
m = d6.notna() & c6.notna()
rel = (np.abs(d6[m] / c6[m] - 1)).stack()
say('(6) panel close vs per_twse close 2015-2017: n', len(rel), 'share |rel|<1e-6', round(float((rel < 1e-6).mean()), 5), 'max rel', float(rel.max()))


def ttm(row):
    d = IDX[row]; pe = PE.loc[d]; return (CS.loc[d] / pe).where(pe > 0)


f = pd.read_parquet(AG / 'o_pead_margin_surprise_low_attention' / 'data' / 'fin_long.parquet', columns=['code', 'y', 'q', 'eps_s'])
f = f[f.code.str.match(r'^[1-9][0-9]{3}$')]; f['kq'] = f.y * 4 + f.q - 1
W = f.pivot(index='code', columns='kq', values='eps_s').reindex(index=COLS)
W = W.reindex(columns=np.arange(W.columns.min(), W.columns.max() + 1))
TTMX = W.T.rolling(4, min_periods=4).sum().T
DX = W - W.shift(4, axis=1)
say('(1) PER-implied TTM vs XBRL 4-quarter EPS sum (TTM_X>0, PER>0):')
for kq in range(2013 * 4 + 3, 2017 * 4):
    for lag in (0, 10):
        r = qrow(kq) + lag
        t = ttm(r); x = TTMX[kq]
        z = pd.concat([t, x], axis=1).dropna(); z = z[z.iloc[:, 1] > 0]
        rr = z.iloc[:, 0] / z.iloc[:, 1]
        say(f'  {kq // 4}Q{kq % 4 + 1} snap=signal row+{lag} ({IDX[r].date()}) n {len(z)} median ratio {rr.median():.5f} share within 1% {float((np.abs(rr - 1) < 0.01).mean()):.3f}'
            f' within 5% {float((np.abs(rr - 1) < 0.05).mean()):.3f}')
say('(2) D_PER vs D_XBRL:')
for kq in range(2014 * 4, 2017 * 4):
    for lag in (0, 10):
        dp = ttm(qrow(kq) + lag) - ttm(qrow(kq - 1) + lag)
        z = pd.concat([dp, DX[kq]], axis=1).dropna()
        sp = z.rank().corr().iloc[0, 1]; sg = float((np.sign(z.iloc[:, 0]) == np.sign(z.iloc[:, 1])).mean())
        say(f'  {kq // 4}Q{kq % 4 + 1} lag+{lag} n {len(z)} spearman {sp:.3f} sign agree {sg:.3f} share |diff|<0.02 {float((np.abs(z.iloc[:, 0] - z.iloc[:, 1]) < 0.02).mean()):.3f}')
# (3) 2011Q4～2013Q4 快照
SNAP = {2011 * 4 + 2: int(np.searchsorted(iv, np.datetime64('2012-01-02')))}
for kq in range(2011 * 4 + 3, 2014 * 4):
    SNAP[kq] = qrow(kq) + (15 if kq == 2012 * 4 + 1 else 10)
say('(3) snapshots 2011Q3～2013Q4 (date, n TTM>0, same as previous snapshot, changed within next 5 trading days, PE coverage of univ):')
for kq, r in SNAP.items():
    t = ttm(r); n = int(t.notna().sum())
    if kq - 1 in SNAP:
        tp = ttm(SNAP[kq - 1]); z = pd.concat([t, tp], axis=1).dropna(); same = float((np.abs(z.iloc[:, 0] / z.iloc[:, 1] - 1) < 2e-3).mean())
    else:
        same = float('nan')
    t5 = ttm(r + 5); z = pd.concat([t, t5], axis=1).dropna(); ch5 = float((np.abs(z.iloc[:, 1] / z.iloc[:, 0] - 1) >= 2e-3).mean())
    say(f'  {kq // 4}Q{kq % 4 + 1} {IDX[r].date()} n {n} same_prev {same:.3f} changed_next5 {ch5:.3f}  ≤2014-04-30 {IDX[r] <= pd.Timestamp("2014-04-30")}')
# (4) 虧損公司
r = SNAP[2013 * 4 + 3]; pe = PE.loc[IDX[r]]; x = TTMX[2013 * 4 + 3]
neg = x[x <= 0].index; pos = x[x > 0].index
say('(4) 2013Q4 snapshot: XBRL TTM<=0 firms', len(neg), 'with PER>0', int((pe.reindex(neg) > 0).sum()), '; XBRL TTM>0 firms', len(pos), 'with PER missing/<=0', int((~(pe.reindex(pos) > 0)).sum()))
# (5) PX vs XB 2015Q3/Q4 SUE
z = np.load('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon28/sue.npz', allow_pickle=True)
K0 = int(z['K0'])
for kq in (2015 * 4 + 2, 2015 * 4 + 3, 2016 * 4):
    a = z['Se_h'][:, kq - K0]; b = z['Se_x'][:, kq - K0]
    both = np.isfinite(a) & np.isfinite(b)
    say(f'(5) {kq // 4}Q{kq % 4 + 1}: PX SUE finite {int(np.isfinite(a).sum())} XB finite {int(np.isfinite(b).sum())} both {int(both.sum())} identical where both {bool(np.allclose(a[both], b[both], rtol=1e-12, atol=0))}'
        f' share differing {float((np.abs(a[both] - b[both]) > 1e-9 * np.abs(b[both])).mean()):.3f}')
import pickle
SIG = pickle.load(open('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon28/signals.pkl', 'rb'))
for s in range(1):
    px = {x['fq']: x['targets'] for x in SIG[('PX', s, 'Q')]['info']}; xb = {x['fq']: x['targets'] for x in SIG[('XB', s, 'Q')]['info']}
    for q in ('2015Q3', '2015Q4'):
        say(f'(5) Q targets {q} PX vs XB identical: {px.get(q) == xb.get(q)}  PX {px.get(q)}  XB {xb.get(q)}')
# (5b) 各腿 2015Q3、2015Q4 名單 PX 對 XB 差幾檔（位移 0）
for leg in ('Q', 'QF', 'QR'):
    px = {x['fq']: set(x['keep']) for x in SIG[('PX', 0, leg)]['info']}; xb = {x['fq']: set(x['keep']) for x in SIG[('XB', 0, leg)]['info']}
    say('(5b)', leg, 'keep-list names in PX not in XB', {q: len(px[q] - xb[q]) for q in ('2015Q3', '2015Q4', '2016Q1')})
OUT.close()
