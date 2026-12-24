#!/usr/bin/env python3
"""R2008 開發窗選格（PREREG 第五節；只跑一次；全部機械執行）。面板截斷到 PERIODS.txt 的 DEV_END（K3：結構上不讀之後的價格）。
  python3 -I -B dev.py --part U1      主口徑：除權息 DIV-U1、IFRS 斷點 V_BRIDGE（B2）；36 格 × 20 條路徑 → scratchpad/r2008/dev_part_U1.json(.npz)
  python3 -I -B dev.py --part N0      敏感度：除權息 DIV-N0（D-314 ①「現用口徑當敏感度再選一次格」）
  python3 -I -B dev.py --part MASK    敏感度：V_MASK（PREREG 5.5 另報；DIV-U1）
  python3 -I -B dev.py --final        彙整三份、套 Q1～Q5、選格 → FROZEN.txt、FROZEN.sha256、DEV_RESULTS.json（agents/r2008_redo/）
  python3 -I -B dev.py --dry          K4：不載入面板，淨值換成亂數（seed 275），跑完整的彙整與選格流程；輸出 scratchpad/r2008/dry，檢查後刪除
三個 --part 各自是獨立程序（除權息版本必須在載入面板前決定，同一程序不得切換）。輸出已存在就拒跑。
門禁：K9（PERIODS）、PREREG、資料版本雜湊、CODE.sha256；--final 另需 CAPCHECK.json 與 CAPCHECK.sha256 相符、交易研究員簽核檔 CAPCHECK_SIGNOFF.txt 存在且引用該雜湊（K7）。
分數（PREREG 5.1）：每格以主跑（200 萬、位移 0）開發窗簡單日報酬算 σ*（benchlib.sigma_star_from_returns，√252），建一條 B-VOL；
  20 條路徑都對這條 B-VOL：d＝ln 報酬差，s＝mean(d)÷std(d, ddof＝1)×√245。格分數＝12 條判定路徑 s 的中位數。
  Q4 兩段（PERIODS Q4_SEG1、Q4_SEG2；2013-01-02 當天的報酬歸第二段）用同一條 B-VOL（σ* 用整個開發窗）。
  Q3：主跑開發窗最大回撤不深於 B-VOL 主跑開發窗最大回撤超過 5 個百分點。Q5：CAPCHECK.json 未標「容量不可執行」。
另報（不影響選格）：各格開發窗年化（245 日）、MDD、對 0050 含息年化差與日超額 NW t（落後 5）；s 的 NW 標準誤；策略 Sharpe − B-VOL Sharpe 與標準誤；
  凍結格對第二名、對現行的 Sharpe 差與標準誤；PBO（governance/mtlib.pbo_cscv，矩陣＝36 格主跑 d，S＝16）；N0、V_MASK 的選格；D2-2 (b)（不看 Q5 的選格）。"""
import sys, json, time, resource, gc, shutil, hashlib
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import r2008lib as R                                    # noqa: E402

ARGS = sys.argv[1:]
DRY = '--dry' in ARGS
PART = ARGS[ARGS.index('--part') + 1] if '--part' in ARGS else None
FINAL = '--final' in ARGS
assert DRY or FINAL or PART in ('U1', 'N0', 'MASK'), __doc__
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t_all = time.time()
WD = R.WORK / ('dry' if DRY else 'dev')
WD.mkdir(parents=True, exist_ok=True)
PER = R.read_periods()
R.check_prereg()
if not DRY:
    R.check_data()
    R.check_code()
DEV0, DEV1 = pd.Timestamp(PER.DEV_START), pd.Timestamp(PER.DEV_END)
S1A, S1B = pd.Timestamp(PER.Q4_SEG1_START), pd.Timestamp(PER.Q4_SEG1_END)
S2A, S2B = pd.Timestamp(PER.Q4_SEG2_START), pd.Timestamp(PER.Q4_SEG2_END)
B = R.benchlib()


def seg_mask(idx, a, b, first_seg=False):
    """報酬日 t 屬於該段：第一段 (DEV_START, SEG1_END]；第二段 [SEG2_START, SEG2_END]（PERIODS 二之 7）。"""
    idx = pd.DatetimeIndex(idx)
    return (idx > a) & (idx <= b) if first_seg else (idx >= a) & (idx <= b)


def path_stats(nav, bv, e50_lr):
    """一條路徑的開發窗統計（nav：面板日、DEV_START～DEV_END）。"""
    r = R.logret(nav); rb = bv['lr'].reindex(r.index)
    s = R.s_stat(r, rb)
    m1 = seg_mask(r.index, DEV0, S1B, True); m2 = seg_mask(r.index, S2A, S2B)
    s1 = R.s_stat(r[m1], rb[m1]); s2 = R.s_stat(r[m2], rb[m2])
    ex = (r - e50_lr.reindex(r.index)).to_numpy(float)
    _, _, t_nw = B.hac_mean_t(ex, q=5)
    e50nav = np.exp(e50_lr.reindex(r.index).cumsum())
    return dict(s=s, s_seg1=s1, s_seg2=s2, cagr=R.cagr245(nav), mdd=R.mdd(nav),
                ex_cagr_vs_0050=R.cagr245(nav) - R.cagr245(pd.concat([pd.Series([1.0], index=[nav.index[0]]), e50nav])), nw_t_vs_0050=float(t_nw))


# ================================================================ 部分執行（--part）
def run_part(tag, fake=None):
    out = WD / f'dev_part_{tag}.json'
    if out.exists() and not DRY:
        raise R.Refuse(f'{out} 已存在：只跑一次')
    if fake is None:
        R.set_div('N0' if tag == 'N0' else 'U1')
        T = R.engine()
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
    res = dict(tag=tag, dry=DRY, PERIODS_sha256=PER.sha256, cells={})
    mats = {}
    for cell in R.CELLS:
        nm = nav_of(cell, *R.MAIN)
        bv = R.bvol_dev(B, nm, PER.DEV_START, PER.DEV_END)
        rm = R.logret(nm); rbm = bv['lr'].reindex(rm.index)
        paths = {R.pkey(*R.MAIN): path_stats(nm, bv, e50_lr)}
        for cap, s in R.PATHS:
            if (cap, s) == R.MAIN:
                continue
            paths[R.pkey(cap, s)] = path_stats(nav_of(cell, cap, s), bv, e50_lr)
        med, npos = R.cell_summary({k: v['s'] for k, v in paths.items()})
        q4 = [float(np.median([paths[R.pkey(c, s)][f] for (c, s) in R.JUDGE_PATHS])) for f in ('s_seg1', 's_seg2')]
        res['cells'][cell] = dict(gid=R.GID[cell], s_median=med, n_pos=npos, s_seg1_median=q4[0], s_seg2_median=q4[1],
                                  sigma_star=bv['sigma_star'], sigma_days=bv['ndays'], mdd_main=R.mdd(nm), mdd_bvol=R.mdd(bv['nav_panel']),
                                  Q3=bool(R.mdd(nm) >= R.mdd(bv['nav_panel']) - 0.05), Q4=bool(q4[0] > 0 and q4[1] > 0),
                                  s_nw_se_main=R.s_nw_se(rm, rbm), sharpe_vs_bvol_main=R.sharpe_diff(rm.to_numpy(), rbm.to_numpy()), paths=paths)
        mats[cell] = (rm.to_numpy(float), (rm - rbm).to_numpy(float))
        print(tag, cell, f'{time.time() - t_all:.0f}s', rss(), 'MB', flush=True)
    res['runtime_s'] = round(time.time() - t_all, 1); res['maxrss_mb'] = rss()
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    np.savez_compressed(WD / f'dev_part_{tag}.npz', cells=np.array(R.CELLS), r=np.column_stack([mats[c][0] for c in R.CELLS]),
                        d=np.column_stack([mats[c][1] for c in R.CELLS]), dates=np.array(rm.index.values.astype('datetime64[ns]')))
    return out


# ================================================================ 彙整（--final）
def finalize(capfile, signoff, outdir):
    parts = {t: json.loads((WD / f'dev_part_{t}.json').read_text()) for t in ('U1', 'N0', 'MASK')}
    mats = {t: np.load(WD / f'dev_part_{t}.npz') for t in parts}
    cap = json.loads(Path(capfile).read_text())
    Q5 = {c: not cap['cells'][c]['capacity_unexecutable'] for c in R.CELLS}

    def sel_of(tag, q5=Q5):
        X = parts[tag]['cells']
        S = {c: X[c]['s_median'] for c in R.CELLS}; S['_n'] = {c: X[c]['n_pos'] for c in R.CELLS}
        return R.select(S, {c: X[c]['Q3'] for c in R.CELLS}, {c: X[c]['Q4'] for c in R.CELLS}, q5)
    main = sel_of('U1')
    fz = main['frozen']
    out = dict(PREREG_sha256=R.PREREG_SHA, PERIODS_sha256=PER.sha256, CAPCHECK_sha256=R.sha(capfile), CAPCHECK_SIGNOFF_sha256=R.sha(signoff),
               frozen=fz, frozen_gid=(R.GID[fz] if fz else None), table=main['table'], ranking=main.get('ranking', []),
               sens_N0=dict(frozen=sel_of('N0')['frozen']), sens_MASK=dict(frozen=sel_of('MASK')['frozen']),
               D2_2_b_frozen_without_Q5=sel_of('U1', {c: True for c in R.CELLS})['frozen'],
               capcheck_summary=cap['summary'], parts_runtime={t: parts[t]['runtime_s'] for t in parts})
    out['D2_2_b_would_be_D1'] = bool(out['D2_2_b_frozen_without_Q5'] and out['D2_2_b_frozen_without_Q5'].endswith('D1'))
    sys.path.insert(0, str(R.RS / 'governance'))
    import mtlib
    Dm = mats['U1']['d']
    try:
        pb = mtlib.pbo_cscv(Dm, S=16, metric='sharpe')
        out['PBO'] = {k: v for k, v in pb.items() if k != 'logits'}
        out['PBO']['logit_quantiles'] = [float(np.quantile(pb['logits'], q)) for q in (0.05, 0.25, 0.5, 0.75, 0.95)]
        out['PBO']['overfit'] = bool(pb['pbo'] >= 0.5)
    except Exception as e:                                   # 資料不足時照 MT_SPEC 3.2 寫「樣本不足」
        out['PBO'] = dict(error=str(e))
    if fz:
        ci = list(mats['U1']['cells']).index(fz)
        rz = mats['U1']['r'][:, ci]
        cmp = {}
        for lab, other in (('second', main['ranking'][1] if len(main['ranking']) > 1 else None), ('current', R.CURRENT)):
            if other and other != fz:
                cmp[lab] = dict(cell=other, **R.sharpe_diff(rz, mats['U1']['r'][:, list(mats['U1']['cells']).index(other)]))
        out['frozen_vs'] = cmp
        X = parts['U1']['cells'][fz]
        out['sigma_star_frozen'] = X['sigma_star']
    out['sens'] = {t: {c: dict(s_median=parts[t]['cells'][c]['s_median'], n_pos=parts[t]['cells'][c]['n_pos'], Q3=parts[t]['cells'][c]['Q3'], Q4=parts[t]['cells'][c]['Q4'])
                       for c in R.CELLS} for t in ('N0', 'MASK')}
    out['report_cells'] = {c: {k: v for k, v in parts['U1']['cells'][c].items() if k != 'paths'} for c in R.CELLS}
    out['report_paths'] = {c: parts['U1']['cells'][c]['paths'] for c in R.CELLS}
    (outdir / 'DEV_RESULTS.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    lines = ['R2008 FROZEN（dev.py --final 產生；PREREG 5.5）', f'PREREG_sha256={R.PREREG_SHA}', f'PERIODS_sha256={PER.sha256}',
             f'CAPCHECK_sha256={out["CAPCHECK_sha256"]}', f'CODE_sha256_file={R.sha(H / "CODE.sha256") if (H / "CODE.sha256").exists() else "dry"}',
             f'FROZEN={fz or "無"}', f'FROZEN_GID={out["frozen_gid"] or "無"}', f'SIGMA_STAR={out.get("sigma_star_frozen", "")}', '', 'cell\tgid\ts\tn_pos\ts_tilde\tQ1\tQ2\tQ3\tQ4\tQ5\tok']
    for c in R.CELLS:
        t = main['table'][c]
        lines.append('\t'.join(str(x) for x in (c, t['gid'], repr(t['s']), t['n_pos'], repr(t['s_tilde']), t['Q1'], t['Q2'], t['Q3'], t['Q4'], t['Q5'], t['ok'])))
    (outdir / 'FROZEN.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    (outdir / 'FROZEN.sha256').write_text(f'{R.sha(outdir / "FROZEN.txt")}  FROZEN.txt\n')
    return out


# ================================================================ 乾跑（K4）
def dry():
    idx = pd.DatetimeIndex(pd.read_csv(R.AG / 'long_base_v3' / 'base_daily_v3.csv.gz', usecols=['date'], parse_dates=['date'])['date'])
    idx = idx[(idx >= DEV0) & (idx <= DEV1)]
    rng = np.random.default_rng(275)
    e50_lr = pd.Series(rng.normal(0.0002, 0.012, len(idx) - 1), index=idx[1:])

    def nav_of(cell, cap, s):
        g = np.random.default_rng(abs(hash((cell, cap, s))) % (2 ** 32))
        return pd.Series(cap * np.exp(np.r_[0, np.cumsum(g.normal(0.0003, 0.013, len(idx) - 1))]), index=idx)
    for t in ('U1', 'N0', 'MASK'):
        run_part(t, fake=(nav_of, e50_lr))
    cap = dict(cells={c: dict(capacity_unexecutable=(i % 7 == 3)) for i, c in enumerate(R.CELLS)}, summary=dict(dry=True))
    (WD / 'CAPCHECK.json').write_text(json.dumps(cap)); (WD / 'SIGNOFF.txt').write_text('dry')
    out = finalize(WD / 'CAPCHECK.json', WD / 'SIGNOFF.txt', WD)
    assert set(out['table']) == set(R.CELLS) and (WD / 'FROZEN.txt').exists()
    fl = [c for c in R.CELLS if cap['cells'][c]['capacity_unexecutable']]
    assert out['frozen'] not in fl, 'K7：容量不可執行的格被凍結'
    print('dry frozen', out['frozen'], 'PBO', out.get('PBO'))
    shutil.rmtree(WD, ignore_errors=True)
    print('dry ok (output removed)')


if DRY:
    dry()
else:
    capf, cs = H / 'CAPCHECK.json', H / 'CAPCHECK.sha256'
    so = H / 'CAPCHECK_SIGNOFF.txt'
    if not capf.exists() or not cs.exists() or cs.read_text().split()[0] != R.sha(capf):
        raise R.Refuse('K7：CAPCHECK.json 不存在或與 CAPCHECK.sha256 不符')
    if not so.exists() or R.sha(capf) not in so.read_text():
        raise R.Refuse('未經交易研究員簽核（CAPCHECK_SIGNOFF.txt 不存在或未引用 CAPCHECK 雜湊）：不得進 dev（PREREG 四之二、MON R5）')
if DRY:
    pass
elif PART:
    run_part(PART)
elif FINAL:
    if (H / 'FROZEN.txt').exists() or (H / 'DEV_RESULTS.json').exists():
        raise R.Refuse('FROZEN.txt／DEV_RESULTS.json 已存在：只跑一次')
    o = finalize(capf, so, H)
    print('FROZEN', o['frozen'], o['frozen_gid'])
