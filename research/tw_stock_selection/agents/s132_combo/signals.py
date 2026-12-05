#!/usr/bin/env python3
"""S132 個股訊號矩陣建構（給 combo_engine.make_signal_combo 的 extra 用）。
每個函式回傳 T×N float32 矩陣（列＝ctx.P.IDX、欄＝ctx.P.COLS），值＝「第 t 日收盤後已知」；只讀到 end（預設 2021-12-31）為止，之後全是 nan。
資料都在本機 raw/tsd_extra（parquet 分檔，讀法同該資料夾的 tsd_extra_load.load，但這裡自己實作、不 import 資料夾內的程式）。
時點規則：
  三大法人、融資融券、本益比／殖利率表、日 K：盤後公布 → 資料日 d 在 d 當日收盤後可用（訊號列 k＝d 時可用，k+1 開盤成交）。
  集保彙總：資料日 d（多為週五）→ 只在 d 之後的交易日可用（嚴格晚於 d）。
  股利變化：每股股利＝殖利率×收盤÷100，跳動且隔日仍維持的那天 d 起可用。
"""
import glob, os
from pathlib import Path
import numpy as np, pandas as pd

TSD = Path('/home/user/-/research/tw_stock_selection/raw/tsd_extra')
END = '2021-12-31'


def load(name, start=None, end=None, columns=None):
    files = sorted(glob.glob(str(TSD / name / '[0-9][0-9][0-9][0-9]' / '*.parquet')))
    pick = [f for f in files if not (start and os.path.basename(f)[:-8] < str(start)[:len(os.path.basename(f)[:-8])])
            and not (end and os.path.basename(f)[:-8] > str(end)[:len(os.path.basename(f)[:-8])])]
    df = pd.concat([pd.read_parquet(f, columns=columns) for f in pick], ignore_index=True)
    d = df['date'].astype(str)
    if start:
        df = df[d >= str(start)]
    if end:
        df = df[d.loc[df.index] <= str(end)]
    return df.reset_index(drop=True)


def _grid(ctx, df, col, strict_after=False, end=END):
    """長表（date, code, col）→ T×N，同一檔在交易日沒有資料時向前填（ffill），strict_after＝True 時整體往後移一個交易日。"""
    P = ctx.P
    df = df[df['code'].isin(set(map(str, P.COLS)))]
    w = df.pivot_table(index='date', columns='code', values=col, aggfunc='last')
    w.index = pd.to_datetime(w.index)
    idx = pd.DatetimeIndex(P.IDX)
    endt = pd.Timestamp(end)
    # 對齊到交易日：資料日 d 對到「≥ d 的第一個交易日」（strict_after：> d）
    pos = np.searchsorted(idx.values, w.index.values, side='right' if strict_after else 'left')
    w = w[pos < len(idx)]; pos = pos[pos < len(idx)]
    w.index = idx[pos]
    w = w.groupby(level=0).last()
    w = w.reindex(idx).ffill()
    w = w.reindex(columns=[str(c) for c in P.COLS])
    w[w.index > endt] = np.nan
    return w.to_numpy(dtype=np.float32)


def _daily_grid(ctx, df, col, end=END):
    """每日資料（不向前填；沒資料＝nan）。"""
    P = ctx.P
    df = df[df['code'].isin(set(map(str, P.COLS)))]
    w = df.pivot_table(index='date', columns='code', values=col, aggfunc='last')
    w.index = pd.to_datetime(w.index)
    w = w.reindex(pd.DatetimeIndex(P.IDX)).reindex(columns=[str(c) for c in P.COLS])
    w[w.index > pd.Timestamp(end)] = np.nan
    return w


def _roll_sum(w, n):
    return w.fillna(0).rolling(n, min_periods=n).sum().where(w.notna().rolling(n).sum() >= n * 0.8)


def build_all(ctx, start='2015-09-01', end=END):
    """回傳 {名稱: 矩陣} 與 {名稱: 說明}。"""
    P = ctx.P
    out, desc = {}, {}
    idx = pd.DatetimeIndex(P.IDX)
    # 日 K 成交量（股）
    dv = load('daily', start, end, ['date', 'code', 'market', 'volume'])
    dv = dv[dv['market'] == 'twse']
    VOL = _daily_grid(ctx, dv, 'volume', end).astype(float)
    del dv
    v20 = _roll_sum(VOL, 20)
    # 三大法人
    ins = load('inst_twse', start, end, ['date', 'code', 'foreign', 'trust'])
    F = _daily_grid(ctx, ins, 'foreign', end).astype(float)
    Tt = _daily_grid(ctx, ins, 'trust', end).astype(float)
    del ins
    f20, t20 = _roll_sum(F, 20), _roll_sum(Tt, 20)
    out['FT20'] = ((f20 + t20) / v20).to_numpy(np.float32); desc['FT20'] = '外資＋投信 20 日買賣超股數 ÷ 20 日成交量（盤後，當日可用）'
    out['TRUST20'] = (t20 / v20).to_numpy(np.float32); desc['TRUST20'] = '投信 20 日買賣超 ÷ 20 日成交量'
    out['FOR20'] = (f20 / v20).to_numpy(np.float32); desc['FOR20'] = '外資 20 日買賣超 ÷ 20 日成交量'
    del F, Tt, f20, t20
    # 融資融券
    mg = load('margin_twse', start, end, ['date', 'code', 'm_balance', 's_balance'])
    MB = _daily_grid(ctx, mg, 'm_balance', end).astype(float)
    SB = _daily_grid(ctx, mg, 's_balance', end).astype(float)
    del mg
    mb20 = MB.shift(20)
    out['MARG20'] = ((MB / mb20.where(mb20 >= 100)) - 1).to_numpy(np.float32); desc['MARG20'] = '融資餘額 20 日增減率（20 日前餘額 < 100 張不算）'
    out['SHORTR'] = (SB / MB.where(MB >= 100)).to_numpy(np.float32); desc['SHORTR'] = '券資比（融券餘額 ÷ 融資餘額；融資 < 100 張不算）'
    del MB, SB, mb20
    # 本益比、淨值比、殖利率、股利變化
    pe = load('per_twse', start, end, ['date', 'code', 'per', 'pbr', 'yield_pct'])
    PER = _daily_grid(ctx, pe, 'per', end).astype(float)
    PBR = _daily_grid(ctx, pe, 'pbr', end).astype(float)
    YLD = _daily_grid(ctx, pe, 'yield_pct', end).astype(float)
    del pe
    out['EP'] = (1 / PER.where(PER > 0)).ffill(limit=5).to_numpy(np.float32); desc['EP'] = '盈餘殖利率 1／本益比（虧損＝缺值）'
    out['BP'] = (1 / PBR.where(PBR > 0)).ffill(limit=5).to_numpy(np.float32); desc['BP'] = '1／股價淨值比'
    out['YLD'] = YLD.ffill(limit=5).to_numpy(np.float32); desc['YLD'] = '現金殖利率（官方表）'
    # 股利：dps＝殖利率×收盤÷100，用面板未還原收盤（P.C）
    C = pd.DataFrame(np.asarray(P.C, dtype=float), index=idx, columns=[str(c) for c in P.COLS])
    dps = (YLD * C / 100).round(2)
    prev = dps.shift(1); nxt = dps.shift(-1)
    chg = (dps.sub(prev).abs() > 0.011 + 0.01 * prev.abs()) & (nxt.sub(dps).abs() <= 0.011 + 0.01 * dps.abs())
    ratio = np.where(prev > 0, dps / prev - 1, np.where(dps > 0, 5.0, np.nan))
    ev = pd.DataFrame(np.where(chg, ratio, np.nan), index=idx, columns=dps.columns)
    ev = ev.clip(upper=5.0)
    out['DIVCHG'] = ev.ffill(limit=245).to_numpy(np.float32); desc['DIVCHG'] = '最近一次每股股利變動幅度（新÷舊−1，上限 +500%；變動當日起可用，最多沿用 245 個交易日）'
    del PER, PBR, YLD, dps, prev, nxt, chg, ev
    # 集保（週）
    td = load('tdcc_summary', '2015-01-01', end, ['date', 'code', 'holders', 'pct_ge400'])
    td = td.sort_values(['code', 'date'])
    td['d'] = pd.to_datetime(td['date'])
    g = td.groupby('code')
    td['h4'] = g['holders'].shift(4); td['b4'] = g['pct_ge400'].shift(4); td['d4'] = g['d'].shift(4)
    okw = (td['d'] - td['d4']).dt.days.between(21, 42)            # 4 份之前那份要在 3～6 週前（缺週太多就不算）
    td['HOLD4'] = np.where(okw, -(td['holders'] / td['h4'] - 1), np.nan)
    td['BIG4'] = np.where(okw, td['pct_ge400'] - td['b4'], np.nan)
    out['TDCC_HOLD4'] = _grid(ctx, td[['date', 'code', 'HOLD4']], 'HOLD4', strict_after=True, end=end); desc['TDCC_HOLD4'] = '集保股東人數 4 週減少率（正＝人數減少；資料日之後的交易日才可用；2019-07 起才連續）'
    out['TDCC_BIG4'] = _grid(ctx, td[['date', 'code', 'BIG4']], 'BIG4', strict_after=True, end=end); desc['TDCC_BIG4'] = '集保 400 張以上大戶持股比 4 週變化（百分點）'
    # 集保時效：資料超過 14 天未更新視為缺值
    lastd = _grid(ctx, td.assign(dd=td['d'].values.astype('datetime64[D]').astype(float))[['date', 'code', 'dd']], 'dd', strict_after=True, end=end)
    age = idx.values.astype('datetime64[D]').astype(float)[:, None] - lastd
    for k in ('TDCC_HOLD4', 'TDCC_BIG4'):
        out[k] = np.where(age <= 14, out[k], np.nan).astype(np.float32)
    del td, lastd, age
    # 價格類（面板內）
    out['RET20'] = np.asarray(P.RET20, dtype=np.float32).copy(); desc['RET20'] = '20 日報酬（正式規則的動能過濾用的同一欄）'
    G = pd.DataFrame(np.asarray(P.G, dtype=float), index=idx)
    out['NEAR52'] = (G / G.rolling(240, min_periods=200).max()).to_numpy(np.float32); desc['NEAR52'] = '還原收盤 ÷ 240 日最高（接近 52 週高）'
    A = pd.DataFrame(np.asarray(P.AMT, dtype=float), index=idx)
    out['LIQ'] = np.log(A.rolling(20, min_periods=15).mean().where(lambda x: x > 0)).to_numpy(np.float32); desc['LIQ'] = 'log 20 日平均成交值（規模／流動性代理）'
    endk = int(np.searchsorted(idx.values, np.datetime64(pd.Timestamp(end)), side='right'))
    for k in out:
        out[k] = np.array(out[k], dtype=np.float32, copy=True)
        out[k][endk:] = np.nan
    return out, desc
