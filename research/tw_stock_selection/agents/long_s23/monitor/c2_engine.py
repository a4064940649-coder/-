#!/usr/bin/env python3
"""MON-10 C2 加做：用共用引擎 longtool（不 import 研究員的 longs23lib／run_long_s23），自己寫 selector（BRD3 在 selector 內逐列累積），
重跑凍結格主路徑與 20 條路徑、比對 nav 檔逐日；再自己做 V3（禁買最賺 5 筆聯集）20 條路徑。只讀，不寫被檢查的檔。python3 -I -B c2_engine.py"""
import sys, json, time
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent.parent; AG = H.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
THR = 0.04310124711113451
R = json.loads((H / 'results.json').read_text())
M = pd.read_csv(H / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
PN = pd.read_csv(H / 'nav_paths_v3.csv.gz', parse_dates=['date']).set_index('date')
mine0 = pd.read_csv(H / 'monitor' / 'brd_recalc.csv')
MY_TRIG0 = set(mine0.loc[mine0['trig'], 'month'])
t0 = time.time()
P, U = T.panel()

def make(stop=True, ban=None, log=None):
    hist = []
    def sel(c):
        fin = c.eligible; s = np.nan_to_num(c.score, nan=-np.inf)
        b = float((fin & (s >= 2)).sum() / max(fin.sum(), 1))
        hist.append(b); b3 = float(np.mean(hist[-3:]))
        trig = stop and b3 < THR
        if log is not None and trig:
            log.append(c.month)
        if trig:
            return []
        if ban:
            tg = [j for j in c.default_targets if not any(a <= c.t_exec <= e for a, e in ban.get(int(j), ()))]
            return tg if len(tg) != len(c.default_targets) else None
        return None
    return sel

def seg(nav, a, b):
    idx = nav.index; w = idx[(idx >= pd.Period(a, 'M').start_time) & (idx <= pd.Period(b, 'M').end_time)]
    pre = idx[idx < w[0]]; s = nav.loc[(pre[-1] if len(pre) else w[0]):w[-1]].to_numpy(float)
    return (s[-1] / s[0]) ** (245 / (len(s) - 1)) - 1

lg = []
rf = T.run(selector=make(log=lg))
print('主路徑凍結格：selector 內觸發月份＝我從原始營收重算的觸發月份？', set(lg) == MY_TRIG0, len(lg))
print('主路徑凍結格 nav（四捨五入到分）− nav_main 最大差:', float((rf.nav.round(2) - M['BRD_STOP_Q20|v3|strict|B2']).abs().max()), ' 交易筆數', len(rf.trades))
rb = T.run()
mx = 0.0
for s in (0, 1, 2, 3):
    for cap in (6e5, 8e5, 1e6, 1.5e6, 2e6):
        r = T.run(shift=s, capital=cap, selector=make())
        mx = max(mx, float((r.nav.round(2) - PN[f'FZ|{int(cap/1e4)}萬|+{s}']).abs().max())); del r
print('20 條路徑凍結格 nav − nav_paths 最大差:', mx, f'{time.time()-t0:.0f}s')
# V3
ban = {}; top = []
for nm, rr in (('BASE', rb), ('FZ', rf)):
    x = rr.trades_j
    x = x[(x['why'] != 'open_end') & (pd.to_datetime(x['ent_date']) >= pd.Timestamp('2019-01-01'))].sort_values('pnl', ascending=False).head(5)
    for y in x.itertuples():
        ban.setdefault(int(y.j), []).append((int(y.ent_t), int(y.exit_t))); top.append((nm, str(y.code)))
print('V3 前 5 筆:', top)
d = []
for s in (0, 1, 2, 3):
    for cap in (6e5, 8e5, 1e6, 1.5e6, 2e6):
        a = T.run(shift=s, capital=cap, selector=make(stop=False, ban=ban)).nav
        b = T.run(shift=s, capital=cap, selector=make(stop=True, ban=ban)).nav
        d.append((seg(b, '2019-01', '2026-10') - seg(a, '2019-01', '2026-10')) * 100)
d = np.array(d)
print(f'V3：驗證段年化差中位數 {np.median(d):.2f}pp（{int((d>0).sum())}/20 較好，{d.min():.2f}～{d.max():.2f}）；研究 {R["V3_block"]["valid_CAGR"]}')
print(f'{time.time()-t0:.0f}s')
