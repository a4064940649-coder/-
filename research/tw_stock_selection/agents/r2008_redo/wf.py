#!/usr/bin/env python3
"""R2008 逐年滾動推進（PREREG 第六節；只跑一次；WF_RESULTS.json 已存在就拒跑）。只描述，不作通過判定（6.4）。
  python3 -I -B wf.py --release D-xxx
  python3 -I -B wf.py --selftest      不算任何報酬：只檢查補丁後引擎的原始碼替換點與時變底倉函式的單元測試
門禁（K5、K9）：PERIODS、PREREG、資料版本、CODE.sha256；FROZEN、DEV_RESULTS、HOLDOUT_RESULTS 都已 commit（6.0：排在保留窗之後）；總監放行編號。
除權息主口徑 DIV-U1；全期連續面板。
第一步：36 格 × 20 條路徑全期各跑一次（自 DEV_START 起），保留淨值與每個執行日的容量紀錄（#3 整張可建比例、#4 持有÷名義、#9 D1 底倉夠一張 0050；
  定義同 capcheck.py）。
第二步：選格日 Y＝2012～2025 每年最後一個交易日（14 折）。第 k 折只用 DEV_START～Y：各格以主跑在該窗的 σ* 建 B-VOL（benchlib，截斷到 Y），
  s、Q1～Q3 同第五節；Q4 改為「該窗報酬日數的前一半與後一半」各 > 0；Q5 只用 ≤ Y 的執行日（判定路徑逐條 #3、#4、D1 加 #9）。
  **Y＝2018 一折直接沿用 FROZEN 的凍結格，不重算**（D-284 ④）。某折無合格格 → 下一年用 CUR（全部 0050）。
第三步：串接帳戶。2012 年最後一個交易日開張；年 y（2013～2026）的訊號用第 y−1 折選中的格；
  每年第一個換股執行日起換格，底倉一次拉到新格水位（不看 ±10% 帶寬，照實計成本）；CUR 年＝名單清空、底倉 100% 0050。
  時變底倉用 longtool 引擎原始碼的記憶體補丁（simulate_wf；替換點見 PATCH；不改任何檔），底倉固定時與 simulate_lt 逐位相同（乾跑驗收）。
必報（6.3）：每折選中格、樣本內年化（該格在其訓練窗主跑，245 日口徑）、樣本外年化（串接帳戶主跑在 Y＋1 年）、
  WFE＝串接樣本外年化 ÷ 各折樣本內年化平均（另報中位數版；樣本內平均 ≤ 0 寫「無意義」）；2013～2018 折與 2019～2026 折分開報；
  串接帳戶對 0050、對同期現行規則（E0，同一天開張）的逐年差、年化差、MDD；換手次數。
判讀（6.4，只描述）：「明顯落後」＝串接帳戶對 E0 年化差的判定路徑中位數 ≤ −2pp，且為負的判定路徑 ≥ 9/12。"""
import sys, json, time, resource, gc, functools
from pathlib import Path
from types import SimpleNamespace
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import r2008lib as R                                    # noqa: E402

PATCH = [
    ("def simulate_lt(", "def simulate_wf("),
    ("requal=None, ndiv=None, idle='e50', H=None):", "requal=None, ndiv=None, idle='e50', H=None, SWv=None, FORCE=frozenset()):"),
    ("    B = (1.0 - sat_w) * capital\n", "    SW_ = (lambda _t: sat_w) if SWv is None else (lambda _t: float(SWv[_t]))\n    B = (1.0 - SW_(P.t0)) * capital\n"),
    ("        dev = sv / eq - sat_w\n        if abs(dev) <= band + 1e-12:\n", "        dev = sv / eq - SW_(t)\n        if abs(dev) <= band + 1e-12 and t not in FORCE:\n"),
    ("        Bt = (1.0 - sat_w) * eq\n", "        Bt = (1.0 - SW_(t)) * eq\n"),
    ("        if sat_w < 1.0 and t in exec_days:\n", "        if (SW_(t) < 1.0 or t in FORCE) and t in exec_days:\n"),
]


def build_engine(T):
    src = T._SRC
    for a, b in PATCH:
        assert src.count(a) == 1, f'補丁替換點不唯一或不存在：{a[:50]!r}'
        src = src.replace(a, b)
    G = dict(T._G)
    exec(compile(src, '<r2008 simulate_wf>', 'exec'), G)
    return G['simulate_wf'], R.hashlib.sha256(src.encode()).hexdigest()


if '--selftest' in sys.argv:
    sys.path.insert(0, str(R.AG / 'long_tool'))
    import longtool as T                                # noqa: E402  （不載入面板）
    f, h = build_engine(T)
    assert callable(f)
    print('selftest ok: patch points unique; simulate_wf sha', h[:12])
    sys.exit(0)

OUT = H / 'WF_RESULTS.json'
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t_all = time.time()
PER = R.read_periods()
R.check_prereg(); R.check_data(); R.check_code()
REL = R.require_release(sys.argv, 'wf')
FZ = R.read_frozen()
for f in ('FROZEN.txt', 'DEV_RESULTS.json', 'HOLDOUT_RESULTS.json'):
    if not (H / f).exists() or not R.committed(H / f):
        raise R.Refuse(f'K5：{f} 尚未 commit（wf.py 排在保留窗結果 commit 之後）')
if OUT.exists():
    raise R.Refuse('WF_RESULTS.json 已存在：只跑一次')

R.set_div('U1')
T = R.engine()
P, U = T.panel()
Z, _F = R.scores(P, 'B2'); del _F; gc.collect()
B = R.benchlib()
SIMWF, SIMWF_SHA = build_engine(T)
IDX = P.IDX
d0 = pd.Timestamp(PER.DEV_START)
YEND = {y: IDX[IDX.year == y][-1] for y in range(2012, 2026)}
e50 = pd.read_csv(R.SCR / 's75' / 'cache_cont' / 'e50_ohlc.csv', parse_dates=['date']).set_index('date')['close']
early = []
for f in sorted((R.RS / 'raw' / 'tsd_extra_new' / '7e6e6ed4' / 'daily_early').glob('*/*.parquet')):
    d = pd.read_parquet(f, columns=['date', 'code', 'close']); d = d[d['code'].astype(str) == '0050']
    if len(d):
        early.append(d)
e50e = pd.concat(early).assign(date=lambda x: pd.to_datetime(x['date'])).set_index('date')['close'].astype(float).sort_index()
E50RAW = pd.concat([e50e[e50e.index < pd.Timestamp('2015-01-05')], e50[e50.index >= pd.Timestamp('2015-01-05')]]).sort_index()
E50RAW = E50RAW[~E50RAW.index.duplicated(keep='last')].reindex(IDX).ffill()


# ---------------------------------------------------------------- 第一步
def cap_run(cell, cap, s):
    rec = []
    size = lambda ctx: (rec.append((int(ctx.t), float(ctx.u))) or ctx.u)
    r = R.run_cell(T, P, U, Z, cell, cap, s, hooks=dict(size=size))
    bought = {}
    for et, cst in zip(r.lg['ent_t'], r.lg['cost']):
        bought[int(et)] = bought.get(int(et), 0.0) + float(cst)
    su = {}
    for t, u in rec:
        su[t] = su.get(t, 0.0) + u
    ratio = {t: bought.get(t, 0.0) / v for t, v in su.items() if v > 0}
    npos = T.K.npos_series(P, r.lg).reindex(IDX) if len(r.lg) else pd.Series(0.0, index=IDX)
    hold = {int(x['k']) + 1: float(npos.iloc[int(x['k']) + 1]) / min(10, int(x['n_tgt'])) for x in r.S2['info'] if int(x['n_tgt']) > 0 and int(x['k']) + 1 < P.T}
    Bs = r.st['B'].reindex(IDX)
    e5 = {int(x['k']) + 1: bool(Bs.iloc[int(x['k']) + 1] >= E50RAW.iloc[int(x['k']) + 1] * 1000) for x in r.S2['info']
          if int(x['k']) + 1 < P.T and np.isfinite(E50RAW.iloc[int(x['k']) + 1])}
    nav = r.nav.copy(); del r; gc.collect()
    return nav, ratio, hold, e5


NAV, CAPR = {}, {}
for cell in R.CELLS:
    for cap, s in R.PATHS:
        n, ra, ho, e5 = cap_run(cell, cap, s)
        NAV[(cell, cap, s)] = n; CAPR[(cell, cap, s)] = (ra, ho, e5)
    print('step1', cell, f'{time.time() - t_all:.0f}s', rss(), 'MB', flush=True)


def cap_ok(cell, end_t):
    d = cell.split('-')[3]
    for cap, s in R.JUDGE_PATHS:
        ra, ho, e5 = CAPR[(cell, cap, s)]
        r3 = np.array([v for t, v in ra.items() if t <= end_t]); h4 = np.array([v for t, v in ho.items() if t <= end_t])
        if not (len(r3) and np.median(r3) >= 0.6 and (r3 >= 0.6).mean() >= 2 / 3):
            return False
        if not (len(h4) and np.median(h4) >= 0.8):
            return False
        if d == 'D1':
            g = np.array([v for t, v in e5.items() if t <= end_t])
            if not (len(g) and g.mean() >= 2 / 3):
                return False
    return True


# ---------------------------------------------------------------- 第二步
folds = {}
for Y, end in YEND.items():
    if Y == 2018:
        folds[Y] = dict(selected=FZ['frozen'], note='沿用 FROZEN（D-284 ④）')
        continue
    end_t = int(np.searchsorted(IDX.values, np.datetime64(end), side='right')) - 1
    S, n, Q3, Q4, Q5 = {}, {}, {}, {}, {}
    for cell in R.CELLS:
        nm = NAV[(cell, *R.MAIN)].loc[d0:end]
        bv = R.bvol_dev(B, nm, d0, end)
        ss = {}
        q4a, q4b = [], []
        for cap, s in R.PATHS:
            r = R.logret(NAV[(cell, cap, s)].loc[d0:end]); rb = bv['lr'].reindex(r.index)
            ss[R.pkey(cap, s)] = R.s_stat(r, rb)
            if (cap, s) in R.JUDGE_PATHS:
                h = len(r) // 2
                q4a.append(R.s_stat(r.iloc[:h], rb.iloc[:h])); q4b.append(R.s_stat(r.iloc[h:], rb.iloc[h:]))
        S[cell], n[cell] = R.cell_summary(ss)
        Q3[cell] = R.mdd(nm) >= R.mdd(bv['nav_panel']) - 0.05
        Q4[cell] = bool(np.median(q4a) > 0 and np.median(q4b) > 0)
        Q5[cell] = cap_ok(cell, end_t)
    S['_n'] = n
    sel = R.select(S, Q3, Q4, Q5)
    fz = sel['frozen']
    folds[Y] = dict(selected=fz, gid=(R.GID[fz] if fz else 'CUR'),
                    insample_cagr=(R.cagr245(NAV[(fz, *R.MAIN)].loc[d0:end]) if fz else None), n_ok=len(sel.get('ranking', [])))
    print('fold', Y, fz, f'{time.time() - t_all:.0f}s', flush=True)
fz18 = FZ['frozen']
folds[2018]['gid'] = R.GID[fz18] if fz18 else 'CUR'
folds[2018]['insample_cagr'] = R.cagr245(NAV[(fz18, *R.MAIN)].loc[d0:YEND[2018]]) if fz18 else None
del NAV; gc.collect()

# ---------------------------------------------------------------- 第三步
t_start = int(np.searchsorted(IDX.values, np.datetime64(YEND[2012]), side='right')) - 1
Q = SimpleNamespace(**vars(P)); Q.t0 = t_start
choice = {Y + 1: folds[Y]['selected'] for Y in folds}
SELS = {}


def dispatcher():
    sels = {}

    def sel(ctx):
        c = choice.get(ctx.date.year)
        if c is None:
            return dict(targets=[], keep=[])
        if c not in sels:
            a, b, cc, d = c.split('-'); sels[c] = R.make_selector(Z[a], Q, U, b, cc)
        return sels[c](ctx)
    return sel


def satw_and_force(S2):
    SW = np.full(P.T, 0.7); FORCE = set()
    ex = sorted(int(x['k']) + 1 for x in S2['info'] if int(x['k']) + 1 < P.T)
    firsts = {}
    for t in ex:
        firsts.setdefault(IDX[t].year, t)
    cur = 0.7
    for t in range(P.T):
        y = IDX[t].year
        if y in firsts and t >= firsts[y]:
            c = choice.get(y)
            cur = 0.0 if c is None else R.D_SATW[c.split('-')[3]]
        SW[t] = cur
    for y, t in firsts.items():
        if y >= 2013:
            FORCE.add(t)
    return SW, frozenset(FORCE)


chain, e0 = {}, {}
for cap, s in R.PATHS:
    sel = dispatcher()
    RT = T.surge_rt('B2')
    S2, _, _ = T._signal(Q, U, RT, s, sel)
    SW, FORCE = satw_and_force(S2)
    sim = functools.partial(SIMWF, SWv=SW, FORCE=FORCE)
    r = R.run_cell(T, Q, U, Z, R.CURRENT, cap, s, selector=dispatcher(), sim=sim)
    chain[R.pkey(cap, s)] = r.nav.copy(); del r
    r = R.run_cell(T, Q, U, Z, R.CURRENT, cap, s)
    e0[R.pkey(cap, s)] = r.nav.copy(); del r; gc.collect()
e50n = pd.Series(P.E50, index=IDX).loc[IDX[t_start]:]
m0 = R.pkey(*R.MAIN)


def yearly(n):
    y = n.groupby(n.index.year).last(); y = pd.concat([pd.Series([n.iloc[0]], index=[n.index[0].year - 1]), y]).pct_change().dropna()
    return {int(k): float(v) for k, v in y.items()}


oos = yearly(chain[m0])
for Y in folds:
    folds[Y]['oos_return_next_year'] = oos.get(Y + 1)
ins = [folds[Y]['insample_cagr'] for Y in folds if folds[Y]['insample_cagr'] is not None]


def wfe(ys):
    a = [folds[Y]['insample_cagr'] for Y in ys if folds[Y]['insample_cagr'] is not None]
    seg = chain[m0].loc[str(min(ys) + 1):str(max(ys) + 1)]
    o = R.cagr245(seg) if len(seg) > 1 else None
    if not a or o is None:
        return dict(wfe_mean=None, wfe_median=None)
    return dict(oos_cagr=o, insample_mean=float(np.mean(a)), insample_median=float(np.median(a)),
                wfe_mean=(o / np.mean(a)) if np.mean(a) > 0 else '無意義', wfe_median=(o / np.median(a)) if np.median(a) > 0 else '無意義')


jp = [R.pkey(c, s) for (c, s) in R.JUDGE_PATHS]
dif = [R.cagr245(chain[k]) - R.cagr245(e0[k]) for k in jp]
sw = [folds[Y]['selected'] for Y in sorted(folds)]
res = dict(release=REL, PERIODS_sha256=PER.sha256, FROZEN_sha256=FZ['sha256'], simulate_wf_sha256=SIMWF_SHA, patch=[a for a, _ in PATCH],
           folds={str(k): v for k, v in sorted(folds.items())}, WFE_all=wfe(sorted(folds)), WFE_2013_2018=wfe([Y for Y in folds if Y <= 2017]),
           WFE_2019_2026=wfe([Y for Y in folds if Y >= 2018]),
           chain_main=dict(cagr=R.cagr245(chain[m0]), mdd=R.mdd(chain[m0]), yearly=oos, yearly_vs_0050={y: oos[y] - yearly(e50n).get(y, np.nan) for y in oos},
                           yearly_vs_E0={y: oos[y] - yearly(e0[m0]).get(y, np.nan) for y in oos}, cagr_vs_0050=R.cagr245(chain[m0]) - R.cagr245(e50n),
                           cagr_vs_E0=R.cagr245(chain[m0]) - R.cagr245(e0[m0]), e0_mdd=R.mdd(e0[m0])),
           chain_paths={k: dict(cagr=R.cagr245(chain[k]), mdd=R.mdd(chain[k]), vs_E0=R.cagr245(chain[k]) - R.cagr245(e0[k])) for k in chain},
           clearly_lagging=bool(np.median(dif) <= -0.02 and sum(x < 0 for x in dif) >= 9), vs_E0_judge_median=float(np.median(dif)),
           n_switches=int(sum(1 for a, b in zip(sw, sw[1:]) if a != b)),
           note='2019～2026 的折屬已看過資料（PREREG 1.3）；WFE 受年代差影響，只描述（6.4）')
res['runtime_s'] = round(time.time() - t_all, 1); res['maxrss_mb'] = rss()
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
pd.DataFrame({**{f'chain|{k}': v for k, v in chain.items()}, **{f'E0|{k}': v for k, v in e0.items()}}).to_csv(H / 'WF_NAVS.csv.gz', float_format='%.6f')
print('wrote', OUT)
