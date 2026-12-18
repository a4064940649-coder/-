#!/usr/bin/env python3
"""S154 共用包裝（SPEC 第四節 C1）。不改、不重寫任何既有檔：
- 面板與訊號：s75lib.load_cont／surge／signal，口徑設定（0050 銜接檔 v2、REDUCE_FIX、v3 漲跌停覆寫）逐行照 S75 v3 的 run_v3.py，在記憶體設定。
- 引擎：讀 s153_oddlot_cost/simulate_o_patched.py.txt（s37lib.simulate_x＋cap2 九條補丁＋S153 補丁的全文，只讀），在 s37lib 命名空間編譯成 simulate_o。
- 衝擊模型：取 o_cap2_impact_calib/cap2lib.py 原始碼中 class Impact 的文字，在記憶體編譯（不 import cap2lib／s153lib，避免它們重寫自己的 .txt）。"""
import sys, json, hashlib
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent
S75 = AG / 's75_continuous_2008_2026'; V2 = S75 / 'v2_2026-11-21'; V3 = S75 / 'v3_2026-11-25_limit7'
sys.path.insert(0, str(S75)); sys.path.insert(0, str(AG / 's37_execution'))
import s75lib as K                                             # noqa: E402
from s75lib import cslib, stlib, s10lib                         # noqa: E402
import s37lib as L37                                           # noqa: E402
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
SRC_O = AG / 's153_oddlot_cost' / 'simulate_o_patched.py.txt'; SRC_K = AG / 'o_cap2_impact_calib' / 'cap2lib.py'
SRC_SHA = {str(SRC_O): sha(SRC_O), str(SRC_K): sha(SRC_K)}
exec(compile(SRC_O.read_text(encoding='utf-8'), 'simulate_o_patched', 'exec'), L37.__dict__)
simulate_o = L37.__dict__['simulate_o']
_s = SRC_K.read_text(encoding='utf-8'); _i = _s.index('class Impact:'); _ns = dict(np=np, pd=pd)
exec(compile(_s[_i:], 'cap2lib_Impact', 'exec'), _ns); Impact = _ns['Impact']
COSTS = L37.COSTS
CUT = '2015-06-01'; HALF = ('2008-10-13', '2008-10-24')


def limits(ref, up_pct, dn_pct):
    u = ref * (1 + up_pct); t = cslib.tick(u); u = np.floor(u / t + 1e-9) * t
    d = ref * (1 - dn_pct); t = cslib.tick(d); d = np.ceil(d / t - 1e-9) * t
    return u, d


def set_v3_limits(P):
    """run_v3.py 的 v3 情境：CUT 前 7%，HALF 期間跌幅 3.5%，CUT 起引擎原值。只換 P 上的陣列，不改引擎。"""
    iv = P.IDX.values
    cut = int(np.searchsorted(iv, np.datetime64(CUT), side='left')); assert str(P.IDX[cut].date()) == CUT
    h0 = int(np.searchsorted(iv, np.datetime64(HALF[0]), side='left')); h1 = int(np.searchsorted(iv, np.datetime64(HALF[1]), side='right'))
    LU10, LD10 = P.LIMUP, P.LIMDN
    u, d = limits(P.REF, 0.10, 0.10); assert np.array_equal(u, LU10, equal_nan=True) and np.array_equal(d, LD10, equal_nan=True)
    u7, d7 = limits(P.REF[:cut], 0.07, 0.07); LU = LU10.copy(); LU[:cut] = u7; LD = LD10.copy(); LD[:cut] = d7
    if h0 < h1 <= cut:
        _, d35 = limits(P.REF[h0:h1], 0.07, 0.035); LD[h0:h1] = d35
    P.LIMUP, P.LIMDN = LU, LD
    return cut, h0, h1


def load_v3():
    """S75 v3 口徑的連續面板＋股池（已套 v3 漲跌停）。"""
    assert cslib.REDUCE_FIX is False and cslib.E50_SOURCE is None
    cslib.E50_SOURCE = V2 / 'e50_spliced.csv'; cslib.REDUCE_FIX = True
    P, U = K.load_cont()
    assert P.reduce_fix and P.exright_fix
    assert (str(P.IDX[P.t0].date()), str(P.IDX[-1].date())) == ('2008-01-02', '2026-10-22')
    set_v3_limits(P)
    P.H = P.L = None                                           # simulate_o 開頭會讀 P.H／P.L（只有 avg 類成交才用到；本題一律 fill='open'）；load_cont 已刪掉這兩個陣列
    return P, U


def signals(P, U, rule='B2', shifts=(0, 1, 2, 3)):
    F, RT = K.surge(P, rule)
    return {s: s10lib.variant_S(K.signal(P, U, RT, s), 'E0') for s in shifts}


def run(P, U, SV, shift=0, cap=1e6, IM=None, mode='NONE', fix=True, ob=0.0, os_=0.0, regime='H', olog=None):
    """mode：NONE（不掛衝擊）／ZERO／LOW／MID／HIGH。regime：H 歷史零股制度／N 全期可買零股。"""
    S2, kw = SV[shift]
    if IM is not None:
        IM.mode = mode if mode != 'NONE' else 'ZERO'; IM.mult = 1.0; IM.log = []; IM.n_missing = 0
    odd_h = cslib.ODD_DATE
    cslib.ODD_DATE = pd.Timestamp('2000-01-01') if regime == 'N' else odd_h
    try:
        nav, lg, st = simulate_o(P, S2, U, cost=COSTS['strict'], capital=cap, cap_pct=0.05, fill='open', imp_fn=(IM if mode != 'NONE' else None),
                                 fix_cap=(cap if fix else None), odd_buy=ob, odd_sell=os_, odd_fix=True, olog=olog, sat_w=0.7, sizing='W10', lock=False, **kw)
    finally:
        cslib.ODD_DATE = odd_h
    return nav, lg, st


def cagr(s, a=None, b=None):
    s = s.loc[a:b]; return float((s.iloc[-1] / s.iloc[0]) ** (365.25 / (s.index[-1] - s.index[0]).days) - 1)
def maxdd(s):
    return float((s / s.cummax() - 1).min())
def mret(nav):
    g = nav.groupby([nav.index.year, nav.index.month])
    return pd.Series(g.last().to_numpy(), index=pd.DatetimeIndex(g.apply(lambda s: s.index[-1]).to_numpy())).pct_change().dropna()
def tst(x):
    x = np.asarray(x, float); return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else float('nan')
