#!/usr/bin/env python3
"""N07 F-CAP 容量關卡（PREREG.txt 第十節；第二階段可行性，不算任何報酬）。
只在訓練窗（2016-01-29～2021-12-30）的建籃執行日計算整股可建比例＝實買金額÷目標金額。
目標金額＝該路徑（資金、位移 0）E0 在執行日 e 收盤的 0050 部位金額（nav×(1−stockfrac)）×0.5；每檔目標＝÷5（PREREG 4.4）。
建籃規則照 PREREG 4.2～4.4：形成日 t＝e−1；合格＝UA[t] ∧ V60[t]≥3,000 萬 ∧ ≥253 根日 K ∧ G[t]、G[t−21]、G[t−252] 有值 ∧ 不在同路徑 E0 於 t 收盤後的衛星持股；
  合格 <20 → 不建籃（只計次）；取分數最低 5 檔（同分依代號）；e 收盤無成交或收盤 ≥ 漲停 → 該檔 0；張數＝floor(每檔目標÷(收盤×1000))，且 ≤ 當日成交值 5%。
輸出只有各格、各路徑的可建比例統計（中位數、最小值、建籃次數）；不印、不寫任何代號、名單、日期或報酬。
中間檔（面板快取）一律 scratchpad/n07/fcap，結束由呼叫者刪除。用法：python3 -I -B fcap.py <輸出.json>"""
import sys, json, time, gc, hashlib, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(AG / 's140_sbl_signal'))
import s140lib as B                                         # noqa: E402
from s140lib import s19lib, s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib   # noqa: E402
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/n07/fcap')
TMP = SCR / 'cache'
TMP.mkdir(parents=True, exist_ok=True)
for _mod, _attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                    (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
    setattr(_mod, _attr, TMP)                               # 不與 S140、N04、N06、確認題共用快取

TAIEX = AG / 'integrate_o6' / 'data' / 'taiex_twii.csv'
TAIEX_SHA = '648adb5c8c60cf20615403f38659d4d59d8cc6e51bfd3280a3d9199a15c10b20'
LT_RES = AG / 'long_timing' / 'results.json'                # K4：只取 main.D_MA200B.events 的日期與方向
K, HALF, V60_MIN, POOL_MIN, GATE = 5, 0.5, 3e7, 20, 0.60
CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6)
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)


def taiex_state():
    """D_MA200B（LONG-TIMING PREREG 第三節 S3；與 N04 實作逐行相同）。"""
    assert hashlib.sha256(TAIEX.read_bytes()).hexdigest() == TAIEX_SHA
    t = pd.read_csv(TAIEX, parse_dates=['date']).sort_values('date')
    t = t[t.date != '2026-09-20'].reset_index(drop=True)
    c = t.close.to_numpy(float)
    ma = pd.Series(c).rolling(200).mean().to_numpy()
    st = np.zeros(len(c), dtype=bool); first = int(np.argmax(~np.isnan(ma)))
    s = bool(c[first] >= ma[first])
    for i in range(first, len(c)):
        if s and c[i] < ma[i] * 0.98:
            s = False
        elif (not s) and c[i] > ma[i] * 1.02:
            s = True
        st[i] = s
    return pd.DatetimeIndex(t.date), st


def target_on(IDX, tdates, tstate):
    pos = np.searchsorted(tdates.values, pd.DatetimeIndex(IDX).values, side='left') - 1
    return np.where(pos >= 0, tstate[np.clip(pos, 0, None)], False).astype(bool)


def k4(tdates, tstate):
    ev_lt = [(e['date'], e['dir']) for e in json.loads(LT_RES.read_text())['main']['D_MA200B']['events']]
    ds = tdates.strftime('%Y-%m-%d').values
    tgt = np.r_[False, tstate[:-1]]
    i0 = int(np.searchsorted(ds, '2008-01-02'))
    ev = [(ds[i], 'entry' if tgt[i] else 'exit') for i in range(i0 + 1, len(ds)) if tgt[i] != tgt[i - 1]]
    return dict(n_ours=len(ev), n_long_timing=len(ev_lt), identical=bool(ev == ev_lt))


def main(out):
    t0 = time.time()
    P, UA, UT, RT = B.load()
    idx = pd.DatetimeIndex(P.IDX)
    lastb = lambda d: int(np.flatnonzero(idx < pd.Timestamp(d))[-1])
    TA, TB = lastb('2016-02-01'), lastb('2022-01-01')
    tdates, tstate = taiex_state()
    chk = k4(tdates, tstate)
    assert chk['identical'], 'K4 不符'
    ON = target_on(P.IDX, tdates, tstate)
    ym = idx.to_period('M'); month_end = np.r_[ym[1:] != ym[:-1], True]
    # 建籃執行日 e（訓練窗內）：t＝e−1；on→off 或 off 期間月底重建
    EX = [e for e in range(TA + 1, TB + 1) if (not ON[e]) and (ON[e - 1] or month_end[e - 1])]
    # 合格與分數（只用 ≤ t 的資料）
    C, G, AMT, LIMUP = P.C, P.G, P.AMT, P.LIMUP
    has = np.isfinite(C) & (C > 0)
    nbar = np.cumsum(P.MK > 0, axis=0)
    elig_base = {}
    score = {'CT12_HALF': {}, 'CT1_HALF': {}}
    for e in EX:
        t = e - 1
        ok = UA[t] & (P.V60s[t] >= V60_MIN) & (nbar[t] >= 253)
        g0, g21, g252 = G[t], G[t - 21], G[t - 252]
        ok &= np.isfinite(g0) & np.isfinite(g21) & np.isfinite(g252) & (g21 > 0) & (g252 > 0)
        elig_base[e] = ok
        score['CT12_HALF'][e] = g21 / g252 - 1
        score['CT1_HALF'][e] = g0 / g21 - 1
    print('載入與訊號', f'{time.time()-t0:.0f}s', rss(), 'MB', 'K4', chk['identical'], '訓練窗建籃次數', len(EX), flush=True)

    S0 = s10lib.make_signal_s10(P, UT, RT, shift=0)
    res = dict(k4=chk, n_exec_days_train=len(EX), gate=f'主跑（100 萬、位移 0）兩格的中位數都 ≥ {GATE:.0%}', paths={})
    order = np.argsort(np.array([str(c) for c in P.COLS]), kind='stable')       # 同分依代號
    for cap in CAPS:
        nav, lg, st = B.sim(P, S0, UT, cap=cap)
        navf = nav.reindex(idx).to_numpy(); sf = st['stockfrac'].reindex(idx).to_numpy()
        if cap == 1e6:                                        # K1 型驗收：E0 主跑與正式數字逐位相符（只記布林值，不輸出數字）
            D0, DE = P.IDX[P.t0], P.IDX[-1]; D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
            T_ = B.TARGET
            res['e0_main_matches_official'] = bool(abs(stlib.cagr(nav, D19, DE) - T_['since2019']) < 1e-9 and abs(stlib.cagr(nav, D0, DE) - T_['full']) < 1e-9
                and abs(stlib.maxdd(nav, D0, DE) - T_['maxdd']) < 1e-9 and int((lg['why'] != 'open_end').sum()) == T_['n_closed'] and int(len(lg)) == T_['n_all'])
            assert res['e0_main_matches_official'], 'E0 主跑與正式數字不符'
        held_by_t = {}
        if len(lg):
            ent, ext, jj, why = lg['ent_t'].to_numpy(), lg['exit_t'].to_numpy(), lg['j'].to_numpy(), lg['why'].to_numpy()
        for e in EX:
            t = e - 1
            m = (ent <= t) & ((ext > t) | (why == 'open_end'))
            held_by_t[e] = set(int(x) for x in jj[m])
        pr = {}
        for cell in ('CT12_HALF', 'CT1_HALF'):
            ratios, n_small = [], 0
            for e in EX:
                ok = elig_base[e].copy()
                for j in held_by_t[e]:
                    ok[j] = False
                if int(ok.sum()) < POOL_MIN:
                    n_small += 1; continue
                s = score[cell][e]
                cand = order[ok[order]]
                cand = cand[np.argsort(s[cand], kind='stable')][:K]
                tgt_total = HALF * navf[e] * (1.0 - sf[e])
                per = tgt_total / K
                bought = 0.0
                for j in cand:
                    c = C[e, j]
                    if not (has[e, j] and c < LIMUP[e, j] - 1e-9):
                        continue
                    lots = int(np.floor(per / (c * 1000.0)))
                    lots = min(lots, int(np.floor(0.05 * AMT[e, j] / (c * 1000.0)))) if np.isfinite(AMT[e, j]) else 0
                    bought += max(lots, 0) * c * 1000.0
                ratios.append(bought / tgt_total if tgt_total > 0 else 0.0)
            r = np.array(ratios)
            pr[cell] = dict(n_builds=int(len(r)), n_skipped_pool_lt20=n_small, median=float(np.median(r)) if len(r) else None,
                            min=float(r.min()) if len(r) else None, share_ge_60=float((r >= GATE).mean()) if len(r) else None)
        res['paths'][f'{int(cap/1e4)}萬|+0'] = pr
        del nav, lg, st; gc.collect()
        print('資金', int(cap), f'{time.time()-t0:.0f}s', rss(), 'MB', flush=True)
    main_p = res['paths']['100萬|+0']
    res['pass'] = {c: bool(main_p[c]['median'] is not None and main_p[c]['median'] >= GATE) for c in ('CT12_HALF', 'CT1_HALF')}
    res['peak_rss_mb'] = rss(); res['seconds'] = round(time.time() - t0)
    json.dump(res, open(out, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main(sys.argv[1])
