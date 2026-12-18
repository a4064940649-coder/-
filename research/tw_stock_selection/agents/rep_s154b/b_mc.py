#!/usr/bin/env python3
"""REP-S154B B 節：蒙地卡羅（自寫；種子與 S154 不同）。只讀 S75 v3 逐日淨值。python3 -I -B b_mc.py → out_b.json
B1 有放回循環區塊抽樣（b＝21／63／126，各 10,000 次，種子 2154000＋b；策略與 0050 同一組起點）。
另做（複核者加的方法審查，不是 S154 的數字）：
  H  評估期改成 1／3／5／10 年（同一抽樣法，只截前 N×252 日）——回答「未來 N 年」的腰斬機率；
  TH 門檻敏感度（−40／−45／−50／−55／−60%）；
  ST 平穩自助法（區塊長度幾何分布，平均 63 日）當第二種方法；
  ERA 只抽 2019 起、只抽 2008～2018；
  HIST 歷史上所有起點的 N 年視窗內最大回撤（不抽樣）。"""
import json, math
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
V3 = HERE.parent / 's75_continuous_2008_2026/v3_2026-11-25_limit7'
nav = pd.read_csv(V3 / 'nav_2008_2026_v3.csv.gz', index_col=0, parse_dates=True)
NS = 10000

def paths_mdd(R, idx):
    """R：(T,k) 日報酬；idx：(n,L) 列索引。回傳各欄的最大回撤 (n,k) 與期末倍數 (n,k)。"""
    out = np.empty((idx.shape[0], R.shape[1])); fin = np.empty_like(out)
    for c in range(R.shape[1]):
        for a in range(0, idx.shape[0], 1000):
            g = np.cumprod(1 + R[:, c][idx[a:a + 1000]], axis=1)
            g1 = np.concatenate([np.ones((g.shape[0], 1)), g], axis=1)
            out[a:a + 1000, c] = (g1 / np.maximum.accumulate(g1, axis=1) - 1).min(axis=1); fin[a:a + 1000, c] = g[:, -1]
    return out, fin

def block_idx(rng, T, b, L, n):
    nb = math.ceil(L / b); st = rng.integers(0, T, size=(n, nb))
    return ((st[:, :, None] + np.arange(b)[None, None, :]) % T).reshape(n, nb * b)[:, :L]

def stationary_idx(rng, T, mean_b, L, n):
    new = rng.random((n, L)) < 1.0 / mean_b; new[:, 0] = True
    st = rng.integers(0, T, size=(n, L)); idx = np.empty((n, L), np.int64)
    cur = st[:, 0].copy()
    for t in range(L):
        cur = np.where(new[:, t], st[:, t], (cur + 1) % T); idx[:, t] = cur
    return idx

def summarize(dd, fin, years, hist):
    s, e = dd[:, 0], dd[:, 1]; cs = fin[:, 0] ** (1 / years) - 1; ce = fin[:, 1] ** (1 / years) - 1
    q = lambda x, p: float(np.percentile(x, p))
    return dict(mdd_shallow5=q(s, 95), mdd_median=q(s, 50), mdd_deep95=q(s, 5), mdd_deep99=q(s, 1), p_deeper_hist=float((s < hist).mean()),
                **{f'p_deeper_{k}': float((s < -k / 100).mean()) for k in (40, 45, 50, 55, 60)},
                e50_mdd_deep95=q(e, 5), e50_mdd_median=q(e, 50), e50_p_deeper_50=float((e < -0.5).mean()),
                cagr_5=q(cs, 5), cagr_50=q(cs, 50), cagr_95=q(cs, 95), p_lose_0050=float((cs < ce).mean()), p_cagr_neg=float((cs < 0).mean()))

def sample(name, s):
    r = s.pct_change().dropna().to_numpy(); T = len(r); years = (s.index[-1] - s.index[0]).days / 365.25
    hist = float((s['V_BRIDGE'] / s['V_BRIDGE'].cummax() - 1).min())
    out = dict(T=T, years=years, hist_mdd=hist, B1={}, H={}, ST={})
    for b in (21, 63, 126):
        rng = np.random.default_rng(2154000 + b + (hash(name) % 1 if False else 0) + {'main': 0, 'since2019': 10000, 'pre2019': 20000}[name])
        idx = block_idx(rng, T, b, T, NS); dd, fin = paths_mdd(r, idx)
        out['B1'][b] = summarize(dd, fin, years, hist)
        for N in (1, 3, 5, 10):                                   # 評估期 N 年：取同一批路徑的前 N×252 日
            L = N * 252
            if L <= T:
                d2, f2 = paths_mdd(r, idx[:, :L]); out['H'].setdefault(b, {})[N] = summarize(d2, f2, float(N), hist)
    rng = np.random.default_rng(2154999 + {'main': 0, 'since2019': 10000, 'pre2019': 20000}[name])
    idx = stationary_idx(rng, T, 63, T, NS); dd, fin = paths_mdd(r, idx); out['ST'] = summarize(dd, fin, years, hist)
    return out

lastday = lambda y: nav.index[nav.index.year == y][-1]
cols = ['V_BRIDGE', '0050']
res = dict(main=sample('main', nav[cols]), since2019=sample('since2019', nav.loc[lastday(2018):, cols]), pre2019=sample('pre2019', nav.loc[:lastday(2018), cols]))
# HIST：歷史上每個起點的 N 年視窗內最大回撤（不抽樣）
v = nav['V_BRIDGE'].to_numpy(); H = {}
for N in (1, 3, 5, 10):
    L = N * 252; m = []
    for a in range(0, len(v) - L, 5):
        w = v[a:a + L + 1]; m.append((w / np.maximum.accumulate(w) - 1).min())
    m = np.array(m); H[N] = dict(n=len(m), p_deeper_50=float((m < -0.5).mean()), p_deeper_40=float((m < -0.4).mean()), p_deeper_30=float((m < -0.3).mean()), worst=float(m.min()), median=float(np.median(m)))
res['HIST'] = H
(HERE / 'out_b.json').write_text(json.dumps(res, ensure_ascii=False, indent=1))
for k in ('main', 'since2019', 'pre2019'):
    x = res[k]; print('==', k, 'T', x['T'], 'hist', round(x['hist_mdd'] * 100, 2))
    for b in (21, 63, 126):
        y = x['B1'][str(b)] if str(b) in x['B1'] else x['B1'][b]
        print(' b', b, {kk: round(vv * 100, 1) for kk, vv in y.items()})
    print(' ST63', {kk: round(vv * 100, 1) for kk, vv in x['ST'].items()})
    for b in (21, 63, 126):
        print(' H b', b, {N: (round(y['p_deeper_50'] * 100, 1), round(y['p_deeper_40'] * 100, 1), round(y['mdd_deep95'] * 100, 1), round(y['mdd_median'] * 100, 1)) for N, y in x['H'].get(b, {}).items()}, '(P<-50, P<-40, deep95, median)')
print('HIST', {N: {k: round(v, 3) for k, v in y.items()} for N, y in H.items()})
