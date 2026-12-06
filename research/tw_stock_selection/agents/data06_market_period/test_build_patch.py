#!/usr/bin/env python3
"""DATA-06：build_twse_panel.py 修改的單元測試（整支程式因上游本機副本不在而無法重跑）。只讀。
(1) drop_otc_orphan_tail：對 Asoul/tsec 原檔（SRC）照 build_twse_panel 原流程截 + 號後再套用，比對 removed_rows_v2.csv（窗內 50 列）。
(2) read_mi_index：解析 raw/pre2015/twse_mi_index 已抓日檔，與 asoul 長表同日同代號逐格比對（開、高、收、成交金額、漲跌價差、X）。
python3 -I -B test_build_patch.py → test_build_patch.json
"""
import json, os, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
RS = HERE.parents[1]
sys.path.insert(0, str(RS))
import build_twse_panel as B  # noqa: E402

SRC = Path(os.environ.get('SRC', '/tmp/claude-0/s/948862544759/scratchpad/src_asoul/tsec/data'))
D0, D1 = pd.Timestamp('2007-01-02'), pd.Timestamp('2015-06-30')
cal = pd.DatetimeIndex(pd.read_csv(RS / 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date'])['date'].drop_duplicates().sort_values())
dpc = pd.read_parquet(RS / 'data_panel/panel/close_raw.parquet')
out = {}

# (1)
removed = []
for c in dpc.columns:
    f = SRC / f'{c}.csv'
    if not f.exists(): continue
    a = B.read_exchange(str(f), False).loc[:B.D_ASOUL_END]
    if not a['plus'].any(): continue
    a1 = a.loc[a.index > a.index[a['plus'].to_numpy()].max()]
    a2 = B.drop_otc_orphan_tail(a1, cal)
    gone = a1.index.difference(a2.index)
    removed += [(d, c) for d in gone if D0 <= d <= D1]
mine = {f'{d.date()}|{c}' for d, c in removed}
ref = pd.read_csv(HERE / 'removed_rows_v2.csv', dtype={'code': str})
refk = set(ref['date'].str[:10] + '|' + ref['code'])
out['orphan'] = dict(n_removed_in_window=len(mine), n_ref=len(refk), identical=mine == refk,
                     only_mine=sorted(mine - refk)[:20], only_ref=sorted(refk - mine)[:20])

# (2)
mi = B.read_mi_index()
rows = [(d, c, *r) for c, df in mi.items() for d, r in zip(df.index, df[['o', 'h', 'c', 'val', 'x', 'chgv']].itertuples(index=False))]
m = pd.DataFrame(rows, columns=['date', 'code', 'o', 'h', 'c', 'val', 'x', 'chgv'])
L = pd.read_csv(RS / 'raw/pre2015/asoul_twse_2007_2015H1_v2.csv.gz', dtype={'code': str}, parse_dates=['date'])
L = L[L['date'].isin(m['date'].unique())]
j = m.merge(L, on=['date', 'code'], how='outer', indicator=True)
both = j[j['_merge'] == 'both']
eq = lambda a, b: (np.isclose(a, b, equal_nan=True))
out['mi_index'] = dict(days=sorted(str(d.date()) for d in m['date'].unique()), n_codes=int(m['code'].nunique()), n_rows=int(len(m)),
                       n_both=int(len(both)), only_mi=int((j['_merge'] == 'left_only').sum()), only_asoul=int((j['_merge'] == 'right_only').sum()),
                       only_mi_codes=sorted(j.loc[j['_merge'] == 'left_only', 'code'].unique().tolist()),
                       only_asoul_codes=sorted(j.loc[j['_merge'] == 'right_only', 'code'].unique().tolist()),
                       close_eq=float(eq(both['c'], both['close']).mean()), open_eq=float(eq(both['o'], both['open']).mean()),
                       high_eq=float(eq(both['h'], both['high']).mean()), amount_eq=float(eq(both['val'], both['amount']).mean()),
                       xflag_eq=float((both['x'].astype(int) == both['xflag']).mean()),
                       chg_eq_non_x=float(eq(both.loc[~both['x'].astype(bool), 'chgv'], both.loc[~both['x'].astype(bool), 'change']).mean()))
(HERE / 'test_build_patch.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(out, ensure_ascii=False, indent=1))
