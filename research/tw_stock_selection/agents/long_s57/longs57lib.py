#!/usr/bin/env python3
"""LONG-S57 規則庫：原 S57「月中出場檢查家族」規則一字不改，搬到 LONG-TOOL（longtool.py，2008～2026 V_BRIDGE 連續帳戶）的 exit 掛勾。
一律 python3 -I -B。只讀 import longtool／longlib；不寫任何檔（寫檔由 run_long_s57.py／verify_orig.py 決定）。

原規則（agents/s57_intramonth_exit/SPEC.json，逐字對照）
  觸發：MA  ＝還原收盤 G ≤ 60 日簡單均線 rmean(G,60)（pandas rolling 60、min_periods 60），且 G 與均線都有值（停牌／無值不觸發）。
        MA2 ＝MA 在檢查日 t 與前一交易日 t−1 都成立（第 0 列設 False）。
        SL15＝收盤（含息還原）低於買進價 15%：p['g'] < 0.85（p['g']＝引擎持有期含息報酬指數，1＝買進開盤價）。
  檢查日：每週＝每個 ISO 年-週在面板中的最後一個交易日（面板最後一天也算）；每日＝每個交易日。都排除訊號列（訊號列由 E0 處理）。
  格：CUR 現行（不掛勾）｜W_MA｜W_MA2｜W_SL15｜D_MA2｜D_SL15（家族 5 格，判定）｜D_MA（參考格，S10 已做，不判定、不計格數）。
  動作：第 t 天收盤符合 → 標記，t+1 開盤賣（開盤跌停或無開盤價順延、5% 成交值上限分批、嚴成本；都是引擎原樣）。
        月中不補買：賣出所得當天掃進 0050，下個換股日照常依 F1 買滿空位。E0 換股日出場完全不動（exit_replace=False，原版先判斷）。
  原因標記：均線類 'ma_daily'（同原 S57／S10），停損類 'stop'。
掛勾只用到第 t 天（含）收盤以前的資料：MA2[t, j] 只用 G[≤t]；SL15 只用 p['g']（今天收盤）；is_sig 是今天的旗標。（README 第九節規則 1）
掛勾無狀態（只讀固定矩陣），但仍以工廠函式 make_hooks(cell) 每次 run 重新產生（規則 5）。
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                           # noqa: E402
LB = T.LB

FAM = ['W_MA', 'W_MA2', 'W_SL15', 'D_MA2', 'D_SL15']          # 判定家族（5 格，計入試驗數）
REF = ['D_MA']                                                # 參考格（S10 已做；不判定、不計格數）
CELLS = ['CUR'] + FAM + REF
DEF = {'W_MA': ('WEEK', 'MA'), 'W_MA2': ('WEEK', 'MA2'), 'W_SL15': ('WEEK', 'SL'),
       'D_MA2': ('DAY', 'MA2'), 'D_SL15': ('DAY', 'SL'), 'D_MA': ('DAY', 'MA')}
MAIN = 'D_MA2'
STOP = 0.15
MA_N = 60
_M = {}


def mats():
    """觸發矩陣與檢查日（面板第一列 2007-01-02 起算均線＝2007 年價格暖機；同一程序只算一次）。"""
    if _M:
        return _M
    P, U = T.panel()
    with np.errstate(invalid='ignore'):
        ma = pd.DataFrame(P.G).rolling(MA_N, min_periods=MA_N).mean().to_numpy()
        MA1 = np.isfinite(P.G) & np.isfinite(ma) & (P.G <= ma)
    del ma
    MA2 = MA1.copy(); MA2[0] = False; MA2[1:] &= MA1[:-1]
    iso = P.IDX.isocalendar()
    wk = (iso['year'].astype(int) * 100 + iso['week'].astype(int)).to_numpy()
    WEEK = np.zeros(P.T, bool); WEEK[:-1] = wk[:-1] != wk[1:]; WEEK[-1] = True
    DAY = np.ones(P.T, bool)
    a4 = bool(all(WEEK[np.flatnonzero(wk == w)].sum() == 1 and WEEK[np.flatnonzero(wk == w)[-1]] for w in np.unique(wk)))
    assert a4, '每週檢查日不是每週恰一天、週內最後交易日'
    _M.update(MA=MA1, MA2=MA2, WEEK=WEEK, DAY=DAY, week_ok=a4,
              diff_vs_notF_MA60=int((MA1 != ~P.F_MA60).sum()),
              diff_vs_notF_MA60_from_t0=int((MA1[P.t0:] != ~P.F_MA60[P.t0:]).sum()))
    return _M


def make_hooks(cell):
    """回傳 run() 的掛勾參數 dict（CUR → {}）。每次呼叫產生新的函式（工廠）。"""
    if cell == 'CUR':
        return {}
    M = mats()
    chk = M[DEF[cell][0]]; trig = DEF[cell][1]
    if trig == 'SL':
        def ex(c, chk=chk):
            return (not c.is_sig) and bool(chk[c.t]) and (c.p['g'] < 1.0 - STOP) and 'stop'
    else:
        X = M[trig]

        def ex(c, chk=chk, X=X):
            return (not c.is_sig) and bool(chk[c.t]) and bool(X[c.t, c.j]) and 'ma_daily'
    return dict(exit=ex)


def trade_stats(res):
    """月中賣出筆數、平均持有天數等（已出場＝why ≠ open_end）。"""
    lg = res.trades
    cl = lg[lg['why'] != 'open_end']
    mid = cl['why'].isin(['ma_daily', 'stop'])
    return dict(n_trades_all=int(len(lg)), n_closed=int(len(cl)), n_mid=int(mid.sum()),
                n_mid_by_year={int(y): int(n) for y, n in cl.loc[mid, 'exit_date'].astype(str).str[:4].astype(int).value_counts().sort_index().items()} if mid.any() else {},
                avg_hold_closed=float(cl['hold_days'].mean()) if len(cl) else None,
                avg_hold_mid=float(cl.loc[mid, 'hold_days'].mean()) if mid.any() else None,
                why_counts={str(k): int(v) for k, v in lg['why'].value_counts().items()},
                n_buy=int(res.stats.get('n_buy', 0)), sell_defer_limdn=int(res.stats.get('sell_defer_limdn', 0)),
                hook_warning_counts=dict(res.hook_warning_counts), n_hook_warnings=int(len(res.hook_warnings)))


def post_sell(res, P):
    """事後描述（同原 S57）：月中被賣股票，賣出日收盤 → 下一個訊號列收盤的還原報酬，減同期 0050（未扣成本）。"""
    lg = res.trades_j
    sk = np.flatnonzero(res.daily['sig_day'].reindex(P.IDX, fill_value=False).to_numpy())
    x = lg[lg['why'].isin(['ma_daily', 'stop'])]
    ex = []
    for j, t in x[['j', 'exit_t']].itertuples(index=False):
        nk = sk[sk > t]
        if not len(nk):
            continue
        k = int(nk[0]); a, b = P.G[t, j], P.G[k, j]
        if not (np.isfinite(a) and np.isfinite(b) and a > 0):
            continue
        ex.append(b / a - P.E50[k] / P.E50[t])
    ex = np.array(ex)
    return dict(n=int(len(ex)), mean=float(ex.mean()) if len(ex) else None, median=float(np.median(ex)) if len(ex) else None,
                frac_pos=float((ex > 0).mean()) if len(ex) else None)


def seg_metrics(nav):
    """單一路徑的判定用指標（longlib.window：245 日年化、段 MDD 含段前一天、Calmar＝段年化÷|段 MDD|）。"""
    o = {}
    for k, (a, b) in dict(LB.TV, **{'2008-01～2015-06': ('2008-01', '2015-06'), '2015-07～2018-12': ('2015-07', '2018-12'),
                                   '全期': ('2008-01', LB.END_MONTH)}).items():
        w = LB.window(nav, a, b)
        o[k] = dict(CAGR=w['CAGR'], maxDD=w['maxDD'], calmar=w['calmar'])
    o['calmar_origstyle'] = o['驗證_2019-01～2026-10']['CAGR'] / abs(o['全期']['maxDD'])   # 原 S57 寫法：2019 起年化÷|全期 MDD|（描述）
    o['bears'] = {k: v['mdd'] for k, v in LB.bears(nav).items()}
    return o


def judge(cell_paths, cur_paths, seg):
    """原 S57 決策規則（20 條逐條配對）：dC＝段 Calmar 差。
    較好：dC 中位數 ≥ +0.10 且 dC>0 條數 ≥ 15；較差：中位數 ≤ −0.10 且條數 ≤ 5；其他差不多。
    明顯較好：較好且段年化差中位數 ≥ −3 個百分點。"""
    keys = list(cur_paths)
    if seg == 'origstyle':
        f = lambda d: d['calmar_origstyle']; fr = lambda d: d['驗證_2019-01～2026-10']['CAGR']; fd = lambda d: d['全期']['maxDD']
    else:
        f = lambda d: d[seg]['calmar']; fr = lambda d: d[seg]['CAGR']; fd = lambda d: d[seg]['maxDD']
    dC = np.array([f(cell_paths[k]) - f(cur_paths[k]) for k in keys])
    dR = np.array([(fr(cell_paths[k]) - fr(cur_paths[k])) * 100 for k in keys])
    dD = np.array([(fd(cell_paths[k]) - fd(cur_paths[k])) * 100 for k in keys])
    nC, mC = int((dC > 1e-12).sum()), float(np.median(dC))
    lab = '較好' if (mC >= 0.10 and nC >= 15) else ('較差' if (mC <= -0.10 and nC <= 5) else '差不多')
    mR = float(np.median(dR))
    return dict(calmar_median_diff=mC, calmar_n_pos=nC, label=lab, clear_better=bool(lab == '較好' and mR >= -3),
                cagr_median_pp=mR, cagr_n_pos=int((dR > 1e-9).sum()), maxdd_median_pp=float(np.median(dD)), maxdd_n_shallower=int((dD > 1e-9).sum()),
                n_paths=len(keys))
