#!/usr/bin/env python3
"""上櫃三大法人逐股（DATA-04）：python3 -I -B build_inst.py
讀 raw_dl/inst/<年>/<YYYYMMDD>.json.gz（櫃買 insti/dailyTrade type=Daily sect=EW 官方回應），
輸出 tables/inst_tpex/<年>/<YYYY-MM>.parquet，欄位、型別、單位（股）與 raw/tsd_extra/inst_tpex 完全相同：
  date(date32) code(string) foreign trust dealer total dealer_self dealer_hedge（int32，皆為淨買超股數）
  → 可 tsd_extra_load.load('inst_tpex', root='raw/ext_tpex_hist/tables') 讀，與 2015 起直接 concat。
每年資料夾另寫 SHA256SUMS、_parts.tsv、_sources.tsv。只收 2015-01-01 以前（2015 的原檔只做接縫核對）。
官方欄位→本表：外資及陸資淨買股數→foreign、投信淨買股數→trust、自營淨買股數→dealer、
  自營商(自行買賣)淨買股數→dealer_self、自營商(避險)淨買股數→dealer_hedge、三大法人買賣超股數→total。"""
import glob, gzip, hashlib, json
from pathlib import Path
import pandas as pd
import pyarrow as pa, pyarrow.parquet as pq
HERE = Path(__file__).resolve().parent
MAP = {'外資及陸資淨買股數': 'foreign', '投信淨買股數': 'trust', '自營淨買股數': 'dealer', '三大法人買賣超股數': 'total',
       '自營商(自行買賣)淨買股數': 'dealer_self', '自營商(避險)淨買股數': 'dealer_hedge'}
NUM = ['foreign', 'trust', 'dealer', 'total', 'dealer_self', 'dealer_hedge']
SCHEMA = pa.schema([('date', pa.date32()), ('code', pa.string())] + [(c, pa.int32()) for c in NUM])


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def read_one(f):
    j = json.loads(gzip.decompress(Path(f).read_bytes()))
    ts = [t for t in j['tables'] if t.get('fields')]
    assert len(ts) == 1, f
    t = ts[0]
    assert all(k in t['fields'] for k in MAP) and t['fields'][0] == '代號', (f, t['fields'])
    assert t.get('totalCount') == len(t['data']), f
    d = pd.DataFrame(t['data'], columns=t['fields'])
    o = pd.DataFrame({'date': pd.Timestamp(j['date']).date(), 'code': d['代號'].astype(str).str.strip()})
    for k, c in MAP.items():
        v = pd.to_numeric(d[k].astype(str).str.replace(',', '', regex=False).str.strip(), errors='raise')
        assert v.abs().max() < 2**31, (f, k)
        o[c] = v.astype('int32')
    assert not o.code.duplicated().any(), f
    return o


def main():
    files = sorted(f for f in glob.glob(str(HERE / 'raw_dl/inst/*/*.json.gz')) if Path(f).name < '2015')
    by_year = {}
    for f in files:
        o = read_one(f)
        by_year.setdefault(o['date'].iloc[0].year, []).append((f, o))
    for y, lst in sorted(by_year.items()):
        od = HERE / 'tables/inst_tpex' / str(y); od.mkdir(parents=True, exist_ok=True)
        P = pd.concat([x[1] for x in lst], ignore_index=True).sort_values(['date', 'code'], kind='stable').reset_index(drop=True)
        P['ym'] = P['date'].map(lambda x: x.strftime('%Y-%m'))
        parts = []
        for ym, g in P.groupby('ym', sort=True):
            fp = od / f'{ym}.parquet'
            pq.write_table(pa.Table.from_pandas(g.drop(columns='ym').reset_index(drop=True), schema=SCHEMA, preserve_index=False), fp)
            parts.append((fp.name, len(g), str(g.date.min()), str(g.date.max()), sha(fp), fp.stat().st_size))
        (od / '_parts.tsv').write_text('#file\trows\tmin_key\tmax_key\tsha256\tbytes\n' + ''.join('\t'.join(map(str, r)) + '\n' for r in parts))
        (od / 'SHA256SUMS').write_text(''.join(f'{r[4]}  {r[0]}\n' for r in parts))
        (od / '_sources.tsv').write_text('#source_path\tsha256_gz\trows\n' + ''.join(
            f'{Path(f).relative_to(HERE)}\t{sha(f)}\t{len(o)}\n' for f, o in lst))
        print(y, 'days', P.date.nunique(), 'rows', len(P), 'codes', P.code.nunique(), P.date.min(), P.date.max(), flush=True)


if __name__ == '__main__':
    main()
