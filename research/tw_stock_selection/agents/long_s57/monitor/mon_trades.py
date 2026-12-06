#!/usr/bin/env python3
"""MON-11：只 import 引擎 longtool（不 import longs57lib/run_long_s57），自己寫 D_MA2 觸發，重跑主跑一次：
(1) 淨值與研究員 nav_main 的 v3_strict|D_MA2 比；(2) 月中賣出筆數；(3) 前視檢查（截斷資料重算觸發）；
(4) 抽 3 筆月中賣出＋跌停順延那筆，用原始日K核對。python3 -I -B mon_trades.py → mon_trades.json"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent; D = H.parent; AG = D.parent; ROOT = AG.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T  # 引擎
P, U = T.panel()
G = np.asarray(P.G, float)
# 自己的 60 日均線：60 格全有值才有均線（cumsum 寫法，與 pandas 無關）
fin = np.isfinite(G); Gz = np.where(fin, G, 0.0)
cs = np.vstack([np.zeros((1, G.shape[1])), np.cumsum(Gz, 0)]); cn = np.vstack([np.zeros((1, G.shape[1])), np.cumsum(fin, 0)])
N = 60; ma = np.full(G.shape, np.nan)
ma[N - 1:] = (cs[N:] - cs[:-N]) / N
cnt = np.full(G.shape, 0.0); cnt[N - 1:] = cn[N:] - cn[:-N]
ma[cnt < N] = np.nan
with np.errstate(invalid='ignore'):
    M1 = fin & np.isfinite(ma) & (G <= ma * (1 + 1e-12))
M2 = M1.copy(); M2[0] = False; M2[1:] &= M1[:-1]
out = {}
# 前視：任取 300 個 (t,j) 觸發點，只用 G[:t+1] 重算
rng = np.random.default_rng(1111)
tt, jj = np.nonzero(M2[P.t0:]); pick = rng.choice(len(tt), 300, replace=False); bad = 0
for i in pick:
    t = tt[i] + P.t0; j = jj[i]; g = G[:t + 1, j]
    def m1(k):
        w = g[k - N + 1:k + 1]
        return bool(np.isfinite(g[k]) and np.isfinite(w).all() and g[k] <= w.mean() * (1 + 1e-12))
    bad += int(not (m1(t) and m1(t - 1)))
out['lookahead_truncated_recalc_mismatch'] = f'{bad}/300'
def ex(c):
    return (not c.is_sig) and bool(M2[c.t, c.j]) and 'ma_daily'
r = T.run(version='v3', cost='strict', rule='B2', shift=0, capital=1e6, exit=ex)
nav = r.nav
nm = pd.read_csv(D / 'nav_main.csv.gz', index_col=0, parse_dates=True, usecols=['date', 'v3_strict|D_MA2', 'v3_strict|CUR'])
x = nm['v3_strict|D_MA2']; j_ = x.index.intersection(nav.index)
out['nav_vs_researcher'] = dict(n=len(j_), max_abs=float((nav.loc[j_].round(2) - x.loc[j_]).abs().max()), last_mine=float(nav.iloc[-1]), last_res=float(x.iloc[-1]))
lg = r.trades_j
mid = lg[lg['why'] == 'ma_daily'].copy()
out['n_mid'] = int(len(mid)); out['sell_defer_limdn'] = r.stats.get('sell_defer_limdn'); out['sell_defer_noopen'] = r.stats.get('sell_defer_noopen')
out['trade_cols'] = list(lg.columns)
# 每筆月中賣出：標記日＝賣出日前一個 M2 成立的非訊號日；檢查賣出日 ≠ 換股執行日之外的買進
IDX = P.IDX; sig = r.daily['sig_day'].reindex(IDX, fill_value=False).to_numpy()
raw = pd.read_csv(ROOT / 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, usecols=['date', 'code', 'open', 'close'])
raw = raw.set_index(['date', 'code'])
def raw_px(d, code):
    d = str(pd.Timestamp(d).date())
    if d < '2015-07-01':
        try:
            v = raw.loc[(d, code)]; return dict(src='raw/pre2015', open=float(v['open']), close=float(v['close']))
        except KeyError:
            pass
    f = ROOT / 'raw/tsd_extra/daily' / d[:4] / f'{d[:7]}.parquet'
    if f.exists():
        z = pd.read_parquet(f)
        cc = [c for c in z.columns if c.lower() in ('code', 'stock_id', 'symbol', '證券代號')][0]
        dc = [c for c in z.columns if c.lower() in ('date', '日期')][0]
        z = z[(z[cc].astype(str) == code) & (pd.to_datetime(z[dc]) == pd.Timestamp(d))]
        if len(z):
            oc = [c for c in z.columns if c.lower() == 'open'][0]; clc = [c for c in z.columns if c.lower() == 'close'][0]
            return dict(src=str(f.relative_to(ROOT)), open=float(z[oc].iloc[0]), close=float(z[clc].iloc[0]))
    return None
samp = []
mid['exit_t'] = mid['exit_t'].astype(int)
cand = [mid[mid['exit_t'] < np.searchsorted(IDX.values, np.datetime64('2011-01-01'))].iloc[3],
        mid[(IDX[mid['exit_t']] >= '2012-01-01') & (IDX[mid['exit_t']] < '2015-01-01')].iloc[2],
        mid[IDX[mid['exit_t']] >= '2024-07-01'].iloc[1]]
for row in cand:
    j = int(row['j']); te = int(row['exit_t']); code = str(P.COLS[j])
    tf = te - 1
    while not (M2[tf, j] and not sig[tf]):
        tf -= 1
    o_eng = float(P.O[te, j]) if hasattr(P, 'O') else None
    samp.append(dict(code=code, flag_date=str(IDX[tf].date()), exit_date=str(IDX[te].date()), days_flag_to_exit=int(te - tf),
                     G_flag=float(G[tf, j]), MA60_flag=float(ma[tf, j]), G_prev=float(G[tf - 1, j]), MA60_prev=float(ma[tf - 1, j]),
                     flag_is_sig=bool(sig[tf]), exit_is_sig=bool(sig[te]), engine_open_exit=o_eng,
                     limdn_exit=float(P.LIMDN[te, j]) if hasattr(P, 'LIMDN') else None,
                     raw_exit=raw_px(IDX[te], code), raw_flag=raw_px(IDX[tf], code),
                     entry_date=str(IDX[int(row['ent_t'])].date())))
out['samples'] = samp
# 跌停／無開盤順延：最早標記日＝進場後第一個「非訊號日且 M2 成立」的日子（引擎 E0 在訊號列先判斷，故只看非訊號日）
gaps = []
for _, row in mid.iterrows():
    j = int(row['j']); te = int(row['exit_t']); tent = int(row['ent_t'])
    ks = [k for k in range(tent, te) if M2[k, j] and not sig[k]]
    tf = ks[0] if ks else None
    if tf is not None and te - tf > 1:
        gaps.append(dict(code=str(P.COLS[j]), first_flag=str(IDX[tf].date()), exit=str(IDX[te].date()),
                         days=[str(IDX[k].date()) for k in range(tf + 1, te + 1)],
                         opens=[float(P.O[k, j]) for k in range(tf + 1, te + 1)], limdn=[float(P.LIMDN[k, j]) for k in range(tf + 1, te + 1)],
                         raw=[raw_px(IDX[k], str(P.COLS[j])) for k in range(tf + 1, te + 1)]))
out['deferred'] = gaps
exd = r.daily['exec_day'].reindex(IDX, fill_value=False).to_numpy()
out['buys_not_on_exec_day'] = int((~exd[lg['ent_t'].astype(int).to_numpy()]).sum()); out['n_trades'] = int(len(lg))
(H / 'mon_trades.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps(out, ensure_ascii=False, indent=1, default=str)[:6000])
