#!/usr/bin/env python3
"""MON-36 D1 逐表核對：由 results.json 重組 FINDINGS 第一～十節各表的數字序列，與 FINDINGS.txt 對應行抽出的數字逐一比對（四捨五入到 FINDINGS 的位數）。
python3 -I -B findings_targeted.py → findings_targeted.txt（覆寫本程式自己的輸出；log 追加 findings_targeted.log）"""
import json, re, time
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; S49 = HERE.parent
R = json.loads((S49 / 'results.json').read_text())
L = (S49 / 'FINDINGS.txt').read_text().splitlines()
C = R['cells']; F = R['families']; ALL = ['MA20', 'MA40', 'MA60', 'MA120', 'MA240', 'NONE']
num = lambda s: [float(x.replace(',', '').replace('−', '-')) for x in re.findall(r'[−\-+]?\d[\d,]*(?:\.\d+)?', s)]
pc = lambda v: v * 100
out = []; bad = []
def check(tag, line_pred, exp, skip_first=0):
    hits = [i for i, l in enumerate(L) if line_pred(l)]
    if len(hits) != 1:
        out.append(f'{tag}: 找不到唯一行（{len(hits)}）'); bad.append(tag); return
    toks = re.findall(r'[−\-+]?\d[\d,]*(?:\.\d+)?', L[hits[0]])[skip_first:]
    got = [(float(t.replace(',', '').replace('−', '-')), len(t.split('.')[1]) if '.' in t else 0) for t in toks]
    ok = True; diffs = []; pos = 0
    for i, e in enumerate(exp):          # 依序子序列比對：每個期望值要在上一個命中之後出現（四捨五入到 FINDINGS 位數、比絕對值）
        if e is None:
            continue
        j = pos
        while j < len(got) and not (abs(round(abs(e), got[j][1]) - abs(got[j][0])) <= 10 ** (-got[j][1]) * 0.501):
            j += 1
        if j >= len(got):
            diffs.append((i, round(e, 4))); continue
        pos = j + 1
    out.append(f'{tag}: 行 {hits[0]+1} {"OK" if not diffs and ok else "差異 " + str(diffs)}')
    if diffs or not ok:
        bad.append(tag)

# 第一節
check('一-1 訓練', lambda l: l.strip().startswith('訓練段 2008-01～2018-12：現行'),
      [2008, 1, 2018, 12, 60, 20, pc(F['train']['current_median']), 6, pc(F['train']['family_median']), 3, F['train']['P3_pp'], 3, F['train']['current_rank'], 6])
check('一-1 驗證', lambda l: l.strip().startswith('驗證段 2019-01～2026-10：現行'),
      [2019, 1, 2026, 10, pc(F['valid']['current_median']), pc(F['valid']['family_median']), 3, F['valid']['P3_pp'], 3, F['valid']['current_rank'], 6])
check('一-1 全期', lambda l: l.strip().startswith('全期（描述）：現行'),
      [pc(F['full']['current_median']), pc(F['full']['family_median']), F['full']['P3_pp'], F['full']['current_rank']])
NB = R['neighbours']
check('一-2', lambda l: l.strip().startswith('2. 家族很平'),
      [2, 6, pc(F['train']['family_min']), pc(F['train']['family_max']), (F['train']['family_max'] - F['train']['family_min']) * 100,
       pc(F['valid']['family_min']), pc(F['valid']['family_max']), (F['valid']['family_max'] - F['valid']['family_min']) * 100,
       40, NB['train']['current_minus_neighbour_pp']['MA40'], 120, NB['train']['current_minus_neighbour_pp']['MA120'],
       NB['valid']['current_minus_neighbour_pp']['MA40'], NB['valid']['current_minus_neighbour_pp']['MA120']])
v = C['MA20']['vs_current']['valid']
check('一-3', lambda l: l.strip().startswith('3. 逐格對現行'), [3, 5, 20, v['n_pos'], 20, v['median_pp']])
E = R['expectation']
check('一-4', lambda l: l.strip().startswith('4. 報酬預期'),
      [4, 20, pc(E['valid']['current_median']), pc(E['full']['current_median']), 120, pc(E['valid']['family120_median']), 10, pc(E['valid']['family120_p10']),
       pc(E['full']['family120_median']), 10, pc(E['full']['family120_p10'])])
# 第四節家族表
for k in ALL:
    c = C[k]; mp = c['main_path']
    exp = [None, pc(c['path_median']['train']), pc(c['path_min']['train']), pc(c['path_max']['train']), pc(c['path_median']['valid']), pc(c['path_min']['valid']),
           pc(c['path_max']['valid']), pc(c['path_median']['full']), pc(c['maxdd_median']['train']), pc(c['maxdd_median']['valid']),
           pc(mp['train']['CAGR']), pc(mp['valid']['CAGR']), pc(mp['full']['CAGR']), c['n_closed_median'], c['avg_npos_median'], c['avg_hold_days_median']]
    if k == 'NONE':
        exp = exp[1:]
    check(f'四 {k}', lambda l, k=k: (l.strip().startswith(k + ' ') or l.strip().startswith(k + '現行')) and '%（' in l, exp)
check('四 家族中位數', lambda l: l.strip().startswith('家族中位數 訓練'),
      [pc(F['train']['family_median']), pc(F['valid']['family_median']), pc(F['full']['family_median']), 120, pc(F['train']['all_paths_median']), 10, pc(F['train']['all_paths_p10']),
       pc(F['valid']['all_paths_median']), 10, pc(F['valid']['all_paths_p10']), pc(F['full']['all_paths_median']), 10, pc(F['full']['all_paths_p10'])])
check('四 MDD名次', lambda l: l.strip().startswith('現行 MDD 名次'), [1, F['train']['current_rank_maxdd'], F['valid']['current_rank_maxdd'], F['full']['current_rank_maxdd']])
SB = R['sensitivity']['v3|strict|B2（主路徑口徑，對照用）']
check('四 主路徑', lambda l: l.strip().startswith('主路徑口徑（描述，不判定）'),
      [pc(SB['valid']['current']), SB['valid']['rank'], 240, pc(SB['valid']['values']['MA240']), SB['valid']['p3_pp'], SB['train']['rank'], SB['train']['p3_pp'], 20, 5])
F5 = R['families_ma5_secondary']
check('四 子家族', lambda l: l.strip().startswith('次要子家族'),
      [5, F5['train']['current_rank'], pc(F5['train']['family_median']), F5['train']['P3_pp'], F5['valid']['current_rank'], pc(F5['valid']['family_median']), F5['valid']['P3_pp'],
       F5['full']['current_rank'], F5['full']['P3_pp']])
# 第五節
for k in ALL:
    if k == 'MA60':
        continue
    o = C[k]['vs_current']
    exp = [None, o['train']['n_pos'], 20, o['train']['median_pp'], o['train']['maxdd_median_pp'], o['train']['n_dd_shallower'],
           o['valid']['n_pos'], 20, o['valid']['median_pp'], o['valid']['maxdd_median_pp'], o['valid']['n_dd_shallower'],
           None, None, o['V1_1901_2312']['median_pp'], o['V2_2401_2610']['median_pp'], None, None, o['A_0801_1506']['median_pp'], o['B_1507_1812']['median_pp']]
    if k == 'NONE':
        exp = exp[1:]
    check(f'五 {k}', lambda l, k=k: l.strip().startswith(k + ' ') and '／20' in l and '|' in l, exp)
# 第六節
for tag, sg in (('2008-01～2015-06', 'A_0801_1506'), ('2015-07～2018-12', 'B_1507_1812'), ('2010-01～2018-12', 'C_1001_1812'), ('2016-03～2018-12', 'P_1603_1812'),
                ('2019-01～2023-12', 'V1_1901_2312'), ('2024-01～2026-10', 'V2_2401_2610')):
    f = F[sg]
    check(f'六 {tag}', lambda l, tag=tag: l.strip().startswith(tag + ' |') or l.strip().startswith(tag + ' |'.replace(' |', '|')) or (l.strip().startswith(tag) and '|' in l and '%' in l),
          [None, None, None, None, None, None, pc(f['current_median']), f['current_rank'], pc(f['family_median']), f['P3_pp']])
check('六 日曆天', lambda l: l.strip().startswith('驗證段日曆天口徑'),
      [pc(F['valid_cal']['current_median']), F['valid_cal']['current_rank'], pc(F['valid_cal']['family_median']), F['valid_cal']['P3_pp'],
       pc(F['full_cal']['current_median']), F['full_cal']['current_rank'], F['full_cal']['P3_pp']])
yr = R['yearly_family']
check('六 逐年名次', lambda l: l.strip().startswith('逐年現行名次'), [2008, 2026] + [yr[y]['current_rank'] for y in sorted(yr)])
lead = sorted(((yr[y]['current_minus_median_pp'], y) for y in yr), reverse=True)[:3]
out.append('六 領先最大三年（results 自算）：' + '、'.join(f'{y} +{d:.2f}' for d, y in lead))
LS = {k: C[k]['lists_main'] for k in ALL}
check('六 名單平均', lambda l: l.strip().startswith('名單統計（主路徑'),
      [0, 20, LS['MA20']['list_mean'], 40, LS['MA40']['list_mean'], 60, LS['MA60']['list_mean'], 120, LS['MA120']['list_mean'], 240, LS['MA240']['list_mean'], LS['NONE']['list_mean'],
       0, LS['MA20']['list_zero_months'], LS['MA40']['list_zero_months'], LS['MA60']['list_zero_months'], LS['MA120']['list_zero_months'], LS['MA240']['list_zero_months'],
       LS['NONE']['list_zero_months'], LS['MA60']['n_signal_months']])
check('六 below60', lambda l: '買進當下還原收盤 ≤ 60 日均線比例' in l,
      [None, None, None, None, None, None, None, None, 60, 20, pc(LS['MA20']['buys_below_ma60_frac']), 40, pc(LS['MA40']['buys_below_ma60_frac']), 120,
       pc(LS['MA120']['buys_below_ma60_frac']), 240, pc(LS['MA240']['buys_below_ma60_frac']), pc(LS['NONE']['buys_below_ma60_frac']), 0])
O = R['orig_s49']
check('六 原題對照', lambda l: l.strip().startswith('原 S49 對照'),
      [49, 2019, 20, 20, O['cells']['MA20']['orig_rank'], 40, O['cells']['MA40']['orig_rank'], 60, O['cells']['MA60']['orig_rank'], 120, O['cells']['MA120']['orig_rank'],
       240, O['cells']['MA240']['orig_rank'], O['cells']['NONE']['orig_rank']] + [O['cells'][k]['long_valid_cal_rank'] for k in ALL] + [O['spearman_orig_vs_long_valid_cal']]
      + [O['cells'][k]['long_train_rank'] for k in ALL] + [O['spearman_orig_vs_long_train']])
# 第七節
BT = R['bears_table']
for b, tag in (('2008', '2008 '), ('2011', '2011 '), ('2015', '2015 '), ('2018', '2018 '), ('2020上半', '2020上半'), ('2022', '2022 '), ('2024-07～2025-04', '2024-07～2025-04 |')):
    exp = [None] * (0 if b in ('2020上半',) else (1 if b != '2024-07～2025-04' else 4))
    if b == '2020上半':
        exp = [None]
    exp += [pc(BT['e0050'][b])]
    for k in ALL:
        exp += [pc(BT['cell_20_median'][k][b]), pc(BT['cell_main'][k][b])]
    exp += [pc(BT['family_median_of_cell_medians'][b]), BT['current_rank_shallow'][b]]
    check(f'七 {b}', lambda l, tag=tag: l.strip().startswith(tag.strip()) and '−' in l and '（' in l, exp)
# 第八節
FX = R['sensitivity']['costx2_20paths']['families']
check('八 訓練驗證', lambda l: l.strip().startswith('訓練：現行') and '41.39' in l,
      [pc(FX['train']['current_median']), FX['train']['current_rank'], pc(FX['train']['family_median']), FX['train']['P3_pp'],
       pc(FX['valid']['current_median']), FX['valid']['current_rank'], pc(FX['valid']['family_median']), FX['valid']['P3_pp'],
       pc(FX['full']['current_median']), FX['full']['current_rank'], FX['full']['P3_pp']])
x2 = {k: C[k]['costx2_path_median'] for k in ALL}
hits = [i for i, l in enumerate(L) if '各格 ×2 中位數' in l]
seqline = L[hits[0]] + L[hits[0] + 1]
got = num(seqline)
exp = []
for k in ALL:
    exp += ([float(k[2:])] if k != 'NONE' else []) + [pc(x2[k]['train']), pc(x2[k]['valid']), pc(x2[k]['full'])]
exp = [20, 2] + exp
dif = [(i, e, g) for i, (e, g) in enumerate(zip(exp, got)) if e is not None and abs(round(e, 2) - g) > 0.0051]
out.append(f'八 各格×2: {"OK" if not dif else dif}'); bad += ['八 各格×2'] if dif else []
out.append('八 標籤 ×2：' + json.dumps(R['sensitivity']['costx2_20paths']['vs_current_labels'], ensure_ascii=False) + ' 判定 ' + R['sensitivity']['costx2_20paths']['verdict'])
# 第九節
for key, tag in (('v2|strict|B2（主路徑口徑）', 'v2（全期漲跌幅 10%）'), ('v3|strict|MASK（主路徑口徑）', 'v3 MASK（V_MASK 分數）')):
    s = R['sensitivity'][key]
    pre = [2, 10] if key.startswith('v2') else [3]
    check(f'九 {tag}', lambda l, tag=tag: l.strip().startswith(tag),
          pre + [pc(s['train']['current']), s['train']['rank'], s['train']['p3_pp'], pc(s['valid']['current']), s['valid']['rank'], s['valid']['p3_pp'], s['full']['p3_pp'], 3])
check('九 B2對照', lambda l: l.strip().startswith('v3 B2 主路徑口徑（對照）'), [3, 2, SB['train']['p3_pp'], SB['train']['rank'], SB['valid']['p3_pp'], SB['valid']['rank']])
# 第十節
D = R['sensitivity']['data05_C_1001_1812']
check('十 DATA-05', lambda l: l.strip().startswith('DATA-05（2010-01～2018-12'),
      [5, 2010, 1, 2018, 12, 2008, 2009, 40, pc(F['C_1001_1812']['current_median']), D['rank'], D['P3_pp']])
dv = {k: C[k]['main']['train_valid']['驗證_2019-01～2026-10']['dsr'] for k in ALL}
check('十 DSR', lambda l: l.strip().startswith('DSR（主路徑'),
      [4480, 0.25, None, dv['MA60'], 20, dv['MA20'], 40, dv['MA40'], 120, dv['MA120'], 240, dv['MA240'], dv['NONE']])
out.append('十 DSR 訓練（results）：' + json.dumps({k: C[k]['main']['train_valid']['訓練_2008-01～2018-12']['dsr'] for k in ALL}))
# 十三-7 段首淨值
sn = C['MA60']['main']['seg_start_nav']
check('十三-7', lambda l: '現行主路徑段首淨值' in l, [7, None, sn['train'], 2015, 7, sn['B_1507_1812'], sn['valid'], 100])
txt = '\n'.join(out) + f'\n\n不符項：{bad}\n'
(HERE / 'findings_targeted.txt').write_text(txt, encoding='utf-8')
with open(HERE / 'findings_targeted.log', 'a', encoding='utf-8') as f:
    f.write(time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()) + f' bad={bad}\n')
print(txt)
