#!/usr/bin/env python3
"""敏感度（N0、MASK）與 DSR／回撤起訖／top_weaknesses 比對。數值相對差 ≤ 1e-9；旗標、條數、日期、名稱逐項相同。
用法：python3 -I -B sens_compare.py <scratch_dir_with_my_outputs> <research_root> <out.json>"""
import sys, json, os, importlib.util
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('rc', os.path.join(HERE, 'recheck.py')); RC = importlib.util.module_from_spec(spec); spec.loader.exec_module(RC)
SD, RS, OUT = sys.argv[1:4]
FD = os.path.join(RS, 'agents', 'r2008_full')
FS = json.load(open(os.path.join(FD, 'FULL_SENS.json'))); FR = json.load(open(os.path.join(FD, 'FULL_RESULTS.json')))
rows, bad = [], []
def cmp(tag, a, b, kind='num', tol=1e-9):
    if kind == 'eq': ok = a == b
    else:
        a, b = float(a), float(b); ok = a == b or abs(a - b) <= tol * max(abs(a), abs(b), 1e-300)
    rows.append([tag, a, b, bool(ok)])
    if not ok: bad.append([tag, a, b])
for tag in ('N0', 'MASK'):
    M = json.load(open(os.path.join(SD, f'sens_{tag}.json'))); P = json.load(open(os.path.join(FD, 'series', f'full_part_{tag}.json'))); S = FS[tag]
    for g, t in M['cells'].items():
        cd = RC.DEF[g]; fs = S['cells'][cd]; fp = P['cells'][cd]; rp = M['report'][g]
        cmp(f'{tag}|{g}|s', t['s'], fs['s_median']); cmp(f'{tag}|{g}|n_pos', t['n_pos'], fs['n_pos'], 'eq')
        cmp(f'{tag}|{g}|Q3', bool(t['Q3']), bool(fs['Q3']), 'eq'); cmp(f'{tag}|{g}|Q4', bool(t['Q4']), bool(fs['Q4']), 'eq')
        cmp(f'{tag}|{g}|seg1', t['q4a'], fs['seg_s_median'][0]); cmp(f'{tag}|{g}|seg2', t['q4b'], fs['seg_s_median'][1])
        cmp(f'{tag}|{g}|sigma_star', rp['sigma_star'], fp['sigma_star']); cmp(f'{tag}|{g}|mdd_main', rp['mdd_main'], fp['mdd_main']); cmp(f'{tag}|{g}|mdd_bvol', rp['mdd_bvol'], fp['mdd_bvol'])
        for a, b in (('cagr245', 'cagr'), ('cagr_cal', 'cagr_cal'), ('mdd', 'mdd'), ('sharpe', 'sharpe')):
            cmp(f'{tag}|{g}|main_{b}', rp['main'][a], fp['main'][b])
        for y, v in rp['yearly_main'].items():
            cmp(f'{tag}|{g}|y{y}', v, fp['main']['yearly'][str(y)])
        if 'paths' in fp:
            for pk, pv in rp['paths'].items():
                if pk in fp['paths']:
                    cmp(f'{tag}|{g}|{pk}|s', pv['s'], fp['paths'][pk]['s'])
    cmp(f'{tag}|top', M['frozen'], RC.UNDEF[S['top']] if S['top'] else '無', 'eq')
D = json.load(open(os.path.join(SD, 'dsr_dd.json')))
for g, dd in D['drawdown'].items():
    ref = FR['report_cells'][RC.DEF[g]]['drawdown_main']
    cmp(f'DD|{g}|mdd', dd['mdd'], ref['mdd'])
    for k in ('peak', 'trough', 'recovered'):
        cmp(f'DD|{g}|{k}', dd[k], ref[k], 'eq')
for g, v in D['DSR'].items():
    ref = FR['DSR']['cells'][RC.DEF[g]]
    cmp(f'DSR|{g}|sharpe', v['sharpe_ann245'], ref['sharpe']); cmp(f'DSR|{g}|n', v['n'], ref['n'], 'eq')
    hit = {lab: [k for k in v if k.endswith(lab) and abs(v[k] - ref[f'DSR_{lab[2:]}' if False else ('DSR_full' if lab == 'N_full' else 'DSR_upper')]) <= 1e-9 * max(abs(v[k]), 1e-300)] for lab in ('N_full', 'N_upper')}
    rows.append([f'DSR|{g}|reproducing_V', hit, None, True])
tw = D['top_weaknesses']; rt = FR['top_weaknesses']
cmp('TW|cell', tw['cell'], rt['cell'], 'eq')
for k in ('Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'ok'):
    cmp(f'TW|r2008_dev|{k}', tw['r2008_dev'][k], rt['r2008_dev'][k], 'eq')
cmp('TW|r2008_dev|s', tw['r2008_dev']['s'], rt['r2008_dev']['s'])
for k in ('peak', 'trough', 'recovered'):
    cmp(f'TW|dd|{k}', tw['drawdown'][k], rt['drawdown'][k], 'eq')
cmp('TW|dd|mdd', tw['drawdown']['mdd'], rt['drawdown']['mdd'])
for k in ('cagr', 's', 'mdd'):
    cmp(f'TW|vs_current|{k}', tw['vs_current'][k], rt['vs_current'][k])
MK = json.load(open(os.path.join(SD, 'sens_MASK.json')))
cmp('TW|v_mask_s', MK['cells'][RC.UNDEF[tw['cell']]]['s'], FS['top_weaknesses']['v_mask_s'])
json.dump({'n_compared': len(rows), 'n_mismatch': len(bad), 'mismatches': bad, 'rows': rows}, open(OUT, 'w'), ensure_ascii=False, indent=0, default=str)
print('compared', len(rows), 'mismatch', len(bad))
for b in bad[:40]: print(' ', b)
print([r for r in rows if 'reproducing_V' in r[0]])
