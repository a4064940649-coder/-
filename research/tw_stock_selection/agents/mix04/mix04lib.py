#!/usr/bin/env python3
"""MIX-04 共用程式庫：只在多頭做多因子選股（MIX-02 凍結格 × MIX-02 環境定義）。一律 python3 -I -B。
只讀既有檔；本檔不寫任何檔。不連網、不呼叫 git。規格全部在 PREREG.txt。
引用（逐字複製、不改）：mix02_mixlib_copy.py（＝agents/mix02/mixlib.py，sha256 e6b3687d…）；其內部 import swinglib／longlib（只 import）。
單一帳戶三部位：選股子帳戶（股票＋子帳戶現金）、0050（含息開盤／收盤指數估值）、自由現金；兩種現金都以第一銀行一年期定存日利率計息（＝MIX-02）。
引擎概念沿用 agents/mix03/mix03lib.py（子帳戶換股函式原樣搬），切換時序改為「環境改變的次一交易日開盤」同時調整股票與 0050。"""
import sys, math
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mix02_mixlib_copy as MX  # noqa: E402
SL = MX.SL

ANN = 245
CAPITAL = 1e7
THR = 0.02                    # 季換股日的子帳戶／0050 對齊：偏離目標 > 淨值 2% 才調（切換日目標為 0 或從 0 進場不受此限）
SEL_SPEC = dict(facs='TMVG', cfg=dict(L=200, mom='M52', gr='GR'), N=10, reb='Q')     # MIX-02 凍結格 P_TMVG_L200_M52_N10Q
TRAIN, TUNE, OOS, FULL = MX.TRAIN, MX.TUNE, MX.OOS, MX.FULL
WF_YEARS = list(range(2012, 2027))
SWITCH_COST = 0.012
E_FEE, E_MIN, E_TAX, E_SLIP = 0.001425 * 0.28, 20.0, 0.001, 0.001      # 0050 成本（＝NEW-06）
BULL, RANGE, BEAR = 0, 1, 2

# 格：每個環境 (選股子帳戶權重 ws, 0050 權重 we)，其餘＝現金（定存）。鍵 0 多頭、1 盤整、2 空頭。
CELLS = {
    'B1': {BULL: (1.0, 0.0), RANGE: (0.0, 1.0), BEAR: (0.0, 1.0)},
    'B2': {BULL: (1.0, 0.0), RANGE: (0.0, 1.0), BEAR: (0.0, 0.0)},
    'B3': {BULL: (1.0, 0.0), RANGE: (0.0, 0.0), BEAR: (0.0, 0.0)},
    'B4': {BULL: (1.0, 0.0), RANGE: (0.5, 0.5), BEAR: (0.0, 1.0)},
    'B5': {BULL: (1.0, 0.0), RANGE: (0.0, 1.0), BEAR: (0.0, 0.5)},
    'B6': {BULL: (0.5, 0.5), RANGE: (0.0, 1.0), BEAR: (0.0, 1.0)},
}
SELECTABLE = list(CELLS)
C_SEL = {BULL: (1.0, 0.0), RANGE: (1.0, 0.0), BEAR: (1.0, 0.0)}      # 對照：純選股（＝MIX-02 凍結格）
ALT_DEFS = [(ma, rl) for ma in (150, 200, 250) for rl in (40, 60, 80) if (ma, rl) != (200, 60)]   # K5 鄰近定義 8 組


# ================================================================ 環境
def regime_daily(e, ma=200, rl=60):
    """每日收盤判定（只用當日及以前）：0 多頭＝e > ma 日均線 且 rl 日報酬 > 0；2 空頭＝e < 均線 且 rl 日報酬 < 0；其餘 1 盤整（資料不足＝盤整）。
    與 mix02 prepare 的 reg_daily 同式（ma=200、rl=60 時逐日相同，乾跑檢查）。"""
    e = np.asarray(e, float)
    m = pd.Series(e).rolling(ma, min_periods=ma).mean().to_numpy()
    r = e / np.r_[np.full(rl, np.nan), e[:-rl]] - 1
    g = np.where((e > m) & (r > 0), BULL, np.where((e < m) & (r < 0), BEAR, RANGE))
    g[~(np.isfinite(m) & np.isfinite(r))] = RANGE
    return g.astype(int)


# ================================================================ 載入
def load_real():
    D = MX.load_real()
    IDX = D['IDX']
    _, EO, _ = SL.load_e50(IDX)
    D['E50O'] = EO
    s = pd.read_csv(SL.E50_SPLICED, parse_dates=['date'])['date']
    D['E50_OK'] = np.asarray(IDX.isin(pd.DatetimeIndex(s)))
    return D


def make_synth(seed=5):
    D = MX.make_synth(seed=seed)
    IDX = D['IDX']; T = len(IDX)
    rng = np.random.default_rng(seed + 100)
    E = D['E50C'].copy()
    ok = np.ones(T, bool)
    h = np.where((IDX >= '2025-06-11') & (IDX <= '2025-06-17'))[0]
    ok[h] = False
    E[h] = E[h[0] - 1]                       # 停牌：含息收盤向前帶（同真實 e50_spliced 向前帶到市場日曆）
    D['E50C'] = E
    prev = np.r_[E[0], E[:-1]]
    O = prev * (1 + rng.normal(0, 0.004, T))
    O[~ok] = prev[~ok]
    pre = IDX < pd.Timestamp('2015-01-05')
    O[pre] = prev[pre]                      # 2015-01-05 前真實資料無開盤價＝前一日含息收盤（同 swinglib.load_e50）
    D['E50O'] = O
    D['E50_OK'] = ok
    return D


def sel_scores(P):
    return MX.composite(P, SEL_SPEC['facs'], SEL_SPEC['cfg'])


# ================================================================ 引擎
def simulate(D, P, scores, W, reg, cost_k=1.0, capital=CAPITAL, cap_pct=None, ban=None):
    """單一帳戶模擬。W：{環境: (ws, we)}；reg：每日收盤環境（長度＝IDX）。第 t 日的目標＝W[reg[t−1]]。
    時序（第 t 日）：開盤估值 → 下市結清 → 先前賣不掉的部位 → 若目標改變（切換）或季換股日或 0050 待執行：開盤對齊（先賣後買，股票與 0050 都在開盤）
    → 季換股日：子帳戶內照 MIX-02 換股 → 收盤估值 → 現金計息。"""
    cap = MX.CAP_PCT if cap_pct is None else cap_pct
    IDX = D['IDX']; Tn = len(IDX)
    O, C, REF, R, has = D['O'], D['C'], D['REF'], D['R'], D['has']
    LU, LD = D['LIMUP'], D['LIMDN']
    R1Y = D['RATE']
    E, EO, EOK = D['E50C'], D['E50O'], D['E50_OK']
    S = P['S']
    qmask = np.array([IDX[s].month in (3, 6, 9, 12) for s in S])
    exec_of = {}
    for k, s in enumerate(S):
        if qmask[k] and s + 1 < Tn:
            exec_of[s + 1] = k
    sidx = np.asarray(S)
    last_has = np.full(has.shape[1], -1)
    hh = np.where(has.any(0))[0]
    last_has[hh] = has.shape[0] - 1 - np.argmax(has[::-1, hh], axis=0)
    t0 = int(np.searchsorted(IDX.values, np.datetime64(MX.T0)))
    feek, minfee, taxk = MX.FEE * cost_k, MX.MINFEE * cost_k, MX.TAX * cost_k
    efee, emin, etax, eslip = E_FEE * cost_k, E_MIN * cost_k, E_TAX * cost_k, E_SLIP * cost_k
    N = SEL_SPEC['N']
    st = dict(fc=float(capital), sc=0.0, ev=0.0, cost=0.0, buy=0.0, ecost=0.0, ebuy=0.0)
    pos, epi, pending = {}, {}, set()
    nav = np.full(Tn, np.nan); nav[t0] = capital
    costd = np.zeros(Tn); buyd = np.zeros(Tn); dtype = np.zeros(Tn, np.int8)     # 1 切換日、2 季換股日（無切換）、0 其他
    fr_s = np.full(Tn, np.nan); fr_e = np.full(Tn, np.nan); fr_sc = np.full(Tn, np.nan); fr_fc = np.full(Tn, np.nan)
    fr_s[t0] = 0.0; fr_e[t0] = 0.0; fr_sc[t0] = 0.0; fr_fc[t0] = 1.0
    regv = np.full(Tn, -1, np.int8)
    trades = []; elog = []; swlog = []
    cur = None; last_k = None; e_pend = False

    def slip(o):
        return (0.5 * MX.tick(o) / o + MX.XSLIP) * cost_k

    def lot(t):
        return 1 if IDX[t] >= MX.ODD_DATE else 1000

    def sell(t, j, vo_j, frac=1.0):
        o = O[t, j]
        v = vo_j * frac
        if frac < 1.0:
            lt = lot(t)
            sh = math.floor(v / o / lt) * lt
            v = min(vo_j, sh * o)
            if v <= 0:
                return vo_j
        sr = slip(o) if np.isfinite(o) and o > 0 else MX.XSLIP * cost_k
        gross = v * (1 - sr)
        fee = max(minfee, gross * feek); tax = gross * taxk
        net = max(0.0, gross - fee - tax)
        st['sc'] += net; st['cost'] += v - net
        epi[j][2] += net
        rest = vo_j - v
        if rest <= 1e-6:
            e = epi.pop(j)
            trades.append((e[0], t, j, e[1], e[2]))
            return 0.0
        return rest

    def buy(t, j, amt):
        o = O[t, j]; sr = slip(o); px = o * (1 + sr); lt = lot(t)
        sh = math.floor(amt / px / lt) * lt
        if sh <= 0:
            return 0.0
        notional = sh * px; fee = max(minfee, notional * feek)
        if notional + fee > st['sc']:
            sh = math.floor((st['sc'] - minfee) / px / (1 + feek) / lt) * lt
            if sh <= 0:
                return 0.0
            notional = sh * px; fee = max(minfee, notional * feek)
        st['sc'] -= notional + fee
        val = sh * o
        st['cost'] += notional + fee - val; st['buy'] += notional
        if j not in epi:
            epi[j] = [t, 0.0, 0.0]
        epi[j][1] += notional + fee
        return val

    def can_buy(t, j):
        o = O[t, j]
        if not (np.isfinite(o) and o > 0):
            return False
        if np.isfinite(LU[t, j]) and o >= LU[t, j] - 1e-9:
            return False
        if ban is not None and j in ban:
            for a, b in ban[j]:
                if a <= t <= b:
                    return False
        return True

    def can_sell(t, j):
        o = O[t, j]
        if not (np.isfinite(o) and o > 0):
            return False
        if np.isfinite(LD[t, j]) and o <= LD[t, j] + 1e-9:
            return False
        return True

    def rebalance(t, vo, k, adv_row):
        """MIX-02 simulate 第 4 步原樣（曝險 1，以子帳戶淨值為基準，現金＝子帳戶現金）。"""
        sc = scores[k]
        ok = np.isfinite(sc)
        order = np.where(ok)[0][np.argsort(-sc[ok], kind='stable')]
        desired = []
        for j in order:
            if len(desired) >= N:
                break
            if (j in vo and j not in pending) or can_buy(t, j):
                desired.append(j)
        dset = set(desired)
        navo = st['sc'] + sum(vo.values())
        tg = navo / N
        for j in list(vo):
            if j not in dset or tg <= 0:
                if can_sell(t, j):
                    sell(t, j, vo[j]); vo.pop(j)
                else:
                    pending.add(j)
        for j in list(vo):
            if j in pending:
                continue
            if vo[j] > (1 + MX.BAND) * tg and can_sell(t, j):
                vo[j] = sell(t, j, vo[j], frac=(vo[j] - tg) / vo[j])
                if vo[j] <= 0:
                    vo.pop(j)
        buys = []
        for j in desired:
            cu = vo.get(j, 0.0)
            if j in pending:
                continue
            if cu == 0.0 or cu < (1 - MX.BAND) * tg:
                if can_buy(t, j):
                    amt = min(tg - cu, cap * adv_row[j] if np.isfinite(adv_row[j]) else 0.0)
                    if amt > 0:
                        buys.append((j, amt))
        need = sum(a for _, a in buys) * (1 + 0.01 * cost_k)
        scale = min(1.0, max(0.0, st['sc']) / need) if need > 0 else 1.0
        for j, a in buys:
            val = buy(t, j, a * scale)
            if val > 0:
                vo[j] = vo.get(j, 0.0) + val

    def e_sell(t, x):
        c = max(efee * x, emin) + (etax + eslip) * x
        st['ev'] -= x; st['fc'] += x - c; st['ecost'] += c
        elog.append((t, -x, c))

    def e_buy(t, x):
        c = max(efee * x, emin) + eslip * x
        st['ev'] += x; st['fc'] -= x + c; st['ecost'] += c; st['ebuy'] += x
        elog.append((t, x, c))

    def align(t, vo, tgt, switch, quarterly):
        """開盤把子帳戶與 0050 對齊目標。switch＝目標剛改變（目標 0、或從 0 進場、或偏離 > 2% 才調；切換日無 2% 門檻以外的例外）。
        回傳 0050 是否仍待執行（停牌）。"""
        ws, we = tgt
        navo = st['fc'] + st['sc'] + sum(vo.values()) + st['ev']
        if navo <= 0:
            return False
        # (a) 子帳戶減碼
        Ssl = st['sc'] + sum(vo.values())
        if ws <= 0:
            for j in list(vo):
                if can_sell(t, j):
                    sell(t, j, vo[j]); vo.pop(j)
                else:
                    pending.add(j)
            st['fc'] += st['sc']; st['sc'] = 0.0
        elif Ssl - ws * navo > THR * navo:
            excess = Ssl - ws * navo
            mv = min(excess, max(0.0, st['sc'])); st['sc'] -= mv; st['fc'] += mv
            rem = excess - mv
            sv = sum(vo.values())
            if rem > 0 and sv > 0:
                frac = min(1.0, rem / sv)
                sc_b = st['sc']
                for j in list(vo):
                    if j in pending or not can_sell(t, j):
                        continue
                    vo[j] = sell(t, j, vo[j], frac=frac)
                    if vo[j] <= 0:
                        vo.pop(j)
                got = st['sc'] - sc_b; st['sc'] = sc_b; st['fc'] += got
        # (b) 0050 減碼（開盤）
        pend = False
        e_tgt = we * navo
        need_sell = (we <= 0 and st['ev'] > 0) or (st['ev'] - e_tgt > THR * navo)
        need_buy = (we > 0 and st['ev'] <= 0) or (e_tgt - st['ev'] > THR * navo)
        if (need_sell or need_buy) and not EOK[t]:
            pend = True
        elif need_sell:
            e_sell(t, st['ev'] if we <= 0 else st['ev'] - e_tgt)
        # (c) 買進：子帳戶補足、0050 加碼（自由現金不足時兩者等比例縮）
        Ssl = st['sc'] + sum(vo.values())
        s_need = 0.0
        if ws > 0:
            if len(vo) == 0 and Ssl < ws * navo:
                s_need = ws * navo - Ssl
            elif ws * navo - Ssl > THR * navo:
                s_need = ws * navo - Ssl
        e_need = (e_tgt - st['ev']) if (need_buy and not pend) else 0.0
        keep = max(0.0, 1.0 - ws - we) * navo
        avail = max(0.0, st['fc'] - keep)
        tot = s_need + e_need * (1 + efee + eslip)
        scale = min(1.0, avail / tot) if tot > 0 else 1.0
        if e_need > 0:
            x = min(e_need * scale, max(0.0, st['fc']) / (1 + eslip + efee) * (1 - 1e-12))
            if efee * x < emin:
                x = min(x, max(0.0, st['fc'] - emin) / (1 + eslip))
            if x > 0:
                e_buy(t, x)
        if s_need > 0:
            amt = min(s_need * scale, max(0.0, st['fc']))
            st['fc'] -= amt; st['sc'] += amt
            if len(vo) == 0:
                if not quarterly and last_k is not None and st['sc'] > 0:
                    km = int(np.searchsorted(sidx, t, side='left')) - 1
                    rebalance(t, vo, last_k, P['adv20'][km])
            else:
                sv = sum(vo.values())
                frac = amt / sv if sv > 0 else 0.0
                km = int(np.searchsorted(sidx, t, side='left')) - 1
                adv = P['adv20'][km]
                for j in list(vo):
                    if j in pending or not can_buy(t, j):
                        continue
                    a = min(frac * vo[j], cap * adv[j] if np.isfinite(adv[j]) else 0.0)
                    if a > 0:
                        vo[j] += buy(t, j, a)
        return pend

    for t in range(t0 + 1, Tn):
        c_prev = st['cost'] + st['ecost']; b_prev = st['buy'] + st['ebuy']
        # 1) 開盤估值
        vo = {}
        for j, v in pos.items():
            o = O[t, j]
            vo[j] = v * o / REF[t, j] if (np.isfinite(o) and o > 0 and np.isfinite(REF[t, j]) and REF[t, j] > 0) else v
        pos = {}
        if st['ev'] > 0:
            st['ev'] *= EO[t] / E[t - 1] if (np.isfinite(EO[t]) and np.isfinite(E[t - 1]) and E[t - 1] > 0 and EO[t] > 0) else 1.0
        # 2) 下市結清
        for j in list(vo):
            if t > last_has[j]:
                v = vo.pop(j)
                fee = max(minfee, v * feek); tax = v * taxk
                net = max(0.0, v - fee - tax); st['sc'] += net; st['cost'] += v - net
                epi[j][2] += net; e = epi.pop(j); trades.append((e[0], t, j, e[1], e[2]))
                pending.discard(j)
        # 3) 先前賣不掉的部位
        for j in list(pending):
            if j in vo and can_sell(t, j):
                sell(t, j, vo[j]); vo.pop(j); pending.discard(j)
            elif j not in vo:
                pending.discard(j)
        # 4a) 環境目標（前一日收盤環境）與開盤對齊
        g = int(reg[t - 1]); regv[t] = g
        new = W[g]
        switch = (cur is None) or (new != cur)
        quarterly = t in exec_of
        if switch:
            if cur is not None:
                swlog.append((t, cur, new, g))
            cur = new
        if switch or quarterly or e_pend:
            e_pend = align(t, vo, cur, switch, quarterly)
        dtype[t] = 1 if (switch and t > t0 + 1) else (2 if quarterly else 0)
        # 4b) 季換股（子帳戶內，MIX-02 原規則）
        if quarterly:
            k = exec_of[t]
            last_k = k
            if cur[0] > 0 and (st['sc'] + sum(vo.values())) > 0:
                rebalance(t, vo, k, P['adv20'][k])
        # 5) 收盤估值
        for j, v in vo.items():
            o = O[t, j]
            if np.isfinite(o) and o > 0 and has[t, j]:
                pos[j] = v * C[t, j] / o
            else:
                pos[j] = v * (1 + R[t, j]) if not (np.isfinite(o) and o > 0) else v
        if st['ev'] > 0:
            st['ev'] *= E[t] / EO[t] if (np.isfinite(E[t]) and np.isfinite(EO[t]) and EO[t] > 0) else 1.0
        if cur[0] <= 0 and st['sc'] != 0:          # 子帳戶目標 0：後來才賣掉的款項轉回自由現金
            st['fc'] += st['sc']; st['sc'] = 0.0
        # 6) 現金計息
        st['sc'] *= (1 + R1Y[t]); st['fc'] *= (1 + R1Y[t])
        sv = sum(pos.values())
        nav[t] = st['fc'] + st['sc'] + sv + st['ev']
        if nav[t] > 0:
            fr_s[t] = sv / nav[t]; fr_e[t] = st['ev'] / nav[t]; fr_sc[t] = st['sc'] / nav[t]; fr_fc[t] = st['fc'] / nav[t]
        costd[t] = st['cost'] + st['ecost'] - c_prev; buyd[t] = st['buy'] + st['ebuy'] - b_prev
    open_eps = [(e[0], Tn - 1, j, e[1], e[2] + pos.get(j, 0.0)) for j, e in epi.items()]
    tr = pd.DataFrame(trades + open_eps, columns=['t_in', 't_out', 'j', 'cost', 'proceeds'])
    tr['closed'] = [True] * len(trades) + [False] * len(open_eps)
    ix = IDX[t0:]
    ser = lambda a: pd.Series(a[t0:], index=ix)
    return dict(nav=ser(nav), frac=ser(fr_s), frac_e=ser(fr_e), frac_sc=ser(fr_sc), frac_fc=ser(fr_fc), reg=ser(regv),
                daytype=ser(dtype), trades=tr, elog=pd.DataFrame(elog, columns=['t', 'amount', 'cost']),
                swlog=pd.DataFrame(swlog, columns=['t', 'from', 'to', 'reg']),
                costd=ser(costd), buyd=ser(buyd), tot_cost=st['cost'] + st['ecost'], stock_cost=st['cost'], etf_cost=st['ecost'])


# ================================================================ 成績
def stats(nav, a, b, n_trials=None):
    return MX.stats(nav, a, b, n_trials)


def kchk(s, sb):
    return dict(K1=bool(s['sharpe'] > sb['sharpe']), K2=bool(s['mdd'] >= sb['mdd'] + 0.10), K3=bool(s['cagr'] >= sb['cagr'] - 0.05))


# ================================================================ 多頭判定落後（描述）
def bull_episodes(reg, t_from, code=BULL):
    """收盤判定的多頭段：連續 reg==code 的區間 [b, x)，b＝第一個判定為多頭的收盤日、x＝第一個判定為非多頭的收盤日（未結束＝None）。只取 b ≥ t_from。"""
    reg = np.asarray(reg); out = []; Tn = len(reg); t = t_from
    while t < Tn:
        if reg[t] == code and (t == 0 or reg[t - 1] != code or t == t_from):
            b = t
            while t < Tn and reg[t] == code:
                t += 1
            out.append((b, t if t < Tn else None))
        else:
            t += 1
    return out


def lag_by_episode(e, reg, t_from):
    """每段判定多頭：起漲點＝上一段多頭結束日（或 t_from）到 b 之間 e 最低的日子；進場落後＝b−起漲點（交易日，判定日；實際成交再 +1 日開盤）；
    錯過漲幅＝e[b]/e[低點]−1。出場：高點＝[b, x] 內 e 最高日；出場落後＝x−高點；回吐＝e[x]/e[高點]−1。"""
    e = np.asarray(e, float)
    eps = bull_episodes(reg, t_from)
    rows = []; prev_end = t_from
    for b, x in eps:
        lo = prev_end + int(np.argmin(e[prev_end:b + 1]))
        row = dict(b=b, x=x, trough=lo, entry_lag=b - lo, missed=e[b] / e[lo] - 1)
        if x is not None:
            pk = b + int(np.argmax(e[b:x + 1]))
            row.update(peak=pk, exit_lag=x - pk, giveback=e[x] / e[pk] - 1, dur=x - b, ep_ret=e[x] / e[b] - 1)
        else:
            row.update(peak=None, exit_lag=None, giveback=None, dur=len(e) - b, ep_ret=e[-1] / e[b] - 1)
        rows.append(row)
        prev_end = x if x is not None else len(e) - 1
    return pd.DataFrame(rows)


def zigzag(e, thr):
    """事後波段：反轉幅度 ≥ thr 才確認轉折。起點＝第一次出現 thr 漲（或跌）之前的最低（或最高）日。
    回傳 [(idx, 'T' 低點 或 'P' 高點)]，交替；最後一個極值若尚未被 thr 反轉確認，不列入。"""
    e = np.asarray(e, float)
    lo = hi = 0; start = None
    for t in range(1, len(e)):
        if e[t] < e[lo]:
            lo = t
        if e[t] > e[hi]:
            hi = t
        if e[t] >= e[lo] * (1 + thr):
            start, mode = lo, 'up'; break
        if e[t] <= e[hi] * (1 - thr):
            start, mode = hi, 'down'; break
    if start is None:
        return []
    piv = [(start, 'T' if mode == 'up' else 'P')]
    i_ext = start
    for t in range(start + 1, len(e)):
        if mode == 'up':
            if e[t] > e[i_ext]:
                i_ext = t
            elif e[t] <= e[i_ext] * (1 - thr):
                piv.append((i_ext, 'P')); mode = 'down'; i_ext = t
        else:
            if e[t] < e[i_ext]:
                i_ext = t
            elif e[t] >= e[i_ext] * (1 + thr):
                piv.append((i_ext, 'T')); mode = 'up'; i_ext = t
    return piv


def lag_by_swing(e, reg, t_from, thr=0.20):
    """事後 thr 波段（低點 T → 高點 P）：判定落後＝T 之後第一個判定多頭的收盤日 − T（若到 P 都沒判定＝未判定）；
    錯過漲幅、占整段漲幅比例（對數）；出場：P 當天若在多頭→ P 之後第一個非多頭日 − P（回吐）；P 當天已非多頭→ 負值（高點前已離場）。"""
    e = np.asarray(e, float); reg = np.asarray(reg)
    piv = [(i + t_from, k) for i, k in zigzag(e[t_from:], thr)]
    rows = []
    for a, b in zip(piv[:-1], piv[1:]):
        if a[1] != 'T' or b[1] != 'P':
            continue
        T_, P_ = a[0], b[0]
        rise = math.log(e[P_] / e[T_])
        d = next((t for t in range(T_, P_ + 1) if reg[t] == BULL), None)
        row = dict(trough=T_, peak=P_, rise=e[P_] / e[T_] - 1, detect=d,
                   entry_lag=(d - T_) if d is not None else None,
                   missed=(e[d] / e[T_] - 1) if d is not None else None,
                   missed_share=(math.log(e[d] / e[T_]) / rise) if d is not None and rise > 0 else None)
        if reg[P_] == BULL:
            x = next((t for t in range(P_, len(e)) if reg[t] != BULL), None)
            row.update(exit=x, exit_lag=(x - P_) if x is not None else None, giveback=(e[x] / e[P_] - 1) if x is not None else None)
        else:
            lb = next((t for t in range(P_, T_ - 1, -1) if reg[t] == BULL), None)
            x = lb + 1 if lb is not None else None
            row.update(exit=x, exit_lag=(x - P_) if x is not None else None, giveback=(e[x] / e[P_] - 1) if x is not None else None)
        rows.append(row)
    return pd.DataFrame(rows)


def summarize_lags(df, cols):
    out = {'n': int(len(df))}
    for c in cols:
        x = pd.to_numeric(df[c], errors='coerce').dropna() if c in df else pd.Series(dtype=float)
        out[c] = dict(n=int(len(x)), mean=float(x.mean()) if len(x) else None, median=float(x.median()) if len(x) else None)
    return out
