#!/usr/bin/env python3
"""NEW-05 正式執行／乾跑。用法：
  python3 -I -B run.py --synthetic dry      乾跑（只用 talib.make_synth 合成資料）
  python3 -I -B run.py --real               正式執行（只跑一次；先核對 PREREG.sha256、CODE.sha256；results.json 已存在就拒跑）
輸出一律印到 stdout，由呼叫端 tee -a run_log.txt（D5）。規則見 PREREG.txt。"""
import sys, json, hashlib, time, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import talib as TL  # noqa: E402

N_TRIALS = 4539          # PREREG 第九節：起算 4,532（trial_ledger 末列 NEW-04）＋本題 7
SEL_CELLS = list(TL.CELLS)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check_hashes():
    pre = (HERE / 'PREREG.sha256').read_text().split()[0]
    assert sha(HERE / 'PREREG.txt') == pre, 'PREREG.sha256 不符'
    for line in (HERE / 'CODE.sha256').read_text().splitlines():
        if not line.strip():
            continue
        h, f = line.split()[:2]
        assert sha(HERE / f) == h, f'CODE.sha256 不符：{f}'


def J(x):
    if isinstance(x, dict):
        return {str(k): J(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [J(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return None if not np.isfinite(x) else float(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (pd.Timestamp,)):
        return str(x.date())
    return x


def pct(x):
    return 'nan' if x is None or not np.isfinite(x) else f'{x * 100:.2f}%'


def main():
    t_start = time.time()
    mode = sys.argv[1]
    if mode == '--real':
        out = HERE
        assert not (out / 'results.json').exists(), 'results.json 已存在：正式執行只跑一次'
        check_hashes()
        IDX = TL.load_calendar()
        C, F = TL.load_cases()
        P = TL.load_px_long(set(C.stock_id))
        COLS = sorted(set(C.stock_id) & set(P.code))
        D = TL.build_panel(P, IDX, COLS)
        D['E50C'], D['E50O'], D['E50O_raw'] = TL.load_e50(IDX)
        D['RATE'] = TL.load_rate(IDX)
        surge = TL.load_surge()
    else:
        out = HERE / sys.argv[2]; out.mkdir(exist_ok=True)
        D, C, F = TL.make_synth()
        surge = TL.synth_surge(D['IDX'])
    print(f'== NEW-05 run {mode}  {time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())} UTC  N_TRIALS={N_TRIALS}')
    K = TL.build_case_panels(D, C, F)
    print(f'案數 {len(K)}；面板 {D["C"].shape}；參考價異常改用前收的格數 {D["n_bad_ref"]}')
    bench = TL.bench_mix(D); cash = TL.cash_nav(D); e50 = TL.e50_nav(D)
    res = dict(mode=mode, n_trials=N_TRIALS, n_cases=int(len(K)),
               bench=dict(train=TL.win(bench, *TL.TRAIN), valid=TL.win(bench, *TL.VALID), full=TL.win(bench, *TL.FULL), bears=TL.bears(bench), yearly=TL.yearly(bench)),
               cash=dict(train=TL.win(cash, *TL.TRAIN), valid=TL.win(cash, *TL.VALID), full=TL.win(cash, *TL.FULL)),
               e50=dict(train=TL.win(e50, *TL.TRAIN), valid=TL.win(e50, *TL.VALID), full=TL.win(e50, *TL.FULL), bears=TL.bears(e50), yearly=TL.yearly(e50)),
               cells={})
    print(f'基準 30/70：訓練 {pct(res["bench"]["train"]["CAGR"])} 驗證 {pct(res["bench"]["valid"]["CAGR"])} 全期 {pct(res["bench"]["full"]["CAGR"])} '
          f'驗證 MDD {pct(res["bench"]["valid"]["maxDD"])}；定存 驗證 {pct(res["cash"]["valid"]["CAGR"])}；0050 驗證 {pct(res["e50"]["valid"]["CAGR"])}')
    navs, logs, ents = {}, {}, {}
    for cell in SEL_CELLS:
        E = TL.make_entries(K, cell, len(D['IDX'])); ents[cell] = E
        rep = {}
        for cost in ('strict', 'x2', 'zero'):
            nav, lg, st = TL.simulate_ta(D, E, cost=cost)
            navs[(cell, cost)] = nav; logs[(cell, cost)] = lg
            if cost == 'strict':
                rep = TL.cell_report(nav, lg, st, bench, N_TRIALS)
                rep['n_entries_eligible'] = int(len(E))
            else:
                rep[cost] = dict(train=TL.win(nav, *TL.TRAIN, N_TRIALS), valid=TL.win(nav, *TL.VALID, N_TRIALS), full=TL.win(nav, *TL.FULL, N_TRIALS))
        res['cells'][cell] = rep
        tr, va = rep['train'], rep['valid']
        print(f'[{cell}] 可進場案 {len(E)}；訓練 年化 {pct(tr["CAGR"])} MDD {pct(tr["maxDD"])} Sharpe {tr["sharpe"]:.3f} 交易 {rep["trades"]["train"].get("n", 0)}；'
              f'驗證 年化 {pct(va["CAGR"])} MDD {pct(va["maxDD"])} Sharpe {va["sharpe"]:.3f} 交易 {rep["trades"]["valid"].get("n", 0)}；'
              f'全期 {pct(rep["full"]["CAGR"])}；成本×2 驗證 {pct(rep["x2"]["valid"]["CAGR"])}；零成本 驗證 {pct(rep["zero"]["valid"]["CAGR"])}；'
              f'平均股票部位 {rep["engine"]["avg_stockfrac"] * 100:.1f}%')
    # ---- 選格（只看訓練段）
    elig = [c for c in SEL_CELLS if res['cells'][c]['trades']['train'].get('n', 0) >= TL.MIN_TRAIN_TRADES]
    if not elig:
        res['selected'] = None; res['verdict'] = '不通過（沒有格訓練交易數 ≥ 40）'
        print(res['verdict'])
    else:
        sel = sorted(elig, key=lambda c: (-res['cells'][c]['train']['sharpe'], -res['cells'][c]['train']['CAGR']))[0]
        res['selected'] = sel; R = res['cells'][sel]
        bv = res['bench']['valid']
        k1 = R['valid']['CAGR'] > bv['CAGR']
        k2 = R['x2']['valid']['CAGR'] - bv['CAGR'] > 0
        k3 = R['valid']['maxDD'] >= bv['maxDD'] - 0.05
        k4 = R['valid']['dsr'] >= 0.95
        tv = R['trades']['valid']
        k5 = tv.get('n', 0) > 0 and tv['total_pnl'] > 0 and np.isfinite(tv['top10_share']) and tv['top10_share'] <= 0.5
        res['K'] = dict(K1=bool(k1), K2=bool(k2), K3=bool(k3), K4=bool(k4), K5=bool(k5))
        res['verdict'] = '通過' if all(res['K'].values()) else '不通過'
        print(f'選中 {sel}（訓練 Sharpe {R["train"]["sharpe"]:.3f}）；K1 {k1}（{pct(R["valid"]["CAGR"])} vs {pct(bv["CAGR"])}）K2 {k2}（{pct(R["x2"]["valid"]["CAGR"])}）'
              f' K3 {k3}（{pct(R["valid"]["maxDD"])} vs {pct(bv["maxDD"])}）K4 {k4}（DSR {R["valid"]["dsr"]:.3f}）'
              f' K5 {k5}（損益 {tv.get("total_pnl", 0):,.0f}；前 10 占 {pct(tv.get("top10_share", np.nan))}；報酬率口徑 {pct(tv.get("top10_share_ret", np.nan))}）→ {res["verdict"]}')
        # ---- 描述
        E = ents[sel]; lg = logs[(sel, 'strict')]
        desc = {}
        n50, l50, s50 = TL.simulate_ta(D, E, idle='e50')
        desc['idle_e50'] = dict(train=TL.win(n50, *TL.TRAIN, N_TRIALS), valid=TL.win(n50, *TL.VALID, N_TRIALS), full=TL.win(n50, *TL.FULL, N_TRIALS),
                                bears=TL.bears(n50), yearly=TL.yearly(n50), vs_0050_valid_pp=(TL.win(n50, *TL.VALID)['CAGR'] - res['e50']['valid']['CAGR']) * 100)
        nz, lz, sz = TL.simulate_ta(D, E, idle='zero')
        desc['idle_zero'] = dict(valid=TL.win(nz, *TL.VALID), full=TL.win(nz, *TL.FULL))
        for cap in (3e7, 1e8):
            nc, lc, sc = TL.simulate_ta(D, E, capital=cap)
            desc[f'capital_{int(cap / 1e6)}m'] = dict(train=TL.win(nc, *TL.TRAIN), valid=TL.win(nc, *TL.VALID), full=TL.win(nc, *TL.FULL),
                                                       n_trades=int(len(lc)), blk_cap=sc['blk_cap'], sell_partial_cap=sc['sell_partial_cap'],
                                                       avg_stockfrac=sc['avg_stockfrac'])
        # D4：驗證段進場交易依新台幣損益、報酬率各取前 5／10，原持有期間（進場日～出場日）全程禁買、名額遞補
        lv = lg[(lg.ent_date >= pd.Timestamp('2019-04-01'))]
        d4 = {}
        for key in ('pnl', 'ret'):
            for n in (5, 10):
                top = lv.sort_values(key, ascending=False).head(n)
                ban = {(int(r.j), t) for r in top.itertuples() for t in range(int(r.ent_t), int(r.exit_t) + 1)}
                nb, lb, sb = TL.simulate_ta(D, E, ban=ban)
                d4[f'ban_top{n}_{key}'] = dict(valid=TL.win(nb, *TL.VALID)['CAGR'], full=TL.win(nb, *TL.FULL)['CAGR'], n_trades=int(len(lb)),
                                               banned_cases=top.case_id.tolist())
        desc['D4'] = d4
        # 失敗收購（主旨有失敗公告，或從未出現條件成就公告）的交易
        lg2 = lg.merge(K[['case_id', 't_cond', 't_end', 't_fail']], on='case_id', how='left')
        lg2['fail_kw'] = lg2.t_fail >= 0; lg2['no_cond'] = lg2.t_cond < 0
        def grp(x):
            return dict(n=int(len(x)), mean_ret=float(x.ret.mean()) if len(x) else None, sum_pnl=float(x.pnl.sum()), worst=float(x.ret.min()) if len(x) else None)
        desc['failed'] = dict(fail_kw=grp(lg2[lg2.fail_kw]), no_cond=grp(lg2[lg2.no_cond]), with_cond=grp(lg2[~lg2.no_cond]),
                              loss_gt10=grp(lg2[lg2.ret < -0.10]), loss_gt20=grp(lg2[lg2.ret < -0.20]),
                              worst10=lg2.sort_values('ret').head(10)[['case_id', 'ent_date', 'exit_date', 'ret', 'pnl', 'why']].astype(str).values.tolist(),
                              best10=lg2.sort_values('ret', ascending=False).head(10)[['case_id', 'ent_date', 'exit_date', 'ret', 'pnl', 'why']].astype(str).values.tolist())
        # 子集合：市場別、事件來源、公告前成交值
        if 'mkt' in C.columns:
            mk = dict(zip(C.case_id, C.mkt)); src = dict(zip(C.case_id, C.ev_src))
            lg2['mkt'] = lg2.case_id.map(mk); lg2['src'] = lg2.case_id.map(src)
            desc['subsets'] = {f'mkt_{m}': grp(lg2[lg2.mkt == m]) for m in ('twse', 'tpex')}
            desc['subsets'].update({f'src_{m}': grp(lg2[lg2.src == m]) for m in ('target', 'acquirer')})
            tvp = dict(zip(C.case_id, pd.to_numeric(C.tv20_pre, errors='coerce')))
            lg2['tvp'] = lg2.case_id.map(tvp)
            desc['subsets']['tv20pre_ge_30m'] = grp(lg2[lg2.tvp >= 3e7]); desc['subsets']['tv20pre_lt_30m'] = grp(lg2[lg2.tvp < 3e7])
        # 持有期間參考價跳動（除權息、減資恢復日）的交易
        jumps = []
        for r in lg.itertuples():
            j = int(r.j)
            for t in range(int(r.ent_t) + 1, int(r.exit_t) + 1):
                pc = D['CF'][t - 1, j]; rf = D['REF0'][t, j]
                if np.isfinite(pc) and np.isfinite(rf) and abs(rf / pc - 1) > 0.005 and D['has'][t, j]:
                    jumps.append((r.case_id, str(D['IDX'][t].date()), float(rf / pc - 1)))
        desc['ref_jumps_in_hold'] = jumps
        # 相關（日報酬）
        sr = surge.reindex(D['IDX']).pct_change()
        corr = {}
        for nm, s in (('sel', navs[(sel, 'strict')]), ('bench', bench), ('e50', e50)):
            r = s.pct_change()
            for w in ('TRAIN', 'VALID', 'FULL'):
                a, b = getattr(TL, w)
                m = (r.index >= pd.Period(a, 'M').to_timestamp()) & (r.index <= pd.Period(b, 'M').to_timestamp(how='end'))
                x = pd.concat([r[m], sr.reindex(r.index)[m]], axis=1).dropna()
                corr[f'{nm}_vs_surge_{w}'] = float(x.corr().iloc[0, 1]) if len(x) > 10 else None
        rs = navs[(sel, 'strict')].pct_change()
        corr['sel_vs_e50_FULL'] = float(pd.concat([rs, e50.pct_change()], axis=1).dropna().corr().iloc[0, 1])
        corr['sel_vs_bench_FULL'] = float(pd.concat([rs, bench.pct_change()], axis=1).dropna().corr().iloc[0, 1])
        desc['corr'] = corr
        # 6 主格 vs SURGE 相關（全期）
        desc['corr_cells_full'] = {c: float(pd.concat([navs[(c, 'strict')].pct_change(), sr.reindex(D['IDX'])], axis=1).dropna().corr().iloc[0, 1]) for c in SEL_CELLS}
        res['desc'] = desc
        print(f'閒置 0050 描述格：驗證 {pct(desc["idle_e50"]["valid"]["CAGR"])} 全期 {pct(desc["idle_e50"]["full"]["CAGR"])}（0050 驗證 {pct(res["e50"]["valid"]["CAGR"])}）；'
              f'閒置 0 利率 驗證 {pct(desc["idle_zero"]["valid"]["CAGR"])}')
        print('容量', {k: (pct(v['valid']['CAGR']), v['n_trades']) for k, v in desc.items() if k.startswith('capital')})
        print('D4', {k: (pct(v['valid']), pct(v['full'])) for k, v in d4.items()})
        print('失敗類', json.dumps(J({k: v for k, v in desc['failed'].items() if not k.startswith(('worst', 'best'))}), ensure_ascii=False))
        print('最差 10 筆', desc['failed']['worst10'])
        print('最佳 10 筆', desc['failed']['best10'])
        print('子集合', json.dumps(J(desc.get('subsets', {})), ensure_ascii=False))
        print('持有期間參考價跳動', jumps)
        print('相關', json.dumps(J(corr), ensure_ascii=False))
        print('逐年（選中格）', {y: pct(v) for y, v in R['yearly'].items()})
        print('逐年（基準）', {y: pct(v) for y, v in res['bench']['yearly'].items()})
        print('空頭（選中格）', json.dumps(J(R['bears']), ensure_ascii=False))
        print('空頭（基準）', json.dumps(J(res['bench']['bears']), ensure_ascii=False))
        # 輸出
        nm = pd.DataFrame({'sel_strict': navs[(sel, 'strict')], 'sel_x2': navs[(sel, 'x2')], 'sel_zero': navs[(sel, 'zero')], 'sel_idle_e50': n50,
                           'bench_30_70': bench, 'cash': cash, 'e50': e50})
        for c in SEL_CELLS:
            nm[f'{c}_strict'] = navs[(c, 'strict')]
        nm.to_csv(out / 'nav_main.csv.gz', float_format='%.4f')
        lg2.to_csv(out / 'trades_main.csv.gz', index=False)
        allg = pd.concat([logs[(c, 'strict')].assign(cell=c) for c in SEL_CELLS], ignore_index=True)
        allg.to_csv(out / 'trades_all_cells.csv.gz', index=False)
    res['elapsed_s'] = time.time() - t_start
    res['peak_mem_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    json.dump(J(res), open(out / 'results.json', 'w'), ensure_ascii=False, indent=1)
    print(f'完成 {res["elapsed_s"]:.1f}s  峰值記憶體 {res["peak_mem_mb"]:.0f} MB  判定＝{res["verdict"]}')


if __name__ == '__main__':
    main()
