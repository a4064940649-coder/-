#!/usr/bin/env python3
"""S150 共用程式庫：自由現金流殖利率＝（營業現金流 − 資本支出）÷ 市值，當「獨立排序」選股（上市＋上櫃、一般業），正式引擎設定。
引擎：沿用 S140 的載入與模擬（agents/s140_sbl_signal/s140lib：正式管線五個開關全開、s10lib.simulate_s10 原函式、W10_70、嚴成本、空位 0050），
      財報時點沿用 S143 的 FUND.pick（agents/s143_quality_invest/s143lib；未改動）。S140、S143 任何檔案都不改；
      只把面板快取目錄改到 scratchpad/s150/cache（避免與同時進行的其他題目共用快取）。
      換股日＝正式 A10 換股日（每月一次）；池內訊號排名前 10 買、換股日跌出前 30 才賣（X30）。同 S143、S144、S146、S149。
資料（只讀）：raw/tsd_extra/fs_xbrl（元；operating_cash_flow_ytd、capex_ytd、net_income_ytd、operating_income_ytd，皆為年初至今累計；2013Q1～）、
      filing_dates（財報電子檔實際上傳時戳）、daily（close 未還原收盤價、shares 發行股數；2015-01-05～）。
會計處理（必守）：
  1. 累計制 → 近四季（TTM）：TTM(q)＝本季累計＋去年全年累計 − 去年同季累計；Q4＝全年累計。三個數缺一 → 缺值。不用單季值（單季現金流受營運資金季節性影響太大）。
  2. 資本支出：capex_ytd 在來源是現金流出、以負數記（95.8% 為負、2.2% 為 0、0.03% 為正）。CAPX＝|capex_ytd|；
     capex_ytd 空白（一般業約 1.7%；來源說明「空白＝該公司該季沒有這個科目」）→ 當 0（該期沒有購置不動產、廠房及設備）。營業現金流空白 → 缺值。
     FCF（累計）＝operating_cash_flow_ytd − CAPX。不含無形資產購置、處分資產收入、租賃本金償還（來源沒有這些欄）。
  3. 金融業：只算一般業（fs_xbrl industry_template＝ci，逐季判定）；銀行 basi、證券 bd、金控 fh、保險 ins、mim → 缺值、不進股池。
     理由：金融業的營業現金流含存放款、附買回、保單準備等資金部位增減，不是「賺到的現金」，資本支出也不是其主要投資形式，FCF 無意義。
  4. 市值 MC＝訊號日（列 k）發行股數 × 未還原收盤價（daily；當日無列 → 往前最多 10 個交易日取最近一筆）。只用列 ≤ k。發行股數含庫藏股、不含特別股另計價。
  5. 合併／個體：fs_xbrl 一家一季一列（有合併用合併 cr，否則個體 ir），照來源。
訊號（高者優先；方向事前寫死）：
  FCFY ＝TTM FCF ÷ MC                               自由現金流殖利率（本題主訊號）
  FCFY2＝（TTM FCF(q)＋TTM FCF(q−4)）÷ 2 ÷ MC        兩年平均自由現金流殖利率（資本支出與營運資金一年一年起伏大，取兩年平滑）
  CFOY ＝TTM 營業現金流 ÷ MC                        不扣資本支出的對照（看「扣資本支出」有沒有加分）
門檻（看公司，不看用哪個訊號；三個訊號的 SUS 格用同一個條件）：RAW＝無；
  SUS（可持續）＝近四季營業利益 > 0 且近四季稅後淨利 > 0 且 近四季 FCF ≤ 2 × 近四季稅後淨利。
  理由：自由現金流長期不可能遠高於盈餘；高出一倍以上多半來自一次性收回營運資金（建設業交屋、收回應收、去化存貨）或折舊遠大於再投資，不是可持續的現金流。
描述用（不開格）：CAPXY＝−TTM CAPX ÷ MC（資本支出低者優先）、EY＝TTM 稅後淨利 ÷ MC（盈餘殖利率）。
時點（必守；S143 FUND.pick）：季 kq 在訊號日 d（收盤後決定、d＋1 開盤成交）可用 ⇔ 該檔該季 filing_dates 各文件 uploaded_at 最小值的日期 < d；
  沒有上傳日 → 法定期限（Q1 5/15、Q2 8/14、Q3 11/14、Q4 隔年 3/31）< d。由「季底 < d 的最新一季」往回最多 4 季取第一個可用且 fs_xbrl 有列者。
  FCFY2 用到的 q−4 季必然更早公告。timing='DL'＝一律只用法定期限（描述用）。
股池（列 k）：M＝流動性池（60 日均額 ≥ 1,000 萬、收盤 ≥ 10、非創新板）上市＋上櫃、一般業且訊號有值（SUS 格再加門檻）；M300＝M ∩ 流動性池 60 日均成交值前 300 名。
一律 python3 -I -B；暫存放 scratchpad/s150。"""
import sys, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
sys.path.insert(0, str(AG / 's140_sbl_signal'))
sys.path.insert(0, str(AG / 's143_quality_invest'))
import s140lib as B                                         # noqa: E402
from s140lib import s19lib, s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib, COSTS, XL   # noqa: E402,F401
import s143lib as Q                                         # noqa: E402
SCR = B.SCR.parent / 's150'
TMP = SCR / 'cache'
TMP.mkdir(parents=True, exist_ok=True)
for _mod, _attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                    (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
    setattr(_mod, _attr, TMP)                               # 快取目錄改到本題（s140lib、s143lib 的程式碼不動）

CAPS, SHIFTS, SEGMENTS, SEGV, TARGET = B.CAPS, B.SHIFTS, B.SEGMENTS, B.SEGV, B.TARGET
load, signal_rows, fresh_from, seg_dd, top5_share = B.load, B.signal_rows, B.fresh_from, B.seg_dd, B.top5_share
FIRST_MONTH = B.FIRST_MONTH
NPICK, NEXIT, TOPN_BIG, MC_FFILL, SUS_MULT = 10, 30, 300, 10, 2.0

# ---------------------------------------------------------------- 格子（PREREG 登記；之後不得改）
SIGNALS = ('FCFY', 'FCFY2', 'CFOY')
POOLS = ('M', 'M300')
GATES = ('RAW', 'SUS')
CELLS = tuple(f'{s}|{p}|{g}' for s in SIGNALS for p in POOLS for g in GATES)
MAIN_CANDIDATE = 'FCFY|M|RAW'
DESC_SIGNALS = ('CAPXY', 'EY')                              # 只在機制分組用，不開格


class FCF(Q.FUND):
    """S143 的 FUND（財報可得時點 pick／take／meta）＋本題的現金流矩陣與市值面板。"""
    def __init__(self, P):
        super().__init__(P)
        codes = [str(c) for c in P.COLS]; cset = set(codes); ks = self.ks
        x = XL.load('fs_xbrl', columns=['period', 'code', 'industry_template', 'operating_cash_flow_ytd', 'capex_ytd', 'net_income_ytd', 'operating_income_ytd'])
        x = x[x['code'].isin(cset)].copy(); assert not x.duplicated(['code', 'period']).any()
        x['kq'] = Q.kq_of(x['period'])
        piv = lambda c: x.pivot(index='code', columns='kq', values=c).reindex(index=codes, columns=ks).to_numpy(float)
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
        cfo_y = piv('operating_cash_flow_ytd'); cap_raw = piv('capex_ytd')
        self.capex_blank = np.isfinite(cfo_y) & ~np.isfinite(cap_raw)          # 有現金流量表但資本支出空白 → 當 0
        self.capex_pos = np.isfinite(cap_raw) & (cap_raw > 0)
        cap_y = np.where(np.isfinite(cap_raw), np.abs(cap_raw), np.where(np.isfinite(cfo_y), 0.0, np.nan))
        tpl = x.pivot(index='code', columns='kq', values='industry_template').reindex(index=codes, columns=ks).to_numpy(object)
        ci = (tpl == 'ci'); self.ci = ci
        cfo_t, cap_t = ttm(cfo_y), ttm(cap_y)
        fcf_t = cfo_t - cap_t
        fcf2 = (fcf_t + lag4(fcf_t)) / 2.0
        ni_t, oi_t = ttm(piv('net_income_ytd')), ttm(piv('operating_income_ytd'))
        msk = lambda m: np.where(ci & np.isfinite(m), m, np.nan)
        self.X = dict(FCF=msk(fcf_t), FCF2=msk(fcf2), CFO=msk(cfo_t), CAPX=msk(cap_t), NI=msk(ni_t), OI=msk(oi_t))
        del x
        # ---- 市值面板（發行股數 × 未還原收盤；往前補最多 MC_FFILL 個交易日）
        idx = pd.DatetimeIndex(P.IDX); a, b = str(idx[0].date()), str(idx[-1].date())
        dmap = {str(d.date()): i for i, d in enumerate(idx)}; cmap = {c: j for j, c in enumerate(codes)}
        MC = np.full((len(idx), len(codes)), np.nan, np.float64)
        SH = np.full((len(idx), len(codes)), np.nan, np.float64)
        for y in range(idx[0].year, idx[-1].year + 1):
            d = XL.load('daily', max(a, f'{y}-01-01'), min(b, f'{y}-12-31'), columns=['date', 'code', 'market', 'shares', 'close'])
            d = d[d['market'].isin(['twse', 'tpex']) & d['code'].isin(cmap)].drop_duplicates(['date', 'code'], keep='last')
            ti = d['date'].astype(str).map(dmap); ok = ti.notna().to_numpy()
            t = ti.to_numpy()[ok].astype(int); j = d['code'].map(cmap).to_numpy()[ok]
            sh = d['shares'].to_numpy()[ok].astype(float); cl = d['close'].to_numpy()[ok].astype(float)
            good = (sh > 0) & (cl > 0)
            MC[t[good], j[good]] = sh[good] * cl[good]
            SH[t[good], j[good]] = sh[good]
            del d
        self.MC = pd.DataFrame(MC).ffill(limit=MC_FFILL).to_numpy()
        self.SH = pd.DataFrame(SH).ffill(limit=MC_FFILL).to_numpy()
        del MC, SH
        gc.collect()
        self._gc = {}

    def feats(self, k, timing='F'):
        key = (int(k), timing)
        if key in self._gc:
            return self._gc[key]
        ix = self.pick(self.P.IDX[k], 'x', timing)
        v = {c: self.take(M, ix) for c, M in self.X.items()}
        mc = self.MC[k]
        with np.errstate(invalid='ignore', divide='ignore'):
            F = dict(FCFY=v['FCF'] / mc, FCFY2=v['FCF2'] / mc, CFOY=v['CFO'] / mc, CAPXY=-v['CAPX'] / mc, EY=v['NI'] / mc)
        for c in F:
            F[c] = np.where(np.isfinite(F[c]), F[c], np.nan)
        with np.errstate(invalid='ignore'):
            F['SUS'] = (v['OI'] > 0) & (v['NI'] > 0) & (v['FCF'] <= SUS_MULT * v['NI'])
        F['MC'] = mc; F['_ix'] = ix
        self._gc[key] = F
        return F


def pools(P, UA, F, k, sgn, gate='RAW'):
    """訊號列 k：M＝UA[k] 且該訊號有值（SUS 再加門檻）；M300＝M ∩ UA[k] 內 60 日均成交值前 300 名。"""
    base = UA[k] & np.isfinite(F[sgn])
    if gate == 'SUS':
        base = base & F['SUS']
    v = np.where(UA[k], np.nan_to_num(P.V60s[k].astype(np.float64), nan=-1.0), -np.inf)
    top = np.zeros(P.N, bool); top[np.argsort(-v, kind='stable')[:TOPN_BIG]] = True
    return dict(M=base, M300=base & top)


def order_cell(P, UA, F, k, cell):
    """回傳依訊號排序（高→低）的股池索引與分數。同分依 60 日均成交值大者優先。"""
    sgn, pool, gate = cell.split('|')
    ok = pools(P, UA, F, k, sgn, gate)[pool]
    sc = F[sgn]
    idx = np.flatnonzero(ok)
    v60 = np.nan_to_num(P.V60s[k][idx].astype(np.float64), nan=0.0)
    o = idx[np.lexsort((-v60, -sc[idx]))]
    return o, sc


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
        info.append(dict(month=str(m), k=int(k), sig_date=str(P.IDX[k].date()), n_pool=int(len(o)), n_tgt=int(len(tgt)),
                         targets=[str(P.COLS[j]) for j in tgt], scores=[float(sc[j]) for j in tgt]))
    sigrows = np.zeros(P.T, bool)
    if info:
        sigrows[[x['k'] for x in info]] = True
    return dict(sig=sig, rank=rank, X=X, SD=None, max_hold=None, info=info, sigrows=sigrows)


def sim(P, S, U, cap=1e6, cost='strict', block=None, fresh=False):
    S1 = fresh_from(S) if fresh else S
    return s10lib.simulate_s10(P, S1, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS[cost], capital=cap, block=block)
