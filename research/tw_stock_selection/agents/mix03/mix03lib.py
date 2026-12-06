#!/usr/bin/env python3
"""MIX-03 共用程式庫：多因子選股（MIX-02 凍結格）× 貨幣擇時（NEW-06 GAPUP）狀態條件組合。一律 python3 -I -B。
只讀既有檔；本檔不寫任何檔。不連網、不呼叫 git。規格全部在 PREREG.txt。
引用（逐字複製、不改）：mix02_mixlib_copy.py（＝agents/mix02/mixlib.py，sha256 e6b3687d…）、new06_mlib_copy.py（＝agents/new06/mlib.py，sha256 d4704d16…）。
單一帳戶三個部位：選股子帳戶（股票＋子帳戶現金，現金照 MIX-02 放一年期定存）、0050（含息收盤，照 NEW-06 成本）、自由現金（照 NEW-06 放一個月期定存）。"""
import sys, math
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mix02_mixlib_copy as MX  # noqa: E402
import new06_mlib_copy as GL    # noqa: E402

ANN = 245
CAPITAL = 1e7
THR = 0.02                     # 每月檢查：子帳戶或 0050 偏離目標 > 淨值 2% 才交易（目標 0 或從 0 進場不受此限）
SEL_SPEC = dict(facs='TMVG', cfg=dict(L=200, mom='M52', gr='GR'), N=10, reb='Q')     # MIX-02 凍結格 P_TMVG_L200_M52_N10Q
TRAIN, TUNE, OOS, FULL = MX.TRAIN, MX.TUNE, MX.OOS, MX.FULL
WF_YEARS = list(range(2012, 2027))
SWITCH_COST = 0.012

# 格：on／off 狀態下 (選股子帳戶權重 ws, 0050 權重 we)，其餘＝自由現金（定存）
CELLS = {
    'H_CASH': dict(on=(1.0, 0.0), off=(0.0, 0.0), sel=True),
    'H_E50':  dict(on=(1.0, 0.0), off=(0.0, 1.0), sel=True),
    'H_HALF': dict(on=(1.0, 0.0), off=(0.5, 0.0), sel=True),
    'H_E50H': dict(on=(1.0, 0.0), off=(0.0, 0.5), sel=True),
    'H_MIX':  dict(on=(0.5, 0.5), off=(0.0, 0.0), sel=True),
    'C_SEL':  dict(on=(1.0, 0.0), off=(1.0, 0.0), sel=False),
    'C_5050': dict(on=(0.5, 0.5), off=(0.5, 0.5), sel=False),
}
HYBRID = [k for k, v in CELLS.items() if v['sel']]
DESC_ENGINE_GAP = dict(on=(0.0, 1.0), off=(0.0, 0.0), sel=False)     # 引擎一致性描述（GAPUP 規則在本引擎的版本，不算格）


# ================================================================ 載入
def load_real():
    D = MX.load_real()
    IDX = D['IDX']
    e = GL.load_e50()
    D['E50_OK'] = np.asarray(IDX.isin(e.index))
    D['RATE1M'], _ = GL.load_deposit(IDX)
    D['MONEY'] = GL.read_money()
    D['GAPD'] = GL.load_real()          # NEW-06 原引擎資料（純 GAPUP 對照，原樣）
    return D


def make_synth(seed=5):
    D = MX.make_synth(seed=seed)
    IDX = D['IDX']
    ok = np.ones(len(IDX), bool)
    h = np.where((IDX >= '2025-06-11') & (IDX <= '2025-06-17'))[0]
    ok[h] = False
    D['E50_OK'] = ok
    g = GL.make_synth(seed=7, start='2003-07-01', end=str(MX.END.date()))
    D['MONEY'] = g['MONEY']
    D['RATE1M'] = np.full(len(IDX), (1.006) ** (1 / ANN) - 1)
    E = pd.Series(D['E50C'], index=IDX)[ok]
    D['GAPD'] = dict(IDX=E.index, E50=E.to_numpy(), RATE=np.full(len(E), (1.006) ** (1 / ANN) - 1), RATE_M=g['RATE_M'], MONEY=g['MONEY'], POL=g['POL'])
    return D


# ================================================================ GAPUP 訊號（市場日曆）
def gap_signal(D, money=None):
    """回傳 {x: 0/1}：x＝執行日（t0 與每月第 2 個交易日，市場日曆），值＝GAPUP 在場 1／離場 0（資料不足視為 1，同 NEW-06）。"""
    IDX = D['IDX']; money = D['MONEY'] if money is None else money
    t0 = int(np.searchsorted(IDX.values, np.datetime64(MX.T0)))
    ex = GL.exec_days(IDX, t0)
    mon = pd.PeriodIndex(IDX, freq='M')
    out = {}
    for x in ex:
        s = GL.money_signal(money, 'gapup', mon[x])
        out[int(x)] = 1 if (s is None or s == 1) else 0
    return out


def noisy_money(money, sigma, rng):
    m = money.copy()
    m['m1b_yoy'] = m['m1b_yoy'] + rng.normal(0.0, sigma, len(m))     # 等於每個資料月缺口加獨立 N(0,σ)
    return m


def sel_scores(P):
    return MX.composite(P, SEL_SPEC['facs'], SEL_SPEC['cfg'])


# ================================================================ 引擎
def simulate(D, P, scores, cell, sig, cost_k=1.0, capital=CAPITAL, ban=None):
    """單一帳戶模擬。sig：{x: 0/1}（x＝執行日）。
    時序：x 日收盤決定新目標 (ws, we)；x 日收盤賣 0050（若需減碼）；x+1 日開盤調整選股子帳戶（全出、進場、或等比例縮放）；x+1 日收盤買 0050（若需加碼）。
    選股子帳戶內部：季換股完全照 MIX-02 simulate（以子帳戶淨值為基準、曝險 1）。0050 停牌日（E50_OK=False）延到下一個有價日。"""
    IDX = D['IDX']; Tn = len(IDX)
    O, C, REF, R, has = D['O'], D['C'], D['REF'], D['R'], D['has']
    LU, LD = D['LIMUP'], D['LIMDN']
    R1Y, R1M = D['RATE'], D['RATE1M']
    E, EOK = D['E50C'], D['E50_OK']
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
    efee, emin, etax, eslip = GL.FEE * cost_k, GL.MINFEE * cost_k, GL.TAX_ETF * cost_k, GL.SLIP * cost_k
    N = SEL_SPEC['N']
    st = dict(fc=float(capital), sc=0.0, ev=0.0, cost=0.0, buy=0.0, ecost=0.0, ebuy=0.0)
    pos, epi, pending = {}, {}, set()
    nav = np.full(Tn, np.nan); nav[t0] = capital
    costd = np.zeros(Tn); buyd = np.zeros(Tn)
    fr_s = np.full(Tn, np.nan); fr_e = np.full(Tn, np.nan); fr_s[t0] = 0.0; fr_e[t0] = 0.0
    wstate = np.full(Tn, np.nan)
    trades = []; elog = []
    last_k = None
    tgt = None                 # 目前目標 (ws, we)
    cur_state = None
    stock_evt = {}             # t -> (ws, we)：開盤調整子帳戶
    e_sell = None; e_buy = None   # 0050 待執行：(最早日, 目標權重)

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
            cur = vo.get(j, 0.0)
            if j in pending:
                continue
            if cur == 0.0 or cur < (1 - MX.BAND) * tg:
                if can_buy(t, j):
                    amt = min(tg - cur, MX.CAP_PCT * adv_row[j] if np.isfinite(adv_row[j]) else 0.0)
                    if amt > 0:
                        buys.append((j, amt))
        need = sum(a for _, a in buys) * (1 + 0.01 * cost_k)
        scale = min(1.0, max(0.0, st['sc']) / need) if need > 0 else 1.0
        for j, a in buys:
            val = buy(t, j, a * scale)
            if val > 0:
                vo[j] = vo.get(j, 0.0) + val

    def e_trade(t, w_target):
        """0050 交易到 w_target×淨值（收盤價）。回傳是否已執行（停牌回傳 False）。"""
        if not EOK[t]:
            return False
        navc = st['fc'] + st['sc'] + sum(pos.values()) + st['ev']
        target = w_target * navc
        diff = target - st['ev']
        if diff < 0:
            x = -diff if w_target > 0 else st['ev']
            c = max(efee * x, emin) + (etax + eslip) * x
            st['ev'] -= x; st['fc'] += x - c; st['ecost'] += c
            elog.append((t, -x, c))
        elif diff > 0:
            ws_t = tgt[0] if tgt else 0.0
            dep = max(0.0, 1.0 - ws_t - w_target) * navc
            avail = max(0.0, st['fc'] - dep)
            x = min(diff, avail / (1 + efee + eslip))
            if efee * x < emin:
                x = min(diff, max(0.0, (avail - emin) / (1 + eslip)))
            if x > 0:
                c = max(efee * x, emin) + eslip * x
                st['ev'] += x; st['fc'] -= x + c; st['ecost'] += c; st['ebuy'] += x
                elog.append((t, x, c))
        return True

    if t0 in sig:                               # t0（2007-12-31）收盤初始決策：子帳戶 t0+1 開盤進場、0050 t0+1 收盤買
        cur_state = sig[t0]
        tgt = cell['on'] if cur_state == 1 else cell['off']
        stock_evt[t0 + 1] = tgt
        if tgt[1] > 0:
            e_buy = (t0 + 1, tgt[1])
        wstate[t0] = cur_state
    for t in range(t0 + 1, Tn):
        c_prev = st['cost'] + st['ecost']; b_prev = st['buy'] + st['ebuy']
        # 1) 開盤估值
        vo = {}
        for j, v in pos.items():
            o = O[t, j]
            vo[j] = v * o / REF[t, j] if (np.isfinite(o) and o > 0 and np.isfinite(REF[t, j]) and REF[t, j] > 0) else v
        pos = {}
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
        # 4a) GAPUP 開盤調整選股子帳戶（x+1 日）
        if t in stock_evt:
            ws, we = stock_evt.pop(t)
            navo = st['fc'] + st['sc'] + sum(vo.values()) + st['ev']
            Ssl = st['sc'] + sum(vo.values())
            Sst = ws * navo
            if ws <= 0:
                for j in list(vo):
                    if can_sell(t, j):
                        sell(t, j, vo[j]); vo.pop(j)
                    else:
                        pending.add(j)
                st['fc'] += st['sc']; st['sc'] = 0.0
            elif len(vo) == 0:
                dep = max(0.0, 1.0 - ws - we) * navo
                ebuy_need = max(0.0, we * navo - st['ev'])
                amt = min(max(0.0, Sst - Ssl), max(0.0, st['fc'] - dep - ebuy_need))
                st['fc'] -= amt; st['sc'] += amt
                if last_k is not None and st['sc'] > 0:
                    km = int(np.searchsorted(sidx, t, side='left')) - 1
                    rebalance(t, vo, last_k, P['adv20'][km])
            elif abs(Sst - Ssl) > THR * navo:
                if Sst < Ssl:
                    frac = (Ssl - Sst) / Ssl
                    for j in list(vo):
                        if j in pending or not can_sell(t, j):
                            continue
                        vo[j] = sell(t, j, vo[j], frac=frac)
                        if vo[j] <= 0:
                            vo.pop(j)
                    mv = min(Ssl - Sst, st['sc'])
                    st['sc'] -= mv; st['fc'] += mv
                else:
                    dep = max(0.0, 1.0 - ws - we) * navo
                    ebuy_need = max(0.0, we * navo - st['ev'])
                    amt = min(Sst - Ssl, max(0.0, st['fc'] - dep - ebuy_need))
                    if amt > 0:
                        frac = amt / Ssl
                        st['fc'] -= amt; st['sc'] += amt
                        km = int(np.searchsorted(sidx, t, side='left')) - 1
                        adv = P['adv20'][km]
                        for j in list(vo):
                            if j in pending or not can_buy(t, j):
                                continue
                            a = min(frac * vo[j], MX.CAP_PCT * adv[j] if np.isfinite(adv[j]) else 0.0)
                            if a > 0:
                                vo[j] += buy(t, j, a)
        # 4b) 季換股（子帳戶內，MIX-02 原規則）
        if t in exec_of:
            k = exec_of[t]
            last_k = k
            if tgt is not None and tgt[0] > 0 and (st['sc'] + sum(vo.values())) > 0:
                rebalance(t, vo, k, P['adv20'][k])
        # 5) 收盤估值
        for j, v in vo.items():
            o = O[t, j]
            if np.isfinite(o) and o > 0 and has[t, j]:
                pos[j] = v * C[t, j] / o
            else:
                pos[j] = v * (1 + R[t, j]) if not (np.isfinite(o) and o > 0) else v
        if st['ev'] > 0:
            st['ev'] *= E[t] / E[t - 1] if (np.isfinite(E[t]) and np.isfinite(E[t - 1]) and E[t - 1] > 0) else 1.0
        if tgt is not None and tgt[0] <= 0 and st['sc'] != 0:     # 子帳戶目標 0：賣不掉後來才賣出的款項轉回自由現金
            st['fc'] += st['sc']; st['sc'] = 0.0
        # 6) 收盤：0050 待執行單；GAPUP 執行日決策
        if e_sell is not None and t >= e_sell[0]:
            if e_trade(t, e_sell[1]):
                e_sell = None
        if e_buy is not None and t >= e_buy[0]:
            if e_trade(t, e_buy[1]):
                e_buy = None
        if t in sig:
            stt = sig[t]
            new = cell['on'] if stt == 1 else cell['off']
            cur_state = stt
            tgt = new
            e_sell = None; e_buy = None
            ws, we = new
            if t + 1 < Tn:
                stock_evt[t + 1] = (ws, we)
            navc = st['fc'] + st['sc'] + sum(pos.values()) + st['ev']
            if (we <= 0 and st['ev'] > 0) or (st['ev'] - we * navc > THR * navc):
                if e_trade(t, we):
                    e_sell = None
                else:
                    e_sell = (t, we)
            if (we > 0 and st['ev'] <= 0) or (we * navc - st['ev'] > THR * navc):
                e_buy = (t + 1, we)
        # 7) 現金計息
        st['sc'] *= (1 + R1Y[t]); st['fc'] *= (1 + R1M[t])
        sv = sum(pos.values())
        nav[t] = st['fc'] + st['sc'] + sv + st['ev']
        fr_s[t] = sv / nav[t] if nav[t] > 0 else 0.0
        fr_e[t] = st['ev'] / nav[t] if nav[t] > 0 else 0.0
        wstate[t] = np.nan if cur_state is None else cur_state
        costd[t] = st['cost'] + st['ecost'] - c_prev; buyd[t] = st['buy'] + st['ebuy'] - b_prev
    open_eps = [(e[0], Tn - 1, j, e[1], e[2] + pos.get(j, 0.0)) for j, e in epi.items()]
    tr = pd.DataFrame(trades + open_eps, columns=['t_in', 't_out', 'j', 'cost', 'proceeds'])
    tr['closed'] = [True] * len(trades) + [False] * len(open_eps)
    ix = IDX[t0:]
    return dict(nav=pd.Series(nav[t0:], index=ix), frac=pd.Series(fr_s[t0:], index=ix), frac_e=pd.Series(fr_e[t0:], index=ix),
                state=pd.Series(wstate[t0:], index=ix), trades=tr, elog=pd.DataFrame(elog, columns=['t', 'amount', 'cost']),
                costd=pd.Series(costd[t0:], index=ix), buyd=pd.Series(buyd[t0:], index=ix),
                tot_cost=st['cost'] + st['ecost'], stock_cost=st['cost'], etf_cost=st['ecost'], tot_buy=st['buy'] + st['ebuy'])


# ================================================================ 成績
def stats(nav, a, b, n_trials=None):
    return MX.stats(nav, a, b, n_trials)


def kchk(s, sb):
    return dict(K1=bool(s['sharpe'] > sb['sharpe']), K2=bool(s['mdd'] >= sb['mdd'] + 0.10), K3=bool(s['cagr'] >= sb['cagr'] - 0.05))
