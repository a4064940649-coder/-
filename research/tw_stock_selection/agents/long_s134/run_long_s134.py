#!/usr/bin/env python3
"""LONG-S134 主程式。python3 -I -B run_long_s134.py {check|run}
check → check.json（自我檢查、資料覆蓋；不算任何開關格的績效）
run   → results.json、nav_frozen.csv.gz、nav_cells_v3.csv.gz（results.json 已存在就拒跑；只跑一次）"""
import sys, json, hashlib, datetime, math
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import longs134lib as X
L, LB = X.L, X.LB
TW = HERE.parents[1]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def gate():
    reg = (HERE / 'PREREG.sha256').read_text().split()[0]
    assert reg == sha(HERE / 'PREREG.txt'), 'PREREG.txt 與 PREREG.sha256 不符'
    txt = (HERE / 'PREREG.txt').read_text(encoding='utf-8')
    refs = {'../s134_market_switch/s134lib.py': X.AG / 's134_market_switch/s134lib.py',
            '../long_base_v3/longlib.py': X.AG / 'long_base_v3/longlib.py',
            '../long_base_v3/base_daily_v3.csv.gz': X.AG / 'long_base_v3/base_daily_v3.csv.gz',
            '../long_base_v3/base_daily_v3_x2.csv.gz': X.AG / 'long_base_v3/base_daily_v3_x2.csv.gz',
            '../long_base_v3/base_daily_v2.csv.gz': X.AG / 'long_base_v3/base_daily_v2.csv.gz',
            '../long_base_v3/base_daily_v2_x2.csv.gz': X.AG / 'long_base_v3/base_daily_v2_x2.csv.gz',
            '../s135_hedge_switch/s135lib.py': X.AG / 's135_hedge_switch/s135lib.py',
            'daily_summary': L.DSUM, 'SOX': L.SOX, 'alignment': L.ALIGN, 'taiex': L.TAIEX}
    for k, p in refs.items():
        assert sha(p) in txt, f'sha256 不符：{k}'
    if (HERE / 'CODE.sha256').exists():
        for line in (HERE / 'CODE.sha256').read_text().splitlines():
            h, f = line.split()
            assert sha(HERE / f) == h, f'程式已改：{f}'


def bases():
    return {('v3', 'strict'): LB.load_base('v3', 'strict'), ('v3', 'x2'): LB.load_base('v3', 'x2'),
            ('v2', 'strict'): LB.load_base('v2', 'strict'), ('v2', 'x2'): LB.load_base('v2', 'x2')}


def check():
    gate()
    B = bases()
    b = B[('v3', 'strict')]
    for k, v in B.items():
        assert v.index.equals(b.index)
    out = dict(n_days=len(b), first=str(b.index[0].date()), last=str(b.index[-1].date()), cut=str(X.cut_date(b).date()),
               e50O_eq_e50C_pre_cut=float((b['e50O'] == b['e50C'])[b.index < X.cut_date(b)].mean()),
               n_exec_days=int(b['exec_day'].sum()))
    # 自我檢查 1：全期開盤模式 = s134lib.overlay（隨機訊號、M 與 D 都比）
    rng = np.random.default_rng(1)
    rk = pd.Series((rng.random(len(b)) < 0.3).astype(float), index=b.index)
    for mode, disc in (('M', 0.5), ('M', 0.0), ('D', 0.0)):
        a = X.overlay(b, rk, mode, disc)
        o = L.overlay(b, rk, mode, disc, X.START, X.END)
        out[f'selfcheck_open_vs_s134lib_{mode}{disc}'] = float((a['ret'] - o['ret']).abs().max())
        assert out[f'selfcheck_open_vs_s134lib_{mode}{disc}'] < 1e-12
    # 自我檢查 2：永不減碼（主口徑）= 原版日報酬；永遠全轉 = 0050 日報酬（第一天後）
    xc = X.exec_close_flags(b, 'close_pre2015')
    a = X.overlay(b, pd.Series(0.0, index=b.index), 'M', 0.0, exec_close=xc)
    out['selfcheck_never_switch_vs_base'] = float((a['ret'] - b['navC'].pct_change().loc[a['ret'].index]).abs().max())
    a = X.overlay(b, pd.Series(1.0, index=b.index), 'D', 0.0, exec_close=xc)
    out['selfcheck_always_0050_vs_e50_after_day1'] = float((a['ret'].iloc[1:] - b['e50C'].pct_change().loc[a['ret'].index[1:]]).abs().max())
    # 收盤模式下第一天的成本：stockfrac[2008-01-03]
    out['close_mode_day1_cost'] = a['cost_sum']
    # 訊號覆蓋
    cov = {}
    for nm in L.SIGNALS:
        s = L.build_signal(nm, b.index)
        cov[nm] = dict(nan=int(s.isna().sum()), risk_frac_full=float(s.mean()))
    out['signals'] = cov
    # E1 代理覆蓋
    _, info = X.tx_proxy_base(b)
    out['tx_proxy'] = info
    out['n_cells'] = len(L.grid()); out['n_trials'] = X.N_TRIALS
    json.dump(out, open(HERE / 'check.json', 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


def rep_of(nav, bench, n=X.N_TRIALS):
    return LB.report(nav, n, bench=bench)


def summarize(o):
    return dict(n_switch=o['n_switch'], cost_sum=o['cost_sum'], risk_frac=o['risk_frac'], mean_w=o['mean_w'])


def judges(rep, rb):
    tv = rep['train_valid']; tb = rb['train_valid']
    s = rep['seg']; sb = rb['seg']
    T = X.judge(tv['訓練_2008-01～2018-12'], tb['訓練_2008-01～2018-12'])
    J = X.judge(tv['驗證_2019-01～2026-10'], tb['驗證_2019-01～2026-10'])
    J['dsr'] = bool(tv['驗證_2019-01～2026-10']['dsr'] > 0.95)
    K = X.judge(s['2008-01～2015-06'], sb['2008-01～2015-06'])
    F = X.judge(s['全期'], sb['全期'])
    return dict(train_T=T, valid_J=J, unseen_2008_2015H1_K=K, full=F,
                passed=bool(all(T.values()) and all(J.values())), train_gate=bool(all(T.values())))


def run():
    gate()
    if (HERE / 'results.json').exists():
        sys.exit('results.json 已存在：只跑一次，拒跑')
    B = bases()
    b = B[('v3', 'strict')]
    idx = b.index
    xc = X.exec_close_flags(b, 'close_pre2015')
    sig = {nm: L.build_signal(nm, idx) for nm in L.SIGNALS}
    bench = {k: LB.base_nav(*k) for k in B}
    rb = {k: LB.report(bench[k], X.N_TRIALS) for k in B}
    e50 = LB.e50_nav('v3')
    res = dict(stage='run', time=datetime.datetime.utcnow().isoformat() + 'Z', n_trials=X.N_TRIALS, sr_var_ann=0.25,
               prereg_sha=sha(HERE / 'PREREG.txt'), cut=str(X.cut_date(b).date()),
               base={f'{k[0]}_{k[1]}': LB.brief(v) for k, v in rb.items()}, e0050=LB.brief(LB.report(e50, X.N_TRIALS)))
    res['base_full'] = {f'{k[0]}_{k[1]}': {kk: vv for kk, vv in v.items() if kk in ('seg', 'train_valid', 'bears')} for k, v in rb.items()}

    # ---- 33 格（v3 嚴成本、主口徑）
    cells = {}; navs = {}
    for c in L.grid():
        o = X.overlay(b, sig[c['sig']], c['mode'], c['disc'], exec_close=xc)
        nav = X.nav_of(o['ret'], b)
        rep = rep_of(nav, bench[('v3', 'strict')])
        cells[c['cell']] = dict(**LB.brief(rep), **summarize(o), judge=judges(rep, rb[('v3', 'strict')]))
        navs[c['cell']] = nav
        print(c['cell'], round(rep['train_valid']['訓練_2008-01～2018-12']['CAGR'] * 100, 2), round(rep['train_valid']['訓練_2008-01～2018-12']['maxDD'] * 100, 2), flush=True)
    res['cells_v3'] = cells
    res['cells_train_gate_pass'] = [k for k, v in cells.items() if v['judge']['train_gate']]
    res['cells_all_pass'] = [k for k, v in cells.items() if v['judge']['passed']]

    # ---- 凍結格：主口徑＋敏感度
    F = X.FROZEN; fsig = sig['PCR_q20']
    fr = {}; fnav = {}
    def do(tag, base_df, bkey, cost_mult=1.0, exec_close=xc, orig=False):
        if orig:
            o = L.overlay(base_df, fsig, 'M', 0.0, X.START, X.END, cost_mult=cost_mult)
        else:
            o = X.overlay(base_df, fsig, 'M', 0.0, cost_mult=cost_mult, exec_close=exec_close)
        nav = X.nav_of(o['ret'], base_df)
        rep = rep_of(nav, bench[bkey])
        fr[tag] = dict(base=f'{bkey[0]}_{bkey[1]}', report=rep, **summarize(o), judge=judges(rep, rb[bkey]))
        fnav[tag] = nav
        fnav[tag + '_w'] = o['w']
        return o
    o_main = do('main_v3_strict', b, ('v3', 'strict'))
    do('v3_x2', B[('v3', 'x2')], ('v3', 'x2'), cost_mult=2.0, exec_close=X.exec_close_flags(B[('v3', 'x2')], 'close_pre2015'))
    do('v3_cost0', b, ('v3', 'strict'), cost_mult=0.0)
    do('v2_strict', B[('v2', 'strict')], ('v2', 'strict'), exec_close=X.exec_close_flags(B[('v2', 'strict')], 'close_pre2015'))
    do('v2_x2', B[('v2', 'x2')], ('v2', 'x2'), cost_mult=2.0, exec_close=X.exec_close_flags(B[('v2', 'x2')], 'close_pre2015'))
    btx, txinfo = X.tx_proxy_base(b)
    do('E1_tx_open_v3', btx, ('v3', 'strict'), exec_close=X.exec_close_flags(btx, 'open'))
    do('E2_orig_code_v3', b, ('v3', 'strict'), orig=True)
    res['tx_proxy_info'] = txinfo
    tvm = fr['main_v3_strict']['report']['train_valid']['驗證_2019-01～2026-10']
    res['frozen_dsr_var004_valid'] = LB.dsr(tvm['sharpe'], tvm['n_days'], X.N_TRIALS, tvm['skew'], tvm['kurt'], 0.04)
    res['frozen'] = fr

    # ---- B4 同平均曝險
    wbar = o_main['mean_w']
    o4 = X.overlay(b, pd.Series(1.0, index=idx), 'M', wbar, exec_close=xc)
    nav4 = X.nav_of(o4['ret'], b)
    res['B4_static'] = dict(wbar=wbar, **LB.brief(rep_of(nav4, bench[('v3', 'strict')])), **summarize(o4))

    # ---- B3 任意日同抱法
    keys = [('訓練', '2008-01', '2018-12'), ('驗證', '2019-01', '2026-10'), ('全期', '2008-01', '2026-10'), ('2008-2015H1', '2008-01', '2015-06')]
    pl = {k[0]: [] for k in keys}
    for r in X.placebo_M(b, fsig, 0.0, xc):
        nav = X.nav_of(r, b)
        for nm, a, z in keys:
            w = LB.window(nav, a, z)
            pl[nm].append((w['CAGR'], w['maxDD'], w['calmar']))
    b3 = {}
    for nm, a, z in keys:
        arr = np.array(pl[nm]); w = LB.window(fnav['main_v3_strict'], a, z)
        me = (w['CAGR'], w['maxDD'], w['calmar'])
        b3[nm] = dict(median=dict(CAGR=float(np.median(arr[:, 0])), maxDD=float(np.median(arr[:, 1])), calmar=float(np.median(arr[:, 2]))),
                      frozen_pctile=dict(CAGR=float((arr[:, 0] < me[0]).mean()), maxDD=float((arr[:, 1] < me[1]).mean()), calmar=float((arr[:, 2] < me[2]).mean())))
    res['B3_placebo'] = dict(n=500, seed=134, windows=b3)

    # ---- 對帳：原寫法在原期間重新起跑（v3 基底、全程開盤）
    rec = {}
    for nm, (a, z) in dict(train=('2015-07-01', '2021-12-31'), valid=('2022-01-01', '2026-10-31')).items():
        bb = b.loc[:z]
        rs = bb['navC'].pct_change().loc[a:z].dropna()
        rec[nm] = dict(base=L.metrics(rs), frozen=L.metrics(L.overlay(b, fsig, 'M', 0.0, a, z)['ret']))
        if nm == 'train':
            rec['train_cells'] = {c['cell']: L.metrics(L.overlay(b, sig[c['sig']], c['mode'], c['disc'], a, z)['ret']) for c in L.grid()}
    rec['valid']['frozen']['dsr'] = L.dsr(rec['valid']['frozen']['sharpe'], rec['valid']['frozen']['n_days'], 4133,
                                         rec['valid']['frozen']['skew'], rec['valid']['frozen']['kurt'])
    res['reconcile_restart_v3'] = rec

    # ---- 寫檔
    json.dump(res, open(HERE / 'results.json', 'w'), ensure_ascii=False, indent=1, default=float)
    df = pd.DataFrame({'base_v3_strict': bench[('v3', 'strict')], 'base_v3_x2': bench[('v3', 'x2')], 'base_v2_strict': bench[('v2', 'strict')],
                       'base_v2_x2': bench[('v2', 'x2')], 'e0050': e50})
    for k, v in fnav.items():
        df[k] = v
    df['risk_PCR_q20'] = fsig.reindex(df.index)
    df['exec_day'] = b['exec_day']; df['exec_close_main'] = xc
    df.index.name = 'date'
    df.to_csv(HERE / 'nav_frozen.csv.gz', float_format='%.10g')
    dc = pd.DataFrame(navs); dc['base_v3_strict'] = bench[('v3', 'strict')]; dc.index.name = 'date'
    dc.to_csv(HERE / 'nav_cells_v3.csv.gz', float_format='%.10g')
    print('done')


if __name__ == '__main__':
    {'check': check, 'run': run}[sys.argv[1]]()
