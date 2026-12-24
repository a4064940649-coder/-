import sys, json, hashlib, numpy as np, pandas as pd
RS = sys.argv[1]; S = RS + '/agents/s_surv_bias/series/'
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
res = {'inputs': {}}
def cagr_cal(nav):
    d = (nav.index[-1] - nav.index[0]).days; return (nav.iloc[-1] / nav.iloc[0]) ** (365.25 / d) - 1
def cagr245(nav):
    n = len(nav) - 1; return (nav.iloc[-1] / nav.iloc[0]) ** (245 / n) - 1
for acct in ('A', 'B'):
    r = {}
    nb = pd.read_csv(S + f'navs_B0-{acct}.csv.gz', index_col=0, parse_dates=True); nm = pd.read_csv(S + f'navs_M1-{acct}.csv.gz', index_col=0, parse_dates=True)
    for f in (f'navs_B0-{acct}.csv.gz', f'navs_M1-{acct}.csv.gz', f'trades_B0-{acct}.csv.gz', f'trades_M1-{acct}.csv.gz'): res['inputs'][f] = sha(S + f)
    col = '100萬|+0'
    b = nb[col].dropna(); m = nm[col].dropna(); assert b.index.equals(m.index)
    r['start'] = str(b.index[0].date()); r['end'] = str(b.index[-1].date())
    r['cagr_cal'] = {'B0': cagr_cal(b), 'M1': cagr_cal(m), 'diff_pp': (cagr_cal(m) - cagr_cal(b)) * 100}
    r['cagr245_diff_pp'] = (cagr245(m) - cagr245(b)) * 100
    mdd = lambda x: float((x / x.cummax() - 1).min())
    r['mdd'] = {'B0': mdd(b), 'M1': mdd(m)}
    tb = pd.read_csv(S + f'trades_B0-{acct}.csv.gz', dtype={'code': str}); tm = pd.read_csv(S + f'trades_M1-{acct}.csv.gz', dtype={'code': str})
    k = ['code', 'ent_date']
    j = tm.merge(tb, on=k, how='outer', suffixes=('_m', '_b'), indicator=True)
    new = j[j._merge == 'left_only']; out = j[j._merge == 'right_only']; both = j[j._merge == 'both']
    chg = both[(both.exit_date_m != both.exit_date_b) | (both.shares_m != both.shares_b)]
    r['trades'] = {'B0': len(tb), 'M1': len(tm), 'new_in_M1': len(new), 'new_codes': int(new.code.nunique()), 'new_pnl_sum': float(new.pnl_m.sum()),
                   'squeezed_out': len(out), 'squeezed_pnl_sum': float(out.pnl_b.sum()), 'same_entry_diff_exit_or_shares': len(chg), 'same_entry_diff_exit_only': int((both.exit_date_m != both.exit_date_b).sum()),
                   'new_list': new[['code', 'ent_date', 'exit_date_m', 'pnl_m']].sort_values('ent_date').values.tolist(),
                   'squeezed_list': out[['code', 'ent_date', 'exit_date_b', 'pnl_b']].sort_values('ent_date').values.tolist()}
    x = new[new.code == '3454']
    r['trade_3454'] = {'rows': x[['ent_date', 'exit_date_m', 'cost_m', 'proceeds_m', 'pnl_m']].values.tolist(),
                       'share_of_new_pnl_all_3454_rows': float(x.pnl_m.sum() / new.pnl_m.sum()) if len(x) else None}
    x22 = x[x.ent_date == '2022-08-12']
    r['trade_3454_2022'] = {'pnl': float(x22.pnl_m.iloc[0]), 'return': float((x22.proceeds_m / x22.cost_m - 1).iloc[0]), 'exit': x22.exit_date_m.iloc[0],
                            'share_of_new_pnl': float(x22.pnl_m.iloc[0] / new.pnl_m.sum()), 'new_pnl_excl_this': float(new.pnl_m.sum() - x22.pnl_m.iloc[0])}
    sq = out[out.ent_date == '2022-08-12']
    r['squeezed_same_day'] = sq[['code', 'ent_date', 'exit_date_b', 'pnl_b']].values.tolist()
    R = np.log(m / b)
    w0, w1 = pd.Timestamp('2022-08-12'), pd.Timestamp('2023-01-12')
    prev = R[R.index < w0].iloc[-1]; endw = R[R.index <= w1].iloc[-1]
    r['log_ratio'] = {'total': float(R.iloc[-1]), 'window_change': float(endw - prev), 'window_share_of_total': float((endw - prev) / R.iloc[-1]),
                      'ratio_end': float(np.exp(R.iloc[-1])), 'ratio_at': {y: float(np.exp(R[R.index <= f'{y}-12-31'].iloc[-1])) for y in ('2018', '2021', '2022')}}
    # 窗內兩版差設為 0：M1 在窗內的日報酬改用 B0
    rb = b.pct_change(); rm = m.pct_change()
    win = (rm.index >= w0) & (rm.index <= w1)
    rm2 = rm.where(~win, rb)
    m2 = (1 + rm2.fillna(0)).cumprod() * m.iloc[0]
    r['zero_window'] = {'cagr_cal_diff_pp': (cagr_cal(m2) - cagr_cal(b)) * 100,
                        'since2019_cal_diff_pp': (cagr_cal(m2[m2.index >= b[b.index < '2019-01-01'].index[-1]]) - cagr_cal(b[b.index >= b[b.index < '2019-01-01'].index[-1]])) * 100}
    base19 = b[b.index < '2019-01-01'].index[-1]
    r['since2019_cal_diff_pp'] = (cagr_cal(m[m.index >= base19]) - cagr_cal(b[b.index >= base19])) * 100
    ye = b.groupby(b.index.year).tail(1)
    yr = {}
    prevb = b.iloc[0]; prevm = m.iloc[0]
    for d in ye.index:
        yb = b[d] / prevb - 1; ym = m[d] / prevm - 1
        yr[str(d.year)] = {'B0': float(yb), 'M1': float(ym), 'diff_pp': float((ym - yb) * 100)}
        prevb, prevm = b[d], m[d]
    r['yearly'] = yr
    r['yearly_abs_diff_over_0.5pp'] = {y: round(v['diff_pp'], 2) for y, v in yr.items() if abs(v['diff_pp']) > 0.5}
    res[acct] = r
# ---- WF ----
W = RS + '/agents/r2008_redo/'
res['inputs']['WF_NAVS.csv.gz'] = sha(W + 'WF_NAVS.csv.gz')
nv = pd.read_csv(W + 'WF_NAVS.csv.gz', index_col=0, parse_dates=True)
c = nv['chain|200萬|+0'].dropna()
dd = c / c.cummax() - 1; t = dd.idxmin(); pk = c[:t].idxmax()
rec = c[t:][c[t:] >= c[pk]]
ye = c.groupby(c.index.year).tail(1); yr = {}; prev = c.iloc[0]
for d in ye.index:
    yr[str(d.year)] = float(c[d] / prev - 1); prev = c[d]
wr = json.load(open(W + 'WF_RESULTS.json'))['chain_main']
res['WF'] = {'start': str(c.index[0].date()), 'end': str(c.index[-1].date()), 'n_days': len(c), 'cagr245': cagr245(c), 'cagr_cal': cagr_cal(c),
             'mdd': float(dd.min()), 'mdd_peak': str(pk.date()), 'mdd_trough': str(t.date()), 'recovered': str(rec.index[0].date()) if len(rec) else None,
             'yearly': yr, 'ref_chain_main': {'cagr': wr['cagr'], 'mdd': wr['mdd'], 'yearly': wr['yearly']},
             'cagr_rel_diff_vs_ref_245': abs(cagr245(c) - wr['cagr']) / abs(wr['cagr']), 'mdd_abs_diff': abs(float(dd.min()) - wr['mdd']),
             'yearly_max_abs_diff': max(abs(yr[y] - wr['yearly'][y]) for y in yr if y in wr['yearly'])}
print(json.dumps(res, ensure_ascii=False, indent=1, default=str))
