#!/usr/bin/env python3
"""上櫃除權息：python3 -I -B build_exright.py
1. tables/exmark_from_daily.parquet：由官方日 K「漲跌」欄的「除權／除息／除權息」字樣抽出的除權息日（2007-07-02～2014-12-31）。
   欄位：date, code, name, mark（原字）, type（權／息／權息，對齊 otc_exright 寫法）, prev_close（該股前一個有成交日收盤）, open, close,
         in_otc_exright（raw/tsd_extra/otc_exright 是否有同日同代號）。只有日期與種類，沒有權值息值。
2. tables/otc_exright_official_2007_2014.parquet：官方「除權除息計算結果表」exDailyQ 逐年原檔（raw_dl/exright/）解析，
   欄位比照 otc_exright（date, code, prev_close, ref_price, value, type, open_base, source, kind_raw）再加 name、limit_up、limit_down、
   cash_div、stock_div_per1000、in_otc_exright；DATA-04 加 right_value（權值）、div_value（息值）。官方最早一筆 2007-12-17（2007 全年只有 3 筆）。
3. DATA-04：exmark_from_daily.parquet 另加 in_official（官方 exDailyQ 有無同日同代號）、off_prev_close、off_ref_price、
   right_value、div_value、value、off_type（取自 2.，只對同日同代號完全相符的列填值）——補回 otc_exright 漏的事件的權值息值。"""
import glob, gzip, json, sys
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
RAW = HERE.parent
sys.path.insert(0, str(HERE))
import parse_lib as L

ex = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(RAW / 'tsd_extra/otc_exright/*/*.parquet')))], ignore_index=True)
ex['date'] = pd.to_datetime(ex['date']); B = set(zip(ex.date, ex.code))

P = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'name', 'open', 'close']) for f in sorted(glob.glob(str(HERE / 'tables/daily/*/*.parquet')))], ignore_index=True)
E = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'change_raw']) for f in sorted(glob.glob(str(HERE / 'tables/daily_extra/*.parquet')))], ignore_index=True)
P = P.merge(E, on=['date', 'code'], how='left'); P['date'] = pd.to_datetime(P['date'])
P = P.sort_values(['code', 'date'])
P['prev_close'] = P.groupby('code')['close'].transform(lambda s: s.ffill().shift())
m = P[P.change_raw.str.contains('除', na=False)].copy()
m['mark'] = m.change_raw.str.strip(); m['type'] = m.mark.str.replace('除', '', regex=False)
m['in_otc_exright'] = [(d, c) in B for d, c in zip(m.date, m.code)]
m['date'] = m.date.dt.date
m = m[['date', 'code', 'name', 'mark', 'type', 'prev_close', 'open', 'close', 'in_otc_exright']].sort_values(['date', 'code']).reset_index(drop=True)
m.to_parquet(HERE / 'tables/exmark_from_daily.parquet', index=False)
print('exmark', len(m), m.date.min(), m.date.max(), 'not in otc_exright', int((~m.in_otc_exright).sum()))

rows = []
for f in sorted(glob.glob(str(HERE / 'raw_dl/exright/exDailyQ_*.json.gz'))):
    j = json.loads(gzip.decompress(Path(f).read_bytes()))
    t = j['tables'][0]
    if t['data']:
        d = pd.DataFrame(t['data'], columns=t['fields']); rows.append(d)
if rows:
    d = pd.concat(rows, ignore_index=True)
    def roc(s):
        y, mo, da = s.split('/'); return pd.Timestamp(int(y) + 1911, int(mo), int(da))
    o = pd.DataFrame({'date': d['除權息日期'].map(roc), 'code': d['代號'].str.strip(), 'name': d['名稱'].str.strip()})
    o['prev_close'] = L.num(d['除權息前收盤價']); o['ref_price'] = L.num(d['除權息參考價']); o['value'] = L.num(d['權值+息值'])
    o['right_value'] = L.num(d['權值']); o['div_value'] = L.num(d['息值'])
    o['kind_raw'] = d['權/息'].str.strip(); o['type'] = o.kind_raw.str.replace('除', '', regex=False)
    o['open_base'] = L.num(d['開始交易基準價']); o['source'] = 'exDailyQ'
    o['limit_up'] = L.num(d['漲停價']); o['limit_down'] = L.num(d['跌停價'])
    o['cash_div'] = L.num(d['現金股利']); o['stock_div_per1000'] = L.num(d['每仟股無償配股'])
    o['in_otc_exright'] = [(a, b) in B for a, b in zip(o.date, o.code)]
    o = o.drop_duplicates().sort_values(['date', 'code']).reset_index(drop=True); o['date'] = o.date.dt.date
    o.to_parquet(HERE / 'tables/otc_exright_official_2007_2014.parquet', index=False)
    print('official exright', len(o), o.date.min(), o.date.max(), 'new vs otc_exright', int((~o.in_otc_exright).sum()),
          o.assign(y=pd.to_datetime(o.date).dt.year).groupby('y').size().to_dict())

    # 3. 把官方權值息值併回日 K 字樣表（同日同代號完全相符才填）
    oo = o.rename(columns={'prev_close': 'off_prev_close', 'ref_price': 'off_ref_price', 'type': 'off_type'})[
        ['date', 'code', 'off_prev_close', 'off_ref_price', 'right_value', 'div_value', 'value', 'off_type']]
    m = pd.read_parquet(HERE / 'tables/exmark_from_daily.parquet')
    m = m.merge(oo, on=['date', 'code'], how='left')
    m.insert(m.columns.get_loc('in_otc_exright') + 1, 'in_official', m['off_type'].notna())
    m.to_parquet(HERE / 'tables/exmark_from_daily.parquet', index=False)
    g = m[~m.in_otc_exright & (pd.to_datetime(m.date) >= '2008-01-01')]
    print('exmark not in otc_exright (2008-2014)', len(g), 'filled from official', int(g.in_official.sum()),
          'type same', int((g.type == g.off_type).sum()), 'unfilled', g[~g.in_official][['date', 'code', 'name', 'mark']].astype(str).values.tolist())
