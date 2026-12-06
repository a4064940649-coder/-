#!/usr/bin/env python3
"""MON-13 LONG-S30：從原始日 K（raw/pre2015/asoul_twse_2007_2015H1、raw/tsd_extra/daily）、TWT49U、股數檔、0050 銜接檔，
獨立重算 4 個形成日的「市值前 150」與「最低 β 30 檔」，對 results.json。不載面板、不 import 任何研究程式。python3 -I -B m_raw.py
另做 B2 抽查：面板以外的原始價 vs 研究員的 nav 不可直接比，這裡只輸出原始收盤／開盤供 MONITOR 引用。"""
import json, glob
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent.parent
AG = H.parent; RAW = AG.parent / 'raw'
R = json.load(open(H / 'results.json', encoding='utf-8'))
sh = pd.read_parquet(AG / 'o_lc_sector_rotation_pit' / 'data' / 'shares_full.parquet'); sh.columns = sh.columns.astype(str)
e50 = pd.read_csv(AG / 's75_continuous_2008_2026' / 'v2_2026-11-21' / 'e50_spliced.csv', parse_dates=['date']).set_index('date')['adj']
tw = []
for y in range(2014, 2021):
    for f in sorted(glob.glob(str(RAW / f'twt49u/twse-exright/{y}/*.csv.gz'))):
        tw.append(pd.read_csv(f, dtype={'code': str}, parse_dates=['date']))
tw = pd.concat(tw).drop_duplicates(['date', 'code'], keep='last').set_index(['date', 'code'])['ref_price']


def panel_from(df):
    df = df[df['code'].isin(sh.columns)]
    g = lambda c: df.pivot_table(index='date', columns='code', values=c, aggfunc='last').sort_index()
    C, O, CH = g('close'), g('open'), g('change')
    C = C.where(C > 0); O = O.reindex_like(C); CH = CH.reindex_like(C)
    return C, O, CH


def returns(C, CH):
    has = C.notna()
    CF = C.ffill(); prevC = CF.shift(1)
    chg = CH.copy()
    zero = chg.fillna(0) == 0
    # (a) TWT49U 參考價
    st = C.stack(); ix = st.index.intersection(tw.index)
    REFX = pd.Series(tw.reindex(ix).to_numpy(), index=ix).unstack().reindex_like(C) if len(ix) else C * np.nan
    m = has & REFX.notna() & zero
    rr = C / REFX; oob = m & ~((rr >= 0.899) & (rr <= 1.101))
    REFX = REFX.where(~oob, prevC)
    chg = chg.where(~m, C - REFX)
    # (b) 前一日無成交
    prev_tr = has.shift(1, fill_value=False)
    m3 = has & zero & ~REFX.notna() & ~prev_tr & ((C - prevC).abs() > 1e-9) & ((C / prevC - 1).abs() <= 0.105)
    chg = chg.where(~m3, C - prevC)
    ref = C - chg; ref = ref.where(ref > 0)
    Rt = C / ref - 1
    Rt = Rt.where(Rt.abs() <= 0.5)
    Rt = Rt.where(Rt.notna(), (C / prevC - 1).where(has, 0.0))
    Rt = Rt.fillna(0.0)
    return Rt, CF, has


def basket(C, O, CH, form, lag=63):
    Rt, CF, has = returns(C, CH)
    idx = C.index; t = idx.get_loc(pd.Timestamp(form))
    G = (1 + Rt).cumprod()
    S = sh.reindex(sh.index.union(idx)).ffill().reindex(idx).reindex(columns=C.columns)
    mc_l = (S.iloc[t - lag] * CF.iloc[t - lag]) * (G.iloc[t] / G.iloc[t - lag])
    mc_n = S.iloc[t] * CF.iloc[t]
    mc = mc_l.where(mc_l.notna(), mc_n)
    rm = e50.reindex(idx).pct_change()
    a = max(0, t - 251)
    X = Rt.iloc[a:t + 1].where(has.iloc[a:t + 1]); y = rm.iloc[a:t + 1]
    beta = {}
    for c in C.columns:
        ok = X[c].notna() & y.notna()
        if ok.sum() >= 200:
            xx, yy = X[c][ok].to_numpy(), y[ok].to_numpy()
            beta[c] = float(np.sum((xx - xx.mean()) * (yy - yy.mean())) / np.sum((yy - yy.mean()) ** 2))
    beta = pd.Series(beta)
    el = [c for c in C.columns if has.iloc[t][c] and not c.startswith('91') and np.isfinite(mc.get(c, np.nan)) and mc[c] > 0 and c in beta.index]
    top = sorted(el, key=lambda c: (-mc[c], list(C.columns).index(c)))[:150]
    hold = sorted(sorted(top, key=lambda c: (beta[c], c))[:30])
    return top, hold, beta, len(el), str(idx[t - lag].date()), str(idx[a].date())


out = {}
a = pd.read_csv(RAW / 'pre2015' / 'asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, parse_dates=['date'],
                usecols=['date', 'code', 'open', 'close', 'change'])
a = a[a['date'] <= '2013-12-31']
C, O, CH = panel_from(a); del a
for form in ('2007-12-31', '2008-09-30', '2012-06-29'):
    top, hold, beta, nel, dlag, dwin = basket(C, O, CH, form)
    rc = R['holdings_codes'][form].split()
    out[form] = dict(n_elig=nel, lag_date=dlag, beta_window_start=dwin, beta_window_end=form, overlap_hold=len(set(hold) & set(rc)),
                     only_mine=sorted(set(hold) - set(rc)), only_res=sorted(set(rc) - set(hold)), mine=' '.join(hold),
                     beta_mean_mine=round(float(np.mean([beta[c] for c in hold])), 3))
d = []
for y in (2018, 2019):
    for f in sorted(glob.glob(str(RAW / f'tsd_extra/daily/{y}/*.parquet'))):
        x = pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'close', 'change'])
        d.append(x[x['market'] == 'twse'])
d = pd.concat(d); d['date'] = pd.to_datetime(d['date'])
C, O, CH = panel_from(d); del d
for form in ('2019-12-31',):
    top, hold, beta, nel, dlag, dwin = basket(C, O, CH, form)
    rc = R['holdings_codes'][form].split()
    out[form] = dict(n_elig=nel, lag_date=dlag, beta_window_start=dwin, beta_window_end=form, overlap_hold=len(set(hold) & set(rc)),
                     only_mine=sorted(set(hold) - set(rc)), only_res=sorted(set(rc) - set(hold)), mine=' '.join(hold),
                     beta_mean_mine=round(float(np.mean([beta[c] for c in hold])), 3))
# 研究員 holdings_info 的 n_elig 與 β 平均
hi = {x['form']: x for x in R['holdings_info']['mcap']}
for k in out:
    out[k]['res_n_elig'] = hi[k]['n_elig']; out[k]['res_beta_mean'] = round(hi[k]['beta_mean'], 3)
print(json.dumps(out, ensure_ascii=False, indent=1))
(H / 'monitor' / 'm_raw_out.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
