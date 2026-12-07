# C3 Stage 1（D）MON-61 收件後：2.7 引擎驗收 → 4.1(a) σ* → 6.1 G1～G7；只算 D 窗；以凍結序列 CSV 為輸入（先核 sha＝FREEZE_C3.txt）。
import importlib.util, sys, json, datetime, math
import numpy as np, pandas as pd
ROOT = '/home/user/-/research/tw_stock_selection'; C3 = ROOT + '/agents/c3'; OUT = C3 + '/out_D'
spec = importlib.util.spec_from_file_location('c3_rules', C3 + '/code/c3_rules.py')
R = importlib.util.module_from_spec(spec); sys.modules['c3_rules'] = R; spec.loader.exec_module(R)
B = R.B14
# 0. 核對 FREEZE_C3.sha256 與凍結序列
for line in open(C3 + '/FREEZE_C3.sha256', encoding='utf-8'):
    if line.startswith('#') or not line.strip(): continue
    h, f = line.split(); assert R.file_sha256(C3 + '/' + f) == h, f
fz = {l.split('\t')[2]: l.split('\t')[6] for l in open(C3 + '/FREEZE_C3.txt', encoding='utf-8') if l.startswith('2026')}
df = pd.read_csv(OUT + '/series_D_returns_daily.csv', index_col='date', parse_dates=['date'], float_precision='round_trip')
r = {c: df[c].rename(None) for c in R.CELLS}
for c in R.CELLS:
    assert R.series_sha256(r[c]) == fz[c], f'{c} 序列 sha ≠ 凍結值'
base, s, e = R.SEG['D']['base'], R.SEG['D']['start'], R.SEG['D']['end']
D = B.Data(base)
IDX = D.IDX
rf = pd.Series(D.rf, index=IDX).reindex(r['C3-M1'].index)
assert not rf.isna().any()
out = dict(utc=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), window=[s, e], base=base)
# 1. 2.7 引擎驗收
ok27, md27 = R.engine_acceptance(D, r['C3-V'])
out['engine_acceptance_2_7'] = dict(ok=ok27, max_abs_diff=md27, tol=1e-12)
if not ok27:
    json.dump(out, open(OUT + '/metrics_D.json', 'w'), ensure_ascii=False, indent=1); raise SystemExit('2.7 引擎驗收不通過，停止')
# 2. 4.1(a) σ*
sig = {c: R.sigma_star(r[c], R.D_TRAIN[0], R.D_TRAIN[1], R.SEG['D']['n_days']) for c in R.CELLS}
out['sigma_star_4_1a'] = sig
# 3. 基準（D 窗）
b0050 = B.b_0050(D)['ret'].iloc[1:]
assert b0050.index.equals(r['C3-M1'].index)
out['B-0050'] = {k: v for k, v in B.metrics(b0050, rf, base).items() if k != 'yearly'}
cells = {}
for c in R.CELLS:
    bv = B.b_vol(D, sig[c])['ret'].iloc[1:]
    assert bv.index.equals(r[c].index)
    m = B.metrics(r[c], rf, base); mb = B.metrics(bv, rf, base)
    cv = B.compare(r[c], bv, rf, base, calendar=IDX); c0 = B.compare(r[c], b0050, rf, base, calendar=IDX)
    cells[c] = dict(metrics={k: v for k, v in m.items()}, bvol_sigma_star=sig[c],
                    bvol_metrics={k: v for k, v in mb.items() if k != 'yearly'},
                    vs_BVOL=dict(cagr_diff=m['cagr'] - mb['cagr'], mdd_daily_diff=m['mdd_daily'] - mb['mdd_daily'],
                                 mdd_monthend_diff=m['mdd_monthend'] - mb['mdd_monthend'], sharpe_diff_metrics=m['sharpe'] - mb['sharpe'],
                                 sharpe_ann_diff_LW=cv['sharpe_ann_diff'], vol_ratio=cv['vol_ratio']),
                    vs_B0050=dict(cagr_diff=m['cagr'] - out['B-0050']['cagr'], mdd_daily_diff=m['mdd_daily'] - out['B-0050']['mdd_daily'],
                                  mdd_monthend_diff=m['mdd_monthend'] - out['B-0050']['mdd_monthend'],
                                  sharpe_diff_metrics=m['sharpe'] - out['B-0050']['sharpe'], sharpe_ann_diff_LW=c0['sharpe_ann_diff'],
                                  vol_ratio=c0['vol_ratio']),
                    rho_vs_own_BVOL=float(np.corrcoef(r[c].to_numpy(float), bv.to_numpy(float))[0, 1]))
out['cells'] = cells
# 4. 6.1 G1～G7（c3_rules.gate_P0，原樣）
g, mM1 = R.gate_P0(D, r['C3-M1'], r['C3-T2'], sig['C3-M1'])
assert mM1['cagr'] == cells['C3-M1']['metrics']['cagr']
out['gate_6_1'] = g
out['gate_inputs'] = dict(cagr=mM1['cagr'], mdd_monthend=mM1['mdd_monthend'], n_loss_years=mM1['n_loss_years'], worst_year=mM1['worst_year'],
                          pos12_share=mM1['pos12_share'], sharpe=mM1['sharpe'], G6_sharpe_ann_diff=cells['C3-M1']['vs_BVOL']['sharpe_ann_diff_LW'],
                          G7_sharpe_T2=cells['C3-T2']['metrics']['sharpe'])
json.dump(out, open(OUT + '/metrics_D.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=float)
with open(OUT + '/sigma_star_D_rows.txt', 'w', encoding='utf-8') as f:
    f.write(f'# 4.1(a) σ* 凍結列草稿（{out["utc"]}；依 D-040「凍結物不改」，未追加至 FREEZE_C3.txt，待 MON／總監決定）\n')
    for c in R.CELLS:
        f.write(f'{out["utc"]}\tD\tBENCH01_TARGET_VOL_{c}＝{sig[c]:.4f}（來源：2008-01～2026-11，對數口徑；全精度 {sig[c]!r}；日數 4637）\tC3_SIGMA_C＝0.1500\n')
print('done')
