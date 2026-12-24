#!/usr/bin/env python3
"""N07b 乾跑驗收 K1～K8（PREREG 第九節；看任何本題格子報酬前；只印布林值與計數，不印報酬）。
  python3 -I -B k_checks.py          真實面板（訓練窗版 RealEnv：D_MA200B 截到訓練窗結束）；輸出 scratchpad/n07b/k_checks/K_CHECKS.json
  python3 -I -B k_checks.py --dry    合成資料（DryEnv）；只測程式路徑
真實版須在 F-CAP 定出 C* 之後、train.py 之前，由總監通知才跑（今天不跑）。任何一項不符 → 停止、回報總監。"""
import sys, json, argparse, copy
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import n07blib as L                                          # noqa: E402
import fcaplib as FL                                          # noqa: E402


def k2b(env, mix):
    """K2b：以交易表重放籃內持股，重算籃子日報酬，與混合指數內的籃子成分逐日相差 < 1e-12；每次實買金額 ≤ 本格 0050 部位×0.5。"""
    R = env.A['R']; T = len(env.A['E50'])
    by_t = {}
    for tr in mix['trades']:
        by_t.setdefault(tr['t'], []).append(tr)
    h, worst = {}, 0.0
    delist = env.A['last_listed']
    for t in range(int(env.A['t0']) + 1, T):
        if h:
            tot = sum(h.values())
            br = sum(v * (1 + R[t, j]) for j, v in h.items()) / tot - 1
            if np.isfinite(mix['bret'][t]):
                worst = max(worst, abs(br - mix['bret'][t]))
            h = {j: v * (1 + R[t, j]) for j, v in h.items()}
        for j in [j for j in h if t > delist[j]]:
            h.pop(j)
        for tr in by_t.get(t, []):
            if tr['side'] == 'buy':
                h[tr['j']] = h.get(tr['j'], 0.0) + tr['idx_amt']
            else:
                h[tr['j']] = h.get(tr['j'], 0.0) - tr['idx_amt']
                if h[tr['j']] <= 1e-12 * max(1.0, abs(tr['idx_amt'])):
                    h.pop(tr['j'])
    cap_ok = all(b['bought'] <= b['cap_amt'] + 1e-6 for b in mix['builds'] if not b['skipped'])
    return dict(max_abs_diff=float(worst), ok=bool(worst < 1e-12 and cap_ok), cap_ok=bool(cap_ok))


def run(env, cstar, dry):
    out = {}
    P = getattr(env, 'P', None)
    cap0 = float(cstar)
    # K1：籃子比例≡0（合格清單全空）→ 混合指數為 identity，淨值與 E0 逐位相同
    nav_e0, lg_e0, _ = env.e0(0, 1e6)
    nav_k1 = env.cell('CT12_HALF', 0, 1e6, max_pass=1) if dry else None
    if not dry:
        saved = env.eligible_sorted
        env.eligible_sorted = lambda e, held, kind: None
        nav1, lg1, _, mix1, _ = env.cell('CT12_HALF', 0, 1e6, max_pass=1)
        env.eligible_sorted = saved
        out['K1'] = bool(mix1.get('identity') and nav1.equals(nav_e0) and len(lg1) == len(lg_e0))
        T_ = env.N4.TARGET; D0, DE = P.IDX[P.t0], P.IDX[-1]; D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
        out['K1_e0_five_stats'] = bool(abs(env.stlib.cagr(nav_e0, D19, DE) - T_['since2019']) < 1e-9 and abs(env.stlib.cagr(nav_e0, D0, DE) - T_['full']) < 1e-9
                                       and abs(env.stlib.maxdd(nav_e0, D0, DE) - T_['maxdd']) < 1e-9 and int((lg_e0['why'] != 'open_end').sum()) == T_['n_closed']
                                       and int(len(lg_e0)) == T_['n_all'])
        # K1b：C* 時 E0、CUR 只做結構檢查
        n_e, l_e, _ = env.e0(0, cap0); n_c, l_c, _ = env.cur(cap0)
        out['K1b'] = bool(len(l_e) > 0 and n_e.notna().all() and n_c.notna().all())
    else:
        out['K1'] = out['K1_e0_five_stats'] = out['K1b'] = 'dry'
    # K2：籃子≡0050、成本不換 → 混合指數與 0050 原陣列一致（容差見 TRAIN_QUESTIONS Q9）
    A2 = dict(env.A)
    A2['R'] = np.tile((np.r_[0.0, env.A['E50'][1:] / env.A['E50'][:-1] - 1])[:, None], (1, env.A['R'].shape[1]))
    A2['AOR'] = np.tile((np.r_[1.0, env.A['E50O'][1:] / env.A['E50'][:-1]])[:, None], (1, env.A['R'].shape[1]))
    ref, held = env.ref_info(0, cap0, False)
    lists = {e: env.eligible_sorted(e, held[e], 'CT12_HALF') for e, a in env.sched.items() if a[0] == 'build'}
    mixk2 = L.build_basket_mix(A2, env.sched, lambda e: lists.get(e), ref, ref, cm=0.0, t_end=env.t_end)
    rel = np.nanmax(np.abs(mixk2['E50'][env.A['t0']:] / env.A['E50'][env.A['t0']:] - 1))
    out['K2_max_rel_diff'] = float(rel); out['K2'] = bool(rel < 1e-10)
    # K2b
    _, _, _, mixc, conv = env.cell('CT12_HALF', 0, cap0)
    out['K2b'] = k2b(env, mixc); out['convergence_last_gap'] = float(conv[-1]); out['n_pass'] = len(conv)
    # K3：替換期間 SURGE 名單不變
    if not dry:
        sig0 = env.signal(0)['sig'].copy()
        env.cell('CT1_HALF', 0, cap0, max_pass=1)
        out['K3'] = bool(np.array_equal(sig0, env.signal(0)['sig']))
    else:
        out['K3'] = 'dry'
    # K4
    out['K4'] = env.k4.get('identical') if isinstance(env.k4, dict) else False
    # K5：形成日 t 的名單只用 ≤ t 的資料（把 t+1 以後的 G 換成亂數，名單不變）
    e = next(e for e, a in sorted(env.sched.items()) if a[0] == 'build' and (env.eligible_sorted(e, set(), 'CT12_HALF') is not None))
    base = env.eligible_sorted(e, set(), 'CT12_HALF')
    G = env.P.G if not dry else env.G
    keep = G[e:].copy()
    G[e:] = np.random.default_rng(268).uniform(0.5, 2.0, G[e:].shape)
    pert = env.eligible_sorted(e, set(), 'CT12_HALF')
    G[e:] = keep
    out['K5'] = bool(np.array_equal(base, pert))
    # K6：訓練窗第一天合格 ≥ 50；合格 <20 不建籃的次數
    t = env.TA
    G_ = env.P.G if not dry else env.G
    V6 = env.P.V60s if not dry else env.A['V60']
    ok = FL.eligible(env.UA[t], V6[t], env.nbar[t], G_[t], G_[t - 21], G_[t - 252]) if t >= 252 else np.zeros(1, bool)
    out['K6_ge_50'] = bool(int(ok.sum()) >= 50) if not dry else 'dry'
    out['K6_n_skipped_lt20'] = int(sum(1 for b in mixc['builds'] if b['skipped']))
    # K8
    try:
        out['K8'] = L.k8(extra=(L.AG / 'n04_regime_base' / 'n04lib.py', H / 'fcaplib.py', H / 'fcap.py'))
    except L.Refuse:
        out['K8'] = False
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--dry', action='store_true')
    a = ap.parse_args()
    od = L.SCR / ('dry/k_checks' if a.dry else 'k_checks'); od.mkdir(parents=True, exist_ok=True)
    if a.dry:
        env = L.DryEnv(train=True); cstar = 1_200_000
    else:
        if L.blocked_time():
            sys.exit('拒跑：禁跑時段')
        L.check_prereg(); L.check_code(); L.check_data()
        cstar, _ = L.read_cstar()
        env = L.RealEnv(train=True); L.check_deps()
    res = run(env, cstar, a.dry)
    (od / 'K_CHECKS.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    print(json.dumps(res, ensure_ascii=False, default=str))


if __name__ == '__main__':
    main()
