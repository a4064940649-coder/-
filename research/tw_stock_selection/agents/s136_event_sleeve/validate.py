#!/usr/bin/env python3
"""S136 驗證期（2022-01-01～2026-10-22）只跑一次：讀 FROZEN.txt 的凍結格。python3 -I -B validate.py"""
import json, sys, re
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s136lib as L

fz = (HERE / 'FROZEN.txt').read_text()
assert L.sha(HERE / 'FROZEN.txt') == (HERE / 'FROZEN.sha256').read_text().split()[0]
cells = re.findall(r'^FROZEN_CELL:\s*(\S+)', fz, re.M)
assert 1 <= len(cells) <= 2, cells
trn = json.load(open(HERE / 'train_results.json'))
A, B = L.VALID
D = L.load_panel(B)
rs_all, r50_all = L.surge_returns()
rs = rs_all.loc[A:B]; r50 = r50_all.loc[A:B]
base = L.perf(rs)
pk, tr = L.mdd_window(rs)
out = dict(window=[A, B], cells=cells, baseline=base, e50=L.perf(r50), surge_mdd_window=[str(pk.date()), str(tr.date())],
           surge_mdd_seg=dict(SURGE=L.seg_ret(rs, pk, tr), E50=L.seg_ret(r50, pk, tr)))
out['baseline_dsr'] = L.CE.dsr(base['sharpe'], base['n_days'], L.N_TRIALS, base['skew'], base['kurt'], 0.25)
yrs = sorted(set(rs.index.year))
res = {}
for cell in cells:
    n, h, x = cell.split('_'); H = int(h[1:]); X = int(x[1:])
    EV = L.events(D, n)
    rfull, trd, st = L.simulate(D, EV, H, stale_exit5=(n == 'TO'))
    # 一致性：全資料重跑的訓練期報酬＝訓練程式結果（因果模擬）
    rtr = rfull.loc[L.TRAIN[0]:L.TRAIN[1]]
    mt = L.perf(rtr)
    chk = abs(mt['sharpe'] - trn['sleeve'][f'{n}_H{H}']['sharpe'])
    r = rfull.loc[A:B]
    m = L.perf(r)
    al = pd.concat([r, rs, r50], axis=1, keys=['ev', 's', 'e']).dropna()
    m['corr_surge'] = float(al.ev.corr(al.s)); m['corr_excess_surge'] = float((al.ev - al.e).corr(al.s))
    m['excess_vs_0050_ann'] = float((al.ev - al.e).mean() * L.ANN)
    m['mdd_seg'] = L.seg_ret(r, pk, tr)
    tv = trd[(trd.ent >= pd.Timestamp(A))]
    m['n_trades'] = int(len(tv)); m['mean_trade_ret'] = float(tv.ret.mean()) if len(tv) else float('nan')
    m['win_rate'] = float((tv.ret > 0).mean()) if len(tv) else float('nan')
    m['avg_slots_valid'] = float(st['nslot'].loc[A:B].mean())
    tot = float((1 + r).prod() - 1)
    pl = []
    for sd in range(200):
        rp, _, _ = L.simulate(D, EV, H, stale_exit5=(n == 'TO'), rng=np.random.default_rng(sd))
        pl.append(float((1 + rp.loc[A:B]).prod() - 1))
    pl = np.array(pl)
    m.update(total_ret=tot, placebo_p10=float(np.quantile(pl, .1)), placebo_p50=float(np.median(pl)), placebo_p90=float(np.quantile(pl, .9)),
             placebo_pctile=float((pl < tot).mean()), train_consistency_sharpe_diff=float(chk))
    c = L.combo(rs, r50, r, X).loc[A:B]
    cm = L.perf(c)
    q, qs, qk = L.qualifies(cm, base)
    cm['mdd_seg'] = L.seg_ret(c, pk, tr)
    cm['dsr_var025'] = L.CE.dsr(cm['sharpe'], cm['n_days'], L.N_TRIALS, cm['skew'], cm['kurt'], 0.25)
    cm['dsr_var_emp'] = L.CE.dsr(cm['sharpe'], cm['n_days'], L.N_TRIALS, cm['skew'], cm['kurt'], trn['sharpe_var_12'])
    d = (c - rs.reindex(c.index)).dropna()
    cm['diff_ann'] = float(d.mean() * L.ANN); cm['diff_t'] = float(d.mean() / d.std(ddof=1) * np.sqrt(len(d)))
    cm['yearly'] = {int(y): dict(combo=float((1 + c[c.index.year == y]).prod() - 1), surge=float((1 + rs[rs.index.year == y]).prod() - 1),
                                 sleeve=float((1 + r[r.index.year == y]).prod() - 1), e50=float((1 + r50[r50.index.year == y]).prod() - 1)) for y in yrs}
    ja = q; jb = tot > m['placebo_p90']; jc = cm['dsr_var025'] > 0.95
    verdict = '通過' if (ja and jb and jc) else ('部分通過、統計證據不足' if (ja and jb) else '未通過')
    if trn['frozen_rule'] != 'qualified_top2':
        verdict = '未通過（訓練期即無合格格，僅供參考）'
    # 敏感度（描述）：成本 0050／EV 換手 ×2
    res[cell] = dict(sleeve=m, combo=cm, J=dict(a_combo=ja, a_sharpe=qs, a_calmar=qk, b_placebo=jb, c_dsr=jc), verdict=verdict,
                     sleeve_stats={k: v for k, v in st.items() if k != 'nslot'})
out['results'] = res
CLe = L.events(D, 'CL')
out['CL_describe_valid'] = {f'H{H}': L.describe_events(D, CLe, H, (A, B)) for H in L.HS}
json.dump(out, open(HERE / 'validate_results.json', 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
