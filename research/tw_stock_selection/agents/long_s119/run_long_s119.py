#!/usr/bin/env python3
"""LONG-S119：S119 凍結格（G1 MA20 空手、k＝1.5）原樣搬到 2008-01～2026-10 長期回測；原研究 5 格全部描述。
python3 -I -B run_long_s119.py → results.json、nav_long_s119.csv.gz、nav_all_grids.csv.gz
只跑一次：results.json 存在就拒跑；PREREG.txt 的 sha256 與 PREREG.sha256 不同、或程式／資料 sha 與 PREREG 第九節不同，就拒跑。
規則全部照 PREREG.txt；判定用 s119lib.series_metrics（原研究同一函式）；成績單用 longlib.report（v3 主、v2 敏感度）。"""
import json, sys, time, re, math, resource
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import ls119lib as X
L, LB = X.L, X.LB

N_TRIALS = 4191 + 10 + 15
FROZEN = 'G1_MA20_LF'
K = {'close': 1.5, 'open_chart': 1.5, 'open_tx': 1.5}       # 原 FROZEN.json 的 lev_k（close、open 都是 1.5）
MODES = ('close', 'open_chart', 'open_tx')
PER = {'P1_2008-01～2018-12': ('2008-01-01', '2018-12-31'), 'P2_2019-01～2026-10': ('2019-01-01', '2026-10-31'),
       'P3_2008-01～2015-06': ('2008-01-01', '2015-06-30'), 'FULL_2008-01～2026-10': ('2008-01-01', '2026-10-31')}
PRIMARY = ('P1_2008-01～2018-12', 'P2_2019-01～2026-10')


def guard():
    if (HERE / 'results.json').exists():
        sys.exit('results.json 已存在，拒跑')
    pre = HERE / 'PREREG.txt'
    want = (HERE / 'PREREG.sha256').read_text().split()[0]
    if X.sha(pre) != want:
        sys.exit('PREREG.txt 與 PREREG.sha256 不符')
    txt = pre.read_text()
    bad = []
    for name, path in (('ls119lib.py', HERE / 'ls119lib.py'), ('run_long_s119.py', HERE / 'run_long_s119.py'),
                       ('s119lib.py', X.AG / 's119_tx_trend_filter/s119lib.py'), ('longlib.py', X.AG / 'long_base_v3/longlib.py'),
                       ('fut_daily_TX.csv.gz', X.TXF), ('taiex_twii.csv', L.TAIEX),
                       ('base_daily_v3.csv.gz', X.AG / 'long_base_v3/base_daily_v3.csv.gz'), ('base_daily_v3_x2.csv.gz', X.AG / 'long_base_v3/base_daily_v3_x2.csv.gz'),
                       ('base_daily_v2.csv.gz', X.AG / 'long_base_v3/base_daily_v2.csv.gz'), ('base_daily_v2_x2.csv.gz', X.AG / 'long_base_v3/base_daily_v2_x2.csv.gz'),
                       ('s139_on_v3.json', X.AG / 'long_base_v3/s139_on_v3.json')):
        m = re.search(r'(\w{64})\s+(?:\S*/)?' + re.escape(name) + r'(?:\s|$)', txt)
        if not m or m.group(1) != X.sha(path):
            bad.append(name)
    if bad:
        sys.exit('sha 與 PREREG 不符：' + ', '.join(bad))
    return want


def cutr(sim, per, col='net'):
    return sim.loc[per[0]:per[1], col]


def met(r):
    return L.series_metrics(r, yearly=False)


def judge(sim, bh, per, k):
    m, mb = met(cutr(sim, per)), met(cutr(bh, per))
    lev = met(cutr(sim, per) * k)
    g = {'J1_sharpe_ge_bh': bool(m['sharpe'] >= mb['sharpe']), 'J2_mdd_shallower_5pp': bool(m['maxDD'] - mb['maxDD'] >= 0.05),
         'J3_levered_cagr_ge_bh': bool(lev['CAGR'] >= mb['CAGR'])}
    v = {'CAGR': m['CAGR'], 'vol': m['vol'], 'sharpe': m['sharpe'], 'maxDD': m['maxDD'], 'maxDD_peak': m['maxDD_peak'], 'maxDD_trough': m['maxDD_trough'],
         'bh_CAGR': mb['CAGR'], 'bh_vol': mb['vol'], 'bh_sharpe': mb['sharpe'], 'bh_maxDD': mb['maxDD'], 'mdd_gap_pp': (m['maxDD'] - mb['maxDD']) * 100,
         'lev_k': k, 'levered_CAGR': lev['CAGR'], 'levered_maxDD': lev['maxDD'], 'expost_k_uncapped': mb['vol'] / m['vol'],
         'in_market_day': float((cutr(sim, per, 'pos_day') != 0).mean()),
         'sides_per_year': float(cutr(sim, per, 'sides').sum() / (len(cutr(sim, per)) / L.ANN)),
         'cost_pp_per_year': float(cutr(sim, per, 'cost').sum() / (len(cutr(sim, per)) / L.ANN) * 100)}
    return v, g


def nav(sim, col='net'):
    return LB.nav_from_returns(sim[col], 1e6, index=pd.DatetimeIndex([pd.Timestamp(X.SIM_START)]).append(sim.index))


def main():
    t0 = time.time()
    pre_sha = guard()
    tx, tw, mk = X.build()
    res = {'id': 'LONG-S119', 'prereg_sha256': pre_sha, 'n_trials': N_TRIALS, 'frozen_grid': FROZEN, 'lev_k': K,
           'status': '待監控（基底 long_base_v3 稽核中；本題尚無 MONITOR.txt）', 'sim': {'start_base_day': X.SIM_START, 'end': str(mk.dates[-1].date()), 'open_switch': X.OPEN_SWITCH}}
    sims = {}
    for cost, cm in (('strict', 1.0), ('x2', 2.0)):
        sims[('BH', 'close', cost)] = X.simulate_long(mk, np.ones(len(mk.dates)), 'close', cost_mult=cm)
        for g in L.GRIDS:
            p = X.pos_array(tw, mk, g)
            for md in MODES:
                sims[(g, md, cost)] = X.simulate_long(mk, p, md, cost_mult=cm)
    # ---------------- 判定（凍結格）
    J = {}
    for md in MODES:
        J[md] = {}
        for pn, per in PER.items():
            v, g = judge(sims[(FROZEN, md, 'strict')], sims[('BH', 'close', 'strict')], per, K[md])
            v2, g2 = judge(sims[(FROZEN, md, 'x2')], sims[('BH', 'close', 'x2')], per, K[md])
            g['J4_cost_x2_same_verdict'] = bool(g2 == {k: g[k] for k in g2})
            J[md][pn] = {'values': v, 'gates': g, 'cost_x2_values': v2, 'cost_x2_gates': g2, 'pass': bool(all(g.values()))}
    res['judgement'] = J
    verdict = {}
    for pn in PER:
        verdict[pn] = {'close': J['close'][pn]['pass'], 'open_chart(主)': J['open_chart'][pn]['pass'], 'open_tx(敏感度)': J['open_tx'][pn]['pass'],
                       'both_main(close＋open_chart)': J['close'][pn]['pass'] and J['open_chart'][pn]['pass'],
                       'both_sens(close＋open_tx)': J['close'][pn]['pass'] and J['open_tx'][pn]['pass']}
    res['verdict_by_period'] = verdict
    res['LONG_PASS(主判定：P1 與 P2 都要 close＋open_chart 全過)'] = bool(all(verdict[p]['both_main(close＋open_chart)'] for p in PRIMARY))
    res['LONG_PASS_sens(open 用 TX 開盤全期)'] = bool(all(verdict[p]['both_sens(close＋open_tx)'] for p in PRIMARY))
    res['close_only_P1_P2'] = bool(all(verdict[p]['close'] for p in PRIMARY))
    # ---------------- 所有格（描述）
    allg = {}
    for g in list(L.GRIDS) + ['BH']:
        for md in (MODES if g != 'BH' else ('close',)):
            for cost in ('strict', 'x2'):
                s = sims[(g, md, cost)]
                allg[f'{g}|{md}|{cost}'] = {pn: {**{k: met(cutr(s, per))[k] for k in ('CAGR', 'vol', 'sharpe', 'maxDD')},
                                                 'in_market_day': float((cutr(s, per, 'pos_day') != 0).mean())} for pn, per in PER.items()}
    res['all_grids_descriptive'] = allg
    # ---------------- longlib 成績單（v3 主、v2 敏感度）
    navs = {}
    for g in list(L.GRIDS) + ['BH']:
        for md in (MODES if g != 'BH' else ('close',)):
            for cost in ('strict', 'x2'):
                navs[(g, md, cost)] = nav(sims[(g, md, cost)])
    for md in MODES:
        for cost in ('strict', 'x2'):
            navs[(FROZEN + '_x1.5', md, cost)] = LB.nav_from_returns(sims[(FROZEN, md, cost)]['net'] * K[md], 1e6, index=navs[(FROZEN, md, cost)].index)
    rep = {}
    for ver in ('v3', 'v2'):
        for cost in ('strict', 'x2'):
            base = LB.base_nav(ver, cost)
            rep[f'base|{ver}|{cost}'] = LB.report(base, N_TRIALS)
            rb = base.pct_change().dropna()
            for md in MODES:
                for nm, key in ((f'S119_{md}', (FROZEN, md, cost)), (f'S119_{md}_x1.5', (FROZEN + '_x1.5', md, cost))):
                    nv = navs[key]
                    rep[f'{nm}|{cost}|vs_{ver}'] = LB.report(nv, N_TRIALS, bench=base)
                    rs = nv.pct_change().dropna()
                    combo = 0.5 * rb + 0.5 * rs.reindex(rb.index)
                    rep[f'combo50_{nm}|{ver}|{cost}'] = LB.report(LB.nav_from_returns(combo, 1e6, index=base.index), N_TRIALS, bench=base)
            rbh = navs[('BH', 'close', cost)].pct_change().dropna()
            rep[f'combo50_BH|{ver}|{cost}'] = LB.report(LB.nav_from_returns(0.5 * rb + 0.5 * rbh.reindex(rb.index), 1e6, index=base.index), N_TRIALS, bench=base)
    for cost in ('strict', 'x2'):
        rep[f'BH|{cost}'] = LB.report(navs[('BH', 'close', cost)], N_TRIALS)
        rep[f'e0050|{cost}'] = LB.report(LB.e50_nav('v3'), N_TRIALS)
    res['longlib_reports'] = rep
    res['brief'] = {k: LB.brief(v) for k, v in rep.items()}
    # ---------------- 相關、alpha/beta、bootstrap、滑價、集中度
    extra = {}
    rbh = sims[('BH', 'close', 'strict')]['net']
    for ver in ('v3', 'v2'):
        rb = LB.base_nav(ver).pct_change().dropna()
        extra[f'corr_with_surge_{ver}'] = {md: {pn: float(pd.concat([cutr(sims[(FROZEN, md, 'strict')], per), rb.loc[per[0]:per[1]]], axis=1).dropna().corr().iloc[0, 1]) for pn, per in PER.items()} for md in MODES}
        extra[f'corr_with_surge_{ver}']['BH'] = {pn: float(pd.concat([cutr(sims[('BH', 'close', 'strict')], per), rb.loc[per[0]:per[1]]], axis=1).dropna().corr().iloc[0, 1]) for pn, per in PER.items()}
    extra['alpha_beta_vs_bh'] = {md: {pn: L.alpha_beta(cutr(sims[(FROZEN, md, 'strict')], per), rbh.loc[per[0]:per[1]]) for pn, per in PER.items()} for md in MODES}
    extra['boot_sharpe_diff_vs_bh'] = {md: {pn: L.boot_sharpe_diff(cutr(sims[(FROZEN, md, 'strict')], per), rbh.loc[per[0]:per[1]]) for pn, per in PER.items() if pn in PRIMARY or pn.startswith('FULL')} for md in MODES}
    sl = {}
    p1 = X.pos_array(tw, mk, FROZEN)
    for slip in (1.0, 3.0, 5.0):
        b_ = X.simulate_long(mk, np.ones(len(mk.dates)), 'close', slip=slip)
        sl[str(slip)] = {}
        for md in MODES:
            s_ = X.simulate_long(mk, p1, md, slip=slip)
            sl[str(slip)][md] = {pn: dict(zip(('values', 'gates'), judge(s_, b_, per, K[md]))) for pn, per in PER.items() if pn in PRIMARY}
    extra['slippage_sensitivity'] = sl
    conc = {}
    for md in MODES:
        s = sims[(FROZEN, md, 'strict')]['net']
        yr_s = (1 + s).groupby(s.index.year).prod() - 1
        yr_b = (1 + rbh).groupby(rbh.index.year).prod() - 1
        conc[md] = {'yearly_strategy': {int(k): float(v) for k, v in yr_s.items()}, 'yearly_bh': {int(k): float(v) for k, v in yr_b.items()}, 'drop_best_year': {}}
        for pn in PRIMARY:
            per = PER[pn]
            ys = [y for y in yr_s.index if per[0][:4] <= str(y) <= per[1][:4]]
            best = max(ys, key=lambda y: yr_s[y] - yr_b[y])
            keep = ~(s.index.year == best)
            ss, bb = cutr(sims[(FROZEN, md, 'strict')][keep], per), rbh[keep].loc[per[0]:per[1]]
            ms, mb_ = met(ss), met(bb)
            conc[md]['drop_best_year'][pn] = {'dropped_year': int(best), 'sharpe': ms['sharpe'], 'bh_sharpe': mb_['sharpe'], 'CAGR': ms['CAGR'], 'bh_CAGR': mb_['CAGR'],
                                              'maxDD': ms['maxDD'], 'bh_maxDD': mb_['maxDD'], 'lev_CAGR': met(ss * K[md])['CAGR']}
    extra['concentration'] = conc
    # 翻多／翻空當晚跳空（同契約、訊號日收盤→次日開盤；只報平均 bps 與 t，不報價格）
    gap = np.full(len(mk.dates), np.nan); gap[1:] = (mk.o[1:] / mk.pc[1:] - 1)
    gs = pd.Series(gap, index=mk.dates)
    pp = pd.Series(p1, index=mk.dates); prev = pp.shift(1)
    on = {}
    for pn, per in PER.items():
        w = (gs.index >= per[0]) & (gs.index <= per[1])
        up = ((prev.shift(1) == 0) & (prev == 1)).values & w   # 第 i 天的隔夜＝第 i−1 天訊號翻多後
        dn = ((prev.shift(1) == 1) & (prev == 0)).values & w
        on[pn] = {'flip_up_nights': int(up.sum()), 'flip_up_mean_bps': float(gs[up].mean() * 1e4), 'flip_up_t': L.tstat(gs[up]),
                  'flip_dn_nights': int(dn.sum()), 'flip_dn_mean_bps': float(gs[dn].mean() * 1e4), 'flip_dn_t': L.tstat(gs[dn])}
    extra['flip_night_gap'] = on
    # 追繳風險（在場日；名目為分母；只報百分比）
    mr = {}
    for md in ('close', 'open_tx'):
        s = sims[(FROZEN, md, 'strict')]
        for pn, per in PER.items():
            ss = s.loc[per[0]:per[1]]
            idx = [mk.dates.get_loc(d) for d in ss.index]
            c2c = np.array([mk.c[i] / mk.pc[i] - 1 for i in idx]); ovn = np.array([mk.o[i] / mk.pc[i] - 1 for i in idx]); adv = np.array([mk.lo[i] / mk.pc[i] - 1 for i in idx])
            inm = (ss['pos_day'].values > 0) if md == 'close' else ((ss['pos_on'].values > 0) | (ss['pos_day'].values > 0))
            if inm.sum() == 0:
                continue
            mr[f'{md}|{pn}'] = {'in_market_days': int(inm.sum()), 'worst_c2c': float(c2c[inm].min()), 'worst_c2c_date': str(ss.index[inm][c2c[inm].argmin()].date()),
                                'worst_overnight': float(ovn[(ss['pos_on'].values > 0)].min()) if (ss['pos_on'].values > 0).any() else None,
                                'worst_intraday_adverse': float(adv[inm].min()), 'worst_intraday_adverse_date': str(ss.index[inm][adv[inm].argmin()].date()),
                                'days_adverse_gt_3.75pct(1倍原始保證金)': int((adv[inm] < -L.MARGIN_IM * (1 - L.MARGIN_MM)).sum()),
                                'days_adverse_gt_9.375pct(1.5倍原始保證金)': int((adv[inm] < -(1.5 * L.MARGIN_IM - L.MARGIN_IM * L.MARGIN_MM)).sum())}
    extra['margin_risk_x1'] = mr
    res['extra'] = extra
    # ---------------- 與 S139 比較（七段空頭）
    s139 = json.loads((X.AG / 'long_base_v3/s139_on_v3.json').read_text())['tables']
    bt = {}
    for ver in ('v3', 'v2'):
        bt[ver] = {'SURGE原版': rep[f'base|{ver}|strict']['bears'], 'S139_A(費半年線放空TX)': s139[f'{ver}|strict|A']['bears'],
                   'S139_C(轉現金)': s139[f'{ver}|strict|C']['bears']}
        for md in MODES:
            bt[ver][f'S119_{md}'] = rep[f'S119_{md}|strict|vs_{ver}']['bears']
            bt[ver][f'S119_{md}_x1.5'] = rep[f'S119_{md}_x1.5|strict|vs_{ver}']['bears']
            bt[ver][f'SURGE50＋S119_{md}50'] = rep[f'combo50_S119_{md}|{ver}|strict']['bears']
        bt[ver]['SURGE50＋TX買進持有50'] = rep[f'combo50_BH|{ver}|strict']['bears']
        bt[ver]['TX買進持有'] = rep['BH|strict']['bears']
        bt[ver]['0050'] = rep['e0050|strict']['bears']
    res['bears_table'] = bt
    res['s139_seg_v3_A'] = s139['v3|strict|A']['seg']
    # ---------------- 輸出逐日淨值
    idx = navs[(FROZEN, 'close', 'strict')].index
    out = pd.DataFrame(index=idx)
    for md in MODES:
        for cost in ('strict', 'x2'):
            out[f'S119_{md}_{cost}'] = navs[(FROZEN, md, cost)]
            out[f'S119_{md}_x1.5_{cost}'] = navs[(FROZEN + '_x1.5', md, cost)]
    for cost in ('strict', 'x2'):
        out[f'TXBH_{cost}'] = navs[('BH', 'close', cost)]
    for md in MODES:
        out[f'pos_day_{md}'] = pd.concat([pd.Series([0.0], index=[idx[0]]), sims[(FROZEN, md, 'strict')]['pos_day']])
        out[f'pos_overnight_{md}'] = pd.concat([pd.Series([0.0], index=[idx[0]]), sims[(FROZEN, md, 'strict')]['pos_on']])
    for ver in ('v3', 'v2'):
        for cost in ('strict', 'x2'):
            b = LB.base_nav(ver, cost)
            out[f'SURGE_{ver}_{cost}'] = b.reindex(idx)
            for md in MODES:
                rb = b.pct_change(); rs = out[f'S119_{md}_{cost}'].pct_change()
                out[f'combo50_{md}_{ver}_{cost}'] = (1 + (0.5 * rb + 0.5 * rs).fillna(0)).cumprod() * 1e6
    out.index.name = 'date'
    out.round(6).to_csv(HERE / 'nav_long_s119.csv.gz', compression='gzip')
    ag = pd.DataFrame(index=idx)
    for g in L.GRIDS:
        for md in MODES:
            ag[f'{g}|{md}|strict'] = navs[(g, md, 'strict')]
    ag['BH|close|strict'] = navs[('BH', 'close', 'strict')]
    ag.index.name = 'date'
    ag.round(6).to_csv(HERE / 'nav_all_grids.csv.gz', compression='gzip')
    res['runtime_s'] = round(time.time() - t0, 1)
    res['peak_rss_MB'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    (HERE / 'results.json').write_text(json.dumps(L.rnd(res, 6), ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(L.rnd({k: res[k] for k in ('verdict_by_period', 'LONG_PASS(主判定：P1 與 P2 都要 close＋open_chart 全過)', 'LONG_PASS_sens(open 用 TX 開盤全期)', 'runtime_s', 'peak_rss_MB')}), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
