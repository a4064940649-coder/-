#!/usr/bin/env python3
"""N07b 訓練段（PREREG 第六節；只跑一次）。訓練窗 (2016-01-29, 2021-12-30]；16 條路徑＝位移 0～3 × {C*, +10, +20, +30 萬}。
  python3 -I -B train.py          正式（門禁全過才跑；輸出 results_train.json、FROZEN.txt、FROZEN.sha256）
  python3 -I -B train.py --dry    合成資料（n07blib.DryEnv，seed 268），輸出到 scratchpad/n07b/dry/train；不讀任何真實資料、不算任何真實報酬
每格須同時通過：T0-E0、T0-MECH（對 RND5_HALF）、T0-RB、T0-CUR、T0-K7、T0-OFF（條文見 PREREG 第六節；12/16 加「四個位移各自中位數差都 > 0」）。
選格：全過者取 T0-E0 中位數最高；同分依 ≥ +0.25pp 路徑數，再依登記順序。沒有任何格全過 → FROZEN 寫「無」，validate.py 拒跑。
門禁：PREREG、CODE_TRAIN.sha256、DEPS_TRAIN.sha256、程式與 CSTAR／FCAP 結果已 commit、資料雜湊、K8、帳本（N07b 序 405；N、N_upper 嚴格讀法）、
  結果檔已存在即拒跑、RUN_LOG_TRAIN 未完成即拒跑、禁跑時段、固定文字代號掃描在正式開始前。"""
import sys, json, time, argparse, resource, gc
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import n07blib as L                                          # noqa: E402
import fcaplib as FL                                          # noqa: E402

rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)


def gates():
    if L.blocked_time():
        raise L.Refuse('禁跑時段')
    L.check_prereg(); got = L.check_code()
    L.check_committed(L.CODE_FILES + (L.CODE_LOCK, L.DEPS_LOCK, 'PREREG.txt', 'PREREG.sha256'))
    L.refuse_if_exists(H / 'results_train.json', H / 'FROZEN.txt', H / 'FROZEN.sha256')
    if L.unfinished('train'):
        raise L.Refuse('RUN_LOG_TRAIN 有 train 正式開始而無正式完成：須總監決定是否重跑')
    L.k8(extra=(L.AG / 'n04_regime_base' / 'n04lib.py', H / 'fcaplib.py', H / 'fcap.py'))
    g = L.check_data()
    cstar, csha = L.read_cstar()
    lg = L.ledger()
    leak = FL.leaks_in_obj(L.FIXED_TEXTS, tuple(str(x) for x in range(1000, 10000)))
    if leak:
        raise L.Refuse('固定文字含疑似代號')
    return dict(code=got, data=g, cstar=cstar, cstar_sha256=csha, ledger=lg, git_head=L.head_commit())


def run(env, cstar, out_dir, dry):
    t0 = time.time()
    a, b = L.train_window(env)
    PATHS = L.paths_of(cstar)
    keys = [L.path_key(s, c) for _, s, c in PATHS]
    shift_of = {L.path_key(s, c): s for _, s, c in PATHS}
    M = {x: {} for x in ('E0', 'CUR', 'RB_HALF', 'RND5_HALF') + L.CELLS}
    rnd_detail = {}
    conv = {c: {} for c in L.CELLS}
    for pi, s, cap in PATHS:
        k = L.path_key(s, cap)
        M['E0'][k] = L.metrics(env.e0(s, cap)[0], a, b)
        M['CUR'][k] = L.metrics(env.cur(cap)[0], a, b)
        M['RB_HALF'][k] = L.metrics(env.rb_half(s, cap)[0], a, b)
        for c in L.CELLS:
            nav, lg, st, mix, cv = env.cell(c, s, cap)
            M[c][k] = L.metrics(nav, a, b); conv[c][k] = cv
        rv = []
        for gi in range(L.N_RND):
            nav = env.cell('RND5_HALF', s, cap, rnd_seed=L.RND_SEED(pi, gi))[0]
            rv.append(L.metrics(nav, a, b))
        M['RND5_HALF'][k] = dict(cagr=float(np.median([x['cagr'] for x in rv])), sharpe=float(np.median([x['sharpe'] for x in rv])),
                                 dd=float(np.median([x['dd'] for x in rv])))
        rnd_detail[k] = dict(cagr_min=float(min(x['cagr'] for x in rv)), cagr_max=float(max(x['cagr'] for x in rv)), n=len(rv))
        gc.collect()
        print('路徑', k, f'{time.time()-t0:.0f}s', rss(), 'MB', flush=True)
    col = lambda x, f: {k: M[x][k][f] for k in keys}
    main = L.path_key(0, float(cstar))
    # ---- T0-OFF
    segs = L.off_segments(env.ON, env.TA, env.TB)
    t0_off = bool(len(segs) >= 2 and sum(j - i + 1 for i, j in segs) >= 20)
    res = dict(PREREG_sha256=L.PREREG_SHA, dry=dry, window=[str(a.date()), str(b.date())], cstar=cstar, paths=keys, metrics=M, rnd_detail=rnd_detail,
               convergence={c: {k: v[-1] for k, v in conv[c].items()} for c in L.CELLS}, n_off_segments_train=len(segs),
               n_off_days_train=int(sum(j - i + 1 for i, j in segs)), cells={})
    for c in L.CELLS:
        pe = L.pairs(col(c, 'cagr'), col('E0', 'cagr'), keys, shift_of)
        pm = L.pairs(col(c, 'cagr'), col('RND5_HALF', 'cagr'), keys, shift_of)
        pc = L.pairs(col(c, 'cagr'), col('CUR', 'cagr'), keys, shift_of)
        pr = L.pairs(col(c, 'sharpe'), col('RB_HALF', 'sharpe'), keys, shift_of)
        dd_ok = bool(M[c][main]['dd'] >= M['E0'][main]['dd'] - 0.02)
        # ---- T0-K7（主跑：拿掉對 E0 貢獻最大的一段 off）
        nav_c = env.cell(c, 0, float(cstar))[0]; nav_e = env.e0(0, float(cstar))[0]
        contrib = L.seg_contrib(nav_c, nav_e, env, a, b)
        if contrib:
            top = max(contrib, key=lambda x: contrib[x])
            nav_k7 = env.cell(c, 0, float(cstar), drop_seg=top)[0]
            k7 = float(L.cagr(nav_k7, a, b) - L.cagr(nav_e, a, b))
        else:
            top, k7 = None, float('nan')
        # 另報（不判定）：主跑成本 ×2、滑價壓力、下市 ×0；Memmel 標準誤
        rep = dict(costx2=L.cagr(env.cell(c, 0, float(cstar), cost='strict_x2')[0], a, b) - L.cagr(env.e0(0, float(cstar), cost='strict_x2')[0], a, b),
                   slip_stress=L.cagr(env.cell(c, 0, float(cstar), xslip=L.STRESS_XSLIP)[0], a, b) - L.cagr(nav_e, a, b),
                   delist_zero=L.cagr(env.cell(c, 0, float(cstar), delist_zero=True)[0], a, b) - L.cagr(nav_e, a, b),
                   sharpe_diff_se_vs_e0=L.jk_memmel_se(nav_c.loc[a:b].pct_change(), nav_e.loc[a:b].pct_change()))
        G = dict(T0_E0=L.gate_count(pe, 1.0, 'n_ge025') and dd_ok, T0_MECH=L.gate_count(pm, 1.0, 'n_ge025'), T0_RB=bool(pr['median'] >= 0),
                 T0_CUR=L.gate_count(pc, 1.0, 'n_ge025'), T0_K7=bool(np.isfinite(k7) and k7 > 0), T0_OFF=t0_off)
        res['cells'][c] = dict(vs_e0=pe, main_dd_ok=dd_ok, vs_rnd5=pm, vs_cur=pc, sharpe_vs_rb=pr, k7=dict(dropped_segment=top, diff_after=k7),
                               reported=rep, gates={k: bool(v) for k, v in G.items()}, all_pass=bool(all(G.values())))
    passed = [c for c in L.CELLS if res['cells'][c]['all_pass']]
    order = sorted(passed, key=lambda c: (res['cells'][c]['vs_e0']['median'], res['cells'][c]['vs_e0']['n_ge025'], -L.CELLS.index(c)), reverse=True)
    fz = order[0] if order else None
    tvol = None
    if fz is not None:
        nv = env.cell(fz, 0, float(cstar))[0]
        r = np.log(nv.loc[a:b]).diff().dropna()
        tvol = float(r.std(ddof=1) * np.sqrt(252))
    res['selection'] = dict(passed=passed, order=order, frozen=fz, BENCH01_TARGET_VOL=tvol,
                            note=L.FIXED_TEXTS['notes'][0])
    res['meta'] = dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=rss())
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / 'results_train.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    rsha = L.sha(out_dir / 'results_train.json')
    return res, rsha


def write_frozen(res, rsha, meta, out_dir):
    fz = res['selection']['frozen']
    lines = ['N07b 凍結格（訓練段 2016-02～2021-12；之後不得換格；驗證期只跑一次）',
             f'PREREG_sha256 {L.PREREG_SHA}',
             f'CODE_TRAIN_sha256 {L.sha(L.H / L.CODE_LOCK) if not res["dry"] else "DRY"}',
             f'CSTAR {res["cstar"]}',
             f'CSTAR_sha256 {meta.get("cstar_sha256", "DRY")}',
             f'results_train.json sha256 {rsha}',
             f'FROZEN_CELL {fz if fz else "無"}',
             f'BENCH01_TARGET_VOL {res["selection"]["BENCH01_TARGET_VOL"]!r}（凍結格主跑 C*、位移 0，訓練窗日對數報酬 std×√252）',
             'GATES ' + json.dumps({c: res['cells'][c]['gates'] for c in L.CELLS}, ensure_ascii=False),
             (L.FIXED_TEXTS['notes'][3] if not fz else '驗證期須有總監放行檔 RELEASE_validate.txt')]
    txt = '\n'.join(lines) + '\n'
    (out_dir / 'FROZEN.txt').write_text(txt, encoding='utf-8')
    fsha = L.sha(out_dir / 'FROZEN.txt')
    (out_dir / 'FROZEN.sha256').write_text(f'{fsha}  FROZEN.txt\n', encoding='utf-8')
    return fsha


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--dry', action='store_true'); ap.add_argument('--seed', type=int, default=268)
    a = ap.parse_args()
    if a.dry:
        out = L.SCR / 'dry' / 'train' / f'seed{a.seed}'
        for n in ('results_train.json', 'FROZEN.txt', 'FROZEN.sha256'):
            if (out / n).exists():
                (out / n).unlink()
        env = L.DryEnv(train=True, seed=a.seed)
        res, rsha = run(env, 1_200_000, out, True)
        fsha = write_frozen(res, rsha, {}, out)
        print('dry ok', out, rsha[:12], fsha[:12], json.dumps({c: res['cells'][c]['gates'] for c in L.CELLS}, ensure_ascii=False))
        return
    try:
        meta = gates()
    except L.Refuse as e:
        L.run_log(f'train 拒跑：{e}'); sys.exit(f'拒跑：{e}')
    env = L.RealEnv(train=True)
    L.check_deps()
    L.run_log(f'train 正式開始：CODE_TRAIN {L.sha(H / L.CODE_LOCK)[:12]}，C* {meta["cstar"]}')
    res, rsha = run(env, meta['cstar'], H, False)
    res_meta = dict(meta, k4=env.k4, rf_last=env.RF_LAST)
    (H / 'results_train_meta.json').write_text(json.dumps(res_meta, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    fsha = write_frozen(res, rsha, meta, H)
    L.run_log(f'train 正式完成：results_train.json {rsha}，FROZEN {fsha}，凍結格 {res["selection"]["frozen"]}')
    print('done', rsha, fsha, res['selection'])


if __name__ == '__main__':
    main()
