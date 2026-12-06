#!/usr/bin/env python3
"""NEW-07 事後核對（正式執行後；只描述，不改判定）：驗證段前 3 大交易的價格路徑與單日極端報酬；第二來源 raw/tsd_extra/daily 收盤比對。"""
import sys, glob
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import evlib_orig_copy as E
z = np.load(E.CACHE / 'panel_cs.npz', allow_pickle=False)
IDX = pd.DatetimeIndex(z['IDX']); COLS = np.array(z['COLS']).astype(str)
C = z['C']
tr = pd.read_csv(HERE / 'trades_main.csv.gz', dtype={'code': str}, parse_dates=['ent_date', 'exit_date'])
top = tr[tr.ent_date >= '2019-04-01'].sort_values('pnl', ascending=False).head(3)
raw = RAW = Path('/home/user/-/research/tw_stock_selection/raw')
for r in top.itertuples():
    j = int(np.flatnonzero(COLS == r.code)[0])
    a = IDX.get_loc(r.ent_date) - 1; b = IDX.get_loc(r.exit_date)
    s = pd.Series(C[a:b + 1, j], index=IDX[a:b + 1])
    rr = s.pct_change()
    print(f'{r.code} 進 {r.ent_date.date()} 出 {r.exit_date.date()} 報酬 {r.ret:+.3f} ｜面板收盤 {s.iloc[0]:.2f}→{s.iloc[-1]:.2f}（{s.iloc[-1]/s.iloc[0]-1:+.3f}）'
          f' 單日收盤變動最大 {rr.max():+.3f} 最小 {rr.min():+.3f}、|變動|>10.5% 天數 {int((rr.abs() > 0.105).sum())}')
    fs = sorted(glob.glob(str(RAW / f'tsd_extra/daily/{r.ent_date.year}/*.parquet')) + glob.glob(str(RAW / f'tsd_extra/daily/{r.exit_date.year}/*.parquet')))
    d = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'close']).query('code == @r.code') for f in sorted(set(fs))])
    d['date'] = pd.to_datetime(d['date'].astype(str)); d = d.set_index('date')['close']
    x = pd.concat([s, d], axis=1, keys=['panel', 'tsd']).dropna()
    print(f'   第二來源 tsd_extra/daily 同日收盤比對 {len(x)} 天，最大差 {float((x.panel - x.tsd).abs().max()):.4f}')
