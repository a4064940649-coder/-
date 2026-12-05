#!/usr/bin/env python3
"""S137 資料準備（只讀本機；沿用 S120 prep.py＋s120lib.load_panel 的含息自建法）。
從 raw/tsd_extra/daily 抽 0050、00679B、00635U 日 K，加上除息事件（上市 raw/twt49u、上櫃 tsd_extra/otc_exright），
輸出 etf_tr.csv.gz（每檔 open/close/div/r_cc/r_on/r_id）與 data_check.json。python3 -I -B prep.py"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
RAW = HERE.parents[1] / 'raw'
CODES = ['0050', '00679B', '00635U']
SPLITS = {('0050', '2025-06-18'): 4.0}
END = '2026-10-31'
parts = []
for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/*/*.parquet'))):
    d = pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'close', 'amount'])
    parts.append(d[d.code.isin(CODES)])
df = pd.concat(parts, ignore_index=True); df['date'] = pd.to_datetime(df['date'])
df = df[df.date <= END].drop_duplicates(['date', 'code'])
cal = pd.DatetimeIndex(sorted(df.date.unique()))   # 修正（FROZEN_FIX.txt）：原本只用 0050 交易日，0050 2025-06-11～17 分割停牌會漏日
ev = []
for f in sorted(glob.glob(str(RAW / 'twt49u/twse-exright/*/*.csv.gz'))):
    e = pd.read_csv(f, dtype={'code': str}); e = e[e.code.isin(CODES)]
    if len(e): e = e[['date', 'code', 'prev_close', 'ref_price', 'value']].copy(); e['src'] = 'twt49u'; ev.append(e)
for f in sorted(glob.glob(str(RAW / 'tsd_extra/otc_exright/*/*.parquet'))):
    e = pd.read_parquet(f); e = e[e.code.isin(CODES)]
    if len(e): e = e[['date', 'code', 'prev_close', 'ref_price', 'value']].copy(); e['src'] = 'otc_exright'; ev.append(e)
ev = pd.concat(ev, ignore_index=True); ev['date'] = pd.to_datetime(ev['date'].astype(str))
ev = ev.drop_duplicates(['date', 'code']).sort_values(['code', 'date'])
out = []; chk = {}
for c in CODES:
    x = df[df.code == c].set_index('date').sort_index()
    first = x.index[x.close.notna()][0]
    idx = cal[cal >= first]; x = x.reindex(idx)
    traded = x.close.notna()
    close = x.close.ffill(); opn = x.open.where(traded & x.open.notna(), close)
    e = ev[ev.code == c].set_index('date')
    div = e['value'].groupby(level=0).sum().reindex(idx).fillna(0.0)
    fac = pd.Series(1.0, index=idx)
    for (cc, dt), f_ in SPLITS.items():
        if cc == c and pd.Timestamp(dt) in idx: fac[pd.Timestamp(dt)] = f_
    prev = close.shift(1)
    r_cc = (close * fac + div) / prev - 1
    r_on = (opn * fac + div) / prev - 1
    r_id = close / opn - 1
    o = pd.DataFrame({'code': c, 'open': opn, 'close': close, 'div': div, 'fac': fac, 'r_cc': r_cc, 'r_on': r_on, 'r_id': r_id, 'traded': traded})
    out.append(o.reset_index().rename(columns={'index': 'date'}))
    # 事件核對：事件表前收＝日 K 前一日收盤、參考價＝前收−配息
    ee = e[e.index.isin(idx)]
    pc = prev.reindex(ee.index)
    chk[c] = dict(first_day=str(first.date()), last_day=str(idx[-1].date()), n_days=int(len(idx)), no_trade_days=int((~traded).sum()),
                  n_div_events=int(len(ee)), sum_div=float(ee['value'].sum()),
                  prev_close_mismatch=int((abs(ee['prev_close'].astype(float) - pc) > 0.011).sum()),
                  ref_ne_prev_minus_div=int((abs(ee['prev_close'].astype(float) - ee['value'].astype(float) - ee['ref_price'].astype(float)) > 0.011).sum()),
                  max_abs_daily_ret=float(r_cc.abs().max()), open_missing_filled=int((traded & x.open.isna()).sum()))
T = pd.concat(out, ignore_index=True)
T.to_csv(HERE / 'etf_tr.csv.gz', index=False, float_format='%.10g')
# 0050 自建含息 vs 正式帳戶所用 0050（base_daily e50C＝navs_official 0050 欄）
b = pd.read_csv(HERE.parent / 's135_hedge_switch/base_daily.csv.gz', parse_dates=['date']).set_index('date')
mine = T[T.code == '0050'].set_index('date')['r_cc']
offr = b['e50C'].pct_change()
cm = mine.index.intersection(offr.dropna().index)
dd = (mine[cm] - offr[cm]).abs()
chk['0050_selfbuilt_vs_official'] = dict(n=int(len(cm)), max_abs_daily_diff=float(dd.max()), n_gt_1bp=int((dd > 1e-4).sum()),
    cum_mine=float((1 + mine[cm]).prod()), cum_off=float((1 + offr[cm]).prod()))
# 00679B 與 00687B 不重算（S120 已核：月相關 0.995）
json.dump(chk, open(HERE / 'data_check.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(chk, ensure_ascii=False, indent=1))
