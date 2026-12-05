#!/usr/bin/env python3
"""S132 框架對帳：用 combo_engine 重現 SURGE 正式數字，並做引擎結構檢查（不看任何組合的績效）。
用法：python3 -I -B reconcile.py  → reconcile.json
檢查：
 R1 mode='surge' 標準路徑（100 萬、位移 0）＝ 2019 起 48.86%、全期 34.46%、最大回撤 −31.61%、已出場 381 筆；逐日淨值對 navs_official.csv.gz 的 E0|W10_70 差 0（四捨五入到分）。
 R2 20 條路徑（60／80／100／150／200 萬 × 位移 0～3）2019 起中位數 46.42%。
 R3 mode='zsum' 只放 SURGE（z 分數是單調轉換）→ 名單與淨值應與 R1 逐日相同。
 R4 配置層：allocate(fixed, SURGE 100%) 的累積報酬＝SURGE 日淨值；兩部位固定 50/50、零成本的手算對照（合成資料）。
 R5 週頻結構檢查（只到 2021-12-31，只報訊號列數與交易筆數，不報報酬）。
"""
import json, sys, time, resource
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import combo_engine as CE

t0 = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
out = {}
ctx = CE.setup_official()
st = ctx.stlib
print('loaded', round(time.time() - t0), 's', rss(), 'MB', flush=True)

# R1
Sg = CE.make_signal_combo(ctx)
nav, lg, stt = CE.simulate(ctx, Sg)
off = pd.read_csv(CE.NAV, parse_dates=['date']).set_index('date')[CE.SURGE_COL]
mine = nav.loc[ctx.D0:].round(2)
j = pd.concat([mine.rename('a'), off.rename('b')], axis=1)
r1 = dict(cagr_since2019=st.cagr(nav, ctx.D19, ctx.DE), cagr_full=st.cagr(nav, ctx.D0, ctx.DE), maxdd=st.maxdd(nav, ctx.D0, ctx.DE),
          n_closed=int((lg['why'] != 'open_end').sum()), days_compared=int(j.dropna().shape[0]), days_missing=int(j.isna().any(axis=1).sum()),
          max_abs_diff_vs_official=float((j['a'] - j['b']).abs().max()), end=str(ctx.DE.date()))
r1['pass'] = bool(abs(r1['cagr_since2019'] - 0.4886) <= 5e-5 and abs(r1['cagr_full'] - 0.3446) <= 5e-5 and abs(r1['maxdd'] + 0.3161) <= 5e-5
                  and r1['n_closed'] == 381 and r1['max_abs_diff_vs_official'] == 0 and r1['days_missing'] == 0)
out['R1_official_standard_path'] = r1
print('R1', r1, flush=True)

# R2
paths = {}
for s in range(4):
    Sgs = CE.make_signal_combo(ctx, shift=s)
    for cap in (6e5, 8e5, 1e6, 1.5e6, 2e6):
        n_, _, _ = CE.simulate(ctx, Sgs, capital=cap)
        paths[f'{int(cap/1e4)}萬|+{s}'] = st.cagr(n_, ctx.D19, ctx.DE)
    del Sgs
med = float(np.median(list(paths.values())))
out['R2_20_paths'] = dict(median_since2019=med, paths=paths, pass_=bool(abs(med - 0.4642) <= 5e-5))
print('R2', med, flush=True)

# R3
Sz = CE.make_signal_combo(ctx, extra={}, weights={'SURGE': 1.0}, mode='zsum')
navz, lgz, _ = CE.simulate(ctx, Sz)
same_targets = [a['targets'] for a in Sz['info']] == [a['targets'] for a in Sg['info']]
out['R3_zsum_surge_only'] = dict(same_targets=bool(same_targets), max_abs_nav_diff=float((navz - nav).abs().max()),
                                 pass_=bool(same_targets and float((navz - nav).abs().max()) == 0.0))
print('R3', out['R3_zsum_surge_only'], flush=True)

# R4
r = off.pct_change().dropna()
a = CE.allocate(r.to_frame('SURGE'), 'fixed', {'SURGE': 1.0})
eq = (1 + a['ret']).cumprod() * off.iloc[0]
d4a = float((eq - off.reindex(eq.index)).abs().max() / off.max())
rng = np.random.default_rng(0)
idx = pd.bdate_range('2020-01-01', periods=300)
X = pd.DataFrame(rng.normal(0.0005, 0.01, (300, 2)), index=idx, columns=['A', 'B'])
b = CE.allocate(X, 'fixed', {'A': 0.5, 'B': 0.5}, rebal='M')
# 手算：每月第一天回到 50/50，月內買進持有
hand = []
for _, g in X.groupby(idx.to_period('M')):
    e = (1 + g).cumprod()
    v = 0.5 * e['A'] + 0.5 * e['B']
    hand.append(v / v.shift(1).fillna(1.0) - 1)
hand = pd.concat(hand)
d4b = float((b['ret'] - hand).abs().max())
iv = CE.allocate(X, 'invvol', lookback=20, rebal='M', cost_bps={'A': 10, 'B': 10})
out['R4_allocation'] = dict(surge100_rel_max_diff=d4a, fixed5050_vs_hand_max_diff=d4b,
                            invvol_weights_sum_ok=bool(np.allclose(iv[['w_A', 'w_B']].sum(axis=1).values, 1.0, atol=1e-9)),
                            invvol_cost_total=float(iv['cost'].sum()), pass_=bool(d4a < 1e-9 and d4b < 1e-12))
print('R4', out['R4_allocation'], flush=True)

# R5（只到 2021，不報報酬）
Sw = CE.make_signal_combo(ctx, freq='weekly', end='2021-12-31')
navw, lgw, stw = CE.simulate(ctx, Sw)
Sm = CE.make_signal_combo(ctx, end='2021-12-31')
navm, lgm, _ = CE.simulate(ctx, Sm)
out['R5_weekly_structure_to_2021'] = dict(weekly_signal_rows=len(Sw['info']), monthly_signal_rows=len(Sm['info']),
                                          weekly_trades=int(len(lgw)), monthly_trades=int(len(lgm)),
                                          weekly_first=Sw['info'][0]['sig_date'], weekly_last=Sw['info'][-1]['sig_date'],
                                          note='只報結構，不報報酬（避免在事前登記前看訓練期績效）')
print('R5', out['R5_weekly_structure_to_2021'], flush=True)
out['all_pass'] = bool(r1['pass'] and out['R2_20_paths']['pass_'] and out['R3_zsum_surge_only']['pass_'] and out['R4_allocation']['pass_'])
out['code_sha256'] = {f: CE.sha(HERE / f) for f in ('combo_engine.py', 'reconcile.py')}
out['peak_mb'] = rss(); out['secs'] = round(time.time() - t0)
(HERE / 'reconcile.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
print('done', out['all_pass'], out['secs'], 's', out['peak_mb'], 'MB')
