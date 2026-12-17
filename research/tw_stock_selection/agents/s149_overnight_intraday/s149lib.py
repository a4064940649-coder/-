#!/usr/bin/env python3
"""S149 共用程式庫：個股「隔夜報酬（參考價→開盤）對盤中報酬（開盤→收盤）」拆解當獨立排序選股，正式引擎設定。
引擎：沿用 S140 的載入與模擬（agents/s140_sbl_signal/s140lib：正式管線五個開關全開、s10lib.simulate_s10 原函式、W10_70、嚴成本、空位 0050），
      S140 任何檔案都不改；只把面板快取目錄改到 scratchpad/s149/cache（避免與同時進行的其他題目共用快取互相干擾）。
      換股日＝正式 A10 換股日（每月一次）；池內訊號排名前 10 買、換股日跌出前 30 才賣（X30）。同 S143、S144、S146。
時點：訊號日 k 收盤決定（只用列 ≤ k 的開盤、收盤、參考價）、k＋1 開盤成交。日 K 當日收盤即可得，不需延遲。
隔夜／盤中的定義（逐日、逐股；對數報酬）：
  on(t)＝ln(開盤 O ÷ 參考價 REFS)；id(t)＝ln(收盤 C ÷ 開盤 O)；on＋id＝ln(C ÷ REFS)＝當日含息報酬。
  參考價 REFS（＝當日漲跌停基準價，已含除權息、減資、面額變更調整；不是單純前收）：
   上市：正式引擎的 P.REF（收盤 − 官方漲跌價差；除權息日＝TWT49U 除權息參考價〔現增除權超出 ±10.1% 改前收〕；前一日無成交＝前一成交收盤；
         減資／面額變更恢復買賣日＝事件參考價）。
   上櫃：正式引擎沒有上櫃除權息參考價（官方日 K 在除權息日漲跌價差＝0 → P.REF＝當日收盤，會讓隔夜＝−盤中，不能用）。本題只在訊號計算補：
         (a) 當天在 raw/tsd_extra/otc_exright（櫃買除權息參考價）→ REFS＝ref_price（收盤落在 ±10.1% 以外＝現增除權 → 改前一成交收盤，同上市規則）；
         (b) 當天在 otc_reduce／otc_parvalue（減資／面額變更恢復買賣）→ REFS＝ref_price；
         (c) 不在事件表、漲跌價差＝0（或缺）但收盤 ≠ 前一成交收盤：前一日無成交且漲跌 ≤ 10.5% → REFS＝前一成交收盤；其餘（研判除權息但無來源）→ 該日無效。
         引擎的模擬（成交、漲跌停、淨值）完全不動，仍用 P.REF／P.R。
  無效日（on＝id＝0，不計入有效天數）：當日無成交、開盤或參考價缺、|O÷REFS−1| > 10.5%（新上市前五日無漲跌幅、資料錯、參考價不明）、|C÷O−1| > 22%、上櫃 (c) 無來源日。
  鎖死日（O＝H＝L＝C 且收在漲停價或跌停價，一價到底）：隔夜報酬雖然是真的，但當天價格被漲跌幅限制卡住、沒有盤中價格發現，不反映兩類投資人的拉鋸
         → 主版本視同無效日（on＝id＝0）。描述版 KEEP 保留鎖死日（只對凍結格報，不計試驗）。
訊號（窗 W 個交易日、到列 k 為止；有效天數需 ≥ 0.8W）：ON＝Σon、ID＝Σid；
  TUG＝ID − ON（盤中強、隔夜弱者優先）；LOWON＝−ON（隔夜弱者優先）；HIID＝ID（盤中強者優先）。
股池（列 k）：M＝流動性池（60 日均額 ≥ 1,000 萬、收盤 ≥ 10、非創新板）上市＋上櫃且訊號有值；M300＝M ∩ 60 日均成交值前 300 名。
一律 python3 -I -B；暫存放 scratchpad/s149。"""
import sys, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
sys.path.insert(0, str(AG / 's140_sbl_signal'))
import s140lib as B                                         # noqa: E402
from s140lib import s19lib, s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib, COSTS, XL   # noqa: E402,F401
SCR = B.SCR.parent / 's149'
TMP = SCR / 'cache'
TMP.mkdir(parents=True, exist_ok=True)
for _mod, _attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                    (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
    setattr(_mod, _attr, TMP)                               # 快取目錄改到本題（s140lib 的程式碼不動）

CAPS, SHIFTS, SEGMENTS, SEGV, TARGET = B.CAPS, B.SHIFTS, B.SEGMENTS, B.SEGV, B.TARGET
load, signal_rows, fresh_from, seg_dd, top5_share = B.load, B.signal_rows, B.fresh_from, B.seg_dd, B.top5_share
FIRST_MONTH = B.FIRST_MONTH
NPICK, NEXIT, TOPN_BIG = 10, 30, 300
ON_LIM, ID_LIM, MIN_FRAC = 0.105, 0.22, 0.8

# ---------------------------------------------------------------- 格子（PREREG 登記；之後不得改）
SIGNALS = ('TUG', 'LOWON', 'HIID')
WINDOWS = (20, 60)
POOLS = ('M', 'M300')
CELLS = tuple(f'{s}|W{w}|{p}' for s in SIGNALS for w in WINDOWS for p in POOLS)
MAIN_CANDIDATE = 'TUG|W20|M'


class OI:
    """逐日隔夜／盤中對數報酬面板（T×N）與滾動加總。"""
    def __init__(self, P):
        self.P = P
        T, N = P.T, P.N
        z = np.load(cslib.build_panel(), allow_pickle=False)
        keep = pd.DatetimeIndex(z['IDX']) <= cslib.END
        assert int(keep.sum()) == T and (np.array(z['COLS']) == P.COLS).all()
        H, Lw, CHG0 = z['H'][keep], z['L'][keep], z['CHG'][keep]
        O, C, MK = np.asarray(P.O, float), np.asarray(P.C, float), np.asarray(P.MK)
        has = np.isfinite(C) & (C > 0)
        CF = pd.DataFrame(np.where(has, C, np.nan)).ffill().to_numpy()
        prevC = np.vstack([np.full((1, N), np.nan), CF[:-1]])
        prev_tr = np.vstack([np.zeros((1, N), bool), has[:-1]])
        REFS = np.array(P.REF, dtype=float, copy=True)
        tp = MK == 2
        idx = pd.DatetimeIndex(P.IDX); di = {str(d.date()): i for i, d in enumerate(idx)}; ci = {str(c): j for j, c in enumerate(P.COLS)}
        cnt = {}
        EV = np.zeros((T, N), bool)

        def put(name, kind):
            e = XL.load(name, columns=['date', 'code', 'ref_price'])
            e = e[e['code'].astype(str).isin(ci) & e['date'].astype(str).isin(di) & (pd.to_numeric(e['ref_price'], errors='coerce') > 0)]
            e = e.drop_duplicates(['date', 'code'], keep='last')
            t = e['date'].astype(str).map(di).to_numpy(); j = e['code'].astype(str).map(ci).to_numpy(); r = e['ref_price'].to_numpy(float)
            m = tp[t, j] & has[t, j]
            t, j, r = t[m], j[m], r[m]
            if kind == 'exright':
                with np.errstate(invalid='ignore', divide='ignore'):
                    rr = C[t, j] / r
                oob = ~((rr >= 0.899) & (rr <= 1.101))
                r = np.where(oob, prevC[t, j], r)
                cnt[name + '_rights_issue_fallback'] = int(oob.sum())
            REFS[t, j] = r; EV[t, j] = True
            cnt[name] = int(len(t))

        put('otc_exright', 'exright'); put('otc_reduce', 'reduce'); put('otc_parvalue', 'reduce')
        zero = np.nan_to_num(CHG0) == 0
        with np.errstate(invalid='ignore', divide='ignore'):
            moved = has & np.isfinite(prevC) & (np.abs(C - prevC) > 1e-9)
            sus = tp & ~EV & zero & moved                                        # 上櫃：漲跌價差 0 但收盤有變、又不在事件表
            fixb = sus & ~prev_tr & (np.abs(C / prevC - 1) <= 0.105)
        REFS[fixb] = prevC[fixb]
        nosrc = sus & ~fixb
        cnt['tpex_prev_untraded_fix'] = int(fixb.sum()); cnt['tpex_suspected_exright_no_source'] = int(nosrc.sum())
        with np.errstate(invalid='ignore', divide='ignore'):
            okp = has & np.isfinite(O) & (O > 0) & np.isfinite(REFS) & (REFS > 0)
            on = np.where(okp, np.log(O / REFS), np.nan); idr = np.where(okp, np.log(C / O), np.nan)
            big = okp & ((np.abs(O / REFS - 1) > ON_LIM) | (np.abs(C / O - 1) > ID_LIM))
            t1 = cslib.tick(REFS * 1.10); LU = np.floor(REFS * 1.10 / t1 + 1e-9) * t1
            t2 = cslib.tick(REFS * 0.90); LD = np.ceil(REFS * 0.90 / t2 - 1e-9) * t2
            one = okp & (O == C) & (H == C) & (Lw == C)
            lock = one & ~big & ((C >= LU - 1e-9) | (C <= LD + 1e-9))
        valid_keep = okp & ~big & ~nosrc
        valid = valid_keep & ~lock
        tw = MK == 1
        cnt.update(days_listed=int((MK > 0).sum()), days_traded=int(has.sum()), days_valid=int(valid.sum()), days_lock=int(lock.sum()),
                   days_lock_up=int((lock & (C >= LU - 1e-9)).sum()), days_big_or_nolimit=int(big.sum()), days_no_open_or_ref=int((has & ~okp).sum()),
                   twse_exright_days=int(P.exright_info['n_twt49u']) if getattr(P, 'exright_info', None) else None)
        self.cnt = cnt
        self.valid, self.valid_keep, self.lock, self.EV, self.tp, self.tw = valid, valid_keep, lock, EV, tp, tw
        self.on_raw, self.id_raw, self.REFS = on, idr, REFS
        self._cs = {}
        for nm, v in (('main', valid), ('keep', valid_keep)):
            a = np.where(v, on, 0.0); b = np.where(v, idr, 0.0)
            z0 = np.zeros((1, N))
            self._cs[nm] = (np.vstack([z0, np.cumsum(a, axis=0)]), np.vstack([z0, np.cumsum(b, axis=0)]), np.vstack([z0, np.cumsum(v, axis=0)]))
        del z, H, Lw, CHG0
        gc.collect()

    def sums(self, k, w, variant='main'):
        """列 k−w+1 … k 的 Σon、Σid、有效天數。"""
        A, Bc, Vc = self._cs[variant]
        a = max(k + 1 - w, 0)
        return A[k + 1] - A[a], Bc[k + 1] - Bc[a], Vc[k + 1] - Vc[a]

    def feats(self, k, w, variant='main'):
        on, idr, n = self.sums(k, w, variant)
        ok = n >= MIN_FRAC * w
        nan = lambda x: np.where(ok, x, np.nan)
        return dict(TUG=nan(idr - on), LOWON=nan(-on), HIID=nan(idr), ON=nan(on), ID=nan(idr), n=n)


def pools(P, UA, F, k, sgn):
    base = UA[k] & np.isfinite(F[sgn])
    v = np.where(UA[k], np.nan_to_num(P.V60s[k].astype(np.float64), nan=-1.0), -np.inf)
    top = np.zeros(P.N, bool); top[np.argsort(-v, kind='stable')[:TOPN_BIG]] = True
    return dict(M=base, M300=base & top)


def order_cell(P, UA, FU, k, cell, variant='main'):
    """回傳依訊號排序（好→差）的股池索引與分數。同分依 60 日均成交值大者優先。"""
    sgn, w, pool = cell.split('|')
    F = FU.feats(k, int(w[1:]), variant)
    ok = pools(P, UA, F, k, sgn)[pool]
    sc = F[sgn]
    idx = np.flatnonzero(ok)
    v60 = np.nan_to_num(P.V60s[k][idx].astype(np.float64), nan=0.0)
    o = idx[np.lexsort((-v60, -sc[idx]))]
    return o, sc


def make_signal(P, UA, FU, RT, cell, shift=0, variant='main', first=FIRST_MONTH, rng=None):
    """cell → simulate_s10 要的 S。'CUR'＝名單永遠空白（全 0050）。rng 不為 None＝隨機對照（同股池、同檔數、同出場緩衝，名次隨機）。"""
    sig = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan); X = np.zeros((P.T, P.N), bool)
    info = []
    for m, k in signal_rows(P, RT, shift, first):
        if cell == 'CUR':
            info.append(dict(month=str(m), k=int(k), n_tgt=NPICK))
            continue
        o, sc = order_cell(P, UA, FU, k, cell, variant)
        if rng is not None:
            o = rng.permutation(o)
        tgt = o[:NPICK]
        sig[k, tgt] = True; rank[k, tgt] = -np.arange(len(tgt), dtype=float)
        X[k, :] = True; X[k, o[:NEXIT]] = False
        info.append(dict(month=str(m), k=int(k), sig_date=str(P.IDX[k].date()), n_pool=int(len(o)), n_tgt=int(len(tgt)),
                         targets=[str(P.COLS[j]) for j in tgt], scores=[float(sc[j]) for j in tgt]))
    sigrows = np.zeros(P.T, bool)
    if info:
        sigrows[[x['k'] for x in info]] = True
    return dict(sig=sig, rank=rank, X=X, SD=None, max_hold=None, info=info, sigrows=sigrows)


def sim(P, S, U, cap=1e6, cost='strict', block=None, fresh=False):
    S1 = fresh_from(S) if fresh else S
    return s10lib.simulate_s10(P, S1, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS[cost], capital=cap, block=block)
