#!/usr/bin/env python3
"""任務 1(a)：除權息事件日不是交易日的全面清查。只讀。用法：python3 -I -B census.py"""
import json, subprocess, io, gzip
from pathlib import Path
import numpy as np, pandas as pd
RS = Path('/home/user/-/research/tw_stock_selection')
REPO = str(RS / 'raw/jb7k6295r7-bot_tw-stock-data')
HERE = Path(__file__).resolve().parent
git = lambda *a: subprocess.run(['git', '-C', REPO, *a], capture_output=True, check=True, env={'GIT_NO_LAZY_FETCH': '1', 'PATH': '/usr/bin:/bin'}).stdout
ls = lambda d: [x.split('/')[-1] for x in git('ls-tree', '--name-only', 'HEAD', d + '/').decode().split()]
days = sorted(pd.Timestamp(x[:-4]) for x in ls('data/universe/daily') if x.endswith('.csv') and x[0].isdigit())
TD = pd.DatetimeIndex(days)
print('倉庫日 K 交易日', TD[0].date(), TD[-1].date(), len(TD))
# 1) TWT49U 封存
fr = [pd.read_csv(f, dtype={'code': str}) for f in sorted((RS / 'raw/twt49u/twse-exright').glob('*/*.csv.gz'))]
A = pd.concat(fr, ignore_index=True); A['date'] = pd.to_datetime(A['date'])
A = A[(A['date'] >= TD[0]) & (A['date'] <= TD[-1])]
A['is_td'] = A['date'].isin(TD); A['four'] = A['code'].str.fullmatch(r'[1-9]\d{3}')
# 2) 倉庫事件檔（上市 exright、上櫃 otcexright）
ENV = {'GIT_NO_LAZY_FETCH': '1', 'PATH': '/usr/bin:/bin'}
LOCAL = set(x.split()[0] for x in subprocess.run(['git', '-C', REPO, 'cat-file', '--batch-check', '--batch-all-objects'], capture_output=True, env=ENV).stdout.decode().splitlines())
def repo_files(d):
    """倉庫事件檔：本機是部分複製（partial clone），多數舊檔只有檔名沒有內容。回傳 [(事件日＝檔名, blob, 本機有內容?)]。"""
    out = []
    for ln in git('ls-tree', 'HEAD', d + '/').decode().splitlines():
        meta, name = ln.split('\t'); h = meta.split()[2]; n = name.split('/')[-1]
        if n.endswith('.csv') and n[:4].isdigit(): out.append((pd.Timestamp(n[:-4]), h, h in LOCAL))
    return out
def repo_nontd(d, name):
    fs = repo_files(d); fs = [f for f in fs if TD[0] <= f[0] <= TD[-1]]
    bad = [f for f in fs if f[0] not in TD]
    r = dict(n_files=len(fs), n_files_with_local_content=sum(f[2] for f in fs), n_files_nontd=len(bad), files_nontd=[])
    for d0, h, loc in bad:
        e = dict(date=str(d0.date()), weekday='一二三四五六日'[d0.weekday()], local_content=bool(loc), next_td=str(TD[TD.searchsorted(d0)].date()))
        if loc:
            df = pd.read_csv(io.BytesIO(git('cat-file', 'blob', h)), dtype=str)
            e['rows'] = df.to_dict('records'); e['n'] = len(df)
        r['files_nontd'].append(e)
    res[name] = r; print(name, {k: v for k, v in r.items() if k != 'files_nontd'}); [print('  ', {k: v for k, v in e.items() if k != 'rows'}) for e in r['files_nontd']]
    return fs
res = {}
FW = repo_nontd('data/universe/exright', 'repo_exright')
FO = repo_nontd('data/universe/otcexright', 'repo_otcexright')
W = []
for d0, h, loc in FW:
    if loc: W.append(pd.read_csv(io.BytesIO(git('cat-file', 'blob', h)), dtype=str))
W = pd.concat(W, ignore_index=True); W['date'] = pd.to_datetime(W['date'])
def summ(df, codecol, kindcol, name):
    x = df[~df['is_td']]
    r = dict(n_all=int(len(df)), n_all_four=int(df['four'].sum()), n_nontd=int(len(x)), n_nontd_four=int(x['four'].sum()),
             by_year={int(k): int(v) for k, v in x.groupby(x['date'].dt.year).size().items()},
             by_date={str(k.date()) + '(' + '一二三四五六日'[k.weekday()] + ')': dict(n=int(len(g)), n_four=int(g['four'].sum()), codes=sorted(g[codecol]), kinds=g[kindcol].value_counts().to_dict(),
                                         next_td=str(TD[TD.searchsorted(k)].date()) if TD.searchsorted(k) < len(TD) else None)
                      for k, g in x.groupby('date')})
    res[name] = r; print(name, {k: v for k, v in r.items() if k != 'by_date'})
    for k, v in r['by_date'].items(): print('  ', k, v['n'], v['n_four'], v['kinds'], '→', v['next_td'], v['codes'])
summ(A, 'code', 'type', 'twt49u_archive')
# 3) 這些事件在下一個交易日：封存／倉庫有沒有再列一次、官方日 K 的收盤與漲跌價差
def daily(d):
    df = pd.read_csv(io.BytesIO(git('show', f'HEAD:data/universe/daily/{d}.csv')), dtype=str)
    return df
x = A[~A['is_td']].copy()
rows = []
cache = {}
for _, r in x.iterrows():
    k = TD.searchsorted(r['date']); nd = TD[k]; pd_ = TD[k - 1]
    for d in (nd, pd_):
        ds = str(d.date())
        if ds not in cache: cache[ds] = daily(ds)
    dn, dp = cache[str(nd.date())], cache[str(pd_.date())]
    idc = 'stock_id' if 'stock_id' in dn else dn.columns[1]
    a = dn[dn[idc] == r['code']]; b = dp[dp[idc] == r['code']]
    rows.append(dict(event_date=str(r['date'].date()), code=r['code'], type=r['type'], value=r['value'], prev_close_evt=r['prev_close'], ref_price=r['ref_price'],
                     prev_td=str(pd_.date()), prev_td_close=(b.iloc[0].to_dict() if len(b) else None), next_td=str(nd.date()), next_td_row=(a.iloc[0].to_dict() if len(a) else None),
                     relisted_in_archive_next_td=bool(((A['date'] == nd) & (A['code'] == r['code'])).any()),
                     relisted_in_repo_next_td=(bool(((W['date'] == nd) & (W['stock_id'] == r['code'])).any()) if (W['date'] == nd).any() else None)))
print('日 K 欄位', list(cache[next(iter(cache))].columns))
res['nontd_events_detail'] = rows
json.dump(res, open(HERE / 'census.json', 'w'), ensure_ascii=False, indent=1, default=str)
