# MON-45：FINDINGS 數字逐項對照 MON-45 自算（recompute_*.csv、recompute_log.json）。執行：python3 -I -B mon45_findings_check.py
import json
import pandas as pd
O = '/home/user/-/research/tw_stock_selection/agents/data_monitor/mon45/'
P = pd.read_csv(O + 'recompute_periods.csv').set_index(['series', 'period'])
Y = pd.read_csv(O + 'recompute_by_year.csv').set_index(['series', 'year'])
T = pd.read_csv(O + 'recompute_trend_dst.csv', index_col=0)
L = json.load(open(O + 'recompute_log.json'))
bad = 0
def chk(name, fv, mine, tol):
    global bad
    ok = abs(fv - mine) <= tol
    bad += (not ok)
    print(('OK  ' if ok else '不符'), name, 'FINDINGS', fv, '自算', round(mine, 4))
F = {('2330', '2019_2026'): (1921, 108.7, 1.58, 0.53, 0.698, 0.556, -0.07), ('2330', '2008_2018'): (2715, 84.3, 1.70, 0.92, 0.555, 0.472, -0.06),
     ('2330', 'last3y'): (722, 124.2, 1.73, 0.48, 0.706, 0.564, -0.04), ('0050', '2019_2026'): (1917, 67.4, 1.14, 0.65, 0.567, 0.477, 0.07),
     ('0050', '2008_2018'): (980, 36.8, 0.94, 1.54, 0.355, 0.387, 0.11), ('0050', 'last3y'): (718, 90.0, 1.33, 0.52, 0.620, 0.522, 0.06),
     ('TAIEX', '2019_2026'): (1924, 40.1, 1.20, 2.32, 0.234, 0.360, 0.32), ('TAIEX', '2008_2018'): (2723, 48.7, 1.10, 1.24, 0.486, 0.405, -0.08),
     ('AI', '2019_2026'): (1923, 84.4, 3.17, 1.42, 0.467, 0.473, -0.12), ('NE', '2019_2026'): (1923, 50.5, 2.45, 1.65, 0.398, 0.451, -0.05)}
cols = ['n', 'absg_bp', 'rng_pct', 'VR', 'gapvar', 'share', 'corr']
tols = [0, 0.05, 0.005, 0.005, 0.0005, 0.0015, 0.005]
for k, v in F.items():
    for c, fv, tl in zip(cols, v, tols):
        chk(f'{k[0]} {k[1]} {c}', fv, P.loc[k, c], tl)
yr = {2019: (81, .81, .59), 2020: (116, .58, .77), 2021: (86, .75, .68), 2022: (125, .47, .66), 2023: (85, .47, .72), 2024: (127, .36, .76), 2025: (117, .52, .70), 2026: (134, .56, .66)}
for y, (a, b, c) in yr.items():
    chk(f'2330 {y} |g|bp', a, Y.loc[('2330', y), 'absg_bp'], 0.5); chk(f'2330 {y} VR', b, Y.loc[('2330', y), 'VR'], 0.005); chk(f'2330 {y} 跳空變異占比', c, Y.loc[('2330', y), 'gapvar'], 0.005)
e5 = {2015: .29, 2016: .32, 2017: .32, 2018: .46, 2019: .42, 2020: .52, 2021: .41, 2022: .55, 2023: .51, 2024: .56, 2025: .68, 2026: .63}
for y, v in e5.items():
    chk(f'0050 {y} 跳空變異占比', v, Y.loc[('0050', y), 'gapvar'], 0.005)
chk('TAIEX 2014 VR', 1.87, Y.loc[('TAIEX', 2014), 'VR'], 0.005); chk('TAIEX 2015 VR', 4.82, Y.loc[('TAIEX', 2015), 'VR'], 0.0051)
chk('TAIEX 2014 跳空變異占比', 0.35, Y.loc[('TAIEX', 2014), 'gapvar'], 0.005); chk('TAIEX 2015 跳空變異占比', 0.14, Y.loc[('TAIEX', 2015), 'gapvar'], 0.005)
tr = [('2330_absg', 'slope', 4.4e-4, 0.05e-4), ('2330_absg', 't', 3.1, 0.05), ('2330_absg', 'slope_ctrl', 1.9e-4, 0.05e-4), ('2330_absg', 't_ctrl', 1.4, 0.05),
      ('2330_share', 'slope', 0.0035, 0.00005), ('2330_share', 't', 0.96, 0.005), ('2330_ln_rng', 'slope', 0.027, 0.0005), ('2330_ln_rng', 't', 3.0, 0.05), ('2330_ln_rng', 't_ctrl', 1.3, 0.05),
      ('0050_share', 'slope', 0.019, 0.0005), ('0050_share', 't', 4.9, 0.05), ('0050_share', 'slope_ctrl', 0.014, 0.0005), ('0050_share', 't_ctrl', 3.4, 0.05),
      ('0050_absg', 'slope', 7.7e-4, 0.05e-4), ('0050_absg', 't', 5.8, 0.05), ('NE_share', 'slope', -0.0065, 0.00005), ('NE_share', 't', -1.8, 0.05),
      ('AI_share', 'slope', 0.0026, 0.00005), ('AI_share', 't', 0.66, 0.005),
      ('2330_share_summer', 'slope', -0.015, 0.0005), ('2330_share_summer', 't', -0.79, 0.005), ('0050_share_summer', 'slope', 0.005, 0.0005), ('0050_share_summer', 't', 0.26, 0.005),
      ('AI_share_summer', 'slope', 0.0, 0.0005), ('NE_share_summer', 'slope', -0.006, 0.0005)]
for r, c, fv, tl in tr:
    chk(f'趨勢/冬夏 {r} {c}', fv, T.loc[r, c], tl)
for k in ['2330_ln_rng_summer', '0050_ln_rng_summer', 'AI_ln_rng_summer', 'NE_ln_rng_summer']:
    chk(f'{k} |t|<0.8', 1, float(abs(T.loc[k, 't']) < 0.8), 0)
chk('AI−NE 2019–2026', 0.022, L['share_diff_mean_2019_2026'], 0.0005); chk('AI−NE 近3年', 0.049, L['share_diff_mean_last3y'], 0.0005); chk('AI−NE 2015–2018', 0.003, L['share_diff_mean_2008_2018'], 0.0005)
w = L['2330_2008_2018_winter_summer']; chk('2330 冬 share', 0.467, w['winter']['share'], 0.0005); chk('2330 夏 share', 0.474, w['summer']['share'], 0.0005)
w = L['0050_2008_2018_winter_summer']; chk('0050 冬 跳空變異占比', 0.445, w['winter']['gapvar'], 0.0005); chk('0050 夏', 0.308, w['summer']['gapvar'], 0.0005)
chk('AI 2019+ 平均檔數', 138, L['AI_n_2019+'], 0.5); chk('NE 2019+ 平均檔數', 163, L['NE_n_2019+'], 0.5)
chk('事件日前收不符', 0, L['event_prevclose_check'][0], 0); chk('事件日筆數', 12422, L['event_prevclose_check'][1], 0)
chk('主基準窗市場交易日', 725, L['cal_main_n'], 0)
print('不符項數', bad)
