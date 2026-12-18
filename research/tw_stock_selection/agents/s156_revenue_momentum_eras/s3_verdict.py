#!/usr/bin/env python3
"""S156 步驟 4：照 SPEC 第五節的判定規則機械判定。python3 -I -B s3_verdict.py → verdict.json"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
from s156lib import t_iid, welch
HERE = Path(__file__).resolve().parent
o = json.load(open(HERE / 'results_main.json')); b = o['B2']; W = b['welch']; R = b['ratios']
d = pd.read_csv(HERE / 'monthly_B2.csv'); dt = pd.to_datetime(d['sig_date'])
V = {}
# (a)
a1 = W['inc_rule (L3−LQ5)']['IS_vs_OOS']['welch_t']; aF1 = W['F1_A']['IS_vs_OOS']['welch_t']; aF2 = W['F2_A']['IS_vs_OOS']['welch_t']
oos = b['by_segment']['inc_rule (L3−LQ5)']['OOS 2008-01～2015-06']; is_ = b['by_segment']['inc_rule (L3−LQ5)']['IS 2015-07 起']; isp = b['by_segment']['inc_rule (L3−LQ5)']['IS前 2015-07～2018-12']
va = '支持' if (a1 >= 2 and abs(aF1) < 1 and abs(aF2) < 1) else ('不支持' if (abs(a1) < 1 and oos['t'] >= 2) else '無法分辨')
V['a_選擇偏誤'] = dict(verdict=va, inc_rule_IS_minus_OOS_t=a1, inc_rule_OOS=oos, inc_rule_IS=is_, inc_rule_IS_before_2019=isp, F1_IS_minus_OOS_t=aF1, F2_IS_minus_OOS_t=aF2,
                    account_V_BRIDGE_IS_vs_OOS_welch_t=o['account']['welch_IS_vs_OOS_V_BRIDGE'])
# (b)
k = {f'{c}|{p}': W[c][p]['welch_t'] for c in ('F2_A', 'F4_A', 'F2_B', 'F4_B', 'F1_A', 'F1_B') for p in ('LATE_vs_PRE', 'LATE_vs_PRE2')}
def vb(p):
    A = [k[f'F2_A|{p}'], k[f'F4_A|{p}']]; B = [k[f'F2_B|{p}'], k[f'F4_B|{p}']]
    return '支持' if (min(A) >= 2 and min(B) >= 1) else ('不支持' if max(abs(x) for x in A + B) < 1 else '無法分辨')
V['b_因子預測力'] = dict(verdict=vb('LATE_vs_PRE'), verdict_PRE2=vb('LATE_vs_PRE2'), welch_t=k)
# (c)
def vc(p):
    s3, s4 = R[f'sd_A|{p}'], R[f'tail30_A|{p}']
    c_up = (s3['ratio'] >= 1.25 and s3['welch_t'] >= 2) or (s4['ratio'] >= 1.5 and s4['welch_t'] >= 2)
    sig = (W['F1_A'][p]['welch_t'] >= 2) or (W['L2_vsEW'][p]['welch_t'] >= 2)
    if c_up and sig and vb(p) != '支持': return '支持'
    if 0.9 <= s3['ratio'] <= 1.1 and 0.8 <= s4['ratio'] <= 1.25: return '不支持'
    return '無法分辨'
V['c_市場結構'] = dict(verdict=vc('LATE_vs_PRE'), verdict_PRE2=vc('LATE_vs_PRE2'), S3=R['sd_A|LATE_vs_PRE'], S4=R['tail30_A|LATE_vs_PRE'], S3_PRE2=R['sd_A|LATE_vs_PRE2'], S4_PRE2=R['tail30_A|LATE_vs_PRE2'],
                    S3_B=R['sd_B|LATE_vs_PRE'], S4_B=R['tail30_B|LATE_vs_PRE'], F1_t=W['F1_A']['LATE_vs_PRE']['welch_t'], L2_vsEW_t=W['L2_vsEW']['LATE_vs_PRE']['welch_t'],
                    X2_vs_X1=dict(sd_t=W['sd_A']['X2_vs_X1']['welch_t'], tail_t=W['tail30_A']['X2_vs_X1']['welch_t']), X3_vs_X2=dict(sd_t=W['sd_A']['X3_vs_X2']['welch_t'], tail_t=W['tail30_A']['X3_vs_X2']['welch_t']),
                    T1_share={s: b['timing_share'][s]['T1_share'] for s in b['timing_share']})
# (d)
m = dt <= '2010-12-31'
dF1 = (d['F1_B'] - d['F1_A'])[m].to_numpy(); dL2 = ((d['L2_B'] - d['ew_B']) - (d['L2'] - d['ew_A']))[m].to_numpy()
GF1 = W['F1_A']['LATE_vs_PRE']['diff_pct']; GL2 = W['L2_vsEW']['LATE_vs_PRE']['diff_pct']
x = dict(months=int(m.sum()), d_F1_pct=float(dF1.mean() * 100), d_F1_t=t_iid(dF1), d_L2vsEW_pct=float(dL2.mean() * 100), d_L2vsEW_t=t_iid(dL2), G_F1_pct=GF1, G_L2vsEW_pct=GL2,
         d_F1_over_G=float(dF1.mean() * 100 / GF1), d_L2_over_G=float(dL2.mean() * 100 / GL2), G_F1_B_pct=W['F1_B']['LATE_vs_PRE']['diff_pct'], G_L2B_pct=W['L2B_vsEWB']['LATE_vs_PRE']['diff_pct'],
         n_months_L2_differs=int((np.abs(dL2) > 1e-12).sum()))
sup = (x['d_F1_pct'] >= 0.25 * GF1 and x['d_F1_t'] >= 2) or (x['d_L2vsEW_pct'] >= 0.25 * GL2 and x['d_L2vsEW_t'] >= 2)
uns = abs(x['d_F1_pct']) < 0.10 * GF1 and abs(x['d_L2vsEW_pct']) < 0.10 * GL2 and np.sign(GF1) == np.sign(x['G_F1_B_pct']) and np.sign(GL2) == np.sign(x['G_L2B_pct'])
V['d_資料覆蓋'] = dict(verdict='支持' if sup else ('不支持' if uns else '無法分辨'), **x, post2013='資料不足')
(HERE / 'verdict.json').write_text(json.dumps(V, ensure_ascii=False, indent=1, default=float)); print(json.dumps(V, ensure_ascii=False, indent=1, default=float))
