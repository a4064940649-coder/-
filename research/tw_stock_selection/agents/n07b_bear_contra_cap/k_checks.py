#!/usr/bin/env python3
"""N07b 乾跑驗收 K1～K8 與真實引擎煙霧測試（PREREG 第九節；MON_N07B_TRAIN_CODE T6～T8）。只輸出布林值與計數，不印報酬、不留淨值檔。
  python3 -I -B k_checks.py          真實面板（訓練窗版 RealEnv）；須程式已 commit；結果寫本目錄 K_CHECKS.json（內含 CODE_TRAIN／DEPS_TRAIN／CSTAR 雜湊），
                                     由研究員 commit 後，train.py 才准跑（任何一項不為真即拒跑）
  python3 -I -B k_checks.py --dry    合成資料（DryEnv）；結果寫 scratchpad/n07b/dry/k_checks/K_CHECKS.json
K1：籃子比例≡0 → identity，淨值與交易表逐欄等於 E0；E0@100 萬五個統計量與正式數字相符。K1b：C* 時 E0、CUR 結構檢查。
K2：(a) 籃子≡0050、成本為 0 的重算指數與 0050 相對差 < 1e-10；(b) 0050 原陣列經替換機制（成本不縮放）跑引擎 → 淨值與交易逐位等於 K1；
    (c) (a) 的指數再跑引擎 → 交易的股票、日期、張數全同。K2b：交易表重放與混合指數一致、實買 ≤ 0050 部位×0.5。
K3：替換期間 SURGE 名單不變。K4：D_MA200B 25 筆事件。K5：形成日只用 ≤ t 的資料。K6：訓練窗首日合格 ≥ 50；合格 <20 次數。K8：禁讀路徑字串。
T8：真面板、亂數分數（seed 268）、假的轉弱日期，走完一般、成本 ×2、滑價壓力、下市 ×0、K7、禁買、重新起跑、RND5 等參數；只記有無錯誤、是否全為有限值。"""
import sys, json, argparse, traceback
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import n07blib as L                                          # noqa: E402
import fcaplib as FL                                          # noqa: E402


def k2b(env, mix):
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
            if tr['side'] == 'delist':
                continue                                        # 下市已由 last_listed 處理
            if tr['side'] in ('buy', 'adjust_in'):
                h[tr['j']] = h.get(tr['j'], 0.0) + tr['idx_amt']
            else:
                h[tr['j']] = h.get(tr['j'], 0.0) - tr['idx_amt']
                if h[tr['j']] <= 1e-12 * max(1.0, abs(tr['idx_amt'])):
                    h.pop(tr['j'])
    bl = [b for b in mix['builds'] if not b['skipped'] and 'index_weight_precost' in b]
    # D-465 A3：名單內外合計；只有「賣不掉的部位本身就超過上限」可以超過，而且不得超過那個金額
    cap_ok = all(sum(b['holding_ntd'].values()) + b['other_held_ntd'] <= max(b['cap_amt'], b['stuck_ntd']) + 1e-6 for b in bl)
    n_cap_pending = sum(1 for b in bl if b.get('pending_list_ntd', 0.0) > 0)
    # MON N2／R3 P2：新名單中持有整張的檔以「實際持有張數×收盤×1,000」計、其他新名單檔以現值計，
    #   加上不在名單但仍持有（跌停或無成交賣不掉而順延）的部位現值，合計÷本格 0050 部位，與指數內籃子權重（扣成本前）相差 < 0.1pp
    wdiff = 0.0; n_nonwhole = 0; n_other = 0; other_ntd = 0.0
    for b in bl:
        cell = 2.0 * b['cap_amt']
        lhs = sum((b['lots'][j] * b['px'][j] * 1000.0 if j in b['lots'] else b['holding_ntd'].get(j, 0.0)) for j in b['list'])
        lhs = (lhs + b.get('other_held_ntd', 0.0)) / cell
        n_nonwhole += sum(1 for j in b['holding_ntd'] if j not in b['lots'])
        n_other += b.get('n_other_held', 0); other_ntd += b.get('other_held_ntd', 0.0)
        wdiff = max(wdiff, abs(lhs - b['index_weight_precost']))
    tr = [t for t in mix['trades'] if t['side'] in ('buy', 'sell')]
    nonint = sum(1 for t in tr if abs(t['lots'] - round(t['lots'])) > 1e-9)
    adj = [t for t in mix['trades'] if t['side'] in ('adjust_in', 'adjust_out')]
    clr = [t for t in mix['trades'] if t['side'] == 'adjust_clear']
    return dict(max_abs_diff=float(worst), weight_vs_lots_max_pp=float(wdiff * 100), n_nonwhole_list_names=int(n_nonwhole),
                n_other_held=int(n_other), other_held_ntd=float(other_ntd), n_nonint_orders=int(nonint),
                n_adjust=len(adj), adjust_ntd=float(sum(t['ntd'] for t in adj)), max_adjust_lots=float(max((abs(t['lots']) for t in adj), default=0.0)),
                n_clear=len(clr), clear_ntd=float(sum(t['ntd'] for t in clr)), n_builds_with_pending_list=int(n_cap_pending),
                ok=bool(worst < 1e-12 and cap_ok and wdiff < 0.001 and nonint == 0 and all(abs(t['lots']) <= 0.5 + 1e-9 for t in adj)), cap_ok=bool(cap_ok))


def lg_key(lg):
    return lg[['j', 'ent_t', 'exit_t', 'shares']].reset_index(drop=True) if 'shares' in lg else lg[['j', 'ent_t', 'exit_t']].reset_index(drop=True)


def smoke(env, cstar):
    """T8：假的轉弱日期（訓練窗內三段）＋亂數分數；不得用真實 D_MA200B。"""
    idx = env.idx
    ON_fake = np.ones(len(idx), bool)
    for a_, b_ in (('2016-06-01', '2016-07-15'), ('2018-03-01', '2018-04-30'), ('2020-09-01', '2020-10-30')):
        ON_fake[(idx >= pd.Timestamp(a_)) & (idx <= pd.Timestamp(b_))] = False
    keep_on, keep_sched, keep_te = env.ON, env.sched, env.t_end
    out, ok = {}, True
    try:
        env.set_fake(ON_fake, 268)
        cases = dict(normal={}, costx2=dict(cost='strict_x2'), slip=dict(xslip=L.STRESS_XSLIP), delist0=dict(delist_zero=True), k7=dict(drop_seg=0),
                     ban=dict(ban={(int(env.order[0]), '2018-03')}, block={int(env.order[0]): [(0, 5)]}), fresh=dict(fresh=True),
                     rnd=dict(rnd_seed=L.RND_SEED(0, 0)), rnd_fresh=dict(rnd_seed=L.RND_SEED(0, 1), fresh=True),
                     lots=dict(lots=True), lots_fresh=dict(lots=True, fresh=True), rnd_lots=dict(rnd_seed=L.RND_SEED(0, 0), lots=True))
        for nm, kw in cases.items():
            try:
                nav, lg, st, mix, cv = env.cell('CT12_HALF' if 'rnd' not in nm else 'RND5_HALF', 0, float(cstar), **kw)
                fin = bool(np.isfinite(nav.to_numpy()).all() and np.isfinite(mix['E50'][env.A['t0']:]).all())
                out[nm] = dict(error=None, finite=fin, n_builds=int(sum(1 for b in mix['builds'] if not b['skipped'])), n_trades=len(mix['trades']))
                ok &= fin
            except Exception as e:
                out[nm] = dict(error=f'{type(e).__name__}: {e}', finite=False); ok = False
    finally:
        env.ON, env.sched, env.t_end = keep_on, keep_sched, keep_te
        env._fake = False; env.clear_cache()
    return dict(ok=bool(ok), cases=out)


def smoke_gaps(env, cstar, **kw):
    """MON N2：假轉弱日期＋亂數分數，16 條路徑各跑本格與 RND5 兩組，只輸出迭代最大差距。"""
    idx = env.idx
    ON_fake = np.ones(len(idx), bool)
    for a_, b_ in (('2016-06-01', '2016-07-15'), ('2018-03-01', '2018-04-30'), ('2020-09-01', '2020-10-30')):
        ON_fake[(idx >= pd.Timestamp(a_)) & (idx <= pd.Timestamp(b_))] = False
    keep = (env.ON, env.sched, env.t_end)
    gaps, err = [], None
    try:
        env.set_fake(ON_fake, 268)
        for pi, s_, cap in L.paths_of(cstar):
            gaps.append(env.cell('CT12_HALF', s_, cap, **kw)[4][-1])
            for gi in (0, 1):
                gaps.append(env.cell('RND5_HALF', s_, cap, rnd_seed=L.RND_SEED(pi, gi), **kw)[4][-1])
            env.clear_cache()
    except Exception as e:
        err = f'{type(e).__name__}: {e}'
    finally:
        env.ON, env.sched, env.t_end = keep; env._fake = False; env.clear_cache()
    mx = float(max(gaps)) if gaps else None
    return dict(ok=bool(err is None and mx is not None and mx <= L.GAP_STOP), n=len(gaps), max_gap=mx, error=err)


def smoke_validate(env, cstar):
    """MON N4：驗證段的真實路徑。(1) 合成亂數報酬配真實日期，跑 σ* 比對、日曆比對與 judge（只記有無錯誤）；
    (2) 假轉弱日期（含驗證窗）＋亂數分數，走重新起跑、縮放、RND5 重新抽樣（只記有無錯誤、是否有限值、縮放誤差）。不印、不存報酬。"""
    VD = L.own_module('validate')
    out = {}
    idx = env.idx; TB, DE = idx[env.TB], idx[-1]
    try:
        rng = np.random.default_rng(268)
        sr = pd.Series(rng.normal(0.0004, 0.012, len(idx) - env.A['t0'] - 1), index=idx[env.A['t0'] + 1:])
        BL = env.BL
        sig = BL.sigma_star_from_returns(sr, idx[env.TA], TB)[0]
        r = np.log1p(sr.loc[(sr.index > idx[env.TA]) & (sr.index <= TB)])
        out['sigma_two_ways_reldiff'] = float(abs(sig / (r.std(ddof=1) * np.sqrt(252)) - 1)) if np.isfinite(sig) else None
        cal = BL.load_calendar_and_e50()[0]; cal = cal[(cal >= sr.index[0]) & (cal <= DE)]
        out['calendar_equal'] = bool(sr.index.equals(cal))
        j = BL.judge(sr, idx[env.TA], TB, idx[idx > TB][0], DE, strategy_start=sr.index[0], strategy_sha256=BL.series_sha256(sr), p_adj=None)
        jj = json.loads(BL.judge_json(j))
        out['judge_error'] = None; out['judge_has_verdict'] = 'verdict' in jj
    except Exception as e:
        out['judge_error'] = f'{type(e).__name__}: {e}'
    ON_fake = np.ones(len(idx), bool)
    for a_, b_ in (('2019-03-01', '2019-04-30'), ('2022-05-02', '2022-07-29'), ('2025-02-03', '2025-03-31')):
        ON_fake[(idx >= pd.Timestamp(a_)) & (idx <= pd.Timestamp(b_))] = False
    keep = (env.ON, env.sched, env.t_end)
    errs, fin, err = [], True, None
    try:
        env.set_fake(ON_fake, 268); env.t_end = len(idx) - 1
        def track(fn):                                         # RND5 不收斂不再由 cell 停下，這裡自己記（1 組就超過 50 組的 1%）
            def g(c):
                o = fn(c); rnd_gaps.append(float(o[4][-1])); return o
            return g
        rnd_gaps = []
        for nm, fn in (('fz', lambda c: env.cell('CT12_HALF', 0, c, fresh=True)), ('rnd', track(lambda c: env.cell('RND5_HALF', 0, c, fresh=True, rnd_seed=L.RND_SEED(0, 0)))),
                       ('lots', lambda c: env.cell('CT12_HALF', 0, c, fresh=True, lots=True)), ('cur', lambda c: env.cur(c, fresh=True)), ('e0', lambda c: env.e0(0, c, fresh=True))):
            o, e_ = VD.rescaled(fn, float(cstar), TB)
            errs.append(abs(e_)); fin &= bool(np.isfinite(o[0].to_numpy()).all())
        rnd_errs = []                                          # MON R4 S2：主路徑 50 組 RND5 的縮放誤差（只記誤差）
        for gi in range(L.N_RND):
            o, e_ = VD.rescaled(track(lambda c: env.cell('RND5_HALF', 0, c, fresh=True, rnd_seed=L.RND_SEED(0, gi))), float(cstar), TB)
            rnd_errs.append(abs(e_)); fin &= bool(np.isfinite(o[0].to_numpy()).all())
        out['rnd50_rescale_max_abs_err'] = float(max(rnd_errs)); out['rnd50_n_over_5pct'] = int(sum(e > 0.05 for e in rnd_errs))
        out['rnd50_n_over_1pct'] = int(sum(e > 0.01 for e in rnd_errs))
        out['rnd_max_gap'] = max(rnd_gaps); fin &= bool(max(rnd_gaps) <= L.GAP_STOP)
    except Exception as e:
        err = f'{type(e).__name__}: {e}'
    finally:
        env.ON, env.sched, env.t_end = keep; env._fake = False; env.clear_cache()
    out.update(rescale_error=err, rescale_finite=bool(fin), rescale_max_abs_err=float(max(errs)) if errs else None)
    out['ok'] = bool(out.get('judge_error') is None and out.get('calendar_equal') and err is None and fin and errs and max(errs) <= 0.05)
    return out


def run(env, cstar, dry, out=None):
    """out：由呼叫者給的字典；每算完一項就放進去，中途出錯時已算出的項目不會遺失（補充檔三第二節 2）。"""
    out = {} if out is None else out
    cap0 = float(cstar)
    nav_e0, lg_e0, _ = env.e0(0, 1e6)
    if not dry:
        P = env.P
        saved = env.lists_for
        env.lists_for = lambda s, cap, fresh, kind, rnd_seed: (env.ref_info(s, cap, fresh)[0], {})
        nav1, lg1, _, mix1, _ = env.cell('CT12_HALF', 0, 1e6)
        env.lists_for = saved
        out['K1'] = bool(mix1.get('identity') and nav1.equals(nav_e0))
        out['K1_trades_equal'] = bool(lg1.reset_index(drop=True).equals(lg_e0.reset_index(drop=True)))
        T_ = env.N4.TARGET; D0, DE = P.IDX[P.t0], P.IDX[-1]; D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
        out['K1_e0_five_stats'] = bool(abs(env.stlib.cagr(nav_e0, D19, DE) - T_['since2019']) < 1e-9 and abs(env.stlib.cagr(nav_e0, D0, DE) - T_['full']) < 1e-9
                                       and abs(env.stlib.maxdd(nav_e0, D0, DE) - T_['maxdd']) < 1e-9 and int((lg_e0['why'] != 'open_end').sum()) == T_['n_closed']
                                       and int(len(lg_e0)) == T_['n_all'])
        n_e, l_e, _ = env.e0(0, cap0); n_c, l_c, _ = env.cur(cap0)
        out['K1b'] = bool(len(l_e) > 0 and n_e.notna().all() and n_c.notna().all())
        # K2 (b)：0050 原陣列經替換機制、成本不縮放
        mix_id = dict(identity=False, E50=P.E50, E50O=P.E50O, f_open=np.ones(P.T), sb_open=np.zeros(P.T))
        n2, l2, _ = env.sim_mix(0, 1e6, mix_id, scale_costs=False)
        out['K2_engine'] = bool(n2.equals(nav_e0) and l2.reset_index(drop=True).equals(lg_e0.reset_index(drop=True)))
    else:
        for k in ('K1', 'K1_trades_equal', 'K1_e0_five_stats', 'K1b', 'K2_engine'):
            out[k] = 'dry'
    # K2 (a)：籃子≡0050、成本為 0 → 指數與 0050 一致
    A2 = dict(env.A)
    r50 = np.r_[0.0, env.A['E50'][1:] / env.A['E50'][:-1] - 1]
    A2['R'] = np.tile(r50[:, None], (1, env.A['R'].shape[1]))
    A2['AOR'] = np.tile((np.r_[1.0, env.A['E50O'][1:] / env.A['E50'][:-1]])[:, None], (1, env.A['R'].shape[1]))
    ref, lists = env.lists_for(0, cap0, False, 'CT12_HALF', None)
    mixk2 = L.build_basket_mix(A2, env.sched, lambda e: lists.get(e), ref, ref, cm=0.0, t_end=env.t_end)
    t0 = int(env.A['t0'])
    rel = float(np.nanmax(np.abs(np.asarray(mixk2['E50'])[t0:] / env.A['E50'][t0:] - 1)))
    out['K2_max_rel_diff'] = rel; out['K2'] = bool(rel < 1e-10)
    # K2_lots：同上，但走「張數不動」：籃子≡0050、成本為 0 時，不論每天進出多少，指數都要與 0050 一致
    mixl = L.build_basket_mix(A2, env.sched, lambda e: lists.get(e), ref, ref, cm=0.0, t_end=env.t_end, units=env.e0_units(0, cap0, False), lots=True)
    out['K2_lots'] = bool(float(np.nanmax(np.abs(np.asarray(mixl['E50'])[t0:] / env.A['E50'][t0:] - 1))) < 1e-10)
    if not dry:                                                 # K2 (c)：(a) 的指數再跑引擎，交易的股票、日期、張數全同
        mixk2['sb_open'] = np.zeros(env.P.T)
        n3, l3, _ = env.sim_mix(0, cap0, mixk2, scale_costs=False)
        ne_c, le_c, _ = env.e0(0, cap0)
        out['K2c_engine_trades'] = bool(lg_key(l3).equals(lg_key(le_c)))
        out['K2c_nav_max_rel'] = float(np.nanmax(np.abs(n3.to_numpy() / ne_c.to_numpy() - 1)))
    else:
        out['K2c_engine_trades'] = 'dry'
    _, _, _, mixc, conv = env.cell('CT12_HALF', 0, cap0)
    out['K2b'] = k2b(env, mixc); out['convergence_last_gap'] = float(conv[-1]); out['n_pass'] = len(conv)
    if not dry:
        sig0 = env.signal(0)['sig'].copy()
        env.cell('CT1_HALF', 0, cap0)
        out['K3'] = bool(np.array_equal(sig0, env.signal(0)['sig']))
    else:
        out['K3'] = 'dry'
    out['K4'] = bool(env.k4.get('identical')) if isinstance(env.k4, dict) else False
    e = next(e for e, a in sorted(env.sched.items()) if a[0] == 'build' and (env.eligible_sorted(e, set(), 'CT12_HALF') is not None))
    base = env.eligible_sorted(e, set(), 'CT12_HALF')
    G = env.P.G if not dry else env.G
    keep = G[e:].copy()
    G[e:] = np.random.default_rng(268).uniform(0.5, 2.0, G[e:].shape)
    pert = env.eligible_sorted(e, set(), 'CT12_HALF')
    G[e:] = keep
    out['K5'] = bool(np.array_equal(base, pert))
    t = env.TA
    V6 = env.P.V60s if not dry else env.A['V60']
    ok = FL.eligible(env.UA[t], V6[t], env.nbar[t], G[t], G[t - 21], G[t - 252]) if t >= 252 else np.zeros(1, bool)
    out['K6_ge_50'] = bool(int(ok.sum()) >= 50) if not dry else 'dry'
    out['K6_n_skipped_lt20'] = int(sum(1 for b in mixc['builds'] if b['skipped']))
    try:
        out['K8'] = L.k8(extra=(L.AG / 'n04_regime_base' / 'n04lib.py', H / 'fcaplib.py', H / 'fcap.py'))
    except L.Refuse:
        out['K8'] = False
    out['T8_smoke'] = smoke(env, cstar) if not dry else 'dry'
    out['N2_smoke_gaps'] = smoke_gaps(env, cstar) if not dry else 'dry'
    out['LOTS_smoke_gaps'] = smoke_gaps(env, cstar, lots=True) if not dry else 'dry'
    out['N4_smoke_validate'] = smoke_validate(env, cstar) if not dry else 'dry'
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--dry', action='store_true')
    a = ap.parse_args()
    if a.dry:
        od = L.SCR / 'dry' / 'k_checks'; od.mkdir(parents=True, exist_ok=True)
        res = dict(run(L.DryEnv(train=True), 1_200_000, True), dry=True)
        L.save_json(od / L.K_CHECKS, res)
        print(json.dumps(res, ensure_ascii=False, default=str))
        return
    with L.prestart('k_checks'):
        if L.blocked_time():
            raise L.Refuse('禁跑時段')
        L.check_prereg(); L.check_code(); L.require_exec('k_checks')
        L.check_committed(L.CODE_FILES + (L.CODE_LOCK, L.DEPS_LOCK, L.ADDENDUM, L.ADDENDUM2, L.ADDENDUM3))
        L.refuse_if_exists(H / L.K_CHECKS)
        L.check_data()
        cstar, csha = L.read_cstar()
        env = L.RealEnv(train=True); L.check_deps()
    L.start_watchdog('k_checks')
    L.run_log('k_checks 正式開始')
    out, err = {}, None
    try:
        run(env, cstar, False, out); res = L.plain(out)
    except Exception as e:
        err = f'{type(e).__name__}: {e}'; res = {}
        for k, v in out.items():                                 # 逐項轉存：某一項存不了，不影響其他項
            try:
                res[k] = L.plain(v)
            except L.Refuse:
                res[k] = '算出但存不了'
        res.update(error=err, trace=traceback.format_exc()[-2000:])
    res.update(dry=False, CODE_TRAIN_sha256=L.sha(H / L.CODE_LOCK), DEPS_TRAIN_sha256=L.sha(H / L.DEPS_LOCK), CSTAR_sha256=csha, git_head=L.head_commit(),
               data_files=env.files, archive_head=env.archive_head, numpy=np.__version__)
    L.save_json(H / L.K_CHECKS, res)
    L.run_log(f'k_checks {"正式完成" if err is None else "未完成（中途停下，不算過）"}：{L.sha(H / L.K_CHECKS)}')
    print(json.dumps({k: v for k, v in res.items() if k != 'trace'}, ensure_ascii=False, default=str))
    if err is not None:
        sys.exit('停止：未完成，已算出的項目在 K_CHECKS.json')


if __name__ == '__main__':
    main()
