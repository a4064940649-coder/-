#!/usr/bin/env python3
"""MON-32（D1 逐表）：由 results.json 重新產生 FINDINGS 第二～八節各表的數字，與 FINDINGS 同列數字逐個比對（同順序），列出不符。輸出 findings_targeted.txt。"""
import json, re
from pathlib import Path
M = Path(__file__).resolve().parent; D = M.parent
R = json.loads((D / 'results.json').read_text()); C = R['cells']; F = R['families']
FT = (D / 'FINDINGS.txt').read_text().splitlines()
out = []; bad = 0
nums = lambda s: [float(x.replace(',', '')) for x in re.findall(r'[-−+]?\d[\d,]*(?:\.\d+)?', s.replace('−', '-'))]
def check(prefix, expect, note=''):
    global bad
    rows = [l for l in FT if l.startswith(prefix)]
    if not rows:
        out.append(f'?? 找不到列 {prefix}'); bad += 1; return
    got = nums(rows[0][len(prefix):])
    ok = len(got) >= len(expect) and all(abs(g - e) <= 0.0051 + 1e-9 or (abs(e) >= 100 and abs(g - e) <= 0.51) for g, e in zip(got, expect))
    if not ok:
        bad += 1
    out.append(('OK ' if ok else 'XX ') + prefix + ' ' + note + '\n   FINDINGS: ' + str(got[:len(expect)]) + '\n   results : ' + str([round(e, 3) for e in expect]))
p = lambda x: x * 100
SEGS = ['train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812', 'C_1001_1812', 'V1_1901_2312', 'V2_2401_2610']
for k, c in C.items():
    e = [p(c['path_median'][s]) for s in SEGS] + [p(c['maxdd_median']['train']), p(c['maxdd_median']['valid']), c['calmar_median']['train'], c['calmar_median']['valid']]
    if c['vs_current']:
        v = c['vs_current']; e += [v['train']['n_pos'], v['train']['median_pp'], v['valid']['n_pos'], v['valid']['median_pp']]
        mp = c['main_path']; e += [p(mp['train']['CAGR']), p(mp['valid']['CAGR']), p(mp['full']['CAGR']), p(mp['full']['maxDD'])]
        e = [abs(x) if False else x for x in e]
    else:
        mp = c['main_path']; e += [p(mp['train']['CAGR']), p(mp['valid']['CAGR']), p(mp['full']['CAGR']), p(mp['full']['maxDD'])]
    pre = f'{k:<13} ' if len(k) < 13 else k + ' '
    rows = [l for l in FT if l.startswith(k + ' ') and '|' in l]
    if rows:
        got = nums(rows[0][len(k):])
        # 去掉格名裡被誤抓的數字已由切片處理
        ok = all(abs(g - x) <= 0.0051 + 1e-9 for g, x in zip(got, e)) and len(got) >= len(e)
        bad += (not ok)
        out.append(('OK ' if ok else 'XX ') + k + '\n   FINDINGS: ' + str(got[:len(e)]) + '\n   results : ' + str([round(x, 3) for x in e]))
        if c['vs_current']:
            v = c['vs_current']
            out.append(f"   標籤：{v['label']}｜{v['risk_label']}｜{v['risk_note']}｜候選 {v['improvement_candidate']}｜驗證單段 {v['single_valid']['label']}／訓練單段 {v['single_train']['label']}"
                       f"｜MDD差 訓練 {v['train']['maxdd_median_pp']:.2f} 驗證 {v['valid']['maxdd_median_pp']:.2f}｜Calmar 訓練 {v['train']['calmar_n_pos']}/{v['train']['calmar_median']:+.3f} 驗證 {v['valid']['calmar_n_pos']}/{v['valid']['calmar_median']:+.3f}"
                       f"｜子段 V1 {v['V1_1901_2312']['median_pp']:+.2f} V2 {v['V2_2401_2610']['median_pp']:+.2f} A {v['A_0801_1506']['median_pp']:+.2f} B {v['B_1507_1812']['median_pp']:+.2f}")
# 家族表
names = {'train': '訓練 08-01～18-12', 'valid': '驗證 19-01～26-10', 'full': '全期（描述）', 'A_0801_1506': '08-01～15-06', 'B_1507_1812': '15-07～18-12',
         'C_1001_1812': '10-01～18-12（DATA-05）', 'V1_1901_2312': '19-01～23-12', 'V2_2401_2610': '24-01～26-10'}
for s, nm in names.items():
    f = F[s]
    e = [p(f['current_median']), f['current_rank_return'], f['current_rank_maxdd'], f['current_rank_calmar'], p(f['family_median']), p(f['family_min']), p(f['family_max'])]
    e2 = [f['P3_pp'], f['current_calmar'], f['family_calmar_median'], p(f['P3_calmar_rel']), p(f['all_paths_median']), p(f['all_paths_p10']), p(f['all_paths_maxdd_median']), p(f['all_paths_maxdd_deepest10'])]
    rows = [l for l in FT if l.startswith(nm)]
    got = nums(rows[0][len(nm):]) if rows else []
    gotnb = [g for g in got]
    # 名字中的 08、01 等已切掉；best 名稱含數字（S100_D8）需移除
    line = rows[0][len(nm):] if rows else ''
    line2 = re.sub(r'S\d+_D\d+', ' ', line)
    got = nums(line2)
    exp = e + e2
    ok = all(abs(g - x) <= 0.0051 + 1e-9 for g, x in zip(got, exp))
    bad += (not ok)
    out.append(('OK ' if ok else 'XX ') + nm + f"  best={f['best']} code={f['verdict_code']}\n   FINDINGS: " + str(got[:len(exp)]) + '\n   results : ' + str([round(x, 3) for x in exp]))
for s in ('valid_cal', 'full_cal'):
    f = F[s]; out.append(f"   {s}: 現行 {p(f['current_median']):.2f} 名次 {f['current_rank_return']} 回撤 {f['current_rank_maxdd']} Calmar {f['current_rank_calmar']} 家族 {p(f['family_median']):.2f} [{p(f['family_min']):.2f},{p(f['family_max']):.2f}] P3 {f['P3_pp']:+.3f}")
for s in ('train', 'valid'):
    out.append(f"   子家族 {s}: {F[s]['sub_rank']}；B 段 {F['B_1507_1812']['sub_rank']}；次要 Calmar {s} 現行 {F[s]['current_calmar_fullmdd']:.3f} 家族 {F[s]['family_calmar_fullmdd_median']:.3f}")
mg = R['marginal']
out.append('   marginal ' + json.dumps({s: {k: {kk: round(vv * (100 if 'calmar' not in k else 1), 3) for kk, vv in v.items()} for k, v in mg[s].items()} for s in mg}, ensure_ascii=False))
o = R['orig_s47']; out.append(f"   Spearman 報酬 原→長驗(日曆) {o['spearman_return_orig_vs_long_valid_cal']:.3f} 原→長訓 {o['spearman_return_orig_vs_long_train']:.3f}；Calmar {o['spearman_calmar_orig_vs_long_valid']:.3f} {o['spearman_calmar_orig_vs_long_train']:.3f}")
out.append(f"   原題 現行 {o['cells']['S70_D10']['orig_2019_median']*100:.2f} → {o['cells']['S70_D10']['long_valid_cal_median']*100:.2f}；S100_D8 {o['cells']['S100_D8']['orig_2019_median']*100:.2f} → {o['cells']['S100_D8']['long_valid_cal_median']*100:.2f} 長訓名次 {o['cells']['S100_D8']['long_train_rank']} 長驗名次 {o['cells']['S100_D8']['long_valid_cal_rank']}")
# 七段空頭
B = R['bears_table']; BK = list(B['current_main'])
for b in BK:
    out.append(f"   bear {b}: 現行主 {p(B['current_main'][b]):.2f} 20中 {p(B['current_20_median'][b]):.2f} 家族中中 {p(B['family_median_of_cell_medians'][b]):.2f} 家族主中 {p(B['family_main_path_median'][b]):.2f} 300 {p(B['family_300_median'][b]):.2f} 現金 {p(B['cash_20_median'][b]):.2f} 0050 {p(B['e0050'][b]):.2f} 名次 {B['current_rank_shallow'][b]}")
for k in ('S70_D8', 'S80_D10', 'S100_D12', 'S100_D8'):
    out.append(f"   bears20 {k}: " + '／'.join(f'{p(v):.2f}' for v in C[k]['bears_median'].values()))
# 候選表、股票層級、容量、DSR、逐年
for k in ('S70_D10', 'S70_D8', 'S80_D10', 'S100_D12', 'S70_D10_CASH', 'S100_D8', 'S50_D12'):
    st = C[k]['main']['stock']; pd_ = st.get('participation_day', {})
    out.append(f"   {k} stock: npos {st['avg_npos']:.2f} (T {st['train_avg_npos']:.2f} V {st['valid_avg_npos']:.2f}) sf {st['stockfrac_mean']:.3f} (T {st['train_stockfrac_mean']:.3f} V {st['valid_stockfrac_mean']:.3f}) idle {st['sat_idle_frac_mean']:.3f} (T {st['train_sat_idle_frac_mean']:.3f} V {st['valid_sat_idle_frac_mean']:.3f}) closed {st['n_closed']} win {st['win_rate']:.3f} mean {st['mean_ret']:.4f} top5 {st['top5_share']:.3f} eng {st['engine']}"
               f" | part p50 T {pd_['train']['p50']*100:.3f}% V {pd_['valid']['p50']*100:.3f}% gt5 {pd_['full']['gt5pct']} | segstart {st['seg_start_nav']}")
    tv = C[k]['main']['train_valid']
    out.append(f"      DSR/Sharpe: " + '; '.join(f"{s}: dsr {x['dsr']:.4f} sh {x['sharpe']:.3f}" for s, x in tv.items()) + ' | lagmain ' + str(C[k]['main_path_lag_full']) + ' | lag20 ' + str(C[k]['lag_days_median']))
for k in ('S70_D10', 'S70_D10_CASH'):
    out.append(f"   yearly {k}: " + str({y: round(v * 100, 1) for y, v in C[k]['main']['yearly'].items()}))
# 敏感度
S = R['sensitivity']; x = S['costx2_20paths']
out.append(f"   x2 verdict {x['verdict']} cands {x['improvement_candidates']} idle {x['idle_label']}")
for s, f in x['families'].items():
    out.append(f"     x2 {s}: cur {p(f['current_median']):.2f} r{f['current_rank_return']} fam {p(f['family_median']):.2f} P3 {f['P3_pp']:+.3f} calrel {p(f['P3_calmar_rel']):+.1f}% code {f['verdict_code']}")
out.append('     x2 labels ' + json.dumps(x['vs_current_labels'], ensure_ascii=False))
for key in [k for k in S if '主路徑' in k]:
    out.append(f"   {key}: " + '; '.join(f"{s}: P3 {v['p3_pp']:+.3f} r{v['rank']} calrel {p(v['calmar_rel']):+.1f}% cr{v['calmar_rank']} {v['verdict_code']}" for s, v in S[key].items()))
out.append(f"   DATA05 {S['data05_C_1001_1812']}")
out.append(f"   e0050 " + str({s: round(p(v['CAGR']), 2) for s, v in R['e0050'].items()}) + f" MDD full {p(R['e0050']['full']['maxDD']):.2f}")
out.append(f"   verdict {R['verdict']} | idle {R['idle_verdict']} {R['idle_verdict_single']} | cands {R['improvement_candidates_long']} single_valid {R['improvement_candidates_single_valid']} single_train {R['improvement_candidates_single_train']} | label_counts {R['label_counts']}")
out.append(f"   expectation {json.dumps({s: {k: round(v*100,2) for k, v in R['expectation'][s].items()} for s in ('valid','full')}, ensure_ascii=False)}")
out.append(f"   hook warnings {R['hook_warning_counts_total']} runs {R['hook_warning_runs']} n_runs {R['n_runs']} meta {R['meta']}")
out.insert(0, f'不符列數：{bad}')
(M / 'findings_targeted.txt').write_text('\n'.join(out))
print('\n'.join(out))
