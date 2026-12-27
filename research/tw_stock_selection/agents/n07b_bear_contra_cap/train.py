#!/usr/bin/env python3
"""N07b 訓練段（PREREG 第六節；只跑一次）。訓練窗 (2016-01-29, 2021-12-30]；16 條路徑＝位移 0～3 × {C*, +10, +20, +30 萬}。
  python3 -I -B train.py          正式（門禁全過才跑）：輸出 results_train.json、FROZEN.txt、FROZEN.sha256、TRAIN_NAVS.csv.gz、BASKET_TRADES_TRAIN.csv
  python3 -I -B train.py --dry    合成資料（n07blib.DryEnv，seed 268），輸出到 scratchpad/n07b/dry/train；不讀任何真實資料
每格須同時通過：T0-E0、T0-MECH（對 RND5_HALF）、T0-RB、T0-CUR、T0-K7、T0-OFF（PREREG 第六節；12/16 另須四個位移各自中位數差都 > 0）。
選格：全過者取 T0-E0 中位數最高；同分依 ≥ +0.25pp 路徑數，再依登記順序。沒有任何格全過 → FROZEN 寫「無」，validate.py 拒跑。
門禁：PREREG、CODE_TRAIN、DEPS_TRAIN、程式與 CSTAR／FCAP 結果已 commit、資料雜湊、K8、K_CHECKS.json（K1～K8 全過且雜湊相符；MON T6）、
  帳本（N07b 序 405；N、N_upper 嚴格讀法）、結果檔已存在即拒跑、RUN_LOG_TRAIN 未完成即拒跑、禁跑時段（執行中跨入則在路徑之間暫停）、
  固定文字代號掃描在正式開始前。迭代固定 4 輪，最後差距 > 1e-4 時：格子即停；RND5 個別組只列出、不剔除，每種情境超過 800 組的 1%
  或同路徑超過 2 組即停；T0-MECH 含與不含不收斂的組兩個都要過（D-465、PREREG_ADDENDUM_1.txt）。
次序（D-466 ①）：先只用「等比例動」選格，再用「張數不動」核選出的那一格；不過即整題不通過（FROZEN 寫「無」），不改選另一格。"""
import sys, json, time, argparse, resource, gc
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import n07blib as L                                          # noqa: E402
import fcaplib as FL                                          # noqa: E402

rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
OUTS = ('results_train.json', 'FROZEN.txt', 'FROZEN.sha256', 'TRAIN_NAVS.csv.gz', 'BASKET_TRADES_TRAIN.csv', 'TRAIN_BASKET_RET.csv.gz')
DROPS_TRAIN = {'2018Q4': ('2018-10-01', '2018-12-28'), '2020H1': ('2020-01-02', '2020-06-30')}


def gates():
    if L.blocked_time():
        raise L.Refuse('禁跑時段')
    L.check_prereg(); got = L.check_code(); dec = L.require_exec('train')
    L.check_committed(L.CODE_FILES + (L.CODE_LOCK, L.DEPS_LOCK, 'PREREG.txt', 'PREREG.sha256', L.ADDENDUM, L.ADDENDUM2, L.ADDENDUM3))
    L.refuse_if_exists(*(H / n for n in OUTS + ('UNFINISHED_train.txt',)))
    if L.unfinished('train'):
        raise L.Refuse('RUN_LOG_TRAIN 有 train 正式開始而無正式完成：須總監決定是否重跑')
    L.k8(extra=(L.AG / 'n04_regime_base' / 'n04lib.py', H / 'fcaplib.py', H / 'fcap.py'))
    g = L.check_data()
    cstar, csha = L.read_cstar()
    kc = L.read_k_checks(csha)
    lg = L.ledger()
    leak = FL.leaks_in_obj(L.FIXED_TEXTS, tuple(str(x) for x in range(1000, 10000)))
    if leak:
        raise L.Refuse('固定文字含疑似代號')
    return dict(decision=dec, code=got, data=g, cstar=cstar, cstar_sha256=csha, k_checks_sha256=L.sha(H / L.K_CHECKS), ledger=lg, git_head=L.head_commit())


def basket_extra(mix, env, nav, a, b):
    """第八節 b、d（主跑；不判定）：籃子 β、周轉、成本合計、買不到次數、困境（下市）檔數。"""
    br = pd.Series(mix['bret'], index=env.idx).loc[a:b]
    e50 = pd.Series(env.A['E50'], index=env.idx).pct_change().loc[a:b]
    x = pd.concat([br, e50], axis=1).dropna()
    beta = float(np.cov(x.iloc[:, 0], x.iloc[:, 1])[0, 1] / np.var(x.iloc[:, 1], ddof=1)) if len(x) > 10 else None
    tb = [t for t in mix['trades'] if a <= env.idx[t['t']] <= b]
    bl = [x_ for x_ in mix['builds'] if not x_['skipped'] and a <= env.idx[x_['t']] <= b]
    short = sum(1 for x_ in bl for j in x_['list'] if x_['lots'].get(j, 0) < x_['want'].get(j, 0))
    adj = [t for t in tb if t['side'] in ('adjust_in', 'adjust_out')]
    clr = [t for t in tb if t['side'] == 'adjust_clear']
    ordv = float(sum(t['ntd'] for t in tb if t['side'] in ('buy', 'sell')))
    return dict(n_adjust=len(adj), adjust_ntd=float(sum(t['ntd'] for t in adj)),
                adjust_share_of_orders=(float(sum(t['ntd'] for t in adj)) / ordv) if ordv > 0 else None,   # MON R3：重建換算調整
                n_clear=len(clr), clear_ntd=float(sum(t['ntd'] for t in clr)),                                # MON R4 S3：出場零頭結清另列
                clear_share_of_orders=(float(sum(t['ntd'] for t in clr)) / ordv) if ordv > 0 else None,
                beta_vs_0050_off=beta, turnover_ntd=float(sum(t['ntd'] for t in tb)), cost_ntd=float(sum(t['cost_ntd'] for t in tb)),
                n_builds=len(bl), n_names_short_of_want=int(short), n_delist_spells=int(sum(1 for sp in mix['spells'] if sp['why'] == 'delist')),
                n_pending=int(mix['n_pending_days']))


def run(env, cstar, out_dir, dry):
    t0 = time.time()
    a, b = L.train_window(env)
    PATHS = L.paths_of(cstar)
    keys = [L.path_key(s, c) for _, s, c in PATHS]
    shift_of = {L.path_key(s, c): s for _, s, c in PATHS}
    M = {x: {} for x in ('E0', 'CUR', 'RB_HALF', 'RND5_HALF') + L.CELLS}
    rnd_detail, conv = {}, {c: {} for c in L.CELLS + ('RND5_HALF',)}
    wdiff = {c: [] for c in L.CELLS}
    flags = L.RndFlags(len(PATHS) * L.N_RND)
    RND_EX = {}                                                   # 排除不收斂組後的對照值（D3：兩個都要過）
    main = L.path_key(0, float(cstar))
    NAVS, TRADES, EXTRA, BRET, BW = {}, [], {}, {}, {}
    for pi, s, cap in PATHS:
        if not dry:
            L.pause_if_blocked('train')
        k = L.path_key(s, cap)
        ne = env.e0(s, cap)[0]; nc = env.cur(cap)[0]; nr = env.rb_half(s, cap)[0]
        M['E0'][k], M['CUR'][k], M['RB_HALF'][k] = L.metrics(ne, a, b), L.metrics(nc, a, b), L.metrics(nr, a, b)
        cw = {}
        for c in L.CELLS:
            nav, lg, st, mix, cv = env.cell(c, s, cap)
            M[c][k] = L.metrics(nav, a, b); conv[c][k] = cv[-1]
            cw[c] = {x['t']: x['weight'] for x in mix['builds'] if not x['skipped'] and env.idx[x['t']] <= b}
            if k == main:
                NAVS[c] = nav.loc[a:b]
                BRET[c] = pd.Series(mix['bret'], index=env.idx).loc[a:b]
                BW[c] = [[str(env.idx[x['t']].date()), x['weight']] for x in mix['builds'] if not x['skipped'] and env.idx[x['t']] <= b]
                for t in mix['trades']:
                    if env.idx[t['t']] <= b:
                        TRADES.append(dict(cell=c, code=str(env.codes[t['j']]), date=str(env.idx[t['t']].date()), side=t['side'], lots=t['lots'],
                                           price=t['price'], ntd=t['ntd'], cost_ntd=t['cost_ntd']))
                EXTRA[c] = basket_extra(mix, env, nav, a, b)
                EXTRA[c]['side_report'] = L.side_report(lg, mix, env.idx, a, b)
                EXTRA[c]['calmar'] = (M[c][k]['cagr'] / abs(M[c][k]['dd'])) if M[c][k]['dd'] < 0 else None
                EXTRA[c]['drops'] = {d: L.maxdd(nav, *v) for d, v in DROPS_TRAIN.items()}
                ny = nav.loc[a:b]
                yv = pd.concat([ny.iloc[:1], ny.resample('YE').last()])          # 從訓練窗起點算起（MON R2 建議 2）
                EXTRA[c]['yearly'] = {str(y.year): float(v) for y, v in yv.pct_change().dropna().items()}
        rv = []
        for gi in range(L.N_RND):
            if not dry:
                L.pause_if_blocked('train')                       # MON N5：RND5 每一組之間也檢查禁跑時段
            nav, lg, st, mix, cv = env.cell('RND5_HALF', s, cap, rnd_seed=L.RND_SEED(pi, gi))
            rv.append(L.metrics(nav, a, b)); conv['RND5_HALF'][f'{k}|{gi}'] = cv[-1]
            if cv[-1] > L.GAP_STOP:
                flags.add('一般', k, gi, float(cv[-1]))
            rw = {x['t']: x['weight'] for x in mix['builds'] if not x['skipped'] and env.idx[x['t']] <= b}
            for c in L.CELLS:                                     # MON Q21：依建籃日配對
                wdiff[c] += [cw[c][t] - rw[t] for t in cw[c] if t in rw]
            if k == main:
                NAVS[f'RND5_g{gi:02d}'] = nav.loc[a:b]
                BRET[f'RND5_g{gi:02d}'] = pd.Series(mix['bret'], index=env.idx).loc[a:b]
                BW[f'RND5_g{gi:02d}'] = [[str(env.idx[x['t']].date()), x['weight']] for x in mix['builds'] if not x['skipped'] and env.idx[x['t']] <= b]
        M['RND5_HALF'][k] = L.rnd_median(rv)
        RND_EX[k] = L.rnd_median([x for gi, x in enumerate(rv) if not flags.flagged('一般', k, gi)])
        rnd_detail[k] = dict(cagr_min=float(min(x['cagr'] for x in rv)), cagr_max=float(max(x['cagr'] for x in rv)), n=len(rv))
        if k == main:
            NAVS['E0'], NAVS['CUR'], NAVS['RB_HALF'] = ne.loc[a:b], nc.loc[a:b], nr.loc[a:b]
        env.clear_cache(); gc.collect()
        print('路徑', k, f'{time.time()-t0:.0f}s', rss(), 'MB', flush=True)
    col = lambda x, f: {k: M[x][k][f] for k in keys}
    segs = L.off_segments(env.ON, env.TA, env.TB)
    t0_off = bool(len(segs) >= 2 and sum(j - i + 1 for i, j in segs) >= 20)
    allc = {f'{c_}|{k_}': v for c_, d in conv.items() for k_, v in d.items()}
    res = dict(PREREG_sha256=L.PREREG_SHA, ADDENDUM_sha256=L.ADDENDUM_SHA, ADDENDUM2_sha256=L.ADDENDUM2_SHA, ADDENDUM3_sha256=L.ADDENDUM3_SHA, dry=dry, window=[str(a.date()), str(b.date())], cstar=cstar, paths=keys, metrics=M, rnd_detail=rnd_detail,
               convergence=dict(n_pass=L.N_PASS, max_gap=float(max(allc.values())) if allc else None,
                                between_1e6_1e4=sorted(k_ for k_, v in allc.items() if L.GAP_NOTE < v <= L.GAP_STOP),
                                rule='D-465、D-466、PREREG_ADDENDUM_1.txt', judged=L.JUDGED),
               n_off_segments_train=len(segs), n_off_days_train=int(sum(j - i + 1 for i, j in segs)), cells={}, report_section8=EXTRA,
               pbo=dict(value=None, note='2 格；是否可算由 MON 依 MT_SPEC 第三節判定（MON 建議 2）'), build_weights_main=BW)
    for c in L.CELLS:
        pe = L.pairs(col(c, 'cagr'), col('E0', 'cagr'), keys, shift_of)
        pm = L.pairs(col(c, 'cagr'), col('RND5_HALF', 'cagr'), keys, shift_of)
        pmx = L.pairs(col(c, 'cagr'), {k: RND_EX[k]['cagr'] for k in keys}, keys, shift_of)
        pc = L.pairs(col(c, 'cagr'), col('CUR', 'cagr'), keys, shift_of)
        pr = L.pairs(col(c, 'sharpe'), col('RB_HALF', 'sharpe'), keys, shift_of)
        dd_ok = bool(M[c][main]['dd'] >= M['E0'][main]['dd'] - 0.02)
        nav_c = env.cell(c, 0, float(cstar))[0]; nav_e = env.e0(0, float(cstar))[0]
        contrib = L.seg_contrib(nav_c, nav_e, env, a, b)
        if contrib:
            top = max(contrib, key=lambda x: contrib[x])
            k7 = float(L.cagr(env.cell(c, 0, float(cstar), drop_seg=top)[0], a, b) - L.cagr(nav_e, a, b))
        else:
            top, k7 = None, float('nan')
        rep = dict(costx2=L.cagr(env.cell(c, 0, float(cstar), cost='strict_x2')[0], a, b) - L.cagr(env.e0(0, float(cstar), cost='strict_x2')[0], a, b),
                   slip_stress=L.cagr(env.cell(c, 0, float(cstar), xslip=L.STRESS_XSLIP)[0], a, b) - L.cagr(nav_e, a, b),
                   delist_zero=L.cagr(env.cell(c, 0, float(cstar), delist_zero=True)[0], a, b) - L.cagr(nav_e, a, b),
                   sharpe_diff_se_vs_e0=L.jk_memmel_se(nav_c.loc[a:b].pct_change(), nav_e.loc[a:b].pct_change()))
        env.clear_cache()
        wd = np.array(wdiff[c])
        b2 = dict(weight_diff_vs_rnd5_median_pp=float(np.median(wd) * 100) if len(wd) else None, n_pairs=int(len(wd)))
        b2['note'] = '曝險未對齊' if len(wd) and abs(float(np.median(wd))) > 0.10 else None
        G = dict(T0_E0=L.gate_count(pe, 1.0, 'n_ge025') and dd_ok, T0_MECH=L.both(L.gate_count(pm, 1.0, 'n_ge025'), L.gate_count(pmx, 1.0, 'n_ge025')), T0_RB=bool(pr['median'] >= 0),
                 T0_CUR=L.gate_count(pc, 1.0, 'n_ge025'), T0_K7=bool(np.isfinite(k7) and k7 > 0), T0_OFF=t0_off)
        mx = dict(pairs=pmx, T0_MECH_all=L.gate_count(pm, 1.0, 'n_ge025'), T0_MECH_excluding=L.gate_count(pmx, 1.0, 'n_ge025'),
                  per_path={k: RND_EX[k]['cagr'] for k in keys})
        res['cells'][c] = dict(vs_e0=pe, main_dd_ok=dd_ok, vs_rnd5=pm, vs_rnd5_excluding_flagged=mx, vs_cur=pc, sharpe_vs_rb=pr, k7=dict(dropped_segment=top, diff_after=k7),
                               reported=rep, b2_exposure=b2, gates={k_: bool(v) for k_, v in G.items()}, all_pass=bool(all(G.values())))
    passed = [c for c in L.CELLS if res['cells'][c]['all_pass']]
    order = sorted(passed, key=lambda c: (res['cells'][c]['vs_e0']['median'], res['cells'][c]['vs_e0']['n_ge025'], -L.CELLS.index(c)), reverse=True)
    fz = order[0] if order else None
    picked, lots = fz, None                                       # D-466 ①：先只用等比例動選出這一格，再用張數不動核它
    probe = picked or (L.MAIN_CANDIDATE if dry and env.force_lots else None)
    if probe is not None:
        lots, NAVS[f'{L.LOTS}|{probe}'] = lots_check(env, cstar, probe, M, res['cells'][probe]['k7']['dropped_segment'], t0_off, flags, dry)
        if picked is not None and not lots['passed']:
            fz = None                                             # 整題不通過；不改選另一格
    res['lots_check'] = lots
    res['convergence']['rnd5'] = flags.summary()
    tvol = None
    if fz is not None:
        r = np.log(NAVS[fz]).diff().dropna()
        tvol = float(r.std(ddof=1) * np.sqrt(252))
    res['selection'] = dict(passed=passed, order=order, picked=picked, lots_passed=None if picked is None else lots['passed'], frozen=fz, BENCH01_TARGET_VOL=tvol, note=L.FIXED_TEXTS['notes'][0])
    res['meta'] = dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=rss())
    out_dir.mkdir(parents=True, exist_ok=True)
    L.save_json(out_dir / 'results_train.json', res)
    L.save_csv(out_dir / 'TRAIN_NAVS.csv.gz', pd.DataFrame(NAVS))
    L.save_csv(out_dir / 'BASKET_TRADES_TRAIN.csv', pd.DataFrame(TRADES, columns=['cell', 'code', 'date', 'side', 'lots', 'price', 'ntd', 'cost_ntd']), index=False)
    L.save_csv(out_dir / 'TRAIN_BASKET_RET.csv.gz', pd.DataFrame(BRET))             # MON N3：籃子日報酬（主跑兩格＋RND5 50 組）
    L.check_saved(out_dir, ('results_train.json', 'TRAIN_NAVS.csv.gz', 'BASKET_TRADES_TRAIN.csv', 'TRAIN_BASKET_RET.csv.gz'))
    return res, L.sha(out_dir / 'results_train.json')


def lots_check(env, cstar, c, M, top, t0_off, flags, dry):
    """D-465 A7、D-466 ①：選出格 c 用「張數不動」重算全部訓練關卡；拿掉的那一段沿用等比例動選出的 top。
    只輸出每一關過或不過，與「張數不動減等比例動」「張數不動減對照」兩種差。回傳 (dict, 主跑淨值)。"""
    a, b = L.train_window(env); PATHS = L.paths_of(cstar)
    keys = [L.path_key(s, x) for _, s, x in PATHS]; shift_of = {L.path_key(s, x): s for _, s, x in PATHS}
    main = L.path_key(0, float(cstar)); X, RA, RX, gaps, nav0 = {}, {}, {}, [], None; CL = L.CoverLog(env.idx, a, b)
    for pi, s, cap in PATHS:
        if not dry:
            L.pause_if_blocked('train')
        k = L.path_key(s, cap)
        nav, _, _, mix, cv = env.cell(c, s, cap, lots=True); X[k] = L.metrics(nav, a, b); gaps.append(cv[-1]); CL.add('選出格', mix)
        if k == main:
            nav0 = nav.loc[a:b]
        rv = []
        for gi in range(L.N_RND):
            if not dry:
                L.pause_if_blocked('train')
            o = env.cell('RND5_HALF', s, cap, rnd_seed=L.RND_SEED(pi, gi), lots=True)
            rv.append(L.metrics(o[0], a, b)); CL.add('RND5', o[3])
            if o[4][-1] > L.GAP_STOP:
                flags.add(L.LOTS, k, gi, float(o[4][-1]))
        RA[k] = L.rnd_median(rv); RX[k] = L.rnd_median([x for gi, x in enumerate(rv) if not flags.flagged(L.LOTS, k, gi)])
        env.clear_cache(); gc.collect()
        print(L.LOTS, '路徑', k, rss(), 'MB', flush=True)
    f = lambda d, m: {k: d[k][m] for k in keys}
    P = dict(vs_e0=L.pairs(f(X, 'cagr'), f(M['E0'], 'cagr'), keys, shift_of), vs_rnd5=L.pairs(f(X, 'cagr'), f(RA, 'cagr'), keys, shift_of),
             vs_rnd5_excluding=L.pairs(f(X, 'cagr'), f(RX, 'cagr'), keys, shift_of), vs_cur=L.pairs(f(X, 'cagr'), f(M['CUR'], 'cagr'), keys, shift_of),
             sharpe_vs_rb=L.pairs(f(X, 'sharpe'), f(M['RB_HALF'], 'sharpe'), keys, shift_of))
    k7 = float('nan')
    if top is not None:
        o7 = env.cell(c, 0, float(cstar), drop_seg=top, lots=True); CL.add('選出格|拿掉最大一段', o7[3])
        k7 = float(L.cagr(o7[0], a, b) - M['E0'][main]['cagr'])
    G = dict(T0_E0=bool(L.gate_count(P['vs_e0'], 1.0, 'n_ge025') and X[main]['dd'] >= M['E0'][main]['dd'] - 0.02),
             T0_MECH=L.both(L.gate_count(P['vs_rnd5'], 1.0, 'n_ge025'), L.gate_count(P['vs_rnd5_excluding'], 1.0, 'n_ge025')),
             T0_RB=bool(P['sharpe_vs_rb']['median'] >= 0), T0_CUR=L.gate_count(P['vs_cur'], 1.0, 'n_ge025'), T0_K7=bool(np.isfinite(k7) and k7 > 0), T0_OFF=bool(t0_off))
    env.clear_cache()
    return dict(cell=c, gates=G, passed=bool(all(G.values())), minus_control=P, minus_proportional=L.pairs(f(X, 'cagr'), f(M[c], 'cagr'), keys, shift_of),
                k7_diff_after=k7, max_gap=float(max(gaps)), cover_by_basket=CL.d, note='只核選出的那一格；不作對外主要數字（D-466 ①）'), nav0


def write_frozen(res, rsha, meta, out_dir, dry):
    fz = res['selection']['frozen']
    lines = ['N07b 凍結格（訓練段 2016-02～2021-12；之後不得換格；驗證期只跑一次）',
             f'PREREG_sha256 {L.PREREG_SHA}',
             f'ADDENDUM_sha256 {L.ADDENDUM_SHA}',
             f'ADDENDUM2_sha256 {L.ADDENDUM2_SHA}',
             f'ADDENDUM3_sha256 {L.ADDENDUM3_SHA}',
             f'CODE_TRAIN_sha256 {"DRY" if dry else L.sha(L.H / L.CODE_LOCK)}',
             f'DEPS_TRAIN_sha256 {"DRY" if dry else L.sha(L.H / L.DEPS_LOCK)}',
             f'CSTAR {res["cstar"]}',
             f'CSTAR_sha256 {meta.get("cstar_sha256", "DRY")}',
             f'results_train.json sha256 {rsha}',
             f'TRAIN_NAVS.csv.gz sha256 {L.sha(out_dir / "TRAIN_NAVS.csv.gz")}',
             f'TRAIN_BASKET_RET.csv.gz sha256 {L.sha(out_dir / "TRAIN_BASKET_RET.csv.gz")}',
             f'FROZEN_CELL {fz if fz else "無"}',
             f'BENCH01_TARGET_VOL {res["selection"]["BENCH01_TARGET_VOL"]!r}（凍結格主跑 C*、位移 0，訓練窗日對數報酬 std×√252）',
             'GATES ' + json.dumps({c: res['cells'][c]['gates'] for c in L.CELLS}, ensure_ascii=False),
             f'LOTS_CHECK {res["selection"]["picked"] or "未跑（沒有格過關）"} ' + ('' if res['selection']['picked'] is None else ('過' if res['selection']['lots_passed'] else '不過，整題不通過、不改選')),
             (L.FIXED_TEXTS['notes'][3] if not fz else '驗證期須有總監放行檔 RELEASE_validate.txt')]
    (out_dir / 'FROZEN.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    fsha = L.sha(out_dir / 'FROZEN.txt')
    (out_dir / 'FROZEN.sha256').write_text(f'{fsha}  FROZEN.txt\n', encoding='utf-8')
    return fsha


def finish(env, res, rsha, meta, out, dry):
    """主結果之後的存檔：執行資訊、FROZEN；全部讀回驗證。"""
    L.save_json(out / 'results_train_meta.json', dict(meta, k4=env.k4, rf_last=env.RF_LAST, data_files=getattr(env, 'files', None), archive_head=getattr(env, 'archive_head', None)))
    fsha = write_frozen(res, rsha, meta, out, dry)
    V = L.own_module('validate')
    f = V.read_frozen(out)
    if f['frozen'] != res['selection']['frozen'] or f['cstar'] != res['cstar'] or f['rtrain_sha'] != rsha or f['tvol'] != res['selection']['BENCH01_TARGET_VOL'] or f['sha256'] != fsha:
        raise L.Refuse('FROZEN.txt 讀回不符')
    L.check_saved(out, OUTS + ('results_train_meta.json',))
    return fsha


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--dry', action='store_true'); ap.add_argument('--seed', type=int, default=268)
    a = ap.parse_args()
    if a.dry:
        out = L.SCR / 'dry' / 'train' / f'seed{a.seed}'
        for n in OUTS + ('results_train_meta.json',):
            if (out / n).exists():
                (out / n).unlink()
        env = L.DryEnv(train=True, seed=a.seed)
        res, rsha = run(env, 1_200_000, out, True)
        fsha = finish(env, res, rsha, dict(cstar_sha256='DRY'), out, True)
        print('dry ok', out, rsha[:12], fsha[:12], json.dumps({c: res['cells'][c]['gates'] for c in L.CELLS}, ensure_ascii=False))
        return
    with L.prestart('train'):
        meta = gates()
        L.plain(meta)                                             # 先確認存得了，免得算完才失敗
        env = L.RealEnv(train=True)
        L.check_inputs(env)
    L.start_watchdog('train')
    L.run_log(f'train 正式開始：CODE_TRAIN {L.sha(H / L.CODE_LOCK)[:12]}，C* {meta["cstar"]}')
    try:
        res, rsha = run(env, meta['cstar'], H, False)
        fsha = finish(env, res, rsha, meta, H, False)
    except Exception as e:                                        # D-465 X1
        L.mark_unfinished('train', str(e) if isinstance(e, L.Refuse) else type(e).__name__); sys.exit('停止：未完成，見 RUN_LOG_TRAIN.txt')
    L.run_log(f'train 正式完成：results_train.json {rsha}，FROZEN {fsha}，凍結格 {res["selection"]["frozen"]}')
    print('done', rsha, fsha, res['selection'])


if __name__ == '__main__':
    main()
