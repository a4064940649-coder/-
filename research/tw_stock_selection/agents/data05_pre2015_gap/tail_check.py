#!/usr/bin/env python3
"""DATA-05 part D：上市下市股（delisted.csv market=twse，下市日 2007-01-03～2015-07-31）在 asoul／data_panel／s75 面板的最後一天 vs 下市日。
「尾段缺」＝最後一筆距下市日超過 10 個交易日（停牌後下市很常見，所以另列外資月表最後上市月）。
python3 -I -B tail_check.py → tail_check.csv、tail_check.json"""
import json
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
RS = Path('/home/user/-/research/tw_stock_selection')
META = RS / 'raw/ext_ownership/upstream_tsd/data/meta'
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont/panel_cs.npz')
dl = pd.read_csv(META / 'delisted.csv.gz', dtype={'stock_id': str}, parse_dates=['delist_date'])
dl = dl[(dl['market'] == 'twse') & (dl['delist_date'] > '2007-01-02') & (dl['delist_date'] <= '2015-07-31') & (dl['stock_id'].str.len() == 4)]
a = pd.read_csv(RS / 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, usecols=['date', 'code'], parse_dates=['date'])
CAL = pd.DatetimeIndex(sorted(a['date'].unique()))
alast = a.groupby('code')['date'].max()
dc = pd.read_parquet(RS / 'data_panel/panel/close_raw.parquet').loc['2007-01-02':'2015-06-30']
dlast = dc.apply(lambda s: s.last_valid_index())
z = np.load(CACHE, allow_pickle=False)
IDX = pd.DatetimeIndex(z['IDX']); COLS = np.array(z['COLS']).astype(str); MK = z['MK']
plast = {c: IDX[np.flatnonzero(MK[:, j] == 1)[-1]] for j, c in enumerate(COLS) if (MK[:, j] == 1).any()}
fh = pd.concat([pd.read_csv(META / f'foreign_holding/foreign_holding_{y}.csv.gz', dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id']) for y in range(2006, 2016)])
fhl = fh[fh['market'] == 'twse'].groupby('stock_id')['date'].max()
rows = []
for _, r in dl.iterrows():
    c = r['stock_id']; d = r['delist_date']
    la = alast.get(c, pd.NaT); ld = dlast.get(c, pd.NaT); lp = plast.get(c, pd.NaT)
    gap = lambda x: int(((CAL > x) & (CAL < d)).sum()) if pd.notna(x) else None
    rows.append(dict(code=c, name=r['name'], delist_date=str(d.date()), fh_last_twse=fhl.get(c, ''), asoul_last=str(la.date()) if pd.notna(la) else '',
                     dp_last=str(ld.date()) if pd.notna(ld) else '', s75_last_mk1=str(lp.date()) if pd.notna(lp) else '',
                     tdays_asoul_to_delist=gap(la), tdays_s75_to_delist=gap(lp)))
D = pd.DataFrame(rows).sort_values('delist_date')
D.to_csv(HERE / 'tail_check.csv', index=False, encoding='utf-8-sig')
out = dict(n=len(D), no_asoul=int((D['asoul_last'] == '').sum()), no_s75=int((D['s75_last_mk1'] == '').sum()),
           asoul_tail_gt10=int((D['tdays_asoul_to_delist'].fillna(-1) > 10).sum()),
           s75_tail_gt10=int((D['tdays_s75_to_delist'].fillna(-1) > 10).sum()),
           tail_gt10_list=D[D['tdays_s75_to_delist'].fillna(-1) > 10][['code', 'name', 'delist_date', 'fh_last_twse', 's75_last_mk1', 'tdays_s75_to_delist']].to_dict('records'),
           missing_entirely=D[D['s75_last_mk1'] == ''][['code', 'name', 'delist_date', 'fh_last_twse']].to_dict('records'))
(HERE / 'tail_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
