#!/usr/bin/env python3
"""產生 trading_days.txt（本機日 K 2015 起的交易日）與 codes_finmind.txt（FinMind 外資持股要抓的代號，依優先序）。
優先序：①上市普通股，依 2015 起日成交額中位數由大到小；②上櫃普通股同法；③上游月底外資持股表出現過、但 2015 後日 K 沒有的 4 碼代號（早年下市股）。"""
import glob, gzip, sys
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
TSD = HERE.parent / 'tsd_extra'
sys.path.insert(0, str(TSD))
from tsd_extra_load import load  # noqa
d = load('daily', '2015-01-01', '2026-12-31', columns=['date', 'code', 'market', 'amount'])
d = d[d.market.isin(['twse', 'tpex'])]
days = sorted(pd.to_datetime(d['date'].astype(str)).dt.strftime('%Y-%m-%d').unique())
(HERE / 'trading_days.txt').write_text('\n'.join(days) + '\n')
s = d[d.code.str.match(r'^[1-9]\d{3}$')]
med = s.groupby(['market', 'code']).amount.median().reset_index().sort_values('amount', ascending=False)
tw = list(med[med.market == 'twse'].code); ot = [c for c in med[med.market == 'tpex'].code if c not in set(tw)]
old = set()
for f in glob.glob(str(HERE / 'upstream_tsd/data/meta/foreign_holding/foreign_holding_*.csv.gz')):
    x = pd.read_csv(f, dtype=str, usecols=['stock_id'])
    old |= set(x.stock_id[x.stock_id.str.match(r'^[1-9]\d{3}$')])
old = sorted(old - set(tw) - set(ot))
(HERE / 'codes_finmind.txt').write_text('\n'.join(tw + ot + old) + '\n')
print(len(days), days[0], days[-1], 'twse', len(tw), 'tpex', len(ot), 'old', len(old))
