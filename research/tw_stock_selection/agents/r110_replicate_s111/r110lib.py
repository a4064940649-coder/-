#!/usr/bin/env python3
"""R110 獨立複製 S111（月初照試算名單提前買）。本檔獨立撰寫，未閱讀 agents/s111_preview_vs_signal/ 下任何 .py。
- load()／setup_official()：照 agents/r108_replicate_u2、r109_replicate_s108 的正式引擎載入法（五個開關全開），暫存改 scratchpad/r110。
- simulate_lot()：自 r109lib.simulate_lot 逐行複製（該函式已在 R109 step0 驗收與 s10lib.simulate_s10 20 條路徑逐筆相同），
  本處只用 lot='Z0'，用途是 2018-12-28 新起跑（S62/S108 慣例）；本檔 step0 再驗一次 start_t=None 時與正式引擎逐筆相同。
- trial_signal()：試算名單（本檔新寫）。試算日 d＝訊號列 k − kb；營收月＝在 d 已到可用日（av[m'] ≤ d）的最新月份 m'；
  在 d 列套現行選股規則（股池、SURGE 有值、季線上排序、前 10 名且 RET20>10%），出場旗標＝不在 d 列季線上 SURGE 前 20 名。
- augment()：把試算列插進正式訊號 S（sig／rank／X／info／sigrows），即「d 隔天開盤照試算買賣、k 隔天開盤照正式調整」，
  引擎本體不改（直接用正式 s10lib.simulate_s10 或本檔 simulate_lot）。
一律 python3 -I -B。"""
import sys, gc, math
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/r110/cache')
TMP.mkdir(parents=True, exist_ok=True)
SHIFTS = (0, 1, 2, 3)
MULTS = (0.8, 0.9, 1.0, 1.1, 1.2)
CAPS2015 = (6e5, 8e5, 1e6, 1.5e6, 2e6)
TARGET = dict(since2019=0.4886246519182116, full=0.3446294016617564, n_closed=381, paths_median=0.4641920784536262)
def setup_official():
    sys.path.insert(0, str(AG / 's19_xq_threshold'))
    import s19lib
    from s19lib import s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib
    for mod, attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                      (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
        setattr(mod, attr, TMP)
    return s19lib


def load():
    s19lib = setup_official()
    from s19lib import s4lib, stlib, cslib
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


def simulate_lot(P, S, univ, lot='Z0', start_t=None, sat_w=0.7, band=0.10, cost=None, block=None, capital=1e6, slots=10,
                 cap_pct=0.05, sweep_min=20000.0, min_frac=0.5, w2_minfrac=True, trim_lot=False, w2_denom='px'):
    s10lib, stlib, cslib = sys.modules['s10lib'], sys.modules['stlib'], sys.modules['cslib']
    assert lot in ('Z0', 'Z0all', 'W1', 'W2')
    FEE, TAX, MINFEE, TAX_ETF = stlib.FEE, stlib.TAX, stlib.MINFEE, stlib.TAX_ETF
    cost = cost or s10lib.COSTS['strict']; block = block or {}
    cm = cost['cmult']; xs = cost['xslip'] * cm; ox = cost['oddx'] * cm
    sig, rank, X = S['sig'], S['rank'], S['X']
    assert S.get('max_hold') is None
    sigrows = S['sigrows']
    exec_days = set(int(x['k']) + 1 for x in S['info'])
    T = P.T
    t0 = P.t0 if start_t is None else int(start_t)
    O, C, R, REF, AMT = P.O, P.CF, P.R, P.REF, P.AMT
    fee, tax, minfee = FEE * cm, TAX * cm, MINFEE * cm
    tick = cslib.tick; _fee = stlib._fee; etf_tick = stlib.etf_tick
    odd_t = int(np.searchsorted(P.IDX.values, np.datetime64(cslib.ODD_DATE), side='left'))
    whole = lot in ('W1', 'W2')
    if lot == 'Z0all':
        odd_t = 0
    elif whole:
        odd_t = T + 1          # 買進：全期只能整張
    sell_odd_t = int(np.searchsorted(P.IDX.values, np.datetime64(cslib.ODD_DATE), side='left'))
    if lot == 'Z0all':
        sell_odd_t = 0
    if trim_lot:
        sell_odd_t = T + 1
    cash = float(capital); v50 = 0.0; pos = {}
    B = (1.0 - sat_w) * capital
    nav = np.full(T, np.nan); nav[t0] = capital
    log = []
    st = dict(n_buy=0, blk_lot=0, blk_nocash=0, blk_min=0, blk_cap=0, blk_limup=0, blk_noopen=0, noslot=0, w2_up=0, w2_down=0,
              buy_val=0.0, maxw=0.0, maxw_date=None, maxw_code=None, odd_buys=0)

    def banned(j, t):
        for a, b in block.get(j, ()):
            if a <= t <= b:
                return True
        return False

    def e50_net(po):
        nonlocal cash, v50
        sl50 = 0.5 * cm * etf_tick(po) / po
        if cash < -1e-6 and v50 > 0:
            need = -cash
            x = min(v50, (need + minfee) / ((1 - sl50) * (1 - fee - TAX_ETF * cm)))
            for _ in range(3):
                g = x * (1 - sl50); f = max(minfee, g * fee); net = g - f - g * TAX_ETF * cm
                if net >= need or x >= v50:
                    break
                x = min(v50, x + (need - net) * 1.002)
            g = x * (1 - sl50); f = max(minfee, g * fee); net = g - f - g * TAX_ETF * cm
            v50 -= x; cash += net
        elif cash >= sweep_min:
            f = max(minfee, cash * fee)
            val = (cash - f) / (1 + sl50)
            v50 += val; cash = 0.0

    def eq_now(t):
        return cash + v50 + sum(p['v'] * (O[t, k] / REF[t, k] if np.isfinite(O[t, k]) and O[t, k] > 0 else 1.0) for k, p in pos.items())

    def rebalance(t):
        nonlocal cash, B
        eq = eq_now(t)
        if eq <= 0:
            return
        sv = eq - B
        dev = sv / eq - sat_w
        if abs(dev) <= band + 1e-12:
            return
        Bt = (1.0 - sat_w) * eq
        if dev < 0:
            B = Bt; return
        idle = cash + v50
        need = Bt - idle
        if need > 1e-6:
            vals = {}
            for k, p in pos.items():
                if p['flag']:
                    continue
                o = O[t, k]
                if not (np.isfinite(o) and o > 0) or o <= P.LIMDN[t, k] + 1e-9:
                    continue
                vals[k] = p['v'] * O[t, k] / REF[t, k]
            tv = sum(vals.values())
            if tv > 0:
                frac_all = min(1.0, need / tv)
                for k, vo in vals.items():
                    p = pos[k]; o = O[t, k]
                    sh = int(math.floor(p['sh'] * frac_all))
                    if t < sell_odd_t:
                        sh = (sh // 1000) * 1000
                    if cap_pct and np.isfinite(AMT[t, k]):
                        mx = int(cap_pct * AMT[t, k] / o)
                        if t < sell_odd_t:
                            mx = (mx // 1000) * 1000
                        sh = min(sh, mx)
                    if sh <= 0 or p['sh'] <= 0:
                        continue
                    frac = sh / p['sh']
                    sl = 0.5 * cm * float(tick(o)) / o + xs
                    if ox > 0 and t >= sell_odd_t:
                        sl += ox * (sh % 1000) / sh
                    gross = vo * frac * (1 - sl)
                    f = _fee(sh, gross / sh, fee, minfee); tx = gross * tax
                    cash += gross - f - tx
                    p['proc'] += gross - f - tx; p['v'] *= (1 - frac); p['sh'] -= sh
        B = min(Bt, cash + v50)

    def buys(t, cand, po):
        nonlocal cash
        free = slots - len(pos)
        if free <= 0 or not cand:
            return
        rk = rank[t - 1, cand]
        order = [cand[i] for i in np.lexsort((np.arange(len(cand)), -np.nan_to_num(rk, nan=-1e18)))]
        e50_liq = v50 * (1 - 0.5 * cm * etf_tick(po) / po) * (1 - fee - TAX_ETF * cm) - (minfee if v50 > 0 else 0.0)
        cash_s = cash
        e50_liq = max(e50_liq, 0.0)
        eq = eq_now(t)
        sv = max(eq - B, 0.0)
        u = sv / 10.0
        for j in order:
            target = u
            if free <= 0:
                st['noslot'] += 1; continue
            if banned(j, t):
                continue
            o = O[t, j]
            if not (np.isfinite(o) and o > 0):
                st['blk_noopen'] += 1; continue
            if o >= P.LIMUP[t, j] - 1e-9:
                st['blk_limup'] += 1; continue
            sl = 0.5 * cm * float(tick(o)) / o + xs
            px = o * (1 + sl)
            avail = max(cash_s, 0.0) + e50_liq
            if lot == 'W2':
                ts = target / (px * (1 + fee)) if w2_denom == 'px' else target / o   # 目標股數（'px'＝含滑價與手續費的成交價；'open'＝開盤價）
                sh = max(1000, int(math.floor(ts / 1000.0 + 0.5)) * 1000)
                st['w2_up' if sh > ts else 'w2_down'] += 1
                budget = target
            else:
                budget = min(target, avail)
                sh = int(budget / (px * (1 + fee) + (o * ox if t >= odd_t else 0.0)))
                if t < odd_t:
                    sh = (sh // 1000) * 1000
            if sh <= 0:
                st['blk_lot' if budget >= 0.5 * target else 'blk_nocash'] += 1
                continue
            if cap_pct and np.isfinite(AMT[t, j]):
                mx = int(cap_pct * AMT[t, j] / o)
                if t < odd_t:
                    mx = (mx // 1000) * 1000
                if sh > mx:
                    sh = mx; st['blk_cap'] += 1
                    if sh <= 0:
                        continue
            f = _fee(sh, px, fee, minfee); oc = (sh % 1000) * o * ox
            while sh > 0 and sh * px + f + oc > avail + 1e-6:
                sh -= 1000 if t < odd_t else 1
                f = _fee(sh, px, fee, minfee) if sh > 0 else 0.0; oc = (sh % 1000) * o * ox
            if sh <= 0:
                st['blk_nocash'] += 1
                continue
            mf = min_frac if (lot != 'W2' or w2_minfrac) else 0.0
            if mf > 0 and sh * o < mf * target:
                st['blk_min'] += 1
                continue
            cst = sh * px + f + oc
            if cash_s < cst:
                e50_liq -= (cst - max(cash_s, 0.0))
            cash -= cst; cash_s -= cst
            st['buy_val'] += sh * o; st['n_buy'] += 1
            if sh % 1000:
                st['odd_buys'] += 1
            pos[j] = dict(v=sh * o, sh=sh, sh0=sh, e=t, sig=t - 1, cost=cst, flag=False, why='', proc=0.0, new=True)
            free -= 1

    for t in range(t0 + 1, T):
        if v50 > 0:
            v50 *= P.E50O[t] / P.E50[t - 1]
        B *= P.E50O[t] / P.E50[t - 1]
        sold_today = set()
        for j in list(pos):
            p = pos[j]
            if P.MK[t, j] == 0 and not P.MK[t:, j].any():
                cash += p['v']
                log.append((j, p['sig'], p['e'], t, p['cost'], p['proc'] + p['v'], 'delist', p['sh0'])); del pos[j]; sold_today.add(j); continue
            if not p['flag']:
                continue
            o = O[t, j]
            if not (np.isfinite(o) and o > 0):
                continue
            if o <= P.LIMDN[t, j] + 1e-9:
                continue
            vopen = p['v'] * O[t, j] / REF[t, j]
            frac = 1.0
            if cap_pct and np.isfinite(AMT[t, j]) and vopen > cap_pct * AMT[t, j]:
                frac = cap_pct * AMT[t, j] / vopen
            sh = int(round(p['sh'] * frac))
            sl = 0.5 * cm * float(tick(o)) / o + xs
            if ox > 0 and sh > 0 and t >= sell_odd_t:
                sl += ox * (sh % 1000) / sh
            gross = vopen * frac * (1 - sl)
            f = _fee(max(sh, 1), gross / max(sh, 1), fee, minfee); tx = gross * tax
            cash += gross - f - tx; sold_today.add(j)
            if frac >= 1.0:
                log.append((j, p['sig'], p['e'], t, p['cost'], p['proc'] + gross - f - tx, p['why'], p['sh0'])); del pos[j]
            else:
                p['proc'] += gross - f - tx; p['v'] *= (1 - frac); p['sh'] = max(p['sh'] - sh, 0)
        if sat_w < 1.0 and t in exec_days:
            rebalance(t)
        cand = np.flatnonzero(sig[t - 1] & univ[t - 1])
        if len(cand):
            held = set(pos) | sold_today
            cand = [j for j in cand if j not in held]
        else:
            cand = []
        po_o = P.E50O_raw[t] if np.isfinite(P.E50O_raw[t]) and P.E50O_raw[t] > 0 else 100.0
        if cand:
            buys(t, cand, po_o)
        e50_net(po_o)
        v50 *= P.E50[t] / P.E50O[t]
        B *= P.E50[t] / P.E50O[t]
        for j, p in pos.items():
            if p['new']:
                p['v'] = p['v'] * (C[t, j] / O[t, j]); p['new'] = False
            else:
                p['v'] *= (1 + R[t, j])
        tot = 0.0
        is_sig = bool(sigrows[t])
        for j, p in pos.items():
            tot += p['v']
            if not p['flag'] and X[t, j]:
                p['flag'] = True; p['why'] = 'rule' if is_sig else 'ma_daily'
        nav[t] = cash + v50 + tot
        if pos and nav[t] > 0:
            jm = max(pos, key=lambda k: pos[k]['v']); w = pos[jm]['v'] / nav[t]
            if w > st['maxw']:
                st['maxw'] = float(w); st['maxw_date'] = str(P.IDX[t].date()); st['maxw_code'] = str(P.COLS[jm])
        idle_now = cash + v50
        if B > idle_now:
            B = max(idle_now, 0.0)
        if B < 0:
            B = 0.0
    for j, p in pos.items():
        log.append((j, p['sig'], p['e'], T - 1, p['cost'], p['proc'] + p['v'], 'open_end', p['sh0']))
    navs = pd.Series(nav[t0:T], index=P.IDX[t0:T])
    lg = pd.DataFrame(log, columns=['j', 'sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why', 'shares'])
    return navs, lg, st


def trial_rows(P, univ, RT, kb, shift=0, depth=10, mom_lo=0.10, nsel=10):
    """每個正式訊號列 k（與 make_signal_s10 同一套月份／列號）的試算列 d=k−kb：回傳 list of dict(k, d, m_off, m_trial, tgt, keep20, score)。"""
    cslib = sys.modules['cslib']
    S, av = RT['S'], RT['av']
    months = list(S.index)
    avs = np.array([av[m] for m in months])
    out = []
    for i, m in enumerate(months):
        k0 = av[m]
        if k0 >= P.T or k0 < 61:
            continue
        s0 = S.loc[m].to_numpy()
        if int((univ[k0] & np.isfinite(s0)).sum()) < 50:
            continue
        k = k0 + shift
        if k >= P.T:
            continue
        d = k - kb
        # d 時點已可用（av ≤ d）的最新營收月
        cand = [j for j in range(len(months)) if avs[j] <= d]
        if not cand:
            out.append(dict(k=k, d=d, m_off=str(m), m_trial=None, tgt=[], keep20=None, score=None)); continue
        jm = max(cand, key=lambda j: avs[j])
        mt = months[jm]
        s = S.loc[mt].to_numpy()
        s = cslib.ins15_mask_row(P, mt, d, s)
        if int((univ[d] & np.isfinite(s)).sum()) < 50:
            out.append(dict(k=k, d=d, m_off=str(m), m_trial=str(mt), tgt=[], keep20=None, score=None)); continue
        fin = univ[d] & np.isfinite(s)
        ok_ma = fin & P.F_MA60[d]
        o_ma = np.flatnonzero(ok_ma)[np.argsort(-s[ok_ma], kind='stable')]
        pool = o_ma[:depth]
        tgt = pool[P.RET20[d][pool] > mom_lo][:nsel]
        out.append(dict(k=k, d=d, m_off=str(m), m_trial=str(mt), tgt=[int(j) for j in tgt], keep20=[int(j) for j in o_ma[:20]], score=s))
    return out


def augment(P, S, TR, rebal='both'):
    """把試算列加進正式訊號。rebal：'both'＝d+1 與 k+1 都是換股日（拉回檢查兩次）；'trial'＝只 d+1；'official'＝只 k+1。"""
    S2 = dict(S)
    sig = S['sig'].copy(); rank = S['rank'].copy(); X = S['X'].copy(); sigrows = S['sigrows'].copy()
    info_off = list(S['info']); info_tr = []
    koff = set(int(x['k']) for x in S['info'])
    for r in TR:
        if r['keep20'] is None:
            continue
        d = r['d']
        assert d not in koff and r['k'] in koff and d >= 1
        assert not sig[d].any() and not X[d].any()
        tg = np.array(r['tgt'], dtype=int)
        sig[d, tg] = True; rank[d, tg] = r['score'][tg]
        X[d, :] = True; X[d, np.array(r['keep20'], dtype=int)] = False
        sigrows[d] = True
        info_tr.append(dict(month='trial', k=int(d), n_tgt=int(len(tg))))
    S2.update(sig=sig, rank=rank, X=X, sigrows=sigrows)
    S2['info'] = {'both': info_off + info_tr, 'trial': info_tr + [x for x in info_off if not any(abs(x['k'] - y['k']) <= 15 and y['k'] < x['k'] for y in info_tr)],
                  'official': info_off}[rebal]
    return S2
