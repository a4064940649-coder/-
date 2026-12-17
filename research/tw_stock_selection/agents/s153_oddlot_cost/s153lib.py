#!/usr/bin/env python3
"""S153 引擎：cap2lib.simulate_c（s37lib.simulate_x＋9 條補丁）的補丁後全文，再加本題的明列字串補丁 → simulate_o。
只多四個參數：
  odd_buy、odd_sell：零股部分每邊額外成本率（加在嚴成本之上）；odd_fix：零股股數用 FIX 口徑（n＝round(sh×s_t)，φ＝(n mod 1000)÷n）；
  olog：list，逐筆紀錄 (t, j, 買1／賣−1, 引擎股數, s_t, φ, 成交金額（引擎單位）, 零股額外成本（引擎單位）)。
odd_buy＝odd_sell＝0 時與 simulate_c 逐日相同（run.py 驗收）。不改 cap2lib、s37lib 任何檔案。補丁後全文存 simulate_o_patched.py.txt。"""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; AG = HERE.parent
sys.path.insert(0, str(AG / 'o_cap2_impact_calib'))
import cap2lib as K                                            # noqa: E402  （匯入時會重寫它自己的 simulate_c_patched.py.txt，內容相同）
L = K.L

def _patch():
    src = (AG / 'o_cap2_impact_calib' / 'simulate_c_patched.py.txt').read_text(encoding='utf-8')
    def rep(a, b, n=1):
        nonlocal src
        assert src.count(a) == n, (a, src.count(a))
        src = src.replace(a, b)
    rep("def simulate_c(", "def simulate_o(")
    rep("imp_fn=None, fix_cap=None, add_mode=False):", "imp_fn=None, fix_cap=None, add_mode=False, odd_buy=0.0, odd_sell=0.0, odd_fix=True, olog=None):")
    rep("oc = (sh % 1000) * o * ox", "oc = _oc(t, sh, o)", 2)
    rep("    def rebalance(t):\n", """    def _oddfrac(sh, sc):
        n = max(int(round(sh * (sc if odd_fix else 1.0))), 1)
        return (n % 1000) / n

    def _oc(t, sh, o):
        oc = (sh % 1000) * o * ox
        if odd_buy > 0 and sh > 0 and t >= odd_t:
            oc += odd_buy * _oddfrac(sh, _scale(t)) * sh * o
        return oc

    def rebalance(t):
""")
    rep("            cst = sh * px + f + oc\n", "            cst = sh * px + f + oc; _sf = _scale(t)\n")
    rep("            pos[j] = dict(v=sh * o, sh=sh,",
        "            if olog is not None: olog.append((t, j, 1, sh, _sf, _oddfrac(sh, _sf) if t >= odd_t else 0.0, sh * o, oc))\n            pos[j] = dict(sf=_sf, v=sh * o, sh=sh,")
    rep("                    if ox > 0 and t >= odd_t:\n                        sl += ox * (sh % 1000) / sh\n",
        "                    if ox > 0 and t >= odd_t:\n                        sl += ox * (sh % 1000) / sh\n"
        "                    if t >= odd_t and sh > 0:\n                        _of = _oddfrac(sh, p['sf']); sl += odd_sell * _of\n"
        "                        if olog is not None: olog.append((t, k, -1, sh, p['sf'], _of, vo * frac, odd_sell * _of * vo * frac))\n")
    rep("            if ox > 0 and sh > 0 and t >= odd_t:\n                sl += ox * (sh % 1000) / sh\n",
        "            if ox > 0 and sh > 0 and t >= odd_t:\n                sl += ox * (sh % 1000) / sh\n"
        "            if t >= odd_t and sh > 0:\n                _of = _oddfrac(sh, p['sf']); sl += odd_sell * _of\n"
        "                if olog is not None: olog.append((t, j, -1, sh, p['sf'], _of, vopen * frac, odd_sell * _of * vopen * frac))\n")
    (HERE / 'simulate_o_patched.py.txt').write_text(src, encoding='utf-8')
    ns = L.__dict__
    exec(compile(src, 'simulate_o_patched', 'exec'), ns)
    return ns['simulate_o']

simulate_o = _patch()
