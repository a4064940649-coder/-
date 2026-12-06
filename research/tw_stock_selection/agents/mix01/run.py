#!/usr/bin/env python3
"""MIX-01 正式／乾跑執行。用法：
  python3 -I -B run.py --dry            只用合成資料（mixlib.make_synth），輸出寫 agents/mix01/dry/
  python3 -I -B run.py --real N_TRIALS  正式執行一次（N_TRIALS＝PREREG 寫死的累計試驗數），輸出寫 agents/mix01/
規則見 PREREG.txt。輸出：results.json、nav_mix.csv.gz、bodies.csv.gz（--dry 時在 dry/）。執行紀錄由呼叫端 tee -a run_log.txt。"""
import sys, json, time, resource
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mixlib as M  # noqa: E402


def pct(x):
    return f'{x * 100:6.2f}%' if x is not None and np.isfinite(x) else '   n/a'


def stats3(nav, n):
    return dict(train=M.win(nav, *M.TRAIN, n), valid=M.win(nav, *M.VALID, n), full=M.win(nav, *M.FULL, n))


def run_set(D, R, R2, F, cols, method, avail_start, cost_rate, extra=None):
    fn, ov = M.METHODS[method]
    wtab = M.weight_table(method, cols, R, D['IDX'], avail_start)
    kw = dict(overlay=ov, gap_w=D['gap_w'], r50=D['r50'], rdep=D['rdep'], n6w=D['gap_w'])
    s1 = M.simulate(R, F, cols, wtab, cost_rate, avail_start, **kw)
    s2 = M.simulate(R2, F, cols, wtab, cost_rate, avail_start, cmult=2.0, **kw)
    return wtab, s1, s2


def main():
    mode = sys.argv[1]
    t_begin = time.time()
    if mode == '--dry':
        D, truth = M.make_synth(); N = 9999; out = HERE / 'dry'
    elif mode == '--real':
        D = M.load_real(); truth = None; N = int(sys.argv[2]); out = HERE
    else:
        raise SystemExit('mode?')
    out.mkdir(exist_ok=True)
    IDX = D['IDX']
    print(f'=== MIX-01 {mode} 開始 {time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())} UTC；N_TRIALS={N}；日曆 {len(IDX)} 日 {IDX[0].date()}～{IDX[-1].date()}')
    D['r50'] = D['e50'].pct_change(); D['rdep'] = D['dep'].pct_change()
    n6 = [k for k in M.ORDER if k.startswith('N6_')][0]
    D['gap_w'] = D['comps'][n6]['w']
    B, B2, F, diag = M.bodies(D)
    avail_start = {k: D['comps'][k]['start'] for k in M.ORDER}
    cost_rate = {k: M.COMPS[k]['c'] for k in M.ORDER}
    res = dict(meta=dict(mode=mode, n_trials=N, calendar=[str(IDX[0].date()), str(IDX[-1].date()), len(IDX)],
                         comps=M.ORDER, avail_start={k: str(v.date()) for k, v in avail_start.items()},
                         cost=dict(C_STOCK=M.C_STOCK, C_CB=M.C_CB, C_E50=M.C_E50, E50_BUY=M.E50_BUY, E50_SELL=M.E50_SELL)))

    # ---------------- 拆分品質
    rq = {}
    for k in M.ORDER:
        f = F[k]; q = dict(avg_stockfrac_full=float((1 - f).loc[f.notna()].mean()), reported=M.REPORTED_STOCKFRAC.get(k))
        if truth is not None and M.COMPS[k]['kind'] != 'timing':
            tf = pd.Series(truth[k], IDX)
            q['synthetic_max_abs_err_f'] = float((f - tf).abs().max()); q['synthetic_mean_abs_err_f'] = float((f - tf).abs().mean())
        if k in diag:
            dg = diag[k]
            nr = (1 + dg['recon'].fillna(0)).cumprod(); no = (1 + dg['official'].fillna(0)).cumprod()
            q['vs_official_alt'] = dict(alt=dg['alt'], alt_kind=dg['alt_kind'],
                                        recon=dict(train=M.win(nr, *M.TRAIN)['CAGR'], valid=M.win(nr, *M.VALID)['CAGR']),
                                        official=dict(train=M.win(no, *M.TRAIN)['CAGR'], valid=M.win(no, *M.VALID)['CAGR']),
                                        daily_corr=float(dg['recon'].corr(dg['official'])))
        rq[k] = q
    res['recon_quality'] = rq
    for k, q in rq.items():
        s = f"拆分 {k:22s} 平均股票部位 {pct(q['avg_stockfrac_full'])}（原公布 {pct(q['reported']) if q['reported'] else '   n/a'}）"
        if 'synthetic_max_abs_err_f' in q:
            s += f" 合成真值誤差 max {q['synthetic_max_abs_err_f']:.4f} mean {q['synthetic_mean_abs_err_f']:.5f}"
        if 'vs_official_alt' in q:
            v = q['vs_official_alt']
            s += (f" | 對官方 {v['alt']}：訓練 {pct(v['recon']['train'])} vs {pct(v['official']['train'])}，驗證 {pct(v['recon']['valid'])} vs "
                  f"{pct(v['official']['valid'])}，日相關 {v['daily_corr']:.3f}")
        print(s)

    # ---------------- 成分本體成績（描述）
    bench = stats3(D['e50'], N)
    res['bench_0050'] = dict(**bench, yearly=M.yearly(D['e50']), bears=M.bears(D['e50']))
    comp_stats = {}
    for k in M.ORDER:
        nb = (1 + B[k].fillna(0)).cumprod().where(IDX >= avail_start[k])
        no = D['comps'][k]['nav']
        comp_stats[k] = dict(body=stats3(nb, N) if avail_start[k] < pd.Timestamp('2008-01-02') else
                             dict(train=M.win(nb.dropna(), '2014-05', '2019-03', N), valid=M.win(nb.dropna(), *M.VALID, N), full=M.win(nb.dropna(), '2014-05', '2026-10', N)),
                             original=stats3(no.dropna(), N) if avail_start[k] < pd.Timestamp('2008-01-02') else
                             dict(train=M.win(no.dropna(), '2014-05', '2019-03', N), valid=M.win(no.dropna(), *M.VALID, N), full=M.win(no.dropna(), '2014-05', '2026-10', N)))
    res['component_stats'] = comp_stats

    # ---------------- 相關矩陣
    Rall = B.copy(); Rall['0050'] = D['r50']; Rall['SURGE'] = D['surge'].pct_change().where(IDX > pd.Timestamp('2008-01-02'))
    Rorig = pd.DataFrame({k: D['comps'][k]['nav'].pct_change().where(IDX > avail_start[k]) for k in M.ORDER}); Rorig['0050'] = D['r50']
    res['corr'] = {}
    for lab, (a, b) in (('train', M.TRAIN), ('valid', M.VALID), ('full', M.FULL)):
        m = M.period_mask(IDX, a, b)
        res['corr'][lab] = Rall.loc[m].corr(min_periods=60).round(4).to_dict()
        res['corr'][lab + '_original_vs_0050'] = Rorig.loc[m].corr(min_periods=60)['0050'].round(4).to_dict()
    # 低相關成分（事前定義：訓練段本體與 0050 日報酬相關 < 0.5；各成分自己的訓練窗）
    lowc = {}
    for k in M.ORDER:
        x = pd.concat([B[k], D['r50']], axis=1).loc[(IDX > avail_start[k]) & (IDX <= M.TRAIN_END)].dropna()
        lowc[k] = float(x.iloc[:, 0].corr(x.iloc[:, 1]))
    low_set = [k for k in M.ORDER if lowc[k] < 0.5]
    res['low_corr'] = dict(train_corr_body_vs_0050=lowc, members=low_set)
    print('訓練段本體 vs 0050 相關：' + '、'.join(f'{k.split("_")[0]} {v:.2f}' for k, v in lowc.items()) + f'；低相關子集合 {low_set}')

    # ---------------- 6 主格
    sims = {}; mres = {}
    for meth in M.METHODS:
        wtab, s1, s2 = run_set(D, B, B2, F, M.ORDER, meth, avail_start, cost_rate)
        sims[meth] = (s1, s2)
        st1 = stats3(s1['nav'], N); st2 = stats3(s2['nav'], N)
        yrs = (IDX[-1] - IDX[0]).days / 365.25
        mres[meth] = dict(weights={str(k.date()): v.round(6).to_dict() for k, v in wtab.items()}, strict=st1, x2=st2,
                          yearly=M.yearly(s1['nav']), bears=M.bears(s1['nav']),
                          judge=M.judge(st1['valid'], bench['valid'], st2['valid']),
                          cost=dict(rebalance_per_year=float(s1['reb_cost'].sum() / yrs), overlay_per_year=float(s1['ov_cost'].sum() / yrs),
                                    rebalance_turnover_per_year=float(s1['turn'].sum() / yrs)),
                          avg_idle_overlay_0050=float(s1['H'].mean()),
                          surge_corr={lab: float(s1['nav'].pct_change().loc[M.period_mask(IDX, a, b)].corr(Rall['SURGE'].loc[M.period_mask(IDX, a, b)]))
                                      for lab, (a, b) in (('train', M.TRAIN), ('valid', M.VALID), ('full', M.FULL))})
        v = st1['valid']; t = st1['train']
        print(f"{meth:18s} 訓練 {pct(t['CAGR'])} Sh {t['sharpe']:.3f} MDD {pct(t['maxDD'])} | 驗證 {pct(v['CAGR'])} Sh {v['sharpe']:.3f} MDD {pct(v['maxDD'])} "
              f"DSR {v['dsr']:.3f} | ×2 驗證 {pct(st2['valid']['CAGR'])} | 全期 {pct(st1['full']['CAGR'])} | K {mres[meth]['judge']}")
    res['methods'] = mres
    b = bench
    print(f"0050 含息          訓練 {pct(b['train']['CAGR'])} Sh {b['train']['sharpe']:.3f} MDD {pct(b['train']['maxDD'])} | 驗證 {pct(b['valid']['CAGR'])} "
          f"Sh {b['valid']['sharpe']:.3f} MDD {pct(b['valid']['maxDD'])} | 全期 {pct(b['full']['CAGR'])}")

    # ---------------- 選格（訓練段 Sharpe 最高）與判定
    sel = max(M.METHODS, key=lambda m: mres[m]['strict']['train']['sharpe'])
    s1, s2 = sims[sel]
    vm = mres[sel]['strict']['valid']; jg = mres[sel]['judge']
    k5 = vm['dsr'] >= 0.95
    cb = s1['contrib'].loc[M.period_mask(IDX, *M.VALID)].sum()
    top = cb.idxmax()
    cols4 = [c for c in M.ORDER if c != top]
    _, d41, d42 = run_set(D, B, B2, F, cols4, sel, avail_start, cost_rate)
    d4v = M.win(d41['nav'], *M.VALID, N); k6 = M.judge(d4v, bench['valid'])
    k6ok = all(k6.values())
    main_ok = all(jg.values())
    verdict = '通過' if (main_ok and k5 and k6ok) else ('主判定 K1～K4 通過、附帶 K5／K6 未全過（不列候選，只建議紙上追蹤）' if main_ok else '不通過')
    res['selection'] = dict(rule='訓練段 Sharpe 最高', train_sharpe={m: mres[m]['strict']['train']['sharpe'] for m in M.METHODS}, selected=sel)
    res['verdict'] = dict(selected=sel, K1=jg['K1'], K2=jg['K2'], K3=jg['K3'], K4=jg['K4'], K5_dsr=float(vm['dsr']), K5=bool(k5),
                          D4_top_contributor=top, D4_valid_contrib={k: float(v) for k, v in cb.items()},
                          D4_after_drop=dict(valid=d4v, x2_valid=M.win(d42['nav'], *M.VALID, N), K=k6), K6=bool(k6ok), verdict=verdict)
    print(f'選中 {sel}；K1 {jg["K1"]} K2 {jg["K2"]} K3 {jg["K3"]} K4 {jg["K4"]}；K5 DSR {vm["dsr"]:.4f}（N={N}）{k5}；'
          f'D4 拿掉 {top}：驗證 {pct(d4v["CAGR"])} Sh {d4v["sharpe"]:.3f} MDD {pct(d4v["maxDD"])} {k6} → {verdict}')

    # ---------------- 風險貢獻、報酬貢獻
    res['risk_contrib'] = {}
    for meth in sorted({sel, 'W1_EW'}):
        s = sims[meth][0]
        res['risk_contrib'][meth] = {lab: M.risk_contrib(s['A'], B, M.ORDER, a, b) for lab, (a, b) in (('train', M.TRAIN), ('valid', M.VALID))}
        res['risk_contrib'][meth]['return_contrib'] = {lab: s['contrib'].loc[M.period_mask(IDX, a, b)].sum().to_dict()
                                                       for lab, (a, b) in (('train', M.TRAIN), ('valid', M.VALID))}

    # ---------------- 描述格（計入試驗數；不入判定）
    desc = {}
    # D1 主組＋SURGE（選中法）
    BS = B.copy(); BS['SURGE'] = Rall['SURGE']; BS2 = B2.copy(); BS2['SURGE'] = Rall['SURGE']; FS = F.copy(); FS['SURGE'] = 0.0
    av1 = dict(avail_start); av1['SURGE'] = M.T_START; cr1 = dict(cost_rate); cr1['SURGE'] = M.C_STOCK
    _, x1, x2 = run_set(D, BS, BS2, FS, M.ORDER + ['SURGE'], sel, av1, cr1)
    desc['D1_main_plus_SURGE'] = dict(method=sel, strict=stats3(x1['nav'], N), x2=stats3(x2['nav'], N), bears=M.bears(x1['nav']))
    # D2 低相關子集合（選中法）
    if len(low_set) >= 2:
        _, y1, y2 = run_set(D, B, B2, F, low_set, sel, avail_start, cost_rate)
        desc['D2_low_corr_subset'] = dict(method=sel, members=low_set, strict=stats3(y1['nav'], N), x2=stats3(y2['nav'], N), bears=M.bears(y1['nav']),
                                          yearly=M.yearly(y1['nav']))
    else:
        desc['D2_low_corr_subset'] = dict(members=low_set, note='少於 2 個成分，不適用')
    # D3 原淨值不拆、等權
    RO = pd.DataFrame({k: D['comps'][k]['nav'].pct_change().where(IDX > avail_start[k]) for k in M.ORDER})
    RO2 = pd.DataFrame({k: D['comps'][k]['nav2'].pct_change().where(IDX > avail_start[k]) for k in M.ORDER})
    wt = M.weight_table('W1_EW', M.ORDER, RO, IDX, avail_start)
    z1 = M.simulate(RO, F, M.ORDER, wt, cost_rate, avail_start, n6w=D['gap_w'])
    z2 = M.simulate(RO2, F, M.ORDER, wt, cost_rate, avail_start, n6w=D['gap_w'], cmult=2.0)
    desc['D3_unsplit_EW'] = dict(strict=stats3(z1['nav'], N), x2=stats3(z2['nav'], N), bears=M.bears(z1['nav']), yearly=M.yearly(z1['nav']))
    res['descriptive'] = desc
    for kk, v in desc.items():
        if 'strict' in v:
            print(f"描述 {kk:20s} 訓練 {pct(v['strict']['train']['CAGR'])} Sh {v['strict']['train']['sharpe']:.3f} | 驗證 {pct(v['strict']['valid']['CAGR'])} "
                  f"Sh {v['strict']['valid']['sharpe']:.3f} MDD {pct(v['strict']['valid']['maxDD'])} | 全期 {pct(v['strict']['full']['CAGR'])}")

    # ---------------- 勘誤敏感度（不入判定）
    BE = M.apply_errata(B, IDX); BE2 = M.apply_errata(B2, IDX)
    sens = {}
    for meth in sorted({sel, 'W1_EW'}):
        _, e1, e2 = run_set(D, BE, BE2, F, M.ORDER, meth, avail_start, cost_rate)
        se1 = stats3(e1['nav'], N); se2 = stats3(e2['nav'], N)
        sens[meth] = dict(strict=se1, x2=se2, judge=M.judge(se1['valid'], bench['valid'], se2['valid']))
        print(f"勘誤後 {meth:16s} 訓練 {pct(se1['train']['CAGR'])} 驗證 {pct(se1['valid']['CAGR'])} Sh {se1['valid']['sharpe']:.3f} MDD {pct(se1['valid']['maxDD'])} K {sens[meth]['judge']}")
    res['errata_sensitivity'] = sens
    # ---------------- 拆分敏感度：有官方閒置現金／定存版本者改用官方版（S2、N4、N7 現金 0 利息＋重建閒置比例×定存；N9 定存），只嚴成本（不入判定）
    BA = B.copy()
    for k in diag:
        o = D['comps'][k]; ra = o['alt'].pct_change().where(IDX > avail_start[k])
        if M.COMPS[k]['alt_kind'] == 'zero':
            ra = ra + F[k].shift(1) * D['rdep']
        BA[k] = ra
    alt = {}
    for meth in sorted({sel, 'W1_EW'}):
        _, a1, _ = run_set(D, BA, B2, F, M.ORDER, meth, avail_start, cost_rate)
        sa = stats3(a1['nav'], N)
        alt[meth] = dict(strict=sa, judge_K1_K3=M.judge(sa['valid'], bench['valid']))
        print(f"官方替代版 {meth:12s} 訓練 {pct(sa['train']['CAGR'])} 驗證 {pct(sa['valid']['CAGR'])} Sh {sa['valid']['sharpe']:.3f} MDD {pct(sa['valid']['maxDD'])} K {alt[meth]['judge_K1_K3']}")
    res['alt_official_sensitivity'] = alt

    # ---------------- 輸出
    navs = {f'{m}': sims[m][0]['nav'] for m in M.METHODS}
    navs.update({f'{m}_x2': sims[m][1]['nav'] for m in M.METHODS})
    navs.update({'D1_main_plus_SURGE': x1['nav'], 'D3_unsplit_EW': z1['nav'], 'e50': D['e50'], 'dep': D['dep']})
    if 'strict' in desc['D2_low_corr_subset']:
        navs['D2_low_corr_subset'] = y1['nav']
    pd.DataFrame(navs).to_csv(out / 'nav_mix.csv.gz', float_format='%.4f', index_label='date')
    bo = pd.concat({'body': B, 'body_x2': B2, 'idle_frac': F}, axis=1)
    bo.columns = [f'{a}|{b}' for a, b in bo.columns]
    bo.to_csv(out / 'bodies.csv.gz', float_format='%.8g', index_label='date')
    res['runtime_s'] = time.time() - t_begin; res['peak_rss_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    with open(out / 'results.json', 'w') as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1, default=str)
    print(f'=== 完成 {res["runtime_s"]:.1f} 秒，峰值 {res["peak_rss_mb"]:.0f} MB；寫 {out}/results.json、nav_mix.csv.gz、bodies.csv.gz')
    return res


if __name__ == '__main__':
    main()
