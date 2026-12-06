#!/usr/bin/env python3
"""NEW-03 正式執行（只跑一次）與合成資料乾跑共用同一支程式。一律 python3 -I -B。
  python3 -I -B run.py --synthetic <輸出資料夾>   合成資料乾跑（不讀任何真實價格／0050／美股／SURGE）
  python3 -I -B run.py --real                      正式執行：先核對 PREREG.sha256、CODE.sha256；results.json 已存在就拒跑；輸出寫本資料夾
run_log.txt 一律追加（D5）。輸出：results.json、nav_main.csv.gz、trades_main.csv.gz、run_log.txt"""
import sys, json, time, hashlib, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import uslib as S  # noqa: E402

N_TRIALS = 4525            # PREREG 第九節：寫 PREREG 當下 trial_ledger.csv 末列（NEW-01）累計 4517 ＋ 本題 8（6 主格＋2 描述格）
MIN_TRAIN_TRADES = 60
MDD_TOL_PP = 5.0
TOP10_MAX = 0.50
DSR_MIN = 0.95
CAP_TEST = (3e7, 1e8)      # 容量描述（同一規則、不同帳戶規模；不是新試驗）


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def corr_windows(a, b):
    ra, rb = a.pct_change(), b.pct_change()
    out = {}
    for lab, (x0, x1) in (('train', S.TRAIN), ('valid', S.VALID), ('full', S.FULL)):
        m = (ra.index >= pd.Period(x0, 'M').to_timestamp()) & (ra.index <= pd.Period(x1, 'M').to_timestamp(how='end'))
        x = pd.concat([ra[m], rb.reindex(ra.index)[m]], axis=1).dropna()
        out[lab] = float(x.corr().iloc[0, 1]) if len(x) > 20 else None
    return out


def combo5050(a, b):
    ra, rb = a.pct_change(), b.pct_change()
    x = pd.concat([ra, rb.reindex(ra.index)], axis=1).dropna()
    c = (1 + 0.5 * x.iloc[:, 0] + 0.5 * x.iloc[:, 1]).cumprod() * 1e6
    return pd.concat([pd.Series([1e6], index=[a.index[0]]), c])


def ban_mask(D, lg, k, by):
    """D4：驗證段（2019-05 起）進場交易依 by（'pnl' 新台幣／'ret' 報酬率）取前 k 大贏家，於原持有期間 [進場日, 出場日] 全程禁買（訊號日 t 遮罩＝t+1 不買）。"""
    v = lg[lg['ent_date'] >= pd.Period(S.VALID[0], 'M').to_timestamp()].sort_values(by, ascending=False).head(k)
    T, N = D['C'].shape
    M = np.zeros((T, N), bool)
    for j, a, b in zip(v['j'], v['ent_t'], v['exit_t']):
        M[max(int(a) - 1, 0):int(b), int(j)] = True
    return M, v[['code', 'ent_date', 'exit_date', 'ret', 'pnl']].assign(ent_date=lambda d: d['ent_date'].astype(str), exit_date=lambda d: d['exit_date'].astype(str)).to_dict('records')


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
    logf = open(out / 'run_log.txt', 'a', encoding='utf-8')

    def log(*a):
        s = ' '.join(str(x) for x in a)
        print(s, flush=True); logf.write(s + '\n'); logf.flush()

    log('=' * 20, 'NEW-03', mode, time.strftime('%Y-%m-%d %H:%M:%S'))
    D = S.load_real() if mode == '--real' else S.make_synth()
    surge = S.load_surge() if mode == '--real' else S.synth_surge(D['IDX'])
    log('資料載入完成', round(time.time() - t0, 1), 's；T,N =', D['C'].shape, '；RSS MB', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
    IDX = D['IDX']
    U = S.universe(D)
    tS = int(np.searchsorted(IDX.values, np.datetime64(S.T_START), side='left'))
    assert IDX[tS] == S.T_START
    e50 = pd.Series(D['E50C'], index=IDX).iloc[tS:]; e50 = e50 / e50.iloc[0] * S.CAPITAL
    # ---------------- 牽動統計（每個美股序列算一次）
    LINK = {}
    for ser in S.US_SER:
        b, c, n = S.link_stats(D, D['US'][ser])
        cp = S.pct_rank_rows(c, U)
        LINK[ser] = (b, cp)
        del c, n
        log(f'牽動統計 {ser} 完成', round(time.time() - t0, 1), 's；RSS MB', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
    SIG = {}
    for name, (ser, K) in S.CELLS.items():
        b, cp = LINK[ser]
        SIG[name] = S.sig_us(D, U, b, cp, D['US'][ser], K)
    tV = int(np.searchsorted(IDX.values, np.datetime64(pd.Period(S.VALID[0], 'M').to_timestamp())))
    dc = dict(t_start=str(IDX[tS].date()), end=str(IDX[-1].date()), T=int(D['C'].shape[0]), N=int(D['C'].shape[1]), fulldelivery_first=D['fd_first'],
              universe_mean_after_start=float(U[tS:].sum(1).mean()), info=D.get('info', {}), us_info=D['US_INFO'],
              signal_info={k: v[2] for k, v in SIG.items()},
              signals_train={k: int(v[0][tS:tV].sum()) for k, v in SIG.items()}, signals_valid={k: int(v[0][tV:].sum()) for k, v in SIG.items()})
    log('資料檢查', json.dumps(dc, ensure_ascii=False, default=str))
    res = dict(meta=dict(mode=mode, n_trials=N_TRIALS, start=time.strftime('%Y-%m-%d %H:%M:%S'), cells=S.CELLS,
                         prm=dict(EST_WIN=S.EST_WIN, EST_MIN=S.EST_MIN, LINK_Q=S.LINK_Q, TOPM=S.TOPM, SLOTS=S.SLOTS, H=S.H_HOLD, stop='無', capital=S.CAPITAL,
                                  LIQ_MIN=S.LIQ_MIN, PX_MIN=S.PX_MIN, CAP_PCT=S.CAP_PCT),
                         rules=dict(min_train_trades=MIN_TRAIN_TRADES, mdd_tol_pp=MDD_TOL_PP, top10_max=TOP10_MAX, dsr_min=DSR_MIN, k5_basis='新台幣損益')),
               data_check=dc, cells={}, cells_x2={})
    navs = {'0050': e50}; trades = []; LG = {}
    res['e0050'] = dict(train=S.win(e50, *S.TRAIN, N_TRIALS), valid=S.win(e50, *S.VALID, N_TRIALS), full=S.win(e50, *S.FULL, N_TRIALS),
                        bears=S.bears(e50), yearly=S.yearly(e50))
    e50rep = res['e0050']
    for name in S.CELLS:
        sig, rank, _ = SIG[name]
        for cost in ('strict', 'x2'):
            nav, lg, st = S.simulate(D, sig, rank, S.H_HOLD, S.STOP_NONE, capital=S.CAPITAL, cost=cost, t_start=tS, idle='e50', extend=True)
            rep = S.cell_report(nav, lg, st, e50, N_TRIALS)
            if cost == 'strict':
                res['cells'][name] = rep; navs[name] = nav; LG[name] = lg
                if len(lg):
                    trades.append(lg.drop(columns=['j']).assign(cell=name))
            else:
                res['cells_x2'][name] = rep; navs[name + '_x2'] = nav
            log(f"{name:8s} {cost:6s} 訓練 {rep['train']['CAGR']*100:7.2f}% SR {rep['train']['sharpe']:.3f} 筆 {rep['trades']['train'].get('n',0):5d} | "
                f"驗證 {rep['valid']['CAGR']*100:7.2f}% MDD {rep['valid']['maxDD']*100:7.2f}% SR {rep['valid']['sharpe']:.3f} | 全期 {rep['full']['CAGR']*100:7.2f}% "
                f"| 周轉 {rep['turnover_per_year']:.2f} 成本/淨值 {rep['cost_pct_nav_per_year']*100:.2f}% 股票部位 {st['avg_stockfrac']:.3f}")
        log(f"   ({round(time.time() - t0, 1)} s)")
    # ---------------- 選格（只看訓練段、嚴成本）
    elig = {k: v for k, v in res['cells'].items() if v['trades']['train'].get('n', 0) >= MIN_TRAIN_TRADES}
    res['selection'] = dict(eligible=sorted(elig), train_sharpe={k: v['train']['sharpe'] for k, v in res['cells'].items()},
                            train_CAGR={k: v['train']['CAGR'] for k, v in res['cells'].items()},
                            train_trades={k: v['trades']['train'].get('n', 0) for k, v in res['cells'].items()})
    ch = None
    if not elig:
        res['selection']['chosen'] = None
        res['verdict'] = dict(result='不通過', reason='訓練段沒有交易數 ≥ 60 的格')
        log('沒有合格格 → 不通過')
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
        ks = dict(K1_valid_CAGR_gt_0050=bool(k1), K2_x2_valid_excess_gt_0=bool(k2), K3_valid_MDD_within_5pp=bool(k3), K4_DSR_ge_0_95=bool(k4), K5_top10_share_NTD_le_50pct=k5)
        res['verdict'] = dict(result='通過' if all(ks.values()) else '不通過', checks=ks,
                              numbers=dict(valid_CAGR=r['valid']['CAGR'], e50_valid_CAGR=e50rep['valid']['CAGR'], x2_valid_CAGR=r2['valid']['CAGR'],
                                           valid_MDD=r['valid']['maxDD'], e50_valid_MDD=e50rep['valid']['maxDD'], dsr=r['valid']['dsr'],
                                           top10_share_NTD=tv.get('top10_share'), top10_share_ret=tv.get('top10_share_ret'), valid_total_pnl=tv.get('total_pnl')))
        log('選中', ch, '判定', res['verdict']['result'], json.dumps(ks, ensure_ascii=False))
        ser, K = S.CELLS[ch]
        sig, rank, _ = SIG[ch]
        b, cp = LINK[ser]
        # 零成本（同規則，只描述）
        navz, lgz, stz = S.simulate(D, sig, rank, S.H_HOLD, S.STOP_NONE, capital=S.CAPITAL, cost='zero', t_start=tS, idle='e50', extend=True)
        res['chosen_zero_cost'] = S.cell_report(navz, lgz, stz, e50, N_TRIALS); navs[ch + '_zero'] = navz
        # 容量（同規則、不同帳戶規模）
        res['capacity'] = {}
        for capx in CAP_TEST:
            nvc, lgc, stc = S.simulate(D, sig, rank, S.H_HOLD, S.STOP_NONE, capital=capx, cost='strict', t_start=tS, idle='e50', extend=True)
            rc = S.cell_report(nvc, lgc, stc, e50 / S.CAPITAL * capx, N_TRIALS)
            res['capacity'][str(int(capx))] = dict(train=rc['train'], valid=rc['valid'], full=rc['full'], engine=rc['engine'])
            log(f"容量 {int(capx):,}：驗證 {rc['valid']['CAGR']*100:.2f}% 全期 {rc['full']['CAGR']*100:.2f}% 受成交值上限 {stc['blk_cap']} 次、平均股票部位 {stc['avg_stockfrac']:.3f}")
        # 描述格 D1：不限美股上漲（mode all）；D2：β＝0 純反轉對照（同股池、同 U_K>0 條件）
        sD1, rD1, iD1 = S.sig_us(D, U, b, cp, D['US'][ser], K, mode='all')
        sD2, rD2, iD2 = S.sig_us(D, U, b, cp, D['US'][ser], K, mode='up', beta_zero=True)
        res['desc_info'] = dict(D1=iD1, D2=iD2)
        for lab, (sg_, rk_) in (('D1_all', (sD1, rD1)), ('D2_beta0', (sD2, rD2))):
            for cost in ('strict', 'x2'):
                nv, lg_, st_ = S.simulate(D, sg_, rk_, S.H_HOLD, S.STOP_NONE, capital=S.CAPITAL, cost=cost, t_start=tS, idle='e50', extend=True)
                rep = S.cell_report(nv, lg_, st_, e50, N_TRIALS)
                key = f'{lab}' + ('' if cost == 'strict' else '_x2')
                res[key] = rep; navs[key] = nv
                if cost == 'strict':
                    LG[lab] = lg_
                    if len(lg_):
                        trades.append(lg_.drop(columns=['j']).assign(cell=lab))
                log(f"{lab} {cost}: 訓練 {rep['train']['CAGR']*100:.2f}% SR {rep['train']['sharpe']:.3f} 驗證 {rep['valid']['CAGR']*100:.2f}% MDD {rep['valid']['maxDD']*100:.2f}% 全期 {rep['full']['CAGR']*100:.2f}%")
        # D4：引擎實跑禁買前 5／10 大贏家（選中格與 D2 純反轉對照）
        d4 = {}
        for lab, (sg_, rk_, lg_) in (('chosen', (sig, rank, LG[ch])), ('D2_beta0', (sD2, rD2, LG['D2_beta0']))):
            for by in ('pnl', 'ret'):
                for k in (5, 10):
                    M, lst = ban_mask(D, lg_, k, by)
                    nv, lgx, stx = S.simulate(D, sg_, rk_, S.H_HOLD, S.STOP_NONE, capital=S.CAPITAL, cost='strict', t_start=tS, idle='e50', extend=True, ban=M)
                    w = S.win(nv, *S.VALID, N_TRIALS); f = S.win(nv, *S.FULL, N_TRIALS)
                    d4[f'{lab}_ban_top{k}_{by}'] = dict(valid_CAGR=w['CAGR'], valid_maxDD=w['maxDD'], full_CAGR=f['CAGR'], banned=lst, n_buy=stx['n_buy'])
                    log(f"D4 {lab} 禁買前{k}（{by}）驗證 {w['CAGR']*100:.2f}% 全期 {f['CAGR']*100:.2f}%")
        res['D4'] = d4
    # ---------------- 相關（描述）
    sg = surge.reindex(IDX[tS:]).dropna()
    navs['SURGE_v3'] = sg
    keys = list(S.CELLS) + (['D1_all', 'D2_beta0'] if ch else [])
    res['surge_corr'] = {k: corr_windows(navs[k], sg) for k in keys}
    res['surge_corr']['0050'] = corr_windows(e50, sg)
    res['e50_corr'] = {k: corr_windows(navs[k], e50) for k in keys}
    if ch:
        sgn = sg / sg.iloc[0] * 1e6
        res['surge_alone'] = dict(train=S.win(sgn, *S.TRAIN, N_TRIALS), full=S.win(sgn, *S.FULL, N_TRIALS), valid=S.win(sgn, *S.VALID, N_TRIALS), bears=S.bears(sgn))
        cb = combo5050(navs[ch], sg); navs['COMBO_50_50_' + ch] = cb
        res['surge_combo'] = dict(note='每日再平衡 50% 選中格＋50% SURGE v3 基底（只描述，不改 SURGE）',
                                  full=S.win(cb, *S.FULL, N_TRIALS), valid=S.win(cb, *S.VALID, N_TRIALS), train=S.win(cb, *S.TRAIN, N_TRIALS), bears=S.bears(cb))
        # 超額報酬（選中格 − 0050）日報酬與 SURGE 超額（SURGE − 0050）的相關（描述：去掉共同的 0050 部分）
        ex1 = navs[ch].pct_change() - e50.pct_change(); ex2 = sg.pct_change() - e50.reindex(sg.index).pct_change()
        x = pd.concat([ex1, ex2], axis=1).dropna()
        res['excess_corr_vs_surge_excess_full'] = float(x.corr().iloc[0, 1])
    res['meta']['runtime_s'] = round(time.time() - t0, 1)
    res['meta']['maxrss_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    (out / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o)), encoding='utf-8')
    nv = pd.DataFrame(navs); nv.index.name = 'date'
    nv.round(2).to_csv(out / 'nav_main.csv.gz')
    if trades:
        pd.concat(trades, ignore_index=True).to_csv(out / 'trades_main.csv.gz', index=False)
    log('完成', res['meta']['runtime_s'], 's；峰值記憶體 MB', res['meta']['maxrss_mb'])
    logf.close()


if __name__ == '__main__':
    main()
