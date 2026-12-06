#!/usr/bin/env python3
"""NEW-06 MAC-01 貨幣資金面擇時：正式執行／乾跑。一律 python3 -I -B。
用法：python3 -I -B run.py --real            → results.json、nav_main.csv.gz、switches_all.csv.gz（寫在本資料夾）
      python3 -I -B run.py --synthetic dry   → 只用 mlib.make_synth 合成資料，輸出到 dry/
執行輸出請 | tee -a run_log.txt（CHECKLIST D5）。規則見 PREREG.txt。"""
import sys, json, time, math, resource
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import mlib as M

N_TRIALS = 4548
MIN_TRAIN_SWITCH = 4


def in_win(idx, a, b):
    return (idx >= pd.Period(a, 'M').to_timestamp()) & (idx <= pd.Period(b, 'M').to_timestamp(how='end'))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ''
    if mode == '--real':
        D = M.load_real(); outdir = HERE; real = True
    elif mode == '--synthetic':
        outdir = HERE / (sys.argv[2] if len(sys.argv) > 2 else 'dry'); outdir.mkdir(exist_ok=True)
        D = M.make_synth(); real = False
    else:
        print(__doc__); sys.exit(2)
    if real and (outdir / 'results.json').exists():
        print('results.json 已存在，拒絕重跑（PREREG 第十三節）'); sys.exit(3)
    t_begin = time.time()
    print(f'[{time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())} UTC] NEW-06 run.py {mode} 開始；N_TRIALS={N_TRIALS}')
    IDX = D['IDX']; t0 = M.t0_index(IDX)
    print(f'帳戶起始日 {IDX[t0].date()}；日曆 {len(IDX)} 天，止於 {IDX[-1].date()}')
    surge = M.load_surge(IDX) if real else M.synth_surge(IDX)
    surge = surge.reindex(IDX[t0:])
    e50 = M.e50_nav(D, t0=t0); cash = M.cash_nav(D, t0=t0)
    WINS = {'train': M.TRAIN, 'valid': M.VALID, 'full': M.FULL}
    res = dict(meta=dict(mode=mode, n_trials=N_TRIALS, t0=str(IDX[t0].date()), end=str(IDX[-1].date()), cells=list(M.CELLS), desc_cells=list(M.DESC_CELLS)))
    res['bench'] = {'E50': {w: M.win(e50, *ab, N_TRIALS) for w, ab in WINS.items()}, 'CASH': {w: M.win(cash, *ab, 1) for w, ab in WINS.items()}}
    res['bench']['E50_bears'] = M.bears(e50); res['bench']['CASH_bears'] = M.bears(cash)
    res['bench']['E50_yearly'] = M.yearly(e50); res['bench']['CASH_yearly'] = M.yearly(cash)
    navs = {'E50': e50, 'CASH': cash}
    allcells = {**M.CELLS, **M.DESC_CELLS}
    cells = {}; sw_all = []; wdays = {}
    for nm, (kind, offw) in allcells.items():
        r = {}
        for c in ['strict', 'x2', 'zero']:
            nav, wday, lg, csum = M.simulate(D, kind, offw, cost=c, t0=t0)
            if c == 'strict':
                navs[nm] = nav; wdays[nm] = wday
                lg2 = lg.copy(); lg2['cell'] = nm; sw_all.append(lg2)
                st = {}
                for w, ab in WINS.items():
                    m = in_win(lg['date'], *ab) if len(lg) else np.array([], bool)
                    x = lg[m] if len(lg) else lg
                    nsw = int((x['prev'].notna()).sum()) if len(x) else 0
                    mw = in_win(nav.index, *ab)
                    yrs = mw.sum() / M.ANN
                    avgnav = float(nav[mw].mean())
                    st[w] = dict(n_switch=nsw, switches_per_year=nsw / yrs, avg_weight_e50=float(wday[mw].mean()),
                                 frac_days_out=float((wday[mw] < 1).mean()), cost_sum=float(x['cost'].sum()) if len(x) else 0.0,
                                 cost_pct_nav_per_year=(float(x['cost'].sum()) / avgnav / yrs) if len(x) else 0.0)
                r['stats'] = st
                r['bears'] = M.bears(nav); r['yearly'] = M.yearly(nav)
                rs = nav.pct_change(); rsg = surge.pct_change(fill_method=None); re_ = e50.pct_change()
                corr = {}
                for w, ab in WINS.items():
                    mw = in_win(nav.index, *ab)
                    corr[w] = dict(surge=float(rs[mw].corr(rsg[mw])), e50=float(rs[mw].corr(re_[mw])))
                r['corr'] = corr
                eps = M.episodes(wday)
                r['episodes_full'] = M.episode_contrib(nav, e50, eps)
            else:
                navs[f'{nm}__{c}'] = nav
            r[c] = {w: M.win(nav, *ab, N_TRIALS) for w, ab in WINS.items()}
            if c != 'strict':
                r[c + '_bears'] = M.bears(nav)
        cells[nm] = r
        tr, va = r['strict']['train'], r['strict']['valid']
        print(f'{nm:10s} 訓練 年化 {tr["CAGR"]*100:7.2f}% Sh {tr["sharpe"]:.3f} MDD {tr["maxDD"]*100:7.2f}% 切換 {r["stats"]["train"]["n_switch"]:3d} | '
              f'驗證 年化 {va["CAGR"]*100:7.2f}% Sh {va["sharpe"]:.3f} MDD {va["maxDD"]*100:7.2f}% 切換 {r["stats"]["valid"]["n_switch"]:3d}')
    eb = res['bench']['E50']
    print(f'0050       訓練 年化 {eb["train"]["CAGR"]*100:7.2f}% Sh {eb["train"]["sharpe"]:.3f} MDD {eb["train"]["maxDD"]*100:7.2f}%     | '
          f'驗證 年化 {eb["valid"]["CAGR"]*100:7.2f}% Sh {eb["valid"]["sharpe"]:.3f} MDD {eb["valid"]["maxDD"]*100:7.2f}%')
    res['cells'] = cells
    # ---------------- 選格（只看訓練段、嚴成本；只在 8 主格中選）
    e_tr_sh = eb['train']['sharpe']
    elig = [nm for nm in M.CELLS if cells[nm]['strict']['train']['sharpe'] > e_tr_sh and cells[nm]['stats']['train']['n_switch'] >= MIN_TRAIN_SWITCH]
    key = lambda nm: (cells[nm]['strict']['train']['sharpe'], cells[nm]['strict']['train']['CAGR'])
    if elig:
        sel = max(elig, key=key); sel_status = 'selected'
    else:
        pool = [nm for nm in M.CELLS if cells[nm]['stats']['train']['n_switch'] >= MIN_TRAIN_SWITCH] or list(M.CELLS)
        sel = max(pool, key=key); sel_status = 'none_eligible_reference_only'
    res['selection'] = dict(eligible=elig, selected=sel, status=sel_status, e50_train_sharpe=e_tr_sh)
    print(f'選格：合格 {elig}；{"選中" if elig else "沒有合格格，備查格（不判通過）"} {sel}')
    # ---------------- 判定
    s = cells[sel]; ev = eb['valid']
    def k123(w):
        return dict(K1=w['sharpe'] > ev['sharpe'], K2=w['maxDD'] >= ev['maxDD'] + 0.10, K3=w['CAGR'] >= ev['CAGR'] - 0.05)
    k = k123(s['strict']['valid']); kx2 = k123(s['x2']['valid'])
    K4 = all(kx2.values())
    K5 = s['strict']['valid']['dsr'] >= 0.95
    nav_s = navs[sel]
    eps_v = M.episodes(wdays[sel], *M.VALID)
    con_v = M.episode_contrib(nav_s, e50, eps_v)
    order = sorted(range(len(con_v)), key=lambda i: -con_v[i]['contrib_log'])
    neut = {}
    for kk in [1, 2, 3]:
        drop = [eps_v[i] for i in order[:kk] if con_v[i]['contrib_log'] > 0]
        nn = M.neutralize(nav_s, e50, drop)
        neut[f'top{kk}'] = dict(dropped=[con_v[i] for i in order[:kk] if con_v[i]['contrib_log'] > 0],
                                 valid=M.win(nn, *M.VALID, N_TRIALS), full=M.win(nn, *M.FULL, N_TRIALS))
    K6 = (len(con_v) > 0) and (neut['top1']['valid']['sharpe'] > ev['sharpe'])
    # 全期集中度（描述）
    eps_f = M.episodes(wdays[sel]); con_f = M.episode_contrib(nav_s, e50, eps_f)
    of = sorted(range(len(con_f)), key=lambda i: -con_f[i]['contrib_log'])
    neut_full = {}
    for kk in [1, 2, 3]:
        drop = [eps_f[i] for i in of[:kk] if con_f[i]['contrib_log'] > 0]
        nn = M.neutralize(nav_s, e50, drop)
        neut_full[f'top{kk}'] = dict(dropped=[con_f[i] for i in of[:kk] if con_f[i]['contrib_log'] > 0],
                                      train=M.win(nn, *M.TRAIN, N_TRIALS), valid=M.win(nn, *M.VALID, N_TRIALS), full=M.win(nn, *M.FULL, N_TRIALS))
    pos = [c['contrib_log'] for c in con_v if c['contrib_log'] > 0]
    verdict = 'PASS' if (sel_status == 'selected' and all(k.values()) and K4 and K5 and K6) else 'FAIL'
    res['judgement'] = dict(cell=sel, status=sel_status, K1=k['K1'], K2=k['K2'], K3=k['K3'], K4=K4, K4_detail=kx2, K5=K5, K6=K6, verdict=verdict,
                            valid=s['strict']['valid'], valid_x2=s['x2']['valid'], e50_valid=ev,
                            episodes_valid=con_v, sum_pos_contrib=float(sum(pos)), sum_all_contrib=float(sum(c['contrib_log'] for c in con_v)),
                            neutralize_valid=neut, episodes_full=con_f, neutralize_full=neut_full)
    print(f'判定格 {sel}（{sel_status}）：K1 {k["K1"]} K2 {k["K2"]} K3 {k["K3"]} K4 {K4} K5 {K5}（DSR {s["strict"]["valid"]["dsr"]:.3f}） K6 {K6} → {verdict}')
    print(f'  驗證：年化 {s["strict"]["valid"]["CAGR"]*100:.2f}%（0050 {ev["CAGR"]*100:.2f}%）Sh {s["strict"]["valid"]["sharpe"]:.3f}（{ev["sharpe"]:.3f}）'
          f' MDD {s["strict"]["valid"]["maxDD"]*100:.2f}%（{ev["maxDD"]*100:.2f}%）；成本×2 年化 {s["x2"]["valid"]["CAGR"]*100:.2f}% Sh {s["x2"]["valid"]["sharpe"]:.3f}'
          f' MDD {s["x2"]["valid"]["maxDD"]*100:.2f}%；拿掉最大空手段後 Sh {neut["top1"]["valid"]["sharpe"]:.3f}')
    # ---------------- 安慰劑（描述，不計試驗數）：選中格月目標序列循環平移
    kind, offw = allcells[sel]
    tg = M.targets(D, kind, offw, t0)
    tlist = sorted(tg); wl = [tg[t][0] for t in tlist]
    plc = []
    for sh in range(1, len(wl)):
        ov = {tlist[i]: wl[(i - sh) % len(wl)] for i in range(len(wl))}
        nav_p, _, _, _ = M.simulate(D, kind, offw, cost='strict', t0=t0, override=ov)
        plc.append(dict(shift=sh, train_sh=M.win(nav_p, *M.TRAIN)['sharpe'], valid_sh=M.win(nav_p, *M.VALID)['sharpe'],
                        valid_cagr=M.win(nav_p, *M.VALID)['CAGR'], valid_mdd=M.win(nav_p, *M.VALID)['maxDD']))
    pv = np.array([p['valid_sh'] for p in plc]); pt = np.array([p['train_sh'] for p in plc])
    res['placebo'] = dict(n=len(plc), valid_sh_pct_rank=float((pv < s['strict']['valid']['sharpe']).mean()),
                          train_sh_pct_rank=float((pt < s['strict']['train']['sharpe']).mean()),
                          valid_sh_quantiles=[float(np.quantile(pv, q)) for q in (0.05, 0.25, 0.5, 0.75, 0.95)],
                          train_sh_quantiles=[float(np.quantile(pt, q)) for q in (0.05, 0.25, 0.5, 0.75, 0.95)])
    print(f'安慰劑（循環平移 {len(plc)} 次）：選中格驗證 Sharpe 勝過 {res["placebo"]["valid_sh_pct_rank"]*100:.1f}%、訓練 {res["placebo"]["train_sh_pct_rank"]*100:.1f}%')
    # ---------------- 50/50 與 SURGE（描述）
    rs = navs[sel].pct_change().fillna(0); rg = surge.pct_change(fill_method=None).fillna(0)
    mix = M.CAPITAL * (1 + 0.5 * rs + 0.5 * rg).cumprod()
    res['mix_surge_5050'] = {w: M.win(mix, *ab, N_TRIALS) for w, ab in WINS.items()}
    res['surge'] = {w: M.win(surge.dropna(), *ab, N_TRIALS) for w, ab in WINS.items()}
    res['timing'] = dict(seconds=time.time() - t_begin, peak_mem_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    # ---------------- 輸出
    out = pd.DataFrame({k_: v.reindex(IDX[t0:]) for k_, v in navs.items()})
    out['SURGE_navC'] = surge.reindex(IDX[t0:])
    for nm in allcells:
        out[f'{nm}__w'] = wdays[nm].reindex(IDX[t0:])
    out.round(4).to_csv(outdir / 'nav_main.csv.gz', index_label='date')
    pd.concat(sw_all, ignore_index=True).to_csv(outdir / 'switches_all.csv.gz', index=False)
    (outdir / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    print(f'完成：{res["timing"]["seconds"]:.1f} 秒、峰值記憶體 {res["timing"]["peak_mem_mb"]:.0f} MB；輸出 {outdir}')


if __name__ == '__main__':
    main()
