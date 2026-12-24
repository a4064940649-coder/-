#!/usr/bin/env python3
"""R2008 開發窗選格（PREREG 第五節；只跑一次；全部機械執行）。面板截斷到 PERIODS.txt 的 DEV_END（K3：結構上不讀之後的價格）。
執行順序（MON D1、D-316 ①：兩種敏感度必須在主口徑結果 commit 之後才跑）：
  1. python3 -I -B dev.py --part U1       主口徑：除權息 DIV-U1、IFRS 斷點 V_BRIDGE（B2）；36 格 × 20 條路徑
  2. python3 -I -B dev.py --final         只用 U1：套 Q1～Q5、選格 → FROZEN.txt、FROZEN.sha256、DEV_RESULTS.json；→ commit
  3. python3 -I -B dev.py --part N0       敏感度：除權息 DIV-N0（D-314 ①）；須 FROZEN、DEV_RESULTS 已 commit
     python3 -I -B dev.py --part MASK     敏感度：V_MASK（PREREG 5.5；DIV-U1）；同上
  4. python3 -I -B dev.py --sens-final    兩份敏感度各自選一次格 → DEV_SENS.json（只報告；不得改動 FROZEN）
  python3 -I -B dev.py --dry [--keep]     K4：不載入面板，淨值換成亂數（R.dry_seed(格序, 路徑序)，可重現），跑完整的 1～4 流程；
                                          輸出 scratchpad/r2008/dry；--keep 另把乾跑淨值存到 scratchpad/r2008/dry_keep（供獨立複核 K8）；不加 --keep 則檢查後刪除
各 --part 是獨立程序（除權息版本必須在載入面板前決定，同一程序不得切換）。每一步都寫 RUN_LOG（MON D6）：已完成 → 拒跑；有開始沒結束 → 拒跑（要總監決定）。
門禁：K9（PERIODS）、PREREG、資料版本雜湊、CODE.sha256、DEPS.sha256（MON D4）、K1～K3 驗收結果檔（K_CHECKS_k1k2.json、K_CHECKS_k3.json；ok＝true 且 CODE 雜湊與現行相同；MON D7）、
  容量檔（MON D3）：CAPCHECK.json、CAPCHECK.sha256、CAPCHECK_SIGNOFF.txt 都已 commit；CAPCHECK 非乾跑、PREREG／PERIODS 雜湊相符、剛好 36 格 × 20 條；
  簽核檔有一行「簽核：通過」與「職位：交易研究員」並引用容量檔雜湊；36 格全部被標「容量不可執行」→ 停在 0 格，拒跑。
分數（PREREG 5.1）：每格以主跑（200 萬、位移 0）開發窗簡單日報酬算 σ*（benchlib.sigma_star_from_returns，√252），建一條 B-VOL；
  20 條路徑都對這條 B-VOL：d＝ln 報酬差，s＝mean(d)÷std(d, ddof＝1)×√245。格分數＝12 條判定路徑 s 的中位數。
  Q4 兩段（PERIODS Q4_SEG1、Q4_SEG2；2013-01-02 當天的報酬歸第二段）用同一條 B-VOL（σ* 用整個開發窗）。
  Q3：主跑開發窗最大回撤不深於 B-VOL 主跑開發窗最大回撤超過 5 個百分點。Q5：CAPCHECK.json 未標「容量不可執行」。
另報（不影響選格）：各格開發窗年化（245 日）、MDD、對 0050 含息年化差與日超額 NW t（落後 5）；s 的 NW 標準誤；策略 Sharpe − B-VOL Sharpe 與標準誤（合併欄 not_significant：
  HAC 或拔靴任一不足 2 個標準誤即「統計上不顯著」，MON 六之 (3)）；凍結格對第二名、對現行；PBO（mtlib.pbo_cscv，矩陣＝36 格主跑 d，S＝16）；D2-2 (b)。
  PREREG #9 利率＝0 情境（D-338）：每格以同一 σ*、B-VOL 現金端利率改 0 另建一條（r2008lib.bvol_rate0），20 條路徑各算 s_rate0，輸出 rate0（判定路徑中位數與 > 0 條數）；只報告，不進 Q1～Q5。
序列入庫（MON D2）：每組 36 格主跑開發窗日對數報酬 r 與 d 存 agents/r2008_redo/series/dev_<組>_{r,d}.csv.gz，各組彙總存 series/dev_part_<組>.json，附 SERIES_MANIFEST.txt（單檔 ≤ 5MB）。"""
import sys, json, time, resource, gc, shutil
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import r2008lib as R                                    # noqa: E402

ARGS = sys.argv[1:]
DRY = '--dry' in ARGS
KEEP = '--keep' in ARGS
PART = ARGS[ARGS.index('--part') + 1] if '--part' in ARGS else None
FINAL = '--final' in ARGS
SENSF = '--sens-final' in ARGS
assert DRY or FINAL or SENSF or PART in ('U1', 'N0', 'MASK'), __doc__
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t_all = time.time()
WD = R.dry_dir('dev') if DRY else (R.WORK / 'dev')
WD.mkdir(parents=True, exist_ok=True)
PER = R.read_periods()
R.check_prereg()
if not DRY:
    R.check_data()
    R.check_code()
DEV0, DEV1 = pd.Timestamp(PER.DEV_START), pd.Timestamp(PER.DEV_END)
S1B = pd.Timestamp(PER.Q4_SEG1_END)
S2A, S2B = pd.Timestamp(PER.Q4_SEG2_START), pd.Timestamp(PER.Q4_SEG2_END)
B = R.benchlib()
SERD = (WD / 'series') if DRY else (H / 'series')


def seg_mask(idx, a, b, first_seg=False):
    """報酬日 t 屬於該段：第一段 (DEV_START, SEG1_END]；第二段 [SEG2_START, SEG2_END]（PERIODS 二之 7）。"""
    idx = pd.DatetimeIndex(idx)
    return (idx > a) & (idx <= b) if first_seg else (idx >= a) & (idx <= b)


def path_stats(nav, bv, e50_lr):
    r = R.logret(nav); rb = bv['lr'].reindex(r.index)
    m1 = seg_mask(r.index, DEV0, S1B, True); m2 = seg_mask(r.index, S2A, S2B)
    ex = (r - e50_lr.reindex(r.index)).to_numpy(float)
    _, _, t_nw = B.hac_mean_t(ex, q=5)
    e50nav = np.exp(pd.concat([pd.Series([0.0], index=[nav.index[0]]), e50_lr.reindex(r.index)]).cumsum())
    return dict(s=R.s_stat(r, rb), s_seg1=R.s_stat(r[m1], rb[m1]), s_seg2=R.s_stat(r[m2], rb[m2]), cagr=R.cagr245(nav), mdd=R.mdd(nav),
                ex_cagr_vs_0050=R.cagr245(nav) - R.cagr245(e50nav), nw_t_vs_0050=float(t_nw))


# ================================================================ 門禁
def capacity_gate():
    capf, cs, so = H / 'CAPCHECK.json', H / 'CAPCHECK.sha256', H / 'CAPCHECK_SIGNOFF.txt'
    for f in (capf, cs, so):
        if not f.exists() or not R.committed(f):
            raise R.Refuse(f'MON D3：{f.name} 不存在或未 commit')
    h = R.sha(capf)
    if cs.read_text().split()[0] != h:
        raise R.Refuse('K7：CAPCHECK.json 與 CAPCHECK.sha256 不符')
    cap = json.loads(capf.read_text())
    if cap.get('dry') is not False or cap.get('PREREG_sha256') != R.PREREG_SHA or cap.get('PERIODS_sha256') != PER.sha256:
        raise R.Refuse('MON D3：容量檔是乾跑，或 PREREG／PERIODS 雜湊不符')
    if set(cap['cells']) != set(R.CELLS) or any(len(v['paths']) != 20 for v in cap['cells'].values()):
        raise R.Refuse('MON D3：容量檔不是 36 格 × 20 條路徑')
    txt = so.read_text(encoding='utf-8')
    if h not in txt or '簽核：通過' not in txt or '職位：交易研究員' not in txt:
        raise R.Refuse('MON D3：簽核檔沒有「簽核：通過」「職位：交易研究員」與容量檔雜湊')
    pv = R.provenance()
    for k in ('CODE_sha256', 'DEPS_sha256'):
        if cap.get('provenance', {}).get(k) != pv[k]:
            raise R.Refuse(f'MON R1：容量檔的 {k} 與現行不同（容量檢核後改過程式）')
    if sum(v['capacity_unexecutable'] for v in cap['cells'].values()) == 36:
        raise R.Refuse('36 格全部被標「容量不可執行」：本題停在 0 格（PREREG 四之二、第十節）')
    return capf, so, cap


def kcheck_gate():
    R.kcheck_gate(('k1k2', 'k3'))


# ================================================================ 部分執行（--part）
def run_part(tag, fake=None):
    SERD.mkdir(parents=True, exist_ok=True)
    out = SERD / f'dev_part_{tag}.json'
    step = f'dev_part_{tag}'
    if fake is None:
        R.refuse_if_exists(out, SERD / f'dev_{tag}_r.csv.gz', SERD / f'dev_{tag}_d.csv.gz')
        R.set_div('N0' if tag == 'N0' else 'U1')
        T = R.engine()
        R.check_deps()
        R.run_log_start(step)
        P0, U0 = T.panel()
        P, U = R.truncate(P0, U0, PER.DEV_END)
        assert P.IDX[P.t0] == DEV0 and P.IDX[-1] == DEV1
        Z, _F = R.scores(P0, 'MASK' if tag == 'MASK' else 'B2'); del _F; gc.collect()
        e50_lr = R.logret(pd.Series(P.E50, index=P.IDX).loc[DEV0:DEV1])

        def nav_of(cell, cap, s):
            r = R.run_cell(T, P, U, Z, cell, cap, s)
            n = r.nav.loc[DEV0:DEV1]; del r; gc.collect()
            return n
    else:
        nav_of, e50_lr = fake
    res = dict(tag=tag, dry=DRY, PERIODS_sha256=PER.sha256, PREREG_sha256=R.PREREG_SHA, provenance=R.provenance(), cells={})
    mats = {}
    for cell in R.CELLS:
        nm = nav_of(cell, *R.MAIN)
        bv = R.bvol_dev(B, nm, PER.DEV_START, PER.DEV_END)
        rm = R.logret(nm); rbm = bv['lr'].reindex(rm.index)
        rb0 = R.bvol_rate0(B, bv['sigma_star'], nm, PER.DEV_START, PER.DEV_END)      # #9 利率＝0 情境（D-338；只報告）
        s0 = {}

        def _s0(nav):
            r_ = R.logret(nav)
            return R.s_stat(r_, rb0.reindex(r_.index))
        paths = {R.pkey(*R.MAIN): path_stats(nm, bv, e50_lr)}; s0[R.pkey(*R.MAIN)] = _s0(nm)
        for cap, s in R.PATHS:
            if (cap, s) != R.MAIN:
                n_ = nav_of(cell, cap, s)
                paths[R.pkey(cap, s)] = path_stats(n_, bv, e50_lr); s0[R.pkey(cap, s)] = _s0(n_); del n_
        med, npos = R.cell_summary({k: v['s'] for k, v in paths.items()})
        m0_, n0_ = R.cell_summary(s0)
        q4 = [float(np.median([paths[R.pkey(c, s)][f] for (c, s) in R.JUDGE_PATHS])) for f in ('s_seg1', 's_seg2')]
        res['cells'][cell] = dict(gid=R.GID[cell], s_median=med, n_pos=npos, s_seg1_median=q4[0], s_seg2_median=q4[1],
                                  sigma_star=bv['sigma_star'], sigma_days=bv['ndays'], mdd_main=R.mdd(nm), mdd_bvol=R.mdd(bv['nav_panel']),
                                  Q3=bool(R.mdd(nm) >= R.mdd(bv['nav_panel']) - 0.05), Q4=bool(q4[0] > 0 and q4[1] > 0),
                                  s_nw_se_main=R.s_nw_se(rm, rbm), sharpe_vs_bvol_main=R.sharpe_diff(rm.to_numpy(), rbm.to_numpy()), paths=paths,
                                  rate0=dict(s_median=m0_, n_pos=n0_, s_by_path=s0,
                                             note='PREREG #9 利率＝0 情境：B-VOL 現金端利率改 0、σ* 同主口徑；只報告，不進 Q1～Q5，不改選格（D-338）。'
                                                  '基準變弱、s 會變高，只能看差多少，不可據以說策略較好'))
        mats[cell] = (rm, rm - rbm)
        print(tag, cell, f'{time.time() - t_all:.0f}s', rss(), 'MB', flush=True)
    res['runtime_s'] = round(time.time() - t_all, 1); res['maxrss_mb'] = rss()
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    SERD.mkdir(parents=True, exist_ok=True)
    files = []
    for k, i in (('r', 0), ('d', 1)):
        f = SERD / f'dev_{tag}_{k}.csv.gz'
        pd.DataFrame({c: mats[c][i] for c in R.CELLS}).to_csv(f, float_format='%.17g')
        if f.stat().st_size > 5 * 2 ** 20:
            raise RuntimeError(f'{f.name} 超過 5MB')
        files.append(f)
    with open(SERD / 'SERIES_MANIFEST.txt', 'a', encoding='utf-8') as fm:
        for f in files:
            fm.write(f'{R.sha(f)}  {f.name}  （{tag}；36 格主跑開發窗日對數報酬 r／對 B-VOL 的 d）\n')
    if fake is None:
        R.run_log_end(step, [out] + files)
    return out


def load_part(tag):
    if not DRY:                                          # MON R4：輸出檔雜湊＝RUN_LOG 結束列；除權息版本要對
        rec = R.run_log_end_of(f'dev_part_{tag}')
        for fn in (f'dev_part_{tag}.json', f'dev_{tag}_r.csv.gz', f'dev_{tag}_d.csv.gz'):
            if rec.get(fn) != R.sha(SERD / fn):
                raise R.Refuse(f'MON R4：{fn} 與 RUN_LOG 結束列記錄的雜湊不同')
    x = json.loads((SERD / f'dev_part_{tag}.json').read_text())
    if not DRY:
        if x['provenance']['div'] != ('N0' if tag == 'N0' else 'U1'):
            raise R.Refuse(f'MON R4：{tag} 部分的除權息版本 {x["provenance"]["div"]} 不對')
        pv = R.provenance()
        for k in ('CODE_sha256', 'DEPS_sha256'):
            if x['provenance'][k] != pv[k]:
                raise R.Refuse(f'MON D6：{tag} 部分的 {k} 與現行不同（程式改過）')
    rr = pd.read_csv(SERD / f'dev_{tag}_r.csv.gz', index_col=0, parse_dates=True)
    dd = pd.read_csv(SERD / f'dev_{tag}_d.csv.gz', index_col=0, parse_dates=True)
    return x, rr, dd


def sel_of(X, Q5):
    S = {c: X['cells'][c]['s_median'] for c in R.CELLS}; S['_n'] = {c: X['cells'][c]['n_pos'] for c in R.CELLS}
    return R.select(S, {c: X['cells'][c]['Q3'] for c in R.CELLS}, {c: X['cells'][c]['Q4'] for c in R.CELLS}, Q5)


# ================================================================ 彙整（--final：只用 U1）
def finalize(cap, capf, signoff, outdir):
    X, rr, dd = load_part('U1')
    if not DRY:
        pv = R.provenance()
        for k in ('CODE_sha256', 'DEPS_sha256'):
            if X['provenance'][k] != pv[k]:
                raise R.Refuse(f'MON D6：U1 部分的 {k} 與現行不同（程式改過）')
    Q5 = {c: not cap['cells'][c]['capacity_unexecutable'] for c in R.CELLS}
    main = sel_of(X, Q5)
    fz = main['frozen']
    out = dict(PREREG_sha256=R.PREREG_SHA, PERIODS_sha256=PER.sha256, CAPCHECK_sha256=R.sha(capf), CAPCHECK_SIGNOFF_sha256=R.sha(signoff),
               provenance_U1=X['provenance'], frozen=fz, frozen_gid=(R.GID[fz] if fz else None), table=main['table'], ranking=main.get('ranking', []),
               D2_2_b_frozen_without_Q5=sel_of(X, {c: True for c in R.CELLS})['frozen'], capcheck_summary=cap['summary'], part_runtime=X['runtime_s'],
               cash_rate_assumption='主口徑：B-VOL 現金端用 benchlib 的定存利率（benchlib.RATE_FILE，五大銀行存款利率）；'
                                    '#9 利率＝0 情境見 report_cells 各格的 rate0 欄（只報告，不進選格；D-338）')
    out['D2_2_b_would_be_D1'] = bool(out['D2_2_b_frozen_without_Q5'] and out['D2_2_b_frozen_without_Q5'].endswith('D1'))
    sys.path.insert(0, str(R.RS / 'governance'))
    import mtlib
    try:
        pb = mtlib.pbo_cscv(dd[R.CELLS].to_numpy(float), S=16, metric='sharpe')
        out['PBO'] = {k: v for k, v in pb.items() if k != 'logits'}
        out['PBO']['logit_quantiles'] = [float(np.quantile(pb['logits'], q)) for q in (0.05, 0.25, 0.5, 0.75, 0.95)]
        out['PBO']['overfit'] = bool(pb['pbo'] >= 0.5)
    except Exception as e:                               # MT_SPEC 3.2：資料不足寫「樣本不足」
        out['PBO'] = dict(error=str(e), note='樣本不足')
    if fz:
        cmp = {}
        for lab, other in (('second', main['ranking'][1] if len(main['ranking']) > 1 else None), ('current', R.CURRENT)):
            if other and other != fz:
                cmp[lab] = dict(cell=other, **R.sharpe_diff(rr[fz].to_numpy(), rr[other].to_numpy()))
        out['frozen_vs'] = cmp
        out['sigma_star_frozen'] = X['cells'][fz]['sigma_star']
    out['report_cells'] = {c: {k: v for k, v in X['cells'][c].items() if k != 'paths'} for c in R.CELLS}
    out['report_paths'] = {c: X['cells'][c]['paths'] for c in R.CELLS}
    (outdir / 'DEV_RESULTS.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    lines = ['R2008 FROZEN（dev.py --final 產生；PREREG 5.5）', f'PREREG_sha256={R.PREREG_SHA}', f'PERIODS_sha256={PER.sha256}',
             f'CAPCHECK_sha256={out["CAPCHECK_sha256"]}', f'CODE_sha256_file={X["provenance"]["CODE_sha256"]}', f'DEPS_sha256_file={X["provenance"]["DEPS_sha256"]}',
             f'FROZEN={fz or "無"}', f'FROZEN_GID={out["frozen_gid"] or "無"}', f'SIGMA_STAR={out.get("sigma_star_frozen", "")}', '',
             'cell\tgid\ts\tn_pos\ts_tilde\tQ1\tQ2\tQ3\tQ4\tQ5\tok']
    for c in R.CELLS:
        t = main['table'][c]
        lines.append('\t'.join(str(x) for x in (c, t['gid'], repr(t['s']), t['n_pos'], repr(t['s_tilde']), t['Q1'], t['Q2'], t['Q3'], t['Q4'], t['Q5'], t['ok'])))
    (outdir / 'FROZEN.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    (outdir / 'FROZEN.sha256').write_text(f'{R.sha(outdir / "FROZEN.txt")}  FROZEN.txt\n')
    return out


def sens_final(cap, outdir):
    Q5 = {c: not cap['cells'][c]['capacity_unexecutable'] for c in R.CELLS}
    out = dict(note='敏感度只報告，不改動 FROZEN（D-316 ①）', FROZEN_sha256=R.sha(outdir / 'FROZEN.txt'))
    for t in ('N0', 'MASK'):
        X, _, _ = load_part(t)
        sel = sel_of(X, Q5)
        out[t] = dict(frozen=sel['frozen'], provenance=X['provenance'],
                      cells={c: dict(s_median=X['cells'][c]['s_median'], n_pos=X['cells'][c]['n_pos'], Q3=X['cells'][c]['Q3'], Q4=X['cells'][c]['Q4']) for c in R.CELLS})
    (outdir / 'DEV_SENS.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


# ================================================================ 乾跑（K4；固定種子）
def dry():
    idx = pd.DatetimeIndex(pd.read_csv(R.AG / 'long_base_v3' / 'base_daily_v3.csv.gz', usecols=['date'], parse_dates=['date'])['date'])
    idx = idx[(idx >= DEV0) & (idx <= DEV1)]
    e50_lr = pd.Series(R.dry_seed(0, 0, 0).normal(0.0002, 0.012, len(idx) - 1), index=idx[1:])
    keep = {}

    def mk(tag_i):
        def nav_of(cell, cap, s):
            ci = R.CELLS.index(cell); pi = R.PATHS.index((cap, s))
            g = R.dry_seed(tag_i, ci + 1, pi + 1)
            n = pd.Series(cap * np.exp(np.r_[0, np.cumsum(g.normal(0.0003, 0.013, len(idx) - 1))]), index=idx)
            if tag_i == 1:
                keep[f'{cell}|{R.pkey(cap, s)}'] = n
            return n
        return nav_of
    run_part('U1', fake=(mk(1), e50_lr))
    cap = dict(cells={c: dict(capacity_unexecutable=(i % 7 == 3)) for i, c in enumerate(R.CELLS)}, summary=dict(dry=True))
    (WD / 'CAPCHECK.json').write_text(json.dumps(cap)); (WD / 'SIGNOFF.txt').write_text('dry')
    out = finalize(cap, WD / 'CAPCHECK.json', WD / 'SIGNOFF.txt', WD)
    for t, i in (('N0', 2), ('MASK', 3)):
        run_part(t, fake=(mk(i), e50_lr))
    sens = sens_final(cap, WD)
    assert set(out['table']) == set(R.CELLS) and (WD / 'FROZEN.txt').exists() and (WD / 'DEV_SENS.json').exists()
    fl = [c for c in R.CELLS if cap['cells'][c]['capacity_unexecutable']]
    assert out['frozen'] not in fl, 'K7：容量不可執行的格被凍結'
    summary = dict(frozen=out['frozen'], frozen_gid=out['frozen_gid'], n_ok=len(out['ranking']), PBO=out['PBO'].get('pbo'),
                   sens_N0=sens['N0']['frozen'], sens_MASK=sens['MASK']['frozen'], FROZEN_sha256=R.sha(WD / 'FROZEN.txt'))
    print('DRY SUMMARY', json.dumps(summary, ensure_ascii=False))
    if KEEP:
        kd = R.WORK / 'dry_keep'; kd.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(keep).to_csv(kd / 'dry_navs_U1.csv.gz', float_format='%.10f')
        json.dump(cap, open(kd / 'dry_capflags.json', 'w')); shutil.copy(WD / 'DEV_RESULTS.json', kd / 'DEV_RESULTS_dry.json')
        print('kept', kd)
    shutil.rmtree(WD, ignore_errors=True)
    print('dry ok (output removed)')


if DRY:
    dry()
else:
    kcheck_gate()
    capf, so, CAP = capacity_gate()
    if PART == 'U1':
        run_part('U1')
    elif FINAL:
        R.refuse_if_exists(H / 'FROZEN.txt', H / 'FROZEN.sha256', H / 'DEV_RESULTS.json')
        R.check_deps(strict_modules=False)
        R.run_log_start('dev_final')
        o = finalize(CAP, capf, so, H)
        R.run_log_end('dev_final', [H / 'FROZEN.txt', H / 'FROZEN.sha256', H / 'DEV_RESULTS.json'])
        print('FROZEN', o['frozen'], o['frozen_gid'])
    elif PART in ('N0', 'MASK') or SENSF:
        for f in ('FROZEN.txt', 'FROZEN.sha256', 'DEV_RESULTS.json'):
            if not (H / f).exists() or not R.committed(H / f):
                raise R.Refuse(f'MON D1：{f} 未 commit；敏感度要在主口徑結果 commit 之後才跑')
        if SENSF:
            R.refuse_if_exists(H / 'DEV_SENS.json')
            R.check_deps(strict_modules=False)
            R.run_log_start('dev_sens_final')
            sens_final(CAP, H)
            R.run_log_end('dev_sens_final', [H / 'DEV_SENS.json'])
        else:
            run_part(PART)
