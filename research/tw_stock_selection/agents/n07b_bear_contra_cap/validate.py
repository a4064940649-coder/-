#!/usr/bin/env python3
"""N07b 驗證段（PREREG 第七、八節；只在 FROZEN 有凍結格時跑，且只跑一次）。驗證窗 (2021-12-30, 2026-10-22]。
  python3 -I -B validate.py          正式：FROZEN.txt／results_train.json 已 commit、雜湊互相對照（MON V3）；總監放行檔 RELEASE_validate.txt
  python3 -I -B validate.py --dry    合成資料（DryEnv），凍結格當作 CT12_HALF，輸出到 scratchpad/n07b/dry/validate；不讀任何真實資料
順序（MON V2）：先做會拒跑的檢查——全期連續主跑 → σ* 與 FROZEN 比對（只用訓練窗）→ 策略序列日期與 benchlib 市場日曆逐日相同 → B-VOL judge；
  judge 出錯即停下、記未完成，不留已算出的數字（D-465 X1）。都過才算 16 條路徑。
重新起跑：只保留營收月份 ≥ 2021-12 的 SURGE 進場；每條路徑、每個格子與 RND5 每一組各自縮放起始資金（最多 6 次、取誤差最小；超過 ±1% 逐條列出；
  任何一條、任何一組超過 ±5% 即停下回報；MON V4、R2008 D-331 ③）。
  RND5 迭代不收斂只列出、不剔除，每種情境超過 800 組的 1% 或同情境同路徑超過 2 組即停；機制關與成本關含與不含不收斂的組兩個都要過
  （D-465、PREREG_ADDENDUM_1.txt）。先算「等比例動」；沒有不通過才接著用「張數不動」重算每一關，任一關不過即不通過（D-466 ①）。
  RND5 於驗證窗第一次建籃前以同一種子重建亂數（MON V1）。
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
ERR_STOP = 0.05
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
    L.check_committed(L.CODE_FILES + (L.CODE_LOCK, L.DEPS_LOCK, 'PREREG.txt', 'PREREG.sha256', L.ADDENDUM, L.ADDENDUM2, L.ADDENDUM3, 'FROZEN.txt', 'FROZEN.sha256', 'results_train.json', L.K_CHECKS))
    FZ = read_frozen()
    if FZ['frozen'] is None:
        raise L.Refuse('凍結格「無」：沒有任何格全過訓練關卡，驗證期不跑（PREREG 第六節）')
    # MON V3：FROZEN 內的程式、依賴、PREREG、訓練結果雜湊與現檔比對；凍結格與 results_train.json 一致且 all_pass
    if FZ['code_sha'] != L.sha(H / L.CODE_LOCK) or FZ['deps_sha'] != L.sha(H / L.DEPS_LOCK) or FZ['prereg_sha'] != L.PREREG_SHA \
            or FZ['rtrain_sha'] != L.sha(H / 'results_train.json'):
        raise L.Refuse('FROZEN 記錄的 CODE_TRAIN／DEPS_TRAIN／PREREG／results_train.json 雜湊與現檔不符')
    rt = json.loads((H / 'results_train.json').read_text(encoding='utf-8'))
    if rt['selection']['frozen'] != FZ['frozen'] or not rt['cells'][FZ['frozen']]['all_pass'] \
            or rt['selection']['picked'] != FZ['frozen'] or rt['selection']['lots_passed'] is not True:
        raise L.Refuse('FROZEN 的凍結格與 results_train.json 不一致，或該格未全過訓練關卡')
    cstar, csha = L.read_cstar()
    if cstar != FZ['cstar'] or csha != FZ['cstar_sha']:
        raise L.Refuse('C* 或 CSTAR.txt sha256 與 FROZEN 不符')
    rel = L.require_release(FZ['sha256'])
    lg = L.ledger(); L.require_lots_booked()
    if int(rel['N_UPPER']) != lg['N_upper']:
        raise L.Refuse(f'放行檔 N_UPPER {rel["N_UPPER"]} ≠ 帳尾 N_upper {lg["N_upper"]}')
    L.refuse_if_exists(*(H / n for n in OUTS + ('UNFINISHED_validate.txt',)))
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
    """記錄每一次縮放誤差（所有格子與 RND5 每一組）。超過 ±5% 任一組即停（D-465 D4）；RND5 不收斂另記，停止規則見 RndFlags。"""
    def __init__(self, n_rnd):
        self.errs = {}
        self.gap = L.RndFlags(n_rnd)

    def __call__(self, name, fn, cap, tb, rnd=None):
        """rnd：RND5 傳 (情境, 路徑, 組序)。"""
        gaps = []

        def g(c):
            o = fn(c)
            if rnd:
                gaps.append(float(o[4][-1]))
            return o
        out, err = rescaled(g, cap, tb)
        self.errs[name] = float(err)
        if not abs(err) <= ERR_STOP:                              # 缺值也停
            raise L.Refuse(f'重新起跑資金縮放誤差超過 ±5%：{name}（{err:+.2%}）')
        if rnd and max(gaps) > L.GAP_STOP:                        # 任何一次嘗試不收斂就列入（非隨機的也是任何一次就停）
            self.gap.add(*rnd, dict(max_gap=max(gaps), adopted_gap=float(out[4][-1])))
        return out

    def summary(self):
        v = np.array(list(self.errs.values()))
        return dict(n=int(len(v)), max_abs=float(np.max(np.abs(v))) if len(v) else None, n_over_1pct=int((np.abs(v) > 0.01).sum()),
                    over_1pct=sorted(k for k, e in self.errs.items() if abs(e) > 0.01))


def pre_checks(env, FZ, out_dir, dry):
    """MON V2：先算全期連續主跑，σ* 比對、日曆逐日比對、judge；任何一項失敗即停。"""
    fz, cstar = FZ['frozen'], FZ['cstar']
    idx = env.idx; TB, DE = idx[env.TB], idx[-1]
    navc = env.cell(fz, 0, float(cstar))[0]
    sr = navc.loc[idx[env.A['t0']]:].pct_change().dropna()
    out = dict(series_first=str(sr.index[0].date()), series_n=int(len(sr)))
    if dry:
        out.update(skipped_in_dry=True, _judge=dict(dry=True, verdict='乾跑'))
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
    jj, beat = bvol(env, navc)
    out['_judge'] = jj                                            # 全部跑完才寫檔（D-465 X1）
    bv = dict(verdict=jj.get('verdict'), beat=jj.get('beat'), beat_provisional=jj.get('beat_provisional'), file='bvol_judge.json')
    try:                                                         # 成本 ×2 另報 B-VOL（只報告）
        j2 = bvol(env, env.cell(fz, 0, float(cstar), cost='strict_x2')[0])[0]
        bv['costx2_report'] = dict(verdict=j2.get('verdict'), beat=j2.get('beat'), beat_provisional=j2.get('beat_provisional'))
    except L.Refuse as e:
        bv['costx2_report'] = dict(status='judge 未完成' if 'judge' in str(e) else '不收斂', error=str(e))
    out['bvol'] = bv
    env.clear_cache()
    return out, beat, navc


def bvol(env, navc):
    """B-VOL：凍結格全期連續主跑的 judge。回傳 (judge 全文, beat；None＝暫定)。"""
    BL, idx = env.BL, env.idx; TB, DE = idx[env.TB], idx[-1]
    sr = navc.loc[idx[env.A['t0']]:].pct_change().dropna()
    try:
        j = BL.judge(sr, idx[env.TA], TB, idx[idx > TB][0], DE, strategy_start=sr.index[0], strategy_sha256=BL.series_sha256(sr), p_adj=None)
        jj = json.loads(BL.judge_json(j))
    except Exception as e:
        raise L.Refuse(f'judge 未完成：{type(e).__name__}')
    return jj, (jj.get('beat') if jj.get('beat') is not None else (None if jj.get('beat_provisional') else False))


def floor_dsr(navm, env, TB, DE, N_full, N_upper):
    """底線 S1～S5 與 DSR（N、N_upper）。"""
    idx = env.idx; nv = navm.loc[TB:]
    mo = nv.resample('ME').last()
    yr0 = pd.concat([pd.Series([nv.iloc[0]], index=[nv.index[0]]), nv.resample('YE').last()]).pct_change().dropna()
    r12 = (mo / mo.shift(12) - 1).dropna()
    rd = nv.pct_change().dropna(); rfv = pd.Series(env.RF, index=idx).reindex(rd.index)
    ex = rd - rfv
    sr_ann = float(ex.mean() / ex.std(ddof=1) * np.sqrt(252)); sk, ku = float(ex.skew()), float(ex.kurt() + 3.0)
    S = dict(S1=bool(L.cagr(navm, TB, DE) >= 0.06), S2=bool(float((mo / mo.cummax() - 1).min()) >= -0.20),
             S3=bool(int((yr0 < 0).sum()) <= 3 and float(yr0.min()) >= -0.10), S4=bool(float((r12 > 0).mean()) >= 0.80) if len(r12) else False,
             S5=bool(sr_ann >= 0.8))
    d_full, d_up = L.dsr(sr_ann, len(ex), N_full, skew=sk, kurt=ku), L.dsr(sr_ann, len(ex), N_upper, skew=sk, kurt=ku)
    return S, dict(sr_ann=sr_ann, T=len(ex), skew=sk, kurt=ku, N=N_full, N_upper=N_upper, dsr_N=d_full, dsr_N_upper=d_up, passed=bool(d_full >= 0.95 and d_up >= 0.95))


def run(env, FZ, out_dir, dry, N_full, N_upper):
    t0 = time.time()
    out_dir.mkdir(parents=True, exist_ok=True)
    fz, cstar = FZ['frozen'], FZ['cstar']; cap0 = float(cstar)
    idx = env.idx; TB, DE = idx[env.TB], idx[-1]
    pre, bvol_beat, navc_cont = pre_checks(env, FZ, out_dir, dry)
    judge_out = pre.pop('_judge', None)
    PATHS = L.paths_of(cstar)
    keys = [L.path_key(s, c) for _, s, c in PATHS]
    shift_of = {L.path_key(s, c): s for _, s, c in PATHS}
    segs = {k: (pd.Timestamp(a_), pd.Timestamp(b_)) for k, (a_, b_) in L.SEGV.items()}
    SC = Scale(len(PATHS) * L.N_RND)                              # 每種情境的 RND5 組數（一般、禁買、成本 ×2，各有兩種口徑）
    main = L.path_key(0, cap0)

    def mtx(nav):
        return dict(cagr=L.cagr(nav, TB, DE), dd=L.maxdd(nav, TB, DE), sharpe=L.sharpe(nav, TB, DE),
                    seg={k: L.maxdd(nav, a_, b_) for k, (a_, b_) in segs.items()})
    # ---- 主跑（位移 0、C*）重新起跑：V3 禁買名單（衛星＋籃子合併；買進月份 ≥ 2022-01；記代號與月份，Q20）
    navm, lgm, stm, mixm, _ = SC('main|fz', lambda c: env.cell(fz, 0, c, fresh=True), cap0, TB)
    rows = []; vfm = VALID_FROM_MONTH if not dry else str(TB.date())[:7]      # 乾跑的合成日期較早，改用該窗起點，才走得到禁買
    for r in (lgm[lgm['why'] != 'open_end'].itertuples() if len(lgm) else []):
        if str(r.ent_date)[:7] >= vfm:
            rows.append(dict(kind='sat', j=int(r.j), code=str(env.codes[int(r.j)]), month=str(r.ent_date)[:7], pnl=float(r.pnl)))
    for sp in mixm['spells']:
        if sp['why'] != 'open_end' and env.A['IDX'][sp['ent_t']][:7] >= vfm:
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
    nav_e = SC('main|E0', lambda c: env.e0(0, c, fresh=True), cap0, TB)[0]
    contrib = L.seg_contrib(navm, nav_e, env, TB, DE)
    top = max(contrib, key=lambda x: contrib[x]) if contrib else None
    # ---- 對照 E0、CUR（沒有籃子，兩種口徑共用）
    SAVE, BRET, BW = {}, {}, {}
    SAVE['main_fresh'] = navm.loc[TB:]; BRET[fz] = pd.Series(mixm['bret'], index=idx).loc[TB:]
    BW[fz] = [[str(idx[x['t']].date()), x['weight']] for x in mixm['builds'] if not x['skipped'] and x['t'] > env.TB]
    BASE = {x: {} for x in ('CUR', 'E0', 'E0|x2', 'CUR|x2')}
    for pi, s, cap in PATHS:
        k = L.path_key(s, cap)
        o_cur = SC(f'CUR|{k}', lambda c: env.cur(c, fresh=True), cap, TB)
        BASE['CUR'][k] = mtx(o_cur[0])
        if k == main:
            SAVE['CUR_fresh'] = o_cur[0].loc[TB:]
        BASE['CUR|x2'][k] = mtx(SC(f'CUR|x2|{k}', lambda c: env.cur(c, fresh=True, cost='strict_x2'), cap, TB)[0])
        BASE['E0'][k] = mtx(SC(f'E0|{k}', lambda c: env.e0(s, c, fresh=True), cap, TB)[0])
        BASE['E0|x2'][k] = mtx(SC(f'E0|x2|{k}', lambda c: env.e0(s, c, fresh=True, cost='strict_x2'), cap, TB)[0])
        env.clear_cache()
    b2 = dict(fz_ratio=[], rnd_weight_diff=[]); ban_rep = {}; CL = L.CoverLog(idx, TB, DE)

    def arms(lots):
        """16 條路徑：凍結格與 RND5 的一般、禁買、成本 ×2。lots：張數不動；禁買名單沿用等比例動的（補充檔甲 2）。回傳 (R, 排除不收斂組後的 RND5, 主跑)。"""
        kw = dict(fresh=True, lots=True) if lots else dict(fresh=True)
        px = f'{L.LOTS}|' if lots else ''
        R = {**BASE, **{x: {} for x in (fz, 'RND5_HALF', f'{fz}|blk', 'RND5_HALF|blk', f'{fz}|x2', 'RND5_HALF|x2')}}
        REX = {x: {} for x in ('RND5_HALF', 'RND5_HALF|blk', 'RND5_HALF|x2')}
        first = None
        for pi, s, cap in PATHS:
            if not dry:
                L.pause_if_blocked('validate')
            k = L.path_key(s, cap)
            o = SC(f'{px}{fz}|{k}', lambda c: env.cell(fz, s, c, **kw), cap, TB)
            R[fz][k] = mtx(o[0])
            if k == main:
                first = o
            fzb = {x['t']: x for x in o[3]['builds'] if not x['skipped'] and x['t'] > env.TB}
            ob = SC(f'{px}{fz}|blk|{k}', lambda c: env.cell(fz, s, c, ban=ban, block=block, **kw), cap, TB)
            R[f'{fz}|blk'][k] = mtx(ob[0])
            ox = SC(f'{px}{fz}|x2|{k}', lambda c: env.cell(fz, s, c, cost='strict_x2', **kw), cap, TB)
            R[f'{fz}|x2'][k] = mtx(ox[0])
            rv, rvb, rvx = [], [], []
            for gi in range(L.N_RND):
                if not dry:
                    L.pause_if_blocked('validate')                # MON N5
                sd = L.RND_SEED(pi, gi)
                o2 = SC(f'{px}RND5|{k}|{gi}', lambda c: env.cell('RND5_HALF', s, c, rnd_seed=sd, **kw), cap, TB, rnd=(f'{px}一般', k, gi))
                rv.append(mtx(o2[0]))
                if not lots:
                    if k == main:                                 # MON N3：主跑 RND5 50 組的重新起跑淨值與籃子日報酬
                        SAVE[f'RND5_g{gi:02d}'] = o2[0].loc[TB:]
                        BRET[f'RND5_g{gi:02d}'] = pd.Series(o2[3]['bret'], index=idx).loc[TB:]
                        BW[f'RND5_g{gi:02d}'] = [[str(idx[x['t']].date()), x['weight']] for x in o2[3]['builds'] if not x['skipped'] and x['t'] > env.TB]
                    rb = {x['t']: x for x in o2[3]['builds'] if not x['skipped'] and x['t'] > env.TB}
                    b2['rnd_weight_diff'] += [fzb[t]['weight'] - rb[t]['weight'] for t in fzb if t in rb]     # MON Q21：依建籃日配對
                o3 = SC(f'{px}RND5|blk|{k}|{gi}', lambda c: env.cell('RND5_HALF', s, c, rnd_seed=sd, ban=ban, block=block, **kw), cap, TB, rnd=(f'{px}禁買', k, gi))
                o4 = SC(f'{px}RND5|x2|{k}|{gi}', lambda c: env.cell('RND5_HALF', s, c, rnd_seed=sd, cost='strict_x2', **kw), cap, TB, rnd=(f'{px}成本x2', k, gi))
                rvb.append(mtx(o3[0])); rvx.append(mtx(o4[0]))
                if lots:
                    for nm, z in (('RND5|一般', o2), ('RND5|禁買', o3), ('RND5|成本x2', o4)):
                        CL.add(nm, z[3])
            for nm, tag, lst in (('RND5_HALF', '一般', rv), ('RND5_HALF|blk', '禁買', rvb), ('RND5_HALF|x2', '成本x2', rvx)):
                R[nm][k] = L.rnd_median(lst)
                REX[nm][k] = L.rnd_median([x for gi, x in enumerate(lst) if not SC.gap.flagged(f'{px}{tag}', k, gi)])
            if lots:
                for nm, z in (('凍結格|一般', o), ('凍結格|禁買', ob), ('凍結格|成本x2', ox)):
                    CL.add(nm, z[3])
            else:
                ban_rep[k] = L.ban_report(ob[3]['builds'], env.TB)
                b2['fz_ratio'] += [x['bought'] / x['target'] if x['target'] > 0 else 0.0 for x in fzb.values()]
            env.clear_cache(); gc.collect()
            print(px + '路徑', k, f'{time.time()-t0:.0f}s', rss(), 'MB', flush=True)
        return R, REX, first

    def evaluate(R, REX, nav0, lots):
        """一種口徑的全部關卡（B-VOL 除外）。"""
        R_all = {**R, **{f'{x}|ex': v for x, v in REX.items()}}
        col = lambda x, f, sub=None: {k: (R_all[x][k][f] if sub is None else R_all[x][k][f][sub]) for k in keys}
        pr = lambda x, y, f='cagr', sub=None: L.pairs(col(x, f, sub), col(y, f, sub), keys, shift_of)

        def vset(b_, b_blk):
            p = dict(valid=pr(fz, b_), blk=pr(f'{fz}|blk', b_blk), seg={sg: pr(fz, b_, 'seg', sg) for sg in segs})
            V = dict(V1=bool(p['valid']['npos'] >= L.GATE_N and p['valid']['all_shifts_positive']), V2=bool(p['valid']['median'] >= 2.0),
                     V3=bool(p['blk']['median'] > 0), V4=bool(all(p['seg'][sg]['median'] >= -2.0 for sg in segs)))
            return p, V
        p_cur, V_cur = vset('CUR', 'CUR')
        p_mech, V_all = vset('RND5_HALF', 'RND5_HALF|blk')
        p_mech_ex, V_ex = vset('RND5_HALF|ex', 'RND5_HALF|blk|ex')
        V_mech = L.both(V_all, V_ex)                              # D-465 D3
        pe = pr(fz, 'E0'); pe_seg = {sg: pr(fz, 'E0', 'seg', sg) for sg in segs}
        V_e0 = bool(pe['npos'] >= L.GATE_N and pe['all_shifts_positive'] and pe['median'] >= 1.0 and all(pe_seg[sg]['median'] >= -2.0 for sg in segs))
        x2_m, x2_mx, x2_e, x2_c = pr(f'{fz}|x2', 'RND5_HALF|x2'), pr(f'{fz}|x2', 'RND5_HALF|x2|ex'), pr(f'{fz}|x2', 'E0|x2'), pr(f'{fz}|x2', 'CUR|x2')
        cost_ok = bool(x2_m['median'] > 0 and x2_mx['median'] > 0 and x2_e['median'] > 0)
        k7 = float('nan')
        if top is not None:
            kw = dict(fresh=True, drop_seg=top, **(dict(lots=True) if lots else {}))
            o7 = SC(f'{L.LOTS}|main|K7' if lots else 'main|K7', lambda c: env.cell(fz, 0, c, **kw), cap0, TB)
            if lots:
                CL.add('凍結格|拿掉最大一段', o7[3])
            k7 = float(L.cagr(o7[0], TB, DE) - L.cagr(nav_e, TB, DE))
        S, D = floor_dsr(nav0, env, TB, DE, N_full, N_upper)
        G = dict(vs_cur=bool(all(V_cur.values())), mech=bool(all(V_mech.values())), V_E0=V_e0, V_K7=bool(np.isfinite(k7) and k7 > 0), costx2=cost_ok,
                 floor=bool(all(S.values())), dsr=D['passed'])
        return dict(G=G, V_cur=V_cur, V_mech=V_mech, V_all=V_all, V_ex=V_ex, S=S, D=D, k7=k7,
                    pairs=dict(vs_cur=p_cur, vs_rnd5=p_mech, vs_e0=pe, vs_e0_seg=pe_seg, costx2=dict(vs_rnd5=x2_m, vs_e0=x2_e, vs_cur_V2_report=x2_c)),
                    excluding=dict(vs_rnd5=p_mech_ex, costx2_vs_rnd5=x2_mx))
    R, REX, _ = arms(False)
    J = evaluate(R, REX, navm, False)
    stress = {nm: L.cagr(SC(f'main|{nm}', lambda c: env.cell(fz, 0, c, fresh=True, **kw), cap0, TB)[0], TB, DE) - L.cagr(nav_e, TB, DE)
              for nm, kw in (('slip', dict(xslip=L.STRESS_XSLIP)), ('delist_zero', dict(delist_zero=True)))}
    beat = bvol_beat if not dry else None
    status_prop = L.verdict_status(beat, *J['G'].values())
    # ---- D-466 ①：等比例動沒有不通過，才用張數不動核每一關；只能讓過變不過
    status, lots = status_prop, dict(run=False, note='等比例動已不通過，張數不動不跑')
    if status_prop != '不通過' or (dry and env.force_lots):
        lbeat = None
        oc = env.cell(fz, 0, cap0, lots=True); CL.add('凍結格|全期連續', oc[3], a=idx[env.A['t0']])
        if not dry:
            lbeat = bvol(env, oc[0])[1]; env.clear_cache()
        R2, REX2, o0 = arms(True)
        J2 = evaluate(R2, REX2, o0[0], True)
        s2 = L.verdict_status(lbeat, *J2['G'].values())
        status = L.verdict_status(beat, *J['G'].values(), lbeat, *J2['G'].values())
        lots = dict(run=True, status=s2, gates=dict(gate1_bvol=lbeat, **J2['G']), vs_cur=J2['V_cur'], mech_all=J2['V_all'], mech_excluding=J2['V_ex'],
                    minus_control=J2['pairs'], minus_control_excluding=J2['excluding'], k7_diff_after=J2['k7'],
                    minus_proportional={x: L.pairs({k: R2[y][k]['cagr'] for k in keys}, {k: R[y][k]['cagr'] for k in keys}, keys, shift_of)
                                        for x, y in (('一般', fz), ('禁買', f'{fz}|blk'), ('成本x2', f'{fz}|x2'))},
                    cover_by_basket=CL.d, note='只能讓題目不通過；不作對外主要數字（D-466 ①）')
        SAVE[f'{L.LOTS}_fresh'] = o0[0].loc[TB:]
    fr = np.array(b2['fz_ratio']); wd = np.array(b2['rnd_weight_diff'])
    res = dict(PREREG_sha256=L.PREREG_SHA, ADDENDUM_sha256=L.ADDENDUM_SHA, ADDENDUM2_sha256=L.ADDENDUM2_SHA, ADDENDUM3_sha256=L.ADDENDUM3_SHA, FROZEN_sha256=FZ['sha256'], dry=dry, frozen=fz, cstar=cstar, window=[str(TB.date()), str(DE.date())],
               pre_checks=pre, paths=keys, rescale=SC.summary(), rescale_errs=SC.errs, metrics=R, V3_block=top5,
               rnd5_gap=dict(rule='D-465、D-466、PREREG_ADDENDUM_1.txt', judged=L.JUDGED, **SC.gap.summary()),
               both_versions=dict(mech_all=J['V_all'], mech_excluding=J['V_ex'], excluding=J['excluding'], metrics_excluding=REX),
               side_report=L.side_report(lgm, mixm, idx, TB, DE), ban_report=ban_rep, lots_check=lots,
               pairs=J['pairs'], k7=dict(dropped_segment=top, diff_after=J['k7']), stress_report=stress, floor_S1_S5=J['S'], dsr=J['D'],
               pbo=dict(value=None, note='2 格；是否可算由 MON 依 MT_SPEC 第三節判定'), build_weights_main=BW,
               report_b2=dict(build_ratio_median=float(np.median(fr)) if len(fr) else None, n_builds=int(len(fr)),
                              note_cstar=('C* 在驗證期股價水位下不足以建滿籃子' if len(fr) and float(np.median(fr)) < 0.6 else None),
                              weight_diff_vs_rnd5_median_pp=float(np.median(wd) * 100) if len(wd) else None,
                              note_exposure=('曝險未對齊' if len(wd) and abs(float(np.median(wd))) > 0.10 else None)),
               verdict=dict(gate1_bvol=beat, gate2_vs_cur=dict(**J['V_cur'], passed=J['G']['vs_cur']), mech_vs_rnd5=dict(**J['V_mech'], passed=J['G']['mech']),
                            V_E0=J['G']['V_E0'], V_K7=J['G']['V_K7'], costx2=J['G']['costx2'], floor=J['G']['floor'], dsr=J['G']['dsr'],
                            status_proportional=status_prop, status_lots=lots.get('status'), status=status,
                            note=L.FIXED_TEXTS['notes'][1] + '；' + L.FIXED_TEXTS['notes'][2]),
               meta=dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=rss()))
    L.save_json(out_dir / 'results.json', res)
    L.save_json(out_dir / 'bvol_judge.json', judge_out)
    SAVE['e0_fresh'] = nav_e.loc[TB:]
    L.save_csv(out_dir / 'VALID_NAVS.csv.gz', pd.DataFrame(SAVE))
    L.save_csv(out_dir / 'VALID_NAVS_CONT.csv.gz', navc_cont.to_frame('frozen_continuous'))     # MON N3：凍結格全期連續淨值（供重算 judge）
    L.save_csv(out_dir / 'VALID_BASKET_RET.csv.gz', pd.DataFrame(BRET))
    L.save_csv(out_dir / 'BASKET_TRADES_VALID.csv', pd.DataFrame(trades_v, columns=['code', 'date', 'side', 'lots', 'price', 'ntd', 'cost_ntd']), index=False)
    L.check_saved(out_dir, OUTS)
    return res


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--dry', action='store_true'); ap.add_argument('--seed', type=int, default=268)
    a = ap.parse_args()
    if a.dry:
        out = L.SCR / 'dry' / 'validate' / f'seed{a.seed}'
        for n in OUTS + ('results_meta.json',):
            if (out / n).exists():
                (out / n).unlink()
        env = L.DryEnv(train=False, seed=a.seed)
        FZ = dict(frozen='CT12_HALF', cstar=1_200_000, tvol=None, sha256='DRY', cstar_sha='DRY')
        res = run(env, FZ, out, True, 6547, 12401); L.save_json(out / 'results_meta.json', dict(frozen=FZ, k4=env.k4))
        print('dry ok', out, res['verdict']['status'], json.dumps(res['rescale'], ensure_ascii=False)[:200])
        return
    with L.prestart('validate'):
        meta = gates()
        L.plain(meta)                                             # 先確認存得了，免得算完才失敗
        env = L.RealEnv(train=False)
        L.check_inputs(env)
    L.start_watchdog('validate')
    L.run_log(f'validate 正式開始：CODE_TRAIN {L.sha(H / L.CODE_LOCK)[:12]}，FROZEN {meta["frozen"]["sha256"][:12]}')
    try:
        res = run(env, meta['frozen'], H, False, meta['ledger']['N'], meta['ledger']['N_upper'])
        L.save_json(H / 'results_meta.json', dict(meta, k4=env.k4, data_files=getattr(env, 'files', None), archive_head=getattr(env, 'archive_head', None)))
    except Exception as e:                                        # D-465 X1
        L.mark_unfinished('validate', str(e) if isinstance(e, L.Refuse) else type(e).__name__); sys.exit('停止：未完成，見 RUN_LOG_TRAIN.txt')
    L.run_log(f'validate 正式完成：results.json {L.sha(H / "results.json")}，判定 {res["verdict"]["status"]}')
    print('done', res['verdict'])


if __name__ == '__main__':
    main()
