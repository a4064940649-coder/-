#!/usr/bin/env python3
"""S134 主程式。python3 -I -B run_s134.py {check|train|validate}
check    → data_check.json（資料、時點、引擎自我檢查；不算任何開關格的績效）
train    → results_train.json、FROZEN.txt、FROZEN.sha256（只用 2015-07-01～2021-12-31）
validate → results_valid.json（檔案已存在就拒跑；只跑一次）"""
import sys, json, hashlib, datetime
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s134lib as L

N_PRIOR = 4100
N_TRIALS = N_PRIOR + len(L.grid())
SR_VAR = 0.25
SR_VAR_ALT = 0.04


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def code_sha():
    return {f: sha(HERE / f) for f in ('s134lib.py', 'run_s134.py', 'build_base.py')}


def data_sha():
    return {str(p.relative_to(L.TW)): sha(p) for p in (L.DSUM, L.SOX, L.ALIGN, L.TAIEX, L.BASE)}


def prereg_code_ok():
    txt = (HERE / 'PREREG.txt').read_text(encoding='utf-8')
    ok = {f: (h in txt) for f, h in code_sha().items()}
    reg = (HERE / 'PREREG.sha256').read_text().split()[0]
    return ok, reg == sha(HERE / 'PREREG.txt')


def signals_for(dates):
    return {nm: L.build_signal(nm, dates) for nm in L.SIGNALS}


def check():
    b = L.load_base()
    dates = b.index
    out = dict(base=json.load(open(HERE / 'base_check.json')))
    # 1) 引擎自我檢查：永遠不減碼＝原版 SURGE（逐日報酬差）
    o = L.overlay(b, pd.Series(0.0, index=dates), 'M', 0.5, '2015-07-02', '2026-10-22')
    rs = b['navC'].pct_change().loc[o['ret'].index]
    out['selfcheck_never_switch_maxdiff'] = float((o['ret'] - rs).abs().max())
    o = L.overlay(b, pd.Series(1.0, index=dates), 'D', 0.0, '2015-07-02', '2026-10-22')
    r50 = b['e50C'].pct_change().loc[o['ret'].index]
    out['selfcheck_always_0050_maxdiff_after_day1'] = float((o['ret'].iloc[1:] - r50.iloc[1:]).abs().max())
    out['selfcheck_always_0050_day1_cost'] = o['cost_sum']
    # 2) 訊號覆蓋與時點（只看狀態比例，不看報酬）
    sg = signals_for(dates)
    cov = {}
    for nm, s in sg.items():
        cov[nm] = dict(nan_days=int(s.isna().sum()), first_valid=str(s.first_valid_index().date()),
                       risk_frac_train=float(s.loc[L.TRAIN[0]:L.TRAIN[1]].mean()))
    out['signal_coverage'] = cov
    a = pd.read_csv(L.ALIGN, parse_dates=['tw_date', 'us_close_date']).set_index('tw_date').reindex(dates)
    out['align'] = dict(missing=int(a['us_close_date'].isna().sum()), us_date_lt_tw=bool((a['us_close_date'] < a.index).all()),
                        n_new0_days=int((a['n_new_us_sessions'] == 0).sum()))
    d = pd.read_csv(L.DSUM, parse_dates=['date']).set_index('date')
    dd = d.loc['2014-01-01':'2026-10-22']
    out['taifex'] = dict(lt_nan=int(dd[['lt_tx_spec_top10_long', 'lt_tx_spec_top10_short', 'lt_tx_market_oi']].isna().any(axis=1).sum()),
                         pcr_nan=int(dd['pcr_oi_pct'].isna().sum()),
                         tw_days_without_taifex_prevday=int((~pd.Index(dates).isin(d.index)).sum()))
    out['costs'] = dict(C_STOCK_SELL=L.C_STOCK_SELL, C_STOCK_BUY=L.C_STOCK_BUY, C_E50_BUY=L.C_E50_BUY, C_E50_SELL=L.C_E50_SELL)
    out['n_cells'] = len(L.grid()); out['n_trials_total'] = N_TRIALS
    json.dump(out, open(HERE / 'data_check.json', 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


def judge(m, base, mdd_pp=0.05, cagr_pp=0.03):
    j1 = (m['maxDD'] - base['maxDD']) >= mdd_pp - 1e-12
    j2 = m['CAGR'] >= base['CAGR'] - cagr_pp
    j3 = m['calmar'] > base['calmar']
    return dict(J1_mdd=bool(j1), J2_cagr=bool(j2), J3_calmar=bool(j3))


def train():
    ok, pok = prereg_code_ok()
    assert all(ok.values()) and pok, ('code/PREREG mismatch', ok, pok)
    b = L.load_base().loc[:L.TRAIN[1]]
    st, en = L.TRAIN
    sg = signals_for(b.index)
    rs = b['navC'].pct_change().loc[st:en]
    base = L.metrics(rs)
    e50 = L.metrics(b['e50C'].pct_change().loc[st:en])
    rows = []
    for c in L.grid():
        o = L.overlay(b, sg[c['sig']], c['mode'], c['disc'], st, en)
        m = L.metrics(o['ret'])
        m.update(c); m.update(n_switch=o['n_switch'], cost_sum=o['cost_sum'], risk_frac=o['risk_frac'], mean_w=o['mean_w'])
        m.update(judge(m, base)); m['qualify'] = m['J1_mdd'] and m['J2_cagr'] and m['J3_calmar']
        rows.append(m)
    q = sorted([r for r in rows if r['qualify']], key=lambda r: -r['calmar'])
    frozen = []
    for r in q:
        if all(L.FAMILY[r['sig']] != L.FAMILY[f['sig']] for f in frozen):
            frozen.append(r)
        if len(frozen) == 2:
            break
    train_fail = False
    if not frozen:
        train_fail = True
        frozen = [max(rows, key=lambda r: r['calmar'])]
    res = dict(stage='train', period=[st, en], base_SURGE=base, base_0050=e50, cells=rows,
               frozen=[f['cell'] for f in frozen], train_fail=train_fail, code_sha=code_sha(), data_sha=data_sha(),
               prereg_sha=sha(HERE / 'PREREG.txt'), time=datetime.datetime.utcnow().isoformat() + 'Z')
    json.dump(res, open(HERE / 'results_train.json', 'w'), ensure_ascii=False, indent=1)
    lines = ['S134 FROZEN（訓練期 2015-07-01～2021-12-31 依 PREREG 規則選出；驗證期只跑一次）',
             f'時間 {res["time"]}', f'PREREG.txt sha256 {res["prereg_sha"]}', f'訓練期無格過三項門檻（依規則凍結 Calmar 最高一格，判定只能是未通過）：{train_fail}']
    for f in frozen:
        lines.append(f'凍結：{f["cell"]}  訓練期 年化 {f["CAGR"]:.4f} MDD {f["maxDD"]:.4f} Calmar {f["calmar"]:.3f} Sharpe {f["sharpe"]:.3f} 換倉 {f["n_switch"]}')
    lines.append(f'原版 SURGE 訓練期：年化 {base["CAGR"]:.4f} MDD {base["maxDD"]:.4f} Calmar {base["calmar"]:.3f} Sharpe {base["sharpe"]:.3f}')
    for k, v in code_sha().items():
        lines.append(f'code {k} {v}')
    for k, v in data_sha().items():
        lines.append(f'data {k} {v}')
    (HERE / 'FROZEN.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    (HERE / 'FROZEN.sha256').write_text(sha(HERE / 'FROZEN.txt') + '  FROZEN.txt\n')
    hdr = f'{"cell":24s} {"CAGR":>7s} {"MDD":>7s} {"Sharpe":>6s} {"Calmar":>6s} {"sw":>4s} {"cost":>6s} {"risk":>5s} {"w":>5s} J'
    print(hdr)
    print(f'{"SURGE":24s} {base["CAGR"]:7.4f} {base["maxDD"]:7.4f} {base["sharpe"]:6.3f} {base["calmar"]:6.3f}')
    print(f'{"0050":24s} {e50["CAGR"]:7.4f} {e50["maxDD"]:7.4f} {e50["sharpe"]:6.3f} {e50["calmar"]:6.3f}')
    for r in rows:
        print(f'{r["cell"]:24s} {r["CAGR"]:7.4f} {r["maxDD"]:7.4f} {r["sharpe"]:6.3f} {r["calmar"]:6.3f} {r["n_switch"]:4d} {r["cost_sum"]:6.3f} {r["risk_frac"]:5.2f} {r["mean_w"]:5.2f} '
              f'{int(r["J1_mdd"])}{int(r["J2_cagr"])}{int(r["J3_calmar"])}')
    print('FROZEN', res['frozen'], 'train_fail', train_fail)


def validate():
    out_p = HERE / 'results_valid.json'
    if out_p.exists():
        sys.exit('results_valid.json 已存在，驗證只准跑一次，拒跑。')
    ok, pok = prereg_code_ok()
    assert all(ok.values()) and pok, ('code/PREREG mismatch', ok, pok)
    ftxt = (HERE / 'FROZEN.txt').read_text(encoding='utf-8')
    assert (HERE / 'FROZEN.sha256').read_text().split()[0] == sha(HERE / 'FROZEN.txt')
    for k, v in code_sha().items():
        assert v in ftxt, ('code changed since FROZEN', k)
    tr = json.load(open(HERE / 'results_train.json'))
    cells = {c['cell']: c for c in L.grid()}
    b = L.load_base()
    st, en = L.VALID
    sg = signals_for(b.index)
    rs = b['navC'].pct_change().loc[st:en]
    base = L.metrics(rs)
    base['dsr'] = L.dsr(base['sharpe'], base['n_days'], N_TRIALS, base['skew'], base['kurt'], SR_VAR)
    e50 = L.metrics(b['e50C'].pct_change().loc[st:en])
    res = dict(stage='validate', period=[st, en], base_SURGE=base, base_0050=e50, n_trials=N_TRIALS, sr_var_ann=SR_VAR,
               train_fail=tr['train_fail'], candidates={}, code_sha=code_sha(), time=datetime.datetime.utcnow().isoformat() + 'Z')
    for cid in tr['frozen']:
        c = cells[cid]
        o = L.overlay(b, sg[c['sig']], c['mode'], c['disc'], st, en)
        m = L.metrics(o['ret'])
        m.update(n_switch=o['n_switch'], cost_sum=o['cost_sum'], risk_frac=o['risk_frac'], mean_w=o['mean_w'])
        m['dsr'] = L.dsr(m['sharpe'], m['n_days'], N_TRIALS, m['skew'], m['kurt'], SR_VAR)
        m['dsr_alt_var004'] = L.dsr(m['sharpe'], m['n_days'], N_TRIALS, m['skew'], m['kurt'], SR_VAR_ALT)
        j = judge(m, base); j['J4_dsr'] = m['dsr'] > 0.95
        m.update(j)
        m['pass'] = bool(all(j.values()) and not tr['train_fail'])
        o2 = L.overlay(b, sg[c['sig']], c['mode'], c['disc'], st, en, cost_mult=2.0)
        m['cost_x2'] = L.metrics(o2['ret'])
        o0 = L.overlay(b, sg[c['sig']], c['mode'], c['disc'], st, en, cost_mult=0.0)
        m['cost_x0'] = L.metrics(o0['ret'])
        sm = L.static_mix(b, o['mean_w'], st, en)
        m['static_same_exposure'] = L.metrics(sm['ret'])
        pl = L.placebo(b, sg[c['sig']], c['mode'], c['disc'], st, en, n=500)
        m['placebo'] = dict(n=len(pl), CAGR_med=float(np.median(pl[:, 0])), MDD_med=float(np.median(pl[:, 1])), calmar_med=float(np.median(pl[:, 2])),
                            pct_CAGR=float((pl[:, 0] < m['CAGR']).mean()), pct_MDD=float((pl[:, 1] < m['maxDD']).mean()),
                            pct_calmar=float((pl[:, 2] < m['calmar']).mean()))
        d = (o['ret'] - rs.loc[o['ret'].index])
        m['diff_vs_SURGE'] = dict(mean_ann=float(d.mean() * L.ANN), t=float(d.mean() / d.std(ddof=1) * np.sqrt(len(d))))
        yr = {}
        for y in range(2022, 2027):
            a = o['ret'].loc[str(y)]; bb = rs.loc[str(y)]
            if len(a):
                yr[y] = dict(ret=float((1 + a).prod() - 1), surge=float((1 + bb).prod() - 1))
        m['by_year'] = yr
        res['candidates'][cid] = m
        pd.DataFrame({'ret': o['ret'], 'w': o['w']}).to_csv(HERE / f'valid_nav_{cid.replace("|", "_")}.csv.gz', float_format='%.10g')
    json.dump(res, open(out_p, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    {'check': check, 'train': train, 'validate': validate}[sys.argv[1]]()
