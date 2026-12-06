"""MON-12 獨立重算（不 import 研究員程式、不 import longlib／longtool）。
從 nav_main.csv.gz、nav_paths_v3.csv.gz（帳戶淨值，已四捨五入到分）重算：
  分段年化（245 日口徑：(Π(1+r))^(245/n)−1，段前一天當基底）、日曆天年化、MDD（含段前一天）、七段空頭段內跌幅（段內，不含段前一天）、
  判定三項（含 S60 對 W10_70 的正確比較）、20 條變淺條數、保住率需要的 0050 不在檔內（不重算）。
與 results.json／results_fix_s60.json／FINDINGS 的數字比對，輸出 m12_recalc.json。
用法：python3 -I -B m12_recalc.py"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

D = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent / 'm12_recalc.json'
SEG = {'p1': ('2008-01', '2015-06'), 'p2': ('2015-07', '2018-12'), 'valid': ('2019-01', '2026-10'),
       'train': ('2008-01', '2018-12'), 'full': ('2008-01', '2026-10')}
BEAR = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
        '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
        '2024-07～2025-04': ('2024-07-01', '2025-04-30')}


def seg(nav, a, b):
    idx = nav.index
    start = pd.Period(a, 'M').start_time; end = pd.Period(b, 'M').end_time
    inw = (idx >= start) & (idx <= end)
    first = np.argmax(inw); last = len(idx) - 1 - np.argmax(inw[::-1])
    lo = max(first - 1, 0)
    s = nav.iloc[lo:last + 1].to_numpy(float)
    n = len(s) - 1
    cagr = (s[-1] / s[0]) ** (245.0 / n) - 1
    days = (nav.index[last] - nav.index[lo]).days
    cal = (s[-1] / s[0]) ** (365.25 / days) - 1
    mdd = float((s / np.maximum.accumulate(s) - 1).min())
    return dict(CAGR=cagr * 100, CAGR_cal=cal * 100, MDD=mdd * 100, calmar=cagr / abs(mdd))


def bears(nav):
    o = {}
    for k, (a, b) in BEAR.items():
        s = nav.loc[a:b].to_numpy(float)
        o[k] = float((s / np.maximum.accumulate(s) - 1).min()) * 100
    return o


nm = pd.read_csv(D / 'nav_main.csv.gz', index_col=0, parse_dates=True)
npth = pd.read_csv(D / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
R = json.loads((D / 'results.json').read_text())
FX = json.loads((D / 'results_fix_s60.json').read_text())
CF = ['W10_70', 'C08', 'C06', 'C05', 'C04', 'S60']
TRK, VAK = '訓練_2008-01～2018-12', '驗證_2019-01～2026-10'
RK = {'p1': ('seg', '2008-01～2015-06'), 'p2': ('seg', '2015-07～2018-12'), 'valid': ('train_valid', VAK),
      'train': ('train_valid', TRK), 'full': ('seg', '全期')}
out = dict(main={}, maxdiff_vs_results_pp=0.0, judge={}, paths={})
worst = 0.0
for v in ('v3_strict', 'v3_x2', 'v2_strict'):
    for c in CF:
        nav = nm[f'{c}|{v}']
        m = {k: seg(nav, a, b) for k, (a, b) in SEG.items()}
        m['bears'] = bears(nav)
        rep = R['reports'][f'{c}|{v}']
        for k, (grp, key) in RK.items():
            blk = rep[grp][key]
            worst = max(worst, abs(m[k]['CAGR'] - blk['CAGR'] * 100), abs(m[k]['MDD'] - blk['maxDD'] * 100))
        worst = max(worst, abs(m['full']['CAGR_cal'] - rep['seg']['全期']['CAGR_cal'] * 100))
        for b in BEAR:
            worst = max(worst, abs(m['bears'][b] - rep['bears'][b]['mdd'] * 100))
        out['main'][f'{c}|{v}'] = m
out['maxdiff_vs_results_pp'] = worst

# 判定三項（主口徑：v3_strict；S60 也對 W10_70）
keys = [c.split('|', 1)[1] for c in npth.columns if c.startswith('W10_70|')]
for c in CF[1:]:
    a, b = out['main'][f'{c}|v3_strict'], out['main']['W10_70|v3_strict']
    j = dict(train_dd=a['train']['MDD'] - b['train']['MDD'], valid_dd=a['valid']['MDD'] - b['valid']['MDD'],
             train_cagr=a['train']['CAGR'] - b['train']['CAGR'], valid_cagr=a['valid']['CAGR'] - b['valid']['CAGR'])
    j['item1'] = j['train_dd'] >= 1.0 and j['valid_dd'] >= 1.0
    j['item2'] = j['train_cagr'] >= -3.0 and j['valid_cagr'] >= -3.0
    dD = []; dR = []; dVD = []; dTD = []
    for p in keys:
        x = npth[f'{c}|{p}']; y = npth[f'W10_70|{p}']
        fx, fy = seg(x, '2008-01', '2026-10'), seg(y, '2008-01', '2026-10')
        dD.append(fx['MDD'] - fy['MDD']); dR.append(fx['CAGR'] - fy['CAGR'])
        vx, vy = seg(x, '2019-01', '2026-10'), seg(y, '2019-01', '2026-10'); dVD.append(vx['MDD'] - vy['MDD'])
        tx, ty = seg(x, '2008-01', '2018-12'), seg(y, '2008-01', '2018-12'); dTD.append(tx['MDD'] - ty['MDD'])
    dD = np.array(dD); dR = np.array(dR)
    j.update(n_shallow=int((dD > 1e-9).sum()), med_dd=float(np.median(dD)), n_cagr_higher=int((dR > 1e-9).sum()), med_cagr=float(np.median(dR)),
             valid_n_shallow=int((np.array(dVD) > 1e-9).sum()), valid_med_dd=float(np.median(dVD)), train_n_shallow=int((np.array(dTD) > 1e-9).sum()))
    j['item3'] = j['n_shallow'] >= 15
    j['pass_all'] = bool(j['item1'] and j['item2'] and j['item3'])
    out['judge'][c] = j
# 20 條中位數
for c in CF:
    f = [seg(npth[f'{c}|{p}'], '2008-01', '2026-10') for p in keys]
    vv = [seg(npth[f'{c}|{p}'], '2019-01', '2026-10') for p in keys]
    out['paths'][c] = dict(full_cagr_med=float(np.median([x['CAGR'] for x in f])), full_cagr_min=min(x['CAGR'] for x in f), full_cagr_max=max(x['CAGR'] for x in f),
                           full_mdd_med=float(np.median([x['MDD'] for x in f])), full_mdd_worst=min(x['MDD'] for x in f), full_mdd_best=max(x['MDD'] for x in f),
                           valid_cagr_med=float(np.median([x['CAGR'] for x in vv])), valid_mdd_med=float(np.median([x['MDD'] for x in vv])),
                           valid_mdd_worst=min(x['MDD'] for x in vv))
# 結果檔已存判定 vs 監控員
cmp = {}
for c in CF[1:]:
    rj = FX['v3_strict']['judge'] if c == 'S60' else R['judge'][c]
    mj = out['judge'][c]
    cmp[c] = dict(train_dd=(rj['train_maxDD_pp'], mj['train_dd']), valid_dd=(rj['valid_maxDD_pp'], mj['valid_dd']),
                  train_cagr=(rj['train_CAGR_pp'], mj['train_cagr']), valid_cagr=(rj['valid_CAGR_pp'], mj['valid_cagr']),
                  n_shallow=(rj['paths_full_maxdd_n_shallower'], mj['n_shallow']), pass_all=(rj['pass_all'], mj['pass_all']))
out['judge_cmp_(results,monitor)'] = cmp
out['results_json_judge_S60_raw'] = R['judge']['S60']
OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float))

f2 = lambda x: f'{x:.2f}'
print('與 results.json reports 最大差（pp）：', worst)
for c in CF:
    m = out['main'][f'{c}|v3_strict']
    print(c, ' '.join(f"{k}:{f2(m[k]['CAGR'])}/{f2(m[k]['MDD'])}/{m[k]['calmar']:.3f}" for k in SEG), 'cal', f2(m['full']['CAGR_cal']))
    print('   bears', ' '.join(f2(m['bears'][b]) for b in BEAR))
for c, j in out['judge'].items():
    print(c, {k: (round(v, 2) if isinstance(v, float) else v) for k, v in j.items()})
for c, p in out['paths'].items():
    print('paths', c, {k: round(v, 2) for k, v in p.items()})
for v in ('v3_x2', 'v2_strict'):
    for c in CF[1:]:
        a, b = out['main'][f'{c}|{v}'], out['main'][f'W10_70|{v}']
        print('sens', v, c, f2(a['train']['CAGR'] - b['train']['CAGR']), f2(a['valid']['CAGR'] - b['valid']['CAGR']),
              f2(a['train']['MDD'] - b['train']['MDD']), f2(a['valid']['MDD'] - b['valid']['MDD']))
