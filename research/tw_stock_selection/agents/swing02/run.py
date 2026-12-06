#!/usr/bin/env python3
"""SWING-02 正式執行（只跑一次）與合成資料乾跑共用同一支程式。一律 python3 -I -B。
  python3 -I -B run.py --synthetic <輸出資料夾>   合成資料乾跑（不讀任何真實價格／財報／籌碼）
  python3 -I -B run.py --real                      正式執行：先核對 PREREG.sha256、CODE.sha256；results.json 已存在就拒跑；輸出寫本資料夾
run_log.txt 一律追加（D5）。輸出：results.json、nav_main.csv.gz、trades_main.csv.gz、run_log.txt"""
import sys, json, time, hashlib, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import swinglib as S  # noqa: E402  （swing02/ 的修改版）

N_TRIALS = 4509            # PREREG 第九節：寫 PREREG 當下 trial_ledger.csv 末列（LONG-S49）累計 4503 ＋ 本題 6（5 主格＋1 描述性閒置現金）
MIN_TRAIN_TRADES = 60
MDD_TOL_PP = 5.0
TOP10_MAX = 0.50
DSR_MIN = 0.95
BASE_H, BASE_STOP = 40, 0.15     # 對照基底＝SWING-01 E_M40 規則（不續抱），用以重現與 D4 對照；不是新試驗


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
    """D4：驗證段進場交易依 by（'pnl' 新台幣／'ret' 報酬率）取前 k 大贏家，於原持有期間 [進場日, 出場日] 全程禁買（訊號日 t 遮罩＝t+1 不買）。"""
    v = lg[lg['ent_date'] >= pd.Timestamp('2019-01-01')].sort_values(by, ascending=False).head(k)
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
    logf = open(out / 'run_log.txt', 'a')

    def log(*a):
        s = ' '.join(str(x) for x in a)
        print(s, flush=True); logf.write(s + '\n'); logf.flush()

    log('=' * 20, 'SWING-02', mode, time.strftime('%Y-%m-%d %H:%M:%S'))
    D = S.load_real2() if mode == '--real' else S.make_synth()
    surge = S.load_surge() if mode == '--real' else S.synth_surge(D['IDX'])
    log('資料載入完成', round(time.time() - t0, 1), 's；T,N =', D['C'].shape, '；RSS MB', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
    IDX = D['IDX']
    U = S.universe(D)
    tS = int(np.searchsorted(IDX.values, np.datetime64(S.T_START), side='left'))
    assert IDX[tS] == S.T_START or mode != '--real'
    e50 = pd.Series(D['E50C'], index=IDX).iloc[tS:]; e50 = e50 / e50.iloc[0] * 1e6
    SIG = {}
    for name, (opc, inc, H, stop) in S.CELLS2.items():
        SIG[name] = S.sig_E2(D, U, op_confirm=opc, inst_confirm=inc)
    s_after = {k: int(v[0][tS:].sum()) for k, v in SIG.items()}
    s_train = {k: int(v[0][tS:int(np.searchsorted(IDX.values, np.datetime64('2019-01-01')))].sum()) for k, v in SIG.items()}
    dc = dict(t_start=str(IDX[tS].date()), end=str(IDX[-1].date()), T=int(D['C'].shape[0]), N=int(D['C'].shape[1]), inst_first=D['inst_first'],
              fulldelivery_first=D['fd_first'], universe_mean_after_start=float(U[tS:].sum(1).mean()), info=D.get('info', {}),
              events_total=int(len(D['EV'])), events_opi_both=int(np.isfinite(D['EV']['opi_s'].to_numpy(float) - D['EV']['opi_q4'].to_numpy(float)).sum()),
              signal_info={k: v[2] for k, v in SIG.items()}, signals_after_start=s_after, signals_train=s_train)
    log('資料檢查', json.dumps(dc, ensure_ascii=False, default=str))
    res = dict(meta=dict(mode=mode, n_trials=N_TRIALS, start=time.strftime('%Y-%m-%d %H:%M:%S'), prm=S.PRM, cells=S.CELLS2,
                         rules=dict(min_train_trades=MIN_TRAIN_TRADES, mdd_tol_pp=MDD_TOL_PP, top10_max=TOP10_MAX, dsr_min=DSR_MIN, k5_basis='新台幣損益')),
               data_check=dc, cells={}, cells_x2={})
    navs = {'0050': e50}; trades = []; LG = {}
    e50rep = dict(train=S.win(e50, *S.TRAIN, N_TRIALS), valid=S.win(e50, *S.VALID, N_TRIALS), full=S.win(e50, *S.FULL, N_TRIALS),
                  bears=S.bears(e50), yearly=S.yearly(e50))
    res['e0050'] = e50rep
    for name, (opc, inc, H, stop) in S.CELLS2.items():
        sig, rank, _ = SIG[name]
        for cost in ('strict', 'x2'):
            nav, lg, st = S.simulate(D, sig, rank, H, stop, capital=1e6, cost=cost, t_start=tS, idle='e50', extend=True)
            rep = S.cell_report(nav, lg, st, e50, N_TRIALS)
            if cost == 'strict':
                res['cells'][name] = rep; navs[name] = nav; LG[name] = lg
                if len(lg):
                    trades.append(lg.drop(columns=['j']).assign(cell=name))
            else:
                res['cells_x2'][name] = rep; navs[name + '_x2'] = nav
            log(f"{name:7s} {cost:6s} 訓練 {rep['train']['CAGR']*100:7.2f}% SR {rep['train']['sharpe']:.3f} 筆 {rep['trades']['train'].get('n',0):4d} | "
                f"驗證 {rep['valid']['CAGR']*100:7.2f}% MDD {rep['valid']['maxDD']*100:7.2f}% SR {rep['valid']['sharpe']:.3f} | 全期 {rep['full']['CAGR']*100:7.2f}%")
    # ---------------- 選格（只看訓練段）
    elig = {k: v for k, v in res['cells'].items() if v['trades']['train'].get('n', 0) >= MIN_TRAIN_TRADES}
    res['selection'] = dict(eligible=sorted(elig), train_sharpe={k: v['train']['sharpe'] for k, v in res['cells'].items()},
                            train_trades={k: v['trades']['train'].get('n', 0) for k, v in res['cells'].items()})
    ch = None
    if not elig:
        res['selection']['chosen'] = None
        res['verdict'] = dict(result='不通過（非盲測）', reason='訓練段沒有交易數 ≥ 60 的格')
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
        res['verdict'] = dict(result=('通過' if all(ks.values()) else '不通過') + '（非盲測）', checks=ks,
                              numbers=dict(valid_CAGR=r['valid']['CAGR'], e50_valid_CAGR=e50rep['valid']['CAGR'], x2_valid_CAGR=r2['valid']['CAGR'],
                                           valid_MDD=r['valid']['maxDD'], e50_valid_MDD=e50rep['valid']['maxDD'], dsr=r['valid']['dsr'],
                                           top10_share_NTD=tv.get('top10_share'), top10_share_ret=tv.get('top10_share_ret'), valid_total_pnl=tv.get('total_pnl')))
        log('選中', ch, '判定', res['verdict']['result'], json.dumps(ks, ensure_ascii=False))
        opc, inc, H, stop = S.CELLS2[ch]
        sig, rank, _ = SIG[ch]
        # 1,000 萬容量
        nav10, lg10, st10 = S.simulate(D, sig, rank, H, stop, capital=1e7, cost='strict', t_start=tS, idle='e50', extend=True)
        res['chosen_1000wan'] = S.cell_report(nav10, lg10, st10, e50, N_TRIALS); navs[ch + '_1000wan'] = nav10
        # 描述性對照：閒置放現金（計入試驗數，不進判定）
        navc, lgc, stc = S.simulate(D, sig, rank, H, stop, capital=1e6, cost='strict', t_start=tS, idle='cash', extend=True)
        res['chosen_idle_cash'] = S.cell_report(navc, lgc, stc, e50, N_TRIALS); navs[ch + '_cash'] = navc
        if len(lgc):
            trades.append(lgc.drop(columns=['j']).assign(cell=ch + '_cash'))
        res['chosen_idle_cash']['corr_0050'] = corr_windows(navc, e50)
        log(f"閒置現金 {ch}: 訓練 {res['chosen_idle_cash']['train']['CAGR']*100:.2f}% 驗證 {res['chosen_idle_cash']['valid']['CAGR']*100:.2f}% "
            f"MDD {res['chosen_idle_cash']['valid']['maxDD']*100:.2f}% 平均股票部位 {stc['avg_stockfrac']:.3f}")
        # D4：引擎實跑禁買前 5／10 大贏家（選中格與對照基底）
        d4 = {}
        sB, rB, _ = S.sig_E2(D, U)
        navB, lgB, stB = S.simulate(D, sB, rB, BASE_H, BASE_STOP, capital=1e6, cost='strict', t_start=tS)
        res['base_E_M40_swing01_rule'] = S.cell_report(navB, lgB, stB, e50, N_TRIALS); navs['BASE_E_M40'] = navB
        log(f"對照基底（SWING-01 E_M40 規則重現）驗證 {res['base_E_M40_swing01_rule']['valid']['CAGR']*100:.4f}% 全期 {res['base_E_M40_swing01_rule']['full']['CAGR']*100:.4f}%")
        for lab, (sg_, rk_, HH, sp, ext, lg_) in (('chosen', (sig, rank, H, stop, True, LG[ch])), ('base', (sB, rB, BASE_H, BASE_STOP, False, lgB))):
            for by in ('pnl', 'ret'):
                for k in (5, 10):
                    M, lst = ban_mask(D, lg_, k, by)
                    nv, lgx, stx = S.simulate(D, sg_, rk_, HH, sp, capital=1e6, cost='strict', t_start=tS, idle='e50', extend=ext, ban=M)
                    w = S.win(nv, *S.VALID, N_TRIALS); f = S.win(nv, *S.FULL, N_TRIALS)
                    d4[f'{lab}_ban_top{k}_{by}'] = dict(valid_CAGR=w['CAGR'], valid_maxDD=w['maxDD'], full_CAGR=f['CAGR'], banned=lst, n_buy=stx['n_buy'])
                    navs[f'D4_{lab}_top{k}_{by}'] = nv
                    log(f"D4 {lab} 禁買前{k}（{by}）驗證 {w['CAGR']*100:.2f}% 全期 {f['CAGR']*100:.2f}%")
        res['D4'] = d4
    # ---------------- 與 SURGE（描述）
    sg = surge.reindex(IDX[tS:]).dropna()
    navs['SURGE_v3'] = sg
    res['surge_corr'] = {k: corr_windows(navs[k], sg) for k in list(S.CELLS2) + ([ch + '_cash'] if ch else [])}
    res['surge_corr']['0050'] = corr_windows(e50, sg)
    if ch:
        sgn = sg / sg.iloc[0] * 1e6
        res['surge_combo'] = dict(note='每日再平衡 50% 選中格＋50% SURGE v3 基底（只描述，不改 SURGE）', surge=dict(full=S.win(sgn, *S.FULL, N_TRIALS), valid=S.win(sgn, *S.VALID, N_TRIALS), bears=S.bears(sgn)))
        for key in (ch, ch + '_cash'):
            cb = combo5050(navs[key], sg); navs['COMBO_50_50_' + key] = cb
            res['surge_combo'][key] = dict(full=S.win(cb, *S.FULL, N_TRIALS), valid=S.win(cb, *S.VALID, N_TRIALS), train=S.win(cb, *S.TRAIN, N_TRIALS), bears=S.bears(cb))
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
