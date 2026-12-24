#!/usr/bin/env python3
"""逐月檔比對（補充檔 R3）：N、n、各分母完全相同；P1～P4 與前 20 名版絕對差 ≤ 1e-10；兩邊皆缺值視為相同。
用法：python3 -I -B compare_monthly.py <mine.csv> <theirs.csv> <tag>"""
import sys, json
import numpy as np, pandas as pd
a = pd.read_csv(sys.argv[1]); b = pd.read_csv(sys.argv[2]); tag = sys.argv[3]
assert list(a['month']) == list(b['month']), '月份不同'
ren = {}
for k in (1, 3, 6):
    ren.update({f'TOP20_k{k}': f'P2_top20_k{k}', f'P1_common_k{k}': f'common_k{k}', f'P2_den_k{k}': f'den_P2_k{k}', f'P4_den_k{k}': f'den_P4_k{k}', f'TOP20_den_k{k}': f'den_top20_k{k}'})
a = a.rename(columns=ren)
assert sorted(a.columns) == sorted(b.columns), (sorted(set(a.columns) ^ set(b.columns)))
exact = [c for c in a.columns if c in ('N', 'n') or c.startswith(('common_', 'den_'))]
num = [c for c in a.columns if c not in exact and c != 'month']
bad = []; n = 0; maxd = 0.0
for c in exact + num:
    x = a[c].to_numpy(float); y = b[c].to_numpy(float)
    for i in range(len(x)):
        n += 1
        if np.isnan(x[i]) and np.isnan(y[i]):
            continue
        if np.isnan(x[i]) != np.isnan(y[i]):
            bad.append([a['month'][i], c, x[i], y[i]]); continue
        d = abs(x[i] - y[i])
        if c in num:
            maxd = max(maxd, d)
        if (c in exact and d != 0) or (c in num and d > 1e-10):
            bad.append([a['month'][i], c, x[i], y[i]])
out = {'tag': tag, 'n_rows': len(a), 'n_cols_compared': len(exact) + len(num), 'n_cells': n, 'n_mismatch': len(bad), 'max_abs_diff_measures': maxd, 'mismatches': bad[:200]}
print(json.dumps({k: v for k, v in out.items() if k != 'mismatches'}, ensure_ascii=False)); [print(' ', m) for m in bad[:30]]
json.dump(out, open(f'agents/indep_verify/rev_persist/COMPARE_MONTHLY_{tag}.json', 'w'), ensure_ascii=False, indent=0, default=str)
