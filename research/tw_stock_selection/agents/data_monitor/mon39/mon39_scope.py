#!/usr/bin/env python3
"""MON-39 任務二：影響範圍掃描。掃 agents/ 下所有交易明細檔（csv／csv.gz，含 code、ent_date、exit_date 欄），
找出持有期間跨過「2015-08-24 前規則 (b) 改寫的減資恢復日」的部位（ent_date < 恢復日 ≤ exit_date）。
跳過 o_g8p2a_protocol_addendum、live_tracking、o_forward_infra_live（任務規定不碰）。python3 -I -B mon39_scope.py → scope_trades.csv"""
import glob, os
from pathlib import Path
import pandas as pd

AG = Path('/home/user/-/research/tw_stock_selection/agents')
OUT = Path(__file__).resolve().parent
SKIP = ('o_g8p2a_protocol_addendum', 'live_tracking', 'o_forward_infra_live', 'data_monitor/mon39')
a = pd.read_csv(OUT / 'panel_rule_b_all_reduce.csv', dtype={'code': str})
a = a[a['rule_b']].copy(); a['date'] = pd.to_datetime(a['date'])
c28 = pd.read_csv(OUT / 'panel_rule_b_cases.csv', dtype={'code': str})
k28 = set(zip(c28.loc[c28['rule_b'] == True, 'code'], pd.to_datetime(c28.loc[c28['rule_b'] == True, 'date'])))
rows, nfiles = [], 0
for f in sorted(glob.glob(str(AG / '**/*trade*.csv*'), recursive=True)):
    if any(s in f for s in SKIP):
        continue
    try:
        h = pd.read_csv(f, nrows=2)
    except Exception:
        continue
    cols = set(h.columns)
    if not {'code', 'ent_date', 'exit_date'} <= cols:
        continue
    nfiles += 1
    try:
        t = pd.read_csv(f, dtype={'code': str}, usecols=[c for c in ('code', 'ent_date', 'exit_date', 'cost', 'version', 'cell', 'pnl') if c in cols])
    except Exception:
        continue
    t['code'] = t['code'].astype(str).str.replace(r'\.0$', '', regex=True)
    t['ent_date'] = pd.to_datetime(t['ent_date'], errors='coerce'); t['exit_date'] = pd.to_datetime(t['exit_date'], errors='coerce')
    x = t.merge(a[['code', 'date', 'news_class', 'err']], on='code')
    x = x[(x['ent_date'] < x['date']) & (x['exit_date'] >= x['date'])]
    for _, r in x.iterrows():
        rows.append(dict(file=os.path.relpath(f, AG), code=r['code'], date=r['date'].date(), in_28=(r['code'], r['date']) in k28, news_class=r['news_class'],
                         ent_date=r['ent_date'].date(), exit_date=r['exit_date'].date(), cost=r.get('cost'), version=r.get('version', r.get('cell', '')), err=r['err']))
S = pd.DataFrame(rows)
S.to_csv(OUT / 'scope_trades.csv', index=False, float_format='%.6f')
print('掃描交易檔', nfiles, '個；跨越部位', len(S))
if len(S):
    print(S.groupby('file').agg(n=('code', 'size'), n28=('in_28', 'sum')).to_string())
