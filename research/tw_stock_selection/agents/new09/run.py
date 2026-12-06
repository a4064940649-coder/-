#!/usr/bin/env python3
"""NEW-09 正式執行／乾跑。用法：
  python3 -I -B run.py --synthetic dry      乾跑（只用 pplib.make_synth 合成資料）
  python3 -I -B run.py --real               正式執行（只跑一次；先核對 PREREG.sha256、CODE.sha256；results.json 已存在就拒跑）
輸出一律印到 stdout，由呼叫端 tee -a run_log.txt（D5）。規則見 PREREG.txt。"""
import sys, json, hashlib, time, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pplib as PL  # noqa: E402

N_TRIALS = 4570          # PREREG 第九節：起算 4563（trial_ledger 末列 NEW-07，13:33:04Z 讀）＋本題 7
CELLS = list(PL.CELLS)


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
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if isinstance(x, (pd.Timestamp,)):
        return str(x.date())
    return x


def pct(x):
    return 'nan' if x is None or not np.isfinite(x) else f'{x * 100:.2f}%'


def seg_mask(idx, w):
    a, b = w
    return (idx >= pd.Period(a, 'M').to_timestamp()) & (idx <= pd.Period(b, 'M').to_timestamp(how='end'))


def main():
    t_start = time.time()
    mode = sys.argv[1]
    if mode == '--real':
        out = HERE
        assert not (out / 'results.json').exists(), 'results.json 已存在：正式執行只跑一次'
        check_hashes()
        IDX = PL.load_calendar()
        P = PL.load_px_all()
        COLS = sorted(set(P.code))
        D = PL.build_panel(P, IDX, COLS); del P
        D['X'], D['FDX'] = PL.load_lists(IDX, D['ci'])
        D['E50C'], D['E50O'], D['E50O_raw'] = PL.load_e50(IDX)
        D['RATE'] = PL.load_rate(IDX)
        D['POOL'] = PL.pool_mask(D)
        EV = PL.load_events()
        surge = PL.load_surge()
    else:
        out = HERE / sys.argv[2]; out.mkdir(exist_ok=True)
        D, EV = PL.make_synth()
        surge = PL.synth_surge(D['IDX'])
    print(f'== NEW-09 run {mode}  {time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())} UTC  N_TRIALS={N_TRIALS}')
    K = PL.event_index(D, EV)
    print(f'事件 {len(EV)}；對到面板 {len(K)}；面板 {D["C"].shape}；參考價異常改用前收的格數 {D["n_bad_ref"]}；股池平均檔數 {D["POOL"].sum(1).mean():.0f}')
    e50 = PL.e50_nav(D); cash = PL.cash_nav(D)
    res = dict(mode=mode, n_trials=N_TRIALS, n_events=int(len(EV)), n_events_panel=int(len(K)),
               e50=dict(train=PL.win(e50, *PL.TRAIN), valid=PL.win(e50, *PL.VALID), full=PL.win(e50, *PL.FULL), bears=PL.bears(e50), yearly=PL.yearly(e50)),
               cash=dict(valid=PL.win(cash, *PL.VALID), full=PL.win(cash, *PL.FULL)), cells={})
    print(f'0050 含息：訓練 {pct(res["e50"]["train"]["CAGR"])} 驗證 {pct(res["e50"]["valid"]["CAGR"])} 全期 {pct(res["e50"]["full"]["CAGR"])} '
          f'驗證 MDD {pct(res["e50"]["valid"]["maxDD"])}')
    navs, logs, ents, sts = {}, {}, {}, {}
    for cell in CELLS:
        E = PL.make_entries(K, D, cell); ents[cell] = E
        rep = {}
        for cost in ('strict', 'x2', 'zero'):
            nav, lg, st = PL.simulate_ta(D, E, cost=cost, slots=PL.SLOTS, idle='e50')
            navs[(cell, cost)] = nav; logs[(cell, cost)] = lg; sts[(cell, cost)] = st
            if cost == 'strict':
                rep = PL.cell_report(nav, lg, st, e50, N_TRIALS)
                rep['n_entries_eligible'] = int(len(E))
            else:
                rep[cost] = dict(train=PL.win(nav, *PL.TRAIN, N_TRIALS), valid=PL.win(nav, *PL.VALID, N_TRIALS), full=PL.win(nav, *PL.FULL, N_TRIALS))
        res['cells'][cell] = rep
        tr, va = rep['train'], rep['valid']
        print(f'[{cell}] 合格事件 {len(E)}；訓練 年化 {pct(tr["CAGR"])} MDD {pct(tr["maxDD"])} Sharpe {tr["sharpe"]:.3f} 交易 {rep["trades"]["train"].get("n", 0)}；'
              f'驗證 年化 {pct(va["CAGR"])} MDD {pct(va["maxDD"])} Sharpe {va["sharpe"]:.3f} 交易 {rep["trades"]["valid"].get("n", 0)}；'
              f'全期 {pct(rep["full"]["CAGR"])}；成本×2 驗證 {pct(rep["x2"]["valid"]["CAGR"])}；零成本 驗證 {pct(rep["zero"]["valid"]["CAGR"])}；'
              f'平均股票部位 {rep["engine"]["avg_stockfrac"] * 100:.1f}%；年周轉 {rep["turnover_per_year"]:.2f}；成本占淨值/年 {pct(rep["cost_pct_nav_per_year"])}')
    # ---- 選格（只看訓練段）
    elig = [c for c in CELLS if res['cells'][c]['trades']['train'].get('n', 0) >= PL.MIN_TRAIN_TRADES]
    if not elig:
        res['selected'] = None; res['verdict'] = '不通過（沒有格訓練交易數 ≥ 40）'
        print(res['verdict'])
    else:
        sel = sorted(elig, key=lambda c: (-res['cells'][c]['train']['sharpe'], -res['cells'][c]['train']['CAGR']))[0]
        res['selected'] = sel; R = res['cells'][sel]
        bv = res['e50']['valid']
        k1 = R['valid']['CAGR'] > bv['CAGR']
        k2 = R['x2']['valid']['CAGR'] - bv['CAGR'] > 0
        k3 = R['valid']['maxDD'] >= bv['maxDD'] - 0.05
        k4 = R['valid']['dsr'] >= 0.95
        tv = R['trades']['valid']
        k5 = tv.get('n', 0) > 0 and tv['total_pnl'] > 0 and np.isfinite(tv['top10_share']) and tv['top10_share'] <= 0.5
        res['K'] = dict(K1=bool(k1), K2=bool(k2), K3=bool(k3), K4=bool(k4), K5=bool(k5))
        res['verdict'] = '通過' if all(res['K'].values()) else '不通過'
        print(f'選中 {sel}（訓練 Sharpe {R["train"]["sharpe"]:.3f}）；K1 {k1}（{pct(R["valid"]["CAGR"])} vs 0050 {pct(bv["CAGR"])}）K2 {k2}（成本×2 {pct(R["x2"]["valid"]["CAGR"])}）'
              f' K3 {k3}（{pct(R["valid"]["maxDD"])} vs {pct(bv["maxDD"])}）K4 {k4}（DSR {R["valid"]["dsr"]:.3f}）'
              f' K5 {k5}（損益 {tv.get("total_pnl", 0):,.0f}；前 10 占 {pct(tv.get("top10_share", np.nan))}；報酬率口徑 {pct(tv.get("top10_share_ret", np.nan))}）→ {res["verdict"]}')
        E = ents[sel]; lg = logs[(sel, 'strict')]
        desc = {}
        # 描述格 D1：閒置放定存（計入試驗數）
        nd, ld, sd = PL.simulate_ta(D, E, slots=PL.SLOTS, idle='dep')
        desc['idle_dep'] = dict(train=PL.win(nd, *PL.TRAIN, N_TRIALS), valid=PL.win(nd, *PL.VALID, N_TRIALS), full=PL.win(nd, *PL.FULL, N_TRIALS),
                                bears=PL.bears(nd), avg_stockfrac=sd['avg_stockfrac'])
        # 容量
        for cap in (3e7, 1e8):
            nc, lc, sc = PL.simulate_ta(D, E, capital=cap, slots=PL.SLOTS, idle='e50')
            desc[f'capital_{int(cap / 1e6)}m'] = dict(train=PL.win(nc, *PL.TRAIN), valid=PL.win(nc, *PL.VALID), full=PL.win(nc, *PL.FULL),
                                                       n_trades=int(len(lc)), blk_cap=sc['blk_cap'], sell_partial_cap=sc['sell_partial_cap'], avg_stockfrac=sc['avg_stockfrac'])
        # D4：驗證段進場交易依新台幣損益、報酬率各取前 5／10，原持有期間全程禁買、名額遞補（引擎實跑）
        lv = lg[(lg.ent_date >= pd.Timestamp('2019-04-01'))]
        d4 = {}
        for key in ('pnl', 'ret'):
            for n in (5, 10):
                top = lv.sort_values(key, ascending=False).head(n)
                ban = {(int(r.j), t) for r in top.itertuples() for t in range(int(r.ent_t), int(r.exit_t) + 1)}
                nb, lb, sb = PL.simulate_ta(D, E, slots=PL.SLOTS, idle='e50', ban=ban)
                d4[f'ban_top{n}_{key}'] = dict(valid=PL.win(nb, *PL.VALID)['CAGR'], full=PL.win(nb, *PL.FULL)['CAGR'], n_trades=int(len(lb)),
                                               banned=top.case_id.tolist(), banned_pnl=float(top.pnl.sum()))
        desc['D4'] = d4
        # 交易子集合
        meta = K.set_index('case_id')
        lg2 = lg.copy()
        lg2['news_market'] = lg2.case_id.map(meta.news_market)
        lg2['tv60'] = [float(D['TV60'][int(t) - 1, int(j)]) for t, j in zip(lg2.ent_t, lg2.j)]
        def grp(x):
            return dict(n=int(len(x)), mean_ret=float(x.ret.mean()) if len(x) else None, median_ret=float(x.ret.median()) if len(x) else None,
                        sum_pnl=float(x.pnl.sum()), win=float((x.ret > 0).mean()) if len(x) else None)
        sub = {}
        for segn, w in (('train', PL.TRAIN), ('valid', PL.VALID)):
            x = lg2[seg_mask(lg2.ent_date, w)]
            sub[segn] = dict(pub=grp(x[x.news_market == 'pub']), not_pub=grp(x[x.news_market != 'pub']),
                             tv60_ge_30m=grp(x[x.tv60 >= 3e7]), tv60_lt_30m=grp(x[x.tv60 < 3e7]),
                             loss_gt20=grp(x[x.ret < -0.20]), delist=grp(x[x.why == 'delist']))
        desc['subsets'] = sub
        desc['worst10'] = lg2.sort_values('ret').head(10)[['case_id', 'ent_date', 'exit_date', 'ret', 'pnl', 'why']].astype(str).values.tolist()
        desc['best10'] = lg2.sort_values('ret', ascending=False).head(10)[['case_id', 'ent_date', 'exit_date', 'ret', 'pnl', 'why']].astype(str).values.tolist()
        # 同池對照（6 主格的事件定義 × 持有天數；描述；不計試驗數）
        sp = {}
        for c in CELLS:
            S = PL.same_pool(D, ents[c], PL.CELLS[c][1])
            sp[c] = {segn: PL.cluster_t(S[seg_mask(S.ent_date, w)]) for segn, w in (('train', PL.TRAIN), ('valid', PL.VALID), ('full', PL.FULL))} if len(S) else {}
        desc['same_pool'] = sp
        # 相關（日報酬）
        sr = surge.reindex(D['IDX']).pct_change()
        corr = {}
        rs = navs[(sel, 'strict')].pct_change(); re50 = e50.pct_change()
        for w in ('TRAIN', 'VALID', 'FULL'):
            m = seg_mask(rs.index, getattr(PL, w))
            x = pd.concat([rs[m], sr.reindex(rs.index)[m], re50[m]], axis=1).dropna()
            corr[f'sel_vs_surge_{w}'] = float(x.iloc[:, 0].corr(x.iloc[:, 1])) if len(x) > 10 else None
            corr[f'sel_vs_e50_{w}'] = float(x.iloc[:, 0].corr(x.iloc[:, 2])) if len(x) > 10 else None
            corr[f'selx_vs_surgex_{w}'] = float((x.iloc[:, 0] - x.iloc[:, 2]).corr(x.iloc[:, 1] - x.iloc[:, 2])) if len(x) > 10 else None
            corr[f'e50_vs_surge_{w}'] = float(x.iloc[:, 2].corr(x.iloc[:, 1])) if len(x) > 10 else None
        rdd = nd.pct_change()
        x = pd.concat([rdd, sr.reindex(rdd.index)], axis=1).dropna()
        corr['idle_dep_vs_surge_FULL'] = float(x.iloc[:, 0].corr(x.iloc[:, 1]))
        corr['cells_vs_surge_FULL'] = {c: float(pd.concat([navs[(c, 'strict')].pct_change(), sr.reindex(D['IDX'])], axis=1).dropna().corr().iloc[0, 1]) for c in CELLS}
        desc['corr'] = corr
        res['desc'] = desc
        print(f'描述格 閒置定存：驗證 {pct(desc["idle_dep"]["valid"]["CAGR"])} MDD {pct(desc["idle_dep"]["valid"]["maxDD"])} 全期 {pct(desc["idle_dep"]["full"]["CAGR"])} '
              f'平均股票部位 {desc["idle_dep"]["avg_stockfrac"] * 100:.1f}%')
        print('容量', {k: (pct(v['valid']['CAGR']), v['n_trades'], v['blk_cap']) for k, v in desc.items() if k.startswith('capital')})
        print('D4', {k: (pct(v['valid']), pct(v['full'])) for k, v in d4.items()})
        print('子集合', json.dumps(J(sub), ensure_ascii=False))
        print('最差 10 筆', desc['worst10'])
        print('最佳 10 筆', desc['best10'])
        print('同池對照', json.dumps(J(sp), ensure_ascii=False))
        print('相關', json.dumps(J(corr), ensure_ascii=False))
        print('逐年（選中格）', {y: pct(v) for y, v in R['yearly'].items()})
        print('逐年對 0050（pp）', {y: round(v, 2) for y, v in R['yearly_vs_bench_pp'].items()})
        print('空頭（選中格）', json.dumps(J(R['bears']), ensure_ascii=False))
        print('空頭（0050）', json.dumps(J(res['e50']['bears']), ensure_ascii=False))
        nm = pd.DataFrame({'sel_strict': navs[(sel, 'strict')], 'sel_x2': navs[(sel, 'x2')], 'sel_zero': navs[(sel, 'zero')], 'sel_idle_dep': nd,
                           'e50': e50, 'cash': cash})
        for c in CELLS:
            nm[f'{c}_strict'] = navs[(c, 'strict')]
        nm.to_csv(out / 'nav_main.csv.gz', float_format='%.4f')
        lg2.to_csv(out / 'trades_main.csv.gz', index=False)
        pd.concat([logs[(c, 'strict')].assign(cell=c) for c in CELLS], ignore_index=True).to_csv(out / 'trades_all_cells.csv.gz', index=False)
    res['elapsed_s'] = time.time() - t_start
    res['peak_mem_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    json.dump(J(res), open(out / 'results.json', 'w'), ensure_ascii=False, indent=1)
    print(f'完成 {res["elapsed_s"]:.1f}s  峰值記憶體 {res["peak_mem_mb"]:.0f} MB  判定＝{res["verdict"]}')


if __name__ == '__main__':
    main()
