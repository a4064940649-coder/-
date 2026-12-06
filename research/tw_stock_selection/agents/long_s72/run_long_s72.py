#!/usr/bin/env python3
"""LONG-S72 主程式（正式只跑一次）：S72「SURGE 安慰劑檢定」用 longtool（2008～2026 長期引擎；v3 主、v2／成本敏感度）重跑。
規格見 PREREG.txt（sha256 在 PREREG.sha256）；本檔 sha256 在 CODE.sha256。results.json 已存在就拒跑。
  python3 -I -B run_long_s72.py          正式跑（輸出寫本資料夾；逐工作結果寫 scratchpad/long_s72/ck.jsonl，中斷可續跑）
  python3 -I -B run_long_s72.py --dry    乾跑：longtool.run 換成「真的產生訊號（呼叫 selector）、淨值用合成亂數」的假引擎，次數縮小，
                                         只測試 selector、驗收 A1（訊號層）、彙總與寫檔；輸出寫 scratchpad/long_s72_dry/，不看任何真實帳戶報酬。
                                         另外只計時一次無掛勾原版 T.run()（＝已公布基底），只印秒數。
所有格只用 selector 掛勾（不讀 navO／cash／v50／B／eq／sv／u）。"""
import sys, json, hashlib, time, gc, resource
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
AG = H.parent
DRY = '--dry' in sys.argv
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad')
OUTDIR = SCR / 'long_s72_dry' if DRY else H
CKDIR = SCR / ('long_s72_dry' if DRY else 'long_s72')
OUTDIR.mkdir(parents=True, exist_ok=True); CKDIR.mkdir(parents=True, exist_ok=True)
OUT = OUTDIR / 'results.json'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
if not DRY:
    assert not OUT.exists(), 'results.json 已存在：本題只跑一次，拒絕重跑'
    assert sha(H / 'PREREG.txt') == (H / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與 PREREG.sha256 不符'
    for line in (H / 'CODE.sha256').read_text().splitlines():
        if line.strip():
            h_, f_ = line.split()[:2]
            assert sha(H / f_) == h_, f'{f_} 與 CODE.sha256 不符'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                            # noqa: E402
from longtool import LB, K                                      # noqa: E402

t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
MEM_STOP_MB = 5000
N_TRIALS_LEDGER = 4355                                          # trial_ledger.csv 最後一列（LONG-S17）；本題計 0 格（描述性，同原 S72）
N_TRIALS_ADDED = 0
T.COSTS['strict_x125'] = dict(cmult=1.25, xslip=0.003, oddx=0.0)   # 記憶體內加鍵（照 strict_x2 只放大 cmult），不改任何檔
T.COST_KEYS['x125'] = 'strict_x125'
VAR = {'v3s': ('v3', 'strict'), 'v3x125': ('v3', 'x125'), 'v3x2': ('v3', 'x2'), 'v2s': ('v2', 'strict')}
N1, N1P, N2, N6 = (12, 3, 6, 6) if DRY else (300, 30, 300, 300)
DET = ['P3_RET20', 'P3_RET60', 'P3_MOM12_1', 'P4_REVERSE', 'P5_YOY']
SHIFTS = list(K.SHIFTS); CAPS = list(K.CAPS)
assert SHIFTS == [0, 1, 2, 3] and [int(c) for c in CAPS] == [600000, 800000, 1000000, 1500000, 2000000]
PKEY = lambda cap, s: f'{int(cap / 1e4)}萬|+{s}'
KEYS = [PKEY(cap, s) for s in SHIFTS for cap in CAPS]
MAINP = PKEY(1e6, 0)
WINS = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'full': ('2008-01', '2026-10'),
        'A_0801_1506': ('2008-01', '2015-06'), 'B_1507_1812': ('2015-07', '2018-12'), 'orig_1507_2610': ('2015-07', '2026-10'),
        'o16_18': ('2016-01', '2018-12'), 'o19_23': ('2019-01', '2023-12'), 'o24_26': ('2024-01', '2026-10'), 'd05_1003_1812': ('2010-03', '2018-12')}
JUDGE = ['train', 'valid', 'full']
CONVS = ('CAGR', 'CAGR_cal')

P, U = T.panel()
RT = T.surge_rt('B2')
MONTHS = list(RT['S'].index)
MPOS = {str(m): i for i, m in enumerate(MONTHS)}
NM, N = len(MONTHS), P.N
assert list(RT['S'].columns) == list(P.COLS), 'SURGE 表欄位與面板不同'
G = P.G
Rv = K.S71.rev_table(P.COLS)
with np.errstate(divide='ignore', invalid='ignore'):
    YOY = (Rv / Rv.shift(12) - 1).replace([np.inf, -np.inf], np.nan)
YOY[YOY.index.year == 2013] = np.nan                            # IFRS 斷點，同原 S72／s17lib
YOY = YOY.reindex(RT['S'].index).to_numpy()
del Rv; gc.collect()
print('載入', f'{time.time() - t_all:.0f}s', rss(), 'MB', 'T', P.T, 'N', N, 'NM', NM, 'DRY', DRY, flush=True)


def mom(k, a, b):
    """還原收盤 G[k−a] ÷ G[k−b] − 1（列數不足＝缺值）；只用 ≤ k 的列。"""
    if k - b < 0:
        return np.full(N, np.nan)
    with np.errstate(divide='ignore', invalid='ignore'):
        r = G[k - a] / G[k - b] - 1
    r[~np.isfinite(r)] = np.nan
    return r


def rand_scores(kind, draw):
    """P1／P6：每月獨立均勻亂數；P2：每檔股票的分數持續 3 個月才重抽（相位錯開）。回傳 (NM, N)。種子同原 S72。"""
    if kind in ('P1', 'P6'):
        return np.random.default_rng([72, 1 if kind == 'P1' else 6, draw]).random((NM, N))
    rng = np.random.default_rng([72, 2, draw])
    ph = rng.integers(0, 3, N)
    Q = rng.random((NM, N))
    for mi in range(1, NM):
        keep = (mi + ph) % 3 != 0
        Q[mi, keep] = Q[mi - 1, keep]
    return Q


def make_selector(kind, draw=0, a1=None):
    """工廠（每次 run 重建）。q＝排序分數；合格＝ctx.eligible（股池＋遮罩後 SURGE 有值）且 q 有值且還原收盤 > 60 日線；
    L_MA 依 q 由大到小（stable）；名單＝前 10 名中 RET20 > 0.10（不遞補；P6 改為取前 n＝現行同月檔數、不限前 10）；keep＝L_MA 前 20 名（P6 另 ∪ 名單）。"""
    Q = rand_scores(kind, draw) if kind in ('P1', 'P2', 'P6') else None

    def sel(c):
        k = c.k; s = c.score
        if kind == 'CUR':
            q = s
        elif Q is not None:
            q = Q[MPOS[c.month]]
        elif kind == 'P3_RET20':
            q = P.RET20[k]
        elif kind == 'P3_RET60':
            q = mom(k, 0, 60)
        elif kind == 'P3_MOM12_1':
            q = mom(k, 21, 252)
        elif kind == 'P4_REVERSE':
            q = -s
        elif kind == 'P5_YOY':
            q = YOY[MPOS[c.month]]
        else:
            raise ValueError(kind)
        ok = c.eligible & np.isfinite(q) & P.F_MA60[k]
        idx = np.flatnonzero(ok)
        o = idx[np.argsort(-q[idx], kind='stable')]
        r20 = P.RET20[k]
        if kind == 'P6':
            passed = o[r20[o] > 0.10]
            tg = [int(j) for j in passed[:len(c.default_targets)]]
            keep = list(dict.fromkeys([int(j) for j in o[:20]] + tg))
        else:
            pool = o[:10]
            tg = [int(j) for j in pool[r20[pool] > 0.10][:10]]
            keep = [int(j) for j in o[:20]]
        if a1 is not None:
            a1['n'] += 1
            if tg != [int(j) for j in c.default_targets] or keep != [int(j) for j in c.default_keep]:
                a1['bad'] += 1
        return dict(targets=tg, keep=keep)
    return sel


# ---------------------------------------------------------------- 乾跑用假引擎（訊號是真的，淨值是合成亂數）
if DRY:
    _real_run = T.run
    _IDX = LB.base_nav('v3').index
    ts = time.time(); _r = _real_run(); T_REAL = round(time.time() - ts, 2); del _r; gc.collect()
    print('乾跑：真實無掛勾原版單次執行秒數', T_REAL, '（不印任何報酬）', flush=True)
    _cnt = [0]

    def _fake_run(selector=None, shift=0, capital=1e6, version='v3', cost='strict', rule='B2', **kw):
        S2, score, sg = T._signal(P, U, T.surge_rt(rule), shift, selector)    # 真的呼叫 selector
        _cnt[0] += 1
        rng = np.random.default_rng([9, _cnt[0]])
        nav = pd.Series(capital * np.cumprod(1 + rng.normal(0.0006, 0.013, len(_IDX))), index=_IDX)
        tr = pd.DataFrame(dict(why=['E0'] * 5 + ['open_end'], code=['x'] * 6, hold_days=[20] * 6))
        st = dict(n_buy=6, avg_npos=3.0, avg_idle_frac=0.5, buy_val=float(capital * 3))
        sigs = [dict(month=i['month'], sig_date=i['sig_date'], targets=' '.join(i['targets'])) for i in S2['info']]
        return SimpleNamespace(nav=nav, trades=tr, trades_j=tr, daily=pd.DataFrame(index=_IDX), stats=st, hook_warning_counts={}, hook_warnings=[],
                               signals=sigs, meta=dict(version=version, cost=cost, engine_sha='dry'))
    T.run = _fake_run                                            # paths20 也會用到

WARN = Counter(); NRUN = [0]; WARN_RUNS = []


def run(**kw):
    r = T.run(**kw)
    NRUN[0] += 1
    if r.hook_warning_counts:
        WARN.update(r.hook_warning_counts); WARN_RUNS.append(dict(run=NRUN[0], kw={k: str(v) for k, v in kw.items()}, counts=dict(r.hook_warning_counts)))
    if rss() > MEM_STOP_MB:
        raise SystemExit(f'記憶體超過 {MEM_STOP_MB}MB，停止')
    return r


per_of = lambda d: 'A_0801_1506' if d < '2015-07-01' else ('B_1507_1812' if d < '2019-01-01' else 'valid')


def pstats(r):
    nav = r.nav; o = {}
    for w, (a, b) in WINS.items():
        x = LB.window(nav, a, b)
        o[w] = dict(CAGR=x['CAGR'], CAGR_cal=x['CAGR_cal'], maxDD=x['maxDD'])
    br = LB.bears(nav)
    o['bears'] = {k: v['mdd'] for k, v in br.items()}
    o['bears_ret'] = {k: v['seg_ret'] for k, v in br.items()}
    o['yearly'] = {str(y): v for y, v in LB.yearly(nav).items()}
    tr = r.trades; cl = tr[tr['why'] != 'open_end'] if len(tr) else tr
    yrs = (nav.index[-1] - nav.index[0]).days / 365.25
    ntg = [len(x['targets'].split()) for x in r.signals]
    lp = {}
    for p in ('A_0801_1506', 'B_1507_1812', 'valid'):
        n = [len(x['targets'].split()) for x in r.signals if per_of(x['sig_date']) == p]
        lp[p] = dict(n_months=len(n), list_mean=float(np.mean(n)) if n else float('nan'), zero_months=int(sum(1 for z in n if z == 0)))
    st = r.stats
    o['turn'] = dict(final=float(nav.iloc[-1]), n_trades=int(len(tr)), n_closed=int(len(cl)),
                     hold_mean=float(cl['hold_days'].mean()) if len(cl) else float('nan'),
                     avg_npos=float(st.get('avg_npos', np.nan)), avg_idle=float(st.get('avg_idle_frac', np.nan)),
                     turnover=float(st.get('buy_val', np.nan) / nav.mean() / yrs), n_buy=int(st.get('n_buy', 0)),
                     n_tgt_mean=float(np.mean(ntg)) if ntg else float('nan'), zero_months=int(sum(1 for z in ntg if z == 0)), n_sigmonths=len(ntg), lists=lp)
    return o


def run_task(task):
    """task＝(kind, draw, var, allp)。回傳 (結果 dict, 主路徑淨值 ndarray 或 None)。"""
    kind, draw, var, allp = task
    version, cost = VAR[var]
    out = {}; nav_main = None
    for s in (SHIFTS if allp else [0]):
        for cap in (CAPS if allp else [1e6]):
            r = run(version=version, cost=cost, shift=s, capital=cap, selector=make_selector(kind, draw))
            key = PKEY(cap, s)
            out[key] = pstats(r)
            if key == MAINP:
                nav_main = r.nav.to_numpy().copy()
            del r
    gc.collect()
    return dict(kind=kind, draw=int(draw), var=var, allp=bool(allp), paths=out, rss=rss()), nav_main


res = dict(PREREG_sha256=(sha(H / 'PREREG.txt') if not DRY else 'dry'), dry=DRY, n_trials=dict(ledger=N_TRIALS_LEDGER, added=N_TRIALS_ADDED, cumulative=N_TRIALS_LEDGER + N_TRIALS_ADDED),
           code_sha256={'run_long_s72.py': sha(H / 'run_long_s72.py')},
           ref_sha256={'longtool.py': sha(AG / 'long_tool' / 'longtool.py'), 'longlib.py': sha(AG / 'long_base_v3' / 'longlib.py')},
           n_draws=dict(P1=N1, P1_paths20=N1P, P2=N2, P6=N6), path_keys=KEYS, main_path=MAINP, windows=WINS, costs_added={'strict_x125': T.COSTS['strict_x125']})

# ---------------------------------------------------------------- 驗收
acc = {}
rnd = lambda s: np.round(np.asarray(s, float), 2)
base = run()
res['engine_sha'] = base.meta['engine_sha']
n0 = base.nav
b3 = LB.load_base('v3')['navC']
acc['A0'] = dict(same_index=bool(b3.index.equals(n0.index)), n_days=int(len(b3)),
                 max_abs_diff_cents=float(np.abs(rnd(n0.to_numpy()) - rnd(b3.reindex(n0.index).to_numpy())).max()) if len(n0) == len(b3) else None,
                 final=float(n0.iloc[-1]), n_trades=int(len(base.trades)))
acc['A0']['pass'] = bool(acc['A0']['same_index'] and acc['A0']['max_abs_diff_cents'] == 0.0)
a1 = {}
for s in SHIFTS:
    cnt = dict(n=0, bad=0)
    T._signal(P, U, RT, s, make_selector('CUR', 0, a1=cnt))
    a1[s] = cnt
acc['A1'] = dict(per_shift=a1, pass_=bool(all(v['bad'] == 0 and v['n'] > 0 for v in a1.values())))
assert acc['A1']['pass_'], f'驗收 A1 失敗：{a1}'
cur = run(selector=make_selector('CUR'))
acc['A2'] = dict(bitwise_vs_A0=bool(np.array_equal(cur.nav.to_numpy(), n0.to_numpy()) and cur.nav.index.equals(n0.index)),
                 max_abs_diff_cents_vs_file=float(np.abs(rnd(cur.nav.to_numpy()) - rnd(b3.reindex(cur.nav.index).to_numpy())).max()),
                 n_trades=int(len(cur.trades)), n_trades_base=int(len(base.trades)))
acc['A2']['pass'] = bool(acc['A2']['bitwise_vs_A0'] and acc['A2']['max_abs_diff_cents_vs_file'] == 0.0 and acc['A2']['n_trades'] == acc['A2']['n_trades_base'])
CURNAV = {'v3s': cur.nav}
CURSTD = {'v3s': pstats(cur)}
acc['A3'] = {}
for var, fname in (('v3x2', ('v3', 'x2')), ('v2s', ('v2', 'strict')), ('v3x125', None)):
    version, cost = VAR[var]
    bv = run(version=version, cost=cost)
    cv = run(version=version, cost=cost, selector=make_selector('CUR'))
    d = dict(bitwise_vs_nohook=bool(np.array_equal(cv.nav.to_numpy(), bv.nav.to_numpy())))
    if fname is not None:
        bf = LB.load_base(*fname)['navC']
        d['max_abs_diff_cents_vs_file'] = float(np.abs(rnd(cv.nav.to_numpy()) - rnd(bf.reindex(cv.nav.index).to_numpy())).max())
        d['pass'] = bool(d['bitwise_vs_nohook'] and d['max_abs_diff_cents_vs_file'] == 0.0 and bf.index.equals(cv.nav.index))
    else:
        d['pass'] = d['bitwise_vs_nohook']
    acc['A3'][var] = d
    CURNAV[var] = cv.nav; CURSTD[var] = pstats(cv)
    del bv, cv; gc.collect()
p_nohook = T.paths20()
cur20, _ = run_task(('CUR', 0, 'v3s', True))
acc['A4'] = dict(final_bitwise=bool(all(p_nohook['paths'][k]['final_nav'] == cur20['paths'][k]['turn']['final'] for k in KEYS)))
acc['A4']['pass'] = acc['A4']['final_bitwise']
acc['all_pass'] = bool(acc['A0']['pass'] and acc['A1']['pass_'] and acc['A2']['pass'] and all(v['pass'] for v in acc['A3'].values()) and acc['A4']['pass'])
res['acceptance'] = acc
print('驗收', json.dumps(acc, ensure_ascii=False), f'{time.time() - t_all:.0f}s', rss(), 'MB', flush=True)
if not DRY:
    assert acc['all_pass'], '驗收失敗：停止，不跑任何安慰劑'
del base, cur, p_nohook; gc.collect()
BENCH = T.bench_nav()

# ---------------------------------------------------------------- 工作清單（逐工作寫 ck.jsonl，可續跑）
tasks = [('P1', i, 'v3s', i < N1P) for i in range(N1)]
tasks += [('P1', i, v, False) for v in ('v3x125', 'v3x2', 'v2s') for i in range(N1)]
tasks += [('P2', i, 'v3s', False) for i in range(N2)] + [('P6', i, 'v3s', False) for i in range(N6)]
tasks += [(k, 0, 'v3s', True) for k in DET]
CK = CKDIR / 'ck.jsonl'
done = {}; NAVS = {}
tkey = lambda t: f'{t[0]}|{t[1]}|{t[2]}|{int(t[3])}'
if CK.exists():
    for ln in CK.read_text().splitlines():
        try:
            r = json.loads(ln)
        except Exception:
            continue
        kk = tkey((r['kind'], r['draw'], r['var'], r['allp']))
        done[kk] = r
        if r.get('nav') is not None:
            NAVS[kk] = np.asarray(r['nav'], float)
        r['nav'] = None
res['resumed_from_checkpoint'] = len(done)
todo = [t for t in tasks if tkey(t) not in done]
print('工作', len(tasks), '已完成', len(done), '待跑', len(todo), flush=True)
with open(CK, 'a') as fh:
    for i, t in enumerate(todo):
        r, nv = run_task(t)
        kk = tkey(t)
        save_nav = (t[2] == 'v3s')
        r['nav'] = [round(float(x), 2) for x in nv] if (save_nav and nv is not None) else None
        done[kk] = r
        if r['nav'] is not None:
            NAVS[kk] = np.asarray(r['nav'], float)
        fh.write(json.dumps(r, ensure_ascii=False) + '\n'); fh.flush()
        r['nav'] = None                                          # 淨值已存在 NAVS，省記憶體
        if i % 50 == 0 or i == len(todo) - 1:
            print(i, kk, f'{time.time() - t_all:.0f}s', rss(), 'MB', flush=True)

# ---------------------------------------------------------------- 彙總
ORDER = {'SURGE 有明確貢獻': 2, '有貢獻但小': 1, '看不出 SURGE 的貢獻': 0}


def dist(vals, curv):
    a = np.asarray(vals, float); n = len(a)
    return dict(n=n, median=float(np.median(a)), mean=float(a.mean()), p5=float(np.percentile(a, 5)), p95=float(np.percentile(a, 95)),
                min=float(a.min()), max=float(a.max()), current=float(curv), current_minus_median_pp=float((curv - np.median(a)) * 100),
                current_percentile=float((a < curv).mean() * 100), n_ge_current=int((a >= curv).sum()), p_one_sided=float((1 + (a >= curv).sum()) / (n + 1)))


def verdict(d):
    if d['p_one_sided'] < 0.05 and d['current_minus_median_pp'] >= 5:
        return 'SURGE 有明確貢獻'
    if d['p_one_sided'] < 0.05:
        return '有貢獻但小'
    return '看不出 SURGE 的貢獻'


def conservative(v1, v2):
    return v1 if ORDER[v1] <= ORDER[v2] else v2


get = lambda kind, i, var, allp=None: done[tkey((kind, i, var, allp if allp is not None else (kind == 'P1' and var == 'v3s' and i < N1P)))]
E50W = {w: dict(CAGR=LB.window(BENCH, a, b)['CAGR'], CAGR_cal=LB.window(BENCH, a, b)['CAGR_cal'], maxDD=LB.window(BENCH, a, b)['maxDD']) for w, (a, b) in WINS.items()}
E50B = {k: v['mdd'] for k, v in LB.bears(BENCH).items()}
res['e0050'] = dict(windows=E50W, bears=E50B, yearly={str(y): v for y, v in LB.yearly(BENCH).items()})
res['current'] = {var: CURSTD[var] for var in VAR}
res['current_paths20'] = cur20['paths']


def block(kind, n, var):
    rs = [get(kind, i, var)['paths'][MAINP] for i in range(n)]
    cs = CURSTD[var]
    o = dict(windows={}, verdicts={})
    for w in WINS:
        o['windows'][w] = {m: dist([r[w][m] for r in rs], cs[w][m]) for m in ('CAGR', 'CAGR_cal', 'maxDD')}
        vs = {c: verdict(o['windows'][w][c]) for c in CONVS}
        o['verdicts'][w] = dict(by_conv=vs, combined=conservative(vs['CAGR'], vs['CAGR_cal']), differ=bool(vs['CAGR'] != vs['CAGR_cal']),
                                judged=(w in JUDGE))
    o['bears'] = {b: dist([r['bears'][b] for r in rs], cs['bears'][b]) for b in LB.BEARS}
    o['bears_ret'] = {b: dist([r['bears_ret'][b] for r in rs], cs['bears_ret'][b]) for b in LB.BEARS}
    o['yearly'] = {y: dist([r['yearly'][y] for r in rs], cs['yearly'][y]) for y in cs['yearly']}
    tk = ('n_closed', 'hold_mean', 'avg_npos', 'avg_idle', 'turnover', 'n_tgt_mean', 'zero_months')
    o['turn'] = dict(current={k: cs['turn'][k] for k in tk}, median={k: float(np.nanmedian([r['turn'][k] for r in rs])) for k in tk},
                     lists_median={p: float(np.nanmedian([r['turn']['lists'][p]['list_mean'] for r in rs])) for p in ('A_0801_1506', 'B_1507_1812', 'valid')},
                     lists_current={p: cs['turn']['lists'][p]['list_mean'] for p in ('A_0801_1506', 'B_1507_1812', 'valid')},
                     zero_months_median={p: float(np.median([r['turn']['lists'][p]['zero_months'] for r in rs])) for p in ('A_0801_1506', 'B_1507_1812', 'valid')},
                     zero_months_current={p: cs['turn']['lists'][p]['zero_months'] for p in ('A_0801_1506', 'B_1507_1812', 'valid')})
    o['draws_main'] = {w: {m: [r[w][m] for r in rs] for m in ('CAGR', 'CAGR_cal', 'maxDD')} for w in WINS}
    return o


R = {}
for var in VAR:
    R[f'P1_{var}'] = block('P1', N1, var)
R['P2_v3s'] = block('P2', N2, 'v3s')
R['P6_v3s'] = block('P6', N6, 'v3s')
res['placebo'] = R

# 20 條路徑（P1 次序 0～N1P−1）
cp = cur20['paths']
pmed = lambda paths, w, m: float(np.median([paths[k][w][m] for k in KEYS]))
p20 = {}
for w in WINS:
    p20[w] = {}
    for m in CONVS:
        meds = [pmed(get('P1', i, 'v3s', True)['paths'], w, m) for i in range(N1P)]
        p20[w][m] = dict(draw_medians=dist(meds, pmed(cp, w, m)),
                         all_paths=dist([get('P1', i, 'v3s', True)['paths'][k][w][m] for i in range(N1P) for k in KEYS], pmed(cp, w, m)),
                         paired_diff_pp=[float(np.median([(cp[k][w][m] - get('P1', i, 'v3s', True)['paths'][k][w][m]) * 100 for k in KEYS])) for i in range(N1P)])
        pd_ = p20[w][m]['paired_diff_pp']
        p20[w][m]['paired_diff_summary'] = dict(median=float(np.median(pd_)), min=float(min(pd_)), max=float(max(pd_)), n_pos=int(sum(1 for x in pd_ if x > 1e-9)))
    p20[w]['maxDD_draw_medians'] = dist([pmed(get('P1', i, 'v3s', True)['paths'], w, 'maxDD') for i in range(N1P)], pmed(cp, w, 'maxDD'))
res['P1_paths20'] = p20
res['current_paths20_median'] = {w: {m: pmed(cp, w, m) for m in ('CAGR', 'CAGR_cal', 'maxDD')} for w in WINS}

# 確定性排名
p1s = {w: {m: np.array([get('P1', i, 'v3s')['paths'][MAINP][w][m] for i in range(N1)]) for m in CONVS} for w in WINS}
p1p = {w: {m: np.array([pmed(get('P1', i, 'v3s', True)['paths'], w, m) for i in range(N1P)]) for m in CONVS} for w in WINS}
DT = {}
for k in DET:
    r = done[tkey((k, 0, 'v3s', True))]['paths']
    o = dict(main={w: r[MAINP][w] for w in WINS}, paths20_median={w: {m: pmed(r, w, m) for m in ('CAGR', 'CAGR_cal', 'maxDD')} for w in WINS},
             bears=r[MAINP]['bears'], turn={kk: r[MAINP]['turn'][kk] for kk in ('n_closed', 'hold_mean', 'avg_npos', 'avg_idle', 'turnover', 'n_tgt_mean', 'zero_months')},
             lists=r[MAINP]['turn']['lists'], vs_current={}, pct_in_P1_main={}, pct_in_P1_paths20={})
    for w in WINS:
        d = np.array([(r[kk][w]['CAGR'] - cp[kk][w]['CAGR']) * 100 for kk in KEYS])
        o['vs_current'][w] = dict(n_pos=int((d > 1e-9).sum()), median_pp=float(np.median(d)))
        o['pct_in_P1_main'][w] = {m: float((p1s[w][m] < r[MAINP][w][m]).mean() * 100) for m in CONVS}
        o['pct_in_P1_paths20'][w] = {m: float((p1p[w][m] < pmed(r, w, m)).mean() * 100) for m in CONVS}
    DT[k] = o
res['deterministic'] = DT

# 拆解（v3 嚴、主路徑）
dec = {}
for w in WINS:
    dec[w] = {}
    for m in CONVS:
        med = R['P1_v3s']['windows'][w][m]['median']; c = CURSTD['v3s'][w][m]; e = E50W[w][m]
        dec[w][m] = dict(e0050=e * 100, shell_P1_median=med * 100, current=c * 100, shell_minus_0050_pp=(med - e) * 100,
                         surge_minus_shell_pp=(c - med) * 100, current_minus_0050_pp=(c - e) * 100)
res['decomposition'] = dec

# 判定總結
VD = {var: {w: R[f'P1_{var}']['verdicts'][w]['combined'] for w in WINS} for var in VAR}
tr_, va_ = VD['v3s']['train'], VD['v3s']['valid']
if tr_ == va_ == 'SURGE 有明確貢獻':
    head = '長期成立：2008～2018 與 2019 後都成立'
elif va_ == 'SURGE 有明確貢獻':
    head = f'只在 2019 後成立（2008～2018 訓練段：{tr_}）'
elif tr_ == 'SURGE 有明確貢獻':
    head = f'只在 2008～2018 成立（2019 後驗證段：{va_}）'
else:
    head = f'長期不成立（訓練段：{tr_}；驗證段：{va_}）'
stab = {w: [var for var in VAR if var != 'v3s' and VD[var][w] != VD['v3s'][w]] for w in JUDGE + ['d05_1003_1812']}
res['verdict'] = dict(headline=head, by_period_v3s={w: VD['v3s'][w] for w in JUDGE}, full=VD['v3s']['full'],
                      sensitivity={var: {w: VD[var][w] for w in JUDGE + ['d05_1003_1812']} for var in VAR},
                      unstable_vs=stab, data05_window=VD['v3s']['d05_1003_1812'],
                      P2_v3s={w: R['P2_v3s']['verdicts'][w]['combined'] for w in JUDGE}, P6_v3s={w: R['P6_v3s']['verdicts'][w]['combined'] for w in JUDGE})
res['hook_warnings'] = dict(total=dict(WARN), runs=WARN_RUNS[:50])
res['resources'] = dict(n_runs=NRUN[0], seconds=round(time.time() - t_all), peak_rss_mb=rss(), mem_stop_mb=MEM_STOP_MB)
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float))

# ---------------------------------------------------------------- 淨值檔
idx = CURNAV['v3s'].index
nm = pd.DataFrame({'e0050': (BENCH / BENCH.iloc[0] * 1e6).reindex(idx).to_numpy()}, index=idx)
for var in VAR:
    nm[f'CUR_{var}'] = CURNAV[var].reindex(idx).to_numpy()
for k in DET:
    nm[k] = NAVS[tkey((k, 0, 'v3s', True))]
nm.index.name = 'date'
nm.to_csv(OUTDIR / 'nav_main.csv.gz', float_format='%.2f', compression='gzip')
n1 = pd.DataFrame({f'P1_{i}': NAVS[tkey(('P1', i, 'v3s', i < N1P))] for i in range(N1)}, index=idx); n1.index.name = 'date'
n1.to_csv(OUTDIR / 'nav_p1_v3.csv.gz', float_format='%.2f', compression='gzip')
n26 = pd.DataFrame({**{f'P2_{i}': NAVS[tkey(('P2', i, 'v3s', False))] for i in range(N2)}, **{f'P6_{i}': NAVS[tkey(('P6', i, 'v3s', False))] for i in range(N6)}}, index=idx)
n26.index.name = 'date'
n26.to_csv(OUTDIR / 'nav_p2p6_v3.csv.gz', float_format='%.2f', compression='gzip')
del n1, n26; gc.collect()
print('完成', f'{time.time() - t_all:.0f}s', 'run 次數', NRUN[0], '峰值', rss(), 'MB', 'hook 警告', dict(WARN), flush=True)
print(json.dumps(dict(verdict=res['verdict'], decomposition={w: dec[w] for w in JUDGE}), ensure_ascii=False, indent=1), flush=True)
