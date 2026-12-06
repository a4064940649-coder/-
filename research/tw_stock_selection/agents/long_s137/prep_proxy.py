#!/usr/bin/env python3
"""LONG-S137 代理序列準備＋代理對帳（只讀本機既有資料，不連網）。python3 -I -B prep_proxy.py
輸出：proxy_tr.csv.gz（台股交易日；各代理與實際 ETF 的新台幣日報酬）、recon.json（只算 2017-01-18 以後的對帳指標）。
本程式不讀任何策略淨值、不算任何策略結果。

公式（寫死，寫在任何對帳之前）
------------------------------
美債代理（定期限平價公債總報酬，美元）：美國財政部每日平價殖利率曲線（raw/ext_usmkt/raw_dl/ustreasury/par_yield_*.csv）。
  對相鄰兩個公債資料日 s→t：Δ＝(t−s) 日曆天/365.25；c＝y_s/100（前一日殖利率當票息）；y＝y_t/100；M＝年期。
  P＝c/y×(1−(1+y/2)^(−2M))＋(1+y/2)^(−2M)（半年付息、期限固定 M 的平價債以新殖利率重估價）
  r_usd＝P−1＋c×Δ（價格變動＋應計利息）。
  三種年期：B20（M＝20，20 Yr）、B30（M＝30，30 Yr）、B2030＝(r_B20＋r_B30)/2（對應 ICE 20 年以上指數，到期 20～30 年）。
  另一種對照 B10D：10 Yr 殖利率、M＝10（只當參考，不是 20 年以上）。
黃金代理（美元）：COMEX 黃金期貨近月收盤（raw/ext_usmkt/tables/best/GOLD_FUT.csv.gz），r＝close_t/close_s−1。
  GF_ER＝r − y3m_s/100×Δ（扣持有成本＝3 個月國庫券殖利率，近似「超額報酬」型期貨指數；00635U 追蹤 S&P GSCI 黃金超額報酬指數）。
  GF_RAW＝r（不扣，對照）。
  3 個月殖利率缺值用前值。
台股日對齊：台股日 d 用 tw_us_alignment 的 us_close_date(d)（d 開盤前最後一個美國收盤）。
  美元指數 I(d)＝美國序列在 ≤ us_close_date(d) 的最後一個值；美元報酬＝I(d)/I(d−1)−1（d−1＝前一個台股日）。
匯率：央行 7232 銀行間市場新台幣對美元收盤匯率（raw/ext_macro/cbc/7232_*/FTDOpenData015.csv.gz，逐日，台北 16:00 收盤）。
  主：FX(d)＝≤d 的最後一筆（台股日當天的收盤匯率；這是部位評價，不是下單訊號）；
  敏感度 FXL：FX(d)＝<d 的最後一筆（前一天）。
  新台幣報酬＝(1＋美元報酬)×FX(d)/FX(d−1)−1。
內扣費用：每個台股日扣 費率/245：美債代理 0.15%/年（00679B），黃金代理 1.0%/年（00635U）。
實際 ETF：../s137_cross_asset_sleeve/etf_tr.csv.gz 的含息 r_cc（S137 已建好，只讀）。

【對帳後補充（第一次對帳後加，2017 以後指標，未看任何策略結果）】
  第一次對帳發現黃金代理換成新台幣後，2022 比 00635U 多 10.4pp、2024 多 7.6pp，正好是新台幣貶值的幅度：
  00635U 是期貨 ETF，本金放新台幣、只用期貨取得黃金曝險，本金沒有美元匯率曝險。所以黃金代理改為「不乘匯率」：
  GLD_P＝GF_ER 的美元報酬 − 1.0%/245（主口徑黃金代理）。美債 ETF 00679B 持有美元公債現貨，有匯率曝險，維持乘匯率。
  美債主口徑代理 BND_P＝B2030（新台幣、FX(d)）。兩者都另寫進 proxy_tr.csv.gz，並補對帳 GLD_P、GLD_P_FX（乘匯率版）。
"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RAW = ROOT / 'raw'
BASE = HERE.parent / 'long_base_v3/base_daily_v3.csv.gz'
ETF = HERE.parent / 's137_cross_asset_sleeve/etf_tr.csv.gz'
FEE_B = 0.0015; FEE_G = 0.01; ANN = 245
REC_START = '2017-01-18'; REC_END = '2026-10-22'


def par_tr(y_prev, y_now, dt, M):
    c = y_prev / 100.0; y = y_now / 100.0
    v = (1 + y / 2) ** (-2 * M)
    P = c / y * (1 - v) + v
    return P - 1 + c * dt


def main():
    # ---- 公債殖利率
    fs = sorted(glob.glob(str(RAW / 'ext_usmkt/raw_dl/ustreasury/par_yield_*.csv')))
    Y = pd.concat([pd.read_csv(f) for f in fs], ignore_index=True)
    Y['Date'] = pd.to_datetime(Y['Date']); Y = Y.drop_duplicates('Date').sort_values('Date').set_index('Date')
    Y = Y.loc['2006-01-01':, ['3 Mo', '10 Yr', '20 Yr', '30 Yr']].apply(pd.to_numeric, errors='coerce')
    ymiss = {k: int(v) for k, v in Y.loc['2007-06-01':].isna().sum().items()}
    Y = Y.ffill()
    dt = Y.index.to_series().diff().dt.days / 365.25
    us = pd.DataFrame(index=Y.index)
    us['B20'] = par_tr(Y['20 Yr'].shift(1), Y['20 Yr'], dt, 20)
    us['B30'] = par_tr(Y['30 Yr'].shift(1), Y['30 Yr'], dt, 30)
    us['B2030'] = (us['B20'] + us['B30']) / 2
    us['B10D'] = par_tr(Y['10 Yr'].shift(1), Y['10 Yr'], dt, 10)
    usI = (1 + us.iloc[1:].fillna(0)).cumprod()
    # ---- 黃金期貨
    g = pd.read_csv(RAW / 'ext_usmkt/tables/best/GOLD_FUT.csv.gz', parse_dates=['date']).set_index('date').sort_index()
    g = g.loc['2006-01-01':, 'close'].astype(float)
    gd = g.index.to_series().diff().dt.days / 365.25
    y3 = Y['3 Mo'].reindex(g.index, method='ffill')
    rg = g.pct_change()
    gr = pd.DataFrame({'GF_RAW': rg, 'GF_ER': rg - y3.shift(1) / 100 * gd}).iloc[1:]
    gI = (1 + gr).cumprod()
    # ---- 台股日曆與對齊
    cal = pd.read_csv(BASE, usecols=['date'], parse_dates=['date'])['date']
    al = pd.read_csv(RAW / 'ext_usmkt/tables/tw_us_alignment.csv.gz', parse_dates=['tw_date', 'us_close_date']).set_index('tw_date')
    usd = al['us_close_date'].reindex(cal)
    assert usd.notna().all()
    lvl = pd.DataFrame(index=cal)
    for k in usI.columns:
        lvl[k] = usI[k].reindex(pd.DatetimeIndex(usd.values), method='ffill').values
    for k in gI.columns:
        lvl[k] = gI[k].reindex(pd.DatetimeIndex(usd.values), method='ffill').values
    # ---- 匯率
    fx = pd.read_csv(RAW / 'ext_macro/cbc/7232_銀行間市場新臺幣對美元收盤匯率/FTDOpenData015.csv.gz', encoding='utf-8-sig')
    fx.columns = ['date', 'fx']; fx['date'] = pd.to_datetime(fx['date'].astype(str)); fx = fx.set_index('date')['fx'].astype(float).sort_index()
    # 央行檔從 2008-01-02 起；更早一天（只用在 FXL 的第一筆）用 best/USDTWD（鉅亨，台北收盤；2008-01-02 央行 32.443）
    fx0 = pd.read_csv(RAW / 'ext_usmkt/tables/best/USDTWD.csv.gz', parse_dates=['date']).set_index('date')['close'].astype(float)
    fx = pd.concat([fx0[fx0.index < fx.index[0]].iloc[-5:], fx]).sort_index()
    fx_now = fx.reindex(cal, method='ffill')
    fx_lag = pd.Series([fx[fx.index < d].iloc[-1] for d in cal], index=cal)
    fx_missing_days = int((~cal.isin(fx.index)).sum())
    # ---- 新台幣日報酬
    rU = lvl.pct_change()
    out = pd.DataFrame(index=cal)
    for k in ['B20', 'B30', 'B2030', 'B10D']:
        out[k] = (1 + rU[k]) * fx_now / fx_now.shift(1) - 1 - FEE_B / ANN
        out[k + '_FXL'] = (1 + rU[k]) * fx_lag / fx_lag.shift(1) - 1 - FEE_B / ANN
        out[k + '_USD'] = rU[k]
    for k in ['GF_ER', 'GF_RAW']:
        out[k] = (1 + rU[k]) * fx_now / fx_now.shift(1) - 1 - FEE_G / ANN
        out[k + '_FXL'] = (1 + rU[k]) * fx_lag / fx_lag.shift(1) - 1 - FEE_G / ANN
        out[k + '_USD'] = rU[k]
    out['FX'] = fx_now; out['FXL'] = fx_lag
    out['BND_P'] = out['B2030']
    out['GLD_P'] = rU['GF_ER'] - FEE_G / ANN
    # ---- 實際 ETF（S137 etf_tr）
    e = pd.read_csv(ETF, parse_dates=['date'])
    for c in ['00679B', '00635U']:
        x = e[e.code == c].set_index('date')
        out[f'A{c}_cc'] = x['r_cc'].reindex(cal)
        out[f'A{c}_on'] = x['r_on'].reindex(cal)
        out[f'A{c}_id'] = x['r_id'].reindex(cal)
        out[f'A{c}_traded'] = x['traded'].reindex(cal)
    out.index.name = 'date'
    out.to_csv(HERE / 'proxy_tr.csv.gz', float_format='%.12g')

    # ---- 對帳（只 2017-01-18～2026-10-22）
    def rec(p, a):
        m = pd.concat([p, a], axis=1).loc[REC_START:REC_END].dropna(); m.columns = ['p', 'a']
        n = len(m)
        cg = lambda r: float((1 + r).prod() ** (ANN / n) - 1)
        d = m.p - m.a
        cp, ca = (1 + m).cumprod().iloc[:, 0], (1 + m).cumprod().iloc[:, 1]
        wk = (1 + m).cumprod().iloc[::5].pct_change().dropna()
        mo = (1 + m).groupby(m.index.to_period('M')).prod() - 1
        yr = {int(y): [float((1 + x.p).prod() - 1), float((1 + x.a).prod() - 1)] for y, x in m.groupby(m.index.year)}
        # 前後一天（實際 ETF 盤中已反映部分美國當天走勢）
        lead = float(pd.concat([p.shift(-1), a], axis=1).loc[REC_START:REC_END].dropna().corr().iloc[0, 1])
        two = (1 + m).rolling(2).apply(np.prod, raw=True).iloc[1::2] - 1
        return dict(n_days=n, corr_daily=float(m.corr().iloc[0, 1]), corr_daily_proxy_next_day=lead,
                    corr_2day=float(two.corr().iloc[0, 1]), corr_weekly5=float(wk.corr().iloc[0, 1]), corr_monthly=float(mo.corr().iloc[0, 1]),
                    cagr_proxy=cg(m.p), cagr_actual=cg(m.a), cagr_diff_pp=(cg(m.p) - cg(m.a)) * 100,
                    te_daily_ann=float(d.std(ddof=1) * np.sqrt(ANN)), te_monthly_ann=float((mo.p - mo.a).std(ddof=1) * np.sqrt(12)),
                    vol_proxy=float(m.p.std() * np.sqrt(ANN)), vol_actual=float(m.a.std() * np.sqrt(ANN)),
                    beta_actual_on_proxy=float(np.cov(m.a, m.p)[0, 1] / m.p.var()),
                    cum_proxy=float(cp.iloc[-1]), cum_actual=float(ca.iloc[-1]),
                    yearly_proxy_actual=yr)
    R = {'window': [REC_START, REC_END], 'fx_days_not_in_cbc_ffill': fx_missing_days, 'yield_missing_since_2007_06_ffill': ymiss,
         '00679B': {}, '00635U': {}}
    for k in ['B20', 'B30', 'B2030', 'B10D', 'B20_FXL', 'B2030_FXL']:
        R['00679B'][k] = rec(out[k], out['A00679B_cc'])
    for k in ['GF_ER', 'GF_RAW', 'GF_ER_FXL']:
        R['00635U'][k] = rec(out[k], out['A00635U_cc'])
    R['00635U']['GLD_P'] = rec(out['GLD_P'], out['A00635U_cc'])
    R['00635U']['GF_RAW_noFX'] = rec(rU['GF_RAW'] - FEE_G / ANN, out['A00635U_cc'])
    R['00679B']['BND_P'] = R['00679B']['B2030']
    # 實際 ETF 在基底日曆上的缺值（上市後）
    for c in ['00679B', '00635U']:
        s = out[f'A{c}_cc']; fv = s.first_valid_index()
        R[f'{c}_first_return_day'] = str(fv.date())
        R[f'{c}_nan_after_first'] = int(s.loc[fv:].isna().sum())
        R[f'{c}_untraded_days_after_first'] = int((out[f'A{c}_traded'].loc[fv:] == False).sum())
    json.dump(R, open(HERE / 'recon.json', 'w'), ensure_ascii=False, indent=1)
    for c in ['00679B', '00635U']:
        for k, v in R[c].items():
            print(c, k, {kk: (round(vv, 4) if isinstance(vv, float) else vv) for kk, vv in v.items() if kk != 'yearly_proxy_actual'})
    print({k: v for k, v in R.items() if k not in ('00679B', '00635U')})


if __name__ == '__main__':
    main()
