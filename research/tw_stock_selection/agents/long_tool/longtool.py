#!/usr/bin/env python3
"""LONG-TOOL：2008～2026 長期引擎（S75 連續帳戶 V_BRIDGE）的掛勾工具。一律 python3 -I -B。不寫任何檔（寫檔由呼叫者決定）、不連網、不改任何既有檔。

做法：用 inspect 取 s10lib.simulate_s10 原始碼，在記憶體裡做字串替換後 exec（原檔不動；同 s47lib／s57／build_base_v3 的寫法），
加上：開盤淨值 navO、s47 的 ndiv／idle（每檔份數、空位留現金）、五種掛勾。所有掛勾都不給時，與原引擎逐位相同（verify_longtool.py 驗收）。
口徑：v3（預設，2015-06-01 前漲跌幅 7%、2008-10-13～10-24 跌幅 3.5%）／v2（全期 10%）；兩者都用 v2 的 0050 銜接檔＋REDUCE_FIX，
      成本 'strict'（嚴）／'x2'（×2）；整股限制（2020-10-26 前只能買整張）、5% 成交值上限、開盤漲停不買、開盤跌停順延賣出全部照原引擎。
前提：連續面板快取 scratchpad/s75/cache_cont（../s75_continuous_2008_2026/build_panel.py；容器重置後用 v3_2026-11-25_limit7/rebuild_cache.py）。

主要函式（簽名與範例見 README.txt）
  panel()                                   → (P, U)：連續面板與股池（第一次呼叫時載入，約 1.3GB；之後共用）
  run(version='v3', cost='strict', rule='B2', shift=0, capital=1e6,
      selector=None, entry=None, exit=None, exit_replace=False, size=None, account=None,
      sat_w=0.7, div=None, slots=10, sizing='W10', lock=False, idle='e50', band=0.10)  → Result
  paths20(**同 run 的參數)                    → 20 條路徑（5 種本金 × 位移 0～3）的全期年化／回撤與中位數
  report(res_or_nav, n_trials, bench='base') → longlib.report（n_trials 必填、沒有預設）
掛勾（全部選填；回傳值說明見 README）
  selector(ctx) 每個訊號日呼叫一次 → None（照原版）｜[代號或欄號,...]（依序＝買進優先順序）｜dict(targets=[...], keep=[...])
  entry(ctx)    每個執行日買進前呼叫 → ctx.order 的子集合（可刪、可重排；加股票或重複 → ValueError）
  exit(ctx)     每個交易日收盤、每檔「還沒被標記要賣」的持股呼叫 → False／None＝不賣；True 或字串（原因）＝次一交易日開盤賣
  size(ctx)     每一筆買進前呼叫 → 這一檔的目標金額（元，有限且 ≥ 0，否則 ValueError）；原版＝ctx.u；超過可用資金或不到一半不買會記在 Result.hook_warnings
  account(ctx)  每個交易日開盤、任何交易前呼叫（ctx 的 v50、B、cash、pos 都是前一天收盤；navO_today 在 2015-01-05 前為 NaN）→ None｜dict(flag='all'|[欄號], why=str, block_buys=bool, idle='e50'|'cash')
"""
import sys, math, inspect, hashlib, time, resource, gc
from pathlib import Path
from types import SimpleNamespace
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
S75 = AG / 's75_continuous_2008_2026'
V2 = S75 / 'v2_2026-11-21'
V3 = S75 / 'v3_2026-11-25_limit7'
sys.path.insert(0, str(S75))
sys.path.insert(0, str(AG / 'long_base_v3'))
import s75lib as K                                              # noqa: E402
from s75lib import cslib, s10lib, L                            # noqa: E402
import longlib as LB                                            # noqa: E402

COSTS = L.COSTS
COST_KEYS = {'strict': 'strict', 'x2': 'strict_x2', 'strict_x2': 'strict_x2'}
CUT = '2015-06-01'
HALF = ('2008-10-13', '2008-10-24')
E50_OPEN_FROM = '2015-01-05'                                   # 0050 真開盤價起點（之前引擎以開盤＝收盤代替）
rss_mb = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)

# ---------------------------------------------------------------- 引擎副本（字串替換；原檔不動）
_SRC0 = inspect.getsource(s10lib.simulate_s10)
_REPL = [
    # 1 名稱與參數
    ("def simulate_s10(", "def simulate_lt("),
    ("exec_mode='open', trail=None, trail_daily=True, requal=None):",
     "exec_mode='open', trail=None, trail_daily=True, requal=None, ndiv=None, idle='e50', H=None):"),
    # 2 每檔份數（s47lib 同一行）
    ("div = {'W10': 10.0, 'W7': 7.0, 'WN': float(max(ntgt.get(k, 0), 5))}[sizing]",
     "div = float(ndiv) if ndiv is not None else {'W10': 10.0, 'W7': 7.0, 'WN': float(max(ntgt.get(k, 0), 5))}[sizing]"),
    # 3 空位留現金（s47lib 同一段；idle 改讀 IDL[0]，帳戶掛勾可逐日切換）
    ("""        elif cash >= sweep_min:
            f = max(minfee, cash * fee)""",
     """        elif IDL[0] == 'cash':
            gap = B - v50
            if gap >= sweep_min and cash >= sweep_min:
                x = min(cash, gap)
                f = max(minfee, x * fee); val = (x - f) / (1 + sl50)
                st['e50_cost'] += x - val; st['e50_orders'] += 1
                v50 += val; cash -= x
            elif -gap >= sweep_min:
                y = -gap
                g = y * (1 - sl50); f = max(minfee, g * fee); net = g - f - g * TAX_ETF * cm
                v50 -= y; cash += net; st['e50_cost'] += y - net; st['e50_orders'] += 1
        elif cash >= sweep_min:
            f = max(minfee, cash * fee)"""),
    # 4 進場掛勾（候選順序決定後）
    ("""        order = [cand[i] for i in np.lexsort((np.arange(len(cand)), -np.nan_to_num(rk, nan=-1e18)))]
""",
     """        order = [cand[i] for i in np.lexsort((np.arange(len(cand)), -np.nan_to_num(rk, nan=-1e18)))]
        if H is not None and H.entry is not None:
            order = H.check_entry(t, H.entry(H.ctx(t, pos, cash, v50, B, nav, mode='buy', order=list(int(j) for j in order))), order)
            if not order:
                return
"""),
    # 5 每筆金額掛勾
    ("""            target = u
""",
     """            target = u if (H is None or H.size is None) else H.check_size(t, j, H.size(H.ctx(t, pos, cash, v50, B, nav, mode='buy', j=int(j), u=u, eq=eq, sv=sv, free=free)))
"""),
    # 6 迴圈前：navO、IDL、掛勾旗標
    ("""    for t in range(t0 + 1, T):
""",
     """    navO = np.full(T, np.nan); IDL = [idle]; HB = [False]
    _XR = bool(H is not None and H.exit_replace); _XH = bool(H is not None and H.exit is not None); _AH = bool(H is not None and H.account is not None)
    for t in range(t0 + 1, T):
"""),
    # 7 開盤：navO＋帳戶掛勾（只用前一天收盤以前的資料）
    ("""        sold_today = set()
""",
     """        navO[t] = eq_now(t)
        HB[0] = False
        if _AH:
            _a = H.account(H.ctx(t, pos, cash, v50, B, nav, mode='account', navO_today=navO[t]))
            if _a:
                H.log_account(t, _a)
                if 'idle' in _a:
                    IDL[0] = _a['idle']
                HB[0] = bool(_a.get('block_buys', False))
                _fl = _a.get('flag')
                if _fl is not None:
                    _fl = list(pos) if (isinstance(_fl, str) and _fl == 'all') else [int(x) for x in _fl]
                    for _j in _fl:
                        if _j in pos and not pos[_j]['flag']:
                            pos[_j]['flag'] = True; pos[_j]['why'] = str(_a.get('why', 'account'))
        sold_today = set()
"""),
    # 8 帳戶掛勾可擋當天買進
    ("""        if cand:
            buys(t, cand, po_o)
""",
     """        if cand and not HB[0]:
            buys(t, cand, po_o)
"""),
    # 9 出場：exit_replace＝True 時跳過原版條件
    ("""            if not p['flag']:
                if X[t, j]:
""",
     """            if not p['flag'] and not _XR:
                if X[t, j]:
"""),
    # 10 出場掛勾（原版條件之後；已被原版標記的不再問）
    ("""                    p['flag'] = True; p['why'] = 'requal'
""",
     """                    p['flag'] = True; p['why'] = 'requal'
            if _XH and not p['flag']:
                _w = H.exit(H.ctx(t, pos, cash, v50, B, nav, mode='close', j=int(j), p=dict(p), is_sig=is_sig, x_default=bool(X[t, j])))
                if _w:
                    p['flag'] = True; p['why'] = _w if isinstance(_w, str) else 'hook'
"""),
    # 11 回傳 navO
    ("    return navs, lg, st",
     "    st['navO'] = pd.Series(navO[t0:T], index=P.IDX[t0:T])\n    return navs, lg, st"),
    # 12 size 掛勾：目標超過可用資金時記警告（引擎照原樣把預算縮到可用資金）
    ("            budget = min(target, avail)\n",
     "            budget = min(target, avail)\n"
     "            if H is not None and H.size is not None and target > avail + 1e-9:\n"
     "                H.warn('size_over_avail', t, j, target=float(target), avail=float(avail))\n"),
    # 13 size 掛勾：因「實買 < 目標一半不買」略過時記警告
    ("                st['blk_min'] += 1\n",
     "                st['blk_min'] += 1\n"
     "                if H is not None and H.size is not None:\n"
     "                    H.warn('size_min_frac_skip', t, j, target=float(target), bought_value=float(sh * o))\n"),
]
_SRC = _SRC0
for _a, _b in _REPL:
    assert _SRC.count(_a) == 1, f'替換點不唯一或不存在：{_a[:60]!r}'
    _SRC = _SRC.replace(_a, _b)
_G = dict(s10lib.__dict__)
exec(compile(_SRC, '<longtool simulate_lt>', 'exec'), _G)
simulate_lt = _G['simulate_lt']
SRC_SHA = dict(simulate_s10=hashlib.sha256(_SRC0.encode()).hexdigest(), simulate_lt=hashlib.sha256(_SRC.encode()).hexdigest())

# ---------------------------------------------------------------- 面板（一次載入，v2／v3 只差漲跌停陣列）
_STATE = {}


def _limits(ref, up_pct, dn_pct):
    """與 cslib.Panel 漲跌停寫法相同（同 run_v3.py limits()）。"""
    u = ref * (1 + up_pct); t = cslib.tick(u); u = np.floor(u / t + 1e-9) * t
    d = ref * (1 - dn_pct); t = cslib.tick(d); d = np.ceil(d / t - 1e-9) * t
    return u, d


def panel():
    """載入連續面板（v2 口徑：0050 銜接檔＋REDUCE_FIX），並準備 v2／v3 兩套漲跌停。回傳 (P, U)。"""
    if 'P' in _STATE:
        return _STATE['P'], _STATE['U']
    assert cslib.REDUCE_FIX in (False, True)
    cslib.E50_SOURCE = V2 / 'e50_spliced.csv'
    cslib.REDUCE_FIX = True
    t0 = time.time()
    P, U = K.load_cont()
    assert P.reduce_fix and P.exright_fix and str(P.e50_source).endswith('e50_spliced.csv')
    assert (str(P.IDX[P.t0].date()), str(P.IDX[-1].date())) == ('2008-01-02', '2026-10-22'), '面板起訖不符'
    iv = P.IDX.values
    cut = int(np.searchsorted(iv, np.datetime64(CUT), side='left')); assert str(P.IDX[cut].date()) == CUT
    h0 = int(np.searchsorted(iv, np.datetime64(HALF[0]), side='left')); h1 = int(np.searchsorted(iv, np.datetime64(HALF[1]), side='right'))
    assert (str(P.IDX[h0].date()), str(P.IDX[h1 - 1].date())) == HALF and P.t0 < h0 < h1 < cut
    LU10, LD10 = P.LIMUP, P.LIMDN
    u, d = _limits(P.REF, 0.10, 0.10)
    assert np.array_equal(u, LU10, equal_nan=True) and np.array_equal(d, LD10, equal_nan=True), '漲跌停寫法與引擎不一致'
    del u, d
    u7, d7 = _limits(P.REF[:cut], 0.07, 0.07)
    LU7 = LU10.copy(); LU7[:cut] = u7
    _, d35 = _limits(P.REF[h0:h1], 0.07, 0.035)
    LD35 = LD10.copy(); LD35[:cut] = d7; LD35[h0:h1] = d35
    del u7, d7, d35
    t_e50o = int(np.searchsorted(iv, np.datetime64(E50_OPEN_FROM), side='left')); assert str(P.IDX[t_e50o].date()) == E50_OPEN_FROM
    same = np.isclose(P.E50O[P.t0:t_e50o], P.E50[P.t0:t_e50o], rtol=0, atol=0)
    assert same.all() and not np.isclose(P.E50O[t_e50o:], P.E50[t_e50o:], rtol=1e-12, atol=0).all(), '0050 開盤價起點不是 2015-01-05'
    _STATE.update(P=P, U=U, t_e50o=t_e50o, LIM=dict(v2=(LU10, LD10), v3=(LU7, LD35)), load_s=round(time.time() - t0, 1),
                  bench=pd.Series(P.E50, index=P.IDX).loc[P.IDX[P.t0]:])
    return P, U


def _set_version(version):
    P, _ = panel()
    assert version in ('v2', 'v3'), "version 只能 'v3' 或 'v2'"
    P.LIMUP, P.LIMDN = _STATE['LIM'][version]


def surge_rt(rule='B2'):
    """SURGE 排名表（rule＝'B2'→V_BRIDGE、'MASK'→V_MASK）。快取。"""
    key = ('RT', rule)
    if key not in _STATE:
        P, _ = panel()
        F, RT = K.surge(P, rule)
        del F
        _STATE[key] = RT
    return _STATE[key]


# ---------------------------------------------------------------- 掛勾容器
class _Hooks:
    def __init__(self, P, entry, exit, exit_replace, size, account, version):
        self.P = P; self.entry = entry; self.exit = exit; self.exit_replace = bool(exit_replace); self.size = size; self.account = account
        self.version = version; self.acc_log = []; self.warnings = []; self.t_e50o = _STATE['t_e50o']

    def ctx(self, t, pos, cash, v50, B, nav, mode, **kw):
        """掛勾拿到的 ctx。共同欄位：P、t、date、version、mode、pos（持股快照）、cash、v50、B、nav_hist（到前一天收盤的淨值）。
        防前視（MON-07 錯 1）：
          mode='account'（開盤、任何交易前）：v50、B 一律改成「前一天收盤」的值（引擎在開盤先乘了今天 0050 開盤價，這裡除回去）；
                 cash、pos 本來就是前一天收盤。navO_today 在 2015-01-05 以前給 NaN（那時沒有 0050 開盤價，引擎用當天收盤代替）。
          mode='buy'（entry／size，執行日開盤、賣出與拉回之後）：2015-01-05 以前 cash、v50、B、eq、sv 一律給 NaN；
                 2015-01-05 起是真開盤時點的值（開盤成交可用）。u 是引擎自己的目標金額（照原引擎），只能拿來當金額的基準。
          mode='close'（exit，收盤）：全部是當天收盤的值。
        引擎內部實際成交照舊，不受影響。"""
        P = self.P
        if mode == 'account':
            f = float(P.E50[t - 1] / P.E50O[t])
            v50 = v50 * f; B = B * f
            if t < self.t_e50o:
                kw['navO_today'] = float('nan')
        elif mode == 'buy' and t < self.t_e50o:
            cash = v50 = B = float('nan')
            for k in ('eq', 'sv'):
                if k in kw:
                    kw[k] = float('nan')
        c = SimpleNamespace(P=P, t=int(t), date=P.IDX[t], mode=mode, cash=float(cash), v50=float(v50), B=float(B), version=self.version,
                            nav_hist=nav[P.t0:t].copy(), pos={int(k): dict(v) for k, v in pos.items()}, code=None)
        for k, v in kw.items():
            setattr(c, k, v)
        if kw.get('j') is not None:
            c.code = str(P.COLS[kw['j']])
        return c

    def check_entry(self, t, ret, order):
        """entry 回傳值必須是 ctx.order 的子集合、不能重複（MON-07 錯 2：否則會蓋掉既有持股、錢憑空消失）。"""
        if ret is None:
            raise ValueError(f'entry 掛勾回傳 None（{self.P.IDX[t].date()}）：要不買請回傳空 list')
        try:
            out = [int(j) for j in ret]
        except (TypeError, ValueError):
            raise ValueError(f'entry 掛勾要回傳欄號 list（{self.P.IDX[t].date()}），收到 {type(ret).__name__}')
        allowed = set(int(j) for j in order)
        bad = [j for j in out if j not in allowed]
        if bad:
            raise ValueError(f'entry 掛勾回傳了不在 ctx.order 裡的股票 {[str(self.P.COLS[j]) for j in bad]}（{self.P.IDX[t].date()}）：'
                             'entry 只能刪或重排候選，不能加股票（已持有的股票會被覆蓋）；要換選股請用 selector')
        if len(set(out)) != len(out):
            raise ValueError(f'entry 掛勾回傳了重複的股票（{self.P.IDX[t].date()}）')
        return out

    def check_size(self, t, j, x):
        """size 回傳值必須是有限、非負的數字（MON-07 錯 3）。0＝這一檔不買。"""
        try:
            v = float(x)
        except (TypeError, ValueError):
            raise ValueError(f'size 掛勾要回傳數字（{self.P.IDX[t].date()} {self.P.COLS[j]}），收到 {type(x).__name__}')
        if not math.isfinite(v) or v < 0:
            raise ValueError(f'size 掛勾回傳 {v}（{self.P.IDX[t].date()} {self.P.COLS[j]}）：必須是有限、非負的金額')
        return v

    def warn(self, kind, t, j, **info):
        self.warnings.append(dict(kind=kind, t=int(t), date=str(self.P.IDX[t].date()), code=str(self.P.COLS[j]), **info))

    def log_account(self, t, a):
        self.acc_log.append(dict(t=int(t), date=str(self.P.IDX[t].date()), **{k: (v if isinstance(v, (str, bool, int, float)) or v is None else str(v)) for k, v in a.items()}))


# ---------------------------------------------------------------- 訊號（原版＋選股掛勾）
def _signal(P, U, RT, shift, selector):
    """原版 s10lib.make_signal_s10；有 selector 時逐個訊號列替換名單（與續抱集合 keep）。"""
    sg = s10lib.make_signal_s10(P, U, RT, shift=shift)
    S2, ekw = s10lib.variant_S(sg, 'E0'); assert not ekw
    if selector is None:
        return S2, None, sg
    sig = sg['sig'].copy(); rank = sg['rank'].copy(); X = sg['XV']['E0'].copy()
    info = [dict(x) for x in sg['info']]
    S, av = RT['S'], RT['av']
    m_of_k = {}
    for m in S.index:                                          # 逐行同 make_signal_s10，只為了把每個訊號列的分數與 L_MA 排序交給 selector
        k0 = av[m]
        if k0 >= P.T or k0 < 61:
            continue
        s = S.loc[m].to_numpy()
        if int((U[k0] & np.isfinite(s)).sum()) < 50:
            continue
        k = k0 + shift
        if k >= P.T:
            continue
        m_of_k[k] = (m, s)
    score = {}
    for x in info:
        k = x['k']; m, s = m_of_k[k]
        s = cslib.ins15_mask_row(P, m, k, s)
        fin = U[k] & np.isfinite(s)
        ok_ma = fin & P.F_MA60[k]
        o_ma = np.flatnonzero(ok_ma)[np.argsort(-s[ok_ma], kind='stable')]
        dflt = [P.ci[c] for c in x['targets']]
        assert set(dflt) == set(int(j) for j in np.flatnonzero(sg['sig'][k])), '訊號列重算與原版名單不同'
        c = SimpleNamespace(P=P, U=U, RT=RT, k=int(k), t_exec=int(k + 1), month=str(m), date=P.IDX[k], score=s, eligible=fin, ranked_ma=o_ma,
                            default_targets=list(dflt), default_keep=[int(j) for j in o_ma[:20]], shift=shift)
        r = selector(c)
        if r is None:
            for j in dflt:
                score[(k, j)] = float(s[j])
            continue
        keep = None
        if isinstance(r, dict):
            keep = r.get('keep'); r = r['targets']
        tg = [P.ci[str(v)] if isinstance(v, str) else int(v) for v in r]
        assert len(set(tg)) == len(tg), 'selector 回傳重複的股票'
        sig[k, :] = False; rank[k, :] = np.nan
        for i, j in enumerate(tg):
            sig[k, j] = True; rank[k, j] = float(len(tg) - i)        # 依回傳順序（buys 依 rank 由大到小）
            score[(k, j)] = float(s[j]) if np.isfinite(s[j]) else float('nan')
        if keep is not None:
            kp = [P.ci[str(v)] if isinstance(v, str) else int(v) for v in keep]
            X[k, :] = True; X[k, kp] = False
        x['targets'] = [str(P.COLS[j]) for j in tg]; x['n_tgt'] = len(tg)
    S2 = dict(S2); S2.update(sig=sig, rank=rank, X=X, info=info)
    return S2, score, sg


# ---------------------------------------------------------------- 執行
def run(version='v3', cost='strict', rule='B2', shift=0, capital=1e6,
        selector=None, entry=None, exit=None, exit_replace=False, size=None, account=None,
        sat_w=0.7, div=None, slots=10, sizing='W10', lock=False, idle='e50', band=0.10, keep_signal=False):
    """跑一次。掛勾全不給、其餘預設＝S75 v3 V_BRIDGE 標準路徑（100 萬、位移 0、嚴成本、W10_70、E0）。回傳 Result（SimpleNamespace）：
       nav（逐日收盤淨值 Series）、daily（DataFrame：navC navO stockfrac B npos e50C e50O exec_day sig_day）、trades（交易明細 DataFrame）、
       stats（引擎計數：blk_limup、sell_defer_limdn、n_buy、e50_cost…）、account_log（帳戶掛勾的動作）、signals（每月名單）、meta。"""
    t0 = time.time()
    P, U = panel(); _set_version(version)
    ck = COST_KEYS[cost]
    RT = surge_rt(rule)
    S2, score, sg = _signal(P, U, RT, shift, selector)
    H = None
    if any(h is not None for h in (entry, exit, size, account)) or exit_replace:
        H = _Hooks(P, entry, exit, exit_replace, size, account, version)
    kw = dict(cost=COSTS[ck], capital=capital, cap_pct=0.05, sat_w=sat_w, sizing=sizing, lock=lock, band=band, slots=slots, ndiv=div, idle=idle, H=H)
    nav, lg, st = simulate_lt(P, S2, U, **kw)
    if score is not None and len(lg):
        lg['score'] = [score.get((int(a), int(b)), float('nan')) for a, b in zip(lg['sig_t'], lg['j'])]
    idx = nav.index
    ex = pd.Series(False, index=idx); sgd = pd.Series(False, index=idx)
    for x in S2['info']:
        k = int(x['k'])
        if k + 1 < P.T:
            ex[P.IDX[k + 1]] = True
        sgd[P.IDX[k]] = True
    npos = K.npos_series(P, lg).reindex(idx) if len(lg) else pd.Series(0.0, index=idx)
    daily = pd.DataFrame({'navC': nav, 'navO': st['navO'], 'stockfrac': st['stockfrac'], 'B': st['B'], 'npos': npos,
                          'e50C': pd.Series(P.E50, index=P.IDX).reindex(idx), 'e50O': pd.Series(P.E50O, index=P.IDX).reindex(idx),
                          'exec_day': ex, 'sig_day': sgd})
    daily.index.name = 'date'
    trades = lg.drop(columns=['j']) if 'j' in lg.columns else lg
    stats = {k: (int(v) if isinstance(v, (int, np.integer)) else float(v)) for k, v in st.items() if isinstance(v, (int, float, np.integer, np.floating))}
    res = SimpleNamespace(nav=nav.rename(f'LT_{version}_{cost}'), daily=daily, trades=trades, trades_j=lg, stats=stats,
                          account_log=(H.acc_log if H is not None else []), hook_warnings=(H.warnings if H is not None else []),
                          hook_warning_counts=(pd.Series([w['kind'] for w in H.warnings]).value_counts().to_dict() if H is not None and H.warnings else {}),
                          signals=[dict(month=i['month'], sig_date=i['sig_date'], targets=' '.join(i['targets'])) for i in S2['info']],
                          meta=dict(version=version, cost=ck, rule=rule, shift=shift, capital=capital, sat_w=sat_w, div=div, slots=slots, sizing=sizing, lock=lock, idle=idle,
                                    band=band, hooks={n: (h is not None) for n, h in (('selector', selector), ('entry', entry), ('exit', exit), ('size', size), ('account', account))},
                                    exit_replace=bool(exit_replace), engine_sha=SRC_SHA['simulate_lt'], runtime_s=round(time.time() - t0, 1), maxrss_mb=rss_mb()))
    if keep_signal:
        res.S = S2
    del sg; gc.collect()
    return res


def paths20(factory=None, **kw):
    """5 種本金（60／80／100／150／200 萬）× 位移 0～3，一次一條、跑完釋放。回傳 dict(paths={...}, cagr_full_median, cagr_full_min, cagr_full_max, maxdd_median, maxdd_worst)。
    cagr_full＝s75 口徑（日曆天，同 results_v3.json 的 paths20）。
    factory：有狀態的掛勾請用工廠函式——每條路徑呼叫一次 factory()，回傳 dict（例如 dict(account=新實例)），合併進這條路徑的參數；
             這樣狀態不會從上一條路徑帶到下一條。"""
    kw = {k: v for k, v in kw.items() if k not in ('shift', 'capital')}
    out = {}
    for s in K.SHIFTS:
        for cap in K.CAPS:
            hk = factory() if factory is not None else {}
            assert not (set(hk) & set(kw)), 'factory 回傳的掛勾和直接給的參數重複'
            r = run(shift=s, capital=cap, **kw, **hk)
            n = r.nav
            out[f'{int(cap / 1e4)}萬|+{s}'] = dict(cagr_full=K.cagr(n, n.index[0], n.index[-1]), maxdd=float((n / n.cummax() - 1).min()), final_nav=float(n.iloc[-1]),
                                                n_all=int(len(r.trades)))
            del r; gc.collect()
    cf = [p['cagr_full'] for p in out.values()]; md = [p['maxdd'] for p in out.values()]
    return dict(paths=out, cagr_full_median=float(np.median(cf)), cagr_full_min=float(min(cf)), cagr_full_max=float(max(cf)),
                maxdd_median=float(np.median(md)), maxdd_worst=float(min(md)))


def bench_nav(start_value=1e6):
    """0050 含息收盤（v2 銜接檔），2008-01-02 起，起始 start_value。"""
    panel(); b = _STATE['bench']
    return (b / b.iloc[0] * start_value).rename('e0050')


BASE_KEYS = ('version', 'cost', 'rule', 'shift', 'capital', 'sat_w', 'div', 'slots', 'sizing', 'lock', 'idle', 'band')   # bench='base' 對齊的參數（不含掛勾）


def report(res_or_nav, n_trials, bench='base', sr_var_ann=LB.SRV):
    """longlib.report 的包裝：分段、訓練／驗證、七段空頭、逐年、DSR。
    n_trials：必填（研究中心累計試驗數，見 agents/data_monitor/trial_ledger.csv 最後一列；不得用 1 冒充）。
    bench：'base'＝同一組參數（version、cost、rule、shift、capital、sat_w、div、slots、sizing、lock、idle、band）但不加任何掛勾的原版帳戶淨值（快取）；
           '0050'；None；或任何 Series。"""
    if n_trials is None or int(n_trials) < 1:
        raise ValueError('n_trials 必須明確給（研究中心累計試驗數）')
    nav = res_or_nav.nav if hasattr(res_or_nav, 'nav') else pd.Series(res_or_nav)
    if isinstance(bench, str):
        if bench == 'base':
            meta = getattr(res_or_nav, 'meta', None)
            if meta is None:
                raise ValueError("bench='base' 要傳 run() 的結果（才知道口徑）；只有淨值 Series 時請自己傳 bench")
            pk = dict((k, meta[k]) for k in BASE_KEYS)
            key = ('base',) + tuple(pk[k] for k in BASE_KEYS)
            if key not in _STATE:
                _STATE[key] = run(**pk).nav
            bench = _STATE[key]
        elif bench == '0050':
            bench = bench_nav(float(nav.iloc[0]))
        else:
            raise ValueError("bench 只能 'base'、'0050'、None 或 Series")
    return LB.report(nav, int(n_trials), bench=bench, sr_var_ann=sr_var_ann)


brief = LB.brief
