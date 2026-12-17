#!/usr/bin/env python3
"""O-CAP-2 校準計算 K1～K4（SPEC 第三節；只看量與價格路徑，不看策略報酬）。輸出 calib.json。
用法：python3 -I -B calib.py"""
import json, gzip
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent
O6 = AG / 'o_open_impact_calib'; O5 = AG / 'o_exec_capacity_tiers'
EXP = json.loads((O6 / 'explore.json').read_text(encoding='utf-8'))
RHO = EXP['yahoo_open_volume']['rho_y_q0905_over_q0910']
CA = {int(k): v for k, v in EXP['yahoo_open_volume']['ca_y_share_by_dec'].items()}
BAD = set(EXP['step0_inventory']['5m_vs_official_volume_ratio_by_day']['anomalous_days_lt075_or_gt1'])
CAL = (pd.Timestamp('2024-02-15'), pd.Timestamp('2025-06-30')); VAL = (pd.Timestamp('2025-07-01'), pd.Timestamp('2026-04-01'))
rng = np.random.default_rng(20261217)

H = pd.read_parquet(O6 / 'raw' / 'tw5m_head.parquet'); Dd = pd.read_parquet(O6 / 'raw' / 'tw5m_daily.parquet')
H['date'] = pd.to_datetime(H.date); Dd['date'] = pd.to_datetime(Dd.date)
hm_all = ['09:00'] + [f'09:{m:02d}' for m in range(5, 60, 5)]
C = H.pivot_table(index=['code', 'date'], columns='hm', values='close').reindex(columns=hm_all)
Q = H.pivot_table(index=['code', 'date'], columns='hm', values='volume').reindex(columns=hm_all)
Hh = H.pivot_table(index=['code', 'date'], columns='hm', values='high'); Ll = H.pivot_table(index=['code', 'date'], columns='hm', values='low')
Oy = H[H.hm == '09:00'].set_index(['code', 'date'])['open']
X = pd.DataFrame(index=C.index)
X['full12'] = C.notna().all(axis=1) & Q.notna().all(axis=1)
X['y_open'] = Oy.reindex(C.index); X['q0905'] = Q['09:05']; X['c0955'] = C['09:55']
w5 = ['09:05', '09:10', '09:15', '09:20', '09:25']
tp = (Hh[w5] + Ll[w5] + C[w5]) / 3
X['vwap'] = (tp * Q[w5]).sum(axis=1) / Q[w5].sum(axis=1).replace(0, np.nan)
X = X.reset_index().merge(Dd[['code', 'date', 'vol_day', 'nbar']], on=['code', 'date'], how='left')
OF = pd.read_parquet(O6 / 'data' / 'official_daily.parquet'); OF['date'] = pd.to_datetime(OF.date)
X = X.merge(OF[['code', 'date', 'open', 'vol']].rename(columns={'open': 'o_off', 'vol': 'vol_off'}), on=['code', 'date'], how='left')
F = pd.read_parquet(O6 / 'data' / 'feat_all_2023.parquet').sort_values(['code', 'date']); g = F.groupby('code')
for c in ('V60', 'sig60', 'vrank'): F[c + '_l1'] = g[c].shift(1)
X = X.merge(F[['code', 'date', 'V60_l1', 'sig60_l1', 'vrank_l1', 'prevc', 'fin']], on=['code', 'date'], how='left')
X['V60sh'] = X.V60_l1 / X.prevc; X['dec'] = np.ceil(X.vrank_l1 / 30)
X['per'] = np.where((X.date >= CAL[0]) & (X.date <= CAL[1]), 'CAL', np.where((X.date >= VAL[0]) & (X.date <= VAL[1]), 'VAL', 'OUT'))
X['gap'] = X.o_off / X.prevc - 1
X['OA_b'] = np.where(X.nbar == 53, X.vol_off - X.vol_day - X.dec.map(CA) * X.vol_off - RHO * X.q0905, np.nan)
X['oa_share'] = X.OA_b / X.vol_off
X['x'] = X.OA_b.clip(lower=0) / X.V60sh
X['rev'] = np.log(X.vwap / X.o_off); X['rev55'] = np.log(X.c0955 / X.o_off)
ALL = X.copy()                                   # K4 用（不設前 300 池限制）
U = ((X.vrank_l1 <= 300) & X.full12 & (X.nbar >= 50) & (X.vol_off > 0) & (X.sig60_l1 > 0) & np.isfinite(X.V60sh) & (X.fin == False)
     & (np.abs(X.y_open / X.o_off - 1) <= 0.005) & ~X.date.dt.strftime('%Y-%m-%d').isin(BAD) & X.per.isin(['CAL', 'VAL']))
X = X[U].copy()
X['ag'] = X.gap - X.groupby('date').gap.transform('median')
X['revd'] = X.rev - X.groupby('date').rev.transform('median'); X['rev55d'] = X.rev55 - X.groupby('date').rev55.transform('median')
OUT = dict(n_stockdays=int(len(X)), n_days=int(X.date.nunique()), n_CAL=int((X.per == 'CAL').sum()), n_VAL=int((X.per == 'VAL').sum()))

def pct(s, qs=(10, 25, 50, 75, 90)):
    s = np.asarray(s, float); s = s[np.isfinite(s)]
    return {f'p{q}': float(np.percentile(s, q)) for q in qs} | dict(n=int(len(s)), mean=float(s.mean()))

# K1
k = X[np.isfinite(X.oa_share)]
OUT['K1'] = dict(all=pct(k.oa_share) | dict(share_nonpos=float((k.OA_b <= 0).mean())),
                 by_dec={int(d): pct(gg.oa_share) for d, gg in k.groupby('dec')},
                 oa_over_V60=pct(k.OA_b / k.V60sh), mis_truth_o6=EXP['mis_truth'] if not isinstance(EXP['mis_truth'], dict) else {a: b for a, b in list(EXP['mis_truth'].items())[:12]})

days = np.array(sorted(X.date.unique()))
def boot(fn, df, B=500):
    grp = {d: gg for d, gg in df.groupby('date')}
    ks = list(grp); out = []
    for _ in range(B):
        samp = pd.concat([grp[ks[i]] for i in rng.integers(0, len(ks), len(ks))], ignore_index=True)
        out.append(fn(samp))
    return np.array(out, float)

# K2
k2 = X[np.isfinite(X.x) & np.isfinite(X.ag)].copy()
k2['y'] = k2.ag.abs() / k2.sig60_l1; k2['sx'] = np.sqrt(k2.x)
def ratio(d): return float(d.y.sum() / d.sx.sum())
def ols(d):
    b = np.polyfit(d.sx, d.y, 1); return float(b[0])
bo = boot(ratio, k2[['date', 'y', 'sx']], 500); bo2 = boot(ols, k2[['date', 'y', 'sx']], 500)
b = np.polyfit(k2.sx, k2.y, 1)
OUT['K2'] = dict(n=int(len(k2)), ratio_slope=ratio(k2), ratio_p5=float(np.percentile(bo, 5)), ratio_p95=float(np.percentile(bo, 95)),
                 ols_slope=float(b[0]), ols_intercept=float(b[1]), ols_p5=float(np.percentile(bo2, 5)), ols_p95=float(np.percentile(bo2, 95)),
                 corr=float(np.corrcoef(k2.sx, k2.y)[0, 1]), mean_abs_ag=float(k2.ag.abs().mean()), mean_sig=float(k2.sig60_l1.mean()), median_sqrt_x=float(k2.sx.median()),
                 note='|異常跳空|÷σ 對 √(開盤量÷V60)；含隔夜消息，只描述')

# K3
def trms(d, col='revd'):
    c = float(np.cov(d.ag, d[col])[0, 1]); return float(np.sqrt(max(0.0, -c)))
def k3(df, col='revd'):
    d = df[np.isfinite(df.ag) & np.isfinite(df[col])][['date', 'ag', col, 'sig60_l1']]
    bo = boot(lambda s: trms(s, col), d, 500)
    c = float(np.cov(d.ag, d[col])[0, 1]); srms = float(np.sqrt((d.sig60_l1 ** 2).mean()))
    T, T5, T95 = trms(d, col), float(np.percentile(bo, 5)), float(np.percentile(bo, 95))
    return dict(n=int(len(d)), cov=c, corr=float(np.corrcoef(d.ag, d[col])[0, 1]), T_rms=T, T_rms_p5=T5, T_rms_p95=T95, sigma_rms=srms,
                sd_ag=float(d.ag.std()), sd_rev=float(d[col].std()),
                kappa_f={str(f): dict(point=T / (srms * np.sqrt(f)), p95=T95 / (srms * np.sqrt(f))) for f in (1.0, 0.25, 0.05)})
K3 = dict(all=k3(X), all_0955=k3(X, 'rev55d'), CAL=k3(X[X.per == 'CAL']), VAL=k3(X[X.per == 'VAL']),
          dec_1_3=k3(X[X.dec <= 3]), dec_4_7=k3(X[(X.dec >= 4) & (X.dec <= 7)]), dec_8_10=k3(X[X.dec >= 8]))
# 依開盤量異常程度（x 的當日三分位）
xx = X[np.isfinite(X.x)].copy(); xx['xt'] = xx.groupby('date').x.transform(lambda s: pd.qcut(s.rank(method='first'), 3, labels=False))
for i, nm in enumerate(('x_low', 'x_mid', 'x_high')): K3[nm] = k3(xx[xx.xt == i])
K3['kappa_data_raw'] = K3['all']['kappa_f']['0.05']['p95']
OUT['K3'] = K3
# 偏離 D1（看到 sd_ag＝0.137 後才加；資料有效性）：|開盤÷前收−1|>10.5% 超過漲跌幅限制，必為除權息／減資等參考價調整日，不是真的跳空 → 剔除後重算
XD = X[X.gap.abs() <= 0.105].copy(); n_drop = int(len(X) - len(XD))
XD['ag'] = XD.gap - XD.groupby('date').gap.transform('median')
K3D = dict(n_dropped=n_drop, all=k3(XD), all_0955=k3(XD, 'rev55d'), CAL=k3(XD[XD.per == 'CAL']), VAL=k3(XD[XD.per == 'VAL']),
           dec_1_3=k3(XD[XD.dec <= 3]), dec_4_7=k3(XD[(XD.dec >= 4) & (XD.dec <= 7)]), dec_8_10=k3(XD[XD.dec >= 8]))
xx = XD[np.isfinite(XD.x)].copy(); xx['xt'] = xx.groupby('date').x.transform(lambda s: pd.qcut(s.rank(method='first'), 3, labels=False))
for i, nm in enumerate(('x_low', 'x_mid', 'x_high')): K3D[nm] = k3(xx[xx.xt == i])
OUT['K3_D1'] = K3D
k2 = XD[np.isfinite(XD.x) & np.isfinite(XD.ag)].copy(); k2['y'] = k2.ag.abs() / k2.sig60_l1; k2['sx'] = np.sqrt(k2.x)
bo = boot(ratio, k2[['date', 'y', 'sx']], 200); b = np.polyfit(k2.sx, k2.y, 1)
OUT['K2_D1'] = dict(n=int(len(k2)), ratio_slope=ratio(k2), ratio_p5=float(np.percentile(bo, 5)), ratio_p95=float(np.percentile(bo, 95)), ols_slope=float(b[0]), ols_intercept=float(b[1]),
                    corr=float(np.corrcoef(k2.sx, k2.y)[0, 1]), mean_abs_ag=float(k2.ag.abs().mean()))
OUT['kappa_data'] = max(K3['kappa_data_raw'], K3D['all']['kappa_f']['0.05']['p95'])
OUT['kappa_H'] = max(0.5, OUT['kappa_data'])

# K4：SURGE 買進日
T = pd.read_csv(gzip.open(AG / 's37_execution' / 'trades_base.csv.gz', 'rt'), dtype={'code': str})
T = T[T.path == '100萬|+0'].copy(); T['date'] = pd.to_datetime(T.ent_date)
M5 = json.loads((O5 / 'data' / 'model_spec.json').read_text(encoding='utf-8'))['oa']
A = ALL.merge(T[['code', 'date']].drop_duplicates(), on=['code', 'date'], how='inner')
OUT['K4'] = dict(n_surge_buys_total=int(len(T)), n_in_5m_window=int(((T.date >= CAL[0]) & (T.date <= VAL[1])).sum()), n_matched=int(len(A)))
if len(A):
    def oa_model(r, pick):
        xv = dict(const=1.0, lnrank=np.log(max(r.vrank_l1, 1)) if np.isfinite(r.vrank_l1) else np.log(300.0), lnprice=np.log(r.prevc), lnsig=np.log(max(r.sig60_l1, 1e-4)), absgap=abs(r.gap), pick=pick, drop=0.0)
        return M5['kappa'] * float(np.exp(sum(c * xv[v] for c, v in zip(M5['coef'], M5['vars']))))
    A['m0'] = [oa_model(r, 0.0) for r in A.itertuples()]; A['m1'] = [oa_model(r, 1.0) for r in A.itertuples()]
    A['act'] = A.OA_b / A.V60sh
    ok = A[np.isfinite(A.act) & (A.act > 0) & np.isfinite(A.m0)]
    prem = np.log(A.o_off / A.vwap).dropna()
    OUT['K4'].update(n_oa_ok=int(len(ok)), act_oa_over_V60=pct(ok.act), model_pick0=pct(ok.m0), model_pick1=pct(ok.m1),
                     ratio_act_over_pick0_median=float((ok.act / ok.m0).median()), ratio_act_over_pick1_median=float((ok.act / ok.m1).median()),
                     share_act_below_pick0=float((ok.act < ok.m0).mean()),
                     oa_share_of_day=pct(ok.OA_b / ok.vol_off), prem_open_vs_vwap=dict(n=int(len(prem)), mean=float(prem.mean()), median=float(prem.median()),
                     t=float(prem.mean() / (prem.std(ddof=1) / np.sqrt(len(prem)))) if len(prem) > 2 else None),
                     gap=pct(A.gap.dropna()), vrank=pct(A.vrank_l1.dropna()), V60=pct(A.V60_l1.dropna()), sig=pct(A.sig60_l1.dropna()))
(HERE / 'calib.json').write_text(json.dumps(OUT, ensure_ascii=False, indent=1, default=float), encoding='utf-8')
def show(d, ind=0):
    for a, b in d.items():
        if isinstance(b, dict) and any(isinstance(v, dict) for v in b.values()): print(' ' * ind + str(a)); show(b, ind + 2)
        else: print(' ' * ind + str(a), {k: (round(v, 5) if isinstance(v, float) else v) for k, v in b.items()} if isinstance(b, dict) else b)
show(OUT)
