#!/usr/bin/env python3
"""S135 主程式。python3 -I -B run_s135.py {check|train|validate}
check    → data_check.json（資料、TX 換月、時點、引擎自我檢查；只用訓練期，不算任何開關格績效）
train    → results_train.json、FROZEN.txt、FROZEN.sha256（只用 2015-07-02～2021-12-31）
validate → results_valid.json（已存在就拒跑；只跑一次）"""
import sys, json, datetime
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s135lib as L

N_PRIOR = 4133
N_TRIALS = N_PRIOR + len(L.grid())
SR_VAR = 0.25
SR_VAR_ALT = 0.04
CODE = ('s135lib.py', 'run_s135.py', 'build_base.py', 'empvar.py')


def code_sha():
    d = {f: L.sha(HERE / f) for f in CODE}
    d['../s134_market_switch/s134lib.py'] = L.sha(L.S134 / 's134lib.py')
    return d


def data_sha():
    ps = [L.TXF, L.BASE, L.L4.DSUM, L.L4.SOX, L.L4.ALIGN, L.L4.TAIEX, HERE / 'empvar.json']
    return {str(Path(p).relative_to(L.TW)): L.sha(p) for p in ps}


def prereg_ok():
    txt = (HERE / 'PREREG.txt').read_text(encoding='utf-8')
    ok = {f: (h in txt) for f, h in {**code_sha(), **data_sha()}.items()}
    reg = (HERE / 'PREREG.sha256').read_text().split()[0]
    return ok, reg == L.sha(HERE / 'PREREG.txt')


def emp_var():
    return json.load(open(HERE / 'empvar.json'))['pooled_within_var']


def check():
    b = L.load_base(); dates = b.index
    tx = L.tx_frame(dates)
    out = dict(base=json.load(open(HERE / 'base_check.json')))
    b4 = L.L4.load_base()
    out['base_vs_s134_maxdiff'] = {c: float((b[c] - b4[c]).abs().max()) for c in ('navC', 'navO', 'stockfrac', 'e50C', 'e50O')}
    out['base_vs_s134_exec_same'] = bool((b['exec_day'] == b4['exec_day']).all())
    # TX 資料（全期只看覆蓋與換月次數，不看報酬）
    out['tx'] = dict(held_none=int(tx['held'].isna().sum()), po_nan=int(np.isnan(tx['po'].values[1:]).sum()),
                     pc_nan=int(np.isnan(tx['pc'].values[1:]).sum()), open_filled=int(tx['open_fill'].sum()),
                     n_roll=int(tx['roll'].sum()), n_roll_train=int(tx['roll'].loc[L.TRAIN[0]:L.TRAIN[1]].sum()),
                     roll_dates_sample=[str(x.date()) for x in tx.index[tx['roll'].values][:6]])
    ds = pd.read_csv(L.L4.DSUM, parse_dates=['date']).set_index('date')
    st, en = L.TRAIN
    trd = tx.loc[st:en]
    # TX 連續報酬 vs 加權指數（訓練期）
    rfut = trd['pc'] / trd['pcp'] - 1
    tw = pd.read_csv(L.L4.TAIEX, parse_dates=['date']).set_index('date')['close'].sort_index()
    rtw = tw.pct_change().reindex(rfut.index)
    gap = (rfut - rtw).dropna()
    out['tx_vs_twii_train'] = dict(corr=float(rfut.corr(rtw)), gap_ann=float(gap.mean() * L.ANN),
                                   gap_by_year={int(y): float(v.mean() * L.ANN) for y, v in gap.groupby(gap.index.year)})
    nm = ds['tx_near_close'].reindex(trd.index)
    same = (ds['tx_near_month'].reindex(trd.index).astype('Int64').astype(str) == trd['held'].astype(str))
    out['tx_vs_daily_summary_near_train'] = dict(days_same_contract=int(same.sum()), days=int(len(same)),
                                                 close_maxdiff_when_same=float((nm[same] - trd['pn'][same]).abs().max()))
    # 引擎自我檢查（訓練期）
    zero = pd.Series(0.0, index=dates); one = pd.Series(1.0, index=dates)
    rs = b['navC'].pct_change().loc[st:en]
    for dest in ('cash', 'fut'):
        o = L.overlay2(b, tx, zero, dest, 'M', 1.0, st, en)
        out[f'selfcheck_never_{dest}_maxdiff'] = float((o['ret'] - rs.loc[o['ret'].index]).abs().max())
    # cash 永遠 h=1：組合＝Y（0050）＋Z（現金），第 2 天起日報酬＝Y/(Y+Z)×0050 報酬（月初拉回會再收成本，只比非換股日）
    st2 = str(b.loc[st:en].index[(b.loc[st:en, 'stockfrac'] > 0.5).values][0].date())   # 第一天個股比例 > 50% 的日子起算（期初沒有持股）
    o = L.overlay2(b, tx, one, 'cash', 'D', 1.0, st2, en)
    r50 = b['e50C'].pct_change().loc[o['ret'].index]
    y_share = 1 - o['hedge'].shift(1)
    out['selfcheck_cash_always_start'] = st2
    out['selfcheck_cash_always_day1_cost'] = o['cost_sum']
    out['selfcheck_cash_always_hedge_day1'] = float(o['hedge'].iloc[0])
    out['selfcheck_cash_always_maxdiff_vs_Yshare_x_0050'] = float((o['ret'].iloc[1:] - y_share.iloc[1:] * r50.iloc[1:]).abs().max())
    # fut 永遠 h=1：組合日報酬 − 原版 ≈ −空單名目/資產 × 期貨報酬（逐日近似，報相關）
    o = L.overlay2(b, tx, one, 'fut', 'M', 1.0, st, en)
    hed = o['hedge'].shift(1)
    rf = (tx['pc'] / tx['pcp'] - 1).reindex(o['ret'].index)
    approx = rs.loc[o['ret'].index] - hed * rf
    out['selfcheck_fut_always_corr_with_approx'] = float(o['ret'].iloc[1:].corr(approx.iloc[1:]))
    out['selfcheck_fut_always_absdiff_median'] = float((o['ret'] - approx).iloc[1:].abs().median())
    px = 10000.0
    out['fut_cost_per_side_at_10000'] = (L.FUT_FEE_NTD / L.MULT / px + L.FUT_TAX)
    sg = {nm_: L.build_signal(nm_, dates) for nm_ in L.SIGNALS}
    out['signal_risk_frac_train'] = {k: float(v.loc[st:en].mean()) for k, v in sg.items()}
    out['n_cells'] = len(L.grid()); out['n_trials_total'] = N_TRIALS
    out['emp_var'] = emp_var()
    json.dump(out, open(HERE / 'data_check.json', 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


def judge(m, base):
    return dict(J1_mdd=bool((m['maxDD'] - base['maxDD']) >= 0.05 - 1e-12), J2_cagr=bool(m['CAGR'] >= base['CAGR'] - 0.03),
                J3_calmar=bool(m['calmar'] > base['calmar']))


def row(o, c):
    m = L.metrics(o['ret'])
    m.update(c)
    m.update(n_switch=o['n_switch'], cost_sum=o['cost_sum'], risk_frac=o['risk_frac'], mean_hedge=o['mean_hedge'], minC=o['minC'])
    return m


def train():
    ok, pok = prereg_ok()
    assert all(ok.values()) and pok, ('code/data/PREREG mismatch', ok, pok)
    b = L.load_base().loc[:L.TRAIN[1]]
    st, en = L.TRAIN
    tx = L.tx_frame(b.index)
    sg = {nm: L.build_signal(nm, b.index) for nm in L.SIGNALS}
    base = L.metrics(b['navC'].pct_change().loc[st:en])
    e50 = L.metrics(b['e50C'].pct_change().loc[st:en])
    rows = []
    for c in L.grid():
        o = L.overlay2(b, tx, sg[c['sig']], c['dest'], c['mode'], c['h'], st, en)
        m = row(o, c); m.update(judge(m, base)); m['qualify'] = m['J1_mdd'] and m['J2_cagr'] and m['J3_calmar']
        rows.append(m)
    q = sorted([r for r in rows if r['qualify']], key=lambda r: -r['calmar'])
    frozen = []
    for r in q:
        if all(L.FAMILY[r['sig']] != L.FAMILY[f['sig']] for f in frozen):
            frozen.append(r)
        if len(frozen) == 2:
            break
    train_fail = not frozen
    if train_fail:
        frozen = [max(rows, key=lambda r: r['calmar'])]
    t = datetime.datetime.now(datetime.timezone.utc).isoformat()
    res = dict(stage='train', period=[st, en], base_SURGE=base, base_0050=e50, cells=rows, frozen=[f['cell'] for f in frozen],
               train_fail=train_fail, code_sha=code_sha(), data_sha=data_sha(), prereg_sha=L.sha(HERE / 'PREREG.txt'), time=t)
    json.dump(res, open(HERE / 'results_train.json', 'w'), ensure_ascii=False, indent=1)
    lines = ['S135 FROZEN（訓練期 2015-07-02～2021-12-31 依 PREREG 規則選出；驗證期只跑一次）', f'時間 {t}',
             f'PREREG.txt sha256 {res["prereg_sha"]}', f'訓練期無格過三項門檻（依規則凍結 Calmar 最高一格，判定只能是未通過）：{train_fail}']
    for f in frozen:
        lines.append(f'凍結：{f["cell"]}  訓練期 年化 {f["CAGR"]:.4f} MDD {f["maxDD"]:.4f} Calmar {f["calmar"]:.3f} Sharpe {f["sharpe"]:.3f} '
                     f'換倉 {f["n_switch"]} 平均避險 {f["mean_hedge"]:.3f}')
    lines.append(f'原版 SURGE 訓練期：年化 {base["CAGR"]:.4f} MDD {base["maxDD"]:.4f} Calmar {base["calmar"]:.3f} Sharpe {base["sharpe"]:.3f}')
    lines += [f'code {k} {v}' for k, v in code_sha().items()] + [f'data {k} {v}' for k, v in data_sha().items()]
    (HERE / 'FROZEN.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    (HERE / 'FROZEN.sha256').write_text(L.sha(HERE / 'FROZEN.txt') + '  FROZEN.txt\n')
    print(f'{"cell":26s} {"CAGR":>7s} {"MDD":>7s} {"Shrp":>5s} {"Calm":>5s} {"sw":>3s} {"cost":>6s} {"risk":>4s} {"hed":>5s} {"minC":>6s} J')
    print(f'{"SURGE":26s} {base["CAGR"]:7.4f} {base["maxDD"]:7.4f} {base["sharpe"]:5.3f} {base["calmar"]:5.3f}')
    print(f'{"0050":26s} {e50["CAGR"]:7.4f} {e50["maxDD"]:7.4f} {e50["sharpe"]:5.3f} {e50["calmar"]:5.3f}')
    for r in rows:
        print(f'{r["cell"]:26s} {r["CAGR"]:7.4f} {r["maxDD"]:7.4f} {r["sharpe"]:5.3f} {r["calmar"]:5.3f} {r["n_switch"]:3d} {r["cost_sum"]:6.4f} '
              f'{r["risk_frac"]:4.2f} {r["mean_hedge"]:5.3f} {r["minC"]:6.3f} {int(r["J1_mdd"])}{int(r["J2_cagr"])}{int(r["J3_calmar"])}')
    print('FROZEN', res['frozen'], 'train_fail', train_fail)


def validate():
    out_p = HERE / 'results_valid.json'
    if out_p.exists():
        sys.exit('results_valid.json 已存在，驗證只准跑一次，拒跑。')
    ok, pok = prereg_ok()
    assert all(ok.values()) and pok, ('code/data/PREREG mismatch', ok, pok)
    ftxt = (HERE / 'FROZEN.txt').read_text(encoding='utf-8')
    assert (HERE / 'FROZEN.sha256').read_text().split()[0] == L.sha(HERE / 'FROZEN.txt')
    for k, v in code_sha().items():
        assert v in ftxt, ('code changed since FROZEN', k)
    tr = json.load(open(HERE / 'results_train.json'))
    cells = {c['cell']: c for c in L.grid()}
    b = L.load_base()
    st, en = L.VALID
    tx = L.tx_frame(b.index)
    sg = {nm: L.build_signal(nm, b.index) for nm in L.SIGNALS}
    rs = b['navC'].pct_change().loc[st:en]
    ev = emp_var()
    base = L.metrics(rs)
    for nm_, v in (('dsr', SR_VAR), ('dsr_empvar', ev), ('dsr_var004', SR_VAR_ALT)):
        base[nm_] = L.dsr(base['sharpe'], base['n_days'], N_TRIALS, base['skew'], base['kurt'], v)
    e50 = L.metrics(b['e50C'].pct_change().loc[st:en])
    res = dict(stage='validate', period=[st, en], base_SURGE=base, base_0050=e50, n_trials=N_TRIALS, sr_var_ann=SR_VAR, emp_var=ev,
               train_fail=tr['train_fail'], candidates={}, code_sha=code_sha(), time=datetime.datetime.now(datetime.timezone.utc).isoformat())
    for cid in tr['frozen']:
        c = cells[cid]
        o = L.overlay2(b, tx, sg[c['sig']], c['dest'], c['mode'], c['h'], st, en)
        m = row(o, c)
        m['dsr'] = L.dsr(m['sharpe'], m['n_days'], N_TRIALS, m['skew'], m['kurt'], SR_VAR)
        m['dsr_empvar'] = L.dsr(m['sharpe'], m['n_days'], N_TRIALS, m['skew'], m['kurt'], ev)
        m['dsr_var004'] = L.dsr(m['sharpe'], m['n_days'], N_TRIALS, m['skew'], m['kurt'], SR_VAR_ALT)
        j = judge(m, base); j['J4_dsr'] = bool(m['dsr'] > 0.95)
        m.update(j)
        m['pass_J1_J3'] = bool(j['J1_mdd'] and j['J2_cagr'] and j['J3_calmar'])
        m['pass'] = bool(all(j.values()) and not tr['train_fail'])
        sens = {}
        for nm_, kw in (('cost_x0', dict(cost_mult=0.0)), ('cost_x2', dict(cost_mult=2.0)), ('slip1pt', dict(slip_pts=1.0))):
            if nm_ == 'slip1pt' and c['dest'] != 'fut':
                continue
            sens[nm_] = L.metrics(L.overlay2(b, tx, sg[c['sig']], c['dest'], c['mode'], c['h'], st, en, **kw)['ret'])
        m['sensitivity'] = sens
        hbar = c['h'] * o['risk_frac']
        sm = L.overlay2(b, tx, pd.Series(1.0, index=b.index), c['dest'], 'M', hbar, st, en)
        m['static_same_exposure'] = dict(h=hbar, **L.metrics(sm['ret']), mean_hedge=sm['mean_hedge'])
        pl = L.placebo(b, tx, sg[c['sig']], c['dest'], c['mode'], c['h'], st, en, n=500)
        m['placebo'] = dict(n=len(pl), CAGR_med=float(np.median(pl[:, 0])), MDD_med=float(np.median(pl[:, 1])), calmar_med=float(np.median(pl[:, 2])),
                            pct_CAGR=float((pl[:, 0] < m['CAGR']).mean()), pct_MDD=float((pl[:, 1] < m['maxDD']).mean()),
                            pct_calmar=float((pl[:, 2] < m['calmar']).mean()))
        d = o['ret'] - rs.loc[o['ret'].index]
        m['diff_vs_SURGE'] = dict(mean_ann=float(d.mean() * L.ANN), t=float(d.mean() / d.std(ddof=1) * np.sqrt(len(d))))
        eq = (1 + o['ret']).cumprod(); dd = eq / eq.cummax() - 1; tr_ = dd.idxmin(); pk = eq.loc[:tr_].idxmax()
        m['mdd_window'] = [str(pk.date()), str(tr_.date())]
        m['by_year'] = {y: dict(ret=float((1 + o['ret'].loc[str(y)]).prod() - 1), surge=float((1 + rs.loc[str(y)]).prod() - 1))
                        for y in range(2022, 2027) if len(o['ret'].loc[str(y)])}
        res['candidates'][cid] = m
        pd.DataFrame({'ret': o['ret'], 'hedge': o['hedge']}).to_csv(HERE / f'valid_nav_{cid.replace("|", "_")}.csv.gz', float_format='%.10g')
    eqb = (1 + rs).cumprod(); ddb = eqb / eqb.cummax() - 1; tb = ddb.idxmin()
    base['mdd_window'] = [str(eqb.loc[:tb].idxmax().date()), str(tb.date())]
    json.dump(res, open(out_p, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    {'check': check, 'train': train, 'validate': validate}[sys.argv[1]]()
