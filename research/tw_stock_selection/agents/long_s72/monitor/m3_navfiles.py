# MON-21：只讀研究員的 nav 檔（不跑引擎）自算 P1／P2／P6 全部 300 次的分段統計並與 results.json 比對；B4 單日極端報酬。python3 -I -B m3_navfiles.py
import json, numpy as np, pandas as pd
H = '/home/user/-/research/tw_stock_selection/agents/long_s72/'
R = json.load(open(H + 'results.json'))
F1 = pd.read_csv(H + 'nav_p1_v3.csv.gz', index_col=0, parse_dates=True)
F26 = pd.read_csv(H + 'nav_p2p6_v3.csv.gz', index_col=0, parse_dates=True)
FM = pd.read_csv(H + 'nav_main.csv.gz', index_col=0, parse_dates=True)
W = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'full': ('2008-01', '2026-10'), 'A_0801_1506': ('2008-01', '2015-06'), 'B_1507_1812': ('2015-07', '2018-12'), 'd05_1003_1812': ('2010-03', '2018-12')}
def cg(df, a, z):
    idx = df.index; st = pd.Period(a, 'M').start_time; en = pd.Period(z, 'M').end_time
    w = idx[(idx >= st) & (idx <= en)]; pre = idx[idx < st]; d0 = pre[-1] if len(pre) else w[0]
    g = df.loc[w[-1]] / df.loc[d0]; n = idx.get_loc(w[-1]) - idx.get_loc(d0)
    return g ** (245 / n) - 1, g ** (365.25 / (w[-1] - d0).days) - 1
cur = FM['CUR_v3s']
mx = 0
for kind, df, cols in (('P1', F1, [f'P1_{i}' for i in range(300)]), ('P2', F26, [f'P2_{i}' for i in range(300)]), ('P6', F26, [f'P6_{i}' for i in range(300)])):
    for w, (a, z) in W.items():
        c, cc = cg(df[cols], a, z); k, kc = cg(cur, a, z)
        for arr, cv, kk, name in ((c, 'CAGR', k, '245'), (cc, 'CAGR_cal', kc, 'cal')):
            a_ = arr.to_numpy(); n_ge = int((a_ >= kk).sum()); p = (1 + n_ge) / 301; dif = (kk - np.median(a_)) * 100
            v = '明確' if p < 0.05 and dif >= 5 else ('小' if p < 0.05 else '看不出')
            rr = R['placebo'][f'{kind}_v3s']['windows'][w][cv]
            mx = max(mx, abs(np.median(a_) - rr['median']) * 100, abs(p - rr['p_one_sided']))
            print(kind, w, name, 'cur', round(kk * 100, 2), 'med', round(np.median(a_) * 100, 2), 'diff', round(dif, 2), 'k', n_ge, 'p', round(p, 4), v,
                  '| results med', round(rr['median'] * 100, 2), 'p', round(rr['p_one_sided'], 4))
print('max |diff| vs results (pp or p):', mx)
# B4：所有 P1/P2/P6 與現行淨值的單日報酬極端值，對 0050 同日
e = FM['e0050'].pct_change()
allr = pd.concat([F1.pct_change(), F26.pct_change(), FM.drop(columns=['e0050']).pct_change()], axis=1).iloc[1:]
hi = allr.max(axis=1); lo = allr.min(axis=1)
print('B4 max daily', round(hi.max() * 100, 2), hi.idxmax().date(), ' min', round(lo.min() * 100, 2), lo.idxmin().date())
print('days any series > +10%:', [(str(d.date()), round(v * 100, 2), round(e.loc[d] * 100, 2)) for d, v in hi[hi > 0.10].items()][:20])
print('days any series < -10%:', [(str(d.date()), round(v * 100, 2), round(e.loc[d] * 100, 2)) for d, v in lo[lo < -0.10].items()][:20])
print('min nav any series', float(pd.concat([F1, F26], axis=1).min().min()))
