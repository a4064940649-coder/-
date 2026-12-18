#!/usr/bin/env python3
"""REP-MON-GOV07 第三步：確認題（10 年、只算統計關、k＝1）與 S69 十年計畫並行的交互作用，獨立重算 MON_REVIEW 條件 ④ 4.1 的表。
描述性模擬；試驗數 +0。未讀 agents/mon_gov07/ 的程式。界線取自 s69_forward_validation_plan/PLAN_FROZEN.json（唯讀）。
兩種時間對應：
  'cal'＝日曆版：一條路徑涵蓋 2026-11-12～2037-01-30（S69 起算日到確認題評估日），交易日等距對到日曆日；
         S69 用日曆月（2026-11～2036-10 共 120 個月），確認題用最後 2,455 日（2027-02-01 起）。
  'eq' ＝等長近似（MON 文字所述：月以等長區間近似、兩題同起點）：月＝21 交易日，120 個月＝2,520 日；確認題用前 2,455 日。
用法：python3 -B rep_s69.py
"""
import json, math, datetime, time
from pathlib import Path
from multiprocessing import Pool
import numpy as np
import rep_sim as R

H = Path(__file__).resolve().parent
ROOT = H.parents[1]
SEED = 7130520
NSIM = 40000
BATCH = 2500
PLAN = json.load(open(ROOT / 'agents/s69_forward_validation_plan/PLAN_FROZEN.json', encoding='utf-8'))
LOOKS = PLAN['looks']
EFF = np.array([l['efficacy_t_min'] for l in LOOKS]); FUT = np.array([l['futility_t3_max'] for l in LOOKS])
PRAG = np.array([l['pragmatic_stop_if_m_lt0'] for l in LOOKS]); NM = np.array([l['n_months'] for l in LOOKS])
D1 = PLAN['delta1_pp'] / 1200.0
T_CONF = 2455


def layout(mode):
    if mode == 'eq':
        T = 2520
        me = np.arange(0, T + 1, 21)                    # 121 個月底位置（含基期）
        return T, me, slice(0, T_CONF)
    base = datetime.date(2026, 11, 11); cbase = datetime.date(2027, 1, 29); end = datetime.date(2037, 1, 30)
    pre = int(round((cbase - base).days / 365.25 * R.ANN_D))            # S69 起算到確認題基期的交易日數（約 53）
    T = pre + T_CONF
    # 前段與後段各自等距對到日曆日，使確認題基期剛好落在 2027-01-29
    ds = [base + datetime.timedelta(days=int(math.floor(i * (cbase - base).days / pre + 1e-9))) for i in range(pre + 1)]
    ds += [cbase + datetime.timedelta(days=int(math.floor(i * (end - cbase).days / T_CONF + 1e-9))) for i in range(1, T_CONF + 1)]
    ym = np.array([d.year * 12 + d.month for d in ds])
    me_all = np.r_[0, np.nonzero(np.diff(ym))[0]]       # 基期＋各完整月的月底位置（最後一個月 2037-01 不需要）
    me = me_all[:121]                                   # 2026-11～2036-10
    assert len(me) == 121 and ds[me[120]].strftime('%Y-%m') == '2036-10' and ds[me[1]].strftime('%Y-%m') == '2026-11'
    return T, me, slice(pre, T)


def run_cell(args):
    ver, scen, mode, b, cell_no = args
    X, info = R.build_pool(ver, scen)
    P = len(X); T, me, csl = layout(mode)
    rng = np.random.default_rng(np.random.SeedSequence([SEED, cell_no]))
    zc = R.KZ['k1']
    cnt = dict(conf=0, eff=0, eff_before10=0, eff_nonbinding=0, stop_before10=0, stop_formal_before10=0, stop_any=0, owner10=0,
               union=0, union_nb=0, conf_and_eff_before10=0, conf_and_stop_before10=0, conf_k6=0)
    first_eff_look = np.zeros(11, np.int64); done = 0
    while done < NSIM:
        n = min(BATCH, NSIM - done)
        Xp = X[R.boot_idx(rng, n, P, T, b)]
        smin, _, _, _ = R.stat_min(Xp[:, csl, 2:], T_CONF)
        conf = smin >= zc
        rs = Xp[:, :, 0]; r0 = rs - Xp[:, :, 2]
        ns = np.concatenate([np.ones((n, 1)), np.cumprod(1 + rs, 1)], 1)[:, me]
        nb = np.concatenate([np.ones((n, 1)), np.cumprod(1 + r0, 1)], 1)[:, me]
        x = (ns[:, 1:] / ns[:, :-1] - 1) - (nb[:, 1:] / nb[:, :-1] - 1)          # n×120 月超額
        state = np.zeros(n, np.int8)        # 0 未定 1 有效 2 正式無效 3 務實停用 4 第10年停用 5 第10年擁有者決定
        dec_look = np.zeros(n, np.int8); eff_nb = np.zeros(n, bool)
        for k in range(10):
            xs = x[:, :NM[k]]; mu = xs.mean(1); se = xs.std(1, ddof=1) / math.sqrt(NM[k])
            t = mu / se; t3 = (mu - D1) / se
            eff_nb |= t >= EFF[k]
            und = state == 0
            e = und & (t >= EFF[k]); f = und & ~e & (t3 <= FUT[k]); p = und & ~e & ~f & (mu < 0) & bool(PRAG[k])
            state[e] = 1; state[f] = 2; state[p] = 3
            if k == 9:
                und = state == 0
                state[und & (mu >= D1)] = 5; state[und & (mu < D1)] = 4
            dec_look[(dec_look == 0) & (state != 0)] = k + 1
        eff = state == 1; stopb = ((state == 2) | (state == 3)) & (dec_look <= 9)
        cnt['conf'] += int(conf.sum()); cnt['eff'] += int(eff.sum()); cnt['eff_before10'] += int((eff & (dec_look <= 9)).sum())
        cnt['eff_nonbinding'] += int(eff_nb.sum()); cnt['stop_before10'] += int(stopb.sum())
        cnt['stop_formal_before10'] += int(((state == 2) & (dec_look <= 9)).sum())
        cnt['stop_any'] += int(np.isin(state, [2, 3, 4]).sum()); cnt['owner10'] += int((state == 5).sum())
        cnt['union'] += int((conf | eff).sum()); cnt['union_nb'] += int((conf | eff_nb).sum())
        cnt['conf_and_eff_before10'] += int((conf & eff & (dec_look <= 9)).sum()); cnt['conf_and_stop_before10'] += int((conf & stopb).sum())
        cnt['conf_k6'] += int((smin >= R.KZ['k6']).sum())
        first_eff_look += np.bincount(dec_look[eff], minlength=11)
        done += n
    return {'ver': ver, 'scen': scen, 'mode': mode, 'block': b, 'T': T, 'nsim': NSIM, 'pool': info,
            **{k: v / NSIM for k, v in cnt.items()}, 'first_eff_look_share': (first_eff_look / NSIM).tolist()}


if __name__ == '__main__':
    cells = []; no = 0
    for ver in ['V_BRIDGE', 'V_MASK']:
        for sc in ['N0_full', 'N0_late', 'I_early', 'I_full', 'I_late', 'II_full']:
            for mode in ['cal', 'eq']:
                cells.append((ver, sc, mode, 21, no)); no += 1
    t0 = time.time(); res = []
    with Pool(1) as p:
        for r in p.imap(run_cell, cells):
            res.append(r)
            print(f"{time.time() - t0:6.0f}s {r['ver']} {r['scen']} {r['mode']} conf {r['conf']:.3f} eff {r['eff']:.3f} eff<10 {r['eff_before10']:.3f} stop<10 {r['stop_before10']:.3f} union {r['union']:.3f}", flush=True)
    json.dump({'seed': SEED, 'nsim': NSIM, 'cells': res}, open(H / 'rep_s69_results.json', 'w'), ensure_ascii=False)
