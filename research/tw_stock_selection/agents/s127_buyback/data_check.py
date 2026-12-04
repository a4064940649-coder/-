#!/usr/bin/env python3
"""S127 步驟 1：事件與時點檢查（不計算任何策略報酬）。輸出 events.csv.gz、data_check.json。"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s127lib as L

ev, diag = L.build_events()
P = L.Px()
c = L.candidates(P, ev)
ev.to_csv(L.HERE / 'events.csv.gz', index=False)
dc = dict(diag)
dc['sources'] = dict(
    repo='既有官方資料倉庫 tw-stock-data 的本機部分複製（scratchpad/tsd，blob:none）；HEAD 2ac1c432c16412c32fd7da9727d7dfcacfb520a1',
    how='git ls-tree 確認檔名後，用 git show HEAD:<路徑> 讀出內容（部分複製缺的 blob 由 git 自動向該倉庫自己的遠端補抓；沒有連任何其他網站）',
    paths_read=['data/mops/news/%d.csv' % y for y in range(2010, 2027)] + ['data/meta/treasury_buyback.csv', 'treasury.py（只看檔頭說明）'],
    kept_in_folder={'mops_news_buyback.csv.gz': '17 個年檔中主旨含「買回」的列（全部市場）', 'treasury_buyback.csv.gz': '彙總表原檔 gzip'},
    sha256={k: L.sha(L.HERE / k) for k in ('mops_news_buyback.csv.gz', 'treasury_buyback.csv.gz')},
    prices='data_panel/panel（上市普通股 2004-01-02～2026-10-22）；0050 含息 raw/e50_tr_official（2015 起）；本機沒有 2015 年前的 0050',
    scope='只做上市：正式面板只有上市；上櫃日 K 只有 2015 起，訓練期（2011 起）不完整，所以不納入。')
dc['rules'] = dict(event='庫藏股彙總表（上市）每一列＝一次董事會決議買回', ann_match=f'同代號重大訊息主旨含「{L.INC}」且含（{L.INC2}）且不含（{L.EXC}），日期在 [決議日, 決議日＋{L.MATCH_DAYS} 日曆日]，取最早一則；找不到公告時間的事件丟掉',
                   entry='嚴格晚於公告日（日曆日）的第一個交易日開盤；公告時間不論盤前、盤中、盤後一律隔日', dedup=f'同公司 {L.DEDUP} 個交易日內只取第一則（以進場列計，跨訓練／緩衝／驗證連續計）',
                   pool=f'進場前一交易日收盤：當日有成交、20 日平均成交金額（至少 15 日有值）≥ {L.POOL_V20:.0f}；排除 91 開頭')
ev['lag'] = (ev['ann_date'] - ev['board_date']).dt.days
ev['y'] = ev['board_date'].dt.year
dc['match_by_year'] = {int(y): dict(table=int(len(g)), matched=int(g['ann_date'].notna().sum()), lag0=int((g['lag'] == 0).sum()), lag1_5=int((g['lag'] > 0).sum())) for y, g in ev.groupby('y')}
m = ev.dropna(subset=['ann_date'])
dc['match_total'] = dict(table=int(len(ev)), matched=int(len(m)), matched_share=float(len(m) / len(ev)), lag_counts={int(k): int(v) for k, v in m['lag'].value_counts().sort_index().items()})
hh = pd.to_numeric(m['ann_time'].str[:2], errors='coerce') * 60 + pd.to_numeric(m['ann_time'].str[3:5], errors='coerce')
dc['ann_time'] = dict(before_0900=float((hh < 540).mean()), intraday_0900_1330=float(((hh >= 540) & (hh < 810)).mean()), after_1330=float((hh >= 810).mean()),
                      note='盤中與盤前公告一律隔日開盤才買，所以不存在「公告前成交」。')
# 時點硬檢查
assert (c['entry_date'] > c['ann_date']).all()
gap = (c['entry_date'] - c['ann_date']).dt.days
dc['timing_check'] = dict(all_entry_strictly_after_ann=bool((c['entry_date'] > c['ann_date']).all()), entry_minus_ann_calendar_days={int(k): int(v) for k, v in gap.value_counts().sort_index().items()},
                          n_ann_before_board_date=int((m['lag'] < 0).sum()))
dc['funnel'] = {}
for nm, (a, b) in dict(train=L.TRAIN, buffer_unused=('2020-01-01', '2020-10-31'), valid=L.VALID).items():
    ee = ev[(ev['board_date'] >= a) & (ev['board_date'] <= b)]
    x = c[(c['ann_date'] >= a) & (c['ann_date'] <= b)]
    dc['funnel'][nm] = dict(table_rows=int(len(ee)), with_ann_time=int(ee['ann_date'].notna().sum()), in_panel_with_entry_row=int(len(x)), after_dedup60=int(x['first60'].sum()),
                            in_pool=int((x['first60'] & x['pool']).sum()), in_pool_and_drop10=int((x['first60'] & x['pool'] & (x['r20'] < -0.10)).sum()),
                            by_year_in_pool={int(k): int(v) for k, v in x[x['first60'] & x['pool']].groupby(x['entry_date'].dt.year).size().items()})
dc['not_in_panel'] = sorted(set(m['code']) - set(P.ci))[:60]
s = m.sample(20, random_state=127)
dc['spot_check_20'] = [dict(code=r.code, board_date=str(r.board_date.date()), ann=f'{r.ann_date.date()} {r.ann_time}', subject=r.subject) for r in s.itertuples()]
u = ev[ev['ann_date'].isna()]
dc['unmatched_sample'] = [dict(code=r.code, board_date=str(r.board_date.date())) for r in u.head(40).itertuples()]
dc['panel'] = dict(first=str(P.idx[0].date()), last=str(P.idx[-1].date()), note='面板缺 2017-08-03、2018-07-12（全市場壞資料日已移除）；落在這兩天的進場會順延一日。',
                   e50_open_first=str(P.idx[np.flatnonzero(np.isfinite(P.E50O))[0]].date()))
json.dump(dc, open(L.HERE / 'data_check.json', 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps({k: dc[k] for k in ('match_total', 'ann_time', 'timing_check', 'funnel', 'not_in_panel')}, ensure_ascii=False, indent=1, default=str))
for r in dc['spot_check_20']: print(r)
