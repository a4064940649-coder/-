#!/usr/bin/env python3
"""BENCH-01 示範序列產生器：B-0050、B-VOL（示範目標 10%/15%/20%）、B-STATIC（全期波動相符，參考用）。
一律 python3 -I -B benchmark/run_bench.py。只寫 benchmark/out/。不看、不算任何候選策略。"""
import sys, json, math
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import benchlib as B  # noqa: E402

OUT = HERE / 'out'
OUT.mkdir(exist_ok=True)
LOG = []


def log(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.append(s)


def r4(x):
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) else round(float(x), 4)


def main():
    D = B.Data()
    log('BENCH-01 run（規格 v1.5；輸出為決定性，不記執行時間，D-024 H10）')
    log(f'日曆 {D.IDX[0].date()}～{D.IDX[-1].date()}（{len(D.IDX)} 日）；基期 {D.IDX[D.t0].date()}；判斷日 {len(D.dec)} 個（{D.IDX[D.dec[0]].date()}～{D.IDX[D.dec[-1]].date()}）')
    log(f'利率：{B.RATE_BANK} {B.RATE_COL}，牌告最後月 {D.rate_last}（之後沿用）；0050 停牌日（日曆有、檔無）：{[str(d.date()) for d in D.IDX[D.t0:][~D.TRADED[D.t0:]]]}')
    runs = {'B0050': B.b_0050(D)}
    for tv in B.DEMO_TARGETS:
        runs[f'BVOL{int(tv * 100)}'] = B.b_vol(D, tv)
    ks = {}
    for tv in B.DEMO_TARGETS:
        k = B.b_static_match(D, tv); ks[f'BSTATIC{int(tv * 100)}'] = k
        runs[f'BSTATIC{int(tv * 100)}'] = B.b_static(D, k)
    base = D.IDX[D.t0]
    rf = pd.Series(D.rf, index=D.IDX)
    met = {}
    for n, df in runs.items():
        r = df['ret'].iloc[1:]
        m = B.metrics(r, rf, base)
        m['avg_exposure'] = float(df['x'].iloc[1:].mean()); m['n_trades'] = int((df['traded_value'] > 0).sum())
        m['total_cost_pct_of_start'] = float(df['cost'].sum() / B.CAPITAL)
        m['ann_turnover_oneway'] = float((df['traded_value'] / df['nav'].shift(1)).iloc[1:].sum() / m['years'])
        if n in ks:
            m['static_k'] = ks[n]
        met[n] = m
    rfm = B.metrics(rf.iloc[D.t0 + 1:], rf, base)
    met['CASH_rf'] = rfm
    # ---- 日序列
    daily = pd.DataFrame({'rf': rf.iloc[D.t0:]})
    for n, df in runs.items():
        daily[n] = df['ret']
    for n in [k for k in runs if k.startswith('BVOL')]:
        daily[f'x_{n}'] = runs[n]['x']
    daily['vol_est_L63'] = runs['BVOL15']['vol_est']
    daily['e50_traded'] = D.TRADED[D.t0:].astype(int)
    daily.index.name = 'date'
    daily.iloc[1:].to_csv(OUT / 'bench_daily.csv', float_format='%.10g')
    # ---- 月底目標曝險
    wt = pd.DataFrame({n: pd.Series(B.vol_target_weights(B.realized_vol(D.IDX, D.e50), D.dec, tv)) for n, tv in
                       [(f'BVOL{int(t * 100)}', t) for t in B.DEMO_TARGETS]})
    wt.index = D.IDX[wt.index]; wt.index.name = 'decision_date'
    wt.insert(0, 'vol_est_L63', B.realized_vol(D.IDX, D.e50)[D.dec])
    wt.to_csv(OUT / 'bvol_monthly_targets.csv', float_format='%.6f')
    # ---- 逐年
    yr = pd.DataFrame({n: m['yearly'] for n, m in met.items()}); yr.index.name = 'year'
    yr.to_csv(OUT / 'yearly_returns.csv', float_format='%.6f')
    # ---- 敏感度（僅資訊，不得用來改規格）
    sens = {}
    for tv in B.DEMO_TARGETS:
        nm = f'BVOL{int(tv * 100)}'
        for lab, kw in [('L21', dict(L=21)), ('L126', dict(L=126)), ('lag0', dict(lag=0)), ('cost_x2', dict(cost_mult=2.0))]:
            m = B.metrics(B.b_vol(D, tv, **kw)['ret'].iloc[1:], rf, base)
            sens[f'{nm}_{lab}'] = {k: r4(v) for k, v in m.items() if k != 'yearly'}
    for lab, kw in [('lag0', dict(lag=0)), ('cost_x2', dict(cost_mult=2.0))]:
        m = B.metrics(B.b_0050(D, **kw)['ret'].iloc[1:], rf, base)
        sens[f'B0050_{lab}'] = {k: r4(v) for k, v in m.items() if k != 'yearly'}
    # ---- 檢定機制示範（B-0050 當「待評序列」，純示範，不是策略）
    demo = {}
    for n in [k for k in runs if k.startswith('BVOL')]:
        c = B.compare(runs['B0050']['ret'].iloc[1:], runs[n]['ret'].iloc[1:], rf, base)
        demo[f'B0050_vs_{n}'] = {k: (r4(v) if isinstance(v, float) else v) for k, v in c.items() if k not in ('strategy', 'benchmark')}
    # ---- v1.5 一站式判定示範（D-015／D-016／D-019／D-024，B.judge）：以「基準本身」當假想策略，訓練段 2008～2018、樣本外 2019～；非任何候選策略
    route = {}; judge_demo = {}
    tr_end = pd.Timestamp('2018-12-31'); oos_start = D.IDX[D.IDX > tr_end][0]
    for pseudo in ('BSTATIC10', 'BSTATIC15', 'BVOL20'):
        rs = runs[pseudo]['ret'].iloc[1:]
        out = B.judge(rs, D.IDX[D.t0], tr_end, oos_start, D.IDX[-1], strategy_start=rs.index[0], strategy_sha256=B.series_sha256(rs),
                      with_sensitivity=True)
        judge_demo[pseudo] = json.loads(B.judge_json(out))
        rr = dict(verdict=out['verdict'], beat=out['beat'], floors=out['floors'], variants={})
        for lab, ev in out['variants'].items():
            rr['variants'][lab] = dict(branch=ev['branch'], primary=ev['primary'], requirements=ev['requirements'], failed=ev['failed'],
                                       sigma_star=r4(ev['sigma_star']), sigma_ref=r4(ev.get('sigma_ref', float('nan'))),
                                       vol_ratio_bvol=r4(ev['vol_ratio_bvol']),
                                       p_raw={k: r4(v) for k, v in ev['p_raw'].items()},
                                       sensitivity_w1_p={k: {kk: r4(vv) for kk, vv in v.items()} if isinstance(v, dict) else r4(v)
                                                         for k, v in ev['sensitivity_w1_p'].items()},
                                       sensitive_to_benchmark_params=ev['sensitive_to_benchmark_params'],
                                       risk_match={k: {kk: r4(vv) for kk, vv in d['risk_match'].items()} for k, d in ev['detail'].items()})
        route[f'pseudo_{pseudo}'] = rr
        v0 = rr['variants'][next(iter(rr['variants']))]
        log('v1.5 判定示範', pseudo, dict(verdict=rr['verdict'], variants=list(rr['variants']), branch=v0['branch'], failed=v0['failed'],
                                       vr=v0['vol_ratio_bvol'], v14=rr['floors']['v1.4']['verdict'], v13=rr['floors']['v1.3']['verdict'], v12=rr['floors']['v1.2']['verdict'],
                                       sens=v0['sensitive_to_benchmark_params']))
    (OUT / 'judge_demo.json').write_text(json.dumps(judge_demo, ensure_ascii=False, indent=1), encoding='utf-8')
    cc = B.calendar_crosscheck(); cc.to_csv(OUT / 'calendar_crosscheck_tpex.csv', index=False)
    log('日曆交叉核對（DATA-09 櫃買排定日曆）', cc.groupby(['period', 'kind']).size().to_dict())
    ef = B.excess_frame(runs['B0050']['ret'].iloc[1:], runs['BVOL15']['ret'].iloc[1:], rf)
    ef.head(30).to_csv(OUT / 'excess_format_example.csv', float_format='%.10g')
    # ---- 存檔
    clean = {n: {k: (r4(v) if not isinstance(v, dict) else {kk: r4(vv) for kk, vv in v.items()}) for k, v in m.items()} for n, m in met.items()}
    json.dump(dict(spec=dict(ANN=B.ANN, L_VOL=B.L_VOL, CAP=B.CAP, LAG=B.LAG, START=str(B.START.date()), CAPITAL=B.CAPITAL,
                             ETF_FEE=B.ETF_FEE, ETF_MINFEE=B.ETF_MINFEE, ETF_TAX=B.ETF_TAX, ETF_SLIP=B.ETF_SLIP,
                             rate=f'{B.RATE_BANK} {B.RATE_COL}', rate_last=D.rate_last, end=str(D.IDX[-1].date())),
                   metrics=clean, sensitivity_info_only=sens, test_demo=demo, v15_judge_demo=route, spec_version='v1.5'),
              open(OUT / 'metrics.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    cols = ['cagr', 'vol', 'sharpe', 'mdd_daily', 'mdd_monthend', 'calmar', 'pos12_share', 'n_loss_years', 'worst_year', 'avg_exposure', 'n_trades', 'ann_turnover_oneway']
    lines = ['名稱        ' + ' '.join(f'{c:>12s}' for c in cols)]
    for n, m in met.items():
        lines.append(f'{n:12s}' + ' '.join(f'{(m.get(c) if m.get(c) is not None else float("nan")):12.4f}' for c in cols))
    (OUT / 'metrics_table.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    for l in lines:
        log(l)
    log('B-STATIC k：', {k: round(v, 4) for k, v in ks.items()})
    for k, v in demo.items():
        log('示範檢定', k, {kk: v[kk] for kk in ('excess_ann_mean', 'excess_t_hac', 'sharpe_ann_diff', 'lw_z', 'lw_p_one', 'jk_memmel_z', 'vol_ratio', 'risk_similar', 'win12_share', 'w123')})
    for k, v in sens.items():
        log('敏感度', k, {kk: v[kk] for kk in ('cagr', 'vol', 'sharpe', 'mdd_daily')})
    (OUT / 'run_log.txt').write_text('\n'.join(LOG) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
