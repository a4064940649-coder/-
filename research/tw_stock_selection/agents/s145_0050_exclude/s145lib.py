#!/usr/bin/env python3
"""S145 共用程式庫：「0050 剔除負訊號股」——PIT 臺灣50 成分市值加權複製版，只剔除負訊號股，剔掉的權重按比例分給其餘成分。
不加碼任何股票、不放成分外的股票。比較基準 REP＝同一套 PIT 市值加權複製版（不剔除），同引擎、同換股日、同成本。
引擎（本檔自寫，日頻 NAV）：
  面板＝agents/s140_sbl_signal/s140lib.load()（正式管線五個開關全開；不改 S140 任何檔案）。含息日報酬 R＝收盤÷參考價−1。
  換股日＝正式 A10 換股日（s140lib.signal_rows，營收月份 2016-01 起＝訊號 2016-02 起）往後平移 s 個交易日（路徑；s＝0..19）。每月一次。
  訊號日 d（列 k）收盤決定權重，e＝k＋1 開盤成交：
    d 收盤 → e 開盤：持股 × O[e]÷REF[e]（含除權息）；e 開盤換股（成本）；e 開盤 → e 收盤 × C[e]÷O[e]；其餘日 ×(1＋R)。
    e 日沒開盤價（停牌）→ 該檔不交易、照原值續抱（目標權重不給它，其餘照比例）。
    下市（MK＝0 且之後不再掛牌）→ 以前一收盤值扣賣出成本轉現金，現金到下一換股日再投入。
  保護：剔除前市值權重 > 20% 的成分（實際上只有 2330）不剔除。
  目標權重：e 日開盤適用的成分（membership_fix.json：起算日 ≤ e 的最後一份）× PIT 股數（o_0050_tilt_pit/data/shares_pit.parquet，d 日）× d 日收盤（前值補）；
            剔除旗標＝True 者權重 0，其餘等比例放大（和＝1）。旗標全部成立（理論上）→ 不剔除。
  成本（嚴成本，同 s10lib COSTS['strict'] 的股票口徑，不設最低手續費）：
    買＝FEE＋滑價、賣＝FEE＋TAX＋滑價；FEE＝0.1425%×0.28、TAX＝0.3%、滑價＝0.5×跳動單位÷開盤價＋0.3%。strict_x2＝FEE、TAX、半跳動×2，額外滑價 0.3%×2。
    換手＝|目標−現值| 逐檔，成本以固定點求解（買賣成本從總值扣）。
訊號（只用訓練期顯著者，見 PREREG）：
  ACC（S143）：應計＝(TTM 淨利−TTM 營業現金流)÷平均總資產，一般業；可得時點＝filing_dates 上傳日 < d，無上傳日＝法定期限 < d（s143lib.FUND）。
     ACC_A：ACC 在 S143 股池 A（UA[k] ∩ ACC 有值）中屬最差 1/5（rank(method='first') 後 qcut 5 的 q＝0；同 S143 五分位）。
     ACC_M：ACC 在當期 0050 成分（ACC 有值者）中屬最差 1/5（同上切法；成分內）。
  CLR（S141）：澄清媒體報導事件（s141lib.Events；可交易列 a）。CLRL：a ∈ (k−L, k]（d 日開盤前已可交易＝已公開）。
一律 python3 -I -B；暫存放 scratchpad/s145（及 s140／s141／s143 函式庫自建的快取資料夾），用完刪。"""
import sys, json, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(AG / 's140_sbl_signal'))
sys.path.insert(0, str(AG / 's141_mops_events'))
sys.path.insert(0, str(AG / 's143_quality_invest'))
import s140lib as B                                         # noqa: E402
import s141lib as E141                                      # noqa: E402
import s143lib as Q143                                      # noqa: E402
from s140lib import stlib, cslib                            # noqa: E402,F401
SCR = B.SCR.parent / 's145'
SCR.mkdir(parents=True, exist_ok=True)

MEMBERSHIP = AG / 'c4e' / 'fix_pool' / 'data' / 'membership_fix.json'
SHARES = AG / 'o_0050_tilt_pit' / 'data' / 'shares_pit.parquet'
SEGMENTS, SEGV = B.SEGMENTS, B.SEGV
FIRST_MONTH = B.FIRST_MONTH                                 # 2016-01（訊號 2016-02 起）
VALID_FIRST_MONTH = B.VALID_FIRST_MONTH                     # 2021-12（訊號 2022-01 起）
SHIFTS = tuple(range(20))                                   # 20 條路徑＝換股日平移 0..19 個交易日（資金規模在比例權重引擎中不影響結果）
FEE, TAX = 0.001425 * 0.28, 0.003

# ---------------------------------------------------------------- 格子（PREREG 登記；之後不得改）
CELLS = {   # id: (ACC 規則, CLR 回看交易日)
    'ACC_A': ('A', 0), 'ACC_M': ('M', 0),
    'CLR5': (None, 5), 'CLR10': (None, 10), 'CLR20': (None, 20),
    'ACC_A+CLR10': ('A', 10), 'ACC_M+CLR10': ('M', 10),
}
REP = 'REP'
PROTECT_W = 0.20                                            # 剔除前市值權重 > 20% 的成分（實際上只有 2330）一律不剔除：避免變成單一股票押注（看報酬前決定）


def cost_params(kind):
    if kind == 'strict':
        return dict(cm=1.0, xs=0.003)
    if kind == 'strict_x2':
        return dict(cm=2.0, xs=0.006)
    if kind == 'zero':
        return dict(cm=0.0, xs=0.0)
    raise ValueError(kind)


class Ctx:
    """載入面板、成分、PIT 股數、ACC、CLR。"""
    def __init__(self, need_acc=True, need_clr=True):
        self.P, self.UA, self.UT, self.RT = B.load()
        P = self.P
        self.idx = pd.DatetimeIndex(P.IDX)
        cmap = {str(c): j for j, c in enumerate(P.COLS)}
        self.cmap = cmap
        mem = json.loads(MEMBERSHIP.read_text())
        self.mdates = pd.DatetimeIndex(sorted(pd.Timestamp(k) for k in mem))
        self.mem = {pd.Timestamp(k): v for k, v in mem.items()}
        self.missing_codes = sorted({c for v in mem.values() for c in v if c not in cmap})
        S = pd.read_parquet(SHARES)
        S.columns = [str(c) for c in S.columns]
        S = S.reindex(index=self.idx.union(S.index)).ffill().reindex(self.idx)
        self.SH = S.reindex(columns=[str(c) for c in P.COLS]).to_numpy(np.float64)
        del S
        self.listed = P.MK > 0
        self.FU = Q143.FUND(P) if need_acc else None
        self.EV = E141.Events(P).select('CLR', 'all') if need_clr else None
        if need_clr:
            self.clr_a = self.EV['a'].to_numpy(); self.clr_j = self.EV['j'].to_numpy()
        gc.collect()

    def members(self, t):
        """t 列（e 日）開盤適用的成分欄號。"""
        i = self.mdates.searchsorted(self.idx[t], side='right') - 1
        assert i >= 0
        return np.array(sorted(self.cmap[c] for c in self.mem[self.mdates[i]] if c in self.cmap))

    def mcap(self, k, js):
        return self.SH[k, js] * self.P.CF[k, js]

    def acc_flag(self, k, js, rule):
        F = self.FU.feats(k)
        acc = F['ACC']
        if rule == 'A':
            ok = self.UA[k] & np.isfinite(acc)
            ii = np.flatnonzero(ok)
        else:
            ii = js[np.isfinite(acc[js])]
        flag = np.zeros(self.P.N, bool)
        if len(ii) >= 5:
            sc = -acc[ii]                                     # 分數高＝好（應計低）
            q = pd.qcut(pd.Series(sc).rank(method='first'), 5, labels=False).to_numpy()
            flag[ii[q == 0]] = True
        return flag[js]

    def clr_flag(self, k, js, L):
        m = (self.clr_a <= k) & (self.clr_a > k - L)
        s = set(self.clr_j[m].tolist())
        return np.array([j in s for j in js])

    def plan(self, k, cell):
        """訊號列 k：回傳 (成分欄號, 目標權重, 剔除旗標)。cell＝'REP' 或 CELLS 的 id；也可傳 ('RAND', 旗標陣列)。"""
        e = k + 1
        js = self.members(e)
        mc = self.mcap(k, js)
        ok = np.isfinite(mc) & (mc > 0)
        js, mc = js[ok], mc[ok]
        flag = np.zeros(len(js), bool)
        if isinstance(cell, tuple) and cell[0] == 'FLAG':
            flag = np.asarray(cell[1](k, js), bool)
        elif cell != REP:
            rule, L = CELLS[cell]
            if rule:
                flag |= self.acc_flag(k, js, rule)
            if L:
                flag |= self.clr_flag(k, js, L)
        flag &= ~(mc / mc.sum() > PROTECT_W)
        if flag.all():
            flag[:] = False
        w = np.where(flag, 0.0, mc)
        return js, w / w.sum(), flag


def rows_for(ctx, shift, first=FIRST_MONTH, last=None):
    out = [(m, k) for m, k in B.signal_rows(ctx.P, ctx.RT, shift, first) if k < ctx.P.T - 1]   # 需要 e＝k＋1 存在
    if last is not None:
        out = [(m, k) for m, k in out if m <= last]
    return out


def simulate(ctx, plans, start_row, end_row, cost='strict', block=None):
    """plans：{k: (js, w, flag)}（依 k 排序）。start_row＝起跑列（收盤時全現金）。block：{(k, j)} 這些剔除改為不剔除（禁買最賺 5 筆的類比）。
    回傳 (nav Series, 統計 dict)。"""
    P = ctx.P
    cp = cost_params(cost); cm, xs = cp['cm'], cp['xs']
    O, C, R, REF = P.O, P.C, P.R, P.REF
    N = P.N
    h = np.zeros(N); cash = 1.0
    ks = sorted(k for k in plans if start_row <= k < end_row)
    ex = {k + 1: k for k in ks}
    nav = np.full(end_row - start_row + 1, np.nan)
    nav[0] = 1.0
    st = dict(turnover=0.0, cost=0.0, n_reb=0, frozen=0, delist=0)
    for t in range(start_row + 1, end_row + 1):
        # 下市：t 日不在日 K 內、且之後再也不掛牌
        dead = (h > 0) & ~ctx.listed[t]
        if dead.any():
            for j in np.flatnonzero(dead):
                if not ctx.listed[t:, j].any():
                    cash += h[j] * (1 - FEE * cm - TAX * cm - xs); h[j] = 0.0; st['delist'] += 1
        if t in ex:
            k = ex[t]
            js, w, flag = plans[k]
            if block:
                w = w.copy()
                rb = np.array([(k, int(j)) in block for j in js])
                if rb.any():
                    mc = ctx.mcap(k, js); ww = np.where(flag & ~rb, 0.0, mc); w = ww / ww.sum()   # 被禁的剔除改回市值權重
            o = O[t]; ref = REF[t]
            trd = np.isfinite(o) & (o > 0) & np.isfinite(ref) & (ref > 0)
            # 開盤前：可交易者 × O/REF；不可交易者留到收盤 ×(1+R)
            h = np.where(trd, h * np.where(trd, o / np.where(trd, ref, 1.0), 1.0), h)
            frz = (h > 0) & ~trd
            st['frozen'] += int(frz.sum())
            Vt = np.where(frz, 0.0, h).sum() + cash
            tgt_w = np.zeros(N); np.add.at(tgt_w, js, w)
            tgt_w[~trd] = 0.0
            if tgt_w.sum() > 0:
                tgt_w = tgt_w / tgt_w.sum()
            cur = np.where(frz, 0.0, h)
            tk = np.where(trd, cslib.tick(np.where(trd, o, 1.0)), 0.0)
            sl = np.where(trd, 0.5 * cm * tk / np.where(trd, o, 1.0) + xs, 0.0)
            rb_ = FEE * cm + sl; rs_ = FEE * cm + TAX * cm + sl
            T = Vt
            for _ in range(4):
                tgt = tgt_w * T
                c = (rb_ * np.clip(tgt - cur, 0, None)).sum() + (rs_ * np.clip(cur - tgt, 0, None)).sum()
                T = Vt - c
            tgt = tgt_w * T
            st['turnover'] += float(np.clip(cur - tgt, 0, None).sum() / max(Vt, 1e-12)); st['cost'] += float(Vt - T); st['n_reb'] += 1
            h = np.where(frz, h, tgt); cash = 0.0
            # 開盤 → 收盤；凍結者整日 ×(1+R)
            with np.errstate(invalid='ignore', divide='ignore'):
                oc = np.where(trd, C[t] / np.where(trd, o, 1.0), 1.0)
            oc = np.where(np.isfinite(oc), oc, 1.0)
            h = np.where(frz, h * (1 + R[t]), h * oc)
        else:
            h = h * (1 + R[t])
        nav[t - start_row] = h.sum() + cash
    s = pd.Series(nav, index=P.IDX[start_row:end_row + 1])
    if st['n_reb']:
        st['turnover_per_reb'] = st['turnover'] / st['n_reb']; st['cost_per_year'] = st['cost'] / ((end_row - start_row) / 245.0)
    return s, st


def cagr(nav):
    nav = nav.dropna()
    yrs = (nav.index[-1] - nav.index[0]).days / 365.25
    return float((nav.iloc[-1] / nav.iloc[0]) ** (1 / yrs) - 1)


def maxdd(nav):
    nav = nav.dropna()
    return float((nav / nav.cummax() - 1).min())


def seg_dd(nav, keys=SEGV):
    o = {}
    for k in keys:
        a, b = SEGMENTS[k]
        s = nav.loc[a:b].dropna()
        o[k] = float((s / s.cummax() - 1).min()) if len(s) > 2 else float('nan')
    return o
