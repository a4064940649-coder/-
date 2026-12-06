# -*- coding: utf-8 -*-
"""MON-40：研究員交易日曆（e50_spliced 的日期）對照市場日 K 的實際交易日。用法：python3 -I -B mon40_calendar.py"""
import glob
import pandas as pd
RS = '/home/user/-/research/tw_stock_selection'
e = pd.read_csv(RS + '/agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', parse_dates=['date'])
cal = set(e.date[(e.date >= '2007-01-02') & (e.date <= '2026-10-22')])
mk = {}
for f in sorted(glob.glob(RS + '/raw/tsd_extra/daily/*/*.parquet')):
    d = pd.read_parquet(f, columns=['date', 'code', 'close'])
    d = d[d.close.notna()]
    for k, v in d.groupby('date').size().items():
        mk[pd.Timestamp(str(k))] = mk.get(pd.Timestamp(str(k)), 0) + v
a = pd.read_csv(RS + '/raw/pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'close'])
for k, v in a[a.close.notna()].groupby('date').size().items():
    k = pd.Timestamp(str(k))
    if k < pd.Timestamp('2015-01-01'):
        mk[k] = mk.get(k, 0) + v
M = {d for d, n in mk.items() if n >= 300 and pd.Timestamp('2007-01-02') <= d <= pd.Timestamp('2026-10-22')}
miss = sorted(M - cal); extra = sorted(cal - M)
out = [f'研究員日曆 {len(cal)} 日；市場日 K（≥300 檔有收盤）{len(M)} 日',
       f'市場有交易、研究員日曆沒有：{len(miss)} 日 ' + ' '.join(str(x.date()) + f'({mk[x]})' for x in miss),
       f'研究員日曆有、市場無（<300 檔）：{len(extra)} 日 ' + ' '.join(str(x.date()) + f'({mk.get(x, 0)})' for x in extra)]
print('\n'.join(out))
open(RS + '/agents/data_monitor/mon40/calendar_check.txt', 'w', encoding='utf-8').write('\n'.join(out) + '\n')
