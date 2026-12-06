"""MON-08 監控 B3／B4：訊號時差、反分割／分割／停牌事件日抽查。python3 -I -B m_events.py"""
import json, sys
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import m_recalc as M   # 監控員自己的程式
al = M.al
res = {}
a = al.loc['2007-01-01':'2026-10-22']
res['對齊_us_close_date早於tw_date_全部'] = bool((a['us_close_date'] < a.index).all())
tt = pd.to_datetime(a['us_close_taipei_time'])
res['對齊_美股收盤台北時間早於台股開盤09:00_全部'] = bool((tt < a.index + pd.Timedelta(hours=9)).all())
res['對齊_最晚美股收盤台北時間'] = str(tt.dt.time.max())
res['訊號抽查'] = {d: dict(zip(['risk_high', 'us_close_used'], [M.risk_on(pd.Timestamp(d))[0], str(M.risk_on(pd.Timestamp(d))[1].date())]))
                for d in ['2014-11-12', '2014-12-12', '2015-01-14', '2015-02-11', '2015-07-15', '2018-10-15', '2025-06-12', '2025-06-18', '2026-03-12']}
# SOX 均線含當日：2018-10-15 用 2018-10-12 收盤
us = pd.Timestamp('2018-10-12'); s = M.sox.loc[:us]
res['2018-10-15_訊號細節'] = dict(sox_close=round(float(s.iloc[-1]), 2), ma200_含當日=round(float(s.iloc[-200:].mean()), 2), risk=bool(s.iloc[-1] < s.iloc[-200:].mean()))
nav = pd.read_csv(HERE.parent / 'nav_long_s138.csv.gz', parse_dates=['date']).set_index('date')
r = nav.pct_change()
R = M.R; px = M.px
raw = px[px.code == '00632R'].set_index('date').sort_index()
ev = {}
for d in ['2024-12-03', '2024-12-11', '2024-12-12', '2024-12-13', '2024-12-16']:
    t = pd.Timestamp(d)
    ev[d] = dict(G2日報酬=round(float(r.loc[t, 'v3_strict_G2']), 6), 原版日報酬=round(float(r.loc[t, 'v3_strict_orig']), 6),
                 G2避險比例=round(float(nav.loc[t, 'v3_strict_G2_hedge']), 4),
                 原始收盤00632R=float(raw.loc[t, 'close']) if t in raw.index else None, 調整後收盤=float(R.loc[t, 'close']) if t in R.index else None)
ev['2024-12-11_00632R_調整後日報酬'] = round(float(R.loc['2024-12-11', 'close'] / R.loc['2024-12-03', 'close'] - 1), 5)
ev['2024-12-11_00632R_未調整日報酬'] = round(float(raw.loc['2024-12-11', 'close'] / raw.loc['2024-12-03', 'close'] - 1), 4)
# 12-12：開盤進場後，盤中 00632R 22.90→22.88；拆解 G2 日報酬
t = pd.Timestamp('2024-12-12'); tp = pd.Timestamp('2024-12-11')
b = M.load_base('base_daily_v3.csv.gz')
h = float(nav.loc[t, 'v3_strict_G2_hedge'])
ev['2024-12-12_拆解'] = dict(研究G2=float(r.loc[t, 'v3_strict_G2']), 原版=float(r.loc[t, 'v3_strict_orig']),
                           盤中00632R=float(R.loc[t, 'close'] / R.loc[t, 'open'] - 1), 盤中0050含息=float(b.loc[t, 'e50C'] / b.loc[t, 'e50O'] - 1), 收盤避險比例=h)
d = r.loc['2024-12-04':'2024-12-10', ['v3_strict_G2', 'v3_strict_orig']]
ev['00632R停牌_2024-12-04～10_G2減原版最大差'] = float((d.v3_strict_G2 - d.v3_strict_orig).abs().max()) if len(d) else None
ev['00632R停牌期間交易日數'] = int(len(d))
ev['00632R停牌期間換股執行日'] = [str(x.date()) for x in b.loc['2024-12-04':'2024-12-10'].index[b.loc['2024-12-04':'2024-12-10', 'exec_day']]]
d = r.loc['2025-06-11':'2025-06-24', ['v3_strict_G2', 'v3_strict_orig']]
ev['0050分割停牌_2025-06-11～24_G2減原版最大差'] = float((d.v3_strict_G2 - d.v3_strict_orig).abs().max())
ev['0050分割停牌期間換股執行日'] = [str(x.date()) for x in b.loc['2025-06-11':'2025-06-17'].index[b.loc['2025-06-11':'2025-06-17', 'exec_day']]]
ev['2025-06_G2避險比例最大'] = float(nav.loc['2025-05-15':'2025-07-31', 'v3_strict_G2_hedge'].abs().max())
# 全期：G2 日報酬與原版不同的日子都在有避險部位的期間
diff = (r['v3_strict_G2'] - r['v3_strict_orig']).abs()
hp = nav['v3_strict_G2_hedge'].shift(1).fillna(0).abs() + nav['v3_strict_G2_hedge'].fillna(0).abs()
ev['G2與原版不同但前後都沒部位的日數'] = int(((diff > 1e-7) & (hp == 0)).sum())
ev['G2_2015-01-14～06-30_避險比例最大'] = float(nav.loc['2015-01-14':'2015-06-30', 'v3_strict_G2_hedge'].abs().max())
res['事件'] = ev
json.dump(res, open(HERE / 'm_events.json', 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(res, ensure_ascii=False, indent=1, default=str))
