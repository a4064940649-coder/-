#!/usr/bin/env python3
"""LONG-S104 共用程式：把原 S104 凍結格（K1 營收負驚奇放空、K2 小哥式雙向布林）搬到 2008～2026 長期面板。一律 python3 -I -B。不寫檔（寫檔由 run_long_s104.py）。
規則本體一律 import 原檔（不改）：../s104_short_and_warrant/s104lib.sleeve、s104cells.k1_run／K2Pre／k2_run。
本檔只負責：用長期面板（longtool.panel）組出原程式需要的陣列物件 D、每月訊號（同原 prep.py 寫法，改用長期 SURGE 表）、
PIT 市值（2013 前 foreign_holding 月底股數、之後 shares_full，都落後 63 日）、可融券名單（2015 起 margin_twse；之前上市滿 126 日代理）、
平盤下不得放空的限制日、成本 ×2 暫改、統計（longlib.window，年化 245 日）。"""
import sys, math, glob, hashlib
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
REPO = AG.parent
ORIG = AG / 's104_short_and_warrant'
sys.path.insert(0, str(AG / 'long_tool'))
sys.path.insert(0, str(AG / 'long_base_v3'))
sys.path.insert(0, str(ORIG))
import longtool as T                                            # noqa: E402
import longlib as LB                                            # noqa: E402
from s75lib import cslib                                        # noqa: E402
import s104lib as L                                             # noqa: E402  原 S104 引擎（sleeve）
import s104cells as C                                           # noqa: E402  原 S104 格子（k1_run、K2Pre、k2_run）

SHARES = AG / 'o_lc_sector_rotation_pit' / 'data' / 'shares_full.parquet'
FH_DIR = REPO / 'raw' / 'ext_ownership' / 'upstream_tsd' / 'data' / 'meta' / 'foreign_holding'
MARGIN_DIR = REPO / 'raw' / 'tsd_extra' / 'margin_twse'
GAP = AG / 'data05_pre2015_gap' / 'gap_list.csv'
LAG = 63
SHARES_PIT_FROM = '2013-01-01'
MARGIN_FROM = '2015-01-05'
SHIFTS = tuple(range(20))
N_TRIALS = 4375
# 平盤以下不得放空（研究員記憶的制度，未以官方資料核對；一律不豁免）
UPTICK_SPANS = (('2007-01-01', '2013-09-22'), ('2015-08-25', '2015-12-31'), ('2020-03-19', '2020-06-30'))
WIN = {'TR': ('2008-01', '2018-12'), 'VA': ('2019-01', '2026-10'), 'FULL': ('2008-01', '2026-10'),
       'S1_2008_2015H1': ('2008-01', '2015-06'), 'S2_2015H2_2018': ('2015-07', '2018-12'),
       'X2008_2009_2018': ('2009-01', '2018-12'), 'D05_2010M03_2018': ('2010-03', '2018-12')}
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


class D:
    pass


def make_d(P, U, version='v3'):
    """原 s104lib.sleeve／s104cells 需要的欄位，直接引用長期面板陣列（不複製）。"""
    T._set_version(version)
    d = D()
    d.O, d.CF, d.R, d.REF, d.LIMUP, d.LIMDN = P.O, P.CF, P.R, P.REF, P.LIMUP, P.LIMDN
    d.G, d.U, d.FMA60, d.RET20 = P.G, U, P.F_MA60, P.RET20
    d.IDX = P.IDX; d.T, d.N = P.O.shape
    d.TA = int(P.t0)                                            # 2008-01-02
    d.TE = int(P.T - 1)                                         # 2026-10-22
    d.E50 = P.E50
    d.version = version
    return d


def signals(P, U, RT):
    """同原 prep.py：每月 SURGE（15 日期限遮罩）× 位移 0～19 → SG[s, m, j]、KK[s, m]。"""
    S, av = RT['S'], RT['av']
    months, k0s = [], []
    for m in S.index:
        k0 = av[m]
        if k0 >= P.T or k0 < 61:
            continue
        s = S.loc[m].to_numpy()
        if int((U[k0] & np.isfinite(s)).sum()) < 50:
            continue
        months.append(m); k0s.append(int(k0))
    SG = np.full((len(SHIFTS), len(months), P.N), np.nan, np.float32); KK = np.full((len(SHIFTS), len(months)), -1, np.int32)
    for mi, (m, k0) in enumerate(zip(months, k0s)):
        s = S.loc[m].to_numpy()
        for si in SHIFTS:
            k = k0 + si
            if k >= P.T:
                continue
            SG[si, mi] = cslib.ins15_mask_row(P, m, k, s)
            KK[si, mi] = k
    return SG, KK, [str(m) for m in months]


# ---------------------------------------------------------------- 市值（K2）
def shares_panel(P):
    """2013-01-01 前：foreign_holding 上市 issued_shares 月底快照（ffill）；之後：shares_full（ffill）。回傳 (SH, info)。"""
    fs = sorted(glob.glob(str(FH_DIR / 'foreign_holding_20*.csv.gz')))
    use = [f for f in fs if 2006 <= int(Path(f).name[16:20]) <= 2013]
    fh = pd.concat([pd.read_csv(f, usecols=['date', 'market', 'stock_id', 'issued_shares'], dtype={'stock_id': str}) for f in use])
    fh = fh[fh['market'] == 'twse']
    fh['date'] = pd.to_datetime(fh['date'])
    FH = fh.pivot_table(index='date', columns='stock_id', values='issued_shares', aggfunc='last')
    FH = FH.reindex(FH.index.union(P.IDX)).ffill().reindex(P.IDX).reindex(columns=P.COLS).to_numpy(np.float64)
    sf = pd.read_parquet(SHARES)
    SF = sf.reindex(sf.index.union(P.IDX)).ffill().reindex(P.IDX).reindex(columns=P.COLS).to_numpy(np.float64)
    cut = int(np.searchsorted(P.IDX.values, np.datetime64(SHARES_PIT_FROM)))
    SH = SF.copy(); SH[:cut] = FH[:cut]
    info = dict(fh_files={Path(f).name: sha(f) for f in use}, cut_row=cut, cut_date=str(P.IDX[cut].date()))
    return SH, info


def mcap(P, SH):
    """同原 s104lib.mcap_panel：MC[t]＝股數[t−63]×收盤[t−63]×G[t]/G[t−63]；缺值退回當期。"""
    now = SH * P.CF
    MC = np.full((P.T, P.N), np.nan)
    with np.errstate(invalid='ignore', divide='ignore'):
        MC[LAG:] = now[:-LAG] * (P.G[LAG:] / P.G[:-LAG])
    return np.where(np.isfinite(MC), MC, now)


def amt20(P):
    A = np.where(np.isfinite(P.AMT), P.AMT, 0.0)
    return pd.DataFrame(A).rolling(20, min_periods=20).mean().to_numpy()


# ---------------------------------------------------------------- 可融券（敏感度 E）、平盤規則（敏感度 U）
def margin_elig(P):
    """回傳 (ELIG, PROXY, info)。ELIG：2015-01-05 起＝當天 margin_twse 有該股且 note 不含 X；之前＝PROXY。
    PROXY（全期都算，用來校準）：面板內第一次有成交起滿 126 個交易日（2007-01-02 已在面板者視為已滿）。"""
    has = P.has if hasattr(P, 'has') else np.isfinite(P.C)
    first = np.where(has.any(0), has.argmax(0), P.T)
    rows = np.arange(P.T)[:, None]
    PROXY = (first[None, :] == 0) | (rows - first[None, :] >= 126)
    PROXY &= rows >= first[None, :]
    fs = sorted(glob.glob(str(MARGIN_DIR / '20*' / '*.parquet')))
    m = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'note']) for f in fs])
    m['date'] = pd.to_datetime(m['date'])
    m['ok'] = ~m['note'].fillna('').str.contains('X')
    REAL = np.zeros((P.T, P.N), bool)
    ci = P.ci; di = {d: i for i, d in enumerate(P.IDX)}
    t_from = int(np.searchsorted(P.IDX.values, np.datetime64(MARGIN_FROM)))
    sub = m[m['ok'] & m['code'].isin(ci) & m['date'].isin(di)]
    REAL[sub['date'].map(di).to_numpy(), sub['code'].map(ci).to_numpy()] = True
    ELIG = PROXY.copy(); ELIG[t_from:] = REAL[t_from:]
    h = hashlib.sha256()
    for f in fs:
        h.update(Path(f).name.encode()); h.update(sha(f).encode())
    info = dict(n_files=len(fs), files_sha_combined=h.hexdigest(), rows=int(len(m)), t_from=t_from,
                first=str(m['date'].min().date()), last=str(m['date'].max().date()))
    return ELIG, PROXY, REAL, info


def uptick_days(P):
    ban = np.zeros(P.T, bool)
    for a, b in UPTICK_SPANS:
        ban |= (P.IDX >= pd.Timestamp(a)) & (P.IDX <= pd.Timestamp(b))
    return ban


def uptick_limdn(P, LD, ban):
    """限制日：開盤 < 平盤價（REF）就不空。sleeve 的寫法是 o ≤ LD＋1e-9 不空，所以把 LD 換成 max(LD, REF−1e-6)。"""
    X = LD.copy()
    with np.errstate(invalid='ignore'):
        alt = np.where(np.isfinite(P.REF), np.maximum(LD, P.REF - 1e-6), LD)
    X[ban] = alt[ban]
    return X


class CostX2:
    """記憶體內把原 s104lib 的成本常數 ×2，離開時還原（原檔不動）。"""
    KEYS = ('FEE', 'TAX', 'XSLIP', 'SBL_FEE')

    def __enter__(self):
        self.old = {k: getattr(L, k) for k in self.KEYS}
        for k, v in self.old.items():
            setattr(L, k, v * 2)
        return self

    def __exit__(self, *a):
        for k, v in self.old.items():
            setattr(L, k, v)


# ---------------------------------------------------------------- 統計
def ser(nav, d):
    return pd.Series(np.asarray(nav, float)[d.TA:d.TE + 1], index=d.IDX[d.TA:d.TE + 1])


def overlay(base, sleeve, w):
    """base：pd.Series（元）；sleeve：pd.Series（同 index）。組合＝base 日報酬＋w×套筒日報酬，每日再平衡近似，起點＝base 第一天。"""
    rb = base.pct_change().fillna(0.0); rs = sleeve.pct_change().fillna(0.0)
    return (1 + rb + w * rs).cumprod() * float(base.iloc[0])


def blend(base, sl, w2):
    rb = base.pct_change().fillna(0.0); rs = sl.pct_change().fillna(0.0)
    return (1 + (1 - w2) * rb + w2 * rs).cumprod() * float(base.iloc[0])


def win(s, k, n_trials=1):
    a, b = WIN[k]
    return LB.window(s, a, b, n_trials)


def brief_win(s, k, n_trials=1):
    w = win(s, k, n_trials)
    return dict(CAGR=w['CAGR'], CAGR_cal=w['CAGR_cal'], maxDD=w['maxDD'], sharpe=w['sharpe'], total_ret=w['total_ret'], dsr=w['dsr'])


def corr(a, b, k):
    x0, x1 = WIN[k]
    ra = a.pct_change(); rb = b.pct_change()
    m = (ra.index >= pd.Period(x0, 'M').to_timestamp()) & (ra.index <= pd.Period(x1, 'M').to_timestamp(how='end'))
    return float(np.corrcoef(ra[m].fillna(0), rb[m].fillna(0))[0, 1])


def underwater(base, t_trough):
    """基底在 t_trough（段內谷底）那天的歷史前高 → 前高後最低點 → 回到前高（可在段外）。"""
    pk = base.loc[:t_trough].idxmax(); pv = base.loc[pk]
    after = base.loc[pk:]
    rec = after[after >= pv]
    rec = rec.index[1] if len(rec) > 1 else None
    span = base.loc[pk:rec] if rec is not None else base.loc[pk:]
    tr = span.idxmin()
    return pk, tr, rec, float(span.min() / pv - 1)


def span_mdd(s, a, b):
    x = s.loc[a:b] if b is not None else s.loc[a:]
    return float((x / x.cummax() - 1).min())


def span_ret(s, a, b):
    x = s.loc[a:b] if b is not None else s.loc[a:]
    return float(x.iloc[-1] / x.iloc[0] - 1)


def med_summary(vals):
    v = np.array(vals, float)
    return dict(median=float(np.nanmedian(v)), min=float(np.nanmin(v)), max=float(np.nanmax(v)), n_pos=int((v > 1e-12).sum()), n=int(len(v)))
