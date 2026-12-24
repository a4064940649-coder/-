#!/usr/bin/env python3
"""MON（D-400）：① 已記錄 DSR 的估計式與新帳尾重算；② S1～S6 重複序列以淨值檔逐日比對。只讀已提交的檔，不跑引擎。
只需 numpy、pandas。用法：python3 -I -B mon_dsr_and_dup.py [N N_upper]（省略時讀 trial_registry 帳尾）"""
import sys, json, math, csv, re
from pathlib import Path
from statistics import NormalDist
import numpy as np, pandas as pd
AG = Path(__file__).resolve().parents[1]; ND = NormalDist(); G0 = 0.5772156649015329
rows = list(csv.DictReader(open(AG.parent / 'governance' / 'trial_registry.csv', encoding='utf-8'))); tail = rows[-1]
Nt = int(tail['累計N'].replace(',', '')); Ut = int(re.search(r'N_upper：\s*[\d,]+\s*→\s*([\d,]+)', tail['對帳備註']).group(1).replace(',', ''))


def dsr(r, n, bias_corrected=True, g=G0, V=0.25, ann=245):
    r = np.asarray(r, float); T = len(r); e = r - r.mean(); sr = r.mean() / r.std(ddof=1); m2, m3, m4 = [(e ** k).mean() for k in (2, 3, 4)]; sk = m3 / m2 ** 1.5; ku = m4 / m2 ** 2
    if bias_corrected:
        sk = sk * math.sqrt(T * (T - 1)) / (T - 2); ku = ((T + 1) * (ku - 3) + 6) * (T - 1) / ((T - 2) * (T - 3)) + 3
    s0 = math.sqrt(V / ann) * ((1 - g) * ND.inv_cdf(1 - 1 / n) + g * ND.inv_cdf(1 - 1 / (n * math.e)))
    return ND.cdf((sr - s0) * math.sqrt(T - 1) / math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr * sr)), dict(T=T, sharpe245=sr * math.sqrt(245), skew=sk, kurt=ku, sr0_ann245=s0 * math.sqrt(245))


rr = pd.read_csv(AG / 'r2008_full/series/full_U1_r.csv.gz', index_col=0, parse_dates=True); hn = pd.read_csv(AG / 'r2008_redo/HOLDOUT_NAVS.csv.gz', index_col=0, parse_dates=True)['A1-B1-C3-D1|200萬|+0']
S = {'全期 G14': rr['A2-B1-C3-D2'], '全期 G01': rr['A1-B1-C3-D1'], '保留窗 G01': np.log(hn / hn.shift(1)).dropna()}
print('帳尾 序', tail['序'], Nt, Ut)
print('一、估計式（N 6,583）'); [print(' ', k, '修正版', dsr(v, 6583)[0], '母體版', dsr(v, 6583, False)[0], '修正版且γ=0.5772', dsr(v, 6583, True, 0.5772)[0], {a: round(b, 5) for a, b in dsr(v, 6583)[1].items()}) for k, v in S.items()]
print('二、各帳尾'); tails = [('保留窗記錄時', 6547, 12401), ('全期記錄時', 6583, 12911), ('只入 S1～S4', 6769, 13728), ('MON 核定的更正全部入帳', 6818, 15419)] + ([('指定', int(sys.argv[1]), int(sys.argv[2]))] if len(sys.argv) > 2 else [('現在帳尾', Nt, Ut)])
for t, n, u in tails:
    print(' ', t, n, u, {k: (f'{dsr(v, n)[0]:.6g}', f'{dsr(v, u)[0]:.6g}', '母體版', f'{dsr(v, n, False)[0]:.6g}', f'{dsr(v, u, False)[0]:.6g}') for k, v in S.items()}, 'SR0 年化', round(dsr(S['全期 G14'], n)[1]['sr0_ann245'], 4), round(dsr(S['全期 G14'], u)[1]['sr0_ann245'], 4))
F = {'S1': 's1_shortterm_leaderboard', 'S2': 's2_surge_strict_details', 'S3': 's3_winners_momentum', 'S4': 's4_e3_purity', 'S5': 's5_core_satellite', 'S6': 's6_satellite_sizing'}
D = {k: pd.read_csv(AG / p / 'navs.csv.gz', index_col=0, parse_dates=True) for k, p in F.items()}
P = [('S1', f'C1_REVSURGE|twse|{i}', 'S2', f'B0|{j}|light') for i, j in (('cash', 'cash'), ('e50', 'e50legacy'))]
P += [('S2', f'D1|{a}', 'S3', f'D1|{a}') for a in ('cash|light', 'cash|strict', 'cash|strict_x2', 'e50|light', 'e50|strict', 'e50|strict_x2', 'cash|strict|block5', 'cash|strict|block10', 'cash|strict|shift3', 'cash|strict|shift5', 'cash|strict|shift10')]
Q = []
for a, b in (('F1', 'W100_T10'), ('N15', 'W100_T15'), ("E3'", 'CTRL_E3p_e50')):
    Q += [('S4', f'{a}|e50|{c}', 'S5', f'{b}|{c}') for c in ('strict', 'light', 'strict_x2')]
    Q += [('S4', f'{a}|e50|strict|{c}', 'S5', f'{b}|strict|{c}') for c in ('block5', 'shift3', 'shift5')]
for a, b in (('W70_T10', 'W10_70'), ('W100_T10', 'W10_100')):
    Q += [('S5', f'{a}|{c}', 'S6', f'{b}|{c}') for c in ('strict', 'light', 'strict_x2', 'strict|block5', 'strict|shift1', 'strict|shift3', 'strict|shift5')]
for name, L in (('三、S1～S3 的 13 條', P), ('四、S4～S6 判為重複者', Q)):
    print(name, len(L))
    for s, a, t, b in L:
        if a not in D[s] or b not in D[t]:
            print('  ', s, a, '=', t, b, '缺欄', a in D[s], b in D[t]); continue
        x, y = D[s][a], D[t][b]; ix = x.index.intersection(y.index); d = (x[ix] - y[ix]).abs()
        print('  ', s, a, '=', t, b, '日數', len(x), len(y), len(ix), '最大差(元)', f'{d.max():.4f}', '相同' if d.max() <= 0.0101 and len(ix) == len(x) == len(y) else '**不同**', '末日比', f'{y.iloc[-1] / x.iloc[-1] - 1:.2e}')
