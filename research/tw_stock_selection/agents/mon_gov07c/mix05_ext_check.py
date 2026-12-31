#!/usr/bin/env python3
"""MIX-05 四樣延伸檔獨立核對（稽核部；自己寫，不 import 資料組程式；不連網、不算報酬、不讀 forward）。
python3 -I -B mix05_ext_check.py <final 資料夾> <上游倉庫>　上游倉庫只讀本機已有的檔。"""
import csv, gzip, hashlib, io, subprocess, sys
from collections import Counter
from pathlib import Path
import numpy as np, pandas as pd
R = Path(__file__).resolve().parents[2]; F = Path(sys.argv[1]); T = sys.argv[2]
sh = lambda b: hashlib.sha256(b).hexdigest()[:12]
def git(*a): return subprocess.run(['git', '-c', 'gc.auto=0', '-C', T, *a], check=True, capture_output=True).stdout
def show(c, p): return git('show', f'{c}:{p}').decode('utf-8-sig')
bad = 0
def t(n, ok, x=''):
    global bad; bad += not ok; print('過　' if ok else '不過', n, x)
# 日 K：直接用倉庫 parquet
fs = [f for f in sorted((R / 'raw/tsd_extra/daily').glob('202[67]/*.parquet')) if f.stem >= '2026-10']
d = pd.concat([pd.read_parquet(f) for f in fs]); d['date'] = d['date'].astype(str).str[:10]; d = d[d.market.isin(['twse', 'tpex'])]
days = sorted(x for x in d.date.unique() if '2026-10-30' < x <= '2026-12-31')
print('新增交易日', len(days), days[0], days[-1])
wk = [str(x.date()) for x in pd.bdate_range('2026-11-02', '2026-12-31')]; print('平日但沒有日 K：', sorted(set(wk) - set(days)))
# 1 面板
O = Path('/home/user/mix05_ext/frozen_cache_20261030'); a = np.load(O / 'panel_cs.npz'); b = np.load(F / 'cache/panel_cs.npz')
t('凍結面板雜湊 77a6aeee7c54', sh((O / 'panel_cs.npz').read_bytes()) == '77a6aeee7c54'); n = len(a['IDX'])
t('面板舊日期逐格相同、代號相同', all(np.array_equal(a[k], b[k][:n], equal_nan=a[k].dtype.kind == 'f') for k in a.files if k != 'COLS') and np.array_equal(a['COLS'], b['COLS']), a.files)
idx = [str(x)[:10] for x in b['IDX']]; t('面板日期＝舊＋新增交易日', idx[n:] == days)
cols = b['COLS'].astype(str); q = d[d.date.isin(days)].drop_duplicates(['date', 'code', 'market']); dup = int(q.duplicated(['date', 'code']).sum()); t('同日同代號沒有兩個市場', dup == 0, dup)
for k, c in dict(O='open', H='high', L='low', C='close', VOL='volume', AMT='amount', CHG='change').items():
    w = q.assign(v=pd.to_numeric(q[c], errors='coerce')).pivot(index='date', columns='code', values='v').reindex(index=days, columns=cols).to_numpy(float); y = b[k][n:]
    m = ~((w == y) | (np.isnan(w) & np.isnan(y))); t(f'新增格 {k}', not m.any(), int(m.sum()))
w = q.assign(v=np.where(q.market == 'twse', 1, 2)).pivot(index='date', columns='code', values='v').reindex(index=days, columns=cols).fillna(0).to_numpy(int); t('新增格 市場', (w == b['MK'][n:]).all())
ia, ib = np.load(O / 'innov.npz'), np.load(F / 'cache/innov.npz'); m = ia['A'].shape[0]
t('創新板舊日期相同', np.array_equal(ia['A'], ib['A'][:m]) and len(ib['A']) == len(idx)); nm = 'name' if 'name' in q else None
if nm:
    w = q.assign(v=q[nm].astype(str).str.strip().str.contains(r'-(?:KY)?創$')).pivot(index='date', columns='code', values='v').reindex(index=days, columns=cols); w = w.eq(True).to_numpy(bool); t('創新板新增日期', (w == ib['A'][n:]).all(), int((w != ib['A'][n:]).sum()))
e0, e1 = (O / 'e50_ohlc.csv').read_bytes(), (F / 'cache/e50_ohlc.csv').read_bytes(); z = pd.read_csv(io.BytesIO(e1)); x5 = q[(q.code == '0050')].set_index('date') if (q.code == '0050').any() else None
t('0050 開高低收前段相同', e1.startswith(e0)); tail = [l.split(',') for l in e1[len(e0):].decode().split()]
if x5 is not None: t('0050 開高低收新增列', [r[0] for r in tail] == days and all([float(v) for v in r[1:]] == [float(x5.loc[r[0], c]) for c in ('open', 'high', 'low', 'close')] for r in tail), len(tail))
else: print('　　倉庫日 K 沒有 0050，改用上游核')
# 2 0050 含息
s0 = (R / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv').read_bytes(); s1 = (F / 'e50_spliced_ext_2026-12-31.csv').read_bytes(); add = [l.split(',') for l in s1[len(s0):].decode().split()]
t('含息檔前段逐字相同', s1.startswith(s0)); t('含息檔新增日期', [r[0] for r in add] == [x for x in days if x > s0.decode().split()[-1][:10]], len(add))
def px(day): return next(float(r['close']) for r in csv.DictReader(io.StringIO(show('HEAD', f'data/universe/daily/{day}.csv'))) if r['stock_id'] == '0050' and r['market'] == 'twse')
f = 1.0
for r in csv.DictReader(open(R / 'raw/e50_tr_official/etf_0050_events.csv', encoding='utf-8')): f *= float(r['factor']); le = r['date']
t('含息檔新增值＝收盤 × 倍數', all(abs(float(v) / (px(k) * f) - 1) < 1e-14 for k, v in add), f'最後事件 {le}')
off = pd.read_csv(R / 'raw/e50_tr_official/etf_0050_tr.csv', dtype=str).set_index('date').adj; t('含息檔和官方序列重疊', all(off[k] == v for k, v in add if k in off), sum(k in off for k, _ in add))
ev = [k for k in days if k > le for sub in ('exright', 'etfsplit') if f'data/universe/{sub}/{k}.csv' in git('ls-tree', '--name-only', 'HEAD', f'data/universe/{sub}/').decode().split() and any('0050' in r for r in csv.reader(io.StringIO(show('HEAD', f'data/universe/{sub}/{k}.csv'))))]; t('期間 0050 沒有除息或分割', not ev, ev)
# 3 營收
B = open('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv', 'rb').read(); N = (F / 'tw_revenue_ext_2026-11.csv').read_bytes(); t('營收前段逐位元組相同', sh(B) == '02657e7c4157' and N.startswith(B))
r = pd.DataFrame(list(csv.reader(io.StringIO(N[len(B):].decode()))), columns=['m', 'mk', 'code', 'name', 'v']); print('　　新增', r.groupby('m').size().to_dict(), '重複', int(r.duplicated(['m', 'code']).sum()))
C = '5cd488e8'   # 12-31 22:00 以前最後一版；本機複本是淺層，直接指定
for mm in ('2026-10', '2026-11'):
    h = {}
    for k, o in (('twse', 'sii'), ('tpex', 'otc')):
        for y in csv.DictReader(io.StringIO(show(C, f'data/mops/revenue_hist/{mm}_{k}.csv'))):
            if y['當月營收'].strip(): h[(o, y['stock_id'].strip())] = (float(y['當月營收']), y)
    g = r[r.m == mm + '-01']; diff = [c for o, c, v in zip(g.mk, g.code, g.v) if (o, c) not in h or h[(o, c)][0] != float(v)]; out = sorted(c for o, c in h.keys() - set(zip(g.mk, g.code)))
    t(f'{mm} 每家和上游彙總相同', not diff, diff[:8]); print('　　彙總有、延伸檔沒有：', len(out), out[:12])
old = {}
for y in csv.reader(io.StringIO(B.decode())):
    if y[0] == '2026-09-01': old[y[2]] = 1
s = {m: set(r[r.m == m + '-01'].code) for m in ('2026-10', '2026-11')}; print('　　9 月有 10 月沒有', sorted(set(old) - s['2026-10'])[:12], '；10 月有 11 月沒有', sorted(s['2026-10'] - s['2026-11'])[:12])
x = r.pivot(index='code', columns='m', values='v').astype(float); y = (x['2026-11-01'] / x['2026-10-01']).replace([np.inf], np.nan).dropna(); print('　　11 月／10 月 中位數', round(y.median(), 3))
# 4 處置
rd = lambda b: list(csv.DictReader(io.StringIO(b.decode('utf-8-sig')))); nb = gzip.decompress((F / 'disposal.csv.gz').read_bytes()); ob = gzip.decompress((R / 'raw/ext_ownership/upstream_tsd/data/meta/disposal.csv.gz').read_bytes())
t('處置檔＝上游 b5606199 那一版', nb == git('show', 'b5606199:data/meta/disposal.csv')); A, D = rd(ob), rd(nb); K = lambda x: tuple(x[k] for k in ('market', 'stock_id', 'announce_date', 'start_date', 'end_date'))   # 名單程式只讀這五欄（swinglib.py load_lists）
t('登記檔每列的五個欄位都在新檔', not Counter(map(K, A)) - Counter(map(K, D)), len(A)); sa = set(map(K, A)); e = [x for x in D if K(x) not in sa]; m0 = {K(z): z for z in A}; print('　　登記列其他欄位被上游改過：', dict(Counter(c for x in D if K(x) in m0 for c in x if x[c] != m0[K(x)][c]))); la = max(x['announce_date'] for x in A)
t('新增列公告日都晚於登記檔最後公告日', all(x['announce_date'] > la for x in e), f"{la}；新增 {len(e)}，上市 {sum(x['market'] == 'twse' for x in e)}，最後 {max(x['announce_date'] for x in e)}")
print('結論', '過' if not bad else f'{bad} 項不過')
