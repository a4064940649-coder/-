# -*- coding: utf-8 -*-
"""MON-49：v1 與 v2 在共同列逐格比對（非 adj 欄），差異格是否只在預期格。
執行：python3 -I -B agents/data_monitor/mon49/mon49_v1v2.py > agents/data_monitor/mon49/v1v2_stdout.txt"""
import sys; sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/data_monitor/mon49')
from mon49_lib import *  # noqa
A = panel(1); B = panel(2)
fake = pd.Timestamp('2018-01-13')
common = A['close_raw'].index.drop(fake)
print('v1 列', len(A['close_raw']), 'v2 列', len(B['close_raw']), '；v2 新列', [str(d.date()) for d in B['close_raw'].index.difference(A['close_raw'].index)][:3], '…共', len(B['close_raw'].index.difference(A['close_raw'].index)))
print('欄位同順序', all(list(A[n].columns) == list(B[n].columns) for n in FIELDS), '；dtype 全 float64', all((B[n].dtypes == 'float64').all() for n in FIELDS),
      '；index dtype', str(pq.read_table(P2 / 'close_raw.parquet').schema.field('__index_level_0__').type) if '__index_level_0__' in pq.read_table(P2 / 'close_raw.parquet').schema.names else 'n/a')
# 預期格：每檔「v2 中前一觀測 ≤2024-02-05 且本身 >2024-02-05」的第一個觀測；2018-01-13 假列 46 檔的下一觀測
exp = set()
C2 = B['close_raw']
for c in C2.columns:
    s = C2[c].dropna()
    pre = s.index[s.index <= G_HI]; aft = s.index[s.index > G_HI]
    if len(pre) and len(aft):
        exp.add((aft[0], c))
for c in A['close_raw'].columns[A['close_raw'].loc[fake].notna()]:
    s = A['close_raw'][c].dropna(); k = s.index.get_loc(fake)
    exp.add((s.index[k + 1], c))
rows = []
for n in ['close_raw', 'open', 'high', 'value', 'src', 'ret', 'flag']:
    a = A[n].loc[common].to_numpy(); b = B[n].loc[common].to_numpy()
    d = ~((a == b) | (np.isnan(a) & np.isnan(b)))
    ii, jj = np.where(d)
    keys = [(common[i], A[n].columns[j]) for i, j in zip(ii, jj)]
    un = [k for k in keys if k not in exp]
    by = pd.Series([str(k[0].date()) for k in keys]).value_counts().sort_index().to_dict() if keys else {}
    print(f'  {n:9s}：不同 {int(d.sum())} 格；預期格外 {len(un)}；依日 {by}')
    if n == 'ret':
        mat = [(k, a[i, j], b[i, j]) for k, i, j in zip(keys, ii, jj) if not (np.isfinite(a[i, j]) and np.isfinite(b[i, j]) and abs(a[i, j] - b[i, j]) <= 1e-15)]
        print('     ret 實質（>1e-15 或空值變化）', len(mat), '；2018-01-15 實質', sum(1 for k, _, _ in mat if k[0] == pd.Timestamp('2018-01-15')))
print('  預期格數', len(exp))
