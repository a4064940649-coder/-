#!/usr/bin/env python3
"""MIX-03 主程式。python3 -I -B run.py --synthetic [輸出資料夾] [擾動次數]   或   python3 -I -B run.py --real
--real：先核對 PREREG.sha256、CODE.sha256；results.json 已存在就拒跑。規則全部見 PREREG.txt。"""
import sys, json, time, hashlib, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mix03lib as L  # noqa: E402
MX, GL = L.MX, L.GL
AG = HERE.parent


def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


WINS = (('train', L.TRAIN), ('tune', L.TUNE), ('oos', L.OOS), ('full', L.FULL))


def trade_report(res, D, e50nav, a, b):
    tr = res['trades']; IDX = D['IDX']
    pa, pb = pd.Period(a, 'M').to_timestamp(), pd.Period(b, 'M').to_timestamp(how='end')
    t_in = IDX[tr['t_in'].to_numpy()] if len(tr) else pd.DatetimeIndex([])
    w = (t_in >= pa) & (t_in <= pb)
    x = tr[w] if len(tr) else tr
    pnl = x['proceeds'] - x['cost'] if len(x) else pd.Series(dtype=float)
    nav = MX.window(res['nav'], a, b)
    yrs = (len(nav) - 1) / MX.ANN
    avgnav = float(nav.mean())
    cw = res['costd'].loc[nav.index[1:]].sum(); bw = res['buyd'].loc[nav.index[1:]].sum()
    gain = float(nav.iloc[-1] - nav.iloc[0])
    pos = pnl[pnl > 0].sort_values(ascending=False)
    m1 = MX.monthly_returns(res['nav']); m0 = MX.monthly_returns(e50nav)
    mm = pd.concat([m1, m0], axis=1).dropna().loc[pa:pb]
    st = res.get('state')
    sw = None
    if st is not None:
        s = st.loc[nav.index[1:]].dropna()
        sw = dict(on_frac=float((s == 1).mean()), switches=int((s.diff().abs() > 0).sum()))
    return dict(n_trades=int(len(x)), win_rate=float((pnl > 0).mean()) if len(x) else None,
                avg_hold_days=float((x['t_out'] - x['t_in']).mean()) if len(x) else None,
                turnover_per_year=float(bw / avgnav / yrs), cost_pct_nav_per_year=float(cw / avgnav / yrs * 100),
                cost_share_of_gross=float(cw / (gain + cw)) if (gain + cw) > 0 else None,
                top10_share_of_pnl=float(pos.head(10).sum() / pnl.sum()) if len(x) and pnl.sum() > 0 else None,
                avg_stock_frac=float(res['frac'].loc[nav.index[1:]].mean()),
                avg_e50_frac=float(res['frac_e'].loc[nav.index[1:]].mean()) if 'frac_e' in res else None,
                month_pos=float((mm.iloc[:, 0] > 0).mean()), month_beat_e50=float((mm.iloc[:, 0] > mm.iloc[:, 1]).mean()), n_months=int(len(mm)),
                gap_state=sw)


def gap_nav_on_market(D, money=None, cost='strict'):
    """NEW-06 原引擎純 GAPUP；淨值向前帶到市場日曆（0050 分割停牌 5 天淨值不動）。"""
    G = dict(D['GAPD'])
    if money is not None:
        G['MONEY'] = money
    nav, w, lg, cs = GL.simulate(G, 'gapup', 0.0, cost)
    IDX = D['IDX']
    t0 = int(np.searchsorted(IDX.values, np.datetime64(MX.T0)))
    s = nav.reindex(IDX[t0:].union(nav.index)).ffill().reindex(IDX[t0:])
    return s, w, lg, cs


def main():
    real = '--real' in sys.argv
    t_start = time.time()
    if real:
        out = HERE
        exp = dict(l.split()[::-1] for l in open(HERE / 'CODE.sha256').read().strip().splitlines() if l.strip() and not l.startswith('#'))
        for f in ('mix03lib.py', 'run.py', 'mix02_mixlib_copy.py', 'new06_mlib_copy.py'):
            assert sha(HERE / f) == exp[f], f'CODE.sha256 不符：{f}'
        assert sha(HERE / 'PREREG.txt') == open(HERE / 'PREREG.sha256').read().split()[0], 'PREREG.sha256 不符'
        assert not (HERE / 'results.json').exists(), 'results.json 已存在，拒跑'
        N_LED = json.load(open(HERE / 'PREREG_N.json'))['ledger_cum_at_prereg']
        NPERT = 200
        log('核對 PREREG／CODE sha256 通過；載入真實資料')
        D = L.load_real()
    else:
        out = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / 'dry'
        out.mkdir(parents=True, exist_ok=True)
        N_LED = 4733
        NPERT = int(sys.argv[3]) if len(sys.argv) > 3 else 200
        log('合成資料乾跑（不讀任何真實價格／財報／營收／貨幣／利率）')
        D = L.make_synth()
    IDX = D['IDX']
    P = MX.prepare(D)
    SC = L.sel_scores(P)
    sig = L.gap_signal(D)
    N_NEW = 6
    N_TOT = N_LED + N_NEW
    log(f"訊號日 {len(P['S'])}；GAPUP 執行日 {len(sig)}（在場 {sum(sig.values())}）；DSR 試驗數 N＝{N_LED}＋{N_NEW}＝{N_TOT}；定存最後月 {D['rate_last']}")
    e50 = pd.Series(D['E50C'], index=IDX)
    t0 = int(np.searchsorted(IDX.values, np.datetime64(MX.T0)))
    e50nav = e50.iloc[t0:] / e50.iloc[t0] * L.CAPITAL
    # ---- 1) 全部格（嚴成本）
    res, navs = {}, {}
    for nm, cell in L.CELLS.items():
        tt = time.time()
        res[nm] = L.simulate(D, P, SC, cell, sig)
        navs[nm] = res[nm]['nav']
        log(f'  {nm} 完成（{time.time() - tt:.1f} 秒）')
    gnav, gw, glog, gcost = gap_nav_on_market(D)
    navs['C_GAP'] = gnav
    res['D_GAP_ENG'] = L.simulate(D, P, SC, L.DESC_ENGINE_GAP, sig)
    navs['D_GAP_ENG'] = res['D_GAP_ENG']['nav']
    navs['E50'] = e50nav
    table = {n: {w: L.stats(v, *ab) for w, ab in WINS} for n, v in navs.items()}
    # ---- 2) 選格
    sh_tr = {n: table[n]['train']['sharpe'] for n in L.HYBRID}
    top3 = sorted(L.HYBRID, key=lambda n: (-np.nan_to_num(sh_tr[n], nan=-9), n))[:3]
    sh_tu = {n: table[n]['tune']['sharpe'] for n in top3}
    pick = sorted(top3, key=lambda n: (-np.nan_to_num(sh_tu[n], nan=-9), n))[0]
    log(f'訓練 Sharpe：{ {n: round(v, 3) for n, v in sh_tr.items()} }；前 3：{top3}；調校 Sharpe：{ {n: round(v, 3) for n, v in sh_tu.items()} }；凍結＝{pick}')
    # ---- 3) 判定 K1～K4
    s1 = L.stats(navs[pick], *L.OOS, n_trials=N_TOT); sb = L.stats(e50nav, *L.OOS)
    r2 = L.simulate(D, P, SC, L.CELLS[pick], sig, cost_k=2.0)
    s2 = L.stats(r2['nav'], *L.OOS)
    k1 = L.kchk(s1, sb); k2 = L.kchk(s2, sb)
    K4 = all(k2.values())
    log(f"凍結 {pick} 最終樣本外（嚴）年化 {s1['cagr']:.4f} MDD {s1['mdd']:.4f} Sharpe {s1['sharpe']:.3f} DSR {s1['dsr']:.3f}｜×2 年化 {s2['cagr']:.4f} "
        f"MDD {s2['mdd']:.4f} Sharpe {s2['sharpe']:.3f}｜0050 年化 {sb['cagr']:.4f} MDD {sb['mdd']:.4f} Sharpe {sb['sharpe']:.3f}")
    log(f'K1 {k1["K1"]} K2 {k1["K2"]} K3 {k1["K3"]} K4 {K4}（×2：{k2}）')
    # 對照格成本×2（描述）
    x2 = {pick: {w: L.stats(r2['nav'], *ab) for w, ab in WINS}}
    for n in ('C_SEL', 'C_5050'):
        x2[n] = {w: L.stats(L.simulate(D, P, SC, L.CELLS[n], sig, cost_k=2.0)['nav'], *ab) for w, ab in WINS}
    x2['C_GAP'] = {w: L.stats(gap_nav_on_market(D, cost='x2')[0], *ab) for w, ab in WINS}
    # ---- 4) 擾動測試（K5）
    pert_rows = []
    cache = {}
    for sigma in (0.1, 0.2):
        for i in range(NPERT):
            rng = np.random.default_rng([20261206, int(round(sigma * 1000)), i])
            mn = L.noisy_money(D['MONEY'], sigma, rng)
            sg = L.gap_signal(D, mn)
            key = tuple(sorted(sg.items()))
            nflip = int(sum(sg[x] != sig[x] for x in sig))
            row = dict(sigma=sigma, draw=i, n_flip_all=nflip,
                       n_flip_oos=int(sum((sg[x] != sig[x]) and IDX[x] >= pd.Timestamp('2019-04-01') for x in sig)))
            for n in L.HYBRID:
                if (n, key) not in cache:
                    cache[(n, key)] = L.stats(L.simulate(D, P, SC, L.CELLS[n], sg)['nav'], *L.OOS)
                s = cache[(n, key)]
                kk = L.kchk(s, sb)
                row.update({f'{n}_cagr': s['cagr'], f'{n}_mdd': s['mdd'], f'{n}_sharpe': s['sharpe'], f'{n}_K123': all(kk.values()),
                            f'{n}_K1': kk['K1'], f'{n}_K2': kk['K2'], f'{n}_K3': kk['K3']})
            if ('C_GAP', key) not in cache:
                G = dict(D['GAPD']); G['MONEY'] = mn
                gn = gap_nav_on_market(D, money=mn)[0]
                cache[('C_GAP', key)] = L.stats(gn, *L.OOS)
            s = cache[('C_GAP', key)]; kk = L.kchk(s, sb)
            row.update({'C_GAP_cagr': s['cagr'], 'C_GAP_mdd': s['mdd'], 'C_GAP_sharpe': s['sharpe'], 'C_GAP_K123': all(kk.values()),
                        'C_GAP_K1': kk['K1'], 'C_GAP_K2': kk['K2'], 'C_GAP_K3': kk['K3']})
            pert_rows.append(row)
        log(f'  擾動 σ={sigma}：{NPERT} 次完成（快取 {len(cache)} 組）')
    pert = pd.DataFrame(pert_rows)
    psum = {}
    for sigma in (0.1, 0.2):
        x = pert[pert['sigma'] == sigma]
        psum[str(sigma)] = {n: dict(frac_K123=float(x[f'{n}_K123'].mean()), frac_K1=float(x[f'{n}_K1'].mean()), frac_K2=float(x[f'{n}_K2'].mean()),
                                    frac_K3=float(x[f'{n}_K3'].mean()), med_sharpe=float(x[f'{n}_sharpe'].median()), p10_sharpe=float(x[f'{n}_sharpe'].quantile(0.1)),
                                    med_cagr=float(x[f'{n}_cagr'].median()), p10_cagr=float(x[f'{n}_cagr'].quantile(0.1)),
                                    med_mdd=float(x[f'{n}_mdd'].median()), p10_mdd=float(x[f'{n}_mdd'].quantile(0.1)))
                            for n in L.HYBRID + ['C_GAP']}
        psum[str(sigma)]['_flips'] = dict(med_all=float(x['n_flip_all'].median()), med_oos=float(x['n_flip_oos'].median()))
    K5 = psum['0.2'][pick]['frac_K123'] >= 0.80
    log(f"擾動：σ0.1 {pick} K1–K3 成立 {psum['0.1'][pick]['frac_K123']:.3f}；σ0.2 {psum['0.2'][pick]['frac_K123']:.3f}（門檻 0.80）→ K5 {K5}；"
        f"純 GAPUP σ0.1 {psum['0.1']['C_GAP']['frac_K123']:.3f}、σ0.2 {psum['0.2']['C_GAP']['frac_K123']:.3f}")
    K = dict(K1=k1['K1'], K2=k1['K2'], K3=k1['K3'], K4=K4, K5=K5)
    verdict = '通過' if all(K.values()) else '不通過'
    log(f'判定：{K} → {verdict}')
    # ---- 5) walk-forward（5 個可選格）
    wf_rows, wf_r, prev = [], [], None
    for Y in L.WF_YEARS:
        endm = f'{Y - 1}-12'
        a = {n: L.stats(navs[n], '2008-01', endm)['sharpe'] for n in L.HYBRID}
        t3 = sorted(L.HYBRID, key=lambda n: (-np.nan_to_num(a[n], nan=-9), n))[:3]
        b = {n: L.stats(navs[n], f'{Y - 2}-01', endm)['sharpe'] for n in t3}
        pk = sorted(t3, key=lambda n: (-np.nan_to_num(b[n], nan=-9), n))[0]
        nv = navs[pk]; x = nv.loc[str(Y)]
        r = (x / nv.shift(1).loc[x.index] - 1).to_numpy()
        if pk != prev:
            r = r.copy(); r[0] = (1 + r[0]) * (1 - L.SWITCH_COST) - 1
        wf_r.append(pd.Series(r, index=x.index))
        e = e50nav.loc[str(Y)]; re = (e / e50nav.shift(1).loc[e.index] - 1).to_numpy()
        wf_rows.append(dict(year=Y, pick=pk, switched=pk != prev, ret=float(np.prod(1 + r) - 1), sharpe=MX.sharpe_r(r),
                            e50_ret=float(np.prod(1 + re) - 1), e50_sharpe=MX.sharpe_r(re)))
        prev = pk
        log(f"  WF {Y}：選 {pk} 年報酬 {wf_rows[-1]['ret']:.4f}，0050 {wf_rows[-1]['e50_ret']:.4f}")
    wfr = pd.concat(wf_r)
    wf_nav = pd.concat([pd.Series([1.0], index=[e50nav.index[e50nav.index < wfr.index[0]][-1]]), pd.Series(np.cumprod(1 + wfr.to_numpy()), index=wfr.index)])
    wf = dict(stitched=L.stats(wf_nav, '2012-01', '2026-10'), e50=L.stats(e50nav, '2012-01', '2026-10'),
              frozen_same=L.stats(navs[pick], '2012-01', '2026-10'), sel_same=L.stats(navs['C_SEL'], '2012-01', '2026-10'),
              gap_same=L.stats(navs['C_GAP'], '2012-01', '2026-10'), years=wf_rows)
    log(f"WF 串接 2012～2026 Sharpe {wf['stitched']['sharpe']:.3f} 年化 {wf['stitched']['cagr']:.4f} MDD {wf['stitched']['mdd']:.4f}（0050 {wf['e50']['sharpe']:.3f}／{wf['e50']['cagr']:.4f}）")
    # ---- 6) D4（凍結格與純選股）
    d4 = {}
    for n in dict.fromkeys([pick, 'C_SEL']):
        trs = res[n]['trades'].copy()
        trs['pnl'] = trs['proceeds'] - trs['cost']
        ov = trs[IDX[trs['t_out'].to_numpy()] >= pd.Timestamp('2019-04-01')].sort_values('pnl', ascending=False)
        d4[n] = {}
        for k in (5, 10):
            ban = {}
            for _, x in ov.head(k).iterrows():
                ban.setdefault(int(x['j']), []).append((int(x['t_in']), int(x['t_out'])))
            rb = L.simulate(D, P, SC, L.CELLS[n], sig, ban=ban)
            d4[n][f'ban_top{k}'] = dict(oos=L.stats(rb['nav'], *L.OOS), codes=[str(D['COLS'][int(j)]) for j in ov.head(k)['j']])
            log(f"  D4 {n} 禁前 {k}：樣本外年化 {d4[n][f'ban_top{k}']['oos']['cagr']:.4f} Sharpe {d4[n][f'ban_top{k}']['oos']['sharpe']:.3f}")
    # ---- 7) 三環境（MIX-02 定義；第 t 日用 t−1 日收盤環境）
    lab = pd.Series(np.r_[1, P['reg_daily'][:-1]], index=IDX)
    def rtab(nav, a, b):
        x = MX.window(nav, a, b); r = x.pct_change().dropna()
        rb_ = e50nav.reindex(x.index).pct_change().dropna().reindex(r.index)
        return MX.regime_table(r.to_numpy(), rb_.to_numpy(), lab.reindex(r.index).to_numpy())
    show = list(dict.fromkeys([pick] + L.HYBRID + ['C_SEL', 'C_GAP', 'C_5050']))
    reg = {n: {w: rtab(navs[n], *ab) for w, ab in WINS if w != 'tune'} for n in show}
    # ---- 8) 交易、成本、勝率、逐年、空頭段、容量
    tstats = {n: {w: trade_report(res[n], D, e50nav, *ab) for w, ab in WINS if w != 'tune'} for n in L.CELLS}
    x2_trade = {pick: trade_report(r2, D, e50nav, *L.OOS)}
    def yearly(nv):
        y = nv.resample('YE').last(); y = pd.concat([pd.Series([nv.iloc[0]], index=[nv.index[0]]), y])
        return {str(d.year): float(v) for d, v in y.pct_change().dropna().items()}
    yr = {n: yearly(navs[n]) for n in show + ['E50']}
    bears = {n: GL.bears(navs[n]) for n in show + ['E50']}
    cap = {}
    for n in dict.fromkeys([pick, 'C_SEL']):
        rc = L.simulate(D, P, SC, L.CELLS[n], sig, capital=1e8)
        cap[n] = dict(oos=L.stats(rc['nav'], *L.OOS), full=L.stats(rc['nav'], *L.FULL),
                      avg_stock_frac_oos=float(rc['frac'].loc[MX.window(rc['nav'], *L.OOS).index[1:]].mean()))
        log(f"  容量 1 億 {n}：樣本外年化 {cap[n]['oos']['cagr']:.4f} Sharpe {cap[n]['oos']['sharpe']:.3f} 股票比例 {cap[n]['avg_stock_frac_oos']:.3f}")
    # ---- 9) 相關、重現核對、紙上追蹤訊號
    rr = pd.DataFrame({n: navs[n].pct_change() for n in ('C_SEL', 'C_GAP', 'E50', pick)})
    corr = {w: rr.loc[pd.Period(ab[0], 'M').to_timestamp():pd.Period(ab[1], 'M').to_timestamp(how='end')].dropna().corr().round(4).to_dict() for w, ab in WINS}
    repro = {}
    if real:
        m2 = pd.read_csv(AG / 'mix02/nav_main.csv.gz', usecols=['date', 'P_TMVG_L200_M52_N10Q'], parse_dates=['date']).set_index('date').iloc[:, 0]
        a = navs['C_SEL'].round(2); b_ = m2.reindex(a.index)
        repro['C_SEL_vs_mix02'] = dict(max_abs=float((a - b_).abs().max()), n_nan=int(b_.isna().sum()))
        n6 = pd.read_csv(AG / 'new06/nav_main.csv.gz', usecols=['date', 'GAPUP'], parse_dates=['date']).set_index('date').iloc[:, 0]
        g0 = GL.simulate(D['GAPD'], 'gapup', 0.0, 'strict')[0]
        repro['C_GAP_vs_new06'] = dict(max_abs=float((g0 - n6.reindex(g0.index)).abs().max()), n=int(len(g0)))
        log(f'重現核對：{repro}')
    t_ex = sorted(sig)
    track = [dict(exec_date=str(IDX[x].date()), data_month=str(pd.Period(IDX[x], 'M') - 2), state=int(sig[x])) for x in t_ex[-6:]]
    mon_last = str(D['MONEY'].dropna(subset=['m1b_yoy', 'm2_yoy']).index.max())
    nxt = {}
    for m in (pd.Period('2026-11', 'M'), pd.Period('2026-12', 'M')):
        s = GL.money_signal(D['MONEY'], 'gapup', m)
        nxt[str(m)] = None if s is None else int(s)
    log(f'紙上追蹤：最近 6 個執行日訊號 {track}；貨幣資料最後月 {mon_last}；2026-11／2026-12 執行月訊號（依本機資料）{nxt}')
    # ---- 10) 寫檔
    R = dict(meta=dict(real=real, cells=list(L.CELLS) + ['C_GAP'], hybrid=L.HYBRID, N_ledger_at_prereg=N_LED, N_new=N_NEW, N_total=N_TOT,
                       n_pert=NPERT, gap_exec_days=len(sig), gap_on=int(sum(sig.values())), rate_last=D['rate_last'], money_last=mon_last,
                       regime_days={w: {MX.REG_NAMES[c]: int((lab.loc[MX.window(e50nav, *ab).index[1:]] == c).sum()) for c in range(3)} for w, ab in WINS}),
             selection=dict(train_sharpe=sh_tr, top3=top3, tune_sharpe=sh_tu, frozen=pick, frozen_cell=L.CELLS[pick]),
             verdict=dict(K=K, result=verdict, oos_strict=s1, oos_x2=s2, oos_e50=sb, k_strict=k1, k_x2=k2, perturb=psum),
             table=table, x2=x2, x2_trade=x2_trade, trade_stats=tstats, regime=reg, d4=d4, wf=wf, yearly=yr, bears=bears, capacity=cap,
             corr=corr, repro=repro, paper_track=dict(recent=track, next=nxt),
             engine_gap_vs_new06={w: dict(engine=table['D_GAP_ENG'][w], new06=table['C_GAP'][w]) for w, _ in WINS})
    R['meta']['runtime_sec'] = round(time.time() - t_start, 1)
    R['meta']['peak_rss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    json.dump(R, open(out / 'results.json', 'w'), ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o))
    nd = pd.DataFrame(navs); nd[f'{pick}__x2'] = r2['nav']; nd['WF_stitched'] = wf_nav.reindex(nd.index) * L.CAPITAL
    for n in L.CELLS:
        nd[f'{n}__stockfrac'] = res[n]['frac']; nd[f'{n}__e50frac'] = res[n]['frac_e']
    nd['GAP_state'] = res[pick]['state']
    nd.index.name = 'date'
    nd.round(4).to_csv(out / 'nav_main.csv.gz', compression='gzip')
    t = res[pick]['trades'].copy()
    t['code'] = D['COLS'][t['j'].to_numpy()] if len(t) else []
    t['ent_date'] = IDX[t['t_in'].to_numpy()].date if len(t) else []
    t['exit_date'] = IDX[t['t_out'].to_numpy()].date if len(t) else []
    t[['code', 'ent_date', 'exit_date', 'cost', 'proceeds', 'closed']].round(2).to_csv(out / 'trades_main.csv.gz', index=False, compression='gzip')
    pert.to_csv(out / 'perturb.csv.gz', index=False, compression='gzip')
    log(f"完成，{R['meta']['runtime_sec']} 秒，峰值記憶體 {R['meta']['peak_rss_mb']} MB → {out}")


if __name__ == '__main__':
    main()
