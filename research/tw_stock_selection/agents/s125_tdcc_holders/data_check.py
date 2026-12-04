#!/usr/bin/env python3
"""S125 資料檢查：集保資料日／可得日逐週表、連續性、日 K 參考價品質。只看資料結構，不算任何策略報酬。
訓練期設計所需的檢查只載入到 2021-12-31；集保「資料日曆」（日期本身，不含報酬）看到 2026-11 以確認驗證期每週排程。"""
import json, resource, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s125lib as L

out = {'written': '2026-12-04', 'note': '只檢查資料結構；沒有計算任何策略或訊號報酬。'}
# 1. 集保資料日曆（全期，只看日期與檔數）
t = L.load('tdcc_summary', columns=['date', 'code', 'holders', 'pct_ge400', 'shares_total'])
t['date'] = pd.to_datetime(t['date'].astype(str))
g = t.groupby('date').size()
wd = g.index
gap = pd.Series((wd[1:] - wd[:-1]).days, index=wd[1:])
out['tdcc'] = dict(rows=int(len(t)), dup=int(t.duplicated(['date', 'code']).sum()), n_weeks=int(len(wd)), first=str(wd[0].date()), last=str(wd[-1].date()),
                   inventory_claim='data_inventory.json 寫「449 週」是用首尾日期推算；實際只有 %d 份' % len(wd),
                   weekday_counts={['一', '二', '三', '四', '五', '六', '日'][k]: int(v) for k, v in pd.Series(wd.weekday).value_counts().sort_index().items()},
                   dates_before_continuous=[str(x.date()) for x in wd[wd < '2019-06-28']],
                   continuous_from='2019-06-28',
                   gaps_ge10d=[dict(date=str(k.date()), prev=str(wd[wd < k][-1].date()), gap_days=int(v)) for k, v in gap[gap >= 10].items()],
                   codes_per_week=dict(min=int(g.min()), median=float(g.median()), max=int(g.max())),
                   holders_le0=int((t.holders <= 0).sum()), pct_ge400_null=int(t.pct_ge400.isna().sum()))
del t
# 2. 交易日曆（日期本身）＋逐週 資料日→可得日→進場日
cal = L.load('daily', '2017-01-01', '2026-12-31', columns=['date', 'code'])
cal = cal[cal.code == '2330']
dates = pd.DatetimeIndex(sorted(pd.to_datetime(cal['date'].astype(str)).unique()))
rows = []
prev_e = None
for d in wd:
    isT = bool(d in dates)
    s = int(np.searchsorted(dates.values, np.datetime64(d), side='right')) - 1
    e = int(np.searchsorted(dates.values, np.datetime64(L.entry_date(d)), side='left'))
    ent = dates[e] if e < len(dates) else None
    rows.append(dict(data_date=str(d.date()), weekday=['一', '二', '三', '四', '五', '六', '日'][d.weekday()], data_date_is_trading_day=isT,
                     last_trading_day_le_data=str(dates[s].date()), assumed_public=str((d + pd.Timedelta(days=1)).date()),
                     earliest_calendar=str(L.entry_date(d).date()), entry_date=str(ent.date()) if ent is not None else None,
                     entry_weekday=['一', '二', '三', '四', '五', '六', '日'][ent.weekday()] if ent is not None else None,
                     cal_days_data_to_entry=int((ent - d).days) if ent is not None else None,
                     trading_days_between=int(e - s - 1) if ent is not None else None,
                     same_entry_as_next=False))
for i in range(len(rows) - 1):
    if rows[i]['entry_date'] == rows[i + 1]['entry_date']:
        rows[i]['same_entry_as_next'] = True
w = pd.DataFrame(rows)
wc = w[w.data_date >= '2019-06-28']
out['weekly_schedule_summary'] = dict(
    rule='進場日＝資料日之後第一個週一（含）起的第一個交易日開盤；假設資料在資料日次日（通常週六）公布',
    n_weeks_from_2019_06_28=int(len(wc)), entry_weekday_counts=wc.entry_weekday.value_counts().to_dict(),
    cal_days_data_to_entry_counts={int(k): int(v) for k, v in wc.cal_days_data_to_entry.value_counts().sort_index().items()},
    min_cal_days=int(wc.cal_days_data_to_entry.min()),
    trading_days_between_data_and_entry_gt0=wc[wc.trading_days_between > 0][['data_date', 'weekday', 'entry_date', 'trading_days_between']].to_dict('records'),
    data_date_not_trading_day=wc[~wc.data_date_is_trading_day][['data_date', 'weekday', 'entry_date']].to_dict('records'),
    saturday_data_dates=wc[wc.weekday == '六'][['data_date', 'data_date_is_trading_day', 'entry_date', 'cal_days_data_to_entry']].to_dict('records'),
    duplicates_same_entry=wc[wc.same_entry_as_next][['data_date', 'entry_date']].to_dict('records'),
    publication_evidence='本機沒有集保官網的實際公布時戳。唯一旁證：tsd_extra manifest 的 tdcc 最後一次上游提交是 2026-11-27T22:41Z（＝台北週六 06:41），資料日 2026-11-27（週五）'
                         '→ 與「週六公布」一致。資料日是週六（補班日）的 %d 週，公布可能晚到週日或週一，進場仍排在週一開盤：這幾週有前視風險，另報「全部延後一個交易日進場」的穩健性。' % int((wc.weekday == '六').sum()))
out['weekly_schedule'] = rows
# 3. 日 K 與參考價（只載入到 2021-12-31）
D = L.load_prices(L.TRAIN_DATA_END)
C, REF = D['C'], D['REF']
r = C / REF - 1
with np.errstate(invalid='ignore'):
    big = np.abs(r) > 0.106
out['prices_train_only'] = dict(loaded_to=L.TRAIN_DATA_END, n_days=int(len(D['dates'])), first=str(D['dates'][0].date()), last=str(D['dates'][-1].date()), n_codes=int(len(D['codes'])),
                                market_counts=D['mkt'].value_counts().to_dict(), n_event_ref=D['n_event_ref'], n_alt_ref_from_change=D['n_alt_ref'],
                                n_cells_with_close=int(np.isfinite(C).sum()), n_abs_ret_gt_10p6pct=int(big.sum()),
                                note_big='超出漲跌停的日報酬多為新上市櫃前 5 日無漲跌幅限制、或長期停牌後恢復；股池要求 20 日均額，前 20 日不會入池')
ii = np.argwhere(big)
ex = [dict(date=str(D['dates'][a].date()), code=D['codes'][b], ret=round(float(r[a, b]), 4), first_trade_row=int(np.flatnonzero(np.isfinite(C[:, b]))[0]), row=int(a)) for a, b in ii]
exd = pd.DataFrame(ex)
if len(exd):
    exd['days_since_first'] = exd['row'] - exd['first_trade_row']
    out['prices_train_only']['big_ret_within_5d_of_first_trade'] = int((exd.days_since_first <= 5).sum())
    out['prices_train_only']['big_ret_others'] = exd[exd.days_since_first > 5].drop(columns=['first_trade_row', 'row']).head(60).to_dict('records')
# 股池大小（訓練期各週）
T = L.load_tdcc(L.TRAIN_DATA_END, D['codes'])
sched = L.schedule(D, T)
ps = []
for sc in sched:
    for Lk in (1, 4):
        sg = L.signal(D, T, sc, Lk)
        ps.append(dict(d=str(sc['d'].date()), L=Lk, liquid=int(L.pool_mask(D, sc['sig_row']).sum()), pool=None if sg is None else int(len(sg[0])),
                       n_C=None if sg is None else int(((sg[1] < 0) & (sg[2] > 0)).sum())))
ps = pd.DataFrame(ps)
out['pool_train'] = {f'L{Lk}': dict(n_weeks_with_signal=int(g2['pool'].notna().sum()), first_signal_week=str(g2[g2['pool'].notna()].d.min()),
                                    liquid_median=float(g2.liquid.median()), pool_median=float(g2['pool'].median()), pool_min=float(g2['pool'].min()),
                                    n_both_conditions_median=float(g2.n_C.median()), n_both_conditions_min=float(g2.n_C.min()),
                                    weeks_without_signal=g2[g2['pool'].isna()].d.tolist())
                     for Lk, g2 in ps.groupby('L')}
e = D['E5'].pct_change().dropna()
out['e50'] = dict(first=str(e.index[0].date()), last=str(e.index[-1].date()), max_abs_daily=float(e.abs().max()), n_abs_gt_7pct=int((e.abs() > 0.07).sum()))
out['consequence'] = ('集保資料 2017-07-21 只有 1 份、2018-11-02～12-28 有 9 份、2019-06-28 起才連續。任務指定的訓練期 2017-07～2021-12 實際可用訊號從 2019-07 起；'
                      '訓練評估窗定為 2019-10-01～2021-12-30（讓 8 批都建倉完成），只有 27 個月。驗證 2022-01-03～2026-10-30 不變。2018 年底那 9 份不用（之後半年沒有資料，無法連續換批）。')
out['peak_rss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
(L.HERE / 'data_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
print(json.dumps({k: v for k, v in out.items() if k != 'weekly_schedule'}, ensure_ascii=False, indent=1, default=str)[:9000])
