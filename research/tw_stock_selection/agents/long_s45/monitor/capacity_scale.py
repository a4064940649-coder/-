#!/usr/bin/env python3
"""MON-31：容量口徑檢查（疑點 6）。自己的管線（s10lib 原引擎、自建股池），1,000 萬、位移 0、無 5% 上限。
單筆占成交值 part＝股數×開盤÷進場日成交金額（同 PREREG）；另算「換算成固定 1,000 萬帳戶」的 part_norm＝part×1e7÷前一日收盤帳戶淨值（近似、線性縮放，忽略整股與名額差異）。
python3 -I -B capacity_scale.py → capacity_scale.json"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
from longtool import COSTS
from s75lib import s10lib, s4lib
P, U0 = T.panel(); T._set_version('v3'); RT = T.surge_rt('B2'); INNOV, _ = s4lib.innov_panel(P)
U_of = lambda adv, px: (P.V60 >= adv) & (P.C >= px) & P.has & P.not91[None, :] & (P.MK == 1) & ~INNOV
out = {}
for cid, adv, px in (('A1000_P10', 1e7, 10.0), ('A300_P5', 3e6, 5.0), ('A500_P10', 5e6, 10.0), ('A3000_P20', 3e7, 20.0)):
    U = U_of(adv, px)
    S2, _ = s10lib.variant_S(s10lib.make_signal_s10(P, U, RT, shift=0), 'E0')
    nav, lg, st = s10lib.simulate_s10(P, S2, U, cost=COSTS['strict'], capital=1e7, cap_pct=0.0, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10)
    e = lg['ent_t'].to_numpy().astype(int); j = lg['j'].to_numpy().astype(int); ed = pd.DatetimeIndex(P.IDX[e])
    part = lg['shares'].to_numpy() * P.O[e, j] / P.AMT[e, j]
    navs = nav.reindex(P.IDX).to_numpy(); acct = navs[e - 1]
    pn = part * 1e7 / acct
    m = {'full': np.ones(len(e), bool), 'train': ed < '2019-01-01', 'valid': ed >= '2019-01-01', 'from_2015_07': ed >= '2015-07-01'}
    out[cid] = {k: dict(n=int(v.sum()), gt5_raw=float((part[v] > .05).mean()), gt5_norm_1000w=float((pn[v] > .05).mean()),
                        acct_median_at_buy=float(np.median(acct[v]))) for k, v in m.items()}
(HERE / 'capacity_scale.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
for k, v in out.items():
    print(k, {s: (round(x['gt5_raw'] * 100, 1), round(x['gt5_norm_1000w'] * 100, 1), round(x['acct_median_at_buy'] / 1e4)) for s, x in v.items()})
