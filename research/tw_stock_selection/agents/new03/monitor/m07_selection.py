#!/usr/bin/env python3
"""MON-38 m07：SELECTION.txt 數字抽查（只數事件、不碰股價）：EV-01 現金減資主旨計數、TO-01 公開收購案數與「數字＋元」、2492／2316 大贏家價格路徑合理性。python3 -I -B m07_selection.py"""
import sys, json, re
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
EV = Path('/home/user/-/research/tw_stock_selection/raw/ext_events/events')
k = pd.read_csv(EV / 'ev_news_keyword.csv.gz', dtype={'stock_id': str})
cr = k[k['category'] == 'capital_reduction']
print('capital_reduction 列數', len(cr), 'repeat30=0', int((cr['repeat30'] == 0).sum()), 'market', cr['market'].value_counts().to_dict())
pat = '現金減資|退還股款|現金退還|返還股款'
m = cr[cr['subject'].astype(str).str.contains(pat)]
m0 = m[m['repeat30'] == 0]
d = pd.to_datetime(m['date'])
tr_ = m[(d >= '2008-01-01') & (d <= '2019-04-30') & m['market'].isin(['sii', 'otc'])]
tr0 = tr_[tr_['repeat30'] == 0]
y = pd.to_datetime(m['date']).dt.year.value_counts().sort_index()
yy = m[(pd.to_datetime(m['date']).dt.year.between(2008, 2018)) & m['market'].isin(['sii', 'otc'])]
out = dict(n_cash_reduction_all=len(m), n_cash_reduction_repeat0=len(m0), train_sii_otc=len(tr_), train_sii_otc_repeat0=len(tr0),
           y2008_2018=len(yy), company_years_2008_2018=int(yy.assign(y=pd.to_datetime(yy['date']).dt.year).drop_duplicates(['stock_id', 'y']).shape[0]),
           by_year=y.loc[2008:2026].to_dict(), market_all=m['market'].value_counts().to_dict(),
           n_offset_loss=int(cr['subject'].astype(str).str.contains('彌補虧損').sum()))
print('EV-01', out)
t = pd.read_csv(EV / 'ev_takeover.csv.gz', dtype={'stock_id': str})
to = t[t['category'] == 'tender_offer_target']
td = pd.to_datetime(to['date'])
o2 = dict(n=len(to), first=str(td.min().date()), last=str(td.max().date()), train=int(((td >= '2008-01-01') & (td <= '2019-04-30')).sum()),
          market=to['market'].value_counts().to_dict(), by_year_train=to[(td >= '2008-01-01') & (td <= '2019-04-30')].assign(y=td.dt.year)['y'].value_counts().sort_index().to_dict(),
          n_num_yuan=int(to['subject'].astype(str).str.contains(r'[0-9０-９]+(\.[0-9]+)?\s*元').sum()),
          n_num_yuan_loose=int(to['subject'].astype(str).str.contains(r'[0-9０-９一二三四五六七八九十]+.{0,3}元').sum()))
print('TO-01', o2)
ex = to[to['subject'].astype(str).str.contains(r'[0-9０-９一二三四五六七八九十]+.{0,3}元')]['subject'].head(5).tolist()
print('  寬鬆命中例：', ex)
(H / 'm07_out.json').write_text(json.dumps(dict(ev01=out, to01=o2, loose_examples=ex), ensure_ascii=False, indent=1, default=str))
# 第二段：只用主事件（repeat30＝0），對照 SELECTION 的 405／217／198／186／逐年／659
m0 = m0.assign(y=pd.to_datetime(m0['date']).dt.year)
yy0 = m0[m0['y'].between(2008, 2018) & m0['market'].isin(['sii', 'otc'])]
o3 = dict(by_year_repeat0=m0['y'].value_counts().sort_index().loc[2008:2026].to_dict(), y2008_2018_sii_otc=len(yy0),
          company_years=int(yy0.drop_duplicates(['stock_id', 'y']).shape[0]), by_year_repeat0_sii_otc=m0[m0['market'].isin(['sii', 'otc'])]['y'].value_counts().sort_index().loc[2008:2026].to_dict(),
          offset_loss_repeat0=int(cr[cr['repeat30'] == 0]['subject'].astype(str).str.contains('彌補虧損').sum()))
print('EV-01 主事件', o3)
js = json.loads((H / 'm07_out.json').read_text()); js['ev01_repeat0'] = o3
(H / 'm07_out.json').write_text(json.dumps(js, ensure_ascii=False, indent=1, default=str))
