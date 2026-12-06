#!/usr/bin/env python3
"""MON-D03 檢查 1：檔案完整性＋原檔獨立解析逐筆比對（不 import parse_lib，自己寫解析）。
python3 -I -B monitor/m01_integrity.py  → 印結果並寫 monitor/out_m01.json"""
import glob, gzip, hashlib, json, random, re
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent
res = {}

# 1. SHA256SUMS.txt：逐檔重算
listed = {}
for ln in (H / 'SHA256SUMS.txt').read_text().splitlines():
    h, p = ln.split('  ', 1); listed[p] = h
bad, missing = [], []
for p, h in listed.items():
    f = H / p
    if not f.exists():
        missing.append(p); continue
    if hashlib.sha256(f.read_bytes()).hexdigest() != h:
        bad.append(p)
now = {'./' + str(p.relative_to(H)) for p in H.rglob('*') if p.is_file() and p.name != 'SHA256SUMS.txt'
       and '__pycache__' not in p.parts and 'monitor' not in p.parts and p.name != 'MONITOR.txt'}
res['sha'] = {'listed': len(listed), 'hash_mismatch': bad, 'missing': missing,
              'unlisted_files_now': sorted(now - set(listed)),
              'sha256_of_SHA256SUMS': hashlib.sha256((H / 'SHA256SUMS.txt').read_bytes()).hexdigest()}
# 每年的 tables/daily/<年>/SHA256SUMS
ysum = []
for s in sorted(glob.glob(str(H / 'tables/daily/*/SHA256SUMS'))):
    for ln in Path(s).read_text().splitlines():
        h, n = ln.split('  ', 1)
        if hashlib.sha256((Path(s).parent / n).read_bytes()).hexdigest() != h:
            ysum.append(str(Path(s).parent / n))
res['year_sha_mismatch'] = ysum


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


files = sorted(f for f in glob.glob(str(H / 'raw_dl/daily/*/*.json.gz')) if Path(f).name < '2015')
rng = random.Random(20261206)
by_year = {}
for f in files:
    by_year.setdefault(Path(f).parent.name, []).append(f)
pick = []
for y, fs in sorted(by_year.items()):
    pick += rng.sample(fs, 4)
pick += [str(H / 'raw_dl/daily/2007/20070702.json.gz'), str(H / 'raw_dl/daily/2014/20141231.json.gz'),
         str(H / 'raw_dl/daily/2008/20081010.json.gz') if (H / 'raw_dl/daily/2008/20081010.json.gz').exists() else files[300]]
pick = sorted(set(pick))
cols = ['name', 'open', 'high', 'low', 'close', 'volume', 'amount', 'change', 'shares', 'transactions']
detail = []
tot_rows = tot_mis = 0
for f in pick:
    me, tc = my_parse(f)
    d = me.date.iloc[0]
    ym = f'{d:%Y-%m}'
    T = pd.read_parquet(H / f'tables/daily/{d.year}/{ym}.parquet')
    T = T[T.date == d]
    W = pd.read_parquet(H / f'tables/daily_old_warrants/{d.year}.parquet')
    W = W[W.date == d]
    isw = me.code.str.fullmatch(r'7\d{4}')
    m = me[~isw].merge(T, on='code', how='outer', suffixes=('_m', '_t'), indicator=True)
    both = m[m._merge == 'both']
    mis = {}
    for c in cols:
        a, b = both[c + '_m'], both[c + '_t']
        if c == 'name':
            ne = a.astype(str) != b.astype(str)
        else:
            a = a.astype(float); b = b.astype(float)
            ne = ~(np.isclose(a, b, rtol=0, atol=1e-9) | (a.isna() & b.isna()))
        if ne.any():
            mis[c] = both.loc[ne, ['code', c + '_m', c + '_t']].head(5).astype(str).values.tolist()
    # limit/price_basis 規則重算
    tb = both
    pb_ok = ((tb.volume_t == 0) == (tb.price_basis == '無成交')).all()
    wm = me[isw].merge(W, on='code', how='outer', indicator=True)
    n_mis = sum(len(v) for v in mis.values())
    tot_rows += len(both); tot_mis += n_mis
    detail.append({'file': str(Path(f).relative_to(H)), 'raw_rows': len(me), 'totalCount': tc, 'raw_warrant_rows': int(isw.sum()),
                   'table_rows': len(T), 'matched': len(both), 'only_raw': m[m._merge == 'left_only'].code.tolist()[:10],
                   'only_table': m[m._merge == 'right_only'].code.tolist()[:10], 'field_mismatch': mis, 'price_basis_rule_ok': bool(pb_ok),
                   'warrant_table_rows': len(W), 'warrant_matched': int((wm._merge == 'both').sum())})
res['raw_vs_table'] = {'files': len(pick), 'rows_matched': tot_rows, 'field_mismatch_cells': tot_mis, 'detail': detail}

# 3. 所有原檔：totalCount＝data 筆數、date 與檔名相符；_sources.tsv 列數＝主表＋權證列數
cnt_bad = []
src_rows = 0
for f in files:
    j = json.loads(gzip.decompress(Path(f).read_bytes()))
    t = j['tables'][0]
    if j['date'] != Path(f).name[:8] or int(t.get('totalCount', len(t['data']))) != len(t['data']) or not t['data']:
        cnt_bad.append(Path(f).name)
    src_rows += len(t['data'])
nmain = sum(len(pd.read_parquet(p, columns=['code'])) for p in glob.glob(str(H / 'tables/daily/*/*.parquet')))
nw = sum(len(pd.read_parquet(p, columns=['code'])) for p in glob.glob(str(H / 'tables/daily_old_warrants/*.parquet')))
res['all_raw'] = {'files_pre2015': len(files), 'bad_count_or_date': cnt_bad, 'raw_rows_total': src_rows, 'main_rows': nmain,
                  'warrant_rows': nw, 'main_plus_warrant_eq_raw': nmain + nw == src_rows}
(OUT / 'out_m01.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
print(json.dumps({k: (v if k != 'raw_vs_table' else {kk: vv for kk, vv in v.items() if kk != 'detail'}) for k, v in res.items()}, ensure_ascii=False, default=str)[:4000])
for d in res['raw_vs_table']['detail']:
    if d['field_mismatch'] or d['only_raw'] or d['only_table'] or not d['price_basis_rule_ok'] or d['warrant_matched'] != d['raw_warrant_rows']:
        print('ISSUE', json.dumps(d, ensure_ascii=False)[:1500])
