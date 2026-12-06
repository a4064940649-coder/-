#!/usr/bin/env python3
"""MON-38 m08：(1) 對齊表 2007-01～2026-10-22 的台股日是否都在面板；(2) 驗證段前 3 大贏家（2492、2316、2399）價格路徑：原始收盤比 vs 含息累積、期間除權息／減資事件、最大單日報酬。python3 -I -B"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import mlib38 as M
P = M.load_price(); IDX = P['IDX']; ci = P['ci']
al = pd.read_csv(M.RAW / 'ext_usmkt/tables/tw_us_alignment.csv.gz', dtype=str)
d = pd.to_datetime(al['tw_date']); d = d[(d >= '2007-01-01') & (d <= '2026-10-22')]
print('對齊表日數', len(d), '面板日數', len(IDX), '對齊表有、面板無', len(set(d) - set(IDX)), '面板有、對齊表無', len(set(IDX) - set(d)))
tr = pd.read_csv(H := Path(__file__).resolve().parent / 'm02_trades_NDX_K5.csv.gz', dtype={'code': str})
for code, ent in (('2492', '2026-04-08'), ('2316', '2026-04-08'), ('2399', '2024-09-04')):
    r = tr[(tr['code'] == code) & (tr['ent_date'] == ent)].iloc[0]; j = ci[code]; e, x = int(r['et']), int(r['xt'])
    raw = P['O'][x, j] / P['O'][e, j] - 1
    g = P['C'][e, j] / P['O'][e, j] * np.prod(1 + P['R'][e + 1:x, j]) * P['O'][x, j] / P['REF'][x, j] - 1
    xr = [str(IDX[k].date()) for k in range(e, x + 1) if np.isfinite(P['XR'][k, j])]
    mx = np.nanmax(P['R'][e + 1:x + 1, j]); k = e + 1 + int(np.nanargmax(P['R'][e + 1:x + 1, j]))
    print(code, ent, '→', str(IDX[x].date()), f'開盤→開盤原始 {raw:+.3f}  含息 {g:+.3f}  交易 ret {r.ret:+.3f}', '除權息日', xr, f'最大單日 {mx:+.3f}@{IDX[k].date()}',
          '進場開盤', P['O'][e, j], '出場開盤', P['O'][x, j], '無成交日數', int((~P['traded'][e:x + 1, j]).sum()))
