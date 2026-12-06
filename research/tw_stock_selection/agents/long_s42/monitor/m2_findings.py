#!/usr/bin/env python3
"""MON-20：從 results.json 印出 FINDINGS 引用的每個數字（同版面），供逐項比對。python3 -I -B m2_findings.py"""
import json
from pathlib import Path
r = json.load(open(Path(__file__).resolve().parent.parent / 'results.json'))
S = r['summary']; B = r['e0050']; std = r['standard_path']
f = lambda x: f'{x*100:.2f}'
med = lambda n, c: S[n][c]['median']; p10 = lambda n, c: S[n][c]['p10']
segs = ['全期', '訓練', '驗證', '2019～2023', '2024起']
print('瀑布')
for sg in segs:
    rows = r['waterfall'][sg]['rows']
    print(sg, ' '.join(f"{f(x['value'])}({'' if x['d_pp'] is None else format(x['d_pp'], '+.2f')})" for x in rows),
          'S1→S6', round(r['waterfall'][sg]['total_S1_to_S6_pp'], 2), 'S1→S7', round(r['waterfall'][sg]['total_S1_to_S7_pp'], 2))
for n in ('S6_中性', 'S7_中性打一半', '保守（0.5%＋晚＋HALF）', '下限ZERO', 'S1_CUR_ON_0.3', 'S4_COMBX_ON_0.3（樂觀）', 'COMBX_ON_0.5', 'COMBX_LATE_0.5', 'NOFIX_ON_0.3（參考）'):
    print(n, 'med', [f(med(n, 'CAGR|' + s)) for s in segs], 'p10', [f(p10(n, 'CAGR|' + s)) for s in segs], 'MDD', f(med(n, 'maxDD')), f(p10(n, 'maxDD')),
          'cal全期', f(med(n, 'CAGRcal|全期')), 'cal驗證', f(med(n, 'CAGRcal|驗證')), f(p10(n, 'CAGRcal|驗證')), 'D05', f(med(n, 'CAGR|DATA05_2010～2018')))
print('0050', [f(B['CAGR|' + s]) for s in segs], 'MDD', f(B['maxDD']), 'D05', f(B['CAGR|DATA05_2010～2018']), 'cal', f(B['CAGRcal|全期']), f(B['CAGRcal|驗證']))
print('std', [f(std['CAGR|' + s]) for s in segs], f(std['maxDD']), 'bear2011', f(std['bear|2011']), f(std['uw|2011']), 'bear2018', f(std['bear|2018']), f(std['uw|2018']))
for n in ('成本x1.25_中性', '成本x1.25_中性打一半', '成本x2_中性', '成本x2_中性打一半', '成本x1.25_CUR_ON', '成本x2_CUR_ON', '敏感_外推k0_中性', '敏感_外推k2_中性',
          '敏感_外推k0_中性打一半', '敏感_外推k2_中性打一半', '敏感_dbar2016_中性打一半', '敏感_dbar2019_中性打一半', 'v2_CUR_ON_0.3', 'v2_中性', 'v2_中性打一半'):
    print(n, [f(med(n, 'CAGR|' + s)) for s in ('全期', '驗證', '訓練')], 'p10', [f(p10(n, 'CAGR|' + s)) for s in ('全期', '驗證', '訓練')],
          'cal驗證', f(med(n, 'CAGRcal|驗證')))
for n in ('S7_中性打一半', '保守（0.5%＋晚＋HALF）', '敏感_dbar2016_中性打一半', '敏感_dbar2019_中性打一半'):
    print('dbar', n, S[n].get('dbar_monthly'))
print('空頭')
for n in ('S6_中性', 'S7_中性打一半', '保守（0.5%＋晚＋HALF）'):
    print(n, ' '.join(f"{b}:{f(med(n, 'bear|' + b))}/{f(p10(n, 'bear|' + b))}({f(med(n, 'uw|' + b))})" for b in ['2008', '2011', '2015', '2018', '2020上半', '2022', '2024-07～2025-04']))
print('0050', ' '.join(f"{b}:{f(B['bear|' + b])}({f(B['uw|' + b])})" for b in ['2008', '2011', '2015', '2018', '2020上半', '2022', '2024-07～2025-04']))
print('配對', json.dumps({k: {a: round(b, 2) for a, b in v.items()} for k, v in r['paired_effects_pp'].items()}, ensure_ascii=False))
print('S46', json.dumps(r['cross_S46'], ensure_ascii=False))
