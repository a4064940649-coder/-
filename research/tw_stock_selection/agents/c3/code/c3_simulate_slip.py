#!/usr/bin/env python3
"""C3 壓力版複製版（PREREG 4.3、3.2；Stage 0(c)）。一律 python3 -I -B 執行。
simulate_slip＝benchmark/benchlib_v14.py（sha256 9a2ff471…，所鎖版本）第 191～221 行 simulate() 的逐字複製，只改兩處：
  (1) 函式名 simulate → simulate_slip，並加參數 slip（預設＝benchlib_v14.ETF_SLIP＝0.001）；
  (2) etf_trade_cost(...) 呼叫加 slip=slip。
其餘位元不變（本檔由程式自 benchlib_v14.py 原文轉出）；本檔由 c3_rules 以絕對路徑載入（G-P2）；slip＝0.001 時須與 benchlib_v14.simulate 逐位相同（test_c3.py T09）。
壓力版「滑價每邊＋0.2%」＝slip 0.001＋0.002＝0.003（CR 4.3）；「成本×2」直接用 benchlib_v14.simulate 的 cost_mult＝2.0（不用本檔）。
本檔不讀任何資料檔。
"""
import importlib.util
from pathlib import Path
import numpy as np, pandas as pd

_BENCH = Path(__file__).resolve().parents[3] / 'benchmark'
_B14_SHA = '9a2ff4711210e306e74be022955cdf2d34504023cddbb43fefa2718f7cdaf900'   # PREREG 1.2 所鎖 benchlib_v14.py


def _load_verified(name, path, sha):
    """以絕對路徑讀檔位元組 → 核 sha → 由同一位元組 exec（不經 sys.path，G-P2；不先執行後核對，G-C1）。"""
    import hashlib
    src = Path(path).read_bytes()
    if hashlib.sha256(src).hexdigest() != sha:
        raise ImportError(f'{path} sha256 與所鎖值不符')
    spec = importlib.util.spec_from_file_location(name, str(path))
    m = importlib.util.module_from_spec(spec)
    exec(compile(src, str(path), 'exec'), m.__dict__)
    return m


_B14 = _load_verified('c3_benchlib_v14_for_slip', _BENCH / 'benchlib_v14.py', _B14_SHA)
START, LAG, CAPITAL, COST_MULT, ETF_SLIP = _B14.START, _B14.LAG, _B14.CAPITAL, _B14.COST_MULT, _B14.ETF_SLIP
etf_trade_cost = _B14.etf_trade_cost
STRESS_SLIP = 0.003            # 0.1%＋0.2%（CR 4.3）


def simulate_slip(IDX, C, TRADED, rf, targets, lag=LAG, t0=None, capital=CAPITAL, cost_mult=COST_MULT, slip=ETF_SLIP):
    """0050＋現金帳戶。targets＝{判斷日位置: 目標曝險}（NaN＝不調整）。判斷日 d 收盤決定，於 d+lag 日收盤成交；該日 0050 停牌則順延到下一個成交日。
    每日先以前一日收盤部位計報酬（0050 含息報酬、現金 rf），再於成交日收盤以收盤價調整到目標，成本自淨值扣除。
    回傳 DataFrame(index=IDX[t0:])：nav、ret、x（收盤後 0050 占淨值比）、cost（當日成本元）、traded_value。"""
    t0 = int(np.searchsorted(IDX.values, np.datetime64(START), 'left')) if t0 is None else t0
    T = len(IDX)
    exec_at = {}
    for d, w in targets.items():
        if d < t0 or not np.isfinite(w):
            continue
        e = d + lag
        while e < T and not TRADED[e]:
            e += 1
        if e < T:
            exec_at[e] = w                     # 同一成交日若有兩個判斷（不會發生於月調整），以後者為準
    re = np.r_[0.0, C[1:] / C[:-1] - 1]
    nav = np.empty(T - t0); x_arr = np.empty(T - t0); cost = np.zeros(T - t0); tv = np.zeros(T - t0)
    NAV, x = float(capital), 0.0
    for k, t in enumerate(range(t0, T)):
        if t > t0:
            E = NAV * x * (1 + re[t]); K = NAV * (1 - x) * (1 + rf[t])
            NAV = E + K; x = E / NAV if NAV > 0 else 0.0
        if t in exec_at:
            w = exec_at[t]; V = abs(w - x) * NAV
            c = etf_trade_cost(V, 1 if w > x else -1, mult=cost_mult, slip=slip)
            NAV -= c; x = w; cost[k] = c; tv[k] = V
        nav[k] = NAV; x_arr[k] = x
    df = pd.DataFrame({'nav': nav, 'x': x_arr, 'cost': cost, 'traded_value': tv}, index=IDX[t0:])
    df['ret'] = df['nav'].pct_change().fillna(0.0)
    return df

