#!/usr/bin/env python3
"""LONG-S53 主程式。python3 -I -B run_long_s53.py {check|run}
check → check.json（自我檢查、參數核對、σ̂ 代理校準；不算任何格的績效）
run   → results.json、nav_long_s53.csv.gz（results.json 已存在就拒跑；只跑一次）"""
import sys, json, hashlib, datetime, re
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import longs53lib as X
LB, K = X.LB, X.K
AG = X.AG
S53 = AG / 's53_vol_managed_sizing'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


REFS = {'../long_base_v3/longlib.py': AG / 'long_base_v3/longlib.py',
        '../long_base_v3/base_daily_v3.csv.gz': AG / 'long_base_v3/base_daily_v3.csv.gz',
        '../long_base_v3/base_daily_v3_x2.csv.gz': AG / 'long_base_v3/base_daily_v3_x2.csv.gz',
        '../long_base_v3/base_daily_v2.csv.gz': AG / 'long_base_v3/base_daily_v2.csv.gz',
        '../long_base_v3/base_daily_v2_x2.csv.gz': AG / 'long_base_v3/base_daily_v2_x2.csv.gz',
        '../long_base_v3/s139_on_v3.json': AG / 'long_base_v3/s139_on_v3.json',
        '../long_s134/longs134lib.py': AG / 'long_s134/longs134lib.py',
        '../s134_market_switch/s134lib.py': AG / 's134_market_switch/s134lib.py',
        '../s135_hedge_switch/s135lib.py': AG / 's135_hedge_switch/s135lib.py',
        '../s53_vol_managed_sizing/s53lib.py': S53 / 's53lib.py',
        '../s53_vol_managed_sizing/SPEC.json': S53 / 'SPEC.json',
        '../s53_vol_managed_sizing/PREREG.json': S53 / 'PREREG.json',
        '../s53_vol_managed_sizing/results.json': S53 / 'results.json'}


def gate():
    assert (HERE / 'PREREG.sha256').read_text().split()[0] == sha(HERE / 'PREREG.txt'), 'PREREG.txt 與 PREREG.sha256 不符'
    txt = (HERE / 'PREREG.txt').read_text(encoding='utf-8')
    for k, p in REFS.items():
        assert sha(p) in txt, f'sha256 不符：{k}'
    for line in (HERE / 'CODE.sha256').read_text().splitlines():
        h, f = line.split()
        assert sha(HERE / f) == h, f'程式已改：{f}'
    # 參數核對：與 S53 原檔逐字相同
    spec = json.loads((S53 / 'SPEC.json').read_text())
    tg = spec['cells']['targets']
    assert tg['60'] == X.TARGETS[60] and tg['120'] == X.TARGETS[120]
    src = (S53 / 's53lib.py').read_text()
    assert 'VT_BASE, VT_LO, VT_HI = 0.7, 0.5, 0.9' in src
    for c, v in X.CELLS.items():
        assert f"'{c}':" in src and re.search(rf"'{c}':\s+dict\(kind='B', win={v['win']}, band={'0.10' if v['band'] == 0.1 else '0.0'}\)", src), c
    assert "min_obs=c['win'] // 3" in src and 'np.sqrt(252.0)' in src


def bases():
    return {('v3', 'strict'): LB.load_base('v3', 'strict'), ('v3', 'x2'): LB.load_base('v3', 'x2'),
            ('v2', 'strict'): LB.load_base('v2', 'strict'), ('v2', 'x2'): LB.load_base('v2', 'x2')}


def xc_of(b, how='close_pre2015'):
    return K.exec_close_flags(b, how)


def check():
    gate()
    B = bases(); b = B[('v3', 'strict')]
    for v in B.values():
        assert v.index.equals(b.index)
    out = dict(n_days=len(b), first=str(b.index[0].date()), last=str(b.index[-1].date()), cut=str(K.cut_date(b).date()),
               n_exec_days=int(b['exec_day'].sum()), n_trials=X.N_TRIALS)
    # 自我檢查 1：force 權重（exec 日 w*=disc、band 0）＝ s134lib／longs134lib.overlay 的 M 格（起跑日不換倉）
    risk = pd.Series(1.0, index=b.index); risk.iloc[1] = 0.0
    for disc in (0.0, 0.5):
        f = np.full(len(b), disc)
        for how in ('open', 'close_pre2015'):
            xc = xc_of(b, how)
            a = X.overlay(b, 120, 0.0, 0.3, force=f, exec_close=xc)
            o = K.overlay(b, risk, 'M', disc, exec_close=xc)
            d = float((a['ret'] - o['ret']).abs().max())
            out[f'selfcheck_force{disc}_{how}_vs_longs134'] = d
            assert d < 1e-12, d
    # 自我檢查 2：sat_w 永遠 0.70（lo=hi=0.7 等價：force w*=1）→ 與原版日報酬相同
    a = X.overlay(b, 120, 0.0, 0.3, force=np.ones(len(b)), exec_close=xc_of(b))
    out['selfcheck_force1_vs_base'] = float((a['ret'] - b['navC'].pct_change().loc[a['ret'].index]).abs().max())
    assert out['selfcheck_force1_vs_base'] < 1e-12
    # σ̂ 代理校準（只看波動，不看報酬）
    cal = {}
    for win in (60, 120):
        s = X.roll_sig(b, win)
        cal[str(win)] = dict(orig_target=X.TARGETS[win], proxy_median_2015_07_on=float(s.loc['2015-07-01':].median()),
                             proxy_median_full=float(s.median()), first_valid=str(s.first_valid_index().date()),
                             first_exec_with_sig=str(s[b['exec_day'] & s.notna()].index[0].date()))
    out['sigma_calibration_v3'] = cal
    sr = X.sret_proxy(b)
    out['sret_proxy'] = dict(n_valid=int(sr.notna().sum()), first_valid=str(sr.first_valid_index().date()))
    json.dump(out, open(HERE / 'check.json', 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


SEGK = {'訓練': ('train_valid', '訓練_2008-01～2018-12'), '驗證': ('train_valid', '驗證_2019-01～2026-10'),
        '2008-01～2015-06': ('seg', '2008-01～2015-06'), '2015-07～2018-12': ('seg', '2015-07～2018-12'), '全期': ('seg', '全期')}


def lbl_all(rep, rb):
    return {k: X.labels(rep[a][bk], rb[a][bk]) for k, (a, bk) in SEGK.items()}


def stats(o):
    return {k: o[k] for k in ('n_trade', 'n_up', 'n_down', 'n_cap', 'cost_sum', 'mean_w', 'max_eff_stock', 'sat_stats')}


def run():
    gate()
    if (HERE / 'results.json').exists():
        sys.exit('results.json 已存在：只跑一次，拒跑')
    B = bases(); b = B[('v3', 'strict')]
    bench = {k: LB.base_nav(*k) for k in B}
    rb = {k: LB.report(bench[k], X.N_TRIALS) for k in B}
    e50 = LB.e50_nav('v3')
    res = dict(stage='run', time=datetime.datetime.utcnow().isoformat() + 'Z', n_trials=X.N_TRIALS, sr_var_ann=0.25, ann_days=245,
               prereg_sha=sha(HERE / 'PREREG.txt'), cut=str(K.cut_date(b).date()), primary=X.PRIMARY,
               base={f'{k[0]}_{k[1]}': LB.brief(v) for k, v in rb.items()}, e0050=LB.brief(LB.report(e50, X.N_TRIALS)))
    res['base_full_v3_strict'] = {kk: rb[('v3', 'strict')][kk] for kk in ('seg', 'train_valid', 'bears')}
    df = pd.DataFrame({'base_v3_strict': bench[('v3', 'strict')], 'base_v3_x2': bench[('v3', 'x2')], 'base_v2_strict': bench[('v2', 'strict')],
                       'base_v2_x2': bench[('v2', 'x2')], 'e0050': e50})

    # ---- 長期目標（敏感度 T_long）：v3 基底全期 σ̂ 中位數（用到全期，前視，只描述）
    tlong = {w: float(X.roll_sig(b, w).median()) for w in (60, 120)}
    res['target_long'] = {str(k): v for k, v in tlong.items()}
    btx, txinfo = K.tx_proxy_base(b)
    res['tx_proxy_info'] = txinfo
    VAR = {  # tag: (base key, base df, cost_mult, exec_close, ymode, target override)
        'main_v3_strict': (('v3', 'strict'), b, 1.0, xc_of(b), 'e50', None),
        'v3_x2': (('v3', 'x2'), B[('v3', 'x2')], 2.0, xc_of(B[('v3', 'x2')]), 'e50', None),
        'v3_cost0': (('v3', 'strict'), b, 0.0, xc_of(b), 'e50', None),
        'v2_strict': (('v2', 'strict'), B[('v2', 'strict')], 1.0, xc_of(B[('v2', 'strict')]), 'e50', None),
        'v2_x2': (('v2', 'x2'), B[('v2', 'x2')], 2.0, xc_of(B[('v2', 'x2')]), 'e50', None),
        'E1_tx_open_v3': (('v3', 'strict'), btx, 1.0, xc_of(btx, 'open'), 'e50', None),
        'E2_open_fallback_v3': (('v3', 'strict'), b, 1.0, xc_of(b, 'open'), 'e50', None),
        'cash_v3': (('v3', 'strict'), b, 1.0, xc_of(b), 'cash', None),
        'T_long_v3': (('v3', 'strict'), b, 1.0, xc_of(b), 'e50', tlong),
    }
    cells = {}
    for c, cp in X.CELLS.items():
        cells[c] = {}
        for tag, (bk, bdf, cm, xc, ym, tov) in VAR.items():
            tg = (tov or X.TARGETS)[cp['win']]
            o = X.overlay(bdf, cp['win'], cp['band'], tg, cost_mult=cm, exec_close=xc, ymode=ym)
            nav = X.nav_of(o['ret'], bdf)
            rep = LB.report(nav, X.N_TRIALS, bench=bench[bk])
            ent = dict(base=f'{bk[0]}_{bk[1]}', target=tg, **LB.brief(rep), labels=lbl_all(rep, rb[bk]), **stats(o))
            if tag == 'main_v3_strict':
                ent['report'] = {kk: rep[kk] for kk in ('seg', 'train_valid', 'bears', 'yearly', 'vs_bench')}
                df[f'{c}_w'] = o['w']; df[f'{c}_eff_stock'] = o['eff_stock']; df[f'{c}_sat_w'] = o['sat']; df[f'{c}_sigma_hat'] = o['sig']
            cells[c][tag] = ent
            df[f'{c}|{tag}'] = nav
            if tag == 'main_v3_strict':
                tv = rep['train_valid']
                print(c, tag, {k: (round(v['CAGR'] * 100, 2), round(v['maxDD'] * 100, 2)) for k, v in tv.items()}, flush=True)
    res['cells'] = cells
    # 判定
    fam = {}
    for sk in SEGK:
        fam[sk] = X.family_verdict({c: cells[c]['main_v3_strict']['labels'][sk] for c in X.CELLS})
    res['family_verdict_main'] = fam
    P = cells[X.PRIMARY]['main_v3_strict']['labels']
    res['primary_decision'] = dict(
        cell=X.PRIMARY, train=P['訓練'], valid=P['驗證'], unseen_2008_2015H1=P['2008-01～2015-06'],
        changes_conclusion=bool(P['訓練']['followup_candidate'] and P['驗證']['followup_candidate']),
        rule='B120 在訓練段與驗證段都是「後續候選」（Calmar 差 ≥ +0.10、報酬差 > −2pp、回撤差 > −1pp）才算長期改變原結論 (c)')
    for tag in VAR:
        res.setdefault('primary_by_variant', {})[tag] = {sk: cells[X.PRIMARY][tag]['labels'][sk] for sk in ('訓練', '驗證', '2008-01～2015-06')}

    # ---- 對帳：v3 基底、2015-07-01 重新起跑、全程開盤（原 S53 口徑），和原 S53 主跑（100 萬位移 0）與 20 條中位數的差並列
    orig = json.loads((S53 / 'results.json').read_text())
    rec = {}
    bn = bench[('v3', 'strict')].loc['2015-06-30':]
    bn = bn / bn.iloc[0] * 1e6
    def m3(nav):
        a = LB.window(nav, '2019-01', '2026-10'); f = LB.window(nav, '2015-07', '2026-10')
        return dict(since2019=a['CAGR'], full=f['CAGR'], maxdd=f['maxDD'], calmar=a['CAGR'] / abs(f['maxDD']))
    mb = m3(bn); rec['CUR_v3'] = mb
    oc = orig['cells']['CUR']
    for c, cp in X.CELLS.items():
        o = X.overlay(b, cp['win'], cp['band'], X.TARGETS[cp['win']], start='2015-07-01', exec_close=xc_of(b, 'open'))
        nav = LB.nav_from_returns(o['ret'], 1e6, b.index)
        m = m3(nav); om = orig['cells'][c]['main']; ps = orig['cells'][c]['path_summary']; pr = orig['decision']['pairs'][c]
        rec[c] = dict(long_overlay=m, long_minus_cur=dict(since2019_pp=(m['since2019'] - mb['since2019']) * 100, full_pp=(m['full'] - mb['full']) * 100,
                                                          maxdd_pp=(m['maxdd'] - mb['maxdd']) * 100, calmar=m['calmar'] - mb['calmar']),
                      orig_main_minus_cur=dict(since2019_pp=(om['since2019'] - oc['main']['since2019']) * 100, full_pp=(om['full'] - oc['main']['full']) * 100,
                                               maxdd_pp=(om['maxdd'] - oc['main']['maxdd']) * 100, calmar=om['calmar'] - oc['main']['calmar']),
                      orig_20path_median_diff=dict(since2019_pp=pr['median_pp'], maxdd_pp=pr['maxdd_median_pp'], calmar=pr['calmar_median']),
                      sat_stats_overlay=o['sat_stats'], orig_sat_target=om.get('sat_target'), n_trade=o['n_trade'])
    res['reconcile_2015_07_restart_open'] = rec
    # ---- S139（v3 A 期貨版）並列
    s139 = json.loads((AG / 'long_base_v3/s139_on_v3.json').read_text())['tables']
    res['s139_v3'] = dict(strict=s139['v3|strict|A'], x2=s139['v3|x2|A'])
    json.dump(res, open(HERE / 'results.json', 'w'), ensure_ascii=False, indent=1, default=float)
    df.index.name = 'date'
    df.to_csv(HERE / 'nav_long_s53.csv.gz', float_format='%.12g')
    print(json.dumps(dict(family=fam, primary=res['primary_decision']), ensure_ascii=False, indent=1))
    print('done')


if __name__ == '__main__':
    {'check': check, 'run': run}[sys.argv[1]]()
