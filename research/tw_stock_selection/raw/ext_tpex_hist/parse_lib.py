"""解析櫃買每日收盤行情原檔（raw_dl/daily/<年>/<YYYYMMDD>.json.gz）成 raw/tsd_extra/daily 同口徑的 DataFrame。"""
import datetime as dt, gzip, json, re
from pathlib import Path
import numpy as np
import pandas as pd

COLMAP = {'代號': 'code', '名稱': 'name', '收盤': 'close', '漲跌': 'change_raw', '開盤': 'open', '最高': 'high', '最低': 'low',
          '成交股數': 'volume', '成交金額(元)': 'amount', '成交筆數': 'transactions', '最後買價': 'bid', '最後賣價': 'ask',
          '發行股數': 'shares', '次日漲停價': 'next_limit_up', '次日跌停價': 'next_limit_down',
          '最後買量(千股)': 'bid_vol_k', '最後賣量(千股)': 'ask_vol_k'}


def norm_field(f):
    return re.sub(r'<br\s*/?>', '', f).replace(' ', '').strip()


def num(s):
    s = s.astype(str).str.replace(',', '', regex=False).str.strip()
    return pd.to_numeric(s.where(~s.isin(['', '---', '----', '--', 'X', '除權', '除息', '除權息'])), errors='coerce')


def read_raw(path):
    j = json.loads(gzip.decompress(Path(path).read_bytes()))
    t = j['tables'][0]
    fields = [norm_field(f) for f in t['fields']]
    unknown = [f for f in fields if f not in COLMAP]
    assert not unknown, (path, unknown)
    d = pd.DataFrame(t['data'], columns=[COLMAP[f] for f in fields]) if t['data'] else pd.DataFrame(columns=[COLMAP[f] for f in fields])
    d.insert(0, 'date', dt.date(int(j['date'][:4]), int(j['date'][4:6]), int(j['date'][6:])))
    return d, j, fields


def change_value(raw):
    """'+ 0.02'→0.02、'- 0.19'→-0.19、'0.00'→0、'---'→NaN；其他文字（除權息等）→NaN。"""
    s = raw.astype(str).str.replace(' ', '', regex=False).str.replace(',', '', regex=False)
    return pd.to_numeric(s.where(s.str.match(r'^[+-]?\d+(\.\d+)?$')), errors='coerce')


def to_panel(d):
    """回傳 (panel, extra)：panel 欄位與 raw/tsd_extra/daily 一樣；extra 保留官方多給的欄位。"""
    p = pd.DataFrame({'date': d['date'], 'code': d['code'].astype(str).str.strip(), 'name': d['name'].astype(str).str.strip()})
    p['market'] = 'tpex'
    for c in ('open', 'high', 'low', 'close'):
        p[c] = num(d[c]).astype('float64')
    vol = num(d['volume']).fillna(0)
    p['volume'] = vol.astype('int64')
    p['amount'] = num(d['amount']).fillna(0).astype('int64')
    p['change'] = change_value(d['change_raw'])
    p['limit'] = ''
    p['shares'] = num(d['shares']).astype('float64')
    p['transactions'] = num(d['transactions']).fillna(0).astype('int64')
    nt = p['volume'].eq(0)
    p.loc[nt, ['open', 'high', 'low', 'close', 'change']] = np.nan
    for c in ('open', 'high', 'low', 'close'):
        p.loc[p[c].eq(0), c] = np.nan
    p['price_basis'] = np.where(nt, '無成交', '')
    # limit：比照 tsd_extra（2015 全年 16.9 萬列逐筆驗證一致）＝開高低收同價（一價到底）時依漲跌正負標 up／down／flat
    one = p['open'].eq(p['high']) & p['high'].eq(p['low']) & p['low'].eq(p['close']) & p['close'].notna()
    p['limit'] = np.where(~one, '', np.where(p['change'] > 0, 'up', np.where(p['change'] < 0, 'down', 'flat')))
    p['last_price'] = np.nan
    extra = pd.DataFrame({'date': p['date'], 'code': p['code'], 'change_raw': d['change_raw'].astype(str)})
    for c in ('bid', 'ask', 'next_limit_up', 'next_limit_down', 'bid_vol_k', 'ask_vol_k'):
        if c in d:
            extra[c] = num(d[c])
    return p, extra
