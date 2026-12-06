# MON-23 m3：m2 的 60 格差異是不是「G 與 60 日均線相等（平盤）」的邊界；以及 900 訊號列中寬度離 40% 最近的幾列。python3 -I -B m3_ties.py
import sys
import numpy as np, pandas as pd
AG = '/home/user/-/research/tw_stock_selection/agents/'
sys.path.insert(0, AG + 'long_tool'); import longtool as T
P, U = T.panel(); IDX = P.IDX; t0 = P.t0; RT = T.surge_rt('B2'); G = np.asarray(P.G, float)
out = []
for s in range(4):
    ks = np.flatnonzero(T.s10lib.make_signal_s10(P, U, RT, shift=s)['sigrows'])
    for k in ks[ks >= t0]:
        w = G[k - 59:k + 1]; ma = w.mean(0); g = G[k]
        strict = np.isfinite(ma) & np.isfinite(g) & (g > ma)
        tol = strict & (g > ma * (1 + 1e-9))
        d = (tol != P.F_MA60[k]); rel = np.abs(g / ma - 1)
        n = U[k].sum(); b = (U[k] & P.F_MA60[k]).sum() / n
        flat = np.nanmax(w, 0) == np.nanmin(w, 0)
        out.append(dict(s=s, date=str(IDX[k].date()), br=b, n=int(n), ndiff=int(d.sum()), ndiff_inU=int((d & U[k]).sum()), max_rel_of_diff=float(rel[d].max()) if d.any() else 0.0,
                        diff_all_flat60=bool(flat[d].all()) if d.any() else True, br_tol=float((U[k] & tol).sum() / n)))
df = pd.DataFrame(out)
print('diff cells', df.ndiff.sum(), 'in U', df.ndiff_inU.sum(), 'max rel', df.max_rel_of_diff.max(), 'all flat 60d', df.diff_all_flat60.all())
print(df[df.ndiff_inU > 0][['s', 'date', 'br', 'br_tol', 'ndiff_inU']].to_string())
df['gap'] = (df.br - 0.4).abs(); print(df.sort_values('gap').head(8)[['s', 'date', 'br', 'n']].to_string())
