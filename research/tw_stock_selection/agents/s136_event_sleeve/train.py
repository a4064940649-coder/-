#!/usr/bin/env python3
"""S136 訓練期（2015-07-01～2021-12-31）：資料只載入到 2021-12-31。python3 -I -B train.py"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s136lib as L

A, B = L.TRAIN
D = L.load_panel(B)
rs_all, r50_all = L.surge_returns()
rs = rs_all.loc[A:B]; r50 = r50_all.loc[A:B]
base = L.perf(rs)
pk, tr = L.mdd_window(rs)
out = dict(window=[A, B], baseline=base, surge_mdd_window=[str(pk.date()), str(tr.date())],
           e50=L.perf(r50), panel=dict(n_dates=len(D['dates']), n_codes=len(D['codes']), n_alt_ref=D['n_alt_ref'], n_event_ref=D['n_event_ref']))
out['surge_mdd_seg'] = dict(SURGE=L.seg_ret(rs, pk, tr), E50=L.seg_ret(r50, pk, tr))
# 0050 一致性：panel 的 R50 與 navs_official 相同
rr = pd.Series(D['R50'], index=D['dates']).loc[A:B]
out['check_r50_maxdiff'] = float((rr - r50.reindex(rr.index)).abs().max())

EV = {n: L.events(D, n) for n in L.EVENTS}
out['events'] = {n: dict(n=int(len(e)), n_liq=int(D['LIQ'][e.r.values, e.j.values].sum())) for n, e in EV.items()}
sleeve = {}; rows = []; sleeves_ret = {}
for n in L.EVENTS:
    for H in L.HS:
        r, trd, st = L.simulate(D, EV[n], H, stale_exit5=(n == 'TO'), end=B)
        r = r.loc[A:B]
        sleeves_ret[f'{n}_H{H}'] = r
        m = L.perf(r)
        al = pd.concat([r, rs, r50], axis=1, keys=['ev', 's', 'e']).dropna()
        m['corr_surge'] = float(al.ev.corr(al.s)); m['corr_excess_surge'] = float((al.ev - al.e).corr(al.s))
        m['corr_e50'] = float(al.ev.corr(al.e))
        m['excess_vs_0050_ann'] = float((al.ev - al.e).mean() * L.ANN)
        m['mdd_seg'] = L.seg_ret(r, pk, tr)
        m['n_trades'] = int((trd.how != 'open_at_end').sum()) if len(trd) else 0
        m['mean_trade_ret'] = float(trd.ret.mean()) if len(trd) else float('nan')
        m['win_rate'] = float((trd.ret > 0).mean()) if len(trd) else float('nan')
        m['stats'] = {k: v for k, v in st.items() if k != 'nslot'}
        # 安慰劑（描述）
        tot = float((1 + r).prod() - 1)
        pl = []
        for sd in range(200):
            rp, _, _ = L.simulate(D, EV[n], H, stale_exit5=(n == 'TO'), rng=np.random.default_rng(sd), end=B)
            pl.append(float((1 + rp.loc[A:B]).prod() - 1))
        pl = np.array(pl)
        m['total_ret'] = tot; m['placebo_p50'] = float(np.median(pl)); m['placebo_p90'] = float(np.quantile(pl, 0.9))
        m['placebo_pctile'] = float((pl < tot).mean())
        sleeve[f'{n}_H{H}'] = m
        for x in (15, 0):
            c = L.combo(rs, r50, r, x).loc[A:B]
            cm = L.perf(c)
            q, qs, qk = L.qualifies(cm, base)
            rows.append(dict(cell=f'{n}_H{H}_x{x}', ev=n, H=H, x=x, CAGR=cm['CAGR'], sharpe=cm['sharpe'], maxDD=cm['maxDD'], calmar=cm['calmar'],
                             vol=cm['vol'], mdd_seg=L.seg_ret(c, pk, tr), Q=q, Q_sharpe=qs, Q_calmar=qk))
# 驗收：x=30 與原版完全相同
c30 = L.combo(rs, r50, sleeves_ret['TB_H20'], 30).loc[A:B]
out['check_x30_maxdiff'] = float((c30 - rs.reindex(c30.index)).abs().max())
out['sleeve'] = sleeve
tab = pd.DataFrame(rows)
tab.to_csv(HERE / 'train_table.csv', index=False, float_format='%.6f')
out['combo'] = rows
out['sharpe_var_12'] = float(tab.sharpe.var(ddof=1))
# 澄清描述
CLe = L.events(D, 'CL')
out['CL_describe'] = {f'H{H}': L.describe_events(D, CLe, H, (A, B)) for H in L.HS}
# 挑選（PREREG 第七節）
qq = tab[tab.Q].sort_values('sharpe', ascending=False)
if len(qq):
    frozen = list(qq.cell.head(2)); out['frozen_rule'] = 'qualified_top2'
else:
    frozen = [tab.sort_values('sharpe', ascending=False).cell.iloc[0]]; out['frozen_rule'] = 'none_qualified_top1_reference_only'
out['frozen'] = frozen
json.dump(out, open(HERE / 'train_results.json', 'w'), ensure_ascii=False, indent=1, default=str)
pd.set_option('display.width', 200)
print(json.dumps({k: out[k] for k in ('baseline', 'surge_mdd_window', 'surge_mdd_seg', 'events', 'check_r50_maxdiff', 'check_x30_maxdiff', 'frozen', 'frozen_rule', 'CL_describe', 'sharpe_var_12')}, ensure_ascii=False, indent=1, default=str))
for k, m in sleeve.items():
    print(k, {a: (round(m[a], 4) if isinstance(m[a], float) else m[a]) for a in ('CAGR', 'sharpe', 'maxDD', 'calmar', 'corr_surge', 'corr_excess_surge', 'excess_vs_0050_ann', 'mdd_seg', 'n_trades', 'mean_trade_ret', 'total_ret', 'placebo_p50', 'placebo_p90', 'placebo_pctile')}, m['stats'])
print(tab.round(4).to_string())
