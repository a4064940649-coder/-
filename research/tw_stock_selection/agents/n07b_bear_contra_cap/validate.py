#!/usr/bin/env python3
"""N07b 驗證段（PREREG 第七、八節；只在 FROZEN 有凍結格時跑，且只跑一次）。驗證窗 (2021-12-30, 2026-10-22]。
  python3 -I -B validate.py          正式：FROZEN.txt／results_train.json 已 commit、雜湊互相對照（MON V3）；總監放行檔 RELEASE_validate.txt
  python3 -I -B validate.py --dry    合成資料（DryEnv），凍結格當作 CT12_HALF，輸出到 scratchpad/n07b/dry/validate；不讀任何真實資料
順序（MON V2）：先做會拒跑的檢查——全期連續主跑 → σ* 與 FROZEN 比對（只用訓練窗）→ 策略序列日期與 benchlib 市場日曆逐日相同 → B-VOL judge；
  judge 出錯即存已算部分、標「judge 未完成」、停下回報。都過才算 16 條路徑。
重新起跑：只保留營收月份 ≥ 2021-12 的 SURGE 進場；每條路徑、每個格子與 RND5 每一組各自縮放起始資金（最多 6 次、取誤差最小；超過 ±1% 逐條列出；
  判定路徑超過 ±5% 即停下回報；MON V4、R2008 D-331 ③）。RND5 於驗證窗第一次建籃前以同一種子重建亂數（MON V1）。
判定（全部成立才通過）：B-VOL、0050 V1～V4、機制關（對 RND5）V1～V4、V-E0、V-K7、成本 ×2（機制 V2 > 0、V-E0 中位數 > 0）、底線 S1～S5、DSR（N 與 N_upper 都 ≥ 0.95）。"""
import sys, json, time, argparse, resource, gc, re
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import n07blib as L                                          # noqa: E402
import fcaplib as FL                                          # noqa: E402

rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
VALID_FROM_MONTH = '2022-01'
OUTS = ('results.json', 'bvol_judge.json', 'VALID_NAVS.csv.gz', 'VALID_NAVS_CONT.csv.gz', 'BASKET_TRADES_VALID.csv', 'VALID_BASKET_RET.csv.gz')


def read_frozen(here=H):
    f, s = here / 'FROZEN.txt', here / 'FROZEN.sha256'
    if L.sha(f) != s.read_text().split()[0]:
        raise L.Refuse('FROZEN.txt 與 FROZEN.sha256 不符')
    t = f.read_text(encoding='utf-8')
    g = lambda k: re.search(rf'{re.escape(k)} (\S+)', t).group(1)
    tv = re.search(r'BENCH01_TARGET_VOL (\S+?)（', t).group(1)
    fz = g('FROZEN_CELL')
    return dict(frozen=None if fz == '無' else fz, tvol=float(tv) if tv != 'None' else None, cstar=int(g('CSTAR')), cstar_sha=g('CSTAR_sha256'),
                code_sha=g('CODE_TRAIN_sha256'), deps_sha=g('DEPS_TRAIN_sha256'), prereg_sha=g('PREREG_sha256'), rtrain_sha=g('results_train.json sha256'),
                sha256=L.sha(f))


def gates():
    if L.blocked_time():
        raise L.Refuse('禁跑時段')
    L.check_prereg(); got = L.check_code()
    L.check_committed(L.CODE_FILES + (L.CODE_LOCK, L.DEPS_LOCK, 'PREREG.txt', 'PREREG.sha256', 'FROZEN.txt', 'FROZEN.sha256', 'results_train.json', L.K_CHECKS))
    FZ = read_frozen()
    if FZ['frozen'] is None:
        raise L.Refuse('凍結格「無」：沒有任何格全過訓練關卡，驗證期不跑（PREREG 第六節）')
    # MON V3：FROZEN 內的程式、依賴、PREREG、訓練結果雜湊與現檔比對；凍結格與 results_train.json 一致且 all_pass
    if FZ['code_sha'] != L.sha(H / L.CODE_LOCK) or FZ['deps_sha'] != L.sha(H / L.DEPS_LOCK) or FZ['prereg_sha'] != L.PREREG_SHA \
            or FZ['rtrain_sha'] != L.sha(H / 'results_train.json'):
        raise L.Refuse('FROZEN 記錄的 CODE_TRAIN／DEPS_TRAIN／PREREG／results_train.json 雜湊與現檔不符')
    rt = json.loads((H / 'results_train.json').read_text(encoding='utf-8'))
    if rt['selection']['frozen'] != FZ['frozen'] or not rt['cells'][FZ['frozen']]['all_pass']:
        raise L.Refuse('FROZEN 的凍結格與 results_train.json 不一致，或該格未全過訓練關卡')
    cstar, csha = L.read_cstar()
    if cstar != FZ['cstar'] or csha != FZ['cstar_sha']:
        raise L.Refuse('C* 或 CSTAR.txt sha256 與 FROZEN 不符')
    rel = L.require_release(FZ['sha256'])
    lg = L.ledger()
    if int(rel['N_UPPER']) != lg['N_upper']:
        raise L.Refuse(f'放行檔 N_UPPER {rel["N_UPPER"]} ≠ 帳尾 N_upper {lg["N_upper"]}')
    L.refuse_if_exists(*(H / n for n in OUTS))
    if L.unfinished('validate'):
        raise L.Refuse('RUN_LOG_TRAIN 有 validate 正式開始而無正式完成：須總監決定是否重跑')
    L.k8(extra=(L.AG / 'n04_regime_base' / 'n04lib.py', H / 'fcaplib.py', H / 'fcap.py'))
    g = L.check_data()
    leak = FL.leaks_in_obj(L.FIXED_TEXTS, tuple(str(x) for x in range(1000, 10000)))
    if leak:
        raise L.Refuse('固定文字含疑似代號')
    return dict(code=got, data=g, frozen=FZ, release=rel, ledger=lg, git_head=L.head_commit())


def rescaled(fn, cap, tb, tries=6, tol=0.01):
    """MON V4：最多 6 次，取 |nav(TB)÷cap−1| 最小的一次；回傳 (結果, 誤差)。"""
    c = cap; best = None
    for _ in range(tries):
        out = fn(c)
        v = float(out[0].loc[tb]); err = v / cap - 1
        if best is None or abs(err) < abs(best[1]):
            best = (out, err)
        if abs(err) < tol:
            break
        c = c * cap / v
    return best


class Scale:
    """記錄每一次縮放誤差（所有格子與 RND5 每一組）。"""
    def __init__(self):
        self.errs = {}

    def __call__(self, name, fn, cap, tb):
        out, err = rescaled(fn, cap, tb)
        self.errs[name] = float(err)
        if abs(err) > 0.05:                                       # MON N6：主跑、各路徑、RND5 每一組都在範圍內
            raise L.Refuse(f'重新起跑資金縮放誤差超過 ±5%：{name}（{err:+.2%}）')
        return out

    def summary(self):
        v = np.array(list(self.errs.values()))
        return dict(n=int(len(v)), max_abs=float(np.max(np.abs(v))) if len(v) else None, n_over_1pct=int((np.abs(v) > 0.01).sum()),
                    over_1pct=sorted(k for k, e in self.errs.items() if abs(e) > 0.01))


def pre_checks(env, FZ, out_dir, dry):
    """MON V2：先算全期連續主跑，σ* 比對、日曆逐日比對、judge；任何一項失敗即停（judge 失敗另存已算部分）。"""
    fz, cstar = FZ['frozen'], FZ['cstar']
    idx = env.idx; TB, DE = idx[env.TB], idx[-1]
    navc = env.cell(fz, 0, float(cstar))[0]
    sr = navc.loc[idx[env.A['t0']]:].pct_change().dropna()
    out = dict(series_first=str(sr.index[0].date()), series_n=int(len(sr)))
    if dry:
        out.update(skipped_in_dry=True)
        return out, None, navc
    BL = env.BL
    sig_j = BL.sigma_star_from_returns(sr, idx[env.TA], TB)[0]
    if FZ['tvol'] is None or abs(sig_j / FZ['tvol'] - 1) >= 1e-9:
        raise L.Refuse('judge 的訓練窗波動與 FROZEN 的 BENCH01_TARGET_VOL 不符')
    cal = BL.load_calendar_and_e50()[0]
    cal = cal[(cal >= sr.index[0]) & (cal <= DE)]
    if not sr.index.equals(cal):
        raise L.Refuse(f'策略序列日期與 benchlib 市場日曆不一致（策略 {len(sr)}、日曆 {len(cal)}）')
    out.update(sigma_train=sig_j, frozen_tvol=FZ['tvol'], calendar_equal=True)
    try:
        j = BL.judge(sr, idx[env.TA], TB, idx[idx > TB][0], DE, strategy_start=sr.index[0], strategy_sha256=BL.series_sha256(sr), p_adj=None)
        jj = json.loads(BL.judge_json(j))
    except Exception as e:
        (out_dir / 'results.json').write_text(json.dumps(dict(status='judge 未完成', error=f'{type(e).__name__}: {e}', pre=out), ensure_ascii=False, indent=1), encoding='utf-8')
        raise L.Refuse(f'judge 未完成：{type(e).__name__}')
    (out_dir / 'bvol_judge.json').write_text(json.dumps(jj, ensure_ascii=False, indent=1), encoding='utf-8')
    bv = dict(verdict=jj.get('verdict'), beat=jj.get('beat'), beat_provisional=jj.get('beat_provisional'), file='bvol_judge.json')
    beat = jj.get('beat') if jj.get('beat') is not None else (None if jj.get('beat_provisional') else False)
    try:                                                         # 成本 ×2 另報 B-VOL（只報告）
        sr2 = env.cell(fz, 0, float(cstar), cost='strict_x2')[0].loc[idx[env.A['t0']]:].pct_change().dropna()
        j2 = json.loads(BL.judge_json(BL.judge(sr2, idx[env.TA], TB, idx[idx > TB][0], DE, strategy_start=sr2.index[0], strategy_sha256=BL.series_sha256(sr2), p_adj=None)))
        bv['costx2_report'] = dict(verdict=j2.get('verdict'), beat=j2.get('beat'), beat_provisional=j2.get('beat_provisional'))
    except Exception as e:
        bv['costx2_report'] = dict(error=f'{type(e).__name__}: {e}')
    out['bvol'] = bv
    env.clear_cache()
    return out, beat, navc


def run(env, FZ, out_dir, dry, N_full, N_upper):
    t0 = time.time()
    out_dir.mkdir(parents=True, exist_ok=True)
    fz, cstar = FZ['frozen'], FZ['cstar']
    idx = env.idx; TB, DE = idx[env.TB], idx[-1]
    pre, bvol_beat, navc_cont = pre_checks(env, FZ, out_dir, dry)
    PATHS = L.paths_of(cstar)
    keys = [L.path_key(s, c) for _, s, c in PATHS]
    shift_of = {L.path_key(s, c): s for _, s, c in PATHS}
    segs = {k: (pd.Timestamp(a_), pd.Timestamp(b_)) for k, (a_, b_) in L.SEGV.items()}
    SC = Scale()

    def mtx(nav):
        return dict(cagr=L.cagr(nav, TB, DE), dd=L.maxdd(nav, TB, DE), sharpe=L.sharpe(nav, TB, DE),
                    seg={k: L.maxdd(nav, a_, b_) for k, (a_, b_) in segs.items()})
    # ---- 主跑（位移 0、C*）重新起跑：V3 禁買名單（衛星＋籃子合併；買進月份 ≥ 2022-01；記代號與月份，Q20）
    navm, lgm, stm, mixm, _ = SC('main|fz', lambda c: env.cell(fz, 0, c, fresh=True), float(cstar), TB)
    rows = []
    for r in (lgm[lgm['why'] != 'open_end'].itertuples() if len(lgm) else []):
        if str(r.ent_date)[:7] >= VALID_FROM_MONTH:
            rows.append(dict(kind='sat', j=int(r.j), code=str(env.codes[int(r.j)]), month=str(r.ent_date)[:7], pnl=float(r.pnl)))
    for sp in mixm['spells']:
        if sp['why'] != 'open_end' and env.A['IDX'][sp['ent_t']][:7] >= VALID_FROM_MONTH:
            rows.append(dict(kind='basket', j=int(sp['j']), code=str(env.codes[int(sp['j'])]), month=env.A['IDX'][sp['ent_t']][:7], pnl=float(sp['pnl_ntd'])))
    top5 = sorted(rows, key=lambda x: -x['pnl'])[:5]
    ban = {(x['j'], x['month']) for x in top5}
    month_rows = {}
    for i, d in enumerate(env.A['IDX']):
        month_rows.setdefault(d[:7], []).append(i)
    block = {}
    for j, m in ban:
        if m in month_rows:
            block.setdefault(j, []).append((min(month_rows[m]), max(month_rows[m])))
    trades_v = [dict(code=str(env.codes[t['j']]), date=str(idx[t['t']].date()), side=t['side'], lots=t['lots'], price=t['price'], ntd=t['ntd'], cost_ntd=t['cost_ntd'])
                for t in mixm['trades'] if idx[t['t']] > TB]
    # ---- 16 條路徑
    SAVE, BRET, BW = {}, {}, {}
    SAVE['main_fresh'] = navm.loc[TB:]; BRET[fz] = pd.Series(mixm['bret'], index=idx).loc[TB:]
    BW[fz] = [[str(idx[x['t']].date()), x['weight']] for x in mixm['builds'] if not x['skipped'] and x['t'] > env.TB]
    names = ('CUR', 'E0', fz, 'RND5_HALF', f'{fz}|blk', 'RND5_HALF|blk', f'{fz}|x2', 'RND5_HALF|x2', 'E0|x2', 'CUR|x2')
    R = {x: {} for x in names}
    b2 = dict(fz_ratio=[], rnd_weight_diff=[])
    for pi, s, cap in PATHS:
        if not dry:
            L.pause_if_blocked('validate')
        k = L.path_key(s, cap)
        o_cur = SC(f'CUR|{k}', lambda c: env.cur(c, fresh=True), cap, TB)
        R['CUR'][k] = mtx(o_cur[0])
        if k == L.path_key(0, float(cstar)):
            SAVE['CUR_fresh'] = o_cur[0].loc[TB:]
        R['CUR|x2'][k] = mtx(SC(f'CUR|x2|{k}', lambda c: env.cur(c, fresh=True, cost='strict_x2'), cap, TB)[0])
        R['E0'][k] = mtx(SC(f'E0|{k}', lambda c: env.e0(s, c, fresh=True), cap, TB)[0])
        R['E0|x2'][k] = mtx(SC(f'E0|x2|{k}', lambda c: env.e0(s, c, fresh=True, cost='strict_x2'), cap, TB)[0])
        o = SC(f'{fz}|{k}', lambda c: env.cell(fz, s, c, fresh=True), cap, TB)
        R[fz][k] = mtx(o[0])
        fzb = {x['t']: x for x in o[3]['builds'] if not x['skipped'] and x['t'] > env.TB}
        R[f'{fz}|blk'][k] = mtx(SC(f'{fz}|blk|{k}', lambda c: env.cell(fz, s, c, fresh=True, ban=ban, block=block), cap, TB)[0])
        R[f'{fz}|x2'][k] = mtx(SC(f'{fz}|x2|{k}', lambda c: env.cell(fz, s, c, fresh=True, cost='strict_x2'), cap, TB)[0])
        rv, rvb, rvx = [], [], []
        for gi in range(L.N_RND):
            if not dry:
                L.pause_if_blocked('validate')                    # MON N5
            sd = L.RND_SEED(pi, gi)
            o2 = SC(f'RND5|{k}|{gi}', lambda c: env.cell('RND5_HALF', s, c, fresh=True, rnd_seed=sd), cap, TB)
            rv.append(mtx(o2[0]))
            if k == L.path_key(0, float(cstar)):                  # MON N3：主跑 RND5 50 組的重新起跑淨值與籃子日報酬
                SAVE[f'RND5_g{gi:02d}'] = o2[0].loc[TB:]
                BRET[f'RND5_g{gi:02d}'] = pd.Series(o2[3]['bret'], index=idx).loc[TB:]
                BW[f'RND5_g{gi:02d}'] = [[str(idx[x['t']].date()), x['weight']] for x in o2[3]['builds'] if not x['skipped'] and x['t'] > env.TB]
            rb = {x['t']: x for x in o2[3]['builds'] if not x['skipped'] and x['t'] > env.TB}
            b2['rnd_weight_diff'] += [fzb[t]['weight'] - rb[t]['weight'] for t in fzb if t in rb]     # MON Q21：依建籃日配對
            rvb.append(mtx(SC(f'RND5|blk|{k}|{gi}', lambda c: env.cell('RND5_HALF', s, c, fresh=True, rnd_seed=sd, ban=ban, block=block), cap, TB)[0]))
            rvx.append(mtx(SC(f'RND5|x2|{k}|{gi}', lambda c: env.cell('RND5_HALF', s, c, fresh=True, rnd_seed=sd, cost='strict_x2'), cap, TB)[0]))
        for nm, lst in (('RND5_HALF', rv), ('RND5_HALF|blk', rvb), ('RND5_HALF|x2', rvx)):
            R[nm][k] = dict(cagr=float(np.median([x['cagr'] for x in lst])), dd=float(np.median([x['dd'] for x in lst])),
                            sharpe=float(np.median([x['sharpe'] for x in lst])), seg={sg: float(np.median([x['seg'][sg] for x in lst])) for sg in segs})
        b2['fz_ratio'] += [x['bought'] / x['target'] if x['target'] > 0 else 0.0 for x in fzb.values()]
        env.clear_cache(); gc.collect()
        print('路徑', k, f'{time.time()-t0:.0f}s', rss(), 'MB', flush=True)
    col = lambda x, f, sub=None: {k: (R[x][k][f] if sub is None else R[x][k][f][sub]) for k in keys}

    def vset(a_, b_, a_blk, b_blk, v2min=2.0):
        p = dict(valid=L.pairs(col(a_, 'cagr'), col(b_, 'cagr'), keys, shift_of), blk=L.pairs(col(a_blk, 'cagr'), col(b_blk, 'cagr'), keys, shift_of),
                 seg={sg: L.pairs(col(a_, 'seg', sg), col(b_, 'seg', sg), keys, shift_of) for sg in segs})
        V = dict(V1=bool(p['valid']['npos'] >= L.GATE_N and p['valid']['all_shifts_positive']), V2=bool(p['valid']['median'] >= v2min),
                 V3=bool(p['blk']['median'] > 0), V4=bool(all(p['seg'][sg]['median'] >= -2.0 for sg in segs)))
        return p, V
    p_cur, V_cur = vset(fz, 'CUR', f'{fz}|blk', 'CUR')
    p_mech, V_mech = vset(fz, 'RND5_HALF', f'{fz}|blk', 'RND5_HALF|blk')
    pe = L.pairs(col(fz, 'cagr'), col('E0', 'cagr'), keys, shift_of)
    pe_seg = {sg: L.pairs(col(fz, 'seg', sg), col('E0', 'seg', sg), keys, shift_of) for sg in segs}
    V_e0 = bool(pe['npos'] >= L.GATE_N and pe['all_shifts_positive'] and pe['median'] >= 1.0 and all(pe_seg[sg]['median'] >= -2.0 for sg in segs))
    x2_mech = L.pairs(col(f'{fz}|x2', 'cagr'), col('RND5_HALF|x2', 'cagr'), keys, shift_of)
    x2_e0 = L.pairs(col(f'{fz}|x2', 'cagr'), col('E0|x2', 'cagr'), keys, shift_of)
    x2_cur = L.pairs(col(f'{fz}|x2', 'cagr'), col('CUR|x2', 'cagr'), keys, shift_of)
    cost_ok = bool(x2_mech['median'] > 0 and x2_e0['median'] > 0)
    nav_e = SC('main|E0', lambda c: env.e0(0, c, fresh=True), float(cstar), TB)[0]
    contrib = L.seg_contrib(navm, nav_e, env, TB, DE)
    if contrib:
        top = max(contrib, key=lambda x: contrib[x])
        k7 = float(L.cagr(SC('main|K7', lambda c: env.cell(fz, 0, c, fresh=True, drop_seg=top), float(cstar), TB)[0], TB, DE) - L.cagr(nav_e, TB, DE))
    else:
        top, k7 = None, float('nan')
    V_k7 = bool(np.isfinite(k7) and k7 > 0)
    stress = dict(slip=L.cagr(SC('main|slip', lambda c: env.cell(fz, 0, c, fresh=True, xslip=L.STRESS_XSLIP), float(cstar), TB)[0], TB, DE) - L.cagr(nav_e, TB, DE),
                  delist_zero=L.cagr(SC('main|delist0', lambda c: env.cell(fz, 0, c, fresh=True, delist_zero=True), float(cstar), TB)[0], TB, DE) - L.cagr(nav_e, TB, DE))
    nv = navm.loc[TB:]
    mo = nv.resample('ME').last()
    yr0 = pd.concat([pd.Series([nv.iloc[0]], index=[nv.index[0]]), nv.resample('YE').last()]).pct_change().dropna()
    r12 = (mo / mo.shift(12) - 1).dropna()
    rd = nv.pct_change().dropna(); rfv = pd.Series(env.RF, index=idx).reindex(rd.index)
    ex = rd - rfv
    S = dict(S1=bool(L.cagr(navm, TB, DE) >= 0.06), S2=bool(float((mo / mo.cummax() - 1).min()) >= -0.20),
             S3=bool(int((yr0 < 0).sum()) <= 3 and float(yr0.min()) >= -0.10), S4=bool(float((r12 > 0).mean()) >= 0.80) if len(r12) else False,
             S5=bool(float(ex.mean() / ex.std(ddof=1) * np.sqrt(252)) >= 0.8))
    sr_ann = float(ex.mean() / ex.std(ddof=1) * np.sqrt(252)); sk, ku = float(ex.skew()), float(ex.kurt() + 3.0)
    d_full, d_up = L.dsr(sr_ann, len(ex), N_full, skew=sk, kurt=ku), L.dsr(sr_ann, len(ex), N_upper, skew=sk, kurt=ku)
    dsr_ok = bool(d_full >= 0.95 and d_up >= 0.95)
    passed_cur, passed_mech = bool(all(V_cur.values())), bool(all(V_mech.values()))
    status = L.verdict_status(bvol_beat if not dry else None, passed_cur, passed_mech, V_e0, V_k7, cost_ok, bool(all(S.values())), dsr_ok)
    fr = np.array(b2['fz_ratio']); wd = np.array(b2['rnd_weight_diff'])
    res = dict(PREREG_sha256=L.PREREG_SHA, FROZEN_sha256=FZ['sha256'], dry=dry, frozen=fz, cstar=cstar, window=[str(TB.date()), str(DE.date())],
               pre_checks=pre, paths=keys, rescale=SC.summary(), rescale_errs=SC.errs, metrics=R, V3_block=top5,
               pairs=dict(vs_cur=p_cur, vs_rnd5=p_mech, vs_e0=pe, vs_e0_seg=pe_seg, costx2=dict(vs_rnd5=x2_mech, vs_e0=x2_e0, vs_cur_V2_report=x2_cur)),
               k7=dict(dropped_segment=top, diff_after=k7), stress_report=stress, floor_S1_S5=S,
               dsr=dict(sr_ann=sr_ann, T=len(ex), skew=sk, kurt=ku, N=N_full, N_upper=N_upper, dsr_N=d_full, dsr_N_upper=d_up, passed=dsr_ok),
               pbo=dict(value=None, note='2 格；是否可算由 MON 依 MT_SPEC 第三節判定'), build_weights_main=BW,
               report_b2=dict(build_ratio_median=float(np.median(fr)) if len(fr) else None, n_builds=int(len(fr)),
                              note_cstar=('C* 在驗證期股價水位下不足以建滿籃子' if len(fr) and float(np.median(fr)) < 0.6 else None),
                              weight_diff_vs_rnd5_median_pp=float(np.median(wd) * 100) if len(wd) else None,
                              note_exposure=('曝險未對齊' if len(wd) and abs(float(np.median(wd))) > 0.10 else None)),
               verdict=dict(gate1_bvol=bvol_beat, gate2_vs_cur=dict(**V_cur, passed=passed_cur), mech_vs_rnd5=dict(**V_mech, passed=passed_mech),
                            V_E0=V_e0, V_K7=V_k7, costx2=cost_ok, floor=bool(all(S.values())), dsr=dsr_ok, status=status,
                            note=L.FIXED_TEXTS['notes'][1] + '；' + L.FIXED_TEXTS['notes'][2]),
               meta=dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=rss()))
    (out_dir / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    SAVE['e0_fresh'] = nav_e.loc[TB:]
    pd.DataFrame(SAVE).to_csv(out_dir / 'VALID_NAVS.csv.gz')
    navc_cont.to_frame('frozen_continuous').to_csv(out_dir / 'VALID_NAVS_CONT.csv.gz')     # MON N3：凍結格全期連續淨值（供重算 judge）
    pd.DataFrame(BRET).to_csv(out_dir / 'VALID_BASKET_RET.csv.gz')
    pd.DataFrame(trades_v, columns=['code', 'date', 'side', 'lots', 'price', 'ntd', 'cost_ntd']).to_csv(out_dir / 'BASKET_TRADES_VALID.csv', index=False)
    for n in ('results.json', 'VALID_NAVS.csv.gz', 'VALID_NAVS_CONT.csv.gz', 'VALID_BASKET_RET.csv.gz', 'BASKET_TRADES_VALID.csv'):
        if (out_dir / n).stat().st_size > 5 * 1024 * 1024:
            raise L.Refuse(f'{n} > 5MB')
    return res


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--dry', action='store_true'); ap.add_argument('--seed', type=int, default=268)
    a = ap.parse_args()
    if a.dry:
        out = L.SCR / 'dry' / 'validate' / f'seed{a.seed}'
        for n in OUTS:
            if (out / n).exists():
                (out / n).unlink()
        env = L.DryEnv(train=False, seed=a.seed)
        FZ = dict(frozen='CT12_HALF', cstar=1_200_000, tvol=None, sha256='DRY', cstar_sha='DRY')
        res = run(env, FZ, out, True, 6547, 12401)
        print('dry ok', out, res['verdict']['status'], json.dumps(res['rescale'], ensure_ascii=False)[:200])
        return
    try:
        meta = gates()
    except L.Refuse as e:
        L.run_log(f'validate 拒跑：{e}'); sys.exit(f'拒跑：{e}')
    env = L.RealEnv(train=False)
    L.check_deps()
    L.start_watchdog('validate')
    L.run_log(f'validate 正式開始：CODE_TRAIN {L.sha(H / L.CODE_LOCK)[:12]}，FROZEN {meta["frozen"]["sha256"][:12]}')
    try:
        res = run(env, meta['frozen'], H, False, meta['ledger']['N'], meta['ledger']['N_upper'])
    except L.Refuse as e:
        L.run_log(f'validate 停止：{e}'); sys.exit(f'停止：{e}')
    (H / 'results_meta.json').write_text(json.dumps(dict(meta, k4=env.k4), ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    L.run_log(f'validate 正式完成：results.json {L.sha(H / "results.json")}，判定 {res["verdict"]["status"]}')
    print('done', res['verdict'])


if __name__ == '__main__':
    main()
