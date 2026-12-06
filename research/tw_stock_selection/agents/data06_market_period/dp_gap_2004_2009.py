#!/usr/bin/env python3
"""DATA-06：data_panel（scratchpad/panel，直接被 w1～w12、ml 等 2005 起回測使用）在 2004～2009 的轉上市缺口。只讀。
轉上市日推定：Asoul/tsec 原檔最後一個「+」號列（櫃買格式）的下一個上市交易日（build_twse_panel.py 同一判準；2007-07 以後可用官方上櫃日 K 交叉驗證）。
缺口＝自轉上市日到 2009-12-31（或 data_panel 第一筆，取早者）之間 data_panel 上市日曆上沒有收盤的天數。
（2010-01-04 起 data_panel 由 k66 補齊仍上市者；轉上市後在 2010 前下市者 data_panel 全無 → 缺到下市日，下市日未知以 2009-12-31 封頂並標註。）
python3 -I -B dp_gap_2004_2009.py → dp_gap_2004_2009.csv、dp_gap_2004_2009.json
"""
import glob, json, os
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
RS = HERE.parents[1]
SRC = Path(os.environ.get('SRC', '/tmp/claude-0/s/948862544759/scratchpad/src_asoul/tsec/data'))
is4 = lambda c: len(c) == 4 and c.isdigit() and c[0] != '0'
dpc = pd.read_parquet(RS / 'data_panel/panel/close_raw.parquet')
dpc.index = pd.DatetimeIndex(dpc.index).as_unit('ns')
CAL = dpc.index[(dpc.index >= '2004-01-01') & (dpc.index <= '2009-12-31')]
listed_n = dpc.loc[CAL].notna().sum(axis=1)
tp = pd.concat([pd.read_parquet(f, columns=['date', 'code']) for f in sorted(glob.glob(str(RS / 'raw/ext_tpex_hist/tables/daily/*/*.parquet')))])
tp['date'] = pd.to_datetime(tp['date']); tp_last = tp.groupby('code')['date'].max()
rows = []
for p in sorted(SRC.glob('*.csv')):
    c = p.stem
    if not is4(c): continue
    d = pd.read_csv(p, header=None, dtype=str, usecols=[0, 7])
    ymd = d[0].str.strip().str.split('/', expand=True)
    if ymd.shape[1] < 3: continue
    dt = pd.to_datetime(dict(year=pd.to_numeric(ymd[0], errors='coerce') + 1911, month=pd.to_numeric(ymd[1], errors='coerce'),
                             day=pd.to_numeric(ymd[2], errors='coerce')), errors='coerce')
    ch = d[7].astype(str).str.strip()
    up = ch.str.startswith('+') | (pd.to_numeric(ch.str.replace('+', '', regex=False), errors='coerce') > 0)
    plus = ch.str.startswith('+')
    if not plus.any(): continue
    pre16 = dt < pd.Timestamp('2016-01-01')                        # 2016 起 Asoul 改抓上市列（無 + 號），只用之前的列判斷
    if (plus & pre16).sum() / max(int((up & pre16).sum()), 1) < 0.3: continue   # 上市股偶有 + 號：比例低者不是櫃買檔
    L = dt[plus].max()
    if not (pd.Timestamp('2003-12-01') <= L < pd.Timestamp('2009-12-31')): continue
    later = dt[dt > L]
    tl = tp_last.get(c)
    otc_end = max(L, tl) if tl is not None and not pd.isna(tl) else L     # 官方上櫃最後一日（有則用）
    in_dp = c in dpc.columns
    dp_after = dpc[c].loc[otc_end + pd.Timedelta(days=1):].dropna() if in_dp else pd.Series(dtype=float)
    resumed = later[later > L + pd.Timedelta(days=365)]                    # Asoul 隔一年以上再出現（2016 起的上市列）
    if len(dp_after) == 0 and len(resumed) == 0: continue                  # 櫃買下市或無上市證據 → 不算轉上市
    start = CAL[CAL.searchsorted(otc_end, 'right')] if CAL.searchsorted(otc_end, 'right') < len(CAL) else None
    if start is None: continue
    first_dp = dp_after.index[0] if len(dp_after) else None
    end = min(first_dp - pd.Timedelta(days=1), pd.Timestamp('2009-12-31')) if first_dp is not None else pd.Timestamp('2009-12-31')
    win = CAL[(CAL >= start) & (CAL <= end)]
    have = set(dpc[c].loc[win].dropna().index) if in_dp else set()
    miss = [x for x in win if x not in have]
    rows.append(dict(code=c, otc_last_plus=L.date(), tpex_official_last=None if tl is None or pd.isna(tl) else tl.date(),
                     twse_start=start.date(), dp_first_after=None if first_dp is None else first_dp.date(), in_data_panel=in_dp,
                     n_missing_2004_2009=len(miss), first_missing=miss[0].date() if miss else None, last_missing=miss[-1].date() if miss else None,
                     asoul_next_row_after=None if len(later) == 0 else later.min().date(),
                     note='' if first_dp is not None else 'data_panel 無此股上市期（2010 前下市或代號不在面板）；缺口以 2009-12-31 封頂'))
g = pd.DataFrame(rows).sort_values('twse_start')
g = g[g['n_missing_2004_2009'] > 0]
g.to_csv(HERE / 'dp_gap_2004_2009.csv', index=False)
# 每日缺口檔數 / 面板當日有價檔數
miss_daily = pd.Series(0, index=CAL)
for _, r in g.iterrows():
    if r['first_missing'] is None: continue
    w = (CAL >= pd.Timestamp(r['first_missing'])) & (CAL <= pd.Timestamp(r['last_missing']))
    miss_daily[w] += 1
share = (miss_daily / (listed_n + miss_daily))
out = dict(n_codes=int(len(g)), n_missing_cells=int(g['n_missing_2004_2009'].sum()),
           by_twse_start_year={int(y): int(n) for y, n in pd.to_datetime(g['twse_start']).dt.year.value_counts().sort_index().items()},
           missing_cells_by_year={int(y): int(v) for y, v in miss_daily.groupby(miss_daily.index.year).sum().items()},
           mean_missing_stocks_per_day_by_year={int(y): round(float(v), 1) for y, v in miss_daily.groupby(miss_daily.index.year).mean().items()},
           mean_share_of_listed_by_year={int(y): round(float(v), 4) for y, v in share.groupby(share.index.year).mean().items()},
           n_without_dp_listed_period=int((g['dp_first_after'].isna()).sum()),
           codes_without_dp=g.loc[g['dp_first_after'].isna(), 'code'].tolist(),
           cross_check_vs_official_tpex_last=dict(
               n_with_official=int(g['tpex_official_last'].notna().sum()),
               n_same_as_last_plus=int((g['tpex_official_last'].astype(str) == g['otc_last_plus'].astype(str)).sum())))
(HERE / 'dp_gap_2004_2009.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(out, ensure_ascii=False, indent=1))
