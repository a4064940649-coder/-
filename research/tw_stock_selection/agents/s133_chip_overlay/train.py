#!/usr/bin/env python3
"""S133 訓練期（2015-07-02～2021-12-31）：驗收 → 32 格 × 位移 0～3 → 依 PREREG 第八節挑候選。
只產生 ≤ 2021-12-31 的訊號、只建 ≤ 2021-12-31 的籌碼值；不碰驗證期。python3 -I -B train.py"""
import sys, json, time, hashlib
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s133lib as L

assert hashlib.sha256((HERE / 'PREREG.txt').read_bytes()).hexdigest() == (HERE / 'PREREG.sha256').read_text().split()[0]
E = L.TRAIN_END
t0 = time.time()
ctx = L.setup()
P = ctx.P
chips = L.build_chips(ctx, end=E)
print('setup+chips', round(time.time() - t0), 's', len(chips), 'rows')
NAV_END = str(P.IDX[P.IDX <= pd.Timestamp(E)][-1].date())


def run(mode, sig=None, param=None, shift=0, cost='strict'):
    Sg, WM = L.make_overlay(ctx, chips, mode, sig, param, end=E, shift=shift)
    nav, lg, st = L.simulate(ctx, Sg, WM, cost=cost)
    return Sg, nav, lg, st


# ---------------- 驗收（PREREG 第二節）
Sg0, nav0, lg0, st0 = run('surge')
ref = {sh: run('surge', shift=sh) for sh in range(4)}
acc = {}
_, n1, _, _ = run('excl', 'FH', ('FH', 'le', -1e9))        # 沒有任何股票被標記
_, n2, _, _ = run('rerank', 'FH', 0.0)
_, n3, _, _ = run('tilt', 'PDSELL', 0.0)
for nm, n in (('excl_none', n1), ('rerank_0', n2), ('tilt_0', n3)):
    acc[nm] = float(np.nanmax(np.abs(n.loc[:NAV_END].values - nav0.loc[:NAV_END].values)))
acc['all_pass'] = all(v < 0.01 for v in acc.values())
print('acceptance', acc)
assert acc['all_pass'], acc

# ---------------- 籌碼覆蓋率（訓練期訊號列、在 SURGE 站上 60MA 前 20 名裡）
cov = {}
rows0 = [k for _, k in L.CE.signal_rows(ctx, 'monthly', 0) if P.IDX[k] <= pd.Timestamp(E)]
for col in ('FH', 'DSNET', 'PLV', 'PCH', 'PD30', 'PD90', 'PDPCT90'):
    fr = []
    for k in rows0:
        fr.append(np.isfinite(chips[k][col][ctx.U[k]]).mean())
    cov[col] = float(np.mean(fr))

# ---------------- 32 格
res = {}
base = {}
for sh in range(4):
    base[sh] = L.perf(ref[sh][1], ref[sh][2], ref[sh][3], b=E)
base_cost = {}
for c in ('zero', 'strict_x2'):
    _, n_, l_, s_ = run('surge', cost=c)
    base_cost[c] = L.perf(n_, l_, s_, b=E)
rows = []
for mode, sig, param in L.GRID:
    tid = L.trial_id(mode, sig, param)
    d = {}
    for sh in range(4):
        Sg, nav, lg, st = run(mode, sig, param, shift=sh)
        d[sh] = L.perf(nav, lg, st, b=E)
        if sh == 0:
            d['n_flag_in_top20_avg'] = float(np.mean(list(Sg['nflag'].values()))) if Sg['nflag'] else None
            d['avg_targets'] = float(np.mean([x['n_tgt'] for x in Sg['info']]))
            same = [len(set(a['targets']) & set(b['targets'])) / max(len(b['targets']), 1)
                    for a, b in zip(Sg['info'], Sg0['info']) if b['targets']]
            d['overlap_vs_surge'] = float(np.mean(same))
            d['turnover_val'] = float(st['buy_val'] + st['sell_val'])
    for c in ('zero', 'strict_x2'):
        Sg, nav, lg, st = run(mode, sig, param, cost=c)
        d['cost_' + c] = L.perf(nav, lg, st, b=E)
    res[tid] = d
    shp = [d[s]['sharpe'] for s in range(4)]
    rows.append(dict(trial=tid, mode=mode, signal=sig, CAGR=d[0]['CAGR'], sharpe=d[0]['sharpe'], maxDD=d[0]['maxDD'],
                     trades=d[0]['n_trades_closed'], sharpe_med4=float(np.median(shp)), CAGR_zero=d['cost_zero']['CAGR'],
                     CAGR_x2=d['cost_strict_x2']['CAGR'], flag_top20=d['n_flag_in_top20_avg'], avg_tgt=d['avg_targets'],
                     overlap=d['overlap_vs_surge']))
    print(tid, round(d[0]['CAGR'] * 100, 2), round(d[0]['sharpe'], 3), round(d[0]['maxDD'] * 100, 2), d[0]['n_trades_closed'])
tab = pd.DataFrame(rows)
b0 = base[0]
b_med4 = float(np.median([base[s]['sharpe'] for s in range(4)]))
tab['d_sharpe'] = tab['sharpe'] - b0['sharpe']
tab['d_CAGR_pp'] = (tab['CAGR'] - b0['CAGR']) * 100
tab['d_MDD_pp'] = (tab['maxDD'] - b0['maxDD']) * 100
tab['ok1_sharpe+0.05'] = tab['sharpe'] >= b0['sharpe'] + 0.05
tab['ok2_mdd'] = tab['maxDD'] >= b0['maxDD'] - 0.01
tab['ok3_med4'] = tab['sharpe_med4'] > b_med4
tab['ok4_trades'] = tab['trades'] >= 0.7 * b0['n_trades_closed']
tab['qualified'] = tab[['ok1_sharpe+0.05', 'ok2_mdd', 'ok3_med4', 'ok4_trades']].all(axis=1)
tab.to_csv(HERE / 'train_table.csv', index=False, float_format='%.5f')

# ---------------- 挑選（PREREG 第八節）
q = tab[tab['qualified']].sort_values('sharpe', ascending=False)
picked = []
for _, r in q.iterrows():
    if r['signal'] in {p['signal'] for p in picked}:
        continue
    picked.append(dict(trial=r['trial'], signal=r['signal'], sharpe=r['sharpe'], CAGR=r['CAGR'], maxDD=r['maxDD']))
    if len(picked) == 2:
        break
out = dict(prereg_sha256=(HERE / 'PREREG.sha256').read_text().split()[0], train_end=E, nav_end=NAV_END, acceptance=acc,
           chip_coverage_in_universe=cov, surge_train={str(k): v for k, v in base.items()}, surge_train_sharpe_med4=b_med4,
           surge_train_cost=base_cost, trials=res, picked=picked, n_qualified=int(len(q)))
(HERE / 'train_results.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float))
print('SURGE train', b0['CAGR'], b0['sharpe'], b0['maxDD'], b0['n_trades_closed'], 'med4', b_med4)
print('qualified', len(q)); print(picked)
print('done', round(time.time() - t0), 's')
