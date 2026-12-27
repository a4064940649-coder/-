#!/usr/bin/env python3
"""稽核部：N07b 迭代收斂計數（真實引擎＋假價格，不算真實報酬）。沙盒由 n07b_synth_engine_run.py setup 建好後才能用。
用法：python3 -I -B n07b_gap_probe.py <沙盒> probe 2 [preload]；有 preload＝訓練段，沒有＝驗證段。股價水準改 synth() 的 p0 與日報酬平均：甲＝15～150、0.0004、下限 0.5；乙＝10～60、0.0002、下限 5。"""
import sys, os, json, shutil, subprocess, runpy, hashlib, time, importlib.util
from pathlib import Path
R = Path('/home/user/-/research/tw_stock_selection'); os.environ['GIT_NO_LAZY_FETCH'] = '1'
SB = Path(sys.argv[1]).resolve(); step = sys.argv[2]; Q = SB / 'tw'; D = Q / 'agents/n07b_bear_contra_cap'; sha = lambda b: hashlib.sha256(b).hexdigest()
if step == 'setup':
    assert not SB.exists(), '沙盒須是全新資料夾'
    (Q / 'agents').mkdir(parents=True); (Q / 'governance').mkdir()
    for p in R.iterdir():
        if p.name not in ('agents', 'governance'): (Q / p.name).symlink_to(p)
    for p in (R / 'agents').iterdir():
        if p.name != D.name: (Q / 'agents' / p.name).symlink_to(p)
    c = sys.argv[3] if len(sys.argv) > 3 else 'HEAD'; D.mkdir()
    g = lambda *a: subprocess.run(['git', '--no-optional-locks', '-C', str(R), *a], capture_output=True, check=True).stdout
    for n in g('ls-tree', '--full-tree', '--name-only', f'{c}:research/tw_stock_selection/agents/n07b_bear_contra_cap').decode().split():
        if n.startswith(('K_CHECKS', 'RUN_LOG_TRAIN')): continue
        (D / n).write_bytes(g('show', f'{c}:research/tw_stock_selection/agents/n07b_bear_contra_cap/{n}'))
    lock = sha((D / 'CODE_TRAIN.sha256').read_bytes())[:12]
    dec = (R / 'governance/DECISIONS.md').read_text(encoding='utf-8').rstrip('\n').split('\n')
    dec = [x for x in dec if lock not in x] + [f'| x | D-99{i} | 放行執行：N07b {p}，CODE_TRAIN.sha256 {lock} | 假 |' for i, p in enumerate(('k_checks', 'train', 'validate'))]
    (Q / 'governance/DECISIONS.md').write_text('\n'.join(dec) + '\n', encoding='utf-8')
    for p in (R / 'governance').iterdir():
        if p.name != 'DECISIONS.md' and p.name != 'trial_registry.csv': (Q / 'governance' / p.name).symlink_to(p)
    shutil.copy(R / 'governance/trial_registry.csv', Q / 'governance/trial_registry.csv'); sys.exit()
nr = int(sys.argv[3]) if len(sys.argv) > 3 else 2; pre = 'preload' in sys.argv
sys.path.insert(0, str(D)); sys.argv = [str(D / f'{step}.py')]
import numpy as np, pandas as pd, n07blib as L
assert Path(L.__file__).resolve().parent == D
L.SCR = SB / 'scr'; L.SCR.mkdir(exist_ok=True); L.committed = lambda p: True; L.N_RND = 2; L.RND_FAIL_PCT = 100 if hasattr(L, 'RND_FAIL_PCT') else None; L.GAP_TEST = None


def synth(out):
    """假面板。"""
    z = np.load(SB / 'real_skeleton.npz', allow_pickle=False); has, MK, IDX, COLS = z['has'], z['MK'], z['IDX'], z['COLS']; T, N = has.shape
    rng = np.random.default_rng(20261228); p0 = rng.uniform(10, 60, N); r = np.clip(rng.normal(0.0002, 0.02, (T, N)), -0.095, 0.095); r[~has] = 0; r[0] = 0
    C = np.maximum(np.round(p0 * np.exp(np.cumsum(np.log1p(r), axis=0)), 2), 5.0); prev = np.vstack([C[:1], C[:-1]]); o = np.round(prev * (1 + np.clip(r * rng.random((T, N)), -0.09, 0.09)), 2)
    V = np.round(rng.lognormal(0, 0.5, (T, N)) * 10 ** rng.uniform(5.5, 7.2, N)); A = dict(O=o, H=np.maximum(o, C), L=np.minimum(o, C), C=C, VOL=V, AMT=V * C, CHG=np.round(C - prev, 2))
    for k in A: A[k] = np.where(has, A[k], np.nan)
    np.savez_compressed(out / 'panel_cs.npz', IDX=IDX, COLS=COLS, MK=MK, **A); d = pd.DatetimeIndex(IDX); e = 70 * np.exp(np.cumsum(rng.normal(0.0004, 0.011, T)))
    q = pd.DataFrame(dict(date=d, open=np.round(e * (1 + rng.normal(0, 0.003, T)), 2), high=e, low=e, close=np.round(e, 2))); s = (d >= '2025-06-11') & (d <= '2025-06-17')
    q.loc[s, ['open', 'high', 'low', 'close']] = np.nan; q.to_csv(out / 'e50_ohlc.csv', index=False); pd.DataFrame(dict(date=d[~s], adj=e[~s])).to_csv(SB / 'e50.csv', index=False)


if not (SB / 'real_skeleton.npz').exists():                       # 只取日期、代號、有沒有成交、市場別；不留任何真實價格
    sys.path.insert(0, str(R / 'agents/o_ext_canslim_xs')); import cslib as X
    M = {}; codes = set()
    for path, fh in X._git_blobs('data/universe/daily'):
        dd = os.path.basename(path)[:10]
        if dd > '2026-12-03': continue
        q = pd.read_csv(fh, dtype={'stock_id': str}, usecols=['stock_id', 'market', 'close']); q = q[q.stock_id.str.fullmatch(r'[1-9]\d{3}') & q.market.isin(['twse', 'tpex'])].drop_duplicates('stock_id', keep='last')
        c = pd.to_numeric(q.close, errors='coerce').to_numpy(); M[dd] = (q.stock_id.to_numpy(), np.where(q.market == 'twse', 1, 2), np.isfinite(c) & (c > 0)); codes |= set(q.stock_id)
    C = np.array(sorted(codes)); ci = {c: j for j, c in enumerate(C)}; ds = sorted(M); has = np.zeros((len(ds), len(C)), bool); MK = np.zeros((len(ds), len(C)), np.int8)
    for t, d in enumerate(ds): j = [ci[c] for c in M[d][0]]; MK[t, j] = M[d][1]; has[t, j] = M[d][2]
    np.savez_compressed(SB / 'real_skeleton.npz', has=has, MK=MK, IDX=pd.to_datetime(ds).values.astype('datetime64[ns]'), COLS=C.astype(str))
    sys.path.remove(str(R / 'agents/o_ext_canslim_xs'))
    for m in ('cslib',): sys.modules.pop(m, None)
if not (SB / 'syn').exists(): (SB / 'syn').mkdir(); synth(SB / 'syn')
L.PANEL_SHA = {n: sha((SB / 'syn' / n).read_bytes()) for n in ('panel_cs.npz', 'e50_ohlc.csv')}
_blp = L.build_locked_panel


def blp(stlib, cslib, out):
    print('引擎載入後 sys.path 前三個', [os.path.basename(x) for x in sys.path[:3]]); cslib.E50_OFFICIAL_CSV = SB / 'e50.csv'
    stlib.build_panel = lambda: ([shutil.copy(SB / 'syn' / n, out / n) for n in L.PANEL_SHA] if not (out / 'panel_cs.npz').exists() else 0) and out / 'panel_cs.npz'
    return _blp(stlib, cslib, out)


L.build_locked_panel = blp
if False:                                             # 強迫各關都過，才走得到後面
    _p, _m, _c = L.pairs, L.metrics, L.RealEnv.cell
    L.gate_count = lambda *a, **k: True; L.pairs = lambda *a, **k: dict(_p(*a, **k), median=3.0, npos=16, all_shifts_positive=True); L.metrics = lambda *a, **k: dict(_m(*a, **k), dd=-0.1); L.verdict_status = lambda *a: '通過'

    def cell(self, *a, **k):
        o = _c(self, *a, **k)
        return o if k.get('drop_seg') is None else (o[0] * np.exp(np.arange(len(o[0])) * 1e-3),) + tuple(o[1:])
    L.RealEnv.cell = cell
if step == 'train':                                                # 假價格下「E0 五個數字等於正式數字」一定不成立；沙盒內改成真，其他項目若不是真就印出來
    k = json.loads((D / 'K_CHECKS.json').read_text(encoding='utf-8')); print('K1_e0_five_stats 原本', k.get('K1_e0_five_stats')); k['K1_e0_five_stats'] = True; (D / 'K_CHECKS.json').write_text(json.dumps(k, ensure_ascii=False), encoding='utf-8')
if False:                                             # 入帳與放行檔由總監做，這裡用假的
    L.require_lots_booked = lambda *a: None
    (D / 'RELEASE_validate.txt').write_text(f"DECISION=D-992\nPROGRAM=validate\nFROZEN_SHA256={sha((D / 'FROZEN.txt').read_bytes())}\nCODE_SHA256={sha((D / 'CODE_TRAIN.sha256').read_bytes())}\nN_UPPER={L.ledger()['N_upper']}\n", encoding='utf-8')

import collections; sys.argv_tr = pre
L.N_PASS = 12; L.check_gap = lambda *a, **k: None
TR = sys.argv_tr; env = L.RealEnv(train=TR); C = 2200000
res = collections.OrderedDict()
def g(nm, *a, **k):
    try: c = env.cell(*a, **k)[4]; print(nm, ' '.join(f'{x:.1e}' for x in c), flush=True); return c
    except Exception as e: print(nm, type(e).__name__, e)
bad = {4: 0, 5: 0, 6: 0, 8: 0, 12: 0}; n = 0
for lots in (False, True):
    for fresh in ((False,) if TR else (False, True)):
        for pi, s_, cap in L.paths_of(C):
            for rs in (None, 0, 1, 2, 3):
                kw = dict(fresh=fresh, lots=lots); 
                if rs is not None: kw['rnd_seed'] = L.RND_SEED(pi, rs)
                c = g(f"{'張數' if lots else '比例'} {'重起' if fresh else '全期'} +{s_} {cap//10000} {'RND' if rs is not None else 'CT12'}", 'CT12_HALF' if rs is None else 'RND5_HALF', s_, cap, **kw)
                if c: 
                    n += 1
                    for z in bad: bad[z] += c[z-1] > 1e-4
            env.clear_cache()
print(n, bad)
