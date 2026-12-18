#!/usr/bin/env python3
"""REP-S156 步驟 5：差異表。原報告數字取自 S156 FINDINGS.md／verdict.json 的文字（手抄於下），複核數字取自 rep_results.json、s4_edge.json。→ diff_table.csv"""
import json, csv
from pathlib import Path
HERE = Path(__file__).resolve().parent
R = json.load(open(HERE / 'rep_results.json')); f = R['factor']['B2']; a = R['account']; e = json.load(open(HERE / 's4_edge.json'))
P = lambda c, s: f[c][s]['mean'] * 100; Tt = lambda c, s: f[c][s]['t']
rows = [
 ('訊號月數', 248, f['n_months'], '月'),
 ('口徑 A 平均檔數', 458, round(f['mean_n_A']), '檔'), ('口徑 B 平均檔數', 449, round(f['mean_n_B']), '檔'),
 ('IC 2019 前（A）', 5.04, P('F2_A', 'PRE'), '%'), ('IC 2019 起（A）', 5.33, P('F2_A', 'LATE'), '%'), ('IC 差的 Welch t（A）', 0.23, f['F2_A']['LATE-PRE']['welch_t'], 't'),
 ('IC 2019 前（B）', 5.16, P('F2_B', 'PRE'), '%'), ('IC 差的 Welch t（B）', 0.14, f['F2_B']['LATE-PRE']['welch_t'], 't'),
 ('五分位差 2019 前（A）', 1.32, P('F1_A', 'PRE'), '%/月'), ('　t', 6.69, Tt('F1_A', 'PRE'), 't'), ('五分位差 2019 起（A）', 2.26, P('F1_A', 'LATE'), '%/月'), ('　t', 6.99, Tt('F1_A', 'LATE'), 't'),
 ('五分位差 前後差 Welch t（A）', 2.48, f['F1_A']['LATE-PRE']['welch_t'], 't'), ('五分位差 前後差 Welch t（B）', 2.54, f['F1_B']['LATE-PRE']['welch_t'], 't'),
 ('五分位差為正的年數（21 年）', 21, sum(v > 0 for v in f['F1_A']['yearly'].values()), '年'), ('最低年（2012）', 0.46, f['F1_A']['yearly']['2012'] * 100, '%/月'),
 ('任取 36 個月 F1 t 最小值', 1.73, f['roll36_F1_t_min'], 't'),
 ('標準化多空差 2019 前', 14.30, P('F4_A', 'PRE'), '%'), ('標準化多空差 2019 起', 19.60, P('F4_A', 'LATE'), '%'), ('　差的 Welch t', 1.57, f['F4_A']['LATE-PRE']['welch_t'], 't'),
 ('橫斷面標準差 2019 前', 9.07, P('S3_A', 'PRE'), '%'), ('橫斷面標準差 2019 起', 10.43, P('S3_A', 'LATE'), '%'), ('　比值', 1.15, f['S3_A']['ratio_LATE_PRE'], '倍'), ('　Welch t', 3.63, f['S3_A']['LATE-PRE']['welch_t'], 't'),
 ('≥+30% 比例 2019 前', 1.66, P('S4_A', 'PRE'), '%'), ('≥+30% 比例 2019 起', 2.50, P('S4_A', 'LATE'), '%'), ('　比值（門檻 1.5）', 1.507, f['S4_A']['ratio_LATE_PRE'], '倍'), ('　Welch t', 2.33, f['S4_A']['LATE-PRE']['welch_t'], 't'),
 ('　比值：算術上正確的 ≥30%（四捨五入到 1e-9）', 1.507, e['ge']['ratio'], '倍'), ('　比值：不含 2006～2007', 1.69, f['S4_A']['ratio_LATE_PREp'], '倍'),
 ('最高 20% 對 0050 2019 前', 0.76, P('LQ5_x50', 'PRE'), '%/月'), ('最高 20% 對 0050 2019 起', 0.56, P('LQ5_x50', 'LATE'), '%/月'),
 ('買進名單對 0050 2019 前', 2.96, P('L3_x50', 'PRE'), '%/月'), ('買進名單對 0050 2019 起', 5.15, P('L3_x50', 'LATE'), '%/月'),
 ('規則增量 未參與期', 1.82, P('RULE_INC', 'OOS'), '%/月'), ('規則增量 開發期', 3.69, P('RULE_INC', 'IS'), '%/月'), ('　差的 Welch t', 1.45, f['RULE_INC']['IS-OOS']['welch_t'], 't'),
 ('季線上前 10 名對股池 前後差 Welch t', 2.36, f['L2_xpool']['LATE-PRE']['welch_t'], 't'),
 ('覆蓋差 d（F1，2006～2010，B−A）', -0.05, f['d_cov_F1_2006_2010']['mean'] * 100, '%/月'), ('　成對 t', -0.59, f['d_cov_F1_2006_2010']['paired_t'], 't'),
 ('帳戶 2019 起 年化', 49.52, a['cagr_from_2018_end']['V_BRIDGE'] * 100, '%'), ('0050 同期年化', 28.82, a['cagr_from_2018_end']['e0050'] * 100, '%'),
 ('帳戶 2019 起 月超額×12', 16.87, a['LATE']['V_BRIDGE']['ann_excess'] * 100, '百分點'), ('　t', 2.33, a['LATE']['V_BRIDGE']['t'], 't'),
 ('扣最大 5 筆 年化', 43.64, a['ex_top5']['cagr'] * 100, '%'), ('扣最大 5 筆 月超額×12', 12.13, a['ex_top5']['ann_excess'] * 100, '百分點'), ('　t', 1.78, a['ex_top5']['t'], 't'),
 ('扣最大 10 筆 年化', 41.08, a['ex_top10']['cagr'] * 100, '%'), ('　t', 1.55, a['ex_top10']['t'], 't'),
 ('扣 2020、2021 月超額×12', 10.37, a['ex_2020_2021']['ann_excess'] * 100, '百分點'), ('　t', 1.51, a['ex_2020_2021']['t'], 't'),
 ('帳戶 未參與期 2008-02～2015-06 月超額×12', 1.37, a['OOS']['V_BRIDGE']['ann_excess'] * 100, '百分點'), ('　t', 0.76, a['OOS']['V_BRIDGE']['t'], 't'),
 ('2019 起進場筆數', 316, a['n_trades_late'], '筆'),
]
with open(HERE / 'diff_table.csv', 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['項目', '原報告', '複核', '差', '單位'])
    for n, x, y, u in rows: w.writerow([n, x, f'{y:.4f}', f'{y - x:+.4f}', u])
for n, x, y, u in rows: print(f'| {n} | {x} | {y:.3f} | {y - x:+.3f} | {u} |')
