#!/usr/bin/env python3
"""S124 事後分析（驗證之後才寫；只描述，不改判定、不換格）。python3 -I -B posthoc.py → results_posthoc.json"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import s124lib as L, run_s124 as R

allc, tw, e50, divp, cal_all = R.base()
cyc = L.cycles(allc, tw, divp, cal_all)
out = {'note': '驗證後才做，只描述。凍結格 N40 的判定以 results.json 為準。'}
# 1. 六格在驗證期（事後）
out['valid_all_grids(事後)'] = {}
for g in L.GRIDS:
    df, tr, s = R.run_cell(allc, e50, cyc, g, *L.VALID)
    _, _, s2 = R.run_cell(allc, e50, cyc, g, *L.VALID, cost_mult=2.0)
    out['valid_all_grids(事後)'][g] = {k: s[k] for k in ('ann_excess', 'sw_t', 'sw_mean_daily_ex_bp', 'n_switch_in', 'n_rolls', 'tx_days', 'years_positive', 'total_cost')} | {
        'ann_excess_cost_x2': s2['ann_excess'], 'maxDD': s['strat']['maxDD'], 'yearly_excess': {y: v['excess'] for y, v in s['yearly'].items()}}
# 2. 超額貼水水準：訓練 vs 驗證；估計誤差
def tab(lo, hi, w):
    x = pd.DataFrame([{'sig': c['sig'], 'idx': c['index_sig'], 'basis': c[w]['basis'], 'est': c[w]['est_div'], 'real': c[w]['realized_div_expost'], 'm': int(c[w]['contract'][6:8])}
                      for c in cyc if c[w] and pd.Timestamp(lo) <= c['sig'] <= pd.Timestamp(hi) and c[w]['realized_div_expost'] is not None])
    x['ex_est'] = (x['basis'] - x['est']) / x['idx']; x['ex_real'] = (x['basis'] - x['real']) / x['idx']
    season = x['m'].isin([7, 8, 9])
    f = lambda d: {'n': int(len(d)), 'mean_basis_pct': float((d['basis'] / d['idx']).mean() * 100), 'mean_est_div_pct': float((d['est'] / d['idx']).mean() * 100),
                   'mean_real_div_pct': float((d['real'] / d['idx']).mean() * 100), 'mean_excess_vs_est_pct': float(d['ex_est'].mean() * 100),
                   'mean_excess_vs_real_pct': float(d['ex_real'].mean() * 100), 'share_excess_est_gt_0.4pct': float((d['ex_est'] > 0.004).mean()),
                   'share_excess_real_gt_0': float((d['ex_real'] > 0).mean()), 'mae_est_pts': float((d['est'] - d['real']).abs().mean()),
                   'mean_est_minus_real_pts': float((d['est'] - d['real']).mean())}
    by_year = {str(y): {'excess_vs_real_pct_sum': float(g['ex_real'].sum() * 100), 'excess_vs_est_pct_sum': float(g['ex_est'].sum() * 100), 'n': int(len(g))} for y, g in x.groupby(x['sig'].dt.year)}
    return {'all': f(x), '除息季契約(7,8,9月)': f(x[season]), '其他月份': f(x[~season]), 'by_year': by_year}
out['excess_level'] = {w: {'train': tab(*L.TRAIN, w), 'valid': tab(*L.VALID, w)} for w in ('near', 'next')}
# 3. 若事前就知道實際除息點數（偷看版，上限參考）：用 realized 取代估計
cyc_pf = L.cycles(allc, tw, divp, cal_all)
for c in cyc_pf:
    for w in ('near', 'next'):
        if c[w] and c[w]['realized_div_expost'] is not None:
            c[w]['excess_pct'] = (c[w]['basis'] - c[w]['realized_div_expost']) / c['index_sig']
out['perfect_foresight_div(偷看版，只當上限參考)'] = {}
for g in ('N00', 'N20', 'N40'):
    for nm, per in (('train', L.TRAIN), ('valid', L.VALID)):
        df, tr, s = R.run_cell(allc, e50, cyc_pf, g, *per)
        out['perfect_foresight_div(偷看版，只當上限參考)'][g + '_' + nm] = {k: s[k] for k in ('ann_excess', 'sw_t', 'n_switch_in', 'tx_days', 'years_positive')}
# 4. 凍結格三筆交易細節
res = json.loads((L.HERE / 'results.json').read_text())
det = []
for t in res['trades']:
    for c in cyc:
        if c['near'] and c['near']['contract'] in t['contracts']:
            n = c['near']
            det.append({'contract': n['contract'], 'sig': c['sig'], 'index': c['index_sig'], 'fut': n['fut_sig'], 'basis': n['basis'], 'est_div': n['est_div'], 'real_div': n['realized_div_expost'],
                        'excess_vs_est_pct': n['excess_pct'] * 100, 'excess_vs_real_pct': (n['basis'] - n['realized_div_expost']) / c['index_sig'] * 100})
out['frozen_trades_detail'] = det
# 5. 只算 TX 對「加權＋實際除息」（把 0050 與加權的追蹤差拿掉）：全部 near 週期，執行日→下次執行日
px = allc.set_index(['contract', 'date'])['close']
twr = (tw / tw.shift(1) - 1); trr = twr + (divp['pts'] / divp['prev_index']).reindex(twr.index).fillna(0.0)
rows = []
for i, c in enumerate(cyc[:-1]):
    k = c['near']['contract']; a, b = c['exe'], cyc[i + 1]['exe']
    rows.append({'exe': a, 'tx': px[(k, b)] / px[(k, a)] - 1, 'ttr': float((1 + trr.loc[a:b].iloc[1:]).prod() - 1), 'e50': float(e50[:b].iloc[-1] / e50[:a].iloc[-1] - 1), 'ex_pct': c['near']['excess_pct']})
x = pd.DataFrame(rows); x['carry'] = x['tx'] - x['ttr']
def cs(d):
    return {'n': int(len(d)), 'mean_tx_minus_taiexTR_pct': float(d['carry'].mean() * 100), 't': L.tstat(d['carry']), 'ann_pct': float(d['carry'].mean() * 12 * 100),
            'mean_taiexTR_minus_0050_pct': float((d['ttr'] - d['e50']).mean() * 100), 'ann_taiexTR_minus_0050_pct': float((d['ttr'] - d['e50']).mean() * 12 * 100)}
out['monthly_carry_near(TX 對 加權含息；未扣成本)'] = {
    'train_all': cs(x[x['exe'] <= L.TRAIN[1]]), 'valid_all': cs(x[x['exe'] > L.TRAIN[1]]),
    'train_signal_gt0.4pct': cs(x[(x['exe'] <= L.TRAIN[1]) & (x['ex_pct'] > 0.004)]), 'valid_signal_gt0.4pct': cs(x[(x['exe'] > L.TRAIN[1]) & (x['ex_pct'] > 0.004)]),
    'train_signal_le0.4pct': cs(x[(x['exe'] <= L.TRAIN[1]) & (x['ex_pct'] <= 0.004)]), 'valid_signal_le0.4pct': cs(x[(x['exe'] > L.TRAIN[1]) & (x['ex_pct'] <= 0.004)]),
    'valid_by_year': {str(y): cs(g) for y, g in x[x['exe'] > L.TRAIN[1]].groupby(x['exe'].dt.year)}}
R.dump(out, L.HERE / 'results_posthoc.json')
print(json.dumps(L.rnd(out, 4), ensure_ascii=False, indent=1))
