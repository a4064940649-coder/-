#!/usr/bin/env python3
"""LONG-S14：S14 處置股（第一次處置）事件腿 D 與「SURGE 半＋處置半」C，原格原判定搬到 2008～2026 長期帳戶（long_base_v3 口徑），延長／不延長兩版。
規格見 PREREG.txt（sha256 在 PREREG.sha256）。一律 python3 -I -B；不連網、不改任何既有檔。
正式：python3 -I -B run_long_s14.py        （results.json 已存在就拒跑；啟動時核對 PREREG.txt 與本檔 sha256）
乾跑：DRY=1 python3 -I -B run_long_s14.py  （只做結構檢查：載入、ast 副本比對、建鏈、A0、A0c、A1 訊號結構、鏈數；不跑事件腿帳戶、不印報酬）
"""
import sys, os, ast, json, time, hashlib, gc, math, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
DRY = os.environ.get('DRY') == '1'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s14')
OUT = (SCR / 'dry') if DRY else HERE
OUT.mkdir(parents=True, exist_ok=True)
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
if not DRY:
    assert not (HERE / 'results.json').exists(), 'results.json 已存在：正式跑只跑一次'
assert sha(HERE / 'PREREG.txt') == (HERE / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與 PREREG.sha256 不符'
for line in (HERE / 'CODE.sha256').read_text().strip().split('\n'):
    h, f = line.split(); assert sha(HERE / f) == h, f'{f} 與 CODE.sha256 不符'

LOG = open(OUT / ('run_log_dry.txt' if DRY else 'run_log.txt'), 'w', encoding='utf-8')
T0 = time.time()
rss_mb = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)


def log(*a):
    s = ' '.join(str(x) for x in a)
    line = f'[{time.time() - T0:7.1f}s {rss_mb()}MB] {s}'
    print(line, flush=True); LOG.write(line + '\n'); LOG.flush()


log('LONG-S14 start', 'DRY' if DRY else 'FORMAL', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                            # noqa: E402
import longlib as LB                                            # noqa: E402
K = T.K
s10lib = T.s10lib
P, U = T.panel()
RT = T.surge_rt('B2')
IDX = P.IDX
log('panel', P.T, 'rows x', len(P.COLS), 'cols; t0', P.t0, str(IDX[P.t0].date()), '->', str(IDX[-1].date()))
N_TRIALS = 4390
SHIFTS, CAPS = K.SHIFTS, K.CAPS
COST = {'strict': T.COSTS['strict'], 'x125': dict(cmult=1.25, xslip=0.003, oddx=0.0), 'x2': T.COSTS['strict_x2']}
DISP_CSV = AG / 'o_disposal_list_pit_audit_pkl18' / 'data' / 'DISP_OFFICIAL_v2.csv'
DISP_SHA = '8f97b304411c6d013635ccc8fad9976f21f0fb4c9f0704bb0ee1bf678f052326'
TSD_CSV = ROOT / 'raw' / 'ext_ownership' / 'upstream_tsd' / 'data' / 'meta' / 'disposal.csv.gz'
ACC = {}


# ================================================================ 原 S14 函式（逐字複製自 s14_corporate_events/s14lib.py；啟動時 ast 比對）
def disp_chains(P, D, entry='first'):
    """把官方處置名單變成「處置鏈」（未位移）。
    每筆記錄：s_row＝第一個 ≥ start 的面板交易日；k＝s_row − 1（訊號列＝公告日當天或之前最後一個交易日；買進在 s_row 開盤）；
              e_row＝最後一個 ≤ end 的面板交易日（處置最後一天；賣出在 e_row＋1 開盤）。
    新進場事件：entry='first' → kind=='regular' 且 nth==1（第一次處置）；entry='all' → kind=='regular'（第一次＋第二次）。
    延長：持有中（鏈的預定最後一天 e_row 之前或當天）公告的同檔任何處置記錄（不論 kind／nth），e_row 延到該記錄的 e_row（可連續延長）。
          公告日 ≤ 預定最後一天＝在預定賣出（隔天開盤）之前已公開，實盤做得到。被併入鏈的記錄不另當新事件。
    回傳 DataFrame：code, j, k, s_row, e_row, n_ext, nth0, announce0, start0, end_final。"""
    D = D[D['code'].isin(set(P.COLS))].copy()
    idx = P.IDX.values
    D['s_row'] = np.searchsorted(idx, D['start'].values.astype('datetime64[ns]'), side='left')
    D['e_row'] = np.searchsorted(idx, D['end'].values.astype('datetime64[ns]'), side='right') - 1
    D = D[(D['s_row'] >= 1) & (D['s_row'] < P.T) & (D['e_row'] >= D['s_row'])].sort_values(['code', 'start', 'ordr']).reset_index(drop=True)
    out = []
    for code, g in D.groupby('code', sort=False):
        g = g.reset_index(drop=True)
        i = 0
        while i < len(g):
            if not (g.loc[i, 'kind'] == 'regular' and (entry == 'all' or g.loc[i, 'nth'] == 1)):
                i += 1; continue
            r = g.loc[i]
            e = int(r['e_row']); n_ext = 0; jx = i + 1
            while jx < len(g) and g.loc[jx, 'announce'] <= P.IDX[e]:
                e = max(e, int(g.loc[jx, 'e_row'])); n_ext += 1; jx += 1
            out.append(dict(code=code, j=int(P.ci[code]), k=int(r['s_row']) - 1, s_row=int(r['s_row']), e_row=e, n_ext=n_ext, nth0=int(r['nth']),
                            announce0=r['announce'], start0=r['start'], end_final=P.IDX[e]))
            i = jx
    return pd.DataFrame(out).sort_values(['k', 'code']).reset_index(drop=True)


def make_signal_disp(P, univ, CH, shift=0, adv20=None, keep_info=True):
    """處置事件訊號（格式同 s4lib.make_signal，給 s10lib.simulate_s10 用）。
    位移 s：訊號列 k＋s（買在 k＋s＋1 開盤）、出場標記列 e_row＋s（賣在 e_row＋s＋1 開盤），整段往後移（同一批事件、同樣持有長度）。
    可買＝訊號列在 univ（只上市、流動性、非創新板）。同一天候選多於空位時，依訊號列「近 20 日平均成交值」由大到小（rank＝該值）。
    X 只在出場標記列為 True（該檔）；不在其他日子出場。持有中遇到同檔新事件不加碼（引擎本來就不重複買）。"""
    T, N = P.T, P.N
    sig = np.zeros((T, N), bool); X = np.zeros((T, N), bool); rank = np.full((T, N), np.nan)
    rows = {}
    n_all = n_ok = 0
    for r in CH.itertuples():
        k = r.k + shift; e = r.e_row + shift
        if k < 1 or k >= T - 1:
            continue
        n_all += 1
        if e < T:
            X[e, r.j] = True
        if not univ[k, r.j]:
            continue
        n_ok += 1
        sig[k, r.j] = True
        rank[k, r.j] = adv20[k, r.j] if adv20 is not None and np.isfinite(adv20[k, r.j]) else 0.0
        rows.setdefault(k, []).append(r.code)
    info = [dict(k=int(k), sig_date=str(P.IDX[k].date()), n_tgt=len(v), **({'targets': v} if keep_info else {})) for k, v in sorted(rows.items())]
    sigrows = X.any(axis=1)
    return dict(sig=sig, rank=rank, X=X, SD=None, max_hold=None, info=info, sigrows=sigrows, RQ={}, n_events=n_all, n_eligible=n_ok)


def block_from(lg, n):
    """基準跑已平倉交易中損益金額最大的 n 筆 → {j: [(進場列號, 出場列號)]}（整段持有期禁買）。"""
    x = lg[lg['why'] != 'open_end'].sort_values('pnl', ascending=False).head(n)
    out = {}
    for r in x.itertuples():
        out.setdefault(int(r.j), []).append((int(r.ent_t), int(r.exit_t)))
    return out, x


# ---------------------------------------------------------------- A1(i) 副本逐字比對
def _segs(path, names):
    src = Path(path).read_text(encoding='utf-8'); tree = ast.parse(src)
    return {n.name: ast.get_source_segment(src, n) for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names}


o14 = _segs(AG / 's14_corporate_events' / 's14lib.py', ('disp_chains', 'make_signal_disp'))
o2 = _segs(AG / 's2_surge_strict_details' / 's2lib.py', ('block_from',))
me = _segs(Path(__file__), ('disp_chains', 'make_signal_disp', 'block_from'))
ACC['A1_copy'] = dict(disp_chains=o14['disp_chains'] == me['disp_chains'], make_signal_disp=o14['make_signal_disp'] == me['make_signal_disp'],
                      block_from=o2['block_from'] == me['block_from'])
ACC['A1_copy']['ok'] = all(ACC['A1_copy'].values())
log('A1 copy', ACC['A1_copy']); assert ACC['A1_copy']['ok'], '原 S14 函式副本與原檔不同'

# ================================================================ 名單與鏈
b = DISP_CSV.read_bytes(); assert hashlib.sha256(b).hexdigest() == DISP_SHA, '處置名單 sha256 不符'
DT = pd.read_csv(DISP_CSV, dtype={'code': str})
for c in ('announce', 'start', 'end'):
    DT[c] = pd.to_datetime(DT[c])
assert not DT.duplicated(['code', 'start']).any(), '(code, start) 不唯一'
CHF = {'first': disp_chains(P, DT, 'first'), 'all': disp_chains(P, DT, 'all')}
iv = IDX.values
D_ = DT[DT['code'].isin(set(P.COLS))].copy()
D_['s_row'] = np.searchsorted(iv, D_['start'].values.astype('datetime64[ns]'), side='left')
D_['e_row'] = np.searchsorted(iv, D_['end'].values.astype('datetime64[ns]'), side='right') - 1
E0MAP = {(r.code, r.start): int(r.e_row) for r in D_.itertuples()}


def chains_check(ch, entry):
    """獨立重寫的鏈（numpy 迴圈），核對 e_row、n_ext，並記錄每次延長的公告日 ≤ 併入前的預定最後一天。"""
    Dv = D_[(D_['s_row'] >= 1) & (D_['s_row'] < P.T) & (D_['e_row'] >= D_['s_row'])].sort_values(['code', 'start', 'ordr'])
    exp = {}; merges = 0; merge_bad = 0
    for code, g in Dv.groupby('code', sort=False):
        ann = g['announce'].to_numpy(); er = g['e_row'].to_numpy(); kd = g['kind'].to_numpy(); nt = g['nth'].to_numpy(); st_ = g['start'].to_numpy()
        i = 0; n = len(g)
        while i < n:
            if kd[i] != 'regular' or (entry == 'first' and nt[i] != 1):
                i += 1; continue
            e = int(er[i]); m = 0; jx = i + 1
            while jx < n and ann[jx] <= iv[e]:
                merges += 1
                if not (ann[jx] <= iv[e]):
                    merge_bad += 1
                e = max(e, int(er[jx])); m += 1; jx += 1
            exp[(code, pd.Timestamp(st_[i]))] = (e, m)
            i = jx
    got = {(r.code, pd.Timestamp(r.start0)): (int(r.e_row), int(r.n_ext)) for r in ch.itertuples()}
    return dict(same=bool(exp == got), n=len(got), merges=int(merges), merge_bad=int(merge_bad))


ACC['A1_chains'] = {e: chains_check(CHF[e], e) for e in ('first', 'all')}
log('A1 chains', ACC['A1_chains']); assert all(v['same'] and v['merge_bad'] == 0 for v in ACC['A1_chains'].values())
for e in ('first', 'all'):
    ch = CHF[e]
    ch['e0'] = [E0MAP[(c, s)] for c, s in zip(ch['code'], ch['start0'])]
    assert (ch['e0'] <= ch['e_row']).all()
    assert int((ch['e0'] == ch['e_row']).sum()) == int((ch['n_ext'] == 0).sum()) + int(((ch['n_ext'] > 0) & (ch['e0'] == ch['e_row'])).sum())
ACC['A1_e0'] = {e: dict(e0_le_e=bool((CHF[e]['e0'] <= CHF[e]['e_row']).all()), n_e0_eq_e=int((CHF[e]['e0'] == CHF[e]['e_row']).sum()),
                        n_no_ext=int((CHF[e]['n_ext'] == 0).sum()), n_ext_but_same_end=int(((CHF[e]['n_ext'] > 0) & (CHF[e]['e0'] == CHF[e]['e_row'])).sum()))
                for e in ('first', 'all')}
log('A1 e0', ACC['A1_e0'])
R_MAIN = int(np.searchsorted(iv, np.datetime64('2011-01-01'), side='left')); assert str(IDX[R_MAIN].date()) == '2011-01-03'
R_08 = P.t0 + 1; assert str(IDX[R_08].date()) == '2008-01-03'
EV = {}
for ev, r0 in (('main', R_MAIN), ('08', R_08)):
    for e, nm in (('first', 'D'), ('all', 'DA')):
        ch = CHF[e][CHF[e]['s_row'] >= r0].reset_index(drop=True)
        assert (ch['announce0'].to_numpy() < IDX[ch['s_row'].to_numpy()]).all(), '公告日不早於進場日'
        EV[(ev, nm)] = ch
        chn = ch.copy(); chn['e_row'] = chn['e0']
        EV[(ev, nm + 'n')] = chn
ACC['A1_pit'] = dict(all_announce_before_entry=True, n_chains={f'{a}|{b}': int(len(v)) for (a, b), v in EV.items()})
ADV20 = pd.DataFrame(np.nan_to_num(P.AMT)).rolling(20, min_periods=20).mean().to_numpy()
XS = ('D', 'DA', 'Dn', 'DAn')
CM = {'D': 'C', 'DA': 'CA', 'Dn': 'Cn', 'DAn': 'CAn'}
CELLS = ['E0', 'D', 'DA', 'Dn', 'DAn', 'C', 'CA', 'Cn', 'CAn', 'C0']


def signals(ev, s):
    out = {}
    bad = 0
    for x in XS:
        ch = EV[(ev, x)]
        S = make_signal_disp(P, U, ch, shift=s, adv20=ADV20)
        kk = set(zip((ch['k'] + s).tolist(), ch['j'].tolist()))
        r_, c_ = np.nonzero(S['sig'])
        for t, j in zip(r_, c_):
            if (int(t), int(j)) not in kk or not U[t, j]:
                bad += 1
        out[x] = S
    return out, bad


SG = {s: T._signal(P, U, RT, s, None)[0] for s in SHIFTS}


def sim(S, cap, version='v3', cost='strict', block=None, H=None):
    T._set_version(version)
    return T.simulate_lt(P, S, U, cost=COST[cost], capital=cap, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10, ndiv=None, idle='e50',
                         H=H, block=block)


# ---------------------------------------------------------------- 區間
bench = T.bench_nav()
BI = bench.index


def _b(a, b_):
    d0, w0, w1 = LB._bounds(BI, a, b_)
    return (d0, w1)


WD = {'TR': _b('2011-01', '2018-12'), 'VA': _b('2019-01', '2026-10'), 'FULL': _b('2011-01', '2026-10'), 'VA1': _b('2019-01', '2023-12'), 'VA2': _b('2024-01', '2026-10'),
      'A1115': _b('2011-01', '2015-06'), 'B1518': _b('2015-07', '2018-12'), 'O1526': _b('2015-07', '2026-10'),
      'TR08': (BI[0], _b('2008-01', '2018-12')[1]), 'FULL08': (BI[0], _b('2008-01', '2026-10')[1])}
i0 = BI.get_loc(WD['FULL'][0]); iE = len(BI) - 1; im = (i0 + iE) // 2
WD['H1'] = (BI[i0], BI[im]); WD['H2'] = (BI[im], BI[iE])
BEARK = list(LB.BEARS)
MAIN_BEARS = [k for k in BEARK if k != '2008']


def win(nav, d0, d1):
    s = nav.loc[d0:d1]; r = s.pct_change().iloc[1:]
    n = len(r); g = float((1 + r).prod())
    yrs = (s.index[-1] - s.index[0]).days / 365.25
    return dict(CAGR=g ** (245 / n) - 1, CAGR_cal=float((s.iloc[-1] / s.iloc[0]) ** (1 / yrs) - 1), maxDD=float((s / s.cummax() - 1).min()))


def full_underwater(nav, a, b_):
    seg = nav.loc[a:b_]; dd = seg / seg.cummax() - 1; tr_ = dd.idxmin()
    pk_val = nav.loc[:tr_].max(); pk = nav.loc[:tr_].idxmax()
    after = nav.loc[pk:]; rec = after[after >= pk_val]; rec = rec[rec.index > pk]
    end = rec.index[0] if len(rec) else nav.index[-1]
    w = nav.loc[pk:end]; trough = w.idxmin()
    return dict(peak=str(pk.date()), trough=str(trough.date()), recovered=(str(rec.index[0].date()) if len(rec) else None), depth=float(w.min() / pk_val - 1))


def metrics(nav, uw=False):
    o = {w: win(nav, a, b_) for w, (a, b_) in WD.items()}
    o['bears'] = {k: float(v['mdd']) for k, v in LB.bears(nav).items()}
    if uw:
        o['uw'] = {k: full_underwater(nav, a, b_) for k, (a, b_) in LB.BEARS.items()}
    o['final'] = float(nav.iloc[-1])
    return o


BM = metrics(bench, uw=True)

# ---------------------------------------------------------------- A0／A0c
r2 = lambda x: np.round(np.asarray(x, float), 2)
A0 = {}; BASE_MAIN = {}
for ver, cst in (('v3', 'strict'), ('v3', 'x2'), ('v2', 'strict')):
    nav, lg, st = sim(SG[0], 1e6, ver, cst)
    bb = LB.load_base(ver, cst)
    same_idx = bool(nav.index.equals(bb.index))
    d = float(np.abs(r2(nav.values) - r2(bb['navC'].values)).max()) if same_idx else float('nan')
    m = nav.index >= IDX[R_MAIN]
    d11 = float(np.abs(r2(nav.values[m]) - r2(bb['navC'].values[m])).max()) if same_idx else float('nan')
    A0[f'{ver}_{cst}'] = dict(same_dates=same_idx, n=len(nav), max_abs_cents=d, max_abs_cents_from_2011=d11, n_from_2011=int(m.sum()), final=float(nav.iloc[-1]))
    BASE_MAIN[(ver, cst)] = (nav, lg, st)
tr = T.run()
A0['v3_strict']['bitwise_vs_longtool_run'] = bool(np.array_equal(tr.nav.values, BASE_MAIN[('v3', 'strict')][0].values))
A0['v3_strict']['final_rounded'] = round(A0['v3_strict']['final'], 2)
del tr; gc.collect()
ok0 = all(v['same_dates'] and v['max_abs_cents'] == 0 and v['max_abs_cents_from_2011'] == 0 for v in A0.values()) and A0['v3_strict']['bitwise_vs_longtool_run'] \
    and A0['v3_strict']['final_rounded'] == 52939143.42
ACC['A0'] = dict(**A0, ok=bool(ok0))
log('A0 ok', ok0, {k: (v['same_dates'], v['max_abs_cents'], v['max_abs_cents_from_2011']) for k, v in A0.items()})
assert ok0, 'A0 原版≠基底'
nb0 = BASE_MAIN[('v3', 'strict')][0]
a0c = {}
for w, (a, b_) in (('TR', ('2011-01', '2018-12')), ('VA', ('2019-01', '2026-10')), ('FULL', ('2011-01', '2026-10'))):
    x = LB.window(nb0, a, b_); y = win(nb0, *WD[w])
    a0c[w] = dict(dCAGR=abs(x['CAGR'] - y['CAGR']), dMDD=abs(x['maxDD'] - y['maxDD']))
ACC['A0c'] = dict(**a0c, ok=bool(all(v['dCAGR'] < 1e-12 and v['dMDD'] < 1e-12 for v in a0c.values())))
log('A0c', ACC['A0c']); assert ACC['A0c']['ok']
SIGBAD = {}
for ev in ('main', '08'):
    for s in SHIFTS:
        _, bad = signals(ev, s); SIGBAD[f'{ev}|+{s}'] = bad
ACC['A1_signal_violations'] = SIGBAD
log('A1 signal violations', SIGBAD); assert all(v == 0 for v in SIGBAD.values())
cnt = {}
for (ev, x), ch in EV.items():
    elig = np.array([bool(U[k, j]) for k, j in zip(ch['k'], ch['j'])]) if len(ch) else np.zeros(0, bool)
    yr = pd.Series(elig.astype(int), index=IDX[ch['s_row'].to_numpy()].year)
    cnt[f'{ev}|{x}'] = dict(n_chains=int(len(ch)), n_eligible=int(elig.sum()), n_extended=int((ch['n_ext'] > 0).sum()), n_extended_eligible=int(((ch['n_ext'] > 0).to_numpy() & elig).sum()),
                            eligible_by_year={int(k): int(v) for k, v in yr.groupby(level=0).sum().items()},
                            chains_by_year={int(k): int(v) for k, v in pd.Series(1, index=IDX[ch['s_row'].to_numpy()].year).groupby(level=0).sum().items()},
                            hold_days_median=float(np.median(ch['e_row'] - ch['s_row'] + 1)) if len(ch) else None)
log('chain counts', {k: (v['n_chains'], v['n_eligible'], v['n_extended']) for k, v in cnt.items()})
if DRY:
    log('DRY eligible by year main|D', cnt['main|D']['eligible_by_year'])
    log('DRY eligible by year 08|D (2008-2010)', {k: v for k, v in cnt['08|D']['eligible_by_year'].items() if k <= 2010})
    log('DRY done (no event-leg account simulated)')
    LOG.close(); sys.exit(0)

# ================================================================ A1b 空事件腿
S_empty = make_signal_disp(P, U, EV[('main', 'D')].iloc[:0], 0, ADV20)
ne, le, _ = sim(S_empty, 1e6)
rr = ne.pct_change().to_numpy(); rb = bench.pct_change().to_numpy()
ACC['A1b'] = dict(n_trades=int(len(le)), max_abs_ret_diff_from_day3=float(np.nanmax(np.abs(rr[2:] - rb[2:]))))
ACC['A1b']['ok'] = bool(ACC['A1b']['n_trades'] == 0 and ACC['A1b']['max_abs_ret_diff_from_day3'] < 1e-12)
log('A1b', ACC['A1b']); assert ACC['A1b']['ok']
del ne, le, S_empty


def check_trades(lg, ch, s):
    m = {(int(r.j), int(r.s_row) + s): int(r.e_row) + s for r in ch.itertuples()}
    bad = defer = 0
    for r in lg.itertuples():
        e = m.get((int(r.j), int(r.ent_t)))
        if e is None:
            bad += 1; continue
        if r.why in ('open_end', 'delist'):
            continue
        if int(r.exit_t) == e + 1:
            continue
        if int(r.exit_t) > e + 1:
            defer += 1; continue
        bad += 1
    return bad, defer


half0050 = lambda cap: cap / 2 * bench / bench.iloc[0]
KEEP = {}


def run_config(ver, cst, ev, keep=False):
    out = {c: {} for c in CELLS}; navs = {}; a3 = {}
    for s in SHIFTS:
        SX, _ = signals(ev, s)
        for cap in CAPS:
            key = f'{int(cap / 1e4)}萬|+{s}'
            e_f = sim(SG[s], cap, ver, cst); e_h = sim(SG[s], cap / 2, ver, cst)
            nv = {'E0': e_f[0], 'C0': e_h[0] + half0050(cap)}
            runs = {'E0': e_f, 'E0h': e_h}
            for x in XS:
                f_ = sim(SX[x], cap, ver, cst); h_ = sim(SX[x], cap / 2, ver, cst)
                bad, defer = check_trades(f_[1], EV[(ev, x)], s); bad2, defer2 = check_trades(h_[1], EV[(ev, x)], s)
                a3[f'{key}|{x}'] = dict(bad=bad + bad2, deferred_full=defer, deferred_half=defer2)
                assert bad + bad2 == 0, ('A3 失敗', ver, cst, ev, key, x, bad, bad2)
                nv[x] = f_[0]; nv[CM[x]] = e_h[0] + h_[0]
                runs[x] = f_; runs[x + 'h'] = h_
            for c in CELLS:
                out[c][key] = metrics(nv[c], uw=(keep and key == '100萬|+0'))
                out[c][key]['n_trades'] = int(len(runs[c][1])) if c in runs else None
            for x in XS:
                out[x][key]['engine'] = {k: int(runs[x][2][k]) for k in ('n_buy', 'blk_limup', 'blk_cap', 'blk_lot', 'blk_min', 'blk_nocash', 'noslot', 'sell_defer_limdn', 'sell_defer_noopen', 'sell_partial_cap')}
                out[x][key]['avg_npos'] = float(runs[x][2]['avg_npos'])
            if keep:
                for c in CELLS:
                    navs[f'{c}|{key}'] = nv[c]
                if key in ('100萬|+0', '200萬|+0'):
                    KEEP[key] = runs
            del nv, runs
        gc.collect()
        log(ver, cst, ev, 'shift', s, 'done')
    return out, navs, a3


def paired(out, a, b_, w):
    keys = list(out['E0'])
    A = np.array([out[a][k][w]['CAGR'] for k in keys])
    Bv = np.array([BM[w]['CAGR']] * len(keys)) if b_ == '0050' else np.array([out[b_][k][w]['CAGR'] for k in keys])
    d = (A - Bv) * 100
    return dict(npos=int((d > 1e-9).sum()), med=float(np.median(d)), min=float(d.min()), max=float(d.max()),
                medA=float(np.median(A) * 100), medB=float(np.median(Bv) * 100), med_minus_med=float((np.median(A) - np.median(Bv)) * 100))


def paired_mdd(out, a, b_, w):
    keys = list(out['E0'])
    A = np.array([out[a][k][w]['maxDD'] for k in keys])
    Bv = np.array([BM[w]['maxDD']] * len(keys)) if b_ == '0050' else np.array([out[b_][k][w]['maxDD'] for k in keys])
    d = (A - Bv) * 100
    return dict(n_shallower=int((d > 1e-9).sum()), med=float(np.median(d)), medA=float(np.median(A) * 100), medB=float(np.median(Bv) * 100))


def paired_bear(out, a, b_, seg):
    keys = list(out['E0'])
    A = np.array([out[a][k]['bears'][seg] for k in keys])
    Bv = np.array([BM['bears'][seg]] * len(keys)) if b_ == '0050' else np.array([out[b_][k]['bears'][seg] for k in keys])
    d = (A - Bv) * 100
    ns = int((d > 1e-9).sum()); md = float(np.median(d))
    return dict(n_shallower=ns, med=md, medA=float(np.median(A) * 100), medB=float(np.median(Bv) * 100),
                cls='較抗跌' if (ns >= 15 and md >= 0.5) else ('較深' if ns <= 5 else '差不多'))


def judge(out, ev='main'):
    TRk = 'TR' if ev == 'main' else 'TR08'; FUk = 'FULL' if ev == 'main' else 'FULL08'
    J = dict(Q1={}, Q2={}, pairs={}, bears={}, select=None)
    bva = BM['VA']['CAGR']
    for x in XS:
        keys = list(out[x]); a = np.array([out[x][k]['VA']['CAGR'] for k in keys])
        med = float(np.median(a)); nab = int((a > bva + 1e-11).sum())
        fd = out[x]['100萬|+0'][FUk]['CAGR'] - BM[FUk]['CAGR']
        v = '贏 0050' if (med > bva and nab >= 15 and fd > 0) else ('輸 0050' if (med < bva and nab <= 5) else '不確定')
        J['Q1'][x] = dict(verdict=v, VA_median=med, n_above=nab, bench_VA=bva, main_full_diff_pp=fd * 100, VA_min=float(a.min()), VA_max=float(a.max()))
    for x in XS:
        c = CM[x]
        p = paired(out, c, 'C0', 'VA'); p1 = paired(out, c, 'C0', 'VA1'); p2 = paired(out, c, 'C0', 'VA2')
        if p['npos'] >= 15:
            v = '有補充價值' if (p1['med'] > 1e-9 and p2['med'] > 1e-9) else '有補充價值，但只靠一段'
        elif p['npos'] <= 5:
            v = '沒有補充價值'
        else:
            v = '不確定'
        ptr = paired(out, c, 'C0', TRk)
        J['Q2'][c] = dict(verdict=v, VA=p, VA1=p1, VA2=p2, TR=ptr, FULL=paired(out, c, 'C0', FUk),
                          edge=[nm for nm, val in (('VA1', p1['med']), ('VA2', p2['med'])) if abs(val) < 0.005])
    for a, b_ in (('C', 'C0'), ('CA', 'C0'), ('Cn', 'C0'), ('CAn', 'C0'), ('C', 'E0'), ('Cn', 'E0'), ('C0', 'E0'), ('D', '0050'), ('DA', '0050'), ('Dn', '0050'),
                  ('DAn', '0050'), ('DA', 'D'), ('Dn', 'D'), ('C', 'Cn'), ('E0', '0050')):
        J['pairs'][f'{a}-{b_}'] = {w: paired(out, a, b_, w) for w in (TRk, 'VA', FUk, 'VA1', 'VA2', 'A1115', 'B1518')}
        J['pairs'][f'{a}-{b_}']['mdd'] = {w: paired_mdd(out, a, b_, w) for w in (TRk, 'VA', FUk)}
    segs = BEARK if ev == '08' else MAIN_BEARS
    for a, b_ in (('C', 'C0'), ('Cn', 'C0'), ('CA', 'C0'), ('CAn', 'C0'), ('D', '0050'), ('Dn', '0050'), ('C', 'E0')):
        J['bears'][f'{a}-{b_}'] = {sg: paired_bear(out, a, b_, sg) for sg in segs}
    elig = [c for c in ('C', 'CA', 'Cn', 'CAn') if J['Q2'][c]['TR']['npos'] >= 15 and J['Q2'][c]['TR']['med'] > 1e-9]
    if elig:
        sel = max(elig, key=lambda c: (J['Q2'][c]['TR']['med'], -('C', 'CA', 'Cn', 'CAn').index(c)))
        J['select'] = dict(eligible=elig, selected=sel, valid_verdict=J['Q2'][sel]['verdict'])
    else:
        J['select'] = dict(eligible=[], selected=None, valid_verdict='訓練段無合格格，不通過')
    J['select']['TR_table'] = {c: dict(npos=J['Q2'][c]['TR']['npos'], med=J['Q2'][c]['TR']['med']) for c in ('C', 'CA', 'Cn', 'CAn')}
    return J


RES = dict(task='LONG-S14', n_trials=N_TRIALS, n_trials_note='4,382（ledger 最新 LONG-TIMING）＋8（D、DA、C、CA、Dn、DAn、Cn、CAn）；E0 逐位等於基底屬驗收格，C0 照原題不計；LONG-S104、LONG-S20 進行中未入帳',
           sha=dict(PREREG=sha(HERE / 'PREREG.txt'), code=sha(HERE / 'run_long_s14.py'), longtool=sha(AG / 'long_tool' / 'longtool.py'), longlib=sha(AG / 'long_base_v3' / 'longlib.py'),
                    s14lib=sha(AG / 's14_corporate_events' / 's14lib.py'), disp=DISP_SHA, tsd_disposal=sha(TSD_CSV), engine=T.SRC_SHA),
           windows={k: [str(a.date()), str(b_.date())] for k, (a, b_) in WD.items()}, bears_def=LB.BEARS, chain_counts=cnt, bench_0050=BM)
OUTS = {}; JUDGE = {}; A3 = {}
for ver, cst, ev in (('v3', 'strict', 'main'), ('v3', 'x125', 'main'), ('v3', 'x2', 'main'), ('v2', 'strict', 'main'), ('v3', 'strict', '08')):
    key = f'{ver}_{cst}_{ev}'
    out, navs, a3 = run_config(ver, cst, ev, keep=(key == 'v3_strict_main'))
    A3[key] = dict(bad=int(sum(v['bad'] for v in a3.values())), deferred=int(sum(v['deferred_full'] + v['deferred_half'] for v in a3.values())))
    if key == 'v3_strict_main':
        NAVP = navs
        rv = json.loads((AG / 's75_continuous_2008_2026' / 'v3_2026-11-25_limit7' / 'results_v3.json').read_text())['versions']['V_BRIDGE']['paths']
        rel = max(abs(out['E0'][k]['final'] / rv[k]['final_nav'] - 1) for k in out['E0'])
        ACC['A0b'] = dict(max_rel=float(rel), ok=bool(rel < 1e-9)); log('A0b', ACC['A0b']); assert ACC['A0b']['ok']
        A3['v3_strict_main_detail'] = a3
    J = judge(out, ev)
    OUTS[key] = out; JUDGE[key] = J
    log(key, 'Q1', {x: (v['verdict'], round(v['VA_median'] * 100, 2), v['n_above']) for x, v in J['Q1'].items()},
        'Q2', {c: (v['verdict'], v['VA']['npos'], round(v['VA']['med'], 2), round(v['VA1']['med'], 2), round(v['VA2']['med'], 2)) for c, v in J['Q2'].items()},
        'select', J['select']['selected'], J['select']['valid_verdict'])
ACC['A3'] = A3
RES['judge'] = JUDGE
J0 = JUDGE['v3_strict_main']
vC = J0['Q2']['C']['verdict']; vCn = J0['Q2']['Cn']['verdict']; vS = J0['select']['valid_verdict']
RES['verdict'] = dict(
    frozen_C=vC, Cn=vCn, train_select=J0['select'], D_vs_0050=J0['Q1']['D']['verdict'], Dn_vs_0050=J0['Q1']['Dn']['verdict'],
    xq=('可以加（紙上追蹤＋XQ 測；不直接改現行預設）' if vC == '有補充價值' else '不建議加進現行策略') + ('；靠延長撐住、不穩健' if (vC == '有補充價值' and vCn != '有補充價值') else ''),
    overall=('長期通過：值得獨立複製（不改預設）' if (vC == '有補充價值' and vCn == '有補充價值' and vS == '有補充價值') else '不通過：長期維持原結論，不加進現行策略'))
log('VERDICT', RES['verdict'])

# ================================================================ 主路徑詳細（v3 嚴、主口徑、100 萬、位移 0）
R1 = KEEP['100萬|+0']
NV = {'E0': R1['E0'][0], 'C0': R1['E0h'][0] + half0050(1e6)}
for x in XS:
    NV[x] = R1[x][0]; NV[CM[x]] = R1['E0h'][0] + R1[x + 'h'][0]
assert np.allclose(NV['C'].to_numpy(), (R1['E0h'][0] + R1['Dh'][0]).to_numpy(), atol=1.0)
assert np.allclose((NV['C0'] - R1['E0h'][0]).to_numpy(), (5e5 * bench / bench.iloc[0]).to_numpy(), atol=1e-6)
ACC['A2'] = dict(ok=True)
for c in CELLS:
    assert np.array_equal(NV[c].values, NAVP[f'{c}|100萬|+0'].values)
LGS = {'E0': R1['E0'][1], 'C0': R1['E0h'][1]}
for x in XS:
    LGS[x] = R1[x][1]; LGS[CM[x]] = pd.concat([R1['E0h'][1].assign(sleeve='E0'), R1[x + 'h'][1].assign(sleeve=x)], ignore_index=True)
MAIN = {}
X2 = OUTS['v3_x2_main']
for c in CELLS:
    n = NV[c]; m = OUTS['v3_strict_main'][c]['100萬|+0']
    blk, top = block_from(LGS[c], 5)
    if c in ('E0',) + XS:
        S = SG[0] if c == 'E0' else signals('main', 0)[0][c]
        nbk = sim(S, 1e6, block=blk)[0]
    elif c == 'C0':
        nbk = sim(SG[0], 5e5, block=blk)[0] + half0050(1e6)
    else:
        x = [k for k, v in CM.items() if v == c][0]
        nbk = sim(SG[0], 5e5, block=blk)[0] + sim(signals('main', 0)[0][x], 5e5, block=blk)[0]
    mb = {w: win(nbk, *WD[w]) for w in ('VA', 'FULL')}
    mx = X2[c]['100萬|+0']
    chk = dict(VA=m['VA']['CAGR'] > BM['VA']['CAGR'], FULL=m['FULL']['CAGR'] > BM['FULL']['CAGR'],
               x2_VA=mx['VA']['CAGR'] > BM['VA']['CAGR'], x2_FULL=mx['FULL']['CAGR'] > BM['FULL']['CAGR'],
               blk5_VA=mb['VA']['CAGR'] > BM['VA']['CAGR'], blk5_FULL=mb['FULL']['CAGR'] > BM['FULL']['CAGR'],
               H1=m['H1']['CAGR'] > BM['H1']['CAGR'], H2=m['H2']['CAGR'] > BM['H2']['CAGR'])
    chk = {k: bool(v) for k, v in chk.items()}
    cls = '值得上XQ測' if all(chk.values()) else ('不值得' if not (chk['VA'] or chk['FULL']) else '有條件')
    rep = {w: LB.window(n, *(('2011-01', '2018-12') if w == 'TR' else ('2019-01', '2026-10') if w == 'VA' else ('2011-01', '2026-10')), N_TRIALS) for w in ('TR', 'VA', 'FULL')}
    MAIN[c] = dict(metrics=m, costx2={w: mx[w] for w in ('VA', 'FULL')}, block5=mb, block5_top=[dict(code=y.code, sleeve=getattr(y, 'sleeve', c), ent=str(pd.Timestamp(y.ent_date).date()),
                                                                                                    exit=str(pd.Timestamp(y.exit_date).date()), ret=float(y.ret), pnl=float(y.pnl)) for y in top.itertuples()],
                   checks=chk, cls=cls, fails=[k for k, v in chk.items() if not v],
                   dsr_sharpe={w: dict(sharpe=rep[w]['sharpe'], dsr=rep[w]['dsr'], calmar=rep[w]['calmar']) for w in rep}, yearly=LB.yearly(n.loc[WD['FULL'][0]:]))
    del nbk
RES['main'] = MAIN
RES['main_bench_yearly'] = LB.yearly(bench.loc[WD['FULL'][0]:])
log('main 8 checks', {c: (MAIN[c]['cls'], MAIN[c]['fails']) for c in CELLS})

# 相關
mr = lambda n: n.loc[WD['FULL'][0]:].groupby(n.loc[WD['FULL'][0]:].index.to_period('M')).last().pct_change().dropna()
bm = mr(bench)
RES['correlation'] = {f'{x}_E0_month_excess_FULL': float(np.corrcoef((mr(NV[x]) - bm).values, (mr(NV['E0']) - bm).values)[0, 1]) for x in XS}

# ---------------------------------------------------------------- 集中度
chmap = {x: {(int(r.j), int(r.s_row)): (int(r.n_ext), str(pd.Timestamp(r.announce0).date())) for r in EV[('main', x)].itertuples()} for x in XS}


def conc(x):
    lg = LGS[x].copy()
    lg['ext'] = [chmap[x].get((int(a), int(b_)), (np.nan,))[0] for a, b_ in zip(lg['j'], lg['ent_t'])]
    gain = float(NV[x].iloc[-1] - NV[x].loc[WD['FULL'][0]])
    cl = lg[lg['why'] != 'open_end']
    yr = lg.groupby(pd.to_datetime(lg['exit_date']).dt.year)['pnl'].agg(['sum', 'count'])
    tot = float(lg['pnl'].sum())
    top = cl.sort_values('pnl', ascending=False)
    e1 = lg[lg['ext'] > 0]; e0 = lg[lg['ext'] == 0]
    return dict(n_trades=int(len(lg)), n_closed=int(len(cl)), win_rate=float((cl['ret'] > 0).mean()), mean_ret=float(cl['ret'].mean()), median_hold=float(cl['hold_days'].median()),
                pnl_total=tot, nav_gain_FULL=gain, top5_share_of_gain=float(top.head(5)['pnl'].sum() / gain), top10_share_of_gain=float(top.head(10)['pnl'].sum() / gain),
                top5=[dict(code=r.code, ent=str(pd.Timestamp(r.ent_date).date()), exit=str(pd.Timestamp(r.exit_date).date()), ret=float(r.ret), pnl=float(r.pnl), ext=int(r.ext)) for r in top.head(5).itertuples()],
                pnl_by_exit_year={int(k): dict(pnl=float(v['sum']), share=float(v['sum'] / tot) if tot else None, n=int(v['count'])) for k, v in yr.iterrows()},
                extended=dict(n=int(len(e1)), mean_ret=float(e1['ret'].mean()) if len(e1) else None, pnl=float(e1['pnl'].sum()), share=float(e1['pnl'].sum() / tot) if tot else None),
                not_extended=dict(n=int(len(e0)), mean_ret=float(e0['ret'].mean()) if len(e0) else None, pnl=float(e0['pnl'].sum()), share=float(e0['pnl'].sum() / tot) if tot else None),
                n_distinct_codes=int(lg['code'].nunique()))


CONC = {x: conc(x) for x in XS}
ld = {}
for c in ('C', 'Cn', 'CA', 'CAn'):
    x = (np.log(NV[c]) - np.log(NV['C0'])).diff().loc[WD['FULL'][0]:].iloc[1:]
    y = x.groupby(x.index.year).sum() * 100
    best = int(y.idxmax())
    x2 = x.copy(); x2[x2.index.year == best] = 0.0
    alt = NV['C0'].loc[WD['FULL'][0]:] * np.exp(np.r_[0.0, x2.cumsum().values])
    ld[c] = dict(by_year_pp={int(k): float(v) for k, v in y.items()}, n_years_pos=int((y > 0).sum()), n_years_neg=int((y < 0).sum()),
                 years_pos=[int(k) for k in y.index[y > 0]], best_year=best, best_year_pp=float(y.max()), total_pp=float(y.sum()),
                 drop_best_FULL_diff_pp=(win(alt, *WD['FULL'])['CAGR'] - win(NV['C0'], *WD['FULL'])['CAGR']) * 100,
                 drop_best_VA_diff_pp=(win(alt, *WD['VA'])['CAGR'] - win(NV['C0'], *WD['VA'])['CAGR']) * 100)
CONC['C_minus_C0_main'] = ld
# 20 條：拿掉各自最好一年後的 VA 差
dropb = {}
for c in ('C', 'Cn'):
    arr = []
    for key in OUTS['v3_strict_main']['E0']:
        x = (np.log(NAVP[f'{c}|{key}']) - np.log(NAVP[f'C0|{key}'])).diff().loc[WD['FULL'][0]:].iloc[1:]
        y = x.groupby(x.index.year).sum(); best = int(y.idxmax())
        x2 = x.copy(); x2[x2.index.year == best] = 0.0
        c0 = NAVP[f'C0|{key}'].loc[WD['FULL'][0]:]
        alt = c0 * np.exp(np.r_[0.0, x2.cumsum().values])
        arr.append(dict(path=key, best_year=best, VA_diff_pp=(win(alt, *WD['VA'])['CAGR'] - win(c0, *WD['VA'])['CAGR']) * 100,
                        FULL_diff_pp=(win(alt, *WD['FULL'])['CAGR'] - win(c0, *WD['FULL'])['CAGR']) * 100))
    v = np.array([a['VA_diff_pp'] for a in arr])
    dropb[c] = dict(rows=arr, VA_median=float(np.median(v)), VA_npos=int((v > 1e-9).sum()), best_year_counts=pd.Series([a['best_year'] for a in arr]).value_counts().to_dict())
CONC['drop_best_year_paths'] = dropb
RES['concentration'] = CONC
log('concentration', {x: (CONC[x]['n_trades'], round(CONC[x]['top5_share_of_gain'], 3), CONC[x]['extended']['n'], round(CONC[x]['extended']['share'] or 0, 3)) for x in XS},
    {c: (v['n_years_pos'], v['n_years_neg'], v['best_year']) for c, v in ld.items()})

# ---------------------------------------------------------------- 流動性
liq = {}
for key in ('100萬|+0', '200萬|+0'):
    for x in ('D', 'DA', 'Dn'):
        lg = KEEP[key][x][1]; st = KEEP[key][x][2]
        val = (lg['shares'] * 0 + lg['cost']).to_numpy()
        amt = P.AMT[lg['ent_t'].to_numpy().astype(int), lg['j'].to_numpy().astype(int)]
        share_amt = val / np.where(np.isfinite(amt) & (amt > 0), amt, np.nan)
        liq[f'{key}|{x}'] = dict(n=int(len(lg)), ge10lots=int((lg['shares'] >= 10000).sum()), ge30lots=int((lg['shares'] >= 30000).sum()),
                                 pnl_ge10=float(lg.loc[lg['shares'] >= 10000, 'pnl'].sum()), pnl_ge30=float(lg.loc[lg['shares'] >= 30000, 'pnl'].sum()),
                                 ge30_by_year={int(k): int(v) for k, v in lg.loc[lg['shares'] >= 30000].groupby(pd.to_datetime(lg.loc[lg['shares'] >= 30000, 'ent_date']).dt.year).size().items()},
                                 buy_value_over_day_amt=dict(p50=float(np.nanmedian(share_amt)), p90=float(np.nanpercentile(share_amt, 90)), max=float(np.nanmax(share_amt))),
                                 engine={k: int(st[k]) for k in ('n_buy', 'blk_limup', 'blk_cap', 'blk_lot', 'blk_min', 'blk_nocash', 'noslot', 'sell_defer_limdn', 'sell_defer_noopen', 'sell_partial_cap')})
RES['liquidity'] = liq
log('liquidity', {k: (v['n'], v['ge10lots'], v['ge30lots'], v['engine']['blk_limup'], v['engine']['blk_cap'], v['engine']['sell_defer_limdn']) for k, v in liq.items()})

# ---------------------------------------------------------------- 29 張上限（size 掛勾，只用當天開盤價與引擎 u）
tick = T.cslib.tick
FEE = s10lib.FEE


def size29(c):
    o = float(P.O[c.t, c.j])
    px = o * (1 + 0.5 * float(tick(o)) / o + 0.003)
    return float(min(c.u, 29000 * px * (1 + FEE)))


CAP29 = {}
for x in ('D', 'Dn'):
    S = signals('main', 0)[0][x]
    H1_ = T._Hooks(P, None, None, False, size29, None, 'v3'); f_ = sim(S, 1e6, H=H1_)
    H2_ = T._Hooks(P, None, None, False, size29, None, 'v3'); h_ = sim(S, 5e5, H=H2_)
    cn = R1['E0h'][0] + h_[0]
    CAP29[x] = dict(max_shares=int(max(f_[1]['shares'].max(), h_[1]['shares'].max())), D_VA=win(f_[0], *WD['VA'])['CAGR'], D_FULL=win(f_[0], *WD['FULL'])['CAGR'],
                    C_VA=win(cn, *WD['VA'])['CAGR'], C_FULL=win(cn, *WD['FULL'])['CAGR'],
                    C_minus_C0_VA_pp=(win(cn, *WD['VA'])['CAGR'] - win(NV['C0'], *WD['VA'])['CAGR']) * 100,
                    C_minus_C0_FULL_pp=(win(cn, *WD['FULL'])['CAGR'] - win(NV['C0'], *WD['FULL'])['CAGR']) * 100,
                    hook_warning_counts_full=dict(pd.Series([w['kind'] for w in H1_.warnings]).value_counts()) if H1_.warnings else {},
                    hook_warning_counts_half=dict(pd.Series([w['kind'] for w in H2_.warnings]).value_counts()) if H2_.warnings else {})
    CAP29[x] = {k: ({kk: int(vv) for kk, vv in v.items()} if isinstance(v, dict) else v) for k, v in CAP29[x].items()}
RES['cap29'] = CAP29
log('cap29', CAP29)

# ---------------------------------------------------------------- 事件層（不論名額、位移 0、主口徑可買鏈）
O, CF, R, REF, E50O = P.O, P.CF, P.R, P.REF, P.E50O
TAX = s10lib.TAX


def ev_layer(x):
    rows = []
    for r in EV[('main', x)].itertuples():
        k, s0, e, j = int(r.k), int(r.s_row), int(r.e_row), int(r.j)
        if not U[k, j]:
            continue
        xr = e + 1
        o_in = O[s0, j]
        if not (np.isfinite(o_in) and o_in > 0) or o_in >= P.LIMUP[s0, j] - 1e-9:
            rows.append(dict(year=int(IDX[s0].year), month=str(IDX[s0].to_period('M')), status='limup_or_noopen')); continue
        if xr >= P.T or not (np.isfinite(O[xr, j]) and O[xr, j] > 0):
            rows.append(dict(year=int(IDX[s0].year), month=str(IDX[s0].to_period('M')), status='no_exit_open')); continue
        g = CF[s0, j] / o_in * float(np.prod(1 + np.nan_to_num(R[s0 + 1:xr, j]))) * O[xr, j] / REF[xr, j]
        o_out = O[xr, j]
        cb = 0.5 * float(tick(o_in)) / o_in + 0.003 + FEE; cs = 0.5 * float(tick(o_out)) / o_out + 0.003 + FEE + TAX
        net = g * (1 - cs) / (1 + cb) - 1
        b50 = E50O[xr] / E50O[s0] - 1
        rows.append(dict(year=int(IDX[s0].year), month=str(IDX[s0].to_period('M')), status='ok', ext=int(r.n_ext > 0), gross_ex=g - 1 - b50, net_ex=net - b50))
    df = pd.DataFrame(rows)
    ok = df[df['status'] == 'ok']

    def summ(d):
        if len(d) == 0:
            return dict(n=0)
        mm = d.groupby('month')['net_ex'].mean()
        t = float(mm.mean() / (mm.std(ddof=1) / math.sqrt(len(mm)))) if len(mm) > 1 and mm.std(ddof=1) > 0 else float('nan')
        return dict(n=int(len(d)), gross_mean=float(d['gross_ex'].mean()), net_mean=float(d['net_ex'].mean()), net_median=float(d['net_ex'].median()), t_month=t, n_months=int(len(mm)))
    grp = {'2011-2014': ok[ok.year <= 2014], '2015-2018': ok[(ok.year >= 2015) & (ok.year <= 2018)], '2019-2023': ok[(ok.year >= 2019) & (ok.year <= 2023)], '2024-': ok[ok.year >= 2024]}
    return dict(all=summ(ok), status_counts=df['status'].value_counts().to_dict(), by_period={k: summ(v) for k, v in grp.items()},
                by_year={int(y): summ(d) for y, d in ok.groupby('year')}, extended=summ(ok[ok.ext == 1]), not_extended=summ(ok[ok.ext == 0]),
                not_extended_by_period={k: summ(v[v.ext == 0]) for k, v in grp.items()})


T._set_version('v3')
RES['event_layer'] = {x: ev_layer(x) for x in ('D', 'Dn', 'DA')}
log('event layer D', {k: (v.get('n'), round(v.get('net_mean', 0) * 100, 2), round(v.get('t_month', 0), 2)) for k, v in RES['event_layer']['D']['by_period'].items()})

# ---------------------------------------------------------------- 名單交叉核對（2011 起，對 DATA_MAP 登錄的 disposal.csv.gz）
ts = pd.read_csv(TSD_CSV, dtype={'stock_id': str})
for c in ('announce_date', 'start_date', 'end_date'):
    ts[c] = pd.to_datetime(ts[c])
lo, hi = pd.Timestamp('2010-12-13'), pd.Timestamp('2026-10-20')
tsx = ts[(ts['market'] == 'twse') & (ts['sec_kind'] == '普通股') & (ts['announce_date'] >= lo) & (ts['announce_date'] <= hi)]
dsx = DT[(DT['announce'] >= lo) & (DT['announce'] <= hi)]
A_ = {(r.code, r.start): (r.announce, r.end) for r in dsx.itertuples()}
B_ = {(r.stock_id, r.start_date): (r.announce_date, r.end_date) for r in tsx.itertuples()}
common = set(A_) & set(B_)
yrA = pd.Series([k[1].year for k in A_]); yrAm = pd.Series([k[1].year for k in A_ if k in B_])
yrB = pd.Series([k[1].year for k in B_]); yrBm = pd.Series([k[1].year for k in B_ if k in A_])
RES['cross_check'] = dict(n_disp=len(A_), n_tsd=len(B_), n_common=len(common), disp_found_in_tsd=len(common) / len(A_), tsd_found_in_disp=len(common) / len(B_),
                          announce_diff=int(sum(A_[k][0] != B_[k][0] for k in common)), end_diff=int(sum(A_[k][1] != B_[k][1] for k in common)),
                          by_year={int(y): dict(disp=int((yrA == y).sum()), disp_matched=int((yrAm == y).sum()), tsd=int((yrB == y).sum()), tsd_matched=int((yrBm == y).sum()))
                                   for y in sorted(set(yrA) | set(yrB))},
                          disp_only_sample=[f'{k[0]} {k[1].date()}' for k in sorted(set(A_) - set(B_))][:30],
                          tsd_only_sample=[f'{k[0]} {k[1].date()}' for k in sorted(set(B_) - set(A_))][:30])
log('cross check', {k: v for k, v in RES['cross_check'].items() if k not in ('by_year', 'disp_only_sample', 'tsd_only_sample')})

# ---------------------------------------------------------------- 存檔
RES['acceptance'] = ACC
RES['paths'] = OUTS
RES['meta'] = dict(runtime_s=round(time.time() - T0, 1), maxrss_mb=rss_mb(), finished=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
(HERE / 'results.json').write_text(json.dumps(RES, ensure_ascii=False, indent=1, default=str))
nm = pd.DataFrame({**{c: NV[c] for c in CELLS}, 'E0_half': R1['E0h'][0], **{f'{x}_half': R1[x + 'h'][0] for x in XS}, '0050': bench})
nm.round(2).to_csv(HERE / 'nav_main.csv.gz', index_label='date')
pd.DataFrame(NAVP).round(2).to_csv(HERE / 'nav_paths_v3.csv.gz', index_label='date')
trs = []
for c in ('E0',) + XS + ('C', 'Cn'):
    x = LGS[c].copy(); x['run'] = c
    if 'sleeve' not in x:
        x['sleeve'] = c
    if c in XS:
        x['ext'] = [chmap[c].get((int(a), int(b_)), (np.nan,))[0] for a, b_ in zip(x['j'], x['ent_t'])]
    trs.append(x[['run', 'sleeve', 'code', 'sig_date', 'ent_date', 'exit_date', 'hold_days', 'shares', 'cost', 'proceeds', 'pnl', 'ret', 'why'] + (['ext'] if 'ext' in x else [])])
tr_ = pd.concat(trs, ignore_index=True)
for c in ('sig_date', 'ent_date', 'exit_date'):
    tr_[c] = pd.to_datetime(tr_[c]).dt.strftime('%Y-%m-%d')
num = tr_.select_dtypes('number').columns; tr_[num] = tr_[num].round(4)
tr_.to_csv(HERE / 'trades_main.csv.gz', index=False)
log('done', RES['meta'])
LOG.close()
