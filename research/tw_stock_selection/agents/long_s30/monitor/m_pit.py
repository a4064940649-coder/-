#!/usr/bin/env python3
"""MON-13 LONG-S30 股數來源敏感度（m_fix 前半同）；（面板；不 import 研究員程式）。python3 -I -B m_fix.py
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

# V2：2014 前全部改用外資持股月報 issued_shares（PIT 月底快照），沒有才用 shares_full
SH2b = FW.reindex(FW.index.union(IDX)).ffill().reindex(IDX).reindex(columns=COLS).to_numpy(np.float64)
cut = int(np.searchsorted(IDX.values, np.datetime64('2014-01-01')))
SHP = SH.copy(); pre = np.isfinite(SH2b[:cut]); SHP[:cut] = np.where(pre, SH2b[:cut], SH[:cut])
MC3 = mcap(SHP); del SH2b, SHP
H3 = {}; ov = []
for t, te in FR:
    b = betas(t)
    mc = MC3[t]
    el = (P.MK[t] == 1) & P.has[t] & not91 & ~INNOV[t] & np.isfinite(b) & np.isfinite(mc) & (mc > 0); c = np.flatnonzero(el)
    top = c[np.argsort(-mc[c], kind='stable')][:150]
    H3[te] = np.sort(top[np.lexsort((top, b[top]))][:30])
    if t < cut:
        ov.append(dict(form=str(IDX[t].date()), overlap_hold=len(set(H3[te]) & set(H1[te])), overlap_top=None))
out['pit_overlap_2008_2013'] = ov
stlib = T._G['stlib']; tick0, tax0 = stlib.etf_tick, T._G['TAX_ETF']
keys = ('E50', 'E50O', 'E50O_raw', 'E50C_raw'); old = {k: getattr(P, k) for k in keys}
def run_swap(Dc, Do, **kw):
    t0 = P.t0
    c = Dc.copy(); c[:t0] = E50[:t0]; c = c / c[t0] * E50[t0]
    o = Do.copy(); o[:t0 + 1] = E50O[:t0 + 1]; o[t0 + 1:] = Do[t0 + 1:] / Dc[t0] * E50[t0]
    try:
        P.E50 = c; P.E50O = o; P.E50O_raw = np.full(P.T, 100.0); P.E50C_raw = np.full(P.T, 100.0)
        stlib.etf_tick = lambda p: 2 * 0.004 * p; T._G['TAX_ETF'] = 0.003
        return T.run(**kw).nav
    finally:
        for k in keys:
            setattr(P, k, old[k])
        stlib.etf_tick = tick0; T._G['TAX_ETF'] = tax0
npth = pd.read_csv(H / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
def w(n, a, b):
    pa = pd.Period(a, 'M').to_timestamp(); pb = pd.Period(b, 'M').to_timestamp(how='end')
    pre = n.index[n.index < pa]; d0 = pre[-1] if len(pre) else n.index[0]
    x = n.loc[d0:pb]; r = x.pct_change().iloc[1:]
    return float((1 + r).prod() ** (245 / len(r)) - 1), float((x / x.cummax() - 1).min())
def bear(n, a, b):
    x = n.loc[a:b]; return float((x / x.cummax() - 1).min())
BE = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31')}
res = {}
for nmv, Hd in (('orig', H1), ('fill_missing', H2), ('pit_foreign_pre2014', H3)):
    Dc, Do = index(Hd)
    bs = stats(Dc)
    dd = []; dc = []; bb = {k: [] for k in BE}
    for s in (0, 1, 2, 3):
        for cap in (6e5, 8e5, 1e6, 1.5e6, 2e6):
            k = f'{int(cap / 1e4)}萬|+{s}'
            l = run_swap(Dc, Do, shift=s, capital=cap); c = npth['CUR|' + k]
            cl, ml = w(l, '2008-01', '2018-12'); cc, mc_ = w(c, '2008-01', '2018-12')
            dd.append((ml - mc_) * 100); dc.append((cl - cc) * 100)
            for q, (a, b) in BE.items():
                bb[q].append((bear(l, a, b) - bear(c, a, b)) * 100)
            if k == '100萬|+0':
                main = dict(train=w(l, '2008-01', '2018-12'), full=w(l, '2008-01', '2026-10'))
    res[nmv] = dict(basket=bs, main=main, train_dd_med=round(float(np.median(dd)), 2), n_dd05=int(sum(x >= 0.5 for x in dd)), train_dc_med=round(float(np.median(dc)), 2),
                    bears_med={q: round(float(np.median(v)), 2) for q, v in bb.items()},
                    T1=sum(x >= 0.5 for x in dd) >= 15, T2=float(np.median(dc)) >= -1, T4=all(float(np.median(v)) >= 0.5 for v in bb.values()))
out['sens'] = res
out['restored'] = bool(np.array_equal(P.E50, E50) and T._G['TAX_ETF'] == tax0)
print(json.dumps({k: out[k] for k in ('pit_overlap_2008_2013', 'sens', 'restored')}, ensure_ascii=False, indent=1, default=str))
(H / 'monitor' / 'm_pit_out.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
