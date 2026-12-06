#!/usr/bin/env python3
"""MON-36 第二套跑法（LONG-S49 C1／C2／B3／D4）。python3 -I -B indep_rerun.py   → indep_rerun.json（log 追加到 indep_rerun.log）
不 import run_long_s49.py；不用研究員的 selector，也不用 longtool.run()／simulate_lt／longtool._signal；統計不用 longlib。
  資料：longtool.panel()（只為載入同一份連續面板）、longtool._set_version（v3／v2 漲跌停陣列）、longtool.surge_rt（SURGE 排名表，與均線無關）。
  均線：本監控員自己用 numpy 累積和寫的簡單均線（不用 stlib.rmean），F_MA_n＝G > MA_n（NaN→False）；另與 pandas rolling 版逐格比對（浮點邊界）。
  訊號：本監控員依 PREREG 第三節文字自寫 sig_mon()：每個營收月 m，k0＝av[m]（k0<61 或 ≥T 跳過；股池內有值 <50 檔跳過）、k＝k0＋位移、
        INS15 遮罩（cslib.ins15_mask_row）、fin＝股池&分數有值；o_en＝fin&F_MA_n 依分數由高到低（stable）；買進＝o_en 前 10 名中 RET20>10%；
        E0 的 X＝訊號列不在 o_ex（fin&P.F_MA60，依分數）前 20 名 ——「只改進場」。rank＝分數（同原 make_signal_s10）。
  引擎：s10lib.simulate_s10 原檔（W10、sat_w 0.7、5% 成交值上限、嚴成本／×2），與 MON-32 第二套跑法同一條路。
  統計：自寫 245 日年化、日曆天年化、段 MDD（含基底日）、七段空頭（段內）、家族 P1～P4、名次、判定字串、配對標籤。
  前視檢查：(a) 均線截斷測試：任一列 k 的 F_MA_n 只用 G[:k+1]（隨機 40 列 × 5 種 n 截斷重算逐格相同）；(b) 訊號列 k 的名單只讀第 k 列；引擎 k+1 開盤成交。
  D4：每格主路徑「規模中性前 10 筆占淨貢獻」＋引擎實跑禁買前 5／10 大贏家（原持有期間全程、名單遞補）。"""
import sys, json, time, resource, gc
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; S49 = HERE.parent; AG = S49.parent
LOG = open(HERE / 'indep_rerun.log', 'a', encoding='utf-8')
def log(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.write(s + '\n'); LOG.flush()
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
from longtool import COSTS
from s75lib import s10lib, cslib
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t00 = time.time()
log('==== start', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
P, U = T.panel(); T._set_version('v3')
RTS = {'B2': T.surge_rt('B2')}
log('panel', f'{time.time()-t00:.0f}s', rss(), 'MB')

# ---------------- 自寫均線
def ma_cumsum(G, n):
    T_, N_ = G.shape; out = np.full((T_, N_), np.nan)
    for j in range(N_):
        g = G[:, j]; ok = np.isfinite(g)
        # 連續 n 天都有值才算（同 rolling min_periods=n）
        c = np.concatenate([[0.0], np.cumsum(np.where(ok, g, 0.0))])
        cn = np.concatenate([[0], np.cumsum(ok.astype(int))])
        if T_ >= n:
            s = c[n:] - c[:-n]; cnt = cn[n:] - cn[:-n]
            v = np.where(cnt == n, s / n, np.nan)
            out[n - 1:, j] = v
    return out
MAS = (20, 40, 60, 120, 240, 'NONE')
cid = lambda n: f'MA{n}' if n != 'NONE' else 'NONE'
FMA = {}; ma_check = {}
for n in MAS:
    if n == 'NONE':
        FMA[n] = np.ones((P.T, P.N), bool); continue
    m1 = ma_cumsum(P.G, n)
    with np.errstate(invalid='ignore'):
        f1 = P.G > m1
    m2 = pd.DataFrame(P.G).rolling(n, min_periods=n).mean().to_numpy()
    with np.errstate(invalid='ignore'):
        f2 = P.G > m2
    ma_check[cid(n)] = dict(cells_diff_cumsum_vs_rolling=int((f1 != f2).sum()), max_abs_ma_diff=float(np.nanmax(np.abs(m1 - m2))))
    FMA[n] = f2                     # 判斷用 rolling 版（定義同 PREREG）；cumsum 版差異另記
    del m1, m2, f1
ma_check['F_MA60_eq_panel'] = bool(np.array_equal(FMA[60], P.F_MA60))
# 前視截斷測試
rng = np.random.default_rng(36)
ks = sorted(rng.integers(300, P.T - 1, 40).tolist())
trunc = {}
for n in (20, 40, 60, 120, 240):
    bad = 0
    for k in ks:
        g = P.G[max(0, k - n - 5):k + 1]
        m = pd.DataFrame(g).rolling(n, min_periods=n).mean().to_numpy()[-1]
        with np.errstate(invalid='ignore'):
            f = P.G[k] > m
        bad += int((f != FMA[n][k]).sum())
    trunc[cid(n)] = bad
ma_check['truncation_test_rows'] = len(ks); ma_check['truncation_test_cells_diff'] = trunc
log('ma_check', json.dumps(ma_check, ensure_ascii=False))

# ---------------- 自寫訊號
def sig_mon(n, shift, rule='B2', ban=None):
    RT = RTS[rule]; S, av = RT['S'], RT['av']; FE = FMA[n]
    sig = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan); X = np.zeros((P.T, P.N), bool)
    info = []; below = 0; ntot = 0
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
        s = cslib.ins15_mask_row(P, m, k, s)
        fin = U[k] & np.isfinite(s)
        okx = fin & P.F_MA60[k]
        ox = np.flatnonzero(okx)[np.argsort(-s[okx], kind='stable')]
        oke = fin & FE[k]
        if ban is not None:
            bk = ban.get(k1 := k + 1)
            if bk:
                oke = oke.copy(); oke[list(bk)] = False
        oe = np.flatnonzero(oke)[np.argsort(-s[oke], kind='stable')]
        pool = oe[:10]
        tgt = pool[P.RET20[k][pool] > 0.10][:10]
        sig[k, tgt] = True; rank[k, tgt] = s[tgt]
        X[k, :] = True; X[k, ox[:20]] = False
        below += int((~P.F_MA60[k, tgt]).sum()); ntot += len(tgt)
        info.append(dict(month=str(m), k=int(k), sig_date=str(P.IDX[k].date()), n_ma=int(okx.sum()), n_tgt=int(len(tgt)), targets=[str(P.COLS[j]) for j in tgt]))
    sigrows = np.zeros(P.T, bool); sigrows[[x['k'] for x in info]] = True
    return dict(sig=sig, rank=rank, X=X, SD=None, max_hold=None, info=info, RQ={}, sigrows=sigrows, _below=below, _ntot=ntot)

def sim(n, shift=0, cap=1e6, cost='strict', version='v3', rule='B2', ban=None):
    T._set_version(version)
    if rule not in RTS:
        RTS[rule] = T.surge_rt(rule)
    S = sig_mon(n, shift, rule, ban)
    nav, lg, st = s10lib.simulate_s10(P, S, U, cost=COSTS[{'strict': 'strict', 'x2': 'strict_x2'}[cost]], capital=cap, cap_pct=0.05,
                                      sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10)
    T._set_version('v3')
    return nav, lg, S

# ---------------- 自寫統計
def seg_slice(nav, a, b):
    idx = nav.index; pa, pb = pd.Period(a, 'M'), pd.Period(b, 'M')
    w = idx[(idx >= pa.to_timestamp()) & (idx <= pb.to_timestamp(how='end'))]
    pre = idx[idx < w[0]]; d0 = pre[-1] if len(pre) else w[0]
    return nav.loc[d0:w[-1]]
def seg(nav, a, b):
    s = seg_slice(nav, a, b); n = len(s) - 1
    days = (s.index[-1] - s.index[0]).days
    return dict(CAGR=float((s.iloc[-1] / s.iloc[0]) ** (245 / n) - 1), CAGR_cal=float((s.iloc[-1] / s.iloc[0]) ** (365.25 / days) - 1),
                maxDD=float((s / s.cummax() - 1).min()))
BEAR = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'),
        '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
def bears(nav):
    return {k: float((nav.loc[a:b] / nav.loc[a:b].cummax() - 1).min()) for k, (a, b) in BEAR.items()}
SEG = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'full': ('2008-01', '2026-10'),
       'A_0801_1506': ('2008-01', '2015-06'), 'B_1507_1812': ('2015-07', '2018-12'), 'C_1001_1812': ('2010-01', '2018-12'),
       'V1_1901_2312': ('2019-01', '2023-12'), 'V2_2401_2610': ('2024-01', '2026-10'), 'P_1603_1812': ('2016-03', '2018-12')}
def stats(nav):
    o = {g: seg(nav, a, b) for g, (a, b) in SEG.items()}; o['bears'] = bears(nav); return o

CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6); KEYS = [(c, s) for s in range(4) for c in CAPS]
pk = lambda c, s: f'{int(c / 1e4)}萬|+{s}'
MAIN = pk(1e6, 0)
R = json.loads((S49 / 'results.json').read_text())
fam = pd.read_csv(S49 / 'navs_family.csv.gz', index_col=0, parse_dates=True)
nm = pd.read_csv(S49 / 'nav_main.csv.gz', index_col=0, parse_dates=True)
base = {('v3', 'strict'): 'base_daily_v3.csv.gz', ('v3', 'x2'): 'base_daily_v3_x2.csv.gz', ('v2', 'strict'): 'base_daily_v2.csv.gz'}
out = dict(method=__doc__, ma_check=ma_check)

MY = {cid(n): {} for n in MAS}; CMP = {cid(n): {} for n in MAS}; LISTS = {}
for n in MAS:
    k = cid(n)
    for cap, s in KEYS:
        key = pk(cap, s)
        nav, lg, S = sim(n, s, cap)
        col = fam[f'{k}|{key}']
        m = stats(nav); MY[k][key] = m
        rp = R['paths'][k][key]
        c = dict(n_diff_cents=int((nav.round(2).to_numpy() != col.to_numpy()).sum()), max_abs=float((nav - col).abs().max()),
                 same_index=bool(nav.index.equals(col.index)), n_trades_mine=int(len(lg)), n_trades_results=int(rp['n_trades']),
                 max_cagr_maxdd_diff_pp=max(abs(m[g][f] - rp[g][f]) * 100 for g in SEG for f in ('CAGR', 'maxDD')),
                 max_cagr_cal_diff_pp=max(abs(m[g]['CAGR_cal'] - rp[g]['CAGR_cal']) * 100 for g in SEG),
                 max_bear_diff_pp=max(abs(m['bears'][b] - rp['bears'][b]) * 100 for b in BEAR))
        if key == MAIN:
            mc = nm[f'{k}_v3_main']
            c['main_vs_nav_main_max_abs'] = float((nav - mc).abs().max())
            LISTS[k] = dict(list_mean=float(np.mean([x['n_tgt'] for x in S['info']])), zero_months=int(sum(x['n_tgt'] == 0 for x in S['info'])),
                            n_signal_months=len(S['info']), below60_frac=(S['_below'] / S['_ntot']) if S['_ntot'] else None,
                            first_month=next((x['month'] for x in S['info'] if x['n_tgt'] > 0), None),
                            results=R['cells'][k]['lists_main'])
            if n == 60:
                for (v, cst), f in base.items():
                    if (v, cst) == ('v3', 'strict'):
                        b = pd.read_csv(AG / 'long_base_v3' / f, index_col=0, parse_dates=True)['navC']
                        c['vs_base_v3_n_diff_cents'] = int((nav.round(2).to_numpy() != b.round(2).to_numpy()).sum())
                        c['vs_base_v3_max_abs'] = float((nav - b).abs().max())
            # D4 集中度（規模中性：每筆報酬率）
            cl = lg[lg['why'] != 'open_end'] if 'why' in lg.columns else lg
            r_ = lg['ret'].to_numpy(float)
            top = np.sort(r_)[::-1]
            c['D4_n_trades'] = int(len(r_)); c['D4_ret_sum'] = float(r_.sum())
            c['D4_top10_ret_share_of_net'] = float(top[:10].sum() / r_.sum()) if r_.sum() > 0 else None
            pnl = lg['pnl'].to_numpy(float); tp = np.sort(pnl)[::-1]
            c['D4_top10_pnl_share_of_net'] = float(tp[:10].sum() / pnl.sum())
            MY[k]['_lg_main'] = lg[['ent_date', 'exit_date', 'j', 'ret', 'pnl']].copy()
        CMP[k][key] = c
        del nav, lg, S
    gc.collect()
    worst = max(CMP[k].values(), key=lambda c: c['n_diff_cents'])
    log(k, '20 paths: max n_diff_cents', worst['n_diff_cents'], 'max metric diff pp', max(c['max_cagr_maxdd_diff_pp'] for c in CMP[k].values()),
        f'{time.time()-t00:.0f}s', rss(), 'MB')

# ×2 主路徑（6 格）＋ v2／MASK 主路徑（6 格）
X2 = {}; SENS = {}
for n in MAS:
    k = cid(n)
    nav, lg, _ = sim(n, 0, 1e6, cost='x2')
    col = fam[f'{k}|x2|{MAIN}']
    X2[k] = dict(n_diff_cents=int((nav.round(2).to_numpy() != col.to_numpy()).sum()), max_abs=float((nav - col).abs().max()),
                 max_diff_pp=max(abs(seg(nav, *SEG[g])['CAGR'] - R['paths_x2'][k][MAIN][g]['CAGR']) * 100 for g in ('train', 'valid', 'full')))
    if n == 60:
        b = pd.read_csv(AG / 'long_base_v3' / base[('v3', 'x2')], index_col=0, parse_dates=True)['navC']
        X2[k]['vs_base_x2_n_diff_cents'] = int((nav.round(2).to_numpy() != b.round(2).to_numpy()).sum())
    SENS[k] = {}
    for ver, rule in (('v2', 'B2'), ('v3', 'MASK')):
        nav, lg, _ = sim(n, 0, 1e6, version=ver, rule=rule)
        m = {g: seg(nav, *SEG[g]) for g in ('train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812', 'C_1001_1812')}
        rr = R['cells'][k]['sens_main'][f'{ver}|strict|{rule}']
        SENS[k][f'{ver}|{rule}'] = dict(CAGR={g: m[g]['CAGR'] for g in m}, max_diff_pp_vs_results=max(abs(m[g]['CAGR'] - rr[g]['CAGR']) * 100 for g in m))
        if n == 60 and ver == 'v2':
            b = pd.read_csv(AG / 'long_base_v3' / base[('v2', 'strict')], index_col=0, parse_dates=True)['navC']
            SENS[k]['v2_vs_base_v2_n_diff_cents'] = int((nav.round(2).to_numpy() != b.round(2).to_numpy()).sum())
    del nav, lg
log('x2/v2/MASK done', json.dumps(X2, ensure_ascii=False), f'{time.time()-t00:.0f}s', rss(), 'MB')

# 主路徑口徑 v2／MASK 家族
def main_fam(get, seg_):
    v = {k: get(k)[seg_] for k in MY}; fm = float(np.median(list(v.values())))
    return dict(current=v['MA60'], family_median=fm, p3_pp=(v['MA60'] - fm) * 100, rank=int(1 + sum(x > v['MA60'] for x in v.values())))
sens_fam = {key: {g: main_fam(lambda k: SENS[k][key]['CAGR'], g) for g in ('train', 'valid', 'full')} for key in ('v2|B2', 'v3|MASK')}

# ---------------- 自寫家族判定
ALLK = list(MY); CK = 'MA60'; PK = [pk(c, s) for c, s in KEYS]
def med(D, k, g, f='CAGR'): return float(np.median([D[k][p][g][f] for p in PK]))
def family(D, g, members=None, f='CAGR'):
    mem = members or ALLK; meds = {k: med(D, k, g, f) for k in mem}; fm = float(np.median(list(meds.values())))
    allp = np.array([D[k][p][g][f] for k in mem for p in PK])
    return dict(current=meds[CK], family_median=fm, P3_pp=(meds[CK] - fm) * 100, rank=int(1 + sum(meds[x] > meds[CK] for x in mem)),
                rank_dd=int(1 + sum(med(D, x, g, 'maxDD') > med(D, CK, g, 'maxDD') for x in mem)),
                min=min(meds.values()), max=max(meds.values()), all120_median=float(np.median(allp)), all120_p10=float(np.percentile(allp, 10)), medians=meds)
def pair(D, k, g):
    d = np.array([D[k][p][g]['CAGR'] - D[CK][p][g]['CAGR'] for p in PK]) * 100
    dd = np.array([D[k][p][g]['maxDD'] - D[CK][p][g]['maxDD'] for p in PK]) * 100
    npos, md = int((d > 1e-9).sum()), float(np.median(d))
    return dict(n_pos=npos, median_pp=md, dd_median_pp=float(np.median(dd)), n_dd_shallower=int((dd > 1e-9).sum()),
                label='好' if (npos >= 15 and md >= 2) else ('差' if (npos <= 5 and md <= -2) else '差不多'))
VT = {True: '現行 60 日進場均線偏樂觀（被挑過）', False: '沒被挑過（不必因進場均線打折）'}
FAM = {g: family(MY, g) for g in SEG}
FAM['valid_cal'] = family(MY, 'valid', f='CAGR_cal'); FAM['full_cal'] = family(MY, 'full', f='CAGR_cal')
FAM5 = {g: family(MY, g, [k for k in ALLK if k != 'NONE']) for g in ('train', 'valid', 'full')}
a, b = FAM['train']['P3_pp'] >= 3, FAM['valid']['P3_pp'] >= 3
verdict = f'{VT[a]}（訓練段與驗證段一致）' if a == b else f'兩段不一致（訓練：{VT[a]}；驗證：{VT[b]}）'
PAIRS = {k: {g: pair(MY, k, g) for g in SEG} for k in ALLK if k != CK}
def comb(o):
    lt, lv = o['train']['label'], o['valid']['label']
    if lt == '好' and lv == '好':
        return '比現行好且兩段都正（長期）' if (o['V1_1901_2312']['median_pp'] > 0 and o['V2_2401_2610']['median_pp'] > 0) else '比現行好（兩段）'
    if lt == '差' and lv == '差':
        return '比現行差（兩段）'
    return f'差不多／不一致（訓練{lt}、驗證{lv}）'
LABELS = {k: comb(o) for k, o in PAIRS.items()}
NEIGH = {g: {x: (med(MY, CK, g) - med(MY, x, g)) * 100 for x in ('MA40', 'MA120')} for g in ('train', 'valid', 'full')}

# 與 results 比對
def fam_cmp(mine, theirs):
    return dict(P3_diff_pp=abs(mine['P3_pp'] - theirs['P3_pp']), rank_same=mine['rank'] == theirs['current_rank'],
                current_diff_pp=abs(mine['current'] - theirs['current_median']) * 100, family_median_diff_pp=abs(mine['family_median'] - theirs['family_median']) * 100,
                p10_diff_pp=abs(mine['all120_p10'] - theirs['all_paths_p10']) * 100)
cmp_fam = {g: fam_cmp(FAM[g], R['families'][g]) for g in FAM}
cmp_fam5 = {g: fam_cmp(FAM5[g], R['families_ma5_secondary'][g]) for g in FAM5}
cmp_labels = {k: [LABELS[k], R['cells'][k]['vs_current']['label'], LABELS[k] == R['cells'][k]['vs_current']['label']] for k in LABELS}
cmp_pairs = {k: max(max(abs(PAIRS[k][g]['median_pp'] - R['cells'][k]['vs_current'][g]['median_pp']), abs(PAIRS[k][g]['dd_median_pp'] - R['cells'][k]['vs_current'][g]['maxdd_median_pp']))
                    for g in SEG) for k in PAIRS}
cmp_pairs_npos = {k: all(PAIRS[k][g]['n_pos'] == R['cells'][k]['vs_current'][g]['n_pos'] and PAIRS[k][g]['n_dd_shallower'] == R['cells'][k]['vs_current'][g]['n_dd_shallower'] for g in SEG) for k in PAIRS}
cmp_bears_med = max(abs(float(np.median([MY[k][p]['bears'][bb] for p in PK])) - R['bears_table']['cell_20_median'][k][bb]) * 100 for k in ALLK for bb in BEAR)

# 主路徑另報（題 4）
mainrank = {g: {k: MY[k][MAIN][g]['CAGR'] for k in ALLK} for g in ('train', 'valid', 'full')}

# ---------------- D4：引擎實跑禁買前 5／10 大贏家（每格主路徑；原持有期間全程；名單遞補）
D4 = {}
for n in MAS:
    k = cid(n); lg = MY[k].pop('_lg_main')
    for kk in list(MY[k]):
        pass
    D4[k] = dict(top10_ret_share=CMP[k][MAIN]['D4_top10_ret_share_of_net'], top10_pnl_share=CMP[k][MAIN]['D4_top10_pnl_share_of_net'],
                 base=dict(train=MY[k][MAIN]['train']['CAGR'], valid=MY[k][MAIN]['valid']['CAGR'], full=MY[k][MAIN]['full']['CAGR']))
    lgs = lg.sort_values('ret', ascending=False)
    for nb in (5, 10):
        ban = {}
        for _, r in lgs.head(nb).iterrows():
            e0 = int(np.searchsorted(P.IDX.values, np.datetime64(pd.Timestamp(r['ent_date'])))); e1 = int(np.searchsorted(P.IDX.values, np.datetime64(pd.Timestamp(r['exit_date']))))
            for t in range(e0, e1 + 1):
                ban.setdefault(t, set()).add(int(r['j']))
        nav, lg2, _ = sim(n, 0, 1e6, ban=ban)
        D4[k][f'ban_top{nb}'] = dict(train=seg(nav, *SEG['train'])['CAGR'], valid=seg(nav, *SEG['valid'])['CAGR'], full=seg(nav, *SEG['full'])['CAGR'],
                                     banned=[str(P.COLS[int(j)]) + '@' + str(pd.Timestamp(d).date()) for j, d in zip(lgs.head(nb)['j'], lgs.head(nb)['ent_date'])])
        del nav, lg2
log('D4 done', f'{time.time()-t00:.0f}s', rss(), 'MB')
d4fam = {}
for nb in (5, 10):
    d4fam[f'ban_top{nb}'] = {g: main_fam(lambda k: D4[k][f'ban_top{nb}'], g) for g in ('train', 'valid', 'full')}
d4fam['no_ban'] = {g: main_fam(lambda k: D4[k]['base'], g) for g in ('train', 'valid', 'full')}

out.update(compare_paths=CMP, lists=LISTS, x2_main=X2, sens_main=SENS, sens_main_family=sens_fam,
           my_families={g: {x: v for x, v in FAM[g].items()} for g in FAM}, my_families_ma5=FAM5, my_verdict=verdict, results_verdict=R['verdict'],
           verdict_same=verdict == R['verdict'], cmp_families=cmp_fam, cmp_families_ma5=cmp_fam5, my_pairs=PAIRS, cmp_labels=cmp_labels,
           cmp_pairs_max_diff_pp=cmp_pairs, cmp_pairs_counts_equal=cmp_pairs_npos, cmp_bears_cell_median_max_diff_pp=cmp_bears_med,
           my_neighbours=NEIGH, main_path_cagr=mainrank, D4=D4, D4_main_path_family=d4fam,
           my_main_stats={k: MY[k][MAIN] for k in ALLK}, my_path_stats_MA20_MA240={k: MY[k] for k in ('MA20', 'MA240')},
           summary=dict(max_n_diff_cents_all_120=max(c['n_diff_cents'] for k in CMP for c in CMP[k].values()),
                        max_abs_all_120=max(c['max_abs'] for k in CMP for c in CMP[k].values()),
                        max_metric_diff_pp_all_120=max(c['max_cagr_maxdd_diff_pp'] for k in CMP for c in CMP[k].values()),
                        max_bear_diff_pp_all_120=max(c['max_bear_diff_pp'] for k in CMP for c in CMP[k].values()),
                        max_cal_diff_pp_all_120=max(c['max_cagr_cal_diff_pp'] for k in CMP for c in CMP[k].values())),
           runtime_s=round(time.time() - t00, 1), maxrss_mb=rss(), finished=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
(HERE / 'indep_rerun.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=lambda x: x.item() if hasattr(x, 'item') else str(x)))
log('summary', json.dumps(out['summary'], ensure_ascii=False), 'verdict_same', out['verdict_same'], verdict)
log('==== done', out['finished'], out['runtime_s'], 's', rss(), 'MB')
