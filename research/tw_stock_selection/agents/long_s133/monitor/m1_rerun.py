#!/usr/bin/env python3
"""MON-29 m1：LONG-S133 獨立重算（不 import 研究員的 s133long.py／run_long_s133.py／probe_signal.py）。
只 import 引擎 longtool（panel、surge_rt、run、_signal 內的原版訊號、COSTS、bench_nav）。籌碼、選股掛勾、傾斜倍數、區間統計、選格、驗證、
DSR、P3、七段空頭、集中度、原切法都是自己寫的。輸出 m1_out.pkl（逐日淨值、主路徑交易）與 m1_log.txt。python3 -I -B m1_rerun.py
"""
import sys, glob, time, math, pickle, resource, gc
from pathlib import Path
import numpy as np, pandas as pd
from scipy.special import ndtri

AG = Path('/home/user/-/research/tw_stock_selection/agents')
MON = AG / 'long_s133/monitor'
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
COLS = [str(c) for c in P.COLS]
log('panel', P.T, P.N)

# ---------------------------------------------------------------- 訊號列（原版 make_signal_s10，位移 0～3）
KS = {}
for sh in (0, 1, 2, 3):
    sg = T.s10lib.make_signal_s10(P, U, RT, shift=sh)
    KS[sh] = [int(x['k']) for x in sg['info']]
    del sg
allk = sorted(set(k for v in KS.values() for k in v))
log('signal rows', {s: len(v) for s, v in KS.items()}, 'unique', len(allk))

# ---------------------------------------------------------------- 籌碼（自己寫）
fh = pd.concat([pd.read_csv(f, dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id', 'issued_shares', 'foreign_shares', 'foreign_pct'])
                for f in sorted(glob.glob(str(META / 'foreign_holding/foreign_holding_*.csv.gz')))])
fh = fh[fh.market == 'twse']; fh['date'] = pd.to_datetime(fh['date'])
FPd = {d: g.set_index('stock_id') for d, g in fh.groupby('date')}
fdates = sorted(FPd)
ir = pd.concat([pd.read_csv(f, dtype={'stock_id': str}) for f in sorted(glob.glob(str(META / 'insider_holding/irb110_*.csv.gz')))])
ir = ir[ir.market == 'sii'].copy(); ir['published'] = pd.to_datetime(ir['published']); ir['ym'] = pd.PeriodIndex(ir['data_ym'], freq='M')
IRm = {m: g.set_index('stock_id') for m, g in ir.groupby('ym')}
PUB = ir.groupby('ym')['published'].first()
assert (ir.groupby('ym')['published'].nunique() == 1).all()
col_ix = pd.Index(COLS)


def vec(series):
    return series.reindex(col_ix).to_numpy(float)


CH = {}; PIT = []
for k in allk:
    D = IDX[k].normalize()
    v = {}
    # FH：最近一個「日期 < 訊號日」的月底 e1、前一個月底 e0（必須相鄰月份），e1 距訊號日 ≤ 45 天
    prev = [d for d in fdates if d < D]
    e1 = prev[-1]; e0 = prev[-2]
    ok = (D - e1).days <= 45 and (e1.to_period('M') - e0.to_period('M')).n == 1
    a1, a0 = FPd[e1], FPd[e0]
    v['FH'] = (vec(a1['foreign_pct']) - vec(a0['foreign_pct'])) if ok else np.full(P.N, np.nan)
    # 去掉股本變動的版本（描述用）：外資股數變化 ÷ e1 發行股數
    v['FH_adj'] = ((vec(a1['foreign_shares']) - vec(a0['foreign_shares'])) / vec(a1['issued_shares']) * 100) if ok else np.full(P.N, np.nan)
    v['iss_chg'] = vec(a1['issued_shares']) / vec(a0['issued_shares']) - 1
    # DSNET：已發布（published < 訊號日）的最新資料月 ym，ym−2..ym 三個月都要有，最新期發布距訊號日 ≤ 60 天
    okm = PUB[PUB < D]
    ym = okm.index.max(); pub = okm.loc[ym]
    dn = np.full(P.N, np.nan); dn_fhiss = np.full(P.N, np.nan)
    if (D - pub).days <= 60 and all(m in IRm for m in (ym - 2, ym - 1, ym)):
        nets = [vec(IRm[m]['ds_increase'] - IRm[m]['ds_decrease']) for m in (ym - 2, ym - 1, ym)]
        s3 = np.vstack(nets); okc = np.isfinite(s3).all(axis=0)
        iss = vec(IRm[ym]['issued_shares'])
        with np.errstate(invalid='ignore', divide='ignore'):
            dn = np.where(okc & (iss > 0), s3.sum(axis=0) / iss * 100, np.nan)
            # 分母改用外資月底快照（ym 月底）的發行股數（描述：分母口徑敏感度）
            fe = [d for d in fdates if d.to_period('M') == ym]
            if fe:
                iss2 = vec(FPd[fe[-1]]['issued_shares'])
                dn_fhiss = np.where(okc & (iss2 > 0), s3.sum(axis=0) / iss2 * 100, np.nan)
    v['DSNET'] = dn; v['DSNET_fhiss'] = dn_fhiss
    CH[k] = v
    PIT.append(dict(k=k, date=D, e1=e1, ym=str(ym), pub=pub, fh_ok=e1 < D, ds_ok=pub < D, fh_gap=(D - e1).days, ds_age=(D.to_period('M') - ym).n))
PIT = pd.DataFrame(PIT)
log('PIT rows', len(PIT), 'FH e1<D all', bool(PIT.fh_ok.all()), 'pub<D all', bool(PIT.ds_ok.all()),
    'fh_gap', PIT.fh_gap.min(), PIT.fh_gap.max(), 'ds months back', sorted(PIT.ds_age.unique()))
PIT_900 = sum(len(v) for v in KS.values())


# ---------------------------------------------------------------- 自己寫的橫斷面函式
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


def o_ma_of(c):
    cand = np.flatnonzero(c.eligible & P.F_MA60[c.k])
    o = cand[np.argsort(-c.score[cand], kind='mergesort')]
    assert np.array_equal(o, c.ranked_ma)
    return o


def make_sel(mode, sig, prm, rec, chipkey=None):
    ck = chipkey or sig
    rec.setdefault('tg', {}); rec.setdefault('nflag', {}); rec.setdefault('WM', {})

    def sel(c):
        k = c.k; o = o_ma_of(c); r20 = P.RET20[k]; x = CH[k][ck]
        if mode == 'excl':
            bad = np.isfinite(x) & (x <= prm)
            rec['nflag'][k] = int(bad[o[:20]].sum())
            pool = o[~bad[o]][:10]
        elif mode == 'rerank':
            top = o[:20]
            ns = my_z(c.score, c.eligible)[top] + prm * my_nscore(x, c.eligible)[top]
            order = sorted(range(len(top)), key=lambda i: (-ns[i], -c.score[top[i]], i))
            pool = top[order][:10]
        elif mode in ('tilt', 'surge'):
            pool = o[:10]
        tgt = [int(j) for j in pool[r20[pool] > 0.10][:10]]
        rec['tg'][k] = tgt
        if mode in ('tilt', 'surge'):
            assert tgt == [int(j) for j in c.default_targets]
            if mode == 'tilt' and tgt:
                cs = my_nscore(x, c.eligible)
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
        if key in rec['WM']:
            rec['hit'] += 1
        else:
            rec['miss'] += 1
        return c.u * rec['WM'].get(key, 1.0)
    return size


GRID = []
for sig, ths in (('FH', (-0.5, -1.0, -2.0)), ('DSNET', (-0.1, -0.5, -1.0))):
    for th in ths:
        GRID.append((f'excl|{sig}|{sig}<={th:g}', 'excl', sig, th))
    for lam in (0.25, 0.5, 1.0):
        GRID.append((f'rerank|{sig}|{lam:g}', 'rerank', sig, lam))
    for a in (0.25, 0.5):
        GRID.append((f'tilt|{sig}|{a:g}', 'tilt', sig, a))
CELLS = [('base', 'base', None, None)] + GRID


def run1(mode, sig, prm, shift, cap, version='v3', cost='strict', chipkey=None):
    rec = {}
    sel = None if mode == 'base' else make_sel(mode, sig, prm, rec, chipkey)
    size = make_size(rec) if mode == 'tilt' else None
    r = T.run(version=version, cost=cost, shift=shift, capital=cap, selector=sel, size=size)
    return r, rec


# ---------------------------------------------------------------- 驗收：基底＝long_base_v3；8 個退化情形
OUT = dict(PIT=PIT, PIT_900=PIT_900)
ACC = {}
for ver, cst, fn in (('v3', 'strict', 'base_daily_v3.csv.gz'), ('v3', 'x2', 'base_daily_v3_x2.csv.gz'), ('v2', 'strict', 'base_daily_v2.csv.gz')):
    r, _ = run1('base', None, None, 0, 1e6, ver, cst)
    b = pd.read_csv(AG / 'long_base_v3' / fn, parse_dates=['date']).set_index('date')['navC']
    ACC[f'base_{ver}_{cst}'] = dict(days=len(b), same_index=bool((b.index == r.nav.index).all()),
                                    cent_diff=int((np.round(b.values, 2) != np.round(r.nav.values, 2)).sum()), final=round(float(r.nav.iloc[-1]), 2), ntr=len(r.trades))
    if ver == 'v3' and cst == 'strict':
        BASE = r.nav.copy(); BASE_NTR = len(r.trades)
    del r
log('A0', ACC)
for sig in ('FH', 'DSNET'):
    for nm, mode, prm in (('excl_none', 'excl', -1e9), ('rerank_0', 'rerank', 0.0), ('tilt_0', 'tilt', 0.0), ('surge', 'surge', None)):
        r, rec = run1(mode, sig, prm, 0, 1e6)
        ACC[f'{sig}|{nm}'] = dict(bitwise=bool(np.array_equal(r.nav.values, BASE.values)), ntr=len(r.trades), base_ntr=BASE_NTR,
                                  warn=r.hook_warning_counts, blk_min=r.stats.get('blk_min'), hit=rec.get('hit'), miss=rec.get('miss'))
        del r
log('A1', {k: v for k, v in ACC.items() if '|' in k})
OUT['ACC'] = ACC

# ---------------------------------------------------------------- 17 帳戶 × 20 條（v3 嚴）
CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6)
NAV = {}; TRM = {}; STAT = {}; DESC = {}; WARN = {}
BASE_TG = None
for ci, (cid, mode, sig, prm) in enumerate(CELLS):
    for sh in (0, 1, 2, 3):
        for cap in CAPS:
            r, rec = run1(mode, sig, prm, sh, cap)
            p = f'{int(cap / 1e4)}萬|+{sh}'
            NAV[(cid, p)] = r.nav.values.copy()
            WARN[(cid, p)] = dict(r.hook_warning_counts, blk_min=r.stats.get('blk_min'), hit=rec.get('hit'), miss=rec.get('miss'))
            if p == '100萬|+0':
                TRM[cid] = r.trades[['code', 'ent_date', 'exit_date', 'pnl', 'ret', 'why']].copy()
                STAT[cid] = dict(r.stats)
                if mode != 'base':
                    DESC[cid] = dict(tg=rec.get('tg'), nflag=rec.get('nflag'), WM=rec.get('WM'))
            del r, rec
    gc.collect()
    log(f'[{ci + 1}/17] {cid}')
# 基底名單（位移 0）
sg0 = T.s10lib.make_signal_s10(P, U, RT, shift=0)
BASE_TG = {int(x['k']): [P.ci[q] for q in x['targets']] for x in sg0['info']}
del sg0
OUT.update(NAV=NAV, TRM=TRM, STAT=STAT, DESC=DESC, WARN=WARN, BASE_TG=BASE_TG, NAV_IDX=BASE.index)

# ---------------------------------------------------------------- FH 股本變動影響（描述）：用 FH_adj 重跑主路徑兩格；分母改外資快照的 DSNET 重跑凍結格
EXTRA = {}
for cid, mode, sig, prm, ck in (('excl|FH|FH<=-0.5', 'excl', 'FH', -0.5, 'FH_adj'), ('tilt|FH|0.5', 'tilt', 'FH', 0.5, 'FH_adj'),
                                 ('rerank|DSNET|1', 'rerank', 'DSNET', 1.0, 'DSNET_fhiss')):
    r, rec = run1(mode, sig, prm, 0, 1e6, chipkey=ck)
    EXTRA[cid + '|' + ck] = r.nav.values.copy(); del r
OUT['EXTRA'] = EXTRA
# 0050
OUT['BENCH'] = T.bench_nav().values.copy()
# FH 旗標中「只因股本變動」的比例（位移 0、站上 60MA 前 20 名）
fl = dict(n_flag=0, n_flag_adj_not=0, n_iss_up=0)
corr = []
for k in KS[0]:
    x = CH[k]['FH']; xa = CH[k]['FH_adj']; ic = CH[k]['iss_chg']
    m = U[k] & np.isfinite(x) & np.isfinite(xa)
    if m.sum() > 30:
        corr.append(pd.Series(x[m]).rank().corr(pd.Series(xa[m]).rank()))
OUT['FH_vs_adj_rankcorr'] = corr
d1 = []; d2 = []
for k in KS[0]:
    m = U[k] & np.isfinite(CH[k]['DSNET']) & np.isfinite(CH[k]['DSNET_fhiss'])
    if m.sum() > 30:
        d1.append(pd.Series(CH[k]['DSNET'][m]).rank().corr(pd.Series(CH[k]['DSNET_fhiss'][m]).rank()))
OUT['DSNET_vs_fhiss_rankcorr'] = d1
pickle.dump(OUT, open(MON / 'm1_out.pkl', 'wb'))
pickle.dump({k: CH[k] for k in KS[0]}, open('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon29_chips_shift0.pkl', 'wb'))
log('done')
