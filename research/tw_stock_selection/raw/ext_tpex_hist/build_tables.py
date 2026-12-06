#!/usr/bin/env python3
"""由 raw_dl/daily 原檔建整理面板（只收 2015-01-01 以前；2015 的原檔只做接縫核對用）。可重跑。
python3 -I -B build_tables.py
輸出：
  tables/daily/<年>/<YYYY-MM>.parquet  欄位、型別與 raw/tsd_extra/daily 相同（market 全是 tpex）
       → 可直接 tsd_extra_load.load('daily', root='.../ext_tpex_hist/tables') 讀，與 2015 起的 tsd_extra 直接 pd.concat
       每年資料夾有 SHA256SUMS、_parts.tsv（檔名、列數、起訖、sha256、bytes）、_sources.tsv（原檔、原檔 sha256、列數）
  tables/daily_old_warrants/<年>.parquet  官方「不含權證」查詢在 2007～2014 仍混入舊式 5 碼權證（代號 7xxxx，如「寶來Q1」）；
       2015 起官方與 tsd_extra 都沒有這類列，為口徑一致從主面板移出、另存於此（欄位同主面板）
  tables/daily_extra/<年>.parquet      官方多給的欄位：change_raw 漲跌原字、bid／ask 最後買賣價、next_limit_up／down 次日漲跌停價
"""
import glob, hashlib, sys
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import parse_lib as L

ORDER = ['date', 'code', 'name', 'market', 'open', 'high', 'low', 'close', 'volume', 'amount', 'change', 'limit', 'shares',
         'transactions', 'price_basis', 'last_price']


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    files = sorted(f for f in glob.glob(str(HERE / 'raw_dl/daily/*/*.json.gz')) if Path(f).name < '2015')
    by_year = {}
    for f in files:
        d, j, fields = L.read_raw(f)
        p, e = L.to_panel(d)
        assert not p.duplicated(['date', 'code']).any(), f
        by_year.setdefault(p['date'].iloc[0].year, []).append((f, p, e))
    tot = 0
    for y, lst in sorted(by_year.items()):
        od = HERE / 'tables/daily' / str(y); od.mkdir(parents=True, exist_ok=True)
        P = pd.concat([x[1] for x in lst], ignore_index=True)[ORDER]
        W = P['code'].str.fullmatch(r'7\d{4}')
        wd = HERE / 'tables/daily_old_warrants'; wd.mkdir(parents=True, exist_ok=True)
        P[W].reset_index(drop=True).to_parquet(wd / f'{y}.parquet', index=False)
        nw = int(W.sum()); P = P[~W]
        assert P['volume'].max() < 2**31 and P['transactions'].max() < 2**31
        P['volume'] = P['volume'].astype('int32'); P['transactions'] = P['transactions'].astype('int32')
        P = P.sort_values(['date', 'code'], kind='stable').reset_index(drop=True)
        P['ym'] = P['date'].map(lambda x: x.strftime('%Y-%m'))
        parts = []
        for ym, g in P.groupby('ym', sort=True):
            fp = od / f'{ym}.parquet'
            g.drop(columns='ym').reset_index(drop=True).to_parquet(fp, index=False)
            parts.append((fp.name, len(g), str(g.date.min()), str(g.date.max()), sha(fp), fp.stat().st_size))
        (od / '_parts.tsv').write_text('#file\trows\tmin_key\tmax_key\tsha256\tbytes\n' + ''.join('\t'.join(map(str, r)) + '\n' for r in parts))
        (od / 'SHA256SUMS').write_text(''.join(f'{r[4]}  {r[0]}\n' for r in parts))
        (od / '_sources.tsv').write_text('#source_path\tsha256_gz\trows\n' + ''.join(
            f'{Path(f).relative_to(HERE)}\t{sha(f)}\t{len(p)}\n' for f, p, e in lst))  # rows＝原檔全部列（含舊式權證）
        E = pd.concat([x[2] for x in lst], ignore_index=True)
        ed = HERE / 'tables/daily_extra'; ed.mkdir(parents=True, exist_ok=True)
        E.to_parquet(ed / f'{y}.parquet', index=False)
        tot += len(P)
        print(y, 'days', P.date.nunique(), 'rows', len(P), 'codes', P.code.nunique(), 'old_warrant_rows', nw, flush=True)
    print('total rows', tot)


if __name__ == '__main__':
    main()
