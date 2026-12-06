#!/usr/bin/env python3
"""LONG-S27：S27 期待區間用 2008～2026 長期帳戶重做。規格見 PREREG.txt（sha256 存 PREREG.sha256）。
只讀 long_base_v3 基底、long_s38 的 20 條路徑淨值、原 S27 results.json；只寫本資料夾 results.json、run_log.txt。
python3 -I -B run_long_s27.py"""
import json, hashlib, sys, time, resource
from pathlib import Path
import numpy as np, pandas as pd

T0 = time.time()
H = Path(__file__).resolve().parent
AG = H.parent
assert hashlib.sha256((H / 'PREREG.txt').read_bytes()).hexdigest() == (H / 'PREREG.sha256').read_text().split()[0], 'PREREG 與 sha256 不符'
sys.path.insert(0, str(AG / 'long_base_v3'))
import longlib as LB

LOG = []


def log(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True); LOG.append(s)


rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
QS = [5, 10, 25, 50, 75, 90, 95]
Q5 = [5, 25, 50, 75, 95]
NSIM, L = 10000, 60
SEED0 = 20261206


def pct(x, qs=QS):
    x = np.asarray(x, float)
    return {f'p{q}': float(np.percentile(x, q)) for q in qs}


# ------------------------------------------------------------------ 載入
b3 = LB.load_base('v3', 'strict'); b2 = LB.load_base('v2', 'strict'); bx = LB.load_base('v3', 'x2')
nav3 = b3['navC'].astype(float); e50 = b3['e50C'].astype(float)
PP = pd.read_csv(AG / 'long_s38' / 'nav_paths_v3.csv.gz', parse_dates=['date']).set_index('date')
pref = '衛星70｜0050占100|'
PC = [c for c in PP.columns if c.startswith(pref)]
PP = PP[PC].astype(float); PP.columns = [c[len(pref):] for c in PC]
PATHS = list(PP.columns); STD = '100萬|+0'

# ------------------------------------------------------------------ 驗收
acc = {}
w = LB.window(nav3, '2008-01', '2026-10')
acc['K1'] = dict(CAGR=w['CAGR'], maxDD=w['maxDD'], peak=w['dd_peak'], trough=w['dd_trough'],
                 ok=bool(abs(w['CAGR'] - 0.2344) < 1e-4 and abs(w['maxDD'] + 0.4991) < 1e-4 and w['dd_peak'] == '2008-05-19' and w['dd_trough'] == '2008-11-20'))
same_idx = bool(len(PP) == len(nav3) and (PP.index == nav3.index).all())
k2 = float((PP[STD] / nav3 - 1).abs().max()) if same_idx else float('nan')
acc['K2'] = dict(n_days=len(PP), same_dates=same_idx, max_rel=k2, ok=bool(same_idx and k2 < 1e-8))
acc['K3'] = dict(n_paths=len(PATHS), nan=int(PP.isna().sum().sum()), v2_same=bool((b2.index == b3.index).all()), x2_same=bool((bx.index == b3.index).all()))
acc['K3']['ok'] = bool(acc['K3']['n_paths'] == 20 and acc['K3']['nan'] == 0 and acc['K3']['v2_same'] and acc['K3']['x2_same'] and len(nav3) == 4618)
S38 = json.loads((AG / 'long_s38' / 'results.json').read_text(encoding='utf-8'))
k5 = {}; k5_mode = None
pth = S38.get('paths', {}).get('衛星70｜0050占100', {})
for p in PATHS:
    mine = LB.window(PP[p], '2008-01', '2026-10')['CAGR']
    ref = None
    if p in pth and 'win' in pth[p]:
        kk = [k for k in pth[p]['win'] if '全期' in k]
        if kk:
            ref = pth[p]['win'][kk[0]]['CAGR']; k5_mode = f'paths[..][win][{kk[0]}]'
    k5[p] = dict(mine=mine, ref=ref, diff=None if ref is None else abs(mine - ref))
if all(v['ref'] is not None for v in k5.values()):
    acc['K5'] = dict(mode=k5_mode, max_diff=max(v['diff'] for v in k5.values()), ok=bool(max(v['diff'] for v in k5.values()) < 1e-6))
else:
    med = S38['median20']['衛星70｜0050占100']['win']
    kk = [k for k in med if '全期' in k][0]
    mm = float(np.median([v['mine'] for v in k5.values()]))
    acc['K5'] = dict(mode=f'median20[win][{kk}]', mine_median=mm, ref=med[kk]['CAGR'], ok=bool(abs(mm - med[kk]['CAGR']) < 1e-6))
log('驗收', json.dumps({k: v.get('ok') for k, v in acc.items()}, ensure_ascii=False), acc['K2']['max_rel'], acc['K5'].get('max_diff'))
assert acc['K1']['ok'] and acc['K2']['ok'] and acc['K3']['ok'] and acc['K5']['ok'], acc

# ------------------------------------------------------------------ 資料表：20 條＋標準＋v2＋x2＋0050
DF = PP.copy()
DF['STDv3'] = nav3; DF['v2'] = b2['navC'].astype(float); DF['x2'] = bx['navC'].astype(float); DF['0050'] = e50
ME = DF.groupby(DF.index.to_period('M')).tail(1)
MEP = ME.index.to_period('M')
PERIODS = {'FULL': ('first', '2008-01', '2026-10'), 'P1507': ('2015-06', '2015-07', '2026-10'), 'P1602': ('2016-01', '2016-02', '2026-10'),
           'P19': ('2018-12', '2019-01', '2026-10'), 'P0815': ('first', '2008-01', '2015-06')}
PIDX = {'FULL': 0, 'P1507': 1, 'P1602': 2, 'P19': 3, 'P0815': 4}
BLOCKS = {'B6_12': (6, 12), 'B12': (12, 12), 'B24': (24, 24)}
BIDX = {'B6_12': 0, 'B12': 1, 'B24': 2}
SCEN = {'EFF': 0.0, 'HALF': 0.5, 'ZERO': 1.0}


def monthly(per):
    base, a, b = PERIODS[per]
    sel = ME[(MEP >= pd.Period(a, 'M')) & (MEP <= pd.Period(b, 'M'))]
    br = DF.iloc[[0]] if base == 'first' else ME[MEP == pd.Period(base, 'M')]
    assert len(br) == 1
    return pd.concat([br, sel])


def daily(per):
    m = monthly(per)
    return DF.loc[m.index[0]:m.index[-1]]


# ------------------------------------------------------------------ bootstrap
def boot_idx(T, nsim, rng, bmin, bmax):
    idx = np.empty((nsim, L), dtype=np.int32)
    for i in range(nsim):
        pos = 0
        while pos < L:
            bl = int(rng.integers(bmin, bmax + 1)); st = int(rng.integers(0, T))
            k = min(bl, L - pos)
            idx[i, pos:pos + k] = (st + np.arange(k)) % T
            pos += k
    return idx


def mdd_rows(N):
    return (N / np.maximum.accumulate(N, axis=1) - 1).min(axis=1)


def hstats(rs, rb, h):
    NS = np.concatenate([np.ones((rs.shape[0], 1)), np.cumprod(1 + rs[:, :h], axis=1)], axis=1)
    NB = np.concatenate([np.ones((rb.shape[0], 1)), np.cumprod(1 + rb[:, :h], axis=1)], axis=1)
    cs, cb = NS[:, -1] - 1, NB[:, -1] - 1
    ann = lambda c: (1 + c) ** (12 / h) - 1
    ms, mb = mdd_rows(NS), mdd_rows(NB)
    return dict(strat_cum=pct(cs), strat_ann=pct(ann(cs)), b0050_cum=pct(cb), b0050_ann=pct(ann(cb)),
                excess_ann=pct(ann(cs) - ann(cb)), excess_cum=pct(cs - cb, Q5),
                p_loss=float((cs < 0).mean()), p_0050_loss=float((cb < 0).mean()), p_lose_to_0050=float((cs < cb).mean()),
                maxdd=dict(p50=float(np.percentile(ms, 50)), p25=float(np.percentile(ms, 25)), p10=float(np.percentile(ms, 10)),
                           p5=float(np.percentile(ms, 5)), min=float(ms.min())),
                maxdd_0050=dict(p50=float(np.percentile(mb, 50)), p25=float(np.percentile(mb, 25)), p10=float(np.percentile(mb, 10)),
                                p5=float(np.percentile(mb, 5)), min=float(mb.min())))


def bootstrap(m, cols, bmin, bmax, seed):
    RS = (m[cols].to_numpy(float)[1:] / m[cols].to_numpy(float)[:-1] - 1).T      # (P, T)
    v = m['0050'].to_numpy(float); RB = v[1:] / v[:-1] - 1
    T = RB.shape[0]
    dbar = (RS - RB[None, :]).mean(axis=1)
    rng = np.random.default_rng(seed)
    pi = rng.integers(0, RS.shape[0], NSIM) if RS.shape[0] > 1 else np.zeros(NSIM, dtype=np.int64)
    idx = boot_idx(T, NSIM, rng, bmin, bmax)
    rs0 = RS[pi[:, None], idx]; rb = RB[idx]
    out = dict(T=int(T), seed=int(seed), n_paths=int(RS.shape[0]), dbar_monthly_median=float(np.median(dbar)),
               sample_mean_monthly_strat=float(RS.mean()), boot_mean_monthly_strat=float(rs0.mean()),
               sample_mean_monthly_0050=float(RB.mean()), boot_mean_monthly_0050=float(rb.mean()), scen={})
    for sc, k in SCEN.items():
        rs = rs0 - k * dbar[pi][:, None]
        out['scen'][sc] = {f'{h}m': hstats(rs, rb, h) for h in (12, 36, 60)}
    return out


BOOT = {}
for per in PERIODS:
    m = monthly(per)
    BOOT[per] = {}
    for bk, (a, b) in BLOCKS.items():
        BOOT[per][bk] = bootstrap(m, PATHS, a, b, SEED0 + 100 * PIDX[per] + BIDX[bk])
    log('bootstrap', per, 'T', BOOT[per]['B6_12']['T'], f'{time.time() - T0:.0f}s', rss(), 'MB')
SENS_BOOT = {}
mF = monthly('FULL')
for i, c in enumerate(['STDv3', 'v2', 'x2']):
    SENS_BOOT[c] = bootstrap(mF, [c], 6, 12, SEED0 + 900 + i)
log('bootstrap sens', f'{time.time() - T0:.0f}s', rss(), 'MB')


# ------------------------------------------------------------------ 滾動窗
def roll(mat, b, h, ann_k):
    """mat (P, N) 淨值、b (N,) 0050；h 步；ann_k＝每年步數。回傳每窗陣列。"""
    N = mat.shape[1]; n = N - h
    cs = mat[:, h:] / mat[:, :n] - 1; cb = b[h:] / b[:n] - 1
    ms = np.empty((mat.shape[0], n)); mb = np.empty(n)
    for i in range(n):
        seg = mat[:, i:i + h + 1]
        ms[:, i] = (seg / np.maximum.accumulate(seg, axis=1) - 1).min(axis=1)
        sb = b[i:i + h + 1]
        mb[i] = (sb / np.maximum.accumulate(sb) - 1).min()
    ann = lambda c: (1 + c) ** (ann_k / h) - 1
    return cs, cb, ann(cs), ann(cb), ms, mb


def roll_summary(cs, cb, as_, ab, ms, mb, n_steps, h):
    full = lambda x: dict(**pct(x), min=float(np.min(x)), max=float(np.max(x)))
    return dict(n_windows=int(len(cb)), eff_nonoverlap=float(n_steps / h), strat_cum=full(cs), strat_ann=full(as_), b0050_ann=full(ab),
                excess_ann=full(as_ - ab), p_loss=float((cs < 0).mean()), p_0050_loss=float((cb < 0).mean()),
                p_lose_to_0050=float((cs < cb).mean()), maxdd=full(ms), maxdd_0050=full(mb))


def rolling_block(D, steps, ann_k, extra_cols=()):
    cols = PATHS + ['STDv3'] + list(extra_cols)
    mat = D[cols].to_numpy(float).T; b = D['0050'].to_numpy(float)
    out = {}
    for h in steps:
        if mat.shape[1] - 1 < h:
            out[str(h)] = None; continue
        cs, cb, as_, ab, ms, mb = roll(mat, b, h, ann_k)
        ns = mat.shape[1] - 1
        r = dict(std=roll_summary(cs[20], cb, as_[20], ab, ms[20], mb, ns, h))
        npw = cs.shape[1]
        r['pool20'] = roll_summary(cs[:20].ravel(), np.tile(cb, 20), as_[:20].ravel(), np.tile(ab, 20), ms[:20].ravel(), np.tile(mb, 20), ns, h)
        per_path = [pct(as_[j], [5, 50, 95]) for j in range(20)]
        r['path20_ann_quantile_median'] = {k: float(np.median([pp[k] for pp in per_path])) for k in ('p5', 'p50', 'p95')}
        r['path20_ann_quantile_range'] = {k: [float(min(pp[k] for pp in per_path)), float(max(pp[k] for pp in per_path))] for k in ('p5', 'p50', 'p95')}
        for j, c in enumerate(extra_cols):
            r[c] = roll_summary(cs[21 + j], cb, as_[21 + j], ab, ms[21 + j], mb, ns, h)
        out[str(h)] = r
    return out


ROLL_D, ROLL_M, DDCMP = {}, {}, {}
for per in PERIODS:
    D = daily(per); m = monthly(per)
    ext = ('v2', 'x2') if per == 'FULL' else ()
    ROLL_D[per] = rolling_block(D, (245, 735, 1225), 245, ext)
    ROLL_M[per] = rolling_block(m, (12, 36, 60), 12, ())
    sd = D['STDv3'].to_numpy(float); sm = m['STDv3'].to_numpy(float)
    DDCMP[per] = dict(start=str(D.index[0].date()), end=str(D.index[-1].date()), n_days=int(len(D) - 1), n_months=int(len(m) - 1),
                      mdd_daily=float((sd / np.maximum.accumulate(sd) - 1).min()), mdd_monthend=float((sm / np.maximum.accumulate(sm) - 1).min()),
                      cagr245=float((sd[-1] / sd[0]) ** (245 / (len(sd) - 1)) - 1),
                      e50_cagr245=float((D['0050'].iloc[-1] / D['0050'].iloc[0]) ** (245 / (len(sd) - 1)) - 1))
    log('rolling', per, f'{time.time() - T0:.0f}s', rss(), 'MB')


# ------------------------------------------------------------------ 七段空頭
def bear_table(nav):
    nav = nav.astype(float); pos = {d: i for i, d in enumerate(nav.index)}; last = nav.index[-1]
    runmax = nav.cummax(); ddath = nav / runmax - 1
    out = {}
    for k, (a, b) in LB.BEARS.items():
        s = nav.loc[a:b]
        dd = s / s.cummax() - 1
        tr = dd.idxmin(); pk = s.loc[:tr].idxmax(); pkv = float(s[pk])
        after = nav.loc[tr:]; rec = after[after >= pkv]
        rd = rec.index[0] if len(rec) else None
        o = dict(window=[a, b], peak=str(pk.date()), trough=str(tr.date()), mdd=float(s[tr] / pkv - 1), seg_ret=float(s.iloc[-1] / s.iloc[0] - 1),
                 peak_to_trough_td=pos[tr] - pos[pk], recovered=None if rd is None else str(rd.date()),
                 trough_to_rec_td=None if rd is None else pos[rd] - pos[tr], peak_to_rec_td=None if rd is None else pos[rd] - pos[pk],
                 peak_to_rec_cal=None if rd is None else (rd - pk).days, unrecovered_td_to_end=None if rd is not None else pos[last] - pos[tr])
        sd_ = ddath.loc[a:b]; tr2 = sd_.idxmin(); pkv2 = float(runmax[tr2]); pk2 = nav.loc[:tr2].idxmax()
        after2 = nav.loc[tr2:]; rec2 = after2[after2 >= pkv2]; rd2 = rec2.index[0] if len(rec2) else None
        o['ath'] = dict(peak=str(pk2.date()), trough=str(tr2.date()), mdd=float(sd_.min()), recovered=None if rd2 is None else str(rd2.date()),
                        trough_to_rec_td=None if rd2 is None else pos[rd2] - pos[tr2], peak_to_rec_td=None if rd2 is None else pos[rd2] - pos[pk2],
                        unrecovered_td_to_end=None if rd2 is not None else pos[last] - pos[tr2])
        out[k] = o
    return out


BEAR = {c: bear_table(DF[c]) for c in ['STDv3', '0050', 'v2', 'x2']}
lbb = LB.bears(nav3)
k4 = max(abs(BEAR['STDv3'][k]['mdd'] - lbb[k]['mdd']) for k in lbb)
acc['K4'] = dict(max_diff=float(k4), ok=bool(k4 < 1e-12))
assert acc['K4']['ok'], acc['K4']
BP = {p: bear_table(DF[p]) for p in PATHS}
BEAR20 = {}
for k in LB.BEARS:
    md = [BP[p][k]['mdd'] for p in PATHS]; rt = [BP[p][k]['trough_to_rec_td'] for p in PATHS]
    rr = [x for x in rt if x is not None]
    BEAR20[k] = dict(mdd_median=float(np.median(md)), mdd_worst=float(min(md)), rec_td_median=float(np.median(rr)) if rr else None,
                     rec_td_max=int(max(rr)) if rr else None, n_unrecovered=int(sum(x is None for x in rt)),
                     ath_mdd_worst=float(min(BP[p][k]['ath']['mdd'] for p in PATHS)),
                     ath_rec_td_max=max([BP[p][k]['ath']['trough_to_rec_td'] for p in PATHS if BP[p][k]['ath']['trough_to_rec_td'] is not None], default=None),
                     ath_n_unrecovered=int(sum(BP[p][k]['ath']['trough_to_rec_td'] is None for p in PATHS)))
log('bears', f'{time.time() - T0:.0f}s')

# ------------------------------------------------------------------ 原 S27 並列
ORIG = json.loads((AG / 's27_expectation_ranges' / 'results.json').read_text(encoding='utf-8'))
O2 = ORIG['part2_simulation']
keys_o = ['strat_ann', 'b0050_ann', 'excess_ann', 'p_lose_to_0050', 'p_strat_loss', 'maxdd_p50', 'maxdd_p90', 'maxdd_p95']


def mine_row(per, bk, h):
    x = BOOT[per][bk]['scen']['EFF'][f'{h}m']
    return dict(strat_ann=x['strat_ann'], b0050_ann=x['b0050_ann'], excess_ann=x['excess_ann'], p_lose_to_0050=x['p_lose_to_0050'],
                p_strat_loss=x['p_loss'], maxdd_p50=x['maxdd']['p50'], maxdd_p90=x['maxdd']['p10'], maxdd_p95=x['maxdd']['p5'])


COMP = {}
for ok_, (per, bk) in {'main_2016_b6to12': ('P1602', 'B6_12'), 'sens_2016_b12': ('P1602', 'B12'), 'sens_2019_b6to12': ('P19', 'B6_12')}.items():
    COMP[ok_] = {f'{h}m': dict(orig={k: O2[ok_]['scenarios']['EFF'][f'{h}m'][k] for k in keys_o}, long_same_window=mine_row(per, bk, h),
                               long_FULL=mine_row('FULL', bk, h), long_P1507=mine_row('P1507', bk, h)) for h in (12, 36, 60)}

# ------------------------------------------------------------------ 區間寬度
WID = {}
for bk in BLOCKS:
    WID[bk] = {}
    for h in (12, 36, 60):
        row = {}
        for per in PERIODS:
            q = BOOT[per][bk]['scen']['EFF'][f'{h}m']['strat_ann']
            row[per] = dict(w90=q['p95'] - q['p5'], iqr=q['p75'] - q['p25'], p5=q['p5'], p50=q['p50'], p95=q['p95'])
        for ref in ('P1507', 'P19', 'P1602'):
            row[f'FULL_minus_{ref}'] = dict(w90_pp=(row['FULL']['w90'] - row[ref]['w90']) * 100, iqr_pp=(row['FULL']['iqr'] - row[ref]['iqr']) * 100,
                                           w90_ratio=row['FULL']['w90'] / row[ref]['w90'], iqr_ratio=row['FULL']['iqr'] / row[ref]['iqr'])
        WID[bk][f'{h}m'] = row
WID_R = {}
for h, hm in ((245, '12m'), (735, '36m'), (1225, '60m')):
    row = {}
    for per in PERIODS:
        q = ROLL_D[per][str(h)]['std']['strat_ann']
        row[per] = dict(w90=q['p95'] - q['p5'], iqr=q['p75'] - q['p25'], p5=q['p5'], p50=q['p50'], p95=q['p95'])
    for ref in ('P1507', 'P19'):
        row[f'FULL_minus_{ref}'] = dict(w90_pp=(row['FULL']['w90'] - row[ref]['w90']) * 100, iqr_pp=(row['FULL']['iqr'] - row[ref]['iqr']) * 100,
                                       w90_ratio=row['FULL']['w90'] / row[ref]['w90'], iqr_ratio=row['FULL']['iqr'] / row[ref]['iqr'])
    WID_R[hm] = row

# ------------------------------------------------------------------ 對外寫法（PREREG 第十一節規則）
EXT = {}
for h, hd in ((12, 245), (36, 735), (60, 1225)):
    bq = BOOT['FULL']['B6_12']['scen']['EFF'][f'{h}m']; rq = ROLL_D['FULL'][str(hd)]['std']
    EXT[f'{h}m'] = dict(common_p25_p75=[bq['strat_ann']['p25'], bq['strat_ann']['p75']],
                        possible_low=min(bq['strat_ann']['p5'], rq['strat_ann']['p5']), low_source='bootstrap' if bq['strat_ann']['p5'] <= rq['strat_ann']['p5'] else 'rolling',
                        possible_high=bq['strat_ann']['p95'], median=min(bq['strat_ann']['p50'], rq['strat_ann']['p50']),
                        median_source='bootstrap' if bq['strat_ann']['p50'] <= rq['strat_ann']['p50'] else 'rolling',
                        p_loss=bq['p_loss'], p_loss_rolling=rq['p_loss'], p_lose_to_0050=bq['p_lose_to_0050'], p_lose_to_0050_rolling=rq['p_lose_to_0050'],
                        maxdd_p50_monthend=bq['maxdd']['p50'], maxdd_p5_monthend=bq['maxdd']['p5'], rolling_maxdd_p50_daily=rq['maxdd']['p50'],
                        rolling_maxdd_p5_daily=rq['maxdd']['p5'])
rec_all = [(k, v['trough_to_rec_td']) for k, v in BEAR['STDv3'].items()]
EXT['hist'] = dict(full_mdd_daily=DDCMP['FULL']['mdd_daily'], longest_recovery_td=max((x for _, x in rec_all if x is not None), default=None),
                   longest_recovery_bear=max(((k, x) for k, x in rec_all if x is not None), key=lambda t: t[1], default=(None,))[0],
                   unrecovered=[k for k, x in rec_all if x is None])

# ------------------------------------------------------------------ 輸出
def rnd(o):
    if isinstance(o, float):
        return None if not np.isfinite(o) else round(o, 6)
    if isinstance(o, dict):
        return {str(k): rnd(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [rnd(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return rnd(float(o))
    return o


out = dict(topic='LONG-S27 期待區間 2008～2026 重做', PREREG_sha256=(H / 'PREREG.sha256').read_text().split()[0],
           CODE_sha256=(H / 'CODE.sha256').read_text().split()[0] if (H / 'CODE.sha256').exists() else None,
           n_trials_added=0, trial_ledger_cum=4293, units='小數（0.1234＝12.34%）；bootstrap／R-m 年化＝(1+累積)^(12/h)−1；R-d 年化＝(1+累積)^(245/h)−1',
           acceptance=acc, k5_detail=k5, periods={k: list(v) for k, v in PERIODS.items()}, blocks={k: list(v) for k, v in BLOCKS.items()},
           nsim=NSIM, horizon_max_months=L, bootstrap=BOOT, bootstrap_sens_single_path=SENS_BOOT, rolling_daily=ROLL_D, rolling_monthend=ROLL_M,
           period_dd_daily_vs_monthend=DDCMP, bears=BEAR, bears_20paths=BEAR20, bears_by_path=BP, compare_orig_s27=COMP,
           width_bootstrap=WID, width_rolling_daily=WID_R, external=EXT, deviations=[],
           meta=dict(runtime_s=round(time.time() - T0, 1), maxrss_mb=rss(), numpy=np.__version__, pandas=pd.__version__))
(H / 'results.json').write_text(json.dumps(rnd(out), ensure_ascii=False, indent=1), encoding='utf-8')
log('done', f'{time.time() - T0:.0f}s', rss(), 'MB')
(H / 'run_log.txt').write_text('\n'.join(LOG) + '\n', encoding='utf-8')
