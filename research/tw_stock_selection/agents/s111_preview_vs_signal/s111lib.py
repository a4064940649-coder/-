#!/usr/bin/env python3
"""S111 共用程式庫：月初試算名單 vs 訊號日正式名單（描述性研究，不改規則、不計入試驗判定）。
引擎：正式管線 E0｜W10_70（EXRIGHT_FIX、DEADLINE_FIX、INS15_MASK、REDUCE_FIX、0050 官方含息 五開關全開），
載入方式逐行同 agents/s100_staged_entry/s100lib.load；模擬一律原樣呼叫 s10lib.simulate_s10（不複製、不改引擎）。
提前買＝在正式 S 裡多插一列「試算訊號列」d（sig／rank／X 只在該列加值），引擎在 d＋1 開盤照試算名單買（與賣），訊號日照正式名單調整。
試算列做法逐行同 s10lib.make_signal_s10，只把「訊號列」換成 d、營收月份換成 d 當時已到齊的最新月份（av[m] ≤ d）。
暫存：scratchpad/s111/cache（用完刪）。一律 python3 -I -B。"""
import sys, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s111/cache')
TMP.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(AG / 's19_xq_threshold'))
import s19lib                                              # noqa: E402
from s19lib import s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib, COSTS   # noqa: E402
for mod, attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                  (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
    setattr(mod, attr, TMP)

CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6)
SHIFTS = (0, 1, 2, 3)
TARGET = dict(since2019=0.4886246519182116, full=0.3446294016617564, maxdd=-0.3160938700293674, n_closed=381, n_all=389, paths_median=0.4641920784536262)
NAVREF = '/home/user/-/xq_scripts/site/navs_official.csv.gz'


def load():
    """逐行同 s100lib.load。"""
    assert cslib.EXRIGHT_FIX is False and cslib.DEADLINE_FIX is False and cslib.INS15_MASK is False
    assert cslib.REDUCE_FIX is False and cslib.E50_SOURCE is None
    cslib.EXRIGHT_FIX = True; cslib.DEADLINE_FIX = True; cslib.INS15_MASK = True
    cslib.REDUCE_FIX = True; cslib.E50_SOURCE = cslib.E50_OFFICIAL_CSV
    P = s19lib.load()
    assert P.exright_fix and P.reduce_fix and P.e50_source == str(cslib.E50_OFFICIAL_CSV)
    s19lib.e50_fix_suspension(P)
    INNOV, _ = s4lib.innov_panel(P)
    U = stlib.universe(P, 'twse') & ~INNOV
    del INNOV
    S, _ = s19lib.rev_std(P)
    avA = s19lib.a10_rows(P, list(S.index))
    for a in ('H', 'L', 'VOL', 'CHG', 'HF', 'VOLF', 'adjH', 'HI240', 'MA60', 'nbar', 'F_HI', 'IDXC', 'listed', 'NEARHI', 'V60', 'liq', 'has'):
        if hasattr(P, a):
            delattr(P, a)
    gc.collect()
    return P, U, dict(S=S, av=avA)


def signal(P, U, RT, shift):
    return s10lib.make_signal_s10(P, U, RT, shift=shift)


def sim(P, S, U, cap=1e6):
    return s10lib.simulate_s10(P, S, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'], capital=cap)


def latest_month(RT, d):
    """d 收盤時已到齊的最新營收月份（av[m] ≤ d）。"""
    ms = [m for m in RT['S'].index if RT['av'][m] <= d]
    return max(ms) if ms else None


def preview_row(P, U, RT, m, d, depth=10, mom_lo=0.10, nsel=10):
    """逐行同 make_signal_s10 的單列邏輯（訊號列＝d、營收月份＝m）。回傳 (tgt 買進名單 list, o_ma 季線上依分數排序 array)。"""
    s = RT['S'].loc[m].to_numpy()
    s = cslib.ins15_mask_row(P, m, d, s)
    fin = U[d] & np.isfinite(s)
    ok_ma = fin & P.F_MA60[d]
    o_ma = np.flatnonzero(ok_ma)[np.argsort(-s[ok_ma], kind='stable')]
    r20 = P.RET20[d]
    pool = o_ma[:depth]
    okr = r20[pool] > mom_lo
    tgt = pool[okr][:nsel]
    return [int(j) for j in tgt], o_ma, s


def with_preview(P, S, rows, sell=True):
    """在正式 S 上插入試算列。rows＝[(d, tgt, o_ma, s)]。sell＝True：試算列也照試算的前 20 名出場（完整照試算執行）；False：只買不賣。"""
    sig = S['sig'].copy(); rank = S['rank'].copy(); X = S['X'].copy()
    for d, tgt, o_ma, s in rows:
        assert not S['sigrows'][d] and not sig[d].any() and not X[d].any()
        sig[d, tgt] = True; rank[d, tgt] = s[tgt]
        if sell:
            X[d, :] = True; X[d, o_ma[:20]] = False
    S2 = dict(S); S2['sig'] = sig; S2['rank'] = rank; S2['X'] = X
    return S2
