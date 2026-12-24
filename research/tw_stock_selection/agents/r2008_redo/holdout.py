#!/usr/bin/env python3
"""R2008 保留窗判定（PREREG 第七節、七之二、第八節；只跑一次；HOLDOUT_RESULTS.json 已存在就拒跑）。
  python3 -I -B holdout.py --release D-xxx --n-upper <N_upper>
門禁（K5、K9）：PERIODS、PREREG、資料版本、CODE.sha256；FROZEN.txt＋FROZEN.sha256 已 commit；P_SEG_RESULTS.json 已 commit（執行順序 dev → P 段 → 保留窗）；總監放行編號。
除權息主口徑 DIV-U1；全期連續面板（不截斷）；保留窗＝PERIODS HOLDOUT_START～HOLDOUT_END，重新起跑（r2008lib.rescaled_holdout：起始資金縮放使 HOLDOUT_START 收盤淨值＝名目資金）。
凍結格「無」→ 只跑 E0、CUR、B-VOL 描述，不判定（5.4）。
第一關 B-VOL：benchlib.judge（v1.5 唯一入口）；策略序列＝凍結格主跑（200 萬、位移 0）自 DEV_START 起的扣成本日簡單報酬，對齊到 benchlib 市場日曆（面板沒有的日子報酬記 0）；
  訓練段 (DEV_START, DEV_END]、評估窗 [DEV_END 次一市場日, HOLDOUT_END]；declared_sigma＝FROZEN 的 σ*；p_adj 未給 → 依 judge 規格只能「暫定」。
第二關 0050（對 CUR＝0050 含息，保留窗重新起跑；判定路徑 12 條；年化 245 日口徑）：
  V1 年化差 > 0 的路徑 ≥ 9/12；V2 中位數 ≥ +2pp；V3 禁買凍結格主跑保留窗最賺 5 筆（已平倉損益最大的 5 筆，整段持有期禁買）後主跑年化差 > 0；
  V4 兩段空頭（2022-01-03～2022-12-30；2024-07-01～2025-04-30）段內最大回撤成對差（格 − CUR）的判定路徑中位數不深於 −2pp。
成本 ×2：V2 中位數仍 > 0（必要）。多重測試：DSR（longlib.dsr；凍結格主跑保留窗日報酬；N＝帳本本題列累計 N，N_upper 由命令列給）≥ 0.95；PBO 取 DEV_RESULTS（K＝36）。
對現行 E0：只報告、不判定；並列保留窗年化、MDD、Sharpe、對 B-VOL 判定。底線 S1～S5（agents/mix07/SUCCESS_CRITERIA.md）照實報告。
回撤報告（第八節）、「100 萬帳戶做不做得到」段的數字一併輸出。保留窗淨值另存 HOLDOUT_NAVS.csv.gz（供 MON 重算）。
措辭（寫死）：即使全部通過，只能寫「從 2008～2018 機械挑出的規則，在已看過的 2019～2026 未被否證」。"""
import sys, json, time, resource, gc, math
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import r2008lib as R                                    # noqa: E402

OUT = H / 'HOLDOUT_RESULTS.json'
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t_all = time.time()
PER = R.read_periods()
R.check_prereg(); R.check_data(); R.check_code()
REL = R.require_release(sys.argv, 'holdout')
if '--n-upper' not in sys.argv:
    raise R.Refuse('須給 --n-upper（全帳 N_upper，含本題）')
N_UPPER = int(sys.argv[sys.argv.index('--n-upper') + 1])
FZ = R.read_frozen()
if not R.committed(H / 'FROZEN.txt') or not R.committed(H / 'DEV_RESULTS.json'):
    raise R.Refuse('K5：FROZEN.txt／DEV_RESULTS.json 尚未 commit')
if FZ['frozen'] is not None and not ((H / 'P_SEG_RESULTS.json').exists() and R.committed(H / 'P_SEG_RESULTS.json')):
    raise R.Refuse('P 段結果尚未 commit（順序：dev → P 段 → 保留窗）')
if OUT.exists():
    raise R.Refuse('HOLDOUT_RESULTS.json 已存在：只跑一次')
N_FULL, LEDGER_SEQ = R.ledger_N('R2008')
DEVR = json.loads((H / 'DEV_RESULTS.json').read_text())

R.set_div('U1')
T = R.engine()
P, U = T.panel()
Z, _F = R.scores(P, 'B2'); del _F; gc.collect()
B = R.benchlib()
sys.path.insert(0, str(R.AG / 'long_base_v3'))
import longlib as LB                                    # noqa: E402
h0, h1 = pd.Timestamp(PER.HOLDOUT_START), pd.Timestamp(PER.HOLDOUT_END)
d0, d1 = pd.Timestamp(PER.DEV_START), pd.Timestamp(PER.DEV_END)
E50 = pd.Series(P.E50, index=P.IDX)
cur = E50.loc[h0:h1] / E50.loc[h0]
fz = FZ['frozen']


def hstats(n):
    r = R.logret(n)
    return dict(cagr=R.cagr245(n), mdd=R.mdd(n), sharpe=R.sharpe245(r.to_numpy()))


def paths_of(cell, cost='strict'):
    out, navs, resid = {}, {}, {}
    for cap, s in R.PATHS:
        hn, res_, _r = R.rescaled_holdout(T, P, U, Z, cell, cap, s, h0, cost=cost)
        hn = hn.loc[h0:h1]
        k = R.pkey(cap, s)
        out[k] = dict(**hstats(hn), diff_vs_cur=R.cagr245(hn) - R.cagr245(cur),
                      v4={b: R.bear_dd(hn, *ab) - R.bear_dd(cur, *ab) for b, ab in R.V4_BEARS.items()})
        navs[k] = hn; resid[k] = res_
        del _r; gc.collect()
    return out, navs, resid


def judge_main(cell, sigma):
    r = R.run_cell(T, P, U, Z, cell, *R.MAIN)
    nav = r.nav.loc[d0:]
    IDX = B.load_calendar_and_e50()[0]
    cal = IDX[(IDX >= d0) & (IDX <= nav.index[-1])]
    navc = nav.reindex(nav.index.union(cal)).ffill().reindex(cal)
    sr = navc.pct_change().iloc[1:]
    oos0 = cal[cal > d1][0]
    j = B.judge(sr, d0, d1, oos0, h1, strategy_start=sr.index[0], strategy_sha256=B.series_sha256(sr), declared_sigma=sigma)
    jj = B.judge_json(j) if hasattr(B, 'judge_json') else j
    return dict(judge=json.loads(json.dumps(jj, default=str)), strategy_sha256=B.series_sha256(sr), oos_start=str(oos0.date())), r


res = dict(release=REL, PREREG_sha256=R.PREREG_SHA, PERIODS_sha256=PER.sha256, FROZEN_sha256=FZ['sha256'], frozen=fz, ledger_seq=LEDGER_SEQ,
           N_full=N_FULL, N_upper=N_UPPER, window=[PER.HOLDOUT_START, PER.HOLDOUT_END],
           wording='即使全部通過，只能寫「從 2008～2018 機械挑出的規則，在已看過的 2019～2026 未被否證」；不得寫成「樣本外證實」。')
NAVS = {'CUR': cur}
FULL = {}
cells = [c for c in ([fz] if fz else []) + [R.CURRENT] if c]
cells = list(dict.fromkeys(cells))
for cell in cells:
    pt, nv, rs = paths_of(cell)
    jp = [R.pkey(c, s) for (c, s) in R.JUDGE_PATHS]
    dif = [pt[k]['diff_vs_cur'] for k in jp]
    v4 = {b: float(np.median([pt[k]['v4'][b] for k in jp])) for b in R.V4_BEARS}
    sig = R.read_frozen()['sigma_star'] if cell == fz else DEVR['report_cells'][cell]['sigma_star']
    jm, rmain = judge_main(cell, sig)
    lg = rmain.lg
    lgh = lg[(lg['why'] != 'open_end') & (pd.to_datetime(lg['ent_date']) >= h0)].sort_values('pnl', ascending=False).head(5)
    blk = {}
    for rr in lgh.itertuples():
        blk.setdefault(int(rr.j), []).append((int(rr.ent_t), int(rr.exit_t)))
    hv3, _, _r3 = R.rescaled_holdout(T, P, U, Z, cell, *R.MAIN, h0, block=blk)
    v3 = R.cagr245(hv3.loc[h0:h1]) - R.cagr245(cur)
    FULL[cell] = rmain.nav.copy()
    del _r3, rmain; gc.collect()
    rmh = R.logret(nv[R.pkey(*R.MAIN)])
    skew = float(pd.Series(rmh).skew()); kurt = float(pd.Series(rmh).kurt() + 3)
    sr_ann = R.sharpe245(rmh.to_numpy())
    dsr_full = LB.dsr(sr_ann, len(rmh), N_FULL, skew=skew, kurt=kurt); dsr_up = LB.dsr(sr_ann, len(rmh), N_UPPER, skew=skew, kurt=kurt)
    out = dict(paths=pt, rescale_residual=rs, V1_n_pos=int(sum(x > 0 for x in dif)), V1=bool(sum(x > 0 for x in dif) >= 9),
               V2_median=float(np.median(dif)), V2=bool(np.median(dif) >= 0.02), V3_diff=float(v3), V3=bool(v3 > 0), V3_blocked_n=int(len(lgh)),
               V4_median=v4, V4=bool(all(x >= -0.02 for x in v4.values())), gate1=jm, DSR_full=dsr_full, DSR_upper=dsr_up, DSR_ok=bool(dsr_full >= 0.95))
    if cell == fz:
        ptx, _, _ = paths_of(cell, cost='x2')
        dx = [ptx[k]['diff_vs_cur'] for k in jp]
        out['cost_x2_V2_median'] = float(np.median(dx)); out['cost_x2_ok'] = bool(np.median(dx) > 0)
        res['frozen_result'] = out
    else:
        res['current_E0'] = out
    for k, v in nv.items():
        NAVS[f'{cell}|{k}'] = v
    print(cell, 'done', f'{time.time() - t_all:.0f}s', rss(), 'MB', flush=True)

# B-VOL（保留窗描述用；σ* 用 FROZEN）
if fz:
    Dh = B.Data(start=h0)
    bvh = B.b_vol(Dh, FZ['sigma_star'])['nav']
    bvh = bvh.reindex(bvh.index.union(cur.index)).ffill().reindex(cur.index)
    NAVS['BVOL'] = bvh / bvh.iloc[0]
    fr = res['frozen_result']
    g1 = fr['gate1']['judge']
    beat = g1.get('beat') if isinstance(g1, dict) else None
    res['verdict'] = dict(gate1_beat=beat, gate1_status=(g1.get('status') if isinstance(g1, dict) else None), V1=fr['V1'], V2=fr['V2'], V3=fr['V3'], V4=fr['V4'],
                          cost_x2=fr['cost_x2_ok'], DSR=fr['DSR_ok'], PBO_overfit=DEVR.get('PBO', {}).get('overfit'),
                          all_pass=bool(beat is True and fr['V1'] and fr['V2'] and fr['V3'] and fr['V4'] and fr['cost_x2_ok'] and fr['DSR_ok']
                                        and DEVR.get('PBO', {}).get('overfit') is False),
                          note='p_adj 未定版前 gate1 只能「暫定」；PBO 取自 DEV_RESULTS（K＝36）')
    # 七之二：差＝判定路徑成對年化差中位數（凍結格 − 現行）
    if fz != R.CURRENT:
        jp = [R.pkey(c, s) for (c, s) in R.JUDGE_PATHS]
        pdif = [res['frozen_result']['paths'][k]['cagr'] - res['current_E0']['paths'][k]['cagr'] for k in jp]
        res['vs_current_paired_median'] = float(np.median(pdif))
        a_ = R.logret(NAVS[f'{fz}|{R.pkey(*R.MAIN)}']).to_numpy(); b_ = R.logret(NAVS[f'{R.CURRENT}|{R.pkey(*R.MAIN)}']).to_numpy()
        res['vs_current_sharpe'] = R.sharpe_diff(a_, b_)
    # S1～S5（凍結格主跑保留窗）
    n = NAVS[f'{fz}|{R.pkey(*R.MAIN)}']
    me = n.groupby(n.index.to_period('M')).last()
    yr = n.groupby(n.index.year).last(); yr = pd.concat([pd.Series([n.iloc[0]], index=[n.index[0].year - 1]), yr]).pct_change().dropna()
    roll = (me / me.shift(12) - 1).dropna()
    Dr = B.Data(start=h0); rf = pd.Series(Dr.rf, index=Dr.IDX).reindex(n.index).fillna(0.0)
    ex = n.pct_change().dropna() - rf.iloc[1:]
    res['S1_S5'] = dict(S1_cagr=R.cagr245(n), S2_mdd_monthend=float((me / me.cummax() - 1).min()), S3_loss_years=int((yr < 0).sum()), S3_worst_year=float(yr.min()),
                        S4_roll12_pos_share=float((roll > 0).mean()) if len(roll) else None, S5_sharpe_rf=float(ex.mean() / ex.std(ddof=1) * math.sqrt(R.ANN_S)))

# 第八節回撤報告與 100 萬段
dd = {}
for k, v in NAVS.items():
    if '|' in k and not k.endswith(R.pkey(*R.MAIN)):
        continue
    x = pd.Series(v, dtype=float); u = x / x.cummax() - 1; t_lo = u.idxmin(); t_hi = x.loc[:t_lo].idxmax()
    rec = x.loc[t_lo:][x.loc[t_lo:] >= x.loc[t_hi]]
    dd[k] = dict(mdd=float(u.min()), peak=str(t_hi.date()), trough=str(t_lo.date()), recovered=(str(rec.index[0].date()) if len(rec) else None),
                 bears={b: R.bear_dd(x, *ab) for b, ab in R.BEARS.items() if pd.Timestamp(ab[1]) >= x.index[0]})
res['drawdown_report'] = dd
# 8a 全期（主跑，DEV_START 起連續）與 8c 12 個月滾動最多落後、最長落後天數（保留窗主跑）
full = {}
for cell, x in FULL.items():
    full[cell] = dict(mdd_full=R.mdd(x), mdd_dev=R.mdd(x.loc[d0:d1]), mdd_holdout=R.mdd(x.loc[h0:h1]))
full['CUR'] = dict(mdd_full=R.mdd(E50.loc[d0:h1]), mdd_dev=R.mdd(E50.loc[d0:d1]), mdd_holdout=R.mdd(cur))
res['drawdown_full'] = full


def lag_stats(a, b):
    rel = (pd.Series(a) / pd.Series(b)).dropna()
    r12 = (rel / rel.shift(245) - 1).dropna()
    uw = rel / rel.cummax() < 1
    run = mx = 0
    for v in uw.to_numpy():
        run = run + 1 if v else 0; mx = max(mx, run)
    return dict(worst_12m_relative=float(r12.min()) if len(r12) else None, longest_lag_days=int(mx))


m0 = R.pkey(*R.MAIN)
for cell in cells:
    key = 'frozen_result' if cell == fz else 'current_E0'
    if key in res:
        res[key]['lag_vs_0050'] = lag_stats(NAVS[f'{cell}|{m0}'], cur)
        if cell != R.CURRENT:
            res[key]['lag_vs_E0'] = lag_stats(NAVS[f'{cell}|{m0}'], NAVS[f'{R.CURRENT}|{m0}'])
for cell in cells:
    key = 'frozen_result' if cell == fz else 'current_E0'
    if key in res:
        res[key]['mdd_20_paths'] = dict(median=float(np.median([p['mdd'] for p in res[key]['paths'].values()])), worst=float(min(p['mdd'] for p in res[key]['paths'].values())))
        res[key]['100w'] = {k: dict(cagr=v['cagr'], mdd=v['mdd']) for k, v in res[key]['paths'].items() if k.startswith('100萬')}
pd.DataFrame(NAVS).to_csv(H / 'HOLDOUT_NAVS.csv.gz', float_format='%.6f')
res['runtime_s'] = round(time.time() - t_all, 1); res['maxrss_mb'] = rss()
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
print('wrote', OUT)
