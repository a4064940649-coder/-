#!/usr/bin/env python3
"""LONG-S137 正式執行（只跑一次）。python3 -I -B run_long_s137.py
開跑前核 PREREG.sha256、CODE.sha256；results.json 已存在即拒跑。規則見 PREREG.txt。"""
import hashlib, json, math, sys, time, traceback
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / 'long_base_v3'))
import longs137lib as M  # noqa
import longlib as LB     # noqa

S137 = HERE.parent / 's137_cross_asset_sleeve'
START, END = '2008-01-02', '2026-10-22'
LOG = HERE / 'run_log.txt'


def log(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True)
    with open(LOG, 'a') as f: f.write(s + '\n')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check_hashes():
    h, f = (HERE / 'PREREG.sha256').read_text().split()
    assert sha(HERE / f) == h, 'PREREG sha256 不符'
    for line in (HERE / 'CODE.sha256').read_text().splitlines():
        h, f = line.split()
        assert sha(HERE / f) == h, f'{f} sha256 不符'


def gates(m, mb):
    return dict(mdd_5pp=bool(m['maxDD'] - mb['maxDD'] >= 0.05), cagr_m3=bool(m['CAGR'] >= mb['CAGR'] - 0.03),
                calmar_up=bool(m['calmar'] > mb['calmar']))


def run_cell(b, R, w, cut=M.CUT, cost_mult=1.0):
    s = M.simulate(b, R, w, START, END, cut=cut, cost_mult=cost_mult, init='close')
    s['nav'] = s['nav'] * 1e6
    return s


def judge(rep, repb):
    tv, tvb = rep['train_valid'], repb['train_valid']
    kt, kv = '訓練_2008-01～2018-12', '驗證_2019-01～2026-10'
    T = gates(tv[kt], tvb[kt]); J = gates(tv[kv], tvb[kv]); J['J4_dsr'] = bool(tv[kv]['dsr'] > 0.95)
    K = gates(rep['seg']['2008-01～2015-06'], repb['seg']['2008-01～2015-06'])
    F = gates(rep['seg']['全期'], repb['seg']['全期'])
    allp = all(T.values()) and all(J.values())
    return dict(train=T, valid=J, k_2008_2015H1=K, full=F, all7=allp, verdict='通過' if allp else '未通過')


def win(nav, a, z):
    """原 S137 寫法的區間：日報酬 a～z（含），基底＝a 前一日，年化 245 日。"""
    r = nav.pct_change().loc[a:z].dropna(); n = len(r)
    eq = np.concatenate([[1.0], (1 + r).cumprod().values])
    mdd = float((eq / np.maximum.accumulate(eq) - 1).min())
    cagr = float((1 + r).prod() ** (245 / n) - 1)
    sh = float(r.mean() / r.std(ddof=1) * math.sqrt(245))
    return dict(start=str(r.index[0].date()), end=str(r.index[-1].date()), n_days=n, CAGR=cagr, maxDD=mdd, sharpe=sh, calmar=cagr / abs(mdd))


def yret(nav, y):
    s = nav.dropna(); prev = s[s.index.year < y]; cur = s[s.index.year == y]
    base = prev.iloc[-1] if len(prev) else cur.iloc[0]
    return float(cur.iloc[-1] / base - 1)


def main():
    if (HERE / 'results.json').exists():
        raise SystemExit('results.json 已存在：本題只跑一次，拒跑。')
    check_hashes()
    t0 = time.time()
    log(f'== LONG-S137 run 開始 {pd.Timestamp.now('UTC').isoformat()} PREREG {sha(HERE / "PREREG.txt")}')
    P = M.load_proxy()
    res = dict(prereg_sha256=sha(HERE / 'PREREG.txt'), n_trials=M.N_TRIALS, frozen=M.FROZEN, cut=M.CUT, seam=M.SEAM)
    # ---------------- 主口徑 v3 嚴成本
    b = LB.load_base('v3', 'strict'); R = M.build_R(b.index, P)
    base = LB.base_nav('v3', 'strict')
    repb = LB.report(base, M.N_TRIALS)
    navs = {'SURGE_base': base, 'e0050': LB.e50_nav('v3')}
    cells = {}
    for g, w in {**M.GRID, **M.CONTROLS}.items():
        s = run_cell(b, R, w)
        rep = LB.report(s['nav'], M.N_TRIALS, bench=base)
        rep.pop('bench')
        cells[g] = dict(weights=w, cost=s['cost'], n_reb=s['n_reb'], short_days=s['short_days'], report=rep, brief=LB.brief(rep),
                        judge=judge(rep, repb),
                        dsr_emp_valid=LB.window(s['nav'], '2019-01', '2026-10', M.N_TRIALS, 0.1952)['dsr'])
        navs[g] = s['nav']
        log(g, 'train', LB.brief(rep)['train_valid'], 'cost', round(s['cost'], 5), 'verdict', cells[g]['judge']['verdict'])
    res['base'] = dict(report=repb, brief=LB.brief(repb), dsr_emp_valid=LB.window(base, '2019-01', '2026-10', M.N_TRIALS, 0.1952)['dsr'])
    res['e0050'] = LB.brief(LB.report(navs['e0050'], M.N_TRIALS))
    res['cells'] = cells
    res['frozen_judge'] = cells[M.FROZEN]['judge']
    log('凍結格判定', json.dumps(res['frozen_judge'], ensure_ascii=False))
    pd.DataFrame(navs).to_csv(HERE / 'nav_long_s137.csv.gz', float_format='%.6f', index_label='date')

    # ---------------- 敏感度（凍結格＋C30；對同基底同成本原版）
    sens = {}; snav = {}
    def sens_run(name, ver, cost, Rx, cut, cm):
        bx = LB.load_base(ver, cost); bn = LB.base_nav(ver, cost); rb = LB.report(bn, M.N_TRIALS)
        o = {'base': LB.brief(rb)}
        for g in [M.FROZEN, 'C30_cash']:
            s = M.simulate(bx, Rx(bx.index), {**M.GRID, **M.CONTROLS}[g], START, END, cut=cut, cost_mult=cm, init='close')
            nv = s['nav'] * 1e6; rp = LB.report(nv, M.N_TRIALS)
            o[g] = dict(brief=LB.brief(rp), judge=judge(rp, rb), cost=s['cost'])
            snav[f'{name}|{g}'] = nv
        snav[f'{name}|base'] = bn
        sens[name] = o
        log('敏感度', name, 'G3', o[M.FROZEN]['brief']['train_valid'], o[M.FROZEN]['judge']['verdict'])
    mainR = lambda idx: M.build_R(idx, P)
    for name, ver, cost, Rx, cut, cm in [
            ('E1_v3_x2', 'v3', 'x2', mainR, M.CUT, 2.0),
            ('E2_v2', 'v2', 'strict', mainR, M.CUT, 1.0),
            ('E2x_v2_x2', 'v2', 'x2', mainR, M.CUT, 2.0),
            ('E3_proxy_only_close', 'v3', 'strict', lambda idx: M.build_R(idx, P, seam=False), '2100-01-01', 1.0),
            ('E4_seam_all_close', 'v3', 'strict', mainR, '2100-01-01', 1.0),
            ('E5_bond_fx_lag', 'v3', 'strict', lambda idx: M.build_R(idx, P, bond='B2030_FXL'), M.CUT, 1.0),
            ('E6_gold_minus_1.32pp', 'v3', 'strict', lambda idx: M.build_R(idx, P, gold_extra_fee=0.0132), M.CUT, 1.0)]:
        try:
            sens_run(name, ver, cost, Rx, cut, cm)
        except Exception:
            log('敏感度失敗', name, traceback.format_exc()); sens[name] = 'ERROR'
    res['sens'] = sens
    pd.DataFrame(snav).to_csv(HERE / 'nav_sens.csv.gz', float_format='%.6f', index_label='date')

    # ---------------- 另報
    try:
        idx = b.index
        bond = M.asset_nav(R, '00679B', idx); gold = M.asset_nav(R, '00635U', idx)
        e50 = b['e50C'] / b['e50C'].iloc[0]
        px = P.reindex(idx)
        bP = (1 + px['BND_P'].fillna(0)).cumprod(); gP = (1 + px['GLD_P'].fillna(0)).cumprod()
        series = {'美債(接縫)': bond, '黃金(接縫)': gold, '0050': e50, '原版SURGE': base, 'G3': navs[M.FROZEN], 'C30現金': navs['C30_cash'],
                  '美債代理BND_P': bP, '黃金代理GLD_P': gP}
        res['years_assets'] = {str(y): {k: yret(v, y) for k, v in series.items()} for y in [2008, 2011, 2015, 2018, 2022]}
        a79 = (1 + px['A00679B_cc'].fillna(0)).cumprod(); a35 = (1 + px['A00635U_cc'].fillna(0)).cumprod()
        res['y2022_proxy_vs_actual'] = dict(BND_P=yret(bP, 2022), A00679B=yret(a79, 2022), GLD_P=yret(gP, 2022), A00635U=yret(a35, 2022))
        # 各段資產年化、與 SURGE 帳戶日報酬相關
        rb_ = base.pct_change(); rs = {'美債': bond.pct_change(), '黃金': gold.pct_change(), '0050': e50.pct_change()}
        seg = {}
        for k, (a, z) in LB.SEGS.items():
            o = {}
            for n, r in rs.items():
                w_ = LB.window({'美債': bond, '黃金': gold, '0050': e50}[n], a, z)
                o[n] = dict(CAGR=w_['CAGR'], maxDD=w_['maxDD'], corr_with_SURGE=float(pd.concat([r, rb_], axis=1).loc[a:z].dropna().corr().iloc[0, 1]))
            seg[k] = o
        res['assets_by_seg'] = seg
        # 與原 S137 並列
        org_t = json.load(open(S137 / 'results_train.json')); org_v = json.load(open(S137 / 'results_valid.json'))
        cmp = {}
        for g in ['base'] + list(M.GRID) + list(M.CONTROLS):
            nv = base if g == 'base' else navs[g]
            ot = org_t['base'] if g == 'base' else (org_t['cells'].get(g) or org_t['controls'].get(g))
            ov = org_v['base'] if g == 'base' else (org_v['cells'].get(g) or org_v['controls'].get(g))
            pick = lambda m: {k: m[k] for k in ['CAGR', 'maxDD', 'sharpe', 'calmar']}
            cmp[g] = dict(orig_train=pick(ot), orig_valid=pick(ov), long_same_train=win(nv, '2017-01-18', '2021-12-31'),
                          long_same_valid=win(nv, '2022-01-03', '2026-10-22'))
        res['vs_orig_s137'] = cmp
    except Exception:
        log('另報失敗', traceback.format_exc()); res['extra_error'] = traceback.format_exc()
    res['runtime_sec'] = time.time() - t0
    json.dump(res, open(HERE / 'results.json', 'w'), ensure_ascii=False, indent=1, default=float)
    log(f'== 完成 {pd.Timestamp.now('UTC').isoformat()}，{res["runtime_sec"]:.1f} 秒；results.json sha256 {sha(HERE / "results.json")}')


if __name__ == '__main__':
    main()
