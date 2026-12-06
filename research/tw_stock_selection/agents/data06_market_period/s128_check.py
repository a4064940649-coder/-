#!/usr/bin/env python3
"""DATA-06: does the asoul transfer-stock gap change S128's limit-down breadth signal A (train 2008-2014 part)?
Read-only. Builds an augmented long table in the scratchpad only (never in raw/):
  (i)  asoul minus the 44 pre-transfer TPEx rows (v2_asoul_rows_on_tpex_days.csv)
  (ii) + data_panel cells the asoul file lacks (2010+ k66 source; 2007-2009 cannot be filled from local data)
       change = close - previous data_panel close; xflag = 1 on data_panel flag 1/2/3 days (ex-right / reset) so they are not counted.
Then runs s128lib.build_signals() unchanged on both versions and compares ratio and A days.
python3 -I -B s128_check.py   -> s128_check.json, s128_check_days.csv
"""
import json, os, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
RS = HERE.parents[1]
SCR = Path(os.environ.get('SCR', '/tmp/claude-0/s/948862544759/scratchpad')) / 'data06'
SCR.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(RS / 'agents/s128_panic_rebound'))
import s128lib  # noqa: E402

a = pd.read_csv(RS / 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str})
bad = pd.read_csv(HERE / 'v2_asoul_rows_on_tpex_days.csv', dtype={'code': str})[['date', 'code']]
key = a['date'] + '|' + a['code']; badk = set(bad['date'] + '|' + bad['code'])
a2 = a[~key.isin(badk)]
dpc = pd.read_parquet(RS / 'data_panel/panel/close_raw.parquet').loc['2006-12-01':'2014-12-31']
dpf = pd.read_parquet(RS / 'data_panel/panel/flag.parquet').loc[dpc.index]
prev = dpc.ffill().shift(1)            # previous observed close (suspension gaps: previous traded close)
st = pd.DataFrame({'close': dpc.stack(), 'prev': prev.stack(future_stack=True).reindex(dpc.stack().index),
                   'flag': dpf.stack(future_stack=True).reindex(dpc.stack().index)}).reset_index()
st.columns = ['date', 'code', 'close', 'prev', 'flag']
st['date'] = pd.to_datetime(st['date']).dt.strftime('%Y-%m-%d')
st = st[st['date'] >= '2007-01-02']
have = set(a2['date'] + '|' + a2['code'])
fill = st[~(st['date'] + '|' + st['code']).isin(have) & ~(st['date'] + '|' + st['code']).isin(badk) & st['prev'].notna()].copy()
fill['change'] = fill['close'] - fill['prev']
fill['xflag'] = fill['flag'].isin([1, 2, 3]).astype(int)
aug = pd.concat([a2, fill[['date', 'code', 'close', 'change', 'xflag']]], ignore_index=True).sort_values(['date', 'code'])
p_aug = SCR / 'asoul_aug_for_s128.csv.gz'
aug.to_csv(p_aug, index=False)

s_orig = s128lib.build_signals(cut='2021-12-31')
s128lib.PRE = p_aug
s_aug = s128lib.build_signals(cut='2021-12-31')
j = s_orig[['ratio', 'A', 'defined']].join(s_aug[['ratio', 'A']], rsuffix='_aug')
j = j.loc['2008-01-01':'2015-12-31']
diffA = j[j['A'] != j['A_aug']]
diffA.to_csv(HERE / 's128_check_days.csv')
fy = fill.groupby(fill['date'].str[:4]).size()
out = dict(n_fill_rows=int(len(fill)), fill_rows_by_year={k: int(v) for k, v in fy.items()},
           n_removed_tpex_rows=int((key.isin(badk)).sum()),
           ratio_abs_diff_mean_2010_2014=float((j['ratio_aug'] - j['ratio']).loc['2010':'2014'].abs().mean()),
           ratio_rel_diff_median_on_days_ratio_ge_2pct=float(((j['ratio_aug'] / j['ratio'] - 1)[j['ratio'] >= 0.02]).median()),
           A_days_orig_2008_2015=int(j['A'].sum()), A_days_aug_2008_2015=int(j['A_aug'].sum()),
           A_days_differ=int(len(diffA)), A_differ_dates=[str(d.date()) for d in diffA.index])
(HERE / 's128_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(out, ensure_ascii=False, indent=1))
