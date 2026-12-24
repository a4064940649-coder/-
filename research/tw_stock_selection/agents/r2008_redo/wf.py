#!/usr/bin/env python3
"""R2008 逐年滾動推進（PREREG 第六節；只跑一次）。只描述，不作通過判定（6.4）。
  python3 -I -B wf.py                正式跑：需放行檔 RELEASE_wf.txt（MON H1）
  python3 -I -B wf.py --dry          K4／MON H8：不載入面板，淨值與容量紀錄換成亂數（R.dry_seed，可重現）；輸出 scratchpad/r2008/dry/wf_<程序號>，檢查後刪除
  python3 -I -B wf.py --dry --trend  MON R7 a：有正向趨勢的合成資料（2013～2018 A1 各格、2019 起 A2 各格有正漂移），斷言有折選到格、有折為 CUR、相鄰折有換格
  python3 -I -B wf.py --selftest     不算任何報酬：只檢查補丁後引擎的原始碼替換點
門禁（K5、K9）：PERIODS、PREREG、資料版本、CODE.sha256、DEPS.sha256；FROZEN、DEV_RESULTS、HOLDOUT_RESULTS 都已 commit（6.0：排在保留窗之後）；放行檔；RUN_LOG。
除權息主口徑 DIV-U1；全期連續面板。每一折的「不讀之後資料」另由 k_checks.py --k3wf 驗（MON H10）。
第一步：36 格 × 20 條路徑全期各跑一次（自 DEV_START 起），保留淨值與每個執行日的容量紀錄（#3 整張可建比例、#4 兩口徑（D-338：(A) 持有÷名義、(B) 名單內持有÷名單內名義，r2008lib.held_ratios）、#9 D1 底倉夠一張 0050；
  定義同 capcheck.py，#3 也排除名額已滿、沒有開盤價、開盤漲停的候選＝r2008lib.cap_category，MON C1）。
第二步：選格日 Y＝2012～2025 每年最後一個交易日（14 折）。第 k 折只用 DEV_START～Y：各格以主跑在該窗的 σ* 建 B-VOL（benchlib，截斷到 Y），
  s、Q1～Q3 同第五節；Q4 改為「該窗報酬日數的前一半與後一半」各 > 0；Q5 只用 ≤ Y 的執行日（判定路徑逐條 #3、#4（(A)、(B) 中位數都 ≥ 80%，D-338）、D1 加 #9；各項不過的格逐折列在 folds[Y]['cap_flagged']）。
  **Y＝2018 一折直接沿用 FROZEN 的凍結格，不重算**（D-284 ④）。某折無合格格 → 下一年用 CUR（全部 0050）。
第三步：串接帳戶。2012 年最後一個交易日開張；年 y（2013～2026）的訊號用第 y−1 折選中的格；
  每年第一個換股執行日起換格，底倉一次拉到新格水位（不看 ±10% 帶寬，照實計成本）；CUR 年＝名單清空、底倉 100% 0050。
  時變底倉用 longtool 引擎原始碼的記憶體補丁（simulate_wf；替換點見 PATCH；不改任何檔），底倉固定時與 simulate_lt 逐位相同（k_checks 驗）。
  改動補記（MON R3 第三節、D-336）：2013 年以前（開張日到 2013 年第一個換股日前）的衛星比例由 0 改為 0.7（＝現行格 D1）。
  r2008lib.wf_satw_force 只在 y ≥ first_year（2013）的第一個換股日起換水位，初值 init＝0.7；開張時的現行帳戶本來就是 70%／30%，
  此改動讓 2012 年最後一個交易日開張到 2013 年第一個換股日之間與現行帳戶相同（R7c：全選現行格且不強制拉底倉＝現行帳戶）。
必報（6.3）：每折選中格、樣本內年化（該格在其訓練窗主跑，245 日口徑）、樣本外年化（串接帳戶主跑在 Y＋1 年）、
  WFE＝串接樣本外年化 ÷ 各折樣本內年化平均（另報中位數版；樣本內平均 ≤ 0 寫「無意義」）；樣本外起點＝前一年最後一個交易日（MON H9）；
  2013～2018 折與 2019～2026 折分開報；串接帳戶對 0050、對同期現行規則（E0，同一天開張）的逐年差、年化差、MDD；換手次數。
判讀（6.4，只描述）：「明顯落後」＝串接帳戶對 E0 年化差的判定路徑中位數 ≤ −2pp，且為負的判定路徑 ≥ 9/12。"""
import sys, json, time, resource, gc, functools, shutil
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

DRY = '--dry' in sys.argv
OD = R.dry_dir('wf') if DRY else H
OD.mkdir(parents=True, exist_ok=True)
OUT = OD / 'WF_RESULTS.json'
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t_all = time.time()
PER = R.read_periods()
R.check_prereg()
B = R.benchlib()
d0 = pd.Timestamp(PER.DEV_START)

if not DRY:
    R.check_data(); R.check_code()
    FZ = R.read_frozen()
    for f in ('FROZEN.txt', 'DEV_RESULTS.json', 'HOLDOUT_RESULTS.json'):
        if not (H / f).exists() or not R.committed(H / f):
            raise R.Refuse(f'K5：{f} 尚未 commit（wf.py 排在保留窗結果 commit 之後）')
    R.refuse_if_exists(OUT, H / 'WF_NAVS.csv.gz')
    R.kcheck_gate(('k1k2', 'k3', 'k3wf'))              # MON R5
    REL = R.require_release('wf', frozen_sha=FZ['sha256'])['DECISION']
    R.set_div('U1')
    T = R.engine()
    R.check_deps()
    R.run_log_start('wf')
    P, U = T.panel()
    Z, _F = R.scores(P, 'B2'); del _F; gc.collect()
    SIMWF, SIMWF_SHA = build_engine(T)
    IDX = P.IDX
    E50 = pd.Series(P.E50, index=IDX)
    e50 = pd.read_csv(R.SCR / 's75' / 'cache_cont' / 'e50_ohlc.csv', parse_dates=['date']).set_index('date')['close']
    early = []
    for f in sorted((R.RS / 'raw' / 'tsd_extra_new' / '7e6e6ed4' / 'daily_early').glob('*/*.parquet')):
        d = pd.read_parquet(f, columns=['date', 'code', 'close']); d = d[d['code'].astype(str) == '0050']
        if len(d):
            early.append(d)
    e50e = pd.concat(early).assign(date=lambda x: pd.to_datetime(x['date'])).set_index('date')['close'].astype(float).sort_index()
    E50RAW = pd.concat([e50e[e50e.index < pd.Timestamp('2015-01-05')], e50[e50.index >= pd.Timestamp('2015-01-05')]]).sort_index()
    E50RAW = E50RAW[~E50RAW.index.duplicated(keep='last')].reindex(IDX).ffill()

    def cap_run(cell, cap, s):
        rec = []

        def size(ctx):
            if R.cap_category(P, int(ctx.t), int(ctx.j), ctx.free) is None:
                rec.append((int(ctx.t), int(ctx.j), float(ctx.u)))          # D-338：多記欄號 j，才能數出沒買到的檔數
            return ctx.u
        r = R.run_cell(T, P, U, Z, cell, cap, s, hooks=dict(size=size))
        bought = {}; bought_tj = set()
        for et, jj, cst in zip(r.lg['ent_t'], r.lg['j'], r.lg['cost']):
            bought[int(et)] = bought.get(int(et), 0.0) + float(cst); bought_tj.add((int(et), int(jj)))
        su = {}; n_fail = {}
        for t, jj, u in rec:
            su[t] = su.get(t, 0.0) + u
            if (t, jj) not in bought_tj:
                n_fail[t] = n_fail.get(t, 0) + 1
        ratio = {t: bought.get(t, 0.0) / v for t, v in su.items() if v > 0}
        hr = R.held_ratios(P, r.lg, r.S2['info'], n_fail)                 # D-338：#4 兩口徑（同 capcheck.py）
        hold = {t: a_ for t, (a_, _) in hr.items()}; hold_in = {t: b_ for t, (_, b_) in hr.items()}
        Bs = r.st['B'].reindex(IDX)
        e5 = {int(x['k']) + 1: bool(Bs.iloc[int(x['k']) + 1] >= E50RAW.iloc[int(x['k']) + 1] * 1000) for x in r.S2['info']
              if int(x['k']) + 1 < P.T and np.isfinite(E50RAW.iloc[int(x['k']) + 1])}
        nav = r.nav.copy(); del r; gc.collect()
        return nav, ratio, hold, hold_in, e5

    def chain_run(choice, cap, s):
        t_start = int(np.searchsorted(IDX.values, np.datetime64(YEND[2012]), side='right')) - 1
        Q = SimpleNamespace(**vars(P)); Q.t0 = t_start

        def dispatcher():
            sels = {}

            def sel(ctx):
                kind, v = R.wf_dispatch(choice, ctx.date.year)
                if kind == 'CUR':
                    return v
                if v not in sels:
                    a, b, cc, d = v.split('-'); sels[v] = R.make_selector(Z[a], Q, U, b, cc)
                return sels[v](ctx)
            return sel
        S2, _, _ = T._signal(Q, U, T.surge_rt('B2'), s, dispatcher())
        SW, FORCE = R.wf_satw_force(IDX, [int(x['k']) + 1 for x in S2['info'] if int(x['k']) + 1 < P.T], choice)
        r = R.run_cell(T, Q, U, Z, R.CURRENT, cap, s, selector=dispatcher(), sim=functools.partial(SIMWF, SWv=SW, FORCE=FORCE))
        c_nav = r.nav.copy(); del r
        r = R.run_cell(T, Q, U, Z, R.CURRENT, cap, s)
        e_nav = r.nav.copy(); del r; gc.collect()
        return c_nav, e_nav
else:
    REL = 'D-dry'
    IDX = pd.DatetimeIndex(pd.read_csv(R.AG / 'long_base_v3' / 'base_daily_v3.csv.gz', usecols=['date'], parse_dates=['date'])['date'])
    e = B.load_calendar_and_e50()[3]
    E50 = e.reindex(IDX.union(e.index)).ffill().reindex(IDX)
    FZ = dict(frozen='A2-B1-C3-D2', sha256='dry')
    SIMWF_SHA = 'dry'

    TREND = '--trend' in sys.argv

    def cap_run(cell, cap, s):
        g = R.dry_seed(R.CELLS.index(cell) + 1, R.PATHS.index((cap, s)) + 1)
        if TREND:
            yr = IDX.year[1:]; a = cell.split('-')[0]
            mu = np.where((a == 'A1') & (yr >= 2013) & (yr <= 2018), 0.002, 0.0) + np.where((a == 'A2') & (yr >= 2019), 0.004, 0.0)
            nav = pd.Series(cap * np.exp(np.r_[0, np.cumsum(mu + g.normal(0.0, 0.006, len(IDX) - 1))]), index=IDX)
            ex = list(range(30, len(IDX), 21))
            r3, h4, e5 = {t: float(g.uniform(0.65, 1.0)) for t in ex}, {t: float(g.uniform(0.85, 1.0)) for t in ex}, {t: True for t in ex}
            g2 = R.dry_seed(700, R.CELLS.index(cell) + 1, R.PATHS.index((cap, s)) + 1)                      # D-338：#4 (B) 假資料另用種子，不動原亂數序列
            return nav, r3, h4, {t: float(g2.uniform(0.85, 1.0)) for t in ex}, e5
        nav = pd.Series(cap * np.exp(np.r_[0, np.cumsum(g.normal(0.0004, 0.013, len(IDX) - 1))]), index=IDX)
        ex = list(range(30, len(IDX), 21))
        r3, h4, e5 = {t: float(g.uniform(0.62, 1.0)) for t in ex}, {t: float(g.uniform(0.6, 1.0)) for t in ex}, {t: bool(g.uniform() > 0.1) for t in ex}
        g2 = R.dry_seed(700, R.CELLS.index(cell) + 1, R.PATHS.index((cap, s)) + 1)
        return nav, r3, h4, {t: (float('nan') if g2.uniform() < 0.05 else float(g2.uniform(0.6, 1.0))) for t in ex}, e5

    def chain_run(choice, cap, s):
        g = R.dry_seed(900, R.PATHS.index((cap, s)) + 1)
        t0 = int(np.searchsorted(IDX.values, np.datetime64(YEND[2012]), side='right')) - 1
        ix = IDX[t0:]
        mk = lambda: pd.Series(cap * np.exp(np.r_[0, np.cumsum(g.normal(0.0004, 0.013, len(ix) - 1))]), index=ix)
        return mk(), mk()

YEND = {y: IDX[IDX.year == y][-1] for y in range(2012, 2026)}

NAV, CAPR = {}, {}
for cell in R.CELLS:
    for cap, s in R.PATHS:
        n, ra, ho, hb, e5 = cap_run(cell, cap, s)
        NAV[(cell, cap, s)] = n; CAPR[(cell, cap, s)] = (ra, ho, hb, e5)
    print('step1', cell, f'{time.time() - t_all:.0f}s', rss(), 'MB', flush=True)


def cap_ok(cell, end_t):
    """Q5（判定路徑逐條，只用 ≤ end_t 的執行日）：#3；#4 兩口徑都過（D-338，r2008lib.hold_pass）；D1 加 #9。
       回傳 (ok, 旗標)：旗標＝各項不過的判定路徑清單（#3、#4a、#4b、#9），供輸出。"""
    d = cell.split('-')[3]
    fl = {'#3': [], '#4a': [], '#4b': [], '#9': []}
    for cap, s in R.JUDGE_PATHS:
        ra, ho, hb, e5 = CAPR[(cell, cap, s)]
        k = R.pkey(cap, s)
        r3 = np.array([v for t, v in ra.items() if t <= end_t])
        if not (len(r3) and np.median(r3) >= 0.6 and (r3 >= 0.6).mean() >= 2 / 3):
            fl['#3'].append(k)
        hp = R.hold_pass([v for t, v in ho.items() if t <= end_t], [v for t, v in hb.items() if t <= end_t])
        if not hp['pass_A']:
            fl['#4a'].append(k)
        if not hp['pass_B']:
            fl['#4b'].append(k)
        if d == 'D1':
            gg = np.array([v for t, v in e5.items() if t <= end_t])
            if not (len(gg) and gg.mean() >= 2 / 3):
                fl['#9'].append(k)
    return (not any(fl.values())), fl


folds = {}
for Y, end in YEND.items():
    if Y == 2018:
        folds[Y] = dict(selected=FZ['frozen'], note='沿用 FROZEN（D-284 ④）')
        continue
    end_t = int(np.searchsorted(IDX.values, np.datetime64(end), side='right')) - 1
    S, n, Q3, Q4, Q5, CAPF = {}, {}, {}, {}, {}, {}
    for cell in R.CELLS:
        nm = NAV[(cell, *R.MAIN)].loc[d0:end]
        bv = R.bvol_dev(B, nm, d0, end)
        ss, q4a, q4b = {}, [], []
        for cap, s in R.PATHS:
            r = R.logret(NAV[(cell, cap, s)].loc[d0:end]); rb = bv['lr'].reindex(r.index)
            ss[R.pkey(cap, s)] = R.s_stat(r, rb)
            if (cap, s) in R.JUDGE_PATHS:
                h = len(r) // 2
                q4a.append(R.s_stat(r.iloc[:h], rb.iloc[:h])); q4b.append(R.s_stat(r.iloc[h:], rb.iloc[h:]))
        S[cell], n[cell] = R.cell_summary(ss)
        Q3[cell] = R.mdd(nm) >= R.mdd(bv['nav_panel']) - 0.05
        Q4[cell] = bool(np.median(q4a) > 0 and np.median(q4b) > 0)
        Q5[cell], CAPF[cell] = cap_ok(cell, end_t)
    S['_n'] = n
    sel = R.select(S, Q3, Q4, Q5)
    fz = sel['frozen']
    folds[Y] = dict(selected=fz, gid=(R.GID[fz] if fz else 'CUR'), insample_cagr=(R.cagr245(NAV[(fz, *R.MAIN)].loc[d0:end]) if fz else None),
                    n_ok=len(sel.get('ranking', [])),
                    cap_flagged={k: [c for c in R.CELLS if CAPF[c][k]] for k in ('#3', '#4a', '#4b', '#9')})   # D-338：兩口徑各自的旗標
    print('fold', Y, fz, f'{time.time() - t_all:.0f}s', flush=True)
fz18 = FZ['frozen']
folds[2018]['gid'] = R.GID[fz18] if fz18 else 'CUR'
folds[2018]['insample_cagr'] = R.cagr245(NAV[(fz18, *R.MAIN)].loc[d0:YEND[2018]]) if fz18 else None
del NAV; gc.collect()

choice = {Y + 1: folds[Y]['selected'] for Y in folds}
chain, e0 = {}, {}
for cap, s in R.PATHS:
    chain[R.pkey(cap, s)], e0[R.pkey(cap, s)] = chain_run(choice, cap, s)
e50n = E50.loc[YEND[2012]:]
m0 = R.pkey(*R.MAIN)


def yearly(n):
    y = n.groupby(n.index.year).last(); y = pd.concat([pd.Series([n.iloc[0]], index=[n.index[0].year - 1]), y]).pct_change().dropna()
    return {int(k): float(v) for k, v in y.items()}


oos = yearly(chain[m0])
for Y in folds:
    folds[Y]['oos_return_next_year'] = oos.get(Y + 1)


def wfe(ys):
    a = [folds[Y]['insample_cagr'] for Y in ys if folds[Y]['insample_cagr'] is not None]
    seg = chain[m0].loc[YEND[min(ys)]:(YEND[max(ys) + 1] if (max(ys) + 1) in YEND else chain[m0].index[-1])]   # MON H9：起點＝前一年最後一個交易日
    o = R.cagr245(seg) if len(seg) > 1 else None
    if not a or o is None:
        return dict(wfe_mean=None, wfe_median=None)
    return dict(oos_cagr=o, oos_start=str(seg.index[0].date()), oos_end=str(seg.index[-1].date()), insample_mean=float(np.mean(a)), insample_median=float(np.median(a)),
                wfe_mean=(o / np.mean(a)) if np.mean(a) > 0 else '無意義', wfe_median=(o / np.median(a)) if np.median(a) > 0 else '無意義')


jp = [R.pkey(c, s) for (c, s) in R.JUDGE_PATHS]
dif = [R.cagr245(chain[k]) - R.cagr245(e0[k]) for k in jp]
sw = [folds[Y]['selected'] for Y in sorted(folds)]
res = dict(release=REL, dry=DRY, PERIODS_sha256=PER.sha256, FROZEN_sha256=FZ['sha256'], simulate_wf_sha256=SIMWF_SHA, patch=[a for a, _ in PATCH],
           provenance=(R.provenance() if not DRY else 'dry'),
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
nf = OD / 'WF_NAVS.csv.gz'
pd.DataFrame({**{f'chain|{k}': v for k, v in chain.items()}, **{f'E0|{k}': v for k, v in e0.items()}}).to_csv(nf, float_format='%.6f')
if not DRY:
    R.run_log_end('wf', [OUT, nf])
    print('wrote', OUT)
else:
    x = json.loads(OUT.read_text())
    assert len(x['folds']) == 14 and x['folds']['2018']['selected'] == FZ['frozen']
    if '--trend' in sys.argv:
        sel_ = [x['folds'][k]['selected'] for k in sorted(x['folds']) if k != '2018']
        assert any(v is None for v in sel_) and any(v is not None for v in sel_), 'R7 a：沒有同時出現「選到格」與 CUR'
        seq = [x['folds'][k]['selected'] for k in sorted(x['folds'])]
        assert any(a_ and b_ and a_ != b_ for a_, b_ in zip(seq, seq[1:])), 'R7 a：相鄰折沒有換格'
    print('DRY SUMMARY', json.dumps(dict(folds={k: v['gid'] for k, v in x['folds'].items()}, WFE_all=x['WFE_all'].get('wfe_mean'),
                                         oos_start=x['WFE_all'].get('oos_start'), lagging=x['clearly_lagging'], content_sha256=R.hashlib.sha256(json.dumps({k: v for k, v in x.items() if k not in ('runtime_s', 'maxrss_mb')}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()), ensure_ascii=False))
    shutil.rmtree(OD, ignore_errors=True)
    print('dry ok (output removed)')
