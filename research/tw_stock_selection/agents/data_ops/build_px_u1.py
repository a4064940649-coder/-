#!/usr/bin/env python3
"""資料組 D-317 ②：日 K 資料版本草稿 DATAVER-PX-U1（只補缺格的補丁）與基準 PX-N0 的實測。只算筆數與相符，不算任何報酬；不連網。
N0＝現行連續面板 scratchpad/s75/cache_cont/panel_cs.npz（由 agents/s75_continuous_2008_2026/build_panel.py 從倉庫內資料重建，sha256 77a6aeee7c54…；
     2007-01-02～2014-12-31 這段是 Asoul＋data_panel 補格，2015 起是官方日 K 快取）。
U1＝N0＋補丁：PX_GAP_2007_2014.csv 的 49 家，在官方早期日 K（raw/tsd_extra_new/7e6e6ed4/daily_early，上市列）有成交、N0 沒有收盤的 19,024 個股日，
     取官方的開、高、低、收、量、額、漲跌價差；N0 已有值的格一格不動。另把同一期間官方有列但無成交的日子單獨列出（只標「在日 K 內」，不給價），供引擎判斷 listed。
用法：python3 -I -B build_px_u1.py <research 目錄> <N0 panel_cs.npz> <輸出資料夾>
"""
import sys, os, glob, json, gzip, hashlib, collections
import numpy as np, pandas as pd
import pyarrow.parquet as pq

RS, N0F, OUT = sys.argv[1:4]
os.makedirs(OUT, exist_ok=True)
sha = lambda b: hashlib.sha256(b).hexdigest()
fsha = lambda p: sha(open(p, 'rb').read())
gap = pd.read_csv(os.path.join(RS, 'agents', 'data_ops', 'PX_GAP_2007_2014.csv'), dtype=str, keep_default_na=False)
codes = set(gap.code)
srcdir = os.path.join(RS, 'raw', 'tsd_extra_new', '7e6e6ed4', 'daily_early')
fr = []; srcf = []
for f in sorted(glob.glob(os.path.join(srcdir, '*', '*.parquet'))):
    t = pq.read_table(f).to_pandas(); t['code'] = t.code.astype(str); t = t[t.code.isin(codes) & (t.market == 'twse')]
    t['src_file'] = os.path.relpath(f, RS); srcf.append((os.path.relpath(f, RS), fsha(f))); fr.append(t)
K = pd.concat(fr, ignore_index=True); K['date'] = K.date.astype(str)
K = K[(K.date >= '2007-01-01') & (K.date <= '2014-12-31')]
z = np.load(N0F, allow_pickle=False)
idx = pd.DatetimeIndex(z['IDX']).strftime('%Y-%m-%d'); cols = z['COLS'].astype(str)
di = {d: i for i, d in enumerate(idx)}; ci = {c: j for j, c in enumerate(cols)}
KEYS = {'O': 'open', 'H': 'high', 'L': 'low', 'C': 'close', 'VOL': 'volume', 'AMT': 'amount', 'CHG': 'change'}
A = {k: z[k] for k in KEYS}; MK = z['MK']
def cell(k, d, c):
    i = di.get(d); j = ci.get(c)
    return None if i is None or j is None else A[k][i, j]
traded = K.close.notna() & (K.close > 0)
rows = []; listed_only = []; ov = collections.defaultdict(lambda: collections.Counter()); ovex = []
for r in K.itertuples():
    nc = cell('C', r.date, r.code)
    has_n = nc is not None and np.isfinite(nc)
    if r.close == r.close and r.close > 0:
        if not has_n:
            rows.append(dict(date=r.date, code=r.code, open=r.open, high=r.high, low=r.low, close=r.close, volume=r.volume, amount=r.amount, change=r.change,
                             panel_has_column=int(r.code in ci), panel_has_row=int(r.date in di), src_file=r.src_file))
        else:   # 重疊格：比對
            e = ov[r.date[:4]]; e['both'] += 1
            ok = True
            for k, c in KEYS.items():
                a = cell(k, r.date, r.code); b = getattr(r, c)
                same = (a is not None and np.isfinite(a) and b == b and abs(float(a) - float(b)) < 1e-6) or ((a is None or not np.isfinite(a)) and not (b == b))
                e[k + '_same'] += int(same); ok &= same
                if not same and len(ovex) < 20: ovex.append([r.date, r.code, k, None if a is None else float(a), None if not (b == b) else float(b)])
            e['all_same'] += int(ok)
    else:
        if not has_n and (r.code in ci and r.date in di and MK[di[r.date], ci[r.code]] == 0 or r.code not in ci):
            listed_only.append(dict(date=r.date, code=r.code, src_file=r.src_file))
P = pd.DataFrame(rows).sort_values(['date', 'code']).reset_index(drop=True)
Lo = pd.DataFrame(listed_only)
gapk = set()
for g in gap.itertuples():
    pass
# 與 PX_GAP 清單的鍵核對
pg = P.groupby('code').date.agg(['min', 'max', 'count'])
chk = all(int(pg.loc[g.code, 'count']) == int(g.gap_days) and pg.loc[g.code, 'min'] == g.gap_first and pg.loc[g.code, 'max'] == g.gap_last for g in gap.itertuples())
csvb = P.drop(columns=['src_file']).to_csv(index=False).encode('utf-8')
gzb = gzip.compress(csvb, compresslevel=9, mtime=0)
open(os.path.join(OUT, 'px_patch_U1.csv.gz'), 'wb').write(gzb)
srcb = P[['date', 'code', 'src_file']].to_csv(index=False).encode('utf-8')
open(os.path.join(OUT, 'px_patch_U1_sources.csv.gz'), 'wb').write(gzip.compress(srcb, compresslevel=9, mtime=0))
lob = Lo.to_csv(index=False).encode('utf-8') if len(Lo) else b'date,code,src_file\n'
open(os.path.join(OUT, 'px_listed_notrade_U1.csv.gz'), 'wb').write(gzip.compress(lob, compresslevel=9, mtime=0))
info = dict(n0=dict(path=N0F, sha256=fsha(N0F), shape=list(A['C'].shape), range=[idx[0], idx[-1]]),
            patch=dict(rows=len(P), codes=int(P.code.nunique()), csv_sha256=sha(csvb), gz_sha256=sha(gzb), sources_csv_sha256=sha(srcb),
                       by_year=P.groupby(P.date.str[:4]).size().to_dict(), panel_no_column_rows=int((P.panel_has_column == 0).sum()),
                       panel_no_column_codes=sorted(P[P.panel_has_column == 0].code.unique()), panel_no_row_rows=int((P.panel_has_row == 0).sum()),
                       matches_PX_GAP_list=bool(chk), nan_counts={c: int(P[c].isna().sum()) for c in ('open', 'high', 'low', 'close', 'volume', 'amount', 'change')},
                       change_zero_rows=int((P.change.fillna(1) == 0).sum())),
            listed_notrade=dict(rows=len(Lo), codes=int(Lo.code.nunique()) if len(Lo) else 0, sha256=sha(lob)),
            overlap={y: dict(v) for y, v in sorted(ov.items())}, overlap_examples=ovex, source_files=len(srcf), source_files_list=srcf)
json.dump(info, open(os.path.join(OUT, 'px_info.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
print(json.dumps({k: v for k, v in info.items() if k not in ('source_files_list',)}, ensure_ascii=False, indent=1, default=str)[:5000])
