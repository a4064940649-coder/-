#!/usr/bin/env python3
"""S116 資料與時點檢查（不看任何報酬）→ data_check.json。python3 -I -B data_check.py"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import s116lib as L

D = L.load_all()
dates = D['dates']
out = dict(id='S116', written='2026-12-04', note='只檢查資料與時點，不計算任何報酬。')
out['panel'] = dict(first=str(dates[0].date()), last=str(dates[-1].date()), n_days=len(dates), n_codes=len(D['codes']),
                    e50_last=str(dates[np.flatnonzero(np.isfinite(D['E5']))[-1]].date()))

# 1. X 區段長度與 4 日區段逐日型態
X = D['X']; codes = D['codes']
lens = {}
for c, s in D['xstart'].items():
    j = int(D['col'][c])
    for i in s:
        k = i
        while k < len(dates) and X[k, j]:
            k += 1
        lens[k - i] = lens.get(k - i, 0) + 1
out['x_run_lengths_top'] = {int(k): int(v) for k, v in sorted(lens.items(), key=lambda kv: -kv[1])[:8]}
cols = ['date', 'code', 's_sell', 's_buy', 's_ret', 's_balance']
mg = pd.concat([L.load('margin_twse', columns=cols), L.load('margin_tpex', columns=cols)])
mg = mg[mg.code.isin(codes)]; mg['date'] = pd.to_datetime(mg.date)
piv = {k: mg.pivot_table(index='date', columns='code', values=k).reindex(index=dates, columns=codes).to_numpy() for k in cols[2:]}
del mg
pat = {k: [] for k in range(-2, 5)}
n4 = 0; by_year = {}
for c, s in D['run4'].items():
    j = int(D['col'][c])
    for i in s:
        n4 += 1; y = dates[i].year; by_year[y] = by_year.get(y, 0) + 1
        if i < 2 or i + 4 >= len(dates):
            continue
        for k in range(-2, 5):
            pat[k].append((piv['s_sell'][i + k, j], piv['s_buy'][i + k, j], piv['s_balance'][i + k, j]))
tab = {}
for k, v in pat.items():
    a = np.array(v, float)
    tab[f'D{k:+d}'] = dict(share_with_short_sell=float(np.nanmean(a[:, 0] > 0)), sum_cover_buy=float(np.nansum(a[:, 1])),
                         sum_short_balance=float(np.nansum(a[:, 2])))
out['run4_events'] = dict(n=n4, by_year={int(k): v for k, v in sorted(by_year.items())},
                          by_month={int(m): int(v) for m, v in pd.Series([dates[i].month for s in D['run4'].values() for i in s]).value_counts().sort_index().items()})
out['run4_daily_pattern'] = tab
out['run4_interpretation'] = ('D+0＝X 區段第一天：仍有約三成事件出現融券賣出（不是停止日）；D+1 融券賣出全為 0、融券買進（回補）最大、'
                              '收盤後融券餘額幾乎歸零 → D+1＝實際最後回補日；D+0 的 X 是「次日起停止融券賣出」的註記，D+0 盤後公布。'
                              '初篩（idea01）的 D0 出場＝最後回補日前一天收盤。本研究出場改在 D+1（最後回補日）收盤，且只在 D+0 盤後看到 X 之後才知道。')

# 2. 事前近似：去年同事件 + N 天
r4 = pd.DataFrame([(c, int(i)) for c, s in D['run4'].items() for i in s], columns=['code', 'i'])
act = {c: g.i.values for c, g in r4.groupby('code')}
acc = {}
for off in (357, 364, 365, 371):
    err = []
    for c, i in zip(r4.code, r4.i):
        t = dates[i] + pd.Timedelta(days=off)
        if t > dates[-1]:
            continue
        h = int(dates.searchsorted(t)); d = act[c] - h; err.append(int(d[np.argmin(np.abs(d))]))
    e = pd.Series(err)
    acc[f'+{off}d'] = dict(n=int(len(e)), exact=float((e == 0).mean()), abs_le1=float((e.abs() <= 1).mean()), abs_le3=float((e.abs() <= 3).mean()),
                           abs_le5=float((e.abs() <= 5).mean()), abs_le10=float((e.abs() <= 10).mean()), median=float(e.median()),
                           q10=float(e.quantile(.1)), q90=float(e.quantile(.9)))
out['proxy_accuracy_trading_days'] = acc
out['proxy_choice'] = ('選 +364 天（同星期幾）：完全命中率最高、誤差中位數 0；只看「預測日與實際 X 首日的交易日誤差」，沒有看報酬。'
                      '約 46% 誤差在 ±3 個交易日內、63% 在 ±5 日內、25% 誤差 >10 日或今年沒有同類事件 → 近似很粗，'
                      '等於把「進場日」打散在 D0−L 前後，會稀釋初篩看到的效果。')

# 3. 初篩事件數重現（定義同 prescreen.py：D0−10 收盤、券資比 ≥20%、融券 ≥300、20 日均值 ≥1,000 萬，2016～2021）
cnt = 0
for c, i in zip(r4.code, r4.i):
    j = int(D['col'][c]); k = i - 10
    if k < 1 or not ('2016-01-01' <= str(dates[k].date()) <= '2021-12-31'):
        continue
    sb, mb, adv = D['SB'][k, j], D['MB'][k, j], D['ADV'][k - 1, j]
    if np.isfinite(sb) and np.isfinite(mb) and mb > 0 and sb >= 300 and sb / mb >= 0.2 and adv >= 1e7:
        cnt += 1
out['prescreen_event_count_reproduced'] = dict(n=cnt, prescreen_n=455, note='ADV 口徑差一天（本處用到 k−1），數量應接近。')

# 4. 預測事件數
P = L.predicted_events(D)
out['predicted_events'] = dict(n=int(len(P)), by_year={int(k): int(v) for k, v in pd.Series([dates[h].year for h in P.hat]).value_counts().sort_index().items()})

# 5. 參考價與資料
REF = D['REF']; C = D['C']
out['price_checks'] = dict(share_close_nan=float(np.isnan(C).mean()),
                           note='參考價：除權息（TWT49U、otc_exright）與減資（twse_reduce、otc_reduce）當日用官方參考價，其餘用最近成交收盤；'
                                '日報酬 |r|>10.5% 視為公司行動或資料問題設 0，逐筆回報次數。漲跌停價＝參考價 ±10% 依跳動點取整（2015-06 起 10%）。')

# 6. 時點聲明
out['timing'] = dict(
    stop_announcement=('本機沒有交易所「停券預告表」、股東會日期（MOPS 重大訊息）、除權息預告表（TWT48U）。'
                       '實務上股東會由董事會決議（通常 2～3 月）、停止過戶日為股東會前 60 日，交易所會在停券前數週公告；但本機無法逐筆證明公告日早於 D0−L。'
                       '所以正式策略不用實際 D0 決定進場。'),
    entry_rule=('進場日 E＝D0_hat − L，D0_hat＝去年同股 4 日 X 區段首日 + 364 天（取 ≥ 的第一個交易日）。去年資料在今年任何時點都已公開。'
                'E 開盤買；條件只用 E−1 盤後已公布的融資融券餘額與截至 E−1 的 20 日均成交值；E−1 往前 40 個交易日內已出現 X 區段者不進場（本季事件已過）。'),
    exit_rule=('出場：E 以後第一次出現 X 區段首日 s*（s* 盤後公布）→ s*+1（實際最後回補日）收盤賣；超過 D0_hat+10 仍無 X → D0_hat+10 收盤賣。'
               '出場只用已公布的 X 註記，完全事前可得。'),
    short_ratio='券資比＝E−1 的融券餘額 ÷ 融資餘額（E−1 盤後公布）；進場在 E 開盤，晚於公布時點。',
    oracle_reference='另報「已知實際 D0」的版本（D0−L 開盤進、D0+1 收盤出）當參考上限，不列入判定，因為進場時點無法在本機證明事前可得。',
    closing_auction=('上市、上櫃收盤皆為 13:25～13:30 集合競價，可用收盤價成交（市價或漲跌停限價委託）；滑價每邊 0.3%＋半跳動點已涵蓋衝擊。'
                     '最後回補日收盤仍有回補買盤，賣方在收盤競價是站在對手需求的一邊。若收盤鎖跌停視為賣不掉，順延下一日開盤。'),
)
out['surge'] = dict(trades=str(L.SURGE_TRADES.relative_to(L.ROOT)), nav=str(L.SURGE_NAV.relative_to(L.ROOT)),
                    trades_range='2016-02-17～2026-10-22（只有上市）', nav_last='2026-10-22')
(H / 'data_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
print(json.dumps(out, ensure_ascii=False, indent=1, default=str)[:6000])
