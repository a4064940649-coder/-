#!/usr/bin/env python3
"""MON-53 任務 3：交易日曆核對（自寫；不 import agents/mix05 任何程式）。python3 -I -B mon53_calendar.py
- 自行計算 tsd 上市日K（market=twse）：(a) 有列日期（GOV-01 B0 定義）、(b) 有收盤>0 的檔數 ≥300（FWD-01 v2 定義）；
- 與 raw/ext_ownership/trading_days.txt、agents/data02_collect/trading_days_twse_2004_2026.txt、GOV-01 B1 週六補班／平日休市清單比對；
- 每日檔數分布（最低檔數、離 300 門檻多遠）、近 3 年逐日一致性、週六補班、颱風／臨時休市、每月最後交易日。
輸出：calendar_compare.csv、calendar_monthend.csv、calendar_stdout.txt（由 tee 產生）。"""
import glob
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
OUT = RS / 'agents/data_monitor/mon53'
fs = sorted(glob.glob(str(RS / 'raw/tsd_extra/daily/*/*.parquet')))
parts = []
for f in fs:
    x = pd.read_parquet(f, columns=['date', 'market', 'close'])
    x = x[x['market'] == 'twse']
    parts.append(pd.DataFrame({'date': pd.to_datetime(x['date'].astype(str).str.slice(0, 10)),
                               'ok': pd.to_numeric(x['close'], errors='coerce').gt(0)}))
a = pd.concat(parts, ignore_index=True)
rows_any = a.groupby('date').size()
rows_ok = a.groupby('date')['ok'].sum()
A = pd.DatetimeIndex(sorted(rows_any.index))                       # GOV-01：有列
B = pd.DatetimeIndex(sorted(rows_ok[rows_ok >= 300].index))         # FWD v2：收盤>0 ≥300
print(f'tsd parquet {len(fs)} 檔；有列日 {len(A)}（{A[0].date()}～{A[-1].date()}）；≥300 檔日 {len(B)}（{B[0].date()}～{B[-1].date()}）')
print(f'有列但 <300：{[str(d.date()) for d in A.difference(B)]}')
print(f'每日收盤>0 檔數：最少 {int(rows_ok.min())}（{rows_ok.idxmin().date()}）、5 百分位 {rows_ok.quantile(.05):.0f}、中位 {rows_ok.median():.0f}；'
      f'<500 檔日數 {(rows_ok < 500).sum()}；2015 年最少 {int(rows_ok[rows_ok.index.year == 2015].min())}、2024 起最少 {int(rows_ok[rows_ok.index >= "2024-01-01"].min())}')
lowd = rows_ok.sort_values().head(8)
print('檔數最少 8 日：' + '、'.join(f'{d.date()}:{int(v)}' for d, v in lowd.items()))


def rd(p):
    v = [x.strip() for x in Path(p).read_text().splitlines() if x.strip() and not x.lower().startswith('date')]
    return pd.DatetimeIndex(pd.to_datetime(v, format='%Y-%m-%d'))


C = rd(RS / 'raw/ext_ownership/trading_days.txt')
Dd = rd(RS / 'agents/data02_collect/trading_days_twse_2004_2026.txt')
sat = rd(RS / 'agents/data_monitor/gov01/B1_weekend_trading_days.csv')
wkd = pd.read_csv(RS / 'agents/data_monitor/gov01/B1_weekday_nontrading.csv', parse_dates=['date'])['date']
rows = []
for nm, S in (('trading_days.txt(ext_ownership)', C), ('data02 trading_days_twse_2004_2026', Dd), ('tsd 有列（GOV-01 定義）', A)):
    lo, hi = max(S[0], B[0]), min(S[-1], B[-1])
    b = B[(B >= lo) & (B <= hi)]; s = S[(S >= lo) & (S <= hi)]
    m1 = b.difference(s); m2 = s.difference(b)
    rows.append(dict(source=nm, start=lo.date(), end=hi.date(), n_fwd=len(b), n_src=len(s), fwd_not_src=len(m1), src_not_fwd=len(m2),
                     list_fwd_not_src=' '.join(str(x.date()) for x in m1[:20]), list_src_not_fwd=' '.join(str(x.date()) for x in m2[:20])))
    for y0 in ('2024-01-01',):
        b3 = b[b >= y0]; s3 = s[s >= y0]
        rows.append(dict(source=nm + '（2024 起近 3 年）', start=max(b3[0], s3[0]).date(), end=hi.date(), n_fwd=len(b3), n_src=len(s3),
                         fwd_not_src=len(b3.difference(s3)), src_not_fwd=len(s3.difference(b3)),
                         list_fwd_not_src=' '.join(str(x.date()) for x in b3.difference(s3)[:20]), list_src_not_fwd=' '.join(str(x.date()) for x in s3.difference(b3)[:20])))
cc = pd.DataFrame(rows)
cc.to_csv(OUT / 'calendar_compare.csv', index=False)
print(cc[['source', 'start', 'end', 'n_fwd', 'n_src', 'fwd_not_src', 'src_not_fwd', 'list_fwd_not_src', 'list_src_not_fwd']].to_string(index=False))

# 週六補班
satB = B[B.weekday >= 5]
print(f'\nFWD 日曆中週末日期（2015 起）：{[str(d.date()) for d in satB]}')
satG = sat[sat >= B[0]]
print(f'GOV-01 週六補班（2015 起）：{[str(d.date()) for d in satG]}；FWD 是否全含：{set(satG) <= set(B)}；最後一次 {sat[-1].date()}')
# 平日休市（2015 起）：GOV-01 清單 vs FWD
wk15 = pd.DatetimeIndex(wkd[wkd >= B[0]])
allwk = pd.bdate_range(B[0], B[-1])
fwd_wk_closed = allwk.difference(B)
print(f'平日休市 2015 起：GOV-01 {len(wk15[wk15 <= B[-1]])} 日、FWD 推得 {len(fwd_wk_closed)} 日、差集 {[str(d.date()) for d in fwd_wk_closed.symmetric_difference(wk15[wk15 <= B[-1]])]}')
# 颱風／臨時休市：非固定假日的平日休市（2015 起，列出非 1-2 月春節、非國定假日的單日）
fixed_md = {'01-01', '02-28', '04-04', '04-05', '05-01', '10-10'}
cand = [d for d in fwd_wk_closed if d.strftime('%m-%d') not in fixed_md and d.month not in (1, 2)]
print('2015 起平日休市（排除元旦、228、清明 4/4–4/5、5/1、國慶與 1–2 月）：' + ' '.join(str(d.date()) for d in cand))
for d in ['2015-08-07', '2015-09-28', '2016-07-08', '2016-09-14', '2016-09-27', '2016-09-28', '2019-08-09', '2023-08-03', '2024-07-24', '2024-07-25',
          '2024-10-02', '2024-10-03', '2024-10-31', '2025-08-13']:
    t = pd.Timestamp(d)
    print(f'  {d}：FWD {"交易" if t in B else "休市"}；trading_days.txt {"交易" if t in C else "休市"}；tsd 列數 {int(rows_any.get(t, 0))}')
# 每月最後交易日（2023 起）比對
me = []
for per in pd.period_range('2023-01', B[-1].to_period('M') - 1, freq='M'):
    b = B[B.to_period('M') == per]; c = C[C.to_period('M') == per]
    me.append(dict(month=str(per), fwd_last=b[-1].date(), td_last=c[-1].date() if len(c) else '', same=bool(len(c) and b[-1] == c[-1]),
                   last_is_calendar_last=bool(b[-1] == per.end_time.normalize()), weekday=b[-1].day_name()))
me = pd.DataFrame(me)
me.to_csv(OUT / 'calendar_monthend.csv', index=False)
print(f'\n2023-01～{me.month.iloc[-1]} 月底最後交易日：{len(me)} 個月、FWD 與 trading_days.txt 不同 {int((~me.same).sum())} 個；'
      f'最後交易日＝該月最後日曆日 {int(me.last_is_calendar_last.sum())} 個（其餘需等下月日期或 --assume-last）')
# 年底
for y in range(2015, 2026):
    b = B[B.year == y]
    print(f'  {y} 年最後交易日 {b[-1].date()}（{b[-1].day_name()}）', end='')
print()
print(f'2026-12 目前：FWD {[str(d.date()) for d in B[B >= "2026-12-01"]]}；trading_days.txt {[str(d.date()) for d in C[C >= "2026-12-01"]]}')
