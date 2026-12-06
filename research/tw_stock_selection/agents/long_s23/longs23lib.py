#!/usr/bin/env python3
"""LONG-S23 共用程式：S23「市場轉弱時把衛星新買改放 0050（或清出衛星）」規則不改，搬到 2008～2026 長期引擎（longtool）重跑。
一律 python3 -I -B。不寫檔（寫檔由 run_long_s23.py 負責）、不連網、不改任何既有檔。

規則（照 agents/s23_market_regime/s23lib.py 與 PREREG.json，參數、門檻一字不改）：
  每個訊號列 k（訊號日收盤後）算環境變數（只用 ≤ k 的資料）：
    BRD  ＝股池 U[k] 且 SURGE 有值的股票中 SURGE ≥ 2 的比例；BRD3＝本列與同一位移前 2 個訊號列 BRD 的平均（rolling(3, min_periods=1)）。
    LMA  ＝股池 U[k]、SURGE 有值、還原收盤 > 60 日均線（P.F_MA60[k]）且 SURGE ≥ 2 的家數。
    MA200＝0050 含息收盤 E50[k] < E50[k−199..k] 平均（200 個有效值才算；否則不算弱）。
  SURGE 分數：與長期引擎訊號同一個分數（RT['S'] 該營收月份，經 cslib.ins15_mask_row 套 15 日期限遮罩＝ctx.score）。
    原 S23 用未遮罩分數（當時引擎未開 INS15_MASK）；長期引擎已開遮罩，未遮罩會看到訊號日還沒公布的營收（前視），所以主口徑用遮罩版，
    未遮罩版只當敏感度（PREREG 第四節）。
  七條規則（門檻＝原 S23 訓練期分位數，寫死）：BRD_STOP_Q20（凍結）、BRD_STOP_Q33、LMA_STOP_Q20、LMA_STOP_Q33、MA_HALF、MA_STOP、MA_EXIT。
  動作：stop＝當月名單清空（不新買，錢由引擎掃進 0050；既有持股照 E0）；half＝只買名單依 SURGE 排序前 ceil(n/2) 檔；
        exit＝名單清空且續抱集合清空（＝所有衛星持股在訊號日標記賣出，次日開盤賣，錢進 0050）。
掛勾：只用 longtool 的 selector（訊號列 k 呼叫，回傳名單／續抱集合）；沒有 entry／exit／size／account 掛勾。
      make_selector() 每次 run 產生新的函式（工廠；本身無狀態，只讀事先算好的觸發集合），並在每次呼叫時核對 ctx.score 與事先計算用的分數相同。
"""
import math
import numpy as np, pandas as pd

SURGE_HI = 2.0
MA_N = 200
RULES = [
    dict(id='BRD_STOP_Q20', var='BRD3', thr=0.04310124711113451, action='stop'),   # 凍結格（原 FROZEN.json）
    dict(id='BRD_STOP_Q33', var='BRD3', thr=0.05354530121090945, action='stop'),
    dict(id='LMA_STOP_Q20', var='LMA', thr=11.0, action='stop'),
    dict(id='LMA_STOP_Q33', var='LMA', thr=14.0, action='stop'),
    dict(id='MA_HALF', var='MA200', thr=None, action='half'),
    dict(id='MA_STOP', var='MA200', thr=None, action='stop'),
    dict(id='MA_EXIT', var='MA200', thr=None, action='exit'),
]
RULE = {r['id']: r for r in RULES}
FROZEN_ID = 'BRD_STOP_Q20'


def features(P, U, RT, shift, s10lib, cslib, masked=True):
    """與 longtool._signal／s10lib.make_signal_s10 同一組訊號列（同位移）。回傳 DataFrame：month k sig_date BRD BRD3 LMA MA200 n_fin n_tgt。
    每列只用 ≤ k 的資料：S.loc[m]（營收月份 m，av[m] ≤ k）、U[k]、F_MA60[k]、E50[k−199..k]。"""
    S = RT['S']
    E = np.asarray(P.E50, float)
    sg = s10lib.make_signal_s10(P, U, RT, shift=shift)
    rows = []
    for x in sg['info']:
        m = pd.Period(x['month'], 'M'); k = int(x['k'])
        s = S.loc[m].to_numpy()
        if masked:
            s = cslib.ins15_mask_row(P, m, k, s)
        fin = U[k] & np.isfinite(s)
        hi = fin & (np.nan_to_num(s, nan=-np.inf) >= SURGE_HI)
        brd = float(hi.sum() / max(fin.sum(), 1))
        lma = int((hi & P.F_MA60[k]).sum())
        w = E[max(0, k - MA_N + 1):k + 1]
        ma = float(np.nanmean(w)) if np.isfinite(w).sum() >= MA_N else float('nan')
        weak = bool(np.isfinite(ma) and E[k] < ma)
        rows.append(dict(month=x['month'], k=k, sig_date=x['sig_date'], BRD=brd, LMA=lma, e50=float(E[k]), ma200=ma, MA200=weak,
                         n_fin=int(fin.sum()), n_tgt=int(x['n_tgt'])))
    df = pd.DataFrame(rows)
    df['BRD3'] = df['BRD'].rolling(3, min_periods=1).mean()
    return df


def triggered(F, rule):
    if rule['var'] == 'MA200':
        return F['MA200'].astype(bool).to_numpy()
    return (F[rule['var']] < rule['thr']).to_numpy()


def trig_rows(F, rule):
    """觸發的訊號列號集合（int）。"""
    return set(int(k) for k, g in zip(F['k'], triggered(F, rule)) if g)


def make_selector(trig_by_shift, action, brd_by_shift=None, ban=None, check=None):
    """工廠：每次 run 呼叫一次，回傳新的 selector。
    trig_by_shift：{位移: 觸發訊號列集合}；action：'stop'｜'half'｜'exit'｜None（不套規則，只做 ban）。
    brd_by_shift：{位移: {k: BRD}}，有給就在每個訊號列用 ctx.score／ctx.eligible 重算 BRD 核對（防止事先算的分數和引擎不同）。
    ban：{欄號: [(a, b), ...]}（V3 禁買：執行日 t＝k＋1 落在 [a, b] 的那檔從名單拿掉；等同 s10lib simulate_s10 的 block）。
    check：dict，記錄核對次數與最大差（呼叫者讀）。"""
    chk = check if check is not None else {}
    chk.setdefault('n_calls', 0); chk.setdefault('n_trig', 0); chk.setdefault('brd_maxabs', 0.0); chk.setdefault('n_banned', 0)

    def sel(c):
        chk['n_calls'] += 1
        if brd_by_shift is not None:
            s = c.score; fin = c.eligible
            hi = fin & (np.nan_to_num(s, nan=-np.inf) >= SURGE_HI)
            b = float(hi.sum() / max(fin.sum(), 1))
            chk['brd_maxabs'] = max(chk['brd_maxabs'], abs(b - brd_by_shift[c.shift][c.k]))
        tg = list(c.default_targets)
        if ban:
            t = c.t_exec
            keep = []
            for j in tg:
                if any(a <= t <= b for a, b in ban.get(int(j), ())):
                    chk['n_banned'] += 1
                else:
                    keep.append(j)
            changed = len(keep) != len(tg)
            tg = keep
        else:
            changed = False
        trig = action is not None and c.k in trig_by_shift[c.shift]
        if trig:
            chk['n_trig'] += 1
            if action == 'stop':
                return []
            if action == 'exit':
                return dict(targets=[], keep=[])
            if action == 'half':
                sc = np.asarray(c.score, float)
                o = sorted(tg, key=lambda j: -sc[j])                 # 依 SURGE 由高到低（= 原 apply_regime 依 rank 排序；stable）
                return o[:int(math.ceil(len(o) / 2))]
            raise ValueError(action)
        if changed:
            sc = np.asarray(c.score, float)
            return sorted(tg, key=lambda j: -sc[j])
        return None
    return sel
