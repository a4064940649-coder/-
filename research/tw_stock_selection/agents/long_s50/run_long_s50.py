#!/usr/bin/env python3
"""LONG-S50 主程式（正式只跑一次）：S50「S48 事後出場候選 C2（不用排名＋20 日均線）能否取代現行 E0」用 longtool（2008～2026 長期引擎，long_base_v3 口徑）原格原判定重跑。
規格見 PREREG.txt（sha256 在 PREREG.sha256）；程式 sha256 在 CODE.sha256。results.json 已存在就拒跑。
  python3 -I -B run_long_s50.py          正式跑（輸出寫本資料夾）
  python3 -I -B run_long_s50.py --dry    乾跑（CHECKLIST A2c）：不載入真實面板、不讀任何淨值檔、base_daily、0050、long_s48 檔；全部合成；輸出寫 long_s50/dry/（保留不刪）。
出場改法：longtool.run(selector=...) 回傳 dict(targets＝原名單, keep＝自建續抱集合)（同 LONG-S48）。禁買：T._signal＋T.simulate_lt 的原生 block 參數（同 MON-33／s2lib.block_from），
不改任何檔。run_log.txt 一律追加。"""
import sys, json, hashlib, time, gc, resource
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
AG = H.parent
DRY = '--dry' in sys.argv
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
if DRY:
    OUTDIR = H / 'dry'
    OUTDIR.mkdir(parents=True, exist_ok=True)
    if (OUTDIR / 'results.json').exists():                         # 舊乾跑輸出改名保留，不刪
        n = 1
        while list(OUTDIR.glob(f'run{n}_*')):
            n += 1
        for f in list(OUTDIR.iterdir()):
            if f.is_file() and not f.name.startswith('run') and f.name != 'run_log.txt':
                f.rename(OUTDIR / f'run{n}_{f.name}')
else:
    OUTDIR = H
    assert not (OUTDIR / 'results.json').exists(), 'results.json 已存在：本題只跑一次，拒絕重跑'
    assert sha(H / 'PREREG.txt') == (H / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與 PREREG.sha256 不符'
    for line in (H / 'CODE.sha256').read_text().splitlines():
        if line.strip():
            h_, f_ = line.split()[:2]
            assert sha(H / f_) == h_, f'{f_} 與 CODE.sha256 不符'
OUT = OUTDIR / 'results.json'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                                # noqa: E402  （import 不讀資料；面板只在 T.panel() 才載入）
from longtool import LB, K                                          # noqa: E402
rmean = K.stlib.rmean

t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
LOGF = open(OUTDIR / 'run_log.txt', 'a', encoding='utf-8')          # 追加，不覆蓋（CHECKLIST D5）


def log(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True); LOGF.write(s + '\n'); LOGF.flush()


LEDGER_START = 4503                                                 # 寫 PREREG 時 ledger 末列 LONG-S49 累計
CELLS = {'CUR': (20, 60), 'C2': (None, 20), 'C1': (20, 120), 'C3': (20, None)}
S48ID = {'C2': 'Nnone_M20', 'C1': 'N20_M120', 'C3': 'N20_Mnone'}
FROZEN = 'C2'
MAS = (20, 60, 120)
SHIFTS = list(K.SHIFTS); CAPS = list(K.CAPS)
assert SHIFTS == [0, 1, 2, 3] and [int(c) for c in CAPS] == [600000, 800000, 1000000, 1500000, 2000000]
PKEY = lambda cap, s: f'{int(cap / 1e4)}萬|+{s}'
KEYS = [PKEY(cap, s) for s in SHIFTS for cap in CAPS]
MAINP = PKEY(1e6, 0)
SEGS = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'full': ('2008-01', '2026-10'),
        'A_0801_1506': ('2008-01', '2015-06'), 'B_1507_1812': ('2015-07', '2018-12'), 'C_1001_1812': ('2010-01', '2018-12'),
        'V1_1901_2312': ('2019-01', '2023-12'), 'V2_2401_2610': ('2024-01', '2026-10')}
SUBSEG = {'train': ('A_0801_1506', 'B_1507_1812'), 'valid': ('V1_1901_2312', 'V2_2401_2610')}
BEAR_KEYS = list(LB.BEARS)
V4_BEARS = {'train': ['2008', '2011', '2015', '2018'], 'valid': ['2022', '2024-07～2025-04']}
assert all(b in BEAR_KEYS for v in V4_BEARS.values() for b in v)
BAN_SEGS = ('train', 'valid', 'full')

# ================================================================ 引擎介面（正式＝longtool；乾跑＝合成）
if not DRY:
    P, U0 = T.panel()

    def run_engine(selector=None, block=None, version='v3', cost='strict', rule='B2', shift=0, capital=1e6):
        if block is None:
            return T.run(selector=selector, version=version, cost=cost, rule=rule, shift=shift, capital=capital)
        # 禁買：與 T.run 同設定，只多傳引擎原生 block（{欄號: [(起列, 迄列)]}；被禁股票不買、名單下一檔依序遞補）
        T._set_version(version); RT = T.surge_rt(rule)
        S2, score, sg = T._signal(P, U0, RT, shift, selector)
        del sg
        kw = dict(cost=T.COSTS[T.COST_KEYS[cost]], capital=capital, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10, ndiv=None, idle='e50', H=None,
                  block=block)
        nav, lg, st = T.simulate_lt(P, S2, U0, **kw)
        return SimpleNamespace(nav=nav, trades_j=lg, trades=lg.drop(columns=['j']), stats={k: v for k, v in st.items() if isinstance(v, (int, float, np.integer, np.floating))},
                               hook_warning_counts={}, signals=[dict(month=i['month'], sig_date=i['sig_date'], targets=' '.join(i['targets'])) for i in S2['info']])

    def base_file(version, cost):
        return LB.load_base(version, cost)['navC']

    def bench_0050():
        return T.bench_nav(1e6)

    def paths20_nohook():
        return T.paths20()

    def s48_family(cols):
        return pd.read_csv(AG / 'long_s48' / 'navs_family.csv.gz', usecols=['date'] + cols, index_col='date', parse_dates=['date'])
else:
    _rng = np.random.default_rng(5050)
    _idx = pd.bdate_range('2007-01-02', '2026-10-22')
    _T, _N = len(_idx), 60
    _t0 = int(np.searchsorted(_idx.values, np.datetime64('2008-01-02')))
    _G = np.exp(np.cumsum(_rng.normal(0.0003, 0.02, (_T, _N)), axis=0)) * 50
    _G[:30, :5] = np.nan
    with np.errstate(invalid='ignore'):
        _F60 = _G > rmean(_G, 60)
        _F20 = _G > rmean(_G, 20)
    P = SimpleNamespace(T=_T, N=_N, t0=_t0, IDX=_idx, COLS=np.array([f'S{i:03d}' for i in range(_N)]), G=_G, F_MA60=_F60, F_MA20=_F20)
    _SIGK = [int(x) for x in np.arange(_t0 + 70, _T - 5, 21)]

    def _seed(*a):
        return int(hashlib.md5(repr(a).encode()).hexdigest()[:8], 16)

    def _fake_nav(capital, seed, drift=0.0007):
        r = np.random.default_rng(seed)
        idx = P.IDX[P.t0:]
        return pd.Series(capital * np.cumprod(1 + r.normal(drift, 0.015, len(idx))), index=idx)

    def _fake_trades(seed, n=80):
        r = np.random.default_rng(seed + 1)
        e = np.sort(r.integers(P.t0 + 70, P.T - 30, n)); j = r.integers(0, P.N, n)
        hd = r.integers(5, 120, n)
        x = np.minimum(e + hd, P.T - 1)
        return pd.DataFrame(dict(sig_date=[P.IDX[a - 1] for a in e], ent_date=[P.IDX[a] for a in e], exit_date=[P.IDX[a] for a in x], code=[str(P.COLS[a]) for a in j],
                                 shares=r.integers(1, 30, n) * 1000, why=['E0'] * (n - 2) + ['open_end'] * 2, pnl=r.normal(0, 5e4, n),
                                 ret=r.normal(0, 0.1, n), hold_days=hd.astype(float), ent_t=e, exit_t=x, j=j))

    def _fake_ctx(k):
        r = np.random.default_rng(k)
        s = r.normal(0, 1, P.N); s[r.random(P.N) < 0.1] = np.nan
        fin = np.isfinite(s) & (r.random(P.N) < 0.95)
        ok = fin & P.F_MA60[k]
        o = np.flatnonzero(ok)[np.argsort(-s[ok], kind='stable')]
        return SimpleNamespace(P=P, k=int(k), score=s, eligible=fin, ranked_ma=o, default_targets=[int(x) for x in o[:3]], default_keep=[int(x) for x in o[:20]])

    def run_engine(selector=None, block=None, version='v3', cost='strict', rule='B2', shift=0, capital=1e6):
        tag = 'nohook'
        if selector is not None:                                     # 實際呼叫掛勾（測試 keep 邏輯）
            outs = [selector(_fake_ctx(k + shift)) for k in _SIGK]
            assert all(isinstance(x, dict) and 'keep' in x for x in outs)
            tag = getattr(selector, 'cell', 'sel')
            if tag == 'CUR':
                tag = 'nohook'
        btag = None if not block else repr(sorted((int(a), tuple(v)) for a, v in block.items()))
        sd = _seed(version, cost, rule, shift, capital, tag, btag)
        nav = _fake_nav(capital, sd)
        tr = _fake_trades(sd)
        sig = [dict(month=f'{y}-{m:02d}', sig_date=f'{y}-{m:02d}-12', targets='S001 S002') for y in range(2008, 2027) for m in range(1, 13) if f'{y}-{m:02d}' <= '2026-10']
        return SimpleNamespace(nav=nav.rename(f'LT_{version}_{cost}'), trades=tr.drop(columns=['j']), trades_j=tr,
                               stats=dict(n_buy=80, blk_limup=1, blk_lot=2, blk_min=0, sell_defer_limdn=0),
                               hook_warning_counts={}, signals=sig)

    def base_file(version, cost):
        return run_engine(version=version, cost=cost).nav

    def bench_0050():
        return _fake_nav(1e6, 99, 0.0004)

    def paths20_nohook():
        return dict(paths={PKEY(cap, s): dict(final_nav=float(run_engine(shift=s, capital=cap).nav.iloc[-1])) for s in SHIFTS for cap in CAPS})

    _S48 = {}

    def s48_family(cols):                                            # 合成：C2 與 C1 用本程式同一合成引擎重算（應相同），C3 故意加雜訊（測試不同的分支）
        return pd.DataFrame(_S48, index=P.IDX[P.t0:])[cols]

FMA = {}
with np.errstate(invalid='ignore'):
    for M in MAS:
        FMA[M] = P.G > rmean(P.G, M)
A0b = dict(F_MA60_equal=bool(np.array_equal(FMA[60], P.F_MA60)),
           F_MA20_equal=(bool(np.array_equal(FMA[20], P.F_MA20)) if hasattr(P, 'F_MA20') else '無此欄'))

WARN = Counter(); RUNS = [0]; WARN_RUNS = []
CHK = dict(rows=0, mismatch=0, mismatch_rows=0)


def make_sel(name, chk=False):
    n, m = CELLS[name]

    def sel(c):
        s = c.score; fin = np.asarray(c.eligible, bool)
        keep = fin.copy()
        if n is not None:
            o = c.ranked_ma
            thr = s[o[n - 1]] if len(o) >= n else -np.inf
            with np.errstate(invalid='ignore'):
                keep &= np.nan_to_num(s, nan=-np.inf) >= thr
        if m is not None:
            keep &= FMA[m][c.k]
        if chk:
            ref = np.zeros(len(s), bool); ref[list(c.default_keep)] = True
            d = int((keep != ref).sum())
            CHK['rows'] += 1; CHK['mismatch'] += d; CHK['mismatch_rows'] += int(d > 0)
        return dict(targets=list(c.default_targets), keep=[int(x) for x in np.flatnonzero(keep)])
    sel.cell = name
    return sel


def run(cell=None, block=None, **kw):
    sel = None if cell is None else make_sel(cell, chk=(cell == 'CUR'))
    r = run_engine(selector=sel, block=block, **kw)
    RUNS[0] += 1
    if r.hook_warning_counts:
        WARN.update(r.hook_warning_counts); WARN_RUNS.append(dict(run=RUNS[0], cell=cell, counts=dict(r.hook_warning_counts)))
    return r


def pstats(r):
    nav = r.nav; o = {}
    for sg, (a, b) in SEGS.items():
        w = LB.window(nav, a, b)
        o[sg] = dict(CAGR=w['CAGR'], CAGR_cal=w['CAGR_cal'], maxDD=w['maxDD'])
    o['bears'] = {k: v['mdd'] for k, v in LB.bears(nav).items()}
    tr = r.trades
    cl = tr[tr['why'] != 'open_end'] if len(tr) else tr
    o.update(final=float(nav.iloc[-1]), n_trades=int(len(tr)), n_closed=int(len(cl)),
             hold_mean=float(cl['hold_days'].mean()) if len(cl) else float('nan'))
    return o


def eq_cents(a, b):
    return bool(a.index.equals(b.index)) and int((a.round(2).to_numpy() != b.round(2).to_numpy()).sum()) == 0


def seg_month_range(seg):
    a, b = SEGS[seg]
    return pd.Period(a, 'M').to_timestamp(), pd.Period(b, 'M').to_timestamp(how='end')


def top_ban(r, seg, n, how):
    """主路徑已出場交易中、進場日在 seg 內的前 n 筆 → ({欄號: [(進場列, 出場列)]}, 明細)。how＝'pnl'（V3，同 s2lib.block_from）｜'neutral'（D4，損益÷進場前一日淨值）。"""
    lg = r.trades_j
    pa, pb = seg_month_range(seg)
    x = lg[(lg['why'] != 'open_end') & (pd.to_datetime(lg['ent_date']) >= pa) & (pd.to_datetime(lg['ent_date']) <= pb)].copy()
    navpre = r.nav.reindex(P.IDX[x['ent_t'].to_numpy() - 1]).to_numpy()
    x['c'] = x['pnl'].to_numpy() / navpre
    x = x.sort_values('pnl' if how == 'pnl' else 'c', ascending=False, kind='stable').head(n)
    out = {}
    for q in x.itertuples():
        out.setdefault(int(q.j), []).append((int(q.ent_t), int(q.exit_t)))
    det = [dict(code=str(q.code), ent=str(pd.Timestamp(q.ent_date).date()), exit=str(pd.Timestamp(q.exit_date).date()), pnl=float(q.pnl), c=float(q.c), ret=float(q.ret))
           for q in x.itertuples()]
    return out, det


def neutral_share(r, seg, n=10):
    lg = r.trades_j
    pa, pb = seg_month_range(seg)
    x = lg[(lg['why'] != 'open_end') & (pd.to_datetime(lg['ent_date']) >= pa) & (pd.to_datetime(lg['ent_date']) <= pb)]
    c = x['pnl'].to_numpy() / r.nav.reindex(P.IDX[x['ent_t'].to_numpy() - 1]).to_numpy()
    tot = float(np.nansum(c)); top = float(np.sum(np.sort(c)[::-1][:n]))
    return dict(n_trades=int(len(c)), sum_c=tot, top_c=top, top_share=(top / tot if tot != 0 else float('nan')))


def merge_blk(*bs):
    o = {}
    for b in bs:
        for j, v in b.items():
            o.setdefault(j, []).extend(v)
    return o


res = dict(PREREG_sha256=(sha(H / 'PREREG.txt') if not DRY else 'dry'), dry=DRY,
           code_sha256={'run_long_s50.py': sha(H / 'run_long_s50.py')},
           ref_sha256={'longtool.py': sha(AG / 'long_tool' / 'longtool.py'), 'longlib.py': sha(AG / 'long_base_v3' / 'longlib.py')},
           cells_def={k: dict(rank_N=v[0], ma_M=v[1]) for k, v in CELLS.items()}, frozen=FROZEN, s48_ids=S48ID, path_keys=KEYS, main_path=MAINP, segs=SEGS,
           annualization='CAGR＝245 日口徑（Π(1+r)^(245/天數)−1）；CAGR_cal＝日曆天口徑；段基底日＝段首月前最後一個交易日（longlib.window）')
log('=' * 20, 'start', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'DRY' if DRY else 'FORMAL', f'{time.time()-t_all:.0f}s', rss(), 'MB')

# ================================================================ 驗收 A0、A0b、A1、A1b
acc = dict(A0b=A0b)
B0 = {}
VERS = (('v3', 'strict', 'B2'), ('v3', 'x2', 'B2'), ('v2', 'strict', 'B2'), ('v3', 'strict', 'MASK'))
for ver, cost, rule in VERS:
    r = run(version=ver, cost=cost, rule=rule)
    B0[(ver, cost, rule)] = r
    if rule == 'B2':
        bf = base_file(ver, cost)
        acc[f'A0_{ver}_{cost}'] = dict(n_days=int(len(r.nav)), same_index=bool(bf.index.equals(r.nav.index)), equal_cents=eq_cents(r.nav, bf),
                                      max_abs_diff=float((bf - r.nav).abs().max()), final=float(r.nav.iloc[-1]), n_trades=int(len(r.trades)))
cols = [c for c in ('sig_date', 'ent_date', 'exit_date', 'code', 'shares', 'why', 'pnl') if c in B0[('v3', 'strict', 'B2')].trades.columns]
for ver, cost, rule in VERS:
    r = run(cell='CUR', version=ver, cost=cost, rule=rule); b = B0[(ver, cost, rule)]
    o = dict(bitwise_vs_nohook=bool(np.array_equal(r.nav.to_numpy(), b.nav.to_numpy())),
             trades_equal=bool(len(r.trades) == len(b.trades) and r.trades[cols].reset_index(drop=True).equals(b.trades[cols].reset_index(drop=True))),
             signals_equal=bool([x['targets'] for x in r.signals] == [x['targets'] for x in b.signals]))
    if rule == 'B2':
        bf = base_file(ver, cost)
        o.update(equal_cents_vs_base_file=eq_cents(r.nav, bf), max_abs_diff_vs_base_file=float((bf - r.nav).abs().max()))
    acc[f'A1_{ver}_{cost}_{rule}'] = o
    del r
acc['A1_keep_check_before_loop'] = dict(CHK)
# A1b：禁買引擎呼叫（block＝空 dict）與 T.run 同設定逐位相同
a1b = {}
for c in ('CUR', FROZEN):
    r1 = run(cell=c); r2 = run(cell=c, block={})
    a1b[c] = dict(bitwise=bool(np.array_equal(r1.nav.to_numpy(), r2.nav.to_numpy())), n_trades=[int(len(r1.trades)), int(len(r2.trades))])
    del r1, r2
acc['A1b_block_path_eq_run'] = a1b
if DRY:                                                              # 合成引擎以 block 標籤決定亂數；空 dict 與 None 同標籤
    pass
ok01 = bool(A0b['F_MA60_equal'] and A0b['F_MA20_equal'] in (True, '無此欄')
            and all(acc[f'A0_{v}_{c}']['equal_cents'] and acc[f'A0_{v}_{c}']['same_index'] for v, c, ru in VERS if ru == 'B2')
            and all(all(x for x in acc[f'A1_{v}_{c}_{ru}'].values() if isinstance(x, bool)) for v, c, ru in VERS)
            and all(x['bitwise'] for x in a1b.values())
            and CHK['mismatch'] == 0 and CHK['rows'] > 0)
acc['ok_A0_A1'] = ok01
log('acceptance A0／A0b／A1／A1b ok =', ok01, f'{time.time()-t_all:.0f}s', rss(), 'MB')
log(json.dumps(acc, ensure_ascii=False, default=str))
if not ok01:
    res['acceptance'] = acc
    (OUTDIR / 'acceptance_failed.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    raise SystemExit('驗收 A0～A1b 失敗：停止、不跑非現行格、不報結果')
BASE_NAV = B0[('v3', 'strict', 'B2')].nav.copy()
IDX_NAV = BASE_NAV.index
E50 = bench_0050().reindex(IDX_NAV)
base_x2_nav = B0[('v3', 'x2', 'B2')].nav.copy()
del B0; gc.collect()

# ================================================================ 主迴圈：4 格 × 20 條（v3 嚴）；CUR、C2 另跑 ×2 20 條；主路徑留交易做 V3／D4
ORDER = ['CUR', 'C2', 'C1', 'C3']
PATHS, PATHS_X2, NAVS, NAVS_X2, MAINRES, MAININFO = {}, {}, {}, {}, {}, {}
for k in ORDER:
    PATHS[k] = {}; NAVS[k] = {}
    if k in ('CUR', FROZEN):
        PATHS_X2[k] = {}; NAVS_X2[k] = {}
    for s in SHIFTS:
        for cap in CAPS:
            pk = PKEY(cap, s)
            r = run(cell=k, shift=s, capital=cap)
            assert r.nav.index.equals(IDX_NAV)
            PATHS[k][pk] = pstats(r); NAVS[k][pk] = r.nav.to_numpy().copy()
            if pk == MAINP and k in ('CUR', FROZEN):
                MAINRES[k] = SimpleNamespace(nav=r.nav.copy(), trades_j=r.trades_j.copy())
                rep = T.report(r.nav, LEDGER_START, bench=BASE_NAV) if not DRY else None
                MAININFO[k] = dict(stats={x: r.stats[x] for x in ('n_buy', 'blk_limup', 'blk_lot', 'blk_min', 'sell_defer_limdn') if x in r.stats},
                                   yearly={int(y): float(v) for y, v in LB.yearly(r.nav).items()},
                                   seg_start_nav={sg: float(r.nav.loc[LB._bounds(r.nav.index, *SEGS[sg])[0]]) for sg in ('train', 'valid', 'V2_2401_2610')})
                if rep is not None:
                    MAININFO[k]['train_valid'] = {s_: {x: rep['train_valid'][s_][x] for x in ('CAGR', 'CAGR_cal', 'maxDD', 'sharpe', 'calmar', 'dsr')} for s_ in rep['train_valid']}
                del rep
            del r
            if k in ('CUR', FROZEN):
                r = run(cell=k, shift=s, capital=cap, cost='x2')
                PATHS_X2[k][pk] = pstats(r); NAVS_X2[k][pk] = r.nav.to_numpy().copy()
                del r
    gc.collect()
    log(k, 'done', f'{time.time()-t_all:.0f}s', rss(), 'MB', 'keep_check', json.dumps(CHK))
SENS_MAIN = {}
for k in ('CUR', FROZEN):
    SENS_MAIN[k] = {}
    for ver, rule in (('v2', 'B2'), ('v3', 'MASK')):
        r = run(cell=k, version=ver, rule=rule)
        SENS_MAIN[k][f'{ver}|strict|{rule}'] = pstats(r)
        del r
log('sens done', f'{time.time()-t_all:.0f}s', rss(), 'MB')

# ================================================================ V3：雙方各自最賺 5 筆（損益金額）聯集禁買，兩段各自
V3 = {}
for seg in ('train', 'valid'):
    b1, d1 = top_ban(MAINRES['CUR'], seg, 5, 'pnl'); b2, d2 = top_ban(MAINRES[FROZEN], seg, 5, 'pnl')
    blk = merge_blk(b1, b2)
    pp = {'CUR': {}, FROZEN: {}}
    for k in ('CUR', FROZEN):
        for s in SHIFTS:
            for cap in CAPS:
                r = run(cell=k, block=blk, shift=s, capital=cap)
                pp[k][PKEY(cap, s)] = pstats(r)
                del r
    V3[seg] = dict(top5={'CUR': d1, FROZEN: d2}, block_union={str(P.COLS[j]): [[str(P.IDX[a].date()), str(P.IDX[b].date())] for a, b in v] for j, v in blk.items()}, paths=pp)
    gc.collect()
    log('V3', seg, 'done', f'{time.time()-t_all:.0f}s', rss(), 'MB')

# ================================================================ D4：禁買各自規模中性前 5／10 大贏家（主路徑，名單遞補）
D4 = {}
for k in ('CUR', FROZEN):
    D4[k] = {}
    for seg in BAN_SEGS:
        o = dict(share_top10=neutral_share(MAINRES[k], seg, 10), base_CAGR=LB.window(MAINRES[k].nav, *SEGS[seg])['CAGR'])
        for n in (5, 10):
            blk, det = top_ban(MAINRES[k], seg, n, 'neutral')
            r = run(cell=k, block=blk)
            w = LB.window(r.nav, *SEGS[seg])
            lg = r.trades_j
            reent = int(sum(((lg['j'] == j) & (lg['ent_t'] >= a) & (lg['ent_t'] <= b)).any() for j, v in blk.items() for a, b in v))
            o[f'ban{n}'] = dict(CAGR=w['CAGR'], maxDD=w['maxDD'], full_CAGR=LB.window(r.nav, *SEGS['full'])['CAGR'], banned=det, banned_reentered_in_window=reent, n_trades=int(len(lg)))
            del r
        D4[k][seg] = o
log('D4 done', f'{time.time()-t_all:.0f}s', rss(), 'MB')

# ================================================================ 驗收 A2、A3、A4
p_base = paths20_nohook()
acc['A2_paths20_current_vs_nohook'] = dict(n=len(p_base['paths']), all_final_equal=bool(all(p_base['paths'][p]['final_nav'] == PATHS['CUR'][p]['final'] for p in KEYS)))
acc['A2b_current_x2_main_eq_base_x2'] = bool(np.array_equal(NAVS_X2['CUR'][MAINP], base_x2_nav.to_numpy()))
acc['A2c_current_main_eq_base'] = bool(np.array_equal(NAVS['CUR'][MAINP], BASE_NAV.to_numpy()))
r = run()
acc['A3_restore_bitwise'] = bool(np.array_equal(r.nav.to_numpy(), BASE_NAV.to_numpy()))
del r
acc['keep_check_all'] = dict(CHK)
acc['ok'] = bool(acc['ok_A0_A1'] and acc['A2_paths20_current_vs_nohook']['all_final_equal'] and acc['A2b_current_x2_main_eq_base_x2']
                 and acc['A2c_current_main_eq_base'] and acc['A3_restore_bitwise'] and CHK['mismatch'] == 0)
log('acceptance A2／A3 ok =', acc['ok'], json.dumps({x: acc[x] for x in ('A2_paths20_current_vs_nohook', 'A2b_current_x2_main_eq_base_x2', 'A2c_current_main_eq_base',
                                                                        'A3_restore_bitwise', 'keep_check_all')}, ensure_ascii=False))
if not acc['ok']:
    res['acceptance'] = acc
    (OUTDIR / 'acceptance_failed.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    raise SystemExit('驗收 A2／A3 失敗：不寫 results.json')
# A4：與 LONG-S48 同定義格逐日比較（試驗數）
if DRY:
    for c, sid in S48ID.items():
        for p in KEYS:
            _S48[f'{sid}|{p}'] = NAVS[c][p].round(2) + (0.5 if c == 'C3' else 0.0)
    _S48[f"{S48ID[FROZEN]}|x2|{MAINP}"] = NAVS_X2[FROZEN][MAINP].round(2)
want = [f'{S48ID[c]}|{p}' for c in S48ID for p in KEYS] + [f"{S48ID[FROZEN]}|x2|{MAINP}"]
F48 = s48_family(want)
assert F48.index.equals(IDX_NAV) if not DRY else True
A4 = {}
for c, sid in S48ID.items():
    d = [float(np.abs(NAVS[c][p] - F48[f'{sid}|{p}'].to_numpy()).max()) for p in KEYS]
    A4[c] = dict(s48_cell=sid, max_abs_diff_20paths=max(d), n_paths_equal_cents=int(sum(x <= 0.005 + 1e-6 for x in d)), identical=bool(all(x <= 0.005 + 1e-6 for x in d)))
dx = float(np.abs(NAVS_X2[FROZEN][MAINP] - F48[f"{S48ID[FROZEN]}|x2|{MAINP}"].to_numpy()).max())
A4[f'{FROZEN}_x2_main'] = dict(max_abs_diff=dx, identical=bool(dx <= 0.005 + 1e-6))
del F48
acc['A4_same_as_long_s48'] = A4
n_new = int(sum(not A4[c]['identical'] for c in S48ID))
N_TRIALS = LEDGER_START + n_new
log('A4', json.dumps(A4, ensure_ascii=False), 'n_new_trials', n_new, 'N', N_TRIALS)


# ================================================================ 判定（PREREG 第六節）
def pair(DA, DB, seg, f='CAGR', bear=None):
    if bear is None:
        d = np.array([DA[p][seg][f] - DB[p][seg][f] for p in KEYS]) * 100
    else:
        d = np.array([DA[p]['bears'][bear] - DB[p]['bears'][bear] for p in KEYS]) * 100
    return dict(n_pos=int((d > 1e-9).sum()), n_ge025=int((d >= 0.25).sum()), median_pp=float(np.median(d)), min_pp=float(d.min()), max_pp=float(d.max()))


def tests(DA, DB, seg, v3pp=None):
    p = pair(DA, DB, seg)
    bears = {b: pair(DA, DB, None, bear=b) for b in V4_BEARS[seg]}
    o = dict(diff=p, maxdd=pair(DA, DB, seg, 'maxDD'), sub={s_: pair(DA, DB, s_) for s_ in SUBSEG[seg]}, bears=bears,
             T0=bool(p['median_pp'] >= 1.0 and p['n_ge025'] >= 14), V1=bool(p['n_pos'] >= 15), V2=bool(p['median_pp'] >= 2.0),
             V4=bool(all(v['median_pp'] >= -2.0 for v in bears.values())))
    if v3pp is not None:
        o['V3_diff'] = v3pp; o['V3'] = bool(v3pp['median_pp'] > 0)
    return o


TT = {}
for seg in ('train', 'valid'):
    v3pp = pair(V3[seg]['paths'][FROZEN], V3[seg]['paths']['CUR'], seg)
    TT[seg] = tests(PATHS[FROZEN], PATHS['CUR'], seg, v3pp)
    TT[seg]['seg_pass'] = bool(all(TT[seg][x] for x in ('T0', 'V1', 'V2', 'V3', 'V4')))
main_adopt = bool(TT['train']['T0'] and all(TT['valid'][x] for x in ('V1', 'V2', 'V3', 'V4')))
pt, pv = TT['train']['seg_pass'], TT['valid']['seg_pass']
comb = '長期通過（兩段一致）' if (pt and pv) else ('長期不通過（兩段一致）' if (not pt and not pv) else f"兩段不一致（訓練：{'通過' if pt else '不通過'}；驗證：{'通過' if pv else '不通過'}）")
final = '建議改出場' if (main_adopt and pt and pv) else '維持 E0（不改）'
verdict = dict(main_mapped=dict(rule='T0 用訓練段、V1～V4 用驗證段', T0_train=TT['train']['T0'], **{f'{x}_valid': TT['valid'][x] for x in ('V1', 'V2', 'V3', 'V4')},
                                overall='建議改出場' if main_adopt else '不改'),
               train_seg=dict({x: TT['train'][x] for x in ('T0', 'V1', 'V2', 'V3', 'V4')}, passed=pt),
               valid_seg=dict({x: TT['valid'][x] for x in ('T0', 'V1', 'V2', 'V3', 'V4')}, passed=pv),
               combined=comb, final=final)

# 描述：長期訓練段照原選法重選
sel = {c: pair(PATHS[c], PATHS['CUR'], 'train') for c in ('C1', 'C2', 'C3')}
order = sorted(sel, key=lambda c: (-sel[c]['median_pp'], -sel[c]['n_ge025'], ('C1', 'C2', 'C3').index(c)))
reselect = dict(scores=sel, order=order, pick=(order[0] if sel[order[0]]['median_pp'] >= 1.0 else 'CUR（不改）'),
                T0_if_picked=bool(sel[order[0]]['median_pp'] >= 1.0 and sel[order[0]]['n_ge025'] >= 14))
others = {c: {seg: dict(diff=pair(PATHS[c], PATHS['CUR'], seg), maxdd=pair(PATHS[c], PATHS['CUR'], seg, 'maxDD')) for seg in SEGS} for c in ('C1', 'C3')}
desc_c2 = {seg: dict(diff=pair(PATHS[FROZEN], PATHS['CUR'], seg), maxdd=pair(PATHS[FROZEN], PATHS['CUR'], seg, 'maxDD')) for seg in SEGS}
bears_c2 = {b: pair(PATHS[FROZEN], PATHS['CUR'], None, bear=b) for b in BEAR_KEYS}

med = lambda D, seg, f='CAGR': float(np.median([D[p][seg][f] for p in KEYS]))
summary = {k: dict(path_median={seg: med(PATHS[k], seg) for seg in SEGS}, path_median_cal={seg: med(PATHS[k], seg, 'CAGR_cal') for seg in ('train', 'valid', 'full')},
                   maxdd_median={seg: med(PATHS[k], seg, 'maxDD') for seg in SEGS},
                   bears_median={b: float(np.median([PATHS[k][p]['bears'][b] for p in KEYS])) for b in BEAR_KEYS},
                   main_path={seg: PATHS[k][MAINP][seg] for seg in SEGS}, main_path_bears=PATHS[k][MAINP]['bears'],
                   hold_mean_median=float(np.median([PATHS[k][p]['hold_mean'] for p in KEYS])), n_closed_median=float(np.median([PATHS[k][p]['n_closed'] for p in KEYS])),
                   main_trades=dict(n_closed=PATHS[k][MAINP]['n_closed'], hold_mean=PATHS[k][MAINP]['hold_mean'])) for k in ORDER}

# 成本 ×2（V3 不重跑）
X2 = {}
for seg in ('train', 'valid'):
    o = tests(PATHS_X2[FROZEN], PATHS_X2['CUR'], seg)
    X2[seg] = o
X2['full'] = dict(diff=pair(PATHS_X2[FROZEN], PATHS_X2['CUR'], 'full'))
X2['median'] = {k: {seg: med(PATHS_X2[k], seg) for seg in ('train', 'valid', 'full')} for k in ('CUR', FROZEN)}
X2['note'] = 'V3 未在成本×2 重跑（PREREG 第七節）'
SENS = dict(costx2=X2)
for key in ('v2|strict|B2', 'v3|strict|MASK'):
    SENS[key] = {seg: dict(CUR=SENS_MAIN['CUR'][key][seg]['CAGR'], C2=SENS_MAIN[FROZEN][key][seg]['CAGR'],
                           diff_pp=(SENS_MAIN[FROZEN][key][seg]['CAGR'] - SENS_MAIN['CUR'][key][seg]['CAGR']) * 100,
                           maxdd_diff_pp=(SENS_MAIN[FROZEN][key][seg]['maxDD'] - SENS_MAIN['CUR'][key][seg]['maxDD']) * 100) for seg in ('train', 'valid', 'full')}
SENS['main_v3_ref'] = {seg: dict(CUR=PATHS['CUR'][MAINP][seg]['CAGR'], C2=PATHS[FROZEN][MAINP][seg]['CAGR'],
                                 diff_pp=(PATHS[FROZEN][MAINP][seg]['CAGR'] - PATHS['CUR'][MAINP][seg]['CAGR']) * 100) for seg in ('train', 'valid', 'full')}
SENS['current_v2_eq_base_file_cents'] = acc['A0_v2_strict']['equal_cents']
SENS['data05_C_1001_1812'] = pair(PATHS[FROZEN], PATHS['CUR'], 'C_1001_1812')
for k in D4:
    for seg in BAN_SEGS:
        for n in (5, 10):
            D4[k][seg][f'ban{n}']['vs_base_pp'] = (D4[k][seg][f'ban{n}']['CAGR'] - D4[k][seg]['base_CAGR']) * 100
D4['C2_minus_CUR'] = {seg: dict(no_ban_pp=(D4[FROZEN][seg]['base_CAGR'] - D4['CUR'][seg]['base_CAGR']) * 100,
                                **{f'ban{n}_pp': (D4[FROZEN][seg][f'ban{n}']['CAGR'] - D4['CUR'][seg][f'ban{n}']['CAGR']) * 100 for n in (5, 10)}) for seg in BAN_SEGS}
e50_stats = {seg: {x: LB.window(E50, a, b)[x] for x in ('CAGR', 'CAGR_cal', 'maxDD')} for seg, (a, b) in SEGS.items()}
e50_bears = {k: v['mdd'] for k, v in LB.bears(E50).items()}
if not DRY:
    for k in ('CUR', FROZEN):
        rep = T.report(MAINRES[k].nav, N_TRIALS, bench=BASE_NAV)
        MAININFO[k]['train_valid'] = {s_: {x: rep['train_valid'][s_][x] for x in ('CAGR', 'CAGR_cal', 'maxDD', 'sharpe', 'calmar', 'dsr')} for s_ in rep['train_valid']}
        MAININFO[k]['dsr_N'] = N_TRIALS
        del rep

res.update(acceptance=acc, n_new_trials=n_new, n_trials=N_TRIALS, ledger_start=LEDGER_START, verdict=verdict, tests=TT, reselect_long_train=reselect,
           c2_vs_cur_desc=desc_c2, c2_vs_cur_bears=bears_c2, others_vs_cur=others, summary=summary, main_info=MAININFO, V3={s_: {x: V3[s_][x] for x in ('top5', 'block_union')} for s_ in V3},
           V3_paths=V3, D4=D4, sensitivity=SENS, e0050=e50_stats, e0050_bears=e50_bears, paths=PATHS, paths_x2=PATHS_X2,
           hook_warning_counts_total=dict(WARN), hook_warning_runs=WARN_RUNS, n_runs=RUNS[0])

# ================================================================ 寫檔
nmc = {'base_v3_nohook': BASE_NAV.to_numpy(), 'base_x2_nohook': base_x2_nav.to_numpy(), 'e0050': E50.to_numpy(),
       'CUR_v3_main': NAVS['CUR'][MAINP], 'C2_v3_main': NAVS[FROZEN][MAINP], 'C2_x2_main': NAVS_X2[FROZEN][MAINP]}
nm = pd.DataFrame(nmc, index=IDX_NAV); nm.index.name = 'date'
nm.to_csv(OUTDIR / 'nav_main.csv.gz', float_format='%.6f')
fam = {f'{k}|{p}': NAVS[k][p] for k in ORDER for p in KEYS}
fam.update({f'{k}|x2|{p}': NAVS_X2[k][p] for k in ('CUR', FROZEN) for p in KEYS})
nf = pd.DataFrame(fam, index=IDX_NAV); nf.index.name = 'date'
nf.to_csv(OUTDIR / 'navs_family.csv.gz', float_format='%.2f')
res['meta'] = dict(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss(), n_runs=RUNS[0], n_runs_note='程式 run() 計數；另 A2 的 T.paths20() 內部 20 次未計入',
                   nav_main_cols=list(nm.columns), navs_family_cols_n=int(nf.shape[1]), finished=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=lambda x: x.item() if hasattr(x, 'item') else str(x)))
if DRY:
    log('（乾跑：以下判定字串來自合成亂數，無意義）')
log('verdict:', json.dumps(verdict, ensure_ascii=False))
log('done', json.dumps(res['meta'], ensure_ascii=False))
LOGF.close()
