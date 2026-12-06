#!/usr/bin/env python3
"""MIX-04 主程式。python3 -I -B run.py --synthetic [輸出資料夾]   或   python3 -I -B run.py --real
--real：先核對 PREREG.sha256、CODE.sha256；results.json 已存在就拒跑。規則全部見 PREREG.txt。"""
import sys, json, time, hashlib, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mix04lib as L  # noqa: E402
MX = L.MX
AG = HERE.parent
WINS = (('train', L.TRAIN), ('tune', L.TUNE), ('oos', L.OOS), ('full', L.FULL))
RN = MX.REG_NAMES


def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def wmask(index, a, b):
    return (index >= pd.Period(a, 'M').to_timestamp()) & (index <= pd.Period(b, 'M').to_timestamp(how='end'))


def trade_report(res, D, e50nav, a, b):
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
    reg = res['reg'].loc[ix]
    return dict(n_trades=int(len(x)), win_rate=float((pnl > 0).mean()) if len(x) else None,
                avg_hold_days=float((x['t_out'] - x['t_in']).mean()) if len(x) else None,
                turnover_per_year=float(bw / avgnav / yrs), cost_pct_nav_per_year=float(cw / avgnav / yrs * 100),
                switch_day_cost_pct_nav_per_year=float(c_sw / avgnav / yrs * 100), quarter_day_cost_pct_nav_per_year=float(c_q / avgnav / yrs * 100),
                cost_share_of_gross=float(cw / (gain + cw)) if (gain + cw) > 0 else None,
                top10_share_of_pnl=float(pos.head(10).sum() / pnl.sum()) if len(x) and pnl.sum() > 0 else None,
                n_switch=nsw, switch_per_year=float(nsw / yrs),
                avg_stock_frac=float(res['frac'].loc[ix].mean()), avg_e50_frac=float(res['frac_e'].loc[ix].mean()),
                avg_subcash_frac=float(res['frac_sc'].loc[ix].mean()), avg_freecash_frac=float(res['frac_fc'].loc[ix].mean()),
                stock_frac_in_bull=float(res['frac'].loc[ix][reg == 0].mean()) if (reg == 0).any() else None,
                month_pos=float((mm.iloc[:, 0] > 0).mean()), month_beat_e50=float((mm.iloc[:, 0] > mm.iloc[:, 1]).mean()), n_months=int(len(mm)))


def main():
    real = '--real' in sys.argv
    t_start = time.time()
    if real:
        out = HERE
        exp = dict(l.split()[::-1] for l in open(HERE / 'CODE.sha256').read().strip().splitlines() if l.strip() and not l.startswith('#'))
        for f in ('mix04lib.py', 'run.py', 'mix02_mixlib_copy.py'):
            assert sha(HERE / f) == exp[f], f'CODE.sha256 不符：{f}'
        assert sha(HERE / 'PREREG.txt') == open(HERE / 'PREREG.sha256').read().split()[0], 'PREREG.sha256 不符'
        assert not (HERE / 'results.json').exists(), 'results.json 已存在，拒跑'
        N_LED = json.load(open(HERE / 'PREREG_N.json'))['ledger_cum_at_prereg']
        log('核對 PREREG／CODE sha256 通過；載入真實資料')
        D = L.load_real()
    else:
        out = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / 'dry'
        out.mkdir(parents=True, exist_ok=True)
        N_LED = 4739
        log('合成資料乾跑（不讀任何真實價格／財報／營收／利率）')
        D = L.make_synth()
    IDX = D['IDX']
    P = MX.prepare(D)
    SC = L.sel_scores(P)
    reg = L.regime_daily(D['E50C'])
    assert np.array_equal(reg, P['reg_daily']), '環境定義與 MIX-02 prepare 不一致'
    N_NEW = len(L.SELECTABLE)
    N_TOT = N_LED + N_NEW
    t0 = int(np.searchsorted(IDX.values, np.datetime64(MX.T0)))
    lab = pd.Series(np.r_[1, reg[:-1]], index=IDX)            # 第 t 日用 t−1 收盤環境
    regdays = {w: {RN[c]: int((lab[wmask(IDX, *ab)] == c).sum()) for c in range(3)} for w, ab in WINS}
    nchg = {w: int((pd.Series(reg, index=IDX)[wmask(IDX, *ab)].diff().fillna(0) != 0).sum()) for w, ab in WINS}
    log(f"訊號日 {len(P['S'])}；環境日數 {regdays}；環境改變次數（收盤判定）{nchg}；DSR 試驗數 N＝{N_LED}＋{N_NEW}＝{N_TOT}；定存最後月 {D['rate_last']}")
    e50 = pd.Series(D['E50C'], index=IDX)
    e50nav = e50.iloc[t0:] / e50.iloc[t0] * L.CAPITAL
    # ---- 1) 全部格（嚴成本）
    res, navs = {}, {}
    for nm, W in list(L.CELLS.items()) + [('C_SEL', L.C_SEL)]:
        tt = time.time()
        res[nm] = L.simulate(D, P, SC, W, reg)
        navs[nm] = res[nm]['nav']
        log(f'  {nm} 完成（{time.time() - tt:.1f} 秒）')
    navs['E50'] = e50nav
    table = {n: {w: L.stats(v, *ab) for w, ab in WINS} for n, v in navs.items()}
    # ---- 2) 選格（訓練 Sharpe 前 3 → 調校 Sharpe 最高）
    sh_tr = {n: table[n]['train']['sharpe'] for n in L.SELECTABLE}
    top3 = sorted(L.SELECTABLE, key=lambda n: (-np.nan_to_num(sh_tr[n], nan=-9), n))[:3]
    sh_tu = {n: table[n]['tune']['sharpe'] for n in top3}
    pick = sorted(top3, key=lambda n: (-np.nan_to_num(sh_tu[n], nan=-9), n))[0]
    log(f'訓練 Sharpe：{ {n: round(v, 3) for n, v in sh_tr.items()} }；前 3：{top3}；調校 Sharpe：{ {n: round(v, 3) for n, v in sh_tu.items()} }；凍結＝{pick}')
    # ---- 3) 判定 K1～K4
    W = L.CELLS[pick]
    s1 = L.stats(navs[pick], *L.OOS, n_trials=N_TOT); sb = L.stats(e50nav, *L.OOS)
    s1['dsr_conservative_N'] = N_TOT + 8 * len(L.SELECTABLE)
    s1['dsr_conservative'] = L.stats(navs[pick], *L.OOS, n_trials=N_TOT + 8 * len(L.SELECTABLE))['dsr']
    r2 = L.simulate(D, P, SC, W, reg, cost_k=2.0)
    s2 = L.stats(r2['nav'], *L.OOS)
    k1 = L.kchk(s1, sb); k2 = L.kchk(s2, sb)
    K4 = all(k2.values())
    log(f"凍結 {pick} 最終樣本外（嚴）年化 {s1['cagr']:.4f} MDD {s1['mdd']:.4f} Sharpe {s1['sharpe']:.3f} DSR {s1['dsr']:.4f}（保守 N {s1['dsr_conservative_N']}：{s1['dsr_conservative']:.4f}）｜×2 年化 {s2['cagr']:.4f} "
        f"MDD {s2['mdd']:.4f} Sharpe {s2['sharpe']:.3f}｜0050 年化 {sb['cagr']:.4f} MDD {sb['mdd']:.4f} Sharpe {sb['sharpe']:.3f}")
    log(f'K1 {k1["K1"]} K2 {k1["K2"]} K3 {k1["K3"]} K4 {K4}（×2：{k2}）')
    x2 = {pick: {w: L.stats(r2['nav'], *ab) for w, ab in WINS}}
    x2['C_SEL'] = {w: L.stats(L.simulate(D, P, SC, L.C_SEL, reg, cost_k=2.0)['nav'], *ab) for w, ab in WINS}
    # ---- 4) K5：多頭定義穩健性（8 組鄰近定義；凍結格判定，其餘格描述）
    k5rows = []
    for ma, rl in L.ALT_DEFS:
        ra = L.regime_daily(D['E50C'], ma, rl)
        for n in L.SELECTABLE:
            s = L.stats(L.simulate(D, P, SC, L.CELLS[n], ra)['nav'], *L.OOS)
            kk = L.kchk(s, sb)
            k5rows.append(dict(ma=ma, rl=rl, cell=n, cagr=s['cagr'], mdd=s['mdd'], sharpe=s['sharpe'], K1=kk['K1'], K2=kk['K2'], K3=kk['K3'],
                               K123=all(kk.values()), bull_frac_oos=float((ra[t0:][wmask(IDX[t0:], *L.OOS)] == 0).mean())))
        x = [r for r in k5rows if r['ma'] == ma and r['rl'] == rl and r['cell'] == pick][0]
        log(f"  K5 定義 MA{ma}／{rl} 日：{pick} 樣本外 年化 {x['cagr']:.4f} MDD {x['mdd']:.4f} Sharpe {x['sharpe']:.3f} K1–K3 {x['K123']}")
    k5 = pd.DataFrame(k5rows)
    k5sum = {n: dict(frac_K123=float(k5[k5.cell == n]['K123'].mean()), frac_K1=float(k5[k5.cell == n]['K1'].mean()),
                     frac_K2=float(k5[k5.cell == n]['K2'].mean()), frac_K3=float(k5[k5.cell == n]['K3'].mean())) for n in L.SELECTABLE}
    K5 = k5sum[pick]['frac_K123'] >= 0.75
    K = dict(K1=k1['K1'], K2=k1['K2'], K3=k1['K3'], K4=K4, K5=K5)
    verdict = '通過' if all(K.values()) else '不通過'
    log(f"K5：{pick} 8 組鄰近定義 K1–K3 同時成立比例 {k5sum[pick]['frac_K123']:.3f}（門檻 0.75）→ {K5}")
    log(f'判定：{K} → {verdict}')
    # ---- 5) walk-forward（6 個可選格）
    wf_rows, wf_r, prev = [], [], None
    for Y in L.WF_YEARS:
        endm = f'{Y - 1}-12'
        a = {n: L.stats(navs[n], '2008-01', endm)['sharpe'] for n in L.SELECTABLE}
        t3 = sorted(L.SELECTABLE, key=lambda n: (-np.nan_to_num(a[n], nan=-9), n))[:3]
        b = {n: L.stats(navs[n], f'{Y - 2}-01', endm)['sharpe'] for n in t3}
        pk = sorted(t3, key=lambda n: (-np.nan_to_num(b[n], nan=-9), n))[0]
        nv = navs[pk]; xx = nv.loc[str(Y)]
        r = (xx / nv.shift(1).loc[xx.index] - 1).to_numpy()
        if pk != prev:
            r = r.copy(); r[0] = (1 + r[0]) * (1 - L.SWITCH_COST) - 1
        wf_r.append(pd.Series(r, index=xx.index))
        e = e50nav.loc[str(Y)]; re = (e / e50nav.shift(1).loc[e.index] - 1).to_numpy()
        wf_rows.append(dict(year=Y, pick=pk, switched=pk != prev, ret=float(np.prod(1 + r) - 1), sharpe=MX.sharpe_r(r),
                            e50_ret=float(np.prod(1 + re) - 1), e50_sharpe=MX.sharpe_r(re)))
        prev = pk
        log(f"  WF {Y}：選 {pk} 年報酬 {wf_rows[-1]['ret']:.4f}，0050 {wf_rows[-1]['e50_ret']:.4f}")
    wfr = pd.concat(wf_r)
    wf_nav = pd.concat([pd.Series([1.0], index=[e50nav.index[e50nav.index < wfr.index[0]][-1]]), pd.Series(np.cumprod(1 + wfr.to_numpy()), index=wfr.index)])
    wf = dict(stitched=L.stats(wf_nav, '2012-01', '2026-10'), e50=L.stats(e50nav, '2012-01', '2026-10'),
              frozen_same=L.stats(navs[pick], '2012-01', '2026-10'), sel_same=L.stats(navs['C_SEL'], '2012-01', '2026-10'), years=wf_rows)
    log(f"WF 串接 2012～2026 Sharpe {wf['stitched']['sharpe']:.3f} 年化 {wf['stitched']['cagr']:.4f} MDD {wf['stitched']['mdd']:.4f}（0050 {wf['e50']['sharpe']:.3f}／{wf['e50']['cagr']:.4f}）")
    # ---- 6) D4
    d4 = {}
    for n in dict.fromkeys([pick, 'C_SEL']):
        Wn = L.C_SEL if n == 'C_SEL' else L.CELLS[n]
        trs = res[n]['trades'].copy()
        trs['pnl'] = trs['proceeds'] - trs['cost']
        ov = trs[IDX[trs['t_out'].to_numpy()] >= pd.Timestamp('2019-04-01')].sort_values('pnl', ascending=False)
        d4[n] = {}
        for k in (5, 10):
            ban = {}
            for _, x in ov.head(k).iterrows():
                ban.setdefault(int(x['j']), []).append((int(x['t_in']), int(x['t_out'])))
            rb = L.simulate(D, P, SC, Wn, reg, ban=ban)
            d4[n][f'ban_top{k}'] = dict(oos=L.stats(rb['nav'], *L.OOS), codes=[str(D['COLS'][int(j)]) for j in ov.head(k)['j']])
            log(f"  D4 {n} 禁前 {k}：樣本外年化 {d4[n][f'ban_top{k}']['oos']['cagr']:.4f} Sharpe {d4[n][f'ban_top{k}']['oos']['sharpe']:.3f}")
        tro = trs[IDX[trs['t_in'].to_numpy()] >= pd.Timestamp('2019-04-01')]
        rr_ = (tro['proceeds'] / tro['cost'] - 1).sort_values(ascending=False)
        d4[n]['top10_share_return_basis'] = float(rr_.head(10).clip(lower=0).sum() / rr_.sum()) if len(rr_) and rr_.sum() > 0 else None
    # ---- 7) 三環境（日別）
    def rtab(nav, a, b):
        x = MX.window(nav, a, b); r = x.pct_change().dropna()
        rb_ = e50nav.reindex(x.index).pct_change().dropna().reindex(r.index)
        return MX.regime_table(r.to_numpy(), rb_.to_numpy(), lab.reindex(r.index).to_numpy())
    show = list(dict.fromkeys([pick] + L.SELECTABLE + ['C_SEL']))
    regt = {n: {w: rtab(navs[n], *ab) for w, ab in WINS if w != 'tune'} for n in show}
    # ---- 8) 交易、成本、切換、逐年
    tstats = {n: {w: trade_report(res[n], D, e50nav, *ab) for w, ab in WINS} for n in show}
    x2_trade = {pick: trade_report(r2, D, e50nav, *L.OOS)}
    def yearly(nv):
        y = nv.resample('YE').last(); y = pd.concat([pd.Series([nv.iloc[0]], index=[nv.index[0]]), y])
        return {str(d.year): float(v) for d, v in y.pct_change().dropna().items()}
    yr = {n: yearly(navs[n]) for n in show + ['E50']}
    # ---- 9) 多頭判定落後（描述）
    e = D['E50C']
    ep = L.lag_by_episode(e, reg, t0)
    ep['b_date'] = IDX[ep['b'].to_numpy()].date
    ep['x_date'] = [IDX[int(x)].date() if pd.notna(x) else None for x in ep['x']]
    ep['trough_date'] = IDX[ep['trough'].to_numpy()].date
    ep['peak_date'] = [IDX[int(x)].date() if pd.notna(x) else None for x in ep['peak']]
    oos0 = int(np.searchsorted(IDX.values, np.datetime64('2019-04-01')))
    lagc = ['entry_lag', 'missed', 'exit_lag', 'giveback', 'dur', 'ep_ret']
    lag = dict(episodes=dict(full=L.summarize_lags(ep, lagc), oos=L.summarize_lags(ep[ep['b'] >= oos0], lagc),
                             full_dur20=L.summarize_lags(ep[ep['dur'] >= 20], lagc), oos_dur20=L.summarize_lags(ep[(ep['b'] >= oos0) & (ep['dur'] >= 20)], lagc)))
    sw_tabs = {}
    for thr in (0.20, 0.10):
        sw = L.lag_by_swing(e, reg, t0, thr)
        if len(sw):
            for c in ('trough', 'peak', 'detect', 'exit'):
                sw[c + '_date'] = [IDX[int(x)].date() if pd.notna(x) else None for x in sw[c]]
        sw['thr'] = thr
        sw_tabs[thr] = sw
        lag[f'swing{int(thr * 100)}'] = L.summarize_lags(sw, ['rise', 'entry_lag', 'missed', 'missed_share', 'exit_lag', 'giveback'])
        lag[f'swing{int(thr * 100)}']['undetected'] = int(sw['detect'].isna().sum()) if len(sw) else 0
    le = lag['episodes']
    log(f"多頭判定落後（判定段，全期 {le['full']['n']} 段）：進場落後 平均 {le['full']['entry_lag']['mean']:.1f}／中位 {le['full']['entry_lag']['median']:.1f} 交易日，"
        f"出場落後 平均 {le['full']['exit_lag']['mean']:.1f}／中位 {le['full']['exit_lag']['median']:.1f}；事後 20% 波段 {lag['swing20']['n']} 段 進場落後平均 "
        f"{lag['swing20']['entry_lag']['mean']}、出場落後平均 {lag['swing20']['exit_lag']['mean']}")
    # ---- 10) 容量（描述）：100 萬、拿掉成交值上限
    cap = {}
    for n in dict.fromkeys([pick, 'C_SEL', 'B3']):
        Wn = L.C_SEL if n == 'C_SEL' else L.CELLS[n]
        cap[n] = {}
        for tag, kw in (('formal', None), ('nocap', dict(cap_pct=np.inf)), ('acct1m', dict(capital=1e6))):
            rc = res[n] if kw is None else L.simulate(D, P, SC, Wn, reg, **kw)
            ix = MX.window(rc['nav'], *L.OOS).index[1:]
            cap[n][tag] = dict(oos=L.stats(rc['nav'], *L.OOS), avg_stock_frac=float(rc['frac'].loc[ix].mean()),
                               avg_e50_frac=float(rc['frac_e'].loc[ix].mean()), avg_subcash_frac=float(rc['frac_sc'].loc[ix].mean()),
                               avg_freecash_frac=float(rc['frac_fc'].loc[ix].mean()))
            o = cap[n][tag]['oos']
            log(f"  容量 {n} {tag}：樣本外 年化 {o['cagr']:.4f} MDD {o['mdd']:.4f} Sharpe {o['sharpe']:.3f} 股票 {cap[n][tag]['avg_stock_frac']:.3f} "
                f"0050 {cap[n][tag]['avg_e50_frac']:.3f} 子帳戶閒置現金 {cap[n][tag]['avg_subcash_frac']:.3f} 環境現金 {cap[n][tag]['avg_freecash_frac']:.3f}")
    decomp = dict(mdd_e50=sb['mdd'], mdd_pick_formal=cap[pick]['formal']['oos']['mdd'], mdd_pick_nocap=cap[pick]['nocap']['oos']['mdd'],
                  mdd_sel_nocap=cap['C_SEL']['nocap']['oos']['mdd'],
                  timing_pp=(cap[pick]['nocap']['oos']['mdd'] - cap['C_SEL']['nocap']['oos']['mdd']) * 100,
                  idle_cash_pp=(cap[pick]['formal']['oos']['mdd'] - cap[pick]['nocap']['oos']['mdd']) * 100,
                  nocap_vs_e50_pp=(cap[pick]['nocap']['oos']['mdd'] - sb['mdd']) * 100)
    log(f"回撤拆解（樣本外 MDD 百分點）：擇時 {decomp['timing_pp']:.1f}、容量閒置現金 {decomp['idle_cash_pp']:.1f}；無上限版比 0050 淺 {decomp['nocap_vs_e50_pp']:.1f}")
    # ---- 11) 對照、重現、目前環境
    ctrl, repro = {}, {}
    if real:
        m2 = json.load(open(AG / 'mix02/results.json'))
        for n in ('X_TMVG_E3', 'X_TMVG_E4', 'P_TMVG_L200_M52_N10Q'):
            ctrl[n] = m2['table'][n]
        mn = pd.read_csv(AG / 'mix02/nav_main.csv.gz', usecols=['date', 'P_TMVG_L200_M52_N10Q'], parse_dates=['date']).set_index('date').iloc[:, 0]
        a = navs['C_SEL'].round(2); b_ = mn.reindex(a.index)
        repro['C_SEL_vs_mix02'] = dict(max_abs=float((a - b_).abs().max()), n_nan=int(b_.isna().sum()))
        log(f'重現核對：{repro}')
    last = len(IDX) - 1
    k = last
    while k > 0 and reg[k - 1] == reg[last]:
        k -= 1
    now = dict(last_date=str(IDX[last].date()), regime=RN[int(reg[last])], since=str(IDX[k].date()), days=int(last - k + 1),
               pick_target=list(W[int(reg[last])]))
    log(f'目前環境（{now["last_date"]} 收盤）：{now["regime"]}，自 {now["since"]} 起 {now["days"]} 個交易日；{pick} 目標 (選股, 0050)＝{now["pick_target"]}')
    # ---- 12) 寫檔
    R = dict(meta=dict(real=real, cells=L.SELECTABLE, cell_weights={n: {RN[c]: v for c, v in w.items()} for n, w in L.CELLS.items()},
                       N_ledger_at_prereg=N_LED, N_new=N_NEW, N_total=N_TOT, rate_last=D['rate_last'], regime_days=regdays, regime_changes=nchg,
                       alt_defs=L.ALT_DEFS),
             selection=dict(train_sharpe=sh_tr, top3=top3, tune_sharpe=sh_tu, frozen=pick),
             verdict=dict(K=K, result=verdict, oos_strict=s1, oos_x2=s2, oos_e50=sb, k_strict=k1, k_x2=k2, k5=k5sum),
             table=table, x2=x2, x2_trade=x2_trade, trade_stats=tstats, regime=regt, d4=d4, wf=wf, yearly=yr, lag=lag,
             capacity=cap, capacity_decomp=decomp, controls_mix02=ctrl, repro=repro, now=now)
    R['meta']['runtime_sec'] = round(time.time() - t_start, 1)
    R['meta']['peak_rss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    json.dump(R, open(out / 'results.json', 'w'), ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o))
    nd = pd.DataFrame(navs); nd[f'{pick}__x2'] = r2['nav']; nd['WF_stitched'] = wf_nav.reindex(nd.index) * L.CAPITAL
    for n in show:
        nd[f'{n}__stockfrac'] = res[n]['frac']; nd[f'{n}__e50frac'] = res[n]['frac_e']
    nd['regime_prevclose'] = res[pick]['reg']
    nd.index.name = 'date'
    nd.round(4).to_csv(out / 'nav_main.csv.gz', compression='gzip')
    t = res[pick]['trades'].copy()
    t['code'] = D['COLS'][t['j'].to_numpy()] if len(t) else []
    t['ent_date'] = IDX[t['t_in'].to_numpy()].date if len(t) else []
    t['exit_date'] = IDX[t['t_out'].to_numpy()].date if len(t) else []
    t[['code', 'ent_date', 'exit_date', 'cost', 'proceeds', 'closed']].round(2).to_csv(out / 'trades_main.csv.gz', index=False, compression='gzip')
    swl = res[pick]['swlog'].copy()
    swl['date'] = IDX[swl['t'].to_numpy()].date if len(swl) else []
    swl.to_csv(out / 'switches_pick.csv', index=False)
    k5.to_csv(out / 'k5_altdefs.csv', index=False)
    ep.to_csv(out / 'bull_episodes.csv', index=False)
    pd.concat(list(sw_tabs.values()), ignore_index=True).to_csv(out / 'bull_swings.csv', index=False)
    log(f"完成，{R['meta']['runtime_sec']} 秒，峰值記憶體 {R['meta']['peak_rss_mb']} MB → {out}")


if __name__ == '__main__':
    main()
