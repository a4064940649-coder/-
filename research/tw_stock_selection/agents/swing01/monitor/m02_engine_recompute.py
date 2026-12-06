#!/usr/bin/env python3
"""MON-34：獨立重算 E_M40、E_S10、T_S5（嚴成本）與 E_M40 成本×2，對照 nav_main.csv.gz／trades_main.csv.gz／results.json。python3 -I -B m02_engine_recompute.py"""
import sys, json, time, resource
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import mlib as M
t0 = time.time()
P = M.load_price(); E50 = M.load_0050(P)
U, amt0 = M.universe(P)
ev = M.events(P)
SE, KE = M.sig_E(P, U, ev)
FO, TR, f0 = M.load_inst(P)
ST, KT = M.sig_T(P, U, TR, f0)
tS = int(np.where(P['IDX'] == M.START)[0][0])
info = dict(exright_twt49u=P['n_m1'], exright_fallback=P['n_bad'], prev_untraded=P['n_m2'], reduce=P['n_red'], events=len(ev),
            sig_E_after=int(SE[tS:].sum()), sig_T_after=int(ST[tS:].sum()), univ_mean=float(U[tS:].sum(1).mean()))
print('資料', info, round(time.time() - t0, 1), 's')
res = json.load(open(HERE.parent / 'results.json'))
nv = pd.read_csv(HERE.parent / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
trd = pd.read_csv(HERE.parent / 'trades_main.csv.gz', parse_dates=['sig_date', 'ent_date', 'exit_date'])
out = dict(info=info, cells={})
# 0050 基準
e = pd.Series(E50[0], index=P['IDX']).iloc[tS:]; e = e / e.iloc[0] * 1e6
out['e0050_maxabs_diff'] = float((e - nv['0050']).abs().max())
jobs = [('E_M40', SE, KE, 40, 0.15, 1.0), ('E_M40', SE, KE, 40, 0.15, 2.0), ('E_S10', SE, KE, 10, 0.08, 1.0), ('T_S5', ST, KT, 5, 0.08, 1.0)]
for name, S, K, H, stp, cm in jobs:
    nav, tr = M.run(P, E50, S, K, H, stp, cm=cm)
    key = name + ('_x2' if cm == 2 else '')
    ref = nv[key].dropna()
    d = (nav.reindex(ref.index) - ref) / ref
    rr = res['cells' if cm == 1 else 'cells_x2'][name]
    row = dict(nav_rel_diff_max=float(d.abs().max()), nav_end_mine=float(nav.iloc[-1]), nav_end_orig=float(ref.iloc[-1]))
    for per, (a, b) in dict(train=('2014-05', '2018-12'), valid=('2019-01', '2026-10'), full=('2014-05', '2026-10')).items():
        s = M.stats(nav, a, b)
        row[per] = dict(CAGR_mine=s['CAGR'], CAGR_orig=rr[per]['CAGR'], dCAGR_pp=(s['CAGR'] - rr[per]['CAGR']) * 100,
                        MDD_mine=s['MDD'], MDD_orig=rr[per]['maxDD'], dMDD_pp=(s['MDD'] - rr[per]['maxDD']) * 100,
                        SR_mine=s['sharpe'], SR_orig=rr[per]['sharpe'],
                        DSR_mine=M.dsr(s['sharpe'], s['n'], 4475, s['skew'], s['kurt']), DSR_orig=rr[per]['dsr'])
        x = tr[(tr['ent_date'] >= pd.Timestamp(a + '-01')) & (tr['ent_date'] <= pd.Period(b, 'M').to_timestamp(how='end'))]
        row[per].update(n_mine=len(x), n_orig=rr['trades'][per]['n'], win_mine=float((x['ret'] > 0).mean()), win_orig=rr['trades'][per]['win_rate'])
        if per == 'valid':
            pn = x['pnl'].sort_values(ascending=False)
            row[per].update(top10_share_mine=float(pn.iloc[:10].sum() / pn.sum()), top10_share_orig=rr['trades'][per]['top10_share'])
    if cm == 1:
        o = trd[trd['cell'] == name].copy()
        o['k'] = o['code'].astype(str) + '_' + o['ent_date'].dt.strftime('%Y%m%d')
        tr['k'] = tr['code'] + '_' + tr['ent_date'].dt.strftime('%Y%m%d')
        mm = tr.merge(o, on='k', suffixes=('_m', '_o'))
        row['trade_match'] = dict(mine=len(tr), orig=len(o), matched=len(mm),
                                  same_exit=int((mm['exit_date_m'] == mm['exit_date_o']).sum()),
                                  ret_absdiff_max=float((mm['ret_m'] - mm['ret_o']).abs().max()),
                                  ret_absdiff_med=float((mm['ret_m'] - mm['ret_o']).abs().median()))
        tr.drop(columns=['k']).to_csv(HERE / f'out_trades_mine_{name}.csv.gz', index=False)
    nav.to_frame('nav').to_csv(HERE / f'out_nav_mine_{key}.csv.gz')
    out['cells'][key] = row
    print(key, json.dumps({k: v for k, v in row.items()}, ensure_ascii=False, default=float))
out['rss_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
json.dump(out, open(HERE / 'out_m02_engine.json', 'w'), ensure_ascii=False, indent=1, default=float)
print('完成', round(time.time() - t0, 1), 's RSS', out['rss_mb'])
