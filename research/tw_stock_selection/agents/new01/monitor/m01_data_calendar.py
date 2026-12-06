#!/usr/bin/env python3
"""MON-37 稽核 NEW-01：CB 原始資料完整性、交易日曆對證交所日曆。python3 -I -B m01_data_calendar.py <twse_dates.txt>
不 import cblib/run.py。只讀。輸出印到 stdout（由 shell tee -a 存 monitor/m01_out.txt）。"""
import sys, glob
import numpy as np, pandas as pd
RS = '/home/user/-/research/tw_stock_selection'
fs = sorted(glob.glob(f'{RS}/raw/ext_cb/cb_daily/cb_daily_*.csv.gz'))
d = pd.concat([pd.read_csv(f, dtype={'cb_id': str}) for f in fs], ignore_index=True)
print('全部列', len(d), d['trade_type'].value_counts().to_dict())
e = d[d['trade_type'] == '等價'].copy()
e['date'] = pd.to_datetime(e['date'])
print('等價列', len(e), '(date,cb_id) 重複', int(e.duplicated(['date', 'cb_id']).sum()))
has_c = e['close'].notna() & (e['close'] > 0)
has_o = e['open'].notna() & (e['open'] > 0)
tr = pd.to_numeric(e['trades'], errors='coerce').fillna(0)
un = pd.to_numeric(e['units'], errors='coerce').fillna(0)
print('有收盤列', int(has_c.sum()), '有開盤列', int(has_o.sum()), '收盤有但開盤無', int((has_c & ~has_o).sum()), '開盤有但收盤無', int((~has_c & has_o).sum()))
print('有收盤但筆數=0', int((has_c & (tr == 0)).sum()), '有收盤但單位=0', int((has_c & (un == 0)).sum()), '無收盤但筆數>0', int((~has_c & (tr > 0)).sum()), '無收盤但單位>0', int((~has_c & (un > 0)).sum()))
x = e[has_c & has_o]
bad = (x['close'] > x['high'] + 1e-9) | (x['close'] < x['low'] - 1e-9) | (x['open'] > x['high'] + 1e-9) | (x['open'] < x['low'] - 1e-9)
print('開／收不在高低之間', int(bad.sum()))
ratio = x['amount_twd'] / (x['units'] * x['avg_price'] * 1000)
print('金額÷(單位×均價×1000) 分位', ratio.quantile([0.001, 0.01, 0.5, 0.99, 0.999]).round(4).to_dict())
ratio2 = x['amount_twd'] / (x['units'] * 1000)
inr = (ratio2 >= x['low'] - 0.011) & (ratio2 <= x['high'] + 0.011)
print('金額/單位/1000 落在當日高低價之間的比例（驗 1 單位＝面額 10 萬、百元價）', round(float(inr.mean()), 5))
# 無成交列的 close 是否被填成 next_ref（若有，等於假成交）
noc = e[~has_c]
print('無成交列', len(noc), 'avg_price 有值比例', round(float(noc['avg_price'].notna().mean()), 4), 'next_ref 有值比例', round(float(noc['next_ref'].notna().mean()), 4))
# 有成交列 close 恰等於前一列 next_ref 的比例（只描述）
print('價格極值：有成交收盤 min/max', float(x['close'].min()), float(x['close'].max()))
print('有成交收盤 >1000 列數', int((x['close'] > 1000).sum()), ' <50 列數', int((x['close'] < 50).sum()))
# 交易日曆
END = pd.Timestamp('2026-10-22')
cal = pd.DatetimeIndex(sorted(e['date'].unique()))
calE = cal[cal <= END]
print('CB 等價日曆', len(cal), cal[0].date(), cal[-1].date(), '；到 2026-10-22：', len(calE))
allcal = pd.DatetimeIndex(sorted(pd.to_datetime(d['date']).unique()))
print('含議價/合計列的日曆', len(allcal), '與等價日曆差', len(allcal.difference(cal)))
tw = pd.DatetimeIndex(pd.to_datetime(pd.read_csv(sys.argv[1], header=None)[0]))
a = pd.read_csv(f'{RS}/raw/pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date'])
asoul = pd.DatetimeIndex(sorted(pd.to_datetime(a['date']).unique()))
print('證交所日 K（bot 封存 early+universe）', len(tw), tw[0].date(), tw[-1].date(), '；asoul 2007～2015H1', len(asoul), asoul[0].date(), asoul[-1].date())
lo, hi = pd.Timestamp('2007-01-02'), END
twr = tw[(tw >= lo) & (tw <= hi)]
asr = asoul[(asoul >= lo) & (asoul <= hi)]
ref = twr.union(asr)
print('參考日曆（兩來源聯集）2007-01-02～2026-10-22：', len(ref), '；bot', len(twr), '；asoul', len(asr))
print('  bot 與 asoul 重疊期間不一致：', [str(z.date()) for z in twr[(twr <= asr[-1]) & (twr >= asr[0])].symmetric_difference(asr)][:30])
print('  CB 有、參考沒有：', [str(z.date()) for z in calE.difference(ref)])
print('  參考有、CB 沒有：', [str(z.date()) for z in ref.difference(calE)])
for y in range(2007, 2027):
    nc = int(((calE.year == y)).sum()); nr = int((ref.year == y).sum())
    if nc != nr:
        print('  年度不符', y, nc, nr)
print('2007-12-31 在 CB 日曆', pd.Timestamp('2007-12-31') in cal, '；在證交所日曆', pd.Timestamp('2007-12-31') in ref)
print('2007-12-28 之後前 3 個 CB 交易日', [str(z.date()) for z in cal[cal > pd.Timestamp('2007-12-28')][:3]])
# 每日等價列數是否異常少（缺檔）
cnt = e[e['date'] <= END].groupby('date').size()
print('每日等價列數 min/中位/max', int(cnt.min()), int(cnt.median()), int(cnt.max()), '最少 5 天', {str(k.date()): int(v) for k, v in cnt.nsmallest(5).items()})
