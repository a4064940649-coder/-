#!/usr/bin/env python3
"""MON-22 稽核 LONG-S10：B2 價格／營收／除權息抽查（面板 vs 原始檔、TWT49U 官方除權息表、減資表），
B4 主路徑持股期間的官方除權息與減資事件有沒有產生假出場。python3 -I -B m4_data.py。不 import 研究員程式。"""
import sys, glob, json
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent.parent
RAW = AG.parent / 'raw'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                            # noqa: E402

P, U = T.panel(); T._set_version('v3'); IDX = P.IDX
out = {}
# ---------------- B2 收盤價（與 MON-21 不同的代號日期，偏重本題出場相關股）
pp = [('2408', '2009-03-12'), ('1104', '2008-07-31'), ('2457', '2010-09-30'), ('2014', '2008-07-22'), ('3006', '2014-07-11'), ('2108', '2015-07-28'),
      ('2356', '2016-07-14'), ('6442', '2021-05-11'), ('7750', '2025-03-20'), ('9906', '2024-09-10'), ('2347', '2026-07-13'), ('3017', '2023-09-06')]
a = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'code', 'close'], dtype={'code': str})
a = a[a.code.isin([x[0] for x in pp])]; a['date'] = a['date'].astype(str)
bs = []
for y in sorted(set(d[:4] for _, d in pp if d >= '2015')):
    for f in glob.glob(str(RAW / f'tsd_extra/daily/{y}/*.parquet')):
        d = pd.read_parquet(f, columns=['date', 'code', 'close']); d = d[d.code.isin([x[0] for x in pp])]; d['date'] = d['date'].astype(str); bs.append(d)
b = pd.concat(bs)
px = []
for c, dt in pp:
    t = int(np.searchsorted(IDX.values, np.datetime64(dt))); assert str(IDX[t].date()) == dt, (c, dt)
    pc = float(P.C[t, P.ci[c]]); src = a if dt < '2015-07-01' else b
    x = src[(src.code == c) & (src.date.str[:10] == dt)]['close']; xc = float(x.iloc[0]) if len(x) else None
    if xc is None and dt < '2015-07-01':
        x = b[(b.code == c) & (b.date.str[:10] == dt)]['close']; xc = float(x.iloc[0]) if len(x) else None
    ok = (xc is not None and abs(pc - xc) < 1e-6) or (xc is None and not np.isfinite(pc))
    px.append((c, dt, pc, xc, ok)); print('PX', c, dt, pc, xc, 'OK' if ok else 'DIFF')
out['prices'] = px
# ---------------- B2 營收（面板用的 tw_revenue.csv 對原始首發營收）
REV = '/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv'
rv = pd.read_csv(REV, dtype={'code': str}); rv['m'] = rv['month'].str[:7]
picks = [('2408', '2009-01'), ('1104', '2008-06'), ('2457', '2010-08'), ('2014', '2008-05'), ('3006', '2014-05'), ('2108', '2015-05'), ('2356', '2016-05'),
         ('6442', '2021-03'), ('7750', '2025-01'), ('9906', '2024-07'), ('2347', '2026-05')]
rvo = []
for c, m in picks:
    x = rv[(rv.code == c) & (rv.m == m)]['revenue_k_twd']; x = float(x.iloc[0]) if len(x) else None
    f = (RAW / f'tsd_extra/revenue_raw/first/early/revenue/{m}_twse.csv.gz') if m < '2015' else (RAW / f'tsd_extra/revenue_raw/first/mops/revenue_hist/{m}_twse.csv.gz')
    try:
        y = pd.read_csv(f, dtype={'stock_id': str}); y = y[y.stock_id == c]['當月營收']; y = float(y.iloc[0]) if len(y) else None
    except FileNotFoundError:
        y = 'nofile'
    ok = x is not None and isinstance(y, float) and abs(x - y) <= 0.5
    rvo.append((c, m, x, y, ok)); print('REV', c, m, x, y, 'OK' if ok else 'DIFF')
out['revenue'] = rvo
# ---------------- 官方除權息表 / 減資表
ex = pd.concat([pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(str(RAW / 'twt49u/twse-exright/*/*.csv.gz')))])
ex = ex[ex.code.str.fullmatch(r'[1-9]\d{3}')]
red = pd.read_csv(RAW / 'twse_reduce/twse_reduce_events.csv', dtype={'code': str})
# 除權息日 R 是否 ＝ 收盤 ÷ 參考價 − 1（2014 起；抽本題相關 5 筆＋全表統計）
chk = []
for c, dt in (('2356', '2016-07-14'), ('2108', '2015-07-28'), ('9906', '2024-09-10'), ('2347', '2026-07-13'), ('3006', '2014-07-11')):
    r = ex[(ex.code == c) & (ex.date == dt)]
    t = int(np.searchsorted(IDX.values, np.datetime64(dt))); j = P.ci[c]
    if len(r):
        ref = float(r.ref_price.iloc[0]); chk.append((c, dt, float(r.value.iloc[0]), ref, float(P.C[t, j]), float(P.R[t, j]), float(P.C[t, j] / ref - 1)))
    else:
        chk.append((c, dt, None, None, float(P.C[t, j]), float(P.R[t, j]), None))
    print('EXR', chk[-1])
out['exright_checks'] = chk
# 全表：2014-01-16 起每個官方除權息格，R 與 C／ref−1 的差
cnt = 0; big = 0
for r in ex.itertuples():
    if r.code not in P.ci or r.date < '2014-01-16':
        continue
    t = int(np.searchsorted(IDX.values, np.datetime64(r.date)))
    if t >= P.T or str(IDX[t].date()) != r.date:
        continue
    j = P.ci[r.code]
    if not (np.isfinite(P.C[t, j]) and P.C[t, j] > 0 and float(r.ref_price) > 0):
        continue
    cnt += 1
    if abs(P.R[t, j] - (P.C[t, j] / float(r.ref_price) - 1)) > 1e-6:
        big += 1
out['exright_all'] = dict(n=cnt, R_ne_C_over_ref=big); print('除權息全表', out['exright_all'])

# ---------------- B4：主路徑持股期間遇到官方除權息／減資，當天有沒有被每日規則標記（自寫訊號，位移 0）
G = P.G
ma60 = pd.DataFrame(G).rolling(60, min_periods=60).mean().to_numpy()
with np.errstate(invalid='ignore'):
    F60 = G > ma60; R20 = np.full(G.shape, np.nan); R20[20:] = G[20:] / G[:-20] - 1
traded = np.isfinite(P.C) & (P.C > 0)
RT = T.surge_rt('B2'); S, av = RT['S'], RT['av']
sig = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan); XE = np.zeros((P.T, P.N), bool); info = []
for m in S.index:
    k = av[m]
    if k >= P.T or k < 61:
        continue
    s = S.loc[m].to_numpy()
    if int((U[k] & np.isfinite(s)).sum()) < 50:
        continue
    s = T.cslib.ins15_mask_row(P, m, k, s)
    fin = U[k] & np.isfinite(s); idx = np.flatnonzero(fin & F60[k]); lma = idx[np.argsort(-s[idx], kind='stable')]
    pool = lma[:10]; tgt = pool[R20[k, pool] > 0.10][:10]
    sig[k, tgt] = True; rank[k, tgt] = s[tgt]; XE[k, :] = True; XE[k, lma[:20]] = False
    info.append(dict(k=int(k), n_tgt=int(len(tgt))))
sr = np.zeros(P.T, bool); sr[[x['k'] for x in info]] = True
S0 = dict(sig=sig, rank=rank, info=info, RQ={}, sigrows=sr, SD=None, max_hold=None)
EV = {}
for (dt, c) in zip(ex.date, ex.code):
    if c in P.ci:
        EV.setdefault((dt, P.ci[c]), 'ex')
for (dt, c) in zip(red.date, red.code):
    if c in P.ci:
        EV[(dt, P.ci[c])] = 'red'
EVt = {}
for (dt, j), kind in EV.items():
    t = int(np.searchsorted(IDX.values, np.datetime64(dt)))
    if t < P.T and str(IDX[t].date()) == dt:
        EVt[(t, j)] = kind
res = {}
for eid, X, kw in (('DMA60', XE | (~F60 & traded), {}), ('TS15', XE, dict(trail=0.15, trail_daily=True)), ('TS25', XE, dict(trail=0.25, trail_daily=True)),
                   ('MANO_E0base', XE, {})):
    for sizing in ('W10', 'WN'):
        S2 = dict(S0); S2['X'] = X
        nav, lg, st = T.simulate_lt(P, S2, U, cost=dict(T.COSTS['strict']), capital=1e6, cap_pct=0.05, sat_w=0.7, sizing=sizing, lock=False, band=0.10, slots=10,
                                    ndiv=None, idle='e50', H=None, min_frac=0.5, block={}, **kw)
        why = 'trail' if eid.startswith('TS') else 'ma_daily'
        n = dict(ex=0, red=0, ex_mark_suspect=0, red_mark_suspect=0); ex_list = []
        for r in lg.itertuples():
            j, e, xt = int(r.j), int(r.ent_t), int(r.exit_t)
            for t in range(e + 1, xt):
                k = EVt.get((t, j))
                if k:
                    n[k] += 1
                    # 每日型出場的標記日≤出場前一天；若出場就在事件隔天且原因是每日型，列為待查
                    if r.why == why and xt == t + 1:
                        n[k + '_mark_suspect'] += 1; ex_list.append((str(P.COLS[j]), str(IDX[t].date()), k, float(G[t, j]), float(ma60[t, j]), float(P.R[t, j])))
        res[f'{eid}|{sizing}'] = dict(counts=n, suspects=ex_list)
        print('B4', eid, sizing, n, ex_list)
out['B4_official_events'] = res
json.dump(out, open(HERE / 'm4_out.json', 'w'), ensure_ascii=False, indent=1, default=str)
print('完成')
