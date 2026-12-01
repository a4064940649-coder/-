#!/usr/bin/env python3
"""S108 共用程式庫：只買整張、資金可彈性加碼（描述性；選股、進出場、換股日、A10、嚴成本全照現行，只改「下單股數」）。
引擎：正式管線（agents/official_nav/run_official.py 的 E0｜W10_70；EXRIGHT_FIX、DEADLINE_FIX、INS15_MASK、REDUCE_FIX、0050 官方含息 五個開關全開），
      載入方式照 agents/s100_staged_entry/s100lib.py（該研究已驗收與 navs_official 逐日差 0）。
simulate_s108：用 inspect 取「現行」s10lib.simulate_s10 原始碼做字串替換後 exec（原檔不動，寫法同 S62）。新參數（全部預設＝原行為，step0 驗收逐筆相同）：
    start_t  ：起跑列號（None＝P.t0＝2015-07-01）。
    odd_from ：'hist'（原行為：2020-10-26 起才可買零股）、'all'（全期可買零股，精確到 1 股＝Z0）、'never'（全期只買整張、買不起就放棄＝W1）。
    lot_mode ：None（原行為）、'round'（W2：目標金額 ÷ 開盤價四捨五入到最近整張、至少 1 張；可動用全部 0050 含底倉；1 張都付不起→放棄並記錄；
               付不起四捨五入的張數→減到付得起）、'fixed'（W3／W4：每檔固定 nlots 張，不論價格）。
    nlots    ：lot_mode='fixed' 的張數。
    inject   ：None、'keep'（W3／W4 主算法：個股只用現金＋衛星 0050（0050 超出底倉 B 的部分）付款，不夠就外部注資；每個換股日買完後把 0050 底倉補到帳戶 30%
               （不夠就注資；不賣股）；不提領，賣股所得留在帳戶掃進 0050）、
               'pure'（W3／W4 補充：同上，但每個換股日買完後把「現金＋0050」調成持股市值 × 3/7（帳戶恰為 70% 個股＋30% 0050），多的提領、少的注資）。
    track    ：True 時回傳逐日最大單檔權重、放棄清單、注資流量、時間加權報酬指數（st['twr']）。
零股額外滑價（cost['oddx']）與低消照原引擎。一律 python3 -I -B。"""
import sys, inspect, hashlib, math, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s108/cache')
TMP.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(AG / 's19_xq_threshold'))
import s19lib                                              # noqa: E402
from s19lib import s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib, COSTS   # noqa: E402,F401
for mod, attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                  (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
    setattr(mod, attr, TMP)

TARGET = dict(since2019=0.4886246519182116, full=0.3446294016617564, maxdd=-0.3160938700293674, n_closed=381, paths_median=0.4641920784536262)
OFF_CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6)                     # 正式 20 條路徑（2015-07 起跑）
SHIFTS = (0, 1, 2, 3)
MULTS = (0.8, 0.9, 1.0, 1.1, 1.2)
CAPS = (1e6, 2e6, 3e6, 5e6)                                # 題目本金
SWEEP_FRAC = 0.02                                          # 閒錢門檻＝本金 × 2%（同 S62；100 萬＝現行 2 萬）

# ---------------- 引擎副本 ----------------
_SRC0 = inspect.getsource(s10lib.simulate_s10)
_PRE = ("    def px_of(t, k):\n")
_REPL = [
    ("def simulate_s10(", "def simulate_s108("),
    ("exec_mode='open', trail=None, trail_daily=True, requal=None):",
     "exec_mode='open', trail=None, trail_daily=True, requal=None, start_t=None, odd_from='hist', lot_mode=None, nlots=1, inject=None, track=False, amt=0.0):"),
    ("    T, t0 = P.T, P.t0\n",
     "    T, t0 = P.T, (P.t0 if start_t is None else int(start_t))\n"),
    ("    odd_t = int(np.searchsorted(P.IDX.values, np.datetime64(cslib.ODD_DATE), side='left'))\n",
     "    odd_t = int(np.searchsorted(P.IDX.values, np.datetime64(cslib.ODD_DATE), side='left'))\n"
     "    assert odd_from in ('hist', 'all', 'never') and lot_mode in (None, 'round', 'fixed', 'amount') and inject in (None, 'keep', 'pure')\n"
     "    assert inject is None or lot_mode in ('fixed', 'amount')\n"
     "    if odd_from == 'all':\n"
     "        odd_t = 0\n"
     "    elif odd_from == 'never':\n"
     "        odd_t = T + 1\n"
     "    aband = []; flows = np.zeros(T); vpre = {}; wmax = np.full(T, np.nan); lotx = dict(reduced=0, up=0, down=0, same=0, ratio=[])\n"),
    (_PRE,
     "    def flow(t, x):\n"
     "        nonlocal cash\n"
     "        if t not in vpre:\n"
     "            vpre[t] = eq_now(t)\n"
     "        cash += x; flows[t] += x\n"
     "\n" + _PRE),
    # 放棄紀錄
    ("                st['blk_lot' if budget >= 0.5 * target else 'blk_nocash'] += 1\n",
     "                st['blk_lot' if budget >= 0.5 * target else 'blk_nocash'] += 1\n"
     "                aband.append((int(t), int(j), 'blk_lot' if budget >= 0.5 * target else 'blk_nocash'))\n"),
    ("                    if sh <= 0:\n                        continue\n            f = _fee(sh, px, fee, minfee); oc = (sh % 1000) * o * ox\n",
     "                    if sh <= 0:\n                        aband.append((int(t), int(j), 'blk_cap')); continue\n            f = _fee(sh, px, fee, minfee); oc = (sh % 1000) * o * ox\n"),
    ("            if sh <= 0:\n                st['blk_nocash'] += 1\n",
     "            if sh <= 0:\n                st['blk_nocash'] += 1; aband.append((int(t), int(j), 'blk_nocash'))\n"),
    ("                st['blk_min'] += 1\n",
     "                st['blk_min'] += 1; aband.append((int(t), int(j), 'blk_min'))\n"),
    # 整張變體：插在 px 算好之後
    ("            px = o * (1 + sl)\n            avail = max(cash_s, 0.0) + e50_liq\n",
     "            px = o * (1 + sl)\n"
     "            if lot_mode is not None:\n"
     "                if lot_mode == 'round':\n"
     "                    sh = max(1000, int(math.floor(target / o / 1000.0 + 0.5)) * 1000)\n"
     "                elif lot_mode == 'fixed':\n"
     "                    sh = 1000 * int(nlots)\n"
     "                else:\n"
     "                    sh = int(amt / (px * (1 + fee) + o * ox))\n"
     "                sh_want = sh\n"
     "                if cap_pct and np.isfinite(AMT[t, j]):\n"
     "                    mx = int(cap_pct * AMT[t, j] / o) if lot_mode == 'amount' else (int(cap_pct * AMT[t, j] / o) // 1000) * 1000\n"
     "                    if sh > mx:\n"
     "                        sh = mx; st['blk_cap'] += 1\n"
     "                        if sh <= 0:\n"
     "                            aband.append((int(t), int(j), 'blk_cap')); continue\n"
     "                f = _fee(sh, px, fee, minfee)\n"
     "                if inject is None:\n"
     "                    avail = max(cash_s, 0.0) + e50_liq\n"
     "                    while sh > 0 and sh * px + f > avail + 1e-6:\n"
     "                        sh -= 1000; f = _fee(sh, px, fee, minfee) if sh > 0 else 0.0\n"
     "                    if sh <= 0:\n"
     "                        st['blk_nocash'] += 1; aband.append((int(t), int(j), 'blk_nocash')); continue\n"
     "                    if sh < sh_want:\n"
     "                        lotx['reduced'] += 1\n"
     "                    cst = sh * px + f\n"
     "                    if cash_s < cst:\n"
     "                        e50_liq -= (cst - max(cash_s, 0.0))\n"
     "                else:\n"
     "                    cst = sh * px + f\n"
     "                    av = max(cash_s, 0.0) + sat_liq\n"
     "                    if cst > av + 1e-6:\n"
     "                        x = cst - av; flow(t, x); cash_s += x\n"
     "                    if cash_s < cst:\n"
     "                        sat_liq -= (cst - max(cash_s, 0.0)); e50_liq -= (cst - max(cash_s, 0.0))\n"
     "                q = sh * o / target if target > 0 else float('nan')\n"
     "                lotx['ratio'].append(q); lotx['up' if q > 1.0 + 1e-9 else ('down' if q < 1.0 - 1e-9 else 'same')] += 1\n"
     "                cash -= cst; cash_s -= cst\n"
     "                st['buy_val'] += sh * o; st['fee'] += f; st['slip'] += sh * o * sl; st['n_buy'] += 1\n"
     "                pos[j] = dict(v=sh * o, sh=sh, sh0=sh, e=t, sig=t - 1, cost=cst, flag=False, why='', proc=0.0, new=not CLOSE, g=1.0, gpk=-np.inf, nm=0)\n"
     "                fills.append((int(t), int(j), 'B', float(o)))\n"
     "                free -= 1\n"
     "                continue\n"
     "            avail = max(cash_s, 0.0) + e50_liq\n"),
    ("        e50_liq = max(e50_liq, 0.0)\n",
     "        e50_liq = max(e50_liq, 0.0)\n"
     "        _s50 = max(v50 - B, 0.0)\n"
     "        sat_liq = max(_s50 * (1 - 0.5 * cm * etf_tick(po) / po) * (1 - fee - TAX_ETF * cm) - (minfee if _s50 > 0 else 0.0), 0.0)\n"),
    ("        if sat_w < 1.0 and t in exec_days:\n            rebalance(t)\n",
     "        if sat_w < 1.0 and t in exec_days and inject is None:\n            rebalance(t)\n"),
    ("            buys(t, cand, po_o)\n        e50_net(po_o)\n",
     "            buys(t, cand, po_o)\n"
     "        if inject is not None and t in exec_days:\n"
     "            eqx = eq_now(t); idle = cash + v50; stv = eqx - idle\n"
     "            if inject == 'keep':\n"
     "                bt = (1.0 - sat_w) * eqx\n"
     "                if idle < bt - 1e-6:\n"
     "                    x = (bt - idle) / sat_w; flow(t, x); B = (1.0 - sat_w) * (eqx + x)\n"
     "                else:\n"
     "                    B = bt\n"
     "            else:\n"
     "                tgt = stv * (1.0 - sat_w) / sat_w\n"
     "                if idle < tgt - 1e-6:\n"
     "                    flow(t, tgt - idle)\n"
     "                elif idle > tgt + 1e-6:\n"
     "                    w = idle - tgt\n"
     "                    if cash < w and v50 > 0:\n"
     "                        need = w - cash; sl50 = 0.5 * cm * etf_tick(po_o) / po_o\n"
     "                        xx = min(v50, (need + minfee) / ((1 - sl50) * (1 - fee - TAX_ETF * cm)))\n"
     "                        g_ = xx * (1 - sl50); f_ = max(minfee, g_ * fee); net = g_ - f_ - g_ * TAX_ETF * cm\n"
     "                        v50 -= xx; cash += net; st['e50_cost'] += xx - net; st['e50_orders'] += 1\n"
     "                    wd = min(w, max(cash, 0.0))\n"
     "                    if wd > 0:\n"
     "                        flow(t, -wd)\n"
     "                B = cash + v50\n"
     "        e50_net(po_o)\n"),
    ("        nav[t] = cash + v50 + tot\n",
     "        nav[t] = cash + v50 + tot\n"
     "        if track and nav[t] > 0 and pos:\n"
     "            wmax[t] = max(p['v'] for p in pos.values()) / nav[t]\n"),
    ("        stockfrac[t] = tot / nav[t]; bser[t] = B\n        st['npos_sum'] += len(pos); st['idle_frac_sum'] += (cash + v50) / nav[t]\n",
     "        stockfrac[t] = tot / nav[t] if nav[t] > 0 else np.nan; bser[t] = B\n        st['npos_sum'] += len(pos); st['idle_frac_sum'] += (cash + v50) / nav[t] if nav[t] > 0 else 1.0\n"),
    ("    st['stockfrac'] = pd.Series(stockfrac[t0:T], index=P.IDX[t0:T]); st['B'] = pd.Series(bser[t0:T], index=P.IDX[t0:T])\n",
     "    st['stockfrac'] = pd.Series(stockfrac[t0:T], index=P.IDX[t0:T]); st['B'] = pd.Series(bser[t0:T], index=P.IDX[t0:T])\n"
     "    if track:\n"
     "        fac = np.ones(T)\n"
     "        for t in range(t0 + 1, T):\n"
     "            prev = nav[t - 1]\n"
     "            if t in vpre:\n"
     "                a = vpre[t] / prev if prev > 1e-6 else 1.0\n"
     "                d = vpre[t] + flows[t]\n"
     "                b = nav[t] / d if d > 1e-6 else 1.0\n"
     "                fac[t] = a * b\n"
     "            else:\n"
     "                fac[t] = nav[t] / prev if prev > 1e-6 else 1.0\n"
     "        tw = np.cumprod(fac[t0:T])\n"
     "        st['twr'] = pd.Series(tw, index=P.IDX[t0:T]); st['flows'] = pd.Series(flows[t0:T], index=P.IDX[t0:T])\n"
     "        st['wmax'] = pd.Series(wmax[t0:T], index=P.IDX[t0:T]); st['aband'] = aband; st['lotx'] = lotx\n"),
]
_SRC = _SRC0
for _a, _b in _REPL:
    assert _SRC.count(_a) == 1, f'替換點不唯一或不存在：{_a[:60]!r} ({_SRC.count(_a)})'
    _SRC = _SRC.replace(_a, _b)
_G = dict(s10lib.__dict__); _G['math'] = math
exec(compile(_SRC, '<s108 simulate_s108>', 'exec'), _G)
simulate_s108 = _G['simulate_s108']
SRC_SHA = dict(simulate_s10=hashlib.sha256(_SRC0.encode()).hexdigest(), simulate_s108=hashlib.sha256(_SRC.encode()).hexdigest())


def load():
    """照 s100lib.load()：五個開關全開、s19lib 載入、股池、rev_std＋a10_rows。"""
    assert cslib.EXRIGHT_FIX is False and cslib.DEADLINE_FIX is False and cslib.INS15_MASK is False
    assert cslib.REDUCE_FIX is False and cslib.E50_SOURCE is None
    cslib.EXRIGHT_FIX = True; cslib.DEADLINE_FIX = True; cslib.INS15_MASK = True
    cslib.REDUCE_FIX = True; cslib.E50_SOURCE = cslib.E50_OFFICIAL_CSV
    P = s19lib.load()
    assert P.exright_fix and P.reduce_fix and P.e50_source == str(cslib.E50_OFFICIAL_CSV)
    s19lib.e50_fix_suspension(P)
    INNOV, _ = s4lib.innov_panel(P)
    U = stlib.universe(P, 'twse') & ~INNOV
    del INNOV
    S, _ = s19lib.rev_std(P)
    avA = s19lib.a10_rows(P, list(S.index))
    for a in ('H', 'L', 'VOL', 'CHG', 'HF', 'VOLF', 'adjH', 'HI240', 'MA60', 'nbar', 'F_HI', 'IDXC', 'listed', 'NEARHI', 'V60', 'liq', 'has'):
        if hasattr(P, a):
            delattr(P, a)
    gc.collect()
    return P, U, dict(S=S, av=avA)


def signal(P, U, RT, shift):
    return s10lib.make_signal_s10(P, U, RT, shift=shift)


KW = dict(sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'])


def sim_official(P, S, U, cap=1e6):
    return s10lib.simulate_s10(P, S, U, capital=cap, **KW)


SCEN = {
    'Z0h': dict(odd_from='hist'),                          # 現行正式引擎原樣（2020-10-26 前只整張），只換起跑日與閒錢門檻——參考
    'Z0': dict(odd_from='all'),                            # 可買零股（精確到 1 股）
    'W1': dict(odd_from='never'),                          # 只買整張、買不起就放棄（＝S62 D 的新口徑）
    'W2': dict(odd_from='never', lot_mode='round'),        # 四捨五入到整張、至少 1 張
    'W3': dict(odd_from='never', lot_mode='fixed', nlots=1, inject='keep'),
    'W4': dict(odd_from='never', lot_mode='fixed', nlots=2, inject='keep'),
    'W3p': dict(odd_from='never', lot_mode='fixed', nlots=1, inject='pure'),
    'W4p': dict(odd_from='never', lot_mode='fixed', nlots=2, inject='pure'),
    'W3E': dict(odd_from='all', lot_mode='amount', amt=1e5, inject='keep'),     # 對照：每檔固定 10 萬元（可零股）＝等金額，其餘同 W3
    'W3pE': dict(odd_from='all', lot_mode='amount', amt=1e5, inject='pure'),    # 對照：每檔固定 10 萬元，其餘同 W3p
}


def sim(P, S, U, cap, scen, start_t, sweep=None):
    kw = dict(SCEN[scen])
    return simulate_s108(P, S, U, capital=cap, start_t=start_t, sweep_min=(SWEEP_FRAC * cap if sweep is None else sweep), track=True, **KW, **kw)
