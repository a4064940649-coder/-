#!/usr/bin/env python3
"""C4-B T1 引擎：把訊號紀錄轉成持倉目標，經所鎖 benchlib_v14.simulate 產生 nav，並依 7.1 切出 r。

依據：agents/c4b/PREREG_v1.2.txt（定版 sha256 34ecae74…e18f）4.2、7.1、R-08～R-13、13.3。
**本次只用合成資料開發與測試。**對真實價格／報酬執行須等 MON-C4B-B 稽核（PREREG 4.2 末段、13.3）：
  run_t1() 對非合成資料（沒有 SYNTHETIC＝True 的 D）一律拒跑，除非傳入 MON-C4B-B 核准檔，且檔內記載的本檔與 c4b_signal.py 的 sha256
  與現檔相符。本檔不讀任何價格檔、不建立 benchlib.Data；D 由呼叫端提供。

引擎（4.2，參數寫死）：
  nav＝benchlib_v14.simulate(D.IDX, D.C, D.TRADED, D.rf, targets, lag＝1, t0＝D.t0, capital＝1e7, cost_mult＝1.0)['nav']
  targets＝{pos(x)−1: w(x)}；R-06 事件月不放鍵；任一「未完成」→ 拒跑（12.3 不得繞過）。
  停牌順延（R-12）由 simulate 的 TRADED 處理，鍵不改。
"""
import os, sys, hashlib
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'benchmark'))
import c4b_signal as S          # noqa: E402

LOCKED = {      # PREREG 1.1（引擎與 series_sha256 所用檔）
    'benchmark/benchlib_v14.py': '9a2ff4711210e306e74be022955cdf2d34504023cddbb43fefa2718f7cdaf900',
    'benchmark/benchlib.py': '063fab08d449c3b2c93905f7997e8a32e6512e9248cb2074f0e1cb42b2ed71e9',
}


class RefuseRun(RuntimeError):
    pass


def verify_locks():
    for rel, sha in LOCKED.items():
        got = S.sha256_file(os.path.join(ROOT, rel))
        if got != sha:
            raise RefuseRun('%s sha256 %s ≠ 所鎖 %s（PREREG 1.1(d)：不符即停止）' % (rel, got, sha))


verify_locks()
import benchlib_v14 as B14      # noqa: E402  （所鎖引擎）
import benchlib as B15          # noqa: E402  （series_sha256，7.1）

SEG = {   # 第六節
    'F': dict(base='2026-12-31', strategy_start='2027-01-04', first_exec_month=S.F_FIRST_EXEC_MONTH),
    'H': dict(base='2004-06-30', strategy_start=None, first_exec_month=S.H_FIRST_EXEC_MONTH, oos_end='2007-11-30'),
}
CAPITAL, LAG = 1e7, 1
COST_MULTS = (1.0, 2.0)          # 1.0＝判定；2.0＝R-10「另報成本×2，只報告不判定」


def code_sha():
    return {os.path.basename(p): S.sha256_file(p) for p in (os.path.abspath(__file__), os.path.abspath(S.__file__))}


def _authorize(D, approval):
    if getattr(D, 'SYNTHETIC', False) is True:
        return
    if not approval or not os.path.exists(approval):
        raise RefuseRun('非合成資料：須 MON-C4B-B 稽核核准後才可執行（PREREG 4.2、13.3）；未提供核准檔，拒跑')
    with open(approval, encoding='utf-8') as fh:
        txt = fh.read()
    for name, sha in code_sha().items():
        if sha not in txt:
            raise RefuseRun('MON-C4B-B 核准檔未記載現行 %s sha256 %s，拒跑' % (name, sha))


def exec_dates_from_index(IDX, first_month, last_month):
    """R-08：以市場日曆（D.IDX）取各月第 2 個市場交易日。"""
    cal = [d.strftime('%Y-%m-%d') for d in pd.DatetimeIndex(IDX)]
    return [S.exec_date(cal, ym) for ym in S.ym_range(first_month, last_month)]


def build_targets(IDX, t0, recs):
    """訊號紀錄 → simulate targets＝{pos(x)−1: w(x)}。"""
    IDX = pd.DatetimeIndex(IDX)
    cal = [d.strftime('%Y-%m-%d') for d in IDX]
    targets, seen = {}, set()
    for r in recs:
        x = r['x']
        if x in seen:
            raise RefuseRun('執行日 %s 重複' % x)
        seen.add(x)
        if x not in cal:
            raise RefuseRun('未完成（序列不一致）：執行日 %s 不在 D.IDX' % x)
        if S.exec_date(cal, x[:7]) != x:
            raise RefuseRun('未完成（序列不一致）：%s 不是該月第 2 個市場交易日（R-08）' % x)
        st = r['status']
        if st == S.ST_R06:
            continue                                   # 4.2：R-06 事件月不放鍵
        if st != S.ST_DONE:
            raise RefuseRun('%s 訊號狀態「%s」：未完成不得產生序列（12.3）' % (x, st))
        w = float(r['target_weight'])
        if w not in (0.0, 1.0) or S.WEIGHT[r['target_state']] != w:
            raise RefuseRun('%s 目標權重 %r 不合 R-04' % (x, w))
        pos = cal.index(x)
        if pos - 1 < t0:
            raise RefuseRun('%s 的鍵 pos(x)−1＝%d 早於基期 t0＝%d（R-09）' % (x, pos - 1, t0))
        targets[pos - 1] = w
    return targets


def run_t1(D, recs, segment, cost_mult=1.0, approval=None):
    """回 benchlib_v14.simulate 的 DataFrame（nav、x、cost…）。D 須有 IDX、C、TRADED、rf、t0。"""
    verify_locks()
    _authorize(D, approval)
    if segment not in SEG:
        raise RefuseRun('segment 須為 F 或 H')
    if cost_mult not in COST_MULTS:
        raise RefuseRun('cost_mult 只限 1.0（判定）或 2.0（只報告）')
    IDX = pd.DatetimeIndex(D.IDX)
    if IDX[D.t0] != pd.Timestamp(SEG[segment]['base']):
        raise RefuseRun('未完成（序列不一致）：基期 %s ≠ PREREG %s' % (IDX[D.t0].date(), SEG[segment]['base']))
    months = sorted(r['x'][:7] for r in recs)
    if not months or months[0] != SEG[segment]['first_exec_month']:
        raise RefuseRun('未完成（序列不一致）：首個執行月須為 %s' % SEG[segment]['first_exec_month'])
    if months != S.ym_range(months[0], months[-1]):
        raise RefuseRun('未完成（輸入不符）：訊號紀錄缺月（12.3）')
    targets = build_targets(IDX, D.t0, recs)
    sim = B14.simulate(IDX, np.asarray(D.C, float), np.asarray(D.TRADED, bool), np.asarray(D.rf, float), targets,
                       lag=LAG, t0=D.t0, capital=CAPITAL, cost_mult=cost_mult)
    sim.attrs['exec_dates'] = sorted(r['x'] for r in recs)
    return sim


def export_series(sim, D, eval_date, segment):
    """7.1：r＝nav.loc[IDX[t0]:IDX[tE]].pct_change() 去首列；strategy_start＝IDX[t0+1]。回 dict。"""
    IDX = pd.DatetimeIndex(D.IDX)
    if segment == 'H':
        if pd.Timestamp(eval_date) != pd.Timestamp(SEG['H']['oos_end']) or pd.Timestamp(eval_date) not in IDX:
            raise RefuseRun('未完成（序列不一致）：H 段 oos_end 須為 2007-11-30 且為 D.IDX 成員')
    tE = int(np.searchsorted(IDX.values, np.datetime64(pd.Timestamp(eval_date)), side='right')) - 1
    if tE <= D.t0 + 1:
        raise RefuseRun('評估日早於 strategy_start')
    cal = [d.strftime('%Y-%m-%d') for d in IDX]
    oe = IDX[tE].strftime('%Y-%m-%d')
    need = [x for x in (S.exec_date(cal, ym) if sum(1 for d in cal if d[:7] == ym) >= 2 else None
                        for ym in S.ym_range(SEG[segment]['first_exec_month'], oe[:7])) if x and x <= oe]
    have = sim.attrs.get('exec_dates')
    if have is None or [x for x in need if x not in have]:
        raise RefuseRun('未完成（輸入不符）：窗內執行日缺訊號紀錄 %s（12.3）' % [x for x in need if x not in (have or [])])
    nav = sim['nav']
    r = nav.loc[IDX[D.t0]:IDX[tE]].pct_change().iloc[1:]
    ss = IDX[D.t0 + 1]
    exp = SEG[segment]['strategy_start']
    if exp and ss != pd.Timestamp(exp):
        raise RefuseRun('未完成（序列不一致）：strategy_start %s ≠ %s' % (ss.date(), exp))
    if r.isna().any() or len(r) != tE - D.t0 or r.index[0] != ss:
        raise RefuseRun('未完成（序列不一致）：r 有缺值或長度／首日不符')
    return dict(r=r, segment=segment, eval_date=str(eval_date), oos_end=IDX[tE], strategy_start=ss, n=len(r),
                series_sha256=B15.series_sha256(r), code_sha256=code_sha())
