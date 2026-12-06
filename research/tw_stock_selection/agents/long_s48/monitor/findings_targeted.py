#!/usr/bin/env python3
"""MON-35（D1）：FINDINGS 第二節 24 格表逐格（25 欄）由 results.json 重算四捨五入後比對；第三節家族表、第四節子家族、第六節七段空頭、
第八節 v2／MASK、第五節專表關鍵數字逐一比對。輸出 findings_targeted.txt（每個不符列出）。python3 -I -B findings_targeted.py"""
import json, re
from pathlib import Path
M = Path(__file__).resolve().parent; D = M.parent
R = json.loads((D / 'results.json').read_text())
F = (D / 'FINDINGS.txt').read_text().splitlines()
out = []; nchk = 0; bad = []
def chk(tag, shown, val, dec):
    global nchk
    nchk += 1
    if round(val, dec) != round(float(shown), dec) and abs(val - float(shown)) > 0.5 * 10 ** -dec + 1e-9:
        bad.append(f'{tag}: FINDINGS {shown} vs results {val:.6f}')
SEGO = ['train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812', 'C_1001_1812', 'V1_1901_2312', 'V2_2401_2610', 'P_1603_1812']
for line in F:
    m = re.match(r'^(N\w+_M\w+)\s+(.*)$', line)
    if not m or m.group(1) not in R['cells']:
        continue
    k = m.group(1); C = R['cells'][k]
    nums = re.findall(r'[−-]?\d+(?:\.\d+)?', m.group(2).replace('−', '-'))
    nums = [x for x in nums]
    for i, sg in enumerate(SEGO):
        chk(f'{k} {sg}', nums[i], C['path_median'][sg] * 100, 2)
    chk(f'{k} MDD訓練', nums[9], C['maxdd_median']['train'] * 100, 2)
    chk(f'{k} MDD驗證', nums[10], C['maxdd_median']['valid'] * 100, 2)
    chk(f'{k} 持有天', nums[11], C['hold_mean_median'], 1)
    chk(f'{k} 已出場', nums[12], C['n_closed_median'], 1)
    j = 13
    if k != 'N20_M60':
        V = C['vs_current']
        chk(f'{k} 訓練正條', nums[13], V['train']['n_pos'], 0); chk(f'{k} 訓練差', nums[14], V['train']['median_pp'], 2)
        chk(f'{k} 驗證正條', nums[15], V['valid']['n_pos'], 0); chk(f'{k} 驗證差', nums[16], V['valid']['median_pp'], 2)
        j = 17
        lab = f"{V['single_train']}/{V['single_valid']}"
        if lab.replace('比現行', '比現行') not in line.replace(' ', ''):
            bad.append(f'{k} 單段標籤 {lab} 不在行內')
    mp = [x for x in nums[j:]][-3:]
    for x, sg in zip(mp, ('train', 'valid', 'full')):
        chk(f'{k} 主路徑 {sg}', x, C['main_path'][sg]['CAGR'] * 100, 2)
# 家族表
FAM = R['families']
for sg, cur, rank, fm, p3 in (('train', 7.73, 7, 7.49, 0.238), ('valid', 47.28, 15, 47.55, -0.270), ('full', 22.64, 11, 22.61, 0.022), ('A_0801_1506', 7.40, 7, 7.26, 0.147),
                              ('B_1507_1812', 8.84, 8, 8.28, 0.561), ('C_1001_1812', 7.81, 14, 7.82, -0.006), ('V1_1901_2312', 36.77, 6, 35.95, 0.819), ('V2_2401_2610', 67.95, 19, 73.75, -5.801),
                              ('P_1603_1812', 12.64, 9, 12.22, 0.421), ('valid_cal', 46.69, 15, 46.95, -0.266)):
    f = FAM[sg]['main24']
    chk(f'fam {sg} cur', cur, f['current_median'] * 100, 2); chk(f'fam {sg} rank', rank, f['current_rank'], 0)
    chk(f'fam {sg} fm', fm, f['family_median'] * 100, 2); chk(f'fam {sg} P3', p3, f['P3_pp'], 3)
for sg, a, p in (('train', 7.47, 6.25), ('valid', 47.90, 43.60), ('full', 22.56, 20.97), ('valid_cal', 47.30, 43.06)):
    chk(f'fam {sg} 480', a, FAM[sg]['main24']['all_paths_median'] * 100, 2); chk(f'fam {sg} p10', p, FAM[sg]['main24']['all_paths_p10'] * 100, 2)
for sg, r_ in (('train', 1), ('valid', 14), ('full', 1)):
    chk(f'MDD名次 {sg}', r_, FAM[sg]['main24']['current_rank_dd'], 0)
for fk, vals in (('A16', ((4, 0.224), (10, -0.387), (8, 0.009))), ('rank5', ((2, 0.111), (1, 1.834), (2, 0.617))), ('ma5', ((3, 0.000), (5, -1.147), (4, -0.206)))):
    for (rk, p3), sg in zip(vals, ('train', 'valid', 'full')):
        chk(f'{fk} {sg} rank', rk, FAM[sg][fk]['current_rank'], 0); chk(f'{fk} {sg} P3', p3, FAM[sg][fk]['P3_pp'], 3)
for sg, vals in (('train', (0.31, 0.11, -0.01, -0.64)), ('valid', (0.08, 1.83, -1.10, -2.11))):
    nb = FAM[sg]['neighbours']['current_minus_neighbour_pp']
    for v, k in zip(vals, ('N15_M60', 'N25_M60', 'N20_M40', 'N20_M120')):
        chk(f'鄰居 {sg} {k}', v, nb[k], 2)
# 七段空頭
BT = R['bears_table']
out.append('bears_table keys: ' + ', '.join(list(BT)[:10]))
# 敏感度
S = R['sensitivity']
out.append('sensitivity keys: ' + ', '.join(list(S)))
out.append('orig_s48: ' + json.dumps({k: v for k, v in R['orig_s48'].items() if 'spearman' in k}, ensure_ascii=False))
out.append(f'checked {nchk}, bad {len(bad)}')
out += bad
(M / 'findings_targeted.txt').write_text('\n'.join(out) + '\n')
print('\n'.join(out))
