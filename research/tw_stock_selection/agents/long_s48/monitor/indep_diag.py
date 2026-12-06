#!/usr/bin/env python3
"""MON-35：indep_rerun 的 6 條路徑差異診斷＋出場均線前視檢查（容差版）。python3 -I -B indep_diag.py
(1) 自算均線（numpy 累積和）與 stlib.rmean（pandas rolling）F 矩陣不同的格：用 math.fsum 精確窗和判定誰對；看是否都是 |G−MA| 極小（價格持平）的格。
(2) 前視：每個訊號列抽樣，只用 G[k−M+1..k]（math.fsum）算 MA，與研究員定義 rmean 全樣本 MA 比（相對差 ≤1e-12），F 在 |G−MA|>1e-9·G 處逐格相同。
(3) 6 條差異路徑：改用 rmean 的 F（PREREG 定義）重跑同一套第二跑法 → 對 navs_family 到分；並找出自算均線版第一筆不同的交易。
(4) 自算 vs_current 與 results 不同的格：列出。
輸出 monitor/indep_diag.json。"""
import sys, json, math, time
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; S48 = HERE.parent; AG = S48.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
from longtool import COSTS, K
from s75lib import s10lib, cslib
P, U = T.panel(); T._set_version('v3'); G = P.G
src = (HERE / 'indep_rerun.py').read_text()
ns = {}
exec(compile(src.split("FM = {}")[0].split("P, U = T.panel()")[1].replace("T._set_version('v3')\nG = P.G", ''), 'my_ma', 'exec'), dict(np=np), ns) if False else None
def my_ma(a, M):
    v = np.where(np.isfinite(a), a, 0.0); n = np.isfinite(a).astype(np.int32)
    cs = np.vstack([np.zeros((1, a.shape[1])), np.cumsum(v, axis=0)]); cn = np.vstack([np.zeros((1, a.shape[1]), np.int32), np.cumsum(n, axis=0)])
    out = np.full(a.shape, np.nan); sm = cs[M:] - cs[:-M]; cnt = cn[M:] - cn[:-M]; mm = sm / M; mm[cnt < M] = np.nan; out[M - 1:] = mm
    return out
OUT = {}
rng = np.random.default_rng(3535)
FR = {}; FMY = {}
for M in (20, 40, 60, 120):
    mr = K.stlib.rmean(G, M); mm = my_ma(G, M)
    with np.errstate(invalid='ignore'):
        fr = G > mr; fm = G > mm
    FR[M] = fr; FMY[M] = fm
    dif = np.argwhere(fr != fm)
    samp = dif[rng.choice(len(dif), min(400, len(dif)), replace=False)] if len(dif) else []
    exact_rmean = exact_mine = flat = 0
    for t, j in samp:
        w = G[t - M + 1:t + 1, j]
        ex = math.fsum(w.tolist()) / M
        fe = bool(G[t, j] > ex)
        exact_rmean += int(fe == fr[t, j]); exact_mine += int(fe == fm[t, j])
        flat += int(np.nanmax(w) == np.nanmin(w))
    with np.errstate(invalid='ignore'):
        rel = np.abs(G - mr) / np.abs(G)
    OUT[f'F{M}'] = dict(n_diff=int(len(dif)), sample=len(samp), sample_exact_agrees_rmean=exact_rmean, sample_exact_agrees_mine=exact_mine, sample_flat_window=flat,
                        max_rel_gap_at_diff=float(np.nanmax(rel[fr != fm])) if len(dif) else None)
    del mr, mm
print(json.dumps(OUT, ensure_ascii=False), flush=True)
# (2) 前視（容差版）
RT = T.surge_rt('B2')
la = dict(rows=0, cells=0, ma_rel_max=0.0, f_mismatch_beyond_tol=0)
for s in range(4):
    sg = s10lib.make_signal_s10(P, U, RT, shift=s)
    ks = [int(x['k']) for x in sg['info']]
    for k in rng.choice(ks, 15, replace=False):
        k = int(k)
        js = np.flatnonzero(U[k] & np.isfinite(G[k]))
        for M in (20, 40, 60, 120):
            mr = K.stlib.rmean(G[:k + 1], M)[-1]          # 只給 ≤ k 的資料
            full = K.stlib.rmean(G, M)[k]
            for j in js[:: max(1, len(js) // 80)]:
                w = G[k - M + 1:k + 1, j]
                if not np.isfinite(w).all():
                    continue
                ex = math.fsum(w.tolist()) / M
                la['ma_rel_max'] = max(la['ma_rel_max'], abs(full[j] - ex) / abs(ex), abs(mr[j] - ex) / abs(ex))
                if abs(G[k, j] - ex) > 1e-9 * abs(G[k, j]) and (G[k, j] > ex) != bool(FR[M][k, j]):
                    la['f_mismatch_beyond_tol'] += 1
                la['cells'] += 1
        la['rows'] += 1
OUT['lookahead_tol'] = la
print(json.dumps(la), flush=True)
# (3) 6 條路徑重跑（rmean F）
fam = pd.read_csv(S48 / 'navs_family.csv.gz', index_col=0, parse_dates=True)
def build_X(sg, shift, n, m, F):
    S, av = RT['S'], RT['av']; pmap = {str(p): p for p in S.index}
    X = np.zeros((P.T, P.N), bool)
    for x in sg['info']:
        k = int(x['k']); mm = pmap[x['month']]
        s = cslib.ins15_mask_row(P, mm, k, S.loc[mm].to_numpy()); fin = U[k] & np.isfinite(s)
        lma = np.flatnonzero(fin & F[60][k]); lma = lma[np.argsort(-s[lma], kind='stable')]
        keep = fin.copy()
        if n is not None:
            thr = s[lma[n - 1]] if len(lma) >= n else -np.inf
            keep &= np.where(np.isfinite(s), s, -np.inf) >= thr
        if m is not None:
            keep &= F[m][k]
        X[k] = ~keep
    return X
CELLS = {'Nnone_M20': (None, 20), 'Nnone_M40': (None, 40)}
BAD = [('Nnone_M20', 2e6, 3), ('Nnone_M40', 6e5, 1), ('Nnone_M40', 8e5, 1), ('Nnone_M40', 1e6, 1), ('Nnone_M40', 1.5e6, 1), ('Nnone_M40', 2e6, 1)]
res = {}
SG = {}
for cell, cap, s in BAD:
    if s not in SG:
        SG.clear(); SG[s] = s10lib.make_signal_s10(P, U, RT, shift=s)
    sg = dict(SG[s]); n, m = CELLS[cell]
    kw = dict(cost=COSTS['strict'], capital=cap, cap_pct=0.05, sat_w=0.7, lock=False, band=0.10, slots=10, sizing='W10')
    S3 = dict(sg); S3['X'] = build_X(sg, s, n, m, FR); nav_r, lg_r, _ = s10lib.simulate_s10(P, S3, U, **kw)
    S4 = dict(sg); S4['X'] = build_X(sg, s, n, m, FMY); nav_m, lg_m, _ = s10lib.simulate_s10(P, S4, U, **kw)
    col = fam[f'{cell}|{int(cap / 1e4)}萬|+{s}']
    xd = np.argwhere(S3['X'] != S4['X'])
    a = lg_r[['j', 'ent_t', 'exit_t', 'shares']].reset_index(drop=True); b = lg_m[['j', 'ent_t', 'exit_t', 'shares']].reset_index(drop=True)
    neq = [i for i in range(min(len(a), len(b))) if not a.iloc[i].equals(b.iloc[i])]
    first = None
    if neq:
        i = neq[0]
        first = dict(rmean=dict(code=str(P.COLS[a.j[i]]), ent=str(P.IDX[a.ent_t[i]].date()), exit=str(P.IDX[a.exit_t[i]].date()), shares=int(a.shares[i])),
                     mine=dict(code=str(P.COLS[b.j[i]]), ent=str(P.IDX[b.ent_t[i]].date()), exit=str(P.IDX[b.exit_t[i]].date()), shares=int(b.shares[i])))
    held_flip = []
    for t, j in xd:
        hold = ((lg_r.j == j) & (lg_r.ent_t <= t) & (lg_r.exit_t > t)).any() or ((lg_m.j == j) & (lg_m.ent_t <= t) & (lg_m.exit_t > t)).any()
        if hold:
            w = G[t - m + 1:t + 1, j]
            held_flip.append(dict(date=str(P.IDX[t].date()), code=str(P.COLS[j]), G=float(G[t, j]), window_flat=bool(np.nanmax(w) == np.nanmin(w)),
                                  X_rmean=bool(S3['X'][t, j]), X_mine=bool(S4['X'][t, j])))
    res[f'{cell}|{int(cap / 1e4)}萬|+{s}'] = dict(rmean_F_vs_navs_family_n_diff_cents=int((nav_r.round(2).to_numpy() != col.to_numpy()).sum()),
                                               rmean_F_max_abs=float((nav_r - col).abs().max()), myF_n_diff_cents=int((nav_m.round(2).to_numpy() != col.to_numpy()).sum()),
                                               X_cells_diff=int(len(xd)), held_flips=held_flip, first_trade_diff=first, n_trade_diff_rows=len(neq))
    print(cell, cap, s, json.dumps(res[f'{cell}|{int(cap / 1e4)}萬|+{s}'], ensure_ascii=False)[:600], flush=True)
OUT['six_paths'] = res
# (4)
O = json.loads((HERE / 'indep_rerun.json').read_text()); R = json.loads((S48 / 'results.json').read_text())
mm = {}
for k, v in O['vs_current_mine'].items():
    if not v['match_results']:
        rv = R['cells'][k]['vs_current']
        mm[k] = dict(label_mine=v['label'], label_results=rv['label'],
                     diffs={g: [v[g]['n_pos'], rv[g]['n_pos'], round(v[g]['median_pp'] - rv[g]['median_pp'], 4)] for g in ('train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812', 'C_1001_1812', 'V1_1901_2312', 'V2_2401_2610', 'P_1603_1812')
                            if v[g]['n_pos'] != rv[g]['n_pos'] or abs(v[g]['median_pp'] - rv[g]['median_pp']) > 1e-9})
OUT['vs_current_mismatch'] = mm
(HERE / 'indep_diag.json').write_text(json.dumps(OUT, ensure_ascii=False, indent=1, default=float))
print(json.dumps(mm, ensure_ascii=False))
