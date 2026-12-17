#!/usr/bin/env python3
"""O-CAP-2 引擎：s37lib.simulate_x 的逐行複製＋明列補丁（衝擊掛鉤、FIX 比例）。
作法：讀 s37lib.py 原始碼，取出 simulate_x 全文，逐條字串替換（每條斷言恰好出現指定次數），在 s37lib 的命名空間內編譯成 simulate_c。
補丁後的全文存 simulate_c_patched.py.txt 供稽核。imp_fn=None、fix_cap=None 時與 simulate_x 逐日相同（run.py 驗收）。
新增參數：
  imp_fn(t, j, Q, side) → 單邊衝擊率（Q＝FIX 口徑成交金額）；fix_cap＝K（帳戶名目固定 K：每筆委託乘 s_t＝K÷當時權益後再算衝擊與 5% 上限）；
  add_mode＝False：每邊滑價＝半跳動點＋max(xslip, 0.1%＋imp)；True：半跳動點＋xslip＋imp。買價不超過漲停、賣價不低於跌停（但不低於原本的基本滑價）。
買進的 Q 用「下單預算」估（min(目標, 可用現金, 5% 上限)），略高於實際成交金額（保守）。"""
import sys, inspect
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent
sys.path.insert(0, str(AG / 's37_execution'))
import s37lib as L                                             # noqa: E402

def _patch():
    src = inspect.getsource(L.simulate_x)
    def rep(a, b, n=1):
        nonlocal src
        assert src.count(a) == n, (a, src.count(a))
        src = src.replace(a, b)
    rep("def simulate_x(", "def simulate_c(")
    rep("fill='open', trail=None, trail_daily=True, requal=None):", "fill='open', trail=None, trail_daily=True, requal=None, imp_fn=None, fix_cap=None, add_mode=False):")
    rep("    def rebalance(t):\n", """    def _scale(t):
        return (fix_cap / max(eq_now(t), 1.0)) if fix_cap else 1.0

    def _sl(t, j, o, val, side):
        base = 0.5 * cm * float(tick(o)) / o + xs
        if imp_fn is None:
            return base
        imp = imp_fn(t, j, val * _scale(t), side)
        s = base + imp if add_mode else base - xs + max(xs, 0.001 + imp)
        lim = (P.LIMUP[t, j] / o - 1.0) if side > 0 else (1.0 - P.LIMDN[t, j] / o)
        if np.isfinite(lim):
            s = max(base, min(s, lim))
        return s

    def rebalance(t):
""")
    rep("                    sl = 0.5 * cm * float(tick(o)) / o + xs\n                    if ox > 0 and t >= odd_t:",
        "                    sl = _sl(t, k, o, vo * frac, -1)\n                    if ox > 0 and t >= odd_t:")
    rep("            sl = 0.5 * cm * float(tick(o)) / o + xs\n            px = o * (1 + sl)",
        "            sl = _sl(t, j, o, min(min(target, max(cash_s, 0.0) + e50_liq), (cap_pct * AMT[t, j] / _scale(t)) if (cap_pct and np.isfinite(AMT[t, j])) else np.inf), 1)\n            px = o * (1 + sl)")
    rep("            sl = 0.5 * cm * float(tick(o)) / o + xs\n            if ox > 0 and sh > 0 and t >= odd_t:",
        "            sl = _sl(t, j, o, vopen * frac, -1)\n            if ox > 0 and sh > 0 and t >= odd_t:")
    rep("mx = int(cap_pct * AMT[t, k] / o)", "mx = int(cap_pct * AMT[t, k] / (o * _scale(t)))")
    rep("mx = int(cap_pct * AMT[t, j] / o)", "mx = int(cap_pct * AMT[t, j] / (o * _scale(t)))")
    rep("and vopen > cap_pct * AMT[t, j]:\n                frac = cap_pct * AMT[t, j] / vopen;",
        "and vopen * _scale(t) > cap_pct * AMT[t, j]:\n                frac = cap_pct * AMT[t, j] / (vopen * _scale(t));")
    (HERE / 'simulate_c_patched.py.txt').write_text(src, encoding='utf-8')
    ns = L.__dict__
    exec(compile(src, 'simulate_c_patched', 'exec'), ns)
    return ns['simulate_c']

simulate_c = _patch()

# ---------------- 衝擊模型 ----------------
class Impact:
    """SPEC 第四節。特徵一律用前一日：σ＝60 日日報酬標準差（≥40 筆）、V60＝60 日平均成交金額（≥40 筆；不足時退到 20 日≥5 筆）。
    HIGH 的 OA_hat＝o5 開盤量模型（model_spec.json；pick＝drop＝0；跳空＝當日開盤÷參考價−1）× V60。
    特徵缺值：σ 用當日全體中位數；V60 仍缺 → 衝擊記 1%（保守），並計數。"""
    def __init__(self, P, o5spec, kappa_H):
        R = pd.DataFrame(P.R); A = pd.DataFrame(np.where(np.isfinite(P.AMT) & (P.AMT > 0), P.AMT, np.nan))
        sig = R.rolling(60, min_periods=40).std().shift(1).to_numpy()
        v60 = A.rolling(60, min_periods=40).mean().shift(1); v20 = A.rolling(20, min_periods=5).mean().shift(1)
        v60 = v60.where(v60.notna(), v20).to_numpy()
        med = np.nanmedian(np.where(sig > 0, sig, np.nan), axis=1)
        self.sig = np.where(np.isfinite(sig) & (sig > 0), sig, med[:, None]); self.v60 = v60
        C1 = pd.DataFrame(P.C).shift(1).to_numpy()
        base = np.isfinite(v60) & (v60 >= 1e7) & np.isfinite(C1) & (C1 >= 10)
        vv = np.where(base, v60, np.nan)
        self.vrank = pd.DataFrame(vv).rank(axis=1, ascending=False, method='first').to_numpy()
        self.P = P; self.oa = o5spec['oa']; self.kH = kappa_H
        self.mode = 'ZERO'; self.mult = 1.0; self.log = []; self.n_missing = 0
    def oa_hat(self, t, j):
        P = self.P; o = P.O[t, j]; ref = P.REF[t, j]
        gap = (o / ref - 1.0) if np.isfinite(o) and np.isfinite(ref) and ref > 0 else 0.0
        rk = self.vrank[t, j]; rk = rk if np.isfinite(rk) else 300.0
        xv = dict(const=1.0, lnrank=np.log(max(rk, 1.0)), lnprice=np.log(ref if np.isfinite(ref) and ref > 0 else o), lnsig=np.log(max(self.sig[t, j], 1e-4)), absgap=abs(gap), pick=0.0, drop=0.0)
        return self.oa['kappa'] * float(np.exp(sum(c * xv[v] for c, v in zip(self.oa['coef'], self.oa['vars'])))) * self.v60[t, j]
    def __call__(self, t, j, Q, side):
        if self.mode == 'ZERO' or Q <= 0:
            return 0.0
        s = self.sig[t, j]; v = self.v60[t, j]
        if not (np.isfinite(v) and v > 0 and np.isfinite(s)):
            self.n_missing += 1; imp = 0.01; pv = po = np.nan
        else:
            pv = Q / v; oa = self.oa_hat(t, j); po = Q / oa
            if self.mode == 'LOW': imp = 0.36 * s * np.sqrt(pv)
            elif self.mode == 'MID': imp = 0.483897 * s * pv ** 0.48
            elif self.mode == 'HIGH': imp = self.mult * self.kH * s * np.sqrt(po)
            else: raise ValueError(self.mode)
        self.log.append((t, j, side, Q, pv, po, imp))
        return float(imp)
