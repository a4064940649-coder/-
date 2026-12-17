#!/usr/bin/env python3
"""S151 共用程式庫：投信季底作帳後的「季初回吐」——避開型訊號，做成「骨架剔除」形式。
骨架（REP）＝不剔除的被動組合；格子＝同一骨架，但在每季第一個交易日（＋進場位移）開盤把「季底前投信買超最大者」賣掉、
賣得的錢按當時持股比例分給其餘持股，H 個交易日後開盤買回（權重＝最近一次月換股的骨架權重），其餘時間與 REP 完全相同。
只剔除、不加碼任何特定股票、不放骨架外的股票；不碰 SURGE 規則。
引擎（本檔自寫日頻 NAV；寫法沿用 agents/s145_0050_exclude/s145lib.simulate，加上季初剔除／買回兩種覆蓋交易）：
  面板＝agents/s140_sbl_signal/s140lib.load()（正式管線五個開關全開；S140 檔案不動）。含息日報酬 R＝收盤÷參考價−1。
  骨架月換股：正式 A10 換股日（s140lib.signal_rows）往後平移 off 個交易日；列 k 收盤決定、k＋1 開盤成交。起跑列收盤另有一次起始建倉。
  季底列 q＝每年 3、6、9、12 月最後一個交易日。訊號只用列 ≤ q 的投信買賣超（當日盤後公布）→ q＋1＋s 開盤剔除、q＋1＋s＋H 開盤買回。
  成交日 t：持股 × O[t]÷REF[t]（含除權息）→ 開盤換股（成本）→ × C[t]÷O[t]；其餘日 ×(1＋R)。t 日無開盤價 → 該檔不交易、照原值續抱。
  下市 → 前收盤值扣賣出成本轉現金，下一次月換股再投入。
  成本（嚴成本，同 s10lib COSTS['strict'] 股票口徑、同 S145）：買＝FEE＋滑價；賣＝FEE＋TAX＋滑價；FEE＝0.1425%×0.28、TAX＝0.3%、
    滑價＝0.5×跳動單位÷開盤價＋0.3%。strict_x2＝FEE、TAX、半跳動 ×2、額外滑價 0.6%。zero＝不扣成本。
骨架兩種：
  T50 ＝PIT 臺灣50 成分（agents/c4e/fix_pool/data/membership_fix.json）× PIT 股數（agents/o_0050_tilt_pit/data/shares_pit.parquet）× 收盤，市值加權（同 S145 的 REP）。
        保護：市值權重 > 20% 的成分（實際上只有 2330）不剔除。每季剔除 NFLAG＝5 檔。
  M300＝流動性池（UA：60 日均額 ≥ 1,000 萬、收盤 ≥ 10、非創新板、上市＋上櫃）中 60 日均成交值前 300 名，等權。每季剔除 NFLAG＝30 檔。
訊號 TRUSTW（列 q）＝近 W 個交易日（列 q−W＋1～q）投信淨買超股數合計 ÷ 列 q 發行股數（raw/tsd_extra/daily 的 shares，前值補最多 5 日）。
  剔除名單＝列 q 的骨架股池中 TRUSTW > 0 者由大到小前 NFLAG 檔（不足就少剔；同值依 60 日均成交值大者優先）。
一律 python3 -I -B；暫存 scratchpad/s151。"""
import sys, json, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(AG / 's140_sbl_signal'))
import s140lib as B                                         # noqa: E402
from s140lib import s19lib, s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib, COSTS, XL   # noqa: E402,F401
SCR = B.SCR.parent / 's151'
TMP = SCR / 'cache'
TMP.mkdir(parents=True, exist_ok=True)
for _mod, _attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                    (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
    setattr(_mod, _attr, TMP)                               # 快取目錄改到本題（s140lib 的程式碼不動）

MEMBERSHIP = AG / 'c4e' / 'fix_pool' / 'data' / 'membership_fix.json'
SHARES = AG / 'o_0050_tilt_pit' / 'data' / 'shares_pit.parquet'
SEGMENTS, SEGV, TARGET = B.SEGMENTS, B.SEGV, B.TARGET
FIRST_MONTH = B.FIRST_MONTH
FEE, TAX = 0.001425 * 0.28, 0.003
PROTECT_W = 0.20
TOPN_BIG = 300
NFLAG = dict(T50=5, M300=30)
ENTRY_SHIFTS = (0, 1, 2, 3)                                 # 季初剔除成交日往後平移（交易日）
OFFSETS = (0, 4, 8, 12, 16)                                 # 骨架月換股日平移（交易日）
PATHS = tuple((s, o) for o in OFFSETS for s in ENTRY_SHIFTS)   # 20 條路徑；主跑＝(0, 0)
TRAIN_START, TRAIN_END_BEFORE = '2016-02-01', '2022-01-01'  # 訓練窗：2016-01-29 收盤 → 2021-12-30 收盤
REP = 'REP'

# ---------------------------------------------------------------- 格子（PREREG 登記；之後不得改）：骨架 | 投信買超回看 W | 剔除 H 個交易日
CELLS = tuple(f'{p}|W{w}|H{h}' for p in ('M300', 'T50') for w in (10, 20, 60) for h in (10, 20))
PRIMARY = 'M300|W20|H10'


def parse(cell):
    p, w, h = cell.split('|')
    return p, int(w[1:]), int(h[1:])


def cost_params(kind):
    return dict(strict=dict(cm=1.0, xs=0.003), strict_x2=dict(cm=2.0, xs=0.006), zero=dict(cm=0.0, xs=0.0))[kind]


class Ctx:
    """載入面板、0050 成分、PIT 股數、投信買賣超、發行股數。"""
    def __init__(self):
        self.P, self.UA, self.UT, self.RT = B.load()
        P = self.P
        idx = self.idx = pd.DatetimeIndex(P.IDX); T, N = P.T, P.N
        cmap = self.cmap = {str(c): j for j, c in enumerate(P.COLS)}
        mem = json.loads(MEMBERSHIP.read_text())
        self.mdates = pd.DatetimeIndex(sorted(pd.Timestamp(k) for k in mem))
        self.mem = {pd.Timestamp(k): v for k, v in mem.items()}
        S = pd.read_parquet(SHARES); S.columns = [str(c) for c in S.columns]
        S = S.reindex(index=idx.union(S.index)).ffill().reindex(idx)
        self.SHP = S.reindex(columns=[str(c) for c in P.COLS]).to_numpy(np.float64)
        del S
        self.listed = P.MK > 0
        dmap = {d: i for i, d in enumerate(idx.strftime('%Y-%m-%d'))}
        a, b = str(idx[0].date()), str(idx[-1].date())
        TRU = np.zeros((T, N), np.float64); HAS = np.zeros((T, N), bool)
        self.rows = {}; self.inst_dates = {}
        for nm in ('inst_tpex', 'inst_twse'):                  # 後讀蓋先讀：同日兩邊都有時以上市為準（同 S144）
            m = 0; ds = set()
            for y in range(idx[0].year, idx[-1].year + 1):
                d = XL.load(nm, max(a, f'{y}-01-01'), min(b, f'{y}-12-31'), columns=['date', 'code', 'trust'])
                d['d'] = d['date'].astype(str); ds |= set(d['d'].unique())
                d = d[d['code'].isin(cmap)]
                ti = d['d'].map(dmap); ok = ti.notna().to_numpy()
                t = ti.to_numpy()[ok].astype(int); j = d['code'].map(cmap).to_numpy()[ok].astype(int)
                TRU[t, j] = np.nan_to_num(d['trust'].to_numpy()[ok].astype(np.float64)); HAS[t, j] = True
                m += int(ok.sum()); del d
            self.rows[nm] = m; self.inst_dates[nm] = ds
        self.cTRU = np.cumsum(TRU, axis=0)
        self.TRUd = TRU.astype(np.float32)
        del TRU, HAS
        SHR = np.full((T, N), np.nan, np.float64)
        for y in range(idx[0].year, idx[-1].year + 1):
            d = XL.load('daily', max(a, f'{y}-01-01'), min(b, f'{y}-12-31'), columns=['date', 'code', 'market', 'shares'])
            d = d[d['market'].isin(['twse', 'tpex']) & d['code'].isin(cmap)].drop_duplicates(['date', 'code'], keep='last')
            ti = d['date'].astype(str).map(dmap); ok = ti.notna().to_numpy()
            SHR[ti.to_numpy()[ok].astype(int), d['code'].map(cmap).to_numpy()[ok].astype(int)] = d['shares'].to_numpy()[ok].astype(float)
            del d
        SHR[SHR <= 0] = np.nan
        self.SHR = pd.DataFrame(SHR).ffill(limit=5).to_numpy(np.float64)
        del SHR
        per = idx.to_period('Q')
        self.qrows = np.array([int(np.flatnonzero(per == q)[-1]) for q in per.unique()[:-1]])   # 每季最後一個交易日（面板最後一季未結束，不取）
        self.lastb = lambda d: int(np.flatnonzero(idx < pd.Timestamp(d))[-1])
        gc.collect()

    # ---------------- 骨架
    def members50(self, t):
        i = self.mdates.searchsorted(self.idx[t], side='right') - 1
        assert i >= 0
        return np.array(sorted(self.cmap[c] for c in self.mem[self.mdates[i]] if c in self.cmap))

    def pool(self, k, p):
        """列 k 收盤時的骨架（k＋1 開盤適用）：回傳 (欄號, 權重)。"""
        if p == 'T50':
            js = self.members50(min(k + 1, self.P.T - 1))
            mc = self.SHP[k, js] * self.P.CF[k, js]
            ok = np.isfinite(mc) & (mc > 0)
            js, mc = js[ok], mc[ok]
            return js, mc / mc.sum()
        ua = self.UA[k]
        v = np.where(ua, np.nan_to_num(self.P.V60s[k].astype(np.float64), nan=-1.0), -np.inf)
        js = np.sort(np.argsort(-v, kind='stable')[:TOPN_BIG])
        js = js[ua[js]]
        return js, np.full(len(js), 1.0 / len(js))

    # ---------------- 訊號
    def trustw(self, q, W):
        with np.errstate(invalid='ignore', divide='ignore'):
            x = (self.cTRU[q] - self.cTRU[q - W]) / self.SHR[q]
        return np.where(np.isfinite(x), x, np.nan)

    def flags(self, q, cell, rng=None):
        """列 q（季底）的剔除名單（欄號陣列）。rng 不為 None＝隨機對照（同池、同檔數、排除受保護者）。"""
        p, W, _ = parse(cell)
        js, w = self.pool(q, p)
        elig = js[w <= PROTECT_W] if p == 'T50' else js
        x = self.trustw(q, W)[elig]
        ok = np.isfinite(x) & (x > 0)
        n = min(NFLAG[p], int(ok.sum()))
        if rng is not None:
            return np.sort(rng.choice(elig, size=n, replace=False))
        c = elig[ok]; xv = x[ok]
        v60 = np.nan_to_num(self.P.V60s[q][c].astype(np.float64), nan=0.0)
        return np.sort(c[np.lexsort((-v60, -xv))][:n])

    def reb_rows(self, off, start_row, end_row):
        return [k for m, k in B.signal_rows(self.P, self.RT, off, FIRST_MONTH) if start_row < k < end_row]

    def q_in(self, lo, hi):
        """季底列 q，lo ≤ q ≤ hi。"""
        return [int(q) for q in self.qrows if lo <= q <= hi]


def build_events(ctx, cell, s, off, start_row, end_row, qlist, flagfn=None, block=None):
    """回傳 (reb：{成交列 t: (js, w)}, exc：{t: 欄號集合}, inc：{t: 欄號集合})。cell＝'REP|T50'／'REP|M300' 或 CELLS 的 id。
    flagfn(q) → 欄號陣列（乾跑／隨機對照用）；block＝{(q, j)}：這些剔除不做（V3）。"""
    p = cell.split('|')[1] if cell.startswith('REP') else parse(cell)[0]
    reb = {start_row + 1: ctx.pool(start_row, p)}
    for k in ctx.reb_rows(off, start_row, end_row):
        reb[k + 1] = ctx.pool(k, p)
    exc, inc = {}, {}
    if not cell.startswith('REP'):
        H = parse(cell)[2]
        for q in qlist:
            f = flagfn(q) if flagfn is not None else ctx.flags(q, cell)
            f = {int(j) for j in f}
            if block:
                f = {j for j in f if (q, j) not in block}
            te = q + 1 + s
            if not f or te > end_row or te <= start_row:
                continue
            exc.setdefault(te, set()).update(f)
            if te + H <= end_row:
                inc.setdefault(te + H, set()).update(f)
    return reb, exc, inc


def simulate(ctx, ev, start_row, end_row, cost='strict'):
    """start_row 收盤全現金 → end_row 收盤。回傳 (nav Series, 統計)。"""
    reb, exc, inc = ev
    P = ctx.P
    cp = cost_params(cost); cm, xs = cp['cm'], cp['xs']
    O, C, R, REF = P.O, P.C, P.R, P.REF
    N = P.N
    h = np.zeros(N); cash = 1.0
    wplan = np.zeros(N)                                      # 最近一次月換股的骨架權重（未剔除前）
    excl = np.zeros(N, bool)                                 # 目前被剔除者
    nav = np.full(end_row - start_row + 1, np.nan); nav[0] = 1.0
    st = dict(turnover=0.0, cost=0.0, n_trade_days=0, n_reb=0, n_exc=0, n_inc=0, frozen=0, delist=0, excl_days_w=0.0)
    for t in range(start_row + 1, end_row + 1):
        dead = (h > 0) & ~ctx.listed[t]
        if dead.any():
            for j in np.flatnonzero(dead):
                if not ctx.listed[t:, j].any():
                    cash += h[j] * (1 - FEE * cm - TAX * cm - xs); h[j] = 0.0; st['delist'] += 1
        if t in reb or t in exc or t in inc:
            o = O[t]; ref = REF[t]
            trd = np.isfinite(o) & (o > 0) & np.isfinite(ref) & (ref > 0)
            h = np.where(trd, h * np.where(trd, o / np.where(trd, ref, 1.0), 1.0), h)
            frz = (h > 0) & ~trd
            st['frozen'] += int(frz.sum())
            cur = np.where(frz, 0.0, h)
            isreb = t in reb
            Vt = cur.sum() + (cash if isreb else 0.0)        # 覆蓋交易不動現金（下市轉入的現金同 REP，等月換股再投入）
            back = np.zeros(N, bool)
            if t in inc:
                jj = np.fromiter(inc[t], int); back[jj] = excl[jj]; excl[jj] = False; st['n_inc'] += int(back.sum())
            if t in exc:
                jj = np.fromiter(exc[t], int); excl[jj] = True; back[jj] = False; st['n_exc'] += len(jj)
            if isreb:
                js, w = reb[t]
                wplan = np.zeros(N); wplan[js] = w
                tgt_w = np.where(excl, 0.0, wplan)
                tgt_w[~trd] = 0.0
                st['n_reb'] += 1
            else:
                # 覆蓋交易：被剔除者 → 0；買回者 → 骨架權重；其餘按現值比例吃下差額
                tgt_w = np.zeros(N)
                bk = back & trd & (wplan > 0)
                tgt_w[bk] = wplan[bk]
                oth = ~bk & ~(excl & trd) & (cur > 0)
                so = cur[oth].sum()
                if so > 0:
                    tgt_w[oth] = cur[oth] / so * max(1.0 - tgt_w[bk].sum(), 0.0)
            if tgt_w.sum() > 0:
                tgt_w = tgt_w / tgt_w.sum()
                tk = np.where(trd, cslib.tick(np.where(trd, o, 1.0)), 0.0)
                sl = np.where(trd, 0.5 * cm * tk / np.where(trd, o, 1.0) + xs, 0.0)
                rb_ = FEE * cm + sl; rs_ = FEE * cm + TAX * cm + sl
                Tv = Vt
                for _ in range(4):
                    tgt = tgt_w * Tv
                    c = (rb_ * np.clip(tgt - cur, 0, None)).sum() + (rs_ * np.clip(cur - tgt, 0, None)).sum()
                    Tv = Vt - c
                tgt = tgt_w * Tv
                st['turnover'] += float(np.clip(cur - tgt, 0, None).sum() / max(Vt, 1e-12)); st['cost'] += float((Vt - Tv) / max(Vt, 1e-12)); st['n_trade_days'] += 1
                h = np.where(frz, h, tgt)
                if isreb:
                    cash = 0.0
            with np.errstate(invalid='ignore', divide='ignore'):
                oc = np.where(trd, C[t] / np.where(trd, o, 1.0), 1.0)
            oc = np.where(np.isfinite(oc), oc, 1.0)
            h = np.where(frz, h * (1 + R[t]), h * oc)
        else:
            h = h * (1 + R[t])
        nav[t - start_row] = h.sum() + cash
    s = pd.Series(nav, index=P.IDX[start_row:end_row + 1])
    yrs = (end_row - start_row) / 245.0
    st['turnover_per_year'] = st['turnover'] / yrs; st['cost_per_year'] = st['cost'] / yrs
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


def mech(ctx, qlist, rng=None):
    """機制分組（等權、不扣成本、季為單位）。每個（池, W）：剔除名單 vs 同池其餘；另加全流動性池 M 的「TRUSTW>0 前 1/10」。
    報酬：季初 h 日＝q＋1 開盤 → q＋h 收盤（含息）；季底前 10 日＝q−10 收盤 → q 收盤；q→q＋1 開盤缺口；
    另算季初 10 日投信淨買超 ÷ 股本（名單內平均；直接檢查「回吐」有沒有發生）。rng＝亂數名單（乾跑）。"""
    P = ctx.P; G, O, C, REF = P.G, P.O, P.C, P.REF
    out = {}
    for p in ('M300', 'T50', 'M'):
        for W in (10, 20, 60):
            rec = []
            for q in qlist:
                if p == 'M':
                    js = np.flatnonzero(ctx.UA[q])
                    x = ctx.trustw(q, W)[js]; ok = np.isfinite(x) & (x > 0)
                    n = max(int(round(len(js) * 0.1)), 1); n = min(n, int(ok.sum()))
                    fl = js[ok][np.argsort(-x[ok], kind='stable')[:n]] if rng is None else rng.choice(js, size=n, replace=False)
                else:
                    js, _ = ctx.pool(q, p)
                    fl = ctx.flags(q, f'{p}|W{W}|H10', rng=rng)
                isf = np.isin(js, fl)
                r = dict(q=str(P.IDX[q].date()), n_flag=int(isf.sum()), n_pool=int(len(js)))
                with np.errstate(invalid='ignore', divide='ignore'):
                    pre = G[q, js] / G[q - 10, js] - 1
                    gap = O[q + 1, js] / REF[q + 1, js] - 1 if q + 1 < P.T else np.full(len(js), np.nan)
                    d = lambda v: float(np.nanmean(v[isf]) - np.nanmean(v[~isf])) if isf.any() and (~isf).any() else np.nan
                    r['pre10'] = d(pre); r['gap'] = d(gap)
                    for hh in (5, 10, 20):
                        if q + hh < P.T:
                            v = G[q + hh, js] / G[q + 1, js] * (C[q + 1, js] / O[q + 1, js]) - 1
                            r[f'h{hh}'] = d(v); r[f'h{hh}_flag'] = float(np.nanmean(v[isf])) if isf.any() else np.nan
                        else:
                            r[f'h{hh}'] = np.nan; r[f'h{hh}_flag'] = np.nan
                    if q + 10 < P.T:
                        tf = (ctx.cTRU[q + 10, js] - ctx.cTRU[q, js]) / ctx.SHR[q, js]
                        r['trust_next10_flag_pct'] = float(np.nanmean(tf[isf]) * 100) if isf.any() else np.nan
                        r['trust_next10_rest_pct'] = float(np.nanmean(tf[~isf]) * 100)
                    tw = ctx.trustw(q, W)[js]
                    r['trustw_flag_pct'] = float(np.nanmean(tw[isf]) * 100) if isf.any() else np.nan
                rec.append(r)
            df = pd.DataFrame(rec)
            sm = dict(n_q=int(len(df)), n_flag_mean=float(df['n_flag'].mean()), n_pool_mean=float(df['n_pool'].mean()))
            for c in ('pre10', 'gap', 'h5', 'h10', 'h20'):
                v = df[c].dropna()
                sm[c] = dict(mean_pct=float(v.mean() * 100), t=float(v.mean() / (v.std(ddof=1) / np.sqrt(len(v)))) if len(v) > 2 and v.std(ddof=1) > 0 else None,
                             n=int(len(v)), neg_share=float((v < 0).mean()) if len(v) else None)
            for c in ('trust_next10_flag_pct', 'trust_next10_rest_pct', 'trustw_flag_pct'):
                sm[c] = float(df[c].mean()) if c in df else None
            if 'trust_next10_flag_pct' in df:
                sm['trust_next10_flag_neg_quarters'] = int((df['trust_next10_flag_pct'] < 0).sum())
            sm['by_q'] = df.to_dict('records')
            out[f'{p}|W{W}'] = sm
    return out
