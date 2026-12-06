#!/usr/bin/env python3
"""MON-03 B2：抽 14 個日期比對輸入價格與第二來源（只輸出相對差與是否一致，不輸出價格）。
加權：integrate_o6 taiex_twii vs ext_usmkt TAIEX__cnyes（第二來源）。
TX 持有契約收盤：fut_daily_TX vs chijiun all_contracts（2016-10 起，原研究行情，第二來源）；
  2008～2015 沒有 TX 第二來源，只能對 daily_summary 近月（同為期交所來源、不同整理程式，當弱核對）。"""
import json
import pandas as pd
RS = '/home/user/-/research/tw_stock_selection/'
tw = pd.read_csv(RS + 'agents/integrate_o6/data/taiex_twii.csv', parse_dates=['date']).drop_duplicates('date').set_index('date').close
cn = pd.read_csv(RS + 'raw/ext_usmkt/tables/by_source/TAIEX__cnyes.csv.gz', parse_dates=['date']).drop_duplicates('date').set_index('date').close
tx = pd.read_csv(RS + 'raw/ext_taifex/tables/fut_daily_TX.csv.gz', dtype={'expiry': str}, usecols=['date', 'expiry', 'session', 'is_spread', 'close'])
tx = tx[(tx.session == 'regular') & (tx.is_spread == 0) & tx.expiry.str.fullmatch(r'\d{6}')]; tx['date'] = pd.to_datetime(tx.date)
ds = pd.read_csv(RS + 'raw/ext_taifex/tables/daily_summary.csv.gz', usecols=['date', 'tx_near_month', 'tx_near_close'], dtype={'tx_near_month': str}, parse_dates=['date']).set_index('date')
ch = pd.read_csv('/home/user/chijiun/tx-flow-trend-backtest/input/all_contracts.csv', encoding='utf-8-sig', parse_dates=['date'])
dates = ['2008-03-20', '2008-10-27', '2008-11-06', '2009-03-03', '2010-05-20', '2011-08-09', '2012-12-28', '2013-06-24', '2014-10-16',
         '2015-08-24', '2017-08-03', '2020-03-19', '2022-10-25', '2025-04-09']
rows = []
for d in map(pd.Timestamp, dates):
    r = {'date': str(d.date())}
    r['taiex_rel_diff_vs_cnyes'] = round(float(tw[d] / cn[d] - 1), 6) if d in tw.index and d in cn.index else None
    m = ds.loc[d, 'tx_near_month'] if d in ds.index else None
    t = tx[(tx.date == d) & (tx.expiry == m)]
    r['tx_near_close_rel_diff_vs_daily_summary'] = round(float(t.close.iloc[0] / ds.loc[d, 'tx_near_close'] - 1), 6) if len(t) else None
    c = ch[(ch.date == d) & (ch.contract == 'TX' + str(m))]
    r['tx_near_close_rel_diff_vs_chijiun'] = round(float(t.close.iloc[0] / c.close.iloc[0] - 1), 6) if len(c) and len(t) else '無第二來源（2016-10 前）'
    rows.append(r)
json.dump(rows, open(RS + 'agents/long_s119/monitor/b2_out.json', 'w'), ensure_ascii=False, indent=1)
for r in rows: print(r)
