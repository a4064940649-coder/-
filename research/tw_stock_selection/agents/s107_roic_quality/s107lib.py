#!/usr/bin/env python3
"""S107 共用程式庫：講義單元 05「ROIC」與研發強度的品質過濾（S87 唯一未測做法）。
引擎：正式管線 E0｜W10_70（EXRIGHT_FIX、DEADLINE_FIX、INS15_MASK、REDUCE_FIX、0050 官方含息 五個開關全開）。
  載入／訊號／模擬／fresh_from／seg_dd 直接借用 S92 的 s92lib（只 import、不修改；S92 已逐日重現正式淨值）；暫存改到 scratchpad/s107/cache。
  模擬＝s10lib.simulate_s10 原樣呼叫；本題只改訊號列的買進名單（sig／rank），出場 X（跌出季線上 SURGE 前 20 名）不動。
財報數字（raw/tsd_extra，自有快照）：
  fs_xbrl（元）：operating_income_ytd、total_equity、cash、industry_template；bs_hist（千元）：noncurrent_liabilities；rd_hist（元）：rd_ytd、rev_ytd。
  近四季（TTM）＝本季累計 ＋ 去年全年 − 去年同季累計（Q4＝全年）。
  ROIC＝近四季營業利益 ×（1 − 法定稅率；2017 年以前 17%、2018 起 20%）÷ 平均投入資本；
    投入資本 IC＝權益總計 ＋ 非流動負債 − 現金（＝總資產 − 流動負債 − 現金）。上游沒有借款科目，「有息負債」以非流動負債代替（流動負債全當營運負債）——偏離題目原文，見 PREREG。
    平均＝（本季 IC ＋ 四季前 IC）÷ 2；四季前缺值只用本季。平均 IC ≤ 0（淨現金大於營運資本）→ ROIC 記為 ±10（依 NOPAT 正負，排序極端值）。
    只算一般業（fs_xbrl industry_template＝ci）；金融、證券、保險、其他 → 缺值（不擋、不進三分位母體）。
  研發強度＝近四季研發費用 ÷ 近四季營收（rd_hist 同一份報表；該季有營收列但研發空白 → 研發 0）。營收 ≤ 0 → 缺值。
時點（必守）：季 kq 對訊號日 d 可用 ⇔ 該檔該季 filing_dates 所有文件 uploaded_at 最小值的「日期」< d（公告日之後的訊號日才用）；
  沒有公告日 → 法定期限（Q1 5/15、Q2 8/14、Q3 11/14、Q4 隔年 3/31）< d（＝期限後第一個交易日起）。
  由「季底 < d 的最新一季」往回最多 4 季，取第一個可用且有資料者；四季前的 IC 與 TTM 用到的舊季都更早公告（同一份資料的較早季）。
產業（Q4 的「非零研發產業」）：agents/o_lc_sector_rotation_pit/raw/industry_pit.csv 訊號日當時有效段（同 s21lib.industry_matrix）；
  訊號日股池中研發強度有值的同業，中位數 > 0 → 研發產業。
一律 python3 -I -B。"""
import sys, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
RAW = AG.parent / 'raw' / 'tsd_extra'
TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s107/cache')
TMP.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(AG / 's92_receivables_inventory_filing'))
sys.path.insert(0, str(AG / 's102_u1_u2'))
import s92lib                                              # noqa: E402
from s92lib import s19lib, s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib, COSTS   # noqa: E402,F401
for mod, attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                  (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
    setattr(mod, attr, TMP)
s92lib.TMP = TMP
try:
    Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s92/cache').rmdir()   # s92lib import 時建的空資料夾
    Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s92').rmdir()
except OSError:
    pass
from s92lib import load, signal, fresh_from, sim, seg_dd, deadline, qend, CAPS, SHIFTS, SEGMENTS, SEGV, VALID_FIRST_MONTH, TARGET   # noqa: E402,F401
from s102core import roll_sr_neg, top5_share, scaled_current   # noqa: E402,F401  （純函式）

IND_CSV = AG / 'o_lc_sector_rotation_pit' / 'raw' / 'industry_pit.csv'
MISSING_IND = {'未分類', '', 'nan'}
MAX_BACK = 4
FILL_DEPTH = 20
MOM = 0.10
CELLS = {
    'Q1_ROIC_LOW3': '前 10 名（動能 > 10%）中 ROIC 位於股池最低三分之一者不買，由季線上第 11～20 名（動能 > 10%、未被擋）依 SURGE 遞補同檔數',
    'Q2_ROIC_NEG': '同上，排除條件改為 ROIC < 0',
    'Q3_RANK_SUM': '季線上 SURGE 前 20 名內以「SURGE 名次＋ROIC 名次（前 20 名內，高 ROIC＝1；缺值給中間名次）」重排（同分看 SURGE），取前 10 名、動能 > 10% 者買進；買進順序依新排序',
    'Q4_RD_LOW3': '前 10 名（動能 > 10%）中研發強度位於「研發產業」股池最低三分之一者不買，同 Q1 遞補',
}
CELL_ORDER = tuple(CELLS)


def tload(name, columns=None):
    sys.path.insert(0, str(RAW))
    from tsd_extra_load import load as _l
    return _l(name, columns=columns)


def kq_of(period):
    return period.str[:4].astype(int) * 4 + period.str[5].astype(int) - 1


def latest_kq_by_qend(d):
    for kq in range(4 * d.year + 3, 4 * (d.year - 2), -1):
        if qend(kq) < d:
            return kq
    raise ValueError(d)


def tax_rate(kq):
    return 0.17 if kq // 4 <= 2017 else 0.20


class Fund:
    """code × kq 矩陣：ROIC 與研發強度（每季算好），以及每季的可用日（公告日或法定期限）。"""

    def __init__(self, P):
        codes = [str(c) for c in P.COLS]; cset = set(codes)
        x = tload('fs_xbrl', columns=['period', 'code', 'industry_template', 'report', 'operating_income_ytd', 'total_equity', 'cash'])
        x = x[x['code'].isin(cset)].copy(); assert not x.duplicated(['code', 'period']).any()
        x['kq'] = kq_of(x['period'])
        b = tload('bs_hist', columns=['code', 'period', 'item', 'value'])
        b = b[(b['item'] == 'noncurrent_liabilities') & b['code'].isin(cset)].copy(); assert not b.duplicated(['code', 'period']).any()
        b['kq'] = kq_of(b['period']); b['ncl'] = b['value'] * 1000.0
        r = tload('rd_hist', columns=['code', 'period', 'rd_ytd', 'rev_ytd'])
        r = r[r['code'].isin(cset)].copy(); assert not r.duplicated(['code', 'period']).any()
        r['kq'] = kq_of(r['period'])
        self.kmin = int(min(x['kq'].min(), r['kq'].min())); self.kmax = int(max(x['kq'].max(), r['kq'].max(), b['kq'].max()))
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
        oi_ttm = ttm(piv(x, 'operating_income_ytd'))
        tau = np.array([tax_rate(int(k)) for k in ks])
        nopat = oi_ttm * (1.0 - tau[None, :])
        eq, cash, ncl = piv(x, 'total_equity'), piv(x, 'cash'), piv(b, 'ncl')
        ic = eq + ncl - np.nan_to_num(cash)                      # 現金缺值當 0（只少數）；權益或非流動負債缺 → 缺值
        ic[~np.isfinite(eq) | ~np.isfinite(ncl)] = np.nan
        ic4 = np.full_like(ic, np.nan); ic4[:, 4:] = ic[:, :-4]
        avg = np.where(np.isfinite(ic4), (ic + ic4) / 2.0, ic)
        with np.errstate(invalid='ignore', divide='ignore'):
            roic = np.where(avg > 0, nopat / avg, np.where(np.isfinite(avg) & np.isfinite(nopat), np.sign(nopat) * 10.0, np.nan))
        tpl = x.pivot(index='code', columns='kq', values='industry_template').reindex(index=codes, columns=ks).to_numpy(object)
        self.is_ci = (tpl == 'ci')
        roic[~self.is_ci] = np.nan
        self.roic = roic; self.nopat = nopat; self.ic_avg = avg; self.ic_le0 = np.isfinite(avg) & (avg <= 0) & self.is_ci
        # 敏感度（描述用）：IC2＝權益＋全部負債（流動＋非流動）− 現金 → 只用來報兩種 ROIC 的等級相關
        cl = tload('bs_hist', columns=['code', 'period', 'item', 'value'])
        cl = cl[(cl['item'] == 'current_liabilities') & cl['code'].isin(cset)].copy(); cl['kq'] = kq_of(cl['period']); cl['v'] = cl['value'] * 1000.0
        cl = cl.drop_duplicates(['code', 'kq'])
        ic2 = ic + piv(cl, 'v'); ic2_4 = np.full_like(ic2, np.nan); ic2_4[:, 4:] = ic2[:, :-4]
        avg2 = np.where(np.isfinite(ic2_4), (ic2 + ic2_4) / 2.0, ic2)
        with np.errstate(invalid='ignore', divide='ignore'):
            self.roic2 = np.where(self.is_ci & (avg2 > 0), nopat / avg2, np.nan)
        # 研發
        r['one'] = 1.0
        hasr = np.isfinite(piv(r, 'one'))
        rd_y = piv(r, 'rd_ytd'); rv_y = piv(r, 'rev_ytd')
        rd_y = np.where(hasr & ~np.isfinite(rd_y) & np.isfinite(rv_y), 0.0, rd_y)
        rd_t, rv_t = ttm(rd_y), ttm(rv_y)
        with np.errstate(invalid='ignore', divide='ignore'):
            self.rdi = np.where(rv_t > 0, rd_t / rv_t, np.nan)
        self.has_roic = np.isfinite(self.roic) | (np.isfinite(nopat) & self.is_ci)   # 有資料的季（ROIC 可能因 IC 缺值仍缺）
        self.has_x = np.isfinite(piv(x.assign(one=1.0), 'one'))
        self.has_r = hasr
        # 時點
        fd = tload('filing_dates', columns=['code', 'year', 'season', 'uploaded_at'])
        fd = fd[fd['code'].isin(cset)].copy(); fd['kq'] = fd['year'] * 4 + fd['season'] - 1
        g = fd.groupby(['code', 'kq'])['uploaded_at'].min().reset_index(); g['F'] = g['uploaded_at'].dt.normalize()
        self.FD = g.pivot(index='code', columns='kq', values='F').reindex(index=codes, columns=ks).to_numpy('datetime64[D]')
        self.DL = np.array([np.datetime64(deadline(int(k)).date(), 'D') for k in ks])
        self.QE = np.array([np.datetime64(qend(int(k)).date(), 'D') for k in ks])
        self._pc = {}
        del x, b, r, fd, g, cl; gc.collect()

    def pick(self, d, which):
        """長度 N 的欄索引（−1＝無可用季）。which＝'x'（fs_xbrl 有列：ROIC）或 'r'（rd_hist 有列：研發）。"""
        key = (pd.Timestamp(d), which)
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
            ok = np.where(np.isnat(Fi), self.DL[i] < d64, Fi < d64)
            use = (idx < 0) & has[:, i] & ok
            idx[use] = i
        self._pc[key] = idx
        return idx

    def take(self, M, idx):
        o = np.full(len(idx), np.nan); r = np.flatnonzero(idx >= 0); o[r] = M[r, idx[r]]
        return o

    def meta(self, d, which):
        idx = self.pick(d, which); d64 = np.datetime64(pd.Timestamp(d).date(), 'D'); r = np.flatnonzero(idx >= 0)
        kq = np.full(len(idx), np.nan); age = np.full(len(idx), np.nan); since = np.full(len(idx), np.nan); used_fd = np.zeros(len(idx), bool)
        kq[r] = self.ks[idx[r]]; age[r] = (d64 - self.QE[idx[r]]).astype(float)
        F = self.FD[r, idx[r]]; used_fd[r] = ~np.isnat(F)
        since[r] = np.where(np.isnat(F), (d64 - self.DL[idx[r]]).astype(float), (d64 - F).astype(float))
        return dict(kq=kq, age_days=age, since_avail=since, used_filing_date=used_fd)


def industry_rows(P, ks):
    df = pd.read_csv(IND_CSV, dtype=str, keep_default_na=False)
    df['start'] = pd.to_datetime(df['start']); df['end'] = pd.to_datetime(df['end'].replace('', '2100-01-01')); df['industry'] = df['industry'].str.strip()
    names = sorted(set(df['industry']) - MISSING_IND); nid = {n: i for i, n in enumerate(names)}
    rows = {c: g[['start', 'end', 'industry']].to_numpy() for c, g in df.groupby('code')}
    out = {}
    for k in ks:
        d = P.IDX[k]; a = np.full(P.N, -1, int)
        for j, c in enumerate(P.COLS):
            rr = rows.get(str(c))
            if rr is None:
                continue
            for s, e, ind in rr:
                if s <= d < e:
                    a[j] = nid.get(ind, -1); break
        out[k] = a
    return out, names


def pct_rank(x, mask):
    """mask 內有值者的百分位（rank/n，平均名次）；母體 < 30 → 全缺。"""
    o = np.full(len(x), np.nan); ok = mask & np.isfinite(x); n = int(ok.sum())
    if n >= 30:
        o[ok] = pd.Series(x[ok]).rank(method='average').to_numpy() / n
    return o


class Feat:
    """每個訊號列 k 的特徵（快取）：roic、roic_pct（股池內）、rdi、rdi_pct（研發產業股池內）、rd_ind（是否研發產業）。"""

    def __init__(self, P, U, FN, IND):
        self.P, self.U, self.FN, self.IND = P, U, FN, IND; self._c = {}

    def get(self, k):
        if k in self._c:
            return self._c[k]
        P, U, FN = self.P, self.U, self.FN; d = P.IDX[k]
        ix = FN.pick(d, 'x'); ir = FN.pick(d, 'r')
        roic = FN.take(FN.roic, ix); roic2 = FN.take(FN.roic2, ix); rdi = FN.take(FN.rdi, ir)
        u = U[k]
        roic_pct = pct_rank(roic, u)
        ind = self.IND.get(k)
        rd_ind = np.zeros(P.N, bool)
        if ind is not None:
            ok = u & np.isfinite(rdi) & (ind >= 0)
            for g in np.unique(ind[ok]):
                m = ok & (ind == g)
                if np.median(rdi[m]) > 0:
                    rd_ind |= (ind == g)
        rdi_pct = pct_rank(rdi, u & rd_ind)
        F = dict(roic=roic, roic2=roic2, roic_pct=roic_pct, rdi=rdi, rd_ind=rd_ind, rdi_pct=rdi_pct, ic_le0=FN.take(FN.ic_le0.astype(float), ix) == 1.0,
                 mx=FN.meta(d, 'x'), mr=FN.meta(d, 'r'))
        self._c[k] = F
        return F

    def bad(self, k, cell):
        F = self.get(k)
        with np.errstate(invalid='ignore'):
            if cell == 'Q1_ROIC_LOW3':
                return np.isfinite(F['roic_pct']) & (F['roic_pct'] <= 1.0 / 3.0)
            if cell == 'Q2_ROIC_NEG':
                return np.isfinite(F['roic']) & (F['roic'] < 0)
            if cell == 'Q4_RD_LOW3':
                return F['rd_ind'] & np.isfinite(F['rdi_pct']) & (F['rdi_pct'] <= 1.0 / 3.0)
        raise KeyError(cell)

    def clear(self):
        self._c = {}


def order_ma(P, U, RT, x):
    return s92lib.order_ma(P, U, RT, x)


def apply_cell(P, U, RT, S, FT, cell, dry=False):
    """回傳 (S', 記錄)。Q1／Q2／Q4＝排除＋由第 11～20 名遞補同檔數；Q3＝前 20 名內名次相加重排。dry＝True → 恆等（只測流程）。"""
    rec = []
    S2 = dict(S); sig = S['sig'].copy(); rank = S['rank'].copy()
    for x in S['info']:
        k = x['k']
        tgt = np.flatnonzero(S['sig'][k])
        o, s = order_ma(P, U, RT, x)
        chk = o[:10][P.RET20[k][o[:10]] > MOM]
        assert set(int(j) for j in chk) == set(int(j) for j in tgt), ('名單重建不符', x['month'])
        rm, added = [], []
        if dry:
            pass
        elif cell == 'Q3_RANK_SUM':
            top = o[:FILL_DEPTH]; n = len(top)
            if n:
                F = FT.get(k); rv = F['roic'][top]
                r_s = np.arange(1, n + 1, dtype=float)
                r_q = np.full(n, (n + 1) / 2.0)
                fin = np.isfinite(rv)
                if fin.any():
                    # 前 20 名內有 ROIC 的股票依 ROIC 由高到低給 1..m 名，再線性拉到 1..n 的尺度（缺值給中間名次）
                    m = int(fin.sum()); rr = pd.Series(-rv[fin]).rank(method='average').to_numpy()
                    r_q[fin] = 1.0 + (rr - 1.0) * ((n - 1.0) / (m - 1.0)) if m > 1 else (n + 1) / 2.0
                comb = r_s + r_q
                ordr = np.lexsort((r_s, comb))
                newpool = top[ordr][:10]
                new = [int(j) for j in newpool if P.RET20[k][j] > MOM]
                old = set(int(j) for j in tgt)
                rm = [j for j in old if j not in set(new)]; added = [j for j in new if j not in old]
                sig[k, :] = False; rank[k, :] = np.nan
                pos = {int(j): i for i, j in enumerate(top[ordr])}
                for j in new:
                    sig[k, j] = True; rank[k, j] = 1000.0 - pos[j]
        else:
            if len(tgt):
                bad = np.asarray(FT.bad(k, cell), bool)
                rm = [int(j) for j in tgt if bad[j]]
                if rm:
                    sig[k, rm] = False; rank[k, rm] = np.nan
                    for j in o[10:FILL_DEPTH]:
                        if len(added) >= len(rm):
                            break
                        if P.RET20[k][j] > MOM and not bad[j]:
                            added.append(int(j)); sig[k, j] = True; rank[k, j] = s[j]
        rec.append(dict(month=x['month'], k=int(k), orig=[int(j) for j in tgt], removed=[int(j) for j in rm], added=[int(j) for j in added]))
    S2['sig'] = sig; S2['rank'] = rank
    return S2, rec


def rec_sets(rec):
    """{(j, k)} 被排除、被加入。"""
    rm = set((j, r['k']) for r in rec for j in r['removed']); ad = set((j, r['k']) for r in rec for j in r['added'])
    return rm, ad
