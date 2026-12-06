#!/usr/bin/env python3
"""上櫃除權息：python3 -I -B build_exright.py
1. tables/exmark_from_daily.parquet：由官方日 K「漲跌」欄的「除權／除息／除權息」字樣抽出的除權息日（2007-07-02～2014-12-31）。
   欄位：date, code, name, mark（原字）, type（權／息／權息，對齊 otc_exright 寫法）, prev_close（該股前一個有成交日收盤）, open, close,
         in_otc_exright（raw/tsd_extra/otc_exright 是否有同日同代號）。只有日期與種類，沒有權值息值。
2. tables/otc_exright_official_2007_2014.parquet：官方「除權除息計算結果表」exDailyQ 逐年原檔（raw_dl/exright/）解析，
   欄位比照 otc_exright（date, code, prev_close, ref_price, value, type, open_base, source, kind_raw）再加 name、limit_up、limit_down、
   cash_div、stock_div_per1000、in_otc_exright；DATA-04 加 right_value（權值）、div_value（息值）。官方最早一筆 2007-12-17（2007 全年只有 3 筆）。
3. DATA-04：exmark_from_daily.parquet 另加 in_official（官方 exDailyQ 有無同日同代號）、off_prev_close、off_ref_price、
   right_value、div_value、value、off_type（取自 2.，只對同日同代號完全相符的列填值）——補回 otc_exright 漏的事件的權值息值。
4. DATA-04（MON-D03 E4）：otc_exright_official_2007_2014.parquet 加 valid 欄；前收或參考價 ≤0 的列 valid=False（2011-07-27 3454 晶睿，已轉上市，官方列數值無效），研究請先濾 valid。
5. DATA-04（MON-D03 E3）：tables/exmark_2007_unmarked.parquet——2007 年日 K「沒有除權息字樣」但參考價斷點的列
   （條件與監控組 m06 相同：前一列有成交、收盤−漲跌≠前一列收盤，atol 0.006）。欄位 date, code, name, prev_date, prev_close, ref（收盤−漲跌）,
   ref_over_prev, close, change_raw, gap_days（與前一有成交日之間隔的市場交易日數）, in_official（官方 2007 計算結果表有無）, value, off_type, cls：
   cls＝exright_likely（前一列就是前一個市場交易日，參考價下調＝除權息；其中 in_official 者已由官方表確認）／after_gap（停牌後恢復交易的斷點，多為減資）。
   2007 字樣不完整：日 K 在這些除權息日沒有寫「除X」，所以 exmark_from_daily 的 2007 部分不是完整事件清單。"""
import glob, gzip, json, sys
from pathlib import Path
import numpy as np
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
    o['valid'] = (o.prev_close > 0) & (o.ref_price > 0)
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

    # 5. 2007 無字樣的參考價斷點
    days = sorted(P.date.unique()); dpos = {d: i for i, d in enumerate(days)}
    P['prev_close1'] = P.groupby('code')['close'].shift(); P['prev_date'] = P.groupby('code')['date'].shift()
    P['chg'] = L.change_value(P['change_raw'].fillna(''))
    q = P[(P.date < '2008-01-01') & P.chg.notna() & P.close.notna() & P.prev_close1.notna() & ~P.change_raw.str.contains('除', na=False)].copy()
    q['ref'] = (q.close - q.chg).round(4)
    b = q[~np.isclose(q.ref, q.prev_close1, atol=0.006)].copy()
    b['prev_close'] = b.prev_close1; b['ref_over_prev'] = (b.ref / b.prev_close).round(4)
    b['gap_days'] = [dpos[d] - dpos[pd_] for d, pd_ in zip(b.date, b.prev_date)]
    b['cls'] = np.where(b.gap_days == 1, 'exright_likely', 'after_gap')
    oo7 = o[['date', 'code', 'value', 'type']].rename(columns={'type': 'off_type'}).copy(); oo7['date'] = pd.to_datetime(oo7['date'])
    b = b.merge(oo7, on=['date', 'code'], how='left'); b.insert(len(b.columns), 'in_official', b.off_type.notna())
    b['date'] = b.date.dt.date; b['prev_date'] = b.prev_date.dt.date
    b = b[['date', 'code', 'name', 'prev_date', 'prev_close', 'ref', 'ref_over_prev', 'close', 'change_raw', 'gap_days', 'in_official', 'value', 'off_type', 'cls']]
    b = b.sort_values(['date', 'code']).reset_index(drop=True)
    b.to_parquet(HERE / 'tables/exmark_2007_unmarked.parquet', index=False)
    print('2007 unmarked ref breaks', len(b), b.cls.value_counts().to_dict(), 'in_official', int(b.in_official.sum()))
    print(b.astype(str).to_string())
