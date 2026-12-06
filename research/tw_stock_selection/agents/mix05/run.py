#!/usr/bin/env python3
"""MIX-05 歷史診斷（只描述，不是判定依據；PREREG 第〇、五節）。
python3 -I -B run.py --synthetic [輸出資料夾]   或   python3 -I -B -W ignore run.py --real
--real：先核對 PREREG.sha256、CODE.sha256；results_hist.json 已存在就拒跑。"""
import sys, json, time, hashlib, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mix05lib as M  # noqa: E402
L = M.L
MX = M.MX
AG = HERE.parent
RN = MX.REG_NAMES
CODE_FILES = ('mix04lib_copy.py', 'mix02_mixlib_copy.py', 'mix05lib.py', 'run.py', 'dryrun_checks.py', 'monthly_check.py', 'forward_eval.py')


def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def pmask(index, a, b):
    return (index >= pd.Period(a, 'M').to_timestamp()) & (index <= pd.Period(b, 'M').to_timestamp(how='end'))


def trade_report(res, D, e50nav, a, b):
    """MIX-04 run.py trade_report 原樣（期間內交易、成本、切換、部位比例）。"""
    tr = res['trades']; IDX = D['IDX']
    pa, pb = pd.Period(a, 'M').to_timestamp(), pd.Period(b, 'M').to_timestamp(how='end')
    t_in = IDX[tr['t_in'].to_numpy()] if len(tr) else pd.DatetimeIndex([])
    w = (t_in >= pa) & (t_in <= pb)
    x = tr[w] if len(tr) else tr
    pnl = x['proceeds'] - x['cost'] if len(x) else pd.Series(dtype=float)
    nav = MX.window(res['nav'], a, b)
    ix = nav.index[1:]
    yrs = len(ix) / MX.ANN
    avgnav = float(nav.mean())
    cw = res['costd'].loc[ix].sum(); bw = res['buyd'].loc[ix].sum()
    dt = res['daytype'].loc[ix]
    c_sw = res['costd'].loc[ix][dt == 1].sum(); c_q = res['costd'].loc[ix][dt == 2].sum()
    gain = float(nav.iloc[-1] - nav.iloc[0])
    pos = pnl[pnl > 0].sort_values(ascending=False)
    m1 = MX.monthly_returns(res['nav']); m0 = MX.monthly_returns(e50nav)
    mm = pd.concat([m1, m0], axis=1).dropna().loc[pa:pb]
    sw = res['swlog']
    nsw = int(((IDX[sw['t'].to_numpy()] >= pa) & (IDX[sw['t'].to_numpy()] <= pb)).sum()) if len(sw) else 0
    return dict(n_trades=int(len(x)), win_rate=float((pnl > 0).mean()) if len(x) else None,
                avg_hold_days=float((x['t_out'] - x['t_in']).mean()) if len(x) else None,
                turnover_per_year=float(bw / avgnav / yrs), cost_pp_per_year=float(cw / avgnav / yrs * 100),
                switch_day_cost_pp_per_year=float(c_sw / avgnav / yrs * 100), quarter_day_cost_pp_per_year=float(c_q / avgnav / yrs * 100),
                cost_share_of_gross=float(cw / (gain + cw)) if (gain + cw) > 0 else None,
                top10_share_of_pnl=float(pos.head(10).sum() / pnl.sum()) if len(x) and pnl.sum() > 0 else None,
                n_switch=nsw, switch_per_year=float(nsw / yrs),
                avg_stock_frac=float(res['frac'].loc[ix].mean()), avg_e50_frac=float(res['frac_e'].loc[ix].mean()),
                avg_subcash_frac=float(res['frac_sc'].loc[ix].mean()), avg_freecash_frac=float(res['frac_fc'].loc[ix].mean()),
                month_pos=float((mm.iloc[:, 0] > 0).mean()), month_beat_e50=float((mm.iloc[:, 0] > mm.iloc[:, 1]).mean()), n_months=int(len(mm)))


def f3(s):
    return f"{s['cagr']*100:.2f}%／{s['mdd']*100:.1f}%／{s['sharpe']:.3f}"


def main():
    real = '--real' in sys.argv
    t_start = time.time()
    if real:
        out = HERE
        exp = dict(l.split()[::-1] for l in open(HERE / 'CODE.sha256').read().strip().splitlines() if l.strip() and not l.startswith('#'))
        for f in CODE_FILES:
            assert sha(HERE / f) == exp[f], f'CODE.sha256 不符：{f}'
        assert sha(HERE / 'PREREG.txt') == open(HERE / 'PREREG.sha256').read().split()[0], 'PREREG.sha256 不符'
        assert sha(HERE / 'mix04lib_copy.py') == sha(AG / 'mix04/mix04lib.py'), 'mix04lib_copy 與原檔不同'
        assert sha(HERE / 'mix02_mixlib_copy.py') == sha(AG / 'mix04/mix02_mixlib_copy.py'), 'mix02_mixlib_copy 與原檔不同'
        assert not (HERE / 'results_hist.json').exists(), 'results_hist.json 已存在，拒跑'
        N_LED = json.load(open(HERE / 'PREREG_N.json'))['ledger_cum_at_prereg']
        log(f'核對 PREREG／CODE sha256 通過（起算 {N_LED}）；載入真實資料')
        D = L.load_real()
    else:
        out = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / 'dry'
        out.mkdir(parents=True, exist_ok=True)
        N_LED = 4745
        log('合成資料乾跑（不讀任何真實價格／財報／營收／利率）→', out)
        D = L.make_synth()
    IDX = D['IDX']
    P = MX.prepare(D)
    SC = L.sel_scores(P)
    g = L.regime_daily(D['E50C'])
    assert np.array_equal(g, P['reg_daily']), '環境定義與 MIX-02 prepare 不一致'
    t0 = int(np.searchsorted(IDX.values, np.datetime64(MX.T0)))
    N_ALL = {'N_main': N_LED + 2, 'N_with_mon48_12': N_LED + 12 + 2}
    me = M.complete_month_end_pos(IDX, 0)
    h = M.held_regime(g, me)
    dec = {'me': me}
    for k in M.SHIFTS:
        dec[f'sh{k:+d}'] = M.shifted_pos(IDX, k, 0)
    dec['mid'] = M.midmonth_pos(IDX, 0)
    H = {k: M.held_regime(g, v) for k, v in dec.items()}
    # 無前視：h 只在判斷日改變
    chg = np.where(np.diff(h) != 0)[0] + 1
    assert set(chg) <= set(me.tolist()), '月底環境在非判斷日改變'
    log(f"月底判斷日 {len(me)} 個；月底環境改變（收盤）全期 {len(chg)} 次；日判環境改變 {int((np.diff(g[t0:]) != 0).sum())} 次；試驗數 N {N_ALL}")
    e50 = pd.Series(D['E50C'], index=IDX)
    e50nav = e50.iloc[t0:] / e50.iloc[t0] * L.CAPITAL
    # ---- D1 主要模擬（嚴成本）
    runs = {}
    spec = [('M3', M.CELLS['M3'], 'me', 1.0), ('M4', M.CELLS['M4'], 'me', 1.0), ('C_SEL', M.C_SEL, 'me', 1.0),
            ('B3_daily', L.CELLS['B3'], 'daily', 1.0), ('B4_daily', L.CELLS['B4'], 'daily', 1.0),
            ('M3__x2', M.CELLS['M3'], 'me', 2.0), ('M4__x2', M.CELLS['M4'], 'me', 2.0), ('C_SEL__x2', M.C_SEL, 'me', 2.0)]
    for cell in ('M3', 'M4'):
        for k in M.SHIFTS:
            spec.append((f'{cell}__sh{k:+d}', M.CELLS[cell], f'sh{k:+d}', 1.0))
        spec.append((f'{cell}__mid', M.CELLS[cell], 'mid', 1.0))
    for nm, W, dk, ck in spec:
        tt = time.time()
        rg = g if dk == 'daily' else H[dk]
        runs[nm] = L.simulate(D, P, SC, W, rg, cost_k=ck)
        log(f'  {nm} 完成（{time.time() - tt:.1f} 秒）')
    navs = {n: r['nav'] for n, r in runs.items()}
    navs['E50'] = e50nav
    allw = list(M.WINS) + list(M.SUBS)
    table = {n: {w: L.stats(v, *ab) for w, ab in allw} for n, v in navs.items()}
    sb = table['E50']['oos']
    # C_SEL 與環境序列無關（三環境同權重）
    # ---- 主要數字（描述；非盲，不得作為通過依據）
    log('== D1 歷史重現（描述；非盲、不得作為通過依據）')
    for n in ('M3', 'M4', 'C_SEL', 'B3_daily', 'B4_daily', 'E50'):
        log(f"  {n}：訓練 {f3(table[n]['train'])}｜調校 {f3(table[n]['tune'])}｜樣本外 {f3(table[n]['oos'])}｜全期 {f3(table[n]['full'])}")
    kk = {}
    for n in ('M3', 'M4'):
        k1 = L.kchk(table[n]['oos'], sb); k2 = L.kchk(table[f'{n}__x2']['oos'], sb)
        kk[n] = dict(strict=k1, x2=k2, K4=all(k2.values()), all=all(k1.values()) and all(k2.values()),
                     dsr={k: L.stats(navs[n], *L.OOS, n_trials=v)['dsr'] for k, v in N_ALL.items()})
        log(f"  {n} 樣本外 按數字 K1 {k1['K1']} K2 {k1['K2']} K3 {k1['K3']}｜×2 {f3(table[n+'__x2']['oos'])} → K4 {kk[n]['K4']}｜DSR {kk[n]['dsr']}"
            f"（以上為非盲歷史描述，不是判定）")
    log(f"  C_SEL ×2 樣本外 {f3(table['C_SEL__x2']['oos'])}")
    repro = {}
    if real:
        ph = pd.read_csv(AG / 'data_monitor/mon48/posthoc_q4_frequency.csv')
        for n, v in (('M3', 'B3'), ('M4', 'B4')):
            r_ = ph[(ph['var'] == v) & (ph['freq'] == '月底')].iloc[0]
            repro[f'{n}_vs_mon48'] = {w: dict(cagr_diff_pp=(table[n][w]['cagr'] - r_[f'{w}_cagr']) * 100, mdd_diff_pp=(table[n][w]['mdd'] - r_[f'{w}_mdd']) * 100,
                                              sharpe_diff=table[n][w]['sharpe'] - r_[f'{w}_sharpe']) for w in ('train', 'tune', 'oos', 'full')}
        nm4 = pd.read_csv(AG / 'mix04/nav_main.csv.gz', usecols=['date', 'B3', 'B4', 'C_SEL'], parse_dates=['date']).set_index('date')
        for n, c in (('B3_daily', 'B3'), ('B4_daily', 'B4'), ('C_SEL', 'C_SEL')):
            a = navs[n].round(4); b_ = nm4[c].reindex(a.index)
            repro[f'{n}_vs_mix04'] = dict(max_abs=float((a - b_).abs().max()), n_nan=int(b_.isna().sum()))
        log(f'  重現核對：{json.dumps(repro, ensure_ascii=False, default=float)}')
    # ---- D2 成本×2（表在 table）；D3 前後移；D4 月中
    log('== D2～D4 成本×2、判斷日前後移、月中判斷（樣本外；描述）')
    drows = []
    for cell in ('M3', 'M4'):
        for tag in ['sh-3', 'sh-2', 'sh-1', 'me', 'sh+1', 'sh+2', 'sh+3', 'mid', 'x2']:
            n = cell if tag == 'me' else (f'{cell}__x2' if tag == 'x2' else f'{cell}__{tag}')
            s = table[n]['oos']; kq = L.kchk(s, sb)
            row = dict(cell=cell, variant=tag, **{f'{w}_{m}': table[n][w][m] for w, _ in M.WINS for m in ('cagr', 'mdd', 'sharpe')},
                       oos_K1=kq['K1'], oos_K2=kq['K2'], oos_K3=kq['K3'], oos_K123=all(kq.values()),
                       d_oos_cagr_pp=(s['cagr'] - table[cell]['oos']['cagr']) * 100, d_oos_sharpe=s['sharpe'] - table[cell]['oos']['sharpe'])
            drows.append(row)
            log(f"  {cell} {tag:>5}：訓練 {f3(table[n]['train'])}｜樣本外 {f3(s)} K1–K3 {kq['K1']}/{kq['K2']}/{kq['K3']}")
    dshift = pd.DataFrame(drows)
    for cell in ('M3', 'M4'):
        x = dshift[(dshift.cell == cell) & dshift.variant.str.startswith('sh')]
        log(f"  {cell} 前後移 6 版本：樣本外 K1–K3 同時成立 {int(x.oos_K123.sum())}/6；Sharpe 範圍 {x.oos_sharpe.min():.3f}～{x.oos_sharpe.max():.3f}；"
            f"年化 {x.oos_cagr.min()*100:.2f}%～{x.oos_cagr.max()*100:.2f}%；MDD {x.oos_mdd.min()*100:.1f}%～{x.oos_mdd.max()*100:.1f}%")
    # ---- D5 子期間
    log('== D5 子期間（描述）')
    srows = []
    for w, ab in M.SUBS:
        sbw = table['E50'][w]
        for n in ('M3', 'M4', 'C_SEL', 'B3_daily', 'B4_daily', 'E50'):
            s = table[n][w]; kq = L.kchk(s, sbw)
            srows.append(dict(sub=w, a=ab[0], b=ab[1], name=n, cagr=s['cagr'], mdd=s['mdd'], sharpe=s['sharpe'], vol=s['vol'],
                              K1=kq['K1'], K2=kq['K2'], K3=kq['K3'], K123=all(kq.values())))
        log(f"  {ab[0]}～{ab[1]}：" + '；'.join(f"{n} {f3(table[n][w])}" for n in ('M3', 'M4', 'C_SEL', 'E50')) +
            f"｜M3 K1–K3 {all(L.kchk(table['M3'][w], sbw).values())}、M4 {all(L.kchk(table['M4'][w], sbw).values())}")
    dsub = pd.DataFrame(srows)
    # ---- D6 切換與成本拆分、交易、逐年
    log('== D6 切換次數與成本拆分（pp＝占平均淨值每年百分點）')
    trows = []; tstats = {}
    for n in ('M3', 'M4', 'C_SEL', 'B3_daily', 'B4_daily', 'M3__x2', 'M4__x2'):
        tstats[n] = {}
        for w, ab in allw:
            tr = trade_report(runs[n], D, e50nav, *ab); tstats[n][w] = tr
            trows.append(dict(name=n, window=w, **tr))
        o = tstats[n]['oos']; t_ = tstats[n]['train']
        log(f"  {n}：切換/年 訓練 {t_['switch_per_year']:.1f} 樣本外 {o['switch_per_year']:.1f}；成本 pp/年 訓練 {t_['cost_pp_per_year']:.1f} 樣本外 {o['cost_pp_per_year']:.1f}"
            f"（切換日 {o['switch_day_cost_pp_per_year']:.1f}、季換股日 {o['quarter_day_cost_pp_per_year']:.1f}）；樣本外 年換手 {o['turnover_per_year']:.1f}、交易 {o['n_trades']} 筆、"
            f"勝率 {o['win_rate'] if o['win_rate'] is None else round(o['win_rate'], 3)}、前 10 筆占損益 {o['top10_share_of_pnl'] if o['top10_share_of_pnl'] is None else round(o['top10_share_of_pnl'], 3)}；"
            f"平均 股票 {o['avg_stock_frac']:.2f} 0050 {o['avg_e50_frac']:.2f} 子帳戶現金 {o['avg_subcash_frac']:.2f} 自由現金 {o['avg_freecash_frac']:.2f}")
    dcost = pd.DataFrame(trows)

    def yearly(nv):
        y = nv.resample('YE').last(); y = pd.concat([pd.Series([nv.iloc[0]], index=[nv.index[0]]), y])
        return {str(d.year): float(v) for d, v in y.pct_change().dropna().items() if d.year > nv.index[0].year}
    yr = {n: yearly(navs[n]) for n in ('M3', 'M4', 'C_SEL', 'B3_daily', 'B4_daily', 'E50')}
    dyr = pd.DataFrame(yr); dyr.index.name = 'year'
    log('  逐年（M3／M4／C_SEL／0050，%）：' + '、'.join(f"{y} {yr['M3'][y]*100:.1f}／{yr['M4'][y]*100:.1f}／{yr['C_SEL'][y]*100:.1f}／{yr['E50'][y]*100:.1f}" for y in yr['M3']))
    swm = {}
    for n in ('M3', 'M4'):
        s_ = runs[n]['swlog'].copy()
        s_['date'] = IDX[s_['t'].to_numpy()].date if len(s_) else []
        s_['cell'] = n
        swm[n] = s_
    dsw = pd.concat(list(swm.values()), ignore_index=True)
    # ---- D7 落後
    log('== D7 落後天數（只用 0050 含息收盤；低點／高點事後才知，只描述）')
    e = D['E50C']; lag = {}
    sw_all = []
    for thr in (0.20, 0.10):
        sw = M.lag_swing_decide(e, g, h, me, t0, thr)
        if len(sw):
            for c in ('trough', 'peak', 'd_detect', 'm_detect', 'd_exit', 'm_exit'):
                sw[c + '_date'] = [IDX[int(x)].date() if pd.notna(x) else None for x in sw[c]]
        sw_all.append(sw)
        cols = [f'{p}_{c}' for p in ('d', 'm') for c in ('entry_lag', 'missed', 'missed_share', 'exit_lag', 'giveback')]
        lag[f'swing{int(thr*100)}'] = L.summarize_lags(sw, ['rise'] + cols)
        lag[f'swing{int(thr*100)}']['undetected_d'] = int(sw['d_detect'].isna().sum()) if len(sw) else 0
        lag[f'swing{int(thr*100)}']['undetected_m'] = int(sw['m_detect'].isna().sum()) if len(sw) else 0
        z = lag[f'swing{int(thr*100)}']
        if len(sw):
            log(f"  {int(thr*100)}% 波段 {z['n']} 段：判定落後 日判 平均 {z['d_entry_lag']['mean']:.1f}／中位 {z['d_entry_lag']['median']:.1f}、錯過 {z['d_missed']['mean']*100:.1f}%；"
                f"月底判 平均 {z['m_entry_lag']['mean'] if z['m_entry_lag']['mean'] is None else round(z['m_entry_lag']['mean'], 1)}／中位 {z['m_entry_lag']['median']}、"
                f"錯過 {z['m_missed']['mean'] if z['m_missed']['mean'] is None else round(z['m_missed']['mean']*100, 1)}%；未判定 日 {z['undetected_d']} 月底 {z['undetected_m']}；"
                f"出場落後 日 {z['d_exit_lag']['mean'] if z['d_exit_lag']['mean'] is None else round(z['d_exit_lag']['mean'], 1)} 月底 {z['m_exit_lag']['mean'] if z['m_exit_lag']['mean'] is None else round(z['m_exit_lag']['mean'], 1)}、"
                f"回吐 日 {z['d_giveback']['mean'] if z['d_giveback']['mean'] is None else round(z['d_giveback']['mean']*100, 1)}% 月底 {z['m_giveback']['mean'] if z['m_giveback']['mean'] is None else round(z['m_giveback']['mean']*100, 1)}%")
        if thr == 0.20 and len(sw):
            for _, r in sw.iterrows():
                log(f"    {r.trough_date}→{r.peak_date}（漲 {r.rise*100:.1f}%）：日判 {r.d_detect_date}（{r.d_entry_lag}）月底判 {r.m_detect_date}（{r.m_entry_lag}）；"
                    f"離場 日 {r.d_exit_date}（{r.d_exit_lag}）月底 {r.m_exit_date}（{r.m_exit_lag}）")
    dlag = pd.concat(sw_all, ignore_index=True)
    stale = {}
    for w, ab in allw:
        pos = np.where(pmask(IDX, *ab))[0]
        stale[w] = M.staleness(g, h, int(pos[0]), int(pos[-1]))
    log(f"  遲滯：g≠h 交易日比例 全期 {stale['full']['frac_diff']:.3f}、樣本外 {stale['oos']['frac_diff']:.3f}；日判改變後月底跟上 平均 {stale['full']['lag_mean']} 日（中位 {stale['full']['lag_median']}），"
        f"需跟上的日判改變 {stale['full']['n_changes']} 次中 {stale['full']['n_never']} 次在月底前就反轉（月底規則從未反映）；另 {stale['full']['n_restored']} 次是日判翻回與月底序列一致")
    # ---- D8 前推/歷史一致性（0050 含息檔本身的列 vs 向前帶到市場日曆）
    d8 = {}
    if real:
        s = pd.read_csv(L.SL.E50_SPLICED, parse_dates=['date']).set_index('date')['adj'].sort_index()
        gr, _, _ = M.regime_on_rows(s.to_numpy())
        gr = pd.Series(gr, index=s.index)
        rows = []
        for t in me:
            if t < t0:
                continue
            dte = IDX[t]
            sub = gr[gr.index <= dte]
            rows.append(dict(month_end=str(dte.date()), engine=int(g[t]), file_rows=int(sub.iloc[-1]), file_last=str(sub.index[-1].date())))
        dd = pd.DataFrame(rows)
        dd['diff'] = dd['engine'] != dd['file_rows']
        d8 = dict(n_month_ends=int(len(dd)), n_diff=int(dd['diff'].sum()), diff_months=dd[dd['diff']]['month_end'].tolist(),
                  n_file_last_ne_month_end=int((dd['file_last'] != dd['month_end']).sum()))
        dd.to_csv(out / 'diag_d8_monthend_compare.csv', index=False)
        log(f"== D8 月底環境：引擎（向前帶）vs 0050 含息檔本身列：{d8['n_month_ends']} 個月底中不同 {d8['n_diff']} 個 {d8['diff_months']}；檔案最後列≠月底日 {d8['n_file_last_ne_month_end']} 個")
    # ---- D9 目前狀態
    last = len(IDX) - 1
    now = dict(panel_last=str(IDX[last].date()), g_panel_last=RN[int(g[last])], h_panel_last=RN[int(h[last])],
               last_month_end=str(IDX[me[-1]].date()), g_last_month_end=RN[int(g[me[-1]])])
    if real:
        s = pd.read_csv(L.SL.E50_SPLICED, parse_dates=['date']).set_index('date')['adj'].sort_index()
        gr, _, _ = M.regime_on_rows(s.to_numpy())
        now.update(e50_file_last=str(s.index[-1].date()), g_e50_file_last=RN[int(gr[-1])])
        oct_end = s[s.index <= '2026-10-31'].index[-1]
        now.update(e50_oct_month_end=str(oct_end.date()), g_e50_oct_month_end=RN[int(gr[s.index.get_loc(oct_end)])])
    log(f'== D9 目前狀態（不計入前推）：{now}')
    # ---- 寫檔
    R = dict(meta=dict(real=real, cells={n: {RN[c]: v for c, v in w.items()} for n, w in M.CELLS.items()}, N_ledger_at_prereg=N_LED, N=N_ALL,
                       n_month_ends=int(len(me)), n_h_changes=int(len(chg)), note='歷史期非盲：只描述，不得作為通過依據（PREREG 第〇節）'),
             table=table, k_numbers_nonblind=kk, repro=repro, trade_stats=tstats, yearly=yr, lag=lag, staleness=stale, d8=d8, now=now)
    R['meta']['runtime_sec'] = round(time.time() - t_start, 1)
    R['meta']['peak_rss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    json.dump(R, open(out / 'results_hist.json', 'w'), ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o))
    nd = pd.DataFrame({n: navs[n] for n in ('M3', 'M4', 'C_SEL', 'B3_daily', 'B4_daily', 'E50', 'M3__x2', 'M4__x2', 'C_SEL__x2')})
    for n in ('M3', 'M4'):
        nd[f'{n}__stockfrac'] = runs[n]['frac']; nd[f'{n}__e50frac'] = runs[n]['frac_e']
    nd['regime_daily_close'] = pd.Series(g, index=IDX).reindex(nd.index)
    nd['regime_monthend_held'] = pd.Series(h, index=IDX).reindex(nd.index)
    nd.index.name = 'date'
    nd.round(4).to_csv(out / 'nav_hist.csv.gz', compression='gzip')
    dshift.to_csv(out / 'diag_shift_mid_x2.csv', index=False)
    dsub.to_csv(out / 'diag_subperiods.csv', index=False)
    dcost.to_csv(out / 'diag_switch_cost.csv', index=False)
    dyr.to_csv(out / 'diag_yearly.csv')
    dlag.to_csv(out / 'diag_lag_swings.csv', index=False)
    dsw.to_csv(out / 'diag_switches.csv', index=False)
    log(f"完成，{R['meta']['runtime_sec']} 秒，峰值記憶體 {R['meta']['peak_rss_mb']} MB → {out}")


if __name__ == '__main__':
    main()
