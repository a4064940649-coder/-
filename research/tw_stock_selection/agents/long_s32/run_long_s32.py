#!/usr/bin/env python3
"""LONG-S32 主程式（正式只跑一次）：S32「衛星每檔金額依波動度調整」4 候選＋1 對照（凍結格 IB60）用 longtool（2008～2026 長期引擎，long_base_v3 口徑）重跑。
規格見 PREREG.txt（sha256 在 PREREG.sha256）；程式 sha256 在 CODE.sha256。results.json 已存在就拒跑。
  python3 -I -B run_long_s32.py          正式跑（輸出寫本資料夾；run_log.txt 一律追加）
  python3 -I -B run_long_s32.py --dry    乾跑（CHECKLIST A2c）：不載入真實面板、不讀任何淨值檔、base_daily、0050；面板、引擎、0050、基底全部換成合成亂數；
                                         selector／size 掛勾與倍數計算在合成資料上實際呼叫；另在子程序 import 原 s32lib，用合成陣列逐位比對倍數函式；輸出寫 long_s32/dry/（保留不刪）。
配重改法：longtool.run(selector=…, size=…)：selector 在每個訊號列用原名單算倍數 m（{(k, j): m}），size 回傳 ctx.u × m（不改任何檔）。
權重描述：記憶體內把 longtool 的 simulate_lt 再加 2 處只讀記錄（maxw、hhi），執行期間暫時換掉 longtool.simulate_lt，跑完換回（驗收 A1、A4）。"""
import sys, json, hashlib, time, gc, resource, math, subprocess, warnings
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import numpy as np, pandas as pd

warnings.filterwarnings('ignore', category=RuntimeWarning)
H = Path(__file__).resolve().parent
AG = H.parent
DRY = '--dry' in sys.argv
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
if DRY:
    OUTDIR = H / 'dry'
    OUTDIR.mkdir(parents=True, exist_ok=True)
    if (OUTDIR / 'results.json').exists():                          # 舊乾跑輸出改名保留，不刪（run_log 追加不改名）
        n = 1
        while list(OUTDIR.glob(f'run{n}_*')):
            n += 1
        for f in list(OUTDIR.iterdir()):
            if f.is_file() and not f.name.startswith('run'):
                f.rename(OUTDIR / f'run{n}_{f.name}')
else:
    OUTDIR = H
    assert not (OUTDIR / 'results.json').exists(), 'results.json 已存在：本題只跑一次，拒絕重跑'
    assert sha(H / 'PREREG.txt') == (H / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與 PREREG.sha256 不符'
    assert sha(H / 'PREREG_AMEND1.txt') == (H / 'PREREG_AMEND1.sha256').read_text().split()[0], 'PREREG_AMEND1.txt 與 sha256 不符'
    for line in (H / 'CODE.sha256').read_text().splitlines():
        if line.strip():
            h_, f_ = line.split()[:2]
            assert sha(H / f_) == h_, f'{f_} 與 CODE.sha256 不符'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                                # noqa: E402  （import 不讀資料；面板只在 T.panel() 才載入）
from longtool import LB, K                                          # noqa: E402

t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
LOGF = open(OUTDIR / 'run_log.txt', 'a', encoding='utf-8')          # D5：一律追加


def log(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True); LOGF.write(s + '\n'); LOGF.flush()


log('=' * 100)
log(f"LONG-S32 {'乾跑' if DRY else '正式跑'} 開始 {time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime())} UTC；PREREG sha256 {sha(H / 'PREREG.txt')}；程式 sha256 {sha(__file__)}")

N_TRIALS = 4503 + 5                                                 # ledger 最新列 LONG-S49 累計 4,503 ＋ 本題 5 格（4 候選＋1 對照；現行不計）
LO, HI, BETA_FLOOR = 0.5, 1.5, 0.25
RULES = dict(IV60='inv_sig60', IVAR60='inv_var60', IB60='inv_beta60', HV3='hv3', HV3_CASH='hv3_cash')
CAND = ['IV60', 'IVAR60', 'IB60', 'HV3']
CELLS = ['CUR'] + CAND + ['HV3_CASH']
FZ = 'IB60'
SHIFTS = list(K.SHIFTS); CAPS = list(K.CAPS)
assert SHIFTS == [0, 1, 2, 3] and [int(c) for c in CAPS] == [600000, 800000, 1000000, 1500000, 2000000]
PKEY = lambda cap, s: f'{int(cap / 1e4)}萬|+{s}'
KEYS = [PKEY(cap, s) for s in SHIFTS for cap in CAPS]
MAINP = PKEY(1e6, 0)
SEGS = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'full': ('2008-01', '2026-10'),
        'A_0801_1506': ('2008-01', '2015-06'), 'B_1507_1812': ('2015-07', '2018-12'), 'C_1001_1812': ('2010-01', '2018-12'),
        'V1_1901_2312': ('2019-01', '2023-12'), 'V2_2401_2610': ('2024-01', '2026-10'),
        'O_T_1601_2112': ('2016-01', '2021-12'), 'O_V_2201_2610': ('2022-01', '2026-10')}
BEAR_KEYS = list(LB.BEARS)
VB = ('2022', '2024-07～2025-04')
TB = ('2008', '2011', '2015', '2018')
SEGDATE = {k: (pd.Period(a, 'M').to_timestamp(), pd.Period(b, 'M').to_timestamp(how='end')) for k, (a, b) in SEGS.items()}
NRUN = Counter()

# ================================================================ 特徵與倍數（逐行照原 s32lib.features／_neutral／mult_for 重寫，只留 σ60、β60）


def features(P, k, js, R50):
    js = np.asarray(js, int)
    a = P.R[max(k - 59, 1):k + 1, js]
    cnt = np.isfinite(a).sum(0)
    with np.errstate(invalid='ignore'):
        s = np.nanstd(a, axis=0, ddof=1)
    sig60 = np.where(cnt >= 40, s, np.nan)
    a = P.R[k - 59:k + 1, js]; m = R50[k - 60:k][:, None] * np.ones((1, len(js)))
    ok = np.isfinite(a) & np.isfinite(m)
    b = np.full(len(js), np.nan)
    for i in range(len(js)):
        o = ok[:, i]
        if o.sum() >= 40:
            x = m[o, i]; y = a[o, i]
            vx = x.var(ddof=1)
            if vx > 0:
                b[i] = np.cov(x, y, ddof=1)[0, 1] / vx
    return dict(sig60=sig60, beta60=b)


def neutral(q, lo=LO, hi=HI):
    n = len(q)
    if n <= 1:
        return np.ones(n)
    m = n * q / q.sum()
    fixed = np.zeros(n, bool)
    for _ in range(100):
        over = (~fixed) & (m > hi + 1e-12); under = (~fixed) & (m < lo - 1e-12)
        if not over.any() and not under.any():
            break
        m[over] = hi; m[under] = lo; fixed |= over | under
        rest = n - m[fixed].sum(); free = ~fixed
        if not free.any():
            break
        m[free] = rest * q[free] / q[free].sum()
    return m


def mult_for(rule_q, F):
    s = F['sig60']; n = len(s)
    if rule_q in ('hv3', 'hv3_cash'):
        m = np.ones(n)
        if n >= 2:
            sv = np.where(np.isfinite(s), s, np.nanmedian(s) if np.isfinite(s).any() else 0.0)
            h = int(np.ceil(n / 3))
            idx = np.argsort(-sv, kind='stable')[:h]
            m[idx] = 0.5
            if rule_q == 'hv3':
                m = neutral(m)
        return m
    if rule_q == 'inv_sig60':
        q = 1.0 / s
    elif rule_q == 'inv_var60':
        q = 1.0 / s ** 2
    elif rule_q == 'inv_beta60':
        q = 1.0 / np.maximum(F['beta60'], BETA_FLOOR)
    else:
        raise ValueError(rule_q)
    ok = np.isfinite(q) & (q > 0)
    if not ok.any():
        return np.ones(n)
    q = np.where(ok, q, np.median(q[ok]))
    return neutral(q)


# ================================================================ 引擎介面（正式＝longtool；乾跑＝合成）
LAST = {}
if not DRY:
    P, U0 = T.panel()
    R50 = P.E50[1:] / P.E50[:-1] - 1.0
    # 記錄版引擎：longtool 已替換後的原始碼 T._SRC 再加 2 處只讀記錄（同原 s32lib 的 maxw／hhi）
    _RREPL = [
        ("def simulate_lt(", "def simulate_lt_rec("),
        ("    stockfrac = np.full(T, np.nan); bser = np.full(T, np.nan); bser[t0] = B\n",
         "    stockfrac = np.full(T, np.nan); bser = np.full(T, np.nan); bser[t0] = B\n    maxw = np.full(T, np.nan); hhi = np.full(T, np.nan); nposd = np.zeros(T, np.int16)\n"),
        ("        stockfrac[t] = tot / nav[t]; bser[t] = B\n",
         "        stockfrac[t] = tot / nav[t]; bser[t] = B\n"
         "        if pos:\n"
         "            _vv = [p['v'] for p in pos.values()]\n"
         "            maxw[t] = max(_vv) / nav[t]; nposd[t] = len(_vv)\n"
         "            hhi[t] = sum((x / tot) ** 2 for x in _vv) if tot > 0 else np.nan\n"
         "        else:\n"
         "            maxw[t] = 0.0\n"),
        ("    st['navO'] = pd.Series(navO[t0:T], index=P.IDX[t0:T])\n",
         "    st['navO'] = pd.Series(navO[t0:T], index=P.IDX[t0:T])\n"
         "    st['maxw'] = pd.Series(maxw[t0:T], index=P.IDX[t0:T]); st['hhi'] = pd.Series(hhi[t0:T], index=P.IDX[t0:T]); st['nposd'] = pd.Series(nposd[t0:T], index=P.IDX[t0:T])\n"),
    ]
    _src = T._SRC
    for _a, _b in _RREPL:
        assert _src.count(_a) == 1, ('記錄版替換點不唯一或不存在', _a[:60])
        _src = _src.replace(_a, _b)
    _g = dict(T._G)
    exec(compile(_src, '<long_s32 simulate_lt_rec>', 'exec'), _g)
    SIM_REC = _g['simulate_lt_rec']
    SIM_ORIG = T.simulate_lt
    REC_SHA = hashlib.sha256(_src.encode()).hexdigest()

    def _sim_wrap(*a, **kw):
        r = SIM_REC(*a, **kw); LAST['st'] = r[2]; return r

    def use_rec(on):
        T.simulate_lt = _sim_wrap if on else SIM_ORIG

    def run_engine(selector=None, size=None, **kw):
        NRUN['run'] += 1
        LAST.clear()
        r = T.run(selector=selector, size=size, **kw)
        r.rec = LAST.get('st')
        return r

    def base_file(version, cost):
        return LB.load_base(version, cost)['navC']

    def bench_0050():
        return T.bench_nav(1e6)

    def paths20_nohook():
        NRUN['paths20_internal'] += 20
        return T.paths20()
else:
    _rng = np.random.default_rng(3232)
    _idx = pd.bdate_range('2007-01-02', '2026-10-22')
    _T, _N = len(_idx), 60
    _t0 = int(np.searchsorted(_idx.values, np.datetime64('2008-01-02')))
    _R = _rng.normal(0.0004, 0.025, (_T, _N)); _R[:40, :4] = np.nan; _R[_rng.random((_T, _N)) < 0.01] = np.nan
    _E50 = 50 * np.exp(np.cumsum(_rng.normal(0.0003, 0.012, _T)))
    P = SimpleNamespace(T=_T, N=_N, t0=_t0, IDX=_idx, COLS=np.array([f'S{i:03d}' for i in range(_N)]), R=_R, E50=_E50)
    R50 = P.E50[1:] / P.E50[:-1] - 1.0
    _SIGK = [int(x) for x in np.arange(_t0 + 70, _T - 5, 21)]
    REC_SHA = 'dry'

    def use_rec(on):
        pass

    def _seed(*a):
        return int(hashlib.md5(repr(a).encode()).hexdigest()[:8], 16)

    def _fake_nav(capital, seed, drift=0.0007):
        r = np.random.default_rng(seed)
        idx = P.IDX[P.t0:]
        return pd.Series(capital * np.cumprod(1 + r.normal(drift, 0.015, len(idx))), index=idx)

    def _fake_trades(seed, n=60):
        r = np.random.default_rng(seed + 1)
        e = r.integers(P.t0 + 70, P.T - 30, n); j = r.integers(0, P.N, n); hd = r.integers(5, 120, n)
        x = np.minimum(e + hd, P.T - 1)
        return pd.DataFrame(dict(j=j, sig_t=e - 1, ent_t=e, exit_t=x, sig_date=P.IDX[e - 1], ent_date=P.IDX[e], exit_date=P.IDX[x], code=P.COLS[j],
                                 shares=r.integers(1, 30, n) * 1000, why=['rule'] * (n - 3) + ['open_end'] * 3, pnl=r.normal(2e4, 8e4, n),
                                 ret=r.normal(0.03, 0.2, n), hold_days=hd.astype(float)))

    def _fake_ctx(k):
        r = np.random.default_rng(k)
        s = r.normal(0, 1, P.N)
        tg = list(np.argsort(-s)[:r.integers(1, 9)])
        return SimpleNamespace(P=P, k=int(k), t_exec=int(k + 1), score=s, default_targets=[int(x) for x in tg])

    def run_engine(selector=None, size=None, version='v3', cost='strict', rule='B2', shift=0, capital=1e6, **kw):
        NRUN['run'] += 1
        tag = 'nohook'; ban_tag = None
        if selector is not None:
            outs = [selector(_fake_ctx(k + shift)) for k in _SIGK]
            tag = getattr(selector, 'cell', 'sel')
            if any(o is not None for o in outs):
                ban_tag = tuple(len(o) for o in outs if o is not None)
            if size is not None:
                for k in _SIGK[:20]:
                    c = _fake_ctx(k + shift)
                    for j in c.default_targets:
                        v = size(SimpleNamespace(t=k + shift + 1, j=j, u=1e5))
                        assert np.isfinite(v) and v >= 0
            if tag == 'CUR' and ban_tag is None:
                tag = 'nohook'                                       # 乾跑中現行格合成淨值＝無掛勾合成淨值（測試驗收程式碼路徑）
        sd = _seed(tag, ban_tag, version, cost, rule, shift, capital)
        nav = _fake_nav(capital, sd)
        tj = _fake_trades(sd)
        idx = nav.index
        r = np.random.default_rng(sd + 7)
        rec = dict(maxw=pd.Series(r.uniform(0.05, 0.3, len(idx)), index=idx), hhi=pd.Series(r.uniform(0.1, 0.5, len(idx)), index=idx),
                   nposd=pd.Series(r.integers(0, 10, len(idx)), index=idx))
        return SimpleNamespace(nav=nav, trades=tj.drop(columns=['j']), trades_j=tj, stats=dict(blk_lot=int(r.integers(0, 50)), blk_min=int(r.integers(0, 50)),
                               shrunk=int(r.integers(0, 50)), n_buy=int(len(tj))),
                               hook_warning_counts=({'size_over_avail': 3} if size is not None and tag not in ('nohook', 'CUR') else {}), rec=rec,
                               meta=dict(engine_sha='dry'))

    def base_file(version, cost):
        return run_engine(version=version, cost=cost).nav.round(2)

    def bench_0050():
        return _fake_nav(1e6, 50, 0.0003)

    def paths20_nohook():
        out = {}
        for s in SHIFTS:
            for cap in CAPS:
                n = run_engine(shift=s, capital=cap).nav
                out[PKEY(cap, s)] = dict(final_nav=float(n.iloc[-1]))
        return dict(paths=out)


# ================================================================ 掛勾工廠
FCACHE = {}


def make_hooks(cell, ban=None, mlog=None):
    """每次 run 重建（有狀態：倍數表 M）。cell＝'CUR' → m≡1；ban＝{j: [(a, b)]}：執行日 t＝k＋1 ∈ [a, b] 的股票從名單拿掉（＝引擎 block）。"""
    M = {}
    rq = RULES.get(cell)

    def sel(c):
        js = [int(j) for j in c.default_targets]
        if rq is not None and js:
            key = (int(c.k), tuple(js))
            if key not in FCACHE:
                FCACHE[key] = features(P, int(c.k), js, R50)
            F = FCACHE[key]
            m = mult_for(rq, F)
            for j, v in zip(js, m):
                M[(int(c.k), j)] = float(v)
            if mlog is not None:
                mlog.append(dict(k=int(c.k), date=str(P.IDX[c.k].date()), n=len(js), m=[float(v) for v in m]))
        if ban:
            t = int(c.k) + 1
            keep = [j for j in js if not any(a <= t <= b for a, b in ban.get(j, ()))]
            if len(keep) != len(js):
                sc = np.asarray(c.score, float)
                keep = sorted(keep, key=lambda j: (-sc[j], j))     # 原引擎買進順序：分數高到低、同分欄號小者先
                return keep
        return None

    def size(c):
        return c.u * M.get((int(c.t) - 1, int(c.j)), 1.0)

    sel.cell = cell if not ban else f'{cell}|ban{len(ban)}'
    size.cell = sel.cell
    return sel, size, M


WARN = {}


def run_cell(cell, ban=None, mlog=None, **kw):
    sel, size, M = make_hooks(cell, ban=ban, mlog=mlog)
    r = run_engine(selector=sel, size=size, **kw)
    w = WARN.setdefault(cell + ('|ban' if ban else ''), Counter())
    for k_, v_ in r.hook_warning_counts.items():
        w[k_] += int(v_)
    w['_runs'] += 1
    w['_runs_with_warning'] += int(bool(r.hook_warning_counts))
    r.M = M
    return r


# ================================================================ 統計
def pstats(nav):
    o = {}
    for k, (a, b) in SEGS.items():
        w = LB.window(nav, a, b)
        o[k] = dict(cagr=w['CAGR'], cagr_cal=w['CAGR_cal'], mdd=w['maxDD'], calmar=w['calmar'])
    bb = LB.bears(nav)
    o['bears'] = {k: bb[k]['mdd'] for k in BEAR_KEYS}
    return o


def pair(A, B, seg):
    """A、B：{path: pstats}。回傳逐條配對（A − B）。"""
    ad = np.array([(A[k][seg]['cagr'] - B[k][seg]['cagr']) * 100 for k in KEYS])
    dd = np.array([(A[k][seg]['mdd'] - B[k][seg]['mdd']) * 100 for k in KEYS])
    cd = np.array([A[k][seg]['calmar'] - B[k][seg]['calmar'] for k in KEYS])
    imp = (cd >= 0.05) | (dd >= 0.5)
    return dict(n_imp=int(imp.sum()), n_calmar_imp=int((cd >= 0.05).sum()), n_dd_imp=int((dd >= 0.5).sum()),
                ann_diff_median_pp=float(np.median(ad)), ann_npos=int((ad > 1e-9).sum()), ann_diff_min_pp=float(ad.min()), ann_diff_max_pp=float(ad.max()),
                dd_diff_median_pp=float(np.median(dd)), calmar_diff_median=float(np.median(cd)),
                cagr_median=float(np.median([A[k][seg]['cagr'] for k in KEYS])), mdd_median=float(np.median([A[k][seg]['mdd'] for k in KEYS])),
                calmar_median=float(np.median([A[k][seg]['calmar'] for k in KEYS])))


def bear_pair(A, B, bk):
    d = np.array([(A[k]['bears'][bk] - B[k]['bears'][bk]) * 100 for k in KEYS])
    return dict(median_pp=float(np.median(d)), n_shallower=int((d > 1e-9).sum()), min_pp=float(d.min()), max_pp=float(d.max()))


def top5_ban(lgj, a='2019-01-01'):
    x = lgj[(lgj['why'] != 'open_end') & (pd.to_datetime(lgj['ent_date']) >= pd.Timestamp(a))].sort_values('pnl', ascending=False).head(5)
    out = {}
    for r in x.itertuples():
        out.setdefault(int(r.j), []).append((int(r.ent_t), int(r.exit_t)))
    return out, x


def segnav(nav, seg):
    a, b = SEGS[seg]
    d0, w0, w1 = LB._bounds(nav.index, a, b)
    return nav.loc[d0:w1]


def capm_beta(nav, bench, seg):
    n = segnav(nav, seg); x = bench.reindex(n.index).pct_change().iloc[1:]; y = n.pct_change().iloc[1:]
    ok = np.isfinite(x.values) & np.isfinite(y.values)
    x = x.values[ok]; y = y.values[ok]
    return float(np.cov(x, y, ddof=1)[0, 1] / x.var(ddof=1))


def weight_desc(r, bench, cell):
    nav = r.nav; tj = r.trades_j; rec = r.rec
    o = {}
    for seg in ('full', 'train', 'valid', 'V1_1901_2312', 'V2_2401_2610'):
        a, b = SEGDATE[seg]
        mw = rec['maxw'].loc[a:b]; hh = rec['hhi'].loc[a:b]; npd = rec['nposd'].loc[a:b]
        effn = (1.0 / hh[npd > 0]).replace([np.inf], np.nan).dropna()
        sn = segnav(nav, seg)
        x = tj[(tj['why'] != 'open_end') & (pd.to_datetime(tj['ent_date']) >= a) & (pd.to_datetime(tj['ent_date']) <= b)].sort_values('pnl', ascending=False)
        inc = float(sn.iloc[-1] - sn.iloc[0])
        o[seg] = dict(maxw_max=float(mw.max()), maxw_mean=float(mw.mean()), effn_mean=float(effn.mean()) if len(effn) else float('nan'),
                      npos_mean=float(npd.mean()), beta=capm_beta(nav, bench, seg),
                      top5_share=float(x['pnl'].head(5).sum() / inc) if inc != 0 else float('nan'), n_closed=int(len(x)))
    return o


def mdist(mlog):
    o = {}
    for seg in ('train', 'valid', 'full'):
        a, b = SEGDATE[seg]
        mm = np.concatenate([np.array(x['m']) for x in mlog if a <= pd.Timestamp(x['date']) <= b and x['n'] > 0] or [np.array([])])
        if len(mm) == 0:
            o[seg] = None; continue
        o[seg] = dict(n_names=int(len(mm)), q=[float(v) for v in np.quantile(mm, [0, 0.1, 0.25, 0.5, 0.75, 0.9, 1])],
                      share_at_lo=float((mm <= LO + 1e-9).mean()), share_at_hi=float((mm >= HI - 1e-9).mean()), share_eq1=float((np.abs(mm - 1) < 1e-9).mean()))
    return o


def tr_eq(a, b):
    cols = ['sig_date', 'ent_date', 'exit_date', 'code', 'shares', 'why', 'pnl']
    if len(a) != len(b):
        return False
    x = a[cols].reset_index(drop=True).copy(); y = b[cols].reset_index(drop=True).copy()
    x['pnl'] = x['pnl'].round(6); y['pnl'] = y['pnl'].round(6)
    return bool(x.astype(str).equals(y.astype(str)))


def r2(s):
    return np.round(np.asarray(s, float), 2)


RES = dict(topic='LONG-S32', mode='dry' if DRY else 'formal', prereg_sha256=sha(H / 'PREREG.txt'), prereg_amend1_sha256=sha(H / 'PREREG_AMEND1.txt'), code_sha256=sha(__file__),
           formal_run_no=2, formal_run_1_note='第 1 次正式跑 11:14:00 在 A2 停下（PREREG 的 A2 寫錯，見 PREREG_AMEND1.txt），沒有跑任何非現行格',
           n_trials=N_TRIALS, n_trials_note='ledger 最新列 LONG-S49 累計 4,503（PREREG 11:07:23 看到）＋本題 5 格',
           engine_sha=dict(longtool_simulate_lt=T.SRC_SHA['simulate_lt'], rec_copy=REC_SHA),
           started_utc=time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime()))
ACC = {}
CODE_DIGEST = {}

# ================================================================ 乾跑：倍數函式與原 s32lib 逐位比對（合成陣列；子程序）
if DRY:
    rng = np.random.default_rng(7)
    Tn, Nn = 400, 30
    Rs = rng.normal(0, 0.03, (Tn, Nn)); Rs[rng.random((Tn, Nn)) < 0.15] = np.nan; Rs[:, 0] = np.nan
    Es = 50 * np.exp(np.cumsum(rng.normal(0, 0.01, Tn)))
    cases = [(int(k), [int(j) for j in rng.choice(Nn, int(rng.integers(1, 10)), replace=False)]) for k in rng.integers(80, Tn, 40)]
    tmpd = OUTDIR / '_eqtest'
    tmpd.mkdir(exist_ok=True)
    np.save(tmpd / 'R.npy', Rs); np.save(tmpd / 'E.npy', Es); (tmpd / 'cases.json').write_text(json.dumps(cases))
    code = (f"import sys, json, numpy as np; from types import SimpleNamespace\n"
            f"sys.path.insert(0, {str(AG / 's32_vol_weighting')!r}); import s32lib\n"
            f"d={str(tmpd)!r}; P=SimpleNamespace(R=np.load(d+'/R.npy'), E50=np.load(d+'/E.npy')); out=[]\n"
            f"for k, js in json.load(open(d+'/cases.json')):\n"
            f"    F=s32lib.features(P, k, js); out.append(dict(sig60=[None if not np.isfinite(v) else float(v) for v in F['sig60']], beta60=[None if not np.isfinite(v) else float(v) for v in F['beta60']],\n"
            f"        m={{q: [float(v) for v in s32lib.mult_for(q, F)] for q in ('inv_sig60','inv_var60','inv_beta60','hv3','hv3_cash')}}))\n"
            f"print(json.dumps(out))\n")
    try:
        pr = subprocess.run([sys.executable, '-I', '-B', '-c', code], capture_output=True, text=True, timeout=600)
        ref = json.loads(pr.stdout.strip().splitlines()[-1])
        Ps = SimpleNamespace(R=Rs, E50=Es); R50s = Es[1:] / Es[:-1] - 1
        bad = 0
        for (k, js), rf in zip(cases, ref):
            F = features(Ps, k, js, R50s)
            for nm in ('sig60', 'beta60'):
                mine = [None if not np.isfinite(v) else float(v) for v in F[nm]]
                bad += int(mine != rf[nm])
            for q in RULES.values():
                bad += int([float(v) for v in mult_for(q, F)] != rf['m'][q])
        RES['dry_equivalence_vs_s32lib'] = dict(n_cases=len(cases), n_mismatch=bad, stderr_tail=pr.stderr[-500:])
        log(f'乾跑：倍數函式與原 s32lib 逐位比對 {len(cases)} 組合成案例，不符 {bad}')
    except Exception as e:                                           # noqa: BLE001
        RES['dry_equivalence_vs_s32lib'] = dict(error=repr(e))
        log('乾跑：原 s32lib 比對失敗', repr(e))
    for f in tmpd.iterdir():
        f.unlink()
    tmpd.rmdir()

# ================================================================ 驗收 A0、A1、A2
log(f'面板：T={P.T} N={getattr(P, "N", len(P.COLS))} 起點 {P.IDX[P.t0].date()}；峰值記憶體 {rss()}MB')
use_rec(False)
BASE = {}
for ver, cst in (('v3', 'strict'), ('v3', 'x2'), ('v2', 'strict')):
    r0 = run_engine(version=ver, cost=cst)
    bf = base_file(ver, cst)
    same_idx = bool(r0.nav.index.equals(bf.index))
    d = float(np.abs(r2(r0.nav) - bf.round(2).values).max()) if same_idx else float('nan')
    ACC[f'A0_{ver}_{cst}'] = dict(n_days=int(len(r0.nav)), same_index=same_idx, max_abs_diff_cents=d, pass_=bool(same_idx and d == 0.0))
    BASE[(ver, cst)] = r0
    log(f'A0 {ver} {cst}：{len(r0.nav)} 天、同日期 {same_idx}、到分最大差 {d}')
    assert ACC[f'A0_{ver}_{cst}']['pass_'], f'A0 {ver} {cst} 不過：停'
use_rec(True)
for ver, cst in (('v3', 'strict'), ('v3', 'x2'), ('v2', 'strict')):
    r1 = run_cell('CUR', version=ver, cost=cst)
    r0 = BASE[(ver, cst)]
    eq = bool(np.array_equal(r1.nav.values, r0.nav.values))
    teq = tr_eq(r1.trades, r0.trades)
    bf = base_file(ver, cst)
    d = float(np.abs(r2(r1.nav) - bf.round(2).values).max())
    ACC[f'A1_{ver}_{cst}'] = dict(bitwise_equal_A0=eq, trades_equal=teq, max_abs_diff_cents=d, warnings=dict(r1.hook_warning_counts), pass_=bool(eq and teq and d == 0.0))
    log(f'A1 {ver} {cst}：記錄版＋掛勾 CUR 與 A0 逐位相同 {eq}、交易相同 {teq}、到分差 {d}、掛勾警告 {dict(r1.hook_warning_counts)}')
    assert ACC[f'A1_{ver}_{cst}']['pass_'], f'A1 {ver} {cst} 不過：停'
    del r1
# A2：倍數（只算倍數，不看報酬）
a2 = {}
for cell in CAND + ['HV3_CASH']:
    rq = RULES[cell]; nbad = 0; nrow = 0; nsum = 0; nsum_bad = 0; maxdev = 0.0; nover = 0; nunder = 0
    for s in SHIFTS:
        sel, _, M = make_hooks(cell)
        S2, _, _ = (T._signal(P, U0, T.surge_rt('B2'), s, sel) if not DRY else (None, None, None))
        if DRY:
            for k in _SIGK:
                sel(_fake_ctx(k + s))
        byk = {}
        for (k, j), v in M.items():
            byk.setdefault(k, []).append(v)
        for k, v in byk.items():
            v = np.array(v); nrow += 1
            if cell == 'HV3_CASH':
                nbad += int(not np.all(np.isin(np.round(v, 12), [0.5, 1.0])))
            else:
                nbad += int(v.min() < LO - 1e-12 or v.max() > HI + 1e-12)               # A2a 上下限
                dev = v.sum() - len(v)
                if abs(dev) >= 1e-9:                                                   # A2c 描述；A2b 必須全部夾住
                    nsum += 1; maxdev = max(maxdev, abs(dev)); nover += int(dev > 0); nunder += int(dev < 0)
                    nsum_bad += int(not np.all((np.abs(v - LO) < 1e-12) | (np.abs(v - HI) < 1e-12)))
    a2[cell] = dict(n_rows=nrow, n_bad_bounds=nbad, n_sum_ne_n=nsum, n_sum_ne_n_not_all_clipped=nsum_bad, max_abs_sum_dev=maxdev, n_sum_gt_n=nover, n_sum_lt_n=nunder)
ACC['A2_multipliers'] = dict(by_rule=a2, rule='PREREG_AMEND1：A2a 上下限、A2b Σm≠n 的列必須全部夾在上下限、A2c 描述',
                             pass_=all(x['n_bad_bounds'] == 0 and x['n_sum_ne_n_not_all_clipped'] == 0 for x in a2.values()))
log(f'A2 倍數檢查：{a2}')
assert ACC['A2_multipliers']['pass_'], 'A2 不過：停'
gc.collect()

# ================================================================ 主迴圈：6 格 × 20 條（v3 嚴）
bench = bench_0050()
PS = {c: {} for c in CELLS}
NAVF = {}
MAIN = {}
MLOG = {}
for cell in CELLS:
    t1 = time.time()
    for s in SHIFTS:
        for cap in CAPS:
            k = PKEY(cap, s)
            ml = [] if (k == MAINP and cell != 'CUR') else None
            r = run_cell(cell, mlog=ml, shift=s, capital=cap)
            PS[cell][k] = pstats(r.nav)
            NAVF[f'{cell}|{k}'] = r2(r.nav)
            if k == MAINP:
                MAIN[cell] = r
                if ml is not None:
                    MLOG[cell] = ml
            else:
                del r
    gc.collect()
    log(f'{cell}：20 條完成 {time.time() - t1:.0f}s；訓練中位數 {np.median([PS[cell][k]["train"]["cagr"] for k in KEYS]) * 100:.2f}%、'
        f'驗證中位數 {np.median([PS[cell][k]["valid"]["cagr"] for k in KEYS]) * 100:.2f}%；警告 {dict(WARN.get(cell, {}))}；記憶體 {rss()}MB')
NAV_IDX = MAIN['CUR'].nav.index

# 任何非現行格逐日等於現行？
eq_base = {c: int(sum(np.array_equal(NAVF[f'{c}|{k}'], NAVF[f'CUR|{k}']) for k in KEYS)) for c in CELLS if c != 'CUR'}
RES['cells_equal_to_CUR_paths'] = eq_base

# ================================================================ 判定
PAIR = {c: {seg: pair(PS[c], PS['CUR'], seg) for seg in SEGS} for c in CELLS if c != 'CUR'}
BEARP = {c: {bk: bear_pair(PS[c], PS['CUR'], bk) for bk in BEAR_KEYS} for c in CELLS if c != 'CUR'}
fz = PAIR[FZ]
T0 = dict(n_imp=fz['train']['n_imp'], ann_diff_median_pp=fz['train']['ann_diff_median_pp'], pass_=bool(fz['train']['n_imp'] >= 14 and fz['train']['ann_diff_median_pp'] >= -1.0))
V1 = dict(n_imp=fz['valid']['n_imp'], pass_=bool(fz['valid']['n_imp'] >= 15))
V2 = dict(ann_diff_median_pp=fz['valid']['ann_diff_median_pp'], pass_=bool(fz['valid']['ann_diff_median_pp'] >= -1.5))
V4 = dict(**{bk: BEARP[FZ][bk] for bk in VB}, pass_=bool(all(BEARP[FZ][bk]['median_pp'] > 0 for bk in VB)))
# V3：主路徑各自驗證段最賺 5 筆聯集禁買，CUR 與 IB60 都套、20 條
bC, xC = top5_ban(MAIN['CUR'].trades_j); bF, xF = top5_ban(MAIN[FZ].trades_j)
BAN = {j: list(v) for j, v in bC.items()}
for j, v in bF.items():
    BAN.setdefault(j, [])
    for iv in v:
        if iv not in BAN[j]:
            BAN[j].append(iv)
PSB = {'CUR': {}, FZ: {}}
for cell in ('CUR', FZ):
    for s in SHIFTS:
        for cap in CAPS:
            r = run_cell(cell, ban=BAN, shift=s, capital=cap)
            PSB[cell][PKEY(cap, s)] = pstats(r.nav)
            NAVF[f'{cell}|V3ban|{PKEY(cap, s)}'] = r2(r.nav)
            del r
    gc.collect()
pb = pair(PSB[FZ], PSB['CUR'], 'valid')
V3 = dict(ban={str(P.COLS[j]): [[str(P.IDX[a].date()), str(P.IDX[b].date())] for a, b in v] for j, v in BAN.items()},
          top5_CUR=[dict(code=str(y.code), ent=str(pd.Timestamp(y.ent_date).date()), exit=str(pd.Timestamp(y.exit_date).date()), pnl=float(y.pnl), ret=float(y.ret)) for y in xC.itertuples()],
          top5_IB60=[dict(code=str(y.code), ent=str(pd.Timestamp(y.ent_date).date()), exit=str(pd.Timestamp(y.exit_date).date()), pnl=float(y.pnl), ret=float(y.ret),
                          m=float(MAIN[FZ].M.get((int(y.sig_t), int(y.j)), 1.0))) for y in xF.itertuples()],
          ann_diff_median_pp=pb['ann_diff_median_pp'], ann_npos=pb['ann_npos'], pass_=bool(pb['ann_diff_median_pp'] >= -1.5))
log(f"V3 禁買聯集 {V3['ban']}；驗證段年化差中位數 {pb['ann_diff_median_pp']:.3f}pp")
VERD = dict(T0=T0, V1=V1, V2=V2, V3=V3, V4=V4)
overall = all(VERD[x]['pass_'] for x in ('T0', 'V1', 'V2', 'V3', 'V4'))
RES['verdict'] = dict(**VERD, overall_pass=bool(overall),
                      overall_text=('通過（長期改變原結論）' if overall else '不通過（維持原結論：現行等額 ÷10 不變）'),
                      failed=[x for x in ('T0', 'V1', 'V2', 'V3', 'V4') if not VERD[x]['pass_']])
log(f"判定：T0 {T0['pass_']}（{T0['n_imp']}/20、{T0['ann_diff_median_pp']:.3f}pp）V1 {V1['pass_']}（{V1['n_imp']}/20）V2 {V2['pass_']}（{V2['ann_diff_median_pp']:.3f}）"
    f"V3 {V3['pass_']} V4 {V4['pass_']}（{[round(BEARP[FZ][bk]['median_pp'], 3) for bk in VB]}）→ {RES['verdict']['overall_text']}")

# 原選擇規則在長期訓練段（描述）
ok = [c for c in CAND if PAIR[c]['train']['ann_diff_median_pp'] >= -1.0]
pool = ok if ok else CAND
pick = sorted(pool, key=lambda c: (-PAIR[c]['train']['n_imp'], -PAIR[c]['train']['calmar_diff_median'], -PAIR[c]['train']['ann_diff_median_pp']))[0]
RES['long_train_selection_desc'] = dict(eligible_ann_ge_m1=ok, would_pick=pick, frozen=FZ, same_as_frozen=bool(pick == FZ),
                                         t0_stats={c: dict(n_imp=PAIR[c]['train']['n_imp'], ann_diff_median_pp=PAIR[c]['train']['ann_diff_median_pp'],
                                                           calmar_diff_median=PAIR[c]['train']['calmar_diff_median'],
                                                           t0_pass=bool(PAIR[c]['train']['n_imp'] >= 14 and PAIR[c]['train']['ann_diff_median_pp'] >= -1.0)) for c in CAND + ['HV3_CASH']})
RES['pairs_vs_CUR'] = PAIR
RES['bears_pairs_vs_CUR'] = BEARP
RES['V3_ban_pairs'] = dict(valid=pb, train=pair(PSB[FZ], PSB['CUR'], 'train'), full=pair(PSB[FZ], PSB['CUR'], 'full'))
RES['desc_other_rules'] = {c: dict(T0_train=dict(n_imp=PAIR[c]['train']['n_imp'], ann=PAIR[c]['train']['ann_diff_median_pp']),
                                    V1_valid_n_imp=PAIR[c]['valid']['n_imp'], V2_valid_ann=PAIR[c]['valid']['ann_diff_median_pp'],
                                    V4={bk: BEARP[c][bk]['median_pp'] for bk in VB}) for c in CELLS if c != 'CUR'}
RES['desc_IB60_train_Vtype'] = dict(V1_type_n_imp=fz['train']['n_imp'], V2_type_ann=fz['train']['ann_diff_median_pp'], train_bears={bk: BEARP[FZ][bk] for bk in TB})
RES['desc_original_period'] = dict(T0_2016_2021=dict(n_imp=fz['O_T_1601_2112']['n_imp'], ann=fz['O_T_1601_2112']['ann_diff_median_pp'],
                                                     pass_like=bool(fz['O_T_1601_2112']['n_imp'] >= 14 and fz['O_T_1601_2112']['ann_diff_median_pp'] >= -1.0)),
                                   V_2022_2026=dict(n_imp=fz['O_V_2201_2610']['n_imp'], ann=fz['O_V_2201_2610']['ann_diff_median_pp'],
                                                    V1_like=bool(fz['O_V_2201_2610']['n_imp'] >= 15), V2_like=bool(fz['O_V_2201_2610']['ann_diff_median_pp'] >= -1.5)),
                                   note='連續帳戶切出，非原題重新起跑')
RES['desc_DATA05_2010_2018'] = dict(n_imp=fz['C_1001_1812']['n_imp'], ann=fz['C_1001_1812']['ann_diff_median_pp'],
                                    T0_like=bool(fz['C_1001_1812']['n_imp'] >= 14 and fz['C_1001_1812']['ann_diff_median_pp'] >= -1.0))
RES['medians'] = {c: {seg: dict(cagr=float(np.median([PS[c][k][seg]['cagr'] for k in KEYS])), mdd=float(np.median([PS[c][k][seg]['mdd'] for k in KEYS])),
                                calmar=float(np.median([PS[c][k][seg]['calmar'] for k in KEYS]))) for seg in SEGS} for c in CELLS}
RES['bears_medians'] = {c: {bk: float(np.median([PS[c][k]['bears'][bk] for k in KEYS])) for bk in BEAR_KEYS} for c in CELLS}
RES['main_path'] = {c: dict(seg=PS[c][MAINP], stats={k_: MAIN[c].stats.get(k_) for k_ in ('n_buy', 'blk_lot', 'blk_min', 'shrunk', 'blk_cap', 'blk_limup')},
                            warnings=dict(MAIN[c].hook_warning_counts), n_trades=int(len(MAIN[c].trades)),
                            n_closed=int((MAIN[c].trades['why'] != 'open_end').sum())) for c in CELLS}
# 主路徑 report（N_TRIALS）
RPT = {}
for c in CELLS:
    rp = LB.report(MAIN[c].nav, N_TRIALS, bench=MAIN['CUR'].nav if c != 'CUR' else bench)
    RPT[c] = dict(brief=LB.brief(rp), vs=rp.get('vs_bench'), dsr_train=rp['train_valid']['訓練_2008-01～2018-12']['dsr'], dsr_valid=rp['train_valid']['驗證_2019-01～2026-10']['dsr'],
                  cagr_cal_full=rp['seg']['全期']['CAGR_cal'])
RES['main_report'] = RPT
# 權重與分散度、倍數分布
RES['weights_main'] = {c: weight_desc(MAIN[c], bench, c) for c in CELLS}
RES['m_distribution_main'] = {c: mdist(MLOG[c]) for c in MLOG}
RES['IB60_top5_full_main'] = [dict(code=str(y.code), ent=str(pd.Timestamp(y.ent_date).date()), pnl=float(y.pnl), ret=float(y.ret), m=float(MAIN[FZ].M.get((int(y.sig_t), int(y.j)), 1.0)))
                              for y in MAIN[FZ].trades_j[MAIN[FZ].trades_j['why'] != 'open_end'].sort_values('pnl', ascending=False).head(5).itertuples()]
log(f'判定與描述完成；記憶體 {rss()}MB')

# ================================================================ 敏感度：成本 ×2（CUR、IB60 20 條；其餘主路徑）、v2、MASK（6 格主路徑）
PSX = {'CUR': {}, FZ: {}}
for cell in ('CUR', FZ):
    for s in SHIFTS:
        for cap in CAPS:
            r = run_cell(cell, shift=s, capital=cap, cost='x2')
            PSX[cell][PKEY(cap, s)] = pstats(r.nav)
            NAVF[f'{cell}|x2|{PKEY(cap, s)}'] = r2(r.nav)
            if PKEY(cap, s) == MAINP:
                NAVF[f'main|{cell}|x2'] = r2(r.nav)
            del r
    gc.collect()
px = {seg: pair(PSX[FZ], PSX['CUR'], seg) for seg in ('train', 'valid', 'full')}
bx = {bk: bear_pair(PSX[FZ], PSX['CUR'], bk) for bk in VB}
RES['sens_cost_x2'] = dict(T0=dict(n_imp=px['train']['n_imp'], ann=px['train']['ann_diff_median_pp'], pass_=bool(px['train']['n_imp'] >= 14 and px['train']['ann_diff_median_pp'] >= -1.0)),
                           V1=dict(n_imp=px['valid']['n_imp'], pass_=bool(px['valid']['n_imp'] >= 15)),
                           V2=dict(ann=px['valid']['ann_diff_median_pp'], pass_=bool(px['valid']['ann_diff_median_pp'] >= -1.5)),
                           V4=dict(**bx, pass_=bool(all(bx[bk]['median_pp'] > 0 for bk in VB))), pairs=px,
                           medians={c: {seg: float(np.median([PSX[c][k][seg]['cagr'] for k in KEYS])) for seg in ('train', 'valid', 'full')} for c in ('CUR', FZ)})
SENS = {}
for tag, kw in (('x2', dict(cost='x2')), ('v2', dict(version='v2')), ('MASK', dict(rule='MASK'))):
    out = {}
    for cell in CELLS:
        if tag == 'x2' and cell in ('CUR', FZ):
            out[cell] = PSX[cell][MAINP]; continue
        r = run_cell(cell, **kw)
        out[cell] = pstats(r.nav)
        if cell in ('CUR', FZ) or tag == 'x2':
            NAVF[f'main|{cell}|{tag}'] = r2(r.nav)
        del r
    SENS[tag] = {c: dict(train=out[c]['train']['cagr'], valid=out[c]['valid']['cagr'], full=out[c]['full']['cagr'], mdd_full=out[c]['full']['mdd'],
                         d_train_pp=(out[c]['train']['cagr'] - out['CUR']['train']['cagr']) * 100, d_valid_pp=(out[c]['valid']['cagr'] - out['CUR']['valid']['cagr']) * 100,
                         d_mdd_train_pp=(out[c]['train']['mdd'] - out['CUR']['train']['mdd']) * 100, d_mdd_valid_pp=(out[c]['valid']['mdd'] - out['CUR']['valid']['mdd']) * 100,
                         d_bears_pp={bk: (out[c]['bears'][bk] - out['CUR']['bears'][bk]) * 100 for bk in BEAR_KEYS}) for c in CELLS}
    gc.collect()
    log(f'敏感度 {tag} 主路徑完成：IB60 訓練差 {SENS[tag][FZ]["d_train_pp"]:.2f}pp、驗證差 {SENS[tag][FZ]["d_valid_pp"]:.2f}pp')
RES['sens_main_path'] = SENS

# ================================================================ D4 集中度（IB60 與 CUR，主路徑，引擎實跑 B 法）
PER = {'full': ('2008-01-01', '2026-10-31'), 'train': ('2008-01-01', '2018-12-31'), 'valid': ('2019-01-01', '2026-10-31')}
D4 = {}
for cell in ('CUR', FZ):
    r = MAIN[cell]; tj = r.trades_j.copy(); nav = r.nav
    tj['nav_pre'] = nav.reindex(P.IDX[tj['ent_t'].to_numpy() - 1]).values
    tj['c'] = tj['pnl'] / tj['nav_pre']
    o = {}
    for per, (a, b) in PER.items():
        df = tj[(pd.to_datetime(tj['ent_date']) >= a) & (pd.to_datetime(tj['ent_date']) <= b)].sort_values('c', ascending=False)
        totc = float(df['c'].sum())
        segk = per
        base_c = PS[cell][MAINP][segk]['cagr']
        oo = dict(n=int(len(df)), top10_share=float(df['c'].head(10).sum() / totc) if totc else float('nan'), top5_share=float(df['c'].head(5).sum() / totc) if totc else float('nan'),
                  sum_c=totc, cagr_no_ban=base_c, top10=[dict(code=str(x.code), ent=str(pd.Timestamp(x.ent_date).date()), c=float(x.c), ret=float(x.ret)) for x in df.head(10).itertuples()])
        for nn in (5, 10):
            top = df.head(nn)
            ban = {}
            for x in top.itertuples():
                ban.setdefault(int(x.j), []).append((int(x.ent_t), int(x.exit_t)))
            rb = run_cell(cell, ban=ban)
            lb = rb.trades_j
            reent = int(sum(((lb['j'] == x.j) & (lb['ent_t'] >= x.ent_t) & (lb['ent_t'] <= x.exit_t)).any() for x in top.itertuples()))
            pb_ = pstats(rb.nav)
            oo[f'ban{nn}'] = dict(cagr_period=pb_[segk]['cagr'], cagr_full=pb_['full']['cagr'], mdd_full=pb_['full']['mdd'], reentered=reent,
                                  d_period_pp=(pb_[segk]['cagr'] - base_c) * 100)
            del rb
        o[per] = oo
    D4[cell] = o
    gc.collect()
RES['D4_concentration'] = D4
log(f"D4：CUR 全期禁前10 {D4['CUR']['full']['ban10']['cagr_period'] * 100:.2f}%、IB60 全期禁前10 {D4[FZ]['full']['ban10']['cagr_period'] * 100:.2f}%")

# ================================================================ 驗收 A3、A4（換回原引擎）
use_rec(False)
p20 = paths20_nohook()
a3 = all(round(p20['paths'][k]['final_nav'], 2) == float(NAVF[f'CUR|{k}'][-1]) for k in KEYS)   # paths20 只回傳期末淨值：到分比
ACC['A3_paths20_vs_CUR'] = dict(pass_=bool(a3))
rA4 = run_engine()
a4 = bool(np.array_equal(rA4.nav.values, BASE[('v3', 'strict')].nav.values)) and (DRY or T.simulate_lt is SIM_ORIG)
ACC['A4_restore_equals_base'] = dict(pass_=a4, simulate_lt_is_original=(True if DRY else bool(T.simulate_lt is SIM_ORIG)))
log(f'A3 {a3}；A4 {a4}')
RES['acceptance'] = ACC
RES['hook_warnings'] = {k: dict(v) for k, v in WARN.items()}
RES['n_runs'] = dict(NRUN)
assert a3 and a4, 'A3／A4 不過：不寫 results.json'

# ================================================================ 重複計數檢查（逐日淨值到分）
dup = {c: [] for c in CELLS if c != 'CUR'}
if not DRY:
    files = sorted(set(AG.glob('long_*/*.csv.gz')) | set(AG.glob('long_*/*/*.csv.gz')))
    files = [f for f in files if f.parts[-2] not in ('long_s32', 'long_s89') and not (len(f.parts) > 2 and f.parts[-3] in ('long_s32', 'long_s89'))]
    nchk = 0
    mine = {c: NAVF[f'{c}|{MAINP}'] for c in dup}
    for f in files:
        try:
            df = pd.read_csv(f)
        except Exception:                                            # noqa: BLE001
            continue
        dc = 'date' if 'date' in df.columns else df.columns[0]
        try:
            idx = pd.to_datetime(df[dc])
        except Exception:                                            # noqa: BLE001
            continue
        df.index = idx
        df = df[~df.index.duplicated()]
        for col in df.columns:
            if col == dc or not np.issubdtype(df[col].dtype, np.number):
                continue
            v = df[col].reindex(NAV_IDX).to_numpy(float)
            if not np.isfinite(v).all():
                continue
            nchk += 1
            vr = np.round(v, 2)
            for c, mv in mine.items():
                if np.array_equal(vr, mv):
                    dup[c].append(f'{f.relative_to(AG)}::{col}')
        del df
    RES['duplicate_check'] = dict(n_files=len(files), n_columns_checked=nchk, matches=dup)
    log(f'重複計數檢查：{len(files)} 檔、{nchk} 欄；相同者 {dup}')
else:
    RES['duplicate_check'] = dict(note='乾跑不讀任何真實淨值檔', matches=dup)

# ================================================================ 寫檔
RES['meta'] = dict(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss(), finished_utc=time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime()),
                   python=sys.version.split()[0], keys=KEYS, main_path=MAINP, segs=SEGS)
nm = pd.DataFrame({'e0050': r2(bench.reindex(NAV_IDX)), **{f'v3|{c}': NAVF[f'{c}|{MAINP}'] for c in CELLS},
                   **{f'{t}|{c}': NAVF[f'main|{c}|{t}'] for t in ('x2', 'v2', 'MASK') for c in CELLS if f'main|{c}|{t}' in NAVF}}, index=NAV_IDX)
nm.index.name = 'date'
nm.to_csv(OUTDIR / 'nav_main.csv.gz', float_format='%.2f')
fam = pd.DataFrame({k: v for k, v in NAVF.items() if not k.startswith('main|')}, index=NAV_IDX)
fam.index.name = 'date'
fam.to_csv(OUTDIR / 'navs_family.csv.gz', float_format='%.2f')


def _js(x):
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating,)):
        return float(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    return str(x)


(OUTDIR / 'results.json').write_text(json.dumps(RES, ensure_ascii=False, indent=1, default=_js), encoding='utf-8')
log(f"寫檔完成：results.json、nav_main.csv.gz（{nm.shape}）、navs_family.csv.gz（{fam.shape}）；run 次數 {dict(NRUN)}；耗時 {time.time() - t_all:.0f}s；峰值 {rss()}MB")
LOGF.close()
