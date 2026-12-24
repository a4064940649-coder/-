#!/usr/bin/env python3
"""切窗版 FINDINGS 更正版（63fd8740…）新增／改動數字對帳。只讀檔；0050 含息用 benchlib.Data().C（報告所述同一條）。"""
import sys, json, re
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[3]; RD = ROOT / 'agents/r2008_redo'
sys.path.insert(0, str(ROOT / 'benchmark')); import benchlib as BL
F = (RD / 'FINDINGS.md').read_text(encoding='utf-8').splitlines()
DR = json.load(open(RD / 'DEV_RESULTS.json')); H = json.load(open(RD / 'HOLDOUT_RESULTS.json'))
rows = []
def chk(tag, rep, src, dec):
    s = round(src, dec); rows.append([tag, rep, s, abs(rep - s) < 0.5 * 10 ** -dec + 1e-12])
def eq(tag, a, b): rows.append([tag, a, b, a == b])
# 1 相對 0050 未創新高表
r = pd.read_csv(RD / 'series/dev_U1_r.csv.gz', index_col=0, parse_dates=True)
D = BL.Data(); c = pd.Series(np.asarray(D.C, float), index=pd.DatetimeIndex(D.IDX))
i = F.index(next(l for l in F if l.startswith('### 相對 0050 未創新高')))
tab = []
for l in F[i:]:
    if l.startswith('| A'):
        tab.append([x.strip() for x in l.strip('|').split('|')])
    elif tab and not l.startswith('|'):
        break
for cell, days, per, w12 in tab:
    nav = pd.concat([pd.Series([1.0], index=[pd.Timestamp('2008-01-02')]), np.exp(r[cell].cumsum())])
    e = c.reindex(nav.index).ffill(); rel = nav / (e / e.iloc[0])
    pk = rel.cummax(); under = rel < pk
    best = cur = 0; st = None; bs = be = None
    for k, (d, u) in enumerate(under.items()):
        if u:
            cur += 1; st = st or d
            if cur > best: best, bs, be = cur, st, d
        else:
            cur = 0; st = None
    eq(f'lag|{cell}|天數', int(days), best)
    a, b = per.split('～'); eq(f'lag|{cell}|期間', (a, b), (str(bs.date()), str(be.date())))
    w = (rel / rel.shift(245) - 1).min()
    chk(f'lag|{cell}|最差12月', float(w12.rstrip('%')), w * 100, 2)
# 2 保留窗
E = H['current_E0']; P = E['paths']
worst = min(P, key=lambda k: P[k]['mdd'])
chk('保留窗|20 條最差 −38.16', -38.16, P[worst]['mdd'] * 100, 2); eq('保留窗|最差路徑 300萬|+1', '300萬|+1', worst)
chk('保留窗|20 條中位 −33.25', -33.25, float(np.median([v['mdd'] for v in P.values()])) * 100, 2)
dr = H['drawdown_report']
eq('保留窗|現行格起訖', ('2024-07-17', '2025-04-09', '2025-07-28'), tuple(dr['A1-B1-C3-D1|200萬|+0'][k] for k in ('peak', 'trough', 'recovered')))
for k in ('CUR', 'BVOL'):
    eq(f'保留窗|{k} 起訖', ('2022-01-17', '2022-10-25', '2024-02-15'), tuple(dr[k][x] for x in ('peak', 'trough', 'recovered')))
for seg, vals in (('2020-03', (-27.07, -28.22, -28.22)), ('2022', (-27.61, -33.96, -33.35)), ('2024-07～2025-04', (-31.16, -27.48, -27.67))):
    for k, v in zip(('A1-B1-C3-D1|200萬|+0', 'CUR', 'BVOL'), vals):
        chk(f'保留窗|空頭|{seg}|{k}', v, dr[k]['bears'][seg] * 100, 2)
# 3 開發窗 20 條回撤
rp = DR['report_paths']
g = rp['A1-B1-C3-D1']; m = {k: v['mdd'] for k, v in g.items()}
chk('開發窗|現行 20 條中位 −50.20', -50.20, float(np.median(list(m.values()))) * 100, 2)
w = min(m, key=m.get); chk('開發窗|現行最差 −54.66', -54.66, m[w] * 100, 2); eq('開發窗|最差路徑 500萬|+2', '500萬|+2', w)
ws = [min(v['mdd'] for v in rp[cl].values()) for cl in rp]
chk('開發窗|36 格最差 最深 −59.50', -59.50, min(ws) * 100, 2); chk('開發窗|36 格最差 最淺 −48.40', -48.40, max(ws) * 100, 2)
# 4 P5
RCs = DR['report_cells']; prs = [(cl, cl[:-1] + '2') for cl in RCs if cl.endswith('D1')]
dd = [RCs[b]['s_median'] - RCs[a]['s_median'] for a, b in prs]
eq('P5|16/18', 16, sum(x > 0 for x in dd)); chk('P5|差最小 −0.04', -0.04, min(dd), 2); chk('P5|差最大 +0.07', 0.07, max(dd), 2)
se = [v['s_nw_se_main'] for v in RCs.values()]; chk('P5|s 標準誤約 0.29（中位）', 0.29, float(np.median(se)), 2)
bad = [x for x in rows if not x[3]]
json.dump({'n': len(rows), 'n_bad': len(bad), 'bad': bad, 'rows': rows}, open(sys.argv[1], 'w'), ensure_ascii=False, indent=0, default=str)
print('checked', len(rows), 'bad', len(bad)); [print(' ', b) for b in bad[:30]]
