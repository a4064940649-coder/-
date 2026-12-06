#!/usr/bin/env python3
"""SWING-01 正式執行（只跑一次）與合成資料乾跑共用同一支程式。
  python3 -I -B run.py --synthetic <輸出資料夾>   合成資料乾跑（不讀任何真實價格／財報／籌碼），輸出寫到指定的 scratchpad 資料夾
  python3 -I -B run.py --real                      正式執行：先核對 PREREG.sha256、CODE.sha256，results.json 已存在就拒跑；輸出寫本資料夾
輸出：results.json、nav_main.csv.gz、trades_main.csv.gz、run_log.txt"""
import sys, json, time, hashlib, resource, math
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import swinglib as S  # noqa: E402

N_TRIALS = 4475            # PREREG 第八節：寫 PREREG 當下 trial_ledger.csv 末列（LONG-S47）累計 4463 ＋ 本題 12 格
MIN_TRAIN_TRADES = 60
MDD_TOL_PP = 5.0
TOP10_MAX = 0.50
DSR_MIN = 0.95


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    mode = sys.argv[1]
    t0 = time.time()
    if mode == '--real':
        out = HERE
        assert (HERE / 'PREREG.sha256').exists() and (HERE / 'CODE.sha256').exists(), '缺 PREREG.sha256／CODE.sha256'
        want = (HERE / 'PREREG.sha256').read_text().split()[0]
        assert sha(HERE / 'PREREG.txt') == want, 'PREREG.txt 與 PREREG.sha256 不符'
        for line in (HERE / 'CODE.sha256').read_text().strip().splitlines():
            h, f = line.split()[:2]
            assert sha(HERE / f) == h, f'{f} 與 CODE.sha256 不符'
        assert not (out / 'results.json').exists(), 'results.json 已存在：正式執行只跑一次'
    else:
        out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    logf = open(out / 'run_log.txt', 'w')

    def log(*a):
        s = ' '.join(str(x) for x in a)
        print(s, flush=True); logf.write(s + '\n'); logf.flush()

    log('SWING-01', mode, time.strftime('%Y-%m-%d %H:%M:%S'))
    D = S.load_real() if mode == '--real' else S.make_synth()
    surge = S.load_surge() if mode == '--real' else S.synth_surge(D['IDX'])
    log('資料載入完成', round(time.time() - t0, 1), 's；T,N =', D['C'].shape, '；RSS MB', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
    SG = S.build_signals(D)
    IDX = D['IDX']
    tS = int(np.searchsorted(IDX.values, np.datetime64(S.T_START), side='left'))
    assert IDX[tS] == S.T_START or mode != '--real'
    e50 = pd.Series(D['E50C'], index=IDX).iloc[tS:]; e50 = e50 / e50.iloc[0] * 1e6
    dc = dict(t_start=str(IDX[tS].date()), end=str(IDX[-1].date()), T=int(D['C'].shape[0]), N=int(D['C'].shape[1]),
              inst_first=D['inst_first'], per_first=D['per_first'], fulldelivery_first=D['fd_first'],
              universe_mean_after_start=float(SG['U'][tS:].sum(1).mean()), info=D.get('info', {}),
              events_total=int(len(D['EV'])), events_by_year=D['EV'].assign(yr=IDX[D['EV']['s'].to_numpy()].year).groupby('yr').size().to_dict(),
              signals_after_start={k: int(SG[k][0][tS:].sum()) for k in 'ETFV'},
              signal_days_after_start={k: int(SG[k][0][tS:].any(1).sum()) for k in 'ETFV'})
    dc['events_by_year'] = {int(k): int(v) for k, v in dc['events_by_year'].items()}
    log('資料檢查', json.dumps(dc, ensure_ascii=False, default=str))
    res = dict(meta=dict(mode=mode, n_trials=N_TRIALS, start=time.strftime('%Y-%m-%d %H:%M:%S'), prm=S.PRM, cells=S.CELLS,
                         rules=dict(min_train_trades=MIN_TRAIN_TRADES, mdd_tol_pp=MDD_TOL_PP, top10_max=TOP10_MAX, dsr_min=DSR_MIN)),
               data_check=dc, cells={}, cells_x2={})
    navs = {'0050': e50}; trades = []
    e50rep = dict(train=S.win(e50, *S.TRAIN, N_TRIALS), valid=S.win(e50, *S.VALID, N_TRIALS), full=S.win(e50, *S.FULL, N_TRIALS),
                  bears=S.bears(e50), yearly=S.yearly(e50))
    res['e0050'] = e50rep
    for name, (sk, H, stop) in S.CELLS.items():
        sig, rank = SG[sk]
        for cost in ('strict', 'x2'):
            nav, lg, st = S.simulate(D, sig, rank, H, stop, capital=1e6, cost=cost, t_start=tS)
            rep = S.cell_report(nav, lg, st, e50, N_TRIALS)
            if cost == 'strict':
                res['cells'][name] = rep; navs[name] = nav
                if len(lg):
                    trades.append(lg.drop(columns=['j']).assign(cell=name))
            else:
                res['cells_x2'][name] = rep; navs[name + '_x2'] = nav
            log(f"{name:6s} {cost:6s} 訓練 {rep['train']['CAGR']*100:7.2f}% SR {rep['train']['sharpe']:.3f} 筆 {rep['trades']['train'].get('n',0):4d} | "
                f"驗證 {rep['valid']['CAGR']*100:7.2f}% MDD {rep['valid']['maxDD']*100:7.2f}% SR {rep['valid']['sharpe']:.3f} | 全期 {rep['full']['CAGR']*100:7.2f}%")
    # ---------------- 選格（只看訓練段）
    elig = {k: v for k, v in res['cells'].items() if v['trades']['train'].get('n', 0) >= MIN_TRAIN_TRADES}
    res['selection'] = dict(eligible=sorted(elig), train_sharpe={k: v['train']['sharpe'] for k, v in res['cells'].items()},
                            train_trades={k: v['trades']['train'].get('n', 0) for k, v in res['cells'].items()})
    if not elig:
        res['selection']['chosen'] = None
        res['verdict'] = dict(result='不通過', reason='訓練段沒有交易數 ≥ 60 的格')
    else:
        ch = sorted(elig, key=lambda k: (-elig[k]['train']['sharpe'], -elig[k]['train']['CAGR']))[0]
        res['selection']['chosen'] = ch
        r, r2 = res['cells'][ch], res['cells_x2'][ch]
        k1 = r['valid']['CAGR'] > e50rep['valid']['CAGR']
        k2 = r2['valid']['CAGR'] - e50rep['valid']['CAGR'] > 0
        k3 = r['valid']['maxDD'] * 100 >= e50rep['valid']['maxDD'] * 100 - MDD_TOL_PP
        k4 = r['valid']['dsr'] >= DSR_MIN
        tv = r['trades']['valid']
        k5 = bool(tv.get('n', 0) > 0 and tv['total_pnl'] > 0 and tv['top10_share'] <= TOP10_MAX)
        ks = dict(K1_valid_CAGR_gt_0050=bool(k1), K2_x2_valid_excess_gt_0=bool(k2), K3_valid_MDD_within_5pp=bool(k3), K4_DSR_ge_0_95=bool(k4), K5_top10_share_le_50pct=k5)
        res['verdict'] = dict(result='通過' if all(ks.values()) else '不通過', checks=ks,
                              numbers=dict(valid_CAGR=r['valid']['CAGR'], e50_valid_CAGR=e50rep['valid']['CAGR'], x2_valid_CAGR=r2['valid']['CAGR'],
                                           valid_MDD=r['valid']['maxDD'], e50_valid_MDD=e50rep['valid']['maxDD'], dsr=r['valid']['dsr'],
                                           top10_share=tv.get('top10_share'), valid_total_pnl=tv.get('total_pnl')))
        sig, rank = SG[S.CELLS[ch][0]]
        nav10, lg10, st10 = S.simulate(D, sig, rank, S.CELLS[ch][1], S.CELLS[ch][2], capital=1e7, cost='strict', t_start=tS)
        res['chosen_1000wan'] = S.cell_report(nav10, lg10, st10, e50, N_TRIALS); navs[ch + '_1000wan'] = nav10
        log('選中', ch, '判定', res['verdict']['result'], json.dumps(ks, ensure_ascii=False))
    # ---------------- 與 SURGE（描述）
    sg = surge.reindex(IDX[tS:]).dropna()
    navs['SURGE_v3'] = sg
    rs = sg.pct_change()
    desc = {}
    for name in S.CELLS:
        rc = navs[name].pct_change()
        dd = {}
        for lab, (a, b) in (('full', S.FULL), ('valid', S.VALID), ('train', S.TRAIN)):
            m = (rc.index >= pd.Period(a, 'M').to_timestamp()) & (rc.index <= pd.Period(b, 'M').to_timestamp(how='end'))
            x = pd.concat([rc[m], rs.reindex(rc.index)[m]], axis=1).dropna()
            dd[lab] = float(x.corr().iloc[0, 1]) if len(x) > 20 else None
        desc[name] = dict(corr_daily=dd)
    ch = res['selection'].get('chosen')
    if ch:
        rc = navs[ch].pct_change(); x = pd.concat([rc, rs.reindex(rc.index)], axis=1).dropna()
        combo = (1 + 0.5 * x.iloc[:, 0] + 0.5 * x.iloc[:, 1]).cumprod() * 1e6
        combo = pd.concat([pd.Series([1e6], index=[navs[ch].index[0]]), combo])
        navs['COMBO_50_50'] = combo
        sgn = pd.concat([pd.Series([1e6], index=[navs[ch].index[0]]), (1 + x.iloc[:, 1]).cumprod() * 1e6])
        res['surge_combo'] = dict(note='每日再平衡 50% 選中格＋50% SURGE v3 基底（只描述，不改 SURGE）',
                                  combo=dict(full=S.win(combo, *S.FULL, N_TRIALS), valid=S.win(combo, *S.VALID, N_TRIALS), bears=S.bears(combo)),
                                  surge=dict(full=S.win(sgn, *S.FULL, N_TRIALS), valid=S.win(sgn, *S.VALID, N_TRIALS), bears=S.bears(sgn)))
    res['surge_corr'] = desc
    res['meta']['runtime_s'] = round(time.time() - t0, 1)
    res['meta']['maxrss_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    (out / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o)))
    nv = pd.DataFrame(navs); nv.index.name = 'date'
    nv.round(2).to_csv(out / 'nav_main.csv.gz')
    if trades:
        pd.concat(trades, ignore_index=True).to_csv(out / 'trades_main.csv.gz', index=False)
    log('完成', res['meta']['runtime_s'], 's；峰值記憶體 MB', res['meta']['maxrss_mb'])
    logf.close()


if __name__ == '__main__':
    main()
