#!/usr/bin/env python3
"""MON-13 LONG-S30 補充檢查（面板；不 import 研究員程式）。python3 -I -B m_fix.py
a 2007-12-31 持股重算（m_panel 的窗起點寫錯，這裡改 max(0,·)）
b 股數缺漏的偏向：缺股數者改用第二來源（外資持股月報 issued_shares，月底快照、落後 63 交易日）補，重算籃子與指數，比較
c 股數第二來源抽查：shares_full vs 外資持股月報 issued_shares
d 2014 前 REF＝當日收盤（漲跌價差 0）時開盤指數用到當日收盤：改 ro＝1 重跑 R_LOWB 主跑，看差多少
"""
import sys, json, glob
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent.parent
AG = H.parent
RAW = AG.parent / 'raw'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                         # noqa: E402

P, U = T.panel()
R = json.load(open(H / 'results.json', encoding='utf-8'))
nm = pd.read_csv(H / 'nav_main.csv.gz', index_col=0, parse_dates=True)
IDX = pd.DatetimeIndex(P.IDX); COLS = np.array(P.COLS).astype(str); ci = {c: j for j, c in enumerate(COLS)}
E50 = np.array(P.E50, float).copy(); E50O = np.array(P.E50O, float).copy()
out = {}
me = pd.Series(np.arange(P.T), index=IDX).groupby(IDX.to_period('M')).max()
FR = [(int(t), int(t) + 1) for m, t in me.items() if m.month in (3, 6, 9, 12) and m >= pd.Period('2007-12', 'M') and t + 1 < P.T]
sh = pd.read_parquet(AG / 'o_lc_sector_rotation_pit' / 'data' / 'shares_full.parquet'); sh.columns = sh.columns.astype(str)
SH = sh.reindex(sh.index.union(IDX)).ffill().reindex(IDX).reindex(columns=COLS).to_numpy(np.float64)
# 第二來源：外資持股月報 issued_shares（上市）
fh = []
for f in sorted(glob.glob(str(RAW / 'ext_ownership/upstream_tsd/data/meta/foreign_holding/foreign_holding_*.csv.gz'))):
    if int(f[-11:-7]) > 2016:
        continue
    d = pd.read_csv(f, usecols=['date', 'market', 'stock_id', 'issued_shares'], dtype={'stock_id': str})
    fh.append(d[d['market'] == 'twse'])
fh = pd.concat(fh); fh['date'] = pd.to_datetime(fh['date'])
FW = fh.pivot_table(index='date', columns='stock_id', values='issued_shares', aggfunc='last')
# 月底快照 → 次一交易日可用
FW.index = [IDX[IDX > d][0] if (IDX > d).any() else d for d in FW.index]
FW = FW[~FW.index.duplicated(keep='last')]
SH2 = FW.reindex(FW.index.union(IDX)).ffill().reindex(IDX).reindex(columns=COLS).to_numpy(np.float64)
lag = 63
def mcap(S):
    l = np.full((P.T, P.N), np.nan); l[lag:] = (S * P.CF)[:-lag] * (P.G[lag:] / P.G[:-lag])
    n = S * P.CF
    return np.where(np.isfinite(l), l, n)
MC1 = mcap(SH)
SHF = np.where(np.isfinite(SH), SH, SH2)                       # 只補缺的
MC2 = mcap(SHF)
del SH2
rm = np.r_[np.nan, E50[1:] / E50[:-1] - 1]
rm[(IDX >= '2025-06-11') & (IDX <= '2025-06-17')] = np.nan
INNOV, _ = T.K.s4lib.innov_panel(P)
not91 = np.array([not c.startswith('91') for c in COLS])

def betas(t):
    a = max(0, t - 251)
    X = np.where(P.has[a:t + 1], P.R[a:t + 1], np.nan); y = rm[a:t + 1][:, None]
    ok = np.isfinite(X) & np.isfinite(y); n = ok.sum(0)
    with np.errstate(invalid='ignore', divide='ignore'):
        xm = np.where(ok, X, 0).sum(0) / n; ym = np.where(ok, y, 0).sum(0) / n
        b = (np.where(ok, X - xm, 0) * np.where(ok, y - ym, 0)).sum(0) / (np.where(ok, y - ym, 0) ** 2).sum(0)
    b[n < 200] = np.nan
    return b

H1, H2 = {}, {}; rows = []
for t, te in FR:
    b = betas(t)
    base_el = (P.MK[t] == 1) & P.has[t] & not91 & ~INNOV[t] & np.isfinite(b)
    res = {}
    for nmk, MC in (('orig', MC1), ('fill', MC2)):
        mc = MC[t]; el = base_el & np.isfinite(mc) & (mc > 0); c = np.flatnonzero(el)
        top = c[np.argsort(-mc[c], kind='stable')][:150]
        hold = np.sort(top[np.lexsort((top, b[top]))][:30])
        res[nmk] = (top, hold)
    H1[te] = res['orig'][1]; H2[te] = res['fill'][1]
    d = str(IDX[t].date())
    miss = base_el & ~np.isfinite(MC1[t])
    added_top = sorted(set(COLS[res['fill'][0]]) - set(COLS[res['orig'][0]]))
    added_hold = sorted(set(COLS[res['fill'][1]]) - set(COLS[res['orig'][1]]))
    rows.append(dict(form=d, n_elig_missing=int(miss.sum()), n_missing_filled=int((miss & np.isfinite(MC2[t])).sum()), added_top150=added_top,
                     added_hold=added_hold, beta_added_top=[round(float(b[ci[c]]), 2) for c in added_top],
                     match_res=set(COLS[res['orig'][1]]) == set(R['holdings_codes'][d].split())))
out['holdings_match_all76_fixed'] = all(r['match_res'] for r in rows)
out['missing'] = [r for r in rows if r['n_elig_missing'] > 0]

# 指數（同 m_panel 的獨立寫法）
FEE = 0.001425 * 0.28; TAX = 0.003
def tick(p):
    p = np.asarray(p, float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)
def index(Hd, ro1_mask=None):
    t0 = P.t0; Dc = np.full(P.T, np.nan); Do = np.full(P.T, np.nan); Dc[t0] = 1e6
    hold = Hd[t0]; v = np.full(30, 1e6 / 30)
    for t in range(t0 + 1, P.T):
        o = P.O[t, hold]; ref = P.REF[t, hold]
        ro = np.where(np.isfinite(o) & (o > 0) & np.isfinite(ref) & (ref > 0), o / ref, 1.0)
        if ro1_mask is not None:
            ro = np.where(ro1_mask[t, hold], 1.0, ro)
        Do[t] = float((v * ro).sum())
        v = v * (1 + np.nan_to_num(P.R[t, hold]))
        if t in Hd:
            new = Hd[t]; W = v.sum(); cur = dict(zip(hold.tolist(), v.tolist()))
            allj = sorted(set(cur) | set(new.tolist())); ns = set(new.tolist())
            px = P.CF[t, allj]; sl = 0.5 * tick(px) / px + 0.003; sl = dict(zip(allj, np.where(np.isfinite(sl), sl, 0.004)))
            cost = 0.0
            for _ in range(50):
                tg = (W - cost) / 30; c2 = 0.0
                for j in allj:
                    dl = (tg if j in ns else 0.0) - cur.get(j, 0.0)
                    c2 += (-dl) * (FEE + TAX + sl[j]) if dl < 0 else dl * (FEE + sl[j])
                if abs(c2 - cost) < 1e-9:
                    break
                cost = c2
            hold = new; v = np.full(30, (W - cost) / 30)
        Dc[t] = v.sum()
    return Dc, Do
def stats(Dc):
    s = pd.Series(Dc, index=IDX).loc[IDX[P.t0]:]
    o = {}
    for k, (a, b) in (('2008-2013', ('2008-01-02', '2013-12-31')), ('全期', ('2008-01-02', '2026-10-22'))):
        x = s.loc[a:b]; r = x.pct_change().iloc[1:]
        o[k] = dict(CAGR=round(float((1 + r).prod() ** (245 / len(r)) - 1) * 100, 2), MDD=round(float((x / x.cummax() - 1).min()) * 100, 2))
    for k in ('2008', '2011'):
        x = s.loc[k]; o['bear' + k] = round(float((x / x.cummax() - 1).min()) * 100, 2)
    return o
D1, Do1 = index(H1); D2, Do2 = index(H2)
out['basket_orig'] = stats(D1); out['basket_filled'] = stats(D2)
out['basket_orig_vs_nav_main_maxrel'] = float((pd.Series(D1, index=IDX).loc[IDX[P.t0]:] / nm['LOWB_basket_v3cost'] - 1).abs().max())

# c 股數抽查
smp = []
for d, c in (('2008-06-30', '2330'), ('2008-06-30', '1301'), ('2009-12-31', '2412'), ('2010-06-30', '2882'), ('2011-12-30', '2002'),
             ('2012-06-29', '1216'), ('2013-06-28', '2317'), ('2014-06-30', '2454'), ('2015-06-30', '2891'), ('2016-06-30', '1101'), ('2008-03-31', '4904'), ('2009-06-30', '2408')):
    t = int(np.searchsorted(IDX.values, np.datetime64(d))); j = ci[c]
    fv = FW[c].loc[:IDX[t]].dropna()
    smp.append(dict(date=d, code=c, shares_full=float(SH[t, j]), foreign_issued=float(fv.iloc[-1]) if len(fv) else None,
                    ratio=round(float(SH[t, j] / fv.iloc[-1]), 4) if len(fv) else None))
out['shares_check'] = smp

# d 開盤指數用到當日收盤的影響
prevC = np.vstack([np.full((1, P.N), np.nan), P.CF[:-1]])
with np.errstate(invalid='ignore'):
    m = P.has & (np.abs(P.REF - P.C) < 1e-9) & (np.abs(P.C - prevC) > 1e-9)
del prevC
_, Do3 = index(H1, m)
stlib = T._G['stlib']; tick0, tax0 = stlib.etf_tick, T._G['TAX_ETF']
keys = ('E50', 'E50O', 'E50O_raw', 'E50C_raw'); old = {k: getattr(P, k) for k in keys}
def run_swap(Dc, Do):
    t0 = P.t0
    c = Dc.copy(); c[:t0] = E50[:t0]; c = c / c[t0] * E50[t0]
    o = Do.copy(); o[:t0 + 1] = E50O[:t0 + 1]; o[t0 + 1:] = Do[t0 + 1:] / Dc[t0] * E50[t0]
    try:
        P.E50 = c; P.E50O = o; P.E50O_raw = np.full(P.T, 100.0); P.E50C_raw = np.full(P.T, 100.0)
        stlib.etf_tick = lambda p: 2 * 0.004 * p; T._G['TAX_ETF'] = 0.003
        return T.run().nav
    finally:
        for k in keys:
            setattr(P, k, old[k])
        stlib.etf_tick = tick0; T._G['TAX_ETF'] = tax0
def segs(n):
    o = {}
    for k, (a, b) in (('訓練', ('2008-01-02', '2018-12-31')), ('全期', ('2008-01-02', '2026-10-22')), ('2008-01～2015-06', ('2008-01-02', '2015-06-30'))):
        x = n.loc[a:b]; r = x.pct_change().iloc[1:]
        o[k] = dict(CAGR=round(float((1 + r).prod() ** (245 / len(r)) - 1) * 100, 3), MDD=round(float((x / x.cummax() - 1).min()) * 100, 3))
    return o
nA = run_swap(D1, Do1); nB = run_swap(D1, Do3); nC = run_swap(D2, Do2)
out['engine_my_index_vs_nav_main_maxrel'] = float((nA / nm['v3_strict|LOWB'] - 1).abs().max())
out['open_ro1_effect'] = dict(n_cells=int(m[:int(np.searchsorted(IDX.values, np.datetime64('2014-01-01')))].sum()), main=segs(nA), ro1=segs(nB))
out['filled_shares_account'] = dict(main=segs(nA), filled=segs(nC))
out['restored'] = bool(np.array_equal(P.E50, E50) and T._G['TAX_ETF'] == tax0 and stlib.etf_tick(30.0) == 0.01)
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
(H / 'monitor' / 'm_fix_out.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
