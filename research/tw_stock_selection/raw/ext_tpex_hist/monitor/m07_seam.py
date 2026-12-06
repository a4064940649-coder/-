#!/usr/bin/env python3
"""MON-D03 檢查 7：2015 接縫獨立重驗（自寫解析，同 m01）。
 (a) raw_dl/daily/2015 的 21 個官網原檔 vs raw/tsd_extra/daily 上櫃列，12 欄逐筆
 (b) 2014-12-31（本表）→ 2015-01-05（tsd）前收接續、代號集合
python3 -I -B monitor/m07_seam.py → monitor/out_m07.json"""
import glob, gzip, json, re
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent.parent
RAW = H.parent
OUT = Path(__file__).resolve().parent
res = {}
# 2. 自寫解析
def clean(x):
    x = str(x).replace(',', '').strip()
    try:
        return float(x)
    except ValueError:
        return np.nan


def parse_change(x):
    x = str(x).replace(' ', '')
    if re.fullmatch(r'[+-]?\d+(\.\d+)?', x):
        return float(x)
    return np.nan


def my_parse(f):
    j = json.loads(gzip.decompress(Path(f).read_bytes()))
    assert j['stat'] == 'ok' and len(j['tables']) == 1
    t = j['tables'][0]
    fl = [re.sub(r'\s|<br>', '', x) for x in t['fields']]
    ix = {k: fl.index(k) for k in fl}
    rows = []
    d = pd.Timestamp(j['date']).date()
    for r in t['data']:
        code = r[ix['代號']].strip()
        vol = clean(r[ix['成交股數']]); vol = 0 if np.isnan(vol) else vol
        o, hi, lo, c = (clean(r[ix[k]]) for k in ('開盤', '最高', '最低', '收盤'))
        ch = parse_change(r[ix['漲跌']])
        if vol == 0:
            o = hi = lo = c = ch = np.nan
        o, hi, lo, c = [np.nan if v == 0 else v for v in (o, hi, lo, c)]
        amt = clean(r[ix['成交金額(元)']]); trn = clean(r[ix['成交筆數']])
        rows.append(dict(date=d, code=code, name=r[ix['名稱']].strip(), open=o, high=hi, low=lo, close=c, volume=int(vol),
                         amount=0 if np.isnan(amt) else int(amt), change=ch, shares=clean(r[ix['發行股數']]),
                         transactions=0 if np.isnan(trn) else int(trn), raw_change=r[ix['漲跌']]))
    return pd.DataFrame(rows), int(t.get('totalCount') or -1)



T = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/2015/*.parquet')))], ignore_index=True)
T = T[T.market == 'tpex'].copy(); T['date'] = pd.to_datetime(T.date)
cols = ['name', 'open', 'high', 'low', 'close', 'volume', 'amount', 'change', 'shares', 'transactions']
det = []; tot = 0; mis = 0
for f in sorted(glob.glob(str(H / 'raw_dl/daily/2015/*.json.gz'))):
    me, tc = my_parse(f); d = pd.Timestamp(me.date.iloc[0])
    t = T[T.date == d]
    m = me.merge(t, on='code', how='outer', suffixes=('_m', '_t'), indicator=True)
    b = m[m._merge == 'both']; bad = {}
    for c in cols:
        x, y = b[c + '_m'], b[c + '_t']
        if c == 'name':
            ne = x.astype(str) != y.astype(str)
        else:
            x = x.astype(float); y = y.astype(float); ne = ~(np.isclose(x, y, atol=1e-9, rtol=0) | (x.isna() & y.isna()))
        if ne.any(): bad[c] = int(ne.sum())
    # tsd 的 limit／price_basis 規則
    one = b.open_t.eq(b.high_t) & b.high_t.eq(b.low_t) & b.low_t.eq(b.close_t) & b.close_t.notna()
    lim = np.where(~one, '', np.where(b.change_t > 0, 'up', np.where(b.change_t < 0, 'down', 'flat')))
    tot += len(b); mis += sum(bad.values())
    det.append({'date': str(d.date()), 'raw': len(me), 'tsd': len(t), 'both': len(b), 'only_raw': int((m._merge == 'left_only').sum()),
                'only_tsd': int((m._merge == 'right_only').sum()), 'mismatch': bad, 'limit_rule_ok': bool((lim == b.limit.fillna('').values).all())})
res['a'] = {'days': len(det), 'rows': tot, 'mismatch_cells': mis, 'detail': det}
P = pd.read_parquet(H / 'tables/daily/2014/2014-12.parquet'); P['date'] = pd.to_datetime(P.date)
last = P[P.date == '2014-12-31']; first = T[T.date == '2015-01-05']
mm = first.merge(last[['code', 'close']], on='code', suffixes=('', '_prev'))
ok = mm.close.notna() & mm.change.notna() & mm.close_prev.notna()
eq = np.isclose(mm.close - mm.change, mm.close_prev, atol=0.006)
res['b'] = {'codes_2014_12_31': len(last), 'codes_2015_01_05': len(first), 'same_set': set(last.code) == set(first.code),
            'both_traded': int(ok.sum()), 'continuity_ok': int((eq & ok).sum()),
            'not_both_traded_codes': mm[~ok].code.tolist()}
(OUT / 'out_m07.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
print(json.dumps({'a': {k: v for k, v in res['a'].items() if k != 'detail'}, 'b': res['b']}, ensure_ascii=False))
for d in det:
    if d['mismatch'] or d['only_raw'] or d['only_tsd'] or not d['limit_rule_ok']: print('ISSUE', d)
