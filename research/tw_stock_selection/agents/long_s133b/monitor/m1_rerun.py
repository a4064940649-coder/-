#!/usr/bin/env python3
"""MON-30 m1：LONG-S133B 獨立重算（不 import 研究員的 s133blong.py／run_long_s133b.py／probe_signal.py，也不 import 原 s133lib）。
只用引擎 longtool 的公開介面：T.panel、T.surge_rt、T.s10lib.make_signal_s10（取訊號列日期）、T.run(selector=, size=)、T.bench_nav。
籌碼（PLV、PCH、PD30、PD90、PDPCT90）、PIT 檢查、選股掛勾、傾斜倍數、區間統計、選格四條件、驗證三條件、DSR、20 條配對、P3、七段空頭
都是自己寫的。輸出 m1_out.pkl、m1_log.txt。執行：python3 -I -B m1_rerun.py
"""
import sys, glob, time, math, pickle, resource, gc
from pathlib import Path
from statistics import NormalDist
import numpy as np, pandas as pd
from scipy.special import ndtri

AG = Path('/home/user/-/research/tw_stock_selection/agents')
MON = AG / 'long_s133b/monitor'
META = AG.parent / 'raw/ext_ownership/upstream_tsd/data/meta'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                            # noqa: E402

LOG = open(MON / 'm1_log.txt', 'w')
T0 = time.time()


def log(*a):
    s = ' '.join(str(x) for x in a)
    s = f'[{time.time() - T0:7.1f}s {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024}MB] {s}'
    print(s, flush=True); LOG.write(s + '\n'); LOG.flush()


P, U = T.panel()
RT = T.surge_rt('B2')
IDX = P.IDX
COLS = pd.Index([str(c) for c in P.COLS])
log('panel', P.T, P.N, IDX[P.t0].date(), IDX[-1].date())

KS = {}
for sh in (0, 1, 2, 3):
    sg = T.s10lib.make_signal_s10(P, U, RT, shift=sh)
    KS[sh] = [int(x['k']) for x in sg['info']]
    del sg
allk = sorted(set(k for v in KS.values() for k in v))
log('signal rows', {s: len(v) for s, v in KS.items()}, 'unique', len(allk))

# ---------------------------------------------------------------- 原始資料（自己讀）
fs130 = sorted(glob.glob(str(META / 'insider_holding/irb130_*.csv.gz')))
i130 = pd.concat([pd.read_csv(f, dtype={'stock_id': str}) for f in fs130])
i130 = i130[i130.market == 'sii'].copy()
i130['published'] = pd.to_datetime(i130['published']); i130['ym'] = pd.PeriodIndex(i130['data_ym'], freq='M')
dup130 = int(i130.duplicated(['ym', 'stock_id']).sum())
pub_n = i130.groupby('ym')['published'].nunique()
PUB = i130.groupby('ym')['published'].max()
PLm = {m: g.drop_duplicates('stock_id', keep='last').set_index('stock_id')['ds_pledged_pct'].reindex(COLS).to_numpy(float) for m, g in i130.groupby('ym')}
log('irb130 sii rows', len(i130), 'months', len(PLm), PUB.index.min(), PUB.index.max(), 'dup', dup130, 'multi-published months', int((pub_n > 1).sum()))

fspd = sorted(glob.glob(str(META / 'insider_predeclare/insider_predeclare_*.csv.gz')))
pdx = pd.concat([pd.read_csv(f, dtype={'stock_id': str}, usecols=['market', 'declare_date', 'stock_id', 'method', 'shares']) for f in fspd])
MK = {'general', 'block', 'afterhours', 'auction'}
okm = pdx['method'].fillna('').map(lambda s: all(x in MK for x in s.split('+')))
pdx = pdx[(pdx.market == 'sii') & okm].copy()
pdx['declare_date'] = pd.to_datetime(pdx['declare_date']); pdx['shares'] = pd.to_numeric(pdx['shares'], errors='coerce').fillna(0.0)
pdx = pdx[pdx.stock_id.isin(set(COLS))]
log('predeclare sii market-trade rows (in panel cols)', len(pdx), pdx.declare_date.min().date(), pdx.declare_date.max().date())

fh = pd.concat([pd.read_csv(f, dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id', 'issued_shares'])
                for f in sorted(glob.glob(str(META / 'foreign_holding/foreign_holding_*.csv.gz')))])
fh = fh[fh.market == 'twse'].copy(); fh['date'] = pd.to_datetime(fh['date'])
FI = {d: g.drop_duplicates('stock_id', keep='last').set_index('stock_id')['issued_shares'].reindex(COLS).to_numpy(float) for d, g in fh.groupby('date')}
fdates = sorted(FI)

# ---------------------------------------------------------------- 籌碼（照 PREREG 第三節文字自己寫）
CH = {}; PIT = []
pd_dates = pdx['declare_date'].values
for k in allk:
    D = IDX[k].normalize()
    v = {}
    prev = [d for d in fdates if d < D]
    e1 = prev[-1] if len(prev) >= 2 else None        # 原寫法：j>=1 才取
    iss = FI[e1] if e1 is not None else np.full(P.N, np.nan)
    pubok = PUB[PUB < D]
    ym = pubok.index.max(); pub = pubok.loc[ym]
    plv = np.full(P.N, np.nan); pch = np.full(P.N, np.nan); prevpub = None
    if (D - pub).days <= 60:
        plv = PLm[ym].copy()
        if (ym - 3) in PLm:
            pch = plv - PLm[ym - 3]; prevpub = PUB.loc[ym - 3]
    v['PLV'] = plv; v['PCH'] = pch
    w90 = pdx[(pdx.declare_date < D) & (pdx.declare_date >= D - pd.Timedelta(days=90))]
    w30 = w90[w90.declare_date >= D - pd.Timedelta(days=30)]
    v['PD30'] = w30.groupby('stock_id').size().reindex(COLS).fillna(0).to_numpy(float)
    v['PD90'] = w90.groupby('stock_id').size().reindex(COLS).fillna(0).to_numpy(float)
    sh = w90.groupby('stock_id')['shares'].sum().reindex(COLS).fillna(0).to_numpy(float)
    with np.errstate(invalid='ignore', divide='ignore'):
        v['PDPCT90'] = np.where(iss > 0, sh / iss * 100, np.where(sh > 0, np.nan, 0.0))
    CH[k] = v
    PIT.append(dict(k=k, date=D, ym=str(ym), pub=pub, prevpub=prevpub, e1=e1, pdlast=(w90.declare_date.max() if len(w90) else None),
                    gap_pub=(D - pub).days, ym_back=(D.to_period('M') - ym).n))
PIT = pd.DataFrame(PIT)
rows900 = [(sh, k) for sh in KS for k in KS[sh]]
pk = PIT.set_index('k')
viol = 0
for sh, k in rows900:
    r = pk.loc[k]
    ok = (r.pub < r.date) and (r.prevpub is None or pd.isna(r.prevpub) or r.prevpub < r.date) and (r.e1 is None or r.e1 < r.date) and (r.pdlast is None or pd.isna(r.pdlast) or r.pdlast < r.date)
    viol += (not ok)
s0 = pk.loc[KS[0]]
log('PIT 900 rows violations', viol, '| shift0 gap pub', int(s0.gap_pub.min()), int(s0.gap_pub.max()), 'ym_back', sorted(s0.ym_back.unique()),
    '| all shifts ym_back', sorted(PIT.ym_back.unique()), 'gap', int(PIT.gap_pub.min()), int(PIT.gap_pub.max()))


# ---------------------------------------------------------------- 自己寫的橫斷面函式與掛勾
def my_nscore(x, mask):
    c = np.full(P.N, np.nan); c[mask] = 0.0
    ok = mask & np.isfinite(x); n = int(ok.sum())
    if n >= 5:
        r = pd.Series(x[ok]).rank(method='average').to_numpy()
        c[ok] = ndtri((r - 0.5) / n)
    return c


def my_z(v, mask):
    z = np.full(P.N, np.nan); ok = mask & np.isfinite(v)
    if ok.sum() < 5:
        return z
    x = v[ok]; sd = x.std()
    z[ok] = (x - x.mean()) / sd if sd > 0 else 0.0
    return z


def chip(k, sig, fin):
    v = CH[k]
    if sig == 'PLEDGE':
        return 0.5 * my_nscore(-v['PLV'], fin) + 0.5 * my_nscore(-v['PCH'], fin)
    return my_nscore(-v['PDPCT90'], fin)


def o_ma_of(c):
    cand = np.flatnonzero(c.eligible & P.F_MA60[c.k])
    o = cand[np.argsort(-c.score[cand], kind='mergesort')]
    assert np.array_equal(o, c.ranked_ma)
    return o


def make_sel(mode, sig, prm, rec):
    rec.setdefault('tg', {}); rec.setdefault('nflag', {}); rec.setdefault('WM', {})

    def sel(c):
        k = c.k; o = o_ma_of(c); r20 = P.RET20[k]
        if mode == 'excl':
            col, th = prm
            x = CH[k][col]
            bad = np.isfinite(x) & (x >= th)
            rec['nflag'][k] = int(bad[o[:20]].sum())
            pool = o[~bad[o]][:10]
        elif mode == 'rerank':
            top = o[:20]
            ns = my_z(c.score, c.eligible)[top] + prm * chip(k, sig, c.eligible)[top]
            order = sorted(range(len(top)), key=lambda i: (-ns[i], -c.score[top[i]], i))
            pool = top[order][:10]
        else:
            pool = o[:10]
        tgt = [int(j) for j in pool[r20[pool] > 0.10][:10]]
        rec['tg'][k] = tgt
        if mode in ('tilt', 'surge'):
            assert tgt == [int(j) for j in c.default_targets]
            if mode == 'tilt' and tgt:
                cs = chip(k, sig, c.eligible)
                mp = 1 + prm * np.clip(cs[tgt] / 2, -1, 1); m = mp / mp.mean()
                for j, mm in zip(tgt, m):
                    rec['WM'][(k, j)] = float(mm)
            return None
        return tgt
    return sel


def make_size(rec):
    rec['hit'] = 0; rec['miss'] = 0

    def size(c):
        key = (c.t - 1, c.j)
        rec['hit' if key in rec['WM'] else 'miss'] += 1
        return c.u * rec['WM'].get(key, 1.0)
    return size


GRID = []
for sig, ths in (('PLEDGE', (('PLV', 40.0), ('PLV', 60.0), ('PCH', 10.0))), ('PDSELL', (('PD30', 1.0), ('PD90', 1.0), ('PDPCT90', 0.5)))):
    for col, th in ths:
        GRID.append((f'excl|{sig}|{col}>={th:g}', 'excl', sig, (col, th)))
    for lam in (0.25, 0.5, 1.0):
        GRID.append((f'rerank|{sig}|{lam:g}', 'rerank', sig, lam))
    for a in (0.25, 0.5):
        GRID.append((f'tilt|{sig}|{a:g}', 'tilt', sig, a))
CELLS = [('base', 'base', None, None)] + GRID


def run1(mode, sig, prm, shift, cap, version='v3', cost='strict'):
    rec = {}
    sel = None if mode == 'base' else make_sel(mode, sig, prm, rec)
    size = make_size(rec) if mode == 'tilt' else None
    r = T.run(version=version, cost=cost, shift=shift, capital=cap, selector=sel, size=size)
    return r, rec


# ---------------------------------------------------------------- A0、8 個退化情形
OUT = dict(PIT=PIT, viol=viol)
ACC = {}
for ver, cst, fn in (('v3', 'strict', 'base_daily_v3.csv.gz'), ('v3', 'x2', 'base_daily_v3_x2.csv.gz'), ('v2', 'strict', 'base_daily_v2.csv.gz')):
    r, _ = run1('base', None, None, 0, 1e6, ver, cst)
    b = pd.read_csv(AG / 'long_base_v3' / fn, parse_dates=['date']).set_index('date')['navC']
    ACC[f'{ver}_{cst}'] = dict(days=len(b), same_index=bool((b.index == r.nav.index).all()),
                               cent_diff=int((np.round(b.values, 2) != np.round(r.nav.values, 2)).sum()), final=round(float(r.nav.iloc[-1]), 2), ntr=len(r.trades))
    if ver == 'v3' and cst == 'strict':
        BASE = r.nav.copy()
    del r
log('A0', ACC)
DEG = {}
for sig in ('PLEDGE', 'PDSELL'):
    col = 'PLV' if sig == 'PLEDGE' else 'PD30'
    for nm, mode, prm in (('excl_none', 'excl', (col, 1e9)), ('rerank_0', 'rerank', 0.0), ('tilt_0', 'tilt', 0.0), ('surge', 'surge', None)):
        r, rec = run1(mode, sig, prm, 0, 1e6)
        DEG[f'{sig}|{nm}'] = dict(bitwise=bool(np.array_equal(r.nav.values, BASE.values)), ntr=len(r.trades), warn=r.hook_warning_counts)
        del r
log('DEG', DEG)
OUT['ACC'] = ACC; OUT['DEG'] = DEG

# ---------------------------------------------------------------- 17 帳戶 × 20 條（v3 嚴）
CAPS = [6e5, 8e5, 1e6, 1.5e6, 2e6]
PATHS = [(f'{int(c / 1e4)}萬|+{s}', s, c) for s in (0, 1, 2, 3) for c in CAPS]
NAV = {}; TRD = {}; WARN = {}; DESC = {}
for name, mode, sig, prm in CELLS:
    for p, s, cap in PATHS:
        r, rec = run1(mode, sig, prm, s, cap)
        NAV[(name, p)] = r.nav.copy()
        if p == '100萬|+0':
            TRD[name] = r.trades[['code', 'ent_date', 'exit_date', 'why', 'pnl']].copy()
            WARN[name] = [dict(w) for w in r.hook_warnings]
            if mode != 'base':
                DESC[name] = dict(nflag=dict(rec.get('nflag', {})), tg=dict(rec.get('tg', {})), hit=rec.get('hit'), miss=rec.get('miss'),
                                  WM=dict(rec.get('WM', {})))
            else:
                DESC[name] = dict(signals=list(r.signals))
        del r; gc.collect()
    log('done', name)
OUT['NAV'] = NAV; OUT['TRD'] = TRD; OUT['WARN'] = WARN; OUT['DESC'] = DESC
OUT['bench'] = T.bench_nav()
pickle.dump(OUT, open(MON / 'm1_out.pkl', 'wb'))
log('saved m1_out.pkl')
