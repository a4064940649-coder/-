#!/usr/bin/env python3
"""S143 共用程式庫：投資與品質因子當「獨立排序」選股（上市＋上櫃、一般業），正式引擎設定。
引擎：沿用 S140 的載入與模擬（agents/s140_sbl_signal/s140lib：正式管線五個開關全開、s10lib.simulate_s10 原函式、W10_70、嚴成本、空位 0050），
      S140 任何檔案都不改。換股日＝正式 A10 換股日（每月一次）；池內因子排名前 10 買、換股日跌出前 30 才賣（X30）。
因子（每季算好，code × 季）：近四季（TTM）＝本季累計＋去年全年−去年同季累計（Q4＝全年）；平均總資產＝（本季＋四季前）÷ 2（四季前缺值只用本季）。
  AG   資產成長＝總資產 ÷ 四季前總資產 − 1（越低越好；兩者都要 > 0）
  GPA  毛利 ÷ 平均總資產（TTM 毛利；越高越好）
  ACC  應計＝（TTM 稅後淨利 − TTM 營業現金流）÷ 平均總資產（越低越好）
  CFOA 營業現金流 ÷ 平均總資產（TTM；越高越好）
  RDI  研發強度＝TTM 研發費用 ÷ TTM 營收（rd_hist；該季有營收列但研發空白 → 0；營收 ≤ 0 → 缺值；同 S107 定義；越高越好）
  COMP 四因子合成＝AG（反向）、GPA、ACC（反向）、CFOA 在股池內百分位的平均（至少 3 個有值）。RDI 不進合成。
  只算一般業（fs_xbrl industry_template＝ci）；金融、證券、保險等 → 缺值（不進股池）。
資料（只讀）：raw/tsd_extra/fs_xbrl（元：total_assets、gross_profit_ytd、net_income_ytd、operating_cash_flow_ytd）、
  bs_hist（千元：total_assets，只在 fs_xbrl 總資產缺值時補）、rd_hist（元：rd_ytd、rev_ytd）、filing_dates（實際上傳時戳）。
  fs_hist：本機沒有內容（只有上游檔名，見 agents/s87 FINDINGS），不用。
時點（必守）：季 kq 在訊號日 d（收盤後決定、d＋1 開盤成交）可用 ⇔ 該檔該季 filing_dates 各文件 uploaded_at 最小值的日期 < d
  （上傳日之後的第一個交易日起）；沒有上傳日 → 法定期限（Q1 5/15、Q2 8/14、Q3 11/14、Q4 隔年 3/31）< d（＝期限加 1 個交易日起）。
  由「季底 < d 的最新一季」往回最多 4 季，取第一個可用且有資料者（同 S107）。timing='DL'＝一律只用法定期限（描述用敏感度）。
一律 python3 -I -B；暫存放 scratchpad/s143。"""
import sys, gc, warnings
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG_ = HERE.parent
sys.path.insert(0, str(AG_ / 's140_sbl_signal'))
import s140lib as B                                         # noqa: E402
from s140lib import s10lib, s2lib, stlib, cslib, COSTS, XL   # noqa: E402,F401
AG = AG_
SCR = B.SCR.parent / 's143'
SCR.mkdir(parents=True, exist_ok=True)

CAPS, SHIFTS, SEGMENTS, SEGV, TARGET = B.CAPS, B.SHIFTS, B.SEGMENTS, B.SEGV, B.TARGET
load, signal_rows, fresh_from, seg_dd, top5_share = B.load, B.signal_rows, B.fresh_from, B.seg_dd, B.top5_share
FIRST_MONTH = B.FIRST_MONTH
NPICK, NEXIT, TOPN_BIG, MAX_BACK = 10, 30, 300, 4

# ---------------------------------------------------------------- 格子（PREREG 登記；之後不得改）
SIGNALS = ('AG', 'GPA', 'ACC', 'CFOA', 'RDI', 'COMP')
POOLS = ('A', 'B')                    # A＝上市＋上櫃流動性池、非創新板、一般業且該因子有值；B＝A ∩ 60 日均成交值前 300 名
SIGN = dict(AG=-1.0, GPA=1.0, ACC=-1.0, CFOA=1.0, RDI=1.0)
CELLS = tuple(f'{s}|{p}' for s in SIGNALS for p in POOLS)


def deadline(kq):
    y, q = kq // 4, kq % 4 + 1
    return {1: pd.Timestamp(y, 5, 15), 2: pd.Timestamp(y, 8, 14), 3: pd.Timestamp(y, 11, 14), 4: pd.Timestamp(y + 1, 3, 31)}[q]


def qend(kq):
    return pd.Timestamp(kq // 4, 3 * (kq % 4 + 1), 1) + pd.offsets.MonthEnd(0)


def latest_kq_by_qend(d):
    for kq in range(4 * d.year + 3, 4 * (d.year - 2), -1):
        if qend(kq) < d:
            return kq
    raise ValueError(d)


def kq_of(period):
    return period.str[:4].astype(int) * 4 + period.str[5].astype(int) - 1


def tload(name, columns=None):
    return XL.load(name, columns=columns)


class FUND:
    def __init__(self, P):
        self.P = P
        codes = [str(c) for c in P.COLS]; cset = set(codes)
        x = tload('fs_xbrl', columns=['period', 'code', 'industry_template', 'total_assets', 'gross_profit_ytd', 'net_income_ytd', 'operating_cash_flow_ytd'])
        x = x[x['code'].isin(cset)].copy(); assert not x.duplicated(['code', 'period']).any()
        x['kq'] = kq_of(x['period'])
        b = tload('bs_hist', columns=['code', 'period', 'item', 'value'])
        b = b[(b['item'] == 'total_assets') & b['code'].isin(cset)].drop_duplicates(['code', 'period']).copy()
        b['kq'] = kq_of(b['period']); b['ta'] = b['value'] * 1000.0
        r = tload('rd_hist', columns=['code', 'period', 'rd_ytd', 'rev_ytd'])
        r = r[r['code'].isin(cset)].copy(); assert not r.duplicated(['code', 'period']).any()
        r['kq'] = kq_of(r['period'])
        self.kmin = int(min(x['kq'].min(), r['kq'].min())); self.kmax = int(max(x['kq'].max(), r['kq'].max()))
        ks = np.arange(self.kmin, self.kmax + 1); self.ks = ks
        piv = lambda df, c: df.pivot(index='code', columns='kq', values=c).reindex(index=codes, columns=ks).to_numpy(float)
        qn = ks % 4 + 1

        def ttm(y):
            o = np.full_like(y, np.nan)
            for i in range(len(ks)):
                if qn[i] == 4:
                    o[:, i] = y[:, i]
                else:
                    i4, iq = i - int(qn[i]), i - 4
                    if iq >= 0 and i4 >= 0:
                        o[:, i] = y[:, i] + y[:, i4] - y[:, iq]
            return o
        lag4 = lambda m: np.concatenate([np.full((m.shape[0], 4), np.nan), m[:, :-4]], axis=1)
        ta_x = piv(x, 'total_assets'); ta_b = piv(b, 'ta')
        self.ta_fill = int((~np.isfinite(ta_x) & np.isfinite(ta_b)).sum())
        ta = np.where(np.isfinite(ta_x), ta_x, ta_b); ta[ta <= 0] = np.nan
        ta4 = lag4(ta)
        avg = np.where(np.isfinite(ta4), (ta + ta4) / 2.0, ta)
        gp, ni, cf = ttm(piv(x, 'gross_profit_ytd')), ttm(piv(x, 'net_income_ytd')), ttm(piv(x, 'operating_cash_flow_ytd'))
        tpl = x.pivot(index='code', columns='kq', values='industry_template').reindex(index=codes, columns=ks).to_numpy(object)
        ci = (tpl == 'ci')
        with np.errstate(invalid='ignore', divide='ignore'):
            F = dict(AG=ta / ta4 - 1.0, GPA=gp / avg, ACC=(ni - cf) / avg, CFOA=cf / avg)
        for k in F:
            F[k] = np.where(ci & np.isfinite(F[k]), F[k], np.nan)
        r['one'] = 1.0
        hasr = np.isfinite(piv(r, 'one'))
        rd_y = piv(r, 'rd_ytd'); rv_y = piv(r, 'rev_ytd')
        rd_y = np.where(hasr & ~np.isfinite(rd_y) & np.isfinite(rv_y), 0.0, rd_y)
        rd_t, rv_t = ttm(rd_y), ttm(rv_y)
        with np.errstate(invalid='ignore', divide='ignore'):
            rdi = np.where(rv_t > 0, rd_t / rv_t, np.nan)
        # 研發強度只用一般業（ci 判定取 fs_xbrl 同季；fs_xbrl 無該季列 → 缺值）
        F['RDI'] = np.where(ci & np.isfinite(rdi), rdi, np.nan)
        self.M = F
        self.has_x = np.isfinite(piv(x.assign(one=1.0), 'one'))
        self.has_r = hasr
        fd = tload('filing_dates', columns=['code', 'year', 'season', 'uploaded_at'])
        fd = fd[fd['code'].isin(cset)].copy(); fd['kq'] = fd['year'] * 4 + fd['season'] - 1
        g = fd.groupby(['code', 'kq'])['uploaded_at'].min().reset_index(); g['F'] = g['uploaded_at'].dt.normalize()
        self.FD = g.pivot(index='code', columns='kq', values='F').reindex(index=codes, columns=ks).to_numpy('datetime64[D]')
        self.DL = np.array([np.datetime64(deadline(int(k)).date(), 'D') for k in ks])
        self.QE = np.array([np.datetime64(qend(int(k)).date(), 'D') for k in ks])
        self._pc, self._fc = {}, {}
        del x, b, r, fd, g, ta_x, ta_b
        gc.collect()

    def pick(self, d, which, timing='F'):
        key = (pd.Timestamp(d), which, timing)
        if key in self._pc:
            return self._pc[key]
        d = pd.Timestamp(d); d64 = np.datetime64(d.date(), 'D')
        has = self.has_x if which == 'x' else self.has_r
        idx = np.full(has.shape[0], -1)
        k0 = latest_kq_by_qend(d)
        for kq in range(k0, k0 - MAX_BACK - 1, -1):
            i = kq - self.kmin
            if i < 0 or i >= has.shape[1]:
                continue
            Fi = self.FD[:, i]
            ok = (self.DL[i] < d64) if timing == 'DL' else np.where(np.isnat(Fi), self.DL[i] < d64, Fi < d64)
            use = (idx < 0) & has[:, i] & ok
            idx[use] = i
        self._pc[key] = idx
        return idx

    def take(self, M, idx):
        o = np.full(len(idx), np.nan); r = np.flatnonzero(idx >= 0); o[r] = M[r, idx[r]]
        return o

    def feats(self, k, timing='F'):
        key = (int(k), timing)
        if key in self._fc:
            return self._fc[key]
        d = self.P.IDX[k]
        ix = self.pick(d, 'x', timing); ir = self.pick(d, 'r', timing)
        F = {c: self.take(self.M[c], ix) for c in ('AG', 'GPA', 'ACC', 'CFOA')}
        F['RDI'] = self.take(self.M['RDI'], ir)
        F['_ix'] = ix
        self._fc[key] = F
        return F

    def meta(self, k):
        """訊號列 k：所用季的資料齡（季底到訊號日天數）、是否用實際上傳日、上傳日到訊號日天數。"""
        d64 = np.datetime64(self.P.IDX[k].date(), 'D'); idx = self.pick(self.P.IDX[k], 'x'); r = np.flatnonzero(idx >= 0)
        age = np.full(len(idx), np.nan); used = np.zeros(len(idx), bool); since = np.full(len(idx), np.nan)
        age[r] = (d64 - self.QE[idx[r]]).astype(float)
        Fv = self.FD[r, idx[r]]; used[r] = ~np.isnat(Fv)
        since[r] = np.where(np.isnat(Fv), (d64 - self.DL[idx[r]]).astype(float), (d64 - Fv).astype(float))
        return dict(age=age, used_fd=used, since=since, idx=idx)


def pct(v, mask):
    """mask 內百分位（0～1，高＝好；v 已乘方向）。"""
    o = np.full(len(v), np.nan)
    ii = np.flatnonzero(mask & np.isfinite(v))
    if len(ii) > 1:
        o[ii] = pd.Series(v[ii]).rank(pct=True).to_numpy()
    return o


def pools(P, UA, F, k, sgn):
    """訊號列 k：A＝UA[k] 且該訊號有值；B＝A ∩ UA[k] 內 60 日均成交值前 300 名。"""
    base = UA[k].copy()
    if sgn == 'COMP':
        cnt = sum(np.isfinite(F[c]).astype(int) for c in ('AG', 'GPA', 'ACC', 'CFOA'))
        A = base & (cnt >= 3)
    else:
        A = base & np.isfinite(F[sgn])
    v = np.where(base, np.nan_to_num(P.V60s[k].astype(np.float64), nan=-1.0), -np.inf)
    top = np.zeros(P.N, bool); top[np.argsort(-v, kind='stable')[:TOPN_BIG]] = True
    return dict(A=A, B=A & top)


def score(F, sgn, mask):
    if sgn != 'COMP':
        return SIGN[sgn] * F[sgn]
    ps = [pct(SIGN[c] * F[c], mask) for c in ('AG', 'GPA', 'ACC', 'CFOA')]
    st = np.vstack(ps)
    n = np.isfinite(st).sum(0)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', RuntimeWarning)
        m = np.nanmean(st, axis=0)
    return np.where(n >= 3, m, np.nan)


def order_cell(P, UA, F, k, cell):
    sgn, pool = cell.split('|')
    ok = pools(P, UA, F, k, sgn)[pool]
    sc = score(F, sgn, ok)
    ok = ok & np.isfinite(sc)
    idx = np.flatnonzero(ok)
    v60 = np.nan_to_num(P.V60s[k][idx].astype(np.float64), nan=0.0)
    o = idx[np.lexsort((-v60, -sc[idx]))]
    s = np.full(P.N, np.nan); s[idx] = sc[idx]
    return o, s


def make_signal(P, UA, FU, RT, cell, shift=0, timing='F', first=FIRST_MONTH, rng=None):
    """cell → simulate_s10 的 S。'CUR'＝名單永遠空白（全 0050）。rng＝隨機名次對照（同股池、同出場緩衝）。"""
    sig = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan); X = np.zeros((P.T, P.N), bool)
    info = []
    for m, k in signal_rows(P, RT, shift, first):
        if cell == 'CUR':
            info.append(dict(month=str(m), k=int(k), n_tgt=NPICK))
            continue
        F = FU.feats(k, timing)
        o, sc = order_cell(P, UA, F, k, cell)
        if rng is not None:
            o = rng.permutation(o)
        tgt = o[:NPICK]
        sig[k, tgt] = True; rank[k, tgt] = -np.arange(len(tgt), dtype=float)
        X[k, :] = True; X[k, o[:NEXIT]] = False
        info.append(dict(month=str(m), k=int(k), sig_date=str(P.IDX[k].date()), n_pool=int(len(o)), n_tgt=int(len(tgt)), targets=[str(P.COLS[j]) for j in tgt]))
    sigrows = np.zeros(P.T, bool)
    if info:
        sigrows[[x['k'] for x in info]] = True
    return dict(sig=sig, rank=rank, X=X, SD=None, max_hold=None, info=info, sigrows=sigrows)


def sim(P, S, U, cap=1e6, cost='strict', block=None, fresh=False):
    S1 = fresh_from(S) if fresh else S
    return s10lib.simulate_s10(P, S1, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS[cost], capital=cap, block=block)
