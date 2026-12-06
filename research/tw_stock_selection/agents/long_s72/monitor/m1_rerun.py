# MON-21：LONG-S72 獨立重跑（不 import 研究員程式 run_long_s72.py；只 import 引擎 longtool）。python3 -I -B m1_rerun.py
# 自寫：P1/P2/P6/P3~P5 排序分數與 selector、分段年化（245 日／日曆天）、MDD、七段段內跌幅、逐年。
# 重跑：P1 300 次 v3 嚴（主路徑）＋三敏感度各 300 次＋次序 0~29 的 20 條；P2、P6 各前 25 次；P3~P5、P4 各 20 條；現行四口徑＋20 條。
# 每次 v3 嚴主路徑逐日淨值與研究員 nav 檔（到分）比對。輸出 m1_out.json（每次每期統計）、m1_log.txt。
import sys, json, time, gc, resource
import numpy as np, pandas as pd
AG = '/home/user/-/research/tw_stock_selection/agents/'
H = AG + 'long_s72/'
sys.path.insert(0, AG + 'long_tool')
import longtool as T
from longtool import K
t0 = time.time(); rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
T.COSTS['strict_x125'] = dict(cmult=1.25, xslip=0.003, oddx=0.0); T.COST_KEYS['x125'] = 'strict_x125'
VAR = {'v3s': ('v3', 'strict'), 'v3x125': ('v3', 'x125'), 'v3x2': ('v3', 'x2'), 'v2s': ('v2', 'strict')}
P, U = T.panel(); RT = T.surge_rt('B2')
MONTHS = [str(m) for m in RT['S'].index]; MPOS = {m: i for i, m in enumerate(MONTHS)}; NM, N = len(MONTHS), P.N
G = P.G
# 營收年增率：自己從營收檔算（不用 s71lib.rev_table）
REV = '/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv'
rv = pd.read_csv(REV, dtype={'code': str}); rv['o'] = (rv['market'] != 'sii').astype(int)   # 同一月同代號：上市優先，否則用其他市場（轉上市前的上櫃營收）
rv = rv.sort_values(['month', 'code', 'o']).drop_duplicates(['month', 'code'], keep='first')
rv['m'] = pd.PeriodIndex(rv['month'].str[:7], freq='M')
R = rv.pivot_table(index='m', columns='code', values='revenue_k_twd', aggfunc='last').reindex(columns=[str(c) for c in P.COLS])
R = R.where(R > 0)
R = R.reindex(pd.period_range(R.index.min(), R.index.max(), freq='M'))
with np.errstate(divide='ignore', invalid='ignore'):
    Y = R / R.shift(12) - 1
Y = Y.replace([np.inf, -np.inf], np.nan); Y[Y.index.year == 2013] = np.nan
YOY = Y.reindex(RT['S'].index).to_numpy()
print('load', round(time.time() - t0), 's', rss(), 'MB NM', NM, 'N', N, flush=True)

def scores(kind, i):
    if kind in ('P1', 'P6'):
        return np.random.default_rng([72, 1 if kind == 'P1' else 6, i]).random((NM, N))
    rng = np.random.default_rng([72, 2, i]); ph = rng.integers(0, 3, N); Q = rng.random((NM, N))
    for mi in range(1, NM):
        kp = (mi + ph) % 3 != 0; Q[mi, kp] = Q[mi - 1, kp]
    return Q

CHK = dict(elig_bad=0, rows=0)
def mksel(kind, i=0):
    Q = scores(kind, i) if kind in ('P1', 'P2', 'P6') else None
    def sel(c):
        k = c.k; s = c.score
        el = U[k] & np.isfinite(s)
        CHK['rows'] += 1; CHK['elig_bad'] += int(not np.array_equal(el, c.eligible))
        if Q is not None: q = Q[MPOS[c.month]]
        elif kind == 'CUR': q = s
        elif kind == 'P3_RET20': q = P.RET20[k]
        elif kind == 'P3_RET60':
            with np.errstate(divide='ignore', invalid='ignore'): q = G[k] / G[k - 60] - 1
        elif kind == 'P3_MOM12_1':
            with np.errstate(divide='ignore', invalid='ignore'): q = G[k - 21] / G[k - 252] - 1
        elif kind == 'P4_REVERSE': q = -s
        elif kind == 'P5_YOY': q = YOY[MPOS[c.month]]
        q = np.where(np.isfinite(q), q, np.nan)
        ok = el & np.isfinite(q) & P.F_MA60[k]
        cand = np.flatnonzero(ok)
        o = cand[np.argsort(-q[cand], kind='stable')]
        r = P.RET20[k]
        if kind == 'P6':
            n = len(c.default_targets); tg = [int(j) for j in o[r[o] > 0.10][:n]]
            kp = list(dict.fromkeys([int(j) for j in o[:20]] + tg))
        else:
            top = o[:10]; tg = [int(j) for j in top[r[top] > 0.10]]; kp = [int(j) for j in o[:20]]
        return dict(targets=tg, keep=kp)
    return sel

WINS = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'full': ('2008-01', '2026-10'),
        'A_0801_1506': ('2008-01', '2015-06'), 'B_1507_1812': ('2015-07', '2018-12'), 'd05_1003_1812': ('2010-03', '2018-12'),
        'o16_18': ('2016-01', '2018-12'), 'o19_23': ('2019-01', '2023-12'), 'o24_26': ('2024-01', '2026-10'), 'orig_1507_2610': ('2015-07', '2026-10')}
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'),
         '2020H1': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-25': ('2024-07-01', '2025-04-30')}
def stats(nav):
    nav = pd.Series(np.asarray(nav, float), index=IDX); o = {}
    for w, (a, b) in WINS.items():
        st = pd.Period(a, 'M').start_time; en = pd.Period(b, 'M').end_time
        inw = nav[(nav.index >= st) & (nav.index <= en)]
        pre = nav[nav.index < st]
        s = pd.concat([pre.iloc[-1:], inw]) if len(pre) else inw
        n = len(s) - 1; g = s.iloc[-1] / s.iloc[0]
        o[w] = dict(c=g ** (245 / n) - 1, cal=g ** (365.25 / (s.index[-1] - s.index[0]).days) - 1, mdd=float((s / s.cummax() - 1).min()))
    o['bear'] = {}
    for b, (x, y) in BEARS.items():
        s = nav.loc[x:y]; o['bear'][b] = dict(mdd=float((s / s.cummax() - 1).min()), ret=float(s.iloc[-1] / s.iloc[0] - 1))
    ye = nav.groupby(nav.index.year).last(); prev = nav.iloc[0]; yy = {}
    for y_, v in ye.items(): yy[str(y_)] = float(v / prev - 1); prev = v
    o['yr'] = yy
    return o

base = T.run(); IDX = base.nav.index; del base
F1 = pd.read_csv(H + 'nav_p1_v3.csv.gz', index_col=0, parse_dates=True)
F26 = pd.read_csv(H + 'nav_p2p6_v3.csv.gz', index_col=0, parse_dates=True)
FM = pd.read_csv(H + 'nav_main.csv.gz', index_col=0, parse_dates=True)
assert F1.index.equals(IDX) and F26.index.equals(IDX) and FM.index.equals(IDX)
OUT = dict(cur={}, P1={v: [] for v in VAR}, P1_20={}, P2=[], P6=[], det={}, cur20={}, navcmp=[])
cmpmax = [0.0]
def cmp(tag, nav, col):
    d = float(np.abs(np.round(nav, 2) - col.to_numpy()).max()); cmpmax[0] = max(cmpmax[0], d); OUT['navcmp'].append([tag, d])
    return d
PK = lambda cap, s: f'{int(cap/1e4)}萬|+{s}'
nr = [0]
def go(kind, i=0, var='v3s', shift=0, cap=1e6):
    v, c = VAR[var]; r = T.run(version=v, cost=c, shift=shift, capital=cap, selector=mksel(kind, i)); nr[0] += 1
    assert not r.hook_warning_counts
    nav = r.nav.to_numpy(); ntg = [len(x['targets'].split()) for x in r.signals]
    tr = r.trades; cl = tr[tr['why'] != 'open_end']
    extra = dict(n_tgt=float(np.mean(ntg)), n_closed=int(len(cl)), hold=float(cl['hold_days'].mean()) if len(cl) else float('nan'),
                 idle=float(r.stats.get('avg_idle_frac', np.nan)), npos=float(r.stats.get('avg_npos', np.nan)), final=float(nav[-1]))
    del r
    return nav, extra
# 現行四口徑（主路徑）＋ 對 nav_main
for var in VAR:
    nav, ex = go('CUR', 0, var); OUT['cur'][var] = dict(stats(nav), **ex); cmp('CUR_' + var, nav, FM['CUR_' + var])
print('cur done', round(time.time() - t0), flush=True)
# 現行 20 條
for s in K.SHIFTS:
    for cap in K.CAPS:
        nav, ex = go('CUR', 0, 'v3s', s, cap); OUT['cur20'][PK(cap, s)] = dict(stats(nav), final=ex['final'])
# P1 300 次 × 4 口徑
for var in VAR:
    for i in range(300):
        nav, ex = go('P1', i, var); OUT['P1'][var].append(dict(stats(nav), **ex))
        if var == 'v3s': cmp(f'P1_{i}', nav, F1[f'P1_{i}'])
        if i % 50 == 0: print(var, i, round(time.time() - t0), 's', rss(), 'MB', 'cmpmax', cmpmax[0], flush=True)
# P1 次序 0~29 的 20 條
for i in range(30):
    OUT['P1_20'][i] = {}
    for s in K.SHIFTS:
        for cap in K.CAPS:
            key = PK(cap, s)
            if key == PK(1e6, 0): OUT['P1_20'][i][key] = {w: OUT['P1']['v3s'][i][w] for w in WINS}; continue
            nav, ex = go('P1', i, 'v3s', s, cap); st = stats(nav); OUT['P1_20'][i][key] = {w: st[w] for w in WINS}
    if i % 5 == 0: print('P1_20', i, round(time.time() - t0), flush=True)
# P2、P6 前 25 次
for kind in ('P2', 'P6'):
    for i in range(25):
        nav, ex = go(kind, i); OUT[kind].append(dict(stats(nav), **ex)); cmp(f'{kind}_{i}', nav, F26[f'{kind}_{i}'])
# 確定性 20 條
for kind in ('P3_RET20', 'P3_RET60', 'P3_MOM12_1', 'P4_REVERSE', 'P5_YOY'):
    OUT['det'][kind] = {}
    for s in K.SHIFTS:
        for cap in K.CAPS:
            nav, ex = go(kind, 0, 'v3s', s, cap); st = stats(nav)
            OUT['det'][kind][PK(cap, s)] = dict(st, **ex)
            if s == 0 and cap == 1e6: cmp(kind, nav, FM[kind])
print('done runs', nr[0], 'sec', round(time.time() - t0), 'MB', rss(), 'nav max abs diff (to cent)', cmpmax[0], 'selector eligible mismatches', CHK, flush=True)
OUT['meta'] = dict(runs=nr[0], sec=round(time.time() - t0), mb=rss(), cmpmax=cmpmax[0], chk=CHK)
json.dump(OUT, open(H + 'monitor/m1_out.json', 'w'), default=float)
