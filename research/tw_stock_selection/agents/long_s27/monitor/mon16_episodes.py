#!/usr/bin/env python3
"""MON-16：七段空頭各段「段內前高」所在的完整水下期（不截段尾）：真谷底、深度、回復。python3 -I -B mon16_episodes.py"""
import json
from pathlib import Path
import pandas as pd
H = Path(__file__).resolve().parent; AG = H.parent.parent
b = pd.read_csv(AG / 'long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'),
         '2020H1': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024': ('2024-07-01', '2025-04-30')}
out = {}
for col in ['navC', 'e50C']:
    s = b[col].astype(float); pos = {d: i for i, d in enumerate(s.index)}; out[col] = {}
    for k, (a, e) in BEARS.items():
        w = s.loc[a:e]; tr = (w / w.cummax() - 1).idxmin(); pk = w.loc[:tr].idxmax(); pv = s[pk]
        aft = s.loc[pk:]; rec = aft[aft >= pv].index; rec = [d for d in rec if d > tr][0]
        ep = s.loc[pk:rec]; ttr = ep.idxmin()
        out[col][k] = dict(peak=str(pk.date()), win_trough=str(tr.date()), win_mdd=round((w[tr] / pv - 1) * 100, 1), true_trough=str(ttr.date()),
                           true_mdd=round((s[ttr] / pv - 1) * 100, 1), rec=str(rec.date()), t2r_win=pos[rec] - pos[tr], t2r_true=pos[rec] - pos[ttr], p2r=pos[rec] - pos[pk])
        print(col, k, out[col][k])
(H / 'mon16_episodes.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
