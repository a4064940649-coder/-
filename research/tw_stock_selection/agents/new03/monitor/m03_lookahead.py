#!/usr/bin/env python3
"""MON-38 m03：前視檢查。
 (a) 抽 NDX_K5 ≥15 個訊號（含 n_new_us_sessions＝0 與 ≥2 的訊號日）逐筆對台美對齊表：每個用到的美股收盤日都 < 該台股日；U_5、β／相關（迴圈逐窗手算）、R_5、gap、名次；進場日＝訊號日次一交易日。
 (b) 擾動測試：t* 之後的台股報酬、美股報酬全部換亂數，t* 以前的 β、百分位、訊號逐位不變。
 (c) 故意前視對照（只描述）：把 u[t] 換成 u[t+1]（台股 t 日 13:30 時尚未發生的美股 t 日收盤），看績效差多少，證明對齊有實質影響。
不 import uslib／run.py。python3 -I -B m03_lookahead.py"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import mlib38 as M

H = Path(__file__).resolve().parent
P = M.load_price(); E50 = M.load_0050(P)
IDX = P['IDX']; T, N = P['C'].shape
z = np.load(H / 'm02_cache.npz')
S, KK, b, cp, c, U, u = z['S_NDX5'], z['K_NDX5'], z['b_NDX'], z['cp_NDX'], z['c_NDX'], z['U'], z['u_NDX']
al = pd.read_csv(M.RAW / 'ext_usmkt/tables/tw_us_alignment.csv.gz', dtype=str).set_index('tw_date'); al.index = pd.to_datetime(al.index); al = al.reindex(IDX)
px = M.us_closes('NDX'); usd = px.index
tr = pd.read_csv(H / 'm02_trades_NDX_K5.csv.gz', parse_dates=['ent_date'])
rng = np.random.default_rng(38)
pick = tr.sample(15, random_state=38)
nn = al['n_new_us_sessions'].astype(float).values
extra = []
for cond in (nn == 0, nn >= 2):
    ts = [t for t in np.flatnonzero(cond) if S[t].any() and t > 300]
    t = ts[len(ts) // 2]; j = np.flatnonzero(S[t])[0]
    extra.append(dict(st=t, j=j, code=P['COLS'][j], et=t + 1))
rows = []
G = P['G']; R = P['R']; Mk = P['traded'] & (P['MK'] > 0)
samples = [dict(st=int(r.st), j=int(r.j), code=str(r.code), et=int(r.et)) for r in pick.itertuples()] + extra
for s in samples:
    t, j = s['st'], s['j']
    d = IDX[t]
    # 美股：K=5 個台股日的對齊
    ok_dates = True; uu = []
    for k in range(t - 4, t + 1):
        dc = pd.Timestamp(al['us_close_date'].iloc[k]); dp = pd.Timestamp(al['us_prev_close_date_for_return'].iloc[k])
        ok_dates &= dc < IDX[k]
        nxt = usd[usd > dc]
        ok_dates &= (len(nxt) == 0) or (nxt[0] >= IDX[k])          # 被略過的下一個美股收盤日不早於台股日（沒有漏用已知資料、也沒用未知資料）
        uu.append(0.0 if nn[k] == 0 else px[dc] / px[dp] - 1)
    U5 = float(np.prod(1 + np.array(uu)) - 1)
    # β／相關：迴圈逐窗
    w = np.arange(t - 239, t + 1); m = Mk[w, j]
    x = u[w][m]; y = R[w, j][m]
    bb = np.polyfit(x, y, 1)[0]; cc = np.corrcoef(x, y)[0, 1]
    R5 = G[t, j] / G[t - 5, j] - 1
    gap = bb * U5 - R5
    mU = U[t] & np.isfinite(c[t]); pr = (pd.Series(c[t, mU]).rank().values / mU.sum())[np.flatnonzero(mU) == j]
    cand = np.flatnonzero(U[t] & (b[t] > 0) & (cp[t] >= 0.7) & ((b[t] * U5 - (G[t] / G[t - 5] - 1)) > 0))
    gg = b[t, cand] * U5 - (G[t, cand] / G[t - 5, cand] - 1)
    rank = int((gg > gap + 1e-15).sum()) + 1
    rows.append(dict(sig_date=str(d.date()), code=s['code'], us_close_date=al['us_close_date'].iloc[t], us_close_taipei=al['us_close_taipei_time'].iloc[t],
                     n_new=int(nn[t]), us_dates_ok=bool(ok_dates), window_first=str(IDX[t - 239].date()), window_last=str(IDX[t].date()), n_obs=int(m.sum()),
                     beta_loop=round(float(bb), 6), beta_engine=round(float(b[t, j]), 6), corr_loop=round(float(cc), 6), corr_engine=round(float(c[t, j]), 6),
                     corr_pct=round(float(pr[0]), 4) if len(pr) else None, U5=round(U5, 6), R5=round(float(R5), 6), gap=round(float(gap), 6),
                     gap_engine=round(float(KK[t, j]), 6), rank_of_gap=rank, n_cond=len(cand), entry_date=str(IDX[s['et']].date()), entry_is_next_day=bool(s['et'] == t + 1)))
df = pd.DataFrame(rows)
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)
print(df.to_string(index=False))
df.to_csv(H / 'm03_signal_sample.csv', index=False)
chk = dict(n=len(df), us_dates_ok=int(df['us_dates_ok'].sum()), beta_maxdiff=float((df['beta_loop'] - df['beta_engine']).abs().max()),
           corr_maxdiff=float((df['corr_loop'] - df['corr_engine']).abs().max()), gap_maxdiff=float((df['gap'] - df['gap_engine']).abs().max()),
           pct_ge_070=int((df['corr_pct'] >= 0.7).sum()), rank_le_40=int((df['rank_of_gap'] <= 40).sum()), entry_next=int(df['entry_is_next_day'].sum()))
print('彙總', chk)
# (b) 擾動測試
out = dict(sample=chk, perturb={})
for tstar in ('2012-06-29', '2019-04-30'):
    ts = int(np.searchsorted(IDX.values, np.datetime64(tstar), 'right')) - 1
    P2 = dict(P); R2 = P['R'].copy(); R2[ts + 1:] = rng.normal(0, 0.03, R2[ts + 1:].shape); P2['R'] = R2; P2['G'] = np.cumprod(1 + R2, 0)
    u2 = u.copy(); u2[ts + 1:] = rng.normal(0, 0.02, len(u2) - ts - 1)
    b2, c2, _ = M.link(P2, u2); cp2, _ = M.pctrank(c2, U)
    S2, K2, *_ = M.signals(P2, U, b2, cp2, u2, 5)
    eq = lambda A, B: bool(np.array_equal(np.nan_to_num(A[:ts + 1], nan=-9), np.nan_to_num(B[:ts + 1], nan=-9)))
    out['perturb'][tstar] = dict(beta_same=eq(b, b2), pct_same=eq(cp, cp2), sig_same=eq(S, S2), after_changed=bool(not np.array_equal(S[ts + 1:], S2[ts + 1:])))
    print('擾動', tstar, out['perturb'][tstar])
# (c) 故意前視對照
uf = np.r_[u[1:], 0.0]
bf, cf, _ = M.link(P, uf); cpf, _ = M.pctrank(cf, U)
Sf, Kf, *_ = M.signals(P, U, bf, cpf, uf, 5)
navf, trf, _ = M.run(P, E50, Sf, Kf)
out['lookahead_variant'] = {w: M.stats(navf, *getattr(M, w)) for w in ('TRAIN', 'VALID', 'FULL')}
print('故意前視（u[t+1]）NDX_K5：', {w: (round(v['CAGR'] * 100, 2), round(v['sharpe'], 3)) for w, v in out['lookahead_variant'].items()})
(H / 'm03_out.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float))
