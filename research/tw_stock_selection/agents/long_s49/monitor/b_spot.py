#!/usr/bin/env python3
"""MON-36 B2／B4（LONG-S49）。python3 -I -B b_spot.py → b_spot.json（log 追加 b_spot.log）
B2：MA240、MA20 兩格主路徑（本監控員自寫訊號＋s10lib.simulate_s10，同 indep_rerun）的買進中，依年份分散抽 12 筆日期×代號：
    面板開盤 P.O、原始收盤 P.C、成交金額 P.AMT 對原始日 K（raw/pre2015 asoul_twse_2007_2015H1、raw/tsd_extra/daily）逐筆比對；
    另核：該筆訊號列 G[k] > 自算 MA_n[k]（進場條件成立）、RET20[k] > 10%。
    0050：P.E50 對 v2 e50_spliced.csv 4 個日期。
B4：(1) 0050 2025-06-18 一拆四在含息序列的日報酬；(2) navs_family 126 欄每日報酬最大值（不應超過 10%）；(3) MA240 主路徑最大單筆報酬那筆的持有期，個股含息報酬 P.R 是否有 |日報酬| > 10.5% 的日子。"""
import sys, json, time
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; S49 = HERE.parent; AG = S49.parent; RAW = AG.parent / 'raw'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
from longtool import COSTS
from s75lib import s10lib, cslib
P, U = T.panel(); T._set_version('v3'); RT = T.surge_rt('B2')
def fma(n):
    m = pd.DataFrame(P.G).rolling(n, min_periods=n).mean().to_numpy()
    with np.errstate(invalid='ignore'):
        return P.G > m, m
def sig(FE):
    S, av = RT['S'], RT['av']
    sg = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan); X = np.zeros((P.T, P.N), bool); info = []
    for mth in S.index:
        k0 = av[mth]
        if k0 >= P.T or k0 < 61:
            continue
        s = S.loc[mth].to_numpy()
        if int((U[k0] & np.isfinite(s)).sum()) < 50:
            continue
        k = k0; s = cslib.ins15_mask_row(P, mth, k, s); fin = U[k] & np.isfinite(s)
        okx = fin & P.F_MA60[k]; ox = np.flatnonzero(okx)[np.argsort(-s[okx], kind='stable')]
        oke = fin & FE[k]; oe = np.flatnonzero(oke)[np.argsort(-s[oke], kind='stable')]
        pool = oe[:10]; tgt = pool[P.RET20[k][pool] > 0.10][:10]
        sg[k, tgt] = True; rank[k, tgt] = s[tgt]; X[k, :] = True; X[k, ox[:20]] = False
        info.append(dict(month=str(mth), k=int(k), sig_date=str(P.IDX[k].date()), n_ma=int(okx.sum()), n_tgt=int(len(tgt)), targets=[str(P.COLS[j]) for j in tgt]))
    sr = np.zeros(P.T, bool); sr[[x['k'] for x in info]] = True
    return dict(sig=sg, rank=rank, X=X, SD=None, max_hold=None, info=info, RQ={}, sigrows=sr)
out = dict(B2_stock=[], B2_e50=[], B4={})
rng = np.random.default_rng(3649); pre = None; LG = {}
for n, npick in ((240, 6), (20, 6)):
    F, M = fma(n)
    nav, lg, st = s10lib.simulate_s10(P, sig(F), U, cost=COSTS['strict'], capital=1e6, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10)
    LG[n] = lg
    yrs = P.IDX[lg['ent_t'].to_numpy()].year
    for y in rng.choice(sorted(set(yrs)), npick, replace=False):
        x = lg[yrs == y]; i = int(rng.integers(len(x))); t = int(x['ent_t'].iloc[i]); j = int(x['j'].iloc[i]); k = int(x['sig_t'].iloc[i])
        d = P.IDX[t]; code = str(P.COLS[j])
        if d < pd.Timestamp('2015-07-01'):
            if pre is None:
                pre = pd.read_csv(RAW / 'pre2015' / 'asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, parse_dates=['date'])
            rr = pre[(pre.date == d) & (pre.code == code)]; src = 'asoul_twse_2007_2015H1'
        else:
            f = RAW / 'tsd_extra' / 'daily' / str(d.year) / f'{d:%Y-%m}.parquet'
            xx = pd.read_parquet(f, columns=['date', 'code', 'open', 'close', 'amount']); xx['date'] = pd.to_datetime(xx['date'])
            rr = xx[(xx.date == d) & (xx.code == code)]; src = f.name
        ro, rc, ra = [float(rr[c].iloc[0]) if len(rr) else None for c in ('open', 'close', 'amount')]
        out['B2_stock'].append(dict(cell=f'MA{n}', sig_date=str(P.IDX[k].date()), ent_date=str(d.date()), code=code, src=src,
                                    O_panel=float(P.O[t, j]), O_raw=ro, C_panel=float(P.C[t, j]), C_raw=rc, AMT_panel=float(P.AMT[t, j]), AMT_raw=ra,
                                    entry_cond_G_gt_MA=bool(P.G[k, j] > M[k, j]), ret20=float(P.RET20[k, j]), exec_is_sig_plus_1=bool(t == k + 1),
                                    match=bool(ro is not None and abs(ro - P.O[t, j]) < 1e-9 and abs(rc - P.C[t, j]) < 1e-9 and abs(ra - P.AMT[t, j]) < 0.5)))
    del F, M
sp = pd.read_csv(AG / 's75_continuous_2008_2026' / 'v2_2026-11-21' / 'e50_spliced.csv', parse_dates=['date']).set_index('date')['adj']
for ds in ('2009-06-10', '2013-12-02', '2021-05-12', '2026-10-22'):
    t = int(np.searchsorted(P.IDX.values, np.datetime64(ds)))
    out['B2_e50'].append(dict(date=str(P.IDX[t].date()), E50_panel=float(P.E50[t]), spliced=float(sp.loc[P.IDX[t]]), match=bool(abs(P.E50[t] - sp.loc[P.IDX[t]]) < 1e-6)))
e = pd.Series(P.E50, index=P.IDX).loc['2008-01-02':]; er = e.pct_change()
out['B4']['e50_split_2025'] = {str(k.date()): float(v) for k, v in er.loc['2025-06-09':'2025-06-20'].items()}
nf = pd.read_csv(S49 / 'navs_family.csv.gz', index_col=0, parse_dates=True); rt = nf.pct_change().iloc[1:]; mx = rt.abs().max()
out['B4']['navs_family_max_abs_daily'] = dict(value=float(mx.max()), col=str(mx.idxmax()), date=str(rt[mx.idxmax()].abs().idxmax().date()), n_cols_gt_10pct=int((mx > 0.10).sum()))
lg = LG[240]; b = lg.sort_values('ret', ascending=False).iloc[0]; j = int(b['j']); t0, t1 = int(b['ent_t']), int(b['exit_t'])
rr = P.R[t0 + 1:t1 + 1, j]
out['B4']['MA240_best_trade'] = dict(code=str(P.COLS[j]), ent=str(P.IDX[t0].date()), exit=str(P.IDX[t1].date()), ret=float(b['ret']),
                                     max_abs_daily_R=float(np.nanmax(np.abs(rr))), n_days_gt_10_5pct=int((np.abs(rr) > 0.105).sum()))
out['finished'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
(HERE / 'b_spot.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
with open(HERE / 'b_spot.log', 'a', encoding='utf-8') as f:
    f.write(json.dumps(out, ensure_ascii=False) + '\n')
print(sum(o['match'] for o in out['B2_stock']), '/', len(out['B2_stock']), 'entry_cond', sum(o['entry_cond_G_gt_MA'] and o['ret20'] > 0.1 and o['exec_is_sig_plus_1'] for o in out['B2_stock']),
      '| e50', sum(o['match'] for o in out['B2_e50']), '/4')
for o in out['B2_stock']:
    print(o['cell'], o['ent_date'], o['code'], o['O_panel'], o['O_raw'], o['C_panel'], o['C_raw'], round(o['AMT_panel']), o['AMT_raw'], o['match'])
print(json.dumps(out['B4'], ensure_ascii=False))
