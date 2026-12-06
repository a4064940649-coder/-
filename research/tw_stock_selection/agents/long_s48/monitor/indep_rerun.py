#!/usr/bin/env python3
"""MON-35 第二套跑法（LONG-S48 C1／C2）。python3 -I -B indep_rerun.py
不 import run_long_s48.py；不用研究員的 selector，也不用 longtool.run()／_signal()／simulate_lt（selector 掛勾路徑）；統計不用 longlib。
  資料：longtool.panel()、_set_version()、surge_rt()（只為載入同一份連續面板、v3／v2 漲跌停、SURGE 排名表）。
  進場訊號：s10lib.make_signal_s10 原檔（只取 sig／rank／info；它的 X 不用）。
  出場矩陣：本監控員依 PREREG 第三節文字自己重寫——
      M 日均線用 numpy 累積和自算（不用 stlib.rmean／pandas rolling；窗內任一 NaN → NaN，min_periods＝M），F＝G > MA（NaN 為 False）；
      每個訊號列 k：m＝該列營收月，s＝RT['S'].loc[m] 經 cslib.ins15_mask_row（15 日期限遮罩，與引擎同一資料規則），fin＝U[k] & s 有值，
      L_MA＝fin & 自算 F60[k]，依 s 由高到低（stable）；thr_N＝第 N 名分數（不足 N 檔 −∞）；
      續抱＝fin &（s ≥ thr_N）&（F_M[k]）；X[k,:]＝~續抱（只在訊號列）。
  引擎：s10lib.simulate_s10 原檔（sizing='W10'、sat_w 0.7、band 0.10、slots 10、cap 5%、lock False）。
  另：出場矩陣前視檢查（截斷資料重算均線）、交易層級分段持有天數／筆數（預測 4）、D4 集中度與禁買前 5／10 大贏家（引擎實跑）。
輸出：monitor/indep_rerun.json"""
import sys, json, time, resource, gc
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; S48 = HERE.parent; AG = S48.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
from longtool import COSTS
from s75lib import s10lib, cslib
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t00 = time.time()
LOG = open(HERE / 'indep_rerun.log', 'a', encoding='utf-8')
def log(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.write(s + '\n'); LOG.flush()
log('=== start', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
P, U = T.panel(); T._set_version('v3')
G = P.G

def my_ma(a, M):
    v = np.where(np.isfinite(a), a, 0.0); n = np.isfinite(a).astype(np.int32)
    cs = np.vstack([np.zeros((1, a.shape[1])), np.cumsum(v, axis=0)]); cn = np.vstack([np.zeros((1, a.shape[1]), np.int32), np.cumsum(n, axis=0)])
    out = np.full(a.shape, np.nan)
    sm = cs[M:] - cs[:-M]; cnt = cn[M:] - cn[:-M]
    mm = sm / M; mm[cnt < M] = np.nan
    out[M - 1:] = mm
    return out

FM = {}
for M in (20, 40, 60, 120):
    ma = my_ma(G, M)
    with np.errstate(invalid='ignore'):
        FM[M] = G > ma
    del ma
OUT = dict(method=__doc__)
OUT['my_F_vs_panel'] = dict(F60_ndiff=int((FM[60] != P.F_MA60).sum()), F20_ndiff=int((FM[20] != P.F_MA20).sum()) if hasattr(P, 'F_MA20') else None)
log('my F vs panel', OUT['my_F_vs_panel'])

NS = (15, 20, 25, 30, None); MS = (20, 40, 60, 120, None)
cid = lambda n, m: f"N{n if n else 'none'}_M{m if m else 'none'}"
CELLS = {cid(n, m): (n, m) for n in NS for m in MS if not (n is None and m is None)}
CK = 'N20_M60'
KEYS = [(c, s) for s in range(4) for c in (6e5, 8e5, 1e6, 1.5e6, 2e6)]
pk = lambda c, s: f'{int(c / 1e4)}萬|+{s}'
SEGS = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'full': ('2008-01', '2026-10'),
        'A_0801_1506': ('2008-01', '2015-06'), 'B_1507_1812': ('2015-07', '2018-12'), 'C_1001_1812': ('2010-01', '2018-12'),
        'V1_1901_2312': ('2019-01', '2023-12'), 'V2_2401_2610': ('2024-01', '2026-10'), 'P_1603_1812': ('2016-03', '2018-12')}
BEAR = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'),
        '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-07～2025-04': ('2024-07-01', '2025-04-30')}

def seg_slice(nav, a, b):
    idx = nav.index; pa, pb = pd.Period(a, 'M'), pd.Period(b, 'M')
    w = idx[(idx >= pa.to_timestamp()) & (idx <= pb.to_timestamp(how='end'))]
    pre = idx[idx < w[0]]; d0 = pre[-1] if len(pre) else w[0]
    return nav.loc[d0:w[-1]]
def seg(nav, a, b):
    s = seg_slice(nav, a, b); n = len(s) - 1
    return dict(CAGR=float((s.iloc[-1] / s.iloc[0]) ** (245 / n) - 1), maxDD=float((s / s.cummax() - 1).min()),
                CAGR_cal=float((s.iloc[-1] / s.iloc[0]) ** (365.25 / (s.index[-1] - s.index[0]).days) - 1))
def bears(nav):
    return {k: float((nav.loc[a:b] / nav.loc[a:b].cummax() - 1).min()) for k, (a, b) in BEAR.items()}

def build_X(sg, shift, RT, n, m, F60):
    S, av = RT['S'], RT['av']
    pmap = {str(p): p for p in S.index}
    X = np.zeros((P.T, P.N), bool)
    for x in sg['info']:
        k = int(x['k']); mm = pmap[x['month']]
        assert av[mm] + shift == k
        s = cslib.ins15_mask_row(P, mm, k, S.loc[mm].to_numpy())
        fin = U[k] & np.isfinite(s)
        lma = np.flatnonzero(fin & F60[k]); lma = lma[np.argsort(-s[lma], kind='stable')]
        keep = fin.copy()
        if n is not None:
            thr = s[lma[n - 1]] if len(lma) >= n else -np.inf
            sv = np.where(np.isfinite(s), s, -np.inf)
            keep &= sv >= thr
        if m is not None:
            keep &= FM[m][k]
        X[k, :] = ~keep
    return X

SIGC = {}
def signal(shift, rule='B2'):
    key = (shift, rule)
    if key not in SIGC:
        SIGC.clear()
        RT = T.surge_rt(rule)
        sg = s10lib.make_signal_s10(P, U, RT, shift=shift)
        sg = dict(sig=sg['sig'], rank=sg['rank'], info=sg['info'], sigrows=sg['sigrows'], SD=None, max_hold=None, RQ={})
        SIGC[key] = (sg, RT)
    return SIGC[key]

def sim(cell, shift=0, cap=1e6, cost='strict', rule='B2', block=None):
    sg, RT = signal(shift, rule)
    n, m = CELLS[cell]
    S3 = dict(sg); S3['X'] = build_X(sg, shift, RT, n, m, FM[60])
    kw = dict(cost=COSTS[{'strict': 'strict', 'x2': 'strict_x2'}[cost]], capital=cap, cap_pct=0.05, sat_w=0.7, lock=False, band=0.10, slots=10, sizing='W10')
    if block:
        kw['block'] = block
    nav, lg, st = s10lib.simulate_s10(P, S3, U, **kw)
    return nav, lg, st, S3['X']

fam = pd.read_csv(S48 / 'navs_family.csv.gz', index_col=0, parse_dates=True)
R = json.loads((S48 / 'results.json').read_text())
base = pd.read_csv(AG / 'long_base_v3' / 'base_daily_v3.csv.gz', index_col=0, parse_dates=True)['navC']

MY = {k: {} for k in CELLS}; CMP = {k: {} for k in CELLS}; TRD = {k: {} for k in CELLS}
LA = dict(rows_checked=0, ma_trunc_mismatch=0, x_nonsig_rows_true=0, rule_exit_not_after_sig=0, rule_exits=0)
sigrows_all = {}
rng = np.random.default_rng(35)
for s in range(4):
    for k in CELLS:
        for cap, ss in KEYS:
            if ss != s:
                continue
            key = pk(cap, s)
            nav, lg, st, X = sim(k, s, cap)
            col = fam[f'{k}|{key}']
            m = {g: seg(nav, a, b) for g, (a, b) in SEGS.items()}; m['bears'] = bears(nav)
            MY[k][key] = m
            rp = R['paths'][k][key]
            c = dict(n_diff_cents=int((nav.round(2).to_numpy() != col.to_numpy()).sum()), max_abs=float((nav - col).abs().max()), same_index=bool(nav.index.equals(col.index)),
                     max_metric_diff_pp=max(abs(m[g][f] - rp[g][f]) * 100 for g in SEGS for f in ('CAGR', 'maxDD', 'CAGR_cal')),
                     max_bear_diff_pp=max(abs(m['bears'][b] - rp['bears'][b]) * 100 for b in BEAR),
                     n_trades_mine=int(len(lg)), n_trades_results=rp['n_trades'])
            cl = lg[lg['why'] != 'open_end']
            c['hold_mean_diff'] = float(cl['hold_days'].mean() - rp['hold_mean']); c['n_closed_diff'] = int(len(cl) - rp['n_closed'])
            if k == CK and key == '100萬|+0':
                c['vs_base_v3_n_diff_cents'] = int((nav.round(2).to_numpy() != base.round(2).to_numpy()).sum()); c['vs_base_v3_max_abs'] = float((nav - base).abs().max())
            CMP[k][key] = c
            # 分段交易統計（預測 4）：已出場筆數依出場日、平均持有天數依出場日；另依進場日
            d = {}
            for g in ('train', 'valid'):
                a, b = SEGS[g]; a0 = pd.Period(a, 'M').to_timestamp(); b1 = pd.Period(b, 'M').to_timestamp(how='end')
                ce = cl[(cl['exit_date'] >= a0) & (cl['exit_date'] <= b1)]
                ae = lg[(lg['ent_date'] >= a0) & (lg['ent_date'] <= b1)]
                d[g] = dict(n_closed_by_exit=int(len(ce)), hold_mean_by_exit=float(ce['hold_days'].mean()), n_buys_by_entry=int(len(ae)),
                            hold_mean_by_entry_closed=float(ae[ae['why'] != 'open_end']['hold_days'].mean()))
            TRD[k][key] = d
            # 前視檢查（每條路徑抽 3 個訊号列）：截斷到 k 的資料重算均線，結果與全樣本相同；X 只在訊號列有值；rule 出場都在訊號列之後
            srows = np.flatnonzero(X.any(axis=1))
            sigset = set(int(x['k']) for x in signal(s)[0]['info'])
            LA['x_nonsig_rows_true'] += int(sum(1 for r_ in srows if int(r_) not in sigset))
            for r_ in rng.choice(srows, 3, replace=False):
                r_ = int(r_)
                for M in (20, 40, 60, 120):
                    mt = my_ma(G[max(0, r_ - M - 5):r_ + 1], M)[-1]
                    with np.errstate(invalid='ignore'):
                        LA['ma_trunc_mismatch'] += int(((G[r_] > mt) != FM[M][r_]).sum())
                LA['rows_checked'] += 1
            rl = lg[lg['why'] == 'rule']
            LA['rule_exits'] += int(len(rl))
            # rule 出場：exit_t−1 往回到最近的訊號列，該列 X 為 True（之後因跌停／無開盤順延）
            for et, j in zip(rl['exit_t'].to_numpy(), rl['j'].to_numpy()):
                prev = [q for q in sigset if q < et]
                q = max(prev)
                if not X[q, j]:
                    LA['rule_exit_not_after_sig'] += 1
            del nav, lg, st, X
        log(s, k, f'{time.time()-t00:.0f}s', rss(), 'MB')
OUT['lookahead'] = LA
OUT['compare_paths'] = CMP
allc = [c for k in CMP for c in CMP[k].values()]
OUT['overall'] = dict(n_paths=len(allc), n_paths_cent_equal=int(sum(c['n_diff_cents'] == 0 for c in allc)), max_abs_yuan=max(c['max_abs'] for c in allc),
                      max_metric_diff_pp=max(c['max_metric_diff_pp'] for c in allc), max_bear_diff_pp=max(c['max_bear_diff_pp'] for c in allc),
                      trades_equal_all=bool(all(c['n_trades_mine'] == c['n_trades_results'] for c in allc)),
                      max_hold_mean_diff=max(abs(c['hold_mean_diff']) for c in allc), max_n_closed_diff=max(abs(c['n_closed_diff']) for c in allc))
log('overall', json.dumps(OUT['overall'], ensure_ascii=False))

# ---------------- 自算家族統計與判定（PREREG 第六節）
PK = [pk(c, s) for c, s in KEYS]
med = lambda k, g, f='CAGR': float(np.median([MY[k][p][g][f] for p in PK]))
FAMS = dict(main24=list(CELLS), A16=[cid(n, m) for n in NS[:4] for m in MS[:4]], rank5=[cid(n, 60) for n in NS], ma5=[cid(20, m) for m in MS])
fams = {}
for g in SEGS:
    fams[g] = {}
    for fk, mem in FAMS.items():
        meds = {k: med(k, g) for k in mem}; fm = float(np.median(list(meds.values())))
        dds = {k: med(k, g, 'maxDD') for k in mem}
        allp = [MY[k][p][g]['CAGR'] for k in mem for p in PK]
        o = dict(current=meds[CK], rank=1 + sum(v > meds[CK] for v in meds.values()), rank_dd=1 + sum(v > dds[CK] for v in dds.values()),
                 fam_median=fm, fam_min=min(meds.values()), fam_max=max(meds.values()), P3_pp=(meds[CK] - fm) * 100,
                 all480_median=float(np.median(allp)), all480_p10=float(np.percentile(allp, 10)))
        r = R['families'][g][fk]
        o['diff_vs_results'] = dict(P3_pp=o['P3_pp'] - r['P3_pp'], rank=o['rank'] - r['current_rank'], rank_dd=o['rank_dd'] - r['current_rank_dd'],
                                    fam_median_pp=(fm - r['family_median']) * 100, all480_pp=(o['all480_median'] - r['all_paths_median']) * 100,
                                    p10_pp=(o['all480_p10'] - r['all_paths_p10']) * 100)
        fams[g][fk] = o
OUT['families_mine'] = fams
def pair(k, g):
    d = np.array([MY[k][p][g]['CAGR'] - MY[CK][p][g]['CAGR'] for p in PK]) * 100
    dd = np.array([MY[k][p][g]['maxDD'] - MY[CK][p][g]['maxDD'] for p in PK]) * 100
    npos, md = int((d > 1e-9).sum()), float(np.median(d))
    return dict(n_pos=npos, median_pp=md, maxdd_median_pp=float(np.median(dd)), label='好' if (npos >= 15 and md >= 2) else ('差' if (npos <= 5 and md <= -2) else '差不多'))
VS = {}
for k in CELLS:
    if k == CK:
        continue
    o = {g: pair(k, g) for g in SEGS}
    lt, lv = o['train']['label'], o['valid']['label']
    o['label'] = ('比現行好（兩段）' if lt == lv == '好' else ('比現行差（兩段）' if lt == lv == '差' else f'差不多／不一致（訓練{lt}、驗證{lv}）'))
    rv = R['cells'][k]['vs_current']
    o['match_results'] = bool(o['label'] == rv['label'] and all(o[g]['n_pos'] == rv[g]['n_pos'] and abs(o[g]['median_pp'] - rv[g]['median_pp']) < 1e-9 for g in SEGS))
    VS[k] = o
OUT['vs_current_mine'] = VS
OUT['vs_current_all_match'] = bool(all(v['match_results'] for v in VS.values()))
v_ok = lambda g, fk='main24': fams[g][fk]['P3_pp'] >= 3
OUT['verdict_mine'] = {fk: ('一致' if v_ok('train', fk) == v_ok('valid', fk) else '不一致') + ('偏樂觀' if v_ok('train', fk) else '沒被挑過') for fk in FAMS}
# 20 條中位數（Nnone_M20、Nnone_M120、現行）
SUM = {}
for k in ('N20_M60', 'Nnone_M20', 'Nnone_M120', 'N20_M120'):
    SUM[k] = dict(path_median={g: med(k, g) for g in ('train', 'valid', 'full')}, maxdd_median={g: med(k, g, 'maxDD') for g in ('train', 'valid', 'full')},
                  bears_median={b: float(np.median([MY[k][p]['bears'][b] for p in PK])) for b in BEAR},
                  main_path={g: MY[k]['100萬|+0'][g] for g in ('train', 'valid', 'full')}, main_bears=MY[k]['100萬|+0']['bears'])
    if k != CK:
        SUM[k]['vs_current'] = {g: VS[k][g] for g in SEGS}
OUT['summary'] = SUM
# 分段持有天數／筆數（預測 4），20 條中位數
TS = {}
for k in CELLS:
    TS[k] = {g: {f: float(np.median([TRD[k][p][g][f] for p in PK])) for f in ('n_closed_by_exit', 'hold_mean_by_exit', 'n_buys_by_entry', 'hold_mean_by_entry_closed')} for g in ('train', 'valid')}
OUT['trade_seg_medians'] = TS
del MY
gc.collect()

# ---------------- 成本×2 主路徑、Nnone_M20 成本×2 20 條、v2／MASK 主路徑
X2 = {}
for k in ('N20_M60', 'Nnone_M20', 'Nnone_M120'):
    nav, lg, st, X = sim(k, 0, 1e6, 'x2'); col = fam[f'{k}|x2|100萬|+0']
    X2[k] = dict(n_diff_cents=int((nav.round(2).to_numpy() != col.to_numpy()).sum()), max_abs=float((nav - col).abs().max()))
    del nav, lg, st, X
x2p = {k: {} for k in ('N20_M60', 'Nnone_M20')}
for s in range(4):
    for k in x2p:
        for cap, ss in KEYS:
            if ss == s:
                nav, lg, st, X = sim(k, s, cap, 'x2'); x2p[k][pk(cap, s)] = {g: seg(nav, *SEGS[g])['CAGR'] for g in ('train', 'valid', 'full')}; del nav, lg, st, X
for k in x2p:
    X2[k + '_20paths_median'] = {g: dict(mine=float(np.median([x2p[k][p][g] for p in PK])), results=R['cells'][k]['costx2_path_median'][g]) for g in ('train', 'valid', 'full')}
d = np.array([x2p['Nnone_M20'][p]['train'] - x2p['N20_M60'][p]['train'] for p in PK]) * 100
dv = np.array([x2p['Nnone_M20'][p]['valid'] - x2p['N20_M60'][p]['valid'] for p in PK]) * 100
X2['Nnone_M20_x2_vs_current'] = dict(train=[int((d > 1e-9).sum()), float(np.median(d))], valid=[int((dv > 1e-9).sum()), float(np.median(dv))])
OUT['costx2'] = X2
log('x2', json.dumps(X2, ensure_ascii=False)[:600])
SENS = {}
T._set_version('v2'); SIGC.clear()
nav, lg, st, X = sim('Nnone_M20', 0, 1e6); SENS['v2'] = {g: seg(nav, *SEGS[g])['CAGR'] for g in ('train', 'valid')}; del nav, lg, st, X
nav, lg, st, X = sim('N20_M60', 0, 1e6)
b2 = pd.read_csv(AG / 'long_base_v3' / 'base_daily_v2.csv.gz', index_col=0, parse_dates=True)['navC']
SENS['v2_current_vs_base_v2_n_diff_cents'] = int((nav.round(2).to_numpy() != b2.round(2).to_numpy()).sum()); del nav, lg, st, X
T._set_version('v3'); SIGC.clear()
nav, lg, st, X = sim('Nnone_M20', 0, 1e6, rule='MASK'); SENS['MASK'] = {g: seg(nav, *SEGS[g])['CAGR'] for g in ('train', 'valid')}; del nav, lg, st, X
SIGC.clear()
SENS['results'] = {kk: {g: R['cells']['Nnone_M20']['sens_main'][kk][g]['CAGR'] for g in ('train', 'valid')} for kk in ('v2|strict|B2', 'v3|strict|MASK')}
OUT['sens_main_Nnone_M20'] = SENS
log('sens', json.dumps(SENS, ensure_ascii=False))

# ---------------- D4 集中度（現行、Nnone_M20；主路徑 100 萬 位移 0）
D4 = {}
PER = {'full': ('2008-01', '2026-10'), 'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10')}
for k in ('N20_M60', 'Nnone_M20'):
    nav, lg, st, X = sim(k, 0, 1e6)
    tr = lg.copy(); tr['nav_pre'] = nav.reindex(P.IDX[tr['ent_t'].to_numpy() - 1]).to_numpy(); tr['c'] = tr['pnl'] / tr['nav_pre']
    o = {}
    for g, (a, b) in PER.items():
        a0 = pd.Period(a, 'M').to_timestamp(); b1 = pd.Period(b, 'M').to_timestamp(how='end')
        df = tr[(tr['ent_date'] >= a0) & (tr['ent_date'] <= b1)].sort_values('c', ascending=False)
        o[g] = dict(n=int(len(df)), top10_share=float(df['c'].iloc[:10].sum() / df['c'].sum()), top5_share=float(df['c'].iloc[:5].sum() / df['c'].sum()),
                    net_c=float(df['c'].sum()))
    top = tr.sort_values('c', ascending=False)
    o['top10_full'] = [dict(code=str(x.code), ent=str(x.ent_date.date()), exit=str(x.exit_date.date()), c=round(float(x.c) * 100, 2)) for x in top.iloc[:10].itertuples()]
    o['base'] = {g: seg(nav, *SEGS[g])['CAGR'] for g in ('train', 'valid', 'full')}
    for kk in (5, 10):
        blk = {}
        for x in top.iloc[:kk].itertuples():
            blk.setdefault(int(x.j), []).append((int(x.ent_t), int(x.exit_t)))
        nb, lb, sb, _ = sim(k, 0, 1e6, block=blk)
        o[f'ban_top{kk}'] = dict({g: seg(nb, *SEGS[g])['CAGR'] for g in ('train', 'valid', 'full')}, blk_dropped=int(sb['blk_dropped']), n_trades=int(len(lb)))
        del nb, lb, sb
    D4[k] = o
    del nav, lg, st, X
OUT['D4'] = D4
OUT['meta'] = dict(runtime_s=round(time.time() - t00, 1), maxrss_mb=rss(), finished=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
(HERE / 'indep_rerun.json').write_text(json.dumps(OUT, ensure_ascii=False, indent=1, default=float))
log('done', json.dumps(OUT['meta']))
