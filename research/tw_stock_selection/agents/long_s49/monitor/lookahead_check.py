#!/usr/bin/env python3
"""MON-36 前視檢查（B3）補充。python3 -I -B lookahead_check.py → lookahead_check.json（log 追加 lookahead_check.log）
(1) 前綴截斷：把 G 截成 G[:k+1]（拿掉 k 之後所有資料）重算 rolling 均線，F_MA_n[k] 必須與全樣本逐格相同（40 個隨機列 × 5 種 n；含 6 個訊號列）。
(2) indep_rerun 的「前後都截」測試與 cumsum 版有差異格：檢查差異格是否都是 G 與 MA 幾乎相等（|G−MA| ≤ 1e-9×G，例如停牌價格不動）——浮點誤差，不是前視。
(3) 訊號列 k 用的 RET20[k]：RET20[k]＝G[k]/G[k−20]−1（只用 ≤k），抽 2,000 格驗證。"""
import sys, json, time
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; S49 = HERE.parent; AG = S49.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
P, U = T.panel()
RT = T.surge_rt('B2')
rng = np.random.default_rng(3601)
sigk = sorted(int(RT['av'][m]) for m in RT['S'].index if 61 <= RT['av'][m] < P.T)
ks = sorted(set(rng.integers(300, P.T - 1, 34).tolist()) | set(rng.choice(sigk, 6, replace=False).tolist()))
full = {n: pd.DataFrame(P.G).rolling(n, min_periods=n).mean().to_numpy() for n in (20, 40, 60, 120, 240)}
o = dict(rows=[str(P.IDX[k].date()) for k in ks], prefix_trunc_diff={}, near_equal={})
for n in (20, 40, 60, 120, 240):
    bad = 0
    for k in ks:
        m = pd.DataFrame(P.G[:k + 1]).rolling(n, min_periods=n).mean().to_numpy()[-1]
        bad += int(((P.G[k] > m) != (P.G[k] > full[n][k])).sum()) + int((~np.isclose(m, full[n][k], rtol=0, atol=0, equal_nan=True)).sum())
    o['prefix_trunc_diff'][f'MA{n}'] = bad
    # (2) cumsum 版差異格是否都是近似相等
    G = P.G; c = np.nancumsum(np.nan_to_num(G), axis=0)
    cs = np.full_like(G, np.nan); cs[n - 1:] = (c[n - 1:] - np.vstack([np.zeros((1, G.shape[1])), c[:-n]])) / n
    with np.errstate(invalid='ignore'):
        d = (G > cs) != (G > full[n])
        ne = np.abs(G - full[n]) <= 1e-9 * np.abs(G)
    o['near_equal'][f'MA{n}'] = dict(diff_cells=int(d.sum()), diff_cells_not_near_equal=int((d & ~ne).sum()))
    del c, cs, d, ne
r20 = np.full_like(P.G, np.nan); r20[20:] = P.G[20:] / P.G[:-20] - 1
ii = rng.integers(100, P.T, 2000); jj = rng.integers(0, P.N, 2000)
a, b = P.RET20[ii, jj], r20[ii, jj]
o['RET20_check'] = dict(n=2000, both_finite=int((np.isfinite(a) & np.isfinite(b)).sum()), max_abs_diff=float(np.nanmax(np.abs(a - b))), nan_mismatch=int((np.isfinite(a) != np.isfinite(b)).sum()))
o['finished'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
(HERE / 'lookahead_check.json').write_text(json.dumps(o, ensure_ascii=False, indent=1))
with open(HERE / 'lookahead_check.log', 'a', encoding='utf-8') as f:
    f.write(json.dumps(o, ensure_ascii=False) + '\n')
print(json.dumps({k: v for k, v in o.items() if k != 'rows'}, ensure_ascii=False))
