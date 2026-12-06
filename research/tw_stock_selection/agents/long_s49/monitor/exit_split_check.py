#!/usr/bin/env python3
"""MON-36：確認「只改進場、E0 出場仍用 60 日均線（L_MA60 前 20 名）」——反證測試。python3 -I -B exit_split_check.py → exit_split_check.json（log 追加）
對 MA20、MA120、MA240、NONE 主路徑各跑兩種自寫訊號：(a) 只改進場（X 由 F_MA60 排名前 20 名產生，＝PREREG）；(b) 聯動版（X 改由 F_MA_n 排名前 20 名產生）。
兩者都用 s10lib.simulate_s10 原檔，與 navs_family 的同格主路徑比：(a) 應到分相同、(b) 應不同 → 證明研究員的淨值確實是「只改進場」。"""
import sys, json, time
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; S49 = HERE.parent; AG = S49.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
from longtool import COSTS
from s75lib import s10lib, cslib
P, U = T.panel(); T._set_version('v3'); RT = T.surge_rt('B2')
fam = pd.read_csv(S49 / 'navs_family.csv.gz', index_col=0, parse_dates=True)
def sig(FE, linked):
    S, av = RT['S'], RT['av']
    sg = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan); X = np.zeros((P.T, P.N), bool); info = []
    for m in S.index:
        k0 = av[m]
        if k0 >= P.T or k0 < 61:
            continue
        s = S.loc[m].to_numpy()
        if int((U[k0] & np.isfinite(s)).sum()) < 50:
            continue
        k = k0; s = cslib.ins15_mask_row(P, m, k, s); fin = U[k] & np.isfinite(s)
        okx = fin & (FE[k] if linked else P.F_MA60[k]); ox = np.flatnonzero(okx)[np.argsort(-s[okx], kind='stable')]
        oke = fin & FE[k]; oe = np.flatnonzero(oke)[np.argsort(-s[oke], kind='stable')]
        pool = oe[:10]; tgt = pool[P.RET20[k][pool] > 0.10][:10]
        sg[k, tgt] = True; rank[k, tgt] = s[tgt]; X[k, :] = True; X[k, ox[:20]] = False
        info.append(dict(month=str(m), k=int(k), sig_date=str(P.IDX[k].date()), n_ma=int(okx.sum()), n_tgt=int(len(tgt)), targets=[str(P.COLS[j]) for j in tgt]))
    sr = np.zeros(P.T, bool); sr[[x['k'] for x in info]] = True
    return dict(sig=sg, rank=rank, X=X, SD=None, max_hold=None, info=info, RQ={}, sigrows=sr)
o = {}
for n in (20, 120, 240, 'NONE'):
    if n == 'NONE':
        FE = np.ones((P.T, P.N), bool); k = 'NONE'
    else:
        m = pd.DataFrame(P.G).rolling(n, min_periods=n).mean().to_numpy()
        with np.errstate(invalid='ignore'):
            FE = P.G > m
        k = f'MA{n}'
    col = fam[f'{k}|100萬|+0']; o[k] = {}
    for linked in (False, True):
        nav, lg, _ = s10lib.simulate_s10(P, sig(FE, linked), U, cost=COSTS['strict'], capital=1e6, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10)
        s = nav.loc['2018-12-28':]; v = float((s.iloc[-1] / s.iloc[0]) ** (245 / (len(s) - 1)) - 1)
        o[k]['linked' if linked else 'entry_only'] = dict(n_diff_cents=int((nav.round(2).to_numpy() != col.to_numpy()).sum()), final=float(nav.iloc[-1]),
                                                          final_navs_family=float(col.iloc[-1]), n_trades=int(len(lg)), valid_cagr_approx=v)
o['finished'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
(HERE / 'exit_split_check.json').write_text(json.dumps(o, ensure_ascii=False, indent=1))
with open(HERE / 'exit_split_check.log', 'a', encoding='utf-8') as f:
    f.write(json.dumps(o, ensure_ascii=False) + '\n')
print(json.dumps(o, ensure_ascii=False, indent=0))
