#!/usr/bin/env python3
"""MON-13 LONG-S30：面板層檢查（不 import longs30lib／run_long_s30；只用 long_tool 引擎載面板與跑原版／自己的換底倉）。
python3 -I -B m_panel.py
1 自己重算 76 次形成的持股（PIT 市值、β）並對 results.json holdings_codes
2 前視檢查：市值落後值缺而改用當日股數的次數；β 窗是否含 t 之後
3 自己重算組合指數（Dc、Do）並對 nav_main LOWB_basket_v3cost
4 事件抽查：持股期間下市、長停牌、除權息／減資
5 引擎：同一程序內先跑自己的換底倉再跑原版 → 與 base 相同；20 條 CUR 路徑新跑 vs nav_paths；自己的指數＋自己的包裝跑 R_LOWB 主跑 vs nav_main
"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent.parent
AG = H.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                         # noqa: E402  引擎（非研究員程式）

P, U = T.panel()
R = json.load(open(H / 'results.json', encoding='utf-8'))
nm = pd.read_csv(H / 'nav_main.csv.gz', index_col=0, parse_dates=True)
npth = pd.read_csv(H / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
out = {}
IDX = pd.DatetimeIndex(P.IDX); COLS = np.array(P.COLS).astype(str); ci = {c: j for j, c in enumerate(COLS)}
E50 = np.array(P.E50, float).copy(); E50O = np.array(P.E50O, float).copy()

# ---------------- 1 形成日
me = pd.Series(np.arange(P.T), index=IDX).groupby(IDX.to_period('M')).max()
FR = [(int(t), int(t) + 1) for m, t in me.items() if m.month in (3, 6, 9, 12) and m >= pd.Period('2007-12', 'M') and t + 1 < P.T]
out['n_form'] = len(FR); out['first_trade_is_t0'] = FR[0][1] == P.t0
sh = pd.read_parquet(AG / 'o_lc_sector_rotation_pit' / 'data' / 'shares_full.parquet')
sh.columns = sh.columns.astype(str)
SH = sh.reindex(sh.index.union(IDX)).ffill().reindex(IDX).reindex(columns=COLS).to_numpy(np.float64)
# 市值：t−63 的股數×收盤，乘 G 的變化；落後值缺 → 當日
lag = 63
MCl = np.full((P.T, P.N), np.nan); MCl[lag:] = (SH * P.CF)[:-lag] * (P.G[lag:] / P.G[:-lag])
MCn = SH * P.CF
rm = np.r_[np.nan, E50[1:] / E50[:-1] - 1]
rm[(IDX >= '2025-06-11') & (IDX <= '2025-06-17')] = np.nan
INNOV, _ = T.K.s4lib.innov_panel(P)
not91 = np.array([not c.startswith('91') for c in COLS])
mine = {}; fb = []; diffs = []
for t, te in FR:
    a = t - 251
    X = np.where(P.has[a:t + 1], P.R[a:t + 1], np.nan); y = rm[a:t + 1]
    beta = np.full(P.N, np.nan)
    for j in range(P.N):
        ok = np.isfinite(X[:, j]) & np.isfinite(y)
        if ok.sum() >= 200:
            xx, yy = X[ok, j], y[ok]
            beta[j] = np.sum((xx - xx.mean()) * (yy - yy.mean())) / np.sum((yy - yy.mean()) ** 2)
    mc = np.where(np.isfinite(MCl[t]), MCl[t], MCn[t])
    el = (P.MK[t] == 1) & P.has[t] & not91 & ~INNOV[t] & np.isfinite(mc) & (mc > 0) & np.isfinite(beta)
    c = np.flatnonzero(el)
    top = c[np.argsort(-mc[c], kind='stable')][:150]
    hold = np.sort(top[np.lexsort((top, beta[top]))][:30])
    d = str(IDX[t].date())
    mine[d] = ' '.join(COLS[hold])
    nfb = int((~np.isfinite(MCl[t, top])).sum())
    fb.append(dict(form=d, top150_fallback_now=nfb, hold_fallback_now=int((~np.isfinite(MCl[t, hold])).sum()),
                   fb_codes=' '.join(COLS[top[~np.isfinite(MCl[t, top])]])))
    rc = R['holdings_codes'][d].split()
    if set(rc) != set(mine[d].split()):
        diffs.append(dict(form=d, only_mine=sorted(set(mine[d].split()) - set(rc)), only_res=sorted(set(rc) - set(mine[d].split()))))
out['holdings_match_all76'] = len(diffs) == 0; out['holdings_diffs'] = diffs
out['fallback_now'] = [x for x in fb if x['top150_fallback_now'] > 0]
out['fallback_total_hold'] = int(sum(x['hold_fallback_now'] for x in fb))
# 缺股數：合格（不看市值）但沒有股數者，是否落在「若有股數」會進前 150？用成交值近似（前 150 名成交值）
miss = []
for t, te in FR[::4]:
    hasb = (P.MK[t] == 1) & P.has[t] & not91 & ~INNOV[t]
    nosh = hasb & ~np.isfinite(SH[t])
    miss.append(dict(form=str(IDX[t].date()), n_elig_noshares=int(nosh.sum()), codes=' '.join(COLS[nosh][:12])))
out['missing_shares_yearly'] = miss
del MCl, MCn

# ---------------- 3 自己重算組合指數
FEE = 0.001425 * 0.28; TAX = 0.003
def tick(p):
    p = np.asarray(p, float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)
Hd = {}
for t, te in FR:
    Hd[te] = np.array(sorted(ci[c] for c in R['holdings_codes'][str(IDX[t].date())].split()))
t0 = P.t0
Dc = np.full(P.T, np.nan); Do = np.full(P.T, np.nan); Dc[t0] = 1e6
hold = Hd[t0]; v = np.full(30, 1e6 / 30)
for t in range(t0 + 1, P.T):
    o = P.O[t, hold]; ref = P.REF[t, hold]
    ro = np.where(np.isfinite(o) & (o > 0) & np.isfinite(ref) & (ref > 0), o / ref, 1.0)
    Do[t] = float((v * ro).sum())
    v = v * (1 + np.nan_to_num(P.R[t, hold]))
    if t in Hd:
        new = Hd[t]; W = v.sum(); cur = dict(zip(hold.tolist(), v.tolist()))
        allj = sorted(set(cur) | set(new.tolist())); ns = set(new.tolist())
        px = P.CF[t, allj]
        sl = 0.5 * tick(px) / px + 0.003
        sl = dict(zip(allj, np.where(np.isfinite(sl), sl, 0.004)))
        cost = 0.0
        for _ in range(50):
            tg = (W - cost) / 30; c2 = 0.0
            for j in allj:
                dlt = (tg if j in ns else 0.0) - cur.get(j, 0.0)
                c2 += (-dlt) * (FEE + TAX + sl[j]) if dlt < 0 else dlt * (FEE + sl[j])
            if abs(c2 - cost) < 1e-9:
                break
            cost = c2
        hold = new; v = np.full(30, (W - cost) / 30)
    Dc[t] = v.sum()
mb = pd.Series(Dc, index=IDX).loc[IDX[t0]:]
rel = (mb / nm['LOWB_basket_v3cost'] - 1).abs()
out['basket_index_maxrel'] = float(rel.max()); out['basket_index_end'] = [float(mb.iloc[-1]), float(nm['LOWB_basket_v3cost'].iloc[-1])]

# ---------------- 4 事件抽查：持股期間的下市、停牌、除權息大跳
hold_t = np.zeros((P.T, P.N), bool)
tes = sorted(Hd)
for i, te in enumerate(tes):
    end = tes[i + 1] if i + 1 < len(tes) else P.T - 1
    hold_t[te + 1:end + 1, Hd[te]] = True
ev = []
# 下市：持有中且之後再也沒有成交
lasttr = np.array([np.flatnonzero(P.has[:, j]).max() if P.has[:, j].any() else -1 for j in range(P.N)])
for j in np.flatnonzero(hold_t.any(0)):
    lt = lasttr[j]
    if lt < P.T - 1 and lt + 1 < P.T and hold_t[lt + 1, j]:
        nxt = [te for te in tes if te > lt]
        ev.append(dict(kind='下市／不再成交', code=COLS[j], last_trade=str(IDX[lt].date()), last_close=float(P.C[lt, j]),
                       next_rebal=str(IDX[nxt[0]].date()) if nxt else None, R_after_sum=float(np.abs(P.R[lt + 1:(nxt[0] if nxt else P.T) + 1, j]).sum()),
                       CF_at_rebal=float(P.CF[nxt[0], j]) if nxt else None))
# 停牌：持有中連續無成交 ≥ 10 天
for j in np.flatnonzero(hold_t.any(0)):
    nt = hold_t[:, j] & ~P.has[:, j] & (np.arange(P.T) <= lasttr[j])
    if nt.sum() >= 10:
        run = 0; best = (0, 0)
        for t in range(P.T):
            run = run + 1 if nt[t] else 0
            if run > best[0]:
                best = (run, t)
        if best[0] >= 10:
            te_ = best[1] + 1
            ev.append(dict(kind='停牌', code=COLS[j], days=best[0], from_=str(IDX[best[1] - best[0] + 1].date()), to=str(IDX[best[1]].date()),
                           R_during=float(np.abs(P.R[best[1] - best[0] + 1:best[1] + 1, j]).sum()),
                           resume=str(IDX[te_].date()) if te_ < P.T else None, R_resume=float(P.R[te_, j]) if te_ < P.T else None,
                           C_before=float(P.CF[best[1] - best[0], j]), C_resume=float(P.C[te_, j]) if te_ < P.T else None, REF_resume=float(P.REF[te_, j]) if te_ < P.T else None))
# 大跳：持有中 |收盤/前收−1|>12% 而 R 小（除權息、減資、分割）
prevC = np.vstack([np.full((1, P.N), np.nan), P.CF[:-1]])
with np.errstate(invalid='ignore', divide='ignore'):
    raw = P.C / prevC - 1
mask = hold_t & P.has & (np.abs(raw) > 0.12)
tt, jj = np.nonzero(mask)
for t, j in list(zip(tt, jj))[:40]:
    ev.append(dict(kind='價格大跳', code=COLS[j], date=str(IDX[t].date()), prevC=float(prevC[t, j]), C=float(P.C[t, j]), REF=float(P.REF[t, j]), O=float(P.O[t, j]),
                   R=float(P.R[t, j]), raw=float(raw[t, j])))
out['events'] = ev
out['n_big_jump_days_held'] = int(mask.sum())
# 2014 前除權息日（CHG=0 → REF=當日收盤）在持股中的次數：用 REF==C 且 C≠前收
with np.errstate(invalid='ignore'):
    refc = hold_t & P.has & (np.abs(P.REF - P.C) < 1e-9) & (np.abs(P.C - prevC) > 1e-9)
out['held_days_REF_eq_close_and_C_ne_prev'] = dict(pre2014=int(refc[IDX < '2014-01-01'].sum()), post2014=int(refc[IDX >= '2014-01-01'].sum()))
del hold_t, prevC, raw, mask, refc

# ---------------- 5 引擎
LB = T.LB
def eqcent(a, b):
    return int(((a.round(2) - b.round(2)).abs() > 0).sum())
base = LB.load_base('v3')['navC']
stlib = T._G['stlib']; tick0, tax0 = stlib.etf_tick, T._G['TAX_ETF']
keys = ('E50', 'E50O', 'E50O_raw', 'E50C_raw')
old = {k: getattr(P, k) for k in keys}
Dcf = Dc.copy(); Dcf[:t0] = E50[:t0]; Dof = Do.copy(); Dof[:t0 + 1] = E50O[:t0 + 1]
Dcs = Dcf / Dcf[t0] * E50[t0]; Dos = Dof.copy(); Dos[t0 + 1:] = Dof[t0 + 1:] / Dcf[t0] * E50[t0]
try:
    P.E50 = Dcs; P.E50O = Dos; P.E50O_raw = np.full(P.T, 100.0); P.E50C_raw = np.full(P.T, 100.0)
    stlib.etf_tick = lambda p: 2 * 0.004 * p; T._G['TAX_ETF'] = 0.003
    rl = T.run()
finally:
    for k in keys:
        setattr(P, k, old[k])
    stlib.etf_tick = tick0; T._G['TAX_ETF'] = tax0
out['my_swap_LOWB_vs_nav_main'] = dict(maxrel=float((rl.nav / nm['v3_strict|LOWB'] - 1).abs().max()), end_mine=float(rl.nav.iloc[-1]), end_res=float(nm['v3_strict|LOWB'].iloc[-1]))
r0 = T.run()
out['after_my_swap_CUR_vs_base_cent_diffs'] = eqcent(r0.nav, base)
out['restored'] = bool(np.array_equal(P.E50, E50) and stlib.etf_tick(30.0) == 0.01 and T._G['TAX_ETF'] == tax0)
pd_ = {}
for s in (0, 1, 2, 3):
    for cap in (6e5, 8e5, 1e6, 1.5e6, 2e6):
        k = f'{int(cap / 1e4)}萬|+{s}'
        r = T.run(shift=s, capital=cap)
        pd_[k] = float((r.nav - npth['CUR|' + k]).abs().max())
out['fresh_CUR_paths_maxabs'] = max(pd_.values())
for ver, cost, rule, col in (('v3', 'x2', 'B2', 'v3_x2|CUR'), ('v2', 'strict', 'B2', 'v2_strict|CUR'), ('v3', 'strict', 'MASK', 'v3_MASK|CUR')):
    r = T.run(version=ver, cost=cost, rule=rule)
    out[f'fresh_{col}_maxabs'] = float((r.nav - nm[col]).abs().max())
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
(H / 'monitor' / 'm_panel_out.json').write_text(json.dumps(dict(out, my_holdings=mine), ensure_ascii=False, indent=1, default=str), encoding='utf-8')
