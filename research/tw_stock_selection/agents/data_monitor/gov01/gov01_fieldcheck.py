# -*- coding: utf-8 -*-
"""GOV-01 任務 B 補充：逐日「欄位全空／全 0」檢查（唯讀）。
執行：cd /home/user/- && python3 -I -B research/tw_stock_selection/agents/data_monitor/gov01/gov01_fieldcheck.py
輸出 B2_field_allnull_days.csv：某資料集某日某數值欄整欄 NaN 或整欄 0（該日有列）。
"""
import glob, os
import pandas as pd

RS = '/home/user/-/research/tw_stock_selection'
TX = RS + '/raw/tsd_extra'
OUT = RS + '/agents/data_monitor/gov01'
rows = []
SETS = [('daily', f'{TX}/daily/*/*.parquet', 'market'), ('inst_twse_early', f'{TX}/inst_twse_early/*/*.parquet', None),
        ('inst_twse', f'{TX}/inst_twse/*/*.parquet', None), ('inst_tpex', f'{TX}/inst_tpex/*/*.parquet', None),
        ('margin_twse', f'{TX}/margin_twse/*/*.parquet', None), ('margin_tpex', f'{TX}/margin_tpex/*/*.parquet', None),
        ('margin_tpex_early', f'{TX}/margin_tpex_early/*/*.parquet', None), ('sbl_twse', f'{TX}/sbl_twse/*/*.parquet', None),
        ('sbl_tpex', f'{TX}/sbl_tpex/*/*.parquet', None), ('per_twse', f'{TX}/per_twse/*/*.parquet', None),
        ('per_tpex', f'{TX}/per_tpex/*/*.parquet', None), ('tpex_hist_daily', f'{RS}/raw/ext_tpex_hist/tables/daily/*/*.parquet', 'market')]
for name, pat, grp in SETS:
    fs = sorted(glob.glob(pat))
    df = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
    num = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    keys = ['date'] + ([grp] if grp else [])
    g = df.groupby(keys)
    nn = g[num].count()
    nz = g[num].agg(lambda s: (s.fillna(0) != 0).sum())
    n = g.size()
    for c in num:
        for k in nn.index[nn[c] == 0]:
            rows.append([name, '|'.join(map(str, k)) if isinstance(k, tuple) else str(k), c, '整欄 NaN', int(n[k])])
        for k in nz.index[(nz[c] == 0) & (nn[c] > 0)]:
            rows.append([name, '|'.join(map(str, k)) if isinstance(k, tuple) else str(k), c, '整欄 0', int(n[k])])
    print(name, len(df), 'cols', num)
r = pd.DataFrame(rows, columns=['dataset', 'date_key', 'column', 'kind', 'n_rows_that_day'])
r.to_csv(f'{OUT}/B2_field_allnull_days.csv', index=False)
print(r.groupby(['dataset', 'column', 'kind']).agg(n_days=('date_key', 'size'), first=('date_key', 'min'), last=('date_key', 'max')).to_string())
