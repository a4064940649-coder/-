#!/usr/bin/env python3
"""R2008-FULL 全期版（agents/r2008_full/PREREG.txt；D-375）。36 格 × 20 條路徑在 2008-01-02～2026-10-22 全期連續模擬；不切窗、不做滾動推進與 P 段。
**性質（D-375 ③）：全期版沒有任何未看過的資料，任何結果都是樣本內描述；選出的格不得稱為「驗證通過」「樣本外」，不得作為加大資金的依據。**
步驟（各只跑一次；先提交後執行下一步；RUN_LOG 在 agents/r2008_full）：
  0. capcheck_full.py                    全期容量（只出比例）→ CAPCHECK_FULL.json＋.sha256；交易研究員簽核 CAPCHECK_FULL_SIGNOFF.txt；MON 抽核
  1. python3 -I -B full.py --part U1     主口徑（DIV-U1、V_BRIDGE）36 格 × 20 條 → series/full_part_U1.json、full_U1_{r,d}.csv.gz
  2. python3 -I -B full.py --final       選格（Q1～Q5；Q4＝前一半、後一半各自 > 0，D-376 ④）→ RANK.txt、RANK.sha256、FULL_RESULTS.json
  3. python3 -I -B full.py --part N0 ／ --part MASK ／ --sens-final   敏感度（只報告，不改 RANK）→ FULL_SENS.json
  python3 -I -B full.py --dry            乾跑：亂數淨值（固定種子）、獨立暫存目錄 scratchpad/r2008_full/dry/full_<程序號>，跑完 1～3 結構檢查後刪除。
排名表固定註明「第一名必然偏樂觀」並同列現行格與 0050；選到的格並列弱點（R2008 開發窗是否合格、V_MASK 下的 s、最大回撤與日期、對現行格的差；D-376 ④）。
計分與準則全部呼叫 r2008lib（唯讀 import；見 fulllib 說明）：s＝R.s_stat、σ*＝R.bvol_dev、標準誤 R.s_nw_se／R.sharpe_diff、選格 R.select、鄰格 R.neighbors。
與 R2008 dev.py 的差別只有：期間全期（σ*、Q3、s 都用全期）；Q4 分段照 fulllib.seg_masks（甲／乙）；每格多報逐年報酬、對 B-VOL 年化差、日曆天年化。"""
import sys, json, time, resource, gc, shutil
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import fulllib as F                                     # noqa: E402
R = F.R

ARGS = sys.argv[1:]
DRY = '--dry' in ARGS
PART = ARGS[ARGS.index('--part') + 1] if '--part' in ARGS else None
FINAL = '--final' in ARGS
SENSF = '--sens-final' in ARGS
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t_all = time.time()
S0, S1 = F.START, F.END
B = R.benchlib()


def path_stats(nav, bv, e50_lr):
    r = R.logret(nav); rb = bv['lr'].reindex(r.index)
    e50nav = np.exp(pd.concat([pd.Series([0.0], index=[nav.index[0]]), e50_lr.reindex(r.index)]).cumsum())
    bnav = bv['nav_panel'].reindex(nav.index)
    out = dict(s=R.s_stat(r, rb), cagr=R.cagr245(nav), cagr_cal=F.cagr_cal(nav), mdd=R.mdd(nav), sharpe=R.sharpe245(r.to_numpy()),
               ex_cagr_vs_0050=R.cagr245(nav) - R.cagr245(e50nav), ex_cagr_vs_bvol=R.cagr245(nav) - R.cagr245(bnav))
    out['s_seg'] = F.seg_s(r, rb, F.Q4_PLAN)
    return out


def dd_dates(nav):
    x = pd.Series(nav, dtype=float); u = x / x.cummax() - 1; lo = u.idxmin(); hi = x.loc[:lo].idxmax()
    rec = x.loc[lo:][x.loc[lo:] >= x.loc[hi]]
    return dict(mdd=float(u.min()), peak=str(hi.date()), trough=str(lo.date()), recovered=(str(rec.index[0].date()) if len(rec) else None))


def run_part(tag, outdir, fake=None):
    """一組（U1／N0／MASK）36 格 × 20 條全期。fake＝(nav_of, e50_lr) 乾跑用。"""
    serd = outdir / 'series'; serd.mkdir(parents=True, exist_ok=True)
    out = serd / f'full_part_{tag}.json'
    if fake is None:
        F.refuse_if_exists(out, serd / f'full_{tag}_r.csv.gz', serd / f'full_{tag}_d.csv.gz')
        R.set_div('N0' if tag == 'N0' else 'U1')
        T = R.engine()
        F.check_deps()
        F.run_log_start(f'full_part_{tag}')
        P, U = T.panel()
        assert P.IDX[P.t0] == S0 and P.IDX[-1] == S1
        Z, _F = R.scores(P, 'MASK' if tag == 'MASK' else 'B2'); del _F; gc.collect()
        e50_lr = R.logret(pd.Series(P.E50, index=P.IDX).loc[S0:S1])

        def nav_of(cell, cap, s):
            r = R.run_cell(T, P, U, Z, cell, cap, s)
            n = r.nav.loc[S0:S1]; yl = None
            del r; gc.collect()
            return n
    else:
        nav_of, e50_lr = fake
    res = dict(tag=tag, dry=fake is not None, PREREG_sha256=F.PREREG_SHA, provenance=F.provenance(), window=[str(S0.date()), str(S1.date())], cells={})
    mats = {}
    for cell in R.CELLS:
        nm = nav_of(cell, *R.MAIN)
        bv = R.bvol_dev(B, nm, str(S0.date()), str(S1.date()))
        rm = R.logret(nm); rbm = bv['lr'].reindex(rm.index)
        rb0 = R.bvol_rate0(B, bv['sigma_star'], nm, str(S0.date()), str(S1.date()))
        paths = {R.pkey(*R.MAIN): path_stats(nm, bv, e50_lr)}; s0 = {R.pkey(*R.MAIN): R.s_stat(rm, rb0.reindex(rm.index))}
        for cap, s in R.PATHS:
            if (cap, s) != R.MAIN:
                n_ = nav_of(cell, cap, s)
                paths[R.pkey(cap, s)] = path_stats(n_, bv, e50_lr)
                r_ = R.logret(n_); s0[R.pkey(cap, s)] = R.s_stat(r_, rb0.reindex(r_.index)); del n_
        med, npos = R.cell_summary({k: v['s'] for k, v in paths.items()})
        jp = [R.pkey(c, s) for (c, s) in R.JUDGE_PATHS]
        seg = [float(np.median([paths[k]['s_seg'][i] for k in jp])) for i in range(2)]
        m0_, n0_ = R.cell_summary(s0)
        res['cells'][cell] = dict(gid=R.GID[cell], s_median=med, n_pos=npos, seg_s_median=seg, Q4=F.q4_pass(seg), drawdown_main=dd_dates(nm),
                                  sigma_star=bv['sigma_star'], sigma_days=bv['ndays'], mdd_main=R.mdd(nm), mdd_bvol=R.mdd(bv['nav_panel']),
                                  Q3=bool(R.mdd(nm) >= R.mdd(bv['nav_panel']) - 0.05),
                                  main=dict(cagr=R.cagr245(nm), cagr_cal=F.cagr_cal(nm), mdd=R.mdd(nm), sharpe=R.sharpe245(rm.to_numpy()), yearly=F.yearly(nm),
                                            bvol_cagr=R.cagr245(bv['nav_panel']), bvol_sharpe=R.sharpe245(rbm.to_numpy()), bvol_yearly=F.yearly(bv['nav_panel'])),
                                  s_nw_se_main=R.s_nw_se(rm, rbm), sharpe_vs_bvol_main=R.sharpe_diff(rm.to_numpy(), rbm.to_numpy(), nboot=(300 if fake is not None else 10000)),
                                  rate0=dict(s_median=m0_, n_pos=n0_, note='利率＝0 情境；只報告（D-338）'), paths=paths)
        mats[cell] = (rm, rm - rbm)
        print(tag, cell, f'{time.time() - t_all:.0f}s', rss(), 'MB', flush=True)
    e50n = np.exp(pd.concat([pd.Series([0.0], index=[S0]), e50_lr]).cumsum())
    res['e50'] = dict(cagr=R.cagr245(e50n), cagr_cal=F.cagr_cal(e50n), mdd=R.mdd(e50n), sharpe=R.sharpe245(e50_lr.to_numpy()), drawdown=dd_dates(e50n), yearly=F.yearly(e50n))
    res['runtime_s'] = round(time.time() - t_all, 1); res['maxrss_mb'] = rss()
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    files = [out]
    for k, i in (('r', 0), ('d', 1)):
        f = serd / f'full_{tag}_{k}.csv.gz'
        pd.DataFrame({c: mats[c][i] for c in R.CELLS}).to_csv(f, float_format='%.17g')
        if f.stat().st_size > 5 * 2 ** 20:
            raise RuntimeError(f'{f.name} 超過 5MB')
        files.append(f)
    if fake is None:
        F.run_log_end(f'full_part_{tag}', files)
    return out


def load_part(tag, outdir):
    serd = outdir / 'series'
    if not DRY:
        F.step_gate(f'full_part_{tag}', serd / f'full_part_{tag}.json', serd / f'full_{tag}_r.csv.gz', serd / f'full_{tag}_d.csv.gz')
    x = json.loads((serd / f'full_part_{tag}.json').read_text())
    dd = pd.read_csv(serd / f'full_{tag}_d.csv.gz', index_col=0, parse_dates=True)
    return x, dd


def sel_of(X, Q5, plan=None):
    S = {c: X['cells'][c]['s_median'] for c in R.CELLS}; S['_n'] = {c: X['cells'][c]['n_pos'] for c in R.CELLS}
    Q4 = {c: X['cells'][c]['Q4'] for c in R.CELLS}
    return R.select(S, {c: X['cells'][c]['Q3'] for c in R.CELLS}, Q4, Q5)


def capacity_gate():
    capf, cs, so = H / 'CAPCHECK_FULL.json', H / 'CAPCHECK_FULL.sha256', H / 'CAPCHECK_FULL_SIGNOFF.txt'
    for f in (capf, cs, so):
        if not f.exists() or not F.committed(f):
            raise F.Refuse(f'{f.name} 不存在或未 commit')
    h = F.sha(capf)
    if cs.read_text().split()[0] != h:
        raise F.Refuse('CAPCHECK_FULL.json 與 .sha256 不符')
    cap = json.loads(capf.read_text())
    if cap.get('dry') is not False or cap.get('PREREG_sha256') != F.PREREG_SHA or set(cap['cells']) != set(R.CELLS) or any(len(v['paths']) != 20 for v in cap['cells'].values()):
        raise F.Refuse('容量檔是乾跑、PREREG 不符，或不是 36 格 × 20 條')
    txt = so.read_text(encoding='utf-8')
    if h not in txt or '簽核：通過' not in txt or '職位：交易研究員' not in txt:
        raise F.Refuse('簽核檔沒有「簽核：通過」「職位：交易研究員」與容量檔雜湊')
    if (cap.get('provenance') or {}).get('CODE_sha256') != F.sha(H / 'CODE.sha256'):
        raise F.Refuse('容量檔由不同版本的程式產生')
    return capf, so, cap


def finalize(cap, capf, signoff, outdir, plan):
    X, dd = load_part('U1', outdir)
    Q5 = {c: not cap['cells'][c]['capacity_unexecutable'] for c in R.CELLS}
    main = sel_of(X, Q5, plan)
    fz = main['frozen']
    out = dict(PREREG_sha256=F.PREREG_SHA, Q4_plan=plan, CAPCHECK_sha256=F.sha(capf), CAPCHECK_SIGNOFF_sha256=F.sha(signoff), provenance=F.provenance(),
               nature='全期版沒有任何未看過的資料，任何結果都是樣本內描述；選出的格不得稱為「驗證通過」「樣本外」，不得作為加大資金的依據（D-375 ③）',
               top=fz, top_gid=(R.GID[fz] if fz else None), table=main['table'], ranking=main.get('ranking', []),
               rank_by_s_tilde=sorted(R.CELLS, key=lambda c: (-main['table'][c]['s_tilde'], -main['table'][c]['s'], R.CELLS.index(c))),
               no_pass_sentence=(None if fz else '2008～2026 在這些格子裡找不到依事前準則贏過 B-VOL 的規則'))
    sys.path.insert(0, str(R.RS / 'governance'))
    import mtlib
    try:
        pb = mtlib.pbo_cscv(dd[R.CELLS].to_numpy(float), S=16, metric='sharpe')
        out['PBO'] = {k: v for k, v in pb.items() if k != 'logits'}; out['PBO']['overfit'] = bool(pb['pbo'] >= 0.5)
    except Exception as e:
        out['PBO'] = dict(error=str(e), note='樣本不足')
    out['report_cells'] = {c: {k: v for k, v in X['cells'][c].items() if k != 'paths'} for c in R.CELLS}
    out['report_paths'] = {c: X['cells'][c]['paths'] for c in R.CELLS}
    out['e50'] = X['e50']
    out['rank_note'] = '第一名必然偏樂觀（在已看過的資料上，從 36 格中挑出的最大值）；同列現行格 G01 與 0050（D-376 ④）'
    out['current_G01'] = dict(table=main['table'][R.CURRENT], main=X['cells'][R.CURRENT]['main'], drawdown_main=X['cells'][R.CURRENT]['drawdown_main'])
    if fz:
        out['top_weaknesses'] = weaknesses(fz, X, None)
    out['DSR'] = dsr_report([c for c in dict.fromkeys([fz, R.CURRENT]) if c], X, outdir)
    (outdir / 'FULL_RESULTS.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    lines = ['R2008-FULL RANK（full.py --final；樣本內描述，不是驗證）', f'PREREG_sha256={F.PREREG_SHA}', f'Q4_PLAN={plan}', f'CAPCHECK_FULL_sha256={out["CAPCHECK_sha256"]}',
             f'CODE_sha256_file={out["provenance"]["CODE_sha256"]}', f'TOP={fz or "無"}', f'TOP_GID={out["top_gid"] or "無"}', '',
             '註：第一名必然偏樂觀；現行格 G01 照列於表中，0050 列於表末（D-376 ④）。', '',
             'cell\tgid\ts\tn_pos\ts_tilde\tQ1\tQ2\tQ3\tQ4\tQ5\tok']
    for c in out['rank_by_s_tilde']:
        t = main['table'][c]
        lines.append('\t'.join(str(x) for x in (c, t['gid'], repr(t['s']), t['n_pos'], repr(t['s_tilde']), t['Q1'], t['Q2'], t['Q3'], t['Q4'], t['Q5'], t['ok'])))
    e = X['e50']
    lines.append('\t'.join(['0050', '—', '—', '—', '—', '—', '—', '—', '—', '—', '—', f'cagr={e["cagr"]!r}', f'mdd={e["mdd"]!r}', f'sharpe={e["sharpe"]!r}']))
    (outdir / 'RANK.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    (outdir / 'RANK.sha256').write_text(f'{F.sha(outdir / "RANK.txt")}  RANK.txt\n')
    return out


def weaknesses(cell, X, Xmask):
    """D-376 ④：選到的格並列弱點：(a) R2008 切窗版開發窗是否合格；(b) V_MASK 下的 s（Xmask 給時）；(c) 全期最大回撤與日期；(d) 對現行格的差。"""
    dev = R2D_DEV.get('table', {}).get(cell) if R2D_DEV else None
    c, g = X['cells'][cell], X['cells'][R.CURRENT]
    return dict(cell=cell, r2008_dev=(dict(Q1=dev['Q1'], Q2=dev['Q2'], Q3=dev['Q3'], Q4=dev['Q4'], Q5=dev['Q5'], ok=dev['ok']) if dev else '（乾跑：無 R2008 DEV_RESULTS）'),
                v_mask_s=(Xmask['cells'][cell]['s_median'] if Xmask else '見 FULL_SENS.json（敏感度跑完後填）'),
                drawdown=c['drawdown_main'], vs_current=dict(cagr=c['main']['cagr'] - g['main']['cagr'], s=c['s_median'] - g['s_median'], mdd=c['main']['mdd'] - g['main']['mdd']))


def dsr_report(cells, X, outdir):
    """DSR（只報告）：主跑日對數報酬；N＝帳尾累計 N、N_upper＝R.ledger_N_upper()（執行時讀帳尾；乾跑同樣讀帳本，只讀）。"""
    import csv
    sys.path.insert(0, str(R.AG / 'long_base_v3'))
    import longlib as LB
    with open(R.RS / 'governance' / 'trial_registry.csv', encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    n_full = int(str(rows[-1]['累計N']).replace(',', '')); n_up, seq = R.ledger_N_upper()
    rr = pd.read_csv(outdir / 'series' / 'full_U1_r.csv.gz', index_col=0, parse_dates=True)
    out = dict(N_full=n_full, N_upper=n_up, ledger_last_seq=rows[-1]['序'], cells={})
    for c in cells:
        r = rr[c].dropna(); sr = R.sharpe245(r.to_numpy())
        sk = float(r.skew()); ku = float(r.kurt() + 3)
        out['cells'][c] = dict(sharpe=sr, n=int(len(r)), DSR_full=LB.dsr(sr, len(r), n_full, skew=sk, kurt=ku), DSR_upper=LB.dsr(sr, len(r), n_up, skew=sk, kurt=ku))
    return out


R2D_DEV = (json.loads((F.R2D / 'DEV_RESULTS.json').read_text()) if (F.R2D / 'DEV_RESULTS.json').exists() and not DRY else None)


def sens_final(cap, outdir, plan):
    Q5 = {c: not cap['cells'][c]['capacity_unexecutable'] for c in R.CELLS}
    out = dict(note='敏感度只報告，不改動 RANK', RANK_sha256=F.sha(outdir / 'RANK.txt'), provenance=F.provenance())
    for t in ('N0', 'MASK'):
        X, _ = load_part(t, outdir)
        sel = sel_of(X, Q5, plan)
        out[t] = dict(top=sel['frozen'], cells={c: dict(s_median=X['cells'][c]['s_median'], n_pos=X['cells'][c]['n_pos'], Q3=X['cells'][c]['Q3'],
                                                      Q4=X['cells'][c]['Q4'], seg_s_median=X['cells'][c]['seg_s_median']) for c in R.CELLS})
        if t == 'MASK':
            XM = X
    top = json.loads((outdir / 'FULL_RESULTS.json').read_text()).get('top')
    if top:
        XU, _ = load_part('U1', outdir)
        out['top_weaknesses'] = weaknesses(top, XU, XM)
    (outdir / 'FULL_SENS.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


def dry():
    wd = F.dry_dir('full')
    idx = pd.DatetimeIndex(pd.read_csv(R.AG / 'long_base_v3' / 'base_daily_v3.csv.gz', usecols=['date'], parse_dates=['date'])['date'])
    idx = idx[(idx >= S0) & (idx <= S1)]
    e50_lr = pd.Series(F.dry_seed(0, 0).normal(0.0002, 0.012, len(idx) - 1), index=idx[1:])

    def mk(tag_i):
        def nav_of(cell, cap, s):
            ci = R.CELLS.index(cell); g = F.dry_seed(tag_i, ci + 1, R.PATHS.index((cap, s)) + 1)
            mu, sd = (0.0008, 0.007) if ci % 2 == 0 else (0.0006, 0.010)          # 正漂移、半數格低波動，讓乾跑也走到「有合格格」的分支
            return pd.Series(cap * np.exp(np.r_[0, np.cumsum(g.normal(mu, sd, len(idx) - 1))]), index=idx)
        return nav_of
    for t, i in (('U1', 1), ('N0', 2), ('MASK', 3)):
        run_part(t, wd, fake=(mk(i), e50_lr))
    cap = dict(cells={c: dict(capacity_unexecutable=(i % 7 == 3)) for i, c in enumerate(R.CELLS)}, dry=True)
    (wd / 'CAP.json').write_text(json.dumps(cap)); (wd / 'SIGN.txt').write_text('dry')
    summ = {}
    for plan in (F.Q4_PLAN,):
        o = finalize(cap, wd / 'CAP.json', wd / 'SIGN.txt', wd, plan)
        sens = sens_final(cap, wd, plan)
        fl = [c for c in R.CELLS if cap['cells'][c]['capacity_unexecutable']]
        assert o['top'] not in fl, 'K7：容量不可執行的格被選為第一名'
        assert set(o['table']) == set(R.CELLS) and len(o['rank_by_s_tilde']) == 36 and (wd / 'RANK.txt').exists() and (wd / 'FULL_SENS.json').exists()
        c0 = o['report_cells'][R.CURRENT]
        assert len(c0['main']['yearly']) == 19 and len(c0['seg_s_median']) == 2 and 'peak' in c0['drawdown_main'] and 'e50' in o and 'current_G01' in o
        assert (not o['top']) or ('top_weaknesses' in o and 'top_weaknesses' in sens and isinstance(sens['top_weaknesses']['v_mask_s'], float))
        assert 'DSR' in o and R.CURRENT in o['DSR']['cells']
        assert '第一名必然偏樂觀' in (wd / 'RANK.txt').read_text(encoding='utf-8') and '0050' in (wd / 'RANK.txt').read_text(encoding='utf-8')
        summ[plan] = dict(top=o['top'], n_ok=len(o['ranking']), PBO=o['PBO'].get('pbo'), sens_N0=sens['N0']['top'], sens_MASK=sens['MASK']['top'],
                          RANK_sha256=F.sha(wd / 'RANK.txt'))
    for f in wd.rglob('*'):
        if f.is_file():
            assert f.stat().st_size <= 5 * 2 ** 20, f.name
    assert any(v['top'] for v in summ.values()), '乾跑沒有走到「有合格格」的分支'
    print('DRY SUMMARY', json.dumps(summ, ensure_ascii=False))
    shutil.rmtree(wd, ignore_errors=True)
    print('dry ok (output removed)')


if __name__ == '__main__':
    if DRY:
        dry()
    else:
        assert FINAL or SENSF or PART in ('U1', 'N0', 'MASK'), __doc__
        F.gates()
        capf, so, CAP = capacity_gate()
        if PART == 'U1':
            run_part('U1', H)
        elif FINAL:
            if F.Q4_PLAN != '乙':
                raise F.Refuse('Q4 分段須為 D-376 ④ 裁定的「乙」')
            F.refuse_if_exists(H / 'RANK.txt', H / 'RANK.sha256', H / 'FULL_RESULTS.json')
            F.run_log_start('full_final')
            o = finalize(CAP, capf, so, H, F.Q4_PLAN)
            F.run_log_end('full_final', [H / 'RANK.txt', H / 'RANK.sha256', H / 'FULL_RESULTS.json'])
            print('TOP', o['top'], o['top_gid'])
        else:
            for f in ('RANK.txt', 'RANK.sha256', 'FULL_RESULTS.json'):
                if not (H / f).exists() or not F.committed(H / f):
                    raise F.Refuse(f'{f} 未 commit；敏感度要在主口徑結果 commit 之後才跑')
            if SENSF:
                F.refuse_if_exists(H / 'FULL_SENS.json')
                F.run_log_start('full_sens_final')
                sens_final(CAP, H, F.Q4_PLAN)
                F.run_log_end('full_sens_final', [H / 'FULL_SENS.json'])
            else:
                run_part(PART, H)
