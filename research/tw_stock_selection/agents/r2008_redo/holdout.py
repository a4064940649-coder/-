#!/usr/bin/env python3
"""R2008 保留窗判定（PREREG 第七節、七之二、第八節；只跑一次）。
  python3 -I -B holdout.py              正式跑：需放行檔 RELEASE_holdout.txt（MON H1）
  python3 -I -B holdout.py --dry        K4／MON H8：不載入面板，策略淨值換成亂數（R.dry_seed，可重現），0050 用真實含息序列；輸出 scratchpad/r2008/dry，檢查後刪除
門禁（K5、K9）：PERIODS、PREREG、資料版本、CODE.sha256、DEPS.sha256；FROZEN.txt＋FROZEN.sha256、DEV_RESULTS.json 已 commit；
  凍結格不是「無」時 P_SEG_RESULTS.json 已 commit（順序 dev → P 段 → 保留窗）；放行檔 RELEASE_holdout.txt（總監寫入並 commit；DECISION、PROGRAM、FROZEN_SHA256、CODE_SHA256、N_UPPER）；RUN_LOG。
除權息主口徑 DIV-U1；全期連續面板（不截斷）。保留窗＝PERIODS HOLDOUT_START～HOLDOUT_END，重新起跑（r2008lib.rescaled_holdout：起始資金縮放使 HOLDOUT_START 收盤淨值＝名目資金；
  誤差 ±1% 內才停，最多 6 次，超過即停報總監，MON 六之 (2)）。報告須註明：本題「持股狀態沿用」，與 S25、S77 的空手起跑不同，不可直接比。
凍結格「無」（5.4）→ 只跑 E0、CUR、B-VOL 描述，不判定；B-VOL 用 E0 的 σ*（MON H3）。
第一關 B-VOL：benchlib.judge（v1.5 唯一入口）；策略序列＝凍結格主跑（200 萬、位移 0）自 DEV_START 起的扣成本日簡單報酬，對齊到 benchlib 市場日曆（面板沒有的日子報酬記 0）；
  訓練段 (DEV_START, DEV_END]、評估窗 [DEV_END 次一市場日, HOLDOUT_END]；declared_sigma＝FROZEN σ*。benchlib 在訓練段 ≥ 504 日時自行重算 σ*，
  輸出實際用的 σ* 與 FROZEN 的相對差；超過 0.5% 即停（MON H4，事前寫死）。p_adj 未給 → 依 judge 規格只能「暫定」。
第二關 0050（對 CUR＝0050 含息，保留窗重新起跑；判定路徑 12 條；年化 245 日口徑）：
  V1 年化差 > 0 的路徑 ≥ 9/12；V2 中位數 ≥ +2pp；V3 禁買「重新起跑那條主跑自己在保留窗」已平倉損益最大的 5 筆（整段持有期禁買；MON H5）後，主跑年化差 > 0；
  V4 兩段空頭（2022-01-03～2022-12-30；2024-07-01～2025-04-30）段內最大回撤成對差（格 − CUR）的判定路徑中位數不深於 −2pp。
成本 ×2：V2 中位數仍 > 0（必要）。壓力情境（PREREG 第七節「必報」；MON H7；**解讀**：PREREG 未定義壓力情境，只報告、不新增判定規則）：
  (a) 成本 ×2、(b) 全期漲跌幅 10%（v2 口徑）、(c) 晚 1～3 天下單（＝位移 1～3 的判定路徑）；採最保守的寫法＝各情境 V2 中位數取最差者並列。
多重測試：DSR（longlib.dsr；凍結格主跑保留窗日報酬）用全帳最新累計 N（帳本最後一列；MON H2）與帳尾 N_upper（程式自讀「對帳備註」的最新記錄，須與放行檔 N_UPPER 相同，不同即停；MON R9）；
  **兩者都 ≥ 0.95 才算過**（PREREG 第 290 行、D-012）；PBO 取 DEV_RESULTS（K＝36）。
判定三種狀態（MON H6）：任一已定的條件不過 →「不通過」；其餘都過但第一關暫定 →「暫定」；全部過 →「通過」。
對現行 E0：只報告、不判定；並列保留窗年化、MDD、Sharpe、對 B-VOL 判定。底線 S1～S5（agents/mix07/SUCCESS_CRITERIA.md）照實報告。
回撤報告（第八節）、「100 萬帳戶做不做得到」段一併輸出。保留窗淨值另存 HOLDOUT_NAVS.csv.gz（供 MON 重算）。
措辭（寫死）：即使全部通過，只能寫「從 2008～2018 機械挑出的規則，在已看過的 2019～2026 未被否證」。"""
import sys, json, time, resource, gc, math, shutil
from pathlib import Path
from types import SimpleNamespace
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import r2008lib as R                                    # noqa: E402

DRY = '--dry' in sys.argv
OD = R.dry_dir('holdout') if DRY else H
OD.mkdir(parents=True, exist_ok=True)
OUT = OD / 'HOLDOUT_RESULTS.json'
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t_all = time.time()
PER = R.read_periods()
R.check_prereg()
B = R.benchlib()
sys.path.insert(0, str(R.AG / 'long_base_v3'))
h0, h1 = pd.Timestamp(PER.HOLDOUT_START), pd.Timestamp(PER.HOLDOUT_END)
d0, d1 = pd.Timestamp(PER.DEV_START), pd.Timestamp(PER.DEV_END)

if not DRY:
    R.check_data(); R.check_code()
    FZ = R.read_frozen()
    for f in ('FROZEN.txt', 'DEV_RESULTS.json'):
        if not R.committed(H / f):
            raise R.Refuse(f'K5：{f} 尚未 commit')
    if FZ['frozen'] is not None and not ((H / 'P_SEG_RESULTS.json').exists() and R.committed(H / 'P_SEG_RESULTS.json')):
        raise R.Refuse('P 段結果尚未 commit（順序：dev → P 段 → 保留窗）')
    R.refuse_if_exists(OUT, H / 'HOLDOUT_NAVS.csv.gz')
    REL = R.require_release('holdout', frozen_sha=FZ['sha256'])
    N_FULL, SEQ_LAST, SEQ_MINE = R.ledger_N('R2008')
    N_UPPER, SEQ_NU = R.ledger_N_upper()                 # MON R9：自讀帳尾，並與放行檔核對
    if int(REL['N_UPPER']) != N_UPPER:
        raise R.Refuse(f'MON R9：放行檔 N_UPPER {REL["N_UPPER"]} ≠ 帳尾 N_upper {N_UPPER}（序 {SEQ_NU}）')
    DEVR = json.loads((H / 'DEV_RESULTS.json').read_text())
    R.set_div('U1')
    T = R.engine()
    R.check_deps()
    R.run_log_start('holdout')
    P, U = T.panel()
    Z, _F = R.scores(P, 'B2'); del _F; gc.collect()
    IDX = P.IDX
    E50 = pd.Series(P.E50, index=IDX)

    def RUN(cell, cap, s, cost='strict', block=None, version='v3'):
        if version != 'v3':
            T._set_version(version)
        try:
            return R.run_cell(T, P, U, Z, cell, cap, s, cost=cost, block=block)
        finally:
            if version != 'v3':
                T._set_version('v3')
else:
    REL = dict(DECISION='D-dry', N_UPPER='12370'); N_UPPER = 12370; N_FULL, SEQ_LAST, SEQ_MINE = 6531, 'dry', 'dry'
    IDX = pd.DatetimeIndex(pd.read_csv(R.AG / 'long_base_v3' / 'base_daily_v3.csv.gz', usecols=['date'], parse_dates=['date'])['date'])
    e = B.load_calendar_and_e50()[3]
    E50 = e.reindex(IDX.union(e.index)).ffill().reindex(IDX)

    def RUN(cell, cap, s, cost='strict', block=None, version='v3'):
        g = R.dry_seed(R.CELLS.index(cell) + 1, R.PATHS.index((cap, s)) + 1 if (cap, s) in R.PATHS else 99, int(cost == 'x2'), int(bool(block)), int(version == 'v2'))
        lr = g.normal(0.0004, 0.013, len(IDX) - 1)
        nav = pd.Series(cap * np.exp(np.r_[0, np.cumsum(lr)]), index=IDX)
        k = 40; ent = np.sort(g.integers(1, len(IDX) - 30, k)); ext = ent + g.integers(5, 25, k)
        lg = pd.DataFrame(dict(why=['E0'] * k, j=g.integers(0, 50, k), ent_t=ent, exit_t=ext, ent_date=IDX[ent], pnl=g.normal(1e4, 5e4, k)))
        return SimpleNamespace(nav=nav, lg=lg)
    fake_dev = RUN('A2-B1-C3-D2', *R.MAIN).nav.loc[d0:d1]
    sig_fake = R.bvol_dev(B, fake_dev, d0, d1)['sigma_star']
    FZ = dict(frozen='A2-B1-C3-D2', sigma_star=sig_fake, sha256='dry')
    DEVR = dict(report_cells={R.CURRENT: dict(sigma_star=R.bvol_dev(B, RUN(R.CURRENT, *R.MAIN).nav.loc[d0:d1], d0, d1)['sigma_star'])},
                PBO=dict(pbo=0.4, overfit=False))

cur = E50.loc[h0:h1] / E50.loc[h0]
fz = FZ['frozen']
RESCALE_FLAGS = []


def rescale(cell, cap, s, cost='strict', block=None, version='v3'):
    """r2008lib.rescaled_holdout（唯一一份；MON R8、建議 4），引擎＝RUN（乾跑可替換）。> ±1% 照用並列出。
       MON M4（D-336）：只有「凍結格、漲跌幅照現行 v3」的判定路徑（含成本 ×2 與 V3，這兩項進判定）誤差 > ±5% 才停；
       E0（凍結格不是它時）與 v2 情境只供報告，照用並列入 rescale_over_1pct。"""
    stop = bool(cell == fz and version == 'v3' and (cap, s) in R.JUDGE_PATHS)
    hn, err, r, npass, flag = R.rescaled_holdout(None, None, None, None, cell, cap, s, h0, cost=cost, block=block,
                                                judge_path=stop, run=RUN, version=version)
    if flag:
        RESCALE_FLAGS.append(dict(cell=cell, path=R.pkey(cap, s), cost=cost, version=version, err=err, passes=npass))
    return hn.loc[h0:h1], err, r


def hstats(n):
    return dict(cagr=R.cagr245(n), mdd=R.mdd(n), sharpe=R.sharpe245(R.logret(n).to_numpy()))


def paths_of(cell, cost='strict', version='v3'):
    out, navs, resid, runs = {}, {}, {}, {}
    for cap, s in R.PATHS:
        hn, res_, rr = rescale(cell, cap, s, cost=cost, version=version)
        k = R.pkey(cap, s)
        out[k] = dict(**hstats(hn), diff_vs_cur=R.cagr245(hn) - R.cagr245(cur), v4={b: R.bear_dd(hn, *ab) - R.bear_dd(cur, *ab) for b, ab in R.V4_BEARS.items()})
        navs[k] = hn; resid[k] = res_
        if (cap, s) == R.MAIN:
            runs[k] = rr
        else:
            del rr
        gc.collect()
    return out, navs, resid, runs


def judge_main(cell, sigma):
    nav = RUN(cell, *R.MAIN).nav.loc[d0:]
    cal = B.load_calendar_and_e50()[0]
    cal = cal[(cal >= d0) & (cal <= nav.index[-1])]
    navc = nav.reindex(nav.index.union(cal)).ffill().reindex(cal)
    sr = navc.pct_change().iloc[1:]
    oos0 = cal[cal > d1][0]
    j = B.judge(sr, d0, d1, oos0, h1, strategy_start=sr.index[0], strategy_sha256=B.series_sha256(sr), declared_sigma=sigma)
    jj = json.loads(json.dumps(B.judge_json(j) if hasattr(B, 'judge_json') else j, default=str))
    used = {k: float(v['sigma_star']) for k, v in j['variants'].items()} if isinstance(j, dict) and 'variants' in j else {}
    rel = {k: abs(v / sigma - 1) for k, v in used.items()}
    return dict(judge=jj, strategy_sha256=B.series_sha256(sr), oos_start=str(oos0.date()), sigma_used=used, sigma_frozen=sigma, sigma_rel_diff=rel), nav


status = R.verdict_status


res = dict(release=REL.get('DECISION'), PREREG_sha256=R.PREREG_SHA, PERIODS_sha256=PER.sha256, FROZEN_sha256=FZ['sha256'], frozen=fz, dry=DRY,
           ledger_last_seq=SEQ_LAST, ledger_R2008_seq=SEQ_MINE, N_full=N_FULL, N_upper=N_UPPER, window=[PER.HOLDOUT_START, PER.HOLDOUT_END],
           provenance=(R.provenance() if not DRY else 'dry'),
           restart_note='本題「持股狀態沿用」（起始資金縮放），與 S25、S77 的空手起跑不同，不可直接比（MON 六之 (2)）',
           wording='即使全部通過，只能寫「從 2008～2018 機械挑出的規則，在已看過的 2019～2026 未被否證」；不得寫成「樣本外證實」。')
NAVS = {'CUR': cur}
FULL = {}
cells = list(dict.fromkeys([c for c in ([fz] if fz else []) + [R.CURRENT]]))
jp = [R.pkey(c, s) for (c, s) in R.JUDGE_PATHS]
m0 = R.pkey(*R.MAIN)
for cell in cells:
    pt, nv, rs, runs = paths_of(cell)
    dif = [pt[k]['diff_vs_cur'] for k in jp]
    v4 = {b: float(np.median([pt[k]['v4'][b] for k in jp])) for b in R.V4_BEARS}
    sig = FZ['sigma_star'] if cell == fz else DEVR['report_cells'][R.CURRENT]['sigma_star']
    jm, fullnav = judge_main(cell, sig)
    FULL[cell] = fullnav
    if cell == fz:
        if 'realized' not in jm['sigma_used']:
            raise R.Refuse('MON R6：找不到 benchlib 實際用的 realized σ*：停下報總監')
        if jm['sigma_rel_diff']['realized'] > 0.005:
            raise R.Refuse(f'MON H4：benchlib 實際用的 σ* 與 FROZEN 相對差 {jm["sigma_rel_diff"]["realized"]:.4%} > 0.5%：停下報總監')
    rmain = runs[m0]
    lg = rmain.lg
    lgh = lg[(lg['why'] != 'open_end') & (pd.to_datetime(lg['ent_date']) >= h0)].sort_values('pnl', ascending=False).head(5)
    blk = {}
    for rr in lgh.itertuples():
        blk.setdefault(int(rr.j), []).append((int(rr.ent_t), int(rr.exit_t)))
    hv3, _, _ = rescale(cell, *R.MAIN, block=blk)
    v3 = R.cagr245(hv3) - R.cagr245(cur)
    rmh = R.logret(nv[m0])
    skew = float(pd.Series(rmh).skew()); kurt = float(pd.Series(rmh).kurt() + 3)
    import longlib as LB
    sr_ann = R.sharpe245(rmh.to_numpy())
    dsr_full = LB.dsr(sr_ann, len(rmh), N_FULL, skew=skew, kurt=kurt); dsr_up = LB.dsr(sr_ann, len(rmh), N_UPPER, skew=skew, kurt=kurt)
    out = dict(paths=pt, rescale_residual=rs, V1_n_pos=int(sum(x > 0 for x in dif)), V1=bool(sum(x > 0 for x in dif) >= 9),
               V2_median=float(np.median(dif)), V2=bool(np.median(dif) >= 0.02), V3_diff=float(v3), V3=bool(v3 > 0), V3_blocked_n=int(len(lgh)),
               V4_median=v4, V4=bool(all(x >= -0.02 for x in v4.values())), gate1=jm, DSR_full=dsr_full, DSR_upper=dsr_up, DSR_ok=R.dsr_pass(dsr_full, dsr_up))
    g1 = jm['judge']
    out['gate1_beat'] = g1.get('beat') if isinstance(g1, dict) else None
    if cell == fz:
        ptx, _, _, _ = paths_of(cell, cost='x2')
        dx = [ptx[k]['diff_vs_cur'] for k in jp]
        out['cost_x2_V2_median'] = float(np.median(dx)); out['cost_x2_ok'] = bool(np.median(dx) > 0)
        ptv, _, _, _ = paths_of(cell, version='v2')
        dv = [ptv[k]['diff_vs_cur'] for k in jp]
        stress = {'(a) 成本 ×2': out['cost_x2_V2_median'], '(b) 全期漲跌幅 10%（v2）': float(np.median(dv)),
                  '(c) 晚 1～3 天下單（位移 1～3 判定路徑）': float(np.median([pt[R.pkey(c, s)]['diff_vs_cur'] for (c, s) in R.JUDGE_PATHS if s > 0]))}
        out['stress_report'] = dict(note='解讀：PREREG 未定義壓力情境，只報告、不新增判定規則（MON H7）；最保守＝各情境 V2 中位數取最差者', V2_median=stress,
                                    worst=min(stress.values()))
        res['frozen_result'] = out
    else:
        res['current_E0'] = out
    for k, v in nv.items():
        NAVS[f'{cell}|{k}'] = v
    print(cell, 'done', f'{time.time() - t_all:.0f}s', rss(), 'MB', flush=True)

# B-VOL（保留窗描述；σ* 用 FROZEN，凍結「無」時用 E0 的 σ*，MON H3）
sig_b = FZ['sigma_star'] if fz else DEVR['report_cells'][R.CURRENT]['sigma_star']
Dh = B.Data(start=h0)
bvh = B.b_vol(Dh, sig_b)['nav']
bvh = bvh.reindex(bvh.index.union(cur.index)).ffill().reindex(cur.index)
NAVS['BVOL'] = bvh / bvh.iloc[0]
res['bvol_sigma_source'] = 'FROZEN' if fz else 'E0（凍結「無」）'
if fz:
    fr = res['frozen_result']
    pbo_ok = (None if DEVR.get('PBO', {}).get('overfit') is None else (not DEVR['PBO']['overfit']))
    res['verdict'] = dict(gate1=fr['gate1_beat'], V1=fr['V1'], V2=fr['V2'], V3=fr['V3'], V4=fr['V4'], cost_x2=fr['cost_x2_ok'], DSR=fr['DSR_ok'], PBO_not_overfit=pbo_ok,
                          status=status(fr['gate1_beat'], fr['V1'], fr['V2'], fr['V3'], fr['V4'], fr['cost_x2_ok'], fr['DSR_ok'], pbo_ok),
                          note='p_adj 未定版前 gate1 只能「暫定」（None）；PBO 取自 DEV_RESULTS（K＝36）')
    if fz != R.CURRENT:
        pdif = [res['frozen_result']['paths'][k]['cagr'] - res['current_E0']['paths'][k]['cagr'] for k in jp]
        res['vs_current_paired_median'] = float(np.median(pdif))
        res['vs_current_sharpe'] = R.sharpe_diff(R.logret(NAVS[f'{fz}|{m0}']).to_numpy(), R.logret(NAVS[f'{R.CURRENT}|{m0}']).to_numpy(), nboot=(300 if DRY else 10000))
    n = NAVS[f'{fz}|{m0}']
    me = n.groupby(n.index.to_period('M')).last()
    yr = n.groupby(n.index.year).last(); yr = pd.concat([pd.Series([n.iloc[0]], index=[n.index[0].year - 1]), yr]).pct_change().dropna()
    roll = (me / me.shift(12) - 1).dropna()
    Dr = B.Data(start=h0); rf = pd.Series(Dr.rf, index=Dr.IDX).reindex(n.index).fillna(0.0)
    ex = n.pct_change().dropna() - rf.iloc[1:]
    res['S1_S5'] = dict(S1_cagr=R.cagr245(n), S2_mdd_monthend=float((me / me.cummax() - 1).min()), S3_loss_years=int((yr < 0).sum()), S3_worst_year=float(yr.min()),
                        S4_roll12_pos_share=float((roll > 0).mean()) if len(roll) else None, S5_sharpe_rf=float(ex.mean() / ex.std(ddof=1) * math.sqrt(R.ANN_S)))
else:
    res['verdict'] = dict(status='凍結「無」：只描述，不判定（PREREG 5.4）')

dd = {}
for k, v in NAVS.items():
    if '|' in k and not k.endswith(m0):
        continue
    x = pd.Series(v, dtype=float); u = x / x.cummax() - 1; t_lo = u.idxmin(); t_hi = x.loc[:t_lo].idxmax()
    rec = x.loc[t_lo:][x.loc[t_lo:] >= x.loc[t_hi]]
    dd[k] = dict(mdd=float(u.min()), peak=str(t_hi.date()), trough=str(t_lo.date()), recovered=(str(rec.index[0].date()) if len(rec) else None),
                 bears={b: R.bear_dd(x, *ab) for b, ab in R.BEARS.items() if pd.Timestamp(ab[1]) >= x.index[0]})
res['drawdown_report'] = dd
res['rescale_over_1pct'] = RESCALE_FLAGS
full = {c: dict(mdd_full=R.mdd(x), mdd_dev=R.mdd(x.loc[d0:d1]), mdd_holdout=R.mdd(x.loc[h0:h1])) for c, x in FULL.items()}
full['CUR'] = dict(mdd_full=R.mdd(E50.loc[d0:h1]), mdd_dev=R.mdd(E50.loc[d0:d1]), mdd_holdout=R.mdd(cur))
res['drawdown_full'] = full


def lag_stats(a, b):
    rel = (pd.Series(a) / pd.Series(b)).dropna()
    r12 = (rel / rel.shift(245) - 1).dropna()
    uw = (rel / rel.cummax() < 1).to_numpy()
    run = mx = 0
    for v in uw:
        run = run + 1 if v else 0; mx = max(mx, run)
    return dict(worst_12m_relative=float(r12.min()) if len(r12) else None, longest_lag_days=int(mx))


for cell in cells:
    key = 'frozen_result' if cell == fz else 'current_E0'
    if key in res:
        res[key]['mdd_20_paths'] = dict(median=float(np.median([p['mdd'] for p in res[key]['paths'].values()])), worst=float(min(p['mdd'] for p in res[key]['paths'].values())))
        res[key]['100w'] = {k: dict(cagr=v['cagr'], mdd=v['mdd']) for k, v in res[key]['paths'].items() if k.startswith('100萬')}
        res[key]['lag_vs_0050'] = lag_stats(NAVS[f'{cell}|{m0}'], cur)
        if cell != R.CURRENT:
            res[key]['lag_vs_E0'] = lag_stats(NAVS[f'{cell}|{m0}'], NAVS[f'{R.CURRENT}|{m0}'])
nf = OD / 'HOLDOUT_NAVS.csv.gz'
pd.DataFrame(NAVS).to_csv(nf, float_format='%.6f')
res['runtime_s'] = round(time.time() - t_all, 1); res['maxrss_mb'] = rss()
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
if not DRY:
    R.run_log_end('holdout', [OUT, nf])
    print('wrote', OUT)
else:
    x = json.loads(OUT.read_text())
    assert x['verdict']['status'] in ('通過', '不通過', '暫定') and len(x['frozen_result']['paths']) == 20
    print('DRY SUMMARY', json.dumps(dict(status=x['verdict']['status'], V2=x['frozen_result']['V2_median'], stress_worst=x['frozen_result']['stress_report']['worst'],
                                         sigma_rel=x['frozen_result']['gate1']['sigma_rel_diff'], content_sha256=R.hashlib.sha256(json.dumps({k: v for k, v in x.items() if k not in ('runtime_s', 'maxrss_mb')}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()), ensure_ascii=False))
    shutil.rmtree(OD, ignore_errors=True)
    print('dry ok (output removed)')
