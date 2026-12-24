#!/usr/bin/env python3
"""R2008 FINDINGS.md（已提交版）數字對帳：表 1、3、4、6 與表 2（由 series 還原）。只讀檔，不跑引擎。
用法：python3 -I -B r2008_find_check.py <FINDINGS 已提交版路徑> <out.json>"""
import sys, json, re
from pathlib import Path
import numpy as np, pandas as pd

RD = Path(__file__).resolve().parents[2] / 'r2008_redo'
F = Path(sys.argv[1]).read_text(encoding='utf-8').splitlines()
D = json.loads((RD / 'DEV_RESULTS.json').read_text())
SN = json.loads((RD / 'DEV_SENS.json').read_text())
RC = D['report_cells']
out = dict(mismatch=[], checked=0)


def pct(s):
    return float(s.replace('%', '').replace('−', '-')) / 100


def num(s):
    return float(s.replace('−', '-'))


def chk(tag, rep, src, tol):
    out['checked'] += 1
    if src is None or not np.isfinite(src) or abs(rep - src) > tol:
        out['mismatch'].append([tag, rep, src])


def table_after(title):
    i = next(k for k, l in enumerate(F) if l.startswith(title))
    rows = []
    for l in F[i + 1:]:
        if l.startswith('#') and rows:
            break
        if l.startswith('|') and not l.startswith('|---') and not l.startswith('| 格') and not l.startswith('| 口徑'):
            rows.append([c.strip() for c in l.strip('|').split('|')])
    return rows


# 表 1
for r in table_after('### 表 1'):
    cell, gid, a, b, dpp, q3 = r
    x = RC[cell]
    chk(f'T1 {cell} gid', 0, 0 if x['gid'] == gid else 1, 0)
    chk(f'T1 {cell} mdd', pct(a), x['mdd_main'], 5e-5)
    chk(f'T1 {cell} bvol', pct(b), x['mdd_bvol'], 5e-5)
    chk(f'T1 {cell} diff', num(dpp), (x['mdd_main'] - x['mdd_bvol']) * 100, 5e-3)
    chk(f'T1 {cell} Q3', 0, 0 if str(x['Q3']) == q3 else 1, 0)
dif = sorted((RC[c]['mdd_main'] - RC[c]['mdd_bvol']) * 100 for c in RC)
out['T1_summary_src'] = dict(min=dif[0], median=float(np.median(dif)), max=dif[-1])

# 表 3
for r in table_after('### 表 3'):
    cell, s, npos, se, sd, hac, boot, sig = r
    x = RC[cell]; sv = x['sharpe_vs_bvol_main']
    chk(f'T3 {cell} s', num(s), x['s_median'], 5e-4)
    chk(f'T3 {cell} npos', int(npos), x['n_pos'], 0)
    chk(f'T3 {cell} se', num(se), x['s_nw_se_main'], 5e-4)
    chk(f'T3 {cell} sdiff', num(sd), sv['diff'], 5e-4)
    chk(f'T3 {cell} hac', num(hac), sv['se_lw_hac'], 5e-4)
    chk(f'T3 {cell} boot', num(boot), sv['se_boot'], 5e-4)
    chk(f'T3 {cell} sig', 0, 0 if (sig == '不顯著') == bool(sv['not_significant']) else 1, 0)
out['T3_n_not_sig_src'] = int(sum(bool(RC[c]['sharpe_vs_bvol_main']['not_significant']) for c in RC))

# 表 4
for r in table_after('### 表 4'):
    cell, s, s0, n0 = r
    x = RC[cell]
    chk(f'T4 {cell} s', num(s), x['s_median'], 5e-4)
    chk(f'T4 {cell} s0', num(s0), x['rate0']['s_median'], 5e-4)
    chk(f'T4 {cell} n0', int(n0), x['rate0']['n_pos'], 0)

# 表 6（敏感度）
def summ(cells, frozen_q):
    s = np.array([v['s_median'] for v in cells.values()])
    return s


tab = D['table']
for name, src in (('主口徑', None), ('N0', SN['N0']), ('MASK', SN['MASK'])):
    if src is None:
        cells = {c: dict(s_median=RC[c]['s_median'], n_pos=RC[c]['n_pos'], Q3=tab[c]['Q3'], Q4=tab[c]['Q4'], Q1=tab[c]['Q1'], Q2=tab[c]['Q2'],
                         s_seg2=RC[c]['s_seg2_median']) for c in RC}
    else:
        cells = src['cells']
    s = np.array([v['s_median'] for v in cells.values()])
    o = dict(min=float(s.min()), median=float(np.median(s)), max=float(s.max()), n_pos=int((s > 0).sum()),
             cur_s=cells['A1-B1-C3-D1']['s_median'], cur_npos=cells['A1-B1-C3-D1']['n_pos'])
    for q in ('Q1', 'Q2', 'Q3', 'Q4', 'ok'):
        if all(q in v for v in cells.values()):
            o[q] = int(sum(bool(v[q]) for v in cells.values()))
    k2 = [k for k in next(iter(cells.values())) if 'seg2' in k]
    if k2:
        o['seg2_pos'] = int(sum(v[k2[0]] > 0 for v in cells.values())); o['seg2_key'] = k2[0]
    out[f'T6_{name}'] = o
out['T6_keys_N0'] = sorted(next(iter(SN['N0']['cells'].values())).keys())

# P5：D1／D2 對
pairs = [(c, c[:-1] + '2') for c in RC if c.endswith('D1')]
out['P5_D2_higher'] = int(sum(RC[b]['s_median'] > RC[a]['s_median'] for a, b in pairs)); out['P5_pairs'] = len(pairs)

# 表 2：由 series 還原
r = pd.read_csv(RD / 'series' / 'dev_U1_r.csv.gz', index_col=0, parse_dates=True)
d = pd.read_csv(RD / 'series' / 'dev_U1_d.csv.gz', index_col=0, parse_dates=True)
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018Q4': ('2018-10-01', '2018-12-31')}


def bdd(nav, a, b):
    x = nav.loc[a:b]
    return float((x / x.cummax() - 1).min())


t2 = table_after('### 表 2')
for variant in ('no_base', 'with_base'):
    mm = []
    for row in t2:
        cell = row[0]
        if cell.startswith('0050'):
            continue
        if cell.startswith('B-VOL'):
            lr = (r['A1-B1-C3-D1'] - d['A1-B1-C3-D1'])
        else:
            lr = r[cell]
        nav = np.exp(lr.cumsum())
        if variant == 'with_base':
            nav = pd.concat([pd.Series([1.0], index=[pd.Timestamp('2008-01-02')]), nav])
        for (k, (a, b)), v in zip(BEARS.items(), row[1:]):
            src = bdd(nav, a, b)
            if abs(pct(v) - src) > 5e-5:
                mm.append([cell, k, v, src])
    out[f'T2_{variant}_mismatch'] = mm
out['T2_rows'] = len(t2)
Path(sys.argv[2]).write_text(json.dumps(out, ensure_ascii=False, indent=1))
print('checked', out['checked'], 'mismatch', len(out['mismatch']), out['mismatch'][:5])
print({k: v for k, v in out.items() if k.startswith(('T1_', 'T3_', 'T6_', 'P5'))})
print('T2', len(out['T2_no_base_mismatch']), len(out['T2_with_base_mismatch']), out['T2_no_base_mismatch'][:4])
