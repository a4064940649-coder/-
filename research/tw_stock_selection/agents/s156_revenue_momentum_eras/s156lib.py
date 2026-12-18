#!/usr/bin/env python3
"""S156 共用：延伸面板（S154 build_ext 的暫存快取，2005-01-03～2026-10-22，上市）＋現行定義 SURGE。只讀既有程式與資料，設定只在記憶體改。
python3 -I -B。面板與 SURGE 的載入逐行照 agents/s154_long_horizon/run_ext.py 的 load()／surge()。"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent; RS = AG.parent
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad')
EXT = SCR / 's154' / 'cache_ext'
S75 = AG / 's75_continuous_2008_2026'; V2 = S75 / 'v2_2026-11-21'; V3 = S75 / 'v3_2026-11-25_limit7'
sys.path.insert(0, str(S75))
import s75lib as K                                            # noqa: E402
from s75lib import cslib, stlib                               # noqa: E402
REV0 = stlib.REV_CSV; REVX = str(EXT / 'tw_revenue_ext.csv')
CUT = '2015-06-01'; HALF = ('2008-10-13', '2008-10-24')


def limits(ref, up, dn):
    u = ref * (1 + up); t = cslib.tick(u); u = np.floor(u / t + 1e-9) * t
    d = ref * (1 - dn); t = cslib.tick(d); d = np.ceil(d / t - 1e-9) * t
    return u, d


def load(start='2006-01-02'):
    assert cslib.REDUCE_FIX is False and cslib.E50_SOURCE is None
    cslib.E50_SOURCE = V2 / 'e50_spliced.csv'; cslib.REDUCE_FIX = True
    K.R.point_cache(EXT); stlib.START = pd.Timestamp(start)
    assert cslib.EXRIGHT_FIX and cslib.DEADLINE_FIX and cslib.INS15_MASK
    P = K.s20lib.load(); INNOV, _ = K.s4lib.innov_panel(P); U = stlib.universe(P, 'twse') & ~INNOV
    K.s17lib.e50_fix_suspension(P)
    assert str(P.IDX[0].date()) == '2005-01-03' and str(P.IDX[-1].date()) == '2026-10-22'
    # 漲跌停價：2015-06-01 前 7%，2008-10-13～24 跌幅 3.5%（同 S75 v3／s154lib.set_v3_limits）
    iv = P.IDX.values; cut = int(np.searchsorted(iv, np.datetime64(CUT)))
    h0 = int(np.searchsorted(iv, np.datetime64(HALF[0]))); h1 = int(np.searchsorted(iv, np.datetime64(HALF[1]), side='right'))
    LU, LD = P.LIMUP.copy(), P.LIMDN.copy(); u7, d7 = limits(P.REF[:cut], 0.07, 0.07); LU[:cut] = u7; LD[:cut] = d7
    _, d35 = limits(P.REF[h0:h1], 0.07, 0.035); LD[h0:h1] = d35
    P.LIMUP, P.LIMDN = LU, LD
    return P, U


def surge(P, rule='B2', fm='2006-01'):
    stlib.REV_CSV = REVX
    try:
        F = K.S71.rev_rule(P, rule, fm)
    finally:
        stlib.REV_CSV = REV0
    return F


def nw_t(x, lag=6):
    x = np.asarray(x, float); x = x[np.isfinite(x)]; n = len(x)
    if n < 8: return float('nan')
    e = x - x.mean(); v = (e @ e) / n
    for l in range(1, min(lag, n - 1) + 1):
        v += 2 * (1 - l / (lag + 1)) * (e[l:] @ e[:-l]) / n
    return float(x.mean() / np.sqrt(v / n)) if v > 0 else float('nan')


def t_iid(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else float('nan')


def welch(a, b):
    a = np.asarray(a, float); a = a[np.isfinite(a)]; b = np.asarray(b, float); b = b[np.isfinite(b)]
    if len(a) < 3 or len(b) < 3: return float('nan')
    return float((a.mean() - b.mean()) / np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)))
