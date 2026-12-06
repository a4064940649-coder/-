#!/usr/bin/env python3
"""MON-26：從 results.json 印出 FINDINGS 引用的數字（四捨五入到 2 位），供逐項人工比對（D1）。python3 -I -B m4_findings.py"""
import json
from pathlib import Path
H = Path(__file__).resolve().parent; R = json.load(open(H.parent / 'results.json'))
p = lambda x: f'{x*100:.2f}'; q = lambda x: f'{x:+.2f}'
C = ['CUR', 'MS33', 'MS50', 'MS67', 'MU', 'NP6', 'NP8', 'NP9', 'LOW']; CA = C[1:]
print('== 四 訓練'); 
for c in C:
    m = R['cont']['med'][c]['TR']; s = R['cont']['pairs'].get(c, {})
    line = f"{c} TRmed {p(m['cagr_med'])} mddmed {p(m['mdd_med'])}"
    if s: line += ' | ' + ' '.join(f"{k}:{q(s[k]['med'])}({s[k]['npos']}) [{q(s[k]['min'])},{q(s[k]['max'])}]" for k in ('TR', 'H1', 'H2', 'D5')) + f" mddTR {q(s['mdd_TR']['med'])}({s['mdd_TR']['npos']})"
    print(line)
print('0050 TR', p(R['e0050']['TR']['cagr']), 'D5 sel', R['D5_train_selection']['frozen'], R['D5_train_selection']['T0'], R['main']['train_selection']['T0_edge'])
print('== 五 驗證 fresh')
for c in C:
    m = R['fresh']['med'][c]; s = R['fresh']['pairs'].get(c, {})
    line = f"{c} VA {p(m['VA']['cagr_med'])} ({p(m['VA']['cagr_min'])}~{p(m['VA']['cagr_max'])}) mdd {p(m['VA']['mdd_med'])}"
    if s: line += ' | ' + ' '.join(f"{k}:{q(s[k]['med'])}({s[k]['npos']})" for k in ('VA', 'V1', 'V2')) + f" mddVA {q(s['mdd_VA']['med'])}({s['mdd_VA']['npos']})"
    b = R['fresh']['bears'][c]
    line += ' | bears ' + ' '.join(f"{k}:{p(v['med'])}" + (f"/{q(v['diff']['med'])}({v['diff']['npos']})" if 'diff' in v else '') for k, v in b.items())
    print(line)
    mp = R['fresh']['main_path'][c]; print('   main fresh', p(mp['VA']['cagr']), p(mp['VA']['mdd']), mp['n_trades'])
for c in CA:
    v = R['fresh']['all_rules_V'][c]; print(c, 'V4', {k: (round(x['med'], 2), x['pass']) for k, x in v['V4']['bears'].items()}, v['V4']['pass'])
print('== 六 連續主路徑')
for c in C:
    mp = R['cont']['main_path'][c]; h = R['cont']['half'][c]; md = R['cont']['med'][c]; s = R['cont']['pairs'].get(c, {})
    print(c, 'main', p(mp['TR']['cagr']), p(mp['VA']['cagr']), p(mp['FULL']['cagr']), 'mdd', p(mp['FULL']['mdd']), 'cal', p(mp['full_cal']), '| med', p(md['TR']['cagr_med']), p(md['VA']['cagr_med']), p(md['FULL']['cagr_med']),
          ('| pair VA %s(%d) FULL %s(%d) V2 %s(%d)' % (q(s['VA']['med']), s['VA']['npos'], q(s['FULL']['med']), s['FULL']['npos'], q(s['V2']['med']), s['V2']['npos'])) if s else '')
e = R['e0050']; print('0050', p(e['TR']['cagr']), p(e['VA']['cagr']), p(e['FULL']['cagr']), p(e['FULL']['mdd']), 'half', p(e['half1']), p(e['half2']), 'bears', {k: p(v) for k, v in e['bears'].items()})
for c in ('NP6', 'MS33', 'LOW'):
    y = R['yearly_diff_main_cont'][c]; print(c, 'yearly', {k: round(v, 2) for k, v in y.items()}, 'win', sum(v > 0 for v in y.values()), 'lose', sum(v <= 0 for v in y.values()))
print('== 七 空頭 連續')
for c in C:
    b = R['cont']['bears'][c]
    print(c, ' '.join(f"{k}:{p(v['med'])}/uw{p(v['uw_med'])}" + (f"[{v['diff']['npos']}/{q(v['diff']['med'])} {v['label']} uw{q(v['uw_diff']['med'])}]" if 'diff' in v else '') for k, v in b.items()))
print('== 八 P3')
for s, v in R['family_P3'].items():
    print(s, p(v['medians']['CUR']), p(v['family_median']), q(v['P3_pp']), v['CUR_rank'], 'p10', p(v['all_paths_p10']))
print('verdict', R['family_P3_verdict'], 'spearman', R['train_spearman_TR_VA'])
print('== 九 八項')
for c, v in R['eight_checks_main_cont'].items():
    print(c, {k: p(x) for k, x in v['values'].items()}, {k: v[k] for k in v if k not in ('values', 'e0050')})
print('e0050 8', {k: p(x) for k, x in R['eight_checks_main_cont']['CUR']['e0050'].items()})
print('== 十 集中度')
for k, v in R['concentration'].items():
    print(k, json.dumps(v, ensure_ascii=False)[:500])
print('n_trades', R['cont']['n_trades_main'])
print('== 十一 事後'); print(json.dumps(R['posthoc_outcomes'], ensure_ascii=False)); print(json.dumps(R['posthoc_big_removed'], ensure_ascii=False)[:1500])
print('== 十二 敏感度')
for k, v in R['sensitivity'].items():
    print(k, json.dumps(v, ensure_ascii=False)[:1200])
print('== DSR'); print(json.dumps(R['dsr_main'], ensure_ascii=False)[:1500])
print('n_trials', R['n_trials'], 'runs', R['runs'], 'runtime', R['runtime_s'], 'rss', R['maxrss_mb'])
print('A0', json.dumps(R['acceptance'], ensure_ascii=False)[:1500])
